"""Tests for read-only tax-lot replay and holdings comparison."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import pytest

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
    )


def _replay(
    transactions: Iterable[reconcile.Transaction],
    splits: Optional[Dict[str, List[reconcile.Split]]] = None,
) -> Dict[str, reconcile.Position]:
    return reconcile.replay_lots(transactions, splits or {})


def _split(day: str, ratio: str) -> reconcile.Split:
    return reconcile.Split(
        split_date=date.fromisoformat(day), factor=reconcile.parse_split_ratio(ratio), ratio=ratio
    )


def test_explicit_partial_lot_sell_updates_average() -> None:
    positions = _replay(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'BUY', '10', '20', lot_id='lot_b'),
            _transaction(3, '2026-01-03', 'SELL', '5', '30', lot_allocations='lot_a:5'),
        ]
    )

    position = positions['XYZ']
    assert position.shares == Decimal('15')
    assert position.total_cost == Decimal('250')
    assert position.average_price == Decimal('250') / Decimal('15')
    assert position.cost_quality == 'EXACT'
    assert position.lots['lot_a'].quantity == Decimal('5')
    assert position.lots['lot_a'].total_cost == Decimal('50')
    assert position.lots['lot_b'].quantity == Decimal('10')
    assert position.lots['lot_b'].total_cost == Decimal('200')


def test_repeated_identical_buys_get_distinct_stable_lots() -> None:
    transactions = [
        _transaction(1, '2026-01-01', 'BUY', '1', '10'),
        _transaction(2, '2026-01-02', 'BUY', '1', '10'),
    ]
    lots = list(_replay(transactions)['XYZ'].lots)
    assert len(lots) == 2
    assert len(set(lots)) == 2
    assert all(lot_id.startswith('lot_') for lot_id in lots)

    allocations = ';'.join(f'{lot_id}:1' for lot_id in lots)
    final = _replay(
        [
            *transactions,
            _transaction(3, '2026-01-03', 'SELL', '2', '12', lot_allocations=allocations),
        ]
    )
    position = final['XYZ']
    assert position.shares == 0
    assert position.total_cost == 0
    assert position.average_price is None
    assert position.cost_quality == 'EXACT'


def test_same_day_row_order_controls_explicit_lot_selection() -> None:
    positions = _replay(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-01', 'BUY', '1', '20', lot_id='lot_b'),
            _transaction(3, '2026-01-01', 'SELL', '1', '25', lot_allocations='lot_a:1'),
        ]
    )

    position = positions['XYZ']
    assert 'lot_a' not in position.lots
    assert position.lots['lot_b'].total_cost == Decimal('20')
    assert position.average_price == Decimal('20')


def test_split_applies_only_to_lots_open_before_boundary_date() -> None:
    positions = _replay(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '100', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'BUY', '1', '25', lot_id='lot_b'),
        ],
        {'XYZ': [_split('2026-01-02', '2:1')]},
    )

    position = positions['XYZ']
    assert position.shares == Decimal('3')
    assert position.total_cost == Decimal('125')
    assert position.average_price == Decimal('125') / Decimal('3')
    assert position.lots['lot_a'].quantity == Decimal('2')
    assert position.lots['lot_b'].quantity == Decimal('1')


def test_reverse_split_preserves_total_cost() -> None:
    positions = _replay(
        [_transaction(1, '2026-01-01', 'BUY', '4', '20', lot_id='lot_a')],
        {'XYZ': [_split('2026-01-02', '1:2')]},
    )

    position = positions['XYZ']
    assert position.shares == Decimal('2')
    assert position.total_cost == Decimal('80')
    assert position.average_price == Decimal('40')


def test_unallocated_legacy_sale_uses_deterministic_pro_rata_estimate() -> None:
    positions = _replay(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'BUY', '10', '20', lot_id='lot_b'),
            _transaction(3, '2026-01-03', 'SELL', '10', '15'),
        ]
    )

    position = positions['XYZ']
    assert position.shares == Decimal('10')
    assert position.total_cost == Decimal('150')
    assert position.average_price == Decimal('15')
    assert position.cost_quality == 'ESTIMATED'
    assert position.lots['lot_a'].quantity == Decimal('5')
    assert position.lots['lot_b'].quantity == Decimal('5')
    assert position.lots['lot_a'].unit_cost == Decimal('10')
    assert position.lots['lot_b'].unit_cost == Decimal('20')


def test_exact_cover_sale_survives_prorata_rounding_dust() -> None:
    with localcontext() as context:
        context.prec = reconcile.REPLAY_DECIMAL_PRECISION
        remaining = Decimal('3')
        transactions = [
            _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'BUY', '1', '20', lot_id='lot_b'),
            _transaction(3, '2026-01-03', 'BUY', '1', '30', lot_id='lot_c'),
        ]
        for row in range(4, 104):
            quantity = remaining / Decimal('7')
            transactions.append(_transaction(row, '2026-02-01', 'SELL', str(quantity), '12'))
            remaining -= quantity
        transactions.append(_transaction(104, '2026-02-02', 'SELL', str(remaining), '12'))
        position = _replay(transactions)['XYZ']

    assert abs(position.shares) <= reconcile.POSITION_DUST_SHARES
    assert position.cost_quality == 'ESTIMATED'


def test_lot_allocation_must_fully_cover_sold_quantity() -> None:
    with pytest.raises(reconcile.LotReplayError, match='must sum to sold quantity'):
        _replay(
            [
                _transaction(1, '2026-01-01', 'BUY', '10', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'SELL', '2', '12', lot_allocations='lot_a:1'),
            ]
        )


def test_explicit_lot_sale_cannot_oversell_a_lot() -> None:
    with pytest.raises(reconcile.LotReplayError, match='oversells lot'):
        _replay(
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'SELL', '2', '12', lot_allocations='lot_a:2'),
            ]
        )


def test_explicit_lot_sale_rejects_unknown_lot_id() -> None:
    with pytest.raises(reconcile.LotReplayError, match='unknown Lot ID'):
        _replay(
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'SELL', '1', '12', lot_allocations='lot_b:1'),
            ]
        )


def test_duplicate_buy_lot_id_is_rejected() -> None:
    with pytest.raises(reconcile.LotReplayError, match='duplicate Lot ID'):
        _replay(
            [
                _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
                _transaction(2, '2026-01-02', 'BUY', '1', '20', lot_id='lot_a'),
            ]
        )


def test_legacy_sale_without_open_inventory_is_rejected() -> None:
    with pytest.raises(reconcile.LotReplayError, match='exceeds available lot inventory'):
        _replay([_transaction(1, '2026-01-01', 'SELL', '1', '10')])


def test_reconcile_quarantines_oversale_and_continues_read_only_replay() -> None:
    report = reconcile.reconcile(
        [
            _transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a'),
            _transaction(2, '2026-01-02', 'SELL', '2', '12', lot_allocations='lot_a:2'),
            _transaction(3, '2026-01-03', 'BUY', '2', '20', lot_id='lot_b'),
        ],
        {},
        {},
    )

    assert [issue.code for issue in report.issues] == ['LOT_REPLAY_ERROR', 'EXTRA_POSITION']
    assert report.positions['XYZ'].shares == Decimal('3')
    assert report.positions['XYZ'].lots['lot_a'].quantity == Decimal('1')
    assert report.positions['XYZ'].lots['lot_b'].quantity == Decimal('2')


def test_load_transactions_parses_optional_lot_columns_and_normalizes_tickers(
    tmp_path: Path,
) -> None:
    path = tmp_path / 'transactions.csv'
    path.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price,Lot ID,Lot Allocations\n'
        '01/02/2026,Buy,BRK-B,1.5,100,lot_a,\n'
        '01/03/2026,Sell,brk b,0.5,120,,lot_a:0.5\n',
        encoding='utf-8',
    )

    transactions = reconcile.load_transactions(path)
    assert len(transactions) == 2
    assert transactions[0].security == 'BRKB'
    assert transactions[0].lot_id == 'lot_a'
    assert transactions[1].security == 'BRKB'
    assert transactions[1].lot_allocations == 'lot_a:0.5'


def test_load_transactions_rejects_invalid_rows(tmp_path: Path) -> None:
    path = tmp_path / 'transactions.csv'
    path.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price\n' 'not-a-date,Buy,XYZ,1,10\n',
        encoding='utf-8',
    )
    with pytest.raises(reconcile.LotReplayError, match='invalid Trade Date'):
        reconcile.load_transactions(path)


def test_load_splits_parses_and_sorts_ratios(tmp_path: Path) -> None:
    path = tmp_path / 'splits.csv'
    path.write_text(
        'Symbol,Split Date,Split Ratio,Split Multiplier,Notes\n'
        'XYZ,2026-01-03,1:2,0.5,reverse\n'
        'XYZ,2026-01-02,2:1,2.0,forward\n',
        encoding='utf-8',
    )

    splits = reconcile.load_splits(path)
    assert [split.ratio for split in splits['XYZ']] == ['2:1', '1:2']
    assert splits['XYZ'][0].factor == 2
    assert splits['XYZ'][1].factor == Decimal('0.5')


@pytest.mark.parametrize('ratio', ['2', 'x:2', '2:0', '-2:1'])
def test_parse_split_ratio_rejects_invalid_values(ratio: str) -> None:
    with pytest.raises(reconcile.LotReplayError):
        reconcile.parse_split_ratio(ratio)


def test_compare_accepts_active_position_within_share_tolerance() -> None:
    positions = {'XYZ': reconcile.Position(shares=Decimal('10'), total_cost=Decimal('1000'))}
    holdings = {
        'XYZ': {
            'shares': Decimal('10.00005'),
            'average_price': Decimal('100'),
        }
    }
    assert reconcile.compare_holdings(positions, holdings) == []


def test_compare_reports_average_cost_mismatch() -> None:
    positions = {'XYZ': reconcile.Position(shares=Decimal('10'), total_cost=Decimal('150'))}
    holdings = {'XYZ': {'shares': Decimal('10'), 'average_price': Decimal('100')}}
    issues = reconcile.compare_holdings(positions, holdings)
    assert [issue.code for issue in issues] == ['AVERAGE_COST_MISMATCH']


def test_compare_ignores_closed_dust_but_reports_negative_dust() -> None:
    dust = {'XYZ': reconcile.Position(shares=Decimal('-0.001'))}
    assert reconcile.compare_holdings(dust, {}) == []
    negative = {'XYZ': reconcile.Position(shares=Decimal('-0.02'))}
    assert [issue.code for issue in reconcile.compare_holdings(negative, {})] == [
        'NEGATIVE_POSITION'
    ]


def test_compare_reports_extra_and_missing_positions() -> None:
    extra = reconcile.compare_holdings({'XYZ': reconcile.Position(shares=Decimal('1'))}, {})
    assert [issue.code for issue in extra] == ['EXTRA_POSITION']

    missing = reconcile.compare_holdings(
        {}, {'XYZ': {'shares': Decimal('1'), 'average_price': Decimal('10')}}
    )
    assert [issue.code for issue in missing] == ['MISSING_POSITION']


def test_reconcile_combines_replay_and_comparison_issues() -> None:
    report = reconcile.reconcile(
        [_transaction(1, '2026-01-01', 'BUY', '1', '10')],
        {},
        {'XYZ': {'shares': Decimal('2'), 'average_price': Decimal('10')}},
    )
    assert [issue.code for issue in report.issues] == ['SHARE_MISMATCH']
    assert report.positions['XYZ'].shares == Decimal('1')


def test_report_json_and_text_rendering() -> None:
    report = reconcile.reconcile(
        [_transaction(1, '2026-01-01', 'BUY', '1', '10', lot_id='lot_a')],
        {},
        {'XYZ': {'shares': Decimal('1'), 'average_price': Decimal('10')}},
    )
    rendered = reconcile.render_text(report)
    assert 'XYZ' in rendered
    assert 'cost_quality: EXACT' in rendered
    assert 'No reconciliation issues.' in rendered

    payload = json.loads(json.dumps(report.to_dict()))
    assert payload['positions']['XYZ']['lots']['lot_a']['quantity'] == '1'
    assert payload['positions']['XYZ']['total_cost'] == '10'


def test_render_text_summary_omits_closed_and_dust_positions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    holdings = tmp_path / 'holdings.json'
    transactions.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price\n'
        '01/01/2026,Buy,ACTIVE,2,10\n'
        '01/01/2026,Buy,CLOSED,1,10\n'
        '01/02/2026,Sell,CLOSED,1,12\n'
        '01/01/2026,Buy,DUST,1,10\n'
        '01/02/2026,Sell,DUST,1.0005,10\n',
        encoding='utf-8',
    )
    splits.write_text('Symbol,Split Date,Split Ratio\n', encoding='utf-8')
    holdings.write_text(
        json.dumps({'ACTIVE': {'shares': '2', 'average_price': '10'}}),
        encoding='utf-8',
    )

    exit_code = reconcile.main(
        [
            '--transactions',
            str(transactions),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings),
            '--summary',
        ]
    )
    assert exit_code == 0
    out = capsys.readouterr().out
    assert 'ACTIVE:' in out
    assert 'CLOSED:' not in out
    assert 'DUST:' not in out
    assert 'Closed/dust positions omitted: 2' in out
    assert 'No reconciliation issues.' in out


def test_cli_json_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    holdings = tmp_path / 'holdings.json'
    transactions.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price,Lot ID\n'
        '01/01/2026,Buy,XYZ,1,10,lot_a\n',
        encoding='utf-8',
    )
    splits.write_text('Symbol,Split Date,Split Ratio\n', encoding='utf-8')
    holdings.write_text(
        json.dumps({'XYZ': {'shares': '1', 'average_price': '10'}}), encoding='utf-8'
    )

    exit_code = reconcile.main(
        [
            '--transactions',
            str(transactions),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings),
            '--json',
        ]
    )
    assert exit_code == 0
    output = json.loads(capsys.readouterr().out)
    assert output['positions']['XYZ']['cost_quality'] == 'EXACT'
    assert output['issues'] == []


def test_cli_reports_structural_errors_without_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    holdings = tmp_path / 'holdings.json'
    transactions.write_text(
        'Trade Date,Order Type,Security,Quantity,Executed Price\n' '01/01/2026,Buy,XYZ,-1,10\n',
        encoding='utf-8',
    )
    splits.write_text('Symbol,Split Date,Split Ratio\n', encoding='utf-8')
    holdings.write_text('{}', encoding='utf-8')

    exit_code = reconcile.main(
        [
            '--transactions',
            str(transactions),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings),
        ]
    )
    assert exit_code == 2
    captured = capsys.readouterr()
    assert 'Quantity must be positive' in captured.err


LEDGER_HEADER = 'Trade Date,Order Type,Security,Quantity,Executed Price\n'
SPLITS_HEADER = 'Symbol,Split Date,Split Ratio\n'


def _write_ledger(path: Path, rows: str) -> None:
    path.write_text(LEDGER_HEADER + rows, encoding='utf-8')


def _write_splits(path: Path, rows: str = '') -> None:
    path.write_text(SPLITS_HEADER + rows, encoding='utf-8')


def test_stable_lot_id_matches_replay_generated_ids() -> None:
    positions = _replay([_transaction(1, '2026-01-01', 'BUY', '10', '10')])
    replayed_id = next(iter(positions['XYZ'].lots))

    direct_id = reconcile.stable_lot_id('2026-01-01', 'XYZ', '10', '10', 0)

    assert direct_id == replayed_id
    assert direct_id.startswith('lot_')
    assert reconcile.stable_lot_id('2026-01-01', 'XYZ', '10', '10', 1) != direct_id


def test_baseline_roundtrip_preserves_anchor(tmp_path: Path) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(transactions, '01/01/2026,Buy,XYZ,10,100\n')
    _write_splits(splits)

    holdings = {'XYZ': {'shares': Decimal('10'), 'average_price': Decimal('100')}}
    baseline = reconcile.create_baseline(holdings, transactions, splits, date(2026, 6, 1))

    assert baseline.lots['XYZ'].quantity == Decimal('10')
    assert baseline.lots['XYZ'].total_cost == Decimal('1000')
    assert baseline.transactions.row_count == 1

    baseline_path = tmp_path / 'baseline.json'
    reconcile.save_baseline(baseline, baseline_path)
    loaded = reconcile.load_baseline(baseline_path)

    assert loaded == baseline


def test_baseline_stays_valid_after_append_only_growth(tmp_path: Path) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(transactions, '01/01/2026,Buy,XYZ,10,100\n')
    _write_splits(splits)
    baseline = reconcile.create_baseline(
        {'XYZ': {'shares': Decimal('10'), 'average_price': Decimal('100')}},
        transactions,
        splits,
        date(2026, 6, 1),
    )

    with transactions.open('a', encoding='utf-8') as handle:
        handle.write('01/02/2026,Buy,XYZ,5,110\n')

    assert reconcile.validate_baseline(baseline, transactions, splits) == []


def test_baseline_flags_edited_history_as_stale(tmp_path: Path) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(
        transactions,
        '01/01/2026,Buy,XYZ,10,100\n01/02/2026,Buy,XYZ,5,110\n',
    )
    _write_splits(splits)
    baseline = reconcile.create_baseline(
        {'XYZ': {'shares': Decimal('15'), 'average_price': Decimal('100')}},
        transactions,
        splits,
        date(2026, 6, 1),
    )

    _write_ledger(
        transactions,
        '01/01/2026,Buy,XYZ,10,105\n01/02/2026,Buy,XYZ,5,110\n',
    )

    issues = reconcile.validate_baseline(baseline, transactions, splits)
    assert [issue.code for issue in issues] == ['STALE_BASELINE']


def test_baseline_flags_truncated_history_as_stale(tmp_path: Path) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(
        transactions,
        '01/01/2026,Buy,XYZ,10,100\n01/02/2026,Buy,XYZ,5,110\n',
    )
    _write_splits(splits)
    baseline = reconcile.create_baseline(
        {'XYZ': {'shares': Decimal('15'), 'average_price': Decimal('100')}},
        transactions,
        splits,
        date(2026, 6, 1),
    )

    _write_ledger(transactions, '01/01/2026,Buy,XYZ,10,100\n')

    issues = reconcile.validate_baseline(baseline, transactions, splits)
    assert [issue.code for issue in issues] == ['STALE_BASELINE']


def test_load_baseline_rejects_malformed_files(tmp_path: Path) -> None:
    baseline_path = tmp_path / 'baseline.json'
    baseline_path.write_text('{"version": 99}', encoding='utf-8')
    with pytest.raises(reconcile.LotReplayError, match='version'):
        reconcile.load_baseline(baseline_path)

    baseline_path.write_text('not json', encoding='utf-8')
    with pytest.raises(reconcile.LotReplayError, match='JSON'):
        reconcile.load_baseline(baseline_path)


def test_baseline_positions_anchor_single_aggregate_lot(tmp_path: Path) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(transactions, '')
    _write_splits(splits)
    baseline = reconcile.create_baseline(
        {
            'XYZ': {'shares': Decimal('12'), 'average_price': Decimal('50')},
            'ZERO': {'shares': Decimal('3'), 'average_price': Decimal('0')},
        },
        transactions,
        splits,
        date(2026, 6, 1),
    )

    positions = reconcile.baseline_positions(baseline)

    xyz = positions['XYZ']
    assert xyz.shares == Decimal('12')
    assert xyz.total_cost == Decimal('600')
    assert xyz.cost_quality == 'EXACT'
    assert list(xyz.lots) == [reconcile.AGGREGATE_LOT_ID]
    zero = positions['ZERO']
    assert zero.cost_quality == 'INDETERMINATE'


def test_reconcile_anchored_matches_consistent_ledger(tmp_path: Path) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(
        transactions,
        '01/01/2026,Buy,XYZ,10,100\n01/02/2026,Buy,XYZ,10,200\n01/03/2026,Sell,XYZ,5,300\n',
    )
    _write_splits(splits)
    baseline = reconcile.create_baseline(
        {'XYZ': {'shares': Decimal('15'), 'average_price': Decimal('150')}},
        transactions,
        splits,
        date(2026, 6, 1),
    )

    report = reconcile.reconcile_anchored(
        reconcile.load_transactions(transactions),
        reconcile.load_splits(splits),
        baseline,
        transactions,
        splits,
    )

    share_issues = [issue for issue in report.issues if issue.code != 'INDETERMINATE_LEGACY_COST']
    assert share_issues == []
    assert report.positions['XYZ'].cost_quality == 'ESTIMATED'


def test_reconcile_anchored_flags_share_mismatch_and_indeterminate_cost(
    tmp_path: Path,
) -> None:
    transactions = tmp_path / 'transactions.csv'
    splits = tmp_path / 'splits.csv'
    _write_ledger(transactions, '01/01/2026,Buy,XYZ,10,100\n')
    _write_splits(splits)
    baseline = reconcile.create_baseline(
        {
            'XYZ': {'shares': Decimal('12'), 'average_price': Decimal('100')},
            'ZERO': {'shares': Decimal('3'), 'average_price': Decimal('0')},
        },
        transactions,
        splits,
        date(2026, 6, 1),
    )

    report = reconcile.reconcile_anchored(
        reconcile.load_transactions(transactions),
        reconcile.load_splits(splits),
        baseline,
    )

    codes = {issue.code for issue in report.issues}
    assert 'SHARE_MISMATCH' in codes
    assert 'INDETERMINATE_LEGACY_COST' in codes


def test_zero_cost_legacy_sell_marks_cost_indeterminate() -> None:
    positions = _replay(
        [
            _transaction(1, '2026-01-01', 'BUY', '10', '0'),
            _transaction(2, '2026-01-02', 'SELL', '4', '1'),
        ]
    )

    position = positions['XYZ']
    assert position.shares == Decimal('6')
    assert position.total_cost == Decimal('0')
    assert position.cost_quality == 'INDETERMINATE'


def test_a_funded_fractional_position_needs_a_matching_book_entry():
    positions = {"XYZ": reconcile.Position(shares=Decimal("0.001"), total_cost=Decimal("0.01"))}
    book = {"XYZ": {"shares": Decimal("0.001"), "average_price": Decimal("10")}}
    assert reconcile.compare_holdings(positions, book) == []
    assert [i.code for i in reconcile.compare_holdings(positions, {})] == ["EXTRA_POSITION"]
    assert [i.code for i in reconcile.compare_holdings({}, book)] == ["MISSING_POSITION"]
    empty = {"XYZ": {"shares": Decimal("0"), "average_price": Decimal("0")}}
    assert not reconcile.compare_holdings({}, empty)
    assert reconcile.compare_holdings(positions, empty)


@pytest.mark.parametrize("new_quantity", ["0.0005", "1"])
def test_reopening_a_closed_legacy_pool_uses_only_the_new_funding(new_quantity):
    transactions = [
        _transaction(1, "2025-01-09", "BUY", "1", "100", security="COST"),
        _transaction(2, "2025-01-10", "SELL", "1.00074", "100", security="COST"),
    ]
    assert _replay(transactions)["COST"].shares == Decimal("-0.00074")
    transactions.append(_transaction(3, "2025-01-13", "BUY", new_quantity, "200", security="COST"))
    reopened = _replay(transactions)["COST"]
    assert reopened.shares == Decimal(new_quantity)
    assert reopened.average_price == 200
    assert reopened.cost_quality == "EXACT"
    assert len(reopened.lots) == 1


def test_an_existing_positive_fraction_retains_its_cost_on_a_new_purchase():
    p = _replay(
        [
            _transaction(1, "2025-01-09", "BUY", "1", "100"),
            _transaction(2, "2025-01-10", "SELL", "0.9995", "100"),
            _transaction(3, "2025-01-13", "BUY", "0.0005", "200"),
        ]
    )["XYZ"]
    assert p.shares == Decimal(".001") and p.average_price == 150
    assert p.cost_quality == "ESTIMATED"


def test_roundoff_alone_never_promotes_estimated_cost_to_exact():
    lot = reconcile.OpenLot("fraction", Decimal("-1e-48"), Decimal("-1e-46"))
    position = reconcile.Position(cost_quality="ESTIMATED", lots={"fraction": lot})
    reconcile._add_buy_lot(_transaction(2, "2025-01-13", "BUY", "1", "200"), position, 1)
    assert position.cost_quality == "ESTIMATED"
