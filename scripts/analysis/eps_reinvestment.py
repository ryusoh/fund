"""FY3–5 gross EPS factors relative to FY2, using chronological annual filings."""

from math import sqrt
from statistics import median

from scripts.analysis.valuation_consensus import Row, number


def _clip(x: float, low: float, high: float) -> float:
    return min(high, max(low, x))


def _income(row: Row) -> float | None:
    if number(row.get("operatingIncome")):
        return float(row["operatingIncome"])
    if number(row.get("operatingMargin")):
        return float(row["operatingMargin"] * row["revenue"])
    return None


def _funding(rows: list[Row], end: str | None) -> Row:
    if len(rows) < 3 or rows[-1].get("end") != end:
        return {}
    window = rows[-4:]
    a, b = (r.get("investedCapital", 0.0) for r in (window[0], window[-1]))
    if not (number(a) and number(b) and a > 0 and b > 1.05 * a):
        return {}
    profits = [v for row in window if (v := _income(row)) is not None]
    if len(profits) != len(window) or min(profits[:-1]) <= 0:
        return {}
    rate = _clip((b - a) / (0.79 * sum(profits[:-1])), 0, 1.5)
    incremental = _clip(0.79 * (profits[-1] - profits[0]) / (b - a), -0.15, 0.60)
    return dict(
        rate=rate, incrementalReturn=incremental, capacity=_clip(rate * incremental, -0.15, 0.40)
    )


def blend(
    growth: float, filings: list[Row], *, financial: bool = False, capital: list[Row] | None = None
) -> Row:
    """Equal log weights on bounded and per-share operating growth. Never blend EPS levels."""
    rows = filings[-5:]
    if financial or len(rows) < 2:
        return {"gap": "financial issuer" if financial else "short history"}
    last = rows[-1]
    steps = min(2, len(rows) - 1)
    sales = _clip((last["revenue"] / rows[-steps - 1]["revenue"]) ** (1 / steps) - 1, -0.15, 0.40)
    changes, incremental, dilution = [], [], []
    for prior, row in zip(rows, rows[1:], strict=False):
        delta = row["revenue"] - prior["revenue"]
        changes.append(delta / prior["revenue"])
        a, b = _income(prior), _income(row)
        if delta >= 0.05 * prior["revenue"] and a is not None and b is not None:
            incremental.append((b - a) / delta)
        shares, before = row.get("shares", 0.0), row.get("priorShares", 0.0)
        if number(shares) and number(before) and before > 0 and 0.5 <= shares / before <= 2:
            dilution.append(shares / before - 1)
    issue = _clip(median(dilution), -0.06, 0.10) if dilution else 0.0
    margin = (_income(last) or 0) / float(last["revenue"])
    slope = (
        (_clip(median(incremental), 0, 0.8) + margin) / 2 if incremental and margin > 0 else margin
    )
    funding = _funding(rows if capital is None else capital, last.get("end"))
    trend = median(changes)
    support = _clip(
        median([sales, trend, funding["capacity"]]) if funding else (sales + trend) / 2, -0.15, 0.40
    )

    def income(year: int) -> float:
        revenue = (1 + support) ** year
        if margin <= 0 or support <= 0:
            return revenue
        projected = (margin + slope * (revenue - 1)) / revenue
        return revenue * _clip(projected, 0.5 * margin, min(1, 1.5 * margin)) / margin

    operating = [income(2 + j) / income(2) / (1 + issue) ** j for j in (1, 2, 3)]
    return dict(
        factors=[sqrt((1 + growth) ** j * value) for j, value in enumerate(operating, 1)],
        operatingFactors=operating,
        years=len(rows),
        salesRate=sales,
        medianGrowth=trend,
        supportedSales=support,
        dilution=issue,
        shareYears=len(dilution),
        operatingMargin=margin if margin > 0 else None,
        incrementalMargin=slope if margin > 0 else None,
        funding=funding,
    )
