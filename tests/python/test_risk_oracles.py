"""Hand-computable controls for the numbers returned by financial reports."""

import math
import statistics
from datetime import date

import numpy as np
import pytest

from scripts.analysis import portfolio_kelly as portfolio
from scripts.analysis import risk_alerts, valuation_risk, xbrl_fundamentals
from scripts.analysis.belief_gap import _compute_valuation_summary, _extract_model_inputs
from scripts.analysis.factor_attribution import run_factor_regression
from scripts.utils.market_sessions import sessions
from scripts.utils.sharpe_stats import compute_probabilistic_sharpe


def test_portfolio_statistics_keep_units_and_lower_tail():
    returns = [-0.2] + [0.02] * 19
    gross = np.column_stack((1 + np.array(returns), np.ones(20)))
    report = portfolio._portfolio_stats(gross, np.array([1.0, 0.0]), ["A"], 0.3)
    assert report["dailyCvar95"] == pytest.approx(-0.20)
    assert report["annualizedVol"] == pytest.approx(
        statistics.stdev(returns) * math.sqrt(252), abs=5e-7
    )
    assert report["expectedGeoCagr"] == pytest.approx((0.8 * 1.02**19) ** (252 / 20) - 1, abs=5e-7)


def test_tail_weights_interpolate_only_the_next_observation():
    returns = np.array([-0.2, -0.1, 0.1, 0.2])
    for sample in (returns, returns[::-1]):
        shortfall = portfolio.compute_daily_cvar(sample, 0.4)
        assert shortfall == pytest.approx((-0.2 - 0.6 * 0.1) / 1.6)
        assert min(returns) <= shortfall <= -0.1


def test_equity_weights_drive_correlation_and_portfolio_alert():
    r = np.tile([0.01, -0.01], 25)
    matrix = np.column_stack((r, r, -r))
    weights = [0.49, 0.49, 0.02]
    expected = (0.49**2 - 2 * 0.49 * 0.02) / (0.49**2 + 2 * 0.49 * 0.02)
    assert portfolio._weighted_avg_corr(matrix, np.array(weights + [0.0])) == pytest.approx(
        expected
    )
    days = sessions(date(2025, 1, 1), date(2025, 4, 30))[:51]
    history = {
        s: dict(
            zip(
                days.strftime("%Y-%m-%d"),
                100 * np.r_[1.0, np.cumprod(1 + matrix[:, i])],
                strict=True,
            )
        )
        for i, s in enumerate("ABC")
    }
    reports = [dict(symbol=s, currentWeight=w) for s, w in zip("ABC", weights, strict=True)]
    alerts = risk_alerts.evaluate_correlation_alerts(reports, history, {}, {})
    assert any(a["id"] == "CORR_PORTFOLIO_AVG" and a["severity"] == "CRITICAL" for a in alerts)


def test_warning_includes_an_exact_binary_threshold():
    series = {"^LZ": [{"date": "2026-01-05", "value": 1.0}, {"date": "2026-01-06", "value": 0.75}]}
    policy = {"portfolioDrawdown": {"warn": 0.25, "critical": 0.4}}
    flags = risk_alerts.evaluate_portfolio_drawdown_alerts(series, policy)
    assert [a["severity"] for a in flags] == ["WARN"]


def test_only_running_peaks_count_and_risk_is_annual():
    report = valuation_risk._stats([1.0, 1.1, 1.32], [], [])
    assert report["maxDrawdown"] == 0
    assert report["annualVolatility"] == pytest.approx(math.sqrt(252 * 0.005))


def test_residual_risk_consumes_one_degree_per_fitted_coefficient():
    # Orthogonal factor and residual sign patterns, including an intercept.
    x = np.array([1.0, 1.0, -1.0, -1.0])
    y = 0.1 * x + np.array([0.01, -0.01, 0.01, -0.01])
    result = run_factor_regression(y, x, ["X"])
    assert result["resid_vol_annual"] == pytest.approx(math.sqrt(12 * 0.0004 / 2))


def test_psr_annual_benchmark_and_pearson_kurtosis():
    # Equal mass at the two endpoints gives skew 0 and Pearson kurtosis 1.
    sample = [-0.01, 0.03] * 3
    score = compute_probabilistic_sharpe(sample, benchmark_sr_annual=1, periods_per_year=12)
    sr = 0.01 / math.sqrt(0.02**2 * 6 / 5)
    assert score["psr"] == pytest.approx(
        statistics.NormalDist().cdf((sr - 1 / math.sqrt(12)) * math.sqrt(5))
    )


def test_price_band_and_weight_cap():
    cfg = dict(
        market=dict(price=100, eps=4),
        model=dict(preferences=dict(horizon=1, targetCagr=0.12, kellyScale=0.5)),
        risk=dict(volatility=0.15),
        position=dict(constraints=dict(maxWeight=0.30)),
    )
    inputs = _extract_model_inputs(cfg, 100.0)
    states = [dict(prob=1.0, terminalTotalValue=160.0, multiple=1.6, totalReturnCagr=0.6)]
    summary = _compute_valuation_summary(states, inputs)
    assert summary["recommendedWeight"] == pytest.approx(0.3)
    assert summary["bands"]["strongBuy"] == pytest.approx(160 / 1.17)


def test_pe_lookback_includes_the_left_boundary():
    grid = [dict(d=f"2026-01-0{i+5}", c=(i + 1) * 10) for i in range(4)]
    rows = xbrl_fundamentals.compute_pit_pe_reference_bands(
        grid,
        [dict(d="2026-01-05", v=1)],
        target_dates=["2026-01-08"],
        lookback_days=3,
        min_samples=4,
    )
    assert [r["median"] for r in rows] == [25]
