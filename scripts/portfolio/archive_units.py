"""Certify and replay unit conversions for frozen quotes after a position closed.

Prices and cash per share must both use the ledger share unit. Only a dated
vendor action supplies a candidate ratio. Trades and prices can reject it but
never determine its size. No change is made to the broker's split ledger.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scripts.portfolio import nominal_history
from scripts.utils.market_sessions import sessions

CHECKPOINT = "archive_units.json"
Record = dict[str, Any]


def _simple(value: float) -> bool:
    """Exclude nonstandard distributions and spinoff ratios."""
    return (
        math.isfinite(value)
        and value > 0
        and value != 1
        and (value.is_integer() or (1 / value).is_integer() or value == 1.5)
    )


def _factor(events: dict[str, float]) -> float:
    if not events or not all(_simple(float(v)) for v in events.values()):
        raise ValueError("Invalid archived share conversion")
    return math.prod(events.values())


def _inputs(
    trades: pd.DataFrame, prices: pd.Series, dividends: pd.Series, events: dict[str, float]
) -> str:
    # Limit the evidence to the traded window. Later quotes can extend the archive.
    start, stop = trades.trade_date.min(), trades.trade_date.max()
    periods = prices.loc[start:stop]
    flows = dividends.loc[start:stop]
    fields = [
        "trade_date",
        "order_type",
        "trade_value",
        "adjusted_quantity",
        "split_adjustment_factor",
    ]
    raw = [
        events,
        trades[fields].to_json(orient="values", date_format="iso"),
        periods.to_json(date_format="iso"),
        flows[flows.ne(0)].to_json(date_format="iso"),
    ]
    return hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()


def _events(trades: pd.DataFrame, source: pd.DataFrame) -> dict[str, float]:
    actions = source['Stock Splits']
    if not np.isfinite(actions).all() or (actions < 0).any() or not actions.index.is_unique:
        raise ValueError("Invalid split calendar")
    actions = actions[actions.gt(0)]
    exit_date = trades.trade_date.max()
    # CVLG 2024 Form 10-K, accession 0001437749-25-005696, reports one
    # two-for-one after the Dec 31 close. The archive tags both the record
    # date and the next session. Keep the price-effective date only.
    if (
        trades.security.iloc[0] == "CVLG"
        and exit_date < pd.Timestamp("2024-12-31")
        and actions.get(pd.Timestamp("2024-12-31")) == 2
        and actions.get(pd.Timestamp("2025-01-02")) == 2
    ):
        actions = actions.drop(pd.Timestamp("2024-12-31"))
    post = actions.loc[actions.index > exit_date]
    provider = [actions[actions.index > day].prod() for day in trades.trade_date]
    if np.allclose(provider, trades.split_adjustment_factor, rtol=1e-8, atol=0):
        return {}
    if post.empty:
        raise ValueError("In-position corporate action differs from the split ledger")
    events = {str(day.date()): float(value) for day, value in post.items()}
    factor = _factor(events)
    # The same conversion must work on both sides of any in-position split.
    if not np.allclose(provider, trades.split_adjustment_factor * factor, rtol=1e-8, atol=0):
        raise ValueError("Inconsistent ledger and quote share units")
    return events


def _verify(
    trades: pd.DataFrame, source: pd.DataFrame, prices: pd.Series, dividends: pd.Series
) -> Record | None:
    events = _events(trades, source)
    paid = trades[trades.trade_value > 0]
    per_share = (paid.trade_value / paid.adjusted_quantity).to_numpy()
    bars = source.reindex(paid.trade_date)
    if not events:
        available = bars.Low.notna() & bars.High.notna()
        outside = (per_share < bars.Low - 0.01) | (per_share > bars.High + 0.01)
        if available.any() and outside[available].all():
            raise ValueError("All comparable fills outside the daily range")
        return None
    factor = _factor(events)
    start, end = trades.trade_date.min(), trades.trade_date.max()
    sample = source.sort_index().loc[start:end]
    calendar = sessions(start.date(), end.date())
    close = sample.Close.reindex(calendar)
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("Incomplete archive evidence")
    observed = close.reindex(prices.loc[start:end].index).ffill()
    if not np.allclose(observed, prices.loc[start:end], rtol=1e-5, atol=0):
        raise ValueError("Archive price paths disagree")
    cash = sample.Dividends
    # Multi-symbol downloads add an all-null fund column to stocks.
    if "Capital Gains" in source and source["Capital Gains"].notna().any():
        cash = cash + sample["Capital Gains"]
    days = sample.index.union(dividends.loc[start:end].index)
    if not np.allclose(
        cash.reindex(days, fill_value=0.0),
        dividends.reindex(days, fill_value=0.0),
        atol=1e-8,
        rtol=0,
    ):
        raise ValueError("Archive distributions disagree")
    if not np.isfinite(bars[["Low", "High"]]).all().all() or (bars.Low <= 0).any():
        raise ValueError("Incomplete execution range")
    inside = (per_share >= bars.Low.to_numpy() * factor - 0.01) & (
        per_share <= bars.High.to_numpy() * factor + 0.01
    )
    if paid.empty or not inside.all():
        raise ValueError("Unconfirmed execution range")
    return {"events": events, "inputs": _inputs(trades, prices, dividends, events)}


def _certify(
    trades: pd.DataFrame, source: pd.DataFrame, marks: pd.DataFrame, payments: pd.DataFrame
) -> dict[str, Record]:
    verified = {}
    for name, rows in trades.groupby("security"):
        net = rows.adjusted_quantity.where(rows.order_type == "Buy", -rows.adjusted_quantity).sum()
        if abs(net) > 0.01 or name not in source.index:
            continue
        quotes = source.loc[name].sort_index()
        if quotes.empty:
            continue
        try:
            record = _verify(rows, quotes, marks[name], payments[name])
        except ValueError as exc:
            record = {"review": str(exc)}
        if record:
            verified[name] = {
                **record,
                "through": str(quotes.index[-1].date()),
                "source": hashlib.sha256(
                    quotes.to_json(orient="split", date_format="iso", double_precision=15).encode()
                ).hexdigest(),
            }
    return verified


def _records(folder: Path) -> dict[str, Record]:
    path = folder / CHECKPOINT
    return json.loads(path.read_text()) if path.is_file() else {}


def read_factors(folder: Path) -> dict[str, float]:
    """Scale per-share earnings into the same units as exported holding prices."""
    return {
        name: _factor(row["events"])
        for name, row in _records(folder).items()
        if "review" not in row
    }


def pending_reviews(folder: Path) -> dict[str, str]:
    """Retain audit exceptions so a replay cannot be mistaken for broker reconciliation."""
    observed = nominal_history.records(folder)
    return {
        name: row["review"]
        for name, row in _records(folder).items()
        if "review" in row and name not in observed
    }


def align_archives(
    folder: Path, marks: pd.DataFrame, payments: pd.DataFrame, *, source: Path | None = None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Replay only on the same observations and trades as the original verification."""
    path = folder / CHECKPOINT
    if source is None and not path.is_file():
        return marks, payments
    trades = pd.read_parquet(folder / "transactions_with_splits.parquet")
    records = _records(folder)
    if source is not None:
        fresh = _certify(trades, pd.read_parquet(source), marks, payments)
        if records.keys() - fresh.keys() or any("review" in fresh[k] for k in read_factors(folder)):
            raise ValueError("Recheck lost verified archive conversions")
        records = fresh
    nominal, cash = marks.copy(), payments.copy()
    observed = nominal_history.records(folder)
    for name, evidence in observed.items():
        if "events" in records.get(name, {}):
            raise ValueError(f"{name}: conflicting nominal and converted prices")
        close = nominal_history.verified_closes(name, evidence, trades, payments[name])
        window = marks.loc[close.index[0] : close.index[-1]].index
        nominal.loc[window, name] = close.reindex(window, method="ffill")
    for name, row in records.items():
        if "review" in row:
            if name not in observed:
                logging.warning("No conversion for %s: %s", name, row["review"])
            continue
        rows = trades[trades.security == name]
        scale = _factor(row["events"])
        if rows.empty or _inputs(rows, marks[name], payments[name], row["events"]) != row["inputs"]:
            raise ValueError(f"{name} archived units changed. Reconcile before refreshing.")
        nominal[name] = marks[name] * scale
        cash[name] = payments[name] * scale
    if source is not None:
        staged = path.with_suffix(".json.tmp")
        staged.write_text(json.dumps(records, indent=2, sort_keys=True, allow_nan=False) + "\n")
        staged.replace(path)
    return nominal, cash
