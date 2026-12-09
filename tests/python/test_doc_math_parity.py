"""Parity checks binding living Markdown specifications and thesis docs to code/JSON."""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

import pytest

from scripts.analysis import kelly_math, parameter_posteriors, verify_thesis

ROOT = Path(__file__).resolve().parents[2]
SPEC_MD = ROOT / "docs" / "fermat-pascal-kelly-system.md"
DECISION_JS = ROOT / "js" / "pages" / "analysis" / "decision.js"
PARITY_TEST = ROOT / "tests" / "python" / "test_analysis_math_parity.py"
THESIS_DIR = ROOT / "docs" / "thesis"
ANALYSIS_DIR = ROOT / "data" / "analysis"

SPEC_CONST_RE = re.compile(r"`([A-Z][A-Z0-9_]+)\s*=\s*(-?\d+(?:\.\d+)?)`")
JS_CONST_RE = re.compile(r"^export const ([A-Z][A-Z0-9_]+)\s*=\s*(-?\d+(?:\.\d+)?);", re.M)


def test_spec_constants_match_python_and_js() -> None:
    if not SPEC_MD.is_file() or not DECISION_JS.is_file() or not PARITY_TEST.is_file():
        pytest.skip("spec, JS engine, or parity test missing in isolated runner")

    spec_text = SPEC_MD.read_text(encoding="utf-8")
    js_text = DECISION_JS.read_text(encoding="utf-8")
    parity_text = PARITY_TEST.read_text(encoding="utf-8")

    spec_consts: dict[str, float] = {}
    for name, raw_val in SPEC_CONST_RE.findall(spec_text):
        val = float(raw_val)
        if name in spec_consts:
            assert spec_consts[name] == pytest.approx(val, abs=1e-12)
        spec_consts[name] = val

    required = (
        "DEFAULT_RISK_FREE_RATE",
        "KELLY_FRACTION_CAP",
        "DEFAULT_MAX_DRAWDOWN",
        "DEFAULT_DRAWDOWN_TOLERANCE",
        "CONFLICT_Z_THRESHOLD",
    )
    for name in required:
        assert name in spec_consts, f"{name} missing from {SPEC_MD}"

    js_consts = {name: float(raw_val) for name, raw_val in JS_CONST_RE.findall(js_text)}
    for name in required:
        if name in js_consts or name != "CONFLICT_Z_THRESHOLD":
            assert js_consts[name] == pytest.approx(spec_consts[name], abs=1e-12)

    assert parameter_posteriors.CONFLICT_Z_THRESHOLD == pytest.approx(
        spec_consts["CONFLICT_Z_THRESHOLD"], abs=1e-12
    )

    assert kelly_math.DEFAULT_MAX_DRAWDOWN == pytest.approx(
        spec_consts["DEFAULT_MAX_DRAWDOWN"], abs=1e-12
    )
    assert kelly_math.DEFAULT_DRAWDOWN_TOLERANCE == pytest.approx(
        spec_consts["DEFAULT_DRAWDOWN_TOLERANCE"], abs=1e-12
    )

    sig = inspect.signature(kelly_math.solve_gh7_kelly)
    assert sig.parameters["risk_free_rate"].default == pytest.approx(
        spec_consts["DEFAULT_RISK_FREE_RATE"], abs=1e-12
    )
    assert sig.parameters["cap"].default == pytest.approx(
        spec_consts["KELLY_FRACTION_CAP"], abs=1e-12
    )

    assert "`< 0.15`" in spec_text
    assert "thesisIntactProbability < 0.15" in js_text
    assert "`1e-4`" in spec_text
    assert "< 1e-4" in parity_text


def test_live_thesis_md_scenarios_match_analysis_json() -> None:
    if not THESIS_DIR.is_dir() or not ANALYSIS_DIR.is_dir():
        pytest.skip("docs/thesis or data/analysis missing in isolated runner")

    checked: list[str] = []
    for md_path in sorted(THESIS_DIR.glob("*.md")):
        sym = md_path.stem.upper()
        json_path = ANALYSIS_DIR / f"{sym}.json"
        if not json_path.is_file():
            continue
        config = json.loads(json_path.read_text(encoding="utf-8"))
        result = verify_thesis.check_thesis_md_scenario_parity(sym, config, repo_root=ROOT)
        assert result["status"] == "PASS", f"{sym}: {result['detail']}"
        checked.append(sym)

    assert len(checked) >= 4
