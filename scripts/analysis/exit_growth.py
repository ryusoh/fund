"""Advisory growth implied by an exit multiple. No input to pricing or approval."""

from __future__ import annotations

import math
from datetime import date

from scripts.analysis.anet_exit import ANET
from scripts.analysis.kelly_math import _resolve_balance_adjustments
from scripts.analysis.scenario_math import (
    _pick_override_or_market,
    _resolve_scenario_terminal_eps,
    is_retired_scenario,
)
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_freshness import recent

YEARS = 10
REQUIRED = 0.105
CONVERSION = 0.90
PERPETUAL = 0.03
HIGH = 0.15
CONTEXT_MIN = 0.10
SPREAD = 0.05
CASES = ("bear", "base", "bull")


def multiple(growth: float) -> float:
    """Work back from the mature perpetuity to the exit, starting with one dollar of EPS."""
    value = CONVERSION * (1 + PERPETUAL) / (REQUIRED - PERPETUAL)
    for _ in range(YEARS):
        value = (value + CONVERSION) * (1 + growth) / (1 + REQUIRED)
    return value


def implied(pe: float) -> float:
    if not number(pe) or pe <= 0:
        raise ValueError("need a positive multiple")
    high = 1.0
    while multiple(high) < pe:
        high *= 2
    low = -1.0
    for _ in range(64):
        mid = (low + high) / 2
        if multiple(mid) < pe:
            low = mid
        else:
            high = mid
    return (low + high) / 2


# Dated denominators for assets embedded in the approved thesis multiples.
# ANET FY2033, docs/thesis/ANET.md §5.2. PDD FY2031, docs/thesis/PDD.md §4.
# PDD balances and after-tax operating earnings are both RMB billions.
_ANET = {
    "bear": (21.91299, 5.701363),
    "base": (27.63532, 14.507829),
    "bull": (32.24734, 18.553393),
}
_PDD = {
    "bear": (12.109, 6.719638, 274.63, 69.8312),
    "base": (17.815, 14.265537, 939.01, 143.4676),
    "bull": (17.99, 19.440926, 1074.50, 192.9072),
}


def _components(symbol: str, case: str, terminal: float) -> tuple[float, float, Row]:
    if symbol == "ANET":
        pe, eps = _ANET[case]
        return pe, eps, {"cash": ANET[case][0]}
    if symbol == "GOOG":
        from scripts.analysis.goog_cash_flows import scenarios

        row = scenarios()[case]
        return row["exitPe"], row["eps"], {k: row[k] for k in ("liquidity", "stakes", "waymo")}
    pe, eps, funds, earnings = _PDD[case]
    return pe, eps, {"accessibleFunds": terminal * (funds / earnings)}


def _assets(config: Row, scenario: Row, today: date, pe: float) -> Row:
    """Express only explicitly embedded balances in P/E turns on the matched earnings path."""
    prefs = config["model"]["preferences"]
    market = config.get("market", {})
    separate = "exitCashPerShare" in scenario["valuation"] or prefs.get("cashHaircut")
    symbol = config["symbol"]
    if config.get("refresh", {}).get("eventHold") or symbol == "MRVL":
        return {"gap": "event payoff without a cash split"}
    if symbol not in ("ANET", "GOOG", "PDD"):
        return dict(basis="separateCash" if separate else "asStated", assetTurns=0.0)
    years = prefs.get("horizon")
    overrides = prefs.get("overrides", {})
    vintage = "2026-12-25" if symbol == "GOOG" else "2026-12-24"
    if (
        separate
        or years != (7 if symbol == "ANET" else 5)
        or market.get("currency") != "USD"
        or overrides.get("epsAsOf") != vintage
        or today < date.fromisoformat(vintage)
    ):
        return {"gap": "embedded asset basis changed or unavailable"}
    eps = _pick_override_or_market(overrides, "eps", market.get("eps"))
    growth = scenario["growth"]
    terminal = _resolve_scenario_terminal_eps(eps, growth, growth["epsCagr"], years)
    adjustment = _resolve_balance_adjustments(prefs, market, years)
    if terminal is None or not adjustment:
        return {"gap": "invalid terminal EPS or dilution"}
    terminal /= adjustment[0]
    expected_pe, expected_eps, components = _components(symbol, scenario["id"], terminal)
    if not (
        math.isclose(terminal, expected_eps, abs_tol=1e-6)
        and math.isclose(pe, expected_pe, abs_tol=1e-6)
        and all(number(v) for v in components.values())
    ):
        return {"gap": "embedded assets no longer match exit earnings or P/E"}
    return dict(
        basis="embedded",
        epsAsOf=vintage,
        terminalEps=terminal,
        assetsPerShare=components,
        assetTurns=sum(components.values()) / terminal,
    )


def _check(pe: float, anchors: Row, late: float | None) -> Row:
    g = implied(pe)
    comparison: Row = dict(
        lateEpsGrowth=late, **{k: anchors.get(k) for k in ("salesGrowth", "capacity")}
    )
    above = [k for k, v in comparison.items() if number(v) and g + 1e-12 >= v + SPREAD]
    high = g + 1e-12 >= HIGH
    divergence = g + 1e-12 >= CONTEXT_MIN and len(above) >= 2
    return dict(
        impliedGrowth=g,
        highGrowth=high,
        above=above,
        contextFlag=divergence,
        flag=high or divergence,
    )


def _case(config: Row, scenario: Row, today: date, anchors: Row) -> Row:
    pe = scenario["valuation"]["exitPe"]
    raw: Row = dict(statedPe=pe, rawGrowth=implied(pe))
    if is_retired_scenario(scenario):
        return dict(raw, gap="retired scenario")
    prefs = config["model"]["preferences"]
    if "fundSnapshot" in prefs:
        return dict(raw, gap="fund multiple")
    assets = _assets(config, scenario, today, pe)
    if "gap" in assets:
        return raw | assets
    operating = pe - assets["assetTurns"]
    if not 0 < operating <= pe:
        return dict(raw, gap="invalid asset-adjusted P/E")
    late = scenario.get("growth", {}).get("epsCagr")
    dilution = prefs.get("dilutionRate") or 0
    late = (
        (1 + late) / (1 + dilution) - 1
        if number(late) and number(dilution) and 0 <= dilution < 1
        else None
    )
    return dict(
        raw, **assets, operatingPe=operating, lateEpsGrowth=late, **_check(operating, anchors, late)
    )


def report(config: Row, today: date, exit_range: Row, anchors: Row | None = None) -> Row:
    """Report all published cases, even on hold. Recentered multiples have no asset allocation."""
    if anchors is None:
        estimates = config.get("refresh", {}).get("estimates", {})
        anchors = estimates.get("postExitGrowth", {}).get("anchors", {})
    if not isinstance(anchors, dict) or not recent(anchors.get("filed"), today, 400):
        anchors = {}
    selected: Row = {}
    mechanical: Row = {}
    for case in CASES:
        try:
            matches = [s for s in config.get("scenarios", []) if s["id"] == case]
            if len(matches) != 1:
                selected[case] = {"gap": "missing or duplicate scenario"}
                continue
            row = selected[case] = _case(config, matches[0], today, anchors)
            pe = exit_range.get("recentered", {}).get(case)
            if number(pe) and pe > 0:
                mechanical[case] = dict(pe=pe, **_check(pe, anchors, row.get("lateEpsGrowth")))
        except (KeyError, ValueError, TypeError, ArithmeticError, AttributeError):
            selected[case] = {"gap": "unavailable scenario inputs"}
    return dict(
        advisory=True,
        assumptions=dict(
            years=YEARS,
            requiredReturn=REQUIRED,
            cashConversion=CONVERSION,
            perpetualGrowth=PERPETUAL,
            highGrowth=HIGH,
            contextMinimum=CONTEXT_MIN,
            spread=SPREAD,
        ),
        anchors=anchors,
        scenarios=selected,
        mechanicalUnadjusted=mechanical,
    )


def summary(symbol: str, report: Row) -> str:
    """One review-only row in the scheduled sync summary."""

    def cell(row: Row) -> str:
        if "impliedGrowth" not in row:
            return str(row.get("gap", "—"))
        rate = f"{row['impliedGrowth']:.2%}"
        if row.get("basis") == "embedded":
            rate = f"{row['rawGrowth']:.2%} → {rate}"
        return rate + (" (high)" if row["highGrowth"] else " (context)" if row["flag"] else "")

    cells = [cell(report["scenarios"][case]) for case in CASES]
    mechanical = report["mechanicalUnadjusted"]
    warnings = [case for case in CASES if mechanical.get(case, {}).get("flag")]
    return "| " + " | ".join([symbol, *cells, ", ".join(warnings) or "—"]) + " |"
