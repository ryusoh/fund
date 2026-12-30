"""Validate frozen, unadjusted US closes against the complete closed trade window."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.utils.market_sessions import sessions

FILE = "nominal_history.json"
SOURCE = "https://api.stockanalysis.com/api/symbol/s/{}/history?range=5Y&period=Daily"


def records(folder: Path) -> dict:
    path = folder / FILE
    return json.loads(path.read_text()) if path.exists() else {}


def verified_closes(
    name: str, record: dict, trades: pd.DataFrame, payments: pd.Series
) -> pd.Series:
    """Require observed prices in ledger units. Never estimate a factor from executions."""
    bars = pd.DataFrame(record["bars"], columns=["date", "low", "close", "high"])
    bars.index = pd.to_datetime(bars.pop("date"))
    # A subsequent purchase opens a new position outside the certified window.
    rows = trades[(trades.security == name) & (trades.trade_date <= bars.index.max())]
    if rows.empty or not rows.split_adjustment_factor.eq(1).all():
        raise ValueError(f"{name}: unmatched historical units")
    net = rows.adjusted_quantity.where(rows.order_type == "Buy", -rows.adjusted_quantity)
    if abs(net.sum()) > 1e-9 or net.cumsum().min() < -1e-9:
        raise ValueError(f"{name}: expected a fully closed long position")
    start, end = rows.trade_date.min(), rows.trade_date.max()
    if payments.loc[start:end].ne(0).any():
        raise ValueError(f"{name}: distribution evidence required")
    if (
        record["source"] != SOURCE.format(name)
        or not bars.index.equals(sessions(start.date(), end.date()))
        or not np.isfinite(bars.to_numpy()).all()
        or not (bars.low.gt(0) & bars.low.le(bars.close) & bars.close.le(bars.high)).all()
    ):
        raise ValueError(f"{name}: invalid or incomplete nominal history")
    fills = bars.reindex(rows.trade_date)
    price = rows.executed_price.to_numpy()
    if not ((price >= fills.low.to_numpy() - 0.01) & (price <= fills.high.to_numpy() + 0.01)).all():
        raise ValueError(f"{name}: fill outside verified trading range")
    return bars.close


def capture(folder: Path, sources: dict[str, Path], payments: pd.DataFrame) -> None:
    """Import only the traded window of each archived Stock Analysis response."""
    trades = pd.read_parquet(folder / "transactions_with_splits.parquet")
    history = records(folder)
    for name, path in sources.items():
        dates = trades.loc[trades.security == name, "trade_date"]
        first, last = str(dates.min().date()), str(dates.max().date())
        rows = json.loads(path.read_text())["data"]
        history[name] = {
            "source": SOURCE.format(name),
            "bars": sorted(
                [r["t"], r["l"], r["c"], r["h"]] for r in rows if first <= r["t"] <= last
            ),
        }
        verified_closes(name, history[name], trades, payments[name])
    path = folder / FILE
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(history, sort_keys=True, allow_nan=False) + "\n")
    staged.replace(path)
