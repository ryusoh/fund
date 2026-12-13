"""Parameterized edge coverage for SEC filing search snippets and evidence."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts.filings.engine.processors import search_utils


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", []),
        ("   \n\t  ", []),
        ("Revenue grew", ["Revenue grew"]),
        ("Revenue grew!", ["Revenue grew!"]),
        ("Revenue grew?", ["Revenue grew?"]),
        ("Revenue grew；", ["Revenue grew；"]),
        ("A! B?", ["A!", "B?"]),
        ("A; B； C", ["A;", "B；", "C"]),
        ("第一段。第二段！第三段？", ["第一段。", "第二段！", "第三段？"]),
        ("Risk 。 Factors", ["Risk 。", "Factors"]),
        ("One\nTwo。Three", ["One Two。", "Three"]),
        ("  Leading。 trailing  ", ["Leading。", "trailing"]),
        ("A?B!C;D", ["A?", "B!", "C;", "D"]),
        ("one。two。", ["one。", "two。"]),
        ("item 1A — risk factors", ["item 1A — risk factors"]),
        ("risk;revenue;cash", ["risk;", "revenue;", "cash"]),
        ("a\n\nb？\n\nc", ["a b？", "c"]),
        ("ＡＢＣ！", ["ＡＢＣ！"]),
        ("（风险）！", ["（风险）！"]),
        ("123; -4； +5", ["123;", "-4；", "+5"]),
    ],
)
def test_split_sentences_handles_empty_whitespace_and_supported_punctuation(
    text: str, expected: list[str]
) -> None:
    assert search_utils.split_sentences(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Revenue grew 10%.", "revenuegrew10"),
        ("Revenue_grew-10%", "revenuegrew10"),
        (" BRK.B / BRK-B ", "brkbbrkb"),
        ("Risk & compliance", "riskcompliance"),
        ("A\tB\nC", "abc"),
        ("风险因素", "风险因素"),
        ("Café résumé", "café résumé".replace(" ", "")),
        ("_--..", ""),
        ("", ""),
        ("A_B__C", "abc"),
        ("1,234.50", "123450"),
        ("Section 1A—Risk", "section1arisk"),
    ],
)
def test_normalize_for_dedup_removes_punctuation_but_keeps_letters_and_digits(
    text: str, expected: str
) -> None:
    assert search_utils.normalize_for_dedup(text) == expected


@pytest.mark.parametrize(
    ("snippets", "expected"),
    [
        ([], []),
        (["", " \n "], []),
        (["Risk", "risk"], ["Risk"]),
        (["foo-bar", "foobar"], ["foo-bar"]),
        (["risk 10%", "risk_10"], ["risk 10%"]),
        (["short", "shorter"], ["shorter"]),
        (["long phrase", "phrase"], ["long phrase"]),
        (["first", "second"], ["first", "second"]),
        (["same", "other", "same"], ["same", "other"]),
        (["A  B", "a b"], ["A B"]),
        (["revenue", "revenue grew by 8%"], ["revenue grew by 8%"]),
        (["revenue grew by 8%", "revenue"], ["revenue grew by 8%"]),
        (["risk factor", "risk factors"], ["risk factors"]),
        (["中文风险", "风险"], ["中文风险"]),
        (["10-K Item 1", "10kitem1"], ["10-K Item 1"]),
        (["one", "two", "three", "two"], ["one", "two", "three"]),
        (["  Revenue   grew  ", "revenue grew"], ["Revenue grew"]),
        (["A&B", "a b"], ["A&B"]),
    ],
)
def test_dedup_snippets_is_stable_and_keeps_the_more_informative_fragment(
    snippets: list[str], expected: list[str]
) -> None:
    assert search_utils.dedup_snippets(snippets) == expected


@pytest.mark.parametrize(
    ("snippets", "limit", "expected"),
    [
        ([], 2, []),
        (["a"], 2, ["a"]),
        (["a", "b", "c"], 2, ["a", "b"]),
        (["a", "b", "c"], 0, []),
        (["a", "b", "c"], -1, []),
        (["a", "b", "c"], 1, ["a"]),
        (["a", "b"], 20, ["a", "b"]),
        (["a", "b", "c"], 3, ["a", "b", "c"]),
    ],
)
def test_cap_per_section_obeys_zero_positive_and_oversized_limits(
    snippets: list[str], limit: int, expected: list[str]
) -> None:
    assert search_utils.cap_per_section(snippets, limit) == expected


@pytest.mark.parametrize(
    ("sentences", "hit_index", "query", "max_chars", "expected"),
    [
        ([], 0, "x", 10, ""),
        (["alpha"], -1, "alpha", 10, ""),
        (["alpha"], 1, "alpha", 10, ""),
        (["alpha"], 0, "alpha", 0, ""),
        (["Alpha.", "Revenue rose.", "Omega."], 1, "revenue", 100, "Alpha. Revenue rose. Omega."),
        (["Alpha.", "Revenue rose.", "Omega."], 1, "revenue", 14, "Revenue rose."),
        (["Revenue is steady."], 0, "REVENUE", 50, "Revenue is steady."),
        (["abcdefghij revenue xyz"], 0, "revenue", 12, "j revenue xy"),
        (["plain text"], 0, "absent", 5, "plain"),
        (["a", "b", "c"], 1, "b", 3, "a b"),
        (["A.", "B.", "C."], 0, "A", 4, "A."),
        (["A.", "B.", "C."], 2, "C", 4, "C."),
    ],
)
def test_sentence_window_building_respects_hit_position_and_character_budget(
    sentences: list[str], hit_index: int, query: str, max_chars: int, expected: str
) -> None:
    assert (
        search_utils.build_snippet_from_sentence_window(
            sentences=sentences,
            hit_index=hit_index,
            query=query,
            max_chars=max_chars,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("text", "query", "max_chars", "expected"),
    [
        ("prefix revenue", "revenue", 7, "revenue"),
        ("prefix revenue suffix", "revenue", 10, " revenue s"),
        ("abcdefghij", "abcdefghij", 4, "abcd"),
    ],
)
def test_truncate_around_query_keeps_full_anchor_when_it_fits(
    text: str, query: str, max_chars: int, expected: str
) -> None:
    assert search_utils._truncate_around_query(text, query, max_chars) == expected


@pytest.mark.parametrize(
    ("content", "query", "max_chars", "expected"),
    [
        ("", "cash", 8, []),
        ("cash", "", 8, []),
        ("cash", "cash", 0, []),
        ("revenue", "revenue", 3, []),
        ("cash abcdefghijklmno end", "cash", 8, ["cash abc"]),
    ],
)
def test_fallback_character_windows_reject_invalid_bounds_and_obey_character_cap(
    content: str, query: str, max_chars: int, expected: list[str]
) -> None:
    assert search_utils._fallback_char_window_snippets(content, query, max_chars) == expected


@pytest.mark.parametrize(
    ("content", "query", "expected_match"),
    [
        ("Revenue increased.", "revenue", "Revenue"),
        ("REVENUE increased.", "revenue", "REVENUE"),
        ("Cash and cash equivalents.", "cash", "Cash"),
        ("Risk factors。Revenue。", "revenue", "Revenue"),
        ("风险因素导致损失。", "风险", "风险"),
        ("C++ costs rose.", "C++", "C++"),
        ("A/B sales grew.", "A/B", "A/B"),
        ("literal .* pattern.", ".*", ".*"),
        ("Symbols + and ? are literal.", "+", "+"),
        ("No matching phrase.", "cash", ""),
        ("", "cash", ""),
        ("cash is held", "", ""),
        ("cash is held", "   ", ""),
        ("  cash\tis\nheld.  ", "cash", "cash"),
        ("Risk. risk. Risk.", "RISK", "Risk"),
        ("margin grew; margin fell; margin stabilized.", "margin", "margin"),
    ],
)
def test_query_anchored_snippets_escape_queries_and_preserve_match(
    content: str, query: str, expected_match: str
) -> None:
    snippets = search_utils.extract_query_anchored_snippets(content, query)
    if not expected_match:
        assert snippets == []
        return
    assert snippets
    assert all(expected_match.lower() in snippet.lower() for snippet in snippets)
    assert all(len(snippet) <= search_utils.SEARCH_SNIPPET_MAX_CHARS for snippet in snippets)


@pytest.mark.parametrize(
    ("content", "query", "max_chars", "limit"),
    [
        ("Revenue. " * 20, "revenue", 12, 1),
        ("Revenue. " * 20, "revenue", 12, 2),
        ("Revenue. " * 20, "revenue", 12, 0),
        ("risk。" * 20, "risk", 8, 3),
        ("A/B revenue. Cash risk. Revenue margin.", "revenue", 20, 2),
        ("", "revenue", 20, 2),
        ("Revenue is missing punctuation", "revenue", 8, 2),
        ("The word revenue appears once.", "revenue", 1, 2),
        ("revenue revenue revenue", "revenue", 10, 4),
        ("风险较高。风险正在变化。", "风险", 10, 1),
        ("Revenue rose. Margin fell.", "revenue", -1, 2),
        ("Revenue rose. Margin fell.", "revenue", 30, -1),
    ],
)
def test_query_anchored_snippets_apply_caps_and_never_lose_the_query(
    content: str, query: str, max_chars: int, limit: int
) -> None:
    snippets = search_utils.extract_query_anchored_snippets(
        content, query, max_chars=max_chars, max_per_section=limit
    )
    assert len(snippets) <= max(limit, 0)
    if max_chars < len(query):
        assert snippets == []
        return
    assert all(query.lower() in snippet.lower() for snippet in snippets)
    if max_chars > 0:
        assert all(len(snippet) <= max_chars for snippet in snippets)


@pytest.mark.parametrize(
    ("content", "tokens", "original_query", "max_chars", "has_match"),
    [
        ("", ["revenue"], "revenue growth", 30, False),
        ("revenue growth", [], "revenue growth", 30, False),
        ("revenue growth", ["revenue"], "", 30, True),
        ("Revenue growth reached 12%.", ["revenue", "growth"], "revenue growth", 40, True),
        (
            "Revenue expanded; cash margin improved.",
            ["revenue", "margin"],
            "revenue margin",
            35,
            True,
        ),
        ("Risk increased. Cash declined.", ["risk", "cash"], "risk cash", 25, True),
        ("Only revenue appears.", ["revenue", "margin"], "revenue margin", 25, True),
        ("Only unrelated text.", ["revenue", "margin"], "revenue margin", 25, False),
        ("cash and margin; margin and cash", ["cash", "margin"], "cash margin", 18, True),
        ("风险与收入同时变化。", ["风险", "收入"], "风险 收入", 20, True),
        ("Revenue rose. Revenue fell.", ["revenue"], "revenue growth", 15, True),
        ("Cash", ["cash"], "cash", 0, False),
        ("Cash flow", ["", " "], "cash flow", 20, False),
    ],
)
def test_token_cooccurrence_snippets_handle_empty_exact_and_fallback_paths(
    content: str,
    tokens: list[str],
    original_query: str,
    max_chars: int,
    has_match: bool,
) -> None:
    snippets = search_utils.extract_token_cooccurrence_snippets(
        content, tokens, original_query, max_chars=max_chars
    )
    assert bool(snippets) is has_match
    assert all(len(snippet) <= max(max_chars, 0) for snippet in snippets)


@pytest.mark.parametrize(
    ("content", "query", "expected"),
    [
        ("Revenue rose 12%.", "revenue", "Revenue"),
        ("REVENUE rose.", "revenue", "REVENUE"),
        ("Risk factors increased.", "factors", "factors"),
        ("风险暴露上升。", "风险", "风险"),
        ("No match.", "cash", ""),
        ("", "cash", ""),
        ("Cash declined; cash recovered.", "cash", "Cash"),
        ("literal .* token", ".*", ".*"),
        ("Margin improved.", "", ""),
        ("ＡＢＣ。", "ＡＢＣ", "ＡＢＣ"),
        ("Item 1A — cybersecurity.", "cybersecurity", "cybersecurity"),
        ("Cash flow fell.", "FLOW", "flow"),
    ],
)
def test_evidence_items_return_exact_source_match(content: str, query: str, expected: str) -> None:
    evidence = search_utils.extract_evidence_items(content, query)
    if not expected:
        assert evidence == []
        return
    assert evidence
    assert evidence[0]["matched_text"] == expected
    assert query.lower() in evidence[0]["context"].lower()


@pytest.mark.parametrize(
    ("title", "body", "query", "expected_count", "expected_page"),
    [
        ("Risk Factors", "No relevant words.", "risk", 1, 1),
        ("Business", "Revenue increased.", "revenue", 1, 2),
        ("Business", "Cash is stable.", "margin", 0, None),
        (None, "Cybersecurity controls.", "cybersecurity", 1, 3),
        ("", "No match.", "revenue", 0, None),
        ("Cash Flow", "No cash in body.", "cash", 1, 4),
        ("Market", "market demand grew.", "MARKET", 1, 5),
        ("Revenue", "revenue rose.", "revenue", 1, 6),
        ("Operations", "风险因素。", "风险", 1, 7),
        ("Legal", "Case settled.", "CASE", 1, 8),
    ],
)
def test_titled_section_search_matches_title_or_content(
    title: str | None,
    body: str,
    query: str,
    expected_count: int,
    expected_page: int | None,
) -> None:
    section = SimpleNamespace(ref="sec-1", title=title)
    hits, content_map = search_utils.run_titled_section_search(
        [section],
        query,
        get_text=lambda _: body,
        page_no_of=lambda _: expected_page,
    )
    assert len(hits) == expected_count
    if expected_count:
        assert hits[0]["section_ref"] == "sec-1"
        assert hits[0].get("page_no") == expected_page
        if title and query.lower() in title.lower() and query.lower() not in body.lower():
            assert query.lower() in content_map["sec-1"].lower()
        else:
            assert content_map["sec-1"] == body
