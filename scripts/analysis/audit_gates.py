"""Quarterly gate-recalibration & verifier-health audit CLI (scripts/analysis/audit_gates.py).

Read-only, zero-network diagnostic auditing four verification-rot vectors:
1. Static DEFAULT_RISK_FREE_RATE vs. trailing 12M Ken French RF (.agents/state/factors/factors_usa.csv).
2. Calibration scorecard + CALIBRATION_ROT alerts vs. ticker kellyScale settings.
3. Decision-journal directional hit rates & forward returns against 2Y price histories.
4. Static thesis-verifier health & Blind Checker rejection-rate telemetry.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.belief_gap import DEFAULT_RISK_FREE_RATE, load_analysis_universe
from scripts.analysis.calibration_report import build_calibration_report
from scripts.analysis.risk_alerts import (
    DEFAULT_POLICY_PATH,
    evaluate_calibration_alerts,
    load_risk_policy,
)
from scripts.analysis.verify_thesis import (
    DEFAULT_VERDICT_LOG,
    compute_verdict_stats,
    verify_universe,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
DEFAULT_FACTORS_CSV = ROOT / ".agents" / "state" / "factors" / "factors_usa.csv"
DEFAULT_RF_DRIFT_THRESHOLD = 0.015

BULLISH_ACTIONS = frozenset({"BUY", "ADD", "INITIATE", "STRONG BUY", "OPEN_LONG"})
BEARISH_ACTIONS = frozenset({"TRIM", "SELL", "EXIT", "CLOSE_LONG"})


def _load_json_dict(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return raw if isinstance(raw, dict) else None


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def audit_risk_free_rate(
    factors_csv: Path = DEFAULT_FACTORS_CSV,
    *,
    rf_drift_threshold: float = DEFAULT_RF_DRIFT_THRESHOLD,
) -> dict[str, Any]:
    """Compare DEFAULT_RISK_FREE_RATE against trailing 12M compounded Ken French RF."""
    if not factors_csv.is_file():
        return {
            "status": "SKIP",
            "configuredRf": DEFAULT_RISK_FREE_RATE,
            "realizedRf": None,
            "drift": None,
            "monthsUsed": 0,
            "latestMonth": None,
            "detail": f"factor cache absent ({factors_csv}); run `make factor-attribution` offline to populate",
        }

    valid_rows: list[tuple[str, float]] = []
    with factors_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            raw_rf = (row.get("RF") or "").strip()
            month = (row.get("month") or "").strip()
            if not raw_rf or not month:
                continue
            try:
                rf_val = float(raw_rf)
            except ValueError:
                continue
            if math.isfinite(rf_val) and rf_val > -1.0:
                valid_rows.append((month, rf_val))

    if not valid_rows:
        return {
            "status": "SKIP",
            "configuredRf": DEFAULT_RISK_FREE_RATE,
            "realizedRf": None,
            "drift": None,
            "monthsUsed": 0,
            "latestMonth": None,
            "detail": f"no valid RF rows in {factors_csv}",
        }

    tail = valid_rows[-12:]
    if len(tail) == 12:
        compounded = 1.0
        for _m, r in tail:
            compounded *= 1.0 + r
        realized_rf = compounded - 1.0
    else:
        realized_rf = (1.0 + tail[-1][1]) ** 12 - 1.0

    drift = realized_rf - DEFAULT_RISK_FREE_RATE
    status = "WARN" if abs(drift) > rf_drift_threshold else "PASS"
    latest_month = tail[-1][0]
    detail = (
        f"trailing {len(tail)}M annualized RF={realized_rf:.2%} (thru {latest_month}) vs "
        f"DEFAULT_RISK_FREE_RATE={DEFAULT_RISK_FREE_RATE:.2%} (drift={drift:+.2%})"
    )
    return {
        "status": status,
        "configuredRf": DEFAULT_RISK_FREE_RATE,
        "realizedRf": round(realized_rf, 6),
        "drift": round(drift, 6),
        "monthsUsed": len(tail),
        "latestMonth": latest_month,
        "detail": detail,
    }


def audit_calibration_and_kelly(
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    policy_path: Path = DEFAULT_POLICY_PATH,
    *,
    as_of: datetime.date | None = None,
) -> dict[str, Any]:
    """Check portfolio/ticker calibration rot and kellyScale alignment."""
    policy = load_risk_policy(policy_path)
    configs, _fund, _holdings = load_analysis_universe(
        analysis_dir,
        fund_file=root_data_dir / "fund_data.json",
        holdings_file=root_data_dir / "holdings_details.json",
    )
    cal_report = build_calibration_report(
        analysis_dir=analysis_dir,
        root_data_dir=root_data_dir,
        as_of=as_of,
    )
    rot_alerts = evaluate_calibration_alerts(configs, policy)

    cal_cfg = policy.get("calibration") or {}
    rec_scale = float(cal_cfg.get("recommendedKellyScale", 0.35))
    rot_ids = {a["id"] for a in rot_alerts}
    portfolio_rot = "CALIBRATION_ROT:PORTFOLIO" in rot_ids

    kelly_mismatches: list[dict[str, Any]] = []
    for sym, cfg in sorted(configs.items()):
        if not isinstance(cfg, dict):
            continue
        if not (portfolio_rot or f"CALIBRATION_ROT:{sym}" in rot_ids):
            continue
        prefs = (cfg.get("model") or {}).get("preferences") or {}
        k_scale = _finite_float(prefs.get("kellyScale"))
        if k_scale is not None and k_scale > rec_scale + 1e-6:
            kelly_mismatches.append(
                {
                    "ticker": sym,
                    "kellyScale": k_scale,
                    "recommendedKellyScale": rec_scale,
                }
            )

    missing_checkpoints = list(cal_report.get("missingCheckpointHoldings") or [])
    status = "WARN" if (rot_alerts or kelly_mismatches or missing_checkpoints) else "PASS"
    return {
        "status": status,
        "portfolio": cal_report["portfolio"],
        "rotAlerts": rot_alerts,
        "kellyScaleMismatches": kelly_mismatches,
        "missingCheckpointHoldings": missing_checkpoints,
    }


def _parse_history_prices(history_path: Path) -> list[tuple[datetime.date, float]]:
    raw = _load_json_dict(history_path)
    if not raw:
        return []
    out: list[tuple[datetime.date, float]] = []
    for row in raw.get("prices") or []:
        if not isinstance(row, dict):
            continue
        d_str = str(row.get("d") or "")
        close = _finite_float(row.get("c"))
        if not d_str or close is None or close <= 0:
            continue
        try:
            dt = datetime.date.fromisoformat(d_str)
        except ValueError:
            continue
        out.append((dt, close))
    out.sort(key=lambda item: item[0])
    return out


def _find_entry_close(
    prices: list[tuple[datetime.date, float]],
    target: datetime.date,
    *,
    max_lag_days: int = 14,
) -> tuple[int, datetime.date, float] | None:
    for idx, (dt, close) in enumerate(prices):
        if dt >= target:
            if (dt - target).days <= max_lag_days:
                return idx, dt, close
            return None
    return None


def _classify_action_direction(action: str) -> str | None:
    upper = action.strip().upper()
    if upper in BULLISH_ACTIONS:
        return "bullish"
    if upper in BEARISH_ACTIONS:
        return "bearish"
    return None


def _summarize_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"count": 0, "hitRate": None, "avgForwardReturn": None}
    hits = sum(1 for r in rows if r["hit"])
    avg_ret = sum(float(r["forwardReturn"]) for r in rows) / len(rows)
    return {
        "count": len(rows),
        "hitRate": round(hits / len(rows), 4),
        "avgForwardReturn": round(avg_ret, 4),
    }


def _evaluate_journal_entry(
    sym: str,
    entry: dict[str, Any],
    prices: list[tuple[datetime.date, float]],
) -> tuple[dict[str, Any] | None, str | None]:
    action = str(entry.get("action") or "").strip().upper()
    direction = _classify_action_direction(action)
    if direction is None:
        return None, "neutral"
    try:
        j_date = datetime.date.fromisoformat(str(entry.get("date") or ""))
    except ValueError:
        return None, "bad_date"

    found = _find_entry_close(prices, j_date)
    if found is None or found[0] >= len(prices) - 1:
        return None, "out_of_window"

    idx, entry_dt, entry_close = found
    latest_dt, latest_close = prices[-1]
    fwd_ret = latest_close / entry_close - 1.0
    ret_13w = round(prices[idx + 13][1] / entry_close - 1.0, 4) if idx + 13 < len(prices) else None
    ret_26w = round(prices[idx + 26][1] / entry_close - 1.0, 4) if idx + 26 < len(prices) else None
    hit = fwd_ret > 0 if direction == "bullish" else fwd_ret < 0
    return (
        {
            "ticker": sym,
            "date": j_date.isoformat(),
            "action": action,
            "direction": direction,
            "entryPriceDate": entry_dt.isoformat(),
            "entryClose": entry_close,
            "latestPriceDate": latest_dt.isoformat(),
            "latestClose": latest_close,
            "forwardReturn": round(fwd_ret, 4),
            "return13w": ret_13w,
            "return26w": ret_26w,
            "hit": hit,
        },
        None,
    )


def audit_journal_outcomes(analysis_dir: Path = DEFAULT_ANALYSIS_DIR) -> dict[str, Any]:
    """Evaluate directional hit rates of decision_journal actions against 2Y price histories."""
    configs, _fund, _holdings = load_analysis_universe(analysis_dir)
    evaluated: list[dict[str, Any]] = []
    skipped_neutral = 0
    skipped_window = 0

    for sym, cfg in sorted(configs.items()):
        if not isinstance(cfg, dict):
            continue
        prices = _parse_history_prices(analysis_dir / f"{sym}.history.json")
        for entry in cfg.get("decision_journal") or []:
            if not isinstance(entry, dict):
                continue
            row, skip_reason = _evaluate_journal_entry(sym, entry, prices)
            if row is not None:
                evaluated.append(row)
            elif skip_reason == "neutral":
                skipped_neutral += 1
            elif skip_reason == "out_of_window":
                skipped_window += 1

    bull_rows = [r for r in evaluated if r["direction"] == "bullish"]
    bear_rows = [r for r in evaluated if r["direction"] == "bearish"]
    return {
        "evaluatedCount": len(evaluated),
        "skippedNeutral": skipped_neutral,
        "skippedOutOfWindow": skipped_window,
        "overall": _summarize_group(evaluated),
        "bullish": _summarize_group(bull_rows),
        "bearish": _summarize_group(bear_rows),
        "entries": evaluated,
    }


def audit_verifier_health(
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    repo_root: Path = ROOT,
    verdict_log: Path = DEFAULT_VERDICT_LOG,
) -> dict[str, Any]:
    """Summarize static thesis-verifier status and Blind Checker verdict telemetry."""
    universe_report = verify_universe(
        analysis_dir=analysis_dir,
        root_data_dir=root_data_dir,
        repo_root=repo_root,
        use_git_diff=False,
    )
    verdict_stats = compute_verdict_stats(verdict_log)
    failing_tickers = [
        {"ticker": t["ticker"], "hardFailures": t["hardFailures"], "warnings": t["warnings"]}
        for t in universe_report["tickers"]
        if not t["passed"]
    ]
    has_issue = bool(failing_tickers) or bool(verdict_stats["loosenessWarning"])
    return {
        "status": "WARN" if has_issue else "PASS",
        "staticPassed": universe_report["passed"],
        "hardFailureCount": universe_report["hardFailureCount"],
        "warningCount": universe_report["warningCount"],
        "failingTickers": failing_tickers,
        "verdictStats": verdict_stats,
    }


def run_gate_audit(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    repo_root: Path = ROOT,
    policy_path: Path = DEFAULT_POLICY_PATH,
    factors_csv: Path = DEFAULT_FACTORS_CSV,
    verdict_log: Path = DEFAULT_VERDICT_LOG,
    rf_drift_threshold: float = DEFAULT_RF_DRIFT_THRESHOLD,
    as_of: datetime.date | None = None,
) -> dict[str, Any]:
    """Run all quarterly gate-recalibration audits and return structured JSON."""
    today = as_of or datetime.datetime.now(datetime.timezone.utc).date()
    rf_audit = audit_risk_free_rate(factors_csv, rf_drift_threshold=rf_drift_threshold)
    cal_audit = audit_calibration_and_kelly(
        analysis_dir=analysis_dir,
        root_data_dir=root_data_dir,
        policy_path=policy_path,
        as_of=today,
    )
    journal_audit = audit_journal_outcomes(analysis_dir=analysis_dir)
    verifier_audit = audit_verifier_health(
        analysis_dir=analysis_dir,
        root_data_dir=root_data_dir,
        repo_root=repo_root,
        verdict_log=verdict_log,
    )
    warnings_found = any(
        section["status"] == "WARN" for section in (rf_audit, cal_audit, verifier_audit)
    )
    return {
        "asOf": today.isoformat(),
        "clean": not warnings_found,
        "riskFreeRate": rf_audit,
        "calibration": cal_audit,
        "journalOutcomes": journal_audit,
        "verifierHealth": verifier_audit,
    }


def _fmt_pct_or_na(val: float | None, *, signed: bool = False) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}" if signed else f"{val:.1%}"


def format_gate_audit(report: dict[str, Any]) -> str:
    """Format the quarterly gate audit report as concise terminal text."""
    rf = report["riskFreeRate"]
    cal = report["calibration"]
    port = cal["portfolio"]
    jr = report["journalOutcomes"]
    vh = report["verifierHealth"]
    vs = vh["verdictStats"]

    lines = [
        f"=== Quarterly Gate-Recalibration Audit [{report['asOf']}] "
        f"({'CLEAN' if report['clean'] else 'ATTENTION'}) ===",
        f"1. Risk-Free Rate [{rf['status']}]: {rf['detail']}",
        (
            f"2. Calibration & Kelly [{cal['status']}]: resolved={port['count']}, "
            f"Brier={port['brierScore']}, BSS={port['brierSkillScore']}, "
            f"bias={_fmt_pct_or_na(port['meanBias'], signed=True)}, "
            f"rotAlerts={len(cal['rotAlerts'])}, "
            f"kellyMismatches={len(cal['kellyScaleMismatches'])}, "
            f"missingCheckpoints={len(cal['missingCheckpointHoldings'])}"
        ),
        (
            f"3. Journal Outcomes: evaluated={jr['evaluatedCount']} "
            f"(neutral_skipped={jr['skippedNeutral']}, out_of_window={jr['skippedOutOfWindow']}) | "
            f"overall hit={_fmt_pct_or_na(jr['overall']['hitRate'])} "
            f"avgFwd={_fmt_pct_or_na(jr['overall']['avgForwardReturn'], signed=True)} | "
            f"bullish n={jr['bullish']['count']} hit={_fmt_pct_or_na(jr['bullish']['hitRate'])} | "
            f"bearish n={jr['bearish']['count']} hit={_fmt_pct_or_na(jr['bearish']['hitRate'])}"
        ),
        (
            f"4. Verifier & Checker Health [{vh['status']}]: "
            f"staticHardFailures={vh['hardFailureCount']}, warnings={vh['warningCount']}, "
            f"checkerRuns={vs['total']}, rejectionRate={_fmt_pct_or_na(vs['rejectionRate'])}, "
            f"loosenessWarning={vs['loosenessWarning']}"
        ),
    ]
    for item in vh["failingTickers"]:
        lines.append(f"   - {item['ticker']}: hardFailures={','.join(item['hardFailures'])}")
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--policy-path", type=Path, default=DEFAULT_POLICY_PATH)
    parser.add_argument("--factors-csv", type=Path, default=DEFAULT_FACTORS_CSV)
    parser.add_argument("--verdict-log", type=Path, default=DEFAULT_VERDICT_LOG)
    parser.add_argument("--rf-drift-threshold", type=float, default=DEFAULT_RF_DRIFT_THRESHOLD)
    parser.add_argument("--as-of", type=str, default=None)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero (1) if any audit section raises WARN.",
    )
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for quarterly gate-recalibration audit."""
    args = _build_parser().parse_args(argv)
    as_of_date: datetime.date | None = None
    if args.as_of:
        try:
            as_of_date = datetime.date.fromisoformat(args.as_of)
        except ValueError:
            sys.stderr.write(f"Error: invalid --as-of date: {args.as_of}\n")
            return 2

    report = run_gate_audit(
        analysis_dir=args.data_dir,
        root_data_dir=args.root_data_dir,
        repo_root=args.repo_root,
        policy_path=args.policy_path,
        factors_csv=args.factors_csv,
        verdict_log=args.verdict_log,
        rf_drift_threshold=args.rf_drift_threshold,
        as_of=as_of_date,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_gate_audit(report), end="")
    if args.strict and not report["clean"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
