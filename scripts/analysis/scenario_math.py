"""Deterministic, unrounded per-share scenario returns for live and research callers."""

from __future__ import annotations

import math
from typing import Any

from scripts.analysis.kelly_math import _resolve_balance_adjustments
from scripts.analysis.kelly_math import is_finite_number as _is_finite_number


def _resolve_scenario_terminal_eps(
    eps_value: float, growth: dict[str, Any], cagr: float, horizon_value: float
) -> float | None:
    near_cagr = growth.get('nearTermCagr')
    near_years = growth.get('nearTermYears')
    if (
        _is_finite_number(near_cagr)
        and _is_finite_number(near_years)
        and 0.0 < float(near_years) < horizon_value
    ):
        if 1.0 + float(near_cagr) <= 0:
            return None
        ny = float(near_years)
        return float(
            eps_value
            * ((1.0 + float(near_cagr)) ** ny)
            * ((1.0 + float(cagr)) ** (horizon_value - ny))
        )
    return float(eps_value * (1.0 + float(cagr)) ** horizon_value)


def _pick_override_or_market(overrides: dict[str, Any], key: str, fallback: Any) -> Any:
    raw = overrides.get(key)
    if raw is not None and raw != '':
        return raw
    return fallback


def is_retired_scenario(scenario: dict[str, Any]) -> bool:
    return str(scenario.get('name') or '').strip().upper().startswith('RETIRED')


def _consistent_returns(scenario: dict[str, Any], multiple: float, annual_return: float) -> bool:
    """An optional cached return must agree with the current price and horizon."""
    for key, expected in (
        ("multiple", multiple),
        ("precomputedMultiple", multiple),
        ("precomputedCagr", annual_return),
        ("scenarioCagr", annual_return),
    ):
        if key in scenario:
            value = scenario[key]
            if not _is_finite_number(value) or not math.isclose(value, expected, abs_tol=1e-12):
                return False
    return True


def compute_scenario_metrics(
    config: dict,
) -> tuple[float, float, list[tuple[float, float]]] | None:
    """Return unrounded expected wealth and annualized total-return states."""
    model = config.get('model', {})
    preferences = model.get('preferences', {}) if isinstance(model, dict) else {}
    market = config.get('market', {})
    if not isinstance(preferences, dict) or not isinstance(market, dict):
        return None
    overrides = preferences.get('overrides', {})
    if not isinstance(overrides, dict):
        return None

    price = _pick_override_or_market(overrides, 'price', market.get('price'))
    eps = _pick_override_or_market(overrides, 'eps', market.get('eps'))
    horizon = preferences.get('horizon')
    if not _is_finite_number(price) or price <= 0:
        return None
    if not _is_finite_number(eps) or eps <= 0:
        return None
    if not _is_finite_number(horizon) or horizon <= 0:
        return None
    price_value = float(price)
    eps_value = float(eps)
    horizon_value = float(horizon)

    raw_dividend = market.get('dividendYield', 0.0)
    if raw_dividend is None or raw_dividend == '':
        raw_dividend = 0.0
    if not _is_finite_number(raw_dividend):
        return None
    dividend_rate = min(0.25, max(0.0, float(raw_dividend) / 100.0))

    bal_adj = _resolve_balance_adjustments(preferences, market, horizon_value)
    if bal_adj is None:
        return None
    dilution_factor, cash_credit = bal_adj

    scenarios = config.get('scenarios') or []
    active_scenarios = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            return None
        if not is_retired_scenario(scenario):
            active_scenarios.append(scenario)
    if not active_scenarios:
        return None

    expected_multiple = 0.0
    probability_total = 0.0
    scenario_returns: list[tuple[float, float]] = []
    for scenario in active_scenarios:
        growth = scenario.get('growth', {})
        valuation = scenario.get('valuation', {})
        if not isinstance(growth, dict) or not isinstance(valuation, dict):
            return None
        cagr = (
            growth.get('epsCagr') if growth.get('epsCagr') is not None else scenario.get('epsCagr')
        )
        exit_pe = (
            valuation.get('exitPe')
            if valuation.get('exitPe') is not None
            else scenario.get('exitPe')
        )
        probability = scenario.get('prob')
        if not _is_finite_number(cagr) or 1 + float(cagr) <= 0:
            return None
        if not _is_finite_number(exit_pe) or float(exit_pe) <= 0:
            return None
        if not _is_finite_number(probability) or not 0 <= float(probability) <= 1:
            return None
        prob_val = float(probability)
        terminal_eps = _resolve_scenario_terminal_eps(eps_value, growth, float(cagr), horizon_value)
        if terminal_eps is None:
            return None
        terminal_eps /= dilution_factor
        # A dated scenario balance replaces any current market cash credit.
        cash = valuation.get('exitCashPerShare', cash_credit)
        if not _is_finite_number(cash):
            return None
        terminal_price = terminal_eps * float(exit_pe) + cash
        if not math.isfinite(terminal_price) or terminal_price <= 0:
            return None
        multiple = terminal_price / price_value * (1 + dividend_rate) ** horizon_value
        if not math.isfinite(multiple) or multiple <= 0:
            return None
        annual_return = multiple ** (1 / horizon_value) - 1
        if not _consistent_returns(scenario, multiple, annual_return):
            return None
        expected_multiple += prob_val * multiple
        probability_total += prob_val
        scenario_returns.append((prob_val, annual_return))

    if not math.isclose(probability_total, 1.0, rel_tol=0.0, abs_tol=1e-9):
        return None
    expected_cagr = expected_multiple ** (1 / horizon_value) - 1
    return expected_multiple, expected_cagr, scenario_returns
