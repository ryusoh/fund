import json
from argparse import Namespace
from datetime import date
from unittest.mock import Mock

import pytest

from scripts.analysis import valuation_anchors as a
from scripts.analysis.valuation_anchors import (
    analyst_path,
    cash_value,
    dcf,
    historical,
    reverse_dcf,
)
from scripts.analysis.valuation_consensus import BASIS


def test_discount_and_invert():
    assert dcf([1] * 5, 0.1, 0) == pytest.approx(10)
    value = dcf([2 * 1.15**i for i in range(1, 6)], 0.12, 0.03)
    assert reverse_dcf(value, 2, 0.12, 0.03) == pytest.approx(0.15)
    assert reverse_dcf(1, -1, 0.12, 0.03) is None
    assert reverse_dcf(1e9, 1, 0.12, 0.03) is None
    assert dcf([1, 2, 3, 4, -1], 0.1, 0.03) is None
    for flows, r, g in [([1], 0.1, 0), ([1] * 5, 0.1, 0.1), ([1] * 4 + [float("nan")], 0.1, 0.01)]:
        with pytest.raises(ValueError):
            dcf(flows, r, g)


def rows():
    return [
        dict(
            start=f"{y}-01-01",
            end=f"{y}-12-31",
            filed=f"{y+1}-02-10",
            revenue=100,
            shares=10,
            margin=0.2,
            cashMargin=0.1,
        )
        for y in range(2018, 2026)
    ]


def test_historical():
    today = date(2025, 3, 1)
    r = historical(rows(), today)
    assert r["base"]["end"] == "2024-12-31"
    assert cash_value(r["path"], 0.1, 0) == pytest.approx(10)
    assert not r["limitedHistory"]
    feed = {
        "periods": {
            y: {"fcf": {"mean": 20, "analysts": 6}, "eps": {"mean": 1, "analysts": 4}}
            for y in range(5)
        }
    }
    path = analyst_path(feed, r["path"])
    assert cash_value(path, 0.1, 0) == pytest.approx(20)
    assert "eps" not in path[0]
    with pytest.raises(ValueError, match="recent"):
        historical(rows()[:2], today)
    sparse = rows()[:2] + rows()[-2:]
    with pytest.raises(ValueError, match="growth"):
        historical(sparse, today)
    prior = dict(source="peers", growth=0.05, dilution=0.02)
    assert historical(sparse, today, prior)["industryFields"] == ["growth", "dilution"]
    with pytest.raises(ValueError, match="invalid"):
        historical(sparse, today, prior | dict(dilution=-1))


def case_evidence(report):
    return {
        key: dict(
            source="https://example.org/filing",
            date="2025-02-16",
            locator="service volume",
            reason="Renewals shift margins and the chance of expansion",
            falsifier="Reject if renewals fall below five units",
            method=row["method"],
            proposed=row["proposed"],
            premium=row.get("premium"),
            effects={k: [dict(driver="renewals", effect=v)] for k, v in row["adjustments"].items()},
        )
        for key, row in report["requiresEvidence"].items()
        if key.startswith("case.")
    }


def inputs():
    settings = dict(
        epsBasis="reported",
        baseRates=dict(
            through="2024-12-31",
            years=5,
            counts=dict(bull=1, base=6, bear=3),
            cohort="All original hardware listings including subsequent delistings",
            outcomes="EPS growth above ten percent, zero through ten, or negative",
            source="https://example.org/panel",
            locator="Table 3",
            date="2025-01-23",
            reason="Starting profitability matches this hardware supplier cohort",
        ),
        ends=[f"{y}-12-31" for y in range(2025, 2030)],
        required=0.1,
        perpetual=0,
        basis="USD per listed share; USD totals",
        source="annual filings",
        peerPe=20,
    )
    config = dict(
        symbol="ABC",
        market=dict(
            price=10,
            marketDataUpdatedAt="2025-03-01",
            eps=2,
            currency="USD",
            historicalMultiples=dict(sampleCount=35, peP25=15, peMedian=20, peP75=23),
        ),
        model=dict(preferences={}),
        scenarios=[dict(id="base", growth={"epsCagr": 0}, valuation={"exitPe": 20})],
    )
    proposal = dict(
        ends=settings["ends"],
        path=[
            dict(
                ocf=12,
                capex=2,
                revenue=100,
                netMargin=0.2,
                operatingMargin=0.3,
                shares=10,
                epsBridge=0,
            )
            for _ in range(5)
        ],
    )
    return settings, config, proposal


def test_verified_forecast_and_mismatch():
    today = date(2025, 3, 1)
    settings, config, proposal = inputs()
    feed = dict(
        symbol="ABC",
        asOf=today.isoformat(),
        currency="USD",
        provider="p",
        basis=BASIS,
        periods={
            end: {
                "fcf": dict(low=4, mean=5, high=6, analysts=6),
                "revenue": dict(low=120, mean=125, high=130, analysts=7),
            }
            for end in settings["ends"]
        },
    )
    result = a.prepare(
        config, settings, rows(), today, feed, dict(periods={settings["ends"][0]: dict(revenue=40)})
    )
    proposal["path"][0]["epsBridge"] = 1
    report = a.audit(result, config, proposal)
    assert report["values"] == pytest.approx(dict(history=10, consensus=5, agent=10))
    assert {
        "consensus.5.cashMargin",
        "consensus.value",
        "indicative.1.revenue",
        "bridge.1",
        "scenario.1.eps",
    } <= report["requiresEvidence"].keys()
    feed["periods"][settings["ends"][3]]["fcf"]["analysts"] = 2
    assert "consensus" not in a.prepare(config, settings, rows(), today, feed)["values"]
    proposal["path"][-1]["ocf"] = -1
    assert a.audit(result, config, proposal)["values"]["agent"] is None
    with pytest.raises(ValueError, match="unmatched"):
        a.audit(result, config, proposal | dict(ends=[]))
    with pytest.raises(ValueError, match="drivers"):
        a.audit(result, config, proposal | dict(path=[{}] * 5))
    config["market"]["eps"] = 0
    with pytest.raises(ValueError, match="EPS"):
        a.audit(result, config, proposal)
    for invalid in (dict(source=""), dict(basis="EUR"), dict(ends=[])):
        with pytest.raises(ValueError):
            a.prepare(config, settings | invalid, rows(), today)
    config["market"]["price"] = 0
    with pytest.raises(ValueError, match="price"):
        a.prepare(config, settings, rows(), today)


def outlook():
    return dict(
        symbol="ABC",
        asOf="2025-03-01",
        sources=[
            dict(source="https://example.org/release", date="2025-02-10", locator="Outlook"),
            dict(source="https://example.org/call", date="2025-02-11", locator="Q&A, p. 5"),
        ],
        claims=[
            dict(
                id="chips",
                sourceIndex=0,
                period="FY2026",
                metric="chip revenue",
                unit="USD million",
                basis="segment sales",
                kind="indication",
                stated=40,
                modeled=35,
                rationale="Customer testing pushes five million into FY2027.",
            ),
            dict(
                id="eps",
                sourceIndex=1,
                period="FY2026",
                metric="EPS",
                unit="USD/share",
                basis="adjusted",
                kind="ambition",
                stated=3,
                modeled=None,
                rationale="The forecast retains diluted GAAP earnings per share.",
                nonComparable="Management did not disclose the stock compensation adjustment.",
            ),
        ],
    )


def gaps(item):
    return a.outlook_gaps({"outlook": item}, "ABC", date(2025, 3, 1))


def test_outlook_review():
    item = outlook()
    assert not gaps(item)
    assert gaps(item | dict(symbol="XYZ")) == ["outlook.symbol"]
    assert gaps(item | dict(asOf="2025-03-02")) == ["outlook.asOf"]
    assert gaps(item | dict(asOf="2025-02-30")) == ["outlook.asOf"]
    assert gaps(item | dict(claims=[])) == ["outlook.noGuidanceReason"]
    reason = "Management withdrew the prior target on the call."
    no_guide = item | dict(claims=[], noGuidanceReason=reason)
    assert not gaps(no_guide)
    assert gaps(no_guide | dict(sources=[])) == ["outlook.sources"]
    assert gaps(item | dict(noGuidanceReason=reason)) == ["outlook.noGuidanceReason"]
    assert gaps(item | dict(claims=item["claims"] * 2)) == [
        "outlook.claim.chips",
        "outlook.claim.eps",
    ]
    del item["claims"][0]["rationale"]
    del item["claims"][1]["nonComparable"]
    assert gaps(item) == ["outlook.claim.chips", "outlook.claim.eps"]


@pytest.mark.parametrize(
    "bad",
    [
        {"source": "http://example.org/earnings"},
        {"source": "https://example.org/"},
        {"source": "https://[invalid"},
        {"source": "https://example.org:bad/call"},
        {"source": "https://example.org:65537/call"},
        {"source": "https://example.org:0/call"},
        {"source": "https://example.org:/call"},
        {"locator": " "},
        {"date": "2025-03-02"},
        {"date": None},
    ],
)
def test_outlook_invalid_source(bad):
    item = outlook()
    item["sources"][1].update(bad)
    assert gaps(item) == ["outlook.source.1", "outlook.claim.eps"]


@pytest.mark.parametrize(
    "bad",
    [
        {"stated": float("nan")},
        {"modeled": float("inf")},
        {"modeled": True},
        {"stated": 10**400},
        {"modeled": -(10**400)},
        {"kind": "unverified"},
        {"metric": " "},
        {"sourceIndex": -1},
        {"sourceIndex": 2},
        {"sourceIndex": True},
    ],
)
def test_outlook_invalid_claim(bad):
    item = outlook()
    item["claims"][0].update(bad)
    assert gaps(item) == ["outlook.claim.chips"]


def test_outlook_missing_fields():
    item = outlook()
    del item["claims"][1]["modeled"]
    assert gaps(item) == ["outlook.claim.eps"]
    del item["claims"][1]["id"]
    assert gaps(item) == ["outlook.claim[1]"]
    del item["claims"]
    assert gaps(item) == ["outlook.claims"]


def test_private_workflow(tmp_path, monkeypatch, capsys):
    today = date(2025, 3, 1)
    settings, config, proposal = inputs()
    data = tmp_path / "data" / "analysis"
    data.mkdir(parents=True)
    (data / "ABC.json").write_text(json.dumps(config))
    drivers = tmp_path / "drivers.json"
    statements = [r | dict(accession="file") for r in rows()]
    drivers.write_text(json.dumps(dict(issuers=dict(ABC=dict(statements=statements)))))
    file = tmp_path / "input.json"
    file.write_text(json.dumps(settings))
    evidence = tmp_path / "reasons.json"
    evidence.write_text("{}")
    args = Namespace(
        action="prepare",
        archive=tmp_path,
        symbol="ABC",
        drivers=drivers,
        input=file,
        feed=None,
        public=False,
        evidence=evidence,
    )
    assert a._run(args, tmp_path, today) == {"prepared": "ABC"}
    args.action = "register"
    file.write_text(json.dumps(proposal))
    report = a._run(args, tmp_path, today)
    assert set(report["requiresEvidence"]) == {
        "rates",
        "probabilities",
        "coverage",
        "epsBenchmark.1",
        "epsBenchmark.2",
    }
    with pytest.raises(FileExistsError):
        a._run(args, tmp_path, today)
    run = tmp_path / "ABC" / today.isoformat()
    original = (run / "forecast.json").read_bytes()
    args.action = "review"
    proposal["path"][0]["ocf"] = 13
    file.write_text(json.dumps(proposal))
    missing = a._run(args, tmp_path, today)["unresolved"]
    assert {"revision", "outlook"} <= set(missing)
    reasons = {
        key: dict(
            source="https://example.org/filing",
            reason="The signed contract raises next year's backlog",
            date="2025-02-01",
            locator="page 17",
        )
        for key in missing
        if key != "outlook"
    }
    for key in ("epsBenchmark.1", "epsBenchmark.2"):
        reasons[key]["unavailable"] = report["requiresEvidence"][key]
    monkeypatch.setattr(
        "sys.argv",
        [
            "anchors",
            "review",
            "--archive",
            str(tmp_path),
            "--input",
            str(file),
            "--evidence",
            str(evidence),
            "--symbol",
            "ABC",
        ],
    )
    monkeypatch.setattr(a, "__file__", str(tmp_path / "scripts/analysis/valuation_anchors.py"))
    clock = Mock()
    clock.now.return_value.date.return_value = today
    monkeypatch.setattr(a, "datetime", clock)
    evidence.write_text(json.dumps(reasons))
    with pytest.raises(SystemExit) as err:
        a.main()
    assert err.value.code == 1
    assert json.loads(capsys.readouterr().out) == {"unresolved": ["outlook"]}
    assert not (run / "review.json").exists()
    for bad in ("{", '{"outlook": []}', '{"outlook": {"claims": [null]}}', '{"coverage": null}'):
        evidence.write_text(bad)
        with pytest.raises(SystemExit) as err:
            a.main()
        assert err.value.code == 2
        captured = capsys.readouterr()
        assert captured.err and not captured.out
        assert not (run / "review.json").exists()
    evidence.write_text(json.dumps(reasons | {"outlook": outlook()}))
    a.main()
    assert json.loads(capsys.readouterr().out)["reviewed"] == "ABC"
    assert json.loads((run / "review.json").read_text())["evidence"]["outlook"] == outlook()
    assert (run / "forecast.json").read_bytes() == original
    args.action = "score"
    result = a._run(args, tmp_path, date(2026, 2, 11))
    assert result["fcf.1.history"]["pairs"] == 0
    repeat = a._run(args, tmp_path, date(2026, 2, 12))
    assert repeat["fcf.1.history"]["pairs"] == 1
    assert repeat["fcf.1.history"]["agentMAE"] == 0


def test_cli(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["anchors", "prepare"])
    with pytest.raises(SystemExit) as err:
        a.main()
    assert err.value.code == 2
    monkeypatch.setattr(a, "_run", lambda *args: {"unresolved": ["coverage"]})
    with pytest.raises(SystemExit) as err:
        a.main()
    assert err.value.code == 1
    assert "coverage" in capsys.readouterr().out


def test_public_estimates_and_yahoo_model_are_separate(tmp_path):
    settings, config, _ = inputs()
    today = date(2025, 3, 1)
    market = config["market"]
    market["consensus"] = {
        f"fy{i}": dict(revAvg=x, revAnalysts=7, revGrowth=0.1) for i, x in enumerate((110, 121))
    }
    path = tmp_path / "public" / "2025-03-01.json"
    path.parent.mkdir()
    item = dict(
        symbol="ABC",
        currency="USD",
        observed=path.stem,
        source="https://example.org/annual",
        years={y[:4]: dict(fcf=10) for y in settings["ends"]},
    )
    path.write_text(json.dumps({"ABC": item}))

    def read():
        return a.public_annual(tmp_path, "ABC", settings["ends"], today)

    report = a.prepare(config, settings, rows(), today, annual=read())
    assert report["fiveYearMeanFcf"] == pytest.approx(
        dict(history=10, publicAnnual=10, modeledFromYahooSales=11.88)
    )
    assert report["paths"]["modeledFromYahooSales"][2]["salesSource"] == "historical growth"
    assert "consensus" not in report["values"]
    market["consensus"]["fy0"]["revGrowth"] = 0.8
    assert not a.revenue_proxy(market["consensus"], report["history"])
    path.write_text(json.dumps({"ABC": item | dict(currency="CNY")}))
    with pytest.raises(ValueError):
        read()
    path.write_text(json.dumps({"ABC": item | dict(years={"2025": {"fcf": "-"}})}))
    with pytest.raises(ValueError):
        read()
    path.write_text("{}")
    assert read() is None
    path.rename(path.with_name("2024-01-01.json"))
    assert read() is None


def test_unavailable_reverse_and_share_break():
    settings, config, proposal = inputs()
    today = date(2025, 3, 1)
    annual = rows()[:-1]
    assert (
        a.revenue_proxy({"fy0": {"revAnalysts": 10, "revGrowth": 0.1}}, historical(annual, today))
        == []
    )
    annual[-1]["shares"] = 100
    with pytest.raises(ValueError, match="growth"):
        historical(annual, today)
    annual[-1]["shares"] = 10
    annual[-1]["cashMargin"] = 0
    report = a.prepare(config, settings, annual, today)
    assert report["values"]["history"] > 0
    assert "starting" in a.audit(report, config, proposal)["requiresEvidence"]["market.growth"]
    annual[-1]["cashMargin"] = 0.1
    config["market"]["price"] = 1e9
    report = a.prepare(config, settings, annual, today)
    assert "bracket" in a.audit(report, config, proposal)["requiresEvidence"]["market.growth"]
