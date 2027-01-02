"""Attach first-observation dates to this run's verified mutation findings."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Iterator
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

Row = dict[str, Any]
JS = Path("reports/mutation")
PY = Path("mutants")


def _id(*fields: Any) -> str:
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def _scheduled_ranges() -> dict[str, list[tuple[int, int]]]:
    """Use the literal file and line ranges passed to Stryker by the scheduler."""
    ranges: dict[str, list[tuple[int, int]]] = {}
    for target in os.environ.get("JS_SCOPE", "").split(","):
        match = re.fullmatch(r"((?:js/|worker/src/)[^:,]+\.js|sw\.js)(?::(\d+)-(\d+))?", target)
        if not match:
            raise ValueError(f"Invalid scheduled target: {target}")
        path, start, end = match.groups()
        first, last = int(start or 1), int(end or sys.maxsize)
        if not 1 <= first <= last:
            raise ValueError(f"Invalid scheduled line range: {target}")
        ranges.setdefault(path, []).append((first, last))
    return ranges


def _javascript() -> Iterator[Row]:
    ranges = _scheduled_ranges()
    report = json.loads((JS / "mutation.json").read_text())
    tests = {
        item["id"]: f"{path}::{item['name']}"
        for path, suite in report.get("testFiles", {}).items()
        for item in suite["tests"]
    }
    for path, file in report["files"].items():
        if path not in ranges:
            continue
        lines = file["source"].split("\n")
        for item in file["mutants"]:
            location = item["location"]
            start, end = location["start"]["line"], location["end"]["line"]
            # Incremental reports retain older mutants outside the current ranges.
            if not any(first <= start <= end <= last for first, last in ranges[path]):
                continue
            # Stryker renumbers mutants and tests when its input scope changes.
            identity = _id(
                path, location, item["mutatorName"], item.get("replacement"), lines[start - 1 : end]
            )
            covered = item.get("coveredBy", [])
            yield {
                "path": path,
                "id": identity,
                "mutant": item["id"],
                "status": item["status"],
                "singleTest": tests.get(covered[0]) if len(covered) == 1 else None,
            }


def _python() -> Iterator[Row]:
    # merge() validated this exact partition, including the killed mutants omitted in the summary.
    plan = json.loads((PY / "plan.json").read_text())
    results: dict[str, str] = {}
    for part in Path("parts").rglob("mutmut-results.txt"):
        for line in part.read_text().splitlines():
            key, raw = line.strip().rsplit(": ", 1)
            if key in results:
                raise ValueError(f"Duplicate observation for {key}")
            results[key] = raw
    for path, data in plan["files"].items():
        module = path.removesuffix(".py").replace("/", ".").removesuffix(".__init__")
        for key in data["shards"]:
            function = key.partition("__mutmut_")[0]
            # A changed function can reuse the same mutant number.
            signature = data["hashes"][function.removeprefix(module + ".")]
            status = results.pop(key, None)
            if status is None or status in {
                "not checked",
                "check was interrupted by user",
            }:
                raise ValueError(f"Incomplete observation for {key}")
            yield {
                "path": path,
                "id": _id(key, signature),
                "mutant": key,
                "status": status,
                "singleTest": plan["singleTests"].get(function),
            }
    if results:
        raise ValueError("Unexpected observations outside the plan")


# Group reports by financial subsystem, independently of the outcome of a run.
_DOMAINS = {
    "fx": {"fxObservation", "fx_history", "fetch_forex"},
    "portfolio": {"portfolio_kelly", "portfolio_stability", "risk_alerts", "holdings"},
    "valuation": {
        "valuation_risk",
        "belief_gap",
        "scenario_math",
        "xbrl_fundamentals",
        "eventModel",
        "bayes",
        "realtimeData",
    },
    "performance": {
        "equity_ledger",
        "step04_compute_holdings",
        "step06_compute_twrr",
        "sessionReturns",
        "performanceCurrency",
        "drawdown",
        "calculate_ratios",
        "sharpe_stats",
        "factor_attribution",
    },
}


def _risk_domain(path: str) -> str:
    name = Path(path).stem
    return next((domain for domain, modules in _DOMAINS.items() if name in modules), "other")


def _observe(row: Row, state: Row, today: date) -> Row:
    key = row["id"]
    previous = state.get(key, {})
    since = previous.get("firstSurvived")
    new = row["status"].lower() == "survived" and not since
    if new:
        since = today.isoformat()
    dates = {
        "firstSeen": previous.get("firstSeen", today.isoformat()),
        "firstSurvived": since,
        "lastSeen": today.isoformat(),
    }
    # A timeout, skipped run or omitted module cannot establish a kill.
    if row["status"].lower() == "killed":
        state.pop(key, None)
    else:
        state[key] = {**dates, "status": row["status"]}
    return {
        **row,
        **dates,
        "riskDomain": _risk_domain(row["path"]),
        "newSurvivor": new,
        "ageDays": (today - date.fromisoformat(since)).days if since else None,
        "previousStatus": previous.get("status"),
    }


def record(tool: str, today: date) -> None:
    folder, read = {"mutmut": (PY, _python), "stryker": (JS, _javascript)}[tool]
    findings = list(read())
    if not findings or len({r["id"] for r in findings}) != len(findings):
        raise ValueError("Expected distinct observations from this run")
    cache = Path(".mutation-state") / f"{tool}.json"
    state = json.loads(cache.read_text()) if cache.exists() else {}
    rows = [_observe(row, state, today) for row in findings]
    report = {
        "tool": tool,
        "run": os.environ["GITHUB_RUN_ID"],
        "commit": os.environ["GITHUB_SHA"],
        "historyAvailable": cache.exists(),
        "counts": Counter(r["status"] for r in rows),
        "observations": rows,
    }
    (folder / "observations.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(state, sort_keys=True) + "\n")
    print(f"{tool}: {sum(r['newSurvivor'] for r in rows)} new survivors, {report['counts']}")


if __name__ == "__main__":
    record(sys.argv[1], datetime.now(timezone.utc).date())
