"""Compute diff-scoped mutation targets from git unified-zero diffs.

Usage: python scripts/agents/mutation_diff_scope.py --base BASE --head HEAD

Outputs comma-separated Stryker ``file.js:start-end`` ranges so the weekly
mutation-testing workflow mutates only lines touched in the diff window rather
than every line in every modified file.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Base git ref/SHA")
    parser.add_argument("--head", default="HEAD", help="Head git ref/SHA")
    args = parser.parse_args(argv)
    print(js_scope_from_git(args.base, args.head))
    return 0


if __name__ == "__main__":
    sys.exit(main())
