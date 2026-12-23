"""Compare matched repetitions. Cases inside one workflow share a history."""

from __future__ import annotations

import math
import statistics
from typing import Any

Row = dict[str, Any]
ARMS = ("baseline", "candidate")
FLOORS = {"seconds": 2.0, "cost": 0.01, "minutes": 0.25}
RELATIVE = 0.05


def interval(values: list[float]) -> Row:
    """Distribution-free two-sided 95% interval for the paired population median."""
    ordered = sorted(values)
    n = len(values)
    tail = 0
    bounds = None
    for i in range(n // 2):
        tail += math.comb(n, i)
        if 40 * tail > 2**n:
            break
        bounds = [ordered[i], ordered[-1 - i]]
    return dict(n=n, median=statistics.median(values) if values else None, ci95=bounds)


def _total(rows: list[Row], key: str) -> float | None:
    if any(r[key] is None for r in rows):
        return None
    if any(not math.isfinite(r[key]) or r[key] < 0 for r in rows):
        raise ValueError("Expected nonnegative finite measurements")
    return sum(float(r[key]) for r in rows)


def _pair(before: list[Row], after: list[Row]) -> Row:
    def cases(rows: list[Row]) -> dict[tuple[int, str], bool]:
        result = {(r["phase"], k): v for r in rows for k, v in r["checks"].items()}
        if not result or len(result) != sum(len(r["checks"]) for r in rows):
            raise ValueError("Empty or repeated checks")
        return result

    old, new = cases(before), cases(after)
    if old.keys() != new.keys():
        raise ValueError("Mismatched paired checks")
    delta = {}
    for key, floor in FLOORS.items():
        a, b = _total(before, key), _total(after, key)
        if a is not None and b is not None:
            effect = (b - a) / max(floor, RELATIVE * a)
            delta[key] = (
                math.copysign(1, effect) if math.isclose(abs(effect), 1, rel_tol=1e-12) else effect
            )
    return dict(
        gained=sum(new[k] and not old[k] for k in old),
        lost=sum(old[k] and not new[k] for k in old),
        passed=all(new.values()),
        cases=len(old),
        quality=(sum(new.values()) - sum(old.values())) / len(old),
        **delta,
    )


def summarize(scores: list[Row]) -> Row:
    trials = sorted({r["trial"] for r in scores})
    if not trials or any(r["arm"] not in ARMS for r in scores):
        raise ValueError("Expected paired submissions")
    arms = {a: [r for r in scores if r["arm"] == a] for a in ARMS}
    pairs = [
        _pair(*[[r for r in rows if r["trial"] == i] for rows in arms.values()]) for i in trials
    ]
    totals = {
        a: dict(abandoned=sum(r["abandoned"] for r in rows), **{k: _total(rows, k) for k in FLOORS})
        for a, rows in arms.items()
    }
    effects = {k: interval([p[k] for p in pairs if k in p]) for k in (*FLOORS, "quality")}
    gained = sum(p["gained"] for p in pairs)
    lost = sum(p["lost"] for p in pairs)
    recommendation = decide(effects, totals, lost, all(p["passed"] for p in pairs))
    return dict(
        recommendation=recommendation,
        gained=gained,
        lost=lost,
        tied=sum(p["cases"] for p in pairs) - gained - lost,
        totals=totals,
        effects=effects,
        floors=FLOORS,
        relative=RELATIVE,
    )


def decide(effects: Row, totals: Row, lost: int, passed: bool) -> str:
    if lost or totals["candidate"]["abandoned"] > totals["baseline"]["abandoned"]:
        return "rollback"
    quality = effects["quality"]
    costs = [effects[k] for k in FLOORS]
    if any(r["ci95"] and r["ci95"][0] > 1 for r in costs):
        return "rollback"
    if not passed or totals["candidate"]["abandoned"] or not quality["ci95"]:
        return "hold"
    if any(r["n"] != quality["n"] or r["ci95"][1] > 1 for r in costs):
        return "hold"
    if quality["ci95"][0] > 0 or any(r["ci95"][1] < -1 for r in costs):
        return "review"
    return "hold"
