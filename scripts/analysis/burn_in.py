"""Reconcile a burn-in equipment forecast. Monetary inputs are USD millions except unitB."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from scripts.analysis.kelly_math import is_finite_number

Row = dict[str, Any]


def _validate_workload(inputs: Row, fraction_keys: tuple[str, ...]) -> None:
    for key in fraction_keys:
        if not 0 <= inputs[key] <= 1:
            raise ValueError(f"invalid fraction: {key}")
    for key in ("siteBuffer", "shared", "prior"):
        if type(inputs[key]) is not int or inputs[key] < 0:
            raise ValueError(f"invalid equipment count: {key}")


def _orders_from_load(load: float, capacity: float, inputs: Row, label: str) -> int:
    if capacity <= 0 or load < 0:
        raise ValueError(f"invalid {label} capacity or demand")
    if not load:
        return 0
    needed = math.ceil(load / capacity) + inputs["siteBuffer"]
    return int(max(0, needed - inputs["shared"] - inputs["prior"]))


def cpo_orders(inputs: Row) -> int:
    """Apply redundancy only to qualified demand, then deduct available equipment."""
    _validate_workload(inputs, ("integrated", "screened", "winRate", "utilization"))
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
    return _orders_from_load(load, capacity, inputs, "CPO")


def wlbi_orders(inputs: Row) -> int:
    """Size high-power AI processor WLBI tools from wafer die yield and slot hours."""
    _validate_workload(inputs, ("wlbiShare", "winRate", "utilization"))
    capacity = inputs["goodPerWafer"] * inputs["slots"] * 8760 * inputs["utilization"]
    load = (
        inputs["acceleratorsM"]
        * 1e6
        * inputs["diesPerPkg"]
        * inputs["wlbiShare"]
        * inputs["winRate"]
        * inputs["hours"]
    )
    return _orders_from_load(load, capacity, inputs, "WLBI")


def _link_contactor_leg(
    by_id: dict[str, Row],
    units: dict[str, float],
    tool_id: str,
    card_id: str,
    orders: int,
    active_keys: tuple[str, ...],
) -> None:
    tools = by_id[tool_id]["inputs"]
    units[tool_id] = orders
    if card_id not in by_id:
        return
    cards = by_id[card_id]["inputs"]
    cards["newCells"] = orders
    # Design changes can create orders without a new system, but not on a lost socket.
    designs = cards["designSets"] if all(tools[k] for k in active_keys) else 0
    cards["paidDesignSets"] = designs
    units[card_id] = (orders + designs) * cards["cardsPerCell"]


def equipment_sales(legs: list[Row]) -> float:
    """Rebuild the value of each line from physical quantities, never formula strings."""
    by_id = {leg["id"]: leg for leg in legs}
    if len(by_id) != len(legs):
        raise ValueError("duplicate revenue line")
    units: dict[str, float] = {}
    if "cpo-fox" in by_id:
        _link_contactor_leg(
            by_id,
            units,
            "cpo-fox",
            "cpo-waferpak",
            cpo_orders(by_id["cpo-fox"]["inputs"]),
            ("endsM", "integrated", "screened", "winRate"),
        )
    if "ai-wlbi-fox" in by_id:
        _link_contactor_leg(
            by_id,
            units,
            "ai-wlbi-fox",
            "ai-wlbi-waferpak",
            wlbi_orders(by_id["ai-wlbi-fox"]["inputs"]),
            ("acceleratorsM", "diesPerPkg", "wlbiShare", "winRate"),
        )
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


def _year_operating_inputs(revenue: float, year: Row) -> tuple[float, float]:
    """Compute GAAP EBIT without double-counting COGS SBC/D&A, plus cash SBC cost."""
    cogs_sbc = float(year.get("cogsSbcM", 0.0))
    cogs_da = float(year.get("cogsDaM", 0.0))
    if not 0 <= cogs_sbc <= year["sbcM"] or not 0 <= cogs_da <= year["daM"]:
        raise ValueError("COGS share cannot exceed total SBC or D&A")
    sbc_cash = year.get("sbcCashM", year["sbcM"])
    if not is_finite_number(sbc_cash) or sbc_cash < 0:
        raise ValueError("invalid SBC cash replacement cost")
    opex_sbc = year["sbcM"] - cogs_sbc
    opex_da = year["daM"] - cogs_da
    ebit = revenue * year["grossMargin"] - year["cashOpexM"] - opex_sbc - opex_da
    return float(ebit), float(sbc_cash)


def _apply_tax_shield(
    gross_tax: float, uncapped: float, capped: float, cap_rate: float
) -> tuple[float, float, float]:
    """Apply pre-2018 uncapped NOLs at 100%, then capped shield up to cap_rate."""
    uncapped_used = min(uncapped, gross_tax)
    capped_used = min(capped, max(0.0, gross_tax - uncapped_used) * cap_rate)
    return uncapped_used + capped_used, uncapped - uncapped_used, capped - capped_used


def cash_path(opening: Row, plan: Row, sales: float) -> list[Row]:
    """FY1 can be a full operating forecast or a remaining-period stress after Q1.

    Opening cash already includes Q1. Strip the same after-tax interest from
    realized owner flow as from the full operating forecast before subtracting it.
    """
    tax = opening["tax"]
    cash = opening["cashM"]
    uncapped = float(opening.get("uncappedShieldM", 0.0))
    shield = float(opening["shieldM"])
    q1_sbc_cash = float(opening["q1SbcCashM"] if "q1SbcCashM" in opening else opening["q1SbcM"])
    result = []
    for i, year in enumerate(plan["years"]):
        revenue = year.get("salesM", sales)
        ebit, sbc_cash = _year_operating_inputs(revenue, year)
        gross_tax = max(0.0, ebit) * tax
        nopat = ebit - gross_tax
        used, uncapped, shield = _apply_tax_shield(
            gross_tax, uncapped, shield, opening["shieldCap"]
        )
        flow = nopat + used + year["daM"] - year["capexM"] - year["wcM"] + year["sbcM"] - sbc_cash
        period = 1.0 if i else 0.75
        interest = cash * opening["yield"] * (1 - tax) * period
        if not i:
            if plan.get("remainingOnly"):
                # Remaining costs and revenue are entered as annual run rates.
                if ebit >= 0:
                    raise ValueError("remaining-only stress requires an operating loss")
                ebit = opening["q1EbitM"] + period * ebit
                nopat = ebit - max(0.0, ebit) * tax
                flow *= period
                sbc_cash = q1_sbc_cash + period * sbc_cash
            else:
                flow -= opening["q1OwnerM"] - opening["q1InterestM"] * (1 - tax)
        cash += flow + interest
        reported = flow + interest + (0 if i else opening["q1OwnerM"]) + sbc_cash
        result.append(
            dict(
                ebit=ebit,
                nopat=nopat,
                shield=used,
                flow=flow,
                interest=interest,
                cash=cash,
                reportedFcf=reported,
                ownerFcf=reported - sbc_cash,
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
