"""GOOG independent business shocks and reverse valuations on the December 26 inputs.

Run python -m scripts.analysis.goog_sensitivities. Values in USD per share.
The joint replay and dependence grid retain the original single cut date.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from itertools import permutations, product
from math import prod

from scripts.analysis import goog_capital as capital
from scripts.analysis import goog_cash_flows as cash
from scripts.analysis import goog_sotp as sotp
from scripts.analysis import kelly_math

QUOTE = 289.20
PORTFOLIO_WEIGHT = 0.181  # December 26 belief gap, rounded to 18.1%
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
    terminal_wacc: float | None = None,
    margin: float = cash.PRODUCT_MARGIN,
    cost: float = cash.PRODUCT_COST_RATIO,
    yields: cash.Series | None = None,
    life: int = cash.SERVER_LIFE,
    policy: cash.Continuation = cash.POLICY,
    non_bear_decay: float | None = None,
) -> dict[str, float]:
    """Re-run funding and the return cap on every path before weighting."""
    fair = direct = 0.0
    downside = []
    for path in paths:
        if not path.weight:
            continue
        terminal = None if terminal_wacc is None else cash.path_wacc(path.state, terminal_wacc)
        rows = cash.forecast(
            path,
            price=price,
            wacc=wacc,
            terminal_rate=terminal,
            product_margin=margin,
            cost_ratio=cost,
            yield_series=(
                tuple(cash.YIELD[0] * (1 - non_bear_decay) ** i for i in range(len(cash.YIELD)))
                if non_bear_decay is not None and path.state != "bear"
                else yields
            ),
            server_life=life,
            policy=policy,
        )
        exit_price = cash.exit_components(
            path, rows, wacc=wacc, policy=policy, terminal_rate=terminal
        )["price"]
        fair += path.weight * exit_price * ((1 + cash.DIVIDEND_YIELD) / (1 + cash.BENCHMARK)) ** 5
        direct += path.weight * cash.direct_operating_dcf(
            path,
            rows,
            discount_rate=cash.path_wacc(path.state, wacc),
            policy=policy,
            terminal_rate=terminal,
        )
        if path.state == "bear":
            downside.append(exit_price)
    # Preserve the worst funded downside for the loss test, regardless of path order.
    result = dict(fair=fair, direct=direct)
    if downside:
        bear = min(downside)
        result.update(bear=bear, nav_loss=PORTFOLIO_WEIGHT * (1 - bear / QUOTE))
    return result


def dependence_grid() -> dict[str, dict[str, float]]:
    """Reprice bust frequency separately from Search impairment conditional on bust."""
    return {
        f"bust_{bust}_erosion_{loss}": evaluate(
            cash.scenario_paths(bust=bust / 100, erosion_given_bust=loss / 100)
        )
        for bust in (15, 25, 35)
        for loss in (0, 25, 50, 75, 100)
    }


def cycle_bridge() -> dict[str, dict[str, float]]:
    """Separate Search, cumulative probability and the funding effect of a later cut."""
    return {
        "previous": evaluate(cash.cycle_paths(early=0.25, bust=0.25, erosion_given_bust=0.50)),
        "search_only": evaluate(cash.cycle_paths(early=0.25, bust=0.25)),
        "all_early": evaluate(cash.cycle_paths(early=cash.cycles.CUT_BY_FY29)),
        "current": evaluate(cash.CYCLE_PATHS),
        "no_late": evaluate(cash.cycle_paths(bust=cash.cycles.CUT_FY28)),
        "policy_bust": evaluate(cash.cycle_paths(bust=0.25)),
        "equal_search": evaluate(cash.cycle_paths(erosion_given_bust=0.50)),
        "adverse": evaluate(cash.cycle_paths(bust=0.35, erosion_given_bust=0.50)),
    }


def monetization_bridge() -> dict[str, dict[str, float]]:
    """Isolate auction changes, hourly prices and repricing risk at fixed cycle weights."""

    def competition(share: float) -> Paths:
        # Fraction of the whole non-Bear fleet forced down to modeled buyer cost.
        return tuple(
            (
                replace(
                    p,
                    hosted_prices=tuple(
                        (1 - share) * rate + share * cash.ownership_cost(i) / p.price_factor
                        for i, rate in enumerate(p.hosted_prices)
                    ),
                )
                if p.state != "bear"
                else p
            )
            for p in cash.PATHS
        )

    return {
        "half_premium": evaluate(competition(0.5)),
        "ownership_parity": evaluate(competition(1)),
        "prior": evaluate(cash.CYCLE_PATHS),
        "search_only": evaluate(cash.monetized_paths(cloud=False)),
        "cloud_only": evaluate(cash.monetized_paths(search=False)),
        "current": evaluate(),
        "no_reset": evaluate(cash.monetized_paths(reset_share=0)),
        "half_reset": evaluate(cash.monetized_paths(reset_share=0.5)),
        "deep_discount": evaluate(cash.monetized_paths(reset_share=0.5, discount=0.30)),
        "pooled_quotes": evaluate(cash.monetized_paths(discount=0.0634)),
        "all_flat": evaluate(non_bear_decay=0),
        "nine_percent": evaluate(non_bear_decay=0.09),
    }


def path_risk(cash_rate: float = 0.04) -> dict[str, float]:
    """December 24 diagnostic before grouping paths into three dashboard scenarios."""
    returns = []
    for path in cash.PATHS:
        price = cash.exit_components(path, cash.forecast(path))["price"]
        annual = (price / QUOTE) ** 0.2 * (1 + cash.DIVIDEND_YIELD) - 1
        returns.append((path.weight, annual))
    residual = kelly_math.compute_residual_volatility(0.3422, returns)
    kelly = kelly_math.solve_gh7_kelly(returns, residual, cash_rate)
    if kelly is None:
        raise ValueError("Invalid path risk inputs")
    return dict(geometric=prod((1 + r) ** w for w, r in returns) - 1, scaled=0.35 * kelly)


def update_bridge(policy: cash.Continuation = cash.PREVIOUS) -> dict[str, dict[str, float]]:
    """Attribute the change over all six orders, including interactions in funding and fade."""
    factors = ("clicks", "cpc", "orders")
    values = {
        flags: evaluate(
            cash.reforecast(clicks=flags[0], cpc=flags[1], orders=flags[2]), policy=policy
        )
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
        "matched_reverse": evaluate(cash.reforecast(clicks=-1, cpc=-1, orders=-1), policy=policy),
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
        replace(prior, weight=path.weight, hosted_prices=path.hosted_prices),
        curve(path.search.clicks, old.clicks, 0.08),
        curve(path.search.cpc, old.cpc, 0.04),
        path.ai_demand,
    )


def cases() -> dict[str, dict[str, float]]:
    paths = cash.PATHS
    non_bust = tuple(p for p in paths if p.state != "bear")
    joints = cash.cycle_paths(erosion_given_bust=1.0)
    weak = tuple(p for p in joints if p.state == "bear" and p.weight)
    # Only non-bust paths have a traffic revision in the original forecast.
    prior = {p.name: p for p in cash.PRIOR_PATHS}

    def duration(sustain: bool) -> Paths:
        return tuple(search_duration(p, prior.get(p.name, p), sustain=sustain) for p in paths)

    persistent = duration(True)
    old = tuple(map(prior_plan, paths))
    build_orders = tuple(
        replace(p, ai_demand=cash.BUILD.ai_demand) if p.state == "bull" else p for p in paths
    )
    return {
        "reference": evaluate(),
        "joint_bust": evaluate(cash.JOINT_PATHS),
        "search_reset_fy30": evaluate(duration(False)),
        "search_q3_through_fy33": evaluate(persistent),
        "search_and_slow_decay": evaluate(persistent, non_bear_decay=0.025),
        "normal_search_in_bust": evaluate(
            (*non_bust, *(replace(p, search=cash.NORMAL_SEARCH) for p in weak))
        ),
        "funded_normal_search_in_bust": evaluate(
            (
                *non_bust,
                *(
                    cash.with_search(
                        joint,
                        cash.NORMAL_SEARCH.clicks,
                        cash.NORMAL_SEARCH.cpc,
                        joint.ai_demand,
                    )
                    for joint in weak
                ),
            )
        ),
        "slow_decay_non_bear": evaluate(non_bear_decay=0.025),
        "flat_yield_non_bear": evaluate(non_bear_decay=0.0),
        "search_flat_in_bear": evaluate((*non_bust, *(search_shift(p, 0.04) for p in weak))),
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
        "bull_build_hours": evaluate(cash.monetized_paths(build_orders, search=False)),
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
        "two_years_and_paired": evaluate(
            cash.monetized_paths(cash.scenario_paths(delay=2)), margin=0.28, cost=0.72
        ),
        "fast_decay": evaluate(yields=(4.25, 3.91, 3.60, 3.31, 3.04, 2.80, 2.58)),
        "short_life": evaluate(life=4),
        "long_life": evaluate(life=7),
    }


def solve(fn: Callable[[float], float], lo: float, hi: float, target: float = QUOTE) -> float:
    """Bisection for a bracketed, increasing present value."""
    if not fn(lo) <= target <= fn(hi):
        raise ValueError("Target outside sensitivity range")
    for _ in range(32):
        mid = (lo + hi) / 2
        if fn(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def duration_cases() -> dict[str, dict[str, float]]:
    """Reprice buybacks and cash flows for each change, holding the Bear policy fixed."""
    policies = {
        "prior": cash.PREVIOUS,
        "return_caps": replace(cash.PREVIOUS, old_returns=False),
        "lagged": replace(cash.POLICY, renewal_years=0),
        "half_cycle": replace(cash.POLICY, renewal_years=3),
        "one_cycle": cash.ONE_CYCLE,
        "bull_nine": replace(cash.POLICY, bull_years=9),
        "underwritten": cash.POLICY,
        "bull_eighteen": replace(cash.POLICY, bull_years=18),
        "two_cycles": replace(cash.POLICY, renewal_years=12),
        "lower_growth": replace(cash.POLICY, growth_delta=-0.02),
        "higher_growth": replace(cash.POLICY, growth_delta=0.02),
        "old_returns": replace(cash.POLICY, old_returns=True),
    }
    results = {}
    for name, policy in policies.items():
        states = cash.scenarios(policy=policy)
        results[name] = {
            **evaluate(policy=policy),
            **{k + "_pe": v["exitPe"] for k, v in states.items()},
        }
    return results


def reverse_exit(state: str, multiple: float) -> dict[str, float]:
    """Solve one lever at a time. Targets are whole-equity P/Es, including non-core assets."""

    def pe(policy: cash.Continuation) -> float:
        return cash.scenarios(policy=policy)[state]["exitPe"]

    def by_year(years: int) -> float:
        return pe(replace(cash.POLICY, renewal_years=years))

    # Duration is discrete. Return both adjacent model outputs at the crossing.
    lo, hi = 0, 60
    if not by_year(lo) < multiple <= by_year(hi):
        raise ValueError("Target outside duration range")
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if by_year(mid) < multiple:
            lo = mid
        else:
            hi = mid
    delta = solve(lambda x: pe(replace(cash.POLICY, growth_delta=x)), -0.03, 0.10, multiple)
    growth, roi = cash.FADE[state][0]
    rate = -solve(lambda x: cash.scenarios(wacc=-x)[state]["exitPe"], -0.11, -0.06, multiple)
    return dict(
        target_pe=multiple,
        years=hi,
        previous_pe=by_year(lo),
        reached_pe=by_year(hi),
        growth_target=growth + delta,
        retention=(growth + delta) / roi,
        wacc=rate,
    )


def target_pair() -> dict[str, dict[str, float]]:
    """Reprice each state's buybacks at the funded growth targets before aggregating."""
    result = {}
    proceeds = 0.0
    for state, target in (("bull", 25.0), ("base", 22.0)):
        answer = reverse_exit(state, target)
        policy = replace(cash.POLICY, growth_delta=answer["growth_target"] - cash.FADE[state][0][0])
        row = cash.scenarios(policy=policy)[state]
        result[state] = dict(answer, eps=row["eps"], price=row["price"])
        proceeds += row["prob"] * row["price"]
    bear = cash.scenarios()["bear"]
    wealth = (proceeds + bear["prob"] * bear["price"]) * (1 + cash.DIVIDEND_YIELD) ** 5
    result["combined"] = dict(
        fair=wealth / (1 + cash.BENCHMARK) ** 5, cagr=(wealth / QUOTE) ** 0.2 - 1
    )
    return result


def franchise_only() -> dict[str, float]:
    """Limit the second Bull cycle to Services net of shared costs.

    Attribute the difference between the two group tails by FY33 NOPAT.
    Bull has no equity financing. Preserve the existing ownership and FY31 assets.
    """
    result = evaluate(policy=cash.ONE_CYCLE)
    for path in cash.PATHS:
        if path.state != "bull":
            continue
        rows = cash.forecast(path)
        parts = sotp.split_year(rows[-1])
        cloud = parts["Cloud services"]["nopat"] + parts["TPU systems"]["nopat"]
        share = 1 - cloud / rows[-1]["core_nopat"]
        before = cash.exit_components(path, rows, policy=cash.ONE_CYCLE)["price"]
        after = cash.exit_components(path, rows)["price"]
        delta = (after - before) * share * path.weight
        result["fair"] += delta * ((1 + cash.DIVIDEND_YIELD) / (1 + cash.BENCHMARK)) ** 5
        result["direct"] += delta / (1 + cash.WACC) ** 5
        result[path.name] = share
    return result


def cost_of_capital() -> dict[str, dict[str, float]]:
    """Separate operating risk, renewal duration and perpetual funding costs."""
    results = {}
    for key, rate in capital.rate_cases().items():
        states = cash.scenarios(wacc=rate)
        results[key] = dict(
            wacc=rate,
            **evaluate(wacc=rate),
            bull_pe=states["bull"]["exitPe"],
            base_pe=states["base"]["exitPe"],
            one_cycle=evaluate(wacc=rate, policy=cash.ONE_CYCLE)["fair"],
        )
    mature = capital.through_cycle(capital.LONG_BETA)
    results["mature_perpetuity"] = dict(terminal_wacc=mature, **evaluate(terminal_wacc=mature))
    return results


def target_price_erosion(target: float = 389.20) -> dict[str, float]:
    """Solve the uniform hosted decline outside Bear for a one-year Class C target."""
    prior = {p.name: p for p in cash.PRIOR_PATHS}
    sustained = tuple(search_duration(p, prior.get(p.name, p), sustain=True) for p in cash.PATHS)
    present = target * (1 + cash.DIVIDEND_YIELD) / (1 + cash.BENCHMARK)

    def erosion(paths: Paths) -> float:
        return -solve(lambda x: evaluate(paths, non_bear_decay=-x)["fair"], -0.12, 0.02, present)

    return {"calibrated_search": erosion(cash.PATHS), "sustained_q3": erosion(sustained)}


def break_even() -> dict[str, float]:
    states = cash.scenarios()
    bull, base, bear = (states[key]["price"] for key in ("bull", "base", "bear"))

    def bull_weight(rate: float) -> float:
        exit_price = QUOTE * ((1 + rate) / (1 + cash.DIVIDEND_YIELD)) ** 5
        downside = states["bear"]["prob"]
        return (exit_price - downside * bear - (1 - downside) * base) / (bull - base)

    return {
        "search_growth_delta": solve(
            lambda x: evaluate(tuple(search_shift(p, x) for p in cash.PATHS))["fair"], -0.04, 0.10
        ),
        "hosted_price_factor": solve(lambda x: evaluate(price=x)["fair"], 0.70, 2),
        "non_bear_decay": -solve(lambda x: evaluate(non_bear_decay=-x)["fair"], -0.12, 0.02),
        "direct_decay": -solve(lambda x: evaluate(non_bear_decay=-x)["direct"], -0.12, 0.02),
        "wacc": -solve(lambda x: evaluate(wacc=-x)["fair"], -0.11, -0.06),
        "direct_wacc": -solve(lambda x: evaluate(wacc=-x)["direct"], -0.10, -0.06),
        "bull_weight": bull_weight(cash.BENCHMARK),
        "bull_weight_at_12pct": bull_weight(0.12),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "bridge": update_bridge(),
                "cases": cases(),
                "dependence": dependence_grid(),
                "cycles": cycle_bridge(),
                "monetization": monetization_bridge(),
                "path_risk": path_risk(),
                "break_even": break_even(),
                "target_price_erosion": target_price_erosion(),
                "duration": duration_cases(),
                "capital": cost_of_capital(),
                "franchise_only": franchise_only(),
                "targets": target_pair(),
            },
            indent=2,
        )
    )
