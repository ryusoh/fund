"""Reproduce the December 2026 GOOG thesis. USD billions, billion shares and IT GW.

Run with python -m scripts.analysis.goog_cash_flows. The research forecast
is independent of live quotes, holdings and the shared portfolio engine.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite, prod
from typing import TypedDict, Unpack

EPS0 = 11.22931
SHARES = 12.348458
# Q3 2026 10-Q 9M OCF ($127.149B) included +$11.283B of non-equity deferred taxes
# (+$6.458B) and Other (+$4.825B) non-cash addbacks omitted from the simplified
# FY26 OCF formula, lowering Q4 FCF burn from $29.531B to $18.248B.
Q4_NON_CASH_ADDBACKS = 33.077 - 0.21 * 126.755 + 4.825
Q4_BURN = 29.531 - Q4_NON_CASH_ADDBACKS
NET_CASH = 174.714 - 129.823 - Q4_BURN - 8.662 - 2.705 - 3.309 - 10.0
DEBT = 141.118
BRIDGE_DEBT_RATE = 0.050
MAX_NET_DEBT_EBITDA = 1.0
RESERVE = 20.0
WAYMO_CASH = 8.0
BETS_SHARE = 0.01  # SOTP share of D&A, capital spending and non-product WC
MIN_CASH = 35.0
BENCHMARK = 0.065
WACC = 0.0838
DIVIDEND_YIELD = 0.003

# Restricted equity stakes after block discounts and 21% tax on gains above basis.
# Q3 2026 10-Q Note 3 reports $48.595B measurement-alternative cost (primarily one
# private company) plus Google's $10.0B November Anthropic placement ($50B attributed
# conservatively to Anthropic; $0 basis assumed for SpaceX).
ANTHROPIC_BASIS = 50.0
ANTHROPIC_DISCOUNTED = 1.775 * 157.05 * 0.70
ANTHROPIC = ANTHROPIC_DISCOUNTED - 0.21 * max(0.0, ANTHROPIC_DISCOUNTED - ANTHROPIC_BASIS)
SPACEX = 0.555044 * 155.15 * 0.85 * 0.79
STAKES = ANTHROPIC + SPACEX

CHIP_HOURS = 921_600 * 8760 / 1e9
RENTAL = (0.37, 0.42, 0.33, 0.20, 0.10, 0.0, 0.0)
YIELD = (4.25, 4.10, 4.00, 3.95, 3.90, 3.85, 3.80)
# Cap sustained paid fleet utilization at 85% across 8,760 annual hours.
PAID = (0.85, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85)
SERVICE_MARGIN = (0.46, 0.49, 0.52, 0.54, 0.56, 0.56, 0.56)
# Note 7 YE25 Net PP&E is $246.60B ($157.33B gross land, offices and buildings).
# FY26 ($32B) plus FY27-33 legacy D&A ($147B) totals $179B, leaving $67.6B NBV in 2033.
LEGACY_DA = (34.5, 31.0, 26.5, 21.5, 16.0, 10.5, 7.0)

# Hosted IT installed cost/GW consistent with external TPU pod COGS (72% of $28->22B)
# plus 15% host/storage/WAN racks (per Anthropic Ex 10.11) and $14B/GW 20-year shell.
SHELL_COST = 14.0
HOST_STORAGE_FACTOR = 1.15
PRODUCT_COST_RATIO = 0.72

# Smooth annual linear fade from FY34 (start_g, start_roi) to FY41 terminal (end_g, end_roi).
FADE = {
    "bull": ((0.080, 0.25), (0.030, 0.14)),
    "base": ((0.055, 0.14), (0.025, 0.11)),
    "bear": ((0.030, 0.10), (0.020, 0.08)),
}

Series = tuple[float, ...]


def server_cost_per_gw(year_index: int) -> float:
    """In-house server and networking cost/GW for vintage year_index (0 = FY27)."""
    return PRODUCT_COST_RATIO * HOST_STORAGE_FACTOR * (28 - year_index)


def greenfield_cost_per_gw(year_index: int) -> float:
    """Full greenfield hosted IT cost/GW including 20-year building and power shell."""
    return server_cost_per_gw(year_index) + SHELL_COST


def waymo_value_fy26(recovery: float = 1.0) -> float:
    """Attributable FY35 Waymo equity less FY29 parent funding, discounted at 12%."""
    proceeds = 0.75 * (0.55 * 137.28 + 0.20 * 520.0)
    calls = 0.25 * 2.0 + 0.55 * 8.0 + 0.20 * 12.0
    return recovery * proceeds / 1.12**9 - calls / 1.12**3


def waymo_value_fy31() -> float:
    """FY31 attributable Waymo value (FY27-31 funding already absorbed in consolidated Bets)."""
    proceeds = 0.75 * (0.55 * 137.28 + 0.20 * 520.0)
    return proceeds / 1.12**4


@dataclass(frozen=True)
class Path:
    name: str
    state: str
    weight: float
    ai_capex: Series
    non_ai_capex: Series
    delivered: Series
    price_factor: float
    # Billions of chip-hours. None means capacity constrained.
    ai_demand: Series | None
    awards: Series
    other_wc: Series
    guarantee_calls: Series = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    @property
    def capex(self) -> Series:
        return tuple(a + b for a, b in zip(self.ai_capex, self.non_ai_capex, strict=True))


HIGH_AI_CAPEX = (110.0, 95.0, 92.0, 90.0, 88.0, 88.0, 88.0)
HIGH_NON_AI_CAPEX = (165.0, 155.0, 150.0, 150.0, 150.0, 150.0, 150.0)
HIGH_AWARDS = (36.0, 40.0, 44.0, 48.0, 52.0, 56.0, 60.0)
HIGH_WC = (10.0, 11.0, 12.0, 12.0, 12.0, 11.0, 10.0)


def demand_hours(sales: Series, original_factor: float) -> Series:
    """Freeze the original demand forecast in physical units before repricing."""
    return tuple(s / (y * original_factor) for s, y in zip(sales, YIELD, strict=True))


BUILD_AI = (76.0, 62.0, 54.0, 48.0, 45.0, 45.0, 45.0)
BUILD_NON_AI = (154.0, 143.0, 136.0, 132.0, 130.0, 130.0, 130.0)
EROSION_AI = (48.0, 28.0, 20.0, 16.0, 15.0, 15.0, 15.0)
EROSION_NON_AI = (142.0, 117.0, 100.0, 90.0, 85.0, 85.0, 85.0)


def delayed_spend(years: int) -> tuple[Series, Series]:
    """Keep Build outlays for the committed years, then revert to Erosion."""
    if not 0 <= years <= len(BUILD_AI):
        raise ValueError("Spending delay outside the explicit forecast")
    return (
        BUILD_AI[:years] + EROSION_AI[years:],
        BUILD_NON_AI[:years] + EROSION_NON_AI[years:],
    )


PATHS = (
    Path(
        "Hosted",
        "bull",
        0.15,
        HIGH_AI_CAPEX,
        HIGH_NON_AI_CAPEX,
        (1.30, 1.55, 1.80, 2.10, 2.50, 2.65, 2.80),
        1.08,
        None,
        HIGH_AWARDS,
        HIGH_WC,
    ),
    Path(
        "Systems",
        "bull",
        0.10,
        HIGH_AI_CAPEX,
        HIGH_NON_AI_CAPEX,
        (2.90, 3.00, 3.60, 4.30, 5.00, 5.25, 5.50),
        1.00,
        None,
        HIGH_AWARDS,
        HIGH_WC,
    ),
    Path(
        "Build",
        "base",
        0.30,
        BUILD_AI,
        BUILD_NON_AI,
        (1.20, 1.50, 1.80, 2.20, 2.50, 2.65, 2.80),
        0.95,
        demand_hours((65.03, 95.77, 120.13, 138.83, 157.31, 174.80, 191.0), 0.95),
        (35.0, 38.0, 41.0, 44.0, 47.0, 50.0, 53.0),
        (9.0, 9.0, 8.0, 7.0, 7.0, 7.0, 7.0),
    ),
    Path(
        "Restraint",
        "base",
        0.20,
        (62.0, 38.0, 28.0, 25.0, 28.0, 30.0, 32.0),
        (148.0, 127.0, 117.0, 110.0, 110.0, 115.0, 118.0),
        (1.00, 1.25, 1.50, 1.80, 2.1875, 2.30, 2.40),
        0.95,
        demand_hours((63.06, 86.12, 95.85, 100.29, 100.29, 107.17, 115.0), 0.95),
        (35.0, 37.0, 39.0, 41.0, 43.0, 45.0, 47.0),
        (9.0, 8.0, 7.0, 7.0, 7.0, 7.0, 7.0),
    ),
    Path(
        "Erosion",
        "bear",
        0.25,
        *delayed_spend(2),
        (0.80, 0.95, 1.00, 1.10, 1.20, 1.25, 1.30),
        0.80,
        demand_hours((48.0, 51.0, 54.0, 56.0, 58.0, 59.0, 60.0), 0.80),
        (33.0, 34.0, 35.0, 36.0, 37.0, 38.0, 39.0),
        (8.0, 7.0, 6.0, 5.0, 5.0, 5.0, 5.0),
        # Correlated contingent backstop calls (Note 10 / Anthropic Ex 10.11) in AI bust.
        guarantee_calls=(0.0, 7.5, 7.5, 0.0, 0.0, 0.0, 0.0),
    ),
)


@dataclass(frozen=True)
class Vintage:
    gw: float
    servers: float
    buildings: float


def depreciation(spend: tuple[Vintage, ...]) -> float:
    """Prior vintages only. Half charges at both ends of each useful life."""
    return sum(
        amount / life * (0.5 if age in (1, life + 1) else 1)
        for age, asset in enumerate(reversed(spend), 1)
        for amount, life in ((asset.servers, 6), (asset.buildings, 20))
        if age <= life + 1
    )


def vintages(path: Path) -> tuple[Vintage, ...]:
    """FY26–33 spend commissions the following year. FY26 retains the 65/35 mix."""
    assets = [Vintage(1.82, 130.0, 70.0)]
    cohorts = [1.05, assets[0].gw]
    for i, (budget, other) in enumerate(zip(path.ai_capex, path.non_ai_capex, strict=True)):
        server = server_cost_per_gw(i)
        retiring = cohorts[i - 4] if i >= 4 else 0.0
        replacement = min(budget, retiring * server)
        greenfield = (budget - replacement) / greenfield_cost_per_gw(i)
        gw = replacement / server + greenfield
        assets.append(
            Vintage(gw, gw * server + 0.65 * other, greenfield * SHELL_COST + 0.35 * other)
        )
        cohorts.append(gw)
    return tuple(assets)


def capacity(assets: tuple[Vintage, ...], year: int) -> float:
    """Midyear commissions, six-year server lives with shell reuse and temporary rentals."""
    cohorts = (1.05, *(asset.gw for asset in assets))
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
            (280.303, 301.920, 323.048, 343.349, 362.473, 380.075, 397.0)[i],
            (50.598, 55.223, 59.988, 64.859, 69.795, 74.751, 79.7)[i],
            (28.614, 28.080, 27.624, 27.240, 26.925, 26.675, 26.5)[i],
            (63.628, 69.920, 76.409, 83.039, 89.740, 96.438, 103.0)[i],
            1.565 * 1.12 ** (i + 1),
            (82.0, 95.0, 109.0, 122.0, 135.0, 147.0, 158.0)[i],
        )
    return tuple(
        start * (1 + rate) ** (i + 1)
        for start, rate in zip(
            (258.52, 46.145, 29.229, 57.585, 1.565, 70.0),
            (-0.04, 0.03, -0.06, 0.04, 0.08, 0.08),
            strict=True,
        )
    )


def operating(
    path: Path, i: int, *, price: float = 1.0, hours: float = 0.0, product_margin: float = 0.28
) -> dict[str, float]:
    """FY27 is index zero. Price and hours are shocks to the same installed fleet."""
    search, video, network, consumer, bets, other = non_compute(path.state, i)
    assets = vintages(path)
    gw = capacity(assets, i)
    potential = gw * CHIP_HOURS
    rate = YIELD[i] * path.price_factor
    ceiling = potential * PAID[i]
    demand = path.ai_demand[i] if path.ai_demand else ceiling
    billed = min(ceiling, max(0.0, min(ceiling, demand) + potential * hours))
    ai = billed * rate * price
    # Costs use the common reference yield. Only billed hours move variable costs.
    fixed = ceiling * YIELD[i] * (1 - SERVICE_MARGIN[i] - 0.20)
    variable = billed * YIELD[i] * 0.20
    services = other * SERVICE_MARGIN[i] + ai - fixed - variable
    systems = path.delivered[i] * (28 - i)
    forward = min(i + 1, 6)
    inventory_cost = path.delivered[forward] * (28 - forward) * (1 - product_margin)
    product_wc = (45 * systems + (90 - 45) * inventory_cost) / 365
    ads = search + video + network + consumer
    margin = {"bull": min(0.48, 0.46 + 0.005 * i), "base": 0.46, "bear": 0.44}[path.state]
    corporate = 24.76 * 1.09 ** (i + 1)
    bets_loss = 8.0 * 1.04 ** (i + 1)
    systems_profit = systems * (product_margin - 0.08)
    da = LEGACY_DA[i] + depreciation(assets[: i + 1])
    ebit = ads * margin + services + systems_profit - (corporate + bets_loss) - da
    return dict(
        gw=gw,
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
        core_ebit=ebit + bets_loss + BETS_SHARE * da,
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
        "systems": row["systems"] >= 75.0,
        "sales": row["other"] + row["ai"] + row["systems"] >= 200.0 and row["capex"] >= 275.0,
    }


def core_return(rows: list[dict[str, float]]) -> float:
    """Incremental return on core capital, with Other Bets removed on both dates."""
    opening = (168.59 + 8.0 + BETS_SHARE * 32.0) * 0.80
    return (rows[-1]["core_nopat"] - opening) / sum(r["core_invested"] for r in rows)


def post_fy33_multiplier(
    state: str,
    earned: float,
    discount_rate: float = WACC,
    terminal_rate: float | None = None,
    prior_returns: bool = False,
    *,
    opening_reinvestment: float = 0.0,
) -> tuple[float, float]:
    """FY34–40 and FY41+ PV per dollar of FY33 core NOPAT, as of FY33 close.

    FY33 investment is already paid. FY34–40 each fund next year's growth.
    At the hurdle, a new dollar of investment has exactly zero net PV.
    """
    term_r = discount_rate if terminal_rate is None else terminal_rate
    (g_start, r_start), (g_end, r_end) = FADE[state]
    cap = r_start if prior_returns else max(0.0, earned)
    level = 1 + max(0.0, opening_reinvestment) * min(r_start, cap)
    explicit = 0.0
    for step in range(1, 8):
        w = step / 7
        target = g_start + (g_end - g_start) * w
        roi = r_start + (r_end - r_start) * w
        # The FY40 retention fraction also funds the first perpetual cash flow.
        retention = target / roi if min(roi, cap) > discount_rate or prior_returns else 0.0
        growth = retention * min(roi, cap)
        explicit += level * (1 - retention) / (1 + discount_rate) ** step
        level *= 1 + growth
    if term_r <= growth:
        raise ValueError("Terminal discount rate must exceed growth")
    residual = level * (1 - retention) / (term_r - growth) / (1 + discount_rate) ** 7
    return explicit, residual


class FundingError(ValueError):
    """No feasible positive common-equity financing was established."""


def tail_multipliers(
    path: Path,
    rows: list[dict[str, float]],
    discount_rate: float = WACC,
    terminal_rate: float | None = None,
    prior_returns: bool = False,
) -> tuple[float, float]:
    last = rows[-1]
    if last["core_nopat"] <= 0:
        raise FundingError("Nonpositive continuing profit requires a restructuring case")
    return post_fy33_multiplier(
        path.state,
        core_return(rows),
        discount_rate,
        terminal_rate,
        prior_returns,
        opening_reinvestment=last["core_invested"] / last["core_nopat"],
    )


def _simulate_funding(
    path: Path,
    exit_price_guess: float,
    *,
    max_net_debt_ebitda: float = MAX_NET_DEBT_EBITDA,
    price: float = 1.0,
    hours: float = 0.0,
    product_margin: float = 0.28,
) -> list[dict[str, float]]:
    """Run annual funding using investment-grade bridge debt before self-consistent equity."""
    net_cash, gross_debt, shares, wc, authority = NET_CASH, DEBT, SHARES, 6.05, 69.5
    rows = []
    for i, capex in enumerate(path.capex):
        row = operating(path, i, price=price, hours=hours, product_margin=product_margin)
        change = path.other_wc[i] + row["product_wc"] - wc
        wc = row["product_wc"]
        investment = capex - row["da"] + change
        beg_cash = net_cash + gross_debt
        base_debt = min(gross_debt, DEBT)
        bridge_debt = max(0.0, gross_debt - DEBT)
        net_int = 0.032 * beg_cash - 0.046 * base_debt - BRIDGE_DEBT_RATE * bridge_debt
        income = 0.80 * (row["ebit"] + net_int)
        fcf = income - investment + path.awards[i]
        dividend = 0.88 * (1.0 if path.state == "bear" else 1.04 ** (i + 1))
        available = fcf - path.awards[i] - shares * dividend - path.guarantee_calls[i]
        net_cash += available
        ebitda = max(0.0, row["ebit"] + row["da"])
        # Re-test net leverage even when cash covers the floor and EBITDA has fallen.
        issue = max(0.0, -max_net_debt_ebitda * ebitda - net_cash)
        net_cash += issue
        gross_debt = max(DEBT, MIN_CASH - net_cash)
        buyback = 0.0
        if path.name == "Restraint" and i >= 3 and gross_debt <= DEBT + 1e-6:
            buyback = max(0.0, min(0.5 * available, net_cash - RESERVE, authority))
        authority -= buyback
        net_cash -= buyback
        # Issue any required equity at a 5% discount to the path's own WACC-discounted intrinsic value.
        years_to_exit = max(0, 4 - i)
        issue_price = 0.95 * exit_price_guess / (1 + WACC) ** years_to_exit
        shares += (issue / issue_price if issue > 0 else 0.0) - buyback / 250.0
        row.update(
            wc=change,
            invested=investment,
            core_invested=investment - BETS_SHARE * (capex - row["da"] + path.other_wc[i]),
            nopat=0.80 * row["ebit"],
            core_nopat=0.80 * row["core_ebit"],
            income=income,
            capex=capex,
            fcf=fcf,
            available=available,
            issue=issue,
            issue_price=issue_price,
            buyback=buyback,
            cash=net_cash,
            gross_debt=gross_debt,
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
    """FY31 ex-dividend proceeds. Strips consolidated Bets after FY31 and adds Waymo."""
    closing = rows[4]
    shares = closing["shares"]
    # Post-FY31 operating flows use Core NOPAT (ex-Other Bets) because Waymo is valued separately.
    explicit_32_33 = sum(
        (r["core_nopat"] - r["core_invested"]) / (1 + WACC) ** t for t, r in enumerate(rows[5:], 1)
    )
    profit = rows[-1]["core_nopat"]
    earned = core_return(rows)
    explicit_mult, residual_mult = tail_multipliers(path, rows, WACC, terminal_rate, prior_returns)
    explicit = explicit_32_33 + profit * explicit_mult / (1 + WACC) ** 2
    residual = profit * residual_mult / (1 + WACC) ** 2
    liquidity = closing["cash"] - RESERVE
    # Compound verified public stakes at the benchmark in Bull/Base so PV today matches mark.
    stakes_fy31 = stakes * (bear_recovery if path.state == "bear" else (1 + BENCHMARK) ** 5)
    # Standalone FY31 Waymo value less remaining FY32 Bets cost ($2B discounted 1 year).
    recovery = bear_recovery if path.state == "bear" else 1.0
    waymo_fy31 = recovery * waymo_value_fy31() - 2.0 / (1 + WACC)
    return dict(
        earned=earned,
        explicit=explicit / shares,
        residual=residual / shares,
        liquidity=liquidity / shares,
        stakes=stakes_fy31 / shares,
        waymo=waymo_fy31 / shares,
        price=(explicit + residual + liquidity + stakes_fy31 + waymo_fy31) / shares,
    )


class Sensitivities(TypedDict, total=False):
    terminal_rate: float
    stakes: float
    bear_recovery: float
    prior_returns: bool


def forecast(
    path: Path,
    *,
    max_net_debt_ebitda: float = MAX_NET_DEBT_EBITDA,
    price: float = 1.0,
    hours: float = 0.0,
    product_margin: float = 0.28,
    **options: Unpack[Sensitivities],
) -> list[dict[str, float]]:
    """Annual operating and funding forecast with self-consistent equity issuance pricing."""
    guess = 500.0 if path.state == "bull" else (250.0 if path.state == "base" else 80.0)
    rows: list[dict[str, float]] = []
    for _ in range(150):
        rows = _simulate_funding(
            path,
            guess,
            max_net_debt_ebitda=max_net_debt_ebitda,
            price=price,
            hours=hours,
            product_margin=product_margin,
        )
        solved = exit_components(path, rows, **options)["price"]
        if not isfinite(solved) or solved <= 0:
            raise FundingError("No positive exit for common shareholders")
        if abs(solved - guess) <= 1e-9 * solved:
            return rows
        guess = solved
    raise FundingError(
        "Equity pricing failed to converge, review restructuring or a capital backstop"
    )


def direct_operating_dcf(
    path: Path,
    rows: list[dict[str, float]] | None = None,
    *,
    discount_rate: float = WACC,
    bear_recovery: float = 0.5,
) -> float:
    """Single-rate FY26-close intrinsic value per share (eliminates the 6.5% vs WACC wedge)."""
    sim = forecast(path) if rows is None else rows
    pv_27_33 = sum(
        (r["core_nopat"] - r["core_invested"] - path.guarantee_calls[i])
        / (1 + discount_rate) ** (i + 1)
        for i, r in enumerate(sim)
    )
    profit = sim[-1]["core_nopat"]
    exp_m, res_m = tail_multipliers(path, sim, discount_rate)
    pv_34_on = profit * (exp_m + res_m) / (1 + discount_rate) ** 7
    stakes_0 = STAKES * (bear_recovery / (1 + discount_rate) ** 5 if path.state == "bear" else 1.0)
    rem_bets_0 = -sum(2.0 / (1 + discount_rate) ** t for t in range(1, 7))
    recovery = bear_recovery if path.state == "bear" else 1.0
    waymo_0 = waymo_value_fy26(recovery) + rem_bets_0 - WAYMO_CASH
    return (pv_27_33 + pv_34_on + NET_CASH - RESERVE + stakes_0 + waymo_0) / SHARES


def scenarios(**options: Unpack[Sensitivities]) -> dict[str, dict[str, float]]:
    """Preserve the probability-weighted path prices when grouping for the dashboard."""
    result = {}
    for state in FADE:
        paths = [p for p in PATHS if p.state == state]
        weight = sum(p.weight for p in paths)
        totals: dict[str, float] = {}
        for path in paths:
            rows = forecast(path, **options)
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


def spending_stress(years: int, quote: float = 289.20) -> dict[str, float]:
    """Keep all Erosion assumptions except the timing of spending cuts."""
    ai, other = delayed_spend(years)
    path = replace(PATHS[-1], ai_capex=ai, non_ai_capex=other)
    rows = forecast(path)
    exit_price = exit_components(path, rows)["price"]
    loss = 1 - exit_price / quote
    return dict(price=exit_price, loss=loss, budget=0.10 / loss, tolerance=0.12 / loss)


if __name__ == "__main__":
    import json

    out = scenarios()
    wacc_dcf = sum(p.weight * direct_operating_dcf(p) for p in PATHS)
    print(
        json.dumps(
            {
                "scenarios": out,
                "directWaccDcf": wacc_dcf,
                "spendingStress": [spending_stress(n) for n in range(3)],
            },
            indent=2,
        )
    )
