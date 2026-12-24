"""Preview and retire expired workers after checking delivery on main."""

import hashlib
import os
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.registry import registry
from scripts.agents.retire import synced_tip, verify_replay
from scripts.agents.work_orders import GateItem


def validate(repo: Path, g: GateItem, head: str, handoff: str | None) -> Path:
    if (
        (g.status != "SKIPPED" and not (handoff and g.status == "DONE"))
        or g.expires > time.time()
        or g.session
        or g.pending_check
    ):
        raise ValueError("Expected an expired, retired host assignment")
    tree = Path(g.worktree)
    parent = repo.parent / (repo.name + "-worktrees")
    if (
        wt.common(repo).parent != repo
        or tree.resolve() != tree
        or tree.parent != parent
        or not g.token
        or not tree.name.endswith("-" + g.token[:8])
        or g.branch != "agent/" + tree.name
        or wt.common(tree) != wt.common(repo)
    ):
        raise ValueError("Expected the registered linked worker and primary checkout")
    admin = Path(wt.git(tree, "rev-parse", "--absolute-git-dir").decode().strip())
    markers = (
        "locked",
        "index.lock",
        "MERGE_HEAD",
        "CHERRY_PICK_HEAD",
        "REVERT_HEAD",
        "rebase-merge",
        "rebase-apply",
        "sequencer",
        "BISECT_START",
    )
    if os.getenv("GIT_INDEX_FILE") or any((admin / marker).exists() for marker in markers):
        raise ValueError("Worker has an active operation or foreign index")
    wt.ensure_worker(g)
    if head != wt.ref(tree, "HEAD") or head != wt.ref(repo, "refs/heads/" + g.branch):
        raise ValueError("Worker tip changed")
    if handoff:
        if g.base != head or not g.digest or wt.ref(repo, handoff) != handoff:
            raise ValueError("Expected original worker base and full handoff commit ID")
        wt.verify_commit(repo, replace(g, commit=handoff), "main")
        wt.git(tree, "diff", "--cached", "--quiet")
    elif wt.git(tree, "status", "--porcelain", "-uall", "--ignore-submodules=none"):
        raise ValueError("Dirty worker")
    if any(line[:1] != b"H" for line in wt.git(tree, "ls-files", "-v", "-z").split(b"\0") if line):
        raise ValueError("Hidden index entries")
    if g.digest and (
        hashlib.sha256(wt.snapshot(g)).hexdigest() != g.digest
        or hashlib.sha256(wt.patch_path(repo, g).read_bytes()).hexdigest() != g.digest
    ):
        raise ValueError("Handoff mismatch")
    return tree


def delivery(repo: Path, head: str, squash: str | None) -> str:
    tip = synced_tip(repo)
    if squash is None:
        wt.git(repo, "merge-base", "--is-ancestor", head, tip)
    else:
        if wt.ref(repo, squash) != squash or any(
            len(wt.git(repo, "show", "-s", "--format=%P", rev).split()) != 1
            for rev in (head, squash)
        ):
            raise ValueError("Expected a full squash ID")
        wt.git(repo, "merge-base", "--is-ancestor", squash, tip)
        wt.git(repo, "merge-base", "--is-ancestor", head + "^", squash + "^")
        verify_replay(repo, head, squash)
    return tip


def ignored(tree: Path) -> list[Path]:
    rows = wt.git(tree, "status", "--ignored", "--porcelain", "-z", "--no-renames", "-unormal")
    return [Path(os.fsdecode(row[3:])) for row in rows.split(b"\0") if row.startswith(b"!! ")]


def archive(tree: Path, folder: Path) -> None:
    # Renaming preserves late writes through open descriptors and symlinks.
    for name in ignored(tree):
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        (tree / name).rename(dest)


def verified_patch(repo: Path, g: GateItem, tree: Path) -> bytes:
    patch = wt.patch_path(repo, g).read_bytes()
    if hashlib.sha256(patch).hexdigest() != g.digest or wt.snapshot(g) != patch:
        raise ValueError("Worker changed since handoff")
    wt.git(tree, "apply", "--reverse", "--check", patch=patch)
    return patch


def retire(
    repo: Path,
    g: GateItem,
    head: str,
    squash: str | None,
    apply: bool,
    task: str,
    handoff: str | None = None,
) -> str:
    tree = validate(repo, g, head, handoff)
    tip = delivery(repo, head, squash)
    patch = verified_patch(repo, g, tree) if handoff else None
    if not apply:
        return f"Would archive {len(ignored(tree))} ignored paths and remove {tree}"
    root = wt.common(repo) / "fund-agents" / "archive"
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=root, prefix=tree.name + "-"))
    if patch:
        (folder / "handoff.patch").write_bytes(patch)
    evidence = folder / "ignored"
    evidence.mkdir()
    with registry(repo, task=task) as states:
        current = states[task].gate(g.number)
        if current != g or synced_tip(repo) != tip:
            raise ValueError("Assignment or tip changed")
        validate(repo, current, head, handoff)
        archive(tree, evidence)
        if synced_tip(repo) != tip or ignored(tree):
            raise ValueError(f"Main or ignored files changed. Archive retained in {folder}")
        if patch:
            if verified_patch(repo, current, tree) != patch:
                raise ValueError("Saved patch changed")
            wt.git(tree, "apply", "--reverse", patch=patch)
        wt.ensure_worker(current)
        if wt.ref(tree, "HEAD") != head or wt.git(
            tree, "status", "--porcelain", "--ignored", "-uall", "--ignore-submodules=none"
        ):
            raise ValueError(f"Worker changed. Archive retained in {folder}")
        wt.git(repo, "worktree", "remove", str(tree))
        current.worktree = ""
    return f"Removed {tree}. Archive in {folder}"
