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
    assert "Monitor dates" in capsys.readouterr().out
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
