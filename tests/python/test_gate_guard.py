"""Tests for scripts.agents.gate_guard — the worktree snapshot guard."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts.agents.gate_guard import main, worktree_fingerprint


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """A git repo with one committed tracked file."""
    _git(tmp_path, "init")
    (tmp_path / "tracked.txt").write_text("v1\n")
    _git(tmp_path, "add", "tracked.txt")
    _git(
        tmp_path,
        "-c",
        "user.email=test@example.com",
        "-c",
        "user.name=Test",
        "commit",
        "-m",
        "init",
    )
    return tmp_path


def test_fingerprint_stable_when_unchanged(repo: Path) -> None:
    assert worktree_fingerprint(repo) == worktree_fingerprint(repo)


def test_fingerprint_changes_on_tracked_edit(repo: Path) -> None:
    before = worktree_fingerprint(repo)
    (repo / "tracked.txt").write_text("v2\n")
    assert worktree_fingerprint(repo) != before


def test_fingerprint_changes_on_staged_edit(repo: Path) -> None:
    before = worktree_fingerprint(repo)
    (repo / "tracked.txt").write_text("v2\n")
    _git(repo, "add", "tracked.txt")
    assert worktree_fingerprint(repo) != before


def test_fingerprint_changes_on_new_untracked_file(repo: Path) -> None:
    before = worktree_fingerprint(repo)
    (repo / "new.py").write_text("x = 1\n")
    assert worktree_fingerprint(repo) != before


def test_fingerprint_changes_on_untracked_content_edit(repo: Path) -> None:
    (repo / "new.py").write_text("x = 1\n")
    before = worktree_fingerprint(repo)
    (repo / "new.py").write_text("x = 2\n")
    assert worktree_fingerprint(repo) != before


def test_fingerprint_ignores_excluded_files(repo: Path) -> None:
    (repo / ".gitignore").write_text("ignored/\n")
    before = worktree_fingerprint(repo)
    (repo / "ignored").mkdir()
    (repo / "ignored" / "junk.txt").write_text("junk\n")
    assert worktree_fingerprint(repo) == before


def test_main_snapshot_prints_fingerprint(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["snapshot", "--repo", str(repo)]) == 0
    assert capsys.readouterr().out.strip() == worktree_fingerprint(repo)


def test_main_check_unchanged_exits_1(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    snap = worktree_fingerprint(repo)
    assert main(["check", snap, "--repo", str(repo)]) == 1
    assert "edit something before rerunning the gate" in capsys.readouterr().err


def test_main_check_changed_exits_0(repo: Path) -> None:
    snap = worktree_fingerprint(repo)
    (repo / "tracked.txt").write_text("v2\n")
    assert main(["check", snap, "--repo", str(repo)]) == 0


def test_main_errors_outside_git_repo(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["snapshot", "--repo", str(tmp_path)])


def test_main_record_appends_telemetry_jsonl(repo: Path, tmp_path: Path) -> None:
    import json

    out_file = tmp_path / "telemetry.jsonl"
    rc = main(
        [
            "record",
            "--repo",
            str(repo),
            "--gate",
            "precommit-fix",
            "--status",
            "fail",
            "--reason",
            "eslint",
            "--out",
            str(out_file),
        ]
    )
    assert rc == 0
    lines = out_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    row = json.loads(lines[0])
    assert row["gate"] == "precommit-fix"
    assert row["status"] == "fail"
    assert row["reason"] == "eslint"
    assert row["head"]


def test_clean_revisions_have_distinct_fingerprints(repo: Path) -> None:
    before = worktree_fingerprint(repo)
    (repo / "tracked.txt").write_text("new\n")
    _git(repo, "-c", "user.email=test@example.com", "-c", "user.name=Test", "commit", "-am", "next")
    assert worktree_fingerprint(repo) != before


def test_gate_lock_shared_by_linked_worktrees(repo: Path) -> None:
    import fcntl

    linked = repo.parent / (repo.name + "-linked")
    _git(repo, "worktree", "add", "--detach", str(linked))
    (linked / "Makefile").write_text("_locked-verify:\n\t@echo complete > result\n")
    with (repo / ".git/fund-gate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError), (repo / ".git/fund-gate.lock").open("a") as other:
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert main(["run", "verify", "--repo", str(linked)]) == 0
    assert (linked / "result").read_text().strip() == "complete"
    assert not (linked / "fund-gate.lock").exists()
