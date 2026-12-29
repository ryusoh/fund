#!/usr/bin/env python3
"""Generate dividend yield and income time-series for the portfolio.

Reads daily holdings, historical prices, and dividend data from yfinance.
Calculates:
1. Indicated annual yield from trailing distributions at current holdings (%)
2. Trailing 365-day gross dividend entitlement on ex-dates (USD)
"""

import atexit
import csv
import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional

import numpy as np
import pandas as pd
import yfinance as yf

# Configure yfinance to use a temporary directory for timezone cache
_yf_cache_dir = tempfile.mkdtemp(prefix="yf-cache-")
yf.set_tz_cache_location(_yf_cache_dir)
atexit.register(shutil.rmtree, _yf_cache_dir, ignore_errors=True)

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.portfolio.archive_units import align_archives  # noqa: E402
from scripts.portfolio.dividend_sources import (  # noqa: E402
    fetch_vanguard_dividends,
    merge_dividend_histories,
)
from scripts.portfolio.equity_ledger import distributions, equity_ledger  # noqa: E402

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

    unresolved = sorted(set(tickers) - set(cache))
    if unresolved:
        raise ValueError(f"Missing dividend history for {', '.join(unresolved)}")
    if updated:
        save_dividend_cache(cache)
    return cache


def build_ledger(
    holdings: pd.DataFrame, prices: pd.DataFrame, *, offline: bool = False
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Refresh distributions once, and use the unfilled observation dates as the price clock."""
    source = PRICES_PATH.with_suffix(".json")
    if not source.is_file():
        raise FileNotFoundError("Unfilled prices required. Run step-03 first.")
    observations = pd.DataFrame(json.loads(source.read_text(encoding="utf-8")))
    observations.index = pd.to_datetime(observations.index)
    observed = observations.reindex(prices.index)
    if "^GSPC" not in observed or observed["^GSPC"].dropna().empty:
        raise ValueError("Missing session reference in the unfilled market data.")
    reference = observed["^GSPC"].dropna()
    if (~np.isfinite(reference) | reference.le(0)).any():
        raise ValueError("Invalid session reference in the unfilled market data.")
    common = observed.columns.intersection(prices.columns)
    diff = ~np.isclose(observed[common], prices[common], rtol=1e-8, atol=1e-8)
    if (observed[common].notna() & diff).any().any():
        raise ValueError("Unfilled historical observations disagree with the price checkpoint.")
    prices = observed
    checkpoint = HOLDINGS_PATH.with_name("quoted_closes.parquet")
    quotes = pd.read_parquet(checkpoint) if checkpoint.is_file() else None
    delisted = load_delisted_tickers()
    history = load_dividend_cache()
    if not offline:
        history = fetch_dividends(
            list(holdings.columns),
            history,
            held_tickers=_held_tickers_from_holdings(holdings),
            delisted_tickers=delisted,
        )
    payments = distributions(history, holdings.columns)
    marks, income = equity_ledger(
        holdings, prices, payments, quoted_closes=quotes, delisted=delisted
    )
    archive_quotes = os.getenv("TWRR_ARCHIVE_QUOTES")
    marks, aligned = align_archives(
        HOLDINGS_PATH.parent,
        marks,
        payments,
        source=Path(archive_quotes) if archive_quotes else None,
    )
    if aligned is not payments:
        opening = holdings.shift(fill_value=0.0).where(lambda frame: frame > HELD_SHARE_FLOOR, 0.0)
        income = aligned.reindex_like(holdings).fillna(0.0) * opening
    return marks, income, aligned


def write_yield_data(
    holdings: pd.DataFrame, market_value: pd.Series, income: pd.DataFrame, payments: pd.DataFrame
) -> None:
    """Cash belongs to the opening holder, including positions sold on the ex-date."""
    dates = holdings.index
    annual = payments.reindex(payments.index.union(dates), fill_value=0.0).rolling("365D").sum()
    projected = (holdings.where(holdings > HELD_SHARE_FLOOR, 0.0) * annual.reindex(dates)).sum(
        axis=1
    )
    yields = (100 * projected / market_value.where(market_value > 0)).fillna(0)
    daily = income.sum(axis=1)
    trailing = daily.rolling("365D").sum()
    results = []
    for day in dates:
        cash = income.loc[day]
        results.append(
            {
                "date": day.strftime("%Y-%m-%d"),
                "forward_yield": round(float(yields.at[day]), 4),
                "ttm_income": round(float(trailing.at[day]), 2),
                "market_value": round(float(market_value.at[day]), 2),
                "daily_dividend": round(float(daily.at[day]), 2),
                "daily_dividends_by_ticker": {
                    t: round(float(v), 2) for t, v in cash[cash > 0].items()
                },
            }
        )
    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, allow_nan=False)
    logging.info("Yield data saved to %s", OUTPUT_FILE)


def calculate_yield_data():
    """Generate the yield report independently from the holdings checkpoint."""
    if not HOLDINGS_PATH.exists() or not PRICES_PATH.exists():
        logging.error("Required data files (holdings/prices) not found.")
        return
    holdings = pd.read_parquet(HOLDINGS_PATH).drop(columns="date", errors="ignore")
    prices = pd.read_parquet(PRICES_PATH)
    marks, income, payments = build_ledger(
        holdings, prices, offline=os.getenv("TWRR_OFFLINE") == "1"
    )
    held = holdings > HELD_SHARE_FLOOR
    if (held & (~np.isfinite(marks) | marks.le(0))).any().any():
        raise ValueError("Missing or invalid price for a held position.")
    market_value = (holdings * marks).where(held, 0.0).sum(axis=1)
    write_yield_data(holdings, market_value, income, payments)


if __name__ == "__main__":
    calculate_yield_data()
