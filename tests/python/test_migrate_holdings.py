"""Tests for the one-shot lot-allocation migration (WO-P5e).

Proves the migration runs from repository files alone (no TTY, no prompts),
that INFERRED output preserves the anchored cost on replay, that the
aggregate fallback is non-interactive, and that a deliberate share mismatch
fails the anchored gate.
"""

from __future__ import annotations

import builtins
import csv
import json
from pathlib import Path

import pytest

from scripts.portfolio import lot_inference, migrate_holdings
from scripts.portfolio import reconcile_holdings as reconcile

LEDGER_HEADER = 'Trade Date,Order Type,Security,Quantity,Executed Price\n'
SPLITS_HEADER = 'Symbol,Split Date,Split Ratio\n'


def _write_repo_files(
    tmp_path: Path,
    ledger_rows: str,
    holdings: dict,
    split_rows: str = '',
) -> tuple[Path, Path, Path]:
    transactions = tmp_path / 'transactions.csv'
    transactions.write_text(LEDGER_HEADER + ledger_rows, encoding='utf-8')
    splits = tmp_path / 'split_history.csv'
    splits.write_text(SPLITS_HEADER + split_rows, encoding='utf-8')
    holdings_path = tmp_path / 'holdings_details.json'
    holdings_path.write_text(json.dumps(holdings), encoding='utf-8')
    return transactions, splits, holdings_path


def _read_ledger(path: Path) -> list[dict[str, str]]:
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


FIFO_LEDGER = (
    '01/01/2026,Buy,XYZ,5,100\n' '02/01/2026,Buy,XYZ,5,300\n' '03/01/2026,Sell,XYZ,5,200\n'
)
# FIFO disposal leaves the 5 @ 300 lot: 1500 / 5 = 300 exactly.
FIFO_ANCHOR = {'XYZ': {'shares': '5', 'average_price': '300'}}


def _migrate_args(
    tmp_path: Path, transactions: Path, splits: Path, holdings_path: Path
) -> list[str]:
    return [
        '--transactions',
        str(transactions),
        '--splits',
        str(splits),
        '--holdings',
        str(holdings_path),
        '--out',
        str(tmp_path / 'migrated.csv'),
    ]


def test_migration_runs_from_repository_files_and_preserves_inferred_cost(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # No prompt may ever fire during migration.
    monkeypatch.setattr(
        builtins, 'input', lambda *args, **kwargs: pytest.fail('migration prompted')
    )
    transactions, splits, holdings_path = _write_repo_files(tmp_path, FIFO_LEDGER, FIFO_ANCHOR)

    assert migrate_holdings.main(_migrate_args(tmp_path, transactions, splits, holdings_path)) == 0
    migrated = tmp_path / 'migrated.csv'
    rows = _read_ledger(migrated)
    assert list(rows[0])[-1] == migrate_holdings.MIGRATED_COLUMN
    sell_row = [row for row in rows if row['Order Type'] == 'Sell'][0]
    lot_id, _, quantity = sell_row['Lot Allocations'].partition(':')
    assert quantity == '5'
    assert lot_id.startswith('lot_')

    # The migrated ledger replays to the anchored shares and cost exactly.
    replayed = reconcile.replay_lots(
        reconcile.load_transactions(migrated), reconcile.load_splits(splits)
    )
    assert replayed['XYZ'].shares == reconcile.Decimal('5')
    assert replayed['XYZ'].average_price == reconcile.Decimal('300')
    assert replayed['XYZ'].cost_quality == 'EXACT'

    summary = capsys.readouterr().err
    assert '1 INFERRED, 0 AGGREGATE_ESTIMATE' in summary


def test_aggregate_fallback_needs_no_prompt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        builtins, 'input', lambda *args, **kwargs: pytest.fail('migration prompted')
    )
    # Average 123.45 is reproducible by no disposal rule; the fallback must
    # leave the sell unallocated without asking anything.
    transactions, splits, holdings_path = _write_repo_files(
        tmp_path, FIFO_LEDGER, {'XYZ': {'shares': '5', 'average_price': '123.45'}}
    )

    assert migrate_holdings.main(_migrate_args(tmp_path, transactions, splits, holdings_path)) == 0
    rows = _read_ledger(tmp_path / 'migrated.csv')
    sell_row = [row for row in rows if row['Order Type'] == 'Sell'][0]
    assert sell_row['Lot Allocations'] == ''
    assert '0 INFERRED, 1 AGGREGATE_ESTIMATE' in capsys.readouterr().err

    # Fallback rows keep consuming the pro-rata pool on plain replay.
    inference = lot_inference.infer_ticker(
        reconcile.load_transactions(transactions),
        reconcile.load_splits(splits),
        'XYZ',
        {'shares': reconcile.Decimal('5'), 'average_price': reconcile.Decimal('123.45')},
    )
    assert inference is not None and inference.label == lot_inference.LABEL_AGGREGATE


def test_migration_rejects_overwriting_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        builtins, 'input', lambda *args, **kwargs: pytest.fail('migration prompted')
    )
    transactions, splits, holdings_path = _write_repo_files(tmp_path, FIFO_LEDGER, FIFO_ANCHOR)
    exit_code = migrate_holdings.main(
        [
            '--transactions',
            str(transactions),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings_path),
            '--out',
            str(transactions),
        ]
    )
    assert exit_code == 2


def test_deliberate_share_mismatch_fails_anchored_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    transactions, splits, holdings_path = _write_repo_files(tmp_path, FIFO_LEDGER, FIFO_ANCHOR)
    baseline_path = tmp_path / 'holdings_baseline.json'
    assert (
        reconcile.main(
            [
                '--transactions',
                str(transactions),
                '--splits',
                str(splits),
                '--holdings',
                str(holdings_path),
                '--baseline',
                str(baseline_path),
                '--create-baseline',
            ]
        )
        == 0
    )

    # Deliberate mismatch: an extra sell the anchor never recorded.
    tampered = tmp_path / 'transactions_tampered.csv'
    tampered.write_text(
        LEDGER_HEADER + FIFO_LEDGER + '04/01/2026,Sell,XYZ,1,250\n',
        encoding='utf-8',
    )
    exit_code = reconcile.main(
        [
            '--transactions',
            str(tampered),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings_path),
            '--baseline',
            str(baseline_path),
        ]
    )
    assert exit_code == 2
    output = capsys.readouterr().out
    assert 'SHARE_MISMATCH' in output or 'STALE_BASELINE' in output


def test_gate_allows_labelled_estimated_cost_mismatch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A fallback ticker whose replayed cost differs from the broker anchor
    # must warn (AVERAGE_COST_MISMATCH) without failing the gate.
    transactions, splits, holdings_path = _write_repo_files(
        tmp_path, FIFO_LEDGER, {'XYZ': {'shares': '5', 'average_price': '123.45'}}
    )
    baseline_path = tmp_path / 'holdings_baseline.json'
    reconcile.main(
        [
            '--transactions',
            str(transactions),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings_path),
            '--baseline',
            str(baseline_path),
            '--create-baseline',
        ]
    )
    exit_code = reconcile.main(
        [
            '--transactions',
            str(transactions),
            '--splits',
            str(splits),
            '--holdings',
            str(holdings_path),
            '--baseline',
            str(baseline_path),
        ]
    )
    assert exit_code == 0
    assert 'AVERAGE_COST_MISMATCH' in capsys.readouterr().out
