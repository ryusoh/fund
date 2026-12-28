"""Publish optional, commit-pinned evidence from a trusted coordinator checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

REPO = "ryusoh/fund"
COMPONENTS = "browser dashboard pipeline storage validation tests coordinator publisher GitHub CI"
RISKS = "correctness privacy security performance compatibility coverage reliability accessibility"
INVARIANTS = "cash-flow split fx stale-price missing-price rounding valuation return"
ACTIONS = "load resize scroll filter sort zoom navigate toggle keyboard refresh"
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError)


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("invalid evidence or stale PR")


def choice(value: str, options: str) -> str:
    require(value in options.split())
    return value


def number(value: Any) -> str:
    require(type(value) in (int, float) and -1e12 <= value <= 1e12)
    return str(value)


def verification(pr: dict[str, Any], data: dict[str, Any]) -> str:
    counts = Counter(
        (check.get("conclusion") or check.get("state") or "pending").lower()
        for check in pr["statusCheckRollup"] or []
    )
    states = "success failure pending error neutral skipped cancelled timed_out action_required"
    lines = ["GitHub check snapshot"]
    lines.extend(f"- {state}: {counts.pop(state)}" for state in states.split() if state in counts)
    if counts:
        lines.append(f"- other: {sum(counts.values())}")
    if len(lines) == 1:
        lines.append("- No checks reported")
    for test, result in data.get("checks", []):
        lines.append(
            f"- Local {choice(test, 'gate lint unit integration browser sync regression')}: {choice(result, 'passed failed skipped')}"
        )
    if "coverage" in data:
        value = number(data["coverage"])
        require(0 <= float(value) <= 100)
        lines.append(f"- Diff coverage: {value}%")
    return "\n".join(lines)


def financial(rows: list[Any]) -> str:
    lines = ["Synthetic cases only", "", "|Invariant|Expected|Actual|Unit|", "|---|---:|---:|---|"]
    for case, expected, actual, unit in rows:
        lines.append(
            f"|{choice(case, INVARIANTS)}|{number(expected)}|{number(actual)}|{choice(unit, 'percent ratio amount count boolean')}|"
        )
    return "\n".join(lines)


def review(rows: list[Any]) -> str:
    return "Independent review summary\n\n" + "\n".join(
        f"- {choice(area, RISKS)} — {choice(status, 'clear open resolved residual')} ({choice(severity, 'none low medium high critical')})"
        for area, status, severity in rows
    )


def architecture(edges: list[Any]) -> str:
    lines = ["```mermaid", "flowchart LR"]
    for source, target in edges:
        lines.append(f"    {choice(source, COMPONENTS)} --> {choice(target, COMPONENTS)}")
    return "\n".join([*lines, "```"])


def walkthrough(visual: dict[str, Any], folder: Path, output: Path) -> tuple[str, list[str]]:
    lines = ["Human sign-off required. Replay these actions on the live preview.", ""]
    require(
        bool(visual["steps"]) and set(visual) <= {"steps", "before.png", "after.png", "demo.mp4"}
    )
    lines.extend(f"1. {choice(step, ACTIONS)}" for step in visual["steps"])
    files = ["before.png", "after.png"]
    if "demo.mp4" in visual:
        files.append("demo.mp4")
    for name in files:
        path = folder / name
        require(path.is_file() and not path.is_symlink())
        content = path.read_bytes()
        require(hashlib.sha256(content).hexdigest() == visual[name])
        require(
            content.startswith(b"\x89PNG\r\n\x1a\n")
            if name.endswith(".png")
            else content[4:8] == b"ftyp"
        )
        (output / name).write_bytes(content)
        lines.append(f"\n![{name.split('.')[0]}](./{name})")
    return "\n".join(lines), files


def reports(
    pr: dict[str, Any], folder: Path | None, output: Path
) -> dict[str, tuple[str, list[str]]]:
    data = {}
    if folder:
        data = json.loads((folder / "public.json").read_text(encoding="utf-8"))
        require(data["sha"] == pr["headRefOid"])
        require(
            set(data)
            <= {"sha", "checks", "coverage", "financial", "review", "architecture", "visual"}
        )
    result = {"verification": (verification(pr, data), list[str]())}
    for key, render in (
        ("financial", financial),
        ("review", review),
        ("architecture", architecture),
    ):
        if data.get(key):
            result[key] = (render(data[key]), [])
    if folder and data.get("visual"):
        result["visual"] = walkthrough(data["visual"], folder, output)
    return result


def run(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(
        args, cwd=cwd, check=True, capture_output=True, text=True, timeout=45
    ).stdout.strip()


def snapshot(url: str, sha: str, *, merged: bool = False) -> dict[str, Any]:
    pr: dict[str, Any] = json.loads(
        run(
            "gh",
            "pr",
            "view",
            url,
            "--json",
            "headRefOid,state,isCrossRepository,statusCheckRollup",
        )
    )
    require(
        pr["headRefOid"] == sha
        and pr["state"] == ("MERGED" if merged else "OPEN")
        and pr["isCrossRepository"] is False
    )
    return pr


def publish(url: str, sha: str, folder: Path | None, output: Path, preview: bool) -> None:
    require(bool(re.fullmatch("[0-9a-f]{40}", sha)) and run("git", "rev-parse", "HEAD") == sha)
    pr = snapshot(url, sha)
    for key, (body, files) in reports(pr, folder, output).items():
        name = f"agent-{key}"
        document = output / f"{name}.md"
        document.write_text(
            f"# {key.title()}\n\nEvidence for revision `{sha}`\n\n{body}\n", encoding="utf-8"
        )
        if preview:
            print(document.read_text(encoding="utf-8"))
            continue
        snapshot(url, sha)
        args = [flag for file in files for flag in ("--attach", f"./{file}")]
        try:
            run(
                "gh",
                "pr-artifact",
                "publish",
                url,
                "--name",
                name,
                "--commit",
                sha,
                "--body-file",
                document.name,
                *args,
                cwd=output,
            )
            print(f"Published {name} at {sha}")
        except ERRORS:
            print(
                f"Warning: {name} unavailable. Check extension, preview access and permissions.",
                file=sys.stderr,
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", type=int)
    parser.add_argument("sha")
    parser.add_argument(
        "--evidence",
        type=Path,
        help="Trusted, publication-approved directory containing public.json",
    )
    parser.add_argument("--preview", action="store_true", help="Print Markdown without publishing")
    args = parser.parse_args(argv)
    try:
        with TemporaryDirectory() as directory:
            publish(
                f"https://github.com/{REPO}/pull/{args.pr}",
                args.sha,
                args.evidence,
                Path(directory),
                args.preview,
            )
    except ERRORS:
        print(
            "Warning: artifacts skipped or incomplete. Check PR head, evidence and GitHub access.",
            file=sys.stderr,
        )
        return 1 if args.preview else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
