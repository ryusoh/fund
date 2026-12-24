#!/usr/bin/env python3
"""Generate dividend yield and income time-series for the portfolio.

Reads daily holdings, historical prices, and dividend data from yfinance.
Calculates:
1. Aggregate Portfolio Forward Dividend Yield (%)
2. Trailing 12-Month (TTM) Cash Dividends Collected (Absolute $)
"""

import atexit
import csv
import json
import logging
import shutil
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional

import pandas as pd
import yfinance as yf

# Configure yfinance to use a temporary directory for timezone cache
_yf_cache_dir = tempfile.mkdtemp(prefix="yf-cache-")
yf.set_tz_cache_location(_yf_cache_dir)
atexit.register(shutil.rmtree, _yf_cache_dir, ignore_errors=True)

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.portfolio.dividend_sources import (  # noqa: E402
    fetch_vanguard_dividends,
    merge_dividend_histories,
)

DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = DATA_DIR / "output" / "figures"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"

HOLDINGS_PATH = CHECKPOINT_DIR / "holdings_daily.parquet"
PRICES_PATH = DATA_DIR / "historical_prices.parquet"
DIVIDEND_CACHE_PATH = CHECKPOINT_DIR / "dividend_cache.json"
DELISTED_TICKERS_FILE = DATA_DIR / "delisted_tickers.csv"
OUTPUT_FILE = DATA_DIR / "yield_data.json"
HELD_SHARE_FLOOR = 0.01

TICKER_MAP = {
    'BRKB': 'BRK-B',
    'BRK.B': 'BRK-B',
    'BFB': 'BF-B',
}


def load_dividend_cache() -> Dict[str, Any]:
    """Load cached dividend data."""
    if DIVIDEND_CACHE_PATH.exists():
        try:
            with DIVIDEND_CACHE_PATH.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return dict(data)
        except Exception as e:
            logging.warning(f"Error loading dividend cache: {e}")
    return {}


def save_dividend_cache(cache: Dict[str, Any]):
    """Save dividend data to cache."""
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with DIVIDEND_CACHE_PATH.open("w", encoding="utf-8") as f:
            json.dump(cache, f, indent=4)
    except Exception as e:
        logging.error(f"Error saving dividend cache: {e}")


def load_delisted_tickers() -> FrozenSet[str]:
    """Load known delisted tickers from CSV so yield fetches skip dead symbols."""
    if not DELISTED_TICKERS_FILE.exists():
        return frozenset()
    tickers = set()
    try:
        with DELISTED_TICKERS_FILE.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ticker = (row.get("ticker") or "").strip().upper()
                if ticker:
                    tickers.add(ticker)
    except Exception as e:
        logging.warning(f"Error loading delisted tickers: {e}")
    return frozenset(tickers)


def _held_tickers_from_holdings(holdings_df: pd.DataFrame) -> FrozenSet[str]:
    """Return tickers with net shares above HELD_SHARE_FLOOR on the latest row."""
    if holdings_df.empty:
        return frozenset()
    last_row = holdings_df.iloc[-1]
    return frozenset(
        str(col).upper()
        for col, val in last_row.items()
        if col != "date" and pd.notna(val) and abs(float(val)) > HELD_SHARE_FLOOR
    )


def fetch_dividends(
    tickers: List[str],
    cache: Dict[str, Any],
    held_tickers: Optional[FrozenSet[str]] = None,
    delisted_tickers: Optional[FrozenSet[str]] = None,
) -> Dict[str, Any]:
    """Fetch historical dividends for held/uncached tickers, preserving cached history."""
    updated = False
    for ticker_symbol in tickers:
        ticker_upper = ticker_symbol.upper()
        if delisted_tickers and ticker_upper in delisted_tickers:
            continue
        if held_tickers is not None and ticker_upper not in held_tickers and ticker_symbol in cache:
            continue

        yf_sym = TICKER_MAP.get(ticker_symbol, ticker_symbol)
        logging.info(f"Fetching dividends for {ticker_symbol}...")
        try:
            t = yf.Ticker(yf_sym)
            divs = t.dividends
            if divs is None or divs.empty:
                if not cache.get(ticker_symbol):
                    cache[ticker_symbol] = []
                    updated = True
            else:
                # Never let a stale non-empty Yahoo response erase cached events.
                yahoo_history = [[d.strftime("%Y-%m-%d"), float(v)] for d, v in divs.items()]
                cache[ticker_symbol] = merge_dividend_histories(
                    cache.get(ticker_symbol, []), yahoo_history
                )
                updated = True
        except Exception as e:
            logging.error(f"Error fetching {ticker_symbol}: {e}")
            if ticker_symbol not in cache:
                cache[ticker_symbol] = []
                updated = True

        try:
            issuer_history = fetch_vanguard_dividends(ticker_symbol)
            if issuer_history:
                merged_history = merge_dividend_histories(
                    cache.get(ticker_symbol, []), issuer_history
                )
                if merged_history != cache.get(ticker_symbol):
                    cache[ticker_symbol] = merged_history
                    updated = True
        except Exception as e:
            logging.warning(f"Error fetching issuer dividends for {ticker_symbol}: {e}")

    if updated:
        save_dividend_cache(cache)
    return cache


def _calculate_daily_yield(
    current_date, holdings_df, prices_df, ticker_ttm_divs, ticker_divs, tickers
):
    portfolio_market_value = 0.0
    portfolio_forward_dividend_income = 0.0
    portfolio_ttm_dividend_collected = 0.0
    portfolio_daily_dividend = 0.0
    daily_dividends_by_ticker = {}

    date_str = current_date.strftime("%Y-%m-%d")
    ttm_start = current_date - timedelta(days=365)

    for t in tickers:
        shares = holdings_df.at[current_date, t]
        if shares <= 0:
            continue

        # Skip tickers without price data (e.g., delisted stocks not in prices DataFrame)
        if t not in prices_df.columns:
            continue

        price = prices_df.at[current_date, t]
        if pd.isna(price) or price <= 0:
            continue

        portfolio_market_value += shares * price

        # 1. Forward Dividend Income (Proxy using TTM sum at this date)
        annual_div_per_share = ticker_ttm_divs[t].at[current_date]
        portfolio_forward_dividend_income += shares * annual_div_per_share

        # 2. TTM Dividends Collected (Actual cash based on historical shares)
        div_series = ticker_divs[t]
        ttm_div_events = div_series[
            (div_series.index > ttm_start) & (div_series.index <= current_date)
        ]
        for ex_date, amt in ttm_div_events.items():
            if ex_date in holdings_df.index:
                portfolio_ttm_dividend_collected += holdings_df.at[ex_date, t] * amt

        # 3. Daily dividends received on exactly this date
        if current_date in div_series.index:
            ticker_div = holdings_df.at[current_date, t] * div_series.at[current_date]
            if ticker_div > 0:
                portfolio_daily_dividend += ticker_div
                daily_dividends_by_ticker[t] = round(ticker_div, 2)

    forward_yield = 0.0
    if portfolio_market_value > 0:
        forward_yield = (portfolio_forward_dividend_income / portfolio_market_value) * 100.0

    return {
        "date": date_str,
        "forward_yield": round(forward_yield, 4),
        "ttm_income": round(portfolio_ttm_dividend_collected, 2),
        "market_value": round(portfolio_market_value, 2),
        "daily_dividend": round(portfolio_daily_dividend, 2),
        "daily_dividends_by_ticker": daily_dividends_by_ticker,
    }


def calculate_yield_data():
    """Main calculation logic."""
    if not HOLDINGS_PATH.exists() or not PRICES_PATH.exists():
        logging.error("Required data files (holdings/prices) not found.")
        return

    holdings_df = pd.read_parquet(HOLDINGS_PATH)
    prices_df = pd.read_parquet(PRICES_PATH)

    # Ensure indices are datetime
    holdings_df.index = pd.to_datetime(holdings_df.index)
    prices_df.index = pd.to_datetime(prices_df.index)

    # Common date range
    start_date = max(holdings_df.index.min(), prices_df.index.min())
    end_date = min(holdings_df.index.max(), prices_df.index.max())

    dates = pd.date_range(start=start_date, end=end_date, freq='D')

    # Reindex to full date range and forward fill
    holdings_df = holdings_df.reindex(dates).ffill().fillna(0)
    prices_df = prices_df.reindex(dates).ffill()

    tickers = [c for c in holdings_df.columns if c != 'date']
    held_tickers = _held_tickers_from_holdings(holdings_df)
    delisted_tickers = load_delisted_tickers()
    dividend_cache = load_dividend_cache()
    dividend_cache = fetch_dividends(
        tickers,
        dividend_cache,
        held_tickers=held_tickers,
        delisted_tickers=delisted_tickers,
    )

    # Pre-process dividends into Series for faster access and pre-calculate TTM
    ticker_divs = {}
    ticker_ttm_divs = {}  # Pre-calculated TTM sum for forward yield proxy

    for t in tickers:
        div_data = dividend_cache.get(t, [])
        if div_data:
            df = pd.DataFrame(div_data, columns=['date', 'amount'])
            df['date'] = pd.to_datetime(df['date']).dt.tz_localize(None)
            df = df.set_index('date')['amount']
            s = df.sort_index()
            ticker_divs[t] = s

            # Pre-calculate TTM sum for each possible date in our range
            # We want the sum of dividends in [d - 365 days, d]
            full_range_s = s.reindex(dates.union(s.index)).fillna(0)
            # Rolling 365D sum
            ticker_ttm_divs[t] = (
                full_range_s.rolling(window=pd.Timedelta(days=365)).sum().reindex(dates)
            )
        else:
            ticker_divs[t] = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
            ticker_ttm_divs[t] = pd.Series(0.0, index=dates)

    results = []

    logging.info(f"Processing {len(dates)} days...")

    for current_date in dates:
        results.append(
            _calculate_daily_yield(
                current_date, holdings_df, prices_df, ticker_ttm_divs, ticker_divs, tickers
            )
        )

    # Save to JSON
    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    logging.info(f"Yield data saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    calculate_yield_data()
