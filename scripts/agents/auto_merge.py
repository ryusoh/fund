"""Sweep only owner-authored, explicitly enrolled, nonvisual agent PRs."""

import json
import os
import re
import subprocess
from typing import Any

from scripts.agents.release import attributed_body
from scripts.agents.review import risk

FIELDS = (
    "state,isDraft,isCrossRepository,author,baseRefName,baseRefOid,headRefName,"
    "headRefOid,body,changedFiles,mergeStateStatus,reviewDecision,reviewRequests,"
    "statusCheckRollup,commits"
)
REQUIRED = {"web-ci", "page-smoke", "diff-coverage", "pr-title", "review", "audit"}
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


def readiness_hold(pr: Row, owner: str, base: str) -> str | None:
    if not (
        pr["state"] == "OPEN"
        and not pr["isDraft"]
        and not pr["isCrossRepository"]
        and pr["author"]["login"] == owner
        and pr["headRefName"].startswith(("agent/", "codex/"))
        and pr["baseRefName"] == "main"
    ):
        return "outside the scope of automatic merge"
    if pr["baseRefOid"] != base and not all(
        re.fullmatch("[0-9a-f]{40}", oid or "") for oid in (pr["baseRefOid"], base)
    ):
        return "base changed without comparable commit IDs"
    if f'<!-- agent-merge: nonvisual {pr["headRefOid"]} -->' not in pr["body"].splitlines():
        return "current commit not enrolled"
    if pr["reviewRequests"]:
        return "review requested"
    if pr["reviewDecision"] not in ("", None, "APPROVED"):
        return "review decision blocks merge"
    if not checks_green(pr["statusCheckRollup"]):
        return "checks missing, incomplete or unsuccessful"
    if pr["mergeStateStatus"] != "CLEAN":
        return "merge status is not clean"
    return None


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
    if user["login"].casefold() == repo.split("/")[0].casefold():
        return False
    result = gh("api", f"repos/{repo}/collaborators/{user['login']}/permission")
    return (
        result.get("permission") in {"admin", "write", "maintain"}
        and (result.get("user") or {}).get("id") == user["id"]
    )


def codex_review(comments: list[Row], head: str) -> bool | None:
    """Return None for an absent summary and False for ambiguous or stale evidence."""
    summaries = []
    for row in comments:
        user = row.get("user") or {}
        body = row.get("body") or ""
        if (
            user.get("id") == 199175422
            and user.get("type") == "Bot"
            and user.get("login") == "chatgpt-codex-connector[bot]"
            and (
                "<!-- codex-pull-request-review-summary" in body
                or "<!-- codex-review-state:" in body
            )
        ):
            summaries.append(body)
    if not summaries:
        return None
    if len(summaries) != 1 or summaries[0].count("<!-- codex-review-state:") != 1:
        return False
    lines = summaries[0].splitlines()
    prefix = "<!-- codex-review-state:v1 "
    if (
        len(lines) < 2
        or lines[0] != "<!-- codex-pull-request-review-summary -->"
        or not lines[1].startswith(prefix)
        or not lines[1].endswith(" -->")
    ):
        return False
    try:
        payload = json.loads(lines[1][len(prefix) : -4])
        if "security_review" in payload:
            security = payload["security_review"]
            if (
                security["commit_sha"] != head
                or security["status"] != "completed"
                or security["has_unresolved_findings"] is not False
                and not (
                    security["has_any_findings"] is None
                    and security["has_unresolved_findings"] is None
                )
            ):
                return False
        review = payload["code_review"]
        return (
            review["commit_sha"] == head
            and review["status"] == "completed"
            and review["has_unresolved_findings"] is False
        )
    except (KeyError, TypeError, ValueError):
        return False


def reviewed(
    reviews: list[Row], head: str, level: int, repo: str, comments: list[Row] | None = None
) -> bool:
    return review_hold(reviews, head, level, repo, comments) is None


def review_hold(
    reviews: list[Row], head: str, level: int, repo: str, comments: list[Row] | None
) -> str | None:
    decisions = {}
    for row in reviews:
        if row["state"] == "PENDING":
            return "pending review"
        if row["state"] in {"CHANGES_REQUESTED", "DISMISSED", "APPROVED"}:
            decisions[row["user"]["id"]] = row
    if any(r["state"] == "CHANGES_REQUESTED" for r in decisions.values()):
        return "changes requested"
    summary = codex_review(comments or [], head)
    if summary is False:
        return "Codex review evidence is stale, incomplete or unresolved"
    if (level < 2 and summary is True) or any(
        r["state"] == "APPROVED" and r["commit_id"] == head and authorized(repo, r["user"])
        for r in decisions.values()
    ):
        return None
    if level >= 2:
        return f"R{level} requires independent human approval on the current commit"
    return "current commit needs Codex or human approval"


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
        and all(t["isResolved"] is True for t in threads["nodes"])
    )


def review_data(repo: str, number: int) -> tuple[list[Row], list[Row]]:
    def collect(path: str) -> list[Row]:
        pages = gh("api", "--paginate", "--slurp", f"repos/{repo}/{path}?per_page=100")
        return [row for page in pages for row in page]

    return collect(f"pulls/{number}/reviews"), collect(f"issues/{number}/comments")


def changed_paths(files: list[Row]) -> set[str]:
    paths = set()
    for file in files:
        if not file.get("filename") or (
            file.get("status") == "renamed" and not file.get("previous_filename")
        ):
            return set()
        paths.add(file["filename"])
        if file.get("previous_filename"):
            paths.add(file["previous_filename"])
    return paths


def disjoint_advance(repo: str, old: str, base: str, paths: set[str]) -> bool:
    """Prove a forward move between immutable commits without touching the PR paths."""
    diff = gh("api", f"repos/{repo}/compare/{old}...{base}")
    files = diff.get("files")
    commits = diff.get("commits")
    # GitHub caps comparison file lists at 300, with no continuation for files.
    if not files or len(files) >= 300 or not commits:
        return False
    changed = changed_paths(files)
    return (
        diff.get("status") == "ahead"
        and (diff.get("base_commit") or {}).get("sha") == old
        and (diff.get("merge_base_commit") or {}).get("sha") == old
        and commits[-1].get("sha") == base
        and bool(changed)
        and paths.isdisjoint(changed)
    )


def check_candidate(repo: str, number: int, base: str) -> Row | str:
    """Return the verified PR or a public explanation without PR-supplied text."""
    owner = repo.split("/")[0]
    view = ("pr", "view", str(number), "--repo", repo, "--json", FIELDS)
    pr: Row = gh(*view)

    if reason := readiness_hold(pr, owner, base):
        return reason
    head = pr["headRefOid"]
    url = f"repos/{repo}/pulls/{number}"
    files = gh("api", f"{url}/files?per_page=100")
    paths = changed_paths(files)
    if not paths or len(files) != pr["changedFiles"]:
        return "incomplete changed file list"
    if not all(map(nonvisual, paths)):
        return "file outside the nonvisual allowlist"
    old = pr["baseRefOid"]
    if old != base and not disjoint_advance(repo, old, base, paths):
        return "cannot verify a disjoint advance of main"
    reviews, comments = review_data(repo, number)
    if reason := review_hold(reviews, head, max(map(risk, paths)), repo, comments):
        return reason
    if not resolved(repo, number, head):
        return "could not verify current commit, green checks and resolved threads"
    if gh(*view) != pr:
        return "PR changed during verification"
    if review_data(repo, number) != (reviews, comments):
        return "reviews or comments changed during verification"
    # The PR's recorded base can lag behind the live branch.
    ref = gh("api", f"repos/{repo}/git/ref/heads/main")
    if (ref.get("object") or {}).get("sha") != base:
        return "main changed since checkout"
    return pr


def attempt(repo: str, number: int, base: str) -> bool:
    try:
        pr = check_candidate(repo, number, base)
    except (subprocess.CalledProcessError, json.JSONDecodeError) as error:
        print(f"::warning::Skipped #{number} after a GitHub read failed ({type(error).__name__})")
        return False
    if isinstance(pr, str):
        print(f"Skipped #{number} — {pr}")
        return False

    # A failed response to PUT can still mean GitHub merged this PR.
    head = pr["headRefOid"]
    url = f"repos/{repo}/pulls/{number}"
    command = [
        "api",
        "--method",
        "PUT",
        f"{url}/merge",
        "-f",
        "merge_method=squash",
        "-f",
        f"sha={head}",
    ]
    if body := attributed_body(pr):
        command.extend(["-f", "commit_message=" + body])
    result = gh(*command)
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
