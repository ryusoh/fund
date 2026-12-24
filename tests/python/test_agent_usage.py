"""Job-bound experiment measurements are frozen separately from predictions."""

import json
from pathlib import Path

import pytest

from scripts.agents import usage
from tests.python import test_agent_experiments as original

repo = original.repo
trial = original.trial
run = original.run


def write(path, **fields):
    path.write_text(json.dumps(dict(experiment="pilot", job="0-baseline-0") | fields))
    return ["--usage-receipt", str(path)]


@pytest.mark.parametrize(
    "bad",
    [
        dict(experiment="another"),
        dict(job="0-candidate-0"),
        dict(hidden="prompt"),
        dict(input_tokens=True),
        dict(output_tokens=1.5),
        dict(cached_input_tokens=3),
        dict(cached_input_tokens=3, input_tokens=2),
        dict(estimated_usd=float("nan")),
        dict(billed_usd=float("inf")),
        dict(billed_usd="3"),
        dict(intervention_seconds=-1),
    ],
)
def test_invalid_measurements(tmp_path, bad):
    path = tmp_path / "receipt"
    write(path, **bad)
    with pytest.raises(ValueError):
        usage.read_receipt(path, "pilot", "0-baseline-0")


@pytest.mark.parametrize("raw", ["[]", '{"job":"old","job":"0-baseline-0","experiment":"pilot"}'])
def test_ambiguous_receipt(tmp_path, raw):
    path = tmp_path / "receipt"
    path.write_text(raw)
    with pytest.raises(ValueError):
        usage.read_receipt(path, "pilot", "0-baseline-0")


def test_receipt_validation_precedes_freeze(repo, trial):
    trial(*original.CREATE[1:])
    job = trial("next", "pilot")
    path = repo / "usage"
    options = write(path, intervention_seconds=0, billed_usd=0)
    assert run(repo, "experiment", "next", "pilot", *options) == 1
    assert run(repo, "experiment", "cycle", "pilot", *options) == 1
    submit = ["experiment", "submit", "pilot", "--job", job["job"]]
    for flag in ("--cost", "--minutes"):
        assert run(repo, *submit, flag, "0", *options) == 1
    write(path, job="0-candidate-0")
    assert run(repo, *submit, *options) == 1
    assert trial("next", "pilot") == job


def test_partial_samples_and_estimate_only(repo, trial):
    job = trial("cycle", *original.CREATE[2:])
    path = repo / "usage"
    options = write(
        path,
        input_tokens=51,
        cached_input_tokens=10,
        output_tokens=12,
        intervention_seconds=15,
        estimated_usd=0.02,
        billed_usd=None,
    )
    trial("submit", "pilot", "--job", job["job"], *options)
    for i in range(1, 6):
        job = trial("next", "pilot")
        args = ["cycle", "pilot", "--job", job["job"]]
        if i == 1:
            report = trial(*args, "--cost", "0.03", "--minutes", "1")
        else:
            write(path, job=job["job"], intervention_seconds=0, billed_usd=0.25, estimated_usd=0)
            report = trial(*args, *options)
    path.unlink()
    assert trial("score", "pilot") == report
    row = report["scores"][0]
    assert row["minutes"] == 0.25 and row["cost"] is None
    assert row["usage"]["input_tokens"] == 51 and row["usage"]["cached_input_tokens"] == 10
    assert report["totals"]["baseline"]["cost"] is None
    assert report["effects"]["cost"]["n"] == 0
    assert report["totals"]["candidate"]["cost"] == 0.75
    assert report["totals"]["candidate"]["minutes"] == 0
    baseline = report["usage"]["baseline"]
    assert baseline["billed_usd"] == {"samples": 2, "total": None}
    assert baseline["intervention_seconds"] == {"samples": 3, "total": 75}
    assert baseline["estimated_usd"] == {"samples": 2, "total": None}
    assert report["usage"]["candidate"]["estimated_usd"] == {"samples": 3, "total": 0}
    assert report["usage"]["candidate"]["input_tokens"] == {"samples": 0, "total": None}


def test_receipt_replay_checks_frozen_measurements(repo, trial):
    trial(*original.CREATE[1:])
    job = trial("next", "pilot")
    receipt = write(repo / "usage", estimated_usd=1)
    trial("submit", "pilot", "--job", job["job"], *receipt)
    path = Path(job["workspace"]).parent / "submission-0.json"
    record = json.loads(path.read_text())
    assert record["minutes"] is None
    for edit in ({"cost": 1}, {"minutes": 0}, {"usage": {}}):
        path.write_text(json.dumps(record | edit))
        assert run(repo, "experiment", "next", "pilot") == 1


@pytest.mark.parametrize("action", ["submit", "cycle"])
def test_repeated_receipts_leave_current_job_open(repo, trial, action):
    job = trial("cycle", *original.CREATE[2:])
    first = write(repo / "first", billed_usd=1)
    second = write(repo / "second", billed_usd=2)
    args = ["experiment", action, "pilot", "--job", job["job"]]
    assert run(repo, *args, *first, *second) == 1
    assert trial("next", "pilot") == job
    assert not (Path(job["workspace"]).parent / "submission-0.json").exists()
