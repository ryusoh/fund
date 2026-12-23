"""The monthly and native-horizon experiments must agree on scenario provenance."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts.analysis import valuation_cycle as cycle
from scripts.analysis import valuation_distribution as distribution
from scripts.analysis import valuation_replay as replay

NOW = datetime(2026, 5, 20, 13, 30, tzinfo=timezone.utc)


def config(symbol):
    return {
        "symbol": symbol,
        "model": {"preferences": {"horizon": 5, "overrides": {}}},
        "market": {
            "marketDataUpdatedAt": NOW.isoformat(),
            "currency": "USD",
            "price": 100,
            "eps": 10,
        },
        "scenarios": [dict(prob=0.5, epsCagr=0, exitPe=5), dict(prob=0.5, epsCagr=0, exitPe=15)],
    }


def candidate(symbol):
    return dict(
        symbol=symbol,
        marketFetchedAt=NOW.isoformat(),
        screenBucket="PASS",
        themeBucket="g",
        metrics=dict(forwardPE=10, operatingMargins=0.2, fcfYield=0.1),
    )


def write(root, configs):
    folder = root / "analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps({"tickers": [{"symbol": s} for s in configs]}))
    for s, cfg in configs.items():
        (folder / f"{s}.json").write_text(json.dumps(cfg))
    (folder / "risk_policy.json").write_text("{}")
    (folder / "screener_public.json").write_text(
        json.dumps(dict(generatedAt=NOW.isoformat(), candidates=[candidate(s) for s in "ABCD"]))
    )
    return folder


@pytest.mark.parametrize(
    "market,overrides",
    [
        ({"marketDataUpdatedAt": (NOW + timedelta(seconds=1)).isoformat()}, {}),
        ({"marketDataUpdatedAt": (NOW - timedelta(days=7, seconds=1)).isoformat()}, {}),
        ({"marketDataUpdatedAt": NOW.replace(tzinfo=None).isoformat()}, {}),
        ({"marketDataUpdatedAt": "broken"}, {}),
        ({"currency": "EUR"}, {}),
        ({}, {"price": 100}),
        ({}, {"eps": 20}),
        ({}, {"eps": 20, "epsAsOf": "2026-05-21"}),
        ({}, {"eps": 20, "epsAsOf": "bad"}),
    ],
)
def test_invalid_scenario_cannot_erase_peers_or_enter_either_study(tmp_path, market, overrides):
    cfg = config("A")
    cfg["market"].update(market)
    cfg["model"]["preferences"]["overrides"] = overrides
    folder = write(tmp_path, {"A": cfg, "B": config("B")})
    ledger = tmp_path / "private"
    ledger.mkdir()
    daily = cycle._daily(tmp_path, ledger, NOW)["snapshot"]
    row = daily["signals"]["A"]
    assert row["forecast"] is None and row["peerInputs"] == [0.1, 0.1, 0.2]
    assert row["bucket"] == "PASS" and row["forecastError"]
    assert daily["signals"]["B"]["forecast"] == 0
    groups, excluded = distribution._inputs(folder, NOW)
    assert set(groups[60]) == {"B"} and set(excluded) == {"A"}
    assert daily["scenarioCoverage"]["excluded"]["A"] == row["forecastError"]


def test_valid_offset_and_exact_age_at_boundary(tmp_path):
    cfg = config("A")
    cfg["market"]["marketDataUpdatedAt"] = (
        (NOW - timedelta(days=7)).astimezone(timezone(timedelta(hours=-14))).isoformat()
    )
    cfg["model"]["preferences"]["overrides"] = {"eps": 20, "epsAsOf": "2026-05-20"}
    write(tmp_path, {"A": cfg})
    daily = cycle._read(replay.capture(tmp_path, tmp_path / "state", NOW))["snapshot"]
    months, forecast = distribution._forecast(cfg, NOW)
    assert months == 60 and daily["signals"]["A"]["forecast"] == forecast["point"] > 0


def test_coverage_explains_tracked_omissions_and_preserves_vintage(tmp_path, monkeypatch):
    root = tmp_path / "data"
    folder = write(
        root,
        {
            "A": config("A"),
            "B": config("X"),
            "C": config("C"),
            "Z": config("Z"),
            "VT": config("VT"),
        },
    )
    (folder / "C.json").unlink()
    state = tmp_path / "ledger"
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    r = cycle.run(tmp_path, state, NOW, 25)
    assert r["plan"]["size"] == 4 and r["plan"]["coverage"]["scenario"] == 1
    coverage = r["dailyScenarioCoverage"]
    assert coverage["available"] == ["A"] and coverage["outsideScreen"] == ["Z"]
    assert coverage["excluded"] == {"B": "Wrong symbol", "C": "Unreadable config"}
    assert coverage["untrackedScreenCount"] == 1
    (folder / "C.json").write_text(json.dumps(config("C")))
    assert cycle.run(tmp_path, state, NOW, 25) == r


def test_malformed_config_and_screen_exclusions(tmp_path):
    configs = {s: config(s) for s in "ABCD"}
    configs["A"]["model"] = None
    configs["B"]["model"]["preferences"]["horizon"] = 0
    folder = write(tmp_path, configs)
    screen = dict(generatedAt=NOW.isoformat(), candidates=[candidate(s) for s in "ABCD"])
    screen["candidates"][2]["screenBucket"] = "REJECT"
    screen["candidates"][3].pop("marketFetchedAt")
    path = replay.capture(tmp_path, tmp_path / "state", NOW, screen=screen)
    excluded = cycle._read(path)["snapshot"]["scenarioCoverage"]["excluded"]
    assert excluded == {
        "A": "Invalid scenario config",
        "B": "Expected positive whole-month horizon",
        "C": "Screen rejected",
        "D": "Missing, stale or future market timestamp",
    }
    assert set(distribution._inputs(folder, NOW)[1]) == {"A", "B"}
    (folder / "index.json").write_text(json.dumps({"tickers": [{"symbol": "A"}] * 2}))
    with pytest.raises(ValueError, match="Duplicate ticker"):
        replay.capture(tmp_path, tmp_path / "state", NOW, screen=screen)
