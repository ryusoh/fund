"""Tests for scripts.analysis.portfolio_kelly."""

from __future__ import annotations

import json
from pathlib import Path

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
    from datetime import date, timedelta

    cur = date(2026, 9, 1)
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
        json.dumps({"AAA": prices_a, "BBB": prices_b}), encoding="utf-8"
    )

    for sym, cagr, vol in [("AAA", 0.14, 0.25), ("BBB", 0.12, 0.20)]:
        (analysis_dir / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "model": {"preferences": {"horizon": 5, "riskFreeRate": 0.04}},
                    "market": {"price": 100.0 if sym == "AAA" else 50.0, "eps": 5.0},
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
            "--json",
        ]
    )
    assert rc == 0
    raw_json = capsys.readouterr().out
    payload = json.loads(raw_json)
    assert payload["tickers"] == ["AAA", "BBB"]
    assert "jointBrbCapped" in payload["allocations"]
    assert "$" not in raw_json
    assert "12345" not in raw_json
    assert "67890" not in raw_json

    rc_text = portfolio_kelly.main(
        [
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
        ]
    )
    assert rc_text == 0
    text_out = capsys.readouterr().out
    assert "Joint BRB (capped)" in text_out
    assert "$" not in text_out


def test_macro_state_stress_shared_cluster_and_orthogonal_fallback(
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
                "AAA": {"shares": "40", "average_price": "80"},
                "BBB": {"shares": "40", "average_price": "80"},
                "CCC": {"shares": "20", "average_price": "80"},
            }
        ),
        encoding="utf-8",
    )
    from datetime import date, timedelta

    def _build_weekday_prices(rets: list[float]) -> dict[str, float]:
        out: dict[str, float] = {}
        cur = date(2026, 9, 1)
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
            }
        ),
        encoding="utf-8",
    )

    for sym, exit_pe in [("AAA", 20.0), ("BBB", 20.0)]:
        (analysis_dir / f"{sym}.json").write_text(
            json.dumps(
                {
                    "symbol": sym,
                    "model": {"preferences": {"horizon": 5, "riskFreeRate": 0.04}},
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
                            "valuation": {"exitPe": exit_pe},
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
                "model": {"preferences": {"horizon": 5, "riskFreeRate": 0.04}},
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
        ["--data-dir", str(analysis_dir), "--root-data-dir", str(root_data), "--json"]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    stress = {row["macroState"]: row for row in payload["macroStateStress"]}
    assert set(stress) == {"ai_capex_boom", "ai_capex_bust"}
    assert stress["ai_capex_boom"]["matchedTickers"] == ["AAA", "BBB"]
    assert stress["ai_capex_bust"]["current"]["drawdownVsBaseline5y"] < 0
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
