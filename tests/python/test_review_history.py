"""Historical outcomes are local leads for review, never approval evidence."""

import sqlite3
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path

from scripts.agents import registry, review, worktrees
from scripts.agents.work_orders import GateItem, TaskState


def test_brief_recalls_only_relevant_observed_regressions(tmp_path):
    worktrees.git(tmp_path, "init", "-q")
    current = GateItem(
        1, "current", ["src"], "check", "", changed=["src/a.py"], worktree=str(tmp_path)
    )
    original = asdict(current)
    plain = review.brief(current)
    prior = replace(
        current,
        status="SKIPPED",
        outcome="defect",
        notes="hidden-note-marker",
        body="hidden-note-marker",
    )
    with registry.registry(tmp_path) as states:
        for i, gate in enumerate(
            [
                prior,
                replace(prior, changed=[], files=["SRC"], outcome="reverted", status="DONE"),
                replace(prior, changed=["src/b.py"]),
                replace(prior, changed=[], files=["src/a"]),
                replace(prior, outcome="clean"),
                replace(prior, outcome=""),
            ],
            1,
        ):
            states[str(i)] = TaskState(str(i), "", [replace(gate, commit=f"{i:040x}")])
        states["duplicate"] = TaskState("duplicate", "", [replace(prior, commit=f"{1:040x}")])
        states["bad"] = TaskState("bad", "", [replace(prior, commit="hidden-note-marker")])
    brief = review.brief(current)
    assert brief.startswith(plain)
    assert brief.count(f"{1:040x}") == 1 and f"{2:040x}" in brief
    assert "hidden-note-marker" not in brief and all(f"{i:040x}" not in brief for i in range(3, 7))
    assert asdict(current) == original


def test_brief_bounds_history_and_respects_corrections(tmp_path):
    worktrees.git(tmp_path, "init", "-q")
    current = GateItem(
        1, "current", ["file"], "check", "", changed=["file"], worktree=str(tmp_path)
    )
    with registry.registry(tmp_path) as states:
        for i in range(1, 6):
            prior = replace(
                current, commit=f"{i:040x}", status="DONE", outcome="defect", finished=i
            )
            states[str(i)] = TaskState(str(i), "", [prior])
    with registry.registry(tmp_path) as states:
        states["5"].gate(1).outcome = "clean"
    brief = review.brief(current)
    assert all(f"{i:040x}" in brief for i in (2, 3, 4))
    assert all(f"{i:040x}" not in brief for i in (1, 5))


def test_no_registry_created_for_empty_history(tmp_path):
    worktrees.git(tmp_path, "init", "-q")
    gate = GateItem(1, "current", ["file"], "check", "", worktree=str(tmp_path), digest="digest")
    brief = review.brief(gate)
    assert "digest" in brief and "unavailable" not in brief
    assert not (worktrees.common(tmp_path) / "fund-agents").exists()


def test_merge_job_does_not_load_optional_context():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from scripts.agents import merge_sweep; "
            "assert 'scripts.agents.review_history' not in sys.modules; "
            "assert 'scripts.agents.registry' not in sys.modules",
        ],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )


def test_busy_registry_does_not_delay_handoff(tmp_path, monkeypatch):
    repo = tmp_path / "encoded # ?"
    repo.mkdir()
    worktrees.git(repo, "init", "-q")
    gate = GateItem(1, "current", ["file"], "check", "", worktree=str(repo), digest="digest")
    connect = sqlite3.connect
    attempts = []

    def read_only(path, **options):
        attempts.append((path, options))
        return connect(path, **options)

    with registry.database(repo) as db:
        db.execute("BEGIN EXCLUSIVE")
        monkeypatch.setattr(sqlite3, "connect", read_only)
        brief = review.brief(gate)
        assert "digest" in brief and "unavailable" in brief and str(repo) in brief
        assert "locked" not in brief
        [(uri, options)] = attempts
        assert uri.endswith("?mode=ro") and options == {"uri": True, "timeout": 0}
        db.rollback()
        assert "unavailable" not in review.brief(gate)


def test_unknown_schema_stays_untouched(tmp_path):
    worktrees.git(tmp_path, "init", "-q")
    with registry.database(tmp_path) as db:
        db.execute("PRAGMA user_version=2")
    path = worktrees.common(tmp_path) / "fund-agents" / "registry.sqlite3"
    before = path.read_bytes()
    gate = GateItem(1, "current", ["file"], "check", "", worktree=str(tmp_path))
    assert "unavailable" in review.brief(gate)
    assert path.read_bytes() == before
