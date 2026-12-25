"""Private loss underwriting on synthetic cash flows."""

from copy import deepcopy

import pytest

from scripts.analysis import loss_underwriting as lu


def plan():
    years = [
        dict(
            year=2026 + i,
            segments={"fleet": dict(units=10, price=10)},
            margin=-0.1 if i == 1 else 0.5,
            opex=20,
            sbc=4,
            da=5,
            warrants=2,
            tax=0.2,
            capex=7,
            deltaWC=1,
            employeeShares=1,
            customerShares=2,
            equityLimit=50,
            issuePrice=5,
            creditLimit=0,
            coupon=0.1,
        )
        for i in range(1, 8)
    ]
    c = dict(years=years, terminal=dict(ownerMargin=0.2, growth=0.02, roic=0.10), wipeout=False)
    cases = {k: dict(deepcopy(c), prob=p) for k, p in zip(lu.CASES, [0.25, 0.5, 0.25], strict=True)}
    cases["bear"]["wipeout"] = True
    return dict(
        symbol="ABC",
        baseYear=2026,
        drivers=["fleet"],
        cash=20,
        shares=10,
        floor=10,
        rate=0.12,
        cases=cases,
        mode="dilution",
    )


def test_recovery(tmp_path):
    p = plan()
    f = tmp_path / "record.json"
    lu.freeze(p, f)
    with pytest.raises(FileExistsError):
        lu.freeze(p, f)
    out = lu.evaluate(p, 0.12)
    assert out["holds"] and out["cases"]["bear"]["pv"] == 0
    base = out["cases"]["base"]
    first = base["rows"][0]
    assert (first["ebit"], first["ocf"], first["fcf"]) == (-30, -20, -27)
    assert base["funding"] == 17 and first["shares"] == 16.4
    expected = (10 + 6 * 27 + 20 * 1.02 * 0.8 / 0.10) / (10 + 7 * 3 + 17 / 5)
    assert base["exitPS"] == pytest.approx(expected)
    assert out["weightedPV"] == pytest.approx(0.75 * expected / 1.12**7)
    assert lu.reverse(p, out["weightedPV"]) == pytest.approx(0.12)
    assert lu.reverse(p, 1e12) is None


def test_failure():
    p = plan()
    p["cases"]["base"]["years"][0]["equityLimit"] = 16
    c = lu.evaluate(p, 0.12)["cases"]["base"]
    assert len(c["rows"]) == 1 and c["rows"][0]["failed"]
    assert c["pv"] == c["funding"] == 0


def test_replacement():
    p = plan()
    p["mode"] = "replacement"
    with pytest.raises(ValueError, match="duplicate"):
        lu.evaluate(p, 0.12)
    for c in p["cases"].values():
        for y in c["years"]:
            y["employeeShares"] = 0
    assert lu.evaluate(p, 0.12)["cases"]["base"]["funding"] == 21
    p["mode"] = "dilution"
    with pytest.raises(ValueError, match="missing"):
        lu.evaluate(p, 0.12)


@pytest.mark.parametrize(
    "field,value", [("year", 2025), ("segments", {}), ("issuePrice", 0), ("capex", -1)]
)
def test_bad_year(field, value):
    p = plan()
    p["cases"]["base"]["years"][0][field] = value
    with pytest.raises(ValueError):
        lu.evaluate(p, 0.12)


def test_bad_exit():
    p = plan()
    p["cases"]["bull"]["years"][-1]["margin"] = -0.1
    with pytest.raises(ValueError, match="profit"):
        lu.evaluate(p, 0.12)


def test_credit_roll():
    p = plan()
    years = p["cases"]["base"]["years"]
    years[0]["creditLimit"] = 10
    a, b, *_ = lu.evaluate(p, 0.12)["cases"]["base"]["rows"]
    assert (a["raised"], a["debt"], b["interest"], b["debt"]) == (7, 10, 1, 0)
    assert b["cash"] == pytest.approx(26.2)
    years[-1].update(capex=200, creditLimit=200)
    with pytest.raises(ValueError, match="repay"):
        lu.evaluate(p, 0.12)


def test_roundoff_and_genuine_shortfall():
    p = plan()
    c = p["cases"]["base"]
    c["years"][0].update(capex=12.2, equityLimit=22.2)
    c["years"][-1]["margin"] = 0.27
    c["terminal"]["ownerMargin"] = 0.056
    assert lu.evaluate(p, 0.12)["cases"]["base"]["funding"] == 22.2
    c["years"][0]["equityLimit"] = 22.19
    assert lu.evaluate(p, 0.12)["cases"]["base"]["pv"] == 0


def test_reverse_excludes_failed_growth():
    p = plan()
    c = p["cases"]["base"]
    c["years"][0]["equityLimit"] = 0
    c["terminal"]["growth"] = 0.25
    assert lu.reverse(p, lu.evaluate(p, 0.12)["weightedPV"]) == pytest.approx(0.12)


def test_warrant_reconciliation():
    p = plan()
    c = p["cases"]["base"]
    for y in c["years"]:
        y["customerShares"] = 0
    with pytest.raises(ValueError, match="warrants"):
        lu.evaluate(p, 0.12)
    c["alreadyIssued"] = True
    assert lu.evaluate(p, 0.12)["cases"]["base"]["pv"] > 0
