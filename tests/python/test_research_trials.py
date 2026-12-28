"""Blind allocation and prequential forecast checks with isolated fixtures."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from scripts.analysis import research_trials as t


def trial(path):
    return dict(
        sessions=["a", "b", "c", "d", "e", "f"],
        seed=7,
        anchor=100,
        asOf="2026-01-01T00:00:00Z",
        symbol="AAA",
        metric="revenue",
        unit="USD B",
        end="2027-12-31",
        model="m",
        budget=4,
        sources=[str(path)],
    )


def test_experiment(tmp_path, capsys):
    source = tmp_path / "source"
    source.write_text("issuer")
    plan = trial(source)
    records = t.packets(plan)
    assert t.packets(dict(plan, sources=plan["sources"] * 2)) == records
    assert len([r for r in records if "prior" not in r["packet"]]) == 2
    a = {r["key"]: r["packet"].get("prior", 99) for r in records}
    result = t.experiment(plan, a)
    assert result["meanElasticity"] == pytest.approx(1)
    a.pop(records[0]["key"])
    assert len(t.experiment(plan, a)["missing"]) == 1
    assert not t.experiment(plan, {})["complete"]
    with pytest.raises(ValueError, match="Unknown"):
        t.experiment(plan, {"invented": 10})
    path = tmp_path / "input"
    path.write_text(json.dumps(plan))
    args = [str(path), "--root", str(tmp_path / "trial")]
    t.main(["assign", *args])
    assert len(json.loads(capsys.readouterr().out)["keys"]) == 6
    path.write_text(json.dumps(a))
    source.write_text("changed")
    with pytest.raises(ValueError, match="Source drift"):
        t.main(["compare", *args])
    source.write_text("issuer")
    t.main(["compare", *args])
    assert len(json.loads(capsys.readouterr().out)["complete"]) == 1


def forecasts():
    target = dict(
        symbol="A",
        metric="eps",
        basis="reported",
        unit="USD/share",
        end="2026-06-30",
        scoreGroup="FY1",
    )
    observed = dict(
        target,
        value=5,
        available="2026-07-25",
        observed="2026-07-27",
        verified=True,
        source="first announcement",
    )
    arms = dict(agent=dict(point=3, lo=2, hi=4, p=0.6), guide=dict(point=6, lo=4, hi=7, p=0.7))
    records = [dict(target, threshold=4, scale=10, arms=arms, vintage="2026-01-02")]
    records.append(
        dict(
            records[0], supersedes=t.digest(records[0]), reason="new evidence", vintage="2026-04-05"
        )
    )
    return dict(forecasts=records, outcomes=[observed])


def test_score_time_order_and_loss(tmp_path, capsys):
    data = forecasts()
    d = date(2026, 7, 27)
    assert t.score(data, date(2026, 2, 1))["vintages"] == 1
    assert not t.score(data, date(2026, 7, 26))["paired"]
    report = t.score(data, d)
    assert len(report["rows"]) == 1 and report["rows"][0]["vintage"] == "2026-04-05"
    pair = report["paired"][0]
    assert pair["agent"]["signed"] == -0.2
    assert pair["agent"]["interval80"] == 1.2
    assert pair["agent"]["brier"] == pytest.approx(0.16)
    assert pair["guide"]["overLoss"] == 0.1
    assert pair["n"] == pair["issuers"] == 1
    path = tmp_path / "input"
    path.write_text(json.dumps(data))
    t.main(["score", str(path), "--as-of", str(d), "--root", str(tmp_path)])
    assert json.loads(capsys.readouterr().out)["paired"][0]["agent"]["upperMiss"] == 1
    old = data["forecasts"][0]
    old["threshold"] = 3
    with pytest.raises(ValueError, match="vintage"):
        t.score(data, d)
    data = forecasts()
    data["outcomes"] *= 2
    with pytest.raises(ValueError, match="Duplicate"):
        t.score(data, d)
    data = forecasts()
    data["outcomes"][0]["verified"] = False
    with pytest.raises(ValueError, match="Unverified"):
        t.score(data, d)


def test_probability_constraints():
    low = dict(eventId="L", series="gm", threshold=0.67, op="ge", p=0.6)
    high = dict(eventId="H", series="gm", threshold=0.69, op="lt", p=0.34)
    with pytest.raises(ValueError, match="threshold"):
        t._coherence([low, high])
    high["p"] = 0.45
    joint = dict(eventId="J", allOf=["H", "L"], p=0.7)
    with pytest.raises(ValueError, match="conjunction"):
        t._coherence([low, high, joint])
    t._coherence([low, high, dict(joint, p=0.05)])
    with pytest.raises(ValueError, match="Duplicate"):
        t._coherence([low, low])


def test_vault(tmp_path, capsys):
    data = forecasts()
    t.record(tmp_path, "forecasts", data["forecasts"][0], date(2026, 1, 2))
    t.record(tmp_path, "outcomes", data["outcomes"][0], date(2026, 7, 27))
    t.main(["report", "--root", str(tmp_path), "--as-of", "2026-09-10"])
    assert json.loads(capsys.readouterr().out)["paired"]
    today = datetime.now(timezone.utc).date()
    row = dict(data["forecasts"][0], vintage=str(today), end=str(today + timedelta(days=100)))
    path = tmp_path / "input"
    path.write_text(json.dumps(row))
    t.main(["register", str(path), "--root", str(tmp_path)])
    assert json.loads(capsys.readouterr().out)["key"] == t.digest(row)
    next((tmp_path / "forecasts").glob("*.json")).write_text("{}")
    with pytest.raises(ValueError, match="Changed"):
        t._read(tmp_path)


def test_one_realization_across_horizons():
    data = forecasts()
    data["forecasts"].append(dict(data["forecasts"][0], scoreGroup="FY2"))
    assert len(t.score(data, date(2026, 7, 28))["paired"]) == 2
    data["outcomes"].append(dict(data["outcomes"][0], scoreGroup="FY2", value=7))
    with pytest.raises(ValueError, match="Duplicate"):
        t.score(data, date(2026, 7, 28))


def test_complement_and_interval_mass():
    low = dict(eventId="A", series="sales", threshold=5, op="ge", p=0.5)
    high = dict(low, eventId="B", op="lt")
    both = dict(eventId="C", allOf=["A", "B"], p=0.5)
    with pytest.raises(ValueError, match="intersection"):
        t._coherence([low, high, both])
    t._coherence([low, high, dict(both, p=0)])
    t._coherence([low, dict(high, series="eps"), both])
    t._coherence([low, dict(high, op="ge", threshold=6, p=0.2), dict(both, p=0.2)])


def test_sparse_controls():
    data = forecasts()
    data["forecasts"] = data["forecasts"][:1]
    f = data["forecasts"][0]
    f["arms"]["guide"] = dict(point=6)
    pair = t.score(data, date(2026, 7, 28))["paired"][0]
    assert pair["metricPairs"]["brier"] == 0
    assert pair["metricPairs"]["mae"] == 1
    assert "brier" not in pair["guide"]
    with pytest.raises(ValueError, match="bounds"):
        t._error(dict(point=6, lo=4), 1, 2, 1)
