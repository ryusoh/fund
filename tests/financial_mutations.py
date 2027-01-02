"""Bounded economic fault drills. Run only on disposable copies with make financial-mutations."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PE = "js/transactions/realtimeData.js"
RATIOS = "scripts/ratios/calculate_ratios.py"
PNL = "scripts/pnl/update_daily_pnl.py"
FIFO = "test_capm.py::test_fifo_preserves_fractional_unit_cost_before_realized_gain_fx"
PE_CASE = "should process dynamic PE values and calculate portfolio PE"
PE_SUITE = "tests/js/transactions/realtimeData.test.js"

# Each mutant must fail its designated numeric assertion on its own.
PY_CASES = [
    (
        "scripts/twrr/step06_compute_twrr.py",
        "capital = market_value.shift(1, fill_value=0.0) + deposits",
        "capital = market_value.shift(1, fill_value=0.0)",
        "test_twrr_acceptance.py::test_an_external_deposit_is_not_counted_as_investment_return",
    ),
    (
        RATIOS,
        "lots.append([qty, price])",
        "lots.appendleft([qty, price])",
        "test_capm.py::test_net_contributions_exclude_reinvestment_and_fifo_charges_fees",
    ),
    (RATIOS, "realized_gain_total * rate", "realized_gain_total / rate", FIFO),
    (RATIOS, "trade_value / qty if qty", "round(trade_value / qty, 2) if qty", FIFO),
    (
        PNL,
        "cash.contribution * rate",
        "cash.contribution * rate.shift(fill_value=1)",
        "test_update_daily_pnl.py::test_closed_ledger_credits_income_and_excludes_internal_and_external_funding",
    ),
    (
        PNL,
        "(cash.withdrawal + values.income + cash.internal_cash) * rate",
        "(cash.withdrawal + cash.internal_cash) * rate + values.income * rate.shift(fill_value=1)",
        "test_update_daily_pnl.py::test_income_uses_payment_session_fx_and_never_becomes_external_funding",
    ),
    (
        "scripts/portfolio/equity_ledger.py",
        "observed = quotes.where(sessions)",
        "observed = quotes",
        "test_twrr_acceptance.py::test_weekend_quote_cannot_turn_a_monday_deposit_into_a_gain[150-150]",
    ),
]
JS_CASES = [
    ("value / forwardValue", "value / trailingValue"),
    ("weightSum / yieldSum", "weightSum * yieldSum"),
    ("value / trailingValue", "value * trailingValue"),
    ("value / forwardValue", "value * forwardValue"),
]


def run(tree: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=tree,
        env=dict(os.environ, TZ="UTC", PYTHONPATH=str(tree), PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        timeout=120,
    )


def check(tree: Path, path: str, before: str, after: str, test: str) -> None:
    source = tree / path
    original = source.read_text()
    if original.count(before) != 1:
        raise ValueError(f"Review mutation target in {path}: {before}")
    source.write_text(original.replace(before, after))
    try:
        if path == PE:
            result = jest(tree)
            failure = jest_case(result)
            caught = failure["status"] == "failed" and "toBeCloseTo" in str(
                failure["failureMessages"]
            )
        else:
            result = run(tree, [*PYTEST, "tests/python/" + test])
            caught = (
                "1 failed" in result.stdout
                and re.search(r"^E\s+(?:assert|AssertionError)\b", result.stdout, re.MULTILINE)
                is not None
            )
        if result.returncode != 1 or not caught:
            raise RuntimeError(
                f"Undetected or invalid mutant {path}: {after}\n{result.stdout[-1200:]}{result.stderr[-600:]}"
            )
        print(f"Killed {path}: {after}")
    finally:
        source.write_text(original)


PYTEST = [
    sys.executable,
    "-m",
    "pytest",
    "-o",
    "addopts=",
    "-q",
    "--tb=short",
    "-p",
    "no:cacheprovider",
]


def jest(tree: Path) -> subprocess.CompletedProcess[str]:
    return run(
        tree,
        [
            "node_modules/.bin/jest",
            "--runInBand",
            "--json",
            "-t",
            PE_CASE,
            "--runTestsByPath",
            PE_SUITE,
        ],
    )


def jest_case(result: subprocess.CompletedProcess[str]) -> dict:
    if not result.stdout:
        raise RuntimeError(result.stderr)
    report = json.loads(result.stdout)
    [suite] = report["testResults"]
    [case] = [r for r in suite["assertionResults"] if r["title"] == PE_CASE]
    return dict(case)


def main() -> None:
    with TemporaryDirectory() as folder:
        tree = Path(folder)
        for name in ("scripts", "js"):
            shutil.copytree(ROOT / name, tree / name, ignore=shutil.ignore_patterns("__pycache__"))
        tests = sorted({"tests/python/" + row[-1] for row in PY_CASES})
        for item in [*tests, "package.json", PE_SUITE]:
            target = tree / item.split("::")[0]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / target.relative_to(tree), target)
        (tree / "node_modules").symlink_to(ROOT / "node_modules", target_is_directory=True)
        baseline = run(tree, [*PYTEST, *tests])
        if baseline.returncode or f"{len(tests)} passed" not in baseline.stdout:
            raise RuntimeError(baseline.stdout + baseline.stderr)
        js = jest(tree)
        if js.returncode or jest_case(js)["status"] != "passed":
            raise RuntimeError(js.stderr)
        for case in PY_CASES:
            check(tree, *case)
        for before, after in JS_CASES:
            check(tree, PE, before, after, PE_CASE)


if __name__ == "__main__":
    main()
