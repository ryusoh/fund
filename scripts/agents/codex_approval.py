"""Record verified Codex summaries as commit-specific GitHub Actions reviews."""

import os

from scripts.agents import auto_merge as merge

QUERY = """
query($owner:String!, $name:String!, $number:Int!) {
  repository(owner:$owner,name:$name) {
    pullRequest(number:$number) {
      state isDraft baseRefName headRefOid headRepository { nameWithOwner }
      body changedFiles
      author { login } reviewDecision
      labels(first:100) { pageInfo { hasNextPage } nodes { name } }
      reviewRequests(first:1) { totalCount }
      reviewThreads(first:100) { pageInfo { hasNextPage } nodes { isResolved } }
    }
  }
}
"""


def snapshot(repo: str, number: int) -> merge.Row:
    owner, name = repo.split("/")
    result = merge.gh(
        "api",
        "graphql",
        "-f",
        f"query={QUERY}",
        "-f",
        f"owner={owner}",
        "-f",
        f"name={name}",
        "-F",
        f"number={number}",
    )
    if result.get("errors"):
        raise RuntimeError("Incomplete PR metadata")
    pr: merge.Row = result["data"]["repository"]["pullRequest"]
    return pr


def eligible(repo: str, pr: merge.Row) -> bool:
    labels = pr["labels"]
    threads = pr["reviewThreads"]
    return bool(
        pr["state"] == "OPEN"
        and not pr["isDraft"]
        and pr["baseRefName"] == "main"
        and pr["headRefOid"]
        and (pr["headRepository"] or {}).get("nameWithOwner") == repo
        and (pr["author"] or {}).get("login") == repo.split("/")[0]
        and f'<!-- agent-merge: nonvisual {pr["headRefOid"]} -->' in pr["body"].splitlines()
        and pr["reviewDecision"] != "CHANGES_REQUESTED"
        and pr["reviewRequests"]["totalCount"] == 0
        and not labels["pageInfo"]["hasNextPage"]
        and not any(label["name"].casefold() in merge.HOLD_LABELS for label in labels["nodes"])
        and not threads["pageInfo"]["hasNextPage"]
        and all(thread["isResolved"] is True for thread in threads["nodes"])
    )


def approve(repo: str, number: int) -> None:
    pr = snapshot(repo, number)
    if not eligible(repo, pr):
        return
    head = pr["headRefOid"]
    reviews, comments = merge.review_data(repo, number)
    if merge.codex_review(comments, head) is not True or merge.review_hold(
        reviews, head, 0, repo, comments
    ):
        return
    if any(
        r["user"]["id"] == 41898282
        and r["commit_id"] == head
        and r["state"] in {"APPROVED", "DISMISSED"}
        for r in reviews
    ):
        return
    url = f"repos/{repo}/pulls/{number}"
    files = merge.gh("api", f"{url}/files?per_page=100")
    paths = [p for f in files for p in (f["filename"], f.get("previous_filename")) if p]
    if (
        len(files) != pr["changedFiles"]
        or merge.enrollment_blocker(paths)
        or any(f.get("status") == "renamed" and not f.get("previous_filename") for f in files)
    ):
        print(f"Review evidence only for #{number} at {head}. No automated approval.")
        return
    if merge.review_data(repo, number) != (reviews, comments) or snapshot(repo, number) != pr:
        return
    merge.gh(
        "api",
        "--method",
        "POST",
        f"{url}/reviews",
        "-f",
        "event=APPROVE",
        "-f",
        f"commit_id={head}",
        "-f",
        f"body=Codex completed review of {head} with no unresolved findings. "
        "Automated approval. Any required human sign-off and merge checks still apply.",
    )
    print(f"Approved #{number} at {head}")


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    if number := os.environ.get("PR_NUMBER"):
        approve(repo, int(number))
        return
    pages = merge.gh(
        "api", "--paginate", "--slurp", f"repos/{repo}/pulls?state=open&base=main&per_page=100"
    )
    for page in pages:
        for pr in page:
            if not pr["draft"]:
                approve(repo, pr["number"])


if __name__ == "__main__":
    main()
