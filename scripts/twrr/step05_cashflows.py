#!/usr/bin/env python3.11
"""Step 05: Compute day-level external cashflows."""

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
CHECKPOINT_DIR = DATA_DIR / 'checkpoints'
TRANSACTIONS_PATH = CHECKPOINT_DIR / 'transactions_clean.parquet'
CASHFLOW_PATH = DATA_DIR / 'daily_cash_flow.parquet'

STEP_NAME = 'step-05_cashflow'
TOOL_NAME = 'codex'


def ensure_directories() -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


def load_transactions() -> pd.DataFrame:
    if not TRANSACTIONS_PATH.exists():
        raise FileNotFoundError(
            f'Missing transactions checkpoint: {TRANSACTIONS_PATH}. Run step-01 first.'
        )
    try:
        df = pd.read_parquet(TRANSACTIONS_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Reading parquet requires pyarrow or fastparquet. Install one of them and rerun step-05.'
        ) from exc
    return df


def compute_cashflows(transactions: pd.DataFrame) -> pd.Series:
    df = transactions.copy()
    df['trade_date'] = pd.to_datetime(df['trade_date']).dt.tz_localize(None)

    if 'fee' in df.columns:
        raw_fee = df['fee']
        fee = pd.to_numeric(raw_fee, errors='coerce')
        blank_fee = raw_fee.isna() | raw_fee.astype('string').str.strip().eq('')
        invalid_fee = ~blank_fee & fee.isna()
        if invalid_fee.any():
            raise ValueError('fee must be numeric or blank.')
        fee = fee.fillna(0.0)
    else:
        fee = pd.Series(0.0, index=df.index)
    fee_values = fee.to_numpy(dtype='float64')
    if not np.isfinite(fee_values).all() or (fee_values < 0).any():
        raise ValueError('fee must be finite and non-negative.')

    if 'cashflow_type' in df.columns:
        cashflow_type = df['cashflow_type'].astype('string').str.strip().str.lower().fillna('')
        invalid_types = ~cashflow_type.isin(['', 'external', 'internal'])
        if invalid_types.any():
            invalid = sorted(cashflow_type.loc[invalid_types].unique().tolist())
            raise ValueError(f'cashflow_type must be External or Internal; got {invalid!r}.')
        external_mask = cashflow_type != 'internal'
    else:
        external_mask = pd.Series(True, index=df.index)

    order_type_lower = df['order_type'].astype('string').str.strip().str.lower()
    invalid_order_types = ~order_type_lower.isin(['buy', 'sell'])
    if invalid_order_types.any():
        invalid = sorted(order_type_lower.loc[invalid_order_types].dropna().unique().tolist())
        raise ValueError(f'order_type must be Buy or Sell; got {invalid!r}.')

    for column in ('executed_price', 'trade_value'):
        values = pd.to_numeric(df[column], errors='coerce')
        numeric_values = values.to_numpy(dtype='float64')
        if not np.isfinite(numeric_values).all() or (numeric_values < 0).any():
            raise ValueError(f'{column} must be finite and non-negative.')
        df[column] = values

    cashflow = pd.Series(0.0, index=df.index)

    buy_mask = order_type_lower == 'buy'
    sell_mask = order_type_lower == 'sell'
    zero_price_mask = df['executed_price'] == 0

    buy_external = buy_mask & external_mask & ~zero_price_mask
    sell_external = sell_mask & external_mask & ~zero_price_mask
    cashflow.loc[buy_external] = -(df.loc[buy_external, 'trade_value'] + fee.loc[buy_external])
    cashflow.loc[sell_external] = df.loc[sell_external, 'trade_value'] - fee.loc[sell_external]

    df['cashflow'] = cashflow

    daily_cashflow = df.groupby(df['trade_date'].dt.normalize())['cashflow'].sum().sort_index()
    return daily_cashflow


def write_cashflow(daily_cashflow: pd.Series) -> None:
    df = daily_cashflow.to_frame(name='cashflow')
    try:
        df.to_parquet(CASHFLOW_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. Install one of them and rerun step-05.'
        ) from exc
    print(f'Daily cashflow written to {CASHFLOW_PATH}')


def update_status(artifacts: List[str], notes: str) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    print(f'[STATUS] {STEP_NAME} ({TOOL_NAME}) @ {timestamp}: {notes} -> {artifacts}')


def summarize(daily_cashflow: pd.Series) -> None:
    print('\nDaily cashflow head:')
    print(daily_cashflow.head())

    print('\nSummary:')
    print(f'  Number of cashflow days: {daily_cashflow.shape[0]}')
    print(f'  Total net cashflow: {daily_cashflow.sum():.2f}')
    print(f'  Min daily cashflow: {daily_cashflow.min():.2f}')
    print(f'  Max daily cashflow: {daily_cashflow.max():.2f}')


def main() -> None:
    ensure_directories()
    transactions = load_transactions()
    daily_cashflow = compute_cashflows(transactions)
    write_cashflow(daily_cashflow)

    artifacts = [f"./{CASHFLOW_PATH.relative_to(PROJECT_ROOT)}"]
    update_status(artifacts, 'Computed daily external cashflows.')
    append_changelog_entry(STEP_NAME, artifacts)
    summarize(daily_cashflow)


if __name__ == '__main__':
    main()
