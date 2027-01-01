"""Exhaustive document-list filtering across the supported filings contract."""

from __future__ import annotations

from itertools import product
from typing import Any
from unittest.mock import MagicMock

import pytest

from scripts.filings.engine.exceptions import ToolArgumentError
from scripts.filings.fins.tools.service import FinsToolService

DOCUMENT_TYPES = (
    "annual_report",
    "semi_annual_report",
    "quarterly_report",
    "current_report",
    "proxy",
    "ownership",
    "earnings_call",
    "earnings_presentation",
    "corporate_governance",
    "material",
    "other",
)
FISCAL_YEARS = tuple(range(2015, 2025))
FISCAL_PERIODS = ("FY", "Q1", "Q2", "Q3", "Q4")
DOCUMENT_CASES = list(product(DOCUMENT_TYPES, FISCAL_YEARS, FISCAL_PERIODS))

SOURCE_METADATA = {
    "annual_report": ("10-K", "filing"),
    "semi_annual_report": ("H1", "filing"),
    "quarterly_report": ("10-Q", "filing"),
    "current_report": ("8-K", "filing"),
    "proxy": ("DEF 14A", "filing"),
    "ownership": ("SC 13D", "filing"),
    "earnings_call": ("EARNINGS_CALL", "material"),
    "earnings_presentation": ("EARNINGS_PRESENTATION", "material"),
    "corporate_governance": ("CORPORATE_GOVERNANCE", "material"),
    "material": ("OTHER_MATERIAL", "material"),
    "other": ("UNKNOWN_FORM", "filing"),
}


def _documents() -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = []
    for document_type, fiscal_year, fiscal_period in DOCUMENT_CASES:
        form_type, source_kind = SOURCE_METADATA[document_type]
        documents.append(
            {
                "document_id": f"{document_type}:{fiscal_year}:{fiscal_period}",
                "form_type": form_type,
                "source_kind": source_kind,
                "fiscal_year": fiscal_year,
                "fiscal_period": fiscal_period,
                "amended": False,
                "has_financial_data": None,
            }
        )
    return documents


@pytest.fixture
def listing_service(monkeypatch: pytest.MonkeyPatch) -> FinsToolService:
    service = FinsToolService(
        company_repository=MagicMock(),
        source_repository=MagicMock(),
        processed_repository=MagicMock(),
        processor_registry=MagicMock(),
    )
    monkeypatch.setattr(service, "_resolve_canonical_ticker", lambda **_: "ACME")
    monkeypatch.setattr(service, "_read_company_info", lambda _ticker: ("Acme Corp", "NASDAQ"))
    monkeypatch.setattr(service, "_collect_source_documents", lambda _ticker: _documents())
    return service


@pytest.mark.parametrize(("document_type", "fiscal_year", "fiscal_period"), DOCUMENT_CASES)
def test_list_documents_matches_each_type_year_period_intersection(
    listing_service: FinsToolService,
    document_type: str,
    fiscal_year: int,
    fiscal_period: str,
) -> None:
    result = listing_service.list_documents(
        ticker="ACME",
        document_types=[document_type],
        fiscal_years=[fiscal_year],
        fiscal_periods=[fiscal_period],
    )

    assert result["total"] == len(DOCUMENT_CASES)
    assert result["matched"] == 1
    assert result["match_status"] == "ok"
    matched = result["documents"][0]
    assert matched["document_id"] == f"{document_type}:{fiscal_year}:{fiscal_period}"
    assert matched["document_type"] == document_type
    assert matched["fiscal_year"] == fiscal_year
    assert matched["fiscal_period"] == fiscal_period
    assert "form_type" not in matched


def test_empty_filters_preserve_all_documents(listing_service: FinsToolService) -> None:
    result = listing_service.list_documents(
        ticker="ACME",
        document_types=[],
        fiscal_years=[],
        fiscal_periods=[],
    )

    assert result["filters"] == {
        "document_types": None,
        "fiscal_years": [],
        "fiscal_periods": None,
    }
    assert result["total"] == result["matched"] == len(DOCUMENT_CASES)
    assert result["match_status"] == "ok"


def test_document_type_filter_is_lenient_and_deduplicated(
    listing_service: FinsToolService,
) -> None:
    result = listing_service.list_documents(
        ticker="ACME",
        document_types=[" invalid ", "annual_report", "annual_report"],
    )

    assert result["filters"]["document_types"] == ["annual_report"]
    assert result["matched"] == len(FISCAL_YEARS) * len(FISCAL_PERIODS)
    assert {item["document_type"] for item in result["documents"]} == {"annual_report"}


def test_no_match_suggestion_reports_available_types(
    listing_service: FinsToolService,
) -> None:
    result = listing_service.list_documents(
        ticker="ACME",
        document_types=["ownership"],
        fiscal_years=[2099],
    )

    assert result["documents"] == []
    assert result["match_status"] == "no_match"
    assert result["suggestion"] == {
        "action": "broaden_filter",
        "available_document_types": sorted(DOCUMENT_TYPES),
        "reason": "no_documents_matched_document_types",
    }


def test_recommendations_use_unfiltered_document_set(
    listing_service: FinsToolService,
) -> None:
    unfiltered = listing_service.list_documents(ticker="ACME")
    filtered = listing_service.list_documents(
        ticker="ACME",
        document_types=["proxy"],
        fiscal_years=[2024],
        fiscal_periods=["FY"],
    )

    assert filtered["documents"][0]["document_type"] == "proxy"
    assert filtered["recommended_documents"] == unfiltered["recommended_documents"]


@pytest.mark.parametrize("invalid", [(), "annual_report", {"annual_report"}])
def test_document_type_filter_rejects_non_list_arguments(
    listing_service: FinsToolService,
    invalid: object,
) -> None:
    with pytest.raises(ToolArgumentError):
        listing_service.list_documents(
            ticker="ACME",
            document_types=invalid,  # type: ignore[arg-type]
        )
