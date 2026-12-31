"""Opt-in limits for a registered plan. Reservations survive every pause."""

from __future__ import annotations

import argparse
import json
import re
import secrets
import shlex
import sqlite3
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.agents import delivery, feedback, lifecycle, monitor, registry, repair, review
from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem, TaskState, Window

FULL = "Active worker limit reached"
_REVISION = ContextVar("window_revision", default=0)


def options(cli: argparse.ArgumentParser) -> None:
    cli.add_argument("task")
    cli.add_argument("--until", help="ISO 8601 cutoff with UTC offset")
    cli.add_argument("--minutes", type=int, help="Wall minutes per order (default 45)")
    cli.add_argument("--max-active", type=int, help="Concurrent workers in the plan (default 1)")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--stop", action="store_true", help="Pause this plan and retain reservations")
    mode.add_argument("--resume", action="store_true", help="Resume, optionally in a new window")


def _until(value: str | None) -> int:
    if not value:
        raise ValueError("Missing --until cutoff")
    when = datetime.fromisoformat(value)
    if when.tzinfo is None or int(when.timestamp()) <= time.time():
        raise ValueError("Supply a future --until timestamp with an explicit offset")
    return int(when.timestamp())


def validate(g: GateItem) -> None:
    if g.tag in ("design", "visual") or any(
        review.risk(p) >= 3 or not review.nonvisual(p) for p in g.files
    ):
        raise ValueError("Use supervised dispatch for protected, high-risk or visual work")
    review.agreed_check(g, shlex.split(g.verification))


def configure(task: TaskState, args: argparse.Namespace) -> None:
    window = task.window
    if args.stop or args.resume:
        if not window or args.minutes is not None or args.max_active is not None:
            raise ValueError("Stop and resume require an enrolled plan and unchanged limits")
        if args.stop and args.until:
            raise ValueError("Stop does not change the cutoff")
        if args.resume:
            now = int(time.time())
            exhausted = any(
                window.deadline(g) <= now for g in task.gates if g.status not in ("DONE", "SKIPPED")
            )
            if not window.stopped and not exhausted:
                raise ValueError("Window is already running")
            if args.until:
                window.until = _until(args.until)
                window.deadlines = {
                    g.id: now + window.minutes * 60 for g in task.gates if occupies(g)
                }
            elif exhausted:
                raise ValueError("Exhausted budget requires --resume with a new --until")
        window.stopped = args.stop
        window.revision += 1
        return
    if window or any(g.started for g in task.gates):
        raise ValueError("Enroll a fresh registered plan once, before starting work")
    limit = args.max_active if args.max_active is not None else 1
    minutes = args.minutes if args.minutes is not None else 45
    if not 1 <= limit <= 4 or not 1 <= minutes <= 1440:
        raise ValueError("Expected 1 to 4 workers and 1 to 1440 minutes per order")
    for g in task.gates:
        if g.status == "SKIPPED":
            continue
        validate(g)
    task.window = Window(_until(args.until), minutes, limit)


def occupies(g: GateItem) -> bool:
    # A managed reviewer still runs a container. Completed reviews keep their path reservations.
    return g.status == "IN_PROGRESS" or (
        g.status == "REVIEW" and bool(g.reviewer_image) and not g.session
    )


def reason(task: TaskState, g: GateItem, *, claim: bool = False) -> str:
    w = task.window
    if not w:
        return ""
    now = time.time()
    if w.stopped:
        return "Stop requested"
    if now >= w.until:
        return "Plan deadline reached"
    if now >= w.deadline(g):
        return "Order time budget exhausted"
    if claim and not occupies(g) and sum(map(occupies, task.gates)) >= w.max_active:
        return FULL
    return ""


def require(task: TaskState, g: GateItem, *, claim: bool = False, revision: int = 0) -> None:
    revision = revision or _REVISION.get()
    if revision and (not task.window or revision != task.window.revision):
        raise wt.Paused("Overnight window changed")
    if message := reason(task, g, claim=claim):
        raise wt.Paused(message)
    if claim and task.window:
        validate(g)
        task.window.deadlines.setdefault(g.id, int(time.time()) + task.window.minutes * 60)


def recover_checkpoint(repo: Path, task: TaskState, g: GateItem, digest: str) -> None:
    """Rotate an expired managed lease only for an explicitly inspected checkpoint."""
    if not (
        task.window
        and g.owner == "offline"
        and g.checker
        and g.builder_image
        and g.reviewer_image
        and digest
        and digest == g.pending_check
    ):
        raise ValueError("Expected the inspected overnight builder checkpoint")
    require(task, g)
    wt.verify_protected(Path(g.worktree), g, "HEAD")
    if review.patch_digest(wt.snapshot(g, exact=True)) != digest:
        raise lifecycle.Stale("Inspected checkpoint changed")
    old = wt.patch_path(repo, g)
    g.token = secrets.token_hex(16)
    # Rejected repairs stay rejected after token rotation.
    for path in old.parent.glob(old.stem + ".*.rejected.patch"):
        path.with_name(g.token + path.name[len(old.stem) :]).hardlink_to(path)


def route(
    task: TaskState, g: GateItem, blocked: str, pause: dict[str, str] | None
) -> tuple[str, str]:
    mode, action = lifecycle.route(g, blocked, pause)
    if task.window and (occupies(g) or g.status == "PENDING") and mode != "expired":
        if message := reason(task, g, claim=g.status == "PENDING"):
            if message == FULL:
                return "wait", message
            return (
                "paused",
                f"{message}. Preserve edits and resume {lifecycle.phase_of(g)} after reopening the window",
            )
    return mode, action


@contextmanager
def watch(repo: Path, task: TaskState, g: GateItem) -> Iterator[None]:
    """Poll the shared stop flag, even while a worker's command is running."""
    if not task.window:
        yield
        return
    revision = task.window.revision
    cutoff = task.window.deadline(g)
    end = time.monotonic() + cutoff - time.time()

    def remaining() -> float:
        try:
            current = registry.snapshot(repo, active=True, task=task.task_id)[task.task_id]
            order = current.gate(g.number)
        except (sqlite3.Error, OSError, KeyError, TypeError, ValueError) as exc:
            raise wt.Paused("Cannot confirm overnight assignment") from exc
        require(current, order, revision=revision)
        if order.token != g.token or order.status in {"PENDING", "FAILED", "SKIPPED"}:
            raise wt.Paused("Overnight assignment changed")
        left = min(end - time.monotonic(), cutoff - time.time())
        if left <= 0:
            raise wt.Paused("Overnight deadline reached")
        return left

    require(task, g)
    token = _REVISION.set(revision)
    try:
        with wt.bind_common(repo), wt.monitor(remaining):
            yield
    finally:
        _REVISION.reset(token)


def digest(repo: Path, name: str) -> dict[str, Any]:
    """Summarize the local evidence without exposing tokens, check output or prompts."""
    from scripts.agents.task_harness import blocker

    states = registry.snapshot(repo, active=True, task=name)
    task = states[name]
    if not task.window:
        raise ValueError("Expected an overnight plan")
    paused = registry.pauses(repo)
    done = {g.number for g in task.gates if g.status == "DONE"}
    matches = delivery.measure(repo, {name: task})["assignments"]
    dates = monitor.timestamps(repo, {m["commit"] for m in matches if m["commit"]})
    summary = feedback.summary(repo, {name: task})
    decisions = summary["review_queue"]
    blocked, orders, delivered = [], [], []
    prs = {}
    for g, match, row in zip(task.gates, matches, summary["assignments"], strict=True):
        mode, action = route(task, g, blocker(states, g, done), paused.get(g.branch))
        if mode in {"escalate", "expired"}:
            decisions.append(dict(number=g.number, reason=action))
        if (
            mode in {"paused", "wait", "diagnose", "expired", "escalate", "hold"}
            or g.branch in paused
        ):
            blocked.append(dict(number=g.number, reason=action))
        commit = match["commit"] if match["match"] == "exact" else None
        if commit:
            row.update(commit=commit, latency=delivery.elapsed(g.started, dates.get(commit, 0)))
            if g.commit != commit:
                row.update(outcome=None, cost=None, minutes=None)
            delivered.append(row)
            subject = wt.git(repo, "show", "-s", "--format=%s", commit)
            if task.base_branch == "main" and (
                pr := re.search(rb"\(#([1-9][0-9]*)\)$", subject.strip())
            ):
                prs[commit] = int(pr[1])
        orders.append(
            dict(
                number=g.number,
                status=g.status,
                mode=mode,
                next=action,
                attempts=g.attempts,
                repairs=g.repairs,
                failed_checks=g.failures,
                last_approach=repair.approach(g.approach),
                previous_exits=[item["exit"] for item in g.check_history],
                checkpoint=g.pending_check or g.digest or None,
                verified=bool(g.evidence and g.status in ("REVIEW", "DONE")),
                delivery=match["match"],
                commit=commit,
                reversal=match["reversal"],
                outcome=row["outcome"] if commit else None,
                review_minutes=row["minutes"] if commit else None,
                cost=row["cost"] if commit else None,
            )
        )
    metrics = monitor.metrics(delivered)
    report = dict(
        task=name,
        generated_at=int(time.time()),
        until=task.window.until,
        stopped=task.window.stopped,
        decisions=decisions,
        completed_prs=prs,
        blocked=blocked,
        orders=orders,
        measurements=metrics,
    )
    folder = wt.common(repo) / "fund-agents"
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as output:
        json.dump(report, output, indent=2, allow_nan=False)
    Path(output.name).replace(folder / f"{task.task_id}.morning.json")
    return report
