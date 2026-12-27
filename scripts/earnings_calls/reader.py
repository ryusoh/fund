"""Review locatable passages and separately adjudicated guidance outcomes."""

from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3

from scripts.analysis.guidance_calibration import extract_guidance_rows

from .archive import ROOT, Row, archive, periods, records
from .audio import agreement


def select(rows: list[Row]) -> tuple[Row | None, list[Row], list[Row]]:
    audio = next((r for r in rows if r["kind"] == "audio"), None)
    models = [r for r in rows if audio and r["parent"] == audio["id"]]
    docs = [r for r in rows if r["kind"] in ("issuer", "third-party")]
    return audio, models, docs


def source(row: Row) -> Row:
    return dict(
        id=row["id"],
        sha256=row["sha"],
        url=row["url"],
        observed=row["observed"],
        kind=row["kind"],
        model=row["model"],
        parent=row["parent"],
        status="issuer" if row["kind"] == "issuer" else "UNVERIFIED",
    )


def coverage(symbol: str, period: str, rows: list[Row]) -> Row:
    audio, models, docs = select(rows)
    used = docs[:1] or models[:1]
    return dict(
        symbol=symbol,
        period=period,
        transcript=source(used[0]) if used else None,
        recording=source(audio) if audio else None,
        asr=agreement(models),
        recognizers=[source(m) for m in models],
    )


def hits(row: Row, term: str, speaker: str = "", section: str = "", limit: int = 10) -> list[Row]:
    found = []
    pattern = re.compile(re.escape(term), re.I)
    for n, t in enumerate(json.loads(row["turns"]), 1):
        if section and t["section"] != section or speaker.casefold() not in t["speaker"].casefold():
            continue
        match = pattern.search(t["text"])
        if match:
            start = max(match.start() - 150, 0)
            quote = t["text"][start : match.end() + 220]
            found.append(
                dict(
                    source=source(row),
                    turn=n,
                    offset=start,
                    quote=quote,
                    **{k: v for k, v in t.items() if k != "text"},
                )
            )
            if len(found) == limit:
                break
    return found


def compare(
    db: sqlite3.Connection,
    symbol: str,
    window: list[str],
    cutoff: dt.datetime,
    term: str,
    speaker: str = "",
    section: str = "",
) -> list[Row]:
    if not isinstance(term, str) or not term.strip() or len(term) > 120:
        raise ValueError("Supply a literal research topic (1..120 characters)")
    result = []
    previous: set[str] = set()
    for p in window:
        rows = records(db, symbol, p, cutoff)
        info = coverage(symbol, p, rows)
        _, models, docs = select(rows)
        chosen = docs[:1] or models
        excerpts = [hit for row in chosen for hit in hits(row, term, speaker, section, limit=2)]
        words = set(re.findall(r"[a-z]{4,}", " ".join(h["quote"] for h in excerpts).lower()))
        state = "matches" if excerpts else "no match" if chosen else "unavailable"
        delta = (
            dict(added=sorted(words - previous), removed=sorted(previous - words))
            if previous and words
            else None
        )
        result.append(dict(info, state=state, excerpts=excerpts, wordChange=delta))
        previous = words
    return result


def packet(symbol: str, config: Row, cutoff: dt.datetime) -> Row:
    with archive() as db:
        rows = compare(db, symbol, periods(config["through"]), cutoff, config["topic"])
    return dict(topic=config["topic"], quarters=rows)


def guidance(symbol: str, window: list[str]) -> list[Row]:
    """Use only the authored outcome ledger. This current view is never in a dated packet."""
    path = ROOT / "valuation/assumptions" / (symbol + ".json")
    if not path.exists():
        return []
    resolved, pending = extract_guidance_rows(
        json.loads(path.read_text()), window=0, include_raised=False
    )
    rows = resolved + ([dict(pending, status="open")] if pending else [])
    years = {p[:4] for p in window}
    return [
        r
        for r in rows
        if (
            str(r["fiscalYear"]) + "Q" + str(r["fiscalQuarter"]) in window
            if r["period"] == "Q"
            else str(r["fiscalYear"]) in years
        )
    ]
