"""Acceptance tests for guarded offline scenario-parameter diagnostics."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import parameter_posteriors
from scripts.analysis.parameter_posteriors import EvidenceRow, build_report, main, parse_evidence


def _config(eps_sigma: Any = 0.05) -> dict[str, Any]:
    return {
        "symbol": "X",
        "scenarios": [
            {
                "id": "base",
                "growth": {"epsCagr": 0.15, "epsCagrSigma": eps_sigma},
                "valuation": {"exitPe": 20.0, "exitPeSigma": 2.0},
            }
        ],
    }


def _evidence(**overrides: Any) -> dict[str, Any]:
    record = {
        "date": "2026-11-05",
        "claim": "Sourced FY2027 operating-EPS CAGR estimate",
        "source_url": "https://example.invalid/source",
        "direction": "bullish",
        "strength": 0.7,
        "parameter": "epsCagr",
        "estimate": 0.31,
        "standardError": 0.04,
        "scenarioId": "base",
        "independenceGroup": "fy2027-operating-eps-review",
        "valid_to": None,
    }
    record.update(overrides)
    return record


def _rows(*records: dict[str, Any]) -> list[EvidenceRow]:
    return [EvidenceRow(line=index, record=record) for index, record in enumerate(records, 1)]


def _report(
    records: list[dict[str, Any]], *, config: dict[str, Any] | None = None, floor: float = 0.0
) -> dict[str, Any]:
    return build_report(config or _config(), _rows(*records), sigma_floors={"epsCagr": floor})


def _result(report: dict[str, Any], parameter: str = "epsCagr") -> dict[str, Any]:
    results: list[dict[str, Any]] = report["results"]
    return next(
        result
        for result in results
        if result["scenarioId"] == "base" and result["parameter"] == parameter
    )


def _assert_no_sizing_or_verdicts(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = key.lower()
            assert "kelly" not in normalized
            assert "verdict" not in normalized
            assert normalized not in {"targetweight", "positionsize", "scenariorewrites"}
            _assert_no_sizing_or_verdicts(child)
    elif isinstance(value, list):
        for child in value:
            _assert_no_sizing_or_verdicts(child)


def test_golden_gaussian_update_and_diagnostic_only_output() -> None:
    report = _report([_evidence()])
    result = _result(report)

    assert report["diagnosticOnly"] is True
    assert result["status"] == "UPDATED"
    assert result["posterior"]["mean"] == pytest.approx(0.2476, abs=0.0001)
    assert result["posterior"]["sigma"] == pytest.approx(0.0312, abs=0.0001)
    assert result["acceptedGroupCount"] == 1
    assert result["acceptedEvidenceCount"] == 1
    assert result["skippedEvidenceCount"] == 0
    assert result["conflictEvidenceCount"] == 0
    _assert_no_sizing_or_verdicts(report)


def test_correlated_group_precision_is_capped_and_duplicates_do_not_sharpen() -> None:
    observation = _evidence(estimate=0.16)
    single = _result(_report([observation]))
    duplicate = _result(_report([observation, dict(observation)]))
    separate = _result(
        _report(
            [
                observation,
                _evidence(estimate=0.16, independenceGroup="independent-review"),
            ]
        )
    )

    assert duplicate["posterior"] == single["posterior"]
    group = duplicate["independenceGroups"][0]
    assert group["rawPrecision"] == pytest.approx(2 * group["precision"])
    assert group["precision"] == group["precisionCap"]
    assert group["precisionCapApplied"] is True
    assert separate["posterior"]["sigma"] < single["posterior"]["sigma"]
    assert separate["acceptedGroupCount"] == 2


def test_shuffling_rows_preserves_numerical_results_but_not_raw_locators() -> None:
    records = [
        _evidence(estimate=0.12, standardError=0.04, independenceGroup="a"),
        _evidence(estimate=0.16, standardError=0.06, independenceGroup="a"),
        _evidence(estimate=0.20, standardError=0.05, independenceGroup="b"),
    ]
    forward = _result(_report(records))
    reverse = _result(_report(list(reversed(records))))

    assert reverse["posterior"] == forward["posterior"]
    assert [group["status"] for group in reverse["independenceGroups"]] == [
        group["status"] for group in forward["independenceGroups"]
    ]
    assert [group["estimate"] for group in reverse["independenceGroups"]] == [
        group["estimate"] for group in forward["independenceGroups"]
    ]
    forward_lines = [
        evidence["line"]
        for group in forward["independenceGroups"]
        for evidence in group["evidence"]
    ]
    reverse_lines = [
        evidence["line"]
        for group in reverse["independenceGroups"]
        for evidence in group["evidence"]
    ]
    assert reverse_lines != forward_lines


def test_conflict_is_excluded_without_widening_prior() -> None:
    result = _result(_report([_evidence(estimate=0.50, standardError=0.01)]))

    assert result["status"] == "CONFLICT"
    assert result["posterior"] == result["prior"]
    assert result["posterior"]["sigma"] == 0.05
    assert result["acceptedEvidenceCount"] == 0
    assert result["conflictEvidenceCount"] == 1
    assert result["conflicts"][0]["status"] == "CONFLICT"
    assert result["conflicts"][0]["evidence"][0]["line"] == 1


def test_accepted_group_still_updates_when_another_group_conflicts() -> None:
    result = _result(
        _report(
            [
                _evidence(estimate=0.16, independenceGroup="accepted"),
                _evidence(estimate=0.50, standardError=0.01, independenceGroup="conflict"),
            ]
        )
    )

    assert result["status"] == "UPDATED_WITH_CONFLICTS"
    assert result["acceptedGroupCount"] == 1
    assert result["acceptedEvidenceCount"] == 1
    assert result["conflictEvidenceCount"] == 1


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ("parameter", "MISSING_PARAMETER"),
        ("estimate", "MISSING_ESTIMATE"),
        ("standardError", "MISSING_STANDARD_ERROR"),
        ("scenarioId", "MISSING_SCENARIO_ID"),
        ("independenceGroup", "MISSING_INDEPENDENCE_GROUP"),
    ],
)
def test_missing_numerical_or_mapping_fields_skip_without_failure(field: str, reason: str) -> None:
    record = _evidence()
    del record[field]
    report = _report([record])

    assert [diagnostic["reason"] for diagnostic in report["diagnostics"]] == [reason]
    assert _result(report)["acceptedEvidenceCount"] == 0
    assert _result(report)["posterior"] == _result(report)["prior"]


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"parameter": "price"}, "INVALID_PARAMETER"),
        ({"estimate": "0.2"}, "INVALID_ESTIMATE"),
        ({"estimate": float("nan")}, "INVALID_ESTIMATE"),
        ({"standardError": 0}, "INVALID_STANDARD_ERROR"),
        ({"standardError": True}, "INVALID_STANDARD_ERROR"),
        ({"scenarioId": "unknown"}, "UNKNOWN_SCENARIO"),
        ({"independenceGroup": " "}, "MISSING_INDEPENDENCE_GROUP"),
        ({"valid_to": "2026-12-01"}, "INACTIVE_OR_INVALID_EVIDENCE"),
        ({"date": "2026-02-30"}, "INACTIVE_OR_INVALID_EVIDENCE"),
        ({"strength": 1.1}, "INACTIVE_OR_INVALID_EVIDENCE"),
    ],
)
def test_invalid_or_inactive_evidence_is_skipped(overrides: dict[str, Any], reason: str) -> None:
    report = _report([_evidence(**overrides)])
    assert [diagnostic["reason"] for diagnostic in report["diagnostics"]] == [reason]
    assert _result(report)["acceptedEvidenceCount"] == 0


def test_legacy_evidence_remains_valid_and_produces_skip_diagnostic() -> None:
    legacy = _evidence()
    for field in ("parameter", "estimate", "standardError", "scenarioId", "independenceGroup"):
        del legacy[field]
    report = _report([legacy])

    assert report["diagnostics"] == [{"line": 1, "reason": "MISSING_PARAMETER"}]
    assert _result(report)["status"] == "NO_NUMERICAL_EVIDENCE"


@pytest.mark.parametrize(
    ("sigma", "status"),
    [(None, "SKIPPED_MISSING_SCENARIO_SIGMA"), (0, "SKIPPED_INVALID_SCENARIO_SIGMA")],
)
def test_missing_or_invalid_scenario_sigma_skips_update(sigma: Any, status: str) -> None:
    result = _result(_report([_evidence()], config=_config(eps_sigma=sigma)))
    assert result["status"] == status
    assert result["posterior"] == result["prior"]
    assert result["skippedEvidenceCount"] == 1


def test_sigma_floor_is_enforced_and_disclosed() -> None:
    result = _result(_report([_evidence(estimate=0.16, standardError=0.001)], floor=0.02))

    assert result["status"] == "UPDATED"
    assert result["sigmaFloor"] == 0.02
    assert result["varianceFloor"] == pytest.approx(0.0004)
    assert result["posterior"]["sigma"] == pytest.approx(0.02)
    assert result["varianceFloorApplied"] is True


def test_missing_or_oversized_sigma_floor_skips_update() -> None:
    without_floor = build_report(_config(), _rows(_evidence()), sigma_floors={})
    assert _result(without_floor)["status"] == "SKIPPED_MISSING_SIGMA_FLOOR"

    oversized = _report([_evidence()], floor=0.06)
    assert _result(oversized)["status"] == "SKIPPED_INVALID_SIGMA_FLOOR"
    assert _result(oversized)["posterior"] == _result(oversized)["prior"]


def test_exit_pe_uses_valuation_prior_and_unit_specific_floor() -> None:
    record = _evidence(parameter="exitPe", estimate=22.0, standardError=1.0)
    report = build_report(
        _config(),
        _rows(record),
        sigma_floors={"epsCagr": 0.01, "exitPe": 0.5},
    )
    result = _result(report, parameter="exitPe")

    assert result["status"] == "UPDATED"
    assert result["posterior"]["mean"] == pytest.approx(21.6)
    assert result["posterior"]["sigma"] == pytest.approx(0.894427, abs=0.000001)
    assert result["sigmaFloor"] == 0.5


def test_parse_evidence_retains_lines_and_reports_bad_json() -> None:
    raw = f"\nnot-json\n[]\n{json.dumps(_evidence())}\n"
    rows, diagnostics = parse_evidence(raw)

    assert [row.line for row in rows] == [4]
    assert diagnostics == [
        {"line": 2, "reason": "INVALID_JSON"},
        {"line": 3, "reason": "EXPECTED_OBJECT"},
    ]


def test_invalid_configs_and_floors_fail_closed() -> None:
    with pytest.raises(ValueError, match="non-empty string ids"):
        build_report({}, [], sigma_floors={})

    duplicate = _config()
    duplicate["scenarios"].append(dict(duplicate["scenarios"][0]))
    with pytest.raises(ValueError, match="must be unique"):
        build_report(duplicate, [], sigma_floors={})

    with pytest.raises(ValueError, match="Unsupported sigma-floor"):
        build_report(_config(), [], sigma_floors={"price": 1.0})
    with pytest.raises(ValueError, match="finite non-negative"):
        build_report(_config(), [], sigma_floors={"epsCagr": -0.1})


def test_cli_writes_read_only_output_under_gitignored_state(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    config_path = analysis_dir / "X.json"
    (analysis_dir / "evidence").mkdir()
    evidence_path = analysis_dir / "evidence/X.jsonl"
    config_path.write_text(json.dumps(_config()), encoding="utf-8")
    evidence_path.write_text(json.dumps(_evidence()) + "\n", encoding="utf-8")
    config_before = config_path.read_bytes()
    evidence_before = evidence_path.read_bytes()
    output_root = tmp_path / "state" / "parameter_posteriors"
    monkeypatch.setattr(parameter_posteriors, "OUTPUT_DIR", output_root)
    output_path = output_root / "custom.json"

    exit_code = main(
        [
            "--ticker",
            "x",
            "--analysis-dir",
            str(analysis_dir),
            "--sigma-floor",
            "epsCagr=0.01",
            "--output",
            str(output_path),
        ]
    )

    assert exit_code == 0
    assert capsys.readouterr().out == ""
    assert config_path.read_bytes() == config_before
    assert evidence_path.read_bytes() == evidence_before
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["configSha256"] == hashlib.sha256(config_before).hexdigest()
    assert report["evidenceSha256"] == hashlib.sha256(evidence_before).hexdigest()
    assert _result(report)["status"] == "UPDATED"
    _assert_no_sizing_or_verdicts(report)


def test_cli_stdout_tolerates_missing_evidence_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "X.json").write_text(json.dumps(_config()), encoding="utf-8")

    assert main(["--ticker", "X", "--analysis-dir", str(analysis_dir)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["evidenceSha256"] == hashlib.sha256(b"").hexdigest()
    assert _result(report)["status"] == "NO_NUMERICAL_EVIDENCE"


def test_cli_rejects_output_outside_gitignored_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "X.json").write_text(json.dumps(_config()), encoding="utf-8")
    monkeypatch.setattr(parameter_posteriors, "OUTPUT_DIR", tmp_path / "state")

    with pytest.raises(SystemExit):
        main(
            [
                "--ticker",
                "X",
                "--analysis-dir",
                str(analysis_dir),
                "--output",
                str(tmp_path / "tracked.json"),
            ]
        )
    assert not (tmp_path / "tracked.json").exists()


@pytest.mark.parametrize("raw_floor", ["wrong=1", "epsCagr", "epsCagr=-1", "epsCagr=nope"])
def test_cli_rejects_invalid_sigma_floor_arguments(raw_floor: str) -> None:
    with pytest.raises(SystemExit):
        main(["--ticker", "X", "--sigma-floor", raw_floor])


def test_near_term_cagr_bayesian_update() -> None:
    cfg = _config()
    cfg["scenarios"][0]["growth"]["nearTermCagr"] = 0.20
    cfg["scenarios"][0]["growth"]["nearTermYears"] = 2
    cfg["scenarios"][0]["growth"]["nearTermCagrSigma"] = 0.05
    rec = _evidence(
        parameter="nearTermCagr",
        estimate=0.30,
        standardError=0.05,
        independenceGroup="fy27-guide",
    )
    report = build_report(cfg, _rows(rec), sigma_floors={"nearTermCagr": 0.02})
    res = _result(report, parameter="nearTermCagr")
    assert res["status"] == "UPDATED"
    assert res["posterior"]["mean"] == pytest.approx(0.25, abs=1e-6)
    assert res["posterior"]["sigma"] == pytest.approx(0.05 / (2**0.5), abs=1e-6)


def test_incorporated_at_skips_absorbed_observation() -> None:
    report = _report([_evidence(incorporated_at="2026-12-22")])
    res = _result(report)
    assert res["status"] == "NO_VALID_EVIDENCE"
    assert res["posterior"] == {"mean": 0.15, "sigma": 0.05}
    assert any(d["reason"] == "ALREADY_INCORPORATED" for d in report["diagnostics"])


def test_invalid_incorporated_at_is_skipped() -> None:
    report = _report([_evidence(incorporated_at="bad-date")])
    res = _result(report)
    assert res["status"] == "NO_VALID_EVIDENCE"
    assert any(d["reason"] == "INVALID_INCORPORATED_AT" for d in report["diagnostics"])


def test_apply_updates_config_and_stamps_only_accepted_evidence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    cfg_path = analysis_dir / "X.json"
    (analysis_dir / "evidence").mkdir()
    ev_path = analysis_dir / "evidence/X.jsonl"
    cfg_path.write_text(json.dumps(_config()), encoding="utf-8")
    accepted_obs = _evidence(estimate=0.25, standardError=0.05, independenceGroup="acc")
    conflict_obs = _evidence(estimate=0.80, standardError=0.02, independenceGroup="con")
    ev_path.write_text(
        json.dumps(accepted_obs) + "\n" + json.dumps(conflict_obs) + "\n",
        encoding="utf-8",
    )

    rc = main(
        [
            "--ticker",
            "X",
            "--analysis-dir",
            str(analysis_dir),
            "--sigma-floor",
            "epsCagr=0.01",
            "--apply",
            "--incorporated-at",
            "2026-12-22",
        ]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["diagnosticOnly"] is False
    assert out["applySummary"] == {
        "applied": True,
        "incorporatedAt": "2026-12-22",
        "appliedParameters": ["base.epsCagr"],
        "incorporatedLines": [1],
    }
    updated_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert updated_cfg["scenarios"][0]["growth"]["epsCagr"] == pytest.approx(0.2, abs=1e-6)
    assert updated_cfg["scenarios"][0]["growth"]["epsCagrSigma"] == pytest.approx(0.0354, abs=1e-4)

    lines = [json.loads(line) for line in ev_path.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["incorporated_at"] == "2026-12-22"
    assert "incorporated_at" not in lines[1]

    # Second run sees line 1 as ALREADY_INCORPORATED and does not re-apply
    rc2 = main(
        [
            "--ticker",
            "X",
            "--analysis-dir",
            str(analysis_dir),
            "--sigma-floor",
            "epsCagr=0.01",
            "--apply",
            "--incorporated-at",
            "2026-12-23",
        ]
    )
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["applySummary"]["applied"] is False
    assert any(d["reason"] == "ALREADY_INCORPORATED" for d in out2["diagnostics"])
