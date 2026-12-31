"""Prospective state estimates and decision-level timing comparisons."""

from datetime import date, timedelta

import numpy as np
import pytest

from scripts.analysis import timing_books as books
from scripts.analysis import timing_evaluation as review
from scripts.analysis import timing_forecast as state
from scripts.analysis import timing_learning as learn
from scripts.analysis import valuation_timing as timing

ENTRY = date(2026, 1, 12)
DAYS = timing._sessions(ENTRY, date(2026, 1, 21))


def panel():
    days = timing._sessions(date(2025, 1, 1), ENTRY - timing.DAY)
    histories = {}
    for symbol in ("AAA", "VT"):
        bars = []
        for i, day in enumerate(days):
            c = 100 * (1.01**i if symbol == "AAA" else 1)
            bars.append(dict(d=str(day), o=c, h=c * 1.02, l=c * 0.98, c=c))
        histories[symbol] = {"symbol": symbol, "daily": {"bars": bars, "openAt": str(ENTRY)}}
    return histories


def test_disjoint_training_labels_and_predictions_use_only_completed_bars(monkeypatch):
    histories = panel()
    calls = []
    original = state._state

    def observe(levels, end, length):
        calls.append((end, length))
        return original(levels, end, length)

    monkeypatch.setattr(state, "_state", observe)
    forecast = state.predict(histories, "AAA", ENTRY)
    n = len(histories["AAA"]["daily"]["bars"])
    starts = list(range(n - 6, 20, -6))
    assert forecast["windows"] == len(starts)
    assert calls == (
        [(i - 1, window) for i in starts for window in (5, 20)]
        + [(i + 5, 5) for i in starts]
        + [(n - 1, 5), (n - 1, 20)]
    )
    assert forecast["dailyVolatility"] == pytest.approx(0)
    assert forecast["relativeToVT"] == pytest.approx(1.01**5 - 1)
    assert forecast["tradingRange"] == pytest.approx(1.01**4 * 1.02 / 0.98 - 1)
    assert state.predict(histories, "AAA", ENTRY + timing.DAY) is None
    histories["VT"]["daily"]["bars"] = histories["VT"]["daily"]["bars"][-141:]
    assert state.predict(histories, "AAA", ENTRY)["windows"] == 20
    histories["VT"]["daily"]["bars"].pop(0)
    assert state.predict(histories, "AAA", ENTRY) is None


@pytest.mark.parametrize("bad", ["gap", "future", "symbol", "missing", "range", "nan", "bool"])
def test_no_state_on_unmatched_or_invalid_history(bad):
    histories = panel()
    bars = histories["VT"]["daily"]["bars"]
    if bad == "gap":
        bars.pop(-2)
    elif bad == "future":
        bars.append({**bars[-1], "d": str(ENTRY)})
    elif bad == "symbol":
        histories["VT"]["symbol"] = "AAA"
    elif bad == "missing":
        del bars[-1]["h"]
    elif bad == "range":
        bars[-1]["h"] = 0
    elif bad == "nan":
        bars[-1]["c"] = np.nan
    else:
        bars[-1]["l"] = True
    assert state.predict(histories, "AAA", ENTRY) is None


def trained(predictive, value):
    model = learn.initial(predictive=predictive)
    x = [1.0] + [0.0] * (len(model["features"]) - 1)
    for _ in range(learn.MIN_TRIALS):
        model = learn._update(model, x, dict.fromkeys(books.RATES, value))
    return {**model, "trainedThrough": "2025-12-30" if predictive else "2026-01-09"}


def prior_score():
    return {
        "digest": "previous",
        "snapshot": {
            "session": "2026-01-09",
            "books": learn.positions(None),
            "posterior": trained(False, 1500),
            "statePosterior": trained(True, -1500),
        },
    }


def register(previous, day, *, cap=1, cancel=False, missing=False):
    prior = previous["snapshot"]
    current = learn.positions(prior)
    pairs = learn.paired_books(prior, current)
    positions = current | pairs | review.positions(prior)
    study = {"rsi": 50, "percentB": 0.5, "bandwidth": 0, "nine": 0}
    signal = {
        "weak": False,
        "stock": 0,
        "sector": 0,
        "technicals": {"daily": study, "weekly": study},
        "state": None if missing else dict.fromkeys(state.TARGETS, 0.0),
    }
    s = "BBB" if day == DAYS[-1] else "AAA"
    signals = {s: signal} if day == ENTRY else {s: {"weak": False}}
    rows = {
        s: {
            k: {
                "code": (
                    "ADD"
                    if day in (ENTRY, DAYS[-1]) or (s in b["pending"] and not cancel)
                    else "WATCH"
                ),
                "zone": "BUY",
                "target": 0.2,
                "cap": 0.25,
            }
            for k, b in positions.items()
        }
    }
    plan = learn.register(prior, day, rows, signals, current, pairs)
    plan.update(
        signals=signals,
        decisions=rows,
        clusters=[{"warn": cap, "tickers": ["AAA"]}],
        schedules={k: books.schedule(k, b, rows, signals, day) for k, b in current.items()},
    )
    plan["evaluation"] = review.register(day, prior, current, plan)
    return {"snapshot": plan, "digest": "registered"}


def quotes(symbol, start, end):
    return {d: (90 if symbol == "AAA" and d > ENTRY else 100) for d in timing._sessions(start, end)}


@pytest.mark.parametrize("cancel", [False, True])
def test_one_override_counted_once_despite_subsequent_fill_differences(cancel):
    previous = prior_score()
    scores = []
    for day in DAYS:
        plan = register(previous, day, cancel=cancel)
        score = timing._settle(day, previous, plan, quotes)
        scores.append(score)
        previous = {"snapshot": score, "digest": "prior"}
        if day == ENTRY:
            pending = review.summarize(scores)["base"]["predictive"]["decisions"]
            assert pending["pending"] == 1 and pending["scored"] == 0
            assert len(score["comparisons"]) == 4
            assert score["books"]["baseF"]["fills"]["AAA"] > score["books"]["baseE"]["fills"]["AAA"]
        if day == DAYS[5]:
            assert len(score["completedComparisons"]) == 4
            assert score["statePosterior"]["trials"] == score["posterior"]["trials"] == 13
            assert score["statePosterior"]["trainedThrough"] == str(day)
            assert bool(score["books"]["baseE"]["fills"]) != cancel
    summary = review.summarize(scores)
    for lane in books.RATES:
        e, f = (summary[lane][name] for name in ("adaptive", "predictive"))
        assert e["differentDays"] == f["differentDays"] == (2 if cancel else 3)
        assert f["incrementBps"]["F-E"] < 0
        for rule in (e, f):
            stats = rule["decisions"]
            assert stats["eligible"] == 2 and stats["overrideRate"] == 0.5
            assert (
                stats["forecasts"]
                == stats["explicitCalls"]
                == stats["overrides"]
                == stats["scored"]
                == 1
            )
            assert stats["pending"] == stats["excluded"] == 0
            assert stats["byYear"]["2026"]["eligible"] == 2
        benefit = e["decisions"]["byTrainingAgeDays"]["1-7"]["meanBenefitBps"]
        rate = books.RATES[lane] / 10000
        immediate = 0.2 / (1 + 0.2 * rate)
        # The next registration reduces the ceiling before the 10% drop at that close.
        second = 0 if cancel else 0.2 * (1 - 0.1 * rate) - 0.1
        expected = ((immediate - 0.1) * (0.10 + rate) - second * rate) * 10000 / 0.2
        assert benefit == pytest.approx(expected)
        assert f["decisions"]["byTrainingAgeDays"]["8-30"]["meanBenefitBps"] == pytest.approx(
            -benefit
        )
        assert e["decisions"]["meanWithoutBestWinBps"] is None
        assert f["decisions"]["meanWithoutBestWinBps"] == pytest.approx(-benefit)


def test_no_fake_net_benefits_on_unplanned_or_unfunded_orders():
    previous = prior_score()
    plan = register(previous, ENTRY, cap=0)
    blocked = timing._settle(ENTRY, previous, plan, quotes)
    assert not blocked["comparisons"]
    assert review.summarize([blocked])["base"]["adaptive"]["decisions"]["excluded"] == 1
    opening = timing._settle(ENTRY, previous, register(previous, ENTRY), quotes)
    previous = {"snapshot": opening, "digest": "prior"}
    with pytest.raises(ValueError, match="Missing pending"):
        review.settle(DAYS[1], opening, {"evaluation": {}}, {})
    gap = timing._settle(DAYS[1], previous, None, quotes)
    assert not gap["comparisons"]
    assert gap["statePosterior"] == opening["statePosterior"]
    stats = review.summarize([opening, gap])["stress"]["predictive"]["decisions"]
    assert stats["excluded"] == 1 and stats["meanBenefitBps"] is None


def test_predictive_guard_and_fallback():
    prior = prior_score()
    plan = register(prior, ENTRY, missing=True)
    snapshot = plan["snapshot"]
    assert snapshot["trial"]["statePrediction"] is None
    assert "AAA" in snapshot["schedules"]["baseF"]["pending"]
    assert not snapshot["evaluation"]["decisions"][f"{ENTRY}/AAA/baseF"]["override"]
    snapshot["statePosterior"] = learn.initial(predictive=True)
    with pytest.raises(ValueError, match="Predictive timing forecast"):
        timing._settle(ENTRY, prior, plan, quotes)
    prior["snapshot"]["statePosterior"] = learn.initial()
    with pytest.raises(ValueError, match="Incompatible predictive"):
        register(prior, ENTRY)


def test_best_win_sensitivity_and_training_age():
    row = dict(override=True, forecast=True, call="split")
    values = [300, -100, 40]
    stats = review._metrics([{**row, "netBenefitBps": x} for x in values])
    assert stats["meanBenefitBps"] == 80 and stats["meanWithoutBestWinBps"] == -30
    assert review._age(ENTRY, {"trials": 1}) == "unknown"
    for days, bucket in ((7, "1-7"), (8, "8-30"), (30, "8-30"), (31, "31+")):
        assert (
            review._age(ENTRY, {"trials": 1, "trainedThrough": str(ENTRY - timedelta(days=days))})
            == bucket
        )
    with pytest.raises(ValueError, match="must precede"):
        review._age(ENTRY, {"trials": 1, "trainedThrough": str(ENTRY)})


def test_yearly_performance_rebases_on_inherited_wealth_and_prior_year_end():
    def score(day, adaptive, predictive=None):
        positions = {}
        for arm in (*books.ARMS, "E", "F"):
            if arm == "F" and predictive is None:
                continue
            nav = {"E": adaptive, "F": predictive}.get(arm, 1)
            positions["base" + arm] = dict(nav=nav, cost=0, traded=0, fills={})
        return {"session": day, "books": positions}

    history = [score("2025-12-30", 2), score("2025-12-31", 2, 2.2), score("2026-01-02", 2.2, 2.2)]
    summary = books._learned(history, "base", "F", "E")
    assert summary["netReturn"] == pytest.approx(0.1)
    assert summary["incrementBps"]["F-E"] == 0
    assert summary["byYear"]["2025"]["incrementBps"] == pytest.approx(1000)
    assert summary["byYear"]["2026"]["incrementBps"] == pytest.approx(-1000)
