"""Joint Multi-Asset Busseti-Ryu-Boyd (BRB) Drawdown-Constrained Kelly CLI.

Combines probability-weighted annualized scenario returns (`data/analysis/<SYM>.json`) with empirical
aligned US session returns (`data/historical_prices.json`) so cross-asset
correlations and joint crash tails shape portfolio weights across holdings + cash.

Read-only, zero-network, privacy-safe (emits weights and ratios only; never dollar
balances or share counts).
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.belief_gap import (
    _active_scenarios,
    _compute_portfolio_weights,
    _extract_model_inputs,
    _resolve_effective_price,
    load_analysis_universe,
)
from scripts.analysis.daily_bars import _hours
from scripts.analysis.kelly_math import (
    DEFAULT_DRAWDOWN_TOLERANCE,
    DEFAULT_MAX_DRAWDOWN,
    compute_residual_volatility,
    compute_scenario_volatility,
    is_finite_number,
    solve_gh7_kelly,
)
from scripts.analysis.scenario_math import compute_scenario_metrics
from scripts.analysis.valuation_freshness import NY, permitted
from scripts.utils import strict_json
from scripts.utils.market_sessions import (
    is_session,
    price_returns,
    session_on_or_after,
    session_on_or_before,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
TRADING_DAYS_PER_YEAR = 252


def _load_json_dict(path: Path) -> dict[str, Any]:
    try:
        raw = strict_json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read valid JSON from {path.name}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"Expected an object in {path.name}")
    return raw


def _brb_lambda(max_drawdown: float, drawdown_tolerance: float) -> float:
    if not is_finite_number(max_drawdown) or not 0.0 < float(max_drawdown) < 1.0:
        raise ValueError(f"max_drawdown must be in (0, 1); got {max_drawdown}")
    if not is_finite_number(drawdown_tolerance) or not 0.0 < float(drawdown_tolerance) < 1.0:
        raise ValueError(f"drawdown_tolerance must be in (0, 1); got {drawdown_tolerance}")
    return math.log(float(drawdown_tolerance)) / math.log(1.0 - float(max_drawdown))


def _weekday_simple_returns(price_map: Any) -> dict[str, float]:
    """Keep only adjacent US sessions, even when the market series itself has gaps."""
    return price_returns(price_map)


def extract_aligned_daily_returns(
    historical_prices: dict[str, Any],
    symbols: list[str],
    lookback_days: int = TRADING_DAYS_PER_YEAR,
    min_overlap_days: int = 30,
) -> tuple[list[str], np.ndarray]:
    """Return aligned US equity session daily returns (M x N) for the requested symbols."""
    if not symbols:
        raise ValueError("At least one symbol is required")
    observed = price_returns(historical_prices.get("^GSPC"))
    if not observed:
        raise ValueError("Missing ^GSPC reference returns for the joint window")
    per_symbol = {sym: _weekday_simple_returns(historical_prices.get(sym)) for sym in symbols}
    missing = [sym for sym, series in per_symbol.items() if not series]
    if missing:
        raise ValueError(f"Missing weekday return history for: {', '.join(missing)}")

    common_dates = sorted(set(observed).intersection(*per_symbol.values()))
    if common_dates and common_dates[-1] != max(observed):
        raise ValueError("Stale joint return window at the US session close")
    if lookback_days < 0 or min_overlap_days < 1:
        raise ValueError("Invalid joint return window")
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


def _solve_piecewise_theta(
    breakpoints: np.ndarray,
    eval_sum: Callable[[float], float],
    target: float,
) -> float:
    lo = 0
    hi = int(breakpoints.size) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if eval_sum(float(breakpoints[mid])) > target:
            lo = mid
        else:
            hi = mid
    t0, t1 = float(breakpoints[lo]), float(breakpoints[hi])
    s0, s1 = eval_sum(t0), eval_sum(t1)
    if abs(s0 - s1) <= 1e-15:
        return 0.5 * (t0 + t1)
    return t0 + (t1 - t0) * (s0 - target) / (s0 - s1)


def _project_capped_sum(
    values: np.ndarray,
    upper: np.ndarray,
    target: float,
) -> tuple[np.ndarray, float]:
    if target <= 0.0:
        return np.zeros_like(values, dtype=np.float64), float(np.max(values)) + 1.0
    u_sum = float(np.sum(upper))
    if u_sum <= target + 1e-12:
        return upper.astype(np.float64, copy=True), float(np.min(values - upper)) - 1.0
    bp = np.sort(np.concatenate((values - upper, values)))
    theta = _solve_piecewise_theta(
        bp,
        lambda th: float(np.sum(np.clip(values - th, 0.0, upper))),
        target,
    )
    return np.clip(values - theta, 0.0, upper), theta


def project_capped_simplex(values: np.ndarray, upper: np.ndarray) -> np.ndarray:
    """Project values onto {b : 0 <= b <= upper, sum(b) = 1} via exact breakpoints."""
    if float(np.sum(upper)) < 1.0 - 1e-9:
        raise ValueError("Sum of upper bounds must be at least 1.0")
    projected, _ = _project_capped_sum(values, upper, 1.0)
    total = float(np.sum(projected))
    return projected / total if total > 0.0 else projected


def _project_disjoint_clusters(
    values: np.ndarray,
    upper: np.ndarray,
    indexed: list[tuple[np.ndarray, float]],
) -> np.ndarray:
    pre: list[tuple[np.ndarray, np.ndarray, float]] = []
    in_cluster = np.zeros(values.size, dtype=bool)
    max_total = 0.0
    for idx_arr, cap in indexed:
        in_cluster[idx_arr] = True
        b_cap, lam_k = _project_capped_sum(values[idx_arr], upper[idx_arr], cap)
        pre.append((idx_arr, b_cap, lam_k))
        max_total += min(float(np.sum(upper[idx_arr])), cap)
    free_mask = ~in_cluster
    max_total += float(np.sum(upper[free_mask]))
    if max_total < 1.0 - 1e-9:
        raise ValueError("Feasible set is empty: upper and cluster caps sum to less than 1.0")

    def eval_vec(theta: float) -> np.ndarray:
        out = np.empty_like(values, dtype=np.float64)
        out[free_mask] = np.clip(values[free_mask] - theta, 0.0, upper[free_mask])
        for idx_arr, b_cap, lam_k in pre:
            out[idx_arr] = (
                b_cap if theta < lam_k else np.clip(values[idx_arr] - theta, 0.0, upper[idx_arr])
            )
        return out

    extra = np.array([lam_k for _, _, lam_k in pre], dtype=np.float64)
    bp = np.sort(np.concatenate((values - upper, values, extra)))
    theta = _solve_piecewise_theta(bp, lambda th: float(np.sum(eval_vec(th))), 1.0)
    out = eval_vec(theta)
    total = float(np.sum(out))
    return out / total if abs(total - 1.0) > 1e-9 and total > 0.0 else out


def _project_halfspace(vec: np.ndarray, idx_arr: np.ndarray, cap: float) -> np.ndarray:
    total = float(np.sum(vec[idx_arr]))
    if total <= cap:
        return vec
    out = vec.copy()
    out[idx_arr] -= (total - cap) / float(idx_arr.size)
    return out


def _has_cluster_violation(
    vec: np.ndarray,
    indexed_caps: list[tuple[np.ndarray, float]],
    tol: float = 1e-13,
) -> bool:
    return any(float(np.sum(vec[idx_arr])) > cap + tol for idx_arr, cap in indexed_caps)


def project_constrained_simplex(
    values: np.ndarray,
    upper: np.ndarray,
    cluster_caps: Sequence[tuple[Sequence[int], float]] | None = None,
) -> np.ndarray:
    """Project values onto capped simplex intersected with sum_{i in C} b_i <= cap_C."""
    if not np.isfinite(values).all() or not np.isfinite(upper).all() or (upper < 0).any():
        raise ValueError("Non-finite weights or invalid position limits")
    proj = project_capped_simplex(values, upper)
    if not cluster_caps:
        return proj

    indexed = []
    for idxs, cap in cluster_caps:
        if (
            not is_finite_number(cap)
            or cap < 0
            or len(set(idxs)) != len(idxs)
            or any(i < 0 or i >= values.size for i in idxs)
        ):
            raise ValueError("Invalid cluster cap or membership")
        if len(idxs):
            indexed.append((np.array(idxs, dtype=np.intp), float(cap)))
    if not indexed or not _has_cluster_violation(proj, indexed):
        return proj

    all_idxs = [i for idx_arr, _ in indexed for i in idx_arr.tolist()]
    if len(all_idxs) == len(set(all_idxs)):
        return _project_disjoint_clusters(values, upper, indexed)

    x = np.array(values, dtype=np.float64)
    p_simplex = np.zeros_like(x)
    p_clusters = [np.zeros_like(x) for _ in indexed]
    for _ in range(1500):
        prev = x.copy()
        dual_change = 0.0
        for m, (idx_arr, cap) in enumerate(indexed):
            y = x + p_clusters[m]
            x_new = _project_halfspace(y, idx_arr, cap)
            dual_change = max(dual_change, float(np.max(np.abs(x - x_new))))
            p_clusters[m] = y - x_new
            x = x_new
        y_s = x + p_simplex
        x = project_capped_simplex(y_s, upper)
        p_simplex = y_s - x
        if (
            dual_change < 1e-13
            and float(np.max(np.abs(x - prev))) < 1e-13
            and not _has_cluster_violation(x, indexed)
        ):
            return x
    raise ValueError("Cluster projection failed to converge or constraints are infeasible")


def brb_moment_portfolio(gross_returns: np.ndarray, weights: np.ndarray, lam: float) -> float:
    """Evaluate E[(r^T b)^(-lam)] safely; returns math.inf on ruin or float overflow."""
    wealth = gross_returns @ weights
    if not np.isfinite(wealth).all() or np.any(wealth <= 1e-12):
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
    # On the unit simplex any constant gradient component cancels. Retaining
    # it in the spectral step can reduce the step by orders of magnitude.
    grad_l = (gross_returns.T @ (1.0 / wealth)) / float(len(wealth))
    grad_l -= grad_l.mean()
    if nu == 0.0:
        return log_growth, grad_l

    exponents = -float(lam) * log_w
    if np.any(exponents > 700.0):
        return -math.inf, np.zeros_like(weights)
    tilted = np.exp(exponents)
    moment = float(np.mean(tilted))
    grad_g = (-float(lam) / float(len(wealth))) * (gross_returns.T @ (tilted / wealth))
    grad_g -= grad_g.mean()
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
    cluster_caps: Sequence[tuple[Sequence[int], float]] | None = None,
) -> tuple[np.ndarray, float, np.ndarray, float]:
    t = step
    while t > 1e-12:
        candidate = project_constrained_simplex(weights + t * grad, upper, cluster_caps)
        cand_val, cand_grad = _penalized_obj_grad(gross_returns, candidate, lam, nu)
        required = val + 1e-4 * float(grad @ (candidate - weights))
        if cand_val >= required - 8 * math.ulp(max(1.0, abs(val))):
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
    cluster_caps: Sequence[tuple[Sequence[int], float]] | None = None,
) -> np.ndarray:
    """Maximize E[log(r^T b)] - nu * E[(r^T b)^(-lam)] over {0 <= b <= upper, cluster caps, sum b = 1}."""
    if b0 is None:
        init = np.zeros(gross_returns.shape[1], dtype=np.float64)
        init[-1] = 1.0
        weights = project_constrained_simplex(init, upper, cluster_caps)
    else:
        weights = project_constrained_simplex(np.array(b0, dtype=np.float64), upper, cluster_caps)

    val, grad = _penalized_obj_grad(gross_returns, weights, lam, nu)
    # The simplex directional gap bounds any further gain by concavity.
    # In a zero-edge market keep cash, avoiding a trade on floating-point noise.
    if math.isfinite(val) and float(np.max(grad) - grad @ weights) <= 1e-13:
        return weights
    # Aim for a small initial move even with near-constant or heavily penalized assets.
    step = min(1e4, 0.005 / max(float(np.linalg.norm(grad)), 1e-12))
    for _ in range(max_iters):
        next_w, next_val, next_grad, used_t = _line_search_step(
            gross_returns, upper, weights, val, grad, step, lam, nu, cluster_caps
        )
        diff = next_w - weights
        if float(np.linalg.norm(diff)) < 1e-10:
            weights, val, grad = next_w, next_val, next_grad
            break
        grad_diff = next_grad - grad
        denom = float(grad_diff @ grad_diff)
        if denom > 1e-24 and float(diff @ grad_diff) < 0.0:
            step = min(1e4, max(1e-4, float(-(diff @ grad_diff)) / denom))
        else:
            step = min(1e4, used_t * 1.5)
        weights, val, grad = next_w, next_val, next_grad
    # A tiny accepted step or an exhausted iteration budget alone says
    # nothing about optimality. Check the projected first-order condition.
    residual = project_constrained_simplex(weights + grad, upper, cluster_caps) - weights
    if not math.isfinite(val) or np.linalg.norm(residual) > 1e-9 * max(1.0, abs(lam * nu)):
        raise ValueError("Kelly optimizer did not converge to a stationary allocation")
    return weights


def solve_joint_brb_kelly(
    gross_returns: np.ndarray,
    upper: np.ndarray,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
    drawdown_tolerance: float = DEFAULT_DRAWDOWN_TOLERANCE,
    cluster_caps: Sequence[tuple[Sequence[int], float]] | None = None,
) -> tuple[np.ndarray, float]:
    """Solve joint BRB drawdown-constrained Kelly weights and dual multiplier nu."""
    lam = _brb_lambda(max_drawdown, drawdown_tolerance)
    if (
        gross_returns.ndim != 2
        or gross_returns.size == 0
        or gross_returns.shape[1] != len(upper)
        or not np.isfinite(upper).all()
        or (upper < 0).any()
        or not np.isfinite(gross_returns).all()
        or (gross_returns <= 0).any()
    ):
        raise ValueError("Expected finite positive gross return scenarios aligned to caps")
    b_full = solve_penalized_kelly(gross_returns, upper, lam, 0.0, cluster_caps=cluster_caps)
    if brb_moment_portfolio(gross_returns, b_full, lam) <= 1.0:
        return b_full, 0.0

    nu_lo = 0.0
    nu_hi = 1e-4
    b_hi = solve_penalized_kelly(
        gross_returns, upper, lam, nu_hi, b_full, cluster_caps=cluster_caps
    )
    while brb_moment_portfolio(gross_returns, b_hi, lam) > 1.0 and nu_hi < 1e6:
        nu_lo = nu_hi
        nu_hi *= 2.0
        b_hi = solve_penalized_kelly(
            gross_returns, upper, lam, nu_hi, b_hi, cluster_caps=cluster_caps
        )

    if brb_moment_portfolio(gross_returns, b_hi, lam) > 1.0:
        raise ValueError("BRB constraint infeasible or solver failed to find a feasible portfolio")
    b_best = b_hi
    for _ in range(35):
        nu_mid = 0.5 * (nu_lo + nu_hi)
        b_mid = solve_penalized_kelly(
            gross_returns, upper, lam, nu_mid, b_best, cluster_caps=cluster_caps
        )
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
    if not np.isfinite(wealth).all() or np.any(wealth <= 1e-12):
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
    ordered = np.sort(simple_returns)
    mass = float(alpha) * len(ordered)
    count = int(mass)
    extra = float(ordered[count]) * (mass - count) if count < len(ordered) else 0.0
    return (float(ordered[:count].sum()) + extra) / mass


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


def _mark_universe(
    configs: dict[str, dict[str, Any]],
    fund_prices: dict[str, Any],
    holdings: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """Value positions and scenarios at the same override, close or snapshot mark."""
    marked = {}
    sources = {}
    for sym, cfg in configs.items():
        price, source = _resolve_effective_price(cfg, fund_prices, False)
        sources[sym] = source
        marked[sym] = {**cfg, "market": {**(cfg.get("market") or {}), "price": price}}
    positions = holdings or {sym: cfg.get("position") or {} for sym, cfg in configs.items()}
    for sym, details in positions.items():
        raw = details.get("shares") if isinstance(details, dict) else None
        if raw is None:
            if holdings:
                raise ValueError(f"Missing shares for {sym}")
            continue
        try:
            shares = float(raw)
        except (ValueError, TypeError):
            raise ValueError(f"Invalid shares for {sym}") from None
        if not math.isfinite(shares) or shares < 0 or isinstance(raw, bool):
            raise ValueError(f"Invalid long-only shares for {sym}")
        if shares > 0 and sources.get(sym.upper(), "unavailable") == "unavailable":
            raise ValueError(f"Missing config or price for held position {sym}")
    return marked, sources


def _select_active_tickers(
    configs: dict[str, dict[str, Any]],
    current_weights: dict[str, float],
    explicit_tickers: list[str] | None,
) -> tuple[list[str], list[float], list[float], list[float], dict[str, float]]:
    held = {sym for sym, weight in current_weights.items() if weight > 0}
    selected = explicit_tickers or sorted(held)
    if len(set(selected)) != len(selected):
        raise ValueError("Duplicate tickers would count a position twice")
    missing = held.difference(selected)
    if missing:
        raise ValueError(f"Held tickers omitted from comparison: {', '.join(sorted(missing))}")
    target_cagrs: list[float] = []
    max_weights: list[float] = []
    scaled_kellys: list[float] = []
    scales = {}
    for sym in selected:
        if sym not in configs:
            raise ValueError(f"At least one symbol lacks an analysis configuration: {sym}")
        cfg = configs[sym]
        if not permitted(cfg, "sizing"):
            raise ValueError(f"Unavailable sizing inputs for {sym}")
        metrics = compute_scenario_metrics(cfg)
        if metrics is None:
            raise ValueError(f"Invalid scenario valuation for {sym}")
        _, expected_cagr, scenario_returns = metrics
        inputs = _extract_model_inputs(cfg, cfg["market"]["price"])
        if inputs.get("researchHold"):
            raise ValueError(f"Research hold for {sym}: {inputs['researchHold']}")
        residual = compute_residual_volatility(inputs["volatility"], scenario_returns)
        full = solve_gh7_kelly(scenario_returns, residual, inputs["riskFreeRate"])
        if full is None or inputs["kellyScale"] < 0:
            raise ValueError(f"Invalid volatility or Kelly parameters for {sym}")
        scales[sym] = inputs["kellyScale"]
        target_cagrs.append(expected_cagr)
        max_weights.append(inputs["maxWeight"])
        scaled_kellys.append(full * scales[sym])
    return selected, target_cagrs, max_weights, scaled_kellys, scales


def adverse_states(
    states: list[tuple[float, float]], probability_mass: float
) -> list[tuple[float, float]]:
    """Minimize annual mean within a total-variation ball on the specified support."""
    if not is_finite_number(probability_mass) or not 0 <= probability_mass <= 1:
        raise ValueError("Adverse probability mass must be in [0, 1]")
    order = sorted(range(len(states)), key=lambda i: states[i][1])
    worst = order[0]
    probabilities = [p for p, _ in states]
    remaining = probability_mass
    for i in reversed(order[1:]):
        if states[i][1] == states[worst][1] or remaining <= 0:
            break
        shift = min(remaining, probabilities[i])
        probabilities[worst] += shift
        probabilities[i] -= shift
        remaining -= shift
    return [(p, state[1]) for p, state in zip(probabilities, states, strict=True)]


def _scenario_assumptions(
    configs: dict[str, dict[str, Any]], selected: list[str], probability_mass: float, haircut: float
) -> tuple[list[float], list[float], dict[str, Any]]:
    """Keep terminal valuation, the annual Kelly mean and the adverse mean distinct."""
    if not is_finite_number(haircut) or haircut < 0:
        raise ValueError("Annual haircut must be finite and nonnegative")
    means, adverse = [], []
    diagnostics = {}
    for sym in selected:
        cfg = configs[sym]
        metrics = compute_scenario_metrics(cfg)
        if metrics is None:
            raise ValueError(f"Invalid scenario valuation for {sym}")
        states = metrics[2]
        shifted = adverse_states(states, probability_mass)
        means.append(math.fsum(p * r for p, r in states))
        shifted_mean = math.fsum(p * r for p, r in shifted)
        adverse.append(shifted_mean - haircut)
        inputs = _extract_model_inputs(cfg, cfg["market"]["price"])
        sigma = compute_scenario_volatility(states)
        residual = compute_residual_volatility(inputs["volatility"], shifted)
        full = solve_gh7_kelly(shifted, residual, inputs["riskFreeRate"])
        if sigma is None or full is None:
            raise ValueError(f"Invalid stressed Kelly distribution for {sym}")
        diagnostics[sym] = {
            "scenarioVolatility": sigma,
            "volatilityFloorBinds": sigma > inputs["volatility"],
            "shiftedMean": shifted_mean,
            "probabilityStressScaledKelly": full * inputs["kellyScale"],
        }
    return means, adverse, diagnostics


def stress_matrix(daily: np.ndarray, means: list[float], risk_free_rate: float) -> np.ndarray:
    """Overlay one simultaneous marginal-worst day per 252 observations, at least one."""
    stressed = build_recentered_gross_returns(daily, means, risk_free_rate)
    count = max(1, round(len(stressed) / TRADING_DAYS_PER_YEAR))
    crash = np.min(stressed, axis=0, keepdims=True)
    return np.vstack((stressed, np.repeat(crash, count, axis=0)))


def _stress_targets(cfg: dict[str, Any]) -> dict[str, float | None]:
    metrics = compute_scenario_metrics(cfg)
    if metrics is None:
        raise ValueError("Invalid stress inputs")
    _, terminal, states = metrics
    mean = math.fsum(p * r for p, r in states)
    targets: dict[str, float | None] = {
        "annualizedExpectedTerminal": terminal,
        "annualMeanDown3pp": mean - 0.03 if mean > -0.97 else None,
    }
    for name, factor in (("exitPeDown10", 0.9), ("exitPeUp10", 1.1), ("bullToBear5pp", 1.0)):
        trial = copy.deepcopy(cfg)
        active = _active_scenarios(trial)
        if name == "bullToBear5pp":
            ids = [s.get("id") for s in active]
            if ids.count("bull") != 1 or ids.count("bear") != 1:
                targets[name] = None
                continue
            active[ids.index("bull")]["prob"] -= 0.05
            active[ids.index("bear")]["prob"] += 0.05
        else:
            for state in active:
                row = (
                    state["valuation"]
                    if state.get("valuation", {}).get("exitPe") is not None
                    else state
                )
                row["exitPe"] *= factor
        updated = compute_scenario_metrics(trial)
        targets[name] = math.fsum(p * r for p, r in updated[2]) if updated else None
    return targets


def _path_risk(
    returns: np.ndarray, weights: np.ndarray, rate: float, continuous: bool
) -> dict[str, Any]:
    """Historical fixed-weight diagnostic using raw returns, with initial NAV in the peak."""
    daily = returns @ weights[:-1] + weights[-1] * math.expm1(
        math.log1p(rate) / TRADING_DAYS_PER_YEAR
    )
    levels = np.cumprod(np.r_[1.0, 1.0 + daily])
    drawdown = 1 - levels / np.maximum.accumulate(levels)
    active = weights[:-1] > 1e-10
    joint = (
        np.all(returns[:, active] < 0, axis=1) if active.any() else np.zeros(len(daily), dtype=bool)
    )
    return dict(
        peakToTroughLoss=float(drawdown.max()) if continuous else None,
        worstSession=float(daily.min()),
        dailyCvar95=compute_daily_cvar(daily),
        allRiskyDownSessions=int(joint.sum()),
        worstJointSession=float(daily[joint].min()) if joint.any() else None,
    )


def _contiguous(days: list[str]) -> bool:
    return all(
        session_on_or_after(date.fromisoformat(a) + timedelta(days=1)).isoformat() == b
        for a, b in zip(days, days[1:], strict=False)
    )


def _latest_completed_session() -> date:
    now = datetime.now(NY)
    day = now.date()
    if now < datetime.fromisoformat(_hours(day)["closeAt"]):
        day -= timedelta(days=1)
    return session_on_or_before(day)


def _require_current_window(
    days: list[str], prices: dict[str, Any], selected: list[str], *, as_of: date | None = None
) -> None:
    """Require a complete window through the independently scheduled close."""
    if not days or not _contiguous(days):
        raise ValueError("Missing session within the joint return window")
    latest = _latest_completed_session()
    expected = session_on_or_before(as_of) if as_of else latest
    if expected > latest:
        raise ValueError("Cannot use a future US session")
    if days[-1] != expected.isoformat():
        raise ValueError(f"Stale or mismatched joint return window, expected {expected}")
    for symbol in [*selected, "^GSPC"]:
        for key in prices.get(symbol, {}):
            if not isinstance(key, str) or key[:10] <= days[-1]:
                continue
            try:
                stamp = date.fromisoformat(key[:10])
            except ValueError:
                continue
            if stamp.year >= 2018 and is_session(stamp):
                raise ValueError(f"Joint history ends before the {symbol} session on {stamp}")


def _risk_sensitivity(
    configs: dict[str, dict[str, Any]],
    selected: list[str],
    annual_means: list[float],
    days: list[str],
    history: np.ndarray,
    baseline: np.ndarray,
    current: np.ndarray,
    optimized: np.ndarray,
    upper: np.ndarray,
    caps: Sequence[tuple[Sequence[int], float]],
    rate: float,
    loss: float,
    tolerance: float,
) -> dict[str, Any]:
    """Revalue fixed weights before independently refitting each capped stress case."""
    targets = {sym: _stress_targets(configs[sym]) for sym in selected}
    results: dict[str, Any] = {}

    def compare(sample: np.ndarray, drifts: list[float]) -> dict[str, Any]:
        gross = build_recentered_gross_returns(sample, drifts, rate)
        fixed = compute_portfolio_brb_bound(gross, optimized, loss)
        fit, _ = solve_joint_brb_kelly(gross, upper, loss, tolerance, caps)
        return dict(
            observations=len(sample),
            start=days[-len(sample)],
            end=days[-1],
            fixedBound=round(fixed, 6),
            exceedsTolerance=fixed > tolerance + 1e-8,
            refitBound=round(compute_portfolio_brb_bound(gross, fit, loss), 6),
            refitCash=round(float(fit[-1]), 6),
            refitWeights={s: round(float(fit[i]), 6) for i, s in enumerate(selected)},
        )

    for window in (126, 252, 504):
        key = f"{window}Sessions"
        if len(history) < window or not _contiguous(days[-window:]):
            results[key] = {"unavailable": "Incomplete session window"}
        else:
            results[key] = compare(history[-window:], annual_means)
    for case in next(iter(targets.values())):
        missing = [s for s in selected if targets[s][case] is None]
        if missing:
            results[case] = {"unavailable": missing}
        else:
            results[case] = compare(
                baseline, [v for s in selected if (v := targets[s][case]) is not None]
            )
    continuous = _contiguous(days[-len(baseline) :])
    return dict(
        version="annual-scenario-means-v1",
        wealthFloor=1 - loss,
        assumption=(
            "Conditional initial-wealth bounds under recentered daily returns, before costs. "
            "Portfolio inputs stay fixed except for the named change. "
            "Historical peak losses use constant weights and raw returns."
        ),
        targets=targets,
        cases=results,
        historical=dict(
            continuous=continuous,
            current=_path_risk(baseline, current, rate, continuous),
            optimized=_path_risk(baseline, optimized, rate, continuous),
        ),
    )


def _forecast_sensitivity(
    daily_returns: np.ndarray,
    cagrs: list[float],
    weights: np.ndarray,
    risk_free_rate: float,
    max_drawdown: float,
) -> list[dict[str, float]]:
    """Stress annual risky drifts while retaining the original capped BRB portfolio."""
    rows = []
    for haircut in (0.01, 0.03, 0.05):
        stressed = [cagr - haircut for cagr in cagrs]
        if min(stressed) <= -1:
            break
        gross = build_recentered_gross_returns(daily_returns, stressed, risk_free_rate)
        bound = compute_portfolio_brb_bound(gross, weights, max_drawdown)
        rows.append({"annualHaircut": haircut, "initialWealthLossBound": round(bound, 6)})
    return rows


def _normalize_scaled_kelly_vector(
    scaled_kellys: list[float],
    max_weights: list[float],
) -> np.ndarray:
    raw = np.array(
        [min(hk, w_max) for hk, w_max in zip(scaled_kellys, max_weights, strict=True)],
        dtype=np.float64,
    )
    total = float(np.sum(raw))
    vec = np.zeros(len(scaled_kellys) + 1, dtype=np.float64)
    if total > 1.0:
        vec[:-1] = raw / total
        vec[-1] = 0.0
    else:
        vec[:-1] = raw
        vec[-1] = 1.0 - total
    return vec


def _extract_ticker_macro_profile(
    cfg: dict[str, Any],
) -> tuple[float, dict[str, float]]:
    metrics = compute_scenario_metrics(cfg)
    if metrics is None:
        raise ValueError(f"Missing stress valuation for {cfg.get('symbol')}")
    _, exp_cagr, scen_returns = metrics
    grouped: dict[str, list[tuple[float, float]]] = {}
    for scen, (prob, r_ann) in zip(_active_scenarios(cfg), scen_returns, strict=True):
        state = scen.get("macroState")
        if isinstance(state, str) and state.strip():
            grouped.setdefault(state.strip(), []).append((prob, r_ann))

    # Condition five-year wealth on the macro state before converting back to CAGR.
    by_state = {}
    for state, rows in grouped.items():
        if len(rows) == 1:
            by_state[state] = rows[0][1]
            continue
        mass = math.fsum(p for p, _ in rows)
        if not mass:
            raise ValueError(f"Ambiguous macro state {state} with zero probability")
        wealth = math.fsum((p / mass) * (1 + r) ** 5 for p, r in rows if p)
        by_state[state] = wealth ** (1 / 5) - 1
    return exp_cagr, by_state


def _eval_weighted_stress(
    weights_dict: dict[str, float],
    cash_weight: float,
    selected: list[str],
    profiles: dict[str, tuple[float, dict[str, float]]],
    macro_state: str,
    risk_free_rate: float,
) -> dict[str, float]:
    cash_mult_5y = (1.0 + risk_free_rate) ** 5.0
    base_5y = cash_weight * cash_mult_5y
    weighted_cagr = cash_weight * risk_free_rate
    stressed_5y = cash_weight * cash_mult_5y
    for sym in selected:
        w = float(weights_dict.get(sym, 0.0))
        exp_cagr, by_state = profiles[sym]
        state_cagr = by_state.get(macro_state, exp_cagr)
        base_5y += w * (1.0 + exp_cagr) ** 5
        weighted_cagr += w * state_cagr
        stressed_5y += w * (1.0 + state_cagr) ** 5
    dd_vs_base = (stressed_5y / base_5y - 1.0) if base_5y > 0 else 0.0
    return {
        "baselineMultiple5y": round(base_5y, 4),
        "weightedStateCagr": round(weighted_cagr, 4),
        "stressedMultiple5y": round(stressed_5y, 4),
        "changeVsBaseline5y": round(dd_vs_base, 4),
    }


def compute_macro_state_stress(
    configs: dict[str, dict[str, Any]],
    selected: list[str],
    allocations: dict[str, Any],
    *,
    risk_free_rate: float = 0.04,
) -> list[dict[str, Any]]:
    """Stress-test current and jointBrbCapped weights across shared discrete macroState regimes."""
    profiles: dict[str, tuple[float, dict[str, float]]] = {}
    state_members: dict[str, list[str]] = {}
    for sym in selected:
        prof = _extract_ticker_macro_profile(configs[sym])
        profiles[sym] = prof
        for state in prof[1]:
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

    robust = allocations.get("jointBrbRobust") or {}
    out: list[dict[str, Any]] = []
    for state, members in shared:
        out.append(
            {
                "macroState": state,
                "matchedTickers": members,
                "current": _eval_weighted_stress(
                    curr_w, curr_cash, selected, profiles, state, risk_free_rate
                ),
                "jointBrbRobust": _eval_weighted_stress(
                    robust.get("weights", {}),
                    robust.get("cashWeight", 0),
                    selected,
                    profiles,
                    state,
                    risk_free_rate,
                ),
                "jointBrbCapped": _eval_weighted_stress(
                    brb_w, brb_cash, selected, profiles, state, risk_free_rate
                ),
            }
        )
    return out


def _cluster_members(tickers: Any) -> list[str]:
    if not isinstance(tickers, list) or not tickers:
        raise ValueError("Missing thematic cluster members")
    if any(not isinstance(t, str) or not t.strip() for t in tickers):
        raise ValueError("Invalid thematic cluster member")
    members = [t.strip().upper() for t in tickers]
    if len(set(members)) != len(members):
        raise ValueError("Duplicate thematic cluster member")
    return members


def _cluster_limit(cluster: dict[str, Any]) -> float:
    warn, critical = cluster.get("warn"), cluster.get("critical")
    if (
        not isinstance(warn, (int, float))
        or not isinstance(critical, (int, float))
        or isinstance(warn, bool)
        or isinstance(critical, bool)
        or not 0 <= warn <= critical <= 1
    ):
        raise ValueError("Invalid thematic cluster thresholds, expected 0 <= warn <= critical <= 1")
    return float(warn)


def _extract_cluster_caps(
    policy: dict[str, Any],
    selected: list[str],
) -> tuple[list[tuple[tuple[int, ...], float]], list[dict[str, Any]]]:
    index_by_sym = {sym: idx for idx, sym in enumerate(selected)}
    caps: list[tuple[tuple[int, ...], float]] = []
    meta: list[dict[str, Any]] = []
    raw_clusters = policy.get("thematicClusters") if isinstance(policy, dict) else None
    if not isinstance(raw_clusters, list):
        raise ValueError("Expected an explicit list of thematic clusters")
    seen: set[str] = set()
    for cluster in raw_clusters:
        if not isinstance(cluster, dict):
            raise ValueError("Invalid thematic cluster")
        cid, label = cluster.get("id"), cluster.get("label")
        if not isinstance(cid, str) or not cid.strip() or cid.strip().casefold() in seen:
            raise ValueError("Missing or duplicate thematic cluster ID")
        if not isinstance(label, str) or not label.strip():
            raise ValueError("Missing thematic cluster label")
        cid = cid.strip()
        seen.add(cid.casefold())
        cap = _cluster_limit(cluster)
        members = [t for t in _cluster_members(cluster.get("tickers")) if t in index_by_sym]
        if not members:
            continue
        idxs = tuple(index_by_sym[sym] for sym in members)
        caps.append((idxs, cap))
        meta.append(
            {
                "id": cid,
                "label": label.strip(),
                "cap": cap,
                "tickers": members,
            }
        )
    return caps, meta


def _summarize_cluster_caps(
    cluster_meta: list[dict[str, Any]],
    allocations: dict[str, Any],
) -> list[dict[str, Any]]:
    curr_w = (allocations.get("current") or {}).get("weights") or {}
    fk_w = (allocations.get("jointFullKellyCapped") or {}).get("weights") or {}
    brb_w = (allocations.get("jointBrbCapped") or {}).get("weights") or {}
    robust_w = (allocations.get("jointBrbRobust") or {}).get("weights") or {}
    out: list[dict[str, Any]] = []
    for item in cluster_meta:
        members = item["tickers"]
        out.append(
            {
                "id": item["id"],
                "label": item["label"],
                "cap": round(float(item["cap"]), 6),
                "tickers": members,
                "currentWeight": round(sum(float(curr_w.get(sym, 0.0)) for sym in members), 6),
                "jointFullKellyCappedWeight": round(
                    sum(float(fk_w.get(sym, 0.0)) for sym in members), 6
                ),
                "jointBrbRobustWeight": round(
                    sum(float(robust_w.get(sym, 0)) for sym in members), 6
                ),
                "jointBrbCappedWeight": round(
                    sum(float(brb_w.get(sym, 0.0)) for sym in members), 6
                ),
            }
        )
    return out


def _transition_cost(
    current: np.ndarray, target: np.ndarray, gross: np.ndarray, cost_bps: float, max_drawdown: float
) -> dict[str, float]:
    """Proportional one-time cost on risky purchases and sales, paid from initial NAV."""
    if not math.isfinite(cost_bps) or not 0 <= cost_bps < 10000:
        raise ValueError("Trading cost must be in [0, 10000) basis points")
    rate = cost_bps / 10000
    # Solve invested NAV + cost on actual notional = initial NAV.
    low, high = 0.0, 1.0
    for _ in range(60):
        nav = (low + high) / 2
        traded = float(np.sum(np.abs(nav * target[:-1] - current[:-1])))
        if nav + rate * traded > 1:
            high = nav
        else:
            low = nav
    drag = 1 - low
    remaining = (max_drawdown - drag) / low
    bound = compute_portfolio_brb_bound(gross, target, remaining) if remaining > 0 else 1.0
    annual = math.exp(float(np.mean(np.log(gross @ target))) * TRADING_DAYS_PER_YEAR)
    return {
        "tradedFraction": round(traded, 6),
        "costFraction": round(drag, 8),
        "firstYearGeoNet": round(low * annual - 1, 6),
        "initialWealthLossBound": round(bound, 6),
    }


def solve_stressed_brb(
    gross: np.ndarray,
    upper: np.ndarray,
    current: np.ndarray,
    fixed: np.ndarray,
    caps: Sequence[tuple[Sequence[int], float]],
    loss: float,
    tolerance: float,
    cost_bps: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Re-optimize with a conservative reserve for self-financing transition costs."""
    if not is_finite_number(cost_bps) or not 0 <= cost_bps < 10000:
        raise ValueError("Trading cost must be in [0, 10000) basis points")
    rate = cost_bps / 10000
    # Drag c <= rate * (current risky + (1-c) * max risky) by the triangle inequality.
    risky_cap = min(1.0, float(upper[:-1].sum()))
    reserve = rate * (float(current[:-1].sum()) + risky_cap) / (1.0 + rate * risky_cap)
    if reserve >= loss:
        raise ValueError("Cannot certify the initial loss budget with this turnover reserve")
    remaining = (loss - reserve) / (1 - reserve)
    weights, nu = solve_joint_brb_kelly(gross, upper, remaining, tolerance, caps)
    moment = brb_moment_portfolio(gross, weights, _brb_lambda(remaining, tolerance))
    transition = _transition_cost(current, weights, gross, cost_bps, loss)
    if (
        not math.isfinite(moment)
        or moment > 1
        or not np.isfinite(weights).all()
        or abs(weights.sum() - 1) > 1e-8
        or weights.min() < -1e-8
        or np.any(weights > upper + 1e-8)
        or any(float(weights[list(idx)].sum()) > cap + 1e-8 for idx, cap in caps)
        or transition["initialWealthLossBound"] > tolerance + 5e-7
    ):
        raise ValueError("Post-cost BRB feasibility check failed")
    return weights, {
        "costBps": cost_bps,
        "reservedCost": reserve,
        "remainingLossBudget": remaining,
        "moment": moment,
        "nu": nu,
        "fixedWeightsBound": _transition_cost(current, fixed, gross, cost_bps, loss)[
            "initialWealthLossBound"
        ],
        "transition": transition,
    }


def analyze_portfolio_kelly(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    policy_path: Path | None = None,
    as_of: date | None = None,
    max_drawdown: float = DEFAULT_MAX_DRAWDOWN,
    drawdown_tolerance: float = DEFAULT_DRAWDOWN_TOLERANCE,
    lookback_days: int = TRADING_DAYS_PER_YEAR,
    risk_free_rate: float = 0.04,
    tickers: list[str] | None = None,
    trade_cost_bps: float | None = None,
    stress_haircut: float = 0.03,
    probability_mass: float = 0.05,
) -> dict[str, Any]:
    """Compare current, per-ticker scaled Kelly, joint Full Kelly, and joint BRB Kelly portfolios."""
    configs, fund_prices, holdings = load_analysis_universe(
        analysis_dir,
        fund_file=root_data_dir / "fund_data.json",
        holdings_file=root_data_dir / "holdings_details.json",
    )
    historical_prices = _load_json_dict(root_data_dir / "historical_prices.json")
    policy = _load_json_dict(policy_path or (analysis_dir / "risk_policy.json"))
    configs, mark_sources = _mark_universe(configs, fund_prices, holdings)
    current_weights = _compute_portfolio_weights(configs, fund_prices, holdings, False)

    selected, cagrs, max_weights, scaled_kellys, scales = _select_active_tickers(
        configs, current_weights, tickers
    )
    cluster_caps, cluster_meta = _extract_cluster_caps(policy, selected)
    if lookback_days < 0:
        raise ValueError("Invalid joint return window")
    dates, history = extract_aligned_daily_returns(historical_prices, selected, lookback_days=0)
    span = lookback_days or len(dates)
    common_dates, daily_returns = dates[-span:], history[-span:]
    if len(common_dates) < 30:
        raise ValueError(f"Only {len(common_dates)} overlapping trading days (< 30)")
    _require_current_window(common_dates, historical_prices, selected, as_of=as_of)
    means, adverse, diagnostics = _scenario_assumptions(
        configs, selected, probability_mass, stress_haircut
    )
    gross = build_recentered_gross_returns(daily_returns, means, risk_free_rate=risk_free_rate)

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

    w_scaled_k = _normalize_scaled_kelly_vector(scaled_kellys, max_weights)
    w_joint_full_cap = solve_penalized_kelly(
        gross, upper_capped, lam, 0.0, cluster_caps=cluster_caps
    )
    w_joint_brb_cap, nu_cap = solve_joint_brb_kelly(
        gross,
        upper_capped,
        max_drawdown=max_drawdown,
        drawdown_tolerance=drawdown_tolerance,
        cluster_caps=cluster_caps,
    )
    w_joint_brb_uncap, nu_uncap = solve_joint_brb_kelly(
        gross, upper_uncapped, max_drawdown=max_drawdown, drawdown_tolerance=drawdown_tolerance
    )

    cost = 10.0 if trade_cost_bps is None else trade_cost_bps
    stressed = stress_matrix(daily_returns, adverse, risk_free_rate)
    comparisons: dict[str, Any] = {}
    for label, sample in (
        ("costOnly", gross),
        ("costAndMeans", stressed[: len(gross)]),
        ("jointShock", stressed),
    ):
        weights, detail = solve_stressed_brb(
            sample,
            upper_capped,
            w_current,
            w_joint_brb_cap,
            cluster_caps,
            max_drawdown,
            drawdown_tolerance,
            cost,
        )
        comparisons[label] = {
            **detail,
            "weights": {sym: float(w) for sym, w in zip(selected, weights[:-1], strict=True)},
            "cashWeight": float(weights[-1]),
        }
    robust = comparisons.pop("jointShock")
    w_robust = np.array([*robust["weights"].values(), robust["cashWeight"]])
    allocations = {
        "jointBrbRobust": _portfolio_stats(gross, w_robust, selected, max_drawdown, daily_returns),
        "current": _portfolio_stats(gross, w_current, selected, max_drawdown, daily_returns),
        "perTickerScaledKelly": _portfolio_stats(
            gross, w_scaled_k, selected, max_drawdown, daily_returns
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
    cluster_summary = _summarize_cluster_caps(cluster_meta, allocations)
    return {
        "tickers": selected,
        "history": {
            "status": "complete",
            "asOf": as_of.isoformat() if as_of else common_dates[-1],
            "observedThrough": common_dates[-1],
            "currency": "USD",
            "benchmark": "^GSPC",
            "carried": False,
            "policySchemaVersion": policy.get("schemaVersion"),
        },
        "windowStart": common_dates[0],
        "windowEnd": common_dates[-1],
        "tradingDays": len(common_dates),
        "maxDrawdown": max_drawdown,
        "drawdownTolerance": drawdown_tolerance,
        "lambda": round(lam, 4),
        "riskFreeRate": risk_free_rate,
        "transition": (
            None
            if trade_cost_bps is None
            else _transition_cost(w_current, w_joint_brb_cap, gross, trade_cost_bps, max_drawdown)
        ),
        "markSources": {sym: mark_sources[sym] for sym in selected},
        "kellyScales": scales,
        "forecastSensitivity": _forecast_sensitivity(
            daily_returns, means, w_joint_brb_cap, risk_free_rate, max_drawdown
        ),
        "riskSensitivity": _risk_sensitivity(
            configs,
            selected,
            means,
            dates,
            history,
            daily_returns,
            w_current,
            w_joint_brb_cap,
            upper_capped,
            cluster_caps,
            risk_free_rate,
            max_drawdown,
            drawdown_tolerance,
        ),
        "annualScenarioMeans": dict(zip(selected, means, strict=True)),
        "scenarioDiagnostics": diagnostics,
        "robust": {
            **robust,
            "comparisons": comparisons,
            "costAssumed": trade_cost_bps is None,
            "adverseMeans": dict(zip(selected, adverse, strict=True)),
            "annualHaircut": stress_haircut,
            "probabilityMass": probability_mass,
            "jointCrashRows": len(stressed) - len(gross),
            "scope": "Conditional initial-wealth floor under the stated shocks. Excludes ongoing trading costs.",
        },
        "targetCagrs": {sym: round(c, 6) for sym, c in zip(selected, cagrs, strict=True)},
        "maxWeights": {sym: round(w, 6) for sym, w in zip(selected, max_weights, strict=True)},
        "clusterCaps": cluster_summary,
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
            f"n={result['tradingDays']}d, initial loss={result['maxDrawdown']:.0%}, "
            f"tol={result['drawdownTolerance']:.0%}, lam={result['lambda']:.2f})"
        ),
        f"{'Allocation':<22} {header_cols} | {'GeoCAGR':>8} {'Vol':>7} {'CVaR95':>8} {'Floor UB':>8} {'EffBets':>7}",
        "-" * (65 + 8 * (len(tickers) + 1)),
    ]
    labels = [
        ("current", "Current"),
        ("perTickerScaledKelly", "Per-Ticker Scaled"),
        ("jointFullKellyCapped", "Joint FullK (capped)"),
        ("jointBrbCapped", "Joint BRB (capped)"),
        ("jointBrbUncapped", "Joint BRB (uncapped)"),
        ("jointBrbRobust", "Stressed BRB (capped)"),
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
    lines.append(
        "Table uses annual scenario means. Floor UB bounds loss from initial wealth under the fitted distribution before costs."
    )
    sensitivity = result["riskSensitivity"]
    lines.append(sensitivity["assumption"])
    for name, row in sensitivity["cases"].items():
        if "unavailable" in row:
            lines.append(f"  {name} unavailable ({row['unavailable']})")
        else:
            lines.append(
                f"  {name} fixed bound {row['fixedBound']:.2%}, refitted bound {row['refitBound']:.2%}, cash {row['refitCash']:.2%}"
            )
    for label in ("current", "optimized"):
        observed = sensitivity["historical"][label]
        lines.append(
            f"  {label} peak loss {observed['peakToTroughLoss']:.2%}, daily CVaR95 {observed['dailyCvar95']:.2%}, all risky assets down on {observed['allRiskyDownSessions']} sessions"
        )
    robust = result["robust"]
    lines.extend(
        [
            f"Stress test moves {robust['probabilityMass']:.1%} probability to the worst state, subtracts {100*robust['annualHaircut']:g} pp annually, "
            f"and adds {robust['jointCrashRows']} joint worst days.",
            f"One-way cost {robust['costBps']:g} bp ({'illustrative' if robust['costAssumed'] else 'supplied'}). "
            f"Stressed post-cost bound at fixed weights {robust['fixedWeightsBound']:.2%}, after re-optimization {robust['transition']['initialWealthLossBound']:.2%}.",
            robust["scope"],
        ]
    )
    lines.append(
        "Kelly scales: "
        + ", ".join(f"{sym} {scale:g}" for sym, scale in result["kellyScales"].items())
    )
    lines.append(
        "Forecast haircuts (joint BRB capped, fixed weights), floor bounds: "
        + ", ".join(
            f"-{row['annualHaircut']*100:g} pp -> {row['initialWealthLossBound']:.2%}"
            for row in result["forecastSensitivity"]
        )
    )
    for case, label in (
        ("costOnly", "Cost only"),
        ("costAndMeans", "Cost, probabilities and haircut"),
    ):
        step = robust["comparisons"][case]
        lines.append(
            f"{label} | fixed {step['fixedWeightsBound']:.2%} | re-solved {step['transition']['initialWealthLossBound']:.2%} | cash {step['cashWeight']:.1%}"
        )
    transition = result.get("transition")
    if transition:
        lines.append(
            f"One-time transition to capped BRB: risky turnover {transition['tradedFraction']:.2%}, cost {transition['costFraction']:.3%}, modeled first-year net growth {transition['firstYearGeoNet']:.2%}, floor bound {transition['initialWealthLossBound']:.2%}"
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
    cluster_caps = result.get("clusterCaps") or []
    if cluster_caps:
        lines.extend(["", "Thematic Cluster Caps:"])
        for item in cluster_caps:
            members = ",".join(item["tickers"])
            lines.append(
                f"- {item['label']} ({item['id']}, cap <= {item['cap']:.0%}): "
                f"Current {item['currentWeight']:.1%} | "
                f"Joint FullK {item['jointFullKellyCappedWeight']:.1%} | "
                f"Joint BRB {item['jointBrbCappedWeight']:.1%} [{members}]"
            )
    macro_stress = result.get("macroStateStress") or []
    if macro_stress:
        lines.extend(
            [
                "",
                "Shared Macro-State Stress Test (Current vs Joint BRB Capped):",
                "Weighted state CAGRs projected at constant rates over five years. Unmatched assets retain baseline growth.",
                f"{'MacroState':<20} {'Tickers':<14} | {'Curr CAGR':>8} {'Curr 5Y':>8} {'vsBase':>8} | {'BRB CAGR':>8} {'BRB 5Y':>8} {'vsBase':>8}",
            ]
        )
        for row in macro_stress:
            c = row["current"]
            b = row["jointBrbCapped"]
            members = ",".join(row["matchedTickers"])
            lines.append(
                f"{row['macroState']:<20} {members:<14} | "
                f"{c['weightedStateCagr']:>+7.1%} {c['stressedMultiple5y']:>7.2f}x {c['changeVsBaseline5y']:>+7.1%} | "
                f"{b['weightedStateCagr']:>+7.1%} {b['stressedMultiple5y']:>7.2f}x {b['changeVsBaseline5y']:>+7.1%}"
            )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument(
        "--as-of",
        type=date.fromisoformat,
        help="Expected end date for an archived price snapshot (default: latest completed US close)",
    )
    parser.add_argument("--max-drawdown", type=float, default=DEFAULT_MAX_DRAWDOWN)
    parser.add_argument("--tolerance", type=float, default=DEFAULT_DRAWDOWN_TOLERANCE)
    parser.add_argument("--lookback-days", type=int, default=TRADING_DAYS_PER_YEAR)
    parser.add_argument(
        "--trade-cost-bps",
        type=float,
        help="One-way cost per risky dollar. Stress defaults to an illustrative 10 bp.",
    )
    parser.add_argument("--stress-haircut", type=float, default=0.03)
    parser.add_argument("--probability-mass", type=float, default=0.05)
    parser.add_argument("--rf", type=float, default=0.04)
    parser.add_argument(
        "--tickers",
        type=str,
        default=None,
        help="Comma-separated ticker list including all held symbols.",
    )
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
            as_of=args.as_of,
            max_drawdown=args.max_drawdown,
            drawdown_tolerance=args.tolerance,
            lookback_days=args.lookback_days,
            risk_free_rate=args.rf,
            tickers=tickers,
            trade_cost_bps=args.trade_cost_bps,
            stress_haircut=args.stress_haircut,
            probability_mass=args.probability_mass,
        )
    except ValueError as exc:
        if args.json:
            print(json.dumps({"status": "unavailable", "reason": str(exc)}), file=sys.stderr)
        else:
            sys.stderr.write(f"Error: {exc}\n")
        return 2
    print(json.dumps(result, indent=2) if args.json else format_portfolio_kelly_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
