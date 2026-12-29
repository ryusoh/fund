"""Synthetic investment horizons and known discrete probability scores."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts.analysis import valuation_distribution as study

NOW = datetime(2026, 1, 2, 16, tzinfo=timezone.utc)


def config(symbol, now, years=1):
    return {
        "symbol": symbol,
        "market": {
            "price": 100,
            "eps": 10,
            "currency": "USD",
            "marketDataUpdatedAt": now.isoformat(),
        },
        "model": {"preferences": {"horizon": years}},
        "scenarios": [
            {"id": "low", "prob": 0.1, "epsCagr": 0, "exitPe": 5},
            {"id": "high", "prob": 0.9, "epsCagr": 0, "exitPe": 15},
        ],
    }


def write(root, now, **years):
    (root / "index.json").write_text(json.dumps({"tickers": [{"symbol": s} for s in years]}))
    for s, y in years.items():
        (root / f"{s}.json").write_text(json.dumps(config(s, now, y)))


def prices(symbol, start, end):
    return {start: 100, end: 50}


def run(root, now=NOW, provider=prices):
    return study.run(root, root / "ledger", lambda: now, provider)


def plan(root, month="2026-01"):
    return study._read(root / "ledger/plans" / f"{month}.json")["snapshot"]


def test_native_horizon_cagr_and_entry_dates(tmp_path):
    write(tmp_path, NOW, A=1, B=5, C=7, D=10, VT=1)
    first = run(tmp_path)
    assert set(first["registered"]) == {"12", "60", "84", "120"}
    group = plan(tmp_path)["groups"][0]
    assert group["start"] == "2026-01-05" and group["end"] == "2027-01-05"
    row = group["rows"]["A"]
    assert row["states"] == [-0.5, 0.5]
    assert row["raw"] == row["adaptive"] == [0.1, 0.9]
    assert row["point"] == pytest.approx(0.4)
    five = plan(tmp_path)["groups"][1]
    assert five["rows"]["B"]["point"] == pytest.approx(1.4**0.2 - 1)
    assert five["rows"]["B"]["stateMean"] == pytest.approx(0.1 * 0.5**0.2 + 0.9 * 1.5**0.2 - 1)
    assert study._settle(five, prices)["squaredError"]["point"] == pytest.approx(
        (1.4**0.2 - 0.5**0.2) ** 2
    )
    assert study._settle(five, prices)["rows"]["B"]["annualized"] == pytest.approx(0.5**0.2 - 1)
    frozen = plan(tmp_path)
    write(tmp_path, NOW, D=1)
    assert run(tmp_path, NOW.replace(day=15))["registered"] == first["registered"]
    assert plan(tmp_path) == frozen


def test_discrete_score_and_bounded_optimization():
    assert study._crps([-0.5, 0.5], [0.1, 0.9], -0.5) == pytest.approx(0.81)
    assert study._crps([0.1, 0.1], [0.4, 0.6], 0.2) == pytest.approx(0.1)
    row = study._forecast(config("A", NOW), NOW)[1]
    row["adaptive"] = study._mix(row["raw"], 0.5)
    loss = study._loss(row, -0.5)
    assert loss["lossBrier"]["adaptive"] == pytest.approx(0.49)
    assert loss["crps"]["equal"] == pytest.approx(0.25)
    assert study._learn([loss]) == pytest.approx(0.2)
    assert study._learn([study._loss(row, 0.5)]) == 0
    assert study._learn([{"crps": {"raw": 1, "equal": 1, "mid": 1}}]) == 0
    # Three losses and seven gains favor a 30% downside probability.
    assert study._learn([loss] * 3 + [study._loss(row, 0.5)] * 7) == pytest.approx(0.5 * 10 / 14)


def test_exact_close_and_observation_lag_with_changed_universe(tmp_path):
    write(tmp_path, NOW, A=1, B=1)
    run(tmp_path)
    due = NOW.replace(year=2027, day=5)
    write(tmp_path, due)
    assert not run(tmp_path, due, lambda *_: pytest.fail("too early"))["assessment"]
    assert not run(tmp_path, due + timedelta(days=1))["assessment"]
    score = study._read(tmp_path / "ledger/scores/2026-01-12m.json")["snapshot"]
    assert set(score["rows"]) == {"A", "B"}
    later = due + timedelta(days=2)
    write(tmp_path, later, C=1, D=5)
    report = run(tmp_path, later, lambda *_: pytest.fail("already settled"))
    assert report["assessment"]["12"]["disjoint"] == 1
    assert report["assessment"]["12"]["annualizationWindows"] == 1
    assert report["assessment"]["12"]["annualizationMse"]["stateMean"] == pytest.approx(0.9**2)
    assert report["registered"]["12"]["equalShare"] == pytest.approx(0.2)
    assert report["registered"]["60"]["equalShare"] == 0
    learned = plan(tmp_path, "2027-01")["groups"][0]
    assert learned["training"] == [study._hash(score)]
    assert learned["rows"]["C"]["adaptive"] == pytest.approx([0.18, 0.82])


def test_missing_quote_defers_whole_group_and_suspends_only_affected_horizon(tmp_path):
    write(tmp_path, NOW, A=1, B=1)
    run(tmp_path)
    later = NOW.replace(year=2027, day=6)
    write(tmp_path, later, C=1, D=5)

    def missing(symbol, start, end):
        return (
            {start: 100, end + timedelta(days=1): 60}
            if symbol == "B"
            else prices(symbol, start, end)
        )

    report = run(tmp_path, later, missing)
    assert report["gaps"] == {"12": {"2026-01": "Missing scheduled close for B"}}
    assert report["registered"]["12"]["suspended"]
    assert not report["registered"]["60"]["suspended"]
    assert not (tmp_path / "ledger/scores").exists()
    original = plan(tmp_path, "2027-01")
    assert not run(tmp_path, later + timedelta(days=1))["gaps"]
    assert plan(tmp_path, "2027-01") == original


def test_purge_overlapping_periods():
    periods = [{"start": x, "end": y} for x, y in (("a", "c"), ("b", "d"), ("c", "e"), ("d", "f"))]
    assert study._periods(list(reversed(periods))) == [periods[0], periods[3]]


def test_refuse_future_and_mislinked_scores(tmp_path):
    write(tmp_path, NOW, A=1)
    run(tmp_path)
    later = NOW.replace(year=2027, day=10)
    run(tmp_path, later)
    with pytest.raises(ValueError, match="observation"):
        run(tmp_path, later - timedelta(days=1))
    path = tmp_path / "ledger/scores/2026-01-12m.json"
    score = study._read(path)["snapshot"]
    study._save(path, score | {"plan": "wrong"}, replace=True)
    with pytest.raises(ValueError, match="Wrong"):
        run(tmp_path, later)


def test_invalid_snapshots_are_excluded_and_retried(tmp_path):
    write(tmp_path, NOW, A=1, B=1, C=1, D=1, E=1, F=1, G=1, H=1)
    for symbol in "ABCDEFGH":
        cfg = config(symbol, NOW)
        prefs = cfg["model"]["preferences"]
        if symbol == "A":
            cfg["market"]["currency"] = "EUR"
        if symbol == "B":
            prefs["overrides"] = {"price": 500}
        if symbol == "C":
            prefs["horizon"] = 0.01
        if symbol == "D":
            cfg["symbol"] = "other"
        if symbol == "E":
            cfg["scenarios"][0]["prob"] = 0.5
        if symbol == "F":
            cfg["market"]["marketDataUpdatedAt"] = (NOW + timedelta(minutes=1)).isoformat()
        if symbol == "G":
            prefs["overrides"] = {"epsAsOf": "2027-01-01"}
        if symbol == "H":
            cfg["market"]["marketDataUpdatedAt"] = (NOW - timedelta(days=8)).isoformat()
        (tmp_path / f"{symbol}.json").write_text(json.dumps(cfg))
    report = run(tmp_path)
    assert len(report["excluded"]) == 8 and not report["registered"]
    assert not (tmp_path / "ledger/plans").exists()
    write(tmp_path, NOW, A=1)
    assert run(tmp_path)["registered"]["12"]["count"] == 1


def test_clock_boundary_and_duplicate_symbols(tmp_path):
    write(tmp_path, NOW, A=1)
    with pytest.raises(ValueError, match="Timezone"):
        run(tmp_path, NOW.replace(tzinfo=None))

    def rollover(stamp):
        clock = iter([stamp, stamp + timedelta(days=1)])
        study.run(tmp_path, tmp_path / "ledger", lambda: next(clock), prices)

    with pytest.raises(ValueError, match="registration"):
        rollover(NOW)
    run(tmp_path)
    with pytest.raises(ValueError, match="settlement"):
        rollover(NOW.replace(year=2027, day=10))
    (tmp_path / "index.json").write_text('{"tickers":[{"symbol":"A"},{"symbol":"A"}]}')
    with pytest.raises(ValueError, match="Duplicate"):
        run(tmp_path, NOW.replace(month=2))


def test_cli_surfaces_empty_coverage(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "ROOT", tmp_path)
    directory = tmp_path / "data/analysis"
    directory.mkdir(parents=True)
    write(directory, NOW)
    with pytest.raises(SystemExit):
        study.main()


def test_refuse_future_plan_and_invalid_overrides(tmp_path):
    write(tmp_path, NOW, A=1)
    run(tmp_path)
    with pytest.raises(ValueError, match="Future or misplaced"):
        run(tmp_path, NOW - timedelta(days=1))
    cfg = config("A", NOW)
    cfg["model"]["preferences"]["overrides"] = None
    with pytest.raises(ValueError, match="Invalid overrides"):
        study._forecast(cfg, NOW)


def test_later_gap_blocks_existing_learned_weight_until_complete(tmp_path):
    write(tmp_path, NOW, A=1)
    run(tmp_path)
    feb = NOW.replace(month=2)
    write(tmp_path, feb, A=1)
    run(tmp_path, feb)
    jan_next = NOW.replace(year=2027, day=10)
    write(tmp_path, jan_next)
    run(tmp_path, jan_next)
    blocked = jan_next.replace(month=2)
    write(tmp_path, blocked, A=1)
    report = run(tmp_path, blocked, lambda *_: {})
    assert report["assessment"]["12"]["completed"] == 1
    assert report["registered"]["12"]["equalShare"] == 0
    assert plan(tmp_path, "2027-02")["groups"][0]["training"] == []
    run(tmp_path, blocked + timedelta(days=1))
    march = blocked.replace(month=3)
    write(tmp_path, march, A=1)
    resumed = run(tmp_path, march)
    assert resumed["assessment"]["12"]["completed"] == 2
    assert resumed["assessment"]["12"]["disjoint"] == 1
    assert resumed["registered"]["12"]["equalShare"] == pytest.approx(0.2)


def test_original_horizon_support_and_unanticipated_loss(tmp_path):
    # Zero-mass loss state must not disguise the absence of any downside support.
    row = dict(states=[0.3, -0.2, 0.01, 0.3], raw=[0.25, 0, 0.75, 0])
    support = study._support(row)
    assert support["zeroLossSupport"] and support["conditionalLoss"] is None
    assert (support["q10"], support["q90"], support["intervalMass"]) == (0.01, 0.3, 1)
    bad = study._coverage(row, -0.45)
    assert bad["unexpectedLoss"] == bad["belowMinimum"] == 1
    assert bad["covered"] == 0 and bad["realizedLoss"] == 0.45
    assert study._coverage_history([{}]) == dict(unmeasured=1, windows=0, mean=None)
    write(tmp_path, NOW, A=5)
    forecast = run(tmp_path)["registered"]["60"]["support"]["A"]
    assert forecast["conditionalLoss"] == pytest.approx(1 - 0.5**0.2)
    assert forecast["lossProbability"] == 0.1 and forecast["intervalMass"] == 1
    group = plan(tmp_path)["groups"][0]
    score = study._settle(group, prices)
    assert score["coverage"]["covered"] == 1
    assert study._coverage_history([score, {}])["mean"] == score["coverage"]
    with pytest.raises(ValueError, match="mass"):
        study._support(dict(states=[0], raw=[0.01]))
