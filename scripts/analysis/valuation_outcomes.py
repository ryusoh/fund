"""Collect paired USD total-return observations for frozen valuation experiments."""

from __future__ import annotations

import calendar
import math
from datetime import date, timedelta
from typing import Callable

from scripts.analysis.valuation_learning import HORIZONS, Row, evaluate

Provider = Callable[[str, date, date], dict[date, float]]


def adjusted(symbol: str, start: date, through: date) -> dict[date, float]:
    """Use the provider's unfilled daily adjusted series for a USD listing."""
    from scripts.analysis.sync_configs import yf

    ticker = yf.Ticker(symbol)
    frame = ticker.history(
        start=start.isoformat(),
        end=(through + timedelta(days=1)).isoformat(),
        interval="1d",
        auto_adjust=False,
        actions=False,
        raise_errors=True,
        timeout=15,
    )
    info = ticker.history_metadata
    if info.get("currency") != "USD" or info.get("symbol") != symbol:
        raise ValueError("Provider symbol or currency mismatch")
    result: dict[date, float] = {}
    for stamp, value in frame["Adj Close"].items():
        day = stamp.date()
        if day in result or not math.isfinite(value) or value <= 0:
            raise ValueError("Invalid provider observation")
        result[day] = float(value)
    return result


def anniversary(day: date, months: int) -> date:
    year, month = divmod(day.month - 1 + months, 12)
    return date(
        day.year + year, month + 1, min(day.day, calendar.monthrange(day.year + year, month + 1)[1])
    )


def _read(provider: Provider, symbol: str, start: date, end: date) -> dict[date, float]:
    try:
        return provider(symbol, start, end)
    except Exception as exc:
        # A failed download blocks the full cohort, including the failing security.
        raise ValueError(f"Missing verified USD series for {symbol}") from exc


def _session(levels: dict[date, float], target: date, through: date) -> date | None:
    session = min((d for d in levels if target <= d <= through), default=None)
    if (session or through) > target + timedelta(days=7):
        raise ValueError("Gap in VT trading sessions")
    return session


def _pair(levels: dict[date, float], start: date, end: date) -> list[float] | None:
    a, b = levels.get(start), levels.get(end)
    if a is None or b is None or not math.isfinite(a) or not math.isfinite(b) or a <= 0 or b < 0:
        return None
    return [a, b]


def settle(frozen: Row, digest: str, months: int, today: date, provider: Provider) -> Row:
    """Use a completed session strictly after registration and before the UTC run day."""
    if months not in HORIZONS:
        raise ValueError("Unregistered horizon")
    if not frozen["rows"]:
        return {"status": "insufficient peers"}
    earliest = date.fromisoformat(frozen["registeredAt"][:10]) + timedelta(days=1)
    through = today - timedelta(days=1)
    if through < anniversary(earliest, months):
        return {"status": "pending"}
    benchmark = _read(provider, "VT", earliest, through)
    start = _session(benchmark, earliest, through)
    end = _session(benchmark, anniversary(start, months), through) if start else None
    if not start or not end:
        return {"status": "pending"}
    pairs = {"VT": _pair(benchmark, start, end)}
    for symbol in frozen["rows"]:
        pairs[symbol] = _pair(_read(provider, symbol, start, end), start, end)
    missing = sorted(s for s, pair in pairs.items() if pair is None)
    if missing:
        return {"status": "incomplete", "missing": missing}
    realized = {s: pair[1] / pair[0] - 1 for s, pair in pairs.items() if pair is not None}
    return {
        "status": "scored",
        "observed": today.isoformat(),
        "months": months,
        "version": frozen["version"],
        "planDigest": digest,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "levels": pairs,
        **evaluate(frozen, realized),
    }
