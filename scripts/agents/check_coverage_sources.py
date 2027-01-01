"""Reject production changes missing from the coverage reports before diff-cover runs."""

import ast
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def measured_paths() -> set[str]:
    paths: set[str] = set()
    for record in Path("coverage/lcov.info").read_text().split("end_of_record"):
        if "\nDA:" in record:
            paths.update(line[3:] for line in record.splitlines() if line.startswith("SF:"))
    for item in ET.parse("scratch/coverage.xml").iter("class"):
        if item.find("lines/line") is not None:
            name = item.attrib["filename"]
            paths.add(name if name.startswith("scripts/") else "scripts/" + name)
    return paths


def has_code(path: str) -> bool:
    source = Path(path).read_text(encoding="utf-8")
    if path.endswith(".py"):
        tree = ast.parse(source)
        return len(tree.body) > (1 if ast.get_docstring(tree) is not None else 0)
    return bool(re.sub(r"/\*.*?\*/|//[^\n]*", "", source, flags=re.DOTALL).strip())


def missing_sources(base: str) -> list[str]:
    measured = measured_paths()
    ancestor = subprocess.check_output(["git", "merge-base", base, "HEAD"], text=True).strip()
    names = subprocess.check_output(
        [
            "git",
            "diff",
            "--diff-filter=ACMRT",
            "--name-only",
            "-z",
            ancestor,
            "--",
            "js/*.js",
            "sw.js",
            "worker/src/*.js",
            "scripts/*.py",
            ":!js/vendor/**",
            ":!scripts/vendor/**",
        ],
        text=True,
    )
    missing = []
    for name in names.split("\0"):
        if not name or name in measured or not has_code(name):
            continue
        diff = subprocess.check_output(
            ["git", "diff", "--no-color", "-U0", ancestor, "--", name], text=True
        )
        comments = ("#",) if name.endswith(".py") else ("//",)
        for line in diff.splitlines():
            if not line.startswith("+") or line.startswith("+++ b/"):
                continue
            code = line[1:].strip()
            if (
                code
                and not code.startswith(comments)
                and not (name.endswith(".js") and code.startswith("/*") and code.endswith("*/"))
            ):
                missing.append(name)
                break
    return missing


if __name__ == "__main__":
    absent = missing_sources(sys.argv[1])
    if absent:
        sys.exit("Missing coverage for changed sources: " + ", ".join(absent))
