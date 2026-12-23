"""The coordinator may share a directory lookup, never a branch or patch result."""

from pathlib import Path
from threading import Barrier
from unittest.mock import Mock

import pytest

from scripts.agents import coordinator, isolated
from scripts.agents import task_harness as h
from scripts.agents import worktrees as wt


def test_binding_is_scoped_to_one_repository_and_restored_after_error(tmp_path, monkeypatch):
    first, second = tmp_path / "one", tmp_path / "two"
    lookup = Mock(side_effect=[b"/a", b"/b", b"/b", b"/new"])
    monkeypatch.setattr(wt, "git", lookup)
    with wt.bind_common(first):
        assert wt.common(first) == Path("/a")
        assert wt.common(second) == Path("/b")
        with pytest.raises(RuntimeError), wt.bind_common(second):
            assert wt.common(second) == Path("/b")
            raise RuntimeError("interrupted")
        assert wt.common(first) == Path("/a")
    assert wt.common(first) == Path("/new")
    assert lookup.call_count == 4


def test_parallel_run_pins_registry_only_for_that_command(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path.resolve()
    wt.git(root, "init", "-q", "-b", "main")
    (root / "plan.md").write_text(
        "".join(
            f"### Work Order {n}: Fix\n- **File**: a{n}.txt\n- **Change**: Write fixed\n- **Verify**: grep fixed a{n}.txt\n"
            for n in (1, 2)
        )
    )
    wt.git(root, "add", "plan.md")
    wt.git(
        root,
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-qm",
        "initial",
    )
    assert h.main(["init", "demo", "plan.md"]) == 0
    monkeypatch.setattr(isolated, "identity", lambda image: image)
    barrier = Barrier(2)
    calls = []
    git = wt.git

    def trace(repo, *args, **kwargs):
        if repo == root and args[-1] == "--git-common-dir":
            calls.append(repo)
        return git(repo, *args, **kwargs)

    def worker(args, number):
        barrier.wait(timeout=30)
        assert wt.common(args.repo) == root / ".git"
        return number == 1

    monkeypatch.setattr(wt, "git", trace)
    monkeypatch.setattr(coordinator, "drive", worker)
    assert (
        h.main(["run", "demo", "--builder", "worker", "--checker", "tools", "--reviewer", "qa"])
        == 1
    )
    assert calls == [root]
    assert wt.common(root) == root / ".git"
    assert calls == [root, root]
