"""High-value heading and contents-page cases for SEC annual and quarterly filings."""

from __future__ import annotations

import re

import pytest

from scripts.filings.fins.processors.sec_form_section_common import _VirtualSection
from scripts.filings.fins.processors.ten_k_form_common import (
    _build_ten_k_markers,
    expand_ten_k_virtual_sections_content,
)
from scripts.filings.fins.processors.ten_q_form_common import (
    _build_ten_q_markers,
    expand_ten_q_virtual_sections_content,
)
from scripts.filings.fins.processors.twenty_f_form_common import (
    _build_twenty_f_markers,
    _select_preferred_twenty_f_text,
)

_FILLER = "The issuer reported operating results, liquidity, and financial risks. " * 28
_STYLES = ("period", "colon", "dash", "plain")

_TEN_K_ITEMS = (
    ("1", "Business", "I"),
    ("1A", "Risk Factors", "I"),
    ("1B", "Unresolved Staff Comments", "I"),
    ("1C", "Cybersecurity", "I"),
    ("2", "Properties", "I"),
    ("3", "Legal Proceedings", "I"),
    ("4", "Mine Safety Disclosures", "I"),
    ("5", "Market for Registrant's Common Equity", "II"),
    ("6", "Selected Financial Data", "II"),
    ("7", "Management's Discussion and Analysis", "II"),
    ("7A", "Quantitative and Qualitative Disclosures About Market Risk", "II"),
    ("8", "Financial Statements and Supplementary Data", "II"),
    ("9", "Changes in and Disagreements With Accountants", "II"),
    ("9A", "Controls and Procedures", "II"),
    ("9B", "Other Information", "II"),
    ("9C", "Disclosure Regarding Foreign Jurisdictions", "II"),
    ("10", "Directors, Executive Officers and Corporate Governance", "III"),
    ("11", "Executive Compensation", "III"),
    ("12", "Security Ownership of Certain Beneficial Owners", "III"),
    ("13", "Certain Relationships and Related Transactions", "III"),
    ("14", "Principal Accountant Fees and Services", "III"),
    ("15", "Exhibits and Financial Statement Schedules", "IV"),
)

_TWENTY_F_ITEMS = (
    ("1", "Identity of Directors, Senior Management and Advisers", "I"),
    ("2", "Offer Statistics and Expected Timetable", "I"),
    ("3", "Key Information", "I"),
    ("4", "Information on the Company", "I"),
    ("4A", "Unresolved Staff Comments", "I"),
    ("5", "Operating and Financial Review and Prospects", "II"),
    ("6", "Directors, Senior Management and Employees", "II"),
    ("7", "Major Shareholders and Related Party Transactions", "II"),
    ("8", "Financial Information", "II"),
    ("9", "The Offer and Listing", "II"),
    ("10", "Additional Information", "II"),
    ("11", "Quantitative and Qualitative Disclosures About Market Risk", "II"),
    ("12", "Description of Securities Other Than Equity Securities", "II"),
    ("13", "Defaults, Dividend Arrearages and Delinquencies", "II"),
    ("14", "Material Modifications to the Rights of Security Holders", "II"),
    ("15", "Controls and Procedures", "III"),
    ("16A", "Audit Committee Financial Expert", "III"),
    ("16B", "Code of Ethics", "III"),
    ("16C", "Principal Accountant Fees and Services", "III"),
    ("16D", "Audit Committee Listing Standards", "III"),
    ("16E", "Purchases of Equity Securities by the Issuer", "III"),
    ("16F", "Change in Registrant's Certifying Accountant", "III"),
    ("16G", "Corporate Governance", "III"),
    ("16H", "Mine Safety Disclosure", "III"),
    ("16I", "Disclosure Regarding Foreign Jurisdictions", "III"),
    ("16J", "Insider Trading Policies", "III"),
    ("17", "Financial Statements", "IV"),
    ("18", "Financial Statements", "IV"),
    ("19", "Exhibits", "IV"),
)

_TEN_Q_ITEMS = (
    ("I", "1", "Financial Statements"),
    ("I", "2", "Management's Discussion and Analysis"),
    ("I", "3", "Quantitative and Qualitative Disclosures About Market Risk"),
    ("I", "4", "Controls and Procedures"),
    ("II", "1", "Legal Proceedings"),
    ("II", "1A", "Risk Factors"),
    ("II", "2", "Unregistered Sales of Equity Securities and Use of Proceeds"),
    ("II", "3", "Defaults Upon Senior Securities"),
    ("II", "4", "Mine Safety Disclosures"),
    ("II", "5", "Other Information"),
    ("II", "6", "Exhibits"),
)

_TEN_K_BARE_TOKENS = frozenset(
    {
        "1",
        "1A",
        "1C",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "7A",
        "8",
        "9",
        "9A",
        "10",
        "11",
        "12",
        "13",
        "14",
        "15",
    }
)
_TWENTY_F_BARE_TOKENS = frozenset({"3", "4", "5", "10", "15", "18", "19"})
_TEN_Q_BARE_ITEMS = frozenset(
    {
        ("I", "1"),
        ("I", "2"),
        ("I", "3"),
        ("I", "4"),
        ("II", "1A"),
        ("II", "2"),
        ("II", "4"),
        ("II", "6"),
    }
)


def _heading(token: str, title: str, style: str) -> str:
    if style == "period":
        return f"Item {token}. {title}"
    if style == "colon":
        return f"ITEM {token}: {title}"
    if style == "dash":
        return f"item {token} — {title}"
    if style == "plain":
        return f"Item {token} {title}"
    if style == "bare":
        return f"{token}. {title}"
    raise AssertionError(f"unknown heading style: {style}")


def _document(
    rows: tuple[tuple[str, ...], ...],
    *,
    form: str,
    target: tuple[str, ...] | None = None,
    style: str = "period",
) -> tuple[str, list[int]]:
    parts: list[str] = []
    positions: list[int] = []
    cursor = 0

    def append(text: str) -> None:
        nonlocal cursor
        parts.append(text)
        cursor += len(text)

    append(f"Form {form}\n")
    previous_part = ""
    for row in rows:
        if form == "10-Q":
            part, token, title = row
        else:
            token, title, part = row
        if part and part != previous_part:
            part_title = (
                ("Financial Information" if part == "I" else "Other Information")
                if form == "10-Q"
                else ""
            )
            append(f"\nPart {part}{f' - {part_title}' if part_title else ''}\n")
            previous_part = part
        selected_style = style if target == row else "period"
        positions.append(cursor)
        append(_heading(token, title, selected_style) + "\n" + _FILLER + "\n")
    return "".join(parts), positions


def _item_tokens(markers: list[tuple[int, str | None]]) -> list[str]:
    return [
        match.group(1)
        for _, title in markers
        if title and (match := re.search(r"\bItem ([0-9]+[A-J]?)\b", title))
    ]


def _item_parts(markers: list[tuple[int, str | None]]) -> list[str]:
    return [
        match.group(1)
        for _, title in markers
        if title and (match := re.search(r"\bPart ([IV]+) - Item\b", title))
    ]


def _line_start(text: str, position: int) -> int:
    if text[position : position + 1] == "\n":
        position += 1
    return text.rfind("\n", 0, position) + 1


_MARKER_CASES = [
    pytest.param(form, row, style, id=f"{form}-{row[0] if form != '10-Q' else row[1]}-{style}")
    for form, rows in (("10-K", _TEN_K_ITEMS), ("20-F", _TWENTY_F_ITEMS))
    for row in rows
    for style in _STYLES
] + [
    pytest.param("10-Q", row, style, id=f"10-Q-{row[0]}-{row[1]}-{style}")
    for row in _TEN_Q_ITEMS
    for style in _STYLES
]

_BARE_CASES = (
    [
        pytest.param("10-K", row, id=f"10-K-{row[0]}-bare")
        for row in _TEN_K_ITEMS
        if row[0] in _TEN_K_BARE_TOKENS
    ]
    + [
        pytest.param("20-F", row, id=f"20-F-{row[0]}-bare")
        for row in _TWENTY_F_ITEMS
        if row[0] in _TWENTY_F_BARE_TOKENS
    ]
    + [
        pytest.param("10-Q", row, id=f"10-Q-{row[0]}-{row[1]}-bare")
        for row in _TEN_Q_ITEMS
        if (row[0], row[1]) in _TEN_Q_BARE_ITEMS
    ]
)


@pytest.mark.parametrize(("form", "target", "style"), _MARKER_CASES)
def test_form_marker_builder_keeps_each_statutory_item_in_order(
    form: str, target: tuple[str, ...], style: str
) -> None:
    rows = _TEN_K_ITEMS if form == "10-K" else _TWENTY_F_ITEMS if form == "20-F" else _TEN_Q_ITEMS
    document, expected_positions = _document(rows, form=form, target=target, style=style)
    builder = {
        "10-K": _build_ten_k_markers,
        "20-F": _build_twenty_f_markers,
        "10-Q": _build_ten_q_markers,
    }[form]

    markers = builder(document)

    assert _item_tokens(markers) == [row[0] if form != "10-Q" else row[1] for row in rows]
    assert [
        _line_start(document, position) for position, title in markers if title and "Item " in title
    ] == expected_positions
    if form == "10-Q":
        assert _item_parts(markers) == [row[0] for row in rows]


@pytest.mark.parametrize(("form", "row"), _BARE_CASES)
def test_form_marker_builder_accepts_supported_bare_number_headings(
    form: str, row: tuple[str, ...]
) -> None:
    rows = _TEN_K_ITEMS if form == "10-K" else _TWENTY_F_ITEMS if form == "20-F" else _TEN_Q_ITEMS
    document, expected_positions = _document(rows, form=form, target=row, style="bare")
    builder = {
        "10-K": _build_ten_k_markers,
        "20-F": _build_twenty_f_markers,
        "10-Q": _build_ten_q_markers,
    }[form]

    markers = builder(document)

    assert _item_tokens(markers) == [item[0] if form != "10-Q" else item[1] for item in rows]
    assert [
        _line_start(document, position) for position, title in markers if title and "Item " in title
    ] == expected_positions


def test_twenty_f_item18_fallback_does_not_reuse_item17_financial_statements() -> None:
    rows = tuple(item for item in _TWENTY_F_ITEMS if item[0] != "18")
    full_text, _ = _document(rows, form="20-F")

    markers = _build_twenty_f_markers(full_text)

    assert "18" not in _item_tokens(markers)
    assert any(
        position == full_text.index("Item 17.")
        and title == "Part IV - Item 17 - Financial Statements"
        for position, title in markers
    )


_TOC_PREFIXES = (
    "TABLE OF CONTENTS\n",
    "Contents\n",
    "Form Contents\n",
    "Item / Description / Page\n",
    "Table of Contents\nPart I\n",
    "Index to this report\n",
)


@pytest.mark.parametrize(
    ("form", "rows", "prefix"),
    [
        pytest.param(form, rows, prefix, id=f"{form}-{index}")
        for form, rows in (
            ("10-K", _TEN_K_ITEMS),
            ("20-F", _TWENTY_F_ITEMS),
            ("10-Q", _TEN_Q_ITEMS),
        )
        for index, prefix in enumerate(_TOC_PREFIXES)
    ],
)
def test_form_marker_builder_uses_body_headings_after_contents(
    form: str, rows: tuple[tuple[str, ...], ...], prefix: str
) -> None:
    toc_rows: list[str] = []
    current_part = ""
    for row in rows:
        if form == "10-Q":
            part, token, title = row
        else:
            token, title, part = row
        part_title = (
            ("Financial Information" if part == "I" else "Other Information")
            if form == "10-Q"
            else ""
        )
        part_heading = (
            f"Part {part}{f' - {part_title}' if part_title else ''}\n"
            if part and part != current_part
            else ""
        )
        current_part = part or current_part
        toc_rows.append(
            f"{part_heading}{_heading(token, title, 'period')} .... {len(toc_rows) + 1}\n"
        )
    toc = prefix + "".join(toc_rows) + "\n"
    body, relative_positions = _document(rows, form=form)
    builder = {
        "10-K": _build_ten_k_markers,
        "20-F": _build_twenty_f_markers,
        "10-Q": _build_ten_q_markers,
    }[form]

    markers = builder(toc + body)

    assert _item_tokens(markers) == [row[0] if form != "10-Q" else row[1] for row in rows]
    assert [
        _line_start(toc + body, position)
        for position, title in markers
        if title and "Item " in title
    ] == [len(toc) + position for position in relative_positions]


def test_ten_k_heading_stub_expands_to_body_without_crossing_next_item() -> None:
    full_text = (
        "Form 10-K\nManagement's Discussion and Analysis\n"
        + _FILLER
        + "\nItem 7A. Quantitative and Qualitative Disclosures About Market Risk\n"
        + _FILLER
    )
    item_7a_start = full_text.index("Item 7A.")
    item_7 = _VirtualSection(
        ref="s7",
        title="Part II - Item 7",
        content="Management's Discussion and Analysis 1",
        preview="",
        table_refs=[],
        start=0,
        end=len("Form 10-K\n"),
    )
    item_7a = _VirtualSection(
        ref="s7a",
        title="Part II - Item 7A",
        content=full_text[item_7a_start:],
        preview="",
        table_refs=[],
        start=item_7a_start,
        end=len(full_text),
    )

    expand_ten_k_virtual_sections_content(full_text=full_text, virtual_sections=[item_7, item_7a])

    assert item_7.start == len("Form 10-K\n")
    assert item_7.end == item_7a_start
    assert item_7.content.startswith("Management's Discussion and Analysis\n")
    assert len(item_7.content.split()) >= 80
    assert item_7.preview == " ".join(item_7.content.split())[:200]
    assert item_7a.start == item_7a_start


def test_ten_k_recovers_missing_item_7_from_alias_and_moves_child_sections() -> None:
    full_text = (
        "Item 6. Selected Financial Data\nOverview and Outlook\n"
        + _FILLER * 4
        + "\nItem 7A. Quantitative and Qualitative Disclosures About Market Risk\n"
        + _FILLER
    )
    alias_start = full_text.index("Overview and Outlook")
    boundary_start = full_text.index("Item 7A.")
    item_6 = _VirtualSection(
        ref="s6",
        title="Part II - Item 6",
        content=full_text[:boundary_start],
        preview="",
        table_refs=[],
        child_refs=["alias", "unresolved-child"],
        start=0,
        end=len(full_text),
    )
    alias = _VirtualSection(
        ref="alias",
        title="Overview and Outlook",
        content=full_text[alias_start:boundary_start],
        preview="",
        table_refs=[],
        level=2,
        parent_ref="s6",
        start=alias_start,
        end=boundary_start,
    )
    item_7a = _VirtualSection(
        ref="s7a",
        title="Part II - Item 7A",
        content=full_text[boundary_start:],
        preview="",
        table_refs=[],
        start=boundary_start,
        end=len(full_text),
    )
    sections = [item_6, alias, item_7a]

    expand_ten_k_virtual_sections_content(full_text=full_text, virtual_sections=sections)

    recovered = next(section for section in sections if section.title == "Part II - Item 7")
    assert recovered.ref == "s_recovered_item7"
    assert recovered.start == alias_start and recovered.end == boundary_start
    assert recovered.content == full_text[alias_start:boundary_start].strip()
    assert item_6.end == alias_start
    assert item_6.child_refs == ["unresolved-child"]
    assert alias.parent_ref == recovered.ref
    assert recovered.child_refs == ["alias"]
    assert sections == sorted(
        sections, key=lambda section: (section.start, section.level, section.ref)
    )


def test_ten_q_contents_stub_expands_to_item_body_and_preserves_section_order() -> None:
    contents = (
        "Table of Contents\n"
        "Part I - Financial Information\n"
        "Item 1. Financial Statements .... 1\n"
        "Item 2. Management's Discussion and Analysis .... 5\n\n"
    )
    body = (
        "Part I - Financial Information\nItem 1. Financial Statements\n"
        + _FILLER * 2
        + "\nItem 2. Management's Discussion and Analysis\n"
        + _FILLER * 2
    )
    full_text = contents + body
    item_1_contents_start = contents.index("Item 1.")
    item_2_body_start = full_text.index("Item 2.", len(contents))
    item_1 = _VirtualSection(
        ref="s1",
        title="Part I - Item 1",
        content="Item 1. Financial Statements .... 1",
        preview="",
        table_refs=[],
        start=item_1_contents_start,
        end=contents.index("\n", item_1_contents_start),
    )
    item_2 = _VirtualSection(
        ref="s2",
        title="Part I - Item 2",
        content=full_text[item_2_body_start:],
        preview="",
        table_refs=[],
        start=item_2_body_start,
        end=len(full_text),
    )
    sections = [item_2, item_1]

    expand_ten_q_virtual_sections_content(full_text=full_text, virtual_sections=sections)

    assert item_1.start == len(contents) + body.index("Item 1.")
    assert item_1.end == item_2_body_start
    assert item_1.content.startswith("Item 1. Financial Statements\n")
    assert len(item_1.content.split()) >= 20
    assert item_1.preview == " ".join(item_1.content.split())[:200]
    assert sections == [item_1, item_2]


@pytest.mark.parametrize(
    ("source_text", "parsed_text", "expected"),
    [
        ("", "parsed only", "parsed only"),
        ("source only", "", "source only"),
        ("same", "same", "same"),
        ("better source", "no markers", "better source"),
        ("no markers", "better parsed", "better parsed"),
    ],
)
def test_twenty_f_text_selection_handles_empty_duplicate_and_unusable_inputs(
    source_text: str, parsed_text: str, expected: str
) -> None:
    if source_text == "better source":
        source_text, _ = _document(_TWENTY_F_ITEMS, form="20-F")
        expected = source_text
    if parsed_text == "better parsed":
        parsed_text, _ = _document(_TWENTY_F_ITEMS, form="20-F")
        expected = parsed_text

    assert (
        _select_preferred_twenty_f_text(source_text=source_text, parsed_text=parsed_text)
        == expected
    )
