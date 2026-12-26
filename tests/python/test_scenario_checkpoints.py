"""Tests for scenario_checkpoints (scripts.analysis.scenario_checkpoints)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import scenario_checkpoints
from scripts.analysis.scenario_checkpoints import (
    apply_checkpoints,
    build_checkpoints,
    build_quarterly_checkpoints,
    main,
)


def _config() -> dict[str, Any]:
    return {
        "symbol": "X",
        "market": {"eps": 10.0},
        "model": {"preferences": {"horizon": 2}},
        "scenarios": [
            {"id": "bear", "prob": 0.2, "growth": {"epsCagr": -0.05}},
            {"id": "base", "prob": 0.5, "growth": {"epsCagr": 0.10}},
            {"id": "bull", "prob": 0.3, "growth": {"epsCagr": 0.25}},
        ],
        "predictions": [],
    }


class TestBuildCheckpoints:
    def test_checkpoint_values_and_probabilities(self) -> None:
        proposals = build_checkpoints(_config(), date(2026, 1, 1))
        # worst scenario (bear) skipped; base and bull each get 2 years
        assert len(proposals) == 4
        base_fy27 = next(p for p in proposals if p["id"] == "checkpoint:X:fy2027:base")
        assert base_fy27["claim"] == "FY2027 EPS >= 11.0 (base-path checkpoint)"
        assert base_fy27["probability"] == 0.8  # base + bull probability mass
        assert base_fy27["modeled_value"] == 11.0
        assert base_fy27["unit"] == "USD/share"
        bull_fy28 = next(p for p in proposals if p["id"] == "checkpoint:X:fy2028:bull")
        assert bull_fy28["claim"] == "FY2028 EPS >= 15.62 (bull-path checkpoint)"
        assert bull_fy28["probability"] == 0.3
        assert bull_fy28["modeled_value"] == 15.62

    def test_overrides_eps_takes_precedence(self) -> None:
        config = _config()
        config["market"] = {"eps": 20.0}
        config["model"] = {"preferences": {"horizon": 2, "overrides": {"eps": 10.0}}}
        proposals = build_checkpoints(config, date(2026, 1, 1))
        base_fy27 = next(p for p in proposals if p["id"] == "checkpoint:X:fy2027:base")
        assert base_fy27["modeled_value"] == 11.0

    def test_skips_existing_ids(self) -> None:
        config = _config()
        config["predictions"] = [{"id": "checkpoint:X:fy2027:base"}]
        proposals = build_checkpoints(config, date(2026, 1, 1))
        assert all(p["id"] != "checkpoint:X:fy2027:base" for p in proposals)

    def test_empty_when_no_eps_or_scenarios(self) -> None:
        config = _config()
        config["market"] = {"eps": 0}
        assert build_checkpoints(config, date(2026, 1, 1)) == []
        config = _config()
        config["scenarios"] = [{"id": "weird", "prob": 1.0}]
        assert build_checkpoints(config, date(2026, 1, 1)) == []

    @pytest.mark.parametrize("bad_growth", [True, float("nan"), float("inf"), -1.0, -1.1])
    def test_invalid_growth_is_skipped_before_checkpoint_generation(
        self, bad_growth: float
    ) -> None:
        config = _config()
        config["scenarios"] = [
            {"id": "bear", "prob": 0.2, "growth": {"epsCagr": -0.05}},
            {"id": "bad", "prob": 0.3, "growth": {"epsCagr": bad_growth}},
            {"id": "base", "prob": 0.5, "growth": {"epsCagr": 0.10}},
        ]

        proposals = build_checkpoints(config, date(2026, 1, 1))

        assert proposals
        assert all(proposal["id"].endswith(":base") for proposal in proposals)
        assert all(proposal["modeled_value"] > 0 for proposal in proposals)

    def test_non_mapping_scenarios_are_ignored(self) -> None:
        config = _config()
        config["scenarios"] = [
            None,
            "invalid",
            {"id": "bear", "prob": 0.2, "growth": {"epsCagr": -0.05}},
            {"id": "base", "prob": 0.8, "growth": {"epsCagr": 0.10}},
        ]

        proposals = build_checkpoints(config, date(2026, 1, 1))

        assert proposals
        assert all(proposal["id"].endswith(":base") for proposal in proposals)

    @pytest.mark.parametrize("bad_probability", [-0.1, 1.1, float("nan"), float("inf"), True])
    def test_invalid_scenario_probability_fails_closed(self, bad_probability: float) -> None:
        config = _config()
        config["scenarios"][1]["prob"] = bad_probability

        with pytest.raises(ValueError, match="probability"):
            build_checkpoints(config, date(2026, 1, 1))

    def test_duplicate_scenario_ids_are_rejected(self) -> None:
        config = _config()
        config["scenarios"][2]["id"] = "base"

        with pytest.raises(ValueError, match="unique"):
            build_checkpoints(config, date(2026, 1, 1))

    @pytest.mark.parametrize("horizon", [0, -1, True, 1.5, "invalid"])
    def test_invalid_annual_horizon_is_rejected(self, horizon: Any) -> None:
        config = _config()
        config["model"]["preferences"]["horizon"] = horizon

        with pytest.raises(ValueError, match="horizon"):
            build_checkpoints(config, date(2026, 1, 1))


def test_build_quarterly_checkpoints_and_apply_idempotency(tmp_path: Path) -> None:
    cfg = _config()
    q_props = build_quarterly_checkpoints(cfg, date(2026, 12, 9), quarters=4)
    # 2 scenarios (base, bull) * 4 quarters = 8
    assert len(q_props) == 8
    first_base = next(p for p in q_props if p["id"] == "checkpoint:X:q4fy2026:base")
    assert first_base["target_date"] == "2026-12-31"
    assert first_base["modeled_value"] == pytest.approx(round(10.0 * (1.10**0.25), 2))
    q1_next = next(p for p in q_props if p["id"] == "checkpoint:X:q1fy2027:base")
    assert q1_next["target_date"] == "2027-03-31"

    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "X.json").write_text(json.dumps(cfg), encoding="utf-8")

    added_first = apply_checkpoints("X", q_props, analysis_dir=analysis_dir)
    assert added_first == 8
    added_second = apply_checkpoints("X", q_props, analysis_dir=analysis_dir)
    assert added_second == 0

    stored = json.loads((analysis_dir / "X.json").read_text(encoding="utf-8"))
    assert len(stored["predictions"]) == 8
    assert all(
        p.get("registered_date") for p in stored["predictions"] if p["id"].startswith("checkpoint:")
    )


def test_quarter_end_as_of_advances_to_the_next_quarter() -> None:
    proposals = build_quarterly_checkpoints(_config(), date(2026, 3, 31), quarters=1)

    assert proposals
    assert {proposal["target_date"] for proposal in proposals} == {"2026-06-30"}


def test_quarterly_checkpoint_generation_skips_existing_id() -> None:
    config = _config()
    config["predictions"] = [{"id": "checkpoint:X:q4fy2026:base"}]

    proposals = build_quarterly_checkpoints(config, date(2026, 12, 9), quarters=1)

    assert all(proposal["id"] != "checkpoint:X:q4fy2026:base" for proposal in proposals)


def test_main_prints_json_and_apply_flag(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "X.json").write_text(json.dumps(_config()), encoding="utf-8")
    monkeypatch.setattr(scenario_checkpoints, "ANALYSIS_DIR", analysis_dir)

    assert main(["--ticker", "X", "--as-of", "2026-01-01"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out) == 4

    assert main(["--ticker", "X", "--as-of", "2026-12-09", "--quarterly", "--apply"]) == 0
    _ = capsys.readouterr()
    stored = json.loads((analysis_dir / "X.json").read_text(encoding="utf-8"))
    assert len(stored["predictions"]) == 8
    assert all(
        p.get("registered_date") for p in stored["predictions"] if p["id"].startswith("checkpoint:")
    )


def test_refresh_replaces_unresolved_checkpoints_and_keeps_resolved_and_custom(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _config()
    cfg["predictions"] = [
        {"id": "custom-falsifier", "resolved": False, "claim": "keep me"},
        {
            "id": "checkpoint:X:fy2027:base",
            "resolved": True,
            "outcome": True,
            "modeled_value": 1.0,
            "claim": "resolved keep",
        },
        {
            "id": "checkpoint:X:fy2028:base",
            "resolved": False,
            "outcome": None,
            "modeled_value": 999.0,
            "claim": "stale unresolved",
        },
    ]
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "X.json").write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(scenario_checkpoints, "ANALYSIS_DIR", analysis_dir)

    assert main(["--ticker", "X", "--as-of", "2026-01-01", "--apply", "--refresh"]) == 0
    _ = capsys.readouterr()
    updated = json.loads((analysis_dir / "X.json").read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in updated["predictions"]}
    assert by_id["custom-falsifier"]["claim"] == "keep me"
    assert by_id["checkpoint:X:fy2027:base"]["resolved"] is True
    assert by_id["checkpoint:X:fy2027:base"]["modeled_value"] == 1.0
    assert by_id["checkpoint:X:fy2028:base"]["modeled_value"] != 999.0
    assert (
        len(updated["predictions"]) == 5
    )  # 1 custom + 1 resolved + 3 refreshed (2028 base, 2027-2028 bull)


def test_two_stage_annual_and_quarterly_checkpoints() -> None:
    cfg = {
        "symbol": "GROW",
        "market": {"eps": 4.0},
        "model": {"preferences": {"horizon": 4}},
        "scenarios": [
            {"id": "bear", "prob": 0.25, "growth": {"epsCagr": 0.0}},
            {
                "id": "base",
                "prob": 0.55,
                "growth": {"epsCagr": 0.10, "nearTermCagr": 0.30, "nearTermYears": 2},
            },
            {
                "id": "bull",
                "prob": 0.20,
                "growth": {"epsCagr": 0.20, "nearTermCagr": 0.40, "nearTermYears": 2},
            },
        ],
        "predictions": [],
    }
    annual = build_checkpoints(cfg, date(2026, 1, 1))
    by_id = {p["id"]: p for p in annual}
    # Base Y1 = 4*1.3 = 5.20, Y2 = 4*1.3^2 = 6.76, Y3 = 6.76*1.1 = 7.44
    assert by_id["checkpoint:GROW:fy2027:base"]["modeled_value"] == pytest.approx(5.20)
    assert by_id["checkpoint:GROW:fy2028:base"]["modeled_value"] == pytest.approx(6.76)
    assert by_id["checkpoint:GROW:fy2029:base"]["modeled_value"] == pytest.approx(7.44)

    quarterly = build_quarterly_checkpoints(cfg, date(2026, 1, 1), quarters=2)
    q_by_id = {p["id"]: p for p in quarterly}
    assert q_by_id["checkpoint:GROW:q1fy2026:base"]["modeled_value"] == pytest.approx(
        round(4.0 * (1.3**0.25), 2)
    )

    # Move earnings forward within stage one without compounding the same gain twice.
    anchored = json.loads(json.dumps(cfg))
    anchored["scenarios"][1]["growth"]["firstYearEps"] = 6.0
    updated = build_checkpoints(anchored, date(2026, 1, 1))
    for row in updated:
        if row["id"] == "checkpoint:GROW:fy2027:base":
            assert row["modeled_value"] == 6.0
        else:
            assert row == by_id[row["id"]]
    quarters = build_quarterly_checkpoints(anchored, date(2026, 1, 1), quarters=8)
    base = [q["modeled_value"] for q in quarters if q["id"].endswith(":base")]
    assert base[3] == 6.0
    assert base[5] == round((6.0 * 6.76) ** 0.5, 2)
    assert base[7] == 6.76
