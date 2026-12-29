"""Reproducible confidence intervals on unfilled, matched price histories."""

import json
import sys
from datetime import date

import numpy as np
import pandas as pd
import pytest

from scripts.analysis import return_inference as inference
from scripts.utils.market_sessions import sessions


def example():
    days = sessions(date(2025, 1, 2), date(2025, 9, 1))
    rng = np.random.default_rng(42)
    x = rng.normal(0.0003, 0.01, len(days))
    levels = pd.DataFrame(
        {symbol: np.cumprod(1 + x) for symbol in inference.BENCHMARKS}, index=days
    )
    y = 0.0002 + 1.3 * x
    wealth = pd.Series(np.cumprod(1 + y), index=days)
    return wealth, levels, pd.Series(0.0, index=days)


def test_paired_resampling_refits_the_market_and_preserves_constant_alpha():
    wealth, levels, rates = example()
    result = inference.estimate(wealth, levels, rates, 105)
    assert result["observations"] == len(levels) - 1
    m = result["benchmarks"]["VT"]
    assert m["alpha"] == pytest.approx(0.0002 * 252)
    assert m["beta"] == pytest.approx(1.3)
    assert m["pairedBlockCi95"] == pytest.approx([0.0504, 0.0504])
    assert m["hac"]["21"]["t"] is None


def test_common_cutoff_ignores_future_prices_and_preserves_serial_uncertainty(
    tmp_path, monkeypatch, capsys
):
    wealth, levels, rates = example()
    wealth = wealth * pd.Series(1 + np.sin(np.arange(len(wealth)) / 6) * 0.02, index=wealth.index)
    levels.iloc[-4:, 0] = np.nan
    original = inference.estimate(wealth, levels, rates, 201)
    assert original['observations'] == len(levels) - 5
    wealth.iloc[-3:] *= 10
    assert original == inference.estimate(wealth, levels, rates, 201)
    m = original['benchmarks']['SPY']
    assert m['familyCi95'][0] < m['hac']['21']['ci95'][0] < m['alpha']
    assert m['pairedBlockCi95'][0] < m['pairedBlockCi95'][1]
    prices = {s: {str(d.date()): v for d, v in levels[s].dropna().items()} for s in levels}
    (tmp_path / 'historical_prices.json').write_text(json.dumps(prices))
    rates.rename("rf_annual").rename_axis("date").to_csv(tmp_path / "rf_daily_rates.csv")
    wealth.rename("twrr").to_frame().to_parquet(tmp_path / "twrr_series.parquet")
    value = wealth.to_frame("market_value")
    path = tmp_path / "daily_market_value.parquet"
    value.to_parquet(path)
    assert inference.report(tmp_path, 30)["accounting"]["basis"].startswith("legacy")
    values = value.assign(income=0.0)
    values.to_parquet(path)
    flows = pd.DataFrame(
        0.0,
        index=value.index,
        columns=[
            'cashflow',
            'contribution',
            'withdrawal',
            'internal_cash',
            'assumed_funding',
            'missing_fees',
            'off_session',
        ],
    )
    flows.to_parquet(tmp_path / 'daily_cash_flow.parquet')
    (tmp_path / 'checkpoints').mkdir()
    with pytest.raises(ValueError, match='reconcile'):
        inference.report(tmp_path, 30)
    normalized = wealth / wealth.iloc[0]
    normalized.rename('twrr').to_frame().to_parquet(tmp_path / 'twrr_series.parquet')
    original = inference.estimate(normalized, levels, rates, 201)
    monkeypatch.setattr(sys, "argv", ["report", "--data-dir", str(tmp_path), "--draws", "201"])
    inference.main()
    printed = json.loads(capsys.readouterr().out)
    accounting = printed.pop("accounting")
    assert accounting["convertedArchives"] == []
    assert accounting["offSessionFills"] == 0
    assert printed == original


def test_unreliable_intervals_are_rejected():
    w, p, r = example()
    with pytest.raises(ValueError, match="invalid session"):
        inference.estimate(w, p.drop(p.index[2]), r)
    with pytest.raises(ValueError, match="stale"):
        inference.estimate(w, p, r.iloc[3:])
    with pytest.raises(ValueError, match="duplicate"):
        inference.estimate(pd.concat([w, w]), p, r)
    with pytest.raises(ValueError, match="Degenerate"):
        inference.estimate(w, p * 0 + 1, r)
    with pytest.raises(ValueError, match="Insufficient"):
        inference.estimate(w.iloc[:10], p, r)
    with pytest.raises(ValueError, match="all benchmarks"):
        inference.estimate(w, p[["VT"]], r)
    with pytest.raises(ValueError, match="No common"):
        inference.estimate(w.iloc[:10], p.iloc[20:], r)
    with pytest.raises(ValueError, match="resampled"):
        inference.paired_interval(np.ones(40), np.ones(40), 10)


def test_daily_rf_is_only_known_from_the_preceding_day():
    wealth, prices, rates = example()
    expected = inference.estimate(wealth, prices, rates, 20)
    rates.iloc[-1] = 1
    assert expected == inference.estimate(wealth, prices, rates, 20)
    rates.iloc[-2] = 1
    assert expected != inference.estimate(wealth, prices, rates, 20)
