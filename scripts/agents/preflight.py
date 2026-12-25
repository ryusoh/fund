"""Read-only checks for local tests and the intended GitHub push target."""

import socket
import subprocess

DESTINATION = "github.com/ryusoh/fund"
ORIGINS = {
    base + suffix
    for base in (f"https://{DESTINATION}", "git@github.com:ryusoh/fund", f"ssh://git@{DESTINATION}")
    for suffix in ("", ".git")
}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, stderr=subprocess.DEVNULL).strip()


def publication() -> str:
    urls = git("remote", "get-url", "--push", "--all", "origin").splitlines()
    if len(urls) != 1 or urls[0] not in ORIGINS:
        raise ValueError("Expected one ryusoh/fund push URL. Check origin locally.")
    branch = git("branch", "--show-current")
    if not branch or branch in {"main", "master"}:
        raise ValueError("Select a dedicated review branch before publishing.")
    return f"Proposed review on {DESTINATION} from {branch} at {git('rev-parse', 'HEAD')}"


def main() -> int:
    failed = False
    try:
        print(publication())
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(str(exc) if isinstance(exc, ValueError) else "Cannot resolve Git origin or HEAD.")
        failed = True
    try:
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen(1)
        print("Local TCP available for test fixtures.")
    except OSError:
        print("Local TCP blocked. Run socket-dependent checks in an approved environment.")
        failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
