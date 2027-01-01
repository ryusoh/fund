"""Offline publication, transition and incremental rebuild regression checks."""

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, call

import pytest

from scripts.analysis import (
    event_scanner,
    parameter_posteriors,
    parameter_proposals,
    parameter_store,
    risk_alerts,
    scenario_checkpoints,
    valuation_inference,
)
from scripts.analysis import sync_configs as sync
from scripts.analysis import valuation_freshness as clocks
from scripts.analysis import valuation_inputs as sources
from scripts.analysis import valuation_snapshot as snapshot

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)


class Clock(datetime):
    instant = NOW

    @classmethod
    def now(cls, tz=None):
        return cls.instant.astimezone(tz)


def read(path):
    return json.loads(path.read_text())


def test_all_tracked_assumptions_reproduce_dashboard_inputs(capsys):
    folder = sources.ROOT / "data/analysis"
    for ticker in read(folder / "index.json")["tickers"]:
        output = folder / (ticker["symbol"] + ".json")
        previous = read(output)
        src = read(sources.source_path(output))
        assert not {"market", "refresh", "derived", "risk", "forecastOrigins"} & src.keys()
        assert "shares" not in src["position"]
        assert sources.compose(output, previous) == previous, ticker["symbol"]
        if "burnIn" in src["model"]:
            assert parameter_posteriors.main(["--ticker", ticker["symbol"]]) == 0
            priors = json.loads(capsys.readouterr().out)["results"]
            for row in priors:
                if row["parameter"] in ("epsCagr", "exitPe"):
                    assert row["prior"]["mean"] is not None


def test_clock_transitions_are_ordered_and_half_open():
    status = clocks.Eligibility
    start, sizing, expiry = (NOW + timedelta(hours=i) for i in range(3))
    state = dict(
        observedAt=start.isoformat(),
        valuationUntil=expiry.isoformat(),
        sizingUntil=sizing.isoformat(),
    )
    cfg = dict(refresh=state)
    assert clocks.eligibility(cfg, start - timedelta(seconds=1)) == status.BLOCKED
    assert clocks.eligibility(cfg, start) == status.SIZABLE
    assert clocks.eligibility(cfg, sizing) == status.VALUATION_ONLY
    assert clocks.eligibility(cfg, expiry) == status.BLOCKED
    state["eventHold"] = True
    assert clocks.eligibility(cfg, start) == status.EVENT_ONLY
    assert not clocks.permitted(cfg, "sizing", start)
    state["valuationUntil"] = None
    assert not clocks.permitted(cfg, "sizing", start)
    assert clocks.eligibility({"refresh": None}) == status.BLOCKED
    assert clocks.permitted({}, "valuation", start)


@pytest.fixture
def universe(sync_sandbox, monkeypatch):
    folder = sync_sandbox
    monkeypatch.setattr(sync, "sleep", Mock())
    for module in (sync, clocks, snapshot):
        monkeypatch.setattr(module, "datetime", Clock)
    monkeypatch.setattr(Clock, "instant", NOW)
    (folder.parent.parent / "valuation/assumptions").mkdir(parents=True)
    sync.WATCHLIST_FILE.write_text('{"tickers":["ABC"]}')
    (folder / "event_flags.json").write_text(
        json.dumps(dict(generatedAt=NOW.isoformat(), flags=[]))
    )
    for symbol in ("ABC", "VT"):
        cfg = sync.ensure_structure(
            symbol,
            dict(
                name=symbol,
                decision_journal=[{"date": "2026-12-01", "review_date": "2027-01-03"}],
                predictions=[],
                belief_state={"as_of": "2026-12-25"},
            ),
        )
        sources.write_json(sources.source_path(folder / f"{symbol}.json"), sources.authored(cfg))
    feeds = {
        symbol: dict(
            currency="USD",
            price=100,
            eps=5,
            dividendYield=1.0,
            volatility=0.3,
            volatilityThrough="2026-12-24",
            volatilitySamples=245,
            volatilityMethod="annual",
            quoteEpoch=datetime(2026, 12, 24, 18, tzinfo=timezone.utc).timestamp(),
        )
        for symbol in ("ABC", "VT")
    }
    monkeypatch.setattr(
        sync,
        "fetch_market_metadata",
        lambda s: dict(feeds[s], marketDataUpdatedAt=Clock.instant.isoformat()),
    )
    monkeypatch.setattr(
        sync, "fetch_xbrl_fundamentals", lambda s: {"pitEps": [{"d": "2026-12-01", "v": 5}]}
    )
    monkeypatch.setattr(
        sync, "_load_legacy_weekly_prices", lambda s: [{"d": "2026-12-23", "c": 98}]
    )
    monkeypatch.setattr(sync, "_build_extended_weekly_prices", lambda s, p: p)
    return folder, feeds


def run(monkeypatch, *opts):
    monkeypatch.setattr(sys, "argv", ["sync", "--guarded", *opts])
    sync.main()


def snapshot_files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*.json")}


@pytest.mark.parametrize("failure", ["empty", "partial", "stale", "consensus", "yield"])
def test_outage_preserves_entire_publication_and_deadlines(universe, monkeypatch, failure):
    folder, feeds = universe
    for feed in feeds.values():
        feed["consensus"] = {"fy1": {"epsAvg": 7}}
    run(monkeypatch)
    before = snapshot_files(folder)
    Clock.instant += timedelta(minutes=5)
    for feed in feeds.values():
        if failure == "empty":
            feed.clear()
        elif failure == "partial":
            del feed["price"]
        elif failure == "stale":
            feed["quoteEpoch"] -= 86400
        elif failure == "consensus":
            del feed["consensus"]
        else:
            del feed["dividendYield"]
    with pytest.raises(ValueError, match="Market refresh failed.*ABC.*VT"):
        run(monkeypatch, "--full-rebuild")
    assert snapshot_files(folder) == before
    snapshot.verify(folder, snapshot.read_manifest(folder))
    for symbol in feeds:
        cfg = read(folder / f"{symbol}.json")
        expiry = datetime.fromisoformat(cfg["refresh"]["valuationUntil"])
        assert not clocks.permitted(cfg, "valuation", expiry)
        assert not clocks.permitted(cfg, "sizing", expiry)


@pytest.mark.parametrize("count", [2, 6, 11, 12])
def test_mixed_outage_publishes_every_healthy_quote(universe, monkeypatch, count):
    folder, feeds = universe
    template = read(sources.source_path(folder / "ABC.json"))
    for i in range(10):
        symbol = f"TEST{i}"
        feeds[symbol] = dict(feeds["ABC"])
        sources.write_json(
            sources.source_path(folder / f"{symbol}.json"), dict(template, symbol=symbol)
        )
    sources.write_json(sync.WATCHLIST_FILE, {"tickers": sorted(feeds.keys() - {"VT"})})
    run(monkeypatch)
    before = snapshot_files(folder)
    symbols = sorted(feeds)
    failed = symbols[:count]
    Clock.instant += timedelta(minutes=15)
    for i, symbol in enumerate(symbols):
        feeds[symbol]["price"] = 200 + i
        if symbol in failed:
            del feeds[symbol]["quoteEpoch"]
    if count == len(symbols):
        with pytest.raises(ValueError, match="Market refresh failed.*ABC.*VT"):
            run(monkeypatch)
        assert snapshot_files(folder) == before
        return

    run(monkeypatch)
    snapshot.verify(folder, snapshot.read_manifest(folder))
    configs = {symbol: read(folder / f"{symbol}.json") for symbol in symbols}
    for i, symbol in enumerate(symbols):
        cfg = configs[symbol]
        state = cfg["refresh"]
        if symbol in failed:
            prior = json.loads(before[Path(f"{symbol}.json")])
            assert cfg["market"] == prior["market"]
            assert state["marketRefreshFailed"]
            for key in ("lastSuccess", "valuationUntil", "sizingUntil"):
                assert state[key] == prior["refresh"][key]
            deadline = datetime.fromisoformat(state["valuationUntil"])
            assert not clocks.permitted(cfg, "sizing", deadline)
            assert not clocks.permitted(cfg, "valuation", deadline)
        else:
            assert cfg["market"]["price"] == 200 + i
            assert state["lastSuccess"]["price"] == Clock.instant.isoformat()
    alerts = risk_alerts._filter_stale_opportunities([], configs, NOW.date())
    assert [a["id"] for a in alerts] == [f"STALE_MARK:{symbol}" for symbol in failed]

    Clock.instant += timedelta(minutes=5)
    feeds["ABC"]["quoteEpoch"] = feeds["VT"]["quoteEpoch"]
    run(monkeypatch)
    assert read(folder / "ABC.json")["market"]["price"] == 200
    assert "marketRefreshFailed" not in read(folder / "ABC.json")["refresh"]
    assert read(folder / "TEST0.json")["refresh"]["marketRefreshFailed"]
    snapshot.verify(folder, snapshot.read_manifest(folder))


def test_market_retry_uses_only_the_recovered_response(universe, monkeypatch):
    folder, _ = universe
    fetch = sync.fetch_market_metadata
    attempts = Mock(
        side_effect=[TimeoutError(), {"price": 99, "beta": 42}, fetch("ABC"), fetch("VT")]
    )
    sleep = Mock()
    monkeypatch.setattr(sync, "sleep", sleep)
    monkeypatch.setattr(sync, "fetch_market_metadata", attempts)
    run(monkeypatch)
    assert attempts.call_args_list == [call("ABC")] * 3 + [call("VT")]
    assert sleep.call_args_list == [call(2), call(4)]
    cfg = read(folder / "ABC.json")
    assert cfg["market"]["price"] == 100 and "beta" not in cfg["market"]
    assert cfg["derived"]["expectedCagr"] is not None
    snapshot.verify(folder, snapshot.read_manifest(folder))


@pytest.mark.parametrize("options", [(), ("--full-rebuild",), ("--ticker", "ABC")])
def test_failed_quote_keeps_one_observation_until_recovery(universe, monkeypatch, options):
    folder, feeds = universe
    path = folder / "ABC.json"
    feeds["ABC"].update(beta=1.5, forwardEps=7, consensus={"fy1": {"epsAvg": 7}})
    run(monkeypatch)
    before = read(path)
    history = (folder / "ABC.history.json").read_bytes()
    previous = before["refresh"]
    good = feeds["ABC"]
    feeds["ABC"] = dict(good, price=999, volatility=0.99, consensus=None)
    monkeypatch.setattr(sync, "_load_legacy_weekly_prices", lambda _: [])
    sync.FUND_FILE.write_text('{"ABC":888}')
    feeds["VT"]["price"] = 104
    Clock.instant += timedelta(minutes=10)
    run(monkeypatch, *options)
    cfg = read(path)
    state = cfg["refresh"]
    assert cfg["market"] == before["market"]
    assert cfg["risk"] == before["risk"]
    assert cfg["derived"]["expectedCagr"] == before["derived"]["expectedCagr"]
    assert cfg["derived"]["kelly"] == before["derived"]["kelly"]
    assert state["marketRefreshFailed"] and any(
        "market refresh failed" in s for s in state["issues"]
    )
    assert state["observedAt"] == Clock.instant.isoformat()
    for field in ("valuationUntil", "sizingUntil", "volatilityMethod", "lastSuccess"):
        assert state[field] == previous[field]
    assert (folder / "ABC.history.json").read_bytes() == history
    alerts = risk_alerts._filter_stale_opportunities(
        [{"ticker": "ABC", "severity": "OPPORTUNITY"}], {"ABC": cfg}, NOW.date()
    )
    assert [a["id"] for a in alerts] == ["STALE_MARK:ABC"]
    if "--ticker" not in options:
        assert read(folder / "VT.json")["market"]["price"] == 104
        snapshot.verify(folder, snapshot.read_manifest(folder))
    feeds["ABC"] = dict(good, price=105)
    Clock.instant += timedelta(minutes=10)
    run(monkeypatch)
    recovered = read(path)
    assert recovered["market"]["price"] == 105
    assert recovered["refresh"]["lastSuccess"]["price"] == Clock.instant.isoformat()
    assert "marketRefreshFailed" not in recovered["refresh"]
    assert not risk_alerts._filter_stale_opportunities([], {"ABC": recovered}, NOW.date())
    snapshot.verify(folder, snapshot.read_manifest(folder))


def test_quote_failure_accepts_new_filing_eps_without_redating_prices(universe, monkeypatch):
    folder, feeds = universe
    run(monkeypatch)
    path = folder / "ABC.history.json"
    before = read(path)
    points = [*before["eps"], {"d": "2026-12-24", "v": 6}]
    feeds["ABC"].clear()
    monkeypatch.setattr(sync, "fetch_xbrl_fundamentals", lambda _: {"pitEps": points})
    monkeypatch.setattr(sync, "_load_legacy_weekly_prices", lambda _: [])
    bands = Mock(return_value=[{"d": "2026-12-23", "median": 19}])
    monkeypatch.setattr(sync, "compute_pit_pe_reference_bands", bands)
    Clock.instant += timedelta(hours=1)
    run(monkeypatch)
    after = read(path)
    assert after["eps"] == points
    assert after["epsPointInTimeCertified"]
    assert read(folder / "ABC.json")["refresh"]["filingThrough"] == points[-1]["d"]
    bands.assert_any_call(before["prices"], points, target_dates=["2026-12-23"])
    assert after["peReferenceHistory"] == bands.return_value
    for field in ("prices", "priceBasis", "priceBasisVerified", "valuationHistory", "asOf"):
        assert after[field] == before[field]
    snapshot.verify(folder, snapshot.read_manifest(folder))


def test_repeated_failure_expires_without_erasing_the_quote(universe, monkeypatch):
    folder, feeds = universe
    run(monkeypatch)
    path = folder / "ABC.json"
    before = read(path)
    feeds["ABC"].clear()
    Clock.instant += timedelta(minutes=5)
    run(monkeypatch)
    assert clocks.permitted(read(path), "valuation", Clock.instant)
    Clock.instant = datetime.fromisoformat(before["refresh"]["valuationUntil"])
    feeds["VT"]["quoteEpoch"] = (Clock.instant - timedelta(hours=1)).timestamp()
    run(monkeypatch)
    expired = read(path)
    assert expired["market"] == before["market"]
    assert expired["refresh"]["lastSuccess"]["quote"] == before["refresh"]["lastSuccess"]["quote"]
    assert expired["derived"]["expectedCagr"] is None
    assert expired["derived"]["kelly"]["fullKelly"] is None
    assert snapshot.read_manifest(folder)["tickers"]["ABC"]["eligibility"] == "blocked"
    assert read(folder / "VT.json")["derived"]["expectedCagr"] is not None


@pytest.mark.parametrize("reason", ["new", "modified", "filing", "split", "earnings"])
def test_retention_cannot_bypass_other_safeguards(universe, monkeypatch, reason):
    folder, feeds = universe
    path = folder / "ABC.json"
    if reason == "earnings":
        feeds["ABC"]["nextEarningsDate"] = str(NOW.date())
    if reason != "new":
        run(monkeypatch)
    Clock.instant += timedelta(minutes=15)
    feeds["ABC"] = {}
    if reason == "modified":
        cfg = read(path)
        cfg["market"]["price"] = 999
        sources.write_json(path, cfg)
    elif reason == "filing":
        filing = dict(ticker="ABC", kind="filing", form="10-Q", url="pending")
        sources.write_json(
            folder / "event_flags.json", dict(generatedAt=NOW.isoformat(), flags=[filing])
        )
    elif reason == "split":
        feeds["ABC"]["splitEpoch"] = NOW.timestamp()
    elif reason == "new":
        feeds["ABC"]["price"] = 999
    run(monkeypatch)
    cfg = read(path)
    assert cfg["refresh"]["marketRefreshFailed"]
    assert not clocks.permitted(cfg, "valuation", Clock.instant)
    assert cfg["derived"]["kelly"]["fullKelly"] is None
    assert cfg["derived"]["expectedCagr"] is None
    if reason == "new":
        assert cfg["market"]["marketDataUpdatedAt"] is None
        assert "price" not in cfg["market"]
    elif reason in ("split", "earnings"):
        assert cfg["refresh"]["pendingRelease"] == str(NOW.date())
    elif reason == "filing":
        assert cfg["pendingReports"] == ["pending"]
    assert read(folder / "VT.json")["derived"]["expectedCagr"] is not None
    snapshot.verify(folder, snapshot.read_manifest(folder))


def test_old_exchange_rate_disqualifies_converted_fields_on_failure(universe, monkeypatch):
    folder, feeds = universe
    monkeypatch.setitem(sync.CURRENCY_CONVERSION_TICKERS, "ABC", "CNY")
    sync.FX_FILE.write_text(json.dumps({"last_updated": str(NOW.date())}))
    feeds["ABC"].update(
        enterpriseValue=200, ebitda=20, marketCap=180, consensus={"fy1": {"epsAvg": 7}}
    )
    run(monkeypatch)
    path = folder / "ABC.json"
    assert read(path)["market"]["evToEbitda"] == 10
    sync.FX_FILE.write_text("{}")
    feeds["ABC"].clear()
    run(monkeypatch)
    market = read(path)["market"]
    assert market["price"] == 100
    assert not {"enterpriseValue", "ebitda", "evToEbitda", "consensus"} & market.keys()


def test_event_only_quote_cannot_become_standard_during_an_outage(universe, monkeypatch):
    folder, feeds = universe
    event = folder.parent.parent / "valuation/events/ABC.json"
    event.parent.mkdir()
    sources.write_json(event, dict(symbol="ABC", eps=5, reviewBy="2027-01-15"))
    run(monkeypatch)
    event.unlink()
    feeds["ABC"].clear()
    run(monkeypatch)
    cfg = read(folder / "ABC.json")
    assert clocks.eligibility(cfg, Clock.instant) == clocks.Eligibility.EVENT_ONLY
    assert cfg["derived"]["expectedCagr"] is None
    assert cfg["derived"]["kelly"]["fullKelly"] is None


def test_incremental_and_full_publications_are_identical(universe, monkeypatch):
    folder, feeds = universe
    summary = folder.parent / "summary.md"
    run(monkeypatch, "--rate-summary", str(summary))
    cfg = read(folder / "VT.json")
    assert cfg["derived"]["expectedMultiple"] and cfg["derived"]["kelly"]["fullKelly"] is not None
    history = folder / "VT.history.json"
    before = history.stat().st_mtime_ns
    manifest = folder / snapshot.MANIFEST
    first = read(manifest)
    saved = summary.read_text()
    summary.write_text("")
    solve = Mock(wraps=sync.solve_gh7_kelly)
    rates = Mock(wraps=sync.rate_sensitivity.snapshot)
    comparisons = Mock(wraps=valuation_inference.challenger)
    monkeypatch.setattr(valuation_inference, "challenger", comparisons)
    bands = Mock(wraps=sync.compute_pit_pe_reference_bands)
    monkeypatch.setattr(sync, "solve_gh7_kelly", solve)
    monkeypatch.setattr(sync.rate_sensitivity, "snapshot", rates)
    monkeypatch.setattr(sync, "compute_pit_pe_reference_bands", bands)
    Clock.instant += timedelta(minutes=3)
    run(monkeypatch, "--rate-summary", str(summary))
    assert not solve.called and not rates.called and not bands.called
    assert not comparisons.called
    assert summary.read_text() == saved
    assert before == history.stat().st_mtime_ns
    assert read(manifest)["revision"] != first["revision"]
    assert read(folder / "VT.json")["refresh"]["observedAt"] == Clock.instant.isoformat()
    feeds["ABC"]["price"] = 101
    run(monkeypatch)
    assert solve.call_count == 1 and rates.call_count == 1 and not bands.called
    assert rates.call_args.args[0]["symbol"] == "ABC"
    assert comparisons.call_count == 2
    expected = snapshot_files(folder)
    run(monkeypatch, "--full-rebuild")
    assert solve.call_count == 3 and rates.call_count == 3 and bands.call_count == 2
    assert comparisons.call_count == 6
    assert snapshot_files(folder) == expected


def test_dependency_edits_and_feed_failures(universe, monkeypatch):
    folder, feeds = universe
    run(monkeypatch)
    path = folder / "ABC.json"
    source = sources.source_path(path)
    cfg = read(source)
    cfg["scenarios"][0]["growth"]["epsCagr"] += 0.05
    sources.write_json(source, cfg)
    old = read(path)["derived"]["expectedCagr"]
    with pytest.raises(ValueError, match="assumptions changed"):
        run(monkeypatch, "--rates-only")
    run(monkeypatch)
    assert read(path)["derived"]["expectedCagr"] != old
    stages = snapshot.read_manifest(folder)["tickers"]["ABC"]["stages"]
    evidence = folder.parent.parent / "valuation/evidence/ABC.jsonl"
    evidence.parent.mkdir()
    evidence.write_text("\n")
    assert not snapshot.pages_ready(folder)
    run(monkeypatch)
    new = snapshot.read_manifest(folder)["tickers"]["ABC"]["stages"]
    assert new["rates"] != stages["rates"] and new["valuation"] == stages["valuation"]
    feeds["ABC"]["volatility"] = None
    run(monkeypatch)
    derived = read(path)["derived"]
    assert derived["expectedCagr"] is not None and derived["kelly"]["fullKelly"] is None
    feeds["ABC"].clear()
    run(monkeypatch)
    assert read(path)["derived"]["expectedCagr"] == derived["expectedCagr"]
    assert read(path)["derived"]["kelly"]["fullKelly"] is None
    assert snapshot.read_manifest(folder)["tickers"]["ABC"]["eligibility"] == "valuation_only"
    assert read(folder / "VT.json")["derived"]["expectedCagr"] is not None


def test_reviewed_events_are_published_and_verified_by_ticker(universe, monkeypatch):
    folder, _ = universe
    source = folder.parent.parent / "valuation/events/ABC.json"
    source.parent.mkdir()
    output = folder / "events/ABC.json"
    plan = dict(symbol="ABC", eps=5, reviewBy="2027-01-15")
    sources.write_json(source, plan)
    sources.write_json(source.with_name("OLD.json"), dict(symbol="OLD"))
    run(monkeypatch)
    assert read(output) == plan
    assert not (output.parent / "OLD.json").exists()
    refresh = read(folder / "ABC.json")["refresh"]
    assert refresh["eventHold"] and "valuation/events/ABC.json" in refresh["manualReview"]
    assert snapshot.pages_ready(folder)
    output.write_text("{}")
    assert not snapshot.pages_ready(folder)
    run(monkeypatch, "--ticker", "ABC")
    assert read(output) == plan
    sources.write_json(source, dict(plan, symbol="XYZ"))
    assert not snapshot.pages_ready(folder)
    with pytest.raises(ValueError, match="Invalid event plan"):
        run(monkeypatch)
    assert read(output) == plan
    source.unlink()
    run(monkeypatch, "--ticker", "VT")
    assert read(output) == plan
    run(monkeypatch)
    assert not output.exists() and snapshot.pages_ready(folder)


def test_publication_rejects_races_and_mixed_revisions(universe, monkeypatch):
    folder, _ = universe
    run(monkeypatch)
    manifest = snapshot.read_manifest(folder)
    snapshot.verify(folder, manifest)
    before = snapshot_files(folder)

    def change(_):
        sync.FUND_FILE.write_text('{"VT":55}')
        return None

    monkeypatch.setattr(sync, "fetch_insider_activity", change)
    with pytest.raises(ValueError, match="during sync"):
        run(monkeypatch)
    assert snapshot_files(folder) == before
    with pytest.raises(ValueError, match="inputs changed"):
        snapshot.verify(folder, manifest)
    monkeypatch.setattr(sync, "fetch_insider_activity", lambda _: None)
    sync.FUND_FILE.write_text("{}")
    Clock.instant += timedelta(days=5)
    with pytest.raises(ValueError, match="eligibility"):
        snapshot.verify(folder, manifest)
    Clock.instant = NOW
    sync.INDEX_FILE.write_text('{"tickers":[]}')
    with pytest.raises(ValueError, match="index"):
        snapshot.verify(folder, manifest)
    sync.INDEX_FILE.write_bytes(before[Path("index.json")])
    cfg = read(folder / "ABC.json")
    cfg["derived"]["expectedCagr"] = 999
    sources.write_json(folder / "ABC.json", cfg)
    with pytest.raises(ValueError, match="ABC"):
        snapshot.verify(folder, manifest)
    run(monkeypatch)
    assert read(folder / "ABC.json")["derived"]["expectedCagr"] != 999
    file = folder / snapshot.MANIFEST
    prior = risk_alerts.dependency_digest(
        folder, folder.parent, file.parent, file.parent, file.parent
    )
    file.write_text("{}")
    assert prior != risk_alerts.dependency_digest(
        folder, folder.parent, file.parent, file.parent, file.parent
    )
    with pytest.raises(ValueError, match="revision"):
        run(monkeypatch)
    run(monkeypatch, "--full-rebuild")
    snapshot.verify(folder, snapshot.read_manifest(folder))


def test_source_ownership_registration_and_scoping(universe, monkeypatch):
    folder, _ = universe
    path = folder / "ABC.json"
    source = sources.source_path(path)
    src = read(source)
    pred = dict(
        id="a", claim="Sales rise", probability=0.5, target_date="2027-02-01", resolved=False
    )
    src["predictions"] = [pred]
    src["reviewed_filings"] = [dict(url="test", reviewed_date="2026-12-01")]
    src["model"]["preferences"]["overrides"] = {"eps": 4, "epsAsOf": "2026-12-01"}
    sources.write_json(source, src)
    run(monkeypatch)
    assert read(source) == src
    assert read(path)["predictions"][0]["registered_date"] == "2026-12-26"
    vt = (folder / "VT.json").read_bytes()
    src["model"]["preferences"]["overrides"] = {}
    sources.write_json(source, src)
    run(monkeypatch, "--ticker", "ABC")
    assert (folder / "VT.json").read_bytes() == vt
    assert not read(path)["model"]["preferences"]["overrides"]
    assert read(path)["forecastOrigins"]["a"]["registered"] == "2026-12-26"
    assert event_scanner.reviewed_filing_urls(folder, ["ABC"]) == {"test"}
    for extra in ({"market": {}}, {"position": {"shares": 50}}, {"symbol": "VT"}):
        sources.write_json(source, dict(src, **extra))
        with pytest.raises(ValueError, match="assumptions"):
            run(monkeypatch)
    sources.write_json(source, dict(src, predictions=[]))
    with pytest.raises(ValueError, match="Registered forecasts"):
        run(monkeypatch)
    source.unlink()
    with pytest.raises(FileNotFoundError):
        run(monkeypatch)


def test_stale_source_recovery_preserves_registered_forecasts(universe, monkeypatch):
    folder, _ = universe
    path = folder / "ABC.json"
    source = sources.source_path(path)
    first = dict(
        id="a", claim="Sales rise", probability=0.5, target_date="2027-02-01", resolved=False
    )
    second = dict(first, id="b", claim="Margins rise", probability=0.6)
    reviewed = dict(read(source), predictions=[first, second])
    sources.write_json(source, reviewed)
    run(monkeypatch)
    published = snapshot_files(folder)
    before = read(path)
    assert set(before["forecastOrigins"]) == {"a", "b"}
    monkeypatch.setattr(Clock, "instant", NOW + timedelta(days=1))

    sources.write_json(source, dict(reviewed, predictions=[first]))
    with pytest.raises(ValueError, match="Registered forecasts missing"):
        run(monkeypatch)
    assert snapshot_files(folder) == published

    sources.write_json(source, dict(reviewed, predictions=[first, dict(second, probability=0.7)]))
    with pytest.raises(ValueError, match="Registered forecast changed"):
        run(monkeypatch)
    assert snapshot_files(folder) == published

    sources.write_json(source, reviewed)
    run(monkeypatch)
    after = read(path)
    assert after["forecastOrigins"] == before["forecastOrigins"]
    assert after["predictions"] == before["predictions"]
    snapshot.verify(folder, snapshot.read_manifest(folder))


def test_authoring_tools_target_sources(universe, monkeypatch):
    folder, _ = universe
    run(monkeypatch)
    path = folder / "ABC.json"
    before = path.read_bytes()
    proposal = dict(
        symbol="ABC",
        horizon={"proposed": 6},
        pins=parameter_proposals._inputs(folder, "ABC"),
        inputCases=parameter_proposals.digest(
            [read(sources.source_path(path))[k] for k in ("model", "scenarios")]
        ),
        probabilities=dict(signals=dict(evidenceIds=[])),
        posteriorEvidence=[],
        scenarios=[],
        asOf="2026-12-26",
        driftReasons=[],
    )
    proposal["proposalId"] = parameter_proposals.digest(proposal)
    assert parameter_proposals.apply_proposal_to_config(proposal, folder)
    assert scenario_checkpoints.load_config("ABC", folder)["model"]["preferences"]["horizon"] == 6
    assert scenario_checkpoints.apply_checkpoints("ABC", [dict(id="test")], folder) == 1
    monkeypatch.setattr(
        parameter_posteriors,
        "_collect_accepted_updates",
        lambda r: ({("base", "epsCagr"): (0.1, 0.03)}, {}),
    )
    evidence = sources.evidence_dir(folder) / "ABC.jsonl"
    source = sources.source_path(path)
    report = parameter_posteriors.build_report(
        read(source),
        [],
        sigma_floors={},
        config_sha256=parameter_store.fingerprint(source),
        evidence_sha256=parameter_store.fingerprint(evidence),
    )
    parameter_posteriors.apply_report_to_files(report, path, evidence)
    src = read(sources.source_path(path))
    assert src["predictions"][0]["id"] == "test"
    assert next(s for s in src["scenarios"] if s["id"] == "base")["growth"]["epsCagr"] == 0.1
    assert path.read_bytes() == before


def test_pages_waits_for_consistent_files_without_blocking_other_feeds(universe, monkeypatch):
    folder, feeds = universe
    assert not snapshot.pages_ready(folder)
    run(monkeypatch)
    assert snapshot.pages_ready(folder)
    record = snapshot.read_manifest(folder)
    for key in (
        "engine",
        "data/fund_data.json",
        "data/historical_prices.json",
        "data/output/performance_series.json",
        "data/checkpoints/fetched_eps_cache.json",
    ):
        changed = {**record, "inputs": {**record["inputs"], key: "different version"}}
        with pytest.raises(ValueError, match="inputs changed"):
            snapshot.verify(folder, changed, pages=True)
    Clock.instant += timedelta(days=5)
    (folder.parent / "fx_data.json").write_text("{}")
    assert snapshot.pages_ready(folder)
    sync.HOLDINGS_FILE.write_text("{}")
    assert not snapshot.pages_ready(folder)
    before = snapshot_files(folder)
    with pytest.raises(ValueError, match="Market refresh failed.*ABC"):
        run(monkeypatch)
    assert snapshot_files(folder) == before
    feeds["ABC"]["quoteEpoch"] = datetime(2026, 12, 30, 21, tzinfo=timezone.utc).timestamp()
    run(monkeypatch)
    assert snapshot.pages_ready(folder)
    (folder / "ABC.history.json").unlink()
    assert not snapshot.pages_ready(folder)


def test_assumptions_reject_ambiguous_keys_and_allow_disclosures(universe, monkeypatch):
    folder, _ = universe
    path = sources.source_path(folder / "ABC.json")
    src = read(path)
    src["disclosures"] = []
    sources.write_json(path, src)
    run(monkeypatch)
    assert read(folder / "ABC.json")["disclosures"] == []
    path.write_text('{"symbol":"ABC","symbol":"ABC"}')
    with pytest.raises(ValueError, match="duplicate key"):
        run(monkeypatch)


def test_scan_uses_registered_universe_before_sync(universe):
    folder, _ = universe
    retired = folder / "OLD.json"
    retired.write_text("{}")
    sources.source_path(retired).write_text("{}")
    assert event_scanner.tracked_tickers(folder) == ["ABC", "VT"]
    cmd = parameter_proposals._format_followup_command(["ABC"])
    assert (
        cmd.index("scenario_checkpoints") < cmd.rindex("sync_configs") < cmd.index("verify_thesis")
    )


def test_filing_units_must_match_before_reuse(universe, monkeypatch):
    folder, feeds = universe
    feeds["ABC"]["marketCap"] = 1000
    points = [{"d": "2026-12-01", "v": 5}]
    bundle = {"pitEps": points, "ttmShares": 10, "fcfPerShare": 3}
    monkeypatch.setattr(sync, "fetch_xbrl_fundamentals", lambda _: bundle)
    monkeypatch.setattr(
        sync,
        "_load_legacy_weekly_prices",
        lambda _: [{"d": f"2026-12-{i}", "c": 90 + i} for i in range(10, 16)],
    )
    run(monkeypatch)
    path = folder / "ABC.json"
    assert "historicalMultiples" in read(path)["market"]
    assert read(path)["refresh"]["filingThrough"] == "2026-12-01"
    run(monkeypatch)
    bundle["ttmShares"] = 1000
    run(monkeypatch)
    config = read(path)
    assert "historicalMultiples" not in config["market"]
    assert "filingThrough" not in config["refresh"]
    assert any("share count mismatch" in issue for issue in config["refresh"]["issues"])


def test_forecast_registration_cannot_duplicate_or_postdate_observation():
    from scripts.analysis.valuation_refresh import register

    claim = dict(
        id="c",
        claim="growth",
        target_date="2027-01-05",
        resolved=False,
        direction="bullish",
        probability=0.4,
    )
    for invalid in ([claim, claim], [dict(claim, registered_date="2026-12-27")]):
        with pytest.raises(ValueError, match="forecast"):
            register(dict(predictions=invalid), NOW.date())
    assert snapshot.engine_files()["utils/market_sessions.py"]


def test_pages_cli_checks_the_same_snapshot_without_site_packages():
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-E", "-S", "-m", "scripts.analysis.valuation_snapshot", "--pages"],
        cwd=root,
        text=True,
        capture_output=True,
        check=True,
    )
    expected = snapshot.pages_ready(root / "data/analysis")
    assert result.stdout.strip() == f"ready={str(expected).lower()}"
