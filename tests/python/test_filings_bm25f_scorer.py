"""Focused tests for SEC filing section BM25F indexing and ranking."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from scripts.filings.fins.tools import bm25f_scorer as bm25f


@pytest.mark.parametrize(
    ("field", "raw", "expected"),
    [
        ("title", " Revenue Growth ", ("revenue", "growth")),
        ("title", "REVENUE growth", ("revenue", "growth")),
        ("title", "Revenue, growth!", ("revenue", "growth")),
        ("title", "cash-flow / risk", ("cash", "flow", "risk")),
        ("title", "中文 Revenue", ("revenue",)),
        ("title", "café", ("caf",)),
        ("title", "A1B2 123", ("a1b2", "123")),
        ("title", None, ()),
        ("title", 0, ()),
        ("title", False, ()),
        ("title", ["Cash", "Flow"], ("cash", "flow")),
        ("title", {"key": "Risk"}, ("key", "risk")),
        ("item", "  ITEM   7A ", ("item", "7a")),
        ("topic", "FINANCIAL_STATEMENTS", ("financial", "statements")),
        ("path", "Part II > Item 7", ("part", "ii", "item", "7")),
        ("preview", "Revenue revenue REVENUE", ("revenue", "revenue", "revenue")),
        ("preview", "!!! --- ...", ()),
        ("item", 12.5, ("12", "5")),
        ("topic", True, ("true",)),
        ("path", "a_b.c-d", ("a", "b", "c", "d")),
    ],
)
def test_index_tokenizes_each_text_field_consistently(
    field: str, raw: Any, expected: tuple[str, ...]
) -> None:
    section = {"ref": "sec-1", field: raw}

    profile = bm25f.build_section_bm25f_index([section]).profiles["sec-1"]

    assert profile.field_tokens[field] == expected


@pytest.mark.parametrize(
    ("section", "expected_ref"),
    [
        ({}, None),
        ({"ref": None}, None),
        ({"ref": ""}, None),
        ({"ref": "  "}, None),
        ({"ref": "sec-1"}, "sec-1"),
        ({"ref": " sec-1 "}, "sec-1"),
        ({"ref": 42}, "42"),
        ({"ref": 0}, None),
        ({"ref": False}, None),
        ({"ref": ["sec", 1]}, "['sec', 1]"),
    ],
)
def test_index_ignores_blank_refs_and_stringifies_supported_refs(
    section: dict[str, Any], expected_ref: str | None
) -> None:
    index = bm25f.build_section_bm25f_index([section])

    assert list(index.profiles) == ([] if expected_ref is None else [expected_ref])
    assert index.document_count == (0 if expected_ref is None else 1)


def test_index_document_frequency_counts_a_term_once_per_section() -> None:
    index = bm25f.build_section_bm25f_index(
        [
            {"ref": "s1", "title": "revenue revenue", "preview": "revenue"},
            {"ref": "s2", "path": "revenue"},
            {"ref": "s3", "title": "risk"},
        ]
    )

    assert index.document_frequency == {"revenue": 2, "risk": 1}
    assert index.document_count == 3


def test_index_average_field_lengths_ignore_sections_without_refs() -> None:
    index = bm25f.build_section_bm25f_index(
        [
            {"ref": "s1", "title": "cash flow", "preview": "cash"},
            {"ref": "s2", "title": "cash", "preview": "cash flow cash"},
            {"ref": " ", "title": "excluded words", "preview": "excluded"},
        ]
    )

    assert index.avg_field_lengths == {
        "title": 1.5,
        "item": 0.0,
        "topic": 0.0,
        "path": 0.0,
        "preview": 2.0,
    }
    assert index.avg_content_length == 2.0
    assert index.document_count == 2


@pytest.mark.parametrize(
    ("tf", "field_length", "average", "b", "expected"),
    [
        (0, 3, 3.0, 0.75, 0.0),
        (-1, 3, 3.0, 0.75, 0.0),
        (1, 0, 3.0, 0.75, 1.0),
        (2, -1, 3.0, 0.75, 2.0),
        (1, 3, 0.0, 0.75, 1.0),
        (2, 4, -1.0, 0.75, 2.0),
        (1, 3, 3.0, 0.0, 1.0),
        (3, 3, 3.0, 0.75, 3.0),
        (2, 6, 3.0, 0.75, 1.1428571428571428),
        (2, 3, 6.0, 0.75, 3.2),
        (2, 4, 2.0, 0.5, 1.3333333333333333),
        (1, 4, 2.0, 0.5, 0.6666666666666666),
        (5, 10, 5.0, 0.75, 2.857142857142857),
        (1, 10, 1.0, 0.75, 0.12903225806451613),
        (4, 1, 4.0, 0.75, 9.142857142857142),
        (2, 2, 2.0, 1.0, 2.0),
        (2, 4, 2.0, 1.0, 1.0),
        (3, 6, 3.0, 1.0, 1.5),
        (1, 2, 4.0, 1.0, 2.0),
        (2, 4, 1.0, 0.25, 1.1428571428571428),
        (1, 4, 1.0, 0.25, 0.5714285714285714),
        (8, 16, 8.0, 0.75, 4.571428571428571),
        (3, 12, 4.0, 0.5, 1.5),
        (3, 2, 6.0, 0.5, 4.5),
        (7, 7, 7.0, 0.35, 7.0),
        (1, 7, 7.0, 0.35, 1.0),
        (2, 7, 14.0, 0.2, 2.2222222222222223),
        (2, 14, 7.0, 0.2, 1.6666666666666665),
        (4, 12, 3.0, 0.75, 1.2307692307692308),
        (4, 3, 12.0, 0.75, 9.142857142857142),
        (1, 100, 1.0, 0.75, 0.013289036544850499),
        (2, 100, 10.0, 0.75, 0.25806451612903225),
        (2, 1, 4.0, 2.0, 2.0),
    ],
)
def test_normalize_tf_applies_bm25_length_normalization(
    tf: int, field_length: int, average: float, b: float, expected: float
) -> None:
    assert bm25f._normalize_tf(
        tf=tf, field_length=field_length, avg_field_length=average, b=b
    ) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ({}, ""),
        ({"snippet": "Snippet text"}, "snippet text"),
        ({"snippet": "  Snippet   text "}, "snippet text"),
        ({"snippet": None}, ""),
        ({"evidence": {}}, ""),
        ({"evidence": None, "snippet": "snippet"}, "snippet"),
        ({"evidence": {"context": "full context"}, "snippet": "snippet"}, "full context"),
        (
            {"evidence": {"context": "  FULL   CONTEXT "}, "snippet": "snippet"},
            "full context",
        ),
        (
            {"evidence": {"context": "", "matched_text": "matched text"}, "snippet": "snippet"},
            "matched text",
        ),
        (
            {
                "evidence": {"context": " ", "matched_text": " matched   text "},
                "snippet": "snippet",
            },
            "matched text",
        ),
        ({"evidence": {"context": 123}}, "123"),
        ({"evidence": {"context": 0, "matched_text": False}, "snippet": "fallback"}, "fallback"),
        ({"evidence": ["not", "a", "mapping"], "snippet": "fallback"}, "fallback"),
        ({"evidence": {"matched_text": "x"}}, "x"),
        ({"evidence": {"context": "中文"}, "snippet": "latin"}, "中文"),
        ({"evidence": {"context": None, "matched_text": "x"}, "snippet": "y"}, "x"),
        ({"snippet": 10}, "10"),
        ({"snippet": ["A", "B"]}, "['a', 'b']"),
        ({"evidence": {"context": {}, "matched_text": []}}, ""),
        ({"evidence": {"context": "context", "matched_text": "matched"}}, "context"),
    ],
)
def test_content_extraction_prefers_evidence_context_then_match_then_snippet(
    entry: Mapping[str, Any], expected: str
) -> None:
    assert bm25f._extract_entry_content_text(entry) == expected


@pytest.mark.parametrize(
    ("query", "entry", "has_section", "expected_zero"),
    [
        ("", {"section_ref": "s1"}, True, True),
        ("   ", {"section_ref": "s1"}, True, True),
        ("中文", {"section_ref": "s1"}, True, True),
        ("!!!", {"section_ref": "s1"}, True, True),
        ("cash", {}, True, True),
        ("cash", {"section_ref": ""}, True, True),
        ("cash", {"section_ref": " "}, True, True),
        ("cash", {"section_ref": "missing"}, True, True),
        ("absent", {"section_ref": "s1"}, True, True),
        ("cash", {"section_ref": "s1"}, False, True),
    ],
)
def test_score_returns_zero_for_unscorable_queries_and_entries(
    query: str, entry: dict[str, Any], has_section: bool, expected_zero: bool
) -> None:
    index = (
        bm25f.build_section_bm25f_index([{"ref": "s1", "title": "cash"}])
        if has_section
        else bm25f.build_section_bm25f_index([])
    )

    score = bm25f.score_search_entry_bm25f(entry=entry, query=query, index=index)

    assert (score == 0.0) is expected_zero


@pytest.mark.parametrize("field", ["title", "item", "topic", "path", "preview", "content"])
def test_score_uses_every_configured_field(field: str) -> None:
    section = {"ref": "target"}
    if field != "content":
        section[field] = "revenue"
    index = bm25f.build_section_bm25f_index(
        [section, {"ref": "other", "title": "market", "preview": "revenue"}]
    )
    entry: dict[str, Any] = {"section_ref": "target"}
    if field == "content":
        entry["snippet"] = "revenue"

    score = bm25f.score_search_entry_bm25f(entry=entry, query="revenue", index=index)

    assert score > 0


@pytest.mark.parametrize(
    ("title", "query", "positive"),
    [
        ("Revenue grew", "revenue", True),
        ("Revenue grew", "REVENUE", True),
        ("Revenue grew", "enue", False),
        ("Revenue grew", "growth", False),
        ("Revenue grew", "revenue growth", True),
        ("Revenue grew", "revenue missing", True),
        ("Revenue grew", "missing", False),
        ("Revenue grew", "中文", False),
        ("Cash-flow outlook", "cash flow", True),
        ("Cash-flow outlook", "cashflow", False),
        ("Net income", "net-income", True),
        ("Net income", "net income", True),
        ("Item 7A", "7a", True),
        ("Item 7A", "7", False),
        ("ABC123", "abc123", True),
        ("ABC123", "abc", False),
        ("ABC123", "123", False),
        ("A_B", "a b", True),
        ("A_B", "ab", False),
        ("café", "caf", True),
        ("café", "café", True),
        ("café", "é", False),
        ("profit profit", "profit", True),
        ("risk", "risk risk", True),
        ("", "word", False),
        ("risk", "risk!", True),
        ("risk", "!!! risk ???", True),
        ("risk", "r_i_s_k", False),
        ("risk", "ri sk", False),
        ("risk", "risky", False),
    ],
)
def test_score_tokenizes_queries_and_matches_section_terms(
    title: str, query: str, positive: bool
) -> None:
    index = bm25f.build_section_bm25f_index(
        [{"ref": "s1", "title": title}, {"ref": "s2", "title": "unrelated"}]
    )

    score = bm25f.score_search_entry_bm25f(entry={"section_ref": "s1"}, query=query, index=index)

    assert (score > 0) is positive


@pytest.mark.parametrize(
    ("sections", "query", "ref", "evidence", "snippet", "body_matches"),
    [
        ([{"ref": "s1", "title": "revenue"}], "revenue", "s1", None, None, False),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s1",
            {"context": "revenue"},
            "market",
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s1",
            {"context": "", "matched_text": "revenue"},
            "market",
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s1",
            {"context": " ", "matched_text": ""},
            "revenue",
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s1",
            [],
            "revenue",
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s1",
            {"context": "unrelated", "matched_text": "revenue"},
            "revenue",
            False,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s1",
            None,
            "revenue",
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s2",
            {"context": "revenue"},
            "revenue",
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "revenue",
            "s2",
            {"context": "revenue"},
            None,
            True,
        ),
        (
            [{"ref": "s1", "title": "revenue"}, {"ref": "s2", "title": "market"}],
            "market",
            "s1",
            {"context": "market"},
            "revenue",
            True,
        ),
    ],
)
def test_score_uses_evidence_body_text_as_the_content_field(
    sections: list[dict[str, Any]],
    query: str,
    ref: str,
    evidence: Any,
    snippet: str | None,
    body_matches: bool,
) -> None:
    index = bm25f.build_section_bm25f_index(sections)
    entry: dict[str, Any] = {"section_ref": ref}
    if evidence is not None:
        entry["evidence"] = evidence
    if snippet is not None:
        entry["snippet"] = snippet

    score = bm25f.score_search_entry_bm25f(entry=entry, query=query, index=index)
    section_score = bm25f.score_search_entry_bm25f(
        entry={"section_ref": ref}, query=query, index=index
    )

    assert (score > section_score) is body_matches


@pytest.mark.parametrize(
    ("target_title", "other_title", "query", "target_scores_higher"),
    [
        ("revenue", "market", "revenue", True),
        ("revenue", "revenue", "revenue", False),
        ("revenue revenue", "market", "revenue", True),
        ("market", "revenue", "revenue", False),
        ("revenue market", "market", "revenue market", True),
        ("revenue", "market", "revenue revenue", True),
        ("revenue", "market", "revenue", True),
        ("market revenue", "revenue", "revenue", False),
        ("revenue", "market", "market", False),
        ("revenue", "revenue market", "revenue", True),
    ],
)
def test_score_reflects_term_frequency_and_document_frequency(
    target_title: str, other_title: str, query: str, target_scores_higher: bool
) -> None:
    index = bm25f.build_section_bm25f_index(
        [{"ref": "target", "title": target_title}, {"ref": "other", "title": other_title}]
    )
    target_score = bm25f.score_search_entry_bm25f(
        entry={"section_ref": "target"}, query=query, index=index
    )
    other_score = bm25f.score_search_entry_bm25f(
        entry={"section_ref": "other"}, query=query, index=index
    )

    if target_scores_higher:
        assert target_score > other_score
    else:
        assert target_score <= other_score
