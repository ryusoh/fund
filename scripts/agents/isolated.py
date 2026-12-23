"""Bounded offline jobs. Only explicitly selected JSON data crosses the boundary."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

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


def run(image: str, job: dict[str, Any], check: bool = False) -> bytes:
    name = "fund-" + uuid.uuid4().hex
    data = json.dumps(job).encode()
    if len(data) > LIMIT:
        raise ValueError("Job exceeds input budget")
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
            subprocess.run(
                command, input=data, stdout=out, stderr=subprocess.DEVNULL, timeout=120, check=True
            )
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


def verify(tree: Path, paths: list[str], image: str, command: list[str]) -> None:
    if image:
        run(image, {"files": files(tree.resolve(), paths), "check": command}, True)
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
            raise ValueError("Expected a JSON object")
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
