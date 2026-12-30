"""The public research summary cannot settle or hide an alert."""

import json
from copy import deepcopy
from datetime import date
from pathlib import Path

import pytest

from scripts.analysis import monitor_reviews as reviews
from scripts.analysis import risk_alerts
from scripts.analysis.valuation_snapshot import digest

DAY = "2026-12-30"
INPUT = dict(
    id="INPUT_REVIEW:AAA",
    ticker="AAA",
    severity="WARN",
    title="Review",
    detail="verify consensus fiscal year and earnings basis",
)
BASIS = dict(INPUT, id="REFERENCE:AAA:basis", detail="Review consensus fiscal period and EPS basis")
ENTRY = dict(
    status="WAITING_FOR_EVIDENCE",
    checked=DAY,
    next="2027-01-03",
    blocker="EPS_BASIS",
    fingerprint=digest(BASIS),
)
FIX = dict(status="VERIFIED_FIXED", checked=DAY, pr=123)


def test_resolution_only_including_final_alert_and_no_repeat() -> None:
    for remaining in ([], [INPUT]):
        diff = risk_alerts.diff_alerts([BASIS, *remaining], remaining)
        comment = risk_alerts.render_transition_comment(diff, DAY)
        assert "Resolved since last check" in comment and BASIS["id"] in comment
        assert "New alerts" not in comment and "Escalated" not in comment
        assert "VERIFIED_FIXED" not in comment
        assert not risk_alerts.render_transition_comment(
            risk_alerts.diff_alerts(remaining, remaining), DAY
        )


def test_grouped_progress_and_overdue() -> None:
    alerts = [INPUT, BASIS]
    before = deepcopy(alerts)
    records = {
        INPUT["id"]: dict(
            ENTRY, fingerprint=digest(INPUT), status="INVESTIGATING", blocker="FORECAST_ORIGIN"
        ),
        BASIS["id"]: ENTRY,
    }
    body = risk_alerts.render_issue_body(alerts, DAY, reviews=records)
    assert "2 warnings in 1 review row" in body
    assert all(body.count(a["id"]) == 1 for a in alerts)
    assert body.index("INVESTIGATING") < body.index("WAITING_FOR_EVIDENCE")
    assert "RESEARCH_PENDING" in body and "EPS basis" in body
    assert "2027-01-03" in body and "Last" in body and "DUE" not in body
    assert alerts == before
    assert "DUE" in risk_alerts.render_issue_body(alerts, ENTRY["next"], reviews=records)


def test_progress_is_bound_to_current_observation() -> None:
    records = {BASIS["id"]: dict(ENTRY, status="RESEARCHED_NO_CHANGE")}
    assert "RESEARCHED_NO_CHANGE" in risk_alerts.render_issue_body([BASIS], DAY, reviews=records)
    for changed in (dict(BASIS, detail="changed"), dict(BASIS, research={"revision": "new"})):
        body = risk_alerts.render_issue_body([changed], DAY, reviews=records)
        assert "RESEARCHED_NO_CHANGE" not in body and "RECHECK" in body
        assert "2026-12-30" in body and "2027-01-03" not in body


def test_verified_requires_explicit_record_and_inactive_id() -> None:
    records = {BASIS["id"]: FIX}
    assert "VERIFIED_FIXED" not in risk_alerts.render_issue_body([], DAY)
    body = risk_alerts.render_issue_body([], DAY, reviews=records)
    assert "VERIFIED_FIXED" in body and "#123" in body
    active = risk_alerts.render_issue_body([BASIS], DAY, reviews=records)
    assert "VERIFIED_FIXED" not in active and "RECHECK" in active
    assert "VERIFIED_FIXED" not in risk_alerts.render_issue_body([], "2027-02-01", reviews=records)


@pytest.mark.parametrize(
    "record",
    [
        dict(ENTRY, blocker="private"),
        dict(ENTRY, status="private"),
        dict(ENTRY, note="private"),
        dict(ENTRY, checked="invalid"),
        dict(ENTRY, checked="2027-01-01"),
        dict(ENTRY, next="2026-12-29"),
        dict(ENTRY, next="2027-02-02"),
        dict(ENTRY, fingerprint=[]),
        dict(FIX, pr=True),
        dict(FIX, pr=0),
        None,
        {},
        dict(ENTRY, status=[]),
    ],
)
def test_invalid_rows_never_reach_issue(record: object) -> None:
    body = risk_alerts.render_issue_body([BASIS], DAY, reviews={BASIS["id"]: record})
    assert "private" not in body and "UNASSESSED" in body and BASIS["id"] in body


def test_optional_projection(tmp_path: Path) -> None:
    path = tmp_path / "monitor_reviews.json"
    assert reviews.load(tmp_path) == {}
    for bad in ("[]", "{", '{"x":1,"x":2}'):
        path.write_text(bad)
        assert reviews.load(tmp_path) == {}
    path.write_text(json.dumps({BASIS["id"]: ENTRY}))
    assert reviews.load(tmp_path) == {BASIS["id"]: ENTRY}
    body = risk_alerts.render_issue_body([], DAY, reviews={"private|@all": FIX})
    assert "private" not in body


def test_published_summary_has_only_public_fields() -> None:
    rows = reviews.load(Path(__file__).resolve().parents[2] / "valuation")
    assert rows and all(reviews.valid(aid, row, date.max) for aid, row in rows.items())
