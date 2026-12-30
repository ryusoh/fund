from datetime import datetime
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
import pytz

from scripts.data.update_fund_data import (
    _last_completed_close,
    _select_alpaca_close,
    _select_polygon_close,
    get_alpaca_prices,
    get_prices,
    get_tickers_from_holdings,
)

ET = pytz.timezone("US/Eastern")


@pytest.fixture
def mock_holdings_file(tmp_path):
    import json

    file_path = tmp_path / "holdings_details.json"
    data = {"AAPL": {}, "TSLA": {}}
    file_path.write_text(json.dumps(data))
    return file_path


@patch("scripts.data.update_fund_data.yf.set_tz_cache_location")
@patch("scripts.data.update_fund_data.tempfile.mkdtemp")
def test_set_tz_cache_location(mock_mkdtemp, mock_set_tz):
    # This basically asserts the module-level execution didn't crash
    # and we can potentially reload the module to track the exact call if needed.
    mock_mkdtemp.return_value = "/mock/temp/dir/yf-cache-123"

    import importlib

    import scripts.data.update_fund_data as module

    # Reloading to trigger the top-level script code
    importlib.reload(module)

    mock_set_tz.assert_called_with("/mock/temp/dir/yf-cache-123")


def test_get_tickers_from_holdings(mock_holdings_file):
    tickers = get_tickers_from_holdings(mock_holdings_file)
    assert set(tickers) == {"AAPL", "TSLA"}


# --- Session-aware baseline selection ---
# The baseline must always be the last *completed* regular-session close,
# regardless of when the run lands (Actions congestion delayed the nightly run
# past the 20:00 ET overnight open on 2026-09-21 and wrote forming-bar prices).


def test_alpaca_overnight_uses_prev_daily_bar():
    # 20:07 ET Monday: dailyBar has rolled to Tuesday's forming overnight bar
    now = datetime(2026, 9, 21, 20, 7, tzinfo=ET)
    snapshot = {
        "dailyBar": {"c": 159.31, "t": "2026-09-22T04:00:00Z"},
        "prevDailyBar": {"c": 160.89, "t": "2026-09-21T04:00:00Z"},
        "latestTrade": {"p": 159.40},
    }
    assert _select_alpaca_close(snapshot, now) == 160.89


def test_alpaca_overnight_after_midnight_uses_prev_daily_bar():
    # 02:00 ET Tuesday: dailyBar is Tuesday's forming overnight bar
    now = datetime(2026, 9, 22, 2, 0, tzinfo=ET)
    snapshot = {
        "dailyBar": {"c": 160.10, "t": "2026-09-22T04:00:00Z"},
        "prevDailyBar": {"c": 160.89, "t": "2026-09-21T04:00:00Z"},
    }
    assert _select_alpaca_close(snapshot, now) == 160.89


def test_alpaca_post_close_window_uses_daily_bar():
    # 17:15 ET (the scheduled run): dailyBar holds the just-completed session
    now = datetime(2026, 9, 21, 17, 15, tzinfo=ET)
    snapshot = {
        "dailyBar": {"c": 160.89, "t": "2026-09-21T04:00:00Z"},
        "prevDailyBar": {"c": 158.55, "t": "2026-09-18T04:00:00Z"},
    }
    assert _select_alpaca_close(snapshot, now) == 160.89


def test_alpaca_mid_session_uses_prev_daily_bar():
    # 10:00 ET Tuesday: dailyBar is today's forming bar
    now = datetime(2026, 9, 22, 10, 0, tzinfo=ET)
    snapshot = {
        "dailyBar": {"c": 161.20, "t": "2026-09-22T04:00:00Z"},
        "prevDailyBar": {"c": 160.89, "t": "2026-09-21T04:00:00Z"},
    }
    assert _select_alpaca_close(snapshot, now) == 160.89


def test_alpaca_weekend_run_uses_last_completed_daily_bar():
    # Saturday: dailyBar is Friday's completed bar, dated before today
    now = datetime(2026, 9, 19, 12, 0, tzinfo=ET)
    snapshot = {
        "dailyBar": {"c": 158.55, "t": "2026-09-18T04:00:00Z"},
        "prevDailyBar": {"c": 159.22, "t": "2026-09-17T04:00:00Z"},
    }
    assert _select_alpaca_close(snapshot, now) == 158.55


def test_alpaca_friday_night_uses_completed_daily_bar():
    # Regression (2026-10-02): at 20:27 ET Friday there is no overnight
    # session, so dailyBar has NOT rolled — it is still Friday's completed bar,
    # dated today. Selecting prevDailyBar here wrote Thursday's close as the
    # baseline (VT 157.825 vs Friday's actual 159.13).
    now = datetime(2026, 10, 2, 20, 27, tzinfo=ET)
    snapshot = {
        "dailyBar": {"c": 159.13, "t": "2026-10-02T04:00:00Z"},
        "prevDailyBar": {"c": 157.80, "t": "2026-10-01T04:00:00Z"},
    }
    assert _select_alpaca_close(snapshot, now) == 159.13
    # Late Friday night is the same situation.
    now = datetime(2026, 10, 2, 23, 45, tzinfo=ET)
    assert _select_alpaca_close(snapshot, now) == 159.13


def test_alpaca_falls_back_when_preferred_bar_missing():
    # No prevDailyBar at all: fall back to dailyBar, then the latest trade
    now = datetime(2026, 9, 21, 23, 0, tzinfo=ET)
    snapshot = {"dailyBar": {"c": 154.0}, "latestTrade": {"p": 155.0}}
    assert _select_alpaca_close(snapshot, now) == 154.0
    assert _select_alpaca_close({"latestTrade": {"p": 155.0}}, now) == 155.0


def _yf_series(pairs):
    dates = [pd.Timestamp(d) for d, _ in pairs]
    return pd.Series([v for _, v in pairs], index=pd.DatetimeIndex(dates))


def test_yfinance_mid_session_drops_forming_bar():
    # 10:00 ET Tuesday: today's bar is still forming — baseline is Monday
    now = datetime(2026, 9, 22, 10, 0, tzinfo=ET)
    col = _yf_series([("2026-09-21", 160.89), ("2026-09-22", 161.20)])
    assert _last_completed_close(col, now) == 160.89


def test_yfinance_post_close_keeps_today_bar():
    # 17:15 ET: today's session is complete — its close is the baseline
    now = datetime(2026, 9, 22, 17, 15, tzinfo=ET)
    col = _yf_series([("2026-09-21", 160.89), ("2026-09-22", 162.00)])
    assert _last_completed_close(col, now) == 162.00


def test_yfinance_overnight_keeps_completed_bar():
    # 20:07 ET: today's bar completed at 16:00 and stays the baseline
    now = datetime(2026, 9, 21, 20, 7, tzinfo=ET)
    col = _yf_series([("2026-09-18", 158.55), ("2026-09-21", 160.89)])
    assert _last_completed_close(col, now) == 160.89


def test_yfinance_overnight_drops_next_day_forming_bar():
    # Regression (2026-09-30): at 20:27 ET Yahoo has rolled the daily bar to
    # the next trading day — the forming overnight bar. A same-day comparison
    # does not catch it; the baseline must stay the just-completed close.
    now = datetime(2026, 9, 29, 20, 27, tzinfo=ET)
    col = _yf_series([("2026-09-28", 158.81), ("2026-09-29", 158.45), ("2026-09-30", 159.75)])
    assert _last_completed_close(col, now) == 158.45
    # Same shape one hour before midnight is equally forming.
    now = datetime(2026, 9, 29, 23, 59, tzinfo=ET)
    assert _last_completed_close(col, now) == 158.45


def test_yfinance_weekend_keeps_friday_bar():
    now = datetime(2026, 9, 19, 12, 0, tzinfo=ET)  # Saturday
    col = _yf_series([("2026-09-17", 159.22), ("2026-09-18", 158.55)])
    assert _last_completed_close(col, now) == 158.55


def test_yfinance_single_forming_bar_returns_none():
    now = datetime(2026, 9, 22, 10, 0, tzinfo=ET)
    col = _yf_series([("2026-09-22", 161.20)])
    assert _last_completed_close(col, now) is None
    assert _last_completed_close(pd.Series(dtype=float), now) is None


def test_polygon_mid_session_uses_prev_day():
    # 10:00 ET Tuesday: day is the forming bar — prev_day is the baseline
    now = datetime(2026, 9, 22, 10, 0, tzinfo=ET)
    snapshot = MagicMock()
    snapshot.day.close = 165.0
    snapshot.day.timestamp = None
    snapshot.prev_day.close = 160.0
    snapshot.last_trade.price = 164.5
    assert _select_polygon_close(snapshot, now) == 160.0


def test_polygon_post_close_uses_day():
    now = datetime(2026, 9, 22, 17, 15, tzinfo=ET)
    snapshot = MagicMock()
    snapshot.day.close = 165.0
    snapshot.day.timestamp = None
    snapshot.prev_day.close = 160.0
    assert _select_polygon_close(snapshot, now) == 165.0


def test_polygon_bar_dated_before_today_is_completed():
    # Saturday run: day agg is Friday's completed bar (timestamp = session
    # midnight ET = 04:00 UTC during EDT)
    now = datetime(2026, 9, 19, 12, 0, tzinfo=ET)  # Saturday
    friday_04utc_ms = 1_789_704_000_000  # 2026-09-18T04:00:00Z
    snapshot = MagicMock()
    snapshot.day.close = 158.55
    snapshot.day.timestamp = friday_04utc_ms
    snapshot.prev_day.close = 159.22
    assert _select_polygon_close(snapshot, now) == 158.55


def test_polygon_friday_night_uses_day():
    # Friday 20:27 ET: the day agg has not rolled (no overnight session on
    # Friday), so it holds Friday's completed close — not prev_day (Thursday).
    now = datetime(2026, 10, 2, 20, 27, tzinfo=ET)
    friday_04utc_ms = 1_790_913_600_000  # 2026-10-02T04:00:00Z
    snapshot = MagicMock()
    snapshot.day.close = 159.13
    snapshot.day.timestamp = friday_04utc_ms
    snapshot.prev_day.close = 157.80
    assert _select_polygon_close(snapshot, now) == 159.13


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.yf.download")
@patch("scripts.data.update_fund_data.requests.get")
@patch.dict(
    "os.environ",
    {
        "ALPACA_API_KEY": "test_alpaca_key",
        "ALPACA_API_SECRET": "test_alpaca_secret",
    },
    clear=True,
)
def test_get_prices_overnight_priority(mock_requests_get, mock_yf_download, mock_datetime):
    # Mock time to be 11 PM ET (Overnight)
    mock_now = datetime(2026, 3, 10, 23, 0, tzinfo=pytz.timezone("US/Eastern"))
    mock_datetime.now.return_value = mock_now

    # Mock Alpaca success: dailyBar close is preferred over the latest trade
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"AAPL": {"dailyBar": {"c": 154.0}, "latestTrade": {"p": 155.0}}}
    mock_resp.status_code = 200
    mock_requests_get.return_value = mock_resp

    tickers = ["AAPL"]
    prices = get_prices(tickers)

    assert prices == {"AAPL": 154.0}
    # Alpaca SHOULD be called
    assert mock_requests_get.called
    # yfinance SHOULD NOT be called initially
    mock_yf_download.assert_not_called()


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.yf.download")
@patch("scripts.data.update_fund_data.requests.get")
@patch.dict(
    "os.environ",
    {
        "ALPACA_API_KEY": "test_alpaca_key",
        "ALPACA_API_SECRET": "test_alpaca_secret",
    },
    clear=True,
)
def test_get_prices_premarket_uses_alpaca_first(mock_requests_get, mock_yf_download, mock_datetime):
    # Regression (2026-12-16): at 04:29 ET Yahoo's daily bar can still lag at
    # T-2, so pre-market (before 09:30 ET) must prioritize Alpaca's prevDailyBar.
    mock_now = datetime(2026, 12, 16, 4, 29, tzinfo=pytz.timezone("US/Eastern"))
    mock_datetime.now.return_value = mock_now

    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "VT": {
            "dailyBar": {"c": 143.37, "t": "2026-12-16T05:00:00Z"},
            "prevDailyBar": {"c": 142.91, "t": "2026-12-15T05:00:00Z"},
        }
    }
    mock_resp.status_code = 200
    mock_requests_get.return_value = mock_resp

    prices = get_prices(["VT"])

    assert prices == {"VT": 142.91}
    assert mock_requests_get.called
    mock_yf_download.assert_not_called()


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.requests.get")
@patch.dict(
    "os.environ",
    {"ALPACA_API_KEY": "test_alpaca_key", "ALPACA_API_SECRET": "test_alpaca_secret"},
    clear=True,
)
def test_alpaca_never_requests_overnight_feed(mock_requests_get, mock_datetime):
    # Regression (2026-10-01): with feed=overnight, Alpaca's dailyBar /
    # prevDailyBar are overnight-SESSION bars (20:00-04:00 ET), so the
    # baseline became an overnight-session close (GOOG 348.48) instead of the
    # regular-session close (334.93). The request must always use the default
    # regular-session feed, even during overnight hours.
    mock_datetime.now.return_value = datetime(2026, 10, 1, 20, 45, tzinfo=ET)
    mock_resp = MagicMock()
    mock_resp.json.return_value = {}
    mock_resp.status_code = 200
    mock_requests_get.return_value = mock_resp

    get_alpaca_prices(["AAPL"])

    _, kwargs = mock_requests_get.call_args
    assert "feed" not in kwargs["params"]


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.yf.download")
@patch("scripts.data.update_fund_data.requests.get")
@patch.dict(
    "os.environ",
    {
        "ALPACA_API_KEY": "test_alpaca_key",
        "ALPACA_API_SECRET": "test_alpaca_secret",
    },
    clear=True,
)
def test_get_prices_overnight_fallback(mock_requests_get, mock_yf_download, mock_datetime):
    # Mock time to be 11 PM ET
    mock_now = datetime(2026, 3, 10, 23, 0, tzinfo=pytz.timezone("US/Eastern"))
    mock_datetime.now.return_value = mock_now

    # Mock Alpaca failure
    mock_resp = MagicMock()
    mock_resp.json.return_value = {}
    mock_resp.status_code = 200
    mock_requests_get.return_value = mock_resp

    # Mock yf success
    df = pd.DataFrame({"AAPL": [150.0]}, index=pd.DatetimeIndex(["2023-01-01"]))
    mock_yf_download.return_value = {"Close": df}

    tickers = ["AAPL"]
    prices = get_prices(tickers)

    assert prices == {"AAPL": 150.0}
    # Both should have been called
    assert mock_requests_get.called
    assert mock_yf_download.called


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.yf.download")
@patch("scripts.data.update_fund_data.requests.get")
def test_get_prices_standard_priority(mock_requests_get, mock_yf_download, mock_datetime):
    # Mock time to be 10 AM ET (Regular hours)
    mock_now = datetime(2026, 3, 10, 10, 0, tzinfo=pytz.timezone("US/Eastern"))
    mock_datetime.now.return_value = mock_now

    # Mock yf success
    df = pd.DataFrame({"AAPL": [150.0]}, index=pd.DatetimeIndex(["2023-01-01"]))
    mock_yf_download.return_value = {"Close": df}

    tickers = ["AAPL"]
    prices = get_prices(tickers)

    assert prices == {"AAPL": 150.0}
    # yfinance SHOULD be called, fetching daily bars (official close)
    mock_yf_download.assert_called_with(
        ["AAPL"], period="5d", interval="1d", auto_adjust=False, progress=False
    )
    # Alpaca SHOULD NOT be called
    mock_requests_get.assert_not_called()


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.yf.download")
@patch("scripts.data.update_fund_data.requests.get")
@patch.dict(
    "os.environ",
    {
        "ALPACA_API_KEY": "test_alpaca_key",
        "ALPACA_API_SECRET": "test_alpaca_secret",
    },
    clear=True,
)
def test_get_prices_standard_fallback(mock_requests_get, mock_yf_download, mock_datetime):
    # Mock time to be 10 AM ET
    mock_now = datetime(2026, 3, 10, 10, 0, tzinfo=pytz.timezone("US/Eastern"))
    mock_datetime.now.return_value = mock_now

    # Mock yfinance failure
    mock_yf_download.return_value = {}

    # Mock Alpaca success
    mock_resp = MagicMock()
    mock_resp.json.return_value = {"AAPL": {"latestTrade": {"p": 155.0}}}
    mock_resp.status_code = 200
    mock_requests_get.return_value = mock_resp

    tickers = ["AAPL"]
    prices = get_prices(tickers)

    assert prices == {"AAPL": 155.0}
    # Both should have been called
    assert mock_yf_download.called
    assert mock_requests_get.called


@patch("scripts.data.update_fund_data.datetime")
@patch("scripts.data.update_fund_data.yf.download")
@patch("scripts.data.update_fund_data.requests.get")
@patch.dict(
    "os.environ",
    {
        "POLYGON_KEY": "test_key",
        "ALPACA_API_KEY": "test_alpaca_key",
        "ALPACA_API_SECRET": "test_alpaca_secret",
    },
    clear=True,
)
def test_get_prices_polygon_fallback(mock_requests_get, mock_yf_download, mock_datetime):
    # Mock time
    mock_now = datetime(2026, 3, 10, 10, 0, tzinfo=pytz.timezone("US/Eastern"))
    mock_datetime.now.return_value = mock_now
    # Mock yfinance to return empty
    mock_yf_download.return_value = {}

    # Mock Alpaca to return nothing, then Polygon's REST snapshot payload.
    def mock_requests_get_side_effect(url, params=None, headers=None, timeout=None):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        if "alpaca" in url:
            mock_resp.json.return_value = {}
        else:
            mock_resp.json.return_value = {
                "tickers": [
                    {"ticker": "AAPL", "day": {"c": 165.0}, "lastTrade": {"p": 160.0}},
                    {"ticker": "TSLA", "lastTrade": {"p": 210.0}},
                ]
            }
        return mock_resp

    mock_requests_get.side_effect = mock_requests_get_side_effect

    tickers = ["AAPL", "TSLA"]
    prices = get_prices(tickers)

    assert prices == {"AAPL": 165.0, "TSLA": 210.0}
    polygon_call = mock_requests_get.call_args_list[1]
    assert polygon_call.args[0].endswith("/v2/snapshot/locale/us/markets/stocks/tickers")
    assert polygon_call.kwargs["params"] == {"tickers": "AAPL,TSLA"}
    assert polygon_call.kwargs["headers"]["Authorization"] == "Bearer test_key"


@patch("scripts.data.update_fund_data.get_tickers_from_holdings")
@patch("scripts.data.update_fund_data.get_prices")
@patch("scripts.data.update_fund_data.Path.open")
@patch("scripts.data.update_fund_data.Path.mkdir")
@patch("scripts.data.update_fund_data.Path.exists")
def test_main_with_and_without_args(
    mock_exists, mock_mkdir, mock_open, mock_get_prices, mock_get_tickers, tmp_path
):
    from scripts.data.update_fund_data import (
        DEFAULT_HOLDINGS_PATH,
        main,
    )

    mock_get_tickers.return_value = ["AAPL"]

    def prices(tickers, *, sources):
        sources["AAPL"] = "Yahoo"
        return {"AAPL": 150.0}

    mock_get_prices.side_effect = prices
    mock_exists.return_value = False

    # Test without args (uses defaults)
    with patch("scripts.data.update_fund_data.DEFAULT_OUTPUT_PATH", tmp_path / "default.json"):
        main()
    mock_get_tickers.assert_called_with(DEFAULT_HOLDINGS_PATH)

    # Test with args
    custom_holdings = tmp_path / "custom_holdings.json"
    custom_output = tmp_path / "custom_output.json"
    main(holdings_path=custom_holdings, output_path=custom_output)
    mock_get_tickers.assert_called_with(custom_holdings)


def test_session_and_missing_quotes_preserve_the_previous_pair(
    tmp_path, mock_holdings_file, monkeypatch
):
    import json

    from scripts.data import update_fund_data as fund

    output = tmp_path / "fund.json"
    sidecar = tmp_path / "fund.sources.json"
    output.write_text('{"old":1}')
    sidecar.write_text('{}')
    monkeypatch.delenv("POLYGON_KEY", raising=False)
    with (
        patch.object(fund, "datetime") as now,
        patch.object(fund.yf, "download") as download,
        patch.object(fund, "get_alpaca_prices", return_value={}) as alpaca,
    ):
        now.now.return_value = ET.localize(datetime(2026, 1, 5, 11))
        assert fund.completed_session(now.now()) == "2026-01-02"
        download.return_value = {
            "Close": pd.DataFrame(
                {"AAPL": [100, 101], "TSLA": [None, 99]},
                index=pd.to_datetime(["2026-01-02", "2026-01-05"]),
            )
        }
        with pytest.raises(ValueError, match="TSLA"):
            fund.main(mock_holdings_file, output)
        alpaca.assert_called_with(["TSLA"], session="2026-01-02")
        assert output.read_text() == '{"old":1}' and sidecar.read_text() == '{}'
        alpaca.return_value = {"TSLA": 102}
        fund.main(mock_holdings_file, output)
        assert json.loads(output.read_text()) == {"AAPL": 100, "TSLA": 102}
        records = json.loads(sidecar.read_text())
        assert records["AAPL"]["provider"] == "Yahoo"
        assert records["TSLA"]["provider"] == "Alpaca"
        assert {r["session"] for r in records.values()} == {"2026-01-02"}
        assert not any(r["carried"] for r in records.values())


def test_alpaca_missing_session_has_no_trade_fallback():
    from scripts.data.update_fund_data import _matched_bar

    bars = [{"c": 99, "t": "2026-01-06T05:00:00Z"}, {"c": 101, "t": "2026-01-05T05:00:00Z"}]
    assert _matched_bar(bars, "2026-01-05") == 101
    assert _matched_bar(bars, "2026-01-02") is None
