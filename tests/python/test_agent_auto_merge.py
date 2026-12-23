"""Exercise merge eligibility without sending a live merge request."""

from unittest.mock import Mock

import pytest

from scripts.agents import auto_merge as merge


def candidate():
    return dict(
        state="OPEN",
        isDraft=False,
        isCrossRepository=False,
        author={"login": "owner"},
        headRefName="agent/topic",
        baseRefName="main",
        baseRefOid="base",
        headRefOid="abc",
        body="<!-- agent-merge: nonvisual abc -->",
        changedFiles=1,
        mergeStateStatus="CLEAN",
        reviewRequests=[],
        reviewDecision="",
        statusCheckRollup=[
            dict(__typename="CheckRun", name=name, conclusion="SUCCESS", status="COMPLETED")
            for name in merge.REQUIRED
        ],
    )


def threads(done=True, more=False, head="abc", state="SUCCESS"):
    results = dict(pageInfo={"hasNextPage": more}, nodes=[{"isResolved": done}])
    commits = {"nodes": [{"commit": {"statusCheckRollup": {"state": state}}}]}
    return {
        "data": {
            "repository": {
                "pullRequest": dict(headRefOid=head, reviewThreads=results, commits=commits)
            }
        }
    }


def decision(state, head="abc", user=1):
    return dict(
        state=state, commit_id=head, user=dict(id=user, type="User", login=f"reviewer{user}")
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(state="CLOSED"),
        dict(isDraft=True),
        dict(isCrossRepository=True),
        dict(author={"login": "other"}),
        dict(headRefName="main"),
        dict(baseRefOid="old"),
        dict(baseRefName="other"),
        dict(headRefOid="new"),
        dict(body="no visual surface"),
        dict(mergeStateStatus="BLOCKED"),
        dict(reviewRequests=[{}]),
        dict(reviewDecision="CHANGES_REQUESTED"),
        dict(statusCheckRollup=[]),
    ],
)
def test_not_ready(monkeypatch, change):
    api = Mock(return_value=candidate() | change)
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_count == 1


def test_every_check_must_pass():
    checks = candidate()["statusCheckRollup"]
    context = dict(__typename="StatusContext", state="SUCCESS")
    assert merge.checks_green([*checks, context])
    assert not merge.checks_green([*checks, context | {"state": "PENDING"}])
    assert not merge.checks_green(checks[:-1])
    assert not merge.checks_green(checks * 20)
    checks[0]["conclusion"] = "FAILURE"
    assert not merge.checks_green(checks)


@pytest.mark.parametrize(
    "files",
    [
        [],
        [{"filename": "docs/new.md", "previous_filename": "js/index.js"}],
        [{"filename": "css/index.css"}],
        [{"filename": "data/a.json"}],
        [{"filename": "docs/1.md"}, {"filename": "docs/2.md"}],
    ],
)
def test_incomplete_or_visual(monkeypatch, files):
    monkeypatch.setattr(merge, "gh", Mock(side_effect=[candidate(), files]))
    assert not merge.attempt("owner/repo", 8, "base")


@pytest.mark.parametrize("permission", ["write", "maintain", "admin"])
def test_reviews(monkeypatch, permission):
    api = Mock(return_value={"permission": permission, "user": {"id": 1}})
    monkeypatch.setattr(merge, "gh", api)
    approval = decision("APPROVED")
    request = decision("CHANGES_REQUESTED")
    assert not merge.reviewed([request, decision("APPROVED", user=2)], "abc", 1, "owner/repo")
    assert not merge.reviewed([decision("PENDING")], "abc", 1, "owner/repo")
    assert not merge.reviewed([approval], "new", 3, "owner/repo")
    assert not merge.reviewed([approval, decision("DISMISSED")], "abc", 3, "owner/repo")
    assert not merge.authorized("owner/repo", {"type": "Bot"})
    api.assert_not_called()
    assert merge.reviewed([request, approval], "abc", 3, "owner/repo")


@pytest.mark.parametrize(
    "tail",
    [
        [[[]]],
        [[[decision("APPROVED")]], threads(False)],
        [[[decision("APPROVED")]], threads(state="PENDING")],
        [[[decision("APPROVED")]], threads(more=True)],
        [[[decision("APPROVED")]], threads(head="other")],
        [[[decision("APPROVED")]], threads(), candidate() | {"isDraft": True}],
    ],
)
def test_fail_closed(monkeypatch, tail):
    if tail[0][0]:
        tail = [tail[0], {"permission": "write", "user": {"id": 1}}, *tail[1:]]
    api = Mock(side_effect=[candidate(), [{"filename": "scripts/job.py"}], *tail])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_count == len(tail) + 2


@pytest.mark.parametrize("merged", [True, False])
def test_pinned_squash(monkeypatch, merged):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_SHA", "base")
    pulls = [candidate() | {"number": 8}, candidate() | {"number": 9}]
    api = Mock(
        side_effect=[
            pulls,
            candidate(),
            [{"filename": "tests/js/a.test.js"}],
            [[]],
            threads(),
            candidate(),
            dict(merged=merged, sha="result"),
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    if merged:
        merge.main()
    else:
        with pytest.raises(RuntimeError):
            merge.main()
    assert api.call_args.args == (
        "api",
        "--method",
        "PUT",
        "repos/owner/repo/pulls/8/merge",
        "-f",
        "merge_method=squash",
        "-f",
        "sha=abc",
    )


@pytest.mark.parametrize("permission,uid", [("read", 1), ("none", 1), ("admin", 2)])
def test_untrusted_approval_cannot_merge_sensitive_pr(monkeypatch, permission, uid):
    api = Mock(
        side_effect=[
            candidate(),
            [{"filename": "scripts/analysis/model.py"}],
            [[decision("APPROVED")]],
            {"permission": permission, "user": {"id": uid}},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_args.args == ("api", "repos/owner/repo/collaborators/reviewer1/permission")
