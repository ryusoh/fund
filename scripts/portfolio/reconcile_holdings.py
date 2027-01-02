#!/usr/bin/env python3.11
"""Read-only, Decimal-based replay of transactions and split-adjusted tax lots.

The report distinguishes exact explicit-lot arithmetic from deterministic pro-rata
estimates used when a legacy sale has no lot allocation. It never mutates ledger
or holdings files.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from itertools import islice
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.utils.market_sessions import session_on_or_after

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TRANSACTIONS_PATH = PROJECT_ROOT / 'data' / 'transactions.csv'
DEFAULT_SPLITS_PATH = PROJECT_ROOT / 'data' / 'split_history.csv'
DEFAULT_HOLDINGS_PATH = PROJECT_ROOT / 'data' / 'holdings_details.json'

POSITION_DUST_SHARES = Decimal('0.01')
# Per-share distributions and fills are rounded independently by the feeds.
REINVESTMENT_LIMIT = Decimal('1.01')
ACTIVE_SHARE_TOLERANCE = Decimal('0.0001')
AVERAGE_COST_ABS_TOLERANCE = Decimal('0.0001')
AVERAGE_COST_REL_TOLERANCE = Decimal('1e-8')
REPLAY_DECIMAL_PRECISION = 50
# Pro-rata sales divide a 50-digit pool among many lots. Reserve ten guard digits.
REPLAY_ROUNDOFF = Decimal(1).scaleb(10 - REPLAY_DECIMAL_PRECISION)

BASELINE_VERSION = 1
AGGREGATE_LOT_ID = 'LEGACY_AGGREGATE'
DEFAULT_BASELINE_PATH = PROJECT_ROOT / 'data' / 'holdings_baseline.json'

REQUIRED_TRANSACTION_COLUMNS = {
    'Trade Date',
    'Order Type',
    'Security',
    'Quantity',
    'Executed Price',
}
REQUIRED_SPLIT_COLUMNS = {'Symbol', 'Split Date', 'Split Ratio'}
_SECURITY_NORMALIZATION = re.compile(r'[\s\-]+')


class LotReplayError(ValueError):
    """Raised when a ledger row or lot allocation is structurally invalid."""


@dataclass(frozen=True)
class Transaction:
    row_number: int
    trade_date: date
    order_type: str
    security: str
    quantity: Decimal
    executed_price: Decimal
    lot_id: Optional[str]
    lot_allocations: Optional[str]
    fee: Decimal = Decimal('0')
    reinvestment_amount: Optional[Decimal] = None
    reinvestment_ex_date: Optional[date] = None


@dataclass(frozen=True)
class Split:
    split_date: date
    factor: Decimal
    ratio: str


@dataclass
class OpenLot:
    lot_id: str
    quantity: Decimal
    total_cost: Decimal
    opened_on: Optional[date] = None

    @property
    def unit_cost(self) -> Decimal:
        if self.quantity == 0:
            return Decimal('0')
        return self.total_cost / self.quantity

    def to_dict(self) -> Dict[str, str]:
        return {
            'lot_id': self.lot_id,
            'quantity': format_decimal(self.quantity),
            'total_cost': format_decimal(self.total_cost),
            'unit_cost': format_decimal(self.unit_cost),
        }


@dataclass
class Position:
    shares: Decimal = Decimal('0')
    total_cost: Decimal = Decimal('0')
    cost_quality: str = 'EXACT'
    lots: Dict[str, OpenLot] = field(default_factory=dict)

    @property
    def average_price(self) -> Optional[Decimal]:
        if self.shares == 0:
            return None
        return self.total_cost / self.shares

    def to_dict(self) -> Dict[str, object]:
        average = self.average_price
        return {
            'shares': format_decimal(self.shares),
            'total_cost': format_decimal(self.total_cost),
            'average_price': format_decimal(average) if average is not None else None,
            'cost_quality': self.cost_quality,
            'lots': {lot_id: lot.to_dict() for lot_id, lot in sorted(self.lots.items())},
        }


@dataclass(frozen=True)
class Issue:
    code: str
    ticker: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {'code': self.code, 'ticker': self.ticker, 'message': self.message}


@dataclass
class ReconciliationReport:
    positions: Dict[str, Position] = field(default_factory=dict)
    issues: List[Issue] = field(default_factory=list)
    # Row number -> ((lot_id, quantity), ...) consumed by each legacy sale,
    # populated only when replay_report runs with a legacy_priority.
    legacy_allocations: Dict[int, Tuple[Tuple[str, Decimal], ...]] = field(default_factory=dict)

    @property
    def has_issues(self) -> bool:
        return bool(self.issues)

    def to_dict(self) -> Dict[str, object]:
        return {
            'positions': {
                ticker: position.to_dict() for ticker, position in sorted(self.positions.items())
            },
            'issues': [issue.to_dict() for issue in self.issues],
        }


def format_decimal(value: Optional[Decimal]) -> str:
    if value is None:
        return ''
    return format(value.normalize(), 'f')


def _parse_decimal(raw: str, field_name: str, row_number: int) -> Decimal:
    try:
        return Decimal(raw.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise LotReplayError(f'Row {row_number}: invalid {field_name}: {raw!r}') from exc


def _parse_trade_date(raw: str, row_number: int) -> date:
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        pass
    try:
        month, day, year = (int(part) for part in raw.strip().split('/'))
        return date(year, month, day)
    except (ValueError, TypeError) as exc:
        raise LotReplayError(f'Row {row_number}: invalid Trade Date: {raw!r}') from exc


def normalize_symbol(raw: str) -> str:
    return _SECURITY_NORMALIZATION.sub('', raw.strip()).upper()


def _normalize_security(raw: str, row_number: int) -> str:
    security = normalize_symbol(raw)
    if not security:
        raise LotReplayError(f'Row {row_number}: Security is empty')
    return security


def load_transactions(path: Path) -> List[Transaction]:
    if not path.exists():
        raise FileNotFoundError(f'Missing transactions file: {path}')
    with path.open('r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED_TRANSACTION_COLUMNS.difference(reader.fieldnames or [])
        if missing:
            raise LotReplayError(f'{path}: missing columns: {", ".join(sorted(missing))}')
        transactions = [_parse_transaction_row(row, index) for index, row in enumerate(reader, 2)]
    return transactions


def parse_reinvestment(
    source: str,
    ex_date: str,
    amount: str,
    *,
    trade_date: date,
    order_type: str,
    cashflow_type: str,
    positive_fill: bool,
) -> tuple[Optional[date], Optional[Decimal]]:
    """A documented debit takes precedence over rounded quantity times price."""
    if not (source or ex_date or amount):
        return None, None
    if order_type.upper() != 'BUY' or cashflow_type.lower() != 'internal' or not positive_fill:
        raise LotReplayError('A reinvestment must be a positive Internal buy')
    try:
        earned = date.fromisoformat(ex_date)
    except ValueError as exc:
        raise LotReplayError('Invalid reinvestment ex-date') from exc
    if earned.isoformat() != ex_date:
        raise LotReplayError('Reinvestment ex-date must be YYYY-MM-DD')
    if earned > trade_date:
        raise LotReplayError('Reinvestment precedes its ex-date')
    if source == 'Inferred' and not amount:
        return earned, None
    if source != 'Broker' or not amount:
        raise LotReplayError('Invalid reinvestment source or missing broker amount')
    try:
        debit = Decimal(amount)
    except InvalidOperation as exc:
        raise LotReplayError('Invalid reinvestment amount') from exc
    if not debit.is_finite() or not math.isfinite(float(debit)) or float(debit) <= 0:
        raise LotReplayError('Reinvestment amount must be positive and finite')
    return earned, debit


def _parse_transaction_row(row: Dict[str, str], row_number: int) -> Transaction:
    quantity = _parse_decimal(row['Quantity'], 'Quantity', row_number)
    executed_price = _parse_decimal(row['Executed Price'], 'Executed Price', row_number)
    order_type = (row['Order Type'] or '').strip().upper()
    if order_type not in {'BUY', 'SELL'}:
        raise LotReplayError(f'Row {row_number}: Order Type must be Buy or Sell')
    if not quantity.is_finite() or quantity <= 0:
        raise LotReplayError(f'Row {row_number}: Quantity must be positive')
    if not executed_price.is_finite() or executed_price < 0:
        raise LotReplayError(f'Row {row_number}: Executed Price must be non-negative')
    fee = _parse_fee(row, row_number)
    trade_date = _parse_trade_date(row['Trade Date'], row_number)
    ex_date, debit = parse_reinvestment(
        (row.get('Reinvestment Source') or '').strip(),
        (row.get('Reinvestment Ex Date') or '').strip(),
        (row.get('Reinvestment Amount') or '').strip(),
        trade_date=trade_date,
        order_type=order_type,
        cashflow_type=(row.get('Cashflow Type') or '').strip(),
        positive_fill=executed_price > 0,
    )
    lot_id = (row.get('Lot ID') or '').strip() or None
    lot_allocations = (row.get('Lot Allocations') or '').strip() or None
    return Transaction(
        row_number=row_number,
        trade_date=trade_date,
        order_type=order_type,
        security=_normalize_security(row['Security'], row_number),
        quantity=quantity,
        executed_price=executed_price,
        lot_id=lot_id,
        lot_allocations=lot_allocations,
        fee=fee,
        reinvestment_amount=debit,
        reinvestment_ex_date=ex_date,
    )


def _parse_fee(row: Dict[str, str], row_number: int) -> Decimal:
    raw = row.get('Fee')
    if raw is None or not raw.strip():
        return Decimal('0')
    fee = _parse_decimal(raw, 'Fee', row_number)
    if fee < 0:
        raise LotReplayError(f'Row {row_number}: Fee must be non-negative')
    return fee


def parse_split_ratio(raw: str) -> Decimal:
    parts = raw.strip().split(':', 1)
    if len(parts) != 2:
        raise LotReplayError(f'Invalid split ratio format: {raw!r}')
    try:
        numerator = Decimal(parts[0].strip())
        denominator = Decimal(parts[1].strip())
    except InvalidOperation as exc:
        raise LotReplayError(f'Non-numeric split ratio: {raw!r}') from exc
    if not numerator.is_finite() or not denominator.is_finite():
        raise LotReplayError(f'Split ratio must be finite: {raw!r}')
    if denominator == 0:
        raise LotReplayError(f'Split ratio denominator is zero: {raw!r}')
    if numerator <= 0 or denominator < 0:
        raise LotReplayError(f'Split ratio must be positive: {raw!r}')
    if not all(0 < float(x) < math.inf for x in (numerator, denominator)):
        raise LotReplayError(f'Unrepresentable split ratio: {raw!r}')
    factor = numerator / denominator
    if not math.isfinite(factor) or float(factor) <= 0:
        raise LotReplayError(f'Split ratio factor must be finite and positive: {raw!r}')
    return factor


def adjacent_split_dates(first: date, second: date) -> bool:
    """A payment after the close and the next price-effective day can be one action."""
    earlier, later = sorted((first, second))
    # The exchange calendar starts in 2018. Preserve older multi-split histories.
    if earlier.year < 2018:
        return (later - earlier).days <= 1
    return later <= session_on_or_after(earlier + timedelta(days=1))


def load_splits(path: Path, *, row_limit: Optional[int] = None) -> Dict[str, List[Split]]:
    if not path.exists():
        return {}
    with path.open('r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        missing = REQUIRED_SPLIT_COLUMNS.difference(reader.fieldnames or [])
        if missing:
            raise LotReplayError(f'{path}: missing required columns: {", ".join(sorted(missing))}')
        splits: Dict[str, List[Split]] = defaultdict(list)
        seen: set[Tuple[str, date, Decimal]] = set()
        for row_number, row in enumerate(islice(reader, row_limit), 2):
            security = _normalize_security(row['Symbol'], row_number)
            raw_date = (row['Split Date'] or '').strip()
            try:
                split_date = date.fromisoformat(raw_date)
                if split_date.isoformat() != raw_date:
                    raise ValueError('Expected YYYY-MM-DD')
            except ValueError as exc:
                raise LotReplayError(
                    f'Row {row_number}: invalid Split Date: {row["Split Date"]!r}'
                ) from exc
            ratio = (row['Split Ratio'] or '').strip()
            factor = parse_split_ratio(ratio)
            if 'Split Multiplier' in row:
                multiplier = _parse_decimal(row['Split Multiplier'], 'Split Multiplier', row_number)
                if not multiplier.is_finite() or abs(multiplier / factor - 1) > Decimal('1e-10'):
                    raise LotReplayError(
                        f'{security}: split multiplier disagrees with ratio on {split_date}'
                    )
            key = (security, split_date, factor)
            if key in seen:
                continue
            if any(
                factor == s.factor and adjacent_split_dates(split_date, s.split_date)
                for s in splits[security]
            ):
                raise LotReplayError(f'{security}: review repeated split on adjacent dates')
            seen.add(key)
            splits[security].append(Split(split_date=split_date, factor=factor, ratio=ratio))
    for security_splits in splits.values():
        security_splits.sort(key=lambda split: split.split_date)
    return dict(splits)


def load_holdings(path: Path) -> Dict[str, Dict[str, Decimal]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding='utf-8'))
    holdings: Dict[str, Dict[str, Decimal]] = {}
    for raw_ticker, details in payload.items():
        ticker = _SECURITY_NORMALIZATION.sub('', str(raw_ticker)).upper()
        try:
            shares = Decimal(str(details.get('shares', '0')))
            average_price = Decimal(str(details.get('average_price', '0')))
        except InvalidOperation as exc:
            raise LotReplayError(f'{path}: invalid holdings value for {ticker}') from exc
        holdings[ticker] = {'shares': shares, 'average_price': average_price}
    return holdings


def stable_lot_id(
    trade_date_iso: str,
    security: str,
    quantity: str,
    executed_price: str,
    occurrence: int,
) -> str:
    """Deterministic internal lot hash from a buy's canonical identifying fields."""
    canonical = '\x1f'.join([trade_date_iso, security, quantity, executed_price, str(occurrence)])
    digest = hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:16]
    return f'lot_{digest}'


def _stable_generated_lot_id(transaction: Transaction, occurrence: int) -> str:
    return stable_lot_id(
        transaction.trade_date.isoformat(),
        transaction.security,
        format_decimal(transaction.quantity),
        format_decimal(transaction.executed_price),
        occurrence,
    )


def parse_lot_allocations(raw: str, row_number: int) -> Dict[str, Decimal]:
    """Parse semicolon-separated `lot_id:quantity` allocation entries."""
    allocations: Dict[str, Decimal] = {}
    for entry in raw.split(';'):
        lot_id, separator, quantity_raw = entry.partition(':')
        if not separator or not lot_id.strip() or not quantity_raw.strip():
            raise LotReplayError(
                f'Row {row_number}: Lot Allocations entries must use lot_id:quantity'
            )
        lot_key = lot_id.strip()
        quantity = _parse_decimal(quantity_raw, 'Lot allocation quantity', row_number)
        if quantity <= 0:
            raise LotReplayError(f'Row {row_number}: Lot allocation quantity must be positive')
        allocations[lot_key] = allocations.get(lot_key, Decimal('0')) + quantity
    return allocations


def _consume_explicit_lots(
    transaction: Transaction, position: Position, lots: Dict[str, OpenLot]
) -> None:
    assert transaction.lot_allocations is not None
    allocations = parse_lot_allocations(transaction.lot_allocations, transaction.row_number)
    if sum(allocations.values(), Decimal('0')) != transaction.quantity:
        raise LotReplayError(
            f'Row {transaction.row_number}: Lot Allocations must sum to sold quantity'
        )
    for lot_id, quantity in allocations.items():
        lot = lots.get(lot_id)
        if lot is None:
            raise LotReplayError(
                f'Row {transaction.row_number}: unknown Lot ID {lot_id!r} in allocation'
            )
        if quantity > lot.quantity:
            raise LotReplayError(
                f'Row {transaction.row_number}: oversells lot {lot_id!r} '
                f'by {format_decimal(quantity - lot.quantity)} shares'
            )
    for lot_id, quantity in allocations.items():
        lot = lots[lot_id]
        removed_cost = quantity * lot.unit_cost
        lot.quantity -= quantity
        lot.total_cost -= removed_cost
        if lot.quantity == 0:
            lot.total_cost = Decimal('0')
            del lots[lot_id]


def _consume_legacy_pool(
    transaction: Transaction, lots: Dict[str, OpenLot], position: Position
) -> None:
    open_lots = [(lot_id, lot) for lot_id, lot in lots.items() if lot.quantity > 0]
    available = sum((lot.quantity for _, lot in open_lots), Decimal('0'))
    # Pro-rata division under REPLAY_DECIMAL_PRECISION leaks sub-dust
    # rounding per lot per sale; compare with dust tolerance so cumulative
    # residue never fails an exactly-covered sale.
    if available <= 0 or transaction.quantity > available + POSITION_DUST_SHARES:
        raise LotReplayError(
            f'Row {transaction.row_number}: legacy sale exceeds available lot inventory'
        )

    available_cost = sum((lot.total_cost for _, lot in open_lots), Decimal('0'))
    removed_cost = transaction.quantity * available_cost / available
    removed_so_far = Decimal('0')
    cost_removed_so_far = Decimal('0')
    for index, (lot_id, lot) in enumerate(open_lots):
        if index == len(open_lots) - 1:
            quantity = transaction.quantity - removed_so_far
            cost = removed_cost - cost_removed_so_far
        else:
            quantity = transaction.quantity * lot.quantity / available
            # A pro-rata sale removes the same fraction of each lot's shares and cost.
            cost = transaction.quantity * lot.total_cost / available
        lot.quantity -= quantity
        lot.total_cost -= cost
        removed_so_far += quantity
        cost_removed_so_far += cost
        if lot.quantity == 0:
            lot.total_cost = Decimal('0')
            del lots[lot_id]
    position.cost_quality = 'INDETERMINATE' if available_cost == 0 else 'ESTIMATED'


def _apply_split_to_lots(lots: Dict[str, OpenLot], split: Split) -> None:
    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        for lot in lots.values():
            lot.quantity *= split.factor


def _add_buy_lot(transaction: Transaction, position: Position, occurrence: int) -> None:
    lot_id = transaction.lot_id or _stable_generated_lot_id(transaction, occurrence)
    if lot_id in position.lots:
        raise LotReplayError(
            f'Row {transaction.row_number}: duplicate Lot ID {lot_id!r} for {transaction.security}'
        )
    # A closed pro-rata pool can retain a tiny negative quantity. Keep the
    # disposal in the audit trail but never transfer its cost into a new buy.
    if position.cost_quality == 'ESTIMATED' and all(
        lot.quantity <= REPLAY_ROUNDOFF for lot in position.lots.values()
    ):
        residual = sum((lot.quantity for lot in position.lots.values()), Decimal('0'))
        if -POSITION_DUST_SHARES <= residual < -REPLAY_ROUNDOFF:
            position.lots.clear()
            position.cost_quality = 'EXACT'
    principal = transaction.reinvestment_amount or transaction.quantity * transaction.executed_price
    total_cost = principal + transaction.fee
    position.lots[lot_id] = OpenLot(
        lot_id=lot_id,
        quantity=transaction.quantity,
        total_cost=total_cost,
        opened_on=transaction.trade_date,
    )


LEGACY_PRIORITIES = ('fifo', 'lifo', 'hifo', 'lofo')


def consume_lots_ordered(
    transaction: Transaction,
    lots: Dict[str, OpenLot],
    position: Position,
    priority: str,
    allocations: Optional[List[Tuple[str, Decimal]]] = None,
) -> None:
    """Consume a legacy sale greedily by a deterministic disposal priority.

    Used by repository-only inference to generate candidate decompositions;
    the result is an estimate, never tax-lot truth.
    """
    if priority not in LEGACY_PRIORITIES:
        raise LotReplayError(f'Unknown disposal priority: {priority!r}')
    open_lots = [(lot_id, lot) for lot_id, lot in lots.items() if lot.quantity > 0]
    available = sum((lot.quantity for _, lot in open_lots), Decimal('0'))
    # Same dust tolerance as _consume_legacy_pool: priority consumption
    # divides by unit costs too, so residue must not fail an exact cover.
    if available <= 0 or transaction.quantity > available + POSITION_DUST_SHARES:
        raise LotReplayError(
            f'Row {transaction.row_number}: legacy sale exceeds available lot inventory'
        )
    available_cost = sum((lot.total_cost for _, lot in open_lots), Decimal('0'))

    def sort_key(entry: Tuple[str, OpenLot]) -> Tuple[object, ...]:
        lot_id, lot = entry
        opened = lot.opened_on or date.min
        if priority in ('fifo', 'lifo'):
            return (opened, lot_id)
        return (lot.unit_cost, opened, lot_id)

    ordered = sorted(open_lots, key=sort_key)
    if priority in ('lifo', 'hifo'):
        ordered.reverse()
    remaining = transaction.quantity
    for lot_id, lot in ordered:
        if remaining <= 0:
            break
        consumed = min(remaining, lot.quantity)
        lot.total_cost -= consumed * lot.unit_cost
        lot.quantity -= consumed
        remaining -= consumed
        if allocations is not None:
            allocations.append((lot_id, consumed))
        if lot.quantity == 0:
            lot.total_cost = Decimal('0')
            del lots[lot_id]
    position.cost_quality = 'INDETERMINATE' if available_cost == 0 else 'ESTIMATED'


def replay_report(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    strict: bool = False,
    legacy_priority: Optional[str] = None,
) -> ReconciliationReport:
    """Replay lots, quarantining invalid lot events unless strict replay is requested.

    When legacy_priority is one of LEGACY_PRIORITIES, unallocated legacy sells
    consume open lots by that deterministic disposal priority instead of the
    default pro-rata aggregate pool.
    """
    if legacy_priority is not None and legacy_priority not in LEGACY_PRIORITIES:
        raise LotReplayError(f'Unknown legacy disposal priority: {legacy_priority!r}')
    report = ReconciliationReport()
    transactions_by_security: Dict[str, List[Transaction]] = defaultdict(list)
    for transaction in transactions:
        transactions_by_security[transaction.security].append(transaction)

    with localcontext() as context:
        context.prec = REPLAY_DECIMAL_PRECISION
        for security in sorted(set(transactions_by_security) | set(splits)):
            position = Position()
            splits_by_date: Dict[date, List[Split]] = defaultdict(list)
            for split in splits.get(security, []):
                splits_by_date[split.split_date].append(split)
            trades_by_date: Dict[date, List[Transaction]] = defaultdict(list)
            for transaction in transactions_by_security.get(security, []):
                trades_by_date[transaction.trade_date].append(transaction)

            occurrence_counts: Dict[Tuple[str, str, str], int] = defaultdict(int)
            for event_date in sorted(set(splits_by_date) | set(trades_by_date)):
                for split in splits_by_date.get(event_date, []):
                    _apply_split_to_lots(position.lots, split)
                for transaction in trades_by_date.get(event_date, []):
                    key = (
                        transaction.trade_date.isoformat(),
                        format_decimal(transaction.quantity),
                        format_decimal(transaction.executed_price),
                    )
                    occurrence = occurrence_counts[key]
                    occurrence_counts[key] += 1
                    try:
                        if transaction.order_type == 'BUY':
                            _add_buy_lot(transaction, position, occurrence)
                        elif transaction.lot_allocations:
                            _consume_explicit_lots(transaction, position, position.lots)
                        elif legacy_priority is not None:
                            consumed: List[Tuple[str, Decimal]] = []
                            consume_lots_ordered(
                                transaction,
                                position.lots,
                                position,
                                legacy_priority,
                                allocations=consumed,
                            )
                            report.legacy_allocations[transaction.row_number] = tuple(consumed)
                        else:
                            _consume_legacy_pool(transaction, position.lots, position)
                    except LotReplayError as exc:
                        if strict:
                            raise
                        report.issues.append(Issue('LOT_REPLAY_ERROR', security, str(exc)))

            for lot_id in [lot_id for lot_id, lot in position.lots.items() if lot.quantity == 0]:
                del position.lots[lot_id]
            position.shares = sum((lot.quantity for lot in position.lots.values()), Decimal('0'))
            position.total_cost = sum(
                (lot.total_cost for lot in position.lots.values()), Decimal('0')
            )
            report.positions[security] = position
    return report


def replay_lots(
    transactions: Iterable[Transaction], splits: Dict[str, List[Split]]
) -> Dict[str, Position]:
    """Strictly replay transactions into split-adjusted open lots without mutating files."""
    return replay_report(transactions, splits, strict=True).positions


def compare_holdings(
    positions: Dict[str, Position], holdings: Dict[str, Dict[str, Decimal]]
) -> List[Issue]:
    issues: List[Issue] = []
    for ticker in sorted(set(positions) | set(holdings)):
        replayed = positions.get(ticker, Position())
        expected = holdings.get(ticker)
        if expected is None:
            if replayed.shares > REPLAY_ROUNDOFF:
                issues.append(
                    Issue('EXTRA_POSITION', ticker, 'Replayed position is not in holdings_details')
                )
            elif replayed.shares < -POSITION_DUST_SHARES:
                issues.append(
                    Issue('NEGATIVE_POSITION', ticker, 'Replayed position is beyond dust tolerance')
                )
            continue

        expected_shares = expected['shares']
        if expected_shares > REPLAY_ROUNDOFF:
            if replayed.shares <= REPLAY_ROUNDOFF:
                issues.append(
                    Issue('MISSING_POSITION', ticker, 'Holdings position has no replayed shares')
                )
                continue
            if abs(replayed.shares - expected_shares) > ACTIVE_SHARE_TOLERANCE:
                issues.append(
                    Issue(
                        'SHARE_MISMATCH',
                        ticker,
                        f'Replayed {format_decimal(replayed.shares)} shares; '
                        f'holdings has {format_decimal(expected_shares)}',
                    )
                )
                continue
            expected_average = expected['average_price']
            replayed_average = replayed.average_price
            if replayed_average is not None and expected_shares != 0:
                tolerance = max(
                    AVERAGE_COST_ABS_TOLERANCE,
                    expected_average * AVERAGE_COST_REL_TOLERANCE,
                )
                if abs(replayed_average - expected_average) > tolerance:
                    issues.append(
                        Issue(
                            'AVERAGE_COST_MISMATCH',
                            ticker,
                            f'Replayed {format_decimal(replayed_average)}; '
                            f'holdings has {format_decimal(expected_average)} '
                            f'({replayed.cost_quality})',
                        )
                    )
        elif not -POSITION_DUST_SHARES <= replayed.shares <= REPLAY_ROUNDOFF:
            issues.append(
                Issue('MISSING_POSITION', ticker, 'Holdings position has no replayed shares')
            )
    return issues


def reconcile(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    holdings: Dict[str, Dict[str, Decimal]],
) -> ReconciliationReport:
    replayed = replay_report(transactions, splits)
    replayed.issues.extend(compare_holdings(replayed.positions, holdings))
    return replayed


@dataclass(frozen=True)
class SourcePrefix:
    """Hash over the header plus the first row_count data rows of a ledger file.

    Hashing a prefix instead of the whole file means append-only row additions
    never invalidate the baseline; editing or removing a hashed row does.
    """

    path: str
    row_count: int
    sha256: str


@dataclass(frozen=True)
class BrokerConfirmation:
    """Statement values at the confirmed ledger prefix, before subsequent fills."""

    ticker: str
    quantity: Decimal
    average_price: Decimal
    transactions: SourcePrefix
    splits: SourcePrefix


@dataclass(frozen=True)
class BaselineLot:
    ticker: str
    quantity: Decimal
    total_cost: Decimal
    broker: Optional[BrokerConfirmation] = None


@dataclass(frozen=True)
class Baseline:
    version: int
    as_of: date
    transactions: SourcePrefix
    splits: SourcePrefix
    lots: Dict[str, BaselineLot]


def count_data_rows(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open('r', encoding='utf-8', newline='') as handle:
        row_count = sum(1 for _ in csv.reader(handle))
    return max(row_count - 1, 0)


def hash_data_row_prefix(path: Path, row_count: int) -> str:
    if row_count < 0:
        raise LotReplayError(f'row_count must be non-negative: {row_count}')
    if not path.exists():
        if row_count == 0:
            return ''
        raise LotReplayError(f'{path}: missing file for {row_count} baseline rows')
    with path.open('r', encoding='utf-8', newline='') as handle:
        lines = handle.read().splitlines()
    prefix = lines[: row_count + 1]
    return hashlib.sha256('\n'.join(prefix).encode('utf-8')).hexdigest()


def create_baseline(
    holdings: Dict[str, Dict[str, Decimal]],
    transactions_path: Path,
    splits_path: Path,
    as_of: date,
) -> Baseline:
    """Anchor one LEGACY_AGGREGATE lot per held ticker from current holdings."""
    lots = {
        ticker: BaselineLot(
            ticker=ticker,
            quantity=details['shares'],
            total_cost=details['shares'] * details['average_price'],
        )
        for ticker, details in sorted(holdings.items())
        if details['shares'] > 0
    }
    transaction_rows = count_data_rows(transactions_path)
    split_rows = count_data_rows(splits_path)
    return Baseline(
        version=BASELINE_VERSION,
        as_of=as_of,
        transactions=SourcePrefix(
            str(transactions_path),
            transaction_rows,
            hash_data_row_prefix(transactions_path, transaction_rows),
        ),
        splits=SourcePrefix(
            str(splits_path), split_rows, hash_data_row_prefix(splits_path, split_rows)
        ),
        lots=lots,
    )


def _decimal_from_json(raw: object, field_name: str) -> Decimal:
    try:
        return Decimal(str(raw))
    except InvalidOperation as exc:
        raise LotReplayError(f'baseline: invalid {field_name}: {raw!r}') from exc


def _source_prefix_from_dict(raw: Dict[str, object], field_name: str) -> SourcePrefix:
    row_count = raw.get('row_count')
    sha256 = raw.get('sha256')
    if not isinstance(row_count, int) or isinstance(row_count, bool):
        raise LotReplayError(f'baseline: {field_name}.row_count must be an integer')
    if row_count < 0:
        raise LotReplayError(f'baseline: {field_name}.row_count must be non-negative')
    if not isinstance(sha256, str):
        raise LotReplayError(f'baseline: {field_name}.sha256 must be a string')
    return SourcePrefix(str(raw.get('path', '')), row_count, sha256)


def baseline_to_dict(baseline: Baseline) -> Dict[str, object]:
    def source_to_dict(source: SourcePrefix) -> Dict[str, object]:
        return {
            'path': source.path,
            'row_count': source.row_count,
            'sha256': source.sha256,
        }

    def confirmation(lot: BaselineLot) -> Dict[str, object]:
        if lot.broker is None:
            return {}
        return {
            'broker_confirmation': {
                'ticker': lot.broker.ticker,
                'quantity': format_decimal(lot.broker.quantity),
                'average_price': format_decimal(lot.broker.average_price),
                'transactions': source_to_dict(lot.broker.transactions),
                'splits': source_to_dict(lot.broker.splits),
            }
        }

    return {
        'version': baseline.version,
        'as_of': baseline.as_of.isoformat(),
        'transactions': source_to_dict(baseline.transactions),
        'splits': source_to_dict(baseline.splits),
        'lots': {
            ticker: {
                'lot_id': AGGREGATE_LOT_ID,
                'quantity': format_decimal(lot.quantity),
                'total_cost': format_decimal(lot.total_cost),
                **confirmation(lot),
            }
            for ticker, lot in sorted(baseline.lots.items())
        },
    }


def save_baseline(baseline: Baseline, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(baseline_to_dict(baseline), indent=2) + '\n', encoding='utf-8')


def _broker_confirmation(raw: object) -> BrokerConfirmation:
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get('transactions'), dict)
        or not isinstance(raw.get('splits'), dict)
    ):
        raise LotReplayError('Invalid broker confirmation')
    quantity = _decimal_from_json(raw.get('quantity'), 'broker quantity')
    average = _decimal_from_json(raw.get('average_price'), 'broker average')
    if any(not v.is_finite() or v <= 0 for v in (quantity, average)):
        raise LotReplayError('Invalid broker quantity or average price')
    return BrokerConfirmation(
        str(raw.get('ticker', '')),
        quantity,
        average,
        _source_prefix_from_dict(raw['transactions'], 'transactions'),
        _source_prefix_from_dict(raw['splits'], 'splits'),
    )


def load_baseline(path: Path) -> Baseline:
    if not path.exists():
        raise FileNotFoundError(f'Missing baseline file: {path}')
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise LotReplayError(f'{path}: invalid JSON: {exc}') from exc
    if not isinstance(payload, dict):
        raise LotReplayError(f'{path}: baseline must be a JSON object')
    version = payload.get('version')
    if version != BASELINE_VERSION:
        raise LotReplayError(f'{path}: unsupported baseline version: {version!r}')
    try:
        as_of = date.fromisoformat(str(payload.get('as_of')))
    except ValueError as exc:
        raise LotReplayError(f'{path}: invalid as_of date') from exc
    transactions_raw = payload.get('transactions')
    splits_raw = payload.get('splits')
    lots_raw = payload.get('lots')
    if not isinstance(transactions_raw, dict) or not isinstance(splits_raw, dict):
        raise LotReplayError(f'{path}: baseline sources must be objects')
    if not isinstance(lots_raw, dict):
        raise LotReplayError(f'{path}: baseline lots must be an object')
    lots: Dict[str, BaselineLot] = {}
    for raw_ticker, raw_lot in lots_raw.items():
        if not isinstance(raw_lot, dict):
            raise LotReplayError(f'{path}: baseline lot for {raw_ticker} must be an object')
        ticker = _SECURITY_NORMALIZATION.sub('', str(raw_ticker)).upper()
        lots[ticker] = BaselineLot(
            ticker=ticker,
            quantity=_decimal_from_json(raw_lot.get('quantity', '0'), 'quantity'),
            total_cost=_decimal_from_json(raw_lot.get('total_cost', '0'), 'total_cost'),
            broker=(
                _broker_confirmation(raw_lot['broker_confirmation'])
                if 'broker_confirmation' in raw_lot
                else None
            ),
        )
    return Baseline(
        version=version,
        as_of=as_of,
        transactions=_source_prefix_from_dict(transactions_raw, 'transactions'),
        splits=_source_prefix_from_dict(splits_raw, 'splits'),
        lots=lots,
    )


def validate_baseline(
    baseline: Baseline,
    transactions_path: Path,
    splits_path: Path,
) -> List[Issue]:
    """Check the baseline against current ledger files; appends are not stale."""
    issues: List[Issue] = []
    sources = (
        ('transactions', baseline.transactions, transactions_path),
        ('splits', baseline.splits, splits_path),
    )
    for label, source, path in sources:
        current_rows = count_data_rows(path)
        if current_rows < source.row_count:
            issues.append(
                Issue(
                    'STALE_BASELINE',
                    'ledger',
                    f'{label} rows {current_rows} < baseline {source.row_count}',
                )
            )
            continue
        current_hash = hash_data_row_prefix(path, source.row_count)
        if current_hash != source.sha256:
            issues.append(
                Issue(
                    'STALE_BASELINE',
                    'ledger',
                    f'{label} prefix hash mismatch at {source.row_count} rows '
                    f'(edited or removed history?)',
                )
            )
    return issues


def baseline_positions(baseline: Baseline) -> Dict[str, Position]:
    """One LEGACY_AGGREGATE open lot per ticker anchored from current holdings."""
    positions: Dict[str, Position] = {}
    for ticker, lot in baseline.lots.items():
        quality = 'INDETERMINATE' if lot.quantity > 0 and lot.total_cost == 0 else 'EXACT'
        positions[ticker] = Position(
            shares=lot.quantity,
            total_cost=lot.total_cost,
            cost_quality=quality,
            lots={
                AGGREGATE_LOT_ID: OpenLot(
                    lot_id=AGGREGATE_LOT_ID,
                    quantity=lot.quantity,
                    total_cost=lot.total_cost,
                    opened_on=baseline.as_of,
                )
            },
        )
    return positions


def gate_issues(report: ReconciliationReport) -> List[Issue]:
    """Issues that fail the holdings gate.

    AVERAGE_COST_MISMATCH on an EXACT position is a hard failure: the ledger
    claims exact cost but does not reproduce it. On INFERRED or ESTIMATED
    positions the mismatch is the honestly labelled approximation of legacy
    tax-lot truth and stays a warning, not a gate failure.
    """
    hard: List[Issue] = []
    for issue in report.issues:
        if issue.code != 'AVERAGE_COST_MISMATCH':
            hard.append(issue)
            continue
        position = report.positions.get(issue.ticker)
        if position is not None and position.cost_quality == 'EXACT':
            hard.append(issue)
    return hard


def compare_baseline(positions: Dict[str, Position], baseline: Baseline) -> List[Issue]:
    expected: Dict[str, Dict[str, Decimal]] = {}
    for ticker, position in baseline_positions(baseline).items():
        average = position.average_price
        if position.shares > REPLAY_ROUNDOFF and average is not None:
            expected[ticker] = {'shares': position.shares, 'average_price': average}
    issues = compare_holdings(positions, expected)
    for ticker, lot in sorted(baseline.lots.items()):
        if lot.quantity > REPLAY_ROUNDOFF and lot.total_cost == 0:
            issues.append(
                Issue(
                    'INDETERMINATE_LEGACY_COST',
                    ticker,
                    'Baseline aggregate lot has zero total cost; '
                    'legacy sale cost is indeterminate',
                )
            )
    return issues


def reconcile_anchored(
    transactions: Iterable[Transaction],
    splits: Dict[str, List[Split]],
    baseline: Baseline,
    transactions_path: Optional[Path] = None,
    splits_path: Optional[Path] = None,
) -> ReconciliationReport:
    """Replay and compare against the baseline anchor, flagging stale sources."""
    report = replay_report(transactions, splits)
    if transactions_path is not None and splits_path is not None:
        report.issues.extend(validate_baseline(baseline, transactions_path, splits_path))
    report.issues.extend(compare_baseline(report.positions, baseline))
    return report


def render_text(report: ReconciliationReport, *, summary: bool = False) -> str:
    lines = ['HOLDINGS RECONCILIATION', '=' * 24]
    omitted = 0
    for ticker, position in sorted(report.positions.items()):
        if summary and -POSITION_DUST_SHARES <= position.shares <= REPLAY_ROUNDOFF:
            omitted += 1
            continue
        average = position.average_price
        lines.extend(
            [
                f'{ticker}:',
                f'  shares: {format_decimal(position.shares)}',
                f'  average: {format_decimal(average) if average is not None else "closed"}',
                f'  cost_quality: {position.cost_quality}',
            ]
        )
    if summary and omitted:
        lines.append(f'Closed/dust positions omitted: {omitted}')
    if not report.issues:
        lines.append('No reconciliation issues.')
    else:
        lines.append('')
        lines.append('ISSUES')
        for issue in report.issues:
            lines.append(f'  [{issue.code}] {issue.ticker}: {issue.message}')
    return '\n'.join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--transactions', type=Path, default=DEFAULT_TRANSACTIONS_PATH)
    parser.add_argument('--splits', type=Path, default=DEFAULT_SPLITS_PATH)
    parser.add_argument('--holdings', type=Path, default=DEFAULT_HOLDINGS_PATH)
    parser.add_argument('--json', action='store_true', help='Emit JSON instead of text')
    parser.add_argument(
        '--summary',
        action='store_true',
        help='Omit closed and dust-level positions from text output',
    )
    parser.add_argument(
        '--baseline',
        type=Path,
        default=None,
        help=(
            'Versioned anchor file; when it exists, check runs anchored against it '
            '(defaults to data/holdings_baseline.json for the default repo inputs)'
        ),
    )
    parser.add_argument(
        '--create-baseline',
        action='store_true',
        help='Write a fresh baseline from current holdings and exit',
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    baseline_path = args.baseline
    if baseline_path is None and (
        args.transactions == DEFAULT_TRANSACTIONS_PATH
        and args.splits == DEFAULT_SPLITS_PATH
        and args.holdings == DEFAULT_HOLDINGS_PATH
    ):
        baseline_path = DEFAULT_BASELINE_PATH
    try:
        if args.create_baseline:
            baseline = create_baseline(
                load_holdings(args.holdings),
                args.transactions,
                args.splits,
                date.today(),
            )
            save_baseline(baseline, baseline_path or DEFAULT_BASELINE_PATH)
            print(
                f'Wrote baseline for {len(baseline.lots)} ticker(s) to '
                f'{baseline_path or DEFAULT_BASELINE_PATH}'
            )
            return 0
        transactions = load_transactions(args.transactions)
        splits = load_splits(args.splits)
        if baseline_path is not None and baseline_path.exists():
            anchored = True
            report = reconcile_anchored(
                transactions,
                splits,
                load_baseline(baseline_path),
                transactions_path=args.transactions,
                splits_path=args.splits,
            )
        else:
            anchored = False
            report = reconcile(transactions, splits, load_holdings(args.holdings))
    except (FileNotFoundError, LotReplayError, json.JSONDecodeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        print(render_text(report, summary=args.summary))
    # Anchored comparison doubles as the holdings gate: share mismatches,
    # stale baselines, and exact-position cost drift fail the check, while
    # labelled ESTIMATED/INFERRED approximation stays a warning.
    return 2 if anchored and gate_issues(report) else 0


if __name__ == '__main__':
    sys.exit(main())
