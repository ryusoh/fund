"""Contract, restart and live event tests using real Git worktrees and local fixtures."""

import json
import subprocess
import time
from dataclasses import replace
from pathlib import Path

import pytest

from scripts.agents import findings, isolated, lifecycle, progress, registry, review, worktrees
from scripts.agents import task_harness as h
from scripts.agents.work_orders import GateItem
from tests.python import test_agent_execution as fixtures

plan = fixtures.plan
RUN = [*fixtures.RUN, "--limit", "1"]
ITEM = dict(
    severity="high",
    category="correctness",
    file="a1.txt",
    line=1,
    problem="<unsafe>",
    expected="fixed",
    regression_test="grep fixed a1.txt",
)
PATCH = b"diff --git a/a1.txt b/a1.txt\n--- a/a1.txt\n+++ b/a1.txt\n@@ -1 +1,2 @@\n+++ b/other\n+fixed\n"


def example():
    return GateItem(1, "Example", ["a1.txt"], "true", "", digest="first", changed=["a1.txt"])


@pytest.mark.parametrize(
    "bad",
    [
        {},
        dict(ITEM, severity="severe"),
        dict(ITEM, problem=" "),
        dict(ITEM, line=True),
        dict(ITEM, file="other"),
        dict(ITEM, line=3),
        dict(ITEM, file="../a1.txt"),
        dict(ITEM, extra=True),
    ],
)
def test_bad_finding_rejects_entire_batch(bad):
    g = example()
    with pytest.raises(findings.InvalidOutput):
        findings.record(g, PATCH, "repair", [ITEM, bad])
    assert not g.findings


def test_repair_needs_fresh_pass():
    g = example()
    for bad in ([], None, [ITEM] * 51):
        with pytest.raises(findings.InvalidOutput):
            findings.record(g, PATCH, "repair", bad)
    with pytest.raises(findings.InvalidOutput):
        findings.record(replace(g, changed=[]), PATCH, "repair", [ITEM])
    findings.record(g, PATCH, "repair", [ITEM, dict(ITEM, expected=" fixed "), dict(ITEM, line=2)])
    assert len(g.findings) == 2
    assert "grep fixed" in review.brief(g)
    with pytest.raises(ValueError, match="Open review"):
        review.ready(g)
    with pytest.raises(findings.InvalidOutput):
        findings.record(g, PATCH, "pass", [])
    g.digest = "second"
    with pytest.raises(findings.InvalidOutput):
        findings.record(g, PATCH, "pass", [ITEM])
    findings.record(g, PATCH, "repair", [ITEM])
    assert len(g.findings) == 2
    with pytest.raises(findings.InvalidOutput):
        findings.record(g, PATCH, "pass", [])
    g.digest = "third"
    findings.record(g, PATCH, "pass", [])
    assert not findings.pending(g)


def test_repair_then_review(plan, monkeypatch):
    with h.registry(plan) as states:
        states["demo"].gates = states["demo"].gates[:1]
    builds = []
    reviews = []

    def adapter(image, job, check=False):
        if check:
            return b""
        if image == "worker":
            builds.append(job["prompt"])
            return json.dumps(
                {"files": {"a1.txt": "bad" if len(builds) == 1 else "fixed"}}
            ).encode()
        reviews.append(job)
        return json.dumps(
            dict(
                digest=job["digest"],
                result="repair" if len(reviews) == 1 else "pass",
                reason="checked",
                findings=[ITEM, ITEM] if len(reviews) == 1 else [],
            )
        ).encode()

    monkeypatch.setattr(isolated, "run", adapter)
    assert h.main(RUN) == 0
    assert "Open findings" in builds[1] and "<unsafe>" in builds[1]
    assert len(reviews[1]["open_findings"]) == 1
    gate = registry.snapshot(plan)["demo"].gate(1)
    assert gate.findings == [
        dict(
            ITEM, opened=reviews[0]["digest"], rejected=[reviews[0]["digest"]], resolved=gate.digest
        )
    ]
    review.ready(gate)
    html = worktrees.patch_path(plan, gate).with_suffix(".html").read_text()
    assert "&lt;unsafe&gt;" in html and "<unsafe>" not in html
    assert any(e.get("resolved_findings") == 1 for e in registry.events(plan))


def test_invalid_reviewer_pauses_and_rechecks_without_rebuilding(plan, monkeypatch, capsys):
    with h.registry(plan) as states:
        states["demo"].gates = states["demo"].gates[:1]
    count = []

    def adapter(image, job, check=False):
        if check:
            return b""
        if image == "worker":
            count.append(job)
            return b'{"files":{"a1.txt":"fixed"}}'
        return json.dumps(
            dict(
                digest=job["digest"], result="pass", reason="ok", findings=[ITEM] if invalid else []
            )
        ).encode()

    invalid = True
    monkeypatch.setattr(isolated, "run", adapter)
    assert h.main(RUN) == 1
    capsys.readouterr()
    assert h.main(["status"]) == 0
    row = json.loads(capsys.readouterr().out)[0]
    assert row["mode"] == "invalid-output" and "review" in row["next"]
    gate = registry.snapshot(plan)["demo"].gate(1)
    assert not gate.reviewer and not gate.session and not gate.findings
    assert h.main(["session"]) == 0
    assert "invalid-output" in capsys.readouterr().out
    invalid = False
    assert h.main(RUN) == 0 and len(count) == 1
    assert not registry.pauses(plan)


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (PermissionError(), "permission"),
        (subprocess.TimeoutExpired("docker", 1), "timeout"),
        (lifecycle.Stale(), "stale"),
        (OSError(), "environment"),
        (ValueError(), "guard"),
        (findings.InvalidOutput(), "invalid-output"),
    ],
)
def test_failure_advice(exc, kind):
    assert lifecycle.recovery("build", exc)["category"] == kind


def test_environment_failure_preserves_budget(plan, monkeypatch):
    def adapter(*args):
        raise subprocess.TimeoutExpired("worker", 1)

    monkeypatch.setattr(isolated, "run", adapter)
    assert h.main(RUN) == 1
    gate = registry.snapshot(plan)["demo"].gate(1)
    assert gate.attempts == gate.repairs == 0
    assert registry.pauses(plan)[gate.branch]["category"] == "timeout"


def test_replay_command_failure_is_not_a_test_rejection(plan, monkeypatch):
    def adapter(image, job, check=False):
        return b"" if check else b'{"files":{"a1.txt":"fixed"}}'

    def fail(*args):
        raise subprocess.CalledProcessError(1, "git")

    monkeypatch.setattr(isolated, "run", adapter)
    monkeypatch.setattr(review, "replay", fail)
    assert h.main(RUN) == 1
    gate = registry.snapshot(plan)["demo"].gate(1)
    assert gate.pending_check and gate.attempts == 1 and not gate.repairs
    assert registry.pauses(plan)[gate.branch]["phase"] == "check"


def test_routing_is_advisory():
    g = example()
    assert lifecycle.route(g, "Waiting for [2]")[0] == "wait"
    g.status = "IN_PROGRESS"
    assert lifecycle.route(g)[0] == "expired"
    g.expires = int(time.time()) + 600
    assert lifecycle.route(g)[0] == "repair"
    assert lifecycle.route(replace(g, digest=""))[0] == "build"
    assert lifecycle.route(replace(g, builder_image="a", attempts=3))[0] == "escalate"
    g.pending_check = "new"
    assert lifecycle.route(g)[0] == "check"
    g.status = "REVIEW"
    assert lifecycle.route(g)[0] == "review"
    g.reviewer = "qa"
    assert lifecycle.route(g)[0] == "hold"
    g.risk = review.risk("a1.txt")
    assert lifecycle.route(g)[0] == "integrate"
    g.tag = "visual"
    assert lifecycle.route(g)[0] == "hold"
    assert lifecycle.route(replace(g, status="ESCALATED"))[0] == "escalate"


def test_watch_emits_once_per_change_and_escapes(plan, monkeypatch, capsys):
    path = plan / ".git/fund-agents/progress.html"
    ticks = []
    with h.registry(plan) as states:
        gate = states["demo"].gate(1)
        gate.title = "<evil>"
        gate.token = "hidden-token"
        gate.started = int(time.time())
        gate.branch = "test"
        gate.status = "IN_PROGRESS"
        gate.expires = gate.started + 500
        states["demo"].gate(2).status = "SKIPPED"

    def tick(seconds):
        ticks.append(path.read_text())
        if len(ticks) == 2:
            with h.registry(plan) as states:
                states["demo"].gate(1).status = "DONE"
        if len(ticks) == 3:
            raise KeyboardInterrupt

    monkeypatch.setattr(progress.time, "sleep", tick)
    capsys.readouterr()
    assert h.main(["dashboard", "--watch"]) == 0
    output = capsys.readouterr().out
    assert "hidden-token" not in output
    assert [json.loads(s)["mode"] for s in output.splitlines()] == ["build", "observe"]
    assert "&lt;evil&gt;" in ticks[0] and 'http-equiv="refresh"' in ticks[0]
    assert "No open assignments" in ticks[-1]
    assert path.stat().st_mode & 0o077 == 0


def test_manual_verdict(plan, capsys):
    assert h.main(["start", "demo", "--owner", "builder"]) == 0
    g = registry.snapshot(plan)["demo"].gate(1)
    (Path(g.worktree) / "a1.txt").write_text("fixed\n")
    assert (
        h.main(["handoff", "demo", "--token", g.token, "--check", "grep", "fixed", "a1.txt"]) == 0
    )
    digest = registry.snapshot(plan)["demo"].gate(1).digest
    vote = [
        "verdict",
        "demo",
        "--digest",
        digest,
        "--reviewer",
        "independent",
        "--reason",
        "incomplete",
        "--result",
        "repair",
        "--findings",
    ]
    assert h.main([*vote, json.dumps([dict(ITEM, line=2)])]) == 1
    assert h.main([*vote, json.dumps([ITEM])]) == 0
    capsys.readouterr()
    assert h.main(["render-worker-prompt", "demo"]) == 0
    assert "Open findings" in capsys.readouterr().out


def test_quoted_git_paths():
    filename = "café.txt"
    patch = PATCH.replace(b"+++ b/a1.txt", br'+++ "b/caf\303\251.txt"')
    g = replace(example(), changed=[filename])
    findings.record(g, patch, "repair", [dict(ITEM, file=filename)])
    assert findings.pending(g)[0]["file"] == filename


def test_new_review_controls_require_human_signoff():
    for path in ["scripts/agents/findings.py", "scripts/agents/lifecycle.py"]:
        assert not review.nonvisual(path)
        assert review.needs_human([path])


def test_session_distinguishes_review_prs_from_worker_handoffs(plan, capsys):
    capsys.readouterr()
    assert h.main(["session"]) == 0
    context = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert "No implicit publication" not in context
    assert "Workers hand off locally" in context
    assert "review PRs to ryusoh/fund without re-asking" in context
    assert "local-only" in context
