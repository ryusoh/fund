"""Private dashboard metrics for the shared local gate."""

import json
from pathlib import Path

from scripts.agents import review_report, worktrees
from scripts.agents import task_harness as harness


def test_queue_samples_are_distinct_from_runtime_and_human_review(tmp_path, capsys):
    worktrees.git(tmp_path, "init", "-b", "main")
    shared = tmp_path / ".git/fund-agents/gates.jsonl"
    local = tmp_path / ".agents/state/gate_telemetry.jsonl"
    run = dict(gate="test", status="pass", id="same", wait_seconds=0, run_seconds=2)
    rows = [
        run,
        dict(run, id="second", status="fail", wait_seconds=30, run_seconds=6),
        dict(run, id="third", wait_seconds=90, run_seconds=4),
        dict(gate="test", status="pass"),
        dict(run, id="other", gate="verify", run_seconds=9),
        dict(gate="/private/path", status="pass", reason="private text"),
    ]
    for path, records in [(shared, rows), (local, [run])]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
    for _ in range(2):
        assert harness.main(["--repo", str(tmp_path), "dashboard"]) == 0
        html = Path(capsys.readouterr().out.strip()).read_text()
        assert "Local gate timing" in html
        assert "Mean review minutes</dt><dd>Unmeasured" in html
        assert "Gate failures / runs</dt><dd>1 / 6" in html
        assert "test</th><td>3/4</td><td>2/3</td><td>60.0 s</td><td>2.0 min</td><td>4.0 s" in html
        assert "verify</th><td>1/1</td><td>0/1</td><td>—</td><td>0.0 min</td><td>9.0 s" in html
        assert "/private/path" not in html and "private text" not in html
        assert "Other</th><td>0/1</td>" in html


def test_unusable_timings_are_not_zero_or_queued():
    assert not review_report.gate_timing([{"kind": "assignment"}])
    rows = [
        dict(kind="gate", gate="test", wait_seconds=w, run_seconds=r)
        for w, r in [
            (True, 1),
            (-1, 1),
            (1, None),
            ("3", 3),
            (0, float("inf")),
            (1, -2),
            (10**400, 1),
        ]
    ]
    html = review_report.gate_timing(rows)
    assert "test</th><td>0/7</td>" in html
    assert "0.0 min" not in html and "0.0 s" not in html


def test_p90_requires_ten_pairs_per_gate_and_ranks_elapsed_time_per_run():
    rows = [
        dict(kind="gate", gate="test", wait_seconds=w, run_seconds=11 - w)
        for w in (7, 9, 1, 8, 4, 3, 2, 5, 10, 6)
    ]
    malformed = dict(rows[0], run_seconds=None, reason="private error")
    html = review_report.gate_timing([*rows[:9], malformed, dict(rows[9], gate="verify")])
    assert "test</th><td>9/10</td>" in html
    assert html.count("<td>—</td><td>—</td><td>—</td></tr>") == 2
    assert "private error" not in html

    html = review_report.gate_timing(rows)
    assert "P90 wait</th>" in html and "P90 runtime</th>" in html and "P90 end-to-end</th>" in html
    assert "<td>9.0 s</td><td>9.0 s</td><td>11.0 s</td></tr>" in html

    html = review_report.gate_timing([*rows, dict(rows[0], wait_seconds=11, run_seconds=0)])
    assert "<td>10.0 s</td><td>9.0 s</td><td>11.0 s</td></tr>" in html


def test_p90_includes_unqueued_runs():
    run = dict(kind="gate", gate="test", wait_seconds=0, run_seconds=3)
    html = review_report.gate_timing([run] * 9 + [dict(run, wait_seconds=60)])
    assert "<td>1/10</td><td>60.0 s</td>" in html
    assert "<td>0.0 s</td><td>3.0 s</td><td>3.0 s</td></tr>" in html
