"""Value-level tests for daily holdings construction and price loading."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TWRR_DIR = PROJECT_ROOT / 'scripts' / 'twrr'


def _load_step04():
    utils_spec = importlib.util.spec_from_file_location('step04_test_utils', TWRR_DIR / 'utils.py')
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)
    spec = importlib.util.spec_from_file_location(
        'step04_compute_holdings_under_test', TWRR_DIR / 'step04_compute_holdings.py'
    )
    module = importlib.util.module_from_spec(spec)
    previous_utils = sys.modules.get('utils')
    sys.modules['utils'] = twrr_utils
    try:
        spec.loader.exec_module(module)
    finally:
        if previous_utils is None:
            del sys.modules['utils']
        else:
            sys.modules['utils'] = previous_utils
    return module


step04 = _load_step04()


def _transactions(rows: list[tuple[str, str | None, str, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        rows, columns=['trade_date', 'order_type', 'security', 'adjusted_quantity']
    ).assign(trade_date=lambda frame: pd.to_datetime(frame['trade_date']))


def test_same_day_buy_and_sell_net_to_end_of_day_shares() -> None:
    transactions = _transactions(
        [
            ('2024-01-02', 'BUY', 'ACME', 10.0),
            ('2024-01-02', 'SELL', 'ACME', 4.0),
        ]
    )

    holdings = step04.build_holdings(transactions, pd.date_range('2024-01-02', periods=2))

    assert holdings['ACME'].tolist() == [6.0, 6.0]


def test_staggered_tickers_keep_zero_before_purchase_and_net_sales() -> None:
    transactions = _transactions(
        [
            ('2024-01-01', 'BUY', 'AAA', 10.0),
            ('2024-01-02', 'BUY', 'BBB', 2.0),
            ('2024-01-03', 'SELL', 'AAA', 5.0),
        ]
    )

    holdings = step04.build_holdings(transactions, pd.date_range('2024-01-01', periods=3))

    assert holdings['AAA'].tolist() == [10.0, 10.0, 5.0]
    assert holdings['BBB'].tolist() == [0.0, 2.0, 2.0]


def test_load_prices_strips_timezone_without_changing_session_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prices_path = tmp_path / 'prices.parquet'
    prices_path.touch()
    source = pd.DataFrame(
        {'ACME': [10.0]},
        index=pd.DatetimeIndex(['2024-01-02 00:00:00'], tz='America/New_York'),
    )
    monkeypatch.setattr(step04, 'PRICES_PATH', prices_path)
    monkeypatch.setattr(step04.pd, 'read_parquet', lambda _: source.copy())

    result = step04.load_prices()

    assert result.index.tolist() == [pd.Timestamp('2024-01-02')]
    assert result.index.tz is None


def test_load_prices_rejects_non_datetime_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prices_path = tmp_path / 'prices.parquet'
    prices_path.touch()
    monkeypatch.setattr(step04, 'PRICES_PATH', prices_path)
    monkeypatch.setattr(
        step04.pd, 'read_parquet', lambda _: pd.DataFrame({'ACME': [10.0]}, index=['2024-01-02'])
    )

    with pytest.raises(ValueError, match='DatetimeIndex'):
        step04.load_prices()


def test_build_holdings_normalizes_intraday_trades_to_session_dates() -> None:
    transactions = _transactions(
        [
            ('2024-01-02 09:30', 'BUY', 'ACME', 10.0),
            ('2024-01-02 15:45', 'SELL', 'ACME', 4.0),
        ]
    )

    holdings = step04.build_holdings(transactions, pd.date_range('2024-01-02', periods=2))

    assert holdings['ACME'].tolist() == [6.0, 6.0]


@pytest.mark.parametrize('order_type', [' buy ', 'BuY', 'sElL'])
def test_build_holdings_normalizes_supported_order_types(order_type: str) -> None:
    quantity = 2.0
    expected = -2.0 if order_type.strip().lower() == 'sell' else 2.0
    transactions = _transactions([('2024-01-02', order_type, 'ACME', quantity)])

    holdings = step04.build_holdings(transactions, pd.date_range('2024-01-02', periods=1))

    assert holdings['ACME'].tolist() == [expected]


@pytest.mark.parametrize('order_type', ['DIVIDEND', '', None])
def test_build_holdings_rejects_unknown_order_types(order_type: str | None) -> None:
    transactions = _transactions([('2024-01-02', order_type, 'ACME', 2.0)])

    with pytest.raises(ValueError, match='BUY or SELL'):
        step04.build_holdings(transactions, pd.date_range('2024-01-02', periods=1))


def test_build_holdings_rejects_transactions_outside_requested_date_index() -> None:
    transactions = _transactions([('2024-01-03', 'BUY', 'ACME', 2.0)])

    with pytest.raises(ValueError, match='outside the holdings date index'):
        step04.build_holdings(transactions, pd.date_range('2024-01-01', periods=2))


def test_build_holdings_aligns_timezone_aware_session_index() -> None:
    transactions = _transactions([('2024-01-02 12:00', 'BUY', 'ACME', 2.0)])
    date_index = pd.date_range('2024-01-02', periods=1, tz='America/New_York')

    holdings = step04.build_holdings(transactions, date_index)

    assert holdings.index.tolist() == [pd.Timestamp('2024-01-02')]
    assert holdings['ACME'].tolist() == [2.0]


def test_build_holdings_preserves_local_date_for_timezone_aware_trades() -> None:
    transactions = _transactions([('2024-01-02 23:30-05:00', 'BUY', 'ACME', 2.0)])

    holdings = step04.build_holdings(transactions, pd.date_range('2024-01-02', periods=1))

    assert holdings.index.tolist() == [pd.Timestamp('2024-01-02')]
    assert holdings['ACME'].tolist() == [2.0]


def test_compute_market_value_forward_fills_only_after_first_observation() -> None:
    dates = pd.date_range('2024-01-05', periods=4)
    holdings = pd.DataFrame({'ACME': [10.0, 10.0, 10.0, 10.0]}, index=dates)
    prices = pd.DataFrame(
        {'ACME': [2.0, 3.0]},
        index=pd.to_datetime(['2024-01-05', '2024-01-08']),
    )

    result = step04.compute_market_value(holdings, prices)

    assert result.tolist() == [20.0, 20.0, 20.0, 30.0]


def test_compute_market_value_normalizes_timezone_aware_indices() -> None:
    day = pd.Timestamp('2024-01-02', tz='America/New_York')
    holdings = pd.DataFrame({'ACME': [2.0]}, index=[day])
    prices = pd.DataFrame({'ACME': [10.0]}, index=[day])

    result = step04.compute_market_value(holdings, prices)

    assert result.index.tolist() == [pd.Timestamp('2024-01-02')]
    assert result.tolist() == [20.0]


def test_compute_market_value_allows_missing_prices_before_position_is_active() -> None:
    dates = pd.date_range('2024-01-01', periods=3)
    holdings = pd.DataFrame({'ACME': [0.0, 2.0, 2.0]}, index=dates)
    prices = pd.DataFrame({'ACME': [10.0, 10.0]}, index=dates[1:])

    result = step04.compute_market_value(holdings, prices)

    assert result.tolist() == [0.0, 20.0, 20.0]


def test_compute_market_value_does_not_backfill_a_future_price() -> None:
    dates = pd.date_range('2024-01-01', periods=2)
    holdings = pd.DataFrame({'ACME': [0.0, 2.0]}, index=dates)
    prices = pd.DataFrame({'ACME': [10.0]}, index=[dates[1]])

    result = step04.compute_market_value(holdings, prices)

    assert result.tolist() == [0.0, 20.0]


def test_compute_market_value_rejects_missing_price_for_held_position() -> None:
    dates = pd.date_range('2024-01-01', periods=2)
    holdings = pd.DataFrame({'ACME': [2.0, 2.0]}, index=dates)
    prices = pd.DataFrame({'ACME': [10.0]}, index=[dates[1]])

    with pytest.raises(ValueError, match='Missing or invalid price for ACME'):
        step04.compute_market_value(holdings, prices)


@pytest.mark.parametrize('price', [0.0, -1.0, float('nan'), float('inf')])
def test_compute_market_value_rejects_invalid_prices_for_held_positions(price: float) -> None:
    day = pd.Timestamp('2024-01-02')
    holdings = pd.DataFrame({'ACME': [2.0]}, index=[day])
    prices = pd.DataFrame({'ACME': [price]}, index=[day])

    with pytest.raises(ValueError, match='Missing or invalid price for ACME'):
        step04.compute_market_value(holdings, prices)


def test_compute_market_value_ignores_invalid_prices_for_zero_holdings() -> None:
    dates = pd.date_range('2024-01-01', periods=2)
    holdings = pd.DataFrame({'ACME': [0.0, 0.0]}, index=dates)
    prices = pd.DataFrame({'ACME': [float('nan'), 0.0]}, index=dates)

    result = step04.compute_market_value(holdings, prices)

    assert result.tolist() == [0.0, 0.0]


def test_compute_market_value_rejects_ticker_with_no_price_column() -> None:
    day = pd.Timestamp('2024-01-02')
    holdings = pd.DataFrame({'ACME': [2.0]}, index=[day])
    prices = pd.DataFrame({'OTHER': [10.0]}, index=[day])

    with pytest.raises(ValueError, match='Missing or invalid price for ACME'):
        step04.compute_market_value(holdings, prices)


def test_main_does_not_write_partial_checkpoints_when_price_validation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transactions = _transactions([('2024-01-02', 'BUY', 'ACME', 2.0)])
    prices = pd.DataFrame({'ACME': [float('nan')]}, index=[pd.Timestamp('2024-01-02')])
    monkeypatch.setattr(step04, 'ensure_directories', lambda: None)
    monkeypatch.setattr(step04, 'load_transactions', lambda: transactions)
    monkeypatch.setattr(step04, 'load_prices', lambda: prices)
    monkeypatch.setattr(
        step04, 'write_holdings', lambda *_: pytest.fail('must not write partial output')
    )
    monkeypatch.setattr(
        step04, 'write_market_value', lambda *_: pytest.fail('must not write partial output')
    )

    with pytest.raises(ValueError, match='Missing or invalid price'):
        step04.main()


def test_committed_ledger_has_valid_prices_for_all_held_positions() -> None:
    data_dir = PROJECT_ROOT / 'data'
    transactions = pd.read_parquet(data_dir / 'checkpoints' / 'transactions_with_splits.parquet')
    prices = pd.read_parquet(data_dir / 'historical_prices.parquet')
    overrides = pd.read_parquet(data_dir / 'historical_prices_overrides.parquet')

    transactions['trade_date'] = (
        pd.to_datetime(transactions['trade_date']).dt.tz_localize(None).dt.normalize()
    )
    prices.index = pd.DatetimeIndex(prices.index).tz_localize(None).normalize()

    date_index = pd.date_range(
        start=transactions['trade_date'].min(), end=prices.index.max(), freq='D'
    )
    if not overrides.empty:
        overrides = overrides.copy()
        overrides['date'] = pd.to_datetime(overrides['date']).dt.tz_localize(None).dt.normalize()
        overrides['ticker'] = overrides['ticker'].astype(str).str.upper()
        override_pivot = overrides.pivot_table(
            index='date', columns='ticker', values='adj_close', aggfunc='last'
        ).reindex(date_index)
        merged_prices = prices.reindex(date_index).combine_first(override_pivot).ffill()
    else:
        merged_prices = prices.reindex(date_index).ffill()

    holdings = step04.build_holdings(transactions, date_index)
    market_values = step04.compute_market_value(holdings, merged_prices)

    assert len(market_values) == len(date_index)
    assert market_values.notna().all()
    assert np.isfinite(market_values).all()
    assert (market_values >= 0).all()
