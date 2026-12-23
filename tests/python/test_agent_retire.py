"""Reconcile a real linked checkout with a squash on the tracking branch."""

from dataclasses import replace
from pathlib import Path

import pytest

from scripts.agents import retire
from scripts.agents import task_harness as harness
from scripts.agents import worktrees as wt
from scripts.agents.review import patch_digest
from scripts.agents.work_orders import GateItem, TaskState


@pytest.fixture
def merged(tmp_path):
    repo = tmp_path / "main"
    repo.mkdir()
    worker = tmp_path / "worker"
    wt.git(repo, "init", "-q", "-b", "main")
    wt.git(repo, "config", "user.name", "Fixture")
    wt.git(repo, "config", "user.email", "fixture@example.invalid")
    (repo / "source").write_text("before")
    wt.git(repo, "add", "source")
    wt.git(repo, "commit", "-qm", "base")
    base = wt.ref(repo, "HEAD")
    wt.git(repo, "worktree", "add", "-b", "agent/test", str(worker))
    (worker / "source").write_text("after")
    g = GateItem(
        1,
        "test",
        ["source"],
        "test -f source",
        "",
        status="REVIEW",
        branch="agent/test",
        worktree=str(worker),
        base=base,
        token="sample",
        evidence="check passed",
        submitted=100,
        changed=["source"],
        risk=3,
    )
    patch = wt.snapshot(g)
    g.digest = patch_digest(patch)
    with harness.registry(repo) as states:
        states["sample"] = TaskState("sample", "", [g])
    wt.patch_path(repo, g).write_bytes(patch)
    wt.git(repo, "apply", "--index", patch=patch)
    wt.git(repo, "commit", "-qm", "squashed")
    commit = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    return repo, g, commit


def test_preview_and_release_preserve_evidence(merged, monkeypatch, capsys):
    repo, g, commit = merged
    monkeypatch.chdir(repo)
    args = ["sample", commit]
    assert retire.main(args) == 0
    assert "preview" in capsys.readouterr().out
    with harness.registry(repo) as states:
        assert states["sample"].gates == [g]
        assert harness.blocker(states, replace(g, status="PENDING"), set())
    assert retire.main([*args, "--apply"]) == 0
    with harness.registry(repo) as states:
        after = states["sample"].gate(1)
        assert after.status == "SKIPPED" and commit in after.notes
        assert after.commit == commit
        assert replace(after, status="REVIEW", notes="", commit="") == g
        assert not harness.blocker(states, replace(g, status="PENDING"), set())
    assert wt.snapshot(g) == wt.patch_path(repo, g).read_bytes()


@pytest.mark.parametrize(
    "case",
    [
        "staged",
        "edit",
        "archive",
        "revert",
        "local",
        "other",
        "session",
        "active",
        "abbreviated",
        "extra",
        "wrong-base",
    ],
)
def test_preserve_on_mismatch(merged, monkeypatch, case, capsys):
    repo, g, commit = merged
    monkeypatch.chdir(repo)
    worker = Path(g.worktree)
    if case == "staged":
        wt.git(worker, "add", "source")
    elif case == "edit":
        (worker / "source").write_text("another fix")
    elif case == "archive":
        wt.patch_path(repo, g).write_bytes(b"wrong")
    elif case == "revert":
        wt.git(repo, "revert", "--no-edit", commit)
        wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    elif case == "local":
        wt.git(repo, "update-ref", "refs/remotes/origin/main", g.base)
    elif case == "other":
        with harness.registry(repo) as states:
            states["sample"].gates.append(replace(g, number=2, depends=[1]))
    elif case == "session":
        g.session = "offline"
    elif case == "active":
        g.status = "IN_PROGRESS"
    elif case == "abbreviated":
        commit = commit[:9]
    elif case == "extra":
        (repo / "extra").write_text("unrelated")
        wt.git(repo, "add", "extra")
        wt.git(repo, "commit", "--amend", "--no-edit")
        commit = wt.ref(repo, "HEAD")
        wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    else:
        g.base = commit
    with harness.registry(repo) as states:
        states["sample"].gates[0] = g
    assert retire.main(["sample", commit, "--apply"]) == 1
    assert capsys.readouterr().err
    with harness.registry(repo) as states:
        assert states["sample"].gate(1) == g


@pytest.mark.parametrize("change", ["registry", "branch"])
def test_recheck_after_slow_snapshot(merged, monkeypatch, change):
    repo, gate, commit = merged
    snapshot = wt.snapshot

    def concurrent_update(item):
        patch = snapshot(item)
        if change == "registry":
            with harness.registry(repo) as states:
                states["sample"].gate(1).notes = "newer evidence"
        else:
            wt.git(repo, "commit", "--allow-empty", "-qm", "another change")
            wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        return patch

    monkeypatch.setattr(wt, "snapshot", concurrent_update)
    with pytest.raises(ValueError, match="changed during verification"):
        retire.retire(repo, "sample", commit, True)
    with harness.registry(repo) as states:
        current = states["sample"].gate(1)
        assert current == (replace(gate, notes="newer evidence") if change == "registry" else gate)


@pytest.mark.parametrize("change", ["worker", "index", "patch"])
def test_late_change(merged, monkeypatch, change):
    repo, gate, commit = merged
    verify = retire.verify

    def interrupted(*args):
        verified = verify(*args)
        worker = Path(gate.worktree)
        if change == "worker":
            (worker / "source").write_text("late edit")
        elif change == "index":
            wt.git(worker, "add", "source")
        else:
            wt.patch_path(repo, gate).write_bytes(b"other")
        return verified

    monkeypatch.setattr(retire, "verify", interrupted)
    with pytest.raises(ValueError):
        retire.retire(repo, "sample", commit, True)
    with harness.registry(repo) as states:
        assert states["sample"].gate(1) == gate


@pytest.fixture
def grouped(merged):
    repo, first, _ = merged
    worker = repo.parent / "other"
    wt.git(repo, "worktree", "add", "-b", "agent/docs", str(worker), first.base)
    (worker / "docs").mkdir()
    (worker / "docs" / "note.txt").write_text("note")
    second = replace(
        first,
        files=["docs"],
        changed=["docs/note.txt"],
        token="docs",
        branch="agent/docs",
        worktree=str(worker),
    )
    patch = wt.snapshot(second)
    second.digest = patch_digest(patch)
    wt.patch_path(repo, second).write_bytes(patch)
    with harness.registry(repo) as states:
        states["docs"] = TaskState("docs", "", [second])
    wt.git(repo, "apply", "--index", patch=patch)
    wt.git(repo, "commit", "--amend", "--no-edit")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo, first, second, wt.ref(repo, "HEAD")


def test_grouped_squash_requires_complete_set(grouped, monkeypatch, capsys):
    repo, first, second, commit = grouped
    monkeypatch.chdir(repo)
    args = ["sample", commit, "--also", "docs"]
    assert retire.main(["sample", commit, "--apply"]) == 1
    assert retire.main(args) == 0
    assert "sample,docs" in capsys.readouterr().out
    with harness.registry(repo) as states:
        assert states["sample"].gate(1) == first
        assert states["docs"].gate(1) == second
    assert retire.main([*args, "--apply"]) == 0
    with harness.registry(repo) as states:
        for key, gate in (("sample", first), ("docs", second)):
            after = states[key].gate(1)
            assert after.status == "SKIPPED" and after.commit == commit
            assert replace(after, status="REVIEW", notes="", commit="") == gate
            assert wt.snapshot(gate) == wt.patch_path(repo, gate).read_bytes()


@pytest.mark.parametrize("case", ["extra", "overlap", "duplicate", "late"])
def test_grouped_squash_is_atomic(grouped, case, monkeypatch):
    repo, first, second, commit = grouped
    monkeypatch.chdir(repo)
    args = ["--also", "docs"]
    if case == "extra":
        (repo / "docs-other").write_text("unclaimed")
        wt.git(repo, "add", "docs-other")
        wt.git(repo, "commit", "--amend", "--no-edit")
        wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        commit = wt.ref(repo, "HEAD")
    elif case == "overlap":
        second.files.append("SOURCE")
        with harness.registry(repo) as states:
            states["docs"].gates[0] = second
    elif case == "duplicate":
        args.extend(["--also", "sample"])
    else:
        original = retire.check_worker
        calls = []

        def edit_during_recheck(root, gate, patch):
            calls.append(gate.token)
            if calls == ["sample", "docs", "sample"]:
                (Path(second.worktree) / "docs/note.txt").write_text("newer")
            original(root, gate, patch)

        monkeypatch.setattr(retire, "check_worker", edit_during_recheck)
    assert retire.main(["sample", commit, *args, "--apply"]) == 1
    with harness.registry(repo) as states:
        assert states["sample"].gate(1) == first
        assert states["docs"].gate(1) == second
