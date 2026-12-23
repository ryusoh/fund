"""End-to-end prospective research using deterministic, isolated observations."""

import json
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

from scripts.analysis import valuation_cycle as cycle


def setup(root, now, names="ABC"):
    folder = root / "data/analysis"
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "index.json").write_text(json.dumps({"tickers": [{"symbol": "A"}]}))
    (folder / "A.json").write_text(
        json.dumps({"market": {"marketDataUpdatedAt": (now + timedelta(hours=1)).isoformat()}})
    )
    (folder / "risk_policy.json").write_text("{}")
    screen = {
        "generatedAt": now.isoformat(),
        "candidates": [
            dict(
                symbol=s,
                screenBucket="PASS",
                marketFetchedAt=now.isoformat(),
                themeBucket="group",
                metrics=dict(forwardPE=i + 1, operatingMargins=i / 10),
            )
            for i, s in enumerate(names)
        ],
    }
    (folder / "screener_public.json").write_text(json.dumps(screen))


def fake_levels(symbol, start, end):
    return {
        start: 10,
        start.replace(year=start.year + 1): 10 + "VTBCAX".index(symbol),
        date(start.year, 4, 2): 10,
        date(start.year, 7, 2): 10,
    }


def test_daily_and_monthly_freeze_then_learn(tmp_path, monkeypatch):
    state = tmp_path / "ledger"
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    now = datetime(2024, 1, 1, tzinfo=timezone.utc)
    setup(tmp_path, now)
    first = cycle.run(tmp_path, state, now, 25, fake_levels)
    assert first["plan"]["size"] == 3
    assert cycle.run(tmp_path, state, now, 20, fake_levels)["plan"] == first["plan"]
    setup(tmp_path, now + timedelta(days=1), "ABX")
    assert (
        cycle.run(tmp_path, state, now + timedelta(days=1), 25, fake_levels)["plan"]
        == first["plan"]
    )
    assert len(list((state / "daily").glob("*.json"))) == 2
    now = datetime(2025, 1, 3, tzinfo=timezone.utc)
    setup(tmp_path, now)
    settled = cycle.run(tmp_path, state, now, 25, fake_levels)
    assert settled["scored"] == {"3": 1, "6": 1, "12": 1, "24": 0}
    assert not settled["plan"]["training"]
    now = now.replace(month=2)
    setup(tmp_path, now)
    learned = cycle.run(tmp_path, state, now, 25, None)
    assert learned["plan"]["training"] == [first["plan"]["digest"]]
    assert learned["plan"]["weights"]["earnings"] > learned["plan"]["weights"]["margin"]
    assert learned["assessment"]["nonOverlappingWindows"] == 1
    assert not learned["assessment"]["livePromotion"]
    path = state / "outcomes/2024-01-12m.json"
    payload = json.loads(path.read_text())["snapshot"]
    cycle._save(path, payload | {"planDigest": "wrong"}, replace=True)
    with pytest.raises(ValueError, match="wrong plan"):
        cycle.run(tmp_path, state, now, 25, None)


def test_gaps_and_corruption(tmp_path, monkeypatch):
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    now = datetime(2024, 1, 1, tzinfo=timezone.utc)
    setup(tmp_path, now)
    state = tmp_path / "ledger"
    cycle.run(tmp_path, state, now, 25)
    later = now.replace(year=2025, month=2)
    broken = cycle.run(tmp_path, state, later, 25, lambda *_: {})
    assert broken["assessment"]["status"] == "incomplete primary outcomes"
    assert broken["captureError"] and "2024-01-12m" in broken["gaps"]
    setup(tmp_path, later)

    def sparse(symbol, *args):
        return {} if symbol == "A" else fake_levels(symbol, *args)

    retry = cycle.run(tmp_path, state, later, 25, sparse)
    assert retry["gaps"]["2024-01-12m"]["missing"] == ["A"]
    assert not retry["plan"]["training"]
    path = state / "daily/2024-01-01.json"
    raw = cycle._read(path)["snapshot"]
    cycle._save(path, raw | {"bad": 1}, replace=True)
    with pytest.raises(ValueError, match="Incompatible"):
        cycle.run(tmp_path, state, later, 25, sparse)
    path.write_text(path.read_text().replace("PASS", "FAIL"))
    with pytest.raises(ValueError, match="Digest"):
        cycle._read(path)


def test_bad_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    now = datetime(2024, 1, 1, tzinfo=timezone.utc)
    state = tmp_path / "ledger"
    with pytest.raises(ValueError, match="timezone"):
        cycle.run(tmp_path, state, now.replace(tzinfo=None), 25)
    setup(tmp_path, now + timedelta(hours=1))
    assert cycle.run(tmp_path, state, now, 25)["captureError"] == "Future screen"
    setup(tmp_path, now, "AB")
    assert cycle.run(tmp_path, state, now, 25)["captureError"] == "insufficient peers"


def test_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cycle.replay, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["cycle", "--round-trip-bps", "25"])
    now = datetime.now(timezone.utc)
    setup(tmp_path, now)
    registry = tmp_path / "docs/research/parameter-evaluations.json"
    registry.parent.mkdir(parents=True)
    registry.write_text('{"evaluations":[]}')
    monkeypatch.setattr(
        cycle,
        "build_calibration_report",
        lambda **kw: dict(portfolio={}, excludedResolutions=0, driverReconciliation=[]),
    )
    monkeypatch.setattr(
        cycle,
        "analyze_decision_attribution",
        lambda **kw: dict(byMatchMode={"explicit": {"count": 2}}, summary={}),
    )
    cycle.main()
    assert json.loads(capsys.readouterr().out)["plan"]["size"] == 3
    latest = cycle._read(tmp_path / ".agents/state/valuation_learning/latest.json")
    assert latest["snapshot"]["evidence"]["fillCounts"] == {"explicit": 2}
    monkeypatch.setattr(cycle, "run", lambda *_: dict(gaps={"missing": True}))
    with pytest.raises(SystemExit):
        cycle.main()
