"""Paired structural and abstention experiment on two familiar panels and an issuer holdout."""

from __future__ import annotations

from dataclasses import replace

from scripts.analysis.annual_plan import digest, require
from scripts.analysis.economic_forecast import bridge, indexed_bridge
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.forecast_regimes import Issued, _report
from scripts.analysis.forecast_regimes import predict as previous
from scripts.analysis.forecast_selection import select
from scripts.analysis.forecast_walk import _history, _paired
from scripts.analysis.operating_forecast import Forecast
from scripts.analysis.valuation_consensus import Row

Runs = dict[str, tuple[Row, Row]]


def _bridge(panel: Panel, f: Forecast) -> Row:
    packet = panel.packet(f.key, f.masked)
    if f.masked:
        return indexed_bridge(packet)
    guide = panel.releases[f.key]["midpoint"]
    return bridge(packet, float(guide) if guide else None)


def predict(panels: dict[str, Panel], runs: Runs) -> dict[str, list[Issued]]:
    """Reproduce legacy paths first. Use only their origin evidence, never their scores."""
    baseline = previous(panels, runs)
    order = [(s, *item) for s in runs for item in baseline[s]]
    issued: dict[str, list[Issued]] = {s: [] for s in runs}
    metadata: dict[Forecast, tuple[str, bool]] = {}
    for sample, origin, unit, decision in sorted(order, key=lambda item: item[1].cutoff):
        model = _bridge(panels[sample], origin)
        active = model["available"]
        value = model["profit"][origin.horizon - 1] if active else origin.agent
        current = replace(origin, model=value)
        state = decision["signal"]["state"]
        history = _history(panels["primary"], issued["primary"], current.cutoff)
        guard = select(current, state, model["limit"], active, history, metadata)
        paths = dict(
            **decision["estimates"],
            selective=guard["analyst"]["selected"],
            structural=value,
            structuralAuto=guard["model"]["automatic"],
            joint=guard["model"]["selected"],
        )
        row = dict(decision, estimates=paths, guard=guard, bridge=model)
        issued[sample].append((current, unit, row))
        if sample == "primary":
            metadata[current] = (state, active)
    return issued


def _effects(cases: list[Row], path: str, reference: str, auto: str, selected: str) -> Row:
    groups = {}
    for group, eligible in (("all", None), ("accepted", True), ("abstained", False)):
        subset = [r for r in cases if eligible is None or r["guard"][path]["accepted"] == eligible]
        errors = [r["errors"] for r in subset if r["errors"]]
        summary: Row = dict(origins=len(subset), scored=len(errors))
        if errors:
            adjusted = [r[selected] for r in errors]
            summary.update(
                vsRaw=_paired(adjusted, [r[reference] for r in errors]),
                vsAutomatic=_paired(adjusted, [r[auto] for r in errors]),
            )
        groups[group] = summary
    return groups


def _evaluate(panel: Panel, run: tuple[Row, Row], issued: list[Issued]) -> Row:
    plan, answers = run
    report = _report(panel, issued)
    for masked, label in ((False, "full"), (True, "masked")):
        for h in (1, 2):
            cases = [r for r in report["cases"] if (r["masked"], r["horizon"]) == (masked, h)]
            report["summary"][f"{label}Y{h}"]["selection"] = dict(
                analyst=_effects(cases, "analyst", "agent", "state", "selective"),
                model=_effects(cases, "model", "structural", "structuralAuto", "joint"),
            )
    return dict(design=digest(plan), answers=digest(answers), **report)


def checked_panels(runs: Runs) -> dict[str, Panel]:
    panels = {s: Panel(s) for s in runs}
    symbols: set[str] = set()
    for sample, (plan, _) in runs.items():
        require(plan.get("sample", "primary") == sample, "Incorrect sample")
        for k in ("model", "prompt", "method"):
            require(plan[k] == runs["primary"][0][k], f"Incompatible {k}")
        ticker = {k.split("-")[0] for k in panels[sample].releases}
        require(symbols.isdisjoint(ticker), "Issuer overlap")
        symbols.update(ticker)
    return panels


def evaluate(runs: Runs) -> Row:
    require(set(runs) == {"primary", "external", "unseen"}, "Require three named panels")
    panels = checked_panels(runs)
    issued = predict(panels, runs)
    return {s: _evaluate(panels[s], runs[s], issued[s]) for s in runs}
