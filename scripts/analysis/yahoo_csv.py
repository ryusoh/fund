"""Import Yahoo-compatible stock-info CSV snapshots into the screener cache.

Acquisition is deliberately outside this module: any harness or manual export can
supply the CSV. Imports are offline and write only to the caller-selected cache.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CACHE_PATH = ROOT / '.agents' / 'state' / 'screener_cache.json'

NUMERIC_FIELDS = frozenset(
    {
        'averageVolume',
        'currentPrice',
        'ebitda',
        'enterpriseToEbitda',
        'enterpriseValue',
        'fiftyTwoWeekHigh',
        'forwardPE',
        'freeCashflow',
        'grossMargins',
        'marketCap',
        'operatingCashflow',
        'operatingMargins',
        'regularMarketPrice',
        'returnOnEquity',
        'revenueGrowth',
        'totalCash',
        'totalDebt',
        'totalRevenue',
        'trailingPE',
    }
)
NULL_VALUES = frozenset({'', 'n/a', 'na', 'nan', 'none', 'null'})


def _parse_numeric(field: str, value: str, row_number: int) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(f'row {row_number}: {field} must be a finite number') from exc
    if not math.isfinite(number):
        raise ValueError(f'row {row_number}: {field} must be a finite number')
    return number


def _parse_row(row: dict[str, Any], row_number: int) -> tuple[str, dict[str, Any]]:
    if None in row:
        raise ValueError(f'row {row_number}: more values than CSV columns')
    symbol = str(row.get('symbol') or '').strip().upper()
    if not symbol:
        raise ValueError(f'row {row_number}: symbol is required')

    info: dict[str, Any] = {}
    for field, raw_value in row.items():
        value = str(raw_value or '').strip()
        if field == 'symbol' or value.lower() in NULL_VALUES:
            continue
        info[field] = _parse_numeric(field, value, row_number) if field in NUMERIC_FIELDS else value
    info['symbol'] = symbol
    return symbol, info


def read_yahoo_stock_info(csv_path: Path) -> dict[str, dict[str, Any]]:
    """Read one or more stock-info rows, keyed by uppercase ticker symbol."""
    snapshots: dict[str, dict[str, Any]] = {}
    with csv_path.open(newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or 'symbol' not in reader.fieldnames:
            raise ValueError("CSV must contain a 'symbol' column")
        for row_number, row in enumerate(reader, start=2):
            symbol, info = _parse_row(row, row_number)
            if symbol in snapshots:
                raise ValueError(f"row {row_number}: duplicate symbol '{symbol}'")
            snapshots[symbol] = info
    if not snapshots:
        raise ValueError('CSV contains no ticker rows')
    return snapshots


def import_yahoo_csv(
    csv_path: Path, cache_path: Path, *, fetched_at: datetime.datetime | None = None
) -> list[str]:
    """Merge CSV snapshots into a screener cache and return imported symbols."""
    observed_at = fetched_at or datetime.datetime.now(datetime.timezone.utc)
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError('fetched_at must be timezone-aware')
    snapshots = read_yahoo_stock_info(csv_path)

    cache: dict[str, Any] = {}
    if cache_path.exists():
        loaded = json.loads(cache_path.read_text(encoding='utf-8'))
        if not isinstance(loaded, dict):
            raise ValueError('existing screener cache must be a JSON object')
        cache = loaded

    timestamp = observed_at.isoformat()
    for symbol, info in snapshots.items():
        cache[symbol] = {'fetchedAt': timestamp, 'info': info}

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps(cache, indent=2, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8'
    )
    return sorted(snapshots)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_path', type=Path, metavar='CSV', help='Yahoo stock-info CSV snapshot')
    parser.add_argument(
        '--cache', type=Path, default=DEFAULT_CACHE_PATH, help='Screener cache path'
    )
    args = parser.parse_args(argv)
    try:
        symbols = import_yahoo_csv(args.csv_path, args.cache)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'{parser.prog}: error: {exc}\n')
    print(
        f"Imported {len(symbols)} Yahoo snapshot{'s' if len(symbols) != 1 else ''}: {', '.join(symbols)}"
    )
    print(f'Cache: {args.cache}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
