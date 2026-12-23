"""Estimate explicit fees from prior completed trading days, independently by side."""

from __future__ import annotations

import csv
import math
import statistics
from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any

Row = dict[str, Any]
Days = dict[date, list[tuple[float, float] | None]]
SIDES = ("Buy", "Sell")
REQUIRED = {"Trade Date", "Order Type", "Security", "Quantity", "Executed Price"}
MIN_DAYS = 5
WINDOW = 20
MAX_AGE = 90


def _date(value: str) -> date:
    raw = value.strip()
    return datetime.strptime(raw, "%m/%d/%Y" if "/" in raw else "%Y-%m-%d").date()


def _payment(row: Row) -> tuple[float, float] | None:
    try:
        amount = float(row["Quantity"]) * float(row["Executed Price"])
        fee = float(row["Fee"])
    except ValueError:
        return None
    if (
        not row["Security"].strip()
        or not math.isfinite(amount)
        or float(row["Quantity"]) <= 0
        or not 0 <= fee < amount
    ):
        return None
    return amount, fee


def _fills(path: Path, before: date) -> Iterator[tuple[str, date, Row]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        header = reader.fieldnames or []
        if not REQUIRED.issubset(header) or len(header) != len(set(header)):
            raise ValueError("Invalid columns")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Invalid width")
            side = row["Order Type"].strip().title()
            if side not in SIDES:
                continue
            day = _date(row["Trade Date"])
            if day >= before:
                continue
            yield side, day, row


def _read(path: Path, before: date) -> tuple[dict[str, Days], Row]:
    days: dict[str, Days] = {s: {} for s in SIDES}
    counts = {"missingFees": 0, "invalidFills": 0, "recordedFees": 0}
    for side, day, row in _fills(path, before):
        entries = days[side].setdefault(day, [])
        payment = _payment(row) if row.get("Fee", "").strip() else None
        entries.append(payment)
        if payment is not None:
            counts["recordedFees"] += 1
        elif row.get("Fee", "").strip():
            counts["invalidFills"] += 1
        else:
            counts["missingFees"] += 1
    return days, counts


def _rates(days: Days, before: date) -> list[float]:
    """An incomplete side-day interrupts the series, including any valid partial fills."""
    rates: list[float] = []
    for day, entries in sorted(days.items()):
        if (before - day).days > MAX_AGE:
            continue
        if any(item is None for item in entries):
            rates = []
            continue
        notional = math.fsum(item[0] for item in entries if item is not None)
        rates.append(math.fsum(item[1] for item in entries if item is not None) / notional * 10000)
    return rates[-WINDOW:]


def _forecast(rates: list[float]) -> Row:
    errors: dict[str, list[float]] = {"last": [], "median": [], "adaptive": []}
    weight = 0.5
    estimate = None
    for i in range(MIN_DAYS, len(rates) + 1):
        last = rates[i - 1]
        median = statistics.median(rates[:i])
        estimate = weight * last + (1 - weight) * median
        if i == len(rates):
            break
        for key, prediction in (("last", last), ("median", median), ("adaptive", estimate)):
            errors[key].append(abs(rates[i] - prediction))
        # Four neutral observations shrink the paired win rate toward equal weighting.
        wins = sum(
            (a < b) + 0.5 * (a == b) for a, b in zip(errors["last"], errors["median"], strict=True)
        )
        weight = (2 + wins) / (4 + len(errors["last"]))
    return {
        "trainingDays": len(rates),
        "scoredDays": len(errors["last"]),
        "lastWeight": weight,
        "forecastBps": estimate,
        "maeBps": {k: statistics.mean(v) if v else None for k, v in errors.items()},
    }


def estimate(path: Path, before: date) -> Row:
    """Return aggregate statistics only. Missing charges remain unknown."""
    if not path.is_file():
        return {"status": "missing ledger"}
    try:
        days, counts = _read(path, before)
        forecasts = {s: _forecast(_rates(days[s], before)) for s in SIDES}
    except (ValueError, OverflowError, csv.Error, OSError):
        return {"status": "invalid ledger"}
    available = all(side["forecastBps"] is not None for side in forecasts.values())
    return {
        "status": "available" if available else "collecting",
        "before": before.isoformat(),
        **counts,
        **forecasts,
    }
