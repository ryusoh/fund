#!/usr/bin/env python3.11
"""Step 06: Compute Time-Weighted Rate of Return (TWRR)."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent))
from utils import append_changelog_entry

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'data'
MARKET_VALUE_PATH = DATA_DIR / 'daily_market_value.parquet'
CASHFLOW_PATH = DATA_DIR / 'daily_cash_flow.parquet'
TWRR_PATH = DATA_DIR / 'twrr_series.parquet'
FIGURE_HTML = DATA_DIR / 'output/figures/twrr.html'
FIGURE_PNG = DATA_DIR / 'output/figures/twrr.png'

STEP_NAME = 'step-06_twrr'
TOOL_NAME = 'codex'


def ensure_directories() -> None:
    for path in [TWRR_PATH.parent, FIGURE_HTML.parent]:
        path.mkdir(parents=True, exist_ok=True)


def load_series() -> dict[str, pd.Series]:
    if not MARKET_VALUE_PATH.exists():
        raise FileNotFoundError(
            f'Missing daily market value: {MARKET_VALUE_PATH}. Run step-04 first.'
        )
    if not CASHFLOW_PATH.exists():
        raise FileNotFoundError(
            f'Missing daily cashflow series: {CASHFLOW_PATH}. Run step-05 first.'
        )

    mv_df = pd.read_parquet(MARKET_VALUE_PATH)
    cf_df = pd.read_parquet(CASHFLOW_PATH)

    if 'market_value' not in mv_df.columns:
        raise ValueError('daily_market_value.parquet must contain a "market_value" column.')

    if "cashflow" not in cf_df:
        raise ValueError('daily_cash_flow.parquet must contain a "cashflow" column.')
    if "income" not in mv_df:
        raise ValueError("Missing ex-date income. Run step-04 first.")
    legs = ["cashflow", "contribution", "withdrawal", "internal_cash"]
    if not set(legs).issubset(cf_df):
        raise ValueError("Missing gross flows. Run step-05 first.")
    for frame in (mv_df, cf_df):
        frame.index = pd.to_datetime(frame.index).tz_localize(None)
        if not frame.index.is_unique or frame.index.hasnans:
            raise ValueError("Each date must be present and unique.")
    if not cf_df.index.isin(mv_df.index).all():
        raise ValueError("Missing market value on a cashflow date.")
    flows = cf_df.reindex(mv_df.index, fill_value=0.0)
    return {
        "market_value": mv_df["market_value"],
        "income": mv_df["income"],
        **{key: flows[key] for key in legs},
    }


def _gross_flows(
    cashflow: pd.Series, contribution: pd.Series | None, withdrawal: pd.Series | None
) -> tuple[pd.Series, pd.Series]:
    if contribution is None and withdrawal is None:
        # Two-series callers specify a single external flow per observation.
        return (-cashflow).clip(lower=0), cashflow.clip(lower=0)
    if contribution is None or withdrawal is None:
        raise ValueError("Both gross cashflow legs are required.")
    if (contribution < 0).any() or (withdrawal < 0).any():
        raise ValueError("Gross cashflows must be nonnegative.")
    if not np.allclose(withdrawal - contribution, cashflow, rtol=1e-12, atol=1e-8):
        raise ValueError("Gross cashflows do not reconcile to net cash.")
    return contribution, withdrawal


def compute_twrr(
    market_value: pd.Series,
    cashflow: pd.Series,
    *,
    contribution: pd.Series | None = None,
    withdrawal: pd.Series | None = None,
    income: pd.Series | None = None,
    internal_cash: pd.Series | None = None,
) -> pd.Series:
    """Chain from the first close with start-of-day funding and end-of-day proceeds."""
    index = market_value.index
    if market_value.empty:
        raise ValueError("market_value series must not be empty.")
    if not index.is_unique or index.hasnans or not index.is_monotonic_increasing:
        raise ValueError("Expected unique, increasing valuation dates.")
    for series in (market_value, cashflow, contribution, withdrawal, income, internal_cash):
        if series is None:
            continue
        if not series.index.equals(index) or not np.isfinite(series.to_numpy(dtype=float)).all():
            raise ValueError("All inputs must be finite and aligned to the valuation dates.")
    if (market_value < 0).any() or (income is not None and (income < 0).any()):
        raise ValueError("Market value and distributions must be nonnegative.")

    deposits, proceeds = _gross_flows(cashflow, contribution, withdrawal)
    capital = market_value.shift(1, fill_value=0.0) + deposits
    end_value = market_value + proceeds
    if income is not None:
        end_value = end_value + income
    if internal_cash is not None:
        end_value = end_value + internal_cash
    # Opening balance is a mark. Subsequent empty days can only link at par.
    capital.iloc[0] = end_value.iloc[0] = 1.0
    empty = capital.eq(0)
    if (end_value < 0).any() or (empty & end_value.ne(0)).any():
        raise ValueError("Unfunded portfolio value or negative proceeds.")
    factors = end_value.where(~empty, 1.0) / capital.where(~empty, 1.0)
    twrr_index = factors.cumprod()
    if not np.isfinite(twrr_index.to_numpy()).all():
        raise ValueError("Non-finite linked return.")
    return twrr_index.rename("twrr")


def write_twrr(twrr_index: pd.Series) -> None:
    try:
        twrr_index.to_frame().to_parquet(TWRR_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. Install one of them and rerun step-06.'
        ) from exc
    print(f'TWRR series written to {TWRR_PATH}')


def update_status(artifacts: List[str], notes: str) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    print(f'[STATUS] {STEP_NAME} ({TOOL_NAME}) @ {timestamp}: {notes} -> {artifacts}')


def summarize(twrr_index: pd.Series) -> None:
    print('\nTWRR tail (last 10 rows):')
    print(twrr_index.tail(10))

    total_return = twrr_index.iloc[-1] - 1.0
    total_return_pct = total_return * 100
    print(f'\nTotal period TWRR: {total_return_pct:.2f}%')


def main() -> None:
    ensure_directories()
    twrr_index = compute_twrr(**load_series())
    write_twrr(twrr_index)

    artifacts = [f"./{TWRR_PATH.relative_to(PROJECT_ROOT)}"]
    update_status(artifacts, 'Computed TWRR index from market value and cashflows.')
    append_changelog_entry(STEP_NAME, artifacts)
    summarize(twrr_index)


if __name__ == '__main__':
    main()
