"""Property-based mathematical invariant tests for valuation, GH-7 Kelly, and BRB solvers."""

from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scripts.analysis import portfolio_kelly, sync_configs
from scripts.analysis.kelly_math import (
    _brb_lambda,
    _brb_moment,
    _expand_gh7_states,
    _kelly_derivative,
    _upper_fraction_bound,
    compute_brb_drawdown_bound,
    solve_brb_kelly,
    solve_gh7_kelly,
)


@st.composite
def _normalized_probs(draw: st.DrawFn, min_size: int = 1, max_size: int = 5) -> list[float]:
    weights = draw(st.lists(st.integers(1, 100), min_size=min_size, max_size=max_size))
    total = float(sum(weights))
    probs = [w / total for w in weights]
    probs[-1] = max(0.0, 1.0 - sum(probs[:-1]))
    return probs


@st.composite
def _scenario_returns_strategy(
    draw: st.DrawFn, min_size: int = 1, max_size: int = 5
) -> list[tuple[float, float]]:
    probs = draw(_normalized_probs(min_size=min_size, max_size=max_size))
    rets = draw(
        st.lists(
            st.floats(-0.75, 1.5, allow_nan=False, allow_infinity=False),
            min_size=len(probs),
            max_size=len(probs),
        )
    )
    return list(zip(probs, rets, strict=True))


@st.composite
def _valid_config_strategy(draw: st.DrawFn) -> dict[str, Any]:
    probs = draw(_normalized_probs(min_size=1, max_size=4))
    scenarios: list[dict[str, Any]] = []
    for idx, prob in enumerate(probs):
        eps_cagr = draw(st.floats(-0.35, 0.50, allow_nan=False, allow_infinity=False))
        exit_pe = draw(st.floats(3.0, 60.0, allow_nan=False, allow_infinity=False))
        scenarios.append(
            {
                "id": f"s{idx}",
                "name": f"Scenario {idx}",
                "prob": prob,
                "growth": {"epsCagr": eps_cagr},
                "valuation": {"exitPe": exit_pe},
            }
        )
    return {
        "symbol": "HYP",
        "model": {
            "preferences": {
                "horizon": draw(st.integers(1, 15)),
                "kellyScale": draw(st.floats(0.0, 1.0, allow_nan=False, allow_infinity=False)),
                "riskFreeRate": draw(st.floats(0.0, 0.10, allow_nan=False, allow_infinity=False)),
            }
        },
        "market": {
            "price": draw(st.floats(1.0, 1000.0, allow_nan=False, allow_infinity=False)),
            "eps": draw(st.floats(0.1, 100.0, allow_nan=False, allow_infinity=False)),
            "dividendYield": draw(st.floats(0.0, 30.0, allow_nan=False, allow_infinity=False)),
        },
        "risk": {
            "volatility": draw(st.floats(0.0, 0.9, allow_nan=False, allow_infinity=False)),
        },
        "scenarios": scenarios,
    }


def _expected_log_utility(states: list[tuple[float, float]], rate: float, fraction: float) -> float:
    return sum(prob * math.log(1.0 + rate + fraction * (ret - rate)) for prob, ret in states)


@given(
    scenarios=_scenario_returns_strategy(),
    sigma=st.floats(0.0, 0.9, allow_nan=False, allow_infinity=False),
    rf=st.floats(0.0, 0.12, allow_nan=False, allow_infinity=False),
    cap=st.floats(0.0, 2.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=40, derandomize=True, database=None, deadline=None)
def test_gh7_kelly_bounds_and_foc_optimality(
    scenarios: list[tuple[float, float]],
    sigma: float,
    rf: float,
    cap: float,
) -> None:
    f_star = solve_gh7_kelly(scenarios, sigma, risk_free_rate=rf, cap=cap)
    assert f_star is not None and math.isfinite(f_star)
    assert 0.0 <= f_star <= cap + 1e-12

    if cap == 0.0:
        assert f_star == 0.0
        return

    states = _expand_gh7_states(scenarios, sigma)
    assert states is not None
    hi = _upper_fraction_bound(states, rf, cap)

    if f_star == 0.0:
        assert _kelly_derivative(states, rf, 0.0) <= 1e-9
    elif abs(f_star - hi) <= 1e-7:
        assert _kelly_derivative(states, rf, hi) >= -1e-6
    else:
        assert abs(_kelly_derivative(states, rf, f_star)) < 1e-5
        u_star = _expected_log_utility(states, rf, f_star)
        f_lo = max(0.0, f_star - 1e-4)
        f_hi = min(hi, f_star + 1e-4)
        assert u_star >= _expected_log_utility(states, rf, f_lo) - 1e-12
        assert u_star >= _expected_log_utility(states, rf, f_hi) - 1e-12


@given(
    scenarios=_scenario_returns_strategy(),
    sigma=st.floats(0.0, 0.6, allow_nan=False, allow_infinity=False),
    rf_lo=st.floats(0.0, 0.08, allow_nan=False, allow_infinity=False),
    rf_delta=st.floats(0.005, 0.08, allow_nan=False, allow_infinity=False),
    ret_delta=st.floats(0.01, 0.25, allow_nan=False, allow_infinity=False),
    sigma_lo=st.floats(0.0, 0.35, allow_nan=False, allow_infinity=False),
    sigma_delta=st.floats(0.02, 0.20, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=40, derandomize=True, database=None, deadline=None)
def test_gh7_kelly_monotonicity_in_rf_and_returns(
    scenarios: list[tuple[float, float]],
    sigma: float,
    rf_lo: float,
    rf_delta: float,
    ret_delta: float,
    sigma_lo: float,
    sigma_delta: float,
) -> None:
    f_rf_lo = solve_gh7_kelly(scenarios, sigma, risk_free_rate=rf_lo)
    f_rf_hi = solve_gh7_kelly(scenarios, sigma, risk_free_rate=rf_lo + rf_delta)
    shifted = [(prob, ret + ret_delta) for prob, ret in scenarios]
    f_ret_hi = solve_gh7_kelly(shifted, sigma, risk_free_rate=rf_lo)
    assert f_rf_lo is not None and f_rf_hi is not None and f_ret_hi is not None
    assert f_rf_hi <= f_rf_lo + 1e-6
    assert f_ret_hi >= f_rf_lo - 1e-6

    f_sig_lo = solve_gh7_kelly(scenarios, sigma_lo, risk_free_rate=rf_lo)
    f_sig_hi = solve_gh7_kelly(scenarios, sigma_lo + sigma_delta, risk_free_rate=rf_lo)
    assert f_sig_lo is not None and f_sig_hi is not None
    assert f_sig_hi <= f_sig_lo + 1e-4


@given(
    scenarios=_scenario_returns_strategy(),
    sigma=st.floats(0.0, 0.7, allow_nan=False, allow_infinity=False),
    rf=st.floats(0.0, 0.08, allow_nan=False, allow_infinity=False),
    max_dd=st.floats(0.08, 0.65, allow_nan=False, allow_infinity=False),
    tol=st.floats(0.02, 0.45, allow_nan=False, allow_infinity=False),
    excess_only=st.booleans(),
)
@settings(max_examples=40, derandomize=True, database=None, deadline=None)
def test_brb_kelly_feasibility_ordering_and_duality(
    scenarios: list[tuple[float, float]],
    sigma: float,
    rf: float,
    max_dd: float,
    tol: float,
    excess_only: bool,
) -> None:
    f_full = solve_gh7_kelly(scenarios, sigma, risk_free_rate=rf, cap=1.0)
    f_brb = solve_brb_kelly(
        scenarios,
        sigma,
        risk_free_rate=rf,
        cap=1.0,
        max_drawdown=max_dd,
        drawdown_tolerance=tol,
        excess_only=excess_only,
    )
    assert f_full is not None and f_brb is not None
    assert 0.0 <= f_brb <= f_full + 1e-9

    f_raw = solve_brb_kelly(
        scenarios,
        sigma,
        risk_free_rate=rf,
        cap=1.0,
        max_drawdown=max_dd,
        drawdown_tolerance=tol,
        excess_only=False,
    )
    f_exc = solve_brb_kelly(
        scenarios,
        sigma,
        risk_free_rate=rf,
        cap=1.0,
        max_drawdown=max_dd,
        drawdown_tolerance=tol,
        excess_only=True,
    )
    assert f_raw is not None and f_exc is not None
    assert f_exc <= f_raw + 1e-6

    bound = compute_brb_drawdown_bound(
        scenarios,
        sigma,
        f_brb,
        risk_free_rate=rf,
        max_drawdown=max_dd,
        excess_only=excess_only,
    )
    assert bound is not None and 0.0 <= bound <= 1.0

    states = _expand_gh7_states(scenarios, sigma)
    lam = _brb_lambda(max_dd, tol)
    assert states is not None and lam is not None

    if f_brb > 0.0:
        moment = _brb_moment(states, rf, f_brb, lam, excess_only)
        assert moment <= 1.0 + 1e-5
        assert bound <= tol + 1e-3
        if 1e-4 < f_brb < f_full - 1e-4:
            assert abs(moment - 1.0) < 1e-4
            assert abs(bound - tol) < 1e-3

    f_tight = solve_brb_kelly(
        scenarios,
        sigma,
        risk_free_rate=rf,
        cap=1.0,
        max_drawdown=max_dd,
        drawdown_tolerance=tol * 0.5,
        excess_only=excess_only,
    )
    assert f_tight is not None
    assert f_tight <= f_brb + 1e-6


@given(cfg=_valid_config_strategy())
@settings(max_examples=40, derandomize=True, database=None, deadline=None)
def test_valuation_jensen_inequality_and_scaling_identities(cfg: dict[str, Any]) -> None:
    metrics = sync_configs._compute_scenario_metrics(cfg)
    assert metrics is not None
    expected_multiple, expected_cagr, scenario_returns = metrics

    geo_cagr = math.exp(sum(prob * math.log(1.0 + ret) for prob, ret in scenario_returns)) - 1.0
    assert geo_cagr <= expected_cagr + 1e-10

    horizon = float(cfg["model"]["preferences"]["horizon"])
    clamped_div = min(0.25, max(0.0, float(cfg["market"]["dividendYield"]) / 100.0))

    cfg_no_div = copy.deepcopy(cfg)
    cfg_no_div["market"]["dividendYield"] = 0.0
    no_div_metrics = sync_configs._compute_scenario_metrics(cfg_no_div)
    assert no_div_metrics is not None
    assert expected_multiple == pytest.approx(
        no_div_metrics[0] * (1.0 + clamped_div) ** horizon, rel=1e-9
    )

    cfg_double_price = copy.deepcopy(cfg)
    cfg_double_price["market"]["price"] = float(cfg["market"]["price"]) * 2.0
    double_price_metrics = sync_configs._compute_scenario_metrics(cfg_double_price)
    assert double_price_metrics is not None
    assert double_price_metrics[0] == pytest.approx(expected_multiple * 0.5, rel=1e-9)


@st.composite
def _capped_simplex_case(
    draw: st.DrawFn,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = draw(st.integers(2, 8))
    raw = np.array(
        draw(
            st.lists(
                st.floats(-5.0, 5.0, allow_nan=False, allow_infinity=False),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    other_raw = np.array(
        draw(
            st.lists(
                st.floats(-5.0, 5.0, allow_nan=False, allow_infinity=False),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    upper = np.array(
        draw(
            st.lists(
                st.floats(1.05 / n, 1.0, allow_nan=False, allow_infinity=False),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    return raw, other_raw, upper


@given(case=_capped_simplex_case())
@settings(max_examples=40, derandomize=True, database=None, deadline=None)
def test_project_capped_simplex_feasibility_idempotence_and_kkt(
    case: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> None:
    raw, other_raw, upper = case
    proj = portfolio_kelly.project_capped_simplex(raw, upper)
    assert float(np.sum(proj)) == pytest.approx(1.0, abs=1e-7)
    assert np.all(proj >= -1e-9)
    assert np.all(proj <= upper + 1e-7)

    reproj = portfolio_kelly.project_capped_simplex(proj, upper)
    assert np.allclose(reproj, proj, atol=1e-7)

    q = portfolio_kelly.project_capped_simplex(other_raw, upper)
    assert float((proj - raw) @ (q - proj)) >= -1e-6


@st.composite
def _joint_brb_case(draw: st.DrawFn) -> dict[str, Any]:
    rows = draw(st.integers(20, 40))
    cols = draw(st.integers(2, 3))
    flat_rets = draw(
        st.lists(
            st.floats(-0.08, 0.08, allow_nan=False, allow_infinity=False),
            min_size=rows * cols,
            max_size=rows * cols,
        )
    )
    daily = np.array(flat_rets, dtype=np.float64).reshape(rows, cols)
    target_cagrs = draw(
        st.lists(
            st.floats(-0.04, 0.30, allow_nan=False, allow_infinity=False),
            min_size=cols,
            max_size=cols,
        )
    )
    asset_caps = draw(
        st.lists(
            st.floats(0.35, 1.0, allow_nan=False, allow_infinity=False),
            min_size=cols,
            max_size=cols,
        )
    )
    upper = np.array(asset_caps + [1.0], dtype=np.float64)
    return {
        "daily": daily,
        "target_cagrs": target_cagrs,
        "rf": draw(st.floats(0.0, 0.06, allow_nan=False, allow_infinity=False)),
        "upper": upper,
        "max_dd": draw(st.floats(0.15, 0.50, allow_nan=False, allow_infinity=False)),
        "tol": draw(st.floats(0.03, 0.35, allow_nan=False, allow_infinity=False)),
    }


@given(case=_joint_brb_case())
@settings(max_examples=20, derandomize=True, database=None, deadline=None)
def test_joint_brb_kelly_recentering_feasibility_and_optimality(case: dict[str, Any]) -> None:
    daily: np.ndarray = case["daily"]
    target_cagrs: list[float] = case["target_cagrs"]
    rf: float = case["rf"]
    upper: np.ndarray = case["upper"]
    max_dd: float = case["max_dd"]
    tol: float = case["tol"]

    gross = portfolio_kelly.build_recentered_gross_returns(daily, target_cagrs, risk_free_rate=rf)
    days_per_year = float(portfolio_kelly.TRADING_DAYS_PER_YEAR)
    for col_idx, cagr in enumerate(target_cagrs):
        expected_mean = (1.0 + cagr) ** (1.0 / days_per_year)
        assert float(np.mean(gross[:, col_idx])) == pytest.approx(expected_mean, abs=1e-9)
    assert np.allclose(gross[:, -1], (1.0 + rf) ** (1.0 / days_per_year), atol=1e-12)

    lam = portfolio_kelly._brb_lambda(max_dd, tol)
    b_full = portfolio_kelly.solve_penalized_kelly(gross, upper, lam, 0.0)
    b_brb, nu = portfolio_kelly.solve_joint_brb_kelly(
        gross, upper, max_drawdown=max_dd, drawdown_tolerance=tol
    )

    for weights in (b_full, b_brb):
        assert float(np.sum(weights)) == pytest.approx(1.0, abs=1e-6)
        assert np.all(weights >= -1e-9)
        assert np.all(weights <= upper + 1e-6)
    assert nu >= 0.0

    assert portfolio_kelly.brb_moment_portfolio(gross, b_brb, lam) <= 1.0 + 1e-3
    bound = portfolio_kelly.compute_portfolio_brb_bound(gross, b_brb, max_drawdown=max_dd)
    assert bound <= tol + 5e-3

    b_cash = np.zeros_like(b_full)
    b_cash[-1] = 1.0
    log_full = float(np.mean(np.log(gross @ b_full)))
    log_brb = float(np.mean(np.log(gross @ b_brb)))
    log_cash = float(np.mean(np.log(gross @ b_cash)))
    assert log_brb <= log_full + 1e-5
    assert log_full >= log_cash - 1e-6

    wealth_full = gross @ b_full
    grad_l = (gross.T @ (1.0 / wealth_full)) / float(len(wealth_full))
    grad_proj = portfolio_kelly.project_capped_simplex(grad_l, upper)
    for q in (b_brb, b_cash, grad_proj):
        assert float(grad_l @ (q - b_full)) <= 2e-4


@st.composite
def _constrained_simplex_case(
    draw: st.DrawFn,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[tuple[tuple[int, ...], float]]]:
    n = draw(st.integers(4, 6))
    raw = np.array(
        draw(
            st.lists(
                st.floats(-1.0, 2.0, allow_nan=False, allow_infinity=False),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    other_raw = np.array(
        draw(
            st.lists(
                st.floats(-1.0, 2.0, allow_nan=False, allow_infinity=False),
                min_size=n,
                max_size=n,
            )
        ),
        dtype=np.float64,
    )
    risky_upper = draw(
        st.lists(
            st.floats(0.15, 0.80, allow_nan=False, allow_infinity=False),
            min_size=n - 1,
            max_size=n - 1,
        )
    )
    upper = np.array([*risky_upper, 1.0], dtype=np.float64)
    overlapping = draw(st.booleans())
    cap1 = draw(st.floats(0.15, 0.70, allow_nan=False, allow_infinity=False))
    cap2 = draw(st.floats(0.15, 0.70, allow_nan=False, allow_infinity=False))
    if overlapping:
        cluster_caps: list[tuple[tuple[int, ...], float]] = [((0, 1), cap1), ((1, 2), cap2)]
    else:
        cluster_caps = [((0, 1), cap1)]
        if draw(st.booleans()):
            cluster_caps.append(((2,), cap2))
    return raw, other_raw, upper, cluster_caps


@given(case=_constrained_simplex_case())
@settings(max_examples=40, derandomize=True, database=None, deadline=None)
def test_project_constrained_simplex_feasibility_idempotence_and_kkt(
    case: tuple[np.ndarray, np.ndarray, np.ndarray, list[tuple[tuple[int, ...], float]]],
) -> None:
    raw, other_raw, upper, cluster_caps = case
    proj = portfolio_kelly.project_constrained_simplex(raw, upper, cluster_caps)
    assert float(np.sum(proj)) == pytest.approx(1.0, abs=1e-7)
    assert np.all(proj >= -1e-9)
    assert np.all(proj <= upper + 1e-7)
    for idxs, cap in cluster_caps:
        assert sum(float(proj[i]) for i in idxs) <= cap + 1e-6

    reproj = portfolio_kelly.project_constrained_simplex(proj, upper, cluster_caps)
    assert np.allclose(reproj, proj, atol=1e-6)

    q = portfolio_kelly.project_constrained_simplex(other_raw, upper, cluster_caps)
    assert float((proj - raw) @ (q - proj)) >= -1e-5
