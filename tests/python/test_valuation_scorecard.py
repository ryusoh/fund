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


def test_paired_misses_and_author_vintages(tmp_path):
    from scripts.analysis.valuation_scorecard import score_archive

    for i, (author, estimate) in enumerate((("Alpha", 70), ("Alpha", 99), ("Beta", 110))):
        vintage = f"2025-01-0{i+1}"
        freeze(
            tmp_path / "ABC" / vintage / "forecast.json",
            dict(
                symbol="ABC",
                observed=vintage,
                ends=["2025-12-31"],
                underwriting=dict(plan=dict(author=author)),
                paths=dict(agent=[dict(revenue=estimate)], history=[dict(revenue=105)]),
            ),
        )
    statement = dict(end="2025-12-31", filed="2026-02-10", accession="abc", revenue=100)
    observed = date(2026, 2, 12)
    key = "revenue.1.history"
    initial = score_archive(
        tmp_path,
        {"ABC": dict(statements=[dict(statement, filed="2026-02-11", revenue=120), statement])},
        observed,
    )
    assert initial[key]["pairs"] == 0 and "byAgent" not in initial
    report = score_archive(tmp_path, {}, date(2026, 2, 13), by_agent=True)
    assert report[key]["pairs"] == 1 and report[key]["wins"] == 0
    assert report[key]["agentMisses"] == dict(
        missedUpside=1, missedDownside=0, upsideMAE=0.3, downsideMAE=0
    )
    assert report[key]["controlMisses"]["downsideMAE"] == 0.05
    assert report["byAgent"]["alpha"][key]["agentMAE"] == 0.3
    assert report["byAgent"]["beta"][key]["agentMisses"]["downsideMAE"] == 0.1


def test_directional_first_vintage_without_consensus():
    from scripts.analysis.valuation_scorecard import _report

    row = dict(
        symbol="X",
        end="2024-12-31",
        metric="revenue",
        horizon=1,
        observed="2025-03-01",
        errors=dict(agent=-0.2),
    )
    scores = [
        row,
        dict(row, errors=dict(agent=0.7)),
        dict(row, symbol="Y", errors=dict(agent=0.1)),
        dict(row, symbol="Z", observed="2025-03-03"),
    ]
    result = _report(scores, date(2025, 3, 3))
    assert result["revenue.1.history"]["pairs"] == 0
    assert result["directional"]["revenue.1"] == dict(
        n=2,
        issuers=2,
        meanActualMinusForecastOverSales=pytest.approx(0.05),
        missedUpside=1,
        missedDownside=1,
        upsideMAE=0.1,
        downsideMAE=0.05,
    )
