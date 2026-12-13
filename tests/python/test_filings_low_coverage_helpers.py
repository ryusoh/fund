"""Behavioral edge cases for low-coverage filings service helpers."""

from __future__ import annotations

import math
from typing import Any

import pytest

from scripts.filings.engine.exceptions import ToolArgumentError
from scripts.filings.fins.tools import service_helpers as helpers


@pytest.mark.parametrize(
    ("form_type", "source_kind", "expected"),
    [
        ("10-K", "filing", "annual_report"),
        ("10-K/A", "filing", "annual_report"),
        ("20-F", "filing", "annual_report"),
        ("20-F/A", "filing", "annual_report"),
        ("10-Q", "filing", "quarterly_report"),
        ("10-Q/A", "filing", "quarterly_report"),
        ("6-K", "filing", "quarterly_report"),
        ("8-K", "filing", "current_report"),
        ("8-K/A", "filing", "current_report"),
        ("DEF 14A", "filing", "proxy"),
        ("SC 13G", "filing", "ownership"),
        ("SC 13G/A", "filing", "ownership"),
        ("SC 13D", "filing", "ownership"),
        ("SC 13D/A", "filing", "ownership"),
        ("FY", "filing", "annual_report"),
        ("H1", "filing", "semi_annual_report"),
        ("Q1", "filing", "quarterly_report"),
        ("Q2", "filing", "quarterly_report"),
        ("Q3", "filing", "quarterly_report"),
        ("Q4", "filing", "quarterly_report"),
        ("EARNINGS_CALL", "material", "earnings_call"),
        ("EARNING_CALLS", "material", "earnings_call"),
        ("EARNINGS_PRESENTATIONS", "material", "earnings_presentation"),
        ("CORPORATE_GOVERNANCE", "material", "corporate_governance"),
        ("OTHER_MATERIAL", "material", "material"),
        (None, "filing", "other"),
        ("unknown", "filing", "other"),
        ("10K", "filing", "annual_report"),
        ("SC13D", "filing", "ownership"),
        (" 8k/a ", "filing", "current_report"),
    ],
)
def test_document_type_resolution_handles_supported_forms(
    form_type: Any, source_kind: Any, expected: str
) -> None:
    assert (
        helpers.resolve_document_type_for_source(form_type=form_type, source_kind=source_kind)
        == expected
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10K", "10-K"),
        (" 10 k ", "10-K"),
        ("10q", "10-Q"),
        ("20f", "20-F"),
        ("6k", "6-K"),
        ("8ka", "8-K/A"),
        ("def 14a", "DEF 14A"),
        ("sc13d", "SC 13D"),
        ("schedule 13d/a", "SC 13D/A"),
        ("sc13g", "SC 13G"),
        ("schedule 13g/a", "SC 13G/A"),
        ("unknown form", "UNKNOWN FORM"),
        ("", None),
        ("  ", None),
        (None, None),
    ],
)
def test_form_type_matching_normalizes_known_aliases(raw: Any, expected: str | None) -> None:
    assert helpers._normalize_form_type_for_matching(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ([], None),
        (["annual_report"], ["annual_report"]),
        (["semi_annual_report"], ["semi_annual_report"]),
        (["quarterly_report"], ["quarterly_report"]),
        (["current_report"], ["current_report"]),
        (["proxy"], ["proxy"]),
        (["ownership"], ["ownership"]),
        (["earnings_call"], ["earnings_call"]),
        (["earnings_presentation"], ["earnings_presentation"]),
        (["corporate_governance"], ["corporate_governance"]),
        (["material"], ["material"]),
        (["other"], ["other"]),
        (["annual_report", "annual_report"], ["annual_report"]),
        (["annual_report", "proxy", "annual_report"], ["annual_report", "proxy"]),
        ([" annual_report ", "proxy "], ["annual_report", "proxy"]),
        (["invalid", "not_a_type"], None),
        (["", " ", "invalid"], None),
        ([None, 42], None),
    ],
)
def test_document_type_filters_are_cleaned_and_deduplicated(
    raw: Any, expected: list[str] | None
) -> None:
    assert helpers._normalize_document_types(raw) == expected


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({}, None),
        ({"has_financial_data": True}, True),
        ({"has_financial_data": False}, False),
        ({"has_financial_data": 0, "has_xbrl": True}, False),
        ({"availability": "structured_data_available"}, True),
        ({"availability": "statement_sections_available"}, True),
        ({"availability": "not_available"}, False),
        ({"availability": " unknown "}, None),
        ({"availability": "not_available", "has_xbrl": True}, False),
        ({"has_structured_financial_statements": True}, True),
        ({"has_financial_statement_sections": True}, True),
        ({"has_structured_financial_statements": False}, None),
        ({"has_financial_statement": False}, False),
        ({"has_xbrl": True}, True),
        ({"has_financial_statement": True}, None),
        ({"has_financial_statement": False, "has_xbrl": True}, False),
        ({"has_financial_statement_sections": True, "has_financial_statement": False}, True),
        ({"availability": "structured_data_available", "has_financial_data": False}, False),
        ({"availability": None, "has_xbrl": False}, None),
    ],
)
def test_financial_data_availability_obeys_source_priority(
    kwargs: dict[str, Any], expected: bool | None
) -> None:
    assert helpers.resolve_has_financial_data(**kwargs) is expected


@pytest.mark.parametrize(
    ("raw_children", "expected"),
    [
        (None, []),
        ("not a list", []),
        ([], []),
        ([None], []),
        ([{}], []),
        ([{"title": "Missing ref"}], []),
        ([{"ref": "  "}, {"ref": None}], []),
        ([{"ref": "a", "title": "Title"}], [{"ref": "a", "title": "Title"}]),
        ([{"ref": " a ", "title": " T "}], [{"ref": "a", "title": "T"}]),
        ([{"ref": "a"}], [{"ref": "a", "title": None}]),
        ([{"ref": "a", "title": ""}], [{"ref": "a", "title": None}]),
        ([{"ref": "a", "level": 4, "preview": "x"}], [{"ref": "a", "title": None}]),
        ([{"ref": "a"}, {"ref": "b"}], [{"ref": "a", "title": None}, {"ref": "b", "title": None}]),
        (
            [{"ref": "a"}, "bad", {"ref": "b"}],
            [{"ref": "a", "title": None}, {"ref": "b", "title": None}],
        ),
        ([{"ref": 123, "title": 456}], [{"ref": "123", "title": "456"}]),
        ([{"ref": "a", "title": "A", "parent_ref": "root"}], [{"ref": "a", "title": "A"}]),
    ],
)
def test_section_children_keep_only_navigation_fields(
    raw_children: Any, expected: list[dict[str, Any]]
) -> None:
    assert helpers._normalize_section_children(raw_children) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ([], None),
        (["FY"], ["FY"]),
        ([" Q1 ", "Q2"], ["Q1", "Q2"]),
        (["", " ", "H1"], ["H1"]),
        (["Q1", "Q1"], ["Q1", "Q1"]),
        ([None, "Q4"], ["Q4"]),
        ([0, False, "FY"], ["0", "False", "FY"]),
    ],
)
def test_fiscal_period_filters_preserve_order_and_drop_blank_values(
    raw: Any, expected: list[str] | None
) -> None:
    assert helpers._normalize_periods(raw) == expected


@pytest.mark.parametrize("raw", ["FY", 1, {}, ("Q1",)])
def test_fiscal_period_filters_reject_non_array_arguments(raw: Any) -> None:
    with pytest.raises(ToolArgumentError):
        helpers._normalize_periods(raw)


@pytest.mark.parametrize(
    ("section", "expected"),
    [
        ({}, None),
        ({"page_range": None}, None),
        ({"page_range": []}, None),
        ({"page_range": [1]}, None),
        ({"page_range": [1, 2, 3]}, None),
        ({"page_range": ["1", "2"]}, None),
        ({"page_range": [0, 1]}, None),
        ({"page_range": [1, 0]}, None),
        ({"page_range": [-1, 1]}, None),
        ({"page_range": [1, -1]}, None),
        ({"page_range": [1, 2]}, [1, 2]),
        ({"page_range": [10, 10]}, [10, 10]),
        ({"page_range": [3, 9], "other": "ignored"}, [3, 9]),
        ({"page_range": [2, False]}, None),
    ],
)
def test_page_ranges_require_two_positive_integer_endpoints(
    section: dict[str, Any], expected: list[int] | None
) -> None:
    assert helpers._extract_page_range(section) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("0", 0.0),
        ("-1.25", -1.25),
        ("1e3", 1000.0),
        ("1.2e-3", 0.0012),
        (1, 1.0),
        (-4.5, -4.5),
        ("NaN", None),
        (float("nan"), None),
        ("Infinity", math.inf),
        (float("inf"), math.inf),
        ("not numeric", None),
        ({}, None),
        ([], None),
        ("1,234", None),
        (" 2.50 ", 2.5),
    ],
)
def test_optional_float_handles_numeric_and_missing_values(
    value: Any, expected: float | None
) -> None:
    actual = helpers._to_optional_float(value)
    if expected is None:
        assert actual is None
    else:
        assert actual == expected


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        ({}, None),
        ({"fiscal_period": "Q2"}, "Q2"),
        ({"fiscal_period": " H1 "}, "H1"),
        ({"fiscal_period": ""}, None),
        ({"form_type": "10-K"}, "FY"),
        ({"form_type": "20-F"}, "FY"),
        ({"form_type": "10-Q"}, None),
        ({"form_type": "10-K/A"}, None),
        ({"fiscal_period": "FY", "form_type": "10-Q"}, "FY"),
    ],
)
def test_fiscal_period_inference_uses_explicit_metadata_first(
    meta: dict[str, Any], expected: str | None
) -> None:
    assert helpers._infer_fiscal_period(meta) == expected


@pytest.mark.parametrize(
    ("raw", "inferred", "expected"),
    [
        (None, 2024, 2024),
        ("", 2024, 2024),
        ("  ", 2024, 2024),
        (2025, 2024, 2025),
        ("2025", 2024, 2025),
        (" 2025 ", None, 2025),
        (0, 2024, 2024),
        (-1, 2024, 2024),
        ("0", 2024, 2024),
        ("-1", None, None),
        ("invalid", 2024, 2024),
        (True, 2024, 2024),
        (False, None, None),
        (2025.0, 2024, 2024),
    ],
)
def test_fiscal_year_fallback_rejects_nonpositive_or_invalid_values(
    raw: Any, inferred: int | None, expected: int | None
) -> None:
    assert helpers._resolve_fiscal_year_with_fallback(raw, inferred) == expected


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        (
            {"report_date": "2025-01-02", "filing_date": "2025-01-03"},
            (2, "2025-01-02", "2025-01-03"),
        ),
        ({"filing_date": "2025-01-03"}, (2, "2025-01-03", "2025-01-03")),
        ({"report_date": "2025-01-02"}, (2, "2025-01-02", "2025-01-02")),
        ({"report_date": " ", "filing_date": " "}, (0, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "Q1"}, (1, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "Q2"}, (1, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "H1"}, (1, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "Q3"}, (1, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "Q4"}, (1, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "FY"}, (1, "", "")),
        ({"fiscal_year": 2025, "fiscal_period": "unknown"}, (1, "", "")),
        ({"fiscal_year": 0, "fiscal_period": "FY"}, (1, "", "")),
        ({"fiscal_year": "2025", "fiscal_period": "FY"}, (1, "", "")),
        ({"document_id": "doc-z"}, (0, "", "")),
        ({"document_id": " doc-a "}, (0, "", "")),
    ],
)
def test_document_recency_keys_distinguish_dates_and_fiscal_periods(
    item: dict[str, Any], expected: tuple[int, str, str]
) -> None:
    key = helpers.build_document_recency_sort_key(item)
    assert key[:3] == expected


@pytest.mark.parametrize(
    ("raw_data", "expected_rows"),
    [
        (None, []),
        ("not rows", []),
        ([], []),
        ([{" Revenue ": 1}], [{"Revenue": 1}]),
        ([{"  ": 1}], [{"  ": 1}]),
        ([{None: 1}], [{"None": 1}]),
        ([[1, 2]], [{"0": 1, "1": 2}]),
        ([[]], [{}]),
        ([1], [{"value": 1}]),
        ([None], [{"value": None}]),
        ([True], [{"value": True}]),
        ([{"A": 1}, [2], "x"], [{"A": 1}, {"0": 2}, {"value": "x"}]),
        ([{"A": 1, " B ": 2}], [{"A": 1, "B": 2}]),
        ([{"A": 1, "A ": 2}], [{"A": 2}]),
        ([{"a": 1}, {"b": 2}], [{"a": 1}, {"b": 2}]),
    ],
)
def test_table_row_normalization_supports_records_arrays_and_scalars(
    raw_data: Any, expected_rows: list[dict[str, Any]]
) -> None:
    assert helpers._normalize_table_rows(raw_data) == expected_rows


@pytest.mark.parametrize(
    ("raw_columns", "rows", "expected"),
    [
        (None, [], []),
        ("A", [{"A": 1}], ["A"]),
        ([], [{"A": 1, "B": 2}], ["A", "B"]),
        (["A", "B"], [{"B": 2, "A": 1}], ["A", "B"]),
        ([" A ", "B"], [{"A": 1}], ["A", "B"]),
        (["A", "A", "B"], [{"A": 1}], ["A", "B"]),
        ([None, "", "A"], [{"A": 1}], ["A"]),
        ([None, " "], [], []),
        (["A"], [], ["A"]),
        ([], [{"B": 1, "A": 2}], ["B", "A"]),
    ],
)
def test_table_columns_preserve_explicit_order_and_fallback_to_first_row(
    raw_columns: Any, rows: list[dict[str, Any]], expected: list[str]
) -> None:
    assert helpers._normalize_table_columns(raw_columns, rows) == expected


@pytest.mark.parametrize(
    ("data_format", "data", "expected_kind"),
    [
        ("records", [{"A": 1}], "records"),
        (" RECORDS ", [[1, 2]], "records"),
        (None, [{"A": 1}], "records"),
        ("unknown", [1], "records"),
        ("markdown", "| A | B |\n|---|---|\n| 1 | 2 |", "markdown"),
        (" MARKDOWN ", "| A |\n|---|\n| 1 |", "markdown"),
        ("markdown", "plain prose", "raw_text"),
        (None, "| A |\n|---|\n| 1 |", "markdown"),
        ("unknown", "plain prose", "raw_text"),
        (None, None, "raw_text"),
        ("unknown", 42, "raw_text"),
        ("records", None, "records"),
        ("markdown", 42, "raw_text"),
        ("Markdown", "", "raw_text"),
    ],
)
def test_table_payload_selects_stable_records_markdown_or_text_shape(
    data_format: Any, data: Any, expected_kind: str
) -> None:
    result = helpers._build_table_data_payload({"data_format": data_format, "data": data})
    assert result["kind"] == expected_kind
    assert set(result).issubset({"kind", "description", "columns", "rows", "markdown", "text"})


@pytest.mark.parametrize(
    ("form_type", "taxonomy", "expected_first"),
    [
        ("10-K", "us-gaap", "Revenues"),
        ("10-Q", "us-gaap", "Revenues"),
        ("20-F", "ifrs-full", "Revenue"),
        ("unknown", "us-gaap", "Revenues"),
        ("unknown", "ifrs-full", "Revenue"),
        ("10-K", "IFRS-FULL", "Revenue"),
        ("10-Q", "unknown", "Revenues"),
        (None, None, "Revenues"),
        ("", "", "Revenues"),
        ("8-K", None, "Revenues"),
    ],
)
def test_default_xbrl_concepts_follow_form_and_taxonomy(
    form_type: str | None, taxonomy: str | None, expected_first: str
) -> None:
    concepts = helpers._resolve_default_xbrl_concepts(form_type=form_type, taxonomy=taxonomy)
    assert concepts[0] == expected_first
    assert concepts


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, ["Assets"]),
        ("Assets", ["Assets"]),
        ([], ["Assets"]),
        (["Assets"], ["Assets"]),
        ([" Assets ", "Revenue"], ["Assets", "Revenue"]),
        (["", None, "Revenue"], ["Revenue"]),
        ([" ", ""], ["Assets"]),
        (["Revenue", "Revenue"], ["Revenue", "Revenue"]),
    ],
)
def test_xbrl_concept_query_uses_defaults_only_when_no_concepts_remain(
    raw: Any, expected: list[str]
) -> None:
    assert helpers._normalize_concepts_for_query(raw, ["Assets"]) == expected


@pytest.mark.parametrize(
    ("raw_fact", "expected_number", "expected_text", "expected_type"),
    [
        ({"concept": "Assets", "numeric_value": 1}, 1.0, None, None),
        ({"concept": "Assets", "value": "2.5"}, 2.5, None, None),
        ({"concept": "Assets", "numeric_value": "bad", "value": "3"}, 3.0, None, None),
        ({"concept": "Assets", "value": "note"}, None, "note", "plain"),
        ({"concept": "Assets", "text_value": "  note  "}, None, "note", "plain"),
        ({"concept": "Assets", "text_value": "<b>note</b>"}, None, "note", "xhtml"),
        ({"concept": "Assets", "text_value": "A&nbsp;B"}, None, "A B", "plain"),
        ({"concept": "Assets", "text_value": "<p>A</p><p>B</p>"}, None, "A B", "xhtml"),
        ({"concept": "Assets", "numeric_value": 0}, 0.0, None, None),
        (
            {"concept": "Assets", "numeric_value": "NaN", "text_value": "words"},
            None,
            "words",
            "plain",
        ),
        ({"concept": "Assets", "numeric_value": None, "text_value": " "}, None, None, None),
        ({"concept": "Assets", "value": None}, None, None, None),
        ({"concept": "Assets", "value": float("nan")}, None, None, None),
        ({"concept": "Assets", "value": "1e2"}, 100.0, None, None),
        ({"concept": "Assets", "value": "12", "unit_ref": "USD"}, 12.0, None, None),
    ],
)
def test_xbrl_fact_normalization_preserves_numeric_and_text_value_semantics(
    raw_fact: dict[str, Any],
    expected_number: float | None,
    expected_text: str | None,
    expected_type: str | None,
) -> None:
    normalized = helpers._normalize_single_fact(raw_fact)
    if expected_number is None and expected_text is None:
        assert normalized is None
        return
    assert normalized is not None
    assert normalized["numeric_value"] == expected_number
    assert normalized["text_value"] == expected_text
    assert normalized["content_type"] == expected_type


@pytest.mark.parametrize(
    ("decimals", "expected"),
    [
        (None, None),
        ("INF", None),
        ("inf", None),
        (" -9 ", -9),
        (-6, -6),
        ("-3", -3),
        (0, 0),
        ("4", 4),
        ("bad", None),
        ("1.5", None),
    ],
)
def test_xbrl_decimal_parser_preserves_only_integer_precision_values(
    decimals: Any, expected: int | None
) -> None:
    assert helpers._parse_xbrl_decimals_value(decimals) == expected


@pytest.mark.parametrize(
    ("decimals", "expected"),
    [
        (None, None),
        (-12, None),
        (-9, "billions"),
        (-6, "millions"),
        (-3, "thousands"),
        (-2, None),
        (-1, None),
        (0, "units"),
        (1, "units"),
        (6, "units"),
    ],
)
def test_xbrl_decimal_scale_maps_only_supported_orders_of_magnitude(
    decimals: int | None, expected: str | None
) -> None:
    assert helpers._infer_scale_from_decimals(decimals) == expected


@pytest.mark.parametrize(
    ("matches", "expected"),
    [
        ([], {"exact_phrase_matches": 0, "expansion_matches": 0, "primary_source": "none"}),
        (
            [{"is_exact_phrase": True}],
            {"exact_phrase_matches": 1, "expansion_matches": 0, "primary_source": "exact"},
        ),
        (
            [{"is_exact_phrase": False}],
            {"exact_phrase_matches": 0, "expansion_matches": 1, "primary_source": "expansion_only"},
        ),
        (
            [{"is_exact_phrase": True}, {"is_exact_phrase": False}],
            {"exact_phrase_matches": 1, "expansion_matches": 1, "primary_source": "mixed"},
        ),
    ],
)
def test_match_quality_classifies_exact_and_expansion_results(
    matches: list[dict[str, Any]], expected: dict[str, Any]
) -> None:
    assert helpers._build_match_quality(matches) == expected


@pytest.mark.parametrize(
    ("matches", "expected_ref"),
    [
        ([], None),
        ([{}], None),
        ([{"section": {}}], None),
        ([{"section": {"ref": " "}}], None),
        ([{"section": {"ref": "s1"}}], "s1"),
        ([{"section": {"ref": " s1 "}}], "s1"),
        ([{"section": "invalid"}, {"section": {"ref": "s2"}}], "s2"),
        ([None, {"section": {"ref": "s3"}}], "s3"),
    ],
)
def test_search_top_section_skips_invalid_hits(
    matches: list[Any], expected_ref: str | None
) -> None:
    assert helpers._extract_top_section_ref(matches) == expected_ref


@pytest.mark.parametrize(
    ("matches", "expected_ref", "expected_count"),
    [
        ([{"section": {"ref": "s1"}}], "s1", 1),
        ([{"section": {"ref": "s1"}}, {"section": {"ref": "s1"}}], "s1", 2),
        ([{"section": {"ref": "s2"}}, {"section": {"ref": "s1"}}], "s2", 1),
        (
            [{"section": {"ref": "s1"}}, {"section": {"ref": "s2"}}, {"section": {"ref": "s2"}}],
            "s2",
            2,
        ),
        ([{"section": {"ref": " "}}, {"section": {"ref": "s1"}}], "s1", 1),
        ([{"section": {"ref": "s1", "title": "Risk"}}], "s1", 1),
    ],
)
def test_next_section_selection_counts_hits_and_keeps_stable_tie_order(
    matches: list[dict[str, Any]], expected_ref: str, expected_count: int
) -> None:
    result, per_query = helpers.build_search_next_section_fields(matches=matches)
    assert per_query is None
    assert result is not None
    assert result["section"]["ref"] == expected_ref
    assert result["evidence_hit_count"] == expected_count
    assert "_first_index" not in result
