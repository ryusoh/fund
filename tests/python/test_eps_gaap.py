"""Automatic fiscal EPS selection and provenance, using offline issuer fixtures."""

import asyncio
import json
from argparse import Namespace
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yfinance as yf

from scripts.analysis import eps_gaap as gaap
from scripts.analysis import eps_shadow as shadow
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis import valuation_drivers as drivers
from scripts.analysis.valuation_consensus import BASIS
from tests.python.test_eps_shadow import DAY, DRIVER, SOURCE, setup_case, statements


def packet():
    settings, config, proposal = setup_case()
    for key in ("fy0", "fy1"):
        config["market"]["consensus"][key]["vendorMethodology"] = "normalized"
    filings = [
        dict(row, concepts=dict(eps="EarningsPerShareDiluted"))
        for row in statements()
        if row["filed"] <= str(DAY)
    ]

    def period(end, avg, prior):
        return dict(
            fiscalEnd=end,
            currency="USD",
            vendorMethodology="gaap",
            epsAvg=avg,
            epsLow=avg - 0.2,
            epsHigh=avg + 0.2,
            yearAgoEps=prior,
            analysts=5,
        )

    snap = dict(
        symbol="ABC",
        asOf="2025-02-28T15:00:00Z",
        module="earningsTrendGaap",
        fy0=period(settings["ends"][0], 2.3, filings[-1]["eps"]),
        fy1=period(settings["ends"][1], 2.5, 2.3),
    )
    return settings, config, proposal, filings, snap


def test_explicit_module_matches_raw_observation(monkeypatch):
    raw = dict(avg=2.3, low=2, high=2.6, numberOfAnalysts=7, yearAgoEps=1.85)
    row = dict(
        period="0y",
        endDate="2025-12-31",
        earningsEstimate=dict(earningsCurrency="USD", **{k: {"raw": v} for k, v in raw.items()}),
    )
    trend = [row]
    table = {"0y": dict(raw, methodology="gaap", currency="USD")}
    getter = Mock(return_value=SimpleNamespace(to_dict=lambda orient: table))
    module = dict(trend=trend, defaultMethodology="nongaap")
    ticker = SimpleNamespace(
        get_earnings_estimate=getter, _analysis=SimpleNamespace(_earnings_trend={"gaap": module})
    )
    monkeypatch.setattr(yf, "Ticker", lambda symbol: ticker)
    snapshot = gaap.capture("ABC")
    getter.assert_called_once_with(methodology="gaap")
    assert snapshot["fy0"]["epsAvg"] == 2.3 and snapshot["fy0"]["fiscalEnd"] == row["endDate"]
    assert "gap" in snapshot["fy1"] and snapshot["symbol"] == "ABC"
    assert "gap" in gaap._period([row, row], table, "0y")
    for change in (
        dict(methodology="normalized"),
        dict(currency="CNY"),
        dict(avg=99),
        dict(yearAgoEps=None),
    ):
        assert "gap" in gaap._period(trend, {"0y": table["0y"] | change}, "0y")
    getter.side_effect = TimeoutError("private service details")
    assert gaap.capture("ABC") == dict(gap="GAAP estimates unavailable (TimeoutError)")


def test_review_uses_reported_pair_and_preserves_normalized_series(tmp_path):
    settings, config, proposal, filings, feed = packet()
    folder = tmp_path / "data" / "analysis"
    folder.mkdir(parents=True)
    (folder / "ABC.json").write_text(json.dumps(config))
    path = tmp_path / "drivers.json"
    path.write_text(
        json.dumps(dict(issuers=dict(ABC=dict(statements=filings)), gaapConsensus=dict(ABC=feed)))
    )
    file = tmp_path / "settings.json"
    file.write_text(json.dumps(settings))
    args = Namespace(
        action="prepare",
        symbol="ABC",
        archive=tmp_path,
        input=file,
        drivers=path,
        feed=None,
        public=False,
    )
    assert anchors._run(args, tmp_path, DAY) == dict(prepared="ABC")
    reference = json.loads((tmp_path / "ABC" / str(DAY) / "reference.json").read_text())
    plan = anchors.audit(reference, config, proposal)["epsPolicy"]
    assert [r["source"] for r in plan] == ["consensus"] * 2 + ["reinvestment"] * 3
    assert [r["defaultEps"] for r in plan[:2]] == [2.3, 2.5]
    assert plan[2]["defaultEps"] == pytest.approx(2.5 * (2.5 / 2.3) ** 0.5)
    check = reference["epsBenchmarks"][1]["reconciliation"]
    assert check["filedEps"] == check["priorEps"] == 1.85 and check["yearAgoEps"] == 2.3
    assert check["accession"] == filings[-1]["accession"]
    assert json.loads((folder / "ABC.json").read_text())["market"] == config["market"]
    assert "gap" in anchors.prepare(config, settings, filings, DAY)["epsGrowth"]


@pytest.mark.parametrize(
    "section,change,reason",
    [
        ("feed", dict(module="earningsTrend"), "source"),
        ("feed", dict(symbol="NOTABC"), "source"),
        ("feed", dict(gap="outage"), "outage"),
        ("feed", dict(asOf="2025-02-27"), "timezone"),
        ("feed", dict(asOf="2025-02-11T01:01:00Z"), "stale"),
        ("feed", dict(asOf="2025-03-02T01:01:00Z"), "future"),
        ("feed", dict(asOf="bad"), "incomplete"),
        ("base", dict(concepts={"eps": "EarningsPerShareBasic"}), "diluted"),
        ("base", dict(comparativeMismatch=True), "diluted"),
        ("base", dict(filed="2025-03-01"), "vintage"),
        ("fy0", dict(yearAgoEps=1.856), "prior"),
        ("fy0", dict(epsAvg=None), "incomplete"),
        ("fy0", dict(analysts=4), "thin"),
        ("fy0", dict(currency="CNY"), "currency"),
        ("fy0", dict(vendorMethodology="normalized"), "methodology"),
        ("fy0", dict(fiscalEnd="2025-12-30"), "fiscal"),
        ("fy1", dict(analysts=5.5), "count"),
        ("fy1", dict(epsLow=12), "range"),
        ("fy1", dict(yearAgoEps=2.31), "FY1"),
        ("fy1", dict(gap="missing"), "missing"),
    ],
)
def test_broken_or_mixed_pair_keeps_operating_plan(section, change, reason):
    settings, config, proposal, filings, feed = packet()
    part = {"feed": feed, "base": filings[-1], **feed}[section]
    part.update(change)
    if "comparativeMismatch" in change:
        settings["industry"] = dict(source="industry study", growth=0, dilution=0)
    ref = anchors.prepare(config, settings, filings, DAY, gaap=feed)
    assert reason in ref["epsBenchmarks"][int(section == "fy1")]["directGaapGap"]
    assert "gap" in ref["epsGrowth"]
    assert anchors.audit(ref, config, proposal)["epsPolicy"][4]["source"] == "operating"


def test_export_bridge_and_split_precedence(monkeypatch):
    settings, cfg, _, filings, feed = packet()
    first, second = settings["ends"][:2]
    export = dict(
        provider="verified",
        symbol="ABC",
        currency="USD",
        basis=BASIS,
        asOf=str(DAY),
        periods={first: dict(eps=dict(mean=2, low=1, high=3, analysts=6))},
    )
    r = anchors.prepare(cfg, settings, filings, DAY, export, gaap=feed)
    assert [q["benchmark"] for q in r["epsBenchmarks"]] == [2, 2.5]
    assert "mixed" in r["epsGrowth"]["gap"]
    settings["epsToGaap"] = {
        second: dict(SOURCE, adjustment=-0.3, drivers=[dict(DRIVER, change=-3)])
    }
    review = anchors.prepare(cfg, settings, filings, DAY, gaap=feed)
    assert review["epsBenchmarks"][1]["basis"] == "normalized"
    assert "mixed" in review["epsGrowth"]["gap"]
    monkeypatch.setattr(shadow.sec, "_split_events", lambda symbol: [(DAY, 2)])
    held = anchors.prepare(cfg, settings, filings, DAY, gaap=feed)
    assert all("split" in q["gap"] for q in held["epsBenchmarks"])


@pytest.mark.parametrize(
    "rule,days,expected",
    [
        (
            "last",
            ["2023-01-29", "2024-01-28", "2025-01-26", "2026-01-25"],
            ["2027-01-31", "2028-01-30"],
        ),
        (
            "nearest",
            ["2023-01-28", "2024-02-03", "2025-02-01", "2026-01-31"],
            ["2027-01-30", "2028-01-29"],
        ),
    ],
)
def test_weekly_calendar_preserves_both_dates_and_rejects_near_misses(rule, days, expected):
    _, _, _, filings, feed = packet()
    rows = [dict(r, end=d, filed=f"{d[:4]}-03-11") for r, d in zip(filings[-4:], days, strict=True)]
    feed["asOf"] = "2026-03-15T00:00:00Z"
    today = date(2026, 3, 16)
    feed["fy0"]["fiscalEnd"] = "2027-01-31"
    feed["fy1"]["fiscalEnd"] = "2028-01-31"
    assert gaap.calendar_rule(rows) == rule
    assert gaap.calendar_rule(rows[1:]) == "exact"
    assert gaap.verify(feed, "ABC", rows[-1], expected, 2, today, rule) is None
    quote = shadow._direct(feed, "ABC", rows, expected, 2, today)
    assert quote["reconciliation"]["providerEnd"] == "2028-01-31"
    assert "gap" in shadow._direct(feed, "ABC", rows, [expected[0], "2028-01-31"], 2, today)
    assert "gap" in shadow._direct(feed, "ABC", rows, expected, 1, date.fromisoformat(expected[0]))
    feed["fy1"]["fiscalEnd"] = "2028-01-28"
    assert "gap" in shadow._direct(feed, "ABC", rows, expected, 2, today)


def test_daily_coverage_tracks_index_and_isolates_failures(tmp_path, monkeypatch):
    folder = tmp_path / "data" / "analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(
        json.dumps(dict(tickers=[dict(symbol=s) for s in ("VT", "ABC", "OTHER")]))
    )

    async def fetch(symbol, workspace):
        return {"symbol": symbol}

    monkeypatch.setenv(drivers.sec.SEC_USER_AGENT_ENV, "fixture")
    monkeypatch.setattr(drivers.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setattr(
        drivers,
        "research",
        lambda s, f, d: dict(status="available", statements=[{}] if s == "ABC" else []),
    )
    monkeypatch.setattr(drivers.international, "statements", lambda f, d: [])
    monkeypatch.setattr(drivers.attribution, "summary", lambda t: {})
    capture = Mock(return_value=packet()[-1])
    monkeypatch.setattr(gaap, "capture", capture)
    report = asyncio.run(drivers.collect(tmp_path, datetime.now(timezone.utc).date()))
    capture.assert_called_once_with("ABC")
    snap = report["gaapConsensus"]
    assert snap["ABC"]["module"] == gaap.MODULE
    assert all("gap" in snap[s] for s in ("VT", "OTHER"))
    assert "gap" in asyncio.run(drivers.collect(tmp_path, DAY))["gaapConsensus"]["ABC"]
    capture.assert_called_once()


@pytest.mark.parametrize("failure", ["thin", "missing", "split", "stale"])
def test_ineligible_bridge_does_not_displace_direct_pair(monkeypatch, failure):
    settings, cfg, _, filings, feed = packet()
    second = settings["ends"][1]
    settings["epsToGaap"] = {
        second: dict(SOURCE, adjustment=-0.3, drivers=[dict(DRIVER, change=-3)])
    }
    default = cfg["market"]["consensus"]
    if failure == "thin":
        default["fy0"]["analysts"] = 4
    elif failure == "missing":
        default.pop("fy0")
    elif failure == "split":
        default["asOf"] = "2025-02-25T05:00:00Z"
        monkeypatch.setattr(shadow.sec, "_split_events", lambda s: [(date(2025, 2, 26), 2)])
    else:
        default["asOf"] = "2025-01-01T00:00:00Z"
    review = anchors.prepare(cfg, settings, filings, DAY, gaap=feed)
    assert review["epsGrowth"]["source"] == "reinvestment"
    assert review["epsBenchmarks"][1]["benchmark"] == 2.5
