"""Input-schema and edge-case tests for daily TWRR calculation."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TWRR_DIR = PROJECT_ROOT / 'scripts' / 'twrr'


def _load_step06():
    utils_spec = importlib.util.spec_from_file_location('step06_test_utils', TWRR_DIR / 'utils.py')
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)
    spec = importlib.util.spec_from_file_location(
        'step06_compute_twrr_under_test', TWRR_DIR / 'step06_compute_twrr.py'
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


step06 = _load_step06()


def _patch_series_files(tmp_path, monkeypatch, market_frame, cashflow_frame):
    market_path = tmp_path / 'market.parquet'
    cashflow_path = tmp_path / 'cashflow.parquet'
    market_path.touch()
    cashflow_path.touch()
    monkeypatch.setattr(step06, 'MARKET_VALUE_PATH', market_path)
    monkeypatch.setattr(step06, 'CASHFLOW_PATH', cashflow_path)

    def read_parquet(path):
        return market_frame.copy() if path == market_path else cashflow_frame.copy()

    monkeypatch.setattr(step06.pd, 'read_parquet', read_parquet)


@pytest.mark.parametrize(
    ('market_frame', 'cashflow_frame', 'message'),
    [
        (pd.DataFrame({'wrong': [100.0]}), pd.DataFrame({'cashflow': [0.0]}), 'market_value'),
        (pd.DataFrame({'market_value': [100.0]}), pd.DataFrame({'wrong': [0.0]}), 'cashflow'),
    ],
)
def test_load_series_rejects_missing_required_column(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, market_frame, cashflow_frame, message
) -> None:
    _patch_series_files(tmp_path, monkeypatch, market_frame, cashflow_frame)

    with pytest.raises(ValueError, match=message):
        step06.load_series()


def test_load_series_requires_contemporaneous_marks_and_gross_flows(tmp_path, monkeypatch):
    dates = pd.date_range("2024-01-01", periods=3)
    mv = pd.DataFrame({"market_value": [100, 150, 0], "income": [0, 0, 3]}, index=dates)
    cf = pd.DataFrame(
        {
            "cashflow": [-50, 162],
            "contribution": [50, 0],
            "withdrawal": [0, 162],
            "internal_cash": [0, 0],
        },
        index=dates[1:],
    )
    _patch_series_files(tmp_path, monkeypatch, mv, cf)
    nav = step06.compute_twrr(**step06.load_series())
    assert nav.tolist() == pytest.approx([1, 1, 1.1])
    _patch_series_files(tmp_path, monkeypatch, mv.drop(index=dates[1]), cf)
    with pytest.raises(ValueError, match="market value"):
        step06.load_series()
    _patch_series_files(tmp_path, monkeypatch, mv, cf[["cashflow"]])
    with pytest.raises(ValueError, match="step-05"):
        step06.load_series()


@pytest.mark.parametrize(
    ("mv", "cf"),
    [
        ([100, float("nan")], [0, 0]),
        ([100, 1], [0, float("inf")]),
        ([100, -1], [0, 0]),
        ([0, 1], [0, 0]),
        ([0, 0], [0, 2]),
        ([1, 2], [0]),
    ],
)
def test_rejects_unknown_returns(mv, cf):
    with pytest.raises(ValueError):
        step06.compute_twrr(pd.Series(mv), pd.Series(cf))


def test_no_exposure_is_flat_and_mismatched_legs_fail():
    mv = pd.Series([100, 0, 0, 100])
    cf = pd.Series([-100, 110, 0, -100])
    assert step06.compute_twrr(mv, cf).tolist() == pytest.approx([1, 1.1, 1.1, 1.1])
    for withdrawal in [None, -cf, cf * 0]:
        with pytest.raises(ValueError):
            step06.compute_twrr(mv, cf, contribution=mv, withdrawal=withdrawal)


def test_compute_twrr_rejects_empty_market_value_series() -> None:
    with pytest.raises(ValueError, match='must not be empty'):
        step06.compute_twrr(pd.Series(dtype='float64'), pd.Series(dtype='float64'))
