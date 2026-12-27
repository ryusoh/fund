"""Local dev server with cache-busting headers.

Usage:  python3 scripts/dev/dev_server.py [port]   (default 8000)

Serves the repo root with Cache-Control: no-store so the browser
always fetches fresh files — no stale disk-cache surprises.
"""

import hashlib
import http.server
import json
import sys
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


def _snapshot(path: Path) -> tuple[dict, str]:
    # The standalone dev server runs without the research environment.
    record = json.loads(path.read_text())
    row = record["snapshot"]
    digest = hashlib.sha256(json.dumps(row, sort_keys=True, allow_nan=False).encode()).hexdigest()
    if digest != record["digest"]:
        raise ValueError("Invalid snapshot")
    return row, digest


def _buy_cues(plan: dict) -> dict:
    schedule = plan["schedules"]["baseC"]
    cues = {}
    for symbol in set(schedule["orders"]) | set(schedule["pending"]):
        order = schedule["orders"].get(symbol)
        pending = schedule["pending"].get(symbol)
        if order and order["amount"] <= 0:
            continue
        parent = (order or pending)["parent"]
        new = parent == f'{plan["entry"]}/{symbol}/baseC'
        signal = plan["signals"].get(symbol) if new else None
        if new and (not signal or signal.get("fallback")):
            continue
        cue = {"kind": "full" if new else "balance"}
        if pending:
            cue = {"kind": "split" if order else "wait", "due": pending["due"]}
        if signal:
            cue["sector"] = signal["proxy"]
            if signal.get("start") and signal.get("through"):
                cue.update(start=signal["start"], through=signal["through"])
            cue["gap"] = (signal["stock"] - signal["sector"]) * 100
        cues[symbol] = cue
    return cues


def _paper_timing(folder: Path, now: datetime) -> dict:
    # Only the exact registered plan referenced by the latest private report is eligible.
    report, _ = _snapshot(folder / "latest.json")
    if (
        not report["entry"]
        or report["gap"]
        or not report["researchOnly"]
        or report["livePromotion"]
    ):
        return {}
    stamp = datetime.fromisoformat(report["asOf"])
    entry = datetime.strptime(report["entry"], "%Y-%m-%d").date()
    # Match the timing study's noon registration cutoff, including early-close days.
    close = datetime.combine(entry, time(12), ZoneInfo("America/New_York"))
    if not stamp <= now < close:
        return {}
    plan, digest = _snapshot(folder / "plans" / f"{entry}_{stamp.date()}.json")
    if (
        digest != report["planDigest"]
        or plan["entry"] != report["entry"]
        or plan["version"] != report["version"]
        or plan["version"] != "timing-v1"
    ):
        return {}
    return {"entry": str(entry), "expires": close.isoformat(), "cues": _buy_cues(plan)}


class NoCacheHandler(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        # Both GET and HEAD use send_head, including paths through directory symlinks.
        root = Path(self.directory)
        path = Path(self.translate_path(self.path)).resolve()
        if path.is_relative_to((root / ".agents/state").resolve()):
            self.send_error(404)
            return None
        return super().send_head()

    def do_GET(self):
        if self.path != "/__fund/timing":
            return super().do_GET()
        port = self.server.server_port
        if (
            self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}
            or self.headers.get("Sec-Fetch-Site") != "same-origin"
        ):
            self.send_error(404)
            return
        try:
            data = _paper_timing(
                Path(self.directory) / ".agents/state/valuation_timing", datetime.now(timezone.utc)
            )
            payload = json.dumps(data, allow_nan=False).encode()
        except (OSError, KeyError, TypeError, ValueError, AttributeError):
            payload = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    # ThreadingHTTPServer: browsers open parallel connections; a serial server
    # stalls them into ERR_CONNECTION_TIMED_OUT on asset-heavy pages.
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), NoCacheHandler) as srv:
        print(f"Dev server at http://127.0.0.1:{port or srv.server_port}  (no-cache)", flush=True)
        srv.serve_forever()
