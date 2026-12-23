"""Exercise the event-driven sweep with recorded policy calls and no live writes."""

from pathlib import Path
from unittest.mock import Mock, call

import pytest
import yaml  # type: ignore[import-untyped]

from scripts.agents import auto_merge, merge_sweep

PULL = {"merged": True, "merge_commit_sha": "new", "changed_files": 1}
TIP = {"sha": "new", "parents": [{"sha": "old"}], "files": [{"filename": "docs/ok.md"}]}
ROW = {"number": 1, "headRefName": "agent/one", "isDraft": False}


def test_each_candidate_rechecks_policy_against_current_main(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/fund")
    monkeypatch.setenv("GITHUB_SHA", "stale-event")
    checkout = Mock(return_value="old\n")
    monkeypatch.setattr(merge_sweep.subprocess, "check_output", checkout)
    rows = [
        ROW | {"number": 10, "isDraft": True},
        ROW | {"number": 11, "headRefName": "other"},
        ROW,
        ROW | {"number": 2, "headRefName": "codex/two"},
        ROW | {"number": 3},
        ROW | {"number": 4},
    ]
    api = Mock(side_effect=[rows, PULL, TIP, PULL, TIP])
    attempt = Mock(side_effect=[False, True, True])
    monkeypatch.setattr(auto_merge, "gh", api)
    monkeypatch.setattr(auto_merge, "attempt", attempt)
    merge_sweep.main()
    checkout.assert_called_once_with(["git", "rev-parse", "HEAD"], text=True)
    assert attempt.call_args_list == [
        call("owner/fund", 1, "old"),
        call("owner/fund", 2, "old"),
        call("owner/fund", 3, "new"),
    ]
    assert api.call_args_list[1:3] == [
        call("api", "repos/owner/fund/pulls/2"),
        call("api", "repos/owner/fund/commits/main"),
    ]


@pytest.mark.parametrize(
    "pull,tip",
    [
        ({"merged": False}, {}),
        ({"merge_commit_sha": "other"}, {}),
        ({}, {"parents": [{"sha": "other"}]}),
        ({}, {"parents": []}),
        ({}, {"files": []}),
        ({}, {"files": [{"filename": "scripts/agents/review.py"}]}),
        ({}, {"files": [{"filename": "scripts/x.py", "previous_filename": "scripts/agents/x.py"}]}),
    ],
)
def test_stop_on_unexpected_base_or_policy_change(monkeypatch, pull, tip):
    monkeypatch.setattr(auto_merge, "gh", Mock(side_effect=[PULL | pull, TIP | tip]))
    assert merge_sweep.next_base("owner/fund", 1, "old") is None


def test_wakeups_use_only_trusted_checkout():
    workflow = yaml.load(
        Path(".github/workflows/agent-merge.yml").read_text(), Loader=yaml.BaseLoader
    )
    events = workflow["on"]
    assert events["schedule"] and "workflow_dispatch" in events
    assert "pull_request_target" not in events
    assert "pull_request" not in events
    assert set(events["issue_comment"]["types"]) == {"created", "edited"}
    assert events["workflow_run"]["types"] == ["completed"]
    assert {"CI", "PR risk assessment", "npm-audit", "Commit lint"} <= set(
        events["workflow_run"]["workflows"]
    )
    job = workflow["jobs"]["sweep"]
    assert job["concurrency"] == {"group": "agent-merge", "cancel-in-progress": "false"}
    for guard in (
        "github.ref == 'refs/heads/main'",
        "github.event.workflow_run.conclusion == 'success'",
        "github.event.workflow_run.head_repository.full_name == github.repository",
        "github.event.workflow_run.event == 'pull_request'",
        "github.event.comment.user.id == 199175422",
    ):
        assert guard in job["if"]
    checkout, sweep = job["steps"]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"ref": "refs/heads/main", "persist-credentials": "false"}
    assert sweep["run"] == "python3 -m scripts.agents.merge_sweep"


def test_enrollment_edit_runs_read_only_title_check_before_sweep():
    def workflow(name):
        return yaml.load(Path(f".github/workflows/{name}.yml").read_text(), Loader=yaml.BaseLoader)

    lint = workflow("commit-lint")
    sweep = workflow("agent-merge")
    event = lint["on"]["pull_request"]
    assert event["branches"] == ["main"]
    assert set(event["types"]) == {"opened", "synchronize", "reopened", "edited"}
    assert lint["permissions"] == {"contents": "read"}
    assert "permissions" not in lint["jobs"]["pr-title"]
    assert lint["name"] in sweep["on"]["workflow_run"]["workflows"]
    assert "github.event.pull_request." not in sweep["jobs"]["sweep"]["if"]
