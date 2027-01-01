"""Coordinate local writers across linked worktrees. Run bin/agent --help."""

from __future__ import annotations

import argparse
import json
import re
import secrets
import shlex
import socket
import sqlite3
import subprocess
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from scripts.agents import (
    delivery,
    experiments,
    feedback,
    isolated,
    lifecycle,
    overnight,
    policy,
    release,
    review,
    review_report,
)
from scripts.agents import worktrees as wt
from scripts.agents.registry import ACTIVE, events, harness_version, pauses, registry, snapshot
from scripts.agents.work_orders import (
    GateItem,
    TaskState,
    check_plan_source,
    registration_plan,
    render_worker_prompt,
    scope,
)

LEASE = 3600


def metadata(args: argparse.Namespace) -> dict[str, str]:
    return {
        key: getattr(args, key)
        for key in ("model", "reasoning", "strategy")
        if getattr(args, key, None)
    }


def completed(repo: Path, task: TaskState, required: list[int] | None = None) -> set[int]:
    """Only accepted changes can supply prerequisites."""
    done = set()
    for g in task.gates:
        if g.status == "DONE" and (required is None or g.number in required):
            wt.verify_commit(repo, g, task.base_branch)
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
    if args.command in ("init", "dispatch"):
        doc = (args.repo / args.doc).resolve()
        task = registration_plan(doc.read_text(encoding="utf-8"), str(doc.relative_to(args.repo)))
    else:
        if not args.files or not args.verify.strip():
            raise ValueError("New tasks require --files and --verify")
        order = GateItem(
            1,
            args.task,
            scope(args.files),
            args.verify,
            args.task,
            acceptance=args.accept or [args.task],
            protected=scope(args.protect or []),
        )
        task = TaskState(args.task, "the assignment", [order])
    task.task_id = args.task
    task.base_branch = args.base
    for gate in task.gates:
        if gate.protected:
            gate.protected_base = wt.ref(args.repo, "refs/heads/" + args.base)
            wt.verify_protected(args.repo, gate, gate.protected_base)
    states[args.task] = task
    return task


def claim(states: dict[str, TaskState], task: TaskState, args: argparse.Namespace) -> GateItem:
    g = task.gate(args.gate)
    if problem := blocker(states, g, completed(args.repo, task, g.depends)):
        raise ValueError(problem)
    if not args.owner.strip():
        raise ValueError("Owner required")
    check_plan_source(args.repo, task, g)
    overnight.require(task, g, claim=True)
    g.token = secrets.token_hex(16)
    name = f"{task.task_id}-{g.number}-{g.token[:8]}"
    g.branch = "agent/" + name
    primary = wt.common(args.repo).parent
    g.worktree = str(primary.parent / (primary.name + "-worktrees") / name)
    g.base = wt.ref(args.repo, "refs/heads/" + task.base_branch)
    wt.verify_protected(args.repo, g, g.base)
    g.review = {}
    g.check_history = []
    g.approach = ""
    g.port = reserve_port(states)
    g.status = "IN_PROGRESS"
    g.started = g.started or int(time.time())
    g.expires = int(time.time()) + LEASE
    g.owner = args.owner
    g.notes = g.evidence = g.reviewer = g.verdict = g.approval = g.digest = ""
    g.checker = g.reviewer_image = g.builder_image = g.session = ""
    g.submitted = 0
    g.attempts = 0
    g.pending_check = ""
    g.risk = -1
    g.changed = []
    g.screenshots = []
    return g


def start(args: argparse.Namespace) -> None:
    with registry(args.repo, task=args.task, meta=metadata(args)) as states:
        task = states.get(args.task)
        if task is None:
            task = register(states, args)
        elif args.files or args.verify or args.accept or args.protect:
            raise ValueError("Cannot replace an existing plan")
        candidate = task.gate(args.gate)
        reason = blocker(states, candidate, completed(args.repo, task, candidate.depends))
        if reason and (reason.startswith("Write conflict") or candidate.status in ACTIVE):
            candidate.collisions += 1
        else:
            reason = ""
            g = claim(states, task, args)
    if reason:
        raise ValueError(reason)
    setup(args, g, task)


def setup(args: argparse.Namespace, g: GateItem, task: TaskState) -> None:
    try:
        with overnight.watch(args.repo, task, g):
            missing = wt.provision(args.repo, g, args.node)
    except wt.Paused:
        raise
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        with registry(args.repo, task=args.task, meta=metadata(args)) as states:
            current = states[args.task].gate(args.gate)
            if current.token == g.token and current.status == "IN_PROGRESS":
                current.status = "FAILED"
                current.notes = str(exc)
        raise
    budget = {"stop_at": task.window.deadline(g)} if task.window else {}
    print(
        json.dumps({**asdict(g), **budget, "setup": missing, "profile": metadata(args)}), flush=True
    )


def inspect(repo: Path, states: dict[str, TaskState], args: argparse.Namespace) -> int:
    paused = pauses(repo)
    tasks = [states[args.task]] if args.task else list(states.values())
    rows = []
    for task in tasks:
        done = (
            {g.number for g in task.gates if g.status == "DONE"}
            if args.command == "status"
            else completed(repo, task)
        )
        resolved = len(done) + sum(g.status == "SKIPPED" for g in task.gates)
        complete = resolved == len(task.gates)
        if args.command in ("reconcile", "verify-all"):
            print(f"{task.task_id} {resolved}/{len(task.gates)} resolved")
            return 0 if complete else 1
        for g in task.gates:
            reason = blocker(states, g, done)
            mode, action = overnight.route(task, g, reason, paused.get(g.branch))
            if task.window and (g.status == "PENDING" or overnight.occupies(g)):
                reason = overnight.reason(task, g, claim=g.status == "PENDING") or reason
            row = {
                "task": task.task_id,
                **asdict(g),
                "blocked": reason,
                "mode": mode,
                "next": action,
            }
            row["age_seconds"] = int(time.time()) - g.started if g.started else 0
            if task.window:
                row["stop_at"] = task.window.deadline(g)
            del row["token"], row["body"]
            if args.command == "current" and not reason and g.status == "PENDING":
                print(json.dumps(row))
                return 0
            if args.command == "status" and not args.task and not args.all:
                row = {
                    k: row[k]
                    for k in (
                        "task",
                        "number",
                        "owner",
                        "status",
                        "blocked",
                        "mode",
                        "next",
                        "files",
                        "age_seconds",
                    )
                }
            rows.append(row)
        if args.command == "current":
            print(json.dumps({"status": "ALL_GATES_COMPLETED" if complete else "BLOCKED"}))
            return 0 if complete else 1
    print(json.dumps(rows))
    return 0


def require_lease(g: GateItem, args: argparse.Namespace) -> None:
    owner = args.token == g.token if args.token else args.repo == Path(g.worktree)
    if g.status != "IN_PROGRESS" or not owner or g.expires <= time.time():
        raise ValueError("Stale or missing lease")


def handoff(args: argparse.Namespace) -> None:
    with registry(args.repo, task=args.task, meta=metadata(args)) as states:
        task = states[args.task]
        g = task.gate(args.gate)
        require_lease(g, args)
        overnight.require(task, g)
    review.agreed_check(g, args.check)
    with overnight.watch(args.repo, task, g):
        patch = wt.snapshot(g, exact=task.window is not None)
        wt.verify_protected(Path(g.worktree), g, "HEAD")
    if g.pending_check and review.patch_digest(patch) != g.pending_check:
        raise lifecycle.Stale("Patch changed since builder checkpoint")
    try:
        with overnight.watch(args.repo, task, g):
            isolated.verify(Path(g.worktree), g.files + g.protected, g.checker, args.check)
            review.replay(args.repo, g, patch)
            if wt.snapshot(g) != patch:
                raise ValueError("Check changed the patch. Review and rerun the handoff.")
    except wt.Paused:
        raise
    except (ValueError, OSError, subprocess.SubprocessError):
        with registry(args.repo, task=args.task, meta=metadata(args)) as states:
            current = states[args.task].gate(args.gate)
            if current.token == g.token and current.status == "IN_PROGRESS":
                current.failures += 1
                isolated.event(
                    args.repo,
                    "check-failed",
                    task=args.task,
                    gate=g.number,
                    attempt=current.failures,
                )
        raise
    with registry(args.repo, task=args.task, meta=metadata(args)) as states:
        current = states[args.task].gate(args.gate)
        require_lease(current, args)
        overnight.require(
            states[args.task], current, revision=task.window.revision if task.window else 0
        )
        path = wt.patch_path(args.repo, current)
        path.write_bytes(patch)
        current.status = "REVIEW"
        current.digest = g.digest
        current.submitted = int(time.time())
        current.changed = g.changed
        current.risk = g.risk
        current.screenshots = g.screenshots
        current.reviewer = current.verdict = current.approval = ""
        current.session = ""
        current.review = {}
        current.pending_check = ""
        current.evidence = shlex.join(args.check) + " (exit 0)"
        report = review_report.report(args.repo, current)
    print(
        json.dumps(
            {
                "digest": current.digest,
                "report": str(report),
                "patch": str(path),
                "review": review.brief(current),
                "risk": g.risk,
            }
        )
    )


def update(task: TaskState, args: argparse.Namespace) -> None:
    g = task.gate(args.gate)
    op = args.command
    if op in ("renew", "release", "fail"):
        require_lease(g, args)
        if op == "renew":
            overnight.require(task, g)
            g.expires = int(time.time()) + LEASE
        else:
            g.status = "FAILED" if op == "fail" else "PENDING"
            g.notes = args.reason
    elif op == "recover":
        if g.status != "IN_PROGRESS" or g.expires > time.time():
            raise ValueError("Only an expired lease can be recovered")
        if args.checkpoint is not None:
            overnight.recover_checkpoint(args.repo, task, g, args.checkpoint)
            g.expires = int(time.time()) + LEASE
        else:
            g.status = "PENDING"
    elif op == "skip":
        if g.status not in ("PENDING", "FAILED") or not args.reason.strip():
            raise ValueError("Skip needs an unclaimed gate and a reason")
        g.status = "SKIPPED"
        g.notes = args.reason
    elif op == "reopen":
        if g.status != "SKIPPED" or g.commit or g.branch or not g.files or not g.verification:
            raise ValueError("Only a deferred, unclaimed order with files and checks can reopen")
        if task.window:
            overnight.validate(g)
        g.status = "PENDING"
    elif op == "cleanup":
        if args.squash or args.handoff or args.apply:
            raise ValueError("Specify --delivered for delivery options")
        if g.status != "DONE" or not g.worktree:
            raise ValueError("Only accepted worktrees can be removed")
        wt.verify_commit(args.repo, g, task.base_branch)
        wt.cleanup(args.repo, g)
    elif op == "render-worker-prompt":
        print(render_worker_prompt(task, str(g.number)))
    else:
        if g.status != "REVIEW" and not (g.status == "ESCALATED" and op == "reject"):
            raise ValueError("A reviewed handoff is required")
        if op in ("integrate", "record-commit"):
            review.ready(g)
        if op in ("verdict", "approve"):
            if op == "verdict" and args.result == "repair":
                overnight.require(task, g, claim=True)
            review.decide(args.repo, g, args)
        elif op == "integrate":
            wt.integrate(args.repo, g, task.base_branch)
        elif op == "reject":
            g.status = "FAILED"
            g.notes = args.reason
        elif op == "record-commit":
            verified = replace(g, commit=args.commit)
            wt.verify_commit(args.repo, verified, task.base_branch)
            g.commit = verified.commit
            g.status = "DONE"
            g.finished = int(time.time())
        print(review_report.report(args.repo, g))


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--repo", type=Path, default=Path.cwd())
    commands = cli.add_subparsers(dest="command", required=True)
    cli.epilog = (
        "Also available: bin/agent run --help, bin/agent eval --help and bin/agent history --help"
    )
    commands.add_parser("session")
    overnight.options(commands.add_parser("overnight", help="Bound an existing work plan"))
    commands.add_parser("digest", help="Private overnight summary").add_argument("task")
    dashboard = commands.add_parser("dashboard")
    dashboard.add_argument(
        "--watch", action="store_true", help="Refresh live progress and emit JSON route changes"
    )
    experiments.options(commands.add_parser("experiment", help="Compare two pinned workflows"))
    route = commands.add_parser("route", help="Recommend a workflow for these paths")
    route.add_argument("--files", nargs="+", required=True)
    route.add_argument("--limit", type=int, default=3)
    context = commands.add_parser("context", help="Show financial guidance and direct dependencies")
    context.add_argument("--files", nargs="+", required=True)
    context.add_argument("--limit", type=int, default=3)
    graph = commands.add_parser(
        "model-map", help="Inspect financial Python imports without running the model"
    )
    graph.add_argument("--files", nargs="+")
    graph.add_argument("--mermaid", action="store_true")
    history = commands.add_parser(
        "feedback", help="Collect local assignment, delivery and gate observations"
    )
    output = history.add_mutually_exclusive_group()
    output.add_argument("--events", action="store_true")
    output.add_argument(
        "--queue", action="store_true", help="List only the pending review decisions"
    )
    commands.add_parser(
        "delivery", help="Compare local handoffs with branch history without changing approval"
    )
    for name in (
        "dispatch",
        "verdict",
        "approve",
        "outcome",
        "merge",
        "init",
        "start",
        "status",
        "current",
        "render-worker-prompt",
        "renew",
        "release",
        "fail",
        "recover",
        "reopen",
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
        if name not in ("init", "dispatch", "status", "current", "verify-all", "reconcile"):
            cmd.add_argument("gate", type=int, nargs="?", default=1)
        if name in ("init", "start", "dispatch"):
            cmd.add_argument("--base", default="main")
        if name in ("init", "dispatch"):
            cmd.add_argument("doc", type=Path)
        if name in ("verdict", "approve"):
            cmd.add_argument("--digest", required=True)
            cmd.add_argument("--reason", required=True)
        if name == "cleanup":
            cmd.add_argument("--delivered", metavar="FULL_WORKER_SHA")
            proof = cmd.add_mutually_exclusive_group()
            proof.add_argument("--squash", metavar="FULL_MAIN_SHA")
            proof.add_argument("--handoff", metavar="FULL_MAIN_SHA")
            cmd.add_argument("--apply", action="store_true")
        if name == "verdict":
            cmd.add_argument("--review", type=json.loads)
            cmd.add_argument("--findings", type=json.loads, default=argparse.SUPPRESS)
            cmd.add_argument("--reviewer", required=True)
            cmd.add_argument("--result", choices=("pass", "repair"), required=True)
        if name == "merge":
            cmd.add_argument("--pr", type=int, required=True)
            cmd.add_argument("--authorized-head", required=True)
        if name == "status":
            cmd.add_argument(
                "--all", action="store_true", help="Include archived tasks and full records"
            )
        if name == "outcome":
            cmd.add_argument("--commit", help="Full SHA required for external deliveries")
            cmd.add_argument("--result", choices=("clean", "reverted", "defect"), required=True)
            cmd.add_argument(
                "--evidence", help="Local inspection notes and checks at the current branch tip"
            )
            cmd.add_argument("--minutes", type=float)
            cmd.add_argument("--cost", type=float)
            cmd.add_argument("--false-positives", type=int)
        if name in ("start", "dispatch"):
            cmd.add_argument("--owner", default="worker-" + secrets.token_hex(4))
            for field in ("model", "reasoning", "strategy"):
                cmd.add_argument("--" + field)
            cmd.add_argument("--node", action="store_true", help="Install local Node dependencies")
        if name == "dispatch":
            cmd.add_argument("--limit", type=int, default=3)
            cmd.add_argument(
                "--adaptive",
                action="store_true",
                help="Use comparable measured outcomes to choose the host profile and concurrency",
            )
        if name == "start":
            cmd.add_argument(
                "--protect",
                nargs="+",
                help="Tracked acceptance inputs kept outside the write scope",
            )
            cmd.add_argument("--accept", action="append")
            cmd.add_argument("--files", nargs="+")
            cmd.add_argument("--verify", default="")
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
        if name == "recover":
            cmd.add_argument("--checkpoint", help="Resume this inspected overnight patch digest")
    return cli


def dispatch(args: argparse.Namespace) -> None:
    """Reserve each ready assignment just before provisioning. A failure strands no later claim."""
    if args.limit < 1:
        raise ValueError("Positive dispatch limit required")
    if args.adaptive and metadata(args):
        raise ValueError("Choose explicit settings or adaptive dispatch")
    with registry(args.repo, task=args.task, meta=metadata(args)) as states:
        task = states.get(args.task) or register(states, args)
        doc = (args.repo / args.doc).resolve()
        if doc != args.repo / task.source_doc:
            raise ValueError("Resume using the registered plan")
    choice = None
    if args.adaptive:
        measured = feedback.summary(args.repo, snapshot(args.repo))
    launched = 0
    claim_meta = metadata(args)
    for gate in task.gates:
        with registry(args.repo, task=args.task, meta=claim_meta) as states:
            task = states[args.task]
            g = task.gate(gate.number)
            if g.status != "PENDING" or blocker(states, g, completed(args.repo, task, g.depends)):
                continue
            if message := overnight.reason(task, g, claim=True):
                if message == overnight.FULL:
                    print(message, file=sys.stderr)
                    break
                raise wt.Paused(message)
            if args.adaptive:
                if choice is None:
                    choice = policy.route(
                        measured["assignments"], g.files, harness_version(), args.limit
                    )
                    args.limit = choice["limit"]
                    if choice["profile"]:
                        for key in ("model", "reasoning", "strategy"):
                            setattr(args, key, choice["profile"][key])
                    claim_meta.update(metadata(args))
                    print(json.dumps(choice), file=sys.stderr)
                elif max(map(review.risk, g.files)) != choice["risk"]:
                    continue
            worker = argparse.Namespace(**vars(args), gate=g.number)
            worker.owner = f"{args.owner}-{g.number}"
            g = claim(states, task, worker)
        setup(worker, g, task)
        launched += 1
        if launched >= args.limit:
            break


def session(repo: Path, states: dict[str, TaskState]) -> None:
    paused = pauses(repo)
    active = [
        (
            t.task_id,
            g.number,
            g.status,
            overnight.route(t, g, "", paused.get(g.branch))[0],
            Path(g.worktree) == repo,
        )
        for t in states.values()
        for g in t.gates
        if g.status in ACTIVE
    ]
    active.sort(key=lambda assignment: not assignment[-1])
    message = (
        "Handle bin/agent yourself. For concurrent writes dispatch declared scopes before editing. "
        "The last fields give the suggested mode and whether this is the assigned worktree. Inspect pauses before resuming. Follow docs/agents/parallel-work.md. "
        "Return the private review report locally. Workers hand off locally. "
        "Unless the user requests local-only work, the coordinator follows AGENTS.md to "
        "push verified feature branches and open review PRs to ryusoh/fund without re-asking. "
        "Keep existing merge and deployment rules. Active assignments " + json.dumps(active[:15])
    )
    print(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": message}}
        )
    )


def main(argv: list[str] | None = None) -> int:
    raw = sys.argv[1:] if argv is None else argv
    if raw and raw[0] == "history":
        from scripts.agents.history_trials import execute as history

        try:
            return history(raw[1:])
        except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
            print(f"Historical benchmark stopped: {exc}", file=sys.stderr)
            return 1
    if raw and raw[0] in ("run", "eval"):
        from scripts.agents.coordinator import execute

        return execute(raw)
    args = parser().parse_args(raw)
    args.repo = args.repo.resolve()
    try:
        if args.command == "experiment":
            print(json.dumps(experiments.execute(args)))
        elif args.command in ("route", "context", "model-map"):
            from scripts.agents import financial_graph

            paths = scope(args.files or [])
            if args.command == "model-map":
                graph = financial_graph.report(args.repo, paths)
                print(financial_graph.diagram(graph) if args.mermaid else json.dumps(graph))
                return int(bool(graph["violations"]))
            measured = feedback.summary(args.repo, snapshot(args.repo))
            routing = policy.route(measured["assignments"], paths, harness_version(), args.limit)
            if args.command == "context":
                routing["dependencies"] = financial_graph.report(args.repo, paths)
            print(json.dumps(routing))
        elif args.command == "overnight":
            with registry(args.repo, task=args.task) as states:
                overnight.configure(states[args.task], args)
        elif args.command == "digest":
            print(json.dumps(overnight.digest(args.repo, args.task), indent=2))
        elif args.command == "dispatch":
            dispatch(args)
        elif args.command == "start":
            start(args)
        elif args.command == "merge":
            states = snapshot(args.repo)
            task = states[args.task]
            if task.base_branch != "main":
                raise ValueError("Only main is eligible")
            release.merge(args.repo, states, task.gate(args.gate), args.pr, args.authorized_head)
        elif args.command == "cleanup" and args.delivered:
            from scripts.agents.cleanup import retire

            gate = snapshot(args.repo, task=args.task)[args.task].gate(args.gate)
            print(
                retire(
                    args.repo,
                    gate,
                    args.delivered,
                    args.squash,
                    args.apply,
                    args.task,
                    args.handoff,
                )
            )
        elif args.command == "outcome":
            feedback.observe(args)
        elif args.command == "feedback" and args.queue:
            print(json.dumps(policy.queue(snapshot(args.repo, active=True))))
        elif args.command == "dashboard" and args.watch:
            from scripts.agents.progress import watch

            try:
                watch(args.repo)
            except KeyboardInterrupt:
                return 0
        elif args.command in ("dashboard", "delivery", "feedback"):
            states = snapshot(args.repo)
            report = delivery.measure(args.repo, states)
            if args.command == "delivery":
                print(json.dumps(report, indent=2))
            else:
                summary = feedback.collect(args.repo, states, report)
                if args.command == "feedback":
                    print(json.dumps(events(args.repo) if args.events else summary))
                else:
                    dashboard = review_report.dashboard(args.repo, states, summary)
                    delivery.save(dashboard.parent, report)
                    print(dashboard)
        elif args.command == "handoff":
            handoff(args)
        elif args.command == "session":
            session(args.repo, snapshot(args.repo, active=True))
        elif args.command in ("current", "status", "reconcile", "verify-all"):
            states = snapshot(args.repo, active=not getattr(args, "all", False), task=args.task)
            return inspect(args.repo, states, args)
        else:
            with registry(args.repo, task=args.task) as states:
                if args.command == "init":
                    task = register(states, args)
                    print(f"Registered {len(task.gates)} orders for {task.task_id}")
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
