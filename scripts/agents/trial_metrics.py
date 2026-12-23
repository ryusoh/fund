"""Local evidence and matched comparisons for host-managed historical trials."""

from __future__ import annotations

import json
import math
import os
import statistics
import tempfile
from pathlib import Path
from typing import Any

Row = dict[str, Any]


def freeze(path: Path, value: Any) -> None:
    """Publish complete JSON once, allowing identical retries after checker failures."""
    payload = (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        source = Path(tmp) / "snapshot"
        source.write_bytes(payload)
        source.chmod(0o600)
        try:
            os.link(source, path)
        except FileExistsError:
            if path.read_bytes() != payload:
                raise ValueError(
                    f"{path.name} changed. Use a fresh experiment identifier."
                ) from None


def _metadata(rows: list[Row]) -> list[Row]:
    return [
        {k: v for k, v in row.items() if k not in {"passed", "checks", "follow_up"}} for row in rows
    ]


def retain(folder: Path, rows: list[Row]) -> None:
    """Share only comparison records across linked checkouts. Publish results last."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    freeze(folder / "submissions.json", _metadata(rows))
    freeze(folder / "results.json", rows)


def load(folder: Path) -> list[Row]:
    """Require the original submission metadata, including the experiment name."""
    results = json.loads((folder / "results.json").read_text())
    if not isinstance(results, list) or not all(
        isinstance(row, dict) and row.get("run") == folder.name for row in results
    ):
        raise ValueError("Invalid or legacy results for this experiment")
    recorded = json.loads((folder / "submissions.json").read_text())
    if recorded != _metadata(results):
        raise ValueError("Submission metadata changed")
    return results


def _valid(row: Row, cases: list[str]) -> bool:
    checks = row["checks"]
    attempts = row["attempts"]
    cost = row["cost_usd"]
    return (
        set(checks) == set(cases)
        and all(type(x) is bool for x in checks.values())
        and row["passed"] == sum(checks.values())
        and type(row["follow_up"]) is bool
        and 0 <= row["build_seconds"] <= row["elapsed_seconds"] < math.inf
        and (cost is None or 0 <= cost < math.inf)
        and (attempts is None if row["arm"] == "plain" else set(attempts) == set(cases))
        and all(
            type(a[k]) is int and a[k] >= 0
            for a in (attempts or {}).values()
            for k in ("repairs", "failed_checks")
        )
    )


def _arm(rows: list[Row], cases: list[str]) -> Row:
    successes = {case: sum(r["checks"][case] for r in rows) for case in cases}
    total = len(rows) * len(cases)
    passed = sum(r["passed"] for r in rows)
    attempts = [
        (r["checks"][case], counts) for r in rows for case, counts in (r["attempts"] or {}).items()
    ]
    repaired = [ok for ok, counts in attempts if counts["repairs"]]
    first = sum(
        ok and not counts["repairs"] and not counts["failed_checks"] for ok, counts in attempts
    )
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    review_gaps = [r["finished"] - r["submitted"] for r in rows if r["arm"] == "team"]
    return {
        "median_review_gap_seconds": statistics.median(review_gaps) if review_gaps else None,
        "passed": [passed, total],
        "cases": {case: [count, len(rows)] for case, count in successes.items()},
        "passed_at_least_once": [sum(n > 0 for n in successes.values()), len(cases)],
        "passed_every_time": [sum(n == len(rows) for n in successes.values()), len(cases)],
        "all_cases_passed": [sum(r["passed"] == len(cases) for r in rows), len(rows)],
        "first_pass": [first, total] if attempts else None,
        "after_repair": [sum(repaired), len(repaired)] if repaired else None,
        "follow_up": [sum(r["follow_up"] for r in rows), len(rows)],
        "median_build_seconds": statistics.median(r["build_seconds"] for r in rows),
        "median_elapsed_seconds": statistics.median(r["elapsed_seconds"] for r in rows),
        "cost_samples": len(costs),
        "cost_per_pass_usd": sum(costs) / passed if len(costs) == len(rows) and passed else None,
    }


def report(groups: list[list[Row]], arms: tuple[str, ...], cases: list[str]) -> Row:
    """Use complete repetitions only. Never pool different models, graders or suites."""
    try:
        first = groups[0][0]
        cohort = {key: first[key] for key in ("model", "checker", "suite")}
        if len(groups) > 1 and not cohort["model"]:
            raise ValueError("Record the model for repeated comparisons")
        seen = set()
        observations = set()
        for rows in groups:
            if [r["arm"] for r in rows] != list(arms):
                raise ValueError("Incomplete comparison")
            run = rows[0]["run"]
            if not run or run in seen:
                raise ValueError("Duplicate or missing run")
            seen.add(run)
            for row in rows:
                if (
                    row["run"] != run
                    or any(row[k] != v for k, v in cohort.items())
                    or not _valid(row, cases)
                ):
                    raise ValueError("Incompatible or invalid observations")
                observation = (row["arm"], row["started"], row["submission"])
                if observation in observations:
                    raise ValueError("Reused historical submission across runs")
                observations.add(observation)
        pairs = {}
        for i, arm in enumerate(arms[1:], 1):
            # Compare identical cases within each repetition, never unmatched totals.
            outcomes = [
                (rows[i]["checks"][case], rows[0]["checks"][case])
                for rows in groups
                for case in cases
            ]
            pairs[arm] = dict(
                gained=sum(a and not b for a, b in outcomes),
                lost=sum(b and not a for a, b in outcomes),
                tied=sum(a == b for a, b in outcomes),
            )
        return dict(
            **cohort,
            versus_plain=pairs,
            runs=len(groups),
            experiments=sorted(seen),
            arms={arm: _arm([rows[i] for rows in groups], cases) for i, arm in enumerate(arms)},
        )
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid or legacy historical trial format") from exc
