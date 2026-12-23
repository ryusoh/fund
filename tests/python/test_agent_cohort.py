"""A follow-up cannot silently replace a missing delivery with a newer one."""

import json

import pytest

from scripts.agents import cohort
from tests.python import test_agent_delivery as fixtures

gate = fixtures.gate

WEEK = 604800


def inspection(seq, sha="a", part=1, result="clean", observed=10, **extra):
    return dict(
        kind="inspection",
        sequence=seq,
        task="job",
        number=part,
        commit=sha * 40,
        observed=observed,
        result=result,
        evidence="local note",
        **extra,
    )


def test_frozen_membership_and_latest_baseline():
    events = [
        inspection(1, result="defect"),
        inspection(2),
        inspection(3, "b", result="reverted"),
        inspection(4, "c"),
        inspection(5, part=2, observed=WEEK + 12),
        inspection(6, "b", result="clean", observed=WEEK + 11),
    ]
    report = cohort.compare(events, 3, WEEK + 13)
    assert report["through"] == 3 and report["commits"] == 2
    assert report["baseline"] == {"clean": 1, "reverted": 1}
    assert report["followup"] == {"missing": 1, "clean": 1}
    assert report["new_findings"] == 0 and "local note" not in json.dumps(report)


def test_squash_needs_every_part_and_seven_days_from_last_inspection():
    events = [inspection(1), inspection(2, part=2, observed=20), inspection(3, observed=WEEK + 19)]
    assert cohort.compare(events, 2, WEEK + 19)["followup"] == {"pending": 1}
    events.append(inspection(4, part=2, observed=WEEK + 20))
    result = cohort.compare(events, 2, WEEK + 20)
    assert result["followup"] == {"missing": 1}
    assert result["deliveries"][0]["missing"] == 1
    events.append(inspection(5, observed=WEEK + 20))
    assert cohort.compare(events, 2, WEEK + 20)["followup"] == {"clean": 1}


def test_preserve_findings_before_due_date_and_ignore_future_data():
    events = [
        inspection(1),
        inspection(2, result="defect", observed=30),
        inspection(3, observed=WEEK + 10),
        inspection(4, result="reverted", observed=WEEK + 11),
    ]
    report = cohort.compare(events, 1, WEEK + 10)
    assert report["new_findings"] == 1 and report["followup"] == {"clean": 1}
    assert cohort.compare(events, 1, WEEK + 11)["followup"] == {"reverted": 1}


def test_no_partial_baseline_or_unsubstantiated_clean():
    assigned = dict(
        kind="assignment",
        sequence=1,
        task="job",
        number=2,
        commit="a" * 40,
        status="DONE",
        observed=1,
    )
    events = [
        assigned,
        inspection(2),
        inspection(3, part=2),
        inspection(4, observed=WEEK + 15),
        inspection(5, part=2, observed=WEEK + 15) | {"evidence": " "},
    ]
    assert cohort.compare(events, 2, 20)["incomplete_baselines"] == 1
    assert cohort.compare(events, 2, 20)["incomplete_commits"] == ["a" * 40]
    assert cohort.compare(events, 3, WEEK + 15)["followup"] == {"missing": 1}
    events.append(inspection(6, part=2, result="defect", observed=WEEK + 16))
    assert cohort.compare(events, 3, WEEK + 16)["followup"] == {"defect": 1}


def test_cli_uses_journal_sequence(monkeypatch, capsys):
    monkeypatch.setattr(
        cohort.registry,
        "events",
        lambda repo: [inspection(4), dict(kind="gate", sequence=8, observed=12)],
    )
    cohort.main([])
    assert json.loads(capsys.readouterr().out)["through"] == 8
    cohort.main(["--through", "4"])
    assert json.loads(capsys.readouterr().out)["through"] == 4
    with pytest.raises(SystemExit):
        cohort.main(["--through", "7"])
    monkeypatch.setattr(cohort.registry, "events", lambda repo: [])
    cohort.main([])
    assert json.loads(capsys.readouterr().out)["commits"] == 0


def test_correction_without_inspection_invalidates_prior_evidence():
    correction = dict(
        kind="assignment",
        sequence=3,
        observed=WEEK + 11,
        status="SKIPPED",
        task="job",
        number=1,
        commit="a" * 40,
        outcome="defect",
    )
    events = [inspection(1), inspection(2, observed=WEEK + 10), correction]
    assert cohort.compare(events, 1, WEEK + 11)["followup"] == {"missing": 1}
    assert cohort.compare(events, 3, WEEK + 11)["incomplete_baselines"] == 1
    events.append(inspection(4, result="defect", observed=WEEK + 12))
    assert cohort.compare(events, 1, WEEK + 12)["new_findings"] == 1


def test_unknown_result_does_not_count_as_inspection():
    events = [inspection(1), inspection(2, result="unknown", observed=WEEK + 10)]
    assert cohort.compare(events, 1, WEEK + 10)["followup"] == {"missing": 1}


def test_outcome_command_feeds_baseline_and_weekly_inspection(tmp_path, monkeypatch, gate):
    from dataclasses import replace

    from scripts.agents import task_harness
    from scripts.agents.work_orders import TaskState
    from tests.python.test_agent_delivery import commit

    sha = commit(tmp_path, "new")
    with cohort.registry.registry(tmp_path) as states:
        states["job"] = TaskState("job", "", [replace(gate, status="SKIPPED")])
    cmd = ["--repo", str(tmp_path), "outcome", "job", "--commit", sha, "--result", "clean"]
    assert task_harness.main(cmd) == 0
    events = cohort.registry.events(tmp_path)
    assert cohort.compare(events, events[-1]["sequence"], cohort.time.time())["commits"] == 0
    assert task_harness.main([*cmd, "--evidence", "Replayed initial checks"]) == 0
    events = cohort.registry.events(tmp_path)
    through = events[-1]["sequence"]
    now = cohort.time.time()
    assert cohort.compare(events, through, now)["baseline"] == {"clean": 1}
    monkeypatch.setattr(cohort.time, "time", lambda: now + WEEK + 1)
    assert task_harness.main([*cmd, "--evidence", "Rechecked a week later"]) == 0
    report = cohort.compare(cohort.registry.events(tmp_path), through, cohort.time.time())
    assert report["followup"] == {"clean": 1}


def test_feedback_discovers_uninspected_part_of_external_squash(tmp_path, gate, capsys):
    from dataclasses import replace

    from scripts.agents import task_harness
    from scripts.agents.work_orders import TaskState

    sha = fixtures.commit(tmp_path, "new", extra=True)
    other = replace(
        gate,
        number=2,
        status="SKIPPED",
        files=["other"],
        changed=["other"],
        digest=fixtures.patch_digest(
            fixtures.wt.git(tmp_path, "diff", *fixtures.wt.DIFF, gate.base, sha, "--", "other")
        ),
    )
    with cohort.registry.registry(tmp_path) as states:
        states["job"] = TaskState("job", "", [replace(gate, status="SKIPPED"), other])
    args = ["--repo", str(tmp_path)]
    assert task_harness.main([*args, "feedback"]) == 0
    assert json.loads(capsys.readouterr().out)["delivered"] == 2
    for part in ("1", "2"):
        assert (
            task_harness.main(
                [
                    *args,
                    "outcome",
                    "job",
                    part,
                    "--commit",
                    sha,
                    "--result",
                    "clean",
                    "--evidence",
                    "replayed",
                ]
            )
            == 0
        )
        events = cohort.registry.events(tmp_path)
        report = cohort.compare(events, events[-1]["sequence"], cohort.time.time())
        assert report["incomplete_baselines"] == int(part == "1")
        assert report["commits"] == int(part == "2")


def test_legacy_link_is_conservative_but_failed_attempt_is_not_a_part():
    link = dict(kind="delivery", number=2, task="job", observed=10, sequence=2, commit="a" * 40)
    events = [inspection(1), link, dict(link, kind="assignment", sequence=3, status="FAILED")]
    assert cohort.compare(events, 1, 20)["commits"] == 1
    assert cohort.compare(events, 2, 20)["incomplete_baselines"] == 1
    assert cohort.compare(events, 2, 20)["incomplete_commits"] == ["a" * 40]
    assert cohort.compare(events, 3, 20)["commits"] == 1


def test_archived_feedback_requires_a_verified_replacement(tmp_path, monkeypatch, capsys):
    failed = dict(task="first", number=1, branch="agent/old", commit="a" * 40)
    done = dict(task="job", number=1, branch="agent/new", commit="a" * 40)
    events = [
        dict(failed, kind="delivery", sequence=10, observed=1),
        dict(done, kind="delivery", sequence=20, observed=2),
        dict(done, kind="assignment", sequence=30, observed=3, status="DONE", outcome="clean"),
        inspection(40),
        inspection(50, observed=WEEK + 12),
    ]
    monkeypatch.setattr(cohort.registry, "events", lambda repo: events)
    archive = tmp_path / "feedback.json"
    args = ["--through", "40", "--baseline-feedback", str(archive)]
    old = dict(failed, status="FAILED", multiple_claims=False)
    replacement = dict(done, status="DONE", multiple_claims=False)

    def run(*rows, count=4):
        archive.write_text(json.dumps({"events": count, "assignments": rows}))
        cohort.main(args)
        return json.loads(capsys.readouterr().out)

    assert cohort.compare(events, 40, WEEK + 13)["commits"] == 0
    restored = run(old, replacement)
    assert restored["baseline"] == restored["followup"] == {"clean": 1}
    assert restored["archived_failures"] == ["a" * 40]
    assert "agent/old" not in json.dumps(restored)
    for bad in (
        dict(old, branch="agent/other"),
        dict(old, status="REVIEW"),
        dict(old, number=2),
        dict(old, commit="b" * 40),
        dict(old, multiple_claims=True),
    ):
        assert run(bad, replacement)["commits"] == 0
    assert run(old)["commits"] == 0
    assert run(old, dict(replacement, status="SKIPPED"))["commits"] == 0
    assert run(old, dict(replacement, multiple_claims=True))["commits"] == 0
    assert run(old, replacement, count=3)["commits"] == 1
    with pytest.raises(SystemExit):
        run(old, old, replacement)
    capsys.readouterr()
    assert run(old, replacement, count=2)["commits"] == 0
    assert run(old, dict(replacement, branch="agent/other"))["commits"] == 0
    with pytest.raises(SystemExit):
        run(old, replacement, count=5)
    capsys.readouterr()
    events.insert(2, dict(failed, kind="assignment", sequence=21, observed=2, status="REVIEW"))
    assert run(old, replacement, count=5)["commits"] == 0


def test_archived_feedback_rejects_invalid_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(cohort.registry, "events", lambda repo: [inspection(1)])
    archive = tmp_path / "feedback.json"
    for text in ("{", "[]", "{}", '{"events":1,"assignments":[{}]}'):
        archive.write_text(text)
        with pytest.raises(SystemExit):
            cohort.main(["--through", "1", "--baseline-feedback", str(archive)])
