"""Read-only Actions inventory for the fund pipeline repair coordinator."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any

REPO = "ryusoh/fund"
WORKFLOWS = (
    "twrr-refresh.yaml",
    "analysis-sync.yml",
    "valuation-watchdog.yml",
    "daily-forex-update.yml",
    "update-vt-sectors.yml",
    "screener-sync.yml",
)
Row = dict[str, Any]


def _get(path: str) -> Any:
    result = subprocess.run(
        ["gh", "api", f"repos/{REPO}/{path}"],
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    return json.loads(result.stdout)


def _positive(n: Any) -> int:
    if type(n) is not int or n < 1:
        raise ValueError("Expected a positive identifier")
    return n


def _runs(workflow: str) -> list[Row]:
    data = _get(f"actions/workflows/{workflow}/runs?branch=main&per_page=20")
    rows = data["workflow_runs"]
    if not isinstance(rows, list) or len(rows) != min(20, data["total_count"]):
        raise ValueError("Incomplete run inventory")
    runs = []
    for run in rows:
        if run["event"] not in ("workflow_dispatch", "schedule") and not (
            workflow == "analysis-sync.yml" and run["event"] == "push"
        ):
            continue
        if (
            run["head_branch"] != "main"
            or run["path"] != f".github/workflows/{workflow}"
            or run["repository"]["full_name"] != REPO
            or run["head_repository"]["full_name"] != REPO
            or not re.fullmatch("[0-9a-f]{40}", run["head_sha"])
        ):
            raise ValueError("Unexpected run identity")
        for key in ("id", "run_number", "run_attempt"):
            _positive(run[key])
        runs.append(run)
    # A rerun of an old commit retains its original run number.
    return sorted(runs, key=lambda run: run["run_number"], reverse=True)


def _failed_jobs(run: Row) -> list[Row]:
    page = _get(f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")
    jobs = page["jobs"]
    if not isinstance(jobs, list) or len(jobs) != page["total_count"]:
        raise ValueError("Incomplete job inventory")
    failed = []
    for job in jobs:
        if job["status"] != "completed" or any(
            job[k] != run[v]
            for k, v in (("run_id", "id"), ("run_attempt", "run_attempt"), ("head_sha", "head_sha"))
        ):
            raise ValueError("Job does not belong to the completed attempt")
        if job["conclusion"] == "failure":
            steps = [_positive(s["number"]) for s in job["steps"] if s["conclusion"] == "failure"]
            failed.append(dict(job=_positive(job["id"]), steps=steps))
    return failed


def _safety_net(run: Row, now: datetime) -> bool:
    if run["event"] != "schedule":
        return False
    created = datetime.strptime(run["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc
    )
    morning = created + timedelta(days=int(created.hour >= 18))
    rescue = morning.replace(hour=5, minute=12, second=0)
    return 1 <= rescue.weekday() <= 5 and created < rescue and now < rescue + timedelta(hours=2)


def inspect(workflow: str, now: datetime) -> Row:
    if workflow not in WORKFLOWS:
        raise ValueError("Unknown workflow")
    runs = _runs(workflow)
    if not runs:
        return dict(action="no_history")
    run = runs[0]
    row = dict(
        run=run["id"],
        attempt=run["run_attempt"],
        sha=run["head_sha"],
        event=run["event"],
        url=f"https://github.com/{REPO}/actions/runs/{run['id']}",
    )
    if run["status"] != "completed":
        return dict(row, action="wait")
    conclusion = run["conclusion"]
    if conclusion == "success":
        for prior in runs[1:]:
            if prior["conclusion"] == "success":
                break
            if prior["conclusion"] == "failure":
                return dict(row, action="verify_output", previous_failure=prior["id"])
            if prior["conclusion"] not in ("skipped", "cancelled"):
                return dict(row, action="verify_output")
        return dict(row, action="verify_output" if run["run_attempt"] > 1 else "success")
    if conclusion != "failure":
        return dict(row, action="review", reason="check_run_and_annotations")
    if workflow == "twrr-refresh.yaml" and _safety_net(run, now):
        return dict(row, action="wait_for_safety_net")
    jobs = _failed_jobs(run)
    if not any(job["steps"] for job in jobs):
        return dict(row, action="review", reason="no_failed_step")
    # Reuse one repair branch across attempts and consecutive failed crons.
    first = run
    for prior in runs[1:]:
        if prior["conclusion"] == "success":
            break
        if prior["conclusion"] == "failure":
            first = prior
    else:
        if len(runs) >= 20:
            return dict(row, action="review", reason="check_older_incident")
    branch = f"codex/repair-{workflow.split('.')[0]}-{first['id']}"
    prs = _get(f"pulls?state=all&head=ryusoh:{branch}&per_page=1")
    if not isinstance(prs, list):
        raise ValueError("Missing PR inventory")
    if prs:
        return dict(row, action="check_existing_pr", pr=_positive(prs[0]["number"]))
    return dict(row, action="diagnose", branch=branch, failed_jobs=jobs)


def main() -> int:
    now = datetime.now(timezone.utc)
    failed = False
    for workflow in WORKFLOWS:
        try:
            result = inspect(workflow, now)
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
            # Never surface remote text, logs or credentials in the inventory.
            result = dict(action="unknown")
            failed = True
        print(json.dumps(dict(workflow=workflow, **result)))
    return 2 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
