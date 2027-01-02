"""Fermat-Pascal + GH-7 Kelly expectations inverter and FEP epistemic brief.

Read-only diagnostic CLI that decomposes price-vs-value and sizing-vs-Kelly
surprisal into basis/hygiene anomalies, exact market-implied expectations,
GH-7 Kelly-justifying levers, and sensitivity-ranked drivers.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timezone
from itertools import product
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.constants import NON_TICKER_ANALYSIS_FILES
from scripts.analysis.guidance_calibration import (
    evaluate_guidance_calibration,
    format_guidance_brief_line,
)
from scripts.analysis.kelly_math import (
    DEFAULT_DRAWDOWN_TOLERANCE,
    DEFAULT_MAX_DRAWDOWN,
    _resolve_balance_adjustments,
    compute_brb_drawdown_bound,
    compute_residual_volatility,
    solve_brb_kelly,
    solve_gh7_kelly,
)
from scripts.analysis.kelly_math import is_finite_number as _is_finite_number
from scripts.analysis.scenario_math import compute_scenario_metrics
from scripts.analysis.valuation_consensus import Row, eps_issue
from scripts.analysis.valuation_freshness import permitted
from scripts.utils import strict_json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "analysis"
SKIP_FILES = NON_TICKER_ANALYSIS_FILES

DEFAULT_RISK_FREE_RATE = 0.04
KELLY_FRACTION_CAP = 1.0
FWD_EPS_REL_THRESHOLD = 0.15
DRIVER_DRIFT_REL_THRESHOLD = 0.05
EV_MC_LOW = 0.75
EV_MC_HIGH = 1.25
FCF_CONVERSION_MIN = 0.70
OWNER_EARNINGS_EPS_MIN = 0.65
HIGH_DILUTION_THRESHOLD = 0.02
BELIEF_STALE_DAYS = 30
PREDICTION_DUE_WARN_DAYS = 30
CONSENSUS_REV_SHIFT_THRESHOLD = 0.10
CONSENSUS_DISPERSION_THRESHOLD = 0.30
CONSENSUS_MIN_ANALYSTS = 5
SCENARIO_CONSENSUS_LEVEL_GAP = 0.20
SCENARIO_CONSENSUS_YOY_GAP = 0.15
H_MODEL_ERP = 0.045
H_MODEL_HIGH_VOL_PREMIUM = 0.01
H_MODEL_HIGH_VOL_THRESHOLD = 0.50
H_MODEL_HALF_LIFE_YEARS = 4.0
TERMINAL_PEG_MIN_COMPOUNDER = 1.0
TERMINAL_PEG_MAX_LOW_FCF = 2.5
TERMINAL_PEG_MAX_GENERAL = 3.5


def _load_json(path: Path, *, strict: bool = False) -> Any:
    if not path.is_file():
        return None
    try:
        return strict_json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        if strict:
            raise ValueError(f"Invalid {path.name}: {exc}") from exc
        return None


def _dict(obj: Any, key: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return {}
    val = obj.get(key)
    return val if isinstance(val, dict) else {}


def _bisect(lo: float, hi: float, steps: int, move_lo: Any) -> float:
    for _ in range(steps):
        mid = (lo + hi) / 2
        if move_lo(mid):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _to_finite(value: Any) -> float | None:
    return float(value) if _is_finite_number(value) else None


def _to_positive_finite(value: Any) -> float | None:
    parsed = _to_finite(value)
    return parsed if parsed is not None and parsed > 0 else None


def _parse_iso_day(raw: Any) -> date | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _is_retired_scenario(scenario: dict[str, Any]) -> bool:
    return str(scenario.get("name") or "").strip().upper().startswith("RETIRED")


def _active_scenarios(config: dict[str, Any]) -> list[dict[str, Any]]:
    raw = config.get("scenarios") or []
    return [s for s in raw if isinstance(s, dict) and not _is_retired_scenario(s)]


def _latest_journal_entry(journal: Any) -> dict[str, Any] | None:
    if not isinstance(journal, list):
        return None
    indexed = [
        (str(entry.get("date") or ""), idx, entry)
        for idx, entry in enumerate(journal)
        if isinstance(entry, dict)
    ]
    if not indexed:
        return None
    indexed.sort(key=lambda item: (item[0], item[1]))
    return indexed[-1][2]


def _tracked_symbols(data_dir: Path) -> list[str]:
    if not data_dir.is_dir():
        return []
    return sorted(
        p.stem.upper()
        for p in data_dir.glob("*.json")
        if p.name not in SKIP_FILES and not p.name.endswith(".history.json")
    )


def _resolve_effective_price(
    config: dict[str, Any],
    fund_prices: dict[str, Any],
    snapshot_only: bool,
) -> tuple[float | None, str]:
    overrides = _dict(_dict(_dict(config, "model"), "preferences"), "overrides")
    override_price = _to_positive_finite(overrides.get("price"))
    if override_price is not None:
        return override_price, "override"

    symbol = str(config.get("symbol") or "").upper()
    # The bare fund price map has no observation time to compare to the session.
    live_price = (
        None
        if snapshot_only or "refresh" in config
        else _to_positive_finite(fund_prices.get(symbol))
    )
    if live_price is not None:
        return live_price, "static_fund_data"

    market_price = _to_positive_finite(_dict(config, "market").get("price"))
    return (market_price, "config_snapshot") if market_price is not None else (None, "unavailable")


def _long_only_shares(raw: Any, symbol: str) -> float:
    try:
        shares = float(raw)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"Missing or invalid shares for {symbol}") from None
    if isinstance(raw, bool) or not math.isfinite(shares) or shares < 0:
        raise ValueError(f"Invalid long-only shares for {symbol}")
    return shares


def _compute_portfolio_weights(
    configs: dict[str, dict[str, Any]],
    fund_prices: dict[str, Any],
    holdings: dict[str, Any],
    snapshot_only: bool,
) -> dict[str, float]:
    """Require a complete marked book before normalizing any holding."""
    positions = holdings or {sym: _dict(cfg, "position") for sym, cfg in configs.items()}
    values: dict[str, float] = {}
    for ticker, details in positions.items():
        sym = ticker.upper()
        raw = details.get("shares", None if holdings else 0) if isinstance(details, dict) else None
        shares = _long_only_shares(raw, sym)
        if shares == 0:
            continue
        if sym in values:
            raise ValueError(f"Duplicate held position {sym}")
        price, _ = _resolve_effective_price(configs.get(sym, {}), fund_prices, snapshot_only)
        if price is None:
            raise ValueError(f"Missing config or price for held position {sym}")
        value = shares * price
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid market value for held position {sym}")
        values[sym] = value
    total = sum(values.values())
    if not math.isfinite(total):
        raise ValueError("Invalid portfolio market value")
    if total <= 0:
        return {sym: 0.0 for sym in configs}
    return {sym: values.get(sym, 0.0) / total for sym in configs}


def _resolve_effective_eps(overrides: dict[str, Any], market: dict[str, Any]) -> float | None:
    raw_override = overrides.get("eps")
    if raw_override is not None and raw_override != "":
        return _to_finite(raw_override)
    return _to_finite(market.get("eps"))


def _resolve_volatility(
    overrides: dict[str, Any], risk: dict[str, Any], market: dict[str, Any]
) -> float | None:
    for candidate in (
        overrides.get("volatility"),
        risk.get("volatility"),
        market.get("volatility"),
    ):
        if candidate is None or candidate == "":
            continue
        parsed = _to_finite(candidate)
        return parsed if parsed is not None and parsed >= 0 else None
    return None


def _resolve_dividend_rate(market: dict[str, Any]) -> float:
    raw_div = market.get("dividendYield")
    if raw_div in (None, ""):
        return 0.0
    parsed = _to_finite(raw_div)
    return min(0.25, max(0.0, parsed / 100.0)) if parsed is not None else 0.0


def _resolve_benchmark(prefs: dict[str, Any]) -> float:
    bench_obj = prefs.get("benchmark")
    raw = bench_obj.get("value") if isinstance(bench_obj, dict) else bench_obj
    parsed = _to_finite(raw)
    return parsed if parsed is not None else 0.065


def _finite_or(value: Any, default: float) -> float:
    parsed = _to_finite(value)
    return parsed if parsed is not None else default


def _positive_or(value: Any, default: float) -> float:
    parsed = _to_positive_finite(value)
    return parsed if parsed is not None else default


def _extract_model_inputs(config: dict[str, Any], price: float | None) -> dict[str, Any]:
    prefs = _dict(_dict(config, "model"), "preferences")
    overrides = _dict(prefs, "overrides")
    market = _dict(config, "market")
    risk = _dict(config, "risk")
    constraints = _dict(_dict(config, "position"), "constraints")

    max_w_val = _to_finite(constraints.get("maxWeight"))
    w_max = max_w_val if max_w_val is not None and max_w_val >= 0 else 0.3
    return {
        "price": price,
        "eps": _resolve_effective_eps(overrides, market),
        # A forward sell-side estimate cannot replace the operating run rate at t=0.
        "forwardEps": (
            None
            if overrides.get("epsBasis") == "taxedOperating"
            else _to_finite(market.get("forwardEps"))
        ),
        "researchHold": prefs.get("researchHold"),
        "horizon": _positive_or(prefs.get("horizon"), 5.0),
        "targetCagr": _finite_or(prefs.get("targetCagr"), 0.12),
        "benchmark": _resolve_benchmark(prefs),
        "riskFreeRate": _finite_or(prefs.get("riskFreeRate"), DEFAULT_RISK_FREE_RATE),
        "kellyScale": _finite_or(prefs.get("kellyScale"), 0.5),
        "maxDrawdown": _finite_or(prefs.get("maxDrawdown"), DEFAULT_MAX_DRAWDOWN),
        "drawdownTolerance": _finite_or(prefs.get("drawdownTolerance"), DEFAULT_DRAWDOWN_TOLERANCE),
        "volatility": (
            _resolve_volatility(overrides, risk, market) if permitted(config, "sizing") else None
        ),
        "divRate": _resolve_dividend_rate(market),
        "maxWeight": w_max,
        "deadband": max(0.005, 0.10 * w_max),
    }


def _evaluate_gate1(
    config: dict[str, Any],
    latest_journal: dict[str, Any] | None,
    eps: float | None,
) -> tuple[bool, list[str]]:
    action = str((latest_journal or {}).get("action") or "").strip().upper()
    tip = _to_finite((config.get("belief_state") or {}).get("thesis_intact_probability"))
    checks = (
        ("journal-closed", action in {"CLOSE_LONG", "EXIT"}),
        ("scenarios-retired", bool(config.get("scenarios")) and not _active_scenarios(config)),
        ("non-positive-eps", eps is None or eps <= 0),
        ("thesis-intact-low", tip is not None and tip < 0.15),
    )
    reasons = [label for label, tripped in checks if tripped]
    return bool(reasons), reasons


def _nested_float(obj: dict[str, Any], group_key: str, leaf_key: str) -> float | None:
    group = obj.get(group_key)
    raw = group.get(leaf_key) if isinstance(group, dict) else obj.get(leaf_key)
    return _to_finite(raw)


def _scenario_inputs_valid(prob: float | None, cagr: float | None, exit_pe: float | None) -> bool:
    if prob is None or cagr is None or exit_pe is None:
        return False
    return 0 <= prob <= 1 and exit_pe > 0


def extract_two_stage_growth(
    growth: dict[str, Any] | None, horizon: float
) -> tuple[float | None, float | None]:
    """Return validated (nearTermCagr, nearTermYears) when active for horizon."""
    if not isinstance(growth, dict) or horizon <= 0:
        return None, None
    near_cagr = _to_finite(growth.get("nearTermCagr"))
    near_years = _to_positive_finite(growth.get("nearTermYears"))
    if near_cagr is None or near_years is None or near_years >= horizon or 1.0 + near_cagr <= 0:
        return None, None
    return near_cagr, near_years


def _interim_eps(eps: float, first: float, near_cagr: float, years: float, elapsed: float) -> float:
    """Interpolate through year one and rejoin the original stage endpoint."""
    if elapsed <= 1:
        return eps * math.pow(first / eps, elapsed)
    end = eps * (1 + near_cagr) ** years
    return first * math.pow(end / first, (elapsed - 1) / (years - 1))


def resolve_scenario_eps_at_time(
    eps: float,
    growth: dict[str, Any] | None,
    elapsed_years: float,
    horizon: float,
    *,
    dg: float = 0.0,
    start_eps: float | None = None,
) -> float | None:
    """Project EPS at elapsed_years using 1-stage or 2-stage scenario growth."""
    if not isinstance(growth, dict) or eps <= 0 or elapsed_years < 0 or horizon <= 0:
        return None
    fade_cagr = _to_finite(growth.get("epsCagr"))
    if fade_cagr is None or 1.0 + fade_cagr + dg <= 0:
        return None
    # Signed fiscal observations can cross zero. Interpolate only between
    # observations. The final point still responds to the authored CAGR.
    interim = growth.get("interimEps")
    if interim is not None and elapsed_years < horizon:
        if (
            not isinstance(interim, list)
            or len(interim) != math.ceil(horizon) - 1
            or not all(_is_finite_number(v) for v in interim)
        ):
            return None
        left = eps if start_eps is None else start_eps
        if not _is_finite_number(left):
            return None
        start = 0.0
        terminal = resolve_scenario_eps_at_time(eps, growth, horizon, horizon, dg=dg)
        if terminal is None:
            return None
        for i, right in enumerate([*interim, terminal]):
            end = horizon - len(interim) + i
            if elapsed_years <= end:
                return float(left + (right - left) * (elapsed_years - start) / (end - start))
            start, left = end, right
    near_cagr, near_years = extract_two_stage_growth(growth, horizon)
    if near_cagr is not None and near_years is not None:
        if 1.0 + near_cagr + dg <= 0:
            return None
        stage1_years = min(elapsed_years, near_years)
        stage2_years = max(0.0, elapsed_years - near_years)
        val = (
            eps
            * ((1.0 + near_cagr + dg) ** stage1_years)
            * ((1.0 + fade_cagr + dg) ** stage2_years)
        )
        first = _to_positive_finite(growth.get("firstYearEps"))
        if first is not None and near_years > 1 and 0 < elapsed_years < near_years:
            # Preserve the same proportional sensitivity to a parallel growth shock.
            shock = (1 + near_cagr + dg) / (1 + near_cagr)
            val = (
                _interim_eps(eps, first, near_cagr, near_years, elapsed_years)
                * shock**elapsed_years
            )
    else:
        val = eps * ((1.0 + fade_cagr + dg) ** elapsed_years)
    return float(val) if math.isfinite(val) and val > 0 else None


def _parse_single_outcome(
    scenario: dict[str, Any],
    eps: float,
    price: float,
    horizon: float,
    div_rate: float,
    dg: float,
    adjustments: tuple[float, float] = (1.0, 0.0),
) -> dict[str, Any] | None:
    prob = _to_finite(scenario.get("prob"))
    cagr = _nested_float(scenario, "growth", "epsCagr")
    exit_pe = _nested_float(scenario, "valuation", "exitPe")
    if not _scenario_inputs_valid(prob, cagr, exit_pe):
        return None
    assert prob is not None and cagr is not None and exit_pe is not None
    growth_dict = (
        _dict(scenario, "growth") if isinstance(scenario.get("growth"), dict) else {"epsCagr": cagr}
    )
    terminal_eps = resolve_scenario_eps_at_time(eps, growth_dict, horizon, horizon, dg=dg)
    if terminal_eps is None:
        return None
    dilution, cash = adjustments
    terminal_eps /= dilution
    cash = _dict(scenario, "valuation").get("exitCashPerShare", cash)
    if not _is_finite_number(cash):
        return None
    dividend_factor = (1 + div_rate) ** horizon
    tv = (terminal_eps * exit_pe + cash) * dividend_factor
    if not math.isfinite(tv) or tv <= 0:
        return None
    near_cagr, near_years = extract_two_stage_growth(growth_dict, horizon)
    mult = tv / price
    sid = str(scenario.get("id") or scenario.get("name") or "scenario")
    return {
        "id": sid,
        "name": str(scenario.get("name") or sid),
        "prob": prob,
        "epsCagr": cagr + dg,
        "nearTermCagr": (near_cagr + dg) if near_cagr is not None else None,
        "nearTermYears": near_years,
        "firstYearEps": growth_dict.get("firstYearEps"),
        "terminalEps": terminal_eps,
        "exitPe": exit_pe,
        "terminalTotalValue": tv,
        "cashTotalValue": cash * dividend_factor,
        "dilutionFactor": dilution,
        "multiple": mult,
        "totalReturnCagr": mult ** (1 / horizon) - 1,
        "drivers": scenario.get("drivers"),
    }


def _build_scenario_outcomes(
    config: dict[str, Any],
    eps: float,
    price: float,
    horizon: float,
    div_rate: float,
    dg: float = 0.0,
    *,
    prob_override: dict[str, float] | None = None,
    base_cagr_delta: float = 0.0,
    base_id: str | None = None,
) -> list[dict[str, Any]] | None:
    active = _active_scenarios(config)
    if not active or eps <= 0 or price <= 0:
        return None
    # Check the authored state before applying counterfactual prices, EPS or horizons.
    aliases = {"multiple", "precomputedMultiple", "scenarioCagr", "precomputedCagr"}
    if any(aliases.intersection(s) for s in active) and compute_scenario_metrics(config) is None:
        return None
    adjustments = _resolve_balance_adjustments(
        _dict(_dict(config, "model"), "preferences"), _dict(config, "market"), horizon
    )
    if adjustments is None:
        return None
    outcomes: list[dict[str, Any]] = []
    for scenario in active:
        sid = str(scenario.get("id") or scenario.get("name") or "scenario")
        eff_dg = dg + (base_cagr_delta if base_id is not None and sid == base_id else 0.0)
        eff_scenario = (
            {**scenario, "prob": prob_override[sid]}
            if prob_override is not None and sid in prob_override
            else scenario
        )
        parsed = _parse_single_outcome(
            eff_scenario, eps, price, horizon, div_rate, eff_dg, adjustments
        )
        if parsed is None:
            return None
        outcomes.append(parsed)
    prob_sum = sum(o["prob"] for o in outcomes)
    return outcomes if math.isclose(prob_sum, 1.0, rel_tol=0.0, abs_tol=1e-9) else None


def _classify_zone(
    price: float, bands: dict[str, float], geo_cagr: float, r_tgt: float, benchmark: float = 0.065
) -> str:
    if price <= bands["strongBuy"] and geo_cagr >= r_tgt:
        return "DEEP_VALUE"
    if price <= bands["buy"] and geo_cagr >= benchmark:
        return "BUY"
    if price <= bands["fair"]:
        return "FAIR"
    if price <= bands["sell"]:
        return "RICH"
    return "OVERVALUED"


def _compute_valuation_summary(
    outcomes: list[dict[str, Any]],
    inputs: dict[str, Any],
) -> dict[str, Any]:
    price = float(inputs["price"])
    horizon = float(inputs["horizon"])
    e_tv = float(sum(o["prob"] * o["terminalTotalValue"] for o in outcomes))
    e_mult = e_tv / price
    expected_cagr = e_mult ** (1 / horizon) - 1
    geo_cagr = math.exp(sum(o["prob"] * math.log(o["multiple"]) for o in outcomes) / horizon) - 1

    r_tgt = float(inputs["targetCagr"])
    r_rf = float(inputs["riskFreeRate"])
    bands = {
        "strongBuy": e_tv / ((1 + r_tgt + 0.05) ** horizon),
        "buy": e_tv / ((1 + r_tgt) ** horizon),
        "fair": e_tv / ((1 + float(inputs["benchmark"])) ** horizon),
        "sell": e_tv / ((1 + r_rf) ** horizon),
    }

    kelly_states = [(o["prob"], o["totalReturnCagr"]) for o in outcomes if o["prob"] > 0]
    resid_sigma = compute_residual_volatility(inputs["volatility"], kelly_states)
    full_k = solve_gh7_kelly(kelly_states, resid_sigma, r_rf, KELLY_FRACTION_CAP)
    scaled_k = full_k * float(inputs["kellyScale"]) if full_k is not None else None
    w_rec = min(scaled_k, float(inputs["maxWeight"])) if scaled_k is not None else None
    max_dd = float(inputs["maxDrawdown"])
    dd_tol = float(inputs["drawdownTolerance"])
    brb_k = solve_brb_kelly(
        kelly_states,
        resid_sigma,
        r_rf,
        KELLY_FRACTION_CAP,
        max_drawdown=max_dd,
        drawdown_tolerance=dd_tol,
    )
    brb_dd_bound = (
        compute_brb_drawdown_bound(
            kelly_states,
            resid_sigma,
            scaled_k,
            risk_free_rate=r_rf,
            max_drawdown=max_dd,
        )
        if scaled_k is not None
        else None
    )

    min_ret = min(ret for _, ret in kelly_states)
    persistent_bear_brb_bound = (
        compute_brb_drawdown_bound(
            [(1.0, min_ret)],
            resid_sigma,
            scaled_k,
            risk_free_rate=r_rf,
            max_drawdown=max_dd,
        )
        if scaled_k is not None
        else None
    )

    return {
        "expectedTerminalTotalValue": e_tv,
        "expectedMultiple": e_mult,
        "expectedCagr": expected_cagr,
        "geometricCagr": geo_cagr,
        "bands": bands,
        "zone": _classify_zone(price, bands, geo_cagr, r_tgt, float(inputs["benchmark"])),
        "fullKelly": full_k,
        "scaledKelly": scaled_k,
        "brbKelly": brb_k,
        "brbDrawdownBound": brb_dd_bound,
        "persistentBearBrbBound": persistent_bear_brb_bound,
        "buyBoundary": min(
            bands["buy"], price * ((1 + geo_cagr) / (1 + float(inputs["benchmark"]))) ** horizon
        ),
        "researchHold": inputs.get("researchHold"),
        "recommendedWeight": None if inputs.get("researchHold") else w_rec,
    }


PRIOR_PROB_DELTAS: tuple[float, ...] = (-0.10, 0.0, 0.10)
PRIOR_BASE_CAGR_DELTAS: tuple[float, ...] = (-0.03, 0.0, 0.03)
PRIOR_SENSITIVITY_FRAGILE_SPREAD = 0.15


def _shift_bear_probability(
    outcomes: list[dict[str, Any]],
    bear_id: str,
    base_id: str,
    bull_id: str,
    delta_bear: float,
) -> dict[str, float]:
    probs = {o["id"]: float(o["prob"]) for o in outcomes}
    p_bear_new = min(max(probs[bear_id] + delta_bear, 0.0), 1.0)
    applied = p_bear_new - probs[bear_id]
    probs[bear_id] = p_bear_new
    rem = -applied
    for target_id in (base_id, bull_id):
        if target_id == bear_id or abs(rem) <= 1e-12:
            continue
        updated = min(max(probs[target_id] + rem, 0.0), 1.0)
        rem -= updated - probs[target_id]
        probs[target_id] = updated
    total = sum(probs.values())
    if total > 0:
        probs = {k: v / total for k, v in probs.items()}
    return probs


def return_tests(weights: Row, exits: Row, inputs: Row) -> Row:
    """Exits include reinvested distributions. Apply each return test independently."""
    years, price = inputs["horizon"], inputs["price"]
    mean = sum(weights[k] * exits[k] for k in weights)
    geometric = math.exp(sum(weights[k] * math.log(exits[k]) for k in weights))
    discount = (1 + inputs["benchmark"]) ** years
    hurdle = mean / (1 + inputs["targetCagr"]) ** years
    boundary = min(hurdle, geometric / discount)
    return dict(
        fair=mean / discount,
        meanBoundary=hurdle,
        buyBoundary=boundary,
        expectedCagr=(mean / price) ** (1 / years) - 1,
        geometricCagr=(geometric / price) ** (1 / years) - 1,
        clearsReturns=price <= boundary,
    )


def _transfers(weights: Row) -> list[Row]:
    """Test all feasible destinations in both directions. Never clip or renormalize."""
    moves = [weights]
    for shift, share in product((-0.1, 0.1), (0, 0.5, 1)):
        trial = dict(
            bear=weights["bear"] + shift,
            base=weights["base"] - shift * (1 - share),
            bull=weights["bull"] - shift * share,
        )
        if min(trial.values()) >= 0:
            moves.append(trial)
    return moves


def _joint_sensitivity(config: Row, outcomes: list[Row], inputs: Row) -> Row | None:
    if len(outcomes) != 3 or {o["id"] for o in outcomes} != {"bear", "base", "bull"}:
        return None
    weights = {o["id"]: o["prob"] for o in outcomes}
    rows = []
    for growth in PRIOR_BASE_CAGR_DELTAS:
        stressed = _build_scenario_outcomes(
            config,
            inputs["eps"],
            inputs["price"],
            inputs["horizon"],
            inputs["divRate"],
            base_id="base",
            base_cagr_delta=growth,
        )
        if not stressed:
            continue
        base = next(o for o in stressed if o["id"] == "base")
        exits = {o["id"]: o["terminalTotalValue"] for o in stressed}
        for multiple in (-0.1, 0.0, 0.1):
            # Reprice operating earnings alone. Cash already has its dividend factor.
            exits["base"] = base["terminalTotalValue"] + multiple * (
                base["terminalTotalValue"] - base["cashTotalValue"]
            )
            if exits["base"] <= 0:
                continue
            for mix in _transfers(weights):
                rows.append(
                    dict(
                        weights=mix,
                        growthDelta=growth,
                        multipleChange=multiple,
                        **return_tests(mix, exits, inputs),
                    )
                )
    if not rows:
        return None
    bounds = [r["buyBoundary"] for r in rows]
    return dict(
        grid=rows,
        boundaryRange=[min(bounds), max(bounds)],
        crossesReturns=min(bounds) < inputs["price"] <= max(bounds),
        researchHold=inputs.get("researchHold"),
    )


def _compute_prior_sensitivity(
    config: dict[str, Any],
    outcomes: list[dict[str, Any]],
    inputs: dict[str, Any],
) -> dict[str, Any] | None:
    """Compute a 3x3 sensitivity band over p_bear (+/-10pp) and base epsCagr (+/-3pp)."""
    eps = inputs.get("eps")
    price = inputs.get("price")
    if eps is None or price is None or eps <= 0 or price <= 0 or len(outcomes) < 2:
        return None
    bear_o = _find_role_outcome(outcomes, "bear")
    base_o = _find_role_outcome(outcomes, "base")
    bull_o = _find_role_outcome(outcomes, "bull")
    horizon = float(inputs["horizon"])
    div_rate = float(inputs["divRate"])
    r_rf = float(inputs["riskFreeRate"])
    kelly_scale = float(inputs["kellyScale"])

    grid: list[dict[str, Any]] = []
    cagrs: list[float] = []
    scaled_kellys: list[float] = []

    for dp_bear in PRIOR_PROB_DELTAS:
        prob_map = _shift_bear_probability(
            outcomes, bear_o["id"], base_o["id"], bull_o["id"], dp_bear
        )
        for dg_base in PRIOR_BASE_CAGR_DELTAS:
            perturbed = _build_scenario_outcomes(
                config,
                float(eps),
                float(price),
                horizon,
                div_rate,
                prob_override=prob_map,
                base_cagr_delta=dg_base,
                base_id=base_o["id"],
            )
            if perturbed is None:
                continue
            e_tv = float(sum(o["prob"] * o["terminalTotalValue"] for o in perturbed))
            e_cagr = (e_tv / float(price)) ** (1.0 / horizon) - 1.0
            kelly_states = [(o["prob"], o["totalReturnCagr"]) for o in perturbed if o["prob"] > 0]
            resid_sigma = compute_residual_volatility(inputs["volatility"], kelly_states)
            full_k = solve_gh7_kelly(kelly_states, resid_sigma, r_rf, KELLY_FRACTION_CAP)
            scaled_k = full_k * kelly_scale if full_k is not None else None
            cagrs.append(e_cagr)
            if scaled_k is not None:
                scaled_kellys.append(scaled_k)
            grid.append(
                {
                    "deltaPBear": dp_bear,
                    "deltaBaseCagr": dg_base,
                    "expectedCagr": e_cagr,
                    "scaledKelly": scaled_k,
                }
            )

    if not grid:
        return None
    kelly_range: list[float] | None = None
    fragile = False
    if scaled_kellys:
        k_min, k_max = min(scaled_kellys), max(scaled_kellys)
        kelly_range = [k_min, k_max]
        fragile = (k_max - k_min) >= PRIOR_SENSITIVITY_FRAGILE_SPREAD
    return {
        "probDeltas": list(PRIOR_PROB_DELTAS),
        "baseCagrDeltas": list(PRIOR_BASE_CAGR_DELTAS),
        "expectedCagrRange": [min(cagrs), max(cagrs)],
        "scaledKellyRange": kelly_range,
        "fragile": fragile,
        "grid": grid,
    }


def _compute_horizon_sensitivity(
    config: dict[str, Any],
    inputs: dict[str, Any],
    horizons: tuple[int, ...] = (3, 5, 10),
) -> list[dict[str, Any]]:
    eps = inputs.get("eps")
    price = inputs.get("price")
    if eps is None or price is None or eps <= 0 or price <= 0:
        return []
    r_rf = float(inputs["riskFreeRate"])
    out: list[dict[str, Any]] = []
    # An explicit exit balance is valid only at the authored fiscal end.
    if any("exitCashPerShare" in _dict(s, "valuation") for s in _active_scenarios(config)):
        return []
    for horizon_val in horizons:
        outcomes = _build_scenario_outcomes(
            config,
            float(eps),
            float(price),
            float(horizon_val),
            float(inputs["divRate"]),
        )
        if outcomes is None:
            continue
        e_tv = float(sum(o["prob"] * o["terminalTotalValue"] for o in outcomes))
        e_cagr = (e_tv / float(price)) ** (1.0 / horizon_val) - 1.0
        kelly_states = [(o["prob"], o["totalReturnCagr"]) for o in outcomes if o["prob"] > 0]
        resid_sigma = compute_residual_volatility(inputs["volatility"], kelly_states)
        full_k = solve_gh7_kelly(kelly_states, resid_sigma, r_rf, KELLY_FRACTION_CAP)
        out.append(
            {
                "horizon": horizon_val,
                "expectedCagr": e_cagr,
                "fullKelly": full_k,
            }
        )
    return out


def _find_role_outcome(outcomes: list[dict[str, Any]], role: str) -> dict[str, Any]:
    for o in outcomes:
        if o["id"].strip().lower().startswith(role) or o["name"].strip().lower().startswith(role):
            return o
    ordered = sorted(outcomes, key=lambda o: o["terminalTotalValue"])
    if role == "bear":
        return ordered[0]
    if role == "bull":
        return ordered[-1]
    return ordered[len(ordered) // 2]


def _extract_scenario_cagrs(config: dict[str, Any]) -> list[float]:
    cagrs: list[float] = []
    horizon = _positive_or(_dict(_dict(config, "model"), "preferences").get("horizon"), 5.0)
    for scenario in _active_scenarios(config):
        growth = scenario.get("growth")
        raw = growth.get("epsCagr") if isinstance(growth, dict) else scenario.get("epsCagr")
        cagr = _to_finite(raw)
        if cagr is not None:
            cagrs.append(cagr)
        near_cagr, _ = extract_two_stage_growth(
            growth if isinstance(growth, dict) else None, horizon
        )
        if near_cagr is not None:
            cagrs.append(near_cagr)
    return cagrs


def _solve_uniform_growth_shift(
    config: dict[str, Any],
    inputs: dict[str, Any],
    tv_star: float,
) -> float | None:
    cagrs = _extract_scenario_cagrs(config)
    if not cagrs:
        return None
    eps = float(inputs["eps"])
    price = float(inputs["price"])
    horizon = float(inputs["horizon"])
    div_rate = float(inputs["divRate"])
    lo = max(-0.95, -(1.0 + min(cagrs)) + 1e-4)
    hi = 2.0

    def wealth(dg: float) -> float | None:
        outs = _build_scenario_outcomes(config, eps, price, horizon, div_rate, dg=dg)
        return float(sum(o["prob"] * o["terminalTotalValue"] for o in outs)) if outs else None

    w_lo, w_hi = wealth(lo), wealth(hi)
    if w_lo is None or w_hi is None or tv_star < w_lo or tv_star > w_hi:
        return None
    return _bisect(lo, hi, 80, lambda m: (w := wealth(m)) is None or w < tv_star)


def _solve_bear_prob_inversion(
    outcomes: list[dict[str, Any]], tv_star: float
) -> tuple[float | None, float]:
    bear = _find_role_outcome(outcomes, "bear")
    if bear["prob"] >= 1.0:
        return None, float(bear["prob"])
    tv_non_bear = sum(o["prob"] * o["terminalTotalValue"] for o in outcomes if o is not bear) / (
        1.0 - bear["prob"]
    )
    denom = tv_non_bear - bear["terminalTotalValue"]
    if abs(denom) <= 1e-12:
        return None, float(bear["prob"])
    return float((tv_non_bear - tv_star) / denom), float(bear["prob"])


def _solve_base_inversion(
    outcomes: list[dict[str, Any]],
    inputs: dict[str, Any],
    tv_star: float,
) -> tuple[float | None, float | None, dict[str, Any]]:
    base = _find_role_outcome(outcomes, "base")
    if base["prob"] <= 0:
        return None, None, base
    tv_others = sum(o["prob"] * o["terminalTotalValue"] for o in outcomes if o is not base)
    tv_base_star = (tv_star - tv_others) / base["prob"]
    tv_base_star -= base.get("cashTotalValue", 0.0)
    if tv_base_star <= 0:
        return None, None, base
    eps = float(inputs["eps"]) / base.get("dilutionFactor", 1.0)
    horizon = float(inputs["horizon"])
    div_rate = float(inputs["divRate"])
    div_factor = (1.0 + div_rate) ** horizon
    near_cagr = base.get("nearTermCagr")
    near_years = base.get("nearTermYears")
    if near_cagr is not None and near_years is not None and 0 < near_years < horizon:
        stage1_factor = (1.0 + float(near_cagr)) ** float(near_years)
        rem_years = horizon - float(near_years)
        g_star = (tv_base_star / (eps * stage1_factor * base["exitPe"] * div_factor)) ** (
            1.0 / rem_years
        ) - 1.0
    else:
        g_star = (tv_base_star / (eps * base["exitPe"] * div_factor)) ** (1.0 / horizon) - 1.0
    pe_star = tv_base_star / (float(base["terminalEps"]) * div_factor)
    return float(g_star), float(pe_star), base


def _invert_price_at_anchor(
    config: dict[str, Any],
    outcomes: list[dict[str, Any]],
    inputs: dict[str, Any],
    label: str,
    rate: float,
    v_anchor: float,
) -> dict[str, Any]:
    price = float(inputs["price"])
    horizon = float(inputs["horizon"])
    tv_star = price * ((1 + rate) ** horizon)
    p_bear_star, model_bear_prob = _solve_bear_prob_inversion(outcomes, tv_star)
    g_base_star, exit_pe_base_star, base = _solve_base_inversion(outcomes, inputs, tv_star)

    tv_values = [o["terminalTotalValue"] for o in outcomes]
    tail_flags: list[str] = []
    if tv_star < min(tv_values):
        tail_flags.append("UNMODELED_LEFT_TAIL")
    elif tv_star > max(tv_values):
        tail_flags.append("UNMODELED_RIGHT_TAIL")

    return {
        "anchor": label,
        "discountRate": rate,
        "anchorPrice": v_anchor,
        "logGap": math.log(price / v_anchor) if v_anchor > 0 else None,
        "multipleRatio": price / v_anchor if v_anchor > 0 else None,
        "impliedBearProb": p_bear_star,
        "modelBearProb": model_bear_prob,
        "impliedBaseEpsCagr": g_base_star,
        "modelBaseEpsCagr": base["epsCagr"],
        "impliedBaseExitPe": exit_pe_base_star,
        "modelBaseExitPe": base["exitPe"],
        "uniformGrowthShift": _solve_uniform_growth_shift(config, inputs, tv_star),
        "tailFlags": tail_flags,
    }


def _half_kelly_for(
    config: dict[str, Any],
    eps_val: float,
    sigma_val: float | None,
    inputs: dict[str, Any],
    dg: float = 0.0,
) -> float | None:
    if sigma_val is None or eps_val <= 0:
        return None
    outs = _build_scenario_outcomes(
        config,
        eps_val,
        float(inputs["price"]),
        float(inputs["horizon"]),
        float(inputs["divRate"]),
        dg=dg,
    )
    if not outs:
        return None
    states = [(o["prob"], o["totalReturnCagr"]) for o in outs if o["prob"] > 0]
    resid_sigma = compute_residual_volatility(sigma_val, states)
    fk = solve_gh7_kelly(states, resid_sigma, float(inputs["riskFreeRate"]), KELLY_FRACTION_CAP)
    return fk * float(inputs["kellyScale"]) if fk is not None else None


def _solve_implied_sigma(
    config: dict[str, Any], inputs: dict[str, Any], target_hk: float
) -> float | None:
    eps = float(inputs["eps"])
    if target_hk <= 0 or target_hk > float(inputs["kellyScale"]) + 1e-9:
        return None
    hk_zero = _half_kelly_for(config, eps, 0.0, inputs)
    hk_hi = _half_kelly_for(config, eps, 3.0, inputs)
    if hk_zero is None or hk_zero < target_hk - 1e-6 or (hk_hi is not None and hk_hi > target_hk):
        return None
    return _bisect(
        0.0,
        3.0,
        60,
        lambda m: (v := _half_kelly_for(config, eps, m, inputs)) is not None and v > target_hk,
    )


def _kelly_bracket_valid(hk_lo: float | None, hk_hi: float | None, target_hk: float) -> bool:
    if hk_hi is None or hk_hi < target_hk - 1e-6:
        return False
    return not (hk_lo is not None and hk_lo > target_hk + 1e-6)


def _solve_kelly_growth_shift(
    config: dict[str, Any], inputs: dict[str, Any], target_hk: float
) -> float | None:
    sigma = inputs["volatility"]
    cagrs = _extract_scenario_cagrs(config)
    if target_hk <= 0 or sigma is None or not cagrs:
        return None
    if target_hk > float(inputs["kellyScale"]) + 1e-9:
        return None
    eps = float(inputs["eps"])
    lo = max(-0.8, -(1.0 + min(cagrs)) + 1e-4)
    hi = 2.0
    if not _kelly_bracket_valid(
        _half_kelly_for(config, eps, sigma, inputs, dg=lo),
        _half_kelly_for(config, eps, sigma, inputs, dg=hi),
        target_hk,
    ):
        return None
    return _bisect(
        lo,
        hi,
        60,
        lambda m: (v := _half_kelly_for(config, eps, sigma, inputs, dg=m)) is None or v < target_hk,
    )


def _compute_kelly_inversion(
    config: dict[str, Any],
    inputs: dict[str, Any],
    valuation: dict[str, Any] | None,
    w_curr: float,
) -> dict[str, Any] | None:
    if valuation is None:
        return None
    w_rec = valuation.get("recommendedWeight")
    fwd_eps = _to_positive_finite(inputs.get("forwardEps"))
    fwd_hk = _half_kelly_for(config, fwd_eps, inputs["volatility"], inputs) if fwd_eps else None
    triggered = w_rec is not None and w_curr > 0 and abs(w_curr - w_rec) > float(inputs["deadband"])
    w_target = min(w_curr, float(inputs["maxWeight"]))
    return {
        "triggered": triggered,
        "currentWeight": w_curr,
        "recommendedWeight": w_rec,
        "weightDelta": (w_curr - w_rec) if w_rec is not None else None,
        "targetWeightForInversion": w_target,
        "forwardEpsHalfKelly": fwd_hk,
        "impliedVolatility": _solve_implied_sigma(config, inputs, w_target) if triggered else None,
        "modelVolatility": inputs["volatility"],
        "impliedKellyGrowthShift": (
            _solve_kelly_growth_shift(config, inputs, w_target) if triggered else None
        ),
    }


def _counterfactual_fwd_fields(
    config: dict[str, Any], inputs: dict[str, Any], fwd_eps: float
) -> dict[str, Any]:
    outs = _build_scenario_outcomes(
        config, fwd_eps, float(inputs["price"]), float(inputs["horizon"]), inputs["divRate"]
    )
    cf_val = _compute_valuation_summary(outs, inputs) if outs else None
    if cf_val is None:
        return {
            "counterfactualBuyPrice": None,
            "counterfactualExpectedCagr": None,
            "counterfactualScaledKelly": None,
        }
    return {
        "counterfactualBuyPrice": cf_val["bands"]["buy"],
        "counterfactualExpectedCagr": cf_val["expectedCagr"],
        "counterfactualScaledKelly": cf_val["scaledKelly"],
    }


SCREENER_CONFLICT_MIN_SCORE = 75.0
EPS_OVERRIDE_DRIFT_THRESHOLD = 0.25


def _load_screener_valuation_map(data_dir: Path) -> dict[str, float]:
    raw = _load_json(data_dir / "screener_public.json")
    if not isinstance(raw, dict):
        return {}
    out: dict[str, float] = {}
    for item in raw.get("candidates") or []:
        if not isinstance(item, dict):
            continue
        sym = str(item.get("symbol") or "").strip().upper()
        val = _to_finite(item.get("valuationScore"))
        if sym and val is not None:
            out[sym] = val
    return out


def _check_eps_override_drift_flag(config: dict[str, Any]) -> dict[str, Any] | None:
    preferences = (config.get("model") or {}).get("preferences") or {}
    overrides = preferences.get("overrides") or {}
    market = config.get("market") or {}
    override_eps = _to_positive_finite(overrides.get("eps"))
    market_eps = _to_positive_finite(market.get("eps"))
    if override_eps is None or market_eps is None:
        return None
    rel_gap = override_eps / market_eps - 1.0
    if abs(rel_gap) <= EPS_OVERRIDE_DRIFT_THRESHOLD:
        return None
    return {
        "code": "EPS_OVERRIDE_DRIFT",
        "detail": f"overrides.eps ${override_eps:.2f} vs market.eps ${market_eps:.2f} ({rel_gap:+.1%})",
    }


def _check_screener_valuation_conflict_flag(
    sym: str,
    valuation: dict[str, Any] | None,
    screener_scores: dict[str, float] | None,
) -> dict[str, Any] | None:
    if not valuation or not screener_scores:
        return None
    val_score = screener_scores.get(sym)
    zone = str(valuation.get("zone") or "")
    if val_score is None or val_score < SCREENER_CONFLICT_MIN_SCORE:
        return None
    if zone not in ("OVERVALUED", "RICH"):
        return None
    return {
        "code": "SCREENER_VALUATION_CONFLICT",
        "detail": f"screener valuationScore {val_score:.1f} vs plot zone {zone}",
    }


def _check_fwd_eps_flag(config: dict[str, Any], inputs: dict[str, Any]) -> dict[str, Any] | None:
    eps = _to_positive_finite(inputs["eps"])
    fwd_eps = _to_positive_finite(inputs["forwardEps"])
    if eps is None or fwd_eps is None:
        return None
    rel_gap = fwd_eps / eps - 1.0
    if abs(rel_gap) <= FWD_EPS_REL_THRESHOLD:
        return None
    rollover_note = ""
    fy1 = _dict(_dict(_dict(config, "market"), "consensus"), "fy1")
    fy1_eps = _to_positive_finite(fy1.get("epsAvg"))
    if fy1_eps is not None and abs(fy1_eps / fwd_eps - 1.0) <= 0.05:
        n_txt = (
            f", n={int(fy1['analysts'])}" if isinstance(fy1.get("analysts"), (int, float)) else ""
        )
        rollover_note = f" [FY+1 consensus ${fy1_eps:.2f}{n_txt}]"
    return {
        "code": "FWD_EPS_DIVERGENCE",
        "detail": f"forwardEps ${fwd_eps:.2f} vs effective eps ${eps:.2f} ({rel_gap:+.1%}){rollover_note}",
        **_counterfactual_fwd_fields(config, inputs, fwd_eps),
    }


def _check_consensus_revision_flag(config: dict[str, Any]) -> dict[str, Any] | None:
    consensus = _dict(_dict(config, "market"), "consensus")
    hits: list[str] = []
    for key, label in (("fy0", "FY0"), ("fy1", "FY+1")):
        entry = _dict(consensus, key)
        rev90 = _to_finite(entry.get("rev90dPct"))
        if rev90 is not None and abs(rev90) > CONSENSUS_REV_SHIFT_THRESHOLD:
            up = entry.get("up30d")
            dn = entry.get("down30d")
            counts = f" ({int(up)}↑/{int(dn)}↓ 30d)" if up is not None and dn is not None else ""
            hits.append(f"{label} {rev90:+.1%} 90d{counts}")
    if not hits:
        return None
    return {
        "code": "STREET_REVISION_SHIFT",
        "detail": "; ".join(hits),
    }


def _extract_base_growth(config: dict[str, Any]) -> dict[str, Any] | None:
    for scen in _active_scenarios(config):
        if str(scen.get("id") or "").strip().lower() == "base":
            growth = _dict(scen, "growth")
            cagr = _to_finite(growth.get("epsCagr"))
            if cagr is not None and cagr > -1.0:
                return growth
    return None


def _format_base_growth_label(
    base_cagr: float, near_cagr: float | None, near_years: float | None
) -> str:
    if near_cagr is not None and near_years is not None:
        return f"2-stage {near_cagr:+.1%}x{near_years:g}y->{base_cagr:+.1%}"
    return f"{base_cagr:+.1%}"


def evaluate_scenario_consensus_gap(
    config: dict[str, Any],
    *,
    eps: float | None = None,
    horizon: float | None = None,
) -> dict[str, Any]:
    """Compare Base growth path (1-stage or 2-stage) against basis-matched FY+1 consensus (n >= 5)."""
    market = _dict(config, "market")
    prefs = _dict(_dict(config, "model"), "preferences")
    eff_eps = _to_positive_finite(eps)
    if eff_eps is None:
        eff_eps = _to_positive_finite(_dict(prefs, "overrides").get("eps")) or _to_positive_finite(
            market.get("eps")
        )
    if _dict(prefs, "overrides").get("epsBasis") == "taxedOperating":
        return {
            "status": "SKIP",
            "detail": "operating and consensus EPS bases differ",
            "flag": None,
        }
    base_growth = _extract_base_growth(config)
    base_cagr = _to_finite(base_growth.get("epsCagr")) if base_growth else None
    consensus = _dict(market, "consensus")
    fy1 = _dict(consensus, "fy1")
    fy1_eps = _to_positive_finite(fy1.get("epsAvg"))
    n1 = _to_finite(fy1.get("analysts"))
    if eff_eps is None or base_growth is None or base_cagr is None or fy1_eps is None:
        return {
            "status": "SKIP",
            "detail": "missing Base epsCagr, EPS, or FY+1 consensus",
            "flag": None,
        }
    if n1 is None or n1 < CONSENSUS_MIN_ANALYSTS:
        n_txt = f"n={int(n1)}" if n1 is not None else "n=0"
        return {
            "status": "SKIP",
            "detail": f"FY+1 analyst coverage too thin ({n_txt} < {CONSENSUS_MIN_ANALYSTS})",
            "flag": None,
        }

    h = float(
        horizon if horizon is not None else (_to_positive_finite(prefs.get("horizon")) or 5.0)
    )
    state = config.get("refresh", {})
    comparison = state.get("comparableGrowth")
    if comparison and state.get("matchedGrowth") is None:
        ov = _dict(prefs, "overrides")
        if (
            comparison.get("end") == fy1.get("fiscalEnd")
            and comparison.get("eps") == fy1_eps
            and comparison.get("asOf") == consensus.get("asOf")
            and comparison.get("initial") == eff_eps
            and comparison.get("basis") == ov.get("epsBasis")
            and comparison.get("start") == ov.get("baseEnd")
            and comparison.get("years") == base_growth.get("nearTermYears")
            and not eps_issue(fy1)
        ):
            model = resolve_scenario_eps_at_time(eff_eps, base_growth, comparison["years"], h)
            if model and model > 0:
                gap = fy1_eps / model - 1
                detail = f"Same-basis FY ending {fy1['fiscalEnd']} consensus {fy1_eps:.2f} vs Base {model:.2f} ({gap:+.1%}). Diagnostic only, adoption withheld."
                return dict(
                    status="WARN",
                    detail=detail,
                    flag=dict(code="SCENARIO_CONSENSUS_GAP", detail=detail, levelGap=gap),
                )
    if "refresh" in config and (
        config["refresh"].get("matchedGrowth") is None
        or base_growth.get("nearTermYears") != 2
        or not permitted(config, "valuation")
    ):
        return {"status": "SKIP", "detail": "No verified two-year consensus anchor", "flag": None}
    y2_eps = resolve_scenario_eps_at_time(eff_eps, base_growth, 2.0, h)
    term_eps = resolve_scenario_eps_at_time(eff_eps, base_growth, h, h)
    if y2_eps is None or term_eps is None:
        return {"status": "SKIP", "detail": "unable to project Base EPS path", "flag": None}

    level_gap = fy1_eps / y2_eps - 1.0
    fy0_eps = _to_positive_finite(_dict(consensus, "fy0").get("epsAvg"))
    for label, period in (("FY+1", fy1), ("FY0", _dict(consensus, "fy0"))):
        if period.get("epsAvg") is not None and (issue := eps_issue(period)):
            detail = f"{label} {issue}, consensus comparison withheld"
            return {
                "status": "WARN",
                "detail": detail,
                "flag": {"code": "CONSENSUS_DATA_INVALID", "detail": detail},
            }
    fy1_yoy = (fy1_eps / fy0_eps - 1.0) if fy0_eps is not None else _to_finite(fy1.get("epsGrowth"))
    near_cagr, near_years = extract_two_stage_growth(base_growth, h)
    yoy_ref = (
        near_cagr
        if (near_cagr is not None and near_years is not None and near_years >= 1.0)
        else base_cagr
    )
    yoy_gap = (fy1_yoy - yoy_ref) if fy1_yoy is not None else None
    fade_cagr = ((term_eps / fy1_eps) ** (1.0 / (h - 2.0)) - 1.0) if h > 2.0 else None

    yoy_txt = f"{fy1_yoy:+.1%} YoY, " if fy1_yoy is not None else ""
    fade_txt = (
        f"; implied Y3-{int(round(h))} fade {fade_cagr:+.1%}/yr" if fade_cagr is not None else ""
    )
    stage_txt = _format_base_growth_label(base_cagr, near_cagr, near_years)
    detail = (
        f"FY+1 ${fy1_eps:.2f} ({yoy_txt}n={int(n1)}) vs Base {stage_txt} "
        f"(Y2 ${y2_eps:.2f}, {level_gap:+.1%}{fade_txt})"
    )
    triggered = abs(level_gap) > SCENARIO_CONSENSUS_LEVEL_GAP or (
        yoy_gap is not None and abs(yoy_gap) > SCENARIO_CONSENSUS_YOY_GAP
    )
    if not triggered:
        return {"status": "PASS", "detail": detail, "flag": None}
    return {
        "status": "WARN",
        "detail": detail,
        "flag": {
            "code": "SCENARIO_CONSENSUS_GAP",
            "detail": detail,
            "fy1Eps": fy1_eps,
            "baseY2Eps": y2_eps,
            "levelGap": level_gap,
            "fy1Yoy": fy1_yoy,
            "impliedFadeCagr": fade_cagr,
        },
    }


def _check_scenario_consensus_gap_flag(
    config: dict[str, Any], inputs: dict[str, Any]
) -> dict[str, Any] | None:
    res = evaluate_scenario_consensus_gap(
        config, eps=inputs.get("eps"), horizon=float(inputs["horizon"])
    )
    flag = res.get("flag")
    return flag if isinstance(flag, dict) else None


def _check_consensus_dispersion_flag(config: dict[str, Any]) -> dict[str, Any] | None:
    consensus = _dict(_dict(config, "market"), "consensus")
    hits: list[str] = []
    for key, label in (("fy0", "FY0"), ("fy1", "FY+1")):
        entry = _dict(consensus, key)
        disp = _to_finite(entry.get("epsDispersionPct"))
        if disp is not None and disp > CONSENSUS_DISPERSION_THRESHOLD:
            lo = _to_finite(entry.get("epsLow"))
            hi = _to_finite(entry.get("epsHigh"))
            n = entry.get("analysts")
            rng = f" (${lo:.2f}-${hi:.2f})" if lo is not None and hi is not None else ""
            n_txt = f", n={int(n)}" if isinstance(n, (int, float)) else ""
            hits.append(f"{label} EPS spread {disp:.1%}{rng}{n_txt}")
    if not hits:
        return None
    return {
        "code": "STREET_DISPERSION_WIDE",
        "detail": "; ".join(hits),
    }


def _check_driver_drift_flags(
    outcomes: list[dict[str, Any]] | None, inputs: dict[str, Any]
) -> list[dict[str, Any]]:
    eps = inputs["eps"]
    if outcomes is None or eps is None or eps <= 0:
        return []
    flags: list[dict[str, Any]] = []
    model_horizon = float(inputs["horizon"])
    for o in outcomes:
        drv = o.get("drivers")
        if not isinstance(drv, dict):
            continue
        drv_eps = _to_positive_finite(drv.get("derivedEps"))
        if drv_eps is None:
            continue
        driver_horizon = _to_positive_finite(drv.get("horizonYears")) or model_horizon
        growth = {
            "epsCagr": o["epsCagr"],
            "nearTermCagr": o.get("nearTermCagr"),
            "nearTermYears": o.get("nearTermYears"),
            "firstYearEps": o.get("firstYearEps"),
        }
        model_eps = resolve_scenario_eps_at_time(float(eps), growth, driver_horizon, model_horizon)
        if model_eps is None:
            continue
        drift = model_eps / drv_eps - 1.0
        if abs(drift) > DRIVER_DRIFT_REL_THRESHOLD:
            flags.append(
                {
                    "code": "DRIVER_SCENARIO_DRIFT",
                    "scenarioId": o["id"],
                    "detail": (
                        f"{o['id']} scenario EPS ${model_eps:.2f} at {driver_horizon:g}y vs "
                        f"drivers.derivedEps ${drv_eps:.2f} ({drift:+.1%})"
                    ),
                }
            )
    return flags


def _check_ev_mc_flag(config: dict[str, Any]) -> dict[str, Any] | None:
    market = config.get("market") or {}
    ev = _to_positive_finite(market.get("enterpriseValue"))
    mc = _to_positive_finite(market.get("marketCap"))
    if ev is None or mc is None:
        return None
    ev_mc = ev / mc
    if EV_MC_LOW <= ev_mc <= EV_MC_HIGH:
        return None
    return {
        "code": "EV_MC_DISTORTION",
        "evToMc": ev_mc,
        "detail": f"EV/MarketCap = {ev_mc:.2f}x (outside 0.75x-1.25x)",
    }


def _sizing_conflict_text(
    action: str, w_curr: float, w_rec: float | None, deadband: float
) -> str | None:
    if action != "HOLD" or w_rec is None or abs(w_curr - w_rec) <= deadband:
        return None
    return f"latest journal HOLD vs sizing gap {w_curr - w_rec:+.1%}"


def _watch_conflict_text(action: str, zone: Any) -> str | None:
    if action != "WATCH" or zone not in {"DEEP_VALUE", "BUY"}:
        return None
    return f"latest journal WATCH vs zone {zone}"


def _stale_belief_text(belief_age: int | None) -> str | None:
    if belief_age is None or belief_age <= BELIEF_STALE_DAYS:
        return None
    return f"belief_state.as_of {belief_age}d old (> {BELIEF_STALE_DAYS}d)"


def _build_journal_conflict_flag(
    config: dict[str, Any],
    valuation: dict[str, Any] | None,
    w_curr: float,
    deadband: float,
    latest_journal: dict[str, Any] | None,
    as_of_date: date,
) -> dict[str, Any] | None:
    action = str((latest_journal or {}).get("action", "")).strip().upper()
    belief_date = _parse_iso_day(_dict(config, "belief_state").get("as_of"))
    belief_age = (as_of_date - belief_date).days if belief_date else None
    val = valuation or {}
    conflicts = [
        item
        for item in (
            None if val.get("researchHold") else _watch_conflict_text(action, val.get("zone")),
            _sizing_conflict_text(action, w_curr, val.get("recommendedWeight"), deadband),
            _stale_belief_text(belief_age),
        )
        if item
    ]
    return (
        {"code": "JOURNAL_ACTION_CONFLICT", "detail": "; ".join(conflicts)} if conflicts else None
    )


def _check_fcf_eps_flag(config: dict[str, Any], inputs: dict[str, Any]) -> dict[str, Any] | None:
    market = _dict(config, "market")
    fcf_conv = _to_finite(market.get("fcfConversion"))
    sbc_fcf_ps = _to_finite(market.get("sbcAdjustedFcfPerShare"))
    eps = _to_positive_finite(inputs.get("eps"))

    reasons: list[str] = []
    if fcf_conv is not None and fcf_conv < FCF_CONVERSION_MIN:
        reasons.append(f"FCF/NI = {fcf_conv:.0%} (< {FCF_CONVERSION_MIN:.0%})")
    if sbc_fcf_ps is not None and eps is not None:
        owner_ratio = sbc_fcf_ps / eps
        if owner_ratio < OWNER_EARNINGS_EPS_MIN:
            reasons.append(f"SBC-adj FCF/EPS = {owner_ratio:.0%} (< {OWNER_EARNINGS_EPS_MIN:.0%})")
    if not reasons:
        return None
    return {"code": "FCF_EPS_DIVERGENCE", "detail": "; ".join(reasons)}


def _check_dilution_flag(config: dict[str, Any]) -> dict[str, Any] | None:
    market = _dict(config, "market")
    share_cagr = _to_finite(market.get("netShareChange3y"))
    if share_cagr is None or share_cagr <= HIGH_DILUTION_THRESHOLD:
        return None
    return {
        "code": "HIGH_DILUTION",
        "detail": (
            f"netShareChange3y = {share_cagr:+.2%}/yr (> {HIGH_DILUTION_THRESHOLD:+.1%}/yr)"
        ),
    }


def _check_exit_pe_history_flag(
    config: dict[str, Any], outcomes: list[dict[str, Any]] | None
) -> dict[str, Any] | None:
    if not outcomes:
        return None
    hist_mult = _dict(_dict(config, "market"), "historicalMultiples")
    pe_p90 = _to_positive_finite(hist_mult.get("peP90"))
    pe_p75 = _to_positive_finite(hist_mult.get("peP75"))
    ceiling = pe_p90 if pe_p90 is not None else (1.25 * pe_p75 if pe_p75 is not None else None)
    if ceiling is None:
        return None

    base = next((o for o in outcomes if o.get("id") == "base"), None)
    if base is None:
        return None
    exit_pe = _to_positive_finite(base.get("exitPe"))
    if exit_pe is None or exit_pe <= ceiling:
        return None
    ref_label = f"p90 {pe_p90:.1f}x" if pe_p90 is not None else f"1.25*p75 {ceiling:.1f}x"
    return {
        "code": "EXIT_PE_ABOVE_HISTORY",
        "detail": f"base exitPe {exit_pe:.1f}x exceeds historical {ref_label}",
    }


def _resolve_owner_fcf_quality(config: dict[str, Any]) -> tuple[float, str]:
    base_scen = next(
        (s for s in _active_scenarios(config) if str(s.get("id") or "").strip().lower() == "base"),
        None,
    )
    if isinstance(base_scen, dict):
        drivers = _dict(base_scen, "drivers")
        valuation = _dict(base_scen, "valuation")
        term_fcf = _to_positive_finite(
            drivers.get("terminalFcfConversion")
            if drivers.get("terminalFcfConversion") is not None
            else valuation.get("terminalFcfConversion")
        )
        if term_fcf is not None and term_fcf <= 1.2:
            return min(0.95, max(0.50, term_fcf)), "terminal_driver_fcf"
        fade = _dict(_dict(drivers, "burnIn"), "fade")
        fade_g = _to_finite(fade.get("perpetual"))
        fade_roic = _to_positive_finite(fade.get("roic"))
        if fade_g is not None and fade_roic is not None and 0.0 <= fade_g < fade_roic:
            payout = 1.0 - fade_g / fade_roic
            return min(0.95, max(0.50, payout)), "operating_plan_fade"

    market = _dict(config, "market")
    prefs = _dict(_dict(config, "model"), "preferences")
    overrides = _dict(prefs, "overrides")
    eff_eps = _resolve_effective_eps(overrides, market)
    fcf_ps = _to_finite(market.get("fcfPerShare"))
    sbc_fcf = _to_finite(market.get("sbcAdjustedFcfPerShare"))
    fcf_conv = _to_finite(market.get("fcfConversion"))
    has_eps_override = overrides.get("eps") not in (None, "")
    candidates: list[tuple[float, str]] = []
    if (
        not has_eps_override
        and fcf_ps is not None
        and fcf_ps > 0
        and fcf_conv is not None
        and fcf_conv > 0
        and sbc_fcf is not None
    ):
        candidates.append(((sbc_fcf / fcf_ps) * fcf_conv, "sbc_fcf_conversion"))
    elif sbc_fcf is not None and eff_eps is not None and eff_eps > 0:
        candidates.append((sbc_fcf / eff_eps, "sbc_fcf_ratio"))
    if fcf_conv is not None:
        candidates.append((fcf_conv, "fcf_conversion"))
    if not candidates:
        return 0.80, "assumed_default"
    raw_q, source = min(candidates, key=lambda item: item[0])
    return min(0.95, max(0.50, raw_q)), source


def _classify_terminal_peg_issue(
    *,
    fade_cagr: float,
    exit_pe: float,
    terminal_peg: float,
    q_fcf: float,
    band_low: float,
    band_high: float,
    pe_p25: float | None,
) -> str | None:
    if (
        q_fcf >= 0.75
        and (fade_cagr >= 0.08 or terminal_peg < TERMINAL_PEG_MIN_COMPOUNDER)
        and terminal_peg < TERMINAL_PEG_MIN_COMPOUNDER
        and exit_pe < band_low
        and (pe_p25 is None or exit_pe < pe_p25)
    ):
        return (
            f"possible compounder over-penalization: Base exitPe {exit_pe:.1f}x "
            f"(terminal PEG {terminal_peg:.2f}) below H-model band {band_low:.1f}x-{band_high:.1f}x"
        )
    if q_fcf < 0.70 and terminal_peg > TERMINAL_PEG_MAX_LOW_FCF and exit_pe > band_high:
        return (
            f"rich terminal multiple on low-conversion earnings (q_fcf={q_fcf:.0%}): "
            f"Base exitPe {exit_pe:.1f}x (terminal PEG {terminal_peg:.2f}) > "
            f"H-model band {band_low:.1f}x-{band_high:.1f}x"
        )
    if terminal_peg > TERMINAL_PEG_MAX_GENERAL and exit_pe > band_high:
        return (
            f"Base exitPe {exit_pe:.1f}x implies terminal PEG {terminal_peg:.2f} "
            f"(> {TERMINAL_PEG_MAX_GENERAL:.1f}) above H-model band {band_low:.1f}x-{band_high:.1f}x"
        )
    return None


def evaluate_terminal_peg(config: dict[str, Any]) -> dict[str, Any]:
    """Evaluate Base exitPe against Stage-2 fade growth (Terminal PEG) & H-model FCF band."""
    base_scen = next(
        (s for s in _active_scenarios(config) if str(s.get("id") or "").strip().lower() == "base"),
        None,
    )
    if base_scen is None:
        return {"status": "SKIP", "detail": "missing active Base scenario", "flag": None}
    fade_cagr = _nested_float(base_scen, "growth", "epsCagr")
    exit_pe = _nested_float(base_scen, "valuation", "exitPe")
    if fade_cagr is None or exit_pe is None or exit_pe <= 0:
        return {"status": "SKIP", "detail": "missing Base epsCagr or exitPe", "flag": None}

    prefs = _dict(_dict(config, "model"), "preferences")
    market = _dict(config, "market")
    risk = _dict(config, "risk")
    r_rf = _finite_or(prefs.get("riskFreeRate"), DEFAULT_RISK_FREE_RATE)
    div_rate = _resolve_dividend_rate(market)
    vol = _resolve_volatility(_dict(prefs, "overrides"), risk, market)
    vol_premium = (
        H_MODEL_HIGH_VOL_PREMIUM if (vol is not None and vol > H_MODEL_HIGH_VOL_THRESHOLD) else 0.0
    )
    cost_of_equity = max(0.075, r_rf + H_MODEL_ERP + vol_premium)
    g_perp = min(0.045, max(0.02, 0.40 * fade_cagr))
    spread = max(0.035, cost_of_equity - g_perp)
    q_fcf, q_source = _resolve_owner_fcf_quality(config)
    warranted_pe = (q_fcf / spread) * (
        (1.0 + g_perp) + H_MODEL_HALF_LIFE_YEARS * max(0.0, fade_cagr - g_perp)
    )
    band_low, band_high = 0.75 * warranted_pe, 1.25 * warranted_pe
    # Lynch PEGY denominator: include dividend yield so dividend-paying ETFs/stalwarts aren't penalized
    terminal_peg = exit_pe / (100.0 * max(fade_cagr + div_rate, 0.02))
    pe_p25 = _to_positive_finite(_dict(market, "historicalMultiples").get("peP25"))
    issue = _classify_terminal_peg_issue(
        fade_cagr=fade_cagr,
        exit_pe=exit_pe,
        terminal_peg=terminal_peg,
        q_fcf=q_fcf,
        band_low=band_low,
        band_high=band_high,
        pe_p25=pe_p25,
    )
    metrics = {
        "fadeEpsCagr": fade_cagr,
        "baseExitPe": exit_pe,
        "terminalPeg": round(terminal_peg, 3),
        "ownerFcfQuality": round(q_fcf, 3),
        "ownerFcfSource": q_source,
        "warrantedExitPe": round(warranted_pe, 2),
        "warrantedExitPeBand": [round(band_low, 2), round(band_high, 2)],
    }
    if issue is not None:
        return {
            "status": "WARN",
            "detail": issue,
            "metrics": metrics,
            "flag": {"code": "TERMINAL_PEG_CONSISTENCY", "detail": issue, **metrics},
        }
    summary = (
        f"Base exitPe {exit_pe:.1f}x (terminal PEG {terminal_peg:.2f}) "
        f"vs H-model {warranted_pe:.1f}x [{band_low:.1f}x-{band_high:.1f}x, q_fcf={q_fcf:.0%}]"
    )
    return {"status": "PASS", "detail": summary, "metrics": metrics, "flag": None}


def _check_terminal_peg_flag(config: dict[str, Any]) -> dict[str, Any] | None:
    res = evaluate_terminal_peg(config)
    flag = res.get("flag")
    return flag if isinstance(flag, dict) else None


def infer_position_tier(config: dict[str, Any], policy: dict[str, Any] | None = None) -> str | None:
    """Classify an active ticker into its risk_policy positionCaps tier."""
    if not _active_scenarios(config):
        return None
    constraints = _dict(_dict(config, "position"), "constraints")
    max_w = _to_finite(constraints.get("maxWeight"))
    if max_w is not None and max_w <= 0:
        return None
    caps_cfg = _dict(policy, "positionCaps")
    core_min = _to_finite(caps_cfg.get("coreMinIntactProb")) or 0.80
    disc_min = _to_finite(caps_cfg.get("discountMinIntactProb")) or 0.50
    tip = _to_finite(_dict(config, "belief_state").get("thesis_intact_probability"))
    if max_w is not None and max_w >= 0.30 - 1e-9:
        return "broad_etf"
    if tip is not None and tip >= core_min - 1e-9 and (max_w is None or max_w >= 0.20 - 1e-9):
        return "core_compounder"
    if tip is not None and tip >= disc_min - 1e-9:
        return "cyclical_or_discount"
    return "probation_watchlist"


def _check_hygiene_flags(
    config: dict[str, Any],
    inputs: dict[str, Any],
    valuation: dict[str, Any] | None,
    outcomes: list[dict[str, Any]] | None,
    w_curr: float,
    latest_journal: dict[str, Any] | None,
    as_of_date: date,
    *,
    screener_scores: dict[str, float] | None = None,
) -> list[dict[str, Any]]:
    sym = str(config.get("symbol") or "").strip().upper()
    flags: list[dict[str, Any]] = []
    for maybe_flag in (
        _check_eps_override_drift_flag(config),
        _check_fwd_eps_flag(config, inputs),
        _check_ev_mc_flag(config),
        _check_fcf_eps_flag(config, inputs),
        _check_dilution_flag(config),
        _check_exit_pe_history_flag(config, outcomes),
        _check_terminal_peg_flag(config),
        _check_screener_valuation_conflict_flag(sym, valuation, screener_scores),
        _check_consensus_revision_flag(config),
        _check_consensus_dispersion_flag(config),
        _check_scenario_consensus_gap_flag(config, inputs),
    ):
        if maybe_flag is not None:
            flags.append(maybe_flag)
    flags.extend(_check_driver_drift_flags(outcomes, inputs))

    w_max, deadband = float(inputs["maxWeight"]), float(inputs["deadband"])
    if w_curr > w_max + deadband:
        flags.append(
            {
                "code": "CAP_BREACH",
                "detail": f"currentWeight {w_curr:.1%} exceeds maxWeight {w_max:.1%} + {deadband:.1%}",
            }
        )
    conflict_flag = _build_journal_conflict_flag(
        config, valuation, w_curr, deadband, latest_journal, as_of_date
    )
    if conflict_flag is not None:
        flags.append(conflict_flag)
    return flags


def _build_driver_leg_record(
    scenario_id: str, leg: dict[str, Any], rev_total: float
) -> dict[str, Any]:
    val_b = _to_finite(leg.get("valueB")) or 0.0
    return {
        "scenarioId": scenario_id,
        "id": str(leg.get("id") or ""),
        "label": str(leg.get("label") or ""),
        "valueB": val_b,
        "revenueShare": (val_b / rev_total) if rev_total > 0 else None,
        "inputs": leg.get("inputs") or {},
        "sources": leg.get("sources") or [],
    }


def _driver_legs_for_outcome(outcome: dict[str, Any]) -> list[dict[str, Any]]:
    drv = outcome.get("drivers")
    if not isinstance(drv, dict):
        return []
    rev_build = drv.get("revenueBuild")
    if not isinstance(rev_build, list):
        return []
    rev_total = _to_positive_finite(drv.get("derivedRevenueB")) or 0.0
    return [
        _build_driver_leg_record(outcome["id"], leg, rev_total)
        for leg in rev_build
        if isinstance(leg, dict)
    ]


def _extract_driver_sensitivities(outcomes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    driver_ranks = [leg for o in outcomes for leg in _driver_legs_for_outcome(o)]
    driver_ranks.sort(key=lambda r: r["revenueShare"] or 0.0, reverse=True)
    return driver_ranks


def _rank_eig_sensitivities(
    outcomes: list[dict[str, Any]] | None,
    valuation: dict[str, Any] | None,
    horizon: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not outcomes or not valuation or valuation["expectedTerminalTotalValue"] <= 0:
        return [], []
    e_tv = float(valuation["expectedTerminalTotalValue"])
    scen_ranks = [
        {
            "id": o["id"],
            "name": o["name"],
            "wealthShare": (o["prob"] * o["terminalTotalValue"]) / e_tv,
            "exitPeElasticity": o["prob"]
            * (o["terminalTotalValue"] - o.get("cashTotalValue", 0.0))
            / e_tv,
            "growthFactorElasticity": (horizon - (o.get("nearTermYears") or 0))
            * o["prob"]
            * (o["terminalTotalValue"] - o.get("cashTotalValue", 0.0))
            / e_tv,
        }
        for o in outcomes
    ]
    scen_ranks.sort(key=lambda r: r["wealthShare"], reverse=True)
    return scen_ranks, _extract_driver_sensitivities(outcomes)


def _format_prediction_item(pred: dict[str, Any], as_of_date: date) -> dict[str, Any]:
    target_dt = _parse_iso_day(pred.get("target_date"))
    days_due = (target_dt - as_of_date).days if target_dt else None
    return {
        "id": str(pred.get("id") or ""),
        "claim": str(pred.get("claim") or ""),
        "targetDate": pred.get("target_date"),
        "probability": _to_finite(pred.get("probability")),
        "daysUntilDue": days_due,
        "overdue": days_due is not None and days_due < 0,
        "dueSoon": days_due is not None and 0 <= days_due <= PREDICTION_DUE_WARN_DAYS,
    }


def _build_unresolved_predictions(config: dict[str, Any], as_of_date: date) -> list[dict[str, Any]]:
    unresolved = [
        _format_prediction_item(pred, as_of_date)
        for pred in (config.get("predictions") or [])
        if isinstance(pred, dict) and pred.get("resolved") is not True
    ]
    unresolved.sort(key=lambda p: str(p.get("targetDate") or "9999-12-31"))
    return unresolved


def _summarize_resolved_brier(config: dict[str, Any]) -> tuple[float | None, int]:
    resolved = [
        p
        for p in (config.get("predictions") or [])
        if isinstance(p, dict) and p.get("resolved") is True and p.get("outcome") is not None
    ]
    if not resolved:
        return None, 0
    sum_sq = 0.0
    for pred in resolved:
        prob = _to_finite(pred.get("probability"))
        p_val = prob if prob is not None else 0.5
        outcome = 1.0 if pred.get("outcome") in (True, 1) else 0.0
        sum_sq += (p_val - outcome) ** 2
    return round(sum_sq / len(resolved), 4), len(resolved)


def _latest_artifact_path(journal: Any) -> str | None:
    if not isinstance(journal, list):
        return None
    best_path: str | None = None
    best_date = ""
    for entry in journal:
        if not isinstance(entry, dict):
            continue
        raw_path = entry.get("artifact_path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            continue
        date_str = str(entry.get("date") or "")
        if best_path is None or date_str >= best_date:
            best_path = raw_path.strip()
            best_date = date_str
    return best_path


def _build_epistemic_context(
    config: dict[str, Any],
    latest_journal: dict[str, Any] | None,
    as_of_date: date,
) -> dict[str, Any]:
    belief = config.get("belief_state") or {}
    belief_date = _parse_iso_day(belief.get("as_of"))
    brier_score, resolved_count = _summarize_resolved_brier(config)
    return {
        "beliefAsOf": belief.get("as_of"),
        "beliefAgeDays": (as_of_date - belief_date).days if belief_date else None,
        "thesisIntactProbability": _to_finite(belief.get("thesis_intact_probability")),
        "confidence": _to_finite(belief.get("confidence")),
        "brierScore": brier_score,
        "resolvedPredictionCount": resolved_count,
        "latestArtifactPath": _latest_artifact_path(config.get("decision_journal")),
        "openQuestions": list(belief.get("open_questions") or []),
        "unresolvedPredictions": _build_unresolved_predictions(config, as_of_date),
        "industryThesis": config.get("industry_thesis"),
        "latestJournal": (
            {
                "date": latest_journal.get("date"),
                "action": latest_journal.get("action"),
                "reviewDate": latest_journal.get("review_date"),
                "artifactPath": latest_journal.get("artifact_path"),
            }
            if latest_journal
            else None
        ),
    }


def _compute_surprisal_score(
    gate1_broken: bool,
    price_inversions: list[dict[str, Any]],
    kelly_inversion: dict[str, Any] | None,
    hygiene_flags: list[dict[str, Any]],
) -> float:
    if gate1_broken:
        return 0.0
    score = 0.05 * len(hygiene_flags)
    if price_inversions and price_inversions[0].get("logGap") is not None:
        score += abs(float(price_inversions[0]["logGap"]))
        if price_inversions[0].get("tailFlags"):
            score += 0.25
    if kelly_inversion and kelly_inversion.get("weightDelta") is not None:
        score += abs(float(kelly_inversion["weightDelta"]))
    return round(score, 4)


def analyze_ticker_gap(
    symbol: str,
    configs: dict[str, dict[str, Any]],
    fund_prices: dict[str, Any],
    holdings: dict[str, Any],
    *,
    snapshot_only: bool = False,
    as_of: date | None = None,
    eps_override: float | None = None,
    price_override: float | None = None,
    screener_scores: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute full FEP expectations inversion, Kelly surprisal, and EIG brief for one ticker."""
    sym = symbol.upper()
    if sym not in configs:
        raise KeyError(f"Unknown ticker symbol: {sym}")

    as_of_date = as_of or datetime.now(timezone.utc).date()
    config = configs[sym]
    w_curr = _compute_portfolio_weights(configs, fund_prices, holdings, snapshot_only).get(sym, 0.0)
    price, price_source = _resolve_effective_price(config, fund_prices, snapshot_only)
    if price_source == "static_fund_data":
        config = {**config, "market": {**_dict(config, "market"), "price": price}}
    if price_override is not None:
        price = price_override
        price_source = "counterfactual"
    inputs = _extract_model_inputs(config, price)
    if eps_override is not None:
        inputs["eps"] = eps_override
    latest_journal = _latest_journal_entry(config.get("decision_journal"))
    gate1_broken, gate1_reasons = _evaluate_gate1(config, latest_journal, inputs["eps"])

    outcomes: list[dict[str, Any]] | None = None
    valuation: dict[str, Any] | None = None
    price_inversions: list[dict[str, Any]] = []
    horizon_sensitivity: list[dict[str, Any]] = []
    prior_sensitivity: dict[str, Any] | None = None
    if (
        permitted(config, "valuation")
        and not config.get("refresh", {}).get("eventHold")
        and not gate1_broken
        and price is not None
        and inputs["eps"] is not None
    ):
        outcomes = _build_scenario_outcomes(
            config,
            float(inputs["eps"]),
            float(price),
            float(inputs["horizon"]),
            float(inputs["divRate"]),
        )
        if outcomes is not None:
            valuation = _compute_valuation_summary(outcomes, inputs)
            horizon_sensitivity = _compute_horizon_sensitivity(config, inputs)
            prior_sensitivity = _compute_prior_sensitivity(config, outcomes, inputs)
            bands = valuation["bands"]
            price_inversions = [
                _invert_price_at_anchor(
                    config, outcomes, inputs, "V_buy", float(inputs["targetCagr"]), bands["buy"]
                ),
                _invert_price_at_anchor(
                    config, outcomes, inputs, "V_fair", float(inputs["benchmark"]), bands["fair"]
                ),
            ]

    kelly_inversion = _compute_kelly_inversion(config, inputs, valuation, w_curr)
    hygiene_flags = _check_hygiene_flags(
        config,
        inputs,
        valuation,
        outcomes,
        w_curr,
        latest_journal,
        as_of_date,
        screener_scores=screener_scores,
    )
    scen_eig, driver_eig = _rank_eig_sensitivities(outcomes, valuation, float(inputs["horizon"]))
    terminal_peg_eval = evaluate_terminal_peg(config)

    guidance_cal = evaluate_guidance_calibration(config)
    ex_cash_sotp = _compute_ex_cash_sotp(config, price)
    return {
        "symbol": sym,
        "name": str(config.get("name") or sym),
        "asOf": as_of_date.isoformat(),
        "priceSource": price_source,
        "price": price,
        "effectiveEps": inputs["eps"],
        "forwardEps": inputs["forwardEps"],
        "consensus": _dict(_dict(config, "market"), "consensus") or None,
        "guidanceCalibration": guidance_cal,
        "exCashSotp": ex_cash_sotp,
        "horizon": inputs["horizon"],
        "kellyScale": inputs["kellyScale"],
        "currentWeight": w_curr,
        "maxWeight": inputs["maxWeight"],
        "deadband": inputs["deadband"],
        "gate1Broken": gate1_broken,
        "gate1Reasons": gate1_reasons,
        "valuation": valuation,
        "horizonSensitivity": horizon_sensitivity,
        "priorSensitivity": prior_sensitivity,
        "jointSensitivity": _joint_sensitivity(config, outcomes, inputs) if outcomes else None,
        "terminalPegAnchor": terminal_peg_eval.get("metrics"),
        "hygieneFlags": hygiene_flags,
        "priceInversions": price_inversions,
        "kellyInversion": kelly_inversion,
        "scenarioSensitivities": scen_eig,
        "driverSensitivities": driver_eig,
        "epistemicContext": _build_epistemic_context(config, latest_journal, as_of_date),
        "surprisalScore": _compute_surprisal_score(
            gate1_broken, price_inversions, kelly_inversion, hygiene_flags
        ),
    }


def load_analysis_universe(
    data_dir: Path = DEFAULT_DATA_DIR,
    fund_file: Path | None = None,
    holdings_file: Path | None = None,
    *,
    strict: bool = False,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Load all tracked ticker configs plus sibling fund_data and holdings_details."""
    configs: dict[str, dict[str, Any]] = {}
    for sym in _tracked_symbols(data_dir):
        data = _load_json(data_dir / f"{sym}.json", strict=strict)
        if isinstance(data, dict):
            data.setdefault("symbol", sym)
            configs[sym] = data

    fund_raw = _load_json(
        fund_file if fund_file is not None else data_dir.parent / "fund_data.json", strict=strict
    )
    holdings_raw = _load_json(
        holdings_file if holdings_file is not None else data_dir.parent / "holdings_details.json",
        strict=strict,
    )
    return (
        configs,
        fund_raw if isinstance(fund_raw, dict) else {},
        holdings_raw if isinstance(holdings_raw, dict) else {},
    )


def analyze_portfolio_gaps(
    data_dir: Path = DEFAULT_DATA_DIR,
    *,
    snapshot_only: bool = False,
    as_of: date | None = None,
    fund_file: Path | None = None,
    holdings_file: Path | None = None,
) -> list[dict[str, Any]]:
    """Analyze every tracked ticker and sort descending by surprisalScore."""
    configs, fund_prices, holdings = load_analysis_universe(data_dir, fund_file, holdings_file)
    screener_scores = _load_screener_valuation_map(data_dir)
    reports = [
        analyze_ticker_gap(
            sym,
            configs,
            fund_prices,
            holdings,
            snapshot_only=snapshot_only,
            as_of=as_of,
            screener_scores=screener_scores,
        )
        for sym in configs
    ]
    reports.sort(key=lambda r: (-float(r["surprisalScore"]), r["symbol"]))
    return reports


def _fmt_pct(val: float | None, signed: bool = False) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}" if signed else f"{val:.1%}"


def _compute_ex_cash_sotp(config: dict[str, Any], price: float | None) -> dict[str, Any] | None:
    """Return ex-cash SOTP sensitivity when EV / MarketCap < 0.75x."""
    market = _dict(config, "market")
    ev = _to_positive_finite(market.get("enterpriseValue"))
    mc = _to_positive_finite(market.get("marketCap"))
    if ev is None or mc is None or price is None or price <= 0 or ev >= 0.75 * mc:
        return None
    net_cash_frac = (mc - ev) / mc
    net_cash_ps = price * net_cash_frac
    return {
        "evToMarketCap": round(ev / mc, 4),
        "netCashShareOfMc": round(net_cash_frac, 4),
        "netCashPerShare": round(net_cash_ps, 2),
        "corePriceAt50": round(price - 0.50 * net_cash_ps, 2),
        "corePriceAt85": round(price - 0.85 * net_cash_ps, 2),
    }


def _fmt_price(val: float | None) -> str:
    return f"${val:.2f}" if val is not None else "n/a"


def format_kelly_scale_label(kelly_scale: float | None) -> str:
    """Format Kelly fraction label dynamically (``½K`` for 0.5, else ``<scale>×K``)."""
    if kelly_scale is None or abs(kelly_scale - 0.5) < 1e-6:
        return "½K"
    return f"{kelly_scale:g}×K"


def _format_hygiene_lines(
    hygiene_flags: list[dict[str, Any]], *, kelly_label: str = "½K"
) -> list[str]:
    lines = ["Step 0 — Hygiene & Basis Flags:"]
    if not hygiene_flags:
        return [*lines, "  - None"]
    for flag in hygiene_flags:
        extra = ""
        if flag["code"] == "FWD_EPS_DIVERGENCE" and flag.get("counterfactualBuyPrice"):
            extra = (
                f" -> cf V_buy {_fmt_price(flag['counterfactualBuyPrice'])}, "
                f"E[CAGR] {_fmt_pct(flag['counterfactualExpectedCagr'])}, "
                f"{kelly_label} {_fmt_pct(flag['counterfactualScaledKelly'])}"
            )
        lines.append(f"  - [{flag['code']}] {flag['detail']}{extra}")
    return lines


def _format_price_inversion_line(inv: dict[str, Any]) -> str:
    tails = f" [{', '.join(inv['tailFlags'])}]" if inv["tailFlags"] else ""
    pe_val = inv["impliedBaseExitPe"]
    pe_str = f"{pe_val:.1f}x" if pe_val is not None else "IMPOSSIBLE"
    return (
        f"  - {inv['anchor']} ({inv['discountRate']:.1%}): "
        f"ln(P0/V) {_fmt_pct(inv['logGap'], signed=True)} | "
        f"p_bear* {_fmt_pct(inv['impliedBearProb'])} (vs {inv['modelBearProb']:.0%}) | "
        f"g_base* {_fmt_pct(inv['impliedBaseEpsCagr'])} (vs {inv['modelBaseEpsCagr']:.1%}) | "
        f"Δg* {_fmt_pct(inv['uniformGrowthShift'], signed=True)} | "
        f"exitPe* {pe_str} (vs {inv['modelBaseExitPe']:.1f}x){tails}"
    )


def _format_kelly_lines(kelly: dict[str, Any] | None, *, kelly_label: str = "½K") -> list[str]:
    if not kelly or not (kelly["triggered"] or kelly.get("forwardEpsHalfKelly") is not None):
        return []
    return [
        "Step 1B — GH-7 Kelly Sizing Inversion:",
        (
            f"  - w_curr {kelly['currentWeight']:.1%} vs w_rec {_fmt_pct(kelly['recommendedWeight'])} "
            f"(Δ {_fmt_pct(kelly['weightDelta'], signed=True)}) | "
            f"{kelly_label}(fwdEps) {_fmt_pct(kelly['forwardEpsHalfKelly'])} | "
            f"σ* {_fmt_pct(kelly['impliedVolatility'])} (vs {_fmt_pct(kelly['modelVolatility'])}) | "
            f"Δg_kelly* {_fmt_pct(kelly['impliedKellyGrowthShift'], signed=True)}"
        ),
    ]


def _format_inversion_lines(report: dict[str, Any], *, kelly_label: str = "½K") -> list[str]:
    lines: list[str] = []
    if report["priceInversions"]:
        lines.append("Step 1A — Market-Implied Expectations:")
        lines.extend(_format_price_inversion_line(inv) for inv in report["priceInversions"])
    lines.extend(_format_kelly_lines(report.get("kellyInversion"), kelly_label=kelly_label))
    return lines


def _format_epistemic_lines(report: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if report["scenarioSensitivities"]:
        lines.append("Step 2 — EIG Sensitivity Ranking:")
        scen_bits = [
            f"{s['id']} ({s['wealthShare']:.0%} wealth, E_g={s['growthFactorElasticity']:.2f})"
            for s in report["scenarioSensitivities"]
        ]
        lines.append(f"  - Scenarios: {' | '.join(scen_bits)}")
        for drv in report["driverSensitivities"]:
            lines.append(
                f"  - Driver [{drv['scenarioId']}] {drv['id']}: "
                f"{_fmt_pct(drv['revenueShare'])} rev share (${drv['valueB']:.2f}B)"
            )
    epi = report["epistemicContext"]
    brier_val = epi.get("brierScore")
    brier_str = f"{brier_val:.3f}" if brier_val is not None else "n/a"
    lines.append(
        f"Epistemic Context: belief_as_of={epi['beliefAsOf']} ({epi['beliefAgeDays']}d) | "
        f"thesis_intact={_fmt_pct(epi['thesisIntactProbability'])} | "
        f"brier={brier_str} (n={epi.get('resolvedPredictionCount', 0)}) | "
        f"industry_thesis={epi['industryThesis'] or 'none'}"
    )
    if epi.get("latestArtifactPath"):
        lines.append(f"  - Artifact: {epi['latestArtifactPath']}")
    for q in epi["openQuestions"][:3]:
        lines.append(f"  - Open Q: {q}")
    for p in epi["unresolvedPredictions"][:3]:
        lines.append(
            f"  - Pred {p['id']} (due {p['targetDate']}, p={_fmt_pct(p['probability'])}): {p['claim']}"
        )
    return lines


def format_ticker_report(report: dict[str, Any]) -> str:
    """Format a concise deterministic FEP brief for chat/terminal consumption."""
    kelly_label = format_kelly_scale_label(report.get("kellyScale"))
    lines = [
        f"=== {report['symbol']} ({report['name']}) — FEP Belief Gap Brief [{report['asOf']}] ===",
        (
            f"Price: {_fmt_price(report['price'])} ({report['priceSource']}) | "
            f"Eff EPS: {_fmt_price(report['effectiveEps'])} | "
            f"Fwd EPS: {_fmt_price(report['forwardEps'])} | "
            f"Horizon: {report['horizon']:g}y | "
            f"Weight: {report['currentWeight']:.1%} (cap {report['maxWeight']:.0%})"
        ),
    ]
    if report["gate1Broken"]:
        lines.append(f"Gate 1: BROKEN ({', '.join(report['gate1Reasons'])})")
    elif report["valuation"]:
        val = report["valuation"]
        brb_bit = ""
        if val.get("brbKelly") is not None:
            bear_dd = val.get("persistentBearBrbBound")
            bear_bit = f", bear-regime≤{_fmt_pct(bear_dd)}" if bear_dd is not None else ""
            brb_bit = (
                f" | BRB(30%,5%) {_fmt_pct(val.get('brbKelly'))} "
                f"(P(DD>30%)≤{_fmt_pct(val.get('brbDrawdownBound'))}{bear_bit})"
            )
        lines.append(
            f"Zone: {val['zone']} | E[CAGR] {val['expectedCagr']:.2%} (Geo {val['geometricCagr']:.2%}) | "
            f"Mean hurdle V_buy {_fmt_price(val['bands']['buy'])} | V_fair {_fmt_price(val['bands']['fair'])} | "
            f"Rec wt {_fmt_pct(val['recommendedWeight'])} ({kelly_label} {_fmt_pct(val['scaledKelly'])})"
            f"{brb_bit}"
        )
        if val.get("buyBoundary") is not None:
            lines.append(f"BUY boundary {_fmt_price(val['buyBoundary'])} including geometric guard")
        if val.get("researchHold"):
            lines.append(f"Research hold — {val['researchHold']}")
        hs = report.get("horizonSensitivity") or []
        if hs:
            hs_bits = [
                f"{row['horizon']}y: {row['expectedCagr']:.1%} / K={_fmt_pct(row['fullKelly'])}"
                for row in hs
            ]
            lines.append(f"Horizon Sensitivity: {' | '.join(hs_bits)}")
        ps = report.get("priorSensitivity")
        if isinstance(ps, dict) and ps.get("expectedCagrRange"):
            c_lo, c_hi = ps["expectedCagrRange"]
            k_range = ps.get("scaledKellyRange")
            k_bit = f"{k_range[0]:.1%}–{k_range[1]:.1%}" if k_range else "n/a"
            tag = "wide Kelly spread" if ps.get("fragile") else "limited Kelly spread"
            lines.append(
                f"Prior Sensitivity (p_bear ±10pp, g_base ±3pp): "
                f"E[CAGR] {c_lo:.1%}–{c_hi:.1%} | scaledK {k_bit} [{tag}]"
            )
        if joint := report.get("jointSensitivity"):
            low, high = joint["boundaryRange"]
            crossing = "return threshold crossed" if joint["crossesReturns"] else "no crossing"
            lines.append(
                f"Joint sensitivity (tail transfers, Base growth ±3pp, Base P/E ±10%) "
                f"entry boundary ${low:.2f}–${high:.2f} | {crossing} | diagnostic only"
            )
        tpeg = report.get("terminalPegAnchor")
        if isinstance(tpeg, dict):
            band = tpeg.get("warrantedExitPeBand") or [0.0, 0.0]
            lines.append(
                f"Terminal PEG Anchor: Base {tpeg['baseExitPe']:.1f}x "
                f"(PEG {tpeg['terminalPeg']:.2f} on {tpeg['fadeEpsCagr']:.1%} fade) | "
                f"H-model {tpeg['warrantedExitPe']:.1f}x "
                f"[{band[0]:.1f}x-{band[1]:.1f}x, q_fcf={tpeg['ownerFcfQuality']:.0%}]"
            )
    sotp = report.get("exCashSotp")
    if isinstance(sotp, dict):
        lines.append(
            f"Ex-Cash SOTP (EV/MC {sotp['evToMarketCap']:.2f}x): "
            f"net cash ~{_fmt_price(sotp['netCashPerShare'])}/sh "
            f"({sotp['netCashShareOfMc']:.0%} of MC) | "
            f"core price @ h=0.50/0.85 = "
            f"{_fmt_price(sotp['corePriceAt50'])}/{_fmt_price(sotp['corePriceAt85'])} "
            f"[use --eps/--price]"
        )
    consensus = report.get("consensus")
    if isinstance(consensus, dict) and (consensus.get("fy0") or consensus.get("fy1")):
        c_parts: list[str] = []
        for key, label in (("fy0", "FY0"), ("fy1", "FY+1")):
            entry = consensus.get(key)
            if not isinstance(entry, dict):
                continue
            eps_s = _fmt_price(entry.get("epsAvg"))
            n = entry.get("analysts")
            n_s = f" n={int(n)}" if isinstance(n, (int, float)) else ""
            rev90 = _to_finite(entry.get("rev90dPct"))
            rev_s = f" 90d={rev90:+.1%}" if rev90 is not None else ""
            rev_g = _to_finite(entry.get("revGrowth"))
            rg_s = f" revG={rev_g:+.1%}" if rev_g is not None else ""
            c_parts.append(f"{label} EPS {eps_s}{n_s}{rev_s}{rg_s}")
        if c_parts:
            lines.append(f"Street Consensus: {' | '.join(c_parts)}")
    pt = consensus.get("priceTarget") if isinstance(consensus, dict) else None
    pt_mean = _to_positive_finite(pt.get("mean")) if isinstance(pt, dict) else None
    if isinstance(pt, dict) and pt_mean is not None:
        pt_low = _to_positive_finite(pt.get("low"))
        pt_high = _to_positive_finite(pt.get("high"))
        pt_n = pt.get("analysts")
        spot = _to_positive_finite(report.get("price"))
        details: list[str] = []
        if pt_low is not None and pt_high is not None:
            details.append(f"{_fmt_price(pt_low)}-{_fmt_price(pt_high)}")
        if isinstance(pt_n, (int, float)):
            details.append(f"n={int(pt_n)}")
        if spot is not None:
            details.append(f"{(pt_mean / spot - 1.0):+.1%} vs spot")
        detail_txt = f" [{', '.join(details)}]" if details else ""
        val_raw = report.get("valuation")
        val = val_raw if isinstance(val_raw, dict) else {}
        bands_raw = val.get("bands")
        bands = bands_raw if isinstance(bands_raw, dict) else {}
        anchors: list[str] = []
        v_buy = _to_positive_finite(bands.get("buy"))
        v_fair = _to_positive_finite(bands.get("fair"))
        if v_buy is not None:
            anchors.append(f"V_buy {_fmt_price(v_buy)}")
        if v_fair is not None:
            anchors.append(f"V_fair {_fmt_price(v_fair)}")
        anchor_txt = f" | vs {' / '.join(anchors)}" if anchors else ""
        lines.append(f"Street 12m PT (read-only): {_fmt_price(pt_mean)}{detail_txt}{anchor_txt}")
    guidance_cal = report.get("guidanceCalibration")
    if isinstance(guidance_cal, dict):
        lines.append(format_guidance_brief_line(guidance_cal))
    lines.extend(_format_hygiene_lines(report["hygieneFlags"], kelly_label=kelly_label))
    lines.extend(_format_inversion_lines(report, kelly_label=kelly_label))
    lines.extend(_format_epistemic_lines(report))
    return "\n".join(lines)


def _format_portfolio_row(r: dict[str, Any]) -> str:
    val = r["valuation"] or {}
    bands = val.get("bands") or {}
    inv = r["priceInversions"][0] if r["priceInversions"] else {}
    zone = "RESEARCH" if val.get("researchHold") else val.get("zone", "N/A")
    if r["gate1Broken"]:
        zone = "BROKEN"
    codes = [f["code"] for f in r["hygieneFlags"]] + list(inv.get("tailFlags") or [])
    return (
        f"{r['symbol']:<6} {zone:<11} {_fmt_price(r['price']):>8} {_fmt_price(bands.get('buy')):>8} "
        f"{_fmt_pct(inv.get('logGap'), signed=True):>7} {r['currentWeight']:>5.1%} "
        f"{_fmt_pct(val.get('recommendedWeight')):>6} {_fmt_pct(inv.get('impliedBearProb')):>8} "
        f"{_fmt_pct(inv.get('impliedBaseEpsCagr')):>8} {r['surprisalScore']:>6.2f} "
        f"{','.join(codes) or '-'}"
    )


def format_portfolio_summary(reports: list[dict[str, Any]]) -> str:
    """Format a compact ranked table across all tracked tickers."""
    header = (
        f"{'SYM':<6} {'ZONE':<11} {'P0':>8} {'V_BUY':>8} {'GAP':>7} "
        f"{'W_CUR':>6} {'W_REC':>6} {'P_BEAR*':>8} {'G_BASE*':>8} {'SCORE':>6} FLAGS"
    )
    return "\n".join([header, "-" * len(header), *(_format_portfolio_row(r) for r in reports)])


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ticker", type=str, help="Ticker symbol to diagnose.")
    group.add_argument("--all", action="store_true", help="Diagnose all tracked tickers.")
    parser.add_argument(
        "--snapshot-only",
        action="store_true",
        help="Ignore fund_data.json prices and evaluate <SYM>.json snapshots strictly.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--as-of", type=str, default=None, help="Override YYYY-MM-DD date.")
    parser.add_argument(
        "--eps",
        type=float,
        default=None,
        help="Counterfactual effective EPS for --ticker sensitivity checks (read-only).",
    )
    parser.add_argument(
        "--price",
        type=float,
        default=None,
        help="Counterfactual market price for --ticker SOTP/sensitivity checks (read-only).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    as_of_date = _parse_iso_day(args.as_of) if args.as_of else None
    if args.as_of and as_of_date is None:
        sys.stderr.write(f"Error: invalid --as-of date: {args.as_of}\n")
        return 2
    if args.eps is not None and not math.isfinite(args.eps):
        sys.stderr.write(f"Error: invalid --eps value: {args.eps}\n")
        return 2
    if args.price is not None and (not math.isfinite(args.price) or args.price <= 0):
        sys.stderr.write(f"Error: invalid --price value: {args.price}\n")
        return 2

    if args.all:
        reports = analyze_portfolio_gaps(
            args.data_dir, snapshot_only=args.snapshot_only, as_of=as_of_date
        )
        print(json.dumps(reports, indent=2) if args.json else format_portfolio_summary(reports))
        return 0

    configs, fund_prices, holdings = load_analysis_universe(args.data_dir)
    screener_scores = _load_screener_valuation_map(args.data_dir)
    sym = args.ticker.upper()
    if sym not in configs:
        sys.stderr.write(f"Error: ticker {sym} not found in {args.data_dir}\n")
        return 1
    report = analyze_ticker_gap(
        sym,
        configs,
        fund_prices,
        holdings,
        snapshot_only=args.snapshot_only,
        as_of=as_of_date,
        eps_override=args.eps,
        price_override=args.price,
        screener_scores=screener_scores,
    )
    from scripts.analysis import exit_pe_history
    from scripts.analysis.valuation_inputs import valuation_dir

    if args.snapshot_only and args.price is None and args.eps is None:
        report["snapshotDigest"] = exit_pe_history.digest(configs[sym])
    if report.get("valuation"):
        report["exitPeAudit"] = exit_pe_history.audit(
            configs[sym], sym, valuation_dir(args.data_dir) / "pe-history", args.eps
        )
    print(json.dumps(report, indent=2) if args.json else format_ticker_report(report))
    if not args.json and "exitPeAudit" in report:
        print("Exit P/E: " + exit_pe_history.summary(report["exitPeAudit"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
