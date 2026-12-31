"""Exercise shared overnight limits with real Git worktrees and synthetic adapters."""

import json
import shlex
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.agents import isolated, registry
from scripts.agents import task_harness as h
from tests.python.test_task_harness import git, run, spawn
from tests.python.test_task_harness import repo as repo

RUN = ["run", "night", "--builder", "builder", "--checker", "checker", "--reviewer", "reviewer"]
DISPATCH = ["dispatch", "night", "plan.md", "--limit", "1"]


def cutoff(seconds=3600):
    return datetime.fromtimestamp(time.time() + seconds, UTC).isoformat(timespec="seconds")


@pytest.fixture
def night(repo, monkeypatch):
    monkeypatch.chdir(repo)
    monkeypatch.setenv("PYTHONPATH", str(Path(__file__).resolve().parents[2]))
    names = ["docs/help.md", "tests/python/test_sum.py", "js/utils/date.js"]
    (repo / "plan.md").write_text(
        "".join(
            f"### Work Order {n}: Update\n- **Files:** {name}\n- **Change:** Add one\n"
            f"- **Accept:** One appears\n- **Verify:** grep one {name}\n"
            for n, name in enumerate(names, 1)
        )
    )
    assert run(repo, "init", "night", "plan.md") == 0
    monkeypatch.setattr(isolated, "identity", lambda image: image)
    return repo


def enable(root, *extra):
    assert run(root, "overnight", "night", "--until", cutoff(), *extra) == 0


def state(root):
    return registry.snapshot(root)["night"]


def test_shared_ceiling(night, capsys):
    enable(night, "--max-active", "1")
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: spawn(night, *DISPATCH), range(2)))
    assert all(result.returncode == 0 for result in results)
    assert sum(bool(result.stdout) for result in results) == 1
    a, b, c = state(night).gates
    assert (a.status, b.status, c.status) == ("IN_PROGRESS", "PENDING", "PENDING")
    assert run(Path(a.worktree), "start", "night", "2") == 1
    assert run(night, "current", "night") == 1
    assert h.main(RUN) == 1
    assert run(night, "overnight", "night", "--until", cutoff()) == 1
    capsys.readouterr()
    assert run(night, *DISPATCH) == 0
    assert not capsys.readouterr().out
    assert run(night, "release", "night", "1", "--token", a.token, "--reason", "defer") == 0
    assert run(night, "start", "night", "2") == 0
    assert state(night).gate(2).status == "IN_PROGRESS"


@pytest.mark.parametrize(
    "options",
    [
        ["--until", "2032-12-17T16:30:00"],
        ["--until", "2000-01-01T00:00:00Z"],
        ["--until", "invalid"],
        ["--until", cutoff(), "--minutes", "0"],
        ["--until", cutoff(), "--max-active", "5"],
        ["--stop"],
        ["--resume"],
    ],
)
def test_invalid_limits(night, options):
    assert run(night, "overnight", "night", *options) == 1
    assert state(night).window is None
    assert run(night, "digest", "night") == 1


@pytest.mark.parametrize(
    "path", ["scripts/agents/review.py", "data/a.json", "index.html", "docs/thesis/X.md"]
)
def test_pilot_exclusions(night, path):
    with h.registry(night) as states:
        states["night"].gate(2).files = [path]
    assert run(night, "overnight", "night", "--until", cutoff()) == 1
    assert state(night).window is None
    assert run(night, *DISPATCH) == 0
    assert run(night, *DISPATCH) == 0
    assert state(night).gate(2).status == "IN_PROGRESS"


def test_renew_release_retry_and_recover_preserve_deadline(night, monkeypatch, capsys):
    start = int(time.time())
    monkeypatch.setattr(time, "time", lambda: start)
    enable(night, "--minutes", "1")
    assert run(night, *DISPATCH) == 0
    plan = state(night)
    g = plan.gate(1)
    assert plan.window.deadline(g) == g.started + 60
    capsys.readouterr()
    assert run(night, "render-worker-prompt", "night") == 0
    assert str(plan.window.deadline(g)) in capsys.readouterr().out
    monkeypatch.setattr(time, "time", lambda: g.started + 45)
    assert run(night, "renew", "night", "--token", g.token) == 0
    assert run(night, "release", "night", "--token", g.token, "--reason", "retry") == 0
    assert run(night, *DISPATCH) == 0
    retry = state(night).gate(1)
    assert retry.token != g.token
    assert plan.window == state(night).window
    monkeypatch.setattr(time, "time", lambda: g.started + 60)
    assert run(night, "renew", "night", "--token", retry.token) == 1
    assert run(night, "overnight", "night", "--resume") == 1
    capsys.readouterr()
    assert run(night, "status", "night") == 0
    first = json.loads(capsys.readouterr().out)[0]
    assert first["mode"] == "paused" and "time budget" in first["blocked"]
    assert run(night, "verify-all", "night") == 1
    assert run(night, "recover", "night") == 1
    monkeypatch.setattr(time, "time", lambda: retry.expires)
    assert run(night, "recover", "night") == 0
    assert run(night, *DISPATCH) == 1
    assert run(night, "overnight", "night", "--resume", "--until", cutoff()) == 0
    assert run(night, *DISPATCH) == 0


def edit(g, text="one\n"):
    dest = Path(g.worktree) / g.files[0]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    return dest


def handoff(g):
    return run(
        Path(g.worktree), "handoff", "night", str(g.number), "--check", *shlex.split(g.verification)
    )


def test_stop_and_resume_dirty_host(night, capsys):
    enable(night)
    assert run(night, *DISPATCH) == 0
    g = state(night).gate(1)
    path = edit(g)
    assert run(night, "overnight", "night", "--stop", "--until", cutoff()) == 1
    assert run(night, "overnight", "night", "--stop") == 0
    assert run(night, *DISPATCH) == 1
    assert handoff(g) == 1
    assert run(night, "renew", "night", "--token", g.token) == 1
    assert run(night, "start", "other", "--files", g.files[0], "--verify", g.verification) == 1
    assert run(night, "session") == 0
    assert "paused" in capsys.readouterr().out
    assert path.read_text() == "one\n" and state(night).gate(1) == g
    assert run(night, "overnight", "night", "--resume") == 0
    assert handoff(g) == 0
    submitted = state(night).gate(1)
    assert submitted.status == "REVIEW" and not submitted.approval
    assert run(night, *DISPATCH) == 0
    assert (
        run(
            night,
            "verdict",
            "night",
            "--result",
            "repair",
            "--reviewer",
            "other",
            "--digest",
            submitted.digest,
            "--reason",
            "add test",
        )
        == 1
    )
    assert state(night).gate(1) == submitted


def answer(image, job, check=False):
    if check:
        return b""
    if image == "builder":
        return json.dumps(
            dict(files={f: "one\n" for f in job["files"]}, approach="Added one")
        ).encode()
    return json.dumps(dict(result="pass", reason="fixture", digest=job["digest"])).encode()


@pytest.mark.parametrize("phase", ["builder", "checker", "reviewer"])
def test_pause_in_flight_and_resume_same_phase(night, phase, monkeypatch):
    enable(night)
    calls = []

    def pause(image, job, check=False):
        calls.append(image)
        if image == phase and calls.count(phase) == 1:
            assert run(night, "overnight", "night", "--stop") == 0
            raise h.wt.Paused("Stop requested")
        return answer(image, job, check)

    monkeypatch.setattr(isolated, "run", pause)
    assert h.main(RUN) == 1
    saved = state(night).gate(1)
    assert saved.failures == 0 and saved.attempts == int(phase != "builder")
    assert bool(saved.pending_check) == (phase == "checker")
    assert bool(saved.digest) == (phase == "reviewer")
    assert not saved.session
    path = night / ".git/fund-agents/night.morning.json"
    report = json.loads(path.read_text())
    assert report["stopped"] and len(report["blocked"]) == 3
    assert saved.token not in path.read_text()
    assert path.stat().st_mode & 0o077 == 0
    assert h.main(RUN) == 1
    assert calls.count(phase) == 1
    assert run(night, "overnight", "night", "--resume") == 0
    start = len(calls)
    assert h.main(RUN) == 0
    assert calls[start] == phase
    assert all(g.session and g.status == "REVIEW" for g in state(night).gates)
    assert all(g.attempts == 1 for g in state(night).gates)
    report = json.loads(path.read_text())
    assert not report["stopped"] and not report["blocked"]
    assert report["measurements"]["defect_rate"] is None
    assert report["measurements"]["cost_per_verified"] is None
    assert report["completed_prs"] == {}
    assert run(night, "verify-all", "night") == 1


def test_deadline_while_running(night, monkeypatch):
    enable(night)
    end = state(night).window.until

    def late(image, job, check=False):
        monkeypatch.setattr(time, "time", lambda: end)
        return answer(image, job, check)

    monkeypatch.setattr(isolated, "run", late)
    assert h.main(RUN) == 1
    g = state(night).gate(1)
    assert not (Path(g.worktree) / g.files[0]).exists()
    assert run(night, "start", "night", "2") == 1
    assert run(night, "overnight", "night", "--resume") == 1
    assert run(night, "overnight", "night", "--resume", "--until", cutoff()) == 0
    assert state(night).gate(1).expires == g.expires


@pytest.mark.parametrize("operation", ["stop", "release"])
def test_live_check_is_interrupted(night, operation):
    with h.registry(night) as states:
        states["night"].gate(1).verification = shlex.join(
            ["python3", "-c", "import time; open('started', 'w').close(); time.sleep(30)"]
        )
    enable(night)
    assert run(night, *DISPATCH) == 0
    g = state(night).gate(1)
    path = edit(g)
    marker = Path(g.worktree) / "started"
    with ThreadPoolExecutor() as pool:
        result = pool.submit(handoff, g)
        for _ in range(200):
            if marker.exists() or result.done():
                break
            time.sleep(0.02)
        if operation == "stop":
            assert run(night, "overnight", "night", "--stop") == 0
        else:
            assert run(night, "release", "night", "--token", g.token, "--reason", "defer") == 0
            assert run(night, "start", "night", "2") == 0
        assert marker.exists() and result.result(timeout=5) == 1
    assert state(night).gate(1).failures == 0
    assert state(night).gate(1).status == ("IN_PROGRESS" if operation == "stop" else "PENDING")
    assert path.read_text() == "one\n"


def test_digest_delivery_evidence_and_redaction(night, capsys):
    enable(night)
    assert run(night, *DISPATCH) == 0
    g = state(night).gate(1)
    edit(g)
    assert handoff(g) == 0
    target = night / g.files[0]
    target.parent.mkdir()
    target.write_text("one\n")
    git(night, "add", g.files[0])
    git(night, "commit", "-m", "docs(example): add one (#789)")
    sha = git(night, "rev-parse", "HEAD")
    assert run(night, "record-commit", "night", "1", sha) == 0
    assert (
        run(
            night,
            "outcome",
            "night",
            "1",
            "--result",
            "defect",
            "--minutes",
            "7",
            "--cost",
            "0.50",
            "--evidence",
            "private probe",
        )
        == 0
    )
    with h.registry(night) as states:
        item = states["night"].gate(1)
        item.approach = "My private token"
        item.notes = "sensitive instructions"
    capsys.readouterr()
    assert run(night, "digest", "night") == 0
    raw = capsys.readouterr().out
    assert all(key not in raw for key in [g.token, "private", "sensitive", "grep one"])
    report = json.loads(raw)
    assert report["completed_prs"] == {sha: 789}
    assert report["measurements"]["minutes_per_delivery"] == 7
    assert report["measurements"]["defect_rate"] == 1
    assert report["orders"][0]["verified"]
    assert report["orders"][0]["cost"] == 0.5


def test_late_review_cannot_restart_after_stop(night, monkeypatch):
    enable(night)

    def interrupt(image, job, check=False):
        if image == "reviewer":
            assert run(night, "overnight", "night", "--stop") == 0
            assert run(night, "overnight", "night", "--resume") == 0
        return answer(image, job, check)

    monkeypatch.setattr(isolated, "run", interrupt)
    assert h.main(RUN) == 1
    g = state(night).gate(1)
    assert g.status == "REVIEW" and g.digest and not g.session
    assert run(night, "overnight", "night", "--resume", "--until", cutoff()) == 1
    assert run(night, "start", "night", "2") == 1
    monkeypatch.setattr(isolated, "run", answer)
    assert h.main(RUN) == 0
    assert state(night).gate(1).session


def test_reopening_does_not_expand_pilot(night):
    with h.registry(night) as states:
        gate = states["night"].gate(3)
        gate.status = "SKIPPED"
        gate.files = ["scripts/agents/review.py"]
    enable(night)
    assert run(night, "reopen", "night", "3") == 1
    assert state(night).gate(3).status == "SKIPPED"


def test_failure_and_stale_token(night):
    from scripts.agents import overnight

    enable(night)
    assert run(night, *DISPATCH) == 0
    plan = state(night)
    g = plan.gate(1)
    edit(g, "two\n")
    assert handoff(g) == 1
    assert state(night).gate(1).failures == 1
    with pytest.raises(h.wt.Paused, match="assignment changed"), overnight.watch(night, plan, g):
        assert run(night, "release", "night", "--token", g.token, "--reason", "replace") == 0


def test_interrupted_container_cleanup(monkeypatch):
    calls = []

    def stop(*args, **kwargs):
        raise h.wt.Paused("Stopped")

    monkeypatch.setattr(h.wt, "run_checked", stop)
    monkeypatch.setattr(isolated.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    with pytest.raises(h.wt.Paused):
        isolated._launch("test-container", "test-image", b"{}", check=False)
    assert calls == [["docker", "rm", "-f", "test-container"]]


def test_exhausted_lease_requires_inspection(night, capsys):
    enable(night, "--minutes", "90")
    assert run(night, *DISPATCH) == 0
    with h.registry(night) as states:
        states["night"].gate(1).expires = 1
    assert run(night, *DISPATCH) == 0
    capsys.readouterr()
    assert run(night, "digest", "night") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["decisions"][0]["reason"] == "Inspect the lease and recover explicitly"
    assert state(night).gate(2).status == "PENDING"


def test_slow_reader_receives_all_input():
    import sys

    command = [
        sys.executable,
        "-c",
        "import sys,time;time.sleep(.8);assert len(sys.stdin.buffer.read()) == 900000",
    ]
    with h.wt.monitor(lambda: 10.0):
        h.wt.run_checked(command, input=b"x" * 900000, timeout=5)


def test_legacy_reader_and_interleaved_writer(night):
    import sqlite3

    enable(night)
    with registry.database(night) as db:
        raw = db.execute("SELECT payload FROM tasks WHERE name='night'").fetchone()[0]
        assert "window" not in json.loads(raw)
        with pytest.raises(sqlite3.IntegrityError, match="overnight"):
            db.execute("INSERT OR REPLACE INTO tasks VALUES ('night', ?)", (raw,))
        db.execute(
            "INSERT OR REPLACE INTO tasks VALUES ('other', ?)",
            (raw.replace('"task_id": "night"', '"task_id": "other"'),),
        )
    assert registry.snapshot(night)["other"].window is None
    assert state(night).window.max_active == 1


def test_strict_enrolled_files(night):
    enable(night)
    assert run(night, *DISPATCH) == 0
    g = state(night).gate(1)
    child = Path(g.worktree) / g.files[0] / "chart.svg"
    child.parent.mkdir(parents=True)
    child.write_text("one")
    with h.registry(night) as states:
        states["night"].gate(1).verification = f"grep one {g.files[0]}/chart.svg"
    assert handoff(state(night).gate(1)) == 1
    assert state(night).gate(1).failures == 0
    assert state(night).gate(1).status == "IN_PROGRESS"


def test_stop_during_managed_checkout(night, monkeypatch):
    import os

    enable(night)
    marker = night.parent / "checkout-started"
    hook = night / ".git/hooks/post-checkout"
    hook.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(marker))}\nsleep 10\n")
    os.chmod(hook, 0o700)
    monkeypatch.setattr(isolated, "run", answer)
    with ThreadPoolExecutor() as pool:
        result = pool.submit(h.main, RUN)
        for _ in range(200):
            if marker.exists() or result.done():
                break
            time.sleep(0.02)
        start = time.monotonic()
        assert marker.exists()
        assert run(night, "overnight", "night", "--stop") == 0
        assert result.result(timeout=4) == 1
        assert time.monotonic() - start < 5
    assert state(night).gate(1).attempts == 0


def test_expired_managed_checkpoint_requires_exact_inspected_recovery(night, monkeypatch):
    enable(night)

    def pause(image, job, check=False):
        if check:
            assert run(night, "overnight", "night", "--stop") == 0
            raise h.wt.Paused("Stop requested")
        return answer(image, job, check)

    monkeypatch.setattr(isolated, "run", pause)
    assert h.main(RUN) == 1
    g = state(night).gate(1)
    assert g.pending_check
    monkeypatch.setattr(time, "time", lambda: g.expires + 5)
    assert run(night, "overnight", "night", "--resume", "--until", cutoff()) == 0
    assert h.main(RUN) == 1
    assert run(night, "recover", "night", "1", "--checkpoint", "wrong") == 1
    edit(g, "drift")
    assert run(night, "recover", "night", "1", "--checkpoint", g.pending_check) == 1
    edit(g)
    assert run(night, "recover", "night", "1", "--checkpoint", g.pending_check) == 0
    renewed = state(night).gate(1)
    assert renewed.worktree == g.worktree and renewed.token != g.token
    assert run(night, "renew", "night", "--token", g.token) == 1
    called = []

    def resume(image, job, check=False):
        called.append(image)
        return answer(image, job, check)

    monkeypatch.setattr(isolated, "run", resume)
    assert h.main(RUN) == 0
    assert called[0] == "checker" and called.count("builder") == 2
    assert state(night).gate(1).digest == g.pending_check
