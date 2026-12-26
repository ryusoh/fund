"""December 2026 GOOG sum of the parts and bridge to the five-path model.

Run python -m scripts.analysis.goog_sotp. USD billions except per-share values.
"""

from __future__ import annotations

import json

from scripts.analysis import goog_cash_flows as cash

HURDLE = 0.09
BENCHMARK = cash.BENCHMARK
DIVIDEND_YIELD = cash.DIVIDEND_YIELD
WAYMO_CASH = cash.WAYMO_CASH
# FY26 D&A, incremental D&A and capex, and non-product working capital.
# Reallocate 8pp of AI data-center capex from YouTube (9%->4%) and Platforms/Devices (5%->2%)
# to Cloud services (45%->53%) while keeping consolidated totals identical.
ALLOCATION = {
    "Search": (0.39, 0.31, 0.20),
    "YouTube": (0.12, 0.04, 0.06),
    "Network": (0.01, 0.01, 0.01),
    "Platforms and devices": (0.05, 0.02, 0.12),
    "Cloud services": (0.35, 0.53, 0.60),
    "TPU systems": (0.0, 0.0, 0.0),
    "Shared AI and corporate": (0.07, 0.08, 0.0),
    "Other Bets": (0.01, 0.01, 0.01),
}
Row = dict[str, float]


def central_paths() -> list[tuple[float, cash.Path]]:
    paths = [p for p in cash.PATHS if p.state == "base"]
    total = sum(p.weight for p in paths)
    return [(p.weight / total, p) for p in paths]


def split_year(row: Row, other_wc: float) -> dict[str, Row]:
    """Allocate the forecast's contribution profit, preserving consolidated economics."""
    subscriptions = row["consumer"] * 23.5 / 57.585
    sales = {
        "Search": row["search"],
        "YouTube": row["video"] + subscriptions,
        "Network": row["network"],
        "Platforms and devices": row["consumer"] - subscriptions,
        "Cloud services": row["ai"] + row["other"],
        "TPU systems": row["systems"],
        "Shared AI and corporate": 0.0,
        "Other Bets": row["bets"],
    }
    # Use relative pre-D&A margins within Google Services only, rescaled to Services profit.
    margins = {"Search": 0.54, "YouTube": 0.26, "Network": 0.12, "Platforms and devices": 0.23}
    weights = {k: sales[k] * m for k, m in margins.items()}
    scale = row["google_services_profit"] / sum(weights.values())
    contributions = {
        **{k: scale * weight for k, weight in weights.items()},
        "Cloud services": row["cloud_services_profit"],
        "TPU systems": row["systems_profit"],
        "Shared AI and corporate": -row["corporate"],
        "Other Bets": -row["bets_loss"],
    }
    parts = {}
    for name, (legacy, capital, working) in ALLOCATION.items():
        da = 32.0 * legacy + (row["da"] - 32.0) * capital
        capex = row["capex"] * capital
        wc = row["wc"] - other_wc if name == "TPU systems" else other_wc * working
        ebit = contributions[name] - da
        parts[name] = dict(
            sales=sales[name],
            da=da,
            capex=capex,
            wc=wc,
            ebit=ebit,
            nopat=0.80 * ebit,
            fcff=0.80 * ebit + da - capex - wc,
        )
    return parts


def central_years() -> list[dict[str, Row]]:
    """Split each central path (60% Build, 40% Restraint) after physical capacity and TPU cost."""
    years: list[dict[str, Row]] = []
    for weight, path in central_paths():
        rows = cash.forecast(path)
        for i, (row, wc) in enumerate(zip(rows, path.other_wc, strict=True)):
            if i == len(years):
                years.append({})
            for name, fields in split_year(row, wc).items():
                result = years[i].setdefault(name, {})
                for key, value in fields.items():
                    result[key] = result.get(key, 0.0) + weight * value
    return years


def central_earned_roic() -> float:
    """Weighted FY26-33 Core incremental ROIC across the two central paths."""
    return sum(
        weight * cash.exit_components(path, cash.forecast(path))["earned"]
        for weight, path in central_paths()
    )


def waymo_value() -> float:
    """Attributable FY35 equity less FY29 parent funding, discounted at 12%."""
    return cash.waymo_value_fy26()


def segment_pv(
    years: list[dict[str, Row]],
    rate: float,
    *,
    earned: float | None = None,
) -> dict[str, Row]:
    """End-FY26 value using the same linear post-FY33 fade multiplier across core lines.

    Linearity guarantees sum(core segment values) == consolidated core DCF exactly.
    """
    roic = central_earned_roic() if earned is None else earned
    exp_m, res_m = cash.post_fy33_multiplier("base", roic, discount_rate=rate)
    core_mult = (exp_m + res_m) / (1 + rate) ** len(years)
    bets_mult = 1.0 / rate / (1 + rate) ** len(years)
    parts = {}
    for name in ALLOCATION:
        flows = sum(year[name]["fcff"] / (1 + rate) ** t for t, year in enumerate(years, 1))
        mult = bets_mult if name == "Other Bets" else core_mult
        residual = years[-1][name]["nopat"] * mult
        parts[name] = dict(explicit=flows, residual=residual, value=flows + residual)
    return parts


def equity(parts: dict[str, Row], rate: float) -> Row:
    """Replace consolidated Other Bets cash flows with standalone Waymo and remaining Bets."""
    return {
        "core": sum(p["value"] for name, p in parts.items() if name != "Other Bets"),
        "net_cash": cash.NET_CASH - cash.RESERVE - WAYMO_CASH,
        "anthropic": cash.ANTHROPIC,
        "spacex": cash.SPACEX,
        "waymo": waymo_value(),
        "remaining_bets": -sum(2.0 / (1 + rate) ** t for t in range(1, 7)),
    }


def bridge(years: list[dict[str, Row]], rate: float = HURDLE) -> Row:
    """Cumulative dollars per share from 9% Central SOTP to 5-year canonical and Direct WACC DCF."""
    sotp_9 = sum(equity(segment_pv(years, rate), rate).values()) / cash.SHARES
    sotp_wacc = sum(equity(segment_pv(years, cash.WACC), cash.WACC).values()) / cash.SHARES

    # Direct single-rate WACC DCF across central paths vs all 5 paths (zero horizon wedge).
    central_wacc_dcf = sum(
        weight * cash.direct_operating_dcf(path, discount_rate=cash.WACC)
        for weight, path in central_paths()
    )
    all_paths_wacc_dcf = sum(
        p.weight * cash.direct_operating_dcf(p, discount_rate=cash.WACC) for p in cash.PATHS
    )

    discount = (1 + BENCHMARK) ** 5
    central_exit = sum(
        weight * cash.exit_components(path, cash.forecast(path))["price"]
        for weight, path in central_paths()
    )
    central_5y_ex_div = central_exit / discount
    central_canonical = central_5y_ex_div * (1 + DIVIDEND_YIELD) ** 5
    canonical = (
        sum(r["prob"] * r["price"] for r in cash.scenarios().values())
        * (1 + DIVIDEND_YIELD) ** 5
        / discount
    )
    return {
        "sotp_9pct": sotp_9,
        "sotp_wacc": sotp_wacc,
        "central_wacc_dcf": central_wacc_dcf,
        "all_paths_wacc_dcf": all_paths_wacc_dcf,
        "central_5y_ex_div": central_5y_ex_div,
        "central_canonical": central_canonical,
        "canonical": canonical,
    }


if __name__ == "__main__":
    forecast = central_years()
    values = segment_pv(forecast, HURDLE)
    print(
        json.dumps(
            dict(
                earned_roic=central_earned_roic(),
                parts=values,
                equity=equity(values, HURDLE),
                bridge=bridge(forecast),
                annual=dict(enumerate(forecast, 2027)),
            ),
            indent=2,
        )
    )
