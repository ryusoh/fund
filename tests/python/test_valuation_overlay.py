"""Prospective scenario information beyond the simple peer score."""

from datetime import date, datetime, timezone
from itertools import product

import pytest

from scripts.analysis import valuation_cycle as cycle
from scripts.analysis import valuation_learning as model
from scripts.analysis import valuation_overlay as overlay


def snapshot():
    names = "ABCDEFGHIJKL"
    return {
        "registeredAt": "2024-01-01T00:00:00+00:00",
        "screen": {
            "candidates": [
                {
                    "symbol": s,
                    "metrics": dict(
                        forwardPE=1 / (i + 1), operatingMargins=i, fcfYield=None if s == "K" else i
                    ),
                }
                for i, s in enumerate(names)
            ]
        },
        "signals": {
            s: dict(
                group=str(i // 4), bucket="PASS", forecast=None if s == "L" else [3, 1, 4, 2][i % 4]
            )
            for i, s in enumerate(names)
        },
    }


def window(year, gain):
    return dict(
        version=model.VERSION,
        months=12,
        start=f"{year}-01-02",
        end=f"{year+1}-01-02",
        observed=f"{year+1}-01-03",
        planDigest=str(year),
        scenarioOverlay=dict(
            version=overlay.VERSION,
            stressedIncrement=gain,
            net=dict(peer=0, scenario=gain, equal=0, overlay=gain, learned=0),
        ),
    )


def test_freeze_and_compare_on_identical_peers():
    plan = model.plan(snapshot(), [], 25)
    frozen = plan["scenarioOverlay"]
    assert frozen["excluded"] == {
        "I": "insufficient covered peers",
        "J": "insufficient covered peers",
        "K": "missing peer input",
        "L": "no scenario",
    }
    weights = frozen["allocation"]
    assert set(weights) == set("ABCDEFGH") and not frozen["training"]
    for names in ["ABCD", "EFGH"]:
        for k in overlay.ARMS:
            assert sum(weights[s][k] for s in names) == pytest.approx(0.5)
            assert min(weights[s][k] for s in names) >= 0
        assert sum(
            (weights[s]["overlay"] - weights[s]["peer"]) * frozen["signals"][s]["peer"]
            for s in names
        ) == pytest.approx(0)
    realized = {s: 0.1 for s in [*plan["rows"], "VT"]}
    realized.update(A=0.3, B=0.1, C=0.4, D=0.2, L=99)
    r = model.evaluate(plan, realized)["scenarioOverlay"]
    assert r["size"] == 8 and r["themes"]["0"]["partialRankIC"] == pytest.approx(1)
    assert r["themes"]["1"]["partialRankIC"] is None
    assert r["net"]["learned"] == r["net"]["peer"]
    assert r["excess"]["equal"] == pytest.approx(0.175 - 0.0025 - 0.1)
    assert r["stressedIncrement"] == pytest.approx(r["themes"]["0"]["contribution"] - 0.0025)
    with pytest.raises(ValueError, match="Invalid scenario"):
        overlay.score(frozen | {"version": "other"}, realized, 0)
    del plan["scenarioOverlay"]
    assert model.evaluate(plan, realized)["scenarioOverlay"] == {}
    del realized["L"]
    with pytest.raises(ValueError, match="exact"):
        model.evaluate(plan, realized)


def test_collinear_no_signal_and_constant_peers():
    raw = snapshot()
    for i, item in enumerate(raw["signals"].values()):
        item["forecast"] = i
    plan = model.plan(raw, [], 25)["scenarioOverlay"]
    assert not plan["signals"] and overlay.score(plan, {}, 0) == {}
    assert plan["excluded"]["A"] == "no incremental dispersion"
    for item in raw["screen"]["candidates"]:
        item["metrics"] = dict(forwardPE=10, operatingMargins=1, fcfYield=0)
    plan = model.plan(raw, [], 25)["scenarioOverlay"]
    assert all(r["peer"] == 0 for r in plan["signals"].values())
    assert all(w["scenario"] == w["overlay"] for w in plan["allocation"].values())


def test_primary_windows_delay_gap_and_version():
    first = window(2014, 0.05)
    late = window(2016, 0.04) | {"observed": "2024-01-01"}
    history = [
        window(2015, 2),
        window(2018, 0.03),
        first,
        late,
        window(2012, 1) | {"months": 3},
        window(2011, 1) | {"scenarioOverlay": {}},
        window(2010, 1) | {"version": "old"},
        window(2025, 1),
    ]
    now = date(2024, 1, 1)
    prior = overlay.periods(history, now, model.VERSION, 12)
    assert prior == [first] and overlay._share(prior) == 0
    history.remove(late)
    history.append(late | {"observed": "2023-12-31"})
    prior = overlay.periods(history, now, model.VERSION, 12)
    assert [p["planDigest"] for p in prior] == ["2014", "2016", "2018"]
    report = model.assessment([], now)["scenarioOverlay"]
    assert not report["livePromotion"] and report["conditionalSignLogE"] == 0
    learned = overlay.freeze(model.inputs(snapshot())[0], prior)
    assert learned["overlayShare"] == pytest.approx(3 / 7)
    assert learned["training"] == ["2014", "2016", "2018"]
    assert overlay._share([first, window(2016, 4), window(2018, -0.1)]) == 0


def test_conditional_sign_mixture_and_no_selection_among_stakes():
    import math

    for signs in product((-1, 1), repeat=3):
        report = overlay.summary([window(i + 2010, x) for i, x in enumerate(signs)])
        factors = [math.prod(1 + stake * x for x in signs) for stake in (0.25, 0.5, 0.75)]
        assert math.exp(report["conditionalSignLogE"]) == pytest.approx(sum(factors) / 3)
    r = overlay.summary([window(2010, 1), window(2012, 0), window(2014, -0.3)])
    assert (r["wins"], r["ties"], r["losses"]) == (1, 1, 1)
    assert r["meanWithoutBest"] == pytest.approx(-0.15)


def test_cycle_reports_coverage_and_withholds_partial_evidence(tmp_path, monkeypatch):
    state = tmp_path / "ledger"
    now = datetime(2024, 1, 1, tzinfo=timezone.utc)
    cycle._save(state / "daily/2024-01-01.json", snapshot())
    monkeypatch.setattr(cycle, "diagnostics", lambda *_: {})
    first = cycle.run(tmp_path, state, now, 25)
    coverage = first["plan"]["scenarioOverlay"]
    assert coverage["size"] == 8 and coverage["themes"] == ["0", "1"]
    later = now.replace(year=2025, day=5)
    cycle._save(state / "daily/2025-01-05.json", snapshot() | {"registeredAt": later.isoformat()})
    result = cycle.run(tmp_path, state, later, 25, lambda *_: {})
    assert result["assessment"]["scenarioOverlay"] == {
        "status": "incomplete primary outcomes",
        "livePromotion": False,
    }
    assert result["plan"]["scenarioOverlay"]["overlayShare"] == 0

    def levels(symbol, start, end):
        return {start: 10, end: 11}

    recovered = cycle.run(tmp_path, state, later, 25, levels)
    assert recovered["assessment"]["scenarioOverlay"]["nonOverlappingWindows"] == 0
    next_day = later.replace(day=6)
    cycle._save(
        state / "daily/2025-01-06.json", snapshot() | {"registeredAt": next_day.isoformat()}
    )
    observed = cycle.run(tmp_path, state, next_day, 25, levels)
    assert observed["assessment"]["scenarioOverlay"]["losses"] == 1
    assert observed["plan"] == result["plan"]
