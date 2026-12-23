"""Active task indexing, read-only snapshots and exact dependency checks."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, replace

import pytest

from scripts.agents import registry
from scripts.agents import task_harness as h
from scripts.agents.work_orders import GateItem, TaskState
from tests.python import test_task_harness as fixtures

repo = fixtures.repo
run = fixtures.run


def example(name="job"):
    return TaskState(name, "", [GateItem(1, "job", ["file"], "true", "")])


def test_legacy_import_and_writes(repo, capsys, monkeypatch):
    folder = repo / ".git/fund-agents"
    folder.mkdir()
    with closing(sqlite3.connect(folder / "registry.sqlite3")) as db, db:
        db.execute("CREATE TABLE tasks(name TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("PRAGMA user_version=1")
        tasks = [example(f"job{i}") for i in range(100)]
        for task in tasks:
            task.gates[0].status = "DONE"
            db.execute("INSERT INTO tasks VALUES (?,?)", (task.task_id, json.dumps(asdict(task))))
    assert registry.snapshot(repo, active=True) == {}
    with registry.database(repo) as db:
        task = tasks[0]
        task.gates[0].status = "IN_PROGRESS"
        raw = json.dumps(asdict(task))
        db.execute("INSERT OR REPLACE INTO tasks VALUES (?,?)", (task.task_id, raw))
    assert list(registry.snapshot(repo, active=True)) == ["job0"]

    def invalid(*args):
        raise ValueError("No verified evidence")

    monkeypatch.setattr(h.wt, "verify_commit", invalid)
    with registry.database(repo) as db:
        db.execute("BEGIN IMMEDIATE")
        assert run(repo, "status") == 0
        rows = json.loads(capsys.readouterr().out)
        assert len(rows) == 1 and rows[0]["task"] == "job0" and "token" not in rows[0]
        assert run(repo, "status", "--all") == 0
        assert len(json.loads(capsys.readouterr().out)) == 100
        assert run(repo, "status", "job1") == 0
        assert json.loads(capsys.readouterr().out)[0]["task"] == "job1"
        assert run(repo, "session") == 0
    assert run(repo, "verify-all", "job1") == 1
    with registry.database(repo) as db:
        db.execute(
            "UPDATE tasks SET payload=? WHERE name='job0'",
            (json.dumps(asdict(tasks[1])).replace("job1", "job0"),),
        )
    assert not registry.snapshot(repo, active=True)
    assert run(repo, "start", "job1", "--files", "x", "--verify", "true") == 1


def test_skips_cannot_unblock_dependencies(repo, capsys, monkeypatch):
    task = example()
    gate = task.gates[0]
    gate.status = "SKIPPED"
    task.gates.append(replace(gate, status="PENDING", depends=[1], number=2))
    with registry.registry(repo) as states:
        states["job"] = task
    assert run(repo, "current", "job") == 1
    assert run(repo, "start", "job", "2") == 1
    assert run(repo, "status", "job") == 0
    assert "Waiting for [1]" in capsys.readouterr().out
    with registry.registry(repo) as states:
        states["job"].gate(1).status = "DONE"
    assert run(repo, "start", "job", "2") == 1
    verified = []
    monkeypatch.setattr(h.wt, "verify_commit", lambda repo, g, branch: verified.append(g.number))
    assert run(repo, "start", "job", "2") == 0
    assert verified and set(verified) == {1}


def test_atomic_events_and_invalid_registry(repo):
    with pytest.raises(RuntimeError), registry.registry(repo) as states:
        states["job"] = example()
        raise RuntimeError()
    assert not registry.events(repo) and not registry.snapshot(repo)
    with registry.database(repo) as db:
        db.execute("INSERT INTO tasks VALUES ('wrong',?)", (json.dumps(asdict(example())),))
    with pytest.raises(ValueError, match="Invalid task"):
        registry.snapshot(repo)
    with registry.database(repo) as db:
        db.execute("PRAGMA user_version=5")
    with pytest.raises(ValueError, match="Unsupported"):
        registry.snapshot(repo)
