"""Portfolio Risk-Redline & Pipeline Alert Evaluator (scripts/analysis/risk_alerts.py).

Evaluates deterministic risk, valuation, event, prediction, look-through sector,
thematic cluster, and liquidity guardrails, diffs against prior persisted alert
state (data/analysis/alerts.json), and renders edge-triggered Markdown outputs for
a single rolling GitHub Issue.

Privacy invariant: never emits dollar balances or share counts in alert details
or rendered Markdown (suitable for public repositories).
"""

from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import json
import math
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis import monitor_actions, monitor_reviews, monitor_warnings, research_monitor
from scripts.analysis.belief_gap import (
    _parse_single_outcome,
    _resolve_dividend_rate,
    _resolve_effective_eps,
    _to_finite,
    _to_positive_finite,
    analyze_portfolio_gaps,
    load_analysis_universe,
)
from scripts.analysis.calibration_report import compute_brier_summary, manual_forecasts
from scripts.analysis.kelly_math import _resolve_balance_adjustments
from scripts.analysis.monitor_report import (
    build_daily_snapshot,
    build_freshness_rows,
    compute_lookthrough_sectors,
    pearson_correlation,
    render_daily_snapshot_markdown,
    weekday_daily_returns,
)
from scripts.analysis.prediction_sweeper import scan_predictions
from scripts.analysis.price_shocks import compute_latest_move, load_price_series
from scripts.analysis.valuation_consensus import number
from scripts.analysis.valuation_freshness import permitted, recent
from scripts.analysis.valuation_inputs import evidence_dir, valuation_dir
from scripts.analysis.valuation_snapshot import MANIFEST

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
DEFAULT_POLICY_PATH = DEFAULT_ANALYSIS_DIR / "risk_policy.json"
DEFAULT_EVENT_FLAGS_PATH = DEFAULT_ANALYSIS_DIR / "event_flags.json"
DEFAULT_ALERTS_PATH = DEFAULT_ANALYSIS_DIR / "alerts.json"
DEFAULT_FACTORS_CSV = ROOT / ".agents" / "state" / "factors" / "factors_usa.csv"

SEVERITY_RANK: dict[str, int] = {"OPPORTUNITY": 1, "WARN": 2, "CRITICAL": 3}

DEFAULT_RISK_POLICY: dict[str, Any] = {
    "schemaVersion": "1.0.0",
    "lookthroughSectorCap": {"warn": 0.60, "critical": 0.75},
    "thematicClusters": [
        {
            "id": "ai_capex",
            "label": "AI Hyperscaler Capex",
            "tickers": ["ANET", "GOOG", "AEHR", "CBRS", "NVDA", "CLS"],
            "warn": 0.60,
            "critical": 0.75,
        }
    ],
    "positionCaps": {
        "tiers": {
            "broad_etf": 0.30,
            "core_compounder": 0.25,
            "cyclical_or_discount": 0.15,
            "probation_watchlist": 0.05,
            "retired": 0.0,
        },
        "coreMinIntactProb": 0.80,
        "discountMinIntactProb": 0.50,
        "maxSingleNameBearNavLoss": 0.10,
        "bearNavLossTolerance": 0.02,
    },
    "liquidity": {
        "participationRate": 0.10,
        "warnDays": 3.0,
        "criticalDays": 5.0,
        "minAdvUsdWarn": 5000000.0,
        "minAdvUsdCritical": 1000000.0,
    },
    "edgarOutage": {
        "consecutiveTickerWarnRuns": 2,
        "systemicErrorFractionCritical": 0.50,
    },
    "correlation": {
        "lookbackDays": 60,
        "minOverlapDays": 30,
        "excludeBroadEtfs": True,
        "broadEtfMinSectors": 3,
        "pairWarn": 0.65,
        "pairCritical": 0.80,
        "portfolioAvgWarn": 0.55,
        "portfolioAvgCritical": 0.70,
    },
    "calibration": {
        "minResolved": 10,
        "minBrierSkillScore": 0.0,
        "maxMeanBias": 0.15,
        "recommendedKellyScale": 0.35,
    },
    "portfolioDrawdown": {
        "warn": 0.20,
        "critical": 0.30,
        "seriesKey": "^LZ",
    },
    "alphaDecay": {
        "minMonths": 24,
        "warnTHac": -1.5,
        "modelName": "Buffett-6 (FKP)",
    },
}


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _to_positive_float(val: Any) -> float | None:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) and num > 0 else None


def load_risk_policy(policy_path: Path = DEFAULT_POLICY_PATH) -> dict[str, Any]:
    """Load risk_policy.json merged over Munger-calibrated defaults."""
    policy = copy.deepcopy(DEFAULT_RISK_POLICY)
    raw = _load_json_dict(policy_path)
    for key in (
        "lookthroughSectorCap",
        "liquidity",
        "edgarOutage",
        "correlation",
        "calibration",
        "portfolioDrawdown",
        "alphaDecay",
    ):
        if isinstance(raw.get(key), dict):
            policy[key].update(raw[key])
    if isinstance(raw.get("thematicClusters"), list):
        policy["thematicClusters"] = raw["thematicClusters"]
    raw_caps = raw.get("positionCaps")
    if isinstance(raw_caps, dict):
        raw_tiers = raw_caps.get("tiers")
        for cap_key, cap_val in raw_caps.items():
            if cap_key != "tiers":
                policy["positionCaps"][cap_key] = cap_val
        if isinstance(raw_tiers, dict):
            policy["positionCaps"]["tiers"].update(raw_tiers)
    return policy


def _make_alert(
    alert_id: str,
    severity: str,
    category: str,
    ticker: str | None,
    title: str,
    detail: str,
) -> dict[str, Any]:
    return {
        "id": alert_id,
        "severity": severity,
        "category": category,
        "ticker": ticker,
        "title": title,
        "detail": detail,
    }


def _classify_cap_tier(
    sym: str,
    config: dict[str, Any],
    report: dict[str, Any],
    sector_allocations: dict[str, Any],
    policy: dict[str, Any],
) -> tuple[str, float]:
    cap_policy = policy.get("positionCaps") or {}
    tiers = cap_policy.get("tiers") or {}
    if bool(report.get("gate1Broken")):
        return "retired", float(tiers.get("retired", 0.0))

    corr_policy = policy.get("correlation") or {}
    min_sectors = int(corr_policy.get("broadEtfMinSectors", 3))
    if _is_broad_etf(sym, sector_allocations, min_sectors):
        return "broad_etf", float(tiers.get("broad_etf", 0.30))

    belief_state = config.get("belief_state")
    intact = (
        _to_finite(belief_state.get("thesis_intact_probability"))
        if isinstance(belief_state, dict)
        else None
    )
    core_min = float(cap_policy.get("coreMinIntactProb", 0.80))
    disc_min = float(cap_policy.get("discountMinIntactProb", 0.50))
    if intact is not None and intact >= core_min:
        return "core_compounder", float(tiers.get("core_compounder", 0.25))
    if intact is not None and intact >= disc_min:
        return "cyclical_or_discount", float(tiers.get("cyclical_or_discount", 0.15))
    return "probation_watchlist", float(tiers.get("probation_watchlist", 0.05))


def _as_dict(val: Any) -> dict[str, Any]:
    return val if isinstance(val, dict) else {}


def _compute_bear_drawdown(config: dict[str, Any]) -> float | None:
    scenarios = config.get("scenarios")
    if not isinstance(scenarios, list):
        return None
    bear = next(
        (s for s in scenarios if isinstance(s, dict) and str(s.get("id") or "").lower() == "bear"),
        None,
    )
    if bear is None:
        return None
    market = _as_dict(config.get("market"))
    model = _as_dict(config.get("model"))
    prefs = _as_dict(model.get("preferences"))
    overrides = _as_dict(prefs.get("overrides"))

    override = overrides.get("price")
    price = _to_positive_finite(market.get("price") if override in (None, "") else override)
    eps = _resolve_effective_eps(overrides, market)
    horizon = _to_positive_finite(prefs.get("horizon", 5))
    if not price or not eps or eps <= 0 or not horizon:
        return None
    adjustments = _resolve_balance_adjustments(prefs, market, horizon)
    if adjustments is None:
        return None
    # The cap test is conditional on Bear, independent of its prior probability.
    outcome = _parse_single_outcome(
        {**bear, "prob": 1.0}, eps, price, horizon, _resolve_dividend_rate(market), 0.0, adjustments
    )
    return None if outcome is None else max(0.0, 1.0 - float(outcome["multiple"]))


def evaluate_cap_policy_alerts(
    reports: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    sector_allocations: dict[str, Any],
    policy: dict[str, Any],
) -> list[dict[str, Any]]:
    """Audit single-name maxWeight against Munger-calibrated tier and bear-loss limits."""
    cap_policy = policy.get("positionCaps") or {}
    max_nav_loss = float(cap_policy.get("maxSingleNameBearNavLoss", 0.10))
    loss_tol = float(cap_policy.get("bearNavLossTolerance", 0.02))
    alerts: list[dict[str, Any]] = []
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        if not sym:
            continue
        cfg = configs.get(sym) or {}
        raw_max = report.get("maxWeight")
        w_max = float(raw_max) if raw_max is not None else 0.0
        tier, tier_cap = _classify_cap_tier(sym, cfg, report, sector_allocations, policy)
        reasons: list[str] = []
        if w_max > tier_cap + 1e-6:
            reasons.append(f"maxWeight {w_max:.0%} > {tier} tier {tier_cap:.0%}")
        if tier not in {"retired", "broad_etf"}:
            bear_dd = _compute_bear_drawdown(cfg)
            if bear_dd is not None and bear_dd > 0.0:
                nav_hit = w_max * bear_dd
                limit = max_nav_loss + loss_tol
                if nav_hit > limit + 1e-6:
                    reasons.append(
                        f"bear NAV hit {nav_hit:.4%} ({w_max:.2%} x -{bear_dd:.4%}) "
                        f"> {limit:.4%} by {(nav_hit - limit) * 10000:.2f} bp"
                    )
                    current = _to_finite(report.get("currentWeight"))
                    if current is not None and current >= 0:
                        reasons.append(
                            f"at current weight {current:.4%}, bear NAV hit {current * bear_dd:.4%}"
                        )
        if reasons:
            alerts.append(
                _make_alert(
                    f"CAP_POLICY_DRIFT:{sym}",
                    "WARN",
                    "sizing",
                    sym,
                    f"{sym} cap {w_max:.0%} exceeds {tier} policy",
                    "; ".join(reasons),
                )
            )
    return alerts


def evaluate_macro_state_alerts(
    configs: dict[str, dict[str, Any]],
    *,
    max_prob_spread: float = 0.02,
) -> list[dict[str, Any]]:
    """Flag shared scenario macroStates whose assigned probabilities diverge across tickers."""
    state_probs: dict[str, list[tuple[str, float]]] = {}
    for sym, cfg in sorted(configs.items()):
        scenarios = cfg.get("scenarios")
        if not isinstance(scenarios, list):
            continue
        active = [
            s
            for s in scenarios
            if isinstance(s, dict)
            and not str(s.get("name") or "").strip().upper().startswith("RETIRED")
        ]
        if not active:
            continue
        per_ticker: dict[str, float] = {}
        for scen in active:
            state = str(scen.get("macroState") or "").strip()
            prob = scen.get("prob")
            if not state or not isinstance(prob, (int, float)) or isinstance(prob, bool):
                continue
            per_ticker[state] = per_ticker.get(state, 0.0) + float(prob)
        for state, prob_sum in per_ticker.items():
            state_probs.setdefault(state, []).append((sym, prob_sum))

    alerts: list[dict[str, Any]] = []
    for state, entries in sorted(state_probs.items()):
        if len(entries) < 2:
            continue
        probs = [p for _, p in entries]
        spread = max(probs) - min(probs)
        if spread > max_prob_spread + 1e-9:
            detail_bits = ", ".join(f"{sym}={p:.0%}" for sym, p in entries)
            alerts.append(
                _make_alert(
                    f"MACRO_STATE_PROB_DRIFT:{state}",
                    "WARN",
                    "macro-coherence",
                    None,
                    f"Shared macroState '{state}' probability diverges ({spread:.0%} spread)",
                    detail_bits,
                )
            )
    return alerts


def evaluate_ticker_alerts(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map per-ticker belief_gap reports to actionable CRITICAL/WARN/OPPORTUNITY alerts."""
    alerts: list[dict[str, Any]] = []
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        w_curr = float(report.get("currentWeight") or 0.0)
        broken = bool(report.get("gate1Broken"))
        valuation = report.get("valuation") or {}
        zone = str(valuation.get("zone") or "")

        if broken and w_curr > 0:
            reasons = ", ".join(report.get("gate1Reasons") or []) or "gate1 triggered"
            alerts.append(
                _make_alert(
                    f"GATE1:{sym}",
                    "CRITICAL",
                    "thesis",
                    sym,
                    f"{sym} Gate 1 THESIS BROKEN (held {w_curr:.1%})",
                    f"weight {w_curr:.1%}; reasons: {reasons}",
                )
            )
        elif not broken and zone == "OVERVALUED" and w_curr > 0:
            cagr = float(valuation.get("expectedCagr") or 0.0)
            alerts.append(
                _make_alert(
                    f"ZONE:{sym}:OVERVALUED",
                    "CRITICAL",
                    "valuation",
                    sym,
                    f"{sym} in OVERVALUED zone (held {w_curr:.1%})",
                    f"weight {w_curr:.1%}, E[CAGR] {cagr:.1%} below risk-free floor",
                )
            )
        elif not broken and zone == "DEEP_VALUE":
            cagr = float(valuation.get("expectedCagr") or 0.0)
            geo = float(valuation.get("geometricCagr") or 0.0)
            alerts.append(
                _make_alert(
                    f"ZONE:{sym}:DEEP_VALUE",
                    "OPPORTUNITY",
                    "valuation",
                    sym,
                    f"{sym} entered DEEP_VALUE zone",
                    f"weight {w_curr:.1%}, E[CAGR] {cagr:.1%}, Geo {geo:.1%}",
                )
            )

        for flag in report.get("hygieneFlags") or []:
            if flag.get("code") == "CAP_BREACH":
                sev = "CRITICAL" if zone in {"RICH", "OVERVALUED"} else "WARN"
                cap = float(report.get("maxWeight") or 0.0)
                db = float(report.get("deadband") or 0.0)
                alerts.append(
                    _make_alert(
                        f"CAP_BREACH:{sym}",
                        sev,
                        "sizing",
                        sym,
                        f"{sym} weight {w_curr:.1%} breaches cap ({zone or 'N/A'})",
                        f"weight {w_curr:.1%} exceeds cap {cap:.0%} + deadband {db:.1%} (zone: {zone or 'N/A'})",
                    )
                )
    return alerts


def evaluate_sector_and_cluster_alerts(
    reports: list[dict[str, Any]],
    policy: dict[str, Any],
    sector_allocations: dict[str, Any],
    ticker_metadata: dict[str, Any],
) -> list[dict[str, Any]]:
    """Check look-through GICS sector weights and named thematic clusters."""
    alerts: list[dict[str, Any]] = []
    sec_cap = policy.get("lookthroughSectorCap") or {}
    sec_warn = float(sec_cap.get("warn", 0.60))
    sec_crit = float(sec_cap.get("critical", 0.75))

    sector_weights = compute_lookthrough_sectors(reports, sector_allocations, ticker_metadata)
    for sector, weight in sorted(sector_weights.items()):
        if weight >= sec_crit:
            alerts.append(
                _make_alert(
                    f"SECTOR_CAP:{sector}",
                    "CRITICAL",
                    "concentration",
                    None,
                    f"Look-through {sector} exposure at {weight:.1%}",
                    f"{weight:.1%} >= critical threshold {sec_crit:.0%}",
                )
            )
        elif weight >= sec_warn:
            alerts.append(
                _make_alert(
                    f"SECTOR_CAP:{sector}",
                    "WARN",
                    "concentration",
                    None,
                    f"Look-through {sector} exposure at {weight:.1%}",
                    f"{weight:.1%} >= warn threshold {sec_warn:.0%}",
                )
            )

    weights_by_sym = {
        str(r.get("symbol") or "").upper(): float(r.get("currentWeight") or 0.0) for r in reports
    }
    for cluster in policy.get("thematicClusters") or []:
        if not isinstance(cluster, dict):
            continue
        cid = str(cluster.get("id") or "").strip()
        if not cid:
            continue
        label = str(cluster.get("label") or cid)
        members = [str(t).upper() for t in (cluster.get("tickers") or [])]
        total_w = sum(weights_by_sym.get(t, 0.0) for t in members)
        warn_t = float(cluster.get("warn", 0.60))
        crit_t = float(cluster.get("critical", 0.75))
        if total_w >= crit_t:
            alerts.append(
                _make_alert(
                    f"CLUSTER_CAP:{cid}",
                    "CRITICAL",
                    "concentration",
                    None,
                    f"Cluster '{label}' exposure at {total_w:.1%}",
                    f"{','.join(members)} total {total_w:.1%} >= critical {crit_t:.0%}",
                )
            )
        elif total_w >= warn_t:
            alerts.append(
                _make_alert(
                    f"CLUSTER_CAP:{cid}",
                    "WARN",
                    "concentration",
                    None,
                    f"Cluster '{label}' exposure at {total_w:.1%}",
                    f"{','.join(members)} total {total_w:.1%} >= warn {warn_t:.0%}",
                )
            )
    return alerts


def _is_broad_etf(symbol: str, sector_allocations: dict[str, Any], min_sectors: int) -> bool:
    etf_sectors = sector_allocations.get(symbol)
    if not isinstance(etf_sectors, dict):
        return False
    active = sum(1 for pct in etf_sectors.values() if _to_positive_float(pct) is not None)
    return active >= min_sectors


def _pair_correlation_alert(
    sym_a: str,
    sym_b: str,
    rho: float,
    n_days: int,
    pair_warn: float,
    pair_crit: float,
) -> dict[str, Any] | None:
    if rho >= pair_crit:
        sev = "CRITICAL"
        thresh = pair_crit
    elif rho >= pair_warn:
        sev = "WARN"
        thresh = pair_warn
    else:
        return None
    return _make_alert(
        f"CORR_PAIR:{sym_a}:{sym_b}",
        sev,
        "correlation",
        None,
        f"{sym_a}/{sym_b} {n_days}d return correlation at {rho:+.2f}",
        f"pairwise r={rho:+.2f} >= {thresh:.2f} over {n_days} overlapping trading days",
    )


def evaluate_correlation_alerts(
    reports: list[dict[str, Any]],
    historical_prices: dict[str, Any],
    sector_allocations: dict[str, Any],
    policy: dict[str, Any],
    as_of: datetime.date | None = None,
) -> list[dict[str, Any]]:
    """Flag crowded return correlations across held positions over the trailing window."""
    if not historical_prices:
        return []
    corr_cfg = policy.get("correlation") or {}
    lookback = int(corr_cfg.get("lookbackDays", 60))
    min_overlap = int(corr_cfg.get("minOverlapDays", 30))
    exclude_etfs = bool(corr_cfg.get("excludeBroadEtfs", True))
    min_sectors = int(corr_cfg.get("broadEtfMinSectors", 3))
    pair_warn = float(corr_cfg.get("pairWarn", 0.65))
    pair_crit = float(corr_cfg.get("pairCritical", 0.80))
    port_warn = float(corr_cfg.get("portfolioAvgWarn", 0.55))
    port_crit = float(corr_cfg.get("portfolioAvgCritical", 0.70))

    weights: dict[str, float] = {}
    series_by_sym: dict[str, dict[str, float]] = {}
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        w = float(report.get("currentWeight") or 0.0)
        if w <= 0.0 or sym not in historical_prices:
            continue
        rets = weekday_daily_returns(historical_prices.get(sym), lookback, as_of)
        if len(rets) >= min_overlap:
            weights[sym] = w
            series_by_sym[sym] = rets

    held_syms = sorted(series_by_sym)
    if len(held_syms) < 2:
        return []

    broad_flags = {sym: _is_broad_etf(sym, sector_allocations, min_sectors) for sym in held_syms}
    alerts: list[dict[str, Any]] = []
    weighted_num = 0.0
    weighted_den = 0.0

    for idx, sym_a in enumerate(held_syms):
        for sym_b in held_syms[idx + 1 :]:
            res = pearson_correlation(series_by_sym[sym_a], series_by_sym[sym_b], min_overlap)
            if res is None:
                continue
            rho, n_days = res
            pair_w = weights[sym_a] * weights[sym_b]
            weighted_num += pair_w * rho
            weighted_den += pair_w
            if exclude_etfs and (broad_flags[sym_a] or broad_flags[sym_b]):
                continue
            pair_alert = _pair_correlation_alert(sym_a, sym_b, rho, n_days, pair_warn, pair_crit)
            if pair_alert is not None:
                alerts.append(pair_alert)

    if weighted_den > 0.0:
        avg_rho = weighted_num / weighted_den
        n_assets = len(held_syms)
        div_mult = math.sqrt(n_assets / (1.0 + (n_assets - 1) * max(avg_rho, 0.0)))
        if avg_rho >= port_crit:
            alerts.append(
                _make_alert(
                    "CORR_PORTFOLIO_AVG",
                    "CRITICAL",
                    "correlation",
                    None,
                    f"Portfolio {lookback}d avg correlation at {avg_rho:+.2f}",
                    (
                        f"weighted avg pairwise r={avg_rho:+.2f} >= {port_crit:.2f} "
                        f"(Sharpe multiplier {div_mult:.2f}x across {n_assets} holdings)"
                    ),
                )
            )
        elif avg_rho >= port_warn:
            alerts.append(
                _make_alert(
                    "CORR_PORTFOLIO_AVG",
                    "WARN",
                    "correlation",
                    None,
                    f"Portfolio {lookback}d avg correlation at {avg_rho:+.2f}",
                    (
                        f"weighted avg pairwise r={avg_rho:+.2f} >= {port_warn:.2f} "
                        f"(Sharpe multiplier {div_mult:.2f}x across {n_assets} holdings)"
                    ),
                )
            )
    return alerts


def evaluate_liquidity_alerts(
    reports: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    holdings: dict[str, Any],
    policy: dict[str, Any],
) -> list[dict[str, Any]]:
    """Flag held positions that exceed days-to-liquidate or minimum ADV thresholds."""
    liq = policy.get("liquidity") or {}
    rate = float(liq.get("participationRate", 0.10))
    warn_days = float(liq.get("warnDays", 3.0))
    crit_days = float(liq.get("criticalDays", 5.0))
    min_adv_warn = float(liq.get("minAdvUsdWarn", 5_000_000.0))
    min_adv_crit = float(liq.get("minAdvUsdCritical", 1_000_000.0))

    alerts: list[dict[str, Any]] = []
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        if float(report.get("currentWeight") or 0.0) <= 0:
            continue
        price = _to_positive_float(report.get("price"))
        raw_holding = holdings.get(sym)
        holding: dict[str, Any] = raw_holding if isinstance(raw_holding, dict) else {}
        shares = _to_positive_float(holding.get("shares"))
        market = (configs.get(sym) or {}).get("market") or {}
        avg_vol = _to_positive_float(market.get("averageVolume"))
        if price is None or shares is None or avg_vol is None or rate <= 0:
            continue

        adv_usd = avg_vol * price
        days = (shares * price) / (rate * adv_usd)
        sev: str | None = None
        reasons: list[str] = []
        if days > crit_days or adv_usd < min_adv_crit:
            sev = "CRITICAL"
        elif days > warn_days or adv_usd < min_adv_warn:
            sev = "WARN"

        if sev is None:
            continue
        if days > warn_days:
            reasons.append(f"{days:.1f}d exit at {rate:.0%} ADV")
        if adv_usd < min_adv_warn:
            reasons.append("low daily dollar volume")
        alerts.append(
            _make_alert(
                f"LIQUIDITY:{sym}",
                sev,
                "liquidity",
                sym,
                f"{sym} liquidity guardrail ({days:.1f}d exit)",
                "; ".join(reasons),
            )
        )
    return alerts


def evaluate_event_and_edgar_alerts(
    event_flags_data: dict[str, Any],
    prev_consecutive_errors: dict[str, int],
    policy: dict[str, Any],
    as_of: datetime.date,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Evaluate new unreviewed filings, due review dates, and EDGAR outage telemetry."""
    alerts: list[dict[str, Any]] = []
    as_of_iso = as_of.isoformat()

    for flag in event_flags_data.get("flags") or []:
        if not isinstance(flag, dict):
            continue
        ticker = str(flag.get("ticker") or "").upper()
        kind = flag.get("kind")
        date_str = str(flag.get("date") or "")
        if kind == "filing":
            form = str(flag.get("form") or "FILING")
            url = str(flag.get("url") or "")
            # Preserve original IDs. Multiple amendments on one day need distinct slash-free keys.
            filing_key = form
            if form in ("8-K/A", "6-K/A"):
                filing_key = f"{form[:-2]}-A:{hashlib.sha256(url.encode()).hexdigest()[:16]}"
            alerts.append(
                _make_alert(
                    f"FILING:{ticker}:{date_str}:{filing_key}",
                    "WARN",
                    "event",
                    ticker,
                    f"{ticker} unreviewed {form} ({date_str})",
                    f"{form} filed {date_str}: {url}",
                )
            )
        elif kind == "review-date" and date_str and date_str <= as_of_iso:
            alerts.append(
                _make_alert(
                    f"REVIEW_DUE:{ticker}",
                    "WARN",
                    "event",
                    ticker,
                    f"{ticker} journal review_date due ({date_str})",
                    f"decision_journal review_date {date_str} is on or before {as_of_iso}",
                )
            )

    edgar_cfg = policy.get("edgarOutage") or {}
    warn_runs = int(edgar_cfg.get("consecutiveTickerWarnRuns", 2))
    crit_frac = float(edgar_cfg.get("systemicErrorFractionCritical", 0.50))

    skipped_reason = event_flags_data.get("edgarSkippedReason")
    if isinstance(skipped_reason, str) and skipped_reason.strip():
        alerts.append(
            _make_alert(
                "EDGAR_SKIPPED",
                "WARN",
                "pipeline",
                None,
                "EDGAR filing scan skipped",
                skipped_reason.strip(),
            )
        )
        return alerts, dict(prev_consecutive_errors)

    raw_errors = event_flags_data.get("errors") or []
    error_by_ticker = {
        str(e.get("ticker") or "").upper(): str(e.get("error") or "unknown")
        for e in raw_errors
        if isinstance(e, dict) and e.get("ticker")
    }
    next_errors: dict[str, int] = {
        sym: int(prev_consecutive_errors.get(sym, 0)) + 1 for sym in sorted(error_by_ticker)
    }

    checked_count = int(event_flags_data.get("edgarCheckedCount") or 0)
    if checked_count > 0 and len(error_by_ticker) / checked_count >= crit_frac:
        tickers_str = ", ".join(sorted(error_by_ticker))
        alerts.append(
            _make_alert(
                "EDGAR_OUTAGE:SYSTEMIC",
                "CRITICAL",
                "pipeline",
                None,
                f"Systemic EDGAR outage ({len(error_by_ticker)}/{checked_count} tickers)",
                f"failed tickers: {tickers_str}",
            )
        )
    else:
        for sym, count in sorted(next_errors.items()):
            if count >= warn_runs:
                alerts.append(
                    _make_alert(
                        f"EDGAR_OUTAGE:{sym}",
                        "WARN",
                        "pipeline",
                        sym,
                        f"{sym} EDGAR scan failed {count} consecutive runs",
                        error_by_ticker[sym],
                    )
                )

    return alerts, next_errors


def evaluate_prediction_alerts(stale_predictions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert overdue unresolved predictions into WARN alerts."""
    alerts: list[dict[str, Any]] = []
    for pred in stale_predictions:
        pid = str(pred.get("id") or "unknown")
        sym = str(pred.get("ticker") or "").upper() or None
        claim = str(pred.get("claim") or "").strip()
        terms = monitor_actions.token(
            json.dumps([claim, pred.get("target_date"), pred.get("probability")])
        )
        if len(claim) > 120:
            claim = claim[:117] + "..."
        days_over = int(pred.get("days_overdue") or 0)
        target_date = str(pred.get("target_date") or "")
        alert = _make_alert(
            f"PRED_OVERDUE:{pid}",
            "WARN",
            "calibration",
            sym,
            f"{sym or ''} prediction {pid} overdue ({days_over}d)".strip(),
            f"due {target_date} ({days_over}d overdue): {claim}",
        )
        alert["predictionDigest"] = terms
        alerts.append(alert)
    return alerts


def _evaluate_calibration_scope(
    scope: str,
    predictions: list[Any],
    *,
    as_of: datetime.date | None = None,
    min_resolved: int,
    min_bss: float,
    max_bias: float,
    rec_kelly_scale: float,
) -> dict[str, Any] | None:
    summary = compute_brier_summary(predictions, low_n_threshold=min_resolved, as_of=as_of)
    count = int(summary["independentGroups"])
    bss = summary.get("brierSkillScore")
    bias = summary.get("meanBias")
    brier = summary.get("brierScore")
    if count < min_resolved or bss is None or bias is None or brier is None:
        return None
    reasons: list[str] = []
    if float(bss) < min_bss:
        reasons.append(f"BSS {float(bss):+.3f} < {min_bss:+.3f}")
    if float(bias) > max_bias:
        reasons.append(f"bias {float(bias):+.1%} > {max_bias:+.1%}")
    if not reasons:
        return None
    ticker = None if scope == "PORTFOLIO" else scope
    return _make_alert(
        f"CALIBRATION_ROT:{scope}",
        "WARN",
        "calibration",
        ticker,
        f"{scope} calibration rot ({'; '.join(reasons)})",
        (
            f"n={count} groups, Brier={float(brier):.4f}, BSS={float(bss):+.3f}, "
            f"meanBias={float(bias):+.1%}; tighten kellyScale to {rec_kelly_scale:.2f} until recovered"
        ),
    )


def evaluate_calibration_alerts(
    configs: dict[str, dict[str, Any]],
    policy: dict[str, Any],
    as_of: datetime.date | None = None,
) -> list[dict[str, Any]]:
    """Emit CALIBRATION_ROT alerts when resolved Brier skill or bias degrades past thresholds."""
    cal_cfg = policy.get("calibration") or {}
    min_resolved = int(cal_cfg.get("minResolved", 10))
    min_bss = float(cal_cfg.get("minBrierSkillScore", 0.0))
    max_bias = float(cal_cfg.get("maxMeanBias", 0.15))
    rec_scale = float(cal_cfg.get("recommendedKellyScale", 0.35))

    alerts: list[dict[str, Any]] = []
    all_preds: list[Any] = []
    for sym in sorted(configs):
        cfg = configs[sym]
        if not isinstance(cfg, dict):
            continue
        preds = manual_forecasts(cfg, sym)
        all_preds.extend(preds)
        alert = _evaluate_calibration_scope(
            sym,
            preds,
            min_resolved=min_resolved,
            min_bss=min_bss,
            max_bias=max_bias,
            rec_kelly_scale=rec_scale,
            as_of=as_of,
        )
        if alert is not None:
            alerts.append(alert)

    port_alert = _evaluate_calibration_scope(
        "PORTFOLIO",
        all_preds,
        min_resolved=min_resolved,
        min_bss=min_bss,
        max_bias=max_bias,
        rec_kelly_scale=rec_scale,
        as_of=as_of,
    )
    if port_alert is not None:
        alerts.append(port_alert)
    return alerts


def _wealth_levels(points: list[Any], as_of: datetime.date | None) -> list[Decimal]:
    """Dated observations must be unique. Undated sequences retain their order."""
    dated = as_of is not None or any(isinstance(p, dict) and "date" in p for p in points)
    levels: dict[int, Decimal] = {}
    for index, point in enumerate(points):
        if not isinstance(point, dict):
            raise ValueError("Invalid portfolio wealth observation")
        if dated:
            try:
                day = datetime.date.fromisoformat(point.get("date", ""))
            except (TypeError, ValueError):
                raise ValueError("Invalid portfolio wealth date") from None
            if as_of and day > as_of:
                continue
            index = day.toordinal()
            if index in levels:
                raise ValueError("Duplicate portfolio wealth date")
        value = _to_finite(point.get("value"))
        if value is None or value < 0:
            raise ValueError("Invalid portfolio wealth level")
        levels[index] = Decimal(str(value))
    return [levels[key] for key in sorted(levels)]


def evaluate_portfolio_drawdown_alerts(
    performance_series: dict[str, Any],
    policy: dict[str, Any],
    as_of: datetime.date | None = None,
) -> list[dict[str, Any]]:
    """Emit portfolio peak-to-trough drawdown review alerts (freeze adds & audit, never auto-sell)."""
    dd_cfg = policy.get("portfolioDrawdown") or {}
    warn = _to_finite(dd_cfg.get("warn", 0.20))
    critical = _to_finite(dd_cfg.get("critical", 0.30))
    if warn is None or critical is None or not 0 < warn <= critical <= 1:
        raise ValueError("Invalid portfolio drawdown thresholds")
    warn_dd, crit_dd = Decimal(str(warn)), Decimal(str(critical))
    series_key = str(dd_cfg.get("seriesKey") or "^LZ")

    raw_points = performance_series.get(series_key, [])
    if not isinstance(raw_points, list):
        raise ValueError("Invalid portfolio wealth series")

    values = _wealth_levels(raw_points, as_of)
    if len(values) < 2:
        return []

    peak = max(values)
    if peak == 0:
        raise ValueError("Portfolio wealth has no positive peak")
    drawdown = (peak - values[-1]) / peak
    if drawdown < warn_dd:
        return []

    sev = "CRITICAL" if drawdown >= crit_dd else "WARN"
    thresh = crit_dd if sev == "CRITICAL" else warn_dd
    return [
        _make_alert(
            "PORTFOLIO_DRAWDOWN",
            sev,
            "drawdown",
            None,
            f"Portfolio drawdown {drawdown:.1%} from peak ({series_key})",
            (
                f"drawdown {drawdown:.1%} >= {thresh:.0%} threshold; "
                "freeze new adds & run full portfolio audit (no mechanical liquidation)"
            ),
        )
    ]


def evaluate_alpha_decay_alerts(
    perf_path: Path,
    factors_csv: Path,
    policy: dict[str, Any],
    as_of: datetime.date | None = None,
) -> list[dict[str, Any]]:
    """Emit offline FKP Newey-West alpha-decay review alert when factor cache exists."""
    if not factors_csv.is_file() or not perf_path.is_file():
        return []
    try:
        from numpy.linalg import LinAlgError

        from scripts.analysis.factor_attribution import (
            analyze_portfolio_factors,
            load_or_fetch_factors,
            load_portfolio_monthly_returns,
        )
    except ImportError:
        return []

    decay_cfg = policy.get("alphaDecay") or {}
    min_months = int(decay_cfg.get("minMonths", 24))
    warn_t_hac = float(decay_cfg.get("warnTHac", -1.5))
    model_name = str(decay_cfg.get("modelName") or "Buffett-6 (FKP)")
    series_key = str((policy.get("portfolioDrawdown") or {}).get("seriesKey") or "^LZ")

    try:
        port_monthly = load_portfolio_monthly_returns(perf_path, series_key=series_key, as_of=as_of)
        factors_df = load_or_fetch_factors(
            cache_dir=factors_csv.parent, offline=True, factors_csv=factors_csv
        )
        report = analyze_portfolio_factors(
            port_monthly, factors_df, series_key=series_key, region="USA"
        )
    except (FileNotFoundError, KeyError, ValueError, ArithmeticError, LinAlgError):
        return []

    model_res = (report.get("models") or {}).get(model_name)
    if not isinstance(model_res, dict):
        return []
    n_months = int(model_res.get("n_months") or 0)
    alpha_ann = model_res.get("alpha_annual")
    t_hac = model_res.get("alpha_t_hac")
    if (
        n_months < min_months
        or not isinstance(alpha_ann, (int, float))
        or not isinstance(t_hac, (int, float))
    ):
        return []

    if float(alpha_ann) < 0.0 and float(t_hac) <= warn_t_hac:
        return [
            _make_alert(
                "ALPHA_DECAY:PORTFOLIO",
                "WARN",
                "attribution",
                None,
                f"Negative {model_name} alpha {float(alpha_ann):+.2%}/yr (t_HAC={float(t_hac):+.2f})",
                (
                    f"N={n_months}m, alpha={float(alpha_ann):+.2%}/yr, "
                    f"t_HAC={float(t_hac):+.2f} <= {warn_t_hac:+.2f}; "
                    "freeze new adds & run full portfolio audit"
                ),
            )
        ]
    return []


def evaluate_price_shock_alerts(
    reports: list[dict[str, Any]],
    analysis_dir: Path,
    as_of: datetime.date,
    *,
    max_age_days: int = 7,
) -> list[dict[str, Any]]:
    """Emit WARN alerts for recent 2-sigma+ single-period price moves."""
    alerts: list[dict[str, Any]] = []
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        if not sym:
            continue
        hist_path = analysis_dir / f"{sym}.history.json"
        if not hist_path.is_file():
            continue
        try:
            _s, series = load_price_series(hist_path)
            move = compute_latest_move([p for p in series if p[0] <= as_of.isoformat()])
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(move, dict) or not move.get("isShock"):
            continue
        try:
            move_dt = datetime.date.fromisoformat(str(move.get("date") or "")[:10])
        except ValueError:
            continue
        age = (as_of - move_dt).days
        if age < 0 or age > max_age_days:
            continue
        pct = float(move.get("pctChange") or 0.0)
        z_val = float(move.get("zScore") or 0.0)
        alerts.append(
            _make_alert(
                f"PRICE_SHOCK:{sym}",
                "WARN",
                "market",
                sym,
                f"{sym} 2σ+ move ({pct:+.1f}%, {z_val:+.1f}σ)",
                f"{move.get('prevDate')} -> {move.get('date')}: {pct:+.2f}% (z={z_val:+.2f}); check thesis vs noise",
            )
        )
    return alerts


def _parameter_observed(auto: dict[str, Any], key: str) -> bool:
    scenario, _, field = key.partition(".")
    if scenario not in ("base", "bull", "bear") or field not in (
        "epsCagr",
        "nearTermCagr",
        "exitPe",
    ):
        return False
    group = "valuation" if field == "exitPe" else "growth"
    estimate = _as_dict(_as_dict(auto.get(group)).get(key)).get("estimate")
    return number(estimate) and (field != "exitPe" or _to_positive_finite(estimate) is not None)


def _has_reference(auto: dict[str, Any], key: str) -> bool:
    """Check the source used by auto_references, excluding fallback curve values."""

    def measured(source: str, *fields: str) -> bool:
        row = _as_dict(auto.get(source))
        return source not in auto["alerts"] and all(number(row.get(k)) for k in fields)

    if "." in key:
        return _parameter_observed(auto, key)
    if key == "evidence":
        return any(
            _parameter_observed(auto, k)
            for group in ("growth", "valuation")
            for k in _as_dict(auto.get(group))
        )
    if key in ("peers", "beta", "spread"):
        betas = _as_dict(auto.get("peers")).get("betas")
        peers = (
            "peers" not in auto["alerts"]
            and isinstance(betas, list)
            and len(betas) == 4
            and all(number(b) for b in betas)
        )
        return peers and (
            key != "spread"
            or measured("annual", "rf", "erp")
            and measured("curve", "rf", "erp", "beta")
        )
    if key in ("rfWindow", "erpWindow"):
        field = key.removesuffix("Window")
        return measured("annual", field, field + "10")
    if key in ("annual", "rf", "erp"):
        return measured("annual", "rf", "erp")
    if key in ("monthly", "startErp"):
        return measured("monthly", "startErp")
    return key in ("regression", "startBeta") and measured("regression", "startBeta")


def reference_status(config: dict[str, Any], day: str, key: str) -> str:
    """Distinguish a measured gap from a missing observation at the report date."""
    snapshot = _as_dict(_as_dict(config.get("derived")).get("rateSensitivity"))
    auto = _as_dict(snapshot.get("auto"))
    if (
        snapshot.get("asOf") != day
        or snapshot.get("error")
        or not isinstance(auto.get("alerts"), dict)
    ):
        return "unavailable"
    if key in ("odds", "cases"):
        status = _as_dict(auto.get("probabilities")).get("status")
        return str(status) if status in ("adopted", "baseline") else "unavailable"
    if (
        key == "basis"
        and config.get("symbol") == "VT"
        and auto.get("fundBasis") == "paired sponsor inputs"
    ):
        return "paired sponsor inputs"
    if key not in ("growth", "basis"):
        return "observed" if _has_reference(auto, key) else "unavailable"
    status = _as_dict(auto.get("consensus")).get("status")
    if status in (
        "adopted",
        "inconsistent growth",
        "thin or dispersed consensus",
        "matched fiscal anchor",
    ):
        return str(status)
    return "unavailable"


def pending_references(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    today: datetime.date,
) -> list[dict[str, Any]]:
    """Keep an unresolved reference visible without repeating stale estimates."""
    present = {a["id"] for a in current}
    pending = []
    for prior in previous:
        aid = str(prior.get("id") or "")
        family, _, suffix = aid.partition(":")
        sym, _, key = suffix.partition(":")
        if family != "REFERENCE" or aid in present or not key or sym not in configs:
            continue
        if reference_status(configs[sym], today.isoformat(), key) == "unavailable":
            pending.append(
                _make_alert(
                    aid,
                    "WARN",
                    "valuation",
                    sym,
                    f"{sym} automatic valuation · {key}",
                    "Awaiting a comparable observation. Previous gap remains unverified.",
                )
            )
    return pending


def evaluate_reference_alerts(
    configs: dict[str, dict[str, Any]], today: datetime.date
) -> list[dict[str, Any]]:
    """Route current reference drift through the rolling monitor."""
    alerts = []
    for symbol, config in configs.items():
        snapshot = (config.get("derived") or {}).get("rateSensitivity") or {}
        if snapshot.get("asOf") != today.isoformat() or snapshot.get("error"):
            continue
        for key, detail in snapshot.get("auto", {}).get("alerts", {}).items():
            alerts.append(
                _make_alert(
                    f"REFERENCE:{symbol}:{key}",
                    "WARN",
                    "valuation",
                    symbol,
                    f"{symbol} automatic valuation · {key}",
                    detail,
                )
            )
    return alerts


def evaluate_insider_alerts(configs: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Emit OPPORTUNITY alerts when Form 4 open-market cluster buying is detected."""
    alerts: list[dict[str, Any]] = []
    for sym in sorted(configs):
        cfg = configs[sym]
        if not isinstance(cfg, dict):
            continue
        market = cfg.get("market")
        if not isinstance(market, dict):
            continue
        insider = market.get("insiderActivity")
        if not isinstance(insider, dict) or not insider.get("clusterBuySignal"):
            continue
        cluster_buys = int(insider.get("clusterBuys90d") or 0)
        buys_90d = int(insider.get("buys90d") or 0)
        sells_90d = int(insider.get("sells90d") or 0)
        as_of_str = str(insider.get("asOf") or "n/a")
        alerts.append(
            _make_alert(
                f"INSIDER_CLUSTER:{sym}",
                "OPPORTUNITY",
                "insider",
                sym,
                f"{sym} Form 4 cluster buy ({cluster_buys} insiders / 90d)",
                f"buys90d={buys_90d}, sells90d={sells_90d} (asOf {as_of_str})",
            )
        )
    return alerts


def evaluate_freshness_alerts(freshness_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Emit WARN alerts when any pipeline dataset exceeds its freshness SLA."""
    alerts: list[dict[str, Any]] = []
    for row in freshness_rows:
        if not row.get("stale"):
            continue
        src = str(row.get("source") or "UNKNOWN")
        alerts.append(
            _make_alert(
                f"DATA_STALE:{src.upper()}",
                "WARN",
                "pipeline",
                None,
                f"{src} data stale ({row.get('ageDays')}d > {row.get('slaDays')}d SLA)",
                f"latest={row.get('latest')} (SLA {row.get('slaDays')}d)",
            )
        )
    return alerts


def sort_alerts(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort alerts by descending severity rank, then ascending alert ID."""
    return sorted(alerts, key=lambda a: (-SEVERITY_RANK.get(a["severity"], 0), a["id"]))


def diff_alerts(
    prev_alerts: list[dict[str, Any]],
    current_alerts: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Compute edge-triggered transitions between prior and current alert snapshots."""
    prev_map = {
        str(a["id"]): a for a in prev_alerts if isinstance(a, dict) and a.get("id") is not None
    }
    curr_map = {str(a["id"]): a for a in current_alerts}

    new: list[dict[str, Any]] = []
    escalated: list[dict[str, Any]] = []
    unchanged: list[dict[str, Any]] = []
    resolved: list[dict[str, Any]] = []

    for alert in sort_alerts(current_alerts):
        aid = alert["id"]
        prev = prev_map.get(aid)
        if prev is None:
            new.append(alert)
        elif SEVERITY_RANK.get(alert["severity"], 0) > SEVERITY_RANK.get(
            str(prev.get("severity") or ""), 0
        ):
            escalated.append(alert)
        else:
            unchanged.append(alert)

    for aid, prev in sorted(prev_map.items()):
        if aid not in curr_map:
            resolved.append(prev)

    return {"new": new, "escalated": escalated, "unchanged": unchanged, "resolved": resolved}


def alerts_body_changed(
    prev_alerts: list[dict[str, Any]],
    current_alerts: list[dict[str, Any]],
) -> bool:
    """Return True if the active alert content changed vs. the previous snapshot."""

    def _key(items: list[dict[str, Any]]) -> list[tuple[str, str, str, str]]:
        return sorted(
            (
                str(a.get("id") or ""),
                str(a.get("severity") or ""),
                str(a.get("title") or ""),
                str(a.get("detail") or ""),
            )
            for a in items
            if isinstance(a, dict)
        )

    return _key(prev_alerts) != _key(current_alerts)


def _alert_tables(
    groups: list[list[dict[str, Any]]], reviews: dict[str, Any], today: datetime.date
) -> list[str]:
    header = [
        "",
        "| Severity | Handling | ID | Summary | Detail | Investigation · Last check · Blocker · Next review (UTC) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    priority: list[str] = []
    research: list[str] = []
    for group in groups:
        a = group[0]
        route = monitor_warnings.route(a)
        handling = f"`{route}`" if route else "—"
        ids = "<br>".join(f"`{item['id']}`" for item in group)
        detail = a["detail"].replace("|", "\\|")
        title = a["title"].replace("|", "\\|")
        progress = (
            "<br>".join(monitor_reviews.progress(item, reviews, today) for item in group)
            if route
            else "—"
        )
        target = (
            priority
            if a["severity"] == "CRITICAL" or route in {"OWNER_DECISION", "AUTO_FIX"}
            else research
        )
        target.append(
            f"| `{a['severity']}` | {handling} | {ids} | {title} | {detail} | {progress} |"
        )
    lines = [*header, *priority] if priority else []
    if research:
        lines.extend(
            [
                "",
                f"<details><summary>Research, monitoring and opportunities · {len(research)} rows</summary>",
                *header,
                *research,
                "",
                "</details>",
            ]
        )
    return lines


def render_issue_body(
    alerts: list[dict[str, Any]],
    as_of: str,
    *,
    snapshot: dict[str, Any] | None = None,
    reviews: dict[str, Any] | None = None,
    actions: list[str] | None = None,
) -> str:
    """Render the rolling GitHub Issue body (never includes dollar balances)."""
    ordered = sort_alerts(alerts)
    today = datetime.date.fromisoformat(as_of)
    reviews = reviews or {}
    lines: list[str] = [f"# Portfolio & Pipeline Monitor (`{as_of}`)", ""]

    if not ordered:
        lines.append("All clear — 0 active portfolio or pipeline alerts.")
    else:
        counts = {
            sev: sum(1 for a in ordered if a["severity"] == sev)
            for sev in ("CRITICAL", "OPPORTUNITY", "WARN")
        }
        groups = monitor_warnings.groups(ordered)
        rows = counts["WARN"] - (len(ordered) - len(groups))
        lines.append(
            f"**Active alerts:** {len(ordered)} "
            f"(CRITICAL: {counts['CRITICAL']}, OPPORTUNITY: {counts['OPPORTUNITY']}, WARN: {counts['WARN']})"
        )
        if counts["WARN"]:
            lines.extend(
                [
                    "",
                    f"**{counts['WARN']} warning{'s' if counts['WARN'] != 1 else ''} in {rows} review row{'s' if rows != 1 else ''}**",
                    "Grouped IDs share a diagnostic. Progress follows ID order. `AUTO_FIX` requires a tested repair before review.",
                ]
            )
        lines.extend(_alert_tables(groups, reviews, today))

    verified = monitor_reviews.verified(reviews, {a["id"] for a in ordered}, today)
    if verified:
        lines.extend(["", "### Verified fixes in the last 7 days", "", *verified])

    if actions:
        lines.extend(["", *actions])

    if snapshot is not None:
        snapshot_md = render_daily_snapshot_markdown(snapshot)
        if snapshot_md:
            lines.extend(
                [
                    "",
                    "---",
                    "",
                    "<details><summary>Portfolio performance, catalysts and pipeline health</summary>",
                    "",
                    snapshot_md,
                    "",
                    "</details>",
                ]
            )

    if ordered or snapshot is not None:
        lines.extend(
            [
                "",
                "---",
                "Inspect diagnostics locally via `make belief-gap` or `/thesis-update <TICKER> gap`.",
            ]
        )
    body = "\n".join(lines) + "\n"
    if actions and len(body) > 64000:
        reduced = monitor_actions.compact(actions)
        return body.replace("\n".join(actions), "\n".join(reduced), 1)
    return body


def render_transition_comment(diff: dict[str, list[dict[str, Any]]], as_of: str) -> str:
    """Report every transition, including a check that only clears alerts."""
    if not (diff["new"] or diff["escalated"] or diff["resolved"]):
        return ""
    lines = [f"### Monitor Transition (`{as_of}`)", ""]
    if diff["new"]:
        lines.append("**New alerts:**")
        for a in diff["new"]:
            lines.append(f"- `{a['severity']}` `{a['id']}` — {a['title']} ({a['detail']})")
        lines.append("")
    if diff["escalated"]:
        lines.append("**Escalated alerts:**")
        for a in diff["escalated"]:
            lines.append(f"- `{a['severity']}` `{a['id']}` — {a['title']} ({a['detail']})")
        lines.append("")
    if diff["resolved"]:
        resolved_ids = ", ".join(f"`{a['id']}`" for a in diff["resolved"])
        lines.append(f"**Resolved since last check:** {resolved_ids}")
        lines.append("")
    return "\n".join(lines)


def render_weekly_digest(alerts: list[dict[str, Any]], as_of: str) -> str:
    """Render the Monday digest for open CRITICAL alerts and overdue predictions."""
    digest_items = [
        a
        for a in sort_alerts(alerts)
        if a["severity"] == "CRITICAL" or str(a["id"]).startswith("PRED_OVERDUE:")
    ]
    if not digest_items:
        return ""
    lines = [f"### Weekly Monitor Digest (`{as_of}`)", ""]
    for a in digest_items:
        lines.append(f"- `{a['severity']}` `{a['id']}` — {a['title']} ({a['detail']})")
    lines.append("")
    return "\n".join(lines)


def valuation_digest(
    configs: dict[str, Any], marks: dict[str, Any], holdings: dict[str, Any]
) -> str:
    raw = json.dumps([configs, marks, holdings], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def review_alerts(configs: dict[str, Any], policy: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    cluster = next(
        (
            set(c["tickers"])
            for c in policy.get("thematicClusters", [])
            if c.get("id") == "ai_capex"
        ),
        set(),
    )
    for sym, cfg in sorted(configs.items()):
        state = cfg.get("refresh")
        if not state:
            continue
        issues = list(state["issues"])
        active = any(
            str(s.get("macroState", "")).startswith("ai_capex_")
            and not str(s.get("name", "")).upper().startswith("RETIRED")
            for s in cfg.get("scenarios", [])
        )
        if active != (sym in cluster):
            issues.append("confirm thematic cluster membership")
        if not permitted(cfg, "valuation"):
            issues.append("valuation unavailable")
        elif not permitted(cfg, "sizing"):
            issues.append("sizing unavailable")
        if issues:
            rows.append(
                _make_alert(
                    f"INPUT_REVIEW:{sym}",
                    "WARN",
                    "valuation",
                    sym,
                    f"{sym} valuation input review",
                    " · ".join(dict.fromkeys(issues)),
                )
            )
    return rows


def dependency_digest(analysis: Path, root: Path, policy: Path, events: Path, factors: Path) -> str:
    paths = [
        policy,
        events,
        factors,
        analysis.parent.parent / monitor_actions.LEDGER,
        root / "fund_sector_allocations.json",
        root / "ticker_metadata.json",
        root / "historical_prices.json",
        root / "output/performance_series.json",
        root / "fx_data.json",
        analysis / "screener_public.json",
        analysis / "index.json",
        analysis / "watchlist.json",
    ]
    if (analysis / MANIFEST).is_file():
        paths.append(analysis / MANIFEST)
    paths.extend(sorted(analysis.glob("*.history.json")))
    paths.extend(sorted(evidence_dir(analysis).glob("*.jsonl")))
    paths.extend(sorted(valuation_dir(analysis).glob("events/*.json")))
    paths.extend(sorted(analysis.glob("events/*.json")))
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        digest.update(hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"missing")
    return digest.hexdigest()


def _filter_stale_opportunities(
    alerts: list[dict[str, Any]], configs: dict[str, Any], today: datetime.date
) -> list[dict[str, Any]]:
    stale = set()
    for symbol, cfg in configs.items():
        stamp = (cfg.get("market") or {}).get("marketDataUpdatedAt")
        try:
            age = (
                today - datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).date()
            ).days
        except ValueError:
            age = -1
        if not 0 <= age <= 7 or (cfg.get("refresh") or {}).get("marketRefreshFailed"):
            stale.add(symbol)

    def eligible(a: dict[str, Any]) -> bool:
        sym = a.get("ticker", "")
        if a["severity"] != "OPPORTUNITY":
            return True
        cfg = configs.get(sym, {})
        if a.get("category") == "insider":
            info = cfg.get("market", {}).get("insiderActivity", {})
            return (
                sym not in stale
                and recent(info.get("asOf"), today, 2)
                and info.get("complete") is True
            )
        return sym not in stale and permitted(cfg, "sizing")

    result = [a for a in alerts if eligible(a)]
    for sym in sorted(stale):
        result.append(
            _make_alert(
                f"STALE_MARK:{sym}",
                "WARN",
                "valuation",
                sym,
                f"{sym} needs fresh market data",
                "New opportunities suppressed until the market snapshot is current.",
            )
        )
    return result


def evaluate_all_alerts(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    policy_path: Path = DEFAULT_POLICY_PATH,
    event_flags_path: Path = DEFAULT_EVENT_FLAGS_PATH,
    alerts_path: Path = DEFAULT_ALERTS_PATH,
    factors_csv: Path = DEFAULT_FACTORS_CSV,
    as_of: datetime.date | None = None,
    snapshot_only: bool = False,
) -> dict[str, Any]:
    """Evaluate all P1 rules and diff against the previous alerts.json state."""
    today = as_of or datetime.datetime.now(datetime.timezone.utc).date()
    dependencies = dependency_digest(
        analysis_dir, root_data_dir, policy_path, event_flags_path, factors_csv
    )
    policy = load_risk_policy(policy_path)

    fund_file = root_data_dir / "fund_data.json"
    holdings_file = root_data_dir / "holdings_details.json"
    configs, _fund_prices, holdings = load_analysis_universe(
        analysis_dir, fund_file=fund_file, holdings_file=holdings_file
    )
    reports = analyze_portfolio_gaps(
        analysis_dir,
        snapshot_only=snapshot_only,
        as_of=today,
        fund_file=fund_file,
        holdings_file=holdings_file,
    )

    sector_allocations = _load_json_dict(root_data_dir / "fund_sector_allocations.json")
    ticker_metadata = _load_json_dict(root_data_dir / "ticker_metadata.json")
    historical_prices = _load_json_dict(root_data_dir / "historical_prices.json")
    perf_path = root_data_dir / "output" / "performance_series.json"
    performance_series = _load_json_dict(perf_path)
    event_flags_data = _load_json_dict(event_flags_path)
    prev_state = _load_json_dict(alerts_path)
    raw_prev_alerts = prev_state.get("alerts")
    prev_alerts: list[dict[str, Any]] = (
        [a for a in raw_prev_alerts if isinstance(a, dict)]
        if isinstance(raw_prev_alerts, list)
        else []
    )
    raw_prev_err = prev_state.get("consecutiveEdgarErrors")
    prev_consecutive_errors = (
        {str(k).upper(): int(v) for k, v in raw_prev_err.items()}
        if isinstance(raw_prev_err, dict)
        else {}
    )

    stale_predictions, upcoming_predictions = scan_predictions(
        data_dir=analysis_dir, as_of=today, warn_days=14
    )
    event_alerts, next_edgar_errors = evaluate_event_and_edgar_alerts(
        event_flags_data, prev_consecutive_errors, policy, today
    )
    freshness_rows = build_freshness_rows(root_data_dir, analysis_dir, today)

    current_alerts = sort_alerts(
        [
            *evaluate_ticker_alerts(reports),
            *evaluate_macro_state_alerts(configs),
            *evaluate_cap_policy_alerts(reports, configs, sector_allocations, policy),
            *evaluate_sector_and_cluster_alerts(
                reports, policy, sector_allocations, ticker_metadata
            ),
            *evaluate_correlation_alerts(
                reports, historical_prices, sector_allocations, policy, today
            ),
            *evaluate_liquidity_alerts(reports, configs, holdings, policy),
            *evaluate_price_shock_alerts(reports, analysis_dir, today),
            *evaluate_insider_alerts(configs),
            *evaluate_reference_alerts(configs, today),
            *review_alerts(configs, policy),
            *research_monitor.alerts(configs, analysis_dir, today, prev_alerts),
            *event_alerts,
            *evaluate_prediction_alerts(stale_predictions),
            *evaluate_calibration_alerts(configs, policy, today),
            *evaluate_portfolio_drawdown_alerts(performance_series, policy, today),
            *evaluate_alpha_decay_alerts(perf_path, factors_csv, policy, today),
            *evaluate_freshness_alerts(freshness_rows),
        ]
    )

    current_alerts.extend(pending_references(prev_alerts, current_alerts, configs, today))
    current_alerts = sort_alerts(_filter_stale_opportunities(current_alerts, configs, today))
    marks = {} if snapshot_only else _fund_prices
    fingerprint = valuation_digest(configs, marks, holdings)
    check, latest, positions = load_analysis_universe(
        analysis_dir, fund_file=fund_file, holdings_file=holdings_file
    )
    if valuation_digest(check, {} if snapshot_only else latest, positions) != fingerprint:
        raise ValueError("Valuation inputs changed during alert calculation")
    snapshot = build_daily_snapshot(
        reports=reports,
        configs=configs,
        policy=policy,
        sector_allocations=sector_allocations,
        ticker_metadata=ticker_metadata,
        historical_prices=historical_prices,
        performance_series=performance_series,
        event_flags_data=event_flags_data,
        upcoming_predictions=upcoming_predictions,
        stale_predictions=stale_predictions,
        analysis_dir=analysis_dir,
        root_data_dir=root_data_dir,
        as_of=today,
    )

    if dependencies != dependency_digest(
        analysis_dir, root_data_dir, policy_path, event_flags_path, factors_csv
    ):
        raise ValueError("Dependencies changed during alert calculation")
    diff = diff_alerts(prev_alerts, current_alerts)
    as_of_str = today.isoformat()
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    transitions = [*diff["new"], *diff["escalated"]]
    reviews = monitor_reviews.load(valuation_dir(analysis_dir))
    active = {a["id"] for a in current_alerts}
    watch = monitor_actions.watch_signals(
        analysis_dir.parent.parent / monitor_actions.LEDGER,
        prev_state.get("actionWatch", {}),
        current_alerts,
        event_flags_data,
        today,
        expected=len(set(configs) - {"VT"}),
    )
    queue, marker, actions = monitor_actions.progress(
        analysis_dir.parent.parent / monitor_actions.LEDGER,
        prev_state.get("pendingActions", []),
        transitions,
        stamp,
        today,
        active,
        watch,
        len(monitor_reviews.verified(reviews, active, today)),
    )
    issue_body = render_issue_body(
        current_alerts,
        as_of_str,
        snapshot=snapshot,
        reviews=reviews,
        actions=actions,
    )
    transition_comment = render_transition_comment(diff, as_of_str)
    if marker:
        transition_comment += "\n" + marker + "\n"
    digest_comment = render_weekly_digest(current_alerts, as_of_str)

    payload = {
        "generatedAt": stamp,
        "pendingActions": queue,
        "actionWatch": watch,
        "asOf": as_of_str,
        "consecutiveEdgarErrors": next_edgar_errors,
        "valuationDigest": fingerprint,
        "dependencyDigest": dependencies,
        "priceBasis": (
            "snapshot"
            if snapshot_only or all("refresh" in c for c in configs.values())
            else "fund_then_snapshot"
        ),
        "alerts": current_alerts,
    }
    state = {
        "activeCount": len(current_alerts),
        "bodyChanged": alerts_body_changed(prev_alerts, current_alerts),
        "shouldComment": bool(transition_comment),
        "hasDigest": bool(digest_comment),
        "newCount": len(diff["new"]),
        "escalatedCount": len(diff["escalated"]),
        "resolvedCount": len(diff["resolved"]),
        "transitionAlerts": transitions,
    }
    return {
        "payload": payload,
        "diff": diff,
        "state": state,
        "issueBody": issue_body,
        "transitionComment": transition_comment,
        "digestComment": digest_comment,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--policy", type=Path, default=None)
    parser.add_argument("--event-flags", type=Path, default=None)
    parser.add_argument("--alerts-file", type=Path, default=None)
    parser.add_argument("--factors-csv", type=Path, default=DEFAULT_FACTORS_CSV)
    parser.add_argument("--as-of", type=str, default=None)
    parser.add_argument("--snapshot-only", action="store_true")
    parser.add_argument("--check-inputs", action="store_true")
    parser.add_argument("--write", action="store_true", help="Persist alerts.json.")
    parser.add_argument(
        "--github-out",
        type=Path,
        default=None,
        help="Write issue_body.md, transition_comment.md, digest_comment.md, and state.json.",
    )
    parser.add_argument("--json", action="store_true", help="Print payload JSON to stdout.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    as_of_date: datetime.date | None = None
    if args.as_of:
        try:
            as_of_date = datetime.date.fromisoformat(args.as_of)
        except ValueError:
            sys.stderr.write(f"Error: invalid --as-of date: {args.as_of}\n")
            return 2

    alerts_path = args.alerts_file or (args.data_dir / "alerts.json")
    policy_path = args.policy or (args.data_dir / "risk_policy.json")
    event_flags_path = args.event_flags or (args.data_dir / "event_flags.json")

    result = evaluate_all_alerts(
        analysis_dir=args.data_dir,
        root_data_dir=args.root_data_dir,
        policy_path=policy_path,
        event_flags_path=event_flags_path,
        alerts_path=alerts_path,
        factors_csv=args.factors_csv,
        as_of=as_of_date,
        snapshot_only=args.snapshot_only,
    )

    if args.write or args.check_inputs:
        ledger = args.data_dir.parent.parent / monitor_actions.LEDGER
        if ledger.exists() and not monitor_actions.archive(
            ledger, args.data_dir / "monitor-history", write=args.write and not args.check_inputs
        ):
            raise SystemExit("Monitor archive is stale")
    if args.check_inputs:
        saved = _load_json_dict(alerts_path)
        if any(
            saved.get(k) != result["payload"][k]
            for k in ("asOf", "valuationDigest", "dependencyDigest")
        ):
            raise SystemExit("Alert snapshot has changed dependencies. Run a fresh sync.")
        return 0
    if args.write:
        alerts_path.parent.mkdir(parents=True, exist_ok=True)
        alerts_path.write_text(
            json.dumps(result["payload"], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    if args.github_out is not None:
        args.github_out.mkdir(parents=True, exist_ok=True)
        (args.github_out / "issue_body.md").write_text(result["issueBody"], encoding="utf-8")
        (args.github_out / "transition_comment.md").write_text(
            result["transitionComment"], encoding="utf-8"
        )
        (args.github_out / "digest_comment.md").write_text(
            result["digestComment"], encoding="utf-8"
        )
        (args.github_out / "state.json").write_text(
            json.dumps(result["state"], indent=2) + "\n", encoding="utf-8"
        )

    if args.json:
        print(json.dumps(result["payload"], indent=2, ensure_ascii=False))
    else:
        print(result["issueBody"], end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
