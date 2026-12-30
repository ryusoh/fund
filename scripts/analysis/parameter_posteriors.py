"""Compute guarded, offline Bayesian diagnostics for scenario parameters.

Reads ``valuation/assumptions/<TICKER>.json`` and evidence JSONL without modifying
inputs. Results go to stdout or a caller-selected file under the gitignored
``.agents/state/parameter_posteriors/`` directory. Use --apply to update accepted
parameters and mark incorporated evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from scripts.analysis import burn_in, parameter_store
from scripts.analysis.parameter_schema import evidence_id
from scripts.analysis.valuation_inputs import evidence_dir, source_path
from scripts.utils import strict_json

ROOT = Path(__file__).resolve().parents[2]
ANALYSIS_DIR = ROOT / "data" / "analysis"
OUTPUT_DIR = ROOT / ".agents" / "state" / "parameter_posteriors"
PARAMETERS = ("epsCagr", "exitPe", "nearTermCagr")
PARAMETER_PATHS = {
    "epsCagr": ("growth", "epsCagr", "epsCagrSigma"),
    "exitPe": ("valuation", "exitPe", "exitPeSigma"),
    "nearTermCagr": ("growth", "nearTermCagr", "nearTermCagrSigma"),
}
PARAMETER_DECIMALS = {
    "epsCagr": 4,
    "nearTermCagr": 4,
    "exitPe": 2,
}
CONFLICT_Z_THRESHOLD = 3.0
VALID_DIRECTIONS = frozenset({"bullish", "bearish", "neutral"})
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SAFE_TICKER_RE = re.compile(r"^[A-Za-z0-9.-]+$")


@dataclass(frozen=True)
class EvidenceRow:
    """A parsed evidence object and its one-based source line number."""

    line: int
    record: dict[str, Any]


@dataclass(frozen=True)
class Observation:
    """A validated numerical parameter observation."""

    line: int
    estimate: float
    standard_error: float
    group: str
    record: dict[str, Any]


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _positive_float(value: Any) -> float | None:
    result = _finite_float(value)
    return result if result is not None and result > 0 else None


def _is_active_evidence(record: dict[str, Any]) -> bool:
    date_value = str(record.get("date") or "")
    if not ISO_DATE_RE.fullmatch(date_value):
        return False
    try:
        date.fromisoformat(date_value)
    except ValueError:
        return False
    strength = _finite_float(record.get("strength"))
    return (
        record.get("valid_to") is None
        and isinstance(record.get("claim"), str)
        and bool(record["claim"].strip())
        and isinstance(record.get("source_url"), str)
        and bool(record["source_url"].strip())
        and record.get("direction") in VALID_DIRECTIONS
        and strength is not None
        and 0.0 <= strength <= 1.0
    )


def _skip_diagnostic(row: EvidenceRow, reason: str) -> dict[str, Any]:
    diagnostic: dict[str, Any] = {"line": row.line, "reason": reason}
    for field in ("scenarioId", "parameter"):
        value = row.record.get(field)
        if isinstance(value, str) and value:
            diagnostic[field] = value
    return diagnostic


def parse_evidence(raw: str) -> tuple[list[EvidenceRow], list[dict[str, Any]]]:
    """Parse evidence JSONL while retaining source line numbers."""
    rows: list[EvidenceRow] = []
    diagnostics: list[dict[str, Any]] = []
    for line_number, line in enumerate(raw.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            diagnostics.append({"line": line_number, "reason": "INVALID_JSON"})
            continue
        if not isinstance(record, dict):
            diagnostics.append({"line": line_number, "reason": "EXPECTED_OBJECT"})
            continue
        rows.append(EvidenceRow(line=line_number, record=record))
    return rows, diagnostics


def _row_sort_key(row: EvidenceRow) -> str:
    return json.dumps(row.record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _observation_from_row(
    row: EvidenceRow, scenario_ids: frozenset[str]
) -> tuple[Observation | None, dict[str, Any] | None]:
    record = row.record
    if not _is_active_evidence(record):
        return None, _skip_diagnostic(row, "INACTIVE_OR_INVALID_EVIDENCE")

    incorporated_at = record.get("incorporated_at")
    if incorporated_at is not None:
        if not isinstance(incorporated_at, str) or not ISO_DATE_RE.fullmatch(incorporated_at):
            return None, _skip_diagnostic(row, "INVALID_INCORPORATED_AT")
        try:
            date.fromisoformat(incorporated_at)
        except ValueError:
            return None, _skip_diagnostic(row, "INVALID_INCORPORATED_AT")
        return None, _skip_diagnostic(row, "ALREADY_INCORPORATED")

    parameter = record.get("parameter")
    if parameter is None:
        return None, _skip_diagnostic(row, "MISSING_PARAMETER")
    if parameter not in PARAMETERS:
        return None, _skip_diagnostic(row, "INVALID_PARAMETER")

    estimate = _finite_float(record.get("estimate"))
    if estimate is None:
        reason = "MISSING_ESTIMATE" if record.get("estimate") is None else "INVALID_ESTIMATE"
        return None, _skip_diagnostic(row, reason)

    standard_error = _positive_float(record.get("standardError"))
    if standard_error is None:
        reason = (
            "MISSING_STANDARD_ERROR"
            if record.get("standardError") is None
            else "INVALID_STANDARD_ERROR"
        )
        return None, _skip_diagnostic(row, reason)

    scenario_id = record.get("scenarioId")
    if not isinstance(scenario_id, str) or not scenario_id:
        return None, _skip_diagnostic(row, "MISSING_SCENARIO_ID")
    if scenario_id not in scenario_ids:
        return None, _skip_diagnostic(row, "UNKNOWN_SCENARIO")

    group = record.get("independenceGroup")
    if not isinstance(group, str) or not group.strip():
        return None, _skip_diagnostic(row, "MISSING_INDEPENDENCE_GROUP")

    observation = Observation(
        line=row.line,
        estimate=estimate,
        standard_error=standard_error,
        group=group,
        record=record,
    )
    return observation, None


def _scenario_prior(scenario: dict[str, Any], parameter: str) -> tuple[float | None, Any]:
    section, mean_field, sigma_field = PARAMETER_PATHS[parameter]
    values = scenario.get(section)
    if not isinstance(values, dict):
        return None, None
    return _finite_float(values.get(mean_field)), values.get(sigma_field)


def _validate_floors(sigma_floors: Mapping[str, float]) -> dict[str, float]:
    floors: dict[str, float] = {}
    for parameter, raw_floor in sigma_floors.items():
        if parameter not in PARAMETERS:
            raise ValueError(f"Unsupported sigma-floor parameter: {parameter}")
        floor = _finite_float(raw_floor)
        if floor is None or floor < 0:
            raise ValueError(f"Sigma floor for {parameter} must be a finite non-negative number")
        floors[parameter] = floor
    return floors


def _base_result(
    scenario_id: str,
    parameter: str,
    prior_mean: float | None,
    prior_sigma: float | None,
    skipped_count: int,
    floors: dict[str, float],
) -> dict[str, Any]:
    floor = floors.get(parameter)
    posterior = None
    if prior_mean is not None:
        posterior = {"mean": prior_mean, "sigma": prior_sigma}
    status = "NO_VALID_EVIDENCE" if skipped_count else "NO_NUMERICAL_EVIDENCE"
    return {
        "scenarioId": scenario_id,
        "parameter": parameter,
        "status": status,
        "prior": {"mean": prior_mean, "sigma": prior_sigma},
        "posterior": posterior,
        "acceptedGroupCount": 0,
        "acceptedEvidenceCount": 0,
        "skippedEvidenceCount": skipped_count,
        "conflictEvidenceCount": 0,
        "independenceGroups": [],
        "conflicts": [],
        "sigmaFloor": floor,
        "varianceFloor": floor**2 if floor is not None else None,
        "varianceFloorApplied": False,
    }


def _evidence_provenance(observation: Observation) -> dict[str, Any]:
    return {
        "line": observation.line,
        "evidenceId": evidence_id(observation.record),
        "date": observation.record["date"],
        "claim": observation.record["claim"],
        "sourceUrl": observation.record["source_url"],
    }


def _group_observations(
    observations: list[Observation], prior_mean: float, prior_sigma: float
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    grouped: dict[str, list[Observation]] = defaultdict(list)
    for observation in observations:
        grouped[observation.group].append(observation)

    groups: list[dict[str, Any]] = []
    accepted: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for group_name in sorted(grouped):
        members = grouped[group_name]
        precisions = [1.0 / member.standard_error**2 for member in members]
        raw_precision = math.fsum(precisions)
        precision_cap = max(precisions)
        precision = min(raw_precision, precision_cap)
        estimate = (
            math.fsum(
                precision_i * member.estimate
                for precision_i, member in zip(precisions, members, strict=True)
            )
            / raw_precision
        )
        z_score = (estimate - prior_mean) / math.sqrt(prior_sigma**2 + 1.0 / precision)
        group = {
            "independenceGroup": group_name,
            "estimate": estimate,
            "standardError": math.sqrt(1.0 / precision),
            "rawPrecision": raw_precision,
            "precision": precision,
            "precisionCap": precision_cap,
            "precisionCapApplied": raw_precision > precision_cap,
            "zScore": z_score,
            "status": "CONFLICT" if abs(z_score) > CONFLICT_Z_THRESHOLD else "ACCEPTED",
            "evidence": [_evidence_provenance(member) for member in members],
        }
        groups.append(group)
        if group["status"] == "CONFLICT":
            conflicts.append(group)
        else:
            accepted.append(group)
    return groups, accepted, conflicts


def _apply_posterior(
    result: dict[str, Any],
    accepted: list[dict[str, Any]],
    prior_mean: float,
    prior_sigma: float,
    sigma_floor: float,
) -> None:
    prior_precision = 1.0 / prior_sigma**2
    posterior_precision = prior_precision + math.fsum(group["precision"] for group in accepted)
    raw_variance = 1.0 / posterior_precision
    posterior_mean = (
        prior_mean * prior_precision
        + math.fsum(group["precision"] * group["estimate"] for group in accepted)
    ) / posterior_precision
    posterior_variance = max(raw_variance, sigma_floor**2)
    result["posterior"] = {
        "mean": posterior_mean,
        "sigma": math.sqrt(posterior_variance),
    }
    result["status"] = "UPDATED_WITH_CONFLICTS" if result["conflicts"] else "UPDATED"
    result["acceptedGroupCount"] = len(accepted)
    result["acceptedEvidenceCount"] = sum(len(group["evidence"]) for group in accepted)
    result["varianceFloorApplied"] = posterior_variance > raw_variance


def _result_for(
    scenario: dict[str, Any],
    parameter: str,
    observations: list[Observation],
    diagnostics: list[dict[str, Any]],
    floors: dict[str, float],
) -> dict[str, Any]:
    scenario_id = str(scenario["id"])
    prior_mean, raw_prior_sigma = _scenario_prior(scenario, parameter)
    prior_sigma = _positive_float(raw_prior_sigma)
    skipped_count = sum(
        diagnostic.get("scenarioId") == scenario_id and diagnostic.get("parameter") == parameter
        for diagnostic in diagnostics
    )
    result = _base_result(scenario_id, parameter, prior_mean, prior_sigma, skipped_count, floors)
    if not observations:
        return result
    if prior_mean is None:
        result["status"] = "SKIPPED_INVALID_PRIOR_MEAN"
        result["skippedEvidenceCount"] += len(observations)
        return result
    if prior_sigma is None:
        result["status"] = (
            "SKIPPED_MISSING_SCENARIO_SIGMA"
            if raw_prior_sigma is None
            else "SKIPPED_INVALID_SCENARIO_SIGMA"
        )
        result["skippedEvidenceCount"] += len(observations)
        return result

    sigma_floor = floors.get(parameter)
    if sigma_floor is None:
        result["status"] = "SKIPPED_MISSING_SIGMA_FLOOR"
        result["skippedEvidenceCount"] += len(observations)
        return result
    if sigma_floor > prior_sigma:
        result["status"] = "SKIPPED_INVALID_SIGMA_FLOOR"
        result["skippedEvidenceCount"] += len(observations)
        return result

    groups, accepted, conflicts = _group_observations(observations, prior_mean, prior_sigma)
    result["independenceGroups"] = groups
    result["conflicts"] = conflicts
    result["conflictEvidenceCount"] = sum(len(group["evidence"]) for group in conflicts)
    if accepted:
        _apply_posterior(result, accepted, prior_mean, prior_sigma, sigma_floor)
    elif conflicts:
        result["status"] = "CONFLICT"
    return result


def build_report(
    config: dict[str, Any],
    evidence: Sequence[EvidenceRow],
    *,
    sigma_floors: Mapping[str, float],
    config_sha256: str = "",
    evidence_sha256: str = "",
    parse_diagnostics: Sequence[dict[str, Any]] = (),
) -> dict[str, Any]:
    """Build deterministic posterior diagnostics without changing any inputs."""
    scenarios = config.get("scenarios")
    if not isinstance(scenarios, list) or not all(
        isinstance(scenario, dict) and isinstance(scenario.get("id"), str) and scenario["id"]
        for scenario in scenarios
    ):
        raise ValueError("Config scenarios must be objects with non-empty string ids")
    scenario_ids = [scenario["id"] for scenario in scenarios]
    if len(set(scenario_ids)) != len(scenario_ids):
        raise ValueError("Config scenario ids must be unique")

    floors = _validate_floors(sigma_floors)
    diagnostics = list(parse_diagnostics)
    buckets: dict[tuple[str, str], list[Observation]] = defaultdict(list)
    known_ids = frozenset(scenario_ids)
    for row in sorted(evidence, key=_row_sort_key):
        observation, diagnostic = _observation_from_row(row, known_ids)
        if diagnostic is not None:
            diagnostics.append(diagnostic)
        if observation is not None:
            parameter = str(observation.record["parameter"])
            scenario_id = str(observation.record["scenarioId"])
            buckets[(scenario_id, parameter)].append(observation)

    results = [
        _result_for(
            scenario,
            parameter,
            buckets[(scenario["id"], parameter)],
            diagnostics,
            floors,
        )
        for scenario in scenarios
        for parameter in PARAMETERS
    ]
    diagnostics.sort(
        key=lambda item: (
            item["line"],
            item["reason"],
            item.get("scenarioId", ""),
            item.get("parameter", ""),
        )
    )
    return {
        "schemaVersion": "1.0.0",
        "diagnosticOnly": True,
        "ticker": str(config.get("symbol") or "").upper(),
        "configSha256": config_sha256,
        "evidenceSha256": evidence_sha256,
        "conflictZThreshold": CONFLICT_Z_THRESHOLD,
        "sigmaFloors": {parameter: floors[parameter] for parameter in sorted(floors)},
        "results": results,
        "diagnostics": diagnostics,
    }


def _parse_sigma_floor(raw: str) -> tuple[str, float]:
    parameter, separator, raw_value = raw.partition("=")
    if not separator or parameter not in PARAMETERS:
        raise argparse.ArgumentTypeError(
            "expected epsCagr=VALUE, exitPe=VALUE, or nearTermCagr=VALUE"
        )
    value = _finite_float(float(raw_value)) if raw_value else None
    if value is None or value < 0:
        raise argparse.ArgumentTypeError("sigma floor must be a finite non-negative number")
    return parameter, value


def _collect_floors(items: Sequence[tuple[str, float]]) -> dict[str, float]:
    floors: dict[str, float] = {}
    for parameter, value in items:
        if parameter in floors:
            raise ValueError(f"Duplicate sigma floor for {parameter}")
        floors[parameter] = value
    return floors


def _round_posterior(parameter: str, value: float) -> float:
    return round(value, PARAMETER_DECIMALS[parameter])


def _validate_incorporated_date(raw: str | None) -> str:
    stamp = date.today().isoformat() if raw is None else raw
    if not ISO_DATE_RE.fullmatch(stamp):
        raise ValueError(f"Invalid --incorporated-at date: {stamp!r}")
    date.fromisoformat(stamp)
    return stamp


def _collect_accepted_updates(
    report: dict[str, Any],
) -> tuple[dict[tuple[str, str], tuple[float, float]], dict[int, str]]:
    updates: dict[tuple[str, str], tuple[float, float]] = {}
    accepted_lines: dict[int, str] = {}
    for item in report.get("results") or []:
        if item.get("status") not in ("UPDATED", "UPDATED_WITH_CONFLICTS"):
            continue
        posterior = item.get("posterior")
        if not isinstance(posterior, dict):
            continue
        mean = _finite_float(posterior.get("mean"))
        sigma = _positive_float(posterior.get("sigma"))
        if mean is None or sigma is None:
            continue
        sid = str(item["scenarioId"])
        param = str(item["parameter"])
        updates[(sid, param)] = (_round_posterior(param, mean), _round_posterior(param, sigma))
        for group in item.get("independenceGroups") or []:
            if group.get("status") != "ACCEPTED":
                continue
            for ev in group.get("evidence") or []:
                accepted_lines[ev["line"]] = ev["evidenceId"]
    return updates, accepted_lines


def _stamped(
    evidence: Path, lines: dict[int, str], stamp: str
) -> tuple[list[dict[str, Any]], str | None]:
    if not lines:
        return [], None
    raw = evidence.read_bytes().decode().splitlines()
    notes = []
    ids = set(lines.values())
    for index, line in enumerate(raw, 1):
        if not line.strip():
            continue
        note = strict_json.loads(line)
        key = evidence_id(note)
        if key not in ids:
            continue
        if lines.get(index) != key:
            raise ValueError("ambiguous duplicate accepted evidence")
        if note.get("incorporated_at") is not None or note.get("valid_to") is not None:
            raise ValueError("cannot reapply incorporated or retired evidence")
        if max(
            date.fromisoformat(note[k]) for k in ("date", "valid_from") if note.get(k)
        ) > date.fromisoformat(stamp):
            raise ValueError("evidence unavailable on incorporation date")
        notes.append(note)
        raw[index - 1] = json.dumps(dict(note, incorporated_at=stamp), ensure_ascii=False)
    if len(notes) != len(ids) or {evidence_id(n) for n in notes} != ids:
        raise ValueError("ambiguous duplicate accepted evidence")
    return notes, "\n".join(raw) + "\n"


def apply_report_to_files(
    report: dict[str, Any],
    config_path: Path,
    evidence_path: Path,
    *,
    incorporated_at: str | None = None,
) -> dict[str, Any]:
    """Atomically apply accepted Bayesian posteriors to config and stamp accepted evidence rows."""
    stamp = _validate_incorporated_date(incorporated_at)
    config_path = source_path(config_path)
    with parameter_store.locked(config_path, evidence_path):
        parameter_store.check(report, config_path, evidence_path)
        config = strict_json.loads(config_path.read_text(encoding="utf-8"))
        raw = evidence_path.read_text(encoding="utf-8") if evidence_path.is_file() else ""
    rows, diagnostics = parse_evidence(raw)
    replay = build_report(config, rows, sigma_floors=report["sigmaFloors"])
    if (
        diagnostics
        or replay["ticker"] != report["ticker"]
        or replay["results"] != report["results"]
    ):
        raise ValueError("posterior report differs from current evidence")
    updates, accepted_lines = _collect_accepted_updates(report)
    applied_params: list[str] = []
    if updates:
        for scen in config.get("scenarios") or []:
            if not isinstance(scen, dict):
                continue
            sid = str(scen.get("id") or "")
            for param in PARAMETERS:
                val = updates.get((sid, param))
                if val is None:
                    continue
                section, mean_field, sigma_field = PARAMETER_PATHS[param]
                bucket = scen.setdefault(section, {})
                bucket[mean_field], bucket[sigma_field] = val
                applied_params.append(f"{sid}.{param}")
        if applied_params:
            notes, stamped = _stamped(evidence_path, accepted_lines, stamp)
            parameter_store.commit(
                config_path,
                evidence_path,
                report,
                config,
                method="parameter_posteriors",
                reasons=dict(
                    incorporatedAt=stamp, floors=report["sigmaFloors"], results=report["results"]
                ),
                notes=notes,
                stamped=stamped,
            )
    return {
        "applied": bool(applied_params),
        "incorporatedAt": stamp,
        "appliedParameters": applied_params,
        "incorporatedLines": sorted(accepted_lines) if applied_params else [],
    }


def _resolve_output(path: Path) -> Path:
    output_root = OUTPUT_DIR.resolve()
    candidate = path if path.is_absolute() else ROOT / path
    resolved = candidate.resolve()
    if not resolved.is_relative_to(output_root):
        raise ValueError(f"Output must be under gitignored {output_root}")
    return resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True)
    parser.add_argument("--analysis-dir", type=Path, default=ANALYSIS_DIR)
    parser.add_argument(
        "--evidence",
        type=Path,
        help="Evidence JSONL path (default: valuation/evidence/<TICKER>.jsonl)",
    )
    parser.add_argument(
        "--sigma-floor",
        action="append",
        default=[],
        type=_parse_sigma_floor,
        metavar="PARAMETER=VALUE",
        help="Required for updates to that parameter; may be supplied once per parameter.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help=f"Write JSON under gitignored {OUTPUT_DIR} instead of stdout.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write accepted posterior means/sigmas to <TICKER>.json and stamp incorporated_at on accepted evidence rows.",
    )
    parser.add_argument(
        "--incorporated-at",
        type=str,
        default=None,
        help="ISO date YYYY-MM-DD stamped onto accepted evidence rows with --apply (default: today).",
    )
    args = parser.parse_args(argv)

    ticker = args.ticker.upper()
    if not SAFE_TICKER_RE.fullmatch(ticker):
        parser.error("Ticker may contain only letters, digits, dots, and hyphens")
    try:
        floors = _collect_floors(args.sigma_floor)
        output_path = _resolve_output(args.output) if args.output else None
        config_path = source_path(args.analysis_dir / f"{ticker}.json")
        evidence_path = args.evidence or evidence_dir(args.analysis_dir) / f"{ticker}.jsonl"
        if args.apply:
            with parameter_store.locked(config_path, evidence_path):
                pass
        config_raw = config_path.read_bytes()
        evidence_raw = evidence_path.read_bytes() if evidence_path.is_file() else b""
        config = strict_json.loads(config_raw.decode("utf-8"))
        if not isinstance(config, dict):
            raise ValueError("Config must contain a JSON object")
        burn_in.rebuild(config)
        evidence_text = evidence_raw.decode("utf-8")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))

    evidence, parse_diagnostics = parse_evidence(evidence_text)
    report = build_report(
        config,
        evidence,
        sigma_floors=floors,
        config_sha256=hashlib.sha256(config_raw).hexdigest(),
        evidence_sha256=hashlib.sha256(evidence_raw).hexdigest(),
        parse_diagnostics=parse_diagnostics,
    )
    if args.apply:
        try:
            apply_summary = apply_report_to_files(
                report, config_path, evidence_path, incorporated_at=args.incorporated_at
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            parser.error(str(exc))
        report["diagnosticOnly"] = False
        report["applySummary"] = apply_summary
    serialized = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(serialized, encoding="utf-8")
    else:
        sys.stdout.write(serialized)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
