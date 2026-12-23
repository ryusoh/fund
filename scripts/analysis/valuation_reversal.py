"""Matched valuation and drawdown portfolios inside prospective monthly plans."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from typing import Any

from scripts.analysis.valuation_replay import _rank

Row = dict[str, Any]
VERSION = "value-drawdown-v1"
YIELDS = ("earnings", "enterprise", "cash")


def eligible(history: list[Row]) -> list[Row]:
    return [p for p in history if p.get("reversal", {}).get("version") == VERSION]


def _share(periods: list[Row]) -> float:
    # One vote per disjoint year, with four neutral prior years.
    votes = []
    for period in periods:
        net = period["reversal"]["net"]
        delta = net["value"] - net["drawdown"]
        votes.append(0.5 if abs(delta) < 1e-12 else float(delta > 0))
    return (2 + sum(votes)) / (4 + len(votes))


def _center(values: list[float]) -> list[float]:
    return [2 * rank - 1 for rank in _rank(values)]


def _tilts(values: list[Row], share: float) -> Row:
    ranks = [_center([row[key] for row in values]) for key in YIELDS]
    value = [statistics.mean(cols) for cols in zip(*ranks, strict=True)]
    draw = _center([-row["drawdown"] for row in values])
    # Match absolute active weight within each group without levering either arm.
    a, b = math.fsum(map(abs, value)), math.fsum(map(abs, draw))
    if min(a, b) < 1e-12:
        return {}
    value = [v * min(a, b) / a for v in value]
    draw = [d * min(a, b) / b for d in draw]
    pairs = list(zip(value, draw, strict=True))
    slope = math.fsum(v * d for v, d in pairs) / math.fsum(d * d for d in draw)
    residual = [v - slope * d for v, d in pairs]
    scale = max(1.0, max(map(abs, residual)))
    return {
        "equal": [0.0] * len(values),
        "value": value,
        "drawdown": draw,
        "neutral": [r / scale for r in residual],
        "half": [(v + d) / 2 for v, d in pairs],
        "learned": [share * v + (1 - share) * d for v, d in pairs],
    }


def freeze(rows: Row, periods: list[Row]) -> Row:
    groups: dict[str, list[str]] = defaultdict(list)
    excluded = {}
    for symbol, row in sorted(rows.items()):
        values = row["values"]
        dd = values.get("drawdown")
        if any(values[k] is None for k in YIELDS):
            excluded[symbol] = "incomplete yields"
        elif dd is None or not -1 <= dd <= 0:
            excluded[symbol] = "invalid drawdown"
        else:
            groups[row["group"]].append(symbol)
    share = _share(periods)
    tilts = {}
    for names in groups.values():
        data = [rows[s]["values"] for s in names]
        columns = _tilts(data, share) if len(names) >= 3 else {}
        if not columns:
            excluded.update(dict.fromkeys(names, "insufficient peers or dispersion"))
            continue
        for i, symbol in enumerate(names):
            tilts[symbol] = {k: v[i] for k, v in columns.items()}
    return {
        "version": VERSION,
        "valueShare": share,
        "training": [p["planDigest"] for p in periods],
        "excluded": excluded,
        "allocation": {
            s: {k: (1 + tilt) / len(tilts) for k, tilt in weights.items()}
            for s, weights in tilts.items()
        },
    }


def score(plan: Row, realized: Row, cost: float) -> Row:
    weights = plan["allocation"]
    if not weights:
        return {}
    gross = {
        k: math.fsum(row[k] * realized[s] for s, row in weights.items())
        for k in next(iter(weights.values()))
    }
    return {
        "version": plan["version"],
        "size": len(weights),
        "valueShare": plan["valueShare"],
        "net": {k: v - cost for k, v in gross.items()},
    }


def summary(periods: list[Row]) -> Row:
    net = [p["reversal"]["net"] for p in periods]
    pairs = (("value", "drawdown"), ("neutral", "equal"), ("learned", "half"))
    return {
        "nonOverlappingWindows": len(net),
        "meanNetDifference": {
            f"{a}-{b}": statistics.mean(row[a] - row[b] for row in net) if net else None
            for a, b in pairs
        },
    }
