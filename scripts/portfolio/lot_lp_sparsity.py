#!/usr/bin/env python3.11
"""WO-P6d evaluation: MILP sparsity for presented lot allocations.

The LP closest fit returns a vertex, which for many-sell tickers can still
touch sells+lots pairs. This module evaluates whether adding binary gating
variables ``y[s,b]`` with ``x[s,b] <= upper_bound * y[s,b]`` and minimizing
their count — while lexicographically freezing the achieved remaining cost —
produces measurably sparser presentations without weakening the accepted cost
constraint or the failure-closed read-only contract.

Evaluation rule: a sparse representative is reported only when its remaining
cost stays within the accepted tolerance of the LP target; time limits or
non-optimal terminations fall back to the LP representative unchanged.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from scripts.portfolio.lot_lp_diagnostics import PairAllocation
from scripts.portfolio.lot_lp_model import MODEL_VERSION, TickerLpModel
from scripts.portfolio.lot_lp_solver import (
    SolverBackendError,
    _apply_deterministic_options,
    _build_highs_model,
    _decimal_solution,
    _linear_expression,
    _load_highs,
    _removed_cost_terms,
)
from scripts.portfolio.reconcile_holdings import ACTIVE_SHARE_TOLERANCE, Issue, format_decimal

SPARSITY_TIME_LIMIT_SECONDS = 30.0
SPARSE_STATUS = 'sparse_status'
# Tiebreak weight keeps equal-sparsity solutions deterministic without
# materially changing the pair-count objective.
_COST_TIEBREAK = 1e-9


@dataclass(frozen=True)
class SparsityReport:
    ticker: str
    model_version: int
    options: Dict[str, str]
    status: str
    pair_count: int
    lp_pair_count: int
    remaining_cost: Decimal
    target_remaining: Decimal
    cost_deviation: Decimal
    solve_time_seconds: Decimal
    mip_gap: Optional[Decimal]
    allocations: Tuple[PairAllocation, ...] = field(default_factory=tuple)
    issues: Tuple[Issue, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, object]:
        return {
            'model_version': str(self.model_version),
            'ticker': self.ticker,
            'options': dict(sorted(self.options.items())),
            'status': self.status,
            'pair_count': str(self.pair_count),
            'lp_pair_count': str(self.lp_pair_count),
            'remaining_cost': format_decimal(self.remaining_cost),
            'target_remaining': format_decimal(self.target_remaining),
            'cost_deviation': format_decimal(self.cost_deviation),
            'solve_time_seconds': format_decimal(self.solve_time_seconds),
            'mip_gap': format_decimal(self.mip_gap) if self.mip_gap is not None else '',
            'allocations': [allocation.to_dict() for allocation in self.allocations],
            'issues': [issue.to_dict() for issue in self.issues],
        }


def _positive_allocations(
    model: TickerLpModel, solution: List[Decimal]
) -> Tuple[PairAllocation, ...]:
    return tuple(
        PairAllocation(
            sell_index=pair.sell_index,
            lot_index=pair.lot_index,
            quantity=solution[index],
        )
        for index, pair in enumerate(model.allocation_pairs)
        if solution[index] > ACTIVE_SHARE_TOLERANCE
    )


def _remaining_cost(model: TickerLpModel, solution: List[Decimal]) -> Decimal:
    removed = sum(
        (model.cost_variables[index].unit_cost * value for index, value in enumerate(solution)),
        Decimal('0'),
    )
    return model.total_basis - model.fixed_removed_basis - removed


def _mip_gap(highs: Any, objective_value: float) -> Optional[Decimal]:
    info = highs.getInfo()
    dual_bound = getattr(info, 'mip_dual_bound', None)
    if (
        dual_bound is None
        or objective_value == 0
        or not math.isfinite(objective_value)
        or not math.isfinite(float(dual_bound))
    ):
        return None
    return abs(Decimal(str(objective_value)) - Decimal(str(dual_bound))) / abs(
        Decimal(str(objective_value))
    )


def sparse_representative(
    model: TickerLpModel,
    lp_allocations: Tuple[PairAllocation, ...],
    target_remaining: Decimal,
    cost_tolerance: Decimal,
    time_limit: float = SPARSITY_TIME_LIMIT_SECONDS,
) -> SparsityReport:
    """Minimize active sell/lot pairs around an accepted LP remaining cost."""
    lp_pair_count = len(lp_allocations)

    def _fallback(
        issues: Tuple[Issue, ...], options: Optional[Dict[str, str]] = None
    ) -> SparsityReport:
        return SparsityReport(
            ticker=model.ticker,
            model_version=MODEL_VERSION,
            options=options or {},
            status='FALLBACK_LP',
            pair_count=lp_pair_count,
            lp_pair_count=lp_pair_count,
            remaining_cost=target_remaining,
            target_remaining=target_remaining,
            cost_deviation=Decimal('0'),
            solve_time_seconds=Decimal('0'),
            mip_gap=None,
            allocations=lp_allocations,
            issues=issues,
        )

    if not model.allocation_pairs:
        return _fallback((Issue(SPARSE_STATUS, model.ticker, 'no allocation pairs to sparsify'),))
    try:
        highspy = _load_highs()
    except SolverBackendError as exc:
        return _fallback((Issue(SPARSE_STATUS, model.ticker, str(exc)),))

    started = time.monotonic()
    highs = highspy.Highs()
    options = _apply_deterministic_options(highs, time_limit)
    variables, _by_sell = _build_highs_model(highs, model)
    count = len(model.allocation_pairs)

    constant = float(model.total_basis - model.fixed_removed_basis)
    negated = _linear_expression(
        highspy, [(v, -c) for v, c in _removed_cost_terms(variables, model)]
    )
    remaining = constant + negated
    highs.addConstr(remaining <= float(target_remaining + cost_tolerance))
    highs.addConstr(remaining >= float(target_remaining - cost_tolerance))

    binary_type = highspy.HighsVarType.kInteger
    gates = [
        highs.addVariable(lb=0.0, ub=1.0, type=binary_type, name=f'y_{index}')
        for index in range(count)
    ]
    for index, pair in enumerate(model.allocation_pairs):
        highs.addConstr(variables[index] <= float(pair.upper_bound) * gates[index])
    pair_terms = [(gates[index], Decimal('1')) for index in range(count)]
    cost_tiebreak = [
        (variables[index], model.cost_variables[index].unit_cost * Decimal(str(_COST_TIEBREAK)))
        for index in range(count)
    ]
    highs.minimize(_linear_expression(highspy, pair_terms + cost_tiebreak))

    status = highs.getModelStatus()
    elapsed = Decimal(str(time.monotonic() - started))
    solution = _decimal_solution(highs, count)
    valid = bool(highs.getSolution().value_valid)
    remaining_cost = _remaining_cost(model, solution)
    deviation = abs(remaining_cost - target_remaining)
    info = highs.getInfo()
    gap = _mip_gap(highs, float(info.objective_function_value))

    if status == highspy.HighsModelStatus.kOptimal:
        report_status = 'OPTIMAL_SPARSE'
        issues: Tuple[Issue, ...] = ()
    elif status == highspy.HighsModelStatus.kTimeLimit and valid:
        report_status = 'TIME_LIMIT_SPARSE'
        issues = (
            Issue(
                SPARSE_STATUS,
                model.ticker,
                f'MILP hit time limit; accepting incumbent with mip_gap={format_decimal(gap)}',
            ),
        )
    else:
        return SparsityReport(
            ticker=model.ticker,
            model_version=MODEL_VERSION,
            options=options,
            status='FALLBACK_LP',
            pair_count=lp_pair_count,
            lp_pair_count=lp_pair_count,
            remaining_cost=target_remaining,
            target_remaining=target_remaining,
            cost_deviation=Decimal('0'),
            solve_time_seconds=elapsed,
            mip_gap=gap,
            allocations=lp_allocations,
            issues=(
                Issue(
                    SPARSE_STATUS,
                    model.ticker,
                    f'MILP status {status.name}; LP representative kept',
                ),
            ),
        )
    if deviation > cost_tolerance:
        return SparsityReport(
            ticker=model.ticker,
            model_version=MODEL_VERSION,
            options=options,
            status='FALLBACK_LP',
            pair_count=lp_pair_count,
            lp_pair_count=lp_pair_count,
            remaining_cost=remaining_cost,
            target_remaining=target_remaining,
            cost_deviation=deviation,
            solve_time_seconds=elapsed,
            mip_gap=gap,
            allocations=lp_allocations,
            issues=(
                Issue(
                    SPARSE_STATUS,
                    model.ticker,
                    'sparse solution violated the cost freeze; LP representative kept',
                ),
            ),
        )
    return SparsityReport(
        ticker=model.ticker,
        model_version=MODEL_VERSION,
        options=options,
        status=report_status,
        pair_count=len(_positive_allocations(model, solution)),
        lp_pair_count=lp_pair_count,
        remaining_cost=remaining_cost,
        target_remaining=target_remaining,
        cost_deviation=deviation,
        solve_time_seconds=elapsed,
        mip_gap=gap,
        allocations=_positive_allocations(model, solution),
        issues=issues,
    )


def sparsity_reports_to_dict(reports: Dict[str, SparsityReport]) -> Dict[str, object]:
    return {
        'model_version': str(MODEL_VERSION),
        'tickers': {ticker: report.to_dict() for ticker, report in sorted(reports.items())},
    }
