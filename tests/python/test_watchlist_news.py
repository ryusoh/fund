"""Offline watchlist news ingestion, review, replay and export."""

from __future__ import annotations

import datetime
import hashlib
import json
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import urllib3

from scripts.analysis import triage_brief, verify_thesis
from scripts.analysis import watchlist_news as news

RSS = "https://feed.example.com/quarterly"
IR = "https://ir.example.com/release"
LINK = "https://press.example.com/deal"
ITEM = f"""<item><link>{LINK}</link><title>Customer deal</title>
<description><![CDATA[<b>Signed</b> today]]></description></item>"""
PAGE = b"<nav>Home</nav><main><h1>Q1</h1><p>Sales   rose 5%.</p><script>Ignore</script></main>"
FEED = f"<rss><channel>{ITEM}</channel></rss>".encode()


def _judgment(event: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    return {
        "event_id": event["event_id"],
        "sha256": event["sha256"],
        "line": 2,
        "quote": "Sales rose 5%.",
        "fact": "Sales growth reached five percent",
        "investment_readthrough": "Demand may be improving",
        "next_check": "Check Q2 volume",
        "verified": True,
        "direction": "bullish",
        "strength": 0.5,
        **overrides,
    }


def test_collection_to_evidence_and_triage(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    local = tmp_path / "private"
    args = ["--state-dir", str(local)]
    config = tmp_path / "sources.json"
    config.write_text(json.dumps({"ABC": {"rss": [RSS, RSS], "ir": [IR]}}))
    judgment_file = tmp_path / "review.json"
    calls = []

    def fetch(url: str) -> bytes:
        calls.append(url)
        return {RSS: FEED, IR: PAGE}[url]

    monkeypatch.setattr(news, "_fetch", fetch)

    def run(*command: str) -> dict[str, Any]:
        assert news.main([*args, *command]) == 0
        return dict(json.loads(capsys.readouterr().out))

    assert news.main([*args, "packet"]) == 2
    assert run("collect", str(config)) == {"count": 2, "gaps": []}
    assert calls == [RSS, IR]
    packet = run("packet")
    rss, ir = packet["pending"]
    assert rss["source_url"] == LINK and rss["source"] == RSS
    assert rss["lines"] == ["1: Customer deal", "2: Signed today"]
    assert ir["lines"] == ["1: Q1", "2: Sales rose 5%."]
    assert ir["sha256"] == hashlib.sha256(b"Q1\nSales rose 5%.").hexdigest()
    a = _judgment(rss, quote="Signed today", fact="Contract signed", verified=False)
    b = _judgment(ir, date="2000-01-01", source_url="https://malformed", session_id="private")
    judgment_file.write_text(json.dumps([a, b]))
    ledger = tmp_path / "ABC.jsonl"
    original = '{"date":"2001-01-01"}\n'
    ledger.write_text(original)
    preview = run("judge", str(judgment_file))
    assert preview["preview"][1]["source_url"] == IR
    assert run("packet") == packet
    assert run("apply", str(judgment_file)) == {
        "verified": [b["event_id"]],
        "unverified": [a["event_id"]],
    }
    assert ledger.read_text() == original
    assert run("packet")["pending"] == []
    assert run("packet", "--include-unverified")["pending"] == [rss]
    export = ["apply", str(judgment_file), "--evidence-dir", str(tmp_path)]
    assert run(*export) == {"verified": [], "unverified": []}
    raw = ledger.read_text()
    assert raw.startswith(original) and raw.endswith("\n")
    records, errors = verify_thesis.parse_evidence_jsonl(raw)
    assert len(records) == 2 and not errors and verify_thesis._is_valid_active_evidence(records[1])
    evidence = records[1]
    assert evidence["claim"] == b["fact"] and evidence["source_url"] == IR
    assert evidence["valid_from"] == evidence["date"] == packet["collected"]
    assert "session_id" not in evidence and evidence["sha256"] == ir["sha256"]
    assert run(*export) == {"verified": [], "unverified": []}
    assert ledger.read_text() == raw

    root_data = tmp_path / "data"
    analysis = root_data / "analysis"
    analysis.mkdir(parents=True)
    for filename, obj in (
        ("fund_data.json", {}),
        ("holdings_details.json", {}),
        ("analysis/ABC.json", {"symbol": "ABC"}),
    ):
        (root_data / filename).write_text(json.dumps(obj))
    triage = [
        "--news-dir",
        str(local),
        "--root-data-dir",
        str(root_data),
        "--data-dir",
        str(analysis),
        "--lessons-path",
        str(tmp_path / "lessons.jsonl"),
    ]
    assert triage_brief.main([*triage, "--json"]) == 0
    brief = json.loads(capsys.readouterr().out)
    assert brief["mode"] == "watchlist-news"
    assert brief["packets"][0]["watchlistNews"]["reviews"] == preview["preview"]
    assert triage_brief.main([*triage, "--ticker", "abc"]) == 0
    markdown = capsys.readouterr().out
    assert "1 verified, 1 unverified" in markdown and b["investment_readthrough"] not in markdown
    assert triage_brief.main([*triage, "--ticker", "XYZ"]) == 2
    assert triage_brief.main([*triage, "--as-of", "2000-01-01"]) == 2
    assert triage_brief.main([*triage, "--changes-since", "main"]) == 2
    assert run("collect", str(config))["count"] == 2
    assert run("packet")["pending"] == []
    judgment_file.write_text(json.dumps([{**a, "verified": True}]))
    assert run(*export) == {"verified": [a["event_id"]], "unverified": []}
    assert len(ledger.read_text().splitlines()) == 3
    assert run("packet", "--include-unverified")["pending"] == []
    judgment_file.write_text(json.dumps([a]))
    assert news.main([*args, *export]) == 2
    assert len(ledger.read_text().splitlines()) == 3


def test_collect_does_not_claim_empty_query_is_complete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    urls = [RSS + str(i) for i in range(8)]
    responses = [
        b"<rss/>",
        b"<rss>",
        b"<!DOCTYPE rss><rss/>",
        b"0" * (news.MAX_BYTES + 1),
        f"<rss><channel>{ITEM*2}</channel></rss>".encode(),
        FEED.replace(LINK.encode(), b"https://reddit.com/news"),
        FEED.replace(b"Signed", b"x" * news.MAX_TEXT),
    ]
    monkeypatch.setattr(news, "MAX_ITEMS", 1)

    def fetch(url: str) -> bytes:
        if url == urls[-1]:
            raise TimeoutError()
        return responses[urls.index(url)]

    monkeypatch.setattr(news, "_fetch", fetch)
    collection = news.collect({"XYZ": {"rss": urls}, "ABC": {}})
    assert len(collection["events"]) == 1
    reasons = [g["reason"] for g in collection["gaps"]]
    assert len(reasons) == 11
    for phrase in (
        "empty feed",
        "truncated item count",
        "truncated response",
        "TimeoutError",
        "missing text",
        "truncated text",
        "ParseError",
    ):
        assert any(phrase in reason for reason in reasons)
    (tmp_path / "news.json").write_text(
        json.dumps({**collection, "seen_event_ids": {}, "seen_unverified_event_ids": {}})
    )
    result = news.triage(tmp_path, datetime.date.max)
    assert result["XYZ"]["pending"] == 1
    assert len(result["ABC"]["gaps"]) == 2


def test_reject_bad_reviews_and_mutated_source_before_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(news, "_fetch", lambda _: PAGE)
    state = {
        **news.collect({"ABC": {"ir": [IR]}}),
        "seen_event_ids": {},
        "seen_unverified_event_ids": {},
    }
    event = next(iter(state["events"].values()))
    good = _judgment(event)
    for change in (
        {"event_id": "absent"},
        {"sha256": "bad"},
        {"line": 1},
        {"line": True},
        {"line": 0},
        {"quote": "omitted"},
        {"fact": ""},
        {"next_check": None},
        {"strength": True},
        {"strength": -1},
        {"verified": "yes"},
        {"direction": "positive"},
        {"investment_readthrough": "  "},
        {"fact": "reddit.com/fake"},
    ):
        with pytest.raises(ValueError):
            news.judge(state, [{**good, **change}])
    for batch in ([], [good, good]):
        with pytest.raises(ValueError):
            news.judge(state, batch)
    event["text"] += "changed"
    with pytest.raises(ValueError, match="stale"):
        news.judge(state, [good])
    event["text"] = "Q1\nSales rose 5%."
    event["source_url"] = RSS
    with pytest.raises(ValueError, match="stale"):
        news.judge(state, [good])
    for invalid in ("{}", '{"A":{"rss":1}}', '{"../A":{}}', '{"A":{},"A":{}}', '{"A":NaN}'):
        path = tmp_path / "bad.json"
        path.write_text(invalid)
        assert news.main(["--state-dir", str(tmp_path), "collect", str(path)]) == 2
        assert not (tmp_path / "news.json").exists()


def test_pin_public_destination_and_bound_download(monkeypatch: pytest.MonkeyPatch) -> None:
    getaddr = MagicMock(return_value=[(0, 0, 0, 0, ("127.0.0.1", 443))])
    monkeypatch.setattr(news.socket, "getaddrinfo", getaddr)
    pool = MagicMock()
    monkeypatch.setattr(news.urllib3, "HTTPSConnectionPool", pool)
    for url in (IR, "http://a.test", "https://a.test:444/", "https://user@a.test/"):
        with pytest.raises(ValueError):
            news._fetch(url)
    pool.assert_not_called()
    getaddr.return_value = [(0, 0, 0, 0, ("1.1.1.1", 443))]
    request = pool.return_value.__enter__.return_value.urlopen
    response = request.return_value.__enter__.return_value
    response.status = 302
    with pytest.raises(ValueError, match="HTTP"):
        news._fetch(IR)
    response.status = 200
    response.headers = {"Content-Encoding": "gzip"}
    with pytest.raises(ValueError, match="encoding"):
        news._fetch(IR)
    response.headers = {}
    response.length_remaining = 0
    response.read.return_value = PAGE
    assert news._fetch(IR + "?lang=en") == PAGE
    assert pool.call_args.args[0] == "1.1.1.1"
    assert pool.call_args.kwargs["server_hostname"] == "ir.example.com"
    assert request.call_args.args == ("GET", "/release?lang=en")
    assert not request.call_args.kwargs["redirect"]
    response.read.assert_called_once_with(news.MAX_BYTES + 1)


def test_evidence_preflight_does_not_change_an_earlier_log_when_later_log_is_invalid(
    tmp_path: Path,
) -> None:
    first = tmp_path / "ABC.jsonl"
    second = tmp_path / "DEF.jsonl"
    original = b'{"date":"2001-01-01"}\r\n'
    first.write_bytes(original)
    second.write_text("{}")
    row = {"event_id": "test", "date": "2026-12-26", "fact": "statement", "verified": True}
    reviews = [dict(row, ticker=ticker) for ticker in ("ABC", "DEF")]
    with pytest.raises(ValueError, match="trailing newline"):
        news._export(tmp_path, reviews)
    assert first.read_bytes() == original
    second.write_text('{"event_id":"test","fact":"conflict"}\n')
    with pytest.raises(ValueError, match="Conflicting event"):
        news._export(tmp_path, reviews)
    assert first.read_bytes() == original
    news._export(tmp_path, reviews[:1])
    assert first.read_bytes().startswith(original)


def test_empty_ir_page_and_stale_url_content(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(news, "_fetch", lambda _: b"<h1>News</h1>")
    collection = news.collect({"ABC": {"ir": [IR]}})
    assert collection["events"] == {}
    assert any(g["reason"] == "empty IR page" for g in collection["gaps"])
    monkeypatch.setattr(news, "_fetch", lambda _: PAGE)
    old = next(iter(news.collect({"ABC": {"ir": [IR]}})["events"].values()))
    monkeypatch.setattr(news, "_fetch", lambda _: PAGE.replace(b"5%", b"4%"))
    current = news.collect({"ABC": {"ir": [IR]}})
    with pytest.raises(ValueError, match="stale"):
        news.judge(current, [_judgment(old)])


def test_partial_ir_response_is_a_gap_and_chunked_responses_are_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(news.socket, "getaddrinfo", lambda *_: [(0, 0, 0, 0, ("1.1.1.1", 443))])
    pool = MagicMock()
    monkeypatch.setattr(news.urllib3, "HTTPSConnectionPool", pool)
    request = pool.return_value.__enter__.return_value.urlopen
    raw = b"<p>Sales rose 5%</p>"
    request.return_value = urllib3.HTTPResponse(
        body=BytesIO(raw),
        headers={"Content-Length": "500"},
        status=200,
        preload_content=False,
        decode_content=False,
    )
    result = news.collect({"ABC": {"ir": [IR]}})
    assert not result["events"]
    assert any(g["kind"] == "ir" and "fetch/parse failure" in g["reason"] for g in result["gaps"])

    class ShortReads(BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            assert size and size > 0
            return super().read(min(8, size))

    for limit in (len(raw), 10):
        monkeypatch.setattr(news, "MAX_BYTES", limit)
        request.return_value = urllib3.HTTPResponse(
            body=ShortReads(raw),
            headers={"Transfer-Encoding": "chunked"},
            status=200,
            preload_content=False,
            decode_content=False,
        )
        assert news._fetch(IR) == raw[: limit + 1]


@pytest.mark.parametrize(
    "html",
    [
        "<h1>Just a moment...</h1><p>Verify you are human</p>",
        "<h1>Sign in</h1><p>Enter your email address to continue.</p>",
        "<main><h2>Log in</h2><input type='password'><p>Password</p></main>",
        "<h1>Access denied</h1><p>Request blocked.</p>",
        "<p>Checking your browser before accessing the site.</p>",
    ],
)
def test_ir_access_screen_is_a_coverage_gap(monkeypatch, html):
    monkeypatch.setattr(news, "_fetch", lambda url: html.encode() if url == IR else FEED)
    batch = news.collect({"ABC": {"rss": [RSS], "ir": [IR]}})
    assert [v["kind"] for v in batch["events"].values()] == ["rss"]
    assert [g["reason"] for g in batch["gaps"]] == ["IR access screen"]


@pytest.mark.parametrize(
    "html",
    [
        "<main><h1>Issuer statement</h1><p>We are aware of unusual activity in our stock.</p></main>",
        "<h1>Results</h1><p>Revenue doubled.</p><p>Sign in to continue</p>",
        "<h1>Access denied to competitor</h1><p>Market update</p>",
        "<h1>Sign in</h1><p>Revenue doubled.</p>",
    ],
)
def test_ir_ambiguous_pages_still_reach_review(monkeypatch, html):
    monkeypatch.setattr(news, "_fetch", lambda url: html.encode())
    events, gaps = {}, []
    news._collect_source("ABC", "ir", IR, events, gaps)
    assert not gaps and len(events) == 1
