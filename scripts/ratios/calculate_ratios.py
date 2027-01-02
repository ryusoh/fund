#!/usr/bin/env python3
"""Pre-calculate statistics and ratios for the frontend terminal."""

import json
import sys
from datetime import date, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union, cast

import numpy as np
import pandas as pd

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from scripts.pnl.update_daily_pnl import attach_local_wealth, from_ledger  # noqa: E402
from scripts.portfolio.equity_ledger import transaction_flows  # noqa: E402
from scripts.portfolio.reconcile_holdings import REPLAY_DECIMAL_PRECISION, load_splits  # noqa: E402
from scripts.ratios.series_slices import write_compressed_series, write_series_slices  # noqa: E402
from scripts.twrr.benchmarks import index_growth, read_price_indices  # noqa: E402
from scripts.utils.fx_history import align_fx  # noqa: E402
from scripts.utils.market_sessions import (  # noqa: E402
    US_PRICE_INDICES,
    is_session,
    session_on_or_before,
    session_returns,
    sessions,
)
from scripts.utils.sharpe_stats import compute_probabilistic_sharpe  # noqa: E402

PORTFOLIO_SERIES_KEY = '^LZ'
BENCHMARK_SERIES_KEY = 'SPY'
CAPM_MARKETS = (BENCHMARK_SERIES_KEY, 'IVV', 'VOO', '^GSPC')
HAC_LAGS = 21
DEFAULT_RISK_FREE_RATE = 0.04
TRADING_DAYS_PER_YEAR = 252
MIN_EXCESS_STD = 1e-12

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'data'
OUTPUT_DIR = DATA_DIR / 'output'
RF_DAILY_RATES_PATH = DATA_DIR / 'rf_daily_rates.csv'
SUPPORTED_CURRENCIES = ['USD', 'CNY', 'JPY', 'KRW']


def order_series_names(names):
    ordered = []
    if PORTFOLIO_SERIES_KEY in names:
        ordered.append(PORTFOLIO_SERIES_KEY)
    ordered.extend(sorted(name for name in names if name != PORTFOLIO_SERIES_KEY))
    return ordered


def normalize_symbol_index(df):
    normalized = df.copy()
    if not normalized.empty:
        normalized['display_symbol'] = normalized.index
        normalized.index = normalized.index.str.replace('-', '', regex=False)
        if 'shares' in normalized.columns:
            normalized = normalized.rename(columns={'shares': 'broker_shares'})
    return normalized


def load_fx_rates():
    fx_path = DATA_DIR / 'fx_daily_rates.csv'
    if not fx_path.exists():
        raise FileNotFoundError(f'FX rates file not found: {fx_path}')
    fx_df = pd.read_csv(fx_path, parse_dates=['date'])
    fx_df = fx_df.set_index('date').sort_index()
    missing = [currency for currency in SUPPORTED_CURRENCIES if currency not in fx_df.columns]
    if missing:
        raise ValueError(f'Missing FX columns: {missing}')
    rates = fx_df[SUPPORTED_CURRENCIES]
    if not np.isfinite(rates.to_numpy()).all() or (rates <= 0).any().any():
        raise ValueError("Expected positive FX rates without future backfills.")
    return fx_df


def _prior_fx(rates: pd.Series, dates: pd.Index) -> pd.Series:
    aligned = rates.reindex(dates, method="ffill", tolerance=pd.Timedelta(days=4))
    if aligned.isna().any():
        raise ValueError("Missing contemporaneous FX rate")
    return aligned


def build_fx_json(fx_df: pd.DataFrame) -> dict[str, Any]:
    # Performance Optimization: Avoid iterating row-by-row (itertuples) to construct JSON dict.
    # Instead, vectorize the index formatting and use Pandas C-optimized `to_dict(orient='index')`.
    # This reduces overhead by ~40% for large dataframes.
    formatted_df = fx_df[SUPPORTED_CURRENCIES].copy()
    formatted_df.index = cast(pd.DatetimeIndex, formatted_df.index).strftime('%Y-%m-%d')
    rates = formatted_df.astype(float).to_dict(orient='index')

    return {
        'base': 'USD',
        'currencies': SUPPORTED_CURRENCIES,
        'rates': rates,
    }


def get_latest_rates(fx_df: pd.DataFrame) -> dict:
    if fx_df.empty or not set(SUPPORTED_CURRENCIES).issubset(fx_df.columns):
        raise ValueError("Missing FX rates")
    row = fx_df.iloc[-1][SUPPORTED_CURRENCIES]
    if not np.isfinite(row.to_numpy(dtype=float)).all() or (row <= 0).any() or row["USD"] != 1:
        raise ValueError("Invalid FX rates")
    return {currency: float(row[currency]) for currency in SUPPORTED_CURRENCIES}


def format_currency(value):
    if not np.isfinite(value):
        return 'N/A'
    return f"${value:,.2f}"


def format_percent(value):
    if not np.isfinite(value):
        return 'N/A'
    percentage = value * 100
    sign = '' if percentage >= 0 else '-'
    return f"{sign}{abs(percentage):.2f}%"


def render_box_table(
    *,
    title=None,
    headers=None,
    rows=None,
    alignments=None,
    show_header=True,
    header_separator=True,
    width_hint=None,
    include_top_border=True,
    include_bottom_border=True,
):
    rows = rows or []
    if headers:
        column_count = len(headers)
    elif rows:
        column_count = len(rows[0])
    else:
        column_count = 0

    if column_count == 0:
        total_width = len(title or '')
        return '', total_width

    alignments = alignments or ['left'] * column_count

    widths = [0] * column_count
    if headers:
        for index, header in enumerate(headers):
            widths[index] = max(widths[index], len(str(header)))

    for row in rows:
        if len(row) != column_count:
            raise ValueError('Row has incorrect number of columns')
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(str(cell)))

    total_width = sum(width + 2 for width in widths) + column_count + 1
    if width_hint and width_hint > total_width:
        widths[-1] += width_hint - total_width
        total_width = width_hint

    if title:
        title_width = len(str(title)) + 4
        if title_width > total_width:
            extra = title_width - total_width
            base, remainder = divmod(extra, column_count)
            for index in range(column_count):
                widths[index] += base + (1 if index < remainder else 0)
            total_width = title_width

    def make_border(char='-'):
        return '+' + '+'.join(char * (width + 2) for width in widths) + '+'

    def format_row(values):
        cells = []
        for idx, value in enumerate(values):
            text = str(value)
            width = widths[idx]
            alignment = alignments[idx] if idx < len(alignments) else 'left'
            if alignment == 'right':
                text = text.rjust(width)
            elif alignment == 'center':
                text = text.center(width)
            else:
                text = text.ljust(width)
            cells.append(f' {text} ')
        return '|' + '|'.join(cells) + '|'

    lines = []
    if include_top_border:
        lines.append(make_border('-'))

    if title:
        title_line = '|' + title.center(total_width - 2) + '|'
        lines.append(title_line)
        lines.append(make_border('-'))

    if headers and show_header:
        lines.append(format_row(headers))
        if header_separator:
            lines.append(make_border('='))

    for row in rows:
        lines.append(format_row(row))

    if include_bottom_border:
        lines.append(make_border('-'))

    return '\n'.join(lines), total_width


def calculate_stats(
    latest_fx_rates: Dict[str, float], dated_funding: dict[str, float] | None = None
) -> Tuple[str, Dict[str, Any]]:
    """Calculate transaction statistics using split-adjusted data."""
    transactions_df = pd.read_parquet(DATA_DIR / 'checkpoints' / 'transactions_with_splits.parquet')
    transactions_df = transactions_df.sort_values(
        by=['trade_date', 'security', 'order_type']
    ).reset_index(drop=True)

    transactions_df = transaction_flows(transactions_df)
    total_transactions = len(transactions_df)
    buy_mask = transactions_df['order_type'].str.lower() == 'buy'
    sell_mask = transactions_df['order_type'].str.lower() == 'sell'

    total_buy_amount = transactions_df.loc[buy_mask, 'trade_value'].sum()
    total_sell_amount = transactions_df.loc[sell_mask, 'trade_value'].sum()

    # FIFO realized gain calculation
    from collections import deque

    realized_gain_total = 0.0
    unmatched = 0
    lots_by_security: dict[str, deque[list[float]]] = {}

    securities = transactions_df['security'].to_numpy()
    qtys = transactions_df['adjusted_quantity'].to_numpy(dtype=float)
    trade_values = (
        transactions_df["settlement"]
        .where(sell_mask, -transactions_df["settlement"])
        .to_numpy(dtype=float)
    )
    order_types = transactions_df['order_type'].to_numpy()

    for security, qty, trade_value, order_type in zip(
        securities, qtys, trade_values, order_types, strict=False
    ):
        price = trade_value / qty if qty else 0.0
        order_type_str = str(order_type).strip().lower()

        # Fees can exhaust the proceeds of a sale without changing shares disposed.
        if qty <= 0:
            continue

        lots = lots_by_security.setdefault(security, deque())

        if order_type_str == 'buy':
            # Store as list instead of dict for faster attribute access and mutability
            lots.append([qty, price])
        elif order_type_str == 'sell':
            remaining = qty
            while remaining > 1e-9 and lots:
                lot = lots[0]
                available = lot[0]
                used = min(remaining, available)
                realized_gain_total += (price - lot[1]) * used
                lot[0] -= used
                remaining -= used
                if lot[0] <= 1e-9:
                    lots.popleft()
            if remaining > 0.01:
                raise ValueError(f"{security} sale exceeds recorded FIFO lots")
            if remaining > 1e-9:
                unmatched += 1
        else:
            continue

    net_contributions = -transactions_df["cashflow"].sum()

    counts_data = {
        'total_transactions': int(total_transactions),
        'buy_orders': int(buy_mask.sum()),
        'sell_orders': int(sell_mask.sum()),
    }

    currency_values = {}
    for currency, rate in latest_fx_rates.items():
        funding = net_contributions if currency == "USD" else (dated_funding or {})[currency]
        currency_values[currency] = {
            'total_buy_amount': float(total_buy_amount * rate),
            'total_sell_amount': float(total_sell_amount * rate),
            'net_contributions': float(funding),
            'realized_gain': float(realized_gain_total * rate),
        }

    rows = [
        ['Total Transactions', f"{total_transactions:,}"],
        ['Buy Orders', f"{buy_mask.sum():,}"],
        ['Sell Orders', f"{sell_mask.sum():,}"],
        ['Total Buy Amount', format_currency(total_buy_amount)],
        ['Total Sell Amount', format_currency(total_sell_amount)],
        ['Net Contributions', format_currency(net_contributions)],
        ['FIFO Gain (estimate)', format_currency(realized_gain_total)],
    ]

    table, _ = render_box_table(
        title='TRANSACTION STATS',
        headers=['Metric', 'Value'],
        rows=rows,
        alignments=['left', 'right'],
    )

    stats_json = {
        'counts': counts_data,
        'accounting': {
            'netContributions': 'trade-date FX',
            'otherAmounts': 'closing FX',
            'realizedGain': 'FIFO estimate',
            'unmatchedDustSales': unmatched,
            'missingFees': (
                int((~transactions_df['fee_reported']).sum())
                if 'fee_reported' in transactions_df
                else None
            ),
        },
        'currency_values': currency_values,
    }

    return '\n' + table + '\n', stats_json


def calculate_holdings(latest_fx_rates: Dict[str, float]) -> Tuple[str, Dict[str, Any]]:
    """Calculate current holdings directly from the transaction ledger."""
    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        return _calculate_holdings(latest_fx_rates)


def _calculate_holdings(latest_fx_rates: Dict[str, float]) -> Tuple[str, Dict[str, Any]]:
    transactions_path = DATA_DIR / 'transactions.csv'
    if not transactions_path.exists():
        return "No current holdings.", {}

    transactions_df = pd.read_csv(transactions_path)
    transactions_df['Trade Date'] = pd.to_datetime(transactions_df['Trade Date'])
    transactions_df['Order Type'] = transactions_df['Order Type'].str.strip().str.lower()
    transactions_df = transactions_df[transactions_df['Order Type'].isin(['buy', 'sell'])].copy()
    transactions_df['Quantity'] = pd.to_numeric(
        transactions_df['Quantity'], errors='coerce'
    ).fillna(0.0)

    split_history_path = DATA_DIR / 'split_history.csv'
    splits_by_symbol = {
        symbol: [(pd.Timestamp(action.split_date), action.factor) for action in actions]
        for symbol, actions in load_splits(split_history_path).items()
    }

    share_totals: dict[str, Decimal] = {}

    sec_idx = int(transactions_df.columns.get_loc('Security')) + 1  # type: ignore[arg-type]
    qty_idx = int(transactions_df.columns.get_loc('Quantity')) + 1  # type: ignore[arg-type]
    date_idx = int(transactions_df.columns.get_loc('Trade Date')) + 1  # type: ignore[arg-type]
    type_idx = int(transactions_df.columns.get_loc('Order Type')) + 1  # type: ignore[arg-type]

    for row in transactions_df.itertuples(index=True, name=None):
        symbol = str(row[sec_idx])
        quantity = Decimal(str(row[qty_idx]))
        if quantity == 0:
            continue
        trade_date = row[date_idx]
        order_type = row[type_idx]

        multiplier = Decimal('1')
        split_symbol = ''.join(symbol.upper().split()).replace('-', '')
        for split_date, split_multiplier in splits_by_symbol.get(split_symbol, []):
            if split_date > trade_date:
                multiplier *= split_multiplier

        adjusted_quantity = quantity * multiplier
        if order_type == 'sell':
            adjusted_quantity = -adjusted_quantity

        share_totals[symbol] = share_totals.get(symbol, Decimal('0')) + adjusted_quantity

    if not share_totals:
        return "No current holdings.", {}

    holdings_frame = pd.Series(
        {symbol: float(total) for symbol, total in share_totals.items()}, name='shares'
    ).to_frame()
    holdings_frame.index.name = 'symbol'
    holdings_frame = holdings_frame[holdings_frame['shares'] > 0.01]

    try:
        holdings_details = pd.read_json(DATA_DIR / 'holdings_details.json', orient='index')
    except (FileNotFoundError, ValueError):
        holdings_details = pd.DataFrame(columns=['average_price', 'shares'])
    normalized_details = normalize_symbol_index(holdings_details)
    holdings_frame = holdings_frame.reset_index().rename(
        columns={'symbol': 'Symbol', 'shares': 'shares'}
    )
    holdings_frame['normalized_symbol'] = holdings_frame['Symbol'].str.replace('-', '', regex=False)
    normalized_details = normalized_details.reset_index().rename(
        columns={'index': 'details_symbol'}
    )
    normalized_details['normalized_symbol'] = normalized_details['details_symbol']
    holdings_frame = holdings_frame.merge(
        normalized_details,
        on='normalized_symbol',
        how='left',
        suffixes=('', '_broker'),
    )
    holdings_frame = holdings_frame.set_index('Symbol')

    fallback_display = holdings_frame.index.to_series()
    holdings_frame['display_symbol'] = holdings_frame['display_symbol'].combine_first(
        fallback_display
    )
    holdings_frame['average_price'] = pd.to_numeric(
        holdings_frame['average_price'], errors='coerce'
    ).fillna(0.0)
    holdings_frame['total_cost'] = holdings_frame['shares'] * holdings_frame['average_price']
    holdings_frame = holdings_frame.sort_values(by='total_cost', ascending=False)

    data_rows = []
    holdings_data: List[Dict[str, Any]] = []
    for row in holdings_frame.itertuples(index=True):
        symbol = str(row.Index)
        avg_price = float(row.average_price)  # type: ignore[arg-type]
        total_cost = row.total_cost if avg_price > 0 else np.nan
        display_symbol = getattr(row, 'display_symbol', symbol)
        holdings_data.append(
            {
                'security': str(display_symbol),
                'shares': float(row.shares),  # type: ignore[arg-type]
                'average_price_usd': avg_price if avg_price > 0 else None,
                'total_cost_usd': float(total_cost) if np.isfinite(total_cost) else None,  # type: ignore[arg-type]
            }
        )
        data_rows.append(
            [
                display_symbol,
                f"{row.shares:,.2f}",
                f"${avg_price:.2f}" if avg_price > 0 else 'N/A',
                format_currency(total_cost) if np.isfinite(total_cost) else 'N/A',  # type: ignore[arg-type]
            ]
        )

    table, _ = render_box_table(
        title='HOLDINGS',
        headers=['Security', 'Shares', 'Avg Price', 'Total Cost'],
        rows=data_rows,
        alignments=['left', 'right', 'right', 'right'],
    )
    holdings_json = {}
    for currency, rate in latest_fx_rates.items():
        converted_rows = []
        for item in holdings_data:
            avg_price_conv: Optional[float] = (
                float(item['average_price_usd'] * rate)
                if item['average_price_usd'] is not None
                else None
            )
            total_cost_value = (
                float(item['total_cost_usd'] * rate) if item['total_cost_usd'] is not None else None
            )
            converted_rows.append(
                {
                    'security': item['security'],
                    'shares': item['shares'],
                    'average_price': avg_price_conv,
                    'total_cost': total_cost_value,
                    'cost_basis': 'holdings_details',
                    'cost_quality': 'UNVERIFIED' if total_cost_value is not None else 'UNKNOWN',
                }
            )
        holdings_json[currency] = converted_rows

    return '\n' + table + '\nCosts from holdings details, unverified lots.\n', holdings_json


def get_performance_series():
    prices_df = read_price_indices(DATA_DIR / 'historical_prices.json')
    twrr_df = pd.read_parquet(DATA_DIR / 'twrr_series.parquet')

    twrr_df_reset = twrr_df.reset_index()
    twrr_df_reset.columns = ['date', 'value']
    twrr_df_reset['date'] = twrr_df_reset['date'].dt.strftime('%Y-%m-%d')

    series = {PORTFOLIO_SERIES_KEY: twrr_df_reset.to_dict('records')}
    # A live estimate can reprice exactly the last closed basket without
    # interpreting a new deposit or a missing quote as performance.
    marks_path = DATA_DIR / "checkpoints" / "holding_closes.json"
    if marks_path.exists() and series[PORTFOLIO_SERIES_KEY]:
        last = series[PORTFOLIO_SERIES_KEY][-1]
        basket = json.loads(marks_path.read_text(encoding="utf-8"))
        last["closingPrices"] = {
            t: data[last["date"]] for t, data in basket.items() if last["date"] in data
        }
        holdings = marks_path.with_name("holdings_daily.parquet")
        if holdings.exists():
            shares = pd.read_parquet(holdings)
            as_of = pd.Timestamp(last["date"])
            if as_of in shares.index:
                marks = shares.loc[as_of].reindex(last["closingPrices"]) * pd.Series(
                    last["closingPrices"], dtype=float
                )
                if not marks.empty and np.isfinite(marks).all() and marks.gt(0).all():
                    last["closingWeights"] = (marks / marks.sum()).to_dict()
    for col in prices_df.columns:
        growth = index_growth(prices_df[col], pd.DatetimeIndex(twrr_df.index))
        if not growth.empty:
            # Price charts can carry a holiday level. Daily inference needs observed closes.
            observed = set(prices_df[col].dropna().index)
            series[col] = [
                {
                    "date": day.strftime("%Y-%m-%d"),
                    "value": float(value),
                    **({"carried": True} if day not in observed and is_session(day.date()) else {}),
                }
                for day, value in zip(growth.index, growth, strict=True)
            ]
    return series


def _observed_level(value):
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        return value if np.isfinite(value) else np.nan
    return np.nan


def _valid_span(series, wealth):
    if len(series) < 2 or not _observed_level(series[0]["value"]) > 0:
        return False
    end = _observed_level(series[-1]["value"])
    return end > 0 or (wealth and end == 0)


def compute_cagr(series, years, *, wealth=False):
    if not series or years <= 0 or not _valid_span(series, wealth):
        return None
    start_val = series[0]['value']
    end_val = series[-1]['value']
    return (end_val / start_val) ** (1 / years) - 1


def _valid_endpoints(name, series):
    if not _valid_span(series, name == PORTFOLIO_SERIES_KEY):
        return False
    if name not in US_PRICE_INDICES:
        return True
    # Weekend padding is usable only when backed by the scheduled close.
    cutoff = session_on_or_before(date.fromisoformat(series[-1]["date"]))
    end = next((p for p in reversed(series) if p["date"] == cutoff.isoformat()), None)
    return bool(
        end
        and not any(p.get("carried") or p.get("provisional") for p in (series[0], end, series[-1]))
    )


def calculate_cagr(series_map):
    base_series = series_map.get('^LZ')
    if not base_series or len(base_series) < 2:
        return "CAGR unavailable: insufficient portfolio observations."

    start_date = pd.to_datetime(base_series[0]['date'])
    end_date = pd.to_datetime(base_series[-1]['date'])
    years = (end_date - start_date).days / 365.25

    if years <= 0:
        return "CAGR unavailable: invalid measurement period."

    data_rows = []
    other_ranges = []
    for name in order_series_names(series_map.keys()):
        series = series_map[name]
        if not _valid_endpoints(name, series):
            data_rows.append([name, "N/A", "N/A"])
            continue
        total_return = series[-1]["value"] / series[0]["value"] - 1
        span = years
        if len(series) > 1 and (series[0]["date"], series[-1]["date"]) != (
            base_series[0]["date"],
            base_series[-1]["date"],
        ):
            left, right = series[0]["date"], series[-1]["date"]
            span = (pd.to_datetime(right) - pd.to_datetime(left)).days / 365.25
            other_ranges.append(f"{name} {left} → {right}")
        cagr = compute_cagr(series, span, wealth=name == PORTFOLIO_SERIES_KEY)

        data_rows.append(
            [
                name,
                format_percent(total_return),
                format_percent(cagr if cagr is not None else np.nan),
            ]
        )

    data_table, data_width = render_box_table(
        headers=['Series', 'Total Return (%)', 'CAGR (%)'],
        rows=data_rows,
        alignments=['left', 'right', 'right'],
        include_top_border=False,
    )

    info_rows = [
        ['Period', f"{start_date.strftime('%Y-%m-%d')} → {end_date.strftime('%Y-%m-%d')}"],
        ['Years', f"{years:.2f}"],
    ]

    info_table, _ = render_box_table(
        title='PERFORMANCE CAGR',
        rows=info_rows,
        alignments=['left', 'right'],
        show_header=False,
        width_hint=data_width,
    )

    data_table, _ = render_box_table(
        headers=['Series', 'Total Return (%)', 'CAGR (%)'],
        rows=data_rows,
        alignments=['left', 'right', 'right'],
        include_top_border=False,
        width_hint=data_width,
    )

    return '\n'.join(['', info_table, data_table, *other_ranges, ''])


def compute_returns(points, period='daily'):
    if not points or len(points) < 2:
        return pd.Series(dtype=float) if period != 'annual' else {}

    df = pd.DataFrame(points)
    df['date'] = pd.to_datetime(df['date'])
    df = df.set_index('date').sort_index()

    if period == 'annual':
        resampled = df.resample('YE').last()
        returns = resampled.pct_change()['value'].dropna()
        return {str(idx.year): val for idx, val in returns.items()}

    if period == 'monthly':
        # Use month-end observations so beta aligns with Yahoo Finance (yfinance) methodology.
        resampled = df.resample('ME').last()
        returns = resampled.pct_change()['value'].dropna()
        return {pd.to_datetime(idx).strftime('%Y-%m'): val for idx, val in returns.items()}

    return df['value'].pct_change().dropna()


def calculate_annual_returns(series_map):
    def annual_returns_for_series(name, points):
        if not points or len(points) < 2:
            return {}

        df = pd.DataFrame(points)
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values('date')
        df['value'] = df['value'].map(_observed_level)
        usable = df["value"].ge(0) if name == PORTFOLIO_SERIES_KEY else df["value"].gt(0)
        df = df[np.isfinite(df["value"]) & usable]
        if df.empty:
            return {}

        # A missing US closing session also invalidates its weekend padding.
        us_index = name in US_PRICE_INDICES
        if us_index and "carried" in df:
            df.loc[df["carried"].eq(True), "value"] = np.nan
        levels = dict(zip(df["date"].dt.date, df["value"], strict=True))
        ends = {day.year: day for day in levels}
        last_year = max(ends)
        result = {}
        base = df["value"].iloc[0]
        for year, day in ends.items():
            if us_index:
                cutoff = date(year, 12, 31) if year < last_year else day
                day = session_on_or_before(cutoff)
            value = levels.get(day, np.nan)
            result[str(year)] = value / base - 1 if base > 0 else np.nan
            base = value
        return result

    annual_data = {
        name: annual_returns_for_series(name, points) for name, points in series_map.items()
    }

    all_years = sorted(
        list(set(year for returns in annual_data.values() for year in returns.keys()))
    )
    if not all_years:
        return "Return breakdown unavailable: no annual data."

    sorted_series_names = order_series_names(annual_data.keys())
    rows = []
    for year in all_years:
        row = [str(year)]
        for name in sorted_series_names:
            ret = annual_data[name].get(year)
            row.append(format_percent(ret if ret is not None else np.nan))
        rows.append(row)

    headers = ['Year'] + sorted_series_names
    alignments = ['left'] + ['right'] * len(sorted_series_names)
    table, _ = render_box_table(
        title='ANNUAL RETURNS',
        headers=headers,
        rows=rows,
        alignments=alignments,
    )
    return '\n' + table + '\n'


def _compute_weekday_daily_returns(points: List[Dict[str, Any]], *, wealth: bool = False) -> Any:
    """Return adjacent US session changes, excluding market holidays."""
    if not points or len(points) < 2:
        return pd.Series(dtype=float)

    df = pd.DataFrame(points)
    df['date'] = pd.to_datetime(df['date'])
    df = df.set_index('date').sort_index()
    levels = df['value'].map(_observed_level)
    if "carried" in df:
        levels = levels.mask(df["carried"].eq(True))
    return session_returns(levels, wealth=wealth)


def load_rf_rates(rf_path: Path = RF_DAILY_RATES_PATH) -> Any:
    """Load cached historical annualized risk-free rates indexed by date, or None."""
    if not rf_path.is_file():
        return None
    rf_df = pd.read_csv(rf_path)
    if rf_df.empty or 'date' not in rf_df.columns or 'rf_annual' not in rf_df.columns:
        return None
    rf_df['date'] = pd.to_datetime(rf_df['date'], errors='coerce')
    rf_df['rf_annual'] = pd.to_numeric(rf_df['rf_annual'], errors='coerce')
    rf_df = rf_df.dropna(subset=['date', 'rf_annual']).sort_values('date')
    if rf_df.empty:
        return None
    rf_df = rf_df.drop_duplicates(subset=['date'], keep='last')
    return rf_df.set_index('date')['rf_annual'].astype(float)


def _resolve_daily_rf(index: Any, risk_free_rate: Union[float, Any]) -> Union[float, Any]:
    """Return daily risk-free rate as a scalar or a Series aligned to index."""
    if isinstance(risk_free_rate, pd.Series):
        # Only a yield observed before the return date is known at the open.
        prior = risk_free_rate.dropna().sort_index()
        aligned = prior.reindex(
            pd.DatetimeIndex(index) - pd.Timedelta(days=1),
            method="ffill",
            tolerance=pd.Timedelta(days=6),
        )
        aligned.index = index
        if aligned.isna().all():
            return DEFAULT_RISK_FREE_RATE / TRADING_DAYS_PER_YEAR
        return aligned.fillna(DEFAULT_RISK_FREE_RATE) / TRADING_DAYS_PER_YEAR
    return float(risk_free_rate) / TRADING_DAYS_PER_YEAR


def _compute_relative_metrics(
    returns: Any,
    bench_returns: Any,
    risk_free_rate: Union[float, Any],
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Compute CAPM beta, annualized alpha, and information ratio against benchmark."""
    if bench_returns is None or len(bench_returns) < 2:
        return None, None, None

    aligned = pd.concat([returns.rename('p'), bench_returns.rename('m')], axis=1).dropna()
    if len(aligned) < 2:
        return None, None, None

    rf_daily = _resolve_daily_rf(aligned.index, risk_free_rate)
    port_excess_daily = aligned['p'] - rf_daily
    bench_excess_daily = aligned['m'] - rf_daily

    bench_var = float(bench_excess_daily.var())
    # For [1, market], det(X.T @ X / n) is the population variance.
    # A determinant below roundoff relative to trace² cannot support the HAC inverse.
    pop_var = bench_var * (len(aligned) - 1) / len(aligned)
    trace = 1 + float(bench_excess_daily.mean()) ** 2 + pop_var
    beta: Optional[float] = None
    if pop_var > 2 * np.finfo(float).eps * trace**2:
        beta = float(port_excess_daily.cov(bench_excess_daily) / bench_var)
    alpha: Optional[float] = None
    if beta is not None:
        port_excess_ann = float(port_excess_daily.mean()) * TRADING_DAYS_PER_YEAR
        bench_excess_ann = float(bench_excess_daily.mean()) * TRADING_DAYS_PER_YEAR
        alpha = port_excess_ann - beta * bench_excess_ann

    active = aligned['p'] - aligned['m']
    tracking_error = float(active.std()) * float(np.sqrt(TRADING_DAYS_PER_YEAR))
    info_ratio = (
        (float(active.mean()) * TRADING_DAYS_PER_YEAR) / tracking_error
        if tracking_error > 1e-12
        else None
    )
    return beta, alpha, info_ratio


def _matched_model(returns: pd.Series, market: pd.Series, rf: Any) -> dict[str, Any]:
    """Paired daily CAPM with a finite-sample-corrected Newey-West intercept interval."""
    from scripts.analysis.factor_attribution import _newey_west_se

    beta, alpha, info = _compute_relative_metrics(returns, market, rf)
    result: dict[str, Any] = {
        "beta": beta,
        "alpha": alpha,
        "info_ratio": info,
        "n": len(returns),
        "alpha95": None,
    }
    if beta is None or alpha is None or len(returns) <= HAC_LAGS + 2:
        return result
    daily = _resolve_daily_rf(returns.index, rf)
    x = (market - daily).to_numpy(dtype=float)
    y = (returns - daily).to_numpy(dtype=float)
    design = np.column_stack((np.ones(len(x)), x))
    residual = y - (alpha / TRADING_DAYS_PER_YEAR + beta * x)
    try:
        inverse = np.linalg.inv(design.T @ design)
    except np.linalg.LinAlgError:
        return {**result, "beta": None, "alpha": None}
    se = _newey_west_se(design, residual, inverse, lag_count=HAC_LAGS)
    radius = 1.96 * float(se[0]) * TRADING_DAYS_PER_YEAR
    result["alpha95"] = [alpha - radius, alpha + radius]
    return result


def benchmark_comparison(
    portfolio: list[dict[str, Any]],
    raw: dict[str, Any],
    rf: Any,
) -> dict[str, Any]:
    """Fit all proxies on identical observed session pairs, with no price imputation."""
    if not portfolio or any(not raw.get(sym) for sym in CAPM_MARKETS):
        return {"status": "unavailable"}
    dates = [point["date"] for point in portfolio]
    if dates != sorted(set(dates)):
        raise ValueError("Expected unique, increasing portfolio dates for benchmark pairing.")
    calendar = sessions(pd.Timestamp(dates[0]).date(), pd.Timestamp(dates[-1]).date())
    levels = pd.DataFrame(
        {t: raw[t] for t in CAPM_MARKETS}, index=calendar.strftime("%Y-%m-%d"), dtype=float
    )
    levels.index = pd.to_datetime(levels.index)
    valid = levels.where(np.isfinite(levels) & levels.gt(0))
    daily = valid.pct_change(fill_method=None)
    daily[PORTFOLIO_SERIES_KEY] = _compute_weekday_daily_returns(portfolio, wealth=True)
    daily = daily.dropna()
    if len(daily) <= HAC_LAGS + 2:
        return {"status": "insufficient"}
    rows = {
        sym: _matched_model(daily[PORTFOLIO_SERIES_KEY], daily[sym], rf) for sym in CAPM_MARKETS
    }
    relative = {PORTFOLIO_SERIES_KEY: rows[BENCHMARK_SERIES_KEY]}
    for name, values in raw.items():
        if not name.startswith("^"):
            continue
        observations = pd.Series(values, dtype=float)
        observations.index = pd.to_datetime(observations.index)
        on_sessions = observations.reindex(levels.index)
        returns = (
            on_sessions.where(np.isfinite(on_sessions) & on_sessions.gt(0))
            .pct_change(fill_method=None)
            .reindex(daily.index)
            .dropna()
        )
        relative[name] = _matched_model(returns, daily.loc[returns.index, BENCHMARK_SERIES_KEY], rf)
    observed = {p["date"]: p["value"] for p in portfolio}
    return {
        "status": "ok",
        "primary": BENCHMARK_SERIES_KEY,
        "lags": HAC_LAGS,
        "start": str(daily.index[0].date()),
        "end": str(daily.index[-1].date()),
        "n": len(daily),
        "portfolio": rows,
        "relative": relative,
        "endLevel": float(observed[daily.index[-1].date().isoformat()]),
        "portfolioAsOf": dates[-1],
        "portfolioLevel": portfolio[-1]["value"],
    }


def _comparison_lines(report: dict[str, Any]) -> list[str]:
    if report.get("status") != "ok":
        return ["Matched SPY returns unavailable. Relative statistics withheld."]
    lines = [
        f"CAPM on {report['n']} matched returns from {report['start']} through {report['end']}.",
        f"Annual portfolio alpha with approximate 95% Newey-West intervals ({report['lags']} lags).",
    ]
    entries = []
    for symbol, fit in report["portfolio"].items():
        label = "price index" if symbol.startswith("^") else "adjusted ETF"
        interval = fit["alpha95"]
        estimate = (
            f"{fit['alpha']:+.2%} [{interval[0]:+.2%}, {interval[1]:+.2%}]" if interval else "N/A"
        )
        entries.append((f"{symbol} ({label})", estimate))
    label_width = max((len(label) for label, _ in entries), default=0)
    lines.extend(f"{label.ljust(label_width)}  {estimate}" for label, estimate in entries)
    if all(
        fit["alpha95"] and fit["alpha95"][0] <= 0 <= fit["alpha95"][1]
        for fit in report["portfolio"].values()
    ):
        lines.append("All four intervals include zero.")
    return lines


def _compute_series_ratios(
    returns: Any,
    bench_returns: Any,
    risk_free_rate: Union[float, Any],
) -> Dict[str, Optional[float]]:
    """Compute Sharpe, full-sample Sortino, Beta, Alpha, and Info Ratio."""
    rf_daily = _resolve_daily_rf(returns.index, risk_free_rate)
    excess_daily = returns - rf_daily
    excess_return = float(excess_daily.mean()) * TRADING_DAYS_PER_YEAR
    excess_std = float(excess_daily.std())
    sharpe = (
        excess_return / (excess_std * float(np.sqrt(TRADING_DAYS_PER_YEAR)))
        if excess_std > MIN_EXCESS_STD
        else None
    )

    downside_diff = np.minimum(excess_daily.to_numpy(dtype=float), 0.0)
    downside_dev = float(np.sqrt(np.mean(downside_diff**2))) if len(downside_diff) > 0 else 0.0
    sortino = (
        excess_return / (downside_dev * float(np.sqrt(TRADING_DAYS_PER_YEAR)))
        if downside_dev > 0
        else None
    )

    beta, alpha, info_ratio = _compute_relative_metrics(returns, bench_returns, risk_free_rate)
    excess_vals = [float(v) for v in excess_daily]
    psr_stats = compute_probabilistic_sharpe(
        excess_vals,
        benchmark_sr_annual=0.0,
        periods_per_year=float(TRADING_DAYS_PER_YEAR),
    )
    psr_raw = psr_stats['psr']
    psr = float(psr_raw) if isinstance(psr_raw, (int, float)) else None
    return {
        'sharpe': sharpe,
        'sortino': sortino,
        'psr': psr,
        'beta': beta,
        'alpha': alpha,
        'info_ratio': info_ratio,
    }


def _format_ratio_value(value: Optional[float], spec: str) -> str:
    return format(value, spec) if value is not None else 'N/A'


def calculate_ratios(
    series_map: Dict[str, List[Dict[str, Any]]],
    risk_free_rate: Union[float, Any, None] = None,
    benchmark_key: str = BENCHMARK_SERIES_KEY,
    comparison: dict[str, Any] | None = None,
) -> str:
    if risk_free_rate is None:
        loaded_rf = load_rf_rates()
        effective_rf: Union[float, Any] = (
            loaded_rf if loaded_rf is not None else DEFAULT_RISK_FREE_RATE
        )
    else:
        effective_rf = risk_free_rate

    weekday_returns = {
        name: _compute_weekday_daily_returns(points, wealth=name == PORTFOLIO_SERIES_KEY)
        for name, points in series_map.items()
    }
    bench_returns = weekday_returns.get(benchmark_key)

    ratio_data: List[Dict[str, Any]] = []
    for name, returns in weekday_returns.items():
        if len(returns) < 2:
            continue
        metrics = _compute_series_ratios(returns, bench_returns, effective_rf)
        if comparison is not None:
            matched = comparison.get("relative", {}).get(name, {})
            for key in ("alpha", "beta", "info_ratio"):
                metrics[key] = matched.get(key)
        ratio_data.append({'name': name, **metrics})

    sorted_items = sorted(ratio_data, key=lambda x: (x['name'] != PORTFOLIO_SERIES_KEY, x['name']))
    rows = [
        [
            item['name'],
            _format_ratio_value(item['sharpe'], '.3f'),
            _format_ratio_value(item['sortino'], '.3f'),
            _format_ratio_value(item.get('psr'), '.1%'),
            _format_ratio_value(item['beta'], '.2f'),
            _format_ratio_value(item['alpha'], '+.2%'),
            _format_ratio_value(item['info_ratio'], '.3f'),
        ]
        for item in sorted_items
    ]

    table, _ = render_box_table(
        title='RISK RATIOS',
        headers=['Series', 'Sharpe', 'Sortino', 'PSR(>0)', 'Beta', 'Alpha', 'Info Ratio'],
        rows=rows,
        alignments=['left', 'right', 'right', 'right', 'right', 'right', 'right'],
    )

    if isinstance(effective_rf, pd.Series) and not effective_rf.empty:
        rf_note = (
            f"historical ^IRX risk-free rate, prior 7 days or 4% fallback "
            f"(avg {float(effective_rf.mean()):.2%}, latest {float(effective_rf.iloc[-1]):.2%})"
        )
    else:
        rf_scalar = (
            float(effective_rf)
            if not isinstance(effective_rf, pd.Series)
            else DEFAULT_RISK_FREE_RATE
        )
        rf_note = f"{rf_scalar:.1%} risk-free rate"

    indent = '  '
    notes = [
        f"{indent}Note: US equity sessions, {rf_note}, {benchmark_key} benchmark.",
        f"{indent}Historical returns estimate equity performance with gross distributions,",
        f"{indent}inferred funding and incomplete fees. Verify archive units before attribution.",
        f"{indent}Beta, alpha and information ratio use paired closes against {benchmark_key}.",
        '',
        f"{indent}- Sharpe: (Return - Risk-Free) / Volatility (Std. Dev. of daily excess returns)",
        f"{indent}- Sortino: (Return - Risk-Free) / Full-Sample Downside Semi-Deviation vs. r_f(t)/252",
        f"{indent}- PSR(>0): Probabilistic Sharpe Ratio vs. zero, adjusted for skew, kurtosis & N",
        f"{indent}  PSR assumes independent observations and omits strategy selection.",
        f"{indent}- Beta & Alpha: CAPM slope and annualized excess alpha vs. {benchmark_key}",
        f"{indent}- Info Ratio: Annualized active return vs. {benchmark_key} / Tracking Error",
    ]
    if comparison is not None:
        notes.extend(["", *_comparison_lines(comparison)])
    return '\n'.join(['', table, ''] + notes) + '\n'


def contribution_rows(transactions_df: pd.DataFrame, as_of: pd.Timestamp) -> list[dict[str, Any]]:
    """Carry net external contributions up to the final settled portfolio close."""
    if transactions_df.empty:
        return []
    transactions_df = transaction_flows(transactions_df)
    if transactions_df["trade_date"].max() > as_of:
        raise ValueError("Trade after final settled portfolio close.")
    baseline_date = pd.to_datetime(transactions_df.iloc[0]['trade_date']).date() - timedelta(days=1)
    running_rows: list[dict[str, Any]] = [
        {
            'tradeDate': baseline_date.strftime('%Y-%m-%d'),
            'amount': 0.0,
            'orderType': 'padding',
            'netAmount': 0.0,
        }
    ]
    running_total = 0.0
    last_trade_date = None

    for txn in transactions_df.itertuples(index=False):
        trade_date = pd.Timestamp(txn.trade_date).date()
        order_type = str(txn.order_type).strip().title()
        net_amount = -float(txn.cashflow)
        if net_amount == 0:
            continue

        if last_trade_date and trade_date > last_trade_date:
            padding_date = (pd.to_datetime(trade_date) - timedelta(days=1)).date()
            if padding_date >= last_trade_date:
                running_rows.append(
                    {
                        'tradeDate': padding_date.strftime('%Y-%m-%d'),
                        'amount': running_total,
                        'orderType': 'padding',
                        'netAmount': 0.0,
                    }
                )

        running_total += net_amount

        running_rows.append(
            {
                'tradeDate': trade_date.strftime('%Y-%m-%d'),
                'amount': running_total,
                'orderType': order_type,
                'netAmount': net_amount,
            }
        )

        last_trade_date = trade_date

    if last_trade_date and as_of.date() > last_trade_date:
        running_rows.append(
            {
                'tradeDate': as_of.strftime('%Y-%m-%d'),
                'amount': running_total,
                'orderType': 'padding',
                'netAmount': 0.0,
            }
        )

    return running_rows


def _convert_contributions(rows: pd.DataFrame, fx: pd.Series) -> pd.DataFrame:
    """Translate each external cash flow once, on its own settlement date."""
    converted = rows.copy()
    rates = _prior_fx(fx, rows.index)
    converted["netAmount"] = rows["netAmount"].astype(float) * rates.values
    converted["amount"] = converted["netAmount"].cumsum()
    return converted


def main() -> None:
    """Generate all stats files."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # --- Generate data for frontend charts ---
    balance_df = pd.read_parquet(DATA_DIR / 'daily_market_value.parquet')
    balance_df = (
        balance_df.reset_index()
        .rename(columns={'index': 'date', 'market_value': 'value'})
        .sort_values('date')
    )
    balance_df['date'] = pd.to_datetime(balance_df['date'])
    balance_df = balance_df.set_index('date')
    fx_df = load_fx_rates().loc[: balance_df.index.max()]
    daily_rates = align_fx(fx_df, balance_df.index)
    fx_payload = build_fx_json(fx_df)

    balance_series_by_currency: dict[str, list[dict[str, Any]]] = {}
    for currency in SUPPORTED_CURRENCIES:
        rates = daily_rates[currency]
        if rates.isna().any():
            raise ValueError("Missing contemporaneous FX rate")
        converted = balance_df['value'] * rates
        converted_df = pd.DataFrame(
            {
                'date': cast(pd.DatetimeIndex, balance_df.index).strftime('%Y-%m-%d'),
                'value': converted.astype(float),
            }
        )
        balance_series_by_currency[currency] = cast(
            List[Dict[str, Any]], converted_df.to_dict(orient='records')
        )

    with open(OUTPUT_DIR / 'balance_series.json', 'w') as f:
        json.dump(balance_series_by_currency, f)
    print("Successfully created balance_series.json")
    write_series_slices('balance_series', balance_series_by_currency, OUTPUT_DIR)

    transactions_df = pd.read_parquet(DATA_DIR / 'checkpoints' / 'transactions_with_splits.parquet')
    transactions_df = transactions_df.sort_values(
        by=['trade_date', 'order_type', 'security']
    ).reset_index(drop=True)

    running_rows = contribution_rows(transactions_df, pd.Timestamp(balance_df.index.max()))
    contribution_series_by_currency: dict[str, list[dict[str, Any]]] = {
        currency: [] for currency in SUPPORTED_CURRENCIES
    }
    if running_rows:
        running_df = pd.DataFrame(running_rows)
        running_df['tradeDate'] = pd.to_datetime(running_df['tradeDate'])
        running_df = running_df.sort_values('tradeDate', kind='stable')
        running_df = running_df.set_index('tradeDate')

        flow_rates = align_fx(fx_df, running_df.index.unique())
        for currency in SUPPORTED_CURRENCIES:
            converted_df = _convert_contributions(running_df, flow_rates[currency])
            converted_df = converted_df.reset_index()
            converted_df['tradeDate'] = converted_df['tradeDate'].dt.strftime('%Y-%m-%d')

            date_idx = int(converted_df.columns.get_loc('tradeDate')) + 1  # type: ignore[arg-type]
            amt_idx = int(converted_df.columns.get_loc('amount')) + 1  # type: ignore[arg-type]
            type_idx = int(converted_df.columns.get_loc('orderType')) + 1  # type: ignore[arg-type]
            net_idx = int(converted_df.columns.get_loc('netAmount')) + 1  # type: ignore[arg-type]

            contribution_series_by_currency[currency] = [
                {
                    'tradeDate': str(row[date_idx]),
                    'amount': float(row[amt_idx]),
                    'orderType': row[type_idx],
                    'netAmount': float(row[net_idx]),
                }
                for row in converted_df.itertuples(index=True, name=None)
            ]

    with open(OUTPUT_DIR / 'contribution_series.json', 'w') as f:
        json.dump(contribution_series_by_currency, f)
    print("Successfully created contribution_series.json")
    write_series_slices('contribution_series', contribution_series_by_currency, OUTPUT_DIR)

    with open(OUTPUT_DIR / 'fx_daily_rates.json', 'w') as f:
        json.dump(fx_payload, f)
    write_compressed_series(OUTPUT_DIR / 'fx_daily_rates.json')
    print("Successfully created fx_daily_rates.json")

    latest_rates = get_latest_rates(fx_df)

    perf_series = get_performance_series()
    attach_local_wealth(perf_series[PORTFOLIO_SERIES_KEY], from_ledger(DATA_DIR), daily_rates)
    with open(OUTPUT_DIR / 'performance_series.json', 'w') as f:
        json.dump(perf_series, f)
    write_compressed_series(OUTPUT_DIR / 'performance_series.json')
    print("Successfully created performance_series.json")

    # --- Generate text files for terminal stats ---
    totals = {
        code: points[-1]['amount']
        for code, points in contribution_series_by_currency.items()
        if points
    }
    stats_text, stats_json = calculate_stats(latest_rates, totals)
    (OUTPUT_DIR / 'transaction_stats.txt').write_text(stats_text)
    with open(OUTPUT_DIR / 'transaction_stats.json', 'w') as f:
        json.dump(stats_json, f)
    print("Successfully created transaction_stats.txt")
    print("Successfully created transaction_stats.json")

    holdings_text, holdings_json = calculate_holdings(latest_rates)
    (OUTPUT_DIR / 'holdings.txt').write_text(holdings_text)
    with open(OUTPUT_DIR / 'holdings.json', 'w') as f:
        json.dump(holdings_json, f)
    print("Successfully created holdings.txt")
    print("Successfully created holdings.json")

    cagr_text = calculate_cagr(perf_series)
    (OUTPUT_DIR / 'cagr.txt').write_text(cagr_text)
    print("Successfully created cagr.txt")

    annual_returns_text = calculate_annual_returns(perf_series)
    (OUTPUT_DIR / 'annual_returns.txt').write_text(annual_returns_text)
    print("Successfully created annual_returns.txt")

    rates = load_rf_rates()
    effective_rf = DEFAULT_RISK_FREE_RATE if rates is None else rates.loc[: balance_df.index.max()]
    raw = json.loads((DATA_DIR / "historical_prices.json").read_text())
    comparison = benchmark_comparison(perf_series[PORTFOLIO_SERIES_KEY], raw, effective_rf)
    comparison["notes"] = _comparison_lines(comparison)
    (OUTPUT_DIR / "capm.json").write_text(json.dumps(comparison, allow_nan=False, indent=2) + "\n")
    ratios_text = calculate_ratios(perf_series, effective_rf, comparison=comparison)
    (OUTPUT_DIR / 'ratios.txt').write_text(ratios_text)
    print("Successfully created ratios.txt")


if __name__ == "__main__":
    main()
