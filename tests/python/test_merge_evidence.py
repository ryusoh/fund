"""Evidence is limited to exact, non-behavioral changes on a trusted base."""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from scripts.agents import merge_evidence as evidence
from scripts.agents import release

PATH = evidence.MONITOR


def test_only_due_progress_dates(monkeypatch, capsys):
    today = datetime.now(timezone.utc).date()
    old = dict(
        checked=str(today - timedelta(days=1)),
        next=str(today),
        status="INVESTIGATING",
        blocker="REVIEW",
        fingerprint="a" * 64,
    )
    new = dict(old, checked=str(today), next=str(today + timedelta(days=1)))

    def blob(row):
        return {PATH: json.dumps({"MODEL:TEST": row}).encode()}

    def check(before, after):
        monkeypatch.setattr(evidence, "changed_blobs", Mock(return_value=(before, after)))
        return evidence.progress_only({PATH}, "base", "head")

    assert check(blob(old), blob(new))
    release.report([PATH], "head", None, "base")
    assert "Monitor progress changes" in capsys.readouterr().out
    for changes in [
        dict(checked=str(today)),
        dict(next=str(today + timedelta(days=2))),
        dict(blocker="POLICY"),
        dict(status="VERIFIED_FIXED"),
        dict(status="HUMAN_DECISION"),
        dict(fingerprint="bad"),
    ]:
        assert not check(blob(old | changes), blob(new | changes))
    for changes in [
        dict(status="PR_OPEN"),
        dict(blocker="SOURCE"),
        dict(fingerprint="b" * 64),
        dict(note="extra"),
    ]:
        assert not check(blob(old), blob(new | changes))
    assert not check(blob(old), blob(old))
    assert not check(blob(old), {PATH: b"{}"})
    assert not check(blob(old), {PATH: b'{"id":1,"id":2}'})
    assert not evidence.progress_only({PATH, "other"}, "base", "head")


def test_python_executable_proof(monkeypatch):
    path = "scripts/analysis/engine.py"
    old = b"x = 1  # initial\n"

    def check(content):
        monkeypatch.setattr(
            evidence, "changed_blobs", Mock(return_value=({path: old}, {path: content}))
        )
        return evidence.regression_hold({path}, [{"filename": path}], "base", "head", "")

    assert check(b"x = 1  # revised\n") is None
    for content in (b"x = 2\n", b"bad [", b"x = 1  # type: float\n", b"#" * 500001):
        assert check(content)
    assert not evidence.comments_only({"README.md"}, "base", "head")
    assert not evidence.comments_only({path}, "bad", "revision")


@pytest.mark.parametrize("loader", ["js/transactions/dataLoader.js", "js/services/dataService.js"])
def test_data_logic_requires_current_evidence_and_js_tests(loader):
    marker = "<!-- data-logic: independently-verified head -->"
    test = {"filename": "tests/js/quote.test.js", "additions": 1}
    for body, files in [
        (marker, []),
        (marker.replace("head", "stale"), [test]),
        (marker, [dict(test, additions=0)]),
    ]:
        assert evidence.regression_hold({loader}, files, "base", "head", body)
    assert evidence.regression_hold({loader}, [test], "base", "head", marker) is None
    assert evidence.regression_hold({loader, "scripts/finance.py"}, [test], "base", "head", marker)


def test_live_monitor_refresh_preserves_policy_and_requires_partial_evidence(monkeypatch):
    import hashlib

    today = datetime.now(timezone.utc).date()
    yesterday = str(today - timedelta(days=1))
    tomorrow = str(today + timedelta(days=1))
    alerts = [
        dict(id="CAP_POLICY_DRIFT:XYZ", severity="WARN", detail="policy gap"),
        dict(id="INPUT_REVIEW:XYZ", severity="WARN", detail="unsigned forecasts"),
        dict(
            id="RESEARCH:XYZ",
            severity="WARN",
            research=dict(
                checks={"ownership": dict(status="PASS"), "cash": dict(status="PENDING")}
            ),
        ),
    ]
    old = {}
    new = {}
    for alert, state, blocker in zip(
        alerts,
        ["HUMAN_DECISION", "WAITING_FOR_EVIDENCE", "PR_OPEN"],
        ["POLICY", "FORECAST_ORIGIN", "UNDERWRITING"],
        strict=True,
    ):
        key = alert["id"]
        raw = json.dumps(alert, sort_keys=True, separators=(",", ":"))
        old[key] = dict(
            status=state, blocker=blocker, checked=yesterday, next=str(today), fingerprint="a" * 64
        )
        new[key] = dict(
            old[key],
            checked=str(today),
            next=tomorrow,
            fingerprint=hashlib.sha256(raw.encode()).hexdigest(),
        )
    owner, inputs, hold = old
    new[hold]["status"] = "WAITING_FOR_EVIDENCE"

    def verify(proposed, day=str(today), live=None):
        def blob(rows):
            return {PATH: json.dumps(rows).encode()}

        monkeypatch.setattr(
            evidence, "changed_blobs", Mock(return_value=(blob(old), blob(proposed)))
        )
        report = json.dumps(dict(asOf=day, alerts=alerts if live is None else live))
        show = Mock(return_value=report.encode())
        monkeypatch.setattr(evidence.subprocess, "check_output", show)
        valid = evidence.progress_only({PATH}, "b" * 40, "c" * 40)
        if valid:
            assert show.call_args.args[0][-1] == "b" * 40 + ":data/analysis/alerts.json"
        return valid

    assert verify(new)
    # A due date edit in a mixed refresh must still match the current publication.
    with monkeypatch.context() as context:
        context.setitem(old, inputs, old[inputs] | dict(fingerprint=new[inputs]["fingerprint"]))
        assert verify(new)
        context.setitem(old, inputs, old[inputs] | dict(fingerprint="c" * 64))
        assert not verify(new | {inputs: new[inputs] | dict(fingerprint="c" * 64)})
    old[inputs].update(checked=str(today), next=tomorrow)
    for row in (old, new):
        row[inputs]["blocker"] = "UNDERWRITING"
    assert verify(new)
    for key, patch in [
        (owner, dict(status="WAITING_FOR_EVIDENCE")),
        (owner, dict(blocker="NONE")),
        (inputs, dict(status="VERIFIED_FIXED")),
        (inputs, dict(fingerprint="c" * 64)),
        (inputs, dict(next=str(today))),
        (inputs, dict(secret="x")),
        (hold, dict(status="RESEARCHED_NO_CHANGE")),
        (hold, dict(blocker="NONE")),
    ]:
        assert not verify(new | {key: new[key] | patch})
    for patch in [
        dict(extra=True),
        dict(checked=tomorrow),
        dict(fingerprint="invalid"),
        dict(fingerprint=new[inputs]["fingerprint"], next=str(today)),
    ]:
        with monkeypatch.context() as context:
            context.setitem(old, inputs, old[inputs] | patch)
            assert not verify(new)
    with monkeypatch.context() as context:
        context.setitem(old, hold, old[hold] | dict(blocker="REVIEW"))
        assert not verify(new | {hold: new[hold] | dict(blocker="REVIEW")})
    assert not verify(new, day=yesterday)
    assert not verify(new, live=alerts[:2])
    assert not verify(new, live=alerts + alerts)
    assert not verify(new, live=[alerts[0] | dict(severity="CRITICAL"), *alerts[1:]])
    for status in ("PASS", "PENDING", "FAIL"):
        alerts[2]["research"]["checks"] = {"cash": dict(status=status)}
        raw = json.dumps(alerts[2], sort_keys=True, separators=(",", ":"))
        new[hold]["fingerprint"] = hashlib.sha256(raw.encode()).hexdigest()
        assert not verify(new)
