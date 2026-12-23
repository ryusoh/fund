"""Paired host experiments preserve incomplete and failed attempts."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.agents import experiments as exp
from scripts.agents import registry
from tests.python import test_task_harness as fixtures

repo = fixtures.repo
run = fixtures.run

CREATE = [
    "experiment",
    "create",
    "pilot",
    "--baseline",
    "old",
    "--candidate",
    "new",
    "--baseline-ref",
    "HEAD",
    "--candidate-ref",
    "HEAD",
    "--checker",
    "local",
    "--trials",
    "1",
]


@pytest.fixture
def trial(repo, monkeypatch, capsys):
    monkeypatch.setattr(exp.isolated, "identity", lambda name: "image")
    monkeypatch.setattr(exp.suite, "historical", lambda *args: "source")
    monkeypatch.setattr(exp.suite, "calibrate", lambda *args: None)
    monkeypatch.setattr(
        exp.suite,
        "grade",
        lambda image, phase, files, seed: {"test": files["ledger.py"] == "correct"},
    )

    def call(*args):
        capsys.readouterr()
        assert run(repo, "experiment", *args) == 0
        return json.loads(capsys.readouterr().out)

    return call


def test_pinned_experiment_and_resume(repo, trial, monkeypatch):
    # Equal durations isolate resume and abandonment from resource regressions.
    now = 0
    monkeypatch.setattr(exp, "time", SimpleNamespace(time=lambda: now))
    assert trial("calibrate", "demo", "--checker", "local")["calibrated"]
    assert trial(*CREATE[1:])["trials"] == 1
    assert run(repo, *CREATE) == 1
    assert run(repo, "experiment", "score", "pilot") == 1
    for i in range(6):
        info = trial("next", "pilot")
        now += 1
        assert trial("next", "pilot") == info
        now += 1
        workspace = Path(info["workspace"])
        assert (workspace / "ledger.py").read_text() == ("correct" if i > 3 else "")
        if i == 3:
            (workspace / "ledger.py").write_text("correct")
        job = ["submit", "pilot", "--job", info["job"]]
        assert run(repo, "experiment", *job, "--cost", "nan") == 1
        if i == 1:
            (workspace / "stray").touch()
            assert run(repo, "experiment", *job) == 1
            job.append("--abandoned")
        assert trial(*job)["remaining"] == 5 - i
        assert run(repo, "experiment", *job) == 1
        (workspace / "ledger.py").write_text("later edit")
    assert trial("next", "pilot") == {"complete": True}
    result = trial("score", "pilot")
    assert result["gained"] == 3 and result["recommendation"] == "hold"
    assert result["totals"]["baseline"]["abandoned"] == 1
    assert all(result["totals"][arm]["seconds"] == 6 for arm in exp.ARMS)
    assert trial("score", "pilot") == result
    assert len(registry.events(repo)) == 1
    record = workspace.parent / "submission-0.json"
    entry = json.loads(record.read_text())
    entry["files"]["ledger.py"] = "forged"
    record.write_text(json.dumps(entry))
    assert run(repo, "experiment", "score", "pilot") == 1


def test_invalid_configuration(repo, trial, monkeypatch):
    for args in (
        ["next", "../x"],
        ["create", "job"],
        ["create", "job", "--checker", "test"],
        [*CREATE[1:], "--candidate", "old"],
    ):
        assert run(repo, "experiment", *args) == 1
    trial(*CREATE[1:])
    assert run(repo, "experiment", "submit", "pilot", "--job", "other") == 1
    monkeypatch.setattr(exp, "version", lambda: "new")
    assert run(repo, "experiment", "next", "pilot") == 1


def test_comparison_guardrails():
    scores = [
        dict(
            arm=arm,
            trial=i,
            phase=0,
            checks={"x": True},
            seconds=2,
            minutes=0,
            cost=1 if arm == "candidate" else 2,
            abandoned=False,
        )
        for i in range(6)
        for arm in exp.ARMS
    ]

    def verdict():
        return exp.summarize(scores)["recommendation"]

    assert verdict() == "review"
    scores[-1]["seconds"] = 3
    assert verdict() == "review"
    scores[-1]["seconds"] = 5
    assert verdict() == "hold"
    scores[-1]["seconds"] = 2
    scores[-1]["minutes"] = 3
    assert verdict() == "hold"
    scores[-1]["minutes"] = None
    assert verdict() == "hold"
    scores[-1]["cost"] = 1000
    assert verdict() == "hold"
    scores[-1]["cost"] = 1
    scores[-1]["checks"]["x"] = False
    assert verdict() == "rollback"
    assert exp.jobs({"seeds": [1, 2]})[6] == (1, "candidate", 0)


def test_interrupted_workspace_and_timer(repo, trial, monkeypatch):
    trial(*CREATE[1:])
    directory = repo / ".git/fund-agents/experiments/pilot/0-baseline-0"
    directory.symlink_to(repo, target_is_directory=True)
    assert run(repo, "experiment", "next", "pilot") == 1
    directory.unlink()
    directory.mkdir()
    old = directory / "ledger.py"
    old.write_text("unfinished")
    assert run(repo, "experiment", "next", "pilot") == 1
    assert old.read_text() == "unfinished"
    old.unlink()
    job = trial("next", "pilot")
    monkeypatch.setattr(exp.time, "time", lambda: 0)
    assert run(repo, "experiment", "submit", "pilot", "--job", job["job"]) == 1


def test_interrupted_grading_resumes_at_failed_launch(repo, trial, monkeypatch):
    import subprocess
    from unittest.mock import Mock

    create = ["cycle", *CREATE[2:]]
    job = trial(*create)
    for _ in range(5):
        job = trial("cycle", "pilot", "--job", job["job"])
    launch = Mock(
        side_effect=[b"false", subprocess.TimeoutExpired("docker", 120), *([b"true"] * 5)]
    )
    monkeypatch.setattr(exp.isolated, "run", launch)

    def grade(image, phase, files, seed):
        return {"python": exp.suite.matches(image, files, ["python3"], True)}

    monkeypatch.setattr(exp.suite, "grade", grade)
    assert run(repo, "experiment", "cycle", "pilot", "--job", job["job"]) == 1
    result = trial("cycle", "pilot")
    assert result["gained"] == 1 and not result["scores"][0]["checks"]["python"]
    assert trial("cycle", "pilot") == result
    assert launch.call_count == 7
    assert run(repo, "experiment", "cycle", "pilot", "--candidate", "replacement") == 1
    assert trial("audit", "HEAD")["revision"] == result["plan"]["base"]
