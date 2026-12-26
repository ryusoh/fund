"""Read-only AEHR stresses. Run with python -m scripts.analysis.burn_in_stress."""

from __future__ import annotations

import math
from copy import deepcopy

from scripts.analysis.burn_in import Row, cash_path, operating_pe, project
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
    for label, rate in (
        ("Gross margin -3 points", None),
        ("Exit required return 10.5%", 0.105),
        ("Exit required return 12.5%", 0.125),
    ):
        variant = values.copy()
        for key in ("bull", "base"):
            d = deepcopy(states[key]["drivers"])
            if rate is None:
                for year in d["burnIn"]["years"]:
                    year["grossMargin"] -= 0.03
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


def main() -> None:
    print("Scenario                      Mean hurdle  BUY boundary")
    for name, (mean, boundary) in sensitivities(load_config("AEHR")).items():
        print(f"{name:<30} ${mean:>10.4f}   ${boundary:>10.4f}")


if __name__ == "__main__":
    main()
