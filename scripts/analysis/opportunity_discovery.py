"""Supplement the public screen privately. Keep exclusions and source clocks for replay."""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from scripts.analysis import screener
from scripts.analysis.research_review import field, require
from scripts.analysis.valuation_learning import Row, _number
from scripts.utils.strict_json import loads

KINDS = {
    "spinOff",
    "indexDeletion",
    "forcedSale",
    "qualification",
    "capexCompletion",
    "earningsInflection",
    "repeatOrder",
    "international",
}
WEEK = timedelta(days=7)
VENUES = ("NMS", "NYQ", "NGM", "NCM", "ASE", "BTS")
LOT = 100_000  # Illustrative USD capacity test, never the account balance.


def ticker(value: str) -> str:
    require(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", value), "Invalid ticker")
    return value


def familiarity(analysis: Path, now: datetime) -> Row:
    """Freeze the existing public competence tier at entry for later calibration splits."""
    path = analysis / "anki_competence.json"
    if not path.exists():
        return {}
    raw = loads(path.read_text())
    stamp = datetime.fromisoformat(raw["generatedAt"])
    if stamp.tzinfo is None or stamp > now:
        return {}
    return {
        s: dict(tier=field(item, "ddTier"), asOf=stamp.isoformat())
        for s, item in raw["scores"].items()
        if item.get("ddTier")
    }


def events(feed: Row, now: datetime) -> list[Row]:
    rows = []
    for item in feed.get("events", []):
        ticker(field(item, "symbol"))
        require(
            item["kind"] in KINDS and field(item, "source").startswith("https://"),
            "Need dated event evidence",
        )
        published = datetime.fromisoformat(item["published"])
        expires = datetime.fromisoformat(item["expires"])
        require(published.tzinfo and expires.tzinfo and published < expires, "Bad event clocks")
        if published <= now < expires:
            rows.append(item)
    return rows


def search(limit: int = 20) -> set[str]:
    """Separate small-cap and recovery queries. No positive trailing EPS requirement."""
    yf = screener.yf
    query = yf.EquityQuery
    base = [query("eq", ["region", "us"]), query("gt", ["avgdailyvol3m", 100_000])]
    names: set[str] = set()
    for terms in (
        [query("btwn", ["intradaymarketcap", 250_000_000, 5_000_000_000])],
        [
            query("gt", ["intradaymarketcap", 250_000_000]),
            query("gt", ["cashfromoperations.lasttwelvemonths", 0]),
            query("lt", ["peratio.lasttwelvemonths", 15]),
        ],
    ):
        result = yf.screen(
            query("and", base + terms), size=limit, sortField="avgdailyvol3m", sortAsc=False
        )
        require(result["quotes"], "Empty market search")
        names.update(ticker(q["symbol"]) for q in result["quotes"])
    return names


def collect(control: set[str], seeds: set[str], clock: Callable[[], datetime]) -> tuple[Row, Row]:
    errors: Row = {}
    try:
        names = search()
    except Exception as exc:
        errors["market"] = type(exc).__name__
        names = set()
    quotes: Row = {}
    for s in sorted((names | seeds | control) - {"VT"}):
        try:
            info = screener.yf.Ticker(ticker(s)).info
            require(info.get("symbol") == s, "Provider identity mismatch")
            quotes[s] = dict(info=info, fetched=clock().isoformat())
        except Exception as exc:
            errors[s] = type(exc).__name__
    return quotes, errors


def observed(s: str, quote: Row, now: datetime) -> tuple[datetime, datetime]:
    info = quote["info"]
    require(
        ticker(s) == info["symbol"]
        and info.get("quoteType") == "EQUITY"
        and info.get("currency") == "USD",
        "Need a matching equity in USD",
    )
    fetched = datetime.fromisoformat(quote["fetched"])
    market = _number(info.get("regularMarketTime"))
    if market is None:
        raise ValueError("Missing market timestamp")
    require(
        fetched.tzinfo
        and (now - WEEK).timestamp() <= market <= fetched.timestamp() <= now.timestamp(),
        "Stale or future quote",
    )
    return datetime.fromtimestamp(market, timezone.utc), fetched


def candidate(s: str, quote: Row, triggers: list[Row], now: datetime, control: bool) -> Row:
    market, fetched = observed(s, quote, now)
    info = quote["info"]
    require(
        info.get("exchange") in VENUES,
        "Need a US exchange listing",
    )
    m = screener.extract_metrics(s, {**info, "currentPrice": None})
    cap, adv, price = m["marketCap"], m["avgDollarVolume"], m["price"]
    require(
        all(x is not None and x > 0 for x in (cap, adv, price)), "Missing price, capacity or size"
    )
    lanes = {e["kind"] for e in triggers if e["symbol"] == s}
    if 250_000_000 <= cap < 2_000_000_000:
        lanes.add("small")
    elif 2_000_000_000 <= cap <= 10_000_000_000:
        lanes.add("mid")
    if info.get("country") and info["country"] != "United States":
        lanes.add("international")
    if (m["drawdownFrom52wHigh"] or 0) <= -0.3 and (m["revenueGrowth"] or 0) > 0:
        lanes.add("recovery")
    if (
        (m["operatingCashflow"] or 0) > 0
        and (m["freeCashflow"] or 0) <= 0
        and m["freeCashflow"] is not None
    ):
        lanes.add("checkCapexCycle")
    flags = screener.check_inversion_disqualifiers(m)
    if info.get("financialCurrency") != "USD":
        flags.append("VERIFY_REPORTING_CURRENCY")
    if (
        m["netDebt"] is None
        or m["operatingCashflow"] is None
        or (m["netDebt"] > 0 and m["netDebtToEbitda"] is None)
    ):
        flags.append("VERIFY_FINANCING")
    if not lanes and not control:
        flags.append("NO_TRIGGER")
    quality = screener.score_quality(m)
    value = screener.score_valuation(m)
    capacity = {str(f): LOT * f / (adv * 0.05) for f in (1, 5, 20)}
    return dict(
        symbol=s,
        metrics=m,
        themeBucket=info.get("sector") or "unknown",
        screenBucket=screener.classify_candidate(quality, value, flags),
        compositeScore=(quality + value) / 2,
        disqualifiers=flags,
        lanes=sorted(lanes),
        originalScreen=control,
        marketTime=market.isoformat(),
        marketFetchedAt=fetched.isoformat(),
        daysAtFivePercent=capacity,
        stressedDays=capacity["1"] * 2,
        financialCurrency=info.get("financialCurrency"),
    )


def screen(quotes: Row, triggers: list[Row], now: datetime, control: set[str]) -> Row:
    results: list[Row] = []
    excluded: Row = {}
    venues: Row = {}
    for name, quote in sorted(quotes.items()):
        try:
            info = quote["info"]
            if name in control and info["exchange"] in {"PNK", "OQX"}:
                market, fetched = observed(name, quote, now)
                price = _number(info["regularMarketPrice"])
                require(price is not None and price > 0, "Missing OTC price")
                venues[name] = dict(
                    exchange=info["exchange"],
                    marketTime=market.isoformat(),
                    marketFetchedAt=fetched.isoformat(),
                    price=price,
                )
                excluded[name] = "OTC outside exchange-listed study"
                continue
            results.append(candidate(name, quote, triggers, now, name in control))
        except (ValueError, KeyError, TypeError) as exc:
            excluded[name] = str(exc)
    results.sort(key=lambda r: (bool(r["disqualifiers"]), -r["compositeScore"], r["symbol"]))
    return dict(
        generatedAt=now.isoformat(), candidates=results, excluded=excluded, venueExclusions=venues
    )


def priorities(
    screened: Row, coverage: Row, graph: Row, reviewed: set[str], now: datetime
) -> list[Row]:
    """Prioritize research on material changes, without adding up overlapping exposures."""
    if screened.get("fetchErrors"):
        return []
    picks = screened.get("breadth", {}).get("selected", {})
    research = []
    for row in screened["candidates"]:
        s = row["symbol"]
        if (
            s in reviewed
            or s not in coverage
            or coverage[s]["blocked"]
            or row["originalScreen"]
            or row["screenBucket"] == "REJECT"
            or not now - WEEK <= datetime.fromisoformat(row["marketTime"]) <= now
        ):
            continue
        price = coverage[s]["price"]
        effects = [
            item["effects"][s]["perShare"] / price
            for item in graph["disclosures"].values()
            if s in item["effects"]
        ]
        peak = max(effects, key=abs) if effects else None
        capacity = {k: min(1.0, 0.5 / days) for k, days in row["daysAtFivePercent"].items()}
        research.append(
            dict(
                symbol=s,
                lanes=row["lanes"],
                cashChangeToPrice=peak,
                oneDayStressedFraction=capacity,
                screeningScore=row["compositeScore"],
                lowerTurnover=picks.get(s, {}).get("lowerTurnover", False),
            )
        )
    return sorted(
        research,
        key=lambda r: (
            -abs(r["cashChangeToPrice"] or 0) * r["oneDayStressedFraction"]["5"],
            not r["lowerTurnover"],
            -r["screeningScore"],
            -r["oneDayStressedFraction"]["20"],
            r["symbol"],
        ),
    )
