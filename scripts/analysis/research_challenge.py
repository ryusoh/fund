"""Rank operating questions before seeing the market and reconcile them after review."""

from __future__ import annotations

import math
from copy import deepcopy
from datetime import date

from scripts.analysis.belief_gap import _build_scenario_outcomes, _extract_model_inputs
from scripts.analysis.underwriting import CASES, CashDeficit, amount, dated, need, rates, validate
from scripts.analysis.underwriting_validation import present
from scripts.analysis.valuation_consensus import Row


def live_value(config: Row) -> Row | None:
    """Benchmark-discounted contributions using the live model's share and payout basis."""
    p = _extract_model_inputs(config, config.get("market", {}).get("price"))
    if not p["price"]:
        return None
    rows = _build_scenario_outcomes(config, p["eps"] or 0, p["price"], p["horizon"], p["divRate"])
    if not rows or len({r["id"] for r in rows}) != len(rows):
        return None
    cases = {
        r["id"]: dict(
            eps=r["terminalEps"],
            pe=r["exitPe"],
            prob=r["prob"],
            contribution=r["prob"] * r["terminalTotalValue"] / (1 + p["benchmark"]) ** p["horizon"],
        )
        for r in rows
    }
    return dict(
        fair=sum(c["contribution"] for c in cases.values()),
        cases=cases,
        horizon=p["horizon"],
        benchmark=p["benchmark"],
    )


def _operating_cases(record: Row) -> Row:
    horizon = record["valuation"]["horizons"]["5"]
    benchmark = _extract_model_inputs(record["frozenConfig"], record["price"])["benchmark"]
    discount = (1 + benchmark) ** horizon.get("elapsedYears", 5)
    plan = record["plan"]
    cases = {}
    for name, row in horizon["cases"].items():
        prob = plan["cases"][name]["prob"] * (1 - plan.get("totalLossProbability", 0))
        cases[name] = dict(
            row, prob=prob, contribution=prob * (row["equity"] + row["distributed"]) / discount
        )
    return cases


def bridge(prior: Row | None, original: Row, current: Row, config: Row) -> Row:
    """Keep both comparison bases visible when dates or valuation methods differ."""
    first, last = (r["valuation"]["horizons"]["5"] for r in (original, current))
    start, end = (r["summary"]["bands"]["fair"] for r in (first, last))
    live = live_value(config)
    return dict(
        prior=prior,
        independent=start,
        reviewed=end,
        live=live,
        independentCases=_operating_cases(original),
        reviewedCases=_operating_cases(current),
        operatingHorizon=first.get("elapsedYears", 5),
        independentMinusPrior=start - prior["fair"] if prior else None,
        revisions=end - start,
        liveMinusReviewed=live["fair"] - end if live else None,
    )


def _stage_calendar(case: Row) -> dict[int, Row]:
    first = case["years"][-1]["year"] + 1
    annual = (dict(stage, years=1) for stage in case["stages"] for _ in range(stage["years"]))
    return dict(enumerate(annual, start=first))


def _substitute(base: Row, other: Row, driver: str) -> None:
    """Compare like periods only, keeping the receiving case's calendar."""
    if driver == "terminal":
        stages = _stage_calendar(other)
        base["stages"] = [stages.get(y, stage) for y, stage in _stage_calendar(base).items()]
        base["terminal"] = other["terminal"]
        return
    alternatives = {row["year"]: row for row in other["years"]}
    for row in base["years"]:
        alternative = alternatives.get(row["year"])
        if alternative is None:
            continue
        if driver == "accounting":
            for key in ("cashOpex", "sbc", "da", "deltaWC", "capex", "tax"):
                row[key] = alternative[key]
        else:
            row["segments"][driver] = alternative["segments"][driver]


def _stress(plan: Row, driver: str, case: str, reference: float) -> tuple[float | None, str]:
    """Measure a single change with the base probability in either context."""
    if driver == "probabilities":
        work = deepcopy(plan)
        donor = "bear" if case == "bull" else "bull"
        cases = work["cases"]
        move = min(0.1, cases[donor]["prob"] / 2)
        cases[donor]["prob"] -= move
        cases[case]["prob"] += move
        return present(work) - reference, f"{donor} to {case} {move:.2%}"
    if driver == "rates":
        shift = -0.01 if case == "bull" else 0.01
        base = plan["cases"]["base"]
        length = len(base["years"]) + sum(stage["years"] for stage in base["stages"])
        curve = rates(plan["rates"], plan["baseYear"], length)
        growth = max(c["terminal"]["growth"] for c in _cases(plan))
        if min(curve) + shift < 1e-12 or curve[-1] + shift <= growth:
            return None, "invalidRate"
        return present(plan, shift=shift) - reference, "base"
    work = deepcopy(plan)
    cases = work["cases"]
    base = cases["base"]
    _substitute(base, cases[case], driver)
    try:
        return present(work) - reference, "base"
    except ValueError as forward_error:
        # The original plan was valued before substitution. Only the hybrid
        # can fail here, e.g. due to a deficit or nonpositive terminal profit.
        cases["base"] = deepcopy(cases[case])
        cases["base"]["prob"] = base["prob"]
        alternative = present(work)
        _substitute(cases["base"], plan["cases"]["base"], driver)
        try:
            return alternative - present(work), case
        except ValueError as reverse_error:
            if isinstance(forward_error, CashDeficit) and isinstance(reverse_error, CashDeficit):
                return None, "unfunded"
            return None, "infeasible"


def rank(plan: Row) -> list[Row]:
    """Prioritize expensive disagreements. Never sum overlapping one-factor tests."""
    validate(plan)
    reference = present(plan)
    factors = ("accounting", "terminal", "rates", "probabilities")
    need(
        not set(factors).intersection(plan["drivers"]),
        "reserved research driver name",
    )
    ranked = []
    for key in (*sorted(plan["drivers"]), *factors):
        item = plan["evidence"][key]
        uncertainty = amount(item.get("uncertainty", 1), 1e-12, 1)
        hours = amount(item.get("hours", 1), 1e-12)
        bull, bull_context = _stress(plan, key, "bull", reference)
        bear, bear_context = _stress(plan, key, "bear", reference)
        ranked.append(
            dict(
                driver=key,
                question=item["countercase"],
                falsifier=item["falsifier"],
                bullDelta=bull,
                bullContext=bull_context,
                bearDelta=bear,
                bearContext=bear_context,
                uncertainty=uncertainty,
                hours=hours,
                priority=max((abs(d) for d in (bull, bear) if d is not None), default=0.0)
                * uncertainty
                / hours,
            )
        )
    return sorted(ranked, key=lambda r: (-r["priority"], r["driver"]))


_PROFILE_CHECKS = {
    "semiconductor": "Do node mix, utilization and yield support the assumed wafer costs?",
    "hardware": "Do shipments and channel inventory reconcile with customer deployments?",
    "manufacturing": "What utilization and scrap rates are needed to recover fixed costs?",
    "industrial": "Which backlog converts to deliveries and cash after cancellations?",
    "platform": "Do take rates net of subsidies hold as transaction volume grows?",
    "software": "Do cohort retention and expansion cover acquisition and hosting costs?",
}
_SPECIALTIES = {
    "foundry": ("semiconductor", "Do wafer utilization and yield cover new fab depreciation?"),
    "fabless": ("semiconductor", "How much foundry capacity is committed beyond customer orders?"),
    "marketplace": ("platform", "Are take rates sustainable after buyer and seller subsidies?"),
    "subscription": (
        "software",
        "What renewal rate is implied by contracted and recurring revenue?",
    ),
}
_CONSTRAINTS = {
    "regulation": "Which regulatory decision changes the timing or reachable market?",
    "concentration": "What volume survives the loss of the largest customer?",
    "funding": "Which purchase obligations require external funding under the downside case?",
}


def brief(plan: Row) -> list[Row]:
    """Supplement operating questions only in the blind analyst's display."""
    ranking = rank(plan)
    profile = plan["profile"]
    for row in ranking:
        driver = plan["drivers"].get(row["driver"])
        if driver is None:
            continue
        model = driver.get("businessModel", profile)
        if model == profile:
            question = _PROFILE_CHECKS[profile]
        else:
            need(
                model in _SPECIALTIES and _SPECIALTIES[model][0] == profile,
                "unmatched business model: specialist review required",
            )
            question = _SPECIALTIES[model][1]
        constraints = driver.get("constraints", [])
        need(
            isinstance(constraints, list) and all(c in _CONSTRAINTS for c in constraints),
            "unmatched research constraint",
        )
        row["checks"] = [question, *(_CONSTRAINTS[c] for c in dict.fromkeys(constraints))]
    return ranking


def _assumption(plan: Row, driver: str) -> object:
    if driver == "probabilities":
        return [plan.get("totalLossProbability", 0), *(c["prob"] for c in _cases(plan))]
    if driver == "rates":
        return plan["rates"]
    if driver == "terminal":
        return [(c["terminal"], c["stages"]) for c in _cases(plan)]
    if driver == "accounting":
        opening = (
            "shares",
            "cash",
            "debt",
            "cashBasis",
            "currentNetCash",
            "elapsedFlow",
            "paidDividends",
            "access",
        )
        return {k: plan.get(k) for k in opening}, [
            {k: v for k, v in y.items() if k != "segments"}
            for c in _cases(plan)
            for y in c["years"]
        ]
    return plan["drivers"].get(driver), [
        y["segments"].get(driver) for c in _cases(plan) for y in c["years"]
    ]


def _cases(plan: Row) -> list[Row]:
    return [plan["cases"][k] for k in CASES]


def probability_estimate(item: Row, as_of: date, symbol: str) -> Row:
    """An independent estimate is conditional on survival, as are the three cases."""
    from scripts.analysis.valuation_anchors import _source_ok, _text

    weights = item.get("weights", {})
    need(
        set(item)
        == {"symbol", "weights", "author", "source", "locator", "date", "reason", "falsifier"}
        and item["symbol"] == symbol
        and _text(item["author"])
        and _source_ok(item, as_of)
        and _text(item["reason"], 6)
        and _text(item["falsifier"], 6)
        and isinstance(weights, dict)
        and set(weights) == set(CASES)
        and math.isclose(sum(amount(v, 1e-12, 1) for v in weights.values()), 1),
        "independent issuer probabilities, dated evidence and falsifier required",
    )
    return dict(weights)


def investigations(plan: Row, authors: set[str]) -> set[str]:
    """Freeze two operating hypotheses and an independent distribution before pricing."""
    from scripts.analysis.valuation_anchors import _text

    names = {a.strip().casefold() for a in authors}
    targets: set[str] = set()
    for side in ("alpha", "downside"):
        case = plan.get("investigations", {}).get(side, {})
        name = case.get("author", "").strip().casefold()
        need(
            name
            and name not in names
            and case.get("driver") in plan["drivers"]
            and _text(case.get("hypothesis"), 6)
            and _text(case.get("falsifier"), 6),
            f"independent {side} case required",
        )
        names.add(name)
        targets.add(case["driver"])
    odds = plan["investigations"].get("probabilities", {})
    probability_estimate(odds, date.fromisoformat(plan["asOf"]), plan["symbol"])
    analyst = odds["author"].strip().casefold()
    need(analyst not in names, "independent probability analyst required")
    names.add(analyst)
    authors.update(names)
    targets.add("probabilities")
    return targets


def matched_effects(plan: Row, ranking: list[Row]) -> Row:
    """Reprice one mechanism at a time on the registered direct DCF."""
    reference = present(plan)
    work = deepcopy(plan)
    odds = plan["investigations"]["probabilities"]["weights"]
    for name, weight in odds.items():
        work["cases"][name]["prob"] = weight
    effects = {
        "reference": reference,
        "independentWeights": odds,
        "probabilityDelta": present(work) - reference,
        "cashAccessDelta": None,
    }
    if dated(plan):
        work = deepcopy(plan)
        # Preserve required operating balances, legal restrictions and every annual flow.
        work["access"].update(delay=0, recovery=1)
        effects["cashAccessDelta"] = present(work) - reference
    by_driver = {r["driver"]: r for r in ranking}
    for key, side in (("alpha", "bull"), ("downside", "bear")):
        driver = plan["investigations"][key]["driver"]
        row = by_driver[driver]
        effects[key] = dict(driver=driver, delta=row[side + "Delta"], context=row[side + "Context"])
    return effects


def questions(plan: Row, authors: set[str]) -> tuple[list[Row], set[str]]:
    targets = investigations(plan, authors)
    ranking = rank(plan)
    by_driver = {r["driver"]: r for r in ranking}
    for side, field, direction in (("alpha", "bullDelta", 1), ("downside", "bearDelta", -1)):
        driver = plan["investigations"][side]["driver"]
        delta = by_driver[driver][field]
        need(delta is not None and direction * delta > 0, f"model the {side} operating hypothesis")
    targets.update((ranking[0]["driver"], "rates", "terminal"))
    return ranking, targets


def decisions(first: Row, last: Row, targets: set[str], requests: Row) -> Row:
    drivers = (
        set(first["drivers"])
        | set(last["drivers"])
        | {"accounting", "probabilities", "terminal", "rates"}
    )
    changed = {k for k in drivers if _assumption(first, k) != _assumption(last, k)}
    needed = dict(requests)
    for key in sorted(targets | changed):
        source = first["evidence"].get(key) or last["evidence"][key]
        needed[f"driver:{key}"] = source["countercase"]
    return needed


def reconcile(first: Row, last: Row, controls: Row, requests: Row, ranking: list[Row]) -> list[str]:
    """Require evidence for each trigger even when a different parameter moved."""
    from scripts.analysis.valuation_anchors import _source_ok, _text

    decisions = controls.get("decisions", {})
    drivers = {r["driver"] for r in ranking} | set(last["drivers"]) | {"probabilities"}
    holds = []
    for key in requests:
        item = decisions.get(key, {})
        driver = item.get("driver")
        if (
            driver not in drivers
            or (key.startswith("driver:") and key != f"driver:{driver}")
            or not _source_ok(item, date.fromisoformat(last["asOf"]))
            or not _text(item.get("reason"), 6)
            or not _text(item.get("falsifier"), 6)
        ):
            holds.append(f"reconcile {key}")
            continue
        if key == "driver:probabilities":
            estimate = first["investigations"]["probabilities"]
            if (
                item.get("symbol") != first["symbol"]
                or item.get("independentWeights") != estimate["weights"]
            ):
                holds.append("reconcile driver:probabilities with frozen issuer estimate")
                continue
        changed = _assumption(first, driver) != _assumption(last, driver)
        expected = "revise" if changed else "retain"
        if item.get("decision") != expected:
            holds.append(f"reconcile {key}: expected {expected} for {driver}")
    return holds
