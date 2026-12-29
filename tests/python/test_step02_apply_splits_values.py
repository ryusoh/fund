"""Value-level tests for historical split parsing and adjustment."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TWRR_DIR = PROJECT_ROOT / 'scripts' / 'twrr'


def _load_step02():
    utils_spec = importlib.util.spec_from_file_location(
        'step02_values_utils', TWRR_DIR / 'utils.py'
    )
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)
    spec = importlib.util.spec_from_file_location(
        'step02_apply_splits_values_under_test', TWRR_DIR / 'step02_apply_splits.py'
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


step02 = _load_step02()


def _transactions(rows: list[tuple[str, str, float]], index: list[int] | None = None):
    frame = pd.DataFrame(rows, columns=['trade_date', 'security', 'quantity'])
    frame['trade_date'] = pd.to_datetime(frame['trade_date'])
    frame['order_type'] = 'BUY'
    if index is not None:
        frame.index = index
    return frame


def _splits(rows: list[tuple[str, str, float]]):
    return pd.DataFrame(rows, columns=['security', 'split_date', 'split_factor']).assign(
        split_date=lambda frame: pd.to_datetime(frame['split_date'])
    )


@pytest.mark.parametrize('ratio', ['nan:1', 'inf:1', '-inf:1', '1:nan', '1:inf', '1:-inf'])
def test_parse_split_ratio_rejects_non_finite_components(ratio: str) -> None:
    with pytest.raises(ValueError, match='finite'):
        step02.parse_split_ratio(ratio)


def test_parse_split_ratio_rejects_overflow_from_finite_components() -> None:
    with pytest.raises(ValueError, match='factor must be finite'):
        step02.parse_split_ratio('1e308:1e-308')


@pytest.mark.parametrize('ratio', [':', '2:', ':1', '2:1:3'])
def test_parse_split_ratio_rejects_incomplete_or_extra_components(ratio: str) -> None:
    with pytest.raises(ValueError):
        step02.parse_split_ratio(ratio)


@pytest.mark.parametrize(
    ('contents', 'missing'),
    [
        ('Split Date,Split Ratio\n2024-01-02,2:1\n', 'Symbol'),
        ('Symbol,Split Ratio\nAAPL,2:1\n', 'Split Date'),
        ('Symbol,Split Date\nAAPL,2024-01-02\n', 'Split Ratio'),
    ],
)
def test_load_split_history_requires_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contents: str, missing: str
) -> None:
    path = tmp_path / 'splits.csv'
    path.write_text(contents, encoding='utf-8')
    monkeypatch.setattr(step02, 'SPLIT_HISTORY_PATH', path)

    with pytest.raises(ValueError, match=f'missing required columns.*{missing}'):
        step02.load_split_history()


def test_load_split_history_normalizes_symbols_and_sorts_split_dates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / 'splits.csv'
    path.write_text(
        'Symbol,Split Date,Split Ratio\n aapl ,2024-01-03,2:1\nAAPL,2024-01-02,3:2\n',
        encoding='utf-8',
    )
    monkeypatch.setattr(step02, 'SPLIT_HISTORY_PATH', path)

    result = step02.load_split_history()

    assert result['security'].tolist() == ['AAPL', 'AAPL']
    assert result['split_date'].tolist() == [
        pd.Timestamp('2024-01-02'),
        pd.Timestamp('2024-01-03'),
    ]
    assert result['split_factor'].tolist() == [1.5, 2.0]


def test_apply_split_adjustments_with_no_splits_preserves_quantities() -> None:
    transactions = _transactions([('2024-01-02', 'AAPL', 3.0)])
    splits = pd.DataFrame(columns=['security', 'split_date', 'split_factor'])

    result = step02.apply_split_adjustments(transactions, splits)

    assert result['split_adjustment_factor'].tolist() == [1.0]
    assert result['adjusted_quantity'].tolist() == [3.0]


def test_apply_split_adjustments_obeys_effective_date_boundary() -> None:
    transactions = _transactions(
        [
            ('2024-01-02', 'AAPL', 3.0),
            ('2024-01-03', 'AAPL', 4.0),
            ('2024-01-04', 'AAPL', 5.0),
        ]
    )

    result = step02.apply_split_adjustments(transactions, _splits([('AAPL', '2024-01-03', 2.0)]))

    assert result['split_adjustment_factor'].tolist() == [2.0, 1.0, 1.0]
    assert result['adjusted_quantity'].tolist() == [6.0, 4.0, 5.0]


def test_apply_split_adjustments_sorts_and_compounds_splits_per_trade_date() -> None:
    transactions = _transactions(
        [
            ('2024-01-01', 'AAPL', 1.0),
            ('2024-01-03', 'AAPL', 2.0),
            ('2024-01-05', 'AAPL', 4.0),
        ]
    )
    splits = _splits([('AAPL', '2024-01-05', 3.0), ('AAPL', '2024-01-03', 2.0)])

    result = step02.apply_split_adjustments(transactions, splits)

    assert result['split_adjustment_factor'].tolist() == [6.0, 3.0, 1.0]
    assert result['adjusted_quantity'].tolist() == [6.0, 6.0, 4.0]


def test_apply_split_adjustments_only_changes_matching_security() -> None:
    transactions = _transactions([('2024-01-01', 'AAPL', 2.0), ('2024-01-01', 'MSFT', 3.0)])

    result = step02.apply_split_adjustments(transactions, _splits([('AAPL', '2024-01-02', 4.0)]))

    assert result['adjusted_quantity'].tolist() == [8.0, 3.0]
    assert result['split_adjustment_factor'].tolist() == [4.0, 1.0]


def test_apply_split_adjustments_preserves_input_and_non_default_index() -> None:
    transactions = _transactions([('2024-01-01', 'AAPL', 2.0)], index=[17])
    transactions['memo'] = 'original'
    original = transactions.copy(deep=True)

    result = step02.apply_split_adjustments(transactions, _splits([('AAPL', '2024-01-02', 2.0)]))

    pd.testing.assert_frame_equal(transactions, original)
    assert result.index.tolist() == [17]
    assert result['memo'].tolist() == ['original']
    assert result['adjusted_quantity'].tolist() == [4.0]


def test_post_exit_actions_compound_once_even_for_duplicate_rows(tmp_path, monkeypatch):
    path = tmp_path / "splits.csv"
    path.write_text(
        "Symbol,Split Date,Split Ratio,Split Multiplier\n"
        "XYZ,2025-02-03,1:5,0.2\n xyz ,2025-02-03,1:5,0.2\n"
        "XYZ,2026-01-12,3:1,3\n"
    )
    monkeypatch.setattr(step02, "SPLIT_HISTORY_PATH", path)
    trades = _transactions([("2024-01-02", "XYZ", 20), ("2024-01-05", "XYZ", 20)])
    trades["trade_value"] = [100, 102]
    result = step02.apply_split_adjustments(trades, step02.load_split_history())
    assert result.adjusted_quantity.tolist() == pytest.approx([12, 12])
    assert result.trade_value.tolist() == [100, 102]


@pytest.mark.parametrize(
    "rows",
    [
        "XYZ,2025-01-02,1:5,5",
        "XYZ,2025-01-02,1:5,nan",
        "XYZ,2025-01-02,1e308:1e-308,1",
        "XYZ,2025-01-02,1e310:1e310,1",
        "XYZ,20250102,1:5,0.2",
        "XYZ,2025-01-02,-2:-1,2",
        "XYZ,2025-01-01,2:1,2\nXYZ,2025-01-02,2:1,2",
        "XYZ,2025-01-02,2:1,2\nXYZ,2024-12-31,4:2,2",
    ],
)
def test_conflicting_or_ambiguous_units_stop_before_valuation(tmp_path, monkeypatch, rows):
    path = tmp_path / "splits.csv"
    path.write_text("Symbol,Split Date,Split Ratio,Split Multiplier\n" + rows + "\n")
    monkeypatch.setattr(step02, "SPLIT_HISTORY_PATH", path)
    with pytest.raises(ValueError):
        step02.load_split_history()


def test_older_distinct_splits_do_not_require_a_modern_market_calendar(tmp_path, monkeypatch):
    path = tmp_path / 'splits.csv'
    path.write_text('Symbol,Split Date,Split Ratio\nXYZ,2000-06-21,2:1\nXYZ,2005-02-28,2:1\n')
    monkeypatch.setattr(step02, 'SPLIT_HISTORY_PATH', path)
    assert step02.load_split_history().split_factor.tolist() == [2, 2]
