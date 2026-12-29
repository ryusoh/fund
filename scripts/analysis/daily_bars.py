"""Completed regular-session USD bars shared by the decision chart and paper timing."""

from __future__ import annotations

import logging
import math
import statistics
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from scripts.analysis.valuation_freshness import NY
from scripts.analysis.valuation_outcomes import _session

DAY = timedelta(days=1)
Row = dict[str, Any]


def _hours(day: date) -> Row:
    # Scheduled US equity half days. A holiday itself is never a session.
    thanksgiving_friday = day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29
    early = thanksgiving_friday or (day.month, day.day) in {(7, 3), (12, 24)}
    return {
        "openAt": datetime.combine(day, time(9, 30), NY).isoformat(),
        "closeAt": datetime.combine(day, time(13 if early else 16), NY).isoformat(),
    }


def _bar(day: date, quote: Any) -> Row:
    values = [float(quote[name]) for name in ("Open", "High", "Low", "Close")]
    if not all(math.isfinite(n) and n > 0 for n in values):
        raise ValueError("Invalid OHLC price")
    o, h, low, c = (round(n, 4) for n in values)
    if not 0 < low <= min(o, c) <= max(o, c) <= h:
        raise ValueError("Inconsistent OHLC range")
    return {"d": str(day), "o": o, "h": h, "l": low, "c": c}


def capture(ticker: Any, symbol: str, now: datetime) -> Row:
    """Exclude today's provisional bar through 17:00 ET, including on short days."""
    ny = now.astimezone(NY)
    end = ny.date() + (DAY if ny.hour >= 17 else timedelta())
    frame = ticker.history(
        start=(end - 840 * DAY).isoformat(),
        end=end.isoformat(),
        interval="1d",
        auto_adjust=False,
        actions=False,
        timeout=15,
    )
    info = ticker.history_metadata
    if (info.get("symbol"), info.get("currency"), info.get("exchangeTimezoneName")) != (
        symbol,
        "USD",
        "America/New_York",
    ):
        raise ValueError("Unexpected daily series")
    bars = []
    expected = None
    for stamp, quote in frame.iterrows():
        day = stamp.date()
        if day >= end or day != (expected or _session(day)):
            raise ValueError("Noncontiguous daily bars")
        expected = _session(day + DAY)
        bar = _bar(day, quote)
        if expected.isocalendar()[:2] != day.isocalendar()[:2]:
            bar["weekEnd"] = True
        bars.append(bar)
    if expected != _session(end):
        raise ValueError("Missing latest completed session")
    return {"bars": bars, **_hours(expected)}


def attach(history: Row, factory: Any) -> None:
    # A failed optional feed must leave the weekly chart and valuation publication usable.
    try:
        history["daily"] = capture(
            factory(history["symbol"]), history["symbol"], datetime.now(timezone.utc)
        )
    except Exception as exc:
        logging.warning(
            "No verified daily history for %s (%s)", history["symbol"], type(exc).__name__
        )


def completed_closes(history: Row, symbol: str, as_of: date) -> dict[date, float]:
    """Use only dated daily USD closes from this symbol's completed session feed."""
    daily = history.get("daily")
    if history.get("symbol", symbol) != symbol or not isinstance(daily, dict):
        return {}
    bars = daily.get("bars")
    if not isinstance(bars, list):
        return {}
    closes: dict[date, float] = {}
    for bar in bars:
        if not isinstance(bar, dict):
            continue
        try:
            day = date.fromisoformat(str(bar.get("d")))
        except ValueError:
            continue
        if day > as_of or day.year < 2022 or _session(day) != day:
            continue
        if day in closes:
            return {}
        value = bar.get("c")
        if (
            isinstance(value, (float, int))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
        ):
            closes[day] = float(value)
    return closes


def journal_window(closes: dict[date, float], decision: date, as_of: date) -> Row:
    """A date-only decision can first use the next scheduled session's close."""
    if decision.year < 2022 or decision >= as_of:
        return {"status": "outside_calendar" if decision.year < 2022 else "pending"}
    start = _session(decision + DAY)
    if start > as_of:
        return {"status": "pending"}
    if start not in closes:
        return {"status": "missing_entry"}
    latest = max(day for day in closes if day <= as_of)
    if latest <= start:
        return {"status": "pending"}
    base = closes[start]
    result: Row = {
        "status": "scored",
        "entryPriceDate": str(start),
        "entryClose": base,
        "latestPriceDate": str(latest),
        "latestClose": closes[latest],
        "forwardReturn": round(closes[latest] / base - 1.0, 4),
    }
    for key, days in (("return13w", 91), ("return26w", 182), ("return365d", 365)):
        end = _session(start + timedelta(days=days))
        result[key + "Date"] = str(end)
        close = closes.get(end) if end <= as_of else None
        result[key + "Close"] = close
        result[key] = round(close / base - 1.0, 4) if close is not None else None
        result[key + "Status"] = (
            "pending" if end > as_of else "scored" if end in closes else "missing_close"
        )
    return result


def _indicators(closes: list[float]) -> Row:
    """Wilder 14, Bollinger 20 and the chart's strict four-bar price flip."""
    gain = loss = 0.0
    count = 0
    prior = 0
    for i in range(1, len(closes)):
        change = closes[i] - closes[i - 1]
        gain += (max(change, 0.0) - gain) / min(i, 14)
        loss += (max(-change, 0.0) - loss) / min(i, 14)
        if i >= 4:
            direction = int(closes[i] > closes[i - 4]) - int(closes[i] < closes[i - 4])
            count = (
                direction
                if direction * prior < 0
                else (count + direction if direction * count > 0 else 0)
            )
            prior = direction
    recent = closes[-20:]
    width = 2 * statistics.pstdev(recent)
    mid = statistics.fmean(recent)
    return {
        "rsi": 100 * gain / (gain + loss) if gain + loss else 50.0,
        "percentB": 0.5 + (recent[-1] - mid) / (2 * width) if width else 0.5,
        "bandwidth": 2 * width / mid,
        "nine": count // 9 if abs(count) == 9 else 0,
    }


def features(history: Row, entry: date) -> Row | None:
    """Only the frozen, verified publication for the immediately preceding session."""
    daily = history.get("daily", {})
    bars = daily.get("bars", [])
    if not bars or daily.get("openAt", "")[:10] != str(entry):
        return None
    last = date.fromisoformat(bars[-1]["d"])
    if _session(last + DAY) != entry:
        return None
    weekly = [bar["c"] for bar in bars if bar.get("weekEnd")]
    if len(weekly) < 20:
        return None
    return {
        "through": str(last),
        "daily": _indicators([bar["c"] for bar in bars]),
        "weekly": _indicators(weekly),
    }
