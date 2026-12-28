"""Build private /verify evidence for a pinned, trusted change."""

from __future__ import annotations

import re
import subprocess
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from scripts.agents.completion import ENGINES, LAYOUT, OID, changed_paths, needs_layout
from scripts.agents.gate_guard import worktree_fingerprint
from scripts.agents.review_report import page
from scripts.utils import strict_json

Check = tuple[str, str, str]


def fingerprint() -> str:
    # Includes the raw staged diff with full object IDs, even for masked edits.
    return worktree_fingerprint(Path.cwd())


def _fields(data: dict[str, Any], base: str) -> dict[str, list[str]]:
    symbols = data["tickers"]
    changes = data["changes"]
    if (
        data["base"] != base
        or data["candidate"] != "working tree"
        or not isinstance(symbols, list)
        or not symbols
        or not all(isinstance(s, str) and s for s in symbols)
        or len(set(symbols)) != len(symbols)
        or not isinstance(changes, dict)
        or type(data["changed"]) is not int
        or data["changed"] != len(changes)
        or not set(changes) <= set(symbols)
        or not re.fullmatch("[0-9a-f]{64}", data["frozenInputs"])
        or not re.fullmatch("[0-9a-f]{64}", data["publication"])
        or datetime.fromisoformat(data["asOf"]).utcoffset() is None
    ):
        raise ValueError("Incomparable replay")
    for fields in changes.values():
        if not isinstance(fields, dict) or not fields:
            raise ValueError("Missing changed fields")
        for name, delta in fields.items():
            if not name or not isinstance(delta, dict) or set(delta) != {"before", "after"}:
                raise ValueError("Missing before or after")
    return {symbol: sorted(fields) for symbol, fields in changes.items()}


def impact(base: str, expected: dict[str, list[str]] | None = None) -> Check:
    """Compare declared fields against the full replay. Never copy values or logs to HTML."""
    if not OID.fullmatch(base):
        raise ValueError("Expected a pinned base")
    command = ["bin/fund", "impact", "--base", base]
    try:
        raw = subprocess.check_output(command, stderr=subprocess.PIPE, timeout=180)
        data = strict_json.loads(raw.decode())
        actual = _fields(data, base)
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        return " ".join(command), "BLOCKED", "Frozen replay unavailable or inconsistent"
    declared = {s: sorted(fields) for s, fields in (expected or {}).items()}
    detail = (
        f"Clock {data['asOf']} · publication {data['publication']} · inputs {data['frozenInputs']} · "
        f"{len(actual)} of {len(data['tickers'])} tickers changed. Fields {actual}. "
        f"Expected {declared}. Excludes upstream data, portfolio optimization and research."
    )
    return " ".join(command), "PASS" if actual == declared else "FAIL", detail


def report(
    base_sha: str,
    head_sha: str,
    snapshot: str,
    decision: str,
    summary: str,
    counterargument: str,
    sources: str,
    checks: list[Check],
    *,
    expected: dict[str, list[str]] | None = None,
    price_blind: bool = False,
) -> Path:
    if not OID.fullmatch(head_sha):
        raise ValueError("Expected a pinned head")
    results = list(checks)
    commands = {name for name, _, _ in checks}
    try:
        paths = changed_paths(base_sha, head_sha)
        if not paths or fingerprint() != snapshot:
            raise ValueError("No matching patch")
        if needs_layout(paths) and LAYOUT not in commands:
            results.append((LAYOUT, "BLOCKED", "Missing board and analysis pane check"))
        if paths & ENGINES or expected is not None:
            if price_blind:
                results.append(("Frozen replay", "BLOCKED", "Awaiting registration"))
            else:
                results.append(impact(base_sha, expected))
                if expected and "Impact direction" not in commands:
                    results.append(("Impact direction", "BLOCKED", "Review the declared changes"))
        if fingerprint() != snapshot:
            raise ValueError("Changed during verification")
    except (OSError, ValueError, subprocess.SubprocessError):
        results.append(
            ("Patch identity", "BLOCKED", "Missing, changed or inapplicable baseline or snapshot")
        )
    states = {state for _, state, _ in results}
    status = "BLOCKED"
    if "FAIL" in states:
        status = "FAIL"
    elif checks and states == {"PASS"}:
        status = "VERIFIED"
    body = "".join(
        f"<p>{escape(s)}</p>"
        for s in (summary, counterargument, sources, f"{base_sha} → {head_sha}", snapshot)
    )
    for command, state, reason in results:
        body += (
            f"<details><summary>{escape(state)} · {escape(command)}</summary>"
            f"<p>{escape(reason)}</p></details>"
        )
    return page(
        f"{decision} · {status}",
        body,
        Path("scratch") / f"verify-{head_sha[:12]}.html",
        evidence=f"{snapshot} {base_sha} {status}",
    )
