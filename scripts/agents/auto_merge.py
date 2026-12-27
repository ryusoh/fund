"""Sweep only owner-authored, explicitly enrolled, nonvisual agent PRs."""

import json
import subprocess
from typing import Any

from scripts.agents.outcome_review import eligible as outcome_eligible
from scripts.agents.release import attributed_body
from scripts.agents.review import needs_human, nonvisual, risk, skill_markdown

FIELDS = (
    "state,isDraft,isCrossRepository,author,baseRefName,baseRefOid,headRefName,"
    "headRefOid,body,changedFiles,mergeStateStatus,reviewDecision,"
    "statusCheckRollup,commits,labels"
)
REQUIRED = {"web-ci", "page-smoke", "diff-coverage", "pr-title", "review", "audit"}
THREADS = """
query($owner:String!, $name:String!, $number:Int!, $cursor:String) {
  repository(owner:$owner,name:$name) {
    pullRequest(number:$number) {
      body editor { login }
      reviewRequests(first:1) { totalCount }
      headRefOid
      headRef { target { oid } }
      history: commits(first:100, after:$cursor) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { commit { oid authors(first:1) { totalCount nodes { user { login } } } } }
      }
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
        and pr["headRefName"]
        and pr["headRefName"] != "main"
        and pr["baseRefName"] == "main"
    ):
        return "outside the scope of automatic merge"
    if not pr["baseRefOid"] or not base:
        return "missing base commit"
    if f'<!-- agent-merge: nonvisual {pr["headRefOid"]} -->' not in pr["body"].splitlines():
        return "current commit not enrolled"
    if any(
        label["name"].casefold()
        in {"hold", "do not merge", "do-not-merge", "manual", "no-auto-merge", "coverage-exempt"}
        for label in pr["labels"]
    ):
        return "explicit hold or coverage exemption"
    if pr["reviewDecision"] not in ("", None, "APPROVED"):
        return "review decision blocks merge"
    if not checks_green(pr["statusCheckRollup"]):
        return "checks missing, incomplete or unsuccessful"
    if pr["mergeStateStatus"] != "CLEAN":
        return "merge status is not clean"
    return None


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
    if summary is True or any(
        r["state"] == "APPROVED" and r["commit_id"] == head and authorized(repo, r["user"])
        for r in decisions.values()
    ):
        return None
    return f"R{level} current commit needs Codex or human approval"


def owner_commit(commit: Row, owner: str) -> bool:
    authors = commit["authors"]
    if authors["totalCount"] != 1 or len(authors["nodes"]) != 1:
        return False
    return (authors["nodes"][0]["user"] or {}).get("login") == owner


def current_and_clear(pr: Row, head: str) -> bool:
    threads = pr["reviewThreads"]
    target = (pr["headRef"] or {}).get("target")
    rollup = pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]
    return (
        pr["headRefOid"] == head
        and (target or {}).get("oid") == head
        and pr["reviewRequests"]["totalCount"] == 0
        and (rollup or {}).get("state") == "SUCCESS"
        and not threads["pageInfo"]["hasNextPage"]
        and all(t["isResolved"] is True for t in threads["nodes"])
    )


def resolved(repo: str, number: int, head: str, outcome_body: str | None = None) -> bool:
    """Verify the live ref and complete owner history at selection and before squash."""
    owner, name = repo.split("/")
    args = (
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
    cursors: set[str] = set()
    commits: list[Row] = []
    count = None
    page: tuple[str, ...] = ()
    while True:
        result = gh(*args, *page)
        if result.get("errors"):
            return False
        pr = result["data"]["repository"]["pullRequest"]
        if not pr or not current_and_clear(pr, head):
            return False
        if outcome_body is not None and (
            pr.get("body") != outcome_body or (pr.get("editor") or {}).get("login") != owner
        ):
            return False
        history = pr["history"]
        if count is None:
            count = history["totalCount"]
        if count != history["totalCount"] or not history["nodes"]:
            return False
        commits.extend(node["commit"] for node in history["nodes"])
        info = history["pageInfo"]
        if not info["hasNextPage"]:
            break
        cursor = info["endCursor"]
        if not cursor or cursor in cursors:
            return False
        cursors.add(cursor)
        page = ("-f", f"cursor={cursor}")
    return (
        len(commits) == count
        and len({c["oid"] for c in commits}) == count
        and commits[-1]["oid"] == head
        and all(c["oid"] and owner_commit(c, owner) for c in commits)
    )


def review_data(repo: str, number: int) -> tuple[list[Row], list[Row]]:
    def collect(path: str) -> list[Row]:
        pages = gh("api", "--paginate", "--slurp", f"repos/{repo}/{path}?per_page=100")
        return [row for page in pages for row in page]

    return collect(f"pulls/{number}/reviews"), collect(f"issues/{number}/comments")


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
    if any(f.get("status") == "renamed" and not f.get("previous_filename") for f in files):
        return "incomplete rename information"
    paths = {p for f in files for p in (f["filename"], f.get("previous_filename")) if p}
    if not paths or len(files) != pr["changedFiles"]:
        return "incomplete changed file list"
    settlement = (
        f"<!-- prediction-outcome: evidence-independently-verified {head} -->"
        in pr["body"].splitlines()
    )
    if settlement:
        if not outcome_eligible(paths, base, head):
            return "unverified prediction change"
    elif not all(map(nonvisual, paths)) or needs_human(list(paths)):
        return "file outside the nonvisual allowlist"
    reviews, comments = review_data(repo, number)
    if settlement and codex_review(comments, head) is not True:
        return "prediction outcomes require independent Codex review"
    level = max(map(risk, paths))
    if reason := review_hold(reviews, head, level, repo, comments):
        return reason
    if any(risk(path) == 3 and not skill_markdown(path) for path in paths) and not any(
        f["filename"].startswith("tests/python/test_")
        and f["filename"].endswith(".py")
        and f.get("additions", 0) > 0
        for f in files
    ):
        return "R3 requires regression tests on the reviewed commit"
    if gh(*view) != pr:
        return "PR changed during verification"
    if review_data(repo, number) != (reviews, comments):
        return "reviews or comments changed during verification"
    if not resolved(repo, number, head, pr["body"] if settlement else None):
        return "could not verify owner history, current commit, checks, review requests and resolved threads"
    # The PR's recorded base can lag the branch. Pin the live tip used by integration CI.
    if gh("api", f"repos/{repo}/git/ref/heads/main")["object"]["sha"] != base:
        return "main changed since checkout"
    return pr


def attempt(repo: str, number: int, base: str, tested_head: str) -> bool:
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
    if head != tested_head:
        print(f"Skipped #{number} — tested commit changed")
        return False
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
