"""GOOG independent business shocks and reverse valuations on the December 26 inputs.

Run python -m scripts.analysis.goog_sensitivities. Values in USD per share.
Scenario weights are fixed. Break-even tests change one assumption at a time.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from itertools import permutations, product
from math import prod

from scripts.analysis import goog_cash_flows as cash

QUOTE = 289.20
Paths = tuple[cash.Path, ...]


def search_shift(path: cash.Path, points: float) -> cash.Path:
    """Shift annual Search growth via CPC while holding paid clicks fixed."""
    search = path.search
    cpc = tuple(
        price + points / (1 + volume)
        for price, volume in zip(search.cpc, search.clicks, strict=True)
    )
    return replace(path, search=replace(search, cpc=cpc))


def prior_plan(path: cash.Path) -> cash.Path:
    """Restore non-hosted budgets from 4da3a3742, retaining one Bear delay year."""
    if path.state == "bull":
        other = (165, 155, 150, 150, 150, 150, 150)
    elif path.state == "bear":
        other = (154, 117, 100, 90, 85, 85, 85)
    elif path.buybacks:
        other = (148, 127, 117, 110, 110, 115, 118)
    else:
        other = (154, 143, 136, 132, 130, 130, 130)
    return replace(
        path,
        non_ai_capex=tuple(
            v + cash.TRAFFIC_CAPEX * d
            for v, d in zip(other, path.search.incremental_volume_sales, strict=True)
        ),
    )


def evaluate(
    paths: Paths = cash.PATHS,
    *,
    price: float = 1.0,
    wacc: float = cash.WACC,
    margin: float = cash.PRODUCT_MARGIN,
    cost: float = cash.PRODUCT_COST_RATIO,
    yields: cash.Series = cash.YIELD,
    life: int = cash.SERVER_LIFE,
    non_bear_decay: float | None = None,
) -> dict[str, float]:
    """Re-run funding and the return cap on every path before weighting."""
    fair = direct = bear = 0.0
    for path in paths:
        rows = cash.forecast(
            path,
            price=price,
            wacc=wacc,
            product_margin=margin,
            cost_ratio=cost,
            yield_series=(
                tuple(cash.YIELD[0] * (1 - non_bear_decay) ** i for i in range(len(yields)))
                if non_bear_decay is not None and path.state != "bear"
                else yields
            ),
            server_life=life,
        )
        exit_price = cash.exit_components(path, rows, wacc=wacc)["price"]
        fair += path.weight * exit_price * ((1 + cash.DIVIDEND_YIELD) / (1 + cash.BENCHMARK)) ** 5
        direct += path.weight * cash.direct_operating_dcf(
            path, rows, discount_rate=cash.path_wacc(path.state, wacc)
        )
        if path.state == "bear":
            bear = exit_price
    return dict(fair=fair, direct=direct, bear=bear, nav_loss=0.18 * (1 - bear / QUOTE))


def update_bridge() -> dict[str, dict[str, float]]:
    """Attribute the change over all six orders, including interactions in funding and fade."""
    factors = ("clicks", "cpc", "orders")
    values = {
        flags: evaluate(cash.reforecast(clicks=flags[0], cpc=flags[1], orders=flags[2]))
        for flags in product((0, 1), repeat=3)
    }
    delta = {name: dict(fair=0.0, direct=0.0) for name in factors}
    for order in permutations(range(3)):
        flags = [0, 0, 0]
        for idx in order:
            before = values[tuple(flags)]
            flags[idx] = 1
            after = values[tuple(flags)]
            for key in ("fair", "direct"):
                delta[factors[idx]][key] += (after[key] - before[key]) / 6
    return {
        "prior": values[0, 0, 0],
        **delta,
        "updated": values[1, 1, 1],
        "matched_reverse": evaluate(cash.reforecast(clicks=-1, cpc=-1, orders=-1)),
    }


def search_duration(path: cash.Path, prior: cash.Path, *, sustain: bool) -> cash.Path:
    """Hold Q3 economics or reset the sales level in FY30. Rebuild incremental costs too."""
    if path.state == "bear":
        return path
    old = prior.search

    def curve(updated: cash.Series, original: cash.Series, q3: float) -> cash.Series:
        if sustain:
            return (q3,) * len(original)
        # One catch-down year restores the old cumulative level.
        catch_up = prod(1 + x for x in original[:4]) / prod(1 + x for x in updated[:3]) - 1
        return (*updated[:3], catch_up, *original[4:])

    return cash.with_search(
        prior,
        curve(path.search.clicks, old.clicks, 0.08),
        curve(path.search.cpc, old.cpc, 0.04),
        path.ai_demand,
    )


def cases() -> dict[str, dict[str, float]]:
    paths = cash.PATHS
    persistent = tuple(
        search_duration(p, old_path, sustain=True)
        for p, old_path in zip(paths, cash.PRIOR_PATHS, strict=True)
    )
    old = tuple(map(prior_plan, paths))
    adds, other = cash.delayed_spend(2)
    delayed = replace(cash.EROSION, ai_gw_adds=adds, non_ai_capex=other)
    return {
        "reference": evaluate(),
        "search_reset_fy30": evaluate(
            tuple(
                search_duration(p, old_path, sustain=False)
                for p, old_path in zip(paths, cash.PRIOR_PATHS, strict=True)
            )
        ),
        "search_q3_through_fy33": evaluate(persistent),
        "search_and_slow_decay": evaluate(persistent, non_bear_decay=0.025),
        "normal_search_in_bust": evaluate(
            (*paths[:-1], replace(cash.EROSION, search=cash.NORMAL_SEARCH))
        ),
        "funded_normal_search_in_bust": evaluate(
            (
                *paths[:-1],
                cash.with_search(
                    cash.EROSION,
                    cash.NORMAL_SEARCH.clicks,
                    cash.NORMAL_SEARCH.cpc,
                    cash.EROSION.ai_demand,
                ),
            )
        ),
        "slow_decay_non_bear": evaluate(non_bear_decay=0.025),
        "flat_yield_non_bear": evaluate(non_bear_decay=0.0),
        "search_flat_in_bear": evaluate((*paths[:-1], search_shift(cash.EROSION, 0.04))),
        "search_weaker_in_boom": evaluate(
            tuple(search_shift(p, -0.04) if p.state == "bull" else p for p in paths)
        ),
        "search_minus_2": evaluate(tuple(search_shift(p, -0.02) for p in paths)),
        "search_plus_2": evaluate(tuple(search_shift(p, 0.02) for p in paths)),
        "search_costs": evaluate(
            tuple(
                replace(p, search=replace(p.search, extra_tac=0.01, extra_inference=0.02))
                for p in paths
            )
        ),
        "bull_build_hours": evaluate(
            tuple(
                replace(p, ai_demand=cash.BUILD.ai_demand) if p.state == "bull" else p
                for p in paths
            )
        ),
        "half_systems_after_27": evaluate(
            tuple(
                replace(p, delivered=(p.delivered[0], *(v / 2 for v in p.delivered[1:])))
                for p in paths
            )
        ),
        "cloud_q3": evaluate(tuple(replace(p, cloud_margin_cap=0.362) for p in paths)),
        "cloud_30": evaluate(tuple(replace(p, cloud_margin_cap=0.30) for p in paths)),
        "external_only": evaluate(margin=0.28),
        "paired": evaluate(margin=0.28, cost=0.72),
        "lower_pod_cost": evaluate(margin=0.55, cost=0.45),
        "prior_plan": evaluate(old),
        "prior_plan_and_paired": evaluate(old, margin=0.28, cost=0.72),
        "two_years_and_paired": evaluate((*paths[:-1], delayed), margin=0.28, cost=0.72),
        "fast_decay": evaluate(yields=(4.25, 3.91, 3.60, 3.31, 3.04, 2.80, 2.58)),
        "short_life": evaluate(life=4),
        "long_life": evaluate(life=7),
    }


def solve(fn: Callable[[float], float], lo: float, hi: float) -> float:
    """Bisection for a bracketed, increasing present value."""
    if not fn(lo) <= QUOTE <= fn(hi):
        raise ValueError("Quote outside sensitivity range")
    for _ in range(32):
        mid = (lo + hi) / 2
        if fn(mid) < QUOTE:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def break_even() -> dict[str, float]:
    states = cash.scenarios()
    bull, base, bear = (states[key]["price"] for key in ("bull", "base", "bear"))

    def bull_weight(rate: float) -> float:
        exit_price = QUOTE * ((1 + rate) / (1 + cash.DIVIDEND_YIELD)) ** 5
        return (exit_price - 0.25 * bear - 0.75 * base) / (bull - base)

    return {
        "search_growth_delta": solve(
            lambda x: evaluate(tuple(search_shift(p, x) for p in cash.PATHS))["fair"], 0, 0.10
        ),
        "hosted_price_factor": solve(lambda x: evaluate(price=x)["fair"], 1, 2),
        "wacc": -solve(lambda x: evaluate(wacc=-x)["fair"], -0.10, -0.06),
        "direct_wacc": -solve(lambda x: evaluate(wacc=-x)["direct"], -0.10, -0.06),
        "bull_weight": bull_weight(cash.BENCHMARK),
        "bull_weight_at_12pct": bull_weight(0.12),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {"bridge": update_bridge(), "cases": cases(), "break_even": break_even()}, indent=2
        )
    )
