"""Deterministic thesis verification gate & checker verdict telemetry.

Evaluates hard thesis-update invariants (scenario probability sum, driver EPS
reconciliation & falsifier linkage, active checkpoint coverage on held tickers,
evidence-backed scenario edits, SEC confirm-pass confidence, immutability of
risk_policy.json and position caps, and provenance/privacy hygiene) plus
calibration overconfidence warnings and local checker verdict statistics.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import re
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis import annual_plan, burn_in, exit_pe_history
from scripts.analysis.belief_gap import (
    _active_scenarios,
    evaluate_scenario_consensus_gap,
    evaluate_terminal_peg,
    infer_position_tier,
    load_analysis_universe,
    resolve_scenario_eps_at_time,
)
from scripts.analysis.calibration_report import (
    _effective_eps,
    compute_brier_summary,
)
from scripts.analysis.calibration_report import signed_surprises as _signed_surprises
from scripts.analysis.guidance_calibration import evaluate_guidance_calibration
from scripts.analysis.provenance import (
    find_social_source_url,
    is_bare_homepage_url,
    scan_forbidden_keys,
    scan_social_source_text,
    validate_artifact_path,
    validate_thesis_commit,
)
from scripts.analysis.research_challenge import live_value
from scripts.analysis.scenario_checkpoints import build_checkpoints, fiscal_ends
from scripts.analysis.valuation_inputs import evidence_dir
from scripts.utils import strict_json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
DEFAULT_RISK_POLICY_PATH = DEFAULT_ANALYSIS_DIR / "risk_policy.json"
DEFAULT_VERDICT_LOG = ROOT / ".agents" / "state" / "checker_verdicts.jsonl"

DEFAULT_DRIFT_THRESHOLD = 0.05
DEFAULT_DRIVER_ARITH_THRESHOLD = 0.02
DEFAULT_SEC_CONFIRM_THRESHOLD = 0.60
DEFAULT_BIAS_WARN_THRESHOLD = 0.15
DEFAULT_LOOSENESS_MIN_RUNS = 5
DEFAULT_SHOCK_LOOKBACK_DAYS = 7
CHECKPOINT_PROB_DRIFT_TOL = 0.01
CHECKPOINT_EPS_DRIFT_TOL = 0.10

VALID_VERDICTS = frozenset({"PASS", "REVISE", "REJECT"})
VALID_DIRECTIONS = frozenset({"bullish", "bearish", "neutral"})
NONE_GATE_TOKENS = frozenset({"none", "n/a", "na", "-"})
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ANNUAL_CHECKPOINT_RE = re.compile(r"^checkpoint:([^:]+):fy(\d{4}):([^:]+)$")
CIRCULAR_SOURCE_RE = re.compile(r"(data/analysis/[^/\s]+\.json\b|\bdecision_journal\b)", re.I)
SAFE_GIT_REF_RE = re.compile(r"^[A-Za-z0-9._/^~@-]+$")
SEC_CONFIRM_RE = re.compile(
    r"(?:confirm(?:ed)?\s*pass|verify)[^\d]{0,16}(\d+(?:\.\d+)?)\s*(%?)",
    re.IGNORECASE,
)
THESIS_SCENARIO_HEADING_RE = re.compile(
    r"^###\s+(?:4\.\d+\s+)?(Bull|Base|Bear)\b",
    re.IGNORECASE,
)
MD_SECTION_BREAK_RE = re.compile(r"^#{1,3}\s+")
SEC_CONFIRM_FORWARD_RE = re.compile(
    r"\b("
    r"nearTermCagr|epsCagr|exitPe|derivedEps|"
    r"driver build|bottom-up driver|"
    r"supports raising|supports lowering|"
    r"re-?anchor|re-?underwrit\w*|"
    r"FY\d{2,4}E"
    r")\b",
    re.IGNORECASE,
)
THESIS_FIELD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("prob", re.compile(r"`prob`\s*:\s*(-?\d+(?:\.\d+)?)")),
    ("epsCagr", re.compile(r"`growth\.epsCagr`\s*:\s*(-?\d+(?:\.\d+)?)")),
    ("exitPe", re.compile(r"`valuation\.exitPe`\s*:\s*(-?\d+(?:\.\d+)?)")),
    ("exitCashPerShare", re.compile(r"`valuation\.exitCashPerShare`\s*:\s*(-?\d+(?:\.\d+)?)")),
)
THESIS_RATIONALE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("epsCagr", re.compile(r"EPS CAGR rationale\s*\(\s*`?(-?\d+(?:\.\d+)?)(%)?`?\s*\)", re.I)),
    ("exitPe", re.compile(r"Exit PE rationale\s*\(\s*`?(-?\d+(?:\.\d+)?)[x×]?`?\s*\)", re.I)),
)


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def _positive_float(value: Any) -> float | None:
    val = _finite_float(value)
    return val if val is not None and val > 0 else None


def _load_json_dict(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = strict_json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        return None
    return data if isinstance(data, dict) else None


def _make_check(gate: str, status: str, severity: str, detail: str) -> dict[str, Any]:
    return {
        "gate": gate,
        "status": status,
        "severity": severity,
        "detail": detail,
    }


def _validated_ref(base_ref: str) -> str:
    ref = base_ref.strip()
    if not ref or ref.startswith("-") or not SAFE_GIT_REF_RE.match(ref):
        raise ValueError(f"Unsafe or invalid git ref: {base_ref!r}")
    return ref


def _resolve_base(repo_root: Path, base_ref: str) -> str:
    """Pin the comparison commit before interpreting absent files as new tickers."""
    ref = _validated_ref(base_ref)
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise ValueError(f"Cannot resolve git base {ref!r}: {exc}") from exc
    sha = proc.stdout.strip()
    if proc.returncode or not re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha):
        raise ValueError(f"Cannot resolve git base {ref!r} to a commit")
    return sha


def load_git_file(
    rel_path: str,
    base_ref: str,
    repo_root: Path = ROOT,
) -> str | None:
    """Read a file from git history safely without shell expansion."""
    ref = _validated_ref(base_ref)
    clean_rel = Path(rel_path).as_posix().lstrip("/")
    if not clean_rel or clean_rel.startswith("-") or ".." in Path(clean_rel).parts:
        raise ValueError(f"Unsafe relative path: {rel_path!r}")

    proc = subprocess.run(
        ["git", "show", f"{ref}:{clean_rel}"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else None


def parse_evidence_jsonl(raw: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse non-empty JSONL lines into records plus parse error descriptions."""
    records: list[dict[str, Any]] = []
    errors: list[str] = []
    for idx, line in enumerate(raw.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = strict_json.loads(stripped)
        except json.JSONDecodeError as exc:
            errors.append(f"evidence line {idx}: invalid JSON ({exc})")
            continue
        if not isinstance(obj, dict):
            errors.append(f"evidence line {idx}: expected JSON object")
            continue
        records.append(obj)
    return records, errors


def _load_git_json(
    rel_path: str,
    base_ref: str,
    repo_root: Path = ROOT,
) -> dict[str, Any] | None:
    raw = load_git_file(rel_path, base_ref, repo_root=repo_root)
    if raw is None:
        return None
    parsed = strict_json.loads(raw)
    return parsed if isinstance(parsed, dict) else None


def check_scenario_prob_sum(config: dict[str, Any]) -> dict[str, Any]:
    """Verify scenario probabilities are valid numbers in [0, 1] summing to 1.0."""
    scenarios = config.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        return _make_check("SCENARIO_PROB_SUM", "FAIL", "HARD", "missing or empty scenarios list")

    if all(
        isinstance(s, dict) and str(s.get("name") or "").upper().startswith("RETIRED")
        for s in scenarios
    ):
        return _make_check(
            "SCENARIO_PROB_SUM",
            "SKIP",
            "HARD",
            "all scenarios marked RETIRED",
        )

    total = 0.0
    for idx, scen in enumerate(scenarios):
        if not isinstance(scen, dict):
            return _make_check(
                "SCENARIO_PROB_SUM",
                "FAIL",
                "HARD",
                f"scenario[{idx}] is not a dict",
            )
        prob = _finite_float(scen.get("prob"))
        if prob is None or prob < 0.0 or prob > 1.0:
            return _make_check(
                "SCENARIO_PROB_SUM",
                "FAIL",
                "HARD",
                f"scenario {scen.get('id') or idx} has invalid prob={scen.get('prob')!r}",
            )
        total += prob

    if abs(total - 1.0) > 1e-4:
        return _make_check(
            "SCENARIO_PROB_SUM",
            "FAIL",
            "HARD",
            f"scenario probabilities sum to {total:.4f} (expected 1.0)",
        )
    return _make_check(
        "SCENARIO_PROB_SUM",
        "PASS",
        "HARD",
        f"{len(scenarios)} scenarios sum to {total:.4f}",
    )


def parse_thesis_md_scenarios(raw_md: str) -> dict[str, dict[str, float]]:
    """Extract Bull/Base/Bear prob, growth.epsCagr, and valuation.exitPe from thesis Markdown."""
    parsed: dict[str, dict[str, float]] = {}
    current_id: str | None = None
    for line in raw_md.splitlines():
        heading = THESIS_SCENARIO_HEADING_RE.match(line)
        if heading:
            current_id = heading.group(1).lower()
            parsed.setdefault(current_id, {})
            continue
        if MD_SECTION_BREAK_RE.match(line):
            current_id = None
            continue
        if current_id is None:
            continue
        bucket = parsed[current_id]
        for field_name, pattern in THESIS_FIELD_PATTERNS:
            if field_name in bucket:
                continue
            match = pattern.search(line)
            if match:
                bucket[field_name] = float(match.group(1))
    return parsed


def _compare_md_scenario(
    sid: str,
    ticker: str,
    json_scen: dict[str, Any],
    md_fields: dict[str, float],
) -> list[str]:
    raw_growth = json_scen.get("growth")
    raw_val = json_scen.get("valuation")
    growth: dict[str, Any] = raw_growth if isinstance(raw_growth, dict) else {}
    val: dict[str, Any] = raw_val if isinstance(raw_val, dict) else {}
    json_values = {
        "prob": _finite_float(json_scen.get("prob")),
        "epsCagr": _finite_float(growth.get("epsCagr")),
        "exitPe": _finite_float(val.get("exitPe")),
        "exitCashPerShare": _finite_float(val.get("exitCashPerShare")),
    }
    mismatches: list[str] = []
    for field_name, json_val in json_values.items():
        if json_val is None:
            continue
        if field_name not in md_fields:
            mismatches.append(f"[{sid}].{field_name} missing in {ticker}.md")
        elif abs(md_fields[field_name] - json_val) > 1e-4:
            mismatches.append(
                f"[{sid}].{field_name} md={md_fields[field_name]:g} != json={json_val:g}"
            )
    return mismatches


def parse_thesis_md_rationales(raw_md: str) -> dict[str, dict[str, float]]:
    """Extract EPS CAGR / Exit PE rationale labels from thesis Markdown prose."""
    parsed: dict[str, dict[str, float]] = {}
    current_id: str | None = None
    for line in raw_md.splitlines():
        heading = THESIS_SCENARIO_HEADING_RE.match(line)
        if heading:
            current_id = heading.group(1).lower()
            parsed.setdefault(current_id, {})
            continue
        if MD_SECTION_BREAK_RE.match(line):
            current_id = None
            continue
        if current_id is None:
            continue
        bucket = parsed[current_id]
        for field_name, pattern in THESIS_RATIONALE_PATTERNS:
            if field_name in bucket:
                continue
            match = pattern.search(line)
            if match:
                val = float(match.group(1))
                if field_name == "epsCagr" and match.group(2) == "%":
                    val /= 100.0
                bucket[field_name] = val
    return parsed


def check_thesis_md_rationale_parity(
    ticker: str,
    config: dict[str, Any],
    *,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Warn when scenario rationale labels in docs/thesis/<SYM>.md drift from JSON."""
    sym = ticker.upper()
    thesis_path = repo_root / "docs" / "thesis" / f"{sym}.md"
    if not thesis_path.is_file():
        return _make_check(
            "THESIS_MD_RATIONALE_PARITY",
            "SKIP",
            "WARN",
            f"no docs/thesis/{sym}.md present",
        )
    rationales = parse_thesis_md_rationales(thesis_path.read_text(encoding="utf-8"))
    if not any(rationales.values()):
        return _make_check(
            "THESIS_MD_RATIONALE_PARITY",
            "SKIP",
            "WARN",
            "no rationale labels found",
        )
    json_by_id = {
        str(scen.get("id") or "").strip().lower(): scen
        for scen in (config.get("scenarios") or [])
        if isinstance(scen, dict) and scen.get("id")
    }
    mismatches: list[str] = []
    for sid, labels in rationales.items():
        scen = json_by_id.get(sid)
        if not scen:
            continue
        raw_growth = scen.get("growth")
        raw_val = scen.get("valuation")
        growth: dict[str, Any] = raw_growth if isinstance(raw_growth, dict) else {}
        val: dict[str, Any] = raw_val if isinstance(raw_val, dict) else {}
        expected = {
            "epsCagr": _finite_float(growth.get("epsCagr")),
            "exitPe": _finite_float(val.get("exitPe")),
        }
        for field_name, md_val in labels.items():
            json_val = expected[field_name]
            if json_val is not None and abs(md_val - json_val) > 1e-4:
                mismatches.append(f"[{sid}].{field_name} rationale={md_val:g} != json={json_val:g}")
    if mismatches:
        return _make_check("THESIS_MD_RATIONALE_PARITY", "WARN", "WARN", "; ".join(mismatches))
    return _make_check(
        "THESIS_MD_RATIONALE_PARITY",
        "PASS",
        "WARN",
        f"rationale labels match docs/thesis/{sym}.md",
    )


def check_thesis_md_scenario_parity(
    ticker: str,
    config: dict[str, Any],
    *,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Verify Bull/Base/Bear scenario parameters in docs/thesis/<SYM>.md match JSON."""
    sym = ticker.upper()
    thesis_path = repo_root / "docs" / "thesis" / f"{sym}.md"
    if not thesis_path.is_file():
        return _make_check(
            "THESIS_MD_SCENARIO_PARITY",
            "SKIP",
            "HARD",
            f"no docs/thesis/{sym}.md present",
        )

    md_scenarios = parse_thesis_md_scenarios(thesis_path.read_text(encoding="utf-8"))
    json_by_id = {
        str(scen.get("id") or "").strip().lower(): scen
        for scen in (config.get("scenarios") or [])
        if isinstance(scen, dict) and scen.get("id")
    }
    target_ids = [
        sid for sid in json_by_id if sid in {"bull", "base", "bear"} or sid in md_scenarios
    ]
    if not target_ids and not md_scenarios:
        return _make_check("THESIS_MD_SCENARIO_PARITY", "SKIP", "HARD", "no comparable scenarios")

    mismatches: list[str] = []
    for sid in target_ids:
        if sid not in md_scenarios:
            mismatches.append(f"[{sid}] missing in {sym}.md")
        else:
            mismatches.extend(_compare_md_scenario(sid, sym, json_by_id[sid], md_scenarios[sid]))
    for sid in md_scenarios:
        if sid not in json_by_id:
            mismatches.append(f"[{sid}] in {sym}.md missing in {sym}.json")

    if mismatches:
        return _make_check("THESIS_MD_SCENARIO_PARITY", "FAIL", "HARD", "; ".join(mismatches))
    return _make_check(
        "THESIS_MD_SCENARIO_PARITY",
        "PASS",
        "HARD",
        f"{len(target_ids)} scenario(s) match docs/thesis/{sym}.md",
    )


def check_scenario_monotonicity(config: dict[str, Any]) -> dict[str, Any]:
    """Verify active scenarios have valid domains and Bear <= Base <= Bull ordering."""
    active = _active_scenarios(config)
    if not active:
        return _make_check("SCENARIO_MONOTONICITY", "SKIP", "HARD", "no active scenarios")
    issues: list[str] = []
    for idx, scen in enumerate(active):
        sid = str(scen.get("id") or idx)
        _, g, pe = _extract_scenario_nums(scen)
        if g is None or g <= -1.0:
            issues.append(f"{sid}.epsCagr invalid ({g!r})")
        if pe is None or pe <= 0.0:
            issues.append(f"{sid}.exitPe invalid ({pe!r})")
    smap = _scenario_map(config)
    ordered = [smap[k] for k in ("bear", "base", "bull") if k in smap]
    for prev_s, next_s in zip(ordered, ordered[1:], strict=False):
        prev_id, next_id = str(prev_s.get("id")), str(next_s.get("id"))
        _, pg, ppe = _extract_scenario_nums(prev_s)
        _, ng, npe = _extract_scenario_nums(next_s)
        if pg is not None and ng is not None and ng < pg - 1e-9:
            issues.append(f"{prev_id}.epsCagr {pg:+.1%} > {next_id}.epsCagr {ng:+.1%}")
        if ppe is not None and npe is not None and npe < ppe - 1e-9:
            issues.append(f"{prev_id}.exitPe {ppe:.1f}x > {next_id}.exitPe {npe:.1f}x")
    if issues:
        return _make_check("SCENARIO_MONOTONICITY", "FAIL", "HARD", "; ".join(issues))
    return _make_check("SCENARIO_MONOTONICITY", "PASS", "HARD", "Bear <= Base <= Bull verified")


def _check_driver_arithmetic(
    scen_id: str,
    drivers: dict[str, Any],
    derived_eps: float | None,
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    if _positive_float(drivers.get("horizonYears")) is None:
        checks.append(
            _make_check(
                "DRIVER_HORIZON_IMPLICIT",
                "WARN",
                "WARN",
                f"[{scen_id}] drivers.horizonYears omitted (defaults to model horizon)",
            )
        )
    rev_build = drivers.get("revenueBuild")
    net_margin = _finite_float(drivers.get("netMargin"))
    shares_m = _positive_float(drivers.get("sharesM"))
    if (
        isinstance(rev_build, list)
        and rev_build
        and net_margin is not None
        and shares_m is not None
        and derived_eps is not None
    ):
        vals = [_finite_float(leg.get("valueB")) for leg in rev_build if isinstance(leg, dict)]
        if vals and all(v is not None for v in vals):
            total_b = sum(v for v in vals if v is not None)
            recomp = (total_b * net_margin) / (shares_m / 1000.0)
            drift = (derived_eps - recomp) / recomp if recomp > 0 else 0.0
            status = "FAIL" if abs(drift) > DEFAULT_DRIVER_ARITH_THRESHOLD else "PASS"
            checks.append(
                _make_check(
                    "DRIVER_ARITHMETIC",
                    status,
                    "HARD",
                    f"[{scen_id}] derivedEps={derived_eps:.2f} vs recomputed={recomp:.2f} ({drift:+.1%})",
                )
            )
    return checks


def _check_single_driver_block(
    scen: dict[str, Any],
    preds_by_id: dict[str, dict[str, Any]],
    eff_eps: float | None,
    default_horizon: float,
    drift_threshold: float,
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    scen_id = str(scen.get("id") or "unknown")
    drivers = scen["drivers"]

    falsifiers = [str(f) for f in (drivers.get("falsifiers") or [])]
    missing = [fid for fid in falsifiers if fid not in preds_by_id]
    if missing:
        checks.append(
            _make_check(
                "DRIVER_FALSIFIER_MISSING",
                "FAIL",
                "HARD",
                f"[{scen_id}] missing falsifier prediction IDs: {', '.join(missing)}",
            )
        )

    derived_eps = _positive_float(drivers.get("derivedEps"))
    checks.extend(_check_driver_arithmetic(scen_id, drivers, derived_eps))
    growth = _as_dict(scen.get("growth"))
    cagr = _finite_float(growth.get("epsCagr"))
    horizon = _positive_float(drivers.get("horizonYears")) or default_horizon
    if derived_eps is None or cagr is None or eff_eps is None:
        return checks

    scenario_eps = resolve_scenario_eps_at_time(eff_eps, growth, horizon, default_horizon)
    if scenario_eps is None or scenario_eps <= 0:
        return checks
    drift = (derived_eps - scenario_eps) / scenario_eps
    detail = (
        f"[{scen_id}] driverEPS={derived_eps:.2f} vs scenEPS={scenario_eps:.2f} "
        f"(horizon={horizon:g}y, drift={drift:+.1%}, threshold=+-{drift_threshold:.1%})"
    )
    status = "FAIL" if abs(drift) > drift_threshold else "PASS"
    checks.append(_make_check("DRIVER_EPS_DRIFT", status, "HARD", detail))
    return checks


def check_driver_reconciliation(
    config: dict[str, Any],
    *,
    drift_threshold: float = DEFAULT_DRIFT_THRESHOLD,
) -> list[dict[str, Any]]:
    """Verify driver-implied EPS vs scenario EPS drift and falsifier ID linkage."""
    preds_by_id = {
        str(p.get("id")): p
        for p in (config.get("predictions") or [])
        if isinstance(p, dict) and p.get("id")
    }
    prefs = (config.get("model") or {}).get("preferences") or {}
    default_horizon = _positive_float(prefs.get("horizon")) or 5.0
    eff_eps = _effective_eps(config)

    checks: list[dict[str, Any]] = []
    try:
        if burn_in.rebuild(dict(config)):
            checks.append(
                _make_check(
                    "BURN_IN_RECONCILIATION",
                    "FAIL",
                    "HARD",
                    "stale equipment, tax, cash or earnings projection; resync the forecast",
                )
            )
    except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
        checks.append(_make_check("BURN_IN_RECONCILIATION", "FAIL", "HARD", str(exc)))
    has_drivers = False
    for scen in config.get("scenarios") or []:
        if not isinstance(scen, dict) or not isinstance(scen.get("drivers"), dict):
            continue
        has_drivers = True
        checks.extend(
            _check_single_driver_block(
                scen,
                preds_by_id,
                eff_eps,
                default_horizon,
                drift_threshold,
            )
        )

    if not has_drivers:
        return [
            _make_check(
                "DRIVER_EPS_DRIFT",
                "SKIP",
                "HARD",
                "no scenario drivers block present",
            )
        ]
    return checks


def check_holding_checkpoints(
    ticker: str,
    config: dict[str, Any],
    *,
    is_held: bool,
) -> dict[str, Any]:
    """Verify held tickers maintain at least one unresolved checkpoint:* prediction."""
    if not is_held:
        return _make_check(
            "HOLDING_CHECKPOINT_COVERAGE",
            "SKIP",
            "HARD",
            f"{ticker} is a watchlist ticker (not currently held)",
        )

    preds = config.get("predictions") or []
    active_checkpoints = [
        str(p.get("id"))
        for p in preds
        if isinstance(p, dict)
        and str(p.get("id") or "").startswith("checkpoint:")
        and p.get("resolved") is not True
    ]
    if active_checkpoints:
        return _make_check(
            "HOLDING_CHECKPOINT_COVERAGE",
            "PASS",
            "HARD",
            f"{len(active_checkpoints)} active checkpoint(s): {', '.join(active_checkpoints)}",
        )
    return _make_check(
        "HOLDING_CHECKPOINT_COVERAGE",
        "FAIL",
        "HARD",
        (
            f"{ticker} is held with 0 active checkpoint:* predictions; run "
            f"`venv/bin/python -m scripts.analysis.scenario_checkpoints --ticker {ticker}`"
        ),
    )


def _scenario_signature(
    config: dict[str, Any],
) -> list[tuple[Any, ...]]:
    sig: list[tuple[Any, ...]] = []
    for scen in config.get("scenarios") or []:
        if not isinstance(scen, dict):
            continue
        raw_growth = scen.get("growth")
        raw_val = scen.get("valuation")
        growth: dict[str, Any] = raw_growth if isinstance(raw_growth, dict) else {}
        val: dict[str, Any] = raw_val if isinstance(raw_val, dict) else {}
        sig.append(
            (
                str(scen.get("id") or ""),
                _finite_float(scen.get("prob")),
                _finite_float(growth.get("epsCagr")),
                _finite_float(val.get("exitPe")),
                _finite_float(growth.get("firstYearEps")),
                _finite_float(growth.get("nearTermCagr")),
                _finite_float(growth.get("nearTermYears")),
                _finite_float(val.get("exitCashPerShare")),
                growth.get("interimEps"),
            )
        )
    return sig


def _is_valid_active_evidence(rec: dict[str, Any]) -> bool:
    if rec.get("valid_to") is not None:
        return False
    date_val = str(rec.get("date") or "")
    if not ISO_DATE_RE.match(date_val):
        return False
    claim = rec.get("claim")
    source_url = rec.get("source_url")
    if not isinstance(claim, str) or not claim.strip():
        return False
    if not isinstance(source_url, str) or not source_url.strip():
        return False
    if rec.get("direction") not in VALID_DIRECTIONS:
        return False
    strength = _finite_float(rec.get("strength"))
    return strength is not None and 0.0 <= strength <= 1.0


def _is_sec_evidence(rec: dict[str, Any]) -> bool:
    source = str(rec.get("source_url") or "").lower()
    return "sec.gov" in source or "filings workspace" in source


def _extract_sec_confidence(rec: dict[str, Any]) -> float | None:
    explicit = _finite_float(rec.get("confirm_confidence"))
    if explicit is not None:
        return explicit / 100.0 if explicit > 1.0 else explicit

    claim = str(rec.get("claim") or "")
    matches = SEC_CONFIRM_RE.findall(claim)
    if not matches:
        return None
    best: float | None = None
    for raw_num, pct_mark in matches:
        val = float(raw_num)
        if pct_mark or val > 1.0:
            val /= 100.0
        if 0.0 <= val <= 1.0 and (best is None or val > best):
            best = val
    return best


def _checkpoint_expected_map(
    config: dict[str, Any],
) -> tuple[dict[str, float], dict[str, dict[str, Any]]]:
    """Return cumulative scenario probabilities and growth dicts keyed by scenario id."""
    prefs = (config.get("model") or {}).get("preferences") or {}
    horizon = _positive_float(prefs.get("horizon")) or 5.0
    valid: list[tuple[str, float, float, dict[str, Any]]] = []
    for idx, scen in enumerate(_active_scenarios(config)):
        prob, g, _ = _extract_scenario_nums(scen)
        if prob is None or g is None or g <= -1.0:
            continue
        growth = _as_dict(scen.get("growth")) or {"epsCagr": g}
        term_mult = resolve_scenario_eps_at_time(1.0, growth, horizon, horizon)
        sort_key = float(term_mult) if term_mult is not None else float((1.0 + g) ** horizon)
        sid = str(scen.get("id") or scen.get("name") or f"s{idx}")
        valid.append((sid, prob, sort_key, growth))
    valid.sort(key=lambda item: item[2])
    total_p = sum(item[1] for item in valid)
    if total_p <= 0:
        return {}, {}
    cum_probs = {
        sid: sum(item[1] for item in valid[i:]) / total_p for i, (sid, _, _, _) in enumerate(valid)
    }
    growths = {sid: growth for sid, _, _, growth in valid}
    return cum_probs, growths


def _annual_parity(config: dict[str, Any]) -> dict[str, Any]:
    gate = "CHECKPOINT_SCENARIO_PARITY"
    try:
        expected = build_checkpoints(dict(config, predictions=[]), datetime.date.min)
        actual = [
            r for r in config.get("predictions", []) if ANNUAL_CHECKPOINT_RE.match(str(r["id"]))
        ]
        by_id = {r["id"]: r for r in actual}
        required = {x["id"] for x in expected}
        active = {r["id"] for r in actual if not r.get("resolved")}
        annual_plan.require(
            expected and len(by_id) == len(actual) and active <= required <= by_id.keys(),
            "Missing or duplicate fiscal IDs",
        )
        for ref in expected:
            p = by_id[ref["id"]]
            if not p.get("resolved"):
                for field in ("claim", "unit", "target_date", "probability", "modeled_value"):
                    annual_plan.require(p.get(field) == ref[field], f"{ref['id']} wrong {field}")
    except (KeyError, ValueError, TypeError, ArithmeticError) as err:
        return _make_check(gate, "FAIL", "HARD", str(err))
    return _make_check(gate, "PASS", "HARD", "Fiscal projections and threshold masses agree")


def check_checkpoint_scenario_parity(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when unresolved annual checkpoint:* entries drift from live scenarios."""
    if config.get("model", {}).get("preferences", {}).get("annualPlan"):
        return _annual_parity(config)
    cum_probs, growths = _checkpoint_expected_map(config)
    if not cum_probs:
        return _make_check("CHECKPOINT_SCENARIO_PARITY", "SKIP", "WARN", "no valid scenarios")
    eff_eps = _effective_eps(config)
    prefs = (config.get("model") or {}).get("preferences") or {}
    horizon = _positive_float(prefs.get("horizon")) or 5.0
    grouped: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    first_year: dict[str, int] = {}
    try:
        ends = fiscal_ends(prefs, horizon)
    except (TypeError, ValueError) as exc:
        return _make_check("CHECKPOINT_SCENARIO_PARITY", "FAIL", "HARD", str(exc))
    for pred in config.get("predictions") or []:
        if not isinstance(pred, dict):
            continue
        match = ANNUAL_CHECKPOINT_RE.match(str(pred.get("id") or ""))
        if not match:
            continue
        sid, year = match.group(3), int(match.group(2))
        first_year[sid] = min(year, first_year.get(sid, year))
        if pred.get("resolved") is not True:
            grouped.setdefault(sid, []).append((year, pred))
    if not grouped:
        return _make_check(
            "CHECKPOINT_SCENARIO_PARITY", "SKIP", "WARN", "no active annual checkpoints"
        )
    issues: list[str] = []
    for sid, items in sorted(grouped.items()):
        if sid not in cum_probs:
            continue
        items.sort(key=lambda pair: pair[0])
        exp_p = cum_probs[sid]
        bad_p = sorted(
            {
                float(p["probability"])
                for _, p in items
                if _finite_float(p.get("probability")) is not None
                and abs(float(p["probability"]) - exp_p) > CHECKPOINT_PROB_DRIFT_TOL
            }
        )
        if bad_p:
            issues.append(f"{sid} prob={bad_p} vs live {exp_p:.2f}")
        for year, pred in items:
            index = year - (ends[0].year if ends else first_year[sid])
            age = horizon - math.ceil(horizon) + 1 + index
            actual = _finite_float(pred.get("modeled_value"))
            if ends and not (0 <= index < len(ends)):
                issues.append(f"{sid} FY{year} outside fiscal calendar")
                continue
            if eff_eps is None or actual is None:
                continue
            expected = resolve_scenario_eps_at_time(eff_eps, growths[sid], age, horizon)
            if expected is None or not math.isclose(
                actual, expected, abs_tol=0.005001, rel_tol=0 if ends else CHECKPOINT_EPS_DRIFT_TOL
            ):
                issues.append(f"{sid} Y{index+1} FY{year} ${actual:.2f} vs live {expected}")
    if issues:
        return _make_check("CHECKPOINT_SCENARIO_PARITY", "WARN", "WARN", "; ".join(issues))
    return _make_check(
        "CHECKPOINT_SCENARIO_PARITY", "PASS", "WARN", "active checkpoints match live scenarios"
    )


def _find_new_evidence_records(
    current_evidence: list[dict[str, Any]],
    baseline_evidence: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    if baseline_evidence is None:
        return list(current_evidence)
    base_len = len(baseline_evidence)
    if len(current_evidence) >= base_len and current_evidence[:base_len] == baseline_evidence:
        return list(current_evidence[base_len:])
    base_keys = {json.dumps(r, sort_keys=True, ensure_ascii=False) for r in baseline_evidence}
    return [
        r
        for r in current_evidence
        if json.dumps(r, sort_keys=True, ensure_ascii=False) not in base_keys
    ]


def _check_new_sec_confirm_records(
    new_active: list[dict[str, Any]],
    sec_confirm_threshold: float,
) -> dict[str, Any] | None:
    sec_records = [r for r in new_active if _is_sec_evidence(r)]
    if not sec_records:
        return None

    low_records: list[str] = []
    for rec in sec_records:
        conf = _extract_sec_confidence(rec)
        if conf is None or conf < sec_confirm_threshold:
            label = f"{rec.get('date')} ({rec.get('source_url')})"
            conf_str = "missing" if conf is None else f"{conf:.2f}"
            low_records.append(f"{label} [confirm={conf_str}]")

    if low_records:
        return _make_check(
            "SEC_CONFIRM_GATE",
            "FAIL",
            "HARD",
            (
                f"SEC evidence below {sec_confirm_threshold:.2f} confirm pass threshold: "
                + "; ".join(low_records)
            ),
        )
    return _make_check(
        "SEC_CONFIRM_GATE",
        "PASS",
        "HARD",
        f"{len(sec_records)} new SEC evidence record(s) cleared >= {sec_confirm_threshold:.2f}",
    )


def _check_sec_confirm_hygiene(new_active: list[dict[str, Any]]) -> dict[str, Any] | None:
    mixed: list[str] = []
    for rec in new_active:
        if not _is_sec_evidence(rec) or _extract_sec_confidence(rec) is None:
            continue
        match = SEC_CONFIRM_FORWARD_RE.search(str(rec.get("claim") or ""))
        if match:
            mixed.append(f"{rec.get('date')} ({match.group(0)})")
    if not mixed:
        return None
    return _make_check(
        "SEC_CONFIRM_HYGIENE",
        "WARN",
        "WARN",
        (
            "SEC confirm_confidence mixes forward modeling inference(s): "
            + "; ".join(mixed)
            + " — split filing facts from scenario judgments"
        ),
    )


def _append_sec_confirm_check(
    checks: list[dict[str, Any]],
    records: list[dict[str, Any]],
    sec_confirm_threshold: float,
) -> None:
    sec_check = _check_new_sec_confirm_records(records, sec_confirm_threshold)
    if sec_check is not None:
        checks.append(sec_check)
    hygiene_check = _check_sec_confirm_hygiene(records)
    if hygiene_check is not None:
        checks.append(hygiene_check)


def _is_circular_evidence(rec: dict[str, Any]) -> bool:
    src = str(rec.get("source_url") or "")
    return bool(CIRCULAR_SOURCE_RE.search(src))


def check_scenario_edit_evidence(
    config: dict[str, Any],
    current_evidence: list[dict[str, Any]],
    *,
    baseline_config: dict[str, Any] | None = None,
    baseline_evidence: list[dict[str, Any]] | None = None,
    sec_confirm_threshold: float = DEFAULT_SEC_CONFIRM_THRESHOLD,
    check_sec_confirm_on_new: bool = False,
) -> list[dict[str, Any]]:
    """Verify scenario edits and new SEC evidence records pass confirmation gates."""
    if baseline_config is None:
        active = [r for r in current_evidence if _is_valid_active_evidence(r)]
        if not active:
            return [
                _make_check(
                    "SCENARIO_EDIT_EVIDENCE",
                    "FAIL",
                    "HARD",
                    "no active valid evidence records present",
                )
            ]
        checks = [
            _make_check(
                "SCENARIO_EDIT_EVIDENCE",
                "PASS",
                "HARD",
                f"static check: {len(active)} active evidence record(s) present",
            )
        ]
        if check_sec_confirm_on_new:
            _append_sec_confirm_check(checks, active, sec_confirm_threshold)
        return checks

    new_active = [
        r
        for r in _find_new_evidence_records(current_evidence, baseline_evidence)
        if _is_valid_active_evidence(r)
    ]
    if _scenario_signature(config) == _scenario_signature(baseline_config):
        checks = [
            _make_check(
                "SCENARIO_EDIT_EVIDENCE",
                "PASS",
                "HARD",
                "no scenario probability, growth or valuation changes vs baseline",
            )
        ]
        _append_sec_confirm_check(checks, new_active, sec_confirm_threshold)
        return checks

    if not new_active:
        return [
            _make_check(
                "SCENARIO_EDIT_EVIDENCE",
                "FAIL",
                "HARD",
                "scenario probability, growth or valuation modified without a new active evidence record",
            )
        ]

    non_circular = [r for r in new_active if not _is_circular_evidence(r)]
    if not non_circular:
        return [
            _make_check(
                "SCENARIO_EDIT_EVIDENCE",
                "FAIL",
                "HARD",
                "scenario edits cite only circular internal sources (data/analysis/*.json or decision_journal)",
            )
        ]

    checks = [
        _make_check(
            "SCENARIO_EDIT_EVIDENCE",
            "PASS",
            "HARD",
            f"scenario edits backed by {len(non_circular)} non-circular active evidence record(s)",
        )
    ]
    if all(str(r.get("direction") or "").strip().lower() == "neutral" for r in non_circular):
        checks.append(
            _make_check(
                "SCENARIO_EVIDENCE_DIRECTION",
                "WARN",
                "WARN",
                "scenario edits backed only by neutral-direction evidence",
            )
        )
    journal = config.get("decision_journal")
    latest_entry = journal[-1] if isinstance(journal, list) and journal else None
    if isinstance(latest_entry, dict) and latest_entry.get("reanchor") is True:
        unincorporated = [
            r
            for r in non_circular
            if str(r.get("direction") or "").strip().lower() in {"bullish", "bearish"}
            and not r.get("incorporated_at")
        ]
        if unincorporated:
            checks.append(
                _make_check(
                    "SCENARIO_EVIDENCE_UNINCORPORATED",
                    "WARN",
                    "WARN",
                    (
                        f"{len(unincorporated)} new directional evidence record(s) lack "
                        "incorporated_at on a re-anchor edit — stamp incorporated_at to "
                        "prevent unintended auto-probability tilt"
                    ),
                )
            )
    _append_sec_confirm_check(checks, new_active, sec_confirm_threshold)
    return checks


def check_risk_policy_immutable(
    current_policy: dict[str, Any] | None,
    baseline_policy: dict[str, Any] | None,
    *,
    allow_edit: bool = False,
) -> dict[str, Any]:
    """Verify data/analysis/risk_policy.json was not modified during thesis work."""
    if allow_edit:
        return _make_check(
            "RISK_POLICY_IMMUTABLE",
            "SKIP",
            "HARD",
            "risk_policy.json edit explicitly allowed via flag",
        )
    if baseline_policy is None:
        return _make_check(
            "RISK_POLICY_IMMUTABLE",
            "SKIP",
            "HARD",
            "no baseline risk_policy.json available for diff",
        )
    if current_policy != baseline_policy:
        return _make_check(
            "RISK_POLICY_IMMUTABLE",
            "FAIL",
            "HARD",
            "data/analysis/risk_policy.json modified; human-owned risk policy must remain untouched",
        )
    return _make_check(
        "RISK_POLICY_IMMUTABLE",
        "PASS",
        "HARD",
        "risk_policy.json unchanged vs baseline",
    )


def _extract_constraints(config: dict[str, Any]) -> tuple[Any, Any]:
    raw_pos = config.get("position")
    pos: dict[str, Any] = raw_pos if isinstance(raw_pos, dict) else {}
    raw_constraints = pos.get("constraints")
    constraints: dict[str, Any] = raw_constraints if isinstance(raw_constraints, dict) else {}
    return constraints.get("minWeight"), constraints.get("maxWeight")


def check_position_cap_immutable(
    config: dict[str, Any],
    baseline_config: dict[str, Any] | None,
    *,
    allow_edit: bool = False,
) -> dict[str, Any]:
    """Verify position.constraints.{minWeight,maxWeight} were not relaxed in thesis work."""
    if allow_edit:
        return _make_check(
            "POSITION_CAP_IMMUTABLE",
            "SKIP",
            "HARD",
            "position cap edit explicitly allowed via flag",
        )
    if baseline_config is None:
        return _make_check(
            "POSITION_CAP_IMMUTABLE",
            "SKIP",
            "HARD",
            "no baseline config available for cap diff",
        )
    curr_caps = _extract_constraints(config)
    base_caps = _extract_constraints(baseline_config)
    if curr_caps != base_caps:
        return _make_check(
            "POSITION_CAP_IMMUTABLE",
            "FAIL",
            "HARD",
            f"position.constraints changed from {base_caps} to {curr_caps}",
        )
    return _make_check(
        "POSITION_CAP_IMMUTABLE",
        "PASS",
        "HARD",
        "position.constraints unchanged vs baseline",
    )


def _collect_journal_provenance_errors(
    config: dict[str, Any],
    repo_root: Path,
) -> list[str]:
    errors: list[str] = []
    journal = config.get("decision_journal")
    if not isinstance(journal, list):
        return errors
    for idx, entry in enumerate(journal):
        if not isinstance(entry, dict):
            continue
        if entry.get("artifact_path") is not None:
            err = validate_artifact_path(entry["artifact_path"], repo_root=repo_root)
            if err:
                errors.append(f"decision_journal[{idx}] {err}")
        if entry.get("thesis_commit") is not None:
            err = validate_thesis_commit(entry["thesis_commit"])
            if err:
                errors.append(f"decision_journal[{idx}] {err}")
    return errors


def _collect_doc_social_hits(
    ticker: str,
    config: dict[str, Any],
    repo_root: Path,
) -> list[str]:
    hits: list[str] = []
    thesis_path = repo_root / "docs" / "thesis" / f"{ticker.upper()}.md"
    if thesis_path.is_file():
        found = scan_social_source_text(thesis_path.read_text(encoding="utf-8"))
        if found:
            hits.append(f"docs/thesis/{ticker.upper()}.md: {', '.join(found)}")

    seen_artifacts: set[str] = set()
    journal = config.get("decision_journal")
    if isinstance(journal, list):
        for entry in journal:
            rel = entry.get("artifact_path") if isinstance(entry, dict) else None
            if not isinstance(rel, str) or not rel or rel in seen_artifacts:
                continue
            seen_artifacts.add(rel)
            if validate_artifact_path(rel, repo_root=repo_root) is None:
                found = scan_social_source_text((repo_root / rel).read_text(encoding="utf-8"))
                if found:
                    hits.append(f"{rel}: {', '.join(found)}")
    return hits


def _collect_evidence_social_hits(evidence_records: list[dict[str, Any]]) -> list[str]:
    hits: list[str] = []
    for idx, rec in enumerate(evidence_records, start=1):
        host = find_social_source_url(rec.get("source_url"))
        if host is not None:
            hits.append(f"evidence[{idx}] source_url host {host!r}")
        claim_hits = scan_social_source_text(str(rec.get("claim") or ""))
        if claim_hits:
            hits.append(f"evidence[{idx}] claim: {', '.join(claim_hits)}")
    return hits


def _check_bare_homepage_urls(
    evidence_records: list[dict[str, Any]],
    baseline_evidence: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    candidates = (
        _find_new_evidence_records(evidence_records, baseline_evidence)
        if baseline_evidence is not None
        else [
            r
            for r in evidence_records
            if _is_valid_active_evidence(r) and r.get("parameter") is not None
        ]
    )
    param_hits: list[str] = []
    plain_hits: list[str] = []
    for rec in candidates:
        if not _is_valid_active_evidence(rec):
            continue
        url = rec.get("source_url")
        if is_bare_homepage_url(url):
            label = f"{url} ({rec.get('date')})"
            if rec.get("parameter") is not None:
                param_hits.append(label)
            else:
                plain_hits.append(label)

    if param_hits:
        return _make_check(
            "EVIDENCE_BARE_HOMEPAGE",
            "FAIL",
            "HARD",
            f"structured parameter evidence uses bare homepage URL(s): {', '.join(param_hits)}",
        )
    if plain_hits:
        return _make_check(
            "EVIDENCE_BARE_HOMEPAGE",
            "WARN",
            "WARN",
            f"new evidence uses bare homepage URL(s): {', '.join(plain_hits)}",
        )
    return _make_check(
        "EVIDENCE_BARE_HOMEPAGE",
        "PASS",
        "WARN",
        "all new/structured evidence source_urls are deep-links",
    )


def check_source_hygiene(
    ticker: str,
    config: dict[str, Any],
    evidence_records: list[dict[str, Any]],
    *,
    baseline_evidence: list[dict[str, Any]] | None = None,
    repo_root: Path = ROOT,
) -> list[dict[str, Any]]:
    """Enforce primary-source hygiene: block social/UGC hosts and bare homepage URLs."""
    social_hits = _collect_evidence_social_hits(evidence_records)
    social_hits.extend(_collect_doc_social_hits(ticker, config, repo_root))
    if social_hits:
        social_check = _make_check(
            "SOURCE_HYGIENE_GUARD",
            "FAIL",
            "HARD",
            f"forbidden social/UGC source reference(s): {'; '.join(social_hits)}",
        )
    else:
        social_check = _make_check(
            "SOURCE_HYGIENE_GUARD",
            "PASS",
            "HARD",
            "zero social/UGC source URLs in evidence, thesis, or linked research docs",
        )
    return [social_check, _check_bare_homepage_urls(evidence_records, baseline_evidence)]


def check_provenance_privacy(
    config: dict[str, Any],
    evidence_records: list[dict[str, Any]],
    *,
    evidence_parse_errors: list[str] | None = None,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Verify no local session keys leaked and all artifact_path/thesis_commit refs resolve."""
    errors = list(evidence_parse_errors or [])
    errors.extend(scan_forbidden_keys(config))
    errors.extend(_collect_journal_provenance_errors(config, repo_root))

    for idx, rec in enumerate(evidence_records, start=1):
        for hit in scan_forbidden_keys(rec):
            errors.append(f"evidence[{idx}] {hit}")
        if rec.get("artifact_path") is not None:
            err = validate_artifact_path(rec["artifact_path"], repo_root=repo_root)
            if err:
                errors.append(f"evidence[{idx}] {err}")

    if errors:
        return _make_check(
            "PROVENANCE_PRIVACY_GUARD",
            "FAIL",
            "HARD",
            "; ".join(errors),
        )
    return _make_check(
        "PROVENANCE_PRIVACY_GUARD",
        "PASS",
        "HARD",
        "zero forbidden local-session keys and all provenance refs valid",
    )


def _weighted_eps_cagr(config: dict[str, Any] | None) -> float | None:
    if not isinstance(config, dict):
        return None
    total = 0.0
    used = 0
    for scen in config.get("scenarios") or []:
        if not isinstance(scen, dict):
            continue
        prob = _finite_float(scen.get("prob"))
        cagr = _finite_float((scen.get("growth") or {}).get("epsCagr"))
        if prob is not None and cagr is not None:
            total += prob * cagr
            used += 1
    return total if used > 0 else None


def check_calibration_overconfidence(
    config: dict[str, Any],
    *,
    baseline_config: dict[str, Any] | None = None,
    bias_warn_threshold: float = DEFAULT_BIAS_WARN_THRESHOLD,
) -> dict[str, Any]:
    """Separate two-sided event calibration from the investment direction of the miss."""
    preds = [p for p in (config.get("predictions") or []) if isinstance(p, dict)]
    summary = compute_brier_summary(preds)
    gate = "CALIBRATION_OVERCONFIDENCE"
    if summary["meanBias"] is None:
        return _make_check(gate, "SKIP", "WARN", "no eligible resolved manual forecasts")

    groups = _signed_surprises(preds)
    signed = round(statistics.fmean(groups), 4) if groups else None
    event = summary["meanBias"]
    detail = (
        f"resolved={summary['count']} Brier={summary['brierScore']:.4f} "
        f"meanBias={event:+.1%} signed groups={len(groups)}"
    )
    if signed is not None:
        detail += f" favorable surprise={signed:+.1%}"
    warn = max(abs(event), abs(signed or 0)) > bias_warn_threshold
    curr_g = _weighted_eps_cagr(config)
    base_g = _weighted_eps_cagr(baseline_config)
    if curr_g is not None and base_g is not None and abs(curr_g - base_g) > 1e-4:
        move = (
            "bullish weighted epsCagr lifted" if curr_g > base_g else "bearish weighted epsCagr cut"
        )
        detail += f"; {move} {base_g:.1%} -> {curr_g:.1%}"
    return _make_check(
        gate, "WARN" if warn else "PASS", "WARN", detail + f" (±{bias_warn_threshold:.1%})"
    )


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _scenario_map(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = config.get("scenarios")
    if not isinstance(raw, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for s in raw:
        if not isinstance(s, dict):
            continue
        if str(s.get("name") or "").upper().startswith("RETIRED"):
            continue
        sid = str(s.get("id") or "").strip().lower()
        if sid:
            out[sid] = s
    return out


def _extract_scenario_nums(
    scen: dict[str, Any] | None,
) -> tuple[float | None, float | None, float | None]:
    if not isinstance(scen, dict):
        return None, None, None
    prob = _finite_float(scen.get("prob"))
    growth = scen.get("growth")
    valuation = scen.get("valuation")
    eps_cagr = _finite_float(growth.get("epsCagr")) if isinstance(growth, dict) else None
    exit_pe = _positive_float(valuation.get("exitPe")) if isinstance(valuation, dict) else None
    return prob, eps_cagr, exit_pe


def _effective_market_eps(market: dict[str, Any], config: dict[str, Any]) -> float | None:
    model = config.get("model")
    prefs = model.get("preferences") if isinstance(model, dict) else None
    overrides = prefs.get("overrides") if isinstance(prefs, dict) else None
    if isinstance(overrides, dict):
        ovr_eps = _positive_float(overrides.get("eps"))
        if ovr_eps is not None:
            return ovr_eps
    return _positive_float(market.get("eps"))


def check_prob_skew_guard(config: dict[str, Any], *, max_skew: float = 0.10) -> dict[str, Any]:
    """Warn when scenario probabilities skew asymmetrically away from symmetric priors."""
    smap = _scenario_map(config)
    p_bull, _, _ = _extract_scenario_nums(smap.get("bull"))
    p_bear, _, _ = _extract_scenario_nums(smap.get("bear"))
    if p_bull is None or p_bear is None:
        return _make_check("PROB_SKEW_GUARD", "SKIP", "WARN", "missing bull or bear probability")
    skew = p_bull - p_bear
    if abs(skew) > max_skew + 1e-9:
        direction = "bull-skewed" if skew > 0 else "bear-skewed"
        return _make_check(
            "PROB_SKEW_GUARD",
            "WARN",
            "WARN",
            (
                f"p_bull={p_bull:.0%} vs p_bear={p_bear:.0%} "
                f"({direction}, |Δ|={abs(skew):.0%} > {max_skew:.0%})"
            ),
        )
    return _make_check(
        "PROB_SKEW_GUARD",
        "PASS",
        "WARN",
        f"p_bull={p_bull:.0%} vs p_bear={p_bear:.0%} within +/-{max_skew:.0%}",
    )


def check_exit_pe_anchor_drift(config: dict[str, Any]) -> dict[str, Any]:
    """Warn on all-scenario multiple compression or Bear exit P/E below net-cash floor."""
    market = _as_dict(config.get("market"))
    smap = _scenario_map(config)
    _, _, bull_pe = _extract_scenario_nums(smap.get("bull"))
    _, _, base_pe = _extract_scenario_nums(smap.get("base"))
    _, _, bear_pe = _extract_scenario_nums(smap.get("bear"))
    price = _positive_float(market.get("price"))
    eff_eps = _effective_market_eps(market, config)
    curr_pe = (price / eff_eps) if (price is not None and eff_eps is not None) else None
    hm = _as_dict(market.get("historicalMultiples"))
    hist_p25 = _positive_float(hm.get("peP25"))
    hist_p75 = _positive_float(hm.get("peP75"))
    hist_p90 = _positive_float(hm.get("peP90"))
    ev = _finite_float(market.get("enterpriseValue"))
    mc = _positive_float(market.get("marketCap"))
    ev_mc = (ev / mc) if (ev is not None and mc is not None) else None

    issues: list[str] = []
    if (
        bull_pe is not None
        and curr_pe is not None
        and bull_pe < curr_pe
        and (hist_p25 is None or bull_pe < hist_p25)
    ):
        p25_note = f" & P25 {hist_p25:.1f}x" if hist_p25 is not None else ""
        issues.append(f"Bull exitPe {bull_pe:.1f}x < curr {curr_pe:.1f}x{p25_note}")
    ceiling = (
        hist_p90 if hist_p90 is not None else (1.25 * hist_p75 if hist_p75 is not None else None)
    )
    if base_pe is not None and ceiling is not None and base_pe > ceiling:
        issues.append(f"Base exitPe {base_pe:.1f}x > hist ceiling {ceiling:.1f}x")
    if bull_pe is not None and hist_p90 is not None and bull_pe > 1.5 * hist_p90:
        issues.append(f"Bull exitPe {bull_pe:.1f}x > 1.5x P90 ({1.5 * hist_p90:.1f}x)")
    if (
        ev_mc is not None
        and ev_mc < 0.75
        and curr_pe is not None
        and bear_pe is not None
        and bear_pe < (1.0 - ev_mc) * curr_pe
    ):
        cash_pe = (1.0 - ev_mc) * curr_pe
        issues.append(
            f"Bear exitPe {bear_pe:.1f}x < net-cash P/E {cash_pe:.1f}x (EV/MC={ev_mc:.2f})"
        )
    if issues:
        return _make_check("EXIT_PE_ANCHOR_DRIFT", "WARN", "WARN", "; ".join(issues))
    return _make_check(
        "EXIT_PE_ANCHOR_DRIFT", "PASS", "WARN", "exit multiples anchored to valuation baseline"
    )


def check_tail_triple_count(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when Bear stacks high probability, negative growth, and <0.5x median multiple."""
    market = _as_dict(config.get("market"))
    hm = _as_dict(market.get("historicalMultiples"))
    hist_med = _positive_float(hm.get("peMedian"))
    smap = _scenario_map(config)
    p_bear, bear_cagr, bear_pe = _extract_scenario_nums(smap.get("bear"))
    if (
        p_bear is not None
        and p_bear >= 0.30 - 1e-9
        and bear_cagr is not None
        and bear_cagr < 0
        and hist_med is not None
        and bear_pe is not None
        and bear_pe < 0.5 * hist_med
    ):
        return _make_check(
            "TAIL_TRIPLE_COUNT",
            "WARN",
            "WARN",
            (
                f"Bear stacks p={p_bear:.0%}, epsCagr={bear_cagr:+.1%}, "
                f"exitPe={bear_pe:.1f}x (< 0.5x med {hist_med:.1f}x)"
            ),
        )
    return _make_check("TAIL_TRIPLE_COUNT", "PASS", "WARN", "no Bear tail triple-counting detected")


def check_bear_floor_optimism(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when a high-vol or negative-GAAP-EPS ticker assumes positive Bear growth and >=20x exit."""
    market = _as_dict(config.get("market"))
    risk = _as_dict(config.get("risk"))
    vol = _positive_float(risk.get("volatility"))
    gaap_eps = _finite_float(market.get("eps"))
    smap = _scenario_map(config)
    _, bear_cagr, bear_pe = _extract_scenario_nums(smap.get("bear"))
    high_risk = (vol is not None and vol > 0.60) or (gaap_eps is not None and gaap_eps <= 0)
    if (
        high_risk
        and bear_cagr is not None
        and bear_cagr > 0
        and bear_pe is not None
        and bear_pe >= 20.0
    ):
        return _make_check(
            "BEAR_FLOOR_OPTIMISM",
            "WARN",
            "WARN",
            f"high-risk Bear floor stays optimistic (epsCagr={bear_cagr:+.1%}, exitPe={bear_pe:.1f}x)",
        )
    return _make_check("BEAR_FLOOR_OPTIMISM", "PASS", "WARN", "Bear floor reflects risk profile")


def _scenario_diff_issues(curr: dict[str, Any], base: dict[str, Any], sid: str) -> list[str]:
    cp, cg, cpe = _extract_scenario_nums(curr)
    bp, bg, bpe = _extract_scenario_nums(base)
    out: list[str] = []
    if cp is not None and bp is not None and abs(cp - bp) >= 0.10 - 1e-9:
        out.append(f"{sid}.prob {bp:.0%}->{cp:.0%}")
    if cg is not None and bg is not None and abs(cg - bg) >= 0.05 - 1e-9:
        out.append(f"{sid}.epsCagr {bg:+.1%}->{cg:+.1%}")
    if cpe is not None and bpe is not None and bpe > 0 and abs(cpe - bpe) / bpe >= 0.25 - 1e-9:
        out.append(f"{sid}.exitPe {bpe:.1f}x->{cpe:.1f}x")
    return out


def check_scenario_consensus_gap(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when Base epsCagr materially diverges from basis-matched FY+1 consensus."""
    res = evaluate_scenario_consensus_gap(config, eps=_effective_eps(config))
    return _make_check("SCENARIO_CONSENSUS_GAP", res["status"], "WARN", res["detail"])


def check_terminal_peg_consistency(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when Base exitPe diverges materially from its Terminal-PEG / H-model FCF band."""
    res = evaluate_terminal_peg(config)
    return _make_check("TERMINAL_PEG_CONSISTENCY", res["status"], "WARN", res["detail"])


def check_rev_horizon_inversion(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when multi-year Base derivedRevenueB sits <= 1.15x Street FY+1 revenue consensus."""
    smap = _scenario_map(config)
    base = _as_dict(smap.get("base"))
    drivers = _as_dict(base.get("drivers"))
    derived_rev_b = _positive_float(drivers.get("derivedRevenueB"))
    horizon = _positive_float(drivers.get("horizonYears"))
    fy1 = _as_dict(_as_dict(_as_dict(config.get("market")).get("consensus")).get("fy1"))
    fy1_rev = _positive_float(fy1.get("revAvg"))
    rev_analysts = _finite_float(fy1.get("revAnalysts"))
    if derived_rev_b is None or horizon is None or horizon < 3.0 or fy1_rev is None:
        return _make_check(
            "REV_HORIZON_INVERSION",
            "SKIP",
            "WARN",
            "missing Base drivers.derivedRevenueB (>=3y) or FY+1 revenue consensus",
        )
    if rev_analysts is not None and rev_analysts < 3:
        return _make_check(
            "REV_HORIZON_INVERSION",
            "SKIP",
            "WARN",
            f"insufficient FY+1 revenue analysts (n={int(rev_analysts)} < 3)",
        )
    fy1_rev_b = fy1_rev / 1e9
    ratio = derived_rev_b / fy1_rev_b
    if ratio <= 1.15:
        return _make_check(
            "REV_HORIZON_INVERSION",
            "WARN",
            "WARN",
            (
                f"Base {horizon:g}y derivedRevenueB ${derived_rev_b:.1f}B is {ratio:.2f}x "
                f"Street FY+1 ${fy1_rev_b:.1f}B (<= 1.15x) — audit for double-counted drag"
            ),
        )
    return _make_check(
        "REV_HORIZON_INVERSION",
        "PASS",
        "WARN",
        f"Base {horizon:g}y derivedRevenueB ${derived_rev_b:.1f}B is {ratio:.2f}x Street FY+1 ${fy1_rev_b:.1f}B",
    )


def check_annual_plan(config: dict[str, Any], previous: dict[str, Any] | None) -> dict[str, Any]:
    try:
        annual_plan.verify(config, previous)
    except (KeyError, ValueError, TypeError, ArithmeticError) as error:
        return _make_check("ANNUAL_PLAN", "FAIL", "HARD", str(error))
    return _make_check("ANNUAL_PLAN", "PASS", "HARD", "No fiscal plan conflict")


def check_base_under_guide(config: dict[str, Any]) -> dict[str, Any]:
    """Compare annual issuer sales guidance only against matching fiscal sales."""
    cal = evaluate_guidance_calibration(config)
    if cal is None or cal.get("cadence") != "FY":
        return _make_check(
            "BASE_UNDER_GUIDE_CHECK", "SKIP", "WARN", "no annual FY guidance_history[] calibration"
        )
    open_g = _as_dict(cal.get("openGuide"))
    if cal.get("regime") == "OVER_PROMISER":
        return _make_check(
            "BASE_UNDER_GUIDE_CHECK",
            "SKIP",
            "WARN",
            f"regime=OVER_PROMISER ({cal.get('shrunkRatio', 1.0):.3f}x); initial guide not treated as floor",
        )
    plan = config.get("model", {}).get("preferences", {}).get("annualPlan", {})
    guide = _positive_float(open_g.get("initialGuideRevB"))
    years = [str(d)[:4] for d in plan.get("ends", [])]
    sales = plan.get("paths", {}).get("base", {}).get("revenueB", [])
    year = str(open_g.get("fiscalYear") or "")
    gate = "BASE_UNDER_GUIDE_CHECK"
    if not guide or year not in years or len(sales) != len(years) or plan.get("currency") != "USD":
        return _make_check(
            gate,
            "WARN" if guide and _scenario_map(config).get("base") else "SKIP",
            "WARN",
            f"Missing comparable FY{year} revenue (USD billions). Review the open sales guide separately from EPS growth.",
        )
    value = _positive_float(sales[years.index(year)])
    if not value:
        return _make_check(gate, "WARN", "WARN", "Invalid forecast sales")
    gap = value / guide - 1
    return _make_check(
        gate,
        "WARN" if gap < -0.02 else "PASS",
        "WARN",
        f"FY{year} Base revenue USD {value:.2f}B vs initial guide {guide:.2f}B ({gap:+.2%})",
    )


def _pe_sample(config: dict[str, Any]) -> dict[str, Any]:
    hm = _as_dict(_as_dict(config.get("market")).get("historicalMultiples"))
    n = _positive_float(hm.get("sampleCount"))
    return hm if n is not None and n.is_integer() and n >= 24 else {}


_EX_INTEREST_EPS_BASES = {"operatingExInterest", "taxedOperating"}
_UNRECONCILED_PE_BASIS_MSG = (
    "ex-interest operating EPS plus explicit exit cash lacks after-tax interest "
    "reconciliation to reported-EPS history"
)


def _has_unreconciled_ex_interest_basis(config: dict[str, Any]) -> bool:
    overrides = _as_dict(
        _as_dict(_as_dict(config.get("model")).get("preferences")).get("overrides")
    )
    if overrides.get("epsBasis") not in _EX_INTEREST_EPS_BASES:
        return False
    return any(
        _as_dict(_as_dict(s).get("valuation")).get("exitCashPerShare") is not None
        for s in config.get("scenarios") or []
    )


def _comparable_exit_pe(
    scenario: dict[str, Any] | None,
    cases: dict[str, Any] | None,
    sid: str,
) -> float | None:
    if (
        isinstance(scenario, dict)
        and isinstance(cases, dict)
        and isinstance(cases.get(sid), dict)
        and _as_dict(scenario.get("valuation")).get("exitCashPerShare") is not None
    ):
        eq_pe = _positive_float(cases[sid].get("equityPe"))
        if eq_pe is not None:
            return eq_pe
    return _extract_scenario_nums(scenario)[2]


def check_exit_pe_below_p25(
    config: dict[str, Any], *, cases: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Warn at the lower quartile itself, independent of the spot P/E."""
    gate = "EXIT_PE_BELOW_P25"
    if _has_unreconciled_ex_interest_basis(config):
        return _make_check(gate, "SKIP", "WARN", _UNRECONCILED_PE_BASIS_MSG)
    hm = _pe_sample(config)
    p25 = _positive_float(hm.get("peP25"))
    base = _comparable_exit_pe(_scenario_map(config).get("base"), cases, "base")
    if p25 is None or base is None:
        return _make_check(gate, "SKIP", "WARN", "need Base, P25 and at least 24 observations")
    detail = f"Base {base:.2f}x vs reported P25 {p25:.2f}x (n={hm['sampleCount']})"
    if base < p25:
        return _make_check(
            gate,
            "WARN",
            "WARN",
            f"{detail}, {1-base/p25:.2%} below. Reconcile earnings basis and fade.",
        )
    return _make_check(gate, "PASS", "WARN", detail)


def _annual_pe_band(config: dict[str, Any]) -> tuple[float, float, float, str] | None:
    """Independent retrospective fiscal closes. Never append to point-in-time prices."""
    history = _as_dict(config.get("exitPeHistory"))
    rows = history.get("annual")
    as_of = _parse_iso_day(_as_dict(config.get("meta")).get("asOf"))
    if not isinstance(rows, list) or len(rows) < 10 or not as_of or not history.get("source"):
        return None
    years: dict[int, float] = {}
    for row in rows:
        item = _as_dict(row)
        year = item.get("year")
        close = _positive_float(item.get("close"))
        eps = _positive_float(item.get("dilutedEps"))
        if (
            type(year) is not int
            or not close
            or not eps
            or year in years
            or not math.isfinite(close / eps)
        ):
            return None
        years[year] = close / eps
    first, last = min(years), max(years)
    if not 1 <= as_of.year - last <= 2 or last - first + 1 != len(years):
        return None
    low, med, high = statistics.quantiles(years.values(), n=4, method="inclusive")
    return low, med, high, f"FY{first}-{last} retrospective diluted P/E (n={len(years)})"


def check_exit_pe_range(
    config: dict[str, Any],
    *,
    annual: bool = False,
    sample: dict[str, Any] | None = None,
    cases: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Test each window separately. Preserve the weekly Base lower-bound gate."""
    gate = "EXIT_PE_ANNUAL_RANGE" if annual else "EXIT_PE_SCENARIO_RANGE"
    if _has_unreconciled_ex_interest_basis(config):
        return _make_check(gate, "SKIP", "WARN", _UNRECONCILED_PE_BASIS_MSG)
    low: float | None
    median: float | None
    high: float | None
    if annual:
        band = _annual_pe_band(config)
        if sample and sample["count"] >= exit_pe_history.MIN_QUANTILE_YEARS and "p25" in sample:
            label = (
                f"observed annual diluted P/E through FY{sample['through']} (n={sample['count']})"
            )
            band = (sample["p25"], sample["median"], sample["p75"], label)
        if band is None:
            return _make_check(
                gate,
                "SKIP",
                "WARN",
                "need 10+ recent consecutive years of sourced positive diluted EPS and prices",
            )
        low, median, high, label = band
    else:
        hm = _pe_sample(config)
        low = _positive_float(hm.get("peP25"))
        median = _positive_float(hm.get("peMedian"))
        high = _positive_float(hm.get("peP75"))
        if not low or not median or not high or not low <= median <= high:
            return _make_check(gate, "SKIP", "WARN", "need ordered reported quartiles and n >= 24")
        label = f"reported P/E (n={hm['sampleCount']})"
    smap = _scenario_map(config)
    bull, base, bear = (
        _comparable_exit_pe(smap.get(k), cases, k) for k in ("bull", "base", "bear")
    )
    issues = []
    if bull is not None and bull < median:
        issues.append(f"Bull {bull:.2f}x below median {median:.2f}x")
    if bear is not None and bear > median:
        issues.append(f"Bear {bear:.2f}x above median {median:.2f}x")
    if base is not None and (base > high or (annual and base < low)):
        issues.append(f"Base {base:.2f}x outside P25-P75 {low:.2f}-{high:.2f}x")
    if issues:
        return _make_check(
            gate,
            "WARN",
            "WARN",
            f"{label}: {'; '.join(issues)}. Reconcile earnings basis, growth duration and reinvestment.",
        )
    if None in (bull, base, bear):
        return _make_check(gate, "SKIP", "WARN", f"{label}, incomplete live scenarios")
    return _make_check(gate, "PASS", "WARN", label)


def check_decision_journal_integrity(config: dict[str, Any]) -> dict[str, Any]:
    """Warn on duplicate or non-chronological decision_journal[] entries."""
    journal = config.get("decision_journal")
    if not isinstance(journal, list) or not journal:
        return _make_check("DECISION_JOURNAL_INTEGRITY", "SKIP", "WARN", "no decision_journal[]")
    seen: set[tuple[str, str, str]] = set()
    dups: list[int] = []
    out_of_order: list[str] = []
    prev_day: datetime.date | None = None
    for idx, entry in enumerate(journal):
        if not isinstance(entry, dict):
            continue
        date_s = str(entry.get("date") or "").strip()
        action_s = str(entry.get("action") or "").strip().upper()
        sit_s = str(entry.get("situation") or "").strip()
        key = (date_s, action_s, sit_s)
        if key in seen:
            dups.append(idx)
        seen.add(key)
        cur_day = _parse_iso_day(date_s)
        if cur_day is not None:
            if prev_day is not None and cur_day < prev_day:
                out_of_order.append(f"[{idx}]{date_s}<{prev_day.isoformat()}")
            prev_day = cur_day
    issues: list[str] = []
    if dups:
        issues.append(f"duplicate entry index(es): {','.join(str(i) for i in dups)}")
    if out_of_order:
        issues.append(f"out-of-order date(s): {','.join(out_of_order)}")
    if issues:
        return _make_check("DECISION_JOURNAL_INTEGRITY", "WARN", "WARN", "; ".join(issues))
    return _make_check(
        "DECISION_JOURNAL_INTEGRITY",
        "PASS",
        "WARN",
        f"{len(journal)} unique chronological decision_journal entry(ies)",
    )


def check_horizon_tier_alignment(
    config: dict[str, Any], policy: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Warn when valuation horizon mismatches the ticker's moat/cap tier."""
    tier = infer_position_tier(config, policy)
    if tier is None:
        return _make_check("HORIZON_TIER_ALIGNMENT", "SKIP", "WARN", "retired or inactive ticker")
    prefs = _as_dict(_as_dict(config.get("model")).get("preferences"))
    horizon = _positive_float(prefs.get("horizon"))
    if horizon is None:
        return _make_check("HORIZON_TIER_ALIGNMENT", "SKIP", "WARN", "missing model horizon")
    if tier in ("core_compounder", "broad_etf"):
        if horizon < 7.0 - 1e-9:
            return _make_check(
                "HORIZON_TIER_ALIGNMENT",
                "WARN",
                "WARN",
                f"{tier} uses {horizon:g}y horizon (recommended 7-10y to avoid 5y multiple-compression cliff)",
            )
        return _make_check(
            "HORIZON_TIER_ALIGNMENT", "PASS", "WARN", f"{tier} horizon {horizon:g}y within 7-10y"
        )
    if horizon > 7.0 + 1e-9:
        return _make_check(
            "HORIZON_TIER_ALIGNMENT",
            "WARN",
            "WARN",
            f"{tier} uses {horizon:g}y horizon (recommended 5-7y for cyclical/probation visibility)",
        )
    return _make_check(
        "HORIZON_TIER_ALIGNMENT", "PASS", "WARN", f"{tier} horizon {horizon:g}y within 3-7y"
    )


def _load_git_ref_before(
    rel_path: str,
    *,
    days: int = DEFAULT_SHOCK_LOOKBACK_DAYS,
    repo_root: Path = ROOT,
) -> str | None:
    clean_rel = Path(rel_path).as_posix().lstrip("/")
    if not clean_rel or clean_rel.startswith("-") or ".." in Path(clean_rel).parts:
        return None
    proc = subprocess.run(
        ["git", "rev-list", "-1", f"--before={days} days ago", "HEAD", "--", clean_rel],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    sha = proc.stdout.strip()
    return sha if proc.returncode == 0 and sha else None


def check_prior_sigma_coverage(config: dict[str, Any]) -> dict[str, Any]:
    """Warn when any active scenario lacks positive prior uncertainty sigmas."""
    missing: list[str] = []
    for scen in _active_scenarios(config):
        sid = str(scen.get("id") or "?")
        growth = _as_dict(scen.get("growth"))
        valuation = _as_dict(scen.get("valuation"))
        if _positive_float(growth.get("epsCagrSigma")) is None:
            missing.append(f"{sid}.epsCagrSigma")
        if _positive_float(valuation.get("exitPeSigma")) is None:
            missing.append(f"{sid}.exitPeSigma")
        if (
            growth.get("nearTermCagr") is not None
            and _positive_float(growth.get("nearTermCagrSigma")) is None
        ):
            missing.append(f"{sid}.nearTermCagrSigma")
    if missing:
        return _make_check(
            "PRIOR_SIGMA_MISSING",
            "WARN",
            "WARN",
            f"missing/non-positive prior sigmas: {', '.join(missing)}",
        )
    return _make_check(
        "PRIOR_SIGMA_MISSING",
        "PASS",
        "WARN",
        "all active scenarios carry positive prior sigmas",
    )


def _has_new_research_artifact(
    config: dict[str, Any], baseline_config: dict[str, Any], *, new_evidence: bool
) -> bool:
    curr_journal = config.get("decision_journal")
    base_journal = baseline_config.get("decision_journal")
    if not isinstance(curr_journal, list):
        return False
    for entry in curr_journal:
        if isinstance(base_journal, list) and entry in base_journal:
            continue
        rel = entry.get("artifact_path") if isinstance(entry, dict) else None
        if isinstance(rel, str) and (
            rel.startswith("docs/research/") or (new_evidence and rel.startswith("docs/thesis/"))
        ):
            return True
    return False


def _scenario_proceeds(config: dict[str, Any]) -> float | None:
    """Weighted exit dollars per unit of starting EPS, isolating scenario edits."""
    prefs = _as_dict(_as_dict(config.get("model")).get("preferences"))
    horizon = _positive_float(prefs.get("horizon")) or 5.0
    total = weight = 0.0
    for scen in _scenario_map(config).values():
        prob, _, multiple = _extract_scenario_nums(scen)
        eps = resolve_scenario_eps_at_time(1.0, _as_dict(scen.get("growth")), horizon, horizon)
        if prob is None or prob < 0 or multiple is None or eps is None:
            return None
        total += prob * multiple * eps
        weight += prob
    return total / weight if weight else None


def _evidence_move_issue(
    new: list[dict[str, Any]], config: dict[str, Any], prior: dict[str, Any]
) -> str:
    directions = {
        r["direction"] for r in new if float(r["strength"]) >= 0.50 and r["direction"] != "neutral"
    }
    if len(directions) != 1:
        return ""
    direction = directions.pop()
    old, now = _scenario_proceeds(prior), _scenario_proceeds(config)
    if old is None or now is None:
        return "Cannot reconcile strong evidence to weighted exits. Check the scenario bridge."
    sign = 1 if direction == "bullish" else -1
    if sign * (now - old) <= 0:
        return (
            f"Strong {direction} evidence, weighted exit per unit EPS {old:.4f} -> {now:.4f}. "
            "Explain offsets or prior credit in the valuation bridge."
        )
    return ""


def check_unabsorbed_evidence_inertia(
    config: dict[str, Any],
    current_evidence: list[dict[str, Any]],
    *,
    baseline_config: dict[str, Any] | None = None,
    baseline_evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A parameter edit alone cannot resolve new evidence."""
    if baseline_config is None or baseline_evidence is None:
        return _make_check(
            "UNABSORBED_EVIDENCE_INERTIA",
            "SKIP",
            "WARN",
            "no baseline diff available for inertia check",
        )
    new_active = [
        r
        for r in _find_new_evidence_records(current_evidence, baseline_evidence)
        if _is_valid_active_evidence(r)
    ]
    requests = {}
    for row in new_active:
        if float(row["strength"]) < 0.50 and row.get("parameter") is None:
            continue
        token = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:16]
        requests[f"evidence:{token}"] = row["claim"]
    if _scenario_signature(config) != _scenario_signature(baseline_config):
        issue = _evidence_move_issue(new_active, config, baseline_config)
        if issue:
            requests["weightedExits"] = issue
    if _has_new_research_artifact(config, baseline_config, new_evidence=bool(new_active)):
        requests["dossier"] = "reconcile the new research with operating assumptions"
    return dict(
        _make_check(
            "UNABSORBED_EVIDENCE_INERTIA",
            "WARN" if requests else "PASS",
            "WARN",
            (
                f"Evidence decisions required: {len(requests)} {requests.get('weightedExits','')}".strip()
                if requests
                else "no new material evidence"
            ),
        ),
        requests=requests,
    )


def _credit_checks(
    config: dict[str, Any],
    sample: dict[str, Any] | None = None,
    cases: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    return [
        check_exit_pe_below_p25(config, cases=cases),
        check_exit_pe_range(config, cases=cases),
        check_exit_pe_range(config, annual=True, sample=sample, cases=cases),
        check_terminal_peg_consistency(config),
        check_rev_horizon_inversion(config),
        check_base_under_guide(config),
        check_scenario_consensus_gap(config),
    ]


def _forecast_inputs(config: dict[str, Any]) -> tuple[Any, ...]:
    return (
        _scenario_signature(config),
        [_as_dict(s).get("drivers") for s in config.get("scenarios") or []],
        _as_dict(config.get("model")).get("preferences"),
        _as_dict(config.get("belief_state")).get("thesis_intact_probability"),
    )


def _needs_exit_pe_review(
    pe: dict[str, Any], base_cfg: dict[str, Any] | None, config: dict[str, Any]
) -> bool:
    if pe.get("holds"):
        return True
    if base_cfg is None or _forecast_inputs(config) != _forecast_inputs(base_cfg):
        return True
    annual = pe.get("annual") or {}
    return bool(annual.get("belowMinimum")) or abs(float(annual.get("delta") or 0.0)) > 1e-9


def _research_requests(
    credit: list[dict[str, Any]],
    baseline: dict[str, Any] | None,
    *,
    baseline_sample: dict[str, Any] | None = None,
    baseline_cases: dict[str, Any] | None = None,
) -> dict[str, str]:
    """A revision must still address the warning that prompted it."""
    prior = _credit_checks(baseline, baseline_sample, baseline_cases) if baseline else []
    return {r["gate"]: r["detail"] for r in (*prior, *credit) if r["status"] == "WARN"}


def check_scenario_edit_shock(
    config: dict[str, Any],
    baseline_config: dict[str, Any] | None = None,
    *,
    rolling_baseline_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Warn when single-edit or rolling 7d edits shift prob/epsCagr/exitPe sharply."""
    if baseline_config is None and rolling_baseline_config is None:
        return _make_check(
            "SCENARIO_EDIT_SHOCK", "SKIP", "WARN", "no baseline config available for edit shock"
        )
    curr_map = _scenario_map(config)
    issues: list[str] = []
    if baseline_config is not None:
        base_map = _scenario_map(baseline_config)
        for sid in ("bull", "base", "bear"):
            if sid in curr_map and sid in base_map:
                issues.extend(_scenario_diff_issues(curr_map[sid], base_map[sid], sid))
    if rolling_baseline_config is not None and not issues:
        roll_map = _scenario_map(rolling_baseline_config)
        for sid in ("bull", "base", "bear"):
            if sid in curr_map and sid in roll_map:
                issues.extend(
                    f"7d:{item}"
                    for item in _scenario_diff_issues(curr_map[sid], roll_map[sid], sid)
                )
    if issues:
        journal = config.get("decision_journal")
        latest = journal[-1] if isinstance(journal, list) and journal else None
        is_reanchor = isinstance(latest, dict) and latest.get("reanchor") is True
        has_drivers = any(
            isinstance(s, dict)
            and isinstance(s.get("drivers"), dict)
            and bool(s["drivers"].get("revenueBuild"))
            for s in (config.get("scenarios") or [])
        )
        if is_reanchor and has_drivers:
            return _make_check(
                "SCENARIO_EDIT_SHOCK",
                "PASS",
                "WARN",
                f"clean-sheet driver re-anchor documented ({'; '.join(issues)})",
            )
        return _make_check("SCENARIO_EDIT_SHOCK", "WARN", "WARN", "; ".join(issues))
    return _make_check("SCENARIO_EDIT_SHOCK", "PASS", "WARN", "scenario edits within shock bounds")


def check_checker_verdict_recorded(
    ticker: str,
    config: dict[str, Any],
    baseline_config: dict[str, Any] | None,
    *,
    verdict_log: Path = DEFAULT_VERDICT_LOG,
    use_git_diff: bool = False,
) -> dict[str, Any]:
    """Warn locally when scenario edits lack a recent Blind Checker PASS verdict."""
    if not use_git_diff or baseline_config is None or not verdict_log.is_file():
        return _make_check("CHECKER_VERDICT_RECORDED", "SKIP", "WARN", "no local verdict log check")
    if _scenario_signature(config) == _scenario_signature(baseline_config):
        return _make_check("CHECKER_VERDICT_RECORDED", "PASS", "WARN", "no scenario edits")
    sym = ticker.upper()
    cutoff = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=1)
    for raw in verdict_log.read_text(encoding="utf-8").splitlines():
        try:
            obj = strict_json.loads(raw)
        except json.JSONDecodeError:
            continue
        if (
            isinstance(obj, dict)
            and str(obj.get("ticker") or "").upper() == sym
            and str(obj.get("verdict") or "").upper() == "PASS"
        ):
            v_day = _parse_iso_day(obj.get("timestamp") or obj.get("date"))
            if v_day is not None and v_day >= cutoff:
                return _make_check(
                    "CHECKER_VERDICT_RECORDED",
                    "PASS",
                    "WARN",
                    f"PASS verdict on {v_day.isoformat()}",
                )
    return _make_check(
        "CHECKER_VERDICT_RECORDED",
        "WARN",
        "WARN",
        f"scenario edited without a local Blind Checker PASS verdict since {cutoff.isoformat()}",
    )


def _parse_iso_day(value: Any) -> datetime.date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", value.strip())
    if not m:
        return None
    try:
        return datetime.date.fromisoformat(m.group(1))
    except ValueError:
        return None


def check_override_eps_staleness(
    config: dict[str, Any], *, max_age_days: int = 120
) -> dict[str, Any]:
    """Warn when overrides.eps lacks a recent overrides.epsAsOf review date."""
    model = _as_dict(config.get("model"))
    prefs = _as_dict(model.get("preferences"))
    overrides = _as_dict(prefs.get("overrides"))
    ovr_eps = _positive_float(overrides.get("eps"))
    if ovr_eps is None:
        return _make_check("STALE_EPS_OVERRIDE", "SKIP", "WARN", "no overrides.eps set")
    eps_as_of = _parse_iso_day(overrides.get("epsAsOf"))
    if eps_as_of is None:
        return _make_check(
            "STALE_EPS_OVERRIDE",
            "WARN",
            "WARN",
            "overrides.eps set without overrides.epsAsOf date",
        )
    market = _as_dict(config.get("market"))
    meta = _as_dict(config.get("meta"))
    ref_day = (
        _parse_iso_day(market.get("marketDataUpdatedAt"))
        or _parse_iso_day(meta.get("asOf"))
        or datetime.date.today()
    )
    age_days = (ref_day - eps_as_of).days
    if age_days > max_age_days:
        return _make_check(
            "STALE_EPS_OVERRIDE",
            "WARN",
            "WARN",
            f"overrides.epsAsOf={eps_as_of.isoformat()} is {age_days}d old (> {max_age_days}d)",
        )
    return _make_check(
        "STALE_EPS_OVERRIDE",
        "PASS",
        "WARN",
        f"overrides.epsAsOf={eps_as_of.isoformat()} ({max(0, age_days)}d old)",
    )


def _has_text(row: dict[str, Any], *keys: str) -> bool:
    return all(isinstance(row.get(k), str) and row[k].strip() for k in keys)


def _primary_link(ref: Any) -> bool:
    if not isinstance(ref, str) or not re.fullmatch(r"https://[^/\s]+/\S+", ref):
        return False
    try:
        source = urlsplit(ref)
        return bool(
            source.hostname
            and source.username is None
            and source.path.strip("/")
            and not find_social_source_url(ref)
        )
    except ValueError:
        return False


DISCLOSURE_TYPES = ("earnings_release", "10-Q", "20-F", "10-K", "call", "AGM")


def valid_disclosure(entry: Any) -> bool:
    """A dated disclosure requires its own primary document. Unknown dates stay null."""
    if not isinstance(entry, dict) or set(entry) != {"date", "type", "timezone", "source_url"}:
        return False
    if entry["type"] not in DISCLOSURE_TYPES:
        return False
    day, zone, url = entry["date"], entry["timezone"], entry["source_url"]
    if day is not None and (
        not isinstance(day, str) or not ISO_DATE_RE.fullmatch(day) or not _parse_iso_day(day)
    ):
        return False
    if (day is not None or url is not None) and not _primary_link(url):
        return False
    if zone is not None:
        if not isinstance(zone, str):
            return False
        try:
            ZoneInfo(zone)
        except (ValueError, ZoneInfoNotFoundError):
            return False
    return True


def check_disclosures(config: dict[str, Any]) -> dict[str, Any]:
    rows = config.get("disclosures", [])
    if not isinstance(rows, list) or not all(valid_disclosure(row) for row in rows):
        return _make_check(
            "DISCLOSURES", "FAIL", "HARD", "invalid disclosure date, type, source or timezone"
        )
    return _make_check(
        "DISCLOSURES", "PASS" if rows else "SKIP", "HARD", f"{len(rows)} disclosure entries"
    )


def _valid_adjustment(row: dict[str, Any]) -> bool:
    if not _has_text(row, "id", "item", "period") or not isinstance(row.get("adjust"), bool):
        return False
    if row.get("direction") not in ("add", "subtract"):
        return False
    if row.get("fact_status") == "gap":
        return not row["adjust"]
    kind = row.get("source_kind")
    return (
        row.get("fact_status") == "complete"
        and kind in ("reported", "derived")
        and (kind != "derived" or _has_text(row, "formula"))
        and _has_text(row, "quote")
        and _primary_link(row.get("source_ref"))
    )


def _valid_note(row: Any) -> bool:
    if not isinstance(row, dict) or not _has_text(row, "id", "item", "period"):
        return False
    if not _primary_link(row.get("source_ref")):
        return False
    if row.get("kind") == "not_disclosed":
        return "comparable_from" not in row and "comparable_to" not in row
    if row.get("kind") != "basis_change" or not _has_text(row, "quote"):
        return False
    dates = [row.get(k) for k in ("comparable_from", "comparable_to")]
    return all(
        isinstance(d, str) and ISO_DATE_RE.fullmatch(d) and _parse_iso_day(d) for d in dates
    ) and str(dates[0]) <= str(dates[1])


def check_accounting_notes(config: dict[str, Any]) -> dict[str, Any]:
    """Check comparability windows independently of any EPS override."""
    prefs = _as_dict(_as_dict(config.get("model")).get("preferences"))
    rows = prefs.get("accounting_notes", [])
    gate = "ACCOUNTING_NOTES"
    if not isinstance(rows, list):
        return _make_check(gate, "FAIL", "HARD", "accounting_notes must be an array")
    seen: set[str] = set()
    gaps: list[str] = []
    for idx, row in enumerate(rows):
        if not _valid_note(row) or row["id"] in seen:
            return _make_check(
                gate, "FAIL", "HARD", f"invalid or duplicate accounting_notes[{idx}]"
            )
        seen.add(row["id"])
        if row["kind"] == "not_disclosed":
            gaps.append(row["id"])
    if gaps:
        return _make_check(gate, "WARN", "WARN", "not_disclosed: " + ", ".join(gaps))
    return _make_check(gate, "PASS" if rows else "SKIP", "HARD", f"{len(rows)} accounting notes")


def check_eps_adjustments(
    config: dict[str, Any], *, max_age_days: int = 120
) -> list[dict[str, Any]]:
    """Reconcile model.preferences.eps_adjustments[] against overrides.eps and check staleness."""
    model = _as_dict(config.get("model"))
    prefs = _as_dict(model.get("preferences"))
    raw_adj = prefs.get("eps_adjustments", [])
    if not isinstance(raw_adj, list):
        return [
            _make_check(
                "EPS_ADJUSTMENTS_RECONCILIATION", "FAIL", "HARD", "eps_adjustments must be an array"
            )
        ]
    if not raw_adj:
        return [
            _make_check(
                "EPS_ADJUSTMENTS_RECONCILIATION",
                "SKIP",
                "WARN",
                "no eps_adjustments[] configured",
            )
        ]

    overrides = _as_dict(prefs.get("overrides"))
    ovr_eps = _positive_float(overrides.get("eps"))
    market = _as_dict(config.get("market"))
    mkt_eps = _finite_float(market.get("eps"))

    seen_ids: set[str] = set()
    dup_ids: list[str] = []
    invalid_items: list[str] = []
    gap_items: list[str] = []
    stale_items: list[str] = []
    net_adj = 0.0
    active_count = 0

    meta = _as_dict(config.get("meta"))
    ref_day = (
        _parse_iso_day(market.get("marketDataUpdatedAt"))
        or _parse_iso_day(meta.get("asOf"))
        or datetime.date.today()
    )
    fallback_as_of = _parse_iso_day(overrides.get("epsAsOf"))
    raw_reviewed = config.get("reviewed_filings")
    reviewed_list: list[Any] = raw_reviewed if isinstance(raw_reviewed, list) else []
    reviewed_dates = [
        d
        for d in (_parse_iso_day(_as_dict(rf).get("filing_date")) for rf in reviewed_list)
        if d is not None
    ]
    latest_filing_day = max(reviewed_dates) if reviewed_dates else None

    for idx, raw_entry in enumerate(raw_adj):
        if not isinstance(raw_entry, dict):
            invalid_items.append(f"[{idx}]")
            continue
        adj_id = str(raw_entry.get("id") or f"[{idx}]")
        if adj_id in seen_ids:
            dup_ids.append(adj_id)
        seen_ids.add(adj_id)

        if raw_entry.get("fact_status") == "gap":
            gap_items.append(adj_id)

        adjust = raw_entry.get("adjust")
        direction = raw_entry.get("direction")
        amount = _finite_float(raw_entry.get("amount"))
        if not _valid_adjustment(raw_entry):
            invalid_items.append(f"{adj_id} (check status, source, quote and formula)")
        elif adjust is True:
            active_count += 1
            if direction not in {"add", "subtract"} or amount is None or amount < 0:
                invalid_items.append(adj_id)
            else:
                net_adj += amount if direction == "add" else -amount

        item_day = _parse_iso_day(raw_entry.get("as_of")) or fallback_as_of
        if item_day is None:
            stale_items.append(f"{adj_id}(no as_of)")
        elif (ref_day - item_day).days > max_age_days:
            stale_items.append(f"{adj_id}({(ref_day - item_day).days}d)")
        elif latest_filing_day is not None and latest_filing_day > item_day:
            stale_items.append(f"{adj_id}(pre-filing {latest_filing_day.isoformat()})")

    if dup_ids or invalid_items:
        detail = "; ".join(
            part
            for part in (
                f"duplicate ids: {', '.join(dup_ids)}" if dup_ids else "",
                f"invalid adjustments: {', '.join(invalid_items)}" if invalid_items else "",
            )
            if part
        )
        recon_check = _make_check("EPS_ADJUSTMENTS_RECONCILIATION", "FAIL", "HARD", detail)
    elif active_count > 0 and ovr_eps is None:
        recon_check = _make_check(
            "EPS_ADJUSTMENTS_RECONCILIATION",
            "FAIL",
            "HARD",
            f"{active_count} active adjustment(s) but overrides.eps is unset",
        )
    elif ovr_eps is not None and mkt_eps is None:
        recon_check = _make_check(
            "EPS_ADJUSTMENTS_RECONCILIATION",
            "FAIL",
            "HARD",
            "eps_adjustments[] cannot reconcile without finite market.eps",
        )
    elif ovr_eps is not None and mkt_eps is not None:
        reconciled = mkt_eps + net_adj
        tol = max(0.02, 0.02 * abs(ovr_eps))
        diff = abs(reconciled - ovr_eps)
        if diff > tol:
            recon_check = _make_check(
                "EPS_ADJUSTMENTS_RECONCILIATION",
                "FAIL",
                "HARD",
                f"market.eps ({mkt_eps:.4f}) + net_adj ({net_adj:+.4f}) = {reconciled:.4f} != overrides.eps ({ovr_eps:.4f})",
            )
        else:
            recon_check = _make_check(
                "EPS_ADJUSTMENTS_RECONCILIATION",
                "PASS",
                "HARD",
                f"reconciled {mkt_eps:.4f} + ({net_adj:+.4f}) = {reconciled:.4f} vs overrides.eps {ovr_eps:.4f}",
            )
    else:
        recon_check = _make_check(
            "EPS_ADJUSTMENTS_RECONCILIATION",
            "PASS",
            "HARD",
            f"{len(raw_adj)} adjustment(s) reviewed unadjusted",
        )

    carry_issues = [
        part
        for part in (
            f"fact_status=gap: {', '.join(gap_items)}" if gap_items else "",
            f"stale carry-forward: {', '.join(stale_items)}" if stale_items else "",
        )
        if part
    ]
    carry_check = (
        _make_check("EPS_ADJUSTMENTS_CARRY_FORWARD", "WARN", "WARN", "; ".join(carry_issues))
        if carry_issues
        else _make_check(
            "EPS_ADJUSTMENTS_CARRY_FORWARD",
            "PASS",
            "WARN",
            f"{len(raw_adj)} adjustment(s) current",
        )
    )
    return [recon_check, carry_check]


def _resolve_baselines(
    sym: str,
    *,
    analysis_dir: Path,
    risk_policy_path: Path,
    repo_root: Path,
    base_ref: str,
    use_git_diff: bool,
    baseline_config: dict[str, Any] | None,
    baseline_evidence: list[dict[str, Any]] | None,
    baseline_risk_policy: dict[str, Any] | None,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]] | None, dict[str, Any] | None]:
    if not use_git_diff:
        return baseline_config, baseline_evidence, baseline_risk_policy

    cfg = baseline_config
    evid = baseline_evidence
    policy = baseline_risk_policy
    try:
        rel_analysis = analysis_dir.resolve().relative_to(repo_root.resolve())
        rel_policy = risk_policy_path.resolve().relative_to(repo_root.resolve())
    except ValueError:
        return cfg, evid, policy

    if cfg is None:
        cfg = _load_git_json((rel_analysis / f"{sym}.json").as_posix(), base_ref, repo_root)
    if evid is None:
        path = evidence_dir(rel_analysis) / f"{sym}.jsonl"
        raw_evid = load_git_file(path.as_posix(), base_ref, repo_root=repo_root)
        if raw_evid is None:
            # The comparison commit may predate the evidence migration.
            legacy = rel_analysis / f"{sym}.evidence.jsonl"
            raw_evid = load_git_file(legacy.as_posix(), base_ref, repo_root=repo_root)
            if raw_evid is not None:
                raw_evid = raw_evid.replace(legacy.as_posix(), path.as_posix())
        if raw_evid is not None:
            evid, _errs = parse_evidence_jsonl(raw_evid)
    if policy is None:
        policy = _load_git_json(rel_policy.as_posix(), base_ref, repo_root)
    return cfg, evid, policy


def verify_ticker(
    ticker: str,
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    repo_root: Path = ROOT,
    base_ref: str = "HEAD",
    use_git_diff: bool = True,
    drift_threshold: float = DEFAULT_DRIFT_THRESHOLD,
    sec_confirm_threshold: float = DEFAULT_SEC_CONFIRM_THRESHOLD,
    bias_warn_threshold: float = DEFAULT_BIAS_WARN_THRESHOLD,
    allow_risk_policy_edit: bool = False,
    allow_cap_edit: bool = False,
    baseline_config: dict[str, Any] | None = None,
    baseline_evidence: list[dict[str, Any]] | None = None,
    baseline_risk_policy: dict[str, Any] | None = None,
    _preloaded_config: dict[str, Any] | None = None,
    _preloaded_holdings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run all deterministic thesis verification gates for a single ticker."""
    sym = ticker.upper()
    if _preloaded_config is not None and _preloaded_holdings is not None:
        config: dict[str, Any] | None = _preloaded_config
        holdings = _preloaded_holdings
    else:
        configs, _fund, holdings = load_analysis_universe(
            analysis_dir,
            fund_file=root_data_dir / "fund_data.json",
            holdings_file=root_data_dir / "holdings_details.json",
            strict=True,
        )
        config = configs.get(sym)

    if not isinstance(config, dict):
        return {
            "ticker": sym,
            "found": False,
            "isHeld": sym in holdings,
            "passed": False,
            "hardFailures": ["TICKER_NOT_FOUND"],
            "warnings": [],
            "checks": [
                _make_check(
                    "TICKER_NOT_FOUND",
                    "FAIL",
                    "HARD",
                    f"config {sym}.json not found in {analysis_dir}",
                )
            ],
        }

    evid_path = evidence_dir(analysis_dir) / f"{sym}.jsonl"
    raw_evid = evid_path.read_text(encoding="utf-8") if evid_path.is_file() else ""
    current_evidence, evid_parse_errors = parse_evidence_jsonl(raw_evid)
    risk_policy_path = analysis_dir / "risk_policy.json"
    current_policy = _load_json_dict(risk_policy_path)

    base_cfg, base_evid, base_policy = _resolve_baselines(
        sym,
        analysis_dir=analysis_dir,
        risk_policy_path=risk_policy_path,
        repo_root=repo_root,
        base_ref=base_ref,
        use_git_diff=use_git_diff,
        baseline_config=baseline_config,
        baseline_evidence=baseline_evidence,
        baseline_risk_policy=baseline_risk_policy,
    )

    rolling_base_cfg: dict[str, Any] | None = None
    if use_git_diff:
        try:
            rel_cfg = (
                analysis_dir.resolve().relative_to(repo_root.resolve()) / f"{sym}.json"
            ).as_posix()
            sha_7d = _load_git_ref_before(rel_cfg, repo_root=repo_root)
            if sha_7d is not None:
                rolling_base_cfg = _load_git_json(rel_cfg, sha_7d, repo_root=repo_root)
        except ValueError:
            rolling_base_cfg = None

    is_held = sym in holdings
    pe_folder = repo_root / "valuation" / "pe-history"
    pe = exit_pe_history.audit(config, sym, pe_folder)
    credit = _credit_checks(config, pe.get("annual"), pe.get("cases"))
    checks: list[dict[str, Any]] = [
        check_scenario_prob_sum(config),
        check_scenario_monotonicity(config),
        check_thesis_md_scenario_parity(sym, config, repo_root=repo_root),
        check_thesis_md_rationale_parity(sym, config, repo_root=repo_root),
        *check_driver_reconciliation(config, drift_threshold=drift_threshold),
        check_holding_checkpoints(sym, config, is_held=is_held),
        check_annual_plan(config, base_cfg),
        check_checkpoint_scenario_parity(config),
        *check_scenario_edit_evidence(
            config,
            current_evidence,
            baseline_config=base_cfg,
            baseline_evidence=base_evid,
            sec_confirm_threshold=sec_confirm_threshold,
            check_sec_confirm_on_new=use_git_diff,
        ),
        check_risk_policy_immutable(current_policy, base_policy, allow_edit=allow_risk_policy_edit),
        check_position_cap_immutable(config, base_cfg, allow_edit=allow_cap_edit),
        check_provenance_privacy(
            config,
            current_evidence,
            evidence_parse_errors=evid_parse_errors,
            repo_root=repo_root,
        ),
        *check_source_hygiene(
            sym,
            config,
            current_evidence,
            baseline_evidence=base_evid,
            repo_root=repo_root,
        ),
        check_calibration_overconfidence(
            config,
            baseline_config=base_cfg,
            bias_warn_threshold=bias_warn_threshold,
        ),
        check_prob_skew_guard(config),
        check_exit_pe_anchor_drift(config),
        *credit,
        _make_check(
            "EXIT_PE_IPO_COVERAGE",
            "WARN" if pe["holds"] else "PASS",
            "WARN",
            exit_pe_history.summary(pe),
        ),
        check_horizon_tier_alignment(config, current_policy),
        check_tail_triple_count(config),
        check_bear_floor_optimism(config),
        check_override_eps_staleness(config),
        *check_eps_adjustments(config),
        check_accounting_notes(config),
        check_disclosures(config),
        check_scenario_edit_shock(
            config, baseline_config=base_cfg, rolling_baseline_config=rolling_base_cfg
        ),
        check_prior_sigma_coverage(config),
        check_unabsorbed_evidence_inertia(
            config,
            current_evidence,
            baseline_config=(base_cfg or {}) if use_git_diff else base_cfg,
            baseline_evidence=(base_evid or []) if use_git_diff else base_evid,
        ),
        check_checker_verdict_recorded(sym, config, base_cfg, use_git_diff=use_git_diff),
        check_decision_journal_integrity(config),
    ]

    base_pe = exit_pe_history.audit(base_cfg, sym, pe_folder) if base_cfg else None
    requests = _research_requests(
        credit,
        base_cfg,
        baseline_sample=base_pe.get("annual") if base_pe else None,
        baseline_cases=base_pe.get("cases") if base_pe else None,
    )
    if use_git_diff and _needs_exit_pe_review(pe, base_cfg, config):
        requests["exitPeAudit"] = (
            "Review signed equity P/E sensitivities and IPO coverage: " + exit_pe_history.digest(pe)
        )
    for row in checks:
        requests.update(row.get("requests", {}))
    if use_git_diff and (
        base_cfg is None or _forecast_inputs(config) != _forecast_inputs(base_cfg)
    ):
        requests["forecast"] = (
            "reconcile the proposed scenarios with the independent operating build"
        )
    if use_git_diff:
        rel = f"docs/thesis/{sym}.md"
        thesis = repo_root / rel
        if thesis.is_file() and thesis.read_text() != load_git_file(rel, base_ref, repo_root):
            token = hashlib.sha256(thesis.read_bytes()).hexdigest()[:16]
            requests[f"thesis:{token}"] = "map the thesis revision to its principal assumption"
    hard_failures = [c["gate"] for c in checks if c["status"] == "FAIL"]
    warnings = [c["gate"] for c in checks if c["status"] == "WARN"]
    return {
        "ticker": sym,
        "found": True,
        "exitPeAudit": pe,
        "researchHold": config.get("model", {}).get("preferences", {}).get("researchHold"),
        "researchRequests": requests,
        "researchBaseline": (
            dict(
                commit=base_ref,
                initial=base_cfg is None,
                prior=live_value(base_cfg) if base_cfg else None,
            )
            if use_git_diff
            else None
        ),
        "isHeld": is_held,
        "passed": len(hard_failures) == 0,
        "hardFailures": hard_failures,
        "warnings": warnings,
        "checks": checks,
    }


def verify_universe(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    repo_root: Path = ROOT,
    ticker: str | None = None,
    base_ref: str = "HEAD",
    use_git_diff: bool = True,
    drift_threshold: float = DEFAULT_DRIFT_THRESHOLD,
    sec_confirm_threshold: float = DEFAULT_SEC_CONFIRM_THRESHOLD,
    bias_warn_threshold: float = DEFAULT_BIAS_WARN_THRESHOLD,
    allow_risk_policy_edit: bool = False,
    allow_cap_edit: bool = False,
) -> dict[str, Any]:
    """Run deterministic verification across one ticker or the full tracked universe."""
    resolved_base = _resolve_base(repo_root, base_ref) if use_git_diff else None
    configs, _fund, holdings = load_analysis_universe(
        analysis_dir,
        fund_file=root_data_dir / "fund_data.json",
        holdings_file=root_data_dir / "holdings_details.json",
        strict=True,
    )
    symbols = [ticker.upper()] if ticker else sorted(configs)
    ticker_reports = [
        verify_ticker(
            sym,
            analysis_dir=analysis_dir,
            root_data_dir=root_data_dir,
            repo_root=repo_root,
            base_ref=resolved_base or base_ref,
            use_git_diff=use_git_diff,
            drift_threshold=drift_threshold,
            sec_confirm_threshold=sec_confirm_threshold,
            bias_warn_threshold=bias_warn_threshold,
            allow_risk_policy_edit=allow_risk_policy_edit,
            allow_cap_edit=allow_cap_edit,
            _preloaded_config=configs.get(sym),
            _preloaded_holdings=holdings,
        )
        for sym in symbols
    ]

    hard_failure_count = sum(len(r["hardFailures"]) for r in ticker_reports)
    warning_count = sum(len(r["warnings"]) for r in ticker_reports)
    passed = bool(ticker_reports) and all(r["passed"] for r in ticker_reports)
    return {
        "asOf": datetime.datetime.now(datetime.timezone.utc).date().isoformat(),
        "mode": "git-diff" if use_git_diff else "static",
        "baseRef": base_ref if use_git_diff else None,
        "resolvedBaseRef": resolved_base,
        "passed": passed,
        "tickerCount": len(ticker_reports),
        "hardFailureCount": hard_failure_count,
        "warningCount": warning_count,
        "tickers": ticker_reports,
    }


def format_verification_report(report: dict[str, Any]) -> str:
    """Format verification results as a concise, grep-friendly report."""
    verdict = "PASS" if report["passed"] else "FAIL"
    if report.get("researchStatus") == "HOLD" and not report["hardFailureCount"]:
        verdict = "RESEARCH HOLD"
    mode = report["mode"]
    ref_suffix = f" vs {report['baseRef']}" if report.get("baseRef") else ""
    lines = [
        (
            f"=== Thesis Verification [{report['asOf']}] ({mode}{ref_suffix}) : {verdict} | "
            f"tickers={report['tickerCount']} hard_failures={report['hardFailureCount']} "
            f"warnings={report['warningCount']} ==="
        )
    ]
    for item in report["tickers"]:
        role = "held" if item["isHeld"] else "watchlist"
        status = "PASS" if item["passed"] else "FAIL"
        if status == "PASS" and report.get("researchStatus") == "HOLD":
            status = "RESEARCH HOLD"
        lines.append(f"\n[{item['ticker']}] ({role}) -> {status}")
        if item.get("researchRequests"):
            lines.append("  Research review required: " + ", ".join(item["researchRequests"]))
        for chk in item["checks"]:
            lines.append(f"  - {chk['status']:<4} {chk['gate']}: {chk['detail']}")
    return "\n".join(lines) + "\n"


def _normalize_gate_name(raw: Any) -> str | None:
    """Return a cleaned gate identifier, ignoring empty or none-like placeholders."""
    name = str(raw).strip()
    if not name or name.lower() in NONE_GATE_TOKENS:
        return None
    return name


VALID_LESSON_CONFIDENCE = frozenset({"high", "medium", "low"})


def _clean_optional_text(value: str | None) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def record_checker_verdict(
    log_path: Path = DEFAULT_VERDICT_LOG,
    *,
    ticker: str,
    verdict: str,
    failed_gates: list[str] | tuple[str, ...] = (),
    notes: str | None = None,
    cue: str | None = None,
    lesson: str | None = None,
    evidence: str | None = None,
    confidence: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Append a Blind Checker verdict record to local gitignored JSONL telemetry."""
    clean_verdict = verdict.strip().upper()
    if clean_verdict not in VALID_VERDICTS:
        raise ValueError(f"Invalid verdict {verdict!r}; expected one of {sorted(VALID_VERDICTS)}")
    clean_ticker = ticker.strip().upper()
    if not clean_ticker:
        raise ValueError("ticker must be non-empty")
    clean_confidence = _clean_optional_text(confidence)
    if clean_confidence is not None:
        clean_confidence = clean_confidence.lower()
        if clean_confidence not in VALID_LESSON_CONFIDENCE:
            raise ValueError(
                f"Invalid confidence {confidence!r}; "
                f"expected one of {sorted(VALID_LESSON_CONFIDENCE)}"
            )

    clean_gates = [
        g for raw in failed_gates if raw and (g := _normalize_gate_name(raw)) is not None
    ]
    ts = timestamp or datetime.datetime.now(datetime.timezone.utc).isoformat()
    entry: dict[str, Any] = {
        "timestamp": ts,
        "ticker": clean_ticker,
        "verdict": clean_verdict,
        "failed_gates": clean_gates,
        "notes": _clean_optional_text(notes),
    }
    for key, raw_val in (
        ("cue", _clean_optional_text(cue)),
        ("lesson", _clean_optional_text(lesson)),
        ("evidence", _clean_optional_text(evidence)),
        ("confidence", clean_confidence),
    ):
        if raw_val is not None:
            entry[key] = raw_val
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def list_checker_lessons(
    log_path: Path = DEFAULT_VERDICT_LOG,
    *,
    ticker: str | None = None,
) -> list[dict[str, Any]]:
    """Return verdict entries that carry a reusable ``lesson`` field."""
    if not log_path.is_file():
        return []
    target = ticker.strip().upper() if ticker else None
    out: list[dict[str, Any]] = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = strict_json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if target and str(obj.get("ticker") or "").upper() != target:
            continue
        if not _clean_optional_text(obj.get("lesson")):
            continue
        item: dict[str, Any] = {
            "timestamp": obj.get("timestamp"),
            "ticker": str(obj.get("ticker") or "").upper(),
            "verdict": str(obj.get("verdict") or "").upper(),
            "lesson": str(obj["lesson"]).strip(),
        }
        for key in ("cue", "evidence", "confidence"):
            val = _clean_optional_text(obj.get(key))
            if val is not None:
                item[key] = val
        out.append(item)
    return out


def compute_verdict_stats(
    log_path: Path = DEFAULT_VERDICT_LOG,
    *,
    ticker: str | None = None,
    min_runs_for_looseness: int = DEFAULT_LOOSENESS_MIN_RUNS,
) -> dict[str, Any]:
    """Summarize checker verdict counts, rejection rate, and looseness warnings."""
    target = ticker.strip().upper() if ticker else None
    counts = {"PASS": 0, "REVISE": 0, "REJECT": 0}
    gate_counts: dict[str, int] = {}

    if log_path.is_file():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = strict_json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            if target and str(obj.get("ticker") or "").upper() != target:
                continue
            verdict = str(obj.get("verdict") or "").upper()
            if verdict not in counts:
                continue
            counts[verdict] += 1
            for gate in obj.get("failed_gates") or []:
                gname = _normalize_gate_name(gate)
                if gname is not None:
                    gate_counts[gname] = gate_counts.get(gname, 0) + 1

    total = sum(counts.values())
    rejected = counts["REVISE"] + counts["REJECT"]
    rejection_rate = round(rejected / total, 4) if total > 0 else None
    looseness_warning = total >= min_runs_for_looseness and rejected == 0
    return {
        "tickerFilter": target,
        "total": total,
        "counts": counts,
        "rejectionRate": rejection_rate,
        "failedGateCounts": dict(sorted(gate_counts.items())),
        "loosenessWarning": looseness_warning,
        "logPath": str(log_path),
    }


def format_verdict_stats(stats: dict[str, Any]) -> str:
    """Format Blind Checker verdict statistics as human-readable text."""
    scope = stats["tickerFilter"] or "ALL"
    rate_str = f"{stats['rejectionRate']:.1%}" if stats["rejectionRate"] is not None else "n/a"
    c = stats["counts"]
    lines = [
        (
            f"=== Blind Checker Verdict Stats [{scope}] : total={stats['total']} | "
            f"PASS={c['PASS']} REVISE={c['REVISE']} REJECT={c['REJECT']} | "
            f"rejectionRate={rate_str} ==="
        )
    ]
    if stats["loosenessWarning"]:
        lines.append(
            "WARNING: 0% rejection/revision rate across "
            f"{stats['total']} runs — audit checker prompt for rubber-stamping."
        )
    if stats["failedGateCounts"]:
        gates = ", ".join(f"{k}={v}" for k, v in stats["failedGateCounts"].items())
        lines.append(f"Failed gates: {gates}")
    return "\n".join(lines) + "\n"


def _add_check_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--underwriting-run",
        type=Path,
        help="Verify a private registration and its independent reviews.",
    )
    parser.add_argument("--ticker", type=str, default=None, help="Single ticker symbol to verify.")
    parser.add_argument("--all", action="store_true", help="Verify all tracked tickers.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--base-ref", type=str, default="HEAD")
    parser.add_argument(
        "--no-git-diff",
        action="store_true",
        help="Run static checks without comparing against git history.",
    )
    parser.add_argument("--drift-threshold", type=float, default=DEFAULT_DRIFT_THRESHOLD)
    parser.add_argument(
        "--sec-confirm-threshold",
        type=float,
        default=DEFAULT_SEC_CONFIRM_THRESHOLD,
    )
    parser.add_argument("--bias-warn-threshold", type=float, default=DEFAULT_BIAS_WARN_THRESHOLD)
    parser.add_argument("--allow-risk-policy-edit", action="store_true")
    parser.add_argument("--allow-cap-edit", action="store_true")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")

    chk_p = sub.add_parser("check", help="Run deterministic thesis verification gates.")
    _add_check_arguments(chk_p)

    rec_p = sub.add_parser(
        "record",
        help="Record a Blind Checker verdict into local gitignored telemetry.",
    )
    rec_p.add_argument("--ticker", required=True, type=str)
    rec_p.add_argument("--verdict", required=True, type=str, choices=sorted(VALID_VERDICTS))
    rec_p.add_argument(
        "--failed-gates",
        type=str,
        default="",
        help="Comma-separated gate names that failed or triggered revision.",
    )
    rec_p.add_argument("--notes", type=str, default=None)
    rec_p.add_argument(
        "--cue",
        type=str,
        default=None,
        help="Reusable situation pattern (no ticker-specific facts).",
    )
    rec_p.add_argument(
        "--lesson",
        type=str,
        default=None,
        help="Transferable check or constraint derived from this verdict.",
    )
    rec_p.add_argument(
        "--evidence",
        type=str,
        default=None,
        help="Observed contrast supporting the lesson.",
    )
    rec_p.add_argument(
        "--confidence",
        type=str,
        default=None,
        choices=sorted(VALID_LESSON_CONFIDENCE),
        help="Confidence level for the recorded lesson.",
    )
    rec_p.add_argument("--log-path", type=Path, default=DEFAULT_VERDICT_LOG)

    st_p = sub.add_parser("stats", help="Summarize recorded Blind Checker rejection rates.")
    st_p.add_argument("--ticker", type=str, default=None)
    st_p.add_argument("--log-path", type=Path, default=DEFAULT_VERDICT_LOG)
    st_p.add_argument("--json", action="store_true")

    ls_p = sub.add_parser(
        "lessons", help="List reusable cue/lesson entries from verdict telemetry."
    )
    ls_p.add_argument("--ticker", type=str, default=None)
    ls_p.add_argument("--log-path", type=Path, default=DEFAULT_VERDICT_LOG)
    ls_p.add_argument("--json", action="store_true")

    return parser


def _handle_check(args: argparse.Namespace) -> int:
    if not args.ticker and not args.all:
        sys.stderr.write("Error: specify --ticker <SYM> or --all.\n")
        return 2
    if args.ticker and args.all:
        sys.stderr.write("Error: specify either --ticker <SYM> or --all, not both.\n")
        return 2

    try:
        report = verify_universe(
            analysis_dir=args.data_dir,
            root_data_dir=args.root_data_dir,
            repo_root=args.repo_root,
            ticker=args.ticker,
            base_ref=args.base_ref,
            use_git_diff=not args.no_git_diff,
            drift_threshold=args.drift_threshold,
            sec_confirm_threshold=args.sec_confirm_threshold,
            bias_warn_threshold=args.bias_warn_threshold,
            allow_risk_policy_edit=args.allow_risk_policy_edit,
            allow_cap_edit=args.allow_cap_edit,
        )
    except ValueError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 2

    requests: dict[str, str] = next(
        (r.get("researchRequests", {}) for r in report.get("tickers", [])), {}
    )
    if getattr(args, "underwriting_run", None):
        from scripts.analysis.underwriting_review import verify

        try:
            if not args.ticker or not args.json:
                raise ValueError("private verification requires --ticker and --json")
            config = strict_json.loads((args.data_dir / f"{args.ticker}.json").read_text())
            if report.get("mode") == "static":
                raise ValueError("private review requires a git baseline")
            check = verify(
                args.underwriting_run,
                config,
                requests=requests,
                exit_pe_audit=report["tickers"][0].get("exitPeAudit"),
                baseline=report["tickers"][0]["researchBaseline"],
            )
            report["passed"] = report["passed"] and not check["holds"]
            if not report["passed"]:
                check.pop("shadowHorizons", None)
            report["underwriting"] = check
            report["researchStatus"] = "REVIEWED" if report["passed"] else "HOLD"
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            ArithmeticError,
            AttributeError,
            IndexError,
        ) as exc:
            sys.stderr.write(f"Underwriting hold: {exc}\n")
            return 2
    elif args.ticker and requests and not args.no_git_diff:
        report.update(passed=False, researchStatus="HOLD")
    if args.ticker:
        review = report.get("underwriting", {})
        complete = review.get("economicReviewComplete") and not report.get("hardFailureCount")
        report["economicReview"] = "COMPLETE" if complete else "PENDING"
        report["sizingStatus"] = "REVIEWED" if complete and report["passed"] else "WITHHELD"
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_verification_report(report), end="")
    return 0 if report["passed"] else 1


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for deterministic thesis verification and verdict telemetry."""
    args_list = list(sys.argv[1:] if argv is None else argv)
    if not args_list or args_list[0].startswith("-"):
        args_list = ["check", *args_list]
    args = _build_parser().parse_args(args_list)

    if args.command == "record":
        gates = [g.strip() for g in args.failed_gates.split(",") if g.strip()]
        try:
            entry = record_checker_verdict(
                args.log_path,
                ticker=args.ticker,
                verdict=args.verdict,
                failed_gates=gates,
                notes=args.notes,
                cue=args.cue,
                lesson=args.lesson,
                evidence=args.evidence,
                confidence=args.confidence,
            )
        except ValueError as exc:
            sys.stderr.write(f"Error: {exc}\n")
            return 2
        print(json.dumps(entry, indent=2, ensure_ascii=False))
        return 0

    if args.command == "stats":
        stats = compute_verdict_stats(args.log_path, ticker=args.ticker)
        if args.json:
            print(json.dumps(stats, indent=2, ensure_ascii=False))
        else:
            print(format_verdict_stats(stats), end="")
        return 0

    if args.command == "lessons":
        lessons = list_checker_lessons(args.log_path, ticker=args.ticker)
        if args.json:
            print(json.dumps(lessons, indent=2, ensure_ascii=False))
        elif not lessons:
            print("No reusable checker lessons recorded.")
        else:
            for item in lessons:
                cue_part = f" [cue: {item['cue']}]" if item.get("cue") else ""
                conf_part = f" ({item['confidence']})" if item.get("confidence") else ""
                print(
                    f"- [{item['ticker']} {item['verdict']}]{conf_part}{cue_part}: "
                    f"{item['lesson']}"
                )
        return 0

    return _handle_check(args)


if __name__ == "__main__":
    raise SystemExit(main())
