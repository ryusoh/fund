"""Test one proposed merge with read-only CI before a fresh, trusted squash."""

import json
import os
import subprocess
from pathlib import Path

from scripts.agents import auto_merge


def main_ready(repo: str, base: str) -> bool:
    # A GITHUB_TOKEN squash may not trigger push workflows. Always test the combined tree.
    for name in ("ci", "npm-audit"):
        runs = auto_merge.gh(
            "api",
            f"repos/{repo}/actions/workflows/{name}.yml/runs?event=push&branch=main&head_sha={base}&per_page=1",
        )
        if runs["total_count"] and runs["workflow_runs"][0]["conclusion"] != "success":
            print(f"Waiting for {name} on main at {base}")
            return False
    return True


def select(repo: str, base: str) -> None:
    pulls = auto_merge.gh(
        "pr",
        "list",
        "--repo",
        repo,
        "--base",
        "main",
        "--limit",
        "100",
        "--json",
        "number,headRefName,isDraft",
    )
    # Rotate the starting point so one broken preview cannot monopolize the queue.
    pulls.reverse()
    start = int(os.environ.get("GITHUB_RUN_NUMBER", "0")) % max(1, len(pulls))
    for pr in pulls[start:] + pulls[:start]:
        if pr["isDraft"] or not pr["headRefName"].startswith(("agent/", "codex/")):
            continue
        number = pr["number"]
        try:
            candidate = auto_merge.check_candidate(repo, number, base)
            if isinstance(candidate, str):
                print(f"Skipped #{number} — {candidate}")
                continue
            head = candidate["headRefOid"]
        except (subprocess.CalledProcessError, json.JSONDecodeError):
            print(f"::warning::Skipped #{number} after a GitHub read failed")
            continue
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            print(f"number={number}\nbase={base}\nhead={head}", file=output)
        return


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if not main_ready(repo, base):
        return
    if os.environ.get("TESTED_BASE"):
        if os.environ["TESTED_BASE"] == base:
            auto_merge.attempt(
                repo, int(os.environ["TESTED_NUMBER"]), base, os.environ["TESTED_HEAD"]
            )
    else:
        select(repo, base)


if __name__ == "__main__":
    main()
