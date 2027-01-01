"""Reconcile a delayed brokerage average against a previously released position."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import replace
from decimal import Decimal, localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
BOOK = "holdings_details.json"
BASELINE = "holdings_baseline.json"
RELEASE = "output/financial_release.json"
REPORTS = ("output/holdings.json", "output/holdings.txt")
FILES = (BOOK, BASELINE, *REPORTS, RELEASE)


def _price(raw: str) -> Decimal:
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,12})?", raw) or Decimal(raw) <= 0:
        raise argparse.ArgumentTypeError("Enter a positive USD average with up to 12 decimals")
    return Decimal(raw)


def _quantity(raw: str) -> Decimal:
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw) or Decimal(raw) <= 0:
        raise argparse.ArgumentTypeError("Enter the exact positive share count from the broker")
    return Decimal(raw)


def _prepare(data: Path, ticker: str, price: Decimal, confirmed: Decimal | None = None) -> None:
    from scripts.portfolio import financial_quality, manage_holdings
    from scripts.portfolio import reconcile_holdings as lots

    book = lots.load_holdings(data / BOOK)
    baseline = lots.load_baseline(data / BASELINE)
    with localcontext() as ctx:
        ctx.prec = lots.REPLAY_DECIMAL_PRECISION
        book[ticker]["average_price"] = price
        anchor = baseline.lots[ticker]
        updated = replace(anchor, total_cost=anchor.quantity * price, broker=None)
        baseline.lots[ticker] = updated
        manage_holdings.save_holdings(data / BOOK, book, precision=Decimal("1e-12"))
        lots.save_baseline(baseline, data / BASELINE)
    if lots.load_holdings(data / BOOK) != book:
        raise ValueError("Correction would change other holdings or lose precision")
    try:
        financial_quality.cost_differences(data)
    except financial_quality.CostReviewRequired as exc:
        if confirmed is None:
            raise ValueError(
                f"{exc} Verify the average and quantity on the same brokerage statement. "
                f"Then run bin/fund correct-cost {ticker} {price} --confirm-shares BROKER_SHARES."
            ) from exc
        if confirmed != anchor.quantity:
            raise ValueError("Broker quantity differs from the cost anchor") from exc
        broker = lots.BrokerConfirmation(
            ticker, confirmed, price, baseline.transactions, baseline.splits
        )
        baseline.lots[ticker] = replace(updated, broker=broker)
        lots.save_baseline(baseline, data / BASELINE)
        differences = financial_quality.cost_differences(data)
        print(
            f"Broker confirmation for {ticker}: {confirmed} shares at ${price}. "
            f"Estimated lot difference USD {differences[ticker]}."
        )


def _build(work: Path, ticker: str, price: Decimal, confirmed: Decimal | None) -> None:
    def run(module: str, *args: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", module, *args], cwd=work, capture_output=True, text=True
        )
        if result.returncode:
            raise ValueError((result.stderr or result.stdout).strip() or f"{module} failed")

    run("scripts.twrr.financial_release")
    _prepare(work / "data", ticker, price, confirmed)
    run("scripts.ratios.calculate_ratios")
    run("scripts.twrr.financial_release", "--write")


def _verify_release(before: bytes, after: Path, ticker: str) -> None:
    previous, release = json.loads(before), json.loads(after.read_bytes())
    for group, allowed in (("outputs", REPORTS), ("inputs", (BOOK, BASELINE))):
        for name in allowed:
            previous[group][name] = release[group][name]
    for record in (previous, release):
        record["exceptions"]["costDifferenceUSD"].pop(ticker, None)
    if previous != release:
        raise ValueError("Correction would change unrelated release records")


def _correct(root: Path, ticker: str, price: Decimal, confirmed: Decimal | None) -> None:
    from scripts.portfolio import import_recovery, pending_trades
    from scripts.portfolio import reconcile_holdings as lots

    data = root / "data"
    journal = root / pending_trades.JOURNAL
    paths = {data / name for name in FILES}
    pending = root / pending_trades.PENDING
    if any(
        p.is_symlink() for p in paths | {journal, journal.parent, pending, data, data / "output"}
    ):
        raise ValueError("Expected regular holdings and release paths")
    journal.parent.mkdir(parents=True, exist_ok=True)
    (root / "scratch").mkdir(exist_ok=True)
    with import_recovery.locked_files(paths | {pending}, journal, True):
        pending_trades.require_empty(root)
        originals = {
            p: p.read_bytes()
            for p in paths | {data / "transactions.csv", data / "split_history.csv"}
        }
        previous = json.loads(originals[data / RELEASE])
        if hashlib.sha256(originals[data / BOOK]).hexdigest() != previous["inputs"][BOOK]:
            raise ValueError("Holdings differ from the release. Reconcile any direct edits first.")
        book = lots.load_holdings(data / BOOK)
        if ticker not in book or book[ticker]["shares"] <= 0:
            raise ValueError(f"No current position for {ticker}")
        if confirmed is not None and confirmed != book[ticker]["shares"]:
            raise ValueError(
                f"{ticker} broker shares differ from released shares. Reconcile trades first."
            )
        old = book[ticker]["average_price"]
        if old == price:
            print(f"{ticker} already has a USD average of {price}. No changes.")
            return
        with TemporaryDirectory(dir=root / "scratch") as folder:
            work = Path(folder)
            shutil.copytree(data, work / "data")
            shutil.copytree(
                root / "scripts", work / "scripts", ignore=shutil.ignore_patterns("__pycache__")
            )
            _build(work, ticker, price, confirmed)
            staged = {data / name: work / "data" / name for name in FILES}
            _verify_release(originals[data / RELEASE], staged[data / RELEASE], ticker)
            pending_trades.require_empty(root)
            if any(p.read_bytes() != original for p, original in originals.items()):
                raise ValueError("Holdings or ledger changed while preparing the correction")
            import_recovery.publish(staged, journal)
    print(f"{ticker} average USD {old} -> {price}. Review and commit these files together:")
    for name in FILES:
        print(f"  data/{name}")


def _run(args: argparse.Namespace) -> None:
    try:
        _correct(ROOT, args.ticker.strip().upper(), args.average, args.confirm_shares)
    except (ValueError, OSError, KeyError) as exc:
        raise SystemExit(f"Cost correction stopped. {exc}") from exc


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    parser = subparsers.add_parser(
        "correct-cost", help="Apply a broker-reported average to a released holding"
    )
    parser.add_argument("ticker")
    parser.add_argument("average", type=_price, help="Broker average cost per share in USD")
    parser.add_argument(
        "--confirm-shares",
        type=_quantity,
        help="Confirm the exact broker share count for an average outside the estimated lot limit",
    )
    parser.set_defaults(func=_run)
