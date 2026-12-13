"""Focused SEC table parsing cases for the low-coverage extraction pipeline."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest

from scripts.filings.fins.processors import sec_table_extraction as tables


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("  ", None),
        (" text ", "text"),
        (0, "0"),
        (False, "False"),
        (float("nan"), None),
        (float("inf"), "inf"),
        (1.25, "1.25"),
        ([], "[]"),
        ({"x": 1}, "{'x': 1}"),
        ("\nline\n", "line"),
        ("NaN", "NaN"),
        ("None", "None"),
    ],
)
def test_optional_table_strings_normalize_empty_and_nan_values(
    raw: Any, expected: str | None
) -> None:
    assert tables._normalize_optional_string(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ([], []),
        ([None, "", "  "], []),
        (["Revenue", "2024"], ["Revenue", "2024"]),
        (["Revenue", " revenue ", "2024"], ["Revenue", "2024"]),
        (["", "Assets", None, "assets"], ["Assets"]),
        (["H1", "H2", "H3", "H4"], ["H1", "H2", "H3", "H4"]),
        (["A"] * 12, ["A"]),
        ([str(index) for index in range(12)], [str(index) for index in range(10)]),
        (["1", "1", "2"], ["1", "2"]),
        (["Q1", "q1", "Q2"], ["Q1", "Q2"]),
        ([" Revenue ", "Operating costs"], ["Revenue", "Operating costs"]),
        (["nan", "—", "valid"], ["nan", "—", "valid"]),
    ],
)
def test_header_normalization_deduplicates_and_caps_columns(
    raw: list[str | None], expected: list[str]
) -> None:
    assert tables._normalize_header_list(raw) == expected


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ([], True),
        ([""], True),
        (["1", "2", "3"], True),
        (["2", "3", "4"], True),
        (["1", "3"], True),
        (["0", "1"], True),
        (["Revenue", "2024"], False),
        (["¹", "²"], False),
        (["Unnamed: 0", "nan"], True),
        (["A", "B"], False),
        (["100"], True),
        (["10", "11", "13"], True),
    ],
)
def test_default_headers_are_empty_or_contiguous_decimal_indexes(
    headers: list[str], expected: bool
) -> None:
    assert tables._looks_like_default_headers(headers) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, ""),
        (" text ", "text"),
        (SimpleNamespace(content=" cell "), "cell"),
        (SimpleNamespace(content=None), "None"),
        (42, "42"),
        (["a", "b"], "['a', 'b']"),
        (float("nan"), "nan"),
        ({"value": 1}, "{'value': 1}"),
    ],
)
def test_table_cells_render_to_normalized_text(raw: Any, expected: str) -> None:
    assert tables._extract_cell_content(raw) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$1,234.50", "1234.50"),
        ("1,234", "1234"),
        ("(1,234)", "-1234"),
        ("($1,234.50)", "-1234.50"),
        ("+42", "42"),
        ("-42.5", "-42.5"),
        ("0", "0"),
        ("$ 1,000", "1000"),
        ("¥2,000", "2000"),
        ("€3.50", "3.50"),
        ("12[1]", "12"),
        ("12(a)", "12"),
        ("12b", "12"),
        ("12K", None),
        ("12M", None),
        ("12%", None),
        ("1.2%", None),
        ("N/A", None),
        ("not numeric", None),
        ("", None),
        ("--", None),
        ("1,234.00", "1234.00"),
        ("(0.25)", "-0.25"),
        ("$0", "0"),
    ],
)
def test_numeric_table_text_normalization_keeps_only_confirmed_amounts(
    text: str, expected: str | None
) -> None:
    assert tables._normalize_numeric_cell_text(text) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("", None),
        ("  ", None),
        ("$1,200", "1200"),
        ("(50)", "-50"),
        ("10%", "10%"),
        ("N/A", None),
        ("memo", "memo"),
        (0, 0),
        (1.5, 1.5),
        (float("nan"), None),
        (pd.NA, None),
    ],
)
def test_dataframe_cell_normalization_preserves_text_and_numbers(value: Any, expected: Any) -> None:
    assert tables._normalize_table_cell_value(value) == expected


@pytest.mark.parametrize(
    ("explicit", "semantic", "text", "caption", "expected"),
    [
        (True, "", "", None, True),
        (True, "", "title of each class", None, False),
        (True, "", "title of each class consolidated balance sheet", None, True),
        (False, "FINANCIAL_STATEMENT", "", None, True),
        (False, "financial", "emerging growth company", None, False),
        (False, "", "consolidated balance sheets", None, True),
        (False, "", "", "Consolidated Statements of Operations", True),
        (False, "", "company overview data", None, False),
        (False, "", "exhibit number and description", None, False),
        (False, "DATA", "total revenue and operating income", None, False),
        (False, "", "check whether the registrant", None, False),
        (False, "", "", "Selected financial data", False),
    ],
)
def test_financial_table_detection_combines_positive_and_negative_signals(
    explicit: bool, semantic: str, text: str, caption: str | None, expected: bool
) -> None:
    table_obj = SimpleNamespace(is_financial_table=explicit, semantic_type=semantic)
    assert (
        tables._is_financial_table(table_obj, table_text=text, caption=caption, context_before="")
        is expected
    )


@pytest.mark.parametrize(
    ("is_financial", "rows", "columns", "headers", "text", "expected"),
    [
        (True, 1, 1, ["A"], "", "financial"),
        (False, 1, 1, ["Revenue"], "substantive data table contents", "data"),
        (False, 4, 3, ["0", "1", "2"], "some long table contents", "layout"),
        (False, 3, 5, None, "heading", "layout"),
        (False, 4, 4, ["Revenue", "2024"], "substantive table content", "data"),
        (False, 5, 3, ["A", "B", "C"], "{'type': 'table'}", "layout"),
        (False, 6, 3, ["A", "B", "C"], "{'type': 'table'}", "layout"),
        (False, 4, 3, ["A", "B", "C"], "Item 7. Management Discussion ─────", "layout"),
        (False, 3, 3, ["A", "B", "C"], "annual report pursuant to section 13 or 15(d)", "layout"),
        (False, 4, 4, None, "substantive table body with enough text", "data"),
        (False, 2, 3, ["Revenue"], "a longer caption that is not tiny", "data"),
        (False, 5, 5, ["A", "B"], "regular tabular contents", "data"),
    ],
)
def test_table_type_classification_applies_financial_and_layout_rules(
    is_financial: bool,
    rows: int,
    columns: int,
    headers: list[str] | None,
    text: str,
    expected: str,
) -> None:
    assert (
        tables._classify_table_type(
            is_financial=is_financial,
            row_count=rows,
            col_count=columns,
            headers=headers,
            table_text=text,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("index", "expected_column", "expected_values"),
    [
        (pd.RangeIndex(2), None, None),
        (pd.Index(["1", "2"]), None, None),
        (pd.Index(["", "  "]), None, None),
        (pd.Index(["Revenue", "Costs"], name="Line Item"), "Line Item", ["Revenue", "Costs"]),
        (pd.Index(["Revenue", "Costs"]), "Item", ["Revenue", "Costs"]),
        (pd.Index(["2024", "Assets"], name="index"), "Item", ["2024", "Assets"]),
        (
            pd.MultiIndex.from_tuples(
                [("Revenue", "USD"), ("Costs", "USD")], names=["Item", "Unit"]
            ),
            "Item | Unit",
            ["Revenue | USD", "Costs | USD"],
        ),
        (
            pd.MultiIndex.from_tuples([("Revenue", "USD"), ("Costs", "USD")]),
            "Item",
            ["Revenue | USD", "Costs | USD"],
        ),
    ],
)
def test_dataframe_index_recovers_meaningful_row_labels(
    index: pd.Index, expected_column: str | None, expected_values: list[str] | None
) -> None:
    frame = pd.DataFrame({"Amount": [1, 2]}, index=index)
    result = tables._recover_index_as_column(frame)
    if expected_column is None:
        assert result is frame
        assert list(result.columns) == ["Amount"]
        return
    assert result is not frame
    assert result.columns[0] == expected_column
    assert result.iloc[:, 0].tolist() == expected_values
    assert result.index.equals(pd.RangeIndex(2))


@pytest.mark.parametrize(
    ("markdown", "allow_generated", "expected"),
    [
        (
            "| Revenue | Year |\n|---|---|\n| 10 | 2024 |",
            False,
            {"columns": ["Revenue", "Year"], "data": [{"Revenue": "10", "Year": "2024"}]},
        ),
        (
            "Revenue | Year\n--- | ---\n10 | 2024",
            False,
            {"columns": ["Revenue", "Year"], "data": [{"Revenue": "10", "Year": "2024"}]},
        ),
        ("| A |\n|---|\n| 1 |\n| 2 |", False, {"columns": ["A"], "data": [{"A": "1"}, {"A": "2"}]}),
        (
            "| A | B |\n|---|---|\n| 1 |",
            False,
            {"columns": ["A", "B"], "data": [{"A": "1", "B": None}]},
        ),
        (
            "| A | A |\n|---|---|\n| 1 | 2 |",
            False,
            {"columns": ["A", "A_2"], "data": [{"A": "1", "A_2": "2"}]},
        ),
        ("| 1 | 2 |\n|---|---|\n| x | y |", False, None),
        (
            "| 1 | 2 |\n|---|---|\n| x | y |",
            True,
            {"columns": ["col_1", "col_2"], "data": [{"col_1": "x", "col_2": "y"}]},
        ),
        ("", True, None),
        ("just prose", True, None),
        ("| A |\n|---|\n", True, None),
        ("| A |\n| bad |\n| 1 |", True, None),
        ("| A |\n|---|\n| x |", False, {"columns": ["A"], "data": [{"A": "x"}]}),
    ],
)
def test_markdown_table_rendering_validates_headers_and_rows(
    markdown: str, allow_generated: bool, expected: dict[str, Any] | None
) -> None:
    result = tables._render_records_from_markdown_table(
        markdown_text=markdown, allow_generated_columns=allow_generated
    )
    assert result == expected


@pytest.mark.parametrize(
    ("column_count", "expected"),
    [
        (None, None),
        (0, None),
        (-1, None),
        (1, 1),
        (2, 2),
        ("2", None),
        (2.0, None),
    ],
)
def test_expected_table_column_count_accepts_only_positive_integer_attributes(
    column_count: Any, expected: int | None
) -> None:
    assert (
        tables._resolve_expected_table_col_count(SimpleNamespace(col_count=column_count))
        == expected
    )
