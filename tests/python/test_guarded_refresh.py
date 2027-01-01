"""Regression checks for the scheduled cross-ticker refresh."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import auto_references, insider_activity, risk_alerts, sync_configs
from scripts.analysis import valuation_freshness as clocks
from scripts.analysis import valuation_refresh as refresh

NOW = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
DAY = NOW.date()
QUOTE = datetime(2026, 12, 24, 18, tzinfo=timezone.utc).timestamp()
Row = dict[str, Any]


def sample() -> Row:
    cfg = sync_configs.ensure_structure(
        "XYZ",
        dict(
            market=dict(
                currency="USD",
                price=100,
                eps=5,
                dividendYield=1,
                volatility=0.1,
                evToEbitda=9,
                marketDataUpdatedAt=NOW.isoformat(),
                insiderActivity={"clusterBuySignal": True},
                consensus={"fy1": {"epsAvg": 7}},
            ),
            risk={"volatility": 0.3},
            decision_journal=[{"date": "2026-12-01", "review_date": "2027-01-01"}],
            belief_state={"confidence": 0, "probability": 0},
            model={"preferences": {"overrides": {"eps": 5, "epsAsOf": "2026-12-01"}}},
        ),
    )
    clocks.record(cfg, feed(), {"price", "eps", "consensus", "forwardEps"}, NOW)
    return cfg


def feed() -> Row:
    return dict(
        price=100,
        eps=5,
        dividendYield=1,
        currency="USD",
        quoteEpoch=QUOTE,
        marketDataUpdatedAt=NOW.isoformat(),
        volatility=0.3,
        volatilityThrough="2026-12-24",
        volatilitySamples=245,
        volatilityMethod="annual",
    )


def test_partial_failure_and_expiry() -> None:
    cfg = sample()
    assert cfg["belief_state"]["confidence"] == 0 and "as_of" not in cfg["belief_state"]
    assert clocks.permitted(cfg, "valuation", NOW)
    assert clocks.permitted(cfg, "sizing", NOW)
    assert not clocks.permitted(cfg, "valuation", NOW + timedelta(days=3))
    assert not clocks.permitted(cfg, "valuation", NOW - timedelta(seconds=1))
    assert "consensus" not in cfg["market"] and "evToEbitda" not in cfg["market"]
    assert clocks.quote_deadline(NOW.timestamp(), NOW) is None
    assert clocks.quote_deadline(QUOTE - 86400, NOW) is None
    initial = cfg["refresh"]["lastSuccess"]["volatility"]
    clocks.record(cfg, dict(feed(), volatility=None), set(), NOW)
    assert clocks.permitted(cfg, "valuation", NOW) and not clocks.permitted(cfg, "sizing", NOW)
    assert cfg["refresh"]["lastSuccess"]["volatility"] == initial
    assert cfg["risk"]["volatility"] is None
    clocks.filings(cfg, None, None, DAY)
    assert "insiderActivity" not in cfg["market"]
    clocks.record(cfg, {}, set(), NOW)
    assert not clocks.permitted(cfg, "valuation", NOW)
    assert cfg["market"]["marketDataUpdatedAt"] is None
    assert not clocks.permitted({"refresh": {}}, "valuation", NOW)


def test_override_deadlines_are_independent() -> None:
    cfg = sample()
    ov = cfg["model"]["preferences"]["overrides"]
    ov.update(volatility=0.4, volatilityAsOf="2026-12-10")
    clocks.record(cfg, feed(), set(), NOW)
    assert not clocks.permitted(cfg, "sizing", NOW) and clocks.permitted(cfg, "valuation", NOW)
    for stamp in ("invalid", "2026-08-25", "2027-01-01"):
        ov["epsAsOf"] = stamp
        clocks.record(cfg, feed(), set(), NOW)
        assert not clocks.permitted(cfg, "valuation", NOW)
    cfg["decision_journal"] = []
    assert clocks.manual_expiry(cfg, DAY, []) == DAY


@pytest.mark.parametrize(
    "formula,inputs,value",
    [
        ("fy26EstB * (1 + cagr)^5", dict(fy26EstB=5, cagr=0.2), 5 * 1.2**5),
        ("baseB * (1 + cagr)^5", dict(baseB=1, cagr=0), 1),
        ("volumeRmbB * rate / rmbPerUsd", dict(volumeRmbB=70, rate=0.2, rmbPerUsd=7), 2),
        (
            "fy2031B + increment2032B + increment2033B",
            dict(fy2031B=8, increment2032B=3, increment2033B=1),
            12,
        ),
        ("netB", dict(netB=6), 6),
        ("unitsM * aspK", dict(unitsM=3, aspK=20), 60),
        ("close * externalB", dict(close=0, externalB=25), 0),
    ],
)
def test_drivers(formula: str, inputs: Row, value: float) -> None:
    leg = dict(formula=formula, inputs=inputs, valueB=value)
    block = dict(
        revenueBuild=[leg], netMargin=0.1, sharesM=100, derivedRevenueB=value, derivedEps=value
    )
    assert refresh.rebuild(block)["aligned"]
    leg["valueB"] = value + 1
    assert not refresh.rebuild(block)["aligned"]
    with pytest.raises(ValueError):
        refresh.rebuild(dict(block, sharesM=-1))
    with pytest.raises(ValueError):
        refresh.revenue(dict(leg, formula="unknown"))
    with pytest.raises(ValueError):
        refresh.revenue(dict(leg, inputs={"x": float("inf")}))


@pytest.mark.parametrize(
    ("basis", "cash", "flagged"),
    [
        ("operatingExInterest", 7.95, False),
        ("taxedOperating", 0, False),
        ("reported", 7.95, True),
        ("operatingExInterest", True, True),
        ("operatingExInterest", float("nan"), True),
    ],
)
def test_scenario_cash_needs_operating_basis(basis: str, cash: float, flagged: bool) -> None:
    cfg = sample()
    cfg["model"]["preferences"]["overrides"]["epsBasis"] = basis
    valuation = cfg["scenarios"][0]["valuation"]
    valuation["exitCashPerShare"] = cash
    cfg["refresh"] = {"issues": []}
    refresh._review_drivers(cfg, DAY)
    assert ("unclassified scenario fields" in cfg["refresh"]["issues"]) is flagged
    assert valuation["exitCashPerShare"] is cash

    valuation["otherCash"] = 1
    cfg["refresh"] = {"issues": []}
    refresh._review_drivers(cfg, DAY)
    assert "unclassified scenario fields" in cfg["refresh"]["issues"]


def test_register_filing_and_forecast_hold(tmp_path: Path) -> None:
    cfg = sample()
    cfg["predictions"] = [
        dict(id="p", claim="capacity", target_date="2027-12-31", probability=0.3, resolved=False),
        dict(id="checkpoint:a"),
    ]
    report = dict(ticker="XYZ", kind="filing", form="10-Q", url="filing")
    flags = tmp_path / "event_flags.json"
    flags.write_text(
        json.dumps(dict(generatedAt=str(DAY), flags=[report, dict(report, form="8-K")]))
    )
    cfg["scenarios"][0]["drivers"] = {"unknown": 2}
    cfg["scenarios"][0]["extra"] = 1
    refresh.prepare(cfg, tmp_path, DAY)
    assert not clocks.permitted(cfg, "valuation", NOW)
    assert cfg["pendingReports"] == ["filing"]
    assert cfg["predictions"][0]["registered_date"] == str(DAY)
    assert "unclassified scenario fields" in cfg["refresh"]["issues"]
    flags.write_text("{}")
    refresh.filing_review(cfg, tmp_path, DAY)
    assert cfg["pendingReports"]
    cfg["reviewed_filings"] = [dict(url="filing", reviewed_date=str(DAY))]
    refresh.filing_review(cfg, tmp_path, DAY)
    assert not cfg["pendingReports"]
    cfg["predictions"][0]["probability"] = 0.6
    with pytest.raises(ValueError, match="Registered"):
        refresh.register(cfg, DAY)


def test_history_and_fiscal_contract(tmp_path: Path) -> None:
    cfg = sample()
    market = cfg["market"]
    prefs = cfg["model"]["preferences"]
    prefs["overrides"].update(baseEnd="2025-12-31", epsBasis="adjusted")
    prefs["consensusAnchor"] = dict(
        basis="adjusted", currency="USD", reviewed=str(DAY), source="issuer", fiscalEnd="2027-12-31"
    )
    market["consensus"] = dict(
        fy0=dict(epsAvg=5),
        fy1=dict(epsAvg=7.2, analysts=9, epsDispersionPct=0.1, fiscalEnd="2027-12-31"),
        asOf=str(DAY),
    )
    market.update(
        historicalMultiples=dict(peP25=10, peP75=20, peMedian=15, sampleCount=100),
        netShareChange3y=0.01,
    )
    base = next(s for s in cfg["scenarios"] if s["id"] == "base")
    base["growth"].update(nearTermYears=2, nearTermCagr=0.19, nearTermCagrSigma=0.05)
    cfg["guidance_history"] = [
        dict(fiscalYear=2025, status="actual", actualRevB=15, initialGuideRevB=14),
        dict(fiscalYear=2026, status="open", initialGuideRevB=18),
    ]
    clocks.filings(
        cfg,
        dict(pitEps=[{"d": str(DAY)}], netShareChange3y=0.01),
        dict(complete=True, asOf=str(DAY)),
        DAY,
    )
    refresh.prepare(cfg, tmp_path, DAY)
    history = dict(
        epsPointInTimeCertified=True,
        eps=[dict(d=f"{year}-12-01", v=year - 2019) for year in range(2020, 2027)],
    )
    refresh.estimate(cfg, history)
    state = cfg["refresh"]
    assert state["estimates"]["reportedPe"]["peMedian"] == 15
    assert state["estimates"]["netIssuance"] == 0.01
    assert state["estimates"]["persistence"]["trials"] == 4
    assert state["estimates"]["history"]["point"] > 0
    assert state["matchedGrowth"] == 0.2
    assert state["guidance"]["sampleCount"] == 1
    auto: Row = {"alerts": {}}
    auto_references.update_growth(cfg, {"base": base}, tmp_path / "e", DAY, auto)
    assert base["growth"]["nearTermCagr"] == 0.2
    prefs["annualPlan"] = dict(ends=["2027-12-31", "2028-12-31"], unit="share", basis="adjusted")
    prefs["consensusAnchor"]["unit"] = "share"
    assert not refresh.fiscal_anchor(cfg, DAY) and "comparableGrowth" not in state
    prefs["annualPlan"]["ends"] = ["2026-12-31", "2027-12-31"]
    assert refresh.fiscal_anchor(cfg, DAY)
    del prefs["annualPlan"]
    market["consensus"]["fy1"]["vendorMethodology"] = "unverified"
    assert not refresh.fiscal_anchor(cfg, DAY)
    prefs["consensusAnchor"]["vendorMethodology"] = "unverified"
    assert not refresh.fiscal_anchor(cfg, DAY)
    market["consensus"]["fy1"]["vendorMethodology"] = "normalized"
    assert not refresh.fiscal_anchor(cfg, DAY)
    assert "matchedGrowth" not in state
    prefs["consensusAnchor"]["vendorMethodology"] = "normalized"
    assert not refresh.fiscal_anchor(cfg, DAY)
    state["eps"]["status"] = "reconciled"
    assert refresh.fiscal_anchor(cfg, DAY)
    market["consensus"]["fy1"]["vendorMethodology"] = "gaap"
    assert not refresh.fiscal_anchor(cfg, DAY)
    market["consensus"]["fy1"]["vendorMethodology"] = "normalized"
    market["consensus"]["fy1"]["epsAvg"] = 120
    assert not refresh.fiscal_anchor(cfg, DAY)
    from scripts.analysis.belief_gap import evaluate_scenario_consensus_gap

    diag = evaluate_scenario_consensus_gap(cfg)
    assert diag["status"] == "WARN" and "adoption withheld" in diag["detail"]
    assert "matchedGrowth" not in state
    base["growth"]["nearTermYears"] = 1
    assert not refresh.fiscal_anchor(cfg, DAY)
    assert "comparableGrowth" not in state
    prefs["consensusAnchor"]["basis"] = "reported"
    assert not refresh.fiscal_anchor(cfg, DAY)


def test_event_requires_review_and_reconciliation(tmp_path: Path) -> None:
    cfg = sample()
    cfg["symbol"] = "MRVL"
    refresh.prepare(cfg, tmp_path, DAY)
    assert cfg["refresh"]["eventHold"] and not clocks.permitted(cfg, "valuation", NOW)
    cfg["model"]["preferences"]["overrides"]["epsBridge"] = [
        dict(delta=1, available="2026-12-24", source="report", basis="GAAP")
    ]
    cfg["scenarios"] = []
    refresh.prepare(cfg, tmp_path, DAY)
    assert "unreconciled EPS or cash recovery" in cfg["refresh"]["issues"]
    assert "retired thesis" in cfg["refresh"]["issues"]
    refresh.estimate(cfg, {})
    assert "drivers" not in cfg["refresh"]["estimates"]


@pytest.mark.parametrize(
    ("shares", "mismatch"), [(10, False), (15, False), (16, True), (50, True), (None, False)]
)
def test_guarded_sync_passes_share_basis_to_filings(
    sync_sandbox: Path, monkeypatch: pytest.MonkeyPatch, shares: int | None, mismatch: bool
) -> None:
    # The synthetic quote must be live at the observation under test.
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "FixedClock":
            return cls.fromtimestamp(NOW.timestamp(), tz)

    monkeypatch.setattr(sync_configs, "datetime", FixedClock)
    cfg = sample()
    cfg.pop("refresh")
    cfg["symbol"] = "XYZ"
    sync_configs.HOLDINGS_FILE.write_text(json.dumps({"XYZ": {"shares": 100}}))
    path = sync_sandbox / "XYZ.json"
    path.write_text(json.dumps(cfg))
    monkeypatch.setattr(sys, "argv", ["sync", "--guarded"])
    monkeypatch.setattr(
        sync_configs, "fetch_market_metadata", lambda _: dict(feed(), marketCap=1000)
    )
    monkeypatch.setattr(
        sync_configs, "fetch_xbrl_fundamentals", lambda _: dict(ttmShares=shares, pitEps=[])
    )

    # Keep the fixture quote current so the share-basis check sees the market cap.
    class FixtureClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> FixtureClock:
            return cls.fromtimestamp(NOW.timestamp(), tz)

    monkeypatch.setattr(sync_configs, "datetime", FixtureClock)
    sync_configs.main()
    issues = json.loads(path.read_text())["refresh"]["issues"]
    assert any("share count mismatch" in issue for issue in issues) is mismatch
    assert any("no comparable trailing USD EPS" in issue for issue in issues) is (not mismatch)


@pytest.mark.parametrize(
    ("end", "filed", "shares", "valid"),
    [
        ("2026-10-31", "2026-12-17", 10, True),
        ("2026-07-31", "2026-12-17", 10, False),
        ("2026-10-31", "2026-12-25", 10, False),
        ("2026-10-31", "2026-12-17", 50, False),
        ("2026-10-31", "2026-12-17", None, False),
    ],
)
def test_filed_eps_bridge_in_guarded_sync(
    sync_sandbox: Path,
    monkeypatch: pytest.MonkeyPatch,
    end: str,
    filed: str,
    shares: int | None,
    valid: bool,
) -> None:
    class FixedClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> FixedClock:
            return cls.fromtimestamp(NOW.timestamp(), tz)

    cfg = sample()
    cfg["model"]["preferences"]["overrides"].update(
        eps=1.75,
        epsAsOf="2026-12-24",
        baseEnd="2026-10-31",
        epsBridge=[dict(delta=-0.34, available="2026-12-17", source="10-K", basis="operating")],
    )
    path = sync_sandbox / "XYZ.json"
    path.write_text(json.dumps(cfg))
    sync_configs.HOLDINGS_FILE.write_text(json.dumps({"XYZ": {"shares": 0}}))
    monkeypatch.setattr(sys, "argv", ["sync", "--guarded", "--ticker", "XYZ"])
    monkeypatch.setattr(sync_configs, "datetime", FixedClock)
    monkeypatch.setattr(clocks, "datetime", FixedClock)
    monkeypatch.setattr(
        sync_configs, "fetch_market_metadata", lambda _: dict(feed(), marketCap=1000, eps=2.84)
    )
    point = dict(end=end, d=filed, v=2.09)
    monkeypatch.setattr(
        sync_configs, "fetch_xbrl_fundamentals", lambda _: dict(ttmShares=shares, pitEps=[point])
    )
    sync_configs.main()
    result = json.loads(path.read_text())
    assert result["market"]["eps"] == 2.84
    assert clocks.permitted(result, "valuation", NOW) is valid
    assert (result["derived"]["expectedCagr"] is not None) is valid
    if valid:
        assert result["refresh"]["eps"]["reported"] == 2.09
        assert result["refresh"]["eps"]["status"] == "reconciled"
        assert not clocks.permitted(result, "sizing", NOW)
    else:
        assert "unreconciled EPS or cash recovery" in result["refresh"]["issues"]


def test_workflow(sync_sandbox: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FixtureClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> FixtureClock:
            return cls.fromtimestamp(NOW.timestamp(), tz)

    for module in (sync_configs, clocks, sync_configs.snapshot):
        monkeypatch.setattr(module, "datetime", FixtureClock)
    d = sync_sandbox
    cfg = sample()
    cfg.pop("refresh")
    cfg["symbol"] = "VT"
    cfg["position"]["shares"] = 100
    cfg["scenarios"][0]["extras"] = {"new": 1}
    path = d / "VT.json"
    path.write_text(json.dumps(cfg))
    summary = d.parent / "review.md"
    monkeypatch.setattr(sys, "argv", ["sync", "--guarded", "--rate-summary", str(summary)])
    monkeypatch.setattr(sync_configs, "fetch_market_metadata", lambda _: feed())
    sync_configs.main()
    result = json.loads(path.read_text())
    assert result["scenarios"][0]["extras"] == {"new": 1}
    assert "refresh" in result and "VT" in summary.read_text()
    result["model"]["preferences"]["overrides"]["unexpected"] = ["unsupported"]
    path.write_text(json.dumps(result))
    with pytest.raises(ValueError, match="unsupported"):
        sync_configs.main()


def test_review_alerts(tmp_path: Path) -> None:
    cfg = sample()
    cfg["scenarios"][0]["macroState"] = "ai_capex_normal"
    cfg["refresh"]["sizingUntil"] = None
    rows = risk_alerts.review_alerts({"XYZ": cfg}, {})
    assert "thematic" in rows[0]["detail"]
    assert "$" not in rows[0]["detail"]
    insider = dict(severity="OPPORTUNITY", category="insider", ticker="XYZ")
    assert not risk_alerts._filter_stale_opportunities([insider], {"XYZ": cfg}, DAY)
    cfg["market"]["insiderActivity"] = dict(asOf=str(DAY), complete=True)
    assert risk_alerts._filter_stale_opportunities([insider], {"XYZ": cfg}, DAY) == [insider]
    f = tmp_path / "a"
    digest = risk_alerts.dependency_digest(tmp_path, tmp_path, f, f, f)
    f.write_text("change")
    assert digest != risk_alerts.dependency_digest(tmp_path, tmp_path, f, f, f)


def test_insiders_and_volatility() -> None:
    assert not insider_activity.parse_form4_xml(
        "<ownershipDocument>Employee Stock Purchase Plan</ownershipDocument>"
    )
    assert clocks.volatility([0.1, -0.1] * 100)[1] == "annual"
    assert clocks.volatility([0.1, -0.1] * 63 + [0.01, -0.01] * 60)[1] == "validated_42_126"
    assert sync_configs._convert_consensus_amount(5, "TWD", "USD", {"rates": {"USD": 1}}) is None


def test_undated_fund_price_and_unmatched_year() -> None:
    from scripts.analysis import belief_gap, parameter_proposals

    cfg = sample()
    cfg["market"]["consensus"] = dict(fy1=dict(epsAvg=9, analysts=10))
    assert belief_gap._resolve_effective_price(cfg, {"XYZ": 999}, False) == (100, "config_snapshot")
    assert belief_gap.evaluate_scenario_consensus_gap(cfg)["status"] == "SKIP"
    assert parameter_proposals._extract_street_stage1_signal(cfg, 5) is None


def test_release_held_until_both_reviews() -> None:
    from scripts.analysis import portfolio_kelly, rate_sensitivity, valuation_replay

    cfg = sample()
    clocks.record(cfg, dict(feed(), splitEpoch=QUOTE), set(), NOW, "2026-12-23")
    assert cfg["refresh"]["pendingRelease"] == "2026-12-24"
    cfg["decision_journal"][-1]["date"] = str(DAY)
    clocks.record(cfg, feed(), set(), NOW)
    assert not clocks.permitted(cfg, "valuation", NOW)
    cfg["refresh"]["valuationUntil"] = None
    cfg["refresh"]["sizingUntil"] = None
    assert "error" in rate_sensitivity.ticker(cfg, {}, DAY)
    assert "valuation unavailable" in risk_alerts.review_alerts({"XYZ": cfg}, {})[0]["detail"]
    with pytest.raises(ValueError, match="Expired"):
        valuation_replay._scenario_inputs(cfg, NOW)
    with pytest.raises(ValueError, match="Unavailable sizing"):
        portfolio_kelly._select_active_tickers({"XYZ": cfg}, {"XYZ": 0.05}, None)
    cfg["model"]["preferences"]["overrides"]["epsAsOf"] = str(DAY)
    clocks.record(cfg, feed(), set(), NOW)
    assert clocks.permitted(cfg, "valuation", NOW)
    clocks.record(cfg, dict(feed(), currency=None), set(), NOW)
    assert not clocks.permitted(cfg, "valuation", NOW)


def test_posterior_evidence_is_bounded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = sample()
    base = next(s for s in cfg["scenarios"] if s["id"] == "base")
    v = base["valuation"]
    v["exitPe"] = 15
    post = {"mean": 16, "sigma": 1.2}
    result = dict(acceptedGroupCount=2, posterior=post)
    monkeypatch.setattr(
        auto_references.proposals,
        "_collect_posterior_map",
        lambda *_: ({("base", "exitPe"): result}, []),
    )
    auto: Row = dict(alerts={})
    auto_references.update_growth(cfg, {"base": base}, tmp_path, DAY, auto)
    assert v["exitPe"] == 16 and v["exitPeSigma"] == 1.2
    post.update(mean=30, sigma=0.01)
    auto_references.update_growth(cfg, {"base": base}, tmp_path, DAY, auto)
    assert v["exitPe"] == 17 and v["exitPeSigma"] == 1.2
    post.update(mean=-1)
    auto_references.update_growth(cfg, {"base": base}, tmp_path, DAY, auto)
    assert v["exitPe"] == 17


def test_insider_coverage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data: Row = {}

    class Download:
        def normalize_ticker(self, sym: str) -> str:
            return sym

        async def resolve_company(self, sym: str) -> tuple[int, str, str]:
            return 123, sym, "123"

        async def fetch_submissions(self, cik: str) -> Row:
            return {"filings": {"recent": data}}

        async def fetch_file_bytes(self, url: str) -> bytes:
            return b"<invalid>"

        async def close(self) -> None:
            pass

    monkeypatch.setenv("SEC_USER_AGENT", "fixture")
    monkeypatch.setattr(insider_activity, "SecDownloader", lambda *_: Download())

    def fetch() -> Row | None:
        return insider_activity.fetch_insider_activity("TSM", as_of=DAY, workspace=tmp_path)

    assert fetch() is None
    data.update(
        form=["4"], filingDate=[str(DAY)], accessionNumber=["1"], primaryDocument=["file.htm"]
    )
    assert fetch() is None
    data.update(primaryDocument=["file.xml"])
    assert fetch() is None
    data.update(accessionNumber=[])
    assert fetch() is None
    tx = dict(
        security="ADS", reporterName="Name", transactionCode="P", shares=2, transactionDate=str(DAY)
    )

    async def filings(*args: Any, **kwargs: Any) -> tuple[list[Row], list[Row]]:
        return [tx], []

    monkeypatch.setattr(insider_activity, "_fetch_recent_insider_filings", filings)
    out = fetch()
    assert out and out["netShares90d"] == 10 and out["complete"]
    tx["security"] = "unknown"
    assert fetch() is None


def test_publication_recheck(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"asOf": str(DAY), "valuationDigest": "a", "dependencyDigest": "b"}
    monkeypatch.setattr(risk_alerts, "evaluate_all_alerts", lambda **_: {"payload": payload})
    (tmp_path / "alerts.json").write_text(json.dumps(payload))
    args = ["--data-dir", str(tmp_path), "--check-inputs"]
    assert risk_alerts.main(args) == 0
    payload["dependencyDigest"] = "updated"
    with pytest.raises(SystemExit, match="changed dependencies"):
        risk_alerts.main(args)


def test_vendor_period_provenance() -> None:
    from types import SimpleNamespace

    import pandas as pd

    row = dict(avg=7.2, currency="USD", methodology="normalized", numberOfAnalysts=9)
    source = dict(
        period="+1y",
        endDate="2027-09-30",
        earningsEstimate=dict(avg=dict(raw=7.2), earningsCurrency="USD"),
    )
    trend = [source]
    ticker = SimpleNamespace(
        earnings_estimate=pd.DataFrame([row], index=["+1y"]),
        _analysis=SimpleNamespace(_earnings_trend={None: dict(trend=trend)}),
    )

    def period() -> Row:
        return dict(sync_configs._extract_yfinance_consensus(ticker, "USD")["fy1"])

    assert period()["fiscalEnd"] == "2027-09-30"
    assert period()["vendorMethodology"] == "normalized"
    assert "basis" not in period()
    ticker.earnings_estimate["methodology"] = "unexpected"
    assert period()["vendorMethodology"] == "unverified"
    assert period()["epsAvg"] == 7.2
    del ticker.earnings_estimate["methodology"]
    assert period()["vendorMethodology"] == "unverified"
    ticker.earnings_estimate["methodology"] = "normalized"
    trend.append(source)
    assert "fiscalEnd" not in period()
    trend.pop()
    bad: Row
    for bad in (
        dict(period="0y"),
        dict(endDate="2027-09-30garbage"),
        dict(earningsEstimate={}),
        dict(earningsEstimate=dict(avg=dict(raw=8), earningsCurrency="USD")),
        dict(earningsEstimate=dict(avg=dict(raw=7.2), earningsCurrency="CAD")),
    ):
        trend[0] = {**source, **bad}
        assert "fiscalEnd" not in period()
    ticker._analysis = None
    assert "fiscalEnd" not in period()
    ticker.earnings_estimate["endDate"] = "2027-10-31"
    assert period()["fiscalEnd"] == "2027-10-31"


def test_fund_review_uses_paired_sponsor_inputs(tmp_path: Path) -> None:
    cfg = sample()
    cfg["symbol"] = "VT"
    cfg["refresh"]["matchedGrowth"] = 0.8
    refresh.prepare(cfg, tmp_path, DAY)
    refresh.estimate(cfg, {})
    assert any("sponsor" in issue for issue in cfg["refresh"]["issues"])
    assert not any("consensus fiscal" in issue for issue in cfg["refresh"]["issues"])
    auto: Row = {"alerts": {}}
    auto_references.update_growth(cfg, {}, tmp_path / "e", DAY, auto)
    assert "sponsor" in auto["alerts"]["basis"]
    assert "consensus" not in auto
    prefs = cfg["model"]["preferences"]
    pair = prefs["fundSnapshot"] = dict(
        asOf="2026-12-01",
        priceDate="2026-12-01",
        reviewed=str(DAY),
        price=100,
        portfolioPe=20,
        source="sponsor",
        priceSource="close",
        currency="USD",
    )
    for key, bad in (
        ("priceDate", "2026-12-02"),
        ("price", 101),
        ("portfolioPe", 0),
        ("source", ""),
        ("currency", "CAD"),
        ("reviewed", "2027-01-01"),
    ):
        prefs["fundSnapshot"] = {**pair, key: bad}
        assert not refresh._fund_basis(prefs, DAY)
    prefs["fundSnapshot"] = pair
    assert not refresh._fund_basis(prefs, DAY + timedelta(days=96))
    refresh._review_basis(cfg, DAY)
    auto = {"alerts": {}}
    auto_references.update_growth(cfg, {}, tmp_path / "e", DAY, auto)
    assert not auto["alerts"]
    cfg["derived"] = dict(rateSensitivity=dict(asOf=str(DAY), auto=auto))
    assert risk_alerts.reference_status(cfg, str(DAY), "basis") == "paired sponsor inputs"
    assert risk_alerts.reference_status(cfg, str(DAY), "growth") == "unavailable"


@pytest.mark.parametrize(
    ("last_close", "samples", "eligible"),
    [("2026-12-23", 60, True), ("2026-12-23", 59, False), ("2026-12-18", 60, False)],
)
def test_missing_last_adjusted_close_keeps_original_volatility_clock(
    monkeypatch: pytest.MonkeyPatch, last_close: str, samples: int, eligible: bool
) -> None:
    from types import SimpleNamespace

    import pandas as pd

    from scripts.utils.market_sessions import sessions

    days = sessions(date(2026, 8, 1), date.fromisoformat(last_close))[-(samples + 1) :]
    prices = pd.Series([100.0 + i % 3 for i in range(len(days))], index=days)
    frame = prices.to_frame("Close")
    frame.loc[pd.Timestamp("2026-12-24"), "Close"] = float("nan")
    ticker = SimpleNamespace(info={"regularMarketPrice": 200}, history=lambda **_: frame)
    monkeypatch.setattr(sync_configs, "yf", SimpleNamespace(Ticker=lambda _: ticker))
    fresh = sync_configs.fetch_market_metadata("XYZ")
    assert fresh["volatilityThrough"] == last_close
    assert fresh["volatilitySamples"] == samples
    expected = prices.pct_change(fill_method=None).std() * (252**0.5)
    assert fresh["volatility"] == pytest.approx(expected)
    cfg = sample()
    cfg["risk"]["volatility"] = fresh["volatility"]
    clocks.record(cfg, {**feed(), **fresh}, set(), NOW)
    assert clocks.permitted(cfg, "sizing", NOW) is eligible
    if eligible:
        assert cfg["refresh"]["lastSuccess"]["volatility"] == last_close
    else:
        assert cfg["risk"]["volatility"] is None


@pytest.mark.parametrize(("payment", "expected"), [(0.25, None), (0.0, 0.0)])
def test_blank_close_does_not_discard_dividend_information(
    monkeypatch: pytest.MonkeyPatch, payment: float, expected: float | None
) -> None:
    from types import SimpleNamespace

    import pandas as pd

    from scripts.utils.market_sessions import sessions

    class FixedClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> FixedClock:
            return cls.fromtimestamp(NOW.timestamp(), tz)

    days = sessions(date(2025, 12, 1), date(2026, 12, 24))[-247:]
    frame = pd.DataFrame({"Close": range(100, 346), "Dividends": 0.0}, index=days[:-1])
    frame.loc[days[-1]] = [float("nan"), payment]
    ticker = SimpleNamespace(info={}, history=lambda **_: frame)
    monkeypatch.setattr(sync_configs, "datetime", FixedClock)
    monkeypatch.setattr(sync_configs, "yf", SimpleNamespace(Ticker=lambda _: ticker))
    fresh = sync_configs.fetch_market_metadata("XYZ")
    assert fresh["volatilitySamples"] == 245
    assert fresh.get("dividendYield") == expected
