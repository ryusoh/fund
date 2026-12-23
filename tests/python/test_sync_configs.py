"""Regression tests for the analysis sync's point-in-time contract."""

from scripts.analysis import sync_configs as sync


def test_restatement_is_opt_in_and_does_not_overwrite_prior_snapshot(monkeypatch):
    old = {"d": "2025-01-02", "strongBuy": 7, "buy": 8, "fair": 9, "sell": 10, "eps": 1}
    history = {"valuationHistory": [old]}
    config = {
        "meta": {"asOf": "2025-01-03"},
        "valuation_restatements": [{"from": old["d"], "to": old["d"]}],
    }
    current = {**old, "d": "2025-01-03", "buy": 16}
    monkeypatch.setattr(sync, "compute_iso_cagr_bands_from_config", lambda *a, **kw: current)
    result = sync.build_valuation_history(
        "XYZ", config, existing_history=history, include_git=False
    )
    assert result == [old, current]
    corrected = sync.build_valuation_history(
        "XYZ", config, existing_history=history, include_git=False, restated=True
    )
    assert corrected[0]["buy"] == 16
    assert old["buy"] == 8


def test_past_earnings_and_invalid_timestamps_do_not_mask_future_start():
    assert sync._next_earnings_date({"earningsTimestamp": 1}) is None
    for ts in (1, float("inf"), None, True):
        assert (
            sync._next_earnings_date(
                {"earningsTimestamp": ts, "earningsTimestampStart": 4102444800}
            )
            == "2100-01-01"
        )


def test_zero_and_loss_end_positive_eps(monkeypatch):
    monkeypatch.setattr(sync, "yf", None)
    monkeypatch.setattr(sync, "_load_legacy_weekly_prices", lambda _: [])
    eps = [{"d": "2024-01-02", "v": 1}, {"d": "2025-01-02", "v": 0}, {"d": "2026-01-02", "v": -1}]
    history = sync.build_ticker_history("XYZ", xbrl_eps=eps)
    assert history["eps"] == eps
    assert history["epsPointInTimeCertified"]
    market = {"historicalMultiples": {"peMedian": 20}}
    assert sync._apply_xbrl_fundamentals(market, [], {"pitEps": eps})
    assert "historicalMultiples" not in market


def test_legacy_recovery_runs_once_and_keeps_recorded_snapshot(monkeypatch):
    old = {"d": "2024-01-03", "strongBuy": 7, "buy": 8, "fair": 9, "sell": 10, "eps": 1}
    history = {"valuationHistory": [{**old, "buy": 12}]}
    cfg = {"valuation_restatements": [{"from": old["d"], "to": old["d"]}]}
    monkeypatch.setattr(sync, "_extract_git_valuation_history", lambda s: {old["d"]: old})
    monkeypatch.setattr(sync, "compute_iso_cagr_bands_from_config", lambda *a, **kw: None)
    rows = sync.build_valuation_history("XYZ", cfg, existing_history=history)
    assert rows == [old]
    monkeypatch.setattr(
        sync, "_extract_git_valuation_history", lambda s: {old["d"]: {**old, "buy": 21}}
    )
    frozen = {"valuationHistory": rows, "valuationHistoryFrozen": True}
    assert sync.build_valuation_history("XYZ", cfg, existing_history=frozen) == [old]


def test_sync_removes_expired_event_and_preserves_prior_day(monkeypatch, tmp_path):
    import json

    for key, name in [
        ("INDEX_FILE", "index.json"),
        ("FUND_FILE", "fund.json"),
        ("WATCHLIST_FILE", "watchlist.json"),
        ("HOLDINGS_FILE", "holdings.json"),
    ]:
        monkeypatch.setattr(sync, key, tmp_path / name)
    folder = tmp_path / "analysis"
    folder.mkdir()
    monkeypatch.setattr(sync, "ANALYSIS_DIR", folder)
    monkeypatch.setattr(sync, "yf", None)
    monkeypatch.setattr(sync, "fetch_market_metadata", lambda _: {"eps": 2.0})
    monkeypatch.setattr(sync, "fetch_xbrl_fundamentals", lambda _: None)
    monkeypatch.setattr(sync, "fetch_insider_activity", lambda _: None)
    monkeypatch.setattr(sync, "_load_legacy_weekly_prices", lambda _: [])
    sync.HOLDINGS_FILE.write_text('{"XYZ":{"shares":1}}')
    sync.FUND_FILE.write_text('{"XYZ":20}')
    raw = {
        "symbol": "XYZ",
        "market": {"nextEarningsDate": "2000-01-01"},
        "meta": {"asOf": "2000-01-02"},
        "valuation_restatements": [{"from": "2000-01-01", "to": "2000-01-03"}],
    }
    path = folder / "XYZ.json"
    path.write_text(json.dumps(raw))
    sync.main()
    assert "nextEarningsDate" not in json.loads(path.read_text())["market"]
    out = json.loads((folder / "XYZ.history.json").read_text())
    assert out["valuationHistoryFrozen"] is True
    assert out["restatedValuationHistory"] == out["valuationHistory"]
    assert all(p["d"] != "2000-01-02" for p in out["valuationHistory"])


def test_empty_and_partial_vendor_response_cannot_refresh_mark(monkeypatch):
    from types import SimpleNamespace

    info = {}
    fake = SimpleNamespace(info=info, fast_info={})
    monkeypatch.setattr(sync, "yf", SimpleNamespace(Ticker=lambda _: fake))
    assert "marketDataUpdatedAt" not in sync.fetch_market_metadata("TEST")
    info["regularMarketPrice"] = 20
    assert "marketDataUpdatedAt" not in sync.fetch_market_metadata("TEST")
    info["trailingEps"] = 2
    assert sync.fetch_market_metadata("TEST")["marketDataUpdatedAt"]


def test_single_certified_loss_survives_unavailable_xbrl(monkeypatch):
    monkeypatch.setattr(sync, "yf", None)
    monkeypatch.setattr(sync, "_load_legacy_weekly_prices", lambda _: [])
    monkeypatch.setattr(sync, "_build_extended_weekly_prices", lambda *_: [])
    cache = [{"d": "2023-01-01", "v": 3.0}]
    monkeypatch.setattr(sync, "_load_cached_eps", lambda _: cache)
    loss = [{"d": "2024-02-01", "v": -2.0}]
    captured = sync.build_ticker_history("XYZ", xbrl_eps=loss)
    assert captured["epsPointInTimeCertified"] and captured["eps"] == loss
    retry = sync.build_ticker_history("XYZ", existing_history=captured)
    assert retry["eps"] == loss
    assert retry["epsPointInTimeCertified"] is True
    captured["eps"] = []
    empty = sync.build_ticker_history("XYZ", existing_history=captured)
    assert empty["eps"] == cache
    assert empty["epsPointInTimeCertified"] is False
