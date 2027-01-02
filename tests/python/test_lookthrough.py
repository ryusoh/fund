"""Offline SEC statement and ticker-sync coverage for ownership-weighted reporting."""

import json
from datetime import date
from typing import Any

import pytest

from scripts.analysis import sync_configs as sync
from scripts.analysis import xbrl_fundamentals as sec

REVENUE = "Revenues"
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"
OCF = "NetCashProvidedByUsedInOperatingActivities"
CAPEX = "PaymentsToAcquirePropertyPlantAndEquipment"
ANNUAL = ("10-K", "FY", "2025-01-01", "2025-12-31", "2026-02-18")
PRIOR = ("10-Q", "Q2", "2025-01-01", "2025-06-30", "2026-07-25")
CURRENT = ("10-Q", "Q2", "2026-01-01", "2026-06-30", "2026-07-25")
TODAY = date(2026, 8, 1)


def _facts() -> dict[str, Any]:
    gaap = {}
    for concept, values in {
        REVENUE: (1000, 400, 700),
        "OperatingIncomeLoss": (150, 90, -70),
        "NetIncomeLoss": (100, 50, -50),
        OCF: (200, 80, 95),
        CAPEX: (50, 30, 40),
        SHARES: (200, 210, 195),
    }.items():
        rows = [
            dict(form=form, accn=accn, start=start, end=end, filed=filed, val=val)
            for (form, accn, start, end, filed), val in zip(
                (ANNUAL, PRIOR, CURRENT), values, strict=True
            )
        ]
        gaap[concept] = {"units": {"shares" if concept == SHARES else "USD": rows}}
    return {"facts": {"us-gaap": gaap}}


def _extract(facts, today=TODAY, symbol="XYZ", splits=()):
    return sec.extract_lookthrough(facts, symbol=symbol, through=today, split_events=list(splits))


def test_same_window_cash_flow_negative_income_and_split_basis():
    facts = _facts()
    # A standalone quarter in the same accession is not the six-month YTD.
    revenue = facts["facts"]["us-gaap"][REVENUE]["units"]["USD"]
    revenue.append(dict(revenue[-1], start="2026-04-01", val=350))
    assert _extract(facts, splits=[(date(2026, 7, 26), 2.0)]) == {
        "periodStart": "2025-07-01",
        "periodEnd": "2026-06-30",
        "filed": "2026-07-25",
        "currency": "USD",
        "dilutedShares": 390,
        "revenue": 1300,
        "operatingIncome": -10,
        "netIncome": 0,
        "operatingCashFlow": 215,
        "freeCashFlow": 155,
    }


def test_cutoff_does_not_see_future_ytd_or_use_an_expired_report():
    annual = _extract(_facts(), date(2026, 2, 18))
    assert annual["filed"] == "2026-02-18"
    assert annual["periodStart"] == "2025-01-01"
    assert annual["periodEnd"] == "2025-12-31"
    assert annual["dilutedShares"] == 200
    assert annual["freeCashFlow"] == 150
    assert _extract(_facts(), date(2026, 1, 1)) is None
    assert _extract(_facts(), date(2027, 1, 1)) is None


def test_missing_mixed_or_conflicting_facts_are_not_zero_or_replaced_with_fy():
    facts = _facts()
    gaap = facts["facts"]["us-gaap"]
    gaap[CAPEX]["units"]["USD"].pop()
    gaap[REVENUE]["units"]["USD"][1]["accn"] = "different"
    gaap["NetIncomeLoss"]["units"]["USD"][1]["end"] = "2025-03-31"
    operating = gaap["OperatingIncomeLoss"]["units"]["USD"]
    operating.append(dict(operating[-1], val=999))
    row = _extract(facts)
    assert row["operatingCashFlow"] == 215
    for key in ("netIncome", "operatingIncome", "revenue", "freeCashFlow"):
        assert row[key] is None
    gaap[OCF]["units"]["EUR"] = gaap[OCF]["units"].pop("USD")
    assert _extract(facts) is None


@pytest.mark.parametrize("invalid", [0, -1, True, float("nan"), float("inf")])
def test_unusable_shares_prevent_publication(invalid):
    facts = _facts()
    facts["facts"]["us-gaap"][SHARES]["units"]["shares"][-1]["val"] = invalid
    assert _extract(facts) is None


def test_no_incomplete_annual_or_interim_bridge_fallback():
    facts = _facts()
    gaap = facts["facts"]["us-gaap"]
    gaap[SHARES]["units"]["shares"].pop()
    assert _extract(facts) is None
    for block in gaap.values():
        rows = next(iter(block["units"].values()))
        rows.pop(1)
    assert _extract(facts) is None
    assert _extract({"facts": {}}) is None


def test_foreign_issuer_requires_known_ads_and_consistent_usd_amounts():
    facts = _facts()
    gaap = facts["facts"]["us-gaap"]
    for block in gaap.values():
        annual = next(iter(block["units"].values()))[0]
        annual["form"] = "20-F"
    cutoff = date(2026, 4, 1)
    assert _extract(facts, cutoff) is None
    row = _extract(facts, cutoff, "PDD")
    assert row["dilutedShares"] == 50 and row["revenue"] == 1000
    units = gaap[REVENUE]["units"]
    units["CNY"] = [dict(units["USD"][0])]
    assert _extract(facts, cutoff, "PDD")["revenue"] is None
    assert _extract(facts, symbol="PDD") is None


@pytest.mark.parametrize("omit_ocf", [False, True])
def test_bundle_and_sync_drop_obsolete_or_unreconciled_reports(sync_sandbox, monkeypatch, omit_ocf):
    class Clock(date):
        @classmethod
        def today(cls):
            return TODAY

    facts = _facts()
    if omit_ocf:
        facts["facts"]["us-gaap"][OCF]["units"]["USD"].pop()

    async def source(*_):
        return facts

    monkeypatch.setenv(sec.SEC_USER_AGENT_ENV, "offline fixture")
    monkeypatch.setattr(sec, "date", Clock)
    monkeypatch.setattr(sec, "_fetch_companyfacts", source)
    monkeypatch.setattr(sec, "_split_events", lambda _: [])
    bundle = sec.fetch_xbrl_fundamentals("XYZ")
    assert bundle and bundle["lookthrough"] == _extract(facts)
    assert bundle["ttmShares"] == 195
    assert bundle["fcfPerShare"] == (None if omit_ocf else round(155 / 195, 4))
    market = {"price": 10, "marketCap": 1950, "currency": "USD"}
    monkeypatch.setattr(sync, "fetch_market_metadata", lambda _: dict(market))
    monkeypatch.setattr(sync, "fetch_xbrl_fundamentals", lambda _: bundle)
    sync.HOLDINGS_FILE.write_text('{"XYZ":{"shares":"2"}}')
    path = sync_sandbox / "XYZ.json"
    sync.main()
    saved = json.loads(path.read_text())["market"]
    current = saved["lookthrough"]
    assert current == _extract(facts)
    assert current["dilutedShares"] == 195
    assert current["revenue"] == 1300 and current["operatingIncome"] == -10
    assert current["netIncome"] == 0
    if omit_ocf:
        assert current["operatingCashFlow"] is None and current["freeCashFlow"] is None
    assert not sync._apply_xbrl_fundamentals(saved, [], bundle)
    for replacement in (None, {}, dict(bundle, lookthrough=dict(current, dilutedShares=2000))):
        case = dict(saved)
        assert sync._apply_xbrl_fundamentals(case, [], replacement)
        assert "lookthrough" not in case
    market["currency"] = "CAD"
    sync.main()
    assert "lookthrough" not in json.loads(path.read_text())["market"]


def test_ambiguous_filings_and_unsupported_durations_are_not_admitted():
    facts = _facts()
    revenue = facts["facts"]["us-gaap"][REVENUE]["units"]["USD"]
    revenue.append(dict(revenue[-1], accn="other"))
    assert _extract(facts) is None
    revenue.pop()
    for extra in (
        {"form": "8-K"},
        {"accn": None},
        {"start": "2026-06-20"},
        {"form": "10-K"},
    ):
        revenue.append(dict(revenue[-1], **extra, val=999))
    assert _extract(facts)["revenue"] == 1300
    for block in facts["facts"]["us-gaap"].values():
        rows = next(iter(block["units"].values()))
        rows[2]["filed"] = "2027-01-01"
    assert _extract(facts, date(2027, 1, 15)) is None


def test_ambiguous_dilution_does_not_reuse_a_stale_alert():
    market = {"netShareChange3y": 0.10}
    sync._apply_xbrl_fundamentals(market, [], {})
    assert market["netShareChange3y"] == 0.10
    assert sync._apply_xbrl_fundamentals(market, [], {"netShareChange3y": None})
    assert "netShareChange3y" not in market
