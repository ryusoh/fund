"""Pending year results and secondary estimates stay outside the blind archive."""

import asyncio
import json
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from scripts.analysis import eps_coverage as coverage
from scripts.analysis import eps_gaap, eps_shadow
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis import valuation_drivers as drivers
from scripts.analysis.valuation_consensus import BASIS
from tests.python.test_eps_gaap import DAY, packet

CLOSE = date(2025, 12, 31)


def pending(monkeypatch):
    settings, config, _, rows, feed = packet()
    feed["asOf"] = "2025-12-31T02:00:00Z"
    feed["quarter"] = dict(feed["fy0"], epsLow=0.7, epsHigh=0.9, epsAvg=0.8)
    nine = dict(
        form="10-Q",
        fp="Q3",
        start="2025-01-01",
        end="2025-09-30",
        filed="2025-11-02",
        val=1.5,
        accn="q3",
    )
    facts = {
        "cik": 123,
        "facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": [nine]}}}},
    }
    recent = dict(
        accessionNumber=["q3", rows[-1]["accession"]],
        filingDate=[nine["filed"], rows[-1]["filed"]],
        reportDate=[nine["end"], rows[-1]["end"]],
        form=["10-Q", "10-K"],
        items=["", ""],
    )
    data = dict(
        cik="0000000123", tickers=["ABC"], fiscalYearEnd="1231", filings=dict(recent=recent)
    )
    downloader = SimpleNamespace(fetch_submissions=AsyncMock(return_value=data), close=AsyncMock())
    monkeypatch.setattr(coverage.sec, "SecDownloader", lambda folder: downloader)
    return config, rows, feed, facts, data, downloader


def test_pending_uses_reported_estimates_without_rolling_or_registering(monkeypatch):
    cfg, rows, feed, facts, _, client = pending(monkeypatch)
    report = asyncio.run(coverage.monitor("ABC", feed, rows, facts, CLOSE, cfg))
    client.close.assert_awaited_once()
    assert report["status"] == "pendingResults"
    assert report["interim"]["impliedQuarter"] == pytest.approx(0.8)
    assert report["usdEps"]["2025-12-31"] == 2.3
    assert report["usdEps"]["2027-12-31"] == pytest.approx(2.5 * (2.5 / 2.3) ** 0.5)
    assert report["growth"]["source"] == "reinvestment"
    assert "fiscal" in eps_shadow._direct(feed, "ABC", rows, report["calendar"], 1, CLOSE)["gap"]
    with pytest.raises(ValueError, match="next five"):
        anchors.prepare(cfg, packet()[0], rows, CLOSE, gaap=feed)


@pytest.mark.parametrize(
    "failure",
    [
        "count",
        "thin",
        "split",
        "q4",
        "wrong_end",
        "stale",
        "reported",
        "amended",
        "filing",
        "cik",
        "future",
        "prior",
        "nine",
        "calendar",
        "expiry",
        "range",
        "negative",
    ],
)
def test_no_pending_target_for_weak_or_closed_evidence(monkeypatch, failure):
    cfg, rows, feed, facts, data, _ = pending(monkeypatch)
    recent = data["filings"]["recent"]
    q = feed["quarter"]
    day = CLOSE
    if failure == "count":
        feed["fy1"]["analysts"] = 4
    elif failure == "thin":
        q["analysts"] = 4
    elif failure == "split":
        monkeypatch.setattr(coverage.sec, "_split_events", lambda s: [(date(2025, 11, 3), 2)])
    elif failure == "q4":
        q.update(epsLow=1.1, epsHigh=1.5, epsAvg=1.3)
    elif failure == "wrong_end":
        q["fiscalEnd"] = "2026-03-31"
    elif failure == "stale":
        day = date(2026, 1, 10)
    elif failure in ("reported", "amended"):
        for k, v in zip(
            recent,
            [
                "late",
                "2025-12-31",
                "2025-12-31",
                "8-K" if failure == "reported" else "10-Q/A",
                "2.02,9.01",
            ],
            strict=True,
        ):
            recent[k].append(v)
    elif failure == "filing":
        recent["accessionNumber"][0] = "other"
    elif failure == "cik":
        data["cik"] = "0000000012"
    elif failure == "future":
        recent["filingDate"][1] = "2026-01-30"
    elif failure == "prior":
        feed["fy0"]["yearAgoEps"] = 99
    elif failure == "nine":
        facts["facts"]["us-gaap"] = {}
    elif failure == "calendar":
        cfg["model"]["preferences"]["fiscalEnds"] = ["2027-01-31"]
    elif failure == "expiry":
        day = date(2026, 2, 15)
    elif failure == "range":
        q.pop("epsHigh")
    else:
        feed["fy1"].update(epsAvg=-1, epsLow=-2)
        assert "gap" in asyncio.run(coverage.monitor("ABC", feed, rows, facts, day, cfg))
        return
    with pytest.raises(ValueError):
        asyncio.run(coverage.monitor("ABC", feed, rows, facts, day, cfg))


def alternative():
    ends = packet()[0]["ends"]
    return dict(
        provider="second",
        source="https://example.org/estimates",
        symbol="ABC",
        basis=BASIS,
        currency="USD",
        asOf=str(DAY),
        prior=dict(end="2024-12-31", eps=1.85),
        periods={
            end: dict(eps=dict(mean=2 + i, low=1, high=4, analysts=8))
            for i, end in enumerate(ends[:2])
        },
    )


def test_secondary_pair_only_replaces_an_incomplete_automatic_pair(tmp_path, monkeypatch):
    settings, cfg, _, rows, feed = packet()
    folder = tmp_path / ".agents/state/valuation_gaap"
    folder.mkdir(parents=True)
    src = folder / "ABC.json"
    src.write_text(json.dumps(alternative()))
    feed["alternative"] = coverage.alternative(tmp_path, "ABC")

    def pair():
        return anchors.prepare(cfg, settings, rows, DAY, gaap=feed)["epsBenchmarks"]

    assert [q["benchmark"] for q in pair()] == [2.3, 2.5]
    feed["fy1"] = dict(gap="missing")
    assert [q["benchmark"] for q in pair()] == [2, 3]
    assert pair()[1]["reconciliation"]["priorEps"] == 1.85
    src.write_text('{"eps":0,"eps":1}')
    assert "gap" in coverage.alternative(tmp_path, "ABC")
    assert [q["provider"] for q in pair()] == ["second"] * 2
    cfg["market"]["consensus"]["fy1"]["vendorMethodology"] = "gaap"
    assert pair()[0]["provider"] == "Yahoo Finance" and "gap" in pair()[1]
    monkeypatch.setattr(coverage.sec, "_split_events", lambda s: [(DAY, 2)])
    assert all("gap" in q for q in pair())


@pytest.mark.parametrize(
    "failure",
    [
        "thin",
        "range",
        "stale",
        "prior",
        "dated",
        "currency",
        "source",
        "broken",
        "basis",
        "missing",
        "invalid",
        "adr",
    ],
)
def test_bad_alternative_cannot_supply_the_missing_year(failure, monkeypatch):
    settings, cfg, _, rows, feed = packet()
    data = alternative()
    last = settings["ends"][1]
    if failure == "thin":
        data["periods"][last]["eps"]["analysts"] = 4
    elif failure == "range":
        data["periods"][last]["eps"]["high"] = 2
    elif failure == "stale":
        data["asOf"] = "2025-02-21"
    elif failure == "prior":
        data["prior"]["eps"] = 2
    elif failure == "dated":
        data["periods"]["2029-03-01"] = data["periods"].pop(last)
    elif failure == "currency":
        data["currency"] = "EUR"
    elif failure == "source":
        data["source"] = "http://example.org/analysts"
    elif failure == "broken":
        data = {"gap": "parse error"}
    elif failure == "basis":
        data["basis"] = "adjusted"
    elif failure == "missing":
        del data["periods"][last]
    elif failure == "invalid":
        data["prior"] = None
    else:
        monkeypatch.setitem(coverage.sec.ADS_RATIOS, "ABC", 4)
    feed.update(alternative=data, fy1=dict(gap="missing"))
    reference = anchors.prepare(cfg, settings, rows, DAY, gaap=feed)
    assert "gap" in reference["epsGrowth"]
    assert reference["epsBenchmarks"][0]["benchmark"] == 2.3
    assert reference["epsBenchmarks"][1]["alternativeGap"]


def test_ordinary_to_ads_prior_before_fx(monkeypatch):
    _, cfg, _, rows, feed = packet()
    monkeypatch.setitem(coverage.sec.ADS_RATIOS, "ABC", 4)
    feed["fy0"].update(currency="CNY", yearAgoEps=67.03)
    base = rows[-1]
    fact = dict(
        form="20-F",
        accn=base["accession"],
        filed=base["filed"],
        start=base["start"],
        end=base["end"],
        val=16.5,
    )
    tree = {"facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"CNY/shares": [fact]}}}}}
    check = asyncio.run(coverage.monitor("ABC", feed, rows, tree, DAY, cfg))
    assert check["filedPriorPerADS"] == 66 and check["gap"] == "ADS prior mismatch"
    fact["accn"] = ""
    assert "unmatched" in coverage.ads_check("ABC", feed, tree, DAY)["gap"]
    assert "unmatched" in coverage.ads_check("ABC", {}, tree, DAY)["gap"]


def test_daily_fallback_recovers_complete_pair_and_records_failed_ingest(tmp_path, monkeypatch):
    _, cfg, _, rows, feed = packet()
    target = tmp_path / "data/analysis"
    target.mkdir(parents=True)
    (target / "ABC.json").write_text(json.dumps(cfg))
    raw = tmp_path / ".agents/state/valuation_gaap"
    raw.mkdir(parents=True)
    (raw / "ABC.json").write_text(json.dumps(alternative()))
    monkeypatch.setattr(
        drivers,
        "datetime",
        SimpleNamespace(now=lambda tz: datetime(2025, 3, 1, tzinfo=timezone.utc)),
    )
    monkeypatch.setattr(eps_gaap, "capture", lambda s: {"gap": "outage"})

    def run(panel):
        return asyncio.run(
            drivers._coverage(
                tmp_path, "ABC", dict(status="available", statements=panel), {"cik": 123}, DAY
            )
        )

    snap, report = run(rows)
    assert snap["alternative"]["provider"] == report["provider"] == "second"
    assert report["status"] == "forward" and report["growth"]["source"] == "reinvestment"
    assert "gap" in run([])[0]["candidate"]
    assert "calendar" in run(rows[-1:])[1]["gap"]
    (raw / "ABC.json").unlink()
    assert run(rows)[1]["gap"] == "outage"
    assert "unavailable" in run([{}])[1]["gap"]


def test_recurring_weekly_schedule():
    rows = [dict(end=d) for d in ("2023-01-28", "2024-02-03", "2025-02-01", "2026-01-31")]
    assert eps_gaap.calendar(rows)[:3] == ["2027-01-30", "2028-01-29", "2029-02-03"]


def test_secondary_export_cannot_validate_its_own_weekly_calendar():
    _, _, _, filings, _ = packet()
    days = ("2023-01-29", "2024-01-28", "2025-01-26", "2026-01-25")
    rows = [dict(r, end=d, filed=f"{d[:4]}-03-11") for r, d in zip(filings[-4:], days, strict=True)]
    actual = eps_gaap.calendar(rows)
    assert actual[1] == "2028-01-30"

    def quotes(ends):
        export = alternative()
        export.update(
            asOf="2026-03-14",
            prior=dict(end=days[-1], eps=rows[-1]["eps"]),
            periods=dict(zip(ends[:2], export["periods"].values(), strict=True)),
        )
        return eps_shadow.benchmarks(
            "ABC",
            {},
            None,
            dict(ends=ends),
            date(2026, 3, 16),
            gaap=dict(gap="outage", alternative=export),
            filings=rows,
        )

    assert [q["benchmark"] for q in quotes(actual)] == [2, 3]
    wrong = [actual[0], "2028-01-31", *actual[2:]]
    assert all("gap" in q for q in quotes(wrong))


def test_collect_checks_cny_only_20f_without_supplying_usd_targets(tmp_path, monkeypatch):
    _, _, _, _, feed = packet()
    clock = SimpleNamespace(now=lambda tz: datetime(2025, 3, 1, tzinfo=timezone.utc))
    monkeypatch.setattr(drivers, "datetime", clock)
    monkeypatch.setattr(coverage.sec, "_split_events", lambda s: [])
    monkeypatch.setattr(coverage.sec, "ADS_RATIOS", {"ABC": 4})
    monkeypatch.setenv(drivers.sec.SEC_USER_AGENT_ENV, "fixture")
    feed["fy0"].update(currency="CNY", yearAgoEps=67.03)
    monkeypatch.setattr(eps_gaap, "capture", lambda s: feed)
    item = dict(
        form="20-F",
        fp="FY",
        accn="first",
        filed="2025-02-14",
        start="2024-01-01",
        end="2024-12-31",
        val=16.50,
    )
    entries = [item, dict(item, end="2023-12-31", start="2023-01-01", val=12)]
    facts = {
        "cik": 123,
        "facts": {"us-gaap": {"EarningsPerShareDiluted": {"units": {"CNY/shares": entries}}}},
    }
    monkeypatch.setattr(drivers.sec, "_fetch_companyfacts", AsyncMock(return_value=facts))
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps(dict(tickers=[dict(symbol="ABC")])))

    def check():
        report = asyncio.run(drivers.collect(tmp_path, DAY))
        assert not report["issuers"]["ABC"]["statements"]
        assert "gap" in report["gaapConsensus"]["ABC"]
        record = report["epsCoverage"]["ABC"]
        assert "usdEps" not in record
        return record

    prior = check()
    assert prior["gap"] == "ADS prior mismatch" and prior["filedPriorPerADS"] == 66
    feed["fy0"]["yearAgoEps"] = 66
    assert check()["gap"] == "require USD listed-share history"
    entries.append(dict(item, accn="future", filed="2025-03-05", val=17))
    assert check()["accession"] == "first"
    entries.append(dict(item, accn="conflict", val=18))
    assert "unmatched" in check()["gap"]
    item["form"] = "6-K"
    entries[-1]["form"] = "6-K"
    assert "unmatched" in check()["gap"]
