"""Tests for the SEC filings adapter module (scripts.analysis.filings_adapter)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts.analysis.filings_adapter import (
    _extract_clean_search_keywords,
    _infer_fiscal_context,
    _select_sections,
    build_filings_service,
    estimate_token_count,
    export_chunks_manifest,
    extract_evidence_candidates,
    get_document_sections_tree,
    get_latest_annual_report,
    ingest_ticker,
    list_ticker_filings,
    main,
    read_filing_section,
    resolve_workspace,
    verify_claim_against_filing,
)


def test_infer_fiscal_context_annual() -> None:
    assert _infer_fiscal_context("2026-05-29", 5, "10-K") == (2026, "FY")


def test_infer_fiscal_context_quarters() -> None:
    # AEHR: FY ends ~May; Q3 FY2026 report dated 2026-02-27
    assert _infer_fiscal_context("2026-02-27", 5, "10-Q") == (2026, "Q3")
    # Calendar-year company: Q1 report dated March
    assert _infer_fiscal_context("2026-03-31", 12, "10-Q") == (2026, "Q1")
    # June year-end company: September report is Q1 of the next fiscal year
    assert _infer_fiscal_context("2026-09-30", 6, "10-Q") == (2027, "Q1")


def test_infer_fiscal_context_empty_date() -> None:
    assert _infer_fiscal_context("", 12, "10-Q") == (None, None)


def test_resolve_workspace(tmp_path: Path, monkeypatch) -> None:
    # 1. Override takes highest precedence
    custom = tmp_path / "custom_ws"
    ws = resolve_workspace(custom)
    assert ws == custom
    assert custom.exists()

    # 2. Environment variable
    env_ws = tmp_path / "env_ws"
    monkeypatch.setenv("FILINGS_WORKSPACE", str(env_ws))
    assert resolve_workspace() == env_ws
    assert env_ws.exists()

    # 3. Default fallback
    monkeypatch.delenv("FILINGS_WORKSPACE", raising=False)
    default_ws = resolve_workspace()
    assert isinstance(default_ws, Path)


def test_build_filings_service(tmp_path: Path) -> None:
    service = build_filings_service(tmp_path)
    assert service is not None
    assert hasattr(service, "list_documents")


def test_estimate_token_count() -> None:
    assert estimate_token_count("") == 1
    assert estimate_token_count("abc") == 1
    assert estimate_token_count("12345678") == 2
    assert estimate_token_count("a" * 100) == 25


def test_extract_clean_search_keywords() -> None:
    claim = "Two of our customers accounted for 26% and 16% of total revenue in 2025"
    keywords = _extract_clean_search_keywords(claim)
    assert "Two" in keywords
    assert "customers" in keywords
    assert "revenue" in keywords
    assert "of" not in keywords.split()
    assert "in" not in keywords.split()


def test_list_ticker_filings_and_latest_annual() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [
            {
                "document_id": "doc1",
                "filing_date": "2024-02-15",
                "fiscal_period": "FY",
                "document_type": "annual_report",
            },
            {
                "document_id": "doc2",
                "filing_date": "2025-02-15",
                "fiscal_period": "FY",
                "document_type": "annual_report",
            },
            {
                "document_id": "doc3",
                "filing_date": "2024-08-10",
                "fiscal_period": "Q2",
                "document_type": "quarterly_report",
            },
        ]
    }

    docs = list_ticker_filings(mock_service, "ANET")
    assert len(docs) == 3
    # Sorted newest first
    assert docs[0]["document_id"] == "doc2"

    latest = get_latest_annual_report(mock_service, "ANET")
    assert latest is not None
    assert latest["document_id"] == "doc2"

    # Fallback when no annual reports
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc_q", "document_type": "quarterly_report"}]
    }
    fallback = get_latest_annual_report(mock_service, "ANET")
    assert fallback is not None
    assert fallback["document_id"] == "doc_q"


def test_get_document_sections_tree() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.get_document_sections.return_value = {
        "ticker": "ANET",
        "document_id": "doc1",
        "sections": [{"ref": "s_0001", "title": "Overview"}],
    }

    res = get_document_sections_tree(mock_service, "ANET")
    assert res["document_id"] == "doc1"
    assert len(res["sections"]) == 1

    # Empty filings fallback
    mock_service.list_documents.return_value = {"documents": []}
    res_empty = get_document_sections_tree(mock_service, "ANET")
    assert res_empty["document_id"] is None


def test_read_filing_section() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.read_section.return_value = {
        "content": "Sample content text.",
        "citation": {"heading": "Overview"},
    }

    sec = read_filing_section(mock_service, "ANET", "s_0001")
    assert sec["content"] == "Sample content text."
    assert sec["citation"]["heading"] == "Overview"

    # No doc found error
    mock_service.list_documents.return_value = {"documents": []}
    sec_err = read_filing_section(mock_service, "ANET", "s_0001")
    assert "error" in sec_err


def test_export_chunks_manifest(tmp_path: Path) -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.get_document_sections.return_value = {
        "ticker": "ANET",
        "document_id": "doc1",
        "sections": [
            {"ref": "s_0001", "title": "Item 1 - Business", "item": "Item 1", "topic": "business"},
            {"ref": "s_0002", "title": "Short", "item": None, "topic": "general"},
            {"ref": "s_err", "title": "Fails", "item": None, "topic": "general"},
            {"ref": None, "title": "No Ref"},
        ],
    }

    def mock_read(ticker, document_id, ref):
        if ref == "s_0001":
            return {
                "content": "This is a substantial business description section that exceeds the min length threshold.",
                "citation": {"form_type": "10-K", "fiscal_year": 2025, "filing_date": "2026-02-15"},
                "content_word_count": 13,
            }
        if ref == "s_err":
            raise RuntimeError("Read failure")
        return {"content": "Tiny", "citation": {}}

    mock_service.read_section.side_effect = mock_read

    out_file = tmp_path / "manifest.json"
    chunks = export_chunks_manifest(
        mock_service, "ANET", "doc1", min_chars=30, output_path=out_file
    )

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk["chunk_id"] == "sec:ANET:doc1:s_0001"
    assert "Item 1" in chunk["heading"]
    assert "FY2025" in chunk["locator"]
    assert chunk["token_count"] > 1

    # Verify file output
    assert out_file.exists()
    saved = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(saved) == 1
    assert saved[0]["chunk_id"] == chunk["chunk_id"]

    # When no document exists
    mock_service.list_documents.return_value = {"documents": []}
    assert export_chunks_manifest(mock_service, "UNKNOWN") == []


def test_verify_claim_against_filing() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.search_document.return_value = {
        "total_matches": 6,
        "matches": [
            {
                "section": {"ref": "s_0002_c06", "title": "Our Customers"},
                "is_exact_phrase": True,
                "evidence": {
                    "matched_text": "represented 26% and 16% of our total revenue",
                    "context": "Sales to these two customers represented 26% and 16% of our total revenue.",
                },
            }
        ],
        "citation": {"accession_no": "0001596532-26-000013"},
    }

    res = verify_claim_against_filing(
        mock_service, "ANET", "Two customers represented 26% and 16% of revenue"
    )
    assert res["verified"] is True
    assert res["confidence"] >= 0.90
    assert len(res["evidence_spans"]) == 1
    assert res["evidence_spans"][0]["section_ref"] == "s_0002_c06"

    # Partial matches (no exact phrase, anchored distinctive terms)
    mock_service.search_document.return_value = {
        "total_matches": 2,
        "matches": [
            {
                "section": {"ref": "s_1", "title": "Some Topic"},
                "is_exact_phrase": False,
                "evidence": {"matched_text": "some topic", "context": "Some topic discussed."},
            }
        ],
    }
    res_partial = verify_claim_against_filing(mock_service, "ANET", "some topic query")
    assert res_partial["verified"] is True
    assert res_partial["confidence"] == 0.60
    assert res_partial["term_coverage"] >= 0.50

    # Partial matches with unanchored boilerplate (< 50% distinctive terms)
    mock_service.search_document.return_value = {
        "total_matches": 2,
        "matches": [
            {
                "section": {"ref": "s_1", "title": "Boilerplate"},
                "is_exact_phrase": False,
                "evidence": {"matched_text": "foo", "context": "bar"},
            }
        ],
    }
    res_unanchored = verify_claim_against_filing(mock_service, "ANET", "some topic query")
    assert res_unanchored["verified"] is True
    assert res_unanchored["confidence"] == 0.40
    assert res_unanchored["term_coverage"] == 0.0

    # No matches found
    mock_service.search_document.return_value = {"total_matches": 0, "matches": []}
    res_none = verify_claim_against_filing(mock_service, "ANET", "nonexistent phrase")
    assert res_none["verified"] is False
    assert res_none["confidence"] == 0.0

    # Empty search query
    res_empty_q = verify_claim_against_filing(mock_service, "ANET", "the in on at")
    assert res_empty_q["verified"] is False

    # No document found
    mock_service.list_documents.return_value = {"documents": []}
    res_no_doc = verify_claim_against_filing(mock_service, "UNKNOWN", "some claim")
    assert res_no_doc["verified"] is False


def _verify_with_matches(matches: list, total: int) -> dict:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.search_document.return_value = {"total_matches": total, "matches": matches}
    return verify_claim_against_filing(
        mock_service, "ANET", "Backlog was $80.6 million at May 29, 2026"
    )


def _span(ref: str, title: str, context: str, exact: bool = False) -> dict:
    return {
        "section": {"ref": ref, "title": title},
        "is_exact_phrase": exact,
        "evidence": {"matched_text": "backlog", "context": context},
    }


def test_verify_reranks_numeric_span_first() -> None:
    matches = [
        _span("s_cover", "Cover Page", "Backlog discussion and annual report highlights."),
        _span("s_backlog", "BACKLOG", "Backlog was $80.6 million as of the fiscal year end."),
    ]
    res = _verify_with_matches(matches, total=6)
    assert res["evidence_spans"][0]["section_ref"] == "s_backlog"
    assert res["numbers_anchored"] is True
    assert res["confidence"] == 0.80


def test_verify_caps_confidence_when_numbers_unanchored() -> None:
    matches = [
        _span(f"s_{i}", f"Topic {i}", "Backlog in million dollar terms discussed in May.")
        for i in range(6)
    ]
    res = _verify_with_matches(matches, total=6)
    assert res["verified"] is True
    assert res["numbers_anchored"] is False
    assert res["term_coverage"] >= 0.50
    assert res["confidence"] == 0.60  # would be 0.80 on count alone


def test_verify_non_numeric_claim_unchanged() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    matches = [_span(f"s_{i}", f"Topic {i}", "Demand softness discussion.") for i in range(6)]
    mock_service.search_document.return_value = {"total_matches": 6, "matches": matches}
    res = verify_claim_against_filing(mock_service, "ANET", "demand softness in electric vehicles")
    assert res["confidence"] == 0.80
    assert res["numbers_anchored"] is True
    assert res["term_coverage"] == 0.5
    assert res["missing_terms"] == ["electric", "vehicles"]


def test_verify_reranks_distinctive_terms_and_flags_boilerplate() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.search_document.return_value = {
        "total_matches": 6,
        "matches": [
            _span("s_law", "Foreign Investment Law", "The Foreign Investment Law applies."),
            _span(
                "s_owner",
                "Principal Shareholders",
                "Walnut Street Investment, Ltd. is controlled by Steam Water Limited and Zheng Huang.",
            ),
        ],
    }
    res = verify_claim_against_filing(
        mock_service,
        "PDD",
        "Walnut Street Investment, Ltd. Steam Water Limited Zheng Huang",
    )
    assert res["evidence_spans"][0]["section_ref"] == "s_owner"
    assert res["term_coverage"] == 1.0
    assert res["missing_terms"] == []


def test_cli_verify_prints_unanchored_warning(monkeypatch, capsys) -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.search_document.return_value = {
        "total_matches": 5,
        "matches": [_span("s_law", "Foreign Investment Law", "Investment limited clause.")],
    }
    with patch("scripts.analysis.filings_adapter.build_filings_service", return_value=mock_service):
        monkeypatch.setattr(
            "sys.argv",
            [
                "filings_adapter",
                "verify",
                "--ticker",
                "PDD",
                "--claim",
                "Walnut Street Investment, Ltd. Colin Huang",
            ],
        )
        main()
    out = capsys.readouterr().out
    assert "confidence: 40%" in out
    assert "Warning: term_coverage=" in out
    assert "walnut" in out
    assert "colin" in out


def test_extract_evidence_candidates() -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "annual_report"}]
    }
    mock_service.get_document_sections.return_value = {
        "ticker": "ANET",
        "document_id": "doc1",
        "sections": [
            {
                "ref": "s_0003_c12",
                "title": "Risks Related to Supply Chain",
                "topic": "risk_factors",
            },
            {"ref": "s_0002_c06", "title": "Our Customers", "topic": "business"},
            {"ref": "s_0002_c10", "title": "Product Overview", "topic": "business"},
            {"ref": "s_err", "title": "Customer Error", "topic": "business"},
            {"ref": "s_ignored", "title": "Unrelated Notice", "topic": "general"},
        ],
    }

    def mock_read(ticker, document_id, ref):
        if ref == "s_0003_c12":
            return {
                "content": "Single source suppliers present inventory and delivery disruption risks to manufacturing. Disruption could harm operations.",
                "citation": {
                    "form_type": "10-K",
                    "filing_date": "2026-02-15",
                    "accession_no": "0001",
                },
            }
        if ref == "s_0002_c06":
            return {
                "content": "Two customers represented 26% and 16% of our total revenue in 2025. Other customers diversified across enterprise.",
                "citation": {
                    "form_type": "10-K",
                    "filing_date": "2026-02-15",
                    "accession_no": "0001",
                },
            }
        if ref == "s_0002_c10":
            return {
                "content": "Short description.",
                "citation": {},
            }
        raise RuntimeError("Section read failure")

    mock_service.read_section.side_effect = mock_read

    cands = extract_evidence_candidates(mock_service, "ANET", "doc1")
    assert len(cands) == 2
    assert any(c["direction"] == "bearish" for c in cands)
    assert any(c["direction"] == "neutral" for c in cands)
    assert all("claim" in c and "source_url" in c for c in cands)

    # When no document exists
    mock_service.list_documents.return_value = {"documents": []}
    assert extract_evidence_candidates(mock_service, "UNKNOWN") == []


def test_cli_subcommands(capsys, monkeypatch, tmp_path: Path) -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [
            {
                "document_id": "doc1",
                "form_type": "10-K",
                "fiscal_year": 2025,
                "filing_date": "2026-02-17",
            }
        ]
    }
    mock_service.get_document_sections.return_value = {
        "ticker": "ANET",
        "document_id": "doc1",
        "sections": [{"ref": "s_1", "title": "Item 1", "level": 1, "topic": "business"}],
    }
    mock_service.read_section.return_value = {
        "content": "Full section text content for testing purposes.",
        "citation": {
            "form_type": "10-K",
            "fiscal_year": 2025,
            "filing_date": "2026-02-17",
            "heading": "Item 1",
        },
    }
    mock_service.search_document.return_value = {
        "total_matches": 1,
        "matches": [
            {
                "section": {"ref": "s_1", "title": "Item 1"},
                "is_exact_phrase": True,
                "evidence": {
                    "matched_text": "text content",
                    "context": "Full section text content.",
                },
            }
        ],
        "citation": {"form_type": "10-K"},
    }

    with patch("scripts.analysis.filings_adapter.build_filings_service", return_value=mock_service):
        # 1. list
        monkeypatch.setattr("sys.argv", ["filings_adapter", "list", "--ticker", "ANET"])
        main()
        out = capsys.readouterr().out
        assert "Filings for ANET" in out
        assert "doc1" in out

        # 2. sections
        monkeypatch.setattr("sys.argv", ["filings_adapter", "sections", "--ticker", "ANET"])
        main()
        out = capsys.readouterr().out
        assert "Sections for ANET" in out
        assert "Item 1" in out

        # 3. read
        monkeypatch.setattr(
            "sys.argv", ["filings_adapter", "read", "--ticker", "ANET", "--ref", "s_1"]
        )
        main()
        out = capsys.readouterr().out
        assert "=== Item 1 (s_1) ===" in out
        assert "Full section text content" in out

        # 4. export-manifest
        out_file = tmp_path / "cli_manifest.json"
        monkeypatch.setattr(
            "sys.argv",
            ["filings_adapter", "export-manifest", "--ticker", "ANET", "--out", str(out_file)],
        )
        main()
        out = capsys.readouterr().out
        assert "Exported" in out

        # 5. verify
        monkeypatch.setattr(
            "sys.argv", ["filings_adapter", "verify", "--ticker", "ANET", "--claim", "text content"]
        )
        main()
        out = capsys.readouterr().out
        assert "Verification: PASS" in out

        # 6. candidates
        monkeypatch.setattr("sys.argv", ["filings_adapter", "candidates", "--ticker", "ANET"])
        main()
        out = capsys.readouterr().out
        assert "evidence candidates" in out


def _build_ingest_mocks() -> tuple[MagicMock, MagicMock]:
    downloader = MagicMock()
    downloader.normalize_ticker.side_effect = lambda t: t.strip().upper()
    downloader.resolve_company = AsyncMock(
        return_value=("1040470", "AEHR TEST SYSTEMS", "0001040470")
    )
    downloader.fetch_submissions = AsyncMock(
        return_value={
            "filings": {
                "recent": {
                    "form": ["10-Q", "10-K", "8-K"],
                    "accessionNumber": [
                        "0001654954-26-003348",
                        "0001654954-26-006919",
                        "0001654954-26-009999",
                    ],
                    "primaryDocument": ["aehr_10q.htm", "aehr_10k.htm", "aehr_8k.htm"],
                    "filingDate": ["2026-04-08", "2026-07-27", "2026-09-01"],
                    "reportDate": ["2026-02-27", "2026-05-29", "2026-08-31"],
                }
            }
        }
    )
    downloader.list_filing_files = AsyncMock(return_value=[MagicMock(name="descriptor")])

    async def _fake_download(remote_files, overwrite, store_file, primary_document):
        store_file("aehr_10k.htm", b"<html/>")
        return []

    downloader.download_files = AsyncMock(side_effect=_fake_download)
    downloader.close = AsyncMock()
    file_store = MagicMock()
    file_store.put_object.side_effect = lambda key, stream: {"key": key}
    return downloader, file_store


def test_ingest_ticker(tmp_path: Path) -> None:
    downloader, file_store = _build_ingest_mocks()
    with (
        patch("scripts.analysis.filings_adapter.SecDownloader", return_value=downloader),
        patch("scripts.analysis.filings_adapter.LocalFileStore", return_value=file_store),
        patch("scripts.analysis.filings_adapter.FsCompanyMetaRepository"),
        patch("scripts.analysis.filings_adapter.FsSourceDocumentRepository") as mock_source_repo,
    ):
        mock_source_repo.return_value.list_source_document_ids.return_value = []
        ingested = ingest_ticker("aehr", workspace_root=tmp_path)

    assert [d["form_type"] for d in ingested] == ["10-Q", "10-K"]
    ten_k = next(d for d in ingested if d["form_type"] == "10-K")
    assert ten_k["document_id"] == "fil_0001654954-26-006919"
    assert ten_k["fiscal_year"] == 2026
    assert ten_k["fiscal_period"] == "FY"
    assert ten_k["action"] == "created"
    ten_q = next(d for d in ingested if d["form_type"] == "10-Q")
    assert ten_q["fiscal_period"] == "Q3"
    downloader.close.assert_awaited_once()
    assert mock_source_repo.return_value.create_source_document.call_count == 2


def test_ingest_ticker_updates_existing(tmp_path: Path) -> None:
    downloader, file_store = _build_ingest_mocks()
    with (
        patch("scripts.analysis.filings_adapter.SecDownloader", return_value=downloader),
        patch("scripts.analysis.filings_adapter.LocalFileStore", return_value=file_store),
        patch("scripts.analysis.filings_adapter.FsCompanyMetaRepository"),
        patch("scripts.analysis.filings_adapter.FsSourceDocumentRepository") as mock_source_repo,
    ):
        mock_source_repo.return_value.list_source_document_ids.return_value = [
            "fil_0001654954-26-006919"
        ]
        ingested = ingest_ticker("aehr", workspace_root=tmp_path)

    actions = {d["form_type"]: d["action"] for d in ingested}
    assert actions == {"10-Q": "created", "10-K": "updated"}
    repo = mock_source_repo.return_value
    assert repo.create_source_document.call_count == 1
    assert repo.update_source_document.call_count == 1


def test_ingest_ticker_no_matching_forms(tmp_path: Path) -> None:
    downloader, file_store = _build_ingest_mocks()
    with (
        patch("scripts.analysis.filings_adapter.SecDownloader", return_value=downloader),
        patch("scripts.analysis.filings_adapter.LocalFileStore", return_value=file_store),
        patch("scripts.analysis.filings_adapter.FsCompanyMetaRepository"),
        patch("scripts.analysis.filings_adapter.FsSourceDocumentRepository"),
    ):
        assert ingest_ticker("aehr", forms=("20-F",), workspace_root=tmp_path) == []
    downloader.close.assert_awaited_once()


def test_cli_list_shows_document_type(capsys, monkeypatch) -> None:
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [
            {
                "document_id": "doc1",
                "document_type": "annual_report",
                "fiscal_year": 2025,
                "filing_date": "2026-02-17",
            }
        ]
    }
    with patch("scripts.analysis.filings_adapter.build_filings_service", return_value=mock_service):
        monkeypatch.setattr("sys.argv", ["filings_adapter", "list", "--ticker", "ANET"])
        main()
    out = capsys.readouterr().out
    assert "annual" in out
    assert "N/A" not in out


def test_cli_ingest_dispatch(capsys, monkeypatch, tmp_path: Path) -> None:
    with patch(
        "scripts.analysis.filings_adapter.ingest_ticker",
        return_value=[
            {
                "form_type": "10-K",
                "document_id": "fil_1",
                "filing_date": "2026-07-27",
                "report_date": "2026-05-29",
                "fiscal_year": 2026,
                "fiscal_period": "FY",
            }
        ],
    ) as mock_ingest:
        monkeypatch.setattr("sys.argv", ["filings_adapter", "ingest", "--ticker", "AEHR"])
        main()
    out = capsys.readouterr().out
    assert "Ingested 1 filing(s) for AEHR" in out
    mock_ingest.assert_called_once()


def test_select_sections_filtering_and_limits() -> None:
    sections = [
        {"ref": f"s_{i:02d}", "title": f"Section {i}", "topic": "general"} for i in range(30)
    ]
    sections[27] = {
        "ref": "s_27_eq",
        "title": "Gains and Losses on Equity Securities",
        "topic": "financial_statements",
    }

    default_items, default_total = _select_sections(sections)
    assert len(default_items) == 25
    assert default_total == 30

    all_items, all_total = _select_sections(sections, show_all=True)
    assert len(all_items) == 30
    assert all_total == 30

    filtered_items, filtered_total = _select_sections(sections, query="EQUITY")
    assert filtered_total == 1
    assert [s["ref"] for s in filtered_items] == ["s_27_eq"]


def test_cli_sections_flags(capsys, monkeypatch) -> None:
    sections = [
        {"ref": f"s_{i:02d}", "title": f"Section {i}", "level": 1, "topic": "general"}
        for i in range(30)
    ]
    sections[28] = {
        "ref": "s_28_eq",
        "title": "Gains on Equity Securities",
        "level": 2,
        "topic": "financial_statements",
    }
    mock_service = MagicMock()
    mock_service.list_documents.return_value = {
        "documents": [{"document_id": "doc1", "document_type": "quarterly_report"}]
    }
    mock_service.get_document_sections.return_value = {
        "ticker": "GOOG",
        "document_id": "doc1",
        "sections": sections,
    }

    with patch("scripts.analysis.filings_adapter.build_filings_service", return_value=mock_service):
        monkeypatch.setattr("sys.argv", ["filings_adapter", "sections", "--ticker", "GOOG"])
        main()
        out_default = capsys.readouterr().out
        assert "showing 25 of 30; pass --all" in out_default
        assert "s_28_eq" not in out_default

        monkeypatch.setattr(
            "sys.argv", ["filings_adapter", "sections", "--ticker", "GOOG", "--all"]
        )
        main()
        out_all = capsys.readouterr().out
        assert "s_28_eq" in out_all
        assert "showing 25 of 30" not in out_all

        monkeypatch.setattr(
            "sys.argv", ["filings_adapter", "sections", "--ticker", "GOOG", "--limit", "5"]
        )
        main()
        out_limit = capsys.readouterr().out
        assert "showing 5 of 30" in out_limit

        monkeypatch.setattr(
            "sys.argv", ["filings_adapter", "sections", "--ticker", "GOOG", "--filter", "equity"]
        )
        main()
        out_filter = capsys.readouterr().out
        assert "1 matching of 30 items" in out_filter
        assert "s_28_eq" in out_filter


def test_ingest_8k_collects_exhibit_99_1(tmp_path: Path) -> None:
    from scripts.filings.fins.downloaders.sec_downloader import RemoteFileDescriptor

    downloader = MagicMock()
    downloader.normalize_ticker.side_effect = lambda t: t.upper()
    downloader.resolve_company = AsyncMock(
        return_value=("0001654954", "Aehr Test Systems", "0001654954")
    )
    downloader.fetch_submissions = AsyncMock(
        return_value={
            "filings": {
                "recent": {
                    "form": ["8-K"],
                    "filingDate": ["2026-07-10"],
                    "reportDate": ["2026-07-10"],
                    "accessionNumber": ["0001654954-26-000111"],
                    "primaryDocument": ["aehr8k.htm"],
                }
            }
        }
    )
    downloader.list_filing_files = AsyncMock(
        return_value=[
            RemoteFileDescriptor(
                name="aehr8k.htm",
                source_url="https://www.sec.gov/Archives/edgar/data/1654954/000165495426000111/aehr8k.htm",
                http_etag=None,
                http_last_modified=None,
                remote_size=1000,
            )
        ]
    )
    downloader._try_fetch_index_items = AsyncMock(
        return_value=[
            {"name": "aehr8k.htm", "type": "8-K"},
            {"name": "ex99_1.htm", "type": "EX-99.1"},
        ]
    )
    downloader.download_files = AsyncMock(return_value=None)
    downloader.close = AsyncMock(return_value=None)

    file_store = MagicMock()
    with (
        patch("scripts.analysis.filings_adapter.SecDownloader", return_value=downloader),
        patch("scripts.analysis.filings_adapter.LocalFileStore", return_value=file_store),
        patch("scripts.analysis.filings_adapter.FsCompanyMetaRepository"),
        patch("scripts.analysis.filings_adapter.FsSourceDocumentRepository") as mock_repo,
    ):
        mock_repo.return_value.list_source_document_ids.return_value = []
        ingested = ingest_ticker("aehr", forms=("8-K",), workspace_root=tmp_path)

    assert len(ingested) == 1
    remote_files = downloader.download_files.call_args.kwargs["remote_files"]
    assert [f.name for f in remote_files] == ["aehr8k.htm", "ex99_1.htm"]


def test_large_html_fallback_sections_read_verify(tmp_path: Path) -> None:
    filing_dir = tmp_path / "portfolio" / "CBRS" / "filings" / "fil_0001"
    filing_dir.mkdir(parents=True)
    (filing_dir / "s1.htm").write_text(
        "<html><body><h1>Business</h1>"
        "<p>Cerebras recorded revenue of $136.4 million in 2024 with 87% concentration.</p>"
        "</body></html>",
        encoding="utf-8",
    )

    mock_service = MagicMock()
    mock_service._adapter_workspace = tmp_path
    mock_service.get_document_sections.side_effect = ValueError("no usable processor found: s1.htm")
    mock_service.read_section.side_effect = ValueError("no usable processor found: s1.htm")
    mock_service.search_document.side_effect = ValueError("no usable processor found: s1.htm")

    sec_tree = get_document_sections_tree(mock_service, "CBRS", document_id="fil_0001")
    assert sec_tree["citation"]["fallback"] == "raw_html"
    assert len(sec_tree["sections"]) == 1
    ref = sec_tree["sections"][0]["ref"]
    assert ref.startswith("raw_")

    section_body = read_filing_section(mock_service, "CBRS", ref, document_id="fil_0001")
    assert "136.4 million" in section_body["content"]

    verify_res = verify_claim_against_filing(
        mock_service,
        "CBRS",
        "Cerebras recorded revenue of $136.4 million in 2024",
        document_id="fil_0001",
    )
    assert verify_res["verified"] is True
    assert verify_res["confidence"] >= 0.60
    assert verify_res["numbers_anchored"] is True
    assert verify_res["citation"]["fallback"] == "raw_html"


def test_main_handles_broken_pipe_silently(monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts.analysis import filings_adapter

    monkeypatch.setattr("sys.argv", ["filings_adapter", "list", "--ticker", "GOOG"])
    monkeypatch.setattr(filings_adapter, "build_filings_service", lambda _ws: MagicMock())
    monkeypatch.setattr(filings_adapter, "list_ticker_filings", lambda _svc, _t: [])
    monkeypatch.setattr(
        "builtins.print",
        MagicMock(side_effect=BrokenPipeError(32, "Broken pipe")),
    )

    filings_adapter.main()
