"""Private fallback with synthetic provider responses and isolated ledgers."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts.analysis import screener
from scripts.analysis import valuation_cycle as cycle


@pytest.fixture()
def inputs(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc)
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text('{"tickers":[]}')
    (folder / "risk_policy.json").write_text("{}")
    path = folder / "screener_public.json"
    screen = {
        "generatedAt": (now - timedelta(days=2)).isoformat(),
        "candidates": [
            {"symbol": s, "source": "market", "themeBucket": "peers", "metrics": {"price": 9}}
            for s in "ABC"
        ],
    }
    path.write_text(json.dumps(screen))
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    quotes = {
        s: dict(
            symbol=s,
            currency="USD",
            currentPrice=100,
            operatingMargins=0.2,
            forwardPE=15 + i,
            regularMarketTime=int(now.timestamp()) - 60,
        )
        for i, s in enumerate("ABC")
    }
    monkeypatch.setattr(screener, "_fetch_yfinance_info", quotes.__getitem__)
    return path, screen, quotes, now


def test_private_refresh_freezes_fresh_metrics_once(tmp_path, inputs):
    path, screen, quotes, now = inputs
    state = tmp_path / "ledger"
    assert "Refresh screener" in cycle.run(tmp_path, state, now, 25)["captureError"]
    report = cycle.run(tmp_path, state, now, 25, refresh=True)
    assert report["plan"]["size"] == 3
    assert report["privateRefresh"]["sourceDigest"] == cycle.replay._hash(screen)
    daily = cycle._read(state / "daily" / f"{now.date()}.json")["snapshot"]
    assert daily["registeredAt"] == report["asOf"] >= daily["screen"]["generatedAt"]
    for item in daily["screen"]["candidates"]:
        assert item["themeBucket"] == "peers" and item["source"] == "market"
        assert item["metrics"]["price"] == 100
        assert item["marketTime"] <= item["marketFetchedAt"] <= report["asOf"]
    quotes.clear()
    assert (
        cycle.run(tmp_path, state, datetime.now(timezone.utc), 25, refresh=True)["plan"]
        == report["plan"]
    )
    assert json.loads(path.read_text()) == screen
    assert not list(state.rglob("quotes.json"))


@pytest.mark.parametrize(
    "bad",
    [
        {"currency": "EUR"},
        {"symbol": "Z"},
        {"currentPrice": -1},
        {"regularMarketTime": None},
        {"regularMarketTime": 1},
        {"regularMarketTime": 1e12},
        None,
    ],
)
def test_bad_refresh_cannot_drop_a_peer(tmp_path, inputs, bad):
    _, _, quotes, now = inputs
    if bad is None:
        del quotes["C"]
    else:
        quotes["C"].update(bad)
    state = tmp_path / "ledger"
    result = cycle.run(tmp_path, state, now, 25, refresh=True)
    assert "private market" in result["captureError"]
    assert not (state / "plans").exists()
    assert not (state / "daily").exists()


def test_refresh_only_for_recent_exhausted_universe(tmp_path, inputs):
    path, screen, _, now = inputs

    def attempt():
        path.write_text(json.dumps(screen))
        return cycle._refresh(tmp_path / "data", tmp_path, now)

    screen["candidates"][0]["marketFetchedAt"] = screen["generatedAt"]
    assert attempt() is None
    screen["generatedAt"] = (now - timedelta(days=8)).isoformat()
    assert attempt()["privateRefresh"]["sourceDate"] == screen["generatedAt"]
    for age in (-1, 32):
        screen["generatedAt"] = (now - timedelta(days=age)).isoformat()
        assert attempt() is None
    screen["generatedAt"] = now.isoformat()
    screen["candidates"].append(screen["candidates"][0])
    assert attempt() is None


def test_refresh_crossing_midnight_cannot_backdate_registration(tmp_path, inputs, monkeypatch):
    *_, now = inputs

    class Tomorrow(datetime):
        @classmethod
        def now(cls, tz=None):
            return now + timedelta(days=1)

    monkeypatch.setattr(cycle, "datetime", Tomorrow)
    state = tmp_path / "ledger"
    report = cycle.run(tmp_path, state, now, 25, refresh=True)
    assert "UTC day changed" in report["captureError"]
    assert not (state / "daily").exists()
