"""Tests for quarterly gate-recalibration audit CLI (scripts.analysis.audit_gates)."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import audit_gates

RESOLUTION: dict[str, Any] = {
    "registered_date": "2024-01-01",
    "outcome_available_date": "2024-02-01",
    "resolved_date": "2024-02-02",
    "resolved": True,
}


def _write_factors_csv(path: Path, monthly_rf: float, months: int = 12) -> None:
    lines = ["month,MKT,SMB,HML,RMW,CMA,RF,UMD,BAB,QMJ"]
    year = 2025
    month = 10
    for _ in range(months):
        lines.append(f"{year}-{month:02d},0.01,0,0,0,0,{monthly_rf},0,0,0")
        month += 1
        if month > 12:
            month = 1
            year += 1
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _setup_audit_repo(
    tmp_path: Path,
    *,
    rot_predictions: bool = False,
    kelly_scale: float = 0.5,
) -> dict[str, Path]:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (root_data / "fund_data.json").write_text("{}", encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"AAA": {"shares": "10", "average_price": "100.0"}}),
        encoding="utf-8",
    )
    (analysis_dir / "risk_policy.json").write_text(
        json.dumps(
            {
                "schemaVersion": "1.0.0",
                "calibration": {
                    "minResolved": 10,
                    "minBrierSkillScore": 0.0,
                    "maxMeanBias": 0.15,
                    "recommendedKellyScale": 0.35,
                },
            }
        ),
        encoding="utf-8",
    )
    preds: list[dict[str, Any]] = [
        {"id": "checkpoint:AAA:fy2027:base", "resolved": False, "target_date": "2027-12-31"}
    ]
    if rot_predictions:
        preds.extend(
            [
                {
                    "id": f"r{i}",
                    "probability": 0.85,
                    **RESOLUTION,
                    "outcome": False,
                }
                for i in range(10)
            ]
        )
    else:
        preds.extend(
            [
                {
                    "id": f"g{i}",
                    "probability": 0.80,
                    **RESOLUTION,
                    "outcome": i < 8,
                }
                for i in range(10)
            ]
        )

    cfg = {
        "symbol": "AAA",
        "model": {"preferences": {"horizon": 5, "kellyScale": kelly_scale}},
        "market": {"eps": 5.0},
        "scenarios": [
            {
                "id": "bull",
                "name": "Bull",
                "prob": 0.3,
                "growth": {"epsCagr": 0.2},
                "valuation": {"exitPe": 25.0},
            },
            {
                "id": "base",
                "name": "Base",
                "prob": 0.5,
                "growth": {"epsCagr": 0.1},
                "valuation": {"exitPe": 20.0},
            },
            {
                "id": "bear",
                "name": "Bear",
                "prob": 0.2,
                "growth": {"epsCagr": 0.0},
                "valuation": {"exitPe": 15.0},
            },
        ],
        "predictions": preds,
        "decision_journal": [
            {"date": "2026-01-05", "action": "BUY"},
            {"date": "2026-06-01", "action": "TRIM"},
            {"date": "2026-06-15", "action": "HOLD"},
            {"date": "2020-01-01", "action": "BUY"},
        ],
    }
    (analysis_dir / "AAA.json").write_text(json.dumps(cfg), encoding="utf-8")
    (tmp_path / "valuation/evidence").mkdir(parents=True)
    (tmp_path / "valuation/evidence/AAA.jsonl").write_text(
        json.dumps(
            {
                "date": "2026-01-05",
                "claim": "Evidence",
                "source_url": "https://example.com",
                "direction": "bullish",
                "strength": 0.7,
                "valid_to": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    prices = []
    start = datetime.date(2026, 1, 5)
    for w in range(40):
        dt = start + datetime.timedelta(days=7 * w)
        # rises to peak around w=21 then drops so BUY gains and TRIM wins too
        close = 100.0 + (2.0 * w if w <= 21 else 42.0 - 1.5 * (w - 21))
        prices.append({"d": dt.isoformat(), "c": round(close, 2)})
    (analysis_dir / "AAA.history.json").write_text(json.dumps({"prices": prices}), encoding="utf-8")

    factors_csv = tmp_path / "factors_usa.csv"
    _write_factors_csv(factors_csv, monthly_rf=0.0033, months=12)
    verdict_log = tmp_path / "checker_verdicts.jsonl"
    verdict_log.write_text(
        json.dumps({"ticker": "AAA", "verdict": "REVISE", "failed_gates": ["X"]}) + "\n",
        encoding="utf-8",
    )
    return {
        "analysis_dir": analysis_dir,
        "root_data": root_data,
        "policy_path": analysis_dir / "risk_policy.json",
        "factors_csv": factors_csv,
        "verdict_log": verdict_log,
    }


def test_audit_risk_free_rate_branches(tmp_path: Path) -> None:
    missing = audit_gates.audit_risk_free_rate(tmp_path / "missing.csv")
    assert missing["status"] == "SKIP"

    bad_csv = tmp_path / "bad.csv"
    bad_csv.write_text("month,RF\n2026-01,nan\n2026-02,\n", encoding="utf-8")
    assert audit_gates.audit_risk_free_rate(bad_csv)["status"] == "SKIP"

    ok_csv = tmp_path / "ok.csv"
    _write_factors_csv(ok_csv, monthly_rf=0.0033, months=12)  # ~4.03%
    ok_res = audit_gates.audit_risk_free_rate(ok_csv)
    assert ok_res["status"] == "PASS"

    drift_csv = tmp_path / "drift.csv"
    _write_factors_csv(drift_csv, monthly_rf=0.0005, months=6)  # ~0.60% vs 4.00%
    drift_res = audit_gates.audit_risk_free_rate(drift_csv)
    assert drift_res["status"] == "WARN"


def test_run_gate_audit_clean_and_rot_strict_exit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clean_paths = _setup_audit_repo(tmp_path / "clean", rot_predictions=False, kelly_scale=0.5)
    rc_clean = audit_gates.main(
        [
            "--data-dir",
            str(clean_paths["analysis_dir"]),
            "--root-data-dir",
            str(clean_paths["root_data"]),
            "--repo-root",
            str(tmp_path / "clean"),
            "--policy-path",
            str(clean_paths["policy_path"]),
            "--factors-csv",
            str(clean_paths["factors_csv"]),
            "--verdict-log",
            str(clean_paths["verdict_log"]),
            "--as-of",
            "2026-12-09",
            "--strict",
            "--json",
        ]
    )
    assert rc_clean == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["clean"] is True
    assert payload["journalOutcomes"]["evaluatedCount"] == 2
    assert payload["journalOutcomes"]["bullish"]["hitRate"] == 1.0
    assert payload["journalOutcomes"]["bearish"]["hitRate"] == 1.0
    assert payload["journalOutcomes"]["skippedNeutral"] == 1
    assert payload["journalOutcomes"]["skippedOutOfWindow"] == 1

    rot_paths = _setup_audit_repo(tmp_path / "rot", rot_predictions=True, kelly_scale=0.5)
    rc_rot = audit_gates.main(
        [
            "--data-dir",
            str(rot_paths["analysis_dir"]),
            "--root-data-dir",
            str(rot_paths["root_data"]),
            "--repo-root",
            str(tmp_path / "rot"),
            "--policy-path",
            str(rot_paths["policy_path"]),
            "--factors-csv",
            str(rot_paths["factors_csv"]),
            "--verdict-log",
            str(rot_paths["verdict_log"]),
            "--strict",
        ]
    )
    assert rc_rot == 1
    text = capsys.readouterr().out
    assert "ATTENTION" in text
    assert "kellyMismatches=1" in text

    assert audit_gates.main(["--as-of", "bad-date"]) == 2


def test_live_repo_gate_audit_smoke() -> None:
    report = audit_gates.run_gate_audit(as_of=datetime.date(2026, 12, 9))
    assert report["riskFreeRate"]["status"] in {"PASS", "WARN", "SKIP"}
    assert report["calibration"]["missingCheckpointHoldings"] == []
    assert "Journal Outcomes" in audit_gates.format_gate_audit(report)


def test_monoculture_and_low_sample_kelly_advisories(tmp_path: Path) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (root_data / "fund_data.json").write_text("{}", encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"AAA": {"shares": "1"}}), encoding="utf-8"
    )
    (analysis_dir / "risk_policy.json").write_text(
        json.dumps(
            {
                "schemaVersion": "1.0.0",
                "calibration": {
                    "minResolved": 10,
                    "minBrierSkillScore": 0.0,
                    "maxMeanBias": 0.15,
                    "recommendedKellyScale": 0.35,
                },
            }
        ),
        encoding="utf-8",
    )
    for idx, sym in enumerate(("AAA", "BBB", "CCC", "DDD")):
        probs = (0.2, 0.55, 0.25) if idx < 3 else (0.2, 0.6, 0.2)
        (analysis_dir / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "model": {"preferences": {"horizon": 5, "kellyScale": 0.5}},
                    "scenarios": [
                        {
                            "id": "bull",
                            "prob": probs[0],
                            "growth": {"epsCagr": 0.15},
                            "valuation": {"exitPe": 25},
                        },
                        {
                            "id": "base",
                            "prob": probs[1],
                            "growth": {"epsCagr": 0.08},
                            "valuation": {"exitPe": 20},
                        },
                        {
                            "id": "bear",
                            "prob": probs[2],
                            "growth": {"epsCagr": 0.0},
                            "valuation": {"exitPe": 15},
                        },
                    ],
                    "predictions": [
                        {
                            "id": f"checkpoint:{sym}:fy2027:base",
                            **RESOLUTION,
                            "outcome": True,
                            "probability": 0.75,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
    cal = audit_gates.audit_calibration_and_kelly(
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        policy_path=analysis_dir / "risk_policy.json",
        as_of=datetime.date(2026, 12, 22),
    )
    assert cal["status"] == "WARN"
    assert cal["portfolio"]["count"] == 0
    assert cal["scenarioProbMonoculture"]["count"] == 3
    assert cal["scenarioProbMonoculture"]["total"] == 4
    assert len(cal["lowSampleKellyAdvisories"]) == 4
