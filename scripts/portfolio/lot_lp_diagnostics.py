#!/usr/bin/env python3.11
"""WO-P6c read-only diagnostics for accepted LP lot-inference solutions.

On top of the WO-P6b envelope/closest-fit solve, this module reports:

- allocation bounds for material sell/lot pairs under a frozen achieved cost
  (the near-optimal set is a polytope, so bounds are ranges, not counts);
- representative solutions (min-cost, max-cost, closest-fit, and both anchor
  rounding edges) with their positive per-pair allocations;
- rounding-interval sensitivity of the closest fit;
- per-lot remaining-quantity bounds and the unchanged allocation fraction.

Every bound solve is a fresh, bounded LP with deterministic options and a
strict cap on the number of solves. Nothing here writes to the ledger.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from scripts.portfolio.lot_lp_model import MODEL_VERSION, TickerLpModel
from scripts.portfolio.lot_lp_solver import (
    ANCHOR_ZERO_TOLERANCE,
    DEFAULT_TIME_LIMIT_SECONDS,
    OBJECTIVE_LABELS,
    SOLVER_STATUS,
    SolverBackendError,
    TickerSolverReport,
    _apply_deterministic_options,
    _build_highs_model,
    _clamp,
    _decimal_solution,
    _linear_expression,
    _load_highs,
    _removed_cost_terms,
)
from scripts.portfolio.reconcile_holdings import ACTIVE_SHARE_TOLERANCE, Issue, format_decimal

# A pair is material when its capacity is at least this fraction of the sell.
MATERIAL_PAIR_FRACTION = Decimal('0.01')
DEFAULT_MAX_BOUND_SOLVES = 128
DIAGNOSTICS_SKIPPED = 'diagnostics_skipped'


@dataclass(frozen=True)
class PairAllocation:
    sell_index: int
    lot_index: int
    quantity: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'sell_index': str(self.sell_index),
            'lot_index': str(self.lot_index),
            'quantity': format_decimal(self.quantity),
        }


@dataclass(frozen=True)
class RepresentativeSolution:
    label: str
    remaining_cost: Decimal
    allocations: Tuple[PairAllocation, ...]

    def to_dict(self) -> Dict[str, object]:
        return {
            'label': self.label,
            'remaining_cost': format_decimal(self.remaining_cost),
            'allocations': [allocation.to_dict() for allocation in self.allocations],
        }


@dataclass(frozen=True)
class AllocationBound:
    sell_index: int
    lot_index: int
    representative: Decimal
    minimum: Decimal
    maximum: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'sell_index': str(self.sell_index),
            'lot_index': str(self.lot_index),
            'representative': format_decimal(self.representative),
            'minimum': format_decimal(self.minimum),
            'maximum': format_decimal(self.maximum),
        }


@dataclass(frozen=True)
class LotRemainingBound:
    lot_index: int
    minimum: Decimal
    maximum: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'lot_index': str(self.lot_index),
            'minimum': format_decimal(self.minimum),
            'maximum': format_decimal(self.maximum),
        }


@dataclass(frozen=True)
class SensitivityPoint:
    label: str
    target: Decimal
    achieved: Decimal
    residual: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'label': self.label,
            'target': format_decimal(self.target),
            'achieved': format_decimal(self.achieved),
            'residual': format_decimal(self.residual),
        }


@dataclass(frozen=True)
class TickerDiagnostics:
    ticker: str
    model_version: int
    options: Dict[str, str]
    cost_tolerance: Decimal
    max_bound_solves: int
    pairs_examined: int
    pairs_truncated: int
    bound_solve_count: int
    representatives: Tuple[RepresentativeSolution, ...] = field(default_factory=tuple)
    allocation_bounds: Tuple[AllocationBound, ...] = field(default_factory=tuple)
    lot_remaining_bounds: Tuple[LotRemainingBound, ...] = field(default_factory=tuple)
    unchanged_fraction: Optional[Decimal] = None
    sensitivity: Tuple[SensitivityPoint, ...] = field(default_factory=tuple)
    issues: Tuple[Issue, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, object]:
        return {
            'model_version': str(self.model_version),
            'ticker': self.ticker,
            'options': dict(sorted(self.options.items())),
            'cost_tolerance': format_decimal(self.cost_tolerance),
            'max_bound_solves': str(self.max_bound_solves),
            'pairs_examined': str(self.pairs_examined),
            'pairs_truncated': str(self.pairs_truncated),
            'bound_solve_count': str(self.bound_solve_count),
            'representatives': [item.to_dict() for item in self.representatives],
            'allocation_bounds': [item.to_dict() for item in self.allocation_bounds],
            'lot_remaining_bounds': [item.to_dict() for item in self.lot_remaining_bounds],
            'unchanged_fraction': (
                format_decimal(self.unchanged_fraction)
                if self.unchanged_fraction is not None
                else ''
            ),
            'sensitivity': [item.to_dict() for item in self.sensitivity],
            'issues': [issue.to_dict() for issue in self.issues],
        }


def _remaining_expression(highspy: Any, highs: Any, variables: List[Any], model: TickerLpModel):
    constant = float(model.total_basis - model.fixed_removed_basis)
    negated = _linear_expression(
        highspy, [(v, -c) for v, c in _removed_cost_terms(variables, model)]
    )
    return constant + negated


def _fresh_model(highspy: Any, model: TickerLpModel, time_limit: float):
    highs = highspy.Highs()
    options = _apply_deterministic_options(highs, time_limit)
    variables, _by_sell = _build_highs_model(highs, model)
    return highs, variables, options


def _solve_capture(highs: Any, objective: Any, count: int):
    highs.minimize(objective)
    status = highs.getModelStatus()
    solution = _decimal_solution(highs, count)
    return status.name, solution


def _remaining_cost(model: TickerLpModel, solution: List[Decimal]) -> Decimal:
    removed = sum(
        (model.cost_variables[index].unit_cost * value for index, value in enumerate(solution)),
        Decimal('0'),
    )
    return model.total_basis - model.fixed_removed_basis - removed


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


def _anchor_residual(model: TickerLpModel, remaining_cost: Decimal) -> Decimal:
    low_gap = model.anchor_cost_low - remaining_cost
    high_gap = remaining_cost - model.anchor_cost_high
    return max(Decimal('0'), low_gap, high_gap)


def _closest_target(
    model: TickerLpModel, remaining_min: Decimal, remaining_max: Decimal, anchor: Decimal
) -> Decimal:
    return _clamp(anchor, remaining_min, remaining_max)


def _solve_closest(
    highspy: Any,
    model: TickerLpModel,
    target: Decimal,
    time_limit: float,
):
    highs, variables, _options = _fresh_model(highspy, model, time_limit)
    remaining = _remaining_expression(highspy, highs, variables, model)
    deviation = highs.addVariable(lb=0.0, name='anchor_deviation')
    highs.addConstr(remaining - float(target) <= deviation)
    highs.addConstr(float(target) - remaining <= deviation)
    status, solution = _solve_capture(highs, deviation, len(model.allocation_pairs))
    return status, solution


def _representative(
    label: str,
    model: TickerLpModel,
    status: str,
    solution: List[Decimal],
    optimal_name: str,
) -> RepresentativeSolution:
    remaining = _remaining_cost(model, solution) if status == optimal_name else Decimal('0')
    allocations = _positive_allocations(model, solution) if status == optimal_name else ()
    return RepresentativeSolution(label=label, remaining_cost=remaining, allocations=allocations)


def _material_pair_indices(model: TickerLpModel, representative: List[Decimal]) -> List[int]:
    sell_qty = {sell.index: sell.terminal_quantity for sell in model.sells}
    material = [
        index
        for index, pair in enumerate(model.allocation_pairs)
        if pair.upper_bound >= MATERIAL_PAIR_FRACTION * sell_qty[pair.sell_index]
    ]
    return sorted(material, key=lambda index: (-representative[index], index))


def _pair_allocation_bounds(
    highspy: Any,
    model: TickerLpModel,
    representative: List[Decimal],
    closest_remaining: Decimal,
    cost_tolerance: Decimal,
    max_bound_solves: int,
    time_limit: float,
) -> Tuple[Tuple[AllocationBound, ...], int, int, int, Tuple[Issue, ...]]:
    ordered = _material_pair_indices(model, representative)
    examined = ordered[:max_bound_solves]
    truncated = len(ordered) - len(examined)
    bounds: List[AllocationBound] = []
    issues: List[Issue] = []
    optimal_name = highspy.HighsModelStatus.kOptimal.name
    solve_count = 0
    for pair_index in examined:
        pair = model.allocation_pairs[pair_index]
        extrema: List[Decimal] = []
        for negate in (False, True):
            highs, variables, _options = _fresh_model(highspy, model, time_limit)
            remaining = _remaining_expression(highspy, highs, variables, model)
            highs.addConstr(remaining <= float(closest_remaining + cost_tolerance))
            highs.addConstr(remaining >= float(closest_remaining - cost_tolerance))
            objective = variables[pair_index] * (-1.0 if negate else 1.0)
            status, solution = _solve_capture(highs, objective, len(model.allocation_pairs))
            solve_count += 1
            if status != optimal_name:
                issues.append(
                    Issue(
                        SOLVER_STATUS,
                        model.ticker,
                        f'bound solve not optimal for pair {pair.sell_index}/{pair.lot_index}: {status}',
                    )
                )
                extrema = []
                break
            extrema.append(solution[pair_index])
        if len(extrema) == 2:
            bounds.append(
                AllocationBound(
                    sell_index=pair.sell_index,
                    lot_index=pair.lot_index,
                    representative=representative[pair_index],
                    minimum=min(extrema),
                    maximum=max(extrema),
                )
            )
    return tuple(bounds), len(examined), truncated, solve_count, tuple(issues)


def _fixed_consumed_by_lot(model: TickerLpModel) -> Dict[int, Decimal]:
    consumed = {lot.index: Decimal('0') for lot in model.lots}
    for sell in model.sells:
        for allocation in sell.fixed_allocations:
            consumed[allocation.lot_index] += allocation.quantity
    return consumed


def _lot_remaining_bounds(
    model: TickerLpModel,
    bounds: Tuple[AllocationBound, ...],
    representative: List[Decimal],
) -> Tuple[LotRemainingBound, ...]:
    pair_min = {(b.sell_index, b.lot_index): b.minimum for b in bounds}
    pair_max = {(b.sell_index, b.lot_index): b.maximum for b in bounds}
    fixed = _fixed_consumed_by_lot(model)
    result: List[LotRemainingBound] = []
    for lot in model.lots:
        consumed_min = fixed[lot.index]
        consumed_max = fixed[lot.index]
        for index, pair in enumerate(model.allocation_pairs):
            if pair.lot_index != lot.index:
                continue
            key = (pair.sell_index, pair.lot_index)
            if key in pair_min:
                consumed_min += pair_min[key]
                consumed_max += pair_max[key]
            else:
                # Unexamined (truncated) pairs stay at their representative
                # allocation, so their contribution adds to both extrema.
                consumed_min += representative[index]
                consumed_max += representative[index]
        result.append(
            LotRemainingBound(
                lot_index=lot.index,
                minimum=lot.terminal_quantity - consumed_max,
                maximum=lot.terminal_quantity - consumed_min,
            )
        )
    return tuple(result)


def _insignificant_width(model: TickerLpModel, cost_tolerance: Decimal) -> Optional[Decimal]:
    """Share width below which cost-free movement is impossible.

    With the achieved cost frozen to +-cost_tolerance, a pair can only move by
    ``cost_tolerance / min_unit_cost_gap`` shares before another lot's cost
    binds. Identical unit costs leave the split fully free (no stability).
    """
    costs = sorted({lot.unit_cost for lot in model.lots})
    gaps = [high - low for low, high in zip(costs, costs[1:], strict=False) if high > low]
    if not gaps:
        return None
    return cost_tolerance / min(gaps) + ACTIVE_SHARE_TOLERANCE


def _unchanged_fraction(
    model: TickerLpModel,
    bounds: Tuple[AllocationBound, ...],
    cost_tolerance: Decimal,
) -> Optional[Decimal]:
    width_tolerance = _insignificant_width(model, cost_tolerance)
    representative = {(b.sell_index, b.lot_index): b for b in bounds}
    stable = Decimal('0')
    total = Decimal('0')
    for pair in model.allocation_pairs:
        bound = representative.get((pair.sell_index, pair.lot_index))
        if bound is None or bound.representative <= ACTIVE_SHARE_TOLERANCE:
            continue
        total += bound.representative
        if width_tolerance is not None and bound.maximum - bound.minimum <= width_tolerance:
            stable += bound.representative
    if total <= ACTIVE_SHARE_TOLERANCE:
        return None
    return stable / total


def _skipped(
    model: TickerLpModel,
    max_bound_solves: int,
    cost_tolerance: Decimal,
    issues: Tuple[Issue, ...],
) -> TickerDiagnostics:
    return TickerDiagnostics(
        ticker=model.ticker,
        model_version=MODEL_VERSION,
        options={},
        cost_tolerance=cost_tolerance,
        max_bound_solves=max_bound_solves,
        pairs_examined=0,
        pairs_truncated=0,
        bound_solve_count=0,
        issues=issues,
    )


def _envelope_representatives(
    highspy: object,
    model: TickerLpModel,
    time_limit: float,
    count: int,
    optimal_name: str,
) -> Tuple[List[RepresentativeSolution], List[Issue]]:
    representatives: List[RepresentativeSolution] = []
    issues: List[Issue] = []
    for label, negated in (
        (OBJECTIVE_LABELS[0], True),
        (OBJECTIVE_LABELS[1], False),
    ):
        highs, variables, _options = _fresh_model(highspy, model, time_limit)
        terms = _removed_cost_terms(variables, model)
        signed = [(v, -c if negated else c) for v, c in terms]
        status, solution = _solve_capture(highs, _linear_expression(highspy, signed), count)
        if status != optimal_name:
            issues.append(Issue(SOLVER_STATUS, model.ticker, f'{label} re-solve not optimal'))
            continue
        representatives.append(_representative(label, model, status, solution, optimal_name))
    return representatives, issues


def _anchor_edge_sensitivity(
    highspy: object,
    model: TickerLpModel,
    envelope_min: Decimal,
    envelope_max: Decimal,
    time_limit: float,
    optimal_name: str,
) -> Tuple[List[SensitivityPoint], List[RepresentativeSolution], List[Issue]]:
    sensitivity: List[SensitivityPoint] = []
    representatives: List[RepresentativeSolution] = []
    issues: List[Issue] = []
    for label, anchor_edge in (
        ('ANCHOR_LOW', model.anchor_cost_low),
        ('ANCHOR_HIGH', model.anchor_cost_high),
    ):
        target = _closest_target(model, envelope_min, envelope_max, anchor_edge)
        edge_status, edge_solution = _solve_closest(highspy, model, target, time_limit)
        achieved = _remaining_cost(model, edge_solution)
        if edge_status != optimal_name:
            issues.append(Issue(SOLVER_STATUS, model.ticker, f'{label} re-solve not optimal'))
            continue
        sensitivity.append(
            SensitivityPoint(
                label=label,
                target=target,
                achieved=achieved,
                residual=_anchor_residual(model, achieved),
            )
        )
        representatives.append(
            _representative(label, model, edge_status, edge_solution, optimal_name)
        )
    return sensitivity, representatives, issues


def diagnose_ticker_model(
    model: TickerLpModel,
    report: TickerSolverReport,
    max_bound_solves: int = DEFAULT_MAX_BOUND_SOLVES,
    cost_tolerance: Decimal = ANCHOR_ZERO_TOLERANCE,
    time_limit: float = DEFAULT_TIME_LIMIT_SECONDS,
) -> TickerDiagnostics:
    """Derive bounded diagnostics from an accepted WO-P6b solve."""
    if report.closest_remaining_cost is None or not model.allocation_pairs:
        return _skipped(
            model,
            max_bound_solves,
            cost_tolerance,
            (
                Issue(
                    DIAGNOSTICS_SKIPPED,
                    model.ticker,
                    'diagnostics require an accepted closest-fit solve',
                ),
            ),
        )
    envelope_min = report.remaining_cost_min
    envelope_max = report.remaining_cost_max
    if envelope_min is None or envelope_max is None:
        return _skipped(
            model,
            max_bound_solves,
            cost_tolerance,
            (Issue(DIAGNOSTICS_SKIPPED, model.ticker, 'diagnostics require a feasible envelope'),),
        )
    try:
        highspy = _load_highs()
    except SolverBackendError as exc:
        return _skipped(
            model, max_bound_solves, cost_tolerance, (Issue(SOLVER_STATUS, model.ticker, str(exc)),)
        )

    optimal_name = highspy.HighsModelStatus.kOptimal.name
    count = len(model.allocation_pairs)
    issues: List[Issue] = []

    representatives, envelope_issues = _envelope_representatives(
        highspy, model, time_limit, count, optimal_name
    )
    issues.extend(envelope_issues)

    # Closest-fit representative doubles as the reference allocation for
    # materiality ranking, bounds, and the unchanged fraction.
    closest_target = _closest_target(
        model, envelope_min, envelope_max, (model.anchor_cost_low + model.anchor_cost_high) / 2
    )
    status, closest_solution = _solve_closest(highspy, model, closest_target, time_limit)
    closest_remaining = _remaining_cost(model, closest_solution)
    if status != optimal_name:
        issues.append(Issue(SOLVER_STATUS, model.ticker, f'closest re-solve not optimal: {status}'))
        closest_solution = [Decimal('0')] * count
    representatives.append(
        _representative(OBJECTIVE_LABELS[2], model, status, closest_solution, optimal_name)
    )

    sensitivity, edge_representatives, edge_issues = _anchor_edge_sensitivity(
        highspy, model, envelope_min, envelope_max, time_limit, optimal_name
    )
    representatives.extend(edge_representatives)
    issues.extend(edge_issues)

    bounds, examined, truncated, bound_solve_count, bound_issues = _pair_allocation_bounds(
        highspy,
        model,
        closest_solution,
        closest_remaining,
        cost_tolerance,
        max_bound_solves,
        time_limit,
    )
    issues.extend(bound_issues)

    return TickerDiagnostics(
        ticker=model.ticker,
        model_version=MODEL_VERSION,
        options=report.options,
        cost_tolerance=cost_tolerance,
        max_bound_solves=max_bound_solves,
        pairs_examined=examined,
        pairs_truncated=truncated,
        bound_solve_count=bound_solve_count,
        representatives=tuple(representatives),
        allocation_bounds=bounds,
        lot_remaining_bounds=_lot_remaining_bounds(model, bounds, closest_solution),
        unchanged_fraction=_unchanged_fraction(model, bounds, cost_tolerance),
        sensitivity=tuple(sensitivity),
        issues=tuple(issues),
    )


def diagnostics_to_dict(diagnostics: Dict[str, TickerDiagnostics]) -> Dict[str, object]:
    return {
        'model_version': str(MODEL_VERSION),
        'tickers': {ticker: item.to_dict() for ticker, item in sorted(diagnostics.items())},
    }
