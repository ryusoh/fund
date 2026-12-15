from __future__ import annotations

import argparse


def _run(args: argparse.Namespace) -> None:
    print("Updating all data...")

    try:
        from ..data.fetch_forex import fetch_forex_data  # lazy import

        fetch_forex_data()
        print("Forex data updated")
    except Exception as e:
        print(f"Forex update failed: {e}")

    try:
        from ..data.update_fund_data import main as update_fund_data_main  # lazy import

        update_fund_data_main()
        print("Fund data updated")
    except Exception as e:
        print(f"Fund data update failed: {e}")

    try:
        from ..pnl.update_daily_pnl import main as update_daily_pnl_main  # lazy import

        update_daily_pnl_main()
        print("Daily P&L updated")
    except Exception as e:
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

    print("All updates completed.")


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "update-all", help="Update all data (forex, fund data, daily P&L)"
    )
    parser.set_defaults(func=_run)
