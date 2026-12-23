"""Exercise the local full-suite launcher and its serial fallbacks."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from scripts.agents import local_gate


@pytest.mark.parametrize("cpus, workers", [(None, 0), (2, 0), (4, 2), (6, 2), (8, 3), (64, 3)])
def test_worker_budget(monkeypatch, cpus, workers):
    monkeypatch.delenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", raising=False)
    monkeypatch.setattr(local_gate, "find_spec", lambda name: name == "xdist" or None)
    expected = ["-n", str(workers), "--dist=loadfile"] if workers else []
    assert local_gate.worker_args(cpus) == expected


def test_existing_venvs_can_run_serially(monkeypatch):
    monkeypatch.setattr(local_gate, "find_spec", lambda name: None)
    assert local_gate.worker_args(8) == []
    monkeypatch.setattr(local_gate, "find_spec", lambda name: True)
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    assert local_gate.worker_args(8) == []


@pytest.fixture
def apple_git(tmp_path, monkeypatch):
    monkeypatch.setattr(local_gate.sys, "platform", "darwin")
    monkeypatch.setattr(local_gate.shutil, "which", lambda name: "/usr/bin/git")
    monkeypatch.delenv("GIT_EXEC_PATH", raising=False)
    core = tmp_path / "git-core"
    core.mkdir()
    binary = tmp_path / "git"
    binary.write_text("#!/bin/sh\nexit 0\n")
    binary.chmod(0o755)
    (core / "git").symlink_to(binary)

    def output(command, **kwargs):
        if command == ["/usr/bin/git", "--exec-path"]:
            return f"{core}\n"
        assert command == ["/usr/bin/xcrun", "--find", "git"]
        return f"{binary}\n"

    monkeypatch.setattr(local_gate.subprocess, "check_output", output)
    return core


def test_only_use_the_selected_git(apple_git, monkeypatch):
    original = os.environ["PATH"]
    assert local_gate.test_path(original) == str(apple_git) + os.pathsep + original
    assert os.environ["PATH"] == original
    (apple_git / "git").unlink()
    (apple_git / "git").touch(mode=0o755)
    assert local_gate.test_path(original) == original
    (apple_git / "git").unlink()
    assert local_gate.test_path(original) == original


def test_leave_custom_git_and_unavailable_toolchains_alone(apple_git, monkeypatch):
    original = os.environ["PATH"]
    monkeypatch.setenv("GIT_EXEC_PATH", "/custom")
    assert local_gate.test_path(original) == original
    monkeypatch.delenv("GIT_EXEC_PATH")
    monkeypatch.setattr(local_gate.shutil, "which", lambda name: "/opt/bin/git")
    assert local_gate.test_path(original) == original
    monkeypatch.setattr(local_gate.shutil, "which", lambda name: "/usr/bin/git")

    def unavailable(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "xcrun")

    monkeypatch.setattr(local_gate.subprocess, "check_output", unavailable)
    assert local_gate.test_path(original) == original


@pytest.mark.parametrize("failure", [False, True])
def test_real_launcher_preserves_coverage_and_exit_status(tmp_path, failure):
    (tmp_path / "subject.py").write_text("value = 1\n")
    (tmp_path / "test_sample.py").write_text(
        f"import subject\n\ndef test_value():\n    assert subject.value == {int(not failure)}\n"
    )
    env = os.environ.copy()
    for key in ("PYTEST_ADDOPTS", "PYTEST_XDIST_WORKER", "PYTEST_XDIST_WORKER_COUNT"):
        env.pop(key, None)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            local_gate.__file__,
            "-p",
            "pytest_cov.plugin",
            "--cov=subject",
            "--cov-report=term-missing",
        ],
        cwd=tmp_path,
        text=True,
        env=env,
        capture_output=True,
        check=False,
    )
    assert result.returncode == int(failure), result
    assert "subject.py" in result.stdout and "100%" in result.stdout
    assert ("1 failed" if failure else "1 passed") in result.stdout


def test_worker_arguments_reach_pytest(monkeypatch):
    monkeypatch.setattr(local_gate, "worker_args", lambda cpus: ["-n", "2", "--dist=loadfile"])
    monkeypatch.setattr(local_gate, "test_path", lambda path: "resolved")
    monkeypatch.setattr(sys, "argv", ["launcher", "--cov=scripts"])

    def check(executable, args, env):
        assert executable == sys.executable
        assert args == [
            sys.executable,
            "-m",
            "pytest",
            "--cov=scripts",
            "-n",
            "2",
            "--dist=loadfile",
        ]
        assert env["PATH"] == "resolved"
        raise SystemExit(1)

    monkeypatch.setattr(os, "execve", check)
    with pytest.raises(SystemExit, match="1"):
        local_gate.main()


@pytest.mark.parametrize("target", ["_locked-test", "_locked-precommit-fix"])
def test_full_targets_keep_coverage_and_ci_settings(target):
    def commands(*args):
        return subprocess.check_output(["make", "-n", target, *args], text=True)

    shared = "--cov=scripts --cov-report=term-missing"
    local = commands("CI_PARALLEL=0")
    assert local.count(f"-m scripts.agents.local_gate {shared}") == 1
    if target == "_locked-precommit-fix":
        ci = commands("CI_PARALLEL=1")
        assert f"-m pytest {shared} -n 2 --dist=loadfile" in ci
        assert "--cov-report=xml:scratch/coverage.xml" in ci
