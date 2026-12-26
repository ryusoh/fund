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
        commits(last:1) { totalCount nodes { commit { oid messageBody statusCheckRollup { state } } } }
        reviewThreads(first:100) { totalCount nodes { id isResolved } }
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


def inspect(pr: Row) -> Row:
    commit = pr["commits"]["nodes"][0]["commit"]
    candidate = (
        (pr["author"] or {}).get("login") == "ryusoh"
        and pr["isCrossRepository"] is False
        and pr["baseRefName"] == "main"
        and pr["headRefName"].startswith(("codex/", "agent/", "research/"))
        and pr["commits"]["totalCount"] == 1
        and bool(attributed_body(dict(pr, commits=[commit])))
    )
    comments = fetch(f"repos/{REPO}/issues/{pr['number']}/comments?per_page=100")
    return dict(
        number=pr["number"],
        head=pr["headRefOid"],
        base=pr["baseRef"]["target"]["oid"],
        draft=pr["isDraft"],
        repair_candidate=candidate,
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
