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
    (
        'scripts/figures/generate_yield_data.py',
        '100 * projected / market_value',
        'projected / market_value',
        'test_financial_paths.py::test_yield_is_a_percentage_and_exactly_one_year_exits_the_window',
    ),
    (
        'scripts/figures/generate_yield_data.py',
        'daily.rolling("365D")',
        'daily.rolling("366D")',
        'test_financial_paths.py::test_yield_is_a_percentage_and_exactly_one_year_exits_the_window',
    ),
    (
        'scripts/analysis/belief_gap.py',
        'min(scaled_k, float(inputs["maxWeight"]))',
        'max(scaled_k, float(inputs["maxWeight"]))',
        'test_risk_oracles.py::test_price_band_and_weight_cap',
    ),
    (
        'scripts/analysis/belief_gap.py',
        'r_tgt + 0.05) ** horizon',
        'r_tgt + 0.005) ** horizon',
        'test_risk_oracles.py::test_price_band_and_weight_cap',
    ),
    (
        'scripts/analysis/portfolio_kelly.py',
        'np.std(simple_rets, ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR)',
        'np.std(simple_rets, ddof=1)',
        'test_risk_oracles.py::test_portfolio_statistics_keep_units_and_lower_tail',
    ),
    (
        'scripts/analysis/portfolio_kelly.py',
        'compute_daily_cvar(simple_rets, alpha=0.05)',
        'compute_daily_cvar(simple_rets, alpha=0.95)',
        'test_risk_oracles.py::test_portfolio_statistics_keep_units_and_lower_tail',
    ),
    (
        'scripts/analysis/portfolio_kelly.py',
        'np.mean(log_rets)) * TRADING_DAYS_PER_YEAR',
        'np.mean(simple_rets)) * TRADING_DAYS_PER_YEAR',
        'test_risk_oracles.py::test_portfolio_statistics_keep_units_and_lower_tail',
    ),
    (
        'scripts/analysis/portfolio_kelly.py',
        'float(risky_w[i] * risky_w[j])',
        'float(risky_w[i] + risky_w[j])',
        'test_risk_oracles.py::test_equity_weights_drive_correlation_and_portfolio_alert',
    ),
    (
        'scripts/analysis/portfolio_kelly.py',
        'count = int(mass)',
        'count = round(mass)',
        'test_risk_oracles.py::test_tail_weights_interpolate_only_the_next_observation',
    ),
    (
        'scripts/analysis/portfolio_kelly.py',
        'ann_geo, 6',
        'ann_geo / TRADING_DAYS_PER_YEAR, 6',
        'test_risk_oracles.py::test_portfolio_statistics_keep_units_and_lower_tail',
    ),
    (
        'scripts/analysis/valuation_risk.py',
        'wealth / np.maximum.accumulate(wealth)',
        'wealth / np.max(wealth)',
        'test_risk_oracles.py::test_only_running_peaks_count_and_risk_is_annual',
    ),
    (
        'scripts/analysis/valuation_risk.py',
        'np.std(returns, ddof=1) * math.sqrt(252)',
        'np.std(returns, ddof=1)',
        'test_risk_oracles.py::test_only_running_peaks_count_and_risk_is_annual',
    ),
    (
        'scripts/analysis/risk_alerts.py',
        'drawdown < warn_dd',
        'drawdown <= warn_dd',
        'test_risk_oracles.py::test_warning_includes_an_exact_binary_threshold',
    ),
    (
        'scripts/analysis/risk_alerts.py',
        'pair_w = weights[sym_a] * weights[sym_b]',
        'pair_w = 1.0',
        'test_risk_oracles.py::test_equity_weights_drive_correlation_and_portfolio_alert',
    ),
    (
        'scripts/analysis/factor_attribution.py',
        'resid, ddof=k + 1',
        'resid, ddof=1',
        'test_risk_oracles.py::test_residual_risk_consumes_one_degree_per_fitted_coefficient',
    ),
    (
        'scripts/utils/sharpe_stats.py',
        'benchmark_sr_annual / math.sqrt(periods_per_year)',
        'benchmark_sr_annual * math.sqrt(periods_per_year)',
        'test_risk_oracles.py::test_psr_annual_benchmark_and_pearson_kurtosis',
    ),
    (
        'scripts/utils/sharpe_stats.py',
        '(kurt - 1.0) / 4.0',
        '(kurt - 3.0) / 4.0',
        'test_risk_oracles.py::test_psr_annual_benchmark_and_pearson_kurtosis',
    ),
    (
        'scripts/analysis/xbrl_fundamentals.py',
        '(p_date - observations[j][0]).days <= lookback_days',
        '(p_date - observations[j][0]).days < lookback_days',
        'test_risk_oracles.py::test_pe_lookback_includes_the_left_boundary',
    ),
    (
        'scripts/twrr/step04_compute_holdings.py',
        'held = holdings > 0',
        'held = holdings > 0.01',
        'test_financial_paths.py::test_flat_round_trip_is_flat_before_and_after_a_later_reverse_split[0.01-1]',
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
