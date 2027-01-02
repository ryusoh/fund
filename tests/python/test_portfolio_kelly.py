"""Tests for scripts.analysis.portfolio_kelly."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from scripts.analysis import portfolio_kelly


def test_project_capped_simplex_respects_bounds_and_sum() -> None:
    upper = np.array([0.30, 0.25, 1.0], dtype=np.float64)
    raw = np.array([0.80, 0.60, 0.10], dtype=np.float64)
    proj = portfolio_kelly.project_capped_simplex(raw, upper)
    assert float(np.sum(proj)) == pytest.approx(1.0, abs=1e-9)
    assert np.all(proj >= -1e-12)
    assert np.all(proj <= upper + 1e-9)


def test_joint_brb_favors_orthogonal_diversifier_and_satisfies_moment() -> None:
    # Build 252 synthetic trading days:
    # Asset A & B are strongly positively correlated with sharp crash days;
    # Asset C is negatively correlated / orthogonal with same expected return.
    rng = np.random.default_rng(42)
    n_days = 252
    factor = rng.normal(0.0, 0.025, size=n_days)
    # Inject 4 severe market-crash days
    factor[:4] = -0.11

    r_a = factor + rng.normal(0.0, 0.004, size=n_days)
    r_b = factor + rng.normal(0.0, 0.004, size=n_days)
    r_c = -0.6 * factor + rng.normal(0.0, 0.012, size=n_days)
    daily = np.column_stack([r_a, r_b, r_c])

    gross = portfolio_kelly.build_recentered_gross_returns(
        daily, target_cagrs=[0.22, 0.22, 0.09], risk_free_rate=0.04
    )
    upper = np.array([0.60, 0.60, 0.60, 1.0], dtype=np.float64)

    lam = portfolio_kelly._brb_lambda(0.20, 0.03)
    b_full = portfolio_kelly.solve_penalized_kelly(gross, upper, lam, 0.0)
    b_brb, nu = portfolio_kelly.solve_joint_brb_kelly(
        gross, upper, max_drawdown=0.20, drawdown_tolerance=0.03
    )

    assert float(np.sum(b_brb)) == pytest.approx(1.0, abs=1e-6)
    assert np.all(b_brb <= upper + 1e-6)
    assert portfolio_kelly.brb_moment_portfolio(gross, b_brb, lam) <= 1.0 + 1e-4
    # Full Kelly breaches the tight 20%/3% BRB bound, so BRB binds with nu > 0 and cuts risky A+B
    assert portfolio_kelly.brb_moment_portfolio(gross, b_full, lam) > 1.0
    assert nu > 0.0
    assert (b_brb[0] + b_brb[1]) < (b_full[0] + b_full[1])
    # Drawdown bound at b_brb is <= 3%
    bound = portfolio_kelly.compute_portfolio_brb_bound(gross, b_brb, max_drawdown=0.20)
    assert bound <= 0.03 + 1e-3


def test_cli_json_and_text_roundtrip_and_privacy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (analysis_dir / "risk_policy.json").write_text('{"schemaVersion":"1.0","thematicClusters":[]}')

    (root_data / "fund_data.json").write_text(
        json.dumps({"AAA": 100.0, "BBB": 50.0}), encoding="utf-8"
    )
    (root_data / "holdings_details.json").write_text(
        json.dumps(
            {
                "AAA": {"shares": "12345", "average_price": "80"},
                "BBB": {"shares": "67890", "average_price": "40"},
            }
        ),
        encoding="utf-8",
    )

    # Generate 45 weekday prices with mild negative correlation
    days: list[str] = []
    cur = date(2024, 9, 1)
    while len(days) < 45:
        if cur.weekday() < 5:
            days.append(cur.isoformat())
        cur += timedelta(days=1)

    prices_a = {}
    prices_b = {}
    pa, pb = 100.0, 50.0
    for idx, day in enumerate(days):
        step = 0.015 if idx % 2 == 0 else -0.011
        pa *= 1.0 + step
        pb *= 1.0 - 0.5 * step + 0.002
        prices_a[day] = round(pa, 4)
        prices_b[day] = round(pb, 4)
    (root_data / "historical_prices.json").write_text(
        json.dumps({"AAA": prices_a, "BBB": prices_b, "^GSPC": prices_a}), encoding="utf-8"
    )

    for sym, cagr, vol in [("AAA", 0.14, 0.25), ("BBB", 0.12, 0.20)]:
        (analysis_dir / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "model": {
                        "preferences": {"horizon": 5, "riskFreeRate": 0.04, "kellyScale": 0.35}
                    },
                    "market": {"price": 200.0, "eps": 5.0},
                    "risk": {"volatility": vol},
                    "position": {"constraints": {"maxWeight": 0.40}},
                    "scenarios": [
                        {
                            "id": "base",
                            "name": "Base",
                            "prob": 1.0,
                            "growth": {"epsCagr": cagr},
                            "valuation": {"exitPe": 20.0},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    rc = portfolio_kelly.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--as-of",
            days[-1],
            "--json",
            "--trade-cost-bps",
            "10",
        ]
    )
    assert rc == 0
    raw_json = capsys.readouterr().out
    payload = json.loads(raw_json)
    assert payload["history"] == {
        "status": "complete",
        "asOf": days[-1],
        "observedThrough": days[-1],
        "currency": "USD",
        "benchmark": "^GSPC",
        "carried": False,
        "policySchemaVersion": "1.0",
    }
    assert payload["transition"]["costFraction"] > 0
    stress = payload["robust"]
    assert stress["annualHaircut"] == 0.03
    assert stress["adverseMeans"]["AAA"] == pytest.approx(0.11)
    assert stress["jointCrashRows"] == 1
    assert stress["transition"]["costFraction"] <= stress["reservedCost"]
    assert stress["transition"]["initialWealthLossBound"] <= payload["drawdownTolerance"]
    assert stress["moment"] <= 1.0
    assert payload["allocations"]["jointBrbRobust"]["weights"]["AAA"] <= 0.4
    assert "One-time transition" in portfolio_kelly.format_portfolio_kelly_report(payload)
    assert payload["tickers"] == ["AAA", "BBB"]
    assert "jointBrbCapped" in payload["allocations"]
    assert payload["targetCagrs"]["AAA"] == pytest.approx(0.14)
    assert payload["markSources"] == {"AAA": "static_fund_data", "BBB": "static_fund_data"}
    assert payload["kellyScales"] == {"AAA": 0.35, "BBB": 0.35}
    assert payload["allocations"]["perTickerScaledKelly"]["weights"]["AAA"] == pytest.approx(0.35)
    assert len(payload["forecastSensitivity"]) == 3
    assert "$" not in raw_json
    assert "12345" not in raw_json
    assert "67890" not in raw_json

    rc_text = portfolio_kelly.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--as-of",
            days[-1],
        ]
    )
    assert rc_text == 0
    text_out = capsys.readouterr().out
    assert "Joint BRB (capped)" in text_out
    assert "0.35" in text_out and "1/2K" not in text_out
    assert "initial wealth" in text_out
    assert "fixed weights" in text_out
    assert "$" not in text_out


def test_macro_state_stress_shared_cluster_and_orthogonal_fallback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (analysis_dir / "risk_policy.json").write_text('{"thematicClusters":[]}')

    (root_data / "fund_data.json").write_text(
        json.dumps({"AAA": 100.0, "BBB": 100.0, "CCC": 100.0}), encoding="utf-8"
    )
    (root_data / "holdings_details.json").write_text(
        json.dumps(
            {
                "AAA": {"shares": "40", "average_price": "80"},
                "BBB": {"shares": "40", "average_price": "80"},
                "CCC": {"shares": "20", "average_price": "80"},
            }
        ),
        encoding="utf-8",
    )

    def _build_weekday_prices(rets: list[float]) -> dict[str, float]:
        out: dict[str, float] = {}
        cur = date(2024, 9, 1)
        px = 100.0
        idx = 0
        while idx <= len(rets):
            if cur.weekday() < 5:
                out[cur.isoformat()] = round(px, 4)
                if idx < len(rets):
                    px *= 1.0 + rets[idx]
                idx += 1
            cur += timedelta(days=1)
        return out

    rets_a = [0.01 if i % 2 == 0 else -0.008 for i in range(60)]
    rets_b = [0.009 if i % 2 == 0 else -0.007 for i in range(60)]
    rets_c = [0.005 if i % 3 == 0 else -0.003 for i in range(60)]
    (root_data / "historical_prices.json").write_text(
        json.dumps(
            {
                "AAA": _build_weekday_prices(rets_a),
                "BBB": _build_weekday_prices(rets_b),
                "CCC": _build_weekday_prices(rets_c),
                "^GSPC": _build_weekday_prices(rets_a),
            }
        ),
        encoding="utf-8",
    )

    for sym, years in [("AAA", 7), ("BBB", 10)]:
        (analysis_dir / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "model": {"preferences": {"horizon": years, "riskFreeRate": 0.04}},
                    "market": {"price": 100.0, "eps": 5.0},
                    "risk": {"volatility": 0.30},
                    "position": {"constraints": {"maxWeight": 0.40}},
                    "scenarios": [
                        {
                            "id": "bull",
                            "name": "Bull",
                            "prob": 0.4,
                            "macroState": "ai_capex_boom",
                            "growth": {"epsCagr": 0.25},
                            "valuation": {"exitPe": 25.0},
                        },
                        {
                            "id": "bear",
                            "name": "Bear",
                            "prob": 0.6,
                            "macroState": "ai_capex_bust",
                            "growth": {"epsCagr": -0.05},
                            "valuation": {"exitPe": 20.0},
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
    # CCC is orthogonal (no ai_capex macroState) -> falls back to expectedCagr / expectedMultiple.
    (analysis_dir / "CCC.json").write_text(
        json.dumps(
            {
                "symbol": "CCC",
                "model": {"preferences": {"horizon": 10, "riskFreeRate": 0.04}},
                "market": {"price": 100.0, "eps": 5.0},
                "risk": {"volatility": 0.18},
                "position": {"constraints": {"maxWeight": 0.40}},
                "scenarios": [
                    {
                        "id": "base",
                        "name": "Base",
                        "prob": 1.0,
                        "macroState": "global_normal",
                        "growth": {"epsCagr": 0.08},
                        "valuation": {"exitPe": 20.0},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    rc = portfolio_kelly.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--json",
            "--as-of",
            max(_build_weekday_prices(rets_a)),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    stress = {row["macroState"]: row for row in payload["macroStateStress"]}
    assert set(stress) == {"ai_capex_boom", "ai_capex_bust"}
    assert stress["ai_capex_boom"]["matchedTickers"] == ["AAA", "BBB"]
    current = stress["ai_capex_bust"]["current"]
    assert current["changeVsBaseline5y"] < 0
    assert payload["annualScenarioMeans"]["AAA"] < payload["targetCagrs"]["AAA"]
    assert payload["robust"]["adverseMeans"]["AAA"] < payload["annualScenarioMeans"]["AAA"] - 0.03
    assert current["stressedMultiple5y"] == pytest.approx(0.8 * 0.95**5 + 0.2 * 1.08**5, abs=5e-5)
    assert current["weightedStateCagr"] == pytest.approx(-0.024)
    expected_base = sum(
        w * (1 + payload["targetCagrs"][sym]) ** 5
        for sym, w in payload["allocations"]["current"]["weights"].items()
    )
    assert current["baselineMultiple5y"] == pytest.approx(expected_base, abs=6e-5)
    # Only shared (>=2 ticker) macroStates appear; global_normal (CCC only) is excluded.
    assert "global_normal" not in stress

    text = portfolio_kelly.format_portfolio_kelly_report(payload)
    assert "Shared Macro-State Stress Test" in text
    assert "ai_capex_bust" in text
    assert "CVaR95" in text
    assert "EffBets" in text
    assert "Universe corr PCA:" in text
    assert "$" not in text


def test_pca_concentration_and_daily_cvar_edge_and_orthogonal_cases() -> None:
    rng = np.random.default_rng(9)
    x = rng.normal(0.0, 0.01, size=120)
    # Orthogonal equal-vol returns -> ~2.0 effective bets, ~0.5 PC1 share
    y = rng.normal(0.0, 0.01, size=120)
    y = y - (np.dot(x, y) / np.dot(x, x)) * x
    y = y * (np.std(x, ddof=1) / np.std(y, ddof=1))
    ortho = np.column_stack([x, y])

    unweighted = portfolio_kelly.compute_pca_concentration(ortho)
    assert unweighted["pc1Share"] == pytest.approx(0.5, abs=0.02)
    assert unweighted["effectiveBets"] == pytest.approx(2.0, abs=0.05)

    equal_w = np.array([0.5, 0.5, 0.0], dtype=np.float64)
    weighted_eq = portfolio_kelly.compute_pca_concentration(ortho, equal_w)
    assert weighted_eq["effectiveBets"] == pytest.approx(2.0, abs=0.05)

    single_w = np.array([1.0, 0.0, 0.0], dtype=np.float64)
    weighted_one = portfolio_kelly.compute_pca_concentration(ortho, single_w)
    assert weighted_one == {"pc1Share": 1.0, "effectiveBets": 1.0}

    # Perfectly correlated pair -> ~1.0 effective bet
    collinear = np.column_stack([x, 2.0 * x])
    coll_pca = portfolio_kelly.compute_pca_concentration(collinear)
    assert coll_pca["pc1Share"] == pytest.approx(1.0, abs=1e-4)
    assert coll_pca["effectiveBets"] == pytest.approx(1.0, abs=1e-2)

    # Empirical daily CVaR(95%) equals mean of worst 5%
    sample = np.array([-0.10, -0.06, -0.02, 0.01, 0.02, 0.03] * 4, dtype=np.float64)
    assert portfolio_kelly.compute_daily_cvar(sample, alpha=0.05) == pytest.approx(-0.10, abs=1e-9)
    assert portfolio_kelly.compute_daily_cvar(np.array([], dtype=np.float64)) == 0.0


def test_portfolio_brb_bound_flat_return_is_zero() -> None:
    assert (
        portfolio_kelly.compute_portfolio_brb_bound(
            np.ones((20, 2), dtype=np.float64),
            np.array([0.5, 0.5], dtype=np.float64),
            max_drawdown=0.5,
        )
        == 0.0
    )


def _weekday_prices(start: str, values: list[float]) -> dict[str, float]:
    import pandas as pd

    dates = pd.bdate_range(start, periods=len(values))
    return {day.strftime("%Y-%m-%d"): value for day, value in zip(dates, values, strict=True)}


def test_aligned_returns_use_shared_dates_before_applying_lookback() -> None:
    prices = {
        "^GSPC": _weekday_prices("2026-01-05", [10, 10, 10, 10, 10]),
        "A": _weekday_prices("2026-01-05", [100, 101, 102, 103, 104]),
        "B": _weekday_prices("2026-01-06", [200, 202, 206, 210]),
    }

    dates, returns = portfolio_kelly.extract_aligned_daily_returns(
        prices, ["A", "B"], lookback_days=1, min_overlap_days=1
    )

    assert dates == ["2026-01-09"]
    assert returns.shape == (1, 2)
    assert returns[0].tolist() == pytest.approx([104 / 103 - 1, 210 / 206 - 1])


def test_zero_lookback_keeps_all_common_return_dates() -> None:
    prices = {
        "^GSPC": _weekday_prices("2026-01-05", [10, 10, 10, 10]),
        "A": _weekday_prices("2026-01-05", [100, 101, 102, 103]),
        "B": _weekday_prices("2026-01-05", [200, 201, 202, 203]),
    }

    dates, returns = portfolio_kelly.extract_aligned_daily_returns(
        prices, ["A", "B"], lookback_days=0, min_overlap_days=1
    )

    assert dates == ["2026-01-06", "2026-01-07", "2026-01-08"]
    assert returns.shape == (3, 2)


def test_weekday_returns_skip_missing_sessions_but_bridge_weekends() -> None:
    prices = {
        "2026-01-09": 100.0,
        "2026-01-12": 101.0,
        "2026-01-13": 102.0,
        "2026-01-15": 104.0,
        "2026-01-16": 105.0,
    }

    returns = portfolio_kelly._weekday_simple_returns(prices)

    assert returns == pytest.approx(
        {
            "2026-01-12": 0.01,
            "2026-01-13": 102 / 101 - 1,
            "2026-01-16": 105 / 104 - 1,
        }
    )


def test_weekday_returns_ignore_invalid_and_non_positive_prices() -> None:
    prices = {
        "2026-01-05": 100.0,
        "2026-01-06": float("nan"),
        "2026-01-07": 0.0,
        "2026-01-08": 104.0,
        "invalid-date": 105.0,
        "2026-01-09": 105.0,
    }

    returns = portfolio_kelly._weekday_simple_returns(prices)

    assert returns == pytest.approx({"2026-01-09": 105 / 104 - 1})


def test_aligned_returns_reject_symbols_without_common_dates() -> None:
    prices = {
        "^GSPC": _weekday_prices("2026-01-05", [10, 10, 10, 10, 10]),
        "A": _weekday_prices("2026-01-05", [100, 101]),
        "B": _weekday_prices("2026-01-08", [200, 202]),
    }

    with pytest.raises(ValueError, match="overlapping trading days"):
        portfolio_kelly.extract_aligned_daily_returns(prices, ["A", "B"], min_overlap_days=1)


def test_capped_simplex_rejects_infeasible_upper_bounds() -> None:
    with pytest.raises(ValueError, match="at least 1.0"):
        portfolio_kelly.project_capped_simplex(np.array([0.5, 0.5]), np.array([0.4, 0.5]))


def test_capped_simplex_with_caps_summing_to_one_returns_caps() -> None:
    upper = np.array([0.25, 0.75], dtype=np.float64)

    projected = portfolio_kelly.project_capped_simplex(np.array([0.5, 0.5]), upper)

    assert projected == pytest.approx(upper)
    assert float(np.sum(projected)) == pytest.approx(1.0)


def test_joint_brb_returns_full_kelly_when_constraint_does_not_bind() -> None:
    gross = np.full((30, 2), 1.01, dtype=np.float64)
    upper = np.ones(2, dtype=np.float64)

    full = portfolio_kelly.solve_penalized_kelly(gross, upper, lam=2.0, nu=0.0)
    constrained, nu = portfolio_kelly.solve_joint_brb_kelly(
        gross, upper, max_drawdown=0.2, drawdown_tolerance=0.03
    )

    assert nu == 0.0
    assert constrained == pytest.approx(full)


def test_brb_moment_returns_infinity_for_ruin_and_overflow() -> None:
    ruined = portfolio_kelly.brb_moment_portfolio(
        np.array([[0.0, 1.0], [0.5, 1.0]]), np.array([1.0, 0.0]), lam=2.0
    )
    overflow = portfolio_kelly.brb_moment_portfolio(
        np.array([[1e-100, 1.0], [1e-100, 1.0]]),
        np.array([1.0, 0.0]),
        lam=100.0,
    )

    assert np.isinf(ruined)
    assert np.isinf(overflow)


@pytest.mark.parametrize(
    ("daily_returns", "target_cagr"),
    [
        (np.array([[float("nan")], [0.01]]), 0.1),
        (np.array([[-1.1], [0.1]]), 0.1),
        (np.array([[0.01], [0.02]]), float("inf")),
    ],
)
def test_recentered_gross_returns_reject_invalid_inputs(
    daily_returns: np.ndarray, target_cagr: float
) -> None:
    with pytest.raises(ValueError):
        portfolio_kelly.build_recentered_gross_returns(daily_returns, [target_cagr])


def test_pca_constant_returns_use_conservative_fallback() -> None:
    result = portfolio_kelly.compute_pca_concentration(np.ones((20, 2), dtype=np.float64))

    assert result == {"pc1Share": 1.0, "effectiveBets": 1.0}


@pytest.mark.parametrize("alpha", [-0.1, 0.0, 1.01, float("nan")])
def test_daily_cvar_rejects_alpha_outside_unit_interval(alpha: float) -> None:
    with pytest.raises(ValueError, match="alpha"):
        portfolio_kelly.compute_daily_cvar(np.array([-0.1, 0.1]), alpha=alpha)


def test_daily_cvar_alpha_one_returns_the_full_sample_mean() -> None:
    result = portfolio_kelly.compute_daily_cvar(np.array([-0.1, 0.0, 0.2]), alpha=1.0)

    assert result == pytest.approx(0.1 / 3)


def test_analysis_with_no_selected_history_fails_with_clear_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        portfolio_kelly,
        "load_analysis_universe",
        lambda *_args, **_kwargs: ({}, {}, {}),
    )
    monkeypatch.setattr(portfolio_kelly, "_load_json_dict", lambda _path: {})

    with pytest.raises(ValueError, match="At least one symbol"):
        portfolio_kelly.analyze_portfolio_kelly(
            analysis_dir=tmp_path, root_data_dir=tmp_path, tickers=["MISSING"]
        )


def test_project_constrained_simplex_respects_overlapping_cluster_caps() -> None:
    upper = np.array([0.50, 0.50, 0.50, 1.0], dtype=np.float64)
    raw = np.array([0.45, 0.45, 0.45, 0.0], dtype=np.float64)
    cluster_caps = [((0, 1), 0.40), ((1, 2), 0.35)]
    proj = portfolio_kelly.project_constrained_simplex(raw, upper, cluster_caps)

    assert float(np.sum(proj)) == pytest.approx(1.0, abs=1e-9)
    assert np.all(proj >= -1e-9)
    assert np.all(proj <= upper + 1e-9)
    assert float(proj[0] + proj[1]) <= 0.40 + 1e-8
    assert float(proj[1] + proj[2]) <= 0.35 + 1e-8
    # Idempotence on already-feasible point
    reproj = portfolio_kelly.project_constrained_simplex(proj, upper, cluster_caps)
    assert np.allclose(reproj, proj, atol=1e-8)


def test_joint_brb_enforces_thematic_cluster_caps_from_risk_policy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)

    (root_data / "fund_data.json").write_text(
        json.dumps({"AAA": 100.0, "BBB": 100.0, "CCC": 100.0}), encoding="utf-8"
    )
    (root_data / "holdings_details.json").write_text(
        json.dumps(
            {
                "AAA": {"shares": "40", "average_price": "90"},
                "BBB": {"shares": "40", "average_price": "90"},
                "CCC": {"shares": "20", "average_price": "90"},
            }
        ),
        encoding="utf-8",
    )
    (analysis_dir / "risk_policy.json").write_text(
        json.dumps(
            {
                "thematicClusters": [
                    {
                        "id": "ai_capex",
                        "label": "AI Capex",
                        "tickers": ["AAA", "BBB"],
                        "warn": 0.30,
                        "critical": 0.45,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    days: list[str] = []
    cur = date(2024, 9, 1)
    while len(days) < 50:
        if cur.weekday() < 5:
            days.append(cur.isoformat())
        cur += timedelta(days=1)

    prices: dict[str, dict[str, float]] = {"AAA": {}, "BBB": {}, "CCC": {}}
    vals = {"AAA": 100.0, "BBB": 100.0, "CCC": 100.0}
    for idx, day in enumerate(days):
        r_a = 0.015 if idx % 2 == 0 else -0.011
        r_b = 0.014 if idx % 2 == 0 else -0.010
        r_c = -0.005 if idx % 2 == 0 else 0.009
        vals["AAA"] *= 1.0 + r_a
        vals["BBB"] *= 1.0 + r_b
        vals["CCC"] *= 1.0 + r_c
        for sym in ("AAA", "BBB", "CCC"):
            prices[sym][day] = round(vals[sym], 4)
    prices["^GSPC"] = prices["AAA"]
    (root_data / "historical_prices.json").write_text(json.dumps(prices), encoding="utf-8")

    for sym, cagr in [("AAA", 0.22), ("BBB", 0.20), ("CCC", 0.12)]:
        (analysis_dir / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "model": {"preferences": {"horizon": 5, "riskFreeRate": 0.04}},
                    "market": {"price": 100.0, "eps": 5.0},
                    "risk": {"volatility": 0.25},
                    "position": {"constraints": {"maxWeight": 0.30}},
                    "scenarios": [
                        {
                            "id": "base",
                            "name": "Base",
                            "prob": 1.0,
                            "growth": {"epsCagr": cagr},
                            "valuation": {"exitPe": 20.0},
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

    args = [
        "--data-dir",
        str(analysis_dir),
        "--root-data-dir",
        str(root_data),
        "--json",
        "--as-of",
        days[-1],
    ]
    assert portfolio_kelly.main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    fk_w = payload["allocations"]["jointFullKellyCapped"]["weights"]
    brb_w = payload["allocations"]["jointBrbCapped"]["weights"]
    assert fk_w["AAA"] + fk_w["BBB"] <= 0.30 + 1e-5
    assert brb_w["AAA"] + brb_w["BBB"] <= 0.30 + 1e-5
    assert len(payload["clusterCaps"]) == 1
    assert payload["clusterCaps"][0]["cap"] == 0.30
    assert payload["clusterCaps"][0]["currentWeight"] == pytest.approx(0.80, abs=1e-4)

    text = portfolio_kelly.format_portfolio_kelly_report(payload)
    assert "Thematic Cluster Caps:" in text
    assert "AI Capex (ai_capex, cap <= 30%)" in text

    prices_file = root_data / "historical_prices.json"
    prices_file.write_text(
        json.dumps({s: dict(list(data.items())[:-15]) for s, data in prices.items()})
    )
    assert portfolio_kelly.main(args) == 2
    error = capsys.readouterr()
    assert "Stale" in error.err and not error.out
    assert json.loads(error.err)["status"] == "unavailable"
    prices_file.write_text(json.dumps(prices))

    (analysis_dir / "risk_policy.json").write_text(
        json.dumps({"thematicClusters": [_cluster(warn=20)]})
    )
    assert portfolio_kelly.main(args) == 2
    error = capsys.readouterr()
    assert "cluster" in error.err and not error.out
    assert "cluster" in json.loads(error.err)["reason"]


def test_scaled_comparison_uses_scenario_residual_and_market_fallback() -> None:
    from scripts.analysis.sync_configs import recompute_derived

    cfg: dict[str, Any] = {
        "symbol": "AAA",
        "market": {"price": 100, "eps": 5, "volatility": 0.42},
        "model": {"preferences": {"horizon": 5, "kellyScale": 0.35}},
        "scenarios": [
            {"prob": 0.55, "growth": {"epsCagr": 0.23}, "valuation": {"exitPe": 20}},
            {"prob": 0.45, "growth": {"epsCagr": -0.07}, "valuation": {"exitPe": 20}},
        ],
    }
    recompute_derived(cfg)
    _, _, _, scaled, _ = portfolio_kelly._select_active_tickers({"AAA": cfg}, {"AAA": 1.0}, None)
    assert scaled[0] == pytest.approx(cfg["derived"]["kelly"]["scaledKelly"], abs=5e-5)
    cfg["market"].pop("volatility")
    with pytest.raises(ValueError, match="volatility"):
        portfolio_kelly._select_active_tickers({"AAA": cfg}, {"AAA": 1.0}, None)


@pytest.mark.parametrize("shares", ["1", "-3", "bad", "nan", None])
def test_missing_or_invalid_position_never_becomes_cash(shares: Any) -> None:
    with pytest.raises(ValueError, match="AAA"):
        portfolio_kelly._mark_universe({}, {}, {"AAA": {"shares": shares}})


def test_incomplete_universe_rejects_unpriced_invalid_or_omitted_positions() -> None:
    with pytest.raises(ValueError, match="AAA"):
        portfolio_kelly._mark_universe({"AAA": {"symbol": "AAA"}}, {}, {"AAA": {"shares": "1"}})
    with pytest.raises(ValueError, match="AAA"):
        portfolio_kelly._select_active_tickers({"AAA": {}}, {"AAA": 1.0}, None)
    with pytest.raises(ValueError, match="AAA"):
        portfolio_kelly._select_active_tickers({"AAA": {}}, {"AAA": 1.0}, ["BBB"])
    with pytest.raises(ValueError, match="Duplicate"):
        portfolio_kelly._select_active_tickers({}, {}, ["AAA", "AAA"])


def test_forecast_shock_keeps_portfolio_fixed_and_recomputes_bound() -> None:
    daily = np.array([[-0.015], [0.015]])
    weights = np.array([0.65, 0.35])
    rows = portfolio_kelly._forecast_sensitivity(daily, [0.13], weights, 0.04, 0.30)
    assert [r["annualHaircut"] for r in rows] == [0.01, 0.03, 0.05]
    gross = portfolio_kelly.build_recentered_gross_returns(daily, [0.10])
    assert rows[1]["initialWealthLossBound"] == pytest.approx(
        portfolio_kelly.compute_portfolio_brb_bound(gross, weights), abs=1e-6
    )
    assert rows[2]["initialWealthLossBound"] > rows[0]["initialWealthLossBound"]
    assert portfolio_kelly._forecast_sensitivity(daily, [-0.99], weights, 0.04, 0.30) == []


def test_transition_cost_is_self_financing():
    cash = np.array([0.0, 1.0])
    invested = np.array([1.0, 0.0])
    gross = np.ones((10, 2))
    estimate = portfolio_kelly._transition_cost(cash, invested, gross, 100, 0.3)
    assert estimate["costFraction"] == pytest.approx(1 - 1 / 1.01)
    assert estimate["tradedFraction"] == pytest.approx(1 / 1.01)
    assert portfolio_kelly._transition_cost(invested, cash, gross, 100, 0.3)[
        "costFraction"
    ] == pytest.approx(0.01)
    assert (
        portfolio_kelly._transition_cost(invested, invested, gross, 100, 0.3)["costFraction"] == 0
    )
    with pytest.raises(ValueError, match="Trading cost"):
        portfolio_kelly._transition_cost(invested, cash, gross, -1, 0.3)


def test_adverse_mass_transfer_respects_support_and_probability_budget():
    states = [(0.02, 0.6), (0.58, 0.2), (0.40, -0.2)]
    shifted = portfolio_kelly.adverse_states(states, 0.05)
    assert [p for p, _ in shifted] == pytest.approx([0, 0.55, 0.45])
    assert [r for _, r in states] == [r for _, r in shifted]
    assert [p for p, _ in portfolio_kelly.adverse_states(states, 1)] == pytest.approx([0, 0, 1])
    assert portfolio_kelly.adverse_states(states, 0) == states
    for bad in (-0.1, 1.01, float("nan")):
        with pytest.raises(ValueError, match="probability"):
            portfolio_kelly.adverse_states(states, bad)


def test_stress_resolve_enforces_post_cost_budget_and_constraints():
    daily = np.tile([[-0.045, -0.01], [0.05, 0.015]], (126, 1))
    base = portfolio_kelly.build_recentered_gross_returns(daily, [0.23, 0.13])
    gross = portfolio_kelly.stress_matrix(daily, [0.17, 0.08], 0.04)
    assert gross.shape == (253, 3)
    np.testing.assert_allclose(gross[-1], gross[:-1].min(axis=0))
    current = np.array([0.8, 0.2, 0.0])
    upper = np.array([0.45, 0.55, 1.0])
    caps = [([0, 1], 0.7)]
    fixed, _ = portfolio_kelly.solve_joint_brb_kelly(base, upper, cluster_caps=caps)
    weights, detail = portfolio_kelly.solve_stressed_brb(
        gross, upper, current, fixed, caps, 0.3, 0.05, 50
    )
    assert sum(weights) == pytest.approx(1)
    assert np.all(weights <= upper + 1e-9) and weights.min() >= 0
    assert weights[:-1].sum() <= 0.7 + 1e-9
    assert detail["fixedWeightsBound"] > 0.05
    assert detail["moment"] <= 1.0
    assert 0 < detail["remainingLossBudget"] < 0.3
    assert detail["transition"]["initialWealthLossBound"] <= 0.05
    with pytest.raises(ValueError, match="budget"):
        portfolio_kelly.solve_stressed_brb(gross, upper, current, fixed, caps, 0.3, 0.05, 3000)


def test_brb_refuses_an_unattainable_bound_and_non_finite_scenarios():
    with pytest.raises(ValueError, match="infeasible"):
        portfolio_kelly.solve_joint_brb_kelly(np.array([[0.8], [0.9]]), np.ones(1))
    with pytest.raises(ValueError, match="finite"):
        portfolio_kelly.solve_joint_brb_kelly(np.array([[1], [np.nan]]), np.ones(1))


def test_shortfall_uses_exact_fractional_tail_mass():
    sample = np.array([-0.20, -0.10, -0.10, 0.0, 0.1])
    assert portfolio_kelly.compute_daily_cvar(sample, alpha=0.3) == pytest.approx(-0.25 / 1.5)


def test_preserve_post_holiday_moves_and_reject_stale_or_missing_sessions():
    days = ["2026-01-16", "2026-01-20", "2026-01-21", "2026-01-22", "2026-01-23"]
    prices = {
        "^GSPC": dict.fromkeys(days, 1.0),
        "A": dict(zip(days, [10, 8, 9, 10, 11], strict=True)),
    }
    prices["A"].pop(days[2])
    keys, matrix = portfolio_kelly.extract_aligned_daily_returns(prices, ["A"], min_overlap_days=1)
    assert keys == [days[1], days[-1]]
    np.testing.assert_allclose(matrix[:, 0], [-0.2, 0.1])
    prices["A"].pop(days[-1])
    with pytest.raises(ValueError, match="Stale"):
        portfolio_kelly.extract_aligned_daily_returns(prices, ["A"], min_overlap_days=1)


def test_simplex_solver_finds_deterministic_dominance_and_rejects_truncated_fit():
    gross = np.tile([1.0003, 1.0002, 1.0001], (252, 1))
    upper = np.array([0.3, 0.4, 1.0])
    targets, _ = portfolio_kelly.solve_joint_brb_kelly(gross, upper, cluster_caps=[([0, 1], 0.5)])
    np.testing.assert_allclose(targets, [0.3, 0.2, 0.5], atol=1e-9)
    with pytest.raises(ValueError, match="stationary"):
        portfolio_kelly.solve_penalized_kelly(gross, upper, 8, 0, max_iters=1)
    with pytest.raises(ValueError, match="infeasible"):
        portfolio_kelly.project_constrained_simplex(
            np.array([1, 1, 1.0]), np.ones(3), [([0, 1], 0.1), ([1, 2], 0.1)]
        )


def test_machine_noise_cannot_buy_a_zero_premium_asset():
    daily = np.zeros((20, 2))
    daily[15, 1] = 0.05859375
    gross = portfolio_kelly.build_recentered_gross_returns(daily, [0, 0], 0)
    allocation, _ = portfolio_kelly.solve_joint_brb_kelly(gross, np.ones(3), 0.25, 0.25)
    np.testing.assert_array_equal(allocation, [0, 0, 1])
    assert portfolio_kelly.compute_portfolio_brb_bound(gross, allocation, 0.25) == 0


@pytest.mark.parametrize("cap", [([0, 0], 0.5), ([0], -0.5), ([3], 0.5)])
def test_invalid_cluster_constraints_cannot_be_silently_dropped(cap):
    with pytest.raises(ValueError, match="cluster cap"):
        portfolio_kelly.project_constrained_simplex(np.ones(3), np.ones(3), [cap])


def test_joint_fit_does_not_reach_back_across_gaps_or_lag_the_benchmark():
    days = ["2026-01-16", "2026-01-20"]
    history = {"A": {days[-1]: 100}, "^GSPC": {"invalid-day": 300, "2026-01-24": 301}}
    portfolio_kelly._require_current_window(days, history, ["A"], as_of=date(2026, 1, 20))
    with pytest.raises(ValueError, match="Missing session"):
        portfolio_kelly._require_current_window(days + ["2026-01-22"], history, ["A"])
    history["^GSPC"]["2026-01-21"] = 302
    with pytest.raises(ValueError, match="ends before"):
        portfolio_kelly._require_current_window(days, history, ["A"], as_of=date(2026, 1, 20))


def test_missing_reference_session_does_not_define_a_new_holiday():
    days = ["2026-01-16", "2026-01-20", "2026-01-21", "2026-01-22", "2026-01-23"]
    levels = dict(zip(days, [4, 3, 8, 10, 12], strict=True))
    market = dict(levels)
    market.pop(days[2])
    prices = {"A": levels, "^GSPC": market}
    keys, matrix = portfolio_kelly.extract_aligned_daily_returns(prices, ["A"], min_overlap_days=1)
    assert keys == [days[1], days[4]]
    np.testing.assert_allclose(matrix[:, 0], [-0.25, 0.2])
    with pytest.raises(ValueError, match="Missing session"):
        portfolio_kelly._require_current_window(keys, prices, ["A"])
    with pytest.raises(ValueError, match="Invalid joint"):
        portfolio_kelly.extract_aligned_daily_returns(prices, ["A"], lookback_days=-1)


def _stress_fixture():
    return dict(
        model={"preferences": {"horizon": 5}},
        market={"eps": 10, "price": 100},
        scenarios=[
            dict(id="bull", prob=0.6, exitPe=20, epsCagr=0),
            dict(id="bear", prob=0.4, valuation=dict(exitPe=5), epsCagr=0),
        ],
    )


def test_empirical_tail_preserves_fractional_mass_and_peak_loss():
    pk = portfolio_kelly
    assert pk.compute_daily_cvar(np.array([-0.3, -0.1, -0.1, 0.1, 0.2]), 0.3) == pytest.approx(
        -0.35 / 1.5
    )
    daily = np.array([[-0.2, 0.1], [0.5, 0.1], [-0.3, -0.1], [-0.1, -0.2]])
    weights = np.array([1.0, 0.0, 0.0])
    raw = pk._path_risk(daily, weights, 0.0, True)
    assert raw["peakToTroughLoss"] == pytest.approx(1 - 0.7 * 0.9)
    assert raw["worstJointSession"] == pytest.approx(-0.3)
    assert raw["allRiskyDownSessions"] == 3
    assert pk._path_risk(daily, weights, 0.0, False)["peakToTroughLoss"] is None
    cash = pk._path_risk(daily, np.array([0.0, 0.0, 1.0]), 0.04, True)
    assert cash["worstJointSession"] is None and cash["peakToTroughLoss"] == 0


def test_annualization_and_named_probability_sensitivities_are_pure():
    cfg = _stress_fixture()
    original = json.dumps(cfg)
    result = portfolio_kelly._stress_targets(cfg)
    assert result["annualizedExpectedTerminal"] == pytest.approx(1.4**0.2 - 1)
    assert result["annualMeanDown3pp"] == pytest.approx(0.6 * 2**0.2 + 0.4 * 0.5**0.2 - 1.03)
    assert result["exitPeDown10"] == pytest.approx(0.6 * 1.8**0.2 + 0.4 * 0.45**0.2 - 1)
    assert result["exitPeUp10"] == pytest.approx(0.6 * 2.2**0.2 + 0.4 * 0.55**0.2 - 1)
    assert result["bullToBear5pp"] == pytest.approx(0.55 * 2**0.2 + 0.45 * 0.5**0.2 - 1)
    assert json.dumps(cfg) == original
    cfg["scenarios"][0]["prob"] = 0.01
    cfg["scenarios"][1]["prob"] = 0.99
    assert portfolio_kelly._stress_targets(cfg)["bullToBear5pp"] is None
    with pytest.raises(ValueError, match="stress"):
        portfolio_kelly._stress_targets({})


def test_fixed_and_refitted_sensitivity_obey_calendar_and_caps():
    from scripts.utils.market_sessions import sessions

    pk = portfolio_kelly
    days = [str(d.date()) for d in sessions(date(2024, 1, 1), date(2026, 2, 1))][-504:]
    x = np.random.default_rng(18).normal(0.001, 0.017, (504, 1))
    w = np.array([0.25, 0.75])
    inputs = dict(
        configs={"X": _stress_fixture()},
        selected=["X"],
        annual_means=[0.12],
        days=days,
        history=x,
        baseline=x[-252:],
        current=w,
        optimized=w,
        upper=np.array([0.5, 1.0]),
        caps=[((0,), 0.4)],
        rate=0.04,
        loss=0.30,
        tolerance=0.05,
    )
    result = pk._risk_sensitivity(**inputs)
    for n in (126, 252, 504):
        case = result["cases"][f"{n}Sessions"]
        gross = pk.build_recentered_gross_returns(x[-n:], [0.12], 0.04)
        assert case["fixedBound"] == pytest.approx(
            pk.compute_portfolio_brb_bound(gross, w, 0.3), abs=1e-6
        )
        assert case["refitWeights"]["X"] <= 0.400001
        assert case["refitBound"] <= 0.050001
        assert case["start"] == days[-n]
    gaps = pk._risk_sensitivity(
        **{**inputs, "days": days[:-5] + days[-4:], "history": np.delete(x, -5, axis=0)}
    )
    assert all("unavailable" in gaps["cases"][f"{n}Sessions"] for n in (126, 252, 504))
    assert gaps["historical"]["optimized"]["peakToTroughLoss"] is None


def _cluster(**changes):
    return dict(id="ai", label="AI", tickers=["AAA", "BBB"], warn=0.20, critical=0.40) | changes


@pytest.mark.parametrize(
    "changes",
    [
        {"warn": 20},
        {"warn": 10**400},
        {"warn": -0.1},
        {"warn": "0.2"},
        {"warn": True},
        {"critical": 1.01},
        {"critical": 0.10},
        {"critical": False},
        {"id": ""},
        {"label": None},
        {"tickers": ["AAA", "aaa"]},
        {"tickers": ["AAA", " "]},
        {"tickers": []},
        {"tickers": "AAA"},
    ],
)
def test_malformed_cluster_cannot_remove_a_limit(changes):
    with pytest.raises(ValueError, match="cluster"):
        portfolio_kelly._extract_cluster_caps({"thematicClusters": [_cluster(**changes)]}, ["AAA"])


def test_policy_schema_rejects_wrong_units_and_duplicate_members():
    import jsonschema

    schema = json.loads(Path("schemas/risk_policy.schema.json").read_text())
    validate = jsonschema.Draft202012Validator(schema["$defs"]["ThematicCluster"])
    validate.validate(_cluster())
    for bad in [
        _cluster(warn=-0.1),
        _cluster(warn=20),
        _cluster(critical=40),
        _cluster(tickers=["A", "A"]),
    ]:
        assert not validate.is_valid(bad)


def test_policy_requires_explicit_clusters_and_distinct_identifiers():
    extract = portfolio_kelly._extract_cluster_caps
    for policy in (
        {},
        {"thematicClusters": [None]},
        {"thematicClusters": [_cluster(), _cluster()]},
    ):
        with pytest.raises(ValueError, match="cluster"):
            extract(policy, ["AAA"])
    assert extract({"thematicClusters": []}, ["AAA"]) == ([], [])
    assert extract({"thematicClusters": [_cluster()]}, ["CCC"]) == ([], [])


@pytest.mark.parametrize("text", [None, "{", "[]", '{"thematicClusters":[],"thematicClusters":[]}'])
def test_bad_policy_input_stops_optimization_before_a_weight_is_published(tmp_path, text):
    (tmp_path / "historical_prices.json").write_text("{}")
    if text is not None:
        (tmp_path / "risk_policy.json").write_text(text)
    with pytest.raises(ValueError, match="risk_policy.json"):
        portfolio_kelly.analyze_portfolio_kelly(analysis_dir=tmp_path, root_data_dir=tmp_path)


@pytest.mark.parametrize("reference", [None, {}])
def test_missing_reference_cannot_pass_for_a_complete_window(reference):
    quotes = {"A": _weekday_prices("2026-01-05", [10, 11, 12])}
    if reference is not None:
        quotes["^GSPC"] = reference
    with pytest.raises(ValueError, match="GSPC"):
        portfolio_kelly.extract_aligned_daily_returns(quotes, ["A"], min_overlap_days=1)


def test_joint_window_must_reach_the_latest_completed_session(monkeypatch):
    prices = _weekday_prices("2026-01-05", [10, 11, 12, 13, 14])
    history = {"A": prices, "^GSPC": prices}
    days, _ = portfolio_kelly.extract_aligned_daily_returns(history, ["A"], min_overlap_days=1)
    monkeypatch.setattr(portfolio_kelly, "_latest_completed_session", lambda: date(2026, 1, 30))
    with pytest.raises(ValueError, match="Stale"):
        portfolio_kelly._require_current_window(days, history, ["A"])
    for as_of in (date(2026, 1, 9), date(2026, 1, 11)):
        portfolio_kelly._require_current_window(days, history, ["A"], as_of=as_of)
    with pytest.raises(ValueError, match="future"):
        portfolio_kelly._require_current_window(days, history, ["A"], as_of=date(2027, 1, 1))


@pytest.mark.parametrize(
    ("instant", "closed"),
    [
        (datetime(2026, 1, 20, 15, 59), date(2026, 1, 16)),
        (datetime(2026, 1, 20, 16), date(2026, 1, 20)),
        (datetime(2026, 11, 27, 13), date(2026, 11, 27)),
        (datetime(2026, 11, 29, 10), date(2026, 11, 27)),
    ],
)
def test_close_clock_handles_weekends_holidays_and_early_closes(monkeypatch, instant, closed):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.replace(tzinfo=tz)

    monkeypatch.setattr(portfolio_kelly, "datetime", Clock)
    assert portfolio_kelly._latest_completed_session() == closed


def test_macro_stress_conditions_on_wealth_and_not_scenario_order():
    cfg = _stress_fixture()
    cfg["model"]["preferences"]["horizon"] = 1
    cfg["scenarios"] = [
        dict(id=str(i), prob=p, macroState=state, epsCagr=0, exitPe=pe)
        for i, (p, state, pe) in enumerate(
            [(0.2, "slow", 4), (0.3, "slow", 16), (0.5, "steady", 10)]
        )
    ]
    allocations = {"current": {"weights": {"AAA": 0.6, "BBB": 0.4}, "cashWeight": 0}}

    def stress():
        return portfolio_kelly.compute_macro_state_stress(
            {"AAA": cfg, "BBB": cfg}, ["AAA", "BBB"], allocations
        )

    result = stress()
    cfg["scenarios"].reverse()
    assert stress() == result
    slow = next(r["current"] for r in result if r["macroState"] == "slow")
    multiple = (0.2 * 0.4**5 + 0.3 * 1.6**5) / 0.5
    assert slow["stressedMultiple5y"] == pytest.approx(multiple, abs=5e-5)
    assert slow["weightedStateCagr"] == pytest.approx(multiple**0.2 - 1, abs=5e-5)


def test_unique_zero_probability_stress_remains_an_explicit_condition():
    cfg = _stress_fixture()
    cfg["scenarios"][0].update(prob=1.0)
    cfg["scenarios"][1].update(prob=0.0, macroState="shock")
    _, profile = portfolio_kelly._extract_ticker_macro_profile(cfg)
    assert profile["shock"] == pytest.approx(0.5**0.2 - 1)
    cfg["scenarios"].append(dict(cfg["scenarios"][1], id="other"))
    with pytest.raises(ValueError, match="zero probability"):
        portfolio_kelly._extract_ticker_macro_profile(cfg)
