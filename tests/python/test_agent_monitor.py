"""Keep matched deliveries distinct from evidence and review decisions."""

import json
from dataclasses import replace

from scripts.agents import monitor, registry
from scripts.agents import task_harness as h
from scripts.agents.work_orders import TaskState
from tests.python import test_agent_delivery as fixtures

gate = fixtures.gate
commit = fixtures.commit


def test_delivery_monitor(tmp_path, gate, capsys, monkeypatch):
    sha = commit(tmp_path, "new")
    with registry.registry(tmp_path) as states:
        states["test"] = TaskState(
            "test",
            "",
            [
                replace(gate, status="SKIPPED", files=["file", "other"]),
                replace(gate, number=2, status="FAILED"),
                replace(gate, number=3, status="PENDING", digest="", submitted=0),
            ],
        )

    def report():
        assert h.main(["--repo", str(tmp_path), "feedback"]) == 0
        return json.loads(capsys.readouterr().out)

    first = report()
    assert first["quality"]["commits"] == 1
    assert first["quality"]["observed"] == 0
    assert first["followups"] == [dict(task="test", number=1, commit=sha, reason="inspect")]
    cmd = [
        "--repo",
        str(tmp_path),
        "outcome",
        "test",
        "--commit",
        sha,
        "--result",
        "clean",
        "--cost",
        "2",
        "--minutes",
        "4",
        "--evidence",
    ]
    assert h.main([*cmd, " "]) == 1
    assert h.main([*cmd, "replayed checks"]) == 0
    assert h.main([*cmd, "replayed checks"]) == 0
    assert len([e for e in registry.events(tmp_path) if e["kind"] == "inspection"]) == 1
    assert h.main([*cmd, "issue", "--result", "defect"]) == 0
    assert h.main([*cmd, "replayed checks"]) == 0
    assert [e["result"] for e in registry.events(tmp_path) if e["kind"] == "inspection"] == [
        "clean",
        "defect",
        "clean",
    ]
    after = report()
    assert not after["followups"]
    assert after["quality"]["cost_per_verified"] == 2
    assert after["quality"]["first_pass_rate"] == 0
    assert after["quality"]["minutes_per_delivery"] == 4
    assert not any(r["accepted"] for r in after["assignments"])
    now = monitor.time.time()
    monkeypatch.setattr(monitor.time, "time", lambda: now + monitor.WEEK + 1)
    assert report()["followups"][0]["reason"] == "weekly"
    change = commit(tmp_path, "new", extra=True)
    assert report()["followups"][0]["changes"] == [change]
    monkeypatch.setattr(monitor, "_changes", lambda *_: (_ for _ in ()).throw(ValueError()))
    assert report()["followups"][0]["reason"] == "history unavailable"


def test_missing_measurements_and_separate_defects():
    row = dict(
        status="DONE",
        commit="one",
        outcome="clean",
        attempts=1,
        failures=0,
        repairs=0,
        multiple_claims=False,
        cost=1,
        minutes=0,
        latency=10,
    )
    assert monitor.metrics([row])["first_pass_rate"] == 1
    assert monitor.metrics([dict(row, attempts=2)])["first_pass_rate"] == 0
    missing = dict(row, commit="two", outcome=None, minutes=None, latency=None)
    stats = monitor.metrics(
        [
            row,
            missing,
            dict(row, commit="three", outcome="defect"),
            dict(row, commit="four", outcome="reverted"),
        ]
    )
    assert stats["observed"] == 3 and stats["verified"] == 1
    assert stats["samples"] == dict(latency=3, cost=4, minutes=3)
    assert stats["reverted"] == 1 and stats["defect_rate"] == 1 / 3
    assert stats["minutes_per_delivery"] is None and stats["cost_per_verified"] is None
    assert stats["median_seconds"] == 10
    assert monitor.metrics([])["median_seconds"] is None


def test_timestamp_gaps(tmp_path, gate):
    assert monitor.timestamps(tmp_path, set()) == {}
    result = monitor.timestamps(tmp_path, {gate.base, "1" * 40})
    assert list(result) == [gate.base] and result[gate.base] > 0
