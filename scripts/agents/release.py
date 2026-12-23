"""PR routing and opt-in, head-pinned release for low-risk index maintenance."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from scripts.agents import worktrees as wt
from scripts.agents.review import risk
from scripts.agents.work_orders import GateItem, TaskState


def classify(repo: Path, base: str, head: str) -> int:
    raw = wt.git(repo, "diff", "--name-only", "--no-renames", "-z", base + "..." + head)
    return max((risk(p) for p in raw.decode().split("\0") if p), default=3)


def eligible(states: dict[str, TaskState]) -> bool:
    history = [
        g for task in states.values() for g in task.gates if g.risk == 0 and g.status == "DONE"
    ]
    return len({g.commit for g in history if g.commit}) >= 20 and all(
        g.outcome == "clean" for g in history
    )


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
    fields = "baseRefName,baseRefOid,headRefOid,isDraft,state,reviewDecision,mergeStateStatus,isCrossRepository"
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
    subprocess.run(
        ["gh", "pr", "merge", str(pr), "--squash", "--match-head-commit", head],
        cwd=repo,
        check=True,
    )


if __name__ == "__main__":
    tier = classify(Path.cwd(), sys.argv[1], sys.argv[2])
    print(f"### Risk tier R{tier}\n")
    print(
        (
            "Review documentation",
            "Review scoped evidence",
            "Require independent behavioral review",
            "Require independent review and explicit human approval",
        )[tier]
    )
