"""Exercise delivery attribution against disposable Git history."""

import json
from dataclasses import replace

import pytest

from scripts.agents import task_harness as harness
from scripts.agents import worktrees as wt
from scripts.agents.review import patch_digest
from scripts.agents.work_orders import GateItem, TaskState


def commit(repo, value, extra=False):
    (repo / "file").write_text(value)
    if extra:
        (repo / "other").write_text("more")
    wt.git(repo, "add", "file", *(["other"] if extra else []))
    wt.git(repo, "commit", "-qm", "fixture")
    return wt.ref(repo, "HEAD")


@pytest.fixture
def gate(tmp_path):
    wt.git(tmp_path, "init", "-q", "-b", "main")
    wt.git(tmp_path, "config", "user.name", "Fixture")
    wt.git(tmp_path, "config", "user.email", "fixture@example.invalid")
    base = commit(tmp_path, "base")
    wt.git(tmp_path, "switch", "-qc", "agent/sample")
    head = commit(tmp_path, "new")
    digest = patch_digest(wt.git(tmp_path, "diff", *wt.DIFF, base, head))
    wt.git(tmp_path, "switch", "-q", "main")
    return GateItem(
        1,
        "sample",
        ["file"],
        "test -f file",
        "",
        status="REVIEW",
        started=100,
        submitted=160,
        base=base,
        digest=digest,
        changed=["file"],
        branch="agent/sample",
    )


def run(repo, capsys, *gates):
    with harness.registry(repo) as states:
        states["work"] = TaskState("work", "", list(gates))
    assert harness.main(["--repo", str(repo), "delivery"]) == 0
    return json.loads(capsys.readouterr().out)


def test_combined_squash_is_evidence_only(tmp_path, gate, capsys):
    sha = commit(tmp_path, "new", extra=True)
    skipped = replace(gate, number=2, status="SKIPPED", digest="", changed=[], submitted=0)
    report = run(tmp_path, capsys, gate, skipped)
    assert report["distinct_commits"] == 1 and report["accepted"] == 0
    assert report["handoffs"] == 1 and report["median_handoff_seconds"] == 60
    a, b = report["assignments"]
    assert a["commit"] == b["commit"] == sha
    assert a["source"] == "handoff" and b["source"] == "worker"
    assert a["handoff_to_commit_seconds"] > 0 and b["handoff_to_commit_seconds"] is None
    with harness.registry(tmp_path) as states:
        assert states["work"].gates == [gate, skipped]
    assert harness.main(["--repo", str(tmp_path), "dashboard"]) == 0
    evidence = tmp_path / ".git/fund-agents/delivery.json"
    assert json.loads(evidence.read_text()) == report
    assert evidence.stat().st_mode & 0o077 == 0


def test_absent_and_invalid_evidence(tmp_path, gate, capsys):
    commit(tmp_path, "edited")
    report = run(
        tmp_path,
        capsys,
        replace(gate, submitted=50),
        replace(gate, number=2, base="0" * 40, started=0),
        replace(gate, number=3, status="SKIPPED", branch="agent/missing", digest=""),
        replace(gate, number=4, status="IN_PROGRESS", digest="", submitted=0),
    )
    assert [r["match"] for r in report["assignments"]] == [
        "unmatched",
        "unavailable",
        "unavailable",
        "unsubmitted",
    ]
    assert report["median_handoff_seconds"] is None
    assert report["distinct_commits"] == 0


def test_ambiguous_reapplication(tmp_path, gate, capsys):
    commit(tmp_path, "new")
    commit(tmp_path, "base")
    commit(tmp_path, "new")
    row = run(tmp_path, capsys, gate)["assignments"][0]
    assert row["match"] == "ambiguous" and row["commit"] is None


def test_bounded_history_and_empty_scope(tmp_path, gate, capsys, monkeypatch):
    from scripts.agents import delivery

    monkeypatch.setattr(delivery, "LIMIT", 0)
    commit(tmp_path, "new")
    report = run(
        tmp_path,
        capsys,
        gate,
        replace(gate, number=2, changed=[]),
        replace(gate, number=3, status="SKIPPED", digest="", files=["other"]),
    )
    assert [r["match"] for r in report["assignments"]] == [
        "truncated",
        "unavailable",
        "unavailable",
    ]


def test_failed_checkpoint_is_not_a_handoff(tmp_path, gate, monkeypatch):
    import subprocess
    import time

    from scripts.agents import coordinator, delivery

    pending = replace(
        gate,
        status="IN_PROGRESS",
        submitted=0,
        digest="",
        changed=[],
        pending_check=gate.digest,
        expires=int(time.time()) + 120,
        token="fixture",
    )
    with harness.registry(tmp_path) as states:
        states["work"] = TaskState("work", "", [pending])

    def reject(args):
        raise subprocess.CalledProcessError(1, args.check)

    monkeypatch.setattr(harness, "handoff", reject)
    coordinator.check_patch(tmp_path, "work", pending)
    with harness.registry(tmp_path) as states:
        current = states["work"].gate(1)
        assert current.digest == gate.digest and not current.pending_check
        report = delivery.measure(tmp_path, states)
    assert report["handoffs"] == 0
    assert report["assignments"][0]["match"] == "unsubmitted"


def test_failed_repair_preserves_last_submission(tmp_path, gate, capsys):
    sha = commit(tmp_path, "new")
    patch = wt.git(tmp_path, "diff", *wt.DIFF, gate.base, sha)
    repair = replace(
        gate, token="managed", checker="fixture", digest="a" * 64, status="IN_PROGRESS"
    )
    saved = wt.patch_path(tmp_path, repair)
    saved.parent.mkdir(exist_ok=True)
    saved.write_bytes(patch)
    report = run(tmp_path, capsys, repair)
    assert report["handoffs"] == 1
    assert report["assignments"][0]["commit"] == sha
