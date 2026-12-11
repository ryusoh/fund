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


def test_load_series_aligns_cashflow_only_dates_to_the_union(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    market = pd.DataFrame(
        {'market_value': [100.0, 120.0]}, index=pd.to_datetime(['2024-01-01', '2024-01-03'])
    )
    cashflow = pd.DataFrame({'cashflow': [-10.0]}, index=pd.to_datetime(['2024-01-02']))
    _patch_series_files(tmp_path, monkeypatch, market, cashflow)

    market_value, daily_cashflow = step06.load_series()

    assert market_value.tolist() == [100.0, 100.0, 120.0]
    assert daily_cashflow.tolist() == [0.0, -10.0, 0.0]


def test_compute_twrr_rejects_empty_market_value_series() -> None:
    with pytest.raises(ValueError, match='must not be empty'):
        step06.compute_twrr(pd.Series(dtype='float64'), pd.Series(dtype='float64'))
