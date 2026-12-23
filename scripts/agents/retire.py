"""Release one standalone handoff after its exact squash reaches main."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.task_harness import registry
from scripts.agents.work_orders import GateItem, TaskState


def candidate(task: TaskState) -> GateItem:
    if task.base_branch != "main" or len(task.gates) != 1:
        raise ValueError("Only standalone main assignments can be retired")
    gate = task.gates[0]
    if gate.status != "REVIEW" or gate.session or gate.checker or not gate.submitted:
        raise ValueError("Expected a submitted host handoff in REVIEW")
    return gate


def synced_tip(repo: Path) -> str:
    tip = wt.ref(repo, "refs/heads/main")
    if tip != wt.ref(repo, "refs/remotes/origin/main"):
        raise ValueError("Synchronize local main with origin/main first")
    return tip


def check_worker(repo: Path, gate: GateItem, patch: bytes) -> None:
    if wt.snapshot(gate) != patch:
        raise ValueError("Worker changed after handoff")
    wt.git(Path(gate.worktree), "diff", "--cached", "--quiet")
    if wt.patch_path(repo, gate).read_bytes() != patch:
        raise ValueError("Saved handoff changed")


def verify(repo: Path, gate: GateItem, commit: str) -> tuple[str, bytes]:
    tip = synced_tip(repo)
    reviewed = replace(gate, commit=commit)
    wt.verify_commit(repo, reviewed, "main")
    if (
        reviewed.commit != commit
        or len(wt.git(repo, "show", "-s", "--format=%P", commit).split()) != 1
    ):
        raise ValueError("Supply the full single-parent squash commit ID")
    patch = wt.git(repo, "diff", *wt.DIFF, commit + "^", commit)
    wt.git(repo, "diff", "--quiet", commit, tip, "--", *gate.files)
    check_worker(repo, gate, patch)
    return tip, patch


def retire(repo: Path, task: str, commit: str, apply: bool) -> None:
    # Keep history traversal outside the shared writer lock.
    with registry(repo, task=task) as states:
        gate = candidate(states[task])
    tip, patch = verify(repo, gate, commit)
    if apply:
        with registry(repo, task=task) as states:
            current = candidate(states[task])
            if current != gate:
                raise ValueError("Handoff changed during verification")
            check_worker(repo, current, patch)
            if synced_tip(repo) != tip:
                raise ValueError("Main changed during verification")
            current.status = "SKIPPED"
            current.commit = commit
            current.notes = f"Externally delivered in {commit}. {current.notes}".rstrip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("commit", help="full squash SHA after fetching and fast-forwarding main")
    parser.add_argument(
        "--apply", action="store_true", help="release scope and preserve the worktree"
    )
    args = parser.parse_args(argv)
    try:
        retire(Path.cwd(), args.task, args.commit, args.apply)
    except (KeyError, ValueError, OSError) as error:
        print(f"Reservation preserved: {error}", file=sys.stderr)
        return 1
    print(f"{args.task} {args.commit} {'released' if args.apply else 'preview'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
