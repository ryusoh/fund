"""Tests for the broker statement adapters (WO-P5g).

All statements are synthetic fixtures covering execution-vs-settlement dates,
fees, fractional quantities, symbol and pseudonymous lot mapping, DTD/entity
rejection, malformed rows, and OFX 1.x / ambiguous CSV fail-closed behavior.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from scripts.portfolio import broker_adapters
from scripts.portfolio.broker_adapters import (
    IbkrFlexAdapter,
    MappedCsvAdapter,
    Ofx2Adapter,
    pseudonymous_lot_id,
)
from scripts.portfolio.import_broker_trades import ImportFailure

ACCOUNT = 'schwab'


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return path


FIELD_MAP = 'date=TradeDate,ticker=Symbol,side=Side,quantity=Qty,price=Price,source_id=ExecId'


class TestMappedCsvAdapter:
    def test_happy_path_with_symbol_fee_and_lot_mapping(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'trades.csv',
            'TradeDate,Symbol,Side,Qty,Price,ExecId,Commission\n'
            '2026-07-01,BRK/B,Buy,1.5,450.10,e1,1.25\n',
        )
        adapter = MappedCsvAdapter.from_spec(
            [FIELD_MAP + ',fee=Commission,lot_ref=ExecId'], ['BRK/B=BRKB']
        )
        event = adapter.parse(statement, ACCOUNT)[0]
        assert event.ticker == 'BRKB'
        assert event.quantity == Decimal('1.5')
        assert event.fee == Decimal('1.25')
        assert event.trade_date == date(2026, 7, 1)

    def test_lot_references_become_pseudonymous_hashes(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'trades.csv',
            'TradeDate,Symbol,Side,Qty,Price,ExecId,Lots\n'
            '2026-07-02,XYZ,Sell,2,100.00,s1,ACCT-123-LOT-A:1;ACCT-123-LOT-B:1\n',
        )
        adapter = MappedCsvAdapter.from_spec([FIELD_MAP + ',lot_allocations=Lots'], [])
        event = adapter.parse(statement, ACCOUNT)[0]
        allocations = event.lot_allocations or ''
        first, _, second = allocations.partition(';')
        assert first.split(':')[0] == pseudonymous_lot_id(ACCOUNT, 'ACCT-123-LOT-A')
        assert second.split(':')[0] == pseudonymous_lot_id(ACCOUNT, 'ACCT-123-LOT-B')
        assert 'ACCT-123' not in allocations

    def test_missing_required_mapping_fails_closed(self) -> None:
        with pytest.raises(ImportFailure, match='missing required fields'):
            MappedCsvAdapter.from_spec(['date=TradeDate'], [])

    def test_malformed_row_fails_closed(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'trades.csv',
            'TradeDate,Symbol,Side,Qty,Price,ExecId\n2026-07-01,XYZ,Buy,,100,e2\n',
        )
        adapter = MappedCsvAdapter.from_spec([FIELD_MAP], [])
        with pytest.raises(ImportFailure, match='row 2'):
            adapter.parse(statement, ACCOUNT)

    def test_missing_column_fails_closed(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'trades.csv',
            'TradeDate,Symbol,Side,Qty,ExecId\n2026-07-01,XYZ,Buy,1,e3\n',
        )
        adapter = MappedCsvAdapter.from_spec([FIELD_MAP], [])
        with pytest.raises(ImportFailure, match='missing columns'):
            adapter.parse(statement, ACCOUNT)


FLEX_STATEMENT = """<?xml version="1.0" encoding="UTF-8"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U123" fromDate="20260701" toDate="20260731">
      <Trades>
        <Trade assetClass="STOCK" currency="USD" symbol="XYZ" dateTime="20260701;093000"
               buySell="BUY" quantity="3" price="100.5" commission="1.00"
               tradeID="t100" settleDateTarget="20260703"/>
        <Trade assetClass="STOCK" currency="USD" symbol="XYZ" dateTime="20260705;100000"
               buySell="SELL" quantity="0.5" price="110" commission="0.50"
               tradeID="t101" settleDateTarget="20260707"/>
      </Trades>
      <Positions>
        <Position symbol="XYZ" position="2.5" markPrice="105"/>
      </Positions>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>
"""


class TestIbkrFlexAdapter:
    def test_trades_parse_with_execution_and_settlement_dates(self, tmp_path: Path) -> None:
        statement = _write(tmp_path, 'flex.xml', FLEX_STATEMENT)
        events = IbkrFlexAdapter().parse(statement, ACCOUNT)
        assert [event.source_id for event in events] == ['t100', 't101']
        buy, sell = events
        assert buy.trade_date == date(2026, 7, 1)
        assert buy.settle_date == date(2026, 7, 3)
        assert buy.fee == Decimal('1.00')
        assert sell.quantity == Decimal('0.5')
        assert sell.settle_date == date(2026, 7, 7)
        # The post-activation position snapshot section is never parsed.
        assert len(events) == 2

    def test_dtd_rejected(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'flex.xml',
            '<!DOCTYPE FlexQueryResponse [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            + FLEX_STATEMENT,
        )
        with pytest.raises(ImportFailure, match='DTD/entity'):
            IbkrFlexAdapter().parse(statement, ACCOUNT)

    def test_non_stock_asset_class_fails_closed(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'flex.xml',
            FLEX_STATEMENT.replace('assetClass="STOCK"', 'assetClass="CASH"'),
        )
        with pytest.raises(ImportFailure, match='assetClass'):
            IbkrFlexAdapter().parse(statement, ACCOUNT)

    def test_missing_trade_id_fails_closed(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'flex.xml',
            FLEX_STATEMENT.replace('tradeID="t100"', ''),
        )
        with pytest.raises(ImportFailure, match='tradeID'):
            IbkrFlexAdapter().parse(statement, ACCOUNT)


OFX_STATEMENT = """<?xml version="1.0" encoding="UTF-8"?>
<OFX>
  <INVSTMTMSGSRSV1>
    <INVSTMTTRNRS>
      <INVTRANLIST>
        <INVBUY>
          <BUYSTOCK>
            <SECID><UNIQUEID>78462F10</UNIQUEID><UNIQUEIDTYPE>CUSIP</UNIQUEIDTYPE></SECID>
            <UNITS>2.25</UNITS>
            <UNITPRICE>95.50</UNITPRICE>
            <COMMISSION>0.75</COMMISSION>
            <CURRENCY><CURSYM>USD</CURSYM></CURRENCY>
            <INVTRAN>
              <FITID>ofx1</FITID>
              <DTTRADE>20260701120000</DTTRADE>
              <DTSETTLE>20260703</DTSETTLE>
            </INVTRAN>
          </BUYSTOCK>
        </INVBUY>
        <INVSELL>
          <SELLSTOCK>
            <SECID><UNIQUEID>78462F10</UNIQUEID><UNIQUEIDTYPE>CUSIP</UNIQUEIDTYPE></SECID>
            <UNITS>1.0</UNITS>
            <UNITPRICE>101.00</UNITPRICE>
            <COMMISSION>1.00</COMMISSION>
            <INVTRAN>
              <FITID>ofx2</FITID>
              <DTTRADE>20260710120000</DTTRADE>
              <DTSETTLE>20260712</DTSETTLE>
            </INVTRAN>
          </SELLSTOCK>
        </INVSELL>
      </INVTRANLIST>
    </INVSTMTTRNRS>
  </INVSTMTMSGSRSV1>
</OFX>
"""


class TestOfx2Adapter:
    def test_buy_and_sell_parse_with_dates_and_fees(self, tmp_path: Path) -> None:
        statement = _write(tmp_path, 'stmt.ofx', OFX_STATEMENT)
        events = Ofx2Adapter().parse(statement, ACCOUNT)
        assert [event.source_id for event in events] == ['ofx1', 'ofx2']
        buy, sell = events
        assert buy.side == 'BUY'
        assert buy.quantity == Decimal('2.25')
        assert buy.fee == Decimal('0.75')
        assert buy.trade_date == date(2026, 7, 1)
        assert buy.settle_date == date(2026, 7, 3)
        assert sell.side == 'SELL'
        assert sell.trade_date == date(2026, 7, 10)
        assert sell.settle_date == date(2026, 7, 12)
        assert sell.ticker == '78462F10'  # falls back to SECID UNIQUEID

    def test_ofx_1x_sgml_rejected(self, tmp_path: Path) -> None:
        sgml = 'OFXHEADER:100\nDATA:OFXSGML\n\n<OFX><SIGNONMSGSRSV1></OFX>'
        statement = _write(tmp_path, 'stmt.ofx', sgml)
        with pytest.raises(ImportFailure, match='OFX 1.x'):
            Ofx2Adapter().parse(statement, ACCOUNT)

    def test_doctype_rejected(self, tmp_path: Path) -> None:
        statement = _write(
            tmp_path,
            'stmt.ofx',
            '<?xml version="1.0"?>\n'
            '<!DOCTYPE OFX [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>\n'
            + OFX_STATEMENT.split('\n', 1)[1],
        )
        with pytest.raises(ImportFailure, match='DTD/entity'):
            Ofx2Adapter().parse(statement, ACCOUNT)

    def test_malformed_xml_rejected(self, tmp_path: Path) -> None:
        statement = _write(tmp_path, 'stmt.ofx', '<?xml version="1.0"?><OFX><unclosed')
        with pytest.raises(ImportFailure, match='invalid OFX XML'):
            Ofx2Adapter().parse(statement, ACCOUNT)


class TestAdapterRegistration:
    def test_configured_adapter_resolves_csv(self) -> None:
        adapter = broker_adapters.configured_adapter('csv', [FIELD_MAP], ['XYZ=XYZ'])
        assert isinstance(adapter, MappedCsvAdapter)

    def test_unknown_adapter_raises(self) -> None:
        with pytest.raises(KeyError):
            broker_adapters.configured_adapter('nope', [], [])


@pytest.mark.parametrize(
    'details',
    [
        '<TICKER>ABC</TICKER>',
        '<TICKER>ABC</TICKER><TOTAL>-4.97</TOTAL><COMMISSION>0.01</COMMISSION>',
        '<SECID><UNIQUEID>123456</UNIQUEID></SECID><TOTAL>5.00</TOTAL>',
        '<TICKER>ABC</TICKER><CURRENCY><CURSYM>EUR</CURSYM></CURRENCY>',
    ],
)
def test_ofx_reinvestment_without_verified_ex_date_stops_mixed_statement(tmp_path, details):
    reinvest = f"""<REINVEST><INVTRAN><FITID>re1</FITID><DTTRADE>20260701</DTTRADE></INVTRAN>
        {details}<UNITS>0.2</UNITS><UNITPRICE>25</UNITPRICE></REINVEST>"""
    body = OFX_STATEMENT.replace('</OFX>', reinvest + '</OFX>')
    with pytest.raises(ImportFailure, match='REINVEST.*ex-date'):
        Ofx2Adapter().parse(_write(tmp_path, 'mixed.ofx', body), ACCOUNT)
