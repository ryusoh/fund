"""Register monthly portfolio risk experiments before the entry month.

Each standalone trial buys at the first US equity session close and liquidates
at the next month's first close. The risk target is daily sample variance of
the constant-weight control. Net returns follow buy-and-hold weight drift.
All outputs are private research. No live policy or allocation is updated.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import numpy as np

from scripts.analysis import portfolio_kelly as pk
from scripts.analysis import valuation_outcomes as market
from scripts.analysis import valuation_risk as risk
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row

DAY = timedelta(days=1)
Clock = Callable[[], datetime]


def _utc(clock: Clock) -> datetime:
    stamp = clock()
    if stamp.utcoffset() is None:
        raise ValueError("Expected timezone-aware clock")
    return stamp.astimezone(timezone.utc)


def _universe() -> tuple[list[str], list[float], risk.Caps]:
    configs, prices, holdings = pk.load_analysis_universe()
    marked, _ = pk._mark_universe(configs, prices, holdings)
    current = pk._compute_portfolio_weights(marked, prices, holdings, False)
    names, _, limits, _, _ = pk._select_active_tickers(marked, current, None)
    policy = json.loads((pk.DEFAULT_ANALYSIS_DIR / "risk_policy.json").read_text())
    caps, _ = pk._extract_cluster_caps(policy, names)
    return names, limits, caps


def _sessions(start: date, end: date) -> list[date]:
    days = []
    day = market._session(start)
    while day <= end:
        days.append(day)
        day = market._session(day + DAY)
    return days


def _prices(names: list[str], days: list[date], provider: market.Provider) -> np.ndarray:
    series = {}
    for name in sorted(set(names) | {"VT"}):
        quotes = market._read(provider, name, days[0], days[-1])
        if any(not math.isfinite(quotes.get(d, math.nan)) or quotes[d] <= 0 for d in days):
            raise ValueError(f"Incomplete adjusted closes for {name}")
        series[name] = quotes
    return np.array([[series[s][d] for s in names] for d in days])


def _learn(history: list[Row]) -> float:
    """Minimize squared variance errors scaled by prior forecasts, shrunk toward 50/50."""
    numerator, denominator = 0.0, 4.0
    for score in history:
        fast, slow = score["predicted"]["fast"], score["predicted"]["slow"]
        middle = (fast + slow) / 2
        scale = max(middle, 1e-15)
        delta = (fast - slow) / scale
        numerator += delta * (score["realized"] - middle) / scale
        denominator += delta**2
    return min(0.9, max(0.1, 0.5 + numerator / denominator))


def _plan(
    today: date, month: date, bps: float, history: list[Row], provider: market.Provider
) -> Row:
    names, limits, caps = _universe()
    upper = np.array(limits)
    if len(names) < 2 or not np.isfinite(upper).all() or upper.min() < 0 or upper.sum() < 1:
        raise ValueError("Insufficient risk universe or caps")
    control = pk.project_constrained_simplex(np.full(len(names), 1 / len(names)), upper, caps)
    risk._check(control, upper, caps)
    # Allow one complete session for adjusted prices to be published across listings.
    days = _sessions(today - timedelta(days=600), today - DAY)[-380:-1]
    levels = _prices(names, days, provider)
    covs = risk.forecast(levels[1:] / levels[:-1] - 1)
    share = _learn(history)
    covs["learned"] = share * covs["fast"] + (1 - share) * covs["slow"]
    targets = {"control": control.tolist()}
    predicted = {}
    for model in ("fast", "slow", "adaptive", "learned"):
        weights = risk.allocate(covs[model], control, upper, caps)
        risk._check(weights, upper, caps)
        targets[model] = weights.tolist()
        predicted[model] = float(control @ covs[model] @ control)
    return {
        "names": names,
        "limits": limits,
        "clusters": caps,
        "historyDates": [str(d) for d in days],
        "historyLevels": levels.tolist(),
        "sessions": [
            str(d) for d in _sessions(month, market._session(market.anniversary(month, 1)))
        ],
        "oneWayBps": bps,
        "targets": targets,
        "predicted": predicted,
        "adaptiveFastShare": covs["fastShare"],
        "learnedFastShare": share,
        "trainingPlans": [s["planDigest"] for s in history],
    }


def _score(record: Row, provider: market.Provider) -> Row:
    plan = record["snapshot"]
    days = [date.fromisoformat(d) for d in plan["sessions"]]
    levels = _prices(plan["names"], days, provider)
    realized = float(np.var((levels[1:] / levels[:-1] - 1) @ plan["targets"]["control"], ddof=1))
    arms = {}
    rate = plan["oneWayBps"] / 10000
    for model, weights in plan["targets"].items():
        nav = (levels / levels[0]) @ weights
        arms[model] = {
            "netReturn": float(nav[-1] * (1 - rate) / (1 + rate) - 1),
            "doubleCostReturn": float(nav[-1] * (1 - 2 * rate) / (1 + 2 * rate) - 1),
            "grossDailyVolatility": float(np.std(nav[1:] / nav[:-1] - 1, ddof=1)),
            "grossMaxDrawdown": float(np.min(nav / np.maximum.accumulate(nav) - 1)),
        }
    scale = max((plan["predicted"]["fast"] + plan["predicted"]["slow"]) / 2, 1e-15)
    return {
        "scaledSquaredError": {
            k: ((v - realized) / scale) ** 2 for k, v in plan["predicted"].items()
        },
        "planDigest": record["digest"],
        "levels": levels.tolist(),
        "predicted": plan["predicted"],
        "realized": realized,
        "absoluteError": {k: abs(v - realized) for k, v in plan["predicted"].items()},
        "arms": arms,
    }


def _history(
    state: Path, now: datetime, clock: Clock, provider: market.Provider
) -> tuple[list[Row], Row]:
    history = []
    gaps = {}
    for path in sorted((state / "plans").glob("*.json")):
        record = _read(path)
        plan = record["snapshot"]
        end = date.fromisoformat(plan["sessions"][-1])
        if end >= now.date():
            continue
        result = state / "scores" / path.name
        if not result.exists():
            try:
                score = _score(record, provider)
            except ValueError as exc:
                gaps[path.stem] = str(exc)
                continue
            stamp = _utc(clock)
            if stamp.date() != now.date():
                raise ValueError("UTC day changed during settlement")
            score["observed"] = stamp.isoformat()
            _save(result, score)
        score = _read(result)["snapshot"]
        if score["planDigest"] != record["digest"]:
            raise ValueError("Outcome linked to wrong portfolio")
        observed = datetime.fromisoformat(score["observed"]).date()
        if observed <= end or observed > now.date():
            raise ValueError("Invalid outcome observation date")
        if observed < now.date():
            history.append(score)
    return history, gaps


def run(state: Path, bps: float, clock: Clock, provider: market.Provider = market.adjusted) -> Row:
    if not 0 <= bps <= 500:
        raise ValueError("Invalid one-way cost")
    now = _utc(clock)
    today = now.date()
    month = market.anniversary(today.replace(day=1), 1)
    history, gaps = _history(state, now, clock, provider)
    path = state / "plans" / f"{month:%Y-%m}.json"
    report: Row = {
        "researchOnly": True,
        "asOf": now.isoformat(),
        "gaps": gaps,
        "priorScores": len(history),
        "nextMonth": str(month)[:7],
    }
    if not path.exists() and (month - today).days <= 10:
        plan = _plan(today, month, bps, [] if gaps else history, provider)
        stamp = _utc(clock)
        if stamp.date() != today:
            raise ValueError("UTC day changed during registration")
        plan["registeredAt"] = stamp.isoformat()
        _save(path, plan)
    if path.exists():
        saved = _read(path)["snapshot"]
        report["registration"] = {
            k: saved[k]
            for k in (
                "registeredAt",
                "learnedFastShare",
                "adaptiveFastShare",
                "oneWayBps",
                "trainingPlans",
            )
        }
    if history:
        report["meanScaledSquaredError"] = {
            k: sum(s["scaledSquaredError"][k] for s in history) / len(history)
            for k in history[0]["scaledSquaredError"]
        }
        report["meanAbsoluteError"] = {
            k: sum(s["absoluteError"][k] for s in history) / len(history)
            for k in history[0]["absoluteError"]
        }
        report["meanNetReturn"] = {
            k: sum(s["arms"][k]["netReturn"] for s in history) / len(history)
            for k in history[0]["arms"]
        }
        report["meanDoubleCostReturn"] = {
            k: sum(s["arms"][k]["doubleCostReturn"] for s in history) / len(history)
            for k in history[0]["arms"]
        }
    _save(state / "latest.json", report, replace=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--one-way-bps", type=float, required=True)
    args = parser.parse_args()
    state = pk.ROOT / ".agents/state/valuation_risk_forward"
    report = run(state, args.one_way_bps, lambda: datetime.now(timezone.utc))
    print(json.dumps(report, indent=2))
    if report["gaps"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
