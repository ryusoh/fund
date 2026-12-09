"""Evaluate pre-registered numerical parameter forecasts at rolling origins.

Reads the versioned research registry without modifying it. Records remain pending
until resolution and valid pre-resolution uncertainty exist. Point estimates can
be scored without uncertainty, but posterior intervals and coverage require a
prior sigma, observation standard error, sigma floor, and registration timestamp.
No result automatically authorizes production promotion or position sizing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "docs" / "research" / "parameter-evaluations.json"
OUTPUT_DIR = ROOT / ".agents" / "state" / "parameter_evaluations"
CONFLICT_Z_THRESHOLD = 3.0
INTERVAL_Z_SCORE = 1.959963984540054


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _positive_float(value: Any) -> float | None:
    result = _finite_float(value)
    return result if result is not None and result > 0 else None


def _iso_date(value: Any, field: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO date") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{field} must use YYYY-MM-DD")
    return parsed


def _required_number(record: dict[str, Any], field: str, *, positive: bool = False) -> float:
    value = _positive_float(record.get(field)) if positive else _finite_float(record.get(field))
    if value is None:
        qualifier = "positive " if positive else ""
        raise ValueError(
            f"{record.get('evaluationId', 'evaluation')} has invalid {field}; expected {qualifier}number"
        )
    return value


def _resolution(record: dict[str, Any], as_of: date) -> tuple[date | None, float | None, str]:
    resolution = record.get("resolution")
    if not isinstance(resolution, dict):
        return None, None, "PENDING"
    raw_values = [resolution.get(field) for field in ("resolvedAt", "terminalValue", "sourceUrl")]
    if all(value is None for value in raw_values):
        return None, None, "PENDING"
    if resolution.get("resolvedAt") is None:
        return None, None, "INCOMPLETE"
    resolved_at = _iso_date(resolution.get("resolvedAt"), "resolution.resolvedAt")
    if resolved_at > as_of:
        return None, None, "PENDING"
    terminal_value = _finite_float(resolution.get("terminalValue"))
    source_url = resolution.get("sourceUrl")
    if terminal_value is None or not isinstance(source_url, str) or not source_url.strip():
        return None, None, "INCOMPLETE"
    return resolved_at, terminal_value, "RESOLVED"


def _uncertainty(
    record: dict[str, Any], as_of: date, resolved_at: date | None
) -> tuple[dict[str, float] | None, str]:
    raw_values = [record.get(field) for field in ("priorSigma", "standardError", "sigmaFloor")]
    if all(value is None for value in raw_values):
        return None, "MISSING"
    prior_sigma = _positive_float(raw_values[0])
    standard_error = _positive_float(raw_values[1])
    sigma_floor = _finite_float(raw_values[2])
    if (
        prior_sigma is None
        or standard_error is None
        or sigma_floor is None
        or sigma_floor < 0
        or sigma_floor > prior_sigma
    ):
        return None, "INVALID_VALUES"
    registered_at_raw = record.get("uncertaintyRegisteredAt")
    if registered_at_raw is None:
        return None, "MISSING_REGISTRATION_DATE"
    registered_at = _iso_date(registered_at_raw, "uncertaintyRegisteredAt")
    if registered_at > as_of:
        return None, "NOT_YET_REGISTERED"
    if resolved_at is not None and registered_at > resolved_at:
        return None, "REGISTERED_AFTER_RESOLUTION"
    values = {
        "priorSigma": prior_sigma,
        "standardError": standard_error,
        "sigmaFloor": sigma_floor,
    }
    return values, "READY"


def _errors(estimate: float, realized: float) -> dict[str, Any]:
    signed = estimate - realized
    return {
        "estimate": estimate,
        "signedError": signed,
        "absoluteError": abs(signed),
    }


def _interval_covered(mean: float, sigma: float, realized: float) -> bool:
    return abs(realized - mean) <= INTERVAL_Z_SCORE * sigma


def _posterior(
    baseline: float, diagnostic: float, uncertainty: dict[str, float], realized: float
) -> dict[str, Any]:
    prior_sigma = uncertainty["priorSigma"]
    observation_precision = 1.0 / uncertainty["standardError"] ** 2
    z_score = (diagnostic - baseline) / math.sqrt(prior_sigma**2 + 1.0 / observation_precision)
    if abs(z_score) > CONFLICT_Z_THRESHOLD:
        mean = baseline
        variance = prior_sigma**2
        conflict = True
        floor_applied = False
    else:
        prior_precision = 1.0 / prior_sigma**2
        posterior_precision = prior_precision + observation_precision
        mean = (
            baseline * prior_precision + diagnostic * observation_precision
        ) / posterior_precision
        raw_variance = 1.0 / posterior_precision
        variance = max(raw_variance, uncertainty["sigmaFloor"] ** 2)
        conflict = False
        floor_applied = variance > raw_variance
    sigma = math.sqrt(variance)
    return {
        "mean": mean,
        "sigma": sigma,
        "signedError": mean - realized,
        "absoluteError": abs(mean - realized),
        "intervalCovered": _interval_covered(mean, sigma, realized),
        "zScore": z_score,
        "conflict": conflict,
        "varianceFloorApplied": floor_applied,
    }


def _base_result(record: dict[str, Any], as_of: date) -> dict[str, Any]:
    expected_by = _iso_date(record.get("expectedResolutionBy"), "expectedResolutionBy")
    return {
        "evaluationId": record["evaluationId"],
        "ticker": record["ticker"],
        "parameter": record["parameter"],
        "scenarioReference": record.get("scenarioReference"),
        "registeredAt": record["registeredAt"],
        "diagnosticOriginDate": record["diagnosticOriginDate"],
        "baselineRegistrationDate": record["baselineRegistrationDate"],
        "independenceGroup": record["independenceGroup"],
        "asOf": as_of.isoformat(),
        "expectedResolutionBy": expected_by.isoformat(),
        "status": "PENDING_UNCERTAINTY_AND_RESOLUTION",
        "overdue": as_of > expected_by,
        "resolutionStatus": "PENDING",
        "uncertaintyStatus": "MISSING",
        "realizedValue": None,
        "baseline": {"estimate": _required_number(record, "baselineEstimate")},
        "diagnostic": {"estimate": _required_number(record, "diagnosticEstimate")},
        "posterior": None,
    }


def evaluate_record(record: dict[str, Any], as_of: date) -> dict[str, Any]:
    """Evaluate one frozen registration as of a historical cutoff."""
    result = _base_result(record, as_of)
    registered_at = _iso_date(record["registeredAt"], "registeredAt")
    diagnostic_origin = _iso_date(record["diagnosticOriginDate"], "diagnosticOriginDate")
    baseline_registration = _iso_date(
        record["baselineRegistrationDate"], "baselineRegistrationDate"
    )
    if max(registered_at, diagnostic_origin, baseline_registration) > as_of:
        result["status"] = "NOT_YET_REGISTERED"
        return result

    resolved_at, terminal_value, resolution_status = _resolution(record, as_of)
    result["resolutionStatus"] = resolution_status
    if resolved_at is None or terminal_value is None:
        _uncertainty_values, uncertainty_status = _uncertainty(record, as_of, None)
        result["uncertaintyStatus"] = uncertainty_status
        if resolution_status == "INCOMPLETE":
            result["status"] = "PENDING_INVALID_RESOLUTION"
        elif uncertainty_status == "READY":
            result["status"] = "PENDING_RESOLUTION"
        return result

    if max(registered_at, diagnostic_origin, baseline_registration) > resolved_at:
        result["status"] = "INVALID_ORIGIN_TIMING"
        result["overdue"] = False
        return result
    if terminal_value <= 0:
        result["status"] = "UNDEFINED_RESOLUTION"
        result["resolutionStatus"] = "NONPOSITIVE_TERMINAL_VALUE"
        result["overdue"] = False
        return result

    years = _required_number(record, "years", positive=True)
    starting_value = _required_number(record, "startingValue", positive=True)
    realized = (terminal_value / starting_value) ** (1.0 / years) - 1.0
    result["realizedValue"] = realized
    result["overdue"] = False
    result["baseline"].update(_errors(result["baseline"]["estimate"], realized))
    result["diagnostic"].update(_errors(result["diagnostic"]["estimate"], realized))

    uncertainty, uncertainty_status = _uncertainty(record, as_of, resolved_at)
    result["uncertaintyStatus"] = uncertainty_status
    if uncertainty is None:
        result["status"] = "POINT_ESTIMATE_ONLY"
        return result

    posterior = _posterior(
        result["baseline"]["estimate"],
        result["diagnostic"]["estimate"],
        uncertainty,
        realized,
    )
    result["posterior"] = posterior
    result["baseline"]["intervalCovered"] = _interval_covered(
        result["baseline"]["estimate"], uncertainty["priorSigma"], realized
    )
    result["diagnostic"]["intervalCovered"] = _interval_covered(
        result["diagnostic"]["estimate"], uncertainty["standardError"], realized
    )
    result["status"] = "EVALUATED"
    return result


def _metric_summary(results: Sequence[dict[str, Any]], arm: str) -> dict[str, Any]:
    errors = [
        result[arm]["signedError"]
        for result in results
        if result.get(arm) is not None and "signedError" in result[arm]
    ]
    coverage = [
        result[arm]["intervalCovered"]
        for result in results
        if result.get(arm) is not None and "intervalCovered" in result[arm]
    ]
    count = len(errors)
    return {
        "count": count,
        "meanSignedError": math.fsum(errors) / count if count else None,
        "meanAbsoluteError": math.fsum(abs(error) for error in errors) / count if count else None,
        "rootMeanSquaredError": (
            math.sqrt(math.fsum(error * error for error in errors) / count) if count else None
        ),
        "intervalCoverageCount": len(coverage),
        "intervalCoverage": math.fsum(coverage) / len(coverage) if coverage else None,
    }


def build_report(
    registry: dict[str, Any],
    *,
    as_of: date,
    registry_sha256: str = "",
    evaluation_id: str | None = None,
) -> dict[str, Any]:
    """Evaluate all selected registrations and summarize comparable errors."""
    registrations = registry.get("evaluations")
    if not isinstance(registrations, list) or not all(
        isinstance(record, dict) and isinstance(record.get("evaluationId"), str)
        for record in registrations
    ):
        raise ValueError("Registry evaluations must be objects with string evaluationIds")
    identifiers = [record["evaluationId"] for record in registrations]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Registry evaluationIds must be unique")
    if evaluation_id is not None:
        registrations = [
            record for record in registrations if record["evaluationId"] == evaluation_id
        ]
        if not registrations:
            raise ValueError(f"Unknown evaluationId: {evaluation_id}")

    results = [evaluate_record(record, as_of) for record in registrations]
    results.sort(key=lambda result: (result["diagnosticOriginDate"], result["evaluationId"]))
    evaluated = [result for result in results if result["status"] == "EVALUATED"]
    return {
        "schemaVersion": "1.0.0",
        "diagnosticOnly": True,
        "asOf": as_of.isoformat(),
        "registrySha256": registry_sha256,
        "conflictZThreshold": CONFLICT_Z_THRESHOLD,
        "intervalZScore": INTERVAL_Z_SCORE,
        "evaluationCount": len(results),
        "statusCounts": dict(sorted(Counter(result["status"] for result in results).items())),
        "metrics": {
            "baseline": _metric_summary(results, "baseline"),
            "diagnosticPointEstimate": _metric_summary(results, "diagnostic"),
            "posterior": _metric_summary(evaluated, "posterior"),
        },
        "productionAssessment": (
            "HUMAN_REVIEW_REQUIRED" if evaluated else "INSUFFICIENT_RESOLVED_DATA"
        ),
        "results": results,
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
    parser.add_argument("--registry", type=Path, default=REGISTRY_PATH)
    parser.add_argument("--evaluation-id")
    parser.add_argument("--as-of", default=date.today().isoformat())
    parser.add_argument(
        "--output",
        type=Path,
        help=f"Write JSON under gitignored {OUTPUT_DIR} instead of stdout.",
    )
    args = parser.parse_args(argv)
    try:
        as_of = _iso_date(args.as_of, "as-of")
        registry_raw = args.registry.read_bytes()
        registry = json.loads(registry_raw)
        if not isinstance(registry, dict):
            raise ValueError("Registry must contain a JSON object")
        output_path = _resolve_output(args.output) if args.output else None
        report = build_report(
            registry,
            as_of=as_of,
            registry_sha256=hashlib.sha256(registry_raw).hexdigest(),
            evaluation_id=args.evaluation_id,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        parser.error(str(exc))

    serialized = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(serialized, encoding="utf-8")
    else:
        sys.stdout.write(serialized)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
