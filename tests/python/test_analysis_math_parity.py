"""Cross-language parity tests between sync_configs.py and decision.js."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scripts.analysis import sync_configs, valuation_freshness
from scripts.analysis.kelly_math import (
    DEFAULT_DRAWDOWN_TOLERANCE,
    DEFAULT_MAX_DRAWDOWN,
    compute_brb_drawdown_bound,
    compute_residual_volatility,
    solve_brb_kelly,
    solve_gh7_kelly,
)

ROOT = Path(__file__).resolve().parents[2]
DECISION_JS = ROOT / "js" / "pages" / "analysis" / "decision.js"


def _run_js_metrics(configs: list[dict]) -> list[dict]:
    script = (
        'import fs from "node:fs";\n'
        f"import {{ computeMetrics, evaluateTickerDecision }} from {json.dumps(DECISION_JS.as_uri())};\n"
        'const configs = JSON.parse(fs.readFileSync(0, "utf8"));\n'
        "const out = configs.map((cfg) => {\n"
        "  const m = computeMetrics(cfg);\n"
        "  const d = evaluateTickerDecision(cfg, m, { nowMs: Date.now() });\n"
        "  return {\n"
        "    bands: d.bands, zone: d.zone,\n"
        "    symbol: cfg.symbol || null,\n"
        "    expectedMultiple: m.expectedMultiple,\n"
        "    expectedCagr: m.expectedCagr,\n"
        "    fullKelly: m.fullKelly,\n"
        "    scaledKelly: m.scaledKelly,\n"
        "    brbKelly: m.brbKelly,\n"
        "    brbDrawdownBound: m.brbDrawdownBound,\n"
        "  };\n"
        "});\n"
        "process.stdout.write(JSON.stringify(out));\n"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        input=json.dumps(configs),
        check=True,
        capture_output=True,
        text=True,
    )
    return cast(list[dict[str, Any]], json.loads(proc.stdout))


def _assert_parity(py_val: float | None, js_val: float | None, label: str) -> None:
    if py_val is None or js_val is None:
        assert py_val is None and js_val is None, f"{label}: py={py_val}, js={js_val}"
        return
    assert abs(py_val - js_val) < 1e-4, f"{label}: py={py_val}, js={js_val}"


def test_python_js_math_parity_on_live_and_edge_configs() -> None:
    index_data = json.loads((ROOT / "data" / "analysis" / "index.json").read_text(encoding="utf-8"))
    live_symbols = sorted(
        str(entry["symbol"]).upper()
        for entry in index_data.get("tickers", [])
        if isinstance(entry, dict) and entry.get("symbol")
    )
    assert len(live_symbols) >= 6
    configs: list[dict] = [
        json.loads((ROOT / "data" / "analysis" / f"{sym}.json").read_text(encoding="utf-8"))
        for sym in live_symbols
    ]

    # Synthetic edge cases: sigma=0 discrete limit, missing volatility, all-winning cap saturation,
    # non-positive EPS, and reinvested dividend yield.
    configs.extend(
        [
            {
                "symbol": "SIGMA0",
                "model": {"preferences": {"horizon": 5, "kellyScale": 0.5, "riskFreeRate": 0.04}},
                "market": {"price": 100.0, "eps": 5.0, "dividendYield": 2.0},
                "risk": {"volatility": 0.0},
                "scenarios": [
                    {
                        "id": "bull",
                        "name": "Bull",
                        "prob": 0.6,
                        "growth": {"epsCagr": 0.15},
                        "valuation": {"exitPe": 25.0},
                    },
                    {
                        "id": "bear",
                        "name": "Bear",
                        "prob": 0.4,
                        "growth": {"epsCagr": 0.0},
                        "valuation": {"exitPe": 12.0},
                    },
                ],
            },
            {
                "symbol": "NOVOL",
                "model": {"preferences": {"horizon": 5, "kellyScale": 0.5}},
                "market": {"price": 100.0, "eps": 5.0, "dividendYield": 1.5},
                "risk": {},
                "scenarios": [
                    {
                        "id": "base",
                        "name": "Base",
                        "prob": 1.0,
                        "growth": {"epsCagr": 0.1},
                        "valuation": {"exitPe": 20.0},
                    }
                ],
            },
            {
                "symbol": "ALLWIN",
                "model": {"preferences": {"horizon": 3, "kellyScale": 0.5}},
                "market": {"price": 50.0, "eps": 5.0, "dividendYield": 0.0},
                "risk": {"volatility": 0.0},
                "scenarios": [
                    {
                        "id": "bull",
                        "name": "Bull",
                        "prob": 0.5,
                        "growth": {"epsCagr": 0.2},
                        "valuation": {"exitPe": 20.0},
                    },
                    {
                        "id": "base",
                        "name": "Base",
                        "prob": 0.5,
                        "growth": {"epsCagr": 0.15},
                        "valuation": {"exitPe": 18.0},
                    },
                ],
            },
            {
                "symbol": "NEGEPS",
                "model": {"preferences": {"horizon": 5, "kellyScale": 0.5}},
                "market": {"price": 50.0, "eps": -2.0},
                "risk": {"volatility": 0.5},
                "scenarios": [
                    {
                        "id": "base",
                        "name": "Base",
                        "prob": 1.0,
                        "growth": {"epsCagr": 0.1},
                        "valuation": {"exitPe": 20.0},
                    }
                ],
            },
            {
                "symbol": "MISSINGPE",
                "model": {"preferences": {"horizon": 5, "kellyScale": 0.5}},
                "market": {"price": 100.0, "eps": 5.0},
                "risk": {"volatility": 0.25},
                "scenarios": [
                    {"id": "base", "name": "Base", "prob": 1.0, "growth": {"epsCagr": 0.1}}
                ],
            },
            {
                "symbol": "ZEROEPSOVR",
                "model": {"preferences": {"horizon": 5, "overrides": {"eps": 0}}},
                "market": {"price": 100.0, "eps": 5.0},
                "risk": {"volatility": 0.25},
                "scenarios": [
                    {
                        "id": "base",
                        "name": "Base",
                        "prob": 1.0,
                        "growth": {"epsCagr": 0.1},
                        "valuation": {"exitPe": 20.0},
                    }
                ],
            },
            {
                "symbol": "MKTVOL_RETIRED",
                "model": {"preferences": {"horizon": 5, "kellyScale": 0.5}},
                "market": {"price": 100.0, "eps": 5.0, "volatility": 0.30},
                "risk": {},
                "scenarios": [
                    {
                        "id": "old",
                        "name": "  retired - Old",
                        "prob": 0.5,
                        "growth": {"epsCagr": -0.2},
                        "valuation": {"exitPe": 5.0},
                    },
                    {
                        "id": "base",
                        "name": "Base",
                        "prob": 1.0,
                        "growth": {"epsCagr": 0.1},
                        "valuation": {"exitPe": 20.0},
                    },
                ],
            },
        ]
    )

    js_results = _run_js_metrics(configs)
    assert len(js_results) == len(configs)

    for cfg, js_out in zip(configs, js_results, strict=True):
        _assert_config_parity(cfg, js_out)


def _assert_config_parity(cfg: dict[str, Any], js_out: dict[str, Any]) -> None:
    py_cfg = copy.deepcopy(cfg)
    sync_configs.recompute_derived(py_cfg)
    py_derived = py_cfg["derived"]
    py_kelly = py_derived["kelly"]
    sym = cfg.get("symbol", "UNKNOWN")
    _assert_parity(py_derived["expectedMultiple"], js_out["expectedMultiple"], f"{sym}.multiple")
    _assert_parity(py_derived["expectedCagr"], js_out["expectedCagr"], f"{sym}.expectedCagr")
    _assert_parity(py_kelly["fullKelly"], js_out["fullKelly"], f"{sym}.fullKelly")
    _assert_parity(py_kelly["scaledKelly"], js_out["scaledKelly"], f"{sym}.scaledKelly")

    metrics = sync_configs._compute_scenario_metrics(py_cfg)
    # The raw scenario helper bypasses the publication gates in recompute_derived.
    if (
        metrics is None
        or py_cfg.get("refresh", {}).get("eventHold")
        or not valuation_freshness.permitted(py_cfg, "valuation")
        or not valuation_freshness.permitted(py_cfg, "sizing")
    ):
        py_brb = None
        py_dd_bound = None
    else:
        _, _, scenario_returns = metrics
        prefs = (py_cfg.get("model") or {}).get("preferences") or {}
        overrides = prefs.get("overrides") or {}
        sigma = next(
            (
                v
                for v in (
                    overrides.get("volatility"),
                    (py_cfg.get("risk") or {}).get("volatility"),
                    (py_cfg.get("market") or {}).get("volatility"),
                )
                if v is not None and v != ""
            ),
            None,
        )
        resid_sigma = compute_residual_volatility(sigma, scenario_returns)
        rf = prefs.get("riskFreeRate", 0.04)
        kelly_scale = prefs.get("kellyScale", 0.5)
        max_dd = prefs.get("maxDrawdown", DEFAULT_MAX_DRAWDOWN)
        tol = prefs.get("drawdownTolerance", DEFAULT_DRAWDOWN_TOLERANCE)
        py_brb = solve_brb_kelly(
            scenario_returns, resid_sigma, rf, max_drawdown=max_dd, drawdown_tolerance=tol
        )
        unrounded_fk = solve_gh7_kelly(scenario_returns, resid_sigma, rf)
        py_dd_bound = (
            compute_brb_drawdown_bound(
                scenario_returns,
                resid_sigma,
                unrounded_fk * kelly_scale,
                risk_free_rate=rf,
                max_drawdown=max_dd,
            )
            if unrounded_fk is not None and kelly_scale >= 0
            else None
        )
    _assert_parity(py_brb, js_out["brbKelly"], f"{sym}.brbKelly")
    _assert_parity(py_dd_bound, js_out["brbDrawdownBound"], f"{sym}.brbDrawdownBound")


@st.composite
def _random_parity_config(draw: st.DrawFn) -> dict[str, Any]:
    weights = draw(st.lists(st.integers(1, 100), min_size=1, max_size=4))
    total = float(sum(weights))
    probs = [w / total for w in weights]
    probs[-1] = max(0.0, 1.0 - sum(probs[:-1]))

    scenarios: list[dict[str, Any]] = []
    for idx, prob in enumerate(probs):
        scenarios.append(
            {
                "id": f"s{idx}",
                "name": f"Scenario {idx}",
                "prob": prob,
                "growth": {
                    "epsCagr": draw(st.floats(-0.35, 0.50, allow_nan=False, allow_infinity=False))
                },
                "valuation": {
                    "exitPe": draw(st.floats(3.0, 60.0, allow_nan=False, allow_infinity=False))
                },
            }
        )
    if draw(st.booleans()):
        scenarios.append(
            {
                "id": "retired",
                "name": "RETIRED - Old Bear",
                "prob": 0.25,
                "growth": {"epsCagr": -0.5},
                "valuation": {"exitPe": 5.0},
            }
        )

    return {
        "symbol": "RAND",
        "model": {
            "preferences": {
                "horizon": draw(st.integers(1, 15)),
                "kellyScale": draw(st.floats(0.0, 1.0, allow_nan=False, allow_infinity=False)),
                "riskFreeRate": draw(st.floats(0.0, 0.10, allow_nan=False, allow_infinity=False)),
                "maxDrawdown": draw(st.floats(0.10, 0.60, allow_nan=False, allow_infinity=False)),
                "drawdownTolerance": draw(
                    st.floats(0.02, 0.40, allow_nan=False, allow_infinity=False)
                ),
            }
        },
        "market": {
            "price": draw(st.floats(1.0, 500.0, allow_nan=False, allow_infinity=False)),
            "eps": draw(st.floats(0.1, 50.0, allow_nan=False, allow_infinity=False)),
            "dividendYield": draw(
                st.one_of(st.none(), st.floats(0.0, 30.0, allow_nan=False, allow_infinity=False))
            ),
        },
        "risk": {
            "volatility": draw(
                st.one_of(st.none(), st.floats(0.0, 0.9, allow_nan=False, allow_infinity=False))
            ),
        },
        "scenarios": scenarios,
    }


@given(configs=st.lists(_random_parity_config(), min_size=15, max_size=20))
@settings(max_examples=5, derandomize=True, database=None, deadline=None)
def test_python_js_math_parity_randomized_configs(configs: list[dict[str, Any]]) -> None:
    js_results = _run_js_metrics(configs)
    assert len(js_results) == len(configs)
    for cfg, js_out in zip(configs, js_results, strict=True):
        _assert_config_parity(cfg, js_out)


def test_python_js_math_parity_with_optional_adjustments() -> None:
    cfg: dict[str, Any] = {
        "symbol": "ADJ",
        "model": {
            "preferences": {
                "horizon": 5,
                "kellyScale": 0.5,
                "riskFreeRate": 0.04,
                "dilutionRate": 0.02,
                "cashHaircut": 0.6,
            }
        },
        "market": {"price": 80.0, "eps": 5.0, "dividendYield": 1.0, "netCashPerShare": 25.0},
        "risk": {"volatility": 0.40},
        "scenarios": [
            {
                "id": "bull",
                "name": "Bull",
                "prob": 0.25,
                "growth": {"epsCagr": 0.16, "nearTermCagr": 0.30, "nearTermYears": 2},
                "valuation": {"exitPe": 22.0},
            },
            {
                "id": "base",
                "name": "Base",
                "prob": 0.55,
                "growth": {"epsCagr": 0.10, "nearTermCagr": 0.20, "nearTermYears": 2},
                "valuation": {"exitPe": 16.0},
            },
            {
                "id": "bear",
                "name": "Bear",
                "prob": 0.20,
                "growth": {"epsCagr": -0.05},
                "valuation": {"exitPe": 10.0},
            },
        ],
    }
    js_results = _run_js_metrics([cfg])
    assert len(js_results) == 1
    _assert_config_parity(cfg, js_results[0])


@pytest.mark.parametrize("operating", [False, True])
def test_history_bands_match_decision_and_independent_hurdles(operating: bool) -> None:
    cfg = {
        "meta": {"asOf": "2026-02-02"},
        "market": {"price": 80, "eps": 4},
        "model": {
            "preferences": {
                "horizon": 1,
                "targetCagr": 0.12,
                "benchmark": 0.065,
                "overrides": {"epsBasis": "taxedOperating"} if operating else {},
            }
        },
        "scenarios": [
            {"prob": 0.5, "growth": {"epsCagr": 0}, "valuation": {"exitPe": pe}} for pe in (10, 40)
        ],
    }
    # Terminal values 40 and 160 give mean 100 and geometric mean 80.
    expected = {
        "strongBuy": 80 / 1.12 if operating else 100 / 1.17,
        "buy": 80 / 1.065 if operating else 100 / 1.12,
        "fair": 100 / 1.065,
        "sell": 100 / 1.04,
    }
    js = _run_js_metrics([cfg])[0]
    assert js["bands"] == pytest.approx(expected)
    assert js["zone"] == "FAIR"
    (row,) = sync_configs.build_valuation_history("TEST", cfg, include_git=False)
    assert {k: row[k] for k in expected} == pytest.approx(js["bands"], abs=5e-5)
    if operating:
        assert row["buy"] < 80 <= row["fair"]


@pytest.mark.parametrize(
    "extra",
    [
        {"multiple": 1.5},
        {"multiple": 0.8, "precomputedMultiple": 1.5},
        {"precomputedMultiple": 0.8, "precomputedCagr": 0.5},
        {"precomputedCagr": -0.2, "scenarioCagr": 0.5},
        {"multiple": "bad"},
    ],
)
def test_conflicting_scenario_returns_block_both_engines(extra: dict) -> None:
    cfg = {
        "market": {"price": 100, "eps": 4},
        "model": {"preferences": {"horizon": 1}},
        "risk": {"volatility": 0},
        "scenarios": [{"prob": 1, "growth": {"epsCagr": 0}, "valuation": {"exitPe": 20}, **extra}],
    }
    js = _run_js_metrics([cfg])[0]
    assert js["bands"] is None
    assert sync_configs._compute_scenario_metrics(cfg) is None
    assert sync_configs.compute_iso_cagr_bands_from_config(cfg) is None
    _assert_config_parity(cfg, js)


def test_matching_cached_returns_are_checks_not_replacements() -> None:
    cfg: dict[str, Any] = {
        "market": {"price": 100, "eps": 4},
        "model": {"preferences": {"horizon": 1}},
        "risk": {"volatility": 0},
        "scenarios": [
            {
                "prob": 1,
                "growth": {"epsCagr": 0},
                "valuation": {"exitPe": 20},
                "multiple": 0.8,
                "precomputedCagr": -0.2,
            }
        ],
    }
    js = _run_js_metrics([cfg])[0]
    _assert_config_parity(cfg, js)
    assert js["expectedCagr"] == pytest.approx(-0.2)
    assert js["fullKelly"] == 0
    cfg["market"]["price"] = 200
    js = _run_js_metrics([cfg])[0]
    assert js["expectedCagr"] is None
    _assert_config_parity(cfg, js)
