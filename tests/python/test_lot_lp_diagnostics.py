"""Tests for WO-P6c read-only lot-inference diagnostics."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

from scripts.portfolio import lot_lp_diagnostics as diagnostics
from scripts.portfolio import lot_lp_model as lp_model
from scripts.portfolio import lot_lp_solver as lp_solver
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


def _two_lot_history() -> List[reconcile.Transaction]:
    return [
        _transaction(1, '2026-01-01', 'BUY', '100', '10', lot_id='lot_a'),
        _transaction(2, '2026-02-01', 'BUY', '100', '20', lot_id='lot_b'),
        _transaction(3, '2026-03-01', 'SELL', '50', '30'),
    ]


def _solve(transactions: List[reconcile.Transaction], holdings: Dict[str, Decimal]):
    model = lp_model.build_ticker_model(transactions, {}, 'XYZ', holdings)
    return model, lp_solver.solve_ticker_model(model)


def test_underdetermined_allocations_report_non_trivial_bounds() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '100', '10', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '100', '10', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'SELL', '50', '30'),
    ]
    model, report = _solve(transactions, _holdings('150', '10'))

    diag = diagnostics.diagnose_ticker_model(model, report)

    assert diag.issues == ()
    assert diag.pairs_examined == 2
    assert diag.pairs_truncated == 0
    by_pair = {(b.sell_index, b.lot_index): b for b in diag.allocation_bounds}
    for bound in by_pair.values():
        # Equal-cost lots leave the split entirely free under a frozen cost.
        assert bound.minimum <= reconcile.ACTIVE_SHARE_TOLERANCE
        assert abs(bound.maximum - Decimal('50')) < Decimal('0.001')
    assert diag.unchanged_fraction is not None
    assert diag.unchanged_fraction < Decimal('0.01')
    labels = [item.label for item in diag.representatives]
    assert labels == [
        lp_solver.OBJECTIVE_LABELS[0],
        lp_solver.OBJECTIVE_LABELS[1],
        lp_solver.OBJECTIVE_LABELS[2],
        'ANCHOR_LOW',
        'ANCHOR_HIGH',
    ]
    assert len(diag.sensitivity) == 2
    for point in diag.sensitivity:
        assert abs(point.achieved - Decimal('1500')) < Decimal('0.001')
        assert point.residual < Decimal('0.001')
    lot_bounds = {item.lot_index: item for item in diag.lot_remaining_bounds}
    for item in lot_bounds.values():
        # Each 100-share lot keeps 50-100 terminal shares: the sell's 50
        # shares can come entirely from either lot.
        assert abs(item.minimum - Decimal('50')) < Decimal('0.001')
        assert abs(item.maximum - Decimal('100')) < Decimal('0.001')


def test_unique_solution_reports_degenerate_bounds() -> None:
    model, report = _solve(_two_lot_history(), _holdings('150', '16.666667'))

    diag = diagnostics.diagnose_ticker_model(model, report)

    by_pair = {(b.sell_index, b.lot_index): b for b in diag.allocation_bounds}
    # Keeping remaining cost high (2500 of 3000) sells the cheap lot first,
    # so the closest fit allocates the entire sell to lot 0.
    cheap = by_pair[(0, 0)]
    costly = by_pair[(0, 1)]
    assert abs(cheap.representative - Decimal('50')) < Decimal('0.001')
    assert cheap.maximum - cheap.minimum < Decimal('0.01')
    assert costly.representative < Decimal('0.001')
    assert costly.maximum - costly.minimum < Decimal('0.01')
    assert diag.unchanged_fraction is not None
    assert diag.unchanged_fraction > Decimal('0.99')


def test_max_bound_solves_truncates_deterministically() -> None:
    model, report = _solve(_two_lot_history(), _holdings('150', '16.666667'))

    first = diagnostics.diagnose_ticker_model(model, report, max_bound_solves=1)
    second = diagnostics.diagnose_ticker_model(model, report, max_bound_solves=1)

    assert first.pairs_examined == 1
    assert first.pairs_truncated == 1
    assert first.bound_solve_count == 2
    assert first.to_dict() == second.to_dict()
    # Truncated pairs still contribute their representative to lot bounds.
    for item in first.lot_remaining_bounds:
        assert item.minimum <= item.maximum


def test_diagnostics_skipped_without_accepted_solve() -> None:
    # A model quarantined at build time has no feasible solve to diagnose.
    models = lp_model.build_lot_models(
        [_transaction(1, '2026-01-01', 'SELL', '1', '10')],
        {},
        {'XYZ': _holdings('1', '10')},
    )
    model = models['XYZ']
    report = lp_solver.solve_ticker_model(model)

    assert report.closest_remaining_cost is None
    diag = diagnostics.diagnose_ticker_model(model, report)

    assert diag.representatives == ()
    assert diag.allocation_bounds == ()
    assert len(diag.issues) == 1
    assert diag.issues[0].code == diagnostics.DIAGNOSTICS_SKIPPED


def test_diagnostics_run_when_anchor_outside_envelope() -> None:
    # The closest fit still exists when the anchor is unreachable; bounds
    # describe the near-optimal set around that best achievable cost.
    model, report = _solve(_two_lot_history(), _holdings('150', '20'))

    assert report.status == 'AGGREGATE_ESTIMATE'
    diag = diagnostics.diagnose_ticker_model(model, report)

    assert diag.issues == ()
    assert diag.pairs_examined == 2
    assert len(diag.sensitivity) == 2
    assert diag.sensitivity[0].residual > Decimal('0')


def test_diagnostics_skipped_for_fixed_allocation_only_model() -> None:
    model = lp_model.build_ticker_model(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'SELL', '5', '20', lot_allocations='lot_a:5'),
        ],
        {},
        'XYZ',
        _holdings('5', '10'),
    )
    report = lp_solver.solve_ticker_model(model)

    diag = diagnostics.diagnose_ticker_model(model, report)

    assert len(diag.issues) == 1
    assert diag.issues[0].code == diagnostics.DIAGNOSTICS_SKIPPED


def test_missing_backend_reports_actionable_issue(monkeypatch) -> None:
    def _raise() -> object:
        raise lp_solver.SolverBackendError('highspy is required for LP lot inference')

    monkeypatch.setattr(diagnostics, '_load_highs', _raise)
    model, report = _solve(_two_lot_history(), _holdings('150', '16.666667'))

    diag = diagnostics.diagnose_ticker_model(model, report)

    assert len(diag.issues) == 1
    assert diag.issues[0].code == lp_solver.SOLVER_STATUS
    assert 'highspy' in diag.issues[0].message


def test_reports_are_deterministic_and_serializable() -> None:
    model, report = _solve(_two_lot_history(), _holdings('150', '16.666667'))
    first = diagnostics.diagnose_ticker_model(model, report)
    second = diagnostics.diagnose_ticker_model(model, report)

    assert first.to_dict() == second.to_dict()
    payload = diagnostics.diagnostics_to_dict({'XYZ': first})
    assert json.dumps(payload, sort_keys=True) == json.dumps(
        diagnostics.diagnostics_to_dict({'XYZ': second}), sort_keys=True
    )
    tickers = payload['tickers']
    assert isinstance(tickers, dict)
    xyz = tickers['XYZ']
    assert isinstance(xyz, dict)
    assert xyz['bound_solve_count'] != ''
