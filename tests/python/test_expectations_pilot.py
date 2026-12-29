"""Financial invariants of the isolated expectations pilot."""

from copy import deepcopy
from math import exp

import pytest

from scripts.analysis import expectations_pilot as ep

MARKET = dict(signal="2020-06-30", rateDelta=-1, credit=0.02)


def sample():
    reports = [
        dict(end=f"{y}-03-31", filed=f"{y}-04-20", annual="a", accession="q", sales=s, op=o, eps=2)
        for y, s, o in [(2020, 132, 22), (2019, 110, 11), (2018, 100, 10)]
    ]
    return [
        dict(
            symbol=str(i),
            group="test",
            price=p,
            reference=25,
            refDate="2020-06-26",
            close=MARKET["signal"],
            reports=deepcopy(reports),
            momentum=i / 10,
        )
        for i, p in enumerate([20, 30, 40, 50, 60])
    ]


def test_accounting_peers_and_ties():
    data = sample()
    results = ep.form(data, MARKET)
    r = results[0]
    assert r["eps"] == 2
    assert r["salesChange"] == pytest.approx(0.1)
    assert r["marginChange"] == pytest.approx(1 / 15)
    assert r["forecast"] == pytest.approx(2 * (1 + 0.15 + 1 / 3))
    assert r["required"] == pytest.approx(1.12 * (10 / 25) ** 0.2 - 1)
    assert r["sector"] == pytest.approx(22.5 / 10 - 1)
    assert r["regimePE"] == pytest.approx(25 * (10 / 22.5) ** 0.2)
    assert r["acceleration"] == 0.5
    assert ep.select(results, "combined") == ["0"]
    assert ep.select(results, "acceleration", 0.4) == ["0", "1"]
    assert ep.form(data[:2], MARKET) == []
    assert ep.form(data, dict(MARKET, credit=-0.01))[0]["regimePE"] == 25
    assert ep.rank_ic(results, "momentum", "reference") == pytest.approx(-1)
    assert ep.rank_ic(results, "momentum", "acceleration") is None
    data[0]["price"] = 1
    assert ep.form(data, MARKET)[0]["regimePE"] == pytest.approx(25 * exp(-0.2))


def test_consensus_target_and_vintage():
    data = sample()
    for r in data:
        estimate = dict(
            target="2021-06-30",
            published="2020-06-26",
            basis=ep.BASIS,
            source="snapshot",
            eps=2.5,
            shareBasis="split1",
        )
        r.update(
            estimate=estimate,
            previous=dict(estimate, published="2020-03-26", eps=2),
            shareBasis="split1",
            fiscalForecast=dict(estimate, eps=3),
        )
    r = ep.form(data, MARKET)[0]
    assert r["variant"] == pytest.approx(0.2)
    assert r["revision"] == 0.25
    assert "full" in r
    data[4]["fiscalForecast"]["published"] = "2020-07-01"
    independent = ep.form(data, MARKET)[4]
    assert independent["revision"] == 0.25 and "variant" not in independent
    data[0]["previous"]["target"] = "2022-06-30"
    data[1]["estimate"]["basis"] = "normalized"
    data[2]["estimate"]["published"] = "2020-06-30"
    data[3]["estimate"]["shareBasis"] = "split2"
    data[4]["previous"]["published"] = "2020-06-23"
    limited = ep.form(data, MARKET)
    assert "variant" in limited[0] and "revision" not in limited[0]
    assert all("variant" not in r for r in limited[1:4])
    assert all("full" not in r and "revision" not in r for r in limited)
    with pytest.raises(ValueError):
        ep.select(limited, "variant")


@pytest.mark.parametrize(
    "changes",
    [
        dict(price=0),
        dict(momentum=float("nan")),
        dict(reference=True),
        dict(refDate="2020-07-01"),
        dict(close="2020-06-29"),
        dict(symbol="1"),
    ],
)
def test_bad_row(changes):
    rows = sample()
    rows[0].update(changes)
    with pytest.raises(ValueError):
        ep.form(rows, MARKET)


@pytest.mark.parametrize(
    "changes", [dict(filed="2020-06-30"), dict(end="2019-10-31"), dict(accession=""), dict(eps=0)]
)
def test_bad_report(changes):
    rows = sample()
    rows[0]["reports"][0].update(changes)
    with pytest.raises(ValueError):
        ep.form(rows, MARKET)


def test_overlapping_baskets_net_costs_and_drift():
    result = ep.simulate([["a"], ["b"]], [{"a": 2}, {"a": 1, "b": 0.5}, {"b": 1}], [0] * 3, 2, 10)
    assert result["path"] == pytest.approx(
        [2 * 0.999 - 1, 0.75 * 0.999 - 1, (1 - 4 / 3 * 0.001) * 0.999 - 1]
    )
    assert result["turnover"] == pytest.approx((1 + 1 + 4 / 3 + 1) * 2)
    assert result["drawdown"] == pytest.approx(0.75 * 0.999 * (1 - 4 / 3 * 0.001) * 0.999 - 1)
    assert result["sharpe"] > 0
    static = ep.simulate([["a", "b"]], [{"a": 2, "b": 1}, {"a": 1, "b": 2}], [0, 0], 2, 0)
    assert static["path"] == pytest.approx([0.5, 1 / 3])
    assert static["turnover"] == 6
    assert static["cagr"] == pytest.approx(2**6 - 1)
    assert ep.simulate([["a"]] * 2, [{"a": 1}] * 2, [0] * 2, 1, 0)["sharpe"] is None


def test_reject_incomplete_or_impossible_trades():
    for picks, path, h, fee in [
        ([["a"]], [{}, {}], 2, 10),
        ([[]], [{}, {}], 2, 10),
        ([["a"]], [{"a": 1}] * 2, 1, 10),
        ([["a"], ["b"]], [{"a": 1}, {"b": 1}], 1, 6000),
    ]:
        with pytest.raises(ValueError):
            ep.simulate(picks, path, [0, 0], h, fee)


def test_only_prior_internal_forecast_qualifies():
    rows = sample()
    for r in rows:
        base = dict(
            target="2021-06-30",
            published="2020-06-25",
            basis=ep.BASIS,
            source="archive",
            eps=2,
            shareBasis="one",
        )
        r.update(
            shareBasis="one",
            estimate=base,
            fiscalForecast=dict(base, eps=3, published=MARKET["signal"]),
        )
    assert "variant" not in ep.form(rows, MARKET)[0]
    rows[0]["fiscalForecast"]["published"] = "2020-06-29"
    assert ep.form(rows, MARKET)[0]["variant"] == 0.5


def test_wipeout_removes_lost_holdings_without_erasing_survivors():
    marks = [{"a": 0, "b": 1}, {"b": 1.5}]
    result = ep.simulate([["a", "b"]], marks, [0, 0], 2, 0)
    assert result["path"] == [-0.5, 0.5]
    assert result["drawdown"] == -0.5
    for bad in (-0.1, None):
        with pytest.raises(ValueError):
            ep.simulate([["a", "b"]], [{"a": bad, "b": 1}, {"b": 1}], [0, 0], 2)


def test_depleted_cohort_and_total_loss():
    marks = [{"a": 1}, {"a": 0, "b": 1}, {"b": 1.25}, {"b": 1}]
    result = ep.simulate([["a"], ["b"]], marks, [0] * 4, 3, 0)
    assert result["path"] == [0, -0.5, 0.25, 0]
    lost = ep.simulate([["a"], ["b"]], [{"a": 0}, {"b": 2}], [0, 0], 1)
    assert lost["path"] == [-1, 0]
    assert lost["cagr"] == lost["drawdown"] == -1


def test_last_cohort_dies_before_earlier_one_expires():
    marks = [{"a": 1}, {"a": 1, "b": 0}, {}]
    result = ep.simulate([["a"], ["b"]], marks, [0] * 3, 2, 10)
    assert result["path"] == pytest.approx([-0.001, 0.5 * 0.999 - 1, -0.001])
    assert result["cagr"] == pytest.approx((0.5 * 0.999**3) ** 4 - 1)
