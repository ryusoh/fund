"""Exercise merge eligibility without sending a live merge request."""

import json
import subprocess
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
    tail = [tail[0], [[]], *tail[1:]]
    api = Mock(side_effect=[candidate(), [{"filename": "scripts/job.py"}], *tail])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_count == len(tail) + 2


@pytest.mark.parametrize("merged", [True, False])
@pytest.mark.parametrize("credited", [True, False])
def test_pinned_squash(monkeypatch, merged, credited):
    message = "Preserve the rationale.\n\nAgent-Authored: Codex\nCo-authored-by: Contributor <dev@example.invalid>"
    pr = candidate()
    pr["commits"] = [{"oid": "abc", "messageBody": message if credited else "ordinary body"}]
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_SHA", "base")
    pulls = [candidate() | {"number": 8}, candidate() | {"number": 9}]
    api = Mock(
        side_effect=[
            pulls,
            pr,
            [{"filename": "tests/js/a.test.js"}],
            [[]],
            [[summary()]],
            threads(),
            pr,
            [[]],
            [[summary()]],
            {"object": {"sha": "base"}},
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
        *(("-f", f"commit_message={message}") if credited else ()),
    )
    assert "commits" in merge.FIELDS.split(",")


@pytest.mark.parametrize("permission,uid", [("read", 1), ("none", 1), ("admin", 2)])
def test_untrusted_approval_cannot_merge_sensitive_pr(monkeypatch, permission, uid):
    api = Mock(
        side_effect=[
            candidate(),
            [{"filename": "scripts/analysis/model.py"}],
            [[decision("APPROVED")]],
            [[]],
            {"permission": permission, "user": {"id": uid}},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_args.args == ("api", "repos/owner/repo/collaborators/reviewer1/permission")


def test_missing_audit_cannot_pass():
    checks = [row for row in candidate()["statusCheckRollup"] if row["name"] != "audit"]
    assert not merge.checks_green(checks)


def summary(head="abc", status="completed", unresolved=False):
    payload = {
        "code_review": {"commit_sha": head, "status": status, "has_unresolved_findings": unresolved}
    }
    return {
        "user": {"id": 199175422, "type": "Bot", "login": "chatgpt-codex-connector[bot]"},
        "body": '<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 '
        + json.dumps(payload)
        + ' -->',
    }


def test_empty_review_set_cannot_approve_low_risk():
    assert not merge.reviewed([], "abc", 1, "owner/repo")


@pytest.mark.parametrize(
    "comments",
    [
        [summary(head="prior")],
        [summary(status="running")],
        [summary(unresolved=True)],
        [summary(unresolved=None)],
        [summary() | {"body": "<!-- codex-review-state:v1 {} -->"}],
        [summary() | {"body": "<!-- codex-review-state:v1 broken -->"}],
        [summary(), summary(status="pending")],
    ],
)
def test_incomplete_codex_evidence_overrides_old_pass(monkeypatch, comments):
    monkeypatch.setattr(merge, "authorized", lambda *_: True)
    assert not merge.reviewed([decision("APPROVED")], "abc", 1, "owner/repo", comments)


def test_trusted_summary_and_human_fallback(monkeypatch):
    monkeypatch.setattr(merge, "authorized", lambda *_: True)
    good = summary()
    assert merge.reviewed([], "abc", 1, "owner/repo", [good])
    assert not merge.reviewed([], "abc", 3, "owner/repo", [good])
    assert merge.reviewed([decision("APPROVED")], "abc", 3, "owner/repo", [good])
    assert merge.reviewed([decision("APPROVED")], "abc", 1, "owner/repo", [])
    assert not merge.reviewed([decision("CHANGES_REQUESTED")], "abc", 1, "owner/repo", [good])
    for key, value in [("id", 1), ("type", "User"), ("login", "other[bot]")]:
        wrong = good | {"user": good["user"] | {key: value}}
        assert not merge.reviewed([], "abc", 1, "owner/repo", [wrong])


def test_changed_summary_before_merge(monkeypatch, capsys):
    api = Mock(
        side_effect=[
            candidate(),
            [{"filename": "tests/js/a.test.js"}],
            [[]],
            [[summary()]],
            threads(),
            candidate(),
            [[]],
            [[summary(unresolved=True)]],
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert "reviews or comments changed" in capsys.readouterr().out
    assert api.call_args.args[-1] == "repos/owner/repo/issues/8/comments?per_page=100"


def test_refuse_self_approval_and_invalid_state():
    assert not merge.authorized("Reviewer1/repo", decision("APPROVED")["user"])
    for payload in ("invalid", "{}", "null"):
        comment = summary()
        comment["body"] = comment["body"].split(":v1 ")[0] + ":v1 " + payload + " -->"
        assert merge.codex_review([comment], "abc") is False


def test_later_page_can_block_merge(monkeypatch):
    reviews = [[decision("APPROVED")]]
    comments = [[{"user": None, "body": "unrelated"}], [summary(unresolved=True)]]
    api = Mock(side_effect=[candidate(), [{"filename": "scripts/job.py"}], reviews, comments])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_args.args == (
        "api",
        "--paginate",
        "--slurp",
        "repos/owner/repo/issues/8/comments?per_page=100",
    )


@pytest.mark.parametrize(
    "status,open_findings,expected",
    [
        ("completed", None, True),
        ("running", None, False),
        ("completed", True, False),
        ("completed", False, True),
    ],
)
def test_reported_security_review(status, open_findings, expected):
    comment = summary()
    security = dict(
        commit_sha="abc",
        status=status,
        has_any_findings=None,
        has_unresolved_findings=open_findings,
    )
    comment["body"] = comment["body"].replace(
        '{"code_review"', '{"security_review":' + json.dumps(security) + ',"code_review"'
    )
    assert merge.codex_review([comment], "abc") is expected


@pytest.mark.parametrize(
    "commits",
    [
        [],
        [{"oid": "abc", "messageBody": ""}],
        [{"oid": "old", "messageBody": "Agent-Authored: Codex"}],
        [
            {"oid": "other", "messageBody": "unrelated"},
            {"oid": "abc", "messageBody": "Agent-Authored: Codex"},
        ],
        [{"oid": "abc", "messageBody": "Agent-Authored: Codex\n\nHere is an example."}],
        [{"oid": "abc", "messageBody": "An Agent-Authored: example"}],
    ],
)
def test_no_squash_override_for_unrelated_messages(commits):
    from scripts.agents.release import attributed_body

    assert not attributed_body(candidate() | {"commits": commits})


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(1, ["gh", "pr", "view"]),
        json.JSONDecodeError("invalid", "private response", 0),
    ],
)
def test_failed_read_skips_only_that_candidate(monkeypatch, capsys, failure):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_SHA", "base")
    pulls = [candidate() | {"number": n} for n in (8, 9, 10)]
    first = [candidate(), [{"filename": "docs/a.md"}], [[]], [[summary()]], threads()]
    api = Mock(
        side_effect=[
            pulls,
            *first,
            failure,
            *first,
            candidate(),
            [[]],
            [[summary()]],
            {"object": {"sha": "base"}},
            dict(merged=True, sha="result"),
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    merge.main()
    writes = [call.args for call in api.call_args_list if "PUT" in call.args]
    assert len(writes) == 1 and writes[0][3] == "repos/owner/repo/pulls/9/merge"
    log = capsys.readouterr().out
    assert "Skipped #8" in log and "Merged #9" in log and "private response" not in log


def test_uncertain_write_stops_sweep(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_SHA", "base")
    pulls = [candidate() | {"number": n} for n in (8, 9)]
    api = Mock(
        side_effect=[
            pulls,
            candidate(),
            [{"filename": "docs/a.md"}],
            [[]],
            [[summary()]],
            threads(),
            candidate(),
            [[]],
            [[summary()]],
            {"object": {"sha": "base"}},
            subprocess.CalledProcessError(1, ["gh", "api"]),
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    with pytest.raises(subprocess.CalledProcessError):
        merge.main()
    assert api.call_args.args[3] == "repos/owner/repo/pulls/8/merge"


@pytest.mark.parametrize(
    "responses,reason",
    [
        ([candidate() | {"body": "private"}], "not enrolled"),
        ([candidate() | {"statusCheckRollup": []}], "checks"),
        ([candidate() | {"reviewRequests": [{}]}], "review requested"),
        ([candidate() | {"baseRefOid": "old"}], "base changed"),
        ([candidate() | {"mergeStateStatus": "DIRTY"}], "merge status"),
        ([candidate(), [{"filename": "private"}]], "outside"),
        ([candidate(), []], "incomplete"),
        ([candidate(), [{"filename": "scripts/a.py"}], [[]], [[summary()]]], "R3"),
        ([candidate(), [{"filename": "docs/a.md"}], [[]], [[]]], "Codex or human"),
        ([candidate(), [{"filename": "docs/a.md"}], [[]], [[summary("old")]]], "Codex review"),
        (
            [candidate(), [{"filename": "docs/a.md"}], [[]], [[summary()]], threads(False)],
            "threads",
        ),
    ],
)
def test_skip_reason_uses_only_decision_evidence(monkeypatch, capsys, responses, reason):
    api = Mock(side_effect=responses)
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base")
    assert api.call_count == len(responses)
    assert all("PUT" not in call.args for call in api.call_args_list)
    log = capsys.readouterr().out
    assert "Skipped #8" in log and reason in log and "private" not in log


def test_human_hold_leaves_next_reviewed_pr_eligible(monkeypatch, capsys):
    from scripts.agents import merge_sweep

    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setattr(merge_sweep.subprocess, "check_output", Mock(return_value="base"))
    monkeypatch.setattr(merge_sweep, "next_base", Mock(return_value=None))
    pulls = [candidate() | {"number": n} for n in (8, 9)]
    api = Mock(
        side_effect=[
            pulls,
            candidate(),
            [{"filename": "scripts/job.py"}],
            [[]],
            [[summary()]],
            candidate(),
            [{"filename": "docs/example.md"}],
            [[]],
            [[summary()]],
            threads(),
            candidate(),
            [[]],
            [[summary()]],
            {"object": {"sha": "base"}},
            dict(merged=True, sha="result"),
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    merge_sweep.main()
    assert [c.args[3] for c in api.call_args_list if "PUT" in c.args] == [
        "repos/owner/repo/pulls/9/merge"
    ]
    assert capsys.readouterr().out.splitlines() == [
        "Skipped #8 — R3 requires independent human approval on the current commit",
        "Merged #9 at result",
    ]


OLD = "1" * 40
TIP = "2" * 40


def advance():
    return {
        "status": "ahead",
        "base_commit": {"sha": OLD},
        "merge_base_commit": {"sha": OLD},
        "commits": [{"sha": TIP}],
        "files": [{"filename": "docs/other.md"}],
    }


def test_disjoint_main_advance_keeps_reviewed_head(monkeypatch):
    pr = candidate() | {"baseRefOid": OLD}
    api = Mock(
        side_effect=[
            pr,
            [{"filename": "docs/topic.md"}],
            advance(),
            [[]],
            [[summary()]],
            threads(),
            pr,
            [[]],
            [[summary()]],
            {"object": {"sha": TIP}},
            {"merged": True, "sha": "done"},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert merge.attempt("owner/repo", 8, TIP)
    assert api.call_args_list[2].args == ("api", f"repos/owner/repo/compare/{OLD}...{TIP}")
    assert api.call_args_list[-2].args == ("api", "repos/owner/repo/git/ref/heads/main")
    assert "PUT" in api.call_args.args and "sha=abc" in api.call_args.args


@pytest.mark.parametrize(
    "change",
    [
        {"status": "diverged"},
        {"base_commit": {"sha": "other"}},
        {"merge_base_commit": {"sha": "other"}},
        {"commits": []},
        {"commits": [{"sha": "other"}]},
        {"files": None},
        {"files": []},
        {"files": [{}]},
        {"files": [{"filename": "docs/other.md", "status": "renamed"}]},
        {"files": [{"filename": "docs/x.md"}] * 300},
        {"files": [{"filename": "docs/topic.md"}]},
        {"files": [{"filename": "docs/b.md", "previous_filename": "docs/topic.md"}]},
        {"files": [{"filename": "docs/old.md"}]},
    ],
)
def test_unverified_or_overlapping_base_holds(monkeypatch, change):
    files = [{"filename": "docs/topic.md", "previous_filename": "docs/old.md"}]
    api = Mock(side_effect=[candidate() | {"baseRefOid": OLD}, files, advance() | change])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, TIP)
    assert api.call_count == 3 and "PUT" not in api.call_args.args


@pytest.mark.parametrize("prior", [TIP, OLD])
def test_live_base_change_during_verification_blocks_merge(monkeypatch, prior):
    pr = candidate() | {"baseRefOid": prior}
    api = Mock(
        side_effect=[
            pr,
            [{"filename": "docs/topic.md"}],
            *([advance()] if prior != TIP else []),
            [[]],
            [[summary()]],
            threads(),
            pr,
            [[]],
            [[summary()]],
            {"object": {"sha": "moved"}},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, TIP)
    assert all("PUT" not in c.args for c in api.call_args_list)
    assert api.call_args.args[-1].endswith("/git/ref/heads/main")


def test_disjoint_main_advance_still_requires_human_approval(monkeypatch, capsys):
    api = Mock(
        side_effect=[
            candidate() | {"baseRefOid": OLD},
            [{"filename": "scripts/job.py"}],
            advance(),
            [[]],
            [[summary()]],
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, TIP)
    assert "R3 requires independent human approval" in capsys.readouterr().out
