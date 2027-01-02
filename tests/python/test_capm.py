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


@pytest.mark.parametrize(("fee", "gain"), [(0.99, -1.99), (1.00, -2.00), (1.01, -2.01)])
def test_fifo_sale_consumes_lot_even_when_fees_exhaust_proceeds(monkeypatch, fee, gain):
    trades = pd.DataFrame(
        {
            "trade_date": pd.date_range("2026-01-05", periods=4),
            "security": ["ABC"] * 4,
            "order_type": ["Buy", "Sell", "Buy", "Sell"],
            "trade_value": [2, 1, 8, 11],
            "executed_price": [2, 1, 8, 11],
            "adjusted_quantity": [1] * 4,
            "fee": [0, fee, 0, 0],
        }
    )
    for size, expected in ((2, gain), (4, gain + 3)):
        monkeypatch.setattr(ratios.pd, "read_parquet", lambda _, n=size: trades.iloc[:n])
        _, stats = ratios.calculate_stats({"USD": 1})
        assert stats["currency_values"]["USD"]["realized_gain"] == pytest.approx(expected)
        assert stats["accounting"]["unmatchedDustSales"] == 0


def test_fifo_preserves_fractional_unit_cost_before_realized_gain_fx(monkeypatch):
    trades = pd.DataFrame(
        {
            "trade_date": ["2026-01-05", "2026-01-06"],
            "security": ["ABC", "ABC"],
            "order_type": ["Buy", "Sell"],
            "trade_value": [30, 36],
            "executed_price": [10, 12],
            "adjusted_quantity": [3, 3],
            "fee": [0.01, 0],
        }
    )
    monkeypatch.setattr(ratios.pd, "read_parquet", lambda _: trades)
    _, stats = ratios.calculate_stats({"USD": 1, "JPY": 150}, {"JPY": -898.50})
    values = stats["currency_values"]
    assert values["USD"]["realized_gain"] == pytest.approx(5.99, abs=1e-12)
    assert values["JPY"]["realized_gain"] == pytest.approx(898.50, abs=1e-10)


@pytest.mark.parametrize("count", [3, 30, 265])
def test_constant_excess_returns_have_no_sharpe_or_capm_but_defined_sortino(count):
    days = ratios.sessions(pd.Timestamp("2025-01-02").date(), pd.Timestamp("2026-03-01").date())
    dates = days[: count + 1].strftime("%Y-%m-%d")
    points = [{"date": day, "value": 1.0} for day in dates]
    raw = {symbol: dict.fromkeys(dates, 1.0) for symbol in ratios.CAPM_MARKETS}
    comparison = ratios.benchmark_comparison(points, raw, 0.04)
    if count == 3:
        assert comparison["status"] == "insufficient"
    else:
        assert comparison["status"] == "ok"
        for fit in comparison["portfolio"].values():
            assert fit["beta"] is fit["alpha"] is fit["alpha95"] is None
    table = ratios.calculate_ratios({"^LZ": points}, 0.04, comparison=comparison)
    row = next(line for line in table.splitlines() if "^LZ" in line)
    assert [cell.strip() for cell in row.split("|")[2:-1]] == [
        "N/A",
        "-15.875",
        "N/A",
        "N/A",
        "N/A",
        "N/A",
    ]


@pytest.mark.parametrize("carried", [True, False])
def test_year_end_observation_controls_annual_and_monitor_returns(tmp_path, carried):
    dates = ["2024-12-27", "2024-12-30", "2024-12-31", "2025-01-02"]
    benchmark = [
        {"date": d, "value": v, "carried": carried and i == 2}
        for i, (d, v) in enumerate(zip(dates, [1, 1.1, 1.1, 1.32], strict=True))
    ]
    series = {
        "^LZ": [{"date": d, "value": 1.0} for d in dates],
        "^GSPC": benchmark,
        "^N225": benchmark,
    }
    view = monitor_report.build_performance_summary(series, tmp_path / "ratios.txt")
    index = view["gspc"]
    assert index["retWtd"] == pytest.approx(0.32)
    for key in ("ret1d", "retMtd", "retYtd"):
        assert index[key] == (None if carried else pytest.approx(0.2))
    rows = ratios.calculate_annual_returns(series).splitlines()
    for year, observed in (("2024", "10.00%"), ("2025", "20.00%")):
        row = next(line for line in rows if year in line)
        assert [v.strip() for v in row.split("|")[2:-1]] == [
            "0.00%",
            "N/A" if carried else observed,
            observed,
        ]


def test_year_end_holiday_padding_preserves_missing_us_close():
    days = ["2023-12-28", "2023-12-29", "2023-12-31", "2024-12-31", "2025-01-02"]
    levels = [
        {"date": d, "value": v, "carried": i == 1}
        for i, (d, v) in enumerate(zip(days, [1, 1, 1, 1.2, 1.32], strict=True))
    ]
    table = ratios.calculate_annual_returns({"^DJI": levels})
    assert table.count("N/A") == 2
    assert "10.00%" in table


def test_stale_us_benchmark_is_not_shown_as_current_in_monitor(tmp_path):
    dates = ["2024-12-27", "2024-12-30", "2024-12-31"]
    series = {
        "^LZ": [{"date": d, "value": 1.0} for d in dates],
        "^GSPC": [
            {"date": dates[0], "value": 1.0},
            {"date": dates[1], "value": 1.1},
            {"date": dates[2], "value": 1.1, "carried": True},
        ],
    }
    view = monitor_report.build_performance_summary(series, tmp_path / "ratios.txt")
    assert view["lz"]["asOf"] == dates[-1]
    assert not view["gspc"]


def test_singular_market_regression_withholds_point_estimates_and_preserves_active_risk():
    index = pd.date_range("2025-01-02", periods=30)
    market = pd.Series([0.0, 1e-15] * 15, index=index)
    portfolio = pd.Series([0.02, -0.01] * 15, index=index)
    fit = ratios._matched_model(portfolio, market, 0)
    assert fit["beta"] is fit["alpha"] is fit["alpha95"] is None
    assert fit["info_ratio"] == pytest.approx(0.005 / np.std(portfolio, ddof=1) * np.sqrt(252))


def test_ill_conditioned_market_withholds_capm_and_preserves_information_ratio():
    dates = ratios.sessions(pd.Timestamp("2025-01-02").date(), pd.Timestamp("2025-03-01").date())
    days = dates[:31].strftime("%Y-%m-%d")
    levels = np.cumprod([1, *[1 + v for v in [0.0005, 0.0005 + 3e-12] * 15]])
    prices = dict(zip(days, levels, strict=True))
    points = [{"date": d, "value": 1.0} for d in days]
    report = ratios.benchmark_comparison(points, {k: prices for k in ratios.CAPM_MARKETS}, 0)
    active = 1 - levels[1:] / levels[:-1]
    expected = np.mean(active) / np.std(active, ddof=1) * np.sqrt(252)
    for fit in report["portfolio"].values():
        assert fit["beta"] is fit["alpha"] is fit["alpha95"] is None
        assert fit["info_ratio"] == pytest.approx(expected)


@pytest.mark.parametrize("missing", ["2023-12-29", "2024-12-31"])
def test_omitted_last_us_session_cannot_bridge_a_year_boundary(missing):
    end = pd.Timestamp(missing)
    days = pd.date_range(end - pd.Timedelta(days=3), f"{end.year+1}-01-02")
    points = [
        {"date": day.strftime("%Y-%m-%d"), "value": 1 if day.year == end.year else 1.2}
        for day in days
        if day != end
    ]
    text = ratios.calculate_annual_returns({"^GSPC": points, "^N225": points})
    rows = [
        [s.strip() for s in line.split("|")[2:-1]] for line in text.splitlines() if "| 20" in line
    ]
    assert rows == [["N/A", "0.00%"], ["N/A", "20.00%"]]


def test_hac_inverse_failure_does_not_publish_partial_capm(monkeypatch):
    def unavailable(_):
        raise np.linalg.LinAlgError("Singular matrix")

    monkeypatch.setattr(np.linalg, "inv", unavailable)
    market = pd.Series([0.02, -0.01] * 15)
    fit = ratios._matched_model(2 * market, market, 0)
    assert fit["beta"] is fit["alpha"] is fit["alpha95"] is None
    assert fit["info_ratio"] == pytest.approx(0.005 / np.std(market, ddof=1) * np.sqrt(252))


@pytest.mark.parametrize("index", [-1, -10])
def test_capm_includes_total_loss_without_dividing_by_zero(index):
    portfolio, raw, market, active = _fixture()
    portfolio[index]["value"] = 0.0
    active[index] = -1.0
    matched = np.ones(len(market), dtype=bool)
    if index != -1:
        matched[index + 1] = False
    beta, alpha = np.polyfit(market[matched], active[matched], 1)
    report = ratios.benchmark_comparison(portfolio, raw, 0)
    assert report["end"] == portfolio[-1]["date"]
    assert report["endLevel"] == portfolio[-1]["value"]
    fit = report["relative"]["^LZ"]
    assert fit["n"] == matched.sum()
    assert fit["beta"] == pytest.approx(beta)
    assert fit["alpha"] == pytest.approx(252 * alpha)
    raw["SPY"][portfolio[index]["date"]] = 0.0
    assert ratios.benchmark_comparison(portfolio, raw, 0)["n"] == matched.sum() - 1


@pytest.mark.parametrize("bad", [False, True, None, float("inf")])
def test_malformed_mark_cannot_be_a_total_loss(bad):
    portfolio, raw, _, _ = _fixture()
    portfolio[-1]["value"] = bad
    assert ratios.benchmark_comparison(portfolio, raw, 0)["n"] == 108
    assert ratios._compute_weekday_daily_returns(portfolio, wealth=True).size == 108
    assert ratios.compute_cagr(portfolio, 1, wealth=True) is None
    assert "N/A" in ratios.calculate_cagr({"^LZ": portfolio})
    assert "-100.00%" not in ratios.calculate_annual_returns({"^LZ": portfolio})
