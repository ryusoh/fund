"""Daily Portfolio & Pipeline Monitor Report Builder (scripts/analysis/monitor_report.py).

Assembles privacy-safe (percentages, ratios, and dates only — zero dollar balances,
share counts, or private Anki fields) daily snapshot sections for the rolling
`[Monitor] Active Portfolio & Pipeline Alerts` GitHub Issue.
"""

from __future__ import annotations

import datetime
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.analysis.belief_gap import (
    _active_scenarios,
    _to_finite,
    evaluate_terminal_peg,
    extract_two_stage_growth,
)
from scripts.analysis.calibration_report import compute_brier_summary, manual_forecasts
from scripts.analysis.parameter_proposals import propose_ticker_parameters
from scripts.analysis.price_shocks import compute_latest_move, load_price_series
from scripts.analysis.verify_thesis import check_thesis_md_scenario_parity, valid_disclosure
from scripts.utils.market_sessions import is_session, price_returns, session_on_or_after

DEFAULT_FRESHNESS_SLAS: dict[str, int] = {
    "TWRR": 5,
    "Forex": 3,
    "Analysis": 4,
    "Screener": 10,
}


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _to_pos_float(val: Any) -> float | None:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) and num > 0 else None


def _parse_iso_date(raw: Any) -> datetime.date | None:
    if not isinstance(raw, str) or len(raw.strip()) < 10:
        return None
    try:
        return datetime.date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _fmt_pct(val: float | None, *, signed: bool = True, decimals: int = 1) -> str:
    if val is None or not math.isfinite(val):
        return "n/a"
    fmt = f"{{:{'+' if signed else ''}.{decimals}%}}"
    return fmt.format(val)


def _series_points(
    performance_series: dict[str, Any], key: str
) -> list[tuple[datetime.date, float]]:
    raw = performance_series.get(key)
    if not isinstance(raw, list):
        return []
    pts: list[tuple[datetime.date, float]] = []
    for row in raw:
        if not isinstance(row, dict) or row.get("carried") or row.get("provisional"):
            continue
        dt = _parse_iso_date(row.get("date"))
        val = _to_finite(row.get("value"))
        if dt is not None and val is not None and (val > 0 or (key == "^LZ" and val == 0)):
            pts.append((dt, val))
    pts.sort(key=lambda item: item[0])
    return pts


def _period_return(
    pts: list[tuple[datetime.date, float]], cutoff_exclusive: datetime.date
) -> float | None:
    if len(pts) < 2:
        return None
    latest_val = pts[-1][1]
    for dt, val in reversed(pts):
        if dt < cutoff_exclusive:
            # Missing the last scheduled close also invalidates the period base.
            if val <= 0 or session_on_or_after(dt + datetime.timedelta(days=1)) < cutoff_exclusive:
                return None
            return latest_val / val - 1.0
    return None


def _compute_series_metrics(pts: list[tuple[datetime.date, float]]) -> dict[str, Any]:
    if not pts:
        return {}
    latest_dt, latest_val = pts[-1]
    adjacent = (
        len(pts) >= 2 and session_on_or_after(pts[-2][0] + datetime.timedelta(days=1)) == latest_dt
    )
    prev_val = pts[-2][1] if adjacent else None
    ret_1d = ((latest_val / prev_val) - 1.0) if (prev_val is not None and prev_val > 0) else None
    week_start = latest_dt - datetime.timedelta(days=latest_dt.weekday())
    month_start = latest_dt.replace(day=1)
    year_start = latest_dt.replace(month=1, day=1)
    peak = max(v for _, v in pts)
    if peak <= 0:
        return {}
    drawdown = 1.0 - (latest_val / peak)
    return {
        "asOf": latest_dt.isoformat(),
        "cumReturn": latest_val - 1.0,
        "ret1d": ret_1d,
        "retWtd": _period_return(pts, week_start),
        "retMtd": _period_return(pts, month_start),
        "retYtd": _period_return(pts, year_start),
        "drawdown": drawdown,
    }


def _parse_ratios_by_series(
    ratios_path: Path,
    series_list: tuple[str, ...] = ("^LZ", "^GSPC"),
) -> dict[str, dict[str, str]]:
    """Parse risk ratios for the requested series from `ratios.txt`."""
    if not ratios_path.is_file():
        return {}
    try:
        text = ratios_path.read_text(encoding="utf-8")
    except OSError:
        return {}
    wanted = set(series_list)
    parsed: dict[str, dict[str, str]] = {}
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        parts = [p.strip() for p in line.split("|") if p.strip()]
        if len(parts) >= 7 and parts[0] in wanted:
            parsed[parts[0]] = {
                "sharpe": parts[1],
                "sortino": parts[2],
                "psr": parts[3],
                "beta": parts[4],
                "alpha": parts[5],
                "infoRatio": parts[6],
            }
    return parsed


def build_performance_summary(
    performance_series: dict[str, Any],
    ratios_path: Path,
    as_of: datetime.date | None = None,
) -> dict[str, Any]:
    """Compute portfolio vs. benchmark return strip and risk ratios."""
    lz_pts = _series_points(performance_series, "^LZ")
    benchmark = _series_points(performance_series, "^GSPC")
    cutoff = as_of or datetime.date.max

    def visible(points: list[tuple[datetime.date, float]]) -> list[tuple[datetime.date, float]]:
        return [(d, v) for d, v in points if d <= cutoff and is_session(d)]

    lz = _compute_series_metrics(visible(lz_pts))
    if not lz:
        return {}
    gspc = _compute_series_metrics(visible(benchmark))
    if gspc.get("asOf") != lz["asOf"]:
        gspc = {}
    # A table covering later observations cannot stand in for historical ratios.
    future = any(day > cutoff for day, _ in lz_pts + benchmark)
    parsed_ratios = {} if future else _parse_ratios_by_series(ratios_path)
    comparison = {} if future else _load_json_dict(ratios_path.with_name("capm.json"))
    if not (
        comparison.get("status") == "ok"
        and comparison.get("primary") == "SPY"
        and lz_pts
        and comparison.get("portfolioAsOf") == lz_pts[-1][0].isoformat()
        and comparison.get("portfolioLevel") == lz_pts[-1][1]
        and (_parse_iso_date(comparison.get("end")), comparison.get("endLevel")) in lz_pts
    ):
        comparison = {}
        for ratios in parsed_ratios.values():
            for key in ("alpha", "beta", "infoRatio"):
                ratios[key] = "N/A"
    return {
        "lz": lz,
        "gspc": gspc,
        "ratios": parsed_ratios.get("^LZ", {}),
        "gspcRatios": parsed_ratios.get("^GSPC", {}),
        "capm": comparison,
    }


def build_freshness_rows(
    root_data_dir: Path,
    analysis_dir: Path,
    as_of: datetime.date,
    *,
    slas: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Collect embedded timestamps and age-vs-SLA status for core pipeline outputs."""
    sla_map = slas or DEFAULT_FRESHNESS_SLAS
    candidates: list[tuple[str, datetime.date | None]] = []

    perf_path = root_data_dir / "output" / "performance_series.json"
    if perf_path.is_file():
        lz_pts = _series_points(_load_json_dict(perf_path), "^LZ")
        candidates.append(("TWRR", lz_pts[-1][0] if lz_pts else None))

    fx_path = root_data_dir / "fx_data.json"
    if fx_path.is_file():
        fx = _load_json_dict(fx_path)
        candidates.append(("Forex", _parse_iso_date(fx.get("last_updated"))))

    ef_path = analysis_dir / "event_flags.json"
    if ef_path.is_file():
        ef = _load_json_dict(ef_path)
        candidates.append(("Analysis", _parse_iso_date(ef.get("generatedAt"))))

    scr_path = analysis_dir / "screener_public.json"
    if scr_path.is_file():
        scr = _load_json_dict(scr_path)
        candidates.append(("Screener", _parse_iso_date(scr.get("generatedAt"))))

    sources = {k for k, _ in candidates}
    candidates.extend(
        (k, None) for k in ("TWRR", "Forex", "Analysis", "Screener") if k not in sources
    )
    rows: list[dict[str, Any]] = []
    for source, dt in candidates:
        sla = int(sla_map.get(source, 5))
        age_days = (as_of - dt).days if dt is not None else None
        is_stale = age_days is None or not 0 <= age_days <= sla
        rows.append(
            {
                "source": source,
                "latest": dt.isoformat() if dt is not None else "missing",
                "ageDays": age_days,
                "slaDays": sla,
                "stale": is_stale,
            }
        )
    return rows


def build_universe_rows(
    reports: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    analysis_dir: Path,
    as_of: datetime.date | None = None,
) -> list[dict[str, Any]]:
    """Build per-ticker daily board rows (holdings + watchlist)."""
    rows: list[dict[str, Any]] = []
    sorted_reports = sorted(
        reports,
        key=lambda r: (-float(r.get("currentWeight") or 0.0), str(r.get("symbol") or "").upper()),
    )
    for report in sorted_reports:
        sym = str(report.get("symbol") or "").upper()
        if not sym:
            continue
        cfg = configs.get(sym) or {}
        belief = cfg.get("belief_state") if isinstance(cfg.get("belief_state"), dict) else {}
        intact = belief.get("thesis_intact_probability") if isinstance(belief, dict) else None
        val = report.get("valuation") or {}
        hygiene = [
            str(f.get("code") or "") for f in (report.get("hygieneFlags") or []) if f.get("code")
        ]

        latest_move: dict[str, Any] | None = None
        hist_path = analysis_dir / f"{sym}.history.json"
        if hist_path.is_file():
            try:
                _s, series = load_price_series(hist_path)
                if as_of:
                    series = [p for p in series if p[0] <= as_of.isoformat()]
                latest_move = compute_latest_move(series)
            except (OSError, ValueError, json.JSONDecodeError):
                latest_move = None

        rows.append(
            {
                "symbol": sym,
                "currentWeight": float(report.get("currentWeight") or 0.0),
                "targetWeight": val.get("recommendedWeight"),
                "maxWeight": report.get("maxWeight"),
                "zone": (
                    "RESEARCH HOLD" if val.get("researchHold") else str(val.get("zone") or "N/A")
                ),
                "expectedCagr": val.get("expectedCagr"),
                "geometricCagr": val.get("geometricCagr"),
                "latestMove": latest_move,
                "intactProb": float(intact) if isinstance(intact, (int, float)) else None,
                "hygieneFlags": hygiene,
            }
        )
    return rows


def compute_lookthrough_sectors(
    reports: list[dict[str, Any]],
    sector_allocations: dict[str, Any],
    ticker_metadata: dict[str, Any],
) -> dict[str, float]:
    """Compute look-through GICS sector weights across held positions."""
    sector_weights: dict[str, float] = defaultdict(float)
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        w = float(report.get("currentWeight") or 0.0)
        if w <= 0:
            continue
        etf_sec = sector_allocations.get(sym)
        if isinstance(etf_sec, dict) and etf_sec:
            for sector, pct in etf_sec.items():
                pct_val = _to_pos_float(pct)
                if pct_val is not None:
                    sector_weights[str(sector)] += w * (pct_val / 100.0)
        else:
            meta = ticker_metadata.get(sym)
            sector = meta.get("sector") if isinstance(meta, dict) else None
            if isinstance(sector, str) and sector.strip():
                sector_weights[sector.strip()] += w
    return dict(sector_weights)


def weekday_daily_returns(
    price_map: Any, lookback_days: int, as_of: datetime.date | None = None
) -> dict[str, float]:
    return price_returns(price_map, lookback_days, as_of)


def pearson_correlation(
    series_a: dict[str, float],
    series_b: dict[str, float],
    min_overlap: int,
) -> tuple[float, int] | None:
    """Compute Pearson r and overlap count for two date-indexed return maps."""
    common = sorted(set(series_a) & set(series_b))
    n = len(common)
    if n < min_overlap:
        return None
    xs = [series_a[d] for d in common]
    ys = [series_b[d] for d in common]
    mx = sum(xs) / n
    my = sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    vx = sum((x - mx) ** 2 for x in xs)
    vy = sum((y - my) ** 2 for y in ys)
    if vx <= 0.0 or vy <= 0.0:
        return None
    return max(-1.0, min(1.0, cov / math.sqrt(vx * vy))), n


def build_risk_budget_summary(
    reports: list[dict[str, Any]],
    policy: dict[str, Any],
    sector_allocations: dict[str, Any],
    ticker_metadata: dict[str, Any],
    historical_prices: dict[str, Any],
    as_of: datetime.date | None = None,
) -> dict[str, Any]:
    """Summarize look-through sectors, thematic clusters, and 60d avg correlation."""
    sector_weights = compute_lookthrough_sectors(reports, sector_allocations, ticker_metadata)
    weights_by_sym = {
        str(r.get("symbol") or "").upper(): float(r.get("currentWeight") or 0.0) for r in reports
    }

    top_sectors = sorted(sector_weights.items(), key=lambda item: -item[1])[:4]
    clusters: list[dict[str, Any]] = []
    for cluster in policy.get("thematicClusters") or []:
        if not isinstance(cluster, dict):
            continue
        label = str(cluster.get("label") or cluster.get("id") or "")
        members = [str(t).upper() for t in (cluster.get("tickers") or [])]
        total_w = sum(weights_by_sym.get(m, 0.0) for m in members)
        clusters.append(
            {
                "label": label,
                "weight": total_w,
                "warn": float(cluster.get("warn", 0.60)),
                "critical": float(cluster.get("critical", 0.75)),
            }
        )

    corr_summary = _compute_avg_correlation(reports, historical_prices, policy, as_of)
    return {
        "topSectors": [{"sector": s, "weight": w} for s, w in top_sectors],
        "clusters": clusters,
        "correlation": corr_summary,
    }


def _compute_avg_correlation(
    reports: list[dict[str, Any]],
    historical_prices: dict[str, Any],
    policy: dict[str, Any],
    as_of: datetime.date | None = None,
) -> dict[str, Any] | None:
    if not historical_prices:
        return None
    corr_cfg = policy.get("correlation") or {}
    lookback = int(corr_cfg.get("lookbackDays", 60))
    min_overlap = int(corr_cfg.get("minOverlapDays", 30))

    series_by_sym: dict[str, dict[str, float]] = {}
    weights: dict[str, float] = {}
    for report in reports:
        sym = str(report.get("symbol") or "").upper()
        w = float(report.get("currentWeight") or 0.0)
        if w <= 0 or sym not in historical_prices:
            continue
        rets = weekday_daily_returns(historical_prices.get(sym), lookback, as_of)
        if len(rets) >= min_overlap:
            series_by_sym[sym] = rets
            weights[sym] = w

    syms = sorted(series_by_sym)
    if len(syms) < 2:
        return None

    weighted_num = 0.0
    weighted_den = 0.0
    for idx, sym_a in enumerate(syms):
        for sym_b in syms[idx + 1 :]:
            res = pearson_correlation(series_by_sym[sym_a], series_by_sym[sym_b], min_overlap)
            if res is None:
                continue
            rho, _n = res
            pw = weights[sym_a] * weights[sym_b]
            weighted_num += pw * rho
            weighted_den += pw

    if weighted_den <= 0:
        return None
    avg_rho = weighted_num / weighted_den
    n_assets = len(syms)
    div_mult = math.sqrt(n_assets / (1.0 + (n_assets - 1) * max(avg_rho, 0.0)))
    return {"avgRho": avg_rho, "sharpeMult": div_mult, "holdings": n_assets, "lookback": lookback}


def build_catalyst_calendar(
    event_flags_data: dict[str, Any],
    upcoming_predictions: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    as_of: datetime.date,
    *,
    window_days: int = 14,
) -> list[dict[str, Any]]:
    """Collect earnings, predictions, and journal review dates due within window_days."""
    items: list[dict[str, Any]] = []
    seen_earnings: set[tuple[str, str]] = set()

    for flag in event_flags_data.get("flags") or []:
        if not isinstance(flag, dict):
            continue
        sym = str(flag.get("ticker") or "").upper()
        kind = flag.get("kind")
        dt = _parse_iso_date(flag.get("date"))
        if not sym or dt is None:
            continue
        days_until = (dt - as_of).days
        if kind == "earnings_upcoming" and 0 <= days_until <= window_days:
            seen_earnings.add((sym, dt.isoformat()))
            items.append(
                {
                    "date": dt.isoformat(),
                    "daysUntil": days_until,
                    "ticker": sym,
                    "kind": "Earnings",
                    "detail": f"Vendor estimate · nextEarningsDate ({days_until}d)",
                }
            )
        elif kind == "review-date" and 0 <= days_until <= window_days:
            items.append(
                {
                    "date": dt.isoformat(),
                    "daysUntil": days_until,
                    "ticker": sym,
                    "kind": "Review",
                    "detail": f"decision_journal review_date ({days_until}d)",
                }
            )

    for sym, cfg in sorted(configs.items()):
        if not isinstance(cfg, dict):
            continue
        disclosures = cfg.get("disclosures")
        for event in disclosures if isinstance(disclosures, list) else []:
            if not valid_disclosure(event) or event["date"] is None:
                continue
            days = (datetime.date.fromisoformat(event["date"]) - as_of).days
            if 0 <= days <= window_days:
                items.append(
                    {
                        "date": event["date"],
                        "daysUntil": days,
                        "ticker": sym,
                        "kind": event["type"],
                        "detail": f"Confirmed · {event['timezone'] or 'timezone unknown'} ({days}d)",
                    }
                )
        market = cfg.get("market") if isinstance(cfg.get("market"), dict) else {}
        dt = _parse_iso_date(market.get("nextEarningsDate")) if isinstance(market, dict) else None
        if dt is None or (sym, dt.isoformat()) in seen_earnings:
            continue
        days_until = (dt - as_of).days
        if 0 <= days_until <= window_days:
            items.append(
                {
                    "date": dt.isoformat(),
                    "daysUntil": days_until,
                    "ticker": sym,
                    "kind": "Earnings",
                    "detail": f"Vendor estimate · nextEarningsDate ({days_until}d)",
                }
            )

    for pred in upcoming_predictions:
        dt = _parse_iso_date(pred.get("target_date"))
        if dt is None:
            continue
        days_due = int(pred.get("days_due") or (dt - as_of).days)
        claim = str(pred.get("claim") or "").strip()
        if len(claim) > 70:
            claim = claim[:67] + "..."
        items.append(
            {
                "date": dt.isoformat(),
                "daysUntil": days_due,
                "ticker": str(pred.get("ticker") or "").upper(),
                "kind": "Prediction",
                "detail": f"`{pred.get('id')}` ({days_due}d): {claim}",
            }
        )

    items.sort(key=lambda item: (item["date"], item["ticker"], item["kind"]))
    return items


def build_screener_highlights(screener_path: Path, *, limit: int = 5) -> list[dict[str, Any]]:
    """Return top NEW + FAT_PITCH candidates from screener_public.json."""
    data = _load_json_dict(screener_path)
    candidates = data.get("candidates")
    if not isinstance(candidates, list):
        return []
    filtered = [
        c
        for c in candidates
        if isinstance(c, dict)
        and str(c.get("trackingStatus") or "") == "NEW"
        and str(c.get("screenBucket") or "") == "FAT_PITCH"
    ]
    filtered.sort(key=lambda c: -float(c.get("compositeScore") or 0.0))
    out: list[dict[str, Any]] = []
    for c in filtered[:limit]:
        raw_metrics = c.get("metrics")
        metrics: dict[str, Any] = raw_metrics if isinstance(raw_metrics, dict) else {}
        out.append(
            {
                "symbol": str(c.get("symbol") or "").upper(),
                "theme": str(c.get("themeBucket") or ""),
                "compositeScore": c.get("compositeScore"),
                "qualityScore": c.get("qualityScore"),
                "valuationScore": c.get("valuationScore"),
                "forwardPE": metrics.get("forwardPE"),
                "drawdownFrom52wHigh": metrics.get("drawdownFrom52wHigh"),
            }
        )
    return out


def build_calibration_pulse(
    configs: dict[str, dict[str, Any]],
    as_of: datetime.date,
    stale_count: int,
) -> dict[str, Any]:
    """Summarize portfolio calibration Brier/BSS and oldest belief_state age."""
    all_preds: list[dict[str, Any]] = []
    open_count = 0
    oldest_sym = ""
    oldest_age = -1
    for sym, cfg in sorted(configs.items()):
        if not isinstance(cfg, dict):
            continue
        for p in manual_forecasts(cfg, sym):
            if p.get("registered_date") and str(p["registered_date"]) > as_of.isoformat():
                continue
            all_preds.append(p)
            if (
                p.get("resolved") is not True
                or str(p.get("resolved_date") or "") > as_of.isoformat()
            ):
                open_count += 1
        belief = cfg.get("belief_state")
        if isinstance(belief, dict):
            dt = _parse_iso_date(belief.get("as_of"))
            if dt is not None:
                age = (as_of - dt).days
                if age > oldest_age:
                    oldest_age = age
                    oldest_sym = sym

    summary = compute_brier_summary(all_preds, as_of=as_of)
    return {
        "resolved": int(summary.get("count") or 0),
        "independentGroups": summary["independentGroups"],
        "open": open_count,
        "overdue": stale_count,
        "brierScore": summary.get("brierScore"),
        "brierSkillScore": summary.get("brierSkillScore"),
        "meanBias": summary.get("meanBias"),
        "oldestThesis": f"{oldest_sym} ({oldest_age}d)" if oldest_age >= 0 else "n/a",
    }


def _format_probs_compact(config: dict[str, Any]) -> str:
    smap = {str(s.get("id") or "").lower(): s for s in _active_scenarios(config)}
    parts: list[str] = []
    for sid in ("bull", "base", "bear"):
        prob = (smap.get(sid) or {}).get("prob")
        if isinstance(prob, (int, float)) and not isinstance(prob, bool):
            parts.append(f"{round(float(prob) * 100)}")
        else:
            return "n/a"
    return "/".join(parts)


def _format_base_path_compact(base_scen: dict[str, Any], horizon: float) -> str:
    raw_growth = base_scen.get("growth")
    growth: dict[str, Any] = raw_growth if isinstance(raw_growth, dict) else {}
    fade = growth.get("epsCagr")
    if not isinstance(fade, (int, float)) or isinstance(fade, bool):
        return "n/a"
    near_cagr, near_years = extract_two_stage_growth(growth, horizon)
    if near_cagr is not None and near_years is not None:
        return f"{near_cagr:+.1%}×{near_years:g}y → {float(fade):+.1%}"
    return f"{float(fade):+.1%}"


def _build_single_parameter_row(
    sym: str,
    cfg: dict[str, Any],
    configs: dict[str, dict[str, Any]],
    policy: dict[str, Any],
    analysis_dir: Path,
    as_of: datetime.date,
    current_weight: float,
    repo_root: Path | None,
) -> dict[str, Any] | None:
    active = _active_scenarios(cfg)
    if not active:
        return None
    smap = {str(s.get("id") or "").lower(): s for s in active}
    base_scen = smap.get("base")
    if base_scen is None:
        return None
    prefs = ((cfg.get("model") or {}).get("preferences")) or {}
    horizon_raw = prefs.get("horizon")
    horizon = (
        float(horizon_raw) if isinstance(horizon_raw, (int, float)) and horizon_raw > 0 else 5.0
    )
    tpeg_eval = evaluate_terminal_peg(cfg)
    metrics = tpeg_eval.get("metrics") or {}
    flags: list[str] = []
    if tpeg_eval.get("status") == "WARN":
        flags.append("TERMINAL_PEG")
    if repo_root is not None and (repo_root / "docs" / "thesis" / f"{sym}.md").is_file():
        md_check = check_thesis_md_scenario_parity(sym, cfg, repo_root=repo_root)
        if md_check.get("status") == "FAIL":
            flags.append("MD_DRIFT")
    try:
        prop = propose_ticker_parameters(
            sym,
            configs,
            {},
            analysis_dir=analysis_dir,
            policy=policy,
            as_of=as_of,
            snapshot_only=True,
        )
        for reason in prop.get("driftReasons") or []:
            if reason == "TERMINAL_PEG_REANCHOR":
                continue
            flags.append(str(reason))
    except (KeyError, ValueError, OSError):
        pass
    dedup_flags = list(dict.fromkeys(flags))
    return {
        "symbol": sym,
        "currentWeight": current_weight,
        "horizon": horizon,
        "probs": _format_probs_compact(cfg),
        "basePath": _format_base_path_compact(base_scen, horizon),
        "baseExitPe": metrics.get("baseExitPe"),
        "terminalPeg": metrics.get("terminalPeg"),
        "terminalPegWarn": tpeg_eval.get("status") == "WARN",
        "warrantedBand": metrics.get("warrantedExitPeBand"),
        "flags": dedup_flags,
    }


def build_parameter_rows(
    reports: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    policy: dict[str, Any],
    analysis_dir: Path,
    as_of: datetime.date,
    *,
    repo_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Build privacy-safe per-ticker scenario parameter and proposal-drift rows."""
    weights = {
        str(r.get("symbol") or "").upper(): float(r.get("currentWeight") or 0.0) for r in reports
    }
    inferred_root = repo_root
    if inferred_root is None and len(analysis_dir.parents) >= 2:
        inferred_root = analysis_dir.parents[1]
    rows: list[dict[str, Any]] = []
    for sym in sorted(
        configs,
        key=lambda s: (-weights.get(s.upper(), 0.0), s.upper()),
    ):
        cfg = configs.get(sym)
        if not isinstance(cfg, dict):
            continue
        row = _build_single_parameter_row(
            sym.upper(),
            cfg,
            configs,
            policy,
            analysis_dir,
            as_of,
            weights.get(sym.upper(), 0.0),
            inferred_root,
        )
        if row is not None:
            rows.append(row)
    return rows


def build_daily_snapshot(
    *,
    reports: list[dict[str, Any]],
    configs: dict[str, dict[str, Any]],
    policy: dict[str, Any],
    sector_allocations: dict[str, Any],
    ticker_metadata: dict[str, Any],
    historical_prices: dict[str, Any],
    performance_series: dict[str, Any],
    event_flags_data: dict[str, Any],
    upcoming_predictions: list[dict[str, Any]],
    stale_predictions: list[dict[str, Any]],
    analysis_dir: Path,
    root_data_dir: Path,
    as_of: datetime.date,
) -> dict[str, Any]:
    """Assemble the complete privacy-safe daily report snapshot."""
    return {
        "performance": build_performance_summary(
            performance_series, root_data_dir / "output" / "ratios.txt", as_of
        ),
        "universe": build_universe_rows(reports, configs, analysis_dir, as_of),
        "parameters": build_parameter_rows(reports, configs, policy, analysis_dir, as_of),
        "riskBudget": build_risk_budget_summary(
            reports, policy, sector_allocations, ticker_metadata, historical_prices, as_of
        ),
        "catalysts": build_catalyst_calendar(
            event_flags_data, upcoming_predictions, configs, as_of
        ),
        "screener": build_screener_highlights(analysis_dir / "screener_public.json"),
        "calibration": build_calibration_pulse(configs, as_of, len(stale_predictions)),
        "freshness": build_freshness_rows(root_data_dir, analysis_dir, as_of),
    }


def _format_risk_ratio_line(series: str, ratios: dict[str, str]) -> str:
    return (
        f"- **Risk Ratios (`{series}`):** Sharpe `{ratios.get('sharpe', 'n/a')}` · "
        f"Sortino `{ratios.get('sortino', 'n/a')}` · PSR(>0) `{ratios.get('psr', 'n/a')}` · "
        f"Beta `{ratios.get('beta', 'n/a')}` · Alpha `{ratios.get('alpha', 'n/a')}` · "
        f"Info Ratio `{ratios.get('infoRatio', 'n/a')}`"
    )


def _render_performance_lines(perf: dict[str, Any]) -> list[str]:
    if not perf or not perf.get("lz"):
        return []
    lz = perf["lz"]
    gspc = perf.get("gspc") or {}
    ratios = perf.get("ratios") or {}
    gspc_ratios = perf.get("gspcRatios") or {}
    lines = [
        f"### Portfolio Performance (`^LZ` as of `{lz['asOf']}`)",
        "",
        "| Series | 1D | WTD | MTD | YTD | Cum | Peak DD |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        (
            f"| `^LZ` | {_fmt_pct(lz.get('ret1d'))} | {_fmt_pct(lz.get('retWtd'))} | "
            f"{_fmt_pct(lz.get('retMtd'))} | {_fmt_pct(lz.get('retYtd'))} | "
            f"{_fmt_pct(lz.get('cumReturn'))} | {_fmt_pct(-abs(lz.get('drawdown', 0.0)))} |"
        ),
    ]
    if gspc:
        lines.append(
            f"| `^GSPC` | {_fmt_pct(gspc.get('ret1d'))} | {_fmt_pct(gspc.get('retWtd'))} | "
            f"{_fmt_pct(gspc.get('retMtd'))} | {_fmt_pct(gspc.get('retYtd'))} | "
            f"{_fmt_pct(gspc.get('cumReturn'))} | {_fmt_pct(-abs(gspc.get('drawdown', 0.0)))} |"
        )
    ratio_lines = [
        _format_risk_ratio_line(label, r)
        for label, r in (("^LZ", ratios), ("^GSPC", gspc_ratios))
        if r
    ]
    if ratio_lines:
        comparison = perf.get("capm") or {}
        lines.extend(["", *ratio_lines])
        if comparison.get("status") == "ok":
            lines.append(
                f"Relative metrics use adjusted SPY through {comparison['end']}. ^GSPC tracks price only."
            )
            interval = comparison["portfolio"]["SPY"].get("alpha95")
            if interval:
                lines.append(
                    f"Portfolio alpha 95% HAC interval [{interval[0]:+.2%}, {interval[1]:+.2%}]"
                )
    lines.append("")
    return lines


def _render_universe_lines(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return []
    lines = [
        "<details>",
        f"<summary>Tracked Universe Board ({len(rows)} tickers)</summary>",
        "",
        "| Ticker | Weight | Target / Cap | Zone | E[CAGR] / Geo | 1D (z) | P(intact) | Hygiene |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        sym = r["symbol"] if r["currentWeight"] > 0 else f"{r['symbol']} (WL)"
        tgt = _fmt_pct(r.get("targetWeight"), signed=False)
        cap = _fmt_pct(r.get("maxWeight"), signed=False, decimals=0)
        cagr = _fmt_pct(r.get("expectedCagr"))
        geo = _fmt_pct(r.get("geometricCagr"))
        move = r.get("latestMove")
        if isinstance(move, dict) and move.get("pctChange") is not None:
            z = move.get("zScore")
            z_s = f"{z:+.1f}σ" if isinstance(z, (int, float)) else "n/a"
            move_str = f"{move['pctChange']:+.1f}% ({z_s})"
        else:
            move_str = "n/a"
        intact_s = _fmt_pct(r.get("intactProb"), signed=False, decimals=0)
        hygiene = ", ".join(r.get("hygieneFlags") or []) or "—"
        lines.append(
            f"| `{sym}` | {_fmt_pct(r['currentWeight'], signed=False)} | {tgt} / {cap} | "
            f"`{r['zone']}` | {cagr} / {geo} | {move_str} | {intact_s} | {hygiene} |"
        )
    lines.extend(["", "</details>", ""])
    return lines


def _render_risk_budget_lines(rb: dict[str, Any]) -> list[str]:
    sectors = rb.get("topSectors") or []
    clusters = rb.get("clusters") or []
    corr = rb.get("correlation")
    if not sectors and not clusters and not corr:
        return []
    lines = ["<details>", "<summary>Risk Budget, Concentration & Correlation</summary>", ""]
    if sectors:
        sec_str = ", ".join(f"{s['sector']} {_fmt_pct(s['weight'], signed=False)}" for s in sectors)
        lines.append(f"- **Top Look-Through Sectors:** {sec_str}")
    for c in clusters:
        lines.append(
            f"- **Cluster `{c['label']}`:** {_fmt_pct(c['weight'], signed=False)} "
            f"(warn {_fmt_pct(c['warn'], signed=False, decimals=0)} / "
            f"crit {_fmt_pct(c['critical'], signed=False, decimals=0)})"
        )
    if isinstance(corr, dict):
        lines.append(
            f"- **{corr['lookback']}d Correlation:** weighted avg r={corr['avgRho']:+.2f}, "
            f"Sharpe multiplier {corr['sharpeMult']:.2f}x ({corr['holdings']} holdings)"
        )
    lines.extend(["", "</details>", ""])
    return lines


def _render_catalyst_lines(catalysts: list[dict[str, Any]]) -> list[str]:
    lines = ["### Upcoming 14-Day Catalysts", ""]
    if not catalysts:
        lines.extend(["No earnings, predictions, or review dates due in the next 14 days.", ""])
        return lines
    lines.extend(["| Date | Ticker | Type | Detail |", "| --- | --- | --- | --- |"])
    for c in catalysts:
        detail = str(c["detail"]).replace("|", "\\|")
        lines.append(f"| `{c['date']}` | `{c['ticker']}` | {c['kind']} | {detail} |")
    lines.append("")
    return lines


def _render_screener_lines(candidates: list[dict[str, Any]]) -> list[str]:
    if not candidates:
        return []
    lines = [
        "<details>",
        f"<summary>Top Screener Fat Pitches ({len(candidates)} NEW)</summary>",
        "",
        "| Ticker | Theme | Composite | Qual / Val | Fwd P/E | 52w DD |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in candidates:
        fpe = f"{c['forwardPE']:.1f}x" if isinstance(c.get("forwardPE"), (int, float)) else "n/a"
        dd = _fmt_pct(c.get("drawdownFrom52wHigh"))
        comp = (
            f"{c['compositeScore']:.1f}"
            if isinstance(c.get("compositeScore"), (int, float))
            else "n/a"
        )
        qual = (
            f"{c['qualityScore']:.0f}" if isinstance(c.get("qualityScore"), (int, float)) else "n/a"
        )
        val = (
            f"{c['valuationScore']:.0f}"
            if isinstance(c.get("valuationScore"), (int, float))
            else "n/a"
        )
        lines.append(
            f"| `{c['symbol']}` | `{c['theme']}` | {comp} | {qual} / {val} | {fpe} | {dd} |"
        )
    lines.extend(["", "</details>", ""])
    return lines


def _render_calibration_and_freshness_lines(
    cal: dict[str, Any],
    freshness: list[dict[str, Any]],
) -> list[str]:
    lines: list[str] = []
    if cal:
        brier = (
            f"{cal['brierScore']:.4f}" if isinstance(cal.get("brierScore"), (int, float)) else "n/a"
        )
        bss = (
            f"{cal['brierSkillScore']:+.3f}"
            if isinstance(cal.get("brierSkillScore"), (int, float))
            else "n/a"
        )
        bias = (
            _fmt_pct(cal.get("meanBias"))
            if isinstance(cal.get("meanBias"), (int, float))
            else "n/a"
        )
        lines.extend(
            [
                "### Calibration & Pipeline Health",
                "",
                (
                    f"- **Predictions:** {cal.get('resolved', 0)} scored manual forecasts · "
                    f"{cal.get('independentGroups', 0)} groups · "
                    f"{cal.get('open', 0)} open · {cal.get('overdue', 0)} overdue · "
                    f"Brier `{brier}` · BSS `{bss}` · Bias `{bias}`"
                ),
                f"- **Oldest Thesis `belief_state`:** `{cal.get('oldestThesis', 'n/a')}`",
                "",
            ]
        )
    if freshness:
        lines.extend(
            ["| Pipeline | Latest | Age | SLA | Status |", "| --- | --- | --- | --- | --- |"]
        )
        for row in freshness:
            age_s = f"{row['ageDays']}d" if row["ageDays"] is not None else "n/a"
            status = "`STALE`" if row["stale"] else "`OK`"
            lines.append(
                f"| {row['source']} | `{row['latest']}` | {age_s} | {row['slaDays']}d | {status} |"
            )
        lines.append("")
    return lines


def _render_parameter_lines(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return []
    flagged = sum(1 for r in rows if r.get("flags"))
    lines = [
        "<details>",
        f"<summary>Scenario Parameters &amp; Proposal Drift ({len(rows)} tickers, {flagged} flagged)</summary>",
        "",
        "| Ticker | H | Probs (B/Ba/Be) | Base Path (S1 → Fade) | Exit P/E (Term PEG) | H-Model Band | Drift / Parity |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        sym = r["symbol"] if r["currentWeight"] > 0 else f"{r['symbol']} (WL)"
        pe = r.get("baseExitPe")
        peg = r.get("terminalPeg")
        if isinstance(pe, (int, float)) and isinstance(peg, (int, float)):
            bang = "!" if r.get("terminalPegWarn") else ""
            pe_str = f"`{pe:.1f}x` (`{peg:.2f}{bang}`)"
        else:
            pe_str = "n/a"
        band = r.get("warrantedBand")
        if isinstance(band, list) and len(band) == 2:
            band_str = f"`{band[0]:.1f}x–{band[1]:.1f}x`"
        else:
            band_str = "n/a"
        drift = ", ".join(r.get("flags") or []) or "—"
        lines.append(
            f"| `{sym}` | `{r['horizon']}y` | `{r['probs']}` | `{r['basePath']}` | "
            f"{pe_str} | {band_str} | {drift} |"
        )
    lines.extend(["", "</details>", ""])
    return lines


def render_daily_snapshot_markdown(snapshot: dict[str, Any]) -> str:
    """Render all daily report sections as clean, privacy-safe Markdown."""
    sections: list[str] = []
    sections.extend(_render_performance_lines(snapshot.get("performance") or {}))
    sections.extend(_render_catalyst_lines(snapshot.get("catalysts") or []))
    sections.extend(_render_universe_lines(snapshot.get("universe") or []))
    sections.extend(_render_parameter_lines(snapshot.get("parameters") or []))
    sections.extend(_render_risk_budget_lines(snapshot.get("riskBudget") or {}))
    sections.extend(_render_screener_lines(snapshot.get("screener") or []))
    sections.extend(
        _render_calibration_and_freshness_lines(
            snapshot.get("calibration") or {},
            snapshot.get("freshness") or [],
        )
    )
    # Strip trailing blank lines and normalize
    return re.sub(r"\n{3,}", "\n\n", "\n".join(sections)).strip()
