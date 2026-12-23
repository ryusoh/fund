"""Prospective comparisons on a common universe with matched active weights."""

from datetime import date

import pytest

from scripts.analysis import valuation_learning as model


def snapshot():
    candidates = []
    signals = {}
    for group in ("a", "b"):
        for i, depth in enumerate((0.3, 0.1, 0.2, 0.1)):
            symbol = f"{group}{i}"
            signals[symbol] = dict(group=group, bucket="PASS", forecast=None)
            metrics = dict(
                forwardPE=10 + i,
                operatingMargins=0.4,
                enterpriseToEbitda=5 + i,
                fcfYield=0.1 - 0.05 * i,
                drawdownFrom52wHigh=-depth,
            )
            candidates.append(dict(symbol=symbol, metrics=metrics))
    return dict(
        registeredAt="2026-01-01T00:00:00+00:00", screen={"candidates": candidates}, signals=signals
    )


def test_equal_budgets_per_group_and_no_residual_drawdown_rank():
    plan = model.plan(snapshot(), [], 25)
    weights = plan["reversal"]["allocation"]
    assert len(weights) == 8
    for group in ("a", "b"):
        rows = [weights[group + str(i)] for i in range(4)]
        for key in rows[0]:
            assert sum(r[key] for r in rows) == pytest.approx(0.5)
            assert min(r[key] for r in rows) >= 0
        assert rows[0]["value"] > rows[1]["value"] > rows[2]["value"] > rows[3]["value"]
        assert (
            rows[0]["drawdown"] > rows[2]["drawdown"] > rows[1]["drawdown"] == rows[3]["drawdown"]
        )
        assert sum(abs(r["value"] - r["equal"]) for r in rows) == pytest.approx(
            sum(abs(r["drawdown"] - r["equal"]) for r in rows)
        )
        assert sum(
            (r["neutral"] - r["equal"]) * (r["drawdown"] - r["equal"]) for r in rows
        ) == pytest.approx(0)
        assert rows[1]["neutral"] > rows[3]["neutral"]
        assert all(r["half"] == r["learned"] for r in rows)


@pytest.mark.parametrize("invalid", [None, True, float("nan"), -1.1, 0.1])
def test_common_names_and_no_backfill(invalid):
    data = snapshot()
    candidates = data["screen"]["candidates"]
    candidates[0]["metrics"]["drawdownFrom52wHigh"] = invalid
    candidates[1]["metrics"]["enterpriseToEbitda"] = -1
    plan = model.plan(data, [], 25)
    test = plan["reversal"]
    assert test["excluded"] == {
        "a0": "invalid drawdown",
        "a1": "incomplete yields",
        "a2": "insufficient peers or dispersion",
        "a3": "insufficient peers or dispersion",
    }
    returns = dict.fromkeys([*plan["rows"], "VT"], 0.0)
    returns.update(a0=3, b0=0.4)
    result = model.evaluate(plan, returns)["reversal"]
    assert result["size"] == 4
    assert result["net"]["equal"] == pytest.approx(0.0975)
    assert result["net"]["value"] == pytest.approx(test["allocation"]["b0"]["value"] * 0.4 - 0.0025)
    del plan["reversal"]
    assert model.evaluate(plan, returns)["reversal"] == {}
    for candidate in candidates:
        candidate["metrics"]["drawdownFrom52wHigh"] = 0
    flat = model.plan(data, [], 25)
    assert not flat["reversal"]["allocation"]
    assert model.evaluate(flat, returns)["reversal"] == {}


def period(year):
    plan = model.plan(snapshot(), [], 25)
    returns = dict.fromkeys([*plan["rows"], "VT"], 0.0)
    returns["a1"] = 0.4
    result = model.evaluate(plan, returns)
    return dict(
        version=model.VERSION,
        planDigest=str(year),
        months=12,
        observed=f"{year+1}-01-02",
        start=f"{year}-01-01",
        end=f"{year+1}-01-01",
        **result,
    )


def test_training_uses_own_prior_disjoint_outcomes_and_compares_static_mix():
    old = period(2018)
    del old["reversal"]
    winner = period(2019)
    late = period(2023) | {"observed": "2026-01-01"}
    wrong = period(2021)
    wrong["reversal"]["version"] = "future"
    history = [late, period(2020), old, winner, wrong, period(2022) | {"months": 6}]
    plan = model.plan(snapshot(), history, 25)
    assert plan["reversal"]["training"] == ["2019"]
    assert plan["reversal"]["valueShare"] == 0.6
    rows = plan["reversal"]["allocation"]
    assert rows["a1"]["learned"] > rows["a1"]["half"]
    report = model.assessment(history, date(2026, 1, 1))["reversal"]
    assert report["nonOverlappingWindows"] == 1
    assert report["meanNetDifference"]["value-drawdown"] > 0
    assert report["meanNetDifference"]["learned-half"] == 0
    winner["reversal"]["net"]["value"] = -0.5
    assert model.plan(snapshot(), history, 25)["reversal"]["valueShare"] == 0.4
    winner["reversal"]["net"]["value"] = winner["reversal"]["net"]["drawdown"]
    assert model.plan(snapshot(), history, 25)["reversal"]["valueShare"] == 0.5
