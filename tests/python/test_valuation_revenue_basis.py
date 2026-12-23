"""Annual research can learn within, but never through, a revenue basis change."""

from datetime import date

import pytest

from scripts.analysis import valuation_drivers as model

GROSS = "RevenueFromContractWithCustomerIncludingAssessedTax"
NET = "RevenueFromContractWithCustomerExcludingAssessedTax"


def filings(tags):
    gaap = {}
    for i, tag in enumerate(tags):
        year = 2011 + i
        amounts = {
            tag: ("USD", (200 if tag == GROSS else 100) + i),
            "NetIncomeLoss": ("USD", 20),
            "EarningsPerShareDiluted": ("USD/shares", 2),
            "WeightedAverageNumberOfDilutedSharesOutstanding": ("shares", 10),
            "NetCashProvidedByUsedInOperatingActivities": ("USD", 25),
            "PaymentsToAcquirePropertyPlantAndEquipment": ("USD", 5),
            "ShareBasedCompensation": ("USD", 1),
        }
        for concept, (unit, amount) in amounts.items():
            points = gaap.setdefault(concept, {"units": {unit: []}})["units"][unit]
            points.append(
                {
                    "start": f"{year}-01-01",
                    "end": f"{year}-12-31",
                    "filed": f"{year+1}-02-01",
                    "accn": str(year),
                    "form": "10-K",
                    "val": amount,
                }
            )
    return {"facts": {"us-gaap": gaap}}


def test_tax_inclusive_fallback_uses_first_filing_and_existing_precedence():
    data = filings([GROSS] * 5)
    gaap = data["facts"]["us-gaap"]
    gross = gaap[GROSS]["units"]["USD"]
    gaap[NET] = {"units": {"USD": [gross[0] | {"val": 100}]}}
    gross.append(gross[1] | {"val": 999})
    gross.append(gross[2] | {"filed": "2014-03-01", "accn": "revision", "val": 998})
    rows = model.statements(data, date(2015, 2, 1), [])
    assert [(r["concepts"]["revenue"], r["revenue"]) for r in rows] == [
        (NET, 100),
        (GROSS, 202),
        (GROSS, 203),
    ]
    assert rows[1]["margin"] == pytest.approx(20 / 202)
    assert rows[1]["cashMargin"] == pytest.approx(20 / 202)


@pytest.mark.parametrize(
    "old,new", [(NET, GROSS), (GROSS, NET), ("SalesRevenueNet", GROSS), (GROSS, "Revenues")]
)
def test_basis_switch_starts_new_series_and_preserves_audit(old, new):
    data = filings([old] * 6 + [new] * 5)
    rows = model.statements(data, date(2022, 3, 1), [])
    assert len(rows) == 11
    before = model.replay(rows[:6])
    assert before["pending"]["trainingCount"] == 2
    for i in (7, 8, 9):
        report = model.replay(rows[:i])
        assert report["pending"] is None
        assert report["resolved"] == before["resolved"]
        assert report["currentBasisPairs"] == 0
        assert not report["meanAbsoluteError"]
    fresh = model.replay(rows[:10])
    assert fresh["pending"]["trainingCount"] == 0
    assert fresh["pending"]["adaptiveShare"] == 0
    after = model.replay(rows)
    assert after["basisBreaks"] == ["2017"]
    assert after["currentBasisPairs"] == 1
    assert after["pending"]["trainingCount"] == 1
    assert after["resolved"][:2] == before["resolved"]
    assert after["resolved"][-1]["source"] == "2020"
    assert after["meanAbsoluteError"] == model.replay(rows[6:])["meanAbsoluteError"]


def test_fiscal_gap_cannot_hide_change_in_basis():
    rows = model.statements(filings([NET] * 6 + [GROSS] * 5), date(2022, 3, 1), [])
    result = model.replay(rows[:6] + rows[7:])
    assert result["pending"]["trainingCount"] == 0
    assert result["basisBreaks"] == ["2018"]


def test_existing_revenue_priority_change_keeps_history():
    rows = model.statements(filings(["SalesRevenueNet"] * 5 + [NET] * 2), date(2022, 3, 1), [])
    result = model.replay(rows)
    assert result["basisBreaks"] == []
    assert result["pending"]["trainingCount"] == 3
