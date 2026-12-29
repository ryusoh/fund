"""Offline CAPM uncertainty on a common grid of unfilled US session observations."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.analysis.factor_attribution import _newey_west_se, alpha_interval
from scripts.portfolio.archive_units import pending_reviews, read_factors
from scripts.twrr.step06_compute_twrr import compute_twrr
from scripts.utils.market_sessions import sessions

BENCHMARKS = ("VT", "SPY", "VOO", "IVV", "^GSPC")
LAGS = (5, 21, 63)
BLOCK = 21
SEED = 20261228
YEAR = 252


def paired_interval(x: np.ndarray, y: np.ndarray, draws: int) -> list[float]:
    """Resample paired circular blocks, refitting both the slope and the intercept."""
    rng = np.random.default_rng(SEED)
    estimates = np.empty(draws)
    n = len(x)
    for offset in range(0, draws, 100):
        size = min(100, draws - offset)
        starts = rng.integers(n, size=(size, math.ceil(n / BLOCK), 1))
        ids = ((starts + np.arange(BLOCK)) % n).reshape(size, -1)[:, :n]
        market, account = x[ids], y[ids]
        centered = market - market.mean(axis=1, keepdims=True)
        variance = (centered**2).sum(axis=1)
        if (variance <= 1e-16).any():
            raise ValueError("Degenerate resampled market")
        beta = (centered * account).sum(axis=1) / variance
        estimates[offset : offset + size] = YEAR * (
            account.mean(axis=1) - beta * market.mean(axis=1)
        )
    return [float(value) for value in np.quantile(estimates, [0.025, 0.975])]


def _capm(x: np.ndarray, y: np.ndarray, draws: int) -> dict[str, Any]:
    design = np.column_stack((np.ones(len(x)), x))
    coeff, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
    if rank != 2:
        raise ValueError("Degenerate market")
    alpha = float(coeff[0]) * YEAR
    residual = y - design @ coeff
    inverse = np.linalg.inv(design.T @ design)
    hac: dict[str, dict[str, Any]] = {}
    for lag in LAGS:
        se = float(_newey_west_se(design, residual, inverse, lag_count=lag)[0]) * YEAR
        hac[str(lag)] = {
            "se": se,
            "t": alpha / se if se > 1e-12 else None,
            "ci95": alpha_interval(alpha, se),
        }
    se = hac[str(BLOCK)]["se"]
    return {
        "alpha": alpha,
        "beta": float(coeff[1]),
        "hac": hac,
        "familyCi95": alpha_interval(alpha, se, len(BENCHMARKS)),
        "pairedBlockCi95": paired_interval(x, y, draws),
    }


def estimate(
    wealth: pd.Series,
    prices: pd.DataFrame,
    annual_rates: pd.Series,
    draws: int = 10000,
) -> dict[str, Any]:
    """All comparisons use identical days and no interpolation across quote gaps."""
    if draws < 1 or not set(BENCHMARKS).issubset(prices):
        raise ValueError("Need positive bootstrap draws and all benchmarks")
    prices = prices[list(BENCHMARKS)].sort_index()
    for data in (prices, wealth, annual_rates):
        if data.empty or not data.index.is_unique or data.index.hasnans:
            raise ValueError("Empty or duplicate observation dates")
    levels = prices.join(wealth.rename("account"), how="outer").sort_index()
    complete = levels.dropna()
    if complete.empty:
        raise ValueError("No common history")
    days = sessions(complete.index[0].date(), complete.index[-1].date())
    levels = levels.reindex(days)
    if (
        levels.isna().any().any()
        or (levels <= 0).any().any()
        or not np.isfinite(levels.to_numpy()).all()
    ):
        raise ValueError("Missing or invalid session close in common history")
    changes = levels.pct_change(fill_method=None).iloc[1:]
    if len(changes) <= max(LAGS) + 2:
        raise ValueError("Insufficient common sessions for HAC")
    rates = (
        annual_rates.dropna()
        .sort_index()
        .reindex(
            changes.index - pd.Timedelta(days=1), method="ffill", tolerance=pd.Timedelta(days=6)
        )
    )
    if not np.isfinite(rates.to_numpy()).all():
        raise ValueError("Missing or stale historical rate")
    rates.index = changes.index
    excess = changes.sub(rates / YEAR, axis=0)
    y = excess["account"].to_numpy(dtype=float)
    return {
        "start": days[0].date().isoformat(),
        "end": days[-1].date().isoformat(),
        "observations": len(changes),
        "lastQuotes": {k: prices[k].dropna().index[-1].date().isoformat() for k in BENCHMARKS},
        "bootstrap": {"draws": draws, "seed": SEED, "blockSessions": BLOCK},
        "primaryLag": BLOCK,
        "interpretation": "Account returns conditional on marks. The 21-lag family intervals cover five exploratory comparisons. No strategy attribution.",
        "benchmarks": {
            symbol: {
                "basis": "price index" if symbol == "^GSPC" else "adjusted ETF total-return proxy",
                **_capm(excess[symbol].to_numpy(dtype=float), y, draws),
            }
            for symbol in BENCHMARKS
        },
    }


def report(directory: Path, draws: int) -> dict[str, Any]:
    prices = pd.DataFrame(json.loads((directory / 'historical_prices.json').read_text()))
    prices.index = pd.to_datetime(prices.index)
    rates = pd.read_csv(directory / 'rf_daily_rates.csv', index_col='date', parse_dates=True)
    wealth = pd.read_parquet(directory / 'twrr_series.parquet')['twrr']
    values = pd.read_parquet(directory / 'daily_market_value.parquet')
    result = estimate(wealth, prices, rates["rf_annual"], draws)
    if "income" not in values:
        result["accounting"] = {"basis": "legacy adjusted market values"}
        return result
    flows = pd.read_parquet(directory / "daily_cash_flow.parquet")
    if not values.index.equals(wealth.index) or not flows.index.isin(wealth.index).all():
        raise ValueError("Unpriced flow or mismatched accounting dates")
    flows = flows.reindex(wealth.index, fill_value=0.0)
    legs = {
        name: flows[name] for name in ("cashflow", "contribution", "withdrawal", "internal_cash")
    }
    rebuilt = compute_twrr(values.market_value, income=values.income, **legs)
    if not np.allclose(rebuilt, wealth, rtol=1e-12, atol=1e-12):
        raise ValueError("Portfolio levels do not reconcile to the daily ledger")
    counts = {
        "assumedFundingFills": "assumed_funding",
        "missingFeeFills": "missing_fees",
        "offSessionFills": "off_session",
    }
    result["accounting"] = {
        "basis": "Equity sleeve, split-only marks and gross ex-date distributions",
        "pendingArchiveReviews": pending_reviews(directory / "checkpoints"),
        "convertedArchives": sorted(read_factors(directory / "checkpoints")),
        **{key: int(flows[k].sum()) if k in flows else None for key, k in counts.items()},
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=Path(__file__).resolve().parents[2] / "data"
    )
    parser.add_argument("--draws", type=int, default=10000)
    args = parser.parse_args()
    print(json.dumps(report(args.data_dir, args.draws), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
