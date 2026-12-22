"""Tests for scripts/analysis/guidance_calibration.py."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import guidance_calibration as gc


def _anet_like_config() -> dict[str, Any]:
    return {
        "symbol": "ANET",
        "guidance_history": [
            {
                "fiscalYear": 2023,
                "initialGuideGrowth": 0.25,
                "actualGrowth": 0.338,
                "initialGuideRevB": 5.4766,
                "actualRevB": 5.8602,
                "status": "actual",
            },
            {
                "fiscalYear": 2024,
                "initialGuideGrowth": 0.11,
                "actualGrowth": 0.195,
                "initialGuideRevB": 6.5048,
                "actualRevB": 7.0031,
                "status": "actual",
            },
            {
                "fiscalYear": 2025,
                "initialGuideGrowth": 0.16,
                "actualGrowth": 0.286,
                "initialGuideRevB": 8.1236,
                "actualRevB": 9.0057,
                "status": "actual",
            },
            {
                "fiscalYear": 2026,
                "initialGuideGrowth": 0.25,
                "actualGrowth": 0.48,
                "initialGuideRevB": 11.2571,
                "actualRevB": 13.3,
                "status": "raised_guide",
            },
            {
                "fiscalYear": 2027,
                "initialGuideGrowth": 0.39,
                "actualGrowth": None,
                "initialGuideRevB": 18.5,
                "actualRevB": None,
                "status": "open",
            },
        ],
    }


def test_sandbagger_empirical_bayes_shrinkage_and_open_adjustment() -> None:
    cfg = _anet_like_config()
    cal = gc.evaluate_guidance_calibration(cfg)
    assert cal is not None
    assert cal["regime"] == "SANDBAGGER"
    assert cal["stage1Only"] is True
    assert cal["applyToBear"] is False
    assert cal["sampleCount"] == 4
    assert cal["effectiveWeight"] == pytest.approx(3.5)
    assert cal["shrinkageWeight"] == pytest.approx(3.5 / 6.5, abs=1e-4)
    assert cal["beatCount"] == 4
    assert cal["beatRate"] == pytest.approx(1.0)

    # Verify exact weighted geometric mean log-ratio and Empirical-Bayes shrinkage
    ratios = [
        (1.0, 5.8602 / 5.4766),
        (1.0, 7.0031 / 6.5048),
        (1.0, 9.0057 / 8.1236),
        (0.5, 13.3 / 11.2571),
    ]
    mu_log = sum(w * math.log(r) for w, r in ratios) / 3.5
    exp_raw = math.exp(mu_log)
    exp_shrunk = math.exp((3.5 / 6.5) * mu_log)
    assert cal["rawRatio"] == pytest.approx(exp_raw, abs=1e-3)
    assert cal["shrunkRatio"] == pytest.approx(exp_shrunk, abs=1e-3)

    open_g = cal["openGuide"]
    assert open_g is not None
    assert open_g["fiscalYear"] == 2027
    assert open_g["adjustedGrowth"] == pytest.approx(1.39 * cal["shrunkRatio"] - 1.0, abs=1e-3)
    assert open_g["adjustedRevB"] == pytest.approx(18.5 * cal["shrunkRatio"], abs=1e-2)
    assert gc.apply_guidance_calibration(0.39, cal) == pytest.approx(
        1.39 * cal["shrunkRatio"] - 1.0, abs=1e-4
    )
    assert gc.apply_guidance_calibration(0.39, None) == pytest.approx(0.39)

    line = gc.format_guidance_brief_line(cal)
    assert "SANDBAGGER" in line
    assert "FY2027 guide +39.0%" in line
    assert "[Stage-1 only]" in line


def test_actual_only_and_sliding_window() -> None:
    cfg = _anet_like_config()
    actual_only = gc.evaluate_guidance_calibration(cfg, include_raised=False)
    assert actual_only is not None
    assert actual_only["sampleCount"] == 3
    assert actual_only["effectiveWeight"] == pytest.approx(3.0)
    assert actual_only["fiscalYears"] == [2023, 2024, 2025]

    win2 = gc.evaluate_guidance_calibration(cfg, window=2)
    assert win2 is not None
    assert win2["fiscalYears"] == [2025, 2026]
    assert win2["sampleCount"] == 2


def test_over_promiser_calibrated_clamping_and_invalid_rows() -> None:
    miss_cfg = {
        "symbol": "MISS",
        "guidance_history": [
            {
                "fiscalYear": yr,
                "initialGuideGrowth": 0.25,
                "actualGrowth": -0.05,
                "status": "actual",
            }
            for yr in range(2021, 2027)
        ],
    }
    miss_cal = gc.evaluate_guidance_calibration(miss_cfg, window=6, prior_k=0.0)
    assert miss_cal is not None
    assert miss_cal["regime"] == "OVER_PROMISER"
    assert miss_cal["shrunkRatio"] == pytest.approx(gc.MIN_DOWNWARD_RATIO)
    assert miss_cal["beatCount"] == 0

    huge_beat_cfg = {
        "symbol": "HUGE",
        "guidance_history": [
            {
                "fiscalYear": yr,
                "initialGuideGrowth": 0.10,
                "actualGrowth": 0.50,
                "status": "actual",
            }
            for yr in range(2021, 2027)
        ],
    }
    huge_cal = gc.evaluate_guidance_calibration(huge_beat_cfg, window=6, prior_k=0.0)
    assert huge_cal is not None
    assert huge_cal["shrunkRatio"] == pytest.approx(gc.MAX_UPWARD_RATIO)

    mixed_cfg = {
        "symbol": "MIX",
        "guidance_history": [
            {
                "fiscalYear": 2024,
                "initialGuideGrowth": 0.10,
                "actualGrowth": 0.105,
            },
            {
                "fiscalYear": 2025,
                "initialGuideGrowth": 0.10,
                "actualGrowth": 0.095,
            },
            # Invalid rows ignored cleanly
            "not-a-dict",
            {"fiscalYear": True, "initialGuideGrowth": 0.1, "actualGrowth": 0.2},
            {"fiscalYear": 2023, "initialGuideGrowth": -1.0, "actualGrowth": 0.1},
            {"fiscalYear": 2022, "initialGuideGrowth": 0.1, "actualGrowth": -1.0},
            {"fiscalYear": 2021, "initialGuideGrowth": 0.1, "status": "bogus"},
        ],
    }
    mix_cal = gc.evaluate_guidance_calibration(mixed_cfg)
    assert mix_cal is not None
    assert mix_cal["regime"] == "CALIBRATED"
    assert mix_cal["openGuide"] is None
    assert "[Stage-1 only]" in gc.format_guidance_brief_line(mix_cal)
    assert gc.evaluate_guidance_calibration({"symbol": "EMPTY"}) is None


def test_cli_modes_and_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data_dir = tmp_path / "analysis"
    data_dir.mkdir()
    (data_dir / "ANET.json").write_text(json.dumps(_anet_like_config()), encoding="utf-8")
    (data_dir / "EMPTY.json").write_text(json.dumps({"symbol": "EMPTY"}), encoding="utf-8")
    (data_dir / "index.json").write_text(json.dumps({"tickers": []}), encoding="utf-8")
    (data_dir / "ANET.history.json").write_text(json.dumps({"symbol": "ANET"}), encoding="utf-8")

    assert gc.main(["--ticker", "anet", "--data-dir", str(data_dir)]) == 0
    out_txt = capsys.readouterr().out
    assert "Guidance Realization Calibration" in out_txt
    assert "FY2026 [raised_guide" in out_txt

    assert (
        gc.main(["--ticker", "ANET", "--actual-only", "--json", "--data-dir", str(data_dir)]) == 0
    )
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["sampleCount"] == 3
    assert parsed["includeRaised"] is False

    assert gc.main(["--ticker", "EMPTY", "--data-dir", str(data_dir)]) == 0
    assert "no guidance_history[]" in capsys.readouterr().out

    assert gc.main(["--ticker", "EMPTY", "--json", "--data-dir", str(data_dir)]) == 0
    assert json.loads(capsys.readouterr().out) == {"symbol": "EMPTY", "available": False}

    assert gc.main(["--all", "--data-dir", str(data_dir)]) == 0
    assert "ANET" in capsys.readouterr().out

    assert gc.main(["--all", "--json", "--data-dir", str(data_dir)]) == 0
    all_parsed = json.loads(capsys.readouterr().out)
    assert len(all_parsed) == 1 and all_parsed[0]["symbol"] == "ANET"

    assert gc.main(["--ticker", "MISSING", "--data-dir", str(data_dir)]) == 1


def test_quarterly_cadence_sorting_default_window_and_rev_only_formatting() -> None:
    # 10 resolved quarters inserted out of order -> auto window keeps trailing 8
    raw_rows: list[dict[str, Any]] = (
        [
            {
                "fiscalYear": 2025,
                "fiscalQuarter": q,
                "initialGuideRevB": 20.0 + q,
                "actualRevB": (20.0 + q) * 1.05,
                "status": "actual",
            }
            for q in (4, 2, 1, 3)
        ]
        + [
            {
                "fiscalYear": 2026,
                "period": "Q",
                "fiscalQuarter": q,
                "initialGuideRevB": 30.0 + q,
                "actualRevB": (30.0 + q) * 1.05,
                "status": "actual",
            }
            for q in (3, 1, 4, 2)
        ]
        + [
            {
                "fiscalYear": 2024,
                "period": "Q",
                "fiscalQuarter": q,
                "initialGuideRevB": 15.0 + q,
                "actualRevB": (15.0 + q) * 1.05,
                "status": "actual",
            }
            for q in (3, 4)
        ]
    )
    # Add open rev-only guide and invalid quarterly/period rows
    raw_rows.extend(
        [
            {
                "fiscalYear": 2027,
                "period": "Q",
                "fiscalQuarter": 1,
                "initialGuideRevB": 40.0,
                "status": "open",
            },
            # Invalid rows ignored cleanly
            {
                "fiscalYear": 2025,
                "period": "Q",
                "fiscalQuarter": 0,
                "initialGuideRevB": 10.0,
                "actualRevB": 11.0,
            },
            {
                "fiscalYear": 2025,
                "period": "Q",
                "fiscalQuarter": 5,
                "initialGuideRevB": 10.0,
                "actualRevB": 11.0,
            },
            {
                "fiscalYear": 2025,
                "period": "Q",
                "fiscalQuarter": True,
                "initialGuideRevB": 10.0,
                "actualRevB": 11.0,
            },
            {"fiscalYear": 2025, "period": "Q", "initialGuideRevB": 10.0, "actualRevB": 11.0},
            {"fiscalYear": 2025, "period": "M", "initialGuideRevB": 10.0, "actualRevB": 11.0},
            {"fiscalYear": 2025, "period": "Q", "fiscalQuarter": 1, "status": "actual"},
        ]
    )

    cal = gc.evaluate_guidance_calibration({"symbol": "QTR", "guidance_history": raw_rows})
    assert cal is not None
    assert cal["cadence"] == "Q"
    assert cal["windowYears"] == gc.DEFAULT_QUARTERLY_WINDOW
    assert cal["sampleCount"] == 8
    assert cal["periods"] == [
        "Q1 FY2025",
        "Q2 FY2025",
        "Q3 FY2025",
        "Q4 FY2025",
        "Q1 FY2026",
        "Q2 FY2026",
        "Q3 FY2026",
        "Q4 FY2026",
    ]
    assert cal["meanGrowthBeat"] is None
    assert cal["regime"] == "SANDBAGGER"

    open_g = cal["openGuide"]
    assert open_g is not None
    assert open_g["periodLabel"] == "Q1 FY2027"
    assert open_g["initialGuideGrowth"] is None
    assert open_g["adjustedGrowth"] is None
    assert open_g["initialGuideRevB"] == pytest.approx(40.0)
    assert open_g["adjustedRevB"] == pytest.approx(40.0 * cal["shrunkRatio"], abs=1e-2)

    brief = gc.format_guidance_brief_line(cal)
    assert "(8q, SANDBAGGER)" in brief
    assert "Q1 FY2027 guide $40.00B -> adj $" in brief
    assert "[Stage-1 only]" in brief

    report = gc.format_guidance_report(cal)
    assert "(window=8q, k=3)" in report
    assert "Q4 FY2026 [actual, w=1.0]: guide $34.00B -> $35.70B" in report
    assert "Open Q1 FY2027: guide $40.00B -> $" in report
