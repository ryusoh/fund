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
        labels=[],
        isCrossRepository=False,
        author={"login": "owner"},
        headRefName="agent/topic",
        baseRefName="main",
        baseRefOid="base",
        headRefOid="abc",
        body="<!-- agent-merge: nonvisual abc -->",
        changedFiles=1,
        mergeStateStatus="CLEAN",
        reviewDecision="",
        statusCheckRollup=[
            dict(__typename="CheckRun", name=name, conclusion="SUCCESS", status="COMPLETED")
            for name in merge.REQUIRED
        ],
    )


def history_page(sha="abc", count=1, cursor=None):
    authors = dict(totalCount=1, nodes=[dict(user=dict(login="owner"))])
    return dict(
        totalCount=count,
        pageInfo=dict(hasNextPage=cursor is not None, endCursor=cursor),
        nodes=[dict(commit=dict(oid=sha, authors=authors))],
    )


def threads(done=True, more=False, head="abc", state="SUCCESS", requests=0):
    results = dict(pageInfo={"hasNextPage": more}, nodes=[{"isResolved": done}])
    commits = {"nodes": [{"commit": {"statusCheckRollup": {"state": state}}}]}
    return {
        "data": {
            "repository": {
                "pullRequest": dict(
                    reviewRequests={"totalCount": requests},
                    headRefOid=head,
                    headRef=dict(target=dict(oid=head)),
                    history=history_page(head),
                    reviewThreads=results,
                    commits=commits,
                )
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
        dict(labels=[{"name": "Hold"}]),
        dict(labels=[{"name": "coverage-exempt"}]),
        dict(isDraft=True),
        dict(isCrossRepository=True),
        dict(author={"login": "other"}),
        dict(headRefName="main"),
        dict(headRefName=""),
        dict(baseRefOid=""),
        dict(baseRefName="other"),
        dict(headRefOid="new"),
        dict(body="no visual surface"),
        dict(mergeStateStatus="BLOCKED"),
        dict(reviewDecision="CHANGES_REQUESTED"),
        dict(statusCheckRollup=[]),
    ],
)
def test_not_ready(monkeypatch, change):
    api = Mock(return_value=candidate() | change)
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")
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
    assert not merge.attempt("owner/repo", 8, "base", "abc")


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
        [[[decision("APPROVED")]], threads(requests=1)],
        [[[decision("APPROVED")]], threads(False)],
        [[[decision("APPROVED")]], threads(state="PENDING")],
        [[[decision("APPROVED")]], threads(more=True)],
        [[[decision("APPROVED")]], threads(head="other")],
        [[[decision("APPROVED")]], threads(), candidate() | {"isDraft": True}],
    ],
)
def test_fail_closed(monkeypatch, tail):
    if tail[0][0]:
        end = [tail[2]] if len(tail) == 3 else [candidate(), tail[0], [[]], tail[1]]
        tail = [tail[0], {"permission": "write", "user": {"id": 1}}, *end]
    tail = [tail[0], [[]], *tail[1:]]
    api = Mock(side_effect=[candidate(), [{"filename": "docs/job.md"}], *tail])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")
    assert api.call_count == len(tail) + 2


@pytest.mark.parametrize("merged", [True, False])
@pytest.mark.parametrize("credited", [True, False])
def test_pinned_squash(monkeypatch, merged, credited):
    message = "Preserve the rationale.\n\nAgent-Authored: Codex\nCo-authored-by: Contributor <dev@example.invalid>"
    pr = candidate()
    pr["commits"] = [{"oid": "abc", "messageBody": message if credited else "ordinary body"}]
    api = Mock(
        side_effect=[
            pr,
            [{"filename": "tests/js/a.test.js"}],
            [[]],
            [[summary()]],
            pr,
            [[]],
            [[summary()]],
            threads(),
            {"object": {"sha": "base"}},
            dict(merged=merged, sha="result"),
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    if merged:
        merge.attempt("owner/repo", 8, "base", "abc")
    else:
        with pytest.raises(RuntimeError):
            merge.attempt("owner/repo", 8, "base", "abc")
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
    assert not merge.attempt("owner/repo", 8, "base", "abc")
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
    assert merge.reviewed([], "abc", 3, "owner/repo", [good])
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
            candidate(),
            [[]],
            [[summary(unresolved=True)]],
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")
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
    assert not merge.attempt("owner/repo", 8, "base", "abc")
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


def test_uncertain_write_stops_sweep(monkeypatch):
    api = Mock(
        side_effect=[
            candidate(),
            [{"filename": "docs/a.md"}],
            [[]],
            [[summary()]],
            candidate(),
            [[]],
            [[summary()]],
            threads(),
            {"object": {"sha": "base"}},
            subprocess.CalledProcessError(1, ["gh", "api"]),
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    with pytest.raises(subprocess.CalledProcessError):
        merge.attempt("owner/repo", 8, "base", "abc")
    assert api.call_args.args[3] == "repos/owner/repo/pulls/8/merge"


@pytest.mark.parametrize(
    "responses,reason",
    [
        ([candidate() | {"body": "private"}], "not enrolled"),
        ([candidate() | {"statusCheckRollup": []}], "checks"),
        ([candidate() | {"baseRefOid": ""}], "missing base"),
        ([candidate() | {"mergeStateStatus": "DIRTY"}], "merge status"),
        ([candidate(), [{"filename": "private"}]], "outside"),
        ([candidate(), []], "incomplete"),
        ([candidate(), [{"filename": "scripts/a.py"}], [[]], [[summary()]]], "R3"),
        ([candidate(), [{"filename": "docs/a.md"}], [[]], [[]]], "Codex or human"),
        ([candidate(), [{"filename": "docs/a.md"}], [[]], [[summary("old")]]], "Codex review"),
        (
            [
                candidate(),
                [{"filename": "docs/a.md"}],
                [[]],
                [[summary()]],
                candidate(),
                [[]],
                [[summary()]],
                threads(False),
            ],
            "threads",
        ),
    ],
)
def test_skip_reason_uses_only_decision_evidence(monkeypatch, capsys, responses, reason):
    api = Mock(side_effect=responses)
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")
    assert api.call_count == len(responses)
    assert all("PUT" not in call.args for call in api.call_args_list)
    log = capsys.readouterr().out
    assert "Skipped #8" in log and reason in log and "private" not in log


@pytest.mark.parametrize(
    "script",
    [
        "scripts/analysis/valuation.py",
        "scripts/agents/benchmarks.py",
        "scripts/agents/review_report.py",
    ],
)
@pytest.mark.parametrize("additions", [0, 5])
def test_high_risk_requires_added_regressions(monkeypatch, script, additions):
    pr = candidate() | {"changedFiles": 2}
    files = [
        {"filename": script},
        {"filename": "tests/python/test_behavior.py", "additions": additions},
    ]
    reviews = [[[]], [[summary()]]]
    api = Mock(
        side_effect=[
            pr,
            files,
            *reviews,
            pr,
            *reviews,
            threads(),
            {"object": {"sha": "base"}},
            {"merged": True, "sha": "x"},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert merge.attempt("owner/repo", 8, "base", "abc") == bool(additions)
    assert ("PUT" in api.call_args.args) == bool(additions)


def test_newly_enrolled_head_cannot_reuse_integration(monkeypatch):
    monkeypatch.setattr(merge, "check_candidate", Mock(return_value=candidate()))
    api = Mock()
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "previous")
    api.assert_not_called()


@pytest.mark.parametrize(
    "old",
    [
        "scripts/agents/auto_merge.py",
        "scripts/agents/isolated.py",
        "scripts/agents/review.py",
        "scripts/agents/merge_sweep.py",
        "scripts/agents/release.py",
        "scripts/agents/__init__.py",
        "scripts/agents/policy.py",
        "scripts/agents/task_harness.py",
        ".github/workflows/ci.yml",
        "worker/auth.js",
        "AGENTS.md",
        "scripts/figures/generate_deploy_figures.py",
        "scripts/figures/validate_frontend_figures.py",
        "scripts/frontend/prepare_historical_price_shards.py",
        "scripts/frontend/prepare_frontend_data.py",
        "docs/agents/parallel-work.md",
    ],
)
def test_protected_paths_block_even_renames(monkeypatch, old):
    api = Mock(side_effect=[candidate(), [{"filename": "docs/ok.md", "previous_filename": old}]])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")
    assert api.call_count == 2


def test_js_additions_do_not_substitute_for_financial_regression_tests(monkeypatch):
    files = [
        {"filename": "scripts/analysis/model.py"},
        {"filename": "tests/js/other.test.js", "additions": 10},
    ]
    api = Mock(side_effect=[candidate() | {"changedFiles": 2}, files, [[]], [[summary()]]])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")
    assert api.call_count == 4


@pytest.mark.parametrize("live", ["base", "moved"])
def test_pin_live_main_even_if_pr_records_older_base(monkeypatch, live):
    pr = candidate() | {"baseRefOid": "older"}
    reviews = [[[]], [[summary()]]]
    api = Mock(
        side_effect=[
            pr,
            [{"filename": "docs/topic.md"}],
            *reviews,
            pr,
            *reviews,
            threads(),
            {"object": {"sha": live}},
            {"merged": True, "sha": "result"},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert merge.attempt("owner/repo", 8, "base", "abc") == (live == "base")
    assert ("PUT" in api.call_args.args) == (live == "base")


def test_incomplete_rename_cannot_hide_protected_path(monkeypatch):
    api = Mock(side_effect=[candidate(), [{"filename": "docs/topic.md", "status": "renamed"}]])
    monkeypatch.setattr(merge, "gh", api)
    assert not merge.attempt("owner/repo", 8, "base", "abc")


@pytest.mark.parametrize(
    "extra, resolved, expected",
    [
        ([], True, True),
        ([], False, False),
        ([{"filename": "scripts/agents/cleanup.py"}], True, False),
        (
            [
                {"filename": "scripts/agents/cleanup.py"},
                {"filename": "tests/python/test_agent_cleanup.py", "additions": 1},
            ],
            True,
            True,
        ),
        ([{"filename": ".claude/commands/other.md"}], True, False),
        (
            [
                {
                    "filename": "docs/note.md",
                    "previous_filename": ".agents/rules/review.md",
                    "status": "renamed",
                }
            ],
            True,
            False,
        ),
    ],
)
def test_skill_review_through_merge(monkeypatch, extra, resolved, expected):
    files = [
        {"filename": ".agents/skills/branch-cleanup/SKILL.md"},
        {"filename": ".claude/commands/branch-cleanup.md"},
        *extra,
    ]
    pr = candidate() | {"changedFiles": len(files)}
    reviews = [[[]], [[summary()]]]
    api = Mock(
        side_effect=[
            pr,
            files,
            *reviews,
            pr,
            *reviews,
            threads(resolved),
            {"object": {"sha": "base"}},
            {"merged": True, "sha": "x"},
        ]
    )
    monkeypatch.setattr(merge, "gh", api)
    assert merge.attempt("owner/repo", 8, "base", "abc") is expected
    assert ("PUT" in api.call_args.args) is expected


@pytest.mark.parametrize("branch", ["fix/one", "research/two", "release", "feature/$(foo)"])
def test_eligible_branch_is_data(branch):
    pr = candidate() | {"headRefName": branch}
    assert merge.readiness_hold(pr, "owner", "base") is None


@pytest.mark.parametrize(
    "change",
    [
        {"headRefOid": "changed"},
        {"headRef": None},
        {"headRef": {"target": {"oid": "moved"}}},
        {"history": history_page("abc", 3)},
        {"history": history_page("abc", 2, "next")},
        {"history": history_page("first", 2)},
        {"history": history_page("wrong", 2)},
        {"history": history_page("abc", 2) | {"nodes": []}},
        {},
    ],
)
def test_owner_history_across_pages(monkeypatch, change):
    pages = [threads(), threads()]
    first, last = [p["data"]["repository"]["pullRequest"] for p in pages]
    first["history"] = history_page("first", 2, "next")
    last["history"] = history_page("abc", 2)
    last.update(change)
    api = Mock(side_effect=pages)
    monkeypatch.setattr(merge, "gh", api)
    assert merge.resolved("owner/repo", 8, "abc") is (not change)
    assert "cursor=next" in api.call_args.args


@pytest.mark.parametrize(
    "authors",
    [
        dict(totalCount=1, nodes=[]),
        dict(totalCount=1, nodes=[dict(user=dict(login="other"))]),
        dict(totalCount=1, nodes=[dict(user=None)]),
        dict(totalCount=2, nodes=[dict(user=dict(login="owner"))]),
    ],
)
def test_earlier_commit_must_be_solely_owner_authored(monkeypatch, authors):
    pages = [threads(), threads()]
    first, last = [p["data"]["repository"]["pullRequest"] for p in pages]
    first["history"] = history_page("first", 2, "next")
    first["history"]["nodes"][0]["commit"]["authors"] = authors
    last["history"] = history_page("abc", 2)
    monkeypatch.setattr(merge, "gh", Mock(side_effect=pages))
    assert not merge.resolved("owner/repo", 8, "abc")


def test_incomplete_graphql_response(monkeypatch):
    result = threads()
    monkeypatch.setattr(merge, "gh", Mock(return_value=result))
    result["errors"] = [{"message": "partial"}]
    assert not merge.resolved("owner/repo", 8, "abc")
    del result["errors"]
    result["data"]["repository"]["pullRequest"]["history"]["pageInfo"]["hasNextPage"] = True
    assert not merge.resolved("owner/repo", 8, "abc")


def test_settlement_needs_own_enrollment_and_review(monkeypatch):
    files = [
        {"filename": p, "additions": 1}
        for p in (
            "valuation/assumptions/ABC.json",
            "data/analysis/ABC.json",
            "tests/python/test_prediction_settlements.py",
        )
    ]
    pr = candidate() | {"changedFiles": 3}
    monkeypatch.setattr(merge, "outcome_eligible", lambda *_: True)

    def check(summary, editor="owner", extra=""):
        info = threads()
        info["data"]["repository"]["pullRequest"].update(
            body=pr["body"] + extra, editor={"login": editor}
        )
        monkeypatch.setattr(merge, "codex_review", lambda *_: summary)
        monkeypatch.setattr(
            merge,
            "gh",
            Mock(
                side_effect=[
                    pr,
                    files,
                    [[]],
                    [[]],
                    pr,
                    [[]],
                    [[]],
                    info,
                    {"object": {"sha": "base"}},
                ]
            ),
        )
        return merge.check_candidate("owner/repo", 8, "base")

    assert isinstance(check(True), str)
    pr["body"] += "\n<!-- prediction-outcome: evidence-independently-verified abc -->"
    assert isinstance(check(None), str)
    assert isinstance(check(True, editor="collaborator"), str)
    assert isinstance(check(True, extra="changed"), str)
    assert check(True) == pr


@pytest.mark.parametrize("conclusion", ["SKIPPED", "NEUTRAL"])
def test_only_named_artifacts_are_advisory(conclusion):
    checks = candidate()["statusCheckRollup"]
    extra = dict(checks[0], name="reconcile", workflowName="PR artifacts", conclusion=conclusion)
    assert merge.checks_green(checks + [extra])
    assert not merge.checks_green(checks[:-1] + [extra])
    for change in (
        dict(workflowName="new"),
        dict(name="audit"),
        dict(conclusion="FAILURE"),
        dict(status="IN_PROGRESS"),
        dict(__typename="unknown"),
    ):
        assert not merge.checks_green(checks + [extra | change])


def test_progress_requires_independent_evidence_and_verified_editor(monkeypatch):
    row = candidate()
    files = [dict(filename=merge.MONITOR)]

    def verify(proof, comments, editor="owner"):
        info = threads()
        info["data"]["repository"]["pullRequest"].update(
            body=row["body"], editor=dict(login=editor)
        )
        monkeypatch.setattr(merge, "progress_only", lambda *_: proof)
        api = Mock(
            side_effect=[
                row,
                files,
                [[]],
                [comments],
                row,
                [[]],
                [comments],
                info,
                {"object": {"sha": "base"}},
            ]
        )
        monkeypatch.setattr(merge, "gh", api)
        return merge.check_candidate("owner/repo", 8, "base")

    assert verify(True, [summary()]) == "unverified monitor progress"
    row["body"] += "\n<!-- monitor-progress: evidence-independently-verified abc -->"
    assert verify(False, [summary()]) == "unverified monitor progress"
    assert "Codex" in verify(True, [])
    assert "owner history" in verify(True, [summary()], "other")
    assert verify(True, [summary()]) == row


def test_evidence_requires_owner_tied_clearance_and_codex(monkeypatch):
    pr = candidate() | dict(
        author={"login": "ryusoh"}, commits=[dict(oid="abc", messageBody="")], changedFiles=2
    )
    files = [
        dict(filename=f, additions=1)
        for f in ("valuation/evidence/ABC.jsonl", "tests/python/test_research_monitor.py")
    ]

    def check(valid=True, clean=True, editor="ryusoh"):
        info = threads()
        row = info["data"]["repository"]["pullRequest"]
        row.update(body=pr["body"], editor={"login": editor})
        row["history"]["nodes"][0]["commit"]["authors"]["nodes"][0]["user"]["login"] = "ryusoh"
        monkeypatch.setattr(merge.financial_review, "eligible", lambda *_: valid)
        monkeypatch.setattr(merge, "codex_review", lambda *_: clean)
        monkeypatch.setattr(
            merge,
            "gh",
            Mock(
                side_effect=[
                    pr,
                    files,
                    [[]],
                    [[]],
                    pr,
                    [[]],
                    [[]],
                    info,
                    {"object": {"sha": "base"}},
                ]
            ),
        )
        return merge.check_candidate("ryusoh/fund", 8, "base")

    assert isinstance(check(), str)
    pr["body"] += "\n<!-- financial-evidence: verified ... -->"
    assert isinstance(check(), str)
    pr["commits"][0]["messageBody"] = "Agent-Authored: Codex"
    assert isinstance(check(valid=False), str)
    assert isinstance(check(clean=None), str)
    assert isinstance(check(editor="other"), str)
    assert check() == pr
