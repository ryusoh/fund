"""Tests for scripts.agents.prior_prs."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.agents import prior_prs
from scripts.agents.prior_prs import (
    attribute_lane,
    compute_stats,
    format_prs,
    format_stats,
    is_jules_pr,
)


def _jules_pr(number: int, state: str, branch: str, labels: list[str] | None = None) -> dict:
    return {
        "number": number,
        "state": state,
        "title": f"pr {number}",
        "headRefName": branch,
        "author": {"login": "app/google-labs-jules"},
        "labels": [{"name": name} for name in (labels or [])],
    }


def test_format_includes_number_state_labels_and_title() -> None:
    prs = [
        {"number": 5, "state": "OPEN", "title": "fix(worker): x", "labels": [{"name": "dup"}]},
        {"number": 4, "state": "CLOSED", "title": "perf(ui): y", "labels": []},
    ]
    out = format_prs(prs)
    assert "#5" in out
    assert "open" in out
    assert "[dup]" in out
    assert "#4" in out
    assert "closed" in out
    assert "[" not in out.splitlines()[1]  # no label brackets on the unlabelled PR


def test_format_handles_empty_list() -> None:
    assert format_prs([]) == ""


def test_is_jules_pr_matches_bot_author_only() -> None:
    assert is_jules_pr(_jules_pr(1, "OPEN", "bolt-x"))
    assert not is_jules_pr({"author": {"login": "ryusoh"}})
    assert not is_jules_pr({})


def test_attribute_lane_from_branch_name() -> None:
    assert attribute_lane(_jules_pr(1, "OPEN", "jules-typist-noop-123")) == "typist"
    assert attribute_lane(_jules_pr(2, "OPEN", "janitor/dead-code-123")) == "janitor"
    assert attribute_lane(_jules_pr(3, "OPEN", "refactor-thinfilm-123")) == "unattributed"


def test_compute_stats_groups_jules_prs_and_close_reasons() -> None:
    prs = [
        _jules_pr(1, "MERGED", "bolt-faster-1"),
        _jules_pr(2, "CLOSED", "bolt-slower-2", ["close:ugly"]),
        _jules_pr(3, "OPEN", "bolt-wip-3"),
        _jules_pr(4, "MERGED", "mystery-branch-4"),
        {"number": 5, "state": "CLOSED", "author": {"login": "ryusoh"}, "labels": []},
    ]
    stats = compute_stats(prs)
    bolt = stats["lanes"]["bolt"]
    assert (bolt["open"], bolt["merged"], bolt["closed"]) == (1, 1, 1)
    assert bolt["reasons"] == {"close:ugly": 1}
    assert stats["lanes"]["unattributed"]["merged"] == 1
    # The human-authored PR is excluded from the totals.
    total = stats["total"]
    assert (total["open"], total["merged"], total["closed"]) == (1, 2, 1)
    assert total["reasons"] == {"close:ugly": 1}


def test_format_stats_renders_rates_and_reasons() -> None:
    stats = compute_stats(
        [
            _jules_pr(1, "MERGED", "bolt-x-1"),
            _jules_pr(2, "CLOSED", "bolt-y-2", ["close:dup"]),
            _jules_pr(3, "OPEN", "typist-z-3"),
        ]
    )
    out = format_stats(stats)
    assert "bolt" in out
    assert "50%" in out  # 1 merged of 2 decided
    assert "n/a" in out  # typist has no decided PRs
    assert "TOTAL" in out
    assert "close:dup=1" in out


def test_format_stats_empty() -> None:
    out = format_stats(compute_stats([]))
    assert "TOTAL" in out
    assert "close reasons" not in out


@pytest.mark.parametrize(
    "failure",
    [
        FileNotFoundError(),
        subprocess.CalledProcessError(1, "gh", stderr="signed out"),
        subprocess.TimeoutExpired("gh", 20),
        ValueError(),
    ],
)
def test_local_context_when_remote_unavailable(tmp_path, monkeypatch, capsys, failure):
    from scripts.agents.registry import registry
    from scripts.agents.work_orders import GateItem, TaskState
    from scripts.agents.worktrees import git

    monkeypatch.chdir(tmp_path)
    git(tmp_path, "init", "-b", "main")
    for subject in ["old (#21)", "recent (#22)", "direct edit"]:
        git(
            tmp_path,
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-m",
            subject,
        )
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    with registry(tmp_path) as states:
        gates = [
            GateItem(1, "active", ["scripts/task.py"], "", "", status="REVIEW"),
            GateItem(2, "old", ["done.py"], "", "", status="DONE"),
        ]
        states["parallel"] = TaskState("parallel", "", gates)
    monkeypatch.setattr(prior_prs, "fetch_prs", Mock(side_effect=failure))
    with pytest.raises(SystemExit) as error:
        prior_prs.main(["--limit", "1"])
    assert error.value.code == 2
    out, err = capsys.readouterr()
    assert not out and "GitHub" in err and "incomplete" in err
    assert "origin/main" in err and "recent (#22)" in err
    assert "old (#21)" not in err and "direct edit" not in err
    assert "parallel" in err and "scripts/task.py" in err and "done.py" not in err


def test_unavailable_stats_never_substitute_history(monkeypatch, capsys):
    monkeypatch.setattr(prior_prs, "fetch_prs", Mock(side_effect=FileNotFoundError()))
    with pytest.raises(SystemExit):
        prior_prs.main(["--stats"])
    out, err = capsys.readouterr()
    assert not out and "origin/main" not in err


def test_bad_remote_shape_is_not_an_empty_queue(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(
            subprocess, "run", Mock(return_value=subprocess.CompletedProcess("gh", 0, stdout="{}"))
        )
        with pytest.raises(ValueError):
            prior_prs.fetch_prs(1)
    monkeypatch.setattr(prior_prs, "fetch_prs", Mock(side_effect=ValueError()))
    with pytest.raises(SystemExit):
        prior_prs.main([])
    err = capsys.readouterr().err
    assert "incomplete" in err and "unavailable" in err


def test_live_listing_does_not_mix_local_history(monkeypatch, capsys):
    monkeypatch.setattr(
        subprocess,
        "run",
        Mock(
            return_value=subprocess.CompletedProcess(
                "gh", 0, stdout=json.dumps([_jules_pr(5, "OPEN", "bolt")])
            )
        ),
    )
    assert prior_prs.main([]) == 0
    out, err = capsys.readouterr()
    assert "pr 5" in out and not err
    assert prior_prs.main(["--stats"]) == 0
    assert "bolt" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        prior_prs.main(["--limit", "0"])


def test_offline_cli_keeps_cached_history_off_stdout(tmp_path):
    """Exercise the process contract independently of how main signals failure."""
    git = shutil.which("git")
    assert git
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "git").symlink_to(git)
    env = {
        "HOME": str(tmp_path),
        "PATH": str(tools),
        "PYTHONPATH": str(Path(prior_prs.__file__).resolve().parents[2]),
    }
    for args in (
        ["init", "-q", "-b", "main"],
        [
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "Cached record (#99)",
        ],
        ["update-ref", "refs/remotes/origin/main", "HEAD"],
    ):
        subprocess.run([git, *args], env=env, cwd=tmp_path, check=True)
    for flags in ([], ["--stats"]):
        run = subprocess.run(
            [sys.executable, "-m", "scripts.agents.prior_prs", *flags],
            env=env,
            cwd=tmp_path,
            text=True,
            capture_output=True,
            timeout=20,
        )
        assert run.returncode == 2
        assert run.stdout == ""
        assert "incomplete" in run.stderr
        assert ("Cached record (#99)" in run.stderr) == (not flags)
