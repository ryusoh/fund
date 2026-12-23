"""Drive frozen host comparisons and surface stale, untested harness components."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from scripts.agents import experiments
from scripts.agents import worktrees as wt
from scripts.agents.registry import events

Row = dict[str, Any]
MONTH = 30 * 86400
ROOTS = (
    "AGENTS.md",
    ".agents/rules",
    ".agents/agents",
    ".agents/hooks.json",
    ".agents/settings.json",
    ".agents/skills",
    "scripts/agents",
    "Makefile",
    ".github/workflows",
)


def cycle(args: argparse.Namespace, folder: Path) -> Row:
    """Repeated invocations either return one host ticket or finish grading."""
    if not folder.exists():
        experiments.prepare(args, folder)
    plan = json.loads((folder / "plan.json").read_text())
    for arm in experiments.ARMS:
        ref = getattr(args, arm + "_ref")
        config = getattr(args, arm)
        expected = plan["arms"][arm]
        if (ref and wt.ref(args.repo, ref) != expected["revision"]) or (
            config and config != expected["config"]
        ):
            raise ValueError("Configuration changed. Start another cycle.")
    if args.checker and experiments.isolated.identity(args.checker) != plan["checker"]:
        raise ValueError("Checker changed. Start another cycle.")
    step = argparse.Namespace(**vars(args))
    if args.job:
        step.operation = "submit"
        experiments.execute(step)
    step.operation = "next"
    ticket = experiments.execute(step)
    if not ticket.get("complete"):
        return ticket
    step.operation = "score"
    return experiments.execute(step)


def _changes(repo: Path, event: Row) -> list[str]:
    arms = event["plan"]["arms"]
    before, after = (arms[a] for a in experiments.ARMS)
    if before["config"] != after["config"] or before["revision"] == after["revision"]:
        return []
    return (
        wt.git(
            repo, "diff", "--no-renames", "--name-only", "-z", before["revision"], after["revision"]
        )
        .decode()
        .rstrip("\0")
        .split("\0")
    )


def audit(repo: Path, ref: str) -> Row:
    tip = wt.ref(repo, ref)
    assets = (
        wt.git(repo, "ls-tree", "-r", "--name-only", "-z", tip, "--", *ROOTS).decode().split("\0")
    )
    components = {
        path: dict(state="untested")
        for path in assets
        if path in ROOTS or path.endswith((".md", ".py", ".yml", ".yaml"))
    }
    now = time.time()
    missing = []
    for e in events(repo):
        if e["kind"] != "experiment" or "effects" not in e:
            continue
        try:
            changes = _changes(repo, e)
            if len(changes) != 1 or changes[0] not in components:
                continue
            path = changes[0]
            baseline = e["plan"]["arms"]["baseline"]["revision"]
            if wt.git(repo, "diff", "--name-only", baseline, tip, "--", path):
                continue
            state = "expired" if now - e["observed"] >= MONTH else e["recommendation"]
            components[path] = dict(
                state=state, experiment=e["name"], effects=e["effects"], observed=e["observed"]
            )
        except (ValueError, OSError):
            missing.append(e["name"])
    due = [
        path for path, row in components.items() if row["state"] in ("untested", "expired", "hold")
    ]
    return dict(revision=tip, components=components, due=sorted(due), unavailable=missing)
