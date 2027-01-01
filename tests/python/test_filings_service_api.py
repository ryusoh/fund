"""Service-layer contract tests for filing navigation and structured data."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from scripts.filings.engine.exceptions import ToolArgumentError
from scripts.filings.fins.tools.service import FinsToolService


def _result_dict(result: object) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise AssertionError("service result must be a dictionary")
    return result


@pytest.fixture
def api_service(monkeypatch: pytest.MonkeyPatch) -> tuple[FinsToolService, SimpleNamespace]:
    processor = SimpleNamespace()
    service = FinsToolService(
        company_repository=MagicMock(),
        source_repository=MagicMock(),
        processed_repository=MagicMock(),
        processor_registry=MagicMock(),
    )
    monkeypatch.setattr(service, "_normalize_document_identity", lambda **_: ("ACME", "fil_123"))
    monkeypatch.setattr(service, "_get_or_create_processor", lambda **_: processor)
    monkeypatch.setattr(service, "_resolve_document_form_type", lambda **_: "10-K")
    monkeypatch.setattr(service, "_build_citation", lambda **_: {"document_id": "fil_123"})
    return service, processor


@pytest.mark.parametrize(
    ("page_no", "payload", "expected"),
    [
        (1, {}, ([], [], "", False, 0, True)),
        (2, {"sections": [{"ref": "s1"}]}, ([{"ref": "s1"}], [], "", False, 0, True)),
        (3, {"tables": [{"table_ref": "t1"}]}, ([], [{"table_ref": "t1"}], "", False, 0, True)),
        (4, {"text_preview": "preview"}, ([], [], "preview", False, 0, True)),
        (5, {"has_content": 1, "total_items": "2"}, ([], [], "", True, 2, True)),
        (6, {"sections": None, "tables": None}, ([], [], "", False, 0, True)),
        (7, {"supported": False}, ([], [], "", False, 0, False)),
    ],
)
def test_page_content_normalizes_processor_payload(
    api_service: tuple[FinsToolService, SimpleNamespace],
    page_no: int,
    payload: dict[str, Any],
    expected: tuple[list[Any], list[Any], str, bool, int, bool],
) -> None:
    service, processor = api_service
    processor.get_page_content = lambda requested: payload if requested == page_no else {}

    result = _result_dict(
        service.get_page_content(ticker="ACME", document_id="fil_123", page_no=page_no)
    )

    assert (
        result["sections"],
        result["tables"],
        result["text_preview"],
        result["has_content"],
        result["total_items"],
        result["supported"],
    ) == expected


@pytest.mark.parametrize("page_no", [0, -1, 1.5, "1", None])
def test_page_content_rejects_invalid_page_numbers(
    api_service: tuple[FinsToolService, SimpleNamespace], page_no: object
) -> None:
    service, _ = api_service

    with pytest.raises(ToolArgumentError, match="positive integer"):
        service.get_page_content(ticker="ACME", document_id="fil_123", page_no=page_no)  # type: ignore[arg-type]


def test_page_content_reports_unsupported_capability(
    api_service: tuple[FinsToolService, SimpleNamespace],
) -> None:
    service, _ = api_service

    result = _result_dict(service.get_page_content(ticker="ACME", document_id="fil_123", page_no=4))

    assert result["supported"] is False
    assert result["page_no"] == 4
    assert result["document_id"] == "fil_123"


@pytest.mark.parametrize(
    ("statement_type", "processor_type"),
    [
        ("balance_sheet", "balance_sheet"),
        (" income_statement ", "income_statement"),
        ("cash_flow", "cash_flow"),
    ],
)
def test_financial_statement_normalizes_type_and_preserves_processor_fields(
    api_service: tuple[FinsToolService, SimpleNamespace],
    statement_type: str,
    processor_type: str,
) -> None:
    service, processor = api_service
    calls: list[str] = []

    def get_statement(value: str) -> dict[str, Any]:
        calls.append(value)
        return {"statement_type": value, "rows": [{"label": "Revenue"}], "currency": "USD"}

    processor.get_financial_statement = get_statement
    result = _result_dict(
        service.get_financial_statement(
            ticker="ACME",
            document_id="fil_123",
            statement_type=statement_type,
        )
    )

    assert calls == [processor_type]
    assert result["statement_type"] == processor_type
    assert result["rows"] == [{"label": "Revenue"}]
    assert result["currency"] == "USD"
    assert result["citation"] == {"document_id": "fil_123"}


@pytest.mark.parametrize("statement_type", ["", " ", "\t"])
def test_financial_statement_rejects_empty_type(
    api_service: tuple[FinsToolService, SimpleNamespace], statement_type: str
) -> None:
    service, _ = api_service

    with pytest.raises(ToolArgumentError):
        service.get_financial_statement(
            ticker="ACME",
            document_id="fil_123",
            statement_type=statement_type,
        )


def test_financial_statement_reports_unsupported_capability(
    api_service: tuple[FinsToolService, SimpleNamespace],
) -> None:
    service, _ = api_service

    result = _result_dict(
        service.get_financial_statement(
            ticker="ACME",
            document_id="fil_123",
            statement_type="income_statement",
        )
    )

    assert result["supported"] is False
    assert result["statement_type"] == "income_statement"


@pytest.mark.parametrize(
    ("concepts", "expected"),
    [
        (["Revenue"], ["Revenue"]),
        ([" Revenue ", "Assets"], ["Revenue", "Assets"]),
        (["Revenue", "", "Revenue"], ["Revenue", "Revenue"]),
        (["\tAssets\t"], ["Assets"]),
    ],
)
def test_xbrl_query_normalizes_explicit_concepts_and_filters(
    api_service: tuple[FinsToolService, SimpleNamespace],
    concepts: list[str],
    expected: list[str],
) -> None:
    service, processor = api_service
    calls: list[dict[str, Any]] = []

    def query(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"facts": []}

    processor.query_xbrl_facts = query
    result = _result_dict(
        service.query_xbrl_facts(
            ticker="ACME",
            document_id="fil_123",
            concepts=concepts,
            statement_type=" balance_sheet ",
            period_end=" 2025-12-31 ",
            fiscal_period=" FY ",
        )
    )

    assert calls[0]["concepts"] == expected
    assert calls[0]["statement_type"] == "balance_sheet"
    assert calls[0]["period_end"] == "2025-12-31"
    assert calls[0]["fiscal_period"] == "FY"
    assert result["total"] == len(result["facts"]) == 0
    assert result["query_params"]["concepts"] == expected


@pytest.mark.parametrize("concepts", ["Revenue", (), {}, 42])
def test_xbrl_query_rejects_non_list_concepts(
    api_service: tuple[FinsToolService, SimpleNamespace], concepts: object
) -> None:
    service, _ = api_service

    with pytest.raises(ToolArgumentError, match="string array"):
        service.query_xbrl_facts(
            ticker="ACME",
            document_id="fil_123",
            concepts=concepts,  # type: ignore[arg-type]
        )


def test_xbrl_query_uses_default_concepts_when_processor_has_no_query_method(
    api_service: tuple[FinsToolService, SimpleNamespace],
) -> None:
    service, processor = api_service
    processor.xbrl_taxonomy = "us-gaap"

    result = _result_dict(service.query_xbrl_facts(ticker="ACME", document_id="fil_123"))

    assert result["supported"] is False
    assert result["concepts"]


TABLES = [
    {
        "table_ref": "t_b",
        "row_count": 4,
        "col_count": 2,
        "is_financial": False,
        "table_type": "layout",
        "headers": ["Description"],
        "section_ref": "s1",
        "page_no": 0,
    },
    {
        "table_ref": "t_a",
        "row_count": 3,
        "col_count": 2,
        "is_financial": True,
        "table_type": "financial",
        "headers": ["Revenue" * 12],
        "section_ref": "s2",
        "caption": "Income",
        "page_no": 2,
    },
    {
        "table_ref": "t_c",
        "row_count": 0,
        "col_count": 0,
        "table_type": "unknown",
        "headers": "not-a-list",
        "section_ref": None,
        "page_no": -2,
    },
]


@pytest.mark.parametrize(
    ("financial_only", "within_ref", "expected_refs"),
    [
        (False, None, ["t_a", "t_b", "t_c"]),
        (True, None, ["t_a"]),
        (False, "s1", ["t_b"]),
        (True, "s1", []),
        (False, "s2", ["t_a"]),
        (True, "s2", ["t_a"]),
        (False, "missing", []),
        (True, "missing", []),
    ],
)
def test_list_tables_filters_orders_and_normalizes_rows(
    api_service: tuple[FinsToolService, SimpleNamespace],
    financial_only: bool,
    within_ref: str | None,
    expected_refs: list[str],
) -> None:
    service, processor = api_service
    processor.list_tables = lambda: TABLES
    processor.get_section_title = lambda ref: {"s1": "Risk Factors", "s2": "Statements"}.get(ref)

    result = service.list_tables(
        ticker="ACME",
        document_id="fil_123",
        financial_only=financial_only,
        within_section_ref=within_ref,
    )

    assert [item["table_ref"] for item in result["tables"]] == expected_refs
    assert result["financial_count"] == sum(1 for item in result["tables"] if item["is_financial"])
    if "t_a" in expected_refs:
        table = next(item for item in result["tables"] if item["table_ref"] == "t_a")
        assert len(table["headers"][0]) == 80
        assert table["headers"][0].startswith("Revenue")
        assert table["page_no"] == 2
        assert table["within_section"] == {"ref": "s2", "title": "Statements"}


@pytest.mark.parametrize(
    ("data_format", "data", "expected_kind"),
    [
        ("records", [{"Revenue": 10}], "records"),
        ("markdown", "| Revenue |\n| --- |\n| 10 |", "markdown"),
        ("markdown", "not a table", "raw_text"),
        ("unknown", [{"Assets": 4}], "records"),
        ("unknown", "plain text", "raw_text"),
    ],
)
def test_get_table_shapes_supported_data_formats(
    api_service: tuple[FinsToolService, SimpleNamespace],
    data_format: str,
    data: Any,
    expected_kind: str,
) -> None:
    service, processor = api_service
    processor.read_table = lambda _ref: {
        "table_ref": "t1",
        "data_format": data_format,
        "data": data,
        "columns": ["Revenue"],
        "row_count": 1,
        "col_count": 1,
        "is_financial": True,
        "table_type": "financial",
        "section_ref": None,
        "caption": None,
    }

    result = service.get_table(ticker="ACME", document_id="fil_123", table_ref=" t1 ")

    assert result["data"]["kind"] == expected_kind
    assert result["table_ref"] == "t1"
    assert "page_no" not in result


def test_get_table_missing_reference_is_actionable(
    api_service: tuple[FinsToolService, SimpleNamespace],
) -> None:
    service, processor = api_service
    processor.read_table = MagicMock(side_effect=KeyError("unknown"))

    with pytest.raises(ToolArgumentError, match="copy the returned table_ref verbatim"):
        service.get_table(ticker="ACME", document_id="fil_123", table_ref="missing")
