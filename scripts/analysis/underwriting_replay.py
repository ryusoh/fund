"""Dated, retrospective price controls for December-year USD operating issuers."""

from __future__ import annotations

import math
from calendar import monthrange
from datetime import date
from urllib.parse import urlparse

from scripts.analysis.underwriting import amount, need, rates, slope
from scripts.analysis.valuation_consensus import Row


def _evidence(item: Row, cutoff: date) -> date:
    published = date.fromisoformat(item["available"])
    link = urlparse(item["source"])
    need(
        link.scheme == "https" and bool(link.hostname and link.path.strip("/")),
        "missing replay source",
    )
    need(published <= cutoff, "future replay evidence")
    return published


def _curve(spec: Row, close: date, cap: float, cash: float) -> list[float]:
    seen = _evidence(spec, close)
    need(seen < close and date.fromisoformat(spec["through"]) <= seen, "unlagged rates")
    for series in [spec, *spec["peers"]]:
        for key in ("betaThrough", "rateThrough", "reported", "quarter"):
            if key in series:
                need(date.fromisoformat(series[key]) <= seen, "unavailable observation")
    for peer in spec["peers"]:
        need(date.fromisoformat(peer["through"]) <= _evidence(peer, seen), "future peer")
    for pair in spec["pairs"]:
        need(pair["year"] < _evidence(pair, seen).year, "unpublished year")
    return rates(dict(spec, cashFraction=cash / cap, betaYears=7, rateYears=5), close.year, 10)


def _value(facts: Row, curve: list[float], stub: float, *, lag: int = 0) -> float:
    """Project operating cash from last annual fundamentals without target prices."""
    sales = amount(facts["sales"], 1)
    growth = min(0.15, max(0.025, sales / amount(facts["priorSales"], 1) - 1))
    nopat = amount(facts["ebit"], 1) * 0.79
    value = amount(facts["netCash"], -math.inf)
    discount = 1.0
    for i in range(len(curve)):
        g = slope(growth, 0.025, i, 9)
        nopat *= 1 + g
        if i == 0:
            flow = (
                nopat
                + amount(facts["da"])
                - amount(facts["guidance"]["value"])
                - amount(facts["wc"], -math.inf)
            )
        else:
            flow = nopat * (1 - g / slope(0.20, 0.12, i, 9))
        if i < lag:
            # Completed fiscal years before close remain in cash without discounting.
            value += flow
            continue
        rate = curve[i - lag]
        if i == lag:
            # Interim changes remain in cash until the first fiscal close after `close`.
            value += flow * (1 - stub)
            discount /= (1 + rate) ** stub
            value += flow * discount * stub
        else:
            discount /= 1 + rate
            value += flow * discount
    need(curve[-1] > 0.025, "nonpositive terminal spread")
    value += discount * nopat * 1.025 * (1 - 0.025 / 0.12) / (curve[-1] - 0.025)
    return amount(value, 1) / amount(facts["shares"], 1)


def _fiscal_close(year: int, fiscal_end_month: int) -> date:
    return date(year, fiscal_end_month, monthrange(year, fiscal_end_month)[1])


def _next_fiscal_close(close: date, fiscal_end_month: int) -> date:
    candidate = _fiscal_close(close.year, fiscal_end_month)
    return candidate if close <= candidate else _fiscal_close(close.year + 1, fiscal_end_month)


def reconstructed_price(row: Row, symbol: str, *, fiscal_end_month: int = 12) -> Row:
    """Keep lagged valuation inputs separate from the observed comparison close."""
    need(type(fiscal_end_month) is int and 1 <= fiscal_end_month <= 12, "invalid fiscal year-end")
    close = date.fromisoformat(row["close"])
    last = monthrange(close.year, close.month)[1]
    need(close.month % 3 == 0 and last - close.day <= 4, "expected quarterly close")
    next_close = _next_fiscal_close(close, fiscal_end_month)
    expected_year = next_close.year - 1
    f = row["facts"]
    lag = expected_year - f["year"]
    last_fy_end = _fiscal_close(expected_year, fiscal_end_month)
    pre_filing = fiscal_end_month != 12 and 0 < (close - last_fy_end).days <= 90
    need(
        f["symbol"] == symbol and (lag == 0 or (lag == 1 and pre_filing)),
        "wrong issuer or fiscal year",
    )
    fy_end = _fiscal_close(f["year"], fiscal_end_month)
    filed = _evidence(f, close)
    need(fy_end < filed < close, "invalid filing date")
    guide_filed = _evidence(f["guidance"], close)
    need(fy_end < guide_filed < close, "invalid guidance date")
    cap = row["capitalization"]
    need(_evidence(cap, close) < close, "unlagged capitalization")
    spec = row["rates"]
    need(all(p["symbol"].upper() != symbol.upper() for p in spec["peers"]), "issuer in peers")
    curve = _curve(spec, close, amount(cap["value"], 1), f["netCash"])
    stub = (next_close - close).days / 365.2425
    eps, peer, quote = row["earnings"], row["peer"], row["quote"]
    need(_evidence(eps, close) < close and _evidence(peer, close) <= close, "invalid control date")
    need(
        peer["symbol"].upper() != symbol.upper() and _evidence(quote, close) == close,
        "invalid quote or peer",
    )
    for control in (eps, peer):
        for release in control.get("quarters", []):
            need(date.fromisoformat(release["date"]) < close, "future earnings")
    if "asOf" in cap:
        need(date.fromisoformat(cap["asOf"]) <= date.fromisoformat(cap["available"]), "future cap")
    earnings = amount(eps["value"], 1e-12)
    growth = amount(f["sales"], 1) / amount(f["priorSales"], 1) - 1
    return dict(
        close=row["close"],
        eps=earnings,
        price=amount(quote["value"], 1e-12),
        growth=growth,
        regime="expansion" if growth >= 0.15 else "moderate",
        estimates=dict(
            curve=_value(f, curve, stub, lag=lag),
            flat=_value(f, [0.1] * 10, stub, lag=lag),
            peer=amount(peer["value"], 1e-12) * earnings,
            prior=20 * amount(f["eps"], 1e-12),
        ),
    )


def reconstruct(
    panel: Row, symbol: str, through: str, *, fiscal_end_month: int | None = None
) -> list[Row]:
    """Rebuild a contiguous, independently sourced panel from original releases."""
    need(
        panel["method"] == "annual-v1" and panel["basis"] == "USD-split-adjusted",
        "invalid replay basis",
    )
    need(date.fromisoformat(panel["builtOn"]) >= date.fromisoformat(through), "invalid build date")
    month = panel.get("fiscalEndMonth", 12) if fiscal_end_month is None else fiscal_end_month
    need(type(month) is int and 1 <= month <= 12, "invalid fiscal year-end")
    result = []
    annual: dict[int, Row] = {}
    previous = None
    for row in panel["quarters"]:
        close = date.fromisoformat(row["close"])
        need(close <= date.fromisoformat(through), "future close")
        index = close.year * 4 + close.month // 3
        need(previous is None or index == previous + 1, "nonconsecutive replay")
        fy = row["facts"]["year"]
        need(annual.setdefault(fy, row["facts"]) == row["facts"], "annual release changed")
        result.append(reconstructed_price(row, symbol, fiscal_end_month=month))
        previous = index
    need(len(result) >= 2, "insufficient replay")
    end = date.fromisoformat(through)
    need(previous == end.year * 4 + (end.month - 1) // 3, "stale replay")
    return result
