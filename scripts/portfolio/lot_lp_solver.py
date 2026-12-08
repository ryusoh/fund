#!/usr/bin/env python3.11
"""Read-only HiGHS LP solver for per-sale lot inference (WO-P6b).

Solves the solver-independent model from ``lot_lp_model`` for the remaining
cost-basis envelope and the allocation closest to the brokerage anchor
interval. The ledger is never written: solver output is validated in Decimal
and reported as diagnostics only.
"""

from __future__ import annotations

import importlib.metadata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from scripts.portfolio.lot_lp_model import MODEL_VERSION, TickerLpModel
from scripts.portfolio.reconcile_holdings import (
    ACTIVE_SHARE_TOLERANCE,
    Issue,
    format_decimal,
)

BACKEND_NAME = 'highspy'
HIGHSPY_VERSION_PIN = '1.16.1'
DEFAULT_TIME_LIMIT_SECONDS = 5.0
# Basis figures above one cent differ only by solver float noise.
ANCHOR_ZERO_TOLERANCE = Decimal('0.01')
SOLVER_STATUS = 'solver_status'
OBJECTIVE_LABELS = ('MIN_REMAINING_COST', 'MAX_REMAINING_COST', 'MIN_ANCHOR_DISTANCE')


class SolverBackendError(RuntimeError):
    """Raised when the HiGHS backend is unavailable."""


@dataclass(frozen=True)
class SolveAttempt:
    objective: str
    model_status: str
    objective_value: Optional[Decimal]
    primal_infeasibility: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'objective': self.objective,
            'model_status': self.model_status,
            'objective_value': (
                format_decimal(self.objective_value) if self.objective_value is not None else ''
            ),
            'primal_infeasibility': format_decimal(self.primal_infeasibility),
        }


@dataclass(frozen=True)
class TickerSolverReport:
    ticker: str
    backend: str
    backend_version: str
    model_version: int
    options: Dict[str, str]
    status: str
    attempts: Tuple[SolveAttempt, ...] = field(default_factory=tuple)
    remaining_cost_min: Optional[Decimal] = None
    remaining_cost_max: Optional[Decimal] = None
    closest_remaining_cost: Optional[Decimal] = None
    anchor_residual: Optional[Decimal] = None
    max_disposal_violation: Optional[Decimal] = None
    max_inventory_violation: Optional[Decimal] = None
    max_bound_violation: Optional[Decimal] = None
    shares_match: bool = False
    issues: Tuple[Issue, ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, object]:
        return {
            'model_version': str(self.model_version),
            'ticker': self.ticker,
            'backend': self.backend,
            'backend_version': self.backend_version,
            'options': dict(sorted(self.options.items())),
            'status': self.status,
            'attempts': [attempt.to_dict() for attempt in self.attempts],
            'remaining_cost_min': (
                format_decimal(self.remaining_cost_min)
                if self.remaining_cost_min is not None
                else ''
            ),
            'remaining_cost_max': (
                format_decimal(self.remaining_cost_max)
                if self.remaining_cost_max is not None
                else ''
            ),
            'closest_remaining_cost': (
                format_decimal(self.closest_remaining_cost)
                if self.closest_remaining_cost is not None
                else ''
            ),
            'anchor_residual': (
                format_decimal(self.anchor_residual) if self.anchor_residual is not None else ''
            ),
            'max_disposal_violation': (
                format_decimal(self.max_disposal_violation)
                if self.max_disposal_violation is not None
                else ''
            ),
            'max_inventory_violation': (
                format_decimal(self.max_inventory_violation)
                if self.max_inventory_violation is not None
                else ''
            ),
            'max_bound_violation': (
                format_decimal(self.max_bound_violation)
                if self.max_bound_violation is not None
                else ''
            ),
            'shares_match': self.shares_match,
            'issues': [issue.to_dict() for issue in self.issues],
        }


def _load_highs() -> Any:
    try:
        import highspy  # pylint: disable=import-outside-toplevel
    except ImportError as exc:
        raise SolverBackendError(
            'highspy is required for LP lot inference: '
            f'install pinned backend with `venv/bin/pip install highspy=={HIGHSPY_VERSION_PIN}`'
        ) from exc
    return highspy


def _aggregate_fallback(model: TickerLpModel, issues: Tuple[Issue, ...]) -> TickerSolverReport:
    return TickerSolverReport(
        ticker=model.ticker,
        backend='',
        backend_version='',
        model_version=MODEL_VERSION,
        options={},
        status='AGGREGATE_ESTIMATE',
        shares_match=model.shares_match,
        issues=tuple(model.issues) + issues,
    )


def _apply_deterministic_options(highs: Any, time_limit: float) -> Dict[str, str]:
    options = {
        'random_seed': '0',
        'threads': '1',
        'parallel': 'off',
        'output_flag': 'False',
        'log_to_console': 'False',
        'time_limit': format(Decimal(str(time_limit)), 'f'),
    }
    for name, raw_value in options.items():
        value: object = raw_value
        if name in ('random_seed', 'threads'):
            value = int(raw_value)
        elif name == 'time_limit':
            value = float(raw_value)
        elif name == 'output_flag':
            value = raw_value == 'True'
        highs.setOptionValue(name, value)
    return options


def _pair_indices_by_sell(model: TickerLpModel) -> Dict[int, List[int]]:
    by_sell: Dict[int, List[int]] = {}
    for pair_index, pair in enumerate(model.allocation_pairs):
        by_sell.setdefault(pair.sell_index, []).append(pair_index)
    return by_sell


def _linear_expression(highs: Any, terms: Sequence[Tuple[Any, Decimal]]):
    expression = None
    for variable, coefficient in terms:
        term = variable * float(coefficient)
        expression = term if expression is None else expression + term
    if expression is None:
        raise SolverBackendError('cannot build empty LP expression')
    return expression


def _build_highs_model(highs: Any, model: TickerLpModel) -> Tuple[List[Any], Dict[int, List[int]]]:
    variables = [
        highs.addVariable(lb=0.0, ub=float(pair.upper_bound), name=f'x_{index}')
        for index, pair in enumerate(model.allocation_pairs)
    ]
    by_sell = _pair_indices_by_sell(model)
    for sell in model.sells:
        if not sell.is_variable:
            continue
        terms = [(variables[index], Decimal('1')) for index in by_sell[sell.index]]
        highs.addConstr(_linear_expression(highs, terms) == float(sell.terminal_quantity))
    for constraint in model.inventory_constraints:
        coefficient_terms = [
            (variables[index], Decimal('1'))
            for index, pair in enumerate(model.allocation_pairs)
            if pair.lot_index == constraint.lot_index
            and pair.sell_index in constraint.variable_sell_indices
        ]
        expression = _linear_expression(highs, coefficient_terms)
        highs.addConstr(expression <= float(constraint.upper_bound - constraint.fixed_consumed))
    return variables, by_sell


def _removed_cost_terms(variables: List[Any], model: TickerLpModel) -> List[Tuple[Any, Decimal]]:
    return [
        (variables[pair_index], model.cost_variables[pair_index].unit_cost)
        for pair_index in range(len(model.allocation_pairs))
    ]


def _solve_objective(highs: Any, objective: Any) -> Tuple[str, Optional[Decimal], Decimal]:
    highs.minimize(objective)
    status = highs.getModelStatus()
    info = highs.getInfo()
    objective_value = Decimal(str(info.objective_function_value))
    infeasibility = Decimal(str(info.max_primal_infeasibility))
    return status.name, objective_value, infeasibility


def _solve_anchor_distance(
    highs: Any,
    variables: List[Any],
    model: TickerLpModel,
    target: Decimal,
) -> Tuple[str, Optional[Decimal], Decimal]:
    deviation = highs.addVariable(lb=0.0, name='anchor_deviation')
    removed_expression = _linear_expression(highs, _removed_cost_terms(variables, model))
    remaining = float(model.total_basis - model.fixed_removed_basis) - removed_expression
    highs.addConstr(remaining - float(target) <= deviation)
    highs.addConstr(float(target) - remaining <= deviation)
    return _solve_objective(highs, deviation)


def _decimal_solution(highs: Any, count: int) -> List[Decimal]:
    values = highs.getSolution().col_value[:count]
    return [Decimal(str(float(value))) for value in values]


def _validation_violations(
    model: TickerLpModel,
    solution: List[Decimal],
) -> Tuple[Decimal, Decimal, Decimal]:
    by_sell = _pair_indices_by_sell(model)
    disposal_violation = Decimal('0')
    for sell in model.sells:
        if not sell.is_variable:
            continue
        allocated = sum((solution[index] for index in by_sell[sell.index]), Decimal('0'))
        disposal_violation = max(disposal_violation, abs(allocated - sell.terminal_quantity))
    inventory_violation = Decimal('0')
    for constraint in model.inventory_constraints:
        consumed = constraint.fixed_consumed + sum(
            (
                solution[index]
                for index, pair in enumerate(model.allocation_pairs)
                if pair.lot_index == constraint.lot_index
                and pair.sell_index in constraint.variable_sell_indices
            ),
            Decimal('0'),
        )
        inventory_violation = max(inventory_violation, consumed - constraint.upper_bound)
    bound_violation = Decimal('0')
    for index, value in enumerate(solution):
        bound_violation = max(
            bound_violation,
            value - model.allocation_pairs[index].upper_bound,
            -value,
        )
    return disposal_violation, inventory_violation, bound_violation


def _anchor_residual(model: TickerLpModel, remaining_cost: Decimal) -> Decimal:
    low_gap = model.anchor_cost_low - remaining_cost
    high_gap = remaining_cost - model.anchor_cost_high
    return max(Decimal('0'), low_gap, high_gap)


def _clamp(value: Decimal, lower: Decimal, upper: Decimal) -> Decimal:
    return max(lower, min(upper, value))


def solve_ticker_model(
    model: TickerLpModel,
    time_limit: float = DEFAULT_TIME_LIMIT_SECONDS,
) -> TickerSolverReport:
    """Solve one ticker model read-only; never mutates ledger state."""
    if model.issues or not model.allocation_pairs:
        return _aggregate_fallback(model, ())
    try:
        highspy = _load_highs()
        highs = highspy.Highs()
    except SolverBackendError as exc:
        return _aggregate_fallback(model, (Issue(SOLVER_STATUS, model.ticker, str(exc)),))

    options = _apply_deterministic_options(highs, time_limit)
    backend_version = importlib.metadata.version(BACKEND_NAME)
    variables, _by_sell = _build_highs_model(highs, model)
    removed_terms = _removed_cost_terms(variables, model)

    min_status, min_objective, min_infeasibility = _solve_objective(
        highs, _linear_expression(highspy, [(v, -c) for v, c in removed_terms])
    )
    max_status, max_objective, max_infeasibility = _solve_objective(
        highs, _linear_expression(highspy, removed_terms)
    )
    attempts = [
        SolveAttempt(OBJECTIVE_LABELS[0], min_status, min_objective, min_infeasibility),
        SolveAttempt(OBJECTIVE_LABELS[1], max_status, max_objective, max_infeasibility),
    ]
    optimal_name = highspy.HighsModelStatus.kOptimal.name
    if (
        min_status != optimal_name
        or max_status != optimal_name
        or min_objective is None
        or max_objective is None
    ):
        issues = (
            Issue(
                SOLVER_STATUS,
                model.ticker,
                f'LP envelope solve not optimal: min={min_status} max={max_status}',
            ),
        )
        return TickerSolverReport(
            ticker=model.ticker,
            backend=BACKEND_NAME,
            backend_version=backend_version,
            model_version=MODEL_VERSION,
            options=options,
            status='AGGREGATE_ESTIMATE',
            attempts=tuple(attempts),
            shares_match=model.shares_match,
            issues=issues,
        )

    # Solve 1 minimized -(removed cost), so its objective is -removed_max;
    # solve 2 minimized removed cost, so its objective is removed_min.
    remaining_min = model.total_basis - model.fixed_removed_basis + min_objective
    remaining_max = model.total_basis - model.fixed_removed_basis - max_objective
    return _closest_fit_report(
        highs,
        highspy,
        model,
        variables,
        options,
        backend_version,
        attempts,
        remaining_min,
        remaining_max,
    )


def _closest_fit_report(
    highs: Any,
    highspy: Any,
    model: TickerLpModel,
    variables: List[Any],
    options: Dict[str, str],
    backend_version: str,
    attempts: List[SolveAttempt],
    remaining_min: Decimal,
    remaining_max: Decimal,
) -> TickerSolverReport:
    anchor_mid = (model.anchor_cost_low + model.anchor_cost_high) / Decimal('2')
    target = _clamp(anchor_mid, remaining_min, remaining_max)
    closest_status, closest_objective, closest_infeasibility = _solve_anchor_distance(
        highs, variables, model, target
    )
    attempts.append(
        SolveAttempt(OBJECTIVE_LABELS[2], closest_status, closest_objective, closest_infeasibility)
    )
    solution = _decimal_solution(highs, len(model.allocation_pairs))
    disposal_violation, inventory_violation, bound_violation = _validation_violations(
        model, solution
    )
    removed_cost = sum(
        (model.cost_variables[index].unit_cost * value for index, value in enumerate(solution)),
        Decimal('0'),
    )
    closest_remaining = model.total_basis - model.fixed_removed_basis - removed_cost
    residual = _anchor_residual(model, closest_remaining)
    feasible = (
        closest_status == highspy.HighsModelStatus.kOptimal.name
        and disposal_violation <= ACTIVE_SHARE_TOLERANCE
        and inventory_violation <= ACTIVE_SHARE_TOLERANCE
        and bound_violation <= ACTIVE_SHARE_TOLERANCE
    )
    status = (
        'INFERRED'
        if feasible and model.shares_match and residual <= ANCHOR_ZERO_TOLERANCE
        else 'AGGREGATE_ESTIMATE'
    )
    issues: Tuple[Issue, ...] = ()
    if not feasible:
        issues = (
            Issue(
                SOLVER_STATUS,
                model.ticker,
                'LP solution failed Decimal revalidation: '
                f'disposal={format_decimal(disposal_violation)} '
                f'inventory={format_decimal(inventory_violation)} '
                f'bound={format_decimal(bound_violation)}',
            ),
        )
    return TickerSolverReport(
        ticker=model.ticker,
        backend=BACKEND_NAME,
        backend_version=backend_version,
        model_version=MODEL_VERSION,
        options=options,
        status=status,
        attempts=tuple(attempts),
        remaining_cost_min=remaining_min,
        remaining_cost_max=remaining_max,
        closest_remaining_cost=closest_remaining,
        anchor_residual=residual,
        max_disposal_violation=disposal_violation,
        max_inventory_violation=inventory_violation,
        max_bound_violation=bound_violation,
        shares_match=model.shares_match,
        issues=issues,
    )


def solver_reports_to_dict(reports: Dict[str, TickerSolverReport]) -> Dict[str, object]:
    return {
        'model_version': str(MODEL_VERSION),
        'tickers': {ticker: report.to_dict() for ticker, report in sorted(reports.items())},
    }
