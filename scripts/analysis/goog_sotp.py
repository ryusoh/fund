"""December 2026 GOOG sum of the parts and bridge to the seven-path model.

Run python -m scripts.analysis.goog_sotp. USD billions except per-share values.
"""

from __future__ import annotations

import json

from scripts.analysis import goog_cash_flows as cash

HURDLE = cash.WACC
BENCHMARK = cash.BENCHMARK
DIVIDEND_YIELD = cash.DIVIDEND_YIELD
WAYMO_CASH = cash.WAYMO_CASH
# FY26 D&A, incremental D&A/capex/deferred-tax, and non-product working capital.
# Capital shares apply to group spending. Delivered systems use working capital only.
ALLOCATION = {
    "Search": (0.39, 0.31, 0.20),
    "YouTube": (0.12, 0.04, 0.06),
    "Network": (0.01, 0.01, 0.01),
    "Platforms and devices": (0.05, 0.02, 0.12),
    "Cloud services": (cash.CLOUD_LEGACY_SHARE, cash.CLOUD_CAPITAL_SHARE, 0.60),
    "TPU systems": (0.0, 0.0, 0.0),
    "Shared AI and corporate": (0.07, 0.08, 0.0),
    "Other Bets": (cash.BETS_SHARE, cash.BETS_SHARE, cash.BETS_SHARE),
}
Row = dict[str, float]


def central_paths() -> list[tuple[float, cash.Path]]:
    paths = [p for p in cash.PATHS if p.state == "base"]
    total = sum(p.weight for p in paths)
    return [(p.weight / total, p) for p in paths]


def split_year(row: Row) -> dict[str, Row]:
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
    # Preserve standalone Search profit. Scale the residual Services businesses only.
    margins = {"YouTube": 0.26, "Network": 0.12, "Platforms and devices": 0.23}
    weights = {k: sales[k] * m for k, m in margins.items()}
    scale = (row["google_services_profit"] - row["search_profit"]) / sum(weights.values())
    contributions = {
        "Search": row["search_profit"],
        **{k: scale * weight for k, weight in weights.items()},
        "Cloud services": row["cloud_services_profit"],
        "TPU systems": row["systems_profit"],
        "Shared AI and corporate": -row["corporate"],
        "Other Bets": -row["bets_loss"],
    }
    other_wc = row["other_wc"]
    after_tax = 1 - cash.TAX_RATE
    parts = {}
    for name, (legacy, capital, working) in ALLOCATION.items():
        da = 32.0 * legacy + (row["da"] - 32.0) * capital
        capex = row["capex"] * capital
        deferred_tax = row["deferred_tax"] * capital
        wc = row["wc"] - other_wc if name == "TPU systems" else other_wc * working
        ebit = contributions[name] - da
        nopat = after_tax * ebit
        parts[name] = dict(
            sales=sales[name],
            da=da,
            capex=capex,
            deferred_tax=deferred_tax,
            wc=wc,
            ebit=ebit,
            nopat=nopat,
            fcff=nopat + da - capex - wc + deferred_tax,
        )
    return parts


def central_years() -> list[dict[str, Row]]:
    """Split each central path (independent plan and demand) after physical capacity and TPU cost."""
    years: list[dict[str, Row]] = []
    for weight, path in central_paths():
        rows = cash.forecast(path)
        for i, row in enumerate(rows):
            if i == len(years):
                years.append({})
            for name, fields in split_year(row).items():
                result = years[i].setdefault(name, {})
                for key, value in fields.items():
                    result[key] = result.get(key, 0.0) + weight * value
    return years


def central_earned_roic() -> float:
    """Weighted FY26-33 Core incremental ROIC across the four central paths."""
    return sum(
        weight * cash.exit_components(path, cash.forecast(path))["earned"]
        for weight, path in central_paths()
    )


def waymo_value() -> float:
    """Attributable FY35 equity less FY29 parent funding, discounted at 12%."""
    return cash.waymo_value_fy26()


def path_pv(path: cash.Path, rate: float) -> dict[str, Row]:
    """Value each business using its path's funded FY34 earnings and subsequent fade."""
    rows = cash.forecast(path)
    years = [split_year(row) for row in rows]
    core_mult = sum(cash.tail_multipliers(path, rows, rate)) / (1 + rate) ** len(years)
    parts = {}
    runoff = cash.tax_tail_pv(rows, rate) / (1 + rate) ** len(years)
    for name, (_, capital, _) in ALLOCATION.items():
        flows = sum(year[name]["fcff"] / (1 + rate) ** t for t, year in enumerate(years, 1))
        flows += runoff * capital
        # The consolidated Bets counterfactual is excluded from common equity.
        mult = 1.0 / rate / (1 + rate) ** len(years) if name == "Other Bets" else core_mult
        residual = years[-1][name]["nopat"] * mult
        parts[name] = dict(explicit=flows, residual=residual, value=flows + residual)
    return parts


def segment_pv(rate: float) -> dict[str, Row]:
    """Apply the nonlinear return cap before weighting the four central paths."""
    values = [(weight, path_pv(path, rate)) for weight, path in central_paths()]
    return {
        name: {
            k: sum(w * parts[name][k] for w, parts in values)
            for k in ("explicit", "residual", "value")
        }
        for name in ALLOCATION
    }


def equity(parts: dict[str, Row], rate: float) -> Row:
    """Replace consolidated Other Bets cash flows with standalone Waymo and remaining Bets."""
    return {
        "core": sum(p["value"] for name, p in parts.items() if name != "Other Bets"),
        "net_cash": cash.NET_CASH - cash.RESERVE - WAYMO_CASH,
        "anthropic": cash.ANTHROPIC,
        "spacex": cash.SPACEX,
        "other_marketable_eq": cash.OTHER_MARKETABLE_EQ,
        "waymo": waymo_value(),
        "remaining_bets": -sum(2.0 / (1 + rate) ** t for t in range(1, 7)),
    }


def bridge() -> Row:
    """Separate changes in cash flows, scenario weights and the five-year rate."""
    sotp_85 = sum(equity(segment_pv(0.085), 0.085).values()) / cash.SHARES
    sotp_wacc = sum(equity(segment_pv(cash.WACC), cash.WACC).values()) / cash.SHARES
    sotp_10 = sum(equity(segment_pv(0.10), 0.10).values()) / cash.SHARES

    central_wacc_dcf = sum(
        weight * cash.direct_operating_dcf(path, discount_rate=cash.WACC)
        for weight, path in central_paths()
    )
    all_paths_wacc_dcf = sum(p.weight * cash.direct_operating_dcf(p) for p in cash.PATHS)

    discount = (1 + BENCHMARK) ** 5
    central_exit = sum(
        weight * cash.exit_components(path, cash.forecast(path))["price"]
        for weight, path in central_paths()
    )
    central_5y_ex_div = central_exit / discount
    central_canonical = central_5y_ex_div * (1 + DIVIDEND_YIELD) ** 5
    proceeds = (
        sum(r["prob"] * r["price"] for r in cash.scenarios().values()) * (1 + DIVIDEND_YIELD) ** 5
    )
    uniform_wacc = proceeds / (1 + cash.WACC) ** 5
    five_year_wacc = sum(
        row["prob"] * row["price"] * ((1 + DIVIDEND_YIELD) / (1 + cash.path_wacc(state))) ** 5
        for state, row in cash.scenarios().items()
    )
    canonical = proceeds / discount
    return {
        "sotp_85pct": sotp_85,
        "sotp_wacc": sotp_wacc,
        "sotp_10pct": sotp_10,
        "central_wacc_dcf": central_wacc_dcf,
        "all_paths_wacc_dcf": all_paths_wacc_dcf,
        "central_5y_ex_div": central_5y_ex_div,
        "central_canonical": central_canonical,
        "proceeds": proceeds,
        "five_year_wacc": five_year_wacc,
        "cash_flow_effect": five_year_wacc - all_paths_wacc_dcf,
        "uniform_wacc": uniform_wacc,
        "spread_effect": uniform_wacc - five_year_wacc,
        "rate_effect": canonical - uniform_wacc,
        "canonical": canonical,
    }


if __name__ == "__main__":
    forecast = central_years()
    values = segment_pv(HURDLE)
    print(
        json.dumps(
            dict(
                earned_roic=central_earned_roic(),
                parts=values,
                equity=equity(values, HURDLE),
                bridge=bridge(),
                annual=dict(enumerate(forecast, 2027)),
            ),
            indent=2,
        )
    )
