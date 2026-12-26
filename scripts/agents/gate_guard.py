"""Serialize full gates and bind verification to the checkout under test.

A red gate (``make verify``, ``make precommit-fix``) over an untouched worktree
cannot go green — rerunning it only burns time. Take a snapshot before running
the gate, and check it before retrying::

    SNAP=$(python3 -m scripts.agents.gate_guard snapshot)
    make verify                                          # fails
    python3 -m scripts.agents.gate_guard check "$SNAP"   # unchanged -> exit 1, edit first

The fingerprint covers ``git status --porcelain``, the tracked diff against
``HEAD``, and the contents of untracked files, so any edit — staged, unstaged,
or to a brand-new file — changes it.
"""

from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import math
import os
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import NamedTuple

DEFAULT_TELEMETRY_REL = Path(".agents") / "state" / "gate_telemetry.jsonl"


def _git(repo: Path, *args: str) -> bytes:
    """Run a git command in ``repo`` and return raw stdout."""
    result = subprocess.run(
        ["git", "--no-optional-locks", *args],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    return result.stdout


class Snapshot(NamedTuple):
    index_digest: bytes
    fingerprint: str


def _snapshot(repo: Path) -> Snapshot:
    """Separate the branch and index from inputs that formatters can rewrite."""
    digest = hashlib.sha256()
    digest.update(_git(repo, "branch", "--show-current"))
    digest.update(_git(repo, "rev-parse", "HEAD"))
    digest.update(_git(repo, "diff", "--cached", "--raw", "--no-abbrev", "-z"))
    index = digest.digest()
    digest.update(_git(repo, "status", "--porcelain=v1", "-z"))
    digest.update(_git(repo, "diff", "HEAD", "--binary", "--no-ext-diff", "--no-textconv"))
    others = _git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    for raw in sorted(others.split(b"\0")):
        if not raw:
            continue
        path = repo / os.fsdecode(raw)
        mode = path.lstat().st_mode
        digest.update(raw + b"\0" + str(mode).encode() + b"\0")
        if stat.S_ISLNK(mode):
            digest.update(os.fsencode(os.readlink(path)) + b"\0")
        elif stat.S_ISREG(mode):
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    return Snapshot(index, digest.hexdigest())


def worktree_fingerprint(repo: Path) -> str:
    return _snapshot(repo).fingerprint


def record_gate_telemetry(
    repo: Path,
    gate: str,
    status: str,
    reason: str = "",
    telemetry_path: Path | None = None,
    *,
    wait_seconds: float | None = None,
    run_seconds: float | None = None,
) -> Path:
    """Append a compact gate-execution telemetry event to .agents/state/gate_telemetry.jsonl."""
    out_path = telemetry_path or (repo / DEFAULT_TELEMETRY_REL)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    head = _git(repo, "rev-parse", "--short", "HEAD").decode("utf-8", errors="replace").strip()
    event: dict[str, str | float] = {
        "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "head": head,
        "gate": gate,
        "status": status,
        "reason": reason,
    }
    if wait_seconds is not None and run_seconds is not None:
        event.update(wait_seconds=wait_seconds, run_seconds=run_seconds)
    if telemetry_path is None:
        common = Path(
            _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
        )
        shared = common / "fund-agents/gates.jsonl"
        shared.parent.mkdir(exist_ok=True)
        event["id"] = uuid.uuid4().hex
        event["checkout"] = hashlib.sha256(str(repo.resolve()).encode()).hexdigest()
        public = {k: v for k, v in event.items() if k != "reason"}
        with shared.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(public, separators=(",", ":")) + "\n")
    with out_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, separators=(",", ":")) + "\n")
    return out_path


def _wait_for_lock(fd: int, started: float, limit: float | None) -> None:
    if limit is None:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return
    deadline = started + limit
    interval = min(0.25, limit / 10)
    while (remaining := deadline - time.monotonic()) > 0:
        time.sleep(min(interval, remaining))
        if time.monotonic() >= deadline:
            break
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            continue
    raise TimeoutError


def acquire_gate(fd: int, target: str, limit: float | None = None) -> float:
    """Signal contention before sleeping, while keeping the same lock across make."""
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return 0.0
    except BlockingIOError:
        started = time.monotonic()
        if limit != 0:
            print(
                f"{target} waiting for the shared gate across worktrees",
                file=sys.stderr,
                flush=True,
            )
        _wait_for_lock(fd, started, limit)
        waited = time.monotonic() - started
        print(f"{target} acquired the shared gate after {waited:.1f}s", file=sys.stderr, flush=True)
        return waited


def run_gate(repo: Path, target: str, limit: float | None) -> int:
    common = Path(
        _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()
    )
    requested = _snapshot(repo)
    with (common / "fund-gate.lock").open("a") as lock:
        fd = lock.fileno()
        try:
            waited = acquire_gate(fd, target, limit)
        except TimeoutError:
            print(f"{target} did not run: shared gate busy after {limit}s", file=sys.stderr)
            return 1
        if waited and requested != _snapshot(repo):
            print(f"{target} did not run: checkout changed while waiting", file=sys.stderr)
            return 1

        def make(goal: str) -> int:
            return subprocess.run(["make", goal], cwd=repo, check=False, pass_fds=(fd,)).returncode

        started = time.monotonic()
        code = 0
        reason = ""
        if target == "precommit-fix":
            # Formatters can change sources, but never the branch, HEAD or staging area.
            code = make("_gate-fix")
            fixed = _snapshot(repo)
            if not code and requested.index_digest != fixed.index_digest:
                reason = "branch or index changed during fixes"
            requested = fixed
        if not code and not reason:
            code = make("_locked-" + target)
        final = _snapshot(repo)
        if not code and final != requested:
            reason = "checkout changed during verification"
        if reason:
            print(f"{target} failed: {reason}", file=sys.stderr)
            code = 1
        record_gate_telemetry(
            repo,
            target,
            "pass" if code == 0 else "fail",
            reason,
            wait_seconds=waited,
            run_seconds=time.monotonic() - started,
        )
        if target == "precommit-fix":
            from scripts.agents.review_report import local_report

            print(local_report(repo, code, final.fingerprint))
        return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hash the worktree so a failed gate is not rerun on an unchanged tree.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Serialize full gates across linked worktrees.")
    run.add_argument("target", choices=["test", "precommit", "precommit-fix", "verify"])
    run.add_argument("--repo", type=Path, default=Path.cwd())
    run.add_argument(
        "--wait-seconds",
        type=float,
        default=os.environ.get("GATE_WAIT_SECONDS"),
        help="Limit lock wait (GATE_WAIT_SECONDS). Zero fails immediately if busy.",
    )
    snap = sub.add_parser("snapshot", help="Print the current worktree fingerprint.")
    snap.add_argument("--repo", type=Path, default=Path.cwd())
    check = sub.add_parser(
        "check",
        help="Exit 0 if the worktree changed since SNAPSHOT, 1 if unchanged.",
    )
    check.add_argument("snapshot", help="Fingerprint from an earlier `snapshot` run.")
    check.add_argument("--repo", type=Path, default=Path.cwd())
    rec = sub.add_parser(
        "record",
        help="Append a local gate pass/fail telemetry event for /retro.",
    )
    rec.add_argument("--repo", type=Path, default=Path.cwd())
    rec.add_argument("--gate", required=True, help="Gate name (e.g. precommit-fix, verify).")
    rec.add_argument("--status", required=True, choices=["pass", "fail"])
    rec.add_argument("--reason", default="", help="Optional short failure tag or hook name.")
    rec.add_argument("--out", type=Path, default=None, help="Override telemetry JSONL path.")
    args = parser.parse_args(argv)

    if args.command == "run":
        limit = args.wait_seconds
        if limit is not None and (not math.isfinite(limit) or limit < 0):
            parser.error("GATE_WAIT_SECONDS must be finite and nonnegative.")
        return run_gate(args.repo, args.target, limit)

    if args.command == "record":
        try:
            out_path = record_gate_telemetry(
                args.repo,
                gate=args.gate,
                status=args.status,
                reason=args.reason,
                telemetry_path=args.out,
            )
        except FileNotFoundError:
            parser.error("git not found on PATH.")
        except subprocess.CalledProcessError as exc:
            parser.error(f"git failed ({' '.join(exc.cmd)}): {exc.stderr.decode().strip()}")
        print(out_path)
        return 0

    try:
        fingerprint = worktree_fingerprint(args.repo)
    except FileNotFoundError:
        parser.error("git not found on PATH.")
    except subprocess.CalledProcessError as exc:
        parser.error(f"git failed ({' '.join(exc.cmd)}): {exc.stderr.decode().strip()}")

    if args.command == "snapshot":
        print(fingerprint)
        return 0
    if fingerprint == args.snapshot:
        print(
            "worktree unchanged since snapshot — edit something before rerunning the gate",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
