"""Tests for scripts.agents.gate_guard — the worktree snapshot guard."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from scripts.agents.gate_guard import main, worktree_fingerprint


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch) -> Path:
    """A git repo with one committed tracked file."""
    monkeypatch.delenv("GATE_WAIT_SECONDS", raising=False)
    _git(tmp_path, "init")
    (tmp_path / ".git/info/exclude").write_text("calls\nresult\n")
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
    assert "wait_seconds" not in row and "run_seconds" not in row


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


@pytest.mark.parametrize("wait_args", [[], ["--wait-seconds", "10"]])
def test_waiting_gate_reports_contention_before_execution(repo: Path, wait_args) -> None:
    import fcntl
    import json
    import select
    import sys

    from scripts.agents import gate_guard

    linked = repo.parent / (repo.name + "-queued")
    _git(repo, "worktree", "add", "--detach", str(linked))
    (linked / "Makefile").write_text("_locked-test:\n\t@echo ran >> calls\n")
    command = [
        sys.executable,
        gate_guard.__file__,
        "run",
        "test",
        "--repo",
        str(linked),
        *wait_args,
    ]
    with (repo / ".git/fund-gate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with subprocess.Popen(command, stderr=subprocess.PIPE, text=True) as child:
            try:
                assert child.stderr is not None
                assert select.select([child.stderr], [], [], 10)[0], "no wait notice"
                assert "test waiting for the shared gate" in child.stderr.readline()
                assert child.poll() is None and not (linked / "calls").exists()
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
            _, err = child.communicate(timeout=15)
            assert child.returncode == 0 and "test acquired" in err
    assert (linked / "calls").read_text().splitlines() == ["ran"]
    row = json.loads((linked / gate_guard.DEFAULT_TELEMETRY_REL).read_text())
    assert row["status"] == "pass" and row["gate"] == "test"
    assert row["wait_seconds"] > 0 and row["run_seconds"] > 0
    assert not (repo / gate_guard.DEFAULT_TELEMETRY_REL).exists()


def test_uncontended_failure_times_only_the_gate(repo: Path, capsys) -> None:
    import json

    from scripts.agents.gate_guard import DEFAULT_TELEMETRY_REL

    (repo / "Makefile").write_text("_locked-verify:\n\t@exit 1\n")
    assert main(["run", "verify", "--repo", str(repo)]) != 0
    assert "waiting" not in capsys.readouterr().err
    row = json.loads((repo / DEFAULT_TELEMETRY_REL).read_text())
    assert row["status"] == "fail"
    assert row["wait_seconds"] == 0 and row["run_seconds"] > 0


def test_gate_timer_separates_contention_from_execution(repo: Path, monkeypatch, capsys) -> None:
    import fcntl
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock

    from scripts.agents import gate_guard

    (repo / "Makefile").write_text("_locked-test:\n\t@echo complete > result\n")
    clock = Mock(side_effect=[10.0, 17.5, 18.0, 20.25])
    lock = Mock(side_effect=[BlockingIOError(), None])
    monkeypatch.setattr(gate_guard, "time", SimpleNamespace(monotonic=clock))
    monkeypatch.setattr(
        gate_guard,
        "fcntl",
        SimpleNamespace(LOCK_EX=fcntl.LOCK_EX, LOCK_NB=fcntl.LOCK_NB, flock=lock),
    )
    assert main(["run", "test", "--repo", str(repo)]) == 0
    first, second = lock.call_args_list
    assert first.args[0] == second.args[0]
    assert first.args[1] == fcntl.LOCK_EX | fcntl.LOCK_NB
    assert second.args[1] == fcntl.LOCK_EX
    assert "acquired the shared gate after 7.5s" in capsys.readouterr().err
    row = json.loads((repo / gate_guard.DEFAULT_TELEMETRY_REL).read_text())
    assert row["wait_seconds"] == 7.5
    assert row["run_seconds"] == 2.25


def test_common_gate_history_survives_checkout_removal(repo):
    import json

    from scripts.agents.gate_guard import DEFAULT_TELEMETRY_REL, record_gate_telemetry

    linked = repo.parent / "temporary"
    _git(repo, "worktree", "add", "--detach", str(linked))
    shared = repo / ".git/fund-agents/gates.jsonl"
    record_gate_telemetry(repo, "private", "fail", telemetry_path=repo.parent / "private")
    assert not shared.exists()
    for _ in range(2):
        record_gate_telemetry(
            linked, "test", "pass", "private details", wait_seconds=2, run_seconds=4
        )
    local = [json.loads(line) for line in (linked / DEFAULT_TELEMETRY_REL).read_text().splitlines()]
    (linked / DEFAULT_TELEMETRY_REL).unlink()
    _git(repo, "worktree", "remove", str(linked))
    rows = [json.loads(line) for line in shared.read_text().splitlines()]
    assert len({r["id"] for r in rows}) == 2
    assert len({r["checkout"] for r in rows}) == 1
    assert rows == [{k: v for k, v in r.items() if k != "reason"} for r in local]
    assert "private" not in shared.read_text() and str(linked) not in shared.read_text()


def test_index_only_change_hidden_by_same_worktree_diff(repo: Path) -> None:
    tracked = repo / "tracked.txt"
    tracked.write_text("one")
    _git(repo, "add", "tracked.txt")
    tracked.write_text("worktree")
    before = worktree_fingerprint(repo)
    tracked.write_text("two")
    _git(repo, "add", "tracked.txt")
    tracked.write_text("worktree")
    assert worktree_fingerprint(repo) != before


def test_same_commit_on_different_branch_invalidates_snapshot(repo: Path) -> None:
    before = worktree_fingerprint(repo)
    _git(repo, "switch", "-c", "other")
    assert worktree_fingerprint(repo) != before


@pytest.mark.parametrize("old,new", [("missing", "also-missing"), ("tracked.txt", "tracked.txt/")])
def test_untracked_link_identity_does_not_follow_target(repo: Path, old, new) -> None:
    link = repo / "link"
    link.symlink_to(old)
    before = worktree_fingerprint(repo)
    link.unlink()
    link.symlink_to(new)
    assert worktree_fingerprint(repo) != before


@pytest.mark.parametrize("limit", ["0", "0.02"])
def test_bound_wait_does_not_start_make_or_record_a_run(repo, limit, monkeypatch, capsys):
    import fcntl

    from scripts.agents.gate_guard import DEFAULT_TELEMETRY_REL

    (repo / "Makefile").write_text("_locked-test:\n\t@touch calls\n")
    monkeypatch.setenv("GATE_WAIT_SECONDS", limit)
    with (repo / ".git/fund-gate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert main(["run", "test", "--repo", str(repo)]) != 0
    assert "did not run" in capsys.readouterr().err
    assert not (repo / "calls").exists()
    assert not (repo / DEFAULT_TELEMETRY_REL).exists()
    assert main(["run", "test", "--repo", str(repo)]) == 0
    assert (repo / "calls").exists()


@pytest.mark.parametrize("limit", ["-1", "nan", "inf", "wrong"])
def test_invalid_gate_wait_is_rejected(repo, monkeypatch, limit):
    monkeypatch.setenv("GATE_WAIT_SECONDS", limit)
    with pytest.raises(SystemExit, match="2"):
        main(["run", "verify", "--repo", str(repo)])


def test_queued_fixer_does_not_apply_to_another_patch(repo):
    import fcntl
    import select
    import sys

    from scripts.agents import gate_guard

    linked = repo.parent / "other-checkout"
    _git(repo, "worktree", "add", "--detach", str(linked))
    (linked / "Makefile").write_text(
        "_gate-fix:\n\t@echo fixed > tracked.txt\n_locked-precommit-fix:\n\t@touch calls\n"
    )
    command = [
        sys.executable,
        "-m",
        "scripts.agents.gate_guard",
        "run",
        "precommit-fix",
        "--repo",
        str(linked),
    ]
    with (repo / ".git/fund-gate.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with subprocess.Popen(command, stderr=subprocess.PIPE, text=True) as child:
            try:
                assert child.stderr and select.select([child.stderr], [], [], 10)[0]
                assert "waiting" in child.stderr.readline()
                (linked / "tracked.txt").write_text("new patch")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
            _, err = child.communicate(timeout=10)
    assert child.returncode and "changed while waiting" in err
    assert (linked / "tracked.txt").read_text() == "new patch"
    assert not (linked / "calls").exists()
    assert not (linked / gate_guard.DEFAULT_TELEMETRY_REL).exists()


@pytest.mark.parametrize("target", ["verify", "test", "precommit", "precommit-fix"])
def test_edits_during_verification_invalidate_success(repo, target, capsys):
    import json

    from scripts.agents.gate_guard import DEFAULT_TELEMETRY_REL

    (repo / "Makefile").write_text(
        f"_gate-fix:\n\t@true\n_locked-{target}:\n\t@echo concurrent > tracked.txt\n"
    )
    assert main(["run", target, "--repo", str(repo)]) != 0
    assert "changed during verification" in capsys.readouterr().err
    row = json.loads((repo / DEFAULT_TELEMETRY_REL).read_text())
    assert row["status"] == "fail"
    if target == "precommit-fix":
        assert "Failed" in (repo / "scratch/agent-review.html").read_text()


@pytest.mark.parametrize("fix", ["echo fixed > tracked.txt", "false"])
def test_fixer_may_edit_but_failure_stops_before_tests(repo, fix):
    (repo / "Makefile").write_text(
        f"_gate-fix:\n\t@{fix}\n_locked-precommit-fix:\n\t@grep fixed tracked.txt > result\n"
    )
    code = main(["run", "precommit-fix", "--repo", str(repo)])
    assert (code == 0) == (fix != "false")
    assert (repo / "result").exists() == (fix != "false")
    html = (repo / "scratch/agent-review.html").read_text()
    assert ("Passed" if code == 0 else "Failed") in html


def test_staging_during_fixes_aborts_before_verification(repo, capsys):
    (repo / "Makefile").write_text(
        "_gate-fix:\n\t@echo edit > tracked.txt && git add tracked.txt\n"
        "_locked-precommit-fix:\n\t@touch calls\n"
    )
    assert main(["run", "precommit-fix", "--repo", str(repo)]) != 0
    assert "index changed during fixes" in capsys.readouterr().err
    assert not (repo / "calls").exists()
