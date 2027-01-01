"""Check narrow exceptions against full Git blobs without loading proposed code."""

import ast
import hashlib
import json
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from typing import Any

from scripts.agents.outcome_review import changed_blobs
from scripts.agents.review import DATA_LOGIC, risk, skill_markdown

MONITOR = "valuation/monitor_reviews.json"
Row = dict[str, Any]


def _unique(pairs: list[tuple[str, Any]]) -> Row:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate monitor field")
    return result


def _progress_row(old: Row, new: Row, today: date) -> bool:
    # Preserve the reviewed identity, status, blocker and publication fingerprint.
    return bool(
        set(old) == {"checked", "next", "status", "blocker", "fingerprint"}
        and old["status"]
        in {"INVESTIGATING", "WAITING_FOR_EVIDENCE", "RESEARCHED_NO_CHANGE", "PR_OPEN"}
        and old["blocker"] != "POLICY"
        and re.fullmatch("[a-f0-9]{64}", old["fingerprint"])
        and date.fromisoformat(old["checked"]) < today
        and date.fromisoformat(old["next"]) <= today
        and new
        == dict(old, checked=today.isoformat(), next=(today + timedelta(days=1)).isoformat())
    )


def _reviewed_warning(aid: str, old: Row, new: Row, alert: Row, today: date) -> bool:
    """Bind a recheck to today's published warning. Never clear an alert or alter policy."""
    if set(old) != {"checked", "next", "status", "blocker", "fingerprint"}:
        return False
    checked = date.fromisoformat(old["checked"])
    due = date.fromisoformat(old["next"])
    if not checked <= today or not 0 <= (due - checked).days <= 30:
        return False
    if not re.fullmatch("[0-9a-f]{64}", old["fingerprint"]):
        return False
    raw = json.dumps(alert, sort_keys=True, separators=(",", ":"), allow_nan=False)
    fingerprint = hashlib.sha256(raw.encode()).hexdigest()
    expected = dict(
        old, checked=str(today), next=str(today + timedelta(days=1)), fingerprint=fingerprint
    )
    same = fingerprint == old["fingerprint"]
    if aid.startswith(("CAP_BREACH:", "CAP_POLICY_DRIFT:")):
        return (
            (not same or due <= today)
            and old["status"] == "HUMAN_DECISION"
            and old["blocker"] == "POLICY"
            and new == expected
        )
    if same:
        return _progress_row(old, new, today)
    if aid.startswith("INPUT_REVIEW:"):
        return (
            old["status"] == "WAITING_FOR_EVIDENCE"
            and old["blocker"] in {"FORECAST_ORIGIN", "UNDERWRITING"}
            and new == expected
        )
    if not aid.startswith("RESEARCH:") or old["blocker"] != "UNDERWRITING":
        return False
    statuses = {v["status"] for v in alert["research"]["checks"].values()}
    return (
        old["status"] == "PR_OPEN"
        and "PASS" in statuses
        and bool(statuses & {"PENDING", "UNKNOWN"})
        and statuses <= {"PASS", "PENDING", "UNKNOWN"}
        and new == dict(expected, status="WAITING_FOR_EVIDENCE")
    )


def _published_refresh(base: str, changed: list[str], old: Row, new: Row, today: date) -> bool:
    if not re.fullmatch("[0-9a-f]{40}", base):
        return False
    raw = subprocess.check_output(["git", "show", f"{base}:data/analysis/alerts.json"], timeout=30)
    report = json.loads(raw, object_pairs_hook=_unique)
    alerts = {a["id"]: a for a in report["alerts"] if a["severity"] == "WARN"}
    return (
        report["asOf"] == str(today)
        and len({a["id"] for a in report["alerts"]}) == len(report["alerts"])
        and all(_reviewed_warning(k, old[k], new[k], alerts[k], today) for k in changed)
    )


def progress_only(paths: set[str], base: str, head: str) -> bool:
    if paths != {MONITOR}:
        return False
    try:
        before, after = changed_blobs(paths, base, head)
        old, new = (
            json.loads(tree[MONITOR], object_pairs_hook=_unique) for tree in (before, after)
        )
        if not isinstance(old, dict) or not isinstance(new, dict) or old.keys() != new.keys():
            return False
        today = datetime.now(timezone.utc).date()
        changed = [k for k in old if old[k] != new[k]]
        dates_only = all(_progress_row(old[k], new[k], today) for k in changed)
        return bool(changed) and (dates_only or _published_refresh(base, changed, old, new, today))
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
        OSError,
        subprocess.SubprocessError,
    ):
        return False


def _executable(blob: bytes) -> str:
    if len(blob) > 500_000:
        raise ValueError("Large file")
    return ast.dump(ast.parse(blob, type_comments=True), include_attributes=True)


def comments_only(paths: set[str], base: str, head: str) -> bool:
    """Require existing Python files and identical executable syntax and positions."""
    if not 0 < len(paths) <= 10 or not all(
        p.startswith("scripts/") and p.endswith(".py") for p in paths
    ):
        return False
    try:
        before, after = changed_blobs(paths, base, head)
        return all(_executable(before[p]) == _executable(after[p]) for p in paths)
    except (
        ValueError,
        TypeError,
        KeyError,
        SyntaxError,
        RecursionError,
        OSError,
        subprocess.CalledProcessError,
    ):
        return False


def regression_hold(
    paths: set[str], files: list[Row], base: str, head: str, body: str
) -> str | None:
    added = [f["filename"] for f in files if f.get("additions", 0) > 0]
    if paths & DATA_LOGIC:
        if f"<!-- data-logic: independently-verified {head} -->" not in body.splitlines():
            return "missing current nonvisual data and rendering verification"
        if not any(p.startswith("tests/js/") and p.endswith(".test.js") for p in added):
            return "R3 data logic requires JS regression tests"
    if any(risk(p) == 3 and not skill_markdown(p) and p not in DATA_LOGIC for p in paths):
        if not any(p.startswith("tests/python/test_") and p.endswith(".py") for p in added):
            if not comments_only(paths, base, head):
                return "R3 requires regression tests on the reviewed commit"
    return None
