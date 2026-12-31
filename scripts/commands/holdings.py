from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ACTIONS = ["buy", "sell", "list", "pending", "apply"]


def _run(args: argparse.Namespace) -> None:
    cmd_args = ["manage_holdings.py"]
    if getattr(args, "file", None):
        cmd_args.extend(["--file", args.file])
    if getattr(args, "transactions", None):
        cmd_args.extend(["--transactions", args.transactions])
    cmd_args.append(args.action)

    if args.action in {"buy", "sell"}:
        if not all([args.ticker, args.shares, args.price]):
            raise SystemExit(f"{args.action} requires ticker, shares, and price")
        cmd_args.extend([args.ticker, args.shares, args.price])
        if getattr(args, "extend_ledger", False):
            cmd_args.append("--extend-ledger")
        if args.action == "buy" and getattr(args, "init", False):
            cmd_args.append("--init")
    elif any(isinstance(getattr(args, name, None), str) for name in ("ticker", "shares", "price")):
        raise SystemExit(f"{args.action} takes no trade arguments")

    for flag in ("decision_id", "fee", "cashflow_type", "date", "allocations"):
        value = getattr(args, flag, None)
        if isinstance(value, str):
            cmd_args.extend(["--" + flag.replace("_", "-"), value])

    original_argv = sys.argv
    sys.argv = cmd_args
    try:
        # Lazy import to avoid importing dependencies at CLI startup
        from ..portfolio.manage_holdings import main as manage_holdings_main  # type: ignore

        manage_holdings_main()
    finally:
        sys.argv = original_argv


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "holdings",
        help="Record fills, preview holdings and apply logged trades",
        description="Buy and sell queue fills. List includes pending trades. "
        "Commit trades/pending.csv for the nightly refresh or 'apply' locally after the close.",
    )
    parser.add_argument(
        "--file",
        help="Path to holdings JSON file (default: data/holdings_details.json)",
    )
    parser.add_argument(
        "--transactions",
        help="Path to transactions CSV file (default: data/transactions.csv)",
    )
    parser.add_argument(
        "action",
        choices=ACTIONS,
        help="Action to perform",
    )
    parser.add_argument("ticker", nargs="?", help="Stock ticker symbol")
    parser.add_argument("shares", nargs="?", help="Number of shares")
    parser.add_argument("price", nargs="?", help="Price per share")
    parser.add_argument(
        "--init",
        action="store_true",
        help="On buy: run post-initiation graduation (watchlist, sync, checkpoints, baseline, alerts)",
    )
    parser.add_argument("--decision-id", help="Prior journal ID matching this ticker and direction")
    parser.add_argument(
        "--date", "--trade-date", help="Broker trade date YYYY-MM-DD (default New York today)"
    )
    parser.add_argument(
        "--fee", help="Optional fee. Blank means unknown, zero means reported free."
    )
    parser.add_argument(
        "--cashflow-type",
        choices=["External", "Internal"],
        type=str.title,
        help="Optional funding classification (default External)",
    )
    parser.add_argument(
        "--allocations",
        help="Sell lots as '1:5;2:3', 'lot_id:quantity' or 'prompt' for interactive selection",
    )
    parser.add_argument(
        "--extend-ledger",
        action="store_true",
        help="Add optional fields and update the adjacent baseline checksum without changing its lots",
    )
    parser.set_defaults(func=_run)

    # Optional: argcomplete dynamic ticker completion from holdings file
    try:
        from argcomplete.completers import ChoicesCompleter, FilesCompleter  # type: ignore
    except Exception as e:  # pragma: no cover - optional dependency
        # security: remediate silent catch block hiding failures
        logging.debug(f"Optional dependency argcomplete missing: {e}")
        FilesCompleter = None  # type: ignore

    def ticker_completer(prefix, parsed_args, **kwargs):  # pragma: no cover - runtime completion
        try:
            file_arg = getattr(parsed_args, "file", None)
            base_dir = Path(__file__).resolve().parents[2]
            default_path = base_dir / "data" / "holdings_details.json"
            json_path = Path(file_arg) if file_arg else default_path
            if json_path.exists():
                with json_path.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                return [t for t in data.keys() if str(t).upper().startswith(prefix.upper())]
        except Exception as e:
            print(f"Warning: Ticker completer failed: {e}", file=sys.stderr)
            return []
        return []

    try:  # Attach completers if argcomplete is available

        if FilesCompleter is not None:
            # Provide path completion for --file
            for act in parser._actions:
                if any(
                    opt in ("--file", "--transactions")
                    for opt in getattr(act, "option_strings", [])
                ):
                    act.completer = FilesCompleter()
        # Attach dynamic completer for ticker positional
        for act in parser._actions:
            if getattr(act, "dest", "") == "ticker":
                act.completer = ticker_completer
            if getattr(act, "dest", "") == "action" and 'choices' in act.__dict__:
                # Explicitly attach choices completer for clarity
                act.completer = ChoicesCompleter({c: '' for c in act.choices})  # type: ignore
    except Exception as e:
        print(f"Warning: Failed to set up autocomplete for holdings command: {e}", file=sys.stderr)
