"""Tests for optional ledger columns in the step01 transactions loader."""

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
    utils_spec = importlib.util.spec_from_file_location('step01_test_utils', TWRR_DIR / 'utils.py')
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)

    spec = importlib.util.spec_from_file_location(
        f'step01_test_{module_name}', TWRR_DIR / f'{module_name}.py'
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


step01 = _load_twrr_module('step01_load_transactions')

BASE_COLUMNS = ("Trade Date", "Order Type", "Security", "Quantity", "Executed Price")
FEE_COLUMNS = BASE_COLUMNS + ("Fee",)
FULL_COLUMNS = BASE_COLUMNS + ("Fee", "Cashflow Type", "Lot ID", "Lot Allocations")


def _frame(rows: list, columns: tuple = BASE_COLUMNS) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=list(columns))


def test_legacy_five_column_frame_gets_optional_defaults() -> None:
    df = step01.clean_transactions(_frame([["01/02/2024", "Buy", "AAPL", 1.0, 100.0]]))

    assert df["fee"].tolist() == [0.0]
    assert df["cashflow_type"].tolist() == ["External"]
    assert df["lot_id"].tolist() == [""]
    assert df["lot_allocations"].tolist() == [""]


def test_fee_blank_defaults_to_zero_and_numeric_fee_is_preserved() -> None:
    df = step01.clean_transactions(
        _frame(
            [
                ["01/02/2024", "Buy", "AAPL", 1.0, 100.0, ""],
                ["01/03/2024", "Sell", "AAPL", 1.0, 110.0, "1.5"],
            ],
            columns=FEE_COLUMNS,
        )
    )

    assert df["fee"].tolist() == [0.0, 1.5]


def test_negative_fee_is_rejected() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        step01.clean_transactions(
            _frame([["01/02/2024", "Buy", "AAPL", 1.0, 100.0, "-0.5"]], columns=FEE_COLUMNS)
        )


def test_non_numeric_fee_is_rejected() -> None:
    with pytest.raises(ValueError, match="numeric"):
        step01.clean_transactions(
            _frame([["01/02/2024", "Buy", "AAPL", 1.0, 100.0, "abc"]], columns=FEE_COLUMNS)
        )


def test_cashflow_type_is_case_insensitive_with_external_default() -> None:
    df = step01.clean_transactions(
        _frame(
            [
                ["01/02/2024", "Buy", "AAPL", 1.0, 100.0, "", "EXTERNAL", "", ""],
                ["01/03/2024", "Sell", "AAPL", 1.0, 110.0, "", "internal", "", ""],
                ["01/04/2024", "Buy", "AAPL", 1.0, 105.0, "", "", "", ""],
            ],
            columns=FULL_COLUMNS,
        )
    )

    assert df["cashflow_type"].tolist() == ["External", "Internal", "External"]


def test_invalid_cashflow_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="External"):
        step01.clean_transactions(
            _frame(
                [["01/02/2024", "Buy", "AAPL", 1.0, 100.0, "", "Transfer", "", ""]],
                columns=FULL_COLUMNS,
            )
        )


def test_invalid_trade_date_is_rejected() -> None:
    with pytest.raises(ValueError, match='trade_date parsing failed'):
        step01.clean_transactions(_frame([['not-a-date', 'Buy', 'AAPL', 1.0, 100.0]]))


def test_unsupported_order_type_is_rejected() -> None:
    with pytest.raises(ValueError, match='order_type must be either'):
        step01.clean_transactions(_frame([['01/02/2024', 'Transfer', 'AAPL', 1.0, 100.0]]))


def test_lot_columns_are_stripped_and_preserved() -> None:
    df = step01.clean_transactions(
        _frame(
            [["01/02/2024", "Buy", "AAPL", 1.0, 100.0, "", "", " lot_abc ", ""]],
            columns=FULL_COLUMNS,
        )
    )

    assert df["lot_id"].tolist() == ["lot_abc"]
    assert df["lot_allocations"].tolist() == [""]


def test_load_transactions_reads_optional_columns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    csv_path = tmp_path / "transactions.csv"
    csv_path.write_text(
        "Trade Date,Order Type,Security,Quantity,Executed Price,Fee,Cashflow Type,Lot ID,Lot Allocations\n"
        "01/02/2024,Buy,AAPL,1.0,100.0,2.5,External,lot_abc,\n"
    )
    monkeypatch.setattr(step01, "RAW_TRANSACTIONS_PATH", csv_path)

    df = step01.clean_transactions(step01.load_transactions())

    assert df["fee"].tolist() == [2.5]
    assert df["fee"].dtype == 'float64'
    assert df["cashflow_type"].tolist() == ["External"]
    assert df["lot_id"].tolist() == ["lot_abc"]


def test_explicit_free_fills_are_distinct_from_unknown_fees_and_funding():
    from scripts.twrr.step05_cashflows import compute_flow_legs

    trades = step01.clean_transactions(
        _frame(
            [
                ["01/02/2024", "Buy", "A", 1.0, 100.0, "", "", "", ""],
                ["01/03/2024", "Sell", "A", 1.0, 110.0, "0", "External", "", ""],
            ],
            FULL_COLUMNS,
        )
    )
    daily = compute_flow_legs(trades, diagnostics=True)
    assert daily["missing_fees"].tolist() == [1, 0]
    assert daily["assumed_funding"].tolist() == [1, 0]


@pytest.mark.parametrize(
    "symbol,quantity,price",
    [
        ('', 1, 2),
        ('A', -1, 1),
        ('A', 0, 1),
        ('B', float('nan'), 2),
        ('B', 1, float('inf')),
        ('A', 1, -1),
    ],
)
def test_invalid_share_records_cannot_disappear_during_aggregation(symbol, quantity, price):
    with pytest.raises(ValueError, match='Invalid security'):
        step01.clean_transactions(_frame([["01/02/2024", "Buy", symbol, quantity, price]]))


def _reinvest(**overrides):
    row = {
        "Trade Date": "01/04/2024",
        "Security": "XYZ",
        "Order Type": "Buy",
        "Executed Price": 10,
        "Quantity": 0.2,
        "Cashflow Type": "Internal",
        "Reinvestment Ex Date": "2024-01-02",
        "Reinvestment Source": "Broker",
        "Reinvestment Amount": "1.97",
    }
    return pd.DataFrame([row | overrides])


def test_linked_trade_preserves_broker_debit_and_original_price():
    df = step01.clean_transactions(_reinvest())
    assert df.trade_value.tolist() == [1.97]
    assert df.funding_reported.tolist() == [True]
    assert df.executed_price.tolist() == [10]
    assert df.reinvestment_ex_date.iloc[0] == pd.Timestamp('2024-01-02')
    inferred = step01.clean_transactions(
        _reinvest(**{'Reinvestment Source': 'Inferred', 'Reinvestment Amount': ''})
    )
    assert inferred.trade_value.tolist() == [2]
    assert inferred.reinvestment_source.tolist() == ['Inferred']
    assert inferred.funding_reported.tolist() == [False]


@pytest.mark.parametrize(
    'bad',
    [
        {'Reinvestment Ex Date': '2024-01-05'},
        {'Reinvestment Ex Date': 'oops'},
        {'Reinvestment Ex Date': '20240102'},
        {'Reinvestment Ex Date': '2024-W01-2'},
        {'Reinvestment Ex Date': ''},
        {'Reinvestment Source': 'unknown'},
        {'Cashflow Type': 'External'},
        {'Order Type': 'Sell'},
        {'Reinvestment Amount': 'bad'},
        {'Reinvestment Amount': '-2'},
        {'Reinvestment Amount': 'nan'},
        {'Reinvestment Amount': 'inf'},
        {'Reinvestment Amount': '1e999'},
        {'Reinvestment Amount': ''},
        {'Reinvestment Source': 'Inferred'},
        {'Executed Price': 0},
    ],
)
def test_invalid_linked_reinvestment_is_rejected(bad):
    with pytest.raises(ValueError, match='[Rr]einvestment'):
        step01.clean_transactions(_reinvest(**bad))


def test_appends_preserve_reviewed_date_ties_and_identical_day_fill_order(tmp_path, monkeypatch):
    path = tmp_path / "transactions.csv"
    path.write_text(
        ",".join(BASE_COLUMNS)
        + "\n"
        + "".join(f"01/0{2+i%3}/2024,Buy,ABC,{i+1},10\n" for i in range(100))
    )
    monkeypatch.setattr(step01, "RAW_TRANSACTIONS_PATH", path)
    monkeypatch.setattr(step01.financial_quality, "LEGACY_ROWS", 100)
    monkeypatch.setattr(
        step01.financial_quality, "TRADE_PREFIX", step01.hash_data_row_prefix(path, 100)
    )
    reviewed = step01.clean_transactions(step01.load_transactions())
    with path.open("a") as stream:
        stream.write("01/05/2024,Buy,ABC,101,10\n01/05/2024,Sell,ABC,102,11\n")
    combined = step01.clean_transactions(step01.load_transactions())
    pd.testing.assert_frame_equal(combined.iloc[:100], reviewed)
    assert combined.quantity.tail(2).tolist() == [101, 102]
    assert combined.order_type.tail(2).tolist() == ["Buy", "Sell"]
