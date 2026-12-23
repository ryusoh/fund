"""Check that regenerating a screen cannot renew the age of the cached observations."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from scripts.analysis import screener
from scripts.analysis import valuation_replay as replay

NOW = datetime(2026, 3, 10, 12, tzinfo=timezone.utc)


def screen(tmp_path, cache, **kwargs):
    folder = tmp_path / "analysis"
    folder.mkdir(exist_ok=True)
    (folder / "index.json").write_text('{"tickers":[]}')
    (folder / "risk_policy.json").write_text('{}')
    path = folder / "screener_public.json"
    store = tmp_path / "cache.json"
    store.write_text(json.dumps(cache))
    screener.run_screener(
        universe_path=tmp_path / "empty",
        holdings_path=tmp_path / "empty",
        watchlist_path=tmp_path / "empty",
        cli_tickers=",".join(cache),
        cache_path=store,
        competence_in_path=None,
        out_path=None,
        public_out_path=path,
        use_anki=False,
        **kwargs,
    )
    return json.loads(path.read_text())


def entry(stamp):
    return {
        "fetchedAt": stamp,
        "info": {"shortName": "Test", "currentPrice": 10.0, "forwardPE": 15.0},
    }


def test_offline_and_failed_refresh_preserve_age(tmp_path, monkeypatch):
    def fail(_):
        raise RuntimeError("offline")

    monkeypatch.setattr(screener, "_fetch_yfinance_info", fail)
    old = (NOW - timedelta(days=7, seconds=1)).isoformat()
    cache = {"STALE": entry(old), "OK": entry(NOW.isoformat()), "BAD": entry("private garbage")}
    for kwargs in ({"offline": True}, {"refresh": True}):
        payload = screen(tmp_path, cache, now_utc=NOW, **kwargs)
        stamps = {r["symbol"]: r["marketFetchedAt"] for r in payload["candidates"]}
        assert stamps == {"STALE": old, "OK": NOW.isoformat(), "BAD": None}
    frozen = json.loads(replay.capture(tmp_path, tmp_path / "state", NOW).read_text())["snapshot"]
    for symbol in ("STALE", "BAD"):
        assert frozen["signals"][symbol]["bucket"] == "REJECT"
        assert frozen["signals"][symbol]["inputError"]
    assert "inputError" not in frozen["signals"]["OK"]


@pytest.mark.parametrize("stamp", [None, "bad", "2026-03-10T12:00:00", "2026-03-10T12:00:01Z"])
def test_invalid_or_future_source_cannot_register(tmp_path, stamp):
    screen(tmp_path, {"BAD": entry(stamp)}, offline=True, now_utc=NOW)
    with pytest.raises(ValueError, match="market timestamps"):
        replay.capture(tmp_path, tmp_path / "state", NOW + timedelta(hours=1))


def test_live_fetch_does_not_reuse_future_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(screener, "_fetch_yfinance_info", lambda _: {"currentPrice": 17})
    for clock in [NOW, None]:
        payload = screen(tmp_path, {"AB": entry("2099-01-01T01:00:00Z")}, now_utc=clock)
        item = payload["candidates"][0]
        assert item["metrics"]["price"] == 17
        assert datetime.fromisoformat(item["marketFetchedAt"]) <= datetime.fromisoformat(
            payload["generatedAt"]
        )


def test_old_public_file_requires_regeneration_and_old_screen_expires(tmp_path):
    payload = screen(tmp_path, {"AB": entry(NOW.isoformat())}, offline=True, now_utc=NOW)
    path = tmp_path / "analysis" / "screener_public.json"
    del payload["candidates"][0]["marketFetchedAt"]
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="market timestamps"):
        replay.capture(tmp_path, tmp_path / "state", NOW)
    with pytest.raises(ValueError, match="before freezing"):
        replay.capture(tmp_path, tmp_path / "state", NOW + timedelta(days=7, seconds=1))
    payload["candidates"] *= 2
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="duplicate"):
        replay.capture(tmp_path, tmp_path / "state", NOW)
    assert not (tmp_path / "state").exists()
