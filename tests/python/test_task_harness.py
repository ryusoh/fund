"""End-to-end tests of the shared registry in disposable repositories."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from scripts.agents import task_harness as h
from scripts.agents.work_orders import parse_work_orders

CHECK = ["python3", "-c", "assert open('src/first.py').read().strip()=='print(1)'"]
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
    (repo / "plan.md").write_text(
        SAMPLE_MARKDOWN.replace("pytest tests/test_first.py", shlex.join(CHECK))
    )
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
    assert run(worker, *args, *CHECK) == 1
    (worker / "wrong").write_text("other")
    assert run(worker, *args, *CHECK) == 1
    (worker / "wrong").unlink()
    f = worker / "src/first.py"
    f.parent.mkdir()
    f.write_text("print(1)\n")
    assert run(worker, *args, sys.executable, "-c", "raise SystemExit(1)") == 1
    assert run(worker, *args, sys.executable, "-c", "open('README','w').close()") == 1
    (worker / "README").write_text("base\n")
    assert run(worker, *args, "git", "diff", "--check") == 1
    assert run(worker, *args, *CHECK) == 0
    with h.registry(repo) as states:
        g = states["demo"].gate(1)
        digest = g.digest
        assert g.risk == 2
    assert run(repo, "record-commit", "demo", "deadbeef") == 1
    vote = [
        "verdict",
        "demo",
        "--digest",
        digest,
        "--reason",
        "Checked output",
        "--result",
        "pass",
        "--reviewer",
    ]
    assert run(repo, *vote, "worker") == 1
    assert run(worker, *vote, "reader") == 1
    f.write_text("drift")
    assert run(repo, *vote, "reader") == 1
    f.write_text("print(1)\n")
    assert run(repo, *vote, "reader") == 0
    assert run(repo, *vote, "reader") == 1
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
    assert run(repo, "outcome", "demo", "--result", "clean", "--cost", "-1") == 1
    assert run(repo, "outcome", "demo", "--result", "clean", "--minutes", "3", "--cost", "2.5") == 0
    assert run(repo, "dashboard") == 0
    assert "2.50 (n=1)" in (repo / ".git/fund-agents/dashboard.html").read_text()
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

    assert run(repo, "start", "demo", "3", "--owner", "worker") == 1
    assert run(repo, "reopen", "demo") == 0
    assert run(repo, "reopen", "demo") == 1
    assert run(repo, "reopen", "demo", "2") == 0

    def broken(*args):
        raise OSError("setup failed")

    monkeypatch.setattr(h.wt, "provision", broken)
    assert run(repo, "start", "demo", "1", "--owner", "worker") == 1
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
    args = ["--files", "README", "--verify", "test -s README"]
    j = start(repo, capsys, "demo", *args)
    assert len(j["setup"]) == 2
    tree = Path(j["worktree"])
    (tree / "README").write_text("change")
    assert (
        run(tree, "handoff", "demo", "--token", j["token"], "--check", "test", "-s", "README") == 0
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


def test_dispatch_and_session(repo, capsys):
    jobs = ["dispatch", "demo", "plan.md", "--owner", "lab"]
    assert run(repo, *jobs, "--limit", "0") == 1
    assert run(repo, *jobs, "--limit", "1") == 0
    first = json.loads(capsys.readouterr().out)
    assert first["owner"] == "lab-1"
    assert run(repo, *jobs) == 0
    assert json.loads(capsys.readouterr().out)["number"] == 3
    assert run(repo, "dispatch", "demo", "README") == 1
    assert run(Path(first["worktree"]), "session") == 0
    assert "true" in json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]


def test_critical_and_visual_reviews(repo, capsys, monkeypatch):
    from scripts.agents import review

    def capture(cwd, route, port, dest):
        dest.write_bytes(b"image")

    monkeypatch.setattr(review, "capture", capture)
    j = start(
        repo,
        capsys,
        "demo",
        "--files",
        "js/pages/analysis/lab.js",
        "--verify",
        "test -s js/pages/analysis/lab.js",
        "--accept",
        "renders <safe>",
    )
    tree = Path(j["worktree"])
    f = tree / "js/pages/analysis/lab.js"
    f.parent.mkdir(parents=True)
    f.write_text("<script>bad</script>\n")
    assert run(tree, "handoff", "demo", "--check", "test", "-s", "js/pages/analysis/lab.js") == 0
    out = json.loads(capsys.readouterr().out)
    page = Path(out["report"]).read_text()
    assert out["risk"] == 3 and "<script>" not in page and page.count("data:image/png") == 2
    with h.registry(repo) as states:
        digest = states["demo"].gate(1).digest
    approve = ["approve", "demo", "--digest", digest, "--reason", "review reference"]
    assert run(repo, *approve) == 1
    assert (
        run(
            repo,
            "verdict",
            "demo",
            "--digest",
            digest,
            "--reason",
            "rendered",
            "--reviewer",
            "qa",
            "--result",
            "pass",
        )
        == 0
    )
    assert run(repo, "record-commit", "demo", "abcdefa") == 1
    assert run(repo, *approve) == 0
    with h.registry(repo) as states:
        review.ready(states["demo"].gate(1))


def test_repair_budget(repo, capsys):
    j = start(repo, capsys, "demo", "--files", "README", "--verify", "test -s README")
    worker = Path(j["worktree"])
    handoff = ["handoff", "demo", "--check", "test", "-s", "README"]
    (worker / "README").write_text("")
    assert run(worker, *handoff) == 1
    for i in range(3):
        (worker / "README").write_text(f"version {i}\n")
        assert run(worker, *handoff) == 0
        with h.registry(repo) as states:
            g = states["demo"].gate(1)
            assert g.failures == 1
        assert (
            run(
                repo,
                "verdict",
                "demo",
                "--digest",
                g.digest,
                "--reviewer",
                "qa",
                "--reason",
                "fix",
                "--result",
                "repair",
            )
            == 0
        )
    with h.registry(repo) as states:
        assert states["demo"].gate(1).status == "ESCALATED"
    assert run(worker, *handoff) == 1


def test_dispatch_multiple_json_lines(repo, capsys):
    assert run(repo, "dispatch", "multi", "plan.md") == 0
    assert [json.loads(line)["number"] for line in capsys.readouterr().out.splitlines()] == [1, 3]


@pytest.mark.parametrize("change", ["README", "generated"])
def test_replay_rejects_check_side_effects(repo, capsys, change):
    cmd = [
        sys.executable,
        "-c",
        f"from pathlib import Path; Path({change!r}).write_text('changed') if Path('.git').is_dir() else None",
    ]
    worker = Path(
        start(repo, capsys, "demo", "--files", "README", "--verify", shlex.join(cmd))["worktree"]
    )
    (worker / "README").write_text("proposed\n")
    assert run(worker, "handoff", "demo", "--check", *cmd) == 1
    assert "Verification changed replayed files" in capsys.readouterr().err


def test_guarded_inputs(repo, capsys):
    args = ("--files", "out.txt", "--verify", "grep base README")
    assert run(repo, "start", "absent", *args, "--protect", "missing") == 1
    assert run(repo, "start", "conflict", *args, "--protect", "out.txt") == 1
    job = start(repo, capsys, "safe", *args, "--protect", "README")
    tree = Path(job["worktree"])
    (tree / "out.txt").write_text("result")
    (tree / "README").write_text("weakened")
    assert run(tree, "handoff", "safe", "--check", "grep", "base", "README") == 1
    (tree / "README").write_text("base\n")
    assert run(tree, "handoff", "safe", "--check", "grep", "base", "README") == 0
    with h.registry(repo) as states:
        g = states["safe"].gate(1)
        with pytest.raises(ValueError, match="review"):
            h.review.ready(g)
    verdict = (
        "verdict",
        "safe",
        "--digest",
        g.digest,
        "--reviewer",
        "qa",
        "--result",
        "pass",
        "--reason",
        "verified",
    )
    assert run(repo, *verdict) == 1
    details = dict(counterexample="empty", unchecked="race", rollback="revert", decisions="none")
    assert run(repo, *verdict, "--review", json.dumps(details)) == 1
    details["observed"] = "not run"
    assert run(repo, *verdict, "--review", json.dumps(details)) == 1
    details["observed"] = "Empty input produced no match"
    assert run(repo, *verdict, "--review", json.dumps(details)) == 0
    (repo / "README").write_text("changed")
    git(repo, "commit", "-am", "change acceptance")
    with pytest.raises(ValueError, match="Protected"):
        h.wt.verify_protected(repo, g, "HEAD")


@pytest.mark.parametrize("separator", [", ", "\n  ", ",\n  "])
def test_protected_plan_pinned_before_claim(repo, separator):
    (repo / "safe.md").write_text(
        "### Work Order 1: fix\n- **Files:** out.txt\n"
        f"- **Protected:** `plan.md`{separator}`README`\n"
        "- **Change:** fix\n- **Verify:** grep base README\n"
    )
    assert run(repo, "init", "safe", "safe.md") == 0
    assert h.snapshot(repo)["safe"].gate(1).protected == ["README", "plan.md"]
    (repo / "README").write_text("weakened")
    git(repo, "commit", "-am", "change check")
    assert run(repo, "start", "safe") == 1
    assert h.snapshot(repo)["safe"].gate(1).status == "PENDING"


@pytest.mark.parametrize("paths", ["README,,plan.md", "README,\n  ../outside", "README,"])
def test_invalid_protected_paths_are_rejected(paths):
    plan = SAMPLE_MARKDOWN.replace("- **File**:", f"- **Protected:** {paths}\n- **File**:", 1)
    with pytest.raises(ValueError, match="repository-relative path"):
        parse_work_orders(plan)
