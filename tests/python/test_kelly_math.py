"""Tests for Busseti-Ryu-Boyd drawdown-constrained Kelly and probability bound."""

from __future__ import annotations

import math

import pytest

from scripts.analysis.kelly_math import (
    _brb_lambda,
    _brb_moment,
    _expand_gh7_states,
    compute_brb_drawdown_bound,
    compute_residual_volatility,
    compute_scenario_volatility,
    solve_brb_kelly,
    solve_gh7_kelly,
)


def test_brb_kelly_non_binding_matches_full_kelly_and_binding_reduces() -> None:
    # High expected return, moderate vol: full Kelly is high, raw BRB binds below 1.0
    returns = [(0.6, 0.25), (0.4, -0.15)]
    sigma = 0.20
    rf = 0.04

    fk = solve_gh7_kelly(returns, sigma, rf, cap=1.0)
    assert fk is not None and fk > 0.6

    # Loose constraint (40% DD, 20% tol) vs tight constraint (20% DD, 5% tol)
    loose = solve_brb_kelly(returns, sigma, rf, cap=1.0, max_drawdown=0.40, drawdown_tolerance=0.20)
    tight = solve_brb_kelly(returns, sigma, rf, cap=1.0, max_drawdown=0.20, drawdown_tolerance=0.05)
    assert loose is not None and tight is not None
    assert 0.0 < tight < loose <= fk

    # Verify BRB moment inequality holds tightly at binding solution
    lam = _brb_lambda(0.20, 0.05)
    states = _expand_gh7_states(returns, sigma)
    assert lam is not None and states is not None
    assert _brb_moment(states, rf, tight, lam, excess_only=False) == pytest.approx(1.0, abs=1e-4)


def test_brb_excess_only_captures_skew_and_approaches_thorp_on_lognormal() -> None:
    # Mild edge, zero rf -> excess_only == raw; check monotonicity and skew sensitivity
    symmetric = [(0.5, 0.16), (0.5, -0.08)]
    skewed = [(0.9, 0.10), (0.1, -0.50)]

    k_sym_fk = solve_gh7_kelly(symmetric, 0.0, risk_free_rate=0.0, cap=1.0)
    k_sym_brb = solve_brb_kelly(
        symmetric, 0.0, risk_free_rate=0.0, cap=1.0, max_drawdown=0.30, drawdown_tolerance=0.10
    )
    assert k_sym_fk is not None and k_sym_brb is not None
    assert k_sym_brb < k_sym_fk

    k_skew_fk = solve_gh7_kelly(skewed, 0.0, risk_free_rate=0.0, cap=1.0)
    k_skew_brb = solve_brb_kelly(
        skewed, 0.0, risk_free_rate=0.0, cap=1.0, max_drawdown=0.30, drawdown_tolerance=0.05
    )
    assert k_skew_fk is not None and k_skew_brb is not None
    # Severe -50% tail forces BRB fraction far below Half-Kelly
    assert k_skew_brb < 0.5 * k_skew_fk

    # Excess-only mode vs raw mode when rf > 0
    raw_k = solve_brb_kelly(
        symmetric, 0.15, risk_free_rate=0.04, cap=1.0, max_drawdown=0.30, drawdown_tolerance=0.10
    )
    exc_k = solve_brb_kelly(
        symmetric,
        0.15,
        risk_free_rate=0.04,
        cap=1.0,
        max_drawdown=0.30,
        drawdown_tolerance=0.10,
        excess_only=True,
    )
    assert raw_k is not None and exc_k is not None
    assert exc_k <= raw_k


def test_brb_drawdown_bound_inverts_solve_brb_kelly_and_matches_thorp_limit() -> None:
    returns = [(0.6, 0.25), (0.4, -0.15)]
    sigma = 0.20
    rf = 0.04
    max_dd = 0.25
    tol = 0.08

    k_brb = solve_brb_kelly(
        returns, sigma, rf, cap=1.0, max_drawdown=max_dd, drawdown_tolerance=tol
    )
    assert k_brb is not None
    bound = compute_brb_drawdown_bound(
        returns, sigma, k_brb, risk_free_rate=rf, max_drawdown=max_dd
    )
    assert bound == pytest.approx(tol, abs=1e-4)

    # Negative log-growth gives bound 1.0; all-winning states give 0.0
    assert compute_brb_drawdown_bound([(1.0, -0.05)], 0.0, 1.0, risk_free_rate=0.04) == 1.0
    assert (
        compute_brb_drawdown_bound([(1.0, 0.01)], 0.0, 1.0, risk_free_rate=0.04, excess_only=True)
        == 1.0
    )
    assert compute_brb_drawdown_bound([(1.0, 0.12)], 0.0, 1.0, risk_free_rate=0.04) == 0.0

    # Continuous-limit sanity: small drift & vol at zero rf -> bound approx (1 - max_dd)^(2/c - 1)
    # Use small annualized step (0.04 drift, 0.20 vol) scaled by 1/16 to approximate diffusion
    dt = 1.0 / 16.0
    mu_dt = 0.08 * dt
    sig_dt = 0.20 * math.sqrt(dt)
    fk_diff = solve_gh7_kelly([(1.0, mu_dt)], sig_dt, risk_free_rate=0.0, cap=10.0)
    assert fk_diff is not None
    half_k = 0.5 * fk_diff
    brb_bound = compute_brb_drawdown_bound(
        [(1.0, mu_dt)], sig_dt, half_k, risk_free_rate=0.0, max_drawdown=0.30
    )
    thorp_approx = (1.0 - 0.30) ** (2.0 / 0.5 - 1.0)
    assert brb_bound is not None
    assert brb_bound == pytest.approx(thorp_approx, abs=0.03)


@pytest.mark.parametrize(
    ("kwargs"),
    [
        {"max_drawdown": 0.0},
        {"max_drawdown": 1.0},
        {"max_drawdown": -0.2},
        {"drawdown_tolerance": 0.0},
        {"drawdown_tolerance": 1.0},
        {"sigma": None},
        {"sigma": 1000.0},
        {"sigma": -0.2},
        {"risk_free_rate": -1.0},
    ],
)
def test_brb_invalid_inputs_fail_closed(kwargs: dict) -> None:
    # mutmut runs pytest repeatedly with the same parameter objects.
    kwargs = kwargs.copy()
    sigma = kwargs.pop("sigma", 0.2)
    assert solve_brb_kelly([(1.0, 0.1)], sigma, **kwargs) is None
    if "drawdown_tolerance" not in kwargs:
        assert compute_brb_drawdown_bound([(1.0, 0.1)], sigma, 0.5, **kwargs) is None


def test_brb_cap_for_a_certain_return_above_the_default_rate() -> None:
    scenarios = [(1.0, 0.1)]
    assert solve_brb_kelly(scenarios, 0.0, cap=-0.1) is None
    assert solve_brb_kelly(scenarios, 0.0, cap=0.0) == 0.0
    assert solve_brb_kelly(scenarios, 0.0, cap=1.0) == 1.0


def test_brb_zero_rf_gh7_and_negative_rf_and_flat_return_edge_cases() -> None:
    scenarios = [(0.5, 0.0), (0.5, 1.0)]
    raw_k = solve_brb_kelly(
        scenarios,
        0.5,
        risk_free_rate=0.0,
        cap=1.0,
        max_drawdown=0.5,
        drawdown_tolerance=0.25,
        excess_only=False,
    )
    exc_k = solve_brb_kelly(
        scenarios,
        0.5,
        risk_free_rate=0.0,
        cap=1.0,
        max_drawdown=0.5,
        drawdown_tolerance=0.25,
        excess_only=True,
    )
    assert raw_k is not None and exc_k is not None
    assert raw_k == pytest.approx(exc_k, abs=1e-9)
    assert raw_k > 0.7

    assert (
        solve_brb_kelly([(0.5, 0.2), (0.5, -0.1)], 0.2, risk_free_rate=-0.02, excess_only=False)
        is None
    )
    assert (
        compute_brb_drawdown_bound([(1.0, 0.0)], 0.0, 1.0, risk_free_rate=0.0, max_drawdown=0.5)
        == 0.0
    )


def test_residual_volatility_decomposition_and_guards() -> None:
    states = [(0.5, 0.25), (0.5, -0.05)]  # mean = 0.10, std = 0.15
    scen_sig = compute_scenario_volatility(states)
    assert scen_sig == pytest.approx(0.15, abs=1e-12)
    scale = math.sqrt((1.25**2 + 0.95**2) / 2)
    assert compute_residual_volatility(0.25, states) == pytest.approx(0.20 / scale, abs=1e-12)
    assert compute_residual_volatility(0.10, states) == pytest.approx(0.0, abs=1e-12)
    assert compute_residual_volatility(None, states) is None
    assert compute_residual_volatility(-0.1, states) is None
    assert compute_scenario_volatility([]) is None
    assert compute_scenario_volatility([(0.5, 0.1)]) is None
    assert compute_residual_volatility(0.3, []) is None
    assert compute_residual_volatility(51.0, states) is None


@pytest.mark.parametrize("sigma", [0.1, 0.55, 1.35, 2.5])
def test_expanded_states_preserve_the_mean_and_total_risk_budget(sigma: float) -> None:
    states = [(0.2, 0.65), (0.5, 0.12), (0.3, -0.32)]
    residual = compute_residual_volatility(sigma, states)
    assert residual is not None
    expanded = _expand_gh7_states(states, residual)
    assert expanded
    mean = sum(p * r for p, r in states)
    floor = math.sqrt(sum(p * (r - mean) ** 2 for p, r in states))
    assert sum(p for p, _ in expanded) == pytest.approx(1.0, abs=1e-12)
    assert sum(p * r for p, r in expanded) == pytest.approx(mean, abs=1e-12)
    assert sum(p * (r - mean) ** 2 for p, r in expanded) == pytest.approx(
        max(floor, sigma) ** 2, abs=1e-11
    )
    assert all(r > -1 for _, r in expanded)


def test_gh7_matches_arithmetic_variance_and_rejects_excessive_sigma() -> None:
    sigma = 0.80
    states = _expand_gh7_states([(1.0, 0.0)], sigma)
    assert states is not None
    mean_ret = sum(p * r for p, r in states)
    var_ret = sum(p * (r - mean_ret) ** 2 for p, r in states)
    assert mean_ret == pytest.approx(0.0, abs=1e-4)
    # Variance-matched lognormal quadrature reproduces sigma^2 rather than exp(sigma^2) - 1
    assert var_ret == pytest.approx(sigma**2, rel=0.02)
    assert solve_gh7_kelly([(1.0, 0.1)], 51.0) is None
    assert solve_gh7_kelly([(1.0, 0.1)], 50.0) is None
    assert solve_gh7_kelly([(1.0, 1e-160)], 0.5, 0.0) == 0
    assert solve_gh7_kelly([(1.0, 0.04)], 0.5, 0.04) == 0
    assert solve_brb_kelly([(1.0, 0.1)], 51.0) is None


def test_negative_cash_rate_requires_a_feasible_brb_interval() -> None:
    states = [(0.5, 0.5), (0.5, -0.2)]
    lam = math.log(0.05) / math.log(0.7)

    def moment(f: float) -> float:
        return (math.pow(0.99 + 0.51 * f, -lam) + math.pow(0.99 - 0.19 * f, -lam)) / 2

    assert moment(0) > 1 and moment(0.15) < 1 and moment(1) > 1
    result = solve_brb_kelly(states, 0, -0.01)
    assert result is not None
    assert result == pytest.approx(0.21450394840382747, abs=1e-10)
    assert moment(result) <= 1 + 1e-14 < moment(result + 1e-7)
    assert solve_brb_kelly(states, 0, -0.01, cap=0.15) == 0.15
    assert solve_brb_kelly(states, 0, -0.01, cap=0.05) is None
    assert solve_brb_kelly([(1, -0.1)], 0, -0.01) is None
    assert solve_brb_kelly([(1, -0.1)], 0, -0.01, excess_only=True) == 0
