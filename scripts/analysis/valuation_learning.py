"""Prospective shadow portfolios. Only closed, disjoint periods train later vintages."""

from __future__ import annotations

import math
import statistics as stats
from collections import defaultdict
from datetime import date
from typing import Any

from scripts.analysis import valuation_overlay as overlay
from scripts.analysis import valuation_reversal as reversal
from scripts.analysis.valuation_replay import _rank

Row = dict[str, Any]
FEATURES = ("earnings", "cash", "enterprise", "margin", "growth", "scenario")
PRIMARY = 12
HORIZONS = (3, 6, PRIMARY, 24)
VERSION = "paired-v1"


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _yield(value: Any) -> float | None:
    multiple = _number(value)
    return 1 / multiple if multiple and multiple > 0 else None


def inputs(snapshot: Row) -> tuple[Row, Row]:
    """One class per issuer. Keep rejection reasons and feature availability."""
    rows: Row = {}
    skipped: Row = {}
    for candidate in snapshot["screen"]["candidates"]:
        symbol = candidate["symbol"]
        signal = snapshot["signals"][symbol]
        metrics = candidate["metrics"]
        values = {
            "drawdown": _number(metrics.get("drawdownFrom52wHigh")),
            "earnings": _yield(metrics.get("forwardPE")),
            "cash": _number(metrics.get("fcfYield")),
            "enterprise": _yield(metrics.get("enterpriseToEbitda")),
            "margin": _number(metrics.get("operatingMargins")),
            "growth": _number(metrics.get("revenueGrowth")),
            "scenario": _number(signal["forecast"]),
            "screen": _number(candidate.get("compositeScore")),
        }
        if symbol == "VT" or signal["bucket"] == "REJECT":
            skipped[symbol] = "benchmark or rejected"
        elif not signal["group"] or values["earnings"] is None or values["margin"] is None:
            skipped[symbol] = "missing group, forward yield or margin"
        else:
            rows[symbol] = {"group": signal["group"], "values": values}
    if "GOOG" in rows and "GOOGL" in rows:
        del rows["GOOGL"]
        skipped["GOOGL"] = "second Alphabet share class"
    return rows, skipped


def _ranks(rows: Row, names: list[str], key: str) -> dict[str, float]:
    values = {s: rows[s]["values"][key] for s in names if rows[s]["values"][key] is not None}
    scores = _rank(list(values.values()))
    return {s: 2 * r - 1 for s, r in zip(values, scores, strict=True)}


def disjoint(history: list[Row], before: date, months: int = PRIMARY) -> list[Row]:
    """Choose the earliest completed window then purge overlapping observations."""
    periods = []
    last = ""
    for row in sorted(history, key=lambda r: r["end"]):
        if (
            row["version"] == VERSION
            and row["months"] == months
            and last < row["start"] < row["end"] < before.isoformat()
            and row["observed"] < before.isoformat()
        ):
            periods.append(row)
            last = row["end"]
    return periods


def learn(periods: list[Row]) -> dict[str, float]:
    """Bound each tilt using reliability-shrunk cross-sectional rank correlation."""
    weights = {}
    for feature in FEATURES:
        samples = [r["ic"][feature] for r in periods if r["ic"][feature] is not None]
        weights[feature] = 1 + sum(samples) / (len(samples) + 4)
    return {k: v / sum(weights.values()) for k, v in weights.items()}


def plan(snapshot: Row, history: list[Row], cost_bps: float) -> Row:
    """Precommit a static control and a bounded adaptive allocation on identical names."""
    if not math.isfinite(cost_bps) or not 0 <= cost_bps < 10000:
        raise ValueError("Invalid round-trip cost")
    before = date.fromisoformat(snapshot["registeredAt"][:10])
    periods = disjoint(history, before)
    weights = learn(periods)
    rows, skipped = inputs(snapshot)
    groups: dict[str, list[str]] = defaultdict(list)
    for name, row in sorted(rows.items()):
        groups[row["group"]].append(name)
    for names in groups.values():
        if len(names) < 3:
            for s in names:
                skipped[s] = "fewer than three peers"
                del rows[s]
            continue
        ranks = {k: _ranks(rows, names, k) for k in (*FEATURES, "screen")}
        for s in names:
            scores = {k: col.get(s, 0.0) for k, col in ranks.items()}
            scores["static"] = stats.mean(scores[k] for k in FEATURES)
            scores["adaptive"] = sum(weights[k] * scores[k] for k in FEATURES)
            scores["equal"] = 0.0
            rows[s]["scores"] = scores
    for row in rows.values():
        # Centered ranks sum to zero within each group, even with missing values.
        row["allocation"] = {k: (1 + v) / len(rows) for k, v in row["scores"].items()}
    for key in (*FEATURES, "screen", "static", "adaptive", "equal"):
        sleeve = [r["allocation"][key] for r in rows.values()]
        if sleeve and (min(sleeve) < 0 or not math.isclose(math.fsum(sleeve), 1.0)):
            raise ValueError("Invalid portfolio weights")
    return {
        "version": VERSION,
        "scenarioOverlay": overlay.freeze(rows, overlay.periods(history, before, VERSION, PRIMARY)),
        "reversal": reversal.freeze(rows, disjoint(reversal.eligible(history), before)),
        "registeredAt": snapshot["registeredAt"],
        "training": [r["planDigest"] for r in periods],
        "weights": weights,
        "rows": rows,
        "excluded": skipped,
        "roundTripBps": cost_bps,
        "coverage": {k: sum(r["values"][k] is not None for r in rows.values()) for k in FEATURES},
    }


def _ic(rows: Row, realized: Row, key: str) -> float | None:
    # Demean return ranks within the same peer groups used to build the signal.
    groups: dict[str, list[str]] = defaultdict(list)
    for symbol, row in rows.items():
        if row["values"].get(key, 0) is not None:
            groups[row["group"]].append(symbol)
    x: list[float] = []
    y: list[float] = []
    for names in groups.values():
        if len(names) >= 3:
            x.extend(rows[s]["scores"][key] for s in names)
            y.extend(2 * r - 1 for r in _rank([realized[s] for s in names]))
    if len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return stats.correlation(x, y)


def evaluate(frozen: Row, realized: Row) -> Row:
    rows = frozen["rows"]
    if not rows or set(realized) != set(rows) | {"VT"}:
        raise ValueError("Need exact paired universe and VT")
    if any(_number(v) is None or v < -1 for v in realized.values()):
        raise ValueError("Invalid total return")
    cost = frozen["roundTripBps"] / 10000
    portfolios = {}
    for key in next(iter(rows.values()))["allocation"]:
        gross = sum(row["allocation"][key] * realized[s] for s, row in rows.items())
        portfolios[key] = {
            "gross": gross,
            "net": gross - cost,
            "excess": gross - cost - realized["VT"],
            "doubleCostExcess": gross - 2 * cost - realized["VT"],
        }
        fees = frozen.get("fees")
        if fees and fees["status"] == "available":
            buy = fees["Buy"]["forecastBps"] / 10000
            sell = fees["Sell"]["forecastBps"] / 10000
            portfolios[key]["afterEstimatedFees"] = (1 + gross) * (1 - sell) / (1 + buy) - 1
    return {
        "portfolios": portfolios,
        "scenarioOverlay": (
            overlay.score(frozen["scenarioOverlay"], realized, cost, frozen.get("fees"))
            if "scenarioOverlay" in frozen
            else {}
        ),
        "reversal": (
            reversal.score(frozen["reversal"], realized, cost) if "reversal" in frozen else {}
        ),
        "ic": {k: _ic(rows, realized, k) for k in (*FEATURES, "adaptive", "static", "screen")},
        "benchmark": realized["VT"],
    }


def assessment(history: list[Row], before: date) -> Row:
    """Describe out-of-sample performance without authorizing live promotion."""
    periods = disjoint(history, before)
    deltas = {
        k: [r["portfolios"]["adaptive"]["net"] - r["portfolios"][k]["net"] for r in periods]
        for k in ("static", "screen", "equal", "earnings")
    }
    stressed = [r["portfolios"]["adaptive"]["doubleCostExcess"] for r in periods]
    return {
        "primaryMonths": PRIMARY,
        "scenarioOverlay": overlay.summary(overlay.periods(history, before, VERSION, PRIMARY)),
        "reversal": reversal.summary(disjoint(reversal.eligible(history), before)),
        "nonOverlappingWindows": len(periods),
        "meanNetDifference": {k: stats.mean(v) if v else None for k, v in deltas.items()},
        "worstStressedExcess": min(stressed, default=None),
        "status": (
            "collecting"
            if len(periods) < 5
            else (
                "review"
                if min(stats.mean(v) for v in deltas.values()) > 0 and stats.mean(stressed) > 0
                else "retain control"
            )
        ),
        "livePromotion": False,
    }
