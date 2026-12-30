"""Parse reviewed monitor definitions independently of the valuation engine."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, NamedTuple

Row = dict[str, Any]


class CashPeriod(NamedTuple):
    cik: int
    start: str
    end: str
    metrics: dict[str, str]


class Watch(NamedTuple):
    predictions: dict[str, str]
    reviews: list[str]
    periods: list[CashPeriod]


def _periods(spec: Row, predictions: dict[str, str]) -> list[CashPeriod]:
    periods = []
    used: set[str] = set()
    cik = spec.get("cik")
    for row in spec.get("cashPeriods", []):
        if not (
            type(cik) is int
            and 0 < cik < 10**10
            and isinstance(row, dict)
            and set(row) == {"start", "end", "metrics"}
            and isinstance(row["metrics"], dict)
            and set(row["metrics"])
            and set(row["metrics"]) <= {"fcf", "ownerFcf"}
        ):
            raise ValueError("Invalid research cash period or issuer")
        start, end = (date.fromisoformat(str(row[key])) for key in ("start", "end"))
        if not (
            str(start) == row["start"]
            and str(end) == row["end"]
            and 350 <= (end - start).days <= 380
        ):
            raise ValueError("Research cash requires an exact full fiscal year")
        for claim in row["metrics"].values():
            if not isinstance(claim, str) or claim not in predictions or claim in used:
                raise ValueError("Unknown or repeated cash claim")
            used.add(claim)
        periods.append(CashPeriod(cik, str(start), str(end), row["metrics"]))
    periods.sort(key=lambda p: p.start)
    if any(a.end >= b.start for a, b in zip(periods, periods[1:], strict=False)):
        raise ValueError("Overlapping research cash periods")
    return periods


def watch_for(cfg: Row) -> Watch:
    spec = cfg.get("model", {}).get("researchMonitor", {"reviews": ["independent underwriting"]})
    if not isinstance(spec, dict) or set(spec) - {"predictions", "reviews", "cashPeriods", "cik"}:
        raise ValueError("Invalid research monitor definition")
    predictions, reviews = spec.get("predictions", {}), spec.get("reviews", [])
    if not (
        isinstance(predictions, dict)
        and isinstance(reviews, list)
        and isinstance(spec.get("cashPeriods", []), list)
        and all(isinstance(key, str) and key.strip() for key in predictions)
    ):
        raise ValueError("Invalid research check list")
    labels = [*predictions.values(), *reviews]
    if (
        not labels
        or any(
            not isinstance(label, str) or not re.fullmatch(r"[\w][\w /().,+-]{0,79}", label)
            for label in labels
        )
        or len(set(labels)) != len(labels)
    ):
        raise ValueError("Missing, unsafe or duplicate public research label")
    return Watch(predictions, reviews, _periods(spec, predictions))
