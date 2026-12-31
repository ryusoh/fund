"""Restartable supervised batches for registered, explicitly scoped work orders."""

from __future__ import annotations

import argparse
import fcntl
import json
import shlex
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import asdict, replace
from pathlib import Path

from scripts.agents import (
    findings,
    isolated,
    lifecycle,
    overnight,
    registry,
    repair,
    review,
    review_report,
)
from scripts.agents import task_harness as h
from scripts.agents import worktrees as wt
from scripts.agents.work_orders import GateItem, render_worker_prompt

ERRORS = (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError)


def rejected_patch(repo: Path, g: GateItem, digest: str) -> Path:
    """Keep a private copy per assignment and rejected patch."""
    return wt.patch_path(repo, g).with_suffix(f".{digest}.rejected.patch")


def remember_rejection(repo: Path, g: GateItem) -> None:
    patch = wt.patch_path(repo, g).read_bytes()
    if review.patch_digest(patch) != g.digest:
        raise ValueError("Rejected patch changed")
    path = rejected_patch(repo, g, g.digest)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as saved:
        saved.write(patch)
    Path(saved.name).replace(path)


def repeated_repair(repo: Path, g: GateItem) -> bool:
    digest = g.pending_check or (g.digest if g.status == "REVIEW" else "")
    if not digest or not g.repairs or not rejected_patch(repo, g, digest).exists():
        return False
    g.status = "ESCALATED"
    g.notes = f"Repeated rejected patch {digest}. Inspect the repair before continuing."
    return True


def provision_claim(repo: Path, task: str, g: GateItem) -> list[str]:
    # Offline setup never installs dependencies while holding the write lock.
    with h.registry(repo, task=task) as states:
        current = states[task].gate(g.number)
        h.require_lease(current, argparse.Namespace(token=g.token, repo=repo))
        overnight.require(states[task], current)
        if current != g:
            raise lifecycle.Stale("Assignment changed before provisioning")
        plan = states[task]
        if not plan.window:
            return wt.provision(repo, g, node=False)
    # The stop command needs the write lock even while checkout hooks are running.
    with overnight.watch(repo, plan, g):
        return wt.provision(repo, g, node=False)


def setup(worker: argparse.Namespace, g: GateItem) -> None:
    try:
        missing = provision_claim(worker.repo, worker.task, g)
    except wt.Paused:
        raise
    except ERRORS as exc:
        with h.registry(worker.repo, task=worker.task) as states:
            current = states[worker.task].gate(g.number)
            if current == g:
                current.status = "FAILED"
                current.notes = str(exc)
        _pause(worker.repo, worker.task, g, "prepare", exc)
        raise
    print(json.dumps({**asdict(g), "setup": missing, "profile": h.metadata(worker)}), flush=True)


def build(repo: Path, task: str, g: GateItem, prompt: str) -> None:
    review.agreed_check(g, shlex.split(g.verification))
    # The claim commits before setup, so a stopped process can leave neither
    # a worktree nor a branch. Git refuses to reuse an existing branch.
    tree = Path(g.worktree)
    if not tree.exists() and not tree.is_symlink() and not g.attempts and not g.digest:
        provision_claim(repo, task, g)
    tree = wt.ensure_worker(g)
    if g.digest:
        if review.patch_digest(wt.snapshot(g)) != g.digest:
            raise lifecycle.Stale("Repair input drifted since review")
    elif wt.git(tree, "status", "--porcelain") or wt.ref(tree, "HEAD") != g.base:
        raise ValueError("Inspect existing edits and hand off explicitly before restarting")
    source = isolated.files(tree, g.files)
    with h.registry(repo, task=task) as states:
        current = states[task].gate(g.number)
        h.require_lease(current, argparse.Namespace(token=g.token, repo=repo))
        overnight.require(states[task], current)
        if current != g:
            raise lifecycle.Stale("Assignment changed during builder preparation")
        current.attempts += 1
    try:
        result = isolated.ask(
            repo,
            g.builder_image,
            dict(
                role="builder",
                prompt=prompt,
                files=source,
                format="Return JSON with files mapping changed paths to complete UTF-8 text and approach describing the change briefly without private data.",
            ),
            task=task,
            gate=g.number,
        )
    except (OSError, subprocess.SubprocessError):
        # The adapter never returned edits. Refund only this reservation.
        with h.registry(repo, task=task) as states:
            current = states[task].gate(g.number)
            if current == replace(g, attempts=g.attempts + 1):
                current.attempts -= 1
        raise
    edits = result.get("files")
    if not isinstance(edits, dict) or not all(isinstance(v, str) for v in edits.values()):
        raise findings.InvalidOutput("Invalid builder output")
    if not set(edits) <= set(source):
        raise PermissionError("Builder requested paths outside assignment")
    with h.registry(repo, task=task) as states:
        current = states[task].gate(g.number)
        h.require_lease(current, argparse.Namespace(token=g.token, repo=repo))
        overnight.require(states[task], current)
        if current != replace(g, attempts=g.attempts + 1):
            raise lifecycle.Stale("Assignment changed during build")
        if isolated.files(tree, g.files) != source:
            raise lifecycle.Stale("Worker changed while building")
        for path, text in edits.items():
            target = tree / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        current.approach = repair.approach(result.get("approach"))
        current.pending_check = review.patch_digest(wt.snapshot(g))


def check_patch(repo: Path, task: str, g: GateItem) -> None:
    command = shlex.split(g.verification)
    try:
        h.handoff(
            argparse.Namespace(
                repo=repo,
                task=task,
                gate=g.number,
                token=g.token,
                check=command,
            )
        )
    except subprocess.CalledProcessError as exc:
        # A direct check reports its argv. Container checks carry an explicit type.
        direct = not g.checker and exc.cmd == command and 0 < exc.returncode < 125
        if not direct and not isinstance(exc, isolated.CheckFailed):
            raise
        with h.registry(repo, task=task) as states:
            current = states[task].gate(g.number)
            h.require_lease(current, argparse.Namespace(token=g.token, repo=repo))
            overnight.require(states[task], current)
            if current.pending_check != g.pending_check:
                raise lifecycle.Stale("Stale check result") from exc
            detail = (
                exc.diagnostic if isinstance(exc, isolated.CheckFailed) else repair.diagnostic(exc)
            )
            repair.failed(current, exc.returncode, detail)


def evaluate(repo: Path, task: str, g: GateItem) -> None:
    session = uuid.uuid4().hex
    job = dict(
        role="reviewer",
        digest=g.digest,
        acceptance=g.acceptance,
        check=g.evidence,
        patch=wt.patch_path(repo, g).read_text(),
        files=isolated.files(Path(g.worktree), g.files + g.protected),
        open_findings=findings.pending(g),
        format=findings.FORMAT,
    )
    if review.patch_digest(wt.snapshot(g)) != g.digest:
        raise lifecycle.Stale("Review input drifted since handoff")
    answer = isolated.ask(
        repo, g.reviewer_image, job, task=task, gate=g.number, session=session, digest=g.digest
    )
    if (
        answer.get("result") not in ("pass", "repair")
        or not isinstance(answer.get("reason"), str)
        or not answer["reason"].strip()
    ):
        raise findings.InvalidOutput("Invalid review response")
    if answer.get("digest") != g.digest:
        raise lifecycle.Stale("Stale review digest")
    args = argparse.Namespace(
        command="verdict",
        digest=answer["digest"],
        result=answer["result"],
        reviewer="review-" + session,
        session=session,
        reason=answer["reason"],
        review=answer.get("review"),
        **({"findings": answer["findings"]} if "findings" in answer else {}),
    )
    with h.registry(repo, task=task) as states:
        current = states[task].gate(g.number)
        overnight.require(states[task], current)
        if current.status != "REVIEW" or current.token != g.token:
            raise lifecycle.Stale("Stale review")
        review.decide(repo, current, args)
        if args.result == "repair":
            remember_rejection(repo, current)
        print(review_report.report(repo, current))
    isolated.event(
        repo,
        "verdict",
        task=task,
        gate=g.number,
        digest=g.digest,
        session=session,
        result=args.result,
    )


def _pause(repo: Path, task: str, g: GateItem, phase: str, exc: Exception) -> None:
    pause = lifecycle.recovery(phase, exc)
    isolated.event(
        repo, "intervention", task=task, gate=g.number, error=type(exc).__name__, **pause
    )
    with registry.database(repo) as db:
        registry.append(db, "pause", dict(task=task, number=g.number, branch=g.branch, **pause))


def drive(args: argparse.Namespace, number: int) -> bool:
    repo = args.repo
    phase = "prepare"
    assigned: GateItem | None = None
    try:
        while True:
            phase = "prepare"
            assigned = None
            with h.registry(repo, task=args.task) as states:
                task = states[args.task]
                g = task.gate(number)
                if g.status == "ESCALATED":
                    return False
                if g.status == "REVIEW" and g.session:
                    return True
                if (
                    g.status not in ("IN_PROGRESS", "REVIEW")
                    or g.owner != "offline"
                    or (g.builder_image, g.reviewer_image, g.checker)
                    != (args.builder, args.reviewer, args.checker)
                ):
                    raise lifecycle.Stale("Assignment changed")
                assigned = g
                overnight.require(task, g)
                if repeated_repair(repo, g):
                    print(g.notes, file=sys.stderr)
                    return False
                if g.status == "IN_PROGRESS" and not g.pending_check:
                    if g.attempts >= 3:
                        raise ValueError("Builder budget exhausted")
                    if g.expires <= time.time():
                        raise ValueError("Expired assignment requires inspection")
                    prompt = render_worker_prompt(task, str(number))
            phase = lifecycle.phase_of(g)
            with overnight.watch(repo, task, g):
                if phase == "review":
                    evaluate(repo, args.task, g)
                elif phase == "check":
                    check_patch(repo, args.task, g)
                else:
                    build(repo, args.task, g, prompt)
    except wt.Paused as exc:
        print(f"Paused {args.task}/{number} during {phase}: {exc}", file=sys.stderr)
        return False
    except ERRORS as exc:
        pause = lifecycle.recovery(phase, exc)
        if assigned:
            _pause(repo, args.task, assigned, phase, exc)
        print(
            f"Paused {args.task}/{number} during {phase}: {exc}. {pause['action']}", file=sys.stderr
        )
        return False


def batch(args: argparse.Namespace) -> int:
    repo = args.repo
    with h.registry(repo, task=args.task) as states:
        task = states[args.task]
    selected: list[int] = []
    blocked = ""
    for order in task.gates:
        if len(selected) >= args.limit:
            break
        with h.registry(repo, task=args.task) as states:
            task = states[args.task]
            g = task.gate(order.number)
            if (
                g.status in ("IN_PROGRESS", "REVIEW")
                and g.builder_image
                and not (g.status == "REVIEW" and g.session)
            ):
                selected.append(g.number)
                continue
            if g.status != "PENDING" or h.blocker(states, g, h.completed(repo, task, g.depends)):
                continue
            if message := overnight.reason(task, g, claim=True):
                blocked = message
                continue
            if review.pages(g.files) or g.tag == "visual":
                raise ValueError("Use supervised visual handoff")
            isolated.files(repo, g.files)
            worker = argparse.Namespace(
                repo=repo, task=args.task, gate=g.number, owner="offline", node=False
            )
            g = h.claim(states, task, worker)
            g.builder_image, g.reviewer_image, g.checker = args.builder, args.reviewer, args.checker
        setup(worker, g)
        selected.append(g.number)
    if not selected:
        if blocked:
            raise wt.Paused(blocked)
        print("No ready assignments. Check status for pending reviews or dependencies.")
        return 0
    with ThreadPoolExecutor(max_workers=args.limit) as pool:
        # Each concurrent worker must enter its own context.
        jobs = [pool.submit(copy_context().run, drive, args, n) for n in selected]
        results = [job.result() for job in jobs]
        return len(selected) if all(results) else -1


def parser(command: str) -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="bin/agent " + command)
    cli.add_argument("--builder", required=True, help="Local offline agent image")
    cli.add_argument("--checker", required=True, help="Local Python 3 and Node toolchain image")
    if command == "eval":
        cli.add_argument("--trials", type=int, default=3)
    else:
        cli.add_argument("task", help="Previously registered task")
        cli.add_argument("--reviewer", required=True)
        cli.add_argument("--limit", type=int, choices=range(1, 5), default=2)
    return cli


def execute(argv: list[str]) -> int:
    args = parser(argv[0]).parse_args(argv[1:])
    args.repo = Path.cwd().resolve()
    try:
        args.builder = isolated.identity(args.builder)
        args.checker = isolated.identity(args.checker)
        if argv[0] == "eval":
            from scripts.agents.evaluations import suite

            return suite(args.repo, args.builder, args.checker, args.trials)
        args.reviewer = isolated.identity(args.reviewer)
        with wt.bind_common(args.repo):
            try:
                return run_task(args)
            finally:
                task = registry.snapshot(args.repo, active=True, task=args.task).get(args.task)
                if task and task.window:
                    overnight.digest(args.repo, task.task_id)
    except ERRORS as exc:
        print(f"Agent operation failed: {exc}", file=sys.stderr)
        return 1


def run_task(args: argparse.Namespace) -> int:
    with h.registry(args.repo, task=args.task) as states:
        task = states[args.task]
    with (wt.common(args.repo) / "fund-agents" / (task.task_id + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        h.completed(args.repo, task)
        remaining = len(task.gates)
        while remaining > 0:
            args.limit = min(args.limit, remaining)
            count = batch(args)
            if count < 0:
                return 1
            if count == 0:
                break
            remaining -= count
        task = registry.snapshot(args.repo, active=True, task=args.task)[args.task]
        h.completed(args.repo, task)
        blocked = {g.number: g.status for g in task.gates if g.status in ("FAILED", "ESCALATED")}
        if blocked:
            print(f"Coordinator action required: {blocked}", file=sys.stderr)
            return 1
        return 0
