"""Display reviewed public metadata separately from the private journal and risk rules."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from scripts.analysis.valuation_snapshot import digest
from scripts.utils import strict_json

Row = dict[str, Any]
STATES = (
    "INVESTIGATING",
    "WAITING_FOR_EVIDENCE",
    "RESEARCHED_NO_CHANGE",
    "PR_OPEN",
    "HUMAN_DECISION",
)
BLOCKERS = {
    "EPS_BASIS": "Fiscal period and EPS basis",
    "FORECAST_ORIGIN": "Original forecast direction",
    "FILING_REVIEW": "Filing acknowledgement",
    "UNDERWRITING": "Outstanding underwriting checks",
    "POLICY": "Owner decision",
    "MODEL": "New model evidence",
    "SOURCE": "Primary source",
    "PIPELINE": "Pipeline recovery",
    "REVIEW": "Independent review",
    "MERGE": "Merge and verification",
    "NONE": "None",
}


def load(directory: Path) -> Row:
    """An unavailable progress report must never block the risk report."""
    try:
        rows = strict_json.loads((directory / "monitor_reviews.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rows if isinstance(rows, dict) else {}


def _day(value: Any) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Invalid review date")
    return date.fromisoformat(value)


def valid(aid: str, row: Any, today: date) -> bool:
    """Reject extra fields, free text and future claims before rendering anything."""
    if not isinstance(row, dict) or not re.fullmatch(r"[A-Z0-9_]+:[A-Za-z0-9_.:-]+", aid):
        return False
    try:
        checked = _day(row.get("checked"))
        if checked > today:
            return False
        if row.get("status") == "VERIFIED_FIXED":
            return (
                set(row) == {"checked", "status", "pr"} and type(row["pr"]) is int and row["pr"] > 0
            )
        return (
            set(row) == {"status", "checked", "next", "fingerprint", "blocker"}
            and row["status"] in STATES
            and isinstance(row["blocker"], str)
            and row["blocker"] in BLOCKERS
            and isinstance(row["fingerprint"], str)
            and re.fullmatch("[a-f0-9]{64}", row["fingerprint"]) is not None
            and 0 <= (_day(row["next"]) - checked).days <= 30
        )
    except ValueError:
        return False


def progress(alert: Row, rows: Row, today: date) -> str:
    """Keep a past investigation visible without applying it to a changed condition."""
    aid = alert["id"]
    row: Row = rows.get(aid, {})
    if not valid(aid, row, today):
        return "`UNASSESSED` · Last — · Review needed · Next daily pass"
    last = row["checked"]
    if row.get("fingerprint") != digest(alert):
        return f"`RECHECK` · Last {last} · Changed or recurring alert · Next daily pass"
    due = " **DUE**" if row["next"] <= today.isoformat() else ""
    return f"`{row['status']}` · Last {last} · {BLOCKERS[row['blocker']]} · Next {row['next']}{due}"


def verified(rows: Row, active: set[str], today: date) -> list[str]:
    """Only reviewed fix receipts appear in the last seven days of history."""
    eligible = [
        aid
        for aid, row in rows.items()
        if aid not in active
        and valid(aid, row, today)
        and row["status"] == "VERIFIED_FIXED"
        and (today - _day(row["checked"])).days < 7
    ]
    return [
        f"- `{aid}` · `VERIFIED_FIXED` · {rows[aid]['checked']} · #{rows[aid]['pr']}"
        for aid in sorted(eligible, key=lambda key: (rows[key]["checked"], key), reverse=True)[:10]
    ]
