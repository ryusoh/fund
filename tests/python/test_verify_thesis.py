"""Tests for deterministic thesis verification gate and checker telemetry."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import verify_thesis


def _base_config(
    *,
    prob_bull: float = 0.35,
    prob_base: float = 0.50,
    prob_bear: float = 0.15,
    base_cagr: float = 0.15,
    max_weight: float = 0.30,
    predictions: list[dict[str, Any]] | None = None,
    drivers: dict[str, Any] | None = None,
) -> dict[str, Any]:
    base_scen: dict[str, Any] = {
        "id": "base",
        "name": "Base",
        "prob": prob_base,
        "growth": {"epsCagr": base_cagr},
        "valuation": {"exitPe": 25.0},
    }
    if drivers is not None:
        base_scen["drivers"] = drivers
    return {
        "symbol": "TEST",
        "model": {"preferences": {"horizon": 5}},
        "market": {"eps": 4.0},
        "position": {"constraints": {"minWeight": 0.0, "maxWeight": max_weight}},
        "scenarios": [
            {
                "id": "bull",
                "name": "Bull",
                "prob": prob_bull,
                "growth": {"epsCagr": 0.25},
                "valuation": {"exitPe": 35.0},
            },
            base_scen,
            {
                "id": "bear",
                "name": "Bear",
                "prob": prob_bear,
                "growth": {"epsCagr": 0.05},
                "valuation": {"exitPe": 18.0},
            },
        ],
        "predictions": (
            predictions
            if predictions is not None
            else [{"id": "checkpoint:TEST:fy2027:base", "resolved": False}]
        ),
        "decision_journal": [],
    }


def _active_evidence(
    *,
    source_url: str = "https://investors.example.com/q3",
    claim: str = "Quarterly operating metrics confirmed.",
    direction: str = "neutral",
    confirm_confidence: float | None = None,
    valid_to: str | None = None,
) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "date": "2026-12-09",
        "claim": claim,
        "source_url": source_url,
        "direction": direction,
        "strength": 0.7,
        "valid_to": valid_to,
    }
    if confirm_confidence is not None:
        rec["confirm_confidence"] = confirm_confidence
    return rec


def test_scenario_prob_sum_variants() -> None:
    assert verify_thesis.check_scenario_prob_sum(_base_config())["status"] == "PASS"

    bad_sum = verify_thesis.check_scenario_prob_sum(_base_config(prob_bull=0.50))
    assert bad_sum["status"] == "FAIL"

    bad_range = verify_thesis.check_scenario_prob_sum(_base_config(prob_bull=-0.1, prob_base=1.1))
    assert bad_range["status"] == "FAIL"

    empty = verify_thesis.check_scenario_prob_sum({"scenarios": []})
    assert empty["status"] == "FAIL"

    retired = verify_thesis.check_scenario_prob_sum(
        {
            "scenarios": [
                {"id": "x", "name": "RETIRED - thesis broken", "prob": 0.0},
            ]
        }
    )
    assert retired["status"] == "SKIP"


def test_driver_reconciliation_drift_and_falsifiers() -> None:
    # eps=4.0, base_cagr=0.15, horizon=5 -> scenEPS = 4.0 * 1.15^5 = 8.0454
    cfg_ok = _base_config(
        drivers={
            "derivedEps": 8.05,
            "horizonYears": 5,
            "falsifiers": ["checkpoint:TEST:fy2027:base"],
        }
    )
    checks_ok = verify_thesis.check_driver_reconciliation(cfg_ok)
    assert [c["status"] for c in checks_ok] == ["PASS"]

    cfg_drift = _base_config(
        drivers={"derivedEps": 6.80, "falsifiers": ["checkpoint:TEST:fy2027:base"]}
    )
    checks_drift = verify_thesis.check_driver_reconciliation(cfg_drift)
    assert any(c["gate"] == "DRIVER_EPS_DRIFT" and c["status"] == "FAIL" for c in checks_drift)

    # Explicit horizonYears overrides model.preferences.horizon: 4.0 * 1.15^4 = 6.9960
    cfg_horizon = _base_config(
        drivers={
            "derivedEps": 7.00,
            "horizonYears": 4,
            "falsifiers": ["checkpoint:TEST:fy2027:base"],
        }
    )
    checks_h = verify_thesis.check_driver_reconciliation(cfg_horizon)
    assert [c["status"] for c in checks_h] == ["PASS"]

    cfg_missing_falsifier = _base_config(
        drivers={"derivedEps": 8.05, "falsifiers": ["nonexistent-falsifier"]}
    )
    checks_missing = verify_thesis.check_driver_reconciliation(cfg_missing_falsifier)
    assert any(
        c["gate"] == "DRIVER_FALSIFIER_MISSING" and c["status"] == "FAIL" for c in checks_missing
    )


def test_holding_checkpoints_gate() -> None:
    cfg_ok = _base_config()
    assert verify_thesis.check_holding_checkpoints("TEST", cfg_ok, is_held=True)["status"] == "PASS"

    cfg_resolved = _base_config(
        predictions=[{"id": "checkpoint:TEST:fy2026:base", "resolved": True}]
    )
    assert (
        verify_thesis.check_holding_checkpoints("TEST", cfg_resolved, is_held=True)["status"]
        == "FAIL"
    )

    cfg_none = _base_config(predictions=[{"id": "other-pred", "resolved": False}])
    assert (
        verify_thesis.check_holding_checkpoints("TEST", cfg_none, is_held=True)["status"] == "FAIL"
    )
    assert (
        verify_thesis.check_holding_checkpoints("TEST", cfg_none, is_held=False)["status"] == "SKIP"
    )


def test_scenario_edit_evidence_and_sec_confirm_gate() -> None:
    base_cfg = _base_config()
    base_evid = [_active_evidence()]

    # Unchanged scenario passes without new evidence.
    unchanged = verify_thesis.check_scenario_edit_evidence(
        base_cfg, base_evid, baseline_config=base_cfg, baseline_evidence=base_evid
    )
    assert [c["status"] for c in unchanged] == ["PASS"]

    # Moving earnings between years also needs a source, even with the same endpoint.
    staged = _base_config()
    staged["scenarios"][1]["growth"].update(nearTermYears=2, nearTermCagr=0.2)
    timed = _base_config()
    timed["scenarios"][1]["growth"].update(nearTermYears=2, nearTermCagr=0.2, firstYearEps=5)
    assert (
        verify_thesis.check_scenario_edit_evidence(
            timed, base_evid, baseline_config=staged, baseline_evidence=base_evid
        )[0]["status"]
        == "FAIL"
    )

    # Changed scenario without new evidence fails.
    edited_cfg = _base_config(prob_bull=0.40, prob_base=0.45)
    no_evid = verify_thesis.check_scenario_edit_evidence(
        edited_cfg, base_evid, baseline_config=base_cfg, baseline_evidence=base_evid
    )
    assert no_evid[0]["gate"] == "SCENARIO_EDIT_EVIDENCE"
    assert no_evid[0]["status"] == "FAIL"

    # Non-SEC new active directional evidence passes without neutral warning.
    with_ir = verify_thesis.check_scenario_edit_evidence(
        edited_cfg,
        [*base_evid, _active_evidence(claim="IR deck update", direction="bullish")],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert [c["status"] for c in with_ir] == ["PASS"]

    # SEC evidence with explicit confirm_confidence >= 0.60 passes.
    sec_url = "https://www.sec.gov/Archives/edgar/data/123/10q.htm"
    sec_ok = verify_thesis.check_scenario_edit_evidence(
        edited_cfg,
        [
            *base_evid,
            _active_evidence(source_url=sec_url, direction="bullish", confirm_confidence=0.80),
        ],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert [(c["gate"], c["status"]) for c in sec_ok] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
        ("SEC_CONFIRM_GATE", "PASS"),
    ]

    # SEC evidence with confirm_confidence < 0.60 fails.
    sec_low = verify_thesis.check_scenario_edit_evidence(
        edited_cfg,
        [
            *base_evid,
            _active_evidence(source_url=sec_url, direction="bullish", confirm_confidence=0.45),
        ],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert sec_low[1]["gate"] == "SEC_CONFIRM_GATE"
    assert sec_low[1]["status"] == "FAIL"

    # SEC evidence with inline "[confirm pass 80%]" passes.
    sec_inline = verify_thesis.check_scenario_edit_evidence(
        edited_cfg,
        [
            *base_evid,
            _active_evidence(
                source_url=sec_url,
                direction="bullish",
                claim="10-Q Note 3 [confirm pass 80%]",
            ),
        ],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert sec_inline[1]["status"] == "PASS"

    # SEC evidence missing confirmation fails.
    sec_missing = verify_thesis.check_scenario_edit_evidence(
        edited_cfg,
        [
            *base_evid,
            _active_evidence(
                source_url=sec_url, direction="bullish", claim="Unverified 10-Q number"
            ),
        ],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert sec_missing[1]["status"] == "FAIL"

    # Static mode checks.
    static_ok = verify_thesis.check_scenario_edit_evidence(base_cfg, base_evid)
    assert static_ok[0]["status"] == "PASS"
    static_empty = verify_thesis.check_scenario_edit_evidence(base_cfg, [])
    assert static_empty[0]["status"] == "FAIL"


def test_immutability_and_provenance_privacy_gates(tmp_path: Path) -> None:
    policy = {"lookthroughSectorCap": {"warn": 0.6, "critical": 0.75}}
    mutated_policy = {"lookthroughSectorCap": {"warn": 0.9, "critical": 0.95}}

    assert verify_thesis.check_risk_policy_immutable(policy, policy)["status"] == "PASS"
    assert verify_thesis.check_risk_policy_immutable(mutated_policy, policy)["status"] == "FAIL"
    assert (
        verify_thesis.check_risk_policy_immutable(mutated_policy, policy, allow_edit=True)["status"]
        == "SKIP"
    )

    cfg = _base_config(max_weight=0.30)
    cfg_cap_up = _base_config(max_weight=0.45)
    assert verify_thesis.check_position_cap_immutable(cfg, cfg)["status"] == "PASS"
    assert verify_thesis.check_position_cap_immutable(cfg_cap_up, cfg)["status"] == "FAIL"
    assert (
        verify_thesis.check_position_cap_immutable(cfg_cap_up, cfg, allow_edit=True)["status"]
        == "SKIP"
    )

    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()
    (doc_dir / "note.md").write_text("ok\n", encoding="utf-8")
    cfg_clean = _base_config()
    cfg_clean["decision_journal"] = [{"artifact_path": "docs/note.md", "thesis_commit": "abcdef1"}]
    assert (
        verify_thesis.check_provenance_privacy(cfg_clean, [_active_evidence()], repo_root=tmp_path)[
            "status"
        ]
        == "PASS"
    )

    cfg_leak = _base_config()
    cfg_leak["decision_journal"] = [{"session_id": "secret-123", "thesis_commit": "BADSHA"}]
    bad_evid = _active_evidence()
    bad_evid["artifact_path"] = "../escape.md"
    priv_fail = verify_thesis.check_provenance_privacy(cfg_leak, [bad_evid], repo_root=tmp_path)
    assert priv_fail["status"] == "FAIL"
    assert "session_id" in priv_fail["detail"]


def test_calibration_overconfidence_warning() -> None:
    preds = [
        {"id": "p1", "probability": 0.85, "resolved": True, "outcome": False},
        {"id": "p2", "probability": 0.80, "resolved": True, "outcome": False},
        {"id": "p3", "probability": 0.70, "resolved": True, "outcome": True},
    ]
    for pred in preds:
        pred.update(
            registered_date="2024-01-01",
            outcome_available_date="2024-01-02",
            resolved_date="2024-01-03",
        )
    base_cfg = _base_config(base_cagr=0.12, predictions=preds)
    lifted_cfg = _base_config(base_cagr=0.18, predictions=preds)

    warn = verify_thesis.check_calibration_overconfidence(lifted_cfg, baseline_config=base_cfg)
    assert warn["status"] == "WARN"
    assert "bullish weighted epsCagr lifted" in warn["detail"]

    ok_cfg = _base_config(
        predictions=[{"id": "p1", "probability": 0.50, "resolved": True, "outcome": True}]
    )
    assert verify_thesis.check_calibration_overconfidence(ok_cfg)["status"] == "SKIP"


def test_load_git_file_safety_and_mock(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        verify_thesis.load_git_file("data/analysis/TEST.json", "--upload-pack=evil", tmp_path)
    with pytest.raises(ValueError):
        verify_thesis.load_git_file("data/analysis/TEST.json", "bad ref!", tmp_path)
    with pytest.raises(ValueError):
        verify_thesis.load_git_file("../secret", "HEAD", tmp_path)

    def _fake_run(*_args: Any, **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=[], returncode=0, stdout='{"ok": true}', stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_run)
    assert (
        verify_thesis.load_git_file("data/analysis/TEST.json", "HEAD", tmp_path) == '{"ok": true}'
    )


def test_verdict_telemetry_and_looseness_warning(tmp_path: Path) -> None:
    log_path = tmp_path / "checker_verdicts.jsonl"
    empty_stats = verify_thesis.compute_verdict_stats(log_path)
    assert empty_stats["total"] == 0
    assert empty_stats["rejectionRate"] is None
    assert empty_stats["loosenessWarning"] is False

    with pytest.raises(ValueError):
        verify_thesis.record_checker_verdict(log_path, ticker="ANET", verdict="BOGUS")

    for _ in range(5):
        verify_thesis.record_checker_verdict(log_path, ticker="ANET", verdict="PASS", notes="ok")

    loose_stats = verify_thesis.compute_verdict_stats(log_path, ticker="ANET")
    assert loose_stats["total"] == 5
    assert loose_stats["rejectionRate"] == 0.0
    assert loose_stats["loosenessWarning"] is True
    assert "rubber-stamping" in verify_thesis.format_verdict_stats(loose_stats)

    verify_thesis.record_checker_verdict(
        log_path,
        ticker="GOOG",
        verdict="REVISE",
        failed_gates=["DRIVER_EPS_DRIFT", "SEC_CONFIRM_GATE"],
    )
    all_stats = verify_thesis.compute_verdict_stats(log_path)
    assert all_stats["total"] == 6
    assert all_stats["rejectionRate"] == pytest.approx(1 / 6, abs=1e-4)
    assert all_stats["loosenessWarning"] is False
    assert all_stats["failedGateCounts"] == {"DRIVER_EPS_DRIFT": 1, "SEC_CONFIRM_GATE": 1}


def test_checker_verdict_lessons_fields_and_cli(tmp_path: Path, capsys) -> None:
    log_path = tmp_path / "checker_verdicts.jsonl"
    with pytest.raises(ValueError, match="Invalid confidence"):
        verify_thesis.record_checker_verdict(
            log_path,
            ticker="NVDA",
            verdict="PASS",
            confidence="certain",
        )

    verify_thesis.record_checker_verdict(log_path, ticker="NVDA", verdict="PASS", notes="plain")
    exit_code = verify_thesis.main(
        [
            "record",
            "--ticker",
            "MRVL",
            "--verdict",
            "REVISE",
            "--failed-gates",
            "TAIL_TRIPLE_COUNT",
            "--cue",
            "When modeling supply-disruption tail risk across multiple parameters",
            "--lesson",
            "Price the tail event in one scenario or probability, not both",
            "--evidence",
            "Initial draft triple-counted downside across p_bear, margin, and exit PE",
            "--confidence",
            "high",
            "--log-path",
            str(log_path),
        ]
    )
    assert exit_code == 0
    recorded = json.loads(capsys.readouterr().out)
    assert recorded["confidence"] == "high"

    lessons = verify_thesis.list_checker_lessons(log_path)
    assert len(lessons) == 1
    assert lessons[0]["ticker"] == "MRVL"
    assert lessons[0]["confidence"] == "high"
    assert verify_thesis.list_checker_lessons(log_path, ticker="NVDA") == []

    assert verify_thesis.main(["lessons", "--log-path", str(log_path)]) == 0
    text_out = capsys.readouterr().out
    assert "MRVL REVISE" in text_out
    assert "Price the tail event" in text_out

    assert verify_thesis.main(["lessons", "--ticker", "NVDA", "--log-path", str(log_path)]) == 0
    assert "No reusable checker lessons recorded." in capsys.readouterr().out

    assert verify_thesis.main(["lessons", "--json", "--log-path", str(log_path)]) == 0
    assert json.loads(capsys.readouterr().out)[0]["cue"].startswith("When modeling")


def _setup_synthetic_repo(tmp_path: Path) -> tuple[Path, Path]:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (root_data / "fund_data.json").write_text("{}", encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"TEST": {"shares": "10", "average_price": "100.0"}}),
        encoding="utf-8",
    )
    (analysis_dir / "watchlist.json").write_text(
        json.dumps({"tickers": ["WATCH"]}),
        encoding="utf-8",
    )
    (analysis_dir / "risk_policy.json").write_text(
        json.dumps({"schemaVersion": "1.0.0"}),
        encoding="utf-8",
    )
    (analysis_dir / "TEST.json").write_text(json.dumps(_base_config()), encoding="utf-8")
    (tmp_path / "valuation/evidence").mkdir(parents=True)
    (tmp_path / "valuation/evidence/TEST.jsonl").write_text(
        json.dumps(_active_evidence()) + "\n", encoding="utf-8"
    )
    watch_cfg = _base_config(predictions=[])
    watch_cfg["symbol"] = "WATCH"
    (analysis_dir / "WATCH.json").write_text(json.dumps(watch_cfg), encoding="utf-8")
    (tmp_path / "valuation/evidence/WATCH.jsonl").write_text(
        json.dumps(_active_evidence()) + "\n", encoding="utf-8"
    )
    return analysis_dir, root_data


def test_moving_evidence_does_not_count_as_new_support(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis_dir, root_data = _setup_synthetic_repo(tmp_path)
    baseline = json.dumps(_base_config())
    (analysis_dir / "TEST.json").write_text(json.dumps(_base_config(prob_bull=0.4, prob_base=0.45)))
    previous = {
        "data/analysis/TEST.json": baseline,
        "data/analysis/TEST.evidence.jsonl": json.dumps(
            _active_evidence(source_url="data/analysis/TEST.evidence.jsonl line 1")
        ),
    }
    (tmp_path / "valuation/evidence/TEST.jsonl").write_text(
        json.dumps(_active_evidence(source_url="valuation/evidence/TEST.jsonl line 1")) + "\n"
    )
    monkeypatch.setattr(verify_thesis, "load_git_file", lambda path, *a, **kw: previous.get(path))
    result = verify_thesis.verify_ticker(
        "TEST", analysis_dir=analysis_dir, root_data_dir=root_data, repo_root=tmp_path
    )
    assert "SCENARIO_EDIT_EVIDENCE" in result["hardFailures"]


def test_cli_check_record_and_stats(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    analysis_dir, root_data = _setup_synthetic_repo(tmp_path)
    log_path = tmp_path / "verdicts.jsonl"

    assert verify_thesis.main([]) == 2
    assert verify_thesis.main(["--ticker", "TEST", "--all"]) == 2

    rc_ok = verify_thesis.main(
        [
            "--all",
            "--no-git-diff",
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--repo-root",
            str(tmp_path),
            "--json",
        ]
    )
    assert rc_ok == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload["tickerCount"] == 2
    assert payload["baseRef"] is payload["resolvedBaseRef"] is None

    rc_missing = verify_thesis.main(
        [
            "--ticker",
            "MISSING",
            "--no-git-diff",
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--repo-root",
            str(tmp_path),
        ]
    )
    assert rc_missing == 1
    assert "TICKER_NOT_FOUND" in capsys.readouterr().out

    rc_rec = verify_thesis.main(
        [
            "record",
            "--ticker",
            "TEST",
            "--verdict",
            "REJECT",
            "--failed-gates",
            "DRIVER_EPS_DRIFT",
            "--notes",
            "drift > 5%",
            "--log-path",
            str(log_path),
        ]
    )
    assert rc_rec == 0
    _ = capsys.readouterr()

    rc_stats = verify_thesis.main(["stats", "--log-path", str(log_path), "--json"])
    assert rc_stats == 0
    stats_payload = json.loads(capsys.readouterr().out)
    assert stats_payload["counts"]["REJECT"] == 1


def test_live_repo_read_only_smoke() -> None:
    report = verify_thesis.verify_universe(use_git_diff=False)
    assert report["tickerCount"] >= 4
    # Calibration WARNs (TAIL_TRIPLE_COUNT, SCENARIO_EDIT_SHOCK, REV_HORIZON_INVERSION,
    # BASE_UNDER_GUIDE_CHECK, EXIT_PE_BELOW_P25) are audited by the Blind Checker rather
    # than acting as hidden CI blockers that incentivize defending stale anchors.
    for item in report["tickers"]:
        assert item["passed"] is True
        assert item["hardFailures"] == []
        parity = next(c for c in item["checks"] if c["gate"] == "THESIS_MD_SCENARIO_PARITY")
        assert parity["status"] == "PASS"


def test_git_diff_requires_a_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis, data = _setup_synthetic_repo(tmp_path)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q", "-b", "baseline")
    git("add", "data/analysis/TEST.json", "data/analysis/risk_policy.json")
    git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
    commit = git("rev-parse", "HEAD")
    blob = git("rev-parse", "HEAD:data/analysis/TEST.json")
    args = [
        "--all",
        "--json",
        "--repo-root",
        str(tmp_path),
        "--data-dir",
        str(analysis),
        "--root-data-dir",
        str(data),
    ]
    for ref in ("absent-branch", blob, "--help"):
        with pytest.raises(ValueError):
            verify_thesis.verify_universe(
                analysis_dir=analysis, root_data_dir=data, repo_root=tmp_path, base_ref=ref
            )
        assert verify_thesis.main([*args, f"--base-ref={ref}"]) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert ref in captured.err

    assert verify_thesis.main([*args, "--base-ref=baseline"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["baseRef"] == "baseline"
    assert report["resolvedBaseRef"] == commit
    assert verify_thesis.main([*args, "--base-ref", commit]) == 0
    assert report["tickers"] == json.loads(capsys.readouterr().out)["tickers"]
    caps = {
        t["ticker"]: c["status"]
        for t in report["tickers"]
        for c in t["checks"]
        if c["gate"] == "POSITION_CAP_IMMUTABLE"
    }
    assert caps == {"TEST": "PASS", "WATCH": "SKIP"}
    assert [t["researchBaseline"]["initial"] for t in report["tickers"]] == [False, True]
    ticker_args = ["--ticker", "TEST", *args[2:]]
    assert verify_thesis.main(ticker_args) == 1
    assert "RESEARCH HOLD" in capsys.readouterr().out
    thesis = tmp_path / "docs/thesis/TEST.md"
    thesis.parent.mkdir(parents=True, exist_ok=True)
    thesis.write_text("Consider a recurring service business.")
    assert verify_thesis.main(ticker_args) == 1
    text = capsys.readouterr().out
    assert "FAIL" in text and "thesis:" in text and "evidence:" in text

    (analysis / "TEST.json").write_text(json.dumps(_base_config(max_weight=0.5)))
    assert verify_thesis.main(args) == 1
    assert (
        "POSITION_CAP_IMMUTABLE"
        in json.loads(capsys.readouterr().out)["tickers"][0]["hardFailures"]
    )


def test_git_diff_resolution_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValueError):
        verify_thesis.verify_universe(repo_root=tmp_path / "missing")
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, stdout="")
    )
    with pytest.raises(ValueError):
        verify_thesis.verify_universe(repo_root=tmp_path)


def test_git_diff_baseline_resolution_and_edge_branches(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    analysis_dir, root_data = _setup_synthetic_repo(tmp_path)
    base_cfg = _base_config()
    base_evid = _active_evidence(claim="Initial baseline claim")
    base_policy = {"schemaVersion": "1.0.0"}

    # Mutate TEST scenario on disk and append non-SEC evidence + reorder baseline to exercise set-diff.
    edited_cfg = _base_config(prob_bull=0.40, prob_base=0.45)
    (analysis_dir / "TEST.json").write_text(json.dumps(edited_cfg), encoding="utf-8")
    (tmp_path / "valuation/evidence/TEST.jsonl").write_text(
        json.dumps(_active_evidence(claim="New non-SEC claim"))
        + "\n"
        + json.dumps(base_evid)
        + "\n",
        encoding="utf-8",
    )

    def _fake_git_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        target = cmd[-1]
        if target.endswith("TEST.json"):
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(base_cfg), stderr="")
        if target.endswith("valuation/evidence/TEST.jsonl"):
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps(base_evid) + "\n", stderr=""
            )
        if target.endswith("risk_policy.json"):
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(base_policy), stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="not found")

    monkeypatch.setattr(subprocess, "run", _fake_git_run)
    res = verify_thesis.verify_ticker(
        "TEST",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        repo_root=tmp_path,
        use_git_diff=True,
    )
    assert res["passed"] is True

    # Malformed JSONL, non-dict JSONL, and stats text mode + invalid CLI branches.
    recs, parse_errs = verify_thesis.parse_evidence_jsonl('not-json\n123\n\n{"ok": 1}\n')
    assert recs == [{"ok": 1}]
    assert len(parse_errs) == 2

    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{broken", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        verify_thesis._load_json_dict(bad_file)
    assert verify_thesis._load_json_dict(tmp_path / "none.json") is None
    assert verify_thesis.check_scenario_prob_sum({"scenarios": ["not-a-dict"]})["status"] == "FAIL"

    assert (
        verify_thesis.main(
            [
                "--ticker",
                "TEST",
                "--base-ref=bad ref!",
                "--data-dir",
                str(analysis_dir),
                "--root-data-dir",
                str(root_data),
                "--repo-root",
                str(tmp_path),
            ]
        )
        == 2
    )
    assert (
        verify_thesis.main(
            [
                "record",
                "--ticker",
                "   ",
                "--verdict",
                "PASS",
                "--log-path",
                str(tmp_path / "v.jsonl"),
            ]
        )
        == 2
    )
    log_path = tmp_path / "v.jsonl"
    log_path.write_text(
        "bad-json\n123\n{\"ticker\":\"TEST\",\"verdict\":\"UNKNOWN\"}\n", encoding="utf-8"
    )
    verify_thesis.record_checker_verdict(
        log_path, ticker="TEST", verdict="REVISE", failed_gates=["DRIVER_EPS_DRIFT"]
    )
    assert verify_thesis.main(["stats", "--log-path", str(log_path)]) == 0
    assert "Failed gates: DRIVER_EPS_DRIFT=1" in capsys.readouterr().out


def test_thesis_md_scenario_parity_formats_and_drift(tmp_path: Path) -> None:
    cfg = _base_config()
    assert (
        verify_thesis.check_thesis_md_scenario_parity("TEST", cfg, repo_root=tmp_path)["status"]
        == "SKIP"
    )

    thesis_dir = tmp_path / "docs" / "thesis"
    thesis_dir.mkdir(parents=True)
    thesis_md = thesis_dir / "TEST.md"

    # Inline JSON mapping format (AEHR/CBRS style) passes
    thesis_md.write_text(
        "\n".join(
            [
                "### 4.2 Bull Case",
                "- JSON mapping: `prob`: 0.35, `growth.epsCagr`: 0.25, `valuation.exitPe`: 35",
                "### 4.3 Base Case",
                "- JSON mapping: `prob`: 0.50, `growth.epsCagr`: 0.15, `valuation.exitPe`: 25",
                "### 4.4 Bear Case",
                "- JSON mapping: `prob`: 0.15, `growth.epsCagr`: 0.05, `valuation.exitPe`: 18",
            ]
        ),
        encoding="utf-8",
    )
    res_inline = verify_thesis.check_thesis_md_scenario_parity("TEST", cfg, repo_root=tmp_path)
    assert res_inline["status"] == "PASS"

    # Rationale-label parity catches stale prose numbers (both backticked decimals and %/x).
    thesis_md.write_text(
        "\n".join(
            [
                "### 4.2 Bull Case",
                "- `prob`: 0.35",
                "- `growth.epsCagr`: 0.25",
                "- `valuation.exitPe`: 35",
                "#### 4.2.3 Why these numbers are reasonable",
                "- EPS CAGR rationale (`0.20`): stale",
                "- Exit PE rationale (`30`): stale",
                "### 4.3 Base Case",
                "- EPS CAGR rationale (15%): fresh",
                "- Exit PE rationale (25×): fresh",
            ]
        ),
        encoding="utf-8",
    )
    res_rat = verify_thesis.check_thesis_md_rationale_parity("TEST", cfg, repo_root=tmp_path)
    assert res_rat["status"] == "WARN"
    assert "[bull].epsCagr rationale=0.2 != json=0.25" in res_rat["detail"]
    assert "[bull].exitPe rationale=30 != json=35" in res_rat["detail"]
    assert "[base]" not in res_rat["detail"]
    thesis_md.write_text(
        "### 4.2 Bull Case\n- EPS CAGR rationale (25%): ok\n- Exit PE rationale (35x): ok\n",
        encoding="utf-8",
    )
    assert (
        verify_thesis.check_thesis_md_rationale_parity("TEST", cfg, repo_root=tmp_path)["status"]
        == "PASS"
    )
    thesis_md.write_text("### 4.2 Bull Case\n- no labels\n", encoding="utf-8")
    assert (
        verify_thesis.check_thesis_md_rationale_parity("TEST", cfg, repo_root=tmp_path)["status"]
        == "SKIP"
    )

    # Bullet-list format (ANET/GOOG/PDD/VT style) passes; later #### prose does not overwrite
    thesis_md.write_text(
        "\n".join(
            [
                "### 4.2 Bull Case",
                "- `prob`: 0.35",
                "- `growth.epsCagr`: 0.25",
                "- `valuation.exitPe`: 35",
                "#### 4.2.4 Evidence",
                "- `prob`: 0.99 mentioned only in prose note",
                "### 4.3 Base Case",
                "- `prob`: 0.50",
                "- `growth.epsCagr`: 0.15",
                "- `valuation.exitPe`: 25",
                "### 4.4 Bear Case",
                "- `prob`: 0.15",
                "- `growth.epsCagr`: 0.05",
                "- `valuation.exitPe`: 18",
                "### 4.5 Synthesis",
                "- Summary section resets active scenario heading",
            ]
        ),
        encoding="utf-8",
    )
    res_bullets = verify_thesis.check_thesis_md_scenario_parity("TEST", cfg, repo_root=tmp_path)
    assert res_bullets["status"] == "PASS"

    # Value drift, missing field, missing scenario, and extra md scenario all FAIL
    thesis_md.write_text(
        "\n".join(
            [
                "### 4.2 Bull Case",
                "- `prob`: 0.35",
                "- `growth.epsCagr`: 0.30",
                "### 4.3 Base Case",
                "- `prob`: 0.50",
                "- `growth.epsCagr`: 0.15",
                "- `valuation.exitPe`: 25",
            ]
        ),
        encoding="utf-8",
    )
    res_fail = verify_thesis.check_thesis_md_scenario_parity("TEST", cfg, repo_root=tmp_path)
    assert res_fail["status"] == "FAIL"
    assert "[bull].epsCagr md=0.3 != json=0.25" in res_fail["detail"]
    assert "[bull].exitPe missing in TEST.md" in res_fail["detail"]
    assert "[bear] missing in TEST.md" in res_fail["detail"]

    # Extra scenario in md absent from JSON fails; empty incomparable sets skip
    cfg_no_bear = _base_config()
    cfg_no_bear["scenarios"] = cfg_no_bear["scenarios"][:2]
    thesis_md.write_text(
        "\n".join(
            [
                "### 4.2 Bull Case",
                "- JSON mapping: `prob`: 0.35, `growth.epsCagr`: 0.25, `valuation.exitPe`: 35",
                "### 4.3 Base Case",
                "- JSON mapping: `prob`: 0.50, `growth.epsCagr`: 0.15, `valuation.exitPe`: 25",
                "### 4.4 Bear Case",
                "- JSON mapping: `prob`: 0.15, `growth.epsCagr`: 0.05, `valuation.exitPe`: 18",
            ]
        ),
        encoding="utf-8",
    )
    res_extra = verify_thesis.check_thesis_md_scenario_parity(
        "TEST", cfg_no_bear, repo_root=tmp_path
    )
    assert res_extra["status"] == "FAIL"
    assert "[bear] in TEST.md missing in TEST.json" in res_extra["detail"]

    thesis_md.write_text("# TEST\n\nNo scenario sections.\n", encoding="utf-8")
    res_skip = verify_thesis.check_thesis_md_scenario_parity(
        "TEST", {"scenarios": [{"id": "custom", "prob": 1.0}]}, repo_root=tmp_path
    )
    assert res_skip["status"] == "SKIP"


def test_sec_confirm_gate_on_new_ticker_and_non_scenario_appends() -> None:
    base_cfg = _base_config()
    sec_url = "https://www.sec.gov/Archives/edgar/data/123/10q.htm"
    base_evid = [_active_evidence()]

    # Brand-new ticker (baseline_config is None) checks SEC confirm when check_sec_confirm_on_new=True
    new_ok = verify_thesis.check_scenario_edit_evidence(
        base_cfg,
        [_active_evidence(source_url=sec_url, confirm_confidence=0.80)],
        check_sec_confirm_on_new=True,
    )
    assert [(c["gate"], c["status"]) for c in new_ok] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
        ("SEC_CONFIRM_GATE", "PASS"),
    ]

    new_fail = verify_thesis.check_scenario_edit_evidence(
        base_cfg,
        [_active_evidence(source_url=sec_url, claim="Unverified 10-Q claim")],
        check_sec_confirm_on_new=True,
    )
    assert [(c["gate"], c["status"]) for c in new_fail] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
        ("SEC_CONFIRM_GATE", "FAIL"),
    ]

    # Legacy static mode (check_sec_confirm_on_new=False) skips SEC check on historical evidence
    legacy_static = verify_thesis.check_scenario_edit_evidence(
        base_cfg,
        [_active_evidence(source_url=sec_url, claim="Legacy unverified claim")],
        check_sec_confirm_on_new=False,
    )
    assert [(c["gate"], c["status"]) for c in legacy_static] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
    ]

    # Unchanged scenarios + newly appended SEC evidence still enforce SEC_CONFIRM_GATE
    unchanged_ok = verify_thesis.check_scenario_edit_evidence(
        base_cfg,
        [*base_evid, _active_evidence(source_url=sec_url, confirm_confidence=0.80)],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert [(c["gate"], c["status"]) for c in unchanged_ok] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
        ("SEC_CONFIRM_GATE", "PASS"),
    ]

    unchanged_fail = verify_thesis.check_scenario_edit_evidence(
        base_cfg,
        [*base_evid, _active_evidence(source_url=sec_url, claim="Appended without confirm")],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert [(c["gate"], c["status"]) for c in unchanged_fail] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
        ("SEC_CONFIRM_GATE", "FAIL"),
    ]

    # SEC confirm_confidence mixing forward modeling judgment emits SEC_CONFIRM_HYGIENE WARN
    mixed_warn = verify_thesis.check_scenario_edit_evidence(
        base_cfg,
        [
            *base_evid,
            _active_evidence(
                source_url=sec_url,
                claim="Q3 revenue rose 10%; bottom-up driver build supports raising nearTermCagr",
                confirm_confidence=0.80,
            ),
        ],
        baseline_config=base_cfg,
        baseline_evidence=base_evid,
    )
    assert [(c["gate"], c["status"]) for c in mixed_warn] == [
        ("SCENARIO_EDIT_EVIDENCE", "PASS"),
        ("SEC_CONFIRM_GATE", "PASS"),
        ("SEC_CONFIRM_HYGIENE", "WARN"),
    ]
    assert "bottom-up driver" in mixed_warn[-1]["detail"]


def test_checker_verdict_ignores_none_placeholder_gates(tmp_path: Path) -> None:
    log_path = tmp_path / "verdicts.jsonl"
    rec = verify_thesis.record_checker_verdict(
        log_path,
        ticker="CLS",
        verdict="PASS",
        failed_gates=["none", "N/A", "-"],
        notes="clean pass",
    )
    assert rec["failed_gates"] == []

    # Pre-existing legacy JSONL entry with "none" is also ignored when computing stats
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "timestamp": "2026-12-14T00:00:00+00:00",
                    "ticker": "CLS",
                    "verdict": "PASS",
                    "failed_gates": ["none"],
                    "notes": None,
                }
            )
            + "\n"
        )
        handle.write(
            json.dumps(
                {
                    "timestamp": "2026-12-14T01:00:00+00:00",
                    "ticker": "CLS",
                    "verdict": "REVISE",
                    "failed_gates": ["DRIVER_EPS_DRIFT", "na"],
                    "notes": "drift",
                }
            )
            + "\n"
        )

    stats = verify_thesis.compute_verdict_stats(log_path)
    assert stats["failedGateCounts"] == {"DRIVER_EPS_DRIFT": 1}


def test_scenario_calibration_warning_gates() -> None:
    sym_cfg = _base_config(prob_bull=0.20, prob_base=0.60, prob_bear=0.20)
    assert verify_thesis.check_prob_skew_guard(sym_cfg)["status"] == "PASS"

    skew_cfg = _base_config(prob_bull=0.35, prob_base=0.50, prob_bear=0.15)
    skew_warn = verify_thesis.check_prob_skew_guard(skew_cfg)
    assert skew_warn["status"] == "WARN"
    assert "bull-skewed" in skew_warn["detail"]

    retired_cfg = {"scenarios": [{"id": "bull", "name": "RETIRED", "prob": 0.5}]}
    assert verify_thesis.check_prob_skew_guard(retired_cfg)["status"] == "SKIP"

    anchor_ok = _base_config(prob_bull=0.20, prob_base=0.60, prob_bear=0.20)
    anchor_ok["market"] = {
        "price": 100.0,
        "eps": 5.0,
        "historicalMultiples": {"peP25": 22.0, "peMedian": 28.0},
        "enterpriseValue": 950.0,
        "marketCap": 1000.0,
    }
    assert verify_thesis.check_exit_pe_anchor_drift(anchor_ok)["status"] == "PASS"

    compressed_cfg = _base_config(prob_bull=0.20, prob_base=0.60, prob_bear=0.20)
    compressed_cfg["market"] = {
        "price": 160.0,
        "eps": 4.0,
        "historicalMultiples": {"peP25": 42.0, "peMedian": 48.0},
        "enterpriseValue": 900.0,
        "marketCap": 1000.0,
    }
    comp_warn = verify_thesis.check_exit_pe_anchor_drift(compressed_cfg)
    assert comp_warn["status"] == "WARN"
    assert "Bull exitPe 35.0x < curr 40.0x" in comp_warn["detail"]

    cash_floor_cfg = _base_config(prob_bull=0.20, prob_base=0.60, prob_bear=0.20)
    cash_floor_cfg["market"] = {
        "price": 100.0,
        "eps": 5.0,
        "enterpriseValue": 400.0,
        "marketCap": 1000.0,
    }
    cash_floor_cfg["scenarios"][2]["valuation"]["exitPe"] = 8.0  # < (1 - 0.4) * 20x = 12x
    cash_warn = verify_thesis.check_exit_pe_anchor_drift(cash_floor_cfg)
    assert cash_warn["status"] == "WARN"
    assert "net-cash P/E" in cash_warn["detail"]

    assert verify_thesis.check_tail_triple_count(anchor_ok)["status"] == "PASS"
    triple_cfg = _base_config(prob_bull=0.20, prob_base=0.50, prob_bear=0.30)
    triple_cfg["market"] = {"historicalMultiples": {"peMedian": 42.0}}
    triple_cfg["scenarios"][2]["growth"]["epsCagr"] = -0.08
    triple_cfg["scenarios"][2]["valuation"]["exitPe"] = 10.0
    triple_warn = verify_thesis.check_tail_triple_count(triple_cfg)
    assert triple_warn["status"] == "WARN"
    assert "Bear stacks" in triple_warn["detail"]

    assert verify_thesis.check_bear_floor_optimism(anchor_ok)["status"] == "PASS"
    opt_bear_cfg = _base_config(prob_bull=0.25, prob_base=0.50, prob_bear=0.25)
    opt_bear_cfg["market"] = {"eps": -0.5}
    opt_bear_cfg["risk"] = {"volatility": 0.90}
    opt_bear_cfg["scenarios"][2]["growth"]["epsCagr"] = 0.05
    opt_bear_cfg["scenarios"][2]["valuation"]["exitPe"] = 20.0
    opt_warn = verify_thesis.check_bear_floor_optimism(opt_bear_cfg)
    assert opt_warn["status"] == "WARN"
    assert "high-risk Bear floor stays optimistic" in opt_warn["detail"]

    assert verify_thesis.check_scenario_edit_shock(anchor_ok, None)["status"] == "SKIP"
    assert verify_thesis.check_scenario_edit_shock(anchor_ok, anchor_ok)["status"] == "PASS"
    shocked = _base_config(prob_bull=0.30, prob_base=0.50, prob_bear=0.20, base_cagr=0.22)
    shocked["scenarios"][2]["valuation"]["exitPe"] = 10.0
    shock_warn = verify_thesis.check_scenario_edit_shock(shocked, anchor_ok)
    assert shock_warn["status"] == "WARN"
    assert "bull.prob" in shock_warn["detail"]
    assert "base.epsCagr" in shock_warn["detail"]
    assert "bear.exitPe" in shock_warn["detail"]

    # STALE_EPS_OVERRIDE coverage
    assert verify_thesis.check_override_eps_staleness(_base_config())["status"] == "SKIP"
    missing_date = _base_config()
    missing_date["model"]["preferences"]["overrides"] = {"eps": 5.0}
    assert verify_thesis.check_override_eps_staleness(missing_date)["status"] == "WARN"
    stale_date = _base_config()
    stale_date["model"]["preferences"]["overrides"] = {"eps": 5.0, "epsAsOf": "2026-01-01"}
    stale_date["market"] = {"eps": 4.0, "marketDataUpdatedAt": "2026-12-14T00:00:00Z"}
    assert verify_thesis.check_override_eps_staleness(stale_date)["status"] == "WARN"
    fresh_date = _base_config()
    fresh_date["model"]["preferences"]["overrides"] = {"eps": 5.0, "epsAsOf": "2026-12-01"}
    fresh_date["market"] = {"eps": 4.0, "marketDataUpdatedAt": "2026-12-14T00:00:00Z"}
    assert verify_thesis.check_override_eps_staleness(fresh_date)["status"] == "PASS"


def test_eps_adjustments_reconciliation_and_carry_forward() -> None:
    # 1. Absent -> SKIP
    skip = verify_thesis.check_eps_adjustments(_base_config())
    assert [c["gate"] for c in skip] == ["EPS_ADJUSTMENTS_RECONCILIATION"]
    assert skip[0]["status"] == "SKIP"

    # 2. Reconciled + current -> both PASS
    ok_cfg = _base_config()
    ok_cfg["market"] = {"eps": 4.0, "marketDataUpdatedAt": "2026-12-14T00:00:00Z"}
    ok_cfg["model"]["preferences"]["overrides"] = {"eps": 4.75, "epsAsOf": "2026-12-01"}
    ok_cfg["model"]["preferences"]["eps_adjustments"] = [
        {
            "id": "sbc-addback",
            "item": "SBC after tax",
            "period": "TTM",
            "direction": "add",
            "amount": 1.0,
            "adjust": True,
            "fact_status": "complete",
            "source_kind": "reported",
            "source_ref": "https://example.org/report#eps",
            "quote": "SBC was $1 and the equity gain was $0.25 per share.",
            "as_of": "2026-12-01",
        },
        {
            "id": "one-off-gain",
            "item": "Equity security mark",
            "period": "2026Q3",
            "direction": "subtract",
            "amount": 0.25,
            "adjust": True,
            "fact_status": "complete",
            "source_kind": "reported",
            "source_ref": "https://example.org/report#eps",
            "quote": "SBC was $1 and the equity gain was $0.25 per share.",
            "as_of": "2026-12-01",
        },
    ]
    res_ok = {c["gate"]: c for c in verify_thesis.check_eps_adjustments(ok_cfg)}
    assert res_ok["EPS_ADJUSTMENTS_RECONCILIATION"]["status"] == "PASS"
    assert res_ok["EPS_ADJUSTMENTS_CARRY_FORWARD"]["status"] == "PASS"

    # 3. Mismatch -> HARD FAIL; pre-filing + gap -> WARN
    bad_cfg = _base_config()
    bad_cfg["market"] = {"eps": 4.0, "marketDataUpdatedAt": "2026-12-14T00:00:00Z"}
    bad_cfg["model"]["preferences"]["overrides"] = {"eps": 5.50, "epsAsOf": "2026-10-01"}
    bad_cfg["reviewed_filings"] = [{"filing_date": "2026-11-20", "url": "https://sec.gov/1"}]
    bad_cfg["model"]["preferences"]["eps_adjustments"] = [
        {
            "id": "sbc-addback",
            "item": "SBC",
            "period": "2026Q2",
            "direction": "add",
            "amount": 1.0,
            "adjust": True,
            "fact_status": "gap",
            "as_of": "2026-10-01",
        }
    ]
    res_bad = {c["gate"]: c for c in verify_thesis.check_eps_adjustments(bad_cfg)}
    assert res_bad["EPS_ADJUSTMENTS_RECONCILIATION"]["status"] == "FAIL"
    assert res_bad["EPS_ADJUSTMENTS_RECONCILIATION"]["severity"] == "HARD"
    assert res_bad["EPS_ADJUSTMENTS_CARRY_FORWARD"]["status"] == "WARN"
    assert "fact_status=gap" in res_bad["EPS_ADJUSTMENTS_CARRY_FORWARD"]["detail"]
    assert "pre-filing" in res_bad["EPS_ADJUSTMENTS_CARRY_FORWARD"]["detail"]


def test_scenario_consensus_gap_gate() -> None:
    # Missing consensus -> SKIP
    skip = verify_thesis.check_scenario_consensus_gap(_base_config())
    assert skip["gate"] == "SCENARIO_CONSENSUS_GAP"
    assert skip["status"] == "SKIP"

    # Within bounds -> PASS
    calm_cfg = _base_config()
    calm_cfg["market"] = {
        "eps": 10.68,
        "consensus": {
            "fy0": {"epsAvg": 12.87, "analysts": 6},
            "fy1": {"epsAvg": 15.41, "analysts": 25},
        },
    }
    calm_cfg["scenarios"][1]["growth"]["epsCagr"] = 0.10
    assert verify_thesis.check_scenario_consensus_gap(calm_cfg)["status"] == "PASS"

    # Large FY+1 divergence -> WARN
    hot_cfg = _base_config()
    hot_cfg["market"] = {
        "eps": 8.36,
        "consensus": {
            "fy0": {"epsAvg": 9.65, "analysts": 53},
            "fy1": {"epsAvg": 16.62, "analysts": 56},
        },
    }
    hot_cfg["scenarios"][1]["growth"]["epsCagr"] = 0.12
    warn = verify_thesis.check_scenario_consensus_gap(hot_cfg)
    assert warn["status"] == "WARN"
    assert warn["severity"] == "WARN"
    assert "implied Y3-5 fade" in warn["detail"]


def test_scenario_monotonicity_and_driver_arithmetic() -> None:
    ok_cfg = _base_config()
    assert verify_thesis.check_scenario_monotonicity(ok_cfg)["status"] == "PASS"

    inv_cfg = _base_config()
    inv_cfg["scenarios"][2]["growth"]["epsCagr"] = 0.20  # Bear > Base
    inv_cfg["scenarios"][1]["valuation"]["exitPe"] = 50.0  # Base > Bull
    res_inv = verify_thesis.check_scenario_monotonicity(inv_cfg)
    assert res_inv["status"] == "FAIL"
    assert "bear.epsCagr" in res_inv["detail"]
    assert "base.exitPe" in res_inv["detail"]

    # Driver arithmetic mismatch + missing horizonYears WARN
    drv_cfg = _base_config()
    drv_cfg["scenarios"][1]["drivers"] = {
        "revenueBuild": [{"id": "a", "valueB": 10.0}],
        "netMargin": 0.20,
        "sharesM": 1000.0,
        "derivedEps": 3.00,  # recomputed = 2.00
    }
    drv_checks = {c["gate"]: c for c in verify_thesis.check_driver_reconciliation(drv_cfg)}
    assert drv_checks["DRIVER_ARITHMETIC"]["status"] == "FAIL"
    assert drv_checks["DRIVER_HORIZON_IMPLICIT"]["status"] == "WARN"

    # Exact arithmetic + explicit horizonYears -> PASS, no implicit WARN
    drv_cfg["scenarios"][1]["drivers"]["derivedEps"] = 2.00
    drv_cfg["scenarios"][1]["drivers"]["horizonYears"] = 5.0
    drv_checks_ok = {c["gate"]: c for c in verify_thesis.check_driver_reconciliation(drv_cfg)}
    assert drv_checks_ok["DRIVER_ARITHMETIC"]["status"] == "PASS"
    assert "DRIVER_HORIZON_IMPLICIT" not in drv_checks_ok


def test_checkpoint_parity_circular_evidence_pe_bounds_shock_and_verdict(tmp_path: Path) -> None:
    # 1. CHECKPOINT_SCENARIO_PARITY (_base_config: bull=0.35, base=0.50 -> cum=0.85; cagr=0.15 -> Y1=4.60)
    cfg = _base_config()
    cfg["market"] = {"eps": 4.0, "price": 100.0}
    cfg["predictions"] = [
        {
            "id": "checkpoint:TEST:fy2027:base",
            "probability": 0.70,  # live base+bull = 0.85
            "modeled_value": 3.00,  # live = 4.0 * 1.15 = 4.60
            "resolved": False,
        }
    ]
    cp_warn = verify_thesis.check_checkpoint_scenario_parity(cfg)
    assert cp_warn["status"] == "WARN"
    assert "base prob=" in cp_warn["detail"]
    assert "base Y1" in cp_warn["detail"]

    cfg["predictions"][0]["probability"] = 0.85
    cfg["predictions"][0]["modeled_value"] = 4.60
    assert verify_thesis.check_checkpoint_scenario_parity(cfg)["status"] == "PASS"

    # 2. SCENARIO_EDIT_EVIDENCE rejects circular-only evidence & warns on neutral-only
    base_cfg = _base_config()
    edit_cfg = _base_config(prob_bull=0.35, prob_base=0.45)
    circ_ev = [
        _active_evidence(
            source_url="data/analysis/TEST.json decision_journal",
            direction="bullish",
            claim="self",
        )
    ]
    circ_res = {
        c["gate"]: c
        for c in verify_thesis.check_scenario_edit_evidence(
            edit_cfg, circ_ev, baseline_config=base_cfg, baseline_evidence=[]
        )
    }
    assert circ_res["SCENARIO_EDIT_EVIDENCE"]["status"] == "FAIL"
    assert "circular" in circ_res["SCENARIO_EDIT_EVIDENCE"]["detail"]

    neut_ev = [
        _active_evidence(
            source_url="https://example.com/report",
            direction="neutral",
            claim="neutral",
        )
    ]
    neut_res = {
        c["gate"]: c
        for c in verify_thesis.check_scenario_edit_evidence(
            edit_cfg, neut_ev, baseline_config=base_cfg, baseline_evidence=[]
        )
    }
    assert neut_res["SCENARIO_EDIT_EVIDENCE"]["status"] == "PASS"
    assert neut_res["SCENARIO_EVIDENCE_DIRECTION"]["status"] == "WARN"

    # 3. EXIT_PE_ANCHOR_DRIFT upper bounds
    pe_cfg = _base_config()
    pe_cfg["market"] = {
        "price": 100.0,
        "eps": 4.0,
        "historicalMultiples": {"peP25": 15.0, "peP90": 30.0},
    }
    pe_cfg["scenarios"][1]["valuation"]["exitPe"] = 35.0
    pe_cfg["scenarios"][0]["valuation"]["exitPe"] = 60.0
    pe_warn = verify_thesis.check_exit_pe_anchor_drift(pe_cfg)
    assert pe_warn["status"] == "WARN"
    assert "Base exitPe" in pe_warn["detail"]
    assert "Bull exitPe" in pe_warn["detail"]

    # 4. Rolling 7d SCENARIO_EDIT_SHOCK
    roll_base = _base_config(prob_bull=0.40, prob_base=0.45)
    head_base = _base_config(prob_bull=0.33, prob_base=0.47)
    curr_edit = _base_config(prob_bull=0.25, prob_base=0.50)
    shock = verify_thesis.check_scenario_edit_shock(
        curr_edit, head_base, rolling_baseline_config=roll_base
    )
    assert shock["status"] == "WARN"
    assert "7d:bull.prob" in shock["detail"]

    # 4b. Clean-sheet reanchor exemption requires both reanchor=True and a drivers.revenueBuild block
    reanchor_no_drv = _base_config(prob_bull=0.25, prob_base=0.50)
    reanchor_no_drv["decision_journal"] = [{"action": "HOLD", "reanchor": True}]
    assert (
        verify_thesis.check_scenario_edit_shock(
            reanchor_no_drv, head_base, rolling_baseline_config=roll_base
        )["status"]
        == "WARN"
    )
    reanchor_with_drv = _base_config(prob_bull=0.25, prob_base=0.50)
    reanchor_with_drv["decision_journal"] = [{"action": "HOLD", "reanchor": True}]
    reanchor_with_drv["scenarios"][1]["drivers"] = {
        "revenueBuild": [{"id": "core", "valueB": 100.0}],
    }
    reanchor_ok = verify_thesis.check_scenario_edit_shock(
        reanchor_with_drv, head_base, rolling_baseline_config=roll_base
    )
    assert reanchor_ok["status"] == "PASS"
    assert "clean-sheet driver re-anchor documented" in reanchor_ok["detail"]

    # 5. CHECKER_VERDICT_RECORDED (local log present)
    log_path = tmp_path / "verdicts.jsonl"
    log_path.write_text("", encoding="utf-8")
    miss = verify_thesis.check_checker_verdict_recorded(
        "TEST", edit_cfg, base_cfg, verdict_log=log_path, use_git_diff=True
    )
    assert miss["status"] == "WARN"
    verify_thesis.record_checker_verdict(
        log_path, ticker="TEST", verdict="PASS", failed_gates=[], notes="ok"
    )
    hit = verify_thesis.check_checker_verdict_recorded(
        "TEST", edit_cfg, base_cfg, verdict_log=log_path, use_git_diff=True
    )
    assert hit["status"] == "PASS"


def test_two_stage_driver_checkpoint_terminal_peg_and_horizon_tier_checks() -> None:
    # 1. Two-stage driver EPS reconciliation & checkpoint Y1 parity
    cfg = _base_config()
    cfg["market"]["eps"] = 4.0
    cfg["model"]["preferences"]["horizon"] = 5
    cfg["scenarios"][1]["growth"] = {
        "epsCagr": 0.10,
        "nearTermCagr": 0.30,
        "nearTermYears": 2,
    }
    # Terminal EPS = 4 * 1.3^2 * 1.1^3 = 8.99756
    cfg["scenarios"][1]["drivers"] = {"horizonYears": 5, "derivedEps": 9.00, "falsifiers": []}
    drv_checks = {c["gate"]: c for c in verify_thesis.check_driver_reconciliation(cfg)}
    assert drv_checks["DRIVER_EPS_DRIFT"]["status"] == "PASS"

    cfg["predictions"] = [
        {
            "id": "checkpoint:TEST:fy2027:base",
            "probability": 0.85,
            "resolved": False,
            "modeled_value": 5.20,
        }
    ]
    chk_parity = verify_thesis.check_checkpoint_scenario_parity(cfg)
    assert chk_parity["status"] == "PASS"

    # 2. HORIZON_TIER_ALIGNMENT for core_compounder (5y warns, 7y passes) and cyclical (9y warns)
    policy = {"positionCaps": {"coreMinIntactProb": 0.80, "discountMinIntactProb": 0.50}}
    cfg["belief_state"] = {"thesis_intact_probability": 0.85}
    cfg["position"] = {"constraints": {"maxWeight": 0.25}}
    assert verify_thesis.check_horizon_tier_alignment(cfg, policy)["status"] == "WARN"
    cfg["model"]["preferences"]["horizon"] = 7
    assert verify_thesis.check_horizon_tier_alignment(cfg, policy)["status"] == "PASS"

    cyc = _base_config()
    cyc["belief_state"] = {"thesis_intact_probability": 0.65}
    cyc["position"] = {"constraints": {"maxWeight": 0.15}}
    cyc["model"]["preferences"]["horizon"] = 9
    assert verify_thesis.check_horizon_tier_alignment(cyc, policy)["status"] == "WARN"

    # 3. TERMINAL_PEG_CONSISTENCY gate
    cfg["scenarios"][1]["growth"]["epsCagr"] = 0.10
    cfg["scenarios"][1]["valuation"]["exitPe"] = 35.0
    cfg["market"]["fcfConversion"] = 0.50
    cfg["market"]["sbcAdjustedFcfPerShare"] = 1.80
    assert verify_thesis.check_terminal_peg_consistency(cfg)["status"] == "WARN"


def test_check_source_hygiene_social_and_bare_homepages(tmp_path: Path) -> None:
    thesis_dir = tmp_path / "docs" / "thesis"
    research_dir = tmp_path / "docs" / "research" / "tickers"
    thesis_dir.mkdir(parents=True)
    research_dir.mkdir(parents=True)
    (thesis_dir / "XYZ.md").write_text(
        "# XYZ\n\nSee https://www.xueqiu.com/12345/67890 for notes.\n", encoding="utf-8"
    )
    (research_dir / "xyz-note.md").write_text("# Clean dossier\n", encoding="utf-8")

    cfg = {
        "symbol": "XYZ",
        "decision_journal": [
            {"date": "2026-12-22", "artifact_path": "docs/research/tickers/xyz-note.md"}
        ],
    }
    legacy_row = {
        "date": "2026-01-01",
        "claim": "Old note",
        "source_url": "https://investor.example.com",
        "direction": "neutral",
        "strength": 0.5,
        "valid_to": None,
    }
    social_row = {
        "date": "2026-12-22",
        "claim": "Community post on mp.weixin.qq.com/s/abc",
        "source_url": "https://www.xueqiu.com/123/456",
        "direction": "neutral",
        "strength": 0.5,
        "valid_to": None,
    }
    social_check, homepage_check = verify_thesis.check_source_hygiene(
        "XYZ",
        cfg,
        [legacy_row, social_row],
        baseline_evidence=[legacy_row],
        repo_root=tmp_path,
    )
    assert social_check["gate"] == "SOURCE_HYGIENE_GUARD"
    assert social_check["status"] == "FAIL"
    assert social_check["severity"] == "HARD"
    assert "xueqiu.com" in social_check["detail"]
    assert "docs/thesis/XYZ.md" in social_check["detail"]
    assert homepage_check["status"] == "PASS"

    # Clean thesis + bare homepage on new structured parameter row -> HARD FAIL
    (thesis_dir / "XYZ.md").write_text("# XYZ\n\nPrimary filing only.\n", encoding="utf-8")
    param_bare = {
        "date": "2026-12-22",
        "claim": "Structured obs",
        "source_url": "https://www.chinatax.gov.cn",
        "direction": "bullish",
        "strength": 0.6,
        "parameter": "epsCagr",
        "valid_to": None,
    }
    social_ok, param_hp = verify_thesis.check_source_hygiene(
        "XYZ",
        cfg,
        [legacy_row, param_bare],
        baseline_evidence=[legacy_row],
        repo_root=tmp_path,
    )
    assert social_ok["status"] == "PASS"
    assert param_hp["status"] == "FAIL"
    assert param_hp["severity"] == "HARD"

    # Bare homepage on new non-parameter row -> WARN
    plain_bare = dict(legacy_row, date="2026-12-22", source_url="https://www.news.cn")
    _, plain_hp = verify_thesis.check_source_hygiene(
        "XYZ",
        cfg,
        [legacy_row, plain_bare],
        baseline_evidence=[legacy_row],
        repo_root=tmp_path,
    )
    assert plain_hp["status"] == "WARN"
    assert plain_hp["severity"] == "WARN"

    # Legacy baseline bare homepage alone -> PASS
    _, legacy_hp = verify_thesis.check_source_hygiene(
        "XYZ",
        cfg,
        [legacy_row],
        baseline_evidence=[legacy_row],
        repo_root=tmp_path,
    )
    assert legacy_hp["status"] == "PASS"


def test_prior_sigma_coverage_and_unabsorbed_evidence_inertia() -> None:
    cfg_missing = {
        "symbol": "XYZ",
        "belief_state": {"thesis_intact_probability": 0.6},
        "scenarios": [
            {
                "id": "base",
                "prob": 1.0,
                "growth": {"epsCagr": 0.1, "nearTermCagr": 0.15, "epsCagrSigma": 0.03},
                "valuation": {"exitPe": 20.0, "exitPeSigma": None},
            }
        ],
        "decision_journal": [],
    }
    miss_chk = verify_thesis.check_prior_sigma_coverage(cfg_missing)
    assert miss_chk["gate"] == "PRIOR_SIGMA_MISSING"
    assert miss_chk["status"] == "WARN"
    assert "base.exitPeSigma" in miss_chk["detail"]
    assert "base.nearTermCagrSigma" in miss_chk["detail"]

    cfg_full = {
        "symbol": "XYZ",
        "belief_state": {"thesis_intact_probability": 0.6},
        "scenarios": [
            {
                "id": "base",
                "prob": 1.0,
                "growth": {
                    "epsCagr": 0.1,
                    "nearTermCagr": 0.15,
                    "epsCagrSigma": 0.03,
                    "nearTermCagrSigma": 0.04,
                },
                "valuation": {"exitPe": 20.0, "exitPeSigma": 2.0},
            }
        ],
        "decision_journal": [],
    }
    assert verify_thesis.check_prior_sigma_coverage(cfg_full)["status"] == "PASS"

    # Without baseline -> SKIP
    assert verify_thesis.check_unabsorbed_evidence_inertia(cfg_full, [])["status"] == "SKIP"

    strong_row = {
        "date": "2026-12-22",
        "claim": "Major new finding",
        "source_url": "https://example.com/filing",
        "direction": "bullish",
        "strength": 0.7,
        "valid_to": None,
    }
    # Strong new evidence with zero scenario/TIP movement -> WARN
    assert (
        verify_thesis.check_unabsorbed_evidence_inertia(
            cfg_full, [strong_row], baseline_config=cfg_full, baseline_evidence=[]
        )["status"]
        == "WARN"
    )
    # New docs/research artifact with zero movement -> WARN
    cfg_with_dossier = dict(
        cfg_full,
        decision_journal=[{"date": "2026-12-22", "artifact_path": "docs/research/tickers/xyz.md"}],
    )
    assert (
        verify_thesis.check_unabsorbed_evidence_inertia(
            cfg_with_dossier, [], baseline_config=cfg_full, baseline_evidence=[]
        )["status"]
        == "WARN"
    )
    # A likelihood, a TIP edit and a tiny probability edit each leave the claim open.
    for cfg, row in (
        (cfg_full, dict(strong_row, parameter="epsCagr", strength=0.2)),
        (dict(cfg_full, belief_state={"thesis_intact_probability": 0.65}), strong_row),
    ):
        result = verify_thesis.check_unabsorbed_evidence_inertia(
            cfg, [row], baseline_config=cfg_full, baseline_evidence=[]
        )
        assert result["status"] == "WARN"
        assert [v for k, v in result["requests"].items() if k.startswith("evidence:")] == [
            "Major new finding"
        ]
    # Even a correctly directed, probability-neutral transfer does not settle a claim.
    tiny = verify_thesis.check_unabsorbed_evidence_inertia(
        _base_config(prob_bull=0.350001, prob_bear=0.149999),
        [strong_row],
        baseline_config=_base_config(),
        baseline_evidence=[],
    )
    assert "weightedExits" not in tiny["requests"] and tiny["status"] == "WARN"
    # Weak new evidence only -> PASS
    weak_row = dict(strong_row, strength=0.3)
    assert (
        verify_thesis.check_unabsorbed_evidence_inertia(
            cfg_full, [weak_row], baseline_config=cfg_full, baseline_evidence=[]
        )["status"]
        == "PASS"
    )


def test_thesis_review_cannot_hide_behind_individually_weak_observations() -> None:
    before = _base_config()
    after = dict(before, decision_journal=[dict(artifact_path="docs/thesis/XYZ.md")])
    rows = [
        dict(
            date="2026-12-22",
            claim=f"Reported liquidity {index}",
            source_url=f"https://example.com/filing/{index}",
            direction=direction,
            strength=0.4,
            valid_to=None,
        )
        for index, direction in enumerate(("neutral", "bearish", "bullish", "neutral"))
    ]

    def check(current, old):
        return verify_thesis.check_unabsorbed_evidence_inertia(
            current, rows, baseline_config=before, baseline_evidence=old
        )

    assert "dossier" in check(after, [])["requests"]
    assert check(before, [])["status"] == "PASS"
    assert check(after, rows)["status"] == "PASS"


def test_under_crediting_gates_rev_horizon_guide_and_exit_pe() -> None:
    # 1. REV_HORIZON_INVERSION
    inv_cfg: dict[str, Any] = {
        "market": {"consensus": {"fy1": {"revAvg": 725.82e9, "revAnalysts": 58}}},
        "scenarios": [
            {"id": "base", "drivers": {"derivedRevenueB": 734.78, "horizonYears": 5.0}},
        ],
    }
    res_warn = verify_thesis.check_rev_horizon_inversion(inv_cfg)
    assert res_warn["status"] == "WARN"
    assert "1.01x" in res_warn["detail"]

    ok_cfg: dict[str, Any] = {
        "market": {"consensus": {"fy1": {"revAvg": 725.82e9, "revAnalysts": 58}}},
        "scenarios": [
            {"id": "base", "drivers": {"derivedRevenueB": 987.28, "horizonYears": 5.0}},
        ],
    }
    assert verify_thesis.check_rev_horizon_inversion(ok_cfg)["status"] == "PASS"

    thin_cfg: dict[str, Any] = {
        "market": {"consensus": {"fy1": {"revAvg": 100e9, "revAnalysts": 2}}},
        "scenarios": [{"id": "base", "drivers": {"derivedRevenueB": 100.0, "horizonYears": 5.0}}],
    }
    assert verify_thesis.check_rev_horizon_inversion(thin_cfg)["status"] == "SKIP"
    assert verify_thesis.check_rev_horizon_inversion({"scenarios": []})["status"] == "SKIP"

    # 2. BASE_UNDER_GUIDE_CHECK
    guide_base: dict[str, Any] = {
        "symbol": "TST",
        "guidance_history": [
            {
                "fiscalYear": 2024,
                "initialGuideGrowth": 0.10,
                "actualGrowth": 0.20,
                "status": "actual",
            },
            {
                "fiscalYear": 2025,
                "initialGuideGrowth": 0.15,
                "actualGrowth": 0.25,
                "status": "actual",
            },
            {
                "fiscalYear": 2026,
                "initialGuideGrowth": 0.20,
                "actualGrowth": 0.30,
                "status": "actual",
            },
            {"fiscalYear": 2027, "initialGuideGrowth": 0.39, "status": "open"},
        ],
        "scenarios": [{"id": "base", "growth": {"nearTermCagr": 0.25, "epsCagr": 0.15}}],
    }
    assert verify_thesis.check_base_under_guide(guide_base)["status"] == "SKIP"
    guide_base["guidance_history"][-1]["initialGuideRevB"] = 10
    assert verify_thesis.check_base_under_guide(guide_base)["status"] == "WARN"
    plan: dict[str, Any] = dict(
        currency="USD", ends=["2027-12-31"], paths=dict(base=dict(revenueB=[9]))
    )
    comparable = dict(guide_base, model=dict(preferences=dict(annualPlan=plan)))
    g_warn = verify_thesis.check_base_under_guide(comparable)
    assert g_warn["status"] == "WARN" and "-10.00%" in g_warn["detail"]
    plan["paths"]["base"]["revenueB"] = [10]
    assert verify_thesis.check_base_under_guide(comparable)["status"] == "PASS"

    # OVER_PROMISER skips floor warning
    over_prom: dict[str, Any] = {
        "symbol": "OPR",
        "guidance_history": [
            {
                "fiscalYear": yr,
                "initialGuideGrowth": 0.50,
                "actualGrowth": 0.10,
                "status": "actual",
            }
            for yr in (2023, 2024, 2025)
        ]
        + [{"fiscalYear": 2027, "initialGuideGrowth": 1.80, "status": "open"}],
        "scenarios": [{"id": "base", "growth": {"epsCagr": 0.20}}],
    }
    assert verify_thesis.check_base_under_guide(over_prom)["status"] == "SKIP"
    assert verify_thesis.check_base_under_guide({"scenarios": []})["status"] == "SKIP"
    assert (
        verify_thesis.check_base_under_guide(
            {
                "symbol": "QTR",
                "guidance_history": [
                    {
                        "fiscalYear": 2026,
                        "period": "Q",
                        "fiscalQuarter": 1,
                        "initialGuideRevB": 10.0,
                        "actualRevB": 11.0,
                        "status": "actual",
                    }
                ],
                "scenarios": [{"id": "base", "growth": {"epsCagr": 0.10}}],
            }
        )["status"]
        == "SKIP"
    )
    assert (
        verify_thesis.check_base_under_guide(
            dict(
                guide_base,
                guidance_history=guide_base["guidance_history"][:-1],
            )
        )["status"]
        == "SKIP"
    )
    assert verify_thesis.check_base_under_guide(dict(guide_base, scenarios=[]))["status"] == "SKIP"

    # 3. EXIT_PE_BELOW_P25
    pe_warn_cfg: dict[str, Any] = {
        "market": {"historicalMultiples": {"peP25": 32.3, "sampleCount": 105}},
        "scenarios": [{"id": "base", "valuation": {"exitPe": 20.0}}],
    }
    pe_res = verify_thesis.check_exit_pe_below_p25(pe_warn_cfg)
    assert pe_res["status"] == "WARN"
    assert "38.08%" in pe_res["detail"]

    pe_pass_cfg: dict[str, Any] = {
        "market": {"historicalMultiples": {"peP25": 20.0, "sampleCount": 105}},
        "scenarios": [{"id": "base", "valuation": {"exitPe": 20.0}}],
    }
    assert verify_thesis.check_exit_pe_below_p25(pe_pass_cfg)["status"] == "PASS"

    pe_skip_cfg: dict[str, Any] = {
        "market": {"historicalMultiples": {"peP25": 32.3, "sampleCount": 12}},
        "scenarios": [{"id": "base", "valuation": {"exitPe": 20.0}}],
    }
    assert verify_thesis.check_exit_pe_below_p25(pe_skip_cfg)["status"] == "SKIP"


def test_decision_journal_integrity_checks_duplicates_and_order() -> None:
    assert verify_thesis.check_decision_journal_integrity({})["status"] == "SKIP"
    ok_cfg: dict[str, Any] = {
        "decision_journal": [
            {"date": "2026-12-11", "action": "BUY", "situation": "init"},
            {"date": "2026-12-14", "action": "HOLD", "situation": "audit"},
            {"date": "2026-12-22", "action": "HOLD", "situation": "reanchor"},
        ]
    }
    assert verify_thesis.check_decision_journal_integrity(ok_cfg)["status"] == "PASS"

    dup_cfg: dict[str, Any] = {
        "decision_journal": [
            {"date": "2026-12-22", "action": "HOLD", "situation": "reanchor"},
            {"date": "2026-12-14", "action": "HOLD", "situation": "audit"},
            {"date": "2026-12-22", "action": "HOLD", "situation": "reanchor"},
            "not-a-dict",
        ]
    }
    res = verify_thesis.check_decision_journal_integrity(dup_cfg)
    assert res["status"] == "WARN"
    assert "duplicate" in res["detail"] and "out-of-order" in res["detail"]


def test_reanchor_unincorporated_evidence_and_fractional_horizon_checkpoint() -> None:
    # 1. Re-anchor scenario edit with new directional evidence missing incorporated_at -> WARN
    base_cfg = _base_config()
    curr_cfg = _base_config()
    curr_cfg["scenarios"][1]["growth"]["epsCagr"] = 0.20
    curr_cfg["decision_journal"] = [
        {"date": "2026-12-26", "action": "WATCH", "reanchor": True, "situation": "rebuild"}
    ]
    uninc = [
        {
            "date": "2026-12-26",
            "claim": "New order announced",
            "source_url": "https://example.com/order",
            "direction": "bullish",
            "strength": 0.4,
            "valid_from": "2026-12-26",
            "valid_to": None,
        }
    ]
    res_warn = {
        c["gate"]: c
        for c in verify_thesis.check_scenario_edit_evidence(
            curr_cfg, uninc, baseline_config=base_cfg, baseline_evidence=[]
        )
    }
    assert res_warn["SCENARIO_EDIT_EVIDENCE"]["status"] == "PASS"
    assert res_warn["SCENARIO_EVIDENCE_UNINCORPORATED"]["status"] == "WARN"

    # Stamping incorporated_at clears the warning
    inc = [{**uninc[0], "incorporated_at": "2026-12-26"}]
    res_clean = {
        c["gate"]: c
        for c in verify_thesis.check_scenario_edit_evidence(
            curr_cfg, inc, baseline_config=base_cfg, baseline_evidence=[]
        )
    }
    assert "SCENARIO_EVIDENCE_UNINCORPORATED" not in res_clean

    # 2. Fractional horizon (4.5y) evaluates first annual checkpoint at t = 0.5y
    frac_cfg = _base_config(base_cagr=0.44)
    frac_cfg["scenarios"][0]["growth"]["epsCagr"] = 0.60
    frac_cfg["model"]["preferences"]["horizon"] = 4.5
    frac_cfg["market"] = {"eps": 4.0, "price": 100.0}
    # A full year would give 5.76, outside the 10% tolerance.
    frac_cfg["predictions"] = [
        {
            "id": "checkpoint:TEST:fy2027:base",
            "probability": 0.85,
            "modeled_value": 4.80,
            "resolved": False,
        }
    ]
    assert verify_thesis.check_checkpoint_scenario_parity(frac_cfg)["status"] == "PASS"
    frac_cfg["predictions"][0]["modeled_value"] = 5.76
    assert verify_thesis.check_checkpoint_scenario_parity(frac_cfg)["status"] == "WARN"


def test_exit_pe_checks_catch_compression_and_expansion_without_spot():
    cfg = _base_config()
    hm = {"peP25": 18.72, "peMedian": 24.82, "peP75": 27.89, "sampleCount": 105}
    cfg["market"]["historicalMultiples"] = hm
    bull, base, bear = [s["valuation"] for s in cfg["scenarios"]]
    bull["exitPe"], base["exitPe"] = 18.97, 17.08
    assert verify_thesis.check_exit_pe_below_p25(cfg)["status"] == "WARN"
    result = verify_thesis.check_exit_pe_range(cfg)
    assert result["status"] == "WARN" and "Bull" in result["detail"]
    bull["exitPe"], base["exitPe"], bear["exitPe"] = 35, 28, 25
    detail = verify_thesis.check_exit_pe_range(cfg)["detail"]
    assert "Base" in detail and "Bear" in detail
    bull["exitPe"], base["exitPe"], bear["exitPe"] = 24.82, 27.89, 24.82
    assert verify_thesis.check_exit_pe_range(cfg)["status"] == "PASS"
    for n in [None, True, float('inf'), 23, 24.5]:
        hm["sampleCount"] = n
        assert verify_thesis.check_exit_pe_below_p25(cfg)["status"] == "SKIP"
        assert verify_thesis.check_exit_pe_range(cfg)["status"] == "SKIP"
    hm["sampleCount"] = 24
    assert verify_thesis.check_exit_pe_range(cfg)["status"] == "PASS"
    cfg["scenarios"][0]["name"] = "RETIRED Bull"
    assert verify_thesis.check_exit_pe_range(cfg)["status"] == "SKIP"
    hm["peMedian"] = 999
    assert verify_thesis.check_exit_pe_range(cfg)["status"] == "SKIP"


def test_exit_pe_annual_history_independent_of_recent_quartiles():
    cfg = _base_config()
    cfg["meta"] = {"asOf": "2026-12-26"}
    rows = [dict(year=2016 + i, close=40 + i * 2, dilutedEps=2) for i in range(10)]

    def check(sample):
        cfg["exitPeHistory"] = {"annual": sample, "source": "research"}
        return verify_thesis.check_exit_pe_range(cfg, annual=True)

    assert check(rows[::-1])["status"] == "PASS"
    cfg["scenarios"][1]["valuation"]["exitPe"] = 20
    result = check(rows)
    assert result["status"] == "WARN" and "22.25-26.75" in result["detail"]
    for bad in [
        [],
        rows[:-1],
        rows + [rows[-1]],
        rows + [dict(rows[-1], year=2026)],
        [dict(rows[0], year=2010), *rows[1:]],
        [dict(rows[0], dilutedEps=0), *rows[1:]],
    ]:
        assert check(bad)["status"] == "SKIP"
    cfg["meta"]["asOf"] = "2028-01-01"
    assert check(rows)["status"] == "SKIP"


def test_calibration_flags_both_signs_and_separates_event_from_investment_bias():
    def forecast(name, p, outcome, direction):
        return dict(
            id=name,
            probability=p,
            outcome=outcome,
            direction=direction,
            resolved=True,
            registered_date="2024-01-01",
            outcome_available_date="2024-01-02",
            resolved_date="2024-01-03",
        )

    beat = forecast("beat", 0.2, True, "bullish")
    miss = forecast("miss", 0.8, False, "bearish")
    for pred in [beat, miss]:
        result = verify_thesis.check_calibration_overconfidence(_base_config(predictions=[pred]))
        assert result["status"] == "WARN" and "Brier=0.6400" in result["detail"]
    cfg = _base_config(
        predictions=[beat, miss, dict(beat, id="checkpoint:bull:fy2024")], base_cagr=0.10
    )
    result = verify_thesis.check_calibration_overconfidence(cfg, baseline_config=_base_config())
    assert result["status"] == "WARN"
    assert "meanBias=+0.0%" in result["detail"] and "surprise=+80.0%" in result["detail"]
    assert "bearish weighted" in result["detail"]
    opposite = [dict(beat, direction="bearish"), dict(miss, direction="bullish")]
    result = verify_thesis.check_calibration_overconfidence(_base_config(predictions=opposite))
    assert result["status"] == "WARN" and "surprise=-80.0%" in result["detail"]
    pairs = (
        [dict(p, independenceGroup="one") for p in (beat, miss)]
        + opposite[:1]
        + [dict(miss, direction=None)]
    )
    assert verify_thesis._signed_surprises(pairs) == pytest.approx([0.8, -0.8])
    assert (
        verify_thesis.check_calibration_overconfidence(
            _base_config(predictions=[beat, miss, *opposite])
        )["status"]
        == "PASS"
    )


@pytest.mark.parametrize("direction,sign", [("bullish", 1), ("bearish", -1)])
def test_evidence_inertia_checks_signed_effect_of_two_stage_edits(direction, sign):
    row = dict(
        date="2026-12-22",
        claim="new fact",
        source_url="https://example.com/filing",
        direction=direction,
        strength=0.7,
    )
    cfg = _base_config()

    def check():
        return verify_thesis.check_unabsorbed_evidence_inertia(
            cfg, [row], baseline_config=_base_config(), baseline_evidence=[]
        )

    cfg["scenarios"][-1]["valuation"]["exitPe"] -= sign * 0.01
    assert "weightedExits" in check()["requests"] and check()["status"] == "WARN"
    cfg["scenarios"][1]["growth"].update(nearTermCagr=0.15 + sign * 0.03, nearTermYears=2)
    assert "weightedExits" not in check()["requests"] and check()["status"] == "WARN"
    cfg["scenarios"][0]["valuation"].clear()
    assert "weightedExits" in check()["requests"] and check()["status"] == "WARN"
    row["direction"] = "neutral"
    assert "weightedExits" not in check()["requests"] and check()["status"] == "WARN"


def test_accounting_note_windows_and_gaps() -> None:
    cfg = _base_config()
    prefs = cfg["model"]["preferences"]
    check = verify_thesis.check_accounting_notes
    assert check(cfg)["status"] == "SKIP"
    note = dict(
        id="segment", item="segment mix", period="FY26", source_ref="https://example.org/report"
    )
    window = dict(
        **note,
        kind="basis_change",
        quote="We recast FY25",
        comparable_from="2025-01-01",
        comparable_to="2026-12-31",
    )
    prefs["accounting_notes"] = [window]
    assert check(cfg)["status"] == "PASS"
    for bad in (
        None,
        [None],
        [window, window],
        [dict(window, comparable_to="2026-02-30")],
        [dict(window, comparable_to="2024-01-01")],
        [dict(window, source_ref="https://example.org/")],
        [dict(window, kind="not_disclosed")],
        [dict(window, quote=" ")],
    ):
        prefs["accounting_notes"] = bad
        assert check(cfg)["status"] == "FAIL"
    prefs["accounting_notes"] = [dict(note, kind="not_disclosed")]
    assert check(cfg)["status"] == "WARN"
    assert "segment" in check(cfg)["detail"]


def test_adjustment_provenance_required_before_reconciliation() -> None:
    cfg = _base_config()
    prefs = cfg["model"]["preferences"]
    prefs["overrides"] = {"eps": 5.0}
    entry = dict(
        id="a",
        item="cost",
        period="Q1",
        adjust=True,
        direction="add",
        amount=1.0,
        source_kind="derived",
        formula="2 / 2",
        fact_status="complete",
        quote="The cost was two dollars.",
        source_ref="https://example.org/report",
    )
    check = verify_thesis.check_eps_adjustments
    for bad in (
        False,
        [dict(entry, source_ref="https://reddit.com/post")],
        [dict(entry, quote=" ")],
        [dict(entry, formula=None)],
        [dict(entry, source_kind="guess")],
        [dict(entry, fact_status="gap")],
        [dict(entry, adjust=1)],
    ):
        prefs["eps_adjustments"] = bad
        assert check(cfg)[0]["status"] == "FAIL"
    prefs["eps_adjustments"] = [entry]
    assert check(cfg)[0]["status"] == "PASS"
    prefs["eps_adjustments"] = [dict(entry, fact_status="gap", adjust=False)]
    prefs["overrides"] = {"eps": 4.0}
    checks = check(cfg)
    assert checks[0]["status"] == "PASS"
    assert "fact_status=gap" in checks[1]["detail"]


def test_clean_unchanged_ticker_passes_without_false_hold_and_uses_equity_pe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis, data = _setup_synthetic_repo(tmp_path)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)

    cfg = _base_config(base_cagr=0.06)
    cfg["meta"] = {"asOf": "2026-12-28T00:00:00Z"}
    cfg["market"].update(
        price=100.0,
        eps=4.0,
        dividendYield=0.0,
        historicalMultiples={"peP25": 14.0, "peMedian": 18.0, "peP75": 24.0, "sampleCount": 100},
    )
    cfg["scenarios"][0]["valuation"] = {"exitPe": 16.0, "exitCashPerShare": 25.0}
    cfg["scenarios"][1]["valuation"] = {"exitPe": 12.0, "exitCashPerShare": 25.0}
    cfg["scenarios"][2]["valuation"] = {"exitPe": 8.0, "exitCashPerShare": 12.0}
    (analysis / "TEST.json").write_text(json.dumps(cfg), encoding="utf-8")

    pe_dir = tmp_path / "valuation" / "pe-history"
    pe_dir.mkdir(parents=True, exist_ok=True)
    pe_hist = {
        "symbol": "TEST",
        "ipoYear": 2015,
        "fiscalEndMonth": 12,
        "ipoSource": "https://example.org/ipo",
        "source": "Annual filings",
        "annual": [
            {"year": 2015 + i, "close": 2.0 * (10 + i), "dilutedEps": 2.0} for i in range(11)
        ],
    }
    (pe_dir / "TEST.json").write_text(json.dumps(pe_hist), encoding="utf-8")

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q", "-b", "baseline")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")

    rc = verify_thesis.main(
        [
            "--ticker",
            "TEST",
            "--json",
            "--repo-root",
            str(tmp_path),
            "--data-dir",
            str(analysis),
            "--root-data-dir",
            str(data),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["passed"] is True
    assert payload.get("researchStatus") != "HOLD"
    assert payload["tickers"][0]["researchRequests"] == {}
    by_gate = {c["gate"]: c["status"] for c in payload["tickers"][0]["checks"]}
    assert by_gate["EXIT_PE_BELOW_P25"] == "PASS"
    assert by_gate["EXIT_PE_ANNUAL_RANGE"] == "PASS"
    assert by_gate["EXIT_PE_IPO_COVERAGE"] == "PASS"


def test_eps_only_refresh_preserves_baseline_exit_pe_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    analysis, data = _setup_synthetic_repo(tmp_path)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(key, raising=False)

    cfg = _base_config(base_cagr=0.0)
    cfg["meta"] = {"asOf": "2026-12-28T00:00:00Z"}
    cfg["market"].update(
        price=100.0,
        eps=4.0,
        dividendYield=0.0,
        historicalMultiples={"peP25": 20.0, "peMedian": 24.0, "peP75": 30.0, "sampleCount": 100},
    )
    cfg["scenarios"][0]["growth"] = {"epsCagr": 0.0}
    cfg["scenarios"][1]["growth"] = {"epsCagr": 0.0}
    cfg["scenarios"][2]["growth"] = {"epsCagr": 0.0}
    cfg["scenarios"][0]["valuation"] = {"exitPe": 16.0, "exitCashPerShare": 25.0}
    cfg["scenarios"][1]["valuation"] = {"exitPe": 12.0, "exitCashPerShare": 25.0}
    cfg["scenarios"][2]["valuation"] = {"exitPe": 8.0, "exitCashPerShare": 25.0}
    cfg_path = analysis / "TEST.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q", "-b", "baseline")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")

    # Refresh market.eps only (4.0 -> 2.0): Base equity P/E rises from 18.25x (WARN) to 24.50x (PASS).
    refreshed = dict(cfg, market=dict(cfg["market"], eps=2.0))
    cfg_path.write_text(json.dumps(refreshed), encoding="utf-8")

    result = verify_thesis.verify_ticker(
        "TEST",
        repo_root=tmp_path,
        analysis_dir=analysis,
        root_data_dir=data,
        base_ref="HEAD",
        use_git_diff=True,
    )
    by_gate = {c["gate"]: c["status"] for c in result["checks"]}
    assert by_gate["EXIT_PE_BELOW_P25"] == "PASS"
    assert "EXIT_PE_BELOW_P25" in result["researchRequests"]
    assert "18.25x" in result["researchRequests"]["EXIT_PE_BELOW_P25"]


def test_ex_interest_eps_with_exit_cash_skips_reported_pe_history() -> None:
    cfg = _base_config(base_cagr=0.0)
    cfg["model"]["preferences"] = {
        "overrides": {"eps": 1.75, "epsAsOf": "2026-12-28", "epsBasis": "operatingExInterest"}
    }
    cfg["market"].update(
        price=19.0,
        eps=2.09,
        dividendYield=0.0,
        historicalMultiples={"peP25": 9.97, "peMedian": 11.21, "peP75": 13.79, "sampleCount": 105},
    )
    cfg["scenarios"][0]["valuation"] = {"exitPe": 15.5, "exitCashPerShare": 9.54}
    cfg["scenarios"][1]["valuation"] = {"exitPe": 11.5, "exitCashPerShare": 7.95}
    cfg["scenarios"][2]["valuation"] = {"exitPe": 8.0, "exitCashPerShare": 2.94}
    cases = {"base": {"equityPe": 14.95}, "bull": {"equityPe": 18.26}, "bear": {"equityPe": 10.27}}
    sample = {"count": 28, "through": 2026, "p25": 14.62, "median": 18.20, "p75": 23.84}

    for check in (
        verify_thesis.check_exit_pe_below_p25(cfg, cases=cases),
        verify_thesis.check_exit_pe_range(cfg, annual=False, cases=cases),
        verify_thesis.check_exit_pe_range(cfg, annual=True, sample=sample, cases=cases),
    ):
        assert check["status"] == "SKIP"
        assert "after-tax interest reconciliation" in check["detail"]
