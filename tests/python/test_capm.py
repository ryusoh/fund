"""Pairwise timing and benchmark-basis checks for the nightly CAPM report."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import monitor_report
from scripts.ratios import calculate_ratios as ratios


def _fixture():
    days = (
        ratios.sessions(pd.Timestamp("2025-01-02").date(), pd.Timestamp("2025-07-01").date())[:110]
        .strftime("%Y-%m-%d")
        .tolist()
    )
    rng = np.random.default_rng(180)
    market = rng.normal(0.00025, 0.013, 109)
    active = 0.0002 + 1.2 * market + rng.normal(0, 0.003, 109)

    def levels(r):
        return dict(zip(days, np.r_[1.0, np.cumprod(1 + r)].tolist(), strict=True))

    raw = {t: levels(market) for t in ("IVV", "VOO", "SPY")}
    raw["^GSPC"] = levels(market - 0.0001)
    portfolio = [{"date": d, "value": v} for d, v in levels(active).items()]
    return portfolio, raw, market, active


def test_paired_alpha_matches_independent_bartlett_intercept_variance(tmp_path):
    portfolio, raw, market, active = _fixture()
    report = ratios.benchmark_comparison(portfolio, raw, 0.0)
    fit = report["relative"]["^LZ"]
    x, y = np.asarray(market), np.asarray(active)
    beta, alpha = np.polyfit(x, y, 1)
    residual = y - beta * x - alpha
    # The first row of the pseudoinverse maps each observation to the intercept.
    influence = residual * (1 / len(x) - x.mean() * (x - x.mean()) / np.sum((x - x.mean()) ** 2))
    variance = influence @ influence + 2 * sum(
        (1 - j / 22) * (influence[j:] @ influence[:-j]) for j in range(1, 22)
    )
    margin = 1.96 * np.sqrt(variance * len(x) / (len(x) - 2))
    assert fit["n"] == 109 and fit["beta"] == pytest.approx(beta)
    assert fit["alpha"] == pytest.approx(252 * alpha)
    assert fit["alpha95"] == pytest.approx([(alpha - margin) * 252, (alpha + margin) * 252])
    assert report["portfolio"]["^GSPC"]["alpha"] > fit["alpha"]
    table = ratios.calculate_ratios({"^LZ": portfolio}, 0, comparison=report)
    assert "price index" in table and "adjusted ETF" in table and "Newey-West" in table
    assert "All four intervals include zero" in table
    path = tmp_path / "ratios.txt"
    path.write_text(table)
    (tmp_path / "capm.json").write_text(json.dumps(report))
    summary = monitor_report.build_performance_summary({"^LZ": portfolio}, path)
    assert "adjusted SPY" in " ".join(monitor_report._render_performance_lines(summary))
    later = [*portfolio, {"date": "2026-01-01", "value": 1.2}]
    stale = monitor_report.build_performance_summary({"^LZ": later}, path)
    assert stale["capm"] == {} and stale["ratios"]["alpha"] == "N/A"
    with pytest.raises(ValueError, match="unique"):
        ratios.benchmark_comparison(portfolio + portfolio[-1:], raw, 0)


def test_comparison_lines_align_estimates_to_widest_label():
    report = {
        "status": "ok",
        "n": 100,
        "start": "2025-01-02",
        "end": "2025-07-01",
        "lags": 21,
        "portfolio": {
            "SPY": {"alpha": 0.0481, "alpha95": [-0.0283, 0.1245]},
            "IVV": {"alpha": 0.0462, "alpha95": [-0.0301, 0.1224]},
            "VOO": {"alpha": 0.0457, "alpha95": None},
            "^GSPC": {"alpha": 0.0619, "alpha95": [-0.0146, 0.1384]},
            "^LONGER": {"alpha": 0.05, "alpha95": [-0.01, 0.11]},
        },
    }
    labels = [
        "SPY (adjusted ETF)",
        "IVV (adjusted ETF)",
        "VOO (adjusted ETF)",
        "^GSPC (price index)",
        "^LONGER (price index)",
    ]
    estimates = [
        "+4.81% [-2.83%, +12.45%]",
        "+4.62% [-3.01%, +12.24%]",
        "N/A",
        "+6.19% [-1.46%, +13.84%]",
        "+5.00% [-1.00%, +11.00%]",
    ]
    notes = ratios._comparison_lines(report)
    rows = notes[2:7]
    width = len(max(labels, key=len))
    assert len(rows) == len(labels)
    for row, label, estimate in zip(rows, labels, estimates, strict=True):
        assert row == f"{label.ljust(width)}  {estimate}"
        assert row.index(estimate) == width + 2

    # Removing the longest label re-tightens every remaining row to the same column.
    del report["portfolio"]["^LONGER"]
    tight_width = len("^GSPC (price index)")
    tighter = ratios._comparison_lines(report)[2:6]
    for row, label, estimate in zip(tighter, labels[:4], estimates[:4], strict=True):
        assert row == f"{label.ljust(tight_width)}  {estimate}"
        assert row.index(estimate) == tight_width + 2

    # Unavailable report path is unchanged.
    unavailable = ratios._comparison_lines({"status": "insufficient"})
    assert unavailable == ["Matched SPY returns unavailable. Relative statistics withheld."]


def test_no_stale_proxy_tail_or_mismatched_gap_and_no_implicit_price_fallback():
    portfolio, raw, *_ = _fixture()
    raw["VOO"].pop(portfolio[-1]["date"])
    raw["SPY"].pop(portfolio[35]["date"])
    report = ratios.benchmark_comparison(portfolio, raw, 0)
    assert report["end"] == portfolio[-2]["date"]
    assert {r["n"] for r in report["portfolio"].values()} == {106}
    assert ratios.benchmark_comparison(portfolio[:20], raw, 0)["status"] == "insufficient"
    del raw["SPY"]
    missing = ratios.benchmark_comparison(portfolio, raw, 0)
    assert "withheld" in ratios.calculate_ratios({"^LZ": portfolio}, 0, comparison=missing)
    assert ratios._matched_model(pd.Series([0.0, 0.0]), pd.Series([0.0, 0.0]), 0)["alpha95"] is None


def test_rf_uses_only_rates_known_before_the_observation_and_fx_uses_asof():
    rates = pd.Series([0.02, 0.05], index=pd.to_datetime(["2026-01-06", "2026-01-09"]))
    dates = pd.to_datetime(["2026-01-05", "2026-01-08", "2026-01-09", "2026-01-12"])
    rf = ratios._resolve_daily_rf(dates, rates)
    np.testing.assert_allclose(rf * 252, [0.04, 0.02, 0.02, 0.05])
    assert ratios._prior_fx(rates, dates[1:]).tolist() == [0.02, 0.05, 0.05]
    with pytest.raises(ValueError, match="FX"):
        ratios._prior_fx(rates, dates)


def test_currency_move_without_external_cash_does_not_revalue_past_contributions():
    days = pd.to_datetime(["2024-02-01", "2024-02-02", "2024-02-02", "2024-02-05"])
    usd = pd.DataFrame({"amount": [100, 120, 90, 90], "netAmount": [100, 20, -30, 0]}, index=days)
    rates = pd.Series([7, 8, 9], index=days.unique())
    converted = ratios._convert_contributions(usd, rates)
    assert converted["netAmount"].tolist() == [700, 160, -240, 0]
    assert converted["amount"].tolist() == [700, 860, 620, 620]
    assert usd["amount"].tolist() == [100, 120, 90, 90]


def test_net_contributions_exclude_reinvestment_and_fifo_charges_fees(monkeypatch):
    trades = pd.DataFrame(
        {
            "trade_date": ["2024-01-02", "2024-01-03", "2024-01-04"],
            "security": ["ABC"] * 3,
            "order_type": ["Buy", "Buy", "Sell"],
            "trade_value": [100, 15, 120],
            "executed_price": [10, 15, 12],
            "adjusted_quantity": [10, 1, 10],
            "fee": [1, 0, 2],
            "cashflow_type": ["External", "Internal", "External"],
        }
    )
    monkeypatch.setattr(ratios.pd, "read_parquet", lambda _: trades)
    _, stats = ratios.calculate_stats({"USD": 1})
    amounts = stats["currency_values"]["USD"]
    assert amounts["net_contributions"] == -17
    assert amounts["realized_gain"] == pytest.approx(17)
    rows = ratios.contribution_rows(trades, pd.Timestamp("2024-01-05"))
    assert rows[-1]["tradeDate"] == "2024-01-05"
    assert rows[-1]["amount"] == -17
    assert [r["netAmount"] for r in rows if r["orderType"] != "padding"] == [101, -118]
    with pytest.raises(ValueError, match="final settled"):
        ratios.contribution_rows(trades, pd.Timestamp("2024-01-01"))


def test_last_settled_basket_contains_only_held_closing_prices(tmp_path, monkeypatch):
    index = pd.date_range("2024-01-02", periods=2)
    monkeypatch.setattr(ratios, "DATA_DIR", tmp_path)
    (tmp_path / "historical_prices.json").write_text(
        json.dumps({"^GSPC": {"2024-01-02": 100, "2024-01-03": 110}})
    )
    pd.DataFrame({"twrr": [1, 1.1]}, index=index).to_parquet(tmp_path / "twrr_series.parquet")
    marks = tmp_path / "checkpoints" / "holding_closes.json"
    marks.parent.mkdir()
    marks.write_text(json.dumps({"ETF": {"2024-01-03": 10}, "SOLD": {"2024-01-02": 20}}))
    portfolio = ratios.get_performance_series()["^LZ"]
    assert "closingWeights" not in portfolio[-1]
    pd.DataFrame({"ETF": [0, 2]}, index=index).to_parquet(marks.with_name("holdings_daily.parquet"))
    portfolio = ratios.get_performance_series()["^LZ"]
    assert portfolio[-1]["closingWeights"] == {"ETF": 1.0}
    assert "closingPrices" not in portfolio[0]
    assert portfolio[-1]["closingPrices"] == {"ETF": 10}


def test_monitor_counts_only_groups_registered_and_scorable_by_cutoff():
    from datetime import date

    event = dict(
        registered_date="2024-03-01",
        outcome_available_date="2024-03-03",
        resolved_date="2024-03-04",
        resolved=True,
        probability=0.8,
        outcome=True,
        independenceGroup="event",
    )
    predictions = [
        event,
        event,
        dict(event, resolved_date="2024-04-05"),
        dict(event, resolved=False),
        dict(event, registered_date="2024-06-01", resolved=False),
        dict(event, id="checkpoint:ABC", resolved=False),
    ]
    pulse = monitor_report.build_calibration_pulse(
        {"ABC": {"predictions": predictions}}, date(2024, 3, 5), 0
    )
    assert pulse["brierScore"] == 0.04 and pulse["independentGroups"] == 1
    # A resolution recorded on April 5 is still open at the March cutoff.
    assert pulse["resolved"] == 2 and pulse["open"] == 2
    predictions[2] = dict(event, resolved=False)
    assert pulse == monitor_report.build_calibration_pulse(
        {"ABC": {"predictions": predictions}}, date(2024, 3, 5), 0
    )


def test_holiday_start_never_promotes_a_future_quote_to_inception(tmp_path, monkeypatch):
    days = pd.date_range("2022-01-01", "2024-01-01")
    monkeypatch.setattr(ratios, "DATA_DIR", tmp_path)
    pd.DataFrame({"^HSI": [100] * 730 + [121]}, index=days).to_parquet(
        tmp_path / "historical_prices.parquet"
    )
    pd.DataFrame({"twrr": np.linspace(1, 1.1, len(days))}, index=days).to_parquet(
        tmp_path / "twrr_series.parquet"
    )
    raw = {"^HSI": {"2023-01-01": 100, "2024-01-01": 121}}
    (tmp_path / "historical_prices.json").write_text(json.dumps(raw))
    series = ratios.get_performance_series()
    assert series["^HSI"][0] == {"date": "2023-01-01", "value": 1.0}
    assert len(series["^HSI"]) == 366
    assert "21.02%" in ratios.calculate_cagr(series)
    assert "^HSI 2023-01-01" in ratios.calculate_cagr(series)


def test_index_rebasing_rejects_bad_observations_and_never_fills_from_tomorrow():
    dates = pd.date_range("2025-05-06", periods=3)
    values = pd.Series([91, 95], index=dates[:2])
    expected = [1, 95 / 91, 95 / 91]
    assert ratios.index_growth(values, dates).tolist() == expected
    assert ratios.index_growth(values, dates - pd.Timedelta(days=10)).empty
    assert ratios.index_growth(values * float("nan"), dates).empty
    with pytest.raises(ValueError, match="Invalid index quotes"):
        ratios.index_growth(-values, dates)


def test_missing_index_close_cannot_collapse_two_sessions_to_one():
    portfolio, raw, *_ = _fixture()
    raw["^GSPC"].pop(portfolio[40]["date"])
    assert ratios.benchmark_comparison(portfolio, raw, 0)["n"] == 107
    rates = pd.Series([0.08], index=pd.to_datetime(["2026-01-02"]))
    daily = ratios._resolve_daily_rf(pd.to_datetime(["2026-01-09", "2026-01-12"]), rates)
    np.testing.assert_allclose(daily * 252, [0.08, 0.04])


def test_display_carry_never_becomes_a_return_or_a_dated_index_move(tmp_path, monkeypatch):
    days = pd.date_range("2026-01-16", "2026-01-23")
    monkeypatch.setattr(ratios, "DATA_DIR", tmp_path)
    pd.DataFrame({"twrr": np.ones(len(days))}, index=days).to_parquet(
        tmp_path / 'twrr_series.parquet'
    )
    raw = {"^GSPC": {"2026-01-16": 100, "2026-01-20": 102, "2026-01-22": 110, "2026-01-23": 111}}
    (tmp_path / "historical_prices.json").write_text(json.dumps(raw))
    series = ratios.get_performance_series()["^GSPC"]
    assert [p["date"] for p in series if p.get("carried")] == ["2026-01-21"]
    changes = ratios._compute_weekday_daily_returns(series)
    assert changes.index.tolist() == [days[4], days[-1]]
    np.testing.assert_allclose(changes, [0.02, 111 / 110 - 1])
    points = monitor_report._series_points({"^GSPC": series[:-1]}, "^GSPC")
    assert monitor_report._compute_series_metrics(points)["ret1d"] is None
