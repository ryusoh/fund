"""Coordinate local writers across linked worktrees. Run bin/agent --help."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import secrets
import shlex
import socket
import sqlite3
import subprocess
import sys
import time
from contextlib import closing, contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from typing import Iterator

from scripts.agents import worktrees as wt
from scripts.agents.work_orders import (
    GateItem,
    TaskState,
    parse_work_orders,
    render_worker_prompt,
    scope,
)

LEASE = 3600
ACTIVE = {"IN_PROGRESS", "REVIEW"}


@contextmanager
def registry(repo: Path) -> Iterator[dict[str, TaskState]]:
    """Read and update the registry under a single cross-process write reservation."""
    directory = wt.common(repo) / "fund-agents"
    directory.mkdir(exist_ok=True)
    with closing(sqlite3.connect(directory / "registry.sqlite3", timeout=15)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            db.execute("CREATE TABLE tasks(name TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("PRAGMA user_version=1")
        elif version != 1:
            raise ValueError("Unsupported task database version")
        states = {}
        original = dict(db.execute("SELECT name,payload FROM tasks"))
        for name, raw in original.items():
            record = json.loads(raw)
            record["gates"] = [GateItem(**g) for g in record["gates"]]
            state = TaskState(**record)
            if state.task_id != name or not state.gates:
                raise ValueError("Invalid task record")
            states[name] = state
        yield states
        for name, state in states.items():
            payload = json.dumps(asdict(state))
            if payload != original.get(name):
                db.execute("INSERT OR REPLACE INTO tasks VALUES (?,?)", (name, payload))


def completed(repo: Path, task: TaskState) -> set[int]:
    done = set()
    for g in task.gates:
        if g.status == "DONE":
            wt.verify_commit(repo, g, task.base_branch)
            done.add(g.number)
        elif g.status == "SKIPPED":
            done.add(g.number)
    return done


def blocker(states: dict[str, TaskState], g: GateItem, done: set[int]) -> str:
    if g.status == "IN_PROGRESS" and g.expires <= time.time():
        return "EXPIRED (recover explicitly)"
    if g.status not in ("PENDING", "FAILED"):
        return g.status
    if deps := sorted(set(g.depends) - done):
        return f"Waiting for {deps}"
    for task in states.values():
        for other in task.gates:
            if other.status in ACTIVE and wt.overlaps(g.files, other.files):
                return f"Write conflict with {task.task_id}/{other.number}"
    return ""


def reserve_port(states: dict[str, TaskState]) -> int:
    used = {g.port for task in states.values() for g in task.gates if g.status in ACTIVE}
    while True:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = int(sock.getsockname()[1])
        if port not in used:
            return port


def register(states: dict[str, TaskState], args: argparse.Namespace) -> TaskState:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", args.task):
        raise ValueError("Use a unique lower-case task slug")
    if args.task in states:
        raise ValueError("Task already registered")
    wt.git(args.repo, "check-ref-format", "refs/heads/" + args.base)
    wt.ref(args.repo, "refs/heads/" + args.base)
    if args.command == "init":
        doc = (args.repo / args.doc).resolve()
        task = parse_work_orders(doc.read_text(encoding="utf-8"), str(doc.relative_to(args.repo)))
    else:
        if not args.files or not args.verify.strip():
            raise ValueError("New tasks require --files and --verify")
        order = GateItem(1, args.task, scope(args.files), args.verify, args.task)
        task = TaskState(args.task, "the assignment", [order])
    task.task_id = args.task
    task.base_branch = args.base
    states[args.task] = task
    return task


def claim(states: dict[str, TaskState], task: TaskState, args: argparse.Namespace) -> GateItem:
    g = task.gate(args.gate)
    if problem := blocker(states, g, completed(args.repo, task)):
        raise ValueError(problem)
    if not args.owner.strip():
        raise ValueError("Owner required")
    g.token = secrets.token_hex(16)
    name = f"{task.task_id}-{g.number}-{g.token[:8]}"
    g.branch = "agent/" + name
    primary = wt.common(args.repo).parent
    g.worktree = str(primary.parent / (primary.name + "-worktrees") / name)
    g.base = wt.ref(args.repo, "refs/heads/" + task.base_branch)
    g.port = reserve_port(states)
    g.status = "IN_PROGRESS"
    g.started = int(time.time())
    g.expires = g.started + LEASE
    g.owner = args.owner
    g.notes = g.evidence = ""
    return g


def start(args: argparse.Namespace) -> None:
    with registry(args.repo) as states:
        task = states.get(args.task)
        if task is None:
            task = register(states, args)
        elif args.files or args.verify:
            raise ValueError("Cannot replace an existing plan")
        g = claim(states, task, args)
    try:
        missing = wt.provision(args.repo, g, args.node)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        with registry(args.repo) as states:
            current = states[args.task].gate(args.gate)
            if current.token == g.token and current.status == "IN_PROGRESS":
                current.status = "FAILED"
                current.notes = str(exc)
        raise
    print(json.dumps({**asdict(g), "setup": missing}, indent=2))


def inspect(repo: Path, states: dict[str, TaskState], args: argparse.Namespace) -> int:
    tasks = [states[args.task]] if args.task else list(states.values())
    rows = []
    for task in tasks:
        done = completed(repo, task)
        complete = len(done) == len(task.gates)
        if args.command in ("reconcile", "verify-all"):
            print(f"{task.task_id} {len(done)}/{len(task.gates)} resolved")
            return 0 if complete else 1
        for g in task.gates:
            reason = blocker(states, g, done)
            row = {"task": task.task_id, **asdict(g), "blocked": reason}
            row["age_seconds"] = int(time.time()) - g.started if g.started else 0
            del row["token"], row["body"]
            if args.command == "current" and not reason and g.status == "PENDING":
                print(json.dumps(row))
                return 0
            rows.append(row)
        if args.command == "current":
            print(json.dumps({"status": "ALL_GATES_COMPLETED" if complete else "BLOCKED"}))
            return 0 if complete else 1
    print(json.dumps(rows, indent=2))
    return 0


def require_lease(g: GateItem, args: argparse.Namespace) -> None:
    owner = args.token == g.token if args.token else args.repo == Path(g.worktree)
    if g.status != "IN_PROGRESS" or not owner or g.expires <= time.time():
        raise ValueError("Stale or missing lease")


def handoff(args: argparse.Namespace) -> None:
    with registry(args.repo) as states:
        g = states[args.task].gate(args.gate)
        require_lease(g, args)
    if not args.check:
        raise ValueError("Supply --check followed by a scoped verification command")
    patch = wt.snapshot(g)
    subprocess.run(args.check, cwd=g.worktree, check=True)
    if wt.snapshot(g) != patch:
        raise ValueError("Check changed the patch. Review and rerun the handoff.")
    with registry(args.repo) as states:
        current = states[args.task].gate(args.gate)
        require_lease(current, args)
        path = wt.patch_path(args.repo, current)
        path.write_bytes(patch)
        current.status = "REVIEW"
        current.digest = hashlib.sha256(patch).hexdigest()
        current.evidence = shlex.join(args.check) + " (exit 0)"
    print(path)


def update(task: TaskState, args: argparse.Namespace) -> None:
    g = task.gate(args.gate)
    op = args.command
    if op in ("renew", "release", "fail"):
        require_lease(g, args)
        if op == "renew":
            g.expires = int(time.time()) + LEASE
        else:
            g.status = "FAILED" if op == "fail" else "PENDING"
            g.notes = args.reason
    elif op == "recover":
        if g.status != "IN_PROGRESS" or g.expires > time.time():
            raise ValueError("Only an expired lease can be recovered")
        g.status = "PENDING"
    elif op == "skip":
        if g.status not in ("PENDING", "FAILED") or not args.reason.strip():
            raise ValueError("Skip needs an unclaimed gate and a reason")
        g.status = "SKIPPED"
        g.notes = args.reason
    elif op == "cleanup":
        if g.status != "DONE" or not g.worktree:
            raise ValueError("Only accepted worktrees can be removed")
        wt.verify_commit(args.repo, g, task.base_branch)
        wt.cleanup(args.repo, g)
    elif op == "render-worker-prompt":
        print(render_worker_prompt(task, str(g.number)))
    else:
        if g.status != "REVIEW":
            raise ValueError("A reviewed handoff is required")
        if op == "integrate":
            wt.integrate(args.repo, g, task.base_branch)
        elif op == "reject":
            g.status = "FAILED"
            g.notes = args.reason
        elif op == "record-commit":
            verified = replace(g, commit=args.commit)
            wt.verify_commit(args.repo, verified, task.base_branch)
            g.commit = verified.commit
            g.status = "DONE"


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, default=Path.cwd())
    commands = cli.add_subparsers(dest="command", required=True)
    for name in (
        "init",
        "start",
        "status",
        "current",
        "render-worker-prompt",
        "renew",
        "release",
        "fail",
        "recover",
        "skip",
        "handoff",
        "reject",
        "integrate",
        "record-commit",
        "cleanup",
        "reconcile",
        "verify-all",
    ):
        cmd = commands.add_parser(name)
        cmd.add_argument("task", nargs="?" if name == "status" else None)
        if name not in ("init", "status", "current", "verify-all", "reconcile"):
            cmd.add_argument("gate", type=int, nargs="?", default=1)
        if name in ("init", "start"):
            cmd.add_argument("--base", default="main")
        if name == "init":
            cmd.add_argument("doc", type=Path)
        if name == "start":
            cmd.add_argument("--owner", required=True)
            cmd.add_argument("--files", nargs="+")
            cmd.add_argument("--verify", default="")
            cmd.add_argument("--node", action="store_true", help="Install local Node dependencies")
        if name in ("renew", "release", "handoff", "fail"):
            cmd.add_argument("--token", help="Required outside the assigned worktree")
        if name in ("skip", "fail", "release", "reject"):
            cmd.add_argument("--reason", required=True)
        if name == "handoff":
            cmd.add_argument(
                "--check",
                nargs=argparse.REMAINDER,
                required=True,
                help="Last option. Run this command in the worker checkout and require exit 0.",
            )
        if name == "record-commit":
            cmd.add_argument("commit")
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    args.repo = args.repo.resolve()
    try:
        if args.command == "start":
            start(args)
        elif args.command == "handoff":
            handoff(args)
        else:
            with registry(args.repo) as states:
                if args.command == "init":
                    task = register(states, args)
                    print(f"Registered {len(task.gates)} orders for {task.task_id}")
                elif args.command in ("current", "status", "reconcile", "verify-all"):
                    return inspect(args.repo, states, args)
                else:
                    update(states[args.task], args)
    except (
        KeyError,
        TypeError,
        ValueError,
        OSError,
        sqlite3.Error,
        subprocess.SubprocessError,
    ) as exc:
        print(f"Agent operation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
