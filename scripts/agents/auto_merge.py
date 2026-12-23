"""Sweep only owner-authored, explicitly enrolled, nonvisual agent PRs."""

import json
import os
import subprocess
from typing import Any

from scripts.agents.review import risk

FIELDS = (
    "state,isDraft,isCrossRepository,author,baseRefName,baseRefOid,headRefName,"
    "headRefOid,body,changedFiles,mergeStateStatus,reviewDecision,reviewRequests,"
    "statusCheckRollup"
)
REQUIRED = {"web-ci", "page-smoke", "diff-coverage", "pr-title", "review"}
THREADS = """
query($owner:String!, $name:String!, $number:Int!) {
  repository(owner:$owner,name:$name) {
    pullRequest(number:$number) {
      headRefOid
      commits(last:1) { nodes { commit { statusCheckRollup { state } } } }
      reviewThreads(first:100) { pageInfo { hasNextPage } nodes { isResolved } }
    }
  }
}
"""
Row = dict[str, Any]


def gh(*args: str) -> Any:
    return json.loads(subprocess.check_output(["gh", *args]))


def checks_green(checks: list[Row]) -> bool:
    if len(checks) >= 100:
        return False
    names = set()
    for check in checks:
        if check["__typename"] == "StatusContext":
            if check["state"] != "SUCCESS":
                return False
        elif check["status"] != "COMPLETED" or check["conclusion"] != "SUCCESS":
            return False
        else:
            names.add(check["name"])
    return REQUIRED <= names


def ready(pr: Row, owner: str, base: str) -> bool:
    return (
        pr["state"] == "OPEN"
        and not pr["isDraft"]
        and not pr["isCrossRepository"]
        and pr["author"]["login"] == owner
        and pr["headRefName"].startswith(("agent/", "codex/"))
        and pr["baseRefName"] == "main"
        and pr["baseRefOid"] == base
        and f'<!-- agent-merge: nonvisual {pr["headRefOid"]} -->' in pr["body"].splitlines()
        and pr["mergeStateStatus"] == "CLEAN"
        and not pr["reviewRequests"]
        and pr["reviewDecision"] in ("", None, "APPROVED")
        and checks_green(pr["statusCheckRollup"])
    )


def nonvisual(path: str) -> bool:
    return (
        (path.startswith("docs/") and path.endswith(".md"))
        or (path.startswith(("scripts/", "tests/python/")) and path.endswith(".py"))
        or (path.startswith("tests/js/") and path.endswith(".test.js"))
    )


def authorized(repo: str, user: Row) -> bool:
    """Check current access and bind the returned account to the review."""
    if user.get("type") != "User" or not user.get("login") or not user.get("id"):
        return False
    result = gh("api", f"repos/{repo}/collaborators/{user['login']}/permission")
    return (
        result.get("permission") in {"admin", "write", "maintain"}
        and (result.get("user") or {}).get("id") == user["id"]
    )


def reviewed(reviews: list[Row], head: str, level: int, repo: str) -> bool:
    decisions = {}
    for row in reviews:
        if row["state"] == "PENDING":
            return False
        if row["state"] in {"CHANGES_REQUESTED", "DISMISSED", "APPROVED"}:
            decisions[row["user"]["id"]] = row
    if any(r["state"] == "CHANGES_REQUESTED" for r in decisions.values()):
        return False
    return level < 2 or any(
        r["state"] == "APPROVED" and r["commit_id"] == head and authorized(repo, r["user"])
        for r in decisions.values()
    )


def resolved(repo: str, number: int, head: str) -> bool:
    owner, name = repo.split("/")
    result = gh(
        "api",
        "graphql",
        "-f",
        f"query={THREADS}",
        "-f",
        f"owner={owner}",
        "-f",
        f"name={name}",
        "-F",
        f"number={number}",
    )
    pr = result["data"]["repository"]["pullRequest"]
    threads = pr["reviewThreads"]
    return (
        pr["headRefOid"] == head
        and pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["state"] == "SUCCESS"
        and not threads["pageInfo"]["hasNextPage"]
        and all(t["isResolved"] for t in threads["nodes"])
    )


def attempt(repo: str, number: int, base: str) -> bool:
    owner = repo.split("/")[0]
    view = ("pr", "view", str(number), "--repo", repo, "--json", FIELDS)
    pr = gh(*view)
    if not ready(pr, owner, base):
        return False
    head = pr["headRefOid"]
    url = f"repos/{repo}/pulls/{number}"
    files = gh("api", f"{url}/files?per_page=100")
    paths = {p for f in files for p in (f["filename"], f.get("previous_filename")) if p}
    if not paths or len(files) != pr["changedFiles"] or not all(map(nonvisual, paths)):
        return False
    pages = gh("api", "--paginate", "--slurp", f"{url}/reviews?per_page=100")
    if not reviewed([r for page in pages for r in page], head, max(map(risk, paths)), repo):
        return False
    if not resolved(repo, number, head) or gh(*view) != pr:
        return False
    result = gh(
        "api", "--method", "PUT", f"{url}/merge", "-f", "merge_method=squash", "-f", f"sha={head}"
    )
    if not result["merged"]:
        raise RuntimeError(f"Merge rejected for #{number}")
    print(f"Merged #{number} at {result['sha']}")
    return True


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    for pr in gh(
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
    ):
        if not pr["isDraft"] and pr["headRefName"].startswith(("agent/", "codex/")):
            if attempt(repo, pr["number"], os.environ["GITHUB_SHA"]):
                break


if __name__ == "__main__":
    main()
