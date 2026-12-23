"""Compare dated delivery inspections in the private assignment journal.

Run python3 -m scripts.agents.cohort at baseline and keep the returned
sequence. Repeat with --through SEQUENCE in this checkout after a week.
Only explicit inspections with evidence count. Delivery links establish
membership even before a part has an outcome. Unknown legacy status
keeps a part in scope. For a legacy overlap, supply --baseline-feedback
with a saved bin/agent feedback JSON report from this checkout at or
before the cutoff. Only an exact failed attempt with a confirmed replacement
can be excluded. Keep the same archive for each comparison. Older journals without
inspection events show no inspected deliveries. This command grants no approvals.
"""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from scripts.agents import registry

Row = dict[str, Any]
Part = tuple[str, int]
Attempt = tuple[str, int, str, str]
WEEK = 7 * 86400


def _result(parts: dict[Part, Row], missing: int = 0) -> str:
    results = {r["result"] for r in parts.values()}
    for finding in ("reverted", "defect"):
        if finding in results:
            return finding
    return "missing" if missing else "clean"


def _followup(sha: str, baseline: dict[Part, Row], later: list[Row], now: float) -> Row:
    due = max(e["observed"] for e in baseline.values()) + WEEK
    checked: dict[Part, Row] = {}
    initial = _result(baseline)
    found = False
    for event in later:
        key = (event["task"], event["number"])
        if key not in baseline:
            continue
        if event["kind"] == "assignment":
            _invalidate(checked, key, event)
            continue
        if event["result"] != "clean":
            found = True
        if event["observed"] >= due:
            checked[key] = event
    missing = len(baseline) - len(checked)
    return dict(
        commit=sha,
        baseline=initial,
        due=due,
        followup="pending" if now < due else _result(checked, missing),
        missing=missing if now >= due else 0,
        new_finding=initial == "clean" and found,
    )


def _invalidate(parts: dict[Part, Row], key: Part, event: Row) -> None:
    # Outcome corrections can be saved without a new dated inspection.
    if key in parts and parts[key]["result"] != event.get("outcome"):
        del parts[key]


def _usable(event: Row, now: float) -> bool:
    if not event.get("commit") or event["observed"] > now:
        return False
    if event["kind"] == "assignment":
        return event["status"] in ("DONE", "SKIPPED")
    return (
        event["kind"] == "inspection"
        and event.get("result") in ("clean", "defect", "reverted")
        and bool(event.get("evidence", "").strip())
    )


def _attempt(row: Row) -> Attempt:
    return row["task"], row["number"], row.get("branch", ""), row["commit"]


def _archived_failures(events: list[Row], through: int, now: float, path: Path) -> set[Attempt]:
    """The feedback event count indexes journal order, not SQLite sequence numbers."""
    report = json.loads(path.read_text())
    count = report["events"]
    if (
        type(count) is not int
        or not 0 < count <= len(events)
        or events[count - 1]["sequence"] > through
    ):
        raise ValueError("Feedback must predate or match the baseline")
    rows = report["assignments"]
    if not isinstance(rows, list) or len({(r["task"], r["number"]) for r in rows}) != len(rows):
        raise ValueError("Expected one feedback row per assignment")
    links = set()
    outcomes = {}
    for event in events[:count]:
        if event["observed"] > now or not event.get("commit"):
            continue
        if event["kind"] == "delivery":
            links.add(_attempt(event))
        elif event["kind"] == "assignment":
            outcomes[_attempt(event)] = event["status"]
    failed = set()
    replaced = set()
    for row in rows:
        if row["multiple_claims"] is not False or not row.get("branch") or not row.get("commit"):
            continue
        attempt = _attempt(row)
        if attempt not in links:
            continue
        if row["status"] == "FAILED":
            failed.add(attempt)
        elif row["status"] in ("DONE", "SKIPPED") and outcomes.get(attempt) == row["status"]:
            replaced.add(row["commit"])
    return {a for a in failed if a[3] in replaced}


def _linked_parts(
    events: list[Row], through: int, now: float, archived: set[Attempt], excluded: list[str]
) -> dict[str, set[Part]]:
    """Include external matches. A known failed attempt may overlap its replacement."""
    expected: dict[str, set[Part]] = defaultdict(set)
    status = {}
    for event in events:
        if event["sequence"] > through or event["observed"] > now:
            continue
        if event["kind"] == "assignment":
            status[event["task"], event["number"], event.get("branch")] = event["status"]
    for event in events:
        if event["kind"] != "delivery" or event["sequence"] > through or event["observed"] > now:
            continue
        key = (event["task"], event["number"])
        known = status.get((*key, event.get("branch")))
        if known is None and _attempt(event) in archived:
            excluded.append(event["commit"])
        elif known != "FAILED":
            expected[event["commit"]].add(key)
    return expected


def compare(events: list[Row], through: int, now: float, feedback: Path | None = None) -> Row:
    """Freeze assignment identities and the last inspection per part in journal order."""
    archived = _archived_failures(events, through, now, feedback) if feedback else set()
    excluded: list[str] = []
    expected = _linked_parts(events, through, now, archived, excluded)
    initial: dict[str, dict[Part, Row]] = defaultdict(dict)
    later: dict[str, list[Row]] = defaultdict(list)
    for event in events:
        if not _usable(event, now):
            continue
        sha = event["commit"]
        key = (event["task"], event["number"])
        if event["sequence"] > through:
            later[sha].append(event)
        elif event["kind"] == "assignment":
            expected[sha].add(key)
            _invalidate(initial[sha], key, event)
        else:
            initial[sha][key] = event
    rows = [
        _followup(sha, parts, later[sha], now)
        for sha, parts in initial.items()
        if expected[sha].issubset(parts)
    ]
    return dict(
        through=through,
        archived_failures=sorted(excluded),
        commits=len(rows),
        incomplete_baselines=len(expected.keys() | initial.keys()) - len(rows),
        incomplete_commits=sorted(
            sha for sha in expected if not expected[sha].issubset(initial.get(sha, {}))
        ),
        baseline=Counter(r["baseline"] for r in rows),
        followup=Counter(r["followup"] for r in rows),
        new_findings=sum(r["new_finding"] for r in rows),
        deliveries=rows,
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=int, help="Last journal sequence in the original cohort")
    parser.add_argument(
        "--baseline-feedback", type=Path, help="Local feedback snapshot at or before cutoff"
    )
    args = parser.parse_args(argv)
    events = registry.events(Path.cwd())
    cutoff = args.through
    if cutoff is None:
        cutoff = events[-1]["sequence"] if events else 0
    elif not any(e["sequence"] == cutoff for e in events):
        parser.error("Baseline sequence absent from this journal")
    try:
        result = compare(events, cutoff, time.time(), args.baseline_feedback)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        parser.error("Cannot verify baseline feedback against this journal")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
