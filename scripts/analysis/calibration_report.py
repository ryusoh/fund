"""Post-Mortem & Calibration Scorecard CLI (scripts/analysis/calibration_report.py).

Read-only, zero-network diagnostic reporting portfolio and per-ticker Brier scores
over independent manual predictions (excluding auto-derived ``checkpoint:*``
echoes by default, surfaced separately via ``checkpointSummary``), Brier Skill
Score vs. naive 0.25 coin-flip baseline, probability-bucket calibration, numeric
forecast errors (modeled_value vs. actual_value), scenario driver falsifier
coverage, and missing scenario EPS checkpoints on held positions.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.belief_gap import load_analysis_universe, resolve_scenario_eps_at_time
from scripts.analysis.prediction_sweeper import scan_predictions

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"

PORTFOLIO_LOW_N_THRESHOLD = 10
TICKER_LOW_N_THRESHOLD = 5
BASELINE_COIN_FLIP_BRIER = 0.25

CALIBRATION_BINS: tuple[tuple[str, float, float], ...] = (
    ("0-25%", 0.0, 0.25),
    ("25-50%", 0.25, 0.50),
    ("50-75%", 0.50, 0.75),
    ("75-100%", 0.75, 1.01),
)


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def is_checkpoint_prediction(pred: Any) -> bool:
    """Return True for auto-derived checkpoint:* scenario EPS predictions."""
    return isinstance(pred, dict) and str(pred.get("id") or "").startswith("checkpoint:")


def _manual_predictions(predictions: list[Any]) -> list[dict[str, Any]]:
    return [p for p in predictions if isinstance(p, dict) and not is_checkpoint_prediction(p)]


def _iso_day(value: Any) -> datetime.date | None:
    if not isinstance(value, str):
        return None
    try:
        day = datetime.date.fromisoformat(value)
    except ValueError:
        return None
    return day if day.isoformat() == value else None


def is_scorable_forecast(pred: dict[str, Any], as_of: datetime.date) -> bool:
    """Require registration before the answer first became public, at day resolution."""
    registered = _iso_day(pred.get("registered_date"))
    available = _iso_day(pred.get("outcome_available_date"))
    resolved = _iso_day(pred.get("resolved_date"))
    if registered is None or available is None or resolved is None:
        return False
    probability = _finite_float(pred.get("probability"))
    return (
        pred.get("resolved") is True
        and registered < available <= resolved <= as_of
        and isinstance(pred.get("outcome"), bool)
        and probability is not None
        and 0.0 <= probability <= 1.0
    )


def _resolved_predictions(
    predictions: list[Any],
    *,
    include_checkpoints: bool = True,
    as_of: datetime.date | None = None,
) -> list[dict[str, Any]]:
    today = as_of or datetime.datetime.now(datetime.timezone.utc).date()
    return [
        p
        for p in predictions
        if isinstance(p, dict)
        and (include_checkpoints or not is_checkpoint_prediction(p))
        and is_scorable_forecast(p, today)
    ]


def _extract_prob_and_outcome(pred: dict[str, Any]) -> tuple[float, float]:
    prob = _finite_float(pred.get("probability"))
    p_val = prob if prob is not None else 0.5
    outcome = 1.0 if pred.get("outcome") in (True, 1) else 0.0
    return p_val, outcome


def _grouped_losses(
    resolved: list[dict[str, Any]],
) -> tuple[int, int, float | None, float | None, float | None]:
    """Give every declared group equal weight. Ungrouped forecasts each have one vote."""
    groups: dict[tuple[str, str], list[tuple[float, float, float]]] = {}
    for i, pred in enumerate(resolved):
        group = pred.get("independenceGroup")
        key = ("group", str(group)) if group else ("single", str(i))
        prob, outcome = _extract_prob_and_outcome(pred)
        error = prob - outcome
        groups.setdefault(key, []).append((error**2, error, outcome))

    def mean(column: int) -> float | None:
        if not groups:
            return None
        return statistics.fmean(
            statistics.fmean(row[column] for row in rows) for rows in groups.values()
        )

    return len(groups), sum(k[0] == "single" for k in groups), mean(0), mean(1), mean(2)


def _log_loss(probability: float, outcome: bool) -> float:
    if probability == (0 if outcome else 1):
        return math.inf
    return -math.log(probability) if outcome else -math.log1p(-probability)


def observed_forecasts(
    symbol: str, predictions: list[dict[str, Any]], origins: dict[str, Any] | None
) -> list[dict[str, Any]]:
    """A claimed earlier date cannot precede the first captured forecast."""
    forecasts = []
    for pred in predictions:
        dated = dict(pred, issuer=symbol)
        if origins is not None:
            origin = origins.get(str(pred.get("id") or "")) or {}
            observed = _iso_day(origin.get("observed"))
            registered = _iso_day(pred.get("registered_date"))
            # Unpublished edits must not inherit a captured forecast's eligibility.
            if (
                "registered" in origin and origin["registered"] != pred.get("registered_date")
            ) or any(
                pred.get(key) != original for key, original in origin.get("fields", {}).items()
            ):
                raise ValueError(f"Registered forecast changed for {symbol} {pred.get('id')}")
            dated["registered_date"] = (
                max(observed, registered).isoformat() if observed and registered else None
            )
        forecasts.append(dated)
    return forecasts


def manual_forecasts(cfg: dict[str, Any], symbol: str = "") -> list[dict[str, Any]]:
    """Guarded configurations require a captured origin even for a dated resolution."""
    return observed_forecasts(
        symbol or cfg.get("symbol", ""),
        _manual_predictions(cfg.get("predictions") or []),
        cfg.get("forecastOrigins"),
    )


def _cluster_losses(groups: list[str], losses: list[float]) -> dict[str, Any]:
    """Disclose sensitivity to cluster size and concentration without assuming independence."""
    grouped: dict[str, list[float]] = {}
    for key, loss in zip(groups, losses, strict=True):
        grouped.setdefault(key, []).append(loss)
    averages = [statistics.fmean(values) for values in grouped.values()]
    return dict(
        clusters=len(averages),
        equalClusterBrier=statistics.fmean(averages) if averages else None,
        worstWithoutOne=(
            (math.fsum(averages) - min(averages)) / (len(averages) - 1)
            if len(averages) > 1
            else None
        ),
    )


def _prior_comparison(scored: list[dict[str, Any]]) -> dict[str, Any]:
    """Use only same-issuer resolutions known strictly before registration."""
    losses: dict[str, list[float]] = {
        "forecastBrier": [],
        "baselineBrier": [],
        "forecastLogLoss": [],
        "baselineLogLoss": [],
    }
    for pred in scored:
        prior = [
            r["outcome"]
            for r in scored
            if r["issuer"] == pred["issuer"] and r["resolved_date"] < pred["registered_date"]
        ]
        if not prior:
            continue
        baseline = (1 + sum(prior)) / (2 + len(prior))
        outcome = pred["outcome"]
        for model, prob in (("forecast", pred["probability"]), ("baseline", baseline)):
            losses[model + "Brier"].append((prob - outcome) ** 2)
            losses[model + "LogLoss"].append(_log_loss(prob, outcome))
    return {
        "pairs": len(losses["forecastBrier"]),
        "infiniteLogLossCount": losses["forecastLogLoss"].count(math.inf),
        **{k: statistics.mean(v) if v and math.inf not in v else None for k, v in losses.items()},
    }


def calibration_evidence(predictions: list[dict[str, Any]], day: datetime.date) -> dict[str, Any]:
    """Bound the full registered cohort without assuming missing answers are random."""
    scored = _resolved_predictions(predictions, as_of=day, include_checkpoints=False)
    known = [(r["probability"] - r["outcome"]) ** 2 for r in scored]
    unknown = []
    grouped: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for i, pred in enumerate(_manual_predictions(predictions)):
        registered = _iso_day(pred.get("registered_date"))
        prob = _finite_float(pred.get("probability"))
        if not registered or registered > day or prob is None or not 0 <= prob <= 1:
            continue
        group = pred.get("independenceGroup")
        key = ("group", str(group)) if group else ("single", str(i))
        if is_scorable_forecast(pred, day):
            score = (prob - pred["outcome"]) ** 2
            bounds = (score, score)
        else:
            bounds = (prob**2, (1 - prob) ** 2)
            unknown.append(bounds)
        grouped.setdefault(key, []).append(bounds)
    n = len(scored) + len(unknown)
    issuers = {p["issuer"] for p in scored}
    months = {p["outcome_available_date"][:7] for p in scored}
    groups = {p.get("independenceGroup") or p["issuer"] for p in scored}
    return {
        "registered": n,
        "unknown": len(unknown),
        "issuers": len(issuers),
        "disclosureMonths": len(months),
        "driverGroups": len(groups),
        "limitedSupport": min(len(issuers), len(months), len(groups)) < PORTFOLIO_LOW_N_THRESHOLD,
        "registeredGroups": len(grouped),
        "groupedBrierBounds": (
            [
                statistics.fmean(
                    statistics.fmean(select(pair) for pair in rows) for rows in grouped.values()
                )
                for select in (min, max)
            ]
            if grouped
            else None
        ),
        "brierBounds": (
            [
                (math.fsum(known) + math.fsum(select(pair) for pair in unknown)) / n
                for select in (min, max)
            ]
            if n
            else None
        ),
        "clusterSensitivity": dict(
            issuer=_cluster_losses([r["issuer"] for r in scored], known),
            disclosureMonth=_cluster_losses(
                [r["outcome_available_date"][:7] for r in scored], known
            ),
            driver=_cluster_losses(
                [r.get("independenceGroup") or r["issuer"] for r in scored], known
            ),
        ),
        "priorIssuerRate": _prior_comparison(scored),
    }


def compute_brier_summary(
    predictions: list[Any],
    *,
    low_n_threshold: int = TICKER_LOW_N_THRESHOLD,
    include_checkpoints: bool = False,
    as_of: datetime.date | None = None,
) -> dict[str, Any]:
    """Compute Brier score, Brier Skill Score, mean bias and observed event frequency.

    Auto-derived ``checkpoint:*`` predictions are excluded by default so headline
    calibration reflects genuine independent forecasts rather than scenario echoes.
    """
    resolved = _resolved_predictions(
        predictions, include_checkpoints=include_checkpoints, as_of=as_of
    )
    n, ungrouped, brier, bias, outcome = _grouped_losses(resolved)
    losses = [_log_loss(p["probability"], p["outcome"]) for p in resolved]
    # Hoeffding bound for the mean of independent [0,1] group losses.
    interval = None
    if brier is not None:
        radius = math.sqrt(math.log(2 / 0.05) / (2 * n))
        interval = [max(0.0, brier - radius), min(1.0, brier + radius)]
    return {
        "count": len(resolved),
        "logLoss": statistics.mean(losses) if losses and math.inf not in losses else None,
        "infiniteLogLossCount": losses.count(math.inf),
        "independentGroups": n,
        "ungroupedCount": ungrouped,
        "brierScore": round(brier, 4) if brier is not None else None,
        "brier95IfIndependent": interval,
        "brierSkillScore": (
            round(1.0 - brier / BASELINE_COIN_FLIP_BRIER, 4) if brier is not None else None
        ),
        "meanBias": round(bias, 4) if bias is not None else None,
        "eventRate": round(outcome, 4) if outcome is not None else None,
        "lowSample": n < low_n_threshold,
    }


def compute_calibration_buckets(resolved: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group resolved predictions into probability buckets for reliability diagnostics."""
    buckets: list[dict[str, Any]] = []
    for label, lo, hi in CALIBRATION_BINS:
        items = [p for p in resolved if lo <= _extract_prob_and_outcome(p)[0] < hi]
        n, _, brier, bias, actual = _grouped_losses(items)
        buckets.append(
            {
                "bucket": label,
                "count": len(items),
                "independentGroups": n,
                "avgPredicted": (
                    round(actual + bias, 4) if actual is not None and bias is not None else None
                ),
                "actualRate": round(actual, 4) if actual is not None else None,
                "brierScore": round(brier, 4) if brier is not None else None,
            }
        )
    return buckets


def signed_surprises(
    predictions: list[dict[str, Any]], *, as_of: datetime.date | None = None
) -> list[float]:
    """Equal weight per independent group. Positive means better than forecast."""
    groups: dict[tuple[str, str], list[float]] = {}
    for i, pred in enumerate(
        _resolved_predictions(predictions, include_checkpoints=False, as_of=as_of)
    ):
        sign = {"bullish": 1, "bearish": -1}.get(str(pred.get("direction")).lower())
        if sign is None:
            continue
        group = pred.get("independenceGroup")
        key = ("group", str(group)) if group else ("single", str(i))
        error = sign * (float(pred["outcome"]) - float(pred["probability"]))
        groups.setdefault(key, []).append(error)
    return [statistics.fmean(values) for values in groups.values()]


def directional_summary(errors: list[float], threshold: int) -> dict[str, Any]:
    """Positive signed surprises indicate outcomes better than expected."""
    return dict(
        groups=len(errors),
        meanSurprise=statistics.fmean(errors) if errors else None,
        missedUpside=sum(x > 0 for x in errors),
        missedDownside=sum(x < 0 for x in errors),
        lowSample=len(errors) < threshold,
    )


def extract_numeric_forecast_errors(
    ticker: str, predictions: list[Any], *, as_of: datetime.date | None = None
) -> list[dict[str, Any]]:
    """Compute signed percentage forecast errors for numeric predictions."""
    rows: list[dict[str, Any]] = []
    for pred in _resolved_predictions(predictions, as_of=as_of):
        modeled = _finite_float(pred.get("modeled_value"))
        actual = _finite_float(pred.get("actual_value"))
        if modeled is None or actual is None or modeled == 0:
            continue
        rows.append(
            {
                "ticker": ticker,
                "id": str(pred.get("id") or ""),
                "modeledValue": modeled,
                "actualValue": actual,
                "unit": pred.get("unit"),
                "errorPct": round((actual - modeled) / abs(modeled), 4),
            }
        )
    return rows


def _effective_eps(config: dict[str, Any]) -> float | None:
    prefs = (config.get("model") or {}).get("preferences") or {}
    overrides = prefs.get("overrides") or {}
    ov_eps = _finite_float(overrides.get("eps"))
    if ov_eps is not None and ov_eps > 0:
        return ov_eps
    mkt_eps = _finite_float((config.get("market") or {}).get("eps"))
    return mkt_eps if mkt_eps is not None and mkt_eps > 0 else None


def audit_driver_reconciliation(ticker: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Cross-check scenario driver falsifiers and implied EPS vs. scenario growth."""
    preds_by_id = {
        str(p.get("id")): p
        for p in (config.get("predictions") or [])
        if isinstance(p, dict) and p.get("id")
    }
    prefs = (config.get("model") or {}).get("preferences") or {}
    horizon = _finite_float(prefs.get("horizon")) or 5.0
    eff_eps = _effective_eps(config)

    rows: list[dict[str, Any]] = []
    for scen in config.get("scenarios") or []:
        if not isinstance(scen, dict) or not isinstance(scen.get("drivers"), dict):
            continue
        drivers = scen["drivers"]
        falsifiers = [str(f) for f in (drivers.get("falsifiers") or [])]
        open_ids: list[str] = []
        resolved_ids: list[str] = []
        missing_ids: list[str] = []
        for fid in falsifiers:
            pred = preds_by_id.get(fid)
            if pred is None:
                missing_ids.append(fid)
            elif pred.get("resolved") is True:
                resolved_ids.append(fid)
            else:
                open_ids.append(fid)

        derived_eps = _finite_float(drivers.get("derivedEps"))
        driver_horizon = _finite_float(drivers.get("horizonYears"))
        eff_horizon = (
            driver_horizon if (driver_horizon is not None and driver_horizon > 0) else horizon
        )
        scenario_eps: float | None = None
        eps_drift_pct: float | None = None
        if eff_eps is not None and eff_horizon > 0:
            raw_scen_eps = resolve_scenario_eps_at_time(
                eff_eps,
                scen.get("growth"),
                eff_horizon,
                horizon,
            )
            if raw_scen_eps is not None:
                scenario_eps = round(raw_scen_eps, 4)
                if derived_eps is not None and scenario_eps > 0:
                    eps_drift_pct = round((derived_eps - scenario_eps) / scenario_eps, 4)

        rows.append(
            {
                "ticker": ticker,
                "scenarioId": str(scen.get("id") or ""),
                "asOf": drivers.get("asOf"),
                "derivedEps": derived_eps,
                "scenarioEps": scenario_eps,
                "epsDriftPct": eps_drift_pct,
                "falsifierCount": len(falsifiers),
                "openFalsifiers": len(open_ids),
                "resolvedFalsifiers": len(resolved_ids),
                "missingFalsifierIds": missing_ids,
            }
        )
    return rows


def find_missing_checkpoint_holdings(
    configs: dict[str, dict[str, Any]],
    holdings: dict[str, Any],
) -> list[str]:
    """Return held tickers that have zero checkpoint:* predictions."""
    missing: list[str] = []
    for sym in sorted(holdings):
        cfg = configs.get(sym)
        if not isinstance(cfg, dict):
            continue
        preds = cfg.get("predictions") or []
        has_checkpoint = any(
            isinstance(p, dict) and str(p.get("id") or "").startswith("checkpoint:") for p in preds
        )
        if not has_checkpoint:
            missing.append(sym)
    return missing


def build_calibration_report(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    ticker: str | None = None,
    as_of: datetime.date | None = None,
) -> dict[str, Any]:
    """Build full post-mortem calibration report across the tracked universe."""
    today = as_of or datetime.datetime.now(datetime.timezone.utc).date()
    configs, _fund, holdings = load_analysis_universe(
        analysis_dir,
        fund_file=root_data_dir / "fund_data.json",
        holdings_file=root_data_dir / "holdings_details.json",
    )
    stale_preds, _upcoming = scan_predictions(data_dir=analysis_dir, as_of=today)
    overdue_by_ticker: dict[str, int] = {}
    for item in stale_preds:
        sym = str(item.get("ticker") or "").upper()
        overdue_by_ticker[sym] = overdue_by_ticker.get(sym, 0) + 1

    symbols = [ticker.upper()] if ticker else sorted(configs)
    all_predictions: list[dict[str, Any]] = []
    cohort: list[dict[str, Any]] = []
    all_checkpoints: list[dict[str, Any]] = []
    per_ticker: list[dict[str, Any]] = []
    numeric_errors: list[dict[str, Any]] = []
    driver_audits: list[dict[str, Any]] = []

    excluded = 0
    for sym in symbols:
        cfg = configs.get(sym)
        if not isinstance(cfg, dict):
            continue
        raw_preds = cfg.get("predictions") or []
        preds = [
            p
            for p in raw_preds
            if isinstance(p, dict)
            and (_iso_day(p.get("registered_date")) or datetime.date.min) <= today
        ]
        raw_manual = [
            r
            for r in observed_forecasts(sym, _manual_predictions(preds), cfg.get("forecastOrigins"))
            if (_iso_day(r.get("registered_date")) or today) <= today
        ]
        cohort.extend(raw_manual)
        ckpt_preds = [p for p in preds if is_checkpoint_prediction(p)]
        manual_preds = _resolved_predictions(raw_manual, as_of=today)
        unverified = sum(
            p.get("resolved") is True and (_iso_day(p.get("resolved_date")) or today) <= today
            for p in raw_manual
        ) - len(manual_preds)
        excluded += unverified
        signed = signed_surprises(manual_preds, as_of=today)
        all_predictions.extend(manual_preds)
        all_checkpoints.extend(ckpt_preds)
        summary = compute_brier_summary(
            manual_preds, low_n_threshold=TICKER_LOW_N_THRESHOLD, as_of=today
        )
        resolved_count = int(summary["count"])
        ckpt_resolved = len(
            _resolved_predictions(ckpt_preds, include_checkpoints=True, as_of=today)
        )
        per_ticker.append(
            {
                "symbol": sym,
                "directional": directional_summary(signed, TICKER_LOW_N_THRESHOLD),
                "totalPredictions": len(raw_manual),
                "excludedResolutions": unverified,
                "resolved": resolved_count,
                "open": len(raw_manual) - resolved_count - unverified,
                "checkpointTotal": len(ckpt_preds),
                "checkpointResolved": ckpt_resolved,
                "overdue": overdue_by_ticker.get(sym, 0),
                **summary,
            }
        )
        numeric_errors.extend(extract_numeric_forecast_errors(sym, manual_preds, as_of=today))
        driver_audits.extend(audit_driver_reconciliation(sym, cfg))

    portfolio_summary = compute_brier_summary(
        all_predictions, low_n_threshold=PORTFOLIO_LOW_N_THRESHOLD, as_of=today
    )
    checkpoint_summary = {
        "total": len(all_checkpoints),
        **compute_brier_summary(
            all_checkpoints,
            low_n_threshold=PORTFOLIO_LOW_N_THRESHOLD,
            include_checkpoints=True,
            as_of=today,
        ),
    }
    buckets = compute_calibration_buckets(all_predictions)
    filtered_holdings = (
        {ticker.upper(): holdings[ticker.upper()]}
        if ticker and ticker.upper() in holdings
        else ({} if ticker else holdings)
    )
    missing_checkpoints = find_missing_checkpoint_holdings(configs, filtered_holdings)

    return {
        "asOf": today.isoformat(),
        "tickerFilter": ticker.upper() if ticker else None,
        "portfolio": portfolio_summary,
        "evidence": calibration_evidence(cohort, today),
        "directional": directional_summary(
            signed_surprises(all_predictions, as_of=today), PORTFOLIO_LOW_N_THRESHOLD
        ),
        "excludedResolutions": excluded,
        "checkpointSummary": checkpoint_summary,
        "buckets": buckets,
        "perTicker": per_ticker,
        "numericForecastErrors": numeric_errors,
        "driverReconciliation": driver_audits,
        "missingCheckpointHoldings": missing_checkpoints,
    }


def _fmt_num(val: float | None, fmt: str = ".4f") -> str:
    return format(val, fmt) if val is not None else "n/a"


def _fmt_pct(val: float | None, signed: bool = False) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}" if signed else f"{val:.1%}"


def format_calibration_report(report: dict[str, Any]) -> str:
    """Format a human-readable calibration and post-mortem report."""
    port = report["portfolio"]
    evidence = report["evidence"]
    comparison = evidence["priorIssuerRate"]
    loss = "infinite" if port["infiniteLogLossCount"] else _fmt_num(port["logLoss"])
    low_note = (
        f" [low-N: {port['independentGroups']} < {PORTFOLIO_LOW_N_THRESHOLD} resolved groups]"
        if port["lowSample"]
        else ""
    )
    ckpt = report.get("checkpointSummary") or {}
    ckpt_line = (
        f"Auto checkpoints (excluded from Brier): total={ckpt.get('total', 0)} | "
        f"resolved={ckpt.get('count', 0)}"
    )
    lines = [
        f"=== Calibration & Post-Mortem Report [{report['asOf']}] ===",
        (
            f"Portfolio (manual): resolved={port['count']} | Brier={_fmt_num(port['brierScore'])} | "
            f"BSS={_fmt_num(port['brierSkillScore'], '+.3f')} | "
            f"Bias={_fmt_pct(port['meanBias'], signed=True)} | "
            f"EventRate={_fmt_pct(port['eventRate'])}{low_note}"
        ),
        f"Equal-weight groups={port['independentGroups']} (ungrouped forecasts={port['ungroupedCount']}) "
        f"95% Brier bounds assuming independence={port['brier95IfIndependent']}",
        f"Excluded manual resolutions (unverified, invalid or after cutoff): {report['excludedResolutions']}",
        f"Per-forecast log loss={loss} | prior issuer rate (add-one smoothed) pairs={comparison['pairs']} | "
        f"paired Brier={_fmt_num(comparison['forecastBrier'])} vs {_fmt_num(comparison['baselineBrier'])}",
        f"Registered={evidence['registered']} | unknown={evidence['unknown']} | issuers={evidence['issuers']} | "
        f"driver groups={evidence['driverGroups']} | disclosure months={evidence['disclosureMonths']}",
        f"Full cohort by group ({evidence['registeredGroups']}) Brier bounds={evidence['groupedBrierBounds']}",
        ckpt_line,
        "",
        "Probability Buckets:",
        f"{'BUCKET':<10} {'N':>4} {'AVG_P':>8} {'ACTUAL':>8} {'BRIER':>8}",
    ]
    for b in report["buckets"]:
        lines.append(
            f"{b['bucket']:<10} {b['count']:>4} {_fmt_pct(b['avgPredicted']):>8} "
            f"{_fmt_pct(b['actualRate']):>8} {_fmt_num(b['brierScore']):>8}"
        )

    lines.extend(
        [
            "",
            "Per-Ticker Breakdown:",
            f"{'SYM':<6} {'RES':>4} {'OPEN':>5} {'OVR':>4} {'BRIER':>8} {'BIAS':>8}",
        ]
    )
    for row in report["perTicker"]:
        lines.append(
            f"{row['symbol']:<6} {row['resolved']:>4} {row['open']:>5} {row['overdue']:>4} "
            f"{_fmt_num(row['brierScore']):>8} {_fmt_pct(row['meanBias'], signed=True):>8}"
        )

    if direction := report.get("directional"):
        lines.append(
            f"Favorable surprise {_fmt_pct(direction['meanSurprise'],signed=True)} "
            f"across {direction['groups']} independent groups | "
            f"missed upside {direction['missedUpside']}, downside {direction['missedDownside']}"
            + (" (limited sample)" if direction["lowSample"] else "")
        )
    if report["numericForecastErrors"]:
        lines.extend(["", "Numeric Forecast Errors:"])
        for err in report["numericForecastErrors"]:
            unit = f" {err['unit']}" if err.get("unit") else ""
            lines.append(
                f"  - {err['ticker']} {err['id']}: modeled {err['modeledValue']}{unit} "
                f"vs actual {err['actualValue']}{unit} ({err['errorPct']:+.1%})"
            )

    if report["driverReconciliation"]:
        lines.extend(["", "Driver Reconciliation:"])
        for drv in report["driverReconciliation"]:
            missing = (
                f" | missing={','.join(drv['missingFalsifierIds'])}"
                if drv["missingFalsifierIds"]
                else ""
            )
            lines.append(
                f"  - {drv['ticker']} [{drv['scenarioId']}] (asOf={drv['asOf'] or 'n/a'}): "
                f"driverEPS={_fmt_num(drv['derivedEps'], '.2f')} vs "
                f"scenEPS={_fmt_num(drv['scenarioEps'], '.2f')} "
                f"({_fmt_pct(drv['epsDriftPct'], signed=True)}) | "
                f"falsifiers open={drv['openFalsifiers']} resolved={drv['resolvedFalsifiers']}{missing}"
            )

    if report["missingCheckpointHoldings"]:
        lines.extend(["", "Holdings Missing checkpoint:* Predictions:"])
        for sym in report["missingCheckpointHoldings"]:
            lines.append(
                f"  - {sym}: run `venv/bin/python -m scripts.analysis.scenario_checkpoints --ticker {sym}`"
            )

    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--ticker", type=str, default=None)
    parser.add_argument("--as-of", type=str, default=None)
    parser.add_argument("--json", action="store_true", help="Emit JSON report.")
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

    report = build_calibration_report(
        analysis_dir=args.data_dir,
        root_data_dir=args.root_data_dir,
        ticker=args.ticker,
        as_of=as_of_date,
    )
    if args.ticker and not report["perTicker"]:
        sys.stderr.write(f"Error: ticker {args.ticker.upper()} not found in {args.data_dir}\n")
        return 1

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_calibration_report(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
