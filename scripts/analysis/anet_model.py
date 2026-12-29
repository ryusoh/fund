"""ANET research model. All money and share counts in unscaled units."""

import csv
import math
from hashlib import sha256
from pathlib import Path
from statistics import median

from scripts.analysis.annual_plan import require
from scripts.analysis.valuation_consensus import Row

PANEL = Path(__file__).resolve().parents[2] / "valuation/forecast-eval/anet-ytd.csv"
PANEL_HASH = "6fe68b9a7310dfcfc88915e129ccbf7fc4dc3cd678d92788409ff53b05b6cbc9"
FLOWS = (
    "revenue",
    "gross_profit",
    "operating_income",
    "research",
    "income",
    "capex",
    "cash_from_operations",
)
RATE, GROWTH, RETURN = 0.10, 0.03, 0.25


def quarters(path: Path = PANEL) -> list[Row]:
    """Difference first-filed YTD totals. Both splits are unit changes only."""
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == PANEL_HASH, "ANET filing panel changed")
    out: list[Row] = []
    prev: Row = {}
    for i, r in enumerate(csv.DictReader(raw.decode().splitlines())):
        end = f"{2015+i//4}-" + ("03-31", "06-30", "09-30", "12-31")[i % 4]
        require(
            r["end"] == end and end < r["filed"] and (not out or out[-1]["filed"] < r["filed"]),
            "Invalid filing order",
        )
        if i % 4 == 0:
            prev = {}
        q: Row = {k: int(r[k]) - int(prev.get(k, 0)) for k in FLOWS}
        q["commercial"] = q["gross_profit"] - q["operating_income"] - q["research"]
        split = 16 if end < "2021-11-18" else 4 if end < "2024-12-04" else 1
        q.update(
            end=end,
            filed=r["filed"],
            accession=r["accession"],
            cash=int(r["cash"]) + int(r["securities"]),
            shares=int(r["shares"]) * split,
        )
        require(
            min(q[k] for k in ("revenue", "commercial", "research", "shares")) > 0, "Invalid filing"
        )
        out.append(q)
        prev = r
    return out


def annual(rows: list[Row]) -> Row:
    require(len(rows) == 4, "Incomplete year")
    return {k: sum(r[k] for r in rows) for k in (*FLOWS, "commercial")}


def packet(rows: list[Row], cutoff: str) -> Row:
    require(
        len(rows) == 20 and all(r["filed"] <= cutoff for r in rows), "Incomplete or future inputs"
    )
    return dict(annual=[annual(rows[i : i + 4]) for i in range(0, 20, 4)], quarters=rows[-8:])


def operating(p: Row) -> Row:
    """Separate demand, R&D commitments and residual selling/admin expenses."""
    q = p["quarters"]
    start = p["annual"][-1]

    def factor(key: str) -> float:
        return float(median(q[i][key] / q[i - 4][key] for i in range(4, 8)))

    first = factor("revenue")
    second = math.sqrt(first * (start["revenue"] / p["annual"][-4]["revenue"]) ** (1 / 3))
    sales = [start["revenue"] * first, start["revenue"] * first * second]
    gm = start["gross_profit"] / start["revenue"]
    expenses = []
    for key in ("research", "commercial"):
        rate = factor(key)
        amount = start[key] * rate
        expenses.append([amount, amount * (rate + second) / 2])
    profit = [s * gm - expenses[0][j] - expenses[1][j] for j, s in enumerate(sales)]
    return dict(
        sales=sales, profit=profit, research=expenses[0], commercial=expenses[1], grossMargin=gm
    )


def path(estimate: Row) -> list[Row]:
    """Hold year-two operating margin through a five-year demand fade."""
    a, b = estimate["sales"]
    levels = [a, b]
    for i in range(1, 6):
        levels.append(levels[-1] * (1 + (b / a - 1) * (1 - i / 5) + GROWTH * i / 5))
    margins = [v / s for v, s in zip(estimate["profit"], (a, b), strict=True)]
    return [dict(sales=s, margin=margins[min(i, 1)]) for i, s in enumerate(levels)]


def terminal_factor(rate: float, growth: float, roic: float) -> float:
    require(0 <= growth < min(rate, roic) and max(rate, roic) < 1, "Invalid terminal economics")
    return (1 + growth) * (1 - growth / roic) / (rate - growth)


def valuation(p: Row, levels: list[Row], rate: float = RATE, roic: float = RETURN) -> list[Row]:
    """Retain FCFF at zero yield. Discount only remaining operations at each mark."""
    latest = p["quarters"][-1]
    start = p["annual"][-1]
    require(
        len(levels) == 7 and all(r["sales"] > 0 and 0 < r["margin"] < 1 for r in levels),
        "Invalid seven-year path",
    )
    values = [
        dict(
            sales=start["revenue"],
            margin=start["operating_income"] / start["revenue"],
            cash=latest["cash"],
            flow=0,
        )
    ]
    for level in levels:
        sales = level["sales"]
        profit = sales * level["margin"] * 0.79
        flow = profit - (sales - values[-1]["sales"]) / 2
        values.append(dict(**level, nopat=profit, flow=flow, cash=values[-1]["cash"] + flow))
    require(min(v["cash"] for v in values) >= 0, "Financing required")
    ev = values[-1]["nopat"] * terminal_factor(rate, GROWTH, roic)
    for i in range(len(values) - 1, -1, -1):
        v = values[i]
        v.update(year=i, enterprise=ev, value=(ev + v["cash"]) / latest["shares"])
        ev = (ev + v["flow"]) / (1 + rate)
    return values


def reverse(
    p: Row, levels: list[Row], quote: float, hurdle: float, rate: float = RATE, roic: float = RETURN
) -> float | None:
    """Constant sales growth equating retained terminal wealth to the hurdle."""
    require(math.isfinite(quote) and quote > 0 and hurdle >= 0, "Invalid reverse inputs")
    target = quote * (1 + hurdle) ** len(levels)
    revenue = p["annual"][-1]["revenue"]

    def wealth(g: float) -> float:
        test = [
            dict(sales=revenue * (1 + g) ** j, margin=v["margin"]) for j, v in enumerate(levels, 1)
        ]
        return float(valuation(p, test, rate, roic)[-1]["value"])

    lo, hi = -0.15, 0.5
    if not wealth(lo) <= target <= wealth(hi):
        return None
    for _ in range(55):
        mid = (lo + hi) / 2
        if wealth(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
