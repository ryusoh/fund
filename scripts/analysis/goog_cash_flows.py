"""Reproduce the December 2026 GOOG thesis. USD billions, billion shares and IT GW.

Run with python -m scripts.analysis.goog_cash_flows. The research forecast
is independent of live quotes, holdings and the shared portfolio engine.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite, prod
from typing import TypedDict, Unpack

from scripts.analysis import goog_capital as capital
from scripts.analysis import goog_cycles as cycles
from scripts.analysis import goog_monetization as monetization

EPS0 = 11.22931
SHARES = 12.348458
# Q3 2026 10-Q 9M OCF ($127.149B) included +$11.283B of non-equity deferred taxes
# (+$6.458B) and Other (+$4.825B) non-cash addbacks omitted from the simplified
# FY26 OCF formula, lowering Q4 FCF burn from $29.531B to $18.248B.
Q4_NON_CASH_ADDBACKS = 33.077 - 0.21 * 126.755 + 4.825
Q4_BURN = 29.531 - Q4_NON_CASH_ADDBACKS
# Q3 2026 10-Q Note 8 pending GFiber divestiture ($1.5B cash + $2.0B note) less
# Note 7 current accrued legal fines and settlements ($13.807B).
GFIBER_PROCEEDS = 3.5
ACCRUED_FINES = 13.807
NET_CASH = (
    174.714 - 129.823 - Q4_BURN - 8.662 - 2.705 - 3.309 - 10.0 + GFIBER_PROCEEDS - ACCRUED_FINES
)
DEBT = capital.DEBT_B
BRIDGE_DEBT_RATE = 0.050
MAX_NET_DEBT_EBITDA = 1.0
RESERVE = 20.0
WAYMO_CASH = 8.0
CLOUD_LEGACY_SHARE = 0.35
CLOUD_CAPITAL_SHARE = 0.53
BETS_SHARE = 0.01  # SOTP share of D&A, capital spending, deferred tax and non-product WC
MIN_CASH = 35.0
BENCHMARK = 0.065
WACC = capital.WACC
BEAR_WACC_SPREAD = 0.015  # +150 bps distress/impairment spread in structural Bear
DIVIDEND_YIELD = 0.003
# FY23-25 GAAP ETR was 13.9%-16.8% (~16.9% ex-equity in 9M 2026); 17% allows Pillar Two drift.
TAX_RATE = capital.TAX_RATE
# July 4, 2025 US tax law (OBBBA) 100% bonus depreciation on ~65% US-sited server additions.
US_BONUS_DEPR_RATE = 0.65 * 0.21

# Public and marketable equity stakes after orderly-exit discounts and 21% tax above basis.
# Anthropic (Nov 18, 2026 IPO) and SpaceX (mid-2026 IPO) are publicly listed; Q3 10-Q Note 3
# also holds $15.184B of other marketable equities ($90.384B total less $75.2B SpaceX).
ANTHROPIC_BASIS = 50.0
ANTHROPIC_DISCOUNTED = 1.775 * 157.05 * 0.88
ANTHROPIC = ANTHROPIC_DISCOUNTED - 0.21 * max(0.0, ANTHROPIC_DISCOUNTED - ANTHROPIC_BASIS)
SPACEX = 0.555044 * 155.15 * 0.92 * 0.79
OTHER_MARKETABLE_EQ = (90.384 - 75.2) * 0.90 * 0.79
UNCORRELATED_STAKES = SPACEX + OTHER_MARKETABLE_EQ
STAKES = ANTHROPIC + UNCORRELATED_STAKES
BULL_ANTHROPIC_CAGR = 0.12
BEAR_UNCORR_RECOVERY = 0.85

CHIP_HOURS = 921_600 * 8760 / 1e9
RENTAL = (0.37, 0.42, 0.33, 0.20, 0.10, 0.0, 0.0)
# Sticky operating lease opex on $130.5B uncommenced 1-26yr DC/energy leases (Q3 10-Q Note 4).
LEASE_OPEX = (3.0, 5.5, 7.5, 8.5, 9.0, 9.0, 9.0)
# Original hourly curve retained for the previous forecast and the Bear stress.
YIELD = (4.25, 4.04, 3.84, 3.65, 3.47, 3.30, 3.13)
# Cap sustained paid fleet utilization at 85% across 8,760 annual hours.
PAID = (0.85, 0.85, 0.85, 0.85, 0.85, 0.85, 0.85)
# Core non-AI Cloud (GCP + Workspace + Wiz multicloud security) pre-D&A margin.
OTHER_CLOUD_MARGIN = (0.48, 0.50, 0.52, 0.53, 0.54, 0.55, 0.55)
# Physical hosted-AI cash opex: $3.6B/GW owned fixed (power + DC O&M + Cloud SRE/S&M),
# $10.0B/GW bridging rentals, and 18% variable cost on reference yield per paid hour.
OWNED_FIXED_PER_GW = 3.60
RENTED_FIXED_PER_GW = 10.00
HOSTED_VAR_RATIO = 0.18
# Freeze the physical cost schedule through price and renewal sensitivities.
UNIT_COST = tuple(rate * HOSTED_VAR_RATIO for rate in YIELD)
# Note 7 YE25 Net PP&E is $246.60B ($157.33B gross land, offices and buildings).
# FY26 ($32B) plus FY27-33 legacy D&A ($147B) totals $179B, leaving $67.6B NBV in 2033.
LEGACY_DA = (34.5, 31.0, 26.5, 21.5, 16.0, 10.5, 7.0)

# Hosted IT installed cost/GW consistent with external TPU pod COGS (55% of $28->22B, i.e.,
# 45% external hardware GM) plus 15% host/storage/WAN racks and $14B/GW 20-year shell.
SHELL_COST = 14.0
HOST_STORAGE_FACTOR = 1.15
PRODUCT_COST_RATIO = 0.55
PRODUCT_MARGIN = 0.45
SERVER_LIFE = 6

# Opening target NOPAT growth and incremental return, then perpetual economics.
# The FY21/22–25 historical return checks are in goog-upside-underwriting.md.
FADE = {
    "bull": ((0.085, 0.32), (0.035, 0.14)),
    "base": ((0.060, 0.25), (0.030, 0.12)),
    "bear": ((0.030, 0.10), (0.020, 0.08)),
}
FADE_YEARS = 7
FY26_CAPEX = 200.0
FY26_DA = 32.0


@dataclass(frozen=True)
class Continuation:
    """Post-FY33 investment policy. The seven-year transition follows the renewal years."""

    # A specified duration overrides both non-Bear states for matched comparisons.
    renewal_years: int | None = None
    growth_delta: float = 0.0
    old_returns: bool = False
    lag_capex: bool = True
    bull_years: int = 12
    base_years: int = 6

    def years(self, state: str) -> int:
        if state == "bear":
            return 0
        if self.renewal_years is not None:
            return self.renewal_years
        # Competitive duration is independent of physical depreciation and refresh.
        return self.bull_years if state == "bull" else self.base_years


POLICY = Continuation()
ONE_CYCLE = Continuation(renewal_years=6)
PREVIOUS = Continuation(renewal_years=0, old_returns=True, lag_capex=False)

Series = tuple[float, ...]


def path_wacc(state: str, base_wacc: float = WACC) -> float:
    """Apply the structural Bear distress spread on top of base operating WACC."""
    return base_wacc + (BEAR_WACC_SPREAD if state == "bear" else 0.0)


def server_cost_per_gw(year_index: int, cost_ratio: float = PRODUCT_COST_RATIO) -> float:
    """In-house server and networking cost/GW for vintage year_index (0 = FY27)."""
    return cost_ratio * HOST_STORAGE_FACTOR * (28 - year_index)


def greenfield_cost_per_gw(year_index: int, cost_ratio: float = PRODUCT_COST_RATIO) -> float:
    """Full greenfield hosted IT cost/GW including 20-year building and power shell."""
    return server_cost_per_gw(year_index, cost_ratio) + SHELL_COST


def waymo_state_multiplier(state: str, bear_uncorr: float = BEAR_UNCORR_RECOVERY) -> float:
    """Symmetric Waymo multiplier: modest AI-boom upside, uncorrelated Bear drawdown."""
    return 1.15 if state == "bull" else (1.0 if state == "base" else bear_uncorr)


def waymo_value_fy26(multiplier: float = 1.0) -> float:
    """Attributable FY35 Waymo equity less FY29 parent funding, discounted at 12%."""
    # Re-anchored to 925k+ weekly rides, Feb 2026 $126B round and Dec 2026 $140B tender context.
    proceeds = 0.78 * (0.60 * 180.0 + 0.25 * 550.0)
    calls = 0.15 * 2.0 + 0.60 * 6.0 + 0.25 * 10.0
    return multiplier * proceeds / 1.12**9 - calls / 1.12**3


def waymo_value_fy31(multiplier: float = 1.0) -> float:
    """FY31 attributable Waymo value (FY27-31 funding absorbed in consolidated Bets)."""
    proceeds = 0.78 * (0.60 * 180.0 + 0.25 * 550.0)
    return multiplier * proceeds / 1.12**4


@dataclass(frozen=True)
class Search:
    """Paid clicks proxy monetized volume. CPC includes commercial mix and ad load effects."""

    clicks: Series
    cpc: Series
    extra_tac: float = 0.0
    extra_inference: float = 0.0
    # Charge incremental monetized traffic only, at the pre-update CPC curve.
    incremental_volume_sales: Series = (0.0,) * 7

    def revenue(self, i: int) -> float:
        return 258.52 * prod(
            (1 + volume) * (1 + price)
            for volume, price in zip(self.clicks[: i + 1], self.cpc[: i + 1], strict=True)
        )


# Scenario assumptions, not issuer guidance. Q3 FY26 clicks +8%, CPC +4%.
STRONG_SEARCH = Search((0.08, 0.075, 0.07, 0.065, 0.06, 0.055, 0.05), (0.023,) * 7)
NORMAL_SEARCH = Search((0.06, 0.055, 0.05, 0.045, 0.04, 0.035, 0.03), (0.022,) * 7)
WEAK_SEARCH = Search((-0.02,) * 7, (0.96 / 0.98 - 1,) * 7)
# Anchor FY26 Services pre-D&A at 46%, with a standalone 54% Search contribution.
OTHER_SERVICES_MARGIN = 0.46 - 0.08 * 258.52 / (46.145 + 29.229 + 57.585)


@dataclass(frozen=True)
class Path:
    name: str
    state: str
    weight: float
    # Planned gross hosted AI GW additions commissioned next year (6-year baseline).
    ai_gw_adds: Series
    non_ai_capex: Series
    delivered: Series
    price_factor: float
    # Billions of requested chip-hours, independent of the paid utilization ceiling.
    ai_demand: Series
    search: Search
    awards: Series
    buybacks: bool = False
    cloud_margin_cap: float | None = None
    guarantee_calls: Series = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    hosted_prices: Series = YIELD


# Planned GW additions (commissioned following year; FY26=1.82 GW, pre-FY26=1.05 GW).
HIGH_GW_ADDS = (4.42, 3.10, 2.70, 2.50, 2.75, 3.10, 3.10)
HIGH_NON_AI_CAPEX = (135.0, 125.0, 118.0, 115.0, 112.0, 112.0, 112.0)
HIGH_AWARDS = (36.0, 40.0, 44.0, 48.0, 52.0, 56.0, 60.0)

BUILD_GW_ADDS = (3.30, 1.90, 1.40, 1.15, 1.55, 1.95, 1.95)
BUILD_NON_AI = (130.0, 118.0, 110.0, 105.0, 102.0, 102.0, 102.0)
RESTRAINT_GW_ADDS = (2.60, 1.15, 0.85, 0.75, 1.25, 1.65, 1.65)
RESTRAINT_NON_AI = (122.0, 105.0, 96.0, 92.0, 90.0, 92.0, 94.0)
EROSION_GW_ADDS = (1.50, 0.70, 0.45, 0.35, 0.45, 0.55, 0.55)
EROSION_NON_AI = (115.0, 92.0, 80.0, 72.0, 68.0, 68.0, 68.0)

HOSTED_DEMAND_HOURS = (16.0, 36.0, 59.0, 76.0, 91.0, 102.0, 109.0)
BUILD_DEMAND_HOURS = (16.0, 29.5, 42.5, 51.5, 58.0, 62.5, 65.0)
RESTRAINT_DEMAND_HOURS = (15.5, 28.0, 37.5, 43.0, 47.0, 49.5, 50.5)
EROSION_DEMAND_HOURS = (12.5, 16.5, 19.0, 20.0, 21.0, 22.0, 22.5)


def delayed_spend(years: int) -> tuple[Series, Series]:
    """Keep the committed Build budget before incremental traffic spend, then cut to Erosion."""
    if not 0 <= years <= len(BUILD_GW_ADDS):
        raise ValueError("Spending delay outside the explicit forecast")
    return (
        BUILD_GW_ADDS[:years] + EROSION_GW_ADDS[years:],
        BUILD_NON_AI[:years] + EROSION_NON_AI[years:],
    )


# Macro-state weights align with risk_policy.json (20% boom / 55% normal / 25% bust).
_HOSTED, _SYSTEMS, _BUILD, _RESTRAINT, _JOINT_BUST = (
    Path(
        "Hosted",
        "bull",
        0.12,
        HIGH_GW_ADDS,
        HIGH_NON_AI_CAPEX,
        (1.60, 2.00, 2.40, 2.80, 3.20, 3.40, 3.60),
        1.08,
        HOSTED_DEMAND_HOURS,
        STRONG_SEARCH,
        HIGH_AWARDS,
    ),
    Path(
        "Systems",
        "bull",
        0.08,
        BUILD_GW_ADDS,
        HIGH_NON_AI_CAPEX,
        (2.90, 3.30, 3.90, 4.50, 5.20, 5.50, 5.80),
        1.00,
        RESTRAINT_DEMAND_HOURS,
        STRONG_SEARCH,
        HIGH_AWARDS,
    ),
    Path(
        "Build",
        "base",
        0.198,
        BUILD_GW_ADDS,
        BUILD_NON_AI,
        (1.45, 1.85, 2.25, 2.65, 3.00, 3.20, 3.40),
        0.96,
        BUILD_DEMAND_HOURS,
        NORMAL_SEARCH,
        (35.0, 38.0, 41.0, 44.0, 47.0, 50.0, 53.0),
    ),
    Path(
        "Restraint",
        "base",
        0.088,
        RESTRAINT_GW_ADDS,
        RESTRAINT_NON_AI,
        (1.25, 1.60, 1.95, 2.30, 2.60, 2.75, 2.90),
        0.96,
        RESTRAINT_DEMAND_HOURS,
        NORMAL_SEARCH,
        (35.0, 37.0, 39.0, 41.0, 43.0, 45.0, 47.0),
        buybacks=True,
    ),
    Path(
        "Erosion",
        "bear",
        0.25,
        *delayed_spend(1),
        (0.90, 1.00, 1.05, 1.10, 1.15, 1.20, 1.25),
        0.82,
        EROSION_DEMAND_HOURS,
        WEAK_SEARCH,
        (33.0, 34.0, 35.0, 36.0, 37.0, 38.0, 39.0),
        # Correlated contingent backstop calls (Q3 10-Q $98.5B contingent / Anthropic Ex 10.11).
        guarantee_calls=(0.0, 12.5, 12.5, 0.0, 0.0, 0.0, 0.0),
    ),
)


# Conditional on Normal, cross 60/40 plan and 60/40 orders independently.
# Staffing, buyback policy and gross capex follow the plan. Sales follow orders.
PRIOR_PATHS = (
    _HOSTED,
    _SYSTEMS,
    _BUILD,
    _RESTRAINT,
    replace(
        _BUILD,
        name="Overbuild",
        weight=0.132,
        ai_demand=_RESTRAINT.ai_demand,
        delivered=_RESTRAINT.delivered,
    ),
    replace(
        _RESTRAINT,
        name="Tight",
        weight=0.132,
        ai_demand=_BUILD.ai_demand,
        delivered=_BUILD.delivered,
    ),
    _JOINT_BUST,
)


# Signed revisions to the frozen seven-path prior. See docs/research/tickers/goog-upside-underwriting.md.
# Interpolate growth rates toward the Q1–Q3 low (Base) or nine-month print (Bull).
SEARCH_CARRY = (1.0, 2 / 3, 1 / 3, 0.0, 0.0, 0.0, 0.0)
ORDER_CARRY = (1.0, 1.0, 2 / 3, 1 / 3, 0.0, 0.0, 0.0)
TRAFFIC_OPEX = 0.10
TRAFFIC_CAPEX = 0.15


def with_search(prior: Path, volume: Series, pricing: Series, demand: Series) -> Path:
    """Use prior pricing to separate incremental traffic costs from the ad auction."""
    volume_only = replace(prior.search, clicks=volume)
    extra = tuple(volume_only.revenue(i) - prior.search.revenue(i) for i in range(len(volume)))
    search = replace(volume_only, cpc=pricing, incremental_volume_sales=extra)
    budget = tuple(v + TRAFFIC_CAPEX * d for v, d in zip(prior.non_ai_capex, extra, strict=True))
    return replace(prior, search=search, non_ai_capex=budget, ai_demand=demand)


def reforecast(*, clicks: float = 1, cpc: float = 1, orders: float = 1) -> tuple[Path, ...]:
    """Apply signed fractions of the evidence to the frozen Dec 26 seven-path prior.

    The joint Erosion stress stays intact. Only strong hosted order books get
    the usage overlay. Both plans facing the same orders see the same requests.
    """
    paths = []
    for path in PRIOR_PATHS:
        if path.state == "bear":
            paths.append(path)
            continue
        bull = path.state == "bull"
        target_clicks, target_cpc = (0.11, 0.04) if bull else (0.08, 0.03)
        old = path.search
        volume = tuple(
            x + clicks * w * (target_clicks - x)
            for x, w in zip(old.clicks, SEARCH_CARRY, strict=True)
        )
        pricing = tuple(
            x + cpc * w * (target_cpc - x) for x, w in zip(old.cpc, SEARCH_CARRY, strict=True)
        )
        demand = path.ai_demand
        if path.name in ("Hosted", "Build", "Tight"):
            gain = orders * (0.20 if bull else 0.10)
            demand = tuple(v * (1 + gain * w) for v, w in zip(demand, ORDER_CARRY, strict=True))
        paths.append(with_search(path, volume, pricing, demand))
    return tuple(paths)


# Preserve the original traffic and order bridge with the entire bust in Erosion.
JOINT_PATHS = reforecast()
RESILIENT_SEARCH = Search((0.04,) + (0.02,) * 6, (0.0,) * 7)
EROSION_GIVEN_BUST = cycles.SEARCH_LOSS


def scenario_paths(
    *,
    bust: float = cycles.CUT_BY_FY29,
    erosion_given_bust: float = EROSION_GIVEN_BUST,
    delay: int = 1,
) -> tuple[Path, ...]:
    """Hold boom fixed, transfer mass between normal and bust, then split bust.

    Fund incremental clicks at the Erosion auction price. A longer spending
    commitment applies before traffic investment on both downside paths.
    """
    normal = sum(p.weight for p in JOINT_PATHS if p.state == "base")
    available = normal + _JOINT_BUST.weight
    if not 0 <= bust <= available or not 0 <= erosion_given_bust <= 1:
        raise ValueError("Invalid bust or conditional Search probability")
    non_bust = tuple(
        replace(p, weight=p.weight * ((available - bust) / normal)) if p.state == "base" else p
        for p in JOINT_PATHS
        if p.state != "bear"
    )
    adds, other = delayed_spend(delay)
    erosion = replace(
        _JOINT_BUST, ai_gw_adds=adds, non_ai_capex=other, weight=bust * erosion_given_bust
    )
    resilient = with_search(
        erosion, RESILIENT_SEARCH.clicks, RESILIENT_SEARCH.cpc, erosion.ai_demand
    )
    return (*non_bust, replace(resilient, name="Resilient", weight=bust - erosion.weight), erosion)


def cycle_paths(
    *,
    early: float = cycles.CUT_FY28,
    bust: float = cycles.CUT_BY_FY29,
    erosion_given_bust: float = EROSION_GIVEN_BUST,
) -> tuple[Path, ...]:
    """Preserve weak orders when commitments defer the first sharp cut to FY29."""
    if not 0 <= early <= bust <= 0.80:
        raise ValueError("Invalid cumulative cut probabilities")
    immediate = scenario_paths(bust=early, erosion_given_bust=erosion_given_bust)
    delayed = scenario_paths(bust=bust, erosion_given_bust=erosion_given_bust, delay=2)
    late = tuple(
        replace(p, name="Delayed " + p.name, weight=p.weight * (bust - early) / bust)
        for p in delayed[-2:]
        if bust > early
    )
    return (*delayed[:-2], *late, *immediate[-2:])


CYCLE_PATHS = cycle_paths()


@dataclass(frozen=True)
class Vintage:
    gw: float
    servers: float
    buildings: float
    ai_capex: float
    non_ai_capex: float
    active_gw: float = 0.0
    internal_servers: float = 0.0
    refresh: float = 0.0


def depreciation_split(
    spend: tuple[Vintage, ...], *, server_life: int = SERVER_LIFE
) -> tuple[float, float]:
    """Return (total_da, server_da) for prior vintages. Half charges at both ends of life."""
    server_da = sum(
        asset.servers / server_life * (0.5 if age in (1, server_life + 1) else 1.0)
        for age, asset in enumerate(reversed(spend), 1)
        if age <= server_life + 1
    )
    building_da = sum(
        asset.buildings / 20.0 * (0.5 if age in (1, 21) else 1.0)
        for age, asset in enumerate(reversed(spend), 1)
        if age <= 21
    )
    return server_da + building_da, server_da


def depreciation(spend: tuple[Vintage, ...], *, server_life: int = SERVER_LIFE) -> float:
    """Prior vintages only. Half charges at both ends of each useful life."""
    return depreciation_split(spend, server_life=server_life)[0]


def vintages(
    path: Path,
    *,
    cost_ratio: float = PRODUCT_COST_RATIO,
    server_life: int = SERVER_LIFE,
) -> tuple[Vintage, ...]:
    """Hold the six-year plan's operating fleet fixed across useful-life tests.

    Track server purchases separately from powered space. Retire surplus oldest
    machines first. Reuse empty shells, retaining their original depreciation.
    Internal servers have a flat-dollar replacement floor inside the budget.
    """
    if server_life < 2:
        raise ValueError("Server life must be at least two years")
    active = peak = 1.05 + 1.82
    internal = 130.0 - (67.7 - 1.82 * SHELL_COST)
    assets = [Vintage(1.82, 130.0, 70.0, 67.7, 132.3, active, internal)]
    plan = [1.05, 1.82]
    purchases = plan.copy()
    for i, (planned_gw, other) in enumerate(zip(path.ai_gw_adds, path.non_ai_capex, strict=True)):
        plan.append(planned_gw)
        target = sum(plan[-SERVER_LIFE:])
        surviving = min(active, sum(purchases[-(server_life - 1) :]))
        gw = max(0.0, target - surviving)
        active = target
        purchases.append(gw)
        shell = max(0.0, target - peak) * SHELL_COST
        peak = max(peak, target)
        hosted = gw * server_cost_per_gw(i, cost_ratio)
        refresh = assets[-server_life].internal_servers if len(assets) >= server_life else 0.0
        internal = max(0.65 * other, refresh)
        assets.append(
            Vintage(
                gw=gw,
                servers=hosted + internal,
                buildings=shell + 0.35 * other,
                ai_capex=hosted + shell,
                non_ai_capex=internal + 0.35 * other,
                active_gw=active,
                internal_servers=internal,
                refresh=refresh,
            )
        )
    return tuple(assets)


def capacity(assets: tuple[Vintage, ...], year: int) -> float:
    """Average operating GW across midyear commissioning and retirement."""
    opening = assets[year - 1].active_gw if year else 1.05
    return RENTAL[year] + (opening + assets[year].active_gw) / 2


def ownership_cost(i: int) -> float:
    """Illustrative USD per paid chip-hour if a buyer finances a system and a site."""

    def annual_cost(amount: float, life: int) -> float:
        return amount * WACC / (1 - (1 + WACC) ** -life)

    fixed = annual_cost(28 - i, SERVER_LIFE) + annual_cost(SHELL_COST, 20) + OWNED_FIXED_PER_GW
    return fixed / (CHIP_HOURS * PAID[i]) + UNIT_COST[i]


def monetized_paths(
    paths: tuple[Path, ...] = CYCLE_PATHS,
    *,
    search: bool = True,
    cloud: bool = True,
    reset_share: float = monetization.RESET_SHARE,
    discount: float = monetization.RESET_DISCOUNT,
) -> tuple[Path, ...]:
    """Rebuild traffic from the original budget once. Keep the distress paths intact."""
    original = {p.name: p for p in PRIOR_PATHS}
    result = []
    for path in paths:
        if path.state == "bear":
            result.append(path)
            continue
        if search:
            bull = path.state == "bull"
            path = with_search(
                replace(original[path.name], weight=path.weight),
                monetization.BULL_CLICKS if bull else monetization.BASE_CLICKS,
                monetization.BULL_CPC if bull else monetization.BASE_CPC,
                path.ai_demand,
            )
        if cloud:
            assets = vintages(path)
            billed = tuple(
                min(demand, capacity(assets, i) * CHIP_HOURS * PAID[i])
                for i, demand in enumerate(path.ai_demand)
            )
            outside = tuple(ownership_cost(i) for i in range(len(billed)))
            prices = monetization.blended_prices(billed, outside, YIELD[0], reset_share, discount)
            path = replace(path, hosted_prices=prices)
        result.append(path)
    return tuple(result)


PATHS = monetized_paths()
HOSTED, SYSTEMS, BUILD, RESTRAINT, OVERBUILD, TIGHT, _, _, RESILIENT, EROSION = PATHS


def non_compute(state: str, i: int) -> Series:
    """Video, network, subscriptions/devices (+Gemini AI), Bets and non-AI Cloud (+Wiz)."""
    if state == "bull":
        return (
            46.145 * prod((1.14, 1.13, 1.12, 1.115, 1.11, 1.10, 1.09)[: i + 1]),
            29.229,
            57.585 * prod((1.15, 1.145, 1.14, 1.13, 1.12, 1.11, 1.10)[: i + 1]) + 4.0 * (i + 1),
            1.565 * 1.15 ** (i + 1),
            70.0 * prod((1.22, 1.20, 1.18, 1.17, 1.15, 1.13, 1.11)[: i + 1]),
        )
    if state == "base":
        return (
            (50.598, 55.223, 59.988, 64.859, 69.795, 74.751, 79.7)[i],
            (28.614, 28.080, 27.624, 27.240, 26.925, 26.675, 26.5)[i],
            (63.628, 69.920, 76.409, 83.039, 89.740, 96.438, 103.0)[i] + 1.6 * (i + 1),
            1.565 * 1.12 ** (i + 1),
            (83.0, 96.5, 111.0, 125.0, 138.0, 150.0, 161.0)[i],
        )
    return tuple(
        start * (1 + rate) ** (i + 1)
        for start, rate in zip(
            (46.145, 29.229, 57.585, 1.565, 70.0),
            (0.03, -0.06, 0.03, 0.08, 0.08),
            strict=True,
        )
    )


def operating(
    path: Path,
    i: int,
    *,
    price: float = 1.0,
    hours: float = 0.0,
    product_margin: float = PRODUCT_MARGIN,
    cost_ratio: float = PRODUCT_COST_RATIO,
    server_life: int = SERVER_LIFE,
    yield_series: Series | None = None,
) -> dict[str, float]:
    """FY27 is index zero. Physical hosted opex, sticky Note 4 leases and OBBBA tax float."""
    search = path.search.revenue(i)
    video, network, consumer, bets, other = non_compute(path.state, i)
    assets = vintages(path, cost_ratio=cost_ratio, server_life=server_life)
    gw = capacity(assets, i)
    owned_gw = max(0.0, gw - RENTAL[i])
    potential = gw * CHIP_HOURS
    rate = (path.hosted_prices if yield_series is None else yield_series)[i] * path.price_factor
    ceiling = potential * PAID[i]
    demand = path.ai_demand[i]
    billed = min(ceiling, max(0.0, min(ceiling, demand) + potential * hours))
    ai = billed * rate * price
    fixed = owned_gw * OWNED_FIXED_PER_GW + RENTAL[i] * RENTED_FIXED_PER_GW + LEASE_OPEX[i]
    variable = billed * UNIT_COST[i]
    services = other * OTHER_CLOUD_MARGIN[i] + ai - fixed - variable
    systems = path.delivered[i] * (28 - i)
    forward = min(i + 1, 6)
    inventory_cost = path.delivered[forward] * (28 - forward) * (1 - product_margin)
    product_wc = (45 * systems + (90 - 45) * inventory_cost) / 365
    ads = search + video + network + consumer
    search_profit = search * (0.54 - path.search.extra_tac - path.search.extra_inference)
    search_profit -= TRAFFIC_OPEX * path.search.incremental_volume_sales[i]
    services_profit = search_profit + (video + network + consumer) * OTHER_SERVICES_MARGIN
    corp_growth = {"bull": 1.08, "base": 1.05, "bear": 1.00}[path.state]
    corporate = 24.76 * corp_growth ** (i + 1)
    # Cash operating loss ex non-cash Waymo valuation-based comp (FY25 10-K Note 15).
    bets_loss = 5.5
    systems_profit = systems * (product_margin - 0.08)
    new_da, new_server_da = depreciation_split(assets[: i + 1], server_life=server_life)
    da = LEGACY_DA[i] + new_da
    if path.cloud_margin_cap is not None:
        # Keep the SOTP depreciation allocation fixed. Charge any margin shortfall
        # as additional Cloud cash costs before tax, funding and terminal fade.
        cloud_da = 32.0 * CLOUD_LEGACY_SHARE + (da - 32.0) * CLOUD_CAPITAL_SHARE
        limit = (ai + other + systems) * path.cloud_margin_cap
        services -= max(0.0, services + systems_profit - cloud_da - limit)
    deferred_tax = US_BONUS_DEPR_RATE * (assets[i].servers - new_server_da)
    ebit = services_profit + services + systems_profit - (corporate + bets_loss) - da
    capex = assets[i + 1].ai_capex + assets[i + 1].non_ai_capex
    return dict(
        gw=gw,
        search=search,
        search_profit=search_profit,
        billed=billed,
        variable_cost=variable,
        commissioned_servers=assets[i].servers,
        purchased_servers=assets[i + 1].servers,
        server_life=server_life,
        internal_refresh=assets[i + 1].refresh,
        internal_expansion=assets[i + 1].internal_servers - assets[i + 1].refresh,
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
        non_sys_sales=ads + bets + other + ai,
        da=da,
        capex=capex,
        ai_capex=assets[i + 1].ai_capex,
        non_ai_capex=assets[i + 1].non_ai_capex,
        deferred_tax=deferred_tax,
        ebit=ebit,
        core_ebit=ebit + bets_loss + BETS_SHARE * da,
        product_wc=product_wc,
        google_services_profit=services_profit,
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


def core_return(rows: list[dict[str, float]], policy: Continuation = POLICY) -> float:
    """Incremental return on core capital, with Other Bets removed on both dates."""
    opening = (168.59 + 8.0 + BETS_SHARE * FY26_DA) * (1 - TAX_RATE)
    capital = sum(r["core_invested"] for r in rows)
    if policy.lag_capex:
        # FY26-32 net PP&E drives FY27-33 operations. Working capital moves with sales.
        last = rows[-1]
        capital += (1 - BETS_SHARE) * (FY26_CAPEX - FY26_DA - last["capex"] + last["da"])
    if capital <= 0:
        raise FundingError("Nonpositive growth capital cannot establish an incremental return")
    return (rows[-1]["core_nopat"] - opening) / capital


def post_fy33_multiplier(
    state: str,
    earned: float,
    discount_rate: float | None = None,
    terminal_rate: float | None = None,
    prior_returns: bool = False,
    *,
    opening_reinvestment: float = 0.0,
    policy: Continuation = POLICY,
) -> tuple[float, float]:
    """Transition and perpetual PV per dollar of FY33 core NOPAT, as of FY33 close.

    FY33 investment is already paid. FY34 onward, each year funds next year's growth.
    At the hurdle, a new dollar of investment has exactly zero net PV.
    """
    disc = path_wacc(state) if discount_rate is None else discount_rate
    term_r = disc if terminal_rate is None else terminal_rate
    (g_start, r_start), (g_end, r_end) = FADE[state]
    years = policy.years(state)
    if state != "bear":
        g_start += policy.growth_delta
        if policy.old_returns:
            r_start = 0.25 if state == "bull" else 0.16
    if years < 0 or not 0 <= g_start <= r_start:
        raise ValueError("Invalid renewal period or unfunded growth target")
    cap = r_start if prior_returns else max(0.0, earned)
    level = 1 + max(0.0, opening_reinvestment) * min(r_start, cap)
    explicit = 0.0
    horizon = years + FADE_YEARS
    for step in range(1, horizon + 1):
        w = max(0, step - years) / FADE_YEARS
        target = g_start + (g_end - g_start) * w
        roi = r_start + (r_end - r_start) * w
        # Fix the budget before applying the earned return cap. No free catch-up.
        retention = target / roi if min(roi, cap) > disc or prior_returns else 0.0
        growth = retention * min(roi, cap)
        explicit += level * (1 - retention) / (1 + disc) ** step
        level *= 1 + growth
    if term_r <= growth:
        raise ValueError("Terminal discount rate must exceed growth")
    residual = level * (1 - retention) / (term_r - growth) / (1 + disc) ** horizon
    return explicit, residual


class FundingError(ValueError):
    """No feasible positive common-equity financing was established."""


def tail_multipliers(
    path: Path,
    rows: list[dict[str, float]],
    discount_rate: float | None = None,
    terminal_rate: float | None = None,
    prior_returns: bool = False,
    policy: Continuation = POLICY,
) -> tuple[float, float]:
    last = rows[-1]
    if last["core_nopat"] <= 0:
        raise FundingError("Nonpositive continuing profit requires a restructuring case")
    return post_fy33_multiplier(
        path.state,
        core_return(rows, policy),
        discount_rate,
        terminal_rate,
        prior_returns,
        opening_reinvestment=last["core_invested"] / last["core_nopat"],
        policy=policy,
    )


def stakes_fy31_value(
    state: str,
    stake_liq_used: float = 0.0,
    *,
    stakes_scale: float = 1.0,
    bear_recovery: float = 0.5,
    bear_uncorr: float = BEAR_UNCORR_RECOVERY,
) -> float:
    """FY31 after-tax marketable stakes net of any crisis liquidation."""
    if state == "bull":
        gross = (
            ANTHROPIC * (1 + BULL_ANTHROPIC_CAGR) ** 5 + UNCORRELATED_STAKES * (1 + BENCHMARK) ** 5
        )
    elif state == "base":
        gross = STAKES * (1 + BENCHMARK) ** 5
    else:
        gross = ANTHROPIC * bear_recovery + UNCORRELATED_STAKES * bear_uncorr
    return max(0.0, stakes_scale * gross - stake_liq_used)


class Sensitivities(TypedDict, total=False):
    wacc: float
    terminal_rate: float | None
    stakes_scale: float
    bear_recovery: float
    bear_uncorr: float
    prior_returns: bool
    policy: Continuation


def _simulate_funding(
    path: Path,
    exit_price_guess: float,
    *,
    max_net_debt_ebitda: float = MAX_NET_DEBT_EBITDA,
    allow_stake_sale: bool = True,
    price: float = 1.0,
    hours: float = 0.0,
    product_margin: float = PRODUCT_MARGIN,
    cost_ratio: float = PRODUCT_COST_RATIO,
    server_life: int = SERVER_LIFE,
    yield_series: Series | None = None,
    wacc: float = WACC,
    stakes_scale: float = 1.0,
    bear_recovery: float = 0.5,
    bear_uncorr: float = BEAR_UNCORR_RECOVERY,
) -> list[dict[str, float]]:
    """Run annual funding: dividend pause -> bridge debt -> liquid stakes -> self-consistent equity."""
    net_cash, gross_debt, shares, prod_wc, authority = NET_CASH, DEBT, SHARES, 6.05, 69.5
    prev_non_sys = 504.55 - 10.0
    stake_liq_used = 0.0
    liquid_pool = (
        0.50
        * stakes_scale
        * (
            ANTHROPIC * bear_recovery + UNCORRELATED_STAKES * bear_uncorr
            if path.state == "bear"
            else STAKES
        )
        if allow_stake_sale
        else 0.0
    )
    rate_p = path_wacc(path.state, wacc)
    rows = []
    for i in range(7):
        row = operating(
            path,
            i,
            price=price,
            hours=hours,
            product_margin=product_margin,
            cost_ratio=cost_ratio,
            server_life=server_life,
            yield_series=yield_series,
        )
        other_wc = max(0.0, 0.05 * (row["non_sys_sales"] - prev_non_sys))
        prev_non_sys = row["non_sys_sales"]
        change = other_wc + row["product_wc"] - prod_wc
        prod_wc = row["product_wc"]
        investment = row["capex"] - row["da"] + change
        beg_cash = net_cash + gross_debt
        base_debt = min(gross_debt, DEBT)
        bridge_debt = max(0.0, gross_debt - DEBT)
        net_int = 0.032 * beg_cash - 0.046 * base_debt - BRIDGE_DEBT_RATE * bridge_debt
        income = (1 - TAX_RATE) * (row["ebit"] + net_int)
        fcf = income - investment + row["deferred_tax"] + path.awards[i]
        pre_div_avail = fcf - path.awards[i] - path.guarantee_calls[i]
        if path.state == "bear" and (pre_div_avail < 0 or net_cash < 0):
            dividend = 0.0
        else:
            dividend = 0.88 * (1.0 if path.state == "bear" else 1.04 ** (i + 1))
        available = pre_div_avail - shares * dividend
        net_cash += available
        ebitda = max(0.0, row["ebit"] + row["da"])
        # Re-test net leverage every year; sell liquid public stakes before distressed equity.
        shortfall = max(0.0, -max_net_debt_ebitda * ebitda - net_cash)
        stake_sale = min(shortfall, max(0.0, liquid_pool - stake_liq_used))
        stake_liq_used += stake_sale
        net_cash += stake_sale
        issue = max(0.0, shortfall - stake_sale)
        net_cash += issue
        gross_debt = max(DEBT, MIN_CASH - net_cash)
        buyback = 0.0
        years_to_exit = max(0, 4 - i)
        intrinsic_t = exit_price_guess / (1 + rate_p) ** years_to_exit
        if path.buybacks and i >= 3 and gross_debt <= DEBT + 1e-6:
            buyback = max(0.0, min(0.5 * available, net_cash - RESERVE, authority))
        authority -= buyback
        net_cash -= buyback
        issue_price = 0.95 * intrinsic_t
        shares += (issue / issue_price if issue > 0 else 0.0) - (
            buyback / intrinsic_t if buyback > 0 else 0.0
        )
        core_inv = investment - BETS_SHARE * (row["capex"] - row["da"] + other_wc)
        core_dt = row["deferred_tax"] * (1 - BETS_SHARE)
        row.update(
            other_wc=other_wc,
            wc=change,
            invested=investment,
            core_invested=core_inv,
            core_deferred_tax=core_dt,
            nopat=(1 - TAX_RATE) * row["ebit"],
            core_nopat=(1 - TAX_RATE) * row["core_ebit"],
            income=income,
            fcf=fcf,
            available=available,
            stake_sale=stake_sale,
            stake_liq_used=stake_liq_used,
            issue=issue,
            issue_price=issue_price,
            buyback=buyback,
            buyback_price=intrinsic_t,
            cash=net_cash,
            gross_debt=gross_debt,
            shares=shares,
            eps=income / shares,
            dividend=dividend,
        )
        rows.append(row)
    return rows


def tax_runoff(rows: list[dict[str, float]]) -> Series:
    """FY34 onward, settle all FY26–33 bonus deductions, including FY34 commissioning.

    Later cohorts receive no incremental tax float in the steady-state fade.
    """
    life = int(rows[-1]["server_life"])
    cohorts = [row["commissioned_servers"] for row in rows] + [rows[-1]["purchased_servers"]]
    result = []
    for year in range(len(rows), len(rows) + life + 1):
        book = sum(
            basis / life * (0.5 if year - placed in (0, life) else 1.0)
            for placed, basis in enumerate(cohorts)
            if 0 <= year - placed <= life
        )
        deduction = cohorts[-1] if year == len(rows) else 0.0
        result.append(US_BONUS_DEPR_RATE * (deduction - book))
    return tuple(result)


def tax_tail_pv(rows: list[dict[str, float]], rate: float) -> float:
    """Consolidated FY33 PV of the remaining temporary tax differences."""
    return sum(amount / (1 + rate) ** t for t, amount in enumerate(tax_runoff(rows), 1))


def exit_components(
    path: Path,
    rows: list[dict[str, float]],
    *,
    wacc: float = WACC,
    terminal_rate: float | None = None,
    stakes_scale: float = 1.0,
    bear_recovery: float = 0.5,
    bear_uncorr: float = BEAR_UNCORR_RECOVERY,
    prior_returns: bool = False,
    policy: Continuation = POLICY,
) -> dict[str, float]:
    """FY31 ex-dividend proceeds. Strips consolidated Bets after FY31 and adds Waymo."""
    closing = rows[4]
    shares = closing["shares"]
    rate_p = path_wacc(path.state, wacc)
    term_r = rate_p if terminal_rate is None else terminal_rate
    explicit_32_33 = sum(
        (r["core_nopat"] - r["core_invested"] + r["core_deferred_tax"]) / (1 + rate_p) ** t
        for t, r in enumerate(rows[5:], 1)
    )
    profit = rows[-1]["core_nopat"]
    earned = core_return(rows, policy)
    explicit_mult, residual_mult = tail_multipliers(
        path, rows, rate_p, term_r, prior_returns, policy
    )
    tax_tail = (1 - BETS_SHARE) * tax_tail_pv(rows, rate_p)
    explicit = explicit_32_33 + (profit * explicit_mult + tax_tail) / (1 + rate_p) ** 2
    residual = profit * residual_mult / (1 + rate_p) ** 2
    liquidity = closing["cash"] - RESERVE
    stakes_fy31 = stakes_fy31_value(
        path.state,
        closing["stake_liq_used"],
        stakes_scale=stakes_scale,
        bear_recovery=bear_recovery,
        bear_uncorr=bear_uncorr,
    )
    waymo_fy31 = waymo_value_fy31(waymo_state_multiplier(path.state, bear_uncorr)) - 2.0 / (
        1 + rate_p
    )
    return dict(
        earned=earned,
        explicit=explicit / shares,
        residual=residual / shares,
        liquidity=liquidity / shares,
        stakes=stakes_fy31 / shares,
        waymo=waymo_fy31 / shares,
        price=(explicit + residual + liquidity + stakes_fy31 + waymo_fy31) / shares,
    )


def forecast(
    path: Path,
    *,
    max_net_debt_ebitda: float = MAX_NET_DEBT_EBITDA,
    allow_stake_sale: bool = True,
    price: float = 1.0,
    hours: float = 0.0,
    product_margin: float = PRODUCT_MARGIN,
    cost_ratio: float = PRODUCT_COST_RATIO,
    server_life: int = SERVER_LIFE,
    yield_series: Series | None = None,
    **options: Unpack[Sensitivities],
) -> list[dict[str, float]]:
    """Annual operating and funding forecast with self-consistent equity pricing."""
    guess = 600.0 if path.state == "bull" else (350.0 if path.state == "base" else 120.0)
    rows: list[dict[str, float]] = []
    for _ in range(150):
        rows = _simulate_funding(
            path,
            guess,
            max_net_debt_ebitda=max_net_debt_ebitda,
            allow_stake_sale=allow_stake_sale,
            price=price,
            hours=hours,
            product_margin=product_margin,
            cost_ratio=cost_ratio,
            server_life=server_life,
            yield_series=yield_series,
            wacc=options.get("wacc", WACC),
            stakes_scale=options.get("stakes_scale", 1.0),
            bear_recovery=options.get("bear_recovery", 0.5),
            bear_uncorr=options.get("bear_uncorr", BEAR_UNCORR_RECOVERY),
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
    discount_rate: float | None = None,
    terminal_rate: float | None = None,
    policy: Continuation = POLICY,
    bear_recovery: float = 0.5,
    bear_uncorr: float = BEAR_UNCORR_RECOVERY,
    stakes_scale: float = 1.0,
) -> float:
    """FY26-close value at operating rates, with optional perpetual rate sensitivity."""
    rate_p = path_wacc(path.state) if discount_rate is None else discount_rate
    sim = forecast(path, policy=policy, terminal_rate=terminal_rate) if rows is None else rows
    pv_27_33 = sum(
        (r["core_nopat"] - r["core_invested"] + r["core_deferred_tax"] - path.guarantee_calls[i])
        / (1 + rate_p) ** (i + 1)
        for i, r in enumerate(sim)
    )
    profit = sim[-1]["core_nopat"]
    exp_m, res_m = tail_multipliers(path, sim, rate_p, terminal_rate, policy=policy)
    tax_tail = (1 - BETS_SHARE) * tax_tail_pv(sim, rate_p)
    pv_34_on = (profit * (exp_m + res_m) + tax_tail) / (1 + rate_p) ** 7
    if path.state == "bull":
        stakes_0 = stakes_scale * (
            ANTHROPIC * ((1 + BULL_ANTHROPIC_CAGR) / (1 + rate_p)) ** 5 + UNCORRELATED_STAKES
        )
    elif path.state == "base":
        stakes_0 = stakes_scale * STAKES
    else:
        stakes_0 = (
            stakes_scale
            * (ANTHROPIC * bear_recovery + UNCORRELATED_STAKES * bear_uncorr)
            / (1 + rate_p) ** 5
        )
    rem_bets_0 = -sum(2.0 / (1 + rate_p) ** t for t in range(1, 7))
    waymo_0 = (
        waymo_value_fy26(waymo_state_multiplier(path.state, bear_uncorr)) + rem_bets_0 - WAYMO_CASH
    )
    return (pv_27_33 + pv_34_on + NET_CASH - RESERVE + stakes_0 + waymo_0) / SHARES


def scenarios(
    *,
    product_margin: float = PRODUCT_MARGIN,
    cost_ratio: float = PRODUCT_COST_RATIO,
    server_life: int = SERVER_LIFE,
    yield_series: Series | None = None,
    **options: Unpack[Sensitivities],
) -> dict[str, dict[str, float]]:
    """Preserve the probability-weighted path prices when grouping for the dashboard."""
    result = {}
    for state in FADE:
        paths = [p for p in PATHS if p.state == state]
        weight = sum(p.weight for p in paths)
        totals: dict[str, float] = {}
        for path in paths:
            rows = forecast(
                path,
                product_margin=product_margin,
                cost_ratio=cost_ratio,
                server_life=server_life,
                yield_series=yield_series,
                **options,
            )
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
    gw_adds, other = delayed_spend(years)
    path = replace(EROSION, ai_gw_adds=gw_adds, non_ai_capex=other)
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
                "spendingStress": [spending_stress(n) for n in range(4)],
            },
            indent=2,
        )
    )
