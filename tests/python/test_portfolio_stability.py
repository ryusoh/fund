"""Path-risk diagnostic controls."""

from __future__ import annotations

import numpy as np
import pytest

from scripts.analysis import portfolio_stability as stability


def test_path_distinguishes_peak_drawdown_and_initial_floor():
    weights = np.array([1.0, 0.0])
    sample = np.array([[1.0], [-0.4]])
    path = stability._path(sample, weights, 0.0, 0.01, 0.3)
    assert not path["breachedInitialFloor"]
    assert path["maxDrawdown"] == pytest.approx(1 - 0.6 * 0.99)
    assert path["netReturn"] == pytest.approx(1.2 * 0.99 / 1.01 - 1)
    assert path["riskyTurnover"] == pytest.approx(1 + 1 / 1.01)
    assert stability._path(sample[::-1], weights, 0, 0, 0.3)["breachedInitialFloor"]


def test_blocks_preserve_cross_section_and_exclude_holdout():
    sample = np.column_stack((np.arange(12) / 100, -np.arange(12) / 100))
    days = [f"2025-01-{i+1:02d}" for i in range(12)]
    seen = []

    def fit(past):
        np.testing.assert_allclose(past.sum(axis=1), 0)
        seen.append(past)
        return np.array([0.5, 0.25, 0.25])

    result = stability.stability(days, sample, fit, train=6, horizon=3, block=2, samples=3)
    assert result["medianReallocated"] == result["p95Reallocated"] == 0
    assert len(result["windows"]) == 2 and result["floorBreaches"] == 0
    assert result["windows"][0]["trainingThrough"] < result["windows"][0]["first"]
    np.testing.assert_array_equal(seen[-2], sample[:6])
    np.testing.assert_array_equal(seen[-1], sample[3:9])
    for block in seen[1:4]:
        np.testing.assert_allclose(block[1::2, 0] - block[::2, 0], 0.01)
    with pytest.raises(ValueError, match="insufficient"):
        stability.stability(days, sample, fit)


def test_stability_cli_refits_frozen_means_without_live_data(monkeypatch, capsys):
    import json
    import sys
    from datetime import date

    import pandas as pd

    pk = stability.pk
    days = pd.bdate_range("2024-01-02", periods=340).strftime("%Y-%m-%d")
    monkeypatch.setattr(pk, "_latest_completed_session", lambda: date.fromisoformat(days[-1]))
    prices = {s: dict.fromkeys(days, 10.0) for s in ["ABC", "^GSPC"]}
    report = {
        "tickers": ["ABC"],
        "maxWeights": {"ABC": 0.3},
        "annualScenarioMeans": {"ABC": 0.08},
        "riskFreeRate": 0.04,
    }
    monkeypatch.setattr(pk, "analyze_portfolio_kelly", lambda **kw: report)
    monkeypatch.setattr(
        pk,
        "_load_json_dict",
        lambda p: prices if p.name == "historical_prices.json" else {"thematicClusters": []},
    )
    monkeypatch.setattr(sys, "argv", ["stability", "--samples", "1", "--trade-cost-bps", "5"])
    stability.main()
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["costBps"] == 5
    assert parsed["windows"][0]["cashWeight"] == pytest.approx(0.7)
