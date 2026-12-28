"""Coordinator state for recurring, private independent research."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from scripts.analysis import research_rebuild as rebuild
from scripts.analysis import research_run as run
from scripts.analysis import research_watch as watch
from scripts.analysis.research_review import field, require

Row = dict[str, Any]


def _refresh(book: Row, configs: dict[str, Row], today: dt.date, flags: list[Row]) -> None:
    for symbol in watch.candidates(configs):
        book.setdefault(symbol, dict(enrolled=str(today), closures=[], signals=[], history=[]))
    for symbol, state in book.items():
        config = configs.get(symbol, dict(symbol=symbol))
        state["closures"] = sorted(set(state["closures"]) | set(watch.closures(config)))
        signals = watch.observations(state, config, today, flags)
        signals.update("closed/" + day for day in state["closures"])
        current = set(state["signals"])
        pending = set(config.get("pendingReports", []))
        pending.update(r["url"] for r in flags if r["ticker"] == symbol and r.get("url"))
        for key in sorted(signals - current):
            if key.startswith("source/") and (current or key[7:] in pending or state.get("last")):
                state.setdefault("required", []).append(key[7:])
        state["signals"] = sorted(signals | current)


def _status(
    state: Row,
    symbol: str,
    config: Row,
    now: dt.datetime,
    publication: str,
    through: dt.date,
    read: watch.Reader,
) -> Row:
    status = watch.schedule(state, now.date())
    scores = {
        day: watch.opportunity(symbol, day, publication, through, read) for day in state["closures"]
    }
    for day, score in scores.items():
        archive = state.setdefault("outcomes", {}).setdefault(day, {})
        for horizon, value in score.get("horizons", {}).items():
            if "spreadPp" in value:
                archive.setdefault(horizon, dict(value, publication=publication))
        score["firstObserved"] = archive
    reasons = (
        watch.candidates({symbol: config}).get(symbol, {}).get("reasons", []) if config else []
    )
    return dict(
        status,
        requiredSources=sorted(set(state.get("required", []))),
        route="MONITOR" if status["research"] == "TRACK" else "RESEARCH_PENDING",
        reasons=reasons,
        missingCoverage=not config,
        opportunity=scores,
        publicationAgeDays=(now.date() - through).days,
    )


def _start(
    state: Row, symbol: str, now: dt.datetime, publication: str, root: Path, payload: Row
) -> Row:
    rows = rebuild.sources(root, payload["sources"], now)
    covered = {s["url"] for s in rows}
    require(set(state.get("required", [])) <= covered, "Missing new event source")
    pending = set(state["signals"]) - set(state.get("last", {}).get("signals", []))
    for event in state.get("events", []):
        if _signal(event) in pending:
            require(event in rows, "Changed event evidence")
    prior = state.get("last", {})
    active = dict(
        symbol=symbol,
        as_of=str(now.date()),
        cutoff=now.isoformat(),
        publication=publication,
        sources=rows,
        signals=state["signals"],
        version=prior.get("version", 0) + 1,
        parent=prior.get("reviewId"),
        closures=state["closures"],
        answers={},
        outstanding={
            m["id"]: m["claim"]
            for m in prior.get("draft", {}).get("milestones", [])
            if m["status"] == "unresolved"
        },
    )
    state["run"] = active
    return {role: rebuild.packet(active, role) for role in rebuild.ROLES}


def _process(state: Row, action: str, payload: Row, root: Path, now: dt.datetime) -> Row:
    require("run" in state, "No open review")
    active = state["run"]
    if action == "abandon":
        state.setdefault("abandoned", []).append(dict(active, reason=field(payload, "reason")))
        del state["run"]
        return dict(abandoned=True)
    for src in active["sources"]:
        require(run._source(root, src, now)["sha256"] == src["sha256"], "Source changed")
    if action == "packet":
        return {role: rebuild.packet(active, role) for role in rebuild.ROLES}
    if action == "submit":
        rebuild.submit(active, payload)
        return dict(frozen=sorted(active["answers"]))
    if action == "reveal":
        return dict(rebuild.reveal(active), signals=active["signals"], previous=state.get("last"))
    if action == "draft":
        return rebuild.draft(active, payload)
    if action == "review":
        return rebuild.review_packet(active)
    require(action == "confirm", "Unknown action")
    receipt = rebuild.confirm(active, payload, now)
    receipt["reviewId"] = payload["reviewId"]
    if state.get("last"):
        state["history"].append(state["last"])
    state["last"] = receipt
    later = set(state["signals"]) - set(active["signals"])
    required = {signal[7:] for signal in later if signal.startswith("source/")}
    required.update(e["url"] for e in state.get("events", []) if _signal(e) in later)
    state["required"] = sorted(required)
    del state["run"]
    return receipt


def _signal(event: Row) -> str:
    return f"event/{event['eventId']}/{event['sha256']}"


def _command(
    args: argparse.Namespace, book: Row, queue: Row, root: Path, now: dt.datetime, publication: str
) -> Row:
    symbol, action = args.symbol, args.action
    require(symbol in book, "Not enrolled in continuing research")
    state = book[symbol]
    payload = run._object(run._file(root, args.file)) if args.file else {}
    if action == "history":
        return dict(versions=state["history"] + ([state["last"]] if "last" in state else []))
    if action == "event":
        event = rebuild.sources(root, [payload], now)[0]
        key = _signal(event)
        for saved in state.setdefault("events", []):
            if saved["url"] == event["url"] and saved["eventId"] == event["eventId"]:
                require(saved == event, "Changed event source")
                return dict(signal=key)
            require(saved["sha256"] != event["sha256"], "Duplicate evidence")
            require(saved["file"] != event["file"], "Reserved filename")
        state["signals"] = sorted([*state["signals"], key])
        state.setdefault("required", []).append(event["url"])
        state["events"].append(event)
        return dict(signal=key)
    if action == "start":
        require(not state.get("run"), "Resume frozen work first")
        require(queue[symbol]["research"] == "DUE", "Review not due")
        return _start(state, symbol, now, publication, root, payload)
    return _process(state, action, payload, root, now)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def execute(
    journal: Path,
    publication: str,
    report: Row,
    configs: dict[str, Row],
    read: watch.Reader,
    args: argparse.Namespace | None = None,
) -> Row:
    """Append changed states only. Polling and interrupted reviews never renew the clock."""
    now = _now()
    through = dt.date.fromisoformat(report["asOf"])
    require(through <= now.date(), "Future publication")
    require(journal.exists(), "Capture the inbox first")
    with closing(sqlite3.connect(journal)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS followups (body TEXT NOT NULL, digest TEXT NOT NULL)"
        )
        saved = db.execute(
            "SELECT body, digest FROM followups ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        book = json.loads(saved[0]) if saved else {}
        require(not saved or saved[1] == run._digest(book), "Damaged research history")
        try:
            scan = read(publication, "analysis/event_flags")
            flags = scan["flags"]
            age = now - run._utc(scan["generatedAt"])
            scan_ok = (
                not scan["errors"]
                and not scan.get("edgarSkippedReason")
                and scan.get("edgarCheckedCount", 0) > 0
                and dt.timedelta() <= age <= dt.timedelta(days=2)
            )
        except (KeyError, ValueError):
            scan_ok, flags = False, []
        _refresh(book, configs, now.date(), flags)
        queue = {
            sym: _status(state, sym, configs.get(sym, {}), now, publication, through, read)
            for sym, state in book.items()
        }
        result = dict(
            publication=publication, asOf=str(through), queue=queue, eventScanComplete=scan_ok
        )
        if args and args.action != "list":
            result = _command(args, book, queue, journal.parent, now, publication)
        digest = run._digest(book)
        if not saved or digest != saved[1]:
            db.execute("INSERT INTO followups VALUES (?,?)", (json.dumps(book), digest))
        return result


def arguments(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(file=None)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    for name in (
        "event",
        "start",
        "submit",
        "draft",
        "confirm",
        "abandon",
        "packet",
        "reveal",
        "review",
        "history",
    ):
        command = actions.add_parser(name)
        command.add_argument("symbol")
        if name in ("event", "start", "submit", "draft", "confirm", "abandon"):
            command.add_argument("file")
