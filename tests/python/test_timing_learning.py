"""Point-in-time market inputs and adaptive execution with real calendars and synthetic quotes."""

from datetime import date, datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from scripts.analysis import daily_bars as daily
from scripts.analysis import timing_books as books
from scripts.analysis import timing_learning as learn
from scripts.analysis import valuation_timing as timing

START = date(2026, 1, 12)
END = date(2026, 1, 20)
NOW = datetime(2026, 1, 12, 21, 30, tzinfo=timezone.utc)


def feed(days, *, symbol="AAA", o=10, h=12, low=9, c=11):
    frame = pd.DataFrame({"Open": o, "High": h, "Low": low, "Close": c}, index=pd.to_datetime(days))
    return SimpleNamespace(
        history=lambda **kwargs: frame,
        history_metadata={
            "symbol": symbol,
            "exchangeTimezoneName": "America/New_York",
            "currency": "USD",
        },
    )


def test_completed_bars_session_hours_and_wilder():
    days = timing._sessions(date(2025, 6, 1), START - timing.DAY)
    history = {"daily": daily.capture(feed(days), "AAA", NOW)}
    assert history["daily"]["bars"][-1]["weekEnd"]
    assert history["daily"]["closeAt"] == "2026-01-12T16:00:00-05:00"
    features = daily.features(history, START)
    assert (
        features["weekly"]
        == features["daily"]
        == {"rsi": 50, "percentB": 0.5, "bandwidth": 0, "nine": 0}
    )
    assert daily.features(history, START + timing.DAY) is None
    history["daily"]["bars"].pop()
    assert daily.features(history, START) is None
    short = daily.capture(feed(days[-2:]), "AAA", NOW)
    assert daily.features({"daily": short}, START) is None
    assert "13:00" in daily._hours(date(2026, 11, 27))["closeAt"]
    assert "13:00" in daily._hours(date(2026, 12, 24))["closeAt"]
    assert "16:00" in daily._hours(date(2026, 11, 20))["closeAt"]
    assert daily._indicators(list(range(100, 115)) + [101])["rsi"] == pytest.approx(50)
    sample = [105, 104, 103, 102, 101, 106, 107, 108, 109, 110, 111, 112, 113, 114]
    assert daily._indicators(sample)["nine"] == 1
    assert daily._indicators([210 - x for x in sample])["nine"] == -1
    assert daily._indicators(sample + [115])["nine"] == 0
    rising = daily._indicators(list(range(100, 120)))
    assert rising["percentB"] == pytest.approx(0.5 + 9.5 / (4 * 33.25**0.5))
    assert rising["bandwidth"] == pytest.approx(4 * 33.25**0.5 / 109.5)


def test_capture_never_fills_or_uses_partial_or_wrong_bars(monkeypatch):
    last = date(2026, 1, 9)
    for bad in (
        feed([last], symbol="BBB"),
        feed([last], c=99),
        feed([last], o=float("nan")),
        feed([last, last]),
        feed([START]),
        feed([last - timing.DAY]),
        feed([last - 2 * timing.DAY, last]),
    ):
        with pytest.raises(ValueError):
            daily.capture(bad, "AAA", NOW)
    assert daily.capture(feed([START]), "AAA", NOW.replace(hour=22))["bars"][-1]["d"] == str(START)
    data = {"symbol": "AAA"}
    daily.attach(data, lambda _: None)
    assert "daily" not in data
    monkeypatch.setattr(daily, "capture", lambda *_: {"ok": True})
    daily.attach(data, lambda _: None)
    assert data["daily"]["ok"]


def test_cost_disagreement_and_minimum_sample_keep_control():
    x = [1.0] + [0.0] * 8
    for base, stress, expected in ((1000, 900, "split"), (-1000, -900, "full"), (900, -900, None)):
        m = learn.initial()
        for _ in range(learn.MIN_TRIALS):
            assert learn.forecast(m, x)["action"] is None
            m = learn._update(m, x, {"base": base, "stress": stress})
        pred = learn.forecast(m, x)
        assert pred["action"] == expected
        assert pred["netSplitBps"]["base"] == pytest.approx(base / 2)
        for weak in [True, False]:
            s = {"weak": weak, "adaptive": {"base": pred}}
            assert books._stage("baseE", {}, s) == (
                weak if expected is None else expected == "split"
            )
            assert books._stage("baseC", {}, s) == weak
    assert learn._update(learn.initial(), x, {"base": 99000, "stress": 1})["rhs"]["base"][0] == 2000


def trial_inputs(prior, day, *, cap=1, cancel=False):
    current = learn.positions(prior)
    pairs = learn.paired_books(prior, current)
    rows = {
        "AAA": {
            key: {"zone": "BUY", "code": "WATCH" if cancel else "ADD", "target": 0.2, "cap": cap}
            for key in current | pairs
        }
    }
    study = {"rsi": 30, "nine": -1, "percentB": 0.1, "bandwidth": 0.3}
    signals = {
        "AAA": {
            "weak": True,
            "stock": -0.07,
            "sector": 0.03,
            "technicals": {"daily": study, "weekly": study},
        }
    }
    plan = learn.register(prior, day, rows, signals, current, pairs)
    return plan, signals


@pytest.mark.parametrize("mode", ["normal", "cancel", "gap", "no-fill"])
def test_matched_trial_rechecks_eligibility_and_updates_once(mode):
    prior = None
    days = timing._sessions(START, END)
    for i, day in enumerate(days):
        plan, sig = trial_inputs(prior, day, cancel=(mode == "cancel" and i == 1))
        trial = plan["trial"]
        assert trial["entry"] == str(START) and trial["due"] == str(END)
        assert trial["prediction"]["x"][6:8] == [-1, -1]
        if i == 0:
            assert trial["schedules"]["trialA"]["orders"]["AAA"]["amount"] == 0.2
            assert trial["schedules"]["trialB"]["orders"]["AAA"]["amount"] == 0.1
        elif mode == "cancel":
            assert not trial["schedules"]["trialB"]["orders"]
        if mode == "gap" and i == 1:
            plan = {}
        elif mode == "no-fill":
            plan["clusters"] = [{"warn": 0, "tickers": ["AAA"]}]
        result = learn.settle(day, prior, plan, {"AAA": 0.90 if i == 1 else 1.0})
        if day < END:
            assert result["posterior"]["trials"] == 0
        prior = {**result, "books": books.initial()}
    assert result["completedTrial"]["trained"] == (mode in ("normal", "cancel"))
    if mode == "normal":
        assert result["posterior"]["trials"] == 1
        assert 490 < result["completedTrial"]["netSplitBps"]["base"] < 510
        assert result["completedTrial"]["books"]["trialB"]["fills"]["AAA"] > 0
        next_plan, sig = trial_inputs(prior, END + timing.DAY)
        assert sig["AAA"]["adaptive"]["base"]["netSplitBps"]["base"] > 0
        assert next_plan["posterior"]["trials"] == 1
        assert next_plan["trial"]["entry"] == str(END + timing.DAY)
    with pytest.raises(ValueError, match="forecast"):
        learn.settle(day, prior, {"posterior": {}}, {})
    prior["posterior"]["version"] = "unknown"
    with pytest.raises(ValueError, match="Incompatible"):
        trial_inputs(prior, END + timing.DAY)
