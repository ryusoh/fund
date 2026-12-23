"""Prospective 10th, 50th and 90th percentiles for annual earnings and owner cash.

Freeze a historical reference once. Update only the challenger with verified
outcomes of new interval forecasts. Quantiles are estimates, not guarantees.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

from scripts.analysis import valuation_drivers as drivers
from scripts.analysis import valuation_forward as forward
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_replay import _hash

METRICS = ("eps", "cash")
ARMS = ("reference", "adaptive", "blend")


def _scale(point: Row) -> float:
    # Forecast sales per share stays positive even at zero or negative earnings.
    model = point["adaptive"]
    value = model["revenue"] / model["shares"]
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Invalid forecast scale")
    return float(value)


def _quantiles(panel: dict[str, list[float]]) -> list[float]:
    """Equal mass per issuer, divided among that issuer's available years."""
    points = sorted(
        (value, Fraction(1, len(panel) * len(values)))
        for values in panel.values()
        for value in values
    )
    cumulative = Fraction()
    result: list[float] = []
    for value, mass in points:
        cumulative += mass
        while len(result) < 3 and cumulative >= Fraction((1, 5, 9)[len(result)], 10):
            result.append(value)
    return result


def _fit(panel: dict[str, list[float]], symbol: str) -> list[float]:
    pooled = _quantiles(panel)
    local = panel.get(symbol, [])
    if not local:
        return pooled
    # Eight pooled years of prior weight keep a short issuer history from dominating.
    share = len(local) / (len(local) + 8)
    specific = _quantiles({symbol: local})
    return [p + share * (s - p) for p, s in zip(pooled, specific, strict=True)]


def _reference(root: Path, now: datetime) -> Row | None:
    path = root / "valuation_intervals/reference.json"
    if path.exists():
        existing = _read(path)
        if datetime.fromisoformat(existing["snapshot"]["created"]) > now:
            raise ValueError("Future interval reference")
        return existing
    if any((path.parent / "plans").glob("*.json")):
        raise ValueError("Missing interval reference")
    reports = sorted((root / "valuation_drivers").glob(now.strftime("%Y%m%dT*.json")))
    if not reports:
        return None
    report = json.loads(reports[-1].read_text())
    day = now.date().isoformat()
    if report["asOf"] != day or reports[-1].stem > now.strftime("%Y%m%dT%H%M%S%f"):
        raise ValueError("Invalid filing report date")
    samples: Row = {k: {} for k in METRICS}
    for symbol, item in report["issuers"].items():
        statements = [s for s in item.get("statements", []) if s["filed"] < day]
        for point in drivers.replay(statements)["resolved"]:
            for metric in METRICS:
                errors = point.get(metric + "Errors")
                if errors:
                    value = -errors["adaptive"] / _scale(point)
                    samples[metric].setdefault(symbol, []).append(value)
    if any(len(panel) < 10 for panel in samples.values()):
        return None
    return _save(path, {"created": now.isoformat(), "source": _hash(report), "samples": samples})


def _forecast(
    origin: Row, reference: Row, history: list[Row], unknown: dict[str, set[str]], now: datetime
) -> Row:
    p = origin["snapshot"]
    scale = _scale(p["point"])
    ranges = {}
    shares = {}
    for metric, arms in p["predictions"].items():
        original = reference["snapshot"]["samples"][metric]
        panel = {k: list(v) for k, v in original.items()}
        votes = []
        for record in history:
            score = record["snapshot"]
            if metric in score["metrics"]:
                pair = score["metrics"][metric]
                panel.setdefault(score["symbol"], []).append(pair["residual"])
                votes.append(
                    {
                        "symbol": score["symbol"],
                        metric: {k: pair[k]["wis"] for k in ("adaptive", "reference")},
                    }
                )
        estimates = {"reference": _quantiles(original), "adaptive": _fit(panel, p["symbol"])}
        share = forward._weight(votes, metric, "reference", unknown[metric])
        shares[metric] = share
        estimates["blend"] = [
            a + share * (b - a)
            for a, b in zip(estimates["reference"], estimates["adaptive"], strict=True)
        ]
        ranges[metric] = {
            arm: [arms["adaptive"] + scale * q for q in values] for arm, values in estimates.items()
        }
    return {
        "registeredAt": now.isoformat(),
        "symbol": p["symbol"],
        "origin": origin["digest"],
        "reference": reference["digest"],
        "training": [r["digest"] for r in history],
        "scale": scale,
        "adaptiveShares": shares,
        "boundedIssuers": {k: sorted(v) for k, v in unknown.items()},
        "ranges": ranges,
    }


def _loss(values: list[float], actual: float, scale: float) -> Row:
    low, median, high = values
    width = high - low
    penalty = 10 * max(low - actual, actual - high, 0)
    # Weighted interval score with one central 80% interval and the median.
    wis = (0.5 * abs(median - actual) + 0.1 * (width + penalty)) / 1.5
    return {"covered": low <= actual <= high, "width": width / scale, "wis": wis / scale}


def _settle(plan: Row, outcome: Row, origin: Row, now: datetime) -> Row:
    p = plan["snapshot"]
    row = outcome["snapshot"]
    observed = datetime.fromisoformat(row["observed"])
    if (
        row["origin"] != p["origin"]
        or row["symbol"] != p["symbol"]
        or datetime.fromisoformat(p["registeredAt"]).date() >= observed.date()
        or not math.isfinite(row["splitFactor"])
        or row["splitFactor"] <= 0
        or observed > now
    ):
        raise ValueError("Incompatible filing outcome")
    metrics = {}
    for metric, forecasts in p["ranges"].items():
        if metric not in row["actual"]:
            continue
        actual = row["actual"][metric] * row["splitFactor"]
        center = origin["snapshot"]["predictions"][metric]["adaptive"]
        metrics[metric] = {
            "residual": (actual - center) / p["scale"],
            **{arm: _loss(values, actual, p["scale"]) for arm, values in forecasts.items()},
        }
    return {
        "observed": now.isoformat(),
        "symbol": p["symbol"],
        "plan": plan["digest"],
        "outcome": outcome["digest"],
        "metrics": metrics,
    }


def _wis_bounds(
    candidate: list[float], baseline: list[float], scale: float, actual: float | None
) -> tuple[float, float]:
    """Bound paired score changes over the same realized value for both ranges."""
    # The difference is piecewise linear between quantiles and constant in each tail.
    points = candidate + baseline if actual is None else [actual]
    changes = [_loss(candidate, y, scale)["wis"] - _loss(baseline, y, scale)["wis"] for y in points]
    return min(changes), max(changes)


def _range_evidence(plans: Row, realized: Row, gaps: Row, metric: str) -> Row:
    """Average bounds within each issuer before averaging across registered issuers."""
    groups: dict[str, list[Row]] = defaultdict(list)
    observed = unverified = above = below = 0
    for key, plan in plans.items():
        if metric not in plan["ranges"]:
            continue
        ranges = plan["ranges"][metric]
        blend, reference = ranges["blend"], ranges["reference"]
        actual = realized.get(key, {}).get(metric)
        if actual is None:
            coverage = (0, 1)
            unverified += int(key in gaps)
        else:
            observed += 1
            below += int(actual < blend[0])
            above += int(actual > blend[2])
            covered = int(blend[0] <= actual <= blend[2])
            coverage = (covered, covered)
        # An equal-weight registration already stores the exact rounded quantiles.
        equal = (
            blend
            if plan["adaptiveShares"][metric] == 0.5
            else [a + 0.5 * (b - a) for a, b in zip(reference, ranges["adaptive"], strict=True)]
        )
        groups[plan["symbol"]].append(
            {
                "coverageBounds": coverage,
                "wisVsReference": _wis_bounds(blend, reference, plan["scale"], actual),
                "wisVsEqual": _wis_bounds(blend, equal, plan["scale"], actual),
            }
        )
    count = sum(map(len, groups.values()))
    bounds = {
        name: (
            [
                statistics.mean(
                    statistics.mean(r[name][side] for r in rows) for rows in groups.values()
                )
                for side in (0, 1)
            ]
            if groups
            else None
        )
        for name in ("coverageBounds", "wisVsReference", "wisVsEqual")
    }
    return {
        "registered": count,
        "issuers": len(groups),
        "observed": observed,
        "pending": count - observed - unverified,
        "unverified": unverified,
        "above": above,
        "below": below,
        **bounds,
    }


def _summary(records: list[Row], metric: str) -> Row:
    groups: dict[str, list[Row]] = defaultdict(list)
    for record in records:
        score = record["snapshot"]
        if metric in score["metrics"]:
            groups[score["symbol"]].append(score["metrics"][metric])
    return {
        "issuers": len(groups),
        "count": sum(map(len, groups.values())),
        "means": (
            {
                arm: {
                    key: statistics.mean(
                        statistics.mean(r[arm][key] for r in rows) for rows in groups.values()
                    )
                    for key in ("covered", "width", "wis")
                }
                for arm in ARMS
            }
            if groups
            else {}
        ),
    }


def run(root: Path, now: datetime) -> Row:
    if now.utcoffset() is None:
        raise ValueError("Expected UTC clock")
    now = now.astimezone(timezone.utc)
    state = root / "valuation_intervals"
    annual = root / "valuation_forward"
    ref = _reference(root, now)
    if not ref:
        return {"status": "awaiting current filing panel"}
    origins = forward._origins(annual)
    plans = {path.stem: _read(path) for path in sorted((state / "plans").glob("*.json"))}
    if any(path.stem not in plans for path in (state / "scores").glob("*.json")):
        raise ValueError("Missing interval plan")
    realized = {}
    records = []
    gaps = {}
    unknown: dict[str, set[str]] = {k: set() for k in METRICS}
    for key, plan in plans.items():
        p = plan["snapshot"]
        origin = origins.get(key)
        if not origin or origin["digest"] != p["origin"] or ref["digest"] != p["reference"]:
            raise ValueError("Broken interval source")
        source = annual / "scores" / f"{key}.json"
        score_path = state / "scores" / f"{key}.json"
        if not source.exists():
            if score_path.exists():
                raise ValueError("Missing annual outcome")
            if (
                now.date() - datetime.fromisoformat(origin["snapshot"]["base"]["end"]).date()
            ).days > 561:
                gaps[key] = "overdue"
                for metric in p["ranges"]:
                    unknown[metric].add(p["symbol"])
            continue
        outcome = _read(source)
        if not score_path.exists():
            _save(score_path, _settle(plan, outcome, origin, now))
        record = _read(score_path)
        score = record["snapshot"]
        if score["plan"] != plan["digest"] or score["outcome"] != outcome["digest"]:
            raise ValueError("Broken interval score")
        if datetime.fromisoformat(score["observed"]) > now:
            raise ValueError("Future interval score")
        if p["ranges"].keys() != score["metrics"].keys():
            gaps[key] = "missing metric"
            for metric in p["ranges"].keys() - score["metrics"].keys():
                unknown[metric].add(p["symbol"])
        row = outcome["snapshot"]
        realized[key] = {k: row["actual"][k] * row["splitFactor"] for k in score["metrics"]}
        records.append(record)
    if any(datetime.fromisoformat(p["snapshot"]["registeredAt"]) > now for p in plans.values()):
        raise ValueError("Future interval plan")
    history = [r for r in records if r["snapshot"]["observed"][:10] < now.date().isoformat()]
    skipped = []
    for key, origin in origins.items():
        issued = datetime.fromisoformat(origin["snapshot"]["registeredAt"])
        path = state / "plans" / f"{key}.json"
        if not path.exists() and issued.date() == now.date() and issued <= now:
            plans[key] = _save(path, _forecast(origin, ref, history, unknown, now))
        elif not path.exists():
            skipped.append(key)
    report = {
        "unregistered": sorted(skipped),
        "asOf": now.isoformat(),
        "status": "tracking",
        "livePromotion": False,
        "registered": len(plans),
        "rangeEvidence": {
            metric: _range_evidence(
                {k: r["snapshot"] for k, r in plans.items()}, realized, gaps, metric
            )
            for metric in METRICS
        },
        "gaps": gaps,
        "boundedIssuers": {k: sorted(v) for k, v in unknown.items()},
        "referenceIssuers": {k: len(v) for k, v in ref["snapshot"]["samples"].items()},
        "results": {metric: _summary(records, metric) for metric in METRICS},
    }
    _save(state / "latest.json", report, replace=True)
    return report


if __name__ == "__main__":
    print(run(Path(__file__).resolve().parents[2] / ".agents/state", datetime.now(timezone.utc)))
