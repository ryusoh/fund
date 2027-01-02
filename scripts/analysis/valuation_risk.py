"""Monthly shadow replay of portfolio risk forecasts on today's held universe.

The historical exercise fixes current policy limits throughout and isolates sizing
from stock selection. The historical universe is subject to survivorship bias.
Use --one-way-bps for an assumed all-in cost on each risky dollar bought or
sold. Compare short and long covariance forecasts with an error-weighted mix
on the same capped equal control. The research report includes the next
unresolved covariance forecast and the observations needed to reproduce it.
It does not replay historical recommendations or place orders.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime, timezone
from typing import Any

import numpy as np

from scripts.analysis import portfolio_kelly as pk
from scripts.analysis.sync_configs import yf
from scripts.utils.market_sessions import is_session

Row = dict[str, Any]
Caps = list[tuple[tuple[int, ...], float]]


def _cov(sample: np.ndarray, shrink: float) -> np.ndarray:
    cov = np.cov(sample, rowvar=False)
    estimate: np.ndarray = (1 - shrink) * cov + shrink * np.diag(np.diag(cov))
    return estimate


def forecast(past: np.ndarray) -> Row:
    """Compare short/long risk estimates on six prior disjoint 21-session windows."""
    if len(past) < 378 or past.ndim != 2 or past.shape[1] < 2 or not np.isfinite(past).all():
        raise ValueError("Need 378 complete observations for at least two assets")
    history = past[-378:]
    errors = np.zeros(2)
    for offset in range(252, 378, 21):
        realized = _cov(history[offset : offset + 21], 0)
        for i, (size, shrink) in enumerate(((42, 0.25), (252, 0.1))):
            predicted = _cov(history[offset - size : offset], shrink)
            errors[i] += float(np.linalg.norm(predicted - realized, "fro") ** 2)
    weight = float((errors[1] + 1e-15) / (errors.sum() + 2e-15))
    fast = _cov(history[-42:], 0.25)
    slow = _cov(history[-252:], 0.1)
    return {
        "fast": fast,
        "slow": slow,
        "adaptive": weight * fast + (1 - weight) * slow,
        "fastShare": weight,
    }


def allocate(cov: np.ndarray, anchor: np.ndarray, upper: np.ndarray, caps: Caps) -> np.ndarray:
    """Long-only minimum variance with shrinkage toward the capped equal control."""
    scale = max(float(np.linalg.norm(cov, 2)), 1e-12)
    weights = anchor.copy()
    for _ in range(80):
        update = weights - (cov @ weights / scale + 0.25 * (weights - anchor)) / 1.25
        proposed = pk.project_constrained_simplex(update, upper, caps)
        if np.max(np.abs(weights - proposed)) < 1e-9:
            return proposed
        weights = proposed
    return weights


def _check(weights: np.ndarray, upper: np.ndarray, caps: Caps) -> None:
    if (
        not np.isfinite(weights).all()
        or abs(weights.sum() - 1) > 1e-7
        or weights.min() < -1e-7
        or np.any(weights > upper + 1e-7)
        or any(weights[list(group)].sum() > cap + 1e-7 for group, cap in caps)
    ):
        raise ValueError("No verified fully invested allocation under current caps")


def transition(prior: np.ndarray, target: np.ndarray, rate: float) -> tuple[float, float]:
    """Charge both sells and buys using the target after costs."""
    remaining = 1.0
    for _ in range(40):
        traded = float(np.abs(target * remaining - prior).sum())
        new = 1 - rate * traded
        if abs(new - remaining) < 1e-12:
            return new, traded
        remaining = new
    raise ValueError("Transition did not converge")


def _stats(nav: list[float], traded: list[float], errors: list[float]) -> Row:
    wealth = np.asarray(nav)
    returns = wealth[1:] / wealth[:-1] - 1
    return {
        "netReturn": float(wealth[-1] - 1),
        "annualVolatility": float(np.std(returns, ddof=1) * math.sqrt(252)),
        "maxDrawdown": float(np.min(wealth / np.maximum.accumulate(wealth) - 1)),
        "totalTraded": sum(traded),
        "meanAbsoluteVarianceError": float(np.mean(np.abs(errors))) if errors else None,
    }


def _check_sessions(days: list[str]) -> None:
    if not is_session(date.fromisoformat(days[0])) or not pk._contiguous(days):
        raise ValueError("Session gap or off-session quote in price history")


def replay(days: list[str], levels: np.ndarray, upper: np.ndarray, caps: Caps, bps: float) -> Row:
    """Train through prior close. Rebalance on first session closes, then let weights drift."""
    if not days or len(days) != len(levels) or days != sorted(set(days)) or levels.ndim != 2:
        raise ValueError("Invalid session grid")
    _check_sessions(days)
    if (
        not np.isfinite(levels).all()
        or levels.min() <= 0
        or not math.isfinite(bps)
        or not 0 <= bps <= 1000
    ):
        raise ValueError("Invalid marks or one-way cost")
    n = levels.shape[1]
    if upper.shape != (n,) or not np.isfinite(upper).all() or upper.sum() < 1 or upper.min() < 0:
        raise ValueError("Invalid or insufficient caps")
    control = pk.project_constrained_simplex(np.full(n, 1 / n), upper, caps)
    _check(control, upper, caps)
    starts = [i for i in range(379, len(days)) if days[i][:7] != days[i - 1][:7]]
    if len(starts) < 2:
        raise ValueError("No complete out-of-sample month")
    returns = levels[1:] / levels[:-1] - 1
    models = ("control", "slow", "fast", "adaptive")
    wealth = {k: [1.0] for k in models}
    turnover: dict[str, list[float]] = {k: [] for k in models}
    errors: dict[str, list[float]] = {k: [] for k in models}
    prior = {k: np.zeros(n) for k in models}
    windows = []
    for i, j in zip(starts[:-1], starts[1:], strict=True):
        if j - i < 2:
            raise ValueError("Short realization window")
        covs = forecast(returns[: i - 1])
        window: Row = {
            "asOf": days[i - 1],
            "start": days[i],
            "end": days[j],
            "fastShare": covs["fastShare"],
            "targets": {},
        }
        for key in models:
            target = control if key == "control" else allocate(covs[key], control, upper, caps)
            _check(target, upper, caps)
            window["targets"][key] = target.tolist()
            if key != "control":
                # Evaluate forecasts on one common fixed-weight portfolio.
                predicted = float(control @ covs[key] @ control)
                realized = float(np.var(returns[i:j] @ control, ddof=1))
                errors[key].append(realized - predicted)
            remaining, traded = transition(prior[key], target, bps / 10000)
            turnover[key].append(traded)
            holdings = levels[i + 1 : j + 1] / levels[i] * target
            prior[key] = holdings[-1] / holdings[-1].sum()
            wealth[key].extend((wealth[key][-1] * remaining * holdings.sum(axis=1)).tolist())
        windows.append(window)
    latest = starts[-1]
    ahead = forecast(returns[: latest - 1])
    return {
        "unresolved": {
            "asOf": days[latest - 1],
            "start": days[latest],
            "fastShare": ahead["fastShare"],
            "controlDailyVariance": {
                k: float(control @ ahead[k] @ control) for k in ("fast", "slow", "adaptive")
            },
        },
        "oneWayBps": bps,
        "windows": windows,
        "summary": {k: _stats(wealth[k], turnover[k], errors[k]) for k in models},
    }


def download(names: list[str]) -> tuple[list[str], np.ndarray]:
    """Require a complete common series on the benchmark's US sessions."""
    series = {}
    today = datetime.now(timezone.utc).date().isoformat()
    for symbol in sorted(set(names) | {"VT"}):
        ticker = yf.Ticker(symbol)
        data = ticker.history(period="5y", auto_adjust=False, actions=False, timeout=15)
        info = ticker.history_metadata
        if info.get("symbol") != symbol or info.get("currency") != "USD":
            raise ValueError(f"Cannot verify USD prices for {symbol}")
        observations = {}
        for stamp, price in data["Adj Close"].items():
            day = stamp.date().isoformat()
            if day >= today:
                continue
            if day in observations:
                raise ValueError("Repeated session")
            observations[day] = float(price)
        series[symbol] = observations
    days = sorted(series["VT"])
    if days:
        # The last rebalance close ends the last complete month. Ignore subsequent partial quotes.
        last = next(day for day in days if day[:7] == days[-1][:7])
        days = [day for day in days if day <= last]
    if not days or any(not set(days).issubset(series[s]) for s in names):
        raise ValueError("Unmatched sessions in price history")
    _check_sessions(days)
    return days, np.array([[series[s][day] for s in names] for day in days])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--one-way-bps", type=float, required=True)
    args = parser.parse_args()
    configs, prices, holdings = pk.load_analysis_universe()
    marked, _ = pk._mark_universe(configs, prices, holdings)
    current = pk._compute_portfolio_weights(marked, prices, holdings, False)
    names, _, limits, _, _ = pk._select_active_tickers(marked, current, None)
    policy = pk._load_json_dict(pk.DEFAULT_ANALYSIS_DIR / "risk_policy.json")
    caps, _ = pk._extract_cluster_caps(policy, names)
    days, levels = download(names)
    report: Row = {
        "provider": "yfinance USD adjusted close",
        "sessionDates": days,
        "levels": levels.tolist(),
        "currentUniverse": names,
        "currentCaps": limits,
        "clusters": caps,
        "researchOnly": True,
    }
    for arm, rate in (("base", args.one_way_bps), ("doubleCost", 2 * args.one_way_bps)):
        report[arm] = replay(days, levels, np.array(limits), caps, rate)
    folder = pk.ROOT / ".agents/state/valuation_risk"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}.json"
    with path.open("x") as stream:
        json.dump(report, stream, allow_nan=False)
    print(path)
    print(json.dumps(report["base"]["summary"], indent=2))


if __name__ == "__main__":
    main()
