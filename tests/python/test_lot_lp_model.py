"""Tests for the solver-independent terminal-share lot model."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

import pytest

from scripts.portfolio import lot_lp_model as lp_model
from scripts.portfolio import reconcile_holdings as reconcile


def _transaction(
    row: int,
    trade_date: str,
    order_type: str,
    quantity: str,
    price: str,
    lot_id: Optional[str] = None,
    lot_allocations: Optional[str] = None,
    security: str = 'XYZ',
    fee: str = '0',
) -> reconcile.Transaction:
    return reconcile.Transaction(
        row_number=row,
        trade_date=date.fromisoformat(trade_date),
        order_type=order_type,
        security=security,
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
    splits: Optional[Dict[str, List[reconcile.Split]]] = None,
    holdings: Optional[Dict[str, Decimal]] = None,
) -> lp_model.TickerLpModel:
    return lp_model.build_ticker_model(
        transactions,
        splits or {},
        'XYZ',
        holdings or _holdings('1', '10'),
    )


def test_terminal_model_handles_split_date_boundary_and_buy_fees() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '100', lot_id='lot_a', fee='2'),
            _transaction(2, '2026-02-01', 'BUY', '1', '20', lot_id='lot_b'),
            _transaction(3, '2026-02-02', 'SELL', '0.5', '30'),
        ],
        {'XYZ': [_split('2026-02-01', '2:1')]},
        _holdings('2.5', '40'),
    )

    assert model.lots == (
        lp_model.ModelLot(
            index=0,
            lot_id='lot_a',
            row_number=1,
            trade_date=date(2026, 1, 1),
            terminal_quantity=Decimal('2'),
            total_basis=Decimal('102'),
            unit_cost=Decimal('51'),
        ),
        lp_model.ModelLot(
            index=1,
            lot_id='lot_b',
            row_number=2,
            trade_date=date(2026, 2, 1),
            terminal_quantity=Decimal('1'),
            total_basis=Decimal('20'),
            unit_cost=Decimal('20'),
        ),
    )
    assert model.terminal_net_shares == Decimal('2.5')
    assert model.share_residual == Decimal('0')
    assert model.anchor_cost_low == Decimal('99.99999875')
    assert model.anchor_cost_high == Decimal('100.00000125')
    assert len(model.sells) == 1
    assert model.sells[0].is_variable
    assert [(pair.sell_index, pair.lot_index) for pair in model.allocation_pairs] == [
        (0, 0),
        (0, 1),
    ]
    assert [variable.unit_cost for variable in model.cost_variables] == [
        Decimal('51'),
        Decimal('20'),
    ]
    assert model.inventory_constraints == (
        lp_model.InventoryConstraint(
            lot_index=0,
            sell_index=0,
            variable_sell_indices=(0,),
            fixed_consumed=Decimal('0'),
            upper_bound=Decimal('2'),
        ),
        lp_model.InventoryConstraint(
            lot_index=1,
            sell_index=0,
            variable_sell_indices=(0,),
            fixed_consumed=Decimal('0'),
            upper_bound=Decimal('1'),
        ),
    )


def test_reverse_split_preserves_basis_in_terminal_units() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '4', '20', lot_id='lot_a', fee='4'),
            _transaction(2, '2026-01-03', 'SELL', '0.5', '40'),
        ],
        {'XYZ': [_split('2026-01-02', '1:2')]},
        _holdings('1.5', '44'),
    )

    lot = model.lots[0]
    assert lot.terminal_quantity == Decimal('2')
    assert lot.total_basis == Decimal('84')
    assert lot.unit_cost == Decimal('42')
    assert model.sells[0].terminal_quantity == Decimal('0.5')
    assert model.allocation_pairs[0].upper_bound == Decimal('0.5')
    assert model.cost_variables[0].unit_cost == Decimal('42')
    assert model.shares_match


def test_same_day_later_buy_is_not_eligible_for_earlier_sell() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-01', 'SELL', '1', '20'),
            _transaction(3, '2026-01-01', 'BUY', '1', '10', lot_id='lot_b'),
        ],
        holdings=_holdings('1', '10'),
    )

    assert [(pair.sell_index, pair.lot_index) for pair in model.allocation_pairs] == [(0, 0)]
    assert len(model.inventory_constraints) == 1
    assert model.inventory_constraints[0].lot_index == 0


def test_explicit_split_adjusted_allocation_is_fixed_and_removes_basis() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a', fee='5'),
            _transaction(2, '2026-02-02', 'SELL', '5', '30', lot_allocations='lot_a:5'),
        ],
        {'XYZ': [_split('2026-02-01', '2:1')]},
        _holdings('15', '5.25'),
    )

    allocation = model.sells[0].fixed_allocations[0]
    assert not model.sells[0].is_variable
    assert allocation.quantity == Decimal('5')
    assert allocation.basis_removed == Decimal('26.25')
    assert model.total_basis == Decimal('105')
    assert model.fixed_removed_basis == Decimal('26.25')
    assert model.allocation_pairs == ()
    assert model.inventory_constraints == ()
    assert model.anchor_cost_low == Decimal('78.7499925')
    assert model.anchor_cost_high == Decimal('78.7500075')
    assert model.shares_match


def test_every_legacy_sell_gets_independent_allocation_pairs() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '100', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'BUY', '1', '200', lot_id='lot_b'),
            _transaction(3, '2026-01-03', 'SELL', '1', '300'),
            _transaction(4, '2026-01-04', 'SELL', '1', '300'),
        ],
        holdings=_holdings('0', '0'),
    )

    assert [(pair.sell_index, pair.lot_index) for pair in model.allocation_pairs] == [
        (0, 0),
        (0, 1),
        (1, 0),
        (1, 1),
    ]
    assert len(model.sells) == 2
    assert all(sell.is_variable for sell in model.sells)
    assert len(model.inventory_constraints) == 4


def test_fixed_allocation_reserves_inventory_for_later_legacy_sell() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'SELL', '5', '20', lot_allocations='lot_a:5'),
            _transaction(3, '2026-01-03', 'SELL', '5', '20'),
        ],
        holdings=_holdings('0', '0'),
    )

    constraint = model.inventory_constraints[0]
    assert constraint.fixed_consumed == Decimal('5')
    assert constraint.variable_sell_indices == (1,)
    assert constraint.upper_bound == Decimal('10')
    assert model.fixed_removed_basis == Decimal('50')
    assert [(pair.sell_index, pair.lot_index) for pair in model.allocation_pairs] == [(1, 0)]


def test_anchor_interval_clamps_nonnegative_cost() -> None:
    model = _build(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '0.0000001', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'SELL', '1', '0.0000001'),
        ],
        holdings=_holdings('1', '0.0000001'),
    )

    assert model.anchor_cost_low == Decimal('0')
    assert model.anchor_cost_high == Decimal('6E-7')


@pytest.mark.parametrize(
    ('transactions', 'message'),
    [
        ([_transaction(1, '2026-01-01', 'BUY', '1', '10')], 'no sell to model'),
        ([_transaction(1, '2026-01-01', 'SELL', '1', '10')], 'no earlier acquisition lot'),
        ([_transaction(1, '2026-01-01', 'DIV', '1', '10')], 'Order Type must be Buy or Sell'),
        (
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(3, '2026-01-03', 'SELL', '1', '10'),
            ],
            'duplicate Lot ID',
        ),
        (
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'SELL', '1', '10', lot_allocations='lot_missing:1'),
            ],
            'unknown Lot ID',
        ),
        (
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'SELL', '2', '10', lot_allocations='lot_a:2'),
            ],
            'allocation exceeds lot',
        ),
        (
            [
                _transaction(1, '2026-03-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-02-01', 'SELL', '1', '10', lot_allocations='lot_b:1'),
                _transaction(3, '2026-01-01', 'BUY', '1', '10', lot_id='lot_b'),
            ],
            'allocation references later Lot ID',
        ),
        (
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', fee='-1'),
                _transaction(2, '2026-01-02', 'SELL', '1', '10'),
            ],
            'Fee must be non-negative',
        ),
    ],
)
def test_model_rejects_invalid_chronology_and_basis(
    transactions: List[reconcile.Transaction], message: str
) -> None:
    with pytest.raises(reconcile.LotReplayError, match=message):
        _build(transactions)


def test_batch_report_skips_unmodeled_tickers_and_quarantines_build_errors() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '1', '10', security='NOLEGACY'),
        _transaction(2, '2026-01-01', 'SELL', '1', '10', security='BAD'),
    ]
    holdings = {
        'NOLEGACY': _holdings('1', '10'),
        'BAD': _holdings('1', '10'),
        'CLOSED': _holdings('0', '10'),
    }

    models = lp_model.build_lot_models(transactions, {}, holdings)

    assert list(models) == ['BAD']
    assert models['BAD'].issues == (
        reconcile.Issue('MODEL_BUILD_ERROR', 'BAD', 'Row 2: sell has no earlier acquisition lot'),
    )
    assert not models['BAD'].shares_match
    assert lp_model.models_to_dict(models)['model_version'] == '1'


def test_model_reports_are_deterministic_and_serializable() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
        _transaction(2, '2026-01-02', 'SELL', '0.5', '20'),
    ]
    first = lp_model.build_ticker_model(transactions, {}, 'XYZ', _holdings('0.5', '10'))
    second = lp_model.build_ticker_model(transactions, {}, 'XYZ', _holdings('0.5', '10'))

    assert first.to_dict() == second.to_dict()
    payload = lp_model.models_to_dict({'XYZ': first})
    assert json.dumps(payload, sort_keys=True) == json.dumps(
        lp_model.models_to_dict({'XYZ': second}), sort_keys=True
    )
    tickers = payload['tickers']
    assert isinstance(tickers, dict)
    xyz = tickers['XYZ']
    assert isinstance(xyz, dict)
    assert xyz['issues'] == []


def test_transaction_loader_parses_optional_fee_column(tmp_path: Path) -> None:
    ledger = tmp_path / 'transactions.csv'
    ledger.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price,Fee\n'
        '01/01/2026,Buy,XYZ,1,10,2.5\n'
        '01/02/2026,Sell,XYZ,1,20,\n',
        encoding='utf-8',
    )

    transactions = reconcile.load_transactions(ledger)

    assert transactions[0].fee == Decimal('2.5')
    assert transactions[1].fee == Decimal('0')

    ledger.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price,Fee\n'
        '01/01/2026,Buy,XYZ,1,10,-1\n',
        encoding='utf-8',
    )
    with pytest.raises(reconcile.LotReplayError, match='Fee must be non-negative'):
        reconcile.load_transactions(ledger)
