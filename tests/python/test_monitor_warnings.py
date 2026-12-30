"""A shorter monitor must preserve the complete set of observable conditions."""

import json
from copy import deepcopy
from typing import Any

import pytest

from scripts.analysis import research_inbox, risk_alerts

Row = dict[str, Any]
DAY = "2026-12-26"
BASIS = "Review consensus fiscal period and EPS basis"
FISCAL = "verify consensus fiscal year and earnings basis"


def warning(aid: str, detail: str = "") -> Row:
    return dict(id=aid, severity="WARN", ticker="AAA", title="Review", detail=detail)


def test_render_one_review_keeps_both_ids_and_unrelated_reasons() -> None:
    alerts = [
        warning("REFERENCE:AAA:basis", BASIS),
        warning("INPUT_REVIEW:AAA", "driver | issue · " + FISCAL),
        warning("REFERENCE:AAA:odds", "Scenario weight gap 2.0%"),
        warning("CAP_POLICY_DRIFT:AAA"),
    ]
    before = deepcopy(alerts)
    body = risk_alerts.render_issue_body(alerts, DAY)
    assert "WARN: 4" in body
    assert "4 warnings in 3 review rows" in body
    assert all(body.count(a["id"]) == 1 for a in alerts)
    assert "driver \\| issue" in body and FISCAL in body
    assert "OWNER_DECISION" in body and "MONITOR" in body
    assert "RESEARCH_PENDING" in body
    assert alerts == before
    assert risk_alerts.diff_alerts(alerts, alerts[1:])["resolved"] == alerts[:1]


def test_separate_unmatched_pending_and_escalated_alerts() -> None:
    inputs = warning("INPUT_REVIEW:AAA", FISCAL)
    basis = warning("REFERENCE:AAA:basis", BASIS)
    for other in (
        dict(basis, detail="Awaiting a comparable observation."),
        dict(basis, ticker="BBB", id="REFERENCE:BBB:basis"),
        dict(basis, severity="CRITICAL"),
        dict(basis, id="REFERENCE:AAA:growth"),
    ):
        body = risk_alerts.render_issue_body([inputs, other], DAY)
        assert not any(inputs["id"] in line and other["id"] in line for line in body.splitlines())
        assert other["detail"] in body
    assert "RESEARCH_PENDING" in risk_alerts.render_issue_body([basis], DAY)


def test_queue_never_reads_journal_or_emits_raw_details(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sponsor = "Review paired sponsor portfolio P/E and fund price"
    alerts = [
        warning("DATA_STALE:FUND", "private"),
        warning("INPUT_REVIEW:AAA", "review paired sponsor portfolio P/E and fund price"),
        warning("REFERENCE:AAA:basis", sponsor),
        warning("EDGAR_OUTAGE:AAA"),
        warning("CAP_BREACH:AAA"),
        warning("OTHER:AAA"),
        warning("MACRO_STATE_PROB_DRIFT:normal"),
        dict(warning("GATE1:AAA"), severity="CRITICAL"),
    ]
    monkeypatch.delenv("FUND_INBOX_DIR", raising=False)
    monkeypatch.setattr(
        research_inbox, "_publication", lambda head: ("rev", dict(alerts=alerts, asOf=DAY), {})
    )
    assert research_inbox.main(["warnings"]) == 0
    out = capsys.readouterr().out
    assert "private" not in out
    queue = json.loads(out)
    assert queue["publication"] == "rev"
    assert set(queue["fingerprints"]) == {a["id"] for a in alerts[:-1]}
    assert len(queue["warnings"]) == 6
    assert queue["warnings"][0]["route"] == "OWNER_DECISION"
    routes = {aid: r["route"] for r in queue["warnings"] for aid in r["alertIds"]}
    assert routes == dict(
        zip(
            [a["id"] for a in alerts[:-1]],
            [
                "AUTO_FIX",
                "RESEARCH_PENDING",
                "RESEARCH_PENDING",
                "RESEARCH_PENDING",
                "OWNER_DECISION",
                "OWNER_DECISION",
                "MONITOR",
            ],
            strict=True,
        )
    )


@pytest.mark.parametrize("scope", ["PORTFOLIO", "AAA"])
def test_calibration_policy_needs_owner(scope: str) -> None:
    body = risk_alerts.render_issue_body([warning(f"CALIBRATION_ROT:{scope}")], DAY)
    assert "OWNER_DECISION" in body
    assert "1 warning in 1 review row" in body
