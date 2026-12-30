"""Private research orchestration on synthetic report files."""

import json
import os
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from scripts.analysis import valuation_daily as daily

NOW = datetime(2026, 1, 7, 12, tzinfo=timezone.utc)


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    folder = tmp_path / "scripts/analysis"
    folder.mkdir(parents=True)
    for name in daily.STEPS:
        (folder / f"valuation_{name}.py").touch()
    monkeypatch.setattr(daily, "_revision", lambda root: "abc")
    monkeypatch.setattr(daily, "_snapshot", lambda root, revision: nullcontext(root))
    monkeypatch.setattr(daily, "_now", lambda: NOW)
    monkeypatch.setenv(daily.SEC_USER_AGENT_ENV, "fixture")
    return tmp_path / ".agents/state"


def write(folder, report):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / (NOW.strftime(daily.STAMP) + ".json")).write_text(json.dumps(report))


def test_partial_results_and_one_retry_survive_report_replacement(tmp_path, prepared, monkeypatch):
    called = []

    def invoke(root, name):
        called.append(name)
        folder = daily._folder(prepared, name)
        if name == "risk":
            write(folder, {"base": {"unresolved": {"start": "2026-01-02"}}})
            return 0
        if name == "drivers":
            write(folder, {"asOf": "2026-01-07", "prospective": {"gaps": {}}})
            return 1
        data = {"asOf": NOW.isoformat(), "name": name}
        if name == "filing_returns" and called.count(name) == 1:
            data["status"] = "verification failed for ABC"
        daily._save(folder / "latest.json", data, replace=True)
        return 0

    monkeypatch.setattr(daily, "_invoke", invoke)
    result = daily.run(tmp_path)
    assert called == [*daily.STEPS[:8], "filing_returns", *daily.STEPS[8:]]
    steps = result["steps"]
    assert steps["drivers"]["status"] == "partial"
    assert steps["filing_returns"]["retried"] and steps["filing_returns"]["status"] == "ok"
    assert steps["intervals"]["status"] == "ok"
    assert not daily._due(prepared, NOW)
    assert not daily._due(prepared, NOW.replace(day=2))
    assert daily._due(prepared, NOW.replace(month=2))
    daily._save(prepared / "valuation_learning/latest.json", {}, replace=True)
    record = daily._read(prepared / steps["cycle"]["report"])
    assert record["digest"] == steps["cycle"]["digest"]
    assert record["snapshot"]["name"] == "cycle"
    assert (
        daily._read(next((prepared / "valuation_daily/runs").glob("*.json")))["snapshot"] == result
    )


def test_isolation_stale_reports_and_no_sensitive_output(tmp_path, prepared, monkeypatch):
    calls = []

    def invoke(root, name):
        calls.append(name)
        if name == "drivers":
            raise TimeoutError("private provider content")
        if name == "turnover":
            return 2
        if name == "risk":
            write(daily._folder(prepared, name), {"base": {"unresolved": {"start": "2025-12-01"}}})
        if name == "quarterly":
            daily._save(
                prepared / "valuation_quarterly/latest.json",
                {"asOf": NOW.isoformat(), "gaps": ["A"]},
            )
        return 0

    daily._save(prepared / "valuation_learning/latest.json", {"asOf": NOW.isoformat()})
    daily._save(
        prepared / "valuation_thesis/latest.json", {"asOf": (NOW - timedelta(days=1)).isoformat()}
    )
    (tmp_path / "scripts/analysis/valuation_distribution.py").unlink()
    monkeypatch.setattr(daily, "_invoke", invoke)
    steps = daily.run(tmp_path)["steps"]
    assert steps["drivers"]["reason"] == "TimeoutError"
    assert "private provider" not in json.dumps(steps)
    assert steps["cycle"]["status"] == steps["thesis"]["status"] == "failed"
    assert steps["turnover"]["exit"] == 2
    assert steps["distribution"]["reason"] == "module unavailable"
    assert "intervals" not in calls and "filing_returns" not in calls
    assert steps["quarterly"]["status"] == steps["risk"]["status"] == "partial"


def test_identity_and_month_boundary(tmp_path, prepared, monkeypatch):
    monkeypatch.delenv(daily.SEC_USER_AGENT_ENV)
    for name in ("drivers", "filing_returns", "quarterly"):
        assert daily._hold(tmp_path, prepared, name, {}, NOW) == "SEC_USER_AGENT missing"
    assert daily._hold(tmp_path, prepared, "risk", {}, NOW.replace(day=1)) == "not due"
    daily._save(prepared / "valuation_intervals/reference.json", {})
    assert not daily._hold(tmp_path, prepared, "intervals", {"drivers": {}}, NOW)
    day = NOW + timedelta(days=1)
    assert daily._step(tmp_path, prepared, "cycle", {}, day)["status"] == "failed"
    times = iter([NOW, day])
    monkeypatch.setattr(daily, "_now", lambda: next(times))
    assert daily._step(tmp_path, prepared, "cycle", {}, NOW)["status"] == "failed"


def test_changing_or_missing_reports(tmp_path, prepared, monkeypatch):
    with pytest.raises(ValueError, match="exactly one"):
        daily._output(prepared, "drivers", NOW, NOW, set())
    write(prepared, {"asOf": "2025-01-07"})
    with pytest.raises(ValueError, match="filing day"):
        daily._output(prepared, "drivers", NOW, NOW, set())
    report = {"asOf": NOW.isoformat()}
    daily._save(
        prepared / "valuation_daily/reports" / (daily._hash(report) + ".json"), {"other": 1}
    )

    def invoke(root, name):
        daily._save(prepared / "valuation_thesis/latest.json", report)
        return 0

    monkeypatch.setattr(daily, "_invoke", invoke)
    with pytest.raises(ValueError, match="Conflicting"):
        daily._attempt(tmp_path, prepared, "thesis", NOW)


def test_command_and_checkout_guards(tmp_path, monkeypatch):
    def execute(cmd, **kwargs):
        assert cmd[1:] == ["-m", "scripts.analysis.valuation_cycle", "--round-trip-bps", "25"]
        assert kwargs["timeout"] > 0 and kwargs["cwd"] == tmp_path
        return SimpleNamespace(returncode=7)

    monkeypatch.setattr(daily.subprocess, "run", execute)
    assert daily._invoke(tmp_path, "cycle") == 7
    for answers in (["main", "dirty"], ["feature"], ["main", "", "a", "b"], ["main", "", "a", "a"]):
        values = iter(answers)
        monkeypatch.setattr(
            daily.subprocess, "check_output", lambda *a, values=values, **kw: next(values)
        )
        if answers[-2:] == ["a", "a"]:
            assert daily._revision(tmp_path) == "a"
        else:
            with pytest.raises(ValueError):
                daily._revision(tmp_path)


def test_overlap_denied_before_commands(tmp_path, prepared):
    folder = prepared / "valuation_daily"
    folder.mkdir(parents=True)
    with (folder / "run.lock").open("a") as lock:
        daily.fcntl.flock(lock, daily.fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            daily.run(tmp_path)


def test_concurrent_checkout_update_cannot_mix_sources(tmp_path, monkeypatch):
    import subprocess

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    git("init", "-q")
    source = tmp_path / "scripts/analysis"
    source.mkdir(parents=True)
    model = source / "valuation_cycle.py"
    model.write_text("original")
    (source / "valuation_thesis.py").touch()
    (tmp_path / "inputs").write_text("first")
    git("add", "scripts", "inputs")
    first = git("write-tree")
    monkeypatch.setattr(daily, "_revision", lambda root: git("write-tree"))
    monkeypatch.setattr(daily, "_now", lambda: NOW)
    monkeypatch.setattr(daily, "STEPS", ("cycle", "thesis"))
    seen = []

    def invoke(root, name):
        if name == "cycle":
            model.write_text("replacement")
            (tmp_path / "inputs").write_text("second")
            git("add", "scripts", "inputs")
        seen.append(
            (
                root,
                (root / "scripts/analysis/valuation_cycle.py").read_text(),
                (root / "inputs").read_text(),
            )
        )
        daily._save(
            daily._folder(root / ".agents/state", name) / "latest.json",
            {"asOf": NOW.isoformat(), "name": name},
            replace=True,
        )
        return 0

    monkeypatch.setattr(daily, "_invoke", invoke)
    result = daily.run(tmp_path)
    assert first != git("write-tree")
    assert len(seen) == 2 and seen[0] == seen[1]
    assert seen[0][1:] == ("original", "first")
    assert not seen[0][0].exists()
    assert result["revision"] == first
    for step in result["steps"].values():
        assert step["status"] == "ok" and step["revision"] == first
        assert daily._read(tmp_path / ".agents/state" / step["report"])["digest"] == step["digest"]


def test_child_imports_pinned_package_even_with_external_pythonpath(tmp_path, monkeypatch):
    pinned = tmp_path / "pinned"
    other = tmp_path / "other"
    for tree, code in ((pinned, 0), (other, 3)):
        source = tree / "scripts/analysis"
        source.mkdir(parents=True)
        (source.parent / "__init__.py").touch()
        (source / "__init__.py").touch()
        (source / "valuation_thesis.py").write_text(f"raise SystemExit({code})")
    monkeypatch.setenv("PYTHONSAFEPATH", "1")
    monkeypatch.setenv("PYTHONPATH", str(other))
    assert daily._invoke(pinned, "thesis") == 0
    assert os.environ["PYTHONPATH"] == str(other)


@pytest.mark.parametrize("error", [True, False])
def test_history_rebuild_uses_pinned_checkout_and_masks_failures(
    tmp_path, prepared, monkeypatch, error
):
    (tmp_path / "valuation/assumptions").mkdir(parents=True)

    def index(folder, revision):
        assert folder == tmp_path and revision == "abc"
        if error:
            raise ValueError("private file path")
        return dict(revision=revision, decisions=2)

    def invoke(root, name):
        daily._save(
            daily._folder(prepared, name) / "latest.json", {"asOf": NOW.isoformat(), "name": name}
        )
        return 0

    monkeypatch.setattr(daily, "STEPS", ("cycle",))
    monkeypatch.setattr(daily, "_invoke", invoke)
    monkeypatch.setattr(daily.parameter_history, "rebuild", index)
    report = daily.run(tmp_path)
    assert tuple(report["steps"]) == daily.STEPS
    for item in report["steps"].values():
        assert daily._read(prepared / item["report"])["digest"] == item["digest"]
    (receipt,) = (prepared / "valuation_daily/runs").glob("*.json")
    assert daily._read(receipt)["snapshot"] == report
    step = report["parameterIndex"]
    if error:
        assert step == dict(revision="abc", status="failed", reason="ValueError")
    else:
        assert step == dict(revision="abc", status="ok", decisions=2)
