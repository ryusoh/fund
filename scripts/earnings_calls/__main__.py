"""Archive issuer calls and query private, dated evidence."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sqlite3
import sys
from pathlib import Path

from scripts.analysis.watchlist_news import _host

from . import audio, reader
from .archive import LATEST, Row, archive, periods, portfolio, records
from .sources import Backfill


def arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ["backfill", "coverage", "search", "compare", "import"]:
        command = commands.add_parser(name)
        command.add_argument("--ticker", required=name in ["search", "compare", "import"])
        if name == "import":
            command.add_argument("--file", type=Path, required=True)
            command.add_argument("--url", required=True)
            command.add_argument("--audio", action="store_true")
            command.add_argument("--quarter", required=True)
            continue
        command.add_argument("--through", help="Latest reported fiscal YYYYQn for --ticker")
        command.add_argument("--quarters", type=int, default=8)
        if name == "backfill":
            command.add_argument(
                "--secondary", action="store_true", help="Also query third-party archives"
            )
            continue
        if name in ["search", "compare"]:
            command.add_argument("topic")
            command.add_argument("--section", choices=["qa", "prepared"], default="")
            command.add_argument("--speaker", default="")
        if name == "search":
            command.add_argument("--quarter")
            command.add_argument("--id", help="Select an exact archive version")
        if name == "compare":
            command.add_argument(
                "--outcomes", action="store_true", help="Join current guidance ledger"
            )
        command.add_argument("--cutoff", help="Inclusive UTC observation time, ending in Z")
    return parser.parse_args(argv)


def window(args: argparse.Namespace, symbol: str) -> list[str]:
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol):
        raise ValueError("Invalid ticker")
    if getattr(args, "quarter", None):
        return periods(args.quarter, 1)
    if args.through and not args.ticker:
        raise ValueError("Use --through with one ticker")
    latest = args.through or LATEST.get(symbol)
    return periods(latest, args.quarters) if latest else []


def read(db: sqlite3.Connection, args: argparse.Namespace, symbol: str, window: list[str]) -> Row:
    cutoff = dt.datetime.now(dt.UTC)
    if args.cutoff:
        if (
            not args.cutoff.endswith("Z")
            or "T" not in args.cutoff
            or getattr(args, "outcomes", False)
        ):
            raise ValueError("Use a UTC timestamp without current outcomes")
        cutoff = dt.datetime.fromisoformat(args.cutoff)
    if args.command == "compare":
        result = reader.compare(db, symbol, window, cutoff, args.topic, args.speaker, args.section)
        out: Row = dict(quarters=result)
        if args.outcomes:
            out["currentGuidance"] = reader.guidance(symbol, window)
        return out
    results = []
    for p in window:
        rows = records(db, symbol, p, cutoff)
        info = reader.coverage(symbol, p, rows)
        if args.command == "search":
            if not args.topic.strip():
                raise ValueError("Missing search term")
            info["hits"] = [
                h
                for r in rows
                if (not args.id or args.id == r["id"])
                for h in reader.hits(r, args.topic, args.speaker, args.section)
            ]
        results.append(info)
    return dict(quarters=results)


def collect(job: Backfill, args: argparse.Namespace, symbol: str, quarters: list[str]) -> Row:
    if args.command == "import":
        _host(args.url)
        kind = "audio" if args.audio else "third-party"
        if not job.ingest(symbol, quarters[0], kind, args.url, args.file.read_bytes()):
            raise ValueError(f"Invalid local evidence {job.errors}")
    else:
        job.fill(symbol, quarters, secondary=args.secondary)
    for period in quarters:
        for name, error in audio.transcribe(job.db, symbol, period).items():
            job.errors[f"{symbol}/{period}/{name}"] = error
    return read(job.db, argparse.Namespace(command="coverage", cutoff=None), symbol, quarters)


def execute(args: argparse.Namespace) -> Row:
    symbols = [args.ticker] if args.ticker else portfolio()
    write = args.command in ("backfill", "import")
    results: Row = {}
    with archive(write=write) as db:
        job = Backfill(db)
        for symbol in symbols:
            quarters = window(args, symbol)
            if symbol == "VT":
                results[symbol] = dict(excluded="ETF")
            elif not quarters:
                results[symbol] = dict(
                    error="Unknown fiscal calendar, supply --ticker and --through"
                )
            else:
                results[symbol] = (
                    collect(job, args, symbol, quarters)
                    if write
                    else read(db, args, symbol, quarters)
                )
        return dict(companies=results, errors=job.errors)


def main(argv: list[str] | None = None) -> int:
    try:
        report = execute(arguments(argv))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
