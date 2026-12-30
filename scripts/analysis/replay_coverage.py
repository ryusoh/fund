"""Offline registration and chart checks shared by replay publication and ticker coverage."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts.utils import strict_json

Row = dict[str, Any]
ROOT = Path(__file__).resolve().parents[2]
BANDS = ("strongBuy", "buy", "fair", "sell")


def read_object(path: Path) -> Row:
    value = strict_json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected object in {path}")
    return value


def universe(folder: Path) -> Row:
    """Map tracked symbols to expected shares. A position supersedes a watch entry."""
    holdings = read_object(folder.parent / "holdings_details.json")
    watch = read_object(folder / "watchlist.json").get("tickers")
    if not isinstance(watch, list) or not all(isinstance(s, str) for s in watch):
        raise ValueError("invalid watchlist tickers")
    if len(set(watch)) != len(watch):
        raise ValueError("duplicate watchlist ticker")
    shares = dict.fromkeys(watch, 0.0)
    for symbol, position in holdings.items():
        value = float(position["shares"])
        if not math.isfinite(value) or value < 0 or isinstance(position["shares"], bool):
            raise ValueError(f"invalid shares for {symbol}")
        shares[symbol] = value
    for symbol in shares:
        if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol):
            raise ValueError(f"invalid ticker {symbol!r}")
    return shares


def policy(folder: Path, symbols: set[str]) -> Row:
    entries = read_object(folder.parents[1] / "valuation/replay_policy.json")
    for symbol, rule in entries.items():
        if symbol not in symbols:
            raise ValueError(f"orphan replay policy for {symbol}")
        if not isinstance(rule, dict) or not rule or rule.keys() - {"method", "unavailable"}:
            raise ValueError(f"invalid replay policy for {symbol}")
        if rule.get("method", "equity") not in ("equity", "annual", "fund"):
            raise ValueError(f"invalid replay method for {symbol}")
        if "unavailable" in rule:
            reason = rule["unavailable"]
            if not isinstance(reason, str) or not reason.strip():
                raise ValueError(f"missing replay reason for {symbol}")
            if (folder / f"replay/{symbol}.json").exists():
                raise ValueError(f"{symbol} has both replay and unavailable reason")
    return entries


def positive(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _day(value: str) -> str:
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"invalid date {value}")
    return value


def _anchor(history: Row, series: Row) -> None:
    stamp = _day(series["asOf"])
    close = next((b["c"] for b in history["daily"]["bars"] if b["d"] == stamp), 0)
    if (
        history.get("priceBasis") != "rawClose"
        or history.get("priceBasisVerified") is not True
        or not positive(close)
        or not positive(series["anchor"])
        or abs(close / series["anchor"] - 1) > 1e-5
    ):
        raise ValueError(f"unmatched share basis at {stamp}")


def _check_row(row: Row, method: str) -> None:
    sources = ("fund",) if method == "fund" else ("consensus", "filed", "thin")
    if set(row) != {"d", "source", *BANDS} or row["source"] not in sources:
        raise ValueError("invalid replay fields or source")
    levels = [row[key] for key in BANDS]
    if not all(map(positive, levels)) or not all(
        a < b for a, b in zip(levels, levels[1:], strict=False)
    ):
        raise ValueError("invalid replay bands")


def validate(symbol: str, history: Row, series: Row, method: str) -> str:
    """Match decisionChart's close tolerance and UTC interval cutoffs."""
    if symbol != history["symbol"] or symbol != series["symbol"]:
        raise ValueError("symbol mismatch")
    if set(series) != {"symbol", "asOf", "anchor", "weeks", "rows"}:
        raise ValueError("invalid replay fields")
    _anchor(history, series)
    if not isinstance(series["weeks"], list) or not isinstance(series["rows"], list):
        raise ValueError("expected replay arrays")
    previous = ""
    for stamp, close in series["weeks"]:
        if not previous < _day(stamp) <= series["asOf"] or not positive(close):
            raise ValueError("invalid replay weekly close")
        previous = stamp
    today = datetime.now(timezone.utc).date().isoformat()
    cutoff = min([today, *(_day(r["d"]) for r in history["valuationHistory"])])
    previous = ""
    sources = set()
    for row in series["rows"]:
        _check_row(row, method)
        if not previous < _day(row["d"]) <= series["asOf"]:
            raise ValueError("invalid replay dates")
        previous = row["d"]
        if previous < cutoff:
            sources.add(row["source"])
    if not sources:
        raise ValueError(f"no replay rows before chart cutoff {cutoff}")
    return "THIN" if sources == {"thin"} else "READY"
