"""Tests for pre-registered rolling-origin parameter evaluation."""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest

from scripts.analysis import rolling_origin_evaluation
from scripts.analysis.rolling_origin_evaluation import build_report, evaluate_record, main


def _record() -> dict[str, Any]:
    return {
        "evaluationId": "TEST-FIXED-EPS-CAGR",
        "registeredAt": "2020-01-01",
        "diagnosticOriginDate": "2020-01-01",
        "baselineRegistrationDate": "2020-01-01",
        "ticker": "TEST",
        "parameter": "fixedHorizonEpsCagr",
        "scenarioReference": "base",
        "startFiscalYear": 2019,
        "endFiscalYear": 2020,
        "years": 1,
        "startingValue": 1.0,
        "valueBasis": "GAAP diluted EPS",
        "baselineEstimate": 0.15,
        "diagnosticTerminalValue": 1.31,
        "diagnosticEstimate": 0.31,
        "priorSigma": 0.05,
        "standardError": 0.04,
        "sigmaFloor": 0.0,
        "uncertaintyRegisteredAt": "2020-06-01",
        "independenceGroup": "test-independent-review",
        "resolutionSource": "first FY2020 10-K",
        "expectedResolutionBy": "2021-02-28",
        "resolution": {"resolvedAt": None, "terminalValue": None, "sourceUrl": None},
    }


def _resolve(record: dict[str, Any], terminal: float = 1.25) -> dict[str, Any]:
    resolved = copy.deepcopy(record)
    resolved["resolution"] = {
        "resolvedAt": "2021-02-15",
        "terminalValue": terminal,
        "sourceUrl": "https://example.invalid/fy2020-10k",
    }
    return resolved


def _registry(*records: dict[str, Any]) -> dict[str, Any]:
    return {"schemaVersion": "1.0.0", "evaluations": list(records)}


def _result(report: dict[str, Any], index: int = 0) -> dict[str, Any]:
    return cast(dict[str, Any], report["results"][index])


def test_unresolved_record_with_missing_uncertainty_stays_pending() -> None:
    result = evaluate_record(
        _record()
        | {
            "priorSigma": None,
            "standardError": None,
            "sigmaFloor": None,
            "uncertaintyRegisteredAt": None,
        },
        date(2020, 12, 1),
    )

    assert result["status"] == "PENDING_UNCERTAINTY_AND_RESOLUTION"
    assert result["resolutionStatus"] == "PENDING"
    assert result["uncertaintyStatus"] == "MISSING"
    assert result["overdue"] is False
    assert result["realizedValue"] is None
    assert result["posterior"] is None


def test_valid_uncertainty_without_resolution_is_pending_then_overdue() -> None:
    pending = evaluate_record(_record(), date(2021, 2, 28))
    overdue = evaluate_record(_record(), date(2021, 3, 1))

    assert pending["status"] == "PENDING_RESOLUTION"
    assert pending["uncertaintyStatus"] == "READY"
    assert pending["overdue"] is False
    assert overdue["status"] == "PENDING_RESOLUTION"
    assert overdue["overdue"] is True


def test_historical_cutoff_hides_later_registration_and_resolution() -> None:
    record = _resolve(_record())
    not_registered = evaluate_record(record, date(2019, 12, 31))
    before_resolution = evaluate_record(record, date(2021, 2, 14))

    assert not_registered["status"] == "NOT_YET_REGISTERED"
    assert not_registered["realizedValue"] is None
    assert before_resolution["status"] == "PENDING_RESOLUTION"
    assert before_resolution["realizedValue"] is None


def test_incomplete_resolution_remains_pending_without_crashing() -> None:
    record = _record()
    record["resolution"] = {
        "resolvedAt": None,
        "terminalValue": 1.25,
        "sourceUrl": None,
    }
    result = evaluate_record(record, date(2021, 3, 1))

    assert result["status"] == "PENDING_INVALID_RESOLUTION"
    assert result["resolutionStatus"] == "INCOMPLETE"
    assert result["realizedValue"] is None


def test_nonpositive_terminal_value_is_explicitly_undefined() -> None:
    result = evaluate_record(_resolve(_record(), terminal=0.0), date(2021, 3, 1))

    assert result["status"] == "UNDEFINED_RESOLUTION"
    assert result["resolutionStatus"] == "NONPOSITIVE_TERMINAL_VALUE"
    assert result["realizedValue"] is None


def test_origin_or_registration_after_resolution_is_rejected() -> None:
    record = _resolve(_record())
    record["diagnosticOriginDate"] = "2021-02-16"
    result = evaluate_record(record, date(2021, 3, 1))

    assert result["status"] == "INVALID_ORIGIN_TIMING"
    assert result["realizedValue"] is None


def test_point_estimate_scores_do_not_require_uncertainty() -> None:
    record = _resolve(
        _record()
        | {
            "priorSigma": None,
            "standardError": None,
            "sigmaFloor": None,
            "uncertaintyRegisteredAt": None,
        }
    )
    report = build_report(_registry(record), as_of=date(2021, 3, 1))
    result = _result(report)

    assert result["status"] == "POINT_ESTIMATE_ONLY"
    assert result["realizedValue"] == pytest.approx(0.25)
    assert result["baseline"]["signedError"] == pytest.approx(-0.10)
    assert result["baseline"]["absoluteError"] == pytest.approx(0.10)
    assert result["diagnostic"]["signedError"] == pytest.approx(0.06)
    assert result["posterior"] is None
    assert report["metrics"]["baseline"]["count"] == 1
    assert report["metrics"]["diagnosticPointEstimate"]["meanAbsoluteError"] == pytest.approx(0.06)
    assert report["metrics"]["posterior"]["count"] == 0
    assert report["productionAssessment"] == "INSUFFICIENT_RESOLVED_DATA"


def test_resolved_gaussian_posterior_errors_and_coverage() -> None:
    report = build_report(_registry(_resolve(_record())), as_of=date(2021, 3, 1))
    result = _result(report)

    assert result["status"] == "EVALUATED"
    assert result["uncertaintyStatus"] == "READY"
    assert result["posterior"]["mean"] == pytest.approx(0.2475609756)
    assert result["posterior"]["sigma"] == pytest.approx(0.0312347524)
    assert result["posterior"]["signedError"] == pytest.approx(-0.0024390244)
    assert result["posterior"]["conflict"] is False
    assert result["baseline"]["intervalCovered"] is False
    assert result["diagnostic"]["intervalCovered"] is True
    assert result["posterior"]["intervalCovered"] is True
    assert report["metrics"]["posterior"]["count"] == 1
    assert report["metrics"]["posterior"]["intervalCoverage"] == 1.0
    assert report["productionAssessment"] == "HUMAN_REVIEW_REQUIRED"


def test_conflict_excludes_observation_and_preserves_prior() -> None:
    record = _record()
    record["diagnosticEstimate"] = 0.50
    record["standardError"] = 0.01
    result = evaluate_record(_resolve(record), date(2021, 3, 1))

    assert result["status"] == "EVALUATED"
    assert result["posterior"]["conflict"] is True
    assert result["posterior"]["mean"] == result["baseline"]["estimate"]
    assert result["posterior"]["sigma"] == record["priorSigma"]


def test_sigma_floor_is_applied_and_disclosed() -> None:
    record = _record()
    record["diagnosticEstimate"] = 0.16
    record["standardError"] = 0.001
    record["sigmaFloor"] = 0.02
    result = evaluate_record(_resolve(record), date(2021, 3, 1))

    assert result["posterior"]["conflict"] is False
    assert result["posterior"]["sigma"] == pytest.approx(0.02)
    assert result["posterior"]["varianceFloorApplied"] is True


@pytest.mark.parametrize(
    ("updates", "expected_status"),
    [
        ({"uncertaintyRegisteredAt": None}, "MISSING_REGISTRATION_DATE"),
        ({"priorSigma": 0}, "INVALID_VALUES"),
        ({"standardError": -0.1}, "INVALID_VALUES"),
        ({"sigmaFloor": 0.06}, "INVALID_VALUES"),
        ({"uncertaintyRegisteredAt": "2021-02-16"}, "REGISTERED_AFTER_RESOLUTION"),
        ({"uncertaintyRegisteredAt": "2021-03-02"}, "NOT_YET_REGISTERED"),
    ],
)
def test_invalid_uncertainty_cannot_create_posterior(
    updates: dict[str, Any], expected_status: str
) -> None:
    record = _resolve(_record() | updates)
    result = evaluate_record(record, date(2021, 3, 1))

    assert result["status"] == "POINT_ESTIMATE_ONLY"
    assert result["uncertaintyStatus"] == expected_status
    assert result["posterior"] is None


def test_multiple_origins_have_separate_point_and_posterior_sample_counts() -> None:
    evaluated = _resolve(_record())
    later = _record()
    later.update(
        {
            "evaluationId": "TEST-SECOND-ORIGIN",
            "registeredAt": "2020-02-01",
            "diagnosticOriginDate": "2020-02-01",
            "baselineRegistrationDate": "2020-02-01",
            "priorSigma": None,
            "standardError": None,
            "sigmaFloor": None,
            "uncertaintyRegisteredAt": None,
        }
    )
    point_only = _resolve(later)
    report = build_report(_registry(point_only, evaluated), as_of=date(2021, 3, 1))

    assert report["statusCounts"] == {"EVALUATED": 1, "POINT_ESTIMATE_ONLY": 1}
    assert report["metrics"]["baseline"]["count"] == 2
    assert report["metrics"]["diagnosticPointEstimate"]["count"] == 2
    assert report["metrics"]["posterior"]["count"] == 1
    assert _result(report, 0)["evaluationId"] == "TEST-FIXED-EPS-CAGR"
    assert _result(report, 1)["evaluationId"] == "TEST-SECOND-ORIGIN"


def test_registry_validation_and_evaluation_filter() -> None:
    record = _record()
    with pytest.raises(ValueError, match="must be unique"):
        build_report(_registry(record, copy.deepcopy(record)), as_of=date(2021, 1, 1))
    with pytest.raises(ValueError, match="Unknown evaluationId"):
        build_report(_registry(record), as_of=date(2021, 1, 1), evaluation_id="MISSING")
    with pytest.raises(ValueError, match="string evaluationIds"):
        build_report({"evaluations": [{}]}, as_of=date(2021, 1, 1))

    report = build_report(
        _registry(record), as_of=date(2021, 1, 1), evaluation_id="TEST-FIXED-EPS-CAGR"
    )
    assert report["evaluationCount"] == 1


def test_invalid_dates_and_numbers_fail_closed() -> None:
    with pytest.raises(ValueError, match="registeredAt must be an ISO date"):
        evaluate_record(_record() | {"registeredAt": "2020-02-30"}, date(2021, 1, 1))
    with pytest.raises(ValueError, match="invalid baselineEstimate"):
        evaluate_record(_record() | {"baselineEstimate": True}, date(2021, 1, 1))
    resolved = _resolve(_record())
    resolved["years"] = 0
    with pytest.raises(ValueError, match="invalid years"):
        evaluate_record(resolved, date(2021, 3, 1))


def test_real_anet_registration_is_pending_and_read_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    registry_path = rolling_origin_evaluation.REGISTRY_PATH
    before = registry_path.read_bytes()

    assert main(["--as-of", "2026-12-09"]) == 0
    report = json.loads(capsys.readouterr().out)

    assert registry_path.read_bytes() == before
    assert report["registrySha256"] == hashlib.sha256(before).hexdigest()
    assert report["evaluationCount"] == 1
    assert _result(report)["evaluationId"] == "ANET-FIXED-EPS-CAGR-FY2025-FY2030"
    assert _result(report)["status"] == "PENDING_UNCERTAINTY_AND_RESOLUTION"
    assert _result(report)["posterior"] is None
    assert report["productionAssessment"] == "INSUFFICIENT_RESOLVED_DATA"


def test_cli_file_output_is_gitignored_and_filterable(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output_root = tmp_path / "state" / "parameter_evaluations"
    output_path = output_root / "anet.json"
    monkeypatch.setattr(rolling_origin_evaluation, "OUTPUT_DIR", output_root)

    assert (
        main(
            [
                "--as-of",
                "2026-12-09",
                "--evaluation-id",
                "ANET-FIXED-EPS-CAGR-FY2025-FY2030",
                "--output",
                str(output_path),
            ]
        )
        == 0
    )
    assert capsys.readouterr().out == ""
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["evaluationCount"] == 1
    assert _result(report)["status"] == "PENDING_UNCERTAINTY_AND_RESOLUTION"


def test_cli_rejects_output_outside_gitignored_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rolling_origin_evaluation, "OUTPUT_DIR", tmp_path / "state")
    with pytest.raises(SystemExit):
        main(
            [
                "--as-of",
                "2026-12-09",
                "--output",
                str(tmp_path / "tracked.json"),
            ]
        )
    assert not (tmp_path / "tracked.json").exists()
