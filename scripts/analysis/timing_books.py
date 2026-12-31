"""Self-financing execution of frozen valuation changes. Amounts are in initial wealth units."""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from scripts.analysis import valuation_outcomes as market
from scripts.analysis.factor_attribution import _newey_west_se
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_risk_forward import DAY

ARMS = ("A", "B", "C", "D")
RATES = {"base": 12.5, "stress": 25.0}
BUYS = {"BUY_INITIATE", "STRONG_BUY_INITIATE", "ADD", "STRONG_BUY_ADD"}
SELLS = {"TRIM_TO_CAP", "TRIM_OVER_KELLY", "TRIM_RICH", "EXIT_BROKEN"}


def initial() -> Row:
    return {
        lane + arm: {"cash": 1.0, "assets": {}, "pending": {}, "nav": 1.0}
        for lane in RATES
        for arm in ARMS
    }


def _stage(key: str, decision: Row, signal: Row) -> bool:
    arm = key[-1]
    if arm == "F":
        action = signal.get("predictive", {}).get(key[:-1], {}).get("action")
        if action:
            return bool(action == "split")
    if arm in ("E", "F"):
        action = signal.get("adaptive", {}).get(key[:-1], {}).get("action")
        return action == "split" if action else signal.get("weak") is True
    return (
        arm == "B"
        or (arm == "C" and signal.get("weak") is True)
        or (arm == "D" and decision["zone"] == "BUY")
    )


def schedule(key: str, book: Row, rows: Row, signals: Row, entry: date) -> Row:
    """Freeze amounts before execution. Waiting never restarts a parent's clock."""
    orders: Row = {}
    pending: Row = {}
    cancelled: Row = {}
    for symbol in sorted(set(rows) | set(book["pending"])):
        old = book["pending"].get(symbol)
        decision = rows.get(symbol, {}).get(key, {})
        code = decision.get("code", "ABSENT")
        buying = code in BUYS
        if old and not buying:
            cancelled[symbol] = {"parent": old["parent"], "reason": code}
        if not buying and code not in SELLS:
            continue
        target = decision["target"]
        amount = target * book["nav"] - book["assets"].get(symbol, 0)
        if not (0 <= target <= decision["cap"] <= 1) or (amount > 0) != buying or not amount:
            raise ValueError("Inconsistent valuation direction or target")
        parent = f"{entry}/{symbol}/{key}"
        if buying and old:
            parent = old["parent"]
            amount = min(old["remaining"], amount)
            if str(entry) < old["due"]:
                pending[symbol] = {**old, "remaining": amount}
                continue
        elif buying and _stage(key, decision, signals.get(symbol, {})):
            due = entry
            for _ in range(5):
                due = market._session(due + DAY)
            amount *= 0.5
            pending[symbol] = {"parent": parent, "due": str(due), "remaining": amount}
        orders[symbol] = {"parent": parent, "amount": amount, "target": target, "code": code}
    return {"orders": orders, "pending": pending, "cancelled": cancelled}


def matched_schedules(
    positions: Row,
    rows: Row,
    signals: Row,
    entry: date,
    symbol: str,
    opening: bool,
    source: str | None = None,
) -> Row:
    """Keep mandatory sales and revalidate only the assigned purchase in each clone."""
    schedules = {}
    for key, book in positions.items():
        allowed = {}
        for s, ds in rows.items():
            decision = ds[source or key]
            if decision["code"] in SELLS or (s == symbol and (opening or s in book["pending"])):
                allowed[s] = {key: decision}
        schedules[key] = schedule(key, book, allowed, signals, entry)
    return schedules


def _fills(
    assets: Row, orders: Row, cash: float, nav: float, rate: float, clusters: list[Row]
) -> Row:
    # Clip only in the approved direction. A price gap cannot reverse an order.
    sales: Row = {}
    buys: Row = {}
    for symbol, order in orders.items():
        current = assets.get(symbol, 0)
        gap = order["target"] * nav - current
        amount = order["amount"]
        if amount > 0:
            buys[symbol] = max(0.0, min(gap, amount))
        else:
            # Sells reduce to the approved weight, including a complete thesis exit.
            sales[symbol] = min(0.0, gap)
    for group in clusters:
        members = set(group["tickers"])
        requested = math.fsum(buys.get(s, 0) for s in members)
        if requested:
            held = math.fsum(assets.get(s, 0) + sales.get(s, 0) for s in members)
            available = max(0.0, group["warn"] * nav - held)
            for s in members.intersection(buys):
                buys[s] *= min(1.0, available / requested)
    funded = cash - math.fsum(sales.values()) * (1 - rate)
    cost = math.fsum(buys.values()) * (1 + rate)
    scale = min(1.0, funded / cost) if cost else 1.0
    return sales | {s: amount * scale for s, amount in buys.items()}


def execute(book: Row, schedule: Row, ratios: Row, rate: float, clusters: list[Row]) -> Row:
    """Mark old holdings first. Solve post-fee targets without trading untouched holdings."""
    assets = {s: value * ratios[s] for s, value in book["assets"].items()}
    gross = book["cash"] + math.fsum(assets.values())
    nav = gross
    for _ in range(40):
        fills = _fills(assets, schedule["orders"], book["cash"], nav, rate, clusters)
        traded = math.fsum(abs(f) for f in fills.values())
        fee = rate * traded
        if abs(nav - (gross - fee)) <= 1e-13 * gross:
            break
        nav = gross - fee
    else:
        raise ValueError("Timing costs did not converge")
    for s, value in fills.items():
        assets[s] = assets.get(s, 0) + value
    cash = book["cash"] - math.fsum(fills.values()) - fee
    if cash < -1e-12 * gross or min(assets.values(), default=0) < 0:
        raise ValueError("Unfunded timing trade")
    return {
        "cash": max(cash, 0),
        "assets": {s: v for s, v in assets.items() if v > 0},
        "nav": gross - fee,
        "pending": schedule["pending"],
        "fills": fills,
        "traded": traded,
        "cost": fee,
        "preTrade": gross,
    }


def _alpha(scores: list[Row], lane: str) -> Row | None:
    """Regress the daily C-minus-control return on VT, with zero interest on cash."""
    periods = len(scores) - 1
    if periods < 252:
        return None
    vt = np.array([s["benchmark"] - 1 for s in scores[1:]])
    design = np.column_stack((np.ones(periods), vt))
    if np.linalg.matrix_rank(design) < 2:
        return None
    inv = np.linalg.inv(design.T @ design)
    returns = {}
    for arm in ARMS:
        nav = np.array([s["books"][lane + arm]["nav"] for s in scores])
        # Include inception trading costs in the first close-to-close period.
        nav[0] = 1.0
        returns[arm] = nav[1:] / nav[:-1] - 1
    result = {}
    for control in ("A", "B", "D"):
        spread = returns["C"] - returns[control]
        beta = np.linalg.lstsq(design, spread, rcond=None)[0]
        se = _newey_west_se(design, spread - design @ beta, inv)[0]
        result["C-" + control] = {
            "periods": periods,
            "annualAlphaBps": float(beta[0] * 252 * 10000),
            "vtBeta": float(beta[1]),
            "hacSEAnnualBps": float(se * 252 * 10000),
            "differentDays": int(np.count_nonzero(np.abs(spread) > 1e-12)),
        }
    return result


def _learned(scores: list[Row], lane: str, arm: str, control: str) -> Row:
    """Rebase all controls at the new book's inception, including inherited holdings."""
    key = lane + arm
    start = next(i for i, row in enumerate(scores) if key in row["books"])
    active = scores[start:]
    before = scores[start - 1]["books"] if start else {}
    origins = {}
    growth = {}
    peers = (*ARMS, "E") if arm == "F" else ARMS
    for name in (*peers, arm):
        origin = before.get(lane + name, before.get(lane + control, before.get(lane + "C")))
        origins[name] = origin["nav"] if origin else 1.0
        growth[name] = active[-1]["books"][lane + name]["nav"] / origins[name]
    year_ends = {row["session"][:4]: row["books"] for row in active}
    yearly = {}
    for year, end in year_ends.items():
        net = end[key]["nav"] / origins[arm] - 1
        baseline = end[lane + control]["nav"] / origins[control] - 1
        yearly[year] = {
            "netReturn": net,
            "controlReturn": baseline,
            "incrementBps": (net - baseline) * 10000,
        }
        for name in (arm, control):
            origins[name] = end[lane + name]["nav"]
    return {
        "since": active[0]["session"],
        "netReturn": growth[arm] - 1,
        "byYear": yearly,
        "incrementBps": {arm + "-" + name: (growth[arm] - growth[name]) * 10000 for name in peers},
        "cost": math.fsum(r["books"][key]["cost"] for r in active),
        "traded": math.fsum(r["books"][key]["traded"] for r in active),
        "differentDays": sum(
            r["books"][key]["fills"] != r["books"][lane + control]["fills"] for r in active
        ),
    }


def summary(scores: list[Row]) -> Row:
    if not scores:
        return {}
    result: Row = {}
    for lane in RATES:
        arms: Row = {}
        for arm in ARMS:
            books = [row["books"][lane + arm] for row in scores]
            peak, drawdown = 1.0, 0.0
            for book in books:
                peak = max(peak, book["preTrade"])
                drawdown = min(drawdown, book["nav"] / peak - 1)
            arms[arm] = {
                "netReturn": books[-1]["nav"] - 1,
                "cost": math.fsum(b["cost"] for b in books),
                "traded": math.fsum(b["traded"] for b in books),
                "maxDrawdown": drawdown,
                "fills": sum(bool(v) for b in books for v in b["fills"].values()),
            }
        result[lane] = {
            "oneWayBps": RATES[lane],
            "marketAdjusted": _alpha(scores, lane),
            "arms": arms,
            "incrementBps": {
                a + "-" + b: (arms[a]["netReturn"] - arms[b]["netReturn"]) * 10000
                for a, b in (("C", "A"), ("C", "B"), ("C", "D"), ("B", "A"), ("D", "A"))
            },
        }
        if lane + "E" in scores[-1]["books"]:
            result[lane]["adaptive"] = _learned(scores, lane, "E", "C")
        if lane + "F" in scores[-1]["books"]:
            result[lane]["predictive"] = _learned(scores, lane, "F", "E")
    result["vtReturn"] = math.prod(r["benchmark"] for r in scores) - 1
    return result
