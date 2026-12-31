"""Freeze comparable controls and explain three-case assumptions in private reviews."""

from __future__ import annotations

import math
from datetime import date

from scripts.analysis import annual_plan
from scripts.analysis.belief_gap import _active_scenarios
from scripts.analysis.exit_pe_history import _exits, _recent
from scripts.analysis.operating_parameters import comparison_eps, parameter_bridge
from scripts.analysis.research_evidence import source_ok, text
from scripts.analysis.underwriting import CASES, need
from scripts.analysis.valuation_consensus import Row, number


def _dated(note: Row, today: date) -> bool:
    return source_ok(note, today) and text(note.get("reason"), 6)


def _rates(item: Row, today: date, horizon: float) -> Row:
    need(isinstance(item, dict) and _dated(item, today), "source the empirical base rates")
    counts = item.get("counts", {})
    need(
        isinstance(counts, dict)
        and set(counts) == set(CASES)
        and all(type(n) is int and n >= 0 for n in counts.values())
        and sum(counts.values()) > 0,
        "require observed bull, base and bear counts",
    )
    need(
        text(item.get("cohort"), 6)
        and text(item.get("outcomes"), 6)
        and number(item.get("years"))
        and item["years"] == horizon
        and isinstance(item.get("through"), str)
        and date.fromisoformat(item["through"]) <= date.fromisoformat(item["date"]),
        "define the cohort and outcomes at the model horizon using completed observations",
    )
    if "outcomeRule" in item:
        rule = item["outcomeRule"]
        need(
            isinstance(rule, dict)
            and rule.get("metric") == "reportedEpsCagr"
            and number(rule.get("bearBelow"))
            and number(rule.get("bullAbove"))
            and -1 < rule["bearBelow"] < rule["bullAbove"],
            "invalid preregistered EPS outcome rule",
        )
    return {name: counts[name] / sum(counts.values()) for name in CASES}


def controls(config: Row, settings: Row, today: date) -> Row:
    """Prepare outside-view observations without exposing them to the blind analyst."""
    active = _active_scenarios(config)
    # Partial paths can still be scored by the standalone benchmark tool.
    if len(active) < 3 and "base" in {s["id"] for s in active}:
        return {}
    need(len(active) == 3 and {s["id"] for s in active} == set(CASES), "require three active cases")
    prefs = config["model"]["preferences"]
    basis = settings.get("epsBasis")
    overrides = prefs.get("overrides", {})
    annual_basis = prefs.get("annualPlan", {}).get("basis", basis)
    if annual_basis == "GAAP diluted":
        annual_basis = "reported"
    need(
        basis in ("reported", "normalized", "operatingExInterest", "taxedOperating")
        and basis == annual_basis
        and basis == overrides.get("epsBasis", "reported")
        and (basis == "reported" or number(overrides.get("eps"))),
        "declare the matching scenario epsBasis",
    )
    rates = _rates(settings.get("baseRates", {}), today, prefs.get("horizon", 5))
    try:
        history = _recent(config)
    except ValueError:
        history = {}
    return dict(epsBasis=basis, baseRates=rates, history=history)


def _ends(report: Row) -> list[str]:
    plan = report["underwriting"]["plan"]
    return list(plan["fiscalEnds"] if plan["version"] == 2 else report["ends"])


def reconcile_basis(report: Row) -> None:
    """Keep GAAP operating earnings intact. Convert only the private comparison path."""
    record = report["underwriting"]
    config = record["frozenConfig"]
    annual_plan.verify(config, None)
    if schedule := config["model"]["preferences"].get("annualPlan"):
        ends = schedule["ends"]
        need(ends == _ends(report)[: len(ends)], "unmatched annual plan dates")
    plan = record["plan"]
    paths = record["valuation"]["annual"]
    adjustments = plan.get("epsAdjustments", {})
    base = [row["epsBridge"] for row in report["paths"]["agent"]]
    if report["scenarioControls"]["epsBasis"] == "reported":
        need(not adjustments and not any(base), "reported EPS cannot have an earnings bridge")
        return
    need(isinstance(adjustments, dict) and set(adjustments) == set(CASES), "bridge all EPS cases")
    for name, note in adjustments.items():
        n = len(plan["cases"][name]["years"])
        need(
            isinstance(note, dict) and _dated(note, date.fromisoformat(plan["asOf"])),
            "source the EPS adjustments",
        )
        amounts = note.get("amounts")
        need(
            isinstance(amounts, list) and len(amounts) == n and all(map(number, amounts)),
            "supply a signed EPS bridge per fiscal year",
        )
        for row, delta in zip(paths[name][:n], amounts, strict=True):
            row["modelEps"] = row["eps"] + delta
    need(adjustments["base"]["amounts"][:5] == base, "inconsistent base EPS bridge")


def _checkpoints(record: Row, name: str, ends: list[str]) -> list[Row]:
    annual = record["valuation"]["annual"][name]
    return [
        dict(
            fiscalEnd=end,
            sales=row["sales"],
            revenue=row["revenue"],
            operatingMargin=row["operatingMargin"],
            netMargin=row["netMargin"],
            dilutedShares=row["shares"],
            reportedEps=row["eps"],
            modelEps=comparison_eps(row),
            epsPerMarginPoint=row["revenue"] * 0.01 / row["shares"],
        )
        for row, end in zip(annual, ends, strict=False)
    ]


def _decision(proposed: Row, implied: Row, **details: object) -> Row:
    # Preserve full precision for attribution. Model display rounding is separate.
    deltas = {k: v - implied[k] for k, v in proposed.items() if k in implied}
    changes = {k: v for k, v in deltas.items() if abs(v) > 1e-9}
    return dict(
        method="judgment" if changes else "calculated",
        proposed=proposed,
        calculated={k: implied.get(k) for k in proposed},
        adjustments=changes,
        **details,
    )


def _exit(row: Row, case: Row, checkpoint: Row, history: Row, cash: str) -> Row:
    implied = row["implied"]
    reported = case["eps"] - (checkpoint["modelEps"] - checkpoint["reportedEps"])
    equity = case["eps"] * case["statedPe"] + case["cash"]
    comparable = equity / reported if reported > 0 else None
    median = history.get("median")
    chosen = dict(exitPe=case["statedPe"])
    if cash == "scenario":
        chosen["exitCashPerShare"] = row["proposed"]["exitCashPerShare"]
    return _decision(
        chosen,
        implied,
        fundamentalEquity=row["operatingExitEquity"],
        operatingEps=checkpoint["modelEps"],
        proposedEps=case["eps"],
        cashTreatment=cash,
        cashPerShare=case["cash"],
        reportedExitEps=reported,
        reportedEquityPe=comparable,
        historicalMedian=median,
        premium=comparable / median - 1 if comparable and median else None,
        pvPerPeTurn=case["pvPerTurn"],
    )


def _growth_decision(report: Row, name: str, row: Row, checkpoints: list[Row]) -> Row:
    snapshot = report["snapshot"]
    growth = snapshot["scenarios"][name]["growth"]
    prefs = report["underwriting"]["frozenConfig"]["model"]["preferences"]
    proposed = {k: growth[k] for k in ("nearTermCagr", "firstYearEps", "epsCagr") if k in growth}
    implied = dict(row["implied"])
    if not proposed.keys() <= implied.keys():
        return {}
    path = prefs.get("annualPlan", {}).get("paths", {}).get(name)
    if path:
        for t, eps in enumerate(path["eps"], 1):
            point = checkpoints[t - 1]
            key = f"eps.{point['fiscalEnd']}"
            proposed[key] = eps
            implied[key] = point["modelEps"] * (1 + snapshot["dilution"]) ** t
    return _decision(
        proposed,
        implied,
        stageYears=growth.get("nearTermYears"),
        startingEps=row["startingEps"],
        dilution=snapshot["dilution"],
    )


def _odds(plan: Row, name: str, model: Row, rates: Row) -> Row:
    cases = model["cases"]
    other = "base" if name != "base" else "bear"
    factor = ((1 + model["dividendRate"]) / (1 + model["benchmark"])) ** model["years"]

    def pv(key: str) -> float:
        c = cases[key]
        return float((c["statedPe"] * c["eps"] + c["cash"]) * factor)

    return _decision(
        dict(prob=cases[name]["weight"]),
        dict(prob=rates[name]),
        independent=plan["investigations"]["probabilities"]["weights"][name],
        conditionalOperating=plan["cases"][name]["prob"],
        transferFrom=other,
        pvPerProbabilityPoint=(pv(name) - pv(other)) * 0.01,
    )


def worksheet(report: Row) -> Row:
    """Require separate explanations even when offsetting decisions leave price unchanged."""
    controls = report["scenarioControls"]
    if "underwriting" not in report:
        return dict(holds=["missing three operating forecasts"])
    record = report["underwriting"]
    plan = record["plan"]
    ends = _ends(report)
    try:
        model = _exits(record["frozenConfig"], None)
    except ValueError as error:
        return dict(holds=[str(error)])
    holds = []
    if not controls["history"]:
        holds.append("insufficient historical P/E coverage")
    if plan.get("totalLossProbability"):
        holds.append("separate total loss state")
    cases = {}
    for name, row in parameter_bridge(report).items():
        live = report["snapshot"]["scenarios"][name]
        checkpoints = _checkpoints(record, name, ends)
        index = next(
            (i for i, end in enumerate(ends) if date.fromisoformat(end).year == row["exitYear"]),
            None,
        )
        if index is None or "exitPe" not in row["implied"]:
            holds.append(f"{name} lacks a comparable fiscal exit")
            continue
        growth = _growth_decision(report, name, row, checkpoints)
        if not growth:
            holds.append(f"{name} lacks a comparable growth path")
            continue
        cash = "scenario" if "exitCashPerShare" in live["valuation"] else "balanceSheet"
        exit_value = _exit(row, model["cases"][name], checkpoints[index], controls["history"], cash)
        if exit_value["reportedEquityPe"] is None:
            holds.append(f"{name} lacks comparable reported earnings")
        cases[name] = dict(checkpoints=checkpoints, exitEnd=ends[index], unmatched=row["unmatched"])
        decisions = dict(
            growth=growth,
            exit=exit_value,
            probability=_odds(plan, name, model, controls["baseRates"]),
        )
        for family, values in decisions.items():
            report["requiresEvidence"][f"case.{name}.{family}"] = values
    return dict(holds=holds, cases=cases)


def _explains(parts: list[Row], delta: float) -> bool:
    return (
        isinstance(parts, list)
        and bool(parts)
        and all(
            isinstance(p, dict)
            and text(p.get("driver"))
            and number(p.get("effect"))
            and p["effect"] != 0
            for p in parts
        )
        and math.isclose(math.fsum(p["effect"] for p in parts), delta, rel_tol=0, abs_tol=1e-9)
    )


def justified(item: Row, decision: Row) -> bool:
    """Distinguish accepting a calculation from a sourced, signed override."""
    changes = decision["adjustments"]
    effects = item.get("effects", {})
    return (
        item.get("method") == decision["method"]
        and item.get("proposed") == decision["proposed"]
        and all(map(number, item["proposed"].values()))
        and (
            "premium" not in decision
            or (number(item.get("premium")) and item["premium"] == decision["premium"])
        )
        and text(item.get("falsifier"), 6)
        and isinstance(effects, dict)
        and effects.keys() == changes.keys()
        and all(_explains(effects[k], v) for k, v in changes.items())
    )
