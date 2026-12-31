"""Preview and retire expired workers after checking delivery on main.

The module CLI supports superseded drafts and squashed parent branches. Before using it,
verify the replacement PR and its intent, authorization, ownership, idle
checkout and absence of active dependencies. Path coverage alone cannot
establish supersession. Review the preview before repeating with --apply.
Restore handoff.patch in a fresh checkout of the base in restore.json with
git apply --index. Compare git write-tree with the recorded draft tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.registry import registry, snapshot
from scripts.agents.retire import synced_tip, verify_replay
from scripts.agents.work_orders import GateItem


def replacement_tree(repo: Path, g: GateItem, replacement: str, patch: bytes) -> str:
    """Replay the original draft independently of the replacement on main."""
    if wt.ref(repo, replacement) != replacement or replacement == g.base:
        raise ValueError("Expected the full replacement commit ID")
    wt.git(repo, "merge-base", "--is-ancestor", replacement, synced_tip(repo))
    wt.git(repo, "merge-base", "--is-ancestor", g.base, replacement + "^")
    flags = ("--no-renames", "--name-only", "-z")
    changed = set(wt.git(repo, "diff", *flags, replacement + "^", replacement).split(b"\0"))
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        wt.git(repo, "read-tree", g.base, index=index)
        wt.git(repo, "apply", "--cached", "--whitespace=nowarn", index=index, patch=patch)
        draft = wt.git(repo, "write-tree", index=index).decode().strip()
    paths = set(wt.git(repo, "diff", *flags, g.base, draft).split(b"\0"))
    if not paths <= changed or wt.git(repo, "diff", *wt.DIFF, g.base, draft) != patch:
        raise ValueError("Incomplete replacement or archive replay mismatch")
    return draft


def eligible(g: GateItem, handoff: str | None) -> bool:
    if handoff and g.status == "REVIEW":
        return bool(g.submitted and g.expires > 0 and not g.checker and not g.commit)
    return g.status == "SKIPPED" or bool(handoff and g.status == "DONE")


def check_digest(repo: Path, g: GateItem, draft_digest: str | None) -> None:
    if g.digest and hashlib.sha256(wt.patch_path(repo, g).read_bytes()).hexdigest() != g.digest:
        raise ValueError("Handoff mismatch")
    expected = draft_digest or g.digest
    if expected and hashlib.sha256(wt.snapshot(g)).hexdigest() != expected:
        raise ValueError("Worker changed after preview")


def validate(
    repo: Path,
    g: GateItem,
    head: str,
    handoff: str | None,
    replacement: str | None = None,
    draft_digest: str | None = None,
) -> Path:
    if not eligible(g, handoff) or g.expires > time.time() or g.session or g.pending_check:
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
    if replacement:
        if head != g.base or not (g.digest or draft_digest) or handoff:
            raise ValueError("Expected an original superseded handoff")
        wt.git(tree, "diff", "--cached", "--quiet")
    elif handoff:
        if g.base != head or not g.digest or wt.ref(repo, handoff) != handoff:
            raise ValueError("Expected original worker base and full handoff commit ID")
        wt.git(tree, "diff", "--cached", "--quiet")
    elif wt.git(tree, "status", "--porcelain", "-uall", "--ignore-submodules=none"):
        raise ValueError("Dirty worker")
    if any(line[:1] != b"H" for line in wt.git(tree, "ls-files", "-v", "-z").split(b"\0") if line):
        raise ValueError("Hidden index entries")
    check_digest(repo, g, draft_digest)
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


def verified_patch(repo: Path, g: GateItem, tree: Path, draft_digest: str | None) -> bytes:
    patch = wt.snapshot(g) if draft_digest else wt.patch_path(repo, g).read_bytes()
    if hashlib.sha256(patch).hexdigest() != (draft_digest or g.digest) or wt.snapshot(g) != patch:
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
    *,
    replacement: str | None = None,
    draft_digest: str | None = None,
) -> str:
    if draft_digest and not replacement:
        raise ValueError("Working copies require a replacement")
    if replacement and squash:
        raise ValueError("Separate squash and supersession checks")
    if g.status == "REVIEW" and len(snapshot(repo, task=task)[task].gates) != 1:
        raise ValueError("Preserve grouped reviews")
    tree = validate(repo, g, head, handoff, replacement, draft_digest)
    tip = delivery(repo, head, squash)
    if handoff:
        wt.verify_commit(repo, replace(g, base=squash or g.base, commit=handoff), "main")
    patch = verified_patch(repo, g, tree, draft_digest) if handoff or replacement else None
    draft = replacement_tree(repo, g, replacement, patch) if replacement and patch else None
    if not apply:
        return f"Would archive {len(ignored(tree))} ignored paths and remove {tree}"
    root = wt.common(repo) / "fund-agents" / "archive"
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=root, prefix=tree.name + "-"))
    if patch:
        saved = folder / "handoff.patch"
        saved.write_bytes(patch)
        if draft:
            metadata = dict(
                branch=g.branch,
                base=head,
                draft=draft,
                sha256=draft_digest or g.digest,
                replacement=replacement,
            )
            (folder / "restore.json").write_text(json.dumps(metadata, indent=2))
    evidence = folder / "ignored"
    evidence.mkdir()
    with registry(repo, task=task) as states:
        current = states[task].gate(g.number)
        if current.status == "REVIEW" and len(states[task].gates) != 1:
            raise ValueError("Preserve grouped reviews")
        if current != g or synced_tip(repo) != tip:
            raise ValueError("Assignment or tip changed")
        validate(repo, current, head, handoff, replacement, draft_digest)
        archive(tree, evidence)
        if synced_tip(repo) != tip or ignored(tree):
            raise ValueError(f"Main or ignored files changed. Archive retained in {folder}")
        if patch:
            if (
                saved.read_bytes() != patch
                or verified_patch(repo, current, tree, draft_digest) != patch
            ):
                raise ValueError("Saved patch changed")
            if replacement and replacement_tree(repo, current, replacement, patch) != draft:
                raise ValueError("Archive replay changed")
            if synced_tip(repo) != tip or wt.ref(tree, "HEAD") != head:
                raise ValueError("Checkout changed during archive replay")
            wt.git(tree, "diff", "--cached", "--quiet")
            wt.git(tree, "apply", "--reverse", patch=patch)
        wt.ensure_worker(current)
        if wt.ref(tree, "HEAD") != head or wt.git(
            tree, "status", "--porcelain", "--ignored", "-uall", "--ignore-submodules=none"
        ):
            raise ValueError(f"Worker changed. Archive retained in {folder}")
        wt.git(repo, "worktree", "remove", str(tree))
        if handoff and current.status == "REVIEW":
            current.status = "SKIPPED"
            current.commit = handoff
            current.notes = f"Externally delivered in {handoff}. {current.notes}".rstrip()
        current.worktree = ""
    return f"Removed {tree}. Archive in {folder}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Archive an explicitly verified superseded draft without recording delivery."
    )
    parser.add_argument("task")
    parser.add_argument("gate", type=int)
    proof = parser.add_mutually_exclusive_group(required=True)
    proof.add_argument("--replacement")
    proof.add_argument("--handoff")
    parser.add_argument("--base-squash")
    pins = parser.add_mutually_exclusive_group(required=True)
    pins.add_argument("--digest")
    pins.add_argument("--draft-digest", help="SHA-256 of the independently verified local patch")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    repo = Path.cwd()
    try:
        worker = snapshot(repo, task=args.task)[args.task].gate(args.gate)
        if bool(args.handoff) != bool(args.base_squash):
            raise ValueError("Supply both handoff and parent squash")
        if not (args.handoff or args.replacement) or not (
            args.draft_digest or (args.digest and worker.digest == args.digest)
        ):
            raise ValueError("Expected the verified handoff digest and replacement")
        print(
            retire(
                repo,
                worker,
                worker.base,
                args.base_squash,
                args.apply,
                args.task,
                args.handoff,
                replacement=args.replacement,
                draft_digest=args.draft_digest,
            )
        )
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
