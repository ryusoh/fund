"""Cross-language parity tests between sync_configs.py and decision.js."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path
from typing import Any, cast

from scripts.analysis import sync_configs
from scripts.analysis.kelly_math import compute_brb_drawdown_bound, solve_brb_kelly

ROOT = Path(__file__).resolve().parents[2]
DECISION_JS = ROOT / "js" / "pages" / "analysis" / "decision.js"


def _run_js_metrics(configs: list[dict]) -> list[dict]:
    script = (
        f"import {{ computeMetrics }} from {json.dumps(DECISION_JS.as_uri())};\n"
        "const configs = JSON.parse(process.argv[1]);\n"
        "const out = configs.map((cfg) => {\n"
        "  const m = computeMetrics(cfg);\n"
        "  return {\n"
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
        ["node", "--input-type=module", "-e", script, json.dumps(configs)],
        cwd=ROOT,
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
    live_symbols = ["AEHR", "ANET", "CBRS", "GOOG", "PDD", "VT"]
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
        ]
    )

    js_results = _run_js_metrics(configs)
    assert len(js_results) == len(configs)

    for cfg, js_out in zip(configs, js_results, strict=True):
        py_cfg = copy.deepcopy(cfg)
        sync_configs.recompute_derived(py_cfg)
        py_derived = py_cfg["derived"]
        py_kelly = py_derived["kelly"]
        sym = cfg["symbol"]
        _assert_parity(
            py_derived["expectedMultiple"], js_out["expectedMultiple"], f"{sym}.multiple"
        )
        _assert_parity(py_derived["expectedCagr"], js_out["expectedCagr"], f"{sym}.expectedCagr")
        _assert_parity(py_kelly["fullKelly"], js_out["fullKelly"], f"{sym}.fullKelly")
        _assert_parity(py_kelly["scaledKelly"], js_out["scaledKelly"], f"{sym}.scaledKelly")

        metrics = sync_configs._compute_scenario_metrics(py_cfg)
        if metrics is None:
            py_brb = None
            py_dd_bound = None
        else:
            _, _, scenario_returns = metrics
            prefs = (py_cfg.get("model") or {}).get("preferences") or {}
            overrides = prefs.get("overrides") or {}
            sigma = overrides.get("volatility", (py_cfg.get("risk") or {}).get("volatility"))
            rf = prefs.get("riskFreeRate", 0.04)
            kelly_scale = prefs.get("kellyScale", 0.5)
            py_brb = solve_brb_kelly(scenario_returns, sigma, rf)
            py_fk = py_kelly["fullKelly"]
            raw_fk = (
                py_kelly["scaledKelly"] / kelly_scale
                if py_kelly["scaledKelly"] is not None and kelly_scale > 0
                else py_fk
            )
            py_dd_bound = (
                compute_brb_drawdown_bound(
                    scenario_returns, sigma, raw_fk * kelly_scale, risk_free_rate=rf
                )
                if raw_fk is not None and kelly_scale >= 0
                else None
            )
        _assert_parity(py_brb, js_out["brbKelly"], f"{sym}.brbKelly")
        _assert_parity(py_dd_bound, js_out["brbDrawdownBound"], f"{sym}.brbDrawdownBound")
