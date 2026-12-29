"""Tests for scripts/twrr/step07_plot_twrr.py local benchmark reuse."""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _load_step07():
    utils_spec = importlib.util.spec_from_file_location(
        'twrr_step07_test_utils', PROJECT_ROOT / 'scripts' / 'twrr' / 'utils.py'
    )
    assert utils_spec is not None and utils_spec.loader is not None
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)

    spec = importlib.util.spec_from_file_location(
        'twrr_step07_under_test', PROJECT_ROOT / 'scripts' / 'twrr' / 'step07_plot_twrr.py'
    )
    assert spec is not None and spec.loader is not None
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


step07 = _load_step07()


def test_build_benchmark_traces_reuses_local_prices_before_yfinance() -> None:
    dates = pd.date_range('2026-12-01', '2026-12-03', freq='D')
    local_prices = pd.DataFrame(
        {
            '^GSPC': [5000.0, 5050.0, 5100.0],
            '^IXIC': [18000.0, 18180.0, 18360.0],
        },
        index=dates,
    )

    fallback_df = pd.DataFrame({'Close': [40000.0, 40400.0, 40800.0]}, index=dates)
    with patch.object(step07.yf, 'Ticker') as mock_ticker:
        mock_ticker.return_value = MagicMock(history=MagicMock(return_value=fallback_df))
        traces = step07.build_benchmark_traces(dates, prices_df=local_prices)

    called_symbols = {call.args[0] for call in mock_ticker.call_args_list}
    assert '^GSPC' not in called_symbols
    assert '^IXIC' not in called_symbols
    assert '^DJI' in called_symbols

    gspc_trace = next(t for t in traces if t.name == '^GSPC')
    assert list(gspc_trace.y) == [100.0, 101.0, 102.0]


def test_offline_missing_benchmark_stops_without_a_download(monkeypatch):
    import pytest

    monkeypatch.setenv("TWRR_OFFLINE", "1")
    dates = pd.date_range("2026-12-01", periods=3)
    with (
        patch.object(step07.yf, "Ticker") as fetch,
        pytest.raises(ValueError, match="offline benchmark"),
    ):
        step07.build_benchmark_traces(dates, prices_df=pd.DataFrame(index=dates))
    fetch.assert_not_called()


def test_late_benchmark_inception_never_uses_future_close():
    dates = pd.date_range("2024-01-01", periods=5)
    quotes = pd.DataFrame({"^HSI": [100, 110]}, index=dates[[2, 4]])
    with patch.object(step07, "BENCHMARKS", {"^HSI": "^HSI"}):
        (trace,) = step07.build_benchmark_traces(dates, prices_df=quotes)
    assert list(pd.to_datetime(trace.x)) == list(dates[2:])
    assert list(trace.y.round(8)) == [100, 100, 110]
