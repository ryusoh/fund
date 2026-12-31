"""Shared task snapshots and append-only observations, compatible with v1 writers."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator

from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem, TaskState, Window

ACTIVE = {"IN_PROGRESS", "REVIEW", "ESCALATED"}
States = dict[str, TaskState]


def initialize(db: sqlite3.Connection) -> None:
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, 1):
        raise ValueError("Unsupported task database version")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='overnight_windows'").fetchone():
        return
    db.execute("BEGIN IMMEDIATE")
    db.execute("CREATE TABLE IF NOT EXISTS tasks(name TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    db.execute("PRAGMA user_version=1")
    db.execute("CREATE TABLE IF NOT EXISTS open_tasks(name TEXT PRIMARY KEY)")
    # Legacy writers use INSERT OR REPLACE. Maintain the active index in SQLite.
    db.execute("""CREATE VIEW IF NOT EXISTS pending_tasks AS
        SELECT name FROM tasks WHERE EXISTS(
        SELECT 1 FROM json_each(payload,'$.gates')
        WHERE json_extract(value,'$.status') NOT IN ('DONE','SKIPPED'))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS track_insert AFTER INSERT ON tasks BEGIN
        DELETE FROM open_tasks WHERE name=new.name;
        INSERT INTO open_tasks SELECT name FROM pending_tasks WHERE name=new.name;
        END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS track_update AFTER UPDATE ON tasks BEGIN
        DELETE FROM open_tasks WHERE name=old.name;
        INSERT INTO open_tasks SELECT name FROM pending_tasks WHERE name=new.name;
        END""")
    db.execute("INSERT OR IGNORE INTO open_tasks SELECT name FROM pending_tasks")
    db.execute("""CREATE TABLE IF NOT EXISTS observations(
        sequence INTEGER PRIMARY KEY, observed REAL NOT NULL,
        kind TEXT NOT NULL, identity TEXT UNIQUE, payload TEXT NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS by_kind ON observations(kind,sequence)")
    # Old checkouts can read every plan and update ordinary tasks. Their
    # INSERT OR REPLACE must never replace an assignment with an active window.
    db.execute(
        "CREATE TABLE IF NOT EXISTS overnight_windows(name TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    db.execute("""CREATE TRIGGER IF NOT EXISTS enrolled_plan BEFORE INSERT ON tasks
        WHEN EXISTS (SELECT 1 FROM overnight_windows WHERE name=new.name)
        BEGIN SELECT RAISE(ABORT, 'Use a current harness for overnight work'); END""")
    db.commit()


@contextmanager
def database(repo: Path) -> Iterator[sqlite3.Connection]:
    directory = wt.common(repo) / "fund-agents"
    directory.mkdir(exist_ok=True)
    with closing(sqlite3.connect(directory / "registry.sqlite3", timeout=15)) as db, db:
        initialize(db)
        yield db


def append(
    db: sqlite3.Connection, kind: str, payload: dict[str, Any], key: str | None = None
) -> None:
    db.execute(
        "INSERT INTO observations(observed,kind,identity,payload) VALUES (?,?,?,?) ON CONFLICT(identity) DO NOTHING",
        (time.time(), kind, key, json.dumps(payload, allow_nan=False)),
    )


def events(repo: Path) -> list[dict[str, Any]]:
    with database(repo) as db:
        return [
            dict(json.loads(raw), kind=kind, observed=ts, sequence=seq)
            for seq, ts, kind, raw in db.execute(
                "SELECT sequence,observed,kind,payload FROM observations ORDER BY sequence"
            )
        ]


def pauses(repo: Path) -> dict[str, dict[str, str]]:
    """Only show interruptions since the last assignment change on that branch."""
    with database(repo) as db:
        records = db.execute("""
            WITH latest AS (
                SELECT max(sequence) FROM observations
                WHERE kind IN ('assignment','pause')
                GROUP BY json_extract(payload,'$.branch')
            )
            SELECT payload FROM observations WHERE kind='pause'
            AND sequence IN (SELECT * FROM latest)
        """)
        return {p["branch"]: p for (raw,) in records if (p := json.loads(raw))["branch"]}


@lru_cache(maxsize=1)
def harness_version() -> str:
    root = Path(__file__).resolve().parents[2]
    digest = hashlib.sha256()
    for pattern in (
        "AGENTS.md",
        "scripts/agents/*.py",
        ".agents/skills/*/SKILL.md",
        ".agents/agents/*.md",
        ".agents/rules/*.md",
        ".agents/*.json",
    ):
        for path in sorted(root.glob(pattern)):
            digest.update(str(path.relative_to(root)).encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _record(db: sqlite3.Connection, task: TaskState, old: str, meta: dict[str, Any]) -> None:
    previous = {g["number"]: g for g in json.loads(old)["gates"]} if old else {}
    for gate in task.gates:
        fields = asdict(gate)
        prior = previous.get(gate.number, {})
        if fields == {"findings": [], **prior}:
            continue
        data = {
            key: fields[key]
            for key in (
                "number",
                "status",
                "base",
                "branch",
                "digest",
                "risk",
                "started",
                "submitted",
                "finished",
                "failures",
                "repairs",
                "collisions",
                "attempts",
                "commit",
                "outcome",
                "minutes",
                "cost",
                "false_positives",
                "builder_image",
                "reviewer_image",
                "checker",
            )
        }
        data.update(
            task=task.task_id,
            harness=harness_version(),
            reviewed=bool(gate.reviewer),
            open_findings=sum(not f["resolved"] for f in gate.findings),
            resolved_findings=sum(bool(f["resolved"]) for f in gate.findings),
            approved=bool(gate.approval),
            previous=prior.get("status"),
        )
        if "observation" in meta:
            data["observation"] = meta["observation"]
        if gate.token and gate.token != prior.get("token"):
            data["reclaimed"] = bool(prior.get("token"))
            for key in ("model", "reasoning", "strategy"):
                data[key] = meta.get(key) or os.environ.get("FUND_AGENT_" + key.upper()) or None
        append(db, "assignment", data)


def _read(db: sqlite3.Connection, active: bool, task: str | None) -> dict[str, str]:
    if not active:
        return dict(db.execute("SELECT name,payload FROM tasks"))
    return dict(
        db.execute(
            """SELECT name,payload FROM tasks WHERE name IN (SELECT name FROM open_tasks)
           UNION SELECT name,payload FROM tasks WHERE name=?""",
            (task,),
        )
    )


def _decode(rows: dict[str, str], windows: dict[str, str]) -> States:
    states = {}
    for name, raw in rows.items():
        record = json.loads(raw)
        record["gates"] = [GateItem(**g) for g in record["gates"]]
        if name in windows:
            record["window"] = Window(**json.loads(windows[name]))
        state = TaskState(**record)
        if state.task_id != name or not state.gates:
            raise ValueError("Invalid task record")
        states[name] = state
    return states


def snapshot(repo: Path, *, active: bool = False, task: str | None = None) -> States:
    with database(repo) as db:
        db.execute("BEGIN")
        rows = _read(db, active, task)
        windows = dict(db.execute("SELECT name,payload FROM overnight_windows"))
    return _decode(rows, windows)


@contextmanager
def registry(
    repo: Path, *, task: str | None = None, meta: dict[str, Any] | None = None
) -> Iterator[States]:
    """Reserve conflicting scopes atomically. A named transaction excludes archived peers."""
    with database(repo) as db:
        db.execute("BEGIN IMMEDIATE")
        original = _read(db, task is not None, task)
        windows = dict(db.execute("SELECT name,payload FROM overnight_windows"))
        states = _decode(original, windows)
        yield states
        for name, state in states.items():
            record = asdict(state)
            window = record.pop("window")
            # Do not migrate unmodified legacy orders when another task changes.
            for gate in record["gates"]:
                if not gate["findings"]:
                    del gate["findings"]
            payload = json.dumps(record)
            if payload != original.get(name):
                if name in windows:
                    db.execute("UPDATE tasks SET payload=? WHERE name=?", (payload, name))
                else:
                    db.execute("INSERT OR REPLACE INTO tasks VALUES (?,?)", (name, payload))
                _record(db, state, original.get(name, ""), meta or {})
            if window and (encoded := json.dumps(window)) != windows.get(name):
                db.execute("INSERT OR REPLACE INTO overnight_windows VALUES (?,?)", (name, encoded))
                if window["revision"] != json.loads(windows.get(name, "{}")).get("revision"):
                    append(db, "window", dict(task=name, **window))
