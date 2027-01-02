"""Tests for scripts/data/fetch_forex.py — focusing on the retry / fallback logic."""

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock, PropertyMock, patch

import pandas as pd
import pytest

from scripts.data.fetch_forex import (
    _fetch_single,
    _load_previous_rates,
    fetch_forex_data,
    update_fx_daily_csv,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def today():
    return datetime.now(timezone.utc).date()


def _make_close_df(tickers: list[str], values: list[float]) -> pd.DataFrame:
    """Return a minimal DataFrame shaped like yfinance's 'Close' sub-frame."""
    return pd.DataFrame([dict(zip(tickers, values, strict=False))])


# ---------------------------------------------------------------------------
# _load_previous_rates
# ---------------------------------------------------------------------------


class TestLoadPreviousRates:
    def test_returns_empty_when_file_missing(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "scripts.data.fetch_forex.FX_DAILY_RATES_FILE",
            str(tmp_path / "nonexistent.csv"),
        )
        assert _load_previous_rates() == {}

    def test_returns_last_row_values(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        csv_path.write_text(
            "date,USD,CNY,JPY,KRW\n"
            "2026-03-20,1.000000,7.100000,149.500000,1320.000000\n"
            "2026-03-21,1.000000,7.200000,150.000000,1330.000000\n"
        )
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        rates = _load_previous_rates()
        assert rates["CNY"] == pytest.approx(7.2)
        assert rates["JPY"] == pytest.approx(150.0)
        assert rates["KRW"] == pytest.approx(1330.0)
        assert rates["USD"] == pytest.approx(1.0)

    def test_skips_nan_columns(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        # JPY is NaN on the last row (previous partial failure)
        csv_path.write_text("date,USD,CNY,JPY,KRW\n" "2026-03-21,1.000000,7.200000,,1330.000000\n")
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        rates = _load_previous_rates()
        assert "JPY" not in rates
        assert rates["CNY"] == pytest.approx(7.2)

    def test_returns_empty_on_corrupt_file(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        csv_path.write_text("not,valid,csv\nbad data!!!\n")
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        # Should not raise; returns empty dict
        result = _load_previous_rates()
        assert isinstance(result, dict)

    def test_returns_empty_when_df_empty(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        csv_path.write_text("date,USD,CNY\n")
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        result = _load_previous_rates()
        assert result == {}


# ---------------------------------------------------------------------------
# _fetch_single
# ---------------------------------------------------------------------------


class TestFetchSingle:
    def test_returns_rate_on_success(self):
        mock_data = pd.DataFrame({"Close": [149.5, 150.2]})
        mock_data.index = pd.date_range(end=today(), periods=len(mock_data))
        with patch("scripts.data.fetch_forex.yf.download", return_value=mock_data):
            result = _fetch_single("JPY")
        assert result == (150.2, today())

    def test_returns_none_when_empty(self):
        with patch("scripts.data.fetch_forex.yf.download", return_value=pd.DataFrame()):
            result = _fetch_single("JPY")
        assert result is None

    def test_returns_none_on_exception(self):
        with patch(
            "scripts.data.fetch_forex.yf.download",
            side_effect=Exception("database is locked"),
        ):
            result = _fetch_single("JPY")
        assert result is None

    def test_handles_series_close_column(self):
        """When Close is a plain Series (single-ticker download)."""
        mock_data = pd.DataFrame({"Close": [148.0, 149.5]})
        mock_data.index = pd.date_range(end=today(), periods=len(mock_data))
        with patch("scripts.data.fetch_forex.yf.download", return_value=mock_data):
            result = _fetch_single("JPY")
        assert result == (149.5, today())

    def test_handles_dataframe_close_column(self):
        """When Close is a DataFrame (multi-ticker download but unexpected shape)."""
        # Create a DataFrame where the first column contains the close prices.
        mock_data = pd.DataFrame({"USDJPY=X": [148.0, 149.5], "SomethingElse": [1, 2]})
        mock_data.index = pd.date_range(end=today(), periods=len(mock_data))
        with patch("scripts.data.fetch_forex.yf.download", return_value=mock_data):
            result = _fetch_single("JPY")
        assert result == (149.5, today())


# ---------------------------------------------------------------------------
# update_fx_daily_csv
# ---------------------------------------------------------------------------


class TestUpdateFxDailyCsv:
    def test_creates_file_if_missing(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        update_fx_daily_csv({"USD": 1.0, "CNY": 7.2, "JPY": 150.0})

        df = pd.read_csv(csv_path)
        assert len(df) == 1
        assert df["CNY"].iloc[0] == pytest.approx(7.2)
        assert df["JPY"].iloc[0] == pytest.approx(150.0)

    def test_reorders_currencies(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        csv_path.write_text("date,USD,JPY\n" "2026-03-20,1.000000,150.0\n")
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        # Call it with CNY added in between
        update_fx_daily_csv({"USD": 1.0, "CNY": 7.2, "JPY": 151.0, "EUR": 0.9})

        df = pd.read_csv(csv_path)
        # Verify the columns are ordered as requested: existing then new
        assert list(df.columns) == ["date", "USD", "JPY", "CNY", "EUR"]

    def test_handles_date_iteration(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        # We need "date" to be iterated over in `for currency in rates.keys()`
        # which means rates dict must contain "date" key
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        update_fx_daily_csv({"date": "2026-03-20", "USD": 1.0})
        df = pd.read_csv(csv_path)
        assert len(df) == 1

    def test_appends_new_date(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_daily_rates.csv"
        csv_path.write_text("date,USD,CNY,JPY\n" "2026-03-20,1.000000,7.100000,149.500000\n")
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        # Patch today to a known date different from the CSV
        with patch("scripts.data.fetch_forex.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.strftime.return_value = "2026-03-21"
            update_fx_daily_csv({"USD": 1.0, "CNY": 7.2, "JPY": 150.0})

        df = pd.read_csv(csv_path)
        assert len(df) == 2
        assert df["date"].iloc[-1] == "2026-03-21"

    def test_overwrites_existing_today_row(self, tmp_path, monkeypatch):
        """Re-running the workflow on the same day replaces the row, not appends."""
        csv_path = tmp_path / "fx_daily_rates.csv"
        csv_path.write_text("date,USD,CNY,JPY\n" "2026-03-21,1.000000,7.100000,149.000000\n")
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with patch("scripts.data.fetch_forex.datetime") as mock_dt:
            mock_dt.now.return_value.date.return_value.strftime.return_value = "2026-03-21"
            update_fx_daily_csv({"USD": 1.0, "CNY": 7.25, "JPY": 151.0})

        df = pd.read_csv(csv_path)
        assert len(df) == 1, "Re-run must overwrite, not append"
        assert df["CNY"].iloc[0] == pytest.approx(7.25)
        assert df["JPY"].iloc[0] == pytest.approx(151.0)


def test_backfill_recovers_trailing_dates_and_weekends(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text("date,USD,JPY\n2026-10-29,1.000000,149.000000\n")
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

    def fake_download(ticker, start, end, progress):
        assert ticker == "USDJPY=X"
        assert start == "2026-10-29"
        assert end == "2026-11-04"
        return pd.DataFrame(
            {"Close": [150.5, 151.25]},
            index=pd.DatetimeIndex(["2026-10-30", "2026-11-02"]),
        )

    monkeypatch.setattr("scripts.data.fetch_forex.yf.download", fake_download)
    backfill_missing_daily_rates(today=date(2026, 11, 3))

    df = pd.read_csv(csv_path)
    assert df["date"].tolist() == [
        "2026-10-29",
        "2026-10-30",
        "2026-10-31",
        "2026-11-01",
        "2026-11-02",
    ]
    assert df["JPY"].tolist() == pytest.approx([149.0, 150.5, 150.5, 150.5, 151.25])


def test_backfill_recovers_latest_interior_gap(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text(
        "date,USD,JPY\n" "2026-10-26,1.000000,149.000000\n" "2026-11-07,1.000000,152.000000\n"
    )
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    monkeypatch.setattr(
        "scripts.data.fetch_forex.yf.download",
        lambda *args, **kwargs: pd.DataFrame(
            {"Close": [150.5, 151.25]},
            index=pd.DatetimeIndex(["2026-10-27", "2026-11-06"]),
        ),
    )

    backfill_missing_daily_rates(today=date(2026, 11, 7))

    df = pd.read_csv(csv_path)
    recovered = df[(df["date"] >= "2026-10-27") & (df["date"] <= "2026-11-06")]
    assert recovered["date"].tolist() == [
        *pd.date_range("2026-10-27", "2026-10-31").strftime("%Y-%m-%d"),
        "2026-11-06",
    ]
    assert recovered["JPY"].iloc[-1] == pytest.approx(151.25)
    assert df["JPY"].iloc[-1] == pytest.approx(152.0)


def test_backfill_skips_missing_file_and_current_history(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

    def unexpected_download(*args, **kwargs):
        raise AssertionError("history should not be fetched")

    monkeypatch.setattr("scripts.data.fetch_forex.yf.download", unexpected_download)
    backfill_missing_daily_rates(today=date(2026, 11, 7))

    csv_path.write_text("date,USD,JPY\n2026-11-07,1.000000,158.425000\n")
    backfill_missing_daily_rates(today=date(2026, 11, 7))
    assert len(pd.read_csv(csv_path)) == 1


def test_backfill_leaves_gap_when_history_is_unavailable(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text("date,USD,JPY\n2026-10-29,1.000000,149.000000\n")
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    mock_download = MagicMock(return_value=pd.DataFrame({"Close": pd.Series(dtype=float)}))
    monkeypatch.setattr("scripts.data.fetch_forex.yf.download", mock_download)
    sleeps = []
    monkeypatch.setattr("scripts.data.fetch_forex.time.sleep", sleeps.append)

    backfill_missing_daily_rates(today=date(2026, 10, 31))
    assert pd.read_csv(csv_path)["date"].tolist() == ["2026-10-29"]
    assert mock_download.call_count == 3
    assert sleeps == [1, 2]


def test_backfill_retries_transient_failures_and_empty_responses(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text("date,USD,JPY\n2026-10-29,1.000000,149.000000\n")
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    calls = []
    sleeps = []

    def fake_download(*args, **kwargs):
        calls.append(args)
        if len(calls) == 1:
            raise RuntimeError("temporary outage")
        if len(calls) == 2:
            return pd.DataFrame({"Close": pd.Series(dtype=float)})
        return pd.DataFrame(
            {"Close": [150.5]},
            index=pd.DatetimeIndex(["2026-10-30"]),
        )

    monkeypatch.setattr("scripts.data.fetch_forex.yf.download", fake_download)
    monkeypatch.setattr("scripts.data.fetch_forex.time.sleep", sleeps.append)

    backfill_missing_daily_rates(today=date(2026, 10, 31))
    assert len(calls) == 3
    assert sleeps == [1, 2]
    assert pd.read_csv(csv_path)["JPY"].tolist() == pytest.approx([149.0, 150.5])


def test_backfill_skips_history_without_valid_dates(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text("date,USD,JPY\nnot-a-date,1.000000,149.000000\n")
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    monkeypatch.setattr(
        "scripts.data.fetch_forex.yf.download",
        lambda *args, **kwargs: pytest.fail("history should not be fetched"),
    )

    backfill_missing_daily_rates(today=date(2026, 11, 7))


def test_backfill_skips_unreadable_history(tmp_path, monkeypatch, capsys):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.touch()
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    monkeypatch.setattr(
        "scripts.data.fetch_forex.pd.read_csv",
        lambda *args, **kwargs: (_ for _ in ()).throw(pd.errors.ParserError("corrupt")),
    )

    backfill_missing_daily_rates(today=date(2026, 11, 7))
    assert "could not inspect Forex history" in capsys.readouterr().out


def test_backfill_accepts_multiindex_close_data(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text("date,USD,JPY\n2026-10-29,1.000000,149.000000\n")
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    close = pd.DataFrame(
        {"USDJPY=X": [150.5]},
        index=pd.DatetimeIndex(["2026-10-30"]),
    )
    monkeypatch.setattr(
        "scripts.data.fetch_forex.yf.download",
        lambda *args, **kwargs: pd.concat({"Close": close}, axis=1),
    )

    backfill_missing_daily_rates(today=date(2026, 10, 31))
    assert pd.read_csv(csv_path)["JPY"].tolist() == pytest.approx([149.0, 150.5])


def test_backfill_leaves_gap_when_historical_fetch_fails(tmp_path, monkeypatch, capsys):
    from datetime import date

    from scripts.data.fetch_forex import backfill_missing_daily_rates

    csv_path = tmp_path / "fx_daily_rates.csv"
    csv_path.write_text("date,USD,JPY\n2026-10-29,1.000000,149.000000\n")
    monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))
    mock_download = MagicMock(side_effect=RuntimeError("history unavailable"))
    monkeypatch.setattr("scripts.data.fetch_forex.yf.download", mock_download)
    sleeps = []
    monkeypatch.setattr("scripts.data.fetch_forex.time.sleep", sleeps.append)

    backfill_missing_daily_rates(today=date(2026, 10, 31))
    assert pd.read_csv(csv_path)["date"].tolist() == ["2026-10-29"]
    assert mock_download.call_count == 3
    assert sleeps == [1, 2]
    assert "after 3 attempts" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# fetch_forex_data — retry and fallback integration
# ---------------------------------------------------------------------------


class TestFetchForexDataFallback:
    """Verifies that a partial batch failure triggers retry then yesterday's fallback."""

    def _make_batch_missing_jpy(self):
        """Batch download result where JPY column is all-NaN (download failed).

        yfinance returns a MultiIndex DataFrame; pd.concat({'Close': ...}) replicates
        that so that `'Close' in df.columns` and `df['Close']` both work correctly.
        """
        import numpy as np

        close_df = pd.DataFrame(
            {
                "USDCNY=X": [7.2],
                "USDJPY=X": [np.nan],
                "USDKRW=X": [1330.0],
            }
        )
        close_df.index = pd.to_datetime([today()])
        return pd.concat({"Close": close_df}, axis=1)

    def test_retries_failed_currency_individually(self, tmp_path, monkeypatch):
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(tmp_path / "fx.json"))
        monkeypatch.setattr(
            "scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(tmp_path / "fx_rates.csv")
        )

        with (
            patch(
                "scripts.data.fetch_forex.yf.download",
                return_value=self._make_batch_missing_jpy(),
            ),
            patch(
                "scripts.data.fetch_forex._fetch_single",
                return_value=(150.5, today()),  # retry succeeds
            ) as mock_retry,
        ):
            fetch_forex_data()

        mock_retry.assert_called_with("JPY")
        assert mock_retry.call_count == 1
        fx = json.loads((tmp_path / "fx.json").read_text())
        assert fx["rates"]["JPY"] == pytest.approx(150.5, abs=0.01)

    def test_preserves_prior_snapshot_when_retry_also_fails(self, tmp_path, monkeypatch):
        csv_path = tmp_path / "fx_rates.csv"
        csv_path.write_text(
            "date,USD,CNY,JPY,KRW\n" "2026-03-20,1.000000,7.100000,149.500000,1320.000000\n"
        )
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(tmp_path / "fx.json"))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with (
            patch(
                "scripts.data.fetch_forex.yf.download",
                return_value=self._make_batch_missing_jpy(),
            ),
            patch(
                "scripts.data.fetch_forex._fetch_single",
                return_value=None,  # retry also fails
            ),
        ):
            fetch_forex_data()

        assert not (tmp_path / "fx.json").exists()
        assert len(pd.read_csv(csv_path)) == 1

    def test_no_gap_in_csv_when_one_currency_fails_then_retries(self, tmp_path, monkeypatch):
        """The CSV row for today must not have NaN for a currency recovered via retry."""
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(tmp_path / "fx.json"))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with (
            patch(
                "scripts.data.fetch_forex.yf.download",
                return_value=self._make_batch_missing_jpy(),
            ),
            patch("scripts.data.fetch_forex._fetch_single", return_value=(150.0, today())),
        ):
            fetch_forex_data()

        df = pd.read_csv(csv_path)
        assert pd.notna(df["JPY"].iloc[-1])
        assert df["JPY"].iloc[-1] == pytest.approx(150.0)

    def test_no_gap_in_csv_when_fallback_used(self, tmp_path, monkeypatch):
        """A partial failure must leave the last complete CSV row untouched."""
        csv_path = tmp_path / "fx_rates.csv"
        csv_path.write_text(
            "date,USD,CNY,JPY,KRW\n" "2026-03-20,1.000000,7.100000,149.500000,1320.000000\n"
        )
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(tmp_path / "fx.json"))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with (
            patch(
                "scripts.data.fetch_forex.yf.download",
                return_value=self._make_batch_missing_jpy(),
            ),
            patch("scripts.data.fetch_forex._fetch_single", return_value=None),
        ):
            fetch_forex_data()

        df = pd.read_csv(csv_path)
        today_row = df.iloc[-1]
        assert pd.notna(today_row["JPY"])
        assert today_row["JPY"] == pytest.approx(149.5)

    def test_reads_existing_json_and_fetches(self, tmp_path, monkeypatch):
        fx_path = tmp_path / "fx.json"
        fx_path.write_text('{"rates": {"USD": 1.0, "EUR": 0.9, "GBP": 0.8}}')
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(fx_path))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with (patch("scripts.data.fetch_forex.yf.download") as mock_download,):
            # Setup mock download to succeed
            close_df = pd.DataFrame(
                {
                    "USDCNY=X": [7.2],
                    "USDJPY=X": [150.0],
                    "USDKRW=X": [1330.0],
                    "USDEUR=X": [0.91],
                    "USDGBP=X": [0.81],
                }
            )
            close_df.index = pd.to_datetime([today()])
            mock_download.return_value = pd.concat({"Close": close_df}, axis=1)

            fetch_forex_data()

        fx = json.loads(fx_path.read_text())
        assert fx["rates"]["EUR"] == pytest.approx(0.91)
        assert fx["rates"]["GBP"] == pytest.approx(0.81)

    def test_reads_existing_json_error(self, tmp_path, monkeypatch):
        fx_path = tmp_path / "fx.json"
        fx_path.write_text('{"rates": invalid json')
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(fx_path))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with (patch("scripts.data.fetch_forex.yf.download") as mock_download,):
            # Setup mock download to succeed for default only
            close_df = pd.DataFrame(
                {
                    "USDCNY=X": [7.2],
                    "USDJPY=X": [150.0],
                    "USDKRW=X": [1330.0],
                }
            )
            close_df.index = pd.to_datetime([today()])
            mock_download.return_value = pd.concat({"Close": close_df}, axis=1)

            fetch_forex_data()

        fx = json.loads(fx_path.read_text())
        assert "EUR" not in fx["rates"]
        assert fx["rates"]["CNY"] == pytest.approx(7.2)

    def test_batch_fetch_exception(self, tmp_path, monkeypatch):
        fx_path = tmp_path / "fx.json"
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(fx_path))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        with (
            patch("scripts.data.fetch_forex.yf.download", side_effect=Exception("batch err")),
            patch("scripts.data.fetch_forex._fetch_single", return_value=(7.2, today())),
        ):
            fetch_forex_data()

        fx = json.loads(fx_path.read_text())
        assert fx["rates"]["CNY"] == pytest.approx(7.2)

    def test_series_close_data(self, tmp_path, monkeypatch):
        fx_path = tmp_path / "fx.json"
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(fx_path))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        # Make the batch download return a Series (can happen when downloading single ticker)
        s = pd.Series([150.0], name="USDJPY=X", index=pd.to_datetime([today()]))
        mock_data = pd.DataFrame({"Close": s})

        # Setup so we only fetch one currency to test the len(tickers) == 1 path
        monkeypatch.setattr("scripts.data.fetch_forex.DEFAULT_CURRENCIES", ["JPY"])

        with patch("scripts.data.fetch_forex.yf.download", return_value=mock_data):
            fetch_forex_data()

        fx = json.loads(fx_path.read_text())
        assert fx["rates"]["JPY"] == pytest.approx(150.0)

    def test_currency_exception(self, tmp_path, monkeypatch):
        fx_path = tmp_path / "fx.json"
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(fx_path))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        # We need an exception *inside* the currency loop when iterating close_data
        # Mock close_data so that doing `ticker in close_data.columns` or similar raises Exception
        mock_close = MagicMock(spec=pd.DataFrame)
        # MagicMock fails nicely if we override its property
        type(mock_close).columns = PropertyMock(side_effect=Exception("Inner exception"))

        mock_data = MagicMock(spec=pd.DataFrame)
        mock_data.columns = ["Close"]
        mock_data.__getitem__.return_value = mock_close

        with (
            patch("scripts.data.fetch_forex.yf.download", return_value=mock_data),
            patch("scripts.data.fetch_forex._fetch_single", return_value=(7.2, today())),
        ):
            fetch_forex_data()

        fx = json.loads(fx_path.read_text())
        assert fx["rates"]["CNY"] == pytest.approx(7.2)

    def test_main_block(self, tmp_path, monkeypatch):
        """Test __main__ block without modifying real data files.

        Instead of using runpy (which re-imports modules and bypass monkeypatch),
        we directly call fetch_forex_data with mocked paths and verify it completes.
        """
        # Redirect to temporary paths
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(tmp_path / "fx.json"))
        monkeypatch.setattr(
            "scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(tmp_path / "fx_rates.csv")
        )

        # Mock yf.download to prevent real network calls and ensure failure
        # (which is fine - we're just testing that __main__ block runs without error)
        with patch("scripts.data.fetch_forex.yf.download", side_effect=Exception("mocked")):
            with patch("builtins.print"):
                # Call the function that __main__ block would call
                from scripts.data.fetch_forex import fetch_forex_data

                fetch_forex_data()

                # Verify no real files were written (only temp files should exist)
                assert not (tmp_path / "fx.json").exists()
                assert not (tmp_path / "fx_rates.csv").exists()

    def test_all_currencies_fail_does_not_write_files(self, tmp_path, monkeypatch):
        """If every currency fails and there is no previous data, files stay unchanged."""
        fx_path = tmp_path / "fx.json"
        csv_path = tmp_path / "fx_rates.csv"
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DATA_FILE", str(fx_path))
        monkeypatch.setattr("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(csv_path))

        empty = MagicMock()
        empty.__contains__ = lambda self, key: False  # no 'Close' column

        with (
            patch("scripts.data.fetch_forex.yf.download", return_value=empty),
            patch("scripts.data.fetch_forex._fetch_single", return_value=None),
        ):
            fetch_forex_data()

        assert not fx_path.exists()


def test_forex_workflow_pins_supported_python_runtime():
    """A floating runtime can select an incompatible native-library build."""
    from pathlib import Path

    workflow = Path(".github/workflows/daily-forex-update.yml").read_text()
    assert "python-version: '3.12'" in workflow


def test_observation_date_survives_carry_and_outage(tmp_path, monkeypatch):
    from datetime import timedelta

    from scripts.data import fetch_forex as fx

    path = tmp_path / "fx.json"
    csv_path = tmp_path / "fx.csv"
    monkeypatch.setattr(fx, "FX_DATA_FILE", str(path))
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(csv_path))
    prices = _make_close_df(["USDCNY=X", "USDJPY=X", "USDKRW=X"], [7, 150, 1300])
    yesterday = today() - timedelta(days=1)
    prices.index = pd.DatetimeIndex([yesterday])
    monkeypatch.setattr(
        fx.yf, "download", lambda *args, **kwargs: pd.concat({"Close": prices}, axis=1)
    )
    assert fx.fetch_forex_data()
    original = (path.read_bytes(), csv_path.read_bytes())
    snapshot = json.loads(original[0])
    assert snapshot["last_updated"].startswith(yesterday.isoformat())
    assert snapshot["retrievedAt"].startswith(today().isoformat())
    assert all(item["carried"] and item["reason"] for item in snapshot["observations"].values())
    prices.index = pd.DatetimeIndex([today() - timedelta(days=5)])
    assert not fx.fetch_forex_data()
    assert original == (path.read_bytes(), csv_path.read_bytes())


@pytest.mark.parametrize("consumer", ["calendar", "ratios", "backfill"])
def test_historical_fill_never_restarts_observation_age(tmp_path, monkeypatch, consumer):
    from datetime import date

    from scripts.data import backfill_portfolio_values as backfill
    from scripts.data import fetch_forex as fx
    from scripts.pnl.update_daily_pnl import daily_report
    from scripts.ratios import calculate_ratios as ratios

    path = tmp_path / "fx_daily_rates.csv"
    path.write_text("date,USD,CNY,JPY,KRW\n2026-01-01,1,7,150,1300\n")
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(path))
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", path)
    monkeypatch.setattr(ratios, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ratios, "OUTPUT_DIR", tmp_path / "output")
    days = pd.date_range("2026-01-01", periods=9, name="date")
    history = pd.read_csv(path, index_col="date", parse_dates=True)
    monkeypatch.setattr(fx, "_fetch_historical_close", lambda code, *_: history[code])
    fx.backfill_missing_daily_rates(today=date(2026, 1, 10))
    filled = pd.read_csv(path, index_col="date", parse_dates=True)
    assert filled.index[-1] == days[4]
    values = pd.DataFrame({"market_value": 100.0, "income": 0.0}, index=days)
    flows = pd.DataFrame(
        0.0, index=days, columns=["cashflow", "withdrawal", "contribution", "internal_cash"]
    )
    wealth = pd.Series(1.0, index=days)
    if consumer == "calendar":
        valid = daily_report(values.iloc[:5], flows.iloc[:5], filled, wealth.iloc[:5])
        assert valid.value_cny.iloc[-1] == 700
        for length in (6, 9):
            with pytest.raises(ValueError, match="FX"):
                daily_report(
                    values.iloc[:length], flows.iloc[:length], filled, wealth.iloc[:length]
                )
    elif consumer == "ratios":
        values.to_parquet(tmp_path / "daily_market_value.parquet")
        with pytest.raises(ValueError, match="FX"):
            ratios.main()
        assert not (ratios.OUTPUT_DIR / "balance_series.json").exists()
    else:
        rates = backfill.load_fx_history()
        with pytest.raises(ValueError, match="FX"):
            backfill.compute_portfolio_values(values.market_value, rates)


def test_latest_batch_with_one_carried_currency_keeps_its_age(tmp_path, monkeypatch):
    from datetime import timedelta

    from scripts.data import fetch_forex as fx
    from scripts.pnl.update_daily_pnl import daily_report

    path = tmp_path / "fx_daily_rates.csv"
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(path))
    monkeypatch.setattr(fx, "FX_DATA_FILE", str(tmp_path / "fx.json"))
    closes = pd.DataFrame(
        {"USDCNY=X": [7.0, None], "USDJPY=X": [149.0, 150.0], "USDKRW=X": [1290, 1300]},
        index=pd.to_datetime([today() - timedelta(days=4), today()]),
    )
    monkeypatch.setattr(fx.yf, "download", lambda *a, **kw: pd.concat({"Close": closes}, axis=1))
    assert fx.fetch_forex_data()
    days = pd.date_range(today(), periods=2)
    rates = pd.read_csv(path, index_col="date", parse_dates=True)
    values = pd.DataFrame({"market_value": 100.0, "income": 0.0}, index=days)
    flows = pd.DataFrame(
        0.0, index=days, columns=["cashflow", "withdrawal", "contribution", "internal_cash"]
    )
    wealth = pd.Series(1.0, index=days)
    with pytest.raises(ValueError, match="FX"):
        daily_report(values, flows, rates, wealth)
    fx.update_fx_daily_csv(
        {"USD": 1, "CNY": 7.1, "JPY": 151, "KRW": 1301}, on_date=days[1].date().isoformat()
    )
    recovered = pd.read_csv(path, index_col="date", parse_dates=True)
    assert daily_report(values, flows, recovered, wealth).value_cny.tolist() == pytest.approx(
        [700, 710]
    )


def test_fx_observation_uses_latest_eligible_day_and_rejects_conflicting_quotes():
    from datetime import timedelta

    from scripts.data.fetch_forex import _observation

    now = today()
    past = now - timedelta(days=1)
    future = now + timedelta(days=1)
    prices = pd.Series([8.0, 7.0, 8.0, 99.0], index=pd.DatetimeIndex([now, past, now, future]))
    for rows in (prices, prices[::-1]):
        assert _observation(rows) == (8.0, now)

    conflict = prices.iloc[:3].copy()
    conflict.iloc[0] = 9
    for rows in (conflict, conflict[::-1]):
        assert _observation(rows) is None
    assert _observation(prices.iloc[-1:]) is None
    assert _observation(pd.Series([1], index=pd.DatetimeIndex([pd.NaT]))) is None


@pytest.mark.parametrize("reverse", [False, True])
def test_fx_backfill_does_not_replace_observed_close(tmp_path, monkeypatch, reverse):
    from datetime import date

    from scripts.data import fetch_forex as fx

    path = tmp_path / "fx.csv"
    path.write_text("date,USD,CNY\n2026-01-05,1,7\n2026-01-07,1,8\n")
    prices = pd.Series([7.0, 7.1], index=pd.date_range("2026-01-05", periods=2))
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(path))
    monkeypatch.setattr(
        fx, "_fetch_historical_close", lambda *_: prices[::-1] if reverse else prices
    )
    fx.backfill_missing_daily_rates(date(2026, 1, 8))
    saved = path.read_bytes()
    df = pd.read_csv(path)
    assert df["date"].tolist() == ["2026-01-05", "2026-01-06", "2026-01-07"]
    assert df.CNY.tolist() == [7.0, 7.1, 8.0]
    assert df.CNY_AGE.tolist() == [0, 0, 0]
    fx.backfill_missing_daily_rates(date(2026, 1, 8))
    assert path.read_bytes() == saved


def test_fx_backfill_skips_conflicting_day_and_its_carries(tmp_path, monkeypatch):
    from datetime import date

    from scripts.data import fetch_forex as fx

    path = tmp_path / "fx.csv"
    path.write_text("date,USD,CNY\n2026-01-05,1,7\n")
    prices = pd.Series(
        [7.1, 7.2, 7.3, 8.0],
        index=pd.DatetimeIndex(["2026-01-06", "2026-01-07", "2026-01-07", "2026-01-09"]),
    )
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(path))
    monkeypatch.setattr(fx, "_fetch_historical_close", lambda *_: prices)
    fx.backfill_missing_daily_rates(date(2026, 1, 11))
    df = pd.read_csv(path)
    assert df["date"].tolist() == ["2026-01-05", "2026-01-06", "2026-01-09", "2026-01-10"]
    assert df.CNY.tolist() == [7.0, 7.1, 8.0, 8.0]
    assert df.CNY_AGE.tolist() == [0, 0, 0, 1]


def test_older_quote_cannot_replace_a_fresher_same_day_snapshot(tmp_path, monkeypatch):
    from datetime import timedelta

    from scripts.data import fetch_forex as fx

    path = tmp_path / "fx.csv"
    snapshot = tmp_path / "fx.json"
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(path))
    monkeypatch.setattr(fx, "FX_DATA_FILE", str(snapshot))
    quotes = _make_close_df(["USDCNY=X", "USDJPY=X", "USDKRW=X"], [8, 150, 1300])
    quotes.index = pd.DatetimeIndex([today()])
    monkeypatch.setattr(fx.yf, "download", lambda *_a, **_kw: pd.concat({"Close": quotes}, axis=1))
    assert fx.fetch_forex_data()
    original = path.read_bytes(), snapshot.read_bytes()
    quotes.index = pd.DatetimeIndex([today() - timedelta(days=1)])
    quotes.iloc[0, 0] = 7
    assert not fx.fetch_forex_data()
    assert original == (path.read_bytes(), snapshot.read_bytes())


@pytest.mark.parametrize("value", [True, 0, -1, float("inf"), pd.NA])
def test_invalid_fx_observations_are_not_published(value):
    from scripts.data.fetch_forex import _observation

    assert _observation(pd.Series([value], index=pd.DatetimeIndex([today()]))) is None


@pytest.mark.parametrize("age", [0, 1, 0.5])
def test_backfill_after_existing_row_cannot_revert_to_an_older_quote(tmp_path, monkeypatch, age):
    from datetime import date

    from scripts.data import fetch_forex as fx

    path = tmp_path / "fx.csv"
    path.write_text(f"date,USD,CNY,CNY_AGE\n2026-01-05,1,7,0\n2026-01-08,1,8,{age}\n")
    prices = pd.Series([7.1], index=pd.DatetimeIndex(["2026-01-06"]))
    monkeypatch.setattr(fx, "FX_DAILY_RATES_FILE", str(path))
    monkeypatch.setattr(fx, "_fetch_historical_close", lambda *_: prices)
    fx.backfill_missing_daily_rates(date(2026, 1, 10))
    df = pd.read_csv(path).set_index("date")
    if age == 0.5:
        assert "2026-01-09" not in df.index
        return
    assert df.loc["2026-01-09", "CNY"] == 8.0
    assert df.loc["2026-01-09", "CNY_AGE"] == age + 1
