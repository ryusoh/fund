"""Exercise the event-driven sweep with recorded policy calls and no live writes."""

from pathlib import Path
from unittest.mock import Mock, call

import pytest
import yaml  # type: ignore[import-untyped]

from scripts.agents import auto_merge, merge_sweep

ROW = {"number": 1, "draft": False}
GREEN = {"total_count": 1, "workflow_runs": [{"conclusion": "success"}]}


@pytest.mark.parametrize("conclusion", [None, "failure", "cancelled", "skipped"])
def test_wait_for_main(monkeypatch, conclusion):
    api = Mock(
        side_effect=[GREEN, {"total_count": 1, "workflow_runs": [{"conclusion": conclusion}]}]
    )
    monkeypatch.setattr(auto_merge, "gh", api)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/fund")
    monkeypatch.setattr(merge_sweep.subprocess, "check_output", Mock(return_value="base"))
    merge_sweep.main()
    assert api.call_count == 2 and "head_sha=base" in api.call_args.args[1]


def test_select_one_pinned_preview_after_holds_and_read_failures(monkeypatch, tmp_path):
    import subprocess

    monkeypatch.setenv("GITHUB_RUN_NUMBER", "0")
    output = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/fund")
    monkeypatch.setattr(merge_sweep.subprocess, "check_output", Mock(return_value="base"))
    rows = [ROW | {"number": n} for n in range(6, 0, -1)] + [ROW | {"draft": True}]
    candidate = {"headRefOid": "head"}
    verify = Mock(
        side_effect=[
            "hold",
            subprocess.CalledProcessError(1, ["gh"]),
            candidate,
        ]
    )
    monkeypatch.setattr(auto_merge, "check_candidate", verify)
    api = Mock(side_effect=[{"total_count": 0}, GREEN, [rows[:4], rows[4:]]])
    monkeypatch.setattr(auto_merge, "gh", api)
    merge_sweep.main()
    assert verify.call_args_list == [call("owner/fund", n, "base") for n in range(1, 4)]
    assert output.read_text().splitlines() == ["number=3", "base=base", "head=head"]
    assert "--paginate" in api.call_args.args and "--slurp" in api.call_args.args
    assert all("PUT" not in c.args for c in api.call_args_list)


@pytest.mark.parametrize("base", ["base", "changed"])
def test_only_write_with_tested_base_and_head(monkeypatch, base):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/fund")
    monkeypatch.setenv("TESTED_BASE", "base")
    monkeypatch.setenv("TESTED_HEAD", "head")
    monkeypatch.setenv("TESTED_NUMBER", "42")
    monkeypatch.setattr(merge_sweep.subprocess, "check_output", Mock(return_value=base))
    monkeypatch.setattr(auto_merge, "gh", Mock(return_value=GREEN))
    attempt = Mock()
    monkeypatch.setattr(auto_merge, "attempt", attempt)
    merge_sweep.main()
    assert attempt.call_args_list == (
        [call("owner/fund", 42, "base", "head")] if base == "base" else []
    )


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
    job = workflow["jobs"]["select"]
    assert workflow["concurrency"] == {"group": "agent-merge", "cancel-in-progress": "false"}
    for guard in (
        "github.ref == 'refs/heads/main'",
        "github.event.workflow_run.conclusion == 'success'",
        "github.event.workflow_run.head_repository.full_name == github.repository",
        "github.event.workflow_run.event == 'pull_request'",
        "github.event.comment.user.id == 199175422",
    ):
        assert guard in job["if"]
    integration = workflow["jobs"]["integration"]
    assert integration["permissions"] == {"contents": "read"}
    ci = yaml.load(Path(".github/workflows/ci.yml").read_text(), Loader=yaml.BaseLoader)
    assert ci["on"]["workflow_call"]["inputs"]["base"]["required"] == "true"
    for check in ["web-ci", "page-smoke"]:
        config = ci["jobs"][check]["steps"][0]["with"]
        # Keep event checkout on pushes. A bare SHA loses main and breaks bot hygiene.
        assert config["ref"] == "${{ inputs.base }}"
        assert config["persist-credentials"] == "${{ !inputs.base }}"
        combine = next(s for s in ci["jobs"][check]["steps"] if s.get("id") == "integrate")
        assert combine["if"] == "inputs.base != ''"
        assert '"$BASE $REVIEWED"' in combine["run"]
    assert integration["uses"] == "./.github/workflows/ci.yml"
    for field in ["base", "head"]:
        assert "needs.select.outputs." + field in integration["with"][field]
    assert "write" not in job["permissions"].values()
    write = workflow["jobs"]["squash"]
    assert write["needs"] == ["select", "integration"]
    assert write["if"] == "needs.integration.result == 'success'"
    assert write["steps"][0] == job["steps"][0]
    assert write["steps"][1]["env"]["TESTED_HEAD"] == "${{ needs.select.outputs.head }}"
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
    assert "github.event.pull_request." not in sweep["jobs"]["select"]["if"]


def test_failed_preview_cannot_starve_next_candidate(monkeypatch, tmp_path):
    monkeypatch.setattr(auto_merge, "check_candidate", Mock(return_value={"headRefOid": "head"}))
    for run, number in [(2, 1), (3, 2)]:
        monkeypatch.setenv("GITHUB_RUN_NUMBER", str(run))
        output = tmp_path / str(run)
        monkeypatch.setenv("GITHUB_OUTPUT", str(output))
        monkeypatch.setattr(
            auto_merge,
            "gh",
            Mock(return_value=[[ROW | {"number": 2}], [ROW]]),
        )
        merge_sweep.select("owner/repo", "base")
        assert output.read_text().startswith(f"number={number}\n")
