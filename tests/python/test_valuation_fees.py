"""Offline controls for the independent fee sensitivity."""

import json
from datetime import date, datetime, timezone

import pytest

from scripts.analysis import valuation_cycle as cycle
from scripts.analysis import valuation_fees as fees

HEADER = "Trade Date,Order Type,Security,Quantity,Executed Price,Fee\n"
DAY = date(2026, 1, 11)


def fills(side="Buy", amounts=(1, 1, 1, 2, 2, 2, 2)):
    return "".join(
        f"01/{i:02d}/2026,{side},PRIVATE,10,100,{fee}\n" for i, fee in enumerate(amounts, 1)
    )


def test_no_fee_is_distinct_from_free(tmp_path):
    path = tmp_path / "transactions.csv"
    assert fees.estimate(path, DAY)["status"] == "missing ledger"
    path.write_text(HEADER.replace(",Fee", "") + "01/01/2026,Buy,PRIVATE,1,100\n")
    assert fees.estimate(path, DAY)["missingFees"] == 1
    path.write_text(HEADER + fills(amounts=[0] * 5))
    result = fees.estimate(path, DAY)
    assert result["Buy"]["forecastBps"] == 0 and result["Sell"]["forecastBps"] is None
    assert result["status"] == "collecting"
    assert "PRIVATE" not in json.dumps(result)


def test_weighted_day_and_cutoff(tmp_path):
    path = tmp_path / "transactions.csv"
    path.write_text(
        HEADER
        + fills(amounts=[1] * 5)
        + fills(amounts=[3] * 5).replace(",10,100,", ",30,100,")
        + fills("Sell")
    )
    result = fees.estimate(path, DAY)
    assert result["status"] == "available"
    assert result["Buy"]["forecastBps"] == pytest.approx(10)
    assert result["Buy"]["trainingDays"] == 5
    assert result["Sell"]["scoredDays"] == 2
    assert result["Sell"]["lastWeight"] > 0.5
    assert result["Sell"]["maeBps"]["last"] == 0
    assert result["Sell"]["maeBps"]["median"] > 0
    path.write_text(path.read_text() + "2026-01-11,Buy,Z,1,2,0\n2026-02-01,Sell,Z,1,2,0\n")
    assert fees.estimate(path, DAY) == result
    assert fees.estimate(path, date(2026, 6, 1))["status"] == "collecting"


@pytest.mark.parametrize("bad", ["", "NaN", "-1", "Infinity", "1000", "abc"])
def test_incomplete_side_day_resets_history(tmp_path, bad):
    path = tmp_path / "transactions.csv"
    path.write_text(HEADER + fills() + fills("Sell") + f"01/06/2026,Buy,Z,10,100,{bad}\n")
    result = fees.estimate(path, DAY)
    assert result["Buy"]["trainingDays"] == 1
    assert result["Buy"]["forecastBps"] is None and result["Sell"]["forecastBps"] is not None
    assert result["missingFees"] + result["invalidFills"] == 1


def test_bad_schema_and_undated_fail_closed(tmp_path):
    path = tmp_path / "ledger"
    for body in [
        HEADER.strip() + ",Fee\n",
        HEADER + "2026-02-31,Buy,Z,1,2,0\n",
        HEADER + "2026-01-01,Sell,Z,1,2,0,0\n",
    ]:
        path.write_text(body)
        assert fees.estimate(path, DAY)["status"] == "invalid ledger"


def test_frozen_secondary_sensitivity(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    ledger = data / "transactions.csv"
    ledger.write_text(HEADER + fills(amounts=[1] * 5) + fills("Sell", [2] * 5))
    state = tmp_path / "state"
    state.mkdir()
    now = datetime(2026, 1, 11, tzinfo=timezone.utc)
    snapshot = {"registeredAt": now.isoformat()}
    monkeypatch.setattr(
        cycle, "_daily", lambda *_: cycle._save(state / "daily/2026-01-11.json", snapshot)
    )
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    monkeypatch.setattr(
        cycle.model,
        "inputs",
        lambda *_: (
            {
                x: {"group": "a", "values": dict.fromkeys((*cycle.model.FEATURES, "screen"), 1)}
                for x in "ABC"
            },
            {},
        ),
    )
    first = cycle.run(tmp_path, state, now, 25)
    ledger.write_text(HEADER)
    monkeypatch.setattr(cycle, "_daily", lambda *_: cycle._read(state / "daily/2026-01-11.json"))
    again = cycle.run(tmp_path, state, now, 25)
    assert again["fees"]["status"] == "collecting" and again["plan"] == first["plan"]
    plan = cycle._read(state / "plans/2026-01.json")["snapshot"]
    returns = dict.fromkeys(("A", "B", "C", "VT"), 0.1)
    scored = cycle.model.evaluate(plan, returns)["portfolios"]["static"]
    assert scored["net"] == pytest.approx(0.0975)
    assert scored["afterEstimatedFees"] == pytest.approx(1.1 * 0.998 / 1.001 - 1)
    del plan["fees"]
    assert "afterEstimatedFees" not in cycle.model.evaluate(plan, returns)["portfolios"]["static"]


def test_window_and_order_independence(tmp_path):
    path = tmp_path / "ledger"
    rows = fills(amounts=[4] + [1] * 20).splitlines()
    path.write_text(HEADER + "other,Dividend,A,,,\n" + "\n".join(reversed(rows)))
    result = fees.estimate(path, date(2026, 2, 1))
    assert result["Buy"]["trainingDays"] == 20
    assert result["Buy"]["maeBps"]["adaptive"] == 0
    assert result["recordedFees"] == 21


def test_partial_execution_notional_weighted(tmp_path):
    path = tmp_path / "ledger"
    path.write_text(
        HEADER + fills(amounts=[1] * 5) + fills(amounts=[1] * 5).replace(",10,100,", ",30,100,")
    )
    assert fees.estimate(path, DAY)["Buy"]["forecastBps"] == pytest.approx(5)
