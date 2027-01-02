"""Split-basis equity marks and ex-date income for the holdings and yield reports."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from scripts.portfolio.reconcile_holdings import REINVESTMENT_LIMIT
from scripts.utils.market_sessions import is_session

# This Sunday posting predates LLAP's first session bar. The price is pinned to
# the opening observation in historical_prices_overrides.parquet.
_FROZEN_OPENINGS = {"LLAP": (pd.Timestamp("2023-12-17"), 0.86)}


def position_changes(trades: pd.DataFrame, signed: pd.Series) -> pd.Series:
    """Closing quantity at each trade date, independent of the adjusted share scale."""
    daily = (
        trades.assign(net=signed, volume=signed.abs(), sale=signed.lt(0))
        .groupby(["security", "trade_date"])
        .agg(net=("net", "sum"), volume=("volume", "sum"), sale=("sale", "any"))
    )
    balances: list[float] = []
    for _, group in daily.groupby(level=0, sort=False):
        balance = volume = 0.0
        for net, turnover, sale in group.itertuples(index=False, name=None):
            # A legacy oversale is still visible on its trade date for review.
            # Unmatched sales are independently bounded by financial_quality.
            if -0.01 <= balance < 0 and net > 0:
                balance = volume = 0.0
            balance += net
            volume += turnover
            if sale and abs(balance) <= 8 * np.finfo(float).eps * volume:
                balance = volume = 0.0
            balances.append(balance)
    return pd.Series(balances, index=daily.index, dtype=float)


def distributions(cache: dict[str, Any], symbols: pd.Index) -> pd.DataFrame:
    """One non-negative, split-adjusted cash distribution per symbol and ex-date."""
    series: dict[str, pd.Series] = {}
    for symbol in symbols:
        if symbol not in cache:
            raise ValueError(f"Missing dividend history for {symbol}")
        events = pd.DataFrame(cache[symbol], columns=["day", "amount"])
        dates = pd.DatetimeIndex(pd.to_datetime(events["day"])).normalize()
        amounts = events["amount"].to_numpy(dtype=float)
        if (
            dates.hasnans
            or not dates.is_unique
            or not np.isfinite(amounts).all()
            or (amounts < 0).any()
        ):
            raise ValueError(f"Invalid dividend history for {symbol}")
        series[symbol] = pd.Series(amounts, index=dates)
    return pd.DataFrame(series).sort_index().fillna(0.0)


def legacy_closes(adjusted: pd.Series, dividend: pd.Series) -> pd.Series:
    """Undo backward dividend factors when the original split-only quote was not archived.

    Yahoo A = P f and f_before = f_after (1 - D / P_previous), so
    1/f_before = 1/f_after + D / A_previous. The last observed quote anchors f=1.
    """
    if not dividend.any():
        return adjusted
    previous = adjusted.ffill().shift()
    increments = dividend.div(previous).where(dividend > 0, 0.0)
    increments.iloc[0] = 0.0
    if not np.isfinite(increments).all() or (increments < 0).any():
        raise ValueError(f"Missing pre-dividend price for {adjusted.name}")
    future = increments.iloc[::-1].cumsum().iloc[::-1].shift(-1, fill_value=0.0)
    return adjusted * (1.0 + future)


def _session_quotes(
    symbol: str,
    quotes: pd.Series,
    held: pd.Series,
    sessions: pd.Series,
    income: pd.Series,
    frozen: bool,
) -> pd.Series:
    if (held & quotes.notna() & (~np.isfinite(quotes) | quotes.le(0))).any():
        raise ValueError(f"Invalid observed price for {symbol}")
    # Filter before dividend restoration, which uses the previous observed price.
    observed = quotes.where(sessions)
    if (income.gt(0) & observed.isna()).any():
        raise ValueError(f"Missing ex-date price for {symbol}")
    if frozen and symbol in _FROZEN_OPENINGS:
        day, price = _FROZEN_OPENINGS[symbol]
        if (
            quotes.first_valid_index() == day == held[held].first_valid_index()
            and quotes.at[day] == price
        ):
            observed.at[day] = price

    unpriced = held & observed.ffill().isna()
    missing = unpriced | (held & sessions & observed.isna())
    if missing.any():
        detail = f"{symbol} is missing {int(missing.sum())} held session quotes starting {missing.idxmax().date()}"
        if not frozen or unpriced.any():
            raise ValueError(detail)
        logging.warning("%s. Using prior marks for the delisted position.", detail)
    return observed


def equity_ledger(
    holdings: pd.DataFrame,
    observations: pd.DataFrame,
    payments: pd.DataFrame,
    *,
    quoted_closes: pd.DataFrame | None = None,
    delisted: frozenset[str] = frozenset(),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return nominal marks and cash earned by the previous close's shares."""
    if not holdings.index.is_unique or not holdings.index.is_monotonic_increasing:
        raise ValueError("Expected ordered, unique equity valuation dates.")
    if not np.isfinite(holdings.to_numpy()).all() or (holdings < -0.01).any().any():
        raise ValueError("Long-only holdings must be finite and nonnegative.")
    sessions = pd.Series([is_session(day.date()) for day in holdings.index], index=holdings.index)
    panel = observations.reindex_like(holdings)
    daily = payments.reindex_like(holdings).fillna(0.0)
    opening = holdings.shift(fill_value=0.0).clip(lower=0.0)
    income = daily * opening
    marks: dict[str, pd.Series] = {}
    for symbol in holdings:
        active = (holdings[symbol] > 0) | opening[symbol].gt(0)
        quotes = _session_quotes(
            symbol, panel[symbol], active, sessions, income[symbol], symbol in delisted
        )
        # Exclude events beyond a closed listing's last archived observation.
        inside = quotes.notna().cummax() & quotes.notna()[::-1].cummax()[::-1]
        dividend = daily[symbol].where(inside, 0.0)
        # The legacy step-03 feed stored Close for symbols ending in X.
        restored = quotes if symbol.endswith("X") else legacy_closes(quotes, dividend)
        if quoted_closes is not None and symbol in quoted_closes:
            actual = quoted_closes[symbol].reindex(quotes.index).where(sessions & quotes.notna())
            if (actual.notna() & (~np.isfinite(actual) | actual.le(0))).any():
                raise ValueError(f"Invalid nominal price for {symbol}")
            ratio = quotes.div(actual).dropna()
            # Compare the quoted back-adjustment with the entitlement. Ignore
            # flat ratios because some feeds report only split-adjusted Close.
            factor = ratio.shift() / ratio
            expected = 1 - dividend.reindex(ratio.index) / actual.reindex(ratio.index).shift()
            unexplained = (
                (factor - 1).abs().gt(0.00005)
                & (factor - expected).abs().gt(0.00005)
                & opening[symbol].reindex(ratio.index).gt(0)
            )
            if unexplained.any():
                raise ValueError(
                    f"Unreconciled price adjustment for {symbol} on {unexplained.idxmax().date()}"
                )
            restored = actual.combine_first(restored)
        marks[symbol] = restored
    return pd.DataFrame(marks, index=holdings.index).ffill(), income


def validate_split_basis(transactions: pd.DataFrame, marks: pd.DataFrame) -> None:
    """Reject persistent split-sized execution/close gaps, even after liquidation.

    A single intraday move is insufficient evidence. Compare distinct trading
    dates at equal weight. This diagnostic never chooses or applies a split.
    """
    fills = transactions[transactions["executed_price"] > 0].copy()
    fills["unit_price"] = fills["executed_price"] / fills.get("split_adjustment_factor", 1.0)
    dates = fills.groupby(["security", "trade_date"])["unit_price"].median()
    suspect = []
    for symbol, group in dates.groupby(level="security"):
        unit = group.droplevel("security")
        ratios = (unit / marks[symbol].reindex(unit.index)).dropna()
        if len(ratios) < 2:
            continue
        scale = float(ratios.median())
        size = max(scale, 1 / scale)
        target = 1.5 if size < 1.75 else round(size)
        tolerance = 0.01 if target == 1.5 else 0.03
        if abs(size / target - 1) <= tolerance and (ratios / scale - 1).abs().max() <= 0.10:
            suspect.append(f"{symbol} ({scale:.4g}x)")
    if suspect:
        raise ValueError("Review trade and quote split units: " + ", ".join(suspect))


def validate_reinvestments(transactions: pd.DataFrame, income: pd.DataFrame) -> None:
    """Check an ex-date's aggregate purchases against its opening-share entitlement."""
    if "reinvestment_ex_date" not in transactions:
        return
    linked = transactions.dropna(subset=["reinvestment_ex_date"])
    claims = linked.groupby(["security", "reinvestment_ex_date"])["trade_value"].sum()
    for (symbol, day), spent in claims.items():
        earned = income.at[day, symbol] if symbol in income and day in income.index else 0.0
        if not 0 < spent <= earned * float(REINVESTMENT_LIMIT):
            raise ValueError(f"Unfunded or duplicate reinvestment for {symbol} on {day.date()}")


def transaction_flows(transactions: pd.DataFrame) -> pd.DataFrame:
    """Classify trades before aggregation. External cash is signed for the investor."""
    df = transactions.copy()
    df['trade_date'] = pd.to_datetime(df['trade_date']).dt.tz_localize(None)

    if df["trade_date"].isna().any():
        raise ValueError("trade_date must be present.")
    if 'fee' in df.columns:
        raw_fee = df['fee']
        fee = pd.to_numeric(raw_fee, errors='coerce')
        blank_fee = raw_fee.isna() | raw_fee.astype('string').str.strip().eq('')
        invalid_fee = ~blank_fee & fee.isna()
        if invalid_fee.any():
            raise ValueError('fee must be numeric or blank.')
        fee = fee.fillna(0.0)
    else:
        fee = pd.Series(0.0, index=df.index)
    fee_values = fee.to_numpy(dtype='float64')
    if not np.isfinite(fee_values).all() or (fee_values < 0).any():
        raise ValueError('fee must be finite and non-negative.')

    if 'cashflow_type' in df.columns:
        cashflow_type = df['cashflow_type'].astype('string').str.strip().str.lower().fillna('')
        invalid_types = ~cashflow_type.isin(['', 'external', 'internal'])
        if invalid_types.any():
            invalid = sorted(cashflow_type.loc[invalid_types].unique().tolist())
            raise ValueError(f'cashflow_type must be External or Internal; got {invalid!r}.')
        external_mask = cashflow_type != 'internal'
    else:
        external_mask = pd.Series(True, index=df.index)

    order_type_lower = df['order_type'].astype('string').str.strip().str.lower()
    invalid_order_types = ~order_type_lower.isin(['buy', 'sell'])
    if invalid_order_types.any():
        invalid = sorted(order_type_lower.loc[invalid_order_types].dropna().unique().tolist())
        raise ValueError(f'order_type must be Buy or Sell; got {invalid!r}.')

    for column in ('executed_price', 'trade_value'):
        values = pd.to_numeric(df[column], errors='coerce')
        numeric_values = values.to_numpy(dtype='float64')
        if not np.isfinite(numeric_values).all() or (numeric_values < 0).any():
            raise ValueError(f'{column} must be finite and non-negative.')
        df[column] = values

    cashflow = pd.Series(0.0, index=df.index)

    buy_mask = order_type_lower == 'buy'
    sell_mask = order_type_lower == 'sell'
    zero_price_mask = df['executed_price'] == 0

    buy_external = buy_mask & external_mask & ~zero_price_mask
    sell_external = sell_mask & external_mask & ~zero_price_mask
    cashflow.loc[buy_external] = -(df.loc[buy_external, 'trade_value'] + fee.loc[buy_external])
    cashflow.loc[sell_external] = df.loc[sell_external, 'trade_value'] - fee.loc[sell_external]

    df["cashflow"] = cashflow
    df["contribution"] = (-cashflow).clip(lower=0)
    df["withdrawal"] = cashflow.clip(lower=0)
    # The equity sleeve recognizes income on the ex-date. A later DRIP buys
    # shares with previously recognized cash, so deduct its purchase cost.
    signed_value = df["trade_value"].where(sell_mask, -df["trade_value"])
    df["settlement"] = signed_value.where(~zero_price_mask, 0.0) - fee
    df["internal_cash"] = df["settlement"].where(~external_mask | zero_price_mask, 0.0)
    return df
