"""Drain eligible work using the trusted main checkout and the existing merge policy."""

import os
import subprocess

from scripts.agents import auto_merge


def next_base(repo: str, number: int, base: str) -> str | None:
    """Only follow our own squash. Reload changed policy on the next workflow run."""
    pull = auto_merge.gh("api", f"repos/{repo}/pulls/{number}")
    tip = auto_merge.gh("api", f"repos/{repo}/commits/main")
    if (
        not pull["merged"]
        or tip["sha"] != pull["merge_commit_sha"]
        or [p["sha"] for p in tip["parents"]] != [base]
        or len(tip["files"]) != pull["changed_files"]
        or any(
            path.startswith("scripts/agents/")
            for file in tip["files"]
            for path in (file["filename"], file.get("previous_filename", ""))
        )
    ):
        return None
    return str(tip["sha"])


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    # A queued wakeup can predate a squash by the preceding sweep.
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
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
    for pr in pulls:
        if pr["isDraft"] or not pr["headRefName"].startswith(("agent/", "codex/")):
            continue
        number = pr["number"]
        if auto_merge.attempt(repo, number, base):
            updated = next_base(repo, number, base)
            if not updated:
                break
            base = updated


if __name__ == "__main__":
    main()
