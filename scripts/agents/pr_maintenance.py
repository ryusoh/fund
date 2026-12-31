"""Read-only inventory and review thread check for ryusoh/fund.

Run python3 -m scripts.agents.pr_maintenance on trusted main. Each JSON line
identifies a snapshot to inspect, never authorization to push, resolve or merge.
"""

import argparse
import json
import re
import subprocess
from typing import Any

from scripts.agents.auto_merge import HOLD_LABELS, codex_review, owner_commit
from scripts.agents.release import attributed_body

REPO = "ryusoh/fund"
OPEN = """
query($endCursor:String) {
  repository(owner:"ryusoh", name:"fund") {
    pullRequests(states:OPEN, first:50, after:$endCursor, orderBy:{field:CREATED_AT,direction:ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number isDraft isCrossRepository author { login }
        body editor { login }
        labels(first:100) { pageInfo { hasNextPage } nodes { name } }
        timelineItems(last:1, itemTypes:[CONVERT_TO_DRAFT_EVENT]) { totalCount }
        headRefName headRefOid headRef { target { oid } }
        baseRefName baseRef { target { oid } }
        files(first:100) { totalCount nodes { path } }
        mergeable reviewDecision reviewRequests(first:1) { totalCount }
        commits(last:1) { totalCount nodes { commit { oid messageBody authors(first:1) { totalCount nodes { user { login } } } statusCheckRollup { state } } } }
        reviewThreads(first:100) { totalCount nodes { id isResolved } }
      }
    }
  }
}
"""
HISTORY = """
query($number:Int!, $endCursor:String) {
  repository(owner:"ryusoh", name:"fund") {
    pullRequest(number:$number) {
      headRefOid
      commits(first:100,after:$endCursor) {
        totalCount
        pageInfo { hasNextPage endCursor }
        nodes { commit { oid authors(first:1) { totalCount nodes { user { login } } } } }
      }
    }
  }
}
"""
THREADS = """
query($number:Int!, $endCursor:String) {
  repository(owner:"ryusoh", name:"fund") {
    pullRequest(number:$number) {
      headRefOid
      reviewThreads(first:100,after:$endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved }
      }
    }
  }
}
"""
Row = dict[str, Any]


def fetch(endpoint: str, *args: str) -> list[Row]:
    # Emit one compact JSON object per line, including on older gh releases.
    selector = "@json" if endpoint == "graphql" else ".[] | @json"
    output = subprocess.check_output(
        ["gh", "api", endpoint, "--paginate", "--jq", selector, *args], timeout=90
    )
    return [json.loads(line) for line in output.splitlines()]


def pages(query: str, *args: str) -> list[Row]:
    results = fetch("graphql", "-f", "query=" + query, *args)
    if not results or any(r.get("errors") for r in results):
        raise ValueError("incomplete GitHub response")
    return [r["data"]["repository"] for r in results]


def threads(pr: Row) -> list[str]:
    connection = pr["reviewThreads"]
    rows = connection["nodes"]
    if len(rows) < connection["totalCount"]:
        rows = []
        for page in pages(THREADS, "-F", f"number={pr['number']}"):
            current = page["pullRequest"]
            if current["headRefOid"] != pr["headRefOid"]:
                raise ValueError("head changed during pagination")
            rows.extend(current["reviewThreads"]["nodes"])
    if len(rows) != connection["totalCount"] or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("thread count changed")
    return [r["id"] for r in rows if r["isResolved"] is not True]


def owner_history(pr: Row) -> bool:
    """Check every commit against the same PR head, including earlier pages."""
    count = pr["commits"]["totalCount"]
    commits: list[Row] = []
    for page in pages(HISTORY, "-F", f"number={pr['number']}"):
        current = page["pullRequest"]
        if current["headRefOid"] != pr["headRefOid"] or current["commits"]["totalCount"] != count:
            raise ValueError("PR changed during commit pagination")
        commits.extend(row["commit"] for row in current["commits"]["nodes"])
    if len(commits) != count or len({c["oid"] for c in commits}) != count:
        raise ValueError("incomplete commit history")
    if commits[-1]["oid"] != pr["headRefOid"]:
        raise ValueError("unexpected commit at head")
    return all(owner_commit(c, "ryusoh") for c in commits)


def research_draft(pr: Row, mode: str | None) -> bool | None:
    """Route possible issuer inputs to private diagnostics, never infer clearance."""
    files = pr.get("files") or {}
    if mode != "amend" or not pr["isDraft"]:
        return False
    if not files:
        return None
    rows = files["nodes"]
    if len(rows) != files["totalCount"]:
        return None
    return any(
        row["path"].startswith(
            (
                "data/analysis/",
                "valuation/assumptions/",
                "valuation/evidence/",
                "valuation/pe-history/",
                "docs/thesis/",
            )
        )
        for row in rows
    )


def repair_mode(pr: Row, commit: Row) -> str | None:
    if not (
        (pr["author"] or {}).get("login") == "ryusoh"
        and pr["isCrossRepository"] is False
        and pr["baseRefName"] == "main"
        and pr["headRefName"]
        and pr["headRefName"] != "main"
        and pr["headRef"] is not None
        and pr["headRef"]["target"]["oid"] == pr["headRefOid"]
        and commit["oid"] == pr["headRefOid"]
        and owner_commit(commit, "ryusoh")
    ):
        return None
    if pr["commits"]["totalCount"] == 1:
        return "amend" if attributed_body(dict(pr, commits=[commit])) else "append"
    if pr["commits"]["totalCount"] > 1 and owner_history(pr):
        return "append"
    return None


def completed_draft(pr: Row, row: Row) -> bool:
    """Suggest a live coordinator recheck. This inventory never grants approval."""
    head = row["head"]
    body = pr.get("body", "")
    labels = pr.get("labels", {})
    return bool(
        row["draft"]
        and row["repair_mode"] == "amend"
        and re.fullmatch("[0-9a-f]{40}", head)
        and (pr.get("editor") or pr["author"])["login"] == "ryusoh"
        and body.count("<!-- agent-ready:") == 1
        and f"<!-- agent-ready: verified {head} -->" in body.splitlines()
        and pr["timelineItems"]["totalCount"] == 0
        and not labels["pageInfo"]["hasNextPage"]
        and not any(label["name"].casefold() in HOLD_LABELS for label in labels["nodes"])
        and row["checks"] == "SUCCESS"
        and row["mergeable"] == "MERGEABLE"
        and row["decision"] in (None, "", "APPROVED")
        and not row["requested"]
        and not row["unresolved"]
        and row["codex_current_and_clear"] is not False
    )


def inspect(pr: Row, *, require_current_commit: bool = False) -> Row:
    commit = pr["commits"]["nodes"][0]["commit"]
    if require_current_commit and commit["oid"] != pr["headRefOid"]:
        raise ValueError("checks belong to a different commit")
    mode = repair_mode(pr, commit)
    comments = fetch(f"repos/{REPO}/issues/{pr['number']}/comments?per_page=100")
    row = dict(
        number=pr["number"],
        head=pr["headRefOid"],
        base=pr["baseRef"]["target"]["oid"],
        draft=pr["isDraft"],
        research_handoff=research_draft(pr, mode),
        repair_candidate=mode is not None,
        repair_mode=mode,
        mergeable=pr["mergeable"],
        checks=(commit["statusCheckRollup"] or {}).get("state"),
        decision=pr["reviewDecision"],
        requested=pr["reviewRequests"]["totalCount"],
        codex_current_and_clear=codex_review(comments, pr["headRefOid"]),
        unresolved=threads(pr),
    )
    return dict(row, ready_candidate=completed_draft(pr, row))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-threads",
        nargs=2,
        metavar=("PR", "HEAD"),
        help="Require an open PR at the specified full commit SHA with no unresolved threads.",
    )
    target = parser.parse_args(argv).check_threads
    failed = False
    for page in pages(OPEN):
        for pr in page["pullRequests"]["nodes"]:
            if target and str(pr["number"]) != target[0]:
                continue
            if target and pr["headRefOid"] != target[1]:
                row = dict(number=pr["number"], head=pr["headRefOid"], error="head changed")
                print(json.dumps(row))
                return 1
            try:
                row = inspect(pr, require_current_commit=target is not None)
            except (subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError):
                failed = True
                row = dict(number=pr["number"], error="incomplete snapshot, recheck before repair")
            print(json.dumps(row), flush=True)
            if target:
                return int(failed or bool(row["unresolved"]))
    if target:
        print(json.dumps(dict(number=target[0], error="open PR not found")))
        return 1
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
