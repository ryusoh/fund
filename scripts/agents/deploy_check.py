"""Check known public deployment outputs with bounded propagation retries."""

from __future__ import annotations

import http.client
import subprocess
import sys
import time
from pathlib import Path


def fetch(host: str, path: str) -> tuple[int, bytes]:
    client = http.client.HTTPSConnection(host, timeout=12)
    try:
        client.request("GET", path, headers={"Cache-Control": "no-cache"})
        response = client.getresponse()
        return response.status, response.read()
    finally:
        client.close()


def check(target: str) -> bool:
    if target == "worker":
        status, body = fetch("api.lyeutsaon.com", "/prices")
        return status == 400 and b"Missing required query param: symbols" in body
    if target != "pages":
        raise ValueError("Unknown deployment")
    sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    host = Path("CNAME").read_text().strip()
    for name in (
        "sw.js",
        "index.html",
        "calendar/index.html",
        "terminal/index.html",
        "position/index.html",
    ):
        result, content = fetch(host, f"/{name}?revision={sha}")
        if result != 200 or content != Path(name).read_bytes():
            print(f"{name} mismatch for {sha} (HTTP {result})")
            return False
    return f"fund-cache-{sha}" in Path("sw.js").read_text()


def main(target: str) -> int:
    for attempt in range(5):
        try:
            if check(target):
                print(f"{target} deployment check passed")
                return 0
        except (OSError, http.client.HTTPException) as exc:
            print(exc)
        if attempt < 4:
            time.sleep(15)
    print(f"{target} deployment check failed. Inspect the live revision and newer runs.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
