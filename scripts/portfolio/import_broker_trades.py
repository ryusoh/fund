"""Import broker trade executions for future transactions only (WO-P5f).

Per-account activation watermarks bound what may ever enter the ledger:
executions strictly after the watermark are candidates; everything on or
before it is ignored as history and can never rewrite the historical ledger
or anchor. Dry-run is the default and prints redacted diagnostics only.
Explicit apply stages the merged ledger, strictly replays it offline, and
then records a durable undo journal before replacing files. The next apply
recovers an interrupted swap before reading receipts. Raw statements,
account identifiers, parsed payloads, source IDs, and receipts stay
local-only under .agents/state/broker_imports/ and are never transmitted.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional, Protocol, Sequence, Tuple

from scripts.portfolio import import_recovery, reconcile_holdings

SUPPORTED_CURRENCIES = ('USD',)
DEFAULT_STATE_ROOT = Path('.agents/state/broker_imports')
STATUS_PENDING = 'pending'
STATUS_DUPLICATE = 'duplicate'
STATUS_HISTORY = 'skipped-history'
STATUS_NEEDS_ALLOCATION = 'needs-allocation'


class ImportFailure(Exception):
    """Failure-closed import error; the ledger is never modified."""


@dataclass(frozen=True)
class BrokerEvent:
    """Normalized acquisition/disposition event from any broker adapter."""

    account: str
    source_id: str
    trade_date: date
    ticker: str
    side: str
    quantity: Decimal
    price: Decimal
    currency: str = 'USD'
    fee: Optional[Decimal] = None
    settle_date: Optional[date] = None
    lot_allocations: Optional[str] = None
    lot_id: Optional[str] = None
    decision_id: Optional[str] = None
    cashflow_type: Optional[str] = None
    reinvestment_ex_date: str = ''
    reinvestment_amount: str = ''

    def __post_init__(self) -> None:
        if self.reinvestment_ex_date or self.reinvestment_amount:
            reconcile_holdings.parse_reinvestment(
                'Broker',
                self.reinvestment_ex_date,
                self.reinvestment_amount,
                trade_date=self.trade_date,
                order_type=self.side,
                cashflow_type=str(self.cashflow_type or ''),
                positive_fill=self.price.is_finite()
                and self.price > 0
                and self.quantity.is_finite()
                and self.quantity > 0,
            )

    def canonical_hash(self, *, legacy: bool = False) -> str:
        payload = '\x1f'.join(
            [
                self.account,
                self.source_id,
                self.trade_date.isoformat(),
                self.ticker,
                self.side,
                format(self.quantity, 'f'),
                format(self.price, 'f'),
                self.currency,
                format(self.fee if self.fee is not None else Decimal(0), 'f'),
                (self.settle_date or self.trade_date).isoformat(),
                self.lot_allocations or '',
            ]
        )
        # Old receipts represented unknown commission as zero. New receipts
        # distinguish a statement recording zero from an absent field.
        if not legacy:
            payload += '\x1ffee=' + ('unknown' if self.fee is None else 'reported')
        if self.cashflow_type:
            payload += '\x1ffunding=' + self.cashflow_type.title()
        if self.reinvestment_ex_date:
            payload += f'\x1fdrip={self.reinvestment_ex_date}/{self.reinvestment_amount}'
        if self.decision_id:
            payload += '\x1fdecision=' + self.decision_id
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    def redacted(self, status: str) -> str:
        digest = hashlib.sha256(self.source_id.encode('utf-8')).hexdigest()[:8]
        line = (
            f'  [{status}] {self.trade_date.isoformat()} {self.side} '
            f'{self.ticker} x{format(self.quantity, "f")} @ {format(self.price, "f")} '
            f'{self.currency} fee={format(self.fee, "f") if self.fee is not None else "unknown"} src=…{digest}'
        )
        if self.side == 'SELL' and not self.lot_allocations:
            line += f' ({STATUS_NEEDS_ALLOCATION}: joins the aggregate pool)'
        return line


class Adapter(Protocol):
    """Parse a broker statement file into normalized events (WO-P5g adds formats)."""

    def parse(self, path: Path, account: str) -> List[BrokerEvent]: ...


@dataclass(frozen=True)
class CorporateActionEvent:
    """Normalized post-activation broker corporate action (WO-P5h).

    Splits may append to split_history.csv; dividends carry no share effect
    and are diagnosed only. Actions on or before the activation watermark
    are ignored as history and never rewrite split_history.csv.
    """

    account: str
    source_id: str
    ex_date: date
    ticker: str
    kind: str  # 'split' | 'dividend'
    ratio: Optional[str] = None  # 'a:b' for splits
    description: str = ''

    def canonical_hash(self) -> str:
        payload = '\x1f'.join(
            [
                self.account,
                self.source_id,
                self.ex_date.isoformat(),
                self.ticker,
                self.kind,
                self.ratio or '',
                self.description,
            ]
        )
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    def redacted(self, status: str) -> str:
        digest = hashlib.sha256(self.source_id.encode('utf-8')).hexdigest()[:8]
        ratio = f' {self.ratio}' if self.ratio else ''
        return (
            f'  [{status}] {self.ex_date.isoformat()} {self.kind} '
            f'{self.ticker}{ratio} src=…{digest}'
        )


class JsonLinesAdapter:
    """Fixture/local adapter: one normalized event per JSON line.

    Never used with real statements; exists so the pipeline is testable
    without brokerage files.
    """

    REQUIRED = ('source_id', 'trade_date', 'ticker', 'side', 'quantity', 'price')

    def parse(self, path: Path, account: str) -> List[BrokerEvent]:
        events: List[BrokerEvent] = []
        try:
            lines = path.read_text(encoding='utf-8').splitlines()
        except FileNotFoundError as exc:
            raise ImportFailure(f'missing statement file: {path}') from exc
        for row_number, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ImportFailure(f'{path}: row {row_number}: invalid JSON') from exc
            missing = [key for key in self.REQUIRED if key not in raw]
            if missing:
                raise ImportFailure(
                    f'{path}: row {row_number}: missing fields: {", ".join(missing)}'
                )
            try:
                events.append(
                    BrokerEvent(
                        account=account,
                        source_id=str(raw['source_id']),
                        trade_date=date.fromisoformat(str(raw['trade_date'])),
                        ticker=str(raw['ticker']).strip().upper(),
                        side=str(raw['side']).strip().upper(),
                        quantity=Decimal(str(raw['quantity'])),
                        price=Decimal(str(raw['price'])),
                        currency=str(raw.get('currency', 'USD')).strip().upper(),
                        fee=Decimal(str(raw['fee'])) if raw.get('fee') not in (None, '') else None,
                        settle_date=(
                            date.fromisoformat(str(raw['settle_date']))
                            if raw.get('settle_date')
                            else None
                        ),
                        lot_allocations=raw.get('lot_allocations'),
                        lot_id=raw.get('lot_id'),
                        decision_id=raw.get('decision_id'),
                        cashflow_type=(
                            None if raw.get('cashflow_type') == '' else raw.get('cashflow_type')
                        ),
                        reinvestment_ex_date=str(raw.get('reinvestment_ex_date', '')).strip(),
                        reinvestment_amount=str(raw.get('reinvestment_amount', '')).strip(),
                    )
                )
            except (ValueError, ArithmeticError) as exc:
                raise ImportFailure(f'{path}: row {row_number}: invalid event: {exc}') from exc
        return events


ADAPTERS: Dict[str, Adapter] = {'jsonl': JsonLinesAdapter()}


def state_dir(state_root: Path, account: str) -> Path:
    safe = ''.join(c if c.isalnum() or c in '-_' else '_' for c in account)
    return state_root / safe


def load_activation(state_root: Path, account: str) -> date:
    path = state_dir(state_root, account) / 'activation.json'
    if not path.exists():
        raise ImportFailure(
            f'{account}: no activation watermark; run '
            f'"import_broker_trades activate --account {account} --date YYYY-MM-DD" first'
        )
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
        return date.fromisoformat(str(payload['activated_on']))
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        raise ImportFailure(f'{path}: invalid activation file: {exc}') from exc


def activate(state_root: Path, account: str, activated_on: date) -> Path:
    directory = state_dir(state_root, account)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'activation.json'
    path.write_text(
        json.dumps(
            {'account': account, 'activated_on': activated_on.isoformat()},
            indent=2,
        )
        + '\n',
        encoding='utf-8',
    )
    return path


def load_applied(state_root: Path, account: str, kind: str = 'trade') -> Dict[str, str]:
    """source_id -> canonical hash for every applied event of one kind."""
    path = state_dir(state_root, account) / 'receipts.jsonl'
    if not path.exists():
        return {}
    applied: Dict[str, str] = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            receipt = json.loads(line)
            if str(receipt.get('kind', 'trade')) == kind:
                applied[str(receipt['source_id'])] = str(receipt['canonical_hash'])
    return applied


def classify_events(
    events: Sequence[BrokerEvent],
    watermark: date,
    applied: Dict[str, str],
) -> Tuple[List[BrokerEvent], List[str]]:
    """Split events into candidates and diagnostics; duplicates fail closed."""
    candidates: List[BrokerEvent] = []
    diagnostics: List[str] = []
    batch_hashes: Dict[str, str] = {}
    for event in sorted(events, key=lambda item: (item.trade_date, item.source_id)):
        if event.trade_date <= watermark:
            diagnostics.append(event.redacted(STATUS_HISTORY))
            continue
        if event.currency not in SUPPORTED_CURRENCIES:
            raise ImportFailure(
                f'{event.ticker} {event.trade_date.isoformat()}: '
                f'unsupported currency {event.currency!r}'
            )
        if event.fee is not None and (not event.fee.is_finite() or event.fee < 0):
            raise ImportFailure("Invalid fee")
        if event.cashflow_type is not None and (
            not isinstance(event.cashflow_type, str)
            or event.cashflow_type.title() not in ('Internal', 'External')
        ):
            raise ImportFailure('Invalid Cashflow Type')
        if event.decision_id is not None and (
            not isinstance(event.decision_id, str)
            or not event.decision_id.strip()
            or event.decision_id != event.decision_id.strip()
            or not event.decision_id.isprintable()
        ):
            raise ImportFailure("Invalid Decision ID")
        digest = event.canonical_hash()
        known = applied.get(event.source_id)
        if known is not None:
            if known != digest and known != event.canonical_hash(legacy=True):
                raise ImportFailure(
                    f'ambiguous duplicate: source {event.source_id!r} already '
                    f'imported with different content'
                )
            diagnostics.append(event.redacted(STATUS_DUPLICATE))
            continue
        if batch_hashes.get(event.source_id) == digest:
            diagnostics.append(event.redacted(STATUS_DUPLICATE))
            continue
        seen = batch_hashes.setdefault(event.source_id, digest)
        if seen != digest:
            raise ImportFailure(
                f'ambiguous duplicate: source {event.source_id!r} appears twice '
                f'with different content'
            )
        candidates.append(event)
        diagnostics.append(event.redacted(STATUS_PENDING))
    return candidates, diagnostics


def ledger_columns(ledger_path: Path) -> List[str]:
    with ledger_path.open(newline='', encoding='utf-8') as handle:
        return next(csv.reader(handle))


def format_ledger_rows(events: Sequence[BrokerEvent], columns: List[str]) -> List[str]:
    """Render candidate events as ledger rows matching the existing schema."""
    rows = []
    index = {name: position for position, name in enumerate(columns)}
    for event in events:
        if event.fee and 'Fee' not in index:
            raise ImportFailure(f'{event.ticker}: fee-bearing event but ledger has no Fee column')
        cells = ['' for _ in columns]
        cells[index['Trade Date']] = event.trade_date.strftime('%m/%d/%Y')
        cells[index['Order Type']] = event.side.title()
        cells[index['Security']] = event.ticker
        cells[index['Quantity']] = reconcile_holdings.format_decimal(event.quantity)
        cells[index['Executed Price']] = reconcile_holdings.format_decimal(event.price)
        if 'Fee' in index and event.fee is not None:
            cells[index['Fee']] = reconcile_holdings.format_decimal(event.fee)
        if event.cashflow_type:
            if 'Cashflow Type' not in index:
                raise ImportFailure('Explicit funding requires a Cashflow Type column')
            cells[index['Cashflow Type']] = event.cashflow_type.title()
        if event.reinvestment_ex_date:
            link = {
                'Reinvestment Source': 'Broker',
                'Reinvestment Ex Date': event.reinvestment_ex_date,
                'Reinvestment Amount': event.reinvestment_amount,
            }
            if not set(link) <= index.keys():
                raise ImportFailure('Reinvestment requires linked ledger columns')
            for key, value in link.items():
                cells[index[key]] = value
        if 'Lot Allocations' in index and event.lot_allocations:
            cells[index['Lot Allocations']] = event.lot_allocations
        if 'Lot ID' in index and event.lot_id:
            cells[index['Lot ID']] = event.lot_id
        if event.decision_id:
            if 'Decision ID' not in index:
                raise ImportFailure('Explicit Decision ID requires an extended transaction ledger')
            cells[index['Decision ID']] = event.decision_id
        encoded = io.StringIO(newline='')
        csv.writer(encoded).writerow(cells)
        rows.append(encoded.getvalue().rstrip('\r\n'))
    return rows


def split_key_set(splits_path: Path) -> set:
    """(symbol, ex_date, ratio) triples already present in split_history.csv."""
    splits = reconcile_holdings.load_splits(splits_path)
    return {
        (symbol, item.split_date, item.ratio) for symbol, items in splits.items() for item in items
    }


def classify_actions(
    actions: Sequence[CorporateActionEvent],
    watermark: date,
    applied: Dict[str, str],
    existing: set,
) -> Tuple[List[CorporateActionEvent], List[str]]:
    """Split corporate actions into candidates and diagnostics (WO-P5h)."""
    candidates: List[CorporateActionEvent] = []
    diagnostics: List[str] = []
    known_actions = dict(applied)
    known_splits = {
        (
            reconcile_holdings.normalize_symbol(ticker),
            day,
            reconcile_holdings.parse_split_ratio(ratio),
        )
        for ticker, day, ratio in existing
    }
    for action in sorted(actions, key=lambda item: (item.ex_date, item.source_id)):
        if action.ex_date <= watermark:
            diagnostics.append(action.redacted(STATUS_HISTORY))
            continue
        digest = action.canonical_hash()
        known = known_actions.get(action.source_id)
        if known is not None:
            if known != digest:
                raise ImportFailure(
                    f'ambiguous duplicate: action {action.source_id!r} already '
                    f'imported with different content'
                )
            diagnostics.append(action.redacted(STATUS_DUPLICATE))
            continue
        known_actions[action.source_id] = digest
        if action.kind == 'dividend':
            diagnostics.append(action.redacted('ignored-dividend'))
            continue
        if action.kind != 'split':
            raise ImportFailure(f'unsupported corporate action kind {action.kind!r}')
        if not action.ratio:
            raise ImportFailure(
                f'{action.ticker} {action.ex_date.isoformat()}: split without ratio'
            )
        key = (
            reconcile_holdings.normalize_symbol(action.ticker),
            action.ex_date,
            reconcile_holdings.parse_split_ratio(action.ratio),
        )
        if key in known_splits:
            diagnostics.append(action.redacted(STATUS_DUPLICATE))
            continue
        if any(item[:2] == key[:2] for item in known_splits):
            raise ImportFailure(f'{action.ticker} {action.ex_date}: conflicting split ratios')
        if any(
            symbol == key[0]
            and factor == key[2]
            and reconcile_holdings.adjacent_split_dates(day, action.ex_date)
            for symbol, day, factor in known_splits
        ):
            raise ImportFailure(f'{action.ticker}: repeated split on adjacent dates')
        known_splits.add(key)
        candidates.append(action)
        diagnostics.append(action.redacted(STATUS_PENDING))
    return candidates, diagnostics


def format_split_rows(actions: Sequence[CorporateActionEvent], columns: List[str]) -> List[str]:
    """Render split candidates as split_history.csv rows matching its schema."""
    rows = []
    index = {name: position for position, name in enumerate(columns)}
    for action in actions:
        ratio = action.ratio or ''
        numerator, _, denominator = ratio.partition(':')
        multiplier = Decimal(numerator) / Decimal(denominator)
        cells = ['' for _ in columns]
        cells[index['Symbol']] = action.ticker
        cells[index['Split Date']] = action.ex_date.isoformat()
        cells[index['Split Ratio']] = ratio
        if 'Split Multiplier' in index:
            cells[index['Split Multiplier']] = format(multiplier.normalize(), 'f')
        if 'Notes' in index:
            digest = hashlib.sha256(action.source_id.encode('utf-8')).hexdigest()[:8]
            cells[index['Notes']] = f'imported split (src …{digest})'
        rows.append(','.join(cells))
    return rows


def receipt_entry(event: BrokerEvent) -> Dict[str, str]:
    return {
        'kind': 'trade',
        'source_id': event.source_id,
        'canonical_hash': event.canonical_hash(),
        'ticker': event.ticker,
        'trade_date': event.trade_date.isoformat(),
    }


def action_receipt_entry(action: CorporateActionEvent) -> Dict[str, str]:
    return {
        'kind': action.kind,
        'source_id': action.source_id,
        'canonical_hash': action.canonical_hash(),
        'ticker': action.ticker,
        'trade_date': action.ex_date.isoformat(),
    }


def _stage_and_swap(
    additions: Dict[Path, Sequence[str]],
    receipt_entries: List[Dict[str, str]],
    receipt_path: Path,
    validate,
) -> None:
    """Validate the combined statement first. Restore prior bytes on a failed swap."""
    originals = {path: path.read_bytes() for path in additions}
    staged = {path: path.with_suffix(path.suffix + '.import-tmp') for path in additions}
    receipt_temp = receipt_path.with_suffix('.jsonl.import-tmp')
    try:
        for path, rows in additions.items():
            suffix = ('\n'.join(rows) + '\n').encode('utf-8')
            staged[path].write_bytes(originals[path].rstrip(b'\r\n') + b'\n' + suffix)
        validate(staged)
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        with receipt_temp.open('w', encoding='utf-8') as handle:
            for entry in receipt_entries:
                handle.write(json.dumps(entry) + '\n')
            if receipt_path.exists():
                handle.write(receipt_path.read_text(encoding='utf-8'))
            handle.flush()
            os.fsync(handle.fileno())
        import_recovery.publish(
            {**staged, receipt_path: receipt_temp}, receipt_path.parent.parent / "pending.json"
        )
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
        receipt_temp.unlink(missing_ok=True)


def _validate_linked_buys(
    ledger: Path,
    transactions: Sequence[reconcile_holdings.Transaction],
    splits: Dict[str, List[reconcile_holdings.Split]],
    count: int,
    actions: Sequence[CorporateActionEvent],
) -> None:
    """New claims, earlier fills and unit changes can affect the same entitlement."""
    added = transactions[len(transactions) - count :]
    first_change = {reconcile_holdings.normalize_symbol(a.ticker): date.min for a in actions}
    for t in added:
        first_change[t.security] = min(t.trade_date, first_change.get(t.security, date.max))
    claims = {
        (t.security, t.reinvestment_ex_date)
        for t in transactions
        if t.reinvestment_ex_date is not None
        and (t in added or first_change.get(t.security, date.max) < t.reinvestment_ex_date)
    }
    if not claims:
        return
    checkpoints = ledger.parent / 'checkpoints'
    archive = checkpoints / 'archive_units.json'
    try:
        cache = json.loads((checkpoints / 'dividend_cache.json').read_text(), parse_float=Decimal)
        converted = json.loads(archive.read_text()) if archive.exists() else {}
    except (OSError, ValueError) as exc:
        raise ImportFailure(
            'Cannot verify reinvestment against the local dividend history'
        ) from exc
    for symbol, day in claims:
        if symbol in converted:
            raise ImportFailure(f'{symbol}: reconcile closed-position split units before importing')
        try:
            (amount,) = (Decimal(str(v)) for d, v in cache[symbol] if d == day.isoformat())
        except (KeyError, TypeError, ArithmeticError, ValueError) as exc:
            raise ImportFailure(f'{symbol} {day}: missing or ambiguous distribution') from exc
        opening = reconcile_holdings.replay_lots(
            (t for t in transactions if t.security == symbol and t.trade_date < day),
            {symbol: splits.get(symbol, [])},
        )[symbol].shares
        spent = sum(
            t.reinvestment_amount or t.quantity * t.executed_price
            for t in transactions
            if t.security == symbol and t.reinvestment_ex_date == day
        )
        if (
            not amount.is_finite()
            or opening <= reconcile_holdings.POSITION_DUST_SHARES
            or spent > opening * amount * reconcile_holdings.REINVESTMENT_LIMIT
        ):
            raise ImportFailure(f'{symbol} {day}: unfunded or duplicate reinvestment')


def apply_import(
    ledger_path: Path,
    rows: Sequence[str],
    splits_path: Path,
    state_root: Path,
    account: str,
    events: Sequence[BrokerEvent],
    actions: Sequence[CorporateActionEvent] = (),
) -> None:
    """Replay all fills, splits and distribution claims before publishing a statement."""
    additions = {ledger_path: rows} if rows else {}
    if actions:
        additions[splits_path] = format_split_rows(actions, ledger_columns(splits_path))

    def validate(staged: Dict[Path, Path]) -> None:
        replayed = reconcile_holdings.load_transactions(staged.get(ledger_path, ledger_path))
        splits = reconcile_holdings.load_splits(staged.get(splits_path, splits_path))
        reconcile_holdings.replay_report(replayed, splits, strict=True)
        _validate_linked_buys(ledger_path, replayed, splits, len(rows), actions)

    _stage_and_swap(
        additions,
        [receipt_entry(event) for event in events] + [action_receipt_entry(a) for a in actions],
        state_dir(state_root, account) / 'receipts.jsonl',
        validate,
    )


def _adapter_names() -> List[str]:
    # Deferred import: broker_adapters depends on this module's event types.
    from scripts.portfolio import broker_adapters

    return sorted(set(ADAPTERS) | set(broker_adapters.ADAPTERS) | {'csv'})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest='command', required=True)

    activate_parser = subparsers.add_parser(
        'activate', help='Record the per-account activation watermark'
    )
    activate_parser.add_argument('--account', required=True)
    activate_parser.add_argument('--date', required=True, help='YYYY-MM-DD')
    activate_parser.add_argument('--state-root', type=Path, default=DEFAULT_STATE_ROOT)

    import_parser = subparsers.add_parser(
        'import', help='Stage a statement (dry-run unless --apply)'
    )
    import_parser.add_argument('--account', required=True)
    import_parser.add_argument('--file', type=Path, required=True)
    import_parser.add_argument('--adapter', default='jsonl', choices=_adapter_names())
    import_parser.add_argument(
        '--field-map',
        action='append',
        default=[],
        help='csv adapter: canonical=Column pairs (repeatable, comma-separated)',
    )
    import_parser.add_argument(
        '--symbol-map',
        action='append',
        default=[],
        help='csv adapter: BROKER=TICKER pairs (repeatable)',
    )
    import_parser.add_argument(
        '--ledger',
        type=Path,
        default=reconcile_holdings.DEFAULT_TRANSACTIONS_PATH,
    )
    import_parser.add_argument(
        '--splits',
        type=Path,
        default=reconcile_holdings.DEFAULT_SPLITS_PATH,
    )
    import_parser.add_argument('--state-root', type=Path, default=DEFAULT_STATE_ROOT)
    import_parser.add_argument(
        '--apply',
        action='store_true',
        help='Apply candidates after staged validation (default: dry-run)',
    )
    return parser


def _resolve_adapter(args: argparse.Namespace) -> Adapter:
    if args.adapter == 'jsonl':
        return ADAPTERS['jsonl']
    # Deferred import: broker_adapters depends on this module's event types.
    from scripts.portfolio import broker_adapters

    return broker_adapters.configured_adapter(args.adapter, args.field_map, args.symbol_map)


def _file_actions(
    adapter: Adapter, args: argparse.Namespace, watermark: date
) -> Tuple[List[CorporateActionEvent], List[str]]:
    """Classify corporate actions from adapters that report them (WO-P5h)."""
    parse_actions = getattr(adapter, 'parse_actions', None)
    if parse_actions is None:
        return [], []
    actions = parse_actions(args.file, args.account)
    if not actions:
        return [], []
    applied = load_applied(args.state_root, args.account, 'split')
    return classify_actions(actions, watermark, applied, split_key_set(args.splits))


def _validate_decisions(events: Sequence[BrokerEvent], ledger: Path) -> None:
    from scripts.analysis import decision_attribution as attribution

    linked = [event for event in events if event.decision_id]
    if not linked:
        return
    if 'Decision ID' not in ledger_columns(ledger):
        raise ImportFailure('Explicit Decision ID requires an extended transaction ledger')
    configs, _, _ = attribution.load_analysis_universe(
        ledger.parent / 'analysis',
        fund_file=ledger.parent / 'fund_data.json',
        holdings_file=ledger.parent / 'holdings_details.json',
    )
    index = attribution._collect_journal_index(configs)
    for event in linked:
        fill = dict(
            decisionId=event.decision_id,
            ticker=event.ticker,
            tradeDate=event.trade_date,
            side=event.side.title(),
        )
        if attribution._match_fill_to_decision(fill, *index)[1] != 'explicit':
            raise ImportFailure(
                'Decision ID must match one prior journal entry for ticker and side'
            )


def _run_import(args: argparse.Namespace) -> int:
    watermark = load_activation(args.state_root, args.account)
    adapter = _resolve_adapter(args)
    events = adapter.parse(args.file, args.account)
    applied = load_applied(args.state_root, args.account, 'trade')
    candidates, diagnostics = classify_events(events, watermark, applied)
    _validate_decisions(candidates, args.ledger)
    rows = format_ledger_rows(candidates, ledger_columns(args.ledger)) if candidates else []
    action_candidates, action_diagnostics = _file_actions(adapter, args, watermark)
    for line in diagnostics + action_diagnostics:
        print(line)
    if not args.apply:
        total = len(candidates) + len(action_candidates)
        print(f'DRY-RUN: {total} candidate(s); re-run with --apply to write', file=sys.stderr)
        return 0
    if not candidates and not action_candidates:
        print('No new events; ledger unchanged.', file=sys.stderr)
        return 0
    apply_import(
        args.ledger, rows, args.splits, args.state_root, args.account, candidates, action_candidates
    )
    if candidates:
        print(f'APPLIED: {len(candidates)} row(s) to {args.ledger}', file=sys.stderr)
    if action_candidates:
        print(
            f'APPLIED: {len(action_candidates)} split(s) to {args.splits}',
            file=sys.stderr,
        )
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == 'activate':
            path = activate(args.state_root, args.account, date.fromisoformat(args.date))
            print(f'Activation watermark for {args.account} written to {path}')
            return 0
        receipt = state_dir(args.state_root, args.account) / "receipts.jsonl"
        with import_recovery.statement_lock(args.ledger, args.splits, receipt, args.apply):
            return _run_import(args)
    except (ImportFailure, reconcile_holdings.LotReplayError, OSError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
