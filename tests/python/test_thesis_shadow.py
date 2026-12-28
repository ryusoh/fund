"""Private research must be reproducible without touching portfolio files."""

import json
import sys

import pytest

from scripts.analysis import thesis_shadow as shadow

STAMP = "2026-03-03T22:00:00+00:00"
END = "2026-12-31"
SYMBOL = "XYZ"
TEXT = "The company shipped forty additional units this quarter."
CITE = {"file": "release.txt", "quote": TEXT}
SOURCE = "https://example.org/reports/2025"


def save(path, data):
    path.write_text(json.dumps(data))


def fixture_config():
    period = dict(
        fiscalEnd=END,
        revAvg=111e6,
        revAnalysts=8,
        epsAvg=4,
        analysts=4,
        vendorMethodology="normalized",
    )
    ttm = dict(
        currency="USD",
        periodStart="2025-01-01",
        periodEnd="2025-12-31",
        filed="2026-02-20",
        revenue=100e6,
        operatingIncome=20e6,
        dilutedShares=10e6,
    )
    market = dict(
        currency="USD",
        price=20,
        eps=2,
        dividendYield=1,
        marketDataUpdatedAt=STAMP,
        lookthrough=ttm,
        consensus=dict(asOf=STAMP, fy0=period),
        historicalMultiples=dict(peP25=10, peMedian=12, peP75=14, sampleCount=105),
    )
    prefs = dict(
        horizon=5, targetCagr=0.12, benchmark={"value": 0.07}, researchHold={"reason": "observe"}
    )
    scenarios = [
        dict(id=k, prob=p, growth=dict(epsCagr=0), valuation=dict(exitPe=m, exitCashPerShare=c))
        for k, p, m, c in [('bear', 0.25, 8, 2), ('base', 0.5, 12, 0), ('bull', 0.25, 16, 0)]
    ]
    return dict(
        symbol=SYMBOL,
        meta=dict(asOf=STAMP),
        model=dict(preferences=prefs),
        market=market,
        scenarios=scenarios,
        refresh=dict(
            observedAt=STAMP,
            filingThrough="2026-02-20",
            valuationUntil="2026-03-04T22:00:00+00:00",
            issues=["check basis"],
            lastSuccess=dict(consensus=STAMP, price=STAMP, quote="2026-03-03T20:00:00Z"),
        ),
    )


def publish(cfg):
    module = shadow.valuation_snapshot
    path = cfg.parent / module.MANIFEST
    path.parent.mkdir(exist_ok=True)
    data = {"tickers": {SYMBOL: {"config": module.digest(json.loads(cfg.read_text()))}}}
    save(path, dict(**data, revision=module.digest(data)))


@pytest.fixture()
def pilot(tmp_path):
    run = tmp_path / "research"
    (run / "sources").mkdir(parents=True)
    (run / "sources/release.txt").write_text(TEXT)
    save(
        run / "manifest.json",
        dict(
            symbol=SYMBOL,
            asOf=STAMP,
            fiscalEnd=END,
            sources={"release.txt": dict(date="2026-02-20", url=SOURCE)},
        ),
    )
    cases = {
        key: dict(
            salesM=s,
            marginPct=m,
            citation=CITE,
            driver="unit demand",
            falsifier="orders fall by June",
        )
        for key, s, m in [('low', 80, -10), ('central', 120, 25), ('high', 160, 40)]
    }
    forecast = dict(
        symbol=SYMBOL,
        fiscalEnd=END,
        cashTaxPct=20,
        parentPct=75,
        reinvestPct=50,
        **cases,
        **dict.fromkeys(shadow.COMMENTARY, 'Illustrative fixed assumptions'),
    )
    save(run / "forecast.json", forecast)
    cfg = tmp_path / "data/analysis/XYZ.json"
    cfg.parent.mkdir(parents=True)
    save(cfg, fixture_config())
    publish(cfg)
    return run, cfg


def seal(run, finding="no_edge"):
    packet = shadow.compare(run, run.parent)
    save(run / "comparison.json", packet)
    review = dict(
        comparisonId=packet["comparisonId"],
        finding=finding,
        nextCheck="2026-05-04",
        citation=CITE,
        **dict.fromkeys(shadow.CHALLENGE, "Observable change to units shipped"),
    )
    save(run / "challenge.json", review)
    return packet


def snapshot(root):
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_read_only_waterfall_and_published_boundaries(pilot):
    run, _ = pilot
    p = seal(run)
    before = snapshot(run.parent)
    report = shadow.report(run, run.parent)
    assert snapshot(run.parent) == before
    assert report["mode"] == "shadow" and report["status"] == "investor_decision_required"
    assert p["street"]["salesM"] == 111
    assert "operatingProfitM" not in p["street"]
    assert p["rule"]["salesM"] == pytest.approx(100 * 1.05 ** (365 / 365.25))
    assert p["levels"]["low"]["operatingProfitM"] == -8
    for name, row in report["sensitivities"].items():
        diff = p["levels"][name]["operatingProfitM"] - p["rule"]["operatingProfitM"]
        assert row["volumeProfitM"] + row["marginProfitM"] == pytest.approx(diff)
        assert row["operatingEpsDelta"] == pytest.approx(diff * 0.8 * 0.75 / 10)
        assert row["incrementalCashPerShare"] == pytest.approx(diff * 0.03)
        assert row["conditionalPv"]["3"] == pytest.approx(
            sum(diff * 0.03 / 1.07 ** (303 / 365.25 + i) for i in range(3))
        )
    assert report["sensitivities"]["central"]["salesVsStreetM"] == 9
    pub = report["published"]
    assert pub["quoteAsOf"] == "2026-03-03T20:00:00Z"
    assert pub["marketDataUpdatedAt"] == STAMP
    assert pub["benchmarkPV"] == pytest.approx(24.5 * (1.01 / 1.07) ** 5)
    assert pub["bearTotalReturn"] == pytest.approx(18 * 1.01**5 / 20 - 1)
    assert pub["hurdleEntry"] == pytest.approx(24.5 * (1.01 / 1.12) ** 5)
    assert pub["researchHold"]["reason"] == "observe"
    assert pub["exitPeAudit"]["holds"] and pub["exitPeAudit"]["recent"]["median"] == 12


def change(path, keys, value):
    raw = json.loads(path.read_text())
    obj = raw
    for name in keys.split(".")[:-1]:
        obj = obj[name]
    obj[keys.split(".")[-1]] = value
    save(path, raw)


@pytest.mark.parametrize(
    ("keys", "value"),
    [
        ("asOf", "2026-03-03"),
        ("asOf", "2026-03-03T22:00:00+02:00"),
        ("sources.release.txt.date", "2026-03-04"),
        ("symbol", "../XYZ"),
        ("fiscalEnd", "2024-12-31"),
    ],
)
def test_bad_manifest(pilot, keys, value):
    run, _ = pilot
    p = run / "manifest.json"
    if keys.startswith('sources'):
        change(p, "sources", {"release.txt": dict(date=value, url=SOURCE)})
    else:
        change(p, keys, value)
    with pytest.raises(ValueError):
        shadow.compare(run, run.parent)


@pytest.mark.parametrize(
    ("keys", "value"),
    [
        ("market.currency", "EUR"),
        ("refresh.eventHold", True),
        ("refresh.lastSuccess.quote", "2026-03-04T20:00:00Z"),
        ("refresh.lastSuccess.quote", "2026-02-25T20:00:00Z"),
        ("refresh.filingThrough", "2026-03-01"),
        ("meta.asOf", "2026-03-04T00:00:00Z"),
        ("refresh.valuationUntil", STAMP),
        ("market.lookthrough.dilutedShares", False),
        ("market.lookthrough.operatingIncome", None),
        ("market.lookthrough.filed", "2026-03-04"),
        ("market.lookthrough.periodStart", "2025-03-01"),
        ("model.preferences.horizon", 3),
    ],
)
def test_bad_snapshot(pilot, keys, value):
    run, cfg = pilot
    change(cfg, keys, value)
    publish(cfg)
    with pytest.raises(ValueError):
        shadow.compare(run, run.parent)


@pytest.mark.parametrize(
    ("keys", "value"),
    [
        ("symbol", "ABC"),
        ("central.marginPct", 101),
        ("central.salesM", 0),
        ("low.salesM", True),
        ("high.marginPct", 0),
        ("cashTaxPct", -1),
        ("funding", " "),
        ("low.citation.quote", "invented evidence here"),
        ("central.citation.file", "../release.txt"),
        ("action", "size"),
        ("high.weight", 0.9),
    ],
)
def test_bad_forecast(pilot, keys, value):
    run, _ = pilot
    change(run / "forecast.json", keys, value)
    with pytest.raises(ValueError):
        shadow.compare(run, run.parent)


@pytest.mark.parametrize(
    ("keys", "value"),
    [
        ("market.consensus.fy0.fiscalEnd", "2027-01-31"),
        ("market.consensus.asOf", "2027-01-01T22:00:00Z"),
        ("market.consensus.fy0.revAnalysts", 1),
        ("market.consensus", None),
    ],
)
def test_unavailable_benchmark_stays_unresolved(pilot, keys, value):
    run, cfg = pilot
    change(cfg, keys, value)
    publish(cfg)
    assert 'gap' in seal(run)["street"]
    with pytest.raises(ValueError, match="Street"):
        shadow.report(run, run.parent)
    change(run / "challenge.json", "finding", "unresolved")
    assert shadow.report(run, run.parent)["sensitivities"]["central"]["salesVsStreetM"] is None


@pytest.mark.parametrize(
    ("keys", "value"),
    [
        ("finding", "approve"),
        ("comparisonId", "replacement"),
        ("nextCheck", "2026-02-20"),
        ("selectedPrice", 120),
    ],
)
def test_no_reviewer_override(pilot, keys, value):
    run, _ = pilot
    seal(run)
    change(run / "challenge.json", keys, value)
    with pytest.raises(ValueError):
        shadow.report(run, run.parent)


def test_local_edit_before_comparison(pilot):
    run, cfg = pilot
    change(cfg, "market.price", 123)
    with pytest.raises(ValueError, match="publication"):
        shadow.compare(run, run.parent)


def test_exact_calendar_bridge_and_settlement(pilot):
    run, _ = pilot
    src = run / "sources/release.txt"
    quote = "We operate on a 52- or 53-week year, ending on the last Sunday in December."
    src.write_text(TEXT + " " + quote)
    packet = seal(run)
    bridge = run / "calendar.json"
    save(
        bridge,
        dict(
            comparisonId=packet["comparisonId"],
            issuerEnd="2026-12-27",
            citation=dict(CITE, quote=quote),
        ),
    )
    period = shadow.report(run, run.parent)["calendar"]
    assert period["vendorLabel"] == END and period["issuerEnd"] == "2026-12-27"
    actual = run / "actual.json"
    save(
        actual,
        dict(
            symbol=SYMBOL,
            fiscalEnd=END,
            source=SOURCE,
            asOf="2027-03-08",
            filed="2027-02-01",
            basis="USD millions GAAP",
            salesM=140,
            operatingProfitM=70,
        ),
    )
    with pytest.raises(ValueError, match="fiscalEnd mismatch"):
        shadow.score(run)
    change(actual, "fiscalEnd", "2026-12-27")
    assert shadow.score(run)["calendar"] == period
    for end in ("2026-12-26", "2026-12-20"):
        change(bridge, "issuerEnd", end)
        with pytest.raises(ValueError, match="calendar|weekday"):
            shadow.score(run)
    change(bridge, "issuerEnd", "2026-12-27")
    src.write_text(TEXT)
    with pytest.raises(ValueError, match="calendar source"):
        shadow.score(run)


def test_seals_and_no_silent_repricing(pilot):
    run, cfg = pilot
    seal(run)
    change(cfg, "market.price", 21)
    with pytest.raises(ValueError, match="Frozen"):
        shadow.report(run, run.parent)
    save(cfg, fixture_config())
    (run / "sources/release.txt").write_text(TEXT + " More evidence.")
    with pytest.raises(ValueError, match="Frozen"):
        shadow.report(run, run.parent)


def test_score_originals_after_market_moves(pilot):
    run, cfg = pilot
    seal(run)
    cfg.unlink()
    record = dict(
        symbol=SYMBOL,
        fiscalEnd=END,
        source=SOURCE,
        asOf="2027-03-08",
        filed="2027-02-01",
        basis="USD millions GAAP",
        salesM=140,
        operatingProfitM=70,
    )
    save(run / "actual.json", record)
    out = shadow.score(run)
    assert out["above"] and not out["below"]
    assert out["errors"]["analyst"]["operatingProfitM"] == {"signed": -40, "absolute": 40}
    assert out["errors"]["street"] == {"salesM": {"signed": -29, "absolute": 29}}
    change(run / "actual.json", "filed", "2028-01-01")
    with pytest.raises(ValueError, match="clock"):
        shadow.score(run)
    change(run / "comparison.json", "rule.salesM", 900)
    with pytest.raises(ValueError, match="Changed"):
        shadow.score(run)


def test_cli(pilot, monkeypatch, capsys):
    run, _ = pilot
    monkeypatch.setattr(shadow, "ROOT", run.parent)
    monkeypatch.setattr(sys, "argv", ["shadow", "compare", str(run)])
    shadow.main()
    assert json.loads(capsys.readouterr().out)["street"]["salesM"] == 111
    monkeypatch.setattr(sys, "argv", ["shadow", "score", str(run)])
    with pytest.raises(SystemExit, match="2"):
        shadow.main()
