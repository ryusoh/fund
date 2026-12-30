"""Synthetic operating-company contract, with no production ticker dependencies."""

import json
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import blind_exit as panel
from scripts.analysis import exit_review
from scripts.analysis import underwriting as u
from scripts.analysis import underwriting_review as r
from scripts.analysis import underwriting_validation as v
from scripts.analysis import valuation_anchors as a
from scripts.analysis import verify_thesis as gate
from tests.python.test_valuation_anchors import inputs, outlook, rows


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


def discoveries():
    return {
        "probabilities": dict(
            symbol="ABC",
            author="odds analyst",
            date="2025-02-01",
            source="https://example.org/10k",
            locator="segment notes",
            weights=dict(bull=0.25, base=0.6, bear=0.15),
            reason="Recurring customers support a wider upper tail",
            falsifier="Customer retention falls below half next year",
        ),
        **{
            side: dict(
                author=side + " analyst",
                driver="service",
                hypothesis=f"Service renewal volume drives the {side} case",
                falsifier="Reject if service renewals stay at five units",
            )
            for side in ("alpha", "downside")
        },
    }


def decision(driver, action="retain"):
    return dict(
        plan()["evidence"][driver],
        driver=driver,
        decision=action,
        **(
            dict(symbol="ABC", independentWeights=discoveries()["probabilities"]["weights"])
            if driver == "probabilities"
            else {}
        ),
        falsifier="Revisit if the next filing contradicts these inputs",
    )


def competing_plan(p, *, prefer_rate_b=False):
    rates = deepcopy(p["rates"])
    rates["betaYears"] = 3
    for pair in rates["pairs"]:
        pair["erp"] = 0.045
    cases = {
        k: dict(stages=c["stages"], terminal=dict(growth=0.02, roic=0.15))
        for k, c in p["cases"].items()
    }
    note = dict(
        p["evidence"]["rates"],
        basis="proxy",
        falsifier="Reject if the next filing contradicts the interval",
    )
    target = 0.085 if prefer_rate_b else 0.10
    p["exitReview"] = dict(
        rates=rates,
        cases=cases,
        tests=[
            dict(note, metric="matureRate", low=target - 0.002, high=target + 0.002),
            dict(note, metric="base.roic", low=0.19, high=0.21),
        ],
    )
    return p


def panel_plan(p, *, prefer_rate_b=False):
    competing_plan(p, prefer_rate_b=prefer_rate_b)
    trial = p["exitReview"]
    tests = trial["tests"]
    for row in tests:
        del row["strength"], row["countercase"]
    tests.extend(
        [
            dict(tests[1], metric="base.years", low=0, high=10),
            dict(tests[1], metric="base.growth", low=0, high=0.08),
        ]
    )
    note = {k: tests[0][k] for k in ("source", "date", "locator", "reason", "falsifier")}
    estimates = [
        dict(rates=p["rates"], cases=exit_review.terminal(p), rateNote=note, terminalNote=note),
        dict(rates=trial["rates"], cases=trial["cases"], rateNote=note, terminalNote=note),
    ]
    locked = {k: p[k] for k in ("symbol", "asOf", "baseYear")}
    locked.update(tests=tests, agents=["first", "second", "judge"], sources={"document": "a" * 64})
    record = dict(lock=locked, estimates=estimates, order=dict(rates="BA", terminal="AB"))
    answer = dict(reason=note["reason"], falsifier=note["falsifier"], independent=True)
    vote = dict(
        packet=panel.packet(record)["packet"],
        rates=dict(answer, pick="X" if prefer_rate_b else "Y"),
        terminal=dict(answer, pick="X"),
    )
    panel.attach(p, panel.build(record, vote))
    return p


def test_review(tmp_path, monkeypatch, capsys):
    settings, cfg, proposal = inputs()
    cfg["market"]["volatility"] = 0.3
    cfg["scenarios"][0]["prob"] = 1
    proposal["underwriting"] = panel_plan(
        dict(plan(), investigations=discoveries()), prefer_rate_b=True
    )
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
    proposal["underwriting"]["rates"] = proposal["underwriting"]["exitReview"]["rates"]
    current = a.audit(ref, cfg, proposal)
    current["requiresEvidence"]["revision"] = "change since blind registration"
    evidence = dict.fromkeys(current["requiresEvidence"], plan()["evidence"]["rates"])
    for key in ("epsBenchmark.1", "epsBenchmark.2"):
        evidence[key] = dict(evidence[key], unavailable=current["requiresEvidence"][key])
    c = controls()
    pre_edit = deepcopy(cfg)
    pre_edit["scenarios"][0]["valuation"]["exitPe"] = 15
    baseline = dict(commit="a" * 40, initial=False, prior=gate.live_value(pre_edit))
    requests = {"REV_HORIZON_INVERSION": "recheck annual service volumes"}
    peer = dict(
        source="https://example.org/10k",
        available="2025-02-10",
        organicInvestment=4,
        acquisitionCost=6,
        incrementalNOPAT=2,
        roic=0.2,
    )
    c.update(
        terminalPeers=[dict(peer, symbol=k) for k in ("X", "Y")],
        requests=requests,
        baseline=baseline,
        decisions={
            "REV_HORIZON_INVERSION": decision("service"),
            "driver:service": decision("service"),
            "driver:probabilities": decision("probabilities"),
            "driver:terminal": decision("terminal"),
            "driver:rates": decision("rates", "revise"),
        },
    )
    data = dict(
        reference=ref,
        forecast=original,
        review=dict(original=original["values"], reviewed=current, evidence=evidence),
        validation=c,
        ABC=cfg,
    )
    for k, value in data.items():
        (tmp_path / f"{k}.json").write_text(json.dumps(value))
    monkeypatch.setattr(
        gate,
        "verify_universe",
        lambda **kwargs: dict(
            passed=True,
            mode="git-diff" if kwargs["use_git_diff"] else "static",
            tickers=[dict(researchRequests=requests, researchBaseline=baseline)],
        ),
    )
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
    assert gate._handle_check(args) == 2
    assert "requires a git baseline" in capsys.readouterr().err
    args.no_git_diff = False
    args.underwriting_run = None
    assert gate._handle_check(args) == 1
    assert json.loads(capsys.readouterr().out)["researchStatus"] == "HOLD"
    args.underwriting_run = tmp_path
    assert gate._handle_check(args) == 2
    assert "unresolved anchors" in capsys.readouterr().err
    evidence["outlook"] = outlook()
    evidence["parameters.base"] = dict(
        plan()["evidence"]["service"], residual=a.parameter_bridge(current)["base"]["residual"]
    )
    (tmp_path / "review.json").write_text(json.dumps(data["review"]))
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
    missing_history = r.verify(tmp_path, cfg, exit_pe_audit={"holds": []})
    assert "refresh validation.exitPeAudit from the targeted verifier" in missing_history["holds"]
    assert "shadowHorizons" not in missing_history
    assert gate._handle_check(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["researchStatus"] == "REVIEWED"
    assert result["economicReview"] == "COMPLETE" and result["sizingStatus"] == "REVIEWED"
    partial = {"coverageLimits": ["short annual history"], "holds": ["short annual history"]}
    limited = deepcopy(c)
    limited["requests"]["exitPeAudit"] = "Compare all three exits"
    limited["exitPeAudit"] = partial
    limited["decisions"]["exitPeAudit"] = decision("terminal")
    (tmp_path / "validation.json").write_text(json.dumps(limited))
    unapproved = r.verify(tmp_path, cfg, exit_pe_audit=partial)
    assert not unapproved["economicReviewComplete"]
    for vote in limited["reviews"].values():
        vote["digest"] = unapproved["digest"]
    (tmp_path / "validation.json").write_text(json.dumps(limited))
    reviewed = r.verify(tmp_path, cfg, exit_pe_audit=partial)
    assert reviewed["economicReviewComplete"] and "shadowHorizons" not in reviewed
    assert reviewed["holds"] == reviewed["sizingRestrictions"] == partial["holds"]
    (tmp_path / "validation.json").write_text(json.dumps(c))
    bridge = result["underwriting"]["valueBridge"]
    assert bridge["prior"]["fair"] == pytest.approx(30 / 1.065**5)
    assert bridge["live"]["fair"] == pytest.approx(40 / 1.065**5)
    for stage in ("independent", "reviewed"):
        assert sum(r["contribution"] for r in bridge[stage + "Cases"].values()) == pytest.approx(
            bridge[stage]
        )
    assert (
        "refresh pinned research baseline"
        in r.verify(tmp_path, cfg, baseline=dict(baseline, commit="b" * 40))["holds"]
    )
    assert bridge["independentMinusPrior"] + bridge["revisions"] + bridge[
        "liveMinusReviewed"
    ] == pytest.approx(10 / 1.065**5)
    assert "refresh research requests" in str(r.verify(tmp_path, cfg, requests={})["holds"])
    assert not r.verify(tmp_path, cfg, requests={"new": "claim"}).get("shadowHorizons")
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
    diagnostic = r.diagnostics(record, record, cfg, c)
    assert diagnostic["sizingRestrictions"] == ["limited quarterly holdout"]
    assert set(diagnostic["holds"]) == {
        "weak evidence: terminal",
        "inverted equity at 3",
        "missing risk inputs",
        "reverse outside bracket",
    }
    assert "limited quarterly holdout" in diagnostic["caveats"]
    c = controls()
    for row in c["history"]:
        row["price"] = v.present(row["plan"], 0.1)
        row["plan"]["rates"]["rf"] += 0.01
    assert "curve trails flat control" in r.diagnostics(record, record, cfg, c)["holds"]
    c["history"].pop()
    short = r.diagnostics(record, record, cfg, c)
    assert short["sizingRestrictions"] == ["limited quarterly holdout"]
    assert "curve trails flat control" in short["holds"]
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
    assert "missing disclosure: box" in d["caveats"]
    assert "missing disclosure: box" not in d["holds"]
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


def dated_plan(p=None):
    if p is None:
        p = plan()
        p["asOf"] = "2025-12-25"
    first = p["baseYear"] + 1
    access = dict(operating=2, restricted=1, delay=2, required=0.1, recovery=0.8, **{"yield": 0})
    p.update(
        version=2,
        stubThrough=p["asOf"],
        currentNetCash=10,
        access=access,
        elapsedFlow=7,
        paidDividends=0,
        fiscalEnds=[f"{i}-12-31" for i in range(first, first + 8)],
    )
    frac = u.excess_cash_fraction(p)
    p["rates"]["cashFraction"] = frac
    p["rates"]["equityBeta"] = 1.0 - frac
    for case in p["cases"].values():
        case["years"].append(dict(case["years"][-1], year=first + 7))
        for y in case["years"]:
            y["access"] = access
    return p


def test_stub_access_and_controls():
    p = dated_plan()
    u.validate(p)
    # Gross net cash fraction cannot be paired with an access haircut (prevents double-penalizing cash)
    gross = deepcopy(p)
    gross["rates"]["cashFraction"] = p["currentNetCash"] / p["rates"]["marketCap"]
    with pytest.raises(ValueError, match="inconsistent net cash fraction"):
        u.validate(gross)
    assert u.accessible(10, p["access"]) == pytest.approx(7 * 0.8 / 1.21)
    assert u.accessible(-1, p["access"]) == -4
    cfg = inputs()[1]
    data = u.evaluate(p, cfg, 10)
    h = data["horizons"]["7"]
    assert h["exitDate"] == "2032-12-31"
    assert h["elapsedYears"] == pytest.approx(7.02, abs=0.01)
    assert h["cases"]["base"]["cash"] == pytest.approx((10 + 8 * 8 - 7 - 3) * 0.8 / 1.21 / 10)
    assert v.reverse(p, v.present(p)) == pytest.approx(0.10)
    assert v.present(p | dict(elapsedFlow=0)) - v.present(p) == pytest.approx(
        0.7 / 1.1 ** (6 / 365.2425)
    )
    record = dict(plan=p, valuation=data, observed=p["asOf"], price=10, symbol="ABC")
    event = dict(
        horizon=7,
        symbol="ABC",
        end="2032-12-31",
        filed="2033-01-10",
        distributedPS=0,
        price=20,
        eps=2,
    )
    assert len(v.outcomes(record, [event], date(2033, 2, 1))) == 1
    c = dict(shared=[], history=[], holdout=p["holdout"])
    p["evidence"]["box"].update(strength="weak", undisclosed=True)
    check = r.diagnostics(record, record, cfg, c)
    assert "structural: box" in check["caveats"]
    assert "structural: box" not in check["holds"]
    assert "missing: acquisition-adjusted peer returns" in check["holds"]
    p["evidence"]["service"].update(strength="weak", undisclosed=False)
    assert "missing: service" in r.diagnostics(record, record, cfg, c)["holds"]
    p["evidence"]["service"].update(strength="direct")
    peer = dict(
        symbol="X",
        source="https://example.org/10k",
        available="2024-12-31",
        organicInvestment=4,
        acquisitionCost=6,
        incrementalNOPAT=2,
        roic=0.2,
    )
    c["terminalPeers"] = [peer, peer | dict(symbol="Y")]
    vintage = dict(
        plan=p,
        close=p["asOf"],
        peerAvailable=p["asOf"],
        epsAvailable=p["asOf"],
        priorAvailable=p["asOf"],
    )
    c["history"] = [vintage]
    # Bull and Bear may diverge from the narrow peer ROIC box while Base stays anchored
    p["cases"]["bull"]["terminal"]["roic"] = 0.35
    p["cases"]["bear"]["terminal"]["roic"] = 0.12
    assert not r.controls_v2(p, c)
    peer.update(roic=0.3)
    assert "model: peer return mismatch" in r.controls_v2(p, c)
    c["terminalPeers"][1]["roic"] = 0.3
    assert "model: terminal ROIC outside peer range" in r.controls_v2(p, c)
    vintage.update(epsAvailable="2026-01-01")
    with pytest.raises(ValueError, match="future quarterly"):
        r.controls_v2(p, c)
    with pytest.raises(ValueError, match="missing exit"):
        u.sale_period(p | dict(fiscalEnds=p["fiscalEnds"][:-1]), 7)
    with pytest.raises(ValueError, match="invalid stub"):
        u.sale_period(p | dict(asOf="2026-01-01"), 7)


def test_dated_registration():
    settings, cfg, proposal = inputs()
    settings.update(
        version=2,
        industry=dict(source="peer", growth=0.1, dilution=-0.05, margin=0.2, cashMargin=0.1),
    )
    day = date(2025, 3, 1)
    p = dated_plan()
    p.update(asOf=day.isoformat(), stubThrough=day.isoformat())
    proposal["underwriting"] = p
    ref = a.prepare(cfg, settings, rows()[-2:], day)
    assert ref["paths"]["history"][0]["shares"] == 10
    a.audit(ref, cfg, proposal)
    ref["settings"]["version"] = 1
    with pytest.raises(ValueError, match="prepare with matching version"):
        a.audit(ref, cfg, proposal)


def test_dated_boundaries():
    p = dated_plan()
    p["paidDividends"] = 10
    case = p["cases"]["base"]
    case["years"][0].update(dividends=10, shareChange=2, executionPrice=1)
    first = u.operations(p, case)[0]
    assert first["dividendsPS"] == 0
    assert first["netCash"] == pytest.approx(11)
    case["years"][0]["yield"] = 0.15
    assert u.operations(p, case)[0]["netCash"] == pytest.approx(11 + 6 / 365.2425)
    with pytest.raises(ValueError, match="missing exit"):
        u.sale_period(p | dict(asOf="2025-07-05", fiscalEnds=p["fiscalEnds"][:-1]), 7)
    for names in (["A", " a "], ["abc "], [" "]):
        with pytest.raises(ValueError, match="peer identities"):
            r.controls_v2(p, dict(terminalPeers=[dict(symbol=s) for s in names]))
    settings, cfg, proposal = inputs()
    sparse = rows()[-3:]
    sparse[1]["shares"] = 9
    ref = a.prepare(cfg, settings | dict(version=2), sparse, date(2025, 3, 1))
    assert ref["paths"]["history"][0]["shares"] == 9
    with pytest.raises(ValueError, match="matching version"):
        a.audit(ref, cfg, proposal | dict(underwriting=plan()))


@pytest.mark.parametrize("trade", [-2, 2])
def test_dated_opening_share_equivalence(trade):
    p = dated_plan()
    settled = deepcopy(p)
    settled["shares"] += trade
    for case in p["cases"].values():
        case["years"][0].update(shareChange=trade, executionPrice=1)
    assert v.present(p) == pytest.approx(v.present(settled))
    assert v.reverse(p, v.present(settled)) == pytest.approx(0.1)
    p["cases"]["bear"]["years"][0].update(shareChange=0)
    with pytest.raises(ValueError, match="inconsistent as-of shares"):
        v.present(p)


@pytest.mark.parametrize(("growth", "dilution"), [(0.2, 0), (0, 0.2)])
def test_shadow_eps_at_dated_exit(growth, dilution):
    settings, cfg, proposal = inputs()
    day = date(2025, 7, 1)
    p = dated_plan()
    p.update(asOf=day.isoformat(), stubThrough=day.isoformat())
    proposal["underwriting"] = p
    cfg["market"]["marketDataUpdatedAt"] = day.isoformat()
    cfg["scenarios"][0].update(prob=0.6, growth=dict(epsCagr=growth))
    years = (date(2029, 12, 31) - day).days / 365.2425
    eps = 2 * ((1 + dilution) / (1 + growth)) ** years
    cfg["model"]["preferences"].update(dilutionRate=dilution, overrides=dict(eps=eps))
    ref = a.prepare(cfg, settings | dict(version=2), rows(), day)
    result = a.audit(ref, cfg, proposal)
    assert result["underwriting"]["valuation"]["horizons"]["5"]["elapsedYears"] == years
    assert "shadow.base.eps" not in result["requiresEvidence"]
    cfg["model"]["preferences"]["horizon"] = years
    gaps = a.audit(ref, cfg, proposal)["requiresEvidence"]
    assert "shadow.horizon" in gaps and "shadow.base.eps" not in gaps
    cfg["model"]["preferences"]["horizon"] = years - 0.01
    with pytest.raises(ValueError, match="fifth fiscal close"):
        a.audit(ref, cfg, proposal)


@pytest.mark.parametrize("debt", [0, 20])
def test_stub_interest_uses_current_gross_cash(debt):
    p = dated_plan()
    p.update(asOf="2025-07-01", stubThrough="2025-07-01", currentNetCash=100, debt=debt)
    case = p["cases"]["base"]
    case["years"][0].update(coupon=0.05, **{"yield": 0.15})
    row = u.operations(p, case)[0]
    annual = u.operations(p | dict(currentNetCash=10), case)[0]
    assert row["eps"] == annual["eps"]
    interest = ((100 + debt) * 0.15 - debt * 0.05) * 2 / 3
    assert row["netCash"] == pytest.approx(101 + interest * 183 / 365.2425)


def test_loss_year_exit_and_dilutive_rescue():
    settings, cfg, proposal = inputs()
    cfg["scenarios"].append(dict(cfg["scenarios"][0], id="bear", prob=0.2))
    p = plan()
    years = p["cases"]["bear"]["years"]
    years[2]["cashOpex"] = 60
    with pytest.raises(ValueError, match="cash deficit"):
        u.paths(p)
    years[2].update(shareChange=10, executionPrice=8)
    years[4]["cashOpex"] = 40
    proposal["underwriting"] = p
    ref = a.prepare(cfg, settings, rows(), date(2025, 3, 1))
    result = a.audit(ref, cfg, proposal)
    record = result["underwriting"]
    h = record["valuation"]["horizons"]
    bear = h["3"]["cases"]["bear"]
    assert bear["eps"] < 0 and bear["pe"] is None
    assert bear["equity"] == pytest.approx(bear["cash"] + bear["flowPV"] + bear["tailPV"])
    assert record["valuation"]["annual"]["bear"][2]["shares"] == 20
    assert h["7"]["cases"]["bear"]["pe"] > 0
    assert "shadow.bear.exitPe" in result["requiresEvidence"]
    assert (
        "specialist recovery review at 3" in r.diagnostics(record, record, cfg, controls())["holds"]
    )
    years[-1]["cashOpex"] = 100
    with pytest.raises(ValueError, match="terminal|cash deficit"):
        u.evaluate(p, cfg, 10)


def test_total_loss_has_no_log_sizing():
    _, cfg, _ = inputs()
    p = plan()
    q = deepcopy(p)
    q["totalLossProbability"] = 0.1
    with pytest.raises(ValueError, match="driver evidence"):
        u.validate(q)
    q["evidence"]["impairment"] = q["evidence"]["probabilities"]
    u.validate(q)
    data = u.evaluate(q, cfg, 10)
    record = dict(plan=q, price=10, valuation=data)
    assert (
        'zero recovery requires specialist sizing'
        in r.diagnostics(record, record, cfg, controls())["holds"]
    )
    s = data["horizons"]["5"]["summary"]
    old = u.evaluate(p, cfg, 10)["horizons"]["5"]["summary"]
    assert s["expectedMultiple"] == pytest.approx(0.9 * old["expectedMultiple"])
    assert s["geometricCagr"] == -1 and s["fullKelly"] is None
    assert v.present(q) == pytest.approx(0.9 * v.present(p))
    assert v.attribute(p, q, cfg, 10)["probabilities"]["5"] == pytest.approx(
        -0.1 * old["bands"]["fair"]
    )
    with pytest.raises(ValueError):
        u.evaluate(q | dict(totalLossProbability=1.1), cfg, 10)


def test_transition_requires_dated_filing_and_preserves_annual_base():
    settings, cfg, _ = inputs()
    settings["ends"] = [f"{y}-01-31" for y in range(2026, 2031)]
    today = date(2025, 3, 1)
    stub = dict(
        end="2025-01-31", filed="2025-02-28", source="https://example.org/filing", locator="Note 1"
    )
    ref = a.prepare(cfg, settings | dict(transition=stub), rows(), today)
    assert ref["history"]["base"]["end"] == "2024-12-31"
    for bad in (
        None,
        stub | dict(source="https://example.org"),
        stub | dict(filed="2025-03-02"),
        stub | dict(end="2024-12-31"),
    ):
        with pytest.raises(ValueError):
            a.prepare(cfg, settings | dict(transition=bad), rows(), today)


def test_shadow_probabilities_are_unconditional():
    settings, cfg, proposal = inputs()
    cfg["scenarios"][0]["prob"] = 0.6
    p = plan()
    p["totalLossProbability"] = 0.1
    p["evidence"]["impairment"] = p["evidence"]["probabilities"]
    ref = a.prepare(cfg, settings, rows(), date(2025, 3, 1))
    gaps = a.audit(ref, cfg, proposal | dict(underwriting=p))["requiresEvidence"]
    assert "shadow.totalLossProbability" in gaps
    assert gaps["shadow.base.prob"]["agent"] == pytest.approx(0.54)


def test_dated_impairment_uses_fiscal_exit_duration():
    _, cfg, _ = inputs()
    p = dated_plan()
    p.update(asOf="2025-07-01", stubThrough="2025-07-01")
    baseline = u.evaluate(p, cfg, 10)["horizons"]["5"]
    impaired = u.evaluate(p | dict(totalLossProbability=0.1), cfg, 10)["horizons"]["5"]
    years = (date(2029, 12, 31) - date(2025, 7, 1)).days / 365.2425
    summary = impaired["summary"]
    assert impaired["elapsedYears"] == pytest.approx(years)
    assert summary["expectedCagr"] == pytest.approx(summary["expectedMultiple"] ** (1 / years) - 1)
    assert summary["bands"]["fair"] == pytest.approx(0.9 * baseline["summary"]["bands"]["fair"])
    assert summary["fullKelly"] is None


def test_swap_per_share_cash_and_reverse():
    p = plan()
    for case in p["cases"].values():
        case["years"][3]["stockSwap"] = dict(issued=10, cash=10, debt=3, paid=1)
    annual = u.paths(p)["base"]
    before, after = annual[2:4]
    assert before["netCash"] == pytest.approx(34)
    assert after["netCash"] == pytest.approx(48)
    assert after["shares"] == 20
    curve = [0.1] * len(annual)
    terminal = p["cases"]["base"]["terminal"]
    exit3 = u.bridge(annual, curve, terminal, 3)
    assert exit3["equity"] == pytest.approx((34 + 6) / 20 + 4 + 6 / 1.1**4)
    assert u.bridge(annual, curve, terminal, 4)["equity"] == pytest.approx(48 / 20 + 4 + 6 / 1.1**3)
    value = v.present(p)
    assert v.reverse(p, value) == pytest.approx(0.1)
    assert value == pytest.approx(
        sum(
            case["prob"]
            * (
                1
                + sum(rows[i]["flow"] / 1.1 ** (i + 1) for i in range(3))
                + ((rows[2]["netCash"] + 6) / 20 - rows[2]["netCash"] / 10) / 1.1**3
                + sum(rows[i]["flow"] / 1.1 ** (i + 1) for i in range(3, len(rows)))
                + rows[-1]["nopatPS"] / 0.1 / 1.1 ** len(rows)
            )
            for key, case in p["cases"].items()
            for rows in [u.paths(p)[key]]
        )
    )


def test_swap_cash_policy_and_guards():
    p = dated_plan()
    years = p["cases"]["base"]["years"]
    trade = dict(issued=5, cash=1, debt=2, paid=0)
    years[0]["stockSwap"] = trade
    with pytest.raises(ValueError, match="dated opening"):
        u.paths(p)
    years[1]["stockSwap"] = years[0].pop("stockSwap")
    a, b = u.paths(p)["base"][:2]
    assert b["balanceDeltaPS"] == pytest.approx(
        u.accessible(a["netCash"] - 1, years[0]["access"]) / 15 - a["cashPS"]
    )
    trade["paid"] = 1000
    with pytest.raises(ValueError, match="unfunded"):
        u.paths(p)
    years[1].update(shareChange=1, executionPrice=3)
    with pytest.raises(ValueError, match="separate financing"):
        u.paths(p)
    del trade["paid"]
    with pytest.raises(ValueError, match="invalid stock swap"):
        u.paths(p)


def test_fractional_horizon_matches_the_fifth_fiscal_exit_and_separates_cash():
    settings, cfg, proposal = inputs()
    day = date(2025, 7, 1)
    p = dated_plan()
    p.update(asOf=day.isoformat(), stubThrough=day.isoformat())
    cfg["market"]["marketDataUpdatedAt"] = day.isoformat()
    cfg["model"]["preferences"].update(horizon=4.5, fiscalEnds=settings["ends"].copy())
    cfg["scenarios"][0].update(prob=0.6, growth=dict(epsCagr=0, interimEps=[2] * 4))
    cfg["scenarios"][0]["valuation"].update(exitCashPerShare=999)
    ref = a.prepare(cfg, settings | dict(version=2), rows(), day)
    result = a.audit(ref, cfg, proposal | dict(underwriting=p))
    fifth = result["underwriting"]["valuation"]["horizons"]["5"]
    assert result["requiresEvidence"]["shadow.base.cash"]["agent"] == fifth["cases"]["base"]["cash"]
    assert "shadow.base.operations" in result["requiresEvidence"]
    assert "shadow.base.eps" not in result["requiresEvidence"]
    assert not any(key.startswith("scenario.") for key in result["requiresEvidence"])
    cfg["model"]["preferences"]["horizon"] = 4.0
    with pytest.raises(ValueError, match="fiscal exit"):
        a.audit(ref, cfg, proposal)
    cfg["model"]["preferences"]["fiscalEnds"][0] = "2025-12-24"
    with pytest.raises(ValueError, match="fiscal ends differ"):
        a.audit(ref, cfg, proposal)
