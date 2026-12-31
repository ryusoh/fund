"""Dependabot runs only on complete, green manifest changes."""

from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml  # type: ignore[import-untyped]

from scripts.agents import dependency_merge as deps
from tests.python.test_agent_auto_merge import candidate

FILES = [{"filename": "requirements.txt", "status": "modified"}]


def pull():
    pr = candidate() | dict(
        author=dict(is_bot=True, login="app/dependabot"),
        headRefName="dependabot/pip/update",
        labels=[dict(name="automerge")],
    )
    for item in pr["statusCheckRollup"]:
        if item["name"] in {"diff-coverage", "pr-title"}:
            item["conclusion"] = "SKIPPED"
    return pr


def test_classification_and_applicable_checks():
    pr = pull()
    assert deps.eligible(pr, FILES)
    assert not deps.merge.checks_green(pr["statusCheckRollup"])
    for change in (
        dict(author={"login": "app/dependabot"}),
        dict(isDraft=True),
        dict(isCrossRepository=True),
        dict(changedFiles=2),
        dict(labels=pr["labels"] + [{"name": "hold"}]),
        dict(reviewDecision="CHANGES_REQUESTED"),
        dict(statusCheckRollup=[]),
        dict(headRefName="other"),
    ):
        assert not deps.eligible(pr | change, FILES)
    for files in (
        [],
        [dict(FILES[0], filename=".github/workflows/ci.yml")],
        [dict(FILES[0], previous_filename="other")],
        [dict(FILES[0], status="removed")],
    ):
        assert not deps.eligible(pr, files)
    for check in pr["statusCheckRollup"]:
        status = check["conclusion"]
        check["conclusion"] = "FAILURE"
        assert not deps.eligible(pr, FILES)
        check["conclusion"] = status


@pytest.mark.parametrize("hold", ["base", "review", "history", "head", "main", "reject", "none"])
def test_recheck_before_pinned_merge(monkeypatch, hold):
    pr = pull()
    replies = [
        pr,
        FILES,
        pr | dict(headRefOid="other" if hold == "head" else "abc"),
        {"object": {"sha": "other" if hold == "main" else "base"}},
        {"merged": hold != "reject", "sha": "result"},
    ]
    api = Mock(side_effect=replies)
    monkeypatch.setattr(deps.merge, "gh", api)
    monkeypatch.setattr(
        deps.merge,
        "review_data",
        Mock(return_value=([{"state": "PENDING"}] if hold == "review" else [], [])),
    )
    history = Mock(return_value=hold != "history")
    monkeypatch.setattr(deps.merge, "resolved", history)
    if hold == "reject":
        with pytest.raises(RuntimeError):
            deps.sweep("owner/repo", 4, "base")
    else:
        deps.sweep("owner/repo", 4, "other" if hold == "base" else "base")
    if hold in ("none", "reject"):
        history.assert_called_once_with("owner/repo", 4, "abc", commit_author="dependabot[bot]")
        assert "sha=abc" in api.call_args.args and "PUT" in api.call_args.args
    else:
        assert all("PUT" not in c.args for c in api.call_args_list)


def test_sweep_uses_trusted_main(monkeypatch):
    workflow = yaml.safe_load(Path(".github/workflows/auto-merge-dependabot.yml").read_text())
    job = workflow["jobs"]["ensure-and-merge"]
    assert "refs/heads/main" in job["if"]
    assert job["steps"][0]["with"] == {"ref": "refs/heads/main", "persist-credentials": False}
    assert "AUTO_APPROVE_TOKEN" not in str(workflow)
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setattr(deps.subprocess, "check_output", Mock(return_value="main"))
    monkeypatch.setattr(deps, "main_ready", Mock(side_effect=[False, True]))
    bot = dict(number=8, user={"login": deps.BOT}, base={"sha": "main"})
    monkeypatch.setattr(
        deps.merge, "gh", Mock(return_value=[[bot | dict(user={"login": "owner"})], [bot]])
    )
    sweep = Mock(return_value=None)
    monkeypatch.setattr(deps, "sweep", sweep)
    deps.main()
    deps.main()
    sweep.assert_called_once_with("owner/repo", 8, "main")


def test_follow_up_only_on_confirmed_green_squash(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setattr(deps.subprocess, "check_output", Mock(return_value="base"))
    ready = Mock(side_effect=[True, True, False])
    monkeypatch.setattr(deps, "main_ready", ready)
    rows = [dict(number=n, user={"login": deps.BOT}, base={"sha": "base"}) for n in range(3)]
    monkeypatch.setattr(deps.merge, "gh", Mock(return_value=[rows]))
    sweep = Mock(side_effect=["first", "second"])
    monkeypatch.setattr(deps, "sweep", sweep)
    deps.main()
    assert [c.args for c in sweep.call_args_list] == [
        ("owner/repo", 0, "base"),
        ("owner/repo", 1, "first"),
    ]
    assert ready.call_args.args == ("owner/repo", "second")
