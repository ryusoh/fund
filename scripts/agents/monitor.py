"""Count distinct deliveries and flag dated observations for follow-up."""

from __future__ import annotations

import json
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from scripts.agents import worktrees as wt
from scripts.agents.registry import States, append, database

Row = dict[str, Any]
WEEK = 7 * 86400


def record(repo: Path, evidence: Row) -> None:
    with database(repo) as db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute(
            """SELECT payload FROM observations WHERE kind='inspection'
                AND json_extract(payload,'$.task')=?
                AND json_extract(payload,'$.number')=?
                AND json_extract(payload,'$.commit')=?
                ORDER BY sequence DESC LIMIT 1""",
            (evidence["task"], evidence["number"], evidence["commit"]),
        ).fetchone()
        if not last or json.loads(last[0]) != evidence:
            append(db, "inspection", evidence)


def _commit(rows: list[Row]) -> Row:
    # A failed handoff can match a subset of the path set of its replacement.
    parts = [r for r in rows if r["status"] in ("SKIPPED", "DONE")]
    outcomes = {r["outcome"] for r in parts}
    result = next((k for k in ("reverted", "defect") if k in outcomes), None)
    if outcomes == {"clean"}:
        result = "clean"
    reviewed = result is not None
    failed = any(
        r["failures"]
        or r["repairs"]
        or r["attempts"] > 1
        or r["status"] == "FAILED"
        or r["multiple_claims"]
        for r in rows
    )
    return dict(
        commit=rows[0]["commit"],
        outcome=result,
        first_pass=(result == "clean" and not failed) if reviewed else None,
        cost=_sum(parts, "cost"),
        minutes=_sum(parts, "minutes"),
        latency=(
            max((r["latency"] for r in rows), default=None)
            if parts and all(r["latency"] is not None for r in rows)
            else None
        ),
    )


def _sum(rows: list[Row], key: str) -> float | None:
    if not rows or any(r[key] is None for r in rows):
        return None
    return sum(float(r[key]) for r in rows)


def metrics(rows: list[Row]) -> Row:
    groups: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        if r["commit"]:
            groups[r["commit"]].append(r)
    commits = [_commit(group) for group in groups.values()]
    observed = [c for c in commits if c["outcome"]]
    clean = sum(c["outcome"] == "clean" for c in observed)
    total = _sum(commits, "cost")
    minutes = _sum(commits, "minutes")
    seconds = [r["latency"] for r in commits if r["latency"] is not None]
    return dict(
        commits=len(commits),
        observed=len(observed),
        verified=clean,
        first_pass_rate=(
            sum(c["first_pass"] for c in observed) / len(observed) if observed else None
        ),
        defect_rate=(
            sum(c["outcome"] == "defect" for c in observed) / len(observed) if observed else None
        ),
        reverted=sum(c["outcome"] == "reverted" for c in observed),
        cost_per_verified=(
            total / clean if clean and total is not None and len(commits) == len(observed) else None
        ),
        minutes_per_delivery=minutes / len(commits) if minutes is not None else None,
        median_seconds=statistics.median(seconds) if seconds else None,
        samples={k: sum(c[k] is not None for c in commits) for k in ("cost", "minutes", "latency")},
    )


def by_harness(rows: list[Row]) -> list[Row]:
    """Keep whole deliveries together, including failed attempts and unattributed parts."""
    deliveries: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        if row["commit"]:
            deliveries[row["commit"]].append(row)
    groups: dict[tuple[int, str], list[Row]] = defaultdict(list)
    for parts in deliveries.values():
        identities = {(part["risk"], part["harness"]) for part in parts}
        if len(identities) == 1 and parts[0]["harness"]:
            key = (parts[0]["risk"], parts[0]["harness"])
        else:
            key = (-1, "")
        groups[key].extend(parts)
    return [
        dict(risk=risk if name else None, harness=name or None, **metrics(group))
        for (risk, name), group in sorted(groups.items())
    ]


def followups(repo: Path, states: States, rows: list[Row], history: list[Row]) -> list[Row]:
    inspected = {
        (e["task"], e["number"], e["commit"]): e for e in history if e["kind"] == "inspection"
    }
    now = time.time()
    pending = []
    tips: dict[str, str] = {}
    for r in rows:
        sha = r["commit"]
        if not sha or r["status"] not in ("DONE", "SKIPPED"):
            continue
        task = states[r["task"]]
        g = task.gate(r["number"])
        last = inspected.get((r["task"], g.number, sha))
        branch = task.base_branch
        item = dict(task=r["task"], number=g.number, commit=sha)
        if not last or last["result"] != r["outcome"]:
            pending.append(dict(item, reason="inspect"))
            continue
        try:
            if branch not in tips:
                tips[branch] = wt.ref(repo, "refs/heads/" + branch)
            tip = tips[branch]
            changes = _changes(repo, last["tip"], tip, g.files)
        except (ValueError, OSError):
            pending.append(dict(item, reason="history unavailable"))
            continue
        if changes or now - last["observed"] >= WEEK:
            pending.append(dict(item, reason="changed" if changes else "weekly", changes=changes))
    return pending


def _changes(repo: Path, start: str, tip: str, paths: list[str]) -> list[str]:
    if start == tip:
        return []
    wt.git(repo, "merge-base", "--is-ancestor", start, tip)
    return (
        wt.git(
            repo, "rev-list", "--first-parent", "--max-count=10", f"{start}..{tip}", "--", *paths
        )
        .decode()
        .splitlines()
    )


def timestamps(repo: Path, commits: set[str]) -> dict[str, int]:
    """Batch known delivery timestamps, preserving gaps for unavailable objects."""
    if not commits:
        return {}
    try:
        lines = (
            wt.git(
                repo,
                "show",
                "-s",
                "--no-walk",
                "--format=%H %ct",
                "--end-of-options",
                *sorted(commits),
                "--",
            )
            .decode()
            .splitlines()
        )
        return {sha: int(stamp) for sha, stamp in (line.split() for line in lines)}
    except (ValueError, OSError):
        if len(commits) == 1:
            return {}
        ordered = sorted(commits)
        mid = len(commits) // 2
        return timestamps(repo, set(ordered[:mid])) | timestamps(repo, set(ordered[mid:]))
