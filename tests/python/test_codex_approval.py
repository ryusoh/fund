"""Automatic reviews must preserve human decisions and bind to the verified head."""

import json
from pathlib import Path
from unittest.mock import Mock, call

import pytest
import yaml  # type: ignore[import-untyped]

from scripts.agents import codex_approval as approval

REPO = "owner/repo"
HEAD = "a" * 40
FILE = {"filename": "docs/job.md", "status": "modified"}
BOT = {"id": 41898282, "type": "Bot", "login": "github-actions[bot]"}


def connection(*nodes, more=False):
    return {"pageInfo": {"hasNextPage": more}, "nodes": list(nodes)}


def snapshot(**changes):
    pr = dict(
        state="OPEN",
        isDraft=False,
        baseRefName="main",
        headRefOid=HEAD,
        headRepository={"nameWithOwner": REPO},
        author={"login": "owner"},
        changedFiles=1,
        reviewDecision=None,
        labels=connection(),
        reviewRequests={"totalCount": 0},
        reviewThreads=connection({"isResolved": True}),
    )
    return {"data": {"repository": {"pullRequest": pr | changes}}}


def summary(head=HEAD, unresolved=False):
    review = dict(commit_sha=head, status="completed", has_unresolved_findings=unresolved)
    return {
        "user": dict(id=199175422, type="Bot", login="chatgpt-codex-connector[bot]"),
        "body": "<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 "
        + json.dumps({"code_review": review})
        + " -->",
    }


def run(monkeypatch, *responses):
    api = Mock(side_effect=responses)
    monkeypatch.setattr(approval.merge, "gh", api)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("PR_NUMBER", "8")
    approval.main()
    assert api.call_count == len(responses)
    return api.call_args.args


def test_approve_only_verified_head(monkeypatch):
    reviews = [[dict(user=BOT, state="APPROVED", commit_id="older")]]
    comments = [[summary()]]
    args = run(
        monkeypatch, snapshot(), reviews, comments, [FILE], reviews, comments, snapshot(), {}
    )
    assert args[:4] == ("api", "--method", "POST", "repos/owner/repo/pulls/8/reviews")
    assert "event=APPROVE" in args and f"commit_id={HEAD}" in args
    assert not approval.merge.authorized(REPO, BOT)


@pytest.mark.parametrize(
    "pr",
    [
        snapshot(state="CLOSED"),
        snapshot(isDraft=True),
        snapshot(baseRefName="other"),
        snapshot(headRepository=None),
        snapshot(headRepository={"nameWithOwner": "fork/repo"}),
        snapshot(author={"login": "github-actions"}),
        snapshot(labels=connection({"name": "Hold"})),
        snapshot(reviewRequests={"totalCount": 1}),
        snapshot(reviewDecision="CHANGES_REQUESTED"),
        snapshot(reviewThreads=connection(more=True)),
        snapshot(reviewThreads=connection({"isResolved": False})),
    ],
)
def test_scope(monkeypatch, pr):
    run(monkeypatch, pr)


@pytest.mark.parametrize(
    "tail",
    [
        [[[]], [[]]],
        [[[]], [[summary("old")]]],
        [[[]], [[summary(unresolved=True)]]],
        *[
            [[[dict(user=BOT, state=state, commit_id=HEAD)]], [[summary()]]]
            for state in ("APPROVED", "DISMISSED", "CHANGES_REQUESTED", "PENDING")
        ],
        [[[]], [[summary()]], []],
        [[[]], [[summary()]], [dict(FILE, status="renamed")]],
        [[[]], [[summary()]], [dict(FILE, status="renamed", previous_filename="index.html")]],
        [[[]], [[summary()]], [dict(FILE, filename="scripts/agents/codex_approval.py")]],
        [[[]], [[summary()]], [FILE], [[]], [[]]],
        [[[]], [[summary()]], [FILE], [[]], [[summary()]], snapshot(headRefOid="new")],
    ],
)
def test_no_write(monkeypatch, tail):
    assert "POST" not in run(monkeypatch, snapshot(), *tail)


def test_graphql_error(monkeypatch):
    with pytest.raises(RuntimeError, match="Incomplete"):
        run(monkeypatch, {"errors": ["failed"]})


def test_scheduled_retry(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.delenv("PR_NUMBER", raising=False)
    pages = [
        [dict(number=1, draft=True), dict(number=2, draft=False)],
        [dict(number=3, draft=False)],
    ]
    monkeypatch.setattr(approval.merge, "gh", Mock(return_value=pages))
    approve = Mock()
    monkeypatch.setattr(approval, "approve", approve)
    approval.main()
    assert approve.call_args_list == [call(REPO, 2), call(REPO, 3)]


def test_trusted_approval_job():
    jobs = yaml.safe_load(Path(".github/workflows/agent-merge.yml").read_text())["jobs"]
    job = jobs["approve"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "write"}
    assert job["steps"][0] == jobs["select"]["steps"][0]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert "github.event.comment.user.id == 199175422" in job["if"]
    assert job["steps"][1]["run"] == "python3 -m scripts.agents.codex_approval"
