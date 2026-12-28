"""Private, paired anchor experiments and point-in-time forecast scoring.

Run with python -m scripts.analysis.research_trials. No changes to live assumptions.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from scripts.analysis.annual_plan import digest, require
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_scorecard import freeze
from scripts.utils.strict_json import loads


def packets(plan: Row) -> list[Row]:
    """Randomly assign three separate sessions per block, permuting evidence within blocks."""
    workers = plan["sessions"]
    require(
        len(workers) >= 3 and len(workers) % 3 == 0 and len(set(workers)) == len(workers),
        "Use fresh sessions in triples",
    )
    require(number(plan["anchor"]) and plan["anchor"] > 0, "Need positive treatment anchor")
    rng = random.Random(plan["seed"])
    facts = sorted(set(plan["sources"]))
    require(
        facts and all(isinstance(k, str) and k.strip() for k in facts), "Missing primary sources"
    )
    output = []
    for block in range(len(workers) // 3):
        rng.shuffle(facts)
        shifts = [0.8, None, 1.2]
        rng.shuffle(shifts)
        for i, shift in enumerate(shifts):
            packet = {
                k: plan[k] for k in ("asOf", "symbol", "metric", "unit", "end", "model", "budget")
            }
            packet.update(sources=list(facts), session=workers[block * 3 + i])
            if shift:
                packet["prior"] = round(plan["anchor"] * shift, 8)
            output.append(dict(block=block, key=digest(packet), packet=packet))
    return output


def experiment(plan: Row, answers: Row) -> Row:
    items = packets(plan)
    require(answers.keys() <= {r["key"] for r in items}, "Unknown experiment assignment")
    blocks: dict[int, Row] = defaultdict(dict)
    missing = []
    for row in items:
        key = row["key"]
        x = answers.get(key)
        if x is None:
            missing.append(key)
            continue
        require(number(x) and x > 0, "Need positive estimate")
        arm = row["packet"].get("prior")
        label = "blind" if arm is None else "high" if arm > plan["anchor"] else "low"
        blocks[row["block"]][label] = x
    paired = [
        dict(b, elasticity=math.log(b["high"] / b["low"]) / math.log(1.2 / 0.8))
        for b in blocks.values()
        if len(b) == 3
    ]
    return dict(
        plan=digest(plan),
        scheduled=len(items),
        missing=missing,
        complete=paired,
        meanElasticity=mean(r["elasticity"] for r in paired) if paired else None,
    )


def _probability(value: Any) -> bool:
    return number(value) and 0 <= value <= 1


def _intersection(events: list[Row], prob: float) -> None:
    require(all("allOf" not in e for e in events), "Supply elementary components")
    if len({e["series"] for e in events}) != 1:
        return
    lower = max((e for e in events if e["op"] == "ge"), key=lambda e: e["threshold"], default=None)
    upper = min((e for e in events if e["op"] == "lt"), key=lambda e: e["threshold"], default=None)
    exact = (lower["p"] if lower else 1) + (upper["p"] if upper else 1) - 1
    if lower and upper and lower["threshold"] >= upper["threshold"]:
        exact = 0
    require(abs(prob - exact) < 1e-10, "Contradictory threshold intersection")


def _coherence(events: list[Row]) -> None:
    """Active threshold and conjunction contracts, separately per target and vintage."""
    by_id = {e["eventId"]: e for e in events}
    require(len(by_id) == len(events), "Duplicate active probability")
    for e in events:
        p = e["p"]
        require(_probability(p), "Invalid probability")
        if "allOf" in e:
            require(set(e["allOf"]) <= by_id.keys(), "Missing component event")
            parts = [by_id[i]["p"] for i in e["allOf"]]
            require(
                len(set(e["allOf"])) == len(parts) >= 2
                and e["eventId"] not in e["allOf"]
                and sum(parts) - len(parts) + 1 - 1e-10 <= p <= min(parts),
                "Impossible conjunction",
            )
            _intersection([by_id[i] for i in e["allOf"]], p)
    bounds: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for e in events:
        if "allOf" not in e:
            require(e["op"] in ("ge", "lt") and number(e["threshold"]), "Invalid threshold")
            survival = e["p"] if e["op"] == "ge" else 1 - e["p"]
            bounds[e["series"]].append((e["threshold"], survival))
    for rows in bounds.values():
        rows.sort()
        for (a, p), (b, q) in zip(rows, rows[1:], strict=False):
            require(
                q <= p + 1e-10 and (a != b or abs(p - q) < 1e-10),
                "Inconsistent threshold probabilities",
            )


def _error(estimate: Row, actual: float, threshold: float, scale: float) -> Row:
    point = estimate["point"]
    require(number(point), "Invalid point")
    error = (point - actual) / scale
    losses: Row = dict(
        signed=error, mae=abs(error), underLoss=max(-error, 0), overLoss=max(error, 0)
    )
    if "p" in estimate:
        require(_probability(estimate["p"]), "Invalid event estimate")
        losses["brier"] = (estimate["p"] - int(actual >= threshold)) ** 2
    if "lo" in estimate or "hi" in estimate:
        lo, hi = estimate.get("lo"), estimate.get("hi")
        if not number(lo) or not number(hi) or lo is None or hi is None or lo > hi:
            raise ValueError("Invalid forecast bounds")
        losses.update(
            upperMiss=int(actual > hi),
            lowerMiss=int(actual < lo),
            interval80=(hi - lo + 10 * max(lo - actual, actual - hi, 0)) / scale,
        )
    return losses


def _target(r: Row) -> tuple[str, ...]:
    return tuple(r[k] for k in ("symbol", "metric", "basis", "unit", "end", "scoreGroup"))


def _current(rows: list[Row], today: date) -> list[Row]:
    history: dict[tuple[str, ...], Row] = {}
    for r in sorted(rows, key=lambda v: v["vintage"]):
        key = _target(r)
        vintage = date.fromisoformat(r["vintage"])
        if vintage > today:
            continue
        require(vintage < date.fromisoformat(r["end"]), "Forecast after close")
        old = history.get(key)
        require(
            r.get("supersedes") == (digest(old) if old else None)
            and (not old or r["vintage"] > old["vintage"]),
            "Broken vintage chain",
        )
        if old:
            require(
                all(r[k] == old[k] for k in ("threshold", "scale")) and r.get("reason"),
                "Revisions must retain scoring rules and explain updates",
            )
        _coherence(r.get("events", []))
        require(
            number(r["scale"]) and r["scale"] > 0 and number(r["threshold"]),
            "Invalid scale or event",
        )
        require("agent" in r["arms"], "Missing agent")
        for estimate in r["arms"].values():
            _error(estimate, 0, r["threshold"], r["scale"])
        history[key] = r
    return list(history.values())


def score(data: Row, today: date) -> Row:
    """Evaluate the last pre-close declaration once per fixed target & horizon group."""
    selected = _current(data["forecasts"], today)
    actuals: dict[tuple[str, ...], Row] = {}
    for r in data["outcomes"]:
        filed = date.fromisoformat(r["available"])
        observed = date.fromisoformat(r["observed"])
        if observed > today:
            continue
        require(
            r["verified"] is True
            and r["source"]
            and number(r["value"])
            and date.fromisoformat(r["end"]) < filed <= observed,
            "Unverified realization",
        )
        key = _target(r)[:-1]
        require(key not in actuals, "Duplicate first disclosure")
        actuals[key] = r
    rows = []
    pending = []
    for forecast in selected:
        outcome = actuals.get(_target(forecast)[:-1])
        if not outcome:
            pending.append(digest(forecast))
            continue
        losses = {
            k: _error(v, outcome["value"], forecast["threshold"], forecast["scale"])
            for k, v in forecast["arms"].items()
        }
        rows.append(
            dict(
                target=_target(forecast),
                vintage=forecast["vintage"],
                observed=outcome["observed"],
                errors=losses,
                forecast=digest(forecast),
            )
        )
    groups: dict[tuple[str, ...], list[Row]] = defaultdict(list)
    for row in rows:
        symbol, metric, basis, unit, end, group = row["target"]
        for control in row["errors"].keys() - {"agent"}:
            groups[(metric, basis, unit, group, control)].append(row)
    pairs = []
    for key, group_rows in sorted(groups.items()):
        control = key[-1]
        pair: Row = dict(
            group=key, n=len(group_rows), issuers=len({r["target"][0] for r in group_rows})
        )
        pair["metricPairs"] = {}
        pair["agent"] = {}
        pair[control] = {}
        metrics = sorted({k for v in group_rows for k in v["errors"]["agent"]})
        for k in metrics:
            eligible = [
                r["errors"]
                for r in group_rows
                if k in r["errors"]["agent"] and k in r["errors"][control]
            ]
            pair["metricPairs"][k] = len(eligible)
            if eligible:
                for name in ("agent", control):
                    pair[name][k] = mean(v[name][k] for v in eligible)
        pairs.append(pair)
    return dict(
        asOf=str(today),
        vintages=sum(date.fromisoformat(r["vintage"]) <= today for r in data["forecasts"]),
        pending=pending,
        rows=rows,
        paired=pairs,
        mode="shadow",
    )


def _read(root: Path) -> Row:
    result: Row = {"forecasts": [], "outcomes": []}
    for kind, rows in result.items():
        for path in sorted((root / kind).glob("*.json")):
            row = loads(path.read_text())
            require(path.stem == digest(row), "Changed archive record")
            rows.append(row)
    return result


def record(root: Path, kind: str, row: Row, today: date) -> Row:
    """Never backdate newly observed results or replace a prior decision."""
    data = _read(root)
    timestamp = "vintage" if kind == "forecasts" else "observed"
    require(row[timestamp] == str(today), "Record on the actual observation day")
    if kind == "outcomes":
        require(
            any(_target(f)[:-1] == _target(row)[:-1] for f in data["forecasts"]),
            "Missing registration",
        )
    data[kind].append(row)
    score(data, today)
    key = digest(row)
    freeze(root / kind / (key + ".json"), row)
    return dict(kind=kind, key=key)


def _trial_files(plan: Row) -> Row:
    import hashlib

    return {
        s: hashlib.sha256(Path(s).read_bytes()).hexdigest() for s in sorted(set(plan["sources"]))
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation", choices=["assign", "compare", "score", "register", "observe", "report"]
    )
    parser.add_argument("input", type=Path, nargs="?")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args(argv)
    data = _read(args.root) if args.operation == "report" else loads(args.input.read_text())
    if args.operation in ("score", "report"):
        require(args.as_of, "Pin --as-of")
        result = score(data, args.as_of)
    elif args.operation in ("register", "observe"):
        kind = "forecasts" if args.operation == "register" else "outcomes"
        result = record(args.root, kind, data, datetime.now(timezone.utc).date())
    elif args.operation == "assign":
        items = packets(data)
        hashes = _trial_files(data)
        freeze(args.root / "plan.json", data)
        freeze(args.root / "sources.json", hashes)
        for row in items:
            freeze(args.root / (row["key"] + ".json"), row["packet"])
        result = dict(keys=[r["key"] for r in items])
    else:
        plan = loads((args.root / "plan.json").read_text())
        require(
            loads((args.root / "sources.json").read_text()) == _trial_files(plan), "Source drift"
        )
        for r in packets(plan):
            require(
                loads((args.root / (r["key"] + ".json")).read_text()) == r["packet"],
                "Changed packet",
            )
        result = experiment(plan, data)
        freeze(args.root / "answers.json", data)
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
