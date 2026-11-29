"""Pure-stdlib 7-point Gauss-Hermite Volatility-Blended Discrete Kelly solver."""

from __future__ import annotations

import math
from typing import Any, TypeGuard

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
    0.0005482689,
    0.030757124,
    0.2401231786,
    0.4571428571,
    0.2401231786,
    0.030757124,
    0.0005482689,
)


def is_finite_number(value: Any) -> TypeGuard[int | float]:
    """Return True when value is a non-boolean finite int or float."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _shock_scenario(
    probability: float, annual_return: float, sigma_value: float
) -> list[tuple[float, float]] | None:
    if probability == 0:
        return []
    if sigma_value == 0:
        return [(probability, annual_return)]
    shocked_states: list[tuple[float, float]] = []
    half_var = 0.5 * sigma_value**2
    for node, weight in zip(GH7_NODES, GH7_WEIGHTS, strict=True):
        shocked = (1 + annual_return) * math.exp(sigma_value * node - half_var) - 1
        if not math.isfinite(shocked) or shocked <= -1:
            return None
        shocked_states.append((probability * weight, shocked))
    return shocked_states


def _valid_return_state(probability: Any, annual_return: Any) -> tuple[float, float] | None:
    if not is_finite_number(probability) or not 0 <= probability <= 1:
        return None
    if not is_finite_number(annual_return) or 1 + annual_return <= 0:
        return None
    return float(probability), float(annual_return)


def _expand_gh7_states(
    scenario_returns: list[tuple[float, float]], sigma_value: float
) -> list[tuple[float, float]] | None:
    probability_total = 0.0
    states: list[tuple[float, float]] = []
    try:
        for raw_prob, raw_ret in scenario_returns:
            parsed = _valid_return_state(raw_prob, raw_ret)
            if parsed is None:
                return None
            prob, ret = parsed
            probability_total += prob
            expanded = _shock_scenario(prob, ret, sigma_value)
            if expanded is None:
                return None
            states.extend(expanded)
    except OverflowError:
        return None
    return states if math.isclose(probability_total, 1.0, rel_tol=0.0, abs_tol=1e-9) else None


def _kelly_inputs_valid(
    scenario_returns: list[tuple[float, float]], sigma: Any, risk_free_rate: float, cap: float
) -> bool:
    if not is_finite_number(sigma) or sigma < 0 or not scenario_returns:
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
    hi = min(
        [float(cap)] + [(1 + rate) / (rate - ret) * (1 - 1e-7) for _, ret in states if ret < rate]
    )
    if _kelly_derivative(states, rate, 0.0) <= 0:
        return 0.0
    if _kelly_derivative(states, rate, hi) >= 0:
        return hi
    return _bisect_kelly(states, rate, hi)
