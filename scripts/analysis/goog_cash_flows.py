"""Reproduce the December 2026 GOOG thesis. USD billions, billion shares and IT GW.

Run with python -m scripts.analysis.goog_cash_flows. The research forecast
is independent of live quotes, holdings and the shared portfolio engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import prod
from typing import TypedDict, Unpack

EPS0 = 11.22931
SHARES = 12.348458
NET_CASH = 174.714 - 129.823 - 29.531 - 8.662 - 2.705 - 3.309 - 10
DEBT = 141.118
RESERVE = 20.0
# Restricted investments, after selling discounts and tax. No cash yield or funding credit.
ANTHROPIC = 1.775 * 157.05 * 0.70 * 0.79
SPACEX = 0.555044 * 155.15 * 0.85 * 0.79
STAKES = ANTHROPIC + SPACEX
WACC = 0.0838
CHIP_HOURS = 921_600 * 8760 / 1e9
RENTAL = (0.37, 0.42, 0.33, 0.20, 0.10, 0, 0)
YIELD = (4.25, 4.10, 4, 3.95, 3.90, 3.85, 3.80)
PAID = (0.86, 0.875, 0.88, 0.88, 0.88, 0.88, 0.88)
SERVICE_MARGIN = (0.46, 0.49, 0.52, 0.54, 0.56, 0.56, 0.56)
LEGACY_DA = (41, 40, 36, 31, 24, 17, 10)
STAGES = {
    # FY34–36, FY37–40 and perpetuity. Each pair is growth and return on new capital.
    "bull": ((0.08, 0.20), (0.055, 0.16), (0.03, 0.14)),
    "base": ((0.074, 0.17), (0.048, 0.14), (0.025, 0.11)),
    "bear": ((0.04, 0.10), (0.03, 0.09), (0.02, 0.08)),
}

Series = tuple[float, ...]


@dataclass(frozen=True)
class Path:
    name: str
    state: str
    weight: float
    capex: Series
    delivered: Series
    allocation: float
    price_factor: float
    # Service demand in dollars at the original yield. None means capacity constrained.
    ai_demand: Series | None
    awards: Series
    other_wc: Series
    issue_price: float


HIGH_CAPEX = (285, 328, 352, 360, 360, 355, 350)
HIGH_AWARDS = (40, 48, 56, 64, 72, 79, 85)
HIGH_WC = (10, 11, 12, 12, 12, 11, 10)
PATHS = (
    Path(
        "Hosted",
        "bull",
        0.15,
        HIGH_CAPEX,
        (1.30, 1.55, 1.80, 2.10, 2.50, 2.65, 2.80),
        0.36,
        1.08,
        None,
        HIGH_AWARDS,
        HIGH_WC,
        325,
    ),
    Path(
        "Systems",
        "bull",
        0.10,
        HIGH_CAPEX,
        (2.90, 3, 3.60, 4.30, 5, 5.25, 5.50),
        0.36,
        1,
        None,
        HIGH_AWARDS,
        HIGH_WC,
        325,
    ),
    Path(
        "Build",
        "base",
        0.30,
        (265, 282, 274, 265, 255, 250, 245),
        (1.2, 1.5, 1.8, 2.2, 2.5, 2.65, 2.8),
        0.28,
        0.95,
        (65.03, 95.77, 120.13, 138.83, 157.31, 174.80, 191),
        (38, 43, 47, 51, 55, 59, 63),
        (9, 9, 8, 7, 7, 7, 7),
        275,
    ),
    Path(
        "Restraint",
        "base",
        0.20,
        (255, 210, 175, 165, 170, 180, 185),
        (1, 1.25, 1.5, 1.8, 2.1875, 2.3, 2.4),
        0.24,
        0.95,
        (63.06, 86.12, 95.85, 100.29, 100.29, 107.17, 115),
        (38, 42, 45, 48, 51, 54, 57),
        (9, 8, 7, 7, 7, 7, 7),
        275,
    ),
    Path(
        "Erosion",
        "bear",
        0.25,
        (240, 190, 155, 135, 125, 120, 115),
        (0.8, 0.95, 1, 1.1, 1.2, 1.25, 1.3),
        0.18,
        0.80,
        (48, 51, 54, 56, 58, 59, 60),
        (36, 37, 38, 39, 40, 41, 42),
        (8, 7, 6, 5, 5, 5, 5),
        200,
    ),
)


def depreciation(spend: Series) -> float:
    """Prior vintages only. Half charges at both ends of each useful life."""
    return sum(
        amount * fraction / life * (0.5 if age in (1, life + 1) else 1)
        for age, amount in enumerate(reversed(spend), 1)
        for fraction, life in ((0.65, 6), (0.35, 20))
        if age <= life + 1
    )


def capacity(path: Path, year: int) -> float:
    """Midyear commissions, six years in service and temporary rentals."""
    cohorts = (1.05, 1.82, *(c * path.allocation / 48 for c in path.capex))
    return RENTAL[year] + sum(
        gw * (0.5 if year - birth in (0, 6) else 1)
        for birth, gw in enumerate(cohorts, -1)
        if 0 <= year - birth <= 6
    )


def non_compute(state: str, i: int) -> Series:
    """Search, video, network, subscriptions/devices, Bets and other Cloud revenue."""
    if state == "bull":
        return (
            258.52 * prod(1.105 - 0.005 * j for j in range(i + 1)),
            46.145 * prod((1.14, 1.13, 1.12, 1.115, 1.11, 1.10, 1.09)[: i + 1]),
            29.229,
            57.585 * prod((1.15, 1.145, 1.14, 1.13, 1.12, 1.11, 1.10)[: i + 1]),
            1.565 * 1.15 ** (i + 1),
            70 * prod((1.22, 1.20, 1.18, 1.17, 1.15, 1.13, 1.11)[: i + 1]),
        )
    if state == "base":
        return (
            (280.303, 301.920, 323.048, 343.349, 362.473, 380.075, 397)[i],
            (50.598, 55.223, 59.988, 64.859, 69.795, 74.751, 79.7)[i],
            (28.614, 28.080, 27.624, 27.240, 26.925, 26.675, 26.5)[i],
            (63.628, 69.920, 76.409, 83.039, 89.740, 96.438, 103)[i],
            1.565 * 1.12 ** (i + 1),
            (82, 95, 109, 122, 135, 147, 158)[i],
        )
    return tuple(
        start * (1 + rate) ** (i + 1)
        for start, rate in zip(
            (258.52, 46.145, 29.229, 57.585, 1.565, 70),
            (-0.04, 0.03, -0.06, 0.04, 0.08, 0.08),
            strict=True,
        )
    )


def operating(
    path: Path, i: int, *, price: float = 1, hours: float = 0, product_margin: float = 0.28
) -> dict[str, float]:
    """FY27 is index zero. Price and hours are shocks to the same installed fleet."""
    search, video, network, consumer, bets, other = non_compute(path.state, i)
    potential = capacity(path, i) * CHIP_HOURS
    rate = YIELD[i] * path.price_factor
    demand = path.ai_demand[i] / rate if path.ai_demand else potential * PAID[i]
    billed = min(potential, max(0.0, min(potential * PAID[i], demand) + potential * hours))
    ai = billed * rate * price
    # Only 20% of normal revenue varies with volume. Price changes flow through.
    normal = potential * PAID[i] * rate
    services = (other + normal) * SERVICE_MARGIN[i] + ai - normal + 0.20 * (normal - billed * rate)
    systems = path.delivered[i] * (28 - i)
    forward = min(i + 1, 6)
    inventory_cost = path.delivered[forward] * (28 - forward) * (1 - product_margin)
    product_wc = (45 * systems + (90 - 45) * inventory_cost) / 365
    ads = search + video + network + consumer
    margin = {"bull": min(0.48, 0.46 + 0.005 * i), "base": 0.46, "bear": 0.44}[path.state]
    corporate = 24.76 * 1.09 ** (i + 1)
    bets_loss = 8 * 1.04 ** (i + 1)
    systems_profit = systems * (product_margin - 0.08)
    da = LEGACY_DA[i] + depreciation((200, *path.capex[:i]))
    ebit = ads * margin + services + systems_profit - (corporate + bets_loss) - da
    return dict(
        search=search,
        video=video,
        network=network,
        consumer=consumer,
        bets=bets,
        other=other,
        ai=ai,
        systems=systems,
        paid=billed / potential,
        yield_per_hour=rate * price,
        sales=ads + bets + other + ai + systems,
        da=da,
        ebit=ebit,
        product_wc=product_wc,
        google_services_profit=ads * margin,
        cloud_services_profit=services,
        systems_profit=systems_profit,
        corporate=corporate,
        bets_loss=bets_loss,
    )


def checkpoints(row: dict[str, float]) -> dict[str, bool]:
    """Apply to FY27 results with separately reported billing and delivery data."""
    return {
        "hosted": row["paid"] >= 0.85 and row["yield_per_hour"] >= 4.50,
        "systems": row["systems"] >= 75,
        "sales": row["other"] + row["ai"] + row["systems"] >= 200 and row["capex"] >= 275,
    }


def forecast(path: Path, **shocks: float) -> list[dict[str, float]]:
    """Annual funding after cash replacement of expensed awards and common dividends."""
    cash, shares, wc, authority = NET_CASH, SHARES, 6.05, 69.5
    rows = []
    for i, capex in enumerate(path.capex):
        row = operating(path, i, **shocks)
        change = path.other_wc[i] + row["product_wc"] - wc
        wc = row["product_wc"]
        investment = capex - row["da"] + change
        income = 0.80 * (row["ebit"] + 0.032 * (cash + DEBT) - 0.046 * DEBT)
        fcf = income - investment + path.awards[i]
        dividend = 0.88 * (1 if path.state == "bear" else 1.04 ** (i + 1))
        available = fcf - path.awards[i] - shares * dividend
        cash += available
        issue = max(0.0, 35 - DEBT - cash)
        buyback = 0.0
        if path.name == "Restraint" and i >= 3:
            buyback = max(0.0, min(0.5 * available, cash - RESERVE, authority))
        authority -= buyback
        cash += issue - buyback
        shares += issue / path.issue_price - buyback / 250
        row.update(
            wc=change,
            invested=investment,
            nopat=0.80 * row["ebit"],
            income=income,
            capex=capex,
            fcf=fcf,
            available=available,
            issue=issue,
            buyback=buyback,
            cash=cash,
            shares=shares,
            eps=income / shares,
            dividend=dividend,
        )
        rows.append(row)
    return rows


def exit_components(
    path: Path,
    rows: list[dict[str, float]],
    *,
    terminal_rate: float = WACC,
    stakes: float = STAKES,
    bear_recovery: float = 0.5,
    prior_returns: bool = False,
) -> dict[str, float]:
    """FY31 ex-dividend proceeds. Change the perpetuity denominator in isolation."""
    closing = rows[4]
    shares = closing["shares"]
    explicit = sum(
        (r["nopat"] - r["invested"]) / (1 + WACC) ** t for t, r in enumerate(rows[5:], 1)
    )
    profit = rows[-1]["nopat"]
    earned = (profit - 168.59 * 0.80) / sum(r["invested"] for r in rows)
    # Fund expansion only where the full cycle earned the capital charge.
    # Otherwise hold nominal NOPAT flat and replace depreciating plant.
    for t in range(3, 10):
        growth, hurdle = STAGES[path.state][0 if t <= 5 else 1]
        fraction = growth / hurdle if earned > WACC or prior_returns else 0.0
        rate = hurdle if prior_returns else min(hurdle, max(0.0, earned))
        profit *= 1 + fraction * rate
        explicit += profit * (1 - fraction) / (1 + WACC) ** t
    growth, roi = STAGES[path.state][2]
    if not prior_returns:
        if earned <= WACC:
            growth = 0.0
        else:
            roi = min(roi, earned)
    if terminal_rate <= growth:
        raise ValueError("Terminal discount rate must exceed growth")
    residual = (
        profit * (1 + growth) * (1 - growth / roi) / (terminal_rate - growth) / (1 + WACC) ** 9
    )
    liquidity = closing["cash"] - RESERVE
    if path.state == "bear":
        stakes *= bear_recovery
    return dict(
        earned=earned,
        explicit=explicit / shares,
        residual=residual / shares,
        liquidity=liquidity / shares,
        stakes=stakes / shares,
        price=(explicit + residual + liquidity + stakes) / shares,
    )


class Sensitivities(TypedDict, total=False):
    terminal_rate: float
    stakes: float
    bear_recovery: float
    prior_returns: bool


def scenarios(**options: Unpack[Sensitivities]) -> dict[str, dict[str, float]]:
    """Preserve the probability-weighted path prices when grouping for the dashboard."""
    result = {}
    for state in STAGES:
        paths = [p for p in PATHS if p.state == state]
        weight = sum(p.weight for p in paths)
        totals: dict[str, float] = {}
        for path in paths:
            rows = forecast(path)
            components = exit_components(path, rows, **options)
            for key, value in {**rows[4], **components, "eps28": rows[1]["eps"]}.items():
                totals[key] = totals.get(key, 0.0) + value * path.weight / weight
        # Use conditional dollar totals and closing shares for the FY31 driver bridge.
        eps = totals["income"] / totals["shares"]
        totals.update(
            prob=weight,
            eps=eps,
            nearTermCagr=(totals["eps28"] / EPS0) ** 0.5 - 1,
            epsCagr=(eps / totals["eps28"]) ** (1 / 3) - 1,
            exitPe=totals["price"] / eps,
        )
        result[state] = totals
    return result


if __name__ == "__main__":
    import json

    print(json.dumps(scenarios(), indent=2))
