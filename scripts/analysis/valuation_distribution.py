"""Prospective scoring of the discrete annualized return states used by valuation.

Freeze monthly USD forecasts before the next session. Measure adjusted total
returns from that close to the first session on or after the model anniversary.
This tests the registered forecasts as next-session investor expectations.
It excludes trading costs and within-scenario simulation. No live updates.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from scripts.analysis import valuation_outcomes as market
from scripts.analysis.sync_configs import _compute_scenario_metrics
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row, _number
from scripts.analysis.valuation_replay import ROOT, _hash

Clock = Callable[[], datetime]


def _crps(states: list[float], weights: list[float], realized: float) -> float:
    """Continuous ranked probability score in annualized return units. Lower is better."""
    distribution = list(zip(states, weights, strict=True))
    error = math.fsum(p * abs(x - realized) for x, p in distribution)
    spread = math.fsum(p * q * abs(x - y) for x, p in distribution for y, q in distribution)
    return error - spread / 2


def _forecast(cfg: Row, now: datetime) -> tuple[int, Row]:
    quote = cfg["market"]
    stamp = datetime.fromisoformat(quote["marketDataUpdatedAt"])
    if (
        quote.get("currency") != "USD"
        or stamp.utcoffset() is None
        or not now - timedelta(days=7) <= stamp <= now
    ):
        raise ValueError("Missing timely USD quote")
    prefs = cfg["model"]["preferences"]
    overrides = prefs.get("overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("Invalid overrides")
    if overrides.get("price") not in (None, ""):
        raise ValueError("Hypothetical price")
    if overrides.get("epsAsOf") and date.fromisoformat(overrides["epsAsOf"]) > now.date():
        raise ValueError("Future earnings override")
    years = _number(prefs.get("horizon"))
    if not years or years <= 0 or not (12 * years).is_integer():
        raise ValueError("Expected positive whole-month horizon")
    metrics = _compute_scenario_metrics(cfg)
    if metrics is None or len(metrics[2]) < 2:
        raise ValueError("Incomplete distribution")
    _, point, states = metrics
    mass = math.fsum(p for p, _ in states)
    return int(12 * years), {
        "configDigest": _hash(cfg),
        "quoteAt": stamp.isoformat(),
        "price": quote["price"],
        "point": point,
        "states": [v for _, v in states],
        "raw": [p / mass for p, _ in states],
    }


def _inputs(directory: Path, now: datetime) -> tuple[dict[int, Row], Row]:
    groups: dict[int, Row] = defaultdict(dict)
    excluded = {}
    names = [i["symbol"] for i in json.loads((directory / "index.json").read_text())["tickers"]]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate ticker")
    for symbol in sorted(names):
        if symbol == "VT":
            continue
        try:
            cfg = json.loads((directory / f"{symbol}.json").read_text())
            if cfg["symbol"] != symbol:
                raise ValueError("Wrong symbol")
            months, forecast = _forecast(cfg, now)
        except (KeyError, ValueError, TypeError, OverflowError, FileNotFoundError) as exc:
            excluded[symbol] = str(exc)
            continue
        groups[months][symbol] = forecast
    return groups, excluded


def _mix(raw: list[float], share: float) -> list[float]:
    return [(1 - share) * p + share / len(raw) for p in raw]


def _loss(row: Row, realized: float) -> Row:
    raw = row["raw"]
    states = row["states"]
    distributions = {
        "raw": raw,
        "equal": _mix(raw, 1),
        "mid": _mix(raw, 0.5),
        "adaptive": row["adaptive"],
    }
    scores = {key: _crps(states, p, realized) for key, p in distributions.items()}
    scores.update(point=abs(row["point"] - realized), flat=abs(realized))
    downside = {
        key: (sum(p for x, p in zip(states, weights, strict=True) if x < 0) - int(realized < 0))
        ** 2
        for key, weights in distributions.items()
    }
    return {"annualized": realized, "crps": scores, "lossBrier": downside}


def _mean(rows: list[Row], metric: str) -> dict[str, float]:
    return {k: statistics.mean(float(r[metric][k]) for r in rows) for k in rows[0][metric]}


def _learn(periods: list[Row]) -> float:
    """Fit the quadratic score of a mixture with equal mass, shrinking toward the original."""
    # L(t) = L(0) + b*t + a*t². Three frozen loss measurements determine a and b.
    if not periods:
        return 0.0
    loss = _mean(periods, "crps")
    a = 2 * (loss["raw"] + loss["equal"] - 2 * loss["mid"])
    if a <= 1e-14:
        return 0.0
    b = loss["equal"] - loss["raw"] - a
    return min(1.0, max(0.0, -b / (2 * a))) * len(periods) / (4 + len(periods))


def _settle(group: Row, provider: market.Provider) -> Row:
    start, end = (date.fromisoformat(group[k]) for k in ("start", "end"))
    results = {}
    for name, row in group["rows"].items():
        prices = market._read(provider, name, start, end)
        pair = market._pair(prices, start, end)
        if not pair:
            raise ValueError(f"Missing scheduled close for {name}")
        realized = (pair[1] / pair[0]) ** (12 / group["months"]) - 1
        results[name] = {"levels": pair, **_loss(row, realized)}
    items = list(results.values())
    return {
        "start": str(start),
        "end": str(end),
        "months": group["months"],
        "rows": results,
        "crps": _mean(items, "crps"),
        "lossBrier": _mean(items, "lossBrier"),
    }


def _history(
    state: Path, today: date, provider: market.Provider, clock: Clock
) -> tuple[dict[int, list[Row]], Row]:
    settled: dict[int, list[Row]] = defaultdict(list)
    gaps: Row = {}
    for path in sorted((state / "plans").glob("*.json")):
        record = _read(path)
        registered = datetime.fromisoformat(record["snapshot"]["registeredAt"])
        if registered.date() > today or path.stem != registered.strftime("%Y-%m"):
            raise ValueError("Future or misplaced registration")
        for group in record["snapshot"]["groups"]:
            if group["end"] >= str(today):
                continue
            months = group["months"]
            target = state / "scores" / f"{path.stem}-{months}m.json"
            if not target.exists():
                try:
                    result = _settle(group, provider)
                except ValueError as exc:
                    gaps.setdefault(months, {})[path.stem] = str(exc)
                    continue
                stamp = _utc(clock)
                if stamp.date() != today:
                    raise ValueError("UTC day changed during settlement")
                _save(target, {**result, "plan": record["digest"], "observed": stamp.isoformat()})
            score = _read(target)["snapshot"]
            observed = datetime.fromisoformat(score["observed"]).date()
            if (
                score["plan"] != record["digest"]
                or any(score[k] != group[k] for k in ("months", "start", "end"))
                or not group["end"] < str(observed) <= str(today)
            ):
                raise ValueError("Wrong scenario outcome or observation date")
            if observed < today:
                settled[months].append(score)
    return settled, gaps


def _periods(scores: list[Row]) -> list[Row]:
    selected: list[Row] = []
    for score in sorted(scores, key=lambda x: x["end"]):
        if not selected or score["start"] > selected[-1]["end"]:
            selected.append(score)
    return selected


def _utc(clock: Clock) -> datetime:
    stamp = clock()
    if stamp.utcoffset() is None:
        raise ValueError("Timezone-aware clock required")
    return stamp.astimezone(timezone.utc)


def run(
    directory: Path, state: Path, clock: Clock, provider: market.Provider = market.adjusted
) -> Row:
    now = _utc(clock)
    history, gaps = _history(state, now.date(), provider, clock)
    path = state / "plans" / f"{now:%Y-%m}.json"
    summary = {}
    for months, scores in history.items():
        periods = _periods(scores)
        summary[str(months)] = {
            "disjoint": len(periods),
            "completed": len(scores),
            "crps": _mean(periods, "crps"),
            "lossBrier": _mean(periods, "lossBrier"),
        }
    excluded: Row = {}
    if not path.exists():
        inputs, excluded = _inputs(directory, now)
        start = market._session(now.date() + timedelta(days=1))
        groups = []
        for months, rows in sorted(inputs.items()):
            periods = [] if months in gaps else _periods(history.get(months, []))
            share = _learn(periods)
            for row in rows.values():
                row["adaptive"] = _mix(row["raw"], share)
            groups.append(
                {
                    "months": months,
                    "start": str(start),
                    "end": str(market._session(market.anniversary(start, months))),
                    "rows": rows,
                    "equalShare": share,
                    "training": [_hash(s) for s in periods],
                    "suspended": months in gaps,
                }
            )
        stamp = _utc(clock)
        if stamp.date() != now.date():
            raise ValueError("UTC day changed during registration")
        if groups:
            _save(path, {"registeredAt": stamp.isoformat(), "groups": groups, "excluded": excluded})
    registered = {}
    if path.exists():
        saved = _read(path)["snapshot"]
        excluded = saved["excluded"]
        for group in saved["groups"]:
            registered[str(group["months"])] = {
                k: group[k] for k in ("start", "end", "equalShare", "suspended")
            }
            registered[str(group["months"])]["count"] = len(group["rows"])
    report = {
        "researchOnly": True,
        "asOf": now.isoformat(),
        "registered": registered,
        "excluded": excluded,
        "gaps": {str(k): v for k, v in gaps.items()},
        "assessment": summary,
    }
    _save(state / "latest.json", report, replace=True)
    return report


def main() -> None:
    report = run(
        ROOT / "data/analysis",
        ROOT / ".agents/state/valuation_distribution",
        lambda: datetime.now(timezone.utc),
    )
    print(json.dumps(report, indent=2))
    if report["gaps"] or not report["registered"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
