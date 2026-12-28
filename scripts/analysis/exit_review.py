"""Price competing operating discount curves and terminal paths before market comparison."""

from __future__ import annotations

import argparse
import json
import math
from copy import deepcopy
from datetime import date
from pathlib import Path

from scripts.analysis import underwriting as u
from scripts.analysis.underwriting_validation import discounted
from scripts.analysis.valuation_anchors import _source_ok, _text
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_scorecard import freeze
from scripts.utils import strict_json


def terminal(plan: Row) -> Row:
    return {k: {f: plan["cases"][k][f] for f in ("stages", "terminal")} for k in u.CASES}


def alternative(plan: Row, pair: str) -> Row:
    """Only these two inputs are allowed to vary across the four prices."""
    trial = plan["exitReview"]
    p = deepcopy(plan)
    if pair[0] == "B":
        p["rates"] = trial["rates"]
    if pair[1] == "B":
        for k in u.CASES:
            change = trial["cases"][k]
            u.need(set(change) == {"stages", "terminal"}, "change only stages and terminal")
            p["cases"][k].update(change)
    return p


def metrics(plan: Row, curve: list[float]) -> Row:
    out: Row = dict(rate7=curve[6], matureRate=curve[-1])
    for k, c in plan["cases"].items():
        stages = c["stages"]
        out[k + ".years"] = sum(s["years"] for s in stages)
        out[k + ".growth"] = c["terminal"]["growth"]
        out[k + ".roic"] = c["terminal"]["roic"]
        if stages:
            out[k + ".stageGrowth"] = stages[0]["growth"]
            out[k + ".stageRoic"] = stages[0]["roic"]
    return out


def _price(plan: Row) -> tuple[Row, list[float]]:
    data = u.paths(plan)
    n = len(data["base"])
    spec = plan["rates"]
    if number(spec):
        curve = [u.amount(spec, 1e-12)] * n
    else:
        u.validate(plan)
        curve = u.rates(spec, plan["baseYear"], n)
    index, _ = u.sale_period(plan, 7)
    exits = {k: u.bridge(data[k], curve, plan["cases"][k]["terminal"], index) for k in u.CASES}
    return (
        dict(
            metrics=metrics(plan, curve),
            direct=discounted(plan, data, curve),
            equityPe7={k: x["pe"] for k, x in exits.items()},
        ),
        curve,
    )


def _test(row: Row, a: Row, b: Row, day: date) -> Row:
    key = row["metric"]
    left, right = a[key], b[key]
    lo = u.amount(row["low"], -math.inf)
    hi = u.amount(row["high"], lo)
    u.need(
        _source_ok(row, day) and _text(row.get("reason"), 6) and _text(row.get("falsifier"), 6),
        "source, date, locator, derivation and falsifier required",
    )
    u.need(row["basis"] in ("observed", "proxy", "assumption"), "unknown basis")
    hits = [label for label, v in (("A", left), ("B", right)) if lo <= v <= hi]
    return dict(metric=key, A=left, B=right, low=lo, high=hi, basis=row["basis"], fits=hits)


def _stage_path(case: Row, length: int) -> list[tuple[float, float]]:
    term = case["terminal"]
    rows = [
        (float(stage["growth"]), float(stage["roic"]))
        for stage in case["stages"]
        for _ in range(int(stage["years"]))
    ]
    tail = (float(term["growth"]), float(term["roic"]))
    return rows + [tail] * max(0, length - len(rows))


def _converged(
    family: str, plan_a: Row, curve_a: list[float], plan_b: Row, curve_b: list[float]
) -> bool:
    if family == "rates":
        return len(curve_a) == len(curve_b) and all(
            abs(x - y) <= 0.005 for x, y in zip(curve_a, curve_b, strict=True)
        )
    for k in u.CASES:
        ca, cb = plan_a["cases"][k], plan_b["cases"][k]
        horizon = (
            max(
                sum(int(s["years"]) for s in ca["stages"]),
                sum(int(s["years"]) for s in cb["stages"]),
            )
            + 1
        )
        if any(
            abs(ga - gb) > 0.005 or abs(ra - rb) > 0.01
            for (ga, ra), (gb, rb) in zip(
                _stage_path(ca, horizon), _stage_path(cb, horizon), strict=True
            )
        ):
            return False
    return True


def _choice(rows: list[Row], family: str, holds: list[str], converged: bool) -> str:
    eligible = {"A", "B"}
    tested = False
    for row in rows:
        kind = "terminal" if "." in row["metric"] else "rates"
        if family == kind and row["basis"] != "assumption":
            tested = True
            eligible.intersection_update(row["fits"])
    if not tested:
        holds.append(f"unresolved {family}: need distinguishing independent evidence")
        return "?"
    if len(eligible) == 1:
        return eligible.pop()
    if len(eligible) == 2 and converged:
        return "="
    holds.append(f"unresolved {family}: need distinguishing independent evidence")
    return "?"


def compare(plan: Row) -> Row:
    """Select from evidence ranges alone. Divergent ties never default to either plan."""
    candidates = {p: alternative(plan, p) for p in ("AA", "BA", "AB", "BB")}
    evaluated = {p: _price(candidate) for p, candidate in candidates.items()}
    prices = {p: row for p, (row, _) in evaluated.items()}
    day = date.fromisoformat(plan["asOf"])
    a, b = prices["AA"]["metrics"], prices["BB"]["metrics"]
    tests = [_test(row, a, b, day) for row in plan["exitReview"]["tests"]]
    holds: list[str] = []
    if number(plan["rates"]) or number(plan["exitReview"]["rates"]):
        holds.append("illustrative flat rates require full calibration")
    plan_a, curve_a = candidates["AA"], evaluated["AA"][1]
    plan_b, curve_b = candidates["BB"], evaluated["BB"][1]
    choice = "".join(
        _choice(tests, k, holds, _converged(k, plan_a, curve_a, plan_b, curve_b))
        for k in ("rates", "terminal")
    )
    aa, ba, ab, bb = (prices[k]["direct"] for k in ("AA", "BA", "AB", "BB"))
    return dict(
        tests=tests,
        choice=choice,
        holds=holds,
        prices=prices,
        rateOnly=ba - aa,
        terminalOnly=ab - aa,
        interaction=bb - ba - ab + aa,
        joint=bb - aa,
    )


def replay(first: Row, reviewed: Row) -> Row:
    """Bind the final inputs to the competition captured in the original registration."""
    try:
        report = compare(first)
        for i, k in enumerate(("rates", "terminal")):
            label = report["choice"][i]
            if label == "?":
                continue
            sides = ("A", "B") if label == "=" else (label,)
            matches = any(
                (
                    alternative(first, side * 2)["rates"] == reviewed["rates"]
                    if i == 0
                    else terminal(alternative(first, side * 2)) == terminal(reviewed)
                )
                for side in sides
            )
            if not matches:
                report["holds"].append(f"reviewed {k} differ from supported choice {label}")
        return report
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError) as exc:
        return dict(holds=[f"missing or invalid registered exitReview: {exc}"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proposal", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plan = strict_json.loads(args.proposal.read_text())["underwriting"]
    report = compare(plan)
    freeze(args.output, dict(underwriting=plan, comparison=report))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
