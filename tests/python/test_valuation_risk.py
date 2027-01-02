import json
import sys
from datetime import date, datetime
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.analysis import valuation_risk as risk
from scripts.utils.market_sessions import sessions


def panel():
    days = sessions(date(2018, 1, 1), date(2019, 12, 12)).strftime("%Y-%m-%d").tolist()
    returns = np.random.default_rng(17).normal(0, [0.007, 0.015, 0.03], (len(days), 3))
    levels = 100 * np.cumprod(1 + returns, axis=0)
    return days, levels, np.array([0.55, 0.55, 0.45]), [((0, 1), 0.85)]


def test_as_of_weights_and_held_out_changes():
    d, p, u, c = panel()
    base = risk.replay(d, p, u, c, 10)
    first = base["windows"][0]
    assert base["unresolved"]["start"] == base["windows"][-1]["end"]
    assert base["unresolved"]["controlDailyVariance"]["adaptive"] > 0
    assert first["asOf"] < first["start"] < first["end"]
    assert 0 < first["fastShare"] < 1
    for window in base["windows"]:
        for weights in window["targets"].values():
            assert sum(weights) == pytest.approx(1)
            assert min(weights) >= -1e-7 and np.all(np.array(weights) <= u + 1e-7)
            assert sum(weights[:2]) <= 0.850001
    changed = p.copy()
    changed[d.index(first["start"]) :, 2] *= 0.4
    other = risk.replay(d, changed, u, c, 10)
    assert other["windows"][0] == first
    assert other["windows"][1]["fastShare"] != base["windows"][1]["fastShare"]
    assert base["summary"]["adaptive"]["meanAbsoluteVarianceError"] > 0
    expensive = risk.replay(d, p, u, c, 100)
    assert expensive["windows"] == base["windows"]
    assert expensive["summary"]["adaptive"]["netReturn"] < base["summary"]["adaptive"]["netReturn"]


def test_costs_on_entry_and_rotation():
    a = np.array([1.0, 0.0])
    initial, traded = risk.transition(np.zeros(2), a, 0.01)
    assert initial == pytest.approx(1 / 1.01)
    assert traded == pytest.approx(initial)
    rotated, traded = risk.transition(a, 1 - a, 0.01)
    assert rotated == pytest.approx(0.99 / 1.01)
    assert traded == pytest.approx(1 + rotated)
    d, p, u, c = panel()
    flat = risk.replay(d, np.ones_like(p), u, c, 100)
    for result in flat["summary"].values():
        assert result["netReturn"] == pytest.approx(initial - 1)
        assert result["maxDrawdown"] == pytest.approx(initial - 1)


def test_fail_closed():
    d, p, u, c = panel()
    with pytest.raises(ValueError, match="378"):
        risk.forecast(p[:350])
    with pytest.raises(ValueError, match="allocation"):
        risk._check(np.array([0.5, 0.5, 0]), u, c)
    with pytest.raises(ValueError, match="grid"):
        risk.replay(d[::-1], p, u, c, 10)
    with pytest.raises(ValueError, match="gap"):
        risk.replay(d[:5] + d[30:], np.concatenate([p[:5], p[30:]]), u, c, 10)
    with pytest.raises(ValueError, match="caps"):
        risk.replay(d, p, u / 2, c, 10)
    with pytest.raises(ValueError, match="month"):
        risk.replay(d[:378], p[:378], u, c, 10)
    p[-1, 0] = np.nan
    with pytest.raises(ValueError, match="marks"):
        risk.replay(d, p, u, c, 10)


def test_download_grid_and_currency(monkeypatch):
    a, b, c = [datetime(2020, m, d) for m, d in [(1, 31), (2, 3), (2, 4)]]
    series = {"VT": {a: 100, b: 101, c: 102}, "A": {a: 1, b: 2, c: float("nan")}}

    def ticker(s):
        return SimpleNamespace(
            history_metadata={"currency": "EUR" if s == "EUR" else "USD", "symbol": s},
            history=lambda **kw: {"Adj Close": series.get(s, {})},
        )

    monkeypatch.setattr(risk, "yf", SimpleNamespace(Ticker=ticker))
    days, levels = risk.download(["A", "VT"])
    assert len(days) == 2 and levels.tolist() == [[1, 100], [2, 101]]
    del series["A"][b]
    with pytest.raises(ValueError, match="Unmatched"):
        risk.download(["A"])
    with pytest.raises(ValueError, match="USD"):
        risk.download(["EUR"])


def test_main_writes_shadow_only(tmp_path, monkeypatch):
    d, p, u, c = panel()
    monkeypatch.setattr(risk.pk, "ROOT", tmp_path)
    monkeypatch.setattr(risk.pk, "DEFAULT_ANALYSIS_DIR", tmp_path)
    (tmp_path / "risk_policy.json").write_text("{}")
    monkeypatch.setattr(risk.pk, "load_analysis_universe", lambda: ({}, {}, {}))
    monkeypatch.setattr(
        risk.pk, "_select_active_tickers", lambda *_: (["A", "B", "VT"], [], u.tolist(), [], {})
    )
    monkeypatch.setattr(risk.pk, "_extract_cluster_caps", lambda *_: (c, []))
    monkeypatch.setattr(risk, "download", lambda names: (d, p))
    monkeypatch.setattr(sys, "argv", ["risk", "--one-way-bps", "10"])
    risk.main()
    report = json.loads(
        next((tmp_path / ".agents/state/valuation_risk").glob("*.json")).read_text()
    )
    assert report["researchOnly"] and report["doubleCost"]["oneWayBps"] == 20


def test_same_missing_crash_day_in_all_assets_and_vt_cannot_hide_risk(monkeypatch):

    dates = sessions(date(2023, 1, 3), date(2025, 5, 30))[:490]
    shock = dates[415]
    series = {s: dict.fromkeys(dates, 100.0) for s in ("A", "B", "VT")}
    for levels in series.values():
        levels[shock] = 70.0

    def ticker(s):
        return SimpleNamespace(
            history_metadata={"currency": "USD", "symbol": s},
            history=lambda **kw: {"Adj Close": series[s]},
        )

    monkeypatch.setattr(risk, "yf", SimpleNamespace(Ticker=ticker))
    days, prices = risk.download(["A", "B"])
    baseline = risk.replay(days, prices, np.ones(2), [], 0)
    for model in baseline["summary"].values():
        assert model["maxDrawdown"] == pytest.approx(-0.30)
    for quotes in series.values():
        del quotes[shock]
    with pytest.raises(ValueError, match="gap"):
        risk.download(["A", "B"])
    with pytest.raises(ValueError, match="gap"):
        risk.replay(days[:415] + days[416:], np.delete(prices, 415, axis=0), np.ones(2), [], 0)


def test_replay_rejects_a_one_day_gap_or_spurious_holiday():

    dates = sessions(date(2023, 1, 3), date(2025, 5, 30))[:490]
    days = dates.strftime("%Y-%m-%d").tolist()
    for altered in (days[:100] + days[101:], sorted(days + ["2024-01-01"])):
        with pytest.raises(ValueError, match="gap"):
            risk.replay(altered, np.ones((len(altered), 2)), np.ones(2), [], 0)


def test_forward_registration_rejects_duplicate_policy_keys(tmp_path, monkeypatch):
    from scripts.analysis import valuation_risk_forward as study

    monkeypatch.setattr(study.pk, "DEFAULT_ANALYSIS_DIR", tmp_path)
    monkeypatch.setattr(study.pk, "load_analysis_universe", lambda: ({}, {}, {}))
    monkeypatch.setattr(study.pk, "_mark_universe", lambda *_: ({}, {}))
    monkeypatch.setattr(study.pk, "_compute_portfolio_weights", lambda *_: {})
    monkeypatch.setattr(study.pk, "_select_active_tickers", lambda *_: (["A"], [], [0.5], [], {}))
    path = tmp_path / "risk_policy.json"
    path.write_text('{"thematicClusters":[]}')
    assert study._universe() == (["A"], [0.5], [])
    path.write_text('{"thematicClusters":[{}],"thematicClusters":[]}')
    with pytest.raises(ValueError, match="risk_policy.json"):
        study._universe()
