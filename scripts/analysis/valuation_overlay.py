"""Test the incremental scenario signal on matched analyst-covered portfolios.

One observation is a complete non-overlapping 12-month portfolio, regardless of
the number of names or themes. Only the fixed overlay versus the peer portfolio
after an extra round-trip cost is the primary comparison.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from scripts.analysis.valuation_replay import _rank
from scripts.utils.market_sessions import sessions

Row = dict[str, Any]
VERSION = "scenario-residual-v1"
CHECKS_VERSION = "paired-stress-v1"
MIN_WINDOWS = 5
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
        "review": dict(
            version=CHECKS_VERSION,
            minimumWindows=MIN_WINDOWS,
            minimumNetIncrement=0.0,
            primaryMonths=12,
            extraRoundTrips=1,
            stressRoundTrips=2,
        ),
        "signals": signals,
        "allocation": allocation,
        "excluded": excluded,
        "overlayShare": share,
        "training": [p["planDigest"] for p in training],
    }


def risk_match(
    frozen: Row,
    day: date,
    provider: Callable[[str, date, date], dict[date, float]] | None,
) -> Row:
    """Scale the more volatile frozen arm down to the other's prior daily volatility."""
    weights = frozen["allocation"]
    if not weights or provider is None:
        return {"unavailable": "No matched portfolio or verified return source"}
    # Leave a full session for publication. Risk is estimated before any outcome is collected.
    days = [d.date() for d in sessions(day - timedelta(days=420), day - timedelta(days=1))][-254:-1]
    levels: Row = {}
    changes: Row = {}
    for name in weights:
        try:
            raw = provider(name, days[0], days[-1])
            quotes = [raw[d] for d in days]
            if any(isinstance(x, bool) or not math.isfinite(x) or x <= 0 for x in quotes):
                raise ValueError
        except (ValueError, TypeError, KeyError, OSError):
            return {"unavailable": f"Missing 253 verified adjusted closes for {name}"}
        levels[name] = quotes
        changes[name] = [b / a - 1 for a, b in zip(quotes, quotes[1:], strict=False)]
    volatility = {
        arm: statistics.stdev(
            math.fsum(w[arm] * changes[name][i] for name, w in weights.items()) for i in range(252)
        )
        for arm in ("peer", "overlay")
    }
    target = min(volatility.values())
    if target <= TOL or not all(map(math.isfinite, volatility.values())):
        return {"unavailable": "Degenerate risk estimate"}
    return dict(
        dates=[str(d) for d in days],
        levels=levels,
        dailyVolatility=volatility,
        riskyShare={arm: target / v for arm, v in volatility.items()},
        cashReturn=0.0,
    )


def _omit(weights: Row, realized: Row, removed: set[str], cost: float) -> float | None:
    """Drop the same names from each frozen arm and renormalize without reranking."""
    others = set(weights) - removed
    if not others:
        return None

    def value(arm: str) -> float:
        scale = math.fsum(weights[s][arm] for s in others)
        return math.fsum(weights[s][arm] * realized[s] for s in others) / scale

    return value("overlay") - value("peer") - cost


def _checks(
    frozen: Row, realized: Row, groups: Row, net: Row, cost: float, fees: Row | None
) -> Row:
    allocations = frozen["allocation"]
    comparison = net["overlay"] - net["peer"]
    estimated = None
    if fees and fees["status"] == "available":
        ratio = (1 - fees["Sell"]["forecastBps"] / 10000) / (1 + fees["Buy"]["forecastBps"] / 10000)
        estimated = (1 + net["overlay"] + cost) * ratio**2 - (1 + net["peer"] + cost) * ratio
    shares = frozen.get("riskMatch", {}).get("riskyShare")
    matched = (
        shares["overlay"] * (net["overlay"] - cost) - shares["peer"] * net["peer"]
        if shares
        else None
    )
    return dict(
        version=frozen.get("review", {}).get("version"),
        doubleCost=comparison - 2 * cost,
        riskMatched=matched,
        estimatedFees=estimated,
        withoutTheme={
            k: _omit(allocations, realized, set(names), cost) for k, names in groups.items()
        },
        withoutIssuer={s: _omit(allocations, realized, {s}, cost) for s in allocations},
    )


def score(frozen: Row, realized: Row, cost: float, fees: Row | None = None) -> Row:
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
        "checks": _checks(frozen, realized, groups, net, cost, fees),
        "themes": themes,
        "net": net,
        "excess": {k: v - realized["VT"] for k, v in net.items()},
        "overlayShare": frozen["overlayShare"],
        "stressedIncrement": net["overlay"] - net["peer"] - cost,
    }


def _omissions(rows: list[Row], key: str) -> Row:
    """Keep unaffected dates. Never drop a date made unscorable by the omission."""
    names = {s for r in rows for s in r["checks"][key]}
    output: Row = {}
    for s in sorted(names):
        gains = [r["checks"][key].get(s, r["stressedIncrement"]) for r in rows]
        output[s] = None if None in gains else statistics.mean(gains)
    return output


def _review(training: list[Row], gains: list[float], log_e: float) -> Row:
    complete = [
        p["scenarioOverlay"]
        for p in training
        if p["scenarioOverlay"].get("checks", {}).get("version") == CHECKS_VERSION
    ]
    blockers = []
    if len(complete) < MIN_WINDOWS:
        blockers.append("fewer than five prospectively checked windows")
    if not complete or len(complete) != len(training):
        blockers.append("missing matched coverage or prior checks")
    if not gains or math.fsum(gains) - max(gains) <= TOL:
        blockers.append("no positive gain without best window")
    if log_e < math.log(20):
        blockers.append("conditional sign evidence below 20")
    result: Row = dict(version=CHECKS_VERSION, checkedWindows=len(complete), blockers=blockers)
    for key in ("doubleCost", "riskMatched", "estimatedFees"):
        values = [row["checks"][key] for row in complete]
        result[key] = statistics.mean(values) if values and None not in values else None
        if result[key] is None or result[key] <= TOL:
            blockers.append(f"{key} unavailable or nonpositive")
    for key in ("withoutIssuer", "withoutTheme"):
        results = _omissions(complete, key)
        result[key] = results
        if not results or any(x is None or x <= TOL for x in results.values()):
            blockers.append(f"{key} unavailable or nonpositive")
    return result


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
        "review": _review(training, gains, log_e),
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
