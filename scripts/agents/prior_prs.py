"""List recent open and closed pull requests so a routine avoids repeating them.

Wraps ``gh pr list`` and prints number, state, labels, and title. Routines read
this before starting: an open PR already claims that work, and a closed PR was
closed for a reason. Labelling closed PRs (for example ``dup``, ``wrong-lane``,
``not-worth-it``) makes this signal far stronger.

``--stats`` instead prints Jules outcome stats (accept rate per lane, close
reasons) so parked review triggers like "Jules PR reject rate becomes a real
problem" are measurable. Lane attribution is best-effort: it matches known lane
names in the head branch name, else reports ``unattributed``.

When GitHub is unavailable the list command prints partial local evidence to
stderr and exits with status 2. Check open and closed PRs via the GitHub
connector before selecting work. Statistics always require remote evidence.

Usage::

    python3 -m scripts.agents.prior_prs --limit 40
    python3 -m scripts.agents.prior_prs --stats --limit 200
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.agents import registry, worktrees

FIELDS = "number,title,state,labels,headRefName,author"

JULES_AUTHOR = "google-labs-jules"
KNOWN_LANES = ("architect", "bolt", "janitor", "sentinel", "testpilot", "typist")


def fetch_prs(limit: int) -> list[dict[str, Any]]:
    """Return recent PRs (all states) via the GitHub CLI."""
    result = subprocess.run(
        ["gh", "pr", "list", "--state", "all", "--limit", str(limit), "--json", FIELDS],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    data: Any = json.loads(result.stdout)
    if not isinstance(data, list) or any(
        not isinstance(pr, dict)
        or not set(FIELDS.split(",")) <= pr.keys()
        or pr["state"] not in ("OPEN", "CLOSED", "MERGED")
        or not isinstance(pr["number"], int)
        or not isinstance(pr["title"], str)
        for pr in data
    ):
        raise ValueError("Unexpected GitHub PR response")
    return data


def local_context(repo: Path, limit: int) -> None:
    """Show independent leads without inferring PR status from local history."""
    try:
        log = worktrees.git(
            repo,
            "log",
            "--first-parent",
            "--format=%h %s",
            "--extended-regexp",
            "--grep= [(]#[0-9]+[)]$",
            f"--max-count={limit}",
            "refs/remotes/origin/main",
            "--",
        )
        print("Cached origin/main commits with PR references", file=sys.stderr)
        print(log.decode(errors="replace").rstrip() or "(none found)", file=sys.stderr)
    except (ValueError, OSError):
        print("Cached origin/main unavailable", file=sys.stderr)
    try:
        states = registry.snapshot(repo, active=True)
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError):
        print("Local assignments unavailable", file=sys.stderr)
        return
    print("Local reservations", file=sys.stderr)
    for task in states.values():
        for gate in task.gates:
            if gate.status in registry.ACTIVE:
                print(task.task_id, gate.number, gate.status, gate.file, file=sys.stderr)


def _label_names(pr: dict[str, Any]) -> str:
    labels = pr.get("labels")
    names: list[str] = []
    if isinstance(labels, list):
        for label in labels:
            if isinstance(label, dict):
                name = label.get("name")
                if isinstance(name, str):
                    names.append(name)
    return ",".join(names)


def format_prs(prs: list[dict[str, Any]]) -> str:
    """Render PRs as one compact line each: ``#N  state  title  [labels]``."""
    lines: list[str] = []
    for pr in prs:
        number = pr.get("number", "?")
        state = str(pr.get("state", "")).lower()
        title = str(pr.get("title", ""))
        labels = _label_names(pr)
        suffix = f"  [{labels}]" if labels else ""
        lines.append(f"#{number} {state:>6}  {title}{suffix}")
    return "\n".join(lines)


def is_jules_pr(pr: dict[str, Any]) -> bool:
    """True if the PR was authored by the Jules bot."""
    author = pr.get("author")
    if not isinstance(author, dict):
        return False
    return JULES_AUTHOR in str(author.get("login", ""))


def attribute_lane(pr: dict[str, Any]) -> str:
    """Best-effort lane name from the head branch, else ``unattributed``."""
    branch = str(pr.get("headRefName", "")).lower()
    for lane in KNOWN_LANES:
        if lane in branch:
            return lane
    return "unattributed"


def compute_stats(prs: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate Jules PR outcomes per lane.

    Accept rate counts decided PRs only: ``merged / (merged + closed)``;
    still-open PRs are reported but excluded from the rate.
    """
    lanes: dict[str, dict[str, Any]] = {}
    for pr in prs:
        if not is_jules_pr(pr):
            continue
        lane = attribute_lane(pr)
        bucket = lanes.setdefault(lane, {"open": 0, "merged": 0, "closed": 0, "reasons": {}})
        state = str(pr.get("state", "")).lower()
        if state in ("open", "merged", "closed"):
            bucket[state] += 1
        if state == "closed":
            for name in _label_names(pr).split(","):
                if name.startswith("close:"):
                    reasons: dict[str, int] = bucket["reasons"]
                    reasons[name] = reasons.get(name, 0) + 1
    total: dict[str, Any] = {"open": 0, "merged": 0, "closed": 0, "reasons": {}}
    for bucket in lanes.values():
        for key in ("open", "merged", "closed"):
            total[key] += bucket[key]
        for name, count in bucket["reasons"].items():
            total["reasons"][name] = total["reasons"].get(name, 0) + count
    return {"lanes": lanes, "total": total}


def _accept_rate(bucket: dict[str, Any]) -> str:
    decided = bucket["merged"] + bucket["closed"]
    if decided == 0:
        return "  n/a"
    return f"{100 * bucket['merged'] / decided:5.0f}%"


def format_stats(stats: dict[str, Any]) -> str:
    """Render per-lane outcome stats: counts, accept rate, close reasons."""
    lines = [f"{'lane':<14}{'open':>5}{'merged':>7}{'closed':>7}  accept"]
    for lane in sorted(
        stats["lanes"],
        key=lambda k: -sum(stats["lanes"][k][k2] for k2 in ("open", "merged", "closed")),
    ):
        bucket = stats["lanes"][lane]
        lines.append(
            f"{lane:<14}{bucket['open']:>5}{bucket['merged']:>7}{bucket['closed']:>7}  {_accept_rate(bucket)}"
        )
    total = stats["total"]
    lines.append(
        f"{'TOTAL':<14}{total['open']:>5}{total['merged']:>7}{total['closed']:>7}  {_accept_rate(total)}"
    )
    if total["reasons"]:
        lines.append(
            "close reasons: " + ", ".join(f"{k}={v}" for k, v in sorted(total["reasons"].items()))
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List recent PRs to avoid repeat work.")
    parser.add_argument("--limit", type=int, default=40, help="How many recent PRs to list.")
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print Jules per-lane outcome stats instead of the PR list.",
    )
    args = parser.parse_args(argv)

    if args.limit < 1:
        parser.error("--limit must be positive")
    try:
        prs = fetch_prs(args.limit)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        print(f"GitHub PR history incomplete ({type(exc).__name__}).", file=sys.stderr)
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.strip(), file=sys.stderr)
        if not args.stats:
            local_context(Path.cwd(), args.limit)
        parser.error("Check open and closed PRs with the GitHub connector or retry gh.")

    if args.stats:
        print(format_stats(compute_stats(prs)))
    else:
        print(format_prs(prs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
