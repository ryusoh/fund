"""Observe exact deliveries and gate results independently of local approvals."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections import Counter
from pathlib import Path
from typing import Any

from scripts.agents import delivery, monitor
from scripts.agents import worktrees as wt
from scripts.agents.registry import States, append, database, events, registry, snapshot
from scripts.agents.work_orders import GateItem

Row = dict[str, Any]


def _logs(repo: Path, states: States) -> tuple[list[tuple[str, Row, str]], int]:
    owners = {
        g.worktree: (t.task_id, g.number, g.branch)
        for t in states.values()
        for g in t.gates
        if g.worktree
    }
    folder = wt.common(repo) / "fund-agents"
    logs = [(folder / "events.jsonl", "offline"), (folder / "gates.jsonl", "gate")]
    owners.update(
        {hashlib.sha256(path.encode()).hexdigest(): value for path, value in owners.items()}
    )
    for entry in wt.git(repo, "worktree", "list", "--porcelain", "-z").decode().split("\0"):
        if entry.startswith("worktree "):
            logs.append((Path(entry[9:]) / ".agents/state/gate_telemetry.jsonl", "gate"))
    rows = []
    invalid = 0
    for path, kind in logs:
        if not path.is_file() or path.is_symlink():
            continue
        tree = str(path.parents[2])
        for index, line in enumerate(path.read_bytes().splitlines()):
            try:
                row = json.loads(line)
                if kind == "gate":
                    row = {
                        k: row[k]
                        for k in (
                            "head",
                            "ts",
                            "gate",
                            "status",
                            "wait_seconds",
                            "run_seconds",
                            "id",
                            "checkout",
                        )
                        if k in row
                    }
                    if row["status"] not in ("pass", "fail") or not row["gate"]:
                        raise ValueError("Invalid gate event")
                    owner = row.get("checkout", tree)
                    if owner in owners:
                        row["task"], row["number"], row["branch"] = owners[owner]
                else:
                    row["operation"] = row.pop("kind")
                json.dumps(row, allow_nan=False)
            except (KeyError, TypeError, ValueError, AttributeError):
                invalid += 1
                continue
            key = hashlib.sha256(f"{path}:{index}:".encode() + line).hexdigest()
            if kind == "gate" and isinstance(row.get("id"), str):
                key = "gate:" + row["id"]
            rows.append((kind, row, key))
    return rows, invalid


def collect(repo: Path, states: States, report: Row) -> Row:
    logs, invalid = _logs(repo, states)
    with database(repo) as db:
        for kind, row, key in logs:
            append(db, kind, row, key)
        for match in report["assignments"]:
            if match["match"] != "exact":
                continue
            task, number, sha = match["task"], match["gate"], match["commit"]
            gate = states[task].gate(number)
            append(
                db,
                "delivery",
                dict(
                    task=task,
                    number=number,
                    commit=sha,
                    source=match["source"],
                    branch=gate.branch,
                    digest=gate.digest,
                    base=gate.base,
                    tip=report["tips"][match["branch"]],
                ),
                f"delivery:{task}:{number}:{sha}",
            )
            if match.get("reversal"):
                append(
                    db,
                    "reversal",
                    dict(task=task, number=number, commit=sha, reversal=match["reversal"]),
                    f"reversal:{task}:{number}:{sha}:{match['reversal']}",
                )
    result = summary(repo, states, invalid)
    rows = result["assignments"]
    dates = monitor.timestamps(repo, {r["commit"] for r in rows if r["commit"]})
    for r in rows:
        if r["commit"]:
            g = states[r["task"]].gate(r["number"])
            r["latency"] = delivery.elapsed(g.started, dates.get(r["commit"], 0))
    result["quality"] = monitor.metrics(rows)
    result["by_harness"] = monitor.by_harness(rows)
    result["followups"] = monitor.followups(repo, states, rows, events(repo))
    return result


def summary(repo: Path, states: States, invalid: int = 0) -> Row:
    history = events(repo)
    claims = {e["branch"]: e for e in history if e["kind"] == "assignment" and "model" in e}
    counts = Counter((e["task"], e["number"]) for e in claims.values())
    reversals = {
        (e["task"], e["number"], e["commit"]): e["reversal"]
        for e in history
        if e["kind"] == "reversal"
    }
    linked = {(e["task"], e["number"]): e for e in history if e["kind"] == "delivery"}
    rows: list[Row] = []
    for task in states.values():
        for g in task.gates:
            multiple = counts[task.task_id, g.number] > 1 or bool(
                claims.get(g.branch, {}).get("reclaimed")
            )
            claim = {} if multiple else claims.get(g.branch, {})
            evidence = linked.get((task.task_id, g.number), {})
            if evidence.get("branch") != g.branch:
                evidence = {}
            rows.append(
                dict(
                    task=task.task_id,
                    number=g.number,
                    branch=g.branch,
                    status=g.status,
                    accepted=g.status == "DONE",
                    reviewed=bool(g.reviewer),
                    approved=bool(g.approval),
                    risk=g.risk,
                    commit=g.commit or evidence.get("commit"),
                    source=evidence.get("source"),
                    outcome=g.outcome or None,
                    multiple_claims=multiple,
                    reversal=reversals.get(
                        (task.task_id, g.number, g.commit or evidence.get("commit"))
                    ),
                    model=None if multiple else g.builder_image or claim.get("model"),
                    reasoning=claim.get("reasoning"),
                    strategy=claim.get("strategy"),
                    harness=claim.get("harness"),
                    repairs=g.repairs,
                    failures=g.failures,
                    attempts=g.attempts,
                    minutes=g.minutes,
                    cost=g.cost,
                    elapsed=delivery.elapsed(g.started, g.submitted),
                )
            )
    gates = [e for e in history if e["kind"] == "gate"]
    from scripts.agents.policy import queue

    return dict(
        assignments=rows,
        review_queue=queue(states),
        gate_runs=len(gates),
        gate_failures=sum(e["status"] == "fail" for e in gates),
        invalid_events=invalid,
        events=len(history),
        delivered=sum(bool(r["commit"]) for r in rows),
        unknown=sum(bool(r["commit"]) and not r["outcome"] for r in rows),
        regression_candidates=[
            r
            for r in rows
            if r["reversal"] or r["outcome"] in ("defect", "reverted") or r["repairs"] >= 2
        ],
    )


def _verify(repo: Path, states: States, args: argparse.Namespace) -> GateItem:
    task = states[args.task]
    gate = task.gate(args.gate)
    if gate.status == "DONE":
        if args.commit and args.commit != gate.commit:
            raise ValueError("Commit differs from accepted change")
        wt.verify_commit(repo, gate, task.base_branch)
    elif gate.status == "SKIPPED" and args.commit:
        report = delivery.measure(repo, {args.task: task})
        row = next(r for r in report["assignments"] if r["gate"] == args.gate)
        # A retained match remains evidence after a worker branch is pruned.
        if row["source"] == "worker" and row["match"] == "unavailable":
            saved = [
                r
                for r in events(repo)
                if r["kind"] == "delivery"
                and (r["task"], r["number"], r["branch"], r["base"], r["source"])
                == (args.task, gate.number, gate.branch, gate.base, "worker")
            ]
            if len(saved) == 1 and saved[0]["commit"] == args.commit:
                wt.git(
                    repo,
                    "merge-base",
                    "--is-ancestor",
                    saved[0]["tip"],
                    "refs/heads/" + task.base_branch,
                )
                row = saved[0] | {"match": "exact"}
        if (
            row["match"] != "exact"
            or row["commit"] != args.commit
            or (gate.commit and gate.commit != args.commit)
        ):
            raise ValueError("Expected the unique matching full commit")
    else:
        raise ValueError("Require an accepted change or an exact external delivery with --commit")
    return gate


def observe(args: argparse.Namespace) -> None:
    if any(
        v is not None and (not math.isfinite(v) or v < 0)
        for v in (args.minutes, args.cost, args.false_positives)
    ):
        raise ValueError("Measurements must be finite and nonnegative")
    if args.evidence is not None and not args.evidence.strip():
        raise ValueError("Describe the inspected evidence")
    states = snapshot(args.repo, active=True, task=args.task)
    branch = "refs/heads/" + states[args.task].base_branch
    tip = wt.ref(args.repo, branch)
    gate = _verify(args.repo, states, args)
    with registry(args.repo, task=args.task, meta={"observation": args.result}) as current:
        item = current[args.task].gate(args.gate)
        if item != gate or wt.ref(args.repo, branch) != tip:
            raise ValueError("Delivery changed during observation")
        item.commit = gate.commit or args.commit
        item.outcome = args.result
        for field in ("minutes", "cost", "false_positives"):
            if getattr(args, field) is not None:
                setattr(item, field, getattr(args, field))
    if args.evidence:
        monitor.record(
            args.repo,
            dict(
                task=args.task,
                number=gate.number,
                commit=item.commit,
                result=args.result,
                tip=tip,
                evidence=args.evidence,
                week=int(time.time() // monitor.WEEK),
            ),
        )
