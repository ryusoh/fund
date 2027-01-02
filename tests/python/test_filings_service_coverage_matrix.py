"""High-value public service cases for low-coverage filing search and section reads."""

from __future__ import annotations

from itertools import product
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from scripts.filings.engine.exceptions import ToolArgumentError
from scripts.filings.fins.tools.service import FinsToolService

_FINANCIAL_TOPICS = (
    "revenue",
    "net sales",
    "cost of revenue",
    "gross profit",
    "gross margin",
    "research and development expense",
    "selling general and administrative expense",
    "operating income",
    "interest expense",
    "income tax expense",
    "net income",
    "earnings per share",
    "cash and cash equivalents",
    "short term investments",
    "accounts receivable",
    "inventory",
    "goodwill",
    "property plant and equipment",
    "accounts payable",
    "accrued liabilities",
    "long term debt",
    "stockholders equity",
    "operating cash flow",
    "capital expenditures",
    "financing cash flow",
    "depreciation and amortization",
    "share repurchases",
    "stock based compensation",
    "diluted shares",
    "backlog",
    "deferred revenue",
    "customer concentration",
    "geographic revenue",
    "segment revenue",
    "product revenue",
    "related party transactions",
    "debt maturities",
    "lease liabilities",
    "commitments and contingencies",
    "legal proceedings",
    "risk factors",
    "cybersecurity",
    "internal controls",
    "auditor fees",
    "executive compensation",
    "dividends",
    "liquidity",
    "foreign exchange",
    "share based payments",
    "pension obligations",
)
_QUERY_FORMS = (
    "{topic} disclosures",
    "FY2025 {topic} disclosures",
    "quarterly {topic} amounts",
    "trend in {topic} amounts",
    "breakdown of {topic} amounts",
)
_SEARCH_MODES = ("auto", "exact", "keyword", "semantic")
_SINGLE_SEARCH_CASES = [
    pytest.param(query, mode, scope, id=f"search-{index:04d}")
    for index, (query, mode, scope) in enumerate(
        (
            (
                form.format(topic=topic),
                mode,
                "s_target" if (topic_index + form_index + mode_index) % 2 else None,
            )
            for topic_index, topic in enumerate(_FINANCIAL_TOPICS)
            for form_index, form in enumerate(_QUERY_FORMS)
            for mode_index, mode in enumerate(_SEARCH_MODES)
        ),
        start=1,
    )
]
_MULTI_SEARCH_CASES = [
    pytest.param(topic, mode, id=f"multi-{index:03d}")
    for index, (topic, mode) in enumerate(
        product(_FINANCIAL_TOPICS, _SEARCH_MODES),
        start=1,
    )
]

_SECTION_TITLES = (
    "Item 1 - Business",
    "Item 1A - Risk Factors",
    "Item 2 - Properties",
    "Item 3 - Legal Proceedings",
    "Item 5 - Market for Common Equity",
    "Item 7 - Management Discussion and Analysis",
    "Item 7A - Market Risk",
    "Item 8 - Financial Statements",
    "Item 9A - Controls and Procedures",
    "Item 15 - Exhibits",
)
_PAGE_RANGES = (
    ([1, 3], [1, 3]),
    ([2, 2], [2, 2]),
    ([0, 3], None),
    ([1, 0], None),
    ((1, 3), None),
)
_CHILDREN: tuple[tuple[Any, list[dict[str, Any]]], ...] = (
    (
        [{"ref": " child-1 ", "title": " Revenue ", "level": 2, "preview": "drop"}],
        [{"ref": "child-1", "title": "Revenue"}],
    ),
    ([{"ref": "child-2", "title": None, "parent_ref": "s1"}], [{"ref": "child-2", "title": None}]),
    ([{"ref": " ", "title": "ignored"}, None, "invalid"], []),
    (None, []),
)
_SECTION_READ_CASES = [
    pytest.param(
        title, page_input, page_expected, children, normalized_children, id=f"read-{index:03d}"
    )
    for index, (title, (page_input, page_expected), (children, normalized_children)) in enumerate(
        product(_SECTION_TITLES, _PAGE_RANGES, _CHILDREN),
        start=1,
    )
]


class _SearchProcessor:
    def __init__(self, content: str, *, include_other: bool = True) -> None:
        self._content = content
        self._sections = [
            {
                "ref": "s_target",
                "title": "Item 8 - Financial Statements",
                "content": content,
                "preview": content[:50],
                "page_range": [4, 9],
            }
        ]
        if include_other:
            self._sections.append(
                {
                    "ref": "s_other",
                    "title": "Item 7 - Management Discussion and Analysis",
                    "content": content,
                    "preview": content[:50],
                    "page_range": [10, 12],
                }
            )

    def list_sections(self) -> list[dict[str, Any]]:
        return self._sections

    def search(self, query: str, within_ref: str | None = None) -> list[dict[str, Any]]:
        normalized_query = query.strip().strip('"').casefold()
        tokens = [token for token in normalized_query.split() if len(token) > 2]
        hits: list[dict[str, Any]] = []
        for section in self._sections:
            if within_ref and section["ref"] != within_ref:
                continue
            content = str(section["content"]).casefold()
            if normalized_query not in content and not any(token in content for token in tokens):
                continue
            hits.append(
                {
                    "section_ref": section["ref"],
                    "section_title": section["title"],
                    "snippet": section["content"],
                    "page_no": section["page_range"][0],
                }
            )
        return hits


def _service(
    processor: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    form_type: str = "10-K",
) -> FinsToolService:
    service = FinsToolService(
        company_repository=MagicMock(),
        source_repository=MagicMock(),
        processed_repository=MagicMock(),
        processor_registry=MagicMock(),
    )
    monkeypatch.setattr(service, "_normalize_document_identity", lambda **_: ("ACME", "fil_2025"))
    monkeypatch.setattr(service, "_get_or_create_processor", lambda **_: processor)
    monkeypatch.setattr(service, "_resolve_document_form_type", lambda **_: form_type)
    monkeypatch.setattr(service, "_build_citation", lambda **_: {"document_id": "fil_2025"})
    return service


@pytest.mark.parametrize(("query", "mode", "within_ref"), _SINGLE_SEARCH_CASES)
def test_search_document_returns_scoped_matches_for_report_queries(
    query: str,
    mode: str,
    within_ref: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = f"FY2025 annual report. {query}. The reported amount is described in this section."
    service = _service(_SearchProcessor(content), monkeypatch)

    result = service.search_document(
        ticker="ACME",
        document_id="fil_2025",
        query=query,
        mode=mode,
        within_section_ref=within_ref,
    )

    assert result["query"] == query
    assert result["mode"] == mode
    assert result["searched_in"] == (within_ref or "full text")
    expected_refs = ["s_target"] if within_ref else ["s_target", "s_other"]
    assert result["total_matches"] == len(result["matches"]) == len(expected_refs)
    assert {match["section"]["ref"] for match in result["matches"]} == set(expected_refs)
    target_match = next(
        match for match in result["matches"] if match["section"]["ref"] == "s_target"
    )
    assert target_match["page_no"] == 4
    assert target_match["evidence"]["matched_text"]
    quality = result["match_quality"]
    assert quality["exact_phrase_matches"] + quality["expansion_matches"] == len(expected_refs)
    assert result["diagnostics"]["mode"] == mode


@pytest.mark.parametrize(("topic", "mode"), _MULTI_SEARCH_CASES)
def test_search_document_batch_queries_deduplicate_shared_section_evidence(
    topic: str,
    mode: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    query_a = f"FY2025 {topic} disclosures"
    query_b = f"quarterly {topic} amounts"
    service = _service(_SearchProcessor(f"{query_a}. {query_b}.", include_other=False), monkeypatch)

    result = service.search_document(
        ticker="ACME",
        document_id="fil_2025",
        queries=[query_a, query_b],
        mode=mode,
    )

    assert result["query"] is None
    assert result["queries"] == [query_a, query_b]
    assert result["mode"] == mode
    assert result["total_matches"] == len(result["matches"]) == 1
    assert result["matches"][0]["section"]["ref"] == "s_target"
    assert result["diagnostics"]["query_count"] == 2
    assert [item["query"] for item in result["diagnostics"]["per_query_stats"]] == [
        query_a,
        query_b,
    ]
    quality = result["match_quality"]
    assert quality["exact_phrase_matches"] + quality["expansion_matches"] == 1


@pytest.mark.parametrize(
    ("title", "page_input", "page_expected", "children", "normalized_children"),
    _SECTION_READ_CASES,
)
def test_read_section_normalizes_page_range_and_navigation_children(
    title: str,
    page_input: Any,
    page_expected: list[int] | None,
    children: Any,
    normalized_children: list[dict[str, Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = f"Verified section body for {title}."
    processor = SimpleNamespace(
        read_section=lambda _ref: {
            "title": title,
            "content": content,
            "children": children,
            "page_range": page_input,
        },
        get_section_title=lambda _ref: None,
    )
    service = _service(processor, monkeypatch)

    result = service.read_section(ticker="ACME", document_id="fil_2025", ref=" s1 ")

    assert result["ref"] == "s1"
    assert result["title"] == title
    assert result["content"] == content
    assert result["page_range"] == page_expected
    assert result["children"] == normalized_children
    assert result["content_word_count"] == len(content.split())
    assert result["citation"] == {"document_id": "fil_2025"}


_SECTION_SEMANTICS = {
    "Item 1 - Business": ("Item 1", "business"),
    "Item 1A - Risk Factors": ("Item 1A", "risk_factors"),
    "Item 2 - Properties": ("Item 2", "properties"),
    "Item 3 - Legal Proceedings": ("Item 3", "legal_proceedings"),
    "Item 5 - Market for Common Equity": ("Item 5", "market_for_equity"),
    "Item 7 - Management Discussion and Analysis": ("Item 7", "mda"),
    "Item 7A - Market Risk": ("Item 7A", "quantitative_disclosures"),
    "Item 8 - Financial Statements": ("Item 8", "financial_statements"),
    "Item 9A - Controls and Procedures": ("Item 9A", "controls_procedures"),
    "Item 15 - Exhibits": ("Item 15", "exhibits"),
}
_TWENTY_F_SEMANTICS = {
    "Item 1 - Identity of Directors, Senior Management and Advisers": ("Item 1", "directors"),
    "Item 2 - Offer Statistics and Expected Timetable": ("Item 2", "offer_listing"),
    "Item 3 - Key Information": ("Item 3", "key_information"),
    "Item 4 - Information on the Company": ("Item 4", "company_information"),
    "Item 5 - Operating and Financial Review and Prospects": ("Item 5", "operating_review"),
    "Item 7 - Major Shareholders and Related Party Transactions": (
        "Item 7",
        "major_shareholders",
    ),
    "Item 8 - Financial Information": ("Item 8", "financial_information"),
    "Item 11 - Quantitative and Qualitative Disclosures About Market Risk": (
        "Item 11",
        "market_risk",
    ),
    "Item 15 - Controls and Procedures": ("Item 15", "controls_procedures"),
    "Item 17 - Financial Statements": ("Item 17", "financial_statements"),
    "Item 18 - Financial Statements": ("Item 18", "financial_statements"),
    "Item 19 - Exhibits": ("Item 19", "exhibits"),
}
_SECTION_SEMANTIC_CASES = [
    pytest.param(form_type, title, expected, id=f"{form_type}-{index:02d}")
    for index, (form_type, (title, expected)) in enumerate(
        [
            *(("10-K", item) for item in _SECTION_SEMANTICS.items()),
            *(("20-F", item) for item in _TWENTY_F_SEMANTICS.items()),
        ],
        start=1,
    )
]
_PARENT_SEMANTICS = (
    ("Item 1 - Business", "Item 1", "business"),
    ("Item 1A - Risk Factors", "Item 1A", "risk_factors"),
    ("Item 3 - Legal Proceedings", "Item 3", "legal_proceedings"),
    ("Item 7 - Management Discussion and Analysis", "Item 7", "mda"),
    ("Item 8 - Financial Statements", "Item 8", "financial_statements"),
    ("Item 9A - Controls and Procedures", "Item 9A", "controls_procedures"),
)


@pytest.mark.parametrize(("form_type", "title", "expected"), _SECTION_SEMANTIC_CASES)
def test_get_document_sections_enriches_top_level_item_semantics(
    form_type: str,
    title: str,
    expected: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processor = SimpleNamespace(
        list_sections=lambda: [{"ref": "s1", "title": title, "preview": "redundant", "level": 0}]
    )
    service = _service(processor, monkeypatch, form_type=form_type)

    result = service.get_document_sections(ticker="ACME", document_id="fil_2025")

    assert result["ticker"] == "ACME"
    assert result["document_id"] == "fil_2025"
    assert result["citation"] == {"document_id": "fil_2025"}
    assert len(result["sections"]) == 1
    section = result["sections"][0]
    assert section["ref"] == "s1"
    assert section["title"] == title
    assert "preview" not in section
    assert (section["item"], section["topic"]) == expected
    assert section["path"]


@pytest.mark.parametrize(("parent_title", "expected_item", "expected_topic"), _PARENT_SEMANTICS)
def test_read_section_inherits_item_and_topic_from_parent(
    parent_title: str,
    expected_item: str,
    expected_topic: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processor = SimpleNamespace(
        read_section=lambda _ref: {
            "title": "Supplemental supporting schedule",
            "content": "Supporting details.",
            "parent_ref": "parent",
        },
        get_section_title=lambda _ref: parent_title,
    )
    service = _service(processor, monkeypatch)

    result = service.read_section(ticker="ACME", document_id="fil_2025", ref="child")

    assert result["item"] == expected_item
    assert result["topic"] == expected_topic
    assert result["title"] == "Supplemental supporting schedule"
    assert result["content"] == "Supporting details."


@pytest.mark.parametrize("invalid_ref", ["", " ", "\t"])
def test_read_section_rejects_blank_refs_before_processor_access(
    invalid_ref: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processor = MagicMock()
    service = _service(processor, monkeypatch)

    with pytest.raises(ToolArgumentError, match="must not be empty"):
        service.read_section(ticker="ACME", document_id="fil_2025", ref=invalid_ref)

    processor.read_section.assert_not_called()
