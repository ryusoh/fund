"""Static navigation for financial work. No model imports or market access."""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

SPEC = "docs/fermat-pascal-kelly-system.md"
RESEARCH = "docs/operations/valuation-research.md"
DECISIONS = "docs/agents/financial-maintenance.md"


class Domain(NamedTuple):
    guide: str
    invariant: str
    owners: tuple[str, ...]
    tests: tuple[str, ...]


DOMAINS = {
    "inputs": Domain(
        SPEC + "#12-field-ownership--schema-contracts",
        "Edit reviewed assumptions under valuation/. Regenerate data/. Check both source clocks.",
        ("valuation_inputs", "valuation_freshness", "valuation_snapshot", "sync_configs"),
        ("valuation_snapshot", "valuation_refresh"),
    ),
    "valuation": Domain(
        SPEC + "#22-core-formulas",
        "Separate terminal price from reinvested dividends. Dated cash replaces market cash. "
        "Exit P/E and terminal price studies require python3 -m scripts.analysis.valuation_ratchet.",
        ("scenario_math", "burn_in", "js/pages/analysis/decision.js"),
        ("analysis_math_parity", "financial_examples"),
    ),
    "sizing": Domain(
        SPEC + "#3-gh-7-volatility-blended-discrete-kelly-sizing",
        "Preserve GH-7 parity, drawdown bounds, policy caps and USD-normalized weights.",
        ("kelly_math", "portfolio_kelly", "risk_alerts", "js/pages/analysis/decision.js"),
        ("math_properties", "portfolio_kelly", "analysis_math_parity"),
    ),
    "decisions": Domain(
        SPEC + "#4-deterministic-3-gate-decision-engine",
        "Check thesis first. Respect event holds and the geometric return guard.",
        ("js/pages/analysis/decision.js", "js/pages/analysis/eventModel.js"),
        ("financial_examples", "tests/js/pages/analysis/decision.test.js"),
    ),
    "research": Domain(
        RESEARCH + "#study-map",
        "Freeze origins and exclude future evidence. Before exit P/E or terminal price trials run "
        "python3 -m scripts.analysis.valuation_ratchet. Require register, score and check before "
        "promotion review.",
        (
            "valuation_daily",
            "valuation_replay",
            "forecast_eval",
            "valuation_learning",
            "valuation_ratchet",
        ),
        ("valuation_replay", "valuation_pit_controls", "forecast_eval", "valuation_ratchet"),
    ),
    "accounting": Domain(
        "docs/data/twrr-data-pipeline.md",
        "Neither external flows nor splits create returns. Verify FX dates and price coverage.",
        ("scripts/twrr/step06_compute_twrr.py", "scripts/twrr/step02_apply_splits.py"),
        ("step02_apply_splits_values", "step06_compute_twrr", "twrr_acceptance"),
    ),
}


def domains(path: str) -> set[str]:
    stem = Path(path).stem.removeprefix("test_")
    if path.startswith(("scripts/portfolio/", "scripts/pnl/", "scripts/twrr/")) or (
        path.startswith("tests/python/test_")
        and stem.startswith(("step0", "twrr", "reconcile_holdings"))
    ):
        return {"accounting"}
    if path.startswith(("valuation/forecast", "docs/operations/valuation-research")):
        return {"research"}
    if path.startswith(("valuation/", "data/analysis/", "docs/thesis/", "schemas/analysis")):
        return {"inputs", "valuation", "decisions", "sizing"}
    if path.startswith(
        (
            "js/pages/analysis/",
            "tests/js/pages/analysis/",
            "js/transactions/terminal/handlers/analysis",
            "scripts/commands/financial",
            "scripts/diagnostics/model_",
            "tests/python/test_financial_reports",
            SPEC,
        )
    ):
        return {"valuation", "decisions", "sizing", "inputs"}
    if path.startswith("tests/python/test_"):
        if stem.startswith(("math_properties", "analysis_math", "financial_examples", "doc_math")):
            return {"valuation", "sizing", "decisions"}
        if not (
            Path(__file__).parents[1] / "analysis" / f"{stem}.py"
        ).is_file() and not stem.startswith(("valuation_", "sync_configs", "forecast_")):
            return set()
    elif not path.startswith(("scripts/analysis/", "scripts/ratios/")):
        return set()
    if stem.startswith(("kelly", "portfolio_kelly", "risk_alerts")):
        return {"sizing", "valuation"}
    if stem.startswith(
        (
            "sync_configs",
            "valuation_refresh",
            "valuation_freshness",
            "valuation_inputs",
            "valuation_snapshot",
            "verify_thesis",
        )
    ):
        return {"inputs", "valuation", "sizing", "decisions"}
    if stem.startswith(
        (
            "valuation_",
            "research_",
            "exit_pe",
            "joint_shadow",
            "forecast",
            "operating_",
            "annual_",
            "underwriting",
            "timing_",
            "economic_",
            "opportunity_",
            "rolling_origin",
        )
    ):
        return {"research", "inputs", "valuation"}
    return {"inputs", "valuation"}


def describe(paths: list[str]) -> dict[str, dict[str, Any]]:
    matched = set().union(*(domains(path) for path in paths))
    return {
        name: dict(
            guide=domain.guide,
            invariant=domain.invariant,
            owners=[s if "/" in s else f"scripts/analysis/{s}.py" for s in domain.owners],
            checks=[
                (
                    f"make test-js FILE={test}"
                    if "/" in test
                    else f"make test-py FILE=tests/python/test_{test}.py"
                )
                for test in domain.tests
            ],
        )
        for name, domain in DOMAINS.items()
        if name in matched
    }
