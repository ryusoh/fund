import json
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

import scripts.figures.generate_yield_data as generate_yield_data


@pytest.fixture
def mock_dirs(tmp_path):
    with (
        patch('scripts.figures.generate_yield_data.PROJECT_ROOT', tmp_path),
        patch('scripts.figures.generate_yield_data.DATA_DIR', tmp_path / "data"),
        patch(
            'scripts.figures.generate_yield_data.OUTPUT_DIR',
            tmp_path / "data" / "output" / "figures",
        ),
        patch(
            'scripts.figures.generate_yield_data.CHECKPOINT_DIR', tmp_path / "data" / "checkpoints"
        ),
        patch(
            'scripts.figures.generate_yield_data.HOLDINGS_PATH',
            tmp_path / "data" / "checkpoints" / "holdings_daily.parquet",
        ),
        patch(
            'scripts.figures.generate_yield_data.PRICES_PATH',
            tmp_path / "data" / "historical_prices.parquet",
        ),
        patch(
            'scripts.figures.generate_yield_data.DIVIDEND_CACHE_PATH',
            tmp_path / "data" / "checkpoints" / "dividend_cache.json",
        ),
        patch(
            'scripts.figures.generate_yield_data.OUTPUT_FILE', tmp_path / "data" / "yield_data.json"
        ),
    ):
        yield tmp_path


def test_load_dividend_cache(mock_dirs):
    # Test file doesn't exist
    assert generate_yield_data.load_dividend_cache() == {}

    # Test file exists and valid
    generate_yield_data.DIVIDEND_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(generate_yield_data.DIVIDEND_CACHE_PATH, 'w') as f:
        json.dump({'AAPL': [['2020-01-01', 0.5]]}, f)

    cache = generate_yield_data.load_dividend_cache()
    assert cache == {'AAPL': [['2020-01-01', 0.5]]}

    # Test file invalid json
    with open(generate_yield_data.DIVIDEND_CACHE_PATH, 'w') as f:
        f.write("{invalid}")

    assert generate_yield_data.load_dividend_cache() == {}


def test_save_dividend_cache(mock_dirs):
    cache = {'AAPL': [['2020-01-01', 0.5]]}
    generate_yield_data.save_dividend_cache(cache)

    with open(generate_yield_data.DIVIDEND_CACHE_PATH, 'r') as f:
        data = json.load(f)
    assert data == cache


def test_save_dividend_cache_error(mock_dirs):
    # Make directory read-only or patch open
    with patch('pathlib.Path.open', side_effect=Exception("Perm denied")):
        generate_yield_data.save_dividend_cache({'AAPL': []})
        assert not generate_yield_data.DIVIDEND_CACHE_PATH.exists()


def test_fetch_dividends():
    with (
        patch('scripts.figures.generate_yield_data.yf.Ticker') as mock_ticker,
        patch('scripts.figures.generate_yield_data.save_dividend_cache') as mock_save,
    ):

        # Test already in cache
        cache = {'AAPL': []}
        res = generate_yield_data.fetch_dividends(['AAPL'], cache)

        mock_t = MagicMock()
        mock_t.dividends = pd.Series(
            [0.5, 0.6], index=pd.DatetimeIndex(['2020-01-01', '2020-04-01'])
        )
        mock_ticker.return_value = mock_t

        cache = {}
        res = generate_yield_data.fetch_dividends(['AAPL'], cache)
        assert 'AAPL' in res
        assert res['AAPL'] == [['2020-01-01', 0.5], ['2020-04-01', 0.6]]
        assert mock_save.call_count == 2

        # Test empty dividends
        mock_t.dividends = pd.Series(dtype=float)
        cache = {}
        res = generate_yield_data.fetch_dividends(['TSLA'], cache)
        assert res['TSLA'] == []

        # Test exception
        mock_ticker.side_effect = Exception("API error")
        cache = {}
        with pytest.raises(ValueError, match="Missing dividend history for ERR"):
            generate_yield_data.fetch_dividends(['ERR'], cache)
        assert 'ERR' not in cache


def _prices(prices):
    prices.to_parquet(generate_yield_data.PRICES_PATH)
    raw = prices.copy()
    raw["^GSPC"] = 100.0
    raw.index = raw.index.strftime("%Y-%m-%d")
    raw.to_json(generate_yield_data.PRICES_PATH.with_suffix(".json"))


def test_calculate_yield_data_no_files(mock_dirs, caplog):
    generate_yield_data.calculate_yield_data()
    assert "Required data files" in caplog.text


def test_calculate_yield_data(mock_dirs):
    # Setup files
    generate_yield_data.HOLDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    generate_yield_data.PRICES_PATH.parent.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range(start='2020-01-06', periods=3)
    holdings_df = pd.DataFrame(
        {'AAPL': [10, 10, 10], 'TSLA': [0, 5, 5], 'ERR': [0, 0, 0], 'date': dates}, index=dates
    )
    holdings_df.to_parquet(generate_yield_data.HOLDINGS_PATH)

    prices_df = pd.DataFrame(
        {'AAPL': [100.0, 100.0, 100.0], 'TSLA': [np.nan, 200.0, 200.0]}, index=dates
    )
    _prices(prices_df)

    with (
        patch('scripts.figures.generate_yield_data.load_dividend_cache') as mock_load,
        patch('scripts.figures.generate_yield_data.fetch_dividends') as mock_fetch,
    ):

        mock_load.return_value = {}
        mock_fetch.return_value = {'AAPL': [['2020-01-07', 1.0]], 'TSLA': [], 'ERR': []}

        generate_yield_data.calculate_yield_data()

        assert generate_yield_data.OUTPUT_FILE.exists()
        with open(generate_yield_data.OUTPUT_FILE, 'r') as f:
            data = json.load(f)

        assert len(data) == 3
        # First day: AAPL div TTM=0, TSLA price=nan
        assert data[0]['date'] == '2020-01-06'
        assert data[0]['market_value'] == 1010.0  # $101 before the $1 distribution
        assert data[0]['ttm_income'] == 0.0

        # Second day: AAPL div event on 2020-01-07
        assert data[1]['date'] == '2020-01-07'
        assert data[1]['ttm_income'] == 10.0  # 10 shares * 1.0
        assert data[1]['market_value'] == 2000.0  # AAPL(100*10) + TSLA(200*5)
        assert data[1]['daily_dividend'] == 10.0  # 10 shares * $1.0 on ex-date
        assert data[1]['daily_dividends_by_ticker'] == {'AAPL': 10.0}


def test_calculate_yield_data_empty_shares(mock_dirs):
    generate_yield_data.HOLDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    generate_yield_data.PRICES_PATH.parent.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range(start='2020-01-01', periods=1)
    holdings_df = pd.DataFrame({'AAPL': [0], 'date': dates}, index=dates)
    holdings_df.to_parquet(generate_yield_data.HOLDINGS_PATH)

    prices_df = pd.DataFrame({'AAPL': [100.0]}, index=dates)
    _prices(prices_df)

    with (
        patch('scripts.figures.generate_yield_data.load_dividend_cache') as mock_load,
        patch('scripts.figures.generate_yield_data.fetch_dividends') as mock_fetch,
    ):

        mock_load.return_value = {}
        mock_fetch.return_value = {'AAPL': []}

        generate_yield_data.calculate_yield_data()

        assert generate_yield_data.OUTPUT_FILE.exists()
        with open(generate_yield_data.OUTPUT_FILE, 'r') as f:
            data = json.load(f)
        assert data[0]['market_value'] == 0.0


def test_calculate_yield_data_missing_price(mock_dirs):
    generate_yield_data.HOLDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    generate_yield_data.PRICES_PATH.parent.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range(start='2020-01-01', periods=1)
    # Ticker in holdings but not in prices
    holdings_df = pd.DataFrame({'AAPL': [10], 'date': dates}, index=dates)
    holdings_df.to_parquet(generate_yield_data.HOLDINGS_PATH)

    prices_df = pd.DataFrame({'TSLA': [100.0]}, index=dates)
    _prices(prices_df)

    with (
        patch('scripts.figures.generate_yield_data.load_dividend_cache') as mock_load,
        patch('scripts.figures.generate_yield_data.fetch_dividends') as mock_fetch,
    ):

        mock_load.return_value = {}
        mock_fetch.return_value = {'AAPL': []}

        with pytest.raises(ValueError, match="missing 1 held session"):
            generate_yield_data.calculate_yield_data()
        assert not generate_yield_data.OUTPUT_FILE.exists()


def test_load_dividend_cache_exception(tmp_path):
    with patch(
        'scripts.figures.generate_yield_data.DIVIDEND_CACHE_PATH', tmp_path / "dividend_cache.json"
    ):
        with open(tmp_path / "dividend_cache.json", "w") as f:
            f.write("{invalid json")

        with patch('scripts.figures.generate_yield_data.logging.warning') as mock_warning:
            res = generate_yield_data.load_dividend_cache()
            assert res == {}
            mock_warning.assert_called_once()


def test_daily_dividend_on_ex_date(mock_dirs):
    """daily_dividend should equal shares * dividend on the ex-date, and 0 otherwise."""
    generate_yield_data.HOLDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    generate_yield_data.PRICES_PATH.parent.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range(start='2020-01-06', periods=2)
    holdings_df = pd.DataFrame({'AAPL': [10, 10], 'date': dates}, index=dates)
    holdings_df.to_parquet(generate_yield_data.HOLDINGS_PATH)

    prices_df = pd.DataFrame({'AAPL': [100.0, 100.0]}, index=dates)
    _prices(prices_df)

    with (
        patch('scripts.figures.generate_yield_data.load_dividend_cache') as mock_load,
        patch('scripts.figures.generate_yield_data.fetch_dividends') as mock_fetch,
    ):
        mock_load.return_value = {}
        mock_fetch.return_value = {'AAPL': [['2020-01-07', 1.0]]}

        generate_yield_data.calculate_yield_data()

        with open(generate_yield_data.OUTPUT_FILE, 'r') as f:
            data = json.load(f)

        assert data[0]['daily_dividend'] == 0  # No dividend on 2020-01-06
        assert data[1]['daily_dividend'] == 10.0  # 10 shares * $1.0


def test_daily_dividend_multiple_tickers(mock_dirs):
    """daily_dividend should sum across all tickers on the same date."""
    generate_yield_data.HOLDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    generate_yield_data.PRICES_PATH.parent.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range(start='2020-01-06', periods=2)
    holdings_df = pd.DataFrame({'AAPL': [10, 10], 'TSLA': [5, 5], 'date': dates}, index=dates)
    holdings_df.to_parquet(generate_yield_data.HOLDINGS_PATH)

    prices_df = pd.DataFrame({'AAPL': [100.0, 100.0], 'TSLA': [200.0, 200.0]}, index=dates)
    _prices(prices_df)

    with (
        patch('scripts.figures.generate_yield_data.load_dividend_cache') as mock_load,
        patch('scripts.figures.generate_yield_data.fetch_dividends') as mock_fetch,
    ):
        mock_load.return_value = {}
        mock_fetch.return_value = {
            'AAPL': [['2020-01-07', 1.0]],
            'TSLA': [['2020-01-07', 2.0]],
        }

        generate_yield_data.calculate_yield_data()

        with open(generate_yield_data.OUTPUT_FILE, 'r') as f:
            data = json.load(f)

        assert data[1]['daily_dividend'] == 20.0
        assert data[1]['daily_dividends_by_ticker'] == {
            'AAPL': 10.0,
            'TSLA': 10.0,
        }  # 10*1.0 + 5*2.0


def test_fetch_dividends_updates_stale():
    """If a ticker is in the cache, it should still be refreshed with the latest data."""
    cache = {'VT': [['2020-01-01', 1.0]]}

    mock_div_series = pd.Series([1.5, 2.0], index=pd.to_datetime(['2020-01-01', '2026-03-20']))

    with (
        patch('yfinance.Ticker') as mock_ticker,
        patch('scripts.figures.generate_yield_data.fetch_vanguard_dividends', return_value=[]),
    ):
        mock_ticker.return_value.dividends = mock_div_series

        with patch('scripts.figures.generate_yield_data.save_dividend_cache') as mock_save:
            updated_cache = generate_yield_data.fetch_dividends(['VT'], cache)

            mock_ticker.assert_called_once_with('VT')
            assert updated_cache['VT'] == [['2020-01-01', 1.5], ['2026-03-20', 2.0]]
            mock_save.assert_called_once()


def test_fetch_dividends_skips_delisted_and_cached_closed_tickers() -> None:
    cache = {
        'AAPL': [['2021-01-01', 0.25]],
        'CBZ': [],
    }
    mock_div_series = pd.Series([2.0], index=pd.to_datetime(['2026-03-20']))

    with (
        patch('scripts.figures.generate_yield_data.yf.Ticker') as mock_ticker,
        patch('scripts.figures.generate_yield_data.save_dividend_cache') as mock_save,
        patch('scripts.figures.generate_yield_data.fetch_vanguard_dividends', return_value=[]),
    ):
        mock_ticker.return_value.dividends = mock_div_series
        updated = generate_yield_data.fetch_dividends(
            ['VT', 'AAPL', 'CBZ', 'NEWCLOSED'],
            cache,
            held_tickers=frozenset({'VT'}),
            delisted_tickers=frozenset({'CBZ'}),
        )

    fetched_symbols = [call.args[0] for call in mock_ticker.call_args_list]
    assert fetched_symbols == ['VT', 'NEWCLOSED']
    assert updated['AAPL'] == [['2021-01-01', 0.25]]
    assert mock_save.call_count == 1


def test_fetch_dividends_preserves_nonempty_cache_on_empty_or_error() -> None:
    cache = {
        'VT': [['2026-01-01', 1.25]],
        'GOOG': [['2026-01-01', 0.2]],
    }
    with (
        patch('scripts.figures.generate_yield_data.yf.Ticker') as mock_ticker,
        patch('scripts.figures.generate_yield_data.save_dividend_cache') as mock_save,
        patch('scripts.figures.generate_yield_data.fetch_vanguard_dividends', return_value=[]),
    ):
        empty_ticker = MagicMock()
        empty_ticker.dividends = pd.Series(dtype=float)
        mock_ticker.side_effect = [empty_ticker, RuntimeError('boom')]

        updated = generate_yield_data.fetch_dividends(
            ['VT', 'GOOG'], cache, held_tickers=frozenset({'VT', 'GOOG'})
        )

    assert updated['VT'] == [['2026-01-01', 1.25]]
    assert updated['GOOG'] == [['2026-01-01', 0.2]]
    mock_save.assert_not_called()


def test_fetch_dividends_issuer_fallback_fills_stale_yahoo_without_losing_history() -> None:
    cache = {'VT': [['2025-12-19', 1.115], ['2026-09-18', 0.408]]}
    yahoo = pd.Series([0.408], index=pd.to_datetime(['2026-09-18']))
    issuer = [['2026-09-18', 0.4084], ['2026-12-18', 1.1642]]

    with (
        patch('scripts.figures.generate_yield_data.yf.Ticker') as mock_ticker,
        patch('scripts.figures.generate_yield_data.fetch_vanguard_dividends', return_value=issuer),
        patch('scripts.figures.generate_yield_data.save_dividend_cache'),
    ):
        mock_ticker.return_value.dividends = yahoo
        updated = generate_yield_data.fetch_dividends(['VT'], cache, held_tickers=frozenset({'VT'}))

    assert updated['VT'] == [
        ['2025-12-19', 1.115],
        ['2026-09-18', 0.4084],
        ['2026-12-18', 1.1642],
    ]


def test_fetch_dividends_stale_yahoo_cannot_erase_newer_cached_event() -> None:
    cache = {'VT': [['2026-09-18', 0.4084], ['2026-12-18', 1.1642]]}
    yahoo = pd.Series([0.408], index=pd.to_datetime(['2026-09-18']))

    with (
        patch('scripts.figures.generate_yield_data.yf.Ticker') as mock_ticker,
        patch('scripts.figures.generate_yield_data.fetch_vanguard_dividends', return_value=[]),
        patch('scripts.figures.generate_yield_data.save_dividend_cache'),
    ):
        mock_ticker.return_value.dividends = yahoo
        updated = generate_yield_data.fetch_dividends(['VT'], cache, held_tickers=frozenset({'VT'}))

    assert ['2026-12-18', 1.1642] in updated['VT']


def test_sale_on_ex_date_keeps_income_and_ttm_after_exit(mock_dirs):
    dates = pd.date_range("2026-01-05", periods=3)
    holds = pd.DataFrame({"AAA": [2, 0, 0]}, index=dates)
    cash = pd.DataFrame({"AAA": [0, 4, 0]}, index=dates)
    values = pd.Series([100, 0, 0], index=dates)
    generate_yield_data.OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    generate_yield_data.write_yield_data(holds, values, cash, cash / 2)
    data = json.loads(generate_yield_data.OUTPUT_FILE.read_text())
    assert [r["daily_dividend"] for r in data] == [0, 4, 0]
    assert [r["ttm_income"] for r in data] == [0, 4, 4]


def test_replay_requires_unfilled_session_reference_and_keeps_actual_quotes(mock_dirs):
    dates = pd.date_range("2024-01-02", periods=2)
    holdings = pd.DataFrame({"A": [10, 10]}, index=dates)
    prices = pd.DataFrame({"A": [9.49999, 9.5]}, index=dates)
    generate_yield_data.HOLDINGS_PATH.parent.mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="Unfilled"):
        generate_yield_data.build_ledger(holdings, prices, offline=True)
    generate_yield_data.PRICES_PATH.with_suffix(".json").write_text("{}")
    with pytest.raises(ValueError, match="session"):
        generate_yield_data.build_ledger(holdings, prices, offline=True)
    _prices(prices)
    actual = pd.DataFrame({"A": [10.0, 9.5]}, index=dates)
    actual.to_parquet(generate_yield_data.HOLDINGS_PATH.with_name("quoted_closes.parquet"))
    generate_yield_data.DIVIDEND_CACHE_PATH.write_text(json.dumps({"A": [["2024-01-03", 0.5]]}))
    with patch.object(generate_yield_data, "fetch_dividends") as refresh:
        marks, cash, _ = generate_yield_data.build_ledger(holdings, prices, offline=True)
    refresh.assert_not_called()
    pd.testing.assert_frame_equal(marks, actual)
    assert cash.A.tolist() == [0, 5]
