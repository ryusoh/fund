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
    prefix = "header\none\ntwo\nthree\nfour\n"
    (repo / "source").write_text(prefix + "before")
    wt.git(repo, "add", "source")
    wt.git(repo, "commit", "-qm", "base")
    base = wt.ref(repo, "HEAD")
    wt.git(repo, "worktree", "add", "-b", "agent/test", str(worker))
    (worker / "source").write_text(prefix + "after")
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


@pytest.fixture
def mixed(grouped, monkeypatch):
    repo, first, second, _ = grouped
    monkeypatch.chdir(repo)
    (repo / "coordinator").write_bytes(b"\x00integrated")
    wt.git(repo, "add", "coordinator")
    wt.git(repo, "commit", "--amend", "-qm", "integration")
    head = wt.ref(repo, "HEAD")
    wt.git(repo, "remote", "add", "origin", str(repo))
    wt.git(repo, "update-ref", "refs/pull/17/head", head)
    wt.git(repo, "commit", "--amend", "-qm", "integration (#17)")
    commit = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    return repo, first, second, head, commit


def test_mixed_requires_full_remote_delta_and_every_worker(mixed):
    repo, first, second, head, commit = mixed
    both = ["sample", commit, "--also", "docs"]
    assert retire.main([*both, "--apply"]) == 1
    assert retire.main(["sample", commit, "--pr", "17", "--apply"]) == 1
    args = [*both, "--pr", "17"]
    assert retire.main(args) == 0
    with harness.registry(repo) as states:
        assert states["sample"].gate(1) == first
        assert states["docs"].gate(1) == second
        later = replace(first, base=commit, files=["coordinator"], status="IN_PROGRESS")
        states["later"] = TaskState("later", "", [later])
    assert retire.main([*args, "--apply"]) == 0
    with harness.registry(repo) as states:
        assert states["later"].gate(1) == later
        for key in ("sample", "docs"):
            after = states[key].gate(1)
            assert after.status == "SKIPPED" and after.commit == commit
            assert head in after.notes and not after.approval


@pytest.mark.parametrize("case", ["wrong-number", "same", "missing", "binary", "worker", "late"])
def test_mixed_preserves_reservations_on_mismatch(mixed, monkeypatch, case):
    repo, first, second, head, commit = mixed
    if case == "wrong-number":
        wt.git(repo, "update-ref", "refs/pull/18/head", head)
    elif case == "same":
        wt.git(repo, "update-ref", "refs/pull/17/head", commit)
    elif case == "missing":
        wt.git(repo, "update-ref", "-d", "refs/pull/17/head")
    elif case == "binary":
        (repo / "coordinator").write_bytes(b"\x00edited")
        wt.git(repo, "commit", "-qam", "changed (#17)", "--amend")
        commit = wt.ref(repo, "HEAD")
        wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    elif case == "worker":
        (Path(first.worktree) / "source").write_text("late edit")
    else:
        original = retire.verify

        def concurrent(*args):
            result = original(*args)
            with harness.registry(repo) as states:
                gate = replace(first, files=["coordinator"])
                states["other"] = TaskState("other", "", [gate])
            return result

        monkeypatch.setattr(retire, "verify", concurrent)
    number = "18" if case == "wrong-number" else "17"
    assert retire.main(["sample", commit, "--also", "docs", "--pr", number, "--apply"]) == 1
    with harness.registry(repo) as states:
        assert states["sample"].gate(1) == first
        assert states["docs"].gate(1) == second


@pytest.mark.parametrize(
    "case",
    ["shift", "wrong-content", "preexisting", "missing-evidence", "merge-disagrees", "later"],
)
def test_shifted_handoff_needs_exact_replay_on_squash_parent(merged, case, monkeypatch):
    repo, gate, head = merged
    wt.git(repo, "remote", "add", "origin", str(repo))
    wt.git(repo, "update-ref", "refs/pull/17/head", head)
    wt.git(repo, "switch", "-qc", "updated", gate.base)
    path = repo / "source"
    original = path.read_text()
    revised = original.replace("before", "after")
    path.write_text("new header\n" + (revised if case == "preexisting" else original))
    wt.git(repo, "commit", "-qam", "concurrent change")
    path.write_text("new header\n" + revised + ("!" if case == "wrong-content" else ""))
    wt.git(repo, "commit", "--allow-empty", "-qam", "squash (#17)")
    commit = wt.ref(repo, "HEAD")
    wt.git(repo, "branch", "-f", "main", commit)
    wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    if case == "merge-disagrees":
        original_git = wt.git

        def different_merge(root, command, *args, **kwargs):
            if command == "merge-tree":
                return b"unexpected tree"
            return original_git(root, command, *args, **kwargs)

        monkeypatch.setattr(wt, "git", different_merge)
    elif case == "later":
        path.write_text("another edit")
        wt.git(repo, "commit", "-qam", "later change")
        wt.git(repo, "branch", "-f", "main", "HEAD")
        wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    elif case == "missing-evidence":
        with harness.registry(repo) as states:
            states["sample"].gate(1).evidence = ""
    with pytest.raises(ValueError):
        retire.retire(repo, "sample", commit, True)
    if case != "shift":
        with pytest.raises(ValueError):
            retire.retire(repo, "sample", commit, True, pr=17)
        assert retire.snapshot(repo)["sample"].gate(1).status == "REVIEW"
        return
    (repo / "unrelated").write_text("staged")
    wt.git(repo, "add", "unrelated")
    index = wt.git(repo, "write-tree")
    retire.retire(repo, "sample", commit, False, pr=17)
    assert retire.snapshot(repo)["sample"].gate(1) == gate
    retire.retire(repo, "sample", commit, True, pr=17)
    assert wt.git(repo, "write-tree") == index
    result = retire.snapshot(repo)["sample"].gate(1)
    assert result.status == "SKIPPED" and result.commit == commit and head in result.notes


@pytest.fixture
def direct(merged, monkeypatch):
    repo, old, _ = merged
    monkeypatch.chdir(repo)
    worker = Path(old.worktree)
    wt.patch_path(repo, old).unlink()
    wt.git(worker, "commit", "-qam", "worker")
    head = wt.ref(worker, "HEAD")
    wt.git(repo, "remote", "add", "origin", str(repo))
    wt.git(repo, "update-ref", "refs/pull/17/head", head)
    wt.git(repo, "commit", "--amend", "-qm", "worker (#17)")
    sha = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", sha)
    g = replace(
        old,
        status="IN_PROGRESS",
        expires=1,
        submitted=0,
        digest="",
        changed=[],
        evidence="",
        risk=-1,
    )
    with harness.registry(repo) as states:
        states["sample"].gates = [g]
    return repo, g, ["sample", sha, "--expired-worker", "--pr", "17"]


def test_expired_worker_release_is_explicit_and_preserves_checkout(direct):
    repo, gate, args = direct
    assert retire.main(args[:-2]) == 1
    assert retire.main([*args, "--also", "another"]) == 1
    assert retire.main(args) == 0
    assert retire.snapshot(repo)["sample"].gate(1) == gate
    assert retire.main([*args, "--apply"]) == 0
    saved = retire.snapshot(repo)["sample"].gate(1)
    assert saved.status == "SKIPPED" and saved.commit == args[1] and "PR #17" in saved.notes
    assert replace(saved, status=gate.status, commit="", notes="") == gate
    assert wt.ref(wt.ensure_worker(saved), "HEAD") == wt.ref(repo, "refs/pull/17/head")


@pytest.mark.parametrize(
    "case",
    [
        "renewed",
        "dirty",
        "staged",
        "untracked",
        "moved",
        "patch",
        "pending",
        "outside",
        "drift",
        "race",
        "main",
    ],
)
def test_expired_worker_preserved_on_mismatch(direct, case, monkeypatch):
    repo, g, args = direct
    tree = Path(g.worktree)
    if case == "renewed":
        g.expires = 10**11
    elif case == "pending":
        g.pending_check = "check"
    elif case == "patch":
        wt.patch_path(repo, g).write_bytes(b"pending")
    elif case == "outside":
        g.files = ["other"]
    elif case == "moved":
        wt.git(tree, "commit", "--amend", "-qm", "replacement")
    elif case in ("dirty", "staged", "untracked"):
        (tree / ("new" if case == "untracked" else "source")).write_text("changed")
        if case == "staged":
            wt.git(tree, "add", "source")
    elif case == "drift":
        wt.git(repo, "revert", "--no-edit", "HEAD")
        wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    else:
        original = retire.integration_head

        def interleave(*params):
            result = original(*params)
            if case == "race":
                with harness.registry(repo) as states:
                    states["sample"].gate(1).owner = "other"
            else:
                wt.git(repo, "commit", "--allow-empty", "-qm", "advance")
                wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
            return result

        monkeypatch.setattr(retire, "integration_head", interleave)
    with harness.registry(repo) as states:
        states["sample"].gates = [g]
    assert retire.main([*args, "--apply"]) == 1
    assert retire.snapshot(repo)["sample"].gate(1) == (
        replace(g, owner="other") if case == "race" else g
    )


def test_owner_retires_direct_delivery_without_requeue(direct, monkeypatch):
    repo, gate, args = direct
    args[2] = "--own-worker"
    gate.expires = 10**11
    with harness.registry(repo) as states:
        states["sample"].gates = [gate]
    assert retire.main([*args, "--apply"]) == 1
    monkeypatch.chdir(gate.worktree)
    assert retire.main(args) == 0
    assert retire.snapshot(repo)["sample"].gate(1) == gate
    from scripts.agents.registry import events

    before = events(repo)
    assert retire.main([*args, "--apply"]) == 0
    [event] = events(repo)[len(before) :]
    assert (event["previous"], event["status"]) == ("IN_PROGRESS", "SKIPPED")
    assert not event["approved"] and not event["reviewed"]
    saved = retire.snapshot(repo)["sample"].gate(1)
    assert saved.status == "SKIPPED" and saved.commit == args[1]
    assert replace(saved, status=gate.status, commit="", notes="") == gate
    assert retire.main([*args, "--apply"]) == 1


def test_owner_release_rechecks_lease_before_writing(direct, monkeypatch):
    repo, gate, args = direct
    args[2] = "--own-worker"
    monkeypatch.chdir(gate.worktree)
    assert retire.main(args) == 1
    gate.expires = 10**11
    with harness.registry(repo) as states:
        states["sample"].gates = [gate]
    original = retire.clean_direct

    def expire(*params):
        original(*params)
        monkeypatch.setattr(retire.time, "time", lambda: gate.expires)

    monkeypatch.setattr(retire, "clean_direct", expire)
    assert retire.main([*args, "--apply"]) == 1
    assert retire.snapshot(repo)["sample"].gate(1) == gate


def historical_args(repo, commit):
    with harness.registry(repo) as states:
        for name in ("sample", "docs"):
            states[name].gate(1).expires = 1
    return ["sample", commit, "--also", "docs", "--pr", "17", "--historical", "--apply"]


def test_historical_release_preserves_later_edits_and_workers(mixed):
    repo, first, second, _, commit = mixed
    args = historical_args(repo, commit)
    (repo / "source").write_text("later")
    wt.git(repo, "commit", "-qam", "later edits")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    assert retire.main([arg for arg in args if arg != "--historical"]) == 1
    assert retire.main(args) == 0
    assert (repo / "source").read_text() == "later"
    with harness.registry(repo) as states:
        for name, gate in (("sample", first), ("docs", second)):
            after = states[name].gate(1)
            assert after.status == "SKIPPED" and after.commit == commit and not after.approval
            assert wt.snapshot(gate) == wt.patch_path(repo, gate).read_bytes()


@pytest.mark.parametrize("case", ["delivered", "missing", "moved", "different"])
def test_historical_stack_requires_pinned_delivered_parent(mixed, case):
    repo, first, _, head, commit = mixed
    tree = wt.ref(repo, head) if case == "missing" else first.base
    parent = (
        wt.git(repo, "commit-tree", tree + "^{tree}", "-p", first.base, "-m", "stack")
        .decode()
        .strip()
    )
    source = (
        wt.git(repo, "commit-tree", head + "^{tree}", "-p", parent, "-m", "pr").decode().strip()
    )
    wt.git(repo, "update-ref", "refs/pull/17/head", source)
    wt.git(repo, "branch", "stack", first.base if case == "moved" else parent)
    wt.git(repo, "update-ref", "refs/heads/agent/test", parent)
    with harness.registry(repo) as states:
        states["sample"].base_branch = "stack"
        states["sample"].gate(1).base = parent
    if case == "different":
        (repo / "coordinator").write_text("different")
        wt.git(repo, "commit", "--amend", "-qam", "other (#17)")
        commit = wt.ref(repo, "HEAD")
        wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    args = historical_args(repo, commit)
    assert retire.main(args) == (0 if case == "delivered" else 1)
    with harness.registry(repo) as states:
        assert states["docs"].gate(1).status == ("SKIPPED" if case == "delivered" else "REVIEW")


@pytest.mark.parametrize("case", ["no-pr", "live", "pending", "edited", "advanced"])
def test_historical_rejects_uncertain_handoffs(mixed, case):
    repo, first, _, head, commit = mixed
    args = historical_args(repo, commit)
    if case == "no-pr":
        del args[4:6]
    elif case == "edited":
        (Path(first.worktree) / "source").write_text("unsaved")
    elif case == "advanced":
        wt.git(repo, "update-ref", "refs/heads/agent/test", head)
    else:
        with harness.registry(repo) as states:
            gate = states["sample"].gate(1)
            if case == "live":
                gate.expires = 10**12
            else:
                gate.pending_check = "running"
    assert retire.main(args) == 1
    with harness.registry(repo) as states:
        assert states["sample"].gate(1).status == states["docs"].gate(1).status == "REVIEW"
