"""Tests for historical portfolio valuation and FX alignment."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from scripts.data import backfill_portfolio_values as backfill


def test_load_market_value_reports_missing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    missing = tmp_path / "missing.parquet"
    monkeypatch.setattr(backfill, "MARKET_VALUE_PATH", missing)

    with pytest.raises(FileNotFoundError, match="Run step-04"):
        backfill.load_market_value()


def test_load_market_value_requires_named_value_column(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = tmp_path / "market.parquet"
    path.touch()
    monkeypatch.setattr(backfill, "MARKET_VALUE_PATH", path)
    monkeypatch.setattr(backfill.pd, "read_parquet", lambda _: pd.DataFrame({"value": [1.0]}))

    with pytest.raises(ValueError, match="market_value"):
        backfill.load_market_value()


def test_load_market_value_strips_timezone_and_sorts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = tmp_path / "market.parquet"
    path.touch()
    source = pd.DataFrame(
        {"market_value": [2.0, 1.0]},
        index=pd.DatetimeIndex(["2025-01-02", "2025-01-01"], tz="UTC"),
    )
    monkeypatch.setattr(backfill, "MARKET_VALUE_PATH", path)
    monkeypatch.setattr(backfill.pd, "read_parquet", lambda _: source.copy())

    result = backfill.load_market_value()

    assert result.index.tolist() == [pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-02")]
    assert result.tolist() == [1.0, 2.0]
    assert result.index.tz is None


def test_load_fx_history_reports_missing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", tmp_path / "missing.csv")

    with pytest.raises(FileNotFoundError, match="FX history file"):
        backfill.load_fx_history()


def test_load_fx_history_requires_date_column(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "fx.csv"
    path.write_text("USD,CNY,JPY,KRW\n1,7,150,1300\n", encoding="utf-8")
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", path)

    with pytest.raises(ValueError, match='date'):
        backfill.load_fx_history()


@pytest.mark.parametrize(
    "columns",
    [
        "date,CNY,JPY,KRW",
        "date,USD,JPY,KRW",
        "date,USD,CNY,KRW",
        "date,USD,CNY,JPY",
    ],
)
def test_load_fx_history_requires_each_currency_column(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, columns: str
):
    path = tmp_path / "fx.csv"
    path.write_text(f"{columns}\n2025-01-01,1,7,150\n", encoding="utf-8")
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", path)

    with pytest.raises(ValueError, match="missing required columns"):
        backfill.load_fx_history()


def test_load_fx_history_normalizes_headers_and_sorts_dates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = tmp_path / "fx.csv"
    path.write_text(
        " Date , usd , cny , jpy , krw \n"
        "2025-01-02,1,7.2,151,1310\n"
        "2025-01-01,1,7.1,150,1300\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", path)

    result = backfill.load_fx_history()

    assert result.index.tolist() == [pd.Timestamp("2025-01-01"), pd.Timestamp("2025-01-02")]
    assert result.columns.tolist() == ["USD", "CNY", "JPY", "KRW"]
    assert result.loc[pd.Timestamp("2025-01-02"), "CNY"] == pytest.approx(7.2)


@pytest.mark.parametrize("bad_rate", ["not-a-number", "0", "-1", "inf", ""])
def test_load_fx_history_rejects_non_positive_or_non_finite_rates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_rate: str
):
    path = tmp_path / "fx.csv"
    path.write_text(
        "date,USD,CNY,JPY,KRW\n2025-01-01,1,7.1,150,1300\n" f"2025-01-02,1,{bad_rate},150,1300\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", path)

    with pytest.raises(ValueError, match="finite positive"):
        backfill.load_fx_history()


def test_load_fx_history_rejects_duplicate_dates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "fx.csv"
    path.write_text(
        "date,USD,CNY,JPY,KRW\n" "2025-01-01,1,7.1,150,1300\n" "2025-01-01,1,7.2,151,1310\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(backfill, "FX_HISTORY_PATH", path)

    with pytest.raises(ValueError, match="duplicate dates"):
        backfill.load_fx_history()


def test_compute_portfolio_values_converts_each_currency_on_matching_dates():
    dates = pd.date_range("2025-01-01", periods=2)
    market_value = pd.Series([100.0, 120.0], index=dates)
    fx = pd.DataFrame(
        {
            "USD": [1.0, 1.0],
            "CNY": [7.0, 7.2],
            "JPY": [150.0, 151.0],
            "KRW": [1300.0, 1310.0],
        },
        index=dates,
    )

    result = backfill.compute_portfolio_values(market_value, fx)

    assert result.index.name == "date"
    assert result["value_usd"].tolist() == [100.0, 120.0]
    assert result["value_cny"].tolist() == [700.0, 864.0]
    assert result["value_jpy"].tolist() == [15000.0, 18120.0]
    assert result["value_krw"].tolist() == [130000.0, 157200.0]


def test_compute_portfolio_values_forward_fills_missing_calendar_days():
    portfolio_dates = pd.date_range("2025-01-03", periods=3)
    fx = pd.DataFrame(
        {
            "USD": [1.0, 1.0],
            "CNY": [7.0, 7.2],
            "JPY": [150.0, 151.0],
            "KRW": [1300.0, 1310.0],
        },
        index=pd.to_datetime(["2025-01-03", "2025-01-05"]),
    )

    result = backfill.compute_portfolio_values(
        pd.Series([100.0, 101.0, 102.0], index=portfolio_dates), fx
    )

    assert result["value_cny"].tolist() == pytest.approx([700.0, 707.0, 734.4])


def test_compute_portfolio_values_rejects_leading_fx_gap_instead_of_lookahead():
    dates = pd.date_range("2025-01-01", periods=2)
    market_value = pd.Series([100.0, 110.0], index=dates)
    fx = pd.DataFrame(
        {
            "USD": [1.0],
            "CNY": [7.0],
            "JPY": [150.0],
            "KRW": [1300.0],
        },
        index=pd.to_datetime(["2025-01-02"]),
    )

    with pytest.raises(ValueError, match="missing FX rates"):
        backfill.compute_portfolio_values(market_value, fx)


def test_compute_portfolio_values_rejects_currency_with_no_rates():
    dates = pd.date_range("2025-01-01", periods=3)
    fx = pd.DataFrame(
        {
            "USD": [1.0, 1.0],
            "CNY": [float("nan"), float("nan")],
            "JPY": [150.0, 151.0],
            "KRW": [1300.0, 1310.0],
        },
        index=dates[[0, 2]],
    )

    with pytest.raises(ValueError, match="missing FX rates"):
        backfill.compute_portfolio_values(pd.Series([100.0] * 3, index=dates), fx)


@pytest.mark.parametrize("bad_rate", [0.0, -1.0, float("inf")])
def test_compute_portfolio_values_rejects_invalid_aligned_rates(bad_rate: float):
    date = pd.Timestamp("2025-01-01")
    market_value = pd.Series([100.0], index=[date])
    fx = pd.DataFrame(
        {"CNY": [bad_rate], "JPY": [150.0], "KRW": [1300.0]},
        index=[date],
    )

    with pytest.raises(ValueError, match="non-positive or non-finite FX rates"):
        backfill.compute_portfolio_values(market_value, fx)


def test_main_dry_run_writes_preview_without_replacing_final_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    output = tmp_path / "history.csv"
    preview = output.with_suffix(".preview.csv")
    output.write_text("keep-existing\n", encoding="utf-8")
    monkeypatch.setattr(backfill, "OUTPUT_PATH", output)
    monkeypatch.setattr(
        backfill,
        "load_market_value",
        lambda: pd.Series([100.0], index=pd.to_datetime(["2025-01-01"])),
    )
    fx = pd.DataFrame(
        {"USD": [1.0], "CNY": [7.0], "JPY": [150.0], "KRW": [1300.0]},
        index=pd.to_datetime(["2025-01-01"]),
    )
    monkeypatch.setattr(backfill, "load_fx_history", lambda: fx)
    monkeypatch.setattr("sys.argv", ["backfill_portfolio_values", "--dry-run"])

    backfill.main()

    assert preview.exists()
    assert output.read_text(encoding="utf-8") == "keep-existing\n"
    assert "Dry run wrote full preview" in capsys.readouterr().out


def test_main_normal_run_writes_final_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    output = tmp_path / "history.csv"
    monkeypatch.setattr(backfill, "OUTPUT_PATH", output)
    monkeypatch.setattr(
        backfill,
        "load_market_value",
        lambda: pd.Series([100.0], index=pd.to_datetime(["2025-01-01"])),
    )
    fx = pd.DataFrame(
        {"USD": [1.0], "CNY": [7.0], "JPY": [150.0], "KRW": [1300.0]},
        index=pd.to_datetime(["2025-01-01"]),
    )
    monkeypatch.setattr(backfill, "load_fx_history", lambda: fx)
    monkeypatch.setattr("sys.argv", ["backfill_portfolio_values"])

    backfill.main()

    saved = pd.read_csv(output)
    assert saved.loc[0, "value_cny"] == pytest.approx(700.0)
    assert "Wrote backfilled portfolio values" in capsys.readouterr().out
