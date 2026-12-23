"""Evidence integrity and denominators for repeated historical agent trials."""

import copy
import json
import subprocess

import pytest

from scripts.agents import history_trials as trial
from scripts.agents import trial_metrics as metrics


def inputs(tmp_path, monkeypatch):
    files = {name: "original" for name in trial.CHECKS}
    for arm in trial.ARMS:
        d = tmp_path / arm
        d.mkdir()
        (d / "start").write_text("100.7")
        (d / "review-end").write_text("125")
    monkeypatch.setattr(
        trial,
        "collect",
        lambda d, arm: (
            files.copy(),
            110,
            {k: (int(arm == "team" and k == "scan.py"), 0) for k in files},
        ),
    )
    monkeypatch.setattr(trial, "grade", lambda *a: dict.fromkeys(files, True))
    monkeypatch.setattr(trial, "follow_up", lambda *a: False)
    return files


def test_frozen_before_grading(tmp_path, monkeypatch):
    files = inputs(tmp_path, monkeypatch)
    with monkeypatch.context() as m:

        def fail(*args):
            raise subprocess.TimeoutExpired("docker", 120)

        m.setattr(trial, "grade", fail)
        with pytest.raises(subprocess.TimeoutExpired):
            trial.compare(tmp_path, "checker")
    assert not (tmp_path / "results.json").exists()
    files["scan.py"] = "another answer"
    with pytest.raises(ValueError, match="changed"):
        trial.compare(tmp_path, "checker")
    files["scan.py"] = "original"
    rows = trial.compare(tmp_path, "checker")
    assert rows[-1]["build_seconds"] == 9.3
    assert rows[-1]["elapsed_seconds"] == 24.3
    assert rows[-1]["checks"]["scan.py"]
    assert rows[-1]["attempts"]["scan.py"] == {"repairs": 1, "failed_checks": 0}
    assert trial.compare(tmp_path, "checker") == rows
    with pytest.raises(ValueError, match="changed"):
        trial.compare(tmp_path, "another checker")
    monkeypatch.setattr(trial, "follow_up", lambda *a: True)
    with pytest.raises(ValueError, match="changed"):
        trial.compare(tmp_path, "checker")
    assert json.loads((tmp_path / "results.json").read_text()) == rows


def test_paired_report(tmp_path, monkeypatch):
    inputs(tmp_path, monkeypatch)
    rows = trial.compare(tmp_path, "tools", "agent-a", [1, 2, 3])
    other = copy.deepcopy(rows)
    for row in other:
        row["run"] = "other"
        row["cost_usd"] = None
        for key in ("started", "submitted", "finished"):
            row[key] += 1000
    other[-1]["checks"]["scan.py"] = False
    other[-1]["passed"] -= 1
    other[1]["attempts"]["snippets.py"]["failed_checks"] = 1
    summary = metrics.report([rows, other], trial.ARMS, list(trial.CHECKS))
    assert summary["runs"] == 2
    assert summary["versus_plain"]["team"] == {"gained": 0, "lost": 1, "tied": 5}
    assert summary["arms"]["team"]["median_review_gap_seconds"] == 15
    plain, solo, team = [summary["arms"][arm] for arm in trial.ARMS]
    assert plain["first_pass"] is None
    assert solo["first_pass"] == [5, 6]
    assert team["first_pass"] == [4, 6]
    assert team["after_repair"] == [1, 2]
    assert team["passed"] == [5, 6]
    assert team["all_cases_passed"] == [1, 2]
    assert team["follow_up"] == [0, 2]
    assert team["cases"]["scan.py"] == [1, 2]
    assert team["cost_samples"] == 1 and team["cost_per_pass_usd"] is None
    assert plain["after_repair"] is None
    assert (
        metrics.report([rows], trial.ARMS, list(trial.CHECKS))["arms"]["team"]["cost_per_pass_usd"]
        == 1
    )
    for invalid in [rows, other[:-1], [], list(reversed(other))]:
        with pytest.raises(ValueError):
            metrics.report([rows, invalid], trial.ARMS, list(trial.CHECKS))
    for key, value in [
        ("model", "new"),
        ("checker", "new"),
        ("suite", "new"),
        ("passed", 0),
        ("checks", {}),
        ("cost_usd", -1),
        ("elapsed_seconds", float('nan')),
    ]:
        broken = copy.deepcopy(other)
        broken[0][key] = value
        with pytest.raises(ValueError):
            metrics.report([rows, broken], trial.ARMS, list(trial.CHECKS))


def test_summary_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "scratch/history/one"
    folder.mkdir(parents=True)
    inputs(folder, monkeypatch)
    trial.compare(folder, "tools")
    assert trial.execute(["summarize", "one"]) == 0
    assert json.loads(capsys.readouterr().out)["runs"] == 1
    with pytest.raises(ValueError):
        trial.execute(["summarize", "one", "--include", "../two"])
    with pytest.raises(ValueError):
        trial.execute(["summarize", "one", "--include", "one"])


@pytest.mark.parametrize("bad", ["nan", "inf", "111"])
def test_bad_start(tmp_path, monkeypatch, bad):
    inputs(tmp_path, monkeypatch)
    (tmp_path / "team/start").write_text(bad)
    with pytest.raises(ValueError):
        trial.compare(tmp_path, "tools")


def test_summary_refuses_inconsistent_metadata(tmp_path, monkeypatch):
    inputs(tmp_path, monkeypatch)
    rows = trial.compare(tmp_path, "tools")
    assert metrics.load(tmp_path) == rows
    (tmp_path / "submissions.json").write_text("[]")
    with pytest.raises(ValueError, match="metadata"):
        metrics.load(tmp_path)
    (tmp_path / "results.json").write_text('[{"arm":"plain"}]')
    with pytest.raises(ValueError, match="legacy"):
        metrics.load(tmp_path)
    with pytest.raises(ValueError, match="legacy"):
        metrics.report([[{"arm": "plain"}]], trial.ARMS, list(trial.CHECKS))


def test_invalid_metadata_or_options(tmp_path, monkeypatch):
    inputs(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="cost"):
        trial.compare(tmp_path, "tools", "model", [0, -1, 2])
    for argv in [["team", "one", "--model", "x"], ["compare", "one", "--include", "two"]]:
        with pytest.raises(SystemExit):
            trial.execute(argv)
    monkeypatch.setattr(trial, "collect", lambda d, arm: ({}, 110, {}))
    with pytest.raises(ValueError, match="Incomplete"):
        trial.compare(tmp_path, "tools")


@pytest.mark.parametrize("arm", trial.ARMS)
def test_renamed_regrade_is_not_a_new_trial(tmp_path, monkeypatch, arm):
    inputs(tmp_path, monkeypatch)
    rows = trial.compare(tmp_path, "tools", "agent-a")
    other = copy.deepcopy(rows)
    for row in other:
        row["run"] = "regraded"
        if row["arm"] != arm:
            for key in ("started", "submitted", "finished"):
                row[key] += 1000
    with pytest.raises(ValueError, match="Reused"):
        metrics.report([rows, other], trial.ARMS, list(trial.CHECKS))
