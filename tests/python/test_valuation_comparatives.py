"""Later disclosures can support a new estimate without rewriting historical results."""

from datetime import date, datetime, timezone

import pytest

from scripts.analysis import valuation_drivers as drivers
from scripts.analysis import valuation_forward as forward


def add(data, period, filing, *, shares=100, accession=None, skip=(), revenue=1000):
    for key, value in dict(
        shares=shares, revenue=revenue, income=100, eps=100 / shares, cash=90, capex=20, sbc=5
    ).items():
        if key in skip:
            continue
        concept = drivers.CONCEPTS[key][0]
        unit = {"eps": "USD/shares", "shares": "shares"}.get(key, "USD")
        points = data["facts"]["us-gaap"].setdefault(concept, {"units": {unit: []}})["units"][unit]
        points.append(
            dict(
                start=f"{period}-01-01",
                end=f"{period}-12-31",
                filed=f"{filing}-02-01",
                accn=accession or f"K{filing}",
                form="10-K",
                val=value,
            )
        )


def sample():
    data = {"facts": {"us-gaap": {}}}
    for year in (2021, 2022):
        add(data, year, year + 1, skip=("shares",))
        add(data, year, 2024)
    add(data, 2023, 2024)
    add(data, 2024, 2025)
    return data


def research(data, on="2025-02-02"):
    return drivers.research("TEST", data, date.fromisoformat(on))


def test_current_only_forecast_without_backfilled_training(tmp_path):
    data = sample()
    assert research(data, "2025-01-31")["pending"] is None
    item = research(data)
    assert item["status"] == "available"
    assert len(item["statements"]) == 2
    assert item["resolved"] == [] and item["currentBasisPairs"] == 0
    point = item["pending"]
    assert point["trainingCount"] == 0 and point["guardedEps"] == point["flatEps"]
    assert point["origin"] == "2025-02-01"
    assert [r["accession"] for r in point["comparativeWindow"]] == ["K2024"] * 3 + ["K2025"]
    assert point["adaptive"]["ownerCashPerShare"] == pytest.approx(0.65)
    stamp = datetime(2025, 2, 2, tzinfo=timezone.utc)

    def advance(now):
        return forward.advance(
            tmp_path,
            {
                "asOf": now.date().isoformat(),
                "issuers": {"TEST": research(data, now.date().isoformat())},
            },
            now,
        )

    assert advance(stamp)["pending"] == 1
    original = next(iter(forward._origins(tmp_path).values()))
    assert original["snapshot"]["point"] == point
    add(data, 2025, 2026)
    assert advance(stamp.replace(year=2026))["scored"] == 1
    assert forward._origins(tmp_path)[forward._key("TEST", "2024-12-31")] == original
    assert research(data, "2026-02-02")["resolved"] == []


def test_missing_year_in_middle_and_precedence():
    data = {"facts": {"us-gaap": {}}}
    for year in (2021, 2022, 2024):
        add(data, year, year + 1)
    add(data, 2022, 2025, revenue=999)
    add(data, 2023, 2025)
    item = research(data)
    assert item["pending"]["comparativeWindow"][1]["revenue"] == 1000
    assert item["pending"]["comparativeWindow"][2]["filed"] == "2025-02-01"
    add(data, 2023, 2024)
    primary = research(data)
    assert len(primary["statements"]) == 4
    assert primary["pending"] == drivers.replay(primary["statements"])["pending"]
    assert "comparativeWindow" not in primary["pending"]


@pytest.mark.parametrize(
    "failure", ["orphan", "conflict", "mixed", "split", "future", "gap", "wrong units"]
)
def test_refuse_unsafe_comparatives(failure):
    data = sample()
    gaap = data["facts"]["us-gaap"]
    shares = gaap[drivers.CONCEPTS["shares"][0]]["units"]["shares"]
    if failure == "orphan":
        for series in gaap.values():
            for row in next(iter(series["units"].values())):
                if row["accn"] == "K2024" and row["start"] == "2021-01-01":
                    row["accn"] = "other"
    if failure == "conflict":
        shares.append(shares[0] | {"val": 101})
    if failure == "mixed":
        shares[0]["accn"] = "different"
    if failure == "split":
        shares[0]["val"] = 10
        gaap["EarningsPerShareDiluted"]["units"]["USD/shares"][1]["val"] = 10
    if failure == "future":
        shares[0]["filed"] = "2026-02-01"
    if failure == "gap":
        for series in gaap.values():
            for row in next(iter(series["units"].values())):
                if row["start"] == "2021-01-01":
                    row["end"] = "2021-12-30"
    if failure == "wrong units":
        gaap[drivers.CONCEPTS["shares"][0]]["units"]["USD"] = [shares.pop(0)]
    assert research(data)["pending"] is None


def test_stale_anchor_and_late_correction_cannot_replace_first_result():
    data = sample()
    assert research(data, "2026-04-01")["status"] == "stale"
    before = research(data)
    add(data, 2022, 2026, revenue=999)
    assert research(data) == before


def test_later_conflicting_shares_block_even_when_intermediate_year_agrees():
    data = sample()
    add(data, 2022, 2025, shares=100000)
    assert research(data)["pending"] is None


def test_disclosed_split_keeps_comparative_window_consistent(monkeypatch):
    data = sample()
    gaap = data["facts"]["us-gaap"]
    gaap["WeightedAverageNumberOfDilutedSharesOutstanding"]["units"]["shares"][-1]["val"] = 1000
    gaap["EarningsPerShareDiluted"]["units"]["USD/shares"][-1]["val"] = 0.1
    add(data, 2022, 2025, shares=1000)
    assert research(data)["pending"] is None
    monkeypatch.setattr(drivers.sec, "_split_events", lambda _: [(date(2024, 7, 1), 10)])
    window = research(data)["pending"]["comparativeWindow"]
    assert all(r["shares"] == 1000 and r["eps"] == 0.1 for r in window)


def test_comparative_cannot_bridge_revenue_basis_change(monkeypatch):
    data = sample()
    gross = "RevenueFromContractWithCustomerIncludingAssessedTax"
    monkeypatch.setitem(drivers.CONCEPTS, "revenue", (*drivers.CONCEPTS["revenue"], gross))
    gaap = data["facts"]["us-gaap"]
    revenue = gaap[drivers.CONCEPTS["revenue"][0]]["units"]["USD"]
    gaap[gross] = {"units": {"USD": [revenue.pop(1)]}}
    assert research(data)["pending"] is None


def test_incomplete_earlier_comparative_does_not_hide_later_complete_disclosure():
    data = {"facts": {"us-gaap": {}}}
    for year in (2022, 2023, 2024):
        add(data, year, year + 1)
    add(data, 2021, 2023, skip=("shares",))
    before = research(data)
    assert before["pending"] is None
    add(data, 2021, 2024)
    item = research(data)
    assert item["statements"] == before["statements"]
    assert item["pending"]["comparativeWindow"][0]["accession"] == "K2024"
    assert item["resolved"] == before["resolved"] == []


def dual_revenue():
    data = {"facts": {"us-gaap": {}}}
    for year in range(2021, 2025):
        add(data, year, year + 1)
    add(data, 2021, 2023)
    g = data["facts"]["us-gaap"]
    net = g[drivers.CONCEPTS["revenue"][0]]["units"]["USD"]
    g[drivers.TAX_INCLUSIVE_REVENUE] = {"units": {"USD": [net.pop(0), net[-1].copy()]}}
    return data


def test_dual_tagged_comparative_is_only_used_prospectively():
    data = dual_revenue()
    assert research(data, "2025-01-31")["pending"] is None
    item = research(data)
    point = item["pending"]
    assert item["status"] == "available"
    assert point["origin"] == "2025-02-01" and point["trainingCount"] == 0
    assert point["guardedEps"] == point["flatEps"]
    first = point["comparativeWindow"][0]
    assert first["accession"] == "K2023" and first["originalAccession"] == "K2022"
    assert first["concepts"]["revenue"] == drivers.CONCEPTS["revenue"][0]
    assert item["statements"][0]["concepts"]["revenue"] == drivers.TAX_INCLUSIVE_REVENUE
    assert item["basisBreaks"] == ["K2023"] and item["resolved"] == []
    assert drivers.replay(item["statements"])["pending"] is None


@pytest.mark.parametrize(
    "case", ["absent", "different", "restated", "ambiguous", "later", "foreign", "income", "date"]
)
def test_dual_revenue_requires_matching_disclosures(case):
    data = dual_revenue()
    g = data["facts"]["us-gaap"]
    gross = g[drivers.TAX_INCLUSIVE_REVENUE]["units"]["USD"]
    if case == "absent":
        gross.pop()
    if case == "different":
        gross[-1]["val"] += 1
    if case == "restated":
        gross[0]["val"] += 1
    if case == "ambiguous":
        gross.append(gross[-1] | {"val": 900})
    if case == "later":
        add(data, 2021, 2024, revenue=999)
    if case == "foreign":
        gross[-1]["accn"] = "other"
    if case == "income":
        g[drivers.CONCEPTS["income"][0]]["units"]["USD"][-1]["val"] = 101
    if case == "date":
        gross[-1]["filed"] = "2026-01-01"
    assert research(data)["pending"] is None


def test_dual_tag_does_not_displace_an_existing_gross_comparative_window():
    data = dual_revenue()
    g = data["facts"]["us-gaap"]
    net = g[drivers.CONCEPTS["revenue"][0]]["units"]["USD"]
    gross = g[drivers.TAX_INCLUSIVE_REVENUE]["units"]["USD"]
    gross.extend(net[:3])
    del net[:3]
    shares = g[drivers.CONCEPTS["shares"][0]]["units"]["shares"]
    shares[:] = [f for f in shares if f["accn"] != "K2024"]
    add(data, 2023, 2025)
    gross.append(net.pop())
    point = research(data)["pending"]
    assert point["comparativeWindow"][0]["accession"] == "K2022"
    assert all(drivers.attribution.includes_tax(r) for r in point["comparativeWindow"])


def test_dual_tags_cannot_erase_original_share_conflict():
    data = dual_revenue()
    add(data, 2020, 2021)
    add(data, 2020, 2022, shares=50)
    item = research(data)
    assert item["statements"][1]["comparativeMismatch"]
    assert item["pending"] is None
