"""Tests for historical currency-rate retrieval."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from scripts.data import fetch_fx_history as fetcher


class _FixedDateTime(datetime):
    @classmethod
    def now(cls, tz: Any = None) -> _FixedDateTime:
        return cls(2026, 12, 13, tzinfo=timezone.utc)


def test_determine_date_range_uses_explicit_start_and_current_utc_date(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(fetcher, "datetime", _FixedDateTime)

    assert fetcher.determine_date_range("2020-04-03") == ("2020-04-03", "2026-12-13")


def test_determine_date_range_defaults_to_five_years_from_month_start(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(fetcher, "datetime", _FixedDateTime)

    assert fetcher.determine_date_range(None) == ("2021-12-01", "2026-12-13")


def test_fetch_rates_requests_all_expected_symbols_with_same_range(
    monkeypatch: pytest.MonkeyPatch,
):
    requested: list[Any] = []

    class FakeTicker:
        def __init__(self, symbol: str):
            requested.append(symbol)

        def history(self, **kwargs: Any) -> pd.DataFrame:
            requested.append(kwargs)
            return pd.DataFrame({"Close": [7.0]}, index=pd.to_datetime(["2025-01-02"]))

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    fetcher.fetch_rates("2025-01-01", "2025-02-01")

    assert requested[::2] == ["CNY=X", "JPY=X", "KRW=X"]
    assert all(
        call == {"start": "2025-01-01", "end": "2025-02-01", "interval": "1d", "actions": False}
        for call in requested[1::2]
    )


def test_fetch_rates_accepts_adj_close_without_close_column(
    monkeypatch: pytest.MonkeyPatch,
):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame({"Adj Close": [7.25]}, index=pd.to_datetime(["2025-01-02"]))

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    result = fetcher.fetch_rates("2025-01-01", "2025-02-01")

    assert result.loc[pd.Timestamp("2025-01-02"), "CNY"] == pytest.approx(7.25)


def test_fetch_rates_prefers_adjusted_close_when_both_columns_exist(
    monkeypatch: pytest.MonkeyPatch,
):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame(
                {"Close": [8.0], "Adj Close": [7.5]}, index=pd.to_datetime(["2025-01-02"])
            )

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    result = fetcher.fetch_rates("2025-01-01", "2025-02-01")

    assert result.loc[pd.Timestamp("2025-01-02"), "CNY"] == pytest.approx(7.5)


def test_fetch_rates_rejects_missing_close_column(monkeypatch: pytest.MonkeyPatch):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame({"Open": [7.0]}, index=pd.to_datetime(["2025-01-02"]))

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    with pytest.raises(ValueError, match="Missing Close data for CNY=X"):
        fetcher.fetch_rates("2025-01-01", "2025-02-01")


def test_fetch_rates_rejects_empty_response(monkeypatch: pytest.MonkeyPatch):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    with pytest.raises(ValueError, match="Missing Close data"):
        fetcher.fetch_rates("2025-01-01", "2025-02-01")


@pytest.mark.parametrize("rates", [[], [float("nan"), float("nan")]])
def test_fetch_rates_rejects_empty_or_all_missing_quotes(
    monkeypatch: pytest.MonkeyPatch, rates: list[float]
):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame(
                {"Close": rates}, index=pd.date_range("2025-01-02", periods=len(rates))
            )

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    with pytest.raises(ValueError, match="Missing FX rates for CNY=X"):
        fetcher.fetch_rates("2025-01-01", "2025-02-01")


def test_fetch_rates_rejects_nonnumeric_provider_values(monkeypatch: pytest.MonkeyPatch):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame({"Close": ["not-a-rate"]}, index=pd.to_datetime(["2025-01-02"]))

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    with pytest.raises(ValueError, match="Invalid FX rates for CNY=X"):
        fetcher.fetch_rates("2025-01-01", "2025-02-01")


@pytest.mark.parametrize("bad_rate", [0.0, -1.0, float("inf")])
def test_fetch_rates_rejects_non_positive_or_non_finite_quotes(
    monkeypatch: pytest.MonkeyPatch, bad_rate: float
):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return pd.DataFrame({"Close": [bad_rate]}, index=pd.to_datetime(["2025-01-02"]))

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    with pytest.raises(ValueError, match="finite and positive"):
        fetcher.fetch_rates("2025-01-01", "2025-02-01")


def test_fetch_rates_strips_timezone_and_uses_union_of_currency_dates(
    monkeypatch: pytest.MonkeyPatch,
):
    frames = {
        "CNY=X": pd.DataFrame({"Close": [7.0]}, index=pd.DatetimeIndex(["2025-01-02"], tz="UTC")),
        "JPY=X": pd.DataFrame({"Close": [150.0]}, index=pd.DatetimeIndex(["2025-01-03"], tz="UTC")),
        "KRW=X": pd.DataFrame(
            {"Close": [1300.0]}, index=pd.DatetimeIndex(["2025-01-02"], tz="UTC")
        ),
    }

    class FakeTicker:
        def __init__(self, symbol: str):
            self.symbol = symbol

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            return frames[self.symbol]

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    result = fetcher.fetch_rates("2025-01-01", "2025-02-01")

    assert result.index.tolist() == [pd.Timestamp("2025-01-02"), pd.Timestamp("2025-01-03")]
    assert result.index.tz is None
    assert result["USD"].tolist() == [1.0, 1.0]
    assert pd.isna(result.loc[pd.Timestamp("2025-01-03"), "CNY"])


def test_fetch_rates_does_not_hide_provider_failure(monkeypatch: pytest.MonkeyPatch):
    class FakeTicker:
        def __init__(self, _symbol: str):
            pass

        def history(self, **_kwargs: Any) -> pd.DataFrame:
            raise RuntimeError("provider unavailable")

    monkeypatch.setattr(fetcher.yf, "Ticker", FakeTicker)

    with pytest.raises(RuntimeError, match="provider unavailable"):
        fetcher.fetch_rates("2025-01-01", "2025-02-01")


def test_main_honors_start_and_end_and_writes_six_decimal_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    output = tmp_path / "fx.csv"
    calls = []
    monkeypatch.setattr(fetcher, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fetcher, "FX_PATH", output)

    def fake_fetch_rates(start: str, end: str) -> pd.DataFrame:
        calls.append((start, end))
        return pd.DataFrame(
            {"USD": [1.0], "CNY": [7.123456789], "JPY": [150.0], "KRW": [1300.0]},
            index=pd.to_datetime(["2025-01-02"]),
        )

    monkeypatch.setattr(fetcher, "fetch_rates", fake_fetch_rates)
    monkeypatch.setattr(
        "sys.argv", ["fetch_fx_history", "--start", "2025-01-01", "--end", "2025-01-31"]
    )

    fetcher.main()

    assert calls == [("2025-01-01", "2025-01-31")]
    assert "7.123457" in output.read_text(encoding="utf-8")
    assert "Wrote FX history" in capsys.readouterr().out
