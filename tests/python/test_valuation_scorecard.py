from datetime import date

import pytest

from scripts.analysis.valuation_scorecard import freeze, settle, weights


def test_frozen_pairs(tmp_path):
    observed = date(2026, 2, 10)
    forecast = dict(
        symbol="X",
        observed="2025-01-01",
        ends=["2025-12-31"],
        paths={"agent": [{"fcf": 20}], "consensus": [{"fcf": 10}]},
    )
    path = tmp_path / "archive" / "forecast.json"
    freeze(path, forecast)
    with pytest.raises(FileExistsError):
        freeze(path, {})
    statement = dict(
        end="2025-12-31", filed="2026-02-09", revenue=100, cashMargin=0.2, accession="abc"
    )
    assert not settle(forecast, statement | dict(end="2024-12-31"), observed)
    assert not settle(forecast, statement, date(2026, 1, 31))
    with pytest.raises(ValueError):
        settle(forecast, statement | dict(revenue=0), observed)
    _, score = settle(forecast, statement, observed)
    assert score["errors"] == dict(agent=0, consensus=-0.1)
    scores = [score | dict(symbol=str(i)) for i in range(10)]
    assert weights(scores, observed, 1, "fcf", "consensus")["pairs"] == 0
    tomorrow = date(2026, 2, 11)
    assert weights(scores[:3], tomorrow, 1, "fcf", "consensus")["agentWeight"] is None
    result = weights(scores * 2, tomorrow, 1, "fcf", "consensus")
    assert result["pairs"] == 10
    assert result["agentWeight"] == 0.75


def test_prospective_blend():
    from scripts.analysis.valuation_scorecard import apply_weights

    paths = dict(history=[dict(fcf=10, revenue=80)], agent=[dict(fcf=30, revenue=100)])
    assert not apply_weights(paths, {})
    assert apply_weights(paths, {"fcf.1.history": {"agentWeight": 0.75}}) == {
        "blend_history": [dict(fcf=25)]
    }
