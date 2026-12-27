"""Collect private watchlist news, review quoted evidence and optionally export it."""

from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import ipaddress
import json
import re
import socket
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urldefrag, urlsplit
from xml.etree import ElementTree

import urllib3
from bs4 import BeautifulSoup

from scripts.analysis.provenance import find_social_source_url, scan_social_source_text

STATE = Path(__file__).resolve().parents[2] / ".agents/state/watchlist_news"
MAX_BYTES = 1_000_000
MAX_ITEMS = 50
MAX_TEXT = 16_000
Row = dict[str, Any]


def _unique(pairs: list[tuple[str, Any]]) -> Row:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return row


def _invalid(value: str) -> None:
    raise ValueError(f"Invalid JSON number {value}")


def _load(raw: str) -> Any:
    return json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid)


def _replace(path: Path, text: str) -> None:
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
    Path(tmp.name).replace(path)


def _host(url: str) -> str:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.port not in (None, 443)
        or parsed.username is not None
        or re.search(r"[\\\s\x00-\x1f]", url)
        or find_social_source_url(url)
    ):
        raise ValueError("Invalid or disallowed HTTPS source")
    return parsed.hostname


def _fetch(url: str) -> bytes:
    """Pin the TLS connection to a public address. Never follow redirects or feed links."""
    host = _host(url)
    addresses = [ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, 443)]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise ValueError("Non-public address")
    parsed = urlsplit(url)
    target = (parsed.path or "/") + ("?" + parsed.query if parsed.query else "")
    with urllib3.HTTPSConnectionPool(
        str(addresses[0]),
        server_hostname=host,
        assert_hostname=host,
        cert_reqs="CERT_REQUIRED",
        timeout=urllib3.Timeout(connect=5, read=10),
    ) as pool:
        with pool.urlopen(
            "GET",
            target,
            headers={"Host": host, "Accept-Encoding": "identity"},
            retries=False,
            redirect=False,
            preload_content=False,
            decode_content=False,
        ) as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("Unsupported content encoding")
            # A short read can precede the EOF that triggers Content-Length validation.
            body = bytearray()
            while len(body) <= MAX_BYTES:
                chunk = response.read(MAX_BYTES + 1 - len(body))
                if not chunk:
                    if response.length_remaining:
                        raise ValueError("Incomplete response")
                    break
                body.extend(chunk)
                if response.length_remaining == 0:
                    break
            return bytes(body)


def _clean(text: str) -> str:
    return " ".join(text.split())


class _AccessScreen(ValueError):
    """The IR response contains only access instructions."""


def _access_screen(lines: list[str]) -> bool:
    # Require the whole visible message to look like an access gate. Disclosure
    # language such as "unusual activity" also occurs in legitimate announcements.
    message = _clean(" ".join(lines)).casefold().strip(" .…!")
    return bool(
        re.fullmatch(
            r"(?:just a moment[. …]*|attention required[. …]*)?"
            r"(?:verify (?:that )?you are (?:a )?human|checking your browser(?: before accessing (?:the |this )?site)?"
            r"|access denied(?:[. ]+request blocked)?|please enable javascript to continue)"
            r"|(?:please )?(?:sign in|log in)(?: to continue| (?:enter your email address to continue|password))",
            message,
        )
    )


def _entries(kind: str, url: str, raw: bytes) -> list[tuple[str, list[str]]]:
    body = raw.decode("utf-8-sig")
    if kind == "ir":
        html = BeautifulSoup(body, "html.parser")
        for unwanted in html.select("script, style, nav, header, footer, aside, noscript"):
            unwanted.decompose()
        parts = (html.main or html).select("h1, h2, h3, h4, p, li, tr, time")
        lines = [_clean(tag.get_text(" ")) for tag in parts]
        if _access_screen(lines):
            raise _AccessScreen()
        if not any(tag.name in {"li", "p", "tr"} for tag in parts):
            return []
        return [(url, lines)]
    if "<!DOCTYPE" in body or "<!ENTITY" in body:
        raise ValueError("RSS declarations are unsupported")
    items = ElementTree.fromstring(body).findall("./channel/item")
    entries = []
    for item in items[: MAX_ITEMS + 1]:
        fields = [item.findtext(tag) or "" for tag in ("title", "description", "pubDate")]
        lines = [_clean(BeautifulSoup(s, "html.parser").get_text(" ")) for s in fields[:2]]
        if any(lines):
            lines.append(_clean(fields[2]))
        entries.append(((item.findtext("link") or "").strip(), lines))
    return entries


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _event(ticker: str, kind: str, source: str, url: str, lines: list[str]) -> Row:
    _host(url)
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", ticker):
        raise ValueError("Invalid ticker")
    url = urldefrag(url).url
    body = "\n".join(filter(None, lines))
    if not body:
        raise ValueError("Empty entry")
    sha = _digest(body)
    return {
        "ticker": ticker,
        "kind": kind,
        "source": source,
        "source_url": url,
        "event_id": _digest(f"{ticker}\n{url}\n{sha}"),
        "sha256": sha,
        "text": body,
    }


def _collect_source(ticker: str, kind: str, url: str, events: Row, gaps: list[Row]) -> None:
    def gap(reason: str) -> None:
        gaps.append({"ticker": ticker, "kind": kind, "source": url, "reason": reason})

    try:
        raw = _fetch(url)
        if len(raw) > MAX_BYTES:
            gap("truncated response")
            return
        entries = _entries(kind, url, raw)
    except _AccessScreen:
        gap("IR access screen")
        return
    except (OSError, ValueError, ElementTree.ParseError, urllib3.exceptions.HTTPError) as exc:
        gap(f"fetch/parse failure: {type(exc).__name__}")
        return
    if not entries:
        gap("empty feed" if kind == "rss" else "empty IR page")
    if len(entries) > MAX_ITEMS:
        gap("truncated item count")
    for link, lines in entries[:MAX_ITEMS]:
        try:
            event = _event(ticker, kind, url, link, lines)
        except ValueError:
            gap("missing text or unsafe link")
            continue
        if len(event["text"]) > MAX_TEXT:
            gap("truncated text; entry omitted")
            continue
        events[event["event_id"]] = event


def collect(sources: Row) -> Row:
    """A gap always survives even when another source supplies usable entries."""
    if not isinstance(sources, dict) or not sources:
        raise ValueError("Expected ticker-to-source mapping")
    events: Row = {}
    gaps: list[Row] = []
    for ticker, feeds in sources.items():
        if (
            not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", ticker)
            or not isinstance(feeds, dict)
            or set(feeds) - {"ir", "rss"}
        ):
            raise ValueError("Invalid ticker or source types")
        for kind in ("rss", "ir"):
            urls = feeds.get(kind, [])
            if not isinstance(urls, list) or not all(isinstance(u, str) for u in urls):
                raise ValueError("Expected source URL list")
            if not urls:
                gaps.append({"ticker": ticker, "kind": kind, "reason": "source not configured"})
            for url in dict.fromkeys(urls):
                _collect_source(ticker, kind, url, events, gaps)
    return {
        "collected": datetime.datetime.now(datetime.UTC).date().isoformat(),
        "events": events,
        "gaps": gaps,
    }


def packet(state: Row, include_unverified: bool = False) -> Row:
    pending = []
    for key, event in state["events"].items():
        if key in state["seen_event_ids"] or (
            key in state["seen_unverified_event_ids"] and not include_unverified
        ):
            continue
        meta = dict(event)
        lines = meta.pop("text").split("\n")
        pending.append({**meta, "lines": [f"{i}: {s}" for i, s in enumerate(lines, 1)]})
    return {"collected": state["collected"], "gaps": state["gaps"], "pending": pending}


def _review(state: Row, row: Row) -> Row:
    required = ("event_id", "sha256", "quote", "fact", "investment_readthrough", "next_check")
    if not isinstance(row, dict) or not all(
        isinstance(row.get(k), str) and row[k].strip() for k in required
    ):
        raise ValueError("Missing judgment fields")
    event = state["events"].get(row["event_id"])
    if (
        not event
        or row["sha256"] != event["sha256"]
        or event
        != _event(
            event["ticker"],
            event["kind"],
            event["source"],
            event["source_url"],
            event["text"].split("\n"),
        )
        or event["event_id"] != row["event_id"]
    ):
        raise ValueError("Unknown event or stale source digest")
    idx = row.get("line")
    lines = event["text"].split("\n")
    if type(idx) is not int or not 1 <= idx <= len(lines) or row["quote"] not in lines[idx - 1]:
        raise ValueError("Quote must occur on the cited source line")
    strength = row.get("strength")
    if (
        not isinstance(row.get("verified"), bool)
        or row.get("direction") not in ("bullish", "bearish", "neutral")
        or isinstance(strength, bool)
        or not isinstance(strength, (int, float))
        or not 0 <= strength <= 1
        or scan_social_source_text(row["fact"])
    ):
        raise ValueError("Invalid verification, direction, strength or source")
    return {
        **{k: row[k] for k in required},
        "line": idx,
        "verified": row["verified"],
        "direction": row["direction"],
        "strength": strength,
        "ticker": event["ticker"],
        "source_url": event["source_url"],
        "kind": event["kind"],
        "collected": state["collected"],
    }


def judge(state: Row, rows: list[Row]) -> list[Row]:
    """Validate the whole batch before any write. An upgrade can only go one way."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of judgments")
    accepted = []
    batch: set[str] = set()
    for row in rows:
        review = _review(state, row)
        key = review["event_id"]
        if key in batch:
            raise ValueError("Repeated event in batch")
        batch.add(key)
        old = state["seen_event_ids"].get(key) or state["seen_unverified_event_ids"].get(key)
        if old and (old["verified"] or not review["verified"]):
            if any(old[k] != v for k, v in review.items() if k != "collected"):
                raise ValueError("Conflicting prior judgment")
            review = old
        else:
            review["date"] = datetime.datetime.now(datetime.UTC).date().isoformat()
        accepted.append(review)
    return accepted


def _export(directory: Path, reviews: list[Row]) -> None:
    additions: dict[Path, str] = {}
    for ticker in sorted({r["ticker"] for r in reviews if r["verified"]}):
        path = directory / f"{ticker}.jsonl"
        if path.is_symlink():
            raise ValueError("Evidence log must be a regular file")
        raw = path.read_bytes().decode("utf-8") if path.exists() else ""
        if raw and not raw.endswith("\n"):
            raise ValueError("Evidence log needs a trailing newline")
        known = {}
        for line in raw.splitlines():
            entry = _load(line)
            if key := entry.get("event_id"):
                known[key] = entry
        rows = []
        for review in reviews:
            if not review["verified"] or review["ticker"] != ticker:
                continue
            record = {
                **review,
                "claim": review["fact"],
                "valid_from": review["date"],
                "valid_to": None,
            }
            old = known.get(review["event_id"])
            if old:
                if any(
                    old.get(k) != v for k, v in review.items() if k not in {"date", "collected"}
                ):
                    raise ValueError("Conflicting event in evidence log")
            else:
                rows.append(json.dumps(record) + "\n")
        if rows:
            additions[path] = "".join(rows)
    for path, text in additions.items():
        with path.open("a", encoding="utf-8") as out:
            out.write(text)


def triage(directory: Path, as_of: datetime.date) -> dict[str, Row]:
    """Read private summaries for the latest collection only."""
    state = _load((directory / "news.json").read_text(encoding="utf-8"))
    day = state["collected"]
    if day > as_of.isoformat():
        raise ValueError("News collection is later than the triage date")
    result: dict[str, Row] = {}

    def entry(symbol: str) -> Row:
        return result.setdefault(
            symbol, {"collected": day, "gaps": [], "reviews": [], "pending": 0}
        )

    for gap in state["gaps"]:
        entry(gap["ticker"])["gaps"].append(f"{gap['kind']}: {gap['reason']}")
    for key, event in state["events"].items():
        record = entry(event["ticker"])
        review = state["seen_event_ids"].get(key) or state["seen_unverified_event_ids"].get(key)
        if review and review["date"] <= as_of.isoformat():
            record["reviews"].append(review)
        else:
            record["pending"] += 1
    return result


def _run(args: argparse.Namespace) -> Row:
    directory = args.state_dir
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "news.json"
    with (directory / "news.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = (
            _load(path.read_text(encoding="utf-8"))
            if path.exists()
            else {"seen_event_ids": {}, "seen_unverified_event_ids": {}}
        )
        if args.command == "collect":
            state.update(collect(_load(args.sources.read_text(encoding="utf-8"))))
            result = {"count": len(state["events"]), "gaps": state["gaps"]}
        elif not path.exists():
            raise ValueError("Run collect first")
        elif args.command == "packet":
            return packet(state, args.include_unverified)
        else:
            reviews = judge(state, _load(args.judgments.read_text(encoding="utf-8")))
            if args.command == "judge":
                return {"preview": reviews}
            if args.evidence_dir:
                _export(args.evidence_dir, reviews)
            result = {"verified": [], "unverified": []}
            for review in reviews:
                key = review["event_id"]
                bucket = "seen_event_ids" if review["verified"] else "seen_unverified_event_ids"
                if key in state[bucket]:
                    continue
                state["seen_unverified_event_ids"].pop(key, None)
                state[bucket][key] = review
                result["verified" if review["verified"] else "unverified"].append(key)
        _replace(path, json.dumps(state, allow_nan=False) + "\n")
        return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=STATE)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("collect").add_argument("sources", type=Path)
    commands.add_parser("packet").add_argument("--include-unverified", action="store_true")
    commands.add_parser("judge").add_argument("judgments", type=Path)
    apply = commands.add_parser("apply")
    apply.add_argument("judgments", type=Path)
    apply.add_argument(
        "--evidence-dir",
        type=Path,
        help="Export verified logs to this directory (e.g. valuation/evidence)",
    )
    try:
        result = _run(parser.parse_args(argv))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"News error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
