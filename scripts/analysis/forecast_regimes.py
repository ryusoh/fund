"""Paired operating forecasts with an issuer holdout and as-of regime conditioning."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from statistics import median

from scripts.analysis.annual_plan import digest, require
from scripts.analysis.forecast_errors import _error, _stats
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.forecast_walk import _history, _paired, _resolve
from scripts.analysis.operating_forecast import Forecast, Observation
from scripts.analysis.operating_regime import Regime, classify, compare_regimes, direction
from scripts.analysis.valuation_consensus import Row

Issued = tuple[Forecast, float, Row]


def _inputs(panel: Panel, key: str, masked: bool) -> tuple[float, float, Regime]:
    packet = panel.packet(key, masked)
    guide = panel.releases[key]['midpoint']
    signal = classify(packet, masked, float(guide) if guide and not masked else None)
    row = panel.statement(key)
    income = int(row['operating_income'])
    unit = (income if masked else int(row['revenue'])) / 100
    return unit, 100.0 if masked else income / unit, signal


def _project(
    panel: Panel,
    key: str,
    masked: bool,
    answers: list[Row],
    cutoff: date,
    history: list[Observation],
    states: dict[Forecast, str],
) -> list[Issued]:
    unit, base, regime = _inputs(panel, key, masked)
    result = []
    for h in (1, 2):
        if int(key.split("-")[1]) + h > 2025:
            continue
        votes = [a[f"y{h}"] for a in answers]
        raw = median(v[1] for v in votes)
        current = Forecast(key, cutoff, h, masked, base, raw, regime.project(base, raw, h))
        decision = compare_regimes(current, regime.state, history, states)
        decision.update(
            case=key,
            horizon=h,
            masked=masked,
            cutoff=cutoff.isoformat(),
            unitUSD=unit,
            base=base,
            signal=regime.details(),
            recognized=sum(a["recognition"] for a in answers),
            intervals=[v[-2:] for v in votes],
        )
        result.append((current, unit, decision))
    return result


def predict(panels: dict[str, Panel], runs: dict[str, tuple[Row, Row]]) -> dict[str, list[Issued]]:
    """Allow only primary observations to resolve. Never enroll an external forecast."""
    groups: dict[tuple[str, str, bool], list[Row]] = defaultdict(list)
    for sample, (plan, answers) in runs.items():
        for k, a in plan["roster"].items():
            groups[sample, a["case"], a["masked"]].append(answers[k])
    issued: dict[str, list[Issued]] = {"primary": [], "external": []}
    states: dict[Forecast, str] = {}
    for sample, key, masked in sorted(
        groups, key=lambda t: (panels[t[0]].releases[t[1]]["cutoff"], t)
    ):
        panel = panels[sample]
        cutoff = date.fromisoformat(panel.releases[key]["cutoff"])
        history = _history(panels["primary"], issued["primary"], cutoff)
        rows = _project(panel, key, masked, groups[sample, key, masked], cutoff, history, states)
        issued[sample].extend(rows)
        if sample == "primary":
            for f, _, decision in rows:
                states[f] = decision["signal"]["state"]
    return issued


def _score(panel: Panel, f: Forecast, unit: float, row: Row) -> Row:
    obs = _resolve(panel, f, unit)
    realized = direction((obs.actual - f.base) / f.base)
    flag = {"upturn": 1, "downturn": -1}.get(row["signal"]["state"])
    errors = (
        {k: _error(v, obs.actual) for k, v in row["estimates"].items()} if obs.actual > 0 else {}
    )
    return dict(
        **row,
        actual=obs.actual,
        end=obs.end.isoformat(),
        filed=obs.filed.isoformat(),
        source=obs.source,
        errors=errors,
        realizedDirection=realized,
        turnCorrect=None if flag is None else flag == realized,
        covered=sum(lo <= obs.actual <= hi for lo, hi in row["intervals"]),
    )


def _summary(rows: list[Row]) -> Row:
    scored = [r for r in rows if r["errors"]]
    flags = [r["turnCorrect"] for r in rows if r["turnCorrect"] is not None]
    methods = {}
    if scored:
        errors = {k: [r["errors"][k] for r in scored] for k in scored[0]["errors"]}
        for k, values in errors.items():
            methods[k] = dict(
                **_stats(values),
                vsAgent=_paired(values, errors["agent"]),
                vsPooled=_paired(values, errors["pooled"]),
            )
    return dict(
        origins=len(rows), scored=len(scored), turns=len(flags), correct=sum(flags), methods=methods
    )


def _report(panel: Panel, rows: list[Issued]) -> Row:
    cases = [_score(panel, *r) for r in rows]
    summary = {}
    for masked, label in ((False, "full"), (True, "masked")):
        for h in (1, 2):
            groups: dict[str, list[Row]] = defaultdict(list)
            for row in cases:
                if (row["masked"], row["horizon"]) != (masked, h):
                    continue
                for g in (
                    "all",
                    row["case"].split("-")[0],
                    row["signal"]["state"],
                    "warm" if row["conditional"]["n"] else "cold",
                    "recognized" if row["recognized"] else "unrecognized",
                ):
                    groups[g].append(row)
            summary[f"{label}Y{h}"] = {g: _summary(v) for g, v in groups.items()}
    return dict(cases=cases, summary=summary)


def evaluate(primary: tuple[Row, Row], external: tuple[Row, Row]) -> Row:
    runs = {"primary": primary, "external": external}
    panels = {k: Panel(k) for k in runs}
    require(all(p.get("sample", "primary") == k for k, (p, _) in runs.items()), "Incorrect sample")
    require(
        all(primary[0][k] == external[0][k] for k in ("model", "method", "prompt")),
        "Incompatible studies",
    )
    require(
        set(k.split("-")[0] for k in panels["primary"].releases).isdisjoint(
            k.split("-")[0] for k in panels["external"].releases
        ),
        "Issuer overlap",
    )
    issued = predict(panels, runs)
    return {
        k: dict(design=digest(plan), answers=digest(answers), **_report(panels[k], issued[k]))
        for k, (plan, answers) in runs.items()
    }
