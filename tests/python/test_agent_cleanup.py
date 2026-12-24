"""Exercise delivered cleanup in real linked checkouts."""

import hashlib
import json
from pathlib import Path

import pytest

from scripts.agents import cleanup
from scripts.agents import task_harness as harness
from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem, TaskState


@pytest.fixture
def worker(tmp_path):
    repo = tmp_path / "main"
    repo.mkdir()
    wt.git(repo, "init", "-q", "-b", "main")
    wt.git(repo, "config", "user.name", "Fixture")
    wt.git(repo, "config", "user.email", "fixture@example.invalid")
    (repo / ".gitignore").write_text("scratch/\n")
    wt.git(repo, "add", ".gitignore")
    wt.git(repo, "commit", "-qm", "initial")
    base = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", base)
    tree = tmp_path / "main-worktrees" / "sample-1-12345678"
    branch = "agent/" + tree.name
    wt.git(repo, "worktree", "add", "-b", branch, str(tree))
    g = GateItem(
        1,
        "sample",
        ["source"],
        "check",
        "",
        status="SKIPPED",
        branch=branch,
        worktree=str(tree),
        base=base,
        token="12345678",
    )
    with harness.registry(repo) as states:
        states["sample"] = TaskState("sample", "", [g])
    return repo, tree, g


def test_preview_and_archive(worker):
    repo, tree, g = worker
    (tree / "scratch").mkdir()
    (tree / "scratch/report").write_text("evidence")
    (tree / "scratch/link").symlink_to("report")
    args = ["--repo", str(repo), "cleanup", "sample", "--delivered", g.base]
    assert harness.main(args) == 0
    assert tree.exists()
    assert harness.main([*args, "--apply"]) == 0
    assert not tree.exists()
    assert not harness.snapshot(repo)["sample"].gate(1).worktree
    folder = next((wt.common(repo) / "fund-agents/archive").iterdir())
    assert (folder / "ignored/scratch/report").read_text() == "evidence"
    assert (folder / "ignored/scratch/link").is_symlink()
    assert wt.ref(repo, g.branch) == g.base


def test_squash(worker):
    repo, tree, g = worker
    for root in (tree, repo):
        (root / "source").write_text("delivered")
        wt.git(root, "add", "source")
        wt.git(root, "commit", "-qm", root.name)
    head = wt.ref(tree, "HEAD")
    tip = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", tip)
    with pytest.raises(ValueError):
        cleanup.retire(repo, g, head, None, True, "sample")
    assert cleanup.retire(repo, g, head, tip, False, "sample")
    (tree / "source").write_text("new work")
    wt.git(tree, "commit", "-qam", "extra")
    with pytest.raises(ValueError):
        cleanup.retire(repo, g, wt.ref(tree, "HEAD"), tip, True, "sample")
    assert tree.exists()


@pytest.mark.parametrize(
    "change",
    ["lease", "review", "branch", "tip", "hidden", "late", "main", "operation", "registry"],
)
def test_preserve(worker, monkeypatch, change):
    repo, tree, g = worker
    head = g.base
    if change == "lease":
        g.expires = 10**12
    if change == "review":
        g.status = "REVIEW"
    if change == "branch":
        g.branch = "main"
    if change == "tip":
        head = "0" * 40
    if change == "hidden":
        wt.git(tree, "update-index", "--assume-unchanged", ".gitignore")
    if change == "operation":
        wt.git(tree, "worktree", "lock", str(tree))
    if change == "registry":
        with harness.registry(repo) as states:
            states["sample"].gate(1).status = "REVIEW"
    if change == "late":
        monkeypatch.setattr(cleanup, "archive", lambda root, _: (root / "new").write_text("new"))
    if change == "main":
        monkeypatch.setattr(
            cleanup, "archive", lambda *_: wt.git(repo, "commit", "--allow-empty", "-qm", "new")
        )
    with pytest.raises(ValueError):
        cleanup.retire(repo, g, head, None, True, "sample")
    assert Path(g.worktree).exists()


@pytest.mark.parametrize("name", ["report", "late"])
def test_late_evidence(worker, monkeypatch, name):
    repo, tree, g = worker
    (tree / "scratch").mkdir()
    (tree / "scratch/report").write_text("before")
    original = cleanup.archive

    def writer(root, folder):
        result = original(root, folder)
        (tree / "scratch").mkdir(exist_ok=True)
        (tree / "scratch" / name).write_text("late")
        return result

    monkeypatch.setattr(cleanup, "archive", writer)
    with pytest.raises(ValueError):
        cleanup.retire(repo, g, g.base, None, True, "sample")
    assert (tree / "scratch" / name).read_text() == "late"


@pytest.mark.parametrize(
    "change", ["none", "staged", "edited", "wrong", "pending", "tamper", "done"]
)
def test_handoff(worker, change):
    repo, tree, g = worker
    (tree / "source").write_text("delivered")
    patch = wt.snapshot(g)
    with harness.registry(repo) as states:
        gate = states["sample"].gate(1)
        gate.digest = hashlib.sha256(patch).hexdigest()
        gate.evidence = "verified"
        if change == "done":
            gate.status = "DONE"
        if change == "pending":
            gate.status = "REVIEW"
    wt.patch_path(repo, g).write_bytes(patch)
    wt.git(repo, "apply", "--index", patch=patch)
    wt.git(repo, "commit", "-qm", "squash")
    tip = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", tip)
    args = ["--repo", str(repo), "cleanup", "sample", "--delivered", g.base, "--handoff", tip]
    assert harness.main(args) == (1 if change == "pending" else 0)
    if change == "edited":
        (tree / "source").write_text("new")
    if change == "staged":
        wt.git(tree, "add", "source")
    if change == "wrong":
        args[-1] = g.base
    if change == "tamper":
        wt.patch_path(repo, g).write_bytes(b"changed")
    if change in ("none", "done"):
        assert harness.main([*args, "--apply"]) == 0
        assert not tree.exists()
        assert wt.patch_path(repo, g).read_bytes() == patch
    else:
        assert harness.main([*args, "--apply"]) == 1
        assert (tree / "source").exists()


@pytest.mark.parametrize(
    "case", ["archive", "partial", "wrong", "review", "staged", "edited", "empty", "late"]
)
def test_superseded_draft(worker, monkeypatch, case):
    repo, tree, g = worker
    monkeypatch.chdir(repo)
    (tree / "source").write_bytes(b"old\0draft")
    patch = wt.snapshot(g)
    digest = hashlib.sha256(patch).hexdigest()
    wt.patch_path(repo, g).write_bytes(patch)
    with harness.registry(repo) as states:
        gate = states["sample"].gate(1)
        gate.digest = digest
        if case == "review":
            gate.status = "REVIEW"
    (repo / ("other" if case == "partial" else "source")).write_text("final version")
    wt.git(repo, "add", ".")
    wt.git(repo, "commit", "-qm", "replacement")
    commit = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    args = ["sample", "1", "--replacement", commit, "--digest", digest]
    if case == "wrong":
        args[-1] = "0" * 64
    if case == "empty":
        args[3] = ""
    if case == "staged":
        wt.git(tree, "add", "source")
    if case == "edited":
        (tree / "source").write_text("late edits")
    if case == "late":
        monkeypatch.setattr(
            cleanup, "archive", lambda root, out: (out.parent / "handoff.patch").write_bytes(b"")
        )
    if case != "archive":
        with pytest.raises(SystemExit):
            cleanup.main([*args, "--apply"])
        assert (tree / "source").exists()
        assert harness.snapshot(repo)["sample"].gate(1).worktree
        return
    assert cleanup.main(args) == 0
    assert tree.exists()
    assert cleanup.main([*args, "--apply"]) == 0
    assert not tree.exists()
    saved = next((wt.common(repo) / "fund-agents/archive").iterdir())
    metadata = json.loads((saved / "restore.json").read_text())
    index = repo.parent / "restore-index"
    wt.git(repo, "read-tree", metadata["base"], index=index)
    wt.git(repo, "apply", "--cached", patch=(saved / "handoff.patch").read_bytes(), index=index)
    assert wt.git(repo, "write-tree", index=index).decode().strip() == metadata["draft"]
    assert (saved / "handoff.patch").read_bytes() == patch
    archived = harness.snapshot(repo)["sample"].gate(1)
    assert archived.status == "SKIPPED" and not archived.commit and not archived.worktree
    assert (repo / "source").read_text() == "final version"
