#!/usr/bin/env python3
"""Backfill historical portfolio values in multiple currencies."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(PROJECT_ROOT))
from scripts.utils.fx_history import align_fx  # noqa: E402

DATA_DIR = PROJECT_ROOT / 'data'
MARKET_VALUE_PATH = DATA_DIR / 'daily_market_value.parquet'
FX_HISTORY_PATH = DATA_DIR / 'fx_daily_rates.csv'
OUTPUT_PATH = PROJECT_ROOT / 'scratch' / 'backfilled_balances.csv'
REQUIRED_COLUMNS: Sequence[str] = ('USD', 'CNY', 'JPY', 'KRW')


def load_market_value() -> pd.Series:
    if not MARKET_VALUE_PATH.exists():
        raise FileNotFoundError(
            f'Missing {MARKET_VALUE_PATH}. Run step-04 to generate daily market values first.'
        )
    df = pd.read_parquet(MARKET_VALUE_PATH)
    if 'market_value' not in df.columns:
        raise ValueError('daily_market_value.parquet must contain a "market_value" column.')
    series = df['market_value']
    series.index = pd.to_datetime(series.index).tz_localize(None)
    return series.sort_index()


def load_fx_history() -> pd.DataFrame:
    if not FX_HISTORY_PATH.exists():
        raise FileNotFoundError(
            (
                f"Missing FX history file: {FX_HISTORY_PATH}.\n"
                "Populate it with columns: date, USD, CNY, JPY, KRW."
            )
        )
    fx = pd.read_csv(FX_HISTORY_PATH)
    columns = []
    date_column = None
    for col in fx.columns:
        if col.strip().lower() == 'date':
            date_column = col
            columns.append('date')
        else:
            columns.append(col.strip().upper())
    fx.columns = columns

    if date_column is None:
        raise ValueError('FX history must contain a "date" column.')

    fx['date'] = pd.to_datetime(fx['date']).dt.tz_localize(None)
    if fx['date'].duplicated().any():
        raise ValueError('FX history contains duplicate dates.')
    fx = fx.sort_values('date').set_index('date')

    missing = [col for col in REQUIRED_COLUMNS if col not in fx.columns]
    if missing:
        raise ValueError(
            f'FX history missing required columns: {missing}. Expected {list(REQUIRED_COLUMNS)}.'
        )
    try:
        ages = fx.filter(regex="_AGE$")
        fx = fx[list(REQUIRED_COLUMNS)].astype(float)
    except (TypeError, ValueError) as exc:
        raise ValueError('FX history rates must be finite positive numbers.') from exc
    values = fx.to_numpy()
    if not bool((np.isfinite(values) & (values > 0)).all()):
        raise ValueError('FX history rates must be finite positive numbers.')
    return fx.join(ages)


def compute_portfolio_values(portfolio_mv: pd.Series, fx_history: pd.DataFrame) -> pd.DataFrame:
    date_index = portfolio_mv.index
    fx_history = align_fx(fx_history, date_index)
    required = ['CNY', 'JPY', 'KRW']
    if fx_history[required].isna().any().any():
        raise ValueError('Portfolio dates have missing FX rates.')
    values = fx_history[required].to_numpy(dtype=float)
    if not bool((np.isfinite(values) & (values > 0)).all()):
        raise ValueError('Portfolio dates have non-positive or non-finite FX rates.')

    df = pd.DataFrame(index=date_index)
    df['value_usd'] = portfolio_mv
    df['value_cny'] = portfolio_mv * fx_history['CNY']
    df['value_jpy'] = portfolio_mv * fx_history['JPY']
    df['value_krw'] = portfolio_mv * fx_history['KRW']
    df.index.name = 'date'
    return df


def main() -> None:
    parser = argparse.ArgumentParser(
        description='Backfill historical multi-currency portfolio values.'
    )
    parser.add_argument(
        '--dry-run', action='store_true', help='Compute but do not write output file.'
    )
    args = parser.parse_args()

    portfolio_mv = load_market_value()
    fx_history = load_fx_history()
    df = compute_portfolio_values(portfolio_mv, fx_history)

    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    if args.dry_run:
        preview_path = OUTPUT_PATH.with_suffix('.preview.csv')
        df.to_csv(preview_path, float_format='%.10f')
        print(f'Dry run wrote full preview to {preview_path}')
    else:
        df.to_csv(OUTPUT_PATH, float_format='%.10f')
        print(f'Wrote backfilled portfolio values to {OUTPUT_PATH}')


if __name__ == '__main__':
    main()
