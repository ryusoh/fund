"""Sweep Dependabot manifests from trusted main, without granting blanket approvals."""

import os
import subprocess

from scripts.agents import auto_merge as merge
from scripts.agents.merge_sweep import main_ready

BOT = "dependabot[bot]"
MANIFESTS = {"package.json", "package-lock.json", "requirements.txt", "requirements-dev.txt"}


def eligible(pr: merge.Row, files: list[merge.Row]) -> bool:
    labels = {label["name"].casefold() for label in pr["labels"]}
    return bool(
        pr["state"] == "OPEN"
        and not pr["isDraft"]
        and not pr["isCrossRepository"]
        and pr["author"].get("is_bot")
        and pr["author"]["login"] == "app/dependabot"
        and pr["baseRefName"] == "main"
        and pr["headRefName"].startswith("dependabot/")
        and pr["headRefOid"]
        and pr["mergeStateStatus"] == "CLEAN"
        and pr["reviewDecision"] in (None, "", "APPROVED")
        and "automerge" in labels
        and not (labels & merge.HOLD_LABELS)
        and 0 < len(files) == pr["changedFiles"]
        and all(
            f["status"] == "modified"
            and f["filename"] in MANIFESTS
            and not f.get("previous_filename")
            for f in files
        )
        and merge.checks_green(pr["statusCheckRollup"], dependabot=True)
    )


def sweep(repo: str, number: int, base: str) -> str | None:
    url = f"repos/{repo}/pulls/{number}"
    view = ("pr", "view", str(number), "--repo", repo, "--json", merge.FIELDS)
    pr = merge.gh(*view)
    files = merge.gh("api", f"{url}/files?per_page=100")
    if not eligible(pr, files) or pr["baseRefOid"] != base:
        return None
    head = pr["headRefOid"]
    reviews, comments = merge.review_data(repo, number)
    if merge.review_objection(reviews, head, comments):
        return None
    if not merge.resolved(repo, number, head, commit_author=BOT):
        return None
    if merge.gh(*view) != pr or merge.review_data(repo, number) != (reviews, comments):
        return None
    if merge.gh("api", f"repos/{repo}/git/ref/heads/main")["object"]["sha"] != pr["baseRefOid"]:
        return None
    result = merge.gh(
        "api",
        "--method",
        "PUT",
        f"{url}/merge",
        "-f",
        "merge_method=squash",
        "-f",
        f"sha={head}",
        "-f",
        f"commit_title=build(deps): update dependencies (#{number})",
    )
    if not result["merged"] or not result.get("sha"):
        raise RuntimeError(f"Merge rejected for #{number}")
    return str(result["sha"])


def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    base = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if not main_ready(repo, base):
        return
    pages = merge.gh(
        "api", "--paginate", "--slurp", f"repos/{repo}/pulls?state=open&base=main&per_page=100"
    )
    # Advance only through confirmed squashes from this run. An unrelated
    # main change still stops the stale snapshot at the live ref check.
    current = base
    for page in pages:
        for pr in page:
            if pr["user"]["login"] == BOT and pr["base"]["sha"] == base:
                if merged := sweep(repo, pr["number"], current):
                    if not main_ready(repo, merged):
                        return
                    current = merged


if __name__ == "__main__":
    main()
