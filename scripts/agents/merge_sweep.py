"""Test one proposed merge with read-only CI before a fresh, trusted squash."""

import json
import os
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path

from scripts.agents import auto_merge

# Keep the exact paths and recursive directory filters in analysis-sync.yml in sync.
ANALYSIS_PATHS = (
    'data/analysis/**',
    'valuation/assumptions/**',
    'valuation/evidence/**',
    'valuation/exit-pe/**',
    'valuation/pe-history/**',
    'valuation/events/**',
    'valuation/replay_policy.json',
    'valuation/lessons.jsonl',
    'valuation/monitor_reviews.json',
    'data/checkpoints/fetched_eps_cache.json',
    'data/holdings_details.json',
    'data/fund_data.json',
    'data/fund_sector_allocations.json',
    'data/ticker_metadata.json',
    'data/historical_prices.json',
    'data/fx_data.json',
    'data/output/performance_series.json',
    'scripts/analysis/**',
    '.github/workflows/analysis-sync.yml',
)


def request_sync(repo: str, number: int) -> None:
    # Selection and the final recheck both limit the diff to 100 files.
    files = auto_merge.gh("api", f"repos/{repo}/pulls/{number}/files?per_page=100")
    names = {name for f in files for name in (f["filename"], f.get("previous_filename")) if name}
    if any(fnmatchcase(name, pattern) for name in names for pattern in ANALYSIS_PATHS):
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            print("sync_analysis=true", file=output)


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
    pages = auto_merge.gh(
        "api",
        "--paginate",
        "--slurp",
        f"repos/{repo}/pulls?state=open&base=main&per_page=100",
    )
    pulls = [pr for page in pages for pr in page if not pr["draft"]]
    # Rotate the starting point so one broken preview cannot monopolize the queue.
    pulls.reverse()
    start = int(os.environ.get("GITHUB_RUN_NUMBER", "0")) % max(1, len(pulls))
    for pr in pulls[start:] + pulls[:start]:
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
            number = int(os.environ["TESTED_NUMBER"])
            if auto_merge.attempt(repo, number, base, os.environ["TESTED_HEAD"]):
                request_sync(repo, number)
    else:
        select(repo, base)


if __name__ == "__main__":
    main()
