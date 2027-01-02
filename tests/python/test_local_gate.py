"""Exercise the local full-suite launcher and its serial fallbacks."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.agents import local_gate


def test_available_cpus_uses_same_quota_as_jest(monkeypatch):
    def node(command, **kwargs):
        assert command == ["node", "-p", "require('node:os').availableParallelism()"]
        return b"4\n"

    monkeypatch.setattr(subprocess, "check_output", node)
    monkeypatch.setattr(os, "cpu_count", lambda: 64)
    assert local_gate.available_cpus() == 4


def test_available_cpus_falls_back_without_node(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "check_output", missing)
    monkeypatch.setattr(os, "cpu_count", lambda: 2)
    assert local_gate.available_cpus() == 2


@pytest.mark.parametrize(
    "cpus, workers", [(None, 0), (2, 0), (3, 0), (4, 3), (7, 3), (8, 4), (64, 4)]
)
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
def test_full_targets_keep_coverage_and_ci_settings(target, monkeypatch):
    for key in ("MAKEFLAGS", "MAKELEVEL", "JEST_WORKERS"):
        monkeypatch.delenv(key, raising=False)

    def commands(*args):
        return subprocess.check_output(["make", "-n", target, *args], text=True)

    shared = "--cov=scripts --cov-report=term-missing"
    local = commands("CI_PARALLEL=0")
    assert local.count(f"-m scripts.agents.local_gate {shared}") == 1
    passes = 3 if target == "_locked-precommit-fix" else 1
    assert local.count("--maxWorkers=34%") == passes
    assert commands("CI_PARALLEL=0", "JEST_WORKERS=2").count("--maxWorkers=2") == passes
    if target == "_locked-precommit-fix":
        ci = commands("CI_PARALLEL=1")
        assert f"-m pytest {shared} -n 2 --dist=loadfile" in ci
        assert "--cov-report=xml:scratch/coverage.xml" in ci
        assert ci.count("--maxWorkers=50%") == 3
        for command in (local, ci):
            assert command.count("tests/financial_mutations.py") == 1


def test_readonly_alias_has_only_known_source_readers():
    import yaml  # type: ignore[import-untyped]

    config = yaml.safe_load(Path(".pre-commit-config.yaml").read_text())
    hooks = {
        hook["id"]
        for repo in config["repos"]
        for hook in repo["hooks"]
        if hook.get("alias") == "gate-readonly"
    }
    assert hooks == {
        "eslint",
        "stylelint",
        "xenon-complexity",
        "tsc-js",
        "tsc-js-tests-ratchet",
        "dependency-cruiser",
        "mypy",
        "bandit",
    }


@pytest.mark.parametrize(
    "failure",
    [
        "none",
        "mutations",
        "fixer",
        "reader",
        "jest",
        "pytest",
        "schema",
        "thinking",
        "ticker",
        "ci",
    ],
)
def test_full_gate_orders_hook_groups_and_propagates_failures(tmp_path, monkeypatch, failure):
    """Drive the real Make targets and pre-commit selector with offline fixture hooks."""
    root = Path.cwd()
    monkeypatch.chdir(tmp_path)
    for key in (
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "MAKEFLAGS",
        "MAKELEVEL",
        "SHIP_CHECK",
    ):
        monkeypatch.delenv(key, raising=False)
    subprocess.run(["git", "init", "-q"], check=True)
    Path(".pre-commit-config.yaml").write_text(
        "repos:\n- repo: local\n  hooks:\n"
        + "".join(
            f"  - id: {name}\n    name: {name}\n    language: system\n"
            f"    entry: sh probe {name}\n    always_run: true\n    pass_filenames: false\n"
            + ("    alias: gate-readonly\n" if name.startswith("reader") else "")
            for name in ("fixer", "reader", "reader2", "jest-related", "prettier")
        )
    )
    Path("probe").write_text(
        'echo "$1" >> calls\n'
        'test "$1" != "$FAIL" || exit 1\n'
        'case "$1" in\n'
        '  schema|thinking) peers="schema thinking";;\n'
        '  reader|jest|pytest) test -e fixer || exit 2; peers="jest pytest reader";;\n'
        '  fixer) touch fixer; exit;;\n'
        '  *) exit 0;;\n'
        'esac\n'
        'touch "$1"\n'
        'test "$FAIL" = none || exit 0\n'
        'for i in $(seq 100); do\n'
        '  ready=yes\n'
        '  for peer in $peers; do test -e "$peer" || ready=no; done\n'
        '  test "$ready" = yes && exit 0\n'
        '  sleep 0.05\n'
        'done\n'
        'exit 3\n'
    )
    Path("Makefile").write_text(
        (root / "Makefile").read_text() + "\n"
        'hooks fmt-check reconcile-holdings docs-check bot-pr-check '
        'sync-check verify-calendar-build: ; @true\n'
        'financial-mutations: ; @test "$$FAIL" != mutations || exit 1\n'
        'schema-check: ; @sh probe schema\n'
        'ticker-coverage: ; @sh probe ticker\n'
        'thinking-check: ; @sh probe thinking\n'
        '_js-all-tests: ; @sh probe jest\n'
        '_pytest: ; @sh probe pytest\n'
    )
    monkeypatch.setenv("FAIL", failure)
    monkeypatch.setenv("SKIP", "gate-readonly,fixer")
    target = "_verify-after-tests" if failure == "ci" else "_locked-precommit-fix"
    result = subprocess.run(
        ["make", target, f"PY={sys.executable}", f"CI_PARALLEL={int(failure == 'ci')}"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if failure == "mutations":
        assert result.returncode != 0 and not Path("calls").exists()
        return
    calls = Path("calls").read_text().splitlines()
    preflight = {"schema", "thinking", "ticker"}
    if failure in preflight:
        assert result.returncode != 0 and failure in calls
        assert set(calls) <= preflight
        return
    assert set(calls[:3]) == preflight
    assert calls[3] == "fixer"
    if failure == "ci":
        assert result.returncode == 0 and calls[3:] == ["fixer", "reader", "reader2"]
    elif failure == "none":
        assert result.returncode == 0, result
        assert sorted(calls[3:]) == ["fixer", "jest", "pytest", "reader", "reader2"]
    else:
        assert failure in calls and result.returncode != 0
        if failure == "fixer":
            assert calls[3:] == ["fixer"]
