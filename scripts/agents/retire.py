"""Release standalone reservations after their exact squash reaches main."""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.registry import ACTIVE, States, registry, snapshot
from scripts.agents.work_orders import GateItem, TaskState

RAW_DELTA = ("diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--ignore-submodules=none")


def standalone(task: TaskState, historical: bool = False) -> GateItem:
    if len(task.gates) != 1 or (not historical and task.base_branch != "main"):
        raise ValueError("Only standalone main assignments can be retired")
    return task.gates[0]


def candidate(repo: Path, task: TaskState, historical: bool) -> GateItem:
    gate = standalone(task, historical)
    if historical:
        if not 0 < gate.expires <= time.time() or gate.pending_check or gate.commit:
            raise ValueError("Expected an expired, idle handoff")
        if (
            task.base_branch != "main"
            and wt.ref(repo, "refs/heads/" + task.base_branch) != gate.base
        ):
            raise ValueError("Stacked base moved")
        worker = wt.ensure_worker(gate)
        if wt.common(worker) != wt.common(repo) or wt.ref(worker, "HEAD") != gate.base:
            raise ValueError("Expected the original linked checkout")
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


def verify_replay(repo: Path, head: str, commit: str) -> None:
    """Prove both literal patch replay and a clean Git merge produce the entire squash."""
    parent = commit + "^"
    target = wt.git(repo, "rev-parse", commit + "^{tree}")
    flags = ("--ignore-submodules=none", "--submodule=short")
    patch = wt.git(repo, "diff", *wt.DIFF, *flags, head + "^", head)
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        wt.git(repo, "read-tree", parent, index=index)
        wt.git(
            repo,
            "apply",
            "--cached",
            "--no-ignore-whitespace",
            "--whitespace=nowarn",
            index=index,
            patch=patch,
        )
        if wt.git(repo, "write-tree", index=index) != target:
            raise ValueError("Replayed PR does not match the squash tree")
    if wt.git(repo, "merge-tree", "--write-tree", parent, head) != target:
        raise ValueError("Merged PR does not match the squash tree")


def integration_head(repo: Path, commit: str, pr: int, historical: bool = False) -> str:
    """Bind coordinator edits to the original single-commit PR on origin."""
    subject = wt.git(repo, "show", "-s", "--format=%s", commit).decode().strip()
    if pr < 1 or not subject.endswith(f"(#{pr})"):
        raise ValueError("PR number does not match squash subject")
    ref = f"refs/pull/{pr}/head"
    remote = wt.git(repo, "ls-remote", "--exit-code", "origin", ref).decode().split()
    if len(remote) != 2 or remote[1] != ref:
        raise ValueError("Expected exactly one upstream PR head")
    head = remote[0]
    if head == commit or len(wt.git(repo, "show", "-s", "--format=%P", head).split()) != 1:
        raise ValueError("A distinct single-parent PR head is required")
    if historical:
        # A stacked parent may have landed by squash. Merging it into the
        # pre-delivery tree must contribute no content, even outside our scope.
        parent = commit + "^"
        if wt.git(repo, "merge-tree", "--write-tree", parent, head + "^") != wt.git(
            repo, "rev-parse", parent + "^{tree}"
        ):
            raise ValueError("Undelivered PR base")
    else:
        wt.git(repo, "merge-base", "--is-ancestor", head + "^", commit + "^")
    # Compare paths, modes and complete before/after object IDs, including gitlinks.
    if wt.git(repo, *RAW_DELTA, head + "^", head) != wt.git(repo, *RAW_DELTA, commit + "^", commit):
        if historical:
            raise ValueError("Historical delivery requires identical PR and squash deltas")
        paths = ("diff", "--name-status", "-z", "--no-renames", "--ignore-submodules=none")
        if wt.git(repo, *paths, head + "^", head) != wt.git(repo, *paths, commit + "^", commit):
            raise ValueError("Upstream PR paths or change types differ from squash")
        verify_replay(repo, head, commit)
    return head


def check_owners(states: States, extra: list[str], later: set[str]) -> None:
    for task in states.values():
        for g in task.gates:
            if g.status in ACTIVE and g.base not in later and wt.overlaps(g.files, extra):
                raise ValueError(f"Additional reservation in squash: {task.task_id}/{g.number}")


def squash_tip(repo: Path, commit: str) -> str:
    tip = synced_tip(repo)
    if (
        wt.ref(repo, commit) != commit
        or len(wt.git(repo, "show", "-s", "--format=%P", commit).split()) != 1
    ):
        raise ValueError("Supply the full single-parent squash commit ID")
    wt.git(repo, "merge-base", "--is-ancestor", commit, tip)
    return tip


def direct_candidate(task: TaskState, owned: bool) -> GateItem:
    g = standalone(task)
    if g.status != "IN_PROGRESS" or not g.token or not g.files or g.expires <= 0:
        raise ValueError("Expected an assigned direct worker")
    if owned:
        if Path.cwd() != Path(g.worktree) or g.expires <= time.time():
            raise ValueError("Run from the assigned checkout with a live lease")
    elif g.expires > time.time():
        raise ValueError("Expected an expired worker")
    if any(
        (
            g.checker,
            g.session,
            g.pending_check,
            g.submitted,
            g.evidence,
            g.digest,
            g.commit,
            g.changed,
            g.approval,
            g.verdict,
            g.reviewer,
            g.screenshots,
        )
    ):
        raise ValueError("Worker has review or execution evidence")
    return g


def clean_direct(repo: Path, g: GateItem, head: str) -> None:
    worker = wt.ensure_worker(g)
    if (
        wt.common(worker) != wt.common(repo)
        or wt.ref(worker, "HEAD") != head
        or wt.patch_path(repo, g).exists()
        or wt.git(
            worker,
            "--no-optional-locks",
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--ignore-submodules=none",
        )
    ):
        raise ValueError("Expected a clean local worker at the exact upstream head")


def retire_direct(repo: Path, task: str, commit: str, pr: int, apply: bool, owned: bool) -> None:
    original = snapshot(repo, active=True, task=task)[task]
    g = direct_candidate(original, owned)
    tip = squash_tip(repo, commit)
    head = integration_head(repo, commit, pr)
    wt.git(repo, "merge-base", "--is-ancestor", g.base, head + "^")
    full = wt.git(repo, *RAW_DELTA, head + "^", head)
    if (
        not full
        or full != wt.git(repo, *RAW_DELTA, commit + "^", commit)
        or full != wt.git(repo, *RAW_DELTA, g.base, head, "--", *g.files)
    ):
        raise ValueError("Expected identical complete worker, scope and squash deltas")
    wt.git(repo, "diff", "--quiet", "--ignore-submodules=none", commit, tip, "--", *g.files)
    clean_direct(repo, g, head)
    if not apply:
        return
    with registry(repo, task=task) as states:
        current = states[task]
        if current != original:
            raise ValueError("Assignment changed during verification")
        clean_direct(repo, g, head)
        if synced_tip(repo) != tip:
            raise ValueError("Main changed during verification")
        gate = direct_candidate(current, owned)
        gate.status = "SKIPPED"
        gate.commit = commit
        mode = "Owner" if owned else "Expired worker"
        gate.notes = f"{mode} delivered in {commit}. PR #{pr} at {head}. {gate.notes}".rstrip()


def verify(
    repo: Path,
    gates: dict[str, GateItem],
    commit: str,
    pr: int | None = None,
    historical: bool = False,
) -> tuple[str, dict[str, bytes], list[str], str]:
    tip = squash_tip(repo, commit)
    if historical and pr is None:
        raise ValueError("Historical delivery requires --pr")
    source = integration_head(repo, commit, pr, historical) if pr is not None else commit
    scopes: list[str] = []
    patches: dict[str, bytes] = {}
    for name, gate in gates.items():
        if not gate.files or wt.overlaps(scopes, gate.files):
            raise ValueError("Each handoff needs a distinct nonempty scope")
        scopes.extend(gate.files)
        patches[name] = wt.git(
            repo,
            "diff",
            *wt.DIFF,
            "--ignore-submodules=none",
            "--submodule=short",
            source + "^",
            source,
            "--",
            *gate.files,
        )
        if pr is None:
            wt.verify_commit(repo, replace(gate, commit=commit), "main")
        else:
            wt.git(repo, "merge-base", "--is-ancestor", gate.base, source + "^")
            if (
                not gate.evidence.strip()
                or not patches[name]
                or hashlib.sha256(patches[name]).hexdigest() != gate.digest
            ):
                raise ValueError("Upstream PR does not contain the reviewed change")
        check_worker(repo, gate, patches[name])
    if not historical:
        wt.git(repo, "diff", "--quiet", "--ignore-submodules=none", commit, tip, "--", *scopes)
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
    extra = [
        path
        for path in paths.decode().split("\0")
        if path and not any(wt.matches(path, root) for root in scopes)
    ]
    return tip, patches, extra, source


def retire(
    repo: Path,
    task: str,
    commit: str,
    apply: bool,
    also: tuple[str, ...] = (),
    pr: int | None = None,
    historical: bool = False,
) -> None:
    names = (task, *also)
    if len(set(names)) != len(names):
        raise ValueError("Supply each task once")
    # Keep history traversal outside the shared writer lock.
    states = snapshot(repo, active=True, task=task)
    gates = {name: candidate(repo, states[name], historical) for name in names}
    bases = {name: states[name].base_branch for name in names}
    tip, patches, extra, head = verify(repo, gates, commit, pr, historical)
    if extra and pr is None:
        raise ValueError(f"Unclaimed change in squash: {extra[0]}")
    source = ""
    later: set[str] = set()
    if pr is not None:
        source = f" PR #{pr} at {head}."
        later = set(
            wt.git(repo, "rev-list", "--ancestry-path", f"{commit}..{tip}").decode().split()
        )
        later.add(commit)
        check_owners(states, extra, later)
    if not apply:
        return
    with registry(repo, task=task) as states:
        current = {name: candidate(repo, states[name], historical) for name in names}
        check_owners(states, extra, later)
        if current != gates or any(states[name].base_branch != bases[name] for name in names):
            raise ValueError("Handoff changed during verification")
        for name, gate in current.items():
            check_worker(repo, gate, patches[name])
        if synced_tip(repo) != tip:
            raise ValueError("Main changed during verification")
        for gate in current.values():
            gate.status = "SKIPPED"
            gate.commit = commit
            gate.notes = f"Externally delivered in {commit}.{source} {gate.notes}".rstrip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    direct = parser.add_mutually_exclusive_group()
    direct.add_argument(
        "--historical",
        action="store_true",
        help="verify expired handoffs against an exact --pr squash, allowing later edits and squashed bases",
    )
    direct.add_argument(
        "--own-worker",
        action="store_true",
        help="verify a delivered direct PR from its live assigned checkout",
    )
    direct.add_argument(
        "--expired-worker",
        action="store_true",
        help="verify one expired direct worker against --pr",
    )
    parser.add_argument(
        "--also",
        action="append",
        default=[],
        metavar="TASK",
        help="another handoff in this squash (repeatable)",
    )
    parser.add_argument(
        "--pr",
        type=int,
        help="verify coordinator edits or shifted patches against origin's PR head (commit must be available locally)",
    )
    parser.add_argument("commit", help="full squash SHA after fetching and fast-forwarding main")
    parser.add_argument(
        "--apply", action="store_true", help="release scope and preserve the worktree"
    )
    args = parser.parse_args(argv)
    try:
        if args.expired_worker or args.own_worker:
            if args.also or args.pr is None:
                raise ValueError("Direct worker requires --pr and no --also")
            retire_direct(Path.cwd(), args.task, args.commit, args.pr, args.apply, args.own_worker)
        else:
            retire(
                Path.cwd(),
                args.task,
                args.commit,
                args.apply,
                tuple(args.also),
                args.pr,
                args.historical,
            )
    except (KeyError, ValueError, OSError) as error:
        print(f"Reservation preserved: {error}", file=sys.stderr)
        return 1
    names = ",".join([args.task, *args.also])
    print(f"{names} {args.commit} {'released' if args.apply else 'preview'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
