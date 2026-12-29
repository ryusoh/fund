"""Synthetic point-in-time tests for the exit multiple pilot."""

import json
import math
import sys
from statistics import mean

import pytest

from scripts.analysis import exit_pe_pilot as pilot


def row(i=0, y=2010):
    return dict(
        symbol=f"S{i}",
        year=y,
        group="g",
        close=f"{y}-11-14",
        filed=f"{y}-02-01",
        latest=f"{y}-11-01",
        end=f"{y-1}-12-31",
        accession="k",
        report="q",
        price=20 + i + (y - 2010),
        eps=2,
        sales=150 + i * 2,
        op=25 + i,
        netCash=10,
        equity=110 + 10 * (y - 2010) + i,
        earnings=20,
        fcf=19 + i,
    )


def sample():
    return [row(i, y) for y in range(2010, 2027) for i in range(8)]


@pytest.mark.parametrize(
    "changes",
    [
        dict(latest="2010-11-14"),
        dict(close="2010-10-12"),
        dict(filed="2009-11-12"),
        dict(accession=""),
        dict(price=0),
        dict(eps=float("nan")),
        dict(op=True),
        dict(ratio=2),
    ],
)
def test_reject_bad_inputs(changes):
    with pytest.raises(ValueError):
        pilot.forecasts([row() | changes])


def test_synchronized_cross_section():
    with pytest.raises(ValueError, match="duplicate"):
        pilot.forecasts([row(), row()])
    with pytest.raises(ValueError, match="asynchronous"):
        pilot.forecasts([row(), row(1) | dict(close="2010-11-13")])


def test_equity_bridge_and_ineligible_companies():
    r = pilot.observation(row())
    expected = (25 * 0.79 * 1.03 * (1 - 0.03 / 0.1975) / 0.06 + 10) / 20
    assert pilot.economic([r]) == pytest.approx(expected)
    for edits in (dict(op=1), dict(op=None), dict(earnings=0), dict(equity=0), dict(op=-2)):
        assert pilot.economic([pilot.observation(row() | edits)]) is None
    assert pilot.features([pilot.observation(row() | dict(sales=None))]) is None
    assert pilot.features([r, pilot.observation(row(1, 2011) | dict(equity=109, fcf=None))])[
        -2:
    ] == [1, 1]


def test_premium_excludes_self_and_old_prices():
    data = sample()
    predictions = pilot.forecasts(data)
    p = next(r for r in predictions if r["origin"] == 2026 and r["symbol"] == "S0")
    assert p["pairs"] == 10
    assert p["estimates"]["sector"] == (24 + 11.5) / 2
    assert p["estimates"]["premium"] == pytest.approx((24 + 11.5) / 2 * mean([31 / 35, 32 / 36]))
    assert p["estimates"]["own"] == 15.75
    assert p["training"] == 80
    assert p["estimates"]["quality"] > 0
    assert "quality" not in predictions[0]["estimates"]
    assert pilot.scores(predictions)["5"]["n"] == 56


def test_future_shocks_cannot_change_forecasts_or_blend():
    data = sample()
    initial = pilot.forecasts([r for r in data if r["year"] <= 2021])
    for r in data:
        if r["year"] > 2021:
            r.update(price=1000, op=3, earnings=10, eps=0.01)
    after = pilot.forecasts(data)

    def frozen(p):
        return [
            {k: v for k, v in r.items() if k not in ("actual", "status")}
            for r in p
            if r["origin"] <= 2021
        ]

    assert frozen(initial) == frozen(after)
    five = [r for r in initial if r["origin"] == 2021 and r["horizon"] == 5]
    assert five[0]["settled"] == 8
    assert five[0]["estimates"]["equal"] == pytest.approx(five[0]["estimates"]["blend"])
    one = next(r for r in initial if r["origin"] == 2021 and r["horizon"] == 1)
    assert one["settled"] == 40
    assert one["weights"] == pilot.weights(
        [p for p in initial if p["horizon"] == 1 and p["exit"] < 2021 and "blend" in p["estimates"]]
    )
    assert sum(one["weights"].values()) == pytest.approx(1)


def test_prior_log_loss_weights_and_missing_outcomes():
    prior = [dict(actual=1, estimates=dict(premium=2, quality=4, economic=8))] * 20
    assert pilot.weights(prior) == pytest.approx(
        dict(premium=6 / 11, quality=3 / 11, economic=2 / 11)
    )
    first = pilot.forecasts([row(), row(0, 2011) | dict(eps=-1), row(2, 2013)])
    assert [r["status"] for r in first[:4]] == ["lossOrZero", "unavailable", "pending", "pending"]
    assert pilot.scores(first) == {}


def test_cli_reports_common_log_errors(tmp_path, monkeypatch, capsys):
    panel = tmp_path / "panel.json"
    panel.write_text(json.dumps(sample()))
    monkeypatch.setattr(sys, "argv", ["exit_pe_pilot", str(panel)])
    pilot.main()
    report = json.loads(capsys.readouterr().out)
    s = report["scores"]["5"]
    assert s["issuers"] == 8
    errors = [
        math.log(r["actual"] / r["estimates"]["spot"])
        for r in report["forecasts"]
        if r["horizon"] == 5 and r["actual"] and "blend" in r["estimates"]
    ]
    assert s["metrics"]["spot"] == pytest.approx(dict(mae=2.5, bias=-2.5, meanAbsLog=mean(errors)))
