"""Prospective 12-month paper decisions, matched alternatives and bounded forecast learning."""

import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from scripts.analysis import opportunity_ledger as ledger
from scripts.analysis import valuation_outcomes as market
from scripts.analysis import valuation_risk_forward as grid
from scripts.analysis.research_review import require
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_replay import _hash


def _book(
    path: np.ndarray,
    allocation: float,
    cost: float,
    exit_at: int | None = None,
    *,
    cash: bool = False,
) -> Row:
    """Start from cash. A switch pays for sale and purchase on the switched fraction only."""
    stock, funding = path[:, 0].copy(), path[:, 1]
    traded = (allocation if cash else 1.0) / (1 + cost)
    idle = 1 - allocation if cash else 0.0
    if exit_at is not None:
        proceeds = stock[exit_at]
        sale = allocation * float(proceeds) / (1 + cost)
        traded += sale if cash else 2 * sale / (1 + cost)
        reinvest = (1 - cost) / (1 if cash else 1 + cost)
        stock[exit_at:] = proceeds * reinvest * funding[exit_at:] / funding[exit_at]
    nav = idle + (stock * allocation + funding * (1 - allocation - idle)) / (1 + cost)
    liquidation = 0.0 if cash and exit_at is not None else float(nav[-1]) - idle
    traded += liquidation
    nav[-1] -= liquidation * cost
    nav = np.r_[1.0, nav]
    return dict(
        net=float(nav[-1] - 1),
        drawdown=float(np.min(nav / np.maximum.accumulate(nav) - 1)),
        traded=traded,
    )


def _books(
    d: Row, days: list[date], prices: np.ndarray, scale: int, observation: Row | None
) -> Row:
    path = prices / prices[0]
    role = d["responses"]
    rate = d["roundTripBps"] * scale / 20000
    picked = d["action"] in ("BUY", "ADD", "HOLD")
    weight = role["portfolio"]["weight"] if picked else 0.0
    cost = d["opportunityCost"]
    cash = cost["alternative"] == ledger.CASH
    target = 1 + role["catalyst"]["upside"]
    review = date.fromisoformat(d["review"])
    # Observe the target at close, then rotate to the funding alternative next session.
    hit = next((j for j, p in enumerate(path[:, 0]) if p >= target), None)
    rotate = None if hit is None or hit + 1 >= len(path) - 1 else hit + 1
    if observation and not observation["confirmed"]:
        observed = date.fromisoformat(observation["observed"][:10])
        invalidated = next((j for j, t in enumerate(days[:-1]) if t > observed), None)
        if invalidated is not None and (rotate is None or invalidated < rotate):
            rotate = invalidated
    if not weight:
        rotate = None
    scheduled = next((j for j, t in enumerate(days[:-1]) if t >= review), None)
    books = dict(
        benchmark=_book(path[:, [2, 2]], 0, rate),
        funding=_book(path, 0, rate, cash=cash),
        discovery=_book(path, 1, rate),
        equalVote=_book(path[:, [0, 2]], float(d["scores"]["equal"] > 0.5), rate),
        learnedVote=_book(path[:, [0, 2]], float(d["scores"]["learned"] > 0.5), rate),
        selection=_book(path, float(picked), rate, cash=cash),
        fixed=_book(path, 0.05 if picked else 0, rate, cash=cash),
        sized=_book(path, weight, rate, cash=cash),
        scheduled=_book(path, weight, rate, scheduled, cash=cash),
        catalyst=_book(path, weight, rate, rotate, cash=cash),
    )
    baseline = "funding" if d["action"] in ("BUY", "ADD", "PASS") else "discovery"
    return dict(
        books=books,
        excessVsNoChange=books["selection"]["net"] - books[baseline]["net"],
        selectionSpread=books["selection"]["net"]
        - books["funding" if picked else "discovery"]["net"],
        timingIncrement=books["catalyst"]["net"] - books["scheduled"]["net"],
        sizingIncrement=books["sized"]["net"] - books["fixed"]["net"],
        learningIncrement=books["learnedVote"]["net"] - books["equalVote"]["net"],
        reachedByReview=hit is not None and days[hit] <= review,
        firstHit=str(days[hit]) if hit is not None else None,
        switch=str(days[rotate]) if rotate is not None else None,
        fundingForecastError=float(path[-1, 1] - 1 - cost["forecast"]),
    )


def score(d: Row, days: list[date], prices: np.ndarray, observation: Row | None) -> Row:
    relative = prices[-1] / prices[0]
    y = int(relative[0] > relative[2])
    brier = {k: (v - y) ** 2 for k, v in d["scores"].items()}
    return dict(
        beatVT=bool(y),
        brier=brier,
        base=_books(d, days, prices, 1, observation),
        doubleCost=_books(d, days, prices, 2, observation),
        delayed=_books(d, days[1:], prices[1:], 1, observation),
    )


def _settle(folder: Path, record: Row, today: date, provider: market.Provider) -> Row | None:
    d = record["snapshot"]
    require(d["task"]["policy"] == ledger.POLICY, "Different decision policy")
    start = market._session(date.fromisoformat(d["registeredAt"][:10]) + timedelta(days=1))
    require(d["entry"] == str(start), "Incorrect entry session")
    end = market._session(market.anniversary(start, 12))
    if end >= today:
        return None
    dates = grid._sessions(start, end)
    names = [d["task"]["symbol"], d["opportunityCost"]["alternative"], "VT"]
    observation = ledger.observation(folder, record, today)
    path = folder / "outcome.json"
    if not path.exists():

        def quotes(symbol: str, start: date, end: date) -> dict[date, float]:
            if symbol == ledger.CASH:
                return dict.fromkeys(dates, 1.0)
            return provider(symbol, start, end)

        levels = grid._prices(names, dates, quotes)
        _save(
            path,
            dict(
                decisionDigest=record["digest"],
                observed=str(today),
                start=str(start),
                end=str(end),
                names=names,
                levels=levels.tolist(),
                observation=observation,
                result=score(d, dates, levels, observation),
            ),
        )
    saved = _read(path)
    row = saved["snapshot"]
    require(
        row["decisionDigest"] == record["digest"]
        and row["observation"] == observation
        and row["names"] == names
        and row["start"] == str(start)
        and row["end"] == str(end)
        and str(end) < row["observed"] <= str(today),
        "Invalid decision outcome",
    )
    return dict(digest=saved["digest"], decision=d, **row)


def fit(history: list[Row], before: date, blocked: bool) -> Row:
    """One nonoverlapping observation per issuer and declared common shock. Four neutral priors."""
    used: Row = {}
    chosen = []
    for r in sorted(history, key=lambda row: (row["start"], row["decision"]["task"]["id"])):
        task = r["decision"]["task"]
        issuer = "GOOG" if task["symbol"] == "GOOGL" else task["symbol"]
        keys = ("issuer:" + issuer, "group:" + task["group"].strip().casefold())
        if r["observed"] >= str(before) or any(used.get(k, "") >= r["start"] for k in keys):
            continue
        used.update(dict.fromkeys(keys, r["end"]))
        chosen.append(r)
    losses: dict[str, list[float]] = defaultdict(list)
    tiers: dict[str, list[float]] = defaultdict(list)
    sources: Row = {}
    errors: dict[str, list[float]] = defaultdict(list)
    for r in chosen:
        observation = r["decision"]["task"]["observation"]
        tier = observation.get("familiarity", {}).get("tier", "unknown")
        tiers[tier].append(r["result"]["brier"]["equal"])
        for role, a in r["decision"]["responses"].items():
            key = _hash(dict(role=role, version=a["version"]))
            sources[key] = [role, a["version"]]
            losses[key].append(r["result"]["brier"][role])
            errors[role].append(a["probability"] - int(r["result"]["beatVT"]))
    weights = {k: 1 + sum(0.25 - x for x in v) / (len(v) + 4) for k, v in losses.items()}
    shared = {}
    for a, x in errors.items():
        for b, y in errors.items():
            if a < b and len(x) >= 3 and len(set(x)) > 1 and len(set(y)) > 1:
                shared[a + "/" + b] = statistics.correlation(x, y)
    gains = [r["result"]["doubleCost"]["learningIncrement"] for r in chosen]
    return dict(
        blocked=blocked,
        independentCases=len(chosen),
        versions=sources,
        training=[] if blocked else [r["digest"] for r in chosen],
        weights={} if blocked else weights,
        meanBrier={k: statistics.mean(v) for k, v in losses.items()},
        sharedErrors=shared,
        byFamiliarity={
            k: dict(n=len(v), equalVoteBrier=statistics.mean(v)) for k, v in tiers.items()
        },
        doubleCostGain=statistics.mean(gains) if gains else None,
        withoutBest=statistics.mean(sorted(gains)[:-1]) if len(gains) > 1 else None,
        livePromotion=False,
    )


def evaluate(state: Path, now: datetime, provider: market.Provider) -> tuple[Row, list[Row]]:
    history = []
    decisions = []
    gaps: Row = {}
    results: Row = {}
    observations: Row = {}
    for path in sorted((state / "cases").glob("*/decision.json")):
        record = _read(path)
        d = record["snapshot"]
        require(
            d["registeredAt"] <= now.isoformat()
            and path.parent == ledger.case_path(state, d["task"]["id"]),
            "Future or misplaced decision",
        )
        require(
            all(d[k] == v for k, v in ledger.reveal(path.parent, now).items()), "Changed forecasts"
        )
        decisions.append(d)
        try:
            event = ledger.observation(path.parent, record, now.date())
            if event:
                observations[d["task"]["id"]] = event
            outcome = _settle(path.parent, record, now.date(), provider)
        except ValueError as exc:
            gaps[d["task"]["id"]] = str(exc)
            continue
        if outcome:
            history.append(outcome)
            results[d["task"]["id"]] = outcome["result"]
    return (
        dict(
            scored=results,
            observations=observations,
            gaps=gaps,
            pending=len(decisions) - len(results) - len(gaps),
            fit=fit(history, now.date(), bool(gaps)),
        ),
        decisions,
    )
