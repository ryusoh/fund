from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _refresh_ledger() -> None:
    from ..twrr import financial_release

    subprocess.run(["make", "twrr-refresh"], cwd=ROOT, check=True)
    financial_release.run(live=True)


def _run(args: argparse.Namespace) -> None:
    from ..portfolio.pending_trades import require_empty

    try:
        require_empty(ROOT)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print("Updating all data...")
    failed = False

    try:
        from ..data.fetch_forex import fetch_forex_data  # lazy import

        if not fetch_forex_data():
            raise ValueError("Incomplete FX snapshot")
        print("Forex data updated")
    except Exception as e:
        failed = True
        print(f"Forex update failed: {e}")

    try:
        from ..data.update_fund_data import main as update_fund_data_main  # lazy import

        update_fund_data_main()
        print("Fund data updated")
    except Exception as e:
        failed = True
        print(f"Fund data update failed: {e}")

    if not failed:
        try:
            _refresh_ledger()
            print("Daily P&L updated")
        except Exception as e:
            failed = True
            print(f"Daily P&L update failed: {e}")

    try:
        from ..analysis.screener import DEFAULT_COMPETENCE_PATH, run_screener  # lazy import

        res = run_screener(
            offline=True,
            include_market=True,
            out_path=None,
            competence_out_path=DEFAULT_COMPETENCE_PATH,
        )
        if res.get("ankiAvailable"):
            print("Anki competence snapshot updated")
    except Exception as e:
        print(f"Anki competence update skipped: {e}")

    if failed:
        raise SystemExit("Financial updates incomplete")
    print("All updates completed.")


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "update-all", help="Refresh FX, fund prices, the equity ledger and financial reports"
    )
    parser.set_defaults(func=_run)
