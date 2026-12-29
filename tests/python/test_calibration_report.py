"""Tests for Post-Mortem & Calibration Scorecard CLI (scripts.analysis.calibration_report)."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import calibration_report

RESOLUTION: dict[str, Any] = {
    "registered_date": "2024-01-01",
    "outcome_available_date": "2024-02-01",
    "resolved_date": "2024-02-02",
    "resolved": True,
}


def test_compute_brier_summary_empty_and_scored() -> None:
    empty = calibration_report.compute_brier_summary([])
    assert empty["count"] == 0
    assert empty["brierScore"] is None
    assert empty["brierSkillScore"] is None
    assert empty["meanBias"] is None
    assert empty["eventRate"] is None
    assert empty["lowSample"] is True

    preds = [
        {
            "id": "p1",
            "probability": 0.75,
            **RESOLUTION,
            "outcome": False,
        },
        {
            "id": "p2",
            "probability": 0.40,
            **RESOLUTION,
            "outcome": False,
        },
        {
            "id": "p3",
            "probability": 0.70,
            **RESOLUTION,
            "outcome": True,
        },
        {"id": "p4", "probability": 0.90, "resolved": False, "outcome": None},
    ]
    summary = calibration_report.compute_brier_summary(preds, low_n_threshold=5)
    # (0.75^2 + 0.40^2 + (-0.30)^2) / 3 = (0.5625 + 0.16 + 0.09) / 3 = 0.8125 / 3 = 0.2708
    assert summary["count"] == 3
    assert summary["brierScore"] == pytest.approx(0.2708, abs=1e-4)
    assert summary["brierSkillScore"] == pytest.approx(1.0 - (0.8125 / 3) / 0.25, abs=1e-3)
    assert summary["meanBias"] == pytest.approx((0.75 + 0.40 - 0.30) / 3, abs=1e-4)
    assert summary["eventRate"] == pytest.approx(1 / 3, abs=1e-4)
    assert summary["lowSample"] is True


def test_compute_calibration_buckets_includes_boundary_one() -> None:
    resolved = [
        {
            "probability": 0.10,
            **RESOLUTION,
            "outcome": False,
        },
        {
            "probability": 0.30,
            **RESOLUTION,
            "outcome": True,
        },
        {
            "probability": 0.60,
            **RESOLUTION,
            "outcome": True,
        },
        {
            "probability": 1.00,
            **RESOLUTION,
            "outcome": True,
        },
    ]
    buckets = calibration_report.compute_calibration_buckets(resolved)
    by_label = {b["bucket"]: b for b in buckets}
    assert by_label["0-25%"]["count"] == 1
    assert by_label["25-50%"]["count"] == 1
    assert by_label["50-75%"]["count"] == 1
    assert by_label["75-100%"]["count"] == 1
    assert by_label["75-100%"]["actualRate"] == 1.0


def test_numeric_forecast_errors_and_driver_audit() -> None:
    preds: list[dict[str, Any]] = [
        {
            "id": "f1",
            "probability": 0.8,
            **RESOLUTION,
            "outcome": True,
            "modeled_value": 10.0,
            "actual_value": 11.5,
            "unit": "$B",
        },
        {
            "id": "f2",
            "probability": 0.7,
            "resolved": False,
            "outcome": None,
            "modeled_value": 5.0,
            "actual_value": 6.0,
        },
        {
            "id": "f3",
            "probability": 0.5,
            **RESOLUTION,
            "outcome": False,
            "modeled_value": 0.0,
            "actual_value": 1.0,
        },
    ]
    errs = calibration_report.extract_numeric_forecast_errors("ANET", preds)
    assert len(errs) == 1
    assert errs[0]["id"] == "f1"
    assert errs[0]["errorPct"] == pytest.approx(0.15, abs=1e-4)
    assert errs[0]["unit"] == "$B"

    config = {
        "model": {"preferences": {"horizon": 5}},
        "market": {"eps": 3.0},
        "predictions": preds,
        "scenarios": [
            {
                "id": "base",
                "growth": {"epsCagr": 0.2},
                "drivers": {
                    "asOf": "2026-11-04",
                    "derivedEps": 8.0,
                    "falsifiers": ["f1", "f2", "missing-id"],
                },
            }
        ],
    }
    audits = calibration_report.audit_driver_reconciliation("ANET", config)
    assert len(audits) == 1
    row = audits[0]
    assert row["resolvedFalsifiers"] == 1
    assert row["openFalsifiers"] == 1
    assert row["missingFalsifierIds"] == ["missing-id"]
    # 3.0 * 1.2^5 = 7.46496
    assert row["scenarioEps"] == pytest.approx(7.465, abs=1e-3)
    assert row["epsDriftPct"] == pytest.approx((8.0 - 7.46496) / 7.46496, abs=1e-3)


def test_build_and_cli_roundtrip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)

    (root_data / "fund_data.json").write_text("{}", encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": "10"}, "GOOG": {"shares": "5"}}), encoding="utf-8"
    )
    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "model": {"preferences": {"horizon": 5}},
                "market": {"eps": 3.73},
                "scenarios": [
                    {
                        "id": "base",
                        "growth": {"epsCagr": 0.18},
                        "drivers": {
                            "asOf": "2026-11-04",
                            "derivedEps": 7.49,
                            "falsifiers": ["p-open"],
                        },
                    }
                ],
                "predictions": [
                    {
                        "id": "p-res",
                        "claim": "Q3 beat",
                        "target_date": "2026-11-15",
                        "probability": 0.7,
                        **RESOLUTION,
                        "outcome": True,
                        "modeled_value": 3.3,
                        "actual_value": 3.6576,
                        "unit": "$B",
                    },
                    {
                        "id": "p-open",
                        "claim": "FY26 target",
                        "target_date": "2026-12-01",
                        "probability": 0.8,
                        "resolved": False,
                    },
                    {
                        "id": "checkpoint:ANET:fy2027:base",
                        "claim": "FY27 checkpoint",
                        "target_date": "2027-12-31",
                        "probability": 0.65,
                        "resolved": False,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    (analysis_dir / "GOOG.json").write_text(
        json.dumps({"symbol": "GOOG", "predictions": []}), encoding="utf-8"
    )

    report = calibration_report.build_calibration_report(
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        as_of=datetime.date(2026, 12, 8),
    )
    assert report["portfolio"]["count"] == 1
    assert report["missingCheckpointHoldings"] == ["GOOG"]
    by_sym = {r["symbol"]: r for r in report["perTicker"]}
    assert by_sym["ANET"]["overdue"] == 1

    rc = calibration_report.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--as-of",
            "2026-12-08",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "low-N: 1 < 10 resolved" in out
    assert "Numeric Forecast Errors:" in out
    assert "Driver Reconciliation:" in out
    assert "Holdings Missing checkpoint:* Predictions:" in out
    assert "scenario_checkpoints --ticker GOOG" in out

    rc_json = calibration_report.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--ticker",
            "anet",
            "--json",
            "--as-of",
            "2026-12-08",
        ]
    )
    assert rc_json == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["tickerFilter"] == "ANET"
    assert len(parsed["perTicker"]) == 1

    assert (
        calibration_report.main(
            ["--data-dir", str(analysis_dir), "--root-data-dir", str(root_data), "--ticker", "NONE"]
        )
        == 1
    )
    assert (
        calibration_report.main(
            ["--data-dir", str(analysis_dir), "--root-data-dir", str(root_data), "--as-of", "bad"]
        )
        == 2
    )


def test_checkpoints_excluded_from_headline_calibration(tmp_path: Path) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (root_data / "fund_data.json").write_text("{}", encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"TST": {"shares": "10"}}), encoding="utf-8"
    )
    preds = [
        {
            "id": "manual-1",
            "probability": 0.7,
            **RESOLUTION,
            "outcome": True,
            "target_date": "2026-11-01",
        },
        {
            "id": "checkpoint:TST:fy2026:base",
            "probability": 0.75,
            **RESOLUTION,
            "outcome": False,
            "target_date": "2026-12-31",
        },
        {
            "id": "checkpoint:TST:fy2026:bear",
            "probability": 0.25,
            **RESOLUTION,
            "outcome": True,
            "target_date": "2026-12-31",
        },
    ]
    (analysis_dir / "TST.json").write_text(
        json.dumps({"symbol": "TST", "predictions": preds}), encoding="utf-8"
    )

    summary = calibration_report.compute_brier_summary(preds, low_n_threshold=5)
    assert summary["count"] == 1
    assert summary["brierScore"] == pytest.approx(0.09, abs=1e-4)
    assert (
        calibration_report.compute_brier_summary(
            preds, low_n_threshold=5, include_checkpoints=True
        )["count"]
        == 3
    )

    report = calibration_report.build_calibration_report(
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        as_of=datetime.date(2026, 12, 22),
    )
    assert report["portfolio"]["count"] == 1
    assert report["portfolio"]["brierScore"] == pytest.approx(0.09, abs=1e-4)
    assert report["checkpointSummary"]["total"] == 2
    assert report["checkpointSummary"]["count"] == 2
    assert report["perTicker"][0]["totalPredictions"] == 1
    assert report["perTicker"][0]["checkpointTotal"] == 2
    assert report["perTicker"][0]["checkpointResolved"] == 2
    text = calibration_report.format_calibration_report(report)
    assert "Portfolio (manual): resolved=1" in text
    assert "Auto checkpoints (excluded from Brier): total=2 | resolved=2" in text


def test_audit_driver_reconciliation_handles_two_stage_and_driver_horizon() -> None:
    cfg = {
        "model": {"preferences": {"horizon": 7.0, "overrides": {"eps": 8.70}}},
        "scenarios": [
            {
                "id": "base",
                "growth": {"nearTermCagr": 0.50, "nearTermYears": 2.0, "epsCagr": 0.0513},
                "drivers": {
                    "derivedEps": 22.74,
                    "horizonYears": 5.0,
                    "asOf": "2026-12-22",
                    "falsifiers": [],
                },
            }
        ],
        "predictions": [],
    }
    rows = calibration_report.audit_driver_reconciliation("CLS", cfg)
    assert len(rows) == 1
    expected = 8.70 * (1.50**2) * (1.0513**3)
    assert rows[0]["scenarioEps"] == pytest.approx(expected, abs=1e-3)
    assert rows[0]["epsDriftPct"] == pytest.approx(0.0, abs=1e-3)


def test_calibration_filters_known_future_invalid_and_unverified_answers() -> None:
    eligible = {
        "registered_date": "2025-03-02",
        "outcome_available_date": "2025-03-03",
        "resolved_date": "2025-03-05",
        "resolved": True,
        "outcome": False,
        "probability": 0.1,
    }
    cases = [
        eligible,
        {**eligible, "registered_date": "2025-03-03"},
        {**eligible, "registered_date": "2025-03-04"},
        {**eligible, "registered_date": "2025-02-31"},
        {**eligible, "outcome_available_date": None},
        {**eligible, "outcome_available_date": "2025-03-06"},
        {**eligible, "resolved_date": "2025-03-06"},
        {**eligible, "resolved_date": "20250305"},
        {**eligible, "probability": 1.1},
        {**eligible, "probability": None},
        {**eligible, "outcome": "False"},
    ]
    report = calibration_report.compute_brier_summary(cases, as_of=datetime.date(2025, 3, 5))
    assert report["count"] == 1
    assert report["eventRate"] == 0.0
    assert report["brierScore"] == 0.01


def test_directional_surprises_weight_each_group_once_and_obey_vintage():
    rows = [
        dict(RESOLUTION, direction=direction, probability=p, outcome=hit, independenceGroup=group)
        for direction, p, hit, group in [("bullish", 0.2, True, "A"), ("bearish", 0.8, False, "A")]
        * 4
        + [("bullish", 0.4, False, "B"), ("bearish", 0.6, True, "B")]
    ]
    rows += [
        dict(rows[0], id="checkpoint:T:fy2025:base", independenceGroup="C"),
        dict(rows[0], registered_date="2025-02-01", independenceGroup="D"),
    ]
    errors = calibration_report.signed_surprises(rows, as_of=datetime.date(2026, 1, 1))
    result = calibration_report.directional_summary(errors, 5)
    assert result == dict(
        groups=2, meanSurprise=pytest.approx(0.2), missedUpside=1, missedDownside=1, lowSample=True
    )
    assert not calibration_report.signed_surprises(rows, as_of=datetime.date(2024, 1, 1))
    assert calibration_report.directional_summary([], 5)["meanSurprise"] is None


def test_correlated_copies_do_not_raise_effective_sample_size():
    hit = dict(RESOLUTION, probability=1, outcome=True, independenceGroup="Q1")
    miss = dict(RESOLUTION, probability=1, outcome=False)
    summary = calibration_report.compute_brier_summary([hit] * 50 + [miss], low_n_threshold=3)
    assert summary["count"] == 51 and summary["independentGroups"] == 2
    assert summary["ungroupedCount"] == 1 and summary["lowSample"]
    assert summary["brierScore"] == summary["eventRate"] == summary["meanBias"] == 0.5
    assert summary["brier95IfIndependent"] == [0, 1]
    bucket = calibration_report.compute_calibration_buckets([hit] * 50 + [miss])[-1]
    assert bucket["avgPredicted"] == 1 and bucket["independentGroups"] == 2
    assert bucket["actualRate"] == bucket["brierScore"] == 0.5
    rows = [dict(hit, independenceGroup=f"case-{i}") for i in range(200)]
    lower, upper = calibration_report.compute_brier_summary(rows)["brier95IfIndependent"]
    assert lower == 0 and 0 < upper < 0.1
