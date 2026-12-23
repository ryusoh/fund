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
