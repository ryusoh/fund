"""December 2026 GOOG sum of the parts and bridge to the five-path model.

Run python -m scripts.analysis.goog_sotp. USD billions except per-share values.
"""

from __future__ import annotations

import json

from scripts.analysis import goog_cash_flows as cash

HURDLE = 0.09
BENCHMARK = 0.065
DIVIDEND_YIELD = 0.003
WAYMO_CASH = 8.0
# FY26 D&A, incremental D&A and capex, and non-product working capital.
ALLOCATION = {
    "Search": (0.39, 0.31, 0.20),
    "YouTube": (0.12, 0.09, 0.06),
    "Network": (0.01, 0.01, 0.01),
    "Platforms and devices": (0.05, 0.05, 0.12),
    "Cloud services": (0.35, 0.45, 0.60),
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
    # Use the earlier SOTP margins as relative weights within Google Services only.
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
        da = 32 * legacy + (row["da"] - 32) * capital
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
    """Split each path after physical capacity, product cost and cash conversion."""
    years: list[dict[str, Row]] = []
    for weight, path in central_paths():
        rows = cash.forecast(path)
        if cash.exit_components(path, rows)["earned"] > cash.WACC:
            raise ValueError(
                "Revisit flat terminal cash flows when a central path earns its hurdle"
            )
        for i, (row, wc) in enumerate(zip(rows, path.other_wc, strict=True)):
            if i == len(years):
                years.append({})
            for name, fields in split_year(row, wc).items():
                result = years[i].setdefault(name, {})
                for key, value in fields.items():
                    result[key] = result.get(key, 0.0) + weight * value
    return years


def waymo_value() -> float:
    """Attributable FY35 equity less FY29 parent funding, discounted at 12%."""
    proceeds = 0.75 * (0.55 * 137.28 + 0.20 * 520)
    calls = 0.25 * 2 + 0.55 * 8 + 0.20 * 12
    return proceeds / 1.12**9 - calls / 1.12**3


def segment_pv(years: list[dict[str, Row]], rate: float) -> dict[str, Row]:
    """End-FY26 value. From FY34 replacement spending equals D&A and WC is flat."""
    parts = {}
    for name in ALLOCATION:
        flows = sum(year[name]["fcff"] / (1 + rate) ** t for t, year in enumerate(years, 1))
        residual = years[-1][name]["nopat"] / rate / (1 + rate) ** len(years)
        parts[name] = dict(explicit=flows, residual=residual, value=flows + residual)
    return parts


def equity(parts: dict[str, Row], rate: float) -> Row:
    """Replace the entire consolidated Bets stream with standalone present values."""
    return {
        "core": sum(p["value"] for name, p in parts.items() if name != "Other Bets"),
        "net_cash": cash.NET_CASH - cash.RESERVE - WAYMO_CASH,
        "anthropic": cash.ANTHROPIC,
        "spacex": cash.SPACEX,
        "waymo": waymo_value(),
        "remaining_bets": -sum(2 / (1 + rate) ** t for t in range(1, 7)),
    }


def bridge(years: list[dict[str, Row]], rate: float = HURDLE) -> Row:
    """Cumulative dollars per share, changing one valuation convention at a time."""
    parts = segment_pv(years, rate)
    opening = cash.NET_CASH - cash.RESERVE + cash.STAKES
    near = funded = diluted = 0.0
    discount = (1 + BENCHMARK) ** 5
    for weight, path in central_paths():
        rows = cash.forecast(path)
        exit_values = cash.exit_components(path, rows)
        closing = rows[4]
        future = (exit_values["explicit"] + exit_values["residual"]) * closing["shares"]
        near += weight * (
            sum(
                (r["nopat"] - r["invested"]) / (1 + BENCHMARK) ** t
                for t, r in enumerate(rows[:5], 1)
            )
            + future / discount
        )
        funded += weight * (future + closing["cash"] - cash.RESERVE + cash.STAKES) / discount
        diluted += weight * exit_values["price"] / discount
    deferred = opening + near + cash.STAKES * (1 / discount - 1)
    return {
        "sotp": sum(equity(parts, rate).values()) / cash.SHARES,
        "consolidated_bets": (sum(p["value"] for p in parts.values()) + opening) / cash.SHARES,
        "operating_rate": (sum(p["value"] for p in segment_pv(years, cash.WACC).values()) + opening)
        / cash.SHARES,
        "five_year_benchmark": (opening + near) / cash.SHARES,
        "stakes_at_exit": deferred / cash.SHARES,
        "closing_cash": funded / cash.SHARES,
        "closing_shares": diluted,
        "central": diluted * (1 + DIVIDEND_YIELD) ** 5,
        "canonical": sum(r["prob"] * r["price"] for r in cash.scenarios().values())
        * (1 + DIVIDEND_YIELD) ** 5
        / discount,
    }


if __name__ == "__main__":
    forecast = central_years()
    values = segment_pv(forecast, HURDLE)
    print(
        json.dumps(
            dict(
                parts=values,
                equity=equity(values, HURDLE),
                bridge=bridge(forecast),
                annual=dict(enumerate(forecast, 2027)),
            ),
            indent=2,
        )
    )
