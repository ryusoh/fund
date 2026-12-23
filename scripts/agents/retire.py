"""Release standalone handoffs after their exact squash reaches main."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.registry import registry, snapshot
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


def verify(repo: Path, gates: dict[str, GateItem], commit: str) -> tuple[str, dict[str, bytes]]:
    tip = synced_tip(repo)
    if (
        wt.ref(repo, commit) != commit
        or len(wt.git(repo, "show", "-s", "--format=%P", commit).split()) != 1
    ):
        raise ValueError("Supply the full single-parent squash commit ID")
    scopes: list[str] = []
    patches: dict[str, bytes] = {}
    for name, gate in gates.items():
        if not gate.files or wt.overlaps(scopes, gate.files):
            raise ValueError("Each handoff needs a distinct nonempty scope")
        scopes.extend(gate.files)
        wt.verify_commit(repo, replace(gate, commit=commit), "main")
        patches[name] = wt.git(repo, "diff", *wt.DIFF, commit + "^", commit, "--", *gate.files)
        check_worker(repo, gate, patches[name])
    wt.git(repo, "diff", "--quiet", commit, tip, "--", *scopes)
    paths = wt.git(
        repo,
        "diff",
        "--name-only",
        "--no-renames",
        "--ignore-submodules=none",
        "-z",
        commit + "^",
        commit,
    )
    for path in paths.decode().split("\0"):
        if path and not any(wt.matches(path, root) for root in scopes):
            raise ValueError(f"Unclaimed change in squash: {path}")
    return tip, patches


def retire(repo: Path, task: str, commit: str, apply: bool, also: tuple[str, ...] = ()) -> None:
    names = (task, *also)
    if len(set(names)) != len(names):
        raise ValueError("Supply each task once")
    # Keep history traversal outside the shared writer lock.
    states = snapshot(repo, active=True, task=task)
    gates = {name: candidate(states[name]) for name in names}
    tip, patches = verify(repo, gates, commit)
    if not apply:
        return
    with registry(repo, task=task) as states:
        current = {name: candidate(states[name]) for name in names}
        if current != gates:
            raise ValueError("Handoff changed during verification")
        for name, gate in current.items():
            check_worker(repo, gate, patches[name])
        if synced_tip(repo) != tip:
            raise ValueError("Main changed during verification")
        for gate in current.values():
            gate.status = "SKIPPED"
            gate.commit = commit
            gate.notes = f"Externally delivered in {commit}. {gate.notes}".rstrip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument(
        "--also",
        action="append",
        default=[],
        metavar="TASK",
        help="another handoff in this squash (repeatable)",
    )
    parser.add_argument("commit", help="full squash SHA after fetching and fast-forwarding main")
    parser.add_argument(
        "--apply", action="store_true", help="release scope and preserve the worktree"
    )
    args = parser.parse_args(argv)
    try:
        retire(Path.cwd(), args.task, args.commit, args.apply, tuple(args.also))
    except (KeyError, ValueError, OSError) as error:
        print(f"Reservation preserved: {error}", file=sys.stderr)
        return 1
    names = ",".join([args.task, *args.also])
    print(f"{names} {args.commit} {'released' if args.apply else 'preview'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
