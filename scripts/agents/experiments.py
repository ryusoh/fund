"""Matched, resumable comparisons of pinned host configurations."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import secrets
import time
from pathlib import Path
from typing import Any

from scripts.agents import benchmarks as suite
from scripts.agents import isolated, trial_metrics
from scripts.agents import worktrees as wt
from scripts.agents.registry import append, database

Row = dict[str, Any]
ARMS = ("baseline", "candidate")


def options(cli: argparse.ArgumentParser) -> None:
    cli.add_argument("operation", choices=("create", "next", "submit", "score", "calibrate"))
    cli.add_argument("name")
    cli.add_argument("--checker")
    for arm in ARMS:
        cli.add_argument("--" + arm, help="Host model, reasoning and tool configuration")
        cli.add_argument("--" + arm + "-ref", help="Commit containing this arm's harness")
    cli.add_argument("--trials", type=int, choices=range(1, 21), default=3)
    cli.add_argument("--job")
    cli.add_argument("--cost", type=float)
    cli.add_argument("--minutes", type=float)
    cli.add_argument("--abandoned", action="store_true")


def version() -> str:
    return hashlib.sha256(
        Path(suite.__file__).read_bytes() + Path(__file__).read_bytes()
    ).hexdigest()


def prepare(args: argparse.Namespace, folder: Path) -> Row:
    if not args.checker:
        raise ValueError("Supply the checker image")
    image = isolated.identity(args.checker)
    if args.operation == "calibrate":
        with isolated.grading():
            suite.calibrate(args.repo, image, secrets.randbits(64))
        return dict(calibrated=True, checker=image, suite=version())
    arms = {}
    for arm in ARMS:
        config = getattr(args, arm)
        ref = getattr(args, arm + "_ref")
        if not config or not config.strip() or not ref:
            raise ValueError("Pin both configurations and harness revisions")
        arms[arm] = dict(config=config, revision=wt.ref(args.repo, ref))
    if arms["baseline"] == arms["candidate"]:
        raise ValueError("Specify a different candidate")
    folder.mkdir(parents=True, exist_ok=False, mode=0o700)
    spec = dict(
        arms=arms,
        checker=image,
        suite=version(),
        base=wt.ref(args.repo, "HEAD"),
        seeds=[secrets.randbits(64) for _ in range(args.trials)],
    )
    trial_metrics.freeze(folder / "plan.json", spec)
    return dict(experiment=args.name, arms=arms, checker=image, trials=args.trials)


def jobs(plan: Row) -> list[tuple[int, str, int]]:
    return [
        (n, arm, phase)
        for n in range(len(plan["seeds"]))
        for arm in (ARMS if n % 2 == 0 else ARMS[::-1])
        for phase in range(len(suite.PHASES))
    ]


def summarize(scores: list[Row]) -> Row:
    pairs: dict[tuple[int, int, str], dict[str, bool]] = {}
    totals: dict[str, Row] = {}
    for arm in ARMS:
        selected = [row for row in scores if row["arm"] == arm]
        for row in selected:
            for case, ok in row["checks"].items():
                pairs.setdefault((row["trial"], row["phase"], case), {})[arm] = ok
        totals[arm] = {
            k: (
                sum(row[k] for row in selected)
                if all(row[k] is not None for row in selected)
                else None
            )
            for k in ("cost", "minutes", "seconds")
        }
        totals[arm]["abandoned"] = sum(row["abandoned"] for row in selected)
    gained = sum(pair["candidate"] and not pair["baseline"] for pair in pairs.values())
    lost = sum(pair["baseline"] and not pair["candidate"] for pair in pairs.values())
    before, after = totals["baseline"], totals["candidate"]
    metrics = ("cost", "minutes", "seconds")
    complete = all(t[k] is not None for t in totals.values() for k in metrics)
    verdict = "hold"
    regressed = any(
        after[k] is not None and before[k] is not None and after[k] > before[k] for k in metrics
    )
    if lost or regressed or after["abandoned"] > before["abandoned"]:
        verdict = "rollback"
    elif (
        complete
        and len({r["trial"] for r in scores}) >= 3
        and not after["abandoned"]
        and all(pair["candidate"] for pair in pairs.values())
        and (gained or any(after[k] < before[k] for k in metrics))
    ):
        verdict = "review"
    return dict(
        recommendation=verdict,
        gained=gained,
        lost=lost,
        tied=len(pairs) - gained - lost,
        totals=totals,
    )


@isolated.grading()
def score(repo: Path, folder: Path, plan: Row, records: list[Row]) -> Row:
    if len(records) != len(jobs(plan)):
        raise ValueError("Finish every assigned session before grading")
    checker = plan["checker"]
    suite.calibrate(repo, checker, plan["seeds"][0])
    scored = []
    for record in records:
        entry = record.copy()
        files = entry.pop("files")
        phase = entry["phase"]
        checks = suite.grade(checker, phase, files, plan["seeds"][entry["trial"]])
        entry["checks"] = {case: ok and not entry["abandoned"] for case, ok in checks.items()}
        scored.append(entry)
    result = dict(name=folder.name, plan=plan, scores=scored, **summarize(scored))
    trial_metrics.freeze(folder / "results.json", result)
    with database(repo) as db:
        append(db, "experiment", result, "experiment:" + folder.name)
    return result


def step(args: argparse.Namespace, folder: Path, plan: Row, records: list[Row]) -> Row:
    index = len(records)
    sequence = jobs(plan)
    if index == len(sequence):
        if args.operation == "next":
            return {"complete": True}
        raise ValueError("All submissions already frozen")
    trial, arm, phase = sequence[index]
    job = f"{trial}-{arm}-{phase}"
    workspace = folder / job
    ticket = folder / (job + ".json")
    files = suite.fixtures(args.repo, phase, records[-1]["files"] if phase else {})
    if workspace.resolve() != workspace:
        raise ValueError("Expected an isolated experiment directory")
    if args.operation == "next":
        if not ticket.exists():
            workspace.mkdir(exist_ok=True)
            for name, source in files.items():
                path = workspace / name
                if path.is_symlink() or (path.exists() and path.read_text() != source):
                    raise ValueError("Inspect the interrupted setup")
                path.write_text(source)
            trial_metrics.freeze(
                ticket, dict(start=time.time(), trial=trial, phase=phase, arm=arm, job=job)
            )
        return dict(
            job=job, workspace=str(workspace), profile=plan["arms"][arm], prompt=suite.prompt(phase)
        )
    if args.job != job or not ticket.exists():
        raise ValueError("Expected the current job ID from next")
    if any(x is not None and (not math.isfinite(x) or x < 0) for x in (args.cost, args.minutes)):
        raise ValueError("Invalid cost or review time")
    record = json.loads(ticket.read_text())
    if not args.abandoned:
        if {p.name for p in workspace.iterdir()} != set(files):
            raise ValueError("Unexpected workspace files")
        files = isolated.files(workspace, list(files))
    seconds = time.time() - record["start"]
    if seconds < 0:
        raise ValueError("Invalid session timing")
    record.update(
        files=files,
        cost=args.cost,
        minutes=args.minutes,
        seconds=seconds,
        abandoned=args.abandoned,
        digest=hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
    )
    trial_metrics.freeze(folder / f"submission-{index}.json", record)
    return dict(job=job, digest=record["digest"], remaining=len(sequence) - index - 1)


def execute(args: argparse.Namespace) -> Row:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", args.name):
        raise ValueError("Invalid experiment name")
    folder = wt.common(args.repo) / "fund-agents/experiments" / args.name
    if args.operation in ("create", "calibrate"):
        return prepare(args, folder)
    plan = json.loads((folder / "plan.json").read_text())
    if plan["suite"] != version():
        raise ValueError("Restore the pinned suite")
    records = []
    for i, (trial, arm, phase) in enumerate(jobs(plan)):
        path = folder / f"submission-{i}.json"
        if not path.exists():
            break
        record = json.loads(path.read_text())
        digest = hashlib.sha256(json.dumps(record["files"], sort_keys=True).encode()).hexdigest()
        if (trial, arm, phase, digest) != (
            record["trial"],
            record["arm"],
            record["phase"],
            record["digest"],
        ):
            raise ValueError("Submission changed")
        records.append(record)
    if args.operation == "score":
        return score(args.repo, folder, plan, records)
    return step(args, folder, plan, records)
