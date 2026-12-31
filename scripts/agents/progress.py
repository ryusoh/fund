"""Private, read-only reactions to registry changes and lease expiry."""

from __future__ import annotations

import json
import sys
import time
from datetime import timedelta
from html import escape
from pathlib import Path
from typing import Any

from scripts.agents import findings, overnight, registry, review_report
from scripts.agents import worktrees as wt

Row = dict[str, Any]


def routes(states: registry.States, pauses: dict[str, dict[str, str]]) -> list[Row]:
    from scripts.agents.task_harness import blocker

    rows = []
    for task in states.values():
        done = {g.number for g in task.gates if g.status == "DONE"}
        for g in task.gates:
            mode, action = overnight.route(task, g, blocker(states, g, done), pauses.get(g.branch))
            count = len(findings.pending(g))
            rows.append(
                dict(
                    task=task.task_id,
                    number=g.number,
                    title=g.title,
                    status=g.status,
                    mode=mode,
                    action=action,
                    owner=g.owner,
                    digest=g.pending_check or g.digest,
                    risk=g.risk,
                    repairs=g.repairs,
                    failures=g.failures,
                    open=count,
                    resolved=len(g.findings) - count,
                    started=g.started,
                    finished=g.finished,
                )
            )
    return rows


def render(rows: list[Row]) -> str:
    now = int(time.time())
    blocks = []
    for row in rows:
        stage = row["mode"]
        age = (row["finished"] or now) - row["started"]
        heading = f'{row["task"]} / {row["number"]} · {row["title"]}'
        body = review_report.cards(
            {
                "State": f'{row["status"]} · {stage}',
                "Next action": row["action"],
                "Findings": f'{row["open"]} open · {row["resolved"]} resolved',
                "Verification": f'{row["failures"]} failed checks · {row["repairs"]} repair rounds',
                "Risk": f'R{row["risk"]}' if row["risk"] >= 0 else "Pending assessment",
                "Elapsed": str(timedelta(seconds=max(0, age))) if row["started"] else "Not started",
            }
        )
        blocks.append(
            f'<section><h2>{escape(heading)}</h2>{body}<code>{escape(row["digest"])}</code></section>'
        )
    return "".join(blocks) or "<p>No open assignments.</p>"


def watch(repo: Path) -> None:
    path = wt.common(repo) / "fund-agents" / "progress.html"
    print(path, file=sys.stderr, flush=True)
    previous: dict[tuple[str, int], Row] = {}
    with registry.database(repo) as db:
        version = -1
        while True:
            current_version = db.execute("PRAGMA data_version").fetchone()[0]
            if version != current_version:
                version = current_version
                states = registry.snapshot(repo)
                pauses = registry.pauses(repo)
            rows = routes(states, pauses)
            current = {}
            active = []
            for row in rows:
                key = row["task"], row["number"]
                closed = row["status"] in {"DONE", "SKIPPED"}
                if closed and key not in previous:
                    continue
                if row != previous.get(key):
                    print(json.dumps(row), flush=True)
                if not closed:
                    current[key] = row
                    active.append(row)
            review_report.page("Live assignments", render(active), path, refresh=True)
            previous = current
            time.sleep(3)
