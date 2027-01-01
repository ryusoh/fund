"""Keep new broker fills separate from the last reconciled closing release."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.portfolio import import_recovery, manual_fills
from scripts.portfolio import manage_holdings as manager
from scripts.portfolio import reconcile_holdings as lots
from scripts.utils.market_sessions import is_session

PENDING = "trades/pending.csv"
LEDGER = "transactions.csv"
BOOK = "holdings_details.json"
ANCHOR = "holdings_baseline.json"
SPLITS = "split_history.csv"
JOURNAL = ".agents/state/holdings/undo.json"
CHECKSUM = "Batch SHA256"
Row = dict[str, str]


def _read(path: Path) -> list[Row]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"Invalid header in {path.name}")
        if path.name == "pending.csv" and CHECKSUM not in reader.fieldnames:
            raise ValueError("Missing batch checksum in pending.csv")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Invalid row width in {path.name}")
    return rows


def _batch(rows: list[Row]) -> str:
    payload = [{k: v for k, v in row.items() if k != CHECKSUM} for row in rows]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def require_empty(root: Path) -> None:
    if (root / JOURNAL).exists() or _read(root / PENDING):
        raise ValueError(
            "Pending trades block a new release. Review with 'fund holdings pending' "
            "or wait for the nightly refresh after the close."
        )


def _write(path: Path, fields: list[str], rows: list[Row]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _project(data: Path, fills: list[lots.Transaction]) -> manager.HoldingsType:
    book = lots.load_holdings(data / BOOK)
    for fill in fills:
        symbol = fill.security
        if fill.order_type == "BUY":
            quantity, average = manager.purchase_balance(
                book.get(symbol, {}), fill.quantity, fill.executed_price, fill.fee
            )
            book[symbol] = {"shares": quantity, "average_price": average}
        else:
            if symbol not in book or book[symbol]["shares"] < fill.quantity:
                raise ValueError(f"Insufficient shares for pending sale of {symbol}")
            book[symbol]["shares"] -= fill.quantity
            if not book[symbol]["shares"]:
                del book[symbol]
    return book


def _check_rows(rows: list[Row], fields: list[str], digest: str) -> None:
    for index, row in enumerate(rows, 1):
        if list(row) != fields or row["Ledger SHA256"] != digest:
            raise ValueError(
                f"Pending fill {index} belongs to a different ledger. Reconcile first."
            )
        day = datetime.strptime(row["Trade Date"], "%m/%d/%Y").date()
        if not is_session(day) or day > manager.market_today():
            raise ValueError(f"Invalid US trade date for fill {index}: {day}")
        if row["Init"] not in ("", "yes") or row["Order Type"] not in ("Buy", "Sell"):
            raise ValueError(f"Invalid pending fill {index}")
        if any(row.get(name) for name in manager.REINVESTMENT_COLUMNS):
            raise ValueError("Use the broker importer for reinvestments")
        manager._validate_fee(row["Fee"] or None)
        manager._validate_cashflow_type(row["Cashflow Type"] or None)
        manager._validate_decision(
            argparse.Namespace(
                trade_date=day,
                command=row["Order Type"],
                ticker=row["Security"],
                decision_id=row["Decision ID"] or None,
            )
        )


def _check_close(rows: list[Row]) -> None:
    from scripts.data.update_fund_data import ET_TZ, completed_session

    through = date.fromisoformat(completed_session(datetime.now(ET_TZ)))
    latest = max(datetime.strptime(row["Trade Date"], "%m/%d/%Y").date() for row in rows)
    if latest > through:
        raise ValueError(f"Wait for the {latest} US close. Last completed session is {through}.")


def _combine(data: Path, ledger: Path, rows: list[Row], columns: list[str]) -> None:
    shutil.copyfile(data / LEDGER, ledger)
    newline = manager._file_missing_trailing_newline(ledger)
    with ledger.open("a", newline="", encoding="utf-8") as stream:
        if newline:
            stream.write("\n")
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writerows({key: row[key] for key in columns} for row in rows)


def _queue(args: argparse.Namespace, ledger: Path, rows: list[Row], digest: str) -> None:
    ticker = lots.normalize_symbol(args.ticker)
    try:
        quantity, price = Decimal(args.shares), Decimal(args.price)
    except InvalidOperation as exc:
        raise ValueError("Enter numeric shares and price") from exc
    if (
        not ticker
        or not quantity.is_finite()
        or not price.is_finite()
        or quantity <= 0
        or price < 0
    ):
        raise ValueError("Expected a ticker, positive shares and a non-negative price")
    lot_id = allocation = None
    if args.command == "buy":
        lot_id = manager.generate_lot_id(ledger, ticker, quantity, price, args.trade_date)
    elif args.allocations and args.allocations != "prompt":
        selection = manager.resolve_sell_allocations(
            ticker, quantity, args.allocations, ledger, args.splits
        )
        if not selection:
            raise ValueError("Sell cancelled. Check the lot allocations.")
        allocation = manager._allocations_to_string(selection)
    else:
        candidates = manager.candidate_lots(ticker, ledger, args.splits)
        if args.allocations == "prompt":
            selection = manager.prompt_for_allocations(ticker, quantity, candidates)
            if selection is None:
                raise ValueError("Sell cancelled")
            allocation = manager._allocations_to_string(selection)
        elif len(candidates) == 1 and quantity <= candidates[0].quantity:
            allocation = manager._allocations_to_string({candidates[0].lot_id: quantity})
        elif quantity == sum(lot.quantity for lot in candidates):
            allocation = manager._allocations_to_string(
                {lot.lot_id: lot.quantity for lot in candidates}
            )
        if not allocation and len(candidates) > 1:
            from scripts.portfolio.financial_quality import COST_LIMITS

            if ticker not in COST_LIMITS:
                raise ValueError(
                    f"{ticker} has multiple lots and no reviewed cost estimate. "
                    "Retry this sale with --allocations prompt to identify the lots sold."
                )
    manager.record_transaction(
        args.command.title(),
        ticker,
        quantity,
        price,
        ledger,
        args.fee,
        args.cashflow_type,
        lot_id=lot_id,
        lot_allocations=allocation,
        decision_id=args.decision_id,
        trade_date=args.trade_date,
    )
    row = _read(ledger)[-1]
    row["Ledger SHA256"] = digest
    row["Init"] = "yes" if getattr(args, "init", False) else ""
    row[CHECKSUM] = ""
    rows.append(row)
    rows[0][CHECKSUM] = _batch(rows)


def _apply_selected_costs(
    data: Path,
    history: list[lots.Transaction],
    splits: dict[str, list[lots.Split]],
    positions: dict[str, lots.Position],
    book: manager.HoldingsType,
    selected: set[str],
) -> None:
    from scripts.portfolio.financial_quality import LEGACY_ROWS

    released = lots.load_holdings(data / BOOK)
    before = lots.replay_lots(history, splits)
    legacy = lots.replay_lots(history[:LEGACY_ROWS], splits)
    for symbol in selected:
        current = positions[symbol]
        if current.average_price is None:
            raise ValueError(f"Missing remaining cost for {symbol}")
        book[symbol]["average_price"] = current.average_price
        if current.cost_quality == "EXACT" or symbol not in released or symbol not in legacy:
            continue

        # Only the original lots carry the reviewed difference between the broker
        # average and replay. Retire it in proportion to their remaining cost.
        original = legacy[symbol].lots
        prior = before[symbol]
        opening = sum(
            (lot.total_cost for k, lot in prior.lots.items() if k in original), Decimal(0)
        )
        if opening <= 0:
            continue
        retained = sum(
            (lot.total_cost for k, lot in current.lots.items() if k in original), Decimal(0)
        )
        anchor = released[symbol]
        adjustment = anchor["average_price"] * anchor["shares"] - prior.total_cost
        cost = current.total_cost + adjustment * retained / opening
        book[symbol]["average_price"] = cost / book[symbol]["shares"]


def _replay(data: Path, ledger: Path, count: int) -> manager.HoldingsType:
    trades = lots.load_transactions(ledger)
    fills = trades[-count:]
    splits = lots.load_splits(data / SPLITS)
    # Aggregate holdings already include every posted split and trade.
    last = {name: max(s.split_date for s in events) for name, events in splits.items() if events}
    for index, trade in enumerate(trades):
        symbol = trade.security
        if index >= len(trades) - count and trade.trade_date < last.get(symbol, date.min):
            raise ValueError(
                f"Reconcile the earlier {symbol} fill against later trades or splits first"
            )
        last[symbol] = max(last.get(symbol, date.min), trade.trade_date)
    book = _project(data, fills)
    report = lots.replay_report(trades, splits, strict=True)
    selected = {fill.security for fill in fills if fill.lot_allocations} & book.keys()
    if selected:
        _apply_selected_costs(data, trades[:-count], splits, report.positions, book, selected)
    report.issues.extend(lots.compare_holdings(report.positions, book))
    issues = lots.gate_issues(report)
    if issues:
        raise ValueError(issues[0].message)
    return book


def _prepare_apply(data: Path, work: Path, book: manager.HoldingsType) -> None:
    from scripts.portfolio import financial_quality

    financial_quality.cost_differences(data)
    shutil.copyfile(data / SPLITS, work / SPLITS)
    # Keep the weighted average through the entire batch. Rounding each partial fill
    # to six decimals can grow a reviewed discrepancy even with identical lots.
    manager.save_holdings(work / BOOK, book, precision=Decimal("0.000000000001"))
    baseline = lots.create_baseline(
        lots.load_holdings(work / BOOK), work / LEDGER, work / SPLITS, manager.market_today()
    )
    previous = lots.load_baseline(data / ANCHOR)
    for symbol, lot in previous.lots.items():
        if lot.broker and symbol in baseline.lots:
            baseline.lots[symbol] = replace(baseline.lots[symbol], broker=lot.broker)
    lots.save_baseline(
        replace(
            baseline,
            transactions=replace(baseline.transactions, path=f"data/{LEDGER}"),
            splits=replace(baseline.splits, path=f"data/{SPLITS}"),
        ),
        work / ANCHOR,
    )
    financial_quality.cost_differences(work)


def _summary(rows: list[Row], guidance: str = "") -> None:
    print(f"{len(rows)} pending fill(s) in {PENDING}")
    for row in rows:
        print(
            f"  {row['Trade Date']} {row['Order Type']} {row['Security']} "
            f"{row['Quantity']} @ {row['Executed Price']}  fee {row['Fee'] or 'unknown'}  "
            f"funding {row['Cashflow Type'] or 'External (assumed)'}"
        )
    if any(not row["Fee"] for row in rows):
        print("Unreported fees stay unknown. Calculations use zero until a fee is reported.")
    if any(row["Order Type"] == "Sell" and not row["Lot Allocations"] for row in rows):
        print("Sales without selected lots use an estimated pro-rata cost.")
    if guidance:
        print(guidance)
    elif rows:
        print(f"Commit {PENDING}. The nightly refresh applies these fills after the close.")


def _preview(
    args: argparse.Namespace, data: Path, work: Path, rows: list[Row]
) -> tuple[list[str], manager.HoldingsType]:
    released = json.loads((data / "output/financial_release.json").read_bytes())["inputs"]
    for name in (LEDGER, BOOK, ANCHOR, SPLITS):
        if hashlib.sha256((data / name).read_bytes()).hexdigest() != released[name]:
            raise ValueError(
                f"Unreleased changes in {name}. Finish or reconcile the refresh first."
            )
    receipts = data / manual_fills.FILE
    if (
        hashlib.sha256(receipts.read_bytes()).hexdigest() if receipts.exists() else None
    ) != released.get(manual_fills.FILE):
        raise ValueError("Unreleased changes to the manual fill receipts")
    columns = manager._read_ledger_header(data / LEDGER)
    fields = [*columns, "Ledger SHA256", "Init", CHECKSUM]
    _check_rows(rows, fields, released[LEDGER])
    if rows and rows[0][CHECKSUM] != _batch(rows):
        raise ValueError(
            "Pending batch changed outside the CLI. Reconcile the fills before proceeding."
        )
    if args.command == "apply":
        _check_close(rows)
    _combine(data, work / LEDGER, rows, columns)
    if args.command in ("buy", "sell"):
        _queue(args, work / LEDGER, rows, released[LEDGER])
    book = _replay(data, work / LEDGER, len(rows))
    return fields, book


def _local_guidance(data: Path, book: manager.HoldingsType, rows: list[Row]) -> str:
    from scripts.analysis.replay_coverage import read_object, universe

    if any(row["Init"] for row in rows):
        return "Run 'fund holdings apply' locally after the close for --init."
    folder = data / "analysis"
    tracked = set(universe(folder))
    projected = set(book) | set(read_object(folder / "watchlist.json")["tickers"])
    if tracked != projected:
        symbols = ", ".join(sorted(tracked ^ projected))
        return (
            f"Tracked tickers would change ({symbols}). Register the ticker on the watchlist "
            "or run 'fund holdings apply' locally after the close and reconcile analysis coverage before committing."
        )
    return ""


def run(args: argparse.Namespace, root: Path) -> None:
    data, pending, journal = root / "data", root / PENDING, root / JOURNAL
    paths = {pending, data / LEDGER, data / BOOK, data / ANCHOR, data / manual_fills.FILE}
    if args.splits.resolve() != data / SPLITS or any(
        p.is_symlink() for p in paths | {pending.parent, journal}
    ):
        raise ValueError("Expected regular repository ledger and holdings paths")
    writing = args.command not in ("list", "pending")
    if writing:
        pending.parent.mkdir(exist_ok=True)
        journal.parent.mkdir(exist_ok=True, parents=True)
    (root / "scratch").mkdir(exist_ok=True)
    with (
        import_recovery.locked_files(paths, journal, writing),
        TemporaryDirectory(dir=root / "scratch") as tmp,
    ):
        work = Path(tmp)
        originals = {p: manager._contents(p) for p in paths | {data / SPLITS}}
        rows = _read(pending)
        if not rows and args.command not in ("buy", "sell"):
            if args.command == "list":
                manager.list_holdings(lots.load_holdings(data / BOOK))
            else:
                _summary(rows)
            return
        fields, book = _preview(args, data, work, rows)
        guidance = _local_guidance(data, book, rows)
        if guidance and getattr(args, "scheduled", False):
            raise ValueError(guidance)
        if not writing:
            _summary(rows, guidance)
            if args.command == "list":
                manager.list_holdings(book, projected=True)
            return

        after = {pending: work / "pending.csv"}
        if args.command == "apply":
            _prepare_apply(data, work, book)
            manual_fills.extend(data, work, len(rows))
            after.update(
                {data / name: work / name for name in (LEDGER, BOOK, ANCHOR, manual_fills.FILE)}
            )
        _write(after[pending], fields, [] if args.command == "apply" else rows)
        if any(manager._contents(p) != original for p, original in originals.items()):
            raise ValueError("Holdings or transactions changed during trade")
        import_recovery.publish(after, journal)
    if args.command == "apply":
        print(f"Applied {len(rows)} fills. Refresh and validate the release before committing.")
        if not getattr(args, "scheduled", False):
            print("Run 'fund update-all' followed by 'make twrr-validate'.")
        for ticker in sorted({row["Security"] for row in rows if row["Init"]}):
            manager.graduate_new_holding(ticker)
    else:
        _summary(rows, guidance)
        if args.command in ("buy", "sell"):
            ticker = rows[-1]["Security"]
            position = book.get(ticker)
            if position:
                print(
                    f"Projected {ticker}: {position['shares']} shares at ${position['average_price']:.6f} average"
                )
            else:
                print(f"Projected {ticker}: closed")


def apply_pending(root: Path) -> None:
    """Called in the isolated nightly checkout before fetching any prices."""
    run(
        argparse.Namespace(
            command="apply",
            splits=root / "data" / SPLITS,
            fee=None,
            cashflow_type=None,
            scheduled=True,
        ),
        root,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-pending", action="store_true")
    root = Path(__file__).resolve().parents[2]
    try:
        if parser.parse_args().apply_pending:
            apply_pending(root)
        else:
            require_empty(root)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
