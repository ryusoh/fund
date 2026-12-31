"""Git operations for isolated writers and reviewed, content-checked handoffs."""

from __future__ import annotations

import hashlib
import os
import re
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from scripts.agents.work_orders import GateItem

DIFF = ("--binary", "--full-index", "--no-renames", "--no-ext-diff", "--no-textconv")


class Paused(subprocess.SubprocessError):
    """An enrolled operation reached a stop condition."""


_REMAINING: ContextVar[Callable[[], float] | None] = ContextVar("remaining", default=None)


@contextmanager
def monitor(remaining: Callable[[], float]) -> Iterator[None]:
    token = _REMAINING.set(remaining)
    try:
        remaining()
        yield
        remaining()
    finally:
        _REMAINING.reset(token)


def run_checked(
    command: list[str],
    *,
    input: bytes | None = None,
    timeout: int | None = None,
    check: bool = True,
    **kwargs: Any,
) -> subprocess.CompletedProcess[bytes]:
    """Stop only this command's process group when a monitored order is paused."""
    remaining = _REMAINING.get()
    if remaining is None:
        return subprocess.run(command, input=input, timeout=timeout, check=check, **kwargs)
    remaining()
    end = time.monotonic() + timeout if timeout else float("inf")
    with ExitStack() as stack:
        # Input remains readable across polls even if the adapter starts slowly.
        stream = None
        if input is not None:
            stream = stack.enter_context(tempfile.TemporaryFile())
            stream.write(input)
            stream.seek(0)
        child = stack.enter_context(
            subprocess.Popen(command, stdin=stream, start_new_session=True, **kwargs)
        )
        try:
            while True:
                delay = min(0.5, remaining(), end - time.monotonic())
                if delay <= 0:
                    raise subprocess.TimeoutExpired(command, timeout or 0)
                try:
                    out, err = child.communicate(timeout=delay)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except BaseException:
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
            raise
        remaining()
        result = subprocess.CompletedProcess(command, child.returncode, out, err)
        if check:
            result.check_returncode()
        return result


def git(repo: Path, *args: str, index: Path | None = None, patch: bytes | None = None) -> bytes:
    # Path inventories and replayable patches must include gitlinks even under local diff settings.
    if args and args[0] == "diff":
        args = ("diff", "--ignore-submodules=none", "--submodule=short", *args[1:])
    env = os.environ.copy()
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    result = run_checked(
        ["git", "--literal-pathspecs", *args],
        cwd=repo,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        input=patch,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or f"git {args[0]} failed")
    return result.stdout


def ref(repo: Path, name: str) -> str:
    return (
        git(repo, "rev-parse", "--verify", "--end-of-options", name + "^{commit}").decode().strip()
    )


_COMMON: ContextVar[tuple[Path, Path] | None] = ContextVar("git_common", default=None)


@contextmanager
def bind_common(repo: Path) -> Iterator[None]:
    """Pin Git's registry directory for one run, including its worker contexts."""
    token = _COMMON.set((repo, common(repo)))
    try:
        yield
    finally:
        _COMMON.reset(token)


def common(repo: Path) -> Path:
    binding = _COMMON.get()
    if binding is not None and binding[0] == repo:
        return binding[1]
    return Path(
        git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    )


def matches(path: str, root: str) -> bool:
    return path == root or path.startswith(root + "/")


def overlaps(a: list[str], b: list[str]) -> bool:
    return any(
        matches(x.casefold(), y.casefold()) or matches(y.casefold(), x.casefold())
        for x in a
        for y in b
    )


def provision(repo: Path, gate: GateItem, node: bool) -> list[str]:
    """Leave failed worktrees available for inspection, including setup errors."""
    tree = Path(gate.worktree)
    git(repo, "worktree", "add", "-b", gate.branch, str(tree), gate.base)
    primary = common(repo).parent
    missing = []
    if (tree / "requirements-dev.txt").exists():
        requirements = ["requirements.txt", "requirements-dev.txt"]
        if (primary / "venv/bin/python").is_file() and all(
            (primary / f).is_file()
            and (tree / f).is_file()
            and (tree / f).read_bytes() == (primary / f).read_bytes()
            for f in requirements
        ):
            (tree / "venv").symlink_to(primary / "venv", target_is_directory=True)
        else:
            missing.append("Create a private venv and install requirements-dev.txt")
    if (tree / "package-lock.json").exists():
        if node:
            run_checked(
                ["npm", "ci", "--prefer-offline", "--no-audit", "--no-fund"],
                cwd=tree,
                stdout=subprocess.DEVNULL,
                timeout=300,
            )
        else:
            missing.append("Run npm ci in this worktree before JS checks or Husky commits")
    return missing


def ensure_worker(g: GateItem) -> Path:
    tree = Path(g.worktree)
    if git(tree, "branch", "--show-current").decode().strip() != g.branch:
        raise ValueError("Worker branch changed")
    git(tree, "merge-base", "--is-ancestor", g.base, "HEAD")
    return tree


def snapshot(g: GateItem, *, exact: bool = False) -> bytes:
    """Include untracked files without changing the worker's real Git index."""
    tree = ensure_worker(g)
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / "index"
        git(tree, "read-tree", "HEAD", index=index)
        git(tree, "add", "-A", "--", ".", index=index)
        # With renames disabled each raw record has one NUL-delimited path.
        # Git inserts an extra NUL before the patch, which may itself be binary.
        result = git(tree, "diff", "--cached", *DIFF, "--raw", "-z", g.base, index=index)
        if not result:
            raise ValueError("Empty handoff")
        raw, _, patch = result.partition(b"\0\0")
        fields = raw.decode().split("\0")
        if not patch or len(fields) % 2:
            raise ValueError("Malformed handoff diff")
        for path in fields[1::2]:
            if (exact and path not in g.files) or not any(matches(path, root) for root in g.files):
                raise ValueError(f"Outside write scope: {path}")
        return patch


def verify_protected(repo: Path, g: GateItem, revision: str) -> None:
    """Only tracked regular files outside the write scope may supply pinned checks."""
    if not g.protected:
        return
    if overlaps(g.protected, g.files):
        raise ValueError("Protected inputs overlap the write scope")
    for path in g.protected:
        entry = git(repo, "ls-tree", g.protected_base, "--", path)
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            raise ValueError(f"Protected input missing or not a regular file: {path}")
    if git(repo, "diff", "--name-only", g.protected_base, revision, "--", *g.protected):
        raise ValueError("Protected acceptance inputs changed. Register a new plan.")


def verify_commit(repo: Path, g: GateItem, branch: str) -> None:
    """Require the exact reviewed delta on a descendant of the assigned base."""
    if not g.evidence.strip() or not re.fullmatch(r"[a-f0-9]{7,64}", g.commit):
        raise ValueError("Missing verification evidence or invalid commit SHA")
    sha = ref(repo, g.commit)
    git(repo, "merge-base", "--is-ancestor", g.base, sha + "^")
    git(repo, "merge-base", "--is-ancestor", sha, "refs/heads/" + branch)
    verify_protected(repo, g, sha)
    verify_protected(repo, g, "refs/heads/" + branch)
    delta = git(repo, "diff", *DIFF, sha + "^", sha, "--", *g.files)
    if not delta or hashlib.sha256(delta).hexdigest() != g.digest:
        raise ValueError("Commit does not contain the reviewed change")
    g.commit = sha


def patch_path(repo: Path, g: GateItem) -> Path:
    return common(repo) / "fund-agents" / (g.token + ".patch")


def integrate(repo: Path, g: GateItem, branch: str) -> None:
    """Apply only to a clean integration branch based on the latest local base."""
    current = git(repo, "branch", "--show-current").decode().strip()
    if (
        not current
        or current.startswith("agent/")
        or current in (branch, "main")
        or common(repo).parent == repo
    ):
        raise ValueError("Use a separate linked integration branch")
    git(repo, "merge-base", "--is-ancestor", "refs/heads/" + branch, "HEAD")
    if git(repo, "status", "--porcelain"):
        raise ValueError("Integration worktree must be clean")
    verify_protected(repo, g, "HEAD")
    patch = patch_path(repo, g).read_bytes()
    if not patch or hashlib.sha256(patch).hexdigest() != g.digest or snapshot(g) != patch:
        raise ValueError("Worker changed after handoff")
    git(repo, "apply", "--index", "--check", patch=patch)
    git(repo, "apply", "--index", patch=patch)


def cleanup(repo: Path, g: GateItem) -> None:
    tree = ensure_worker(g)
    if git(tree, "status", "--porcelain") or hashlib.sha256(snapshot(g)).hexdigest() != g.digest:
        raise ValueError("Dirty or changed worktree, preserving it")
    git(repo, "worktree", "remove", g.worktree)
    g.worktree = ""
