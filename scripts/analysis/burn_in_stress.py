"""Read-only AEHR stresses. Run with python -m scripts.analysis.burn_in_stress."""

from __future__ import annotations

import math
from copy import deepcopy

from scripts.analysis.burn_in import (
    Row,
    cash_path,
    equipment_sales,
    fleet_sales,
    operating_pe,
    project,
)
from scripts.analysis.scenario_checkpoints import load_config


def _terminal(opening: Row, drivers: Row, sales: float) -> float:
    plan = drivers["burnIn"]
    path = cash_path(opening, plan, sales)
    if min(row["cash"] for row in path) < 0:
        raise ValueError("funding gap in stress")
    end = path[-1]
    cash = max(0, end["cash"] - plan["reserveM"] - plan["impairmentM"])
    # A loss exit uses only the recovery ceiling before closure costs.
    return float((max(0, end["nopat"]) * operating_pe(plan["fade"]) + cash) / drivers["sharesM"])


def _alternate_base(opening: Row, base: Row, consensus: float, growth: float | None) -> float:
    drivers = deepcopy(base)
    years = drivers["burnIn"]["years"]
    sales = drivers["derivedRevenueB"] * 1000
    extra = 0.0
    original = deepcopy(years)
    for i, row in enumerate(years[1:]):
        if growth is None:
            # Shift deliveries and gross margin one year. No new working capital in the pause.
            row.update(
                salesM=original[i]["salesM"],
                grossMargin=original[i]["grossMargin"],
                wcM=original[i]["wcM"] if i else 0,
            )
        else:
            prior = row.get("salesM", sales)
            revenue = consensus * (1 + growth) ** i
            delta = revenue - prior
            row["grossMargin"] = (prior * row["grossMargin"] + delta * 0.30) / revenue
            row["wcM"] += 0.40 * (delta - extra)
            row["salesM"] = revenue
            extra = delta
    return _terminal(opening, drivers, years[-1].pop("salesM"))


def _prices(prefs: Row, values: dict[str, float], weights: dict[str, float]) -> tuple[float, float]:
    horizon = prefs["horizon"]
    mean = sum(weights[k] * v for k, v in values.items())
    geo = math.prod(v ** weights[k] for k, v in values.items())
    hurdle = mean / (1 + prefs["targetCagr"]) ** horizon
    guard = geo / (1 + prefs["benchmark"]["value"]) ** horizon
    return hurdle, min(hurdle, guard)


def sensitivities(config: Row) -> dict[str, tuple[float, float]]:
    """Return mean hurdle and guarded price without modifying the reference cases."""
    model = config["model"]
    opening = model["burnIn"]
    prefs = model["preferences"]
    states = {s["id"]: s for s in deepcopy(config["scenarios"])}
    weights = {key: s["prob"] for key, s in states.items()}
    if set(states) != {"bull", "base", "bear"} or not math.isclose(sum(weights.values()), 1):
        raise ValueError("expected three weighted burn-in paths")
    values = {}
    for key, sc in states.items():
        project(model, sc)
        d = sc["drivers"]
        values[key] = _terminal(opening, d, d["derivedRevenueB"] * 1000)
    results = {"Reference": _prices(prefs, values, weights)}
    base = states["base"]["drivers"]
    consensus = config["market"]["consensus"]["fy1"]["revAvg"] / 1e6
    for growth in (0.10, 0.20, 0.25):
        alternative = _alternate_base(opening, base, consensus, growth)
        results[f"FY28 consensus then {growth:.0%}"] = _prices(
            prefs, values | dict(base=alternative), weights
        )
    half = weights["bear"] / 2
    delay = _alternate_base(opening, base, consensus, None)
    results["Half of bear weight to delay"] = _prices(
        prefs, values | dict(delay=delay), weights | dict(bear=half, delay=half)
    )
    bear = deepcopy(states["bear"]["drivers"])
    years = bear["burnIn"]["years"]
    for year in years[-2:]:
        year["cashOpexM"] = years[0]["cashOpexM"]
    recovery = _terminal(opening, bear, bear["derivedRevenueB"] * 1000)
    results["No cuts in downturn"] = _prices(prefs, values | dict(bear=recovery), weights)
    # Partial derivatives on exit revenue hold costs and working capital fixed.
    for label, changes in (
        ("No dedicated AI wafer sales", {"ai-wlbi-fox": -1.0, "ai-wlbi-waferpak": -1.0}),
        ("No dedicated CPO", {"cpo-fox": -1.0, "cpo-waferpak": -1.0}),
        ("Sonoma -25%", {"sonoma": -0.25}),
        ("Other contactors -25%", {"contactors": -0.25}),
        ("Both -25%", {"sonoma": -0.25, "contactors": -0.25}),
        ("Sonoma +25%", {"sonoma": 0.25}),
        ("Other contactors +25%", {"contactors": 0.25}),
        ("Both +25%", {"sonoma": 0.25, "contactors": 0.25}),
    ):
        variant = values.copy()
        for key in ("bull", "base"):
            d = states[key]["drivers"]
            sales = sum(
                leg["valueB"] * (1 + changes.get(leg["id"], 0)) for leg in d["revenueBuild"]
            )
            variant[key] = _terminal(opening, d, sales * 1000)
        results[label] = _prices(prefs, variant, weights)
    for label, margin_delta, rate in (
        ("Gross margin -3 points", -0.03, None),
        ("Gross margin +3 points", 0.03, None),
        ("Exit required return 10.5%", 0.0, 0.105),
        ("Exit required return 12.5%", 0.0, 0.125),
    ):
        variant = values.copy()
        for key in ("bull", "base"):
            d = deepcopy(states[key]["drivers"])
            if rate is None:
                for year in d["burnIn"]["years"]:
                    year["grossMargin"] += margin_delta
            else:
                d["burnIn"]["fade"]["required"] = rate
            variant[key] = _terminal(opening, d, d["derivedRevenueB"] * 1000)
        results[label] = _prices(prefs, variant, weights)
    normalized = {
        key: sc["valuation"]["exitCashPerShare"]
        + sc["valuation"]["exitPe"] * sc["growth"]["interimEps"][-1]
        for key, sc in states.items()
    }
    results["Prior EPS with exit cash"] = _prices(prefs, normalized, weights)
    return results


def _reprice_year(row: Row, before: float, after: float, prior_delta: float) -> float:
    """Apply the same operating leverage and reinvestment to gains and losses."""
    delta = after - before
    row["grossMargin"] = (before * row["grossMargin"] + 0.30 * delta) / after
    row["wcM"] += 0.40 * (delta - prior_delta)
    row["capexM"] += 0.05 * delta
    return delta


def _package_workload(
    plan: Row, legs: list[Row], displaced: float, positions: int | None, mix: float
) -> None:
    """Scale package hours per device, leaving actual processor volumes intact for FOX."""
    fleet = plan["fleet"]
    if not 0 <= displaced <= fleet["packageOnly"]:
        raise ValueError("invalid package displacement")
    if not 0 <= mix <= 1 or (positions is not None and positions <= 0):
        raise ValueError("invalid high-power mix or positions")
    # Weighted time per device is proportional to the reciprocal of active positions.
    load = 1 if positions is None else 1 - mix + mix * fleet["sites"] / positions
    retained = 1 - displaced / (fleet["packageOnly"] + fleet["dual"])
    # Second program ramps from FY28. Wafer substitution starts only in FY30.
    schedule = deepcopy(plan)
    years = schedule["years"]
    for i, year in enumerate(years[1:-1], 1):
        year["devicesM"] *= load * (retained if i == len(years) - 2 else 1)
    tools = next(leg["inputs"] for leg in legs if leg["id"] == "ai-wlbi-fox")
    devices = tools["acceleratorsM"]
    tools["acceleratorsM"] = devices * load * retained
    fleet_sales(schedule, legs)
    tools["acceleratorsM"] = devices
    for target, source in zip(plan["years"][:-1], years[:-1], strict=True):
        target["salesM"] = source["salesM"]


def production_case(
    opening: Row,
    drivers: Row,
    hours: float,
    *,
    positions: int | None = None,
    mix: float = 0.5,
    adoption: float = 1,
    late: bool = False,
    substitute: bool = False,
    longer_fade: bool = False,
) -> Row:
    """Rebuild package demand from FY28 and wafer demand from FY30, carrying capacity."""
    d = deepcopy(drivers)
    plan, legs = d["burnIn"], d["revenueBuild"]
    prior, end = plan["years"][-2:]
    terms = {leg["id"]: leg["inputs"] for leg in legs}
    tools, cards = terms["ai-wlbi-fox"], terms["ai-wlbi-waferpak"]
    installed = tools["prior"]
    working = installed - tools["siteBuffer"]
    if hours <= 0 or working < 0 or installed <= 0 or tools["shared"]:
        raise ValueError("expected an installed, dedicated AI wafer fleet")
    new_share = tools["wlbiShare"] * adoption
    if new_share < plan["fleet"]["dual"] or (late and substitute):
        raise ValueError("inconsistent wafer and package routes")
    displaced = new_share - tools["wlbiShare"] if substitute else 0
    if new_share + plan["fleet"]["packageOnly"] - displaced > 1:
        raise ValueError("wafer adoption exceeds remaining package pool")
    _package_workload(plan, legs, displaced, positions, mix)
    if not late:
        # Keep site spares fixed. Treat the change in productive tools as FY30 orders.
        tools["prior"] = tools["siteBuffer"] + math.ceil(
            working * adoption * hours / tools["hours"]
        )
        cards["designSets"] = round(cards["designSets"] * tools["prior"] / installed)
    tools.update(hours=hours, wlbiShare=new_share)
    first_fill = cards["cardsPerCell"] * cards["unitB"]
    prior["salesM"] += (tools["prior"] - installed) * (tools["unitB"] + first_fill) * 1000
    delta = 0.0
    for original, row in zip(drivers["burnIn"]["years"][:-1], plan["years"][:-1], strict=True):
        delta = _reprice_year(row, original["salesM"], row["salesM"], delta)
    sales = equipment_sales(legs)
    _reprice_year(end, drivers["derivedRevenueB"] * 1000, sales, delta)
    if longer_fade:
        plan["fade"].update(years=12, initial=0.25)
    return dict(
        prior=tools["prior"],
        orders=cards["newCells"],
        refresh=cards["paidDesignSets"],
        rampSales=plan["years"][1]["salesM"],
        packageOrders=terms["sonoma"]["equivalents"],
        priorSales=prior["salesM"],
        sales=sales,
        terminal=_terminal(opening, d, sales),
    )


def overlap_sales(drivers: Row, monthly: int, extra_cells: int) -> float:
    """Replace FY28 package deliveries and add only incremental recognized FOX cells."""
    terms = {leg["id"]: leg["inputs"] for leg in drivers["revenueBuild"]}
    plan = drivers["burnIn"]
    package = terms["sonoma"]["unitB"] + plan["fleet"]["packageKits"] * terms["contactors"]["unitB"]
    cards = terms["ai-wlbi-waferpak"]
    cell = terms["ai-wlbi-fox"]["unitB"] + cards["cardsPerCell"] * cards["unitB"]
    return float(
        plan["years"][1]["otherSalesM"] + (12 * monthly * package + extra_cells * cell) * 1000
    )


def customer_cost(drivers: Row, hours: float) -> float:
    """Annualize one fully utilized operating cell at the modeled duty cycle, USD/package."""
    terms = {leg["id"]: leg["inputs"] for leg in drivers["revenueBuild"]}
    tools, cards = terms["ai-wlbi-fox"], terms["ai-wlbi-waferpak"]
    sets = cards["cardsPerCell"] * cards["unitB"] * 1e9
    packages = (
        8760
        * tools["utilization"]
        * tools["slots"]
        * tools["goodPerWafer"]
        / (hours * tools["diesPerPkg"])
    )
    # Five years, 10% capital cost, one extra design set per two years, $10 variable cost.
    annual = (tools["unitB"] * 1e9 + sets) * 0.10 / (1 - 1.10**-5) + sets / 2
    return float(annual / packages + 10)


def _print_opportunity(config: Row) -> None:
    states = {s["id"]: s for s in deepcopy(config["scenarios"])}
    for state in states.values():
        project(config["model"], state)
    base, bull = (states[k]["drivers"] for k in ("base", "bull"))
    prefs, opening = config["model"]["preferences"], config["model"]["burnIn"]
    spot = config["market"]["price"]
    weights = {k: s["prob"] for k, s in states.items()}
    bear = states["bear"]["drivers"]
    loss = _terminal(opening, bear, bear["derivedRevenueB"] * 1000)
    print("FY28 Sonoma/month  Extra FOX   Base $M  Bull $M")
    for monthly, extra in ((12, 0), (18, 0), (24, 0), (24, 2), (26, 0)):
        print(
            f"{monthly:>17} {extra:>10} {overlap_sales(base, monthly, extra):>9.2f}"
            f" {overlap_sales(bull, monthly, extra):>8.2f}"
        )
    print("Hours   USD/package   Avoided losses per 10k to break even ($5k / $10k / $20k)")
    for hours in (12, 24, 36, 48):
        cost = customer_cost(bull, hours)
        print(f"{hours:>5} {cost:>13.2f} {2 * cost:>35.2f} {cost:>8.2f} {cost / 2:>8.2f}")
    print("FY28 base sales, bull equipment and sales, conditional returns and weighted prices")
    print(
        "Case                   FY28 base   PLBI  Prior  New  Sets   FY30 $M   FY31 $M"
        "  Bull $   CAGR  Base $   Mean  Guard"
    )
    cases: list[tuple[str, int, Row]] = [
        ("Short", 12, {}),
        ("Reference", 24, {}),
        ("Long", 36, {}),
        ("Double", 48, {}),
        ("2nd chip, 44 sites", 24, dict(positions=44)),
        ("2nd chip, 16 sites", 24, dict(positions=16)),
        ("2nd chip, 11 sites", 24, dict(positions=11)),
        ("Double only in FY31", 48, dict(late=True)),
        ("2x adoption", 24, dict(adoption=2)),
        ("2x, 16 sites", 24, dict(adoption=2, positions=16)),
        ("2x, 11 sites", 24, dict(adoption=2, positions=11)),
        ("2x replaces package", 24, dict(adoption=2, substitute=True)),
        ("2x and 36h", 36, dict(adoption=2)),
        ("2x, 36h, substitution", 36, dict(adoption=2, substitute=True)),
        ("2x, 36h, long fade", 36, dict(adoption=2, longer_fade=True)),
    ]
    for label, hours, changes in cases:
        high = production_case(opening, bull, hours, **changes)
        mid = production_case(opening, base, hours, **changes)
        values = dict(bull=high["terminal"], base=mid["terminal"], bear=loss)
        mean, guard = _prices(prefs, values, weights)
        cagr = (high["terminal"] / spot) ** (1 / prefs["horizon"]) - 1
        print(
            f"{label:<22} {mid['rampSales']:>9.2f} {high['packageOrders']:>6}"
            f" {high['prior']:>5} {high['orders']:>4} {high['refresh']:>5}"
            f" {high['priorSales']:>9.2f} {high['sales']:>9.2f} {high['terminal']:>7.2f}"
            f" {cagr:>6.2%} {mid['terminal']:>7.2f} {mean:>6.2f} {guard:>6.2f}"
        )
        if changes.get("longer_fade"):
            print("Extended growth at spot, minimum bull weight for both price tests")
            for downside in (0.05, 0.10, 0.15, weights["bear"]):
                threshold = required_bull_weight(prefs, values, spot, downside)
                answer = f"{threshold:.2%}" if math.isfinite(threshold) else "unattainable"
                print(f"Bear {downside:.0%}    Bull {answer}")
            favorable = dict(bull=0.50, base=0.45, bear=0.05)
            mean, guard = _prices(prefs, values, favorable)
            print(f"Illustrative 50/45/5 weights: mean ${mean:.2f}   guarded ${guard:.2f}")


def required_bull_weight(
    prefs: Row, values: dict[str, float], spot: float, bear_weight: float
) -> float:
    """Hold bear fixed and transfer weight from base until both tests pass."""
    high, mid, low = (values[key] for key in ("bull", "base", "bear"))
    hurdle = spot * (1 + prefs["targetCagr"]) ** prefs["horizon"]
    guard = spot * (1 + prefs["benchmark"]["value"]) ** prefs["horizon"]
    mean_prob = (hurdle - mid + bear_weight * (mid - low)) / (high - mid)
    geo_prob = (math.log(guard / mid) + bear_weight * math.log(mid / low)) / math.log(high / mid)
    required = max(0.0, mean_prob, geo_prob)
    return float(required) if required <= 1 - bear_weight else math.inf


def main() -> None:
    config = load_config("AEHR")
    _print_opportunity(config)
    print("Scenario                      Mean hurdle  Guarded price")
    for name, (mean, boundary) in sensitivities(config).items():
        print(f"{name:<30} ${mean:>10.4f}   ${boundary:>10.4f}")


if __name__ == "__main__":
    main()
