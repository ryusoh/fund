"""Tests for read-only parameter proposal engine (scripts/analysis/parameter_proposals.py)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import parameter_proposals


def _make_ticker_config(
    symbol: str = "ANET",
    *,
    price: float = 200.0,
    eps: float = 4.0,
    horizon: int = 5,
    max_weight: float = 0.25,
    tip: float = 0.85,
    vol: float = 0.55,
    macro_prefix: str = "ai_capex",
    probs: tuple[float, float, float] = (0.20, 0.55, 0.25),
    cagrs: tuple[float, float, float] = (0.25, 0.15, 0.05),
    exit_pes: tuple[float, float, float] = (45.0, 32.0, 20.0),
    fy1_eps: float | None = 6.20,
    analysts: int = 20,
    dispersion: float = 0.15,
    rev90: float = 0.10,
    fcf_conv: float = 0.85,
    sbc_fcf: float = 3.50,
    stability: float = 75.0,
    derived_eps: float | None = None,
    eps_sigma: float | None = None,
    near_sigma: float | None = None,
    exit_pe_sigma: float | None = None,
) -> dict[str, Any]:
    bull_g: dict[str, Any] = {"epsCagr": cagrs[0], "epsCagrSigma": eps_sigma}
    base_g: dict[str, Any] = {"epsCagr": cagrs[1], "epsCagrSigma": eps_sigma}
    bear_g: dict[str, Any] = {"epsCagr": cagrs[2], "epsCagrSigma": eps_sigma}
    if near_sigma is not None:
        base_g["nearTermCagr"] = 0.20
        base_g["nearTermYears"] = 2.0
        base_g["nearTermCagrSigma"] = near_sigma

    base_scen: dict[str, Any] = {
        "id": "base",
        "name": "Base",
        "prob": probs[1],
        "macroState": f"{macro_prefix}_normal",
        "growth": base_g,
        "valuation": {"exitPe": exit_pes[1], "exitPeSigma": exit_pe_sigma},
    }
    if derived_eps is not None:
        base_scen["drivers"] = {"horizonYears": horizon, "derivedEps": derived_eps}

    market: dict[str, Any] = {
        "price": price,
        "eps": eps,
        "forwardEps": fy1_eps,
        "dividendYield": 0.0,
        "volatility": vol,
        "fcfConversion": fcf_conv,
        "sbcAdjustedFcfPerShare": sbc_fcf,
        "fundamentalStability": stability,
        "historicalMultiples": {
            "peP25": 25.0,
            "peMedian": 35.0,
            "peP75": 45.0,
            "peP90": 55.0,
        },
    }
    if fy1_eps is not None:
        market["consensus"] = {
            "fy0": {"epsAvg": eps * 1.15, "analysts": analysts},
            "fy1": {
                "epsAvg": fy1_eps,
                "analysts": analysts,
                "epsDispersionPct": dispersion,
                "rev90dPct": rev90,
            },
        }
    return {
        "symbol": symbol,
        "name": f"{symbol} Corp",
        "market": market,
        "risk": {"volatility": vol},
        "position": {"shares": 10.0, "constraints": {"maxWeight": max_weight}},
        "model": {
            "preferences": {
                "horizon": horizon,
                "targetCagr": 0.12,
                "benchmark": {"value": 0.065},
                "kellyScale": 0.5,
                "overrides": {},
            }
        },
        "belief_state": {"thesis_intact_probability": tip, "as_of": "2026-12-20"},
        "scenarios": [
            {
                "id": "bull",
                "name": "Bull",
                "prob": probs[0],
                "macroState": f"{macro_prefix}_boom",
                "growth": bull_g,
                "valuation": {"exitPe": exit_pes[0], "exitPeSigma": exit_pe_sigma},
            },
            base_scen,
            {
                "id": "bear",
                "name": "Bear",
                "prob": probs[2],
                "macroState": f"{macro_prefix}_bust",
                "growth": bear_g,
                "valuation": {"exitPe": exit_pes[2], "exitPeSigma": exit_pe_sigma},
            },
        ],
        "predictions": [],
        "decision_journal": [],
    }


def test_horizon_stage1_driver_reconcile_and_bear_preservation(tmp_path: Path) -> None:
    cfg = _make_ticker_config(
        "ANET",
        price=200.0,
        eps=4.0,
        horizon=5,
        vol=0.55,
        derived_eps=8.0,
        fy1_eps=6.40,
    )
    peer = _make_ticker_config("PEER", horizon=10, vol=0.35, probs=(0.25, 0.55, 0.20))
    configs = {"ANET": cfg, "PEER": peer}
    raw_before = json.dumps(cfg, sort_keys=True)

    prop = parameter_proposals.propose_ticker_parameters(
        "ANET",
        configs,
        {"ANET": 200.0},
        analysis_dir=tmp_path,
        policy={"positionCaps": {"coreMinIntactProb": 0.80, "discountMinIntactProb": 0.50}},
        as_of=date(2026, 12, 21),
    )

    # Read-only guarantee
    assert json.dumps(cfg, sort_keys=True) == raw_before
    assert prop["diagnosticOnly"] is True

    # High-vol core_compounder extends 5y -> 7y
    assert prop["horizon"]["current"] == 5
    assert prop["horizon"]["proposed"] == 7
    assert prop["horizon"]["changed"] is True

    by_id = {s["id"]: s for s in prop["scenarios"]}
    # Base gets Stage-1 Street anchor & driver-reconciled Stage-2 fade
    assert by_id["base"]["nearTermCagr"]["proposed"] is not None
    assert by_id["base"]["nearTermCagr"]["years"] == 2.0
    assert by_id["base"]["epsCagr"]["source"] == "driver_reconciled_fade"
    # Bear is NEVER inflated by bullish Street consensus
    assert by_id["bear"]["nearTermCagr"]["proposed"] is None
    assert by_id["bear"]["nearTermCagr"]["source"] == "bear_preserved"
    assert prop["driftDetected"] is True
    assert prop["currentValuation"] is not None
    assert prop["proposedValuation"] is not None

    rendered = parameter_proposals.format_proposal_report(prop)
    assert "ANET — Parameter Proposal Card" in rendered
    assert "Counterfactual:" in rendered


def test_proposed_terminal_peg_warning_surfaced_on_fade_drop(tmp_path: Path) -> None:
    cfg = _make_ticker_config(
        "DROP",
        price=200.0,
        eps=4.0,
        horizon=5,
        cagrs=(0.25, 0.14, -0.05),
        exit_pes=(24.0, 17.0, 12.0),
        fy1_eps=8.50,
        fcf_conv=0.70,
        sbc_fcf=2.80,
        derived_eps=7.50,
    )
    prop = parameter_proposals.propose_ticker_parameters(
        "DROP", {"DROP": cfg}, {"DROP": 200.0}, analysis_dir=tmp_path, policy={}
    )
    assert prop["terminalPegStatus"] == "PASS"
    assert prop["proposedValuation"] is not None
    assert prop["proposedValuation"]["terminalPegStatus"] == "WARN"
    assert "PROPOSED_TPEG_WARN" in prop["driftReasons"]
    assert "! Proposed Terminal PEG warning:" in parameter_proposals.format_proposal_report(prop)


def test_bull_stage1_idempotent_and_high_peg_never_reanchors_upward(tmp_path: Path) -> None:
    cfg = _make_ticker_config(
        "IDEMP",
        price=200.0,
        eps=8.0,
        horizon=5,
        cagrs=(0.25, 0.03, -0.05),
        exit_pes=(28.0, 20.0, 15.0),
        fy1_eps=16.0,
        fcf_conv=0.85,
        sbc_fcf=7.0,
        derived_eps=14.60,
    )
    # High AI-peak historical multiples must NOT push exitPe upward on a rich Terminal PEG WARN
    cfg["market"]["historicalMultiples"] = {
        "peP25": 32.0,
        "peMedian": 44.0,
        "peP75": 51.0,
        "peP90": 55.0,
    }
    cfg["scenarios"][0]["growth"]["nearTermCagr"] = 0.365
    cfg["scenarios"][0]["growth"]["nearTermYears"] = 2.0
    cfg["scenarios"][1]["growth"]["nearTermCagr"] = 0.265
    cfg["scenarios"][1]["growth"]["nearTermYears"] = 2.0

    prop = parameter_proposals.propose_ticker_parameters(
        "IDEMP", {"IDEMP": cfg}, {"IDEMP": 200.0}, analysis_dir=tmp_path, policy={}
    )
    by_id = {s["id"]: s for s in prop["scenarios"]}
    assert by_id["bull"]["nearTermCagr"]["proposed"] == pytest.approx(0.365)
    assert by_id["bull"]["nearTermCagr"]["source"] == "existing_two_stage"
    assert by_id["base"]["nearTermCagr"]["proposed"] == pytest.approx(0.265)
    assert prop["terminalPegStatus"] == "WARN"
    assert by_id["base"]["exitPe"]["proposed"] < 20.0
    assert by_id["bull"]["exitPe"]["proposed"] < 28.0
    assert by_id["bear"]["exitPe"]["proposed"] < 15.0


def test_cyclical_horizon_shortening_and_low_stability_damping(tmp_path: Path) -> None:
    cfg = _make_ticker_config(
        "CLS",
        horizon=9,
        max_weight=0.15,
        tip=0.70,
        vol=0.75,
        stability=30.0,
        fy1_eps=8.50,
    )
    prop = parameter_proposals.propose_ticker_parameters(
        "CLS",
        {"CLS": cfg},
        {"CLS": 200.0},
        analysis_dir=tmp_path,
        policy={},
        as_of=date(2026, 12, 21),
    )
    assert prop["horizon"]["tier"] == "cyclical_or_discount"
    assert prop["horizon"]["proposed"] == 5
    assert prop["horizon"]["changed"] is True


def test_policy_macro_regimes_and_evidence_checkpoint_log_odds_tilt(tmp_path: Path) -> None:
    cfg = _make_ticker_config("GOOD", horizon=10, vol=0.30, fy1_eps=None)
    cfg["predictions"] = [
        {"id": "p1", "probability": 0.50, "resolved": True, "outcome": True},
        {"id": "p2", "probability": 0.40, "resolved": True, "outcome": True},
    ]
    evid_lines = [
        json.dumps(
            {
                "date": "2026-12-01",
                "claim": "Strong cloud acceleration",
                "source_url": "https://sec.gov/10q-a",
                "direction": "bullish",
                "strength": 0.9,
                "independenceGroup": "q3-cloud",
                "valid_to": None,
            }
        ),
        json.dumps(
            {
                "date": "2026-12-05",
                "claim": "Customer capex raised",
                "source_url": "https://sec.gov/10q-b",
                "direction": "bullish",
                "strength": 0.85,
                "independenceGroup": "cust-capex",
                "valid_to": None,
            }
        ),
        json.dumps(
            {
                "date": "2026-12-10",
                "claim": "Margin expansion confirmed",
                "source_url": "https://sec.gov/10q-c",
                "direction": "bullish",
                "strength": 0.85,
                "independenceGroup": "margin",
                "valid_to": None,
            }
        ),
    ]
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence/GOOD.jsonl").write_text("\n".join(evid_lines) + "\n", encoding="utf-8")

    policy = {
        "macroRegimes": {"ai_capex": {"bull": 0.25, "base": 0.55, "bear": 0.20}},
        "positionCaps": {"coreMinIntactProb": 0.80, "discountMinIntactProb": 0.50},
    }
    prop = parameter_proposals.propose_ticker_parameters(
        "GOOD",
        {"GOOD": cfg},
        {"GOOD": 200.0},
        analysis_dir=tmp_path,
        policy=policy,
        as_of=date(2026, 12, 21),
    )
    probs = prop["probabilities"]
    assert probs["macroSource"] == "policy.macroRegimes.ai_capex"
    assert probs["signals"]["logOddsTilt"] > 0.2
    assert probs["proposed"]["bull"] > probs["current"]["bull"]
    assert probs["proposed"]["bear"] >= probs["bearFloor"]
    assert sum(probs["proposed"].values()) == pytest.approx(1.0, abs=1e-6)
    assert probs["changed"] is True


def test_bayesian_posteriors_and_terminal_peg_reanchor(tmp_path: Path) -> None:
    # Over-rich exit P/E on low FCF triggers TERMINAL_PEG_CONSISTENCY -> reanchor
    cfg = _make_ticker_config(
        "BAYES",
        horizon=10,
        vol=0.35,
        cagrs=(0.18, 0.10, 0.02),
        exit_pes=(55.0, 40.0, 22.0),
        fcf_conv=0.55,
        sbc_fcf=2.0,
        eps_sigma=0.04,
        near_sigma=0.05,
        exit_pe_sigma=3.0,
    )
    evid_rows = [
        {
            "date": "2026-12-10",
            "claim": "Base fade estimate",
            "source_url": "https://sec.gov/10k",
            "direction": "bullish",
            "strength": 0.8,
            "parameter": "epsCagr",
            "estimate": 0.14,
            "standardError": 0.02,
            "scenarioId": "base",
            "independenceGroup": "g-fade",
            "valid_to": None,
        },
        {
            "date": "2026-12-10",
            "claim": "Stage 1 estimate",
            "source_url": "https://sec.gov/10k",
            "direction": "bullish",
            "strength": 0.8,
            "parameter": "nearTermCagr",
            "estimate": 0.28,
            "standardError": 0.03,
            "scenarioId": "base",
            "independenceGroup": "g-near",
            "valid_to": None,
        },
        {
            "date": "2026-12-10",
            "claim": "Conflict exit PE",
            "source_url": "https://sec.gov/10k",
            "direction": "bearish",
            "strength": 0.8,
            "parameter": "exitPe",
            "estimate": 10.0,
            "standardError": 1.0,
            "scenarioId": "base",
            "independenceGroup": "g-pe-conflict",
            "valid_to": None,
        },
    ]
    (tmp_path / "evidence").mkdir()
    (tmp_path / "evidence/BAYES.jsonl").write_text(
        "\n".join(json.dumps(r) for r in evid_rows) + "\n", encoding="utf-8"
    )

    prop = parameter_proposals.propose_ticker_parameters(
        "BAYES",
        {"BAYES": cfg},
        {"BAYES": 200.0},
        analysis_dir=tmp_path,
        policy={},
        as_of=date(2026, 12, 21),
    )
    by_id = {s["id"]: s for s in prop["scenarios"]}
    assert by_id["base"]["epsCagr"]["source"] == "bayesian_posterior"
    assert by_id["base"]["epsCagr"]["proposed"] > 0.10
    assert by_id["base"]["nearTermCagr"]["source"] == "bayesian_posterior"
    assert by_id["base"]["nearTermCagr"]["proposed"] > 0.20
    assert prop["terminalPegStatus"] == "WARN"
    assert by_id["base"]["exitPe"]["source"] == "terminal_peg_reanchor"
    assert by_id["base"]["exitPe"]["proposed"] < 40.0
    assert len(prop["bayesianConflicts"]) == 1
    assert any("POSTERIOR_CONFLICT" in r for r in prop["driftReasons"])


def test_cli_all_ticker_json_and_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    (analysis_dir / "ANET.json").write_text(
        json.dumps(_make_ticker_config("ANET", horizon=5)), encoding="utf-8"
    )
    (analysis_dir / "DEAD.json").write_text(
        json.dumps(_make_ticker_config("DEAD", eps=-2.0, max_weight=0.0, fy1_eps=None)),
        encoding="utf-8",
    )
    (tmp_path / "fund_data.json").write_text(
        json.dumps({"ANET": 200.0, "DEAD": 50.0}), encoding="utf-8"
    )
    (tmp_path / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": 10}}), encoding="utf-8"
    )
    (analysis_dir / "watchlist.json").write_text(
        json.dumps({"tickers": ["DEAD"]}), encoding="utf-8"
    )

    # --all text table
    assert parameter_proposals.main(["--all", "--analysis-dir", str(analysis_dir)]) == 0
    out_all = capsys.readouterr().out
    assert "ANET" in out_all
    assert "DEAD" in out_all

    # --ticker JSON
    assert (
        parameter_proposals.main(
            [
                "--ticker",
                "ANET",
                "--analysis-dir",
                str(analysis_dir),
                "--json",
                "--as-of",
                "2026-12-21",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "ANET"
    assert payload["diagnosticOnly"] is True

    # Retired/negative EPS ticker produces no drift
    assert (
        parameter_proposals.main(
            ["--ticker", "DEAD", "--analysis-dir", str(analysis_dir), "--json"]
        )
        == 0
    )
    dead_payload = json.loads(capsys.readouterr().out)
    assert dead_payload["driftDetected"] is False

    # Invalid date & unknown ticker
    assert parameter_proposals.main(["--all", "--as-of", "not-a-date"]) == 2
    assert parameter_proposals.main(["--ticker", "NOPE", "--analysis-dir", str(analysis_dir)]) == 1
    assert parameter_proposals.main(["--all", "--interactive", "--json"]) == 2


def test_interactive_review_accept_refuse_invalid_and_quit(tmp_path: Path) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    anet_cfg = _make_ticker_config("ANET", price=200.0, eps=4.0, horizon=5, fy1_eps=6.40)
    cls_cfg = _make_ticker_config(
        "CLS", price=200.0, eps=8.0, horizon=5, max_weight=0.15, tip=0.70, fy1_eps=18.0
    )
    goog_cfg = _make_ticker_config(
        "GOOG", price=200.0, eps=10.0, horizon=10, max_weight=0.25, tip=0.85, fy1_eps=18.0
    )
    (analysis_dir / "ANET.json").write_text(json.dumps(anet_cfg), encoding="utf-8")
    (analysis_dir / "CLS.json").write_text(json.dumps(cls_cfg), encoding="utf-8")
    (analysis_dir / "GOOG.json").write_text(json.dumps(goog_cfg), encoding="utf-8")

    configs = {"ANET": anet_cfg, "CLS": cls_cfg, "GOOG": goog_cfg}
    prices = {"ANET": 200.0, "CLS": 200.0, "GOOG": 200.0}
    proposals = [
        parameter_proposals.propose_ticker_parameters(
            sym, configs, prices, analysis_dir=analysis_dir, policy={}, as_of=date(2026, 12, 21)
        )
        for sym in ("ANET", "CLS", "GOOG")
    ]
    assert all(p["driftDetected"] for p in proposals)

    # Invalid input re-prompts, then 'y' accepts ANET, 'n' refuses CLS, 'q' quits before GOOG
    answers = iter(["maybe", "y", "n", "q"])
    logs: list[str] = []
    result = parameter_proposals.run_interactive_review(
        proposals,
        analysis_dir=analysis_dir,
        input_fn=lambda _prompt: next(answers),
        output_fn=logs.append,
    )
    assert result == {"accepted": ["ANET"], "refused": ["CLS"], "remaining": ["GOOG"]}
    assert any("Please enter 'y'" in line for line in logs)
    assert any("sync_configs --ticker ANET" in line for line in logs)
    assert any("test_doc_math_parity.py" in line for line in logs)
    assert any("THESIS_MD_SCENARIO_PARITY" in line for line in logs)

    # ANET persisted its proposed horizon & 2-stage fields
    updated_anet = json.loads((analysis_dir / "ANET.json").read_text(encoding="utf-8"))
    anet_prop = proposals[0]
    assert updated_anet["model"]["preferences"]["horizon"] == anet_prop["horizon"]["proposed"]
    base_scen = next(s for s in updated_anet["scenarios"] if s["id"] == "base")
    assert base_scen["growth"]["nearTermCagr"] is not None
    assert base_scen["growth"]["nearTermYears"] == 2.0

    # CLS and GOOG remained untouched
    assert json.loads((analysis_dir / "CLS.json").read_text(encoding="utf-8")) == cls_cfg
    assert json.loads((analysis_dir / "GOOG.json").read_text(encoding="utf-8")) == goog_cfg


def test_interactive_cli_eof_and_no_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    dead_cfg = _make_ticker_config("DEAD", eps=-2.0, max_weight=0.0, fy1_eps=None)
    anet_cfg = _make_ticker_config("ANET", price=200.0, eps=4.0, horizon=5, fy1_eps=6.40)
    (analysis_dir / "DEAD.json").write_text(json.dumps(dead_cfg), encoding="utf-8")
    (analysis_dir / "ANET.json").write_text(json.dumps(anet_cfg), encoding="utf-8")
    (tmp_path / "fund_data.json").write_text(
        json.dumps({"DEAD": 50.0, "ANET": 200.0}), encoding="utf-8"
    )
    (tmp_path / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": 10}}), encoding="utf-8"
    )
    (analysis_dir / "watchlist.json").write_text(
        json.dumps({"tickers": ["DEAD"]}), encoding="utf-8"
    )

    # No-drift ticker exits cleanly
    assert (
        parameter_proposals.main(
            ["--ticker", "DEAD", "--interactive", "--analysis-dir", str(analysis_dir)]
        )
        == 0
    )
    assert "No actionable parameter proposals detected." in capsys.readouterr().out

    # EOF acts as quit without modifying files
    def _raise_eof(_prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", _raise_eof)
    assert (
        parameter_proposals.main(["--all", "--interactive", "--analysis-dir", str(analysis_dir)])
        == 0
    )
    assert "Stopped review." in capsys.readouterr().out
    assert json.loads((analysis_dir / "ANET.json").read_text(encoding="utf-8")) == anet_cfg


def test_prob_tilt_threshold_and_suppressed_raw_tilt_visibility(tmp_path: Path) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    cfg = _make_ticker_config(
        "TST",
        price=100.0,
        eps=5.0,
        probs=(0.20, 0.55, 0.25),
        fy1_eps=None,
    )
    (analysis_dir / "TST.json").write_text(json.dumps(cfg), encoding="utf-8")

    # ~0.18 tilt yields a 2pp shift -> changed=True under 0.02 threshold
    (analysis_dir / "evidence").mkdir()
    (analysis_dir / "evidence/TST.jsonl").write_text(
        json.dumps(
            {
                "date": "2026-12-20",
                "claim": "Bullish catalyst",
                "source_url": "https://example.com/a",
                "direction": "bullish",
                "strength": 0.9,
                "valid_to": None,
            }
        )
        + "\n"
        + json.dumps(
            {
                "date": "2026-12-20",
                "claim": "Second bullish catalyst",
                "source_url": "https://example.com/b",
                "direction": "bullish",
                "strength": 0.9,
                "valid_to": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    prop_2pp = parameter_proposals.propose_ticker_parameters(
        "TST", {"TST": cfg}, {}, analysis_dir=analysis_dir, as_of=date(2026, 12, 22)
    )
    p2 = prop_2pp["probabilities"]
    assert p2["changed"] is True
    assert p2["suppressed"] is False
    assert p2["proposed"] == p2["rawTilted"]

    # Tiny tilt yields a 1pp shift -> suppressed=True, rawTilted visible in card output
    (analysis_dir / "evidence/TST.jsonl").write_text(
        json.dumps(
            {
                "date": "2026-12-20",
                "claim": "Mild bullish note",
                "source_url": "https://example.com/c",
                "direction": "bullish",
                "strength": 0.6,
                "valid_to": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    prop_1pp = parameter_proposals.propose_ticker_parameters(
        "TST", {"TST": cfg}, {}, analysis_dir=analysis_dir, as_of=date(2026, 12, 22)
    )
    p1 = prop_1pp["probabilities"]
    assert p1["changed"] is False
    assert p1["suppressed"] is True
    card = parameter_proposals.format_proposal_report(prop_1pp)
    assert "raw_tilt=" in card


def test_cli_apply_non_interactive_and_flag_guards(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    analysis_dir = tmp_path / "analysis"
    analysis_dir.mkdir()
    dead_cfg = _make_ticker_config("DEAD", eps=-2.0, max_weight=0.0, fy1_eps=None)
    anet_cfg = _make_ticker_config("ANET", price=200.0, eps=4.0, horizon=5, fy1_eps=6.40)
    (analysis_dir / "DEAD.json").write_text(json.dumps(dead_cfg), encoding="utf-8")
    (analysis_dir / "ANET.json").write_text(json.dumps(anet_cfg), encoding="utf-8")
    (tmp_path / "fund_data.json").write_text(
        json.dumps({"DEAD": 50.0, "ANET": 200.0}), encoding="utf-8"
    )
    (tmp_path / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": 10}}), encoding="utf-8"
    )
    (analysis_dir / "watchlist.json").write_text(
        json.dumps({"tickers": ["DEAD"]}), encoding="utf-8"
    )

    assert parameter_proposals.main(["--all", "--apply", "--analysis-dir", str(analysis_dir)]) == 2
    assert (
        parameter_proposals.main(
            ["--ticker", "ANET", "--apply", "--interactive", "--analysis-dir", str(analysis_dir)]
        )
        == 2
    )
    capsys.readouterr()

    assert (
        parameter_proposals.main(
            ["--ticker", "DEAD", "--apply", "--json", "--analysis-dir", str(analysis_dir)]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["applied"] is False

    assert (
        parameter_proposals.main(
            ["--ticker", "ANET", "--apply", "--analysis-dir", str(analysis_dir)]
        )
        == 0
    )
    txt = capsys.readouterr().out
    assert "(applied)" in txt
    assert "sync_configs --ticker ANET" in txt
    updated = json.loads((analysis_dir / "ANET.json").read_text(encoding="utf-8"))
    assert updated["model"]["preferences"]["horizon"] == 7


def test_prediction_surprise_sign_chronology_and_eligibility(tmp_path: Path) -> None:
    pred = {
        "registered_date": "2025-03-02",
        "outcome_available_date": "2025-03-03",
        "resolved_date": "2025-03-05",
        "direction": "bearish",
        "resolved": True,
        "outcome": True,
        "probability": 0.2,
    }

    def tilt(row: dict[str, Any]) -> float:
        return parameter_proposals._compute_evidence_and_checkpoint_tilt(
            {"predictions": [row]}, tmp_path / "absent", date(2025, 3, 5)
        )[0]

    assert tilt(pred) == pytest.approx(-0.28)
    assert tilt(
        {**pred, "direction": "bullish", "outcome": False, "probability": 0.8}
    ) == pytest.approx(-0.28)
    assert tilt({**pred, "direction": None}) == 0
    assert tilt({**pred, "resolved_date": "2025-03-06"}) == 0
    assert tilt({**pred, "id": "checkpoint:X"}) == 0


def test_component_stability_dampens_consensus_and_future_evidence_is_hidden() -> None:
    low = {"revenue": 50, "netIncome": 10, "fcf": None}
    assert parameter_proposals._stability_score(low) == 30
    assert parameter_proposals._stability_score({}) is None
    near, _, _ = parameter_proposals._propose_base_stage1(
        {"growth": {"epsCagr": 0.1}},
        1.0,
        5,
        {"implied2yCagr": 0.3, "streetWeight": 0.5, "analysts": 6},
        {},
        {"market": {"fundamentalStability": low}},
    )
    assert near == pytest.approx(0.175)
    assert not parameter_proposals._visible_evidence(
        {"date": "2025-02-01", "valid_from": "2025-04-10"}, date(2025, 4, 9)
    )


def test_evidence_cutoff_before_later_supersession():
    from datetime import date

    from scripts.analysis.parameter_proposals import _visible_evidence

    record = {"date": "2026-01-01", "valid_to": "2026-02-01"}
    assert _visible_evidence(record, date(2026, 1, 3))
    assert not _visible_evidence(record, date(2026, 2, 1))


def test_operating_plan_keeps_fiscal_horizon_and_derived_earnings(tmp_path: Path) -> None:
    cfg = _make_ticker_config("TEST", fy1_eps=8.5)
    cfg["model"]["preferences"].update(
        horizon=4.5, fiscalEnds=[f"{year}-06-30" for year in range(2027, 2032)]
    )
    for scenario in cfg["scenarios"]:
        scenario["drivers"] = {"burnIn": {}}
    proposal = parameter_proposals.propose_ticker_parameters(
        "TEST", {"TEST": cfg}, {"TEST": 200.0}, analysis_dir=tmp_path, policy={}
    )
    assert proposal["horizon"]["proposed"] == 4.5
    for row in proposal["scenarios"]:
        assert row["nearTermCagr"]["proposed"] is None
        for key in ("epsCagr", "exitPe"):
            assert row[key]["current"] == row[key]["proposed"]
            assert row[key]["source"] == "operating_plan"


def test_symmetric_bull_floor_and_low_peg_median_anchor() -> None:
    probs = parameter_proposals._apply_log_odds_tilt(
        {"bull": 0.15, "base": 0.55, "bear": 0.30},
        -3.0,
        bear_floor=0.12,
        bull_floor=0.10,
    )
    assert probs["bull"] >= 0.10
    assert sum(probs.values()) == pytest.approx(1.0, abs=1e-9)

    cfg = _make_ticker_config("CHEAP", exit_pes=(14.0, 9.0, 6.0), cagrs=(0.16, 0.11, 0.02))
    cfg["market"]["historicalMultiples"] = {"peP25": 11.0, "peMedian": 17.0, "peP90": 26.0}
    smap = {s["id"]: s for s in cfg["scenarios"]}
    tpeg_eval = {
        "status": "WARN",
        "metrics": {"warrantedExitPe": 15.0, "warrantedExitPeBand": [11.25, 18.75]},
    }
    pe_map = parameter_proposals._propose_exit_pe_map(cfg, smap, tpeg_eval, {})
    assert pe_map["base"]["proposed"] == pytest.approx(0.5 * 9.0 + 0.5 * 17.0, abs=0.1)
