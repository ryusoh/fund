#!/usr/bin/env python3
"""Fetch historical 13-week US Treasury Bill (^IRX) rates into data/rf_daily_rates.csv."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.utils.yf_cache import configure_yfinance_cache  # noqa: E402

DATA_DIR = PROJECT_ROOT / "data"
RF_DAILY_RATES_PATH = DATA_DIR / "rf_daily_rates.csv"
DEFAULT_RF_TICKER = "^IRX"
DEFAULT_START_DATE = "2020-06-01"


def _extract_close_series(raw: pd.DataFrame, ticker: str) -> pd.Series:
    """Extract a clean 1D Close Series from a yfinance DataFrame."""
    if raw is None or raw.empty:
        return pd.Series(dtype=float)

    close_data = raw["Close"] if "Close" in raw.columns else raw
    if isinstance(close_data, pd.DataFrame):
        if ticker in close_data.columns:
            series = close_data[ticker]
        elif close_data.shape[1] > 0:
            series = close_data.iloc[:, 0]
        else:
            return pd.Series(dtype=float)
    else:
        series = close_data

    series = pd.to_numeric(series, errors="coerce").dropna()
    if series.empty:
        return pd.Series(dtype=float)

    idx = pd.to_datetime(series.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    series.index = idx.normalize()
    series = series[~series.index.duplicated(keep="last")].sort_index()
    # ^IRX is quoted in annualized percentage points (e.g. 4.25 => 0.0425).
    return (series / 100.0).clip(lower=0.0).astype(float)


def load_cached_rf_rates(path: Path = RF_DAILY_RATES_PATH) -> pd.DataFrame:
    """Load existing cached RF CSV if present, otherwise return empty DataFrame."""
    if not path.is_file():
        return pd.DataFrame(columns=["date", "rf_annual"])
    df = pd.read_csv(path)
    if df.empty or "date" not in df.columns or "rf_annual" not in df.columns:
        return pd.DataFrame(columns=["date", "rf_annual"])
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["rf_annual"] = pd.to_numeric(df["rf_annual"], errors="coerce")
    df = df.dropna(subset=["date", "rf_annual"]).sort_values("date")
    return df.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)


def fetch_rf_rates(
    output_path: Path = RF_DAILY_RATES_PATH,
    start_date: str = DEFAULT_START_DATE,
    ticker: str = DEFAULT_RF_TICKER,
) -> Optional[pd.DataFrame]:
    """Download historical ^IRX yields and merge with cached data/rf_daily_rates.csv."""
    import yfinance as yf

    configure_yfinance_cache(yf)

    existing = load_cached_rf_rates(output_path)
    fetch_start = start_date
    if not existing.empty:
        last_dt = existing["date"].max()
        # Overlap by 14 days so revised or late-settled observations are refreshed.
        overlap_start = (last_dt - pd.Timedelta(days=14)).strftime("%Y-%m-%d")
        if overlap_start > start_date:
            fetch_start = overlap_start

    raw = yf.download(ticker, start=fetch_start, progress=False, auto_adjust=False)
    fetched = _extract_close_series(raw, ticker)

    if fetched.empty:
        if existing.empty:
            print(f"WARNING: No {ticker} data fetched and no cached {output_path} exists.")
            return None
        print(f"WARNING: No new {ticker} data fetched; preserving cached {output_path}.")
        return existing

    fetched_df = pd.DataFrame(
        {
            "date": fetched.index,
            "rf_annual": fetched.to_numpy(dtype=float),
        }
    )
    if existing.empty:
        merged = fetched_df
    else:
        merged = (
            pd.concat([existing, fetched_df], ignore_index=True)
            .sort_values("date")
            .drop_duplicates(subset=["date"], keep="last")
            .reset_index(drop=True)
        )

    merged_out = merged.copy()
    merged_out["date"] = pd.to_datetime(merged_out["date"]).dt.strftime("%Y-%m-%d")
    merged_out["rf_annual"] = merged_out["rf_annual"].map(lambda v: f"{float(v):.6f}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".csv.tmp")
    merged_out.to_csv(tmp_path, index=False)
    os.replace(tmp_path, output_path)
    print(
        f"Updated {output_path} with {len(merged)} rows "
        f"({merged_out['date'].iloc[0]} to {merged_out['date'].iloc[-1]})"
    )
    return merged


def main() -> None:
    fetch_rf_rates()


if __name__ == "__main__":
    main()
