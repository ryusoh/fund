"""Sweep only owner-authored, explicitly enrolled, nonvisual agent PRs."""

import json
import subprocess
from typing import Any

from scripts.agents import financial_review
from scripts.agents.merge_evidence import MONITOR, progress_only, regression_hold
from scripts.agents.outcome_review import eligible as outcome_eligible
from scripts.agents.release import attributed_body
from scripts.agents.review import DATA_LOGIC, enrollment_blocker, risk

FIELDS = (
    "state,isDraft,isCrossRepository,author,baseRefName,baseRefOid,headRefName,"
    "headRefOid,body,changedFiles,mergeStateStatus,reviewDecision,"
    "statusCheckRollup,commits,labels"
)
REQUIRED = {"web-ci", "page-smoke", "diff-coverage", "pr-title", "review", "audit"}
ADVISORY = {("PR artifacts", "reconcile")}
HOLD_LABELS = {"hold", "do not merge", "do-not-merge", "manual", "no-auto-merge", "coverage-exempt"}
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


def checks_green(checks: list[Row], *, dependabot: bool = False) -> bool:
    if len(checks) >= 100:
        return False
    names = set()
    for check in checks:
        if check["__typename"] == "StatusContext":
            if check["state"] != "SUCCESS":
                return False
        elif check["__typename"] != "CheckRun" or check["status"] != "COMPLETED":
            return False
        elif (
            dependabot
            and check["name"] in {"diff-coverage", "pr-title"}
            and check["conclusion"] == "SKIPPED"
        ):
            continue
        elif (check.get("workflowName"), check["name"]) in ADVISORY and check["conclusion"] in {
            "NEUTRAL",
            "SKIPPED",
        }:
            continue
        elif check["conclusion"] != "SUCCESS":
            return False
        else:
            names.add(check["name"])
    required = REQUIRED - {"diff-coverage", "pr-title"} if dependabot else REQUIRED
    return required <= names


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
    if any(label["name"].casefold() in HOLD_LABELS for label in pr["labels"]):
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
    if reason := review_objection(reviews, head, comments or []):
        return reason
    if codex_review(comments or [], head) is True or any(
        r["state"] == "APPROVED" and r["commit_id"] == head and authorized(repo, r["user"])
        for r in decisions_by_user(reviews).values()
    ):
        return None
    return f"R{level} current commit needs Codex or human approval"


def decisions_by_user(reviews: list[Row]) -> dict[int, Row]:
    return {
        r["user"]["id"]: r
        for r in reviews
        if r["state"] in {"CHANGES_REQUESTED", "DISMISSED", "APPROVED"}
    }


def review_objection(reviews: list[Row], head: str, comments: list[Row]) -> str | None:
    for row in reviews:
        if row["state"] == "PENDING":
            return "pending review"
    if any(r["state"] == "CHANGES_REQUESTED" for r in decisions_by_user(reviews).values()):
        return "changes requested"
    if codex_review(comments, head) is False:
        return "Codex review evidence is stale, incomplete or unresolved"
    return None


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


def resolved(
    repo: str,
    number: int,
    head: str,
    outcome_body: str | None = None,
    *,
    commit_author: str | None = None,
) -> bool:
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
        and all(c["oid"] and owner_commit(c, commit_author or owner) for c in commits)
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
    progress = paths == {MONITOR}
    evidence = financial_review.PREFIX in pr["body"]
    if evidence:
        if (
            settlement
            or repo != "ryusoh/fund"
            or not attributed_body(pr)
            or not financial_review.eligible(pr["body"], paths, base, head)
        ):
            return "unverified financial evidence"
    elif settlement:
        if not outcome_eligible(paths, base, head):
            return "unverified prediction change"
    elif progress:
        if f"<!-- monitor-progress: evidence-independently-verified {head} -->" not in pr[
            "body"
        ].splitlines() or not progress_only(paths, base, head):
            return "unverified monitor progress"
    elif reason := enrollment_blocker(list(paths)):
        return reason
    reviews, comments = review_data(repo, number)
    if evidence and codex_review(comments, head) is not True:
        return "financial evidence requires independent Codex review"
    if settlement and codex_review(comments, head) is not True:
        return "prediction outcomes require independent Codex review"
    if progress and codex_review(comments, head) is not True:
        return "monitor progress requires independent Codex review"
    level = max(map(risk, paths))
    if reason := review_hold(reviews, head, level, repo, comments):
        return reason
    if not progress and (reason := regression_hold(paths, files, base, head, pr["body"])):
        return reason
    if gh(*view) != pr:
        return "PR changed during verification"
    if review_data(repo, number) != (reviews, comments):
        return "reviews or comments changed during verification"
    require_editor = evidence or settlement or progress or bool(paths & DATA_LOGIC)
    if not resolved(repo, number, head, pr["body"] if require_editor else None):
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
