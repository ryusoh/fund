"""Financial-report tool limit configuration contracts."""

from __future__ import annotations

from dataclasses import fields

import pytest

from scripts.filings.fins.tools.fins_limits import FinsToolLimits

_DEFAULT_LIMITS = {
    "processor_cache_max_entries": 128,
    "list_documents_max_items": 300,
    "get_document_sections_max_items": 1200,
    "search_document_max_items": 20,
    "list_tables_max_items": 50,
    "read_section_max_chars": 80000,
    "get_page_content_max_chars": 80000,
    "get_table_max_items": 800,
    "get_financial_statement_max_items": 1200,
    "query_xbrl_facts_max_items": 1200,
}


@pytest.mark.parametrize(("field_name", "expected"), list(_DEFAULT_LIMITS.items()))
def test_default_limit_values_are_explicit_and_positive(field_name: str, expected: int) -> None:
    assert getattr(FinsToolLimits(), field_name) == expected


@pytest.mark.parametrize(("field_name", "custom"), list(_DEFAULT_LIMITS.items()))
def test_each_limit_can_be_overridden_independently(field_name: str, custom: int) -> None:
    value = FinsToolLimits(**{field_name: custom + 1})
    assert getattr(value, field_name) == custom + 1
    for other in fields(FinsToolLimits):
        if other.name != field_name:
            assert getattr(value, other.name) == _DEFAULT_LIMITS[other.name]


def test_limits_are_immutable_after_construction() -> None:
    limits = FinsToolLimits()
    with pytest.raises(AttributeError):
        limits.search_document_max_items = 0  # type: ignore[misc]
