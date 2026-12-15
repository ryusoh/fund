#!/usr/bin/env python3.11
"""Freeze a delisted ticker's committed price history into the overrides parquet.

When a ticker is delisted, price vendors eventually purge the symbol entirely
(yfinance starts returning "possibly delisted; no timezone found"), so step03
can no longer fetch it and its column vanishes from the regenerated
historical_prices.parquet — a full-history wipe that step_validate's
no-coverage-regression gate then (correctly) refuses to commit.

The recovery path is: list the ticker in data/delisted_tickers.csv (step03
stops fetching it) and pin its last-known-good history here, in
data/historical_prices_overrides.parquet, which step03 merges via
combine_first. This script copies the ticker's non-null prices from the
committed HEAD parquet into that overrides file.

If the ticker's column is already gone from HEAD (purged before the
validation gate existed), --search-history walks the parquet's git history
newest-first and freezes from the most recent revision that still has data.

Usage:
  venv/bin/python scripts/twrr/freeze_delisted_prices.py GTLS [TICKER...]
  venv/bin/python scripts/twrr/freeze_delisted_prices.py --search-history CFLT ...
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
OVERRIDE_PATH = PROJECT_ROOT / 'data' / 'historical_prices_overrides.parquet'
HISTORICAL_PRICES_GIT_PATH = 'data/historical_prices.parquet'
HISTORICAL_PRICES_JSON_GIT_PATH = 'data/historical_prices.json'
TRANSACTIONS_CSV_PATH = PROJECT_ROOT / 'data' / 'transactions.csv'


def _load_first_trade_dates(path: Path = TRANSACTIONS_CSV_PATH) -> dict[str, pd.Timestamp]:
    if not path.exists():
        return {}
    df = pd.read_csv(path)
    if 'Security' not in df.columns or 'Trade Date' not in df.columns:
        return {}
    dates = pd.to_datetime(df['Trade Date'], errors='coerce')
    securities = df['Security'].astype(str).str.strip().str.upper()
    valid = pd.DataFrame({'security': securities, 'trade_date': dates}).dropna()
    if valid.empty:
        return {}
    grouped = valid.groupby('security')['trade_date'].min()
    return {str(k): pd.Timestamp(v) for k, v in grouped.items()}


def _series_from_raw_json(payload: object, ticker: str) -> Optional[pd.Series]:
    if not isinstance(payload, dict):
        return None
    points = payload.get(ticker)
    if not isinstance(points, dict) or not points:
        return None
    series = pd.Series(points, dtype='float64').dropna()
    if series.empty:
        return None
    series.index = pd.to_datetime(series.index)
    return series.sort_index()


def _is_usable_history(
    series: Optional[pd.Series], min_required_date: Optional[pd.Timestamp] = None
) -> bool:
    """Reject flatlined (nunique <= 1) or post-trade-truncated price series."""
    if series is None:
        return False
    valid = series.dropna()
    if valid.empty or int(valid.nunique()) <= 1:
        return False
    if min_required_date is not None and pd.Timestamp(valid.index.min()) > min_required_date:
        return False
    return True


def load_committed_prices() -> pd.DataFrame:
    blob = subprocess.run(
        ['git', 'show', f'HEAD:{HISTORICAL_PRICES_GIT_PATH}'],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=True,
    ).stdout
    return pd.read_parquet(io.BytesIO(blob))


def load_committed_raw_prices() -> dict[str, dict[str, float]]:
    try:
        blob = subprocess.run(
            ['git', 'show', f'HEAD:{HISTORICAL_PRICES_JSON_GIT_PATH}'],
            cwd=PROJECT_ROOT,
            capture_output=True,
            check=True,
        ).stdout
        payload = json.loads(blob.decode('utf-8'))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _search_git_history_json(
    tickers: list[str], first_trade_dates: dict[str, pd.Timestamp]
) -> dict[str, pd.Series]:
    revs = subprocess.run(
        ['git', 'log', '--format=%H', '--', HISTORICAL_PRICES_JSON_GIT_PATH],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    pending = set(tickers)
    found: dict[str, pd.Series] = {}
    for rev in revs:
        blob = subprocess.run(
            ['git', 'show', f'{rev}:{HISTORICAL_PRICES_JSON_GIT_PATH}'],
            cwd=PROJECT_ROOT,
            capture_output=True,
            check=True,
        ).stdout
        if not any(f'"{t}"'.encode() in blob for t in pending):
            continue
        payload = json.loads(blob.decode('utf-8'))
        for ticker in sorted(pending):
            series = _series_from_raw_json(payload, ticker)
            if _is_usable_history(series, first_trade_dates.get(ticker)):
                assert series is not None
                found[ticker] = series
                pending.discard(ticker)
                print(
                    f'{ticker}: found {len(series)} raw prices ({series.nunique()} unique) in {rev[:10]}'
                )
        if not pending:
            break
    return found


def find_last_good_series(
    tickers: list[str], first_trade_dates: Optional[dict[str, pd.Timestamp]] = None
) -> dict[str, pd.Series]:
    """Walk git history newest-first; return each ticker's newest usable non-flatlined series."""
    trade_dates = _load_first_trade_dates() if first_trade_dates is None else first_trade_dates
    found = _search_git_history_json(tickers, trade_dates)
    pending = set(tickers) - set(found)
    if not pending:
        return found

    revs = subprocess.run(
        ['git', 'log', '--format=%H', '--', HISTORICAL_PRICES_GIT_PATH],
        cwd=PROJECT_ROOT,
        capture_output=True,
        check=True,
        text=True,
    ).stdout.split()
    for rev in revs:
        blob = subprocess.run(
            ['git', 'show', f'{rev}:{HISTORICAL_PRICES_GIT_PATH}'],
            cwd=PROJECT_ROOT,
            capture_output=True,
            check=True,
        ).stdout
        frame = pd.read_parquet(io.BytesIO(blob))
        for ticker in sorted(pending):
            if ticker not in frame.columns:
                continue
            series = frame[ticker].dropna()
            if _is_usable_history(series, trade_dates.get(ticker)):
                found[ticker] = series
                pending.discard(ticker)
                print(
                    f'{ticker}: found {len(series)} parquet prices ({series.nunique()} unique) in {rev[:10]}'
                )
        if not pending:
            break
    return found


def _load_head_usable_series(
    tickers: list[str], first_trade_dates: dict[str, pd.Timestamp]
) -> dict[str, pd.Series]:
    raw_head = load_committed_raw_prices()
    if raw_head:
        return {
            t: s
            for t in tickers
            if (s := _series_from_raw_json(raw_head, t)) is not None
            and _is_usable_history(s, first_trade_dates.get(t))
        }
    committed = load_committed_prices()
    return {
        t: committed[t].dropna()
        for t in tickers
        if t in committed.columns
        and _is_usable_history(committed[t].dropna(), first_trade_dates.get(t))
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tickers', nargs='+', help='Tickers to freeze (e.g. GTLS)')
    parser.add_argument(
        '--search-history',
        action='store_true',
        help='Walk git history for the last revision with data (default: read HEAD only)',
    )
    args = parser.parse_args(argv)
    tickers = [t.upper() for t in args.tickers]
    first_trade_dates = _load_first_trade_dates()

    try:
        overrides = pd.read_parquet(OVERRIDE_PATH)
    except FileNotFoundError:
        overrides = pd.DataFrame(columns=['date', 'ticker', 'adj_close'])

    if args.search_history:
        series_by_ticker = find_last_good_series(tickers, first_trade_dates=first_trade_dates)
    else:
        series_by_ticker = _load_head_usable_series(tickers, first_trade_dates)

    rows = []
    for ticker in tickers:
        series = series_by_ticker.get(ticker)
        if series is None or series.empty:
            print(
                f'ERROR: {ticker}: HEAD price history is missing, flatlined (nunique<=1), '
                'or truncated; rerun with --search-history'
                if not args.search_history
                else f'ERROR: {ticker}: no usable price data found; nothing to freeze'
            )
            return 1
        rows.append(
            pd.DataFrame({'date': series.index, 'ticker': ticker, 'adj_close': series.to_numpy()})
        )
        print(
            f'{ticker}: freezing {len(series)} prices ({series.index.min().date()} -> {series.index.max().date()})'
        )

    # Drop all prior override rows for the re-frozen tickers so stale
    # weekend/holiday constant-filled rows cannot linger in the parquet.
    if not overrides.empty and 'ticker' in overrides.columns:
        overrides = overrides[~overrides['ticker'].astype(str).str.upper().isin(set(tickers))]

    combined = pd.concat([overrides, *rows], ignore_index=True)
    combined = combined.drop_duplicates(subset=['date', 'ticker'], keep='last')
    combined.to_parquet(OVERRIDE_PATH)
    print(f'Overrides now cover: {sorted(combined["ticker"].unique())}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
