#!/usr/bin/env python3.11
"""Step 05: Compute day-level external cashflows."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

import pandas as pd

sys.path.append(str(Path(__file__).parent))
from utils import append_changelog_entry

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.portfolio.equity_ledger import transaction_flows
from scripts.utils.market_sessions import is_session

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / 'data'
CHECKPOINT_DIR = DATA_DIR / 'checkpoints'
TRANSACTIONS_PATH = CHECKPOINT_DIR / 'transactions_clean.parquet'
CASHFLOW_PATH = DATA_DIR / 'daily_cash_flow.parquet'

STEP_NAME = 'step-05_cashflow'
TOOL_NAME = 'codex'


def ensure_directories() -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


def load_transactions() -> pd.DataFrame:
    if not TRANSACTIONS_PATH.exists():
        raise FileNotFoundError(
            f'Missing transactions checkpoint: {TRANSACTIONS_PATH}. Run step-01 first.'
        )
    try:
        df = pd.read_parquet(TRANSACTIONS_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Reading parquet requires pyarrow or fastparquet. Install one of them and rerun step-05.'
        ) from exc
    return df


def compute_flow_legs(transactions: pd.DataFrame, *, diagnostics: bool = False) -> pd.DataFrame:
    """Aggregate individual legs after fees. Keep same-day gross funding visible."""
    df = transaction_flows(transactions)
    columns = ["cashflow", "contribution", "withdrawal", "internal_cash"]
    if diagnostics:
        df["off_session"] = df["trade_date"].map(lambda day: int(not is_session(day.date())))
        columns.append("off_session")
        # Pre-migration checkpoints have already replaced blank fees and funding.
        for field, count in (
            ("fee_reported", "missing_fees"),
            ("funding_reported", "assumed_funding"),
        ):
            if field in df:
                df[count] = (~df[field]).astype(int)
                columns.append(count)
    return df.groupby(df["trade_date"].dt.normalize())[columns].sum().sort_index()


def compute_cashflows(transactions: pd.DataFrame) -> pd.Series:
    """Net cash from the investor's perspective, for ledger reconciliation."""
    return compute_flow_legs(transactions)["cashflow"]


def write_cashflow(df: pd.DataFrame) -> None:
    try:
        df.to_parquet(CASHFLOW_PATH)
    except ImportError as exc:
        raise RuntimeError(
            'Writing parquet requires pyarrow or fastparquet. Install one of them and rerun step-05.'
        ) from exc
    print(f'Daily cashflow written to {CASHFLOW_PATH}')


def update_status(artifacts: List[str], notes: str) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    print(f'[STATUS] {STEP_NAME} ({TOOL_NAME}) @ {timestamp}: {notes} -> {artifacts}')


def summarize(daily_cashflow: pd.Series) -> None:
    print('\nDaily cashflow head:')
    print(daily_cashflow.head())

    print('\nSummary:')
    print(f'  Number of cashflow days: {daily_cashflow.shape[0]}')
    print(f'  Total net cashflow: {daily_cashflow.sum():.2f}')
    print(f'  Min daily cashflow: {daily_cashflow.min():.2f}')
    print(f'  Max daily cashflow: {daily_cashflow.max():.2f}')


def main() -> None:
    ensure_directories()
    transactions = load_transactions()
    daily_cashflow = compute_flow_legs(transactions, diagnostics=True)
    write_cashflow(daily_cashflow)

    artifacts = [f"./{CASHFLOW_PATH.relative_to(PROJECT_ROOT)}"]
    update_status(artifacts, 'Computed daily external cashflows.')
    append_changelog_entry(STEP_NAME, artifacts)
    summarize(daily_cashflow["cashflow"])
    for column in ("off_session", "missing_fees", "assumed_funding"):
        value = int(daily_cashflow[column].sum()) if column in daily_cashflow else "unknown"
        print(f"  {column}: {value}")


if __name__ == '__main__':
    main()
