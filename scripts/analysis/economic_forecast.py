"""As-of operating bridge with explicit demand, investment and cost constraints."""

from __future__ import annotations

from statistics import median

from scripts.analysis.annual_plan import require
from scripts.analysis.valuation_consensus import Row, number


def _pairs(levels: list[float]) -> list[tuple[float, float]]:
    return list(zip(levels[:-1], levels[1:], strict=True))


def _income_limit(income: list[float]) -> float | None:
    if len(income) != 5 or not all(map(number, income)) or 0 in income[:-1]:
        return None
    return median(abs((b - a) / a) for a, b in _pairs(income))


def _research(years: list[Row]) -> float:
    return next((r["research"] for r in reversed(years) if r.get("research") is not None), 0.0)


def _costs(years: list[Row], sales: list[float]) -> Row:
    history = [r["revenue"] for r in years]
    margins = [r["gross_profit"] / r["revenue"] for r in years]
    costs = [r["gross_profit"] - r["operating_income"] for r in years]
    slopes = [
        (b - a) / (d - c)
        for (a, b), (c, d) in zip(_pairs(costs), _pairs(history), strict=True)
        if c != d
    ]
    variable = max(0.0, min(costs[-1] / history[-1], median(slopes) if slopes else 0.0))
    fixed = costs[-1] - variable * history[-1]
    floor = _research(years)
    return dict(
        variableRate=variable,
        fixed=fixed,
        researchFloor=floor,
        annualMargins=margins,
        expenses=[max(floor, fixed + variable * v) for v in sales],
    )


def _sales(years: list[Row], q: list[Row], midpoint: float | None) -> Row:
    history = [r["revenue"] for r in years]
    ratios = [
        max(b - a, 0) / r["capex"] for (a, b), r in zip(_pairs(history), years[:-1], strict=True)
    ]
    funded = min(years[-1]["capex"], max(0, years[-1]["cash_from_operations"]))
    allowance = funded * median(ratios)
    quarterly = [r["revenue"] for r in q]
    peak = 4 * max(quarterly[-4:] + ([midpoint] if midpoint is not None else []))
    caps = [peak + h * allowance for h in (1, 2)]
    rates = [quarterly[i] / quarterly[i - 4] for i in (6, 7)]
    q1 = quarterly[4]
    if midpoint is not None:
        rates.append(midpoint / q1)
    demand1 = history[-1] * median(rates)
    if midpoint is not None:
        demand1 += midpoint - q1 * median(rates)
    sales1 = min(caps[0], demand1)
    demand2 = sales1 * (history[-1] / history[-4]) ** (1 / 3)
    sales2 = min(caps[1], demand2)
    return dict(
        sales=[sales1, sales2],
        demand=[demand1, demand2],
        limits=caps,
        unfundedDemand=[demand1 - sales1, demand2 - sales2],
        peakRunRate=peak,
        reinvestment=funded,
        productivity=ratios,
        allowance=allowance,
    )


def _available(years: list[Row], q: list[Row]) -> bool:
    if len(years) != 5 or len(q) != 8:
        return False
    if any(
        not number(r.get("revenue")) or r["revenue"] <= 0 or not number(r.get("gross_profit"))
        for r in years + q
    ):
        return False
    if any(
        not number(r.get("operating_income")) or not number(r.get("capex")) or r["capex"] < 0
        for r in years
    ):
        return False
    last = years[-1]
    return bool(
        number(last.get("cash_from_operations"))
        and all(r["capex"] > 0 for r in years[:-1])
        and number(_research(years))
        and _research(years) >= 0
        and last["gross_profit"] >= last["operating_income"]
    )


def bridge(packet: Row, midpoint: float | None = None) -> Row:
    """Two annual operating levels in like units. No analyst, valuation or outcome input."""
    years, q = packet.get("annual", []), packet.get("quarters", [])
    require(midpoint is None or number(midpoint) and midpoint > 0, "Invalid sales guidance")
    limit = _income_limit([r.get("operating_income") for r in years])
    if not _available(years, q):
        return dict(available=False, limit=limit, reason="missing_comparables")
    sales = _sales(years, q, midpoint)
    costs = _costs(years, sales["sales"])
    recent = sum(r["gross_profit"] for r in q[-2:]) / sum(r["revenue"] for r in q[-2:])
    margins = costs["annualMargins"]
    margin = max(min(margins), min(recent, max(margins)))
    profit = [v * margin - c for v, c in zip(sales["sales"], costs["expenses"], strict=True)]
    return dict(
        available=True,
        limit=limit,
        profit=profit,
        recentMargin=recent,
        grossMargin=margin,
        **sales,
        **costs,
    )


def indexed_bridge(packet: Row) -> Row:
    """Reduced series cannot identify absolute margins, expenses or capital available."""
    rev = packet["revenue"]
    sales = rev["annual_index"]
    income = packet["operating_income"]["annual_index"]
    limit = _income_limit(income)
    changes = rev["quarterly_growth_pct"][-2:]
    if (
        len(sales) != 5
        or len(income) != 5
        or len(changes) != 2
        or not all(map(number, income + sales + changes))
        or min(sales) <= 0
    ):
        return dict(available=False, limit=limit, reason="missing_indices")
    outlook = packet["next_q1_sales_guidance_growth_pct"]
    guidance = [1 + outlook / 100] if outlook is not None else []
    recent = median([1 + x / 100 for x in changes] + guidance)
    high = max([1.0] + [b / a for a, b in _pairs(sales)])
    factor = (sales[-1] / sales[-4]) ** (1 / 3)
    first = min(recent, max([high] + guidance)) * sales[-1]
    second = first * min(high, factor)
    margin = median(a / b for a, b in zip(income[-3:], sales[-3:], strict=True))
    return dict(
        available=True,
        limit=limit,
        profit=[first * margin, second * margin],
        sales=[first, second],
        relativeMargin=margin,
        highFactor=high,
        demand=[sales[-1] * recent, first * factor],
        limits=[sales[-1] * max([high] + guidance), first * high],
    )
