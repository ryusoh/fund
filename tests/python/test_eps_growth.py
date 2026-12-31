"""Frozen pair, shadow scenarios and first-filing scoring."""

from datetime import date

import pytest

from scripts.analysis import eps_growth as growth
from scripts.analysis import eps_shadow as shadow
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis.eps_reinvestment import blend
from scripts.analysis.valuation_drivers import _capital
from scripts.analysis.valuation_scorecard import freeze
from tests.python.test_eps_shadow import DAY, setup_case, statements
from tests.python.test_parameter_scores import filings


def test_pair_limits_and_fallback():
    assert growth.bounded(1, 2) == 0.3
    assert growth.bounded(3, 1) == -0.15
    for v in [0, -1, True, float("inf")]:
        with pytest.raises(ValueError):
            growth.bounded(v, 1)
    quote = dict(benchmark=1, provider="one", asOf="2025-03-01")
    for change in [
        dict(provider="two"),
        dict(asOf="2025-02-28"),
        dict(gap="stale"),
        dict(benchmark=0),
    ]:
        assert "gap" in growth.policy([quote, quote | change], [])
    assert growth.policy([quote, quote], [])["shadow"]["gap"]
    settings, cfg, proposal = setup_case()
    cfg["market"]["consensus"]["fy0"]["epsAvg"] = -1
    ref = anchors.prepare(cfg, settings, statements(), DAY)
    result = anchors.audit(ref, cfg, proposal)
    assert result["growthComparison"] == []
    assert [p["source"] for p in result["epsPolicy"][2:]] == ["operating"] * 3


def test_expansion_evidence():
    tags = {
        "Assets": 100,
        "CashAndCashEquivalentsAtCarryingValue": 10,
        "LiabilitiesCurrent": 30,
        "LongTermDebtCurrent": 5,
        "ShortTermBorrowings": 2,
        "RevenueRemainingPerformanceObligation": 35,
    }
    f = dict(end="2024-12-31", filed="2025-02-01", accn="a")
    data = {
        k: dict(units=dict(USD=[dict(f, val=n), dict(f, accn="b", val=300)]))
        for k, n in tags.items()
    }
    assert _capital(data, *f.values()) == dict(
        investedCapital=67, remainingPerformanceObligation=35
    )
    data["Assets"]["units"]["USD"].append(dict(f, val=200))
    assert "investedCapital" not in _capital(data, *f.values())


def test_shadow_never_changes_default():
    rows = [dict(revenue=x, operatingMargin=0.2) for x in (100, 120, 144, 180)]
    quote = dict(benchmark=1, provider="one", asOf="2025-03-01")
    assert "gap" in growth._shadow(0.05, rows)
    assert "gap" in growth._shadow(0.05, rows[1:])
    rows[0]["investedCapital"] = 80
    rows[-1]["investedCapital"] = 100
    plan = growth.policy([quote, dict(quote, benchmark=1.05)], rows)
    assert plan["growth"] == pytest.approx(0.05)
    assert plan["shadow"]["growth"] == pytest.approx(0.10)
    rows[-1]["investedCapital"] = 400
    assert "gap" in growth._shadow(0.05, rows)
    rows[-1]["remainingPerformanceObligation"] = 10
    assert growth._shadow(0.05, rows)["rule"] == "bounded"
    rows[-1]["remainingPerformanceObligation"] = 100
    assert growth._shadow(0.05, rows)["rule"] == "expansion"
    assert growth._shadow(-0.05, rows)["rule"] == "temporary"
    rows[-1].update(revenue=146, operatingMargin=0.30)
    assert growth._shadow(0.15, rows)["rule"] == "peak"
    rows[-1].update(revenue=110, operatingMargin=None)
    assert "gap" in growth._shadow(0.1, rows)
    rows[1]["revenue"] = 102
    assert growth._shadow(0.25, rows)["rule"] == "rebound"


def test_dated_calibration_settlement_and_splits(tmp_path, monkeypatch):
    settings, cfg, proposal = setup_case()
    ref = anchors.prepare(cfg, settings, filings(), DAY)
    ref["epsResiduals"] = {"3": [-0.2] * 15 + [0.5] * 15}
    record = anchors.audit(ref, cfg, proposal)
    run = tmp_path / "ABC" / str(DAY)
    freeze(run / "forecast.json", record)
    row = record["growthComparison"][0]
    assert row["benchmark"] == pytest.approx(2.1**2 / 1.8)
    assert row["interval"]["bear"] == pytest.approx(row["benchmark"] - 0.42)
    assert row["interval"]["bull"] == pytest.approx(row["benchmark"] + 1.05)
    assert record["growthComparison"][1]["interval"]["gap"]
    assert growth.interval([1] * 29, 1, 1)["issuers"] == 29
    assert growth.interval([1] * 30, 1, 1)["bear"] == 1
    assert growth.interval([-1] * 30, 1, 1)["bull"] == 1
    day = date(2030, 3, 1)
    panel = {"ABC": {"statements": filings()}}
    with monkeypatch.context() as m:
        m.setattr(shadow.sec, "_split_events", lambda s: [(date(2027, 1, 2), 2)])
        assert (
            shadow.advance(tmp_path, panel, day)["rows"][2]["status"] == "split since registration"
        )
    assert shadow.residuals(tmp_path, "XYZ", day)["3"] == []
    stats = shadow.advance(tmp_path, panel, day)
    y3 = stats["results"]["Y3.gaap"]
    assert y3["fundamental"]["pairs"] == 1
    assert y3["reinvestment"]["pairs"] == 1
    assert row["reinvestment"] == record["epsPolicy"][2]["defaultEps"]
    assert y3["reinvestment"]["reinvestment"]["mae"] == pytest.approx(
        abs(row["reinvestment"] - 2.5)
    )
    assert y3["interval"] == dict(pairs=1, above=0, below=0, covered=1)
    assert stats["results"]["Y5.gaap"]["interval"] == {"pairs": 0}
    assert shadow.residuals(tmp_path, "XYZ", day)["3"] == []
    assert shadow.residuals(tmp_path, "ABC", date(2031, 1, 1))["3"] == []
    assert shadow.residuals(tmp_path, "XYZ", date(2031, 1, 1))["3"] == pytest.approx(
        [(2.5 - row["benchmark"]) / 2.1]
    )
    assert not shadow.outstanding(tmp_path)


def test_funded_growth_and_per_share_bridge():
    # Flat margins, 10% share issuance and capped funding support. The median
    # sales input lies between recent growth and long-run growth.
    rows = [
        dict(
            end=str(i),
            revenue=sales,
            operatingIncome=sales / 5,
            shares=110,
            priorShares=100,
            investedCapital=50 + i * 5,
        )
        for i, sales in enumerate([100, 130, 156, 171.6])
    ]
    result = blend(0.3, rows)
    capacity = 15 / (0.79 * (20 + 26 + 31.2)) * 0.6
    assert result["funding"]["capacity"] == pytest.approx(capacity)
    assert result["supportedSales"] == pytest.approx((171.6 / 130) ** 0.5 - 1)
    assert result["dilution"] == pytest.approx(0.1)
    assert result["shareYears"] == 3 and result["incrementalMargin"] == pytest.approx(0.2)
    expected = (1.3 * (171.6 / 130) ** 0.5 / 1.1) ** 0.5
    assert result["factors"] == pytest.approx([expected**j for j in (1, 2, 3)])
    assert blend(0.3, rows, capital=rows[:-1])["funding"] == {}
    rows[1]["operatingIncome"] = -1
    assert blend(0.3, rows)["funding"] == {}
    rows[-1]["investedCapital"] = 0
    assert blend(0.3, rows)["funding"] == {}


def test_financial_and_short_history_fallback_and_legacy_targets():
    settings, cfg, proposal = setup_case()
    for exception in (dict(financial=True), dict(sector="Financial Services"), dict(sic=6798)):
        ref = anchors.prepare(cfg, settings | exception, statements(), DAY)
        record = anchors.audit(ref, cfg, proposal)
        assert ref["epsGrowth"]["reinvestment"]["gap"] == "financial issuer"
        assert [p["source"] for p in record["epsPolicy"][2:]] == ["bounded"] * 3
        assert "epsTarget.5" in anchors.review(record, {}, DAY)
    quote = dict(benchmark=2, provider="same", asOf="2025-03-01")
    plan = growth.policy([quote, dict(quote, benchmark=3)], [dict(revenue=1)])
    assert plan["source"] == "bounded" and plan["reinvestment"]["gap"] == "short history"
    assert growth.default(plan, 5)[0] == pytest.approx(6.591)
    assert growth.default(dict(anchor=3, growth=0.3), 5) == growth.default(plan, 5)


def test_operating_conversion_uses_fy2_as_origin_and_limits_margin():
    rows = [dict(revenue=100, operatingMargin=0.01), dict(revenue=120, operatingMargin=0.10)]
    result = blend(-0.15, rows)
    assert result["funding"] == {} and result["shareYears"] == 0
    assert result["incrementalMargin"] == pytest.approx(0.325)
    # The margin cap binds in both FY2 and FY3, so growth is sales growth.
    assert result["operatingFactors"] == pytest.approx([1.2**j for j in (1, 2, 3)])
    assert result["factors"][0] == pytest.approx((0.85 * 1.2) ** 0.5)
    assert blend(0.3, [dict(revenue=500), *rows])["supportedSales"] == -0.15
