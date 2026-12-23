"""Exercise offline automation without a daemon or model credentials."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts.agents import evaluations as ev
from scripts.agents import isolated
from scripts.agents import task_harness as h


@pytest.fixture
def plan(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)

    def git(*args):
        subprocess.run(["git", *args], check=True)

    git("init", "-q", "-b", "main")
    Path("plan.md").write_text(
        "".join(
            f"### Work Order {i}: Fix\n- **File**: a{i}.txt\n- **Change**: Write fixed\n- **Verify**: grep fixed a{i}.txt\n"
            for i in [1, 2]
        )
    )
    git("add", "plan.md")
    git("-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-qm", "initial")
    assert h.main(["init", "demo", "plan.md"]) == 0
    monkeypatch.setattr(isolated, "identity", lambda i: i)
    return repo


RUN = ["run", "demo", "--builder", "worker", "--reviewer", "qa", "--checker", "tools"]


def test_pause_review_resume(plan, monkeypatch):
    builds = []

    def adapter(image, job, check=False):
        if check:
            assert image == "tools"
            return b""
        if image == "worker":
            builds.append(job)
            return json.dumps(dict(files={p: "fixed\n" for p in job["files"]})).encode()
        return json.dumps(
            dict(result="pass", digest="old" if stale else job["digest"], reason="checked")
        ).encode()

    monkeypatch.setattr(isolated, "run", adapter)
    stale = True
    assert h.main(RUN) == 1
    with h.registry(plan) as states:
        g = states["demo"].gates[0]
        assert g.status == "REVIEW" and not g.session
    assert (
        h.main(
            [
                "verdict",
                "demo",
                "--reviewer",
                "qa",
                "--digest",
                g.digest,
                "--result",
                "pass",
                "--reason",
                "checked",
            ]
        )
        == 1
    )
    stale = False
    assert h.main(RUN) == h.main(RUN) == 0
    assert len(builds) == 2
    with h.registry(plan) as states:
        assert len({g.session for g in states["demo"].gates if g.session}) == 2
        for g in states["demo"].gates:
            h.review.ready(g)
    assert h.main(["dashboard"]) == 0
    assert "Paused runs" in (plan / ".git/fund-agents/dashboard.html").read_text()


def test_repair_loop(plan, monkeypatch):
    def adapter(image, job, check=False):
        if check:
            return b""
        if image == "worker":
            return json.dumps({"files": {p: "fixed\n" for p in job["files"]}}).encode()
        return json.dumps(dict(result="repair", digest=job["digest"], reason="incomplete")).encode()

    monkeypatch.setattr(isolated, "run", adapter)
    assert h.main([*RUN, "--limit", "1"]) == 1
    with h.registry(plan) as states:
        g = states["demo"].gates[0]
        assert (g.attempts, g.status) == (3, "ESCALATED")
    assert not h.main(["dashboard"])
    assert "Regression cases" in (plan / ".git/fund-agents/dashboard.html").read_text()


def test_bad_builder(plan, monkeypatch):
    monkeypatch.setattr(isolated, "run", lambda *a: b'{"files":{"other.txt":"oops"}}')
    assert h.main(RUN) == 1
    assert not list(plan.parent.rglob("other.txt"))
    assert h.main(["run", "absent", *RUN[2:]]) == 1


def test_boundaries(tmp_path, monkeypatch):
    with pytest.raises(ValueError):
        isolated.identity("--bad")
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: "abc\n")
    assert isolated.identity("abc:local") == "abc"
    tree = tmp_path.resolve()
    (tree / "link.md").symlink_to(tree / "missing")
    for name in ("link.md", "data/private.json", "../a.py", ".env", "/tmp/other.py"):
        with pytest.raises(ValueError):
            isolated.files(tree, [name])
    with pytest.raises(ValueError):
        isolated.run("abc", {"x": "a" * isolated.LIMIT})
    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        if "rm" in cmd:
            return
        assert "--network=none" in cmd and "--read-only" in cmd and "--pull=never" in cmd
        if "--entrypoint" in cmd:
            raise subprocess.TimeoutExpired(cmd, 1)
        kw["stdout"].write(b"ok")

    monkeypatch.setattr(subprocess, "run", fake)
    assert isolated.run("abc", {}) == b"ok"
    with pytest.raises(subprocess.TimeoutExpired):
        isolated.run("abc", {}, True)
    assert calls[-1][-1] == calls[-2][3]


def test_evals(plan, monkeypatch, capsys):
    def candidate(image, job, check=False):
        if "guide.md" in job["files"]:
            raise subprocess.TimeoutExpired("candidate", 1)
        if "net.py" in job["files"]:
            return b'{"result":"pass","actual":97}'
        if "waves" in job["prompt"]:
            return b'{"waves":[["A","B"],["C"]]}'
        if "actions" in job["prompt"]:
            return b'{"actions":["inspect","preserve","submit-new"]}'
        return b"{}"

    monkeypatch.setattr(isolated, "run", candidate)
    assert h.main(["eval", "--trials", "2", "--builder", "a", "--checker", "c"]) == 1
    scores = json.loads(capsys.readouterr().out.splitlines()[-1])
    assert scores["total"] == 16 and scores["passed"] == 6
    assert not h.main(["dashboard"])
    with pytest.raises(ValueError):
        ev.suite(plan, "x", "y", 0)
    assert not ev.grade("docs", dict(files=ev.CASES["docs"][1]), "tools")
    assert ev.grade(
        "docs", dict(files={"guide.md": "# Guide\nOne writer per path. [Rules](rules.md)"}), "tools"
    )
    outputs = iter(
        [
            [146, -100, -2, 6],
            [146, -100, -2, 6],
            [-6, 0, 14],
            ["full", True, "2y", True, "2y", True, "2y", True] * 2,
        ]
    )
    monkeypatch.setattr(isolated, "run", lambda *a: json.dumps(next(outputs)).encode())
    for case in ("finance", "unrelated", "chart"):
        assert ev.grade(
            case,
            dict(
                files={f: "code" for f in ev.CASES[case][1] if not f.startswith("test")},
                preexisting="test_legacy.py",
            ),
            "tools",
        )


def test_budget_and_bad_review(plan, monkeypatch):
    def bad(image, job, check=False):
        if check:
            return b""
        if image == "worker":
            return json.dumps(dict(files={name: "fixed" for name in job["files"]})).encode()
        return b'{"result":"unknown"}'

    monkeypatch.setattr(isolated, "run", bad)
    assert h.main(RUN) == 1
    with h.registry(plan) as states:
        first, second = states["demo"].gates
        first.status = second.status = "IN_PROGRESS"
        first.attempts = 3
        second.expires = 0
    assert h.main(RUN) == 1
    assert h.main([*RUN, "--checker", "other"]) == 1
    with h.registry(plan) as states:
        first, second = states["demo"].gates
        first.status = "PENDING"
        first.files = ["index.html"]
    assert h.main(RUN) == 1


def test_invalid_outputs(plan, monkeypatch):
    def fake(cmd, **kw):
        kw["stdout"].write(b"x" * (isolated.LIMIT + 1))

    with monkeypatch.context() as scoped:
        scoped.setattr(subprocess, "run", fake)
        with pytest.raises(ValueError):
            isolated.run("abc", {})
    monkeypatch.setattr(isolated, "run", lambda *a: b'[]')
    with pytest.raises(ValueError):
        isolated.ask(plan, "worker", dict(role="candidate"))
    (plan / "large.txt").write_text("a" * (isolated.LIMIT + 1))
    with pytest.raises(ValueError):
        isolated.files(plan, ["large.txt"])


def test_reject_concurrent_edits(plan, monkeypatch):
    def concurrent(image, job, check=False):
        with h.registry(plan) as states:
            tree = Path(states["demo"].gates[0].worktree)
        (tree / "a1.txt").write_text("human")
        return b'{"files":{"a1.txt":"builder"}}'

    monkeypatch.setattr(isolated, "run", concurrent)
    assert h.main([*RUN, "--limit", "1"]) == 1
    with h.registry(plan) as states:
        tree = Path(states["demo"].gates[0].worktree)
        assert (tree / "a1.txt").read_text() == "human"
    assert h.main([*RUN, "--limit", "1"]) == 1
    assert (tree / "a1.txt").read_text() == "human"


def test_restart_at_checkpoint_then_repair(plan, monkeypatch):
    calls = []
    checks = iter([124, 1, 0, 0, 0, 0])

    def worker(image, job, check=False):
        if check:
            code = next(checks)
            if code == 124:
                raise subprocess.TimeoutExpired("check", 1)
            if code:
                raise subprocess.CalledProcessError(code, "check")
            return b""
        if image == "worker":
            calls.append(job)
            return json.dumps({"files": {name: "fixed" for name in job["files"]}}).encode()
        return json.dumps(dict(result="pass", digest=job["digest"], reason="fixed")).encode()

    monkeypatch.setattr(isolated, "run", worker)
    assert h.main([*RUN, "--limit", "1"]) == 1
    with h.registry(plan) as states:
        g = states["demo"].gates[0]
        assert g.pending_check
        path = Path(g.worktree) / "a1.txt"
    path.write_text("drift")
    assert h.main([*RUN, "--limit", "1"]) == 1
    assert len(calls) == 1
    path.write_text("fixed")
    assert not h.main([*RUN, "--limit", "1"])
    assert len(calls) == 3 and "Verification failed" in calls[1]["prompt"]
