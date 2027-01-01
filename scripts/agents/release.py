"""PR routing and opt-in, head-pinned release for low-risk index maintenance."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.agents import worktrees as wt
from scripts.agents.merge_evidence import progress_only
from scripts.agents.outcome_review import eligible as outcome_eligible
from scripts.agents.review import DATA_LOGIC, enrollment_blocker, nonvisual, risk
from scripts.agents.work_orders import GateItem, TaskState


def changed_paths(repo: Path, base: str, head: str) -> list[str]:
    raw = wt.git(repo, "diff", "--name-only", "--no-renames", "-z", base + "..." + head)
    return [p for p in raw.decode().split("\0") if p]


def classify(repo: Path, base: str, head: str) -> int:
    return max(map(risk, changed_paths(repo, base, head)), default=3)


def eligible(states: dict[str, TaskState]) -> bool:
    history = [
        g for task in states.values() for g in task.gates if g.risk == 0 and g.status == "DONE"
    ]
    return len({g.commit for g in history if g.commit}) >= 20 and all(
        g.outcome == "clean" for g in history
    )


def approved(repo: Path, pr: int, head: str) -> bool:
    pages = json.loads(
        subprocess.check_output(
            [
                "gh",
                "api",
                "--paginate",
                "--slurp",
                f"repos/{{owner}}/{{repo}}/pulls/{pr}/reviews?per_page=100",
            ],
            cwd=repo,
        )
    )
    latest = {}
    for page in pages:
        for row in page:
            user = row.get("user") or {}
            if user.get("type") == "User" and row["state"] in {
                "APPROVED",
                "CHANGES_REQUESTED",
                "DISMISSED",
            }:
                latest[user["id"]] = row
    return any(
        row["commit_id"] == head and row["state"] == "APPROVED" for row in latest.values()
    ) and not any(row["state"] == "CHANGES_REQUESTED" for row in latest.values())


def attributed_body(pr: dict[str, Any]) -> str:
    """Keep the single reviewed commit's body when Git recognizes agent attribution."""
    commits = pr.get("commits", [])
    if len(commits) != 1 or commits[0]["oid"] != pr["headRefOid"]:
        return ""
    body: str = commits[0]["messageBody"]
    if not body:
        return ""
    trailers = subprocess.run(
        ["git", "interpret-trailers", "--parse", "--no-divider"],
        input="Subject\n\n" + body,
        text=True,
        capture_output=True,
        check=True,
    ).stdout
    for line in trailers.splitlines():
        key, _, value = line.partition(":")
        if key.casefold() == "agent-authored" and value.strip():
            return body
    return ""


def merge(
    repo: Path, states: dict[str, TaskState], g: GateItem, pr: int, authorized_head: str
) -> None:
    """Require explicit per-head consent, review evidence, matching patch and green checks."""
    if (
        not eligible(states)
        or g.status != "REVIEW"
        or g.risk != 0
        or not g.reviewer
        or not g.approval
    ):
        raise ValueError("Insufficient reviewed R0 history or missing consent")
    fields = "baseRefName,baseRefOid,headRefOid,isDraft,state,reviewDecision,mergeStateStatus,isCrossRepository,commits"
    data = json.loads(
        subprocess.check_output(["gh", "pr", "view", str(pr), "--json", fields], cwd=repo)
    )
    base, head = data["baseRefOid"], data["headRefOid"]
    if (
        head != authorized_head
        or data["baseRefName"] != "main"
        or data["state"] != "OPEN"
        or data["isDraft"]
        or data["isCrossRepository"]
        or data["reviewDecision"] != "APPROVED"
        or not approved(repo, pr, head)
        or data["mergeStateStatus"] != "CLEAN"
        or base != g.base
        or wt.ref(repo, head + "^") != base
        or classify(repo, base, head) != 0
    ):
        raise ValueError("PR must be approved, current and clean")
    delta = wt.git(repo, "diff", *wt.DIFF, base, head)
    if (
        hashlib.sha256(delta).hexdigest() != g.digest
        or delta != wt.patch_path(repo, g).read_bytes()
        or wt.snapshot(g) != delta
    ):
        raise ValueError("Reviewed patch differs from PR")
    checks = json.loads(
        subprocess.check_output(["gh", "pr", "checks", str(pr), "--json", "name,bucket"], cwd=repo)
    )
    if not {"web-ci", "page-smoke", "diff-coverage"} <= {c["name"] for c in checks} or any(
        c["bucket"] != "pass" for c in checks
    ):
        raise ValueError("Missing or unsuccessful checks")
    command = ["gh", "pr", "merge", str(pr), "--squash", "--match-head-commit", head]
    if body := attributed_body(data):
        command.append("--body=" + body)
    subprocess.run(command, cwd=repo, check=True)


def report(paths: list[str], head: str, number: int | None, base: str = "") -> None:
    tier = max(map(risk, paths), default=3)
    print(f"### Risk tier R{tier} · reviewed head `{head}`\n")
    if any(p.startswith("worker/") or p == ".github/workflows/deploy-worker.yml" for p in paths):
        print("Owner merge may publish Pages and deploy the Worker. Confirm deployment authority.")
    else:
        print("Owner merge may publish Pages. The agent sweep does not dispatch deployment.")
    if number is None and outcome_eligible(set(paths), base, head):
        print("Prediction settlement requires independent evidence and current Codex review.")
    elif number is None and progress_only(set(paths), base, head):
        print(
            "Monitor progress changes require verified evidence, a pinned marker and current Codex review."
        )
    elif reason := enrollment_blocker(paths):
        blocked = [p for p in paths if not nonvisual(p)] or paths
        print(f"Require human sign-off and independent review. Reason — {reason}.")
        print("\n".join(f"    {ascii(p)}" for p in blocked))
        if number is not None and not approved(Path.cwd(), number, head):
            raise SystemExit("Current head requires independent human approval")
    else:
        print("Require independent review on the current commit and green checks.")
        if DATA_LOGIC.intersection(paths):
            print("Require head-pinned data and rendering verification and JS regressions.")
        if tier == 3:
            print("Verify financial invariants or harness behavior with regression tests.")


if __name__ == "__main__":
    report(
        changed_paths(Path.cwd(), sys.argv[1], sys.argv[2]),
        sys.argv[2],
        int(sys.argv[3]) if len(sys.argv) == 4 else None,
        sys.argv[1],
    )
