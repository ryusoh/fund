"""Fiscal EPS targets and separate, point-in-time shadow estimates."""

from statistics import median, quantiles

from scripts.analysis.eps_reinvestment import blend
from scripts.analysis.valuation_consensus import Row, number


def bounded(first: float, second: float) -> float:
    if not all(number(x) and x > 0 for x in (first, second)):
        raise ValueError("need two positive EPS estimates")
    return min(0.30, max(-0.15, second / first - 1))


def _shadow(rate: float, filings: list[Row]) -> Row:
    """Chronological annual filings. Never substitute net margin for operating margin."""
    sales = [r["revenue"] for r in filings]
    changes = [b / a - 1 for a, b in zip(sales, sales[1:], strict=False)]
    if len(changes) < 2:
        return {"gap": "fewer than three annual filings"}
    trend, last = median(changes), changes[-1]
    margins = [r["operatingMargin"] for r in filings if number(r.get("operatingMargin"))]
    margin = filings[-1].get("operatingMargin")
    gap = margin - median(margins) if number(margin) and len(margins) >= 3 else None
    if (
        gap is not None
        and gap >= 0.05
        and changes[-2] - last >= 0.10
        and rate > 0
        and rate - last >= 0.05
    ):
        return dict(rule="peak", growth=rate - 0.05)
    if rate >= 0.20 and trend < 0.10 and (last < 0 or (gap is not None and gap <= -0.03)):
        return dict(rule="rebound", growth=rate - min(0.10, (rate - trend) / 2))
    if margin is None or not number(margin):
        return {"gap": "missing operating margin"}
    if margin > 0 and rate <= 0 and trend >= 0.05 and last > 0:
        return dict(rule="temporary", growth=rate + min(0.10, (trend - rate) / 2))
    cagr = (sales[-1] / sales[-3]) ** 0.5 - 1
    if margin > 0 and cagr >= 0.15 and min(last, trend) >= 0.10 and cagr - rate >= 0.05:
        return _expansion(filings, rate, cagr)
    return dict(rule="bounded", growth=rate)


def _expansion(filings: list[Row], rate: float, cagr: float) -> Row:
    latest = filings[-1]
    rpo = latest.get("remainingPerformanceObligation")
    if number(rpo) and rpo >= latest["revenue"] * 0.5:
        return dict(rule="expansion", growth=min(0.35, rate + min(0.05, (cagr - rate) / 2)))
    if len(filings) < 4:
        return {"gap": "missing expansion support"}
    prior = filings[-4]
    a, b = prior.get("investedCapital"), latest.get("investedCapital")
    if a is None or b is None or not all(number(v) for v in (a, b, prior.get("operatingMargin"))):
        return {"gap": "missing expansion support"}
    delta = (
        latest["revenue"] * latest["operatingMargin"] - prior["revenue"] * prior["operatingMargin"]
    )
    if a > 0 and b > 1.05 * a and 0.79 * delta / (b - a) >= 0.15:
        return dict(rule="expansion", growth=min(0.35, rate + min(0.05, (cagr - rate) / 2)))
    if not number(rpo):
        return {"gap": "missing expansion support"}
    return dict(rule="bounded", growth=rate)


def policy(quotes: list[Row], filings: list[Row], *, financial: bool = False) -> Row:
    """Consume only the reconciled, split-checked pair from the frozen reference."""
    first, second = quotes
    if any("gap" in q or not number(q.get("benchmark")) or q["benchmark"] <= 0 for q in quotes):
        return {"gap": "no eligible positive FY1 and FY2 pair"}
    if any(first[k] != second[k] for k in ("provider", "asOf")):
        return {"gap": "mixed consensus sources or vintages"}
    rate = bounded(first["benchmark"], second["benchmark"])
    model = blend(rate, filings, financial=financial)
    return dict(
        source="bounded" if "gap" in model else "reinvestment",
        reinvestment=model,
        growth=rate,
        anchor=second["benchmark"],
        shadow=_shadow(rate, filings),
    )


def default(plan: Row, horizon: int) -> tuple[float, str]:
    """Frozen pre-blend references retain their original bounded targets."""
    if plan.get("source") == "reinvestment":
        return plan["anchor"] * plan["reinvestment"]["factors"][horizon - 3], "reinvestment"
    return plan["anchor"] * (1 + plan["growth"]) ** (horizon - 2), "bounded"


def interval(residuals: list[float], target: float, anchor: float) -> Row:
    """One prior signed error per issuer in FY2 units, actual minus bounded."""
    n = len(residuals)
    if n < 30:
        return dict(issuers=n, gap="insufficient prior issuers")
    q = quantiles(residuals, n=10, method="inclusive")
    return dict(
        issuers=n, bear=target + anchor * min(0, q[0]), bull=target + anchor * max(0, q[-1])
    )


def comparisons(reference: Row, path: list[Row]) -> list[Row]:
    plan = reference["epsGrowth"]
    if "gap" in plan:
        return []
    rows = []
    for h, end in enumerate(reference["ends"][2:], 3):
        target = plan["anchor"] * (1 + plan["growth"]) ** (h - 2)
        residuals = reference.get("epsResiduals", {}).get(str(h), [])
        row = dict(
            end=end,
            horizon=h,
            benchmark=target,
            analyst=path[h - 1]["eps"],
            basis="gaap",
            source="bounded",
            interval=interval(residuals, target, plan["anchor"]),
        )
        if plan.get("source") == "reinvestment":
            row["reinvestment"] = default(plan, h)[0]
        if "growth" in plan["shadow"]:
            row["fundamental"] = plan["anchor"] * (1 + plan["shadow"]["growth"]) ** (h - 2)
        rows.append(row)
    return rows
