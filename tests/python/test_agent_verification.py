"""Replay only trusted, applicable changes and bind the result to the tested tree."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts.agents import verification as v
from tests.python import test_task_harness as fixtures

repo = fixtures.repo
BASE = "a" * 40
PASS = [("unit", "PASS", "checked")]


def replay(base):
    return dict(
        base=base,
        candidate="working tree",
        frozenInputs="b" * 64,
        publication="c" * 64,
        asOf="2026-01-01T10:00:00+00:00",
        changed=0,
        tickers=["TEST"],
        changes={},
    )


def test_impact_contract(monkeypatch):
    data = replay(BASE)

    def command(args, **kwargs):
        assert args == ["bin/fund", "impact", "--base", BASE]
        return json.dumps(data).encode()

    monkeypatch.setattr(v.subprocess, "check_output", command)
    assert v.impact(BASE)[1] == "PASS"
    data.update(changed=1, changes={"TEST": {"gates.zone": {"before": "secret", "after": "new"}}})
    _, state, detail = v.impact(BASE)
    assert state == "FAIL" and "gates.zone" in detail and "secret" not in detail
    assert v.impact(BASE, {"TEST": ["gates.zone"]})[1] == "PASS"
    assert v.impact(BASE, {"TEST": ["other"]})[1] == "FAIL"
    with pytest.raises(ValueError):
        v.impact("HEAD")
    valid = data
    for override in [
        {"base": "b" * 40},
        {"changes": {}},
        {"candidate": "older checkout"},
        {"frozenInputs": ""},
        {"asOf": "2026-01-01"},
        {"tickers": []},
        {"tickers": ["TEST", "TEST"]},
        {"publication": ""},
        {"changed": True},
        {"tickers": ["OTHER"]},
        {"changes": {"TEST": {}}},
        {"changes": {"TEST": {"x": {"after": 0}}}},
    ]:
        data = {**valid, **override}
        assert v.impact(BASE)[1] == "BLOCKED"

    monkeypatch.setattr(v.subprocess, "check_output", lambda *a, **kw: b'{"changed":0,"changed":1}')
    assert v.impact(BASE)[1] == "BLOCKED"

    def failed(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args, stderr=b"secret")

    monkeypatch.setattr(v.subprocess, "check_output", failed)
    assert v.impact(BASE)[1:] == ("BLOCKED", "Frozen replay unavailable or inconsistent")


def test_report_binds_replay_to_exact_patch(repo, monkeypatch):
    monkeypatch.chdir(repo)
    base = fixtures.git(repo, "rev-parse", "HEAD")
    runs = []

    def run(commit, expected):
        runs.append((commit, expected))
        return "impact", "PASS", "0 of 2 changed"

    monkeypatch.setattr(v, "impact", run)

    def render(*, snapshot=None, checks=PASS, head=base, **kwargs):
        return v.report(
            base, head, snapshot or v.fingerprint(), "<review>", "a", "b", "c", checks, **kwargs
        ).read_text()

    assert "BLOCKED" in render()
    with pytest.raises(ValueError):
        render(head="HEAD")
    with pytest.raises(ValueError):
        v.changed_paths("main", base)
    Path("README").write_text("different")
    assert "VERIFIED" in render() and not runs
    assert "FAIL" in render(checks=[("test", "FAIL", "failed")])
    model = Path("js/pages/analysis/bayes.js")
    model.parent.mkdir(parents=True)
    model.write_text("model")
    assert "BLOCKED" in render(price_blind=True) and not runs
    assert "BLOCKED" in render(snapshot="outdated") and not runs
    assert "BLOCKED" in render(checks=[])
    assert "0 of 2 changed" in render()
    assert runs[-1] == (base, None)
    expected = {"TEST": ["gates.zone"]}
    assert "BLOCKED" in render(expected=expected)
    assert "VERIFIED" in render(
        expected=expected, checks=[("Impact direction", "PASS", "reviewed")]
    )
    fixtures.git(repo, "add", str(model))
    model.unlink()
    assert str(model) in v.changed_paths(base, base)
    fixtures.git(repo, "commit", "-m", "engine")
    assert "BLOCKED" in render()
    head = fixtures.git(repo, "rev-parse", "HEAD")
    assert str(model) in v.changed_paths(base, head)
    assert "VERIFIED" in render(head=head)
    with pytest.raises(ValueError):
        v.changed_paths(head, base)

    def drift(*args):
        Path("README").write_text("during")
        return "impact", "PASS", "changed"

    monkeypatch.setattr(v, "impact", drift)
    assert "BLOCKED" in render(head=head)
