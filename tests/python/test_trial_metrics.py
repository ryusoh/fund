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


def test_shared_history_survives_checkout_removal(tmp_path, monkeypatch, capsys):
    primary = tmp_path / "main"
    primary.mkdir()
    trial.wt.git(primary, "init", "-q", "-b", "main")
    trial.wt.git(primary, "config", "user.name", "Fixture")
    trial.wt.git(primary, "config", "user.email", "fixture@example.invalid")
    trial.wt.git(primary, "commit", "--allow-empty", "-qm", "base")
    worker = tmp_path / "worker"
    trial.wt.git(primary, "worktree", "add", "--detach", str(worker))
    monkeypatch.chdir(worker)
    folder = worker / "scratch/history/pilot"
    folder.mkdir(parents=True)
    inputs(folder, monkeypatch)
    monkeypatch.setattr(trial.isolated, "identity", lambda name: "tools")
    assert trial.execute(["compare", "pilot", "--checker", "tools", "--model", "host"]) == 0
    capsys.readouterr()
    monkeypatch.chdir(primary)
    folder.rename(tmp_path / "saved")
    trial.wt.git(primary, "worktree", "remove", str(worker))
    assert trial.execute(["summarize", "pilot"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["arms"]["team"]["passed"] == [3, 3]
    shared = trial.wt.common(primary) / "fund-agents" / "history" / "pilot"
    assert sorted(f.name for f in shared.iterdir()) == ["results.json", "submissions.json"]
    assert all(f.stat().st_mode & 0o077 == 0 for f in shared.iterdir())
    assert all("original" not in f.read_text() for f in shared.iterdir())
    assert trial.execute(["summarize", "pilot"]) == 0
    archived = metrics.load(shared)
    metrics.retain(shared, archived)
    with pytest.raises(ValueError, match="changed"):
        metrics.retain(shared, [dict(r, follow_up=True) for r in archived])
    assert metrics.load(shared) == archived
    local = primary / "scratch/history/pilot"
    local.parent.mkdir(parents=True)
    (tmp_path / "saved").rename(local)
    assert trial.execute(["summarize", "pilot"]) == 0
    scores = json.loads((local / "results.json").read_text())
    scores[0]["follow_up"] = True
    (local / "results.json").write_text(json.dumps(scores))
    with pytest.raises(ValueError, match="conflict"):
        trial.execute(["summarize", "pilot"])
    (local / "results.json").unlink()
    with pytest.raises(FileNotFoundError):
        trial.execute(["summarize", "pilot"])


def test_per_case_repeatability(tmp_path, monkeypatch):
    inputs(tmp_path, monkeypatch)
    rows = trial.compare(tmp_path, "tools", "host")
    other = copy.deepcopy(rows)
    for row in other:
        row["run"] = "second"
        row["started"] += 1
    for row in [rows[0], other[0]]:
        row["checks"]["scan.py"] = False
        row["passed"] -= 1
    other[0]["checks"]["snippets.py"] = False
    other[0]["passed"] -= 1
    report = metrics.report([rows, other], trial.ARMS, list(trial.CHECKS))
    assert report["arms"]["plain"]["passed_at_least_once"] == [2, 3]
    assert report["arms"]["plain"]["passed_every_time"] == [1, 3]
    assert report["arms"]["team"]["passed_every_time"] == [3, 3]
