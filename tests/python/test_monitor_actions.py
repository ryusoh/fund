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
    repeated = [replace(ROW, comment=str(i + 1)) for i in range(600)]
    assert "| 600 |" in body(repeated)
    assert actions.delivery(body(repeated), report, repeated, set()) == "MATCH"
    many = [replace(r, trigger=f"ZONE:ABC{r.comment}:DEEP_VALUE") for r in repeated]
    assert actions.delivery(body(many), report, many, set()) == "COMPACT"
    # A same-day review outside the visible ten must invalidate the old summary.
    old = body(many)
    assert "Full action history" in old and "monitor-action-overflow" in old
    revised = [*many[:-1], replace(many[-1], summary="Recheck the new disclosure.")]
    assert revised[-1].summary not in body(revised)
    assert actions.delivery(old, report, revised, set()) == "RECHECK"
    assert actions.delivery(body(revised), report, revised, set()) == "COMPACT"


def test_monthly_history_is_append_only_and_idempotent(tmp_path):
    ledger = write(tmp_path / "actions.md", ROW)
    root = tmp_path / "months"
    jan = root / "2027-01.md"
    assert not actions.archive(ledger, root) and not root.exists()
    assert actions.archive(ledger, root, write=True)
    original = jan.read_bytes()
    feb = replace(ROW, checked="2027-02-01", result="NO_CHANGE", due="-")
    write(ledger, ROW, replace(ROW, summary="Second review."), feb)
    assert not actions.archive(ledger, root)
    assert actions.archive(ledger, root, write=True)
    assert jan.read_bytes().startswith(original) and jan.read_text().count("issuecomment-12") == 2
    assert "NO_CHANGE" in (root / "2027-02.md").read_text()
    assert actions.archive(ledger, root)
    assert actions.archive(ledger, root, write=True)
    write(ledger, ROW, feb)
    with pytest.raises(ValueError, match="changed"):
        actions.archive(ledger, root, write=True)
    write(ledger, feb)
    with pytest.raises(ValueError, match="Missing"):
        actions.archive(ledger, root, write=True)
    assert "Second review." in jan.read_text()


def test_rolling_seven_utc_dates_shared_budget_and_no_loss():
    closed = replace(ROW, due="-", result="REVIEWED")
    rows = [replace(closed, comment=str(n + 1)) for n in range(22)]
    output = "\n".join(actions._section(rows, [], date(2027, 1, 8), set()))
    assert output.count("`REVIEWED`") == 10 and "22 completed" in output
    assert "issuecomment-22" in output
    assert "issuecomment-12" not in output
    assert "\n".join(actions._section(rows, [], DAY, set(), fixes=4)).count("`REVIEWED`") == 6
    aged = "\n".join(actions._section(rows, [], date(2027, 1, 9), set()))
    assert "22 completed" in aged and "issuecomment" not in aged
    assert "Monthly archive" in aged
    grouped = actions._section(rows, [], DAY, set())
    assert "<details>" not in "\n".join(actions.compact(grouped))
    fixes = {
        f"ABC:{i}": dict(pr=i + 1, status="VERIFIED_FIXED", checked="2027-01-02") for i in range(11)
    }
    assert len(actions.monitor_reviews.verified(fixes, set(), date(2027, 1, 8))) == 10
    assert not actions.monitor_reviews.verified(fixes, set(), date(2027, 1, 9))


def scan_flags(flags, day=DAY):
    return dict(generatedAt=f"{day}T12:00:00Z", flags=flags, errors=[], edgarCheckedCount=2)


def test_daily_watch_latches_disclosures_until_review(tmp_path):
    pred = replace(ROW, trigger="PRED_OVERDUE:abc-growth")
    path = write(tmp_path / "actions.md", ROW, pred, replace(ROW, comment="89", result="OWNER"))
    alerts = [
        dict(id=ZONE, severity="OPPORTUNITY", detail="weight 2%"),
        dict(id=pred.trigger, severity="WARN", detail="due (1d overdue): growth"),
    ]

    def signals(previous, flags, day=DAY):
        return actions.watch_signals(path, previous, alerts, scan_flags(flags, day), day)

    initial = signals({}, [])
    assert len(initial) == 2 and actions.observed(ROW, set(), initial) == "WAITING"
    alerts[0]["detail"] = "weight 3%"
    alerts[1]["detail"] = "due (2d overdue): growth"
    assert signals(initial, [dict(ticker="XYZ", kind="filing")]) == initial
    upcoming = dict(ticker="ABC", kind="earnings_upcoming", date="2027-01-04")
    assert signals(initial, [upcoming]) == initial
    release = signals(initial, [upcoming], date(2027, 1, 4))
    assert actions.observed(pred, set(), release) == "RECHECK"
    assert actions.observed(pred, set(), signals({}, [upcoming], date(2027, 1, 4))) == "RECHECK"
    amendment = dict(ticker="ABC", kind="filing", form="8-K/A", url="a")
    filing = signals(initial, [amendment])
    assert actions.observed(ROW, set(), signals(filing, [])) == "RECHECK"
    reviewed = replace(ROW, summary="New filing reviewed.")
    write(path, ROW, reviewed, pred)
    new = signals(filing, [amendment])
    assert actions.observed(reviewed, set(), new) == "WAITING"
    assert actions.observed(reviewed, set(), signals(new, [dict(amendment, url="b")])) == "RECHECK"
    alerts[1]["detail"] = "due (3d overdue): new terms"
    assert actions.observed(pred, set(), signals(initial, [])) == "RECHECK"
    alerts.clear()
    assert actions.observed(reviewed, set(), signals(new, [amendment])) == "RECHECK"


def test_grouped_evidence_and_routing():
    rows = [ROW, replace(ROW, comment="88", trigger="PRED_OVERDUE:abc-sales", due="2027-01-07")]
    assert actions.issuer(rows[1].trigger) == "ABC"
    rendered = "\n".join(actions._section(rows, [], DAY, set()))
    assert "| 2 | `WAITING`" in rendered and "2027-01-03 **DUE**" in rendered
    for status, route in {
        "OWNER": "OWNER",
        "WAITING": "WATCH",
        "RESEARCHING": "RESEARCH",
        "RECHECK": "RESEARCH",
        "SOURCE_MISSING": "RESEARCH",
        "NO_CHANGE": "ARCHIVE",
        "UNASSESSED": "RESEARCH",
        "PR_OPEN": "TRACK_PR",
        "VERIFYING": "VERIFY",
    }.items():
        assert actions.follow_up(dict(status=status, due=False)) == route
    assert actions.follow_up(dict(status="WAITING", due=True)) == "RESEARCH"
    critical = dict(id="RISK:test", severity="CRITICAL", title="Stop", detail="urgent")
    other = dict(id="RESEARCH:ABC", severity="WARN", title="Look", detail="detail")
    body = risk_alerts.render_issue_body([critical, other], str(DAY))
    assert (
        body.index("RISK:test")
        < body.index("<details>")
        < body.index(other["id"])
        < body.index("</details>")
    )


def test_prediction_uses_published_issuer_and_archive_check(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    actions.LEDGER.parent.mkdir(parents=True)
    row = replace(ROW, trigger="PRED_OVERDUE:opaque")
    write(actions.LEDGER, row)
    alerts = [dict(id=row.trigger, ticker="XYZ", severity="WARN")]
    signals = actions.watch_signals(actions.LEDGER, {}, alerts, scan_flags([]), DAY)
    assert "[XYZ]" in "\n".join(actions._section([row], [], DAY, set(), signals))
    monkeypatch.setattr(risk_alerts, "evaluate_all_alerts", lambda **kwargs: {})
    with pytest.raises(SystemExit, match="archive is stale"):
        risk_alerts.main(
            ["--root-data-dir", "data", "--data-dir", "data/analysis", "--check-inputs"]
        )


def test_reviewed_filing_expiry_is_quiet_but_new_evidence_and_outages_latch(tmp_path):
    row = replace(ROW, due="2027-02-01")
    path = write(tmp_path / "actions.md", row)
    alerts = [dict(id=ZONE, severity="OPPORTUNITY")]
    filing = dict(ticker="ABC", kind="filing", date="2027-01-01", url="a", form="8-K")
    scanned = scan_flags([filing])
    prior = actions.watch_signals(path, {}, alerts, scanned, DAY)
    later = date(2027, 1, 16)
    scanned = scan_flags([filing], later)
    quiet = dict(scanned, flags=[])
    expired = actions.watch_signals(path, prior, alerts, quiet, later)
    assert actions.observed(row, {ZONE}, expired) == "WAITING"
    assert actions.watch_signals(path, expired, alerts, scanned, later) == prior
    other = dict(quiet, errors=[dict(ticker="XYZ", error="timeout")])
    assert actions.watch_signals(path, prior, alerts, other, later) == prior
    for event in (
        dict(scanned, flags=[dict(filing, form="8-K/A")]),
        dict(scanned, flags=[dict(filing, url="b")]),
        dict(quiet, errors=[dict(ticker="ABC", error="timeout")]),
        dict(quiet, edgarSkippedReason="offline"),
        dict(quiet, edgarCheckedCount=0),
        {},
    ):
        changed = actions.watch_signals(path, expired, alerts, event, later)
        assert actions.observed(row, {ZONE}, changed) == "RECHECK"
        assert (
            actions.observed(
                row, {ZONE}, actions.watch_signals(path, changed, alerts, quiet, later)
            )
            == "RECHECK"
        )


def test_unseen_same_day_filing_survives_syncs_and_receipt_rollover(tmp_path):
    morning = replace(ROW, checked=str(DAY), due="2027-01-10")
    path = write(tmp_path / "actions.md", morning)
    alerts = [dict(id=ZONE, severity="OPPORTUNITY")]
    filing = dict(ticker="ABC", kind="filing", date=str(DAY), url="a", form="8-K")

    def sync(old, *flags):
        data = scan_flags(list(flags))
        return actions.watch_signals(path, old, alerts, data, DAY)

    for previous in ({}, sync({})):
        first = sync(previous, filing)
        second = sync(first, filing)
        for state in (first, second, sync(second)):
            assert actions.observed(morning, {ZONE}, state) == "RECHECK"
    reviewed = replace(morning, summary="Checked filing a.")
    write(path, morning, reviewed)
    assert actions.observed(reviewed, {ZONE}, sync(second, filing)) == "WAITING"
    amended = sync(second, filing, dict(filing, url="b"))
    assert actions.observed(reviewed, {ZONE}, sync(amended)) == "RECHECK"


def test_review_before_sync_resets_claim_baseline_but_keeps_event_history(tmp_path):
    pred = replace(ROW, trigger="PRED_OVERDUE:abc-growth")
    path = write(tmp_path / "actions.md", pred)
    alert = dict(id=pred.trigger, severity="WARN", detail="due (1d overdue): original")
    filing = dict(ticker="ABC", kind="filing", date="2027-01-02", url="a")
    events = scan_flags([filing])
    initial = actions.watch_signals(path, {}, [alert], events, DAY)
    alert.update(severity="CRITICAL", detail="due (2d overdue): revised")
    stale = actions.watch_signals(path, initial, [alert], events, DAY)
    assert actions.observed(pred, set(), stale) == "RECHECK"
    reviewed = replace(pred, checked=str(DAY), due="2027-01-10", summary="Reviewed revision.")
    write(path, pred, reviewed)
    first = actions.watch_signals(path, initial, [alert], events, DAY)
    quiet = actions.watch_signals(path, first, [alert], events, DAY)
    for state in (first, quiet):
        assert actions.observed(reviewed, set(), state) == "WAITING"
    alert["detail"] = "due (2d overdue): further change"
    changed = actions.watch_signals(path, quiet, [alert], events, DAY)
    assert actions.observed(reviewed, set(), changed) == "RECHECK"


def test_watch_compares_complete_prediction_terms_independently_of_display(tmp_path):
    row = replace(ROW, trigger="PRED_OVERDUE:abc-growth")
    path = write(tmp_path / "actions.md", row)
    prefix = "Projected revenue growth " * 6
    pred = dict(
        id="abc-growth",
        ticker="ABC",
        claim=prefix + "10%",
        target_date="2026-12-31",
        probability=0.6,
        days_overdue=3,
    )
    events = scan_flags([])
    alerts = risk_alerts.evaluate_prediction_alerts([pred])
    initial = actions.watch_signals(path, {}, alerts, events, DAY)
    assert alerts[0]["detail"].endswith("...") and "10%" not in alerts[0]["detail"]
    aged = risk_alerts.evaluate_prediction_alerts([dict(pred, days_overdue=4)])
    assert actions.watch_signals(path, initial, aged, events, DAY) == initial
    for edit in (dict(claim=prefix + "30%"), dict(target_date="2026-12-30"), dict(probability=0.5)):
        revised = risk_alerts.evaluate_prediction_alerts([{**pred, **edit}])
        if "claim" in edit:
            assert alerts[0]["detail"] == revised[0]["detail"]
        changed = actions.watch_signals(path, initial, revised, events, DAY)
        assert actions.observed(row, {row.trigger}, changed) == "RECHECK"


def test_stale_or_incomplete_scan_latches_even_for_unchanged_predictions(tmp_path):
    row = replace(ROW, trigger="PRED_OVERDUE:abc-growth", due="2027-02-01")
    path = write(tmp_path / "actions.md", row)
    alerts = [dict(id=row.trigger, ticker="ABC", severity="WARN")]
    day = date(2027, 1, 20)
    scan = dict(generatedAt="2027-01-03T12:00:00Z", flags=[], errors=[], edgarCheckedCount=1)
    current = dict(scan, generatedAt="2027-01-20T12:00:00Z")
    first = actions.watch_signals(path, {}, alerts, scan, DAY)
    assert actions.observed(row, set(), first) == "WAITING"
    assert actions.watch_signals(path, first, alerts, current, day) == first
    partial = actions.watch_signals(path, first, alerts, current, day, expected=2)
    assert actions.observed(row, set(), partial) == "RECHECK"
    for invalid in (
        scan,
        dict(current, generatedAt=None),
        dict(current, generatedAt="bad"),
        dict(current, generatedAt="2027-01-21T00:00:00Z"),
        dict(current, generatedAt="2027-01-20T00:00:00"),
        dict(current, edgarCheckedCount=None),
        dict(current, errors=None),
    ):
        changed = actions.watch_signals(path, first, alerts, invalid, day)
        assert actions.observed(row, set(), changed) == "RECHECK"
        restored = actions.watch_signals(path, changed, alerts, current, day)
        assert actions.observed(row, set(), restored) == "RECHECK"
