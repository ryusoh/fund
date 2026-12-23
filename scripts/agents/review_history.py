"""Optional local review context. Leave missing or busy task databases alone."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem


def prior_regressions(g: GateItem) -> str:
    """Recall earlier outcomes across harness versions, without copying private findings."""
    commits: set[str] = set()
    try:
        path = wt.common(Path(g.worktree)) / "fund-agents" / "registry.sqlite3"
        if not path.exists():
            return ""
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0)) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                return " Local regression history unavailable."
            rows = db.execute("""
                SELECT json_extract(value, '$.commit'), json_extract(value, '$.changed'),
                       json_extract(value, '$.files')
                FROM tasks, json_each(payload, '$.gates')
                WHERE json_extract(value, '$.outcome') IN ('defect', 'reverted')
                ORDER BY json_extract(value, '$.finished') DESC, tasks.rowid DESC
                """)
            for sha, changed, files in rows:
                if re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha) and wt.overlaps(
                    g.changed, json.loads(changed or "[]") or json.loads(files)
                ):
                    commits.add(sha)
                    if len(commits) == 3:
                        break
    except (OSError, ValueError, sqlite3.Error, TypeError, AttributeError):
        return " Local regression history unavailable."
    if not commits:
        return ""
    return (
        " Check for recurrence of prior defects or reverts in overlapping scopes. "
        "Inspect these commits and subsequent fixes independently. Commits "
        + ", ".join(sorted(commits))
    )
