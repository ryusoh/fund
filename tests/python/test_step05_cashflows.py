"""Tests for fee-aware, internal-aware daily cashflow computation in step05."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
TWRR_DIR = PROJECT_ROOT / 'scripts' / 'twrr'


def _load_twrr_module(module_name):
    """Load a scripts/twrr module by file path, isolated from sys.modules.

    Mirrors tests/python/test_twrr_acceptance.py: the step modules do
    `from utils import append_changelog_entry`, but a bare `import utils` can
    resolve to scripts/utils/ once other tests put scripts/ on sys.path.
    """
    utils_spec = importlib.util.spec_from_file_location('step05_test_utils', TWRR_DIR / 'utils.py')
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)

    spec = importlib.util.spec_from_file_location(
        f'step05_test_{module_name}', TWRR_DIR / f'{module_name}.py'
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


step05 = _load_twrr_module('step05_cashflows')

COLUMNS = ("trade_date", "order_type", "security", "quantity", "executed_price", "trade_value")


def _transactions(rows: list, with_fee: bool = True, with_type: bool = True) -> pd.DataFrame:
    columns = list(COLUMNS)
    if with_fee:
        columns.append("fee")
    if with_type:
        columns.append("cashflow_type")
    return pd.DataFrame(rows, columns=columns)


def _row(
    day: str, order: str | None, value: float, fee: object = 0.0, flow: str | None = "External"
) -> list:
    return [day, order, "XYZ", 1.0, value, value, fee, flow]


def test_external_buy_and_sell_include_fee() -> None:
    daily = step05.compute_cashflows(
        _transactions(
            [_row("2024-01-02", "Buy", 1000.0, 5.0), _row("2024-01-03", "Sell", 1200.0, 2.0)]
        )
    )

    assert daily.loc[pd.Timestamp("2024-01-02")] == -1005.0
    assert daily.loc[pd.Timestamp("2024-01-03")] == 1198.0


def test_internal_rows_contribute_zero_even_with_fee() -> None:
    daily = step05.compute_cashflows(
        _transactions(
            [
                _row("2024-01-02", "Buy", 1000.0, 5.0, "Internal"),
                _row("2024-01-03", "Sell", 1200.0, 2.0, "internal"),
            ]
        )
    )

    assert daily.loc[pd.Timestamp("2024-01-02")] == 0.0
    assert daily.loc[pd.Timestamp("2024-01-03")] == 0.0


def test_zero_price_rows_contribute_zero() -> None:
    daily = step05.compute_cashflows(_transactions([_row("2024-01-02", "Buy", 0.0, 5.0)]))

    assert daily.loc[pd.Timestamp("2024-01-02")] == 0.0


def test_fee_and_cashflow_columns_default_when_absent() -> None:
    daily = step05.compute_cashflows(
        _transactions(
            [
                ["2024-01-02", "Buy", "XYZ", 1.0, 1000.0, 1000.0],
                ["2024-01-03", "Sell", "XYZ", 1.0, 1200.0, 1200.0],
            ],
            with_fee=False,
            with_type=False,
        )
    )

    assert daily.loc[pd.Timestamp("2024-01-02")] == -1000.0
    assert daily.loc[pd.Timestamp("2024-01-03")] == 1200.0


def test_same_day_cashflows_are_summed() -> None:
    daily = step05.compute_cashflows(
        _transactions(
            [
                _row("2024-01-02", "Buy", 1000.0, 5.0),
                _row("2024-01-02", "Sell", 500.0, 0.0),
                _row("2024-01-02", "Buy", 300.0, 0.0, "Internal"),
            ]
        )
    )

    assert len(daily) == 1
    assert daily.loc[pd.Timestamp("2024-01-02")] == -505.0


def test_timezone_aware_trades_group_by_local_trade_date() -> None:
    transactions = _transactions(
        [
            _row("2024-03-10 23:30:00-04:00", "Buy", 100.0),
            _row("2024-03-10 23:45:00-04:00", "Sell", 120.0),
        ]
    )

    daily = step05.compute_cashflows(transactions)

    assert daily.index.tolist() == [pd.Timestamp("2024-03-10")]
    assert daily.iloc[0] == 20.0


@pytest.mark.parametrize(
    ("order", "value", "expected"),
    [(" Buy ", 100.0, -100.0), ("BUY", 100.0, -100.0), ("sElL", 100.0, 100.0)],
)
def test_order_types_are_trimmed_and_case_insensitive(
    order: str, value: float, expected: float
) -> None:
    daily = step05.compute_cashflows(_transactions([_row("2024-01-02", order, value)]))

    assert daily.iloc[0] == expected


@pytest.mark.parametrize("order", ["transfer", "", None])
def test_unknown_or_missing_order_types_fail_closed(order: str | None) -> None:
    with pytest.raises(ValueError, match="order_type must be Buy or Sell"):
        step05.compute_cashflows(_transactions([_row("2024-01-02", order, 100.0)]))


@pytest.mark.parametrize("flow", ["", None])
def test_blank_cashflow_type_defaults_to_external(flow: str | None) -> None:
    daily = step05.compute_cashflows(_transactions([_row("2024-01-02", "Buy", 100.0, flow=flow)]))

    assert daily.iloc[0] == -100.0


@pytest.mark.parametrize("flow", ["transfer", "dividend"])
def test_unknown_cashflow_types_are_rejected(flow: str) -> None:
    with pytest.raises(ValueError, match="cashflow_type"):
        step05.compute_cashflows(_transactions([_row("2024-01-02", "Buy", 100.0, flow=flow)]))


@pytest.mark.parametrize("fee", ["not-a-fee", "NaN", "inf", -1.0])
def test_invalid_fees_are_not_silently_converted_to_zero(fee: object) -> None:
    with pytest.raises(ValueError, match="fee"):
        step05.compute_cashflows(_transactions([_row("2024-01-02", "Buy", 100.0, fee=fee)]))


@pytest.mark.parametrize("fee", [None, ""])
def test_blank_fees_still_default_to_zero(fee: object) -> None:
    daily = step05.compute_cashflows(_transactions([_row("2024-01-02", "Buy", 100.0, fee=fee)]))

    assert daily.iloc[0] == -100.0


@pytest.mark.parametrize("price", [None, "not-a-price", float("nan"), float("inf"), -1.0])
def test_invalid_execution_prices_are_rejected(price: object) -> None:
    transactions = _transactions([_row("2024-01-02", "Buy", 100.0)])
    transactions['executed_price'] = [price]

    with pytest.raises(ValueError, match="executed_price"):
        step05.compute_cashflows(transactions)


@pytest.mark.parametrize("trade_value", [None, "not-a-value", float("nan"), float("inf"), -1.0])
def test_invalid_trade_values_are_rejected(trade_value: object) -> None:
    transactions = _transactions([_row("2024-01-02", "Buy", 100.0)])
    transactions['trade_value'] = [trade_value]

    with pytest.raises(ValueError, match="trade_value"):
        step05.compute_cashflows(transactions)


def test_same_day_external_cashflows_with_fees_net_after_normalizing_order_types() -> None:
    daily = step05.compute_cashflows(
        _transactions(
            [
                _row("2024-01-02", " buy ", 100.0, 2.0),
                _row("2024-01-02", " SELL ", 60.0, 1.0),
            ]
        )
    )

    assert daily.tolist() == [-43.0]


def test_free_shares_pay_only_the_fee_even_on_a_nontrading_day() -> None:
    legs = step05.compute_flow_legs(
        pd.DataFrame(
            {
                "trade_date": ["2024-01-01"],
                "trade_value": [0.0],
                "executed_price": [0.0],
                "order_type": ["Buy"],
                "fee": [2.5],
            }
        ),
        diagnostics=True,
    )
    assert legs["cashflow"].iat[0] == 0
    assert legs["internal_cash"].iat[0] == -2.5
    assert legs["off_session"].iat[0] == 1
    assert "missing_fees" not in legs


def test_quality_counts_are_not_currency_legs():
    trades = pd.DataFrame(
        dict(
            trade_date=["2026-01-02"] * 2,
            trade_value=[10, 5],
            executed_price=[10, 5],
            order_type=["Buy", "Buy"],
            fee_reported=[True, False],
            funding_reported=[False, False],
        )
    )
    base = step05.compute_flow_legs(trades)
    extended = step05.compute_flow_legs(trades, diagnostics=True)
    assert set(base.columns) == {"cashflow", "contribution", "withdrawal", "internal_cash"}
    pd.testing.assert_frame_equal(extended[base.columns], base)
    assert extended["missing_fees"].sum() == 1
    assert extended["assumed_funding"].sum() == 2
