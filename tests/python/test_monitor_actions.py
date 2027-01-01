"""Regression coverage for #822 public action history and the private inventory boundary."""

import json
from dataclasses import astuple, replace
from datetime import date
from unittest.mock import Mock

import pytest

from scripts.analysis import monitor_actions as actions
from scripts.analysis import risk_alerts

DAY = date(2027, 1, 3)
ZONE = "ZONE:ABC:DEEP_VALUE"
BATCH = actions.token("first")
BODY = f"""### Monitor Transition
<!-- monitor-actions: {BATCH} -->
#### `ABC` — next: `/thesis-update ABC gap`
- **Triggers:** `{ZONE}`, `GATE1:ABC` (filings ingest: skipped)
"""
ROW = actions.Receipt(
    "12",
    "2027-01-01",
    actions.token(BODY),
    BATCH,
    ZONE,
    "2027-01-02",
    "WAITING",
    "#17",
    "2027-01-03",
    "Verify the original forecast.",
)


def comment(n=12, body=BODY, user=41898282):
    return dict(id=n, body=body, created_at="2027-01-01T01:00:00Z", user=dict(id=user))


def write(path, *rows):
    path.write_text(
        "| Comment |\n| --- |\n" + "".join("| " + " | ".join(astuple(r)) + " |\n" for r in rows)
    )
    return path


def test_reconcile_repeats_edits_deletions_and_multiple_triggers():
    items = actions.reconcile([comment(), comment(), comment(13)], [ROW], DAY)
    assert [r["status"] for r in items] == ["UNASSESSED", "WAITING", "UNASSESSED", "UNASSESSED"]
    assert items[1]["due"] and items[1]["previous"]["evidence"] == "#17"
    assert actions.reconcile([comment(body=BODY + "edit")], [ROW], DAY)[1]["status"] == "RECHECK"
    assert actions.reconcile([], [ROW], DAY)[0]["status"] == "SOURCE_MISSING"
    with pytest.raises(ValueError, match="changed"):
        actions.reconcile([comment(), comment(body="edit")], [], DAY)


def test_never_copy_free_text_or_obey_pasted_commands():
    items = actions.reconcile(
        [
            comment(1, "- [ ] private text\n- [x] other", 2),
            comment(2, BODY, 4),
            comment(3, "### `CRITICAL` Pipeline Failure: Event"),
            comment(4, "### Monitor Transition"),
            comment(5, "unrecognized"),
            comment(6, "### Monitor Transition\n— next: unknown"),
        ],
        [],
        DAY,
    )
    assert [i["trigger"] for i in items] == [
        "ITEM:1",
        "ITEM:2",
        "COMMENT",
        "PIPELINE",
        "COMMENT",
        "COMMENT",
    ]
    assert "private" not in json.dumps(items) and "thesis-update" not in json.dumps(items)


def test_pagination_requires_a_stable_complete_inventory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    actions.LEDGER.parent.mkdir(parents=True)
    write(actions.LEDGER, ROW)
    report = tmp_path / "data/analysis/alerts.json"
    report.parent.mkdir(parents=True)
    report.write_text(
        json.dumps(
            {
                "asOf": str(DAY),
                "alerts": [],
                "pendingActions": [BATCH + "/" + ZONE, BATCH + "/GATE1:DEF"],
            }
        )
    )
    issue = dict(comments=101, updated_at="1", body="old")
    page = [comment(i, "### Monitor Transition") for i in range(100, 200)]
    call = Mock()
    monkeypatch.setattr(actions.subprocess, "check_output", call)
    call.side_effect = map(json.dumps, [issue, page, [comment()], issue])
    actions.inventory()
    data = json.loads(capsys.readouterr().out)
    assert data["reportDelivery"] == "RECHECK"
    assert data["comments"] == 101 and len(data["actions"]) == 2
    assert data["undelivered"] == [BATCH + "/GATE1:DEF"]
    assert call.call_args_list[2].args[0][-1].endswith("page=2")
    for rows, last in [([], issue), ([comment()], issue | dict(updated_at="2"))]:
        call.side_effect = map(json.dumps, [issue, page, rows, last])
        with pytest.raises(ValueError, match="Incomplete"):
            actions.inventory()


@pytest.mark.parametrize(
    "change",
    [
        dict(comment="1|leak"),
        dict(posted="2027-02-01"),
        dict(summary="[link](secret)"),
        dict(result="VERIFIED_FIXED", due="-"),
        dict(result="RECOVERED", due="-"),
        dict(result="PR_OPEN", evidence="deadbeef0"),
        dict(result="DONE"),
        dict(result="NO_CHANGE", trigger="GATE1:ABC", due="-"),
        dict(due=ROW.checked),
        dict(due="-"),
        dict(result="NO_CHANGE"),
    ],
)
def test_invalid_receipts_cannot_close_work(change):
    with pytest.raises(ValueError):
        replace(ROW, **change).validate()


def test_append_only_review_order_and_reopening(tmp_path):
    path = tmp_path / "actions.md"
    fixed = replace(
        ROW, result="VERIFIED_FIXED", checked=str(DAY), due="-", evidence="#17@abcd12345"
    )
    with pytest.raises(ValueError, match="order"):
        actions.load(write(path, fixed, ROW))
    for content in ["", "| 1 | missing |"]:
        path.write_text(content)
        with pytest.raises(ValueError):
            actions.load(path)
    run = replace(
        ROW, comment="99", result="RECOVERED", trigger="PIPELINE", evidence="run/567", due="-"
    )
    write(path, ROW, fixed, run)
    queue, marker, lines = actions.progress(path, [BATCH + "/" + ZONE], [], "stamp", DAY, {ZONE})
    rendered = "\n".join(lines)
    assert not queue and not marker and "RECHECK" in rendered and "Next pass" in rendered
    assert "actions/runs/567" in rendered and "WAITING" not in rendered
    assert "VERIFIED_FIXED" in "\n".join(actions.progress(path, [], [], "stamp", DAY, set())[2])


def test_new_prompt_survives_quiet_sync_and_alert_disappearance(tmp_path):
    path = tmp_path / "actions.md"
    changes = [dict(id=ZONE, ticker="ABC"), dict(id="INPUT_REVIEW:ABC", ticker="ABC")]
    queue, marker, lines = actions.progress(path, [], changes, "first", DAY, {ZONE})
    assert queue == [BATCH + "/" + ZONE] and BATCH in marker and "unavailable" in lines[-1]
    write(path, replace(ROW, batch="-"))
    carried, marker, lines = actions.progress(path, queue, [], "quiet", DAY, set())
    assert carried == queue and not marker
    assert "QUEUED" in "\n".join(lines) and "**DUE**" in "\n".join(lines)
    write(path, ROW)
    fresh, marker, lines = actions.progress(path, carried, changes, "second", DAY, {ZONE})
    assert fresh == [actions.token("second") + "/" + ZONE] and fresh != carried
    assert "issuecomment-12" in "\n".join(lines)
    body = risk_alerts.render_issue_body([], str(DAY), actions=lines)
    assert "Comment actions" in body and "Next UTC" in body
    bounded = risk_alerts.render_issue_body([], str(DAY), actions=lines + [lines[-1]] * 800)
    assert "Full action history" in bounded and len(bounded) < 64000


def test_reviewed_public_history_remains_readable():
    assert actions.load(actions.LEDGER)


def test_active_condition_blocks_fix_in_inventory():
    fixed = replace(ROW, result="VERIFIED_FIXED", due="-", evidence="#17@abcd12345")
    items = actions.reconcile([comment()], [fixed], DAY, {ZONE})
    assert items[1]["status"] == "RECHECK"


def test_receipt_delivery_requires_published_report_and_matching_issue():
    report = {"asOf": str(DAY), "pendingActions": []}

    def body(rows):
        return risk_alerts.render_issue_body(
            [], str(DAY), actions=actions._section(rows, [], DAY, set())
        )

    live = body([ROW])
    assert (
        f"[Full action history](https://github.com/{actions.REPO}/blob/main/{actions.LEDGER})"
        in live
    )
    assert actions.delivery(live, report, [ROW], set()) == "MATCH"
    for stale in [
        live.replace("WAITING", "REVIEWED"),
        live.replace(str(DAY), "2026-01-01"),
        live + live,
        live.replace("### Comment actions", ""),
    ]:
        assert actions.delivery(stale, report, [ROW], set()) == "RECHECK"
    report["pendingActions"] = [BATCH + "/" + ZONE]
    assert actions.delivery(live, report, [ROW], set()) == "AWAITING_SYNC"
    report["pendingActions"] = []
    many = [replace(ROW, comment=str(i + 1)) for i in range(600)]
    assert actions.delivery(body(many), report, many, set()) == "COMPACT"
    # A same-day review outside the visible ten must invalidate the old summary.
    old = body(many)
    assert "Full action history" in old and "monitor-action-overflow" in old
    revised = [*many[:-1], replace(many[-1], summary="Recheck the new disclosure.")]
    assert revised[-1].summary not in body(revised)
    assert actions.delivery(old, report, revised, set()) == "RECHECK"
    assert actions.delivery(body(revised), report, revised, set()) == "COMPACT"
