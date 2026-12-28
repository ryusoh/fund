"""Chronological replay of six operating income paths on one sealed cohort."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from statistics import median

from scripts.analysis.forecast_errors import _error, _stats
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.operating_forecast import (
    Forecast,
    Observation,
    full_model,
    issue,
    masked_model,
)
from scripts.analysis.valuation_consensus import Row


def _inputs(panel: Panel, key: str, masked: bool) -> tuple[Row, float, float]:
    base = panel.statement(key)
    packet = panel.packet(key, masked)
    profit = int(base['operating_income'])
    if masked:
        return masked_model(packet), profit / 100, 100.0
    guide = panel.releases[key]["midpoint"]
    model = full_model(packet, float(guide) if guide else None)
    unit = int(base['revenue']) / 100
    return model, unit, profit / unit


def _resolve(panel: Panel, f: Forecast, unit: float) -> Observation:
    row = panel.statement(f.key, f.horizon)
    return Observation(
        f,
        date.fromisoformat(row["end"]),
        date.fromisoformat(row["filed"]),
        int(row["operating_income"]) / unit,
        row["link"],
    )


def _history(
    panel: Panel, issued: list[tuple[Forecast, float, Row]], cutoff: date
) -> list[Observation]:
    """Read publication dates first. Do not materialize unavailable outcomes."""
    history = []
    for f, unit, _ in issued:
        ticker, cycle = f.key.split("-")
        record = panel.statements[ticker, int(cycle) + f.horizon, "FY"]
        if date.fromisoformat(record["filed"]) < cutoff:
            history.append(_resolve(panel, f, unit))
    return history


def _origin(
    panel: Panel,
    key: str,
    masked: bool,
    answers: list[Row],
    cutoff: date,
    history: list[Observation],
) -> list[tuple[Forecast, float, Row]]:
    model, unit, base = _inputs(panel, key, masked)
    rows = []
    for h in (1, 2):
        if int(key.split("-")[1]) + h > 2025:
            continue
        votes = [a[f"y{h}"] for a in answers]
        f = Forecast(
            key, cutoff, h, masked, base, median(v[1] for v in votes), model["profit"][h - 1]
        )
        decision = issue(f, history)
        decision.update(
            case=key,
            masked=masked,
            horizon=h,
            cutoff=cutoff.isoformat(),
            model=model,
            unitUSD=unit,
            base=base,
            recognized=sum(a["recognition"] for a in answers),
            intervals=[v[-2:] for v in votes],
        )
        rows.append((f, unit, decision))
    return rows


def predict(panel: Panel, plan: Row, answers: Row) -> list[tuple[Forecast, float, Row]]:
    """Decide each origin before releasing any of its outcomes."""
    groups: dict[tuple[str, bool], list[Row]] = defaultdict(list)
    for k, a in plan["roster"].items():
        groups[a["case"], a["masked"]].append(answers[k])
    issued: list[tuple[Forecast, float, Row]] = []
    for key, masked in sorted(groups, key=lambda t: (panel.releases[t[0]]["cutoff"], t)):
        cutoff = date.fromisoformat(panel.releases[key]["cutoff"])
        history = _history(panel, issued, cutoff)
        issued.extend(_origin(panel, key, masked, groups[key, masked], cutoff, history))
    return issued


def _score(panel: Panel, f: Forecast, unit: float, decision: Row) -> Row:
    obs = _resolve(panel, f, unit)
    estimates = {**decision["raw"], **{k + "Cal": v for k, v in decision["adjusted"].items()}}
    errors = {k: _error(v, obs.actual) for k, v in estimates.items()}
    return dict(
        **decision,
        actual=obs.actual,
        end=obs.end.isoformat(),
        filed=obs.filed.isoformat(),
        source=obs.source,
        estimates=estimates,
        errors=errors,
        covered=sum(lo <= obs.actual <= hi for lo, hi in decision["intervals"]),
    )


def _paired(errors: list[float], before: list[float]) -> Row:
    changes = [abs(a) - abs(b) for a, b in zip(errors, before, strict=True)]
    return dict(
        closer=sum(d < 0 for d in changes),
        tied=changes.count(0),
        worse=sum(d > 0 for d in changes),
        medianChange=median(changes),
    )


def _summary(rows: list[Row]) -> Row:
    errors = {k: [r["errors"][k] for r in rows] for k in rows[0]["errors"]}
    methods = {}
    for k, values in errors.items():
        stats = _stats(values)
        stats["vsAgent"] = _paired(values, errors["agent"])
        if k.endswith("Cal"):
            stats["vsRaw"] = _paired(values, errors[k[:-3]])
        methods[k] = stats
    return dict(origins=len(rows), methods=methods)


def _slices(rows: list[Row]) -> Row:
    groups: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        for k in (
            "all",
            r["case"].split("-")[0],
            "warm" if r["n"] else "cold",
            "growth" if r["actual"] > r["base"] else "noGrowth",
            "recognized" if r["recognized"] else "unrecognized",
        ):
            groups[k].append(r)
        if not r["case"].startswith("NVDA-"):
            groups["exNVDA"].append(r)
    return {k: _summary(g) for k, g in groups.items()}


def replay(plan: Row, answers: Row) -> Row:
    panel = Panel()
    issued = predict(panel, plan, answers)
    rows = [_score(panel, *item) for item in issued]
    summary = {
        f"{kind}Y{h}": _slices([r for r in rows if r["masked"] == masked and r["horizon"] == h])
        for h in (1, 2)
        for masked, kind in [(False, "full"), (True, "masked")]
    }
    return dict(cases=rows, summary=summary)
