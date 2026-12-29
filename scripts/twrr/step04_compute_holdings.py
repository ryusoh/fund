#!/usr/bin/env python3.11
"""Step 04: Compute daily holdings and market value series."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent))
sys.path.append(str(Path(__file__).resolve().parents[2]))
from utils import append_changelog_entry

from scripts.figures.generate_yield_data import build_ledger, write_yield_data
from scripts.portfolio.equity_ledger import validate_reinvestments, validate_split_basis

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'data'
CHECKPOINT_DIR = DATA_DIR / 'checkpoints'
TRANSACTIONS_PATH = CHECKPOINT_DIR / 'transactions_with_splits.parquet'
PRICES_PATH = DATA_DIR / 'historical_prices.parquet'
HOLDINGS_PATH = CHECKPOINT_DIR / 'holdings_daily.parquet'
HELD_CLOSES_PATH = CHECKPOINT_DIR / 'holding_closes.json'
MARKET_VALUE_PATH = DATA_DIR / 'daily_market_value.parquet'

STEP_NAME = 'step-04_holdings'
TOOL_NAME = 'codex'


def ensure_directories() -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


def load_transactions() -> pd.DataFrame:
    if not TRANSACTIONS_PATH.exists():
        raise FileNotFoundError(
            f'Missing transactions checkpoint: {TRANSACTIONS_PATH}. Run step-02 first.'
        )
    try:
        df = pd.read_parquet(TRANSACTIONS_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Reading parquet requires pyarrow or fastparquet. Install one of them and rerun step-04.'
        ) from exc
    return df


def load_prices() -> pd.DataFrame:
    if not PRICES_PATH.exists():
        raise FileNotFoundError(
            f'Missing historical prices parquet: {PRICES_PATH}. Run step-03 first.'
        )
    try:
        df = pd.read_parquet(PRICES_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Reading parquet requires pyarrow or fastparquet. Install one of them and rerun step-04.'
        ) from exc

    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError('historical_prices.parquet must have a DatetimeIndex.')
    df.index = df.index.tz_localize(None)
    return df


def build_holdings(transactions: pd.DataFrame, date_index: pd.DatetimeIndex) -> pd.DataFrame:
    date_index = pd.DatetimeIndex(date_index)
    if date_index.tz is not None:
        date_index = date_index.tz_localize(None)
    date_index = date_index.normalize()

    trade_dates = pd.DatetimeIndex(pd.to_datetime(transactions['trade_date']))
    if trade_dates.tz is not None:
        trade_dates = trade_dates.tz_localize(None)
    trade_dates = trade_dates.normalize()
    if not trade_dates.isin(date_index).all():
        raise ValueError('Transactions contain dates outside the holdings date index.')

    order_type = transactions['order_type'].astype('string').str.strip().str.upper()
    invalid_order_types = ~order_type.isin(['BUY', 'SELL'])
    if invalid_order_types.any():
        invalid = sorted(order_type.loc[invalid_order_types].dropna().unique().tolist())
        raise ValueError(f'order_type must be BUY or SELL; got {invalid!r}.')

    quantity = pd.to_numeric(transactions['adjusted_quantity'], errors='raise')
    if not np.isfinite(quantity.to_numpy(dtype=float)).all() or (quantity < 0).any():
        raise ValueError("Adjusted quantities must be finite and nonnegative.")
    signed_quantity = quantity.where(order_type == 'BUY', -quantity)

    delta = transactions.assign(trade_date=trade_dates, delta_quantity=signed_quantity)

    pivot = delta.groupby(['trade_date', 'security'])['delta_quantity'].sum().unstack(fill_value=0)

    pivot = pivot.reindex(date_index, fill_value=0.0)

    holdings = pivot.cumsum().ffill().fillna(0.0)
    return holdings


def compute_market_value(holdings: pd.DataFrame, prices: pd.DataFrame) -> pd.Series:
    holdings = holdings.copy()
    holdings.index = pd.DatetimeIndex(holdings.index)
    if holdings.index.tz is not None:
        holdings.index = holdings.index.tz_localize(None)
    holdings.index = holdings.index.normalize()

    prices = prices.copy()
    prices.index = pd.DatetimeIndex(prices.index)
    if prices.index.tz is not None:
        prices.index = prices.index.tz_localize(None)
    prices.index = prices.index.normalize()

    aligned_prices = prices.reindex(holdings.index).reindex(columns=holdings.columns).ffill()
    aligned_prices = aligned_prices.apply(pd.to_numeric, errors='coerce')
    held = holdings.abs() > 0.01
    valid_prices = aligned_prices.notna() & np.isfinite(aligned_prices) & (aligned_prices > 0)
    invalid_held_prices = held & ~valid_prices
    if invalid_held_prices.any().any():
        ticker = invalid_held_prices.columns[invalid_held_prices.any()][0]
        date = invalid_held_prices.index[invalid_held_prices[ticker]][0]
        raise ValueError(f'Missing or invalid price for {ticker} while held on {date.date()}.')

    market_values = (holdings * aligned_prices).where(held, 0.0)
    return market_values.sum(axis=1)


def holding_closes(holdings: pd.DataFrame, marks: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Sparse split-only prices for charts. Limit the export to actual held dates."""
    selected = marks.where(holdings > 0.01)
    selected.index = selected.index.strftime("%Y-%m-%d")
    return {sym: selected[sym].dropna().to_dict() for sym in holdings}


def write_holdings(holdings: pd.DataFrame) -> None:
    try:
        if HOLDINGS_PATH.exists() and pd.read_parquet(HOLDINGS_PATH).equals(holdings):
            return
        holdings.to_parquet(HOLDINGS_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. Install one of them and rerun step-04.'
        ) from exc
    print(f'Holdings checkpoint written to {HOLDINGS_PATH}')


def write_market_value(portfolio_mv: pd.Series, income: pd.Series) -> None:
    df = pd.DataFrame({"market_value": portfolio_mv, "income": income})
    try:
        df.to_parquet(MARKET_VALUE_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. Install one of them and rerun step-04.'
        ) from exc
    print(f'Daily market value written to {MARKET_VALUE_PATH}')


def update_status(artifacts: List[str], notes: str) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    print(f'[STATUS] {STEP_NAME} ({TOOL_NAME}) @ {timestamp}: {notes} -> {artifacts}')


def summarize(holdings: pd.DataFrame, portfolio_mv: pd.Series) -> None:
    print('\nHoldings head:')
    print(holdings.head())

    print('\nPortfolio market value head:')
    print(portfolio_mv.head())

    print('\nSummary:')
    print(f'  Holdings shape: {holdings.shape}')
    print(f'  Market value series length: {len(portfolio_mv)}')
    print(f'  Total columns (tickers): {holdings.shape[1]}')


def main() -> None:
    ensure_directories()

    transactions = load_transactions()
    prices = load_prices()

    transactions['trade_date'] = pd.to_datetime(transactions['trade_date']).dt.tz_localize(None)

    start_date = transactions['trade_date'].min().normalize()
    end_date = prices.index.max().normalize()
    date_index = pd.date_range(start=start_date, end=end_date, freq='D')

    holdings = build_holdings(transactions, date_index)
    # Reject incomplete checkpoints before starting any dividend refresh.
    compute_market_value(holdings, prices)
    marks, income, payments = build_ledger(
        holdings, prices, offline=os.getenv("TWRR_OFFLINE") == "1"
    )
    portfolio_mv = compute_market_value(holdings, marks)
    validate_split_basis(transactions, marks)
    validate_reinvestments(transactions, income)
    closes = holding_closes(holdings, marks)
    write_holdings(holdings)
    HELD_CLOSES_PATH.write_text(
        json.dumps(closes, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
    )
    write_market_value(portfolio_mv, income.sum(axis=1))
    write_yield_data(holdings, portfolio_mv, income, payments)

    artifacts = [
        f"./{HOLDINGS_PATH.relative_to(PROJECT_ROOT)}",
        f"./{MARKET_VALUE_PATH.relative_to(PROJECT_ROOT)}",
        "./data/yield_data.json",
        "./data/checkpoints/holding_closes.json",
    ]
    update_status(artifacts, 'Computed daily holdings and market value series.')
    append_changelog_entry(STEP_NAME, artifacts)
    summarize(holdings, portfolio_mv)


if __name__ == '__main__':
    main()
