"""Exercise SEC annual-report marker grammars across item IDs and layouts."""

from __future__ import annotations

import re
from itertools import product

import pytest

from scripts.filings.fins.processors import ten_k_form_common as ten_k
from scripts.filings.fins.processors import twenty_f_form_common as twenty_f

TEN_K_ITEMS = (
    "1",
    "1A",
    "1B",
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
    "9B",
    "9C",
    "10",
    "11",
    "12",
    "13",
    "14",
    "15",
)
TWENTY_F_ITEMS = (
    "1",
    "2",
    "3",
    "4",
    "4A",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
    "11",
    "12",
    "13",
    "14",
    "15",
    "16A",
    "16B",
    "16C",
    "16D",
    "16E",
    "16F",
    "16G",
    "16H",
    "16I",
    "16J",
    "17",
    "18",
    "19",
)
BODY = (
    "The company disclosed operating performance, financial resources, "
    "market conditions, governance responsibilities, and related risks. "
) * 12

TEN_K_PREFIX_STYLES = (
    "Item {token}. {heading}",
    "ITEM\t{token}:\t{heading}",
    "item {token} - {heading}",
    "Item {token} – {heading}",
    "item {token}—{heading}",
    "Item {token}\t{heading}",
)
TEN_K_BARE_TITLES = {
    "1": "Business",
    "1A": "Risk Factors",
    "1C": "Cybersecurity",
    "2": "Properties",
    "3": "Legal Proceedings",
    "4": "Mine Safety",
    "5": "Market for Equity",
    "6": "Management",
    "7": "Management's Discussion and Analysis",
    "7A": "Quantitative and Qualitative Disclosures About Market Risk",
    "8": "Financial Statements",
    "9": "Changes in and Disagreements with Accountants",
    "9A": "Controls and Procedures",
    "10": "Directors",
    "11": "Executive Compensation",
    "12": "Security Ownership",
    "13": "Certain Relationships",
    "14": "Principal Accountant",
    "15": "Exhibits",
}
TEN_K_BARE_STYLES = (
    "{token}. {heading}",
    "{token}: {heading}",
    "{token} - {heading}",
    "{token} – {heading}",
    "{token} — {heading}",
    "{token}\t{heading}",
)
TEN_K_BARE_CASES = [
    (token, style.format(token=token, heading=heading))
    for token, heading in TEN_K_BARE_TITLES.items()
    for style in TEN_K_BARE_STYLES
]
TWENTY_F_PREFIX_STYLES = (
    "Item {token}. {heading}",
    "ITEM\t{token}:\t{heading}",
    "item {token} - {heading}",
    "Item {token} – {heading}",
    "item {token}—{heading}",
    "Item {token} {heading}",
    " ITEM {token} : {heading}",
    "Item {token}.\n{heading}",
)
TWENTY_F_BARE_TITLES = {
    "3": "Key Information",
    "4": "Information on the Company",
    "5": "Operating and Financial Review",
    "8": "Financial Statements",
    "15": "Controls and Procedures",
    "17": "Additional Information",
    "18": "Financial Statements",
    "19": "Exhibits",
}
TWENTY_F_BARE_STYLES = TEN_K_BARE_STYLES


def _ten_k_text(target_token: str, target_heading: str) -> str:
    sections = []
    for token in TEN_K_ITEMS:
        heading = target_heading if token == target_token else f"Item {token}. Section"
        sections.append(f"{heading}\n{BODY}")
    return "\n".join(sections) + "\nSIGNATURES\nAuthorized signatures"


def _twenty_f_text(target_token: str, target_heading: str) -> str:
    sections = []
    for token in TWENTY_F_ITEMS:
        heading = target_heading if token == target_token else f"Item {token}. Section"
        sections.append(f"{heading}\n{BODY}")
    return "\n".join(sections) + "\nSIGNATURES\nAuthorized signatures"


def _contains_item(title: str | None, token: str) -> bool:
    return bool(title and re.search(rf"\bItem {re.escape(token)}\b", title))


@pytest.mark.parametrize(
    ("token", "style"),
    list(product(TEN_K_ITEMS, TEN_K_PREFIX_STYLES)),
    ids=lambda value: str(value),
)
def test_ten_k_markers_recognize_prefixed_item_layouts(token: str, style: str) -> None:
    target_heading = style.format(token=token, heading="Substantive section")
    markers = ten_k._build_ten_k_markers(_ten_k_text(token, target_heading))

    assert any(_contains_item(title, token) for _, title in markers)


@pytest.mark.parametrize(
    ("token", "target_heading"),
    TEN_K_BARE_CASES,
    ids=lambda value: str(value),
)
def test_ten_k_markers_recognize_unprefixed_statutory_headings(
    token: str, target_heading: str
) -> None:
    markers = ten_k._build_ten_k_markers(_ten_k_text(token, target_heading))

    assert any(_contains_item(title, token) for _, title in markers)


@pytest.mark.parametrize(
    ("token", "style"),
    list(product(TWENTY_F_ITEMS, TWENTY_F_PREFIX_STYLES)),
    ids=lambda value: str(value),
)
def test_twenty_f_markers_recognize_prefixed_item_layouts(token: str, style: str) -> None:
    target_heading = style.format(token=token, heading="Substantive section")
    markers = twenty_f._build_twenty_f_markers(_twenty_f_text(token, target_heading))

    assert any(_contains_item(title, token) for _, title in markers)


@pytest.mark.parametrize(
    ("token", "target_heading"),
    [
        (token, style.format(token=token, heading=heading))
        for token, heading in TWENTY_F_BARE_TITLES.items()
        for style in TWENTY_F_BARE_STYLES
    ],
    ids=lambda value: str(value),
)
def test_twenty_f_markers_recognize_unprefixed_statutory_headings(
    token: str, target_heading: str
) -> None:
    markers = twenty_f._build_twenty_f_markers(_twenty_f_text(token, target_heading))

    assert any(_contains_item(title, token) for _, title in markers)
