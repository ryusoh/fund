"""Decision-to-decision books on artificial data and dated prices."""

from datetime import datetime, timezone

import numpy as np
import pytest

from scripts.analysis import valuation_turnover as t


def clock(day):
    return lambda: datetime.fromisoformat(day).replace(tzinfo=timezone.utc)


def parent(root, day, names="AB", bps=100, mark=True):
    stamp = clock(day)().isoformat()
    source = root / "valuation_learning"
    candidates = [dict(symbol=s, marketFetchedAt=stamp if mark else None) for s in names]
    daily = t._save(
        source / "daily" / f"{day}.json",
        dict(screen=dict(generatedAt=stamp, candidates=candidates)),
    )
    rows = {s: dict(allocation=dict.fromkeys(t.CONTROLS, 1 / len(names))) for s in names}
    return t._save(
        source / "plans" / f"{day[:7]}.json",
        dict(
            registeredAt=stamp,
            version=t.VERSION,
            roundTripBps=bps,
            rows=rows,
            dailyDigest=daily["digest"],
        ),
    )


def provider(s, start, end):
    levels = dict.fromkeys(t.grid._sessions(start, end), 10.0)
    if s == "A" and start.month == 1:
        levels[end] = 20.0
    if s == "B" and start.month == 2:
        levels[end] = 20.0
    if s == "VT":
        levels[end] = 11.0
    return levels


def register(root, *days):
    for day in days:
        parent(root, day)
        assert t.run(root, clock(day), provider)["registration"] == "registered"


def test_drift_speed_net_costs_and_training_cutoff(tmp_path):
    state = tmp_path / "valuation_turnover"
    register(tmp_path, "2024-01-02", "2024-02-01")
    assert not t.run(tmp_path, clock("2024-02-02"), provider)["intervals"]
    report = t.run(tmp_path, clock("2024-02-03"), provider)
    assert report["intervals"] == 1 and report["registration"] == "already frozen"
    first = t._read(state / "scores/2024-02.json")
    book = first["snapshot"]["books"]["adaptive"]
    assert book["ending"] == pytest.approx({"A": 2 / 3, "B": 1 / 3})
    assert book["net"] == pytest.approx(1.5 / 1.005 - 1)
    assert report["summary"]["half"]["maxDrawdown"] == pytest.approx(1 / 1.005 - 1)
    register(tmp_path, "2024-03-01", "2024-04-01")
    second = t._read(state / "scores/2024-03.json")
    books = second["snapshot"]["books"]
    assert books["half"]["weights"]["A"] == pytest.approx(7 / 12)
    assert books["learned"]["weights"]["A"] == pytest.approx(13 / 24)
    assert books["adaptive"]["traded"] == pytest.approx(1 / 3)
    assert books["half"]["traded"] < books["learned"]["traded"] < books["adaptive"]["traded"]
    assert books["adaptive"]["net"] == pytest.approx(1.5 * (1 - 0.005 / 3) - 1)
    assert t._read(state / "plans/2024-04.json")["snapshot"]["training"] == [first["digest"]]
    register(tmp_path, "2024-05-01")
    plan = t._read(state / "plans/2024-05.json")["snapshot"]
    assert plan["speed"] == pytest.approx(0.8)
    assert plan["training"] == [first["digest"], second["digest"]]
    report = t.run(tmp_path, clock("2024-05-01"), None)
    assert report["intervals"] == 3
    assert report["summary"]["VT"]["netReturn"] == pytest.approx(1.1**3 - 1)
    assert (
        report["summary"]["adaptive"]["doubleCostReturn"]
        < report["summary"]["adaptive"]["netReturn"]
    )
    assert report["through"] == "2024-04-02" and not report["livePromotion"]


def test_missing_session_blocks_successors_then_recovers_without_rewriting(tmp_path):
    register(tmp_path, "2024-01-02", "2024-02-01")
    state = tmp_path / "valuation_turnover"
    original = t._read(state / "plans/2024-02.json")

    def missing(s, start, end):
        prices = provider(s, start, end)
        if s == "A":
            del prices[start + t.grid.DAY]
        return prices

    parent(tmp_path, "2024-04-01", "BC")
    report = t.run(tmp_path, clock("2024-04-01"), missing)
    assert report["gap"] == "Incomplete adjusted closes for A"
    assert not report["summary"] and not (state / "scores").exists()
    assert t._read(state / "plans/2024-04.json")["snapshot"]["training"] == []
    report = t.run(tmp_path, clock("2024-04-03"), provider)
    assert report["intervals"] == 2 and not report["gap"]
    assert t._read(state / "plans/2024-02.json") == original
    register(tmp_path, "2024-05-01")
    t.run(tmp_path, clock("2024-05-03"), provider)
    row = t._read(state / "scores/2024-05.json")["snapshot"]
    assert row["names"] == ["B", "C", "VT"]
    # B starts at 5/12, doubles to 10/17, then retains half its weight.
    assert row["books"]["half"]["weights"] == pytest.approx({"A": 0, "B": 11 / 17, "C": 6 / 17})
    assert "A" not in row["books"]["half"]["ending"]


def test_clocks_costs_and_evidence(tmp_path):
    day = "2024-01-02"
    assert t.run(tmp_path, clock(day))["registration"] == "awaiting monthly plan"
    parent(tmp_path, day, mark=False)
    assert t.run(tmp_path, clock(day))["registration"] == "unverified market timestamps"
    assert t.run(tmp_path, clock("2024-01-03"))["registration"] == "missed registration day"
    with pytest.raises(ValueError, match="Invalid monthly plan"):
        t.run(tmp_path, clock("2024-01-01"))
    times = iter([clock(day)(), clock("2024-01-03")()])
    with pytest.raises(ValueError, match="UTC day"):
        t.run(tmp_path, lambda: next(times))
    with pytest.raises(ValueError, match="allocation"):
        t._targets({"rows": {}})
    path = tmp_path / "valuation_learning/daily/2024-01-02.json"
    t._save(path, {}, replace=True)
    with pytest.raises(ValueError, match="Wrong daily"):
        t.run(tmp_path, clock(day))

    register(tmp_path, "2024-02-01")
    parent(tmp_path, "2024-03-01", bps=0)
    with pytest.raises(ValueError, match="cost"):
        t.run(tmp_path, clock("2024-03-01"))


def test_chain_tamper_and_same_entry(tmp_path):
    register(tmp_path, "2024-05-31")
    parent(tmp_path, "2024-06-01")
    assert t.run(tmp_path, clock("2024-06-01"))["registration"] == "no intervening session"
    register(tmp_path, "2024-07-01")
    state = tmp_path / "valuation_turnover"
    t.run(tmp_path, clock("2024-07-03"), provider)
    t._save(state / "scores/2024-07.json", {"plans": []}, replace=True)
    with pytest.raises(ValueError, match="score chain"):
        t.run(tmp_path, clock("2024-07-04"))
    (state / "plans/2024-05.json").unlink()
    with pytest.raises(ValueError, match="plan chain"):
        t.run(tmp_path, clock("2024-07-04"))


def test_no_trade_and_forced_sale():
    levels = np.array([[1.0, 1.0], [0.1, 10.0]])
    old = {"A": 1.0}
    held = t._book(["A", "B"], levels, old, old, 0.5, 0.01)
    assert held["traded"] == 0
    assert held["net"] == pytest.approx(-0.9)
    switch = t._book(["A", "B"], levels, old, {"B": 1.0}, 0.5, 0.01)
    assert switch["net"] == pytest.approx(10 * 0.99 / 1.01 - 1)
    assert switch["effectiveNames"] == 1


def test_midnight_and_source_integrity(tmp_path):
    register(tmp_path, "2024-01-02", "2024-02-01")
    times = iter([clock("2024-02-03")(), clock("2024-02-04")()])
    with pytest.raises(ValueError, match="UTC day"):
        t.run(tmp_path, lambda: next(times), provider)
    path = tmp_path / "valuation_turnover/scores/2024-02.json"
    assert not path.exists()
    t.run(tmp_path, clock("2024-02-03"), provider)
    score = t._read(path)["snapshot"]
    t._save(path, score | {"observed": "2024-02-01"}, replace=True)
    with pytest.raises(ValueError, match="Invalid score"):
        t.run(tmp_path, clock("2024-02-04"), provider)
    t._save(tmp_path / "valuation_learning/plans/2024-01.json", {}, replace=True)
    with pytest.raises(ValueError, match="Changed monthly"):
        t.run(tmp_path, clock("2024-02-04"), provider)
