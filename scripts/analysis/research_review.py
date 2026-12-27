"""Review private draft claims and record research decisions after independent checks."""

from __future__ import annotations

from typing import Any

from scripts.analysis.research_notes import parse

Row = dict[str, Any]


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def field(row: Row, key: str) -> str:
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {key}")
    return value


def objection(draft: str, issue: Row) -> Row:
    """Suggest a precise correction. Never apply edits or clear a driver hold."""
    heading = field(issue, "heading")
    passage = field(issue, "passage")
    remedy = field(issue, "remedy")
    require(remedy in ("correct_citation", "withdraw", "reopen"), "Unknown remedy")
    if remedy == "correct_citation":
        field(issue, "correction")
    if remedy == "reopen":
        field(issue, "driver")
    matches = [row for row in parse(draft) if row["heading"] == heading and passage in row["raw"]]
    if len(matches) != 1 or matches[0]["raw"].count(passage) != 1:
        return dict(issue=issue, blocked="Missing or ambiguous passage")
    return dict(issue=issue, line=matches[0]["line"], original=matches[0]["raw"])


def review(draft: str, answer: Row) -> Row:
    """Return objections or an extractive summary of independently reviewed text."""
    issues = answer["objections"]
    require(isinstance(issues, list), "Supply review objections")
    if issues:
        return dict(repairs=[objection(draft, issue) for issue in issues])
    require(answer["verdict"] == "PASS", "Independent confirmation pending")
    lines = draft.splitlines()
    selected = answer["overviewLines"]
    require(
        isinstance(selected, list)
        and 0 < len(selected) <= 8
        and all(type(i) is int and 1 <= i <= len(lines) and lines[i - 1].strip() for i in selected),
        "Select reviewed lines from the draft",
    )
    decision = answer["decision"]
    action = field(decision, "action")
    require(action in {"continue", "pause", "stop"}, "Unknown research decision")
    require(type(decision["conflict"]) is bool, "Specify unresolved conflicts")
    return dict(
        overview=[lines[i - 1] for i in selected],
        decision=dict(
            action=action,
            tentative=decision["conflict"],
            reason=field(decision, "reason"),
            blocker=field(decision, "blocker"),
            trigger=field(decision, "trigger"),
        ),
    )
