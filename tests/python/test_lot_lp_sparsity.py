"""Tests for the WO-P6d MILP sparsity evaluation."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import pytest

from scripts.portfolio import lot_lp_diagnostics as diagnostics
from scripts.portfolio import lot_lp_model as lp_model
from scripts.portfolio import lot_lp_solver as lp_solver
from scripts.portfolio import lot_lp_sparsity as sparsity
from scripts.portfolio import reconcile_holdings as reconcile


def _transaction(
    row: int,
    trade_date: str,
    order_type: str,
    quantity: str,
    price: str,
    lot_id: Optional[str] = None,
    lot_allocations: Optional[str] = None,
) -> reconcile.Transaction:
    return reconcile.Transaction(
        row_number=row,
        trade_date=date.fromisoformat(trade_date),
        order_type=order_type,
        security='XYZ',
        quantity=Decimal(quantity),
        executed_price=Decimal(price),
        lot_id=lot_id,
        lot_allocations=lot_allocations,
    )


def _holdings(shares: str, average: str) -> Dict[str, Decimal]:
    return {'shares': Decimal(shares), 'average_price': Decimal(average)}


def _accept(transactions: List[reconcile.Transaction], holdings: Dict[str, Decimal]):
    model = lp_model.build_ticker_model(transactions, {}, 'XYZ', holdings)
    report = lp_solver.solve_ticker_model(model)
    diag = diagnostics.diagnose_ticker_model(model, report)
    closest = next(r for r in diag.representatives if r.label == lp_solver.OBJECTIVE_LABELS[2])
    return model, report, closest


def _three_lot_two_sell() -> List[reconcile.Transaction]:
    # Equal-cost lots: any split satisfies the anchor, so the LP vertex can
    # spread a sell across lots while the MILP should consolidate it.
    return [
        _transaction(1, '2026-01-01', 'BUY', '100', '10', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '100', '10', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'BUY', '100', '10', lot_id='lot_c'),
        _transaction(4, '2026-01-04', 'SELL', '50', '30'),
        _transaction(5, '2026-01-05', 'SELL', '50', '30'),
    ]


def test_milp_consolidates_equal_cost_allocations() -> None:
    model, report, closest = _accept(_three_lot_two_sell(), _holdings('100', '10'))

    sparse = sparsity.sparse_representative(
        model,
        closest.allocations,
        report.closest_remaining_cost or Decimal('0'),
        Decimal('0.01'),
    )

    assert sparse.status == 'OPTIMAL_SPARSE'
    assert sparse.pair_count <= sparse.lp_pair_count
    assert sparse.pair_count <= 2
    assert sparse.cost_deviation <= Decimal('0.01')
    assert sparse.issues == ()
    assert len(sparse.allocations) == sparse.pair_count
    assert sparse.mip_gap is not None
    assert sparse.mip_gap <= Decimal('0.001')


def test_cost_freeze_is_lexicographic() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '100', '10', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '100', '20', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'SELL', '50', '30'),
    ]
    model, report, closest = _accept(transactions, _holdings('150', '16.666667'))
    target = report.closest_remaining_cost or Decimal('0')

    sparse = sparsity.sparse_representative(model, closest.allocations, target, Decimal('0.01'))

    assert sparse.status == 'OPTIMAL_SPARSE'
    assert abs(sparse.remaining_cost - target) <= Decimal('0.01')
    assert sparse.pair_count == 1


def test_unreachable_target_falls_back_to_lp_representative() -> None:
    model, report, closest = _accept(_three_lot_two_sell(), _holdings('100', '10'))
    target = (report.remaining_cost_max or Decimal('0')) + Decimal('1000')

    sparse = sparsity.sparse_representative(model, closest.allocations, target, Decimal('0.01'))

    assert sparse.status == 'FALLBACK_LP'
    assert sparse.allocations == closest.allocations
    assert len(sparse.issues) == 1


def test_no_pairs_falls_back() -> None:
    model = lp_model.build_ticker_model(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'SELL', '5', '20', lot_allocations='lot_a:5'),
        ],
        {},
        'XYZ',
        _holdings('5', '10'),
    )
    assert model.allocation_pairs == ()
    empty: Tuple[diagnostics.PairAllocation, ...] = ()

    sparse = sparsity.sparse_representative(model, empty, Decimal('100'), Decimal('0.01'))

    assert sparse.status == 'FALLBACK_LP'
    assert sparse.pair_count == 0
    assert 'no allocation pairs' in sparse.issues[0].message


def test_missing_backend_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise() -> object:
        raise lp_solver.SolverBackendError('highspy is required for LP lot inference')

    monkeypatch.setattr(sparsity, '_load_highs', _raise)
    model, report, closest = _accept(_three_lot_two_sell(), _holdings('100', '10'))

    sparse = sparsity.sparse_representative(
        model,
        closest.allocations,
        report.closest_remaining_cost or Decimal('0'),
        Decimal('0.01'),
    )

    assert sparse.status == 'FALLBACK_LP'
    assert sparse.allocations == closest.allocations
    assert 'highspy' in sparse.issues[0].message


def test_reports_are_deterministic_and_serializable() -> None:
    model, report, closest = _accept(_three_lot_two_sell(), _holdings('100', '10'))
    target = report.closest_remaining_cost or Decimal('0')
    first = sparsity.sparse_representative(model, closest.allocations, target, Decimal('0.01'))
    second = sparsity.sparse_representative(model, closest.allocations, target, Decimal('0.01'))

    # Solve time is inherently run-dependent; the determinism contract covers
    # statuses, costs, and allocations.
    first_dict = first.to_dict()
    second_dict = second.to_dict()
    first_dict.pop('solve_time_seconds')
    second_dict.pop('solve_time_seconds')
    assert first_dict == second_dict
    payload = sparsity.sparsity_reports_to_dict({'XYZ': first})
    other = sparsity.sparsity_reports_to_dict({'XYZ': second})
    assert isinstance(payload['tickers'], dict)
    assert isinstance(other['tickers'], dict)
    payload['tickers']['XYZ'].pop('solve_time_seconds')  # type: ignore[union-attr]
    other['tickers']['XYZ'].pop('solve_time_seconds')  # type: ignore[union-attr]
    assert json.dumps(payload, sort_keys=True) == json.dumps(other, sort_keys=True)
    tickers = payload['tickers']
    assert isinstance(tickers, dict)
    xyz = tickers['XYZ']
    assert isinstance(xyz, dict)
    assert xyz['status'] == 'OPTIMAL_SPARSE'
