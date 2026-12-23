"""Prospective risk registration and feedback with deterministic offline prices."""

import json
import sys
from datetime import date, datetime, timezone

import numpy as np
import pytest

from scripts.analysis import valuation_risk_forward as study

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
DUE = datetime(2027, 2, 2, 12, tzinfo=timezone.utc)
NAMES = ["A", "B", "C"]
CAPS = [((0, 1), 0.6)]


def quotes(symbol, start, end):
    assert symbol in NAMES + ["VT"]
    days = study._sessions(start, end)
    freq = ord(symbol[0]) - 64
    return {
        d: 100 + (2 if d < date(2026, 11, 1) else 7) * np.sin(freq * d.toordinal()) for d in days
    }


@pytest.fixture(autouse=True)
def universe(monkeypatch):
    monkeypatch.setattr(study, "_universe", lambda: (NAMES, [0.32, 0.5, 0.6], CAPS))


def run(root, now=NOW, provider=quotes):
    return study.run(root, 12.5, lambda: now, provider)


def plan(root, month="2027-01"):
    return study._read(root / "plans" / f"{month}.json")["snapshot"]


def test_freeze_before_entry_and_score_original_positions(tmp_path, monkeypatch):
    assert "registration" not in run(tmp_path, NOW.replace(day=21))
    first = run(tmp_path)
    frozen = plan(tmp_path)
    assert frozen["sessions"][0] == "2027-01-04"
    assert frozen["sessions"][-1] == "2027-02-01"
    assert frozen["historyDates"][-1] == "2026-12-21"
    assert len(frozen["historyDates"]) == 379
    assert frozen["learnedFastShare"] == 0.5
    for target in frozen["targets"].values():
        study.risk._check(np.array(target), np.array(frozen["limits"]), CAPS)
    monkeypatch.setattr(study, "_universe", lambda: pytest.fail("changed portfolio"))
    assert run(tmp_path, NOW.replace(day=29))["registration"] == first["registration"]
    assert plan(tmp_path) == frozen
    assert "registration" not in run(tmp_path, DUE.replace(day=1))
    assert not (tmp_path / "scores").exists()
    assert run(tmp_path, DUE)["priorScores"] == 0
    score = study._read(tmp_path / "scores/2027-01.json")["snapshot"]
    levels = np.array(score["levels"])
    control = np.array(frozen["targets"]["control"])
    gross = (levels[-1] / levels[0]) @ control
    assert score["arms"]["control"]["netReturn"] == pytest.approx(gross * 0.99875 / 1.00125 - 1)
    assert score["arms"]["control"]["doubleCostReturn"] == pytest.approx(
        gross * 0.9975 / 1.0025 - 1
    )
    assert score["realized"] == pytest.approx(
        np.var((levels[1:] / levels[:-1] - 1) @ control, ddof=1)
    )
    later = run(tmp_path, DUE.replace(day=3), lambda *_: pytest.fail("refetched"))
    assert later["meanAbsoluteError"] == score["absoluteError"]
    assert later["meanNetReturn"]["control"] == score["arms"]["control"]["netReturn"]


@pytest.mark.parametrize("missing", ["VT", "A"])
def test_retry_missing_session_without_shifting_or_backdating(tmp_path, missing):
    run(tmp_path)

    def partial(symbol, start, end):
        series = quotes(symbol, start, end)
        if symbol == missing:
            del series[sorted(series)[3]]
        return series

    assert "2027-01" in run(tmp_path, DUE, partial)["gaps"]
    assert not (tmp_path / "scores").exists()
    same_day = run(tmp_path, DUE.replace(day=23))
    assert not same_day["gaps"]
    assert same_day["registration"]["trainingPlans"] == []
    after = run(tmp_path, DUE.replace(month=3, day=23))
    assert len(after["registration"]["trainingPlans"]) == 1
    assert after["registration"]["learnedFastShare"] != 0.5
    assert plan(tmp_path, "2027-03")["learnedFastShare"] == 0.5
    assert not (tmp_path / "plans/2027-02.json").exists()


def test_gaps_suspend_updates_even_after_completed_month(tmp_path):
    run(tmp_path)
    run(tmp_path, NOW.replace(year=2027, month=1))
    run(tmp_path, DUE)

    def unavailable(symbol, start, end):
        if start.year == 2027:
            raise ValueError("offline")
        return quotes(symbol, start, end)

    report = run(tmp_path, DUE.replace(month=3, day=24), unavailable)
    assert report["priorScores"] == 1
    assert report["gaps"] and report["registration"]["learnedFastShare"] == 0.5


def test_reject_bad_inputs_and_utc_rollover(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="cost"):
        study.run(tmp_path, float("nan"), lambda: NOW, quotes)
    stamps = iter([NOW, NOW.replace(day=24)])
    with pytest.raises(ValueError, match="UTC"):
        study.run(tmp_path, 12.5, lambda: next(stamps), quotes)
    assert not (tmp_path / "plans").exists()
    monkeypatch.setattr(study, "_universe", lambda: (NAMES, [0.1] * 3, []))
    with pytest.raises(ValueError, match="caps"):
        run(tmp_path)


def test_reject_mislinked_or_future_results(tmp_path):
    run(tmp_path)
    run(tmp_path, DUE.replace(day=3))
    with pytest.raises(ValueError, match="observation date"):
        run(tmp_path, DUE)
    path = tmp_path / "scores/2027-01.json"
    score = study._read(path)["snapshot"]
    study._save(path, score | {"planDigest": "different"}, replace=True)
    with pytest.raises(ValueError, match="wrong portfolio"):
        run(tmp_path, DUE.replace(day=4))


def test_learning_bounds_and_direction():
    row = {"predicted": {"fast": 2, "slow": 1}, "realized": 2}
    assert 0.5 < study._learn([row]) < 0.9
    assert study._learn([row] * 100) == 0.9
    assert study._learn([row | {"realized": 1}] * 100) == 0.1


def test_cli_reports_incomplete_research(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["test", "--one-way-bps", "12.5"])
    monkeypatch.setattr(study, "run", lambda *_: {"gaps": {"2027-01": "missing"}})
    with pytest.raises(SystemExit):
        study.main()
    assert json.loads(capsys.readouterr().out)["gaps"]


def test_refuse_naive_clock_and_midnight_settlement(tmp_path):
    with pytest.raises(ValueError, match="timezone"):
        run(tmp_path, NOW.replace(tzinfo=None))
    run(tmp_path)
    stamps = iter([DUE, DUE.replace(day=3)])
    with pytest.raises(ValueError, match="UTC"):
        study.run(tmp_path, 12.5, lambda: next(stamps), quotes)
    assert not (tmp_path / "scores").exists()


def test_missing_training_session_cannot_drop_an_asset(tmp_path):
    def missing(symbol, start, end):
        series = quotes(symbol, start, end)
        if symbol == "A":
            series[end] = np.nan
        return series

    with pytest.raises(ValueError, match="Incomplete"):
        run(tmp_path, NOW, missing)
    assert not (tmp_path / "plans").exists()
