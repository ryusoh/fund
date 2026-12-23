"""Worktree snapshot guard: don't rerun a failed gate on an unchanged tree.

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
import subprocess
import sys
import time
import uuid
from pathlib import Path

DEFAULT_TELEMETRY_REL = Path(".agents") / "state" / "gate_telemetry.jsonl"


def _git(repo: Path, *args: str) -> bytes:
    """Run a git command in ``repo`` and return raw stdout."""
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        check=True,
    )
    return result.stdout


def worktree_fingerprint(repo: Path) -> str:
    """Return a hash of the worktree: status, tracked diff, untracked contents."""
    digest = hashlib.sha256()
    digest.update(_git(repo, "rev-parse", "HEAD"))
    digest.update(_git(repo, "status", "--porcelain=v1", "-z"))
    digest.update(_git(repo, "diff", "HEAD", "--binary"))
    others = _git(repo, "ls-files", "--others", "--exclude-standard", "-z")
    for raw in sorted(others.split(b"\0")):
        if not raw:
            continue
        path = repo / raw.decode("utf-8", errors="surrogateescape")
        try:
            digest.update(raw)
            digest.update(path.read_bytes())
        except OSError:
            continue
    return digest.hexdigest()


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


def acquire_gate(fd: int, target: str) -> float:
    """Signal contention before sleeping, while keeping the same lock across make."""
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return 0.0
    except BlockingIOError:
        started = time.monotonic()
        print(f"{target} waiting for the shared gate across worktrees", file=sys.stderr, flush=True)
        fcntl.flock(fd, fcntl.LOCK_EX)
        waited = time.monotonic() - started
        print(f"{target} acquired the shared gate after {waited:.1f}s", file=sys.stderr, flush=True)
        return waited


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Hash the worktree so a failed gate is not rerun on an unchanged tree.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Serialize full gates across linked worktrees.")
    run.add_argument("target", choices=["test", "precommit", "precommit-fix", "verify"])
    run.add_argument("--repo", type=Path, default=Path.cwd())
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
        common = Path(
            _git(args.repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
            .decode()
            .strip()
        )
        with (common / "fund-gate.lock").open("a") as lock:
            waited = acquire_gate(lock.fileno(), args.target)
            started = time.monotonic()
            code = subprocess.run(
                ["make", "_locked-" + args.target],
                cwd=args.repo,
                check=False,
                pass_fds=(lock.fileno(),),
            ).returncode
            record_gate_telemetry(
                args.repo,
                args.target,
                "pass" if code == 0 else "fail",
                wait_seconds=waited,
                run_seconds=time.monotonic() - started,
            )
            if args.target == "precommit-fix":
                from scripts.agents.review_report import local_report

                print(local_report(args.repo, code, worktree_fingerprint(args.repo)))
            return code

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
