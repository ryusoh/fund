"""Focused coverage for HTML financial-statement parsing and period recovery."""

from __future__ import annotations

import datetime as dt
import re
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest

from scripts.filings.fins.processors import html_financial_statement_common as html_fs


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2024-03-31", dt.date(2024, 3, 31)),
        ("2024/03/31", dt.date(2024, 3, 31)),
        ("2024-3-1", dt.date(2024, 3, 1)),
        ("2024/3/1", dt.date(2024, 3, 1)),
        ("31-03-2024", dt.date(2024, 3, 31)),
        ("31/03/2024", dt.date(2024, 3, 31)),
        ("03-31-2024", dt.date(2024, 3, 31)),
        ("03/31/2024", dt.date(2024, 3, 31)),
        ("31-03-24", dt.date(2024, 3, 31)),
        ("31/03/24", dt.date(2024, 3, 31)),
        ("03-31-24", dt.date(2024, 3, 31)),
        ("03/31/24", dt.date(2024, 3, 31)),
        ("Mar 31, 2024", dt.date(2024, 3, 31)),
        ("March 31 2024", dt.date(2024, 3, 31)),
        ("31 Mar 2024", dt.date(2024, 3, 31)),
        ("31 March 2024", dt.date(2024, 3, 31)),
        ("2024 March 31", dt.date(2024, 3, 31)),
        ("2024 Mar. 31", dt.date(2024, 3, 31)),
        ("Mar 2024", dt.date(2024, 3, 31)),
        ("March 2024", dt.date(2024, 3, 31)),
        ("2024 March", dt.date(2024, 3, 31)),
        ("Jan 2023", dt.date(2023, 1, 31)),
        ("Feb 2024", dt.date(2024, 2, 29)),
        ("Feb 2023", dt.date(2023, 2, 28)),
        ("Apr 2024", dt.date(2024, 4, 30)),
        ("Jun 2024", dt.date(2024, 6, 30)),
        ("Sep 2024", dt.date(2024, 9, 30)),
        ("Dec 2024", dt.date(2024, 12, 31)),
        ("1 Jan 2024", dt.date(2024, 1, 1)),
        ("29 Feb 2024", dt.date(2024, 2, 29)),
        ("29 Feb 2023", dt.date(2023, 2, 28)),
        ("31 Apr 2024", dt.date(2024, 4, 30)),
        ("2024-02-30", None),
        ("2024/13/01", None),
        ("2024/00/10", None),
        ("2024/12/00", None),
        ("13/13/2024", None),
        ("00/10/2024", None),
        ("10/00/2024", None),
        ("12/31/1899", None),
        ("12/31/2101", None),
        ("12/31/2100", dt.date(2100, 12, 31)),
        ("December 2100", dt.date(2100, 12, 31)),
        ("Feb 29, 2000", dt.date(2000, 2, 29)),
        ("Feb 29, 1900", None),
        ("31 févr. 2024", dt.date(2024, 2, 29)),
        ("Sep. 30, 2024", dt.date(2024, 9, 30)),
        ("2024 Sep 30", dt.date(2024, 9, 30)),
        ("2024/9/30 trailing", dt.date(2024, 9, 30)),
        ("period ended 2024-09-30", dt.date(2024, 9, 30)),
        ("endedSep 2024", dt.date(2024, 9, 30)),
        ("endingSeptember 2024", dt.date(2024, 9, 30)),
        ("as ofJanuary 2024", dt.date(2024, 1, 31)),
        ("as atDecember 2024", dt.date(2024, 12, 31)),
        ("", None),
        ("no date present", None),
        ("Q1 2024", None),
        ("FY 2024", None),
        ("2024", None),
        ("2024-13-40 and 2024-03-31", dt.date(2024, 3, 31)),
    ],
)
def test_extract_first_date_normalizes_common_formats_and_invalid_days(
    raw: str, expected: dt.date | None
) -> None:
    assert html_fs._extract_first_date(raw) == expected


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("jan", 1),
        ("january", 1),
        ("ene", 1),
        ("enero", 1),
        ("janvier", 1),
        ("feb", 2),
        ("february", 2),
        ("febrero", 2),
        ("fev", 2),
        ("mar", 3),
        ("march", 3),
        ("marzo", 3),
        ("apr", 4),
        ("april", 4),
        ("abr", 4),
        ("abril", 4),
        ("may", 5),
        ("mayo", 5),
        ("mai", 5),
        ("jun", 6),
        ("june", 6),
        ("junio", 6),
        ("jul", 7),
        ("july", 7),
        ("julio", 7),
        ("aug", 8),
        ("august", 8),
        ("ago", 8),
        ("agosto", 8),
        ("sep", 9),
        ("sept", 9),
        ("september", 9),
        ("set", 9),
        ("setembro", 9),
        ("septiembre", 9),
        ("oct", 10),
        ("october", 10),
        ("out", 10),
        ("outubro", 10),
        ("nov", 11),
        ("november", 11),
        ("dez", 12),
        ("dec", 12),
        ("december", 12),
        ("dic", 12),
        ("diciembre", 12),
        ("FÉVRIER", 2),
        ("MÁRZO", 3),
        ("déc.", 12),
        ("January!", 1),
        ("SEP.", 9),
        ("unknown", None),
        ("", None),
        ("13", None),
        ("一月", None),
        ("septiembre", 9),
        ("November", 11),
    ],
)
def test_resolve_month_token_supports_localized_aliases(token: str, expected: int | None) -> None:
    assert html_fs._resolve_month_token(token) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Q1 2024", ("Q1", 2024)),
        ("q2-24", ("Q2", 2024)),
        ("Q3/FY2023", ("Q3", 2023)),
        ("4Q 2022", ("Q4", 2022)),
        ("2024 Q1", ("Q1", 2024)),
        ("2023 2Q", ("Q2", 2023)),
        ("H1 2024", ("H1", 2024)),
        ("2H-23", ("H2", 2023)),
        ("2024 H1", ("H1", 2024)),
        ("2023 2H", ("H2", 2023)),
        ("9M 2024", ("Q3", 2024)),
        ("9M-24", ("Q3", 2024)),
        ("6M 2023", ("H1", 2023)),
        ("6M/23", ("H1", 2023)),
        ("FY 2024", ("FY", 2024)),
        ("FYE-23", ("FY", 2023)),
        ("first quarter 2024", ("Q1", 2024)),
        ("SECOND QUARTER 23", ("Q2", 2023)),
        ("third quarter 2022", ("Q3", 2022)),
        ("fourth quarter 2021", ("Q4", 2021)),
        ("endedSep 2024 Q3", ("Q3", 2024)),
        ("H2 69", ("H2", 2069)),
        ("H2 70", ("H2", 1970)),
        ("Q1 00", ("Q1", 2000)),
        ("FY 99", ("FY", 1999)),
        ("Q0 2024", None),
        ("Q5 2024", None),
        ("H0 2024", None),
        ("H3 2024", None),
        ("first half 2024", None),
        ("fourth quarter", None),
        ("9M without year", None),
        ("six months 2024", None),
        ("fiscal year ended 2024", None),
        ("", None),
        ("ordinary text", None),
        ("Q1 2024 and Q2 2023", ("Q1", 2024)),
        ("12Q2024", None),
        ("Q1FY2024", ("Q1", 2024)),
        ("2024Q4", ("Q4", 2024)),
        ("2024 4Q", ("Q4", 2024)),
        ("H1/2024", ("H1", 2024)),
        ("2024H2", ("H2", 2024)),
        ("9M2024", ("Q3", 2024)),
        ("6M2024", ("H1", 2024)),
        ("FY2024", ("FY", 2024)),
        ("FYE 2024", ("FY", 2024)),
        ("Second quarter ended June 30, 2024", None),
        ("3Q-2024", ("Q3", 2024)),
        ("1Q/24", ("Q1", 2024)),
        ("2024 1Q", ("Q1", 2024)),
        ("H 1 2024", None),
        ("Q1-2024A", None),
        ("first quarter 2101", ("Q1", 2101)),
        ("FY 5", None),
        ("Q1 100", ("Q1", 100)),
        ("1Q 69", ("Q1", 2069)),
        ("1Q 70", ("Q1", 1970)),
    ],
)
def test_extract_fiscal_period_year_recognizes_period_token_variants(
    text: str, expected: tuple[str, int] | None
) -> None:
    assert html_fs._extract_fiscal_period_year(text) == expected


@pytest.mark.parametrize(
    ("period", "year", "expected"),
    [
        ("Q1", 2024, dt.date(2024, 3, 31)),
        ("Q2", 2024, dt.date(2024, 6, 30)),
        ("Q3", 2024, dt.date(2024, 9, 30)),
        ("Q4", 2024, dt.date(2024, 12, 31)),
        ("H1", 2024, dt.date(2024, 6, 30)),
        ("H2", 2024, dt.date(2024, 12, 31)),
        ("FY", 2024, dt.date(2024, 12, 31)),
        ("Q1", 2000, dt.date(2000, 3, 31)),
        ("Q1", 2023, dt.date(2023, 3, 31)),
        ("Q2", 2023, dt.date(2023, 6, 30)),
        ("Q3", 2023, dt.date(2023, 9, 30)),
        ("Q4", 2023, dt.date(2023, 12, 31)),
        ("H1", 2023, dt.date(2023, 6, 30)),
        ("H2", 2023, dt.date(2023, 12, 31)),
        ("FY", 2023, dt.date(2023, 12, 31)),
        ("Q1", 2024, dt.date(2024, 3, 31)),
        ("Q2", 2024, dt.date(2024, 6, 30)),
        ("Q3", 2024, dt.date(2024, 9, 30)),
        ("Q4", 2024, dt.date(2024, 12, 31)),
        ("H1", 2024, dt.date(2024, 6, 30)),
        ("H2", 2024, dt.date(2024, 12, 31)),
        ("FY", 2024, dt.date(2024, 12, 31)),
        ("Q1", 2021, dt.date(2021, 3, 31)),
        ("Q2", 2021, dt.date(2021, 6, 30)),
        ("Q3", 2021, dt.date(2021, 9, 30)),
        ("Q4", 2021, dt.date(2021, 12, 31)),
        ("H1", 2021, dt.date(2021, 6, 30)),
        ("H2", 2021, dt.date(2021, 12, 31)),
        ("FY", 2021, dt.date(2021, 12, 31)),
        ("q1", 2024, None),
        ("Q5", 2024, None),
        ("H3", 2024, None),
        ("FY ", 2024, None),
        ("", 2024, None),
        ("Q1", 1899, dt.date(1899, 3, 31)),
        ("Q1", 2101, dt.date(2101, 3, 31)),
        ("FY", 0, None),
        ("Q2", 2020, dt.date(2020, 6, 30)),
        ("Q3", 2020, dt.date(2020, 9, 30)),
        ("Q4", 2020, dt.date(2020, 12, 31)),
        ("H1", 2020, dt.date(2020, 6, 30)),
        ("H2", 2020, dt.date(2020, 12, 31)),
        ("FY", 2020, dt.date(2020, 12, 31)),
    ],
)
def test_resolve_period_end_from_fiscal_period_maps_standard_periods(
    period: str, year: int, expected: dt.date | None
) -> None:
    assert (
        html_fs._resolve_period_end_from_fiscal_period(
            fiscal_period=period,
            fiscal_year=year,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", None),
        (" ", None),
        ("0", 0.0),
        ("1", 1.0),
        ("-1", -1.0),
        ("+1", 1.0),
        (".5", 0.5),
        ("1.", 1.0),
        ("1.25", 1.25),
        ("1,25", 1.25),
        ("1,250", 1250.0),
        ("12,500", 12500.0),
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("1 234.56", 1234.56),
        ("1'234.56", 1234.56),
        ("(1)", -1.0),
        ("(1,234.56)", -1234.56),
        ("−12.5", -12.5),
        ("–12.5", -12.5),
        ("—12.5", -12.5),
        ("$1,234.56", 1234.56),
        ("US$1,234.56", 1234.56),
        ("HK$1,234.56", 1234.56),
        ("USD 1,234.56", 1234.56),
        ("EUR 1.234,56", 1234.56),
        ("RMB 1,234", 1234.0),
        ("CNY 1,234", 1234.0),
        ("GBP 1,234", 1234.0),
        ("BRL 1.234,56", 1234.56),
        ("NT$ 1,234", 1234.0),
        ("R$ 1,234", 1234.0),
        ("COP 1,234", 1234.0),
        ("ARS 1,234", 1234.0),
        ("MXN 1,234", 1234.0),
        ("CHF 1,234", 1234.0),
        ("JPY 1,234", 1234.0),
        ("KRW 1,234", 1234.0),
        ("1,234%", 1234.0),
        ("1.5x", 1.5),
        ("1.5 times", 1.5),
        ("10 bps", 10.0),
        ("10 pts", 10.0),
        ("10 point", 10.0),
        ("10 points", 10.0),
        ("$ 1 234", 1234.0),
        ("1,2", 1.2),
        ("1,23", 1.23),
        ("1,234,567", 1234567.0),
        ("1.234.567", None),
        ("1,234.567,89", None),
        ("NaN", None),
        ("nan", None),
        ("None", None),
        ("NaT", None),
        ("N/A", None),
        ("NA", None),
        ("NM", None),
        ("--", None),
        ("-", None),
        ("—", None),
        ("()", None),
        ("(abc)", None),
        ("1.2.3", None),
        ("1,2,3", 123.0),
        ("1,234,", 1234.0),
        ("abc", None),
        ("infinity", float("inf")),
        ("+inf", float("inf")),
        ("-inf", float("-inf")),
        ("1e3", 1000.0),
        ("1E-3", 0.001),
        ("  42  ", 42.0),
        ("£1,000", 1000.0),
        ("¥1,000", 1000.0),
        ("€1,000", 1000.0),
        ("₹1,000", 1000.0),
        ("₩1,000", 1000.0),
        ("1.234,5", 1234.5),
        ("1,234.5", 1234.5),
        ("1,234,56", 123456.0),
        ("1.234", 1.234),
        ("1,2345", 12345.0),
        ("($1,250.00)", -1250.0),
        ("(US$ 25)", -25.0),
        ("$-25", -25.0),
        ("10%", 10.0),
        ("10.0%", 10.0),
        ("10 times", 10.0),
        ("10 bp", None),
        ("10 pts.", None),
        ("10ps", None),
        ("USD1,000", 1000.0),
        ("usd 1,000", 1000.0),
        ("RMB 1.000,00", 1000.0),
        ("(1,000)", -1000.0),
        ("1,000)", 1000.0),
        ("(1,000", 1000.0),
        ("1 000 000", 1000000.0),
        ("1'000'000", 1000000.0),
        ("0.00", 0.0),
        ("(0)", -0.0),
        (None, None),
        (0, None),
        (1, 1.0),
        (True, None),
        (False, None),
        ([], None),
        ({}, None),
    ],
)
def test_parse_optional_numeric_handles_financial_cell_formats(
    raw: Any, expected: float | None
) -> None:
    actual = html_fs._parse_optional_numeric(raw)
    if expected is None:
        assert actual is None
    elif expected == float("inf"):
        assert actual == float("inf")
    elif expected == float("-inf"):
        assert actual == float("-inf")
    else:
        assert actual == pytest.approx(expected)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        (" 1 ", "1"),
        ("1,234.56", "1234.56"),
        ("1.234,56", "1234.56"),
        ("1,2", "1.2"),
        ("1,23", "1.23"),
        ("1,234", "1234"),
        ("1,234,567", "1234567"),
        ("1.234", "1.234"),
        ("1.2", "1.2"),
        ("1,234.5", "1234.5"),
        ("1.234,5", "1234.5"),
        ("1,234,56", "123456"),
        ("1,234,", "1234"),
        ("1,,234", "1234"),
        ("-1,234.56", "-1234.56"),
        ("1.000.000,00", "1000000.00"),
        ("1,000,000.00", "1000000.00"),
        ("123", "123"),
        ("-123", "-123"),
        ("1e3", "1e3"),
        ("+1,000", "+1000"),
        (",5", ".5"),
        ("5,", "5"),
        ("1,234,567,890", "1234567890"),
        ("1,2,3,4", "1234"),
        ("1.2.3", "1.2.3"),
        (" 1,25 ", "1.25"),
        ("1.234,56", "1234.56"),
        ("1,234.56", "1234.56"),
    ],
)
def test_normalize_numeric_separators_distinguishes_decimal_and_grouping_marks(
    raw: str, expected: str
) -> None:
    assert html_fs.normalize_numeric_separators(raw) == expected


@pytest.mark.parametrize(
    ("scope", "date_text", "expected"),
    [
        ("", "", None),
        ("", "2024-03-31", "2024-03-31"),
        ("period ended", "Mar 31, 2024", "2024-03-31"),
        ("Dec 31", "2024", "2024-12-31"),
        ("as of Jan 15", "2024", "2024-01-15"),
        ("as at Feb 30", "2024", "2024-02-29"),
        ("as at Feb 29", "2023", "2023-02-28"),
        ("year ended", "2024", "2024-12-31"),
        ("fiscal year 2024", "", "2024-12-31"),
        ("twelve months ended 2023", "", "2023-12-31"),
        ("as of", "FY 2024", "2024-12-31"),
        ("as at", "Q2 2024", "2024-06-30"),
        ("quarter ended", "Q3 2024", "2024-09-30"),
        ("", "H1 2024", "2024-06-30"),
        ("", "9M 2024", "2024-09-30"),
        ("", "6M 2024", "2024-06-30"),
        ("", "Q4 2023", "2023-12-31"),
        ("", "Q1 2023", "2023-03-31"),
        ("", "unknown", None),
        ("no period", "", None),
        ("as of", "2024", "2024-12-31"),
        ("year ended 2024", "", "2024-12-31"),
        ("ended March 31", "2024", "2024-03-31"),
        ("as of April 31", "2024", "2024-04-30"),
        ("as of May 0", "2024", "2024-12-31"),
        ("period ended", "2024/02/29", "2024-02-29"),
        ("period ended", "2023/02/29", None),
        ("", "FY 1899", "1899-12-31"),
        ("", "FY 2101", "2101-12-31"),
        ("", "FY 2100", "2100-12-31"),
        ("Three months ended", "Jun 30, 2024", "2024-06-30"),
        ("Nine months ended", "Sep 30, 2024", "2024-09-30"),
        ("Six months ended", "Jun 30, 2024", "2024-06-30"),
        ("as of 2024", "March 31, 2024", "2024-03-31"),
        ("", "First quarter 2024", "2024-03-31"),
        ("", "second quarter 2024", "2024-06-30"),
        ("", "third quarter 2024", "2024-09-30"),
        ("", "fourth quarter 2024", "2024-12-31"),
        ("", "2024 Q1", "2024-03-31"),
        ("", "2024 2Q", "2024-06-30"),
        ("", "2024 H1", "2024-06-30"),
        ("", "2024 2H", "2024-12-31"),
    ],
)
def test_normalize_period_end_resolves_dates_and_coarse_fiscal_periods(
    scope: str, date_text: str, expected: str | None
) -> None:
    assert html_fs._normalize_period_end(scope_text=scope, date_text=date_text) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("HK$", "HKD"),
        ("US$", "USD"),
        ("RMB", "CNY"),
        ("CNY", "CNY"),
        ("$", "USD"),
        ("EUR", "EUR"),
        ("HKD", "HKD"),
        ("usd", "usd"),
        (None, None),
        (" USD ", " USD "),
        ("£", "£"),
    ],
)
def test_map_currency_code_maps_known_symbols_and_preserves_unknowns(
    raw: str | None, expected: str | None
) -> None:
    assert html_fs._map_currency_code(raw) == expected


@pytest.mark.parametrize(
    ("scope", "header", "expected"),
    [
        ("", "", None),
        ("", "HK$ millions", "HK$"),
        ("", "US$ per share", "US$"),
        ("", "RMB thousand", "RMB"),
        ("", "EUR", "EUR"),
        ("", "GBP millions", "GBP"),
        ("", "BRL", "BRL"),
        ("", "$ USD", "$"),
        ("", "HK$ and US$", "HK$"),
        ("", "RMB and EUR", "RMB"),
        ("", "eur", "EUR"),
        ("", "gbp", "GBP"),
        ("", "brl", "BRL"),
        ("", "not a currency", None),
        ("US$ unless otherwise stated", "", "US$"),
        ("The amounts are in HK$", "", "HK$"),
        ("Amounts in CNY", "", None),
        ("Currency: EUR", "", "EUR"),
        ("Currency GBP", "", "GBP"),
        ("Currency BRL", "", "BRL"),
        ("Currency: USD", "", None),
        ("Dollars", "", None),
        ("", "US$", "US$"),
        ("", "HK$", "HK$"),
        ("", "RMB", "RMB"),
        ("", "$", "$"),
        ("", "BRL", "BRL"),
        ("", "EUR", "EUR"),
        ("", "GBP", "GBP"),
        ("", "HK$ (millions)", "HK$"),
    ],
)
def test_extract_currency_for_column_prefers_specific_currency_markers(
    scope: str, header: str, expected: str | None
) -> None:
    assert (
        html_fs._extract_currency_for_column(
            scope_text=scope,
            column_header_text=header,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("caption", "expected"),
    [
        (None, None),
        ("", None),
        ("Consolidated statement", None),
        ("Amounts in thousands", "thousands"),
        ("Amounts in millions", "millions"),
        ("IN THOUSANDS", "thousands"),
        ("In millions of dollars", "millions"),
        ("Thousands", None),
        ("Millions", None),
        ("in thousands and millions", "thousands"),
        ("The table (in millions)", "millions"),
    ],
)
def test_infer_scale_from_caption_requires_explicit_scale_wording(
    caption: str | None, expected: str | None
) -> None:
    assert html_fs._infer_scale_from_caption(caption) == expected


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ([], None),
        ([""], None),
        (["nan"], None),
        (["NaN", "Revenue"], "Revenue"),
        (["1", "Revenue"], "Revenue"),
        (["Revenue", "100"], "Revenue"),
        (["  Cash   and equivalents ", "100"], "Cash and equivalents"),
        (["None", "Total assets"], "Total assets"),
        (["N/A", "Liabilities"], "Liabilities"),
        (["1,000", "Revenue"], "Revenue"),
        (["-", "Equity"], "Equity"),
        (["0", "Operating income"], "Operating income"),
        (["", "100", "Cost of sales"], "Cost of sales"),
        (["nan", "—", "Gross profit"], "Gross profit"),
        (["", "", "", "", "", "Cash"], "Cash"),
        (["", "", "", "", "", "", "ignored beyond six"], None),
        (["", "N/M", ""], None),
        (["--", "Accounts receivable"], "Accounts receivable"),
        (["1e3", "Other income"], "Other income"),
        (["2024", "Period"], "Period"),
        (["USD 100", "Net sales"], "Net sales"),
        (["$10", "Tax"], "Tax"),
        (["(100)", "Total"], "Total"),
        (["10%", "Margin"], "Margin"),
        (["False", "Description"], "False"),
        (["Revenue", "Revenue"], "Revenue"),
        (["  ", "  ", "  "], None),
        (["NaT", "Deferred tax"], "Deferred tax"),
        (["NM", "Book value"], "Book value"),
        (["-0.1", "Share count"], "Share count"),
    ],
)
def test_extract_row_label_skips_numeric_and_missing_cells(
    row: list[str], expected: str | None
) -> None:
    assert html_fs._extract_row_label(row) == expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], []),
        ([["Cash", 10, 20], ["Revenue", 30, 40]], [1, 2]),
        ([["Cash", 10, ""], ["Revenue", 20, ""]], [1]),
        ([["Cash", "1,000", "1,100"], ["Revenue", "2,000", "2,100"]], [1, 2]),
        ([["Cash", "10"], ["Revenue", "20"]], [1]),
        ([["Cash", "10"], ["Revenue", ""]], []),
        ([["Cash", "10", ""], ["Revenue", "", "20"]], []),
        ([["Cash", "10", "20"], ["Revenue", "", ""]], []),
        ([["Cash", "2024", "2023"], ["Revenue", "2023", "2022"]], [1, 2]),
        ([["Cash", "N/A", "1"], ["Revenue", "", "2"]], [2]),
        ([["Cash", "1", "2"], ["Revenue", "3", "4"], ["Assets", "5", "6"]], [1, 2]),
        ([["Cash", "1"], ["Revenue", "2"]], [1]),
        ([["Cash", "1", "bad"], ["Revenue", "bad", "2"]], []),
        ([["Cash", "1", "2"], ["Revenue", "3"]], [1]),
        ([["Cash", "1", "2"], ["Revenue", "3", "4"]], [1, 2]),
        ([["Cash", "", "", "1"], ["Revenue", "", "", "2"]], [3]),
        ([["Cash", "1", "2"], ["Revenue", "3", "4"]], [1, 2]),
        ([["Cash", "US$ 1", "US$ 2"], ["Revenue", "US$ 3", "US$ 4"]], [1, 2]),
        ([["Cash", "1%", "2%"], ["Revenue", "3%", "4%"]], [1, 2]),
        ([["Cash", "—", "10"], ["Revenue", "—", "20"]], [2]),
    ],
)
def test_detect_value_columns_requires_numeric_support_or_period_evidence(
    rows: list[list[str]], expected: list[int]
) -> None:
    matrix = [["", "2024", "2023"], *rows]
    actual = html_fs._detect_value_column_indexes(matrix, header_row_count=1)

    assert actual == expected


@pytest.mark.parametrize(
    ("caption", "context", "matrix", "expected"),
    [
        ("", "", [["Label", "2024"], ["Cash", "1"]], []),
        ("", "As of March 31, 2024", [["Label", "Value"], ["Cash", "1"]], [1]),
        ("", "FY 2024", [["Label", "Value"], ["Cash", "1"]], [1]),
        ("", "", [["Label", "Value"], ["Cash", "1"], ["Assets", "2"]], []),
        ("", "As of March 31, 2024", [["Label", "Value"], ["Cash", "1"], ["Assets", "2"]], [1]),
        ("", "As of March 31, 2024", [["Label", "Value", "Other"], ["Cash", "1", "2"]], []),
        ("", "As of March 31, 2024", [["Label", "Value"], ["Cash", "1"], ["Assets", ""]], [1]),
        ("", "no period", [["Label", "Value"], ["Cash", "1"]], []),
        ("", "Q2 2024", [["Label", "Value"], ["Cash", "1"]], [1]),
        ("", "Year ended 2024", [["Label", "Value"], ["Cash", "1"]], [1]),
        (
            "",
            "As of March 31, 2024",
            [["Label", "Value"], ["Cash", "1", "2"], ["Assets", "3", "4"]],
            [],
        ),
        ("", "As of March 31, 2024", [["Label", "Value"], ["Cash", ""], ["Assets", ""]], []),
        ("", "As of February 30, 2024", [["Label", "Value"], ["Cash", "1"]], [1]),
        ("", "As of March 31, 2024", [["Label", "Value"], ["Cash", "N/A"]], []),
        ("", "As of March 31, 2024", [["Label", "Value"], ["Cash", "10%"]], [1]),
    ],
)
def test_detect_single_period_value_column_only_accepts_one_stable_numeric_column(
    caption: str,
    context: str,
    matrix: list[list[str]],
    expected: list[int],
) -> None:
    scope = html_fs._build_statement_scope_text(
        matrix=matrix,
        header_row_count=1,
        caption=caption,
        context_before=context,
    )

    assert (
        html_fs._detect_single_period_value_column_indexes(
            matrix=matrix,
            header_row_count=1,
            statement_scope_text=scope,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("matrix", "expected"),
    [
        ([], 1),
        ([["Label", "Value"]], 1),
        ([["Label", "2024"], ["Cash", "10"]], 1),
        ([[""], [""], ["Cash", "10"], ["Assets", "20"]], 2),
        ([[""], [""], [""], ["Cash", "10"], ["Assets", "20"]], 3),
        ([[""], [""], [""], [""], ["Cash", "10"]], 4),
        ([[""], [""], [""], [""], [""], [""], [""], ["Cash", "10"]], 7),
        ([[""], [""], [""], [""], [""], [""], [""], [""], ["Cash", "10"]], 3),
        ([["Description", "Status"], ["Cash", "Available"]], 1),
    ],
)
def test_infer_header_row_count_uses_first_likely_data_row_or_bounded_default(
    matrix: list[list[str]], expected: int
) -> None:
    assert html_fs._infer_header_row_count(matrix) == expected


@pytest.mark.parametrize(
    ("table", "frame"),
    [
        ("unparsed", None),
        ("empty", pd.DataFrame()),
        ("single-row", pd.DataFrame([["Period", "2024"]])),
        (
            "two-year-periods",
            pd.DataFrame(
                [
                    ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                    ["Cash and equivalents", "$1,000", "$900"],
                    ["Total assets", "$2,000", "$1,800"],
                    ["Revenue", "$500", "$450"],
                ]
            ),
        ),
        (
            "quarter-periods",
            pd.DataFrame(
                [
                    ["", "Three months ended March 31, 2024", "Three months ended March 31, 2023"],
                    ["Net income", "100", "90"],
                    ["Revenue", "500", "450"],
                    ["Expenses", "300", "280"],
                ]
            ),
        ),
        (
            "single-period-caption",
            pd.DataFrame(
                [
                    ["Statement", "Value"],
                    ["Cash", "100"],
                    ["Assets", "200"],
                    ["Equity", "50"],
                ]
            ),
        ),
        (
            "invalid-no-period",
            pd.DataFrame([["Label", "Value"], ["Cash", "100"], ["Assets", "200"]]),
        ),
        (
            "multiline-header",
            pd.DataFrame(
                [
                    ["", "Year ended", "Year ended"],
                    ["", "December 31, 2024", "December 31, 2023"],
                    ["Cash", "100", "90"],
                    ["Assets", "200", "180"],
                    ["Equity", "50", "45"],
                ]
            ),
        ),
        (
            "sparse",
            pd.DataFrame(
                [
                    ["", "2024", "2023"],
                    ["Cash", "100", None],
                    ["Assets", "200", "180"],
                    ["Equity", None, "45"],
                ]
            ),
        ),
        (
            "non-data-table",
            pd.DataFrame(
                [["Description", "Status"], ["Cash", "Available"], ["Assets", "Reported"]]
            ),
        ),
    ],
)
def test_parse_statement_table_rejects_low_confidence_and_accepts_date_columns(
    table: str, frame: pd.DataFrame | None
) -> None:
    candidate = SimpleNamespace(
        caption="Consolidated financial statements in thousands",
        context_before="For the year ended December 31, 2024",
    )
    parsed = html_fs._parse_statement_table(
        table=candidate if frame is not None else table,
        parse_table_dataframe=lambda _table: frame,
    )
    if frame is None or table in {"empty", "single-row", "non-data-table"}:
        assert parsed is None
    else:
        assert parsed is not None
        assert parsed.periods
        assert parsed.rows


@pytest.mark.parametrize(
    ("tables", "expected_count"),
    [
        ([], 0),
        ([pd.DataFrame()], 0),
        ([pd.DataFrame([["Label", "2024"]])], 0),
        (
            [
                pd.DataFrame(
                    [
                        ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                        ["Cash", "100", "90"],
                        ["Assets", "200", "180"],
                        ["Revenue", "50", "45"],
                        ["Equity", "70", "60"],
                        ["Debt", "30", "25"],
                    ]
                )
            ],
            1,
        ),
        (
            [
                pd.DataFrame(
                    [
                        ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                        ["Cash", "100", "90"],
                        ["Assets", "200", "180"],
                        ["Revenue", "50", "45"],
                        ["Equity", "70", "60"],
                        ["Debt", "30", "25"],
                    ]
                ),
                pd.DataFrame(
                    [
                        ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                        ["Cash", "100", "90"],
                        ["Assets", "200", "180"],
                        ["Revenue", "50", "45"],
                        ["Equity", "70", "60"],
                        ["Debt", "30", "25"],
                    ]
                ),
            ],
            1,
        ),
        (
            [
                pd.DataFrame(
                    [
                        ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                        ["Cash", "100", "90"],
                        ["Assets", "200", "180"],
                        ["Revenue", "50", "45"],
                        ["Equity", "70", "60"],
                        ["Debt", "30", "25"],
                    ]
                ),
                pd.DataFrame(
                    [
                        ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                        ["Liabilities", "40", "35"],
                        ["Equity", "70", "60"],
                        ["Debt", "30", "25"],
                    ]
                ),
            ],
            2,
        ),
        (
            [
                pd.DataFrame(
                    [
                        ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
                        ["Cash", "100", "90"],
                        ["Assets", "200", "180"],
                        ["Revenue", "50", "45"],
                        ["Equity", "70", "60"],
                        ["Debt", "30", "25"],
                    ]
                ),
                pd.DataFrame([["Label", "Value"], ["Cash", "100"], ["Assets", "200"]]),
            ],
            1,
        ),
    ],
)
def test_build_html_statement_result_aggregates_candidate_tables(
    tables: list[Any], expected_count: int
) -> None:
    wrapped = [
        SimpleNamespace(
            caption="Consolidated financial statements in millions",
            context_before="For the year ended December 31, 2024",
            dataframe=table,
        )
        for table in tables
    ]
    result = html_fs.build_html_statement_result_from_tables(
        statement_type="income_statement",
        tables=wrapped,
        parse_table_dataframe=lambda table: table.dataframe,
    )
    if expected_count == 0:
        assert result is None
        return
    assert result is not None
    assert result["statement_type"] == "income_statement"
    assert result["data_quality"] == "extracted"
    assert result["periods"]
    assert result["rows"]
    assert result["currency"] is None or isinstance(result["currency"], str)
    assert result["units"] == "millions" or result["units"] is None
    assert result["statement_locator"]


@pytest.mark.parametrize(
    ("labels", "patterns", "min_hits", "min_rows", "selected"),
    [
        ([], (), 1, 1, False),
        (["Revenue", "Assets"], (re.compile("revenue", re.I),), 1, 1, True),
        (["Revenue", "Assets"], (re.compile("cash", re.I),), 1, 1, False),
        (["Revenue", "Assets"], (re.compile("revenue", re.I),), 2, 1, False),
        (
            ["Revenue", "Assets"],
            (re.compile("revenue", re.I), re.compile("assets", re.I)),
            2,
            1,
            True,
        ),
        (
            ["Revenue", "Assets"],
            (re.compile("revenue", re.I), re.compile("assets", re.I)),
            3,
            1,
            False,
        ),
        (["Revenue"], (re.compile("revenue", re.I),), 1, 2, False),
        (["Revenue", "Assets", "Cash"], (re.compile("revenue", re.I),), 1, 3, True),
        (["revenue", "REVENUE"], (re.compile("revenue", re.I),), 1, 1, True),
        (["Revenue and revenue"], (re.compile("revenue", re.I),), 1, 1, True),
        (["Cash", "Assets"], (re.compile("cash", re.I),), 1, 1, True),
        (["Sales", "Costs"], (re.compile("sales", re.I), re.compile("costs", re.I)), 2, 2, True),
    ],
)
def test_select_statement_tables_applies_row_signal_and_minimum_thresholds(
    labels: list[str],
    patterns: tuple[re.Pattern[str], ...],
    min_hits: int,
    min_rows: int,
    selected: bool,
) -> None:
    rows = [["", "Year ended December 31, 2024", "Year ended December 31, 2023"]]
    rows.extend([[label, "10", "9"] for label in labels])
    table = SimpleNamespace(dataframe=pd.DataFrame(rows))
    result = html_fs.select_html_statement_tables_by_row_signals(
        tables=[table],
        line_item_patterns=patterns,
        min_hits=min_hits,
        min_row_count=min_rows,
        parse_table_dataframe=lambda item: item.dataframe,
    )
    assert bool(result) is selected
    if selected:
        assert result == [table]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], []),
        ([{"label": "", "values": [1]}], []),
        (
            [{"label": "Cash", "values": [1]}, {"label": "Cash", "values": [1]}],
            [{"concept": "", "label": "Cash", "values": [1]}],
        ),
        (
            [
                {"concept": "cash", "label": " Cash ", "values": [1]},
                {"concept": "asset", "label": "Cash", "values": [1]},
            ],
            [{"concept": "cash", "label": "Cash", "values": [1]}],
        ),
        (
            [{"label": "Cash", "values": [1]}, {"label": "Cash", "values": [2]}],
            [
                {"concept": "", "label": "Cash", "values": [1]},
                {"concept": "", "label": "Cash", "values": [2]},
            ],
        ),
        (
            [{"label": "Cash", "values": [None]}, {"label": "cash", "values": [None]}],
            [
                {"concept": "", "label": "Cash", "values": [None]},
                {"concept": "", "label": "cash", "values": [None]},
            ],
        ),
        ([{"label": "Assets", "values": "100"}], []),
        (
            [{"label": "Assets", "values": [1, "bad"]}],
            [{"concept": "", "label": "Assets", "values": [1, None]}],
        ),
        (
            [{"label": "Assets", "values": [True, 2]}],
            [{"concept": "", "label": "Assets", "values": [True, 2]}],
        ),
        (
            [{"label": "  A   B ", "values": [1.5]}],
            [{"concept": "", "label": "A B", "values": [1.5]}],
        ),
    ],
)
def test_dedupe_statement_rows_normalizes_labels_and_value_signatures(
    rows: list[dict[str, Any]], expected: list[dict[str, Any]]
) -> None:
    assert html_fs._dedupe_statement_rows(rows) == expected


def test_dataframe_to_matrix_normalizes_missing_and_mixed_cells() -> None:
    dataframe = pd.DataFrame(
        [
            [" Revenue ", 100, None],
            ["Total assets", float("nan"), " 1,200 "],
            ["Equity", pd.NA, "—"],
        ]
    )

    assert html_fs._dataframe_to_matrix(dataframe) == [
        ["Revenue", "100", ""],
        ["Total assets", "", "1,200"],
        ["Equity", "", "—"],
    ]


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (["Cash", "1", "2"], True),
        (["Revenue", "1", "2"], True),
        (["Year ended", "1", "2"], False),
        (["As of March 31", "1", "2"], False),
        (["Unaudited", "1", "2"], False),
        (["Note 2", "1", "2"], False),
        (["Cash", "2024", "2023"], False),
        (["Cash", "1", ""], True),
        (["Cash", "", "1"], True),
        (["Cash", "N/A", "1"], True),
        (["Cash", "N/A", ""], False),
        (["", "1", "2"], False),
        (["nan", "1", "2"], False),
        (["Assets", "1,000", "2,000"], True),
        (["Assets", "(1,000)", "(2,000)"], True),
        (["Assets", "$1", "$2"], True),
        (["Assets", "Q1 2024", "Q1 2023"], False),
        (["Assets", "2100", "2000"], False),
        (["Assets", "1899", "1900"], True),
        (["Assets", "1900", "1900"], False),
    ],
)
def test_is_likely_data_row_distinguishes_line_items_from_period_headers(
    row: list[str], expected: bool
) -> None:
    assert html_fs._is_likely_data_row(row) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1899.0, False),
        (1900.0, True),
        (1901.0, True),
        (1999.0, True),
        (2000.0, True),
        (2024.0, True),
        (2099.0, True),
        (2100.0, True),
        (2101.0, False),
        (1900.5, False),
        (2000.1, False),
        (-1900.0, False),
        (0.0, False),
        (float("nan"), False),
        (float("inf"), False),
        (float("-inf"), False),
        (1900.0000001, False),
        (2099.0, True),
        (1950.0, True),
        (2020.0, True),
        (1899.9, False),
        (2100.1, False),
        (2010.0, True),
        (1990.0, True),
        (1900.0, True),
        (2100.0, True),
        (1901.5, False),
        (2001.5, False),
        (2024.5, False),
        (float("-0.0"), False),
    ],
)
def test_is_year_like_numeric_requires_integral_year_range(value: float, expected: bool) -> None:
    assert html_fs._is_year_like_numeric(value) is expected


@pytest.mark.parametrize(
    ("scope", "period_end", "expected"),
    [
        ("three months ended", "2024-03-31", "Q1"),
        ("three months ended", "2024-06-30", "Q2"),
        ("three months ended", "2024-09-30", "Q3"),
        ("three months ended", "2024-12-31", "Q4"),
        ("quarter ended", "2024-03-31", "Q1"),
        ("quarter ended", "2024-06-30", "Q2"),
        ("quarter ended", "2024-09-30", "Q3"),
        ("quarter ended", "2024-12-31", "Q4"),
        ("three-month period", "2024-03-31", "Q1"),
        ("three-month period", "2024-06-30", "Q2"),
        ("three-month period", "2024-09-30", "Q3"),
        ("three-month period", "2024-12-31", "Q4"),
        ("nine months ended", "2024-09-30", "Q3"),
        ("nine months ended", "2024-06-30", None),
        ("six months ended", "2024-06-30", "H1"),
        ("six months ended", "2024-12-31", "H2"),
        ("six months ended", "2024-03-31", None),
        ("twelve months ended", "2024-12-31", "FY"),
        ("year ended", "2024-12-31", "FY"),
        ("fiscal year 2024", "2024-12-31", "FY"),
        ("as of", "2024-03-31", "Q1"),
        ("as of", "2024-06-30", "Q2"),
        ("as of", "2024-09-30", "Q3"),
        ("as of", "2024-12-31", "FY"),
        ("as at", "2024-01-31", None),
        ("as of", "2024-04-30", None),
        ("", "2024-03-31", None),
        ("Q2 2024", "2024-06-30", "Q2"),
        ("H1 2024", "2024-06-30", "H1"),
        ("FY2024", "2024-12-31", "FY"),
        ("first quarter 2024", "2024-03-31", "Q1"),
        ("year ended 2024", "2024-06-30", "FY"),
        ("as of Q1 2024", "2024-06-30", "Q1"),
    ],
)
def test_infer_fiscal_period_prefers_explicit_scope_then_period_end_month(
    scope: str, period_end: str, expected: str | None
) -> None:
    assert html_fs._infer_fiscal_period(scope_text=scope, period_end=period_end) == expected


@pytest.mark.parametrize(
    ("header_rows", "column", "expected"),
    [
        ([["", "Year ended", "Year ended"], ["", "2024", "2023"]], 1, "Year ended 2024"),
        ([["", "", ""], ["", "2024", "2023"]], 1, "2024"),
        ([["Label", "", "2024"]], 1, "Label"),
        ([["Label", "", "2024"]], 2, "2024"),
        ([["Label", "2024"]], 1, "2024"),
        ([["Label", "2024"]], 0, "Label"),
        ([["Label"]], 5, ""),
        ([["A", "B", "C", "D"]], 3, "D"),
        ([["A", "B", "C", "D"]], 5, "D"),
        ([["", "A", "", "D"]], 2, "A"),
        ([["", "A", "", "D"]], 3, "D"),
        ([["A", "", "", "D"]], 2, "A"),
        ([["A", "", "", "D"]], 3, "D"),
        ([["", "", "C", "D"]], 1, ""),
        ([["A", "B", "C"]], -1, "C"),
        ([["A", "B", "C"]], -2, "B"),
        ([["A", "  ", "C"]], 1, "A"),
        ([["A", "B", "C"]], 2, "C"),
        ([["A", "B", "C"]], 4, "C"),
        ([["", "", ""]], 1, ""),
        ([["A", "B"]], 3, "B"),
        ([["A", "B", "C"]], 3, "C"),
        ([["A", "B", "C"]], 0, "A"),
        ([["A", "B", "C"]], 1, "B"),
    ],
)
def test_collect_header_window_uses_nearby_nonempty_header_cells(
    header_rows: list[list[str]], column: int, expected: str
) -> None:
    assert (
        html_fs._collect_column_header_text(header_rows=header_rows, column_index=column)
        == expected
    )


def test_build_html_statement_result_preserves_required_schema_for_two_periods() -> None:
    dataframe = pd.DataFrame(
        [
            ["", "Year ended December 31, 2024", "Year ended December 31, 2023"],
            ["Cash", "US$ 1,000", "US$ 900"],
            ["Total assets", "US$ 2,000", "US$ 1,800"],
            ["Revenue", "US$ 500", "US$ 450"],
            ["Net income", "US$ 100", "US$ 90"],
            ["Equity", "US$ 700", "US$ 600"],
        ]
    )
    table = SimpleNamespace(
        dataframe=dataframe,
        caption="Consolidated statements (in thousands)",
        context_before="For the year ended December 31, 2024",
    )

    result = html_fs.build_html_statement_result_from_tables(
        statement_type="income_statement",
        tables=[table],
        parse_table_dataframe=lambda candidate: candidate.dataframe,
    )

    assert result is not None
    assert result["periods"] == [
        {"period_end": "2024-12-31", "fiscal_year": 2024, "fiscal_period": "FY"},
        {"period_end": "2023-12-31", "fiscal_year": 2023, "fiscal_period": "FY"},
    ]
    assert result["currency"] is None
    assert result["units"] == "thousands"
    assert result["scale"] == "thousands"
    assert result["data_quality"] == "extracted"
    assert result["statement_locator"]
    assert {row["label"] for row in result["rows"]} >= {
        "Cash",
        "Total assets",
        "Revenue",
        "Net income",
        "Equity",
    }


@pytest.mark.parametrize(
    ("header", "rows", "expected"),
    [
        ("Year ended December 31, 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("Q1 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("", [["Cash", "1"], ["Assets", "2"]], False),
        ("Year ended December 31, 2024", [["Cash", "one"], ["Assets", "two"]], False),
        ("FY 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("As of March 31, 2024", [["Cash", "1"]], True),
        ("As of February 30, 2024", [["Cash", "1"]], True),
        ("2024", [["Cash", "1"], ["Assets", "2"]], False),
        ("2024", [["Cash", "text"], ["Assets", "text"]], False),
        ("endedSep 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("First quarter 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("H1 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("9M 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("6M 2024", [["Cash", "1"], ["Assets", "2"]], True),
        ("unknown period", [["Cash", "1"], ["Assets", "2"]], False),
    ],
)
def test_parse_statement_table_requires_stable_period_and_numeric_line_items(
    header: str, rows: list[list[str]], expected: bool
) -> None:
    frame = pd.DataFrame([["Label", header], *rows])
    table = SimpleNamespace(caption="", context_before="")

    parsed = html_fs._parse_statement_table(
        table=table,
        parse_table_dataframe=lambda _: frame,
    )

    assert (parsed is not None) is expected
