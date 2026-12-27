"""Exercise the weekly VT job's staged P/E payload without network access."""

import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest
import yaml  # type: ignore[import-untyped]

WORKFLOW = Path(".github/workflows/update-vt-sectors.yml")
FULL = "data/output/figures/pe_ratio.json"
SMALL = "data/output/figures/forward_pe.json"


def commit_steps():
    steps = yaml.safe_load(WORKFLOW.read_text())["jobs"]["update-vt-data"]["steps"]
    return next(step["run"] for step in steps if step.get("id") == "autocommit")


def test_vt_stages_both_pe_files_and_checks_before_publication():
    script = commit_steps()
    staged = {
        path
        for line in script.splitlines()
        if line.strip().startswith("git add ")
        for path in shlex.split(line)[2:]
    }
    assert {FULL, SMALL} <= staged
    check = "python -m scripts.figures.check_forward_pe"
    assert (
        script.rindex("git add ") < script.index(check + " --staged") < script.index("git commit")
    )
    assert script.index("git pull --rebase") < script.rindex(check) < script.index("done")


@pytest.fixture
def figures(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)
    subprocess.run(["git", "init", "-q"], check=True)
    Path(FULL).parent.mkdir(parents=True)
    Path(FULL).write_text('{"forward_pe":{"ticker_forward_pe":{"ABC":12}}}')
    Path(SMALL).write_text('{"ticker_forward_pe":{"ABC":12}}')
    subprocess.run(["git", "add", FULL, SMALL], check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "base",
        ],
        check=True,
    )


def test_staged_pair_is_independent_of_worktree_and_previous_commit(figures):
    from scripts.figures.check_forward_pe import main

    assert main(["--staged"]) == 0
    updated = {"ticker_forward_pe": {"ABC": 13}}
    Path(FULL).write_text(json.dumps({"forward_pe": updated}))
    Path(SMALL).write_text(json.dumps(updated))
    subprocess.run(["git", "add", FULL], check=True)
    assert main(["--staged"]) == 1
    assert main([]) == 0
    subprocess.run(["git", "add", SMALL], check=True)
    assert main(["--staged"]) == 0


@pytest.mark.parametrize(
    "payload", ["{}", '{"forward_pe":null}', '{"forward_pe":1,"forward_pe":2}']
)
def test_missing_or_invalid_block_stops_publication(figures, payload):
    from scripts.figures.check_forward_pe import main

    Path(FULL).write_text(payload)
    subprocess.run(["git", "add", FULL], check=True)
    assert main(["--staged"]) == 1


def test_missing_compact_file_stops_publication(figures):
    from scripts.figures.check_forward_pe import main

    subprocess.run(["git", "rm", "--cached", SMALL], check=True)
    assert main(["--staged"]) == 1


def test_boolean_cannot_match_a_numeric_ratio(figures):
    from scripts.figures.check_forward_pe import main

    Path(FULL).write_text('{"forward_pe":{"ratio":1}}')
    Path(SMALL).write_text('{"ratio":true}')
    subprocess.run(["git", "add", FULL, SMALL], check=True)
    assert main(["--staged"]) == 1
