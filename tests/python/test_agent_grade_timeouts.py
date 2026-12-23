"""Only a stopped experiment checker can be retried, with identical input."""

import argparse
import subprocess
from unittest.mock import Mock

import pytest

from scripts.agents import experiments, isolated

IMAGE = "sha256:" + "1" * 64


@pytest.fixture
def docker(monkeypatch):
    runs = []
    cleanup = []
    outcomes = []
    probe = Mock(return_value=b"")

    def invoke(cmd, **kwargs):
        if cmd[1] == "rm":
            cleanup.append(cmd[-1])
            return subprocess.CompletedProcess(cmd, 0)
        runs.append((cmd, kwargs["input"]))
        event = outcomes.pop(0)
        if event == "timeout":
            kwargs["stdout"].write(b"partial")
            raise subprocess.TimeoutExpired(cmd, 120)
        if event == "fail":
            raise subprocess.CalledProcessError(1, cmd)
        kwargs["stdout"].write(event)

    monkeypatch.setattr(subprocess, "run", invoke)
    monkeypatch.setattr(
        isolated, "_wait", lambda cmd, data, out: invoke(cmd, input=data, stdout=out)
    )
    monkeypatch.setattr(subprocess, "check_output", probe)
    return runs, cleanup, outcomes, probe


def test_experiment_retries_only_expired_check(tmp_path, docker, monkeypatch, capsys):
    runs, cleanup, outcomes, probe = docker
    outcomes.extend([b"first", "timeout", b"second"])
    monkeypatch.setattr(isolated, "identity", lambda name: IMAGE)

    def calibrate(repo, image, seed):
        assert isolated.run(image, {"check": ["first"]}, True) == b"first"
        assert isolated.run(image, {"check": ["private"]}, True) == b"second"

    monkeypatch.setattr(experiments.suite, "calibrate", calibrate)
    args = argparse.Namespace(operation="calibrate", repo=tmp_path, checker="local")
    assert experiments.prepare(args, tmp_path)["calibrated"]
    assert len(runs) == 3
    assert cleanup == [runs[1][0][3]]
    assert cleanup[0] in " ".join(probe.call_args.args[0])
    assert runs[1][0][3] != runs[2][0][3]
    assert runs[1][0][4:] == runs[2][0][4:]
    assert runs[1][1] == runs[2][1]
    log = capsys.readouterr().err
    assert "retry" in log and "private" not in log
    outcomes.append("timeout")
    with pytest.raises(subprocess.TimeoutExpired):
        isolated.run(IMAGE, {}, True)
    assert probe.call_count == 1


@pytest.mark.parametrize("result", [b"still-present", subprocess.CalledProcessError(1, "ps")])
def test_unconfirmed_cleanup_stops_grading(docker, result):
    runs, _, outcomes, probe = docker
    probe.side_effect = [result]
    outcomes.append("timeout")
    with isolated.grading(), pytest.raises(subprocess.TimeoutExpired):
        isolated.run(IMAGE, {}, True)
    assert len(runs) == 1


def test_score_bounds_retries_across_jobs(tmp_path, docker, monkeypatch):
    runs, cleanup, outcomes, probe = docker
    outcomes.extend(["timeout", b"ok", "timeout", b"ok", "timeout"])
    monkeypatch.setattr(experiments.suite, "calibrate", lambda *args: None)

    def grade(image, *args):
        assert isolated.run(image, {}, True) == b"ok"
        return {"case": True}

    monkeypatch.setattr(experiments.suite, "grade", grade)
    plan = dict(checker=IMAGE, seeds=[1])
    records = [
        dict(files={}, trial=t, phase=p, arm=a, abandoned=False)
        for t, a, p in experiments.jobs(plan)
    ]
    with pytest.raises(subprocess.TimeoutExpired):
        experiments.score(tmp_path, tmp_path, plan, records)
    assert len(runs) == 5 and len(cleanup) == 3 and probe.call_count == 2
    assert not (tmp_path / "results.json").exists()


def test_no_retry_for_agents_unpinned_images_or_test_failure(docker):
    runs, _, outcomes, probe = docker
    outcomes.extend(["timeout", "timeout", "fail", "timeout", "timeout"])
    with isolated.grading():
        for image, check in [(IMAGE, False), ("moving:latest", True)]:
            with pytest.raises(subprocess.TimeoutExpired):
                isolated.run(image, {}, check)
        with pytest.raises(subprocess.CalledProcessError):
            isolated.run(IMAGE, {}, True)
        with pytest.raises(subprocess.TimeoutExpired):
            isolated.run(IMAGE, {}, True)
    assert probe.call_count == 1 and len(runs) == 5


def test_cleanup_timeout_does_not_launch_another_container(monkeypatch):
    calls = []

    def timeout(cmd, **kwargs):
        calls.append(cmd[1])
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    monkeypatch.setattr(isolated, "_wait", lambda cmd, data, out: timeout(cmd, timeout=120))
    with isolated.grading(), pytest.raises(subprocess.TimeoutExpired) as error:
        isolated.run(IMAGE, {}, True)
    assert error.value.cmd[1] == "rm"
    assert calls == ["run", "rm"]


@pytest.mark.parametrize("listing", [b"PID\n1234", b"", subprocess.TimeoutExpired("probe", 3)])
def test_active_or_uncertain_checker_keeps_its_budget(monkeypatch, listing):
    from unittest.mock import MagicMock

    process = MagicMock(returncode=0)
    process.__enter__.return_value = process
    process.communicate.side_effect = [subprocess.TimeoutExpired("run", 5), None]
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=process))
    monkeypatch.setattr(subprocess, "check_output", Mock(side_effect=[listing]))
    isolated._wait(["docker", "run", "--name", "job"], b"input", Mock())
    assert process.communicate.call_count == 2
    assert process.communicate.call_args.kwargs["timeout"] > 100
    process.kill.assert_not_called()


def test_stalled_docker_early_exit_requires_two_empty_probes(monkeypatch):
    from unittest.mock import MagicMock

    process = MagicMock(returncode=None)
    process.__enter__.return_value = process
    process.poll.return_value = None
    process.communicate.side_effect = subprocess.TimeoutExpired("run", 5)
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=process))
    probe = Mock(return_value=b"PID\n")
    monkeypatch.setattr(subprocess, "check_output", probe)
    cmd = ["docker", "run", "--name", "job"]
    with pytest.raises(subprocess.TimeoutExpired) as exc:
        isolated._wait(cmd, b"input", Mock())
    assert exc.value.cmd == cmd and probe.call_count == 2
    assert probe.call_args.args[0] == ["docker", "top", "job", "-eo", "pid"]
    process.kill.assert_called_once()
    process.communicate.side_effect = None
    process.returncode = 1
    with pytest.raises(subprocess.CalledProcessError):
        isolated._wait(cmd, b"input", Mock())


def test_interrupted_grading_cleans_up_without_retry(monkeypatch):
    from unittest.mock import MagicMock

    process = MagicMock()
    process.__enter__.return_value = process
    process.communicate.side_effect = KeyboardInterrupt()
    launch = Mock(return_value=process)
    monkeypatch.setattr(subprocess, "Popen", launch)
    cleanup = Mock(side_effect=subprocess.TimeoutExpired("rm", 15))
    monkeypatch.setattr(subprocess, "run", cleanup)
    with isolated.grading(), pytest.raises(KeyboardInterrupt):
        isolated.run(IMAGE, {}, True)
    assert launch.call_count == 1
    process.kill.assert_called_once()
    cleanup.assert_called_once_with(
        ["docker", "rm", "-f", launch.call_args.args[0][3]],
        capture_output=True,
        check=False,
        timeout=15,
    )
