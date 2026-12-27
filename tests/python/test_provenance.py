"""Tests for Artifact & Local Session Provenance CLI (scripts.analysis.provenance)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analysis import provenance


def test_live_repo_provenance_and_privacy_gate() -> None:
    """Every git-tracked analysis JSON and evidence JSONL must pass provenance & privacy checks."""
    assert provenance.validate_analysis_provenance() == []


def test_validate_artifact_path_and_thesis_commit(tmp_path: Path) -> None:
    doc = tmp_path / "docs" / "research" / "tickers" / "anet.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# ANET\n", encoding="utf-8")

    assert (
        provenance.validate_artifact_path("docs/research/tickers/anet.md", repo_root=tmp_path)
        is None
    )
    assert provenance.validate_artifact_path("docs/missing.md", repo_root=tmp_path) is not None
    assert (
        provenance.validate_artifact_path("data/analysis/ANET.json", repo_root=tmp_path) is not None
    )
    assert provenance.validate_artifact_path("docs/../secret.md", repo_root=tmp_path) is not None
    assert provenance.validate_artifact_path("/etc/passwd", repo_root=tmp_path) is not None
    assert provenance.validate_artifact_path("", repo_root=tmp_path) is not None

    assert provenance.validate_thesis_commit("2f2403d2") is None
    assert provenance.validate_thesis_commit("2f2403d228473bf9c9f0cefde414809da7c0eb5d") is None
    assert provenance.validate_thesis_commit("short") is not None
    assert provenance.validate_thesis_commit("2F2403D2") is not None
    assert provenance.validate_thesis_commit("gap-audit-2026-12-01") is not None


def test_scan_forbidden_keys_and_validation_catches_leaks(tmp_path: Path) -> None:
    doc = tmp_path / "docs" / "thesis" / "ANET.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# ANET\n", encoding="utf-8")

    analysis_dir = tmp_path / "data" / "analysis"
    analysis_dir.mkdir(parents=True)
    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "decision_journal": [
                    {
                        "date": "2026-12-08",
                        "action": "HOLD",
                        "artifact_path": "docs/thesis/ANET.md",
                        "thesis_commit": "e0d72a2f",
                        "session_id": "secret-uuid",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "valuation/evidence").mkdir(parents=True)
    (tmp_path / "valuation/evidence/ANET.jsonl").write_text(
        json.dumps({"date": "2026-12-08", "artifact_path": "docs/missing.md"}) + "\n",
        encoding="utf-8",
    )

    errors = provenance.validate_analysis_provenance(analysis_dir=analysis_dir, repo_root=tmp_path)
    assert any("session_id" in e for e in errors)
    assert any("ANET.jsonl" in e and "does not exist" in e for e in errors)


def test_record_session_upsert_and_cli_roundtrip(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    doc = tmp_path / "docs" / "research" / "tickers" / "anet.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# ANET\n", encoding="utf-8")

    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "decision_journal": [
                    {
                        "date": "2026-11-04",
                        "action": "HOLD",
                        "artifact_path": "docs/research/tickers/anet.md",
                        "thesis_commit": "2f2403d2",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    session_idx = tmp_path / ".agents" / "state" / "session_index.json"

    entry1 = provenance.record_session_entry(
        session_idx,
        ticker="anet",
        date_str="2026-11-04",
        agent_provider="antigravity",
        session_id="conv-123",
        artifact_path="docs/research/tickers/anet.md",
    )
    assert entry1["ticker"] == "ANET"
    assert entry1["resume_hint"] == "conversation://conv-123"

    # Upsert same key does not duplicate
    provenance.record_session_entry(
        session_idx,
        ticker="ANET",
        date_str="2026-11-04",
        agent_provider="antigravity",
        session_id="conv-123",
        artifact_path="docs/research/tickers/anet.md",
    )
    assert len(provenance.load_session_index(session_idx)) == 1

    rc_verify = provenance.main(
        ["verify", "--data-dir", str(analysis_dir), "--repo-root", str(tmp_path)]
    )
    assert rc_verify == 0
    assert "Provenance verification passed" in capsys.readouterr().out

    rc_show = provenance.main(
        [
            "show",
            "--ticker",
            "ANET",
            "--data-dir",
            str(analysis_dir),
            "--session-index",
            str(session_idx),
        ]
    )
    assert rc_show == 0
    out_show = capsys.readouterr().out
    assert "docs/research/tickers/anet.md (2f2403d2)" in out_show
    assert "antigravity:conv-123" in out_show

    # Default show without subcommand works too
    rc_default = provenance.main(
        ["--json", "--data-dir", str(analysis_dir), "--session-index", str(session_idx)]
    )
    assert rc_default == 0
    parsed = json.loads(capsys.readouterr().out)
    assert len(parsed) == 1
    assert parsed[0]["thesisCommit"] == "2f2403d2"
