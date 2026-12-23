"""Exercise worker scope validation with real Git filenames and patch bytes."""

import subprocess
from pathlib import Path

import pytest

from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem


def test_snapshot_reads_paths_and_exact_patch_in_one_diff(tmp_path: Path, monkeypatch):
    tree = tmp_path / "worker"
    tree.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(tree)], check=True)
    (tree / "before").write_text("remove")
    (tree / "mode").write_text("content")
    wt.git(tree, "add", ".")
    wt.git(
        tree,
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-qm",
        "base",
    )
    gate = GateItem(
        1,
        "handoff",
        ["before", "new"],
        "",
        "",
        worktree=str(tree),
        branch="main",
        base=wt.ref(tree, "HEAD"),
    )
    with pytest.raises(ValueError, match="Empty handoff"):
        wt.snapshot(gate)
    (tree / "mode").chmod(0o755)
    with pytest.raises(ValueError, match="Outside write scope: mode"):
        wt.snapshot(gate)
    gate.files.append("mode")
    (tree / "before").unlink()
    (tree / "new").mkdir()
    (tree / "new" / "a\tb\nc").write_bytes(b"binary\0\0payload")
    (tree / "new" / "empty").touch()
    wt.git(tree, "add", "-A")
    expected = wt.git(tree, "diff", "--cached", *wt.DIFF, gate.base)
    wt.git(tree, "restore", "--staged", "--", "new")
    index = (tree / ".git/index").read_bytes()
    calls = []
    git = wt.git

    def observe(repo, *args, **kwargs):
        if args[0] == "diff":
            calls.append(args)
        return git(repo, *args, **kwargs)

    monkeypatch.setattr(wt, "git", observe)
    assert wt.snapshot(gate) == expected
    assert (tree / ".git/index").read_bytes() == index
    assert len(calls) == 1
    (tree / "new-other").write_text("outside")
    with pytest.raises(ValueError, match="Outside write scope: new-other"):
        wt.snapshot(gate)

    def truncated(repo, *args, **kwargs):
        if args[0] == "diff":
            return b":100644 100644 a b M\0file"
        return git(repo, *args, **kwargs)

    monkeypatch.setattr(wt, "git", truncated)
    with pytest.raises(ValueError, match="Malformed handoff diff"):
        wt.snapshot(gate)
