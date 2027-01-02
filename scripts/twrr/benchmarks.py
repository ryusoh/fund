"""Historical price indices for the terminal and the standalone performance plot."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.utils.market_sessions import US_PRICE_INDICES, is_session


def read_price_indices(path: Path) -> pd.DataFrame:
    """Use the unfilled archive so an opening holiday cannot inherit tomorrow's quote."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    prices = pd.DataFrame({k: v for k, v in raw.items() if k.startswith("^")}, dtype=float)
    prices.index = pd.to_datetime(prices.index)
    return prices.sort_index()


def index_growth(quotes: pd.Series, dates: pd.DatetimeIndex) -> pd.Series:
    """Rebase at the first available as-of close and leave the prehistory empty."""
    valid = quotes.dropna().sort_index()
    if quotes.name in US_PRICE_INDICES:
        valid = valid.loc[[is_session(day.date()) for day in valid.index]]
    if not valid.index.is_unique or not np.isfinite(valid).all() or (valid <= 0).any():
        raise ValueError(f"Invalid index quotes for {quotes.name}")
    if valid.empty:
        return valid
    levels = valid.reindex(dates, method="ffill").dropna()
    return levels / levels.iloc[0] if not levels.empty else levels
