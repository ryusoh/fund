"""Assignment routing and recovery advice. Routes never authorize transitions."""

from __future__ import annotations

import json
import subprocess
import time

from scripts.agents import findings, review
from scripts.agents.work_orders import GateItem


class Stale(ValueError):
    """The input no longer matches the reserved assignment or checkpoint."""


def recovery(phase: str, exc: Exception) -> dict[str, str]:
    if isinstance(exc, PermissionError):
        kind, action = "permission", "Stop and inspect permissions"
    elif isinstance(exc, subprocess.TimeoutExpired):
        kind, action = "timeout", "Check cleanup and resume the saved checkpoint"
    elif isinstance(exc, (findings.InvalidOutput, json.JSONDecodeError, UnicodeDecodeError)):
        kind, action = "invalid-output", "Correct the adapter response and resume"
    elif isinstance(exc, Stale):
        kind, action = "stale", "Revalidate the assignment and patch before resuming"
    elif isinstance(exc, (OSError, subprocess.SubprocessError)):
        kind, action = "environment", "Repair the environment and resume"
    else:
        kind, action = "guard", "Inspect the failed precondition before resuming"
    return dict(phase=phase, category=kind, action=action)


def phase_of(g: GateItem) -> str:
    if g.status == "REVIEW":
        return "review"
    if g.pending_check:
        return "check"
    return "repair" if g.repairs or g.digest else "build"


def route(g: GateItem, blocked: str = "", pause: dict[str, str] | None = None) -> tuple[str, str]:
    mode, action = _route(g, blocked)
    if pause and mode in {"diagnose", "review", "build", "repair", "check"}:
        return pause["category"], f'{pause["phase"]} · {pause["action"]}'
    return mode, action


def _route(g: GateItem, blocked: str) -> tuple[str, str]:
    if g.status == "ESCALATED":
        return "escalate", "Inspect repeated or exhausted repairs"
    if g.status == "IN_PROGRESS" and g.expires <= time.time():
        return "expired", "Inspect the lease and recover explicitly"
    if g.status == "PENDING":
        return ("wait", blocked) if blocked else ("plan", "Verify prerequisites and claim")
    if g.status == "REVIEW" and g.reviewer:
        try:
            review.ready(g)
        except ValueError as exc:
            return "hold", str(exc)
        return "integrate", "Revalidate evidence before integration"
    if g.status in ("IN_PROGRESS", "REVIEW"):
        phase = phase_of(g)
        if phase in ("build", "repair") and g.builder_image and g.attempts >= 3:
            return "escalate", "Inspect exhausted builder budget"
        return (
            phase,
            {
                "build": "Implement the scoped order",
                "repair": "Address findings and repeat the agreed check",
                "check": "Verify the checkpoint and replay",
                "review": "Review the submitted digest independently",
            }[phase],
        )
    return {
        "FAILED": ("diagnose", "Inspect failed assignment"),
        "DONE": ("observe", "Verify delivery and record observed outcomes"),
        "SKIPPED": ("skip", "Cannot satisfy prerequisites"),
    }.get(g.status, ("hold", "Inspect unknown state"))
