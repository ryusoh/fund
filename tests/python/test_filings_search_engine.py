"""Regression coverage for deterministic SEC search planning and ranking."""

from __future__ import annotations

from typing import Any, cast
from unittest.mock import Mock

import pytest

from scripts.filings.engine.exceptions import ToolArgumentError
from scripts.filings.engine.processors.base import SearchHit
from scripts.filings.fins.tools import search_engine as engine
from scripts.filings.fins.tools.search_models import (
    SEARCH_MODE_AUTO,
    SEARCH_MODE_EXACT,
    SEARCH_MODE_KEYWORD,
    SEARCH_MODE_SEMANTIC,
    QueryDiagnosis,
    SectionSemanticProfile,
)


def _diagnosis(
    *,
    query: str = "revenue",
    tokens: tuple[str, ...] = ("revenue",),
    ambiguity_score: float = 0.0,
    high: bool = False,
    intent: str = "financial",
    allow_fallback: bool = True,
) -> QueryDiagnosis:
    return QueryDiagnosis(
        query=query,
        tokens=tokens,
        token_count=len(tokens),
        ambiguity_score=ambiguity_score,
        is_high_ambiguity=high,
        intent=intent,
        allow_direct_token_fallback=allow_fallback,
    )


def _profile(ref: str, bucket: str) -> SectionSemanticProfile:
    return SectionSemanticProfile(
        section_ref=ref,
        topic="",
        path="",
        title="",
        item="",
        bucket=bucket,
        lexical_tokens=(),
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({}, {"section_ref": None, "section_title": None, "page_no": None, "snippet": ""}),
        (
            {"section_ref": "s1", "snippet": "text"},
            {"section_ref": "s1", "section_title": None, "page_no": None, "snippet": "text"},
        ),
        ({"page_no": 1}, {"section_ref": None, "section_title": None, "page_no": 1, "snippet": ""}),
        (
            {"page_no": 12, "snippet": "x"},
            {"section_ref": None, "section_title": None, "page_no": 12, "snippet": "x"},
        ),
        (
            {"page_no": 0},
            {"section_ref": None, "section_title": None, "page_no": None, "snippet": ""},
        ),
        (
            {"page_no": -1},
            {"section_ref": None, "section_title": None, "page_no": None, "snippet": ""},
        ),
        (
            {"page_no": 1.5},
            {"section_ref": None, "section_title": None, "page_no": None, "snippet": ""},
        ),
        (
            {"page_no": "3"},
            {"section_ref": None, "section_title": None, "page_no": None, "snippet": ""},
        ),
        (
            {"_token_fallback": True},
            {
                "section_ref": None,
                "section_title": None,
                "page_no": None,
                "snippet": "",
                "_token_fallback": True,
            },
        ),
        (
            {"_token_fallback": False, "snippet": "x"},
            {"section_ref": None, "section_title": None, "page_no": None, "snippet": "x"},
        ),
    ],
)
def test_normalize_search_matches_preserves_supported_fields_and_sanitizes_pages(
    raw: dict[str, Any], expected: dict[str, Any]
) -> None:
    assert engine._normalize_search_matches([cast(SearchHit, raw)])[0] == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, SEARCH_MODE_AUTO),
        ("", SEARCH_MODE_AUTO),
        ("   ", SEARCH_MODE_AUTO),
        ("auto", SEARCH_MODE_AUTO),
        (" AUTO ", SEARCH_MODE_AUTO),
        ("exact", SEARCH_MODE_EXACT),
        (" Exact ", SEARCH_MODE_EXACT),
        ("keyword", SEARCH_MODE_KEYWORD),
        ("KEYWORD", SEARCH_MODE_KEYWORD),
        ("semantic", SEARCH_MODE_SEMANTIC),
        (" Semantic ", SEARCH_MODE_SEMANTIC),
    ],
)
def test_resolve_search_mode_defaults_and_normalizes_case(raw: str | None, expected: str) -> None:
    assert engine._resolve_search_mode(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "invalid",
        "all",
        "phrase",
        "bm25",
        "exact-match",
        "semantics",
        "token",
        "automatic",
        "auto keyword",
        "ＡＵＴＯ",
        "none",
    ],
)
def test_resolve_search_mode_rejects_unknown_values(raw: str) -> None:
    with pytest.raises(ToolArgumentError) as error:
        engine._resolve_search_mode(raw)
    assert error.value.arg_name == "mode"


@pytest.mark.parametrize(
    ("query", "queries", "max_queries", "expected"),
    [
        ("Revenue", None, 1, ["Revenue"]),
        ("  Revenue growth  ", None, 1, ["Revenue growth"]),
        ("RISK", None, 1, ["RISK"]),
        (None, ["revenue"], 1, ["revenue"]),
        (None, [" Revenue ", "cash"], 2, ["Revenue", "cash"]),
        (None, ["revenue", "REVENUE"], 1, ["revenue"]),
        (None, ["Revenue", "revenue", "REVENUE"], 1, ["Revenue"]),
        (None, ["", "cash"], 1, ["cash"]),
        (None, ["  ", "\t", "risk"], 1, ["risk"]),
        (None, ["Risk", "risk factors", "RISK"], 2, ["Risk", "risk factors"]),
        (None, ["first", "second"], 2, ["first", "second"]),
        (None, ["first", "second", "third"], 3, ["first", "second", "third"]),
        (None, ["ＡＢＣ"], 1, ["ＡＢＣ"]),
        (None, ["Cash flow", "CASH FLOW"], 1, ["Cash flow"]),
        ("0", None, 1, ["0"]),
        (None, ["risk", "financial", "governance"], 3, ["risk", "financial", "governance"]),
    ],
)
def test_resolve_search_queries_normalizes_and_deduplicates_batch_inputs(
    query: str | None, queries: list[str] | None, max_queries: int, expected: list[str]
) -> None:
    assert (
        engine._resolve_search_queries(query=query, queries=queries, max_queries=max_queries)
        == expected
    )


@pytest.mark.parametrize(
    ("query", "queries", "max_queries", "argument"),
    [
        ("revenue", ["cash"], 4, "query/queries"),
        (None, None, 4, "query/queries"),
        ("", None, 4, "query/queries"),
        ("   ", None, 4, "query/queries"),
        (None, [], 4, "query/queries"),
        (None, ["", "  "], 4, "queries"),
        (None, ["a", "b"], 1, "queries"),
        (None, ["a", "b", "c"], 2, "queries"),
        (None, ["a", "b", "c", "d"], 3, "queries"),
    ],
)
def test_resolve_search_queries_rejects_conflicts_empty_batches_and_overflow(
    query: str | None, queries: list[str] | None, max_queries: int, argument: str
) -> None:
    with pytest.raises(ToolArgumentError) as error:
        engine._resolve_search_queries(query=query, queries=queries, max_queries=max_queries)
    assert error.value.arg_name == argument


def test_empty_strategy_counts_initialize_every_search_strategy() -> None:
    assert engine._build_empty_search_strategy_hit_counts() == {
        "exact": 0,
        "phrase_variant": 0,
        "synonym": 0,
        "token": 0,
    }


@pytest.mark.parametrize(
    ("topic", "expected"),
    [
        ("business", "business"),
        ("company_information", "business"),
        ("properties", "business"),
        ("operating_review", "business"),
        ("risk_factors", "risk"),
        ("market_risk", "risk"),
        ("cybersecurity", "risk"),
        ("mda", "financial"),
        ("financial_statements", "financial"),
        ("financial_information", "financial"),
        ("selected_financial_data", "financial"),
        ("quantitative_disclosures", "financial"),
        ("key_information", "financial"),
        ("directors", "governance"),
        ("governance", "governance"),
        ("executive_compensation", "governance"),
        ("security_ownership", "governance"),
        ("certain_relationships", "governance"),
        ("principal_accountant", "governance"),
        ("controls_procedures", "governance"),
        ("directors_employees", "people"),
        ("legal_proceedings", "legal"),
        ("exhibits", "other"),
        ("signature", "other"),
        ("mine_safety", "other"),
        ("other_information", "other"),
        ("unresolved_staff_comments", "other"),
        ("offer_listing", "other"),
        ("market_for_equity", "financial"),
        ("securities_description", "other"),
        ("defaults_arrearages", "other"),
        ("material_modifications", "other"),
        ("changes_disagreements", "other"),
        ("  RISK_FACTORS ", "risk"),
    ],
)
def test_resolve_semantic_bucket_uses_direct_section_topic_mapping(
    topic: str, expected: str
) -> None:
    assert engine._resolve_semantic_bucket(topic=topic, path="", title="", item="") == expected


@pytest.mark.parametrize(
    ("path", "title", "item", "expected"),
    [
        ("", "Risk factors", "", "risk"),
        ("", "Cybersecurity", "", "risk"),
        ("", "Market risk", "", "business"),
        ("", "Revenue and earnings", "", "financial"),
        ("", "Cash and equity", "", "financial"),
        ("", "Quantitative discussion", "", "financial"),
        ("", "Board of directors", "", "governance"),
        ("", "Audit committee", "", "governance"),
        ("", "Executive compensation", "", "governance"),
        ("", "Employees and workforce", "", "people"),
        ("", "Headcount", "", "people"),
        ("", "Legal proceedings", "", "legal"),
        ("", "Litigation", "", "legal"),
        ("business operations", "", "", "business"),
        ("", "Business overview", "", "business"),
        ("risk revenue", "", "", "risk"),
        ("", "Businesslike language", "", "other"),
        ("", "", "Item 7A", "other"),
        ("", "Miscellaneous topic", "", "other"),
        ("", "Revenue risk", "", "risk"),
    ],
)
def test_resolve_semantic_bucket_scores_fallback_keywords_by_whole_token(
    path: str, title: str, item: str, expected: str
) -> None:
    assert (
        engine._resolve_semantic_bucket(topic="custom_topic", path=path, title=title, item=item)
        == expected
    )


@pytest.mark.parametrize(
    ("sections", "expected_refs", "expected_df"),
    [
        ([], [], {}),
        ([{"ref": "", "title": "Revenue"}], [], {}),
        ([{"ref": "  ", "title": "Risk"}], [], {}),
        ([{"ref": "s1", "title": "Revenue growth"}], ["s1"], {"revenue": 1, "growth": 1}),
        ([{"ref": "s1", "title": "Revenue revenue"}], ["s1"], {"revenue": 1}),
        (
            [
                {"ref": "s1", "title": "Revenue", "topic": "financial"},
                {"ref": "s2", "title": "Revenue growth", "topic": "business"},
            ],
            ["s1", "s2"],
            {"revenue": 2, "financial": 1, "growth": 1, "business": 1},
        ),
    ],
)
def test_build_section_semantic_profiles_skips_unreferenced_sections_and_counts_df(
    sections: list[dict[str, Any]], expected_refs: list[str], expected_df: dict[str, int]
) -> None:
    profiles, term_df = engine._build_section_semantic_profiles(sections)
    assert list(profiles) == expected_refs
    assert term_df == expected_df


@pytest.mark.parametrize(
    ("query", "df", "documents", "mode", "expected_score", "expected_intent", "high", "fallback"),
    [
        ("", {}, 0, SEARCH_MODE_AUTO, 0.0, "general", False, True),
        ("风险", {}, 10, SEARCH_MODE_AUTO, 0.0, "general", False, True),
        ("!!!", {}, 10, SEARCH_MODE_AUTO, 0.0, "general", False, True),
        ("revenue", {}, 10, SEARCH_MODE_AUTO, 0.3333, "financial", False, True),
        ("cash", {"cash": 10}, 10, SEARCH_MODE_AUTO, 0.6667, "financial", True, False),
        ("risk", {}, 10, SEARCH_MODE_AUTO, 0.6667, "risk", True, False),
        ("competition", {}, 10, SEARCH_MODE_AUTO, 0.6667, "business_competition", True, False),
        ("market", {}, 10, SEARCH_MODE_AUTO, 0.6667, "business_competition", True, False),
        ("board", {}, 10, SEARCH_MODE_AUTO, 0.3333, "governance", False, True),
        ("employee", {}, 10, SEARCH_MODE_AUTO, 0.3333, "people", False, True),
        ("risk market", {}, 10, SEARCH_MODE_AUTO, 0.6667, "business_competition", True, False),
        ("revenue growth", {}, 0, SEARCH_MODE_AUTO, 0.5, "financial", False, True),
        ("revenue growth", {"revenue": 1}, 10, SEARCH_MODE_AUTO, 0.5167, "financial", False, True),
        (
            "revenue growth",
            {"revenue": 10, "growth": 5},
            10,
            SEARCH_MODE_AUTO,
            0.75,
            "financial",
            True,
            False,
        ),
        (
            "risk market strategy",
            {},
            10,
            SEARCH_MODE_AUTO,
            0.3333,
            "business_competition",
            False,
            True,
        ),
        (
            "market",
            {"market": 20},
            10,
            SEARCH_MODE_AUTO,
            1.0,
            "business_competition",
            True,
            False,
        ),
        ("risk", {"risk": 3}, 0, SEARCH_MODE_AUTO, 0.6667, "risk", True, False),
        ("risk", {"risk": 1}, 10, SEARCH_MODE_KEYWORD, 0.7, "risk", True, True),
        ("competition", {}, 10, SEARCH_MODE_EXACT, 0.6667, "business_competition", True, True),
        ("risk factors", {}, 10, SEARCH_MODE_AUTO, 0.5, "risk", False, True),
    ],
)
def test_diagnose_search_query_scores_ambiguity_and_gates_auto_fallback(
    query: str,
    df: dict[str, int],
    documents: int,
    mode: str,
    expected_score: float,
    expected_intent: str,
    high: bool,
    fallback: bool,
) -> None:
    diagnosis = engine._diagnose_search_query(
        query=query, term_document_frequency=df, document_count=documents, mode=mode
    )
    assert diagnosis.ambiguity_score == expected_score
    assert diagnosis.is_high_ambiguity is high
    assert diagnosis.intent == expected_intent
    assert diagnosis.allow_direct_token_fallback is fallback


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        ((), "general"),
        (("unknown",), "general"),
        (("revenue",), "financial"),
        (("income",), "financial"),
        (("cash",), "financial"),
        (("margin",), "financial"),
        (("equity",), "financial"),
        (("board",), "governance"),
        (("director",), "governance"),
        (("ethics",), "governance"),
        (("employee",), "people"),
        (("workforce",), "people"),
        (("risk",), "risk"),
        (("cybersecurity",), "risk"),
        (("competition",), "business_competition"),
        (("market",), "business_competition"),
        (("customer",), "business_competition"),
        (("semiconductor",), "business_competition"),
        (("competition", "employee"), "people"),
        (("cash", "risk"), "financial"),
        (("ethics", "employee"), "governance"),
        (("no-match", "unknown"), "general"),
    ],
)
def test_classify_query_intent_handles_each_vocabulary_and_ties(
    tokens: tuple[str, ...], expected: str
) -> None:
    assert engine._classify_query_intent(tokens) == expected


@pytest.mark.parametrize(
    ("mode", "high", "run_exact", "phase_count", "gated"),
    [
        (SEARCH_MODE_EXACT, False, True, 0, False),
        (SEARCH_MODE_EXACT, True, True, 0, False),
        (SEARCH_MODE_KEYWORD, False, False, 1, False),
        (SEARCH_MODE_KEYWORD, True, False, 1, False),
        (SEARCH_MODE_SEMANTIC, False, False, 1, False),
        (SEARCH_MODE_SEMANTIC, True, False, 1, False),
        (SEARCH_MODE_AUTO, False, True, 1, False),
        (SEARCH_MODE_AUTO, True, True, 2, True),
    ],
)
def test_build_adaptive_search_plan_uses_mode_and_ambiguity(
    mode: str, high: bool, run_exact: bool, phase_count: int, gated: bool
) -> None:
    diagnosis = _diagnosis(high=high)
    plan = engine._build_adaptive_search_plan(
        query="market competition", mode=mode, diagnosis=diagnosis
    )
    assert plan.run_exact is run_exact
    assert len(plan.expansion_phases) == phase_count
    assert plan.fallback_gated is gated
    assert plan.scoped_before_token is gated
    if mode == SEARCH_MODE_KEYWORD:
        assert all(item["strategy"] == "token" for item in plan.expansion_phases[0])


@pytest.mark.parametrize(
    ("intent", "buckets", "expected_refs"),
    [
        ("general", {"s1": "other", "s2": "business"}, ["s1", "s2", "unprofiled"]),
        ("unknown", {"s1": "other"}, ["s1", "unprofiled"]),
        ("financial", {"s1": "financial", "s2": "risk"}, ["s1"]),
        ("governance", {"s1": "legal", "s2": "risk"}, ["s1"]),
        ("people", {"s1": "people", "s2": "financial"}, ["s1"]),
        ("risk", {"s1": "risk", "s2": "governance"}, ["s1"]),
        ("business_competition", {"s1": "business", "s2": "governance"}, ["s1"]),
        ("financial", {"missing": "financial"}, ["missing"]),
    ],
)
def test_filter_matches_by_intent_keeps_only_profiled_expected_buckets(
    intent: str, buckets: dict[str, str], expected_refs: list[str]
) -> None:
    matches = [{"section_ref": ref} for ref in [*buckets, "unprofiled"]]
    profiles = {ref: _profile(ref, bucket) for ref, bucket in buckets.items()}
    filtered = engine._filter_matches_by_intent(
        matches=matches,
        diagnosis=_diagnosis(intent=intent),
        semantic_profiles=profiles,
    )
    assert [match["section_ref"] for match in filtered] == expected_refs


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", []),
        ("   ", []),
        ("revenue", ["revenues"]),
        ("risk-factors", ["risk factor", "risk factors", "risks factors"]),
        ("cash-flow", ["cash flow", "cash flows", "cashs flow"]),
        ("supply/chain", ["supply chain", "supply chains", "supplys chain"]),
        ("market/share", ["market share", "market shares", "markets share"]),
        ("profits", ["profit"]),
        ("risks", ["risk"]),
        ("earnings", ["earning"]),
        ("companies", ["compani", "companie", "company"]),
        ("A-B", ["A B"]),
        ("P/E", ["P E"]),
        ("cash  flow", ["cash flows", "cashs flow"]),
        ("business!", ["busines"]),
        ("x/y", ["x y"]),
        ("dogs", ["dog"]),
        ("equities", ["equiti", "equitie", "equity"]),
    ],
)
def test_build_phrase_variant_queries_normalizes_delimiters_and_inflections(
    query: str, expected: list[str]
) -> None:
    variants = engine._build_phrase_variant_queries(query)
    assert variants == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("revenue", {"revenues", "sales", "营业收入", "營業收入"}),
        ("revenues", {"revenue", "sales", "营业收入", "營業收入"}),
        ("sales", {"revenue", "revenues", "营业收入", "營業收入"}),
        ("net income", {"net profit", "净利润", "淨利潤"}),
        ("risk", {"risks", "risk factors", "风险", "風險"}),
        ("risk factors", {"risk", "risks", "风险", "風險"}),
        ("guidance", {"outlook", "指引", "展望"}),
        ("board", {"board of directors", "董事会", "董事會"}),
        ("litigation", {"legal proceedings", "诉讼", "訴訟"}),
        ("supplier", {"supply chain", "sourcing", "procurement", "vendor"}),
        ("unlisted term", set()),
        ("", set()),
    ],
)
def test_build_synonym_queries_returns_other_terms_from_matching_groups(
    query: str, expected: set[str]
) -> None:
    assert set(engine._build_synonym_queries(query)) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", []),
        ("risk", ["risk"]),
        ("a b c", []),
        ("the and or", []),
        ("Revenue growth", ["revenue", "growth"]),
        ("cash, margin, and earnings", ["cash", "margin", "earnings"]),
        ("market/share", ["market", "share"]),
        ("123 4567", ["123", "4567"]),
        ("company's revenue", ["company", "revenue"]),
        ("risks-risk", ["risks", "risk"]),
        ("A1B2", ["a1b2"]),
        ("net income", ["net", "income"]),
        ("with from into about", []),
        ("performance strategy policy", ["performance", "strategy", "policy"]),
        ("利润 revenue", ["revenue"]),
        ("market-share growth", ["market", "share", "growth"]),
        ("is was were", []),
        ("x yz abc", ["abc"]),
    ],
)
def test_build_token_queries_filters_short_and_stopword_tokens(
    query: str, expected: list[str]
) -> None:
    assert engine._build_token_queries(query) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("  Revenue   Growth ", "revenue growth"),
        ("REVENUE", "revenue"),
        ("", ""),
        ("   ", ""),
        ("A\nB\tC", "a b c"),
        ("risk-factors", "risk-factors"),
        ("风险因素", "风险因素"),
        ("a  b", "a b"),
        ("cash\tflow", "cash flow"),
        ("Item 7A", "item 7a"),
    ],
)
def test_normalize_search_query_for_key_collapses_whitespace_and_case(
    query: str, expected: str
) -> None:
    assert engine._normalize_search_query_for_key(query) == expected


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("cash", ["cash"]),
        ("CASH", []),
        ("cash flow", ["cash", "flow"]),
        ("risk/market", ["risk", "market"]),
        ("中文风险", []),
        ("revenue 123", ["revenue", "123"]),
        ("", []),
        ("A_B", []),
        ("brk-b", ["brk", "b"]),
        ("éclair", ["clair"]),
    ],
)
def test_extract_ascii_tokens_only_returns_ascii_word_runs(query: str, expected: list[str]) -> None:
    assert engine._extract_ascii_tokens(query) == expected


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("", []),
        ("a", []),
        ("ab", []),
        ("risk", ["risks"]),
        ("risks", ["risk"]),
        ("revenue", ["revenues"]),
        ("revenues", ["revenu", "revenue"]),
        ("cash", ["cashs"]),
        ("growth", ["growths"]),
        ("company", ["companys"]),
        ("market", ["markets"]),
        ("profit", ["profits"]),
        ("sales", ["sal", "sale"]),
        ("classes", ["class", "classe"]),
        ("stories", ["stori", "storie", "story"]),
        ("analysis", ["analysi"]),
        ("abc", ["abcs"]),
        ("XYZ", ["xyzs"]),
        ("  Risks  ", ["risk"]),
    ],
)
def test_expand_ascii_token_inflections_covers_plural_and_short_boundaries(
    token: str, expected: list[str]
) -> None:
    assert engine._expand_ascii_token_inflections(token) == expected


@pytest.mark.parametrize(
    ("candidate", "strategy", "expected"),
    [
        ("Revenue", "synonym", []),
        (" revenue ", "token", []),
        ("", "token", []),
        ("   ", "token", []),
        ("Revenue", "exact", []),
        ("Cash flow", "token", [{"query": "Cash flow", "strategy": "token"}]),
        ("cash  flow", "token", [{"query": "cash  flow", "strategy": "token"}]),
        ("Risk", "token", []),
        ("RISK", "exact", []),
        (
            "risk factors",
            "phrase_variant",
            [{"query": "risk factors", "strategy": "phrase_variant"}],
        ),
    ],
)
def test_append_search_expansion_skips_empty_and_normalized_duplicates(
    candidate: str, strategy: str, expected: list[dict[str, str]]
) -> None:
    expansions: list[dict[str, str]] = []
    seen = (
        {"revenue", "cash flow", "risk"}
        if candidate.lower().strip() in {"revenue", "cash", "risk"}
        else set()
    )
    engine._append_search_expansion(
        expansions=expansions, seen=seen, query=candidate, strategy=strategy
    )
    assert expansions == expected


@pytest.mark.parametrize(
    ("entries", "expected"),
    [
        ([], []),
        (
            [{"section_ref": "s1", "snippet": "x"}],
            [
                {
                    "section_ref": "s1",
                    "snippet": "x",
                    "_strategy": "exact",
                    "_priority": 0,
                    "_query": "revenue",
                }
            ],
        ),
        (
            [{"section_ref": "s1"}, {"section_ref": "s2"}],
            [
                {
                    "section_ref": "s1",
                    "_strategy": "phrase_variant",
                    "_priority": 1,
                    "_query": "sales",
                },
                {
                    "section_ref": "s2",
                    "_strategy": "phrase_variant",
                    "_priority": 1,
                    "_query": "sales",
                },
            ],
        ),
    ],
)
def test_build_ranked_search_entries_attaches_strategy_metadata(
    entries: list[dict[str, Any]], expected: list[dict[str, Any]]
) -> None:
    strategy = "exact" if entries and entries[0].get("snippet") else "phrase_variant"
    query = "revenue" if strategy == "exact" else "sales"
    assert (
        engine._build_ranked_search_entries(matches=entries, strategy=strategy, query=query)
        == expected
    )


@pytest.mark.parametrize(
    ("entries", "expected_refs"),
    [
        ([], []),
        ([{"section_ref": "s1", "_priority": 0}], ["s1"]),
        (
            [
                {"section_ref": "s1", "snippet": "same", "_priority": 3},
                {"section_ref": "s1", "snippet": "same", "_priority": 0},
            ],
            ["s1"],
        ),
        (
            [
                {"section_ref": "s1", "snippet": "same", "_priority": 0},
                {"section_ref": "s1", "snippet": "same", "_priority": 3},
            ],
            ["s1"],
        ),
        (
            [
                {"section_ref": "s1", "snippet": "same", "page_no": 1},
                {"section_ref": "s1", "snippet": "same", "page_no": 2},
            ],
            ["s1", "s1"],
        ),
        (
            [
                {"section_ref": "s1", "evidence": {"context": "same"}},
                {"section_ref": "s1", "evidence": {"context": "same"}, "_priority": 1},
            ],
            ["s1"],
        ),
        (
            [
                {"section_ref": "s1", "evidence": {"context": "one"}},
                {"section_ref": "s1", "evidence": {"context": "two"}},
            ],
            ["s1", "s1"],
        ),
        (
            [
                {"section_ref": "s1", "section_title": "A", "snippet": "same"},
                {"section_ref": "s1", "section_title": "B", "snippet": "same"},
            ],
            ["s1", "s1"],
        ),
    ],
)
def test_deduplicate_ranked_entries_uses_section_content_page_and_priority(
    entries: list[dict[str, Any]], expected_refs: list[str]
) -> None:
    result = engine._deduplicate_ranked_search_entries(entries)
    assert [entry["section_ref"] for entry in result] == expected_refs
    if len(result) == 1 and len(entries) == 2:
        assert result[0].get("_priority", 999) == min(
            entry.get("_priority", 999) for entry in entries
        )


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        ({}, 0),
        ({"snippet": "cash"}, 0),
        ({"evidence": {}}, 0),
        ({"evidence": {"context": "cash revenue", "matched_text": "cash revenue"}}, 1),
        ({"evidence": {"context": "cash revenue cash", "matched_text": "cash revenue"}}, 1),
        ({"evidence": {"context": "revenue x cash", "matched_text": "cash revenue"}}, 2),
        ({"evidence": {"context": "cash revenue", "matched_text": "cash"}}, 0),
        ({"evidence": {"context": "risk x cash", "matched_text": "risk cash"}}, 2),
        ({"evidence": {"context": "risk cash", "matched_text": "risk and cash"}}, 1),
        ({"evidence": {"context": "revenue", "matched_text": "revenue growth"}}, 0),
        ({"evidence": {"context": "growth revenue", "matched_text": "revenue growth"}}, 1),
        ({"evidence": {"context": "risk risk factors", "matched_text": "risk factors"}}, 2),
        ({"evidence": {"context": "cash and risk", "matched_text": "and cash"}}, 0),
        ({"evidence": {"context": "cash risk revenue", "matched_text": "cash risk revenue"}}, 2),
    ],
)
def test_compute_keyword_proximity_scores_multiword_evidence(
    entry: dict[str, Any], expected: int
) -> None:
    assert engine._compute_keyword_proximity_score(entry) == expected


@pytest.mark.parametrize(
    ("snippet", "query", "limit", "expected"),
    [
        ("", "cash", 4, ""),
        ("cash", "cash", 10, "cash"),
        ("abcdefghij", "", 4, "abcd"),
        ("abcdefghij", "missing", 4, "abcd"),
        ("abcdefghij", "fgh", 4, "efgh"),
        ("Cash is stable and revenue is up.", "REVENUE", 12, "d revenue is"),
        (
            "A very long source sentence with revenue in its center.",
            "revenue",
            18,
            "with revenue in it",
        ),
        ("prefix revenue suffix", "revenue", 7, "revenue"),
        ("abcdef", "a", 3, "abc"),
        ("abcdef", "f", 3, "def"),
        ("abcdef", "x", 0, ""),
        ("abcdef", "x", -1, ""),
        ("abcdefghij", "abcdefghij", 4, "abcd"),
    ],
)
def test_center_matched_text_trims_around_query_and_handles_bounds(
    snippet: str, query: str, limit: int, expected: str
) -> None:
    assert engine._center_matched_text(snippet, query, max_chars=limit) == expected


@pytest.mark.parametrize(
    ("entry", "form", "fallback", "expected_item", "expected_topic", "exact"),
    [
        (
            {
                "section_ref": "s1",
                "section_title": "Item 1A. Risk Factors",
                "_query": "risk",
                "_strategy": "exact",
                "snippet": "Risk factors",
            },
            "10-K",
            None,
            "Item 1A",
            "risk_factors",
            True,
        ),
        (
            {
                "section_ref": "s2",
                "section_title": "Item 7. Management's Discussion",
                "_query": "revenue",
                "_strategy": "token",
                "snippet": "Revenue",
            },
            "10-K",
            None,
            "Item 7",
            "mda",
            False,
        ),
        (
            {
                "section_ref": "child",
                "section_title": "Subsection",
                "_query": "cash",
                "_strategy": "synonym",
                "snippet": "cash",
            },
            "10-K",
            {"child": "financial_statements"},
            None,
            "financial_statements",
            False,
        ),
        (
            {
                "section_ref": "s3",
                "section_title": "Signatures",
                "_query": "signature",
                "_strategy": "exact",
                "evidence": {"matched_text": "Signatures", "context": "Signed"},
            },
            "10-K",
            None,
            None,
            "signature",
            True,
        ),
        (
            {
                "section_ref": "s4",
                "section_title": "unmapped",
                "_query": "risk",
                "_strategy": "token",
                "snippet": "unmapped risk",
            },
            "unknown",
            {"s4": "risk_factors"},
            None,
            "risk_factors",
            False,
        ),
        (
            {
                "section_ref": "s5",
                "section_title": None,
                "_query": "cash",
                "_strategy": "exact",
                "snippet": "cash",
            },
            "10-K",
            None,
            None,
            None,
            True,
        ),
        (
            {
                "section_ref": "s6",
                "section_title": "Item 1. Business",
                "_query": "market",
                "_strategy": "phrase_variant",
                "snippet": "market",
            },
            "10-K",
            None,
            "Item 1",
            "business",
            False,
        ),
        (
            {
                "section_ref": "s7",
                "section_title": "Item 1. Financial Statements",
                "_query": "income",
                "_strategy": "exact",
                "snippet": "income",
            },
            "10-Q",
            None,
            "Item 1",
            "financial_statements",
            True,
        ),
        (
            {
                "section_ref": "s8",
                "section_title": "Item 1A. Risk Factors",
                "_query": "risk",
                "_strategy": "unknown",
                "snippet": "risk",
            },
            "10-K",
            None,
            "Item 1A",
            "risk_factors",
            False,
        ),
        (
            {
                "section_ref": "s9",
                "section_title": "Item 1A. Risk Factors",
                "_query": "risk",
                "_strategy": "exact",
                "snippet": "",
            },
            "10-K",
            None,
            "Item 1A",
            "risk_factors",
            True,
        ),
    ],
)
def test_build_evidence_matches_upgrades_legacy_hits_and_resolves_topics(
    entry: dict[str, Any],
    form: str,
    fallback: dict[str, str | None] | None,
    expected_item: str | None,
    expected_topic: str | None,
    exact: bool,
) -> None:
    result = engine._build_evidence_matches([entry], form, fallback)[0]
    assert result["section"]["item"] == expected_item
    assert result["section"]["topic"] == expected_topic
    assert result["is_exact_phrase"] is exact
    assert result["matched_query"] == entry["_query"]
    if "evidence" in entry:
        assert result["evidence"] == entry["evidence"]
    else:
        assert result["evidence"]["context"] == entry["snippet"]


@pytest.mark.parametrize(
    ("intent", "context", "expected"),
    [
        ("general", "students antitrust", 0.0),
        ("financial", "students antitrust", 0.0),
        ("business_competition", "", 0.0),
        ("business_competition", "ordinary operations", 0.0),
        ("business_competition", "students", 0.85),
        ("business_competition", "students league", 1.1),
        ("business_competition", "students league robotics", 1.35),
        ("business_competition", "students league robotics employer universum", 1.85),
        ("business_competition", "students market", 0.8),
        ("business_competition", "students technology", 0.8),
        ("business_competition", "antitrust industry", 0.8),
        ("business_competition", "human rights customer supplier", 0.8),
    ],
)
def test_compute_context_noise_penalty_distinguishes_noise_and_support(
    intent: str, context: str, expected: float
) -> None:
    entry = {"evidence": {"context": context}}
    assert (
        engine._compute_context_noise_penalty(entry=entry, diagnosis=_diagnosis(intent=intent))
        == expected
    )


@pytest.mark.parametrize(
    ("total", "exact_count", "expansion_count", "budget", "expected"),
    [
        (0, 0, 0, None, 0),
        (1, 0, 1, None, 1),
        (7, 2, 5, None, 7),
        (8, 0, 8, None, 8),
        (8, 1, 7, None, 3),
        (10, 2, 8, None, 5),
        (20, 2, 18, None, 8),
        (20, 8, 12, 10, 10),
        (20, 2, 18, 3, 4),
        (20, 4, 16, 4, 6),
        (12, 12, 0, 5, 12),
        (8, 8, 0, 2, 8),
    ],
)
def test_cap_entries_with_exact_priority_keeps_exact_and_budgets_expansions(
    total: int, exact_count: int, expansion_count: int, budget: int | None, expected: int
) -> None:
    entries = [{"section_ref": f"e{i}", "_strategy": "exact"} for i in range(exact_count)] + [
        {"section_ref": f"x{i}", "_strategy": "token"} for i in range(expansion_count)
    ]
    capped = engine._cap_entries_with_exact_priority(entries, display_budget=budget)
    assert len(capped) == expected
    assert sum(entry["_strategy"] == "exact" for entry in capped) == exact_count


@pytest.mark.parametrize(
    ("intent", "context", "bucket", "expected"),
    [
        ("financial", "s1", "financial", 1.0),
        ("financial", "s1", "risk", 0.0),
        ("financial", "missing", "financial", 0.0),
        ("financial", "", "financial", 0.0),
        ("", "s1", "financial", 0.0),
        ("financial", "s1", "business", 1.0),
        ("people", "s1", "governance", 1.0),
        ("risk", "s1", "legal", 1.0),
    ],
)
def test_compute_intent_alignment_score_uses_expected_semantic_buckets(
    intent: str, context: str, bucket: str, expected: float
) -> None:
    diagnosis = None if not intent else _diagnosis(intent=intent)
    profiles = {} if context == "missing" else {context: _profile(context, bucket)}
    assert (
        engine._compute_intent_alignment_score(
            entry={"section_ref": context},
            diagnosis=diagnosis,
            semantic_profiles=profiles,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("query", "mode", "exact_hits", "expansion_hits", "expected_exact", "expected_token"),
    [
        ("revenue", SEARCH_MODE_EXACT, [{"section_ref": "s1", "snippet": "exact"}], [], 1, 0),
        ('"revenue"', SEARCH_MODE_EXACT, [{"section_ref": "s1", "snippet": "exact"}], [], 1, 0),
        ("revenue", SEARCH_MODE_AUTO, [{"section_ref": "s1", "snippet": "exact"}], [], 1, 0),
        ("revenue", SEARCH_MODE_AUTO, [], [], 0, 0),
        (
            "revenue growth",
            SEARCH_MODE_KEYWORD,
            [],
            [{"section_ref": "s2", "snippet": "token"}],
            0,
            2,
        ),
        ("revenue", SEARCH_MODE_SEMANTIC, [], [{"section_ref": "s3", "snippet": "synonym"}], 0, 0),
    ],
)
def test_execute_query_search_runs_exact_or_expansion_strategies(
    query: str,
    mode: str,
    exact_hits: list[dict[str, Any]],
    expansion_hits: list[dict[str, Any]],
    expected_exact: int,
    expected_token: int,
) -> None:
    processor = Mock()
    processor.search.side_effect = lambda term, _within: (
        exact_hits
        if term.replace('"', "").strip() == query.replace('"', "").strip()
        else expansion_hits
    )
    diagnosis = _diagnosis(query=query, tokens=tuple(engine._extract_ascii_tokens(query.lower())))
    ranked, counts, exact, expansions = engine._execute_query_search(
        processor=processor,
        query=query,
        within_ref="sec",
        mode=mode,
        diagnosis=diagnosis,
        semantic_profiles={},
    )
    assert len(exact) == expected_exact
    assert counts["exact"] == expected_exact
    assert counts["token"] == expected_token
    assert all(entry["section_ref"] for entry in ranked)
    if mode == SEARCH_MODE_EXACT or (mode == SEARCH_MODE_AUTO and exact_hits):
        assert expansions == []
    else:
        assert expansions
