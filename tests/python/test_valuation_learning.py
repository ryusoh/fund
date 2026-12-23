from datetime import date, datetime
from types import SimpleNamespace

import pytest

from scripts.analysis import sync_configs
from scripts.analysis import valuation_learning as model
from scripts.analysis import valuation_outcomes as outcomes


def snapshot():
    symbols = ["A", "B", "C", "GOOG", "GOOGL", "VT", "DROP", "MISS", "SMALL"]
    rows = [
        {
            "symbol": s,
            "metrics": dict(
                forwardPE=i + 1,
                operatingMargins=0.5,
                fcfYield=None if i == 0 else -i / 10,
                revenueGrowth=i / 10,
                enterpriseToEbitda=i,
            ),
        }
        for i, s in enumerate(symbols)
    ]
    rows[-2]["metrics"]["forwardPE"] = -1
    return dict(
        registeredAt="2024-01-01T00:00:00+00:00",
        screen={"candidates": rows},
        signals={
            s: dict(
                group="small" if s == "SMALL" else "g",
                bucket="REJECT" if s == "DROP" else "PASS",
                forecast=None,
            )
            for s in symbols
        },
    )


def test_comparable_universe_and_neutral_missing():
    plan = model.plan(snapshot(), [], 25)
    assert set(plan["rows"]) == {"A", "B", "C", "GOOG"}
    assert set(plan["excluded"]) == {"VT", "DROP", "GOOGL", "SMALL", "MISS"}
    a = plan["rows"]["A"]
    assert a["scores"]["cash"] == a["scores"]["margin"] == 0
    assert plan["coverage"]["cash"] == 3
    for key in a["allocation"]:
        weights = [r["allocation"][key] for r in plan["rows"].values()]
        assert sum(weights) == pytest.approx(1)
        assert min(weights) > 0 and max(weights) < 0.5
    with pytest.raises(ValueError, match="cost"):
        model.plan(snapshot(), [], float("nan"))


def test_costs_and_rank_ic():
    plan = model.plan(snapshot(), [], 25)
    rets = dict(A=0.4, B=0.2, C=0.0, GOOG=-1, VT=0.1)
    result = model.evaluate(plan, rets)
    assert result["ic"]["earnings"] == pytest.approx(1)
    assert result["ic"]["growth"] == pytest.approx(-1)
    assert result["ic"]["scenario"] is None
    equal = result["portfolios"]["equal"]
    assert equal["net"] == pytest.approx(-0.1025)
    assert equal["doubleCostExcess"] == pytest.approx(-0.205)
    with pytest.raises(ValueError, match="paired"):
        model.evaluate(plan, {"VT": 0.5})
    with pytest.raises(ValueError, match="Invalid"):
        model.evaluate(plan, rets | {"A": -1.1})


def period(year):
    data = model.evaluate(
        model.plan(snapshot(), [], 25), dict(A=0.4, B=0.2, C=0.0, GOOG=-1, VT=0.1)
    )
    return dict(
        version=model.VERSION,
        planDigest=str(year),
        months=12,
        observed=f"{year+1}-01-03",
        start=f"{year}-01-01",
        end=f"{year+1}-01-01",
        **data,
    )


def test_learning_purges_overlap_and_delayed_outcomes():
    a = period(2020)
    late = period(2022) | {"observed": "2024-01-01"}
    history = [period(2023), a, period(2021), late, period(2018) | {"version": "obsolete"}]
    plan = model.plan(snapshot(), history, 25)
    assert plan["training"] == ["2020"]
    assert plan["weights"]["earnings"] > plan["weights"]["margin"] > plan["weights"]["growth"]
    assert sum(plan["weights"].values()) == pytest.approx(1)
    assert plan["rows"]["A"]["scores"]["adaptive"] > plan["rows"]["A"]["scores"]["static"]
    assert model.assessment(history, date(2024, 1, 1))["status"] == "collecting"
    mature = [period(y) for y in range(2010, 2020, 2)]
    assert model.assessment(mature, date(2024, 1, 1))["status"] == "retain control"
    for row in mature:
        row["portfolios"]["adaptive"].update(net=1, doubleCostExcess=0.5)
    review = model.assessment(mature, date(2024, 1, 1))
    assert review["status"] == "review" and review["livePromotion"] is False


def test_sessions_and_missing_data():
    start = date(2024, 1, 2)
    end = date(2024, 4, 2)
    today = date(2024, 4, 4)
    plan = model.plan(snapshot(), [], 25)
    levels = {start: 10, end: 11}

    def settle(provider, as_of=today):
        return outcomes.settle(plan, "hash", 3, as_of, provider)

    with pytest.raises(ValueError, match="before 2022"):
        outcomes._session(date(2021, 1, 1))
    assert settle(None, date(2024, 2, 1))["status"] == "pending"
    assert settle(lambda *_: levels, end)["status"] == "pending"
    result = settle(lambda *_: levels)
    assert result["start"] == str(start) and result["end"] == str(end)
    assert result["benchmark"] == pytest.approx(0.1)
    assert settle(lambda s, *_: levels if s != "A" else {start: 10})["missing"] == ["A"]
    with pytest.raises(ValueError, match="Gap"):
        settle(lambda *_: {})
    with pytest.raises(ValueError, match="verified USD"):
        settle(lambda *_: 1 / 0)
    with pytest.raises(ValueError, match="Unregistered"):
        outcomes.settle(plan, "hash", 5, today, None)
    assert outcomes.anniversary(date(2024, 2, 29), 12) == date(2025, 2, 28)


def test_adjusted_metadata_and_end_exclusive(monkeypatch):
    start = date(2024, 1, 3)

    def history(**kwargs):
        assert kwargs["end"] == "2024-01-04" and kwargs["auto_adjust"] is False
        return {"Adj Close": {datetime(2024, 1, 3): ticker.price}}

    ticker = SimpleNamespace(
        history=history, history_metadata=dict(currency="USD", symbol="VT"), price=10
    )
    monkeypatch.setattr(sync_configs, "yf", SimpleNamespace(Ticker=lambda _: ticker))
    assert outcomes.adjusted("VT", start, start) == {start: 10}
    ticker.price = float("nan")
    with pytest.raises(ValueError, match="observation"):
        outcomes.adjusted("VT", start, start)
    with pytest.raises(ValueError, match="currency"):
        outcomes.adjusted("OTHER", start, start)


@pytest.mark.parametrize("missing", [date(2024, 1, 2), date(2024, 4, 2)])
def test_missing_vt_close_cannot_shift_a_cohort(missing):
    plan = model.plan(snapshot(), [], 25)
    levels = {
        date(2024, 1, 2): 10,
        date(2024, 1, 3): 11,
        date(2024, 4, 2): 12,
        date(2024, 4, 3): 13,
    }
    del levels[missing]

    def provider(symbol, *args):
        assert symbol == "VT"
        return levels

    with pytest.raises(ValueError, match=missing.isoformat()):
        outcomes.settle(plan, "digest", 3, date(2024, 4, 4), provider)


@pytest.mark.parametrize(
    "target,expected",
    [
        ("2024-03-29", "2024-04-01"),
        ("2025-01-09", "2025-01-10"),
        ("2026-07-03", "2026-07-06"),
        ("2026-12-24", "2026-12-24"),
        ("2026-12-25", "2026-12-28"),
        ("2027-06-18", "2027-06-21"),
        ("2027-12-31", "2027-12-31"),
        ("2028-01-01", "2028-01-03"),
    ],
)
def test_exchange_sessions(target, expected):
    assert outcomes._session(date.fromisoformat(target)) == date.fromisoformat(expected)


def test_close_must_be_complete_before_reading_prices():
    plan = model.plan(snapshot() | {"registeredAt": "2026-12-24T17:00:00+00:00"}, [], 25)

    def provider(symbol, start, end):
        assert start == date(2026, 12, 28) and end == date(2027, 3, 29)
        return {start: 10, end: 11}

    assert outcomes.settle(plan, "digest", 3, date(2027, 3, 29), None) == {"status": "pending"}
    result = outcomes.settle(plan, "digest", 3, date(2027, 3, 30), provider)
    assert result["start"] == "2026-12-28" and result["end"] == "2027-03-29"
