"""Pure-stdlib Probabilistic Sharpe Ratio (Bailey & Lopez de Prado) statistics."""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def compute_probabilistic_sharpe(
    excess_returns: Iterable[Any],
    *,
    benchmark_sr_annual: float = 0.0,
    periods_per_year: float = 252.0,
) -> dict[str, float | int | None]:
    """Compute sample Sharpe, skewness, Pearson kurtosis, t-stat, and PSR(SR > SR0).

    Adjusts standard errors for finite sample length N, skewness (gamma3), and
    total Pearson kurtosis (gamma4, where Normal = 3.0). Pure stdlib so callers
    can run without scipy or numpy.
    """
    vals: list[float] = []
    for raw in excess_returns:
        try:
            num = float(raw)
        except (TypeError, ValueError):
            continue
        if math.isfinite(num):
            vals.append(num)

    n = len(vals)
    empty: dict[str, float | int | None] = {
        "n": n,
        "sharpe_period": None,
        "sharpe_annual": None,
        "sharpe_t_stat": None,
        "skewness": None,
        "kurtosis": None,
        "psr": None,
    }
    if n < 2 or not math.isfinite(periods_per_year) or periods_per_year <= 0.0:
        return empty
    if not math.isfinite(benchmark_sr_annual):
        return empty

    mean = sum(vals) / n
    centered = [x - mean for x in vals]
    sum_sq = sum(d * d for d in centered)
    sample_var = sum_sq / (n - 1)
    pop_var = sum_sq / n
    if sample_var <= 0.0 or pop_var <= 0.0:
        return empty

    sample_sd = math.sqrt(sample_var)
    pop_sd = math.sqrt(pop_var)
    if sample_sd <= 1e-12 or pop_sd <= 1e-12:
        return empty

    sr_period = mean / sample_sd
    sr_annual = sr_period * math.sqrt(periods_per_year)
    skew = sum((d / pop_sd) ** 3 for d in centered) / n
    kurt = sum((d / pop_sd) ** 4 for d in centered) / n

    sr_bench_period = benchmark_sr_annual / math.sqrt(periods_per_year)
    var_term = max(
        1.0 - skew * sr_period + ((kurt - 1.0) / 4.0) * (sr_period**2),
        1e-12,
    )
    z = ((sr_period - sr_bench_period) * math.sqrt(n - 1)) / math.sqrt(var_term)
    psr = min(1.0, max(0.0, _normal_cdf(z)))
    t_stat = sr_period * math.sqrt(n)

    return {
        "n": n,
        "sharpe_period": sr_period,
        "sharpe_annual": sr_annual,
        "sharpe_t_stat": t_stat,
        "skewness": skew,
        "kurtosis": kurt,
        "psr": psr,
    }
