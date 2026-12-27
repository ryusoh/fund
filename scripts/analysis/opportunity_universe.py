"""Private weekly bulk discovery. Only a bounded shortlist needs individual financials."""

import math
import re
from datetime import datetime
from statistics import median
from typing import Callable, Iterator

from scripts.analysis import opportunity_discovery as discovery
from scripts.analysis import screener
from scripts.analysis.opportunity_economics import reverse
from scripts.analysis.research_review import require
from scripts.analysis.valuation_learning import Row, _number

FLOOR = 250_000_000
CEILING = 10_000_000_000
PAGE = 250
NON_COMMON = re.compile(
    r"\b(funds?|preferred|warrants?|acquisition corp(?:oration)?|physical .+ trust|equity trust)\b",
    re.I,
)


def _pages() -> Iterator[list[Row]]:
    q = screener.yf.EquityQuery
    query = q(
        "and",
        [
            q("eq", ["region", "us"]),
            q("is-in", ["exchange", *discovery.VENUES]),
            q("btwn", ["intradaymarketcap", FLOOR, CEILING]),
        ],
    )
    total = None
    offset = 0
    while total is None or offset < total:
        page = screener.yf.screen(
            query, size=PAGE, offset=offset, sortField="intradaymarketcap", sortAsc=True
        )
        if total is None:
            total = page["total"]
            require(type(total) is int and 0 < total <= 10_000, "Invalid universe size")
        rows = page["quotes"]
        require(
            page["start"] == offset
            and total == page["total"]
            and page["count"] == len(rows) == min(PAGE, total - offset),
            "Incomplete universe page",
        )
        yield rows
        offset += len(rows)


def _row(symbol: str, info: Row, fetched: datetime) -> Row:
    mark, _ = discovery.observed(symbol, dict(info=info, fetched=fetched.isoformat()), fetched)
    require(info.get("exchange") in discovery.VENUES, "unsupported exchange")
    name = f"{info.get('longName','')} {info.get('shortName','')}"
    require("-P" not in symbol and not NON_COMMON.search(name), "security type review")
    cap = _number(info.get("marketCap")) or 0
    price = _number(info.get("regularMarketPrice")) or 0
    volume = _number(info.get("averageDailyVolume3Month")) or 0
    require(FLOOR <= cap <= CEILING, "missing or out-of-band size")
    adv = price * volume
    require(
        price > 0 and math.isfinite(adv) and adv >= 5_000_000,
        "missing price or insufficient liquidity",
    )
    high = _number(info.get("fiftyTwoWeekHigh")) or 0
    eps = (
        _number(info.get("epsTrailingTwelveMonths"))
        if info.get("financialCurrency") == "USD"
        else None
    )
    required = reverse(price, 5, 15)["0.4"]
    return dict(
        band="small" if cap < 2_000_000_000 else "mid",
        marketCap=cap,
        price=price,
        dollarVolume=adv,
        turnover=adv / cap,
        marketTime=mark.isoformat(),
        fetched=fetched.isoformat(),
        drawdown=price / high - 1 if high > 0 else None,
        trailingEps=eps,
        requiredEps40=required,
        requiredGrowth=(required / eps) ** 0.2 - 1 if eps and eps > 0 else None,
    )


def _pick(rows: Row, limit: int) -> Row:
    """Reserve a third of each group for drawdowns, including loss-making names."""
    value = sorted(
        (r["requiredGrowth"], s) for s, r in rows.items() if r["requiredGrowth"] is not None
    )
    picks = [s for _, s in value[: limit * 2 // 3]]
    falls = sorted(
        (r["drawdown"], s)
        for s, r in rows.items()
        if r["drawdown"] is not None and r["drawdown"] < 0 and s not in picks
    )
    picks.extend(s for _, s in falls[: limit - len(picks)])
    if len(picks) < limit:
        picks.extend(s for _, s in value[limit * 2 // 3 :] if s not in picks)
    return {s: rows[s] for s in picks[:limit]}


def _shortlist(rows: Row) -> Row:
    selected: Row = {}
    for band in ("small", "mid"):
        group = {s: r for s, r in rows.items() if r["band"] == band}
        if not group:
            continue
        cutoff = median(r["turnover"] for r in group.values())
        for row in group.values():
            row["lowerTurnover"] = row["turnover"] < cutoff
        for lower, limit in ((True, 12), (False, 8)):
            selected.update(
                _pick({s: r for s, r in group.items() if r["lowerTurnover"] == lower}, limit)
            )
    return selected


def scan(covered: set[str], clock: Callable[[], datetime]) -> Row:
    rows: Row = {}
    excluded: Row = {}
    for page in _pages():
        fetched = clock()
        for info in page:
            symbol = discovery.ticker(info["symbol"])
            require(symbol not in rows and symbol not in excluded, "Duplicate listing")
            try:
                require(symbol not in covered, "already covered")
                rows[symbol] = _row(symbol, info, fetched)
            except ValueError as exc:
                excluded[symbol] = str(exc)
    selected = _shortlist(rows)
    require(selected, "No usable bulk quotes")
    return dict(reported=len(rows) + len(excluded), rows=rows, excluded=excluded, selected=selected)
