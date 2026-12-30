"""Tests for the future-transactions broker importer (WO-P5f).

All fixtures are synthetic JSONL statements; no real brokerage files are
involved. State (watermarks, receipts) lives under tmp_path, never in the
real .agents/state tree.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.portfolio import import_broker_trades as importer

LEDGER = 'Trade Date,Order Type,Security,Quantity,Executed Price\n01/01/2026,Buy,XYZ,10,100\n'
WATERMARK = '2026-06-01'


def _repo(tmp_path: Path) -> dict:
    ledger = tmp_path / 'transactions.csv'
    ledger.write_text(LEDGER, encoding='utf-8')
    splits = tmp_path / 'split_history.csv'
    splits.write_text('Symbol,Split Date,Split Ratio\n', encoding='utf-8')
    state = tmp_path / 'state'
    assert (
        importer.main(
            ['activate', '--account', 'schwab', '--date', WATERMARK, '--state-root', str(state)]
        )
        == 0
    )
    return {'ledger': ledger, 'splits': splits, 'state': state}


def _statement(tmp_path: Path, events: list) -> Path:
    path = tmp_path / 'statement.jsonl'
    path.write_text('\n'.join(json.dumps(event) for event in events) + '\n', encoding='utf-8')
    return path


def _buy(source_id: str, trade_date: str, quantity: str = '1', **overrides) -> dict:
    event = {
        'source_id': source_id,
        'trade_date': trade_date,
        'ticker': 'XYZ',
        'side': 'BUY',
        'quantity': quantity,
        'price': '150',
    }
    event.update(overrides)
    return event


def _import_args(repo: dict, statement: Path, *extra: str) -> list:
    return [
        'import',
        '--account',
        'schwab',
        '--file',
        str(statement),
        '--ledger',
        str(repo['ledger']),
        '--splits',
        str(repo['splits']),
        '--state-root',
        str(repo['state']),
        *extra,
    ]


def test_repeated_import_is_a_noop(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo = _repo(tmp_path)
    statement = _statement(tmp_path, [_buy('e1', '2026-07-01')])
    assert importer.main(_import_args(repo, statement, '--apply')) == 0
    first = repo['ledger'].read_text(encoding='utf-8')

    assert importer.main(_import_args(repo, statement, '--apply')) == 0
    assert repo['ledger'].read_text(encoding='utf-8') == first
    assert 'duplicate' in capsys.readouterr().out


def test_boundary_and_pre_activation_rows_are_ignored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    statement = _statement(
        tmp_path,
        [_buy('pre', '2026-05-31'), _buy('boundary', WATERMARK), _buy('post', '2026-06-02')],
    )
    assert importer.main(_import_args(repo, statement, '--apply')) == 0
    ledger = repo['ledger'].read_text(encoding='utf-8')
    assert ledger.count('\n') == 3  # header + seed buy + one candidate
    output = capsys.readouterr().out
    assert output.count('skipped-history') == 2


def test_identical_legitimate_fills_with_distinct_source_ids(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    fill = {'quantity': '2', 'price': '151', 'trade_date': '2026-07-01'}
    statement = _statement(tmp_path, [_buy('f1', **fill), _buy('f2', **fill), _buy('f3', **fill)])
    assert importer.main(_import_args(repo, statement, '--apply')) == 0
    ledger = repo['ledger'].read_text(encoding='utf-8')
    assert ledger.count('07/01/2026,Buy,XYZ,2,151') == 3


def test_ambiguous_duplicate_fails_closed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    statement = _statement(
        tmp_path,
        [_buy('dup', '2026-07-01', quantity='1'), _buy('dup', '2026-07-01', quantity='2')],
    )
    assert importer.main(_import_args(repo, statement, '--apply')) == 2
    assert repo['ledger'].read_text(encoding='utf-8') == LEDGER


def test_missing_lot_allocations_warns_but_applies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    statement = _statement(
        tmp_path,
        [
            _buy('b1', '2026-07-01', quantity='5'),
            _buy('s1', '2026-07-02', quantity='1', side='SELL'),
        ],
    )
    assert importer.main(_import_args(repo, statement, '--apply')) == 0
    output = capsys.readouterr().out
    assert 'needs-allocation' in output
    ledger = repo['ledger'].read_text(encoding='utf-8')
    assert '07/02/2026,Sell,XYZ,1,150' in ledger


def test_unsupported_currency_fails_closed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    statement = _statement(tmp_path, [_buy('fx', '2026-07-01', currency='CAD')])
    assert importer.main(_import_args(repo, statement, '--apply')) == 2
    assert repo['ledger'].read_text(encoding='utf-8') == LEDGER


def test_write_failure_rolls_back_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _repo(tmp_path)
    statement = _statement(tmp_path, [_buy('w1', '2026-07-01')])
    original_replace = importer.os.replace

    def flaky_replace(source: str, target: str) -> None:
        if str(target).endswith('receipts.jsonl'):
            raise OSError('disk full')
        original_replace(source, target)

    monkeypatch.setattr(importer.os, 'replace', flaky_replace)
    assert importer.main(_import_args(repo, statement, '--apply')) == 2
    assert repo['ledger'].read_text(encoding='utf-8') == LEDGER
    assert not (repo['state'] / 'schwab' / 'receipts.jsonl').exists()
    assert not list(tmp_path.glob('*.import-tmp'))


def test_dry_run_is_default_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo(tmp_path)
    statement = _statement(tmp_path, [_buy('d1', '2026-07-01')])
    assert importer.main(_import_args(repo, statement)) == 0
    assert repo['ledger'].read_text(encoding='utf-8') == LEDGER
    assert 'DRY-RUN' in capsys.readouterr().err


def test_import_without_activation_fails(tmp_path: Path) -> None:
    ledger = tmp_path / 'transactions.csv'
    ledger.write_text(LEDGER, encoding='utf-8')
    splits = tmp_path / 'split_history.csv'
    splits.write_text('Symbol,Split Date,Split Ratio\n', encoding='utf-8')
    statement = _statement(tmp_path, [_buy('n1', '2026-07-01')])
    exit_code = importer.main(
        [
            'import',
            '--account',
            'schwab',
            '--file',
            str(statement),
            '--ledger',
            str(ledger),
            '--splits',
            str(splits),
            '--state-root',
            str(tmp_path / 'state'),
            '--apply',
        ]
    )
    assert exit_code == 2
    assert ledger.read_text(encoding='utf-8') == LEDGER


# WO-P5h: post-activation broker corporate actions and observed lots.

SPLITS_HEADER = 'Symbol,Split Date,Split Ratio,Split Multiplier,Notes\n'

FLEX_WITH_ACTIONS = """<?xml version="1.0" encoding="UTF-8"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U123" fromDate="20260701" toDate="20260731">
      <Trades>
        <Trade assetClass="STOCK" currency="USD" symbol="XYZ" dateTime="20260701;093000"
               buySell="BUY" quantity="2" price="100" commission="0"
               tradeID="t200" settleDateTarget="20260703"/>
      </Trades>
      <CorporateActions>
        <CorporateAction date="20260710" symbol="XYZ" type="Split"
                         description="2 for 1" currency="USD" amount="0" quantity="0"/>
        <CorporateAction date="20260715" symbol="XYZ" type="Dividend"
                         description="XYZ Cash Dividend 0.25" currency="USD"
                         amount="0.5" quantity="0"/>
      </CorporateActions>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>
"""


def _repo_with_splits(tmp_path: Path, ledger_text: str = LEDGER) -> dict:
    ledger = tmp_path / 'transactions.csv'
    ledger.write_text(ledger_text, encoding='utf-8')
    splits = tmp_path / 'split_history.csv'
    splits.write_text(SPLITS_HEADER, encoding='utf-8')
    state = tmp_path / 'state'
    assert (
        importer.main(
            [
                'activate',
                '--account',
                'schwab',
                '--date',
                WATERMARK,
                '--state-root',
                str(state),
            ]
        )
        == 0
    )
    return {'ledger': ledger, 'splits': splits, 'state': state}


def _flex_args(repo: dict, statement: Path, *extra: str) -> list:
    return [
        'import',
        '--account',
        'schwab',
        '--adapter',
        'ibkr-flex',
        '--file',
        str(statement),
        '--ledger',
        str(repo['ledger']),
        '--splits',
        str(repo['splits']),
        '--state-root',
        str(repo['state']),
        *extra,
    ]


def test_post_activation_split_applies_and_repeat_is_noop(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo_with_splits(tmp_path)
    statement = _write(tmp_path, 'flex.xml', FLEX_WITH_ACTIONS)
    assert importer.main(_flex_args(repo, statement, '--apply')) == 0
    splits_text = repo['splits'].read_text(encoding='utf-8')
    assert 'XYZ,2026-07-10,2:1,2,' in splits_text
    assert 'ignored-dividend' in capsys.readouterr().out

    assert importer.main(_flex_args(repo, statement, '--apply')) == 0
    assert repo['splits'].read_text(encoding='utf-8') == splits_text
    assert 'duplicate' in capsys.readouterr().out


def test_pre_activation_split_never_rewrites_history(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = _repo_with_splits(tmp_path)
    statement = _write(
        tmp_path,
        'flex.xml',
        FLEX_WITH_ACTIONS.replace('date="20260710"', 'date="20260515"'),
    )
    before = repo['splits'].read_text(encoding='utf-8')
    assert importer.main(_flex_args(repo, statement, '--apply')) == 0
    assert repo['splits'].read_text(encoding='utf-8') == before
    assert 'skipped-history' in capsys.readouterr().out


LEGACY_LEDGER = (
    'Trade Date,Order Type,Security,Quantity,Executed Price,'
    'Fee,Cashflow Type,Lot ID,Lot Allocations\n'
    '01/01/2026,Buy,XYZ,5,100,,,,\n'
    '02/01/2026,Sell,XYZ,1,150,,,,\n'
)


def _write(tmp_path: Path, name: str, content: str) -> Path:
    path = tmp_path / name
    path.write_text(content, encoding='utf-8')
    return path


def test_observed_lots_coexist_with_aggregate_history(
    tmp_path: Path,
) -> None:
    from scripts.portfolio import reconcile_holdings as reconcile

    repo = _repo_with_splits(tmp_path, ledger_text=LEGACY_LEDGER)
    before = reconcile.replay_lots(
        reconcile.load_transactions(repo['ledger']),
        reconcile.load_splits(repo['splits']),
    )['XYZ']
    assert before.shares == reconcile.Decimal('4')
    assert before.total_cost == reconcile.Decimal('400')

    statement = _statement(
        tmp_path,
        [
            _buy('obs1', '2026-07-01', quantity='2', price='200', lot_id='lot_obs1'),
            _buy(
                'obs2',
                '2026-07-02',
                quantity='1',
                price='210',
                side='SELL',
                lot_allocations='lot_obs1:1',
            ),
        ],
    )
    assert importer.main(_import_args(repo, statement, '--apply')) == 0

    after = reconcile.replay_lots(
        reconcile.load_transactions(repo['ledger']),
        reconcile.load_splits(repo['splits']),
    )['XYZ']
    # The anchored legacy aggregate portion is untouched: 4 shares @ 400.
    assert after.shares == reconcile.Decimal('5')
    assert after.total_cost == reconcile.Decimal('600')
    observed = after.lots['lot_obs1']
    assert observed.quantity == reconcile.Decimal('1')
    assert observed.total_cost == reconcile.Decimal('200')
    # The legacy pool lots still hold exactly their prior shares and cost.
    legacy_cost = sum(lot.total_cost for lot_id, lot in after.lots.items() if lot_id != 'lot_obs1')
    legacy_shares = sum(lot.quantity for lot_id, lot in after.lots.items() if lot_id != 'lot_obs1')
    assert legacy_shares == before.shares
    assert legacy_cost == before.total_cost


def test_explicit_broker_decisions_are_unique_prior_and_preserved(tmp_path):
    repo = _repo(tmp_path)
    event = _buy("execution", "2026-07-01", decision_id="review-1")
    statement = _statement(tmp_path, [event, event])
    args = _import_args(repo, statement, "--apply")
    assert importer.main(args) == 2
    assert repo["ledger"].read_text() == LEDGER
    folder = tmp_path / "analysis"
    folder.mkdir()
    (folder / "index.json").write_text('{"tickers":[{"symbol":"XYZ"}]}')
    journal = folder / "XYZ.json"
    claim = dict(decision_id="review-1", action="BUY", date="2026-07-01")
    journal.write_text(json.dumps(dict(symbol="XYZ", decision_journal=[claim])))
    repo['ledger'].write_text(
        LEDGER.replace("Price\n", "Price,Decision ID\n").replace("100\n", "100,\n")
    )
    assert importer.main(args) == 2
    claim['date'] = "2026-06-30"
    journal.write_text(json.dumps(dict(symbol="XYZ", decision_journal=[claim])))
    assert importer.main(args) == 0
    text = repo['ledger'].read_text()
    assert text.count("review-1") == 1
    assert importer.main(args) == 0
    for changed in ["other", " ", 5]:
        _statement(tmp_path, [dict(event, decision_id=changed)])
        assert importer.main(args) == 2
        assert repo['ledger'].read_text() == text


def test_broker_csv_maps_journal_links_explicitly(tmp_path):
    from scripts.portfolio.broker_adapters import MappedCsvAdapter

    path = tmp_path / "fills.csv"
    spec = "date=d,ticker=t,side=s,quantity=q,price=p,source_id=i"
    path.write_text("d,t,s,q,p,i,parent\n2026-07-01,XYZ,Buy,1,100,a,journal-1\n")
    assert MappedCsvAdapter.from_spec([spec], []).parse(path, "x")[0].decision_id is None
    event = MappedCsvAdapter.from_spec([spec + ",decision_id=parent"], []).parse(path, "x")[0]
    assert event.decision_id == "journal-1"
    with pytest.raises(importer.ImportFailure, match="Decision ID"):
        importer.format_ledger_rows([event], LEDGER.splitlines()[0].split(","))
    with pytest.raises(importer.ImportFailure, match="missing columns"):
        MappedCsvAdapter.from_spec([spec + ",decision_id=missing"], []).parse(path, "x")


def test_missing_execution_cost_is_distinct_from_reported_zero(tmp_path):
    repo = _repo(tmp_path)
    ledger = repo["ledger"]
    ledger.write_text(LEDGER.replace("Price\n", "Price,Fee\n").replace("100\n", "100,\n"))
    one = _buy("one", "2026-07-01")
    one.pop("fee", None)
    two = _buy("two", "2026-07-02", fee="0")
    path = _statement(tmp_path, [one, two])
    args = _import_args(repo, path, "--apply")
    assert importer.main(args) == 0
    assert [line.split(",")[-1] for line in ledger.read_text().splitlines()[-2:]] == ["", "0"]
    for invalid in ("NaN", "-1"):
        _statement(tmp_path, [dict(two, fee=invalid)])
        assert importer.main(args) == 2


def test_statement_funding_preserves_explicit_internal_and_unknown(tmp_path):
    from scripts.portfolio.broker_adapters import MappedCsvAdapter

    repo = _repo(tmp_path)
    buy = _buy('funded', '2026-07-01', cashflow_type='internal')
    another = _buy('unknown', '2026-07-03')
    path = _statement(tmp_path, [buy, another])
    args = _import_args(repo, path)
    assert importer.main(args) == 2
    repo['ledger'].write_text(
        LEDGER.replace("Price\n", "Price,Cashflow Type\n").replace("100\n", "100,\n")
    )
    assert importer.main([*args, '--apply']) == 0
    rows = repo['ledger'].read_text().splitlines()
    assert rows[-2].endswith(',Internal') and rows[-1].endswith(',')
    for change in [
        dict(buy, cashflow_type='external'),
        dict(buy, cashflow_type='other'),
        dict(another, cashflow_type=False),
        dict(another, cashflow_type=0),
        dict(another, fee='0'),
    ]:
        _statement(tmp_path, [change])
        assert importer.main(args) == 2
        assert repo['ledger'].read_text().splitlines() == rows
    path.write_text("d,t,s,q,p,i,f\n2026-07-01,XYZ,Buy,1,100,a,External\n")
    spec = 'date=d,ticker=t,side=s,quantity=q,price=p,source_id=i,cashflow_type=f'
    event = MappedCsvAdapter.from_spec([spec], []).parse(path, 'a')[0]
    assert event.cashflow_type == 'External'
    assert (
        importer.classify_events(
            [event], importer.date(2026, 5, 1), {'a': event.canonical_hash(legacy=True)}
        )[0]
        == []
    )


def test_duplicate_actions_in_one_statement_do_not_amplify_share_count():
    from dataclasses import replace
    from datetime import date

    a = importer.CorporateActionEvent("acct", "id", date(2026, 7, 1), "AAA", "split", "1:4")
    candidates, _ = importer.classify_actions(
        [a, a, replace(a, source_id="other", ratio="2:8")], date(2026, 6, 1), {}, set()
    )
    assert candidates == [a]
    with pytest.raises(importer.ImportFailure, match="duplicate"):
        importer.classify_actions([a, replace(a, ratio="4:1")], date(2026, 6, 1), {}, set())
    other = replace(a, source_id='other', ratio='1:5')
    with pytest.raises(importer.ImportFailure, match="conflicting split"):
        importer.classify_actions([a, other], date(2026, 6, 1), {}, set())
    with pytest.raises(importer.ImportFailure, match="conflicting split"):
        importer.classify_actions([other], date(2026, 6, 1), {}, {('AAA', a.ex_date, '1:4')})


@pytest.mark.parametrize('prior', [False, True])
def test_ambiguous_split_prevents_partial_trade_import(tmp_path, prior):
    repo = _repo_with_splits(tmp_path)
    if prior:
        repo['splits'].write_text(SPLITS_HEADER + 'XYZ,2026-07-13,2:1,2,second date\n')
        data = FLEX_WITH_ACTIONS
    else:
        data = FLEX_WITH_ACTIONS.replace(
            '</CorporateActions>',
            '<CorporateAction date="20260713" symbol="XY-Z" type="Split" description="4:2"/>'
            '</CorporateActions>',
        )
    statement = _write(tmp_path, 'mixed.xml', data)
    prior_bytes = {f: f.read_bytes() for f in tmp_path.rglob('*') if f.is_file()}
    assert importer.main(_flex_args(repo, statement, '--apply')) == 2
    assert prior_bytes == {f: f.read_bytes() for f in tmp_path.rglob('*') if f.is_file()}


def test_verified_drip_uses_actual_debit_and_rejects_reusing_distribution(tmp_path):
    repo = _repo(tmp_path)
    repo['ledger'].write_text(
        LEDGER.replace(
            'Executed Price',
            'Executed Price,Fee,Cashflow Type,Reinvestment Ex Date,Reinvestment Source,Reinvestment Amount',
        ).replace('10,100', '10,100,,,,,')
    )
    (tmp_path / 'checkpoints').mkdir()
    (tmp_path / 'checkpoints' / 'dividend_cache.json').write_text('{"XYZ":[["2026-06-30",0.5]]}')
    statement = _write(
        tmp_path,
        'verified.csv',
        'Date,Symbol,Side,Qty,Price,Fee,Id,Type,Ex,Principal\n'
        '2026-07-01,XYZ,BUY,0.2,25,0.01,id1,Internal,2026-06-30,4.97\n',
    )
    spec = (
        'date=Date,ticker=Symbol,side=Side,quantity=Qty,price=Price,fee=Fee,source_id=Id,'
        'cashflow_type=Type,reinvestment_ex_date=Ex,reinvestment_amount=Principal'
    )
    args = _import_args(repo, statement, '--adapter', 'csv', '--field-map', spec, '--apply')
    assert importer.main(args) == 0
    saved = repo['ledger'].read_text()
    assert 'XYZ,0.2,25,0.01,Internal,2026-06-30,Broker,4.97' in saved
    assert importer.main(args) == 0
    original = statement.read_text()
    for bad in (
        original.replace('id1', 'id2'),
        original.replace('4.97', '4.96'),
        original.replace('2026-06-30', '2026-06-29').replace('id1', 'id3'),
        original.replace('2026-06-30', ''),
        original.replace('Internal', 'External'),
    ):
        statement.write_text(bad)
        assert importer.main(args) == 2
        assert repo['ledger'].read_text() == saved


def test_linked_import_requires_columns_and_unique_verified_entitlement(tmp_path):
    repo = _repo(tmp_path)
    statement = _statement(
        tmp_path,
        [
            _buy(
                'div',
                '2026-07-01',
                '0.2',
                cashflow_type='Internal',
                price='25',
                reinvestment_ex_date='2026-06-30',
                reinvestment_amount='5',
            )
        ],
    )
    args = _import_args(repo, statement, '--apply')
    fields = ',Cashflow Type,Reinvestment Ex Date,Reinvestment Source,Reinvestment Amount'
    partial = LEDGER.replace('Executed Price', 'Executed Price,Cashflow Type')
    repo['ledger'].write_text(partial)
    assert importer.main(args) == 2
    assert repo['ledger'].read_text() == partial
    ledger = LEDGER.replace('Executed Price', 'Executed Price' + fields)
    repo['ledger'].write_text(ledger)
    cache = tmp_path / 'checkpoints'
    cache.mkdir()
    assert importer.main(args) == 2
    history = cache / 'dividend_cache.json'
    history.write_text('{"XYZ":[["2026-06-30",0.5],["2026-06-30",0.5]]}')
    assert importer.main(args) == 2
    history.write_text('{"XYZ":[["2026-06-30",0.25]]}')
    # Purchases on the ex-date are not entitled to the distribution.
    same_day = ledger + '06/30/2026,Buy,XYZ,100,25,,,,\n'
    repo['ledger'].write_text(same_day)
    assert importer.main(args) == 2
    assert repo['ledger'].read_text() == same_day
    repo['splits'].write_text('Symbol,Split Date,Split Ratio\nXYZ,2026-06-30,2:1\n')
    units = cache / 'archive_units.json'
    units.write_text('{"XYZ":{}}')
    assert importer.main(args) == 2
    assert repo['ledger'].read_text() == same_day
    units.write_text('{}')
    assert importer.main(args) == 0
    assert 'XYZ,0.2,25,Internal,2026-06-30,Broker,5' in repo['ledger'].read_text()


def _repo_with_reinvested_dividend(tmp_path):
    repo = _repo_with_splits(
        tmp_path,
        LEDGER.replace(
            'Executed Price',
            'Executed Price,Cashflow Type,Reinvestment Ex Date,Reinvestment Source,Reinvestment Amount',
        ).replace('10,100', '10,100,,,,'),
    )
    cache = tmp_path / 'checkpoints'
    cache.mkdir()
    (cache / 'dividend_cache.json').write_text('{"XYZ":[["2026-06-30",0.5]]}')
    drip = _buy(
        'div',
        '2026-07-01',
        '0.2',
        cashflow_type='Internal',
        price='25',
        reinvestment_ex_date='2026-06-30',
        reinvestment_amount='4.97',
    )
    statement = _statement(tmp_path, [drip])
    assert importer.main(_import_args(repo, statement, '--apply')) == 0
    return repo


def _import_files(repo):
    return tuple(
        p.read_bytes()
        for p in (repo['ledger'], repo['splits'], repo['state'] / 'schwab' / 'receipts.jsonl')
    )


def test_backdated_sale_rechecks_settled_claim_before_ex_date_only(tmp_path):
    repo = _repo_with_reinvested_dividend(tmp_path)
    saved = _import_files(repo)
    sale = _buy('sell', '2026-06-29', '5', side='SELL')
    statement = _statement(tmp_path, [sale])
    args = _import_args(repo, statement, '--apply')
    assert importer.main(args) == 2
    assert _import_files(repo) == saved
    _statement(tmp_path, [dict(sale, trade_date='2026-06-30')])
    assert importer.main(args) == 0
    assert '06/30/2026,Sell,XYZ,5,150' in repo['ledger'].read_text()


@pytest.mark.parametrize('mixed', [False, True])
def test_new_split_rechecks_prior_claim_before_writing_statement(tmp_path, mixed):
    repo = _repo_with_reinvested_dividend(tmp_path)
    saved = _import_files(repo)
    data = FLEX_WITH_ACTIONS.replace('2 for 1', '1 for 2')
    if not mixed:
        data = data.replace('20260701;093000', '20260501;093000')
    statement = _write(tmp_path, 'reverse.xml', data)
    args = _flex_args(repo, statement, '--apply')
    assert importer.main(args) == 2
    assert _import_files(repo) == saved
    # After a reverse split the corresponding cash per share must also double.
    (tmp_path / 'checkpoints' / 'dividend_cache.json').write_text('{"XYZ":[["2026-06-30",1.0]]}')
    assert importer.main(args) == 0
    assert 'XYZ,2026-07-10,1:2,0.5,' in repo['splits'].read_text()
    assert (repo['ledger'].read_bytes() != saved[0]) is mixed
    after = _import_files(repo)
    assert importer.main(args) == 0
    assert _import_files(repo) == after


@pytest.mark.parametrize('fail_target', ['split_history.csv', 'receipts.jsonl'])
def test_failed_mixed_statement_restores_all_files(tmp_path, monkeypatch, fail_target):
    repo = _repo_with_reinvested_dividend(tmp_path)
    saved = _import_files(repo)
    statement = _write(tmp_path, 'mixed.xml', FLEX_WITH_ACTIONS)
    replace = importer.os.replace

    def fail(source, target):
        if Path(target).name == fail_target:
            raise OSError('disk full')
        replace(source, target)

    monkeypatch.setattr(importer.os, 'replace', fail)
    assert importer.main(_flex_args(repo, statement, '--apply')) == 2
    assert _import_files(repo) == saved
    assert not list(tmp_path.rglob('*.import-tmp'))


@pytest.mark.parametrize("boundary", ["transactions.csv", "split_history.csv", "receipts.jsonl"])
def test_abrupt_exit_then_replay_is_exactly_once(tmp_path, boundary):
    import subprocess
    import sys

    repo = _repo_with_reinvested_dividend(tmp_path)
    statement = _write(tmp_path, "mixed.xml", FLEX_WITH_ACTIONS)
    args = _flex_args(repo, statement, "--apply")
    probe = """
import os, sys
from pathlib import Path
from scripts.portfolio import import_broker_trades as importer
replace=os.replace
def interrupted(src, dest):
    replace(src,dest)
    if Path(dest).name == sys.argv[1]:
        os._exit(73)
os.replace=interrupted
sys.exit(importer.main(sys.argv[2:]))
"""
    result = subprocess.run([sys.executable, "-c", probe, boundary, *args], check=False)
    assert result.returncode == 73
    assert importer.main(_flex_args(repo, statement)) == 2
    assert importer.main(args) == 0
    after = _import_files(repo)
    assert importer.main(args) == 0
    assert _import_files(repo) == after
    clean = tmp_path / "control"
    clean.mkdir()
    clean_repo = _repo_with_reinvested_dividend(clean)
    assert importer.main(_flex_args(clean_repo, statement, "--apply")) == 0
    assert _import_files(clean_repo) == after


def test_recovery_rejects_another_account_or_manual_ledger_edit(tmp_path):
    import hashlib
    import json

    from scripts.portfolio import import_recovery

    journal = tmp_path / "pending.json"
    ledger = tmp_path / "ledger"
    ledger.write_bytes(b"manual")
    journal.write_text(
        json.dumps(
            [{"path": str(ledger), "before": None, "after": hashlib.sha256(b"batch").hexdigest()}]
        )
    )
    with pytest.raises(OSError, match="another ledger"):
        import_recovery._recover(journal, set())
    with pytest.raises(OSError, match="changed"):
        import_recovery._recover(journal, {ledger})
    assert journal.exists() and ledger.read_bytes() == b"manual"
