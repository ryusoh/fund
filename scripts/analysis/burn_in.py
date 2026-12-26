"""Reconcile a burn-in equipment forecast. Monetary inputs are USD millions except unitB."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from scripts.analysis.kelly_math import is_finite_number

Row = dict[str, Any]


def cpo_orders(inputs: Row) -> int:
    """Apply redundancy only to qualified demand, then deduct available equipment."""
    for key in ("integrated", "screened", "winRate", "utilization"):
        if not 0 <= inputs[key] <= 1:
            raise ValueError(f"invalid fraction: {key}")
    for key in ("siteBuffer", "shared", "prior"):
        if type(inputs[key]) is not int or inputs[key] < 0:
            raise ValueError(f"invalid equipment count: {key}")
    capacity = (
        inputs["endsPerPic"]
        * inputs["goodPerWafer"]
        * inputs["slots"]
        * 8760
        * inputs["utilization"]
    )
    load = (
        inputs["endsM"]
        * 1e6
        * inputs["integrated"]
        * inputs["screened"]
        * inputs["winRate"]
        * inputs["hours"]
    )
    if capacity <= 0 or load < 0:
        raise ValueError("invalid CPO capacity or demand")
    if not load:
        return 0
    needed = math.ceil(load / capacity) + inputs["siteBuffer"]
    return int(max(0, needed - inputs["shared"] - inputs["prior"]))


def equipment_sales(legs: list[Row]) -> float:
    """Rebuild the value of each line from physical quantities, never formula strings."""
    by_id = {leg["id"]: leg for leg in legs}
    if len(by_id) != len(legs):
        raise ValueError("duplicate revenue line")
    tools = by_id["cpo-fox"]["inputs"]
    orders = cpo_orders(tools)
    cards = by_id["cpo-waferpak"]["inputs"]
    cards["newCells"] = orders
    # Design changes can create orders without a new system, but not on a lost socket.
    designs = (
        cards["designSets"]
        if all(tools[k] for k in ("endsM", "integrated", "screened", "winRate"))
        else 0
    )
    cards["paidDesignSets"] = designs
    units = {"cpo-fox": orders, "cpo-waferpak": (orders + designs) * cards["cardsPerCell"]}
    for leg in legs:
        terms = leg["inputs"]
        count = units.get(leg["id"], terms.get("equivalents"))
        price = terms["unitB"]
        if not is_finite_number(count) or count < 0 or not is_finite_number(price) or price <= 0:
            raise ValueError("invalid equipment units or price")
        leg["valueB"] = round(count * price, 10)
    return round(math.fsum(leg["valueB"] for leg in legs) * 1000, 7)


def operating_pe(fade: Row) -> float:
    """Discount after-reinvestment earnings, then capitalize the mature payout."""
    n, k, g, roic = (fade[key] for key in ("years", "required", "perpetual", "roic"))
    start = fade["initial"]
    if not 0 <= g <= start < roic or k <= g or n < 0:
        raise ValueError("invalid fade economics")
    multiple, discounted = 0.0, 1.0
    for year in range(1, n + 1):
        growth = start + (g - start) * year / n
        discounted *= (1 + growth) / (1 + k)
        multiple += discounted * (1 - growth / roic)
    return float(multiple + discounted * (1 + g) * (1 - g / roic) / (k - g))


def cash_path(opening: Row, plan: Row, sales: float) -> list[Row]:
    """FY1 can be a full operating forecast or a remaining-period stress after Q1.

    Opening cash already includes Q1. Strip the same after-tax interest from
    realized owner flow as from the full operating forecast before subtracting it.
    """
    tax = opening["tax"]
    cash = opening["cashM"]
    shield = opening["shieldM"]
    result = []
    for i, year in enumerate(plan["years"]):
        revenue = year.get("salesM", sales)
        ebit = revenue * year["grossMargin"] - year["cashOpexM"] - year["sbcM"] - year["daM"]
        nopat = ebit - max(0, ebit) * tax
        used = min(shield, max(0, ebit) * tax * opening["shieldCap"])
        shield -= used
        flow = nopat + used + year["daM"] - year["capexM"] - year["wcM"]
        period = 1.0 if i else 0.75
        interest = cash * opening["yield"] * (1 - tax) * period
        sbc = year["sbcM"]
        if not i:
            if plan.get("remainingOnly"):
                # Remaining costs and revenue are entered as annual run rates.
                if ebit >= 0:
                    raise ValueError("remaining-only stress requires an operating loss")
                ebit = opening["q1EbitM"] + period * ebit
                nopat = ebit - max(0, ebit) * tax
                flow *= period
                sbc = opening["q1SbcM"] + period * sbc
            else:
                flow -= opening["q1OwnerM"] - opening["q1InterestM"] * (1 - tax)
        cash += flow + interest
        reported = flow + interest + (0 if i else opening["q1OwnerM"]) + sbc
        result.append(
            dict(
                ebit=ebit,
                nopat=nopat,
                shield=used,
                flow=flow,
                interest=interest,
                cash=cash,
                reportedFcf=reported,
                ownerFcf=reported - sbc,
            )
        )
    return result


def owner_dcf(opening: Row, plan: Row, path: list[Row], horizon: float, shares: float) -> float:
    """Counterfactual distribution of available cash, using the same post-sale economics."""
    stub = horizon - len(path) + 1
    if not 0 < stub <= 0.75:
        raise ValueError("the first fiscal end must follow the Q1 cash snapshot")
    remaining = stub / 0.75
    # Prorate the unreported part of Q2 through the valuation date.
    cash = opening["cashM"] + (1 - remaining) * (path[0]["flow"] + path[0]["interest"])
    value = cash - plan["reserveM"] - plan["impairmentM"]
    discount = 1 + plan["fade"]["required"]
    for i, row in enumerate(path):
        value += row["flow"] * (1 if i else remaining) / discount ** (stub + i)
    value += path[-1]["nopat"] * operating_pe(plan["fade"]) / discount**horizon
    return float(value / shares)


def project(model: Row, scenario: Row) -> list[Row]:
    """Update only the operating forecast fields of an opted-in scenario."""
    prefs = model["preferences"]
    horizon = prefs["horizon"]
    drivers = scenario["drivers"]
    plan = drivers["burnIn"]
    sales = equipment_sales(drivers["revenueBuild"])
    years = plan["years"]
    if (
        len(years) != len(prefs["fiscalEnds"])
        or "salesM" in years[-1]
        or any("salesM" not in row for row in years[:-1])
    ):
        raise ValueError("specify interim sales only and build exit sales from equipment")
    path = cash_path(model["burnIn"], plan, sales)
    end = path[-1]
    shares = drivers["sharesM"]
    eps = end["nopat"] / shares
    if eps <= 0 or min(row["cash"] for row in path) < 0:
        raise ValueError("loss exit or funding gap requires a separate recovery valuation")
    drivers.update(
        derivedRevenueB=round(sales / 1000, 10),
        netMargin=round(end["nopat"] / sales, 9),
        derivedEps=round(eps, 8),
        horizonYears=horizon,
    )
    growth = scenario["growth"]
    if "nearTermYears" in growth:
        raise ValueError("an explicit operating schedule cannot also use a growth stage")
    if not plan.get("remainingOnly"):
        drivers["ownerDcf"] = round(owner_dcf(model["burnIn"], plan, path, horizon, shares), 6)
    growth.update(
        interimEps=[round(row["nopat"] / shares, 8) for row in path[:-1]],
        epsCagr=round((eps / prefs["overrides"]["eps"]) ** (1 / horizon) - 1, 9),
    )
    cash = max(0.0, end["cash"] - plan["reserveM"] - plan["impairmentM"])
    scenario["valuation"].update(
        exitPe=round(operating_pe(plan["fade"]), 6), exitCashPerShare=round(cash / shares, 8)
    )
    return path


def rebuild(config: Row) -> bool:
    """Recalculate from inputs on sync. On a copy this also detects stale model outputs."""
    model = config.get("model", {})
    if "burnIn" not in model:
        return False
    scenarios = deepcopy(config["scenarios"])
    for scenario in scenarios:
        project(model, scenario)
    if scenarios == config["scenarios"]:
        return False
    config["scenarios"] = scenarios
    return True
