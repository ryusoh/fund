"""Offline sensitivity of constrained Kelly to the choice of historical risk sample.

The universe, expected returns and policy are held at today's values. This is a
survivor-conditioned risk diagnostic. It cannot establish historical skill.
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Callable

import numpy as np

from scripts.analysis import portfolio_kelly as pk
from scripts.analysis.valuation_risk import transition

Row = dict[str, Any]
Fit = Callable[[np.ndarray], np.ndarray]


def _path(
    returns: np.ndarray, weights: np.ndarray, risk_free: float, rate: float, loss: float
) -> Row:
    """Enter from cash, rebalance daily, and liquidate. Charge both sides once."""
    prior = np.zeros(len(weights) - 1)
    nav, turnover = [1.0], 0.0
    cash = (1.0 + risk_free) ** (1 / 252)
    for daily in returns:
        remaining, traded = transition(prior, weights[:-1], rate)
        turnover += traded
        risky = weights[:-1] * (1 + daily)
        gross = float(risky.sum() + weights[-1] * cash)
        nav.append(nav[-1] * remaining * gross)
        prior = risky / gross
    exit_trade = float(prior.sum())
    nav.append(nav[-1] * (1 - rate * exit_trade))
    wealth = np.asarray(nav)
    return {
        "breachedInitialFloor": bool(wealth.min() < 1 - loss),
        "maxDrawdown": float(1 - np.min(wealth / np.maximum.accumulate(wealth))),
        "riskyTurnover": turnover + exit_trade,
        "netReturn": float(wealth[-1] - 1),
    }


def stability(
    days: list[str],
    daily: np.ndarray,
    fit: Fit,
    *,
    train: int = 252,
    block: int = 21,
    horizon: int = 63,
    samples: int = 24,
    risk_free: float = 0.04,
    bps: float = 10,
    loss: float = 0.30,
) -> Row:
    """Resample whole rows in moving blocks and refit before each held-out quarter."""
    if (
        not 1 <= block <= train
        or horizon < 1
        or samples < 1
        or len(daily) < train + horizon
        or len(daily) != len(days)
        or days != sorted(set(days))
        or not np.isfinite(daily).all()
        or daily.min() <= -1
        or not 0 <= bps <= 1000
    ):
        raise ValueError("Invalid sample or insufficient history for stability check")
    recent = daily[-train:]
    anchor = fit(recent)
    rng = np.random.default_rng(42)
    distances = []
    for _ in range(samples):
        starts = rng.integers(0, train - block + 1, size=(train + block - 1) // block)
        indices = (starts[:, None] + np.arange(block)).ravel()[:train]
        refit = fit(recent[indices])
        distances.append(float(np.abs(refit - anchor).sum() / 2))
    windows = []
    for end in reversed(range(len(days), train + horizon - 1, -horizon)):
        start = end - horizon
        weights = fit(daily[start - train : start])
        held_out = daily[start:end]
        windows.append(
            {
                "trainingThrough": days[start - 1],
                "first": days[start],
                "last": days[end - 1],
                "equalRiskyMarketReturn": float(np.prod(1 + held_out.mean(axis=1)) - 1),
                "cashWeight": float(weights[-1]),
                **_path(held_out, weights, risk_free, bps / 10000, loss),
            }
        )
    return {
        "scope": __doc__,
        "samples": samples,
        "seed": 42,
        "block": block,
        "train": train,
        "horizon": horizon,
        "costBps": bps,
        "loss": loss,
        "medianReallocated": float(np.median(distances)),
        "p95Reallocated": float(np.quantile(distances, 0.95)),
        "worstMarketWindow": min(windows, key=lambda x: x["equalRiskyMarketReturn"]),
        "floorBreaches": sum(w["breachedInitialFloor"] for w in windows),
        "windows": windows,
    }


def run(samples: int, bps: float) -> Row:
    report = pk.analyze_portfolio_kelly(trade_cost_bps=bps)
    names = report["tickers"]
    base = pk.DEFAULT_ROOT_DATA_DIR
    prices = pk._load_json_dict(base / "historical_prices.json")
    days, daily = pk.extract_aligned_daily_returns(prices, names, lookback_days=0)
    pk._require_current_window(days, prices, names)
    caps, _ = pk._extract_cluster_caps(
        pk._load_json_dict(base / "analysis/risk_policy.json"), names
    )
    upper = np.array([*[report["maxWeights"][s] for s in names], 1.0])
    means = [report["annualScenarioMeans"][s] for s in names]
    risk_free = report["riskFreeRate"]

    def fit(sample: np.ndarray) -> np.ndarray:
        gross = pk.build_recentered_gross_returns(sample, means, risk_free)
        return pk.solve_joint_brb_kelly(gross, upper, cluster_caps=caps)[0]

    return stability(days, daily, fit, samples=samples, bps=bps, risk_free=risk_free)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--trade-cost-bps", type=float, default=10)
    args = parser.parse_args()
    print(json.dumps(run(args.samples, args.trade_cost_bps), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
