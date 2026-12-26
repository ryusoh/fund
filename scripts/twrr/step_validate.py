#!/usr/bin/env python3
"""Validate generated TWRR pipeline data before it is committed.

The pipeline fully regenerates its time series every run, so a single bad
fetch (e.g. yfinance returning an all-NaN column for a held ticker — the
2026-09-02 ANET incident) silently rewrites history, and the workflow used
to commit the result blindly. This gate checks the new artifacts against
basic invariants and exits non-zero BEFORE the commit step, so a regression
becomes a red workflow run instead of published data.

Invariants:
  1. Coverage: every currently-held ticker has a recent price.
  2. No regression: no ticker's non-null price count dropped vs HEAD.
  3. Delisted ∩ held = empty.
  4. Seam: pipeline market value ≈ holdings × latest real-time prices.
  5. Tail freshness: held tickers must not lag the benchmark indices' last
     price date as a fleet (a stale upstream snapshot flat-lines real
     trading days — the 2026-09-22 incident), and must not repeat the prior
     close as a fleet on a day the benchmarks moved (a forward-fill writes
     the right date with stale values — the 2026-10-02 incident).
"""

from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional, Sequence

import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.utils import strict_json

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

DATA_DIR = PROJECT_ROOT / 'data'
HISTORICAL_PRICES_PATH = DATA_DIR / 'historical_prices.parquet'
HISTORICAL_PRICES_JSON_PATH = DATA_DIR / 'historical_prices.json'
HOLDINGS_DAILY_PATH = DATA_DIR / 'checkpoints' / 'holdings_daily.parquet'
MARKET_VALUE_PATH = DATA_DIR / 'daily_market_value.parquet'
HOLDINGS_DETAILS_PATH = DATA_DIR / 'holdings_details.json'
FUND_DATA_PATH = DATA_DIR / 'fund_data.json'
DELISTED_TICKERS_FILE = DATA_DIR / 'delisted_tickers.csv'

HISTORICAL_PRICES_GIT_PATH = 'data/historical_prices.parquet'
HISTORICAL_PRICES_JSON_GIT_PATH = 'data/historical_prices.json'

# US index benchmarks: they share the price fetch with everything else, so
# their tail date proves which sessions the market was open for.
BENCHMARK_TAIL_TICKERS = ('^GSPC', '^IXIC', '^DJI')


def load_delisted_tickers() -> FrozenSet[str]:
    if not DELISTED_TICKERS_FILE.exists():
        return frozenset()
    frame = pd.read_csv(DELISTED_TICKERS_FILE)
    if 'ticker' not in frame.columns:
        return frozenset()
    return frozenset(frame['ticker'].dropna().astype(str).str.strip().str.upper())


def held_tickers(holdings_daily: pd.DataFrame) -> FrozenSet[str]:
    """Tickers with a non-zero share count on the most recent holdings row."""
    if holdings_daily.empty:
        return frozenset()
    last_row = holdings_daily.iloc[-1]
    # 0.01-share floor: fractional-share rounding leaves dust residues
    # (e.g. -0.00074 shares) on sold-out tickers; those are not positions
    # and must not demand live price coverage.
    return frozenset(last_row[last_row.abs() > 0.01].index.astype(str).str.upper())


def check_held_ticker_coverage(
    prices: pd.DataFrame, held: FrozenSet[str], coverage_days: int = 7
) -> List[str]:
    """Every held ticker must have a positive price within the trailing window."""
    violations = []
    if prices.empty:
        return ['historical prices are empty']
    window = prices.tail(coverage_days)
    for ticker in sorted(held):
        if ticker not in prices.columns:
            violations.append(f'{ticker}: held but has no price column at all')
        elif (window[ticker].dropna() <= 0).any():
            violations.append(
                f'{ticker}: held but has a non-positive price in the last {coverage_days} days'
            )
        elif window[ticker].notna().sum() == 0:
            violations.append(
                f'{ticker}: held but no non-NaN price in the last {coverage_days} days'
            )
    return violations


def check_no_coverage_regression(
    prices: pd.DataFrame, previous_prices: Optional[pd.DataFrame]
) -> List[str]:
    """A ticker's non-null price count must not drop vs the committed data.

    Catches full-history wipes deterministically: the pipeline regenerates the
    whole series each run, so a vanished ticker shows up as a coverage drop.
    The comparison is restricted to the shared date range — a mid-session run
    legitimately ends at the last completed session, one calendar day before
    the committed data, and must not count as a regression.
    """
    if previous_prices is None or previous_prices.empty:
        return []
    violations = []
    current_counts = prices.notna().sum()
    previous_trimmed = previous_prices.loc[previous_prices.index <= prices.index.max()]
    previous_counts = previous_trimmed.notna().sum()
    for ticker in previous_counts.index:
        previous = int(previous_counts[ticker])
        current = int(current_counts.get(ticker, 0))
        if current < previous:
            violations.append(f'{ticker}: non-null price count regressed {previous} -> {current}')
    return violations


def _raw_regression_for_ticker(
    ticker: str,
    prev_series: Dict[str, float],
    curr_series: Dict[str, float],
    max_date: str,
) -> Optional[str]:
    prev_pts = {d: v for d, v in prev_series.items() if d <= max_date and v is not None}
    prev_count = len(prev_pts)
    if prev_count == 0:
        return None
    prev_unique = len(set(prev_pts.values()))
    curr_pts = {d: v for d, v in curr_series.items() if d <= max_date and v is not None}
    curr_count = len(curr_pts)
    curr_unique = len(set(curr_pts.values()))
    # Repairing a flatlined (1-unique-value) series with multi-valued history
    # legitimately drops filled weekend/holiday entries, so allow that repair.
    if prev_unique <= 1 and curr_unique > 1:
        return None
    if curr_count == 0:
        return f'{ticker}: raw price count regressed {prev_count} -> 0'
    if prev_count < 10 and curr_count < prev_count:
        return f'{ticker}: raw price count regressed {prev_count} -> {curr_count}'
    if prev_count >= 10 and (prev_count - curr_count) >= 5 and curr_count < prev_count * 0.8:
        return f'{ticker}: raw price count collapsed {prev_count} -> {curr_count}'
    if prev_unique >= 10 and curr_unique <= 1:
        return f'{ticker}: raw unique prices collapsed {prev_unique} -> {curr_unique}'
    return None


def check_no_raw_coverage_regression(
    raw_prices: Dict[str, Dict[str, float]],
    previous_raw_prices: Optional[Dict[str, Dict[str, float]]],
) -> List[str]:
    """Catch vendor history collapses hidden behind forward/backfill in parquet.

    yfinance often decays a delisted ticker to 1-2 final bars before purging it.
    step03's ffill().bfill() keeps the parquet row count constant at 100%, so
    the parquet check misses Phase-1 corruption. Checking raw historical_prices.json
    catches both truncations and unique-price collapses before they overwrite history.
    """
    if not previous_raw_prices:
        return []
    all_dates = [d for pts in raw_prices.values() if isinstance(pts, dict) for d in pts]
    if not all_dates:
        return ['raw historical prices are empty']
    max_date = max(all_dates)
    violations: List[str] = []
    for ticker in sorted(previous_raw_prices):
        prev_series = previous_raw_prices[ticker]
        if not isinstance(prev_series, dict):
            continue
        curr_series = raw_prices.get(ticker)
        msg = _raw_regression_for_ticker(
            ticker,
            prev_series,
            curr_series if isinstance(curr_series, dict) else {},
            max_date,
        )
        if msg is not None:
            violations.append(msg)
    return violations


def check_delisted_not_held(held: FrozenSet[str], delisted: FrozenSet[str]) -> List[str]:
    overlap = sorted(held & delisted)
    return [f'{ticker}: held but listed in delisted_tickers.csv' for ticker in overlap]


def check_tail_freshness(
    prices: pd.DataFrame,
    held: FrozenSet[str],
    benchmark_tickers: Sequence[str] = BENCHMARK_TAIL_TICKERS,
) -> List[str]:
    """Fail when held tickers lag or flat-line the benchmark tail as a fleet.

    One lagging ticker is normal (a halt, a suspension, a non-US listing's
    calendar); a fleet lagging together means the upstream snapshot was stale
    and the forward-fill is flat-lining real trading days (2026-09-22
    incident: equities stuck at Friday's close while ^GSPC had Monday). A
    single held ticker never trips this — the majority rule needs a fleet.

    Dates alone are not enough: a forward-fill also writes the right DATE
    with stale VALUES (2026-10-02 incident: every held ticker's Friday row was
    bit-identical to Thursday while the benchmarks had real Friday values,
    and the date-based check passed). So when a benchmark's last value moved,
    a held ticker whose tail value is bit-identical to its prior close is a
    forward-fill signature, and a fleet of those fails too.
    """
    bench_series = []
    bench_last = None
    for bench in benchmark_tickers:
        if bench not in prices.columns:
            continue
        valid = prices[bench].dropna()
        if valid.empty:
            continue
        bench_series.append(valid)
        if bench_last is None or valid.index.max() > bench_last:
            bench_last = valid.index.max()
    if bench_last is None or not held:
        return []
    violations = []
    lagging = []
    for ticker in sorted(held):
        if ticker not in prices.columns:
            continue  # the coverage check reports missing columns
        valid = prices[ticker].dropna()
        if not valid.empty and valid.index.max() < bench_last:
            lagging.append(ticker)
    if len(lagging) >= 2 and len(lagging) * 2 > len(held):
        violations.append(
            f'{len(lagging)} of {len(held)} held tickers lag the benchmark tail '
            f'({bench_last.date()}): {", ".join(lagging)}'
        )
    # A benchmark whose tail value moved proves the tail date was a real
    # trading session; a held ticker closing bit-identically on that date is
    # a forward-fill, not a close. Exact equality is the right test: ffill
    # copies bits, and a real close repeating to full float precision is a
    # coincidence the fleet-majority rule absorbs.
    bench_moved = any(
        len(valid) >= 2 and valid.iloc[-1] != valid.iloc[-2]
        for valid in bench_series
        if valid.index.max() == bench_last
    )
    if bench_moved:
        flat = []
        for ticker in sorted(held):
            if ticker not in prices.columns:
                continue  # the coverage check reports missing columns
            valid = prices[ticker].dropna()
            if (
                len(valid) >= 2
                and valid.index.max() == bench_last
                and valid.iloc[-1] == valid.iloc[-2]
            ):
                flat.append(ticker)
        if len(flat) >= 2 and len(flat) * 2 > len(held):
            violations.append(
                f'{len(flat)} of {len(held)} held tickers repeat the prior close on the '
                f'benchmark tail ({bench_last.date()}) — forward-fill signature: '
                f'{", ".join(flat)}'
            )
    return violations


def check_seam_continuity(
    market_value: pd.Series,
    holdings_details: Dict[str, Dict[str, str]],
    latest_prices: Dict[str, Optional[float]],
    tolerance: float,
) -> List[str]:
    """The pipeline's last market value must roughly match the real-time side.

    The historical curve and the live balance are computed by two independent
    paths; this is the check that would have flagged the ANET zeroing on day
    one. Intraday drift between the last close and live prices is expected,
    so the tolerance is generous.
    """
    if market_value.empty:
        return ['market value series is empty']
    held = {
        ticker
        for ticker, details in holdings_details.items()
        if float(details.get('shares', 0) or 0) > 0
    }
    missing = []
    resolved_prices: Dict[str, float] = {}
    for ticker in sorted(held):
        price = latest_prices.get(ticker)
        if price is None or float(price) <= 0:
            missing.append(ticker)
        else:
            resolved_prices[ticker] = float(price)
    if missing:
        return [f'real-time prices missing for held tickers: {", ".join(missing)}']

    pipeline_value = float(market_value.iloc[-1])
    realtime_value = sum(float(holdings_details[t]['shares']) * resolved_prices[t] for t in held)
    if pipeline_value <= 0 or realtime_value <= 0:
        return [f'non-positive balance: pipeline={pipeline_value}, realtime={realtime_value}']
    gap = abs(realtime_value - pipeline_value) / pipeline_value
    if gap > tolerance:
        return [
            f'historical/real-time seam gap {gap:.1%} exceeds {tolerance:.0%} '
            f'(pipeline={pipeline_value:.2f}, realtime={realtime_value:.2f})'
        ]
    return []


def load_previous_prices() -> Optional[pd.DataFrame]:
    """Read the committed historical_prices.parquet from git HEAD, if available."""
    try:
        blob = subprocess.run(
            ['git', 'show', f'HEAD:{HISTORICAL_PRICES_GIT_PATH}'],
            cwd=PROJECT_ROOT,
            capture_output=True,
            check=True,
        ).stdout
        return pd.read_parquet(io.BytesIO(blob))
    except Exception as exc:
        print(f'NOTE: no committed prices at HEAD ({exc}); skipping regression check')
        return None


def load_previous_raw_prices() -> Optional[Dict[str, Dict[str, float]]]:
    """Read the committed historical_prices.json from git HEAD, if available."""
    try:
        blob = subprocess.run(
            ['git', 'show', f'HEAD:{HISTORICAL_PRICES_JSON_GIT_PATH}'],
            cwd=PROJECT_ROOT,
            capture_output=True,
            check=True,
        ).stdout
        payload = strict_json.loads(blob.decode('utf-8'))
        return payload if isinstance(payload, dict) else None
    except Exception as exc:
        print(f'NOTE: no committed raw prices at HEAD ({exc}); skipping raw regression check')
        return None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--tolerance',
        type=float,
        default=0.10,
        help='Max allowed relative gap between pipeline and real-time balance (default: 0.10)',
    )
    parser.add_argument(
        '--coverage-days',
        type=int,
        default=7,
        help='Trailing days in which a held ticker must have a price (default: 7)',
    )
    args = parser.parse_args(argv)

    prices = pd.read_parquet(HISTORICAL_PRICES_PATH)
    raw_prices = (
        strict_json.loads(HISTORICAL_PRICES_JSON_PATH.read_text(encoding='utf-8'))
        if HISTORICAL_PRICES_JSON_PATH.exists()
        else {}
    )
    holdings_daily = pd.read_parquet(HOLDINGS_DAILY_PATH)
    market_value = pd.read_parquet(MARKET_VALUE_PATH)['market_value']
    holdings_details = strict_json.loads(HOLDINGS_DETAILS_PATH.read_text())
    latest_prices = strict_json.loads(FUND_DATA_PATH.read_text())

    held = held_tickers(holdings_daily)
    delisted = load_delisted_tickers()

    checks = {
        'held-ticker coverage': check_held_ticker_coverage(prices, held, args.coverage_days),
        'no coverage regression': check_no_coverage_regression(prices, load_previous_prices()),
        'no raw coverage regression': check_no_raw_coverage_regression(
            raw_prices, load_previous_raw_prices()
        ),
        'delisted not held': check_delisted_not_held(held, delisted),
        'tail freshness vs benchmarks': check_tail_freshness(prices, held),
        'historical/real-time seam': check_seam_continuity(
            market_value, holdings_details, latest_prices, args.tolerance
        ),
    }

    failures = 0
    for name, violations in checks.items():
        if violations:
            failures += len(violations)
            print(f'FAIL {name}:')
            for violation in violations:
                print(f'  - {violation}')
        else:
            print(f'OK   {name}')

    if failures:
        print(f'\n{failures} data validation failure(s); refusing to commit.')
        return 1
    print('\nAll data validation checks passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
