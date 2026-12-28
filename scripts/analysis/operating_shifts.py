"""As-of sales, gross-margin and expense shocks relative to the economic bridge."""

from __future__ import annotations

from statistics import mean, median

from scripts.analysis.annual_plan import require
from scripts.analysis.economic_forecast import bridge, indexed_bridge
from scripts.analysis.valuation_consensus import Row, number

EPSILON = 1e-12  # Comparisons in fractional units, below the input precision.
SUBSETS = ("D", "M", "T", "DM", "DT", "MT", "DMT")


def band(x: float, threshold: float) -> int:
    return int(x >= threshold - EPSILON) - int(x <= -threshold + EPSILON)


def _dispersion(values: list[float]) -> float:
    center = median(values)
    return median(abs(x - center) for x in values)


def _confirm(values: list[float], threshold: float) -> int:
    left, right = (band(x, threshold) for x in values[-2:])
    return left if left == right else 0


def _growth(values: list[float]) -> list[float]:
    return [b / a - 1 for a, b in zip(values[:-1], values[1:], strict=True)]


def _demand(history: list[float], changes: list[float], outlook: float | None) -> Row:
    annual = _growth(history)
    early, recent = mean(changes[:2]), mean(changes[-2:])
    threshold = max(0.05, _dispersion(annual))
    flag = _confirm([v - early for v in changes], threshold)
    if outlook is not None and flag * (outlook - early) <= EPSILON:
        flag = 0
    rates = changes[-2:] + ([] if outlook is None else [outlook])
    limit = max(0.05, max(map(abs, annual)))
    step = flag * min(limit, abs(recent - early) / 2)
    factor = max(0.0, 1 + median(rates) + step)
    return dict(
        direction=flag,
        threshold=threshold,
        early=early,
        recent=recent,
        changes=changes,
        guidance=outlook,
        step=step,
        factor=factor,
    )


def _margin(base: Row, quarters: list[Row]) -> Row:
    annual = base["annualMargins"]
    spreads = [b - a for a, b in zip(annual[:-1], annual[1:], strict=True)]
    threshold = max(0.01, _dispersion(spreads))
    gross = [q["gross_profit"] / q["revenue"] for q in quarters]
    changes = [b - a for a, b in zip(gross[:4], gross[4:], strict=True)]
    flag = _confirm(changes, threshold)
    delta = mean(changes[-2:])
    margin = min(max(gross), max(min(gross), annual[-1] + delta)) if flag else base["grossMargin"]
    return dict(direction=flag, threshold=threshold, changes=changes, recent=delta, level=margin)


def _turn(quarters: list[Row], demand: Row, margin: Row) -> Row:
    if not all(number(q.get("operating_income")) for q in quarters):
        return dict(direction=None, reason="missing_quarterly_profit")
    pairs = list(zip(quarters[:4], quarters[4:], strict=True))
    changes = [(b["operating_income"] - a["operating_income"]) / a["revenue"] for a, b in pairs]
    early = mean(changes[:2])
    flag = _confirm(changes, 0.01)
    confirmation = any(flag * row["recent"] > EPSILON for row in [demand, margin])
    if band(early, 0.01) != -flag or not confirmation:
        flag = 0
    cost = [q["gross_profit"] - q["operating_income"] for q in quarters]
    shift = 2 * (sum(cost[-2:]) - sum(cost[2:4])) if flag else 0.0
    return dict(
        direction=flag,
        threshold=0.01,
        early=early,
        changes=changes,
        confirmed=confirmation,
        expenseShift=shift,
    )


def _sales(base: Row, history: list[float], d: Row, replacement: float) -> Row:
    if not d["direction"]:
        return {k: base[k] for k in ("sales", "demand", "limits")}
    first = history[-1] * d["factor"] + replacement
    one = min(first, base["limits"][0])
    second = one * (history[-1] / history[-4]) ** (1 / 3)
    cap = one * base["highFactor"] if "highFactor" in base else base["limits"][1]
    return dict(
        sales=[one, min(cap, second)], demand=[first, second], limits=[base["limits"][0], cap]
    )


def _full_path(base: Row, adjusted: Row, flags: Row, key: str) -> Row:
    sales = adjusted["sales"] if "D" in key else base["sales"]
    gm = flags["M"]["level"] if "M" in key else base["grossMargin"]
    shift = flags["T"].get("expenseShift", 0) if "T" in key else 0.0
    expenses = [
        max(base["researchFloor"], base["fixed"] + base["variableRate"] * x + shift) for x in sales
    ]
    return dict(
        sales=sales,
        grossMargin=gm,
        expenses=expenses,
        profit=[x * gm - c for x, c in zip(sales, expenses, strict=True)],
    )


def _masked(packet: Row, base: Row) -> Row:
    rev = packet["revenue"]
    history = rev["annual_index"]
    quarters = rev["quarterly_growth_pct"]
    missing = dict(direction=None, reason="separate_indices")
    if len(quarters) != 4 or not all(map(number, quarters)):
        unavailable = dict(direction=None, reason="missing_quarterly_growth")
        return dict(flags=dict(D=unavailable, M=missing, T=missing), paths={})
    growth = [x / 100 for x in quarters]
    guide = packet["next_q1_sales_guidance_growth_pct"]
    d = _demand(history, growth, None if guide is None else guide / 100)
    adjusted = _sales(base, history, d, 0.0)
    sales = adjusted["sales"]
    profit = [v * base["relativeMargin"] for v in sales]
    return dict(
        flags=dict(D=d, M=missing, T=missing),
        adjusted=adjusted,
        paths=dict(D=dict(sales=sales, profit=profit)),
    )


def shifts(packet: Row, masked: bool, midpoint: float | None = None) -> Row:
    """Use one origin packet, with no identifiers, forecasts, history of errors or labels."""
    require(not masked or midpoint is None, "Use only the rounded guide for masked packets")
    base = indexed_bridge(packet) if masked else bridge(packet, midpoint)
    if not base["available"]:
        unavailable = dict(direction=None, reason=base["reason"])
        return dict(flags={k: unavailable for k in "DMT"}, paths={})
    if masked:
        return _masked(packet, base)
    q = packet["quarters"]
    history = [r["revenue"] for r in packet["annual"]]
    changes = [b["revenue"] / a["revenue"] - 1 for a, b in zip(q[:4], q[4:], strict=True)]
    guide = midpoint / q[4]["revenue"] - 1 if midpoint is not None else None
    d = _demand(history, changes, guide)
    replacement = midpoint - q[4]["revenue"] * d["factor"] if midpoint is not None else 0.0
    adjusted = _sales(base, history, d, replacement)
    m = _margin(base, q)
    flags = dict(D=d, M=m, T=_turn(q, d, m))
    paths = {k: _full_path(base, adjusted, flags, k) for k in SUBSETS}
    return dict(flags=flags, adjusted=adjusted, paths=paths)
