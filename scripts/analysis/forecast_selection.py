"""Abstain from adjustments without sufficient as-of evidence for the path."""

from __future__ import annotations

from statistics import median

from scripts.analysis.annual_plan import require
from scripts.analysis.operating_forecast import Forecast, Observation, issue
from scripts.analysis.valuation_consensus import Row, number


def _evidence_errors(records: list[Row], path: str, center: float) -> Row:
    groups = [r["key"].rsplit("-", 1) for r in records]
    require(all(len(g) == 2 and g[0] and g[-1].isdigit() for g in groups), "Need issuer-year keys")
    issuers = len({g[0] for g in groups})
    years = len({int(g[1]) for g in groups})
    residuals = [r["residuals"][path] for r in records]
    agreeing = sum(x * center > 0 for x in residuals)
    mad = median(abs(x - center) for x in residuals) if residuals else None
    return dict(issuers=issuers, years=years, agreeing=agreeing, mad=mad)


def _gate(trace: Row, path: str, limit: float | None, state: str, available: bool) -> Row:
    n = trace["n"]
    center = trace["offsets"][path]
    e = _evidence_errors(trace["used"], path, center)
    proposed = center * trace["weight"]
    tests = {
        "missing_path": not available,
        "no_state": state == "unavailable",
        "few_records": n < 3,
        "few_issuers": e["issuers"] < 2,
        "few_vintages": e["years"] < 2,
        "no_consensus": center == 0 or 3 * e["agreeing"] < 2 * n,
        "dispersed": e["mad"] is not None and e["mad"] > abs(center),
        "missing_scale": limit is None,
        "excessive": limit is not None and abs(proposed) > limit,
    }
    reasons = [k for k, fail in tests.items() if fail]
    raw = trace["raw"][path]
    automatic = trace["adjusted"][path] if available else raw
    used = [
        dict(
            key=r["key"],
            origin=r["origin"],
            end=r["end"],
            filed=r["filed"],
            source=r["source"],
            residual=r["residuals"][path],
        )
        for r in trace["used"]
    ]
    return dict(
        raw=raw,
        automatic=automatic,
        selected=raw if reasons else automatic,
        accepted=not reasons,
        reasons=reasons,
        used=used,
        n=n,
        proposed=proposed,
        median=center,
        limit=limit,
        weight=trace["weight"],
        **e,
    )


def select(
    current: Forecast,
    state: str,
    limit: float | None,
    available: bool,
    history: list[Observation],
    metadata: dict[Forecast, tuple[str, bool]],
) -> Row:
    """Use only earlier matched primary records. A fallback cannot become model training data."""
    require(limit is None or number(limit) and limit >= 0, "Invalid movement limit")
    require(
        available or current.agent == current.model, "Unavailable bridge must use analyst fallback"
    )
    valid = {"expansion", "contraction", "mixed", "upturn", "downturn"}
    require(state in valid or state == "unavailable", "Invalid state")
    matches = []
    for obs in history:
        f = obs.origin
        if obs.filed >= current.cutoff or f.cutoff >= current.cutoff:
            continue
        if (f.masked, f.horizon) != (current.masked, current.horizon):
            continue
        if f in metadata and state in valid and metadata[f][0] == state:
            matches.append(obs)
    mechanical = [v for v in matches if metadata[v.origin][1]] if available else []
    analyst = _gate(issue(current, matches), "agent", limit, state, True)
    model = _gate(issue(current, mechanical), "model", limit, state, available)
    return dict(analyst=analyst, model=model)
