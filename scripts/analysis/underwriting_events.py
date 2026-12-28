"""Private event distributions over separately registered operating forecasts."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterator

from scripts.analysis import exit_pe_history
from scripts.analysis.belief_gap import _compute_valuation_summary, _extract_model_inputs
from scripts.analysis.underwriting import (
    CASES,
    HORIZONS,
    Row,
    amount,
    evaluate,
    fraction,
    need,
    sale_period,
    validate,
)
from scripts.analysis.underwriting_review import controls_v2, digest, verify
from scripts.analysis.underwriting_validation import historical_price, present
from scripts.analysis.valuation_inputs import ROOT
from scripts.analysis.valuation_scorecard import freeze


def leaves(node: Row, mass: float = 1.0) -> Iterator[tuple[str, float]]:
    """Branch weights are conditional on the parent, with one unique run per leaf."""
    if "run" in node:
        need("branches" not in node and bool(node["run"]), "ambiguous event leaf")
        yield node["run"], mass
        return
    children = node["branches"]
    need(len(children) >= 2 and bool(node["reason"].strip()), "explain event split")
    weights = [amount(c["prob"], 1e-12, 1) for c in children]
    need(math.isclose(sum(weights), 1, rel_tol=1e-10), "event mass")
    for child, weight in zip(children, weights, strict=True):
        yield from leaves(child, mass * weight)


def expand(tree: Row, plans: dict[str, Row], config: Row, price: float) -> list[Row]:
    weights = list(leaves(tree))
    need(
        len(weights) == len(plans) and {key for key, _ in weights} == plans.keys(),
        "unmatched event runs",
    )
    out = []
    first = plans[weights[0][0]]
    for name, weight in weights:
        p = plans[name]
        validate(p)
        need(
            all(
                p.get(k) == first.get(k)
                for k in ("symbol", "version", "baseYear", "fiscalEnds", "asOf", "holdout")
            ),
            "different event calendars",
        )
        need(fraction(p.get("totalLossProbability", 0)) == 0, "specialist loss review")
        value = evaluate(p, config, price)
        for k in CASES:
            annual = value["annual"][k][: sale_period(p, 7)[0]]
            for y, row in zip(p["cases"][k]["years"], annual, strict=False):
                need("stockSwap" not in y or "retained" in row, "unsupported stock swap")
            out.append(
                dict(
                    run=name,
                    case=k,
                    prob=weight * p["cases"][k]["prob"],
                    annual=annual,
                    horizons={t: h["cases"][k] for t, h in value["horizons"].items()},
                    years={
                        t: h.get("elapsedYears", float(t)) for t, h in value["horizons"].items()
                    },
                )
            )
    return out


def checkpoints(states: list[Row]) -> list[Row]:
    """Annual operating EPS exceedance probabilities, including ties and crossing paths."""
    result = []
    for rows in zip(*(s["annual"] for s in states), strict=True):
        values = [round(row["eps"], 2) for row in rows]
        for level in sorted(set(values)):
            prob = sum(s["prob"] for s, x in zip(states, values, strict=True) if x >= level)
            result.append(dict(year=rows[0]["year"], operatingEPS=level, prob=prob))
    return result


def distribution(tree: Row, plans: dict[str, Row], config: Row, price: float) -> Row:
    """Pre-review diagnostic. Never publish sizing from an unverified branch."""
    states = expand(tree, plans, config, price)
    exits = {}
    for t in map(str, HORIZONS):
        years = states[0]["years"][t]
        outcomes = []
        for s in states:
            case = s["horizons"][t]
            total = case["equity"] + case["distributed"]
            multiple = total / price
            outcomes.append(
                dict(
                    run=s["run"],
                    case=s["case"],
                    prob=s["prob"],
                    terminalTotalValue=total,
                    multiple=multiple,
                    totalReturnCagr=multiple ** (1 / years) - 1,
                )
            )
        exits[t] = dict(elapsedYears=years, outcomes=outcomes)
    return dict(
        exits=exits,
        checkpoints=checkpoints(states),
        direct=sum(weight * present(plans[name]) for name, weight in leaves(tree)),
    )


def record_quarter(directory: Path, run: Path, observation: Row) -> Path:
    """Record a contemporaneous first plan, never a later review of that plan."""
    forecast = json.loads((run / "forecast.json").read_text())
    plan = forecast["underwriting"]["plan"]
    need(
        plan["asOf"] == forecast["observed"] == observation["close"] == forecast["priceAsOf"][:10],
        "not a contemporaneous observation",
    )
    need(observation["price"] == forecast["price"], "different quote")
    row = dict(observation, plan=plan)
    if plan["version"] == 2:
        need(
            all(row.get(k) for k in ("peerAvailable", "priorAvailable", "epsAvailable")),
            "missing quarterly control dates",
        )
        controls_v2(plan, dict(history=[row]))
    historical_price(row)
    day = row["close"]
    path = directory / f"{day[:4]}-Q{(int(day[5:7])-1)//3+1}.json"
    freeze(path, row)
    return path


def reviewed(tree: Row, runs: dict[str, Path], config: Row, approval: Row | None = None) -> Row:
    """Replay each immutable archive before solving Kelly on joint outcomes."""
    plans = {}
    digests = {}
    authors = set()
    need(len({p.resolve() for p in runs.values()}) == len(runs), "duplicate archive")
    holds: list[str] = []
    audit = exit_pe_history.audit(config, config["symbol"], ROOT / "valuation" / "pe-history")
    for key, run in runs.items():
        result = verify(run, config, exit_pe_audit=audit)
        digests[key] = result["digest"]
        holds.extend(f"{key}: {reason}" for reason in result["holds"])
        plans[key] = json.loads((run / "review.json").read_text())["reviewed"]["underwriting"][
            "plan"
        ]
        blind = json.loads((run / "forecast.json").read_text())["underwriting"]["plan"]
        need(plans[key]["version"] == 2, "dated event archives required")
        authors.add(blind["author"].strip().casefold())
        authors.add(plans[key]["author"].strip().casefold())
    price = config["market"]["price"]
    result = distribution(tree, plans, config, price)
    result["digest"] = digest(dict(tree=tree, branches=digests))
    vote = approval or {}
    name = vote.get("name", "").strip().casefold()
    if not (
        name
        and name not in authors
        and vote.get("digest") == result["digest"]
        and vote.get("verdict") == "PASS"
        and vote.get("reason", "").strip()
    ):
        holds.append("review event weights")
    result["holds"] = holds
    if not holds:
        inputs = _extract_model_inputs(config, price)
        for h in result["exits"].values():
            h["summary"] = _compute_valuation_summary(
                h["outcomes"], dict(inputs, horizon=h["elapsedYears"])
            )
    return result
