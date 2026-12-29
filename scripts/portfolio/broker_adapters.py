"""Broker statement adapters for the future-transactions importer (WO-P5g).

Concrete parsers for mapped CSV, IBKR Flex XML, and OFX 2.x investment
statements. Every adapter emits normalized BrokerEvent objects; nothing here
touches the ledger or the network. Statements with DTDs, entity declarations,
OFX 1.x SGML, or missing required identifiers are rejected fail-closed.
Symbol maps translate broker tickers to ledger tickers; broker lot
references are mapped through pseudonymous_lot_id so raw account-specific
identifiers never reach the ledger.
"""

from __future__ import annotations

import csv
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

from scripts.portfolio.import_broker_trades import (
    Adapter,
    BrokerEvent,
    CorporateActionEvent,
    ImportFailure,
)

REQUIRED_CSV_FIELDS = ('date', 'ticker', 'side', 'quantity', 'price', 'source_id')


def pseudonymous_lot_id(account: str, broker_lot_ref: str) -> str:
    """Stable local lot hash for a broker lot reference.

    The raw reference (which may embed account-specific identifiers) never
    leaves this function; only its digest enters the ledger.
    """
    digest = hashlib.sha256(f'{account}\x1f{broker_lot_ref}'.encode('utf-8')).hexdigest()
    return f'lot_{digest[:16]}'


def _strip_namespace(tag: str) -> str:
    return tag.rsplit('}', 1)[-1].upper()


def _children(element: ET.Element, name: str) -> List[ET.Element]:
    return [child for child in element if _strip_namespace(child.tag) == name]


def _child_text(element: ET.Element, name: str) -> Optional[str]:
    for child in element:
        if _strip_namespace(child.tag) == name and child.text:
            return child.text.strip()
    return None


def _reject_dtd(content: str, path: Path) -> None:
    upper = content.upper()
    if '<!DOCTYPE' in upper or '<!ENTITY' in upper:
        raise ImportFailure(f'{path}: DTD/entity declarations are not supported')


class MappedCsvAdapter:
    """Generic CSV adapter driven by an explicit canonical field map.

    Ambiguity is impossible by construction: a missing required canonical
    mapping fails at construction, and any row with an empty required cell
    fails closed with its row number.
    """

    OPTIONAL = (
        'fee',
        'currency',
        'settle_date',
        'lot_allocations',
        'lot_id',
        'decision_id',
        'cashflow_type',
        'reinvestment_ex_date',
        'reinvestment_amount',
    )

    def __init__(
        self,
        field_map: Dict[str, str],
        symbol_map: Optional[Dict[str, str]] = None,
    ) -> None:
        missing = [name for name in REQUIRED_CSV_FIELDS if name not in field_map]
        if missing:
            raise ImportFailure(f'csv field map missing required fields: {", ".join(missing)}')
        self.field_map = dict(field_map)
        self.symbol_map = {key.upper(): value for key, value in (symbol_map or {}).items()}

    @classmethod
    def from_spec(cls, specs: List[str], symbol_specs: List[str]) -> 'MappedCsvAdapter':
        field_map: Dict[str, str] = {}
        for spec in specs:
            for pair in spec.split(','):
                if not pair.strip():
                    continue
                canonical, _, column = pair.partition('=')
                if not canonical.strip() or not column.strip():
                    raise ImportFailure(f'invalid field map entry: {pair!r}')
                field_map[canonical.strip()] = column.strip()
        symbol_map: Dict[str, str] = {}
        for spec in symbol_specs:
            broker, _, ticker = spec.partition('=')
            if not broker.strip() or not ticker.strip():
                raise ImportFailure(f'invalid symbol map entry: {spec!r}')
            symbol_map[broker.strip()] = ticker.strip()
        return cls(field_map, symbol_map)

    def _value(self, row: Dict[str, str], canonical: str, row_number: int, path: Path) -> str:
        raw = row.get(self.field_map[canonical], '')
        if not str(raw).strip():
            raise ImportFailure(f'{path}: row {row_number}: empty {canonical}')
        return str(raw).strip()

    def _optional(self, row: Dict[str, str], name: str) -> str:
        column = self.field_map.get(name)
        return (row.get(column) or '').strip() if column else ''

    def parse(self, path: Path, account: str) -> List[BrokerEvent]:
        try:
            handle = path.open(newline='', encoding='utf-8')
        except FileNotFoundError as exc:
            raise ImportFailure(f'missing statement file: {path}') from exc
        with handle:
            reader = csv.DictReader(handle)
            columns = set(reader.fieldnames or [])
            absent = [
                self.field_map[name]
                for name in REQUIRED_CSV_FIELDS
                if self.field_map[name] not in columns
            ]
            for name in self.OPTIONAL:
                if name in self.field_map and self.field_map[name] not in columns:
                    absent.append(self.field_map[name])
            if absent:
                raise ImportFailure(f'{path}: missing columns: {", ".join(absent)}')
            events = []
            for row_number, row in enumerate(reader, 2):
                ticker = self._value(row, 'ticker', row_number, path).upper()
                events.append(
                    BrokerEvent(
                        account=account,
                        source_id=self._value(row, 'source_id', row_number, path),
                        trade_date=date.fromisoformat(self._value(row, 'date', row_number, path)),
                        ticker=self.symbol_map.get(ticker, ticker),
                        side=self._value(row, 'side', row_number, path).upper(),
                        quantity=Decimal(self._value(row, 'quantity', row_number, path)),
                        price=Decimal(self._value(row, 'price', row_number, path)),
                        currency=(self._optional(row, 'currency') or 'USD').upper(),
                        fee=(Decimal(charge) if (charge := self._optional(row, 'fee')) else None),
                        settle_date=(
                            date.fromisoformat(row[self.field_map['settle_date']].strip())
                            if 'settle_date' in self.field_map
                            and row.get(self.field_map['settle_date'], '').strip()
                            else None
                        ),
                        lot_allocations=(
                            self._lot_allocations(account, row)
                            if 'lot_allocations' in self.field_map
                            else None
                        ),
                        cashflow_type=self._optional(row, 'cashflow_type') or None,
                        reinvestment_ex_date=self._optional(row, 'reinvestment_ex_date'),
                        reinvestment_amount=self._optional(row, 'reinvestment_amount'),
                        decision_id=self._optional(row, 'decision_id') or None,
                        lot_id=(
                            row.get(self.field_map.get('lot_id', ''), '').strip() or None
                            if 'lot_id' in self.field_map
                            else None
                        ),
                    )
                )
        return events

    def _lot_allocations(self, account: str, row: Dict[str, str]) -> Optional[str]:
        raw = row.get(self.field_map.get('lot_allocations', ''), '').strip()
        if not raw:
            return None
        # Entries are broker_lot_ref:quantity; translate refs pseudonymously.
        entries = []
        for entry in raw.split(';'):
            ref, _, quantity = entry.partition(':')
            if not ref.strip() or not quantity.strip():
                raise ImportFailure(f'invalid lot allocation entry: {entry!r}')
            entries.append(f'{pseudonymous_lot_id(account, ref.strip())}:{quantity.strip()}')
        return ';'.join(entries)


class IbkrFlexAdapter:
    """IBKR Flex XML trade report adapter (assetClass STOCK only)."""

    def parse_actions(self, path: Path, account: str) -> List[CorporateActionEvent]:
        """Parse the Flex CorporateActions section (WO-P5h).

        The source id is a deterministic digest of the action's own fields,
        so re-importing the same statement is a dedupe no-op without any
        account identifier reaching the receipt index.
        """
        try:
            content = path.read_text(encoding='utf-8')
        except FileNotFoundError as exc:
            raise ImportFailure(f'missing statement file: {path}') from exc
        _reject_dtd(content, path)
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise ImportFailure(f'{path}: invalid Flex XML: {exc}') from exc
        actions: List[CorporateActionEvent] = []
        for element in root.iter():
            if _strip_namespace(element.tag) == 'CORPORATEACTION':
                actions.append(self._action(element, account, path))
        return actions

    def _action(self, element: ET.Element, account: str, path: Path) -> CorporateActionEvent:
        raw_type = (element.get('type') or '').upper()
        if 'SPLIT' in raw_type:
            kind = 'split'
        elif 'DIVIDEND' in raw_type:
            kind = 'dividend'
        else:
            raise ImportFailure(f'{path}: unsupported action type {raw_type!r}')
        stamp = element.get('date') or ''
        try:
            ex_date = date(int(stamp[0:4]), int(stamp[4:6]), int(stamp[6:8]))
        except (ValueError, IndexError) as exc:
            raise ImportFailure(f'{path}: invalid action date {stamp!r}') from exc
        description = element.get('description') or ''
        source_id = (
            'ca-'
            + hashlib.sha256(
                f'{account}\x1f{element.get("symbol")}\x1f{stamp}\x1f{raw_type}'
                f'\x1f{description}'.encode('utf-8')
            ).hexdigest()[:12]
        )
        return CorporateActionEvent(
            account=account,
            source_id=source_id,
            ex_date=ex_date,
            ticker=(element.get('symbol') or '').strip().upper(),
            kind=kind,
            ratio=self._split_ratio(description, path) if kind == 'split' else None,
            description=description,
        )

    @staticmethod
    def _split_ratio(description: str, path: Path) -> str:
        match = re.search(r'(\d+(?:\.\d+)?)\s*(?:for|:)\s*(\d+(?:\.\d+)?)', description)
        if not match:
            raise ImportFailure(f'{path}: cannot determine split ratio from {description!r}')
        left = Decimal(match.group(1)).normalize()
        right = Decimal(match.group(2)).normalize()
        return f'{format(left, "f")}:{format(right, "f")}'

    def parse(self, path: Path, account: str) -> List[BrokerEvent]:
        try:
            content = path.read_text(encoding='utf-8')
        except FileNotFoundError as exc:
            raise ImportFailure(f'missing statement file: {path}') from exc
        _reject_dtd(content, path)
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise ImportFailure(f'{path}: invalid Flex XML: {exc}') from exc
        events: List[BrokerEvent] = []
        for trade in root.iter():
            if _strip_namespace(trade.tag) != 'TRADE':
                continue
            events.append(self._event(trade, account, path))
        if not events:
            raise ImportFailure(f'{path}: no Trade rows found')
        return events

    def _event(self, trade: ET.Element, account: str, path: Path) -> BrokerEvent:
        asset_class = (trade.get('assetClass') or 'STOCK').upper()
        if asset_class != 'STOCK':
            raise ImportFailure(
                f'{path}: unsupported assetClass {asset_class!r} ' f'for {trade.get("symbol")!r}'
            )
        trade_id = trade.get('tradeID') or ''
        if not trade_id:
            raise ImportFailure(f'{path}: Trade row without tradeID')
        quantity = Decimal(trade.get('quantity') or '0')
        if quantity <= 0:
            raise ImportFailure(f'{path}: trade {trade_id}: quantity must be positive')
        date_time = trade.get('dateTime') or ''
        trade_date = self._flex_date(date_time, path, trade_id)
        settle = trade.get('settleDateTarget') or ''
        return BrokerEvent(
            account=account,
            source_id=trade_id,
            trade_date=trade_date,
            ticker=(trade.get('symbol') or '').strip().upper(),
            side=(trade.get('buySell') or '').strip().upper(),
            quantity=quantity,
            price=Decimal(trade.get('price') or '0'),
            currency=(trade.get('currency') or 'USD').strip().upper(),
            fee=Decimal(charge) if (charge := trade.get('commission')) else None,
            settle_date=(
                date(int(settle[0:4]), int(settle[4:6]), int(settle[6:8]))
                if len(settle) >= 8
                else None
            ),
        )

    @staticmethod
    def _flex_date(raw: str, path: Path, trade_id: str) -> date:
        stamp = raw.split(';', 1)[0].split('-', 1)[0]
        try:
            return date(int(stamp[0:4]), int(stamp[4:6]), int(stamp[6:8]))
        except (ValueError, IndexError) as exc:
            raise ImportFailure(f'{path}: trade {trade_id}: invalid dateTime {raw!r}') from exc


class Ofx2Adapter:
    """OFX 2.x (XML) investment-transaction adapter; OFX 1.x is rejected."""

    BUY_TAGS = ('BUYSTOCK', 'BUYMF', 'BUYOPT', 'BUYDEBT', 'BUYOTHER')
    SELL_TAGS = ('SELLSTOCK', 'SELLMF', 'SELLOPT', 'SELLDEBT', 'SELLOTHER')

    def parse(self, path: Path, account: str) -> List[BrokerEvent]:
        try:
            content = path.read_text(encoding='utf-8')
        except FileNotFoundError as exc:
            raise ImportFailure(f'missing statement file: {path}') from exc
        _reject_dtd(content, path)
        head = content[:300].upper()
        if 'OFXHEADER' in head or '<?OFX' in head:
            raise ImportFailure(f'{path}: OFX 1.x / SGML statements are not supported')
        if not content.lstrip().startswith('<?xml'):
            raise ImportFailure(f'{path}: not XML; OFX 1.x / SGML statements are not supported')
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            raise ImportFailure(f'{path}: invalid OFX XML: {exc}') from exc
        if _strip_namespace(root.tag) != 'OFX':
            raise ImportFailure(f'{path}: not an OFX document')
        events: List[BrokerEvent] = []
        for wrapper in root.iter():
            tag = _strip_namespace(wrapper.tag)
            if tag == 'REINVEST':
                # The OFX trade/settlement dates cannot establish an ex-date.
                raise ImportFailure(
                    f'{path}: REINVEST requires a verified ticker, ex-date and principal. '
                    'Use mapped CSV with reinvestment_ex_date and reinvestment_amount.'
                )
            if tag not in ('INVBUY', 'INVSELL'):
                continue
            events.append(self._event(wrapper, account, path))
        if not events:
            raise ImportFailure(f'{path}: no INVBUY/INVSELL transactions found')
        return events

    def _event(self, wrapper: ET.Element, account: str, path: Path) -> BrokerEvent:
        side = 'BUY' if _strip_namespace(wrapper.tag) == 'INVBUY' else 'SELL'
        detail: Optional[ET.Element] = None
        for child in wrapper:
            tag = _strip_namespace(child.tag)
            if tag in (self.BUY_TAGS if side == 'BUY' else self.SELL_TAGS):
                detail = child
                break
        if detail is None:
            raise ImportFailure(f'{path}: {wrapper.tag} without transaction detail')
        invtran = _children(detail, 'INVTRAN')
        if not invtran:
            raise ImportFailure(f'{path}: transaction without INVTRAN block')
        fit_id = _child_text(invtran[0], 'FITID')
        if not fit_id:
            raise ImportFailure(f'{path}: transaction without FITID')
        units = abs(Decimal(_child_text(detail, 'UNITS') or '0'))
        if units <= 0:
            raise ImportFailure(f'{path}: {fit_id}: UNITS must be non-zero')
        currency = (
            _child_text(detail, 'CURSYM') or _child_text(wrapper, 'CURSYM') or 'USD'
        ).upper()
        return BrokerEvent(
            account=account,
            source_id=fit_id,
            trade_date=self._ofx_date(_child_text(invtran[0], 'DTTRADE') or '', path, fit_id),
            ticker=(self._ticker(detail) or '').upper(),
            side=side,
            quantity=units,
            price=Decimal(_child_text(detail, 'UNITPRICE') or '0'),
            currency=currency,
            fee=Decimal(charge) if (charge := _child_text(detail, 'COMMISSION')) else None,
            settle_date=(
                self._ofx_date(settle, path, fit_id)
                if (settle := _child_text(invtran[0], 'DTSETTLE'))
                else None
            ),
        )

    @staticmethod
    def _ticker(detail: ET.Element) -> Optional[str]:
        ticker = _child_text(detail, 'TICKER')
        if ticker:
            return ticker
        for secid in _children(detail, 'SECID'):
            unique_id = _child_text(secid, 'UNIQUEID')
            if unique_id:
                return unique_id
        return None

    @staticmethod
    def _ofx_date(raw: str, path: Path, fit_id: str) -> date:
        stamp = raw.strip()
        try:
            return date(int(stamp[0:4]), int(stamp[4:6]), int(stamp[6:8]))
        except (ValueError, IndexError) as exc:
            raise ImportFailure(f'{path}: {fit_id}: invalid OFX date {raw!r}') from exc


ADAPTERS: Dict[str, Adapter] = {
    'ibkr-flex': IbkrFlexAdapter(),
    'ofx2': Ofx2Adapter(),
}


def configured_adapter(
    name: str, field_map_specs: List[str], symbol_map_specs: List[str]
) -> Adapter:
    """Resolve an adapter, applying CLI configuration where the format needs it."""
    if name == 'csv':
        return MappedCsvAdapter.from_spec(field_map_specs, symbol_map_specs)
    return ADAPTERS[name]


def parse_symbol_map(specs: List[str]) -> Dict[str, str]:
    """Shared symbol-map parsing for adapters that need it at import time."""
    mapping: Dict[str, str] = {}
    for spec in specs:
        broker, _, ticker = spec.partition('=')
        if not broker.strip() or not ticker.strip():
            raise ImportFailure(f'invalid symbol map entry: {spec!r}')
        mapping[broker.strip().upper()] = ticker.strip().upper()
    return mapping
