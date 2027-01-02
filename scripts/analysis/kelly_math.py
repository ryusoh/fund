"""Pure-stdlib 7-point Gauss-Hermite & Busseti-Ryu-Boyd Discrete Kelly solver."""

from __future__ import annotations

import math
from typing import Any, TypeGuard

DEFAULT_MAX_DRAWDOWN = 0.30
DEFAULT_DRAWDOWN_TOLERANCE = 0.05
MAX_SIGMA = 50.0

GH7_NODES = (
    -3.7504397177,
    -2.3667594107,
    -1.1544053947,
    0.0,
    1.1544053947,
    2.3667594107,
    3.7504397177,
)
GH7_WEIGHTS = (
    0.0005482688559722135,
    0.03075712396758647,
    0.24012317860501278,
    0.4571428571428571,
    0.24012317860501278,
    0.03075712396758647,
    0.0005482688559722135,
)


def is_finite_number(value: Any) -> TypeGuard[int | float]:
    """Return True when value is a non-boolean finite int or float."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _gh7_multipliers(sigma: float) -> tuple[float, ...] | None:
    """Fit the moments of the seven positive, mean-one multipliers themselves."""
    # Var(exp(sZ) / E exp(sZ)) increases with s by convexity of the log MGF.
    lo, hi = 0.0, 8.0
    target = sigma * sigma
    for _ in range(52):
        mid = (lo + hi) / 2
        levels = [math.exp(mid * z) for z in GH7_NODES]
        mean = sum(p * x for p, x in zip(GH7_WEIGHTS, levels, strict=True))
        shocks = tuple(x / mean for x in levels)
        variance = sum(p * (x - 1) ** 2 for p, x in zip(GH7_WEIGHTS, shocks, strict=True))
        if math.isclose(variance, target, rel_tol=1e-13, abs_tol=1e-24):
            return shocks
        if variance < target:
            lo = mid
        else:
            hi = mid
    # A finite quadrature has a maximum attainable variance.
    return shocks if math.isclose(variance, target, rel_tol=1e-10, abs_tol=1e-16) else None


def _valid_return_state(probability: Any, annual_return: Any) -> tuple[float, float] | None:
    if not is_finite_number(probability) or not 0 <= probability <= 1:
        return None
    if not is_finite_number(annual_return) or 1 + annual_return <= 0:
        return None
    return float(probability), float(annual_return)


def _expand_gh7_states(
    scenario_returns: list[tuple[float, float]], sigma_value: float
) -> list[tuple[float, float]] | None:
    multipliers = _gh7_multipliers(sigma_value) if sigma_value else (1.0,)
    if multipliers is None:
        return None
    weights = GH7_WEIGHTS if sigma_value else (1.0,)
    probability_total = 0.0
    states: list[tuple[float, float]] = []
    for raw_prob, raw_ret in scenario_returns:
        parsed = _valid_return_state(raw_prob, raw_ret)
        if parsed is None:
            return None
        prob, ret = parsed
        probability_total += prob
        if prob == 0:
            continue
        for weight, level in zip(weights, multipliers, strict=True):
            shocked = (1 + ret) * level - 1 if sigma_value else ret
            if not math.isfinite(shocked) or shocked <= -1:
                return None
            states.append((prob * weight, shocked))
    return states if math.isclose(probability_total, 1.0, rel_tol=0.0, abs_tol=1e-9) else None


def _kelly_inputs_valid(
    scenario_returns: list[tuple[float, float]], sigma: Any, risk_free_rate: float, cap: float
) -> bool:
    if not is_finite_number(sigma) or sigma < 0 or float(sigma) > MAX_SIGMA or not scenario_returns:
        return False
    if not is_finite_number(risk_free_rate) or 1 + risk_free_rate <= 0:
        return False
    return is_finite_number(cap) and cap >= 0


def _kelly_derivative(states: list[tuple[float, float]], rate: float, fraction: float) -> float:
    return sum(prob * (ret - rate) / (1 + rate + fraction * (ret - rate)) for prob, ret in states)


def _bisect_kelly(states: list[tuple[float, float]], rate: float, hi: float) -> float:
    lo = 0.0
    for _ in range(80):
        midpoint = (lo + hi) / 2
        if _kelly_derivative(states, rate, midpoint) > 0:
            lo = midpoint
        else:
            hi = midpoint
    return (lo + hi) / 2


def _upper_fraction_bound(states: list[tuple[float, float]], rate: float, cap: float) -> float:
    return min(
        [float(cap)] + [(1 + rate) / (rate - ret) * (1 - 1e-7) for _, ret in states if ret < rate]
    )


def compute_scenario_volatility(scenario_returns: list[tuple[float, float]]) -> float | None:
    """Return probability-weighted standard deviation of annualized scenario returns."""
    if not scenario_returns:
        return None
    prob_total = 0.0
    mean = 0.0
    for raw_prob, raw_ret in scenario_returns:
        parsed = _valid_return_state(raw_prob, raw_ret)
        if parsed is None:
            return None
        prob, ret = parsed
        prob_total += prob
        mean += prob * ret
    if not math.isclose(prob_total, 1.0, rel_tol=0.0, abs_tol=1e-9):
        return None
    variance = sum(float(prob) * (float(ret) - mean) ** 2 for prob, ret in scenario_returns)
    return math.sqrt(max(0.0, variance))


def compute_residual_volatility(
    total_sigma: Any, scenario_returns: list[tuple[float, float]]
) -> float | None:
    """Return the multiplier SD. Scenario dispersion is an irreducible floor."""
    if not is_finite_number(total_sigma) or not 0 <= total_sigma <= MAX_SIGMA:
        return None
    scenario_sigma = compute_scenario_volatility(scenario_returns)
    if scenario_sigma is None:
        return None
    if total_sigma <= scenario_sigma:
        return 0.0
    # Var(G Z) = Var(G) + E[G²] Var(Z) for independent G and mean-one Z.
    gross_second = sum(p * (1 + r) ** 2 for p, r in scenario_returns if p)
    return math.sqrt((float(total_sigma) ** 2 - scenario_sigma**2) / gross_second)


def solve_gh7_kelly(
    scenario_returns: list[tuple[float, float]],
    sigma: Any,
    risk_free_rate: float = 0.04,
    cap: float = 1.0,
) -> float | None:
    """Solve long-only Kelly over annualized scenario returns with GH-7 shocks."""
    if not _kelly_inputs_valid(scenario_returns, sigma, risk_free_rate, cap):
        return None
    states = _expand_gh7_states(scenario_returns, float(sigma))
    if states is None:
        return None
    if cap == 0:
        return 0.0

    rate = float(risk_free_rate)
    hi = _upper_fraction_bound(states, rate, float(cap))
    # The multiplier mean is one. Check the edge before quadrature rounding.
    if _kelly_derivative(scenario_returns, rate, 0.0) <= math.ulp(1.0):
        return 0.0
    if _kelly_derivative(states, rate, hi) >= 0:
        return hi
    return _bisect_kelly(states, rate, hi)


def _brb_lambda(max_drawdown: Any, drawdown_tolerance: Any) -> float | None:
    if not is_finite_number(max_drawdown) or not 0.0 < float(max_drawdown) < 1.0:
        return None
    if not is_finite_number(drawdown_tolerance) or not 0.0 < float(drawdown_tolerance) < 1.0:
        return None
    return math.log(float(drawdown_tolerance)) / math.log(1.0 - float(max_drawdown))


def _brb_moment(
    states: list[tuple[float, float]],
    rate: float,
    fraction: float,
    lam: float,
    excess_only: bool,
) -> float:
    num = (1.0 + rate) if excess_only else 1.0
    total = 0.0
    for prob, ret in states:
        ratio = (1.0 + rate + fraction * (ret - rate)) / num
        if ratio <= 0.0:
            return math.inf
        exponent = -lam * math.log(ratio)
        if exponent > 700.0:
            return math.inf
        total += prob * math.exp(exponent)
    return total


def _brb_feasible_point(
    states: list[tuple[float, float]], rate: float, hi: float, lam: float
) -> float | None:
    """Search the convex raw moment when negative cash makes both endpoints infeasible."""
    lo = 0.0
    worst = min(ret for _, ret in states)
    for _ in range(80):
        mid = (lo + hi) / 2
        if _brb_moment(states, rate, mid, lam, False) <= 1:
            return mid
        # Scale the negative derivative by the smallest gross return to avoid overflow.
        floor = 1 + rate + mid * (worst - rate)
        descent = sum(
            prob * (ret - rate) * (floor / (1 + rate + mid * (ret - rate))) ** (lam + 1)
            for prob, ret in states
        )
        if descent > 0:
            lo = mid
        else:
            hi = mid
    return None


def solve_brb_kelly(
    scenario_returns: list[tuple[float, float]],
    sigma: Any,
    risk_free_rate: float = 0.04,
    cap: float = 1.0,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
    drawdown_tolerance: float = DEFAULT_DRAWDOWN_TOLERANCE,
    excess_only: bool = False,
) -> float | None:
    """Solve Busseti-Ryu-Boyd drawdown-constrained Kelly fraction over GH-7 states."""
    if not _kelly_inputs_valid(scenario_returns, sigma, risk_free_rate, cap):
        return None
    lam = _brb_lambda(max_drawdown, drawdown_tolerance)
    if lam is None:
        return None
    states = _expand_gh7_states(scenario_returns, float(sigma))
    if states is None:
        return None
    full_kelly = solve_gh7_kelly(scenario_returns, sigma, risk_free_rate, cap)
    if full_kelly is None:
        return None
    rate = float(risk_free_rate)
    negative_cash = not excess_only and rate < 0.0
    if full_kelly == 0.0:
        return None if negative_cash else 0.0
    if _brb_moment(states, rate, full_kelly, lam, excess_only) <= 1.0:
        return full_kelly
    lo = _brb_feasible_point(states, rate, full_kelly, lam) if negative_cash else 0.0
    if lo is None:
        return None
    hi = full_kelly
    for _ in range(80):
        midpoint = (lo + hi) / 2.0
        if _brb_moment(states, rate, midpoint, lam, excess_only) <= 1.0:
            lo = midpoint
        else:
            hi = midpoint
    return lo


def _brb_state_ratios(
    states: list[tuple[float, float]],
    rate: float,
    fraction: float,
    excess_only: bool,
) -> list[tuple[float, float]] | None:
    num = (1.0 + rate) if excess_only else 1.0
    ratios: list[tuple[float, float]] = []
    for prob, ret in states:
        ratio = (1.0 + rate + fraction * (ret - rate)) / num
        if ratio <= 0.0:
            return None
        ratios.append((prob, ratio))
    return ratios


def compute_brb_drawdown_bound(
    scenario_returns: list[tuple[float, float]],
    sigma: Any,
    fraction: Any,
    risk_free_rate: float = 0.04,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
    excess_only: bool = False,
) -> float | None:
    """Return BRB Ville supermartingale upper bound on P(inf_t W_t < (1 - max_drawdown) W_0)."""
    if not is_finite_number(fraction) or float(fraction) < 0.0:
        return None
    if not is_finite_number(max_drawdown) or not 0.0 < float(max_drawdown) < 1.0:
        return None
    if not _kelly_inputs_valid(scenario_returns, sigma, risk_free_rate, 1.0):
        return None
    states = _expand_gh7_states(scenario_returns, float(sigma))
    if states is None:
        return None

    rate = float(risk_free_rate)
    frac = float(fraction)
    ratios = _brb_state_ratios(states, rate, frac, excess_only)
    if ratios is None:
        return 1.0
    if all(ratio >= 1.0 for _, ratio in ratios):
        return 0.0
    if sum(prob * math.log(ratio) for prob, ratio in ratios) <= 0.0:
        return 1.0

    lam_hi = 1.0
    while _brb_moment(states, rate, frac, lam_hi, excess_only) <= 1.0 and lam_hi < 1e6:
        lam_hi *= 2.0
    if _brb_moment(states, rate, frac, lam_hi, excess_only) <= 1.0:
        return 0.0

    lo, hi = 0.0, lam_hi
    for _ in range(80):
        midpoint = (lo + hi) / 2.0
        if _brb_moment(states, rate, frac, midpoint, excess_only) <= 1.0:
            lo = midpoint
        else:
            hi = midpoint
    lam_star = (lo + hi) / 2.0
    return min(1.0, max(0.0, math.exp(lam_star * math.log(1.0 - float(max_drawdown)))))


def _resolve_balance_adjustments(
    preferences: dict[str, Any], market: dict[str, Any], horizon_value: float
) -> tuple[float, float] | None:
    raw_dilution = preferences.get('dilutionRate', 0.0)
    if raw_dilution is None or raw_dilution == '':
        raw_dilution = 0.0
    if not is_finite_number(raw_dilution) or not 0.0 <= float(raw_dilution) < 1.0:
        return None
    dilution_factor = (1.0 + float(raw_dilution)) ** horizon_value

    raw_haircut = preferences.get('cashHaircut', 0.0)
    raw_net_cash = market.get('netCashPerShare')
    cash_credit = 0.0
    if (
        is_finite_number(raw_haircut)
        and 0.0 < float(raw_haircut) <= 1.0
        and is_finite_number(raw_net_cash)
    ):
        cash_credit = float(raw_net_cash) * float(raw_haircut)
    return dilution_factor, cash_credit
