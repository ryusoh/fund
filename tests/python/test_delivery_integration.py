"""Follow grouped handoffs through release and subsequent Git history."""

import pytest

from scripts.agents import delivery, registry, retire
from scripts.agents import worktrees as wt
from tests.python import test_agent_retire as fixtures

merged = fixtures.merged
grouped = fixtures.grouped


def test_unclaimed_gitlink_blocks_release_even_if_git_hides_submodules(grouped):
    repo, first, second, _ = grouped
    wt.git(repo, "config", "diff.ignoreSubmodules", "all")
    wt.git(repo, "update-index", "--add", "--cacheinfo", f"160000,{first.base},lib")
    wt.git(repo, "commit", "--amend", "--no-edit")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    commit = wt.ref(repo, "HEAD")
    assert wt.git(repo, "ls-tree", commit, "lib").startswith(b"160000 commit ")

    with pytest.raises(ValueError, match="Unclaimed change in squash: lib"):
        retire.retire(repo, "sample", commit, True, ("docs",))
    states = registry.snapshot(repo)
    assert states["sample"].gate(1) == first
    assert states["docs"].gate(1) == second


def test_only_the_reversed_handoff_is_flagged_after_group_release(grouped):
    repo, _, _, commit = grouped
    retire.retire(repo, "sample", commit, True, ("docs",))
    wt.git(repo, "rm", "docs/note.txt")
    wt.git(repo, "commit", "-qm", "undo docs only")
    undo = wt.ref(repo, "HEAD")
    report = delivery.measure(repo, registry.snapshot(repo))
    assert report["distinct_commits"] == report["distinct_reversals"] == 1
    assert report["accepted"] == 0
    rows = report["assignments"]
    assert {r["task"]: r["reversal"] for r in rows} == {"sample": None, "docs": undo}
    assert all(r["commit"] == commit and r["status"] == "SKIPPED" for r in rows)


@pytest.fixture
def shifted(tmp_path):
    from scripts.agents.work_orders import GateItem, TaskState
    from tests.python import test_agent_delivery as history

    repo = tmp_path
    wt.git(repo, "init", "-q", "-b", "main")
    wt.git(repo, "config", "user.name", "Fixture")
    wt.git(repo, "config", "user.email", "fixture@example.invalid")
    before = "one\ntwo\nthree\nfour\nfive\nold\n"
    after = before.replace("old", "new")
    base = history.commit(repo, before)
    wt.git(repo, "switch", "-qc", "agent/worker")
    head = history.commit(repo, after)
    patch = wt.git(repo, "diff", *wt.DIFF, base, head)
    wt.git(repo, "switch", "-q", "main")
    history.commit(repo, "prefix\n" + before)
    sha = history.commit(repo, "prefix\n" + after, extra=True)
    gate = GateItem(
        1,
        "shifted",
        ["file"],
        "check",
        "",
        status="SKIPPED",
        token="sample",
        base=base,
        commit=sha,
        changed=["file"],
        submitted=1,
        digest=delivery.patch_digest(patch),
    )
    with registry.registry(repo) as states:
        states["job"] = TaskState("job", "", [gate])
    wt.patch_path(repo, gate).write_bytes(patch)
    return repo, gate


def test_shifted_delivery_supports_outcome_and_later_reversal(shifted):
    from scripts.agents import task_harness

    repo, gate = shifted
    wt.git(repo, "revert", "--no-edit", gate.commit)
    (repo / "pending").write_text("staged")
    wt.git(repo, "add", "pending")
    index = wt.git(repo, "write-tree")
    row = delivery.measure(repo, registry.snapshot(repo))["assignments"][0]
    assert row["match"] == "exact" and row["commit"] == gate.commit
    assert row["reversal"] == wt.ref(repo, "HEAD")
    assert (
        task_harness.main(
            ["--repo", str(repo), "outcome", "job", "--commit", gate.commit, "--result", "reverted"]
        )
        == 0
    )
    assert registry.snapshot(repo)["job"].gate(1).outcome == "reverted"
    assert wt.git(repo, "write-tree") == index


@pytest.mark.parametrize("case", ["unconfirmed", "tampered", "extra", "repeat"])
def test_shifted_delivery_requires_unique_verified_replay(shifted, case):
    repo, gate = shifted
    states = registry.snapshot(repo)
    if case == "unconfirmed":
        states["job"].gate(1).commit = ""
    elif case == "tampered":
        wt.patch_path(repo, gate).write_bytes(b"changed")
    elif case == "extra":
        (repo / "file").write_text("extra\n" + (repo / "file").read_text())
        wt.git(repo, "commit", "-qam", "different", "--amend")
        states["job"].gate(1).commit = wt.ref(repo, "HEAD")
    else:
        wt.git(repo, "revert", "--no-edit", gate.commit)
        wt.git(repo, "revert", "--no-edit", "HEAD")
    row = delivery.measure(repo, states)["assignments"][0]
    assert row["commit"] is None
    assert row["match"] == "ambiguous" if case == "repeat" else row["match"] != "exact"


@pytest.mark.parametrize("case", ["unrelated", "scoped", "private", "extra", "repeat", "multiple"])
def test_direct_worker_after_upstream_progress(tmp_path, case):
    from scripts.agents.work_orders import GateItem, TaskState
    from tests.python.test_agent_delivery import commit

    repo = tmp_path
    wt.git(repo, "init", "-q", "-b", "main")
    wt.git(repo, "config", "user.name", "Fixture")
    wt.git(repo, "config", "user.email", "fixture@example.invalid")
    base = commit(repo, "base")
    if case == "private":
        wt.git(repo, "switch", "-qc", "agent/direct")
    commit(repo, "changed" if case == "scoped" else "base", extra=True)
    if case != "private":
        wt.git(repo, "switch", "-qc", "agent/direct")
    if case == "multiple":
        commit(repo, "intermediate")
    if case == "extra":
        wt.git(repo, "rm", "other")
    commit(repo, "new")
    wt.git(repo, "switch", "-q", "main")
    commit(repo, "new")
    wt.git(repo, "commit", "--amend", "-qm", "squash")
    sha = wt.ref(repo, "HEAD")
    if case == "repeat":
        commit(repo, "base")
        commit(repo, "new")
    gate = GateItem(
        1, "direct", ["file"], "check", "", status="SKIPPED", branch="agent/direct", base=base
    )
    report = delivery.measure(repo, {"job": TaskState("job", "", [gate])})
    row = report["assignments"][0]
    assert report["accepted"] == 0
    if case == "unrelated":
        assert row["match"] == "exact" and row["commit"] == sha
    elif case == "repeat":
        assert row["match"] == "ambiguous" and row["commit"] is None
    else:
        assert row["match"] == "unavailable" and row["commit"] is None
