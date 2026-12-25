"""Synthetic operating-company contract, with no production ticker dependencies."""

import json
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import underwriting as u
from scripts.analysis import underwriting_review as r
from scripts.analysis import underwriting_validation as v
from scripts.analysis import valuation_anchors as a
from scripts.analysis import verify_thesis as gate
from tests.python.test_valuation_anchors import inputs, rows


def plan():
    day = "2025-03-01"
    drivers = dict(
        box=dict(scope="US boxes USD", launch=2025), service=dict(scope="maintenance", launch=2025)
    )
    cases = {}
    for case, units, p in zip(u.CASES, [3, 5, 7], [0.2, 0.6, 0.2], strict=True):
        years = [
            dict(
                year=y,
                segments=dict(
                    box=dict(tam=200, addressable=0.5, share=0.5, grossMargin=0.5),
                    service=dict(units=units, price=10, grossMargin=0.5),
                ),
                cashOpex=16,
                da=2,
                sbc=2,
                tax=1 / 3,
                deltaWC=12,
                capex=2,
                shareChange=0,
                executionPrice=0,
                coupon=0,
                **{"yield": 0},
            )
            for y in range(2025, 2032)
        ]
        cases[case] = dict(
            prob=p,
            years=years,
            stages=[dict(years=3, growth=0, roic=0.2)],
            terminal=dict(growth=0, roic=0.2),
        )
    rates = dict(
        peers=[dict(symbol=x, through=day, beta=0.8, marketCap=100, ev=80) for x in ("X", "Y")],
        pairs=[dict(year=y, rf=0.04, erp=0.06) for y in (2021, 2022)],
        rf=0.04,
        erp=0.06,
        equityBeta=0.8,
        marketCap=50,
        cashFraction=0.2,
        through="2024-12-31",
        betaYears=5,
        rateYears=4,
    )
    evidence = {
        k: dict(
            date=day,
            source="https://example.org/report",
            locator=k,
            reason="the annual filing supports this test input",
            countercase="loss of volume",
            falsifier="share below floor",
            strength="direct",
        )
        for k in (
            *drivers,
            "probabilities",
            "rates",
            "duration",
            "terminal",
            "accounting",
            "competition",
            "guidance",
        )
    }
    return dict(
        version=1,
        holdout="2024-01-01",
        author="author",
        symbol="ABC",
        profile="hardware",
        asOf=day,
        baseYear=2024,
        cash=10,
        debt=0,
        shares=10,
        drivers=drivers,
        rates=rates,
        cases=cases,
        evidence=evidence,
    )


def controls():
    history = []
    for y in (2023, 2024):
        for month in (3, 6, 9, 12):
            d = f"{y}-{month:02}-28"
            p = plan()
            p.update(asOf=d, baseYear=y - 1, holdout="2022-01-01")
            for case in p["cases"].values():
                for line in case["years"]:
                    line["year"] -= 2025 - y
            for driver in p["drivers"].values():
                driver["launch"] = y
            for item in p["evidence"].values():
                item["date"] = d
            p["rates"]["through"] = f"{y-1}-12-31"
            for peer in p["rates"]["peers"]:
                peer["through"] = d
            p["rates"]["pairs"] = [dict(year=n, rf=0.04, erp=0.06) for n in (2019, 2020)]
            history.append(
                dict(
                    plan=p,
                    close=d,
                    filed=d,
                    guideDate=d,
                    ratesDate=d,
                    betaThrough=d,
                    source="https://example.org/vintage",
                    price=15,
                    eps=1,
                    peerPe=14,
                    priorValue=16,
                    growth=0.1,
                    regime="slow",
                )
            )
    return dict(
        history=history,
        holdout="2024-01-01",
        shared=[
            dict(
                year=y,
                symbol="XYZ",
                date="2025-01-01",
                scope="US boxes USD",
                tam=200,
                effectiveShare=0.7,
            )
            for y in range(2025, 2032)
        ],
    )


def test_cash_bridge():
    p = plan()
    cfg = inputs()[1]
    cfg["market"]["volatility"] = 0.3
    cfg["position"] = {"constraints": {"maxWeight": 0.01}}
    before = deepcopy(cfg)
    data = u.evaluate(p, cfg, 10)
    assert cfg == before
    assert data["curve"] == pytest.approx([0.1] * 10)
    row = data["annual"]["base"][0]
    assert (row["fcf"], row["netCash"], row["eps"], row["flow"]) == pytest.approx((10, 18, 2, 0.8))
    for t, h in data["horizons"].items():
        n = int(t)
        b = h["cases"]["base"]
        assert b["cash"] == pytest.approx(1 + 0.8 * n)
        assert b["equity"] == pytest.approx(b["cash"] + 8 + (20 - 8) / 1.1 ** (7 - n))
        assert h["summary"]["recommendedWeight"] <= 0.01
    fair = v.present(p)
    assert v.reverse(p, fair) == pytest.approx(0.1)
    assert v.reverse(p, 1e10) is None
    updated = deepcopy(p)
    updated["cases"]["base"]["years"][4].update(shareChange=-1, executionPrice=10)
    assert v.present(updated) == pytest.approx(fair)
    updated["cases"]["base"]["terminal"]["growth"] = 0.02
    deltas = v.attribute(p, updated, cfg, 10)
    for t, val in v.values(updated, cfg, 10).items():
        assert sum(d[t] for d in deltas.values()) == pytest.approx(val - v.values(p, cfg, 10)[t])


def test_inputs():
    p = plan()
    for bad in (
        dict(profile="bank"),
        dict(cases={}),
        dict(drivers={"a": {"scope": "x"}, "b": {"scope": "x"}}),
    ):
        with pytest.raises(ValueError):
            u.paths(p | bad)
    with pytest.raises(ValueError):
        u.validate(p | dict(price=4))
    for field, value in [("tam", float("nan")), ("share", 1.01), ("units", 1)]:
        with pytest.raises(ValueError):
            u.segment_sales(dict(tam=1, share=0.1, addressable=1) | {field: value})
    p["cases"]["base"]["terminal"]["growth"] = 0.1
    with pytest.raises(ValueError, match="terminal"):
        v.present(p)
    p["drivers"]["box"]["launch"] = 2027
    with pytest.raises(ValueError, match="launch"):
        u.paths(p)


def test_vintage():
    c = controls()
    h = c["history"]
    b = v.backtest(h, "2025-03-01", c["holdout"])
    assert b["holdout"]["curve"]["n"] == 4
    assert v.backtest(h, "2025-03-01", "20240101") == b
    assert b["overall"]["median"]["mape"] == 0
    assert b["regimes"]["slow"]["conditioned"]["peMae"] == 0
    with pytest.raises(ValueError, match="duplicate"):
        v.backtest(h + h, "2025-03-01", c["holdout"])
    with pytest.raises(ValueError, match="lookahead"):
        v.historical_price(h[0] | dict(filed="2025-01-01"))
    c["shared"][0]["effectiveShare"] = 0.76
    assert len(r.conflicts(plan(), c["shared"])) == 1


def test_review(tmp_path, monkeypatch, capsys):
    settings, cfg, proposal = inputs()
    cfg["market"]["volatility"] = 0.3
    cfg["scenarios"][0]["prob"] = 0.6
    proposal["underwriting"] = plan()
    day = date(2025, 3, 1)
    ref = a.prepare(cfg, settings, rows(), day)
    original = a.audit(ref, cfg, deepcopy(proposal))
    event = dict(
        horizon=3,
        distributedPS=0,
        symbol="ABC",
        end="2027-12-31",
        filed="2028-01-01",
        eps=2,
        price=20,
    )
    assert len(v.outcomes(original["underwriting"], [event, event], date(2028, 2, 1))) == 1
    proposal["underwriting"]["rates"]["betaYears"] = 3
    current = a.audit(ref, cfg, proposal)
    current["requiresEvidence"]["revision"] = "change since blind registration"
    evidence = dict.fromkeys(current["requiresEvidence"], plan()["evidence"]["rates"])
    c = controls()
    data = dict(
        reference=ref,
        forecast=original,
        review=dict(original=original["values"], reviewed=current, evidence=evidence),
        validation=c,
        ABC=cfg,
    )
    for k, value in data.items():
        (tmp_path / f"{k}.json").write_text(json.dumps(value))
    monkeypatch.setattr(gate, "verify_universe", lambda **kwargs: dict(passed=True))
    args = gate.argparse.Namespace(
        ticker="ABC",
        all=False,
        json=True,
        data_dir=tmp_path,
        root_data_dir=tmp_path,
        repo_root=tmp_path,
        base_ref="HEAD",
        no_git_diff=True,
        drift_threshold=1,
        sec_confirm_threshold=1,
        bias_warn_threshold=1,
        allow_risk_policy_edit=False,
        allow_cap_edit=False,
        underwriting_run=tmp_path,
    )
    assert gate._handle_check(args) == 1
    check = json.loads(capsys.readouterr().out)["underwriting"]
    assert len(check["holds"]) == 6 and "shadowHorizons" not in check
    fair = current["underwriting"]["valuation"]["horizons"]["7"]["summary"]["bands"]["fair"]
    c["reviews"] = {
        k: dict(name=k, digest=check["digest"], reason="verified", verdict="PASS", fair7=fair)
        for k in r.ROLES
    }
    (tmp_path / "validation.json").write_text(json.dumps(c))
    assert r.verify(tmp_path, cfg)["shadowHorizons"]
    c["reviews"]["replication"]["fair7"] = 0
    assert r.approvals(c["reviews"], {"bull"}, check["digest"], fair) == [
        "review required: bull",
        "independent value mismatch",
    ]
    forged = deepcopy(original)
    forged["underwriting"]["valuation"]["horizons"]["7"]["cases"]["base"]["equity"] = 0
    (tmp_path / "forecast.json").write_text(json.dumps(forged))
    with pytest.raises(ValueError, match="inconsistent original"):
        r.verify(tmp_path, cfg)
    (tmp_path / "forecast.json").write_text(json.dumps(original))
    cfg["risk"] = {"changed": True}
    (tmp_path / "ABC.json").write_text(json.dumps(cfg))
    assert gate._handle_check(args) == 2
    assert "stale" in capsys.readouterr().err


def test_dividend_cash_conservation():
    p = plan()
    cfg = inputs()[1]
    prior = u.evaluate(p, cfg, 10)["horizons"]
    cfg["market"]["dividendYield"] = 1
    with pytest.raises(ValueError, match="dividends"):
        u.evaluate(p, cfg, 10)
    for c in p["cases"].values():
        for year in c["years"]:
            year["dividends"] = 1
    for t, h in u.evaluate(p, cfg, 10)["horizons"].items():
        b = h["cases"]["base"]
        assert b["distributed"] == pytest.approx(int(t) / 10)
        assert b["equity"] + b["distributed"] == pytest.approx(prior[t]["cases"]["base"]["equity"])
        assert h["summary"]["expectedCagr"] == pytest.approx(prior[t]["summary"]["expectedCagr"])


def test_reverse_net_debt():
    p = plan()
    p["debt"] = 30
    with pytest.raises(ValueError, match="net cash"):
        u.validate(p)
    p["rates"].update(cashFraction=-0.4, equityBeta=1.4)
    u.validate(p)
    assert v.present(p, 0.75) < 0
    assert v.reverse(p, v.present(p)) == pytest.approx(0.1)


def test_research_holds():
    settings, cfg, proposal = inputs()
    p = plan()
    p["evidence"]["terminal"]["strength"] = "weak"
    proposal["underwriting"] = p
    ref = a.prepare(cfg, settings, rows(), date(2025, 3, 1))
    record = r.register(ref, cfg, proposal)
    record["valuation"]["horizons"]["3"]["cases"]["bear"]["equity"] = 999
    record["price"] = 1e10
    c = controls()
    c["history"] = []
    holds = r.diagnostics(record, record, cfg, c)["holds"]
    assert set(holds) == {
        "weak evidence: terminal",
        "inverted equity at 3",
        "missing risk inputs",
        "reverse outside bracket",
        "limited quarterly holdout",
    }
    c = controls()
    for row in c["history"]:
        row["price"] = v.present(row["plan"], 0.1)
        row["plan"]["rates"]["rf"] += 0.01
    assert "curve trails flat control" in r.diagnostics(record, record, cfg, c)["holds"]
    c["holdout"] = "2023-06-01"
    with pytest.raises(ValueError, match="changed holdout"):
        r.diagnostics(record, record, cfg, c)


def test_blind_market_observation():
    p = plan()
    p["rates"]["through"] = p["asOf"]
    with pytest.raises(ValueError, match="lagged"):
        u.validate(p)


def test_parent_income_cash_and_non_sbc_trades():
    p = plan()
    cfg = inputs()[1]
    before = deepcopy(p)
    p["cashBasis"] = "parent"
    for case in p["cases"].values():
        for y in case["years"]:
            y.update(minorityFraction=0.25, minorityInvestmentFraction=0.5)
    y = p["cases"]["base"]["years"][0]
    y.update(shareChange=-1, executionPrice=5, **{"yield": 0.15})
    data = u.paths(p)["base"]
    row = data[0]
    assert row["operatingIncome"] == 30
    assert row["minorityIncome"] == 5
    assert row["netIncome"] == 16
    assert row["eps"] == pytest.approx(16 / 9)
    assert (row["ocf"], row["capex"], row["fcf"]) == (13, 1, 12)
    assert (row["netCash"], row["flow"], row["nopatPS"]) == pytest.approx((15, 1, 15 / 9))
    assert data[-1]["flow"] == pytest.approx(15 / 9)
    assert v.attribute(before, p, cfg, 10)["operations"]["5"] != 0
    assert v.attribute(p, before, cfg, 10)["operations"]["5"] != 0
    del y["minorityInvestmentFraction"]
    assert u.paths(p)["base"][0]["capex"] == 1.5
    with pytest.raises(ValueError, match="invalid"):
        y["minorityFraction"] = 1.1
        u.paths(p)
    del y["minorityFraction"]
    with pytest.raises(ValueError, match="incomplete"):
        u.paths(p)
    del p["cashBasis"]
    with pytest.raises(ValueError, match="opening"):
        u.paths(p)
    before["cases"]["bear"]["years"][0]["sbcShareChange"] = 1
    with pytest.raises(ValueError, match="SBC"):
        u.paths(before)


def test_missing_disclosure_and_quarterly_regimes():
    p = plan()
    p["evidence"]["box"]["strength"] = "undisclosed"
    u.validate(p)
    cfg = inputs()[1]
    c = controls()
    c["history"][1]["regime"] = "boom"
    item = dict(plan=p, price=10, valuation=u.evaluate(p, cfg, 10))
    d = r.diagnostics(item, item, cfg, c)
    assert "missing disclosure: box" in d["holds"]
    h = d["history"]
    assert h["missingHoldoutRegimes"] == ["boom"]
    assert h["development"]["curve"]["n"] == 3
    assert h["holdoutByRegime"]["slow"]["curve"]["n"] == 4
    assert h["developmentByRegime"]["slow"]["curve"]["n"] == 2


def test_parent_forecast_does_not_score_or_blend_consolidated_cash():
    from scripts.analysis.valuation_scorecard import registration_blends, settle

    forecast = dict(
        symbol="ABC",
        ends=["2025-12-31"],
        observed="2025-01-01",
        underwriting={"plan": {"cashBasis": "parent"}},
        paths=dict(agent=[dict(revenue=100, fcf=5)], history=[dict(revenue=90, fcf=10)]),
        calibration={f"{metric}.1.history": {"agentWeight": 0.5} for metric in ("revenue", "fcf")},
    )
    statement = dict(
        end="2025-12-31", filed="2026-02-01", revenue=110, cashMargin=0.1, accession="a"
    )
    assert registration_blends(forecast)["blend_history"] == [{"revenue": 95}]
    assert [s["metric"] for s in settle(forecast, statement, date(2026, 3, 1))] == ["revenue"]
    del forecast["underwriting"]
    assert registration_blends(forecast)["blend_history"] == [{"revenue": 95, "fcf": 7.5}]
    assert len(settle(forecast, statement, date(2026, 3, 1))) == 2
