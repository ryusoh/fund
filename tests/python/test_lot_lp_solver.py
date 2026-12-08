"""Tests for the read-only HiGHS lot-inference solver."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

import pytest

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
    fee: str = '0',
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
        fee=Decimal(fee),
    )


def _split(day: str, ratio: str) -> reconcile.Split:
    return reconcile.Split(
        split_date=date.fromisoformat(day), factor=reconcile.parse_split_ratio(ratio), ratio=ratio
    )


def _holdings(shares: str, average: str) -> Dict[str, Decimal]:
    return {'shares': Decimal(shares), 'average_price': Decimal(average)}


def _build(
    transactions: List[reconcile.Transaction],
    holdings: Dict[str, Decimal],
    splits: Optional[Dict[str, List[reconcile.Split]]] = None,
) -> lp_model.TickerLpModel:
    return lp_model.build_ticker_model(transactions, splits or {}, 'XYZ', holdings)


def _two_lot_history() -> List[reconcile.Transaction]:
    return [
        _transaction(1, '2026-01-01', 'BUY', '100', '10', lot_id='lot_a'),
        _transaction(2, '2026-02-01', 'BUY', '100', '20', lot_id='lot_b'),
        _transaction(3, '2026-03-01', 'SELL', '50', '30'),
    ]


def test_envelope_and_inferred_status_when_anchor_inside() -> None:
    model = _build(_two_lot_history(), _holdings('150', '16.666667'))
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'INFERRED'
    assert report.backend == 'highspy'
    assert report.backend_version == lp_solver.HIGHSPY_VERSION_PIN
    assert report.model_version == lp_model.MODEL_VERSION
    assert report.options['random_seed'] == '0'
    assert report.options['threads'] == '1'
    assert report.shares_match
    assert [attempt.model_status for attempt in report.attempts] == [
        'kOptimal',
        'kOptimal',
        'kOptimal',
    ]
    assert [attempt.objective for attempt in report.attempts] == list(lp_solver.OBJECTIVE_LABELS)
    assert report.remaining_cost_min == Decimal('2000')
    assert report.remaining_cost_max == Decimal('2500')
    assert report.closest_remaining_cost is not None
    assert abs(report.closest_remaining_cost - Decimal('2500')) < Decimal('0.000001')
    assert report.anchor_residual is not None
    assert report.anchor_residual < Decimal('0.000001')
    assert report.max_disposal_violation is not None
    assert report.max_disposal_violation <= reconcile.ACTIVE_SHARE_TOLERANCE
    assert report.max_inventory_violation is not None
    assert report.max_inventory_violation <= reconcile.ACTIVE_SHARE_TOLERANCE
    assert report.max_bound_violation is not None
    assert report.max_bound_violation <= reconcile.ACTIVE_SHARE_TOLERANCE
    assert report.issues == ()


def test_underdetermined_allocations_converge_to_anchor_cost() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '100', '10', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '100', '10', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'SELL', '50', '30'),
    ]
    model = _build(transactions, _holdings('150', '10'))
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'INFERRED'
    assert report.remaining_cost_min == Decimal('1500')
    assert report.remaining_cost_max == Decimal('1500')
    assert report.closest_remaining_cost is not None
    assert abs(report.closest_remaining_cost - Decimal('1500')) < Decimal('0.000001')
    assert report.anchor_residual is not None
    assert report.anchor_residual < Decimal('0.000001')


def test_anchor_outside_envelope_reports_residual_and_aggregate_status() -> None:
    model = _build(_two_lot_history(), _holdings('150', '20'))
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'AGGREGATE_ESTIMATE'
    assert report.remaining_cost_min == Decimal('2000')
    assert report.remaining_cost_max == Decimal('2500')
    # Anchor interval is 2999.9999250-3000.0000750 for 150 @ 20.000000.
    assert report.anchor_residual is not None
    assert abs(report.anchor_residual - Decimal('500')) < Decimal('0.001')
    assert report.closest_remaining_cost is not None
    assert abs(report.closest_remaining_cost - Decimal('2500')) < Decimal('0.000001')


def test_forward_split_envelope_stays_in_terminal_units() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '100', lot_id='lot_a', fee='2'),
            _transaction(2, '2026-02-01', 'BUY', '1', '20', lot_id='lot_b'),
            _transaction(3, '2026-02-02', 'SELL', '0.5', '30'),
        ],
        _holdings('2.5', '40'),
        {'XYZ': [_split('2026-02-01', '2:1')]},
    )
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'INFERRED'
    assert report.remaining_cost_min == Decimal('96.5')
    assert report.remaining_cost_max == Decimal('112')
    assert report.closest_remaining_cost is not None
    assert abs(report.closest_remaining_cost - Decimal('100')) < Decimal('0.000001')
    assert report.anchor_residual is not None
    assert report.anchor_residual < Decimal('0.000001')
    assert report.shares_match


def test_reverse_split_residual_reflects_basis_mismatch() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '4', '20', lot_id='lot_a', fee='4'),
            _transaction(2, '2026-01-03', 'SELL', '0.5', '40'),
        ],
        _holdings('1.5', '44'),
        {'XYZ': [_split('2026-01-02', '1:2')]},
    )
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'AGGREGATE_ESTIMATE'
    assert report.remaining_cost_min == Decimal('63')
    assert report.remaining_cost_max == Decimal('63')
    assert report.closest_remaining_cost is not None
    assert abs(report.closest_remaining_cost - Decimal('63')) < Decimal('0.000001')
    assert report.anchor_residual is not None
    assert abs(report.anchor_residual - Decimal('2.9999925')) < Decimal('0.001')


def test_fixed_allocation_only_history_falls_back_without_solving() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'SELL', '5', '20', lot_allocations='lot_a:5'),
        ],
        _holdings('5', '10'),
    )
    report = lp_solver.solve_ticker_model(model)

    assert model.allocation_pairs == ()
    assert report.status == 'AGGREGATE_ESTIMATE'
    assert report.attempts == ()
    assert report.backend == ''
    assert report.shares_match
    assert report.remaining_cost_min is None


def test_model_build_error_falls_back_with_quarantined_issue() -> None:
    models = lp_model.build_lot_models(
        [_transaction(1, '2026-01-01', 'SELL', '1', '10')],
        {},
        {'XYZ': _holdings('1', '10')},
    )
    model = models['XYZ']
    assert model.issues

    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'AGGREGATE_ESTIMATE'
    assert report.attempts == ()
    assert report.issues == model.issues


def test_missing_backend_reports_actionable_issue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise() -> object:
        raise lp_solver.SolverBackendError(
            'highspy is required for LP lot inference: install pinned backend with '
            '`venv/bin/pip install highspy==1.16.1`'
        )

    monkeypatch.setattr(lp_solver, '_load_highs', _raise)
    model = _build(_two_lot_history(), _holdings('150', '16.666667'))
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'AGGREGATE_ESTIMATE'
    assert len(report.issues) == 1
    assert report.issues[0].code == lp_solver.SOLVER_STATUS
    assert 'pip install highspy' in report.issues[0].message


def test_multi_lot_supply_pools_across_lots_for_one_sell() -> None:
    # Regression: inventory caps apply per lot, not per sell. Two 60-share
    # lots must jointly cover a single 100-share legacy sell.
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '60', '10', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'BUY', '60', '30', lot_id='lot_b'),
        _transaction(3, '2026-01-03', 'SELL', '100', '40'),
    ]
    model = _build(transactions, _holdings('20', '20'))
    report = lp_solver.solve_ticker_model(model)

    assert report.status == 'INFERRED'
    assert report.remaining_cost_min == Decimal('200')
    assert report.remaining_cost_max == Decimal('600')
    assert report.closest_remaining_cost is not None
    assert abs(report.closest_remaining_cost - Decimal('400')) < Decimal('0.000001')
    assert report.issues == ()


def test_reports_are_deterministic_and_serializable() -> None:
    model = _build(_two_lot_history(), _holdings('150', '16.666667'))
    first = lp_solver.solve_ticker_model(model)
    second = lp_solver.solve_ticker_model(model)

    assert first.to_dict() == second.to_dict()
    payload = lp_solver.solver_reports_to_dict({'XYZ': first})
    assert json.dumps(payload, sort_keys=True) == json.dumps(
        lp_solver.solver_reports_to_dict({'XYZ': second}), sort_keys=True
    )
    tickers = payload['tickers']
    assert isinstance(tickers, dict)
    xyz = tickers['XYZ']
    assert isinstance(xyz, dict)
    assert xyz['status'] == 'INFERRED'
