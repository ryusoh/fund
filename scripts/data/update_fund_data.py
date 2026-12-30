import argparse
import atexit
import json
import logging
import math
import os
import shutil
import sys
import tempfile
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pandas as pd
import pytz
import requests
import yfinance as yf

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.utils.market_sessions import session_on_or_before
from scripts.utils.security_utils import scrub_secrets

# Configure yfinance to use a temporary directory for timezone cache to avoid [Errno 17] in CI
# Use a secure temporary directory to avoid security vulnerabilities
cache_dir = Path(tempfile.mkdtemp(prefix="yf-cache-"))
yf.set_tz_cache_location(str(cache_dir))
atexit.register(shutil.rmtree, cache_dir, ignore_errors=True)

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_HOLDINGS_PATH = BASE_DIR / "data" / "holdings_details.json"
DEFAULT_OUTPUT_PATH = BASE_DIR / "data" / "fund_data.json"

ET_TZ = pytz.timezone("US/Eastern")
# The regular session ends at 16:00 ET; the overnight session opens at 20:00
# ET. Only between the two is a provider's "current daily bar" guaranteed to
# hold the just-completed session's official close.
_POST_CLOSE_START = dtime(16, 0)
_OVERNIGHT_START = dtime(20, 0)


def _in_post_close_window(now_et: datetime) -> bool:
    return _POST_CLOSE_START <= now_et.time() < _OVERNIGHT_START


def _alpaca_bar_session_date(daily_bar: Dict[str, Any]) -> Optional[str]:
    """Session date (YYYY-MM-DD) of an Alpaca daily bar.

    Daily bars are stamped at session midnight ET, so the date portion of the
    RFC-3339 timestamp is the session date. During the overnight session the
    bar has already rolled to the next trading day.
    """
    ts = daily_bar.get("t")
    if isinstance(ts, str) and len(ts) >= 10:
        return ts[:10]
    return None


def _select_alpaca_close(snapshot: Dict[str, Any], now_et: datetime) -> Optional[float]:
    """Last completed regular-session close from an Alpaca snapshot.

    dailyBar holds the official close when it is dated before today
    (weekend/holiday runs), when it is dated today and the regular session has
    ended (≥16:00 ET — including Friday night, when the bar does NOT roll to
    the next trading day because there is no overnight session; the 2026-10-02
    incident wrote Thursday's prevDailyBar as the baseline), or between 16:00
    and 20:00 ET when the date is unavailable. During overnight (Mon–Thu) and
    regular hours it is the forming bar, so prevDailyBar is the baseline.
    """
    daily = snapshot.get("dailyBar") or {}
    prev_daily = snapshot.get("prevDailyBar") or {}
    bar_session = _alpaca_bar_session_date(daily)
    today = now_et.date().isoformat()
    if (
        (bar_session is not None and bar_session < today)
        or _in_post_close_window(now_et)
        or (bar_session == today and now_et.time() >= _POST_CLOSE_START)
    ):
        primary, secondary = daily, prev_daily
    else:
        primary, secondary = prev_daily, daily
    price = primary.get("c") or secondary.get("c")
    if not price:
        price = (snapshot.get("latestTrade") or {}).get("p")
    return price


def _polygon_agg_session_date(agg: Any) -> Optional[str]:
    """Session date (YYYY-MM-DD) of a Polygon aggregate (ms epoch, UTC)."""
    ts = getattr(agg, "timestamp", None)
    if not isinstance(ts, (int, float)) or ts <= 0:
        return None
    epoch_days = int(ts) // 86_400_000
    return (date(1970, 1, 1) + timedelta(days=epoch_days)).isoformat()


def _agg_close(agg: Any) -> Optional[float]:
    close = getattr(agg, "close", None)
    if isinstance(close, (int, float)) and close > 0:
        return float(close)
    return None


def _select_polygon_close(snapshot: Any, now_et: datetime) -> Optional[float]:
    """Last completed regular-session close from a Polygon snapshot.

    Same session semantics as _select_alpaca_close: day is the official close
    when dated before today, when dated today after 16:00 ET (including Friday
    night, when the agg does not roll to the next trading day), or between
    16:00 and 20:00 ET when the timestamp is unavailable; otherwise prev_day is.
    """
    day = getattr(snapshot, "day", None)
    prev_day = getattr(snapshot, "prev_day", None)
    day_session = _polygon_agg_session_date(day)
    today = now_et.date().isoformat()
    if (
        (day_session is not None and day_session < today)
        or _in_post_close_window(now_et)
        or (day_session == today and now_et.time() >= _POST_CLOSE_START)
    ):
        primary, secondary = day, prev_day
    else:
        primary, secondary = prev_day, day
    price = _agg_close(primary) or _agg_close(secondary)
    if not price and getattr(snapshot, "last_trade", None):
        price = snapshot.last_trade.price
    return price


def _last_completed_close(col: pd.Series, now_et: datetime) -> Optional[float]:
    """Last daily close, skipping the bar whose session has not completed.

    Two forming-bar shapes: a bar dated today before 16:00 ET (regular session
    still open), and a bar dated *tomorrow* during the 20:00-24:00 ET overnight
    window — Yahoo rolls the daily bar to the next trading day at the overnight
    open, so the forming bar escapes a plain today-comparison (2026-09-30
    incident: the 20:27 ET run wrote overnight quotes as the baseline).
    """
    series = col.dropna()
    if series.empty:
        return None
    last_ts = series.index[-1]
    last_date = last_ts.date() if hasattr(last_ts, "date") else None
    if last_date is not None and (
        last_date > now_et.date()
        or (last_date == now_et.date() and now_et.time() < _POST_CLOSE_START)
    ):
        series = series.iloc[:-1]
        if series.empty:
            return None
    return float(series.iloc[-1])


def get_tickers_from_holdings(holdings_file_path: Path) -> List[str]:
    """Reads tickers from the holdings_details.json file."""
    try:
        with holdings_file_path.open("r", encoding="utf-8") as f:
            holdings_data: Dict[str, Any] = json.load(f)
        return list(holdings_data.keys())
    except FileNotFoundError:
        logging.error(f"Holdings file not found at {holdings_file_path}. No tickers to fetch.")
        return []
    except json.JSONDecodeError:
        logging.error(
            f"Could not decode JSON from {holdings_file_path}. Ensure it's a valid JSON dictionary."
        )
        return []
    except Exception as e:
        logging.error(f"Error reading tickers from {holdings_file_path}: {e}")
        return []


def completed_session(now: datetime) -> str:
    day = now.date()
    if now.time() < _POST_CLOSE_START:
        day -= timedelta(days=1)
    return session_on_or_before(day).isoformat()


def _matched_bar(bars: list[dict[str, Any]], session: str) -> float | None:
    for bar in bars:
        if _alpaca_bar_session_date(bar) == session:
            return bar.get("c")
    return None


def get_alpaca_prices(
    ticker_list: List[str], *, session: str | None = None
) -> Dict[str, Optional[float]]:
    """
    Fetches latest prices using Alpaca Market Data API.
    """
    data: Dict[str, Optional[float]] = {t: None for t in ticker_list}
    if not ticker_list:
        return data

    api_key = os.environ.get("ALPACA_API_KEY")
    api_secret = os.environ.get("ALPACA_API_SECRET")

    if not api_key or not api_secret:
        logging.error("Missing Alpaca API credentials. Cannot fetch from Alpaca.")
        return data

    safe_api_key = os.environ.get("ALPACA_API_KEY")
    safe_api_secret = os.environ.get("ALPACA_API_SECRET")

    try:
        symbols = ",".join(ticker_list)
        headers = {
            "APCA-API-KEY-ID": api_key,
            "APCA-API-SECRET-KEY": api_secret,
            "Accept": "application/json",
        }

        # Never pass feed=overnight: with the overnight feed Alpaca's
        # dailyBar/prevDailyBar become overnight-SESSION bars (20:00-04:00 ET),
        # so _select_alpaca_close would return an overnight-session close, not
        # the regular-session baseline (2026-10-01 incident: VT 158.75 / GOOG
        # 348.48 written vs. true closes 157.80 / 334.93). The default feed
        # keeps the daily bars regular-session, which the selection handles.
        et_now = datetime.now(ET_TZ)
        params = {"symbols": symbols}

        # Using Alpaca Snapshots endpoint for multiple tickers
        url = "https://data.alpaca.markets/v2/stocks/snapshots"
        resp = requests.get(url, params=params, headers=headers, timeout=10)
        logging.info(f"Alpaca API Response Status: {resp.status_code}")
        resp.raise_for_status()
        snapshots = resp.json()
        logging.info(f"Alpaca Snapshots data for: {list(snapshots.keys())}")

        for ticker in ticker_list:
            snapshot = snapshots.get(ticker)
            if not snapshot:
                continue
            # The baseline must be the last completed regular-session close;
            # which snapshot field holds it depends on when the run lands.
            price = (
                _matched_bar(
                    [snapshot.get("dailyBar") or {}, snapshot.get("prevDailyBar") or {}], session
                )
                if session
                else _select_alpaca_close(snapshot, et_now)
            )
            if price:
                data[ticker] = float(price)
                logging.info(f"Fetched price for {ticker} from Alpaca: {price}")

    except Exception as e:
        error_msg = str(e)
        error_msg = scrub_secrets(error_msg, [safe_api_key, safe_api_secret])
        logging.error(f"Error fetching from Alpaca: {error_msg}")

    return data


def get_prices(
    ticker_list: List[str], *, sources: dict[str, str] | None = None
) -> Dict[str, Optional[float]]:
    """
    Fetches the latest prices for a list of tickers.
    Prioritizes Alpaca during overnight and pre-market hours (8 PM - 9:30 AM ET),
    before regular trading opens and while Yahoo's daily bar can still lag.
    Prioritizes yfinance during regular/post-close hours (9:30 AM - 8 PM ET).
    Polygon.io is the final failsafe.
    """
    data: Dict[str, Optional[float]] = {t: None for t in ticker_list}

    if not ticker_list:
        return data

    # Determine priority based on US/Eastern time
    et_now = datetime.now(ET_TZ)
    session = completed_session(et_now) if sources is not None else None
    is_overnight = et_now.hour >= 20 or et_now.hour < 9 or (et_now.hour == 9 and et_now.minute < 30)

    def fetch_from_alpaca(tickers: List[str]):
        logging.info(f"Trying to fetch prices from Alpaca for: {', '.join(tickers)}")
        alpaca_prices = (
            get_alpaca_prices(tickers, session=session) if session else get_alpaca_prices(tickers)
        )
        for t, p in alpaca_prices.items():
            if p is not None:
                data[t] = p
                if sources is not None:
                    sources[t] = "Alpaca"

    def fetch_from_yfinance(tickers: List[str]):
        logging.info(f"Trying to fetch prices from yfinance for: {', '.join(tickers)}")
        try:
            # Daily bars, unadjusted: the baseline is the last completed
            # regular-session close (no pre/post-market contamination).
            # Today's bar is skipped while the session is still forming, so a
            # delayed or manual mid-session run stays correct.
            hist = yf.download(
                tickers, period="5d", interval="1d", auto_adjust=False, progress=False
            )
            if "Close" in hist:
                close_data = hist["Close"]
                if session:
                    close_data = close_data.loc[close_data.index.strftime("%Y-%m-%d") == session]
                if isinstance(close_data, pd.DataFrame):
                    for t in tickers:
                        if t in close_data.columns:
                            price = _last_completed_close(close_data[t], et_now)
                            if price is not None:
                                data[t] = price
                                if sources is not None:
                                    sources[t] = "Yahoo"
                                logging.info(f"Fetched price for {t} from yfinance: {price}")
                else:
                    price = _last_completed_close(close_data, et_now)
                    if price is not None:
                        t = tickers[0]
                        data[t] = price
                        if sources is not None:
                            sources[t] = "Yahoo"
                        logging.info(f"Fetched price for {t} from yfinance: {price}")
        except Exception as e:
            logging.warning(f"yfinance download failed: {e}")

    if is_overnight:
        logging.info(
            f"Overnight session detected ({et_now.strftime('%H:%M')} ET). Prioritizing Alpaca."
        )
        # Try Alpaca first
        fetch_from_alpaca(ticker_list)
        # Fallback to yfinance
        missing = [t for t in ticker_list if data[t] is None]
        if missing:
            fetch_from_yfinance(missing)
    else:
        logging.info(
            f"Standard/Extended session detected ({et_now.strftime('%H:%M')} ET). Prioritizing yfinance."
        )
        # Try yfinance first
        fetch_from_yfinance(ticker_list)
        # Fallback to Alpaca
        missing = [t for t in ticker_list if data[t] is None]
        if missing:
            fetch_from_alpaca(missing)

    # Final fallback: Polygon.io
    tickers_for_polygon = [t for t in ticker_list if data[t] is None]
    if tickers_for_polygon:
        logging.info(f"Final fallback to Polygon.io for: {', '.join(tickers_for_polygon)}")
        safe_api_key = os.environ.get("POLYGON_KEY")
        try:
            api_key = os.environ["POLYGON_KEY"]
            # Keep the key in the Authorization header, never in the logged URL.
            response = requests.get(
                "https://api.polygon.io/v2/snapshot/locale/us/markets/stocks/tickers",
                params={"tickers": ",".join(tickers_for_polygon)},
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=10,
            )
            response.raise_for_status()
            for raw in response.json().get("tickers", []):
                t = raw.get("ticker")
                if t not in tickers_for_polygon:
                    continue
                # Adapt the REST payload to the session-aware close selector.
                day = raw.get("day") or {}
                prev_day = raw.get("prevDay") or {}
                last_trade = raw.get("lastTrade") or {}
                snapshot = SimpleNamespace(
                    day=SimpleNamespace(close=day.get("c"), timestamp=day.get("t")),
                    prev_day=SimpleNamespace(close=prev_day.get("c"), timestamp=prev_day.get("t")),
                    last_trade=SimpleNamespace(price=last_trade.get("p")),
                )
                # The baseline must be the last completed regular-session
                # close, not a forming bar.
                if session:
                    p = next(
                        (
                            _agg_close(bar)
                            for bar in (snapshot.day, snapshot.prev_day)
                            if _polygon_agg_session_date(bar) == session
                        ),
                        None,
                    )
                else:
                    p = _select_polygon_close(snapshot, et_now)
                if p:
                    data[t] = float(p)
                    if sources is not None:
                        sources[t] = "Polygon"
                    logging.info(f"Fetched price for {t} from Polygon.io: {p}")
        except KeyError:
            logging.error(
                "Missing environment variable: POLYGON_KEY. Cannot fetch from Polygon.io."
            )
        except Exception as e:
            error_msg = str(e)
            if safe_api_key:
                error_msg = scrub_secrets(error_msg, [safe_api_key])
            logging.error(f"Error fetching snapshots from Polygon.io: {error_msg}")

    return data


def main(holdings_path: Optional[Path] = None, output_path: Optional[Path] = None) -> None:
    """Main function to fetch tickers and their prices, then save to a file."""
    holdings_path = holdings_path or DEFAULT_HOLDINGS_PATH
    output_path = output_path or DEFAULT_OUTPUT_PATH

    tickers_to_fetch = get_tickers_from_holdings(holdings_path)
    if not tickers_to_fetch:
        raise ValueError("No holdings to price")

    logging.info(f"Found {len(tickers_to_fetch)} tickers: {', '.join(tickers_to_fetch)}")

    sources: dict[str, str] = {}
    session = completed_session(datetime.now(ET_TZ))
    prices = get_prices(tickers_to_fetch, sources=sources)
    missing = [symbol for symbol in tickers_to_fetch if not _valid_price(prices.get(symbol))]
    if missing or session != completed_session(datetime.now(ET_TZ)):
        raise ValueError(f"Missing or invalid completed session prices: {missing}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    observed = datetime.now(ET_TZ).isoformat()
    metadata = {
        t: {
            "provider": sources[t],
            "session": session,
            "retrievedAt": observed,
            "price": prices[t],
            "currency": "USD",
            "basis": "regular close",
            "carried": False,
        }
        for t in tickers_to_fetch
    }
    _store(output_path.with_suffix(".sources.json"), metadata)
    _store(output_path, prices)


def _valid_price(value: float | None) -> bool:
    return value is not None and math.isfinite(value) and value > 0


def _store(target: Path, payload: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=target.parent, delete=False) as stream:
        json.dump(payload, stream, indent=4, allow_nan=False)
        stream.write("\n")
    os.replace(stream.name, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Fetch market prices using yfinance with a Polygon.io fallback."
    )
    parser.add_argument(
        "--holdings",
        type=Path,
        default=DEFAULT_HOLDINGS_PATH,
        help=f"Path to the holdings JSON file (default: {DEFAULT_HOLDINGS_PATH}).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"Path to the output JSON file for fund data (default: {DEFAULT_OUTPUT_PATH}).",
    )
    args = parser.parse_args()

    main(args.holdings, args.output)
