"""Small, untrusted observations for the next isolated builder. Never retain raw logs."""

from __future__ import annotations

import re
import subprocess

from scripts.agents.work_orders import GateItem

# Accept assertion-shaped lines only. Discard paths, free-form messages and long values.
_VALUE = r"""(?:-?\d{1,9}(?:\.\d{1,9})?|True|False|None|null|true|false|'[a-zA-Z ]{0,16}'|"[a-zA-Z ]{0,16}")"""
_ASSERTION = re.compile(
    rf"(?:E\s+)?(?:assert {_VALUE} [!=<>]=? {_VALUE}|(?:Expected|Received|Actual):\s*{_VALUE}|AssertionError: {_VALUE} != {_VALUE})",
    re.I,
)
_TEST = re.compile(r"(?:FAILED|ERROR) (?:[\w./-]+/)?(test_\w{1,64}\.py(?:::\w{1,64}){0,2})")
_PRIVATE = re.compile(r"token|auth|secret|password|credential|bearer|private|api.?key|cookie", re.I)


def diagnostic(exc: subprocess.CalledProcessError) -> str:
    facts: list[str] = []
    for data in (exc.stdout, exc.stderr):
        if not data:
            continue
        chunk = data[-8192:]
        text = chunk.decode(errors="replace") if isinstance(chunk, bytes) else chunk
        for line in text.splitlines():
            line = line.strip()
            if len(line) > 160 or _PRIVATE.search(line):
                continue
            test = _TEST.fullmatch(line)
            if test or _ASSERTION.fullmatch(line):
                facts.append(test[1] if test else line)
    return " | ".join(dict.fromkeys(facts))[:480]


def approach(value: object) -> str:
    if isinstance(value, str) and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9 ,.-]{0,119}", value):
        if not _PRIVATE.search(value):
            return value
    return ""


def failed(g: GateItem, code: int, detail: str) -> None:
    failure = dict(patch=g.pending_check, exit=str(code), diagnostic=detail)
    stalled = any(all(old[k] == v for k, v in failure.items()) for old in g.check_history)
    g.check_history = [*g.check_history[-2:], dict(failure, approach=g.approach)]
    g.digest, g.pending_check = g.pending_check, ""
    g.notes = (
        f"Verification failed with exit {code}. Fix the implementation without weakening the check."
    )
    if stalled:
        g.status = "ESCALATED"
        g.notes = "Repeated failed check on the same patch. Inspect the diagnosis and check."
