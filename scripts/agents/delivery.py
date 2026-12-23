"""Measure local handoffs and matching Git deltas independently of approval."""

from __future__ import annotations

import json
import statistics
import tempfile
from pathlib import Path
from typing import Any

from scripts.agents import worktrees as wt
from scripts.agents.review import patch_digest
from scripts.agents.work_orders import GateItem, TaskState

LIMIT = 100


def elapsed(start: int, end: int) -> int | None:
    return end - start if 0 < start <= end else None


def match(repo: Path, gate: GateItem, tip: str, row: dict[str, Any]) -> str:
    base = wt.ref(repo, gate.base)
    wt.git(repo, "merge-base", "--is-ancestor", base, tip)
    paths = gate.changed
    digest = gate.digest
    if gate.checker and row["source"] == "handoff":
        # Failed managed repairs reuse gate.digest for the next builder attempt.
        saved = patch_digest(wt.patch_path(repo, gate).read_bytes())
        if gate.status != "IN_PROGRESS" and saved != digest:
            return "unavailable"
        digest = saved
    if row["source"] == "worker":
        head = wt.ref(repo, "refs/heads/" + gate.branch)
        wt.git(repo, "merge-base", "--is-ancestor", base, head)
        paths = (
            wt.git(repo, "diff", "--name-only", "--no-renames", "-z", base, head)
            .decode()
            .rstrip("\0")
            .split("\0")
        )
        if not all(any(wt.matches(p, root) for root in gate.files) for p in paths):
            return "unavailable"
        digest = patch_digest(wt.git(repo, "diff", *wt.DIFF, base, head))
    if not paths:
        return "unavailable"
    history = (
        wt.git(
            repo,
            "rev-list",
            "--first-parent",
            "--timestamp",
            f"--max-count={LIMIT+1}",
            f"{base}..{tip}",
            "--",
            *paths,
        )
        .decode()
        .splitlines()
    )
    if len(history) > LIMIT:
        return "truncated"
    # First-parent traversal runs newest first. Keep the nearest later commit
    # for each delta so an inverse before delivery can never count.
    later: dict[str, str] = {}
    hits = []
    for line in history:
        stamp, sha = line.split()
        delta = wt.git(repo, "diff", *wt.DIFF, sha + "^", sha, "--", *paths)
        observed = patch_digest(delta)
        if delta and observed == digest:
            inverse = wt.git(repo, "diff", *wt.DIFF, sha, sha + "^", "--", *paths)
            hits.append((sha, int(stamp), later.get(patch_digest(inverse))))
        later[observed] = sha
    if len(hits) != 1:
        return "ambiguous" if hits else "unmatched"
    row["commit"], timestamp, row["reversal"] = hits[0]
    if row["source"] == "handoff":
        row["predates_handoff"] = timestamp < gate.submitted
        row["handoff_to_commit_seconds"] = elapsed(gate.submitted, timestamp)
    return "exact"


def measure(repo: Path, states: dict[str, TaskState]) -> dict[str, Any]:
    tips: dict[str, str] = {}
    rows = []
    for task in states.values():
        for g in task.gates:
            source = (
                "handoff"
                if g.digest and g.submitted > 0
                else "worker" if g.status == "SKIPPED" and g.branch else None
            )
            row: dict[str, Any] = dict(
                task=task.task_id,
                gate=g.number,
                status=g.status,
                branch=task.base_branch,
                source=source,
                match="unsubmitted",
                commit=None,
                reversal=None,
                predates_handoff=None,
                handoff_to_commit_seconds=None,
                handoff_seconds=elapsed(g.started, g.submitted) if source == "handoff" else None,
            )
            rows.append(row)
            if source:
                try:
                    if task.base_branch not in tips:
                        tips[task.base_branch] = wt.ref(repo, "refs/heads/" + task.base_branch)
                    row["match"] = match(repo, g, tips[task.base_branch], row)
                except (ValueError, OSError):
                    row["match"] = "unavailable"
    times = [r["handoff_seconds"] for r in rows if r["handoff_seconds"] is not None]
    return dict(
        tips=tips,
        assignments=rows,
        accepted=sum(r["status"] == "DONE" for r in rows),
        distinct_commits=len({r["commit"] for r in rows if r["commit"]}),
        distinct_reversals=len({r["reversal"] for r in rows if r["reversal"]}),
        handoffs=sum(r["source"] == "handoff" for r in rows),
        timed_handoffs=len(times),
        median_handoff_seconds=statistics.median(times) if times else None,
    )


def save(directory: Path, report: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as output:
        json.dump(report, output, indent=2)
    Path(output.name).replace(directory / "delivery.json")
