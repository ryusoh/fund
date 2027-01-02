"""Tests for scripts/analysis/belief_gap.py."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import belief_gap
from scripts.analysis.kelly_math import compute_residual_volatility, solve_gh7_kelly


def _make_config(
    symbol: str = "TST",
    *,
    price: float = 100.0,
    eps: float = 5.0,
    forward_eps: float | None = 5.2,
    horizon: int = 5,
    target_cagr: float = 0.12,
    benchmark: float = 0.065,
    volatility: float = 0.30,
    dividend_yield: float = 1.0,
    max_weight: float = 0.30,
    shares: float = 100.0,
    belief_as_of: str = "2026-11-20T00:00:00Z",
    journal_action: str = "HOLD",
    journal_date: str = "2026-11-20",
    ev: float | None = 1000.0,
    mc: float | None = 1000.0,
    with_drivers: bool = False,
) -> dict[str, Any]:
    base_scen: dict[str, Any] = {
        "id": "base",
        "name": "Base",
        "prob": 0.50,
        "growth": {"epsCagr": 0.10},
        "valuation": {"exitPe": 20.0},
    }
    if with_drivers:
        base_scen["drivers"] = {
            "derivedRevenueB": 10.0,
            "derivedEps": 7.0,
            "revenueBuild": [
                {"id": "core", "label": "Core", "valueB": 7.0, "inputs": {}, "sources": ["10-K"]},
                {"id": "edge", "label": "Edge", "valueB": 3.0, "inputs": {}, "sources": ["call"]},
            ],
        }

    return {
        "symbol": symbol,
        "name": f"{symbol} Corp",
        "model": {
            "preferences": {
                "horizon": horizon,
                "targetCagr": target_cagr,
                "benchmark": {"type": "annualReturn", "value": benchmark, "name": "SP500"},
                "kellyScale": 0.5,
                "overrides": {},
            }
        },
        "market": {
            "price": price,
            "eps": eps,
            "forwardEps": forward_eps,
            "dividendYield": dividend_yield,
            "enterpriseValue": ev,
            "marketCap": mc,
        },
        "risk": {"volatility": volatility},
        "position": {
            "shares": shares,
            "constraints": {"minWeight": 0.0, "maxWeight": max_weight},
        },
        "scenarios": [
            {
                "id": "bull",
                "name": "Bull",
                "prob": 0.25,
                "growth": {"epsCagr": 0.20},
                "valuation": {"exitPe": 28.0},
            },
            base_scen,
            {
                "id": "bear",
                "name": "Bear",
                "prob": 0.25,
                "growth": {"epsCagr": 0.00},
                "valuation": {"exitPe": 12.0},
            },
        ],
        "belief_state": {
            "confidence": 0.8,
            "thesis_intact_probability": 0.85,
            "as_of": belief_as_of,
            "open_questions": ["Will margins hold?"],
        },
        "predictions": [
            {
                "id": "pred-open",
                "claim": "FY26 margin > 20%",
                "target_date": "2026-12-15",
                "probability": 0.7,
                "resolved": False,
            },
            {
                "id": "pred-done",
                "claim": "Already resolved",
                "target_date": "2026-10-01",
                "probability": 0.6,
                "resolved": True,
                "outcome": True,
            },
        ],
        "decision_journal": [
            {
                "date": "2026-09-01",
                "action": "EXIT",
                "review_date": "2026-10-01",
            },
            {
                "date": journal_date,
                "action": journal_action,
                "review_date": "2027-01-31",
            },
        ],
        "industry_thesis": "docs/thesis/industry/ai-networking.md",
    }


def test_price_inversion_round_trip_and_dual_anchor() -> None:
    cfg = _make_config(price=95.0, eps=5.0, dividend_yield=1.0)
    report = belief_gap.analyze_ticker_gap(
        "TST",
        {"TST": cfg},
        {},
        {"TST": {"shares": "100"}},
        as_of=date(2026, 11, 29),
    )

    assert len(report["priceInversions"]) == 2
    primary, secondary = report["priceInversions"]
    assert primary["anchor"] == "V_buy"
    assert secondary["anchor"] == "V_fair"
    assert primary["tailFlags"] == []

    horizon = 5.0
    div = 0.01
    eps = 5.0
    r_tgt = 0.12
    tv_target = 95.0 * ((1 + r_tgt) ** horizon)

    # Round-trip g_base*
    g_base_star = primary["impliedBaseEpsCagr"]
    assert g_base_star is not None
    tv_reconstructed_g = (
        0.25 * eps * (1.20**horizon) * 28.0 * ((1 + div) ** horizon)
        + 0.50 * eps * ((1 + g_base_star) ** horizon) * 20.0 * ((1 + div) ** horizon)
        + 0.25 * eps * (1.00**horizon) * 12.0 * ((1 + div) ** horizon)
    )
    assert math.isclose(tv_reconstructed_g, tv_target, rel_tol=1e-6)

    # Round-trip p_bear*
    p_bear_star = primary["impliedBearProb"]
    assert p_bear_star is not None
    scale = (1.0 - p_bear_star) / 0.75
    tv_reconstructed_p = (
        0.25 * scale * eps * (1.20**horizon) * 28.0 * ((1 + div) ** horizon)
        + 0.50 * scale * eps * (1.10**horizon) * 20.0 * ((1 + div) ** horizon)
        + p_bear_star * eps * (1.00**horizon) * 12.0 * ((1 + div) ** horizon)
    )
    assert math.isclose(tv_reconstructed_p, tv_target, rel_tol=1e-6)

    # Round-trip uniform growth shift dg*
    dg_star = primary["uniformGrowthShift"]
    assert dg_star is not None
    tv_reconstructed_dg = sum(
        s["prob"]
        * eps
        * ((1 + s["growth"]["epsCagr"] + dg_star) ** horizon)
        * s["valuation"]["exitPe"]
        * ((1 + div) ** horizon)
        for s in cfg["scenarios"]
    )
    assert math.isclose(tv_reconstructed_dg, tv_target, rel_tol=1e-6)

    # Round-trip exitPe_base*
    pe_star = primary["impliedBaseExitPe"]
    assert pe_star is not None
    tv_reconstructed_pe = (
        0.25 * eps * (1.20**horizon) * 28.0 * ((1 + div) ** horizon)
        + 0.50 * eps * (1.10**horizon) * pe_star * ((1 + div) ** horizon)
        + 0.25 * eps * (1.00**horizon) * 12.0 * ((1 + div) ** horizon)
    )
    assert math.isclose(tv_reconstructed_pe, tv_target, rel_tol=1e-6)


def test_unmodeled_tail_bounds_and_impossible_base_only() -> None:
    # Bear TV = 5 * 1^5 * 12 * 1^5 = 60 -> V_buy = 60 / 1.12^5 = 34.05
    cheap_cfg = _make_config(price=25.0, dividend_yield=0.0)
    cheap_rep = belief_gap.analyze_ticker_gap(
        "TST", {"TST": cheap_cfg}, {}, {}, as_of=date(2026, 11, 29)
    )
    inv_cheap = cheap_rep["priceInversions"][0]
    assert "UNMODELED_LEFT_TAIL" in inv_cheap["tailFlags"]
    assert inv_cheap["impliedBearProb"] is not None and inv_cheap["impliedBearProb"] > 1.0
    assert inv_cheap["impliedBaseEpsCagr"] is None

    # Bull TV = 5 * 1.2^5 * 28 = 348.36 -> V_buy = 348.36 / 1.12^5 = 197.67
    rich_cfg = _make_config(price=250.0, dividend_yield=0.0)
    rich_rep = belief_gap.analyze_ticker_gap(
        "TST", {"TST": rich_cfg}, {}, {}, as_of=date(2026, 11, 29)
    )
    inv_rich = rich_rep["priceInversions"][0]
    assert "UNMODELED_RIGHT_TAIL" in inv_rich["tailFlags"]
    assert inv_rich["impliedBearProb"] is not None and inv_rich["impliedBearProb"] < 0.0


def test_kelly_inversion_round_trip_and_unreachable() -> None:
    # Two-holding portfolio where TST is 40% (cap 30%, so inversion targets 30%)
    tst = _make_config(symbol="TST", price=90.0, volatility=0.55, max_weight=0.30, shares=40.0)
    other = _make_config(symbol="OTH", price=100.0, shares=60.0)
    holdings = {"TST": {"shares": "40"}, "OTH": {"shares": "60"}}
    rep = belief_gap.analyze_ticker_gap(
        "TST", {"TST": tst, "OTH": other}, {}, holdings, as_of=date(2026, 11, 29)
    )

    kelly = rep["kellyInversion"]
    assert kelly is not None
    assert kelly["triggered"] is True
    assert math.isclose(kelly["currentWeight"], 40 * 90 / (40 * 90 + 60 * 100), rel_tol=1e-6)
    target_w = kelly["targetWeightForInversion"]
    assert math.isclose(target_w, 0.30, rel_tol=1e-6)

    sig_star = kelly["impliedVolatility"]
    assert sig_star is not None
    states = [
        (o["prob"], o["totalReturnCagr"])
        for o in belief_gap._build_scenario_outcomes(tst, 5.0, 90.0, 5.0, 0.01) or []
    ]
    fk_at_sig = solve_gh7_kelly(states, compute_residual_volatility(sig_star, states), 0.04, 1.0)
    assert fk_at_sig is not None
    assert math.isclose(fk_at_sig * 0.5, target_w, abs_tol=1e-4)

    dg_k_star = kelly["impliedKellyGrowthShift"]
    assert dg_k_star is not None
    states_dg = [
        (o["prob"], o["totalReturnCagr"])
        for o in belief_gap._build_scenario_outcomes(tst, 5.0, 90.0, 5.0, 0.01, dg=dg_k_star) or []
    ]
    fk_at_dg = solve_gh7_kelly(states_dg, compute_residual_volatility(0.55, states_dg), 0.04, 1.0)
    assert fk_at_dg is not None
    assert math.isclose(fk_at_dg * 0.5, target_w, abs_tol=1e-4)

    # Unreachable sigma when target exceeds kellyScale * 1.0 (0.50) or w_curr == 0
    zero_rep = belief_gap.analyze_ticker_gap(
        "TST", {"TST": _make_config(shares=0.0)}, {}, {}, as_of=date(2026, 11, 29)
    )
    assert zero_rep["kellyInversion"] is not None
    assert zero_rep["kellyInversion"]["triggered"] is False
    assert zero_rep["kellyInversion"]["impliedVolatility"] is None


def test_hygiene_flags_and_eig_sensitivities() -> None:
    cfg = _make_config(
        price=75.0,
        eps=5.0,
        forward_eps=8.0,  # +60% -> FWD_EPS_DIVERGENCE
        ev=400.0,
        mc=1000.0,  # 0.40x -> EV_MC_DISTORTION
        max_weight=0.25,
        shares=100.0,  # 100% weight -> CAP_BREACH
        belief_as_of="2026-09-01T00:00:00Z",  # > 30d stale -> JOURNAL_ACTION_CONFLICT
        journal_action="WATCH",  # WATCH while in BUY zone -> JOURNAL_ACTION_CONFLICT
        with_drivers=True,  # Base 10% CAGR -> 8.05 EPS vs derivedEps 7.0 -> DRIVER_SCENARIO_DRIFT
    )
    rep = belief_gap.analyze_ticker_gap(
        "TST", {"TST": cfg}, {}, {"TST": {"shares": "100"}}, as_of=date(2026, 11, 29)
    )
    codes = {f["code"] for f in rep["hygieneFlags"]}
    assert codes == {
        "FWD_EPS_DIVERGENCE",
        "DRIVER_SCENARIO_DRIFT",
        "EV_MC_DISTORTION",
        "CAP_BREACH",
        "JOURNAL_ACTION_CONFLICT",
    }

    fwd_flag = next(f for f in rep["hygieneFlags"] if f["code"] == "FWD_EPS_DIVERGENCE")
    assert fwd_flag["counterfactualBuyPrice"] is not None
    assert fwd_flag["counterfactualBuyPrice"] > rep["valuation"]["bands"]["buy"]

    # EIG sensitivities sorted descending
    shares = [s["wealthShare"] for s in rep["scenarioSensitivities"]]
    assert shares == sorted(shares, reverse=True)
    assert math.isclose(sum(shares), 1.0, rel_tol=1e-6)
    drv = rep["driverSensitivities"]
    assert [d["id"] for d in drv] == ["core", "edge"]
    assert math.isclose(drv[0]["revenueShare"], 0.70, rel_tol=1e-6)


@pytest.mark.parametrize("first", [4.0, 9.0])
def test_first_year_eps_changes_timing_only(first: float) -> None:
    growth = dict(epsCagr=0.10, nearTermYears=2.0, nearTermCagr=0.20)
    anchored = dict(growth, firstYearEps=first)
    project = belief_gap.resolve_scenario_eps_at_time
    assert project(5.0, anchored, 0, 5) == 5.0
    assert project(5.0, anchored, 0.5, 5) == pytest.approx(math.sqrt(5 * first))
    assert project(5.0, anchored, 1, 5) == pytest.approx(first)
    assert project(5.0, anchored, 1.5, 5) == pytest.approx(math.sqrt(first * 7.2))
    assert project(5.0, anchored, 1, 5, dg=0.06) == pytest.approx(first * 1.05)
    for elapsed in (2, 3, 5):
        for shock in (-0.01, 0.0, 0.01):
            assert project(5.0, anchored, elapsed, 5, dg=shock) == project(
                5.0, growth, elapsed, 5, dg=shock
            )


def test_first_year_driver_uses_anchored_earnings() -> None:
    cfg = _make_config(horizon=5, with_drivers=True)
    base = cfg["scenarios"][1]
    base["growth"].update(nearTermYears=2.0, nearTermCagr=0.20, firstYearEps=7.5)
    base["drivers"].update(horizonYears=1.0, derivedEps=7.5)
    result = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, as_of=date(2026, 11, 29))
    assert "DRIVER_SCENARIO_DRIFT" not in {f["code"] for f in result["hygieneFlags"]}


def test_driver_drift_uses_explicit_horizon_and_two_stage_growth() -> None:
    cfg = _make_config(horizon=7, with_drivers=True)
    base = cfg["scenarios"][1]
    base["growth"].update({"epsCagr": 0.0883, "nearTermCagr": 0.2301, "nearTermYears": 2.0})
    base["drivers"]["horizonYears"] = 5.0
    driver_eps = 5.0 * (1.2301**2) * (1.0883**3)
    base["drivers"]["derivedEps"] = driver_eps

    aligned = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, as_of=date(2026, 11, 29))
    assert "DRIVER_SCENARIO_DRIFT" not in {f["code"] for f in aligned["hygieneFlags"]}

    base["drivers"]["derivedEps"] = driver_eps * 1.20
    drifted = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, as_of=date(2026, 11, 29))
    flag = next(f for f in drifted["hygieneFlags"] if f["code"] == "DRIVER_SCENARIO_DRIFT")
    assert "at 5y" in flag["detail"]
    assert f"${driver_eps:.2f}" in flag["detail"]


def test_price_source_parity_and_snapshot_only(tmp_path: Path) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "TST.json").write_text(json.dumps(_make_config(price=100.0)), encoding="utf-8")
    (analysis_dir / "TST.history.json").write_text(json.dumps({"symbol": "TST"}), encoding="utf-8")
    (analysis_dir / "index.json").write_text(json.dumps({"tickers": []}), encoding="utf-8")
    (tmp_path / "fund_data.json").write_text(json.dumps({"TST": 120.0}), encoding="utf-8")
    (tmp_path / "holdings_details.json").write_text(
        json.dumps({"TST": {"shares": "10"}}), encoding="utf-8"
    )

    live_reports = belief_gap.analyze_portfolio_gaps(
        analysis_dir, snapshot_only=False, as_of=date(2026, 11, 29)
    )
    assert len(live_reports) == 1
    assert live_reports[0]["price"] == 120.0
    assert live_reports[0]["priceSource"] == "static_fund_data"

    snap_reports = belief_gap.analyze_portfolio_gaps(
        analysis_dir, snapshot_only=True, as_of=date(2026, 11, 29)
    )
    assert snap_reports[0]["price"] == 100.0
    assert snap_reports[0]["priceSource"] == "config_snapshot"

    # Overrides win over both fund_data and market.price
    ov_cfg = _make_config(price=100.0)
    ov_cfg["model"]["preferences"]["overrides"]["price"] = 88.0
    (analysis_dir / "TST.json").write_text(json.dumps(ov_cfg), encoding="utf-8")
    ov_reports = belief_gap.analyze_portfolio_gaps(
        analysis_dir, snapshot_only=False, as_of=date(2026, 11, 29)
    )
    assert ov_reports[0]["price"] == 88.0
    assert ov_reports[0]["priceSource"] == "override"


def test_gate1_broken_degrades_gracefully() -> None:
    cfg = _make_config(eps=-2.5, journal_action="CLOSE_LONG")
    cfg["belief_state"]["thesis_intact_probability"] = 0.05
    for s in cfg["scenarios"]:
        s["name"] = f"RETIRED - {s['name']}"
    rep = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, as_of=date(2026, 11, 29))
    assert rep["gate1Broken"] is True
    assert set(rep["gate1Reasons"]) == {
        "journal-closed",
        "scenarios-retired",
        "non-positive-eps",
        "thesis-intact-low",
    }
    assert rep["valuation"] is None
    assert rep["priceInversions"] == []
    assert rep["kellyInversion"] is None
    assert rep["surprisalScore"] == 0.0


def test_cli_main_modes_and_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "AAA.json").write_text(
        json.dumps(_make_config(symbol="AAA", price=80.0, with_drivers=True)), encoding="utf-8"
    )
    (analysis_dir / "BBB.json").write_text(
        json.dumps(_make_config(symbol="BBB", eps=-1.0)), encoding="utf-8"
    )

    rc = belief_gap.main(["--all", "--data-dir", str(analysis_dir), "--as-of", "2026-11-29"])
    assert rc == 0
    out_all = capsys.readouterr().out
    assert "AAA" in out_all and "BBB" in out_all and "BROKEN" in out_all

    rc_ticker = belief_gap.main(
        ["--ticker", "aaa", "--data-dir", str(analysis_dir), "--as-of", "2026-11-29"]
    )
    assert rc_ticker == 0
    out_ticker = capsys.readouterr().out
    assert "FEP Belief Gap Brief" in out_ticker
    assert "Step 1A — Market-Implied Expectations:" in out_ticker
    assert "Driver [base] core:" in out_ticker
    assert "brier=0.160 (n=1)" in out_ticker

    rc_json = belief_gap.main(
        ["--ticker", "AAA", "--json", "--data-dir", str(analysis_dir), "--as-of", "2026-11-29"]
    )
    assert rc_json == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["symbol"] == "AAA"
    assert parsed["epistemicContext"]["brierScore"] == 0.16
    assert parsed["epistemicContext"]["resolvedPredictionCount"] == 1
    assert parsed["epistemicContext"]["latestArtifactPath"] is None

    aaa_cfg = _make_config(symbol="AAA", price=80.0, with_drivers=True)
    aaa_cfg["decision_journal"][0]["artifact_path"] = "docs/research/tickers/aaa.md"
    (analysis_dir / "AAA.json").write_text(json.dumps(aaa_cfg), encoding="utf-8")
    assert (
        belief_gap.main(
            ["--ticker", "AAA", "--data-dir", str(analysis_dir), "--as-of", "2026-11-29"]
        )
        == 0
    )
    assert "Artifact: docs/research/tickers/aaa.md" in capsys.readouterr().out

    assert belief_gap.main(["--ticker", "MISSING", "--data-dir", str(analysis_dir)]) == 1
    assert belief_gap.main(["--all", "--data-dir", str(analysis_dir), "--as-of", "not-a-date"]) == 2
    assert (
        belief_gap.main(["--ticker", "AAA", "--data-dir", str(analysis_dir), "--eps", "nan"]) == 2
    )

    rc_eps = belief_gap.main(
        [
            "--ticker",
            "AAA",
            "--json",
            "--data-dir",
            str(analysis_dir),
            "--as-of",
            "2026-11-29",
            "--eps",
            "12.5",
        ]
    )
    assert rc_eps == 0
    eps_parsed = json.loads(capsys.readouterr().out)
    assert eps_parsed["effectiveEps"] == 12.5
    assert eps_parsed["valuation"]["bands"]["buy"] > parsed["valuation"]["bands"]["buy"]


def test_valuation_summary_and_report_include_brb_fields() -> None:
    cfg = _make_config(price=95.0, volatility=0.30)
    rep = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, snapshot_only=True)
    val = rep["valuation"]
    assert val is not None
    assert val["brbKelly"] is not None
    assert val["brbDrawdownBound"] is not None
    assert 0.0 <= val["brbKelly"] <= val["fullKelly"]
    assert 0.0 <= val["brbDrawdownBound"] <= 1.0
    text = belief_gap.format_ticker_report(rep)
    assert "BRB(30%,5%)" in text
    assert "P(DD>30%)≤" in text


def test_valuation_report_withholds_sizing_when_volatility_is_unavailable() -> None:
    cfg = _make_config(price=95.0)
    cfg["risk"]["volatility"] = None
    rep = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, snapshot_only=True)
    val = rep["valuation"]
    assert val["expectedCagr"] is not None
    for key in ("fullKelly", "scaledKelly", "recommendedWeight", "brbKelly", "brbDrawdownBound"):
        assert val[key] is None, key
    text = belief_gap.format_ticker_report(rep)
    assert "BRB(30%,5%)" not in text
    assert "P(DD>30%)≤" not in text


def test_live_reports_show_drawdown_bounds_only_with_sizing() -> None:
    configs, fund_prices, holdings = belief_gap.load_analysis_universe()
    assert configs
    for symbol in configs:
        rep = belief_gap.analyze_ticker_gap(
            symbol, configs, fund_prices, holdings, snapshot_only=True
        )
        val = rep["valuation"]
        text = belief_gap.format_ticker_report(rep)
        sized = val is not None and val["fullKelly"] is not None
        assert ("BRB(" in text) == sized, symbol
        assert ("P(DD>" in text) == sized, symbol
        if sized:
            assert 0 <= val["brbKelly"] <= val["fullKelly"], symbol
            assert 0 <= val["brbDrawdownBound"] <= 1, symbol
        elif val is not None:
            assert val["brbKelly"] is None and val["brbDrawdownBound"] is None, symbol


def test_quality_and_multiple_hygiene_flags() -> None:
    from scripts.analysis.belief_gap import analyze_ticker_gap

    base_cfg = {
        "symbol": "QUAL",
        "model": {
            "preferences": {
                "horizon": 5,
                "targetCagr": 0.12,
                "kellyScale": 0.5,
                "benchmark": {"value": 0.065},
            }
        },
        "market": {
            "price": 100.0,
            "eps": 5.0,
            "volatility": 0.30,
            "fcfConversion": 0.55,
            "sbcAdjustedFcfPerShare": 2.5,
            "netShareChange3y": 0.035,
            "historicalMultiples": {"peMedian": 18.0, "peP75": 22.0, "peP90": 25.0},
        },
        "position": {"constraints": {"minWeight": 0.0, "maxWeight": 0.1}},
        "scenarios": [
            {"id": "bull", "prob": 0.3, "growth": {"epsCagr": 0.2}, "valuation": {"exitPe": 32.0}},
            {"id": "base", "prob": 0.5, "growth": {"epsCagr": 0.12}, "valuation": {"exitPe": 28.0}},
            {"id": "bear", "prob": 0.2, "growth": {"epsCagr": 0.0}, "valuation": {"exitPe": 15.0}},
        ],
        "belief_state": {"as_of": "2026-12-10", "confidence": 0.8},
    }
    rep = analyze_ticker_gap("QUAL", {"QUAL": base_cfg}, {"QUAL": 100.0}, {})
    codes = {f["code"] for f in rep["hygieneFlags"]}
    assert "FCF_EPS_DIVERGENCE" in codes
    assert "HIGH_DILUTION" in codes
    assert "EXIT_PE_ABOVE_HISTORY" in codes

    healthy_cfg = {
        **base_cfg,
        "market": {
            "price": 100.0,
            "eps": 5.0,
            "volatility": 0.30,
            "fcfConversion": 0.95,
            "sbcAdjustedFcfPerShare": 4.2,
            "netShareChange3y": -0.015,
            "historicalMultiples": {"peMedian": 24.0, "peP75": 27.0, "peP90": 32.0},
        },
    }
    rep_ok = analyze_ticker_gap("QUAL", {"QUAL": healthy_cfg}, {"QUAL": 100.0}, {})
    codes_ok = {f["code"] for f in rep_ok["hygieneFlags"]}
    assert "FCF_EPS_DIVERGENCE" not in codes_ok
    assert "HIGH_DILUTION" not in codes_ok
    assert "EXIT_PE_ABOVE_HISTORY" not in codes_ok


def test_eps_override_drift_and_screener_conflict_flags() -> None:
    cfg = _make_config(
        "TEST",
        price=500.0,
        eps=15.0,
    )
    cfg["model"]["preferences"]["overrides"] = {"eps": 8.0}
    rep = belief_gap.analyze_ticker_gap(
        "TEST",
        {"TEST": cfg},
        {},
        {},
        as_of=date(2026, 12, 14),
        screener_scores={"TEST": 85.7},
    )
    codes = {f["code"] for f in rep["hygieneFlags"]}
    assert "EPS_OVERRIDE_DRIFT" in codes
    assert "SCREENER_VALUATION_CONFLICT" in codes
    assert [row["horizon"] for row in rep["horizonSensitivity"]] == [3, 5, 10]
    assert rep["valuation"]["persistentBearBrbBound"] is not None
    assert 0.0 <= rep["valuation"]["persistentBearBrbBound"] <= 1.0


def test_street_consensus_flags_and_report_line() -> None:
    cfg = _make_config("TEST", price=200.0, eps=10.0)
    cfg["market"]["forwardEps"] = 14.0
    cfg["market"]["consensus"] = {
        "fy0": {
            "epsAvg": 11.0,
            "epsLow": 10.5,
            "epsHigh": 11.5,
            "epsDispersionPct": 0.0909,
            "analysts": 12,
            "rev90dPct": 0.15,
            "up30d": 5,
            "down30d": 1,
            "revGrowth": 0.12,
        },
        "fy1": {
            "epsAvg": 14.0,
            "epsLow": 11.0,
            "epsHigh": 16.5,
            "epsDispersionPct": 0.3929,
            "analysts": 10,
            "rev90dPct": -0.02,
            "up30d": 2,
            "down30d": 4,
            "revGrowth": 0.18,
        },
    }
    rep = belief_gap.analyze_ticker_gap(
        "TEST",
        {"TEST": cfg},
        {},
        {},
        as_of=date(2026, 12, 15),
    )
    flags_by_code = {f["code"]: f for f in rep["hygieneFlags"]}
    assert "STREET_REVISION_SHIFT" in flags_by_code
    assert "FY0 +15.0% 90d (5↑/1↓ 30d)" in flags_by_code["STREET_REVISION_SHIFT"]["detail"]
    assert "STREET_DISPERSION_WIDE" in flags_by_code
    assert "FY+1 EPS spread 39.3%" in flags_by_code["STREET_DISPERSION_WIDE"]["detail"]
    assert "[FY+1 consensus $14.00, n=10]" in flags_by_code["FWD_EPS_DIVERGENCE"]["detail"]

    formatted = belief_gap.format_ticker_report(rep)
    assert "Street Consensus: FY0 EPS $11.00 n=12 90d=+15.0% revG=+12.0%" in formatted
    assert "FY+1 EPS $14.00 n=10 90d=-2.0% revG=+18.0%" in formatted


def test_scenario_consensus_gap_triggers_pass_and_skip() -> None:
    # 1. Trigger on YoY growth gap (+38.6% vs +15.0%) & compute Y3-5 fade
    cfg = _make_config(price=220.0, eps=3.84)
    cfg["scenarios"][1]["growth"]["epsCagr"] = 0.15
    cfg["market"]["consensus"] = {
        "fy0": {"epsAvg": 4.38, "analysts": 29},
        "fy1": {"epsAvg": 6.07, "analysts": 30, "epsGrowth": 0.386},
    }
    res = belief_gap.evaluate_scenario_consensus_gap(cfg)
    assert res["status"] == "WARN"
    assert res["flag"] is not None
    assert res["flag"]["code"] == "SCENARIO_CONSENSUS_GAP"
    assert res["flag"]["impliedFadeCagr"] == pytest.approx(((3.84 * 1.15**5) / 6.07) ** (1 / 3) - 1)
    assert "implied Y3-5 fade" in res["detail"]

    # Surfaces inside analyze_ticker_gap hygieneFlags
    rep = belief_gap.analyze_ticker_gap("TEST", {"TEST": cfg}, {}, {}, as_of=date(2026, 12, 21))
    assert "SCENARIO_CONSENSUS_GAP" in {f["code"] for f in rep["hygieneFlags"]}

    # 2. PASS when both level gap <= 20% and YoY gap <= 15pp
    calm_cfg = _make_config(price=275.0, eps=10.68)
    calm_cfg["scenarios"][1]["growth"]["epsCagr"] = 0.10
    calm_cfg["market"]["consensus"] = {
        "fy0": {"epsAvg": 12.87, "analysts": 6},
        "fy1": {"epsAvg": 15.41, "analysts": 25},
    }
    calm = belief_gap.evaluate_scenario_consensus_gap(calm_cfg)
    assert calm["status"] == "PASS"
    assert calm["flag"] is None

    # 3. SKIP on thin coverage (n < 5) or missing consensus
    thin_cfg = _make_config(price=55.0, eps=0.90)
    thin_cfg["market"]["consensus"] = {"fy1": {"epsAvg": 1.68, "analysts": 4}}
    assert belief_gap.evaluate_scenario_consensus_gap(thin_cfg)["status"] == "SKIP"
    assert belief_gap.evaluate_scenario_consensus_gap(_make_config())["status"] == "SKIP"


def test_two_stage_growth_valuation_inversion_and_consensus_gap() -> None:
    cfg = _make_config(price=220.0, eps=4.0, horizon=5)
    cfg["scenarios"][1]["growth"] = {
        "epsCagr": 0.10,
        "nearTermCagr": 0.30,
        "nearTermYears": 2,
    }
    # Year-2 EPS = 4 * 1.3^2 = 6.76; terminal EPS = 6.76 * 1.1^3 = 8.99756
    assert belief_gap.resolve_scenario_eps_at_time(
        4.0, cfg["scenarios"][1]["growth"], 2.0, 5.0
    ) == pytest.approx(6.76)
    assert belief_gap.resolve_scenario_eps_at_time(
        4.0, cfg["scenarios"][1]["growth"], 5.0, 5.0
    ) == pytest.approx(4.0 * (1.3**2) * (1.1**3))

    # Consensus aligned with Stage-1 (30% YoY, FY+1 $6.76) passes cleanly
    cfg["market"]["consensus"] = {
        "fy0": {"epsAvg": 5.20, "analysts": 20},
        "fy1": {"epsAvg": 6.76, "analysts": 20},
    }
    res = belief_gap.evaluate_scenario_consensus_gap(cfg)
    assert res["status"] == "PASS"
    assert "2-stage +30.0%x2y->+10.0%" in res["detail"]

    # Price inversion recovers Stage-2 fade rate when P0 == V_buy
    rep = belief_gap.analyze_ticker_gap("TEST", {"TEST": cfg}, {}, {}, as_of=date(2026, 12, 21))
    v_buy = rep["valuation"]["bands"]["buy"]
    cfg_at_buy = _make_config(price=v_buy, eps=4.0, horizon=5)
    cfg_at_buy["scenarios"][1]["growth"] = dict(cfg["scenarios"][1]["growth"])
    rep_at_buy = belief_gap.analyze_ticker_gap(
        "TEST", {"TEST": cfg_at_buy}, {}, {}, as_of=date(2026, 12, 21)
    )
    assert rep_at_buy["priceInversions"][0]["impliedBaseEpsCagr"] == pytest.approx(0.10, abs=1e-4)
    assert rep_at_buy["priceInversions"][0]["impliedBaseExitPe"] == pytest.approx(20.0, abs=1e-4)


def test_terminal_peg_consistency_compounder_low_fcf_and_dividend_etf() -> None:
    # 1. Over-penalized high-conversion compounder warns
    harsh = _make_config(price=100.0, eps=4.0)
    harsh["scenarios"][1]["growth"]["epsCagr"] = 0.18
    harsh["scenarios"][1]["valuation"]["exitPe"] = 14.0
    harsh["market"]["fcfConversion"] = 0.92
    harsh["market"]["sbcAdjustedFcfPerShare"] = 3.60
    harsh["market"]["historicalMultiples"] = {"peP25": 20.0}
    res_harsh = belief_gap.evaluate_terminal_peg(harsh)
    assert res_harsh["status"] == "WARN"
    assert "over-penalization" in res_harsh["detail"]

    # 2. Rich multiple on low-conversion earnings warns
    rich_low_fcf = _make_config(price=100.0, eps=4.0)
    rich_low_fcf["scenarios"][1]["growth"]["epsCagr"] = 0.10
    rich_low_fcf["scenarios"][1]["valuation"]["exitPe"] = 32.0
    rich_low_fcf["market"]["fcfConversion"] = 0.52
    rich_low_fcf["market"]["sbcAdjustedFcfPerShare"] = 2.00
    res_rich = belief_gap.evaluate_terminal_peg(rich_low_fcf)
    assert res_rich["status"] == "WARN"
    assert "low-conversion" in res_rich["detail"]

    # 3. Dividend-paying broad ETF (5% EPS + 1.6% div = 6.6% PEGY denominator) passes at 20x
    etf = _make_config(price=140.0, eps=10.0)
    etf["scenarios"][1]["growth"]["epsCagr"] = 0.05
    etf["scenarios"][1]["valuation"]["exitPe"] = 20.0
    etf["market"]["dividendYield"] = 1.6
    res_etf = belief_gap.evaluate_terminal_peg(etf)
    assert res_etf["status"] == "PASS"
    assert res_etf["metrics"]["terminalPeg"] == pytest.approx(20.0 / 6.6, abs=0.02)

    # 4. Peak-CapEx trailing FCF does not silence anti-conservatism when terminalFcfConversion is set
    cyc = _make_config(price=20.0, eps=2.0)
    cyc["market"]["fcfConversion"] = 0.25
    cyc["market"]["historicalMultiples"] = {"peP25": 14.0}
    cyc["scenarios"][1]["growth"]["epsCagr"] = 0.10
    cyc["scenarios"][1]["valuation"]["exitPe"] = 9.0
    cyc["scenarios"][1]["drivers"] = {"terminalFcfConversion": 0.90}
    res_cyc = belief_gap.evaluate_terminal_peg(cyc)
    assert res_cyc["metrics"]["ownerFcfSource"] == "terminal_driver_fcf"
    assert res_cyc["metrics"]["ownerFcfQuality"] == pytest.approx(0.90)
    assert res_cyc["status"] == "WARN"
    assert "over-penalization" in res_cyc["detail"]

    # 5. Burn-in operating plan uses steady-state fade payout (1 - g/roic)
    burn = _make_config(price=50.0, eps=1.0)
    burn["scenarios"][1]["drivers"] = {"burnIn": {"fade": {"perpetual": 0.035, "roic": 0.40}}}
    res_burn = belief_gap.evaluate_terminal_peg(burn)
    assert res_burn["metrics"]["ownerFcfSource"] == "operating_plan_fade"
    assert res_burn["metrics"]["ownerFcfQuality"] == pytest.approx(round(1.0 - 0.035 / 0.40, 3))


def test_prior_sensitivity_grid_and_format() -> None:
    config = _make_config(price=100.0, eps=5.0)
    probs = belief_gap._shift_bear_probability(
        [{"id": "bear", "prob": 0.25}, {"id": "base", "prob": 0.55}, {"id": "bull", "prob": 0.20}],
        "bear",
        "base",
        "bull",
        0.10,
    )
    assert probs["bear"] == pytest.approx(0.35)
    assert probs["base"] == pytest.approx(0.45)
    assert sum(probs.values()) == pytest.approx(1.0)

    sym = str(config.get("symbol") or "TST").upper()
    rep = belief_gap.analyze_ticker_gap(
        sym,
        {sym: config},
        {},
        {},
        as_of=date(2026, 12, 22),
    )
    ps = rep["priorSensitivity"]
    assert ps is not None
    assert len(ps["grid"]) == 9
    assert ps["expectedCagrRange"][0] < ps["expectedCagrRange"][1]
    assert ps["scaledKellyRange"] is not None
    assert ps["scaledKellyRange"][0] <= ps["scaledKellyRange"][1]
    text = belief_gap.format_ticker_report(rep)
    assert "Prior Sensitivity (p_bear ±10pp, g_base ±3pp):" in text


def test_dynamic_kelly_scale_label() -> None:
    assert belief_gap.format_kelly_scale_label(None) == "½K"
    assert belief_gap.format_kelly_scale_label(0.5) == "½K"
    assert belief_gap.format_kelly_scale_label(0.35) == "0.35×K"

    config = _make_config(price=100.0, eps=5.0)
    config["model"]["preferences"]["kellyScale"] = 0.35
    config["market"]["forwardEps"] = 8.0
    sym = str(config.get("symbol") or "TST").upper()
    rep = belief_gap.analyze_ticker_gap(sym, {sym: config}, {}, {}, as_of=date(2026, 12, 22))
    text = belief_gap.format_ticker_report(rep)
    assert "0.35×K" in text
    assert "½K" not in text


def test_price_override_counterfactual_does_not_perturb_eps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sym = "SOTP"
    config = {
        "symbol": sym,
        "name": "Counterfactual Corp",
        "market": {
            "price": 200.0,
            "eps": 10.0,
            "forwardEps": 12.0,
            "fcfPerShare": 6.0,
            "sbcAdjustedFcfPerShare": 5.0,
            "fcfConversion": 0.60,
        },
        "risk": {"volatility": 0.30},
        "model": {
            "preferences": {
                "horizon": 10,
                "benchmark": {"value": 0.065},
                "kellyScale": 0.35,
                "targetCagr": 0.12,
            }
        },
        "position": {"shares": 10, "constraints": {"maxWeight": 0.25}},
        "scenarios": [
            {"id": "bull", "prob": 0.2, "growth": {"epsCagr": 0.14}, "valuation": {"exitPe": 25.0}},
            {
                "id": "base",
                "prob": 0.55,
                "growth": {"epsCagr": 0.10},
                "valuation": {"exitPe": 20.0},
            },
            {
                "id": "bear",
                "prob": 0.25,
                "growth": {"epsCagr": 0.02},
                "valuation": {"exitPe": 15.0},
            },
        ],
    }
    base = belief_gap.analyze_ticker_gap(sym, {sym: config}, {}, {}, as_of=date(2026, 12, 22))
    cf = belief_gap.analyze_ticker_gap(
        sym, {sym: config}, {}, {}, as_of=date(2026, 12, 22), price_override=160.0
    )
    assert cf["price"] == 160.0
    assert cf["priceSource"] == "counterfactual"
    assert cf["valuation"]["expectedCagr"] > base["valuation"]["expectedCagr"]
    assert cf["valuation"]["recommendedWeight"] > base["valuation"]["recommendedWeight"]
    assert cf["effectiveEps"] == base["effectiveEps"]
    assert [(f["code"], f["detail"]) for f in cf["hygieneFlags"]] == [
        (f["code"], f["detail"]) for f in base["hygieneFlags"]
    ]
    cf_fwd = next(f for f in cf["hygieneFlags"] if f["code"] == "FWD_EPS_DIVERGENCE")
    base_fwd = next(f for f in base["hygieneFlags"] if f["code"] == "FWD_EPS_DIVERGENCE")
    assert cf_fwd["counterfactualExpectedCagr"] > base_fwd["counterfactualExpectedCagr"]

    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / f"{sym}.json").write_text(json.dumps(config), encoding="utf-8")
    rc = belief_gap.main(
        [
            "--ticker",
            sym,
            "--data-dir",
            str(analysis_dir),
            "--as-of",
            "2026-12-22",
            "--price",
            "160.0",
            "--json",
        ]
    )
    assert rc == 0
    cli_rep = json.loads(capsys.readouterr().out)
    assert cli_rep["price"] == 160.0
    assert cli_rep["priceSource"] == "counterfactual"
    assert cli_rep["valuation"]["expectedCagr"] == cf["valuation"]["expectedCagr"]


@pytest.mark.parametrize("bad_price", ["0", "-10", "nan"])
def test_main_rejects_invalid_price_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], bad_price: str
) -> None:
    rc = belief_gap.main(["--ticker", "GOOG", "--data-dir", str(tmp_path), "--price", bad_price])
    assert rc == 2
    assert "invalid --price value" in capsys.readouterr().err


def test_owner_fcf_quality_avoids_annual_vs_ttm_period_mismatch() -> None:
    # Fast-growing compounder with stale FY annual FCF/sh ($2.93, SBC-adj $2.62, FCF/NI=1.10)
    # versus higher current TTM EPS ($3.84): same-period conversion is ~98% (capped at 0.95),
    # not 2.62 / 3.84 = 68%.
    cfg = _make_config(price=200.0, eps=3.84)
    cfg["market"]["fcfPerShare"] = 2.9281
    cfg["market"]["sbcAdjustedFcfPerShare"] = 2.6150
    cfg["market"]["fcfConversion"] = 1.1017
    q_val, q_src = belief_gap._resolve_owner_fcf_quality(cfg)
    assert q_src == "sbc_fcf_conversion"
    assert q_val == pytest.approx(0.95)

    # Explicit overrides.eps keeps sbc_fcf_ratio active so inflated EPS overrides are penalized.
    ov_cfg = _make_config(price=200.0, eps=3.84)
    ov_cfg["market"]["fcfPerShare"] = 2.9281
    ov_cfg["market"]["sbcAdjustedFcfPerShare"] = 2.6150
    ov_cfg["market"]["fcfConversion"] = 1.1017
    ov_cfg["model"]["preferences"]["overrides"]["eps"] = 6.07
    ov_q, ov_src = belief_gap._resolve_owner_fcf_quality(ov_cfg)
    assert ov_src == "sbc_fcf_ratio"
    assert ov_q == pytest.approx(0.50)

    # Legacy fixture without fcfPerShare falls back to sbc_fcf_ratio unchanged.
    legacy_cfg = _make_config(price=200.0, eps=5.0)
    legacy_cfg["market"]["sbcAdjustedFcfPerShare"] = 3.0
    legacy_cfg["market"]["fcfConversion"] = 0.90
    leg_q, leg_src = belief_gap._resolve_owner_fcf_quality(legacy_cfg)
    assert leg_src == "sbc_fcf_ratio"
    assert leg_q == pytest.approx(0.60)


def test_guidance_calibration_surfaces_in_belief_gap_report() -> None:
    cfg = _make_config(symbol="GDT", price=100.0, eps=5.0)
    base_rep = belief_gap.analyze_ticker_gap("GDT", {"GDT": cfg}, {}, {}, as_of=date(2026, 12, 22))
    assert base_rep["guidanceCalibration"] is None
    assert "Guidance Realization" not in belief_gap.format_ticker_report(base_rep)

    cfg["guidance_history"] = [
        {
            "fiscalYear": 2024,
            "initialGuideGrowth": 0.11,
            "actualGrowth": 0.195,
            "status": "actual",
        },
        {
            "fiscalYear": 2025,
            "initialGuideGrowth": 0.16,
            "actualGrowth": 0.286,
            "status": "actual",
        },
        {
            "fiscalYear": 2026,
            "initialGuideGrowth": 0.25,
            "actualGrowth": 0.48,
            "status": "raised_guide",
        },
        {
            "fiscalYear": 2027,
            "initialGuideGrowth": 0.39,
            "actualGrowth": None,
            "status": "open",
        },
    ]
    rep = belief_gap.analyze_ticker_gap("GDT", {"GDT": cfg}, {}, {}, as_of=date(2026, 12, 22))
    assert rep["guidanceCalibration"] is not None
    assert rep["guidanceCalibration"]["regime"] == "SANDBAGGER"
    text = belief_gap.format_ticker_report(rep)
    assert "Guidance Realization (3y, SANDBAGGER):" in text
    assert "FY2027 guide +39.0%" in text


def test_ex_cash_sotp_surfaces_only_when_ev_below_75pct_market_cap() -> None:
    normal_cfg = _make_config(symbol="NRM", price=100.0, ev=980.0, mc=1000.0)
    normal_rep = belief_gap.analyze_ticker_gap(
        "NRM", {"NRM": normal_cfg}, {}, {}, as_of=date(2026, 12, 22)
    )
    assert normal_rep["exCashSotp"] is None
    assert "Ex-Cash SOTP" not in belief_gap.format_ticker_report(normal_rep)

    cash_cfg = _make_config(symbol="CSH", price=100.0, ev=470.0, mc=1000.0)
    cash_rep = belief_gap.analyze_ticker_gap(
        "CSH", {"CSH": cash_cfg}, {}, {}, as_of=date(2026, 12, 22)
    )
    sotp = cash_rep["exCashSotp"]
    assert sotp is not None
    assert sotp["evToMarketCap"] == pytest.approx(0.47, abs=1e-4)
    assert sotp["netCashPerShare"] == pytest.approx(53.0, abs=1e-2)
    assert sotp["corePriceAt50"] == pytest.approx(73.5, abs=1e-2)
    assert sotp["corePriceAt85"] == pytest.approx(54.95, abs=1e-2)
    assert "Ex-Cash SOTP (EV/MC 0.47x):" in belief_gap.format_ticker_report(cash_rep)


def test_street_price_target_renders_read_only_context_line() -> None:
    cfg = _make_config(symbol="PTD", price=90.0)
    base_rep = belief_gap.analyze_ticker_gap("PTD", {"PTD": cfg}, {}, {}, as_of=date(2026, 12, 22))
    assert "Street 12m PT (read-only):" not in belief_gap.format_ticker_report(base_rep)

    cfg["market"]["consensus"] = {
        "priceTarget": {"mean": 114.65, "low": 84.83, "high": 151.69, "analysts": 38}
    }
    pt_rep = belief_gap.analyze_ticker_gap("PTD", {"PTD": cfg}, {}, {}, as_of=date(2026, 12, 22))
    assert pt_rep["valuation"]["expectedCagr"] == pytest.approx(
        base_rep["valuation"]["expectedCagr"], abs=1e-9
    )
    text = belief_gap.format_ticker_report(pt_rep)
    assert "Street 12m PT (read-only): $114.65 [$84.83-$151.69, n=38, +27.4% vs spot]" in text
    assert "| vs V_buy " in text and " / V_fair " in text


def test_balance_adjusted_round_trip_and_geo_guard() -> None:
    from scripts.analysis.sync_configs import _compute_scenario_metrics

    cfg = _make_config()
    prefs = cfg["model"]["preferences"]
    prefs.update(dilutionRate=0.02, cashHaircut=0.5)
    cfg["market"]["netCashPerShare"] = 12
    result = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {})
    metrics = _compute_scenario_metrics(cfg)
    assert metrics and result["valuation"]["expectedCagr"] == pytest.approx(metrics[1])
    price = result["valuation"]["bands"]["buy"]
    inv = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, price_override=price)[
        "priceInversions"
    ][0]
    assert inv["impliedBaseExitPe"] == pytest.approx(20)
    assert inv["impliedBaseEpsCagr"] == pytest.approx(0.10)
    assert (
        belief_gap._classify_zone(99, dict(strongBuy=90, buy=100, fair=110), 0.05, 0.12, 0.06)
        == "FAIR"
    )
    prefs["dilutionRate"] = -1
    assert belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {})["valuation"] is None


@pytest.mark.parametrize(
    "alias", ["multiple", "precomputedMultiple", "scenarioCagr", "precomputedCagr"]
)
@pytest.mark.parametrize("bad", [0.5, "1.6", True])
def test_conflicting_cached_returns_disable_valuation_and_sizing(alias, bad):
    cfg = _make_config(horizon=1, eps=4, dividend_yield=0)
    cfg["scenarios"] = [
        dict(id="base", prob=1, growth={"epsCagr": 0}, valuation={"exitPe": 40}, **{alias: bad})
    ]
    report = belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {})
    assert report["valuation"] is None
    assert report["kellyInversion"] is None
    assert report["priceInversions"] == []
    assert report["horizonSensitivity"] == []


def test_valid_cache_is_checked_before_counterfactual_repricing():
    cfg = _make_config(horizon=1, eps=4, dividend_yield=0)
    case = dict(
        id="base",
        prob=1,
        growth={"epsCagr": 0},
        valuation={"exitPe": 40},
        multiple=1.6,
        precomputedMultiple=1.6,
        scenarioCagr=0.6,
        precomputedCagr=0.6,
    )
    cfg["scenarios"] = [case]
    args = ("TST", {"TST": cfg}, {}, {})
    assert belief_gap.analyze_ticker_gap(*args)["valuation"]["expectedMultiple"] == pytest.approx(
        1.6
    )
    adjusted = belief_gap.analyze_ticker_gap(*args, price_override=80, eps_override=5)
    assert adjusted["valuation"]["expectedMultiple"] == pytest.approx(2.5)
    assert len(adjusted["horizonSensitivity"]) == 3
    assert case["precomputedMultiple"] == 1.6
    case["scenarioCagr"] = 0.5
    assert belief_gap.analyze_ticker_gap(*args, price_override=80)["valuation"] is None


def test_unpriced_holdings_never_inflate_other_positions():
    configs = {sym: _make_config(sym, shares=1) for sym in ("TST", "OTH")}
    positions = {sym: {"shares": "1"} for sym in configs}
    assert belief_gap.analyze_ticker_gap("TST", configs, {}, positions)["currentWeight"] == 0.5
    configs["OTH"]["market"]["price"] = None
    for holdings in (positions, {}):
        with pytest.raises(ValueError, match="OTH"):
            belief_gap.analyze_ticker_gap(
                "TST", configs, {"OTH": 100}, holdings, snapshot_only=True
            )
    del configs["OTH"]
    with pytest.raises(ValueError, match="OTH"):
        belief_gap.analyze_ticker_gap("TST", configs, {}, positions)
    positions["OTH"]["shares"] = "0"
    assert belief_gap.analyze_ticker_gap("TST", configs, {}, positions)["currentWeight"] == 1


@pytest.mark.parametrize("shares", [None, -1, True, "NaN", "bad", "1e308"])
def test_invalid_holdings_do_not_disappear_from_weights(shares):
    cfg = _make_config()
    with pytest.raises(ValueError, match="TST"):
        belief_gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {"TST": {"shares": shares}})


def test_cached_return_must_match_current_mark_without_mutating_snapshot():
    cfg = _make_config(horizon=1, eps=4, dividend_yield=0)
    cfg["scenarios"] = [
        dict(
            id="base",
            prob=1,
            growth={"epsCagr": 0},
            valuation={"exitPe": 40},
            precomputedMultiple=1.6,
        )
    ]
    args = ("TST", {"TST": cfg}, {"TST": 80}, {})
    assert belief_gap.analyze_ticker_gap(*args)["valuation"] is None
    assert belief_gap.analyze_ticker_gap(*args, snapshot_only=True)["valuation"] is not None
    assert cfg["market"]["price"] == 100


def test_weights_reject_duplicate_names_and_overflowing_total():
    configs = {sym: _make_config(sym, price=1e308) for sym in ("TST", "OTH")}
    with pytest.raises(ValueError, match="Duplicate"):
        belief_gap._compute_portfolio_weights(
            configs, {}, {"TST": {"shares": 1}, "tst": {"shares": 1}}, True
        )
    with pytest.raises(ValueError, match="portfolio market value"):
        belief_gap._compute_portfolio_weights(
            configs, {}, {s: {"shares": 1} for s in configs}, True
        )
