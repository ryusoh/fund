"""Report absent or stale verification at handoff without running a gate."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

OID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
ENGINES = {
    "js/pages/analysis/bayes.js",
    "js/pages/analysis/decision.js",
    "js/pages/analysis/eventModel.js",
    "scripts/analysis/burn_in.py",
    "scripts/analysis/kelly_math.py",
    "scripts/analysis/scenario_math.py",
    "scripts/analysis/sync_configs.py",
    "scripts/analysis/valuation_freshness.py",
    "scripts/diagnostics/model_derived.py",
    "scripts/diagnostics/model_decision.mjs",
    "scripts/diagnostics/model_report.py",
}


LAYOUT = "make analysis-layout-check"


def needs_layout(paths: set[str]) -> bool:
    return any(
        path.startswith(
            (
                "css/terminal/",
                "js/pages/analysis/decision",
                "js/pages/terminal/",
                "js/transactions/terminal/",
            )
        )
        or path
        in {
            "terminal/index.html",
            "js/pages/analysis/lab.js",
            "js/transactions/paneVisibility.js",
            "tests/browser/check_analysis_pane_layout.mjs",
        }
        for path in paths
    )


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", "--no-optional-locks", *args], stderr=subprocess.PIPE)


def changed_paths(base: str, head: str) -> set[str]:
    if not OID.fullmatch(base) or not OID.fullmatch(head):
        raise ValueError("Expected full commit IDs")
    if git("rev-parse", "HEAD").decode().strip() != head or git("ls-files", "-u"):
        raise ValueError("Different head or unresolved conflicts")
    if git("merge-base", base, head).decode().strip() != base:
        raise ValueError("Expected an ancestor of HEAD")
    diff = ("diff", "--name-only", "--no-renames", "-z")
    names = (
        git(*diff, base, head)
        + git(*diff, "--cached")
        + git(*diff)
        + git("ls-files", "--others", "--exclude-standard", "-z")
    )
    return {os.fsdecode(name) for name in names.split(b"\0") if name}


def _result(path: Path, snapshot: str, scope: str) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    with path.open("rb") as report:
        header = report.read(512).decode("ascii", errors="ignore")
    match = re.search(f'<meta name="fund-check" content="{snapshot} {scope} ([A-Z]+)">', header)
    return match[1] if match else None


def reminder(snapshot: str | None = None) -> str | None:
    try:
        head = git("rev-parse", "HEAD").decode().strip()
        refs = git(
            "for-each-ref", "--format=%(refname)", "refs/remotes/origin/main", "refs/heads/main"
        ).splitlines()
        target = (
            "refs/remotes/origin/main" if b"refs/remotes/origin/main" in refs else "refs/heads/main"
        )
        base = git("merge-base", head, target).decode().strip()
        paths = changed_paths(base, head)
        if not paths:
            return None
        if snapshot is None:
            # Manual CLI only. The isolated host supplies a pinned guard's result.
            from scripts.agents.gate_guard import worktree_fingerprint

            snapshot = worktree_fingerprint(Path.cwd())
        if not re.fullmatch("[0-9a-f]{64}", snapshot):
            raise ValueError("Invalid snapshot")
        gate = _result(Path("scratch/agent-review.html"), snapshot, "gate")
        scoped = _result(Path(f"scratch/verify-{head[:12]}.html"), snapshot, base)
        if gate == "FAIL" or scoped in {"BLOCKED", "FAIL"}:
            return "Current verification failed or is blocked. Report the outstanding checks."
        if scoped == "VERIFIED":
            return None
        if paths & ENGINES:
            return f"Missing current model comparison. Use /verify {base} with a trusted base after registration."
        if needs_layout(paths):
            return f"Missing layout evidence. Include make analysis-layout-check in /verify {base}."
        if gate == "PASS":
            return None
        return f"No passing report for this patch. Use /verify {base} or report what remains unchecked."
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Cannot confirm verification. Check the main baseline, checkout and local reports."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hook", action="store_true", help="Emit an advisory host message only")
    parser.add_argument("--snapshot", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    message = reminder(args.snapshot)
    if message:
        print(json.dumps({"systemMessage": message}) if args.hook else message)
        if not args.hook:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
