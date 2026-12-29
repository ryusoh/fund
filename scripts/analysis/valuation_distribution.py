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

from scripts.analysis import valuation_inference as inference
from scripts.analysis import valuation_outcomes as market
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_replay import ROOT, _hash, _scenario_inputs

Clock = Callable[[], datetime]


def _crps(states: list[float], weights: list[float], realized: float) -> float:
    """Continuous ranked probability score in annualized return units. Lower is better."""
    distribution = list(zip(states, weights, strict=True))
    error = math.fsum(p * abs(x - realized) for x, p in distribution)
    spread = math.fsum(p * q * abs(x - y) for x, p in distribution for y, q in distribution)
    return error - spread / 2


def _forecast(cfg: Row, now: datetime) -> tuple[int, Row]:
    stamp, months, point, states = _scenario_inputs(cfg, now)
    if len(states) < 2:
        raise ValueError("Incomplete distribution")
    mass = math.fsum(p for p, _ in states)
    return months, {
        "configDigest": _hash(cfg),
        "quoteAt": stamp.isoformat(),
        "price": cfg["market"]["price"],
        "point": point,
        "stateMean": math.fsum(p * x for p, x in states) / mass,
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
        except (
            KeyError,
            ValueError,
            TypeError,
            AttributeError,
            ArithmeticError,
            FileNotFoundError,
        ) as exc:
            excluded[symbol] = str(exc)
            continue
        groups[months][symbol] = forecast
    return groups, excluded


def _mix(raw: list[float], share: float) -> list[float]:
    return [(1 - share) * p + share / len(raw) for p in raw]


def _support(row: Row) -> Row:
    """Inclusive quantiles of the authored discrete distribution, before Kelly shocks."""
    pairs = sorted((x, p) for x, p in zip(row["states"], row["raw"], strict=True) if p > 0)

    def quantile(q: float) -> float:
        for i, (x, _) in enumerate(pairs):
            if math.fsum(p for _, p in pairs[: i + 1]) >= q - 1e-14:
                return float(x)
        raise ValueError("Missing forecast probability mass")

    low, high = quantile(0.1), quantile(0.9)
    probability = math.fsum(p for x, p in pairs if x < 0)
    depth = math.fsum(-x * p for x, p in pairs if x < 0)
    return dict(
        minimum=pairs[0][0],
        maximum=pairs[-1][0],
        q10=low,
        q90=high,
        intervalMass=math.fsum(p for x, p in pairs if low <= x <= high),
        lossProbability=probability,
        zeroLossSupport=probability == 0,
        conditionalLoss=depth / probability if probability else None,
        expectedLoss=depth,
    )


def _coverage(row: Row, realized: float) -> Row:
    support = _support(row)
    return dict(
        intervalMass=support["intervalMass"],
        covered=int(support["q10"] <= realized <= support["q90"]),
        belowMinimum=int(realized < support["minimum"]),
        aboveMaximum=int(realized > support["maximum"]),
        lossProbability=support["lossProbability"],
        lost=int(realized < 0),
        unexpectedLoss=int(realized < 0 and support["zeroLossSupport"]),
        expectedLoss=support["expectedLoss"],
        realizedLoss=max(0.0, -realized),
    )


def _coverage_history(periods: list[Row]) -> Row:
    measured = [r for r in periods if "coverage" in r]
    return dict(
        windows=len(measured),
        unmeasured=len(periods) - len(measured),
        mean=_mean(measured, "coverage") if measured else None,
    )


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
    result: Row = {
        "annualized": realized,
        "crps": scores,
        "lossBrier": downside,
        "coverage": _coverage(row, realized),
    }
    if "stateMean" in row:
        result["squaredError"] = {k: (row[k] - realized) ** 2 for k in ("point", "stateMean")}
    return result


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


def _compare(rows: Row, results: Row) -> Row:
    if not all(r.get("inference", {}).get("version") == inference.VERSION for r in rows.values()):
        return {}
    families: dict[str, list[int]] = defaultdict(list)
    scores: list[Row] = []
    for name, row in rows.items():
        arms = row["inference"]["arms"]
        y = results[name]["annualized"]
        family = row["inference"]["inputs"]["regime"]["family"]
        if family:
            families[family].append(int(y < 0))
        scores.append(
            dict(
                squaredError={k: (a["point"] - y) ** 2 for k, a in arms.items()},
                crps={k: _crps(a["values"], a["mass"], y) for k, a in arms.items()},
                brier={
                    k: (
                        sum(p for x, p in zip(a["values"], a["mass"], strict=True) if x < 0)
                        - int(y < 0)
                    )
                    ** 2
                    for k, a in arms.items()
                },
            )
        )
    return dict(
        version=inference.VERSION,
        squaredError=_mean(scores, "squaredError"),
        leaveOneOutGain=(
            {
                k: min(
                    statistics.mean(
                        r["crps"]["authored"] - r["crps"][k] for j, r in enumerate(scores) if j != i
                    )
                    for i in range(len(scores))
                )
                for k in inference.ARMS[1:]
            }
            if len(scores) > 1
            else {}
        ),
        families={k: statistics.mean(v) for k, v in families.items()},
        crps=_mean(scores, "crps"),
        brier=_mean(scores, "brier"),
    )


def _attach(directory: Path, state: Path, rows: Row, periods: list[Row], now: datetime) -> None:
    mix = inference.weights(periods)
    panel = None
    for symbol, row in rows.items():
        try:
            cfg = json.loads((directory / f"{symbol}.json").read_text())
            if _hash(cfg) != row["configDigest"]:
                raise ValueError("Changed config")
            if panel is None:
                panel = inference.panel_at(state, now)
            frozen = inference.frozen_claims(state, cfg, now.date())
            info = inference.inputs(directory, frozen, now, panel.get("issuers", {}))
            info["regime"] = inference.regime(cfg, periods)
            info["rmse"] = inference.uncertainty(periods)
            info["panelDigest"] = panel.get("digest")
            row["inference"] = inference.forecast(cfg, info, mix)
        except (KeyError, TypeError, AttributeError, ValueError, ArithmeticError, OSError) as exc:
            row["inferenceExcluded"] = str(exc)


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
        "inference": _compare(group["rows"], results),
        "crps": _mean(items, "crps"),
        "lossBrier": _mean(items, "lossBrier"),
        "coverage": _mean(items, "coverage"),
        "squaredError": (
            _mean(items, "squaredError") if all("squaredError" in r for r in items) else None
        ),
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
        paired = [p for p in periods if p.get("squaredError")]
        summary[str(months)] = {
            "annualizationWindows": len(paired),
            "annualizationMse": _mean(paired, "squaredError") if paired else None,
            "disjoint": len(periods),
            "completed": len(scores),
            "inferenceScores": [p["inference"] for p in periods if p.get("inference")],
            "crps": _mean(periods, "crps"),
            "lossBrier": _mean(periods, "lossBrier"),
            "coverage": _coverage_history(periods),
        }
    excluded: Row = {}
    if not path.exists():
        inputs, excluded = _inputs(directory, now)
        start = market._session(now.date() + timedelta(days=1))
        groups = []
        for months, rows in sorted(inputs.items()):
            periods = [] if months in gaps else _periods(history.get(months, []))
            share = _learn(periods)
            _attach(directory, state, rows, periods, now)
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
            registered[str(group["months"])]["support"] = {
                k: _support(v) for k, v in group["rows"].items()
            }
            registered[str(group["months"])]["inference"] = {
                symbol: (
                    dict(
                        weights=a["weights"],
                        points={k: v["point"] for k, v in a["arms"].items()},
                        bridge=a["inputs"]["bridge"],
                        rmse=a["inputs"].get("rmse", {}),
                        conditionalSize=a["conditionalSize"],
                    )
                    if (a := row.get("inference"))
                    else dict(excluded=row.get("inferenceExcluded", "legacy"))
                )
                for symbol, row in group["rows"].items()
            }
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
