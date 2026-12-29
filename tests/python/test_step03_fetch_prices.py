"""Regression tests for scripts/twrr/step03_fetch_prices.py.

Bug fixed 2026-09: yfinance batch downloads can return a ticker column that
exists but is entirely NaN (transient upstream gap / rate limit). The old
check (`series is None or series.empty`) treated that as a success, so no
fallback was attempted and the pipeline wrote an all-NaN price column —
wiping the ticker's entire history in one run (ANET, 2026-09-02), which
step 04 then silently valued at $0 via fillna(0.0).
"""

import importlib.util
import logging
import sys
import warnings
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TWRR_DIR = PROJECT_ROOT / 'scripts' / 'twrr'


def _load_step03():
    """Load step03 by file path, like test_twrr_acceptance.py does, so the
    bare `from utils import ...` inside the module resolves to twrr/utils.py
    regardless of sys.modules pollution from other tests."""
    utils_spec = importlib.util.spec_from_file_location(
        'twrr_step03_test_utils', TWRR_DIR / 'utils.py'
    )
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)

    spec = importlib.util.spec_from_file_location(
        'twrr_step03_under_test', TWRR_DIR / 'step03_fetch_prices.py'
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


step03 = _load_step03()

DATE_INDEX = pd.date_range('2024-01-01', periods=3, freq='D')


def _batch_frame(columns_by_ticker):
    """Build the MultiIndex frame yfinance returns with group_by='column'.
    columns_by_ticker: {ticker: list-of-values-or-None-for-all-NaN}."""
    tickers = list(columns_by_ticker)
    fields = ['Adj Close', 'Close']
    cols = pd.MultiIndex.from_product([fields, tickers], names=['Price', 'Ticker'])
    frame = pd.DataFrame(index=DATE_INDEX, columns=cols, dtype='float64')
    for ticker, values in columns_by_ticker.items():
        if values is None:
            continue  # leave the column all-NaN, the flaky-fetch shape
        frame[('Adj Close', ticker)] = values
        frame[('Close', ticker)] = values
    return frame


def test_all_nan_batch_column_counts_as_failure():
    """An all-NaN column for a ticker must land in failures so
    attempt_fallbacks() gets a chance to rescue it."""
    frame = _batch_frame({'ANET': None, 'VT': [100.0, 101.0, 102.0]})

    with (
        patch.object(step03.yf, 'download', return_value=frame),
        patch.object(step03, 'fetch_vanguard_dividends', return_value=[]),
    ):
        combined, successes, failures = step03.fetch_yfinance_prices(['ANET', 'VT'], DATE_INDEX)

    assert 'ANET' in failures
    assert 'ANET' not in successes
    assert 'VT' in successes
    # The wiped column must not reach the combined frame at all.
    assert 'ANET' not in combined.columns
    assert combined['VT'].tolist() == [100.0, 101.0, 102.0]


def test_populated_column_still_counts_as_success():
    """Normal case: real prices are kept and not sent to fallbacks."""
    frame = _batch_frame({'ANET': [50.0, 51.0, 52.0]})

    with patch.object(step03.yf, 'download', return_value=frame):
        combined, successes, failures = step03.fetch_yfinance_prices(['ANET'], DATE_INDEX)

    assert failures == []
    assert successes == ['ANET']
    assert combined['ANET'].tolist() == [50.0, 51.0, 52.0]


# --- Stale-tail refetch and completed-session date range ---
# 2026-09-22 incident: a delayed run hit Yahoo while its equity daily bars
# still stopped at Friday, though the index bars in the same response already
# had Monday. The batch counted the stale series as successes, and the
# forward-fill flat-lined real trading days with no error.

from datetime import date, datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

STALE_INDEX = pd.date_range('2026-09-14', '2026-09-22', freq='D')


def _stale_tail_frame(held_last='2026-09-18', bench_last='2026-09-22', tickers=('VT', 'ANET')):
    """Equities stop at held_last; the benchmark index runs to bench_last."""
    frame = pd.DataFrame(index=STALE_INDEX)
    for ticker in tickers:
        frame[ticker] = [
            100.0 if d <= held_last else float('nan') for d in STALE_INDEX.strftime('%Y-%m-%d')
        ]
    frame['^GSPC'] = [
        5000.0 if d <= bench_last else float('nan') for d in STALE_INDEX.strftime('%Y-%m-%d')
    ]
    return frame


def test_stale_tail_is_refetched_and_merged():
    frame = _stale_tail_frame()
    fresh = pd.Series(101.0, index=STALE_INDEX)
    fresh.loc[:'2026-09-18'] = float('nan')
    fresh.loc['2026-09-19':'2026-09-22'] = [100.5, 100.5, 101.0, 101.0]
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={'VT': fresh}) as mock_fallbacks,
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}),
    ):
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    # The return is the post-backstop laggards: VT was rescued, ANET was not.
    assert stale == ['ANET']
    mock_fallbacks.assert_called_once()
    assert updated['VT'].loc['2026-09-22'] == 101.0
    # ANET was not in the refetch result and stays stale.
    assert pd.isna(updated['ANET'].loc['2026-09-22'])


def test_stale_tail_refetch_without_improvement_keeps_original():
    frame = _stale_tail_frame()
    still_stale = pd.Series(100.0, index=STALE_INDEX)
    still_stale.loc['2026-09-19':] = float('nan')
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={'VT': still_stale}),
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}),
    ):
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    assert stale == ['VT']
    assert updated['VT'].dropna().index.max() == pd.Timestamp('2026-09-18')


def test_stale_tail_refetch_reports_unrefreshed_tickers(capsys):
    # 2026-10-06 incident: the refetch no-op'd for every laggard (Yahoo kept
    # serving stale bars) with zero log lines; only step_validate caught the
    # resulting flat-line. A no-op refetch must announce itself.
    frame = _stale_tail_frame()
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}),
    ):
        step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    out = capsys.readouterr().out
    assert 'could not refresh 2 of 2' in out
    assert 'VT' in out and 'ANET' in out
    assert '2026-09-22' in out


def test_polygon_backstop_merges_when_yfinance_refetch_fails():
    # 2026-10-07/08 failures: delayed runs landed in Yahoo's evening rollover
    # window, the whole equity fleet was missing the last completed session,
    # and the yfinance refetch no-opped. The Polygon grouped-daily backstop
    # must rescue the tails.
    frame = _stale_tail_frame()
    polygon_fresh = pd.Series(float('nan'), index=STALE_INDEX)
    polygon_fresh.loc['2026-09-21':'2026-09-22'] = [160.11, 160.70]
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(
            step03,
            'fetch_polygon_daily_closes',
            return_value={'VT': polygon_fresh, 'ANET': polygon_fresh},
        ) as mock_polygon,
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}) as mock_alpaca,
    ):
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    # Both tails were rescued by the Polygon layer, so nothing is still stale
    # and the Alpaca layer is never reached.
    assert stale == []
    mock_polygon.assert_called_once()
    mock_alpaca.assert_not_called()
    # Only the dates actually requested: weekdays between the stale tail and
    # the benchmark tail.
    requested_dates = mock_polygon.call_args[0][1]
    assert requested_dates == [pd.Timestamp('2026-09-21'), pd.Timestamp('2026-09-22')]
    assert updated['VT'].loc['2026-09-22'] == 160.70
    assert updated['ANET'].loc['2026-09-22'] == 160.70


def _polygon_response(results, next_url=None):
    resp = MagicMock()
    resp.json.return_value = {'results': results, 'next_url': next_url}
    return resp


def test_fetch_polygon_daily_closes_maps_and_filters():
    index = pd.date_range('2026-10-06', '2026-10-08', freq='D')
    resp = _polygon_response(
        [
            {'T': 'VT', 'c': 160.70},
            {'T': 'BRK.B', 'c': 490.12},  # Polygon spelling of our BRKB
            {'T': 'UNWANTED', 'c': 12.34},
            {'T': 'ZERO', 'c': 0},
        ]
    )
    with (
        patch.dict('os.environ', {'POLYGON_KEY': 'key'}, clear=True),
        patch.object(step03.requests, 'get', return_value=resp) as mock_get,
    ):
        retrieved = step03.fetch_polygon_daily_closes(
            ['VT', 'BRKB', 'ANET'], [pd.Timestamp('2026-10-08')], index
        )

    assert mock_get.call_args[0][0].endswith('/2026-10-08')
    assert set(retrieved) == {'VT', 'BRKB'}
    assert retrieved['VT'].loc['2026-10-08'] == 160.70
    assert retrieved['BRKB'].loc['2026-10-08'] == 490.12
    assert pd.isna(retrieved['VT'].loc['2026-10-06'])


def test_fetch_polygon_daily_closes_accumulates_dates():
    responses = [
        _polygon_response([{'T': 'VT', 'c': 160.11}]),
        _polygon_response([{'T': 'VT', 'c': 160.70}]),
    ]
    index = pd.date_range('2026-10-05', '2026-10-06', freq='D')
    with (
        patch.dict('os.environ', {'POLYGON_KEY': 'key'}, clear=True),
        patch.object(step03.requests, 'get', side_effect=responses),
    ):
        retrieved = step03.fetch_polygon_daily_closes(
            ['VT'], [pd.Timestamp('2026-10-05'), pd.Timestamp('2026-10-06')], index
        )

    assert retrieved['VT'].dropna().to_dict() == {
        pd.Timestamp('2026-10-05'): 160.11,
        pd.Timestamp('2026-10-06'): 160.70,
    }


def test_fetch_polygon_daily_closes_paginates_with_authenticated_headers():
    next_url = 'https://api.polygon.io/v2/aggs/grouped/page-2?cursor=abc'
    responses = [
        _polygon_response([{'T': 'VT', 'c': 160.70}], next_url=next_url),
        _polygon_response([{'T': 'ANET', 'c': 50.25}]),
    ]
    with (
        patch.dict('os.environ', {'POLYGON_KEY': 'key'}, clear=True),
        patch.object(step03.requests, 'get', side_effect=responses) as mock_get,
    ):
        retrieved = step03.fetch_polygon_daily_closes(
            ['VT', 'ANET'], [pd.Timestamp('2026-10-08')], DATE_INDEX
        )

    assert mock_get.call_count == 2
    assert mock_get.call_args_list[1][0][0] == next_url
    assert mock_get.call_args_list[1][1]['params'] is None
    assert mock_get.call_args_list[1][1]['headers']['Authorization'] == 'Bearer key'
    assert set(retrieved) == {'VT', 'ANET'}


def test_fetch_polygon_daily_closes_rejects_untrusted_pagination(caplog):
    resp = _polygon_response([], next_url='https://example.com/steal-credentials')
    with (
        patch.dict('os.environ', {'POLYGON_KEY': 'key'}, clear=True),
        patch.object(step03.requests, 'get', return_value=resp) as mock_get,
        caplog.at_level(logging.WARNING),
    ):
        retrieved = step03.fetch_polygon_daily_closes(
            ['VT'], [pd.Timestamp('2026-10-08')], DATE_INDEX
        )

    assert retrieved == {}
    assert mock_get.call_count == 1
    assert 'untrusted pagination URL' in caplog.text


def test_fetch_polygon_daily_closes_without_key_skips():
    with patch.dict('os.environ', {}, clear=True):
        assert (
            step03.fetch_polygon_daily_closes(['VT'], [pd.Timestamp('2026-10-08')], DATE_INDEX)
            == {}
        )


def test_fetch_polygon_daily_closes_api_failure_returns_empty(caplog):
    with (
        patch.dict('os.environ', {'POLYGON_KEY': 'key'}, clear=True),
        patch.object(step03.requests, 'get', side_effect=RuntimeError('boom key')),
        caplog.at_level(logging.WARNING),
    ):
        retrieved = step03.fetch_polygon_daily_closes(
            ['VT'], [pd.Timestamp('2026-10-08')], DATE_INDEX
        )

    assert retrieved == {}
    assert 'Polygon grouped daily failed for 2026-10-08' in caplog.text
    assert 'boom key' not in caplog.text


# --- Alpaca stale-tail backstop ---
# 2026-10-13: a congestion-delayed run landed at 20:15 ET, inside Yahoo's
# daily-bar rollover window; all four Yahoo retries exhausted by 21:04 ET
# (bars settle ~22:00) and the Polygon free plan refused same-day grouped
# daily ("today's data before end of day"), so the gate's flat-line check
# failed the run. Alpaca serves the completed session's daily bar from the
# 16:00 ET close on, decoupling the tail from Yahoo's clock.


def _alpaca_bar(session_date, close):
    return {'t': f'{session_date}T04:00:00Z', 'c': close}


def _alpaca_response(bars_by_symbol, next_page_token=None):
    resp = MagicMock()
    resp.json.return_value = {'bars': bars_by_symbol, 'next_page_token': next_page_token}
    return resp


ALPACA_ENV = {'ALPACA_API_KEY': 'alpaca-key', 'ALPACA_API_SECRET': 'alpaca-secret'}


def test_alpaca_backstop_merges_when_yahoo_and_polygon_fail():
    frame = _stale_tail_frame()
    alpaca_fresh = pd.Series(float('nan'), index=STALE_INDEX)
    alpaca_fresh.loc['2026-09-21':'2026-09-22'] = [160.11, 160.70]
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(
            step03,
            'fetch_alpaca_daily_closes',
            return_value={'VT': alpaca_fresh, 'ANET': alpaca_fresh},
        ) as mock_alpaca,
    ):
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    assert stale == []
    mock_alpaca.assert_called_once()
    # Only the dates actually missing: weekdays between the stale tail and
    # the benchmark tail.
    requested_dates = mock_alpaca.call_args[0][1]
    assert requested_dates == [pd.Timestamp('2026-09-21'), pd.Timestamp('2026-09-22')]
    assert updated['VT'].loc['2026-09-22'] == 160.70
    assert updated['ANET'].loc['2026-09-22'] == 160.70


def test_alpaca_backstop_replaces_same_date_forward_filled_closes():
    # 2026-11-03 run #335: Yahoo stamped the benchmark tail date on all four
    # held equities but repeated each prior close. Date-only stale-tail
    # recovery saw no lag, and the validation gate rejected the flat-line.
    index = pd.date_range('2026-11-02', '2026-11-03', freq='D')
    frame = pd.DataFrame(
        {'VT': [100.0, 100.0], 'ANET': [50.0, 50.0], '^GSPC': [5000.0, 5050.0]},
        index=index,
    )
    alpaca_fresh = pd.Series(float('nan'), index=index)
    alpaca_fresh.loc['2026-11-03'] = 101.0
    with patch.object(
        step03,
        'fetch_alpaca_daily_closes',
        return_value={'VT': alpaca_fresh, 'ANET': alpaca_fresh},
    ) as mock_alpaca:
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], index, index[0], index[-1]
        )

    assert stale == []
    mock_alpaca.assert_called_once()
    assert mock_alpaca.call_args[0][1] == [pd.Timestamp('2026-11-03')]
    assert updated['VT'].loc['2026-11-03'] == 101.0
    assert updated['ANET'].loc['2026-11-03'] == 101.0


def test_same_date_flatline_backstop_ignores_non_fleet_signals():
    index = pd.date_range('2026-11-02', '2026-11-03', freq='D')
    one_coincidence = pd.DataFrame(
        {'VT': [100.0, 100.0], 'ANET': [50.0, 51.0], '^GSPC': [5000.0, 5050.0]},
        index=index,
    )
    static_benchmark = one_coincidence.copy()
    static_benchmark['ANET'] = [50.0, 50.0]
    static_benchmark['^GSPC'] = 5000.0
    for frame in (one_coincidence, static_benchmark):
        with patch.object(step03, 'fetch_alpaca_daily_closes') as mock_alpaca:
            _, stale = step03.refresh_stale_tails(
                frame.copy(), ['VT', 'ANET'], index, index[0], index[-1]
            )
        assert stale == []
        mock_alpaca.assert_not_called()


def test_unresolved_same_date_flatlines_are_returned_for_retry():
    index = pd.date_range('2026-11-02', '2026-11-03', freq='D')
    frame = pd.DataFrame(
        {'VT': [100.0, 100.0], 'ANET': [50.0, 50.0], '^GSPC': [5000.0, 5050.0]},
        index=index,
    )
    with patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}):
        _, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], index, index[0], index[-1]
        )
    assert stale == ['ANET', 'VT']


def test_fetch_alpaca_daily_closes_maps_and_filters():
    index = pd.date_range('2026-10-06', '2026-10-08', freq='D')
    resp = _alpaca_response(
        {
            'VT': [
                _alpaca_bar('2026-10-08', 160.70),
                _alpaca_bar('2026-10-07', 159.90),  # not a requested date
            ],
            'BRK.B': [_alpaca_bar('2026-10-08', 490.12)],  # Alpaca spelling of our BRKB
            'UNWANTED': [_alpaca_bar('2026-10-08', 12.34)],
            'ZERO': [_alpaca_bar('2026-10-08', 0)],
        }
    )
    with (
        patch.dict('os.environ', ALPACA_ENV, clear=True),
        patch.object(step03.requests, 'get', return_value=resp) as mock_get,
    ):
        retrieved = step03.fetch_alpaca_daily_closes(
            ['VT', 'BRKB', 'ANET'], [pd.Timestamp('2026-10-08')], index
        )

    assert set(retrieved) == {'VT', 'BRKB'}
    assert retrieved['VT'].dropna().to_dict() == {pd.Timestamp('2026-10-08'): 160.70}
    assert retrieved['BRKB'].loc['2026-10-08'] == 490.12
    # Credentials travel in headers, never in the request params.
    _, kwargs = mock_get.call_args
    assert kwargs['headers']['APCA-API-KEY-ID'] == 'alpaca-key'
    assert kwargs['headers']['APCA-API-SECRET-KEY'] == 'alpaca-secret'
    assert 'alpaca-key' not in str(kwargs['params'])
    assert 'alpaca-secret' not in str(kwargs['params'])


def test_fetch_alpaca_daily_closes_paginates():
    index = pd.date_range('2026-10-07', '2026-10-08', freq='D')
    page1 = _alpaca_response({'VT': [_alpaca_bar('2026-10-07', 160.11)]}, next_page_token='p2')
    page2 = _alpaca_response({'VT': [_alpaca_bar('2026-10-08', 160.70)]})
    with (
        patch.dict('os.environ', ALPACA_ENV, clear=True),
        patch.object(step03.requests, 'get', side_effect=[page1, page2]) as mock_get,
    ):
        retrieved = step03.fetch_alpaca_daily_closes(
            ['VT'], [pd.Timestamp('2026-10-07'), pd.Timestamp('2026-10-08')], index
        )

    assert mock_get.call_count == 2
    assert retrieved['VT'].dropna().to_dict() == {
        pd.Timestamp('2026-10-07'): 160.11,
        pd.Timestamp('2026-10-08'): 160.70,
    }


def test_fetch_alpaca_daily_closes_without_credentials_skips():
    with patch.dict('os.environ', {}, clear=True):
        assert (
            step03.fetch_alpaca_daily_closes(['VT'], [pd.Timestamp('2026-10-08')], DATE_INDEX) == {}
        )


def test_fetch_alpaca_daily_closes_api_failure_returns_empty(caplog):
    with (
        patch.dict('os.environ', ALPACA_ENV, clear=True),
        patch.object(
            step03.requests, 'get', side_effect=RuntimeError('boom alpaca-key alpaca-secret')
        ),
        caplog.at_level(logging.WARNING),
    ):
        retrieved = step03.fetch_alpaca_daily_closes(
            ['VT'], [pd.Timestamp('2026-10-08')], DATE_INDEX
        )

    assert retrieved == {}
    assert 'Alpaca stale-tail backstop unavailable' in caplog.text
    # Credentials must be scrubbed from the logged error.
    assert 'alpaca-key' not in caplog.text
    assert 'alpaca-secret' not in caplog.text


def test_long_stopped_ticker_is_not_refetched():
    # A series that stopped weeks ago is a halted/acquired ticker, not a lag.
    index = pd.date_range('2026-07-15', '2026-09-22', freq='D')
    frame = pd.DataFrame(index=index)
    frame['VT'] = [100.0 if d <= '2026-08-01' else float('nan') for d in index.strftime('%Y-%m-%d')]
    frame['^GSPC'] = 5000.0
    with patch.object(step03, 'attempt_fallbacks') as mock_fallbacks:
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT'], index, index[0], index[-1]
        )

    assert stale == []
    mock_fallbacks.assert_not_called()
    assert updated['VT'].dropna().index.max() == pd.Timestamp('2026-08-01')


def test_benchmark_tickers_are_not_refetch_candidates():
    # ^N225 lags ^GSPC (different holiday calendar) but must not be refetched.
    frame = _stale_tail_frame(tickers=('VT',))
    frame.loc['2026-09-19':, 'VT'] = 100.0  # VT current
    frame['^N225'] = frame['^GSPC'].where(STALE_INDEX <= '2026-09-18')
    with patch.object(step03, 'attempt_fallbacks') as mock_fallbacks:
        _, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', '^N225'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    assert stale == []
    mock_fallbacks.assert_not_called()


def test_no_benchmark_column_disables_refetch():
    frame = _stale_tail_frame().drop(columns='^GSPC')
    with patch.object(step03, 'attempt_fallbacks') as mock_fallbacks:
        _, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    assert stale == []
    mock_fallbacks.assert_not_called()


def _transactions_df():
    return pd.DataFrame({'trade_date': [pd.Timestamp('2020-06-25')]})


def test_attempt_fallbacks_warns_when_no_data(caplog):
    # An empty yfinance history and an empty stooq response were previously
    # silent; the fallback path must say when it produced nothing.
    import logging

    empty_history = pd.DataFrame()
    with (
        patch.object(step03.yf, 'Ticker') as mock_ticker,
        patch.object(step03, 'fetch_stooq_price', return_value=None),
        caplog.at_level(logging.WARNING),
    ):
        mock_ticker.return_value.history.return_value = empty_history
        retrieved = step03.attempt_fallbacks(['VT'], DATE_INDEX, DATE_INDEX[0], DATE_INDEX[-1])

    assert retrieved == {}
    assert 'no usable rows for VT' in caplog.text
    assert 'No fallback prices available for VT' in caplog.text


def test_date_range_excludes_today_while_session_is_forming():
    fake_now = datetime(2026, 9, 22, 10, 0, tzinfo=ZoneInfo('US/Eastern'))
    with patch.object(step03, 'datetime') as mock_datetime:
        mock_datetime.now.return_value = fake_now
        date_index = step03.determine_date_range(_transactions_df())
    assert date_index[-1].date() == date(2026, 9, 21)


def test_date_range_includes_today_after_close():
    fake_now = datetime(2026, 9, 22, 17, 15, tzinfo=ZoneInfo('US/Eastern'))
    with patch.object(step03, 'datetime') as mock_datetime:
        mock_datetime.now.return_value = fake_now
        date_index = step03.determine_date_range(_transactions_df())
    assert date_index[-1].date() == date(2026, 9, 22)


# --- Yahoo evening rollover window retry ---
# 2026-10-07/08: runs delayed to 20:58/21:12 ET found the whole equity fleet
# one session stale (Yahoo's daily-bar rollover) and failed validation two
# nights running; a 21:57 ET run was clean. The pipeline must poll through
# the window instead of flat-lining or failing.


def _fleet_frame(equity_tail, bench_last='2026-09-22', n_equities=8):
    tickers = tuple(f'T{i}' for i in range(n_equities))
    return _stale_tail_frame(held_last=equity_tail, bench_last=bench_last, tickers=tickers)


def _run_main(fetch_results, now_et, alpaca_result=None):
    transactions = pd.DataFrame(
        {
            'trade_date': [pd.Timestamp('2020-06-25')] * 8,
            'security': [f'T{i}' for i in range(8)],
        }
    )
    with (
        patch.object(step03, 'read_transactions', return_value=transactions),
        patch.object(step03, 'fetch_yfinance_prices', side_effect=fetch_results) as mock_fetch,
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value=alpaca_result or {}),
        patch.object(step03, 'load_overrides', return_value=pd.DataFrame()),
        patch.object(step03, 'load_existing_raw_prices', return_value=pd.DataFrame()),
        patch.object(step03, 'write_raw_json_prices'),
        patch.object(step03, 'write_prices'),
        patch.object(step03, 'append_changelog_entry'),
        patch.object(step03, 'time') as mock_time,
        patch.object(step03, 'datetime') as mock_datetime,
    ):
        mock_datetime.now.return_value = now_et
        step03.main()
    return mock_fetch, mock_time


def test_rollover_window_retries_until_fresh():
    stale = (_fleet_frame('2026-09-18'), [f'T{i}' for i in range(8)], [])
    fresh = (_fleet_frame('2026-09-22'), [f'T{i}' for i in range(8)], [])
    now = datetime(2026, 9, 22, 21, 0, tzinfo=ZoneInfo('US/Eastern'))

    mock_fetch, mock_time = _run_main([stale, stale, fresh], now)

    assert mock_fetch.call_count == 3
    assert mock_time.sleep.call_count == 2
    mock_time.sleep.assert_called_with(step03.ROLLOVER_RETRY_SLEEP_SECONDS)


def test_rollover_window_gives_up_after_max_attempts():
    stale = (_fleet_frame('2026-09-18'), [f'T{i}' for i in range(8)], [])
    now = datetime(2026, 9, 22, 21, 0, tzinfo=ZoneInfo('US/Eastern'))

    mock_fetch, mock_time = _run_main([stale] * (step03.ROLLOVER_MAX_ATTEMPTS + 1), now)

    assert mock_fetch.call_count == step03.ROLLOVER_MAX_ATTEMPTS
    assert mock_time.sleep.call_count == step03.ROLLOVER_MAX_ATTEMPTS - 1


def test_no_retry_outside_rollover_window():
    # 17:15 ET (the scheduled slot): a stale fleet is real staleness, not the
    # rollover window — fail fast and let the gate block the commit.
    stale = (_fleet_frame('2026-09-18'), [f'T{i}' for i in range(8)], [])
    now = datetime(2026, 9, 22, 17, 15, tzinfo=ZoneInfo('US/Eastern'))

    mock_fetch, mock_time = _run_main([stale], now)

    assert mock_fetch.call_count == 1
    mock_time.sleep.assert_not_called()


def test_no_retry_when_fleet_is_fresh():
    fresh = (_fleet_frame('2026-09-22'), [f'T{i}' for i in range(8)], [])
    now = datetime(2026, 9, 22, 21, 0, tzinfo=ZoneInfo('US/Eastern'))

    mock_fetch, mock_time = _run_main([fresh], now)

    assert mock_fetch.call_count == 1
    mock_time.sleep.assert_not_called()


def test_no_retry_when_backstop_rescues_fleet():
    # refresh_stale_tails returns the post-backstop laggards, so a fleet
    # rescued by Alpaca inside the rollover window must not keep polling
    # Yahoo for another 45 minutes.
    fresh_tail = pd.Series(float('nan'), index=STALE_INDEX)
    fresh_tail.loc['2026-09-22'] = 101.0
    alpaca_result = {f'T{i}': fresh_tail.copy() for i in range(8)}
    stale = (_fleet_frame('2026-09-18'), [f'T{i}' for i in range(8)], [])
    now = datetime(2026, 9, 22, 21, 0, tzinfo=ZoneInfo('US/Eastern'))

    mock_fetch, mock_time = _run_main([stale], now, alpaca_result=alpaca_result)

    assert mock_fetch.call_count == 1
    mock_time.sleep.assert_not_called()


# --- Run #340: both stale-tail providers failed inside the rollover window ---


def test_polygon_backstop_uses_version_independent_rest_api():
    index = pd.date_range('2026-11-04', '2026-11-05', freq='D')
    resp = MagicMock()
    resp.json.return_value = {
        'results': [
            {'T': 'VT', 'c': 160.70},
            {'T': 'BRK.B', 'c': 490.12},
            {'T': 'UNWANTED', 'c': 12.34},
            {'T': 'ZERO', 'c': 0},
        ]
    }
    with (
        patch.dict('os.environ', {'POLYGON_KEY': 'polygon-secret'}, clear=True),
        patch.object(step03.requests, 'get', return_value=resp) as mock_get,
    ):
        retrieved = step03.fetch_polygon_daily_closes(
            ['VT', 'BRKB', 'ANET'], [pd.Timestamp('2026-11-05')], index
        )

    assert set(retrieved) == {'VT', 'BRKB'}
    assert retrieved['VT'].loc['2026-11-05'] == 160.70
    assert retrieved['BRKB'].loc['2026-11-05'] == 490.12
    _, kwargs = mock_get.call_args
    assert kwargs['headers']['Authorization'] == 'Bearer polygon-secret'
    assert kwargs['params'] == {'adjusted': 'true', 'include_otc': 'false'}
    assert 'polygon-secret' not in str(kwargs['params'])


def test_alpaca_snapshot_backstop_selects_only_the_requested_session():
    index = pd.date_range('2026-11-04', '2026-11-05', freq='D')
    resp = MagicMock()
    resp.json.return_value = {
        'VT': {
            'dailyBar': _alpaca_bar('2026-11-06', 999.0),  # forming overnight bar
            'prevDailyBar': _alpaca_bar('2026-11-05', 160.70),
        },
        'BRK.B': {
            'dailyBar': _alpaca_bar('2026-11-05', 490.12),
            'prevDailyBar': _alpaca_bar('2026-11-04', 489.00),
        },
        'ZERO': {'dailyBar': _alpaca_bar('2026-11-05', 0)},
    }
    with (
        patch.dict('os.environ', ALPACA_ENV, clear=True),
        patch.object(step03.requests, 'get', return_value=resp) as mock_get,
    ):
        retrieved = step03.fetch_alpaca_snapshot_closes(
            ['VT', 'BRKB', 'ANET'], [pd.Timestamp('2026-11-05')], index
        )

    assert set(retrieved) == {'VT', 'BRKB'}
    assert retrieved['VT'].loc['2026-11-05'] == 160.70
    assert retrieved['BRKB'].loc['2026-11-05'] == 490.12
    assert mock_get.call_args[0][0] == step03.ALPACA_SNAPSHOTS_URL
    assert 'feed' not in mock_get.call_args[1]['params']


def test_alpaca_snapshot_backstop_chunks_symbol_requests():
    tickers = [f'T{i}' for i in range(step03.ALPACA_SNAPSHOT_BATCH_SIZE + 1)]
    with (
        patch.dict('os.environ', ALPACA_ENV, clear=True),
        patch.object(step03.requests, 'get', return_value=MagicMock()) as mock_get,
    ):
        step03.fetch_alpaca_snapshot_closes(tickers, [pd.Timestamp('2026-11-05')], DATE_INDEX)

    assert mock_get.call_count == 2
    for call in mock_get.call_args_list:
        assert len(call[1]['params']['symbols'].split(',')) <= step03.ALPACA_SNAPSHOT_BATCH_SIZE


def test_alpaca_snapshots_rescue_tail_when_bulk_bars_fail():
    frame = _stale_tail_frame()
    snapshot_fresh = pd.Series(float('nan'), index=STALE_INDEX)
    snapshot_fresh.loc['2026-09-22'] = 160.70
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}),
        patch.object(
            step03,
            'fetch_alpaca_snapshot_closes',
            return_value={'VT': snapshot_fresh, 'ANET': snapshot_fresh},
        ) as mock_snapshots,
    ):
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], STALE_INDEX, STALE_INDEX[0], STALE_INDEX[-1]
        )

    assert stale == []
    mock_snapshots.assert_called_once()
    assert updated['VT'].loc['2026-09-22'] == 160.70
    assert updated['ANET'].loc['2026-09-22'] == 160.70


def test_alpaca_snapshot_failed_chunk_preserves_other_recoveries(caplog):
    tickers = [f'T{i}' for i in range(step03.ALPACA_SNAPSHOT_BATCH_SIZE + 1)]
    last_ticker = sorted(tickers)[-1]
    resp = MagicMock()
    resp.json.return_value = {last_ticker: {'dailyBar': _alpaca_bar('2024-01-03', 101.0)}}
    with (
        patch.dict('os.environ', ALPACA_ENV, clear=True),
        patch.object(
            step03.requests,
            'get',
            side_effect=[RuntimeError('boom alpaca-key alpaca-secret'), resp],
        ),
        caplog.at_level(logging.WARNING),
    ):
        retrieved = step03.fetch_alpaca_snapshot_closes(
            tickers, [pd.Timestamp('2024-01-03')], DATE_INDEX
        )

    assert retrieved[last_ticker].loc['2024-01-03'] == 101.0
    assert len(retrieved) == 1
    assert 'alpaca-key' not in caplog.text
    assert 'alpaca-secret' not in caplog.text


def test_alpaca_snapshots_correct_same_date_flatlines_when_bulk_bars_fail():
    index = pd.date_range('2026-11-04', '2026-11-05', freq='D')
    frame = pd.DataFrame(
        {'VT': [100.0, 100.0], 'ANET': [50.0, 50.0], '^GSPC': [5000.0, 5050.0]},
        index=index,
    )
    snapshot_fresh = pd.Series(float('nan'), index=index)
    snapshot_fresh.loc['2026-11-05'] = 101.0
    with (
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={}),
        patch.object(
            step03,
            'fetch_alpaca_snapshot_closes',
            return_value={'VT': snapshot_fresh, 'ANET': snapshot_fresh},
        ) as mock_snapshots,
    ):
        updated, stale = step03.refresh_stale_tails(
            frame.copy(), ['VT', 'ANET'], index, index[0], index[-1]
        )

    assert stale == []
    mock_snapshots.assert_called_once()
    assert updated['VT'].loc['2026-11-05'] == 101.0
    assert updated['ANET'].loc['2026-11-05'] == 101.0


def test_rollover_retries_cover_the_full_window():
    stale = (_fleet_frame('2026-09-18'), [f'T{i}' for i in range(8)], [])
    fresh = (_fleet_frame('2026-09-22'), [f'T{i}' for i in range(8)], [])
    now = datetime(2026, 9, 22, 20, 0, tzinfo=ZoneInfo('US/Eastern'))

    mock_fetch, mock_time = _run_main([stale] * 14 + [fresh], now)

    assert mock_fetch.call_count == 15
    assert mock_time.sleep.call_count == 14


# --- Committed-history preservation & stooq NotImplementedError handling ---


def test_load_existing_raw_prices_handles_valid_missing_and_corrupt(tmp_path, caplog):
    index = pd.date_range('2026-10-05', '2026-10-08', freq='D')
    missing = tmp_path / 'missing.json'
    assert step03.load_existing_raw_prices(index, path=missing).empty

    corrupt = tmp_path / 'corrupt.json'
    corrupt.write_text('{not valid json', encoding='utf-8')
    with caplog.at_level(logging.WARNING):
        assert step03.load_existing_raw_prices(index, path=corrupt).empty
    assert 'Could not load existing raw prices' in caplog.text

    valid = tmp_path / 'historical_prices.json'
    valid.write_text(
        '{"cbz": {"2026-10-05": 54.5, "2026-10-06": 55.0}, "BAD": {}}',
        encoding='utf-8',
    )
    loaded = step03.load_existing_raw_prices(index, path=valid)
    assert list(loaded.columns) == ['CBZ']
    assert loaded.loc['2026-10-05', 'CBZ'] == 54.5
    assert loaded.loc['2026-10-06', 'CBZ'] == 55.0
    assert pd.isna(loaded.loc['2026-10-07', 'CBZ'])


def test_is_collapsed_history_distinguishes_wipes_from_normal_updates():
    idx = pd.date_range('2020-06-25', periods=1600, freq='D')
    prev_full = pd.Series([50.0 + i * 0.01 for i in range(1600)], index=idx)

    # 1596 -> 1 (CBZ/WBD pattern) and 1601 -> 80 (ROKU partial decay) and 1578 -> 0 (purge)
    collapsed_1 = pd.Series([float('nan')] * 1599 + [55.0], index=idx)
    collapsed_80 = pd.Series([float('nan')] * 1520 + [160.0] * 80, index=idx)
    purged = pd.Series(float('nan'), index=idx)
    assert step03._is_collapsed_history(collapsed_1, prev_full) is True
    assert step03._is_collapsed_history(collapsed_80, prev_full) is True
    assert step03._is_collapsed_history(purged, prev_full) is True

    # Normal growth and minor 2-day gap must not count as collapsed
    extended_idx = pd.date_range('2020-06-25', periods=1601, freq='D')
    healthy_next = pd.Series([50.0 + i * 0.01 for i in range(1601)], index=extended_idx)
    minor_gap = prev_full.copy()
    minor_gap.iloc[-2:] = float('nan')
    assert step03._is_collapsed_history(healthy_next, prev_full) is False
    assert step03._is_collapsed_history(minor_gap, prev_full) is False

    # Small (<10 pt) series protection & recovery from 1-row corruption
    small_prev = pd.Series([10.0] * 7, index=idx[:7])
    small_wiped = pd.Series([10.0], index=idx[:1])
    assert step03._is_collapsed_history(small_wiped, small_prev) is True

    prev_1_row = pd.Series([55.0], index=idx[-1:])
    assert step03._is_collapsed_history(prev_full, prev_1_row) is False


def test_preserve_existing_history_protects_missing_and_collapsed_tickers():
    idx = pd.date_range('2026-09-01', periods=20, freq='D')
    existing_raw = pd.DataFrame(
        {
            'CBZ': [50.0 + i for i in range(20)],
            'ROKU': [100.0 + i for i in range(20)],
            'CTRA': [32.0] * 20,  # stale constant in old raw JSON
            'VT': [150.0 + i for i in range(19)] + [float('nan')],
        },
        index=idx,
    )
    # Fresh frame: CBZ purged (missing), ROKU collapsed to 1 row, CTRA has authoritative override,
    # VT has all 20 fresh rows (or 19 fresh rows if today's bar lagged).
    fresh_df = pd.DataFrame(
        {
            'ROKU': [float('nan')] * 19 + [160.5],
            'CTRA': [25.0 + i for i in range(15)] + [float('nan')] * 5,
            'VT': [150.0 + i for i in range(20)],
        },
        index=idx,
    )

    updated, preserved = step03.preserve_existing_history(
        fresh_df,
        existing_raw,
        tickers=['CBZ', 'ROKU', 'CTRA', 'VT'],
        override_tickers=['CTRA'],
    )

    assert preserved == ['CBZ', 'ROKU']
    assert updated['CBZ'].equals(existing_raw['CBZ'])
    assert updated['ROKU'].equals(existing_raw['ROKU'])
    # Authoritative override wins over stale existing_raw for CTRA
    assert updated['CTRA'].equals(fresh_df['CTRA'])
    # Healthy fresh VT is untouched
    assert updated['VT'].equals(fresh_df['VT'])


def test_preserve_existing_history_batches_missing_columns_without_fragmentation_warning():
    idx = pd.date_range('2026-09-01', periods=3, freq='D')
    tickers = [f'T{i:03}' for i in range(120)]
    existing_raw = pd.DataFrame(
        {ticker: [float(i)] * len(idx) for i, ticker in enumerate(tickers)},
        index=idx,
    )
    fresh_df = pd.DataFrame(index=idx)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always', pd.errors.PerformanceWarning)
        updated, preserved = step03.preserve_existing_history(
            fresh_df, existing_raw, tickers=tickers
        )

    assert not any(issubclass(warning.category, pd.errors.PerformanceWarning) for warning in caught)
    assert preserved == tickers
    pd.testing.assert_frame_equal(updated, existing_raw)


def test_preserve_existing_history_then_refresh_stale_tails_rescues_today():
    # If a held ticker's fresh response collapses up to yesterday, preserve_existing_history
    # restores history up to yesterday so refresh_stale_tails can still rescue today via Alpaca.
    idx = pd.date_range('2026-09-01', periods=20, freq='D')
    existing_raw = pd.DataFrame(
        {
            'VT': [150.0 + i for i in range(19)] + [float('nan')],
            '^GSPC': [5000.0 + i for i in range(20)],
        },
        index=idx,
    )
    fresh_df = pd.DataFrame({'^GSPC': [5000.0 + i for i in range(20)]}, index=idx)

    preserved_df, preserved = step03.preserve_existing_history(
        fresh_df, existing_raw, tickers=['VT', '^GSPC']
    )
    assert preserved == ['VT']

    alpaca_tail = pd.Series(float('nan'), index=idx)
    alpaca_tail.iloc[-1] = 169.5
    with (
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'fetch_polygon_daily_closes', return_value={}),
        patch.object(step03, 'fetch_alpaca_daily_closes', return_value={'VT': alpaca_tail}),
    ):
        rescued_df, stale = step03.refresh_stale_tails(
            preserved_df, ['VT', '^GSPC'], idx, idx[0], idx[-1]
        )

    assert stale == []
    assert rescued_df.loc[idx[-1], 'VT'] == 169.5


def test_fetch_stooq_price_disables_after_not_implemented(caplog):
    mock_pdr = MagicMock()
    mock_pdr.DataReader.side_effect = NotImplementedError("data_source='stooq' is not implemented")
    with (
        patch.object(step03, 'pdr', mock_pdr),
        patch.object(step03, '_STOOQ_UNSUPPORTED', False),
        caplog.at_level(logging.WARNING),
    ):
        assert step03.fetch_stooq_price('CBZ', DATE_INDEX[0], DATE_INDEX[-1]) is None
        assert step03.fetch_stooq_price('ROKU', DATE_INDEX[0], DATE_INDEX[-1]) is None

    assert mock_pdr.DataReader.call_count == 1
    assert 'Stooq fallback unsupported' in caplog.text


def test_main_preserves_missing_non_held_ticker_from_existing_raw() -> None:
    transactions = pd.DataFrame(
        {
            'trade_date': [pd.Timestamp('2020-06-25'), pd.Timestamp('2023-07-05')],
            'security': ['VT', 'CBZ'],
        }
    )
    idx = pd.date_range('2020-06-25', '2020-06-28', freq='D')
    existing_raw = pd.DataFrame(
        {
            'VT': [100.0, 101.0, 102.0, float('nan')],
            'CBZ': [50.0, 51.0, 52.0, float('nan')],
        },
        index=idx,
    )
    fresh_vt = pd.DataFrame({'VT': [100.0, 101.0, 102.0, 103.0]}, index=idx)
    written: dict[str, pd.DataFrame] = {}

    with (
        patch.object(step03, 'read_transactions', return_value=transactions),
        patch.object(step03, 'determine_date_range', return_value=idx),
        patch.object(step03, 'fetch_yfinance_prices', return_value=(fresh_vt, ['VT'], ['CBZ'])),
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'load_overrides', return_value=pd.DataFrame()),
        patch.object(step03, 'load_existing_raw_prices', return_value=existing_raw),
        patch.object(step03, 'refresh_stale_tails', side_effect=lambda df, *a: (df, [])),
        patch.object(
            step03, 'write_raw_json_prices', side_effect=lambda df: written.setdefault('raw', df)
        ),
        patch.object(step03, 'write_prices', side_effect=lambda df: written.setdefault('pq', df)),
        patch.object(step03, 'append_changelog_entry'),
    ):
        step03.main()

    assert 'CBZ' in written['raw'].columns
    assert written['raw']['CBZ'].dropna().tolist() == [50.0, 51.0, 52.0]
    assert written['pq']['CBZ'].tolist() == [50.0, 51.0, 52.0, 52.0]


# --- Automatic closed-position freezing ---


def test_fleet_stale_excludes_benchmarks_from_denominator() -> None:
    live = ['ANET', 'GOOG', 'PDD', 'VT', '^GSPC', '^IXIC', '^DJI', '^N225', '^HSI', '^SSEC']
    assert step03._fleet_stale(['ANET', 'GOOG', 'PDD'], live) is True
    assert step03._fleet_stale(['ANET', 'GOOG'], live) is False


def test_compute_closed_position_windows_handles_dust_and_held() -> None:
    tx = pd.DataFrame(
        {
            'security': ['VT', 'AAPL', 'AAPL', 'DUST', 'DUST'],
            'trade_date': pd.to_datetime(
                ['2020-06-25', '2021-01-04', '2023-05-10', '2022-01-03', '2022-02-01']
            ),
            'order_type': ['Buy', 'Buy', 'Sell', 'Buy', 'Sell'],
            'adjusted_quantity': [100.0, 10.0, 10.0, 5.0, 5.00074],
        }
    )
    windows = step03.compute_closed_position_windows(tx)
    assert 'VT' not in windows
    assert windows['AAPL'] == (pd.Timestamp('2021-01-04'), pd.Timestamp('2023-05-10'))
    assert windows['DUST'] == (pd.Timestamp('2022-01-03'), pd.Timestamp('2022-02-01'))

    # Minimal fixtures without order_type/adjusted_quantity return empty mapping
    minimal = pd.DataFrame({'security': ['VT'], 'trade_date': [pd.Timestamp('2020-06-25')]})
    assert step03.compute_closed_position_windows(minimal) == {}


def test_select_live_and_frozen_tickers_partitions_correctly() -> None:
    idx = pd.date_range('2020-06-25', '2026-12-09', freq='D')
    tx = pd.DataFrame(
        {
            'security': [
                'VT',
                'AAPL',
                'AAPL',
                'RECENT',
                'RECENT',
                'FLAT',
                'FLAT',
                'MISS',
                'MISS',
                'DELISTED',
                'DELISTED',
            ],
            'trade_date': pd.to_datetime(
                [
                    '2020-06-25',
                    '2021-01-04',
                    '2023-05-10',
                    '2026-12-01',
                    '2026-12-08',
                    '2021-01-04',
                    '2023-05-10',
                    '2021-01-04',
                    '2023-05-10',
                    '2021-01-04',
                    '2023-05-10',
                ]
            ),
            'order_type': [
                'Buy',
                'Buy',
                'Sell',
                'Buy',
                'Sell',
                'Buy',
                'Sell',
                'Buy',
                'Sell',
                'Buy',
                'Sell',
            ],
            'adjusted_quantity': [10.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0, 5.0],
        }
    )

    existing_raw = pd.DataFrame(index=idx)
    existing_raw['VT'] = [100.0 + i * 0.01 for i in range(len(idx))]
    existing_raw['AAPL'] = [
        120.0 + i * 0.01 if d <= pd.Timestamp('2023-05-15') else float('nan')
        for i, d in enumerate(idx)
    ]
    # RECENT exited 2026-12-08 (<= 7 days before 2026-12-09) and only has data through 2026-12-07
    existing_raw['RECENT'] = [
        50.0 + i * 0.01 if d <= pd.Timestamp('2026-12-07') else float('nan')
        for i, d in enumerate(idx)
    ]
    # FLAT is flatlined (nunique == 1), so it must NOT be frozen
    existing_raw['FLAT'] = 32.0

    unique_tickers = sorted(['AAPL', 'DELISTED', 'FLAT', 'MISS', 'RECENT', 'VT', '^GSPC'])
    live, frozen = step03.select_live_and_frozen_tickers(
        unique_tickers,
        tx,
        existing_raw,
        overrides=pd.DataFrame(index=idx),
        delisted_tickers=frozenset({'DELISTED'}),
        end_date=pd.Timestamp('2026-12-09'),
    )

    assert frozen == ['AAPL']
    assert live == ['FLAT', 'MISS', 'RECENT', 'VT', '^GSPC']


def test_main_skips_yahoo_fetch_for_frozen_closed_positions() -> None:
    idx = pd.date_range('2023-01-01', '2023-01-10', freq='D')
    transactions = pd.DataFrame(
        {
            'trade_date': pd.to_datetime(['2023-01-02', '2023-01-03', '2023-01-04']),
            'security': ['VT', 'AAPL', 'AAPL'],
            'order_type': ['Buy', 'Buy', 'Sell'],
            'adjusted_quantity': [10.0, 5.0, 5.0],
        }
    )
    # Ensure exit-day close (2023-01-04) is covered within the 7-day buffer.
    existing_raw = pd.DataFrame(
        {
            'VT': [100.0 + i for i in range(9)] + [float('nan')],
            'AAPL': [150.0 + i if i <= 4 else float('nan') for i in range(10)],
        },
        index=idx,
    )
    fresh_live = pd.DataFrame(
        {
            'VT': [100.0 + i for i in range(10)],
            '^GSPC': [4000.0 + i for i in range(10)],
        },
        index=idx,
    )
    written: dict[str, pd.DataFrame] = {}

    with (
        patch.object(step03, 'read_transactions', return_value=transactions),
        patch.object(step03, 'determine_date_range', return_value=idx),
        patch.object(
            step03, 'fetch_yfinance_prices', return_value=(fresh_live, ['VT', '^GSPC'], [])
        ) as mock_fetch,
        patch.object(step03, 'attempt_fallbacks', return_value={}),
        patch.object(step03, 'load_overrides', return_value=pd.DataFrame()),
        patch.object(step03, 'load_existing_raw_prices', return_value=existing_raw),
        patch.object(step03, 'refresh_stale_tails', side_effect=lambda df, *a: (df, [])),
        patch.object(
            step03, 'write_raw_json_prices', side_effect=lambda df: written.setdefault('raw', df)
        ),
        patch.object(step03, 'write_prices', side_effect=lambda df: written.setdefault('pq', df)),
        patch.object(step03, 'append_changelog_entry'),
    ):
        step03.main()

    fetched_tickers = mock_fetch.call_args[0][0]
    assert 'AAPL' not in fetched_tickers
    assert 'VT' in fetched_tickers and '^GSPC' in fetched_tickers
    assert written['raw']['AAPL'].dropna().tolist() == [150.0, 151.0, 152.0, 153.0, 154.0]
    assert written['pq']['AAPL'].iloc[-1] == 154.0


def test_missing_issuer_dividend_adjusts_pre_ex_prices_once():
    dates = pd.date_range('2026-12-17', periods=3, freq='D')
    close = pd.Series([100.0, 99.0, 98.0], index=dates)
    unadjusted = close.copy()

    adjusted, applied = step03.apply_missing_dividend_adjustments(
        unadjusted, close, [['2026-12-18', 1.0]]
    )

    assert applied == ['2026-12-18']
    assert adjusted.tolist() == [99.0, 99.0, 98.0]
    # The $1 price drop is offset by the $1 dividend on the ex-date.
    assert adjusted.iloc[1] / adjusted.iloc[0] == 1.0


def test_existing_yahoo_dividend_adjustment_is_not_applied_twice():
    dates = pd.date_range('2026-12-17', periods=3, freq='D')
    close = pd.Series([100.0, 99.0, 98.0], index=dates)
    already_adjusted = pd.Series([99.0, 99.0, 98.0], index=dates)

    adjusted, applied = step03.apply_missing_dividend_adjustments(
        already_adjusted, close, [['2026-12-18', 1.0]]
    )

    assert applied == []
    assert adjusted.equals(already_adjusted)


def test_keep_nominal_quotes_separate_from_adjusted_prices(tmp_path):
    frame = _batch_frame({"A": [9.0, 9.0, 9.0]})
    frame[("Close", "A")] = [10.0, 10.0, 9.0]
    raw = {}
    with patch.object(step03.yf, "download", return_value=frame):
        prices, _, _ = step03.fetch_yfinance_prices(["A"], DATE_INDEX, nominal=raw)
    assert prices.A.tolist() == [9, 9, 9]
    path = tmp_path / "prices.parquet"
    step03.archive_closes(raw, ["A"], prices, path)
    assert pd.read_parquet(path).A.tolist() == [10, 10, 9]
    step03.archive_closes({"B": raw["A"]}, ["A", "B"], prices.assign(B=prices.A), path)
    assert pd.read_parquet(path).columns.tolist() == ["A", "B"]


def test_individual_fallback_captures_nominal_quote_and_demands_adjusted_proxy():
    frame = pd.DataFrame({"Close": [10, 10, 9], "Adj Close": [9, 9, 9]}, index=DATE_INDEX)
    quoted = {}
    with (
        patch.object(step03.yf, "Ticker") as provider,
        patch.object(step03, "fetch_stooq_price") as stooq,
    ):
        provider.return_value.history.side_effect = [frame, frame[["Close"]]]
        prices = step03.attempt_fallbacks(
            ["A", "SPY"], DATE_INDEX, DATE_INDEX[0], DATE_INDEX[-1], quoted
        )
    stooq.assert_not_called()
    assert prices["A"].tolist() == [9, 9, 9] and "SPY" not in prices
    assert quoted["A"].tolist() == [10, 10, 9]
