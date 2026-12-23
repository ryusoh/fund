"""End-to-end tests of the shared registry in disposable repositories."""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from scripts.agents import task_harness as h
from scripts.agents.work_orders import parse_work_orders

SAMPLE_MARKDOWN = """
# Action Items

### Work Order 1: First item
- **File**: `src/first.py`
- **Tag**: `[trivial]`
- **Find**: `old_func()`
- **Change**: Replace with `new_func()`
- **Verify**: `pytest tests/test_first.py`

### Work Order 2: Second item to skip
- **Files**: `src/second.py`, `src/helper.py`
- **Tag**: `[skip]`
- **Find**: `complex_logic()`
- **Change**: Hand off to human
- **Verify**: `make verify`

### Work Order 3: Third item
- **File**: `src/third.py`
- **Tag**: `[low]`
- **Find**: `target_line`
- **Change**: Update target line
- **Verify**: `pytest tests/test_third.py`
"""


def test_multi_file_prompt_and_real_plan() -> None:
    from scripts.agents.work_orders import render_worker_prompt

    sample = SAMPLE_MARKDOWN.replace("[skip]", "[low]").replace(
        "`make verify`", "`first` and `second`"
    )
    prompt = render_worker_prompt(parse_work_orders(sample), "2")
    for expected in ("src/helper.py", "complex_logic()", "Hand off to human", "first", "second"):
        assert expected in prompt
    doc = Path("docs/research/analysis-pane-visual-design.md")
    plan = parse_work_orders(doc.read_text(), str(doc))
    assert len(plan.gates) == 11
    assert "tests/js/pages/analysis/lab.test.js" in plan.gates[-1].file


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-b", "main")
    git(root, "config", "user.email", "fixture@example.com")
    git(root, "config", "user.name", "Fixture")
    (root / "plan.md").write_text(SAMPLE_MARKDOWN)
    (root / "README").write_text("base\n")
    git(root, "add", ".")
    git(root, "commit", "-m", "initial")
    return root


def run(repo, *args):
    return h.main(["--repo", str(repo), *args])


def start(repo, capsys, name="demo", *extra):
    capsys.readouterr()
    assert run(repo, "start", name, "--owner", "worker", *extra) == 0
    return json.loads(capsys.readouterr().out)


def spawn(repo, *args):
    return subprocess.run(
        [sys.executable, "-m", "scripts.agents.task_harness", "--repo", str(repo), *args],
        text=True,
        capture_output=True,
        check=False,
    )


def test_cli_lifecycle(repo, capsys):
    assert run(repo, "init", "demo", "plan.md") == 0
    assert run(repo, "init", "demo", "plan.md") == 1
    assert run(repo, "current", "demo") == 0
    assert run(repo, "init", "../outside", "plan.md") == 1
    assert run(repo, "start", "demo", "--owner", "a", "--files", "x") == 1
    assert run(repo, "render-worker-prompt", "demo", "3") == 0
    assert "target_line" in capsys.readouterr().out
    job = start(repo, capsys)
    worker = Path(job["worktree"])
    token = job["token"]
    assert run(worker, "renew", "demo") == 0
    assert run(repo, "renew", "demo") == 1
    assert run(worker, "status") == 0
    row = json.loads(capsys.readouterr().out)[0]
    assert row["owner"] == "worker" and row["status"] == "IN_PROGRESS"
    assert run(repo, "skip", "demo", "--reason", "active") == 1
    assert run(repo, "skip", "demo", "3", "--reason", "defer") == 0
    assert run(repo, "cleanup", "demo") == 1
    assert run(repo, "record-commit", "demo", "invalid") == 1
    args = ["handoff", "demo", "--token", token, "--check"]
    assert run(worker, *args) == 1
    assert run(worker, *args, "empty") == 1
    (worker / "wrong").write_text("other")
    assert run(worker, *args, "outside") == 1
    (worker / "wrong").unlink()
    f = worker / "src/first.py"
    f.parent.mkdir()
    f.write_text("print(1)\n")
    assert run(worker, *args, sys.executable, "-c", "raise SystemExit(1)") == 1
    assert run(worker, *args, sys.executable, "-c", "open('README','w').close()") == 1
    (worker / "README").write_text("base\n")
    assert run(worker, *args, "git", "diff", "--check") == 0
    assert git(worker, "diff", "--cached", "--name-only") == ""
    assert run(repo, "integrate", "demo") == 1
    dest = repo.parent / "integrator"
    git(repo, "worktree", "add", "-b", "integration", str(dest))
    (dest / "foreign").write_text("pending")
    assert run(dest, "integrate", "demo") == 1
    (dest / "foreign").unlink()
    f.write_text("drift")
    assert run(dest, "integrate", "demo") == 1
    f.write_text("print(1)\n")
    assert run(dest, "integrate", "demo") == 0
    assert git(dest, "diff", "--cached", "--name-only") == "src/first.py"
    git(dest, "commit", "-m", "integration commit")
    sha = git(dest, "rev-parse", "HEAD")
    assert run(repo, "record-commit", "demo", sha) == 1
    assert run(repo, "record-commit", "demo", "no-sha") == 1
    assert run(repo, "record-commit", "demo", "deadbeef") == 1
    assert run(repo, "verify-all", "demo") == 1
    (repo / "README").write_text("independent\n")
    git(repo, "commit", "-am", "unrelated")
    assert run(repo, "record-commit", "demo", git(repo, "rev-parse", "HEAD")) == 1
    git(repo, "merge", "--squash", "integration")
    git(repo, "commit", "-m", "accepted")
    assert run(repo, "record-commit", "demo", "1", git(repo, "rev-parse", "HEAD")) == 0
    assert (
        run(repo, "current", "demo")
        == run(repo, "reconcile", "demo")
        == run(repo, "verify-all", "demo")
        == 0
    )
    assert run(repo, "cleanup", "demo") == 1
    assert worker.exists()
    git(worker, "add", "src/first.py")
    git(worker, "commit", "-m", "worker copy")
    assert run(repo, "cleanup", "demo") == 0
    assert not worker.exists()


def test_simultaneous_claims_and_updates(repo):
    assert run(repo, "init", "demo", "plan.md") == 0
    with ThreadPoolExecutor(2) as pool:
        claims = list(pool.map(lambda n: spawn(repo, "start", "demo", "--owner", n), ["a", "b"]))
        assert sorted(c.returncode for c in claims) == [0, 1]
        first = json.loads(next(c.stdout for c in claims if c.returncode == 0))
        second = json.loads(spawn(repo, "start", "demo", "3", "--owner", "c").stdout)
        assert first["port"] != second["port"]
        assert first["worktree"] != second["worktree"]

        def fail(job):
            return spawn(
                job["worktree"],
                "fail",
                "demo",
                str(job["number"]),
                "--token",
                job["token"],
                "--reason",
                "red",
            )

        assert [r.returncode for r in pool.map(fail, [first, second])] == [0, 0]
    assert [row["status"] for row in json.loads(spawn(repo, "status").stdout)] == [
        "FAILED",
        "SKIPPED",
        "FAILED",
    ]
    for command in ("current", "verify-all", "reconcile"):
        assert run(repo, command, "demo") == 1


def test_lease_recovery_and_ownership(repo, capsys, monkeypatch):
    args = ["--files", "src", "--verify", "test"]
    job = start(repo, capsys, "one", *args)
    assert (
        run(repo, "start", "blocked", "--owner", "other", "--files", "SRC/a", "--verify", "test")
        == 1
    )
    assert run(repo, "start", "bad", "--owner", "other") == 1
    assert run(repo, "start", "bad", "--owner", "", *args) == 1
    assert run(repo, "recover", "one") == 1
    monkeypatch.setattr(h.time, "time", lambda: job["expires"] + 1)
    assert run(repo, "status", "one") == 0
    assert "EXPIRED" in capsys.readouterr().out
    assert run(repo, "recover", "one") == 0
    retry = start(repo, capsys, "one")
    assert Path(job["worktree"]).exists()
    assert retry["token"] != job["token"]
    assert run(repo, "handoff", "one", "--token", job["token"], "--check", "late") == 1
    assert run(repo, "release", "one", "--token", retry["token"], "--reason", "stop") == 0
    assert run(repo, "skip", "one", "--reason", "deferred") == 0


def test_dependencies_and_setup_failure(repo, capsys, monkeypatch):
    (repo / "plan.md").write_text(
        SAMPLE_MARKDOWN.replace(
            "### Work Order 3: Third item", "### WO-3 [low] — Third item\n- **Depends:** 1, 2"
        )
    )
    assert run(repo, "init", "demo", "plan.md") == 0
    assert run(repo, "start", "demo", "3", "--owner", "worker") == 1
    assert run(repo, "skip", "demo", "--reason", "deferred") == 0
    assert run(repo, "skip", "demo", "9", "--reason", "unknown") == 1

    def broken(*args):
        raise OSError("setup failed")

    monkeypatch.setattr(h.wt, "provision", broken)
    assert run(repo, "start", "demo", "3", "--owner", "worker") == 1
    assert run(repo, "status", "demo") == 0
    assert "FAILED" in capsys.readouterr().out


def test_unrelated_json_and_invalid_plans(repo):
    cache = repo / ".agents/state/cache.json"
    cache.parent.mkdir(parents=True)
    cache.write_text('{"cache": 1}')
    assert run(repo, "reconcile", "missing") == 1
    assert cache.read_text() == '{"cache": 1}'
    for bad in (
        "",
        SAMPLE_MARKDOWN * 2,
        SAMPLE_MARKDOWN.replace("src/first.py", "../outside"),
        SAMPLE_MARKDOWN.replace("**Verify**", "**Missing**"),
        SAMPLE_MARKDOWN.replace("- **File**:", "- **Depends:** 1\n- **File**:"),
    ):
        with pytest.raises(ValueError):
            parse_work_orders(bad)
    with h.registry(repo) as states:
        assert states == {}


def test_tool_setup_and_rejection(repo, capsys, monkeypatch):
    for name in ("requirements.txt", "requirements-dev.txt", "package-lock.json"):
        (repo / name).write_text("")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "tooling")
    args = ["--files", "README", "--verify", "inspect"]
    j = start(repo, capsys, "demo", *args)
    assert len(j["setup"]) == 2
    tree = Path(j["worktree"])
    (tree / "README").write_text("change")
    assert (
        run(tree, "handoff", "demo", "--token", j["token"], "--check", "git", "diff", "--check")
        == 0
    )
    assert run(repo, "reject", "demo", "--reason", "needs follow-up") == 0
    (repo / "venv/bin").mkdir(parents=True)
    (repo / "venv/bin/python").touch()
    original = subprocess.run
    calls = []

    def fake(argv, **kw):
        if argv[0] == "npm":
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0)
        return original(argv, **kw)

    monkeypatch.setattr(subprocess, "run", fake)
    second = start(repo, capsys, "demo", "--node")
    assert calls and (Path(second["worktree"]) / "venv").is_symlink()
