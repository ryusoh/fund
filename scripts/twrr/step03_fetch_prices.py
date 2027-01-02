#!/usr/bin/env python3.11
"""Step 03: Fetch historical adjusted prices with fallbacks and overrides."""

from __future__ import annotations

import json
import logging
import math
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from datetime import time as dtime
from pathlib import Path
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

import pandas as pd
import requests

sys.path.append(str(Path(__file__).parent))
from utils import append_changelog_entry, load_delisted_tickers

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.portfolio.dividend_sources import fetch_vanguard_dividends
from scripts.portfolio.equity_ledger import position_changes
from scripts.utils.security_utils import scrub_secrets

try:
    import atexit
    import shutil
    import tempfile

    import yfinance as yf

    # Configure yfinance to use a temporary directory for timezone cache
    _yf_cache_dir = tempfile.mkdtemp(prefix="yf-cache-")
    yf.set_tz_cache_location(_yf_cache_dir)
    atexit.register(shutil.rmtree, _yf_cache_dir, ignore_errors=True)

    # Suppress yfinance logging about delisted tickers
    logging.getLogger('yfinance').setLevel(logging.ERROR)
except ImportError as exc:  # pragma: no cover - dependency check
    raise RuntimeError('yfinance is required for price fetching. Install it and rerun.') from exc

try:
    from pandas_datareader import data as pdr  # type: ignore
except ImportError:  # pragma: no cover - optional fallback
    pdr = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'data'
CHECKPOINT_DIR = DATA_DIR / 'checkpoints'
TRANSACTIONS_PATH = CHECKPOINT_DIR / 'transactions_with_splits.parquet'
HISTORICAL_PRICES_PATH = DATA_DIR / 'historical_prices.parquet'
OVERRIDE_PATH = DATA_DIR / 'historical_prices_overrides.parquet'
HISTORICAL_PRICES_JSON = DATA_DIR / 'historical_prices.json'

BENCHMARK_TICKERS = ['^GSPC', '^IXIC', '^DJI', '^N225', '^HSI', '^SSEC']

TOTAL_RETURN_PROXIES = ['SPY', 'IVV', 'VOO']

STEP_NAME = 'step-03_prices'
TOOL_NAME = 'codex'

YFINANCE_MAX_BATCH = 25

ET_TZ = ZoneInfo('US/Eastern')
# The regular session closes at 16:00 ET; before that, today's daily bar is
# still forming and is not an official close.
MARKET_CLOSE_ET = dtime(16, 0)
# A price tail this recent that still lags the benchmark tail is a fetch lag
# worth refetching; a series stopped for longer is a halted/acquired ticker.
STALE_TAIL_WINDOW_DAYS = 14
HELD_SHARE_FLOOR = 0.01
CLOSED_COVERAGE_BUFFER_DAYS = 7

# Yahoo's equity daily bars go through a rollover at the 20:00 ET overnight
# open: the just-completed session's bar goes missing until roughly 22:00 ET
# (indices have no overnight session, so they stay current). A run delayed
# into this window sees the whole equity fleet one session stale (2026-10-07/08:
# 165 of 165 at 20:58/21:12 ET; a 21:57 ET run was clean). Poll through the
# window rather than flat-lining the night or failing the validation gate.
ROLLOVER_WINDOW_START = dtime(20, 0)
ROLLOVER_WINDOW_END = dtime(23, 30)
# Fifteen 15-minute attempts cover the full 20:00-23:30 window. Four attempts
# exhausted run #340 at 21:22 ET, before Yahoo's bars settled around 22:00.
ROLLOVER_MAX_ATTEMPTS = 15
ROLLOVER_RETRY_SLEEP_SECONDS = 900


def _in_rollover_window(now_et: datetime) -> bool:
    return ROLLOVER_WINDOW_START <= now_et.time() <= ROLLOVER_WINDOW_END


def _fleet_stale(stale: List[str], tickers: List[str]) -> bool:
    """Fleet-majority staleness is the rollover signature; a few laggards are
    ordinary per-ticker gaps that the fallbacks handle."""
    equity_tickers = [t for t in tickers if t not in BENCHMARK_TICKERS]
    return len(stale) >= 2 and len(stale) * 2 > len(equity_tickers)


# Map normalized tickers (post-cleaning) to vendor-specific symbols
YFINANCE_ALIASES: Dict[str, str] = {
    'BRKB': 'BRK-B',
    'BF.B': 'BF-B',
    'BF_B': 'BF-B',
    '^SSEC': '000001.SS',
}

# Delisted or acquired stocks that cause yfinance lookups to fail and waste time
DELISTED_TICKERS = load_delisted_tickers()


def ensure_directories() -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


def read_transactions() -> pd.DataFrame:
    if not TRANSACTIONS_PATH.exists():
        raise FileNotFoundError(
            f"Missing checkpoint: {TRANSACTIONS_PATH}. Run step-02 before fetching prices."
        )
    try:
        df = pd.read_parquet(TRANSACTIONS_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Reading parquet requires pyarrow or fastparquet. Install one of them and rerun.'
        ) from exc
    return df


def determine_date_range(transactions: pd.DataFrame) -> pd.DatetimeIndex:
    start_date = transactions['trade_date'].min().date()
    now_et = datetime.now(ET_TZ)
    end_date = now_et.date()
    if now_et.time() < MARKET_CLOSE_ET:
        # Today's session is still forming — its daily bar is not an official
        # close, so the series ends at the last completed session.
        end_date -= timedelta(days=1)
    # yfinance end is exclusive; we add one day later during request
    full_range = pd.date_range(start=start_date, end=end_date, freq='D')
    return full_range


def chunked(iterable: Sequence[str], size: int) -> Iterable[List[str]]:
    for i in range(0, len(iterable), size):
        yield list(iterable[i : i + size])


def apply_missing_dividend_adjustments(
    adjusted: pd.Series, close: pd.Series, dividends: Sequence[Sequence[Any]]
) -> Tuple[pd.Series, List[str]]:
    """Add only issuer dividends absent from Yahoo's adjusted-close series.

    Yahoo's pre-ex adjustment ratio should be the post-ex ratio multiplied by
    (previous close - dividend) / previous close. Equal pre/post ratios prove
    the event is missing; any other inconsistent ratio is left untouched.
    """
    result = adjusted.copy()
    raw_close = close.reindex(result.index)
    applied: List[str] = []
    for raw_ex_date, raw_amount in sorted(dividends, key=lambda event: str(event[0])):
        ex_date = pd.Timestamp(str(raw_ex_date))
        if ex_date not in result.index:
            continue
        previous = raw_close.loc[raw_close.index < ex_date].dropna()
        if previous.empty:
            continue
        previous_date = previous.index[-1]
        raw_previous = float(previous.iloc[-1])
        raw_ex = float(raw_close.loc[ex_date])
        adjusted_previous = float(result.loc[previous_date])
        adjusted_ex = float(result.loc[ex_date])
        amount = float(raw_amount)
        values = [raw_previous, raw_ex, adjusted_previous, adjusted_ex, amount]
        if not all(math.isfinite(value) for value in values):
            continue
        if min(raw_previous, raw_ex, adjusted_previous, adjusted_ex) <= 0:
            continue
        if amount < 0 or raw_previous <= amount:
            continue

        pre_ratio = adjusted_previous / raw_previous
        post_ratio = adjusted_ex / raw_ex
        expected_pre_ratio = post_ratio * (1.0 - amount / raw_previous)
        if math.isclose(pre_ratio, expected_pre_ratio, rel_tol=1e-4, abs_tol=1e-6):
            continue
        if not math.isclose(pre_ratio, post_ratio, rel_tol=1e-4, abs_tol=1e-6):
            logging.warning(
                'Skipping uncertain dividend adjustment for %s: pre/post ratios %.8f/%.8f',
                ex_date.date(),
                pre_ratio,
                post_ratio,
            )
            continue

        result.loc[result.index < ex_date] *= 1.0 - amount / raw_previous
        applied.append(ex_date.date().isoformat())
    return result, applied


def apply_issuer_dividend_adjustments(
    ticker: str, adjusted: pd.Series, close: pd.Series
) -> pd.Series:
    """Repair missing adjusted-price dividends using the issuer fallback."""
    if adjusted.empty or close.empty:
        return adjusted
    try:
        dividends = fetch_vanguard_dividends(ticker)
    except Exception as exc:
        logging.warning('Unable to fetch issuer dividends for %s: %s', ticker, exc)
        return adjusted
    if not dividends:
        return adjusted
    result, applied = apply_missing_dividend_adjustments(adjusted, close, dividends)
    if applied:
        logging.info('Applied issuer dividend adjustments for %s: %s', ticker, applied)
    return result


def fetch_yfinance_prices(
    tickers: List[str],
    date_index: pd.DatetimeIndex,
    *,
    nominal: dict[str, pd.Series] | None = None,
):
    import contextlib
    import io

    if not tickers:
        empty = pd.DataFrame(index=date_index)
        return empty, [], []

    normalized = [ticker.upper() for ticker in tickers]
    request_map = {ticker: YFINANCE_ALIASES.get(ticker, ticker) for ticker in normalized}

    start = date_index[0]
    end = date_index[-1] + pd.Timedelta(days=1)  # yfinance exclusive end
    frames: List[pd.DataFrame] = []
    successes: List[str] = []
    failures: List[str] = []

    for batch in chunked(normalized, YFINANCE_MAX_BATCH):
        batch_fetch = [request_map[ticker] for ticker in batch]
        try:
            # Suppress yfinance's direct print statements about failed downloads
            f = io.StringIO()
            with contextlib.redirect_stderr(f):
                with contextlib.redirect_stdout(f):
                    data = yf.download(
                        batch_fetch,
                        start=start.strftime('%Y-%m-%d'),
                        end=end.strftime('%Y-%m-%d'),
                        interval='1d',
                        group_by='column',
                        auto_adjust=False,
                        progress=False,
                        threads=True,
                        actions=False,
                    )
        except Exception as exc:  # pragma: no cover - network failures
            print(f'yfinance batch failed for {batch}: {exc}')
            failures.extend(batch)
            continue

        if data.empty:
            failures.extend(batch)
            continue

        selected = pd.DataFrame(index=data.index)

        def pick_series(symbol: str, use_close: bool, data=data) -> Optional[pd.Series]:
            if isinstance(data.columns, pd.MultiIndex):
                field = 'Close' if use_close else 'Adj Close'
                if field in data.columns.get_level_values(0):
                    try:
                        series = data[field][symbol]
                        return pd.Series(series)  # type: ignore
                    except KeyError:
                        return None
            else:
                cols = {col.upper(): col for col in data.columns}
                key = 'CLOSE' if use_close else 'ADJ CLOSE'
                if key in cols:
                    return pd.Series(data[cols[key]])  # type: ignore
            return None

        for norm in batch:
            fetch_symbol = request_map[norm]
            use_close = norm.endswith('X')
            series = pick_series(fetch_symbol, use_close)
            raw_close = pick_series(fetch_symbol, True)
            if (
                not use_close
                and series is not None
                and not series.empty
                and raw_close is not None
                and not raw_close.empty
            ):
                series = apply_issuer_dividend_adjustments(norm, series, raw_close)

            if series is None or series.empty or not series.notna().any():
                # An all-NaN column is a failed fetch in disguise: yfinance
                # sometimes returns the ticker column with no values at all
                # (rate limit, transient upstream gap). Count it as a failure
                # so fallbacks run — otherwise one flaky batch wipes that
                # ticker's entire price history.
                failures.append(norm)
                continue

            series.name = norm
            selected[norm] = series
            if nominal is not None and raw_close is not None and raw_close.notna().any():
                nominal[norm] = raw_close.reindex(date_index)
            successes.append(norm)

        if selected.empty:
            continue

        selected = selected.reindex(date_index)
        frames.append(selected)

    combined = pd.concat(frames, axis=1) if frames else pd.DataFrame(index=date_index)
    combined = combined.loc[:, ~combined.columns.duplicated()]
    combined.columns = [col.upper() for col in combined.columns]

    return combined, sorted(set(successes)), sorted(set(failures))


_STOOQ_UNSUPPORTED = False


def fetch_stooq_price(ticker: str, start: pd.Timestamp, end: pd.Timestamp) -> Optional[pd.Series]:
    global _STOOQ_UNSUPPORTED
    if pdr is None or _STOOQ_UNSUPPORTED:
        return None
    try:
        df = pdr.DataReader(ticker, 'stooq', start=start, end=end)
        if df.empty or 'Close' not in df.columns:
            return None
        series = df['Close'].sort_index()
        series.index = pd.DatetimeIndex(series.index.date)
        series.name = ticker
        return pd.Series(series)  # type: ignore
    except NotImplementedError as exc:
        _STOOQ_UNSUPPORTED = True
        logging.warning(
            'Stooq fallback unsupported by installed pandas-datareader (%s); disabling for this run',
            exc,
        )
        return None
    except Exception as e:
        # security: remediate silent catch block hiding failures
        logging.error(f"Failed to fetch stooq price for {ticker}: {e}")
        return None


def attempt_fallbacks(
    missing_tickers: List[str],
    date_index: pd.DatetimeIndex,
    start: pd.Timestamp,
    end: pd.Timestamp,
    nominal: dict[str, pd.Series] | None = None,
) -> Dict[str, pd.Series]:
    retrieved: Dict[str, pd.Series] = {}
    for ticker in missing_tickers:
        fetch_symbol = YFINANCE_ALIASES.get(ticker, ticker)
        # Try yfinance single-ticker history first (sometimes succeeds when batch fails)
        try:
            hist = yf.Ticker(fetch_symbol).history(
                start=start.strftime('%Y-%m-%d'),
                end=(end + pd.Timedelta(days=1)).strftime('%Y-%m-%d'),
                interval='1d',
                auto_adjust=False,
                actions=False,
            )
            field = "Close" if ticker.endswith("X") else "Adj Close"
            series = hist[field] if not hist.empty and field in hist.columns else None
            if series is not None and series.notna().any():
                series = series.copy()
                series.index = pd.DatetimeIndex(series.index.date)
                if "Close" in hist and hist["Close"].notna().any():
                    close = hist["Close"].copy()
                    close.index = pd.DatetimeIndex(close.index.date)
                    if field == "Adj Close":
                        series = apply_issuer_dividend_adjustments(ticker, series, close)
                    if nominal is not None:
                        nominal[ticker] = close.reindex(date_index)
                series.name = ticker
                retrieved[ticker] = series
                continue
            logging.warning(f'yfinance history returned no usable rows for {ticker}')
        except Exception as e:
            logging.warning(f"Failed to fetch {ticker} from primary source: {e}")

        # A feed with an unspecified dividend basis cannot replace the
        # adjusted total-return comparators.
        stooq_series = (
            None
            if ticker in TOTAL_RETURN_PROXIES
            else fetch_stooq_price(fetch_symbol, start=start, end=end)
        )
        if stooq_series is not None:
            retrieved[ticker] = stooq_series.rename(ticker)
        else:
            logging.warning(f'No fallback prices available for {ticker}')

    for ticker in list(retrieved):
        retrieved[ticker] = retrieved[ticker].reindex(date_index)
    return retrieved


def _last_valid_date(series: pd.Series) -> Optional[pd.Timestamp]:
    valid = series.dropna()
    if valid.empty:
        return None
    return pd.Timestamp(valid.index.max())


def _merge_fresher(price_df: pd.DataFrame, retrieved: Dict[str, pd.Series]) -> List[str]:
    """Merge retrieved series that extend a ticker's tail; return merged tickers."""
    merged = []
    for ticker, series in retrieved.items():
        new_last = _last_valid_date(series)
        current_last = _last_valid_date(price_df[ticker]) if ticker in price_df.columns else None
        if new_last is not None and (current_last is None or new_last > current_last):
            if ticker in price_df.columns:
                price_df[ticker] = price_df[ticker].combine_first(series)
            else:
                price_df[ticker] = series
            merged.append(ticker)
    return merged


def _fleet_flatlined_tail(
    price_df: pd.DataFrame, tickers: List[str], bench_last: pd.Timestamp
) -> List[str]:
    """Find a fleet whose benchmark-date closes repeat the prior close.

    Yahoo can stamp the current session date while carrying forward the prior
    equity close. Date-based staleness cannot see that shape (2026-11-03 run
    #335), but a moving benchmark proves the tail was a real trading session.
    """
    bench_moved = False
    for bench in BENCHMARK_TICKERS:
        if bench not in price_df.columns:
            continue
        valid = price_df[bench].dropna()
        if len(valid) >= 2 and valid.index.max() == bench_last and valid.iloc[-1] != valid.iloc[-2]:
            bench_moved = True
            break
    if not bench_moved:
        return []

    flatlined = []
    for ticker in tickers:
        if ticker in BENCHMARK_TICKERS or ticker not in price_df.columns:
            continue
        valid = price_df[ticker].dropna()
        if len(valid) >= 2 and valid.index.max() == bench_last and valid.iloc[-1] == valid.iloc[-2]:
            flatlined.append(ticker)
    return sorted(flatlined) if _fleet_stale(flatlined, tickers) else []


def _replace_tail_values(
    price_df: pd.DataFrame,
    retrieved: Dict[str, pd.Series],
    tail_date: pd.Timestamp,
) -> List[str]:
    """Replace suspected forward-filled values with same-date official closes."""
    corrected = []
    for ticker, series in retrieved.items():
        if ticker not in price_df.columns or tail_date not in series.index:
            continue
        value = series.loc[tail_date]
        if pd.isna(value):
            continue
        current = price_df.loc[tail_date, ticker]
        if pd.isna(current) or current != value:
            price_df.loc[tail_date, ticker] = value
            corrected.append(ticker)
    return corrected


POLYGON_GROUPED_DAILY_URL = 'https://api.polygon.io/v2/aggs/grouped/locale/us/market/stocks'
POLYGON_API_PREFIXES = ('https://api.polygon.io/', 'https://api.massive.com/')


def _closes_to_series(
    closes: Dict[str, Dict[pd.Timestamp, float]], date_index: pd.DatetimeIndex
) -> Dict[str, pd.Series]:
    retrieved = {}
    for ticker, points in closes.items():
        series = pd.Series(points).sort_index()
        series.name = ticker
        retrieved[ticker] = series.reindex(date_index)
    return retrieved


def fetch_polygon_daily_closes(
    tickers: List[str], dates: List[pd.Timestamp], date_index: pd.DatetimeIndex
) -> Dict[str, pd.Series]:
    """Official daily closes from Polygon grouped aggregates for the given dates.

    One API call per date covers every US-listed ticker. Use the stable REST
    contract directly: run #340 installed an unpinned SDK whose RESTClient no
    longer exposed get_grouped_daily_aggs, disabling this backstop all night.
    Requires POLYGON_KEY; without it, returns {} and leaves the other recovery
    layers to report any unresolved laggards.
    """
    if not dates:
        return {}
    api_key = os.environ.get('POLYGON_KEY')
    if not api_key:
        print('POLYGON_KEY not set; skipping Polygon stale-tail backstop')
        return {}
    # Map every symbol Polygon might report back to our normalized ticker
    # (we store e.g. BRKB; Yahoo uses BRK-B; Polygon uses BRK.B).
    wanted: Dict[str, str] = {}
    for raw in tickers:
        normalized = raw.upper()
        wanted[normalized] = normalized
        wanted[YFINANCE_ALIASES.get(normalized, normalized).replace('-', '.').upper()] = normalized
    headers = {'Authorization': f'Bearer {api_key}', 'Accept': 'application/json'}
    closes: Dict[str, Dict[pd.Timestamp, float]] = {}
    for day in dates:
        date_str = day.strftime('%Y-%m-%d')
        url: Optional[str] = f'{POLYGON_GROUPED_DAILY_URL}/{date_str}'
        params: Optional[Dict[str, str]] = {'adjusted': 'true', 'include_otc': 'false'}
        try:
            while url:
                resp = requests.get(url, params=params, headers=headers, timeout=30)
                resp.raise_for_status()
                payload = resp.json()
                for agg in payload.get('results') or []:
                    symbol = str(agg.get('T', '') or '').upper()
                    ticker = wanted.get(symbol)
                    close = agg.get('c')
                    if ticker is None or not isinstance(close, (int, float)) or close <= 0:
                        continue
                    closes.setdefault(ticker, {})[day] = float(close)
                next_url = payload.get('next_url')
                if next_url and not str(next_url).startswith(POLYGON_API_PREFIXES):
                    logging.warning('Polygon grouped daily returned an untrusted pagination URL')
                    break
                url = str(next_url) if next_url else None
                params = None  # The provider's next_url already contains its query string.
        except Exception as exc:
            error_msg = scrub_secrets(str(exc), [api_key])
            logging.warning(f'Polygon grouped daily failed for {date_str}: {error_msg}')
    retrieved = _closes_to_series(closes, date_index)
    print(
        f'Polygon stale-tail backstop retrieved {len(retrieved)} of {len(tickers)} tickers '
        f'across {len(dates)} date(s)'
    )
    return retrieved


ALPACA_BARS_URL = 'https://data.alpaca.markets/v2/stocks/bars'
ALPACA_SNAPSHOTS_URL = 'https://data.alpaca.markets/v2/stocks/snapshots'
ALPACA_SNAPSHOT_BATCH_SIZE = 25


def _alpaca_request_symbols(tickers: List[str]) -> Dict[str, str]:
    # Alpaca spells class shares with a dot where Yahoo uses a dash (BRK.B vs
    # our BRKB); map every requested symbol back to the normalized ticker.
    request_symbols: Dict[str, str] = {}
    for raw in tickers:
        normalized = raw.upper()
        symbol = YFINANCE_ALIASES.get(normalized, normalized).replace('-', '.').replace('_', '.')
        request_symbols[symbol.upper()] = normalized
    return request_symbols


def _alpaca_headers(api_key: str, api_secret: str) -> Dict[str, str]:
    return {
        'APCA-API-KEY-ID': api_key,
        'APCA-API-SECRET-KEY': api_secret,
        'Accept': 'application/json',
    }


def fetch_alpaca_snapshot_closes(
    tickers: List[str], dates: List[pd.Timestamp], date_index: pd.DatetimeIndex
) -> Dict[str, pd.Series]:
    """Recover exact-session closes from Alpaca's snapshot endpoint.

    Run #340's bulk-bars request returned 403, while this independent endpoint
    remained available to the real-time fetcher. dailyBar can be the forming
    overnight session, so inspect both daily bars and accept a close only when
    its own timestamp matches a requested session. Never substitute a latest
    trade or a differently dated bar. Requests are chunked for plan limits and
    one failed chunk does not discard successful recoveries from the others.
    """
    if not dates:
        return {}
    api_key = os.environ.get('ALPACA_API_KEY')
    api_secret = os.environ.get('ALPACA_API_SECRET')
    if not api_key or not api_secret:
        print('ALPACA_API_KEY/ALPACA_API_SECRET not set; skipping Alpaca snapshot backstop')
        return {}
    request_symbols = _alpaca_request_symbols(tickers)
    headers = _alpaca_headers(api_key, api_secret)
    wanted_dates = {day.strftime('%Y-%m-%d') for day in dates}
    closes: Dict[str, Dict[pd.Timestamp, float]] = {}
    for batch in chunked(sorted(request_symbols), ALPACA_SNAPSHOT_BATCH_SIZE):
        params = {'symbols': ','.join(batch)}
        try:
            resp = requests.get(ALPACA_SNAPSHOTS_URL, params=params, headers=headers, timeout=30)
            resp.raise_for_status()
            snapshots = resp.json()
        except Exception as exc:
            error_msg = scrub_secrets(str(exc), [api_key, api_secret])
            logging.warning(f'Alpaca snapshot backstop unavailable for {batch}: {error_msg}')
            continue
        for symbol, snapshot in (snapshots or {}).items():
            ticker = request_symbols.get(str(symbol).upper())
            if ticker is None or not isinstance(snapshot, dict):
                continue
            for field in ('dailyBar', 'prevDailyBar'):
                bar = snapshot.get(field) or {}
                session = str(bar.get('t', ''))[:10]
                close = bar.get('c')
                if session not in wanted_dates:
                    continue
                if not isinstance(close, (int, float)) or close <= 0:
                    continue
                closes.setdefault(ticker, {})[pd.Timestamp(session)] = float(close)
    retrieved = _closes_to_series(closes, date_index)
    print(
        f'Alpaca snapshot backstop retrieved {len(retrieved)} of {len(tickers)} tickers '
        f'across {len(dates)} date(s)'
    )
    return retrieved


def fetch_alpaca_daily_closes(
    tickers: List[str], dates: List[pd.Timestamp], date_index: pd.DatetimeIndex
) -> Dict[str, pd.Series]:
    """Daily closes from Alpaca's market-data bars endpoint for the given dates.

    Alpaca serves the just-completed session's regular daily bar from the
    16:00 ET close on, so it is immune to both of the other sources' evening
    gaps: Yahoo's 20:00-23:30 ET daily-bar rollover window and the Polygon
    free plan's refusal to serve same-day grouped daily before its end of day.
    Mutual funds and indices are not Alpaca securities and simply come back
    absent, so this only ever rescues US-listed equities/ETFs. The snapshot
    backstop handles accounts for which this bulk endpoint returns 403.
    """
    if not dates:
        return {}
    api_key = os.environ.get('ALPACA_API_KEY')
    api_secret = os.environ.get('ALPACA_API_SECRET')
    if not api_key or not api_secret:
        print('ALPACA_API_KEY/ALPACA_API_SECRET not set; skipping Alpaca stale-tail backstop')
        return {}
    request_symbols = _alpaca_request_symbols(tickers)
    wanted_dates = {day.strftime('%Y-%m-%d') for day in dates}
    headers = _alpaca_headers(api_key, api_secret)
    params: Dict[str, str] = {
        'symbols': ','.join(sorted(request_symbols)),
        'timeframe': '1Day',
        'start': min(dates).strftime('%Y-%m-%d'),
        # A day past the last wanted date covers the end boundary whether it
        # is interpreted as inclusive or exclusive.
        'end': (max(dates) + pd.Timedelta(days=1)).strftime('%Y-%m-%d'),
        'adjustment': 'all',
        'limit': '10000',
    }
    closes: Dict[str, Dict[pd.Timestamp, float]] = {}
    page_token: Optional[str] = None
    try:
        while True:
            if page_token:
                params['page_token'] = page_token
            resp = requests.get(ALPACA_BARS_URL, params=params, headers=headers, timeout=30)
            resp.raise_for_status()
            payload = resp.json()
            for symbol, bars in (payload.get('bars') or {}).items():
                ticker = request_symbols.get(str(symbol).upper())
                if ticker is None:
                    continue
                for bar in bars or []:
                    # Daily bars are stamped at session midnight, so the date
                    # portion of the RFC-3339 timestamp is the session date.
                    session = str(bar.get('t', ''))[:10]
                    close = bar.get('c')
                    if session not in wanted_dates:
                        continue
                    if not isinstance(close, (int, float)) or close <= 0:
                        continue
                    closes.setdefault(ticker, {})[pd.Timestamp(session)] = float(close)
            page_token = payload.get('next_page_token')
            if not page_token:
                break
    except Exception as exc:
        error_msg = scrub_secrets(str(exc), [api_key, api_secret])
        logging.warning(f'Alpaca stale-tail backstop unavailable: {error_msg}')
        return {}
    retrieved = _closes_to_series(closes, date_index)
    print(
        f'Alpaca stale-tail backstop retrieved {len(retrieved)} of {len(tickers)} tickers '
        f'across {len(dates)} date(s)'
    )
    return retrieved


def _correct_flatlined_tail(
    price_df: pd.DataFrame,
    tickers: List[str],
    bench_last: pd.Timestamp,
    date_index: pd.DatetimeIndex,
) -> List[str]:
    """Replace fleet-wide same-date forward-fills with Alpaca official closes."""
    flatlined = _fleet_flatlined_tail(price_df, tickers, bench_last)
    if not flatlined:
        return []
    print(
        f'Refetching {len(flatlined)} tickers that repeat the prior close on the '
        f'benchmark tail ({bench_last.date()}): {flatlined}'
    )
    retrieved = fetch_alpaca_daily_closes(flatlined, [bench_last], date_index)
    corrected = _replace_tail_values(price_df, retrieved, bench_last)
    unresolved = sorted(set(flatlined) - set(corrected))
    if unresolved:
        snapshots = fetch_alpaca_snapshot_closes(unresolved, [bench_last], date_index)
        corrected.extend(_replace_tail_values(price_df, snapshots, bench_last))
        unresolved = sorted(set(flatlined) - set(corrected))
    if corrected:
        print(f'Alpaca same-date flat-line corrections: {sorted(corrected)}')
    if unresolved:
        print(
            f'Same-date flat-line backstop could not correct {len(unresolved)} of '
            f'{len(flatlined)} tickers at {bench_last.date()}: {unresolved}'
        )
    return unresolved


def refresh_stale_tails(
    price_df: pd.DataFrame,
    tickers: List[str],
    date_index: pd.DatetimeIndex,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> Tuple[pd.DataFrame, List[str]]:
    """Refetch tickers whose price tail lags the benchmark indices.

    Yahoo occasionally serves equity daily bars that stop before the last
    completed session while the index bars in the same response are current.
    Only recently-active tails are refetched — a series that stopped weeks ago
    is a halted/acquired ticker, not a fetch lag.

    Four refetch layers: yfinance single-ticker + stooq, Polygon grouped daily,
    Alpaca bulk daily bars, then Alpaca snapshots. The snapshot layer accepts
    only exact-date completed bars and covers a bulk-bars 403 (run #340).

    Returns the tickers still stale after every layer, which is what the
    rollover retry decision needs: a fleet rescued by a backstop must not keep
    polling Yahoo through the window.
    """
    bench_last = None
    for bench in BENCHMARK_TICKERS:
        if bench not in price_df.columns:
            continue
        last = _last_valid_date(price_df[bench])
        if last is not None and (bench_last is None or last > bench_last):
            bench_last = last
    if bench_last is None:
        return price_df, []

    staleness_floor = bench_last - pd.Timedelta(days=STALE_TAIL_WINDOW_DAYS)
    stale = []
    for ticker in tickers:
        if ticker in BENCHMARK_TICKERS or ticker not in price_df.columns:
            continue
        last = _last_valid_date(price_df[ticker])
        if last is not None and staleness_floor <= last < bench_last:
            stale.append(ticker)
    if not stale:
        return price_df, _correct_flatlined_tail(price_df, tickers, bench_last, date_index)

    print(
        f'Refetching {len(stale)} tickers whose tail predates the benchmark tail '
        f'({bench_last.date()}): {stale}'
    )
    refreshed = _merge_fresher(price_df, attempt_fallbacks(stale, date_index, start, end))
    if refreshed:
        print(f'Stale-tail refetch updated: {refreshed}')
    still_stale = sorted(set(stale) - set(refreshed))
    if still_stale:
        # Yahoo's equity daily bars are unreliable in the ~20:00-22:00 ET
        # rollover window (the just-completed session's bar vanishes while the
        # forming overnight bar takes over), which is exactly when delayed
        # runs land — the yfinance refetch then no-ops for the whole fleet.
        # Backstop with other providers' completed-session bars.
        earliest_tail = min(
            last for t in still_stale if (last := _last_valid_date(price_df[t])) is not None
        )
        missing_days = [
            day for day in date_index if earliest_tail < day <= bench_last and day.weekday() < 5
        ][-5:]
        polygon_retrieved = fetch_polygon_daily_closes(still_stale, missing_days, date_index)
        polygon_refreshed = _merge_fresher(price_df, polygon_retrieved)
        if polygon_refreshed:
            print(f'Polygon backstop updated: {sorted(polygon_refreshed)}')
            refreshed.extend(polygon_refreshed)
            still_stale = sorted(set(stale) - set(refreshed))
    if still_stale:
        alpaca_retrieved = fetch_alpaca_daily_closes(still_stale, missing_days, date_index)
        alpaca_refreshed = _merge_fresher(price_df, alpaca_retrieved)
        if alpaca_refreshed:
            print(f'Alpaca backstop updated: {sorted(alpaca_refreshed)}')
            refreshed.extend(alpaca_refreshed)
            still_stale = sorted(set(stale) - set(refreshed))
    if still_stale:
        # Snapshots carry only the current and previous daily bars, so request
        # at most the latest two missing sessions and filter by exact date.
        snapshots = fetch_alpaca_snapshot_closes(still_stale, missing_days[-2:], date_index)
        snapshot_refreshed = _merge_fresher(price_df, snapshots)
        if snapshot_refreshed:
            print(f'Alpaca snapshot backstop updated: {sorted(snapshot_refreshed)}')
            refreshed.extend(snapshot_refreshed)
            still_stale = sorted(set(stale) - set(refreshed))
    if still_stale:
        # A no-op refetch must be visible before the downstream validation gate.
        print(
            f'Stale-tail refetch could not refresh {len(still_stale)} of {len(stale)} '
            f'tickers; their tails still predate the benchmark tail '
            f'({bench_last.date()}): {still_stale}'
        )
    still_flatlined = _correct_flatlined_tail(price_df, tickers, bench_last, date_index)
    return price_df, sorted(set(still_stale + still_flatlined))


def load_overrides(date_index: pd.DatetimeIndex) -> pd.DataFrame:
    if not OVERRIDE_PATH.exists():
        return pd.DataFrame(index=date_index)
    try:
        override_df = pd.read_parquet(OVERRIDE_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Reading overrides requires pyarrow or fastparquet. Install one of them and rerun.'
        ) from exc

    expected_cols = {'date', 'ticker', 'adj_close'}
    missing_cols = expected_cols - set(map(str.lower, override_df.columns))
    if missing_cols:
        raise ValueError(
            f'Override parquet missing required columns: {sorted(missing_cols)}. Expected {sorted(expected_cols)}.'
        )

    rename_map = {col: col.lower() for col in override_df.columns}
    override_df = override_df.rename(columns=rename_map)
    override_df['date'] = pd.to_datetime(override_df['date'])
    override_df['ticker'] = override_df['ticker'].str.upper()

    pivot = override_df.pivot_table(
        index='date', columns='ticker', values='adj_close', aggfunc='last'
    ).reindex(date_index)
    pivot.index = date_index
    return pivot


def combine_prices(
    base_prices: pd.DataFrame,
    fallback_prices: Dict[str, pd.Series],
    overrides: pd.DataFrame,
    date_index: pd.DatetimeIndex,
) -> pd.DataFrame:
    price_df = base_prices.copy()

    for ticker, series in fallback_prices.items():
        if ticker not in price_df.columns:
            price_df[ticker] = series
        else:
            price_df[ticker] = price_df[ticker].combine_first(series)

    if not overrides.empty:
        override_tickers = overrides.columns.intersection(price_df.columns)
        for ticker in override_tickers:
            price_df[ticker] = price_df[ticker].combine_first(overrides[ticker])
        missing = overrides.columns.difference(price_df.columns)
        if not missing.empty:
            price_df = pd.concat([price_df, overrides[missing]], axis=1)

    price_df = price_df.reindex(date_index).sort_index()
    price_df = price_df.loc[:, sorted(price_df.columns)]
    return price_df


def load_existing_raw_prices(
    date_index: pd.DatetimeIndex, path: Optional[Path] = None
) -> pd.DataFrame:
    """Load previously committed raw prices from historical_prices.json."""
    target = path or HISTORICAL_PRICES_JSON
    if not target.exists():
        return pd.DataFrame(index=date_index)
    try:
        payload = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        logging.warning(f'Could not load existing raw prices from {target}: {exc}')
        return pd.DataFrame(index=date_index)
    if not isinstance(payload, dict):
        return pd.DataFrame(index=date_index)
    series_map: Dict[str, pd.Series] = {}
    for raw_ticker, points in payload.items():
        if not isinstance(points, dict) or not points:
            continue
        ticker = str(raw_ticker).upper()
        series = pd.Series(points, dtype='float64')
        series.index = pd.to_datetime(series.index)
        series_map[ticker] = series.sort_index()
    if not series_map:
        return pd.DataFrame(index=date_index)
    existing = pd.DataFrame(series_map).reindex(date_index)
    return existing.loc[:, sorted(existing.columns)]


def _is_collapsed_history(fresh: pd.Series, previous: pd.Series) -> bool:
    """Detect when a fresh vendor response wiped or severely truncated history."""
    prev_valid = previous.dropna()
    if prev_valid.empty:
        return False
    fresh_valid = fresh.dropna()
    if fresh_valid.empty:
        return True
    prev_count = len(prev_valid)
    if prev_count < 10:
        return len(fresh_valid) < prev_count
    shared_fresh_count = int((fresh_valid.index <= prev_valid.index.max()).sum())
    lost = prev_count - shared_fresh_count
    return lost >= 5 and shared_fresh_count < prev_count * 0.8


def compute_closed_position_windows(
    transactions: pd.DataFrame,
) -> Dict[str, Tuple[pd.Timestamp, pd.Timestamp]]:
    """Return {ticker: (first_trade_date, last_trade_date)} for sold-out positions."""
    if transactions.empty or not {
        'security',
        'trade_date',
        'order_type',
        'adjusted_quantity',
    } <= set(transactions.columns):
        return {}
    df = transactions[['security', 'trade_date', 'order_type', 'adjusted_quantity']].copy()
    df['security'] = df['security'].dropna().astype(str).str.strip().str.upper()
    df = df[df['security'] != '']
    df['trade_date'] = pd.to_datetime(df['trade_date'], errors='coerce').dt.tz_localize(None)
    df = df.dropna(subset=['trade_date', 'adjusted_quantity'])
    if df.empty:
        return {}
    signed = df['adjusted_quantity'].where(
        df['order_type'].astype(str).str.upper() == 'BUY', -df['adjusted_quantity']
    )
    df['trade_date'] = df['trade_date'].dt.normalize()
    balances = position_changes(df, signed).groupby(level=0).last()
    grouped = df.groupby('security').agg(
        first_date=('trade_date', 'min'),
        last_date=('trade_date', 'max'),
    )
    closed = grouped[balances.between(-HELD_SHARE_FLOOR, 0)]
    return {
        str(ticker): (pd.Timestamp(row['first_date']), pd.Timestamp(row['last_date']))
        for ticker, row in closed.iterrows()
    }


def _has_holding_window_coverage(
    series: Optional[pd.Series],
    first_date: pd.Timestamp,
    last_date: pd.Timestamp,
    end_date: pd.Timestamp,
) -> bool:
    """True when committed prices span a closed ticker's full holding window."""
    if series is None:
        return False
    valid = series.dropna()
    if valid.empty or int(valid.nunique()) <= 1:
        return False
    first_valid = pd.Timestamp(valid.index.min())
    last_valid = pd.Timestamp(valid.index.max())
    buffer = pd.Timedelta(days=CLOSED_COVERAGE_BUFFER_DAYS)
    if first_valid > first_date + buffer:
        return False
    if (end_date - last_date).days <= CLOSED_COVERAGE_BUFFER_DAYS:
        return bool(last_valid >= last_date)
    return bool(last_valid >= last_date - buffer)


def _is_closed_ticker_covered(
    ticker: str,
    window: Tuple[pd.Timestamp, pd.Timestamp],
    existing_raw: pd.DataFrame,
    overrides: pd.DataFrame,
    end_date: pd.Timestamp,
) -> bool:
    first_d, last_d = window
    for source in (existing_raw, overrides):
        if ticker in source.columns and _has_holding_window_coverage(
            source[ticker], first_d, last_d, end_date
        ):
            return True
    return False


def select_live_and_frozen_tickers(
    unique_tickers: List[str],
    transactions: pd.DataFrame,
    existing_raw: pd.DataFrame,
    overrides: pd.DataFrame,
    delisted_tickers: FrozenSet[str],
    end_date: pd.Timestamp,
) -> Tuple[List[str], List[str]]:
    """Partition tickers into live-fetch targets vs. frozen closed positions."""
    closed_windows = compute_closed_position_windows(transactions)
    live_fetch: List[str] = []
    frozen_closed: List[str] = []
    for ticker in unique_tickers:
        if ticker in BENCHMARK_TICKERS or ticker in TOTAL_RETURN_PROXIES:
            live_fetch.append(ticker)
        elif ticker in delisted_tickers:
            continue
        elif ticker in closed_windows and _is_closed_ticker_covered(
            ticker, closed_windows[ticker], existing_raw, overrides, end_date
        ):
            frozen_closed.append(ticker)
        else:
            live_fetch.append(ticker)
    return live_fetch, frozen_closed


def preserve_existing_history(
    price_df: pd.DataFrame,
    existing_raw: pd.DataFrame,
    tickers: Iterable[str],
    override_tickers: Iterable[str] = (),
    frozen_tickers: Iterable[str] = (),
) -> Tuple[pd.DataFrame, List[str]]:
    """Preserve committed raw price history for frozen closed positions or collapsed fetches."""
    if existing_raw.empty:
        return price_df, []
    result = price_df.copy()
    override_set = {t.upper() for t in override_tickers}
    frozen_set = {t.upper() for t in frozen_tickers}
    carried_frozen: List[str] = []
    preserved_unexpected: List[str] = []
    preserved_columns: Dict[str, pd.Series] = {}
    for ticker in sorted({t.upper() for t in tickers}):
        if ticker not in existing_raw.columns or not existing_raw[ticker].notna().any():
            continue
        has_fresh = ticker in result.columns and result[ticker].notna().any()
        if ticker in override_set and has_fresh:
            continue
        if ticker not in result.columns or _is_collapsed_history(
            result[ticker], existing_raw[ticker]
        ):
            preserved_columns[ticker] = existing_raw[ticker].copy()
            if ticker in frozen_set:
                carried_frozen.append(ticker)
            else:
                preserved_unexpected.append(ticker)
    if carried_frozen:
        print(
            f'Carried forward committed raw price history for {len(carried_frozen)} '
            'frozen closed position(s).'
        )
    if preserved_unexpected:
        print(
            f'Preserved committed raw price history for {len(preserved_unexpected)} ticker(s) '
            f'with missing or collapsed fresh data: {preserved_unexpected}'
        )
    all_preserved = sorted(carried_frozen + preserved_unexpected)
    if all_preserved:
        result = pd.concat(
            [
                result.drop(columns=list(preserved_columns), errors='ignore'),
                pd.DataFrame(preserved_columns, index=result.index),
            ],
            axis=1,
        )
        result = result.loc[:, sorted(result.columns)]
    return result, all_preserved


def forward_fill_prices(price_df: pd.DataFrame) -> pd.DataFrame:
    return price_df.ffill().bfill()


def archive_closes(
    nominal: dict[str, pd.Series], transactions: list[str], prices: pd.DataFrame, path: Path
) -> None:
    """Keep the original split-only quotes for traded names, including frozen histories."""
    current = pd.DataFrame(
        {t: nominal[t] for t in transactions if t in nominal}, index=prices.index
    )
    if current.empty:
        return
    if path.exists():
        prior = pd.read_parquet(path)
        frozen = prior.columns.intersection(transactions).difference(current.columns)
        current = current.join(prior[frozen])
    current = current.where(prices.reindex_like(current).notna())
    current.sort_index(axis=1).to_parquet(path)


def write_prices(price_df: pd.DataFrame) -> None:
    try:
        price_df.to_parquet(HISTORICAL_PRICES_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. Install one of them and rerun step-03.'
        ) from exc
    print(f'Historical prices written to {HISTORICAL_PRICES_PATH}')


def write_raw_json_prices(raw_df: pd.DataFrame) -> None:
    payload: dict = {}
    if not raw_df.empty:
        for column in raw_df.columns:
            series = raw_df[column].dropna()
            if series.empty:
                continue
            payload[column] = {}
            for idx, value in series.items():
                if pd.notna(value):
                    date_str = pd.to_datetime(idx).strftime('%Y-%m-%d')  # type: ignore
                    payload[column][date_str] = float(value)

    HISTORICAL_PRICES_JSON.write_text(json.dumps(payload, separators=(',', ':')) + "\n")
    print(f'Raw historical prices written to {HISTORICAL_PRICES_JSON}')


def update_status(artifacts: List[str], notes: str) -> None:
    timestamp = datetime.now(tz=timezone.utc).isoformat()
    print(f'[STATUS] {STEP_NAME} ({TOOL_NAME}) @ {timestamp}: {notes} -> {artifacts}')


def summarize(price_df: pd.DataFrame, overrides_applied: List[str]) -> None:
    missing_counts = price_df.isna().sum()
    top_missing = missing_counts.sort_values(ascending=False).head(5)

    print('\nTop tickers by missing price days (after forward fill attempt):')
    if top_missing.empty or top_missing.max() == 0:
        print('  No missing values remaining.')
    else:
        for ticker, count in top_missing.items():
            print(f'  {ticker}: {int(count)} missing days')

    if overrides_applied:
        print('\nTickers with override data applied:')
        print('  ' + ', '.join(sorted(set(overrides_applied))))
    else:
        print('\nNo overrides applied.')

    print('\nPrice DataFrame head:')
    print(price_df.head())


def main() -> None:
    ensure_directories()
    transactions = read_transactions()
    date_index = determine_date_range(transactions)
    transaction_tickers = (
        transactions['security'].dropna().astype(str).str.upper().unique().tolist()
    )
    unique_tickers = sorted(set(transaction_tickers + BENCHMARK_TICKERS + TOTAL_RETURN_PROXIES))
    delisted_in_portfolio = [t for t in unique_tickers if t in DELISTED_TICKERS]

    base_prices = pd.DataFrame(index=date_index)
    failures: List[str] = []
    fallback_data: Dict[str, pd.Series] = {}
    start = date_index[0]
    end = date_index[-1]
    overrides = load_overrides(date_index)
    override_tickers = list(overrides.columns) if not overrides.empty else []
    existing_raw = load_existing_raw_prices(date_index)
    live_tickers, frozen_closed = select_live_and_frozen_tickers(
        unique_tickers,
        transactions,
        existing_raw,
        overrides,
        DELISTED_TICKERS,
        end,
    )
    print(
        f'Fetching prices for {len(live_tickers)} live tickers from {start.date()} to {end.date()} '
        f'(skipping {len(frozen_closed)} frozen closed positions, '
        f'{len(delisted_in_portfolio)} known delisted tickers)'
    )
    preserved_tickers: List[str] = []

    for attempt in range(1, ROLLOVER_MAX_ATTEMPTS + 1):
        nominal: dict[str, pd.Series] = {}
        base_prices, successes, failures = fetch_yfinance_prices(
            live_tickers, date_index, nominal=nominal
        )
        print(f'yfinance success: {len(successes)} tickers, failures: {len(failures)} tickers')
        fallback_data = attempt_fallbacks(failures, date_index, start, end, nominal)
        combined_raw = combine_prices(base_prices, fallback_data, overrides, date_index)
        combined_raw, preserved_tickers = preserve_existing_history(
            combined_raw,
            existing_raw,
            tickers=unique_tickers,
            override_tickers=override_tickers,
            frozen_tickers=frozen_closed,
        )
        combined_raw, stale_tail = refresh_stale_tails(
            combined_raw, live_tickers, date_index, start, end
        )
        # A fleet-wide stale tail inside Yahoo's evening rollover window means
        # the just-completed session's equity bars are temporarily missing;
        # they settle by ~22:00 ET, so wait and refetch rather than failing.
        if not (
            _fleet_stale(stale_tail, live_tickers) and _in_rollover_window(datetime.now(ET_TZ))
        ):
            break
        if attempt < ROLLOVER_MAX_ATTEMPTS:
            print(
                f'Fleet-wide staleness ({len(stale_tail)} of {len(live_tickers)} tickers) '
                f"during Yahoo's daily-bar rollover window; retrying in "
                f'{ROLLOVER_RETRY_SLEEP_SECONDS // 60} min '
                f'(attempt {attempt + 1}/{ROLLOVER_MAX_ATTEMPTS})'
            )
            time.sleep(ROLLOVER_RETRY_SLEEP_SECONDS)

    fallback_tickers = list(fallback_data.keys())
    if fallback_tickers:
        print(f'Fallback sources retrieved {len(fallback_tickers)} tickers: {fallback_tickers}')

    # Delisted tickers count as failures for the purpose of unresolved reporting,
    # unless they were rescued by fallbacks, overrides, or preserved committed history.
    unresolved = sorted(
        set(failures + delisted_in_portfolio)
        - set(fallback_tickers)
        - set(override_tickers)
        - set(preserved_tickers)
    )

    if unresolved:
        print(f'WARNING: Unable to retrieve any prices for tickers: {unresolved}')

    if override_tickers:
        print(f'Overrides available for tickers: {override_tickers}')

    # A price backstop may have replaced a repeated or stale vendor tail.
    for symbol in preserved_tickers:
        nominal.pop(symbol, None)
    for symbol, close in nominal.items():
        source = fallback_data[symbol] if symbol in fallback_data else base_prices[symbol]
        nominal[symbol] = close.where(source.eq(combined_raw[symbol]))
    archive_closes(
        nominal, transaction_tickers, combined_raw, CHECKPOINT_DIR / "quoted_closes.parquet"
    )
    write_raw_json_prices(combined_raw)

    combined = forward_fill_prices(combined_raw)
    write_prices(combined)

    artifacts = [f"./{HISTORICAL_PRICES_PATH.relative_to(PROJECT_ROOT)}"]
    update_status(artifacts, 'Fetched historical adjusted prices with fallbacks and overrides.')
    changelog_notes = []
    if override_tickers:
        changelog_notes.append(f"Overrides applied for: {', '.join(sorted(set(override_tickers)))}")
    if preserved_tickers:
        changelog_notes.append(
            f"Preserved history for: {', '.join(sorted(set(preserved_tickers)))}"
        )
    if unresolved:
        changelog_notes.append(f"Unresolved tickers: {', '.join(unresolved)}")
    changelog_note = '; '.join(changelog_notes)

    append_changelog_entry(
        STEP_NAME, artifacts, f"Fetched/merged historical prices. {changelog_note}"
    )
    summarize(combined, override_tickers)


if __name__ == '__main__':
    main()
