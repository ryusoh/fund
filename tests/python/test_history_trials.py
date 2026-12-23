"""Host-run benchmark contract. No Docker, network, real agents or deep history needed."""

import json
import subprocess
from pathlib import Path

import pytest

from scripts.agents import history_trials as trial
from scripts.agents import task_harness as h


def test_extraction_and_scoring(tmp_path, monkeypatch):
    names = [
        "tracked_tickers",
        "_coerce_value_for_type",
        "normalize_whitespace",
        "_truncate_around_query",
        "_fallback_char_window_snippets",
        "_snap_to_word_boundary_left",
        "_snap_to_word_boundary_right",
    ]
    fake = "\n".join(f"def {n}(): return 0" for n in names)
    monkeypatch.setattr(trial.wt, "git", lambda *a: fake.encode())
    files = trial.sources(tmp_path, True)
    assert set(files) == set(trial.CHECKS)
    assert "import math" in files["numbers_case.py"]
    assert "def _truncate_around_query" in files["snippets.py"]

    def fail(*a):
        raise subprocess.CalledProcessError(code, "docker")

    monkeypatch.setattr(trial.isolated, "run", fail)
    code = 1
    assert not any(trial.grade("tool", files).values())
    assert not trial.follow_up("tool", files)
    code = 125
    with pytest.raises(subprocess.CalledProcessError):
        trial.grade("tool", files)
    with pytest.raises(subprocess.CalledProcessError):
        trial.follow_up("tool", files)


def test_compare(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(trial.isolated, "identity", lambda name: "tool")
    monkeypatch.setattr(trial, "token_hex", lambda size: "fixture")
    monkeypatch.setattr(
        trial, "sources", lambda repo, fixed: {name: f"fixed={fixed}\n" for name in trial.CHECKS}
    )

    def run(image, job, check):
        assert check and image == "tool"
        if "False" in next(iter(job["files"].values())):
            raise subprocess.CalledProcessError(1, "python")
        return b"\nchecks-complete-fixture\n"

    monkeypatch.setattr(trial.isolated, "run", run)
    opts = ["test", "--checker", "local"]
    assert h.main(["history", "compare", *opts]) == 1
    assert not h.main(["history", "calibrate", *opts])
    with pytest.raises(SystemExit):
        trial.execute(["plain", "../escape"])
    with pytest.raises(SystemExit):
        trial.execute(["compare", "test"])
    root = Path.cwd() / "scratch/history/test"
    for arm in trial.ARMS:
        assert not h.main(["history", arm, "test"])
        d = root / arm
        if arm == "plain":
            for name in trial.CHECKS:
                (d / name).write_text("fixed=True\n")
            (d / "finished").touch()
            continue
        with pytest.raises(ValueError):
            trial.collect(d, arm)
        with h.registry(d) as states:
            gates = states["trial"].gates
        for g in gates:
            path = Path(g.worktree) / g.files[0]
            path.write_text("fixed=True\n")
            assert not h.main(
                [
                    "--repo",
                    g.worktree,
                    "handoff",
                    "trial",
                    str(g.number),
                    "--check",
                    "python3",
                    "-m",
                    "py_compile",
                    g.files[0],
                ]
            )
        if arm == "team":
            with h.registry(d) as states:
                for g in states["trial"].gates:
                    g.reviewer = "external"
            (d / "review-end").write_text(str(trial.time.time()))
    assert not h.main(["history", "compare", *opts])
    rows = json.loads((root / "results.json").read_text())
    assert [row["passed"] for row in rows] == [3, 3, 3]
    (root / "team/review-end").write_text("0")
    with pytest.raises(ValueError):
        trial.compare(root, "tool")


@pytest.mark.parametrize("optimized", [True, False])
def test_grading_requires_completed_checks(tmp_path, monkeypatch, optimized):
    import os
    import sys

    def local(image, job, check):
        assert check
        for name, source in job["files"].items():
            (tmp_path / name).write_text(source)
        return subprocess.check_output(
            [sys.executable, *job["check"][1:]],
            cwd=tmp_path,
            env={**os.environ, "PYTHONOPTIMIZE": str(int(optimized))},
        )

    monkeypatch.setattr(trial.isolated, "run", local)
    monkeypatch.setattr(trial, "CHECKS", {"case.py": "import case\nassert case.valid"})
    for source in ("raise SystemExit(0)", "print('True')\nraise SystemExit(0)", "valid=False"):
        assert not trial.grade("fixture", {"case.py": source})["case.py"]
    assert trial.grade("fixture", {"case.py": "print('log')\nvalid=True"})["case.py"]
    assert not trial.follow_up("fixture", {"snippets.py": "print('True')\nraise SystemExit(0)"})
    assert trial.follow_up(
        "fixture", {"snippets.py": "def _fallback_char_window_snippets(*args): return ['ABCDEF']"}
    )


@pytest.mark.parametrize("action", ["calibrate", "compare"])
def test_retry_budget_spans_the_entire_history_operation(tmp_path, monkeypatch, action):
    image = "sha256:" + "a" * 64
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(trial.isolated, "identity", lambda _: image)
    monkeypatch.setattr(trial, "sources", lambda *_: dict.fromkeys(trial.CHECKS, "pass"))
    monkeypatch.setattr(trial, "token_hex", lambda _: "fixture")
    launches = []

    def launch(name, checker, payload, check):
        assert check and checker == image
        launches.append(payload)
        if len(launches) % 2:
            raise subprocess.TimeoutExpired(["docker", "run"], 120)
        return b"\nchecks-complete-fixture\n"

    def compare(folder, checker, model, cost):
        trial.grade(checker, dict.fromkeys(trial.CHECKS, "pass"))
        pytest.fail("Third timeout must stop grading")

    monkeypatch.setattr(trial, "compare", compare)
    monkeypatch.setattr(trial.isolated, "_launch", launch)
    monkeypatch.setattr(trial.isolated, "_removed", lambda name: True)
    with pytest.raises(subprocess.TimeoutExpired):
        trial.execute([action, "sample", "--checker", image])
    assert len(launches) == 5
    assert launches[0] == launches[1] and launches[2] == launches[3]
    assert not (tmp_path / "scratch/history/sample/results.json").exists()
