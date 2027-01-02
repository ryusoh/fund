"""Compute diff-scoped mutation targets from git unified-zero diffs.

Usage: python scripts/agents/mutation_diff_scope.py --base BASE --head HEAD

Outputs comma-separated Stryker ``file.js:start-end`` ranges so the weekly
mutation-testing workflow can combine the diff with one rotating financial module.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone

HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def parse_js_diff_ranges(diff_text: str) -> list[str]:
    """Extract Stryker ``path:start-end`` patterns from ``git diff -U0`` output.

    Skips deleted files, pure-deletion hunks (``count == 0``), and
    ``js/vendor/`` paths. Single-line edits emit ``path:line-line`` (accepted
    by Stryker's ``--mutate`` matcher).
    """
    ranges: list[str] = []
    current_file: str | None = None
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            target = line[4:]
            if target == "/dev/null" or not target.startswith("b/"):
                current_file = None
                continue
            rel_path = target[2:]
            if (
                rel_path.startswith("js/vendor/")
                or not (rel_path.startswith(("js/", "worker/src/")) or rel_path == "sw.js")
                or not rel_path.endswith(".js")
            ):
                current_file = None
                continue
            current_file = rel_path
        elif current_file is not None and line.startswith("@@ "):
            match = HUNK_RE.match(line)
            if not match:
                continue
            start = int(match.group(1))
            count = int(match.group(2)) if match.group(2) is not None else 1
            if count <= 0:
                continue
            end = start + count - 1
            ranges.append(f"{current_file}:{start}-{end}")
    return ranges


def js_scope_from_git(base: str, head: str = "HEAD") -> str:
    """Return comma-separated Stryker line-range patterns for ``base..head``."""
    diff = subprocess.check_output(
        [
            "git",
            "diff",
            "-U0",
            base,
            head,
            "--",
            "js/*.js",
            "js/**/*.js",
            "sw.js",
            "worker/src/*.js",
        ],
        text=True,
    )
    return ",".join(parse_js_diff_ranges(diff))


FINANCIAL_ROTATION = (
    "js/transactions/performanceCurrency.js",
    "js/utils/fxObservation.js",
    "js/transactions/realtimeData.js",
    "js/transactions/terminal/stats/holdings.js",
)


def rotate_financial(scope: str, today: date) -> str:
    """Add one unchanged financial module to the scheduled Stryker run."""
    touched = {entry.partition(":")[0] for entry in scope.split(",")}
    start = ((today.toordinal() - 1) // 7) % len(FINANCIAL_ROTATION)
    for path in FINANCIAL_ROTATION[start:] + FINANCIAL_ROTATION[:start]:
        if path not in touched:
            return f"{scope},{path}" if scope else path
    return scope


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base git ref/SHA")
    parser.add_argument("--head", default="HEAD", help="Head git ref/SHA")
    args = parser.parse_args(argv)
    scope = js_scope_from_git(args.base, args.head)
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
        scope = rotate_financial(scope, datetime.now(timezone.utc).date())
    print(scope)
    return 0


if __name__ == "__main__":
    sys.exit(main())
