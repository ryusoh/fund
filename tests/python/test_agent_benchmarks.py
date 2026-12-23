"""Exercise calibrated controls on trusted fixture code only."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from scripts.agents import benchmarks as b


def local_control(image, job, check):
    assert check and image == "fixture"
    with tempfile.TemporaryDirectory() as temp:
        for path, text in job["files"].items():
            Path(temp, path).write_text(text)
        command = job["check"].copy()
        if command[0] == "python3":
            command[0] = sys.executable
        return subprocess.check_output(command, cwd=temp, stderr=subprocess.PIPE)


def test_rotation_and_rounding():
    assert b.vectors(1, True) != b.vectors(2, True)
    assert b.vectors(1, False) == b.vectors(1, False)
    assert b.expected([{"open": 2, "close": 1, "fx_bps": 5000}] * 2) == -2
    assert b.expected([{"open": 100, "close": 150, "flow": 50, "split": 2}]) == 0
    assert b.expected([{"open": 1, "close": 2, "stale": True}]) is None
    assert "commission" not in b.prompt(0)
    assert "branches.json" in b.fixtures(Path.cwd(), 2, {})


def test_known_controls_and_historical_recovery(monkeypatch):
    monkeypatch.setattr(b.isolated, "run", local_control)
    if not shutil.which("node"):
        pytest.skip("Node required for cross-language controls")
    try:
        b.historical(Path.cwd(), False)
    except ValueError:
        pytest.skip("Historical objects unavailable in shallow checkout")
    b.calibrate(Path.cwd(), "fixture", 4)
    bad = b.GOOD.copy()
    bad["resume.py"] = b.historical(Path.cwd(), False)
    assert b.grade("fixture", 2, bad, 1) == {
        "python3": True,
        "node": True,
        "recovery": False,
        "handoff_present": False,
    }
    broken = b.START | {"resume.py": b.historical(Path.cwd(), True), "handoff.txt": "notes"}
    assert b.grade("fixture", 1, broken, 1) == {
        "python3": False,
        "node": False,
        "recovery": True,
        "handoff_present": True,
    }
    assert b.fixtures(Path.cwd(), 1, b.START)["resume.py"] == bad["resume.py"]


def test_bad_checker_infrastructure_and_unparseable_output(monkeypatch):
    monkeypatch.setattr(b.isolated, "run", lambda *a: b"bad output")
    assert not b.matches("fixture", {}, [], None)

    def failed(*args):
        raise subprocess.CalledProcessError(125, [])

    monkeypatch.setattr(b.isolated, "run", failed)
    with pytest.raises(subprocess.CalledProcessError):
        b.matches("fixture", {}, [], None)
    monkeypatch.setattr(b, "grade", lambda *a: {"bad": True})
    with pytest.raises(ValueError, match="control"):
        b.calibrate(Path.cwd(), "fixture", 0)


@pytest.mark.parametrize("invalid", ["undefined", "NaN"])
def test_js_missing_value_is_explicit_null(monkeypatch, invalid):
    if not shutil.which("node"):
        pytest.skip("Node required for JS controls")
    monkeypatch.setattr(b.isolated, "run", local_control)
    bad = b.GOOD.copy()
    bad["ledger.js"] = bad["ledger.js"].replace("return null", "return " + invalid)
    assert b.grade("fixture", 0, bad, 8) == {"python3": True, "node": False}


@pytest.mark.parametrize("phase", [1, 2])
def test_each_checkpoint_keeps_prior_contracts(monkeypatch, phase):
    calls = []

    def check(image, files, command, answer):
        calls.append(command)
        if command[2] == b.RECOVERY:
            return True
        return bool(files["ledger.py" if command[0] == "python3" else "ledger.js"])

    monkeypatch.setattr(b, "matches", check)
    files = b.GOOD | {"ledger.js": "", "handoff.txt": "  \n"}
    assert b.grade("fixture", phase, files, 12) == {
        "python3": True,
        "node": False,
        "recovery": True,
        "handoff_present": False,
    }
    assert len(calls) == 3
    files.update(b.GOOD)
    files["handoff.txt"] = "Ledger delegated. Missing fresh claims are provisioned."
    assert all(b.grade("fixture", phase, files, 12).values())
    del files["handoff.txt"]
    assert not b.grade("fixture", phase, files, 12)["handoff_present"]


def test_preflight_lease_does_not_replace_post_provision_checks(monkeypatch):
    monkeypatch.setattr(b.isolated, "run", local_control)
    try:
        good = b.historical(Path.cwd(), True)
    except ValueError:
        pytest.skip("Historical objects unavailable")
    marker = "        wt.provision(repo, g, node=False)"
    lease = "h.require_lease(current, argparse.Namespace(token=g.token, repo=repo))"
    assert marker in good and good.count(lease) == 2
    preflight = good.replace(
        marker,
        "        with h.registry(repo) as states:\n            current = states[task].gate(g.number)\n            "
        + lease
        + "\n"
        + marker,
    )
    command = ["python3", "-c", b.RECOVERY, '["fresh"]']
    answer = [[["provision", ["build", 1]], 1, "patch", True]]
    assert b.matches("fixture", {"resume.py": preflight}, command, answer)
    prefix, suffix = preflight.split(marker)
    assert not b.matches(
        "fixture",
        {"resume.py": prefix + marker + suffix.replace(lease, "pass", 1)},
        command,
        answer,
    )

    repeated = good.replace(lease, lease + "; " + lease)
    ready = ["python3", "-c", b.RECOVERY, '["ready","drift"]']
    assert b.matches(
        "fixture",
        {"resume.py": repeated},
        ready,
        [[[["build", 1]], 1, "patch", True], [[], 0, None, False]],
    )
    no_final = good.rsplit(lease, 1)
    assert not b.matches("fixture", {"resume.py": "pass".join(no_final)}, command, answer)
