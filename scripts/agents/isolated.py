"""Bounded offline jobs. Only explicitly selected JSON data crosses the boundary."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from pathlib import Path
from typing import Any, BinaryIO

from scripts.agents import findings, repair
from scripts.agents import worktrees as wt

LIMIT = 1_000_000
CHECK = """
import json, os, pathlib, sys
job = json.load(sys.stdin)
for name, content in job['files'].items():
    p = pathlib.Path(name)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(content)
cmd = job['check']
os.execvp(cmd[0],cmd)
"""


def identity(image: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/@-]*", image):
        raise ValueError("Invalid local image")
    return subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image], text=True, timeout=15
    ).strip()


_RETRIES = ContextVar("grading_retries", default=-1)


@contextmanager
def grading() -> Iterator[None]:
    """Allow at most two additional checker launches per experiment operation."""
    token = _RETRIES.set(2)
    try:
        yield
    finally:
        _RETRIES.reset(token)


def _removed(name: str) -> bool:
    try:
        remaining = subprocess.check_output(
            ["docker", "ps", "-aq", "--filter", f"name=^/{name}$"], timeout=15
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return not remaining.strip()


def run(image: str, job: dict[str, Any], check: bool = False) -> bytes:
    data = json.dumps(job).encode()
    if len(data) > LIMIT:
        raise ValueError("Job exceeds input budget")
    name = "fund-" + uuid.uuid4().hex
    try:
        return _launch(name, image, data, check)
    except subprocess.TimeoutExpired as exc:
        if (
            not check
            or _RETRIES.get() <= 0
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", image)
            or exc.cmd[:2] != ["docker", "run"]
            or not _removed(name)
        ):
            raise
        _RETRIES.set(_RETRIES.get() - 1)
        print("Experiment checker timed out, retrying once after cleanup", file=sys.stderr)
        return _launch("fund-" + uuid.uuid4().hex, image, data, check)


def _empty(name: str) -> bool:
    """A running checker with only the PID heading has no process left."""
    try:
        top = subprocess.check_output(
            ["docker", "top", name, "-eo", "pid"], timeout=3, stderr=subprocess.DEVNULL
        )
    except (subprocess.SubprocessError, OSError):
        return False
    return top.strip() == b"PID"


def _wait(command: list[str], data: bytes, out: BinaryIO) -> None:
    """Keep the full budget for active checks and inconclusive Docker probes."""
    deadline = time.monotonic() + 120
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.DEVNULL
    ) as process:
        try:
            for index, timeout in enumerate((5, 3)):
                try:
                    process.communicate(input=None if index else data, timeout=timeout)
                    break
                except subprocess.TimeoutExpired:
                    if not _empty(command[3]):
                        process.communicate(timeout=max(0, deadline - time.monotonic()))
                        break
            else:
                if process.poll() is None:
                    print("Experiment checker has no remaining processes", file=sys.stderr)
                    raise subprocess.TimeoutExpired(command, 120 - (deadline - time.monotonic()))
        except BaseException:
            process.kill()
            raise
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command)


def _launch(name: str, image: str, data: bytes, check: bool) -> bytes:
    command = [
        "docker",
        "run",
        "--name",
        name,
        "--pull=never",
        "--rm",
        "--init",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--memory=2g",
        "--memory-swap=2g",
        "--cpus=2",
        "--pids-limit=64",
        "--log-driver=none",
        "--tmpfs=/tmp:rw,nosuid,nodev,size=64m,mode=1777",
        "--workdir=/tmp",
        "--env=HOME=/tmp",
    ]
    if check:
        command.extend(["--entrypoint", "python3", image, "-c", CHECK])
    else:
        command.append(image)
    with tempfile.TemporaryFile() as out:
        try:
            if check and _RETRIES.get() >= 0:
                _wait(command, data, out)
            else:
                subprocess.run(
                    command,
                    input=data,
                    stdout=out,
                    stderr=out if check else subprocess.DEVNULL,
                    timeout=120,
                    check=True,
                )
        except subprocess.CalledProcessError as exc:
            if check and 0 < exc.returncode < 125:
                out.seek(max(0, out.tell() - 8192))
                exc.output = out.read(8192)
            raise
        except (KeyboardInterrupt, SystemExit):
            with suppress(OSError, subprocess.SubprocessError):
                subprocess.run(
                    ["docker", "rm", "-f", name], capture_output=True, check=False, timeout=15
                )
            raise
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "rm", "-f", name], capture_output=True, check=False, timeout=15
            )
            raise
        out.seek(0)
        result = out.read(LIMIT + 1)
        if len(result) > LIMIT:
            raise ValueError("Job exceeds output budget")
        return result


def files(tree: Path, paths: list[str]) -> dict[str, str]:
    selected = {}
    for name in paths:
        path = tree / name
        if (
            Path(name).is_absolute()
            or ".." in Path(name).parts
            or any(part.startswith(".") for part in Path(name).parts)
            or path.resolve() != path
            or not path.is_relative_to(tree)
            or name.startswith(("data/", ".", "scratch/", "venv/", "node_modules/"))
            or path.suffix not in {".md", ".py", ".js", ".css", ".html", ".json", ".txt"}
        ):
            raise ValueError(f"Expected explicit source file: {name}")
        if path.exists() and (not path.is_file() or path.stat().st_size > LIMIT):
            raise ValueError("Invalid file or file too large")
        selected[name] = path.read_text() if path.exists() else ""
    return selected


class CheckFailed(subprocess.CalledProcessError):
    """A scoped verification command returned a failing exit status."""

    diagnostic: str = ""


def verify(tree: Path, paths: list[str], image: str, command: list[str]) -> None:
    if image:
        try:
            run(image, {"files": files(tree.resolve(), paths), "check": command}, True)
        except subprocess.CalledProcessError as exc:
            if not 0 < exc.returncode < 125:
                raise
            error = CheckFailed(exc.returncode, exc.cmd)
            error.diagnostic = repair.diagnostic(exc)
            raise error from exc
    else:
        subprocess.run(command, cwd=tree, stdout=2, check=True)


def event(repo: Path, kind: str, **values: Any) -> None:
    folder = wt.common(repo) / "fund-agents"
    folder.mkdir(exist_ok=True)
    with (folder / "events.jsonl").open("a") as stream:
        stream.write(json.dumps(dict(ts=time.time(), kind=kind, **values)) + "\n")


def ask(repo: Path, image: str, job: dict[str, Any], **meta: Any) -> dict[str, Any]:
    start = time.monotonic()
    attempt = uuid.uuid4().hex
    status = "failed"
    try:
        response = json.loads(run(image, job))
        if not isinstance(response, dict):
            raise findings.InvalidOutput("Expected a JSON object")
        status = "returned"
        return response
    finally:
        event(
            repo,
            job["role"],
            image=image,
            attempt=attempt,
            status=status,
            seconds=time.monotonic() - start,
            prompt=hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest(),
            **meta,
        )
