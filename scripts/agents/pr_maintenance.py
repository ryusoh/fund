"""Read-only inventory for the scheduled ryusoh/fund maintenance coordinator.

Run python3 -m scripts.agents.pr_maintenance on trusted main. Each JSON line
identifies a snapshot to inspect, never authorization to push, resolve or merge.
"""

import json
import subprocess
from typing import Any

from scripts.agents.auto_merge import codex_review
from scripts.agents.release import attributed_body

REPO = "ryusoh/fund"
OPEN = """
query($endCursor:String) {
  repository(owner:"ryusoh", name:"fund") {
    pullRequests(states:OPEN, first:50, after:$endCursor, orderBy:{field:CREATED_AT,direction:ASC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number isDraft isCrossRepository author { login }
        headRefName headRefOid baseRefName baseRef { target { oid } }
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
    if len({r["id"] for r in rows}) != connection["totalCount"]:
        raise ValueError("thread count changed")
    return [r["id"] for r in rows if r["isResolved"] is not True]


def owner_commit(commit: Row) -> bool:
    authors = commit["authors"]
    if authors["totalCount"] != 1 or len(authors["nodes"]) != 1:
        return False
    return (authors["nodes"][0]["user"] or {}).get("login") == "ryusoh"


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
    return all(map(owner_commit, commits))


def repair_mode(pr: Row, commit: Row) -> str | None:
    if not (
        (pr["author"] or {}).get("login") == "ryusoh"
        and pr["isCrossRepository"] is False
        and pr["baseRefName"] == "main"
        and pr["headRefName"].startswith(("codex/", "agent/", "research/"))
        and commit["oid"] == pr["headRefOid"]
        and owner_commit(commit)
    ):
        return None
    if pr["commits"]["totalCount"] == 1:
        return "amend" if attributed_body(dict(pr, commits=[commit])) else "append"
    if pr["commits"]["totalCount"] > 1 and owner_history(pr):
        return "append"
    return None


def inspect(pr: Row) -> Row:
    commit = pr["commits"]["nodes"][0]["commit"]
    mode = repair_mode(pr, commit)
    comments = fetch(f"repos/{REPO}/issues/{pr['number']}/comments?per_page=100")
    return dict(
        number=pr["number"],
        head=pr["headRefOid"],
        base=pr["baseRef"]["target"]["oid"],
        draft=pr["isDraft"],
        repair_candidate=mode is not None,
        repair_mode=mode,
        mergeable=pr["mergeable"],
        checks=(commit["statusCheckRollup"] or {}).get("state"),
        decision=pr["reviewDecision"],
        requested=pr["reviewRequests"]["totalCount"],
        codex_current_and_clear=codex_review(comments, pr["headRefOid"]),
        unresolved=threads(pr),
    )


def main() -> int:
    failed = False
    for page in pages(OPEN):
        for pr in page["pullRequests"]["nodes"]:
            try:
                row = inspect(pr)
            except (subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError):
                failed = True
                row = dict(number=pr["number"], error="incomplete snapshot, recheck before repair")
            print(json.dumps(row), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
