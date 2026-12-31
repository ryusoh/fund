"""Prospective shadow execution with synthetic valuation snapshots and trading sessions."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from scripts.analysis import timing_books as books
from scripts.analysis import valuation_daily
from scripts.analysis import valuation_timing as timing

NOW = datetime(2026, 1, 12, 12, tzinfo=timezone.utc)
ENTRY = NOW.date()
STATE = ".agents/state/valuation_timing"


def config(s, multiple=1.3):
    return {
        "symbol": s,
        "market": {
            "currency": "USD",
            "price": 100,
            "eps": 4,
            "marketDataUpdatedAt": NOW.isoformat(),
        },
        "refresh": {
            "observedAt": NOW.isoformat(),
            "sizingUntil": (NOW + 20 * timing.DAY).isoformat(),
            "valuationUntil": (NOW + 20 * timing.DAY).isoformat(),
        },
        "risk": {"volatility": 0.1},
        "position": {"constraints": {"maxWeight": 0.2}},
        "model": {"preferences": {"horizon": 1, "kellyScale": 0.5}},
        "scenarios": [{"prob": 1, "name": "base", "multiple": multiple}],
    }


def prices(s, start, end):
    return {
        d: (90 if s == "AAA" and d >= ENTRY - 3 * timing.DAY else 100)
        for d in timing._sessions(start, end)
    }


@pytest.fixture
def universe(tmp_path, monkeypatch):
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder.parent / "ticker_metadata.json").write_text('{"AAA":{"sector":"Technology"}}')
    (folder / "screener_public.json").write_text(
        '{"candidates":[{"symbol":"BBB","themeBucket":"ai_networking_silicon"}]}'
    )
    (folder / "risk_policy.json").write_text('{"thematicClusters":[]}')
    (folder / "event_flags.json").write_text('{"flags":[]}')
    monkeypatch.setattr(timing.snapshot, "verify", lambda *a, **k: None)

    def publish(*configs):
        tickers = {}
        for cfg in configs:
            s = cfg["symbol"]
            (folder / f"{s}.json").write_text(json.dumps(cfg))
            tickers[s] = {"config": timing.snapshot.digest(cfg)}
        monkeypatch.setattr(timing.snapshot, "read_manifest", lambda _: {"tickers": tickers})

    publish(config("AAA"), config("BBB", 1.14))
    return publish


def read_plan(root, day=ENTRY):
    return timing._read(root / STATE / "plans" / f"{day}_{day}.json")["snapshot"]


def read_score(root, day=ENTRY):
    return timing._read(root / STATE / "scores" / f"{day}.json")["snapshot"]


def test_decision_board_to_four_distinct_books(tmp_path, universe):
    assert "timing" in valuation_daily.STEPS
    report = timing.run(tmp_path, lambda: NOW, prices)
    assert report["registration"] == "registered" and not report["summary"]
    assert report["researchOnly"] and not report["livePromotion"]
    plan = read_plan(tmp_path)
    assert plan["signals"]["AAA"]["through"] == "2026-01-09"
    assert plan["signals"]["AAA"]["weak"] and not plan["signals"]["BBB"]["weak"]
    assert plan["decisions"]["AAA"]["baseA"]["code"] == "STRONG_BUY_INITIATE"
    assert plan["decisions"]["BBB"]["baseD"]["code"] == "BUY_INITIATE"
    expected = {"A": [], "B": ["AAA", "BBB"], "C": ["AAA"], "D": ["BBB"]}
    for arm, staged in expected.items():
        schedule = plan["schedules"]["base" + arm]
        assert sorted(schedule["pending"]) == staged
        assert {k: v["amount"] for k, v in schedule["orders"].items()} == {
            s: 0.1 if s in staged else 0.2 for s in ("AAA", "BBB")
        }
    universe(config("CCC"))
    again = timing.run(tmp_path, lambda: NOW, lambda *_: pytest.fail("No re-fetch"))
    assert again["planDigest"] == report["planDigest"]
    assert again["registration"] == "already registered"
    assert timing.run(tmp_path, lambda: NOW.replace(hour=18), prices)["sessions"] == 0
    scored = timing.run(tmp_path, lambda: NOW + timing.DAY, prices)
    assert scored["sessions"] == 1
    assert scored["missingHoldings"] == ["AAA", "BBB"]
    base = scored["summary"]["base"]
    assert base["arms"]["A"]["netReturn"] == pytest.approx(1 / (1 + 0.4 * 0.00125) - 1)
    assert base["arms"]["B"]["netReturn"] == pytest.approx(-0.2 * 0.00125)
    assert base["incrementBps"]["C-A"] > 0
    assert scored["summary"]["stress"]["arms"]["A"]["cost"] > base["arms"]["A"]["cost"]
    assert scored["summary"]["vtReturn"] == 0
    next_plan = read_plan(tmp_path, ENTRY + timing.DAY)
    assert next_plan["schedules"]["baseC"]["cancelled"]["AAA"]["reason"] == "ABSENT"


def test_revalidation_deferred_execution_and_unbought_rally(tmp_path, universe):
    def rally(symbol, start, end):
        return {
            day: 108 if symbol == "AAA" and day > ENTRY else quote
            for day, quote in prices(symbol, start, end).items()
        }

    days = timing._sessions(ENTRY, date(2026, 1, 20))
    for day in days:
        cfg = config("AAA")
        cfg["market"]["marketDataUpdatedAt"] = day.isoformat() + "T10:00:00Z"
        universe(cfg)
        timing.run(tmp_path, lambda day=day: NOW.replace(day=day.day), rally)
        schedule = read_plan(tmp_path, day)["schedules"]["baseC"]
        if day < days[-1]:
            assert schedule["pending"]["AAA"]["due"] == "2026-01-20"
        if day in days[1:-1]:
            assert not schedule["orders"]
    assert schedule["orders"]["AAA"]["amount"] < 0.1
    assert schedule["orders"]["AAA"]["parent"] == "2026-01-12/AAA/baseC"
    assert not schedule["pending"]
    result = timing.run(tmp_path, lambda: NOW.replace(day=20, hour=23), rally)
    assert result["summary"]["base"]["incrementBps"]["C-A"] < -190
    assert result["through"] == "2026-01-20"
    assert read_score(tmp_path, days[-1])["books"]["baseC"]["fills"]["AAA"] > 0


def test_missing_marks_block_all_and_recover_without_backdating(tmp_path, universe):
    timing.run(tmp_path, lambda: NOW, prices)
    tomorrow = NOW + timing.DAY
    blocked = timing.run(tmp_path, lambda: tomorrow, lambda *_: {})
    assert blocked["gap"] and not blocked["sessions"] and blocked["planDigest"] is None
    recovered = timing.run(tmp_path, lambda: tomorrow + timing.DAY, prices)
    assert recovered["unplanned"] == [str(tomorrow.date())]
    assert recovered["sessions"] == 2 and not recovered["gap"]
    b = read_score(tmp_path, tomorrow.date())["books"]["baseC"]
    assert not b["pending"] and not b["fills"]
    first = tmp_path / STATE / "scores" / f"{ENTRY}.json"
    first.unlink()
    with pytest.raises(ValueError, match="Noncontiguous"):
        timing.run(tmp_path, lambda: tomorrow + timing.DAY, prices)


def test_no_technical_fallback_can_override_valuation(tmp_path, universe):
    held = config("HOLD")
    held["model"]["preferences"]["researchHold"] = "due diligence"
    stale = config("OLD")
    stale["refresh"]["sizingUntil"] = (NOW + timedelta(hours=2)).isoformat()
    universe(held, stale, config("AAA"), config("NEW"))
    report = timing.run(tmp_path, lambda: NOW, lambda *_: {})
    assert set(report["fallbacks"]) == {"AAA", "NEW"}
    plan = read_plan(tmp_path)
    assert plan["decisions"]["OLD"]["baseA"]["code"] == "BLOCKED"
    assert plan["decisions"]["HOLD"]["baseA"]["code"] == "WATCH_DATA"
    assert set(plan["schedules"]["baseC"]["orders"]) == {"AAA", "NEW"}
    assert not plan["schedules"]["baseC"]["pending"]
    for s in ("AAA", "NEW"):
        assert plan["schedules"]["baseC"]["orders"][s]["amount"] == 0.2


def test_mandatory_trim_exit_and_cancel_pending(tmp_path, universe):
    timing.run(tmp_path, lambda: NOW, prices)
    cap = config("BBB", 1.14)
    cap["position"]["constraints"]["maxWeight"] = 0.04
    broken = config("AAA")
    broken["decision_journal"] = [{"action": "EXIT", "date": str(ENTRY)}]
    broken["refresh"]["sizingUntil"] = None
    universe(broken, cap)
    timing.run(tmp_path, lambda: NOW + timing.DAY, prices)
    for proposal in read_plan(tmp_path, ENTRY + timing.DAY)["schedules"].values():
        assert not proposal["pending"]
        assert proposal["orders"]["AAA"]["code"] == "EXIT_BROKEN"
        assert proposal["orders"]["BBB"]["code"] == "TRIM_TO_CAP"
    timing.run(tmp_path, lambda: NOW + 2 * timing.DAY, prices)
    for book in read_score(tmp_path, ENTRY + timing.DAY)["books"].values():
        assert "AAA" not in book["assets"]
        assert book["assets"]["BBB"] == pytest.approx(book["nav"] * 0.04)
        assert book["cash"] > 0 and book["cost"] > 0


def test_competing_orders_costs_and_clusters():
    orders = {s: {"amount": 0.9, "target": 0.9} for s in ("X", "Y")}
    schedule = {"orders": orders, "pending": {}}
    initial = books.initial()["baseA"]
    full = books.execute(initial, schedule, {}, 0.01, [])
    assert full["cash"] == pytest.approx(0)
    assert full["assets"]["X"] == full["assets"]["Y"] == pytest.approx(0.5 / 1.01)
    capped = books.execute(initial, schedule, {}, 0.01, [{"warn": 0.4, "tickers": ["X", "Y"]}])
    assert sum(capped["assets"].values()) == pytest.approx(capped["nav"] * 0.4)
    assert capped["cash"] + sum(capped["assets"].values()) + capped["cost"] == pytest.approx(1)
    sell = {"orders": {"X": {"amount": -0.1, "target": 0.2}}, "pending": {}}
    result = books.execute(capped, sell, {"X": 0.5, "Y": 1}, 0.01, [])
    assert result["fills"]["X"] == 0 and result["cost"] == 0


def test_clock_snapshot_and_chain_guards(tmp_path, universe, monkeypatch):
    ticks = iter([NOW, NOW.replace(hour=18)])
    with pytest.raises(ValueError, match="cutoff"):
        timing.run(tmp_path, lambda: next(ticks), prices)
    timing.run(tmp_path, lambda: NOW, prices)
    with pytest.raises(ValueError, match="Invalid timing plan"):
        timing.run(tmp_path, lambda: NOW - timing.DAY, prices)
    (tmp_path / "data/analysis/AAA.json").write_text("{}")
    with pytest.raises(ValueError, match="changed during capture"):
        timing.run(tmp_path, lambda: NOW + timing.DAY, prices)
    path = tmp_path / STATE / "scores" / f"{ENTRY}.json"
    saved = timing._read(path)["snapshot"]
    timing._save(path, {**saved, "plan": "other"}, replace=True)
    with pytest.raises(ValueError, match="Broken timing score"):
        timing.run(tmp_path, lambda: NOW + timing.DAY, prices)
    monkeypatch.setattr(timing.shutil, "which", lambda _: None)
    with pytest.raises(ValueError, match="Node"):
        timing._decisions({}, {}, {}, NOW)


def test_catchup_uses_observed_holdings_and_detects_backdating(tmp_path, universe):
    timing.run(tmp_path, lambda: NOW, prices)
    ticks = iter(NOW + timing.DAY + timedelta(seconds=i) for i in range(10))
    timing.run(tmp_path, lambda: next(ticks), prices)
    second = read_plan(tmp_path, ENTRY + timing.DAY)
    observed = read_score(tmp_path)["observedAt"]
    assert observed < second["decisionAt"] < second["registeredAt"]
    path = tmp_path / STATE / "plans/2026-01-13_2026-01-13.json"
    timing._save(path, {**second, "decisionAt": (NOW + timing.DAY).isoformat()}, replace=True)
    with pytest.raises(ValueError, match="Broken timing plan"):
        timing.run(tmp_path, lambda: NOW + 2 * timing.DAY, prices)


def test_rich_target_and_unquantified_sell():
    positions = books.initial()
    bx = positions["baseA"]
    bx.update(assets={"R": 0.18, "S": 0.1}, cash=0.72)
    r = config("R", 1.06)
    r["risk"]["volatility"] = 0.01
    rows = timing._decisions({"R": r, "S": config("S", 1.01)}, positions, {"flags": []}, NOW)
    assert rows["R"]["baseA"]["code"] == "TRIM_RICH"
    assert rows["R"]["baseA"]["target"] == 0.1
    assert rows["S"]["baseA"]["code"] == "SELL_TRIM"
    schedule = books.schedule("baseA", bx, rows, {}, ENTRY)
    assert set(schedule["orders"]) == {"R"}
    changed = books.execute(bx, schedule, {"R": 2, "S": 1}, 0.00125, [])
    assert changed["assets"]["R"] == pytest.approx(0.1 * changed["nav"])
    assert changed["assets"]["S"] == 0.1


def test_incremental_alpha_requires_history_and_removes_market_exposure():
    history = []
    nav = 1.0
    for i in range(253):
        move = 0.01 if i % 2 else -0.01
        if i:
            nav *= 1 + 0.5 * move + 0.0001
        history.append(
            {
                "benchmark": 1 + move,
                "books": {"base" + arm: {"nav": nav if arm == "C" else 1.0} for arm in books.ARMS},
            }
        )
    assert books._alpha(history[:-1], "base") is None
    alpha = books._alpha(history, "base")
    assert alpha is not None
    assert alpha["C-A"]["annualAlphaBps"] == pytest.approx(252)
    assert alpha["C-A"]["vtBeta"] == pytest.approx(0.5)
    assert alpha["C-A"]["differentDays"] == 252
    assert alpha["C-A"]["hacSEAnnualBps"] < 1e-8
    for row in history:
        row["benchmark"] = 1
    assert books._alpha(history, "base") is None


def test_verified_history_learned_registration_and_legacy_rollover(tmp_path, universe, monkeypatch):
    universe(config("AAA"))
    folder = tmp_path / "data/analysis"
    day = ENTRY + timing.DAY
    report = timing.run(tmp_path, lambda: NOW, prices)
    path = tmp_path / STATE / "plans" / f"{ENTRY}_{ENTRY}.json"
    legacy = read_plan(tmp_path)
    del legacy["posterior"]
    del legacy["statePosterior"], legacy["evaluation"]
    for lane in books.RATES:
        del legacy["schedules"][lane + "E"]
        del legacy["schedules"][lane + "F"]
    timing._save(path, legacy, replace=True)
    assert not timing.run(tmp_path, lambda: NOW, prices)["learning"]["registered"]
    assert report["learning"]["registered"]
    bars = [
        {"d": str(d), "c": 100 + i, "weekEnd": d.weekday() == 4}
        for i, d in enumerate(timing._sessions(date(2025, 6, 1), ENTRY))
    ]
    volume = {"daily": {"bars": bars, "openAt": str(day)}}
    h = folder / "AAA.history.json"
    h.write_text(json.dumps(volume))
    record = timing.snapshot.read_manifest(folder)
    record["tickers"]["AAA"]["history"] = timing.snapshot.digest(volume)
    monkeypatch.setattr(timing.snapshot, "read_manifest", lambda _: record)
    upgraded = timing.run(tmp_path, lambda: NOW + timing.DAY, prices)
    assert upgraded["learning"]["missingTechnicals"] == []
    assert "baseE" not in read_score(tmp_path)["books"]
    assert "adaptive" not in upgraded["summary"]["base"]
    assert "predictive" not in upgraded["summary"]["base"]
    plan = read_plan(tmp_path, day)
    assert plan["signals"]["AAA"]["technicals"]["daily"]["rsi"] == 100
    assert plan["signals"]["AAA"]["adaptive"]["base"]["action"] is None
    assert "trial" not in plan
    assert plan["schedules"]["baseE"]["pending"]["AAA"]["parent"] == f"{ENTRY}/AAA/baseC"
    assert plan["schedules"]["baseF"]["pending"] == plan["schedules"]["baseE"]["pending"]
    assert not plan["evaluation"]["decisions"]
    settled = timing.run(tmp_path, lambda: NOW + 2 * timing.DAY, prices)
    assert settled["summary"]["base"]["adaptive"]["since"] == str(day)
    assert settled["summary"]["base"]["adaptive"]["incrementBps"]["E-C"] == pytest.approx(0)
    assert settled["summary"]["base"]["predictive"]["incrementBps"]["F-E"] == pytest.approx(0)
    h.write_text("{}")
    with pytest.raises(ValueError, match="History changed"):
        timing._universe(folder)


@pytest.mark.parametrize("legacy", [True, False])
def test_trial_flows_from_frozen_features_to_settled_scores(
    tmp_path, universe, monkeypatch, legacy
):
    universe(config("AAA"), config("VT", 1.0))
    folder = tmp_path / "data/analysis"
    record = timing.snapshot.read_manifest(folder)
    for symbol in ("AAA", "VT"):
        bars = []
        for i, d in enumerate(timing._sessions(date(2025, 4, 1), ENTRY - timing.DAY)):
            price = 100 + i if symbol == "AAA" else 100
            bars.append(
                dict(d=str(d), c=price, o=price, h=price + 1, l=price - 1, weekEnd=d.weekday() == 4)
            )
        history = {"symbol": symbol, "daily": {"bars": bars, "openAt": str(ENTRY)}}
        (folder / f"{symbol}.history.json").write_text(json.dumps(history))
        record["tickers"][symbol]["history"] = timing.snapshot.digest(history)
    monkeypatch.setattr(timing.snapshot, "read_manifest", lambda _: record)
    days = timing._sessions(ENTRY, date(2026, 1, 20))
    for day in days:
        result = timing.run(tmp_path, lambda d=day: NOW.replace(day=d.day), prices)
        assert result["learning"]["trialDue"] == "2026-01-20"
        assert result["learning"]["posterior"]["trials"] == 0
        if day == ENTRY:
            frozen = read_plan(tmp_path)
            assert frozen["signals"]["AAA"]["state"]["through"] == "2026-01-09"
            assert len(frozen["trial"]["statePrediction"]["x"]) == 12
            if legacy:
                del (
                    frozen["statePosterior"],
                    frozen["evaluation"],
                    frozen["trial"]["statePrediction"],
                )
                for lane in books.RATES:
                    del frozen["schedules"][lane + "F"]
                for signal in frozen["signals"].values():
                    signal.pop("state", None)
                    signal.pop("predictive", None)
                timing._save(
                    tmp_path / STATE / "plans" / f"{ENTRY}_{ENTRY}.json", frozen, replace=True
                )
        if day == days[1]:
            assert ("baseF" in read_score(tmp_path)["books"]) is not legacy
            assert "AAA" in result["learning"]["missingState"]
            assert result["learning"]["statePosterior"]["trials"] == 0
            midday = timing.run(tmp_path, lambda: NOW.replace(day=13, hour=18), prices)
            assert midday["learning"]["trialDue"] == str(days[-1])
    close = NOW.replace(day=20, hour=23)
    settled = timing.run(tmp_path, lambda: close, prices)
    assert settled["learning"]["posterior"]["trials"] == 1
    assert settled["learning"]["statePosterior"]["trials"] == (0 if legacy else 1)
    for lane in books.RATES:
        f = settled["summary"][lane]["predictive"]
        assert f["incrementBps"]["F-E"] == pytest.approx(0)
        assert f["since"] == str(days[int(legacy)])
        assert f["decisions"]["eligible"] == (0 if legacy else 1)
        assert f["decisions"]["overrides"] == 0
    assert not settled["livePromotion"] and settled["researchOnly"]
    assert settled["summary"]["base"]["adaptive"]["incrementBps"]["E-C"] == 0
    assert read_score(tmp_path, days[-1])["completedTrial"]["trained"]
    replay = timing.run(tmp_path, lambda: close, prices)
    assert replay == {**settled, "registration": "already registered"}
