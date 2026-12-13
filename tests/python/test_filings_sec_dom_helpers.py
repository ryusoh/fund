"""Edge-case coverage for SEC HTML text and table-context extraction."""

from __future__ import annotations

from itertools import product
from typing import Any

import pytest
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from scripts.filings.fins.processors import sec_dom_helpers as dom

_TEXT_TAGS = ("p", "div", "span", "strong", "article", "td", "h1", "section")
_HIDDEN_STYLES = (
    "display:none",
    "display: none",
    "DISPLAY: NONE",
    "color:red; display: none; font-size: 1px",
    "visibility:hidden",
    "visibility: hidden",
    "VISIBILITY: HIDDEN",
    "color:red; visibility: hidden",
)
_NOISE_TAGS = ("script", "style", "noscript")


@pytest.mark.parametrize(
    ("html", "expected"),
    [(f"<{tag}>Visible content</{tag}>", "Visible content") for tag in _TEXT_TAGS]
    + [
        (
            f"<p>Before</p><{tag} style='{style}'>Hidden payload</{tag}><p>After</p>",
            (
                "Before After"
                if "display:none" in style.replace(" ", "").lower()
                else "Before Hidden payload After"
            ),
        )
        for tag, style in product(_TEXT_TAGS, _HIDDEN_STYLES)
    ]
    + [
        (
            f"<p>Before</p><{noise}>Noise payload</{noise}><p>After</p>",
            "Before After",
        )
        for noise in _NOISE_TAGS
    ]
    + [
        (
            f"<{tag}>Before</{tag}><{noise}>Hidden</{noise}><{tag}>After</{tag}>",
            "Before After",
        )
        for tag, noise in product(_TEXT_TAGS, _NOISE_TAGS)
    ]
    + [
        (f"<ix:{name}>XBRL context payload</ix:{name}><p>Visible</p>", "Visible")
        for name in ("header", "hidden")
    ]
    + [
        (
            "<html><head><title>Page title</title></head><body><p>Body</p></body></html>",
            "Page title Body",
        ),
        ("<!-- comment text --><p>Visible</p>", "Visible"),
        ("<p>  Multiple   spaces\nand lines </p>", "Multiple   spaces\nand lines"),
        ("", ""),
        ("<html><body></html>", ""),
        ("<p>Unclosed", "Unclosed"),
        ("plain text without markup", "plain text without markup"),
        ("<p>First</p><p>Second</p><p>Third</p>", "First Second Third"),
        ("<script>var x = 1;</script><style>.x{}</style><noscript>Fallback</noscript>", ""),
        ("<p style='display:block'>Not hidden</p>", "Not hidden"),
        ("<p style='visibility:visible'>Visible</p>", "Visible"),
        ("<div style='DISPLAY: NONE'>Outer <span>inner</span></div>", ""),
    ],
)
def test_extract_text_from_raw_html_removes_hidden_and_noncontent_nodes(
    html: str, expected: str
) -> None:
    assert dom._extract_text_from_raw_html(html) == expected


@pytest.mark.parametrize(
    ("wrapper", "label"),
    list(
        product(
            ("p", "div", "span", "section", "article", "b", "em", "h3"),
            (
                "Business overview",
                "Revenue increased",
                "Risk factors",
                "Cash flow",
                "Market demand",
                "Operating results",
                "Capital resources",
                "Liquidity position",
                "Customer concentration",
                "Supplier dependence",
            ),
        )
    ),
)
def test_extract_dom_table_contexts_returns_preceding_text_in_dom_order(
    wrapper: str, label: str
) -> None:
    html = (
        f"<html><body><{wrapper}>{label}</{wrapper}>"
        "<table><tr><td>not context</td></tr></table></body></html>"
    )

    expected = "" if wrapper == "h3" else label
    assert dom._extract_dom_table_contexts(html) == [expected]


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("First paragraph", "Second paragraph", "First paragraph Second paragraph"),
        ("Short heading", "", "Short heading"),
        ("", "Ignored following", "Ignored following"),
        ("Prior", "Following", "Prior Following"),
        ("First", "Second", "First Second"),
        ("alpha beta", "gamma delta", "alpha beta gamma delta"),
        ("Context &amp; symbols", "Tail", "Context & symbols Tail"),
        ("One<br>Two", "Three", "One Two Three"),
        ("Keep <b>nested</b> words", "", "Keep nested words"),
        ("<i>Nested</i> text", "Append", "Nested text Append"),
        ("Before comment", "<!-- omit me -->After comment", "Before comment After comment"),
        ("First", "<span>Second</span><em>Third</em>", "First Second Third"),
        ("Left", "<!-- only comment -->", "Left"),
        ("<span>one</span>", "<span>two</span>", "one two"),
        ("line one\nline two", "", "line one line two"),
        (" leading and trailing ", " text ", "leading and trailing text"),
        ("A&nbsp;B", "C", "A B C"),
        ("First", "<script>hidden</script>Second", "First Second"),
        ("Before", "<style>.noise {}</style>After", "Before After"),
        ("Left", "<noscript>fallback</noscript>Right", "Left Right"),
    ],
)
def test_extract_dom_table_contexts_normalizes_visible_preceding_text(
    before: str, after: str, expected: str
) -> None:
    html = f"<body><p>{before}</p>{after}<table><tr><td>cell</td></tr></table></body>"

    assert dom._extract_dom_table_contexts(html) == [expected]


@pytest.mark.parametrize(
    ("prefix", "max_chars", "expected"),
    [
        ("A", 1, "A"),
        ("AB", 1, "B"),
        ("AB", 2, "AB"),
        ("ABC", 2, "BC"),
        ("Revenue increased", 7, "creased"),
        ("Revenue increased", 8, "ncreased"),
        ("Revenue increased", 9, "increased"),
        ("Cash flow improved", 10, "w improved"),
        ("Cash flow improved", 11, "ow improved"),
        ("Cash flow improved", 12, "low improved"),
        ("Risk is material", 5, "erial"),
        ("Risk is material", 6, "terial"),
        ("Risk is material", 7, "aterial"),
        ("Revenue increased by 10 percent", 12, "y 10 percent"),
        ("Revenue increased by 10 percent", 13, "by 10 percent"),
        ("Revenue increased by 10 percent", 14, " by 10 percent"),
        ("Revenue increased by 10 percent", 15, "d by 10 percent"),
        ("Revenue increased by 10 percent", 16, "ed by 10 percent"),
        ("Alpha beta gamma", 0, ""),
        ("Alpha beta gamma", 1, "a"),
        ("Alpha beta gamma", 2, "ma"),
        ("Alpha beta gamma", 3, "mma"),
        ("Alpha beta gamma", 4, "amma"),
        ("Alpha beta gamma", 5, "gamma"),
        ("Alpha beta gamma", 6, " gamma"),
        ("Alpha beta gamma", 7, "a gamma"),
        ("Alpha beta gamma", 8, "ta gamma"),
        ("Alpha beta gamma", 9, "eta gamma"),
        ("Alpha beta gamma", 10, "beta gamma"),
        ("Alpha beta gamma", 11, " beta gamma"),
    ],
)
def test_extract_dom_table_contexts_applies_character_limit_to_context(
    prefix: str, max_chars: int, expected: str
) -> None:
    html = f"<p>{prefix}</p><table><tr><td>cell</td></tr></table>"

    assert dom._extract_dom_table_contexts(html, max_chars=max_chars) == [expected]


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<h1>Heading</h1><p>After heading</p><table><tr><td>x</td></tr></table>", "After heading"),
        ("<h2>Heading</h2>Text<table><tr><td>x</td></tr></table>", "Text"),
        ("<h3>Heading</h3><div><p>After</p></div><table><tr><td>x</td></tr></table>", "After"),
        ("<h4>Heading</h4><span>Visible</span><table><tr><td>x</td></tr></table>", "Visible"),
        ("<h5>Heading</h5><p>Visible</p><table><tr><td>x</td></tr></table>", "Visible"),
        ("<h6>Heading</h6><p>Visible</p><table><tr><td>x</td></tr></table>", "Visible"),
        (
            "<p>Before</p><table><tr><td>x</td></tr></table><p>Between</p><table><tr><td>y</td></tr></table>",
            "Between",
        ),
        (
            "<h2>First</h2><p>Before</p><table><tr><td>x</td></tr></table><p>Between</p><table><tr><td>y</td></tr></table>",
            "Between",
        ),
        (
            "<p>One</p><p>Two</p><h3>Break</h3><p>Three</p><table><tr><td>x</td></tr></table>",
            "Three",
        ),
        (
            "<p>Before</p><div hidden>Hidden</div><p>After</p><table><tr><td>x</td></tr></table>",
            "Before After",
        ),
        (
            "<p>Before</p><div aria-hidden='true'>Hidden</div><p>After</p><table><tr><td>x</td></tr></table>",
            "Before After",
        ),
        (
            "<p>Before</p><div style='display:none'>Hidden</div><p>After</p><table><tr><td>x</td></tr></table>",
            "Before After",
        ),
        (
            "<p>Before</p><div style='visibility:hidden'>Hidden</div><p>After</p><table><tr><td>x</td></tr></table>",
            "Before After",
        ),
        (
            "<p>Before</p><!-- comment --><p>After</p><table><tr><td>x</td></tr></table>",
            "Before After",
        ),
        (
            "<head><title>Title</title><style>x</style></head><body><p>Visible</p><table></table></body>",
            "Visible",
        ),
        ("<p>Before</p><script>hidden()</script><p>After</p><table></table>", "Before After"),
        ("<p>Before</p><noscript>Fallback</noscript><p>After</p><table></table>", "Before After"),
        ("<p>Before</p><template>Hidden</template><p>After</p><table></table>", "Before After"),
        ("<p>First</p><table><tr><td>Cell text</td></tr></table>", "First"),
        ("<p>First</p><table><tr><td>Cell text</td></tr></table><p>Second</p>", "First"),
    ],
)
def test_extract_dom_table_contexts_stops_at_headings_and_ignores_noise(
    html: str, expected: str
) -> None:
    contexts = dom._extract_dom_table_contexts(html)

    assert contexts[-1] == expected


@pytest.mark.parametrize(
    ("tag", "attribute", "value", "expected"),
    [
        (tag, attribute, value, expected)
        for tag in ("div", "span", "p", "section", "table", "td", "h2", "article")
        for attribute, value, expected in (
            ("style", "display:none", True),
            ("style", "display: none", True),
            ("style", "DISPLAY:NONE", True),
            ("style", "visibility:hidden", True),
            ("style", "visibility: hidden", True),
            ("style", "color:red; display:none; font-size:1px", True),
            ("style", "color:red; visibility:hidden", True),
            ("style", "display:block", False),
            ("style", "visibility:visible", False),
            ("style", "color:red", False),
            ("aria-hidden", "true", True),
            ("aria-hidden", " TRUE ", True),
            ("aria-hidden", "false", False),
            ("aria-hidden", "1", False),
            ("hidden", "", True),
            ("hidden", "hidden", True),
            ("class", "hidden", False),
            ("data-hidden", "true", False),
            ("title", "hidden", False),
            ("style", "notdisplay:noneish", True),
        )
    ],
)
def test_is_hidden_tag_recognizes_supported_html_hidden_markers(
    tag: str, attribute: str, value: str, expected: bool
) -> None:
    attr = f" {attribute}='{value}'" if value else f" {attribute}"
    node = BeautifulSoup(f"<{tag}{attr}></{tag}>", "html.parser").find(tag)
    assert isinstance(node, Tag)

    assert dom._is_hidden_tag(node) is expected


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        (tag, tag in {"style", "script", "head", "title", "meta", "link", "noscript", "template"})
        for tag in (
            "style",
            "script",
            "head",
            "title",
            "meta",
            "link",
            "noscript",
            "template",
            "div",
            "span",
            "p",
            "table",
            "body",
            "html",
            "h1",
            "footer",
            "iframe",
            "svg",
            "ix:hidden",
            "ix:header",
        )
    ],
)
def test_noise_detection_filters_noncontent_tag_names(tag: str, expected: bool) -> None:
    node = BeautifulSoup(f"<{tag}>text</{tag}>", "html.parser").find(tag)
    assert isinstance(node, Tag)

    assert dom._is_noise_context_node(node) is expected


@pytest.mark.parametrize(
    ("parent_tag", "is_comment"),
    [
        (parent, is_comment)
        for parent, is_comment in product(
            ("script", "style", "head", "title", "noscript", "template", "div", "table"),
            (False, True),
        )
    ],
)
def test_noise_detection_handles_comment_nodes_and_text_parent_tags(
    parent_tag: str, is_comment: bool
) -> None:
    value = "<!--content-->" if is_comment else "content"
    soup = BeautifulSoup(f"<{parent_tag}>{value}</{parent_tag}>", "html.parser")
    node = soup.find(string=True)
    assert isinstance(node, (Comment, NavigableString))

    expected = is_comment or parent_tag in {
        "style",
        "script",
        "head",
        "title",
        "meta",
        "link",
        "noscript",
        "template",
    }
    assert dom._is_noise_context_node(node) is expected


@pytest.mark.parametrize(
    ("markup", "selector", "expected"),
    [
        ("<p>outside</p><table><tr><td>inside</td></tr></table>", "p", False),
        ("<p>outside</p><table><tr><td>inside</td></tr></table>", "td", True),
        ("<p>outside</p><table><tr><td>inside</td></tr></table>", "table", True),
        ("<table><tbody><tr><td><span>deep</span></td></tr></tbody></table>", "span", True),
        ("<table><tbody><tr><td>deep</td></tr></tbody></table>", "tr", True),
        ("<table><tbody><tr><td>deep</td></tr></tbody></table>", "tbody", True),
        ("<section><p>outside</p></section>", "p", False),
        ("<div><div><span>outside</span></div></div>", "span", False),
        ("<table><tr><td>inside</td></tr></table><p>after</p>", "p", False),
        ("<table><tr><td>inside</td></tr></table>", "td", True),
        ("<table><tr><td>inside</td></tr></table>", "table", True),
        ("<p>outside</p>", "p", False),
        ("<table><caption>caption text</caption></table>", "caption", True),
        ("<table><thead><tr><th>head</th></tr></thead></table>", "th", True),
        ("<table><tfoot><tr><td>foot</td></tr></tfoot></table>", "td", True),
        ("<div><table><tr><td>nested</td></tr></table></div>", "div", False),
        ("<div><table><tr><td>nested</td></tr></table></div>", "td", True),
        ("<table><table><tr><td>nested</td></tr></table></table>", "td", True),
        ("<p>before</p><table><tr><td>x</td></tr></table>", "p", False),
        ("<p>before</p><table><tr><td>x</td></tr></table>", "td", True),
    ],
)
def test_table_containment_fast_and_parent_walk_paths_agree(
    markup: str, selector: str, expected: bool
) -> None:
    soup = BeautifulSoup(markup, "html.parser")
    node = soup.find(selector)
    assert isinstance(node, Tag)
    table_ids = frozenset(id(tag) for tag in soup.find_all("table"))

    assert dom._is_within_table(node) is expected
    assert dom._is_within_table(node, table_tag_ids=table_ids) is expected


@pytest.mark.parametrize(
    ("table_count", "preceding_count"),
    [(tables, preceding) for tables, preceding in product(range(1, 11), range(1, 11))],
)
def test_context_extraction_handles_multiple_tables_and_preceding_paragraphs(
    table_count: int, preceding_count: int
) -> None:
    paragraphs = "".join(f"<p>paragraph-{index}</p>" for index in range(preceding_count))
    tables = "".join(
        f"<table><tr><td>cell-{index}</td></tr></table>" for index in range(table_count)
    )
    contexts = dom._extract_dom_table_contexts(f"<body>{paragraphs}{tables}</body>")

    assert len(contexts) == table_count
    assert contexts[0] == " ".join(f"paragraph-{index}" for index in range(preceding_count))
    assert contexts[1:] == [""] * (table_count - 1)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, False),
        ("", False),
        ("text", False),
        (0, False),
        (1, False),
        (False, False),
        ([], False),
        ({}, False),
        (object(), False),
        (Comment("x"), True),
    ],
)
def test_noise_detection_handles_non_tag_node_types(value: Any, expected: bool) -> None:
    assert dom._is_noise_context_node(value) is expected


@pytest.mark.parametrize(
    ("html", "max_chars", "expected"),
    [
        ("<p>Context</p>", 10, []),
        ("<table></table>", 10, [""]),
        (
            "<p>First</p><table></table><p>Second</p><table></table>",
            10,
            ["First", "rst Second"],
        ),
        ("<table></table><table></table>", 10, ["", ""]),
        ("<p>A</p><p>B</p><table></table><p>C</p>", 0, [""]),
        ("<p>Text</p><table></table>", -1, [""]),
        (
            "<p><div hidden><span>Nested hidden</span></div>Visible</p><table></table>",
            10,
            ["Visible"],
        ),
        ("<h2><span>Nested heading</span></h2><p>Visible</p><table></table>", 20, ["Visible"]),
    ],
)
def test_extract_dom_table_contexts_handles_empty_and_boundary_cases(
    html: str, max_chars: int, expected: list[str]
) -> None:
    assert dom._extract_dom_table_contexts(html, max_chars=max_chars) == expected
