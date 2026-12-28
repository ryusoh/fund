"""Independent research clocks and matched opportunity costs at a verified publication."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from scripts.analysis import belief_gap, valuation_snapshot
from scripts.analysis.research_review import require
from scripts.analysis.valuation_consensus import number
from scripts.analysis.valuation_outcomes import _session

Row = dict[str, Any]
Reader = Callable[[str, str], Row]
PERIOD = timedelta(days=30)
DAY = timedelta(days=1)


def closures(config: Row) -> list[str]:
    """Anchor each run of close decisions once, including repeated reaffirmations."""
    dates = []
    closed = False
    for item in sorted(config.get("decision_journal", []), key=lambda r: r["date"]):
        action = item["action"].strip().upper()
        if action in {"BUY", "ADD", "OPEN_LONG"}:
            closed = False
        if not closed and action in {"CLOSE_LONG", "EXIT"}:
            dates.append(date.fromisoformat(item["date"]).isoformat())
            closed = True
    return dates


def candidates(configs: dict[str, Row]) -> dict[str, Row]:
    """Screen the entire universe, even with no alerts, holdings or feasible P/E."""
    result = {}
    for symbol, config in configs.items():
        latest = belief_gap._latest_journal_entry(config.get("decision_journal"))
        eps = belief_gap._extract_model_inputs(config, None)["eps"]
        _, reasons = belief_gap._evaluate_gate1(config, latest, eps)
        dates = closures(config)
        if dates or reasons:
            result[symbol] = dict(closures=dates, reasons=reasons)
    return result


def observations(state: Row, config: Row, today: date, flags: list[Row]) -> set[str]:
    """Retain dated commitments through reaffirmations and missing publications."""
    filings = set(config.get("pendingReports", []))
    filings.update(r["url"] for r in config.get("reviewed_filings", []) if r.get("url"))
    filings.update(r["url"] for r in flags if r["ticker"] == config["symbol"] and r.get("url"))
    signals = {"source/" + url for url in filings}
    reviews = set(state.get("reviews", []))
    for entry in config.get("decision_journal", []):
        if entry.get("review_date") and entry["review_date"] >= state["enrolled"]:
            reviews.add(date.fromisoformat(entry["review_date"]).isoformat())
    state["reviews"] = sorted(reviews)
    signals.update("review/" + day for day in reviews if day <= str(today))
    claims = state.setdefault("claims", {})
    for key, value in claims.items():
        if isinstance(value, str):
            claims[key] = [value]
    for p in config.get("predictions", []):
        if p.get("resolved"):
            signals.add(f"resolved/{p['id']}/{p.get('resolved_date')}/{p.get('outcome')}")
            claims.pop(p["id"], None)
        else:
            deadlines = claims.setdefault(p["id"], [])
            target = date.fromisoformat(p["target_date"]).isoformat()
            if target not in deadlines:
                deadlines.append(target)
    signals.update(
        f"due/{key}/{day}"
        for key, deadlines in claims.items()
        for day in deadlines
        if day <= str(today)
    )
    return signals


def _prices(history: Row, symbol: str, through: date) -> dict[date, float]:
    require(
        history["symbol"] == symbol
        and history["priceBasis"] == "rawClose"
        and history["priceBasisVerified"] is True,
        "Unverified prices",
    )
    prices = {}
    for bar in history["daily"]["bars"]:
        day = date.fromisoformat(bar["d"])
        if day <= through:
            require(day not in prices and number(bar["c"]) and bar["c"] > 0, "Invalid price")
            prices[day] = bar["c"]
    require(prices and _session(max(prices) + DAY) >= through, "Stale daily prices")
    return prices


def _returns(stock: dict[date, float], market: dict[date, float], start: date, end: date) -> Row:
    a, b = stock[end] / stock[start] - 1, market[end] / market[start] - 1
    return dict(
        start=str(start),
        end=str(end),
        issuer=[stock[start], stock[end]],
        benchmark=[market[start], market[end]],
        issuerReturn=a,
        vtReturn=b,
        spreadPp=100 * (a - b),
    )


def opportunity(symbol: str, closed: str, publication: str, through: date, read: Reader) -> Row:
    """Compare completed daily closes. Never roll a missing start forward."""
    try:
        start = _session(date.fromisoformat(closed) + DAY)
        manifest = dict(read(publication, "analysis/snapshot/manifest"))
        revision = manifest.pop("revision")
        require(valuation_snapshot.digest(manifest) == revision, "Invalid history manifest")
        series = []
        for ticker in (symbol, "VT"):
            history = read(publication, f"analysis/{ticker}.history")
            require(
                valuation_snapshot.digest(history) == manifest["tickers"][ticker]["history"],
                "History digest mismatch",
            )
            series.append(_prices(history, ticker, through))
        stock, market = series
        end = max(stock)
        require(end == max(market) and end > start, "Unmatched or insufficient sessions")
        horizons = {}
        for days in (30, 90, 180, 365):
            target = _session(start + days * DAY)
            if target <= end:
                horizons[str(days)] = (
                    _returns(stock, market, start, target)
                    if target in stock and target in market
                    else dict(status="UNAVAILABLE")
                )
        return dict(status="PRICE_ONLY", **_returns(stock, market, start, end), horizons=horizons)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        return dict(status="UNAVAILABLE", reason=str(exc))


def schedule(state: Row, today: date) -> Row:
    """Only confirmed work consumes its own frozen set of signals."""
    last = state.get("last")
    active = state.get("run")
    closed = state["closures"]
    signals = sorted(set(state["signals"]) - set(last["signals"] if last else []))
    dates = [
        date.fromisoformat(day)
        for deadlines in state["claims"].values()
        for day in deadlines
        if day > str(today)
    ]
    if last:
        due = date.fromisoformat(last["as_of"]) + PERIOD
    else:
        due = date.fromisoformat(state["enrolled"])
        if closed:
            due = min(due, date.fromisoformat(closed[-1]) + PERIOD)
    for day in state["reviews"]:
        if day > str(today):
            due = min(due, date.fromisoformat(day))
    if dates:
        due = min(due, min(dates))
    if signals or active:
        due = min(due, today)
    return dict(
        research="IN_PROGRESS" if active else "DUE" if due <= today else "TRACK",
        valuation="SHADOW_ONLY",
        tradeAuthorized=False,
        nextReview=str(due),
        lastConfirmed=last and last["confirmed"],
        version=last and last["version"],
        closures=closed,
        pendingSignals=signals,
        nextPrediction=str(min(dates)) if dates else None,
        openPredictions=len(state["claims"]),
        frozenRoles=sorted(active["answers"]) if active else [],
        milestones=last["draft"]["milestones"] if last else [],
    )
