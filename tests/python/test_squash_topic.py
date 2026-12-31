"""Exercise local squash retirement against a real disposable upstream."""

from pathlib import Path

import pytest

from scripts.agents import squash_topic as topic
from scripts.agents import worktrees as wt
from scripts.agents.registry import registry
from scripts.agents.work_orders import GateItem, TaskState

BRANCH = "codex/example-12345678"
REVIEW_BRANCH = "review/example-12345678"
REF = "refs/heads/" + BRANCH
PR = "refs/pull/12/head"


def _setup_delivered(tmp_path, monkeypatch, branch: str):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    upstream = tmp_path / "origin"
    wt.git(repo, "init", "-q", "--bare", str(upstream))
    wt.git(repo, "init", "-q", "-b", "main")
    wt.git(repo, "config", "user.email", "test@example.invalid")
    wt.git(repo, "config", "user.name", "Test")
    wt.git(repo, "remote", "add", "origin", str(upstream))
    wt.git(repo, "commit", "--allow-empty", "-qm", "base")
    wt.git(repo, "switch", "-qc", branch)
    (repo / "file").write_text("change")
    wt.git(repo, "add", "file")
    wt.git(repo, "commit", "-qm", "change")
    head = wt.ref(repo, "HEAD")
    wt.git(repo, "switch", "-q", "main")
    (repo / "other").write_text("parallel work")
    wt.git(repo, "add", "other")
    wt.git(repo, "commit", "-qm", "other")
    wt.git(repo, "merge", "--squash", branch)
    wt.git(repo, "commit", "-qm", "change (#12)")
    squash = wt.ref(repo, "HEAD")
    wt.git(repo, "push", "origin", "main", f"{head}:{PR}")
    return repo, upstream, head, squash


@pytest.fixture
def delivered(tmp_path, monkeypatch):
    return _setup_delivered(tmp_path, monkeypatch, BRANCH)


def test_preview_archive_and_restore(delivered, capsys):
    repo, upstream, head, squash = delivered
    args = [BRANCH, "--head", head, "--squash", squash, "--pr", "12"]
    assert topic.main(args) == 0
    assert "Would" in capsys.readouterr().out
    assert wt.ref(repo, REF) == head
    assert topic.main([*args, "--apply"]) == 0
    assert not wt.git(repo, "branch", "--list", BRANCH)
    assert wt.ref(repo, "HEAD") == wt.ref(upstream, "main") == squash
    assert wt.ref(upstream, PR) == head
    archive = f"refs/fund/archive/pr-12/{head}"
    wt.git(repo, "branch", BRANCH, archive)
    assert wt.ref(repo, REF) == head
    with pytest.raises(SystemExit):
        topic.main([*args, "--apply"])
    assert wt.ref(repo, REF) == head


@pytest.mark.parametrize(
    "case",
    [
        "active",
        "rebase",
        "stacked",
        "upstream",
        "registered",
        "moved",
        "remote",
        "stale",
        "different",
        "symbolic",
        "protected",
        "wrong-pr",
    ],
)
def test_refuses_uncertain_delivery(delivered, case):
    repo, upstream, head, squash = delivered
    if case == "active":
        wt.git(repo, "worktree", "add", str(repo.parent / "linked"), BRANCH)
    if case == "rebase":
        tree = repo.parent / "linked"
        wt.git(repo, "worktree", "add", "--detach", str(tree), head)
        marker = (
            Path(wt.git(tree, "rev-parse", "--absolute-git-dir").decode().strip()) / "rebase-merge"
        )
        marker.mkdir()
        (marker / "head-name").write_text(REF + "\n")
    if case == "stacked":
        wt.git(repo, "switch", "-qc", "dependent", head)
        wt.git(repo, "commit", "--allow-empty", "-qm", "dependent")
        wt.git(repo, "switch", "-q", "main")
    if case == "upstream":
        wt.git(upstream, "update-ref", PR, squash + "^")
    if case == "registered":
        with registry(repo) as states:
            states["job"] = TaskState(
                "job", "", [GateItem(1, "job", ["file"], "check", "", branch=BRANCH)]
            )
    if case == "moved":
        wt.git(repo, "update-ref", REF, squash)
    if case == "remote":
        wt.git(repo, "push", "origin", BRANCH)
    if case == "stale":
        wt.git(upstream, "update-ref", "refs/heads/main", squash + "^")
    if case == "different":
        wt.git(repo, "commit", "--allow-empty", "-qm", "wrong (#12)")
        wt.git(repo, "push", "origin", "main")
        squash = wt.ref(repo, "HEAD")
    if case == "symbolic":
        wt.git(repo, "branch", "other", head)
        wt.git(repo, "symbolic-ref", REF, "refs/heads/other")
    before = wt.ref(repo, REF)
    with pytest.raises(ValueError):
        topic.retire(
            repo,
            "main" if case == "protected" else BRANCH,
            head,
            squash,
            13 if case == "wrong-pr" else 12,
            True,
        )
    assert wt.ref(repo, REF) == before
    assert not wt.git(repo, "for-each-ref", "refs/fund/archive")


def test_tip_changes_during_apply(delivered, monkeypatch):
    repo, _, head, squash = delivered
    git = wt.git

    def race(root: Path, *args, **kwargs):
        if args[:2] == ("update-ref", "--stdin"):
            git(root, "update-ref", REF, squash, head)
        return git(root, *args, **kwargs)

    monkeypatch.setattr(wt, "git", race)
    with pytest.raises(ValueError):
        topic.retire(repo, BRANCH, head, squash, 12, True)
    assert wt.ref(repo, REF) == squash
    assert not git(repo, "for-each-ref", "refs/fund/archive")


@pytest.mark.parametrize("mode", ["bisect", "update-refs", "primary"])
def test_preserves_detached_operation_targets(delivered, mode):
    repo, _, head, squash = delivered
    tree = repo.parent / "linked"
    wt.git(repo, "worktree", "add", str(tree), BRANCH)
    if mode == "bisect":
        wt.git(tree, "bisect", "start")
    wt.git(tree, "switch", "--detach", head)
    if mode == "primary":
        (wt.common(repo) / "BISECT_START").write_text(BRANCH + "\n")
    if mode == "update-refs":
        admin = Path(wt.git(tree, "rev-parse", "--absolute-git-dir").decode().strip())
        (admin / "rebase-merge").mkdir()
        (admin / "rebase-merge/update-refs").write_text(f"{REF}\n{head}\n{squash}\n")
    for apply in (False, True):
        with pytest.raises(ValueError, match="in use"):
            topic.retire(repo, BRANCH, head, squash, 12, apply)
        assert wt.ref(repo, REF) == head
        assert not wt.git(repo, "for-each-ref", "refs/fund/archive")


def test_preserves_alias_pointing_at_topic(delivered):
    repo, _, head, squash = delivered
    wt.git(repo, "symbolic-ref", "refs/heads/alias", REF)
    with pytest.raises(ValueError, match="depends"):
        topic.retire(repo, BRANCH, head, squash, 12, True)
    assert wt.ref(repo, "refs/heads/alias") == head


def test_review_topic_archive_and_restore(tmp_path, monkeypatch, capsys):
    repo, upstream, head, squash = _setup_delivered(tmp_path, monkeypatch, REVIEW_BRANCH)
    ref = "refs/heads/" + REVIEW_BRANCH
    args = [REVIEW_BRANCH, "--head", head, "--squash", squash, "--pr", "12"]
    assert topic.main(args) == 0
    assert "Would" in capsys.readouterr().out
    assert wt.ref(repo, ref) == head
    assert topic.main([*args, "--apply"]) == 0
    assert not wt.git(repo, "branch", "--list", REVIEW_BRANCH)
    assert wt.ref(repo, "HEAD") == wt.ref(upstream, "main") == squash
    archive = f"refs/fund/archive/pr-12/{head}"
    wt.git(repo, "branch", REVIEW_BRANCH, archive)
    assert wt.ref(repo, ref) == head


@pytest.mark.parametrize(
    "bad_branch",
    [
        "fix/example",
        "agent/example",
        "review/",
        "review/.hidden",
        "codex/.hidden",
        "review/nested/topic",
    ],
)
def test_refuses_disallowed_prefixes(delivered, bad_branch):
    repo, _, head, squash = delivered
    with pytest.raises(ValueError, match="Expected a local codex or review topic"):
        topic.retire(repo, bad_branch, head, squash, 12, True)
    assert wt.ref(repo, REF) == head
    assert not wt.git(repo, "for-each-ref", "refs/fund/archive")
