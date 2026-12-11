"""Value-level tests for daily holdings construction and price loading."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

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


def _transactions(rows: list[tuple[str, str, str, float]]) -> pd.DataFrame:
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
