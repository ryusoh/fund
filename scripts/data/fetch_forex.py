import atexit
import json
import math
import os
import shutil
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import cast

import pandas as pd
import yfinance as yf

# Configure yfinance to use a temporary directory for timezone cache
_yf_cache_dir = tempfile.mkdtemp(prefix="yf-cache-")
yf.set_tz_cache_location(_yf_cache_dir)
atexit.register(shutil.rmtree, _yf_cache_dir, ignore_errors=True)

BASE_DIR = os.path.dirname(__file__)
DATA_DIR = os.path.join(BASE_DIR, "..", "..", "data")
FX_DATA_FILE = os.path.join(DATA_DIR, "fx_data.json")
FX_DAILY_RATES_FILE = os.path.join(DATA_DIR, "fx_daily_rates.csv")
# Default currencies to fetch if fx_data.json is not found or is empty
DEFAULT_CURRENCIES = ["CNY", "JPY", "KRW"]


def update_fx_daily_csv(rates: dict[str, float], on_date: str | None = None) -> bool:
    """Return False without publishing if a retry would age an existing quote."""
    today = on_date or datetime.now(timezone.utc).date().strftime("%Y-%m-%d")

    if os.path.exists(FX_DAILY_RATES_FILE):
        df = pd.read_csv(FX_DAILY_RATES_FILE)
        normalized_columns = []
        for column in df.columns:
            if column.lower() == "date":
                normalized_columns.append("date")
            else:
                normalized_columns.append(column.strip().upper())
        df.columns = normalized_columns
    else:
        df = pd.DataFrame(columns=["date"])

    for currency in rates.keys():
        if currency not in df.columns:
            # Legacy rows have only their row date as evidence of freshness.
            df[currency] = 0 if currency.endswith("_AGE") else pd.NA

    existing_currency_columns = [col for col in df.columns if col != "date"]
    currency_order = existing_currency_columns.copy()
    for currency in rates.keys():
        if currency != "date" and currency not in currency_order:
            currency_order.append(currency)

    ordered_columns = ["date"] + [col for col in currency_order if col != "date"]
    df = df[ordered_columns]

    existing = df["date"].astype(str).eq(today)
    for key, age in rates.items():
        if key.endswith("_AGE") and existing.any():
            previous = df.loc[existing & df[key[:-4]].notna(), key]
            if not previous.empty and age > previous.min():
                print(f"Rejecting an older USD/{key[:-4]} observation for {today}")
                return False
    df = df[~existing]

    # Initialize new row with proper types
    new_row: dict = {}
    for col in ordered_columns:
        if col == "date":
            new_row[col] = today
        else:
            new_row[col] = 0 if col.endswith("_AGE") else None

    for currency, value in rates.items():
        if currency in new_row:
            new_row[currency] = value

    for column in ordered_columns:
        if column != "date" and column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    new_df = pd.DataFrame([new_row], columns=ordered_columns)
    df = pd.concat([df, new_df], ignore_index=True)

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"]).sort_values("date")
    df["date"] = df["date"].dt.strftime("%Y-%m-%d")

    for column in ordered_columns:
        if column != "date":
            df[column] = pd.to_numeric(df[column], errors="coerce")

    with tempfile.NamedTemporaryFile(
        "w", dir=Path(FX_DAILY_RATES_FILE).parent, delete=False
    ) as stream:
        df.to_csv(stream, index=False, float_format="%.6f")
    os.replace(stream.name, FX_DAILY_RATES_FILE)
    print(f"Forex daily rates updated in {FX_DAILY_RATES_FILE}")
    return True


def _load_previous_rates() -> dict[str, float]:
    """Return the last row of fx_daily_rates.csv as {CURRENCY: value}, skipping NaN."""
    if not os.path.exists(FX_DAILY_RATES_FILE):
        return {}
    try:
        df = pd.read_csv(FX_DAILY_RATES_FILE)
        df.columns = ["date" if c.lower() == "date" else c.strip().upper() for c in df.columns]
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"]).sort_values("date")
        if df.empty:
            return {}
        last = df.iloc[-1]
        return {
            col: float(last[col])
            for col in df.columns
            if col != "date" and not col.endswith("_AGE") and pd.notna(last[col])
        }
    except Exception as e:
        print(f"Warning: could not read previous rates from CSV: {e}")
        return {}


def _observation(series: pd.Series, through: date | None = None) -> tuple[float, date] | None:
    """Select the most recent eligible daily close, rejecting ambiguous observations."""
    if series.empty or not isinstance(series.index, pd.DatetimeIndex) or series.index.hasnans:
        return None
    target = through or datetime.now(timezone.utc).date()
    dates = series.index.date
    eligible = dates[dates <= target]
    if not len(eligible):
        return None
    observed = max(eligible)
    quotes = series[dates == observed]
    if (target - observed).days > 4 or quotes.nunique(dropna=False) != 1:
        return None
    if quotes.dtype.kind not in "iuf" or quotes.hasnans:
        return None
    value = float(quotes.iloc[0])
    if not math.isfinite(value) or value <= 0:
        return None
    return value, observed


def _fetch_single(currency: str) -> tuple[float, date] | None:
    """Fetch a single currency rate via yfinance; return the rate or None on failure."""
    ticker = f"USD{currency}=X"
    try:
        data = yf.download(ticker, period="2d", progress=False)
        if data.empty:
            return None
        close = data["Close"] if "Close" in data.columns else data
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:, 0]
        s = close.dropna()
        return _observation(s)
    except Exception as e:
        print(f"Error fetching USD/{currency} individually: {e}")
        return None


def _fetch_historical_close(
    currency: str, baseline_date: date, today: date, max_attempts: int = 3
) -> pd.Series | None:
    """Fetch one currency's history, retrying transient failures with backoff."""
    ticker = f"USD{currency}=X"
    reason = "no data returned"
    for attempt in range(1, max_attempts + 1):
        try:
            data = yf.download(
                ticker,
                start=baseline_date.isoformat(),
                end=(today + timedelta(days=1)).isoformat(),
                progress=False,
            )
            close = data["Close"] if "Close" in data.columns else data
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            close.index = pd.to_datetime(close.index)
            series = close.dropna()
            if not series.empty:
                return cast(pd.Series, series)
            reason = "no data returned"
        except Exception as e:
            reason = str(e)
        if attempt < max_attempts:
            time.sleep(2 ** (attempt - 1))

    print(
        f"Warning: historical fetch failed for USD/{currency} "
        f"after {max_attempts} attempts: {reason}"
    )
    return None


def _backfill_observation(
    series: pd.Series, target: date, latest: pd.Series, currency: str
) -> tuple[float, date] | None:
    """Keep a more recent archived close when a provider is missing that session."""
    quote = _observation(series, target)
    last_day = latest["date"].date()
    if quote is None or not quote[1] < last_day < target:
        return quote
    age = float(latest.get(f"{currency}_AGE", 0))
    rate = float(latest[currency])
    if not age.is_integer() or not 0 <= age <= 4 or not math.isfinite(rate) or rate <= 0:
        return None
    observed = last_day - timedelta(days=int(age))
    return (rate, observed) if observed > quote[1] else quote


def backfill_missing_daily_rates(today: date | None = None) -> None:
    """Fill the latest trailing or interior calendar-day gap from daily closes.

    Forex markets do not provide new bars on weekends. Carrying the latest
    available close across those days matches the existing daily updater.
    """
    if not os.path.exists(FX_DAILY_RATES_FILE):
        return
    try:
        df = pd.read_csv(FX_DAILY_RATES_FILE)
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"]).sort_values("date")
        if df.empty:
            return
        dates = df["date"].drop_duplicates().tolist()
        last_date = dates[-1].date()
        currencies = [
            c for c in df.columns if c.lower() not in {"date", "usd"} and not c.endswith("_AGE")
        ]
    except Exception as e:
        print(f"Warning: could not inspect Forex history for backfill: {e}")
        return

    today = today or datetime.now(timezone.utc).date()
    first_missing = last_date + timedelta(days=1)
    # A successful latest-only run can leave the outage gap immediately before
    # the newest row. Recover that gap without rewriting older sparse history.
    if len(dates) > 1 and (dates[-1] - dates[-2]).days > 1:
        first_missing = dates[-2].date() + timedelta(days=1)
    if first_missing >= today or not currencies:
        return
    baseline_date = first_missing - timedelta(days=1)

    history: dict[str, pd.Series] = {}
    for currency in currencies:
        series = _fetch_historical_close(currency, baseline_date, today)
        if series is not None:
            history[currency] = series

    latest = df.iloc[-1]
    existing = {day.date() for day in dates}
    recovered = 0
    for timestamp in pd.date_range(first_missing, today - timedelta(days=1), freq="D"):
        target_date = timestamp.date()
        if target_date in existing:
            continue
        rates: dict[str, float] = {"USD": 1.0}
        ages: dict[str, float] = {}
        for currency in currencies:
            series = history.get(currency)
            if series is None:
                continue
            quote = _backfill_observation(series, target_date, latest, currency)
            if quote is not None:
                value, observed = quote
                rates[currency] = round(value, 6)
                ages[f"{currency}_AGE"] = (target_date - observed).days
        if len(rates) != len(currencies) + 1:
            print(f"Warning: incomplete historical rates for {target_date}; leaving a gap")
            continue
        update_fx_daily_csv({**rates, **ages}, on_date=target_date.isoformat())
        recovered += 1

    if recovered:
        print(f"Backfilled {recovered} missing Forex daily rows")


def fetch_forex_data() -> bool:
    observed: dict[str, date] = {}
    print("Fetching forex data...")
    json_rates = {"USD": 1.0}
    csv_rates = {"USD": 1.0}
    failed_currencies: list[str] = []
    currencies_to_fetch = DEFAULT_CURRENCIES

    try:
        if os.path.exists(FX_DATA_FILE):
            with open(FX_DATA_FILE, "r") as f:
                data = json.load(f)
                if "rates" in data and isinstance(data["rates"], dict):
                    # Get currencies from the file, excluding USD
                    file_currencies = [key for key in data["rates"].keys() if key != "USD"]
                    if file_currencies:  # If there are currencies other than USD in the file
                        extra = [c for c in file_currencies if c not in DEFAULT_CURRENCIES]
                        currencies_to_fetch = DEFAULT_CURRENCIES + extra
    except Exception as e:
        print(
            f"Could not read or parse {FX_DATA_FILE} to determine currencies: {e}. Using default list."
        )

    tickers = [f"USD{currency}=X" for currency in currencies_to_fetch]

    try:
        # Fetch all tickers in a single batch
        data = yf.download(tickers, period="1d")

        if "Close" in data.columns:
            close_data = data["Close"]
            for currency in currencies_to_fetch:
                ticker = f"USD{currency}=X"
                try:
                    s = None
                    if isinstance(close_data, pd.DataFrame):
                        if ticker in close_data.columns:
                            s = close_data[ticker].dropna()
                    elif isinstance(close_data, pd.Series):
                        # With yfinance.download, sometimes a single valid ticker might return a Series
                        if len(tickers) == 1 or close_data.name == ticker:
                            s = close_data.dropna()

                    quote = _observation(s) if s is not None else None
                    if quote is not None:
                        latest_price, observed[currency] = quote
                        json_rates[currency] = round(latest_price, 4)
                        csv_rates[currency] = round(latest_price, 6)
                        print(f"Fetched USD/{currency}: {json_rates[currency]}")
                    else:
                        print(f"Warning: No data for USD/{currency}")
                        failed_currencies.append(currency)
                except Exception as e:
                    print(f"Error processing USD/{currency}: {e}")
                    failed_currencies.append(currency)
        else:
            print("Warning: 'Close' prices not found in fetched data.")
            failed_currencies.extend(currencies_to_fetch)
    except Exception as e:
        print(f"Error during batch fetching forex data: {e}")
        failed_currencies.extend(currencies_to_fetch)

    for currency in failed_currencies:
        retry = _fetch_single(currency)
        if retry is not None:
            rate, observed[currency] = retry
            json_rates[currency] = round(rate, 4)
            csv_rates[currency] = round(rate, 6)
    if set(observed) != set(currencies_to_fetch) or not observed or min(json_rates.values()) <= 0:
        print("Incomplete FX batch. Keeping the last complete snapshot.")
        return False
    now = datetime.now(timezone.utc)
    oldest = min(observed.values())
    output = {
        "base": "USD",
        "rates": json_rates,
        "last_updated": (
            now
            if oldest == now.date()
            else datetime.combine(oldest, datetime.min.time(), timezone.utc)
        ).isoformat(),
        "retrievedAt": now.isoformat(),
        "observations": {
            k: {
                "date": d.isoformat(),
                "provider": "Yahoo",
                "carried": d != now.date(),
                "reason": "latest available daily observation" if d != now.date() else None,
            }
            for k, d in observed.items()
        },
    }
    with tempfile.NamedTemporaryFile("w", dir=Path(FX_DATA_FILE).parent, delete=False) as snapshot:
        json.dump(output, snapshot, indent=4, allow_nan=False)
        snapshot.write("\n")
    try:
        csv_rates.update({f"{code}_AGE": (now.date() - day).days for code, day in observed.items()})
        if not update_fx_daily_csv(csv_rates, on_date=now.date().isoformat()):
            return False
        os.replace(snapshot.name, FX_DATA_FILE)
    finally:
        Path(snapshot.name).unlink(missing_ok=True)
    return True


if __name__ == "__main__":
    backfill_missing_daily_rates()
    if not fetch_forex_data():
        raise SystemExit("FX refresh failed")
