"""External outcomes stay separate from the local acceptance decision."""

import json
from dataclasses import replace
from pathlib import Path

from scripts.agents import feedback, registry
from scripts.agents import task_harness as h
from scripts.agents import worktrees as wt
from scripts.agents.work_orders import TaskState
from tests.python import test_agent_delivery as fixtures

commit = fixtures.commit
gate = fixtures.gate


def invoke(repo, *args):
    return h.main(["--repo", str(repo), *args])


def test_external_observations(tmp_path, gate, capsys):
    sha = commit(tmp_path, "new", extra=True)
    gate.status = "SKIPPED"
    with registry.registry(tmp_path) as states:
        states["work"] = TaskState("work", "", [gate])
    args = ["outcome", "work", "--result", "defect"]
    assert invoke(tmp_path, *args) == 1
    assert invoke(tmp_path, *args, "--commit", gate.base) == 1
    assert invoke(tmp_path, *args, "--commit", sha, "--cost", "2", "--minutes", "3") == 0
    assert invoke(tmp_path, "outcome", "work", "--commit", sha, "--result", "reverted") == 0
    stored = registry.snapshot(tmp_path)["work"].gate(1)
    assert stored.status == "SKIPPED" and not stored.approval and stored.commit == sha
    assert (stored.cost, stored.minutes) == (2, 3)
    assert (
        invoke(
            tmp_path, "outcome", "work", "--commit", sha, "--result", "clean", "--minutes", "nan"
        )
        == 1
    )
    assert invoke(tmp_path, "feedback") == 0
    report = json.loads(capsys.readouterr().out)
    assert report["unknown"] == 0 and report["delivered"] == 1
    assert report["regression_candidates"][0]["outcome"] == "reverted"
    assert not report["assignments"][0]["accepted"]
    assert invoke(tmp_path, "feedback", "--events") == 0
    records = json.loads(capsys.readouterr().out)
    assert [e["observation"] for e in records if "observation" in e] == ["defect", "reverted"]
    assert len([e for e in records if e["kind"] == "delivery"]) == 1
    assert invoke(tmp_path, "dashboard") == 0
    html = Path(capsys.readouterr().out.strip()).read_text()
    assert "work/1 · reverted" in html and "2.50" not in html and "2.00 (n=1)" in html
    assert invoke(tmp_path, "reopen", "work") == 1


def test_worker_only_and_missing_branch(tmp_path, gate, capsys):
    sha = commit(tmp_path, "new")
    with registry.registry(tmp_path) as states:
        states["job"] = TaskState(
            "job", "", [replace(gate, status="SKIPPED", digest="", submitted=0)]
        )
    assert invoke(tmp_path, "feedback") == 0
    row = json.loads(capsys.readouterr().out)["assignments"][0]
    assert row["source"] == "worker" and row["commit"] == sha and row["outcome"] is None
    wt.git(tmp_path, "branch", "-D", gate.branch)
    assert invoke(tmp_path, "feedback") == 0
    assert json.loads(capsys.readouterr().out)["assignments"][0] == row
    assert invoke(tmp_path, "outcome", "job", "--result", "clean", "--commit", gate.base) == 1
    assert invoke(tmp_path, "outcome", "job", "--result", "clean", "--commit", sha) == 0


def test_gate_history_across_worktrees(tmp_path, gate, capsys, monkeypatch):
    monkeypatch.setenv("FUND_AGENT_REASONING", "high")
    assert (
        invoke(
            tmp_path,
            "start",
            "sample",
            "--files",
            "file",
            "--verify",
            "true",
            "--model",
            "fixture",
            "--strategy",
            "solo",
        )
        == 0
    )
    job = json.loads(capsys.readouterr().out)
    worker = Path(job["worktree"])
    for tree in (tmp_path, worker):
        path = tree / ".agents/state/gate_telemetry.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text(
            '{"gate":"test","status":"fail","reason":"private","wait_seconds":2,"run_seconds":3}\ninvalid\n'
        )
    shared = wt.common(worker) / "fund-agents/events.jsonl"
    shared.write_text('{"kind":"builder","seconds":1}\n')
    shared.with_name("gates.jsonl").write_text('{"gate":"test","status":"unknown"}\n')
    assert invoke(worker, "feedback") == 0
    summary = json.loads(capsys.readouterr().out)
    assert (summary["gate_runs"], summary["gate_failures"], summary["invalid_events"]) == (2, 2, 3)
    claim = summary["assignments"][0]
    assert (claim["model"], claim["reasoning"], claim["strategy"]) == ("fixture", "high", "solo")
    assert len(claim["harness"]) == 64
    assert invoke(tmp_path, "feedback", "--events") == 0
    events = json.loads(capsys.readouterr().out)
    assert len(events) == 4 and "private" not in str(events) and job["token"] not in str(events)
    assert [
        e["run_seconds"] for e in events if e["kind"] == "gate" and e.get("task") == "sample"
    ] == [3]
    assert invoke(worker, "release", "sample", "--reason", "retry") == 0
    assert invoke(tmp_path, "start", "sample", "--model", "different") == 0
    assert len({e["branch"] for e in registry.events(tmp_path) if e["kind"] == "assignment"}) == 2


def test_recheck_before_outcome(tmp_path, gate, monkeypatch):
    sha = commit(tmp_path, "new")
    with registry.registry(tmp_path) as states:
        states["job"] = TaskState(
            "job", "", [replace(gate, status="DONE", commit=sha, evidence="verified")]
        )
    args = ["outcome", "job", "--result", "clean", "--commit"]
    assert invoke(tmp_path, *args, gate.base) == 1
    original = feedback._verify

    def drift(*values):
        result = original(*values)
        commit(tmp_path, "changed")
        return result

    monkeypatch.setattr(feedback, "_verify", drift)
    assert invoke(tmp_path, *args, sha) == 1
    assert not registry.snapshot(tmp_path)["job"].gate(1).outcome


def test_deduplicate_mirrored_and_offline_records(tmp_path, gate, capsys):
    log = wt.common(tmp_path) / "fund-agents"
    log.mkdir()
    event = '{"id":"job","gate":"test","status":"pass"}\n'
    (log / "gates.jsonl").write_text(event)
    local = tmp_path / ".agents/state/gate_telemetry.jsonl"
    local.parent.mkdir(parents=True)
    local.write_text(event)
    assert invoke(tmp_path, "feedback") == 0
    assert json.loads(capsys.readouterr().out)["gate_runs"] == 1
    local.unlink()
    assert invoke(tmp_path, "feedback") == 0
    assert json.loads(capsys.readouterr().out)["gate_runs"] == 1


def test_retries_do_not_attribute_prior_failures_to_new_profile(tmp_path, gate):
    with registry.registry(tmp_path, meta={"model": "original"}) as states:
        states["job"] = TaskState(
            "job",
            "",
            [replace(gate, status="PENDING", started=100, token="first", failures=2, repairs=1)],
        )
    with registry.registry(tmp_path, meta={"model": "retry"}) as states:
        states["job"].gates[0] = replace(
            states["job"].gate(1),
            branch="agent/retry",
            token="second",
            status="DONE",
            submitted=1005,
        )
    item = feedback.summary(tmp_path, registry.snapshot(tmp_path))["assignments"][0]
    assert item["model"] is None and item["elapsed"] == 905
    assert item["multiple_claims"] and item["repairs"] == 1 and item["failures"] == 2
    assert [event["model"] for event in registry.events(tmp_path)] == ["original", "retry"]


def test_record_later_reversal_without_changing_outcome(tmp_path, gate):
    with registry.registry(tmp_path) as states:
        states["task"] = TaskState("task", "", [gate])
    states = registry.snapshot(tmp_path)
    report = {
        "tips": {"main": "new"},
        "assignments": [
            dict(task="task", gate=1, commit="abc", source="handoff", branch="main", match="exact")
        ],
    }
    assert feedback.collect(tmp_path, states, report)["regression_candidates"] == []
    report["assignments"][0]["reversal"] = "inverse"
    for _ in range(2):
        found = feedback.collect(tmp_path, states, report)["regression_candidates"]
        assert len(found) == 1 and found[0]["reversal"] == "inverse" and found[0]["outcome"] is None
    assert sum(r["kind"] == "reversal" for r in registry.events(tmp_path)) == 1


def test_dashboard_shows_exact_inverse_separately_from_outcome(tmp_path, gate, capsys):
    delivered = commit(tmp_path, "new", extra=True)
    inverse = commit(tmp_path, "base")
    for outcome, repairs in [("", 0), ("clean", 2), ("reverted", 1)]:
        with registry.registry(tmp_path) as states:
            item = replace(gate, status="SKIPPED", outcome=outcome, repairs=repairs)
            states["job"] = TaskState("job", "", [item])
        assert invoke(tmp_path, "dashboard") == 0
        html = Path(capsys.readouterr().out.strip()).read_text()
        assert html.count("job/1 ·") == 1
        assert f"job/1 · {outcome or 'outcome unknown'}" in html
        assert f"Delivered {delivered}" in html and f"Exact inverse {inverse}" in html
        if repairs:
            assert f"Repair rounds {repairs}" in html
        assert registry.snapshot(tmp_path)["job"].gate(1).outcome == outcome


def test_dashboard_repair_without_delivery_keeps_patch_reference(tmp_path, gate):
    from scripts.agents import review_report

    states = {"job": TaskState("job", "", [replace(gate, repairs=2, digest="<patch>")])}
    summary = feedback.summary(tmp_path, states)
    html = review_report.dashboard(tmp_path, states, summary).read_text()
    assert "Repair rounds 2" in html and "Patch &lt;patch&gt;" in html
    assert "Exact inverse" not in html and "<patch>" not in html
