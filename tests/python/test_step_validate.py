"""Tests for scripts/twrr/step_validate.py — the pre-commit data gate.

Each invariant is exercised with tiny hand-built frames; the regression case
mirrors the 2026-09-02 ANET incident (a held ticker's price column going
all-NaN in one run).
"""

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

spec = importlib.util.spec_from_file_location(
    'step_validate_under_test', PROJECT_ROOT / 'scripts' / 'twrr' / 'step_validate.py'
)
assert spec is not None and spec.loader is not None
step_validate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(step_validate)


def _prices(columns_by_ticker, days=10):
    """Build a daily price frame. values=None means an all-NaN column."""
    index = pd.date_range('2026-08-24', periods=days, freq='D')
    frame = pd.DataFrame(index=index)
    for ticker, values in columns_by_ticker.items():
        frame[ticker] = values if values is not None else float('nan')
    return frame


def _holdings_daily(shares_by_ticker, days=3):
    index = pd.date_range('2026-08-31', periods=days, freq='D')
    return pd.DataFrame(shares_by_ticker, index=index, dtype='float64')


class TestHeldTickerCoverage:
    def test_held_ticker_with_recent_prices_passes(self):
        prices = _prices({'ANET': [100.0] * 10})
        held = step_validate.held_tickers(_holdings_daily({'ANET': [10.0] * 3}))
        assert step_validate.check_held_ticker_coverage(prices, held) == []

    def test_held_ticker_with_stale_prices_fails(self):
        stale = [100.0] * 3 + [float('nan')] * 7
        prices = _prices({'ANET': stale})
        held = step_validate.held_tickers(_holdings_daily({'ANET': [10.0] * 3}))
        violations = step_validate.check_held_ticker_coverage(prices, held, coverage_days=7)
        assert len(violations) == 1
        assert 'ANET' in violations[0]

    def test_held_ticker_with_no_column_fails(self):
        prices = _prices({'VT': [100.0] * 10})
        held = step_validate.held_tickers(_holdings_daily({'ANET': [10.0] * 3}))
        violations = step_validate.check_held_ticker_coverage(prices, held)
        assert len(violations) == 1
        assert 'no price column' in violations[0]

    @pytest.mark.parametrize('bad_price', [0.0, -0.01])
    def test_held_ticker_with_non_positive_recent_price_fails(self, bad_price):
        values = [100.0] * 10
        values[-1] = bad_price
        prices = _prices({'ANET': values})
        held = step_validate.held_tickers(_holdings_daily({'ANET': [10.0] * 3}))

        violations = step_validate.check_held_ticker_coverage(prices, held)

        assert violations == ['ANET: held but has a non-positive price in the last 7 days']

    def test_sold_ticker_is_not_required_to_have_prices(self):
        prices = _prices({'VT': [100.0] * 10})
        holdings = _holdings_daily({'VT': [10.0, 10.0, 10.0], 'ANET': [5.0, 5.0, 0.0]})
        held = step_validate.held_tickers(holdings)
        assert held == {'VT'}
        assert step_validate.check_held_ticker_coverage(prices, held) == []

    def test_fractional_dust_residue_is_not_treated_as_held(self):
        # Real checkpoints carry tiny negative residues from fractional-share
        # rounding on sells (e.g. -0.00074 shares); they must not count.
        holdings = _holdings_daily({'VT': [10.0] * 3, 'COST': [-0.00074] * 3})
        assert step_validate.held_tickers(holdings) == {'VT'}


class TestNoCoverageRegression:
    def test_all_nan_wipe_is_caught(self):
        previous = _prices({'ANET': [100.0] * 10})
        wiped = _prices({'ANET': None})
        violations = step_validate.check_no_coverage_regression(wiped, previous)
        assert len(violations) == 1
        assert '10 -> 0' in violations[0]

    def test_unchanged_coverage_passes(self):
        previous = _prices({'ANET': [100.0] * 10})
        current = _prices({'ANET': [100.0] * 10})
        assert step_validate.check_no_coverage_regression(current, previous) == []

    def test_missing_previous_data_skips_check(self):
        current = _prices({'ANET': None})
        assert step_validate.check_no_coverage_regression(current, None) == []

    def test_extra_trailing_day_in_previous_is_not_a_regression(self):
        # A mid-session run ends at the last completed session, one calendar
        # day before the committed data — that must not count as a wipe.
        previous = _prices({'ANET': [100.0] * 10})
        current = _prices({'ANET': [100.0] * 10}).iloc[:-1]
        assert step_validate.check_no_coverage_regression(current, previous) == []

    def test_wipe_is_still_caught_on_the_shared_range(self):
        previous = _prices({'ANET': [100.0] * 10})
        wiped = _prices({'ANET': None}).iloc[:-1]
        violations = step_validate.check_no_coverage_regression(wiped, previous)
        assert len(violations) == 1
        assert '9 -> 0' in violations[0]


class TestDelistedNotHeld:
    def test_held_delisted_ticker_fails(self):
        violations = step_validate.check_delisted_not_held({'ANET', 'VT'}, {'ANET'})
        assert violations == ['ANET: held but listed in delisted_tickers.csv']

    def test_disjoint_sets_pass(self):
        assert step_validate.check_delisted_not_held({'VT'}, {'ANET'}) == []


class TestSeamContinuity:
    def _inputs(self, pipeline_value, realtime_price):
        market_value = pd.Series([100.0, pipeline_value])
        holdings_details = {'ANET': {'shares': '10'}}
        latest_prices = {'ANET': realtime_price}
        return market_value, holdings_details, latest_prices

    def test_small_gap_passes(self):
        market_value, holdings_details, latest_prices = self._inputs(1000.0, 100.5)
        assert (
            step_validate.check_seam_continuity(market_value, holdings_details, latest_prices, 0.10)
            == []
        )

    def test_large_gap_fails(self):
        # 45% gap — the ANET incident's symptom
        market_value, holdings_details, latest_prices = self._inputs(1000.0, 145.0)
        violations = step_validate.check_seam_continuity(
            market_value, holdings_details, latest_prices, 0.10
        )
        assert len(violations) == 1
        assert 'seam gap' in violations[0]

    def test_missing_realtime_price_fails(self):
        market_value = pd.Series([1000.0])
        holdings_details = {'ANET': {'shares': '10'}}
        violations = step_validate.check_seam_continuity(market_value, holdings_details, {}, 0.10)
        assert len(violations) == 1
        assert 'missing' in violations[0]


def test_main_passes_on_current_repo_data():
    """Smoke test against the real committed artifacts: the repaired data
    must satisfy every invariant."""
    assert step_validate.main([]) == 0


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-q']))


class TestTailFreshness:
    """2026-09-22 incident: a delayed run fetched equity bars that stopped at
    Friday while the index bars in the same response already had Monday —
    every existing check passed and the stale data was committed."""

    def _frame(self, held_last_by_ticker, bench_last='2026-09-21'):
        index = pd.date_range('2026-09-14', '2026-09-21', freq='D')
        days = index.strftime('%Y-%m-%d')
        frame = pd.DataFrame(index=index)
        for ticker, last in held_last_by_ticker.items():
            frame[ticker] = [100.0 if d <= last else float('nan') for d in days]
        frame['^GSPC'] = [5000.0 if d <= bench_last else float('nan') for d in days]
        return frame

    def test_fleet_wide_lag_fails(self):
        frame = self._frame({t: '2026-09-18' for t in ('VT', 'ANET', 'GOOG', 'PDD')})
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        violations = step_validate.check_tail_freshness(frame, held)
        assert len(violations) == 1
        assert '4 of 4' in violations[0]
        assert '2026-09-21' in violations[0]

    def test_single_lagging_ticker_passes(self):
        frame = self._frame(
            {'VT': '2026-09-21', 'ANET': '2026-09-21', 'GOOG': '2026-09-21', 'PDD': '2026-09-18'}
        )
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        assert step_validate.check_tail_freshness(frame, held) == []

    def test_half_lagging_passes(self):
        # Exactly half is not a fleet-wide signal (could be coincident halts).
        frame = self._frame(
            {'VT': '2026-09-21', 'ANET': '2026-09-21', 'GOOG': '2026-09-18', 'PDD': '2026-09-18'}
        )
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        assert step_validate.check_tail_freshness(frame, held) == []

    def test_single_held_ticker_never_fails(self):
        # A one-position portfolio has no fleet; a halt must not block runs.
        frame = self._frame({'VT': '2026-09-18'})
        assert step_validate.check_tail_freshness(frame, frozenset({'VT'})) == []

    def test_missing_benchmark_column_skips_check(self):
        frame = self._frame({'VT': '2026-09-18'}).drop(columns='^GSPC')
        held = frozenset({'VT', 'ANET'})
        assert step_validate.check_tail_freshness(frame, held) == []

    def test_ticker_without_column_is_left_to_coverage_check(self):
        frame = self._frame({'VT': '2026-09-18'})
        held = frozenset({'VT', 'ANET', 'GOOG'})
        violations = step_validate.check_tail_freshness(frame, held)
        assert violations == []


class TestTailFlatline:
    """2026-10-02 incident: a delayed Friday-night run forward-filled the
    equity tail — the 2026-10-02 rows were bit-identical to 2026-10-01 while
    the benchmarks had real Friday values. The date-based freshness check
    passed (dates reached the benchmark tail) and the flat-lined data was
    committed; Monday's live P&L then diffed against Thursday."""

    def _frame(self, columns_by_ticker):
        days = len(next(iter(columns_by_ticker.values())))
        index = pd.date_range('2026-09-30', periods=days, freq='D')
        return pd.DataFrame(columns_by_ticker, index=index)

    def test_fleet_wide_flatline_fails(self):
        frame = self._frame(
            {
                'VT': [157.85, 157.80, 157.80],
                'ANET': [203.59, 204.49, 204.49],
                'GOOG': [340.74, 334.93, 334.93],
                'PDD': [77.94, 76.50, 76.50],
                '^GSPC': [7651.54, 7666.45, 7722.72],
            }
        )
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        violations = step_validate.check_tail_freshness(frame, held)
        assert len(violations) == 1
        assert '4 of 4' in violations[0]
        assert 'forward-fill' in violations[0]

    def test_single_flatlined_ticker_passes(self):
        # One unchanged close is a legitimate coincidence, not a fleet signal.
        frame = self._frame(
            {
                'VT': [157.85, 157.80, 157.80],
                'ANET': [203.59, 204.49, 207.35],
                'GOOG': [340.74, 334.93, 340.35],
                'PDD': [77.94, 76.50, 75.38],
                '^GSPC': [7651.54, 7666.45, 7722.72],
            }
        )
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        assert step_validate.check_tail_freshness(frame, held) == []

    def test_flatline_with_static_benchmark_passes(self):
        # Benchmarks also unchanged: no proof a real session happened (e.g. a
        # holiday), so identical closes cannot be called a forward-fill.
        frame = self._frame(
            {
                'VT': [157.85, 157.80, 157.80],
                'ANET': [203.59, 204.49, 204.49],
                'GOOG': [340.74, 334.93, 334.93],
                'PDD': [77.94, 76.50, 76.50],
                '^GSPC': [7651.54, 7666.45, 7666.45],
            }
        )
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        assert step_validate.check_tail_freshness(frame, held) == []

    def test_stale_dated_flat_ticker_is_left_to_date_check(self):
        # A ticker whose tail predates the benchmark tail belongs to the
        # date-lag branch; the flatline branch must not double-report it.
        frame = self._frame(
            {
                'VT': [157.85, 157.80, float('nan')],
                'ANET': [203.59, 204.49, 207.35],
                'GOOG': [340.74, 334.93, 340.35],
                'PDD': [77.94, 76.50, 75.38],
                '^GSPC': [7651.54, 7666.45, 7722.72],
            }
        )
        held = frozenset({'VT', 'ANET', 'GOOG', 'PDD'})
        assert step_validate.check_tail_freshness(frame, held) == []


class TestNoRawCoverageRegression:
    def _series(self, n_days, start='2020-06-25', flat=False):
        dates = pd.date_range(start, periods=n_days, freq='D').strftime('%Y-%m-%d')
        return {d: (55.0 if flat else 50.0 + i * 0.1) for i, d in enumerate(dates)}

    def test_catches_collapse_to_single_bar(self):
        prev = {'CBZ': self._series(1596), 'VT': self._series(1600)}
        curr = {'CBZ': {'2026-10-30': 54.98}, 'VT': self._series(1600)}
        violations = step_validate.check_no_raw_coverage_regression(curr, prev)
        assert len(violations) == 1
        assert 'CBZ' in violations[0]
        assert '1596 -> 1' in violations[0]

    def test_catches_partial_decay_and_purge(self):
        prev = {'ROKU': self._series(1601), 'WBD': self._series(1578)}
        curr = {'ROKU': self._series(80, start='2026-07-17'), 'VT': self._series(1600)}
        violations = step_validate.check_no_raw_coverage_regression(curr, prev)
        assert len(violations) == 2
        assert any('ROKU' in v and '1601 -> 80' in v for v in violations)
        assert any('WBD' in v and '1578 -> 0' in v for v in violations)

    def test_catches_unique_price_flatline(self):
        prev = {'CBZ': self._series(100)}
        curr = {'CBZ': self._series(100, flat=True)}
        violations = step_validate.check_no_raw_coverage_regression(curr, prev)
        assert len(violations) == 1
        assert 'unique prices collapsed' in violations[0]

    def test_allows_repair_of_previously_flatlined_series(self):
        # Repairing CTRA/GTLS from 2205 constant values -> 1474 real trading closes must pass
        prev = {'CTRA': self._series(2205, flat=True)}
        curr = {'CTRA': self._series(1474, flat=False)}
        assert step_validate.check_no_raw_coverage_regression(curr, prev) == []

    def test_allows_mid_session_trim_and_missing_previous(self):
        prev = {'VT': self._series(20)}
        curr = {'VT': self._series(19)}
        assert step_validate.check_no_raw_coverage_regression(curr, prev) == []
        assert step_validate.check_no_raw_coverage_regression(curr, None) == []
