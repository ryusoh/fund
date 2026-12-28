"""Paired attribution of demand, margin and reversal signals across four locked cohorts."""

from __future__ import annotations

from scripts.analysis.annual_plan import require
from scripts.analysis.forecast_economics import Runs, _evaluate, checked_panels
from scripts.analysis.forecast_economics import predict as previous
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.forecast_regimes import Issued
from scripts.analysis.forecast_walk import _paired
from scripts.analysis.operating_shifts import SUBSETS, band, shifts
from scripts.analysis.valuation_consensus import Row


def predict(panels: dict[str, Panel], runs: Runs) -> dict[str, list[Issued]]:
    issued = previous(panels, runs)
    for sample, records in issued.items():
        panel = panels[sample]
        for f, _, decision in records:
            packet = panel.packet(f.key, f.masked)
            guide = panel.releases[f.key]["midpoint"]
            trace = shifts(packet, f.masked, float(guide) if guide and not f.masked else None)
            decision["shifts"] = trace
            for key in ("D",) if f.masked else SUBSETS:
                path = trace["paths"].get(key)
                decision["estimates"][key] = path["profit"][f.horizon - 1] if path else f.model
    return issued


def _actuals(panel: Panel, row: Row) -> Row:
    """Post-issuance Y1 scoring only. Supply no outcome to the signal functions."""
    flags = row["shifts"]["flags"]
    if row["horizon"] != 1 or flags["D"]["direction"] is None:
        return {}
    base = panel.statement(row["case"])
    target = panel.statement(row["case"], 1)
    sales, next_sales = (int(r["revenue"]) for r in (base, target))
    demand = next_sales / sales - 1 - flags["D"]["early"]
    events = dict(D=band(demand, flags["D"]["threshold"]))
    if not row["masked"]:
        gm = int(target["gross_profit"]) / next_sales - int(base["gross_profit"]) / sales
        events["M"] = band(gm, flags["M"]["threshold"])
        if flags["T"]["direction"] is not None:
            change = (int(target["operating_income"]) - int(base["operating_income"])) / sales
            early = band(flags["T"]["early"], 0.01)
            events["T"] = -early if band(change, 0.01) == -early else 0
    return events


def _effects(rows: list[Row], key: str) -> Row:
    available = [
        r for r in rows if all(r["shifts"]["flags"][c]["direction"] is not None for c in key)
    ]
    active = [r for r in available if any(r["shifts"]["flags"][c]["direction"] for c in key)]
    output: Row = dict(available=len(available), active=len(active))
    for tag, group in (("all", rows), ("triggered", active)):
        errors = [r["errors"] for r in group if r["errors"]]
        if errors:
            output[tag] = {
                ref: _paired([e[key] for e in errors], [e[ref] for e in errors])
                for ref in ("structural", "agent", "joint")
            }
    return output


def _signals(rows: list[Row], key: str) -> Row:
    pairs = [
        (r["shifts"]["flags"][key]["direction"], r["events"][key])
        for r in rows
        if key in r["events"]
    ]
    return dict(
        eligible=len(pairs),
        flagged=sum(bool(a) for a, _ in pairs),
        events=sum(bool(b) for _, b in pairs),
        correct=sum(a == b != 0 for a, b in pairs),
        falseAlarm=sum(a != 0 and b == 0 for a, b in pairs),
        wrongDirection=sum(a * b < 0 for a, b in pairs),
        missed=sum(a == 0 and b != 0 for a, b in pairs),
        quiet=sum(a == b == 0 for a, b in pairs),
    )


def evaluate(runs: Runs) -> Row:
    require(set(runs) == {"primary", "external", "unseen", "holdout"}, "Require four named panels")
    panels = checked_panels(runs)
    issued = predict(panels, runs)
    out = {}
    for s, records in issued.items():
        panel = panels[s]
        report = _evaluate(panel, runs[s], records)
        for row in report["cases"]:
            row["events"] = _actuals(panel, row)
        for masked, tag in ((False, "full"), (True, "masked")):
            for h in (1, 2):
                rows = [r for r in report["cases"] if (r["masked"], r["horizon"]) == (masked, h)]
                keys = ("D",) if masked else SUBSETS
                summary = report["summary"][f"{tag}Y{h}"]
                summary["effects"] = {k: _effects(rows, k) for k in keys}
                if h == 1:
                    summary["detection"] = {
                        k: _signals(rows, k) for k in ("D" if masked else "DMT")
                    }
        out[s] = report
    return out
