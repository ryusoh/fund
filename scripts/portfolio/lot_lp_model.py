#!/usr/bin/env python3.11
"""Solver-independent terminal-share model for per-sale lot inference.

This module transforms the existing repository ledger into deterministic LP/MILP
input data without running a solver. Legacy sell allocations are continuous
terminal-share variables; explicit ledger allocations remain fixed. Splits are
removed from the optimization model by expressing every quantity in terminal-share
coordinates, leaving lot unit cost linear in those coordinates.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from typing import Dict, Iterable, List, Tuple

from scripts.portfolio.reconcile_holdings import (
    ACTIVE_SHARE_TOLERANCE,
    REPLAY_DECIMAL_PRECISION,
    Issue,
    LotReplayError,
    Split,
    Transaction,
    format_decimal,
    parse_lot_allocations,
    stable_lot_id,
)

MODEL_VERSION = 1
AVERAGE_DISPLAY_UNIT = Decimal('0.000001')


@dataclass(frozen=True)
class ModelAllocation:
    lot_index: int
    quantity: Decimal
    basis_removed: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'lot_index': str(self.lot_index),
            'quantity': format_decimal(self.quantity),
            'basis_removed': format_decimal(self.basis_removed),
        }


@dataclass(frozen=True)
class ModelSell:
    index: int
    row_number: int
    trade_date: date
    terminal_quantity: Decimal
    fixed_allocations: Tuple[ModelAllocation, ...]

    @property
    def is_variable(self) -> bool:
        return not self.fixed_allocations

    def to_dict(self) -> Dict[str, object]:
        return {
            'index': str(self.index),
            'row_number': str(self.row_number),
            'trade_date': self.trade_date.isoformat(),
            'terminal_quantity': format_decimal(self.terminal_quantity),
            'fixed_allocations': [allocation.to_dict() for allocation in self.fixed_allocations],
        }


@dataclass(frozen=True)
class ModelLot:
    index: int
    lot_id: str
    row_number: int
    trade_date: date
    terminal_quantity: Decimal
    total_basis: Decimal
    unit_cost: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'index': str(self.index),
            'lot_id': self.lot_id,
            'row_number': str(self.row_number),
            'trade_date': self.trade_date.isoformat(),
            'terminal_quantity': format_decimal(self.terminal_quantity),
            'total_basis': format_decimal(self.total_basis),
            'unit_cost': format_decimal(self.unit_cost),
        }


@dataclass(frozen=True)
class AllocationPair:
    sell_index: int
    lot_index: int
    upper_bound: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'sell_index': str(self.sell_index),
            'lot_index': str(self.lot_index),
            'upper_bound': format_decimal(self.upper_bound),
        }


@dataclass(frozen=True)
class CostVariable:
    sell_index: int
    lot_index: int
    unit_cost: Decimal

    def to_dict(self) -> Dict[str, str]:
        return {
            'sell_index': str(self.sell_index),
            'lot_index': str(self.lot_index),
            'unit_cost': format_decimal(self.unit_cost),
        }


@dataclass(frozen=True)
class InventoryConstraint:
    lot_index: int
    sell_index: int
    variable_sell_indices: Tuple[int, ...]
    fixed_consumed: Decimal
    upper_bound: Decimal

    def to_dict(self) -> Dict[str, object]:
        return {
            'lot_index': str(self.lot_index),
            'sell_index': str(self.sell_index),
            'variable_sell_indices': [str(index) for index in self.variable_sell_indices],
            'fixed_consumed': format_decimal(self.fixed_consumed),
            'upper_bound': format_decimal(self.upper_bound),
        }


@dataclass(frozen=True)
class TickerLpModel:
    ticker: str
    anchor_shares: Decimal
    anchor_average: Decimal
    anchor_cost_low: Decimal
    anchor_cost_high: Decimal
    terminal_net_shares: Decimal
    share_residual: Decimal
    total_basis: Decimal
    fixed_removed_basis: Decimal
    lots: Tuple[ModelLot, ...]
    sells: Tuple[ModelSell, ...]
    allocation_pairs: Tuple[AllocationPair, ...]
    cost_variables: Tuple[CostVariable, ...]
    inventory_constraints: Tuple[InventoryConstraint, ...]
    issues: Tuple[Issue, ...] = field(default_factory=tuple)

    @property
    def shares_match(self) -> bool:
        return abs(self.share_residual) <= ACTIVE_SHARE_TOLERANCE

    def to_dict(self) -> Dict[str, object]:
        return {
            'model_version': str(MODEL_VERSION),
            'ticker': self.ticker,
            'anchor_shares': format_decimal(self.anchor_shares),
            'anchor_average': format_decimal(self.anchor_average),
            'anchor_cost_low': format_decimal(self.anchor_cost_low),
            'anchor_cost_high': format_decimal(self.anchor_cost_high),
            'terminal_net_shares': format_decimal(self.terminal_net_shares),
            'share_residual': format_decimal(self.share_residual),
            'shares_match': self.shares_match,
            'total_basis': format_decimal(self.total_basis),
            'fixed_removed_basis': format_decimal(self.fixed_removed_basis),
            'lots': [lot.to_dict() for lot in self.lots],
            'sells': [sell.to_dict() for sell in self.sells],
            'allocation_pairs': [pair.to_dict() for pair in self.allocation_pairs],
            'cost_variables': [variable.to_dict() for variable in self.cost_variables],
            'inventory_constraints': [
                constraint.to_dict() for constraint in self.inventory_constraints
            ],
            'issues': [issue.to_dict() for issue in self.issues],
        }


def _terminal_factor(splits: Tuple[Split, ...], event_date: date) -> Decimal:
    factor = Decimal('1')
    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        for split in splits:
            if split.split_date > event_date:
                factor *= split.factor
    return factor


def _anchor_interval(shares: Decimal, average: Decimal) -> Tuple[Decimal, Decimal]:
    half_unit = AVERAGE_DISPLAY_UNIT / Decimal('2')
    low = max(Decimal('0'), (average - half_unit) * shares)
    high = (average + half_unit) * shares
    return low, high


def _canonical_occurrence_key(transaction: Transaction) -> Tuple[str, str, str]:
    return (
        transaction.trade_date.isoformat(),
        format_decimal(transaction.quantity),
        format_decimal(transaction.executed_price),
    )


def _new_lot(
    transaction: Transaction,
    lot_index: int,
    occurrence: int,
    splits: Tuple[Split, ...],
) -> ModelLot:
    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        terminal_quantity = transaction.quantity * _terminal_factor(splits, transaction.trade_date)
        if transaction.fee < 0:
            raise LotReplayError(f'Row {transaction.row_number}: Fee must be non-negative')
        total_basis = transaction.quantity * transaction.executed_price + transaction.fee
        if terminal_quantity <= 0 or total_basis < 0:
            raise LotReplayError(
                f'Row {transaction.row_number}: invalid lot model quantity or basis'
            )
        return ModelLot(
            index=lot_index,
            lot_id=transaction.lot_id
            or stable_lot_id(
                transaction.trade_date.isoformat(),
                transaction.security,
                format_decimal(transaction.quantity),
                format_decimal(transaction.executed_price),
                occurrence,
            ),
            row_number=transaction.row_number,
            trade_date=transaction.trade_date,
            terminal_quantity=terminal_quantity,
            total_basis=total_basis,
            unit_cost=total_basis / terminal_quantity,
        )


def _fixed_allocations(
    transaction: Transaction,
    lots_by_id: Dict[str, ModelLot],
    factor: Decimal,
) -> Tuple[ModelAllocation, ...]:
    if not transaction.lot_allocations:
        return ()
    raw_allocations = parse_lot_allocations(transaction.lot_allocations, transaction.row_number)
    fixed: List[ModelAllocation] = []
    for lot_id, quantity in raw_allocations.items():
        lot = lots_by_id.get(lot_id)
        if lot is None:
            raise LotReplayError(
                f'Row {transaction.row_number}: unknown Lot ID {lot_id!r} in allocation'
            )
        if lot.row_number >= transaction.row_number:
            raise LotReplayError(
                f'Row {transaction.row_number}: allocation references later Lot ID {lot_id!r}'
            )
        terminal_quantity = quantity * factor
        if terminal_quantity > lot.terminal_quantity:
            raise LotReplayError(f'Row {transaction.row_number}: allocation exceeds lot {lot_id!r}')
        fixed.append(
            ModelAllocation(
                lot_index=lot.index,
                quantity=terminal_quantity,
                basis_removed=terminal_quantity * lot.unit_cost,
            )
        )
    return tuple(fixed)


def _inventory_constraints(
    lots: Tuple[ModelLot, ...], sells: Tuple[ModelSell, ...]
) -> Tuple[InventoryConstraint, ...]:
    fixed_by_lot: Dict[int, Dict[int, Decimal]] = {lot.index: {} for lot in lots}
    for sell in sells:
        for allocation in sell.fixed_allocations:
            fixed = fixed_by_lot[allocation.lot_index]
            fixed[sell.index] = fixed.get(sell.index, Decimal('0')) + allocation.quantity

    constraints: List[InventoryConstraint] = []
    for lot in lots:
        eligible_variable = [
            sell.index for sell in sells if sell.is_variable and lot.row_number < sell.row_number
        ]
        fixed_prefix = Decimal('0')
        for sell in sells:
            fixed_prefix += fixed_by_lot[lot.index].get(sell.index, Decimal('0'))
            if not sell.is_variable or lot.row_number >= sell.row_number:
                continue
            constraints.append(
                InventoryConstraint(
                    lot_index=lot.index,
                    sell_index=sell.index,
                    variable_sell_indices=tuple(
                        index for index in eligible_variable if index <= sell.index
                    ),
                    fixed_consumed=fixed_prefix,
                    upper_bound=lot.terminal_quantity,
                )
            )
    return tuple(constraints)


def build_ticker_model(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    ticker: str,
    holdings_row: Dict[str, Decimal],
) -> TickerLpModel:
    """Build deterministic per-sale allocation model data for one held ticker."""
    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        security_splits = tuple(sorted(splits.get(ticker, []), key=lambda split: split.split_date))
        ordered = sorted(
            (transaction for transaction in transactions if transaction.security == ticker),
            key=lambda transaction: (transaction.trade_date, transaction.row_number),
        )

        lots: List[ModelLot] = []
        lots_by_id: Dict[str, ModelLot] = {}
        sells: List[ModelSell] = []
        allocations: List[Tuple[int, int]] = []
        occurrence_counts: Dict[Tuple[str, str, str], int] = defaultdict(int)
        fixed_removed_basis = Decimal('0')

        for transaction in ordered:
            factor = _terminal_factor(security_splits, transaction.trade_date)
            if transaction.order_type == 'BUY':
                key = _canonical_occurrence_key(transaction)
                occurrence = occurrence_counts[key]
                occurrence_counts[key] += 1
                lot = _new_lot(transaction, len(lots), occurrence, security_splits)
                if lot.lot_id in lots_by_id:
                    raise LotReplayError(
                        f'Row {transaction.row_number}: duplicate Lot ID {lot.lot_id!r}'
                    )
                lots.append(lot)
                lots_by_id[lot.lot_id] = lot
                continue

            if transaction.order_type != 'SELL':
                raise LotReplayError(
                    f'Row {transaction.row_number}: Order Type must be Buy or Sell'
                )
            if not lots:
                raise LotReplayError(
                    f'Row {transaction.row_number}: sell has no earlier acquisition lot'
                )
            fixed = _fixed_allocations(transaction, lots_by_id, factor)
            sell_index = len(sells)
            sells.append(
                ModelSell(
                    index=sell_index,
                    row_number=transaction.row_number,
                    trade_date=transaction.trade_date,
                    terminal_quantity=transaction.quantity * factor,
                    fixed_allocations=fixed,
                )
            )
            fixed_removed_basis += sum(allocation.basis_removed for allocation in fixed)
            if not fixed:
                if not any(lot.terminal_quantity > 0 for lot in lots):
                    raise LotReplayError(
                        f'Row {transaction.row_number}: no positive lot available for sale'
                    )
                allocations.extend((sell_index, lot.index) for lot in lots)

        if not sells:
            raise LotReplayError(f'{ticker}: no sell to model')

        total_basis = sum((lot.total_basis for lot in lots), Decimal('0'))
        terminal_net_shares = sum((lot.terminal_quantity for lot in lots), Decimal('0')) - sum(
            (sell.terminal_quantity for sell in sells), Decimal('0')
        )
        anchor_shares = holdings_row['shares']
        anchor_average = holdings_row['average_price']
        anchor_low, anchor_high = _anchor_interval(anchor_shares, anchor_average)
        pairs = tuple(
            AllocationPair(
                sell_index=sell_index,
                lot_index=lot_index,
                upper_bound=min(
                    sells[sell_index].terminal_quantity, lots[lot_index].terminal_quantity
                ),
            )
            for sell_index, lot_index in allocations
        )
        cost_variables = tuple(
            CostVariable(
                sell_index=pair.sell_index,
                lot_index=pair.lot_index,
                unit_cost=lots[pair.lot_index].unit_cost,
            )
            for pair in pairs
        )
        return TickerLpModel(
            ticker=ticker,
            anchor_shares=anchor_shares,
            anchor_average=anchor_average,
            anchor_cost_low=anchor_low,
            anchor_cost_high=anchor_high,
            terminal_net_shares=terminal_net_shares,
            share_residual=terminal_net_shares - anchor_shares,
            total_basis=total_basis,
            fixed_removed_basis=fixed_removed_basis,
            lots=tuple(lots),
            sells=tuple(sells),
            allocation_pairs=pairs,
            cost_variables=cost_variables,
            inventory_constraints=_inventory_constraints(tuple(lots), tuple(sells)),
        )


def build_lot_models(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    holdings: Dict[str, Dict[str, Decimal]],
) -> Dict[str, TickerLpModel]:
    """Build deterministic models for every positive-share ticker with legacy sells."""
    transaction_list = list(transactions)
    models: Dict[str, TickerLpModel] = {}
    for ticker in sorted(holdings):
        row = holdings[ticker]
        if row['shares'] <= 0 or not _has_legacy_sell(transaction_list, ticker):
            continue
        try:
            models[ticker] = build_ticker_model(transaction_list, splits, ticker, row)
        except LotReplayError as exc:
            models[ticker] = _failed_model(ticker, row, str(exc))
    return models


def _has_legacy_sell(transactions: List[Transaction], ticker: str) -> bool:
    return any(
        transaction.security == ticker
        and transaction.order_type == 'SELL'
        and not transaction.lot_allocations
        for transaction in transactions
    )


def _failed_model(ticker: str, holdings_row: Dict[str, Decimal], message: str) -> TickerLpModel:
    shares = holdings_row['shares']
    average = holdings_row['average_price']
    low, high = _anchor_interval(shares, average)
    return TickerLpModel(
        ticker=ticker,
        anchor_shares=shares,
        anchor_average=average,
        anchor_cost_low=low,
        anchor_cost_high=high,
        terminal_net_shares=Decimal('0'),
        share_residual=Decimal('0') - shares,
        total_basis=Decimal('0'),
        fixed_removed_basis=Decimal('0'),
        lots=(),
        sells=(),
        allocation_pairs=(),
        cost_variables=(),
        inventory_constraints=(),
        issues=(Issue('MODEL_BUILD_ERROR', ticker, message),),
    )


def models_to_dict(models: Dict[str, TickerLpModel]) -> Dict[str, object]:
    return {
        'model_version': str(MODEL_VERSION),
        'tickers': {ticker: model.to_dict() for ticker, model in sorted(models.items())},
    }
