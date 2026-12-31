#!/usr/bin/env python3.11
"""Step 01: Load and clean raw transactions into a checkpoint parquet."""

from __future__ import annotations

import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).parent))
sys.path.append(str(Path(__file__).resolve().parents[2]))
from utils import append_changelog_entry

from scripts.portfolio import financial_quality
from scripts.portfolio.reconcile_holdings import hash_data_row_prefix, parse_reinvestment

# Paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'data'
RAW_TRANSACTIONS_PATH = DATA_DIR / 'transactions.csv'
CHECKPOINT_DIR = DATA_DIR / 'checkpoints'
CHECKPOINT_PATH = CHECKPOINT_DIR / 'transactions_clean.parquet'

STEP_NAME = 'step-01_loader'
TOOL_NAME = 'codex'

OPTIONAL_COLUMN_RENAMES = {
    'Fee': 'fee',
    'Cashflow Type': 'cashflow_type',
    'Lot ID': 'lot_id',
    'Lot Allocations': 'lot_allocations',
    'Decision ID': 'decision_id',
    'Reinvestment Ex Date': 'reinvestment_ex_date',
    'Reinvestment Source': 'reinvestment_source',
    'Reinvestment Amount': 'reinvestment_amount',
}


def ensure_directories() -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


def load_transactions() -> pd.DataFrame:
    dtype_spec = {
        'Trade Date': 'string',
        'Order Type': 'string',
        'Security': 'string',
        'Quantity': 'float64',
        'Executed Price': 'float64',
    }  # type: ignore

    if not RAW_TRANSACTIONS_PATH.exists():
        raise FileNotFoundError(f"Missing transactions file: {RAW_TRANSACTIONS_PATH}")

    header = pd.read_csv(RAW_TRANSACTIONS_PATH, nrows=0)
    for column in OPTIONAL_COLUMN_RENAMES:
        if column in header.columns:
            dtype_spec[column] = 'string'  # type: ignore
    df = pd.read_csv(RAW_TRANSACTIONS_PATH, dtype=dtype_spec)  # type: ignore
    # Archive evidence pins the original date sort, including its same-day ties.
    # Sorting the reviewed prefix independently keeps appends from permuting it.
    count = financial_quality.LEGACY_ROWS
    if (
        len(df) >= count
        and hash_data_row_prefix(RAW_TRANSACTIONS_PATH, count) == financial_quality.TRADE_PREFIX
    ):
        reviewed = df.iloc[:count].sort_values(
            "Trade Date", kind="quicksort", key=lambda s: pd.to_datetime(s, format="%m/%d/%Y")
        )
        return pd.concat([reviewed, df.iloc[count:]], ignore_index=True)
    return df


def clean_transactions(df: pd.DataFrame) -> pd.DataFrame:
    rename_map = {
        'Trade Date': 'trade_date',
        'Order Type': 'order_type',
        'Security': 'security',
        'Quantity': 'quantity',
        'Executed Price': 'executed_price',
    }
    rename_map.update(
        {label: key for label, key in OPTIONAL_COLUMN_RENAMES.items() if label in df.columns}
    )
    df = df.rename(columns=rename_map)

    # Parse dates
    df['trade_date'] = pd.to_datetime(df['trade_date'], format='%m/%d/%Y', errors='coerce')
    bad_dates = df['trade_date'].isna()
    if bad_dates.any():
        bad_rows = df.loc[bad_dates]
        print('ERROR: The following rows have invalid trade_date values:')
        print(bad_rows)
        raise ValueError('trade_date parsing failed for one or more rows')

    # Normalize tickers
    df['security'] = df['security'].fillna('').str.strip().str.upper()
    df['security'] = df['security'].str.replace(r'[\s\-]+', '', regex=True)

    # Validate order types
    valid_order_types = {'BUY', 'SELL'}
    df['order_type'] = df['order_type'].str.strip()
    invalid_mask = ~df['order_type'].str.upper().isin(valid_order_types)
    if invalid_mask.any():
        invalid_rows = df.loc[invalid_mask]
        print('ERROR: Invalid order_type values detected:')
        print(invalid_rows)
        raise ValueError('order_type must be either "Buy" or "Sell"')

    # Preserve original casing Buy/Sell while ensuring canonical capitalization
    df['order_type'] = df['order_type'].str.title()

    if (
        df['security'].eq('').any()
        or not np.isfinite(df[['quantity', 'executed_price']].to_numpy(dtype=float)).all()
        or (df['quantity'] <= 0).any()
        or (df['executed_price'] < 0).any()
    ):
        raise ValueError('Invalid security, quantity or executed price.')
    df['trade_value'] = df['quantity'] * df['executed_price']

    df['fee_reported'] = _clean_optional_text(df, 'fee').ne('')
    df['funding_reported'] = _clean_optional_text(df, 'cashflow_type').ne('')
    df = _clean_fee(df)
    df = _clean_cashflow_type(df)
    _apply_reinvestments(df)
    df['lot_id'] = _clean_optional_text(df, 'lot_id')
    df['lot_allocations'] = _clean_optional_text(df, 'lot_allocations')

    zero_price_mask = df['executed_price'].fillna(0) == 0
    if zero_price_mask.any():
        zero_rows = df.loc[zero_price_mask]
        print(
            'WARNING: Executed price is zero for the following rows; keeping quantity with zero cash flow:'
        )
        print(zero_rows[['trade_date', 'security', 'quantity', 'executed_price']])

    df = df.sort_values('trade_date', kind='stable', ignore_index=True)
    return df


def _apply_reinvestments(df: pd.DataFrame) -> None:
    fields = ['reinvestment_source', 'reinvestment_ex_date', 'reinvestment_amount']
    if not any(field in df for field in fields):
        return
    for field in fields:
        df[field] = _clean_optional_text(df, field)
    links = [
        parse_reinvestment(
            row.reinvestment_source,
            row.reinvestment_ex_date,
            row.reinvestment_amount,
            trade_date=row.trade_date.date(),
            order_type=row.order_type,
            cashflow_type=row.cashflow_type,
            positive_fill=row.executed_price > 0
            and row.quantity > 0
            and math.isfinite(row.trade_value),
        )
        for row in df.itertuples()
    ]
    df['reinvestment_ex_date'] = pd.to_datetime([day for day, _ in links])
    # Inferred financing is a disclosed assumption in the daily cash-flow audit.
    df.loc[df['reinvestment_source'] == 'Inferred', 'funding_reported'] = False
    df['reinvestment_amount'] = pd.Series(
        [float(v) if v is not None else None for _, v in links], index=df.index, dtype='float64'
    )
    df['trade_value'] = df['reinvestment_amount'].fillna(df['trade_value'])


def _clean_fee(df: pd.DataFrame) -> pd.DataFrame:
    if 'fee' not in df.columns:
        df['fee'] = 0.0
        return df
    blank_mask = df['fee'].isna() | (df['fee'].astype('string').str.strip() == '')
    parsed = pd.to_numeric(df['fee'], errors='coerce')
    invalid = ~blank_mask & parsed.isna()
    if invalid.any():
        print('ERROR: The following rows have non-numeric Fee values:')
        print(df.loc[invalid])
        raise ValueError('Fee must be numeric or blank')
    # Keep settlements and wealth in the same numeric dtype as market values.
    fee = parsed.fillna(0.0).astype('float64')
    negative = (fee < 0) | ~np.isfinite(fee)
    if negative.any():
        print('ERROR: The following rows have negative Fee values:')
        print(df.loc[negative])
        raise ValueError('Fee must be non-negative')
    df['fee'] = fee
    return df


def _clean_cashflow_type(df: pd.DataFrame) -> pd.DataFrame:
    if 'cashflow_type' not in df.columns:
        df['cashflow_type'] = 'External'
        return df
    cashflow_type = df['cashflow_type'].fillna('').astype('string').str.strip().str.title()
    invalid = ~cashflow_type.isin(['', 'External', 'Internal'])
    if invalid.any():
        print('ERROR: Invalid cashflow_type values detected:')
        print(df.loc[invalid])
        raise ValueError('Cashflow Type must be either "External" or "Internal"')
    df['cashflow_type'] = cashflow_type.replace('', 'External')
    return df


def _clean_optional_text(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        return pd.Series('', index=df.index, dtype='string')
    return df[column].fillna('').astype('string').str.strip()


def write_checkpoint(df: pd.DataFrame) -> None:
    try:
        df.to_parquet(CHECKPOINT_PATH, index=False)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. '
            'Install one of them (e.g., pip install pyarrow) '
            'and rerun this step.'
        ) from exc
    print(f'Checkpoint written to {CHECKPOINT_PATH}')


def update_status(artifacts: List[str], notes: str) -> None:
    timestamp = datetime.now(tz=timezone.utc).isoformat()
    print(f'[STATUS] {STEP_NAME} ({TOOL_NAME}) @ {timestamp}: {notes} -> {artifacts}')


def print_summary(df: pd.DataFrame) -> None:
    print('\nDataFrame head:')
    print(df.head())

    print('\nDataFrame info:')
    df.info()

    total_rows = len(df)
    unique_tickers = df['security'].nunique()
    min_date = df['trade_date'].min()
    max_date = df['trade_date'].max()
    print('\nSummary:')
    print(f'  Total rows: {total_rows}')
    print(f'  Unique tickers: {unique_tickers}')
    print(f'  Date span: {min_date.date()} to {max_date.date()}')


def main() -> None:
    ensure_directories()
    df_raw = load_transactions()
    df_clean = clean_transactions(df_raw)
    write_checkpoint(df_clean)

    artifacts = [f"./{CHECKPOINT_PATH.relative_to(PROJECT_ROOT)}"]
    update_status(artifacts, 'Loaded and cleaned transactions CSV.')
    append_changelog_entry(STEP_NAME, artifacts)
    print_summary(df_clean)


if __name__ == '__main__':
    main()
