"""Exercise scheduled Actions triage with offline run and attempt metadata."""

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.agents import pipeline_repair as repair

SYNC = "analysis-sync.yml"
TWRR = "twrr-refresh.yaml"
NOW = datetime(2026, 12, 26, 4, tzinfo=timezone.utc)


def run(number=295, conclusion="failure", workflow=SYNC, **changes):
    repo = dict(full_name="ryusoh/fund")
    row = dict(
        id=51935798313 + number - 295,
        run_number=number,
        run_attempt=1,
        head_branch="main",
        head_sha="a" * 40,
        repository=repo,
        head_repository=repo,
        path=f".github/workflows/{workflow}",
        event="push" if workflow == SYNC else "schedule",
        status="completed",
        conclusion=conclusion,
        created_at="2026-12-25T21:15:00Z",
    )
    return {**row, **changes}


def runs(*rows):
    return dict(total_count=len(rows), workflow_runs=list(rows))


def jobs(**changes):
    job = dict(
        id=160574922312,
        run_id=51935798313,
        run_attempt=1,
        head_sha="a" * 40,
        status="completed",
        conclusion="failure",
        steps=[dict(number=6, name="untrusted", conclusion="failure")],
    )
    return dict(total_count=1, jobs=[{**job, **changes}])


def inspect(monkeypatch, *responses, workflow=SYNC, now=NOW):
    api = Mock(side_effect=responses)
    monkeypatch.setattr(repair, "_get", api)
    result = repair.inspect(workflow, now)
    assert api.call_count == len(responses)
    return result


def test_inventory_matches_failure_watcher():
    folder = Path(".github/workflows")
    watcher = (folder / "pipeline-failure-alert.yml").read_text()
    names = {
        line.strip()[3:-1]
        for line in watcher.split("types:")[0].splitlines()
        if line.strip().startswith("- '")
    }
    assert {
        (folder / file).read_text().splitlines()[0].removeprefix("name: ")
        for file in repair.WORKFLOWS
    } == names


def test_sync_failure_and_recovery_do_not_depend_on_comment_or_update_order(monkeypatch):
    failed = run(run_attempt=2)
    row = inspect(monkeypatch, runs(failed), jobs(run_attempt=2), [])
    assert row["action"] == "diagnose"
    assert row["failed_jobs"] == [dict(job=160574922312, steps=[6])]
    assert "untrusted" not in json.dumps(row)
    assert (
        repair._get.call_args_list[1].args[0]
        == "actions/runs/51935798313/attempts/2/jobs?per_page=100"
    )
    assert row["branch"] == "codex/repair-analysis-sync-51935798313"
    fixed = run(296, "success", id=51936771529, head_sha="b" * 40)
    recovered = inspect(monkeypatch, runs(failed, fixed))
    assert recovered["action"] == "verify_output"
    assert recovered["run"] == 51936771529 and recovered["previous_failure"] == failed["id"]
    assert "branch" not in recovered
    assert inspect(monkeypatch, runs(run(297, "success"), fixed, failed))["action"] == "success"


def test_one_branch_between_successes_and_no_duplicate_pr(monkeypatch):
    history = runs(run(), run(294), run(293, "success"), run(292))
    row = inspect(monkeypatch, history, jobs(), [])
    assert row["branch"].endswith("-51935798312")
    existing = inspect(monkeypatch, history, jobs(), [dict(number=9)])
    assert existing["action"] == "check_existing_pr" and existing["pr"] == 9
    assert "state=all&head=ryusoh:" + row["branch"] in repair._get.call_args.args[0]
    history = runs(*(run(n) for n in range(295, 275, -1)))
    assert inspect(monkeypatch, history, jobs())["reason"] == "check_older_incident"


@pytest.mark.parametrize(
    "state", ["action_required", "startup_failure", "skipped", "cancelled", "timed_out"]
)
def test_platform_holds_and_interruptions_require_review(monkeypatch, state):
    assert inspect(monkeypatch, runs(run(conclusion=state)))["action"] == "review"


def test_no_automatic_edits_without_failed_step(monkeypatch):
    for page in (dict(total_count=0, jobs=[]), jobs(steps=[]), jobs(conclusion="success")):
        assert inspect(monkeypatch, runs(run()), page)["reason"] == "no_failed_step"
    assert inspect(monkeypatch, runs(run(event="pull_request")))["action"] == "no_history"
    assert inspect(monkeypatch, runs(run(296, None, status="queued"), run()))["action"] == "wait"
    assert (
        inspect(monkeypatch, runs(run(conclusion="success", run_attempt=2)))["action"]
        == "verify_output"
    )


def test_twrr_wait_expires_and_never_masks_manual_or_rescue_failure(monkeypatch):
    main = run(workflow=TWRR)
    delayed = dict(main, created_at="2026-12-26T01:05:26Z")
    for row in (main, delayed):
        assert inspect(monkeypatch, runs(row), workflow=TWRR)["action"] == "wait_for_safety_net"
    for row in (
        main,
        dict(main, event="workflow_dispatch"),
        dict(main, created_at="2026-12-26T05:12:00Z"),
    ):
        now = NOW.replace(hour=8) if row == main else NOW.replace(hour=6)
        assert (
            inspect(monkeypatch, runs(row), jobs(), [], workflow=TWRR, now=now)["action"]
            == "diagnose"
        )


@pytest.mark.parametrize(
    "responses",
    [
        [dict(total_count=1, workflow_runs=[])],
        [runs(run(head_branch="branch"))],
        [runs(run(head_repository=dict(full_name="fork/fund")))],
        [runs(run(path="other"))],
        [runs(run(head_sha="bad"))],
        [runs(run(id=True))],
        [runs(run()), dict(total_count=2, jobs=[])],
        [runs(run()), jobs(run_attempt=2)],
        [runs(run()), jobs(), {}],
    ],
)
def test_incomplete_or_untrusted_metadata_blocks_repair(monkeypatch, responses):
    with pytest.raises(ValueError):
        inspect(monkeypatch, *responses)


def test_api_is_read_only_and_partial_failure_is_explicit(monkeypatch, capsys):
    api = Mock(
        side_effect=[
            subprocess.CalledProcessError(1, "private"),
            subprocess.CompletedProcess([], 0, json.dumps(runs(run(conclusion="success")))),
        ]
    )
    monkeypatch.setattr(subprocess, "run", api)
    monkeypatch.setattr(repair, "WORKFLOWS", (TWRR, SYNC))
    assert repair.main() == 2
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert rows[0] == dict(workflow=TWRR, action="unknown")
    assert rows[1]["action"] == "success"
    for call in api.call_args_list:
        cmd = call.args[0]
        assert cmd[:2] == ["gh", "api"] and len(cmd) == 3
        assert cmd[2].startswith("repos/ryusoh/fund/actions/workflows/")
        assert cmd[2].endswith("?branch=main&per_page=20")
