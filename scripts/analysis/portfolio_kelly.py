"""Joint Multi-Asset Busseti-Ryu-Boyd (BRB) Drawdown-Constrained Kelly CLI.

Combines Fermat-Pascal expected CAGRs (`data/analysis/<SYM>.json`) with empirical
aligned weekday return distributions (`data/historical_prices.json`) so cross-asset
correlations and joint crash tails shape portfolio weights across holdings + cash.

Read-only, zero-network, privacy-safe (emits weights and ratios only; never dollar
balances or share counts).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.belief_gap import _compute_portfolio_weights, load_analysis_universe
from scripts.analysis.kelly_math import (
    DEFAULT_DRAWDOWN_TOLERANCE,
    DEFAULT_MAX_DRAWDOWN,
    is_finite_number,
)
from scripts.analysis.sync_configs import _compute_scenario_metrics

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
TRADING_DAYS_PER_YEAR = 252


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _brb_lambda(max_drawdown: float, drawdown_tolerance: float) -> float:
    if not is_finite_number(max_drawdown) or not 0.0 < float(max_drawdown) < 1.0:
        raise ValueError(f"max_drawdown must be in (0, 1); got {max_drawdown}")
    if not is_finite_number(drawdown_tolerance) or not 0.0 < float(drawdown_tolerance) < 1.0:
        raise ValueError(f"drawdown_tolerance must be in (0, 1); got {drawdown_tolerance}")
    return math.log(float(drawdown_tolerance)) / math.log(1.0 - float(max_drawdown))


def _weekday_simple_returns(price_map: Any) -> dict[str, float]:
    if not isinstance(price_map, dict):
        return {}
    points: list[tuple[str, float]] = []
    for raw_day, raw_price in price_map.items():
        if not isinstance(raw_day, str) or not is_finite_number(raw_price):
            continue
        price = float(raw_price)
        if price <= 0.0:
            continue
        try:
            parsed = date.fromisoformat(raw_day[:10])
        except ValueError:
            continue
        if parsed.weekday() < 5:
            points.append((parsed.isoformat(), price))
    points.sort(key=lambda item: item[0])
    returns = {}
    for (day_prev, price_prev), (day_cur, price_cur) in zip(points, points[1:], strict=False):
        if np.busday_count(date.fromisoformat(day_prev), date.fromisoformat(day_cur)) != 1:
            continue
        returns[day_cur] = (price_cur / price_prev) - 1.0
    return returns


def extract_aligned_daily_returns(
    historical_prices: dict[str, Any],
    symbols: list[str],
    lookback_days: int = TRADING_DAYS_PER_YEAR,
    min_overlap_days: int = 30,
) -> tuple[list[str], np.ndarray]:
    """Return aligned weekday simple daily returns (M x N) for the requested symbols."""
    if not symbols:
        raise ValueError("At least one symbol is required")
    per_symbol = {sym: _weekday_simple_returns(historical_prices.get(sym)) for sym in symbols}
    missing = [sym for sym, series in per_symbol.items() if not series]
    if missing:
        raise ValueError(f"Missing weekday return history for: {', '.join(missing)}")

    common_dates = sorted(set.intersection(*(set(per_symbol[sym]) for sym in symbols)))
    if lookback_days > 0:
        common_dates = common_dates[-lookback_days:]
    if len(common_dates) < min_overlap_days:
        raise ValueError(
            f"Only {len(common_dates)} overlapping trading days (< {min_overlap_days})"
        )

    matrix = np.array(
        [[per_symbol[sym][day] for sym in symbols] for day in common_dates],
        dtype=np.float64,
    )
    return common_dates, matrix


def build_recentered_gross_returns(
    daily_returns: np.ndarray,
    target_cagrs: list[float],
    risk_free_rate: float = 0.04,
) -> np.ndarray:
    """Shift empirical gross returns to match target CAGRs and append daily cash column."""
    if daily_returns.ndim != 2 or daily_returns.shape[0] == 0:
        raise ValueError("daily_returns must be a non-empty 2D array")
    if daily_returns.shape[1] != len(target_cagrs):
        raise ValueError("target_cagrs length must match daily_returns column count")
    if not is_finite_number(risk_free_rate) or 1.0 + float(risk_free_rate) <= 0.0:
        raise ValueError(f"Invalid risk_free_rate: {risk_free_rate}")

    rows, cols = daily_returns.shape
    gross = np.empty((rows, cols + 1), dtype=np.float64)
    for col, cagr in enumerate(target_cagrs):
        if not is_finite_number(cagr) or 1.0 + float(cagr) <= 0.0:
            raise ValueError(f"Invalid target CAGR at index {col}: {cagr}")
        raw_gross = 1.0 + daily_returns[:, col]
        mean_gross = float(np.mean(raw_gross))
        if not math.isfinite(mean_gross) or mean_gross <= 0.0:
            raise ValueError(f"Non-positive empirical mean gross return at column {col}")
        target_daily_gross = (1.0 + float(cagr)) ** (1.0 / TRADING_DAYS_PER_YEAR)
        shifted = raw_gross * (target_daily_gross / mean_gross)
        if np.any(shifted <= 1e-6):
            raise ValueError(f"Non-positive shifted daily gross return at column {col}")
        gross[:, col] = shifted

    gross[:, cols] = (1.0 + float(risk_free_rate)) ** (1.0 / TRADING_DAYS_PER_YEAR)
    return gross


def project_capped_simplex(values: np.ndarray, upper: np.ndarray) -> np.ndarray:
    """Project values onto {b : 0 <= b <= upper, sum(b) = 1} via 80-step bisection."""
    if np.sum(upper) < 1.0 - 1e-9:
        raise ValueError("Sum of upper bounds must be at least 1.0")
    lo = float(np.min(values - upper)) - 1.0
    hi = float(np.max(values)) + 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if float(np.sum(np.clip(values - mid, 0.0, upper))) > 1.0:
            lo = mid
        else:
            hi = mid
    projected = np.clip(values - 0.5 * (lo + hi), 0.0, upper)
    total = float(np.sum(projected))
    return projected / total if total > 0.0 else projected


def brb_moment_portfolio(gross_returns: np.ndarray, weights: np.ndarray, lam: float) -> float:
    """Evaluate E[(r^T b)^(-lam)] safely; returns math.inf on ruin or float overflow."""
    wealth = gross_returns @ weights
    if np.any(wealth <= 1e-12):
        return math.inf
    exponents = -float(lam) * np.log(wealth)
    if np.any(exponents > 700.0):
        return math.inf
    return float(np.mean(np.exp(exponents)))


def _penalized_obj_grad(
    gross_returns: np.ndarray,
    weights: np.ndarray,
    lam: float,
    nu: float,
) -> tuple[float, np.ndarray]:
    wealth = gross_returns @ weights
    if np.any(wealth <= 1e-12):
        return -math.inf, np.zeros_like(weights)
    log_w = np.log(wealth)
    log_growth = float(np.mean(log_w))
    grad_l = (gross_returns.T @ (1.0 / wealth)) / float(len(wealth))
    if nu == 0.0:
        return log_growth, grad_l

    exponents = -float(lam) * log_w
    if np.any(exponents > 700.0):
        return -math.inf, np.zeros_like(weights)
    tilted = np.exp(exponents)
    moment = float(np.mean(tilted))
    grad_g = (-float(lam) / float(len(wealth))) * (gross_returns.T @ (tilted / wealth))
    return log_growth - nu * moment, grad_l - nu * grad_g


def _line_search_step(
    gross_returns: np.ndarray,
    upper: np.ndarray,
    weights: np.ndarray,
    val: float,
    grad: np.ndarray,
    step: float,
    lam: float,
    nu: float,
) -> tuple[np.ndarray, float, np.ndarray, float]:
    t = step
    while t > 1e-12:
        candidate = project_capped_simplex(weights + t * grad, upper)
        cand_val, cand_grad = _penalized_obj_grad(gross_returns, candidate, lam, nu)
        if cand_val >= val + 1e-4 * float(grad @ (candidate - weights)):
            return candidate, cand_val, cand_grad, t
        t *= 0.5
    return weights, val, grad, t


def solve_penalized_kelly(
    gross_returns: np.ndarray,
    upper: np.ndarray,
    lam: float,
    nu: float,
    b0: np.ndarray | None = None,
    max_iters: int = 800,
) -> np.ndarray:
    """Maximize E[log(r^T b)] - nu * E[(r^T b)^(-lam)] over {0 <= b <= upper, sum b = 1}."""
    if b0 is None:
        init = np.zeros(gross_returns.shape[1], dtype=np.float64)
        init[-1] = 1.0
        weights = project_capped_simplex(init, upper)
    else:
        weights = project_capped_simplex(np.array(b0, dtype=np.float64), upper)

    step = 1.0
    val, grad = _penalized_obj_grad(gross_returns, weights, lam, nu)
    for _ in range(max_iters):
        next_w, next_val, next_grad, used_t = _line_search_step(
            gross_returns, upper, weights, val, grad, step, lam, nu
        )
        diff = next_w - weights
        if float(np.linalg.norm(diff)) < 1e-10:
            return next_w
        grad_diff = next_grad - grad
        denom = float(grad_diff @ grad_diff)
        if denom > 1e-24 and float(diff @ grad_diff) < 0.0:
            step = min(1e4, max(1e-4, float(-(diff @ grad_diff)) / denom))
        else:
            step = min(1e4, used_t * 1.5)
        weights, val, grad = next_w, next_val, next_grad
    return weights


def solve_joint_brb_kelly(
    gross_returns: np.ndarray,
    upper: np.ndarray,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
    drawdown_tolerance: float = DEFAULT_DRAWDOWN_TOLERANCE,
) -> tuple[np.ndarray, float]:
    """Solve joint BRB drawdown-constrained Kelly weights and dual multiplier nu."""
    lam = _brb_lambda(max_drawdown, drawdown_tolerance)
    b_full = solve_penalized_kelly(gross_returns, upper, lam, 0.0)
    if brb_moment_portfolio(gross_returns, b_full, lam) <= 1.0:
        return b_full, 0.0

    nu_lo = 0.0
    nu_hi = 1e-4
    b_hi = solve_penalized_kelly(gross_returns, upper, lam, nu_hi, b_full)
    while brb_moment_portfolio(gross_returns, b_hi, lam) > 1.0 and nu_hi < 1e6:
        nu_lo = nu_hi
        nu_hi *= 2.0
        b_hi = solve_penalized_kelly(gross_returns, upper, lam, nu_hi, b_hi)

    b_best = b_hi
    for _ in range(35):
        nu_mid = 0.5 * (nu_lo + nu_hi)
        b_mid = solve_penalized_kelly(gross_returns, upper, lam, nu_mid, b_best)
        if brb_moment_portfolio(gross_returns, b_mid, lam) > 1.0:
            nu_lo = nu_mid
        else:
            nu_hi = nu_mid
            b_best = b_mid
    return b_best, nu_hi


def compute_portfolio_brb_bound(
    gross_returns: np.ndarray,
    weights: np.ndarray,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
) -> float:
    """Compute BRB supermartingale upper bound on P(inf_t W_t < (1 - max_drawdown) W_0)."""
    if not is_finite_number(max_drawdown) or not 0.0 < float(max_drawdown) < 1.0:
        raise ValueError(f"max_drawdown must be in (0, 1); got {max_drawdown}")
    wealth = gross_returns @ weights
    if np.any(wealth <= 1e-12):
        return 1.0
    if bool(np.all(wealth >= 1.0)):
        return 0.0
    if float(np.mean(np.log(wealth))) <= 0.0:
        return 1.0

    lam_hi = 1.0
    while brb_moment_portfolio(gross_returns, weights, lam_hi) <= 1.0 and lam_hi < 1e6:
        lam_hi *= 2.0
    if brb_moment_portfolio(gross_returns, weights, lam_hi) <= 1.0:
        return 0.0

    lo, hi = 0.0, lam_hi
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if brb_moment_portfolio(gross_returns, weights, mid) <= 1.0:
            lo = mid
        else:
            hi = mid
    lam_star = 0.5 * (lo + hi)
    return min(1.0, max(0.0, math.exp(lam_star * math.log(1.0 - float(max_drawdown)))))


def _pca_metrics_from_matrix(matrix: np.ndarray) -> dict[str, float]:
    if matrix.ndim != 2 or not bool(np.all(np.isfinite(matrix))):
        return {"pc1Share": 1.0, "effectiveBets": 1.0}
    evals = np.maximum(np.linalg.eigvalsh(matrix), 0.0)
    total = float(np.sum(evals))
    if total <= 1e-18:
        return {"pc1Share": 1.0, "effectiveBets": 1.0}
    probs = evals[evals > 1e-12] / total
    if probs.size == 0:
        return {"pc1Share": 1.0, "effectiveBets": 1.0}
    pc1 = float(np.max(probs))
    eff_bets = float(math.exp(-float(np.sum(probs * np.log(probs)))))
    return {"pc1Share": round(pc1, 4), "effectiveBets": round(eff_bets, 2)}


def compute_pca_concentration(
    daily_returns: np.ndarray,
    weights: np.ndarray | None = None,
) -> dict[str, float]:
    """Compute PC1 variance share and entropy effective number of independent bets."""
    if daily_returns.ndim != 2 or daily_returns.shape[0] < 2 or daily_returns.shape[1] < 2:
        return {"pc1Share": 1.0, "effectiveBets": 1.0}
    if weights is None:
        return _pca_metrics_from_matrix(np.corrcoef(daily_returns, rowvar=False))

    n_assets = daily_returns.shape[1]
    risky_w = np.asarray(weights[:n_assets], dtype=np.float64)
    total_w = float(np.sum(risky_w))
    if total_w <= 0.0:
        return {"pc1Share": 1.0, "effectiveBets": 1.0}
    w_norm = risky_w / total_w
    active = w_norm > 1e-9
    if int(np.sum(active)) <= 1:
        return {"pc1Share": 1.0, "effectiveBets": 1.0}
    weighted_rets = daily_returns[:, active] * w_norm[active]
    return _pca_metrics_from_matrix(np.cov(weighted_rets, rowvar=False, ddof=1))


def compute_daily_cvar(simple_returns: np.ndarray, alpha: float = 0.05) -> float:
    """Compute empirical daily Expected Shortfall (mean of worst alpha tail)."""
    if not is_finite_number(alpha) or not 0.0 < float(alpha) <= 1.0:
        raise ValueError(f"alpha must be in (0, 1]; got {alpha}")
    if simple_returns.size == 0:
        return 0.0
    cutoff = float(np.quantile(simple_returns, alpha))
    tail = simple_returns[simple_returns <= cutoff]
    return float(np.mean(tail)) if tail.size > 0 else cutoff


def _portfolio_stats(
    gross_returns: np.ndarray,
    weights: np.ndarray,
    symbols: list[str],
    max_drawdown: float,
    daily_returns: np.ndarray | None = None,
) -> dict[str, Any]:
    wealth = gross_returns @ weights
    log_rets = np.log(wealth)
    simple_rets = wealth - 1.0
    ann_geo = math.exp(float(np.mean(log_rets)) * TRADING_DAYS_PER_YEAR) - 1.0
    ann_vol = float(np.std(simple_rets, ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR))
    dd_bound = compute_portfolio_brb_bound(gross_returns, weights, max_drawdown=max_drawdown)
    cvar95 = compute_daily_cvar(simple_rets, alpha=0.05)
    pca = (
        compute_pca_concentration(daily_returns, weights)
        if daily_returns is not None
        else {"pc1Share": 1.0, "effectiveBets": 1.0}
    )
    return {
        "weights": {sym: round(float(weights[i]), 6) for i, sym in enumerate(symbols)},
        "cashWeight": round(float(weights[-1]), 6),
        "expectedGeoCagr": round(ann_geo, 6),
        "annualizedVol": round(ann_vol, 6),
        "dailyCvar95": round(cvar95, 6),
        "brbDrawdownBound": round(dd_bound, 6),
        "pc1RiskShare": pca["pc1Share"],
        "effectiveBets": pca["effectiveBets"],
    }


def _weighted_avg_corr(daily_returns: np.ndarray, weights: np.ndarray) -> float | None:
    risky_w = weights[:-1]
    if daily_returns.shape[1] < 2 or float(np.sum(risky_w)) <= 0.0:
        return None
    corr = np.corrcoef(daily_returns, rowvar=False)
    num = 0.0
    den = 0.0
    n_assets = daily_returns.shape[1]
    for i in range(n_assets):
        for j in range(i + 1, n_assets):
            pair_w = float(risky_w[i] * risky_w[j])
            val = float(corr[i, j])
            if math.isfinite(val) and pair_w > 0.0:
                num += pair_w * val
                den += pair_w
    return (num / den) if den > 0.0 else None


def _select_active_tickers(
    configs: dict[str, dict[str, Any]],
    current_weights: dict[str, float],
    historical_prices: dict[str, Any],
    explicit_tickers: list[str] | None,
) -> tuple[list[str], list[float], list[float], list[float | None]]:
    from scripts.analysis.kelly_math import solve_gh7_kelly

    candidates = explicit_tickers or sorted(sym for sym, w in current_weights.items() if w > 0.0)
    selected: list[str] = []
    target_cagrs: list[float] = []
    max_weights: list[float] = []
    half_kellys: list[float | None] = []

    for sym in candidates:
        cfg = configs.get(sym)
        if cfg is None or sym not in historical_prices:
            continue
        metrics = _compute_scenario_metrics(cfg)
        if metrics is None:
            continue
        _, expected_cagr, scenario_returns = metrics
        prefs = (cfg.get("model") or {}).get("preferences") or {}
        overrides = prefs.get("overrides") or {}
        risk = cfg.get("risk") or {}
        sigma = overrides.get("volatility", risk.get("volatility"))
        rf = float(prefs.get("riskFreeRate", 0.04))
        kelly_scale = float(prefs.get("kellyScale", 0.5))
        fk = solve_gh7_kelly(scenario_returns, sigma, rf)
        hk = (fk * kelly_scale) if fk is not None else None
        w_max_raw = ((cfg.get("position") or {}).get("constraints") or {}).get("maxWeight", 0.3)
        w_max = float(w_max_raw) if is_finite_number(w_max_raw) and float(w_max_raw) >= 0 else 0.3

        selected.append(sym)
        target_cagrs.append(expected_cagr)
        max_weights.append(w_max)
        half_kellys.append(hk)
    return selected, target_cagrs, max_weights, half_kellys


def _normalize_half_kelly_vector(
    half_kellys: list[float | None],
    max_weights: list[float],
) -> np.ndarray:
    raw = np.array(
        [
            min(float(hk), w_max) if hk is not None and hk > 0.0 else 0.0
            for hk, w_max in zip(half_kellys, max_weights, strict=True)
        ],
        dtype=np.float64,
    )
    total = float(np.sum(raw))
    vec = np.zeros(len(half_kellys) + 1, dtype=np.float64)
    if total > 1.0:
        vec[:-1] = raw / total
        vec[-1] = 0.0
    else:
        vec[:-1] = raw
        vec[-1] = 1.0 - total
    return vec


def _extract_ticker_macro_profile(
    cfg: dict[str, Any],
) -> tuple[float, float, dict[str, tuple[float, float]]] | None:
    metrics = _compute_scenario_metrics(cfg)
    if metrics is None:
        return None
    exp_mult, exp_cagr, scen_returns = metrics
    prefs = (cfg.get("model") or {}).get("preferences") or {}
    horizon = float(prefs.get("horizon") or 5.0)
    active = [
        s
        for s in (cfg.get("scenarios") or [])
        if isinstance(s, dict) and not str(s.get("name") or "").startswith("RETIRED")
    ]
    by_state: dict[str, tuple[float, float]] = {}
    for scen, (_prob, r_ann) in zip(active, scen_returns, strict=False):
        raw_state = scen.get("macroState")
        if isinstance(raw_state, str) and raw_state.strip():
            state = raw_state.strip()
            by_state[state] = (r_ann, (1.0 + r_ann) ** horizon)
    return exp_mult, exp_cagr, by_state


def _eval_weighted_stress(
    weights_dict: dict[str, float],
    cash_weight: float,
    selected: list[str],
    profiles: dict[str, tuple[float, float, dict[str, tuple[float, float]]]],
    macro_state: str,
    risk_free_rate: float,
) -> dict[str, float]:
    cash_mult_5y = (1.0 + risk_free_rate) ** 5.0
    base_5y = cash_weight * cash_mult_5y
    stressed_1y = cash_weight * risk_free_rate
    stressed_5y = cash_weight * cash_mult_5y
    for sym in selected:
        w = float(weights_dict.get(sym, 0.0))
        exp_mult, exp_cagr, by_state = profiles[sym]
        r_1y, mult_5y = by_state.get(macro_state, (exp_cagr, exp_mult))
        base_5y += w * exp_mult
        stressed_1y += w * r_1y
        stressed_5y += w * mult_5y
    dd_vs_base = (stressed_5y / base_5y - 1.0) if base_5y > 0 else 0.0
    return {
        "stressedReturn1y": round(stressed_1y, 4),
        "stressedMultiple5y": round(stressed_5y, 4),
        "drawdownVsBaseline5y": round(dd_vs_base, 4),
    }


def compute_macro_state_stress(
    configs: dict[str, dict[str, Any]],
    selected: list[str],
    allocations: dict[str, Any],
    *,
    risk_free_rate: float = 0.04,
) -> list[dict[str, Any]]:
    """Stress-test current and jointBrbCapped weights across shared discrete macroState regimes."""
    profiles: dict[str, tuple[float, float, dict[str, tuple[float, float]]]] = {}
    state_members: dict[str, list[str]] = {}
    for sym in selected:
        cfg = configs.get(sym)
        if not isinstance(cfg, dict):
            continue
        prof = _extract_ticker_macro_profile(cfg)
        if prof is None:
            continue
        profiles[sym] = prof
        for state in prof[2]:
            state_members.setdefault(state, []).append(sym)

    shared = [(state, syms) for state, syms in sorted(state_members.items()) if len(syms) >= 2]
    if not shared:
        return []

    curr_entry = allocations.get("current") or {}
    brb_entry = allocations.get("jointBrbCapped") or {}
    curr_w = curr_entry.get("weights") or {}
    curr_cash = float(curr_entry.get("cashWeight") or 0.0)
    brb_w = brb_entry.get("weights") or {}
    brb_cash = float(brb_entry.get("cashWeight") or 0.0)
    active_selected = [sym for sym in selected if sym in profiles]

    out: list[dict[str, Any]] = []
    for state, members in shared:
        out.append(
            {
                "macroState": state,
                "matchedTickers": members,
                "current": _eval_weighted_stress(
                    curr_w, curr_cash, active_selected, profiles, state, risk_free_rate
                ),
                "jointBrbCapped": _eval_weighted_stress(
                    brb_w, brb_cash, active_selected, profiles, state, risk_free_rate
                ),
            }
        )
    return out


def analyze_portfolio_kelly(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
    drawdown_tolerance: float = DEFAULT_DRAWDOWN_TOLERANCE,
    lookback_days: int = TRADING_DAYS_PER_YEAR,
    risk_free_rate: float = 0.04,
    tickers: list[str] | None = None,
) -> dict[str, Any]:
    """Compare current, per-ticker 1/2K, joint Full Kelly, and joint BRB Kelly portfolios."""
    configs, fund_prices, holdings = load_analysis_universe(
        analysis_dir,
        fund_file=root_data_dir / "fund_data.json",
        holdings_file=root_data_dir / "holdings_details.json",
    )
    historical_prices = _load_json_dict(root_data_dir / "historical_prices.json")
    current_weights = _compute_portfolio_weights(configs, fund_prices, holdings, False)

    selected, cagrs, max_weights, half_kellys = _select_active_tickers(
        configs, current_weights, historical_prices, tickers
    )
    common_dates, daily_returns = extract_aligned_daily_returns(
        historical_prices, selected, lookback_days=lookback_days
    )
    gross = build_recentered_gross_returns(daily_returns, cagrs, risk_free_rate=risk_free_rate)

    n_assets = len(selected)
    upper_capped = np.array([*max_weights, 1.0], dtype=np.float64)
    upper_uncapped = np.ones(n_assets + 1, dtype=np.float64)
    lam = _brb_lambda(max_drawdown, drawdown_tolerance)

    curr_risky = np.array([current_weights.get(sym, 0.0) for sym in selected], dtype=np.float64)
    curr_sum = float(np.sum(curr_risky))
    w_current = np.zeros(n_assets + 1, dtype=np.float64)
    if curr_sum > 1.0:
        w_current[:-1] = curr_risky / curr_sum
    else:
        w_current[:-1] = curr_risky
        w_current[-1] = 1.0 - curr_sum

    w_half_k = _normalize_half_kelly_vector(half_kellys, max_weights)
    w_joint_full_cap = solve_penalized_kelly(gross, upper_capped, lam, 0.0)
    w_joint_brb_cap, nu_cap = solve_joint_brb_kelly(
        gross, upper_capped, max_drawdown=max_drawdown, drawdown_tolerance=drawdown_tolerance
    )
    w_joint_brb_uncap, nu_uncap = solve_joint_brb_kelly(
        gross, upper_uncapped, max_drawdown=max_drawdown, drawdown_tolerance=drawdown_tolerance
    )

    allocations = {
        "current": _portfolio_stats(gross, w_current, selected, max_drawdown, daily_returns),
        "perTickerHalfKelly": _portfolio_stats(
            gross, w_half_k, selected, max_drawdown, daily_returns
        ),
        "jointFullKellyCapped": _portfolio_stats(
            gross, w_joint_full_cap, selected, max_drawdown, daily_returns
        ),
        "jointBrbCapped": {
            **_portfolio_stats(gross, w_joint_brb_cap, selected, max_drawdown, daily_returns),
            "nu": round(nu_cap, 8),
        },
        "jointBrbUncapped": {
            **_portfolio_stats(gross, w_joint_brb_uncap, selected, max_drawdown, daily_returns),
            "nu": round(nu_uncap, 8),
        },
    }
    avg_rho = _weighted_avg_corr(daily_returns, w_current)
    universe_pca = compute_pca_concentration(daily_returns)
    macro_stress = compute_macro_state_stress(
        configs, selected, allocations, risk_free_rate=risk_free_rate
    )
    return {
        "tickers": selected,
        "windowStart": common_dates[0],
        "windowEnd": common_dates[-1],
        "tradingDays": len(common_dates),
        "maxDrawdown": max_drawdown,
        "drawdownTolerance": drawdown_tolerance,
        "lambda": round(lam, 4),
        "riskFreeRate": risk_free_rate,
        "targetCagrs": {sym: round(c, 6) for sym, c in zip(selected, cagrs, strict=True)},
        "maxWeights": {sym: round(w, 6) for sym, w in zip(selected, max_weights, strict=True)},
        "currentWeightedAvgCorr": round(avg_rho, 4) if avg_rho is not None else None,
        "universePca": universe_pca,
        "allocations": allocations,
        "macroStateStress": macro_stress,
    }


def format_portfolio_kelly_report(result: dict[str, Any]) -> str:
    """Format a readable privacy-safe comparison table."""
    tickers: list[str] = result["tickers"]
    header_cols = " ".join(f"{sym:>7}" for sym in [*tickers, "CASH"])
    lines = [
        (
            f"Joint Multi-Asset BRB Kelly ({result['windowStart']} -> {result['windowEnd']}, "
            f"n={result['tradingDays']}d, DD<={result['maxDrawdown']:.0%}, "
            f"tol={result['drawdownTolerance']:.0%}, lam={result['lambda']:.2f})"
        ),
        f"{'Allocation':<22} {header_cols} | {'GeoCAGR':>8} {'Vol':>7} {'CVaR95':>8} {'P(DD)ub':>8} {'EffBets':>7}",
        "-" * (65 + 8 * (len(tickers) + 1)),
    ]
    labels = [
        ("current", "Current"),
        ("perTickerHalfKelly", "Per-Ticker 1/2K"),
        ("jointFullKellyCapped", "Joint FullK (capped)"),
        ("jointBrbCapped", "Joint BRB (capped)"),
        ("jointBrbUncapped", "Joint BRB (uncapped)"),
    ]
    for key, label in labels:
        entry = result["allocations"][key]
        w_cells = " ".join(f"{entry['weights'][sym]:>6.1%}" for sym in tickers)
        c_cell = f"{entry['cashWeight']:>6.1%}"
        lines.append(
            f"{label:<22} {w_cells} {c_cell} | "
            f"{entry['expectedGeoCagr']:>7.2%} {entry['annualizedVol']:>6.1%} "
            f"{entry['dailyCvar95']:>+7.2%} {entry['brbDrawdownBound']:>7.2%} "
            f"{entry['effectiveBets']:>7.2f}"
        )
    avg_rho = result.get("currentWeightedAvgCorr")
    universe_pca = result.get("universePca")
    summary_bits: list[str] = []
    if avg_rho is not None:
        summary_bits.append(f"Current weighted-avg pairwise corr: {avg_rho:+.3f}")
    if isinstance(universe_pca, dict):
        summary_bits.append(
            f"Universe corr PCA: PC1 {universe_pca['pc1Share']:.1%}, "
            f"EffBets {universe_pca['effectiveBets']:.2f}"
        )
    if summary_bits:
        lines.append(" | ".join(summary_bits))
    macro_stress = result.get("macroStateStress") or []
    if macro_stress:
        lines.extend(
            [
                "",
                "Shared Macro-State Stress Test (Current vs Joint BRB Capped):",
                f"{'MacroState':<20} {'Tickers':<14} | {'Curr 1Y':>8} {'Curr 5Y':>8} {'vsBase':>8} | {'BRB 1Y':>8} {'BRB 5Y':>8} {'vsBase':>8}",
            ]
        )
        for row in macro_stress:
            c = row["current"]
            b = row["jointBrbCapped"]
            members = ",".join(row["matchedTickers"])
            lines.append(
                f"{row['macroState']:<20} {members:<14} | "
                f"{c['stressedReturn1y']:>+7.1%} {c['stressedMultiple5y']:>7.2f}x {c['drawdownVsBaseline5y']:>+7.1%} | "
                f"{b['stressedReturn1y']:>+7.1%} {b['stressedMultiple5y']:>7.2f}x {b['drawdownVsBaseline5y']:>+7.1%}"
            )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--max-drawdown", type=float, default=DEFAULT_MAX_DRAWDOWN)
    parser.add_argument("--tolerance", type=float, default=DEFAULT_DRAWDOWN_TOLERANCE)
    parser.add_argument("--lookback-days", type=int, default=TRADING_DAYS_PER_YEAR)
    parser.add_argument("--rf", type=float, default=0.04)
    parser.add_argument("--tickers", type=str, default=None, help="Comma-separated ticker list.")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    tickers = (
        [t.strip().upper() for t in args.tickers.split(",") if t.strip()] if args.tickers else None
    )
    try:
        result = analyze_portfolio_kelly(
            analysis_dir=args.data_dir,
            root_data_dir=args.root_data_dir,
            max_drawdown=args.max_drawdown,
            drawdown_tolerance=args.tolerance,
            lookback_days=args.lookback_days,
            risk_free_rate=args.rf,
            tickers=tickers,
        )
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2
    print(json.dumps(result, indent=2) if args.json else format_portfolio_kelly_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
