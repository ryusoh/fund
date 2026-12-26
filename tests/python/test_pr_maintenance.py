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
    assert queue.main() == 1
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
        dict(headRefName="personal/demo"),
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


def test_partial_graphql_response(monkeypatch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[dict(errors=["rate limited"])]))
    with pytest.raises(ValueError):
        queue.main()


def test_owner_commit_without_trailer(monkeypatch):
    monkeypatch.setattr(queue, "fetch", Mock(return_value=[]))
    pr = pull()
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
    pr = pull(number=984, headRefName="codex/dated-event-dashboard", headRefOid="two")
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
