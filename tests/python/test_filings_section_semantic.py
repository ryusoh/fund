"""Coverage for SEC filing item semantics and hierarchical section paths."""

from __future__ import annotations

import pytest

from scripts.filings.fins.domain.tool_models import SectionType
from scripts.filings.fins.tools.section_semantic import (
    _infer_ten_q_part,
    build_section_path,
    extract_item_number,
    resolve_section_semantic,
)

_TEN_K_ITEMS = [
    ("1", "Business", SectionType.BUSINESS.value),
    ("1A", "Risk Factors", SectionType.RISK_FACTORS.value),
    ("1B", "Unresolved Staff Comments", SectionType.UNRESOLVED_STAFF_COMMENTS.value),
    ("1C", "Cybersecurity", SectionType.CYBERSECURITY.value),
    ("2", "Properties", SectionType.PROPERTIES.value),
    ("3", "Legal Proceedings", SectionType.LEGAL_PROCEEDINGS.value),
    ("4", "Mine Safety Disclosures", SectionType.MINE_SAFETY.value),
    ("5", "Market for Registrant's Common Equity", SectionType.MARKET_FOR_EQUITY.value),
    ("6", "[Reserved]", SectionType.SELECTED_FINANCIAL_DATA.value),
    ("7", "Management's Discussion and Analysis", SectionType.MDA.value),
    (
        "7A",
        "Quantitative and Qualitative Disclosures About Market Risk",
        SectionType.QUANTITATIVE_DISCLOSURES.value,
    ),
    ("8", "Financial Statements and Supplementary Data", SectionType.FINANCIAL_STATEMENTS.value),
    (
        "9",
        "Changes in and Disagreements With Accountants",
        SectionType.CHANGES_DISAGREEMENTS.value,
    ),
    ("9A", "Controls and Procedures", SectionType.CONTROLS_PROCEDURES.value),
    ("9B", "Other Information", SectionType.OTHER_INFORMATION.value),
    ("9C", "Disclosure Regarding Foreign Jurisdictions", SectionType.OTHER_INFORMATION.value),
    (
        "10",
        "Directors, Executive Officers and Corporate Governance",
        SectionType.DIRECTORS.value,
    ),
    ("11", "Executive Compensation", SectionType.EXECUTIVE_COMPENSATION.value),
    ("12", "Security Ownership of Certain Beneficial Owners", SectionType.SECURITY_OWNERSHIP.value),
    (
        "13",
        "Certain Relationships and Related Transactions",
        SectionType.CERTAIN_RELATIONSHIPS.value,
    ),
    ("14", "Principal Accountant Fees and Services", SectionType.PRINCIPAL_ACCOUNTANT.value),
    ("15", "Exhibits and Financial Statement Schedules", SectionType.EXHIBITS.value),
]

_TWENTY_F_ITEMS = [
    ("1", "Identity of Directors, Senior Management and Advisers", SectionType.DIRECTORS.value),
    ("2", "Offer Statistics and Expected Timetable", SectionType.OFFER_LISTING.value),
    ("3", "Key Information", SectionType.KEY_INFORMATION.value),
    ("4", "Information on the Company", SectionType.COMPANY_INFORMATION.value),
    ("4A", "Unresolved Staff Comments", SectionType.UNRESOLVED_STAFF_COMMENTS.value),
    (
        "5",
        "Operating and Financial Review and Prospects",
        SectionType.OPERATING_REVIEW.value,
    ),
    (
        "6",
        "Directors, Senior Management and Employees",
        SectionType.DIRECTORS_EMPLOYEES.value,
    ),
    (
        "7",
        "Major Shareholders and Related Party Transactions",
        SectionType.MAJOR_SHAREHOLDERS.value,
    ),
    ("8", "Financial Information", SectionType.FINANCIAL_INFORMATION.value),
    ("9", "The Offer and Listing", SectionType.OFFER_LISTING.value),
    ("10", "Additional Information", SectionType.ADDITIONAL_INFORMATION.value),
    (
        "11",
        "Quantitative and Qualitative Disclosures About Market Risk",
        SectionType.MARKET_RISK.value,
    ),
    (
        "12",
        "Description of Securities Other Than Equity Securities",
        SectionType.SECURITIES_DESCRIPTION.value,
    ),
    (
        "13",
        "Defaults, Dividend Arrearages and Delinquencies",
        SectionType.DEFAULTS_ARREARAGES.value,
    ),
    (
        "14",
        "Material Modifications to the Rights of Security Holders",
        SectionType.MATERIAL_MODIFICATIONS.value,
    ),
    ("15", "Controls and Procedures", SectionType.CONTROLS_PROCEDURES.value),
    ("16A", "Audit Committee Financial Expert", SectionType.GOVERNANCE.value),
    ("16B", "Code of Ethics", SectionType.GOVERNANCE.value),
    ("16C", "Principal Accountant Fees and Services", SectionType.GOVERNANCE.value),
    (
        "16D",
        "Exemptions from the Listing Standards for Audit Committees",
        SectionType.GOVERNANCE.value,
    ),
    ("16E", "Purchases of Equity Securities by the Issuer", SectionType.GOVERNANCE.value),
    ("16F", "Change in Registrant's Certifying Accountant", SectionType.GOVERNANCE.value),
    ("16G", "Corporate Governance", SectionType.GOVERNANCE.value),
    ("16H", "Mine Safety Disclosure", SectionType.GOVERNANCE.value),
    ("16I", "Disclosure Regarding Foreign Jurisdictions", SectionType.GOVERNANCE.value),
    ("16J", "Insider Trading Policies", SectionType.GOVERNANCE.value),
    ("17", "Financial Statements", SectionType.FINANCIAL_STATEMENTS.value),
    ("18", "Financial Statements", SectionType.FINANCIAL_STATEMENTS.value),
    ("19", "Exhibits", SectionType.EXHIBITS.value),
]


@pytest.mark.parametrize(
    ("form", "item", "title", "topic"),
    [
        (form, item, title_variant, topic)
        for form, item_map in (("10-K", _TEN_K_ITEMS), ("10-K/A", _TEN_K_ITEMS))
        for item, title, topic in item_map
        for title_variant in (f"Item {item}. {title}", f"Part II - ITEM {item}: {title}")
    ]
    + [
        (form, item, title_variant, topic)
        for form, item_map in (("20-F", _TWENTY_F_ITEMS), ("20-F/A", _TWENTY_F_ITEMS))
        for item, title, topic in item_map
        for title_variant in (f"Item {item}. {title}", f"Part III - ITEM {item}: {title}")
    ],
)
def test_resolve_annual_filing_items_and_amendment_aliases(
    form: str, item: str, title: str, topic: str
) -> None:
    assert resolve_section_semantic(title=title, form_type=form) == (
        item,
        title.split(": ")[-1] if ": " in title else title.split(". ", 1)[-1],
        topic,
    )


@pytest.mark.parametrize(
    ("form", "title", "parent", "expected"),
    [
        (
            "10-Q",
            "Item 1. Financial Statements",
            "Part I",
            ("1", "Financial Statements", "financial_statements"),
        ),
        ("10-Q", "Item 2. MD&A", "Part I", ("2", "Management's Discussion and Analysis", "mda")),
        (
            "10-Q",
            "Item 3. Market Risk",
            "Part I",
            (
                "3",
                "Quantitative and Qualitative Disclosures About Market Risk",
                "quantitative_disclosures",
            ),
        ),
        (
            "10-Q",
            "Item 4. Controls",
            "Part I",
            ("4", "Controls and Procedures", "controls_procedures"),
        ),
        (
            "10-Q",
            "Item 1. Legal Proceedings",
            "Part II",
            ("1", "Legal Proceedings", "legal_proceedings"),
        ),
        ("10-Q", "Item 1A. Risk Factors", "Part II", ("1A", "Risk Factors", "risk_factors")),
        (
            "10-Q",
            "Item 2. Equity Sales",
            "Part II",
            ("2", "Unregistered Sales of Equity Securities", "other_information"),
        ),
        (
            "10-Q",
            "Item 3. Defaults",
            "Part II",
            ("3", "Defaults Upon Senior Securities", "other_information"),
        ),
        ("10-Q", "Item 4. Mine Safety", "Part II", ("4", "Mine Safety Disclosures", "mine_safety")),
        ("10-Q", "Item 5. Other", "Part II", ("5", "Other Information", "other_information")),
        ("10-Q", "Item 6. Exhibits", "Part II", ("6", "Exhibits", "exhibits")),
        (
            "10-Q/A",
            "Item 1. Financial Statements",
            "PART I",
            ("1", "Financial Statements", "financial_statements"),
        ),
        (
            "10-Q/A",
            "Item 1. Legal Proceedings",
            "PART II",
            ("1", "Legal Proceedings", "legal_proceedings"),
        ),
        ("10-Q/A", "Item 1A. Risk Factors", "PART II", ("1A", "Risk Factors", "risk_factors")),
        (
            "10-Q",
            "Part I - Item 1. Financials",
            None,
            ("1", "Financial Statements", "financial_statements"),
        ),
        ("10-Q", "Part II - Item 1. Legal", None, ("1", "Legal Proceedings", "legal_proceedings")),
        (
            "10-Q",
            "Part II - Item 2. Sales",
            None,
            ("2", "Unregistered Sales of Equity Securities", "other_information"),
        ),
        (
            "10-Q",
            "Item 1. Unknown part",
            "Part III",
            ("1", "Financial Statements", "financial_statements"),
        ),
        ("10-Q", "Item 5. Other", "Part I", ("5", None, None)),
        ("10-Q", "Item 7. Unknown", "Part II", ("7", None, None)),
        ("10-Q/A", "Item 7. Unknown", "Part I", ("7", None, None)),
        ("10-Q", "Item 1", "", ("1", "Financial Statements", "financial_statements")),
        ("10-Q", "Item 1", None, ("1", "Financial Statements", "financial_statements")),
        ("10-Q", "ITEM 1A", "Part II", ("1A", "Risk Factors", "risk_factors")),
        (
            "10-Q/A",
            "Item 3",
            "Part I",
            (
                "3",
                "Quantitative and Qualitative Disclosures About Market Risk",
                "quantitative_disclosures",
            ),
        ),
        (
            "10-Q/A",
            "Item 3",
            "Part II",
            ("3", "Defaults Upon Senior Securities", "other_information"),
        ),
        ("10-Q", "Item 4", "Part I", ("4", "Controls and Procedures", "controls_procedures")),
        ("10-Q", "Item 4", "Part II", ("4", "Mine Safety Disclosures", "mine_safety")),
        ("10-Q", "Item 6", None, ("6", "Exhibits", "exhibits")),
        ("10-Q", "Item 1B", "Part II", ("1B", None, None)),
    ],
)
def test_resolve_quarterly_items_by_part_and_unknowns(
    form: str, title: str, parent: str | None, expected: tuple[str | None, str | None, str | None]
) -> None:
    assert resolve_section_semantic(title=title, form_type=form, parent_title=parent) == expected


@pytest.mark.parametrize(
    ("parent_title", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("Part I", "I"),
        (" part   i ", "I"),
        ("Part II", "II"),
        ("PART II - Other", "II"),
        ("Part III", None),
        ("Quarterly report", None),
        ("Part II, then Part I", "I"),
    ],
)
def test_infer_quarterly_part_distinguishes_roman_numeral_prefixes(
    parent_title: str | None, expected: str | None
) -> None:
    assert _infer_ten_q_part(parent_title) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("Item 1", "1"),
        ("ITEM 1a", "1A"),
        ("Part II - Item 7A.", "7A"),
        ("item 16j: Insider Trading", "16J"),
        ("Item 99", "99"),
        ("Item 0", None),
        ("Item 01", None),
        ("Item 100", None),
        ("Item 1D", None),
        ("Item 16K", None),
        ("Items 1 and 2", None),
        ("Not an item", None),
        ("item\t8 financial statements", "8"),
        ("ITEM\n9C", "9C"),
        ("Item 1A-2", "1A"),
        ("Item 16a", "16A"),
        ("Item 16A and 16J", "16A"),
        ("Item 5.2", "5"),
        ("Preliminary Item 3", "3"),
        ("item 9b (amended)", "9B"),
        ("item 7a\u00a0risk", "7A"),
        ("Item 01A", None),
        ("Item - 1", None),
        ("Item\t\t1", "1"),
        ("Item 123A", None),
        ("Item 16I", "16I"),
        ("Part I, item 4A", "4A"),
    ],
)
def test_extract_item_number_accepts_supported_forms_and_rejects_malformed_numbers(
    title: str | None, expected: str | None
) -> None:
    assert extract_item_number(title) == expected


@pytest.mark.parametrize(
    ("title", "form", "expected"),
    [
        ("Signatures", "10-K", (None, "Signatures", "signature")),
        ("SIGNATURE", "10-Q", (None, "Signatures", "signature")),
        ("Corporate Signatory Details", "20-F", (None, None, None)),
        ("Unsigned", "10-K", (None, None, None)),
        ("Item 1 Business", "other", ("1", None, None)),
        ("Item 1 Business", None, ("1", None, None)),
        ("Item 1 Business", " 10-k ", ("1", "Business", "business")),
        ("Item 1 Business", "10-K/A", ("1", "Business", "business")),
        (
            "Item 1 Business",
            "20-F/A",
            ("1", "Identity of Directors, Senior Management and Advisers", "directors"),
        ),
        ("Item 99 Unknown", "10-K", ("99", None, None)),
        ("Item 16J Insider Trading", "20-F", ("16J", "Insider Trading Policies", "governance")),
        ("Item 1 Unknown", "10-Q", ("1", "Financial Statements", "financial_statements")),
        ("Item 1 Unknown", "10-Q", ("1", "Financial Statements", "financial_statements")),
        ("Item 99 Unknown", "10-Q", ("99", None, None)),
        ("Item 2 Equity", "10-Q", ("2", "Management's Discussion and Analysis", "mda")),
        (
            "Item 2 Equity",
            "10-Q",
            ("2", "Unregistered Sales of Equity Securities", "other_information"),
        ),
        (
            "Item 1",
            "20-F",
            ("1", "Identity of Directors, Senior Management and Advisers", "directors"),
        ),
        ("Item 1", "10-K", ("1", "Business", "business")),
        ("Item 1", "10-Q/A", ("1", "Financial Statements", "financial_statements")),
        ("Item 5", "10-Q", ("5", "Other Information", "other_information")),
    ],
)
def test_resolve_semantic_handles_signatures_unknown_forms_and_conflicts(
    title: str, form: str | None, expected: tuple[str | None, str | None, str | None]
) -> None:
    parent = "Part II" if title == "Item 2 Equity" and expected[2] == "other_information" else None
    assert resolve_section_semantic(title=title, form_type=form, parent_title=parent) == expected


@pytest.mark.parametrize(
    ("form", "item", "canonical", "section_title", "parents", "expected"),
    [
        ("10-K", "1", "Business", "raw", [], ["Part I", "Item 1", "Business"]),
        ("10-K", "1A", "Risk Factors", "raw", [], ["Part I", "Item 1A", "Risk Factors"]),
        ("10-K", "7", "MD&A", "raw", [], ["Part II", "Item 7", "MD&A"]),
        ("10-K", "10", "Directors", "raw", [], ["Part III", "Item 10", "Directors"]),
        ("10-K", "15", "Exhibits", "raw", [], ["Part IV", "Item 15", "Exhibits"]),
        ("10-K/A", "8", "Statements", "raw", [], ["Part II", "Item 8", "Statements"]),
        ("20-F", "1", "Directors", "raw", [], ["Part I", "Item 1", "Directors"]),
        ("20-F", "5", "Operating Review", "raw", [], ["Part II", "Item 5", "Operating Review"]),
        ("20-F", "16A", "Audit", "raw", [], ["Part III", "Item 16A", "Audit"]),
        ("20-F", "19", "Exhibits", "raw", [], ["Part IV", "Item 19", "Exhibits"]),
        ("20-F/A", "17", "Statements", "raw", [], ["Part IV", "Item 17", "Statements"]),
        ("10-Q", "1", "Statements", "raw", [], ["Item 1", "Statements"]),
        ("10-Q", "1", "Statements", "raw", ["Part I"], ["Item 1", "Statements"]),
        ("10-Q", "1", "Statements", "raw", ["Root", "Part I"], ["Root", "Item 1", "Statements"]),
        (
            "10-Q",
            "1",
            "Statements",
            "raw",
            ["Parent", "Root"],
            ["Root", "Parent", "Item 1", "Statements"],
        ),
        ("10-K", None, "Title", "raw", [], ["Title"]),
        ("10-K", "1", None, "Raw title", [], ["Part I", "Item 1", "Raw title"]),
        ("10-K", None, None, "Raw title", ["Parent"], ["Parent", "Raw title"]),
        ("unknown", "1", "Canonical", "Raw", [], ["Item 1", "Canonical"]),
        (None, "1", "Canonical", "Raw", [], ["Item 1", "Canonical"]),
        ("10-K", "99", "Unknown", "Raw", [], ["Item 99", "Unknown"]),
        ("10-K", "1", "Parent", "raw", ["Parent"], ["Part I", "Parent", "Item 1", "Parent"]),
        ("10-K", "1", "Root", "raw", ["Part I"], ["Part I", "Item 1", "Root"]),
        ("10-K", "1", "Child", "raw", ["Root", "PART II"], ["Part I", "Root", "Item 1", "Child"]),
        ("10-K", None, "Parent", "raw", ["Part II"], ["Parent"]),
        ("10-K", "", "", "", [], []),
        ("10-Q", "", "", "", ["Root"], ["Root"]),
        ("10-K", "1", "Item 1", "raw", [], ["Part I", "Item 1"]),
        ("20-F", "4A", "Unresolved", "raw", [], ["Part I", "Item 4A", "Unresolved"]),
        ("20-F", "16J", "Insider Trading", "raw", [], ["Part III", "Item 16J", "Insider Trading"]),
    ],
)
def test_build_section_path_orders_part_ancestors_item_and_display_title(
    form: str | None,
    item: str | None,
    canonical: str | None,
    section_title: str | None,
    parents: list[str],
    expected: list[str],
) -> None:
    assert (
        build_section_path(
            form_type=form,
            item_number=item,
            canonical_title=canonical,
            section_title=section_title,
            parent_titles=parents,
        )
        == expected
    )
