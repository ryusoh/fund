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


def test_expired_submitted_review_is_delivered_without_approval(worker):
    repo, tree, g = worker
    (tree / "source").write_text("submitted")
    patch = wt.snapshot(g)
    wt.patch_path(repo, g).write_bytes(patch)
    with harness.registry(repo) as states:
        task = states["sample"]
        task.base_branch = "integration"
        gate = task.gate(1)
        gate.status = "REVIEW"
        gate.submitted = 1
        gate.expires = 2
        gate.digest = hashlib.sha256(patch).hexdigest()
        gate.evidence = "passed"
    wt.git(repo, "apply", "--index", patch=patch)
    wt.git(repo, "commit", "-qm", "squash")
    commit = wt.ref(repo, "HEAD")
    (repo / "source").write_text("later")
    wt.git(repo, "commit", "-qam", "later edit")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", wt.ref(repo, "HEAD"))
    args = ["--repo", str(repo), "cleanup", "sample", "--delivered", g.base, "--handoff", commit]
    assert harness.main(args) == 0
    assert harness.snapshot(repo)["sample"].gate(1).status == "REVIEW"
    assert harness.main([*args, "--apply"]) == 0
    retired = harness.snapshot(repo)["sample"].gate(1)
    assert retired.status == "SKIPPED" and retired.commit == commit
    assert not retired.approval and not retired.worktree and not tree.exists()
    assert (repo / "source").read_text() == "later"


@pytest.mark.parametrize("case", ["missing", "earlier", "late", "wrong", "tampered"])
def test_pin_superseded_working_copy(worker, monkeypatch, case):
    repo, tree, g = worker
    monkeypatch.chdir(repo)
    source = tree / "source"
    source.write_text("earlier")
    original = wt.snapshot(g)
    if case in ("earlier", "tampered"):
        with harness.registry(repo) as states:
            states["sample"].gate(1).digest = hashlib.sha256(original).hexdigest()
        wt.patch_path(repo, g).write_bytes(original if case == "earlier" else b"corrupt")
    source.write_text("working copy")
    patch = wt.snapshot(g)
    digest = hashlib.sha256(patch).hexdigest()
    (repo / "source").write_text("replacement")
    wt.git(repo, "add", "source")
    wt.git(repo, "commit", "-qm", "replacement")
    commit = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", commit)
    args = ["sample", "1", "--replacement", commit, "--draft-digest", digest]
    if case == "wrong":
        args[-1] = "0" * 64
    if case in ("wrong", "tampered"):
        with pytest.raises(SystemExit):
            cleanup.main([*args, "--apply"])
        assert source.read_text() == "working copy"
        return
    assert cleanup.main(args) == 0
    if case == "late":
        source.write_text("additional edit")
        with pytest.raises(SystemExit):
            cleanup.main([*args, "--apply"])
        assert source.read_text() == "additional edit"
        return
    assert cleanup.main([*args, "--apply"]) == 0
    saved = next((wt.common(repo) / "fund-agents/archive").iterdir())
    assert (saved / "handoff.patch").read_bytes() == patch
    assert json.loads((saved / "restore.json").read_text())["sha256"] == digest
    if case == "earlier":
        assert wt.patch_path(repo, g).read_bytes() == original
    assert not tree.exists()


def test_handoff_from_squashed_parent(worker, monkeypatch):
    repo, tree, g = worker
    monkeypatch.chdir(repo)
    for root in tree, repo:
        (root / "parent").write_text("same change")
        wt.git(root, "add", "parent")
        wt.git(root, "commit", "-qm", root.name)
    parent = wt.ref(repo, "HEAD")
    head = wt.ref(tree, "HEAD")
    assert parent != head
    (tree / "source").write_text("child")
    g.base = head
    patch = wt.snapshot(g)
    digest = hashlib.sha256(patch).hexdigest()
    wt.patch_path(repo, g).write_bytes(patch)
    with harness.registry(repo) as states:
        gate = states["sample"].gate(1)
        gate.base = head
        gate.evidence = "verified"
        gate.digest = digest
    wt.git(repo, "apply", "--index", patch=patch)
    wt.git(repo, "commit", "-qm", "child squash")
    child = wt.ref(repo, "HEAD")
    wt.git(repo, "update-ref", "refs/remotes/origin/main", child)
    args = ["sample", "1", "--handoff", child, "--digest", digest, "--base-squash"]
    with pytest.raises(SystemExit):
        cleanup.main([*args, child, "--apply"])
    assert tree.exists()
    assert cleanup.main([*args, parent, "--apply"]) == 0
    assert not tree.exists()


def test_assigned_reviewer_and_grouped_work_block_retirement(worker):
    repo, tree, gate = worker
    gate.status = "REVIEW"
    gate.submitted = 1
    gate.expires = 2
    gate.checker = "independent"
    with pytest.raises(ValueError, match="expired"):
        cleanup.retire(repo, gate, gate.base, None, True, "sample", gate.base)
    gate.checker = ""
    with harness.registry(repo) as states:
        states["sample"].gates.append(GateItem(2, "other", ["second"], "check", ""))
    with pytest.raises(ValueError, match="grouped"):
        cleanup.retire(repo, gate, gate.base, None, True, "sample", gate.base)
    assert tree.exists()


def test_bin_agent_prefers_repo_and_common_venv(tmp_path):
    import os
    import shutil
    import subprocess

    script_src = Path(__file__).resolve().parents[2] / "bin" / "agent"
    repo = tmp_path / "repo"
    repo.mkdir()
    wt.git(repo, "init", "-q", "-b", "main")
    wt.git(repo, "config", "user.name", "Fixture")
    wt.git(repo, "config", "user.email", "fixture@example.invalid")
    wt.git(repo, "commit", "--allow-empty", "-qm", "initial")

    bin_dir = repo / "bin"
    bin_dir.mkdir()
    agent_bin = bin_dir / "agent"
    shutil.copy2(script_src, agent_bin)
    agent_bin.chmod(0o755)

    def make_stub(path: Path, label: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'#!/bin/sh\nprintf "{label}:%s\\n" "$*"\n')
        path.chmod(0o755)

    fallback_dir = tmp_path / "fallback"
    make_stub(fallback_dir / "python3", "fallback")
    env = {**os.environ, "PATH": f"{fallback_dir}:{os.environ['PATH']}"}

    def run(cwd: Path) -> str:
        res = subprocess.run(
            [str(agent_bin), "status"], cwd=cwd, env=env, text=True, capture_output=True, check=True
        )
        return res.stdout.strip()

    assert run(repo) == "fallback:-m scripts.agents.task_harness status"

    make_stub(repo / "venv" / "bin" / "python", "common-venv")
    assert run(repo) == "common-venv:-m scripts.agents.task_harness status"

    linked = tmp_path / "linked"
    wt.git(repo, "worktree", "add", "-q", "-b", "linked", str(linked))
    linked_bin = linked / "bin" / "agent"
    linked_bin.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(script_src, linked_bin)
    linked_bin.chmod(0o755)
    res = subprocess.run(
        [str(linked_bin), "status"], cwd=linked, env=env, text=True, capture_output=True, check=True
    )
    assert res.stdout.strip() == "common-venv:-m scripts.agents.task_harness status"

    make_stub(linked / "venv" / "bin" / "python", "local-venv")
    res = subprocess.run(
        [str(linked_bin), "status"], cwd=linked, env=env, text=True, capture_output=True, check=True
    )
    assert res.stdout.strip() == "local-venv:-m scripts.agents.task_harness status"
