"""One-shot non-interactive migration of the holdings ledger to lot-allocated form.

WO-P5e: derives the optional `Lot Allocations` column for legacy sells from
repository files alone (transactions.csv, split_history.csv,
holdings_details.json). A sell is allocated by the deterministic inference
rule that reproduces the anchored total cost (labelled INFERRED); when no
rule matches, it falls back to the LEGACY_AGGREGATE anchor lot (labelled
ESTIMATED) without prompting. The migration output is a mathematical
approximation, never recovered brokerage tax-lot fact.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from scripts.portfolio import lot_inference, reconcile_holdings
from scripts.portfolio.reconcile_holdings import LotReplayError

MIGRATED_COLUMN = 'Lot Allocations'


def allocation_string(pairs: Tuple[Tuple[str, 'reconcile_holdings.Decimal'], ...]) -> str:
    return ';'.join(
        f'{lot_id}:{reconcile_holdings.format_decimal(quantity)}' for lot_id, quantity in pairs
    )


def _chosen_allocations(
    transactions: List[reconcile_holdings.Transaction],
    splits: Dict[str, List[reconcile_holdings.Split]],
    inferences: Dict[str, lot_inference.TickerInference],
) -> Tuple[Dict[int, str], Dict[str, str]]:
    """Map each legacy-sell row to its allocation string plus per-ticker labels.

    INFERRED tickers reuse the chosen rule's greedy consumption; ESTIMATED
    tickers fall back to the aggregate anchor lot. Both paths are
    non-interactive by construction.
    """
    allocations: Dict[int, str] = {}
    labels: Dict[str, str] = {}
    for ticker, inference in sorted(inferences.items()):
        if inference.chosen_rule is not None:
            report = reconcile_holdings.replay_report(
                transactions, splits, legacy_priority=inference.chosen_rule
            )
            own_rows = {
                transaction.row_number
                for transaction in transactions
                if transaction.security == ticker
            }
            for row_number, pairs in report.legacy_allocations.items():
                if row_number in own_rows:
                    allocations[row_number] = allocation_string(pairs)
            labels[ticker] = lot_inference.LABEL_INFERRED
            continue
        # Aggregate fallback: leave the sell unallocated so plain replay keeps
        # consuming the pro-rata legacy pool. A LEGACY_AGGREGATE lot only
        # exists in baseline-anchored replay, where the row's allocation is
        # implicit in the anchor itself.
        labels[ticker] = inference.label
    return allocations, labels


def verify_migration(
    transactions: List[reconcile_holdings.Transaction],
    allocations: Dict[int, str],
    splits: Dict[str, List[reconcile_holdings.Split]],
    holdings: Dict[str, Dict[str, 'reconcile_holdings.Decimal']],
) -> List[str]:
    """Replay the migrated ledger; its shares/average must match the anchor."""
    migrated = [
        (
            replace(transaction, lot_allocations=allocations.get(transaction.row_number))
            if transaction.row_number in allocations
            else transaction
        )
        for transaction in transactions
    ]
    try:
        report = reconcile_holdings.replay_report(migrated, splits, strict=True)
    except LotReplayError as exc:
        return [f'replay error: {exc}']
    issues = reconcile_holdings.gate_issues(
        reconcile_holdings.ReconciliationReport(
            positions=report.positions,
            issues=reconcile_holdings.compare_holdings(report.positions, holdings),
        )
    )
    return [f'{issue.code} {issue.ticker}: {issue.message}' for issue in issues]


def migrate_ledger(
    transactions_path: Path,
    splits_path: Path,
    holdings_path: Path,
) -> Tuple[List[str], Dict[str, str]]:
    """Return migrated ledger lines (header included) plus per-ticker labels."""
    transactions = reconcile_holdings.load_transactions(transactions_path)
    splits = reconcile_holdings.load_splits(splits_path)
    holdings = reconcile_holdings.load_holdings(holdings_path)
    inferences = lot_inference.infer_lots(transactions, splits, holdings)
    allocations, labels = _chosen_allocations(transactions, splits, inferences)

    with transactions_path.open(newline='', encoding='utf-8') as handle:
        reader = csv.reader(handle)
        rows = list(reader)
    header, data_rows = rows[0], rows[1:]
    if MIGRATED_COLUMN in header:
        raise LotReplayError(f'{transactions_path}: {MIGRATED_COLUMN} column already present')
    column = len(header)
    output = io.StringIO()
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(header + [MIGRATED_COLUMN])
    for row_number, row in enumerate(data_rows, 2):
        cell = allocations.get(row_number, '')
        while len(row) < column:
            row.append('')
        writer.writerow(row[:column] + [cell])
    return output.getvalue().splitlines(), labels


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--transactions',
        type=Path,
        default=reconcile_holdings.DEFAULT_TRANSACTIONS_PATH,
    )
    parser.add_argument(
        '--splits',
        type=Path,
        default=reconcile_holdings.DEFAULT_SPLITS_PATH,
    )
    parser.add_argument(
        '--holdings',
        type=Path,
        default=reconcile_holdings.DEFAULT_HOLDINGS_PATH,
    )
    parser.add_argument(
        '--out',
        type=Path,
        help='Migrated ledger destination (default: stdout; never overwrites input)',
    )
    parser.add_argument(
        '--no-verify',
        action='store_true',
        help='Skip the post-migration replay verification',
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        lines, labels = migrate_ledger(args.transactions, args.splits, args.holdings)
        if not args.no_verify:
            transactions = reconcile_holdings.load_transactions(args.transactions)
            splits = reconcile_holdings.load_splits(args.splits)
            holdings = reconcile_holdings.load_holdings(args.holdings)
            inferences = lot_inference.infer_lots(transactions, splits, holdings)
            allocations, _ = _chosen_allocations(transactions, splits, inferences)
            mismatches = verify_migration(transactions, allocations, splits, holdings)
            if mismatches:
                for mismatch in mismatches:
                    print(f'VERIFICATION FAILED: {mismatch}', file=sys.stderr)
                return 2
    except (FileNotFoundError, LotReplayError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 2

    payload = '\n'.join(lines) + '\n'
    if args.out is None:
        sys.stdout.write(payload)
    else:
        if args.out.resolve() == args.transactions.resolve():
            print('ERROR: --out must differ from --transactions', file=sys.stderr)
            return 2
        args.out.write_text(payload, encoding='utf-8')
    inferred = sum(1 for label in labels.values() if label == lot_inference.LABEL_INFERRED)
    aggregate = len(labels) - inferred
    print(
        f'Migrated {len(labels)} ticker(s): {inferred} INFERRED, '
        f'{aggregate} AGGREGATE_ESTIMATE',
        file=sys.stderr,
    )
    return 0


if __name__ == '__main__':
    sys.exit(main())
