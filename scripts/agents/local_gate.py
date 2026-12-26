"""Run the full local pytest suite inside the existing cross-worktree lock."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path


def available_cpus() -> int | None:
    """Use Jest's CPU count, including container limits on the project's Node version."""
    try:
        return int(
            subprocess.check_output(
                ["node", "-p", "require('node:os').availableParallelism()"],
                stderr=subprocess.DEVNULL,
            )
        )
    except (OSError, subprocess.CalledProcessError, ValueError):
        return os.cpu_count()


def worker_args(cpus: int | None) -> list[str]:
    """Leave room for Jest and keep small machines and older venvs serial."""
    if (cpus or 1) < 4 or os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD"):
        return []
    if find_spec("xdist") is None:
        return []
    return ["-n", "4" if (cpus or 1) >= 8 else "3", "--dist=loadfile"]


def test_path(path: str) -> str:
    """Resolve Apple's developer-tool shim once for the Git-heavy fixture repos."""
    if sys.platform != "darwin" or "GIT_EXEC_PATH" in os.environ:
        return path
    if shutil.which("git") != "/usr/bin/git":
        return path
    try:
        core = Path(subprocess.check_output(["/usr/bin/git", "--exec-path"], text=True).strip())
        selected = subprocess.check_output(["/usr/bin/xcrun", "--find", "git"], text=True).strip()
        if core.is_absolute() and core.name == "git-core" and (core / "git").samefile(selected):
            return str(core) + os.pathsep + path
    except (OSError, subprocess.CalledProcessError):
        return path
    return path


def main() -> None:
    env = os.environ.copy()
    env["PATH"] = test_path(os.environ["PATH"])
    args = [sys.executable, "-m", "pytest", *sys.argv[1:], *worker_args(available_cpus())]
    os.execve(sys.executable, args, env)


if __name__ == "__main__":
    main()
