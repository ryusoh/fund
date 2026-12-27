"""Private, prospective learning from non-overlapping, matched five-session trials."""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from scripts.analysis import timing_books as books
from scripts.analysis.valuation_learning import Row

VERSION = "paired-ridge-1"
FEATURES = (
    "constant",
    "relative20",
    "deep",
    "rsi",
    "percentB",
    "width",
    "day9",
    "week9",
    "weekRsi",
)
MIN_TRIALS = 12
NOISE_BPS = 400
PRIOR = 12
PAIRS = ("trialA", "trialB", "trialStressA", "trialStressB")


def _vector(signal: Row, decision: Row) -> list[float]:
    def bounded(x: float) -> float:
        return min(1.0, max(-1.0, x))

    daily = signal["technicals"]["daily"]
    weekly = signal["technicals"]["weekly"]
    return [
        1.0,
        bounded((signal["stock"] - signal["sector"]) / 0.10),
        float(decision["zone"] == "DEEP_VALUE"),
        (daily["rsi"] - 50) / 50,
        bounded(daily["percentB"] - 0.5),
        bounded(daily["bandwidth"]),
        daily["nine"],
        weekly["nine"],
        (weekly["rsi"] - 50) / 50,
    ]


def initial() -> Row:
    size = len(FEATURES)
    return {
        "version": VERSION,
        "features": list(FEATURES),
        "trials": 0,
        "precision": (PRIOR * np.eye(size)).tolist(),
        "rhs": {lane: [0.0] * size for lane in books.RATES},
    }


def forecast(model: Row, x: list[float]) -> Row:
    """Separate posterior means for two costs. Never count a stress replay twice."""
    weight = np.linalg.solve(model["precision"], x)
    uncertainty = NOISE_BPS * math.sqrt(float(weight @ x))
    means = {lane: float(weight @ y) for lane, y in model["rhs"].items()}
    action = None
    if model["trials"] >= MIN_TRIALS:
        if min(means.values()) > 1.96 * uncertainty:
            action = "split"
        elif max(means.values()) < -1.96 * uncertainty:
            action = "full"
    return {"x": x, "netSplitBps": means, "posteriorSdBps": uncertainty, "action": action}


def positions(prior: Row | None) -> Row:
    current = dict(prior["books"] if prior else books.initial())
    for lane in books.RATES:
        current.setdefault(lane + "E", current[lane + "C"])
    return current


def paired_books(prior: Row | None, current: Row) -> Row:
    if prior and prior.get("trial"):
        return dict(prior["trial"]["books"])
    # Identical pre-trade wealth in all four copies, with no unrelated deferred buys.
    return {key: {**current["baseE"], "pending": {}} for key in PAIRS}


def _new_trial(entry: date, rows: Row, signals: Row, book: Row) -> Row | None:
    eligible = []
    for s, signal in signals.items():
        if not signal.get("technicals") or "weak" not in signal:
            continue
        for lane in books.RATES:
            d = rows[s][lane + "E"]
            if d["code"] not in books.BUYS:
                continue
            result = signal.setdefault("adaptive", {})
            result[lane] = _vector(signal, d)
            if lane == "base" and s not in book["pending"]:
                gap = book["nav"] * d["target"] - book["assets"].get(s, 0)
                eligible.append((gap, s))
    if not eligible:
        return None
    gap, symbol = max(eligible)
    return {"symbol": symbol, "entry": str(entry), "approved": gap}


def register(
    prior: Row | None, entry: date, rows: Row, signals: Row, current: Row, pairs: Row
) -> Row:
    model = (prior or {}).get("posterior") or initial()
    if model["version"] != VERSION or model["features"] != list(FEATURES):
        raise ValueError("Incompatible timing posterior")
    candidate = _new_trial(entry, rows, signals, current["baseE"])
    for signal in signals.values():
        for lane, x in signal.get("adaptive", {}).items():
            signal["adaptive"][lane] = forecast(model, x)

    trial = (prior or {}).get("trial") or candidate
    result: Row = {"posterior": model}
    if not trial:
        return result
    symbol = trial["symbol"]
    opening = trial["entry"] == str(entry)
    schedules = {}
    for key, book in pairs.items():
        # Recheck all required sales. Only the assigned parent can add to exposure.
        allowed = {
            s: ds
            for s, ds in rows.items()
            if ds[key]["code"] in books.SELLS or (s == symbol and (opening or s in book["pending"]))
        }
        schedules[key] = books.schedule(key, book, allowed, signals, entry)
    if opening:
        trial["due"] = schedules["trialB"]["pending"][symbol]["due"]
        trial["prediction"] = signals[symbol]["adaptive"]["base"]
    result["trial"] = {**trial, "books": pairs, "schedules": schedules}
    return result


def _update(model: Row, x: list[float], outcomes: Row) -> Row:
    # Limit the leverage of an extreme price move on the next forecast.
    return {
        **model,
        "trials": model["trials"] + 1,
        "precision": (np.array(model["precision"]) + np.outer(x, x)).tolist(),
        "rhs": {
            k: (np.array(v) + np.array(x) * np.clip(outcomes[k], -2000, 2000)).tolist()
            for k, v in model["rhs"].items()
        },
    }


def settle(day: date, prior: Row | None, plan: Row, ratios: Row) -> Row:
    model = (prior or {}).get("posterior") or initial()
    if "posterior" in plan and plan["posterior"] != model:
        raise ValueError("Timing forecast does not match prior settlement")
    result: Row = {"posterior": model}
    trial = plan.get("trial") or (prior or {}).get("trial")
    if not trial:
        return result
    schedules = plan.get("trial", {}).get("schedules", {})
    updated = {}
    for key, book in trial["books"].items():
        lane = "stress" if key.startswith("trialStress") else "base"
        scheduled = schedules.get(key, {"orders": {}, "pending": {}})
        updated[key] = books.execute(
            book, scheduled, ratios, books.RATES[lane] / 10000, plan.get("clusters", [])
        )
    trial = {**trial, "books": updated}
    trial.pop("schedules", None)
    if not plan:
        trial["unplanned"] = True
    if str(day) == trial["entry"]:
        s = trial["symbol"]
        trial["different"] = all(
            updated[p + "A"]["fills"][s] > updated[p + "B"]["fills"][s] + 1e-12
            for p in ("trial", "trialStress")
        )
    if str(day) < trial["due"]:
        result["trial"] = trial
        return result
    delta = {
        lane: (updated[p + "B"]["nav"] - updated[p + "A"]["nav"]) * 10000 / trial["approved"]
        for lane, p in (("base", "trial"), ("stress", "trialStress"))
    }
    trained = trial["different"] and not trial.get("unplanned")
    if trained:
        result["posterior"] = _update(model, trial["prediction"]["x"], delta)
    result["completedTrial"] = {**trial, "netSplitBps": delta, "trained": trained}
    return result
