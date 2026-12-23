"""Test the incremental scenario signal on matched analyst-covered portfolios.

One observation is a complete non-overlapping 12-month portfolio, regardless of
the number of names or themes. Only the fixed overlay versus the peer portfolio
after an extra round-trip cost is the primary comparison.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import date
from typing import Any

from scripts.analysis.valuation_replay import _rank

Row = dict[str, Any]
VERSION = "scenario-residual-v1"
INPUTS = ("earnings", "cash", "margin")
ARMS = ("equal", "peer", "scenario", "overlay", "learned")
TOL = 1e-12


def periods(history: list[Row], before: date, version: str, months: int) -> list[Row]:
    """Choose dates before checking availability. A late result blocks the suffix."""
    selected = []
    last = ""
    cutoff = before.isoformat()
    for row in sorted(history, key=lambda r: r["end"]):
        if (
            row["version"] != version
            or row["months"] != months
            or row.get("scenarioOverlay", {}).get("version") != VERSION
            or not last < row["start"] < row["end"] < cutoff
        ):
            continue
        if not row["end"] < row["observed"] < cutoff:
            break
        selected.append(row)
        last = row["end"]
    return selected


def _center(values: list[float]) -> list[float]:
    return [2 * x - 1 for x in _rank(values)]


def _residual(signal: list[float], peer: list[float]) -> list[float]:
    norm = math.fsum(x * x for x in peer)
    slope = (
        math.fsum(a * b for a, b in zip(signal, peer, strict=True)) / norm if norm > TOL else 0.0
    )
    return [y - slope * x for y, x in zip(signal, peer, strict=True)]


def _advantages(training: list[Row]) -> list[float]:
    return [p["scenarioOverlay"]["stressedIncrement"] for p in training]


def _sign(x: float) -> int:
    return int(x > TOL) - int(x < -TOL)


def _share(training: list[Row]) -> float:
    gains = _advantages(training)
    if len(gains) < 2 or math.fsum(gains) - max(gains) <= TOL:
        return 0.0
    return max(0, sum(map(_sign, gains))) / (len(gains) + 4)


def freeze(rows: Row, training: list[Row]) -> Row:
    groups: dict[str, list[str]] = defaultdict(list)
    excluded = {}
    for symbol, row in sorted(rows.items()):
        values = row["values"]
        if values["scenario"] is None:
            excluded[symbol] = "no scenario"
        elif any(values[k] is None for k in INPUTS):
            excluded[symbol] = "missing peer input"
        else:
            groups[row["group"]].append(symbol)
    share = _share(training)
    signals: Row = {}
    for group, names in groups.items():
        if len(names) < 3:
            excluded.update(dict.fromkeys(names, "insufficient covered peers"))
            continue
        ranks = {k: _center([rows[s]["values"][k] for s in names]) for k in (*INPUTS, "scenario")}
        # Centered midranks are integer multiples of 1/n. Sum integer scores
        # so permutations of tied component ranks remain tied.
        peer = _center(
            [sum(round(ranks[k][i] * len(names)) for k in INPUTS) for i in range(len(names))]
        )
        residual = _residual(ranks["scenario"], peer)
        if max(map(abs, residual)) <= TOL:
            excluded.update(dict.fromkeys(names, "no incremental dispersion"))
            continue
        scale = max(1.0, max(map(abs, residual)))
        for i, s in enumerate(names):
            signals[s] = {
                "theme": group,
                "peer": peer[i],
                "scenario": ranks["scenario"][i],
                "increment": residual[i] / scale,
            }
    allocation = {}
    for s, item in signals.items():
        base = item["peer"] / 2
        tilt = item["increment"] / 2
        tilts = {
            "equal": 0.0,
            "peer": base,
            "scenario": item["scenario"] / 2,
            "overlay": base + tilt,
            "learned": base + share * tilt,
        }
        allocation[s] = {arm: (1 + x) / len(signals) for arm, x in tilts.items()}
    for arm in ARMS:
        weights = [v[arm] for v in allocation.values()]
        if weights and (min(weights) < 0 or not math.isclose(math.fsum(weights), 1.0)):
            raise ValueError("Invalid scenario allocation")
    return {
        "version": VERSION,
        "signals": signals,
        "allocation": allocation,
        "excluded": excluded,
        "overlayShare": share,
        "training": [p["planDigest"] for p in training],
    }


def score(frozen: Row, realized: Row, cost: float) -> Row:
    weights = frozen["allocation"]
    if not weights:
        return {}
    if frozen["version"] != VERSION or set(weights) != set(frozen["signals"]):
        raise ValueError("Invalid scenario comparison")
    net = {k: math.fsum(w[k] * realized[s] for s, w in weights.items()) - cost for k in ARMS}
    groups: dict[str, list[str]] = defaultdict(list)
    for symbol, row in frozen["signals"].items():
        groups[row["theme"]].append(symbol)
    themes = {}
    for group, names in groups.items():
        x = [frozen["signals"][s]["increment"] for s in names]
        peer = [frozen["signals"][s]["peer"] for s in names]
        y = _residual(_center([realized[s] for s in names]), peer)
        themes[group] = {
            "count": len(names),
            "partialRankIC": statistics.correlation(x, y) if max(map(abs, y)) > TOL else None,
            "contribution": math.fsum(
                (weights[s]["overlay"] - weights[s]["peer"]) * realized[s] for s in names
            ),
        }
    return {
        "version": VERSION,
        "size": len(weights),
        "themes": themes,
        "net": net,
        "excess": {k: v - realized["VT"] for k, v in net.items()},
        "overlayShare": frozen["overlayShare"],
        "stressedIncrement": net["overlay"] - net["peer"] - cost,
    }


def summary(training: list[Row]) -> Row:
    gains = _advantages(training)
    signs = list(map(_sign, gains))
    # Under E[sign | prior information] <= 0, each fixed stake has conditional
    # expected multiplier <= 1. Mix the products, never select a winning stake.
    logs = [math.fsum(math.log1p(stake * s) for s in signs) for stake in (0.25, 0.5, 0.75)]
    peak = max(logs)
    log_e = peak + math.log(statistics.mean(math.exp(x - peak) for x in logs))
    net = [p["scenarioOverlay"]["net"] for p in training]
    return {
        "version": VERSION,
        "primary": "overlay minus peer less one extra round trip",
        "nonOverlappingWindows": len(gains),
        "nextOverlayShare": _share(training),
        "meanNetDifferenceVsPeer": {
            k: statistics.mean(r[k] - r["peer"] for r in net) if net else None
            for k in ARMS
            if k != "peer"
        },
        "meanStressedIncrement": statistics.mean(gains) if gains else None,
        "meanWithoutBest": (
            (math.fsum(gains) - max(gains)) / (len(gains) - 1) if len(gains) > 1 else None
        ),
        "wins": signs.count(1),
        "losses": signs.count(-1),
        "ties": signs.count(0),
        "conditionalSignLogE": log_e,
        "windows": [
            {k: r[k] for k in ("start", "end", "planDigest", "scenarioOverlay")} for r in training
        ],
        "livePromotion": False,
    }
