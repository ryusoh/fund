"""Private research must be reproducible without touching portfolio files."""

import calendar
import json
import sys
from datetime import date, timedelta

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


def baseline():
    rows = []
    for year in range(2014, 2026):
        for q in range(1, 5):
            month = 3 * q
            end = date(year, month, calendar.monthrange(year, month)[1])
            rows.append(
                dict(
                    fy=year,
                    q=q,
                    start=f"{year}-01-01",
                    end=end.isoformat(),
                    filed=(end + timedelta(days=30)).isoformat(),
                    source=SOURCE,
                    salesM=25 * q,
                    costM=15 * q,
                    capacityM=40,
                )
            )
    return dict(
        symbol=SYMBOL,
        calendar="monthEnd",
        currency="USD",
        capacity="netPpe",
        quarter=4,
        fiscalMonth=12,
        statements=rows,
        guidance=[],
        vintages=[],
    )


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
            grossMarginPct=m + 20,
            variableOpexPct=10,
            fixedOpexM=s / 10,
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
    save(
        run / "demand.json",
        dict(
            symbol=SYMBOL,
            fiscalEnd=END,
            salesM=120,
            driver="new orders",
            falsifier="orders reverse",
            citation=CITE,
        ),
    )
    save(run / "sales-lock.json", shadow.demand(run))
    save(run / "forecast.json", forecast)
    save(run / "baseline.json", baseline())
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
        expansion=dict(condition="orders rise", obstacle="capacity", citation=CITE),
        contraction=dict(condition="orders decline", obstacle="backlog", citation=CITE),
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
        diff = p["levels"][name]["operatingProfitM"] - p["baseline"]["profitProxyM"]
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
        ("high.grossMarginPct", 0),
        ("central.grossMarginPct", 101),
        ("central.salesM", 115),
        ("central.fixedOpexM", -0.01),
        ("low.variableOpexPct", False),
        ("high.variableOpexPct", 101),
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
        ("nextCheck", "2027-01-01"),
        ("contraction.obstacle", " "),
        ("expansion.citation.quote", "unmatched directional evidence"),
        ("contraction.condition", "orders rise"),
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
    save(run / "sales-lock.json", shadow.demand(run))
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
    with pytest.raises(ValueError, match="Baseline calendar"):
        shadow.report(run, run.parent)
    period = shadow._calendar(run, packet)
    # Older frozen comparisons predate the baseline and still settle on the cited day.
    del packet["baseline"]
    del packet["comparisonId"]
    packet["comparisonId"] = shadow.digest(packet)
    save(run / "comparison.json", packet)
    change(bridge, "comparisonId", packet["comparisonId"])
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
    assert set(out["errors"]) == {
        "rule",
        "analyst",
        "street",
        "baseline",
        "equal",
        "runRate",
        "trend",
        "structural",
    }
    assert list(out["errors"]["baseline"]) == ["salesM"]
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


def guided_data():
    data = baseline()
    for year in range(2015, 2027):
        for row in data["statements"]:
            if row["fy"] == year:
                row["salesM"] *= 1.08 ** (year - 2014)
        data["guidance"].append(
            dict(fy=year, q=1, filed=f"{year}-01-23", lowM=30, highM=40, quote=TEXT, source=SOURCE)
        )
        if year < 2026:
            data["vintages"].append(
                dict(
                    fiscalEnd=f"{year}-12-31",
                    capture=f"{year}-02-14",
                    asOf=f"{year}-02-10",
                    analysts=3,
                    archiveHash="b" * 64,
                    source=SOURCE,
                    salesM=110,
                )
            )
    return data


def test_five_model_walk_and_physical_truncation(pilot):
    run, _ = pilot
    data = guided_data()
    save(run / "baseline.json", data)
    b = seal(run)["baseline"]
    assert set(b["models"]) == set(shadow.shadow_baseline.MODELS)
    assert sum(x["weight"] for x in b["stats"].values()) == pytest.approx(1)
    assert b["salesM"] == pytest.approx(
        sum(b["models"][k] * x["weight"] for k, x in b["stats"].items())
    )
    assert b["guidance"]["salesM"] == pytest.approx(35 / 91 * 365 * b["guidance"]["seasonal"])
    assert b["structural"]["salesM"] == min(
        b["structural"]["demandM"], b["structural"]["capacityM"]
    )
    assert 0 < b["persistence"] <= 1
    assert b["stats"]["trend"]["n"] == len(b["history"]) - 2
    for prior in b["history"]:
        cutoff = prior["decision"]
        assert prior["trainingCount"] == sum(h["actualFiled"] < cutoff for h in b["history"])
        if prior["trainingCount"] < 2:
            continue
        truncated = {**data}
        for key in ["statements", "guidance", "vintages"]:
            truncated[key] = [x for x in data[key] if x.get("filed", x.get("capture")) < cutoff]
        manifest = dict(symbol=SYMBOL, fiscalEnd=prior["issuerEnd"])
        earlier = shadow.shadow_baseline.build(
            truncated,
            manifest,
            date.fromisoformat(cutoff),
            prior["street"],
            truncated["statements"][-1]["end"],
        )
        for key in [
            "models",
            "stats",
            "salesM",
            "persistence",
            "trainingCount",
            "leaveOneYearOut",
            "pairedErrors",
            "equalSalesM",
        ]:
            assert earlier[key] == prior[key]
    data["vintages"][0]["salesM"] += 5
    save(run / "baseline.json", data)
    with pytest.raises(ValueError, match="Frozen"):
        shadow.report(run, run.parent)


def test_late_filing_and_guidance_cannot_enter_earlier_fit(pilot):
    run, _ = pilot
    data = guided_data()
    data["statements"][-1]["filed"] = "2026-03-03"
    save(run / "baseline.json", data)
    with pytest.raises(ValueError, match="Post-cutoff"):
        seal(run)
    data["statements"][-1]["filed"] = "2026-01-30"
    save(run / "baseline.json", data)
    original = seal(run)["baseline"]
    data["statements"][-1]["salesM"] *= 1.1
    save(run / "baseline.json", data)
    b = seal(run)["baseline"]
    assert b["history"][-1]["stats"] == original["history"][-1]["stats"]
    assert b["history"][-1]["actualM"] != original["history"][-1]["actualM"]
    assert b["history"][:-1] == original["history"][:-1]
    data["guidance"][-2]["filed"] = "2025-03-03"
    save(run / "baseline.json", data)
    without = seal(run)["baseline"]
    assert "guidance" not in without["history"][-1]["models"]
    assert without["history"][-1]["stats"]["guidance"]["weight"] == 0
    assert without["history"][:-1] == b["history"][:-1]


def test_missing_support_and_unmatched_estimates(pilot):
    run, _ = pilot
    data = guided_data()
    bad = data["vintages"][-1]
    data["vintages"] = [
        dict(bad, **changes)
        for changes in (
            {"fiscalEnd": "2025-11-30"},
            {"capture": "2025-03-03"},
            {"analysts": 1},
            {"asOf": "2024-01-01"},
            {"asOf": "2025-03-05"},
        )
    ]
    data["guidance"] = []
    del data["statements"][-1]["capacityM"]
    save(run / "baseline.json", data)
    b = seal(run)["baseline"]
    assert b["stats"]["street"]["n"] == 0 and b["models"]["street"] == 111
    for key in ("street", "guidance", "structural"):
        assert b["stats"][key]["weight"] == 0
    data["statements"] = data["statements"][-12:]
    save(run / "baseline.json", data)
    with pytest.raises(ValueError, match="Insufficient"):
        seal(run)


def test_matched_loss_beats_larger_error_only_on_paired_support():
    settled = [
        dict(actualM=100, models=dict(runRate=80, guidance=100, street=140)),
        dict(actualM=100, models=dict(runRate=190)),
    ]
    result = shadow.shadow_baseline._blend(
        dict(runRate=112, guidance=120, street=140, trend=300), settled
    )
    w = result["stats"]
    assert w["street"]["matchedRunMape"] == pytest.approx(0.2)
    assert w["runRate"]["mape"] == pytest.approx(0.55)
    assert w["guidance"]["rawWeight"] == pytest.approx(0.21 / 0.16)
    assert (
        w["runRate"]["weight"]
        > w["guidance"]["weight"]
        > w["street"]["weight"]
        > w["trend"]["weight"]
        == 0
    )


def test_long_quarter_and_issuer_calendar():
    module = shadow.shadow_baseline
    data = baseline()
    data.update(quarter=3, calendar="lastSunday")
    cutoff = date(2025, 12, 10)
    data["guidance"] = [
        dict(fy=2025, q=4, filed="2025-11-10", source=SOURCE, quote=TEXT, lowM=98, highM=98)
    ]
    rows = module._known(data["statements"], cutoff)
    stop = module._end(date(2025, 12, 31), "lastSunday")
    rows[2025, 3]["end"] = (stop - timedelta(days=98)).isoformat()
    outlook = module._outlook(data, rows, 2025, stop, cutoff, 364)
    assert outlook["days"] == 98
    assert outlook["salesM"] == pytest.approx(364 * outlook["seasonal"])
    assert module._end(date(2028, 1, 31), "lastSunday") == date(2028, 1, 30)
    assert module._shift(date(2024, 2, 29), -1) == date(2023, 2, 28)


@pytest.mark.parametrize(
    "kind", ["duplicate", "cost", "negative", "outlook", "month", "period", "currency", "mixed"]
)
def test_malformed_sources_fail_closed(pilot, kind):
    run, _ = pilot
    data = guided_data()
    current = data["statements"][-1]
    if kind == "duplicate":
        data["statements"].append(current)
    elif kind == "cost":
        current["costM"] = True
    elif kind == "negative":
        current["salesM"] = 1
    elif kind == "outlook":
        data["guidance"][-1]["lowM"] = 50
    elif kind == "month":
        data["fiscalMonth"] = 1
    elif kind == "period":
        current["end"] = "2025-12-30"
    elif kind == "currency":
        data["currency"] = "CAD"
    else:
        current["start"] = "2025-01-02"
    save(run / "baseline.json", data)
    with pytest.raises(ValueError):
        seal(run)


def test_historical_quarter_must_be_latest_at_that_decision():
    module = shadow.shadow_baseline
    data = baseline()
    # A later Q1 appears before the historical May cutoff, despite a still-recent Q4.
    rows = module._known(data["statements"], date(2025, 5, 5))
    assert (2025, 1) in rows
    assert not module._issue(data, rows, date(2025, 12, 31), date(2025, 5, 5), [], {})
    earlier = module._known(data["statements"], date(2025, 4, 29))
    assert module._issue(data, earlier, date(2025, 12, 31), date(2025, 4, 29), [], {})


def test_q1_outlook_requires_publication_by_actual_quarter_end():
    module = shadow.shadow_baseline
    data = guided_data()
    day = date(2026, 4, 5)
    rows = module._known(data["statements"], day)
    data["guidance"][-1]["filed"] = "2026-04-01"
    with pytest.raises(ValueError, match="guidance period"):
        module._outlook(data, rows, 2025, date(2025, 12, 31), day, 365)
    data["guidance"][-1]["filed"] = "2026-03-31"
    assert module._outlook(data, rows, 2025, date(2025, 12, 31), day, 365)


def test_estimate_date_outweighs_later_archive_capture():
    row = guided_data()["vintages"][-1]
    stale = dict(row, capture="2025-02-20", asOf="2024-12-10")
    newer = dict(row, capture="2025-02-19", asOf="2025-02-19")
    picked = shadow.shadow_baseline._vintage([stale, newer], date(2025, 12, 31), date(2025, 3, 3))
    assert picked == newer


def test_separate_demand_lock_and_expense_reconciliation(pilot):
    run, _ = pilot
    packet = seal(run)
    assert packet["salesLock"] == shadow.demand(run)
    assert packet["demand"]["salesM"] == 120
    base = packet["levels"]["central"]
    assert (base["grossProfitM"], base["variableOpexM"], base["fixedOpexM"]) == (54, 12, 12)
    assert (base["operatingProfitM"], base["marginPct"]) == (30, 25)
    leverage = packet["leverage"]
    assert leverage["forecastChangePp"] == 5
    for key, goal in [("expansion", 22), ("contraction", 18)]:
        test = leverage[key]
        assert test["targetMarginPct"] == goal
        assert test["requiredGrossMarginPct"] == goal + 20
        assert test["profitAtCentralSalesM"] == pytest.approx(1.2 * goal)
        assert test["salesBoundaryM"] == pytest.approx(1200 / (35 - goal))
        assert test["salesRule"] == ("atLeast" if key == "expansion" else "atMost")
    for key, bridge in leverage["swings"].items():
        assert sum(
            bridge[x] for x in ["volumeM", "grossMarginM", "variableRateM", "fixedM"]
        ) == pytest.approx(packet["levels"][key]["operatingProfitM"] - 30)
    change(run / "demand.json", "driver", "revision after seeing costs")
    with pytest.raises(ValueError, match="sales lock"):
        shadow.compare(run, run.parent)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("salesM", False),
        ("symbol", "other"),
        ("fiscalEnd", "2027-12-31"),
        ("citation.quote", "unsourced sales"),
        ("marginPct", 20),
    ],
)
def test_invalid_demand_cannot_lock(pilot, field, value):
    run, _ = pilot
    change(run / "demand.json", field, value)
    with pytest.raises(ValueError):
        shadow.demand(run)


def test_an_extra_document_change_breaks_the_lock(pilot):
    run, _ = pilot
    (run / "sources/release.txt").write_text(TEXT + " Subsequent disclosure.")
    with pytest.raises(ValueError, match="sales lock"):
        shadow.compare(run, run.parent)


def test_sales_only_limits_and_margin_losses():
    model = shadow.operating_leverage
    for fixed, direction in [(0, "all"), (5, "none")]:
        case = model.operating_case(
            dict(salesM=100, grossMarginPct=25, variableOpexPct=5, fixedOpexM=fixed)
        )
        levels = dict.fromkeys(shadow.CASES, case)
        expansion = model.leverage(levels, 18)["expansion"]
        assert expansion["salesRule"] == direction
        assert expansion["salesBoundaryM"] is None
        down = model.leverage(levels, 22)["contraction"]
        assert down["salesRule"] == "all"
        if fixed == 0:
            assert model.leverage(levels, 21)["contraction"]["salesRule"] == "none"
    result = model.settle({"salesM": 80, "marginPct": -5}, -3, 100, -1)
    assert result["forecastMove"] == "contraction"
    assert result["actualMove"] == "expansion"
    assert result["salesEffectM"] == pytest.approx(0.2)
    assert result["marginEffectM"] == pytest.approx(-3.2)
    assert result["analystErrorPp"] == -4
    assert result["trailingAbsolutePp"] == 2


def test_archive_reproduction_and_new_comparison_rejects_margin_only(pilot):
    run, _ = pilot
    raw = json.loads((run / "forecast.json").read_text())
    for key, margin in zip(shadow.CASES, [-10, 25, 40], strict=True):
        for field in shadow.operating_leverage.COSTS:
            del raw[key][field]
        raw[key]["marginPct"] = margin
    save(run / "forecast.json", raw)
    with pytest.raises(ValueError, match="Case fields"):
        shadow.compare(run, run.parent)
    (run / "sales-lock.json").unlink()
    (run / "demand.json").unlink()
    old = shadow._compare(run, run.parent, archived=True)
    save(run / "comparison.json", old)
    save(
        run / "challenge.json",
        dict(
            comparisonId=old["comparisonId"],
            finding="no_edge",
            nextCheck="2026-06-01",
            citation=CITE,
            **dict.fromkeys(shadow.CHALLENGE, "original text"),
        ),
    )
    assert "leverage" not in shadow.report(run, run.parent)["comparison"]


def test_sparse_forecast_weight_and_paired_influence():
    m = shadow.shadow_baseline
    models = dict(runRate=115, guidance=90)
    rows = [dict(issuerEnd="2025-01-01", actualM=100, models=dict(runRate=80, guidance=100))]
    old = m._blend(models, rows, legacy=True)
    assert old["stats"]["guidance"]["weight"] == pytest.approx(21 / 37)
    new = m._blend(models, rows)
    assert new["stats"]["guidance"]["weight"] == pytest.approx(21 / 85)
    assert new["stats"]["guidance"]["reliability"] == 0.25
    assert new["equalSalesM"] == 102.5
    assert new["leaveOneYearOut"][0]["salesM"] is None
    assert new["pairedErrors"]["runRate/guidance"]["signedErrorCorrelation"] is None
    for j in (1, 2):
        rows.append(dict(actualM=100, models=dict(runRate=80 + j * 10, guidance=100 - 10 * j)))
    result = m._blend(models, rows)
    assert result["pairedErrors"]["runRate/guidance"]["signedErrorCorrelation"] == pytest.approx(-1)
    assert result["leaveOneYearOut"][0]["salesM"] == m._blend(models, rows[1:])["salesM"]


def test_historical_unchanged_blend_still_reproducible(pilot):
    run, _ = pilot
    seal(run)
    previous = shadow._compare(run, run.parent, archived=False, legacy=True)
    assert "blendVersion" not in previous["baseline"]
    save(run / "comparison.json", previous)
    change(run / "challenge.json", "comparisonId", previous["comparisonId"])
    assert shadow.report(run, run.parent)["comparison"] == previous
