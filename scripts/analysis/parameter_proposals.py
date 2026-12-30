"""Research-to-parameter proposal engine (scripts/analysis/parameter_proposals.py).

Synthesizes deterministic, evidence-backed candidate proposals for scenario
parameters (horizon, 2-stage nearTermCagr/nearTermYears, fade epsCagr, exitPe,
and Macro x Execution scenario probabilities). Read-only by default; pass
``--interactive`` to review drifted proposals with y/n/q prompts and persist
explicitly accepted edits to ``valuation/assumptions/<SYM>.json`` (never mutates
``risk_policy.json`` or ``docs/thesis/*.md`` automatically).

All outputs are privacy-safe (rates, multiples, probabilities, and ratios only;
zero dollar balances or share counts).
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import statistics
import sys
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis import parameter_store
from scripts.analysis.belief_gap import (
    CONSENSUS_MIN_ANALYSTS,
    DEFAULT_DATA_DIR,
    _active_scenarios,
    _build_scenario_outcomes,
    _compute_valuation_summary,
    _dict,
    _extract_model_inputs,
    _resolve_effective_price,
    _to_finite,
    _to_positive_finite,
    evaluate_terminal_peg,
    extract_two_stage_growth,
    format_kelly_scale_label,
    infer_position_tier,
    load_analysis_universe,
)
from scripts.analysis.calibration_report import manual_forecasts, signed_surprises
from scripts.analysis.parameter_posteriors import (
    _stamped,
)
from scripts.analysis.parameter_posteriors import (
    build_report as build_posterior_report,
)
from scripts.analysis.parameter_posteriors import (
    parse_evidence as parse_posterior_evidence,
)
from scripts.analysis.parameter_schema import digest, evidence_id
from scripts.analysis.valuation_inputs import compose, evidence_dir, source_path
from scripts.utils import strict_json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RISK_POLICY_PATH = DEFAULT_DATA_DIR / "risk_policy.json"

STAGE1_GAP_TRIGGER = 0.08
STAGE1_DEFAULT_YEARS = 2.0
STAGE1_MIN_CAGR = -0.25
STAGE1_MAX_CAGR = 0.60
BEAR_PROB_FLOOR_STOCK = 0.12
BEAR_PROB_FLOOR_ETF = 0.10
BASE_PROB_MIN = 0.40
BASE_PROB_MAX = 0.65
MAX_LOG_ODDS_TILT = 0.60
EVIDENCE_LOOKBACK_DAYS = 180
PROPOSAL_CAGR_DRIFT_TRIGGER = 0.025
PROB_TILT_CHANGE_THRESHOLD = 0.02
DEFAULT_POSTERIOR_SIGMA_FLOORS: dict[str, float] = {
    "epsCagr": 0.01,
    "nearTermCagr": 0.02,
    "exitPe": 1.0,
}


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _parse_iso_day(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _clamp(value: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, value))


def _propose_horizon(
    config: dict[str, Any],
    inputs: dict[str, Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    current = inputs["horizon"]
    tier = infer_position_tier(config, policy)
    vol = inputs.get("volatility")
    if _dict(_dict(config, "model"), "preferences").get("fiscalEnds"):
        return dict(
            current=current,
            proposed=current,
            tier=tier,
            recommendedBand=None,
            changed=False,
            rationale="Preserve dated fiscal exit and cash balance",
        )
    if tier in ("core_compounder", "broad_etf"):
        band = [7, 10]
        if current < 7:
            target = 7 if (tier == "core_compounder" and vol is not None and vol > 0.45) else 10
            return {
                "current": current,
                "proposed": target,
                "tier": tier,
                "recommendedBand": band,
                "changed": True,
                "rationale": f"{tier} at {current}y faces 5y multiple-compression cliff; extend to {target}y",
            }
        return {
            "current": current,
            "proposed": current,
            "tier": tier,
            "recommendedBand": band,
            "changed": False,
            "rationale": f"{tier} horizon {current}y within 7-10y band",
        }
    if tier in ("cyclical_or_discount", "probation_watchlist"):
        band = [5, 7]
        if current > 7:
            return {
                "current": current,
                "proposed": 5,
                "tier": tier,
                "recommendedBand": band,
                "changed": True,
                "rationale": f"{tier} at {current}y exceeds 5-7y visibility band; shorten to 5y",
            }
        return {
            "current": current,
            "proposed": current,
            "tier": tier,
            "recommendedBand": band,
            "changed": False,
            "rationale": f"{tier} horizon {current}y within 5-7y band",
        }
    return {
        "current": current,
        "proposed": current,
        "tier": tier,
        "recommendedBand": None,
        "changed": False,
        "rationale": "inactive or retired ticker",
    }


def _collect_posterior_map(
    config: dict[str, Any], evidence_path: Path, as_of: date
) -> tuple[dict[tuple[str, str], dict[str, Any]], list[dict[str, Any]]]:
    if not evidence_path.is_file():
        return {}, []
    raw_text = evidence_path.read_text(encoding="utf-8")
    rows, parse_diags = parse_posterior_evidence(raw_text)
    rows = [row for row in rows if _visible_evidence(row.record, as_of)]
    for row in rows:
        row.record["valid_to"] = None
        incorporated = _parse_iso_day(row.record.get("incorporated_at"))
        if incorporated and incorporated > as_of:
            row.record.pop("incorporated_at")
    if not rows:
        return {}, []
    report = build_posterior_report(
        config,
        rows,
        sigma_floors=DEFAULT_POSTERIOR_SIGMA_FLOORS,
        parse_diagnostics=parse_diags,
    )
    updated: dict[tuple[str, str], dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    for item in report.get("results") or []:
        sid = str(item.get("scenarioId") or "")
        param = str(item.get("parameter") or "")
        status = str(item.get("status") or "")
        if status in ("UPDATED", "UPDATED_WITH_CONFLICTS"):
            updated[(sid, param)] = item
        if status in ("CONFLICT", "UPDATED_WITH_CONFLICTS"):
            conflicts.append(
                {
                    "scenarioId": sid,
                    "parameter": param,
                    "status": status,
                    "conflictCount": int(item.get("conflictEvidenceCount") or 0),
                }
            )
    return updated, conflicts


def _extract_street_stage1_signal(
    config: dict[str, Any], eff_eps: float | None
) -> dict[str, Any] | None:
    if eff_eps is None or eff_eps <= 0:
        return None
    fy1 = _dict(_dict(_dict(config, "market"), "consensus"), "fy1")
    fy1_eps = _to_positive_finite(fy1.get("epsAvg"))
    analysts = _to_finite(fy1.get("analysts"))
    if fy1_eps is None or analysts is None or analysts < CONSENSUS_MIN_ANALYSTS:
        return None
    if "refresh" in config:
        from scripts.analysis.valuation_freshness import permitted

        base = next((s for s in _active_scenarios(config) if s.get("id") == "base"), None)
        if (
            not permitted(config, "valuation")
            or config["refresh"].get("matchedGrowth") is None
            or not base
            or base["growth"].get("nearTermYears") != 2
        ):
            return None
    implied_2y_cagr = (fy1_eps / eff_eps) ** 0.5 - 1.0
    dispersion = _to_finite(fy1.get("epsDispersionPct"))
    rev90 = _to_finite(fy1.get("rev90dPct"))
    weight = 0.50 if (dispersion is not None and dispersion > 0.30) else 0.70
    if rev90 is not None and rev90 >= 0.05 and (dispersion is None or dispersion <= 0.25):
        weight = min(0.80, weight + 0.05)
    return {
        "fy1Eps": fy1_eps,
        "analysts": int(analysts),
        "implied2yCagr": implied_2y_cagr,
        "dispersion": dispersion,
        "rev90dPct": rev90,
        "streetWeight": weight,
    }


def _macro_family(macro_state: Any) -> str | None:
    if not isinstance(macro_state, str) or not macro_state.strip():
        return None
    parts = macro_state.strip().lower().split("_")
    if len(parts) < 2:
        return None
    return "_".join(parts[:-1])


def _peer_inputs(
    sym: str, family: str, configs: dict[str, dict[str, Any]]
) -> dict[str, dict[str, float]]:
    """Use exactly the same eligible observations at preparation and acceptance."""
    peers = {}
    for name, config in configs.items():
        if name == sym:
            continue
        active = {str(s.get("id") or "").lower(): s for s in _active_scenarios(config)}
        if _macro_family(active.get("base", {}).get("macroState")) != family:
            continue
        weights = {}
        for case in ("bull", "base", "bear"):
            value = _to_finite(active.get(case, {}).get("prob"))
            if value is not None:
                weights[case] = value
        if len(weights) == 3:
            peers[name] = weights
    return peers


def _resolve_macro_base_probs(
    sym: str,
    config: dict[str, Any],
    configs: dict[str, dict[str, Any]],
    policy: dict[str, Any],
) -> tuple[dict[str, float], str, dict[str, Any]]:
    smap = {str(s.get("id") or "").lower(): s for s in _active_scenarios(config)}
    base_scen = smap.get("base")
    family = _macro_family((base_scen or {}).get("macroState"))
    regimes = _dict(policy, "macroRegimes")
    if family and isinstance(regimes.get(family), dict):
        reg = regimes[family]
        b_u = _to_finite(reg.get("bull"))
        b_a = _to_finite(reg.get("base"))
        b_e = _to_finite(reg.get("bear"))
        if (
            b_u is not None
            and b_a is not None
            and b_e is not None
            and math.isclose(b_u + b_a + b_e, 1.0, abs_tol=1e-6)
        ):
            return {"bull": b_u, "base": b_a, "bear": b_e}, f"policy.macroRegimes.{family}", {}

    if family:
        peers = _peer_inputs(sym, family, configs)
        if peers:
            med = {
                k: statistics.median(p[k] for p in peers.values()) for k in ("bull", "base", "bear")
            }
            total = sum(med.values())
            if total > 0:
                return (
                    {k: v / total for k, v in med.items()},
                    f"peer_median.{family}(n={len(peers)})",
                    dict(
                        peerFamily=family,
                        peerUniverse=sorted(configs.keys() - {sym}),
                        peerInputs=peers,
                    ),
                )

    cur = {
        k: _to_finite((smap.get(k) or {}).get("prob")) or default
        for k, default in (("bull", 0.20), ("base", 0.55), ("bear", 0.25))
    }
    total = sum(cur.values())
    return {k: v / total for k, v in cur.items()}, "authored_prior", {}


def _visible_evidence(record: dict[str, Any], as_of: date) -> bool:
    if record.get("valid_to") is not None:
        expires = _parse_iso_day(record["valid_to"])
        if expires is None or expires <= as_of:
            return False
    observed = _parse_iso_day(record.get("date"))
    valid_from = _parse_iso_day(record.get("valid_from", record.get("date")))
    return observed is not None and valid_from is not None and max(observed, valid_from) <= as_of


def _signed_surprises(config: dict[str, Any], as_of: date) -> list[float]:
    return signed_surprises(manual_forecasts(config), as_of=as_of)


def _compute_evidence_and_checkpoint_tilt(
    config: dict[str, Any], evidence_path: Path, as_of: date, *, unincorporated_only: bool = False
) -> tuple[float, dict[str, Any]]:
    pred_surprises = _signed_surprises(config, as_of)
    pred_signal = (sum(pred_surprises) / len(pred_surprises)) if pred_surprises else 0.0

    # 2) Recent active evidence direction x strength, deduplicated by independenceGroup/source_url
    evid_groups: dict[str, list[float]] = {}
    ids = []
    if evidence_path.is_file():
        rows, _ = parse_posterior_evidence(evidence_path.read_text(encoding="utf-8"))
        for row in rows:
            rec = row.record
            if unincorporated_only and (
                rec.get("incorporated_at")
                or rec.get("parameter")
                or not rec.get("source_url")
                or not rec.get("claim")
            ):
                continue
            if not _visible_evidence(rec, as_of):
                continue
            dt = _parse_iso_day(rec.get("date"))
            if dt is None or (as_of - dt).days > EVIDENCE_LOOKBACK_DAYS or dt > as_of:
                continue
            direction = str(rec.get("direction") or "").lower()
            sign = 1.0 if direction == "bullish" else (-1.0 if direction == "bearish" else 0.0)
            strength = _to_finite(rec.get("strength"))
            if sign == 0.0 or strength is None:
                continue
            group = str(rec.get("independenceGroup") or rec.get("source_url") or f"line:{row.line}")
            ids.append(evidence_id(rec))
            evid_groups.setdefault(group, []).append(sign * _clamp(strength, 0.0, 1.0))

    group_scores = [sum(vals) / len(vals) for vals in evid_groups.values()]
    evid_signal = (sum(group_scores) / max(len(group_scores), 3)) if group_scores else 0.0

    # Combine with damping so single pieces of evidence cannot swing probabilities wildly
    raw_tilt = 0.35 * pred_signal + 0.45 * evid_signal
    tilt = _clamp(raw_tilt, -MAX_LOG_ODDS_TILT, MAX_LOG_ODDS_TILT)
    detail = {
        "resolvedPredictionCount": len(pred_surprises),
        "predictionSurpriseMean": round(pred_signal, 4),
        "recentEvidenceGroups": len(group_scores),
        "evidenceIds": sorted(ids),
        "evidenceDirectionSignal": round(evid_signal, 4),
        "logOddsTilt": round(tilt, 4),
    }
    return tilt, detail


def _apply_log_odds_tilt(
    base_probs: dict[str, float],
    tilt: float,
    *,
    bear_floor: float,
    bull_floor: float = 0.10,
) -> dict[str, float]:
    p_base = _clamp(base_probs["base"], BASE_PROB_MIN, BASE_PROB_MAX)
    tail_mass = max(1e-6, 1.0 - p_base)
    raw_bull = max(1e-6, base_probs["bull"])
    raw_bear = max(1e-6, base_probs["bear"])
    ratio = (raw_bull / raw_bear) * math.exp(tilt)
    p_bull = tail_mass * (ratio / (1.0 + ratio))
    p_bear = tail_mass - p_bull
    if p_bear < bear_floor:
        p_bear = bear_floor
        p_bull = max(bull_floor, tail_mass - p_bear)
        p_base = max(0.05, 1.0 - p_bull - p_bear)
    elif p_bull < bull_floor:
        p_bull = bull_floor
        p_bear = max(bear_floor, tail_mass - p_bull)
        p_base = max(0.05, 1.0 - p_bull - p_bear)
    total = p_bull + p_base + p_bear
    # Round cleanly to 2 decimals while preserving exact sum = 1.0
    r_bull = round(p_bull / total, 2)
    r_bear = round(p_bear / total, 2)
    r_base = round(1.0 - r_bull - r_bear, 2)
    return {"bull": r_bull, "base": r_base, "bear": r_bear}


def _propose_probabilities(
    sym: str,
    config: dict[str, Any],
    configs: dict[str, dict[str, Any]],
    policy: dict[str, Any],
    evidence_path: Path,
    as_of: date,
) -> dict[str, Any]:
    smap = {str(s.get("id") or "").lower(): s for s in _active_scenarios(config)}
    current = {
        k: round(float(_to_finite((smap.get(k) or {}).get("prob")) or 0.0), 4)
        for k in ("bull", "base", "bear")
    }
    tier = infer_position_tier(config, policy)
    bear_floor = BEAR_PROB_FLOOR_ETF if tier == "broad_etf" else BEAR_PROB_FLOOR_STOCK
    macro_base, macro_source, peer_data = _resolve_macro_base_probs(sym, config, configs, policy)
    tilt, signal_detail = _compute_evidence_and_checkpoint_tilt(config, evidence_path, as_of)
    proposed = _apply_log_odds_tilt(macro_base, tilt, bear_floor=bear_floor)
    changed = any(
        abs(proposed[k] - current[k]) >= PROB_TILT_CHANGE_THRESHOLD - 1e-9
        for k in ("bull", "base", "bear")
    )
    suppressed = not changed and proposed != current
    return {
        "current": current,
        "proposed": proposed if changed else current,
        "rawTilted": proposed,
        "suppressed": suppressed,
        "macroBaseRate": {k: round(v, 4) for k, v in macro_base.items()},
        "macroSource": macro_source,
        **peer_data,
        "bearFloor": bear_floor,
        "signals": signal_detail,
        "changed": changed,
    }


def _stability_score(value: Any) -> float | None:
    """Use the median available operating stability measure, retaining legacy scalar support."""
    if not isinstance(value, dict):
        return _to_finite(value)
    components = [_to_finite(value.get(key)) for key in ("revenue", "netIncome", "fcf")]
    scores = [component for component in components if component is not None]
    return statistics.median(scores) if scores else None


def _propose_base_stage1(
    base_scen: dict[str, Any],
    eff_eps: float | None,
    proposed_horizon: float,
    street: dict[str, Any] | None,
    posteriors: dict[tuple[str, str], dict[str, Any]],
    config: dict[str, Any],
) -> tuple[float | None, float | None, str]:
    growth = _dict(base_scen, "growth")
    base_cagr = _to_finite(growth.get("epsCagr")) or 0.0
    cur_near, cur_years = extract_two_stage_growth(growth, float(proposed_horizon))
    post = posteriors.get(("base", "nearTermCagr"))
    if post and isinstance(post.get("posterior"), dict):
        mean = _to_finite(post["posterior"].get("mean"))
        if mean is not None and proposed_horizon > 2:
            ny = cur_years if cur_years is not None else STAGE1_DEFAULT_YEARS
            return (
                round(_clamp(mean, STAGE1_MIN_CAGR, STAGE1_MAX_CAGR), 4),
                ny,
                "bayesian_posterior",
            )

    if cur_near is not None and cur_years is not None:
        return round(cur_near, 4), cur_years, "existing_two_stage"

    if street is None or proposed_horizon <= 2:
        return None, None, "single_stage"

    implied_2y = float(street["implied2yCagr"])
    if abs(implied_2y - base_cagr) < STAGE1_GAP_TRIGGER:
        return None, None, "aligned_with_consensus"

    w_street = float(street["streetWeight"])
    blended = w_street * implied_2y + (1.0 - w_street) * base_cagr
    # Guard against projecting extreme cyclical peak growth blindly on low-stability names
    stability = _stability_score(_dict(config, "market").get("fundamentalStability"))
    if stability is not None and stability < 45.0:
        blended = 0.75 * blended + 0.25 * base_cagr
    return (
        round(_clamp(blended, STAGE1_MIN_CAGR, STAGE1_MAX_CAGR), 4),
        STAGE1_DEFAULT_YEARS,
        f"street_fy1_anchor(n={street['analysts']},w={w_street:.2f})",
    )


def _propose_stage2_fade(
    sid: str,
    scen: dict[str, Any],
    eff_eps: float | None,
    current_horizon: float,
    near_cagr: float | None,
    near_years: float | None,
    posteriors: dict[tuple[str, str], dict[str, Any]],
) -> tuple[float, str]:
    growth = _dict(scen, "growth")
    cur_cagr = float(_to_finite(growth.get("epsCagr")) or 0.0)
    post = posteriors.get((sid, "epsCagr"))
    if post and isinstance(post.get("posterior"), dict):
        mean = _to_finite(post["posterior"].get("mean"))
        if mean is not None and mean > -0.95:
            return round(mean, 4), "bayesian_posterior"

    # Reconcile Stage-2 fade against bottom-up drivers.derivedEps on its own authored horizon
    drivers = _dict(scen, "drivers")
    drv_eps = _to_positive_finite(drivers.get("derivedEps"))
    drv_h = _to_positive_finite(drivers.get("horizonYears")) or current_horizon
    if (
        drv_eps is not None
        and eff_eps is not None
        and eff_eps > 0
        and near_cagr is not None
        and near_years is not None
        and drv_h > near_years
    ):
        eps_after_stage1 = eff_eps * ((1.0 + near_cagr) ** near_years)
        rem = drv_h - near_years
        if eps_after_stage1 > 0 and rem > 0:
            implied_fade = (drv_eps / eps_after_stage1) ** (1.0 / rem) - 1.0
            if -0.30 <= implied_fade <= 0.40:
                return round(implied_fade, 4), "driver_reconciled_fade"

    return round(cur_cagr, 4), "authored_fade"


def _propose_exit_pe_map(
    config: dict[str, Any],
    smap: dict[str, dict[str, Any]],
    tpeg_eval: dict[str, Any],
    posteriors: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    base_scen = smap.get("base") or {}
    base_pe = float(_to_positive_finite(_dict(base_scen, "valuation").get("exitPe")) or 20.0)
    tpeg_metrics = tpeg_eval.get("metrics") or {}
    warranted = _to_positive_finite(tpeg_metrics.get("warrantedExitPe"))
    hm = _dict(_dict(config, "market"), "historicalMultiples")
    pe_med = _to_positive_finite(hm.get("peMedian"))
    pe_p25 = _to_positive_finite(hm.get("peP25"))
    pe_p90 = _to_positive_finite(hm.get("peP90"))

    band_raw = tpeg_metrics.get("warrantedExitPeBand")
    band_low = (
        _to_positive_finite(band_raw[0])
        if isinstance(band_raw, list) and len(band_raw) == 2
        else None
    )
    band_high = (
        _to_positive_finite(band_raw[1])
        if isinstance(band_raw, list) and len(band_raw) == 2
        else None
    )

    anchor_pe = warranted
    if band_high is not None and base_pe > band_high:
        # Too rich vs. H-model: never blend upward toward an AI-peak historical median.
        candidates = [c for c in (warranted, pe_med) if c is not None]
        anchor_pe = min(candidates) if candidates else None
    elif band_low is not None and base_pe < band_low:
        # Over-penalized: mirror rich side using median & warranted, capped at H-model upper band.
        candidates = [c for c in (warranted, pe_med) if c is not None]
        anchor_pe = max(candidates) if candidates else None
        if anchor_pe is not None and band_high is not None:
            anchor_pe = min(anchor_pe, band_high)
    elif warranted is not None and pe_med is not None:
        anchor_pe = 0.5 * warranted + 0.5 * pe_med
    elif pe_med is not None:
        anchor_pe = pe_med
    if anchor_pe is not None:
        if pe_p25 is not None and not (band_high is not None and base_pe > band_high):
            anchor_pe = max(anchor_pe, 0.5 * pe_p25)
        if pe_p90 is not None:
            anchor_pe = min(anchor_pe, pe_p90)

    tpeg_warn = tpeg_eval.get("status") == "WARN"
    out: dict[str, dict[str, Any]] = {}
    for sid in ("bull", "base", "bear"):
        scen = smap.get(sid)
        if scen is None:
            continue
        cur_pe = float(_to_positive_finite(_dict(scen, "valuation").get("exitPe")) or base_pe)
        post = posteriors.get((sid, "exitPe"))
        if post and isinstance(post.get("posterior"), dict):
            mean = _to_positive_finite(post["posterior"].get("mean"))
            if mean is not None:
                out[sid] = {
                    "current": cur_pe,
                    "proposed": round(mean, 1),
                    "source": "bayesian_posterior",
                }
                continue
        if tpeg_warn and anchor_pe is not None and base_pe > 0:
            ratio = cur_pe / base_pe
            moved = 0.5 * cur_pe + 0.5 * (anchor_pe * ratio)
            if band_high is not None and base_pe > band_high:
                moved = min(moved, cur_pe)
            elif band_low is not None and base_pe < band_low:
                moved = max(moved, cur_pe)
            out[sid] = {
                "current": cur_pe,
                "proposed": round(moved, 1),
                "source": "terminal_peg_reanchor",
            }
        else:
            out[sid] = {"current": cur_pe, "proposed": cur_pe, "source": "authored_anchor"}
    return out


def _build_scenario_proposals(
    config: dict[str, Any],
    inputs: dict[str, Any],
    proposed_horizon: float,
    prob_proposal: dict[str, Any],
    tpeg_eval: dict[str, Any],
    posteriors: dict[tuple[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    smap = {str(s.get("id") or "").lower(): s for s in _active_scenarios(config)}
    base_scen = smap.get("base")
    if base_scen is None:
        return []
    eff_eps = _to_positive_finite(inputs.get("eps"))
    street = _extract_street_stage1_signal(config, eff_eps)
    base_near, base_ny, stage1_src = _propose_base_stage1(
        base_scen, eff_eps, proposed_horizon, street, posteriors, config
    )
    base_cur_cagr = float(_to_finite(_dict(base_scen, "growth").get("epsCagr")) or 0.0)
    exit_pe_map = _propose_exit_pe_map(config, smap, tpeg_eval, posteriors)

    proposed_list: list[dict[str, Any]] = []
    for sid in ("bull", "base", "bear"):
        scen = smap.get(sid)
        if scen is None:
            continue
        growth = _dict(scen, "growth")
        cur_cagr = float(_to_finite(growth.get("epsCagr")) or 0.0)
        cur_near, cur_ny = extract_two_stage_growth(growth, float(inputs["horizon"]))

        scen_near: float | None = None
        scen_ny: float | None = None
        scen_stage1_src = stage1_src
        post_near = posteriors.get((sid, "nearTermCagr"))
        if post_near and isinstance(post_near.get("posterior"), dict):
            mean_n = _to_finite(post_near["posterior"].get("mean"))
            if mean_n is not None and proposed_horizon > 2:
                scen_near = round(_clamp(mean_n, STAGE1_MIN_CAGR, STAGE1_MAX_CAGR), 4)
                scen_ny = cur_ny if cur_ny is not None else STAGE1_DEFAULT_YEARS
                scen_stage1_src = "bayesian_posterior"
        elif cur_near is not None and cur_ny is not None:
            # Preserve existing per-scenario Stage-1 so repeated runs stay idempotent.
            scen_near = round(cur_near, 4)
            scen_ny = cur_ny
            scen_stage1_src = "existing_two_stage"
        elif base_near is not None and base_ny is not None:
            if sid == "bear":
                # Never inflate Bear Stage-1 from bullish Street consensus; keep Bear conservative
                scen_near = (
                    round(_clamp(min(cur_cagr, base_near), STAGE1_MIN_CAGR, STAGE1_MAX_CAGR), 4)
                    if base_near < cur_cagr
                    else None
                )
                scen_ny = base_ny if scen_near is not None else None
                scen_stage1_src = (
                    "bear_downside_anchor" if scen_near is not None else "bear_preserved"
                )
            else:
                spread = max(0.0, cur_cagr - base_cur_cagr) if sid == "bull" else 0.0
                scen_near = round(_clamp(base_near + spread, STAGE1_MIN_CAGR, STAGE1_MAX_CAGR), 4)
                scen_ny = base_ny

        prop_fade, fade_src = _propose_stage2_fade(
            sid, scen, eff_eps, float(inputs["horizon"]), scen_near, scen_ny, posteriors
        )
        pe_info = exit_pe_map[sid]
        if "burnIn" in _dict(scen, "drivers"):
            # The exit and intervening losses are computed from operating inputs.
            scen_near, scen_ny = None, None
            prop_fade = cur_cagr
            fade_src = scen_stage1_src = "operating_plan"
            pe_info = dict(pe_info, proposed=pe_info["current"], source=fade_src)
        proposed_list.append(
            {
                "id": sid,
                "prob": {
                    "current": prob_proposal["current"][sid],
                    "proposed": prob_proposal["proposed"][sid],
                },
                "nearTermCagr": {
                    "current": cur_near,
                    "proposed": scen_near,
                    "years": scen_ny,
                    "source": scen_stage1_src,
                },
                "epsCagr": {
                    "current": cur_cagr,
                    "proposed": prop_fade,
                    "source": fade_src,
                },
                "exitPe": pe_info,
            }
        )
    return proposed_list


def _apply_proposal_fields(
    config: dict[str, Any],
    proposed_horizon: float,
    scenario_proposals: list[dict[str, Any]],
) -> bool:
    """Apply proposed horizon and scenario fields in-place; return True if any value changed."""
    changed = False
    prefs = config.setdefault("model", {}).setdefault("preferences", {})
    if prefs.get("horizon") != proposed_horizon:
        prefs["horizon"] = proposed_horizon
        changed = True
    prop_by_id = {p["id"]: p for p in scenario_proposals}
    for scen in config.get("scenarios") or []:
        if not isinstance(scen, dict):
            continue
        sid = str(scen.get("id") or "").lower()
        prop = prop_by_id.get(sid)
        if prop is None:
            continue
        if scen.get("prob") != prop["prob"]["proposed"]:
            scen["prob"] = prop["prob"]["proposed"]
            changed = True
        growth = scen.setdefault("growth", {})
        if growth.get("epsCagr") != prop["epsCagr"]["proposed"]:
            growth["epsCagr"] = prop["epsCagr"]["proposed"]
            changed = True
        nt_prop = prop["nearTermCagr"]["proposed"]
        nt_years = prop["nearTermCagr"]["years"]
        if nt_prop is not None and nt_years is not None:
            if growth.get("nearTermCagr") != nt_prop or growth.get("nearTermYears") != nt_years:
                growth["nearTermCagr"] = nt_prop
                growth["nearTermYears"] = nt_years
                changed = True
        elif "nearTermCagr" in growth or "nearTermYears" in growth:
            growth.pop("nearTermCagr", None)
            growth.pop("nearTermYears", None)
            changed = True
        val = scen.setdefault("valuation", {})
        if val.get("exitPe") != prop["exitPe"]["proposed"]:
            val["exitPe"] = prop["exitPe"]["proposed"]
            changed = True
    return changed


def _evaluate_counterfactual(
    config: dict[str, Any],
    price: float | None,
    proposed_horizon: float,
    scenario_proposals: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if price is None or price <= 0 or not scenario_proposals:
        return None
    cf_cfg = copy.deepcopy(config)
    _apply_proposal_fields(cf_cfg, proposed_horizon, scenario_proposals)

    cf_inputs = _extract_model_inputs(cf_cfg, price)
    if cf_inputs["eps"] is None or cf_inputs["eps"] <= 0:
        return None
    outs = _build_scenario_outcomes(
        cf_cfg,
        float(cf_inputs["eps"]),
        float(price),
        float(cf_inputs["horizon"]),
        float(cf_inputs["divRate"]),
    )
    if outs is None:
        return None
    summary = _compute_valuation_summary(outs, cf_inputs)
    cf_tpeg = evaluate_terminal_peg(cf_cfg)
    return {
        "zone": summary["zone"],
        "expectedCagr": round(summary["expectedCagr"], 4),
        "geometricCagr": round(summary["geometricCagr"], 4),
        "buyPrice": round(summary["bands"]["buy"], 2),
        "fairPrice": round(summary["bands"]["fair"], 2),
        "scaledKelly": (
            round(summary["scaledKelly"], 4) if summary["scaledKelly"] is not None else None
        ),
        "kellyScale": round(float(cf_inputs["kellyScale"]), 4),
        "terminalPegStatus": cf_tpeg.get("status"),
        "terminalPegDetail": cf_tpeg.get("detail") if cf_tpeg.get("status") == "WARN" else None,
    }


def _current_valuation_snapshot(
    config: dict[str, Any], inputs: dict[str, Any], price: float | None
) -> dict[str, Any] | None:
    if price is None or price <= 0 or inputs["eps"] is None or inputs["eps"] <= 0:
        return None
    outs = _build_scenario_outcomes(
        config,
        float(inputs["eps"]),
        float(price),
        float(inputs["horizon"]),
        float(inputs["divRate"]),
    )
    if outs is None:
        return None
    summary = _compute_valuation_summary(outs, inputs)
    return {
        "zone": summary["zone"],
        "expectedCagr": round(summary["expectedCagr"], 4),
        "geometricCagr": round(summary["geometricCagr"], 4),
        "buyPrice": round(summary["bands"]["buy"], 2),
        "fairPrice": round(summary["bands"]["fair"], 2),
        "scaledKelly": (
            round(summary["scaledKelly"], 4) if summary["scaledKelly"] is not None else None
        ),
        "kellyScale": round(float(inputs["kellyScale"]), 4),
    }


def _unchanged(proposal: dict[str, Any], folder: Path, symbol: str) -> bool:
    if proposal.get("pins") != _inputs(folder, symbol):
        return False
    prior = proposal["probabilities"]
    if "peerInputs" not in prior:
        return True
    configs = {}
    for peer in prior["peerUniverse"]:
        path = source_path(folder / f"{peer}.json")
        if path.is_file():
            configs[peer] = strict_json.loads(path.read_text())
    return bool(_peer_inputs(symbol, prior["peerFamily"], configs) == prior["peerInputs"])


def _inputs(analysis_dir: Path, sym: str) -> dict[str, Any]:
    ticker = analysis_dir / f"{sym}.json"
    evidence = evidence_dir(analysis_dir) / f"{sym}.jsonl"
    return dict(
        parameter_store.pins(source_path(ticker), evidence),
        publication=parameter_store.fingerprint(ticker),
        policy=parameter_store.fingerprint(analysis_dir / "risk_policy.json"),
    )


def propose_ticker_parameters(
    symbol: str,
    configs: dict[str, dict[str, Any]],
    fund_prices: dict[str, Any],
    *,
    analysis_dir: Path = DEFAULT_DATA_DIR,
    policy: dict[str, Any] | None = None,
    as_of: date | None = None,
    snapshot_only: bool = False,
) -> dict[str, Any]:
    """Build a read-only candidate parameter proposal for a single ticker."""
    sym = symbol.upper()
    if sym not in configs:
        raise KeyError(f"Unknown ticker symbol: {sym}")

    as_of_date = as_of or datetime.now(timezone.utc).date()
    config = configs[sym]
    pins = _inputs(analysis_dir, sym)
    risk_policy = (
        policy if policy is not None else _load_json_dict(analysis_dir / "risk_policy.json")
    )
    price, price_source = _resolve_effective_price(config, fund_prices, snapshot_only)
    inputs = _extract_model_inputs(config, price)
    evidence_path = evidence_dir(analysis_dir) / f"{sym}.jsonl"

    horizon_prop = _propose_horizon(config, inputs, risk_policy)
    tpeg_eval = evaluate_terminal_peg(config)
    posteriors, posterior_conflicts = _collect_posterior_map(config, evidence_path, as_of_date)
    prob_prop = _propose_probabilities(sym, config, configs, risk_policy, evidence_path, as_of_date)
    scenario_props = _build_scenario_proposals(
        config, inputs, horizon_prop["proposed"], prob_prop, tpeg_eval, posteriors
    )
    current_val = _current_valuation_snapshot(config, inputs, price)
    proposed_val = _evaluate_counterfactual(config, price, horizon_prop["proposed"], scenario_props)

    stage1_proposed = any(
        p["nearTermCagr"]["proposed"] is not None and p["nearTermCagr"]["current"] is None
        for p in scenario_props
    )
    cagr_delta = (
        round(proposed_val["expectedCagr"] - current_val["expectedCagr"], 4)
        if current_val and proposed_val
        else None
    )
    zone_changed = bool(
        current_val and proposed_val and current_val["zone"] != proposed_val["zone"]
    )
    drift_reasons: list[str] = []
    if current_val is not None:
        if horizon_prop["changed"]:
            drift_reasons.append(
                f"HORIZON({horizon_prop['current']}y->{horizon_prop['proposed']}y)"
            )
        if stage1_proposed:
            base_p = next((p for p in scenario_props if p["id"] == "base"), None)
            if base_p and base_p["nearTermCagr"]["proposed"] is not None:
                drift_reasons.append(
                    f"TWO_STAGE({base_p['nearTermCagr']['proposed']:+.1%}x{base_p['nearTermCagr']['years']:g}y)"
                )
        if prob_prop["changed"]:
            drift_reasons.append("PROB_TILT")
        if tpeg_eval.get("status") == "WARN":
            drift_reasons.append("TERMINAL_PEG_REANCHOR")
        if posteriors:
            drift_reasons.append(f"BAYESIAN_POSTERIOR(n={len(posteriors)})")
        if posterior_conflicts:
            drift_reasons.append(f"POSTERIOR_CONFLICT(n={len(posterior_conflicts)})")
        if proposed_val and proposed_val.get("terminalPegStatus") == "WARN":
            drift_reasons.append("PROPOSED_TPEG_WARN")
        if zone_changed and proposed_val:
            drift_reasons.append(f"ZONE_SHIFT({current_val['zone']}->{proposed_val['zone']})")
        elif cagr_delta is not None and abs(cagr_delta) >= PROPOSAL_CAGR_DRIFT_TRIGGER:
            drift_reasons.append(f"CAGR_DELTA({cagr_delta:+.1%})")

    used = {
        (scenario["id"], field)
        for scenario in scenario_props
        for field in ("nearTermCagr", "epsCagr", "exitPe")
        if scenario[field].get("source") == "bayesian_posterior"
        and scenario[field]["current"] != scenario[field]["proposed"]
    }
    proposal: dict[str, Any] = {
        "pins": pins,
        "inputCases": digest([config.get("model"), config.get("scenarios")]),
        "posteriorEvidence": sorted(
            {
                ev["evidenceId"]
                for key, row in posteriors.items()
                if key in used
                for group in row["independenceGroups"]
                if group["status"] == "ACCEPTED"
                for ev in group["evidence"]
            }
        ),
        "schemaVersion": "1.0.0",
        "diagnosticOnly": True,
        "symbol": sym,
        "asOf": as_of_date.isoformat(),
        "priceSource": price_source,
        "horizon": horizon_prop,
        "terminalPegAnchor": tpeg_eval.get("metrics"),
        "terminalPegStatus": tpeg_eval.get("status"),
        "probabilities": prob_prop,
        "scenarios": scenario_props,
        "bayesianUpdatedCount": len(posteriors),
        "bayesianConflicts": posterior_conflicts,
        "currentValuation": current_val,
        "proposedValuation": proposed_val,
        "expectedCagrDelta": cagr_delta,
        "zoneChanged": zone_changed,
        "driftDetected": bool(drift_reasons),
        "driftReasons": drift_reasons,
    }
    proposal["proposalId"] = digest(proposal)
    return proposal


def propose_universe_parameters(
    analysis_dir: Path = DEFAULT_DATA_DIR,
    *,
    root_data_dir: Path | None = None,
    as_of: date | None = None,
    snapshot_only: bool = False,
) -> list[dict[str, Any]]:
    """Run read-only parameter proposals across the tracked universe."""
    data_root = root_data_dir or analysis_dir.parent
    configs, fund_prices, _holdings = load_analysis_universe(
        analysis_dir,
        fund_file=data_root / "fund_data.json",
        holdings_file=data_root / "holdings_details.json",
    )
    configs = {sym: compose(analysis_dir / f"{sym}.json", cfg) for sym, cfg in configs.items()}
    policy = _load_json_dict(analysis_dir / "risk_policy.json")
    out = [
        propose_ticker_parameters(
            sym,
            configs,
            fund_prices,
            analysis_dir=analysis_dir,
            policy=policy,
            as_of=as_of,
            snapshot_only=snapshot_only,
        )
        for sym in sorted(configs)
    ]
    out.sort(
        key=lambda item: (
            not item["driftDetected"],
            -abs(item["expectedCagrDelta"] or 0.0),
            item["symbol"],
        )
    )
    return out


def _fmt_pct(val: float | None, *, signed: bool = False) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}" if signed else f"{val:.1%}"


def format_proposal_report(proposal: dict[str, Any]) -> str:
    """Render a concise single-ticker parameter proposal card."""
    h = proposal["horizon"]
    probs = proposal["probabilities"]
    cur_v = proposal.get("currentValuation") or {}
    prop_v = proposal.get("proposedValuation") or {}
    raw_tilt_suffix = ""
    if probs.get("suppressed") and isinstance(probs.get("rawTilted"), dict):
        rt = probs["rawTilted"]
        raw_tilt_suffix = f", raw_tilt={rt['bull']:.0%}/{rt['base']:.0%}/{rt['bear']:.0%}"
    lines = [
        f"=== {proposal['symbol']} — Parameter Proposal Card [{proposal['asOf']}] (read-only) ===",
        (
            f"Horizon: {h['current']}y -> {h['proposed']}y ({h['tier'] or 'n/a'}) | "
            f"Drift: {', '.join(proposal['driftReasons']) or 'none'}"
        ),
        (
            f"Probs (B/Ba/Be): "
            f"{probs['current']['bull']:.0%}/{probs['current']['base']:.0%}/{probs['current']['bear']:.0%} -> "
            f"{probs['proposed']['bull']:.0%}/{probs['proposed']['base']:.0%}/{probs['proposed']['bear']:.0%} "
            f"[macro={probs['macroSource']}, tilt={probs['signals']['logOddsTilt']:+.2f}{raw_tilt_suffix}]"
        ),
    ]
    tpeg = proposal.get("terminalPegAnchor")
    if isinstance(tpeg, dict):
        band = tpeg.get("warrantedExitPeBand") or [0.0, 0.0]
        lines.append(
            f"Terminal PEG ({proposal['terminalPegStatus']}): Base {tpeg['baseExitPe']:.1f}x "
            f"(PEG {tpeg['terminalPeg']:.2f}) vs H-model {tpeg['warrantedExitPe']:.1f}x "
            f"[{band[0]:.1f}x-{band[1]:.1f}x, q_fcf={tpeg['ownerFcfQuality']:.0%}]"
        )
    for sc in proposal["scenarios"]:
        nt = sc["nearTermCagr"]
        nt_str = (
            f"Stage1 {nt['proposed']:+.1%}x{nt['years']:g}y ({nt['source']})"
            if nt["proposed"] is not None
            else "Stage1 none"
        )
        lines.append(
            f"  - {sc['id']:<4}: {nt_str} | Fade {sc['epsCagr']['current']:+.1%}->{sc['epsCagr']['proposed']:+.1%} "
            f"({sc['epsCagr']['source']}) | ExitPE {sc['exitPe']['current']:.1f}x->{sc['exitPe']['proposed']:.1f}x "
            f"({sc['exitPe']['source']})"
        )
    if cur_v and prop_v:
        cur_k_lbl = format_kelly_scale_label(cur_v.get("kellyScale"))
        prop_k_lbl = format_kelly_scale_label(prop_v.get("kellyScale"))
        lines.append(
            f"Counterfactual: {cur_v['zone']} ({_fmt_pct(cur_v['expectedCagr'])}, {cur_k_lbl} {_fmt_pct(cur_v['scaledKelly'])}) -> "
            f"{prop_v['zone']} ({_fmt_pct(prop_v['expectedCagr'])}, {prop_k_lbl} {_fmt_pct(prop_v['scaledKelly'])}) "
            f"[ΔE[CAGR] {_fmt_pct(proposal['expectedCagrDelta'], signed=True)}]"
        )
        if prop_v.get("terminalPegDetail"):
            lines.append(f"  ! Proposed Terminal PEG warning: {prop_v['terminalPegDetail']}")
    return "\n".join(lines)


def format_universe_summary(proposals: list[dict[str, Any]]) -> str:
    """Render a compact table of parameter proposals across all tracked tickers."""
    header = (
        f"{'SYM':<6} {'H':>6} {'CUR_ZONE':<11} {'PROP_ZONE':<11} "
        f"{'CUR_CAGR':>8} {'PROP_CAGR':>9} {'DELTA':>7} REASONS"
    )
    rows = [header, "-" * len(header)]
    for p in proposals:
        h = p["horizon"]
        cur_v = p.get("currentValuation") or {}
        prop_v = p.get("proposedValuation") or {}
        h_str = f"{h['current']}->{h['proposed']}" if h["changed"] else f"{h['current']}y"
        rows.append(
            f"{p['symbol']:<6} {h_str:>6} {str(cur_v.get('zone') or 'N/A'):<11} "
            f"{str(prop_v.get('zone') or 'N/A'):<11} "
            f"{_fmt_pct(cur_v.get('expectedCagr')):>8} "
            f"{_fmt_pct(prop_v.get('expectedCagr')):>9} "
            f"{_fmt_pct(p.get('expectedCagrDelta'), signed=True):>7} "
            f"{', '.join(p['driftReasons']) or '-'}"
        )
    return "\n".join(rows)


def apply_proposal_to_config(
    proposal: dict[str, Any], analysis_dir: Path = DEFAULT_DATA_DIR
) -> bool:
    """Persist an explicitly accepted proposal to the reviewed assumptions."""
    sym = str(proposal["symbol"]).upper()
    config_path = source_path(analysis_dir / f"{sym}.json")
    evidence = evidence_dir(analysis_dir) / f"{sym}.jsonl"
    with parameter_store.locked(config_path, evidence):
        if not _unchanged(proposal, analysis_dir, sym):
            raise parameter_store.StaleInputs("stale proposal, refresh inputs")
        config = strict_json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"Expected JSON object in {config_path}")
    if "burnIn" in config.get("model", {}):
        raise ValueError("Update operating inputs to change projected parameters")
    if proposal.get("inputCases") != digest([config.get("model"), config.get("scenarios")]):
        raise ValueError("proposal differs from the reviewed assumptions")
    if proposal.get("proposalId") != digest(
        {k: v for k, v in proposal.items() if k != "proposalId"}
    ):
        raise ValueError("changed proposal, regenerate it")
    changed = _apply_proposal_fields(
        config,
        proposal["horizon"]["proposed"],
        list(proposal.get("scenarios") or []),
    )
    if changed:
        signals = proposal["probabilities"]["signals"]
        numerical = set(proposal["posteriorEvidence"])
        refs = numerical | set(signals["evidenceIds"])
        notes = []
        stamped = None
        if refs:
            rows, problems = parse_posterior_evidence(evidence.read_text())
            if problems:
                raise ValueError("malformed proposal evidence")
            notes = [r.record for r in rows if evidence_id(r.record) in refs]
            accepted = {
                r.line: evidence_id(r.record) for r in rows if evidence_id(r.record) in numerical
            }
            _, stamped = _stamped(evidence, accepted, proposal["asOf"])
        if len(notes) != len(refs) or {evidence_id(note) for note in notes} != refs:
            raise ValueError("missing proposal evidence")
        parameter_store.commit(
            config_path,
            evidence,
            proposal["pins"],
            config,
            method="parameter_proposals",
            reasons={
                k: proposal[k]
                for k in (
                    "asOf",
                    "driftReasons",
                    "horizon",
                    "scenarios",
                    "probabilities",
                    "posteriorEvidence",
                    "proposalId",
                )
            },
            notes=notes,
            stamped=stamped,
            verify=lambda: _unchanged(proposal, analysis_dir, sym),
        )
    return changed


def _prompt_decision(
    symbol: str,
    *,
    input_fn: Callable[[str], str] | None = None,
    output_fn: Callable[[str], None] = print,
) -> str:
    """Prompt the user until they answer y/n/q for a single proposal."""
    reader = input if input_fn is None else input_fn
    while True:
        try:
            raw = reader(f"Apply proposal for {symbol}? [y/n/q]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            return "q"
        if raw in ("y", "yes"):
            return "y"
        if raw in ("", "n", "no"):
            return "n"
        if raw in ("q", "quit"):
            return "q"
        output_fn("Please enter 'y' (accept), 'n' (refuse/skip), or 'q' (quit).")


def _format_followup_command(accepted: list[str]) -> str:
    parts = [
        f"venv/bin/python -m scripts.analysis.sync_configs --ticker {sym}"
        f" && venv/bin/python -m scripts.analysis.scenario_checkpoints --ticker {sym} --apply --refresh"
        f" && venv/bin/python -m scripts.analysis.sync_configs --ticker {sym}"
        f" && venv/bin/python -m scripts.analysis.verify_thesis --ticker {sym}"
        for sym in accepted
    ]
    parts.append("venv/bin/pytest tests/python/test_doc_math_parity.py -q")
    return " && ".join(parts)


def run_interactive_review(
    proposals: list[dict[str, Any]],
    *,
    analysis_dir: Path = DEFAULT_DATA_DIR,
    input_fn: Callable[[str], str] | None = None,
    output_fn: Callable[[str], None] = print,
) -> dict[str, list[str]]:
    """Step through drifted proposals one by one with y/n/q confirmation."""
    actionable = [p for p in proposals if p.get("driftDetected")]
    skipped_clean = len(proposals) - len(actionable)
    if not actionable:
        output_fn("No actionable parameter proposals detected.")
        return {"accepted": [], "refused": [], "remaining": []}

    output_fn(
        f"Reviewing {len(actionable)} parameter proposal(s)"
        + (f" ({skipped_clean} unchanged ticker(s) skipped)." if skipped_clean else ".")
    )
    accepted: list[str] = []
    refused: list[str] = []
    remaining: list[str] = []

    for idx, prop in enumerate(actionable, start=1):
        sym = str(prop["symbol"]).upper()
        output_fn("")
        output_fn(f"[{idx}/{len(actionable)}]")
        output_fn(format_proposal_report(prop).replace("(read-only)", "(interactive)"))
        decision = _prompt_decision(sym, input_fn=input_fn, output_fn=output_fn)
        if decision == "q":
            remaining.extend(str(item["symbol"]).upper() for item in actionable[idx - 1 :])
            output_fn("Stopped review.")
            break
        if decision == "y":
            try:
                wrote = apply_proposal_to_config(prop, analysis_dir=analysis_dir)
            except parameter_store.StaleInputs as error:
                remaining.append(sym)
                output_fn(f"Deferred {sym} because of {error}. Regenerate before accepting.")
                continue
            accepted.append(sym)
            status_txt = "Updated" if wrote else "No field changes needed for"
            output_fn(f"{status_txt} {source_path(analysis_dir / f'{sym}.json')}.")
        else:
            refused.append(sym)
            output_fn(f"Refused {sym} (no changes written).")

    output_fn("")
    output_fn(
        f"Summary — Accepted: {', '.join(accepted) or 'none'} | "
        f"Refused: {', '.join(refused) or 'none'}"
        + (f" | Unreviewed: {', '.join(remaining)}" if remaining else "")
    )
    if accepted:
        output_fn(
            "Accepted edits update the assumption files. "
            "Reconcile docs/thesis/<SYM>.md before committing so THESIS_MD_SCENARIO_PARITY stays green."
        )
        output_fn("Next (sync derived metrics, refresh checkpoints, verify parity):")
        output_fn(f"  {_format_followup_command(accepted)}")
    return {"accepted": accepted, "refused": refused, "remaining": remaining}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ticker", type=str, help="Single ticker symbol.")
    group.add_argument("--all", action="store_true", help="Evaluate all tracked tickers.")
    parser.add_argument("--analysis-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--snapshot-only", action="store_true")
    parser.add_argument("--as-of", type=str, default=None)
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Prompt y/n/q for each drifted proposal and write accepted changes to valuation/assumptions/<SYM>.json.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply proposed parameters to valuation/assumptions/<SYM>.json without interactive prompts (requires --ticker).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.interactive and args.json:
        sys.stderr.write("Error: --interactive cannot be combined with --json\n")
        return 2
    if args.apply and args.interactive:
        sys.stderr.write("Error: --apply cannot be combined with --interactive\n")
        return 2
    if args.apply and args.all:
        sys.stderr.write("Error: --apply requires --ticker (cannot be combined with --all)\n")
        return 2
    as_of_date = _parse_iso_day(args.as_of) if args.as_of else None
    if args.as_of and as_of_date is None:
        sys.stderr.write(f"Error: invalid --as-of date: {args.as_of}\n")
        return 2

    if args.all:
        proposals = propose_universe_parameters(
            args.analysis_dir, as_of=as_of_date, snapshot_only=args.snapshot_only
        )
        if args.interactive:
            run_interactive_review(proposals, analysis_dir=args.analysis_dir)
            return 0
        print(json.dumps(proposals, indent=2) if args.json else format_universe_summary(proposals))
        return 0

    configs, fund_prices, _ = load_analysis_universe(args.analysis_dir)
    sym = args.ticker.upper()
    if sym not in configs:
        sys.stderr.write(f"Error: ticker {sym} not found in {args.analysis_dir}\n")
        return 1
    configs = {key: compose(args.analysis_dir / f"{key}.json", cfg) for key, cfg in configs.items()}
    proposal = propose_ticker_parameters(
        sym,
        configs,
        fund_prices,
        analysis_dir=args.analysis_dir,
        as_of=as_of_date,
        snapshot_only=args.snapshot_only,
    )
    if args.interactive:
        run_interactive_review([proposal], analysis_dir=args.analysis_dir)
        return 0
    if args.apply:
        wrote = (
            apply_proposal_to_config(proposal, analysis_dir=args.analysis_dir)
            if proposal.get("driftDetected")
            else False
        )
        if args.json:
            proposal["applied"] = wrote
            print(json.dumps(proposal, indent=2))
        else:
            label = "(applied)" if wrote else "(no-op)"
            print(format_proposal_report(proposal).replace("(read-only)", label))
            if wrote:
                print(f"Next: {_format_followup_command([sym])}")
        return 0
    print(json.dumps(proposal, indent=2) if args.json else format_proposal_report(proposal))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
