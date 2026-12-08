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
