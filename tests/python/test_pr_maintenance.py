"""Maintenance must surface drafts, stale reviews and partial failures without writes."""

import json
import subprocess
from unittest.mock import Mock

import pytest

from scripts.agents import pr_maintenance as queue


def pull(**changes):
    commit = dict(
        oid="one",
        messageBody="Agent-Authored: Codex",
        authors=dict(totalCount=1, nodes=[dict(user=dict(login="ryusoh"))]),
        statusCheckRollup=dict(state="SUCCESS"),
    )
    pr = dict(
        number=1,
        headRefOid="one",
        headRef=dict(target=dict(oid="one")),
        headRefName="research/example",
        author=dict(login="ryusoh"),
        baseRefName="main",
        baseRef=dict(target=dict(oid="main-tip")),
        isCrossRepository=False,
        isDraft=True,
        commits=dict(totalCount=1, nodes=[dict(commit=commit)]),
        reviewDecision=None,
        reviewRequests=dict(totalCount=0),
        reviewThreads=dict(totalCount=1, nodes=[dict(id="open", isResolved=False)]),
        mergeable="CONFLICTING",
    )
    return dict(pr, **changes)


def page(pr):
    return json.dumps(dict(data=dict(repository=dict(pullRequests=dict(nodes=[pr]))))).encode()


def test_all_pages_and_partial_failure(monkeypatch, capsys):
    api = Mock(
        side_effect=[
            page(pull(number=2)) + b"\n" + page(pull()),
            subprocess.TimeoutExpired("gh", 90),
            b"",
        ]
    )
    monkeypatch.setattr(subprocess, "check_output", api)
    assert queue.main([]) == 1
    error, row = map(json.loads, capsys.readouterr().out.splitlines())
    assert error["number"] == 2 and "error" in error
    assert row["repair_candidate"] and row["draft"]
    assert row["mergeable"] == "CONFLICTING" and row["unresolved"] == ["open"]
    assert row["codex_current_and_clear"] is None
    assert row["head"] == "one" and row["base"] == "main-tip"
    assert all("--paginate" in c.args[0] for c in api.call_args_list)


@pytest.mark.parametrize(
    "change",
    [
        dict(author=None),
        dict(isCrossRepository=True),
        dict(baseRefName="release"),
        dict(headRefName="main"),
        dict(headRefName=""),
        dict(headRef=None),
        dict(headRef=dict(target=dict(oid="moved"))),
        dict(headRefOid="replaced"),
        dict(author=dict(login="someone-else")),
    ],
)
def test_ineligible_still_visible(monkeypatch, change):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    row = queue.inspect(pull(**change))
    assert not row["repair_candidate"] and row["unresolved"] == ["open"]


@pytest.mark.parametrize("second", ["new", "duplicate", "changed"])
def test_review_pagination(monkeypatch, second):
    def connection(head, thread, resolved):
        return dict(
            pullRequest=dict(
                headRefOid=head,
                reviewThreads=dict(nodes=[dict(id=thread, isResolved=resolved)]),
            )
        )

    pages = [
        connection("one", "old", True),
        connection(
            "two" if second == "changed" else "one",
            "old" if second == "duplicate" else "new",
            False,
        ),
    ]
    monkeypatch.setattr(queue, "pages", Mock(return_value=pages))
    pr = pull(reviewThreads=dict(totalCount=2, nodes=[]))
    if second == "new":
        assert queue.threads(pr) == ["new"]
    else:
        with pytest.raises(ValueError):
            queue.threads(pr)


def test_route_research_draft(monkeypatch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    files = dict(totalCount=1, nodes=[dict(path="valuation/evidence/ABC.jsonl")])
    assert queue.inspect(pull(files=files))["research_handoff"]
    assert not queue.inspect(pull(files=files, isDraft=False))["research_handoff"]
    assert not queue.inspect(pull(files=files, author=None))["research_handoff"]
    files["nodes"][0]["path"] = "tests/test.py"
    assert not queue.inspect(pull(files=files))["research_handoff"]
    files["totalCount"] = 101
    assert queue.inspect(pull(files=files))["research_handoff"] is None


def test_partial_graphql_response(monkeypatch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[dict(errors=["rate limited"])]))
    with pytest.raises(ValueError):
        queue.main([])


@pytest.mark.parametrize("branch", ["research/example", "personal/demo", "fix", "analysis/eps"])
def test_owner_commit_without_trailer(monkeypatch, branch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    pr = pull(headRefName=branch)
    assert queue.inspect(pr)["repair_mode"] == "amend"
    pr["commits"]["nodes"][0]["commit"]["messageBody"] = ""
    result = queue.inspect(pr)
    assert result["repair_candidate"] and result["repair_mode"] == "append"


def history_page(oid, login="ryusoh", head="two"):
    authors = dict(totalCount=1, nodes=[dict(user=dict(login=login))])
    return dict(
        pullRequest=dict(
            headRefOid=head,
            commits=dict(totalCount=2, nodes=[dict(commit=dict(oid=oid, authors=authors))]),
        )
    )


def followup():
    pr = pull(
        number=984,
        headRefName="feat/dated-event-dashboard",
        headRefOid="two",
        headRef=dict(target=dict(oid="two")),
    )
    pr["commits"]["totalCount"] = 2
    pr["commits"]["nodes"][0]["commit"].update(oid="two", messageBody="")
    return pr


def test_owner_followup_without_trailer(monkeypatch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    pages = Mock(return_value=[history_page("one"), history_page("two")])
    monkeypatch.setattr(queue, "pages", pages)
    result = queue.inspect(followup())
    assert result["repair_candidate"] and result["repair_mode"] == "append"
    assert pages.call_args.args[-1] == "number=984"


@pytest.mark.parametrize("login", [None, "other", "dependabot[bot]"])
def test_mixed_history_is_monitor_only(monkeypatch, login):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    pages = [history_page("one", login), history_page("two")]
    monkeypatch.setattr(queue, "pages", Mock(return_value=pages))
    result = queue.inspect(followup())
    assert not result["repair_candidate"] and result["repair_mode"] is None


@pytest.mark.parametrize(
    "last",
    [[], [history_page("one")], [history_page("two", head="changed")], [history_page("other")]],
)
def test_incomplete_or_changed_history(monkeypatch, last):
    monkeypatch.setattr(queue, "pages", Mock(return_value=[history_page("one"), *last]))
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    with pytest.raises(ValueError):
        queue.inspect(followup())


def test_unlinked_or_multiple_authors(monkeypatch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    pr = pull()
    authors = pr["commits"]["nodes"][0]["commit"]["authors"]
    authors["totalCount"] = 2
    assert not queue.inspect(pr)["repair_candidate"]
    authors.update(totalCount=1, nodes=[dict(user=None)])
    assert not queue.inspect(pr)["repair_candidate"]


@pytest.mark.parametrize("resolved", [False, True])
@pytest.mark.parametrize(("fork", "mode"), [(False, "amend"), (True, None)])
def test_check_threads_is_independent_of_clean_review(monkeypatch, capsys, resolved, fork, mode):
    pr = pull(
        headRefName="analysis/example", isCrossRepository=fork, isDraft=False, mergeable="MERGEABLE"
    )
    pr["reviewThreads"]["nodes"][0]["isResolved"] = resolved
    review = dict(commit_sha="one", status="completed", has_unresolved_findings=False)
    summary = dict(
        user=dict(id=199175422, type="Bot", login="chatgpt-codex-connector[bot]"),
        body="<!-- codex-pull-request-review-summary -->\n<!-- codex-review-state:v1 "
        + json.dumps(dict(code_review=review))
        + " -->",
    )
    api = Mock(side_effect=[page(pr), json.dumps(summary).encode()])
    monkeypatch.setattr(subprocess, "check_output", api)
    result = queue.main(["--check-threads", "1", "one"])
    row = json.loads(capsys.readouterr().out)
    assert row["checks"] == "SUCCESS" and row["codex_current_and_clear"] is True
    assert row["repair_mode"] == mode
    assert row["unresolved"] == ([] if resolved else ["open"])
    assert result == (0 if resolved else 1)


@pytest.mark.parametrize("number,head", [(2, "one"), (1, "other")])
def test_check_threads_requires_matching_open_pr(monkeypatch, capsys, number, head):
    pr = pull(reviewThreads=dict(totalCount=0, nodes=[]))
    api = Mock(return_value=page(pr))
    monkeypatch.setattr(subprocess, "check_output", api)
    assert queue.main(["--check-threads", str(number), head]) != 0
    assert "error" in json.loads(capsys.readouterr().out)
    assert api.call_count == 1


def test_inventory_still_lists_open_threads_without_failing(monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "check_output", Mock(side_effect=[page(pull()), b""]))
    assert queue.main([]) == 0
    assert json.loads(capsys.readouterr().out)["unresolved"] == ["open"]


def test_check_threads_fails_on_incomplete_snapshot(monkeypatch, capsys):
    api = Mock(side_effect=[page(pull()), subprocess.TimeoutExpired("gh", 90)])
    monkeypatch.setattr(subprocess, "check_output", api)
    assert queue.main(["--check-threads", "1", "one"]) != 0
    assert "error" in json.loads(capsys.readouterr().out)


def test_check_threads_reads_later_pages_and_skips_unrelated_prs(monkeypatch, capsys):
    pr = pull(number=2, reviewThreads=dict(totalCount=2, nodes=[]))
    pages = Mock(
        side_effect=[
            [dict(pullRequests=dict(nodes=[pull()])), dict(pullRequests=dict(nodes=[pr]))],
            [
                dict(
                    pullRequest=dict(
                        headRefOid="one", reviewThreads=dict(nodes=[dict(id=tid, isResolved=done)])
                    )
                )
                for tid, done in (("first", True), ("second", False))
            ],
        ]
    )
    monkeypatch.setattr(queue, "pages", pages)
    comments = Mock(return_value=[])
    monkeypatch.setattr(queue, "fetch", comments)
    assert queue.main(["--check-threads", "2", "one"]) == 1
    assert json.loads(capsys.readouterr().out)["unresolved"] == ["second"]
    comments.assert_called_once_with("repos/ryusoh/fund/issues/2/comments?per_page=100")


def test_check_threads_rejects_checks_from_another_commit(monkeypatch, capsys):
    pr = pull(headRefOid="other", reviewThreads=dict(totalCount=0, nodes=[]))
    api = Mock(side_effect=[page(pr), b""])
    monkeypatch.setattr(subprocess, "check_output", api)
    assert queue.main(["--check-threads", "1", "other"]) != 0
    row = json.loads(capsys.readouterr().out)
    assert "error" in row and "checks" not in row


def test_only_explicit_current_verified_draft_can_be_recovered(monkeypatch):
    head = "b" * 40
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    pr = pull(
        headRefOid=head,
        headRef={"target": {"oid": head}},
        body=f"<!-- agent-ready: verified {head} -->",
        labels={"pageInfo": {"hasNextPage": False}, "nodes": []},
        timelineItems={"totalCount": 0},
        reviewThreads={"totalCount": 0, "nodes": []},
        mergeable="MERGEABLE",
    )
    pr["commits"]["nodes"][0]["commit"]["oid"] = head
    row = queue.inspect(pr)
    assert row["ready_candidate"]
    for changes in [
        dict(body=""),
        dict(body=pr["body"].replace(head, "a" * 40)),
        dict(body=pr["body"] + "\n" + pr["body"]),
        dict(editor={"login": "another"}),
        dict(timelineItems={"totalCount": 1}),
        dict(labels=dict(pr["labels"], nodes=[dict(name="hold")])),
        dict(labels=dict(pr["labels"], pageInfo={"hasNextPage": True})),
    ]:
        assert not queue.completed_draft(pr | changes, row)
    for changes in [
        dict(draft=False),
        dict(repair_mode="append"),
        dict(repair_mode=None),
        dict(checks="PENDING"),
        dict(checks="FAILURE"),
        dict(mergeable="CONFLICTING"),
        dict(decision="CHANGES_REQUESTED"),
        dict(requested=1),
        dict(unresolved=["x"]),
        dict(codex_current_and_clear=False),
    ]:
        assert not queue.completed_draft(pr, row | changes)
