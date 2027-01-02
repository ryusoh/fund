"""High-signal coverage for filesystem source-document repository behavior."""

from __future__ import annotations

from itertools import product
from pathlib import Path

import pytest

from scripts.filings.fins.domain.document_models import (
    FileObjectMeta,
    SourceDocumentStateChangeRequest,
    SourceDocumentUpsertRequest,
)
from scripts.filings.fins.domain.enums import SourceKind
from scripts.filings.fins.storage.fs_source_document_repository import (
    FsSourceDocumentRepository,
)

_FORM_TYPES = ("10-K", "10-Q", "8-K", "20-F")
_FISCAL_YEARS = (None, 2025)
_AMENDED_VALUES = (False, True)
_CREATE_CASES = tuple(
    product(
        tuple(SourceKind),
        range(4),
        ("file_objects", "file_entries"),
        (False, True),
        _FORM_TYPES,
        _FISCAL_YEARS,
        _AMENDED_VALUES,
        (None, "10-Q"),
    )
)


def _repository(workspace: Path) -> FsSourceDocumentRepository:
    return FsSourceDocumentRepository(workspace)


def _source_directory(source_kind: SourceKind) -> str:
    return "filings" if source_kind == SourceKind.FILING else "materials"


def _request(
    *,
    document_id: str,
    form_type: str | None = "10-K",
    file_entries: list[dict[str, object]] | None = None,
    meta: dict[str, object] | None = None,
    internal_document_id: str | None = None,
) -> SourceDocumentUpsertRequest:
    return SourceDocumentUpsertRequest(
        ticker=" anet ",
        document_id=document_id,
        internal_document_id=internal_document_id or f"internal-{document_id}",
        form_type=form_type,
        file_entries=file_entries,
        meta=meta or {},
    )


@pytest.mark.parametrize(
    (
        "source_kind",
        "file_count",
        "file_representation",
        "explicit_primary",
        "meta_form_type",
        "fiscal_year",
        "amended",
        "request_form_type",
    ),
    _CREATE_CASES,
    ids=lambda value: str(value),
)
def test_create_roundtrips_source_metadata_and_file_selection(
    tmp_path: Path,
    source_kind: SourceKind,
    file_count: int,
    file_representation: str,
    explicit_primary: bool,
    meta_form_type: str,
    fiscal_year: int | None,
    amended: bool,
    request_form_type: str | None,
) -> None:
    repository = _repository(tmp_path)
    document_id = "doc-001"
    file_names = [f"source-{index}.html" for index in range(file_count)]
    file_uris = [
        f"local://ANET/{_source_directory(source_kind)}/{document_id}/{name}" for name in file_names
    ]
    meta = {
        "ticker": "untrusted-ticker",
        "document_id": "untrusted-document",
        "internal_document_id": "untrusted-internal-id",
        "form_type": meta_form_type,
        "fiscal_year": fiscal_year,
        "fiscal_period": "FY" if fiscal_year is not None else None,
        "amended": amended,
        "ingest_method": "upload",
        "source_fingerprint": f"sha256:case-{meta_form_type}-{fiscal_year}-{amended}",
    }

    if file_representation == "file_objects":
        files = [
            FileObjectMeta(
                uri=uri,
                etag=f"etag-{index}",
                size=index + 1,
                content_type="text/html",
            )
            for index, uri in enumerate(file_uris)
        ]
        file_entries = None
    else:
        files = []
        file_entries = []
        for index, (name, uri) in enumerate(zip(file_names, file_uris, strict=True)):
            entry: dict[str, object] = {
                "uri": uri,
                "etag": f"etag-{index}",
                "size": index + 1,
                "content_type": "text/html",
            }
            if index % 2 == 0:
                entry["name"] = name
            file_entries.append(entry)

    primary_document = (
        (file_names[-1] if file_names else "not-present.html") if explicit_primary else None
    )
    request = SourceDocumentUpsertRequest(
        ticker=" anet ",
        document_id=document_id,
        internal_document_id="trusted-internal-id",
        form_type=request_form_type,
        primary_document=primary_document,
        meta=meta,
        files=files,
        file_entries=file_entries,
    )

    handle = repository.create_source_document(request, source_kind)
    saved = repository.get_source_meta("ANET", document_id, source_kind)
    expected_form_type = request_form_type or meta_form_type
    expected_primary_uri = (
        file_uris[-1] if explicit_primary and file_uris else file_uris[0] if file_uris else None
    )

    assert handle.ticker == "ANET"
    assert handle.document_id == document_id
    assert handle.form_type == expected_form_type
    assert handle.primary_file_uri == expected_primary_uri
    assert handle.file_uris == file_uris
    assert saved["ticker"] == "ANET"
    assert saved["document_id"] == document_id
    assert saved["internal_document_id"] == "trusted-internal-id"
    assert saved["form_type"] == expected_form_type
    assert saved["fiscal_year"] == fiscal_year
    assert saved["amended"] is amended
    assert saved["is_deleted"] is False
    assert saved["deleted_at"] is None
    assert saved["ingest_complete"] is True
    assert len(saved["files"]) == file_count
    assert repository.list_source_document_ids("ANET", source_kind) == [document_id]
    assert repository.has_source_storage_root("ANET", source_kind)
    assert repository.get_source_handle("ANET", document_id, source_kind).source_kind == (
        source_kind.value
    )
    if file_count:
        primary = repository.get_primary_file("ANET", document_id, source_kind)
        assert primary.uri == expected_primary_uri
        assert primary.content_type == "text/html"
    else:
        with pytest.raises(FileNotFoundError, match="no bound file"):
            repository.get_primary_file("ANET", document_id, source_kind)


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_update_without_file_input_preserves_existing_files(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    uri = f"local://ANET/{_source_directory(source_kind)}/annual/source.html"
    created = repository.create_source_document(
        _request(
            document_id="annual",
            file_entries=[{"name": "source.html", "uri": uri}],
            meta={"fiscal_year": 2025, "owner": "original"},
        ),
        source_kind,
    )

    updated = repository.update_source_document(
        _request(
            document_id="annual",
            form_type=None,
            meta={"owner": "updated"},
            internal_document_id="internal-updated",
        ),
        source_kind,
    )

    saved = repository.get_source_meta("ANET", "annual", source_kind)
    assert updated.primary_file_uri == created.primary_file_uri == uri
    assert updated.file_uris == [uri]
    assert saved["owner"] == "updated"
    assert saved["fiscal_year"] == 2025
    assert saved["internal_document_id"] == "internal-updated"
    assert saved["files"][0]["uri"] == uri


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_update_with_explicit_empty_file_entries_clears_existing_files(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    repository.create_source_document(
        _request(
            document_id="annual",
            file_entries=[
                {
                    "name": "source.html",
                    "uri": f"local://ANET/{_source_directory(source_kind)}/annual/source.html",
                }
            ],
        ),
        source_kind,
    )

    updated = repository.update_source_document(
        SourceDocumentUpsertRequest(
            ticker="ANET",
            document_id="annual",
            internal_document_id="internal-annual",
            file_entries=[],
            files=[FileObjectMeta(uri="local://ignored/ignored.html")],
        ),
        source_kind,
    )

    assert updated.primary_file_uri is None
    assert updated.file_uris == []
    assert repository.get_source_meta("ANET", "annual", source_kind)["files"] == []


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_delete_restore_and_reset_keep_document_state_consistent(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    for document_id in ("keep", "remove"):
        repository.create_source_document(_request(document_id=document_id), source_kind)

    state_change = SourceDocumentStateChangeRequest(
        ticker="ANET",
        document_id="remove",
        source_kind=source_kind.value,
    )
    repository.delete_source_document(state_change)
    deleted = repository.get_source_meta("ANET", "remove", source_kind)
    assert deleted["is_deleted"] is True
    assert deleted["deleted_at"]

    restored = repository.restore_source_document(state_change)
    restored_meta = repository.get_source_meta("ANET", "remove", source_kind)
    assert restored.document_id == "remove"
    assert restored_meta["is_deleted"] is False
    assert restored_meta["deleted_at"] is None

    repository.reset_source_document("ANET", "remove", source_kind)
    assert repository.list_source_document_ids("ANET", source_kind) == ["keep"]
    with pytest.raises(FileNotFoundError):
        repository.get_source_meta("ANET", "remove", source_kind)


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_create_conflict_and_update_missing_document_do_not_leave_partial_records(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    request = _request(document_id="existing")
    repository.create_source_document(request, source_kind)

    with pytest.raises(FileExistsError, match="document already exists"):
        repository.create_source_document(request, source_kind)
    with pytest.raises(FileNotFoundError, match="document does not exist"):
        repository.update_source_document(_request(document_id="missing"), source_kind)

    assert repository.list_source_document_ids("ANET", source_kind) == ["existing"]
    assert repository.get_source_meta("ANET", "existing", source_kind)["is_deleted"] is False


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_replace_source_meta_overwrites_fields_and_updates_source_metadata(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    repository.create_source_document(
        _request(document_id="replace", meta={"remove_me": "old", "owner": "old"}),
        source_kind,
    )

    repository.replace_source_meta(
        "ANET",
        "replace",
        source_kind,
        {"ticker": "ANET", "document_id": "replace", "owner": "new"},
    )

    saved = repository.get_source_meta("ANET", "replace", source_kind)
    assert saved == {"ticker": "ANET", "document_id": "replace", "owner": "new"}
    assert repository.list_source_document_ids("ANET", source_kind) == ["replace"]


def test_source_repository_rejects_missing_documents_and_invalid_source_kinds(
    tmp_path: Path,
) -> None:
    repository = _repository(tmp_path)
    with pytest.raises(FileNotFoundError, match="does not exist"):
        repository.get_source_handle("ANET", "missing", SourceKind.FILING)
    with pytest.raises(ValueError):
        repository.delete_source_document(
            SourceDocumentStateChangeRequest(
                ticker="ANET",
                document_id="missing",
                source_kind="unknown",
            )
        )


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_source_access_reads_named_and_primary_files_from_local_storage(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    source_directory = _source_directory(source_kind)
    primary_uri = f"local://ANET/{source_directory}/access/annual.html"
    extra_uri = f"local://ANET/{source_directory}/access/notes.txt"
    repository.create_source_document(
        SourceDocumentUpsertRequest(
            ticker="ANET",
            document_id="access",
            internal_document_id="internal-access",
            primary_document="annual.html",
            file_entries=[
                {"name": "annual.html", "uri": primary_uri, "size": 12},
                {"name": "notes.txt", "uri": extra_uri},
            ],
        ),
        source_kind,
    )
    primary_path = tmp_path / "portfolio" / "ANET" / source_directory / "access" / "annual.html"
    extra_path = primary_path.with_name("notes.txt")
    primary_path.write_bytes(b"annual report")
    extra_path.write_bytes(b"notes")

    primary = repository.get_primary_source("ANET", "access", source_kind)
    named = repository.get_source("ANET", "access", source_kind, "notes.txt")

    assert primary.uri == primary_uri
    assert primary.media_type == "text/html"
    assert primary.content_length == 12
    assert primary.open().read() == b"annual report"
    assert named.uri == extra_uri
    assert named.open().read() == b"notes"


def test_source_access_rejects_unknown_or_invalid_file_references(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    repository.create_source_document(
        _request(
            document_id="remote",
            file_entries=[{"name": "remote.html", "uri": "https://example.test/remote.html"}],
        ),
        SourceKind.FILING,
    )

    with pytest.raises(ValueError, match="unsupported URI scheme"):
        repository.get_source("ANET", "remote", SourceKind.FILING, "remote.html")
    with pytest.raises(FileNotFoundError, match="filename must not be empty"):
        repository.get_source("ANET", "remote", SourceKind.FILING, " ")
    with pytest.raises(FileNotFoundError, match="document_id=missing"):
        repository.get_primary_source("ANET", "missing", SourceKind.FILING)


def test_primary_file_rejects_malformed_and_unusable_file_metadata(tmp_path: Path) -> None:
    repository = _repository(tmp_path)
    repository.create_source_document(_request(document_id="malformed"), SourceKind.FILING)

    repository.replace_source_meta(
        "ANET", "malformed", SourceKind.FILING, {"files": {"name": "not-a-list"}}
    )
    with pytest.raises(ValueError, match="meta.files must be a list"):
        repository.get_primary_file("ANET", "malformed", SourceKind.FILING)

    repository.replace_source_meta("ANET", "malformed", SourceKind.FILING, {"files": ["bad"]})
    with pytest.raises(FileNotFoundError, match="no usable file entry"):
        repository.get_primary_file("ANET", "malformed", SourceKind.FILING)


def test_source_root_and_xbrl_queries_distinguish_absent_invalid_and_present_paths(
    tmp_path: Path,
) -> None:
    repository = _repository(tmp_path)
    assert not repository.has_source_storage_root("ANET", SourceKind.FILING)
    with pytest.raises(FileNotFoundError, match="filing directory does not exist"):
        repository.has_filing_xbrl_instance("ANET", "missing")

    repository.create_source_document(_request(document_id="annual"), SourceKind.FILING)
    assert repository.has_source_storage_root("ANET", SourceKind.FILING)
    assert not repository.has_filing_xbrl_instance("ANET", "annual")
    xbrl_file = (
        tmp_path / "portfolio" / "ANET" / "filings" / "annual" / "0000000000-25-000001_htm.xml"
    )
    xbrl_file.write_text("<xbrl/>", encoding="utf-8")
    assert repository.has_filing_xbrl_instance("ANET", "annual")

    root_file = tmp_path / "portfolio" / "ANET" / "materials"
    root_file.rmdir()
    root_file.write_text("not a directory", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="source root is not a directory"):
        repository.has_source_storage_root("ANET", SourceKind.MATERIAL)
    with pytest.raises(NotADirectoryError, match="filing path is not a directory"):
        repository.has_filing_xbrl_instance("ANET", "annual/0000000000-25-000001_htm.xml")


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_delete_restore_and_replace_missing_source_document_report_not_found(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    state_change = SourceDocumentStateChangeRequest(
        ticker="ANET",
        document_id="missing",
        source_kind=source_kind.value,
    )

    with pytest.raises(FileNotFoundError, match="document does not exist"):
        repository.delete_source_document(state_change)
    with pytest.raises(FileNotFoundError, match="document does not exist"):
        repository.restore_source_document(state_change)
    with pytest.raises(FileNotFoundError, match="does not exist"):
        repository.replace_source_meta("ANET", "missing", source_kind, {})


@pytest.mark.parametrize("source_kind", tuple(SourceKind))
def test_reset_removes_abnormal_file_at_document_directory_path(
    tmp_path: Path, source_kind: SourceKind
) -> None:
    repository = _repository(tmp_path)
    repository.create_source_document(_request(document_id="damaged"), source_kind)
    document_dir = tmp_path / "portfolio" / "ANET" / _source_directory(source_kind) / "damaged"
    for child in document_dir.iterdir():
        child.unlink()
    document_dir.rmdir()
    document_dir.write_text("unexpected file", encoding="utf-8")

    repository.reset_source_document("ANET", "damaged", source_kind)

    assert not document_dir.exists()
    assert repository.list_source_document_ids("ANET", source_kind) == []
