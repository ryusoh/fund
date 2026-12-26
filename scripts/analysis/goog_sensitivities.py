"""GOOG independent business shocks and reverse valuations on the December 26 inputs.

Run python -m scripts.analysis.goog_sensitivities. Values in USD per share.
Scenario weights are fixed. Break-even tests change one assumption at a time.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace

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
    return replace(path, non_ai_capex=other)


def evaluate(
    paths: Paths = cash.PATHS,
    *,
    price: float = 1.0,
    wacc: float = cash.WACC,
    margin: float = cash.PRODUCT_MARGIN,
    cost: float = cash.PRODUCT_COST_RATIO,
    yields: cash.Series = cash.YIELD,
    life: int = cash.SERVER_LIFE,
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
            yield_series=yields,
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


def cases() -> dict[str, dict[str, float]]:
    paths = cash.PATHS
    old = tuple(map(prior_plan, paths))
    adds, other = cash.delayed_spend(2)
    delayed = replace(cash.EROSION, ai_gw_adds=adds, non_ai_capex=other)
    return {
        "reference": evaluate(),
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
                replace(p, ai_demand=cash.BUILD_DEMAND_HOURS) if p.state == "bull" else p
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
    print(json.dumps({"cases": cases(), "break_even": break_even()}, indent=2))
