"""Continuous shadow books from one frozen monthly valuation decision to the next.

Trade at the next US session close. Hold through missed decisions, including
disappearing names until the next rebalance. Mark the final book without an
assumed liquidation. Rates are illustrative costs per dollar bought or sold.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from scripts.analysis import valuation_outcomes as market
from scripts.analysis import valuation_risk as risk
from scripts.analysis import valuation_risk_forward as grid
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import VERSION, Row
from scripts.analysis.valuation_replay import _timely

CONTROLS = ("equal", "earnings", "static", "adaptive")
ARMS = (*CONTROLS, "half", "learned")
POLICY = "turnover-v1"


def _speed(history: list[Row]) -> float:
    """Learn between half and full rebalancing from prior net wins."""
    votes = []
    for record in history:
        books = record["snapshot"]["books"]
        delta = books["adaptive"]["net"] - books["half"]["net"]
        if abs(delta) > 1e-12:
            votes.append(float(delta > 0))
    return 0.5 + 0.5 * (2 + sum(votes)) / (4 + len(votes))


def _targets(parent: Row) -> Row:
    targets = {
        arm: {s: row["allocation"][arm] for s, row in parent["rows"].items()} for arm in CONTROLS
    }
    for values in targets.values():
        if not math.isclose(math.fsum(values.values()), 1.0, rel_tol=0, abs_tol=1e-12) or any(
            not 0 <= v <= 1 for v in values.values()
        ):
            raise ValueError("Invalid monthly allocation")
    return targets


def _register(root: Path, state: Path, now: datetime, prior: Row | None, history: list[Row]) -> str:
    day = now.date()
    name = f"{day:%Y-%m}.json"
    path = state / "plans" / name
    source = root / "valuation_learning"
    parent_path = source / "plans" / name
    if path.exists():
        return "already frozen"
    if not parent_path.exists():
        return "awaiting monthly plan"
    record = _read(parent_path)
    parent = record["snapshot"]
    stamp = datetime.fromisoformat(parent["registeredAt"])
    if stamp.utcoffset() is None or stamp > now or parent["version"] != VERSION:
        raise ValueError("Invalid monthly plan")
    if stamp.astimezone(timezone.utc).date() != day:
        return "missed registration day"
    daily = _read(source / "daily" / f"{day}.json")
    if daily["digest"] != parent["dailyDigest"]:
        raise ValueError("Wrong daily snapshot")
    screen = daily["snapshot"]["screen"]
    generated = datetime.fromisoformat(screen["generatedAt"])
    timely = {r["symbol"] for r in screen["candidates"] if _timely(r, generated, stamp)}
    if not timely.issuperset(parent["rows"]) or "VT" in parent["rows"]:
        return "unverified market timestamps"
    entry = market._session(day + grid.DAY).isoformat()
    if prior and prior["snapshot"]["entry"] >= entry:
        return "no intervening session"
    bps = parent["roundTripBps"] / 2
    if not 0 <= bps <= 500 or (prior and bps != prior["snapshot"]["oneWayBps"]):
        raise ValueError("Invalid or changed cost assumption")
    plan = {
        "policy": POLICY,
        "registeredAt": now.isoformat(),
        "entry": entry,
        "parent": record["digest"],
        "previous": prior["digest"] if prior else None,
        "oneWayBps": bps,
        "targets": _targets(parent),
        "speed": _speed(history),
        "training": [r["digest"] for r in history],
    }
    _save(path, plan)
    return "registered"


def _book(
    names: list[str], ratios: np.ndarray, old: Row, target: Row, speed: float, rate: float
) -> Row:
    previous = np.array([old.get(s, 0.0) for s in names])
    retained = np.array([old.get(s, 0.0) if s in target else 0.0 for s in names])
    # Sell exits completely. Allocate their proceeds pro rata to the new target.
    desired = np.array([target.get(s, 0.0) for s in names])
    weights = (1 - speed) * retained + (1 - (1 - speed) * retained.sum()) * desired
    remaining, traded = risk.transition(previous, weights, rate)
    stressed, _ = risk.transition(previous, weights, rate * 2)
    holdings = ratios * weights
    nav = holdings.sum(axis=1)
    return {
        "traded": traded,
        "weights": dict(zip(names, weights.tolist(), strict=True)),
        "ending": dict(zip(names, (holdings[-1] / nav[-1]).tolist(), strict=True)),
        "effectiveNames": float(1 / (weights @ weights)),
        "path": (nav * remaining).tolist(),
        "net": float(nav[-1] * remaining - 1),
        "doubleCostNet": float(nav[-1] * stressed - 1),
    }


def _score(left: Row, right: Row, previous: Row | None, provider: market.Provider) -> Row:
    plan = left["snapshot"]
    days = grid._sessions(
        date.fromisoformat(plan["entry"]), date.fromisoformat(right["snapshot"]["entry"])
    )
    names = sorted(plan["targets"]["adaptive"])
    levels = grid._prices([*names, "VT"], days, provider)
    ratios = levels / levels[0]
    old = previous["snapshot"]["books"] if previous else {}
    universe = sorted(set(names) | set(old["adaptive"]["ending"])) if old else names
    # Departing names are marked at this close by the previous window. They
    # have zero target weight and need no observations after their sale.
    columns = np.ones((len(days), len(universe)))
    columns[:, [universe.index(s) for s in names]] = ratios[:, :-1]
    books = {}
    for arm in ARMS:
        speed = {"half": 0.5, "learned": plan["speed"]}.get(arm, 1.0)
        prior = old[arm]["ending"] if old else {}
        target = plan["targets"].get(arm, plan["targets"]["adaptive"])
        book = _book(universe, columns, prior, target, speed, plan["oneWayBps"] / 10000)
        book["ending"] = {s: book["ending"][s] for s in names}
        books[arm] = book
    return {
        "plans": [left["digest"], right["digest"]],
        "previous": previous["digest"] if previous else None,
        "sessions": [str(d) for d in days],
        "names": [*names, "VT"],
        "levels": levels.tolist(),
        "benchmark": ratios[:, -1].tolist(),
        "books": books,
    }


def _summary(scores: list[Row]) -> Row:
    result = {}
    for arm in (*ARMS, "VT"):
        wealth = [1.0]
        stress = 1.0
        traded = 0.0
        for record in scores:
            row = record["snapshot"]
            if arm == "VT":
                path = row["benchmark"]
                stress *= path[-1]
            else:
                book = row["books"][arm]
                path = book["path"]
                stress *= 1 + book["doubleCostNet"]
                traded += book["traded"]
            # Retain the pre-trade and post-cost points to capture the cost drawdown.
            wealth.extend([wealth[-1] * v for v in path])
        result[arm] = {
            "netReturn": wealth[-1] - 1,
            "doubleCostReturn": stress - 1,
            "maxDrawdown": float(np.min(np.asarray(wealth) / np.maximum.accumulate(wealth) - 1)),
            "totalTraded": traded,
        }
    return result


def run(root: Path, clock: grid.Clock, provider: market.Provider = market.adjusted) -> Row:
    now = grid._utc(clock)
    state = root / "valuation_turnover"
    prior = None
    scores: list[Row] = []
    gap = None
    for path in sorted((state / "plans").glob("*.json")):
        current = _read(path)
        p = current["snapshot"]
        if (
            p["policy"] != POLICY
            or p["previous"] != (prior["digest"] if prior else None)
            or path.stem != p["registeredAt"][:7]
            or datetime.fromisoformat(p["registeredAt"]) > now
            or p["entry"] <= p["registeredAt"][:10]
            or (prior and p["entry"] <= prior["snapshot"]["entry"])
        ):
            raise ValueError("Broken monthly plan chain")
        if _read(root / "valuation_learning" / "plans" / path.name)["digest"] != p["parent"]:
            raise ValueError("Changed monthly valuation source")
        if prior and gap is None and p["entry"] < now.date().isoformat():
            dest = state / "scores" / path.name
            previous = scores[-1] if scores else None
            if not dest.exists():
                try:
                    row = _score(prior, current, previous, provider)
                except ValueError as exc:
                    gap = str(exc)
                else:
                    observed = grid._utc(clock)
                    if observed.date() != now.date():
                        raise ValueError("UTC day changed during settlement")
                    row["observed"] = observed.isoformat()
                    _save(dest, row)
            if gap is None:
                record = _read(dest)
                score = record["snapshot"]
                if score["plans"] != [prior["digest"], current["digest"]] or score["previous"] != (
                    previous["digest"] if previous else None
                ):
                    raise ValueError("Broken monthly score chain")
                if not p["entry"] < score["observed"][:10] <= str(now.date()):
                    raise ValueError("Invalid score observation")
                scores.append(record)
        prior = current
    stamp = grid._utc(clock)
    if stamp.date() != now.date():
        raise ValueError("UTC day changed during settlement")
    history = [r for r in scores if r["snapshot"]["observed"][:10] < str(now.date())]
    registration = _register(root, state, stamp, prior, [] if gap else history)
    report = {
        "asOf": stamp.isoformat(),
        "registration": registration,
        "gap": gap,
        "intervals": len(scores),
        "through": scores[-1]["snapshot"]["sessions"][-1] if scores else None,
        "summary": _summary(scores) if scores else {},
        "livePromotion": False,
    }
    _save(state / "latest.json", report, replace=True)
    return report


if __name__ == "__main__":
    print(
        run(
            Path(__file__).resolve().parents[2] / ".agents/state",
            lambda: datetime.now(timezone.utc),
        )
    )
