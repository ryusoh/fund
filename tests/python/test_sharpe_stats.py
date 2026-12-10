"""Tests for scripts.utils.sharpe_stats."""

from __future__ import annotations

import math
import random

import pytest

from scripts.utils.sharpe_stats import compute_probabilistic_sharpe


def test_probabilistic_sharpe_normal_positive_and_benchmark_shift() -> None:
    # Alternating +0.015 / -0.005 series has zero skew, positive drift, kurt ~ 1
    rets = [0.015 if i % 2 == 0 else -0.005 for i in range(120)]
    st_zero = compute_probabilistic_sharpe(rets, benchmark_sr_annual=0.0, periods_per_year=252.0)
    assert st_zero["n"] == 120
    assert st_zero["sharpe_period"] is not None and st_zero["sharpe_period"] > 0
    assert st_zero["sharpe_annual"] == pytest.approx(
        float(st_zero["sharpe_period"]) * math.sqrt(252.0), rel=1e-9
    )
    assert st_zero["skewness"] == pytest.approx(0.0, abs=1e-9)
    assert st_zero["kurtosis"] == pytest.approx(1.0, abs=1e-9)
    assert st_zero["psr"] is not None and float(st_zero["psr"]) > 0.99
    assert st_zero["sharpe_t_stat"] == pytest.approx(
        float(st_zero["sharpe_period"]) * math.sqrt(120), rel=1e-9
    )

    # Raising benchmark SR above realized SR drops PSR below 0.5
    assert st_zero["sharpe_annual"] is not None
    high_bench = float(st_zero["sharpe_annual"]) + 2.0
    st_high = compute_probabilistic_sharpe(
        rets, benchmark_sr_annual=high_bench, periods_per_year=252.0
    )
    assert st_high["psr"] is not None and float(st_high["psr"]) < 0.5


def test_probabilistic_sharpe_penalizes_negative_skew_and_fat_tails() -> None:
    rng = random.Random(7)
    base = [0.002 + 0.01 * (1.0 if rng.random() > 0.5 else -1.0) for _ in range(100)]
    st_clean = compute_probabilistic_sharpe(base, periods_per_year=252.0)

    # Inject fat left tail while keeping positive mean
    skewed = [*base[:-2], -0.08, 0.08]
    st_skew = compute_probabilistic_sharpe(skewed, periods_per_year=252.0)
    assert st_clean["kurtosis"] is not None and st_skew["kurtosis"] is not None
    assert float(st_skew["kurtosis"]) > float(st_clean["kurtosis"])
    assert st_clean["psr"] is not None and st_skew["psr"] is not None
    assert float(st_skew["psr"]) < float(st_clean["psr"])


def test_probabilistic_sharpe_handles_degenerate_and_invalid_inputs() -> None:
    assert compute_probabilistic_sharpe([])["psr"] is None
    assert compute_probabilistic_sharpe([0.01])["psr"] is None
    assert compute_probabilistic_sharpe([0.01, 0.01, 0.01])["psr"] is None
    assert compute_probabilistic_sharpe([0.01, -0.01], periods_per_year=0.0)["psr"] is None
    assert compute_probabilistic_sharpe([0.01, -0.01], benchmark_sr_annual=math.nan)["psr"] is None

    # Non-finite values are skipped cleanly
    st = compute_probabilistic_sharpe([0.02, float("nan"), None, "bad", -0.01, 0.03])
    assert st["n"] == 3
    assert st["psr"] is not None
