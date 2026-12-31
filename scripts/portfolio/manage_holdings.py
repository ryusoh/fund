import argparse
import csv
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.portfolio import reconcile_holdings
from scripts.utils.market_sessions import is_session

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_HOLDINGS_FILE_NAME = "holdings_details.json"
DEFAULT_HOLDINGS_FILE_PATH = BASE_DIR / "data" / DEFAULT_HOLDINGS_FILE_NAME
DEFAULT_TRANSACTIONS_FILE_NAME = "transactions.csv"
DEFAULT_TRANSACTIONS_FILE_PATH = BASE_DIR / "data" / DEFAULT_TRANSACTIONS_FILE_NAME
DEFAULT_SPLITS_FILE_PATH = BASE_DIR / "data" / "split_history.csv"
DEFAULT_ANALYSIS_DIR = BASE_DIR / "data" / "analysis"
DEFAULT_WATCHLIST_PATH = DEFAULT_ANALYSIS_DIR / "watchlist.json"
DEFAULT_RISK_POLICY_PATH = DEFAULT_ANALYSIS_DIR / "risk_policy.json"
DEFAULT_LOGOS_DIR = BASE_DIR / "assets" / "logos"
DEFAULT_JS_CONFIG_PATH = BASE_DIR / "js" / "config.js"

BASE_LEDGER_COLUMNS = ["Trade Date", "Order Type", "Security", "Quantity", "Executed Price"]
OPTIONAL_LEDGER_COLUMNS = ["Fee", "Cashflow Type", "Lot ID", "Lot Allocations"]
REINVESTMENT_COLUMNS = ["Reinvestment Ex Date", "Reinvestment Source", "Reinvestment Amount"]
DECISION_ID_COLUMN = "Decision ID"
AGGREGATE_FALLBACK = "aggregate"

HoldingsType = Dict[str, Dict[str, Decimal]]


def market_today() -> date:
    return datetime.now(ZoneInfo("America/New_York")).date()


def _decimal_to_string(value: Decimal) -> str:
    """
    Format decimals without scientific notation so the CSV stays human readable.
    """
    normalized = value.normalize()
    return format(normalized, "f")


def _file_missing_trailing_newline(filepath: Path) -> bool:
    """
    Detect if the file lacks a trailing newline so new rows don't stick to the
    previous line when we append.
    """
    try:
        if not filepath.exists() or filepath.stat().st_size == 0:
            return False
        with filepath.open("rb") as f:
            f.seek(-1, os.SEEK_END)
            last_char = f.read(1)
            return last_char not in b"\n"
    except OSError:
        return False


def _read_ledger_header(filepath: Path) -> List[str]:
    if not filepath.exists() or filepath.stat().st_size == 0:
        return []
    with filepath.open("r", encoding="utf-8", newline="") as csvfile:
        return next(csv.reader(csvfile), [])


def _validate_fee(fee: Optional[object]) -> str:
    if fee is None:
        return ""
    try:
        fee_decimal = Decimal(str(fee))
    except InvalidOperation as exc:
        raise ValueError(f"Fee must be a valid number: {fee!r}") from exc
    if not fee_decimal.is_finite() or fee_decimal < 0:
        raise ValueError("Fee must be non-negative")
    return _decimal_to_string(fee_decimal)


def _validate_cashflow_type(cashflow_type: Optional[str]) -> str:
    if cashflow_type is None:
        return ""
    normalized = cashflow_type.strip().title()
    if normalized not in ("External", "Internal"):
        raise ValueError('Cashflow Type must be "External" or "Internal"')
    return normalized


def record_transaction(
    order_type: str,
    ticker: str,
    shares: Decimal,
    price: Decimal,
    filepath: Path = DEFAULT_TRANSACTIONS_FILE_PATH,
    fee: Optional[object] = None,
    cashflow_type: Optional[str] = None,
    lot_id: Optional[str] = None,
    lot_allocations: Optional[str] = None,
    decision_id: Optional[str] = None,
    trade_date: Optional[date] = None,
) -> None:
    """
    Append the executed order to the transactions CSV.

    Optional ledger columns (Fee, Cashflow Type, Lot ID, Lot Allocations,
    Decision ID) are written only when the file already carries them or the file
    is new; a legacy five-column ledger is never rewritten and stays valid.
    """
    try:
        filepath.parent.mkdir(parents=True, exist_ok=True)
        header = _read_ledger_header(filepath)
        clean_decision_id = decision_id.strip() if isinstance(decision_id, str) else ""
        optional_values = {
            "Fee": _validate_fee(fee),
            "Cashflow Type": _validate_cashflow_type(cashflow_type),
            "Lot ID": lot_id or "",
            "Lot Allocations": lot_allocations or "",
            DECISION_ID_COLUMN: clean_decision_id,
        }
        requested_cols = [col for col, val in optional_values.items() if val]
        missing_cols = [col for col in requested_cols if col not in header]
        if header and missing_cols:
            if not all(col in header for col in OPTIONAL_LEDGER_COLUMNS):
                raise ValueError(
                    f"{filepath} uses the legacy five-column ledger; "
                    f"refusing to append {', '.join(missing_cols)}"
                )
            raise ValueError(
                f"{filepath} ledger header lacks {', '.join(missing_cols)}; "
                "refusing to rewrite existing columns"
            )
        write_header = not header
        if write_header:
            wants_lot_cols = any(optional_values.get(c) for c in OPTIONAL_LEDGER_COLUMNS)
            full_header = list(BASE_LEDGER_COLUMNS)
            if wants_lot_cols or clean_decision_id:
                full_header.extend(OPTIONAL_LEDGER_COLUMNS)
            if clean_decision_id:
                full_header.append(DECISION_ID_COLUMN)
        else:
            full_header = header
        needs_leading_newline = not write_header and _file_missing_trailing_newline(filepath)
        with filepath.open("a", encoding="utf-8", newline="") as csvfile:
            writer = csv.writer(csvfile)
            if write_header:
                writer.writerow(full_header)
            elif needs_leading_newline:
                csvfile.write("\n")
            row = [
                (trade_date or market_today()).strftime("%m/%d/%Y"),
                order_type,
                ticker,
                _decimal_to_string(shares),
                _decimal_to_string(price),
            ]
            row.extend(optional_values.get(column, "") for column in full_header[5:])
            writer.writerow(row)
        logging.debug(f"Recorded {order_type.lower()} transaction in {filepath}")
    except OSError as exc:
        logging.error(f"Unable to record transaction in {filepath}: {exc}")
        raise


def _count_identical_rows(
    filepath: Path, ticker: str, shares: Decimal, price: Decimal, trade_date: date
) -> int:
    """
    Count existing ledger rows identical to the fill on its execution date.

    Mirrors the replay occurrence counter, which keys on
    (trade date, quantity, executed price) regardless of order type.
    """
    day = trade_date.strftime("%m/%d/%Y")
    shares_text = reconcile_holdings.format_decimal(shares)
    price_text = reconcile_holdings.format_decimal(price)
    count = 0
    if not filepath.exists() or filepath.stat().st_size == 0:
        return 0
    with filepath.open("r", encoding="utf-8", newline="") as csvfile:
        reader = csv.reader(csvfile)
        next(reader, None)
        for row in reader:
            if len(row) < 5:
                continue
            if row[0].strip() != day or row[2].strip().upper() != ticker:
                continue
            try:
                if (
                    reconcile_holdings.format_decimal(Decimal(row[3].strip())) == shares_text
                    and reconcile_holdings.format_decimal(Decimal(row[4].strip())) == price_text
                ):
                    count += 1
            except InvalidOperation:
                continue
    return count


def generate_lot_id(
    filepath: Path, ticker: str, shares: Decimal, price: Decimal, trade_date: Optional[date] = None
) -> str:
    """Stable internal lot hash for a buy, matching the replay's occurrence rule."""
    day = trade_date or market_today()
    occurrence = _count_identical_rows(filepath, ticker, shares, price, day)
    return reconcile_holdings.stable_lot_id(
        day.isoformat(),
        ticker,
        reconcile_holdings.format_decimal(shares),
        reconcile_holdings.format_decimal(price),
        occurrence,
    )


def candidate_lots(
    ticker: str,
    transactions_path: Path = DEFAULT_TRANSACTIONS_FILE_PATH,
    splits_path: Path = DEFAULT_SPLITS_FILE_PATH,
) -> List[reconcile_holdings.OpenLot]:
    """Open replayed lots for a ticker; empty when the ledger cannot be replayed."""
    try:
        transactions = reconcile_holdings.load_transactions(transactions_path)
        splits = reconcile_holdings.load_splits(splits_path)
        report = reconcile_holdings.replay_report(transactions, splits)
    except (OSError, ValueError) as exc:
        logging.warning(f"Unable to replay ledger for lot candidates: {exc}")
        return []
    position = report.positions.get(ticker)
    if position is None:
        return []
    return [lot for lot in position.lots.values() if lot.quantity > 0]


def parse_allocation_selection(
    raw: str,
    candidates: List[reconcile_holdings.OpenLot],
    shares_to_sell: Decimal,
) -> Dict[str, Decimal]:
    """
    Parse '1:5;3:2' (1-based candidate indexes) or 'lot_id:qty;...' into a
    full allocation of shares_to_sell. Raises ValueError on any invalid input.
    """
    allocations: Dict[str, Decimal] = {}
    for entry in raw.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        token, separator, quantity_raw = entry.partition(":")
        if not separator or not token.strip() or not quantity_raw.strip():
            raise ValueError(f"Invalid allocation entry: {entry!r}")
        token = token.strip()
        quantity = Decimal(quantity_raw.strip())
        if quantity <= 0:
            raise ValueError(f"Allocation quantity must be positive: {entry!r}")
        if token.isdigit():
            index = int(token)
            if not 1 <= index <= len(candidates):
                raise ValueError(f"Candidate index out of range: {token}")
            lot_id = candidates[index - 1].lot_id
        else:
            lot_id = token
            if all(lot.lot_id != lot_id for lot in candidates):
                raise ValueError(f"Unknown lot id: {lot_id}")
        allocations[lot_id] = allocations.get(lot_id, Decimal("0")) + quantity
    total = sum(allocations.values(), Decimal("0"))
    if total != shares_to_sell:
        raise ValueError(
            f"Allocations sum to {reconcile_holdings.format_decimal(total)}, "
            f"but the sell is for {reconcile_holdings.format_decimal(shares_to_sell)} shares"
        )
    available = {lot.lot_id: lot.quantity for lot in candidates}
    for lot_id, quantity in allocations.items():
        if quantity > available[lot_id]:
            raise ValueError(
                f"Allocation for {lot_id} exceeds open quantity "
                f"{reconcile_holdings.format_decimal(available[lot_id])}"
            )
    return allocations


def prompt_for_allocations(
    ticker: str, shares_to_sell: Decimal, candidates: List[reconcile_holdings.OpenLot]
) -> Optional[Dict[str, Decimal]]:
    """
    Interactive candidate-lot prompt. Returns a full allocation, {} for the
    pro-rata aggregate fallback, or None when the user aborts.
    """
    print(f"Open lots for {ticker}:")
    for index, lot in enumerate(candidates, 1):
        print(
            f"  {index}. {lot.lot_id}  qty={reconcile_holdings.format_decimal(lot.quantity)}  "
            f"unit_cost={reconcile_holdings.format_decimal(lot.unit_cost)}"
        )
    print(
        "Enter allocations as '1:5;3:2', lot ids 'lot_abc:5', or "
        "'a' for the pro-rata aggregate fallback."
    )
    while True:
        try:
            raw = input("Lot allocations: ")
        except EOFError:
            print()
            return None
        selection = raw.strip()
        if not selection or selection.lower() in (AGGREGATE_FALLBACK, "a"):
            return {}
        try:
            return parse_allocation_selection(selection, candidates, shares_to_sell)
        except (ValueError, InvalidOperation) as exc:
            print(f"Invalid allocation: {exc}")


def resolve_sell_allocations(
    ticker: str,
    shares_to_sell: Decimal,
    allocations_arg: Optional[str],
    transactions_path: Path = DEFAULT_TRANSACTIONS_FILE_PATH,
    splits_path: Path = DEFAULT_SPLITS_FILE_PATH,
) -> Optional[Dict[str, Decimal]]:
    """
    Decide the lot allocation for a sell.

    Returns a full allocation dict, {} for the unallocated legacy/pro-rata
    path, or None when the sell must be aborted.
    """
    candidates = candidate_lots(ticker, transactions_path, splits_path)
    if not candidates:
        return {}
    if allocations_arg:
        try:
            return parse_allocation_selection(allocations_arg, candidates, shares_to_sell)
        except (ValueError, InvalidOperation) as exc:
            logging.error(f"Invalid --allocations: {exc}")
            return None
    if sys.stdin.isatty():
        return prompt_for_allocations(ticker, shares_to_sell, candidates)
    logging.warning(
        f"{ticker} has {len(candidates)} open lots but stdin is not a TTY; "
        "recording an unallocated legacy sell (pro-rata estimate). "
        "Pass --allocations to assign lots non-interactively."
    )
    return {}


def _convert_list_format(loaded_data: list, filepath: Path) -> HoldingsType:
    print(f"Note: Converting holdings data from list format in {filepath} to dictionary format.")
    holdings_dict: HoldingsType = {}
    for item in loaded_data:
        ticker = item.get("ticker")
        shares = item.get("shares")
        cost = item.get("cost")
        if ticker and shares is not None and cost is not None:
            holdings_dict[ticker.upper()] = {
                "shares": Decimal(str(shares)),
                "average_price": Decimal(str(cost)),
            }
    save_holdings(filepath, holdings_dict)
    return holdings_dict


def _process_dict_format(loaded_data: dict) -> HoldingsType:
    for _ticker, details in loaded_data.items():
        if "shares" in details:
            details["shares"] = Decimal(str(details["shares"]))
        if "average_price" in details:
            details["average_price"] = Decimal(str(details["average_price"]))
    return loaded_data


def load_holdings(filepath: Path) -> HoldingsType:
    if not filepath.exists():
        logging.info(f"Holdings file {filepath} not found. Starting with empty holdings.")
        return {}
    try:
        with filepath.open("r", encoding="utf-8") as f:
            loaded_data = json.load(f)

        if isinstance(loaded_data, list):
            return _convert_list_format(loaded_data, filepath)
        elif isinstance(loaded_data, dict):
            return _process_dict_format(loaded_data)
        else:
            logging.warning(
                f"Holdings file {filepath} contains data in an unexpected format. Starting with empty holdings."
            )
            return {}
    except (json.JSONDecodeError, IOError) as e:
        logging.error(f"Error loading holdings file {filepath}: {e}. Starting with empty holdings.")
        return {}
    except InvalidOperation as e:
        logging.error(
            f"Error converting value to Decimal in {filepath}: {e}. Please check file content. Starting with empty holdings."
        )
        return {}


def save_holdings(
    filepath: Path, data: HoldingsType, *, precision: Decimal = Decimal("0.000001")
) -> None:
    try:
        serializable_data: Dict[str, Dict[str, str]] = {}
        for ticker, details in data.items():
            serializable_data[ticker] = {
                "shares": str(details["shares"]),
                "average_price": format(details["average_price"].quantize(precision), "f"),
            }
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with filepath.open("w", encoding="utf-8") as f:
            json.dump(serializable_data, f, indent=4)
            f.write("\n")
        logging.debug(f"Holdings updated successfully in {filepath}")
    except IOError as e:
        logging.error(f"Error saving holdings file {filepath}: {e}")
        raise


def buy_shares(
    holdings: HoldingsType, ticker: str, shares_bought_str: str, purchase_price_str: str
) -> Optional[Tuple[str, Decimal, Decimal]]:
    ticker = ticker.upper()
    try:
        shares_bought = Decimal(shares_bought_str)
        purchase_price = Decimal(purchase_price_str)
    except InvalidOperation:
        logging.error("Shares and price must be valid numbers.")
        return None

    if (
        not shares_bought.is_finite()
        or not purchase_price.is_finite()
        or shares_bought <= 0
        or purchase_price < 0
    ):
        logging.error("Number of shares must be positive, and price must be non-negative.")
        return None

    if ticker in holdings:
        new_total_shares, new_average_price = purchase_balance(
            holdings[ticker], shares_bought, purchase_price, Decimal(0)
        )
        holdings[ticker]["shares"] = new_total_shares
        holdings[ticker]["average_price"] = new_average_price
        logging.info(f"Bought {shares_bought} shares of {ticker} at ${purchase_price:.2f}.")
        logging.info(
            f"New holding for {ticker}: {new_total_shares} shares at average price ${new_average_price:.2f}."
        )
    else:
        holdings[ticker] = {"shares": shares_bought, "average_price": purchase_price}
        logging.info(
            f"Added new ticker {ticker}: Bought {shares_bought} shares at ${purchase_price:.2f}."
        )
        print(
            f"\nNew ticker {ticker} added. Run with --init to auto-graduate watchlist, "
            f"sync configs, checkpoints, baseline, and alerts, or run manually:\n"
            f"  venv/bin/python -m scripts.data.update_fund_data\n"
            f"  venv/bin/python -m scripts.analysis.scenario_checkpoints --ticker {ticker} --apply\n"
            f"  venv/bin/python -m scripts.analysis.sync_configs --ticker {ticker}\n"
            f"  venv/bin/python scripts/portfolio/reconcile_holdings.py --create-baseline\n"
            f"  # Add assets/logos/{ticker.lower()}.png and a TICKER_TO_LOGO_MAP entry in js/config.js"
        )
    return (ticker, shares_bought, purchase_price)


def purchase_balance(
    position: Dict[str, Decimal], shares: Decimal, price: Decimal, fee: Decimal
) -> Tuple[Decimal, Decimal]:
    current = position.get("shares", Decimal(0))
    total = current + shares
    cost = current * position.get("average_price", Decimal(0)) + shares * price + fee
    return total, cost / total


def sell_shares(
    holdings: HoldingsType, ticker: str, shares_sold_str: str, sell_price_str: str
) -> Optional[Tuple[str, Decimal, Decimal]]:
    ticker = ticker.upper()
    try:
        shares_sold = Decimal(shares_sold_str)
        sell_price = Decimal(sell_price_str)
    except InvalidOperation:
        logging.error("Shares and price must be valid numbers.")
        return None

    if (
        not shares_sold.is_finite()
        or not sell_price.is_finite()
        or shares_sold <= 0
        or sell_price < 0
    ):
        logging.error(
            "Number of shares to sell must be positive, and sell price must be non-negative."
        )
        return None

    if ticker not in holdings:
        logging.error(f"Ticker {ticker} not found in holdings.")
        return None

    current_shares = holdings[ticker]["shares"]
    current_avg_price = holdings[ticker]["average_price"]

    if shares_sold > current_shares:
        logging.error(
            f"Cannot sell {shares_sold} shares of {ticker}. You only own {current_shares} shares."
        )
        return None

    profit_loss_per_share = sell_price - current_avg_price
    total_profit_loss = profit_loss_per_share * shares_sold
    remaining_shares = current_shares - shares_sold

    logging.info(f"Sold {shares_sold} shares of {ticker} at ${sell_price:.2f}.")
    logging.info(f"Realized P/L for this transaction: ${total_profit_loss:.2f}.")

    if remaining_shares == Decimal("0"):
        del holdings[ticker]
        logging.info(f"All shares of {ticker} sold. Ticker removed from holdings.")
    else:
        holdings[ticker]["shares"] = remaining_shares
        logging.info(
            f"Remaining holding for {ticker}: {remaining_shares} shares at average price ${current_avg_price:.2f}."
        )
    return (ticker, shares_sold, sell_price)


def list_holdings(holdings: HoldingsType, *, projected: bool = False) -> None:
    if not holdings:
        logging.info("No holdings to display.")
        return

    logging.info(
        "\nProjected holdings including pending fills" if projected else "\nCurrent Holdings:"
    )
    header = f"{'Ticker':<10} {'Shares':>15} {'Avg. Price':>15} {'Cost Basis':>15}"
    separator = "-" * len(header)
    logging.info(separator)
    logging.info(header)
    logging.info(separator)
    total_portfolio_value_at_cost = Decimal("0")
    for ticker, data in sorted(holdings.items()):
        shares = data["shares"]
        avg_price = data["average_price"]
        cost_basis = shares * avg_price
        total_portfolio_value_at_cost += cost_basis
        average = f"${avg_price:.6f}" if projected else f"${avg_price:.2f}"
        logging.info(f"{ticker:<10} {str(shares):>15} {average:>15} {f'${cost_basis:.2f}':>15}")
    logging.info(separator)
    logging.info(f"Total Portfolio Value (at cost): ${total_portfolio_value_at_cost:.2f}")
    logging.info(separator)


def remove_from_watchlist(ticker: str, watchlist_path: Path = DEFAULT_WATCHLIST_PATH) -> bool:
    """Remove ticker from watchlist.json if present; return True if removed."""
    if not watchlist_path.exists():
        return False
    try:
        payload = json.loads(watchlist_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logging.warning(f"Could not read watchlist file {watchlist_path}: {exc}")
        return False
    if not isinstance(payload, dict):
        return False
    raw_tickers = payload.get("tickers")
    if not isinstance(raw_tickers, list):
        return False

    symbol = ticker.upper()
    normalized = sorted({str(t).strip().upper() for t in raw_tickers if str(t).strip()})
    if symbol not in normalized:
        return False

    payload["tickers"] = [t for t in normalized if t != symbol]
    watchlist_path.write_text(json.dumps(payload, indent=4) + "\n", encoding="utf-8")
    logging.info(f"Removed {symbol} from watchlist {watchlist_path}.")
    return True


def _run_module_step(module_args: List[str]) -> bool:
    """Run a repository Python module step and return True on exit code 0."""
    cmd = [sys.executable, "-m", *module_args]
    proc = subprocess.run(cmd, cwd=BASE_DIR, check=False)
    if proc.returncode != 0:
        logging.warning(f"Step failed ({proc.returncode}): {' '.join(cmd)}")
        return False
    return True


def _has_logo_map_entry(ticker: str, js_config_path: Path) -> bool:
    if not js_config_path.exists():
        return False
    text = js_config_path.read_text(encoding="utf-8")
    return any(token in text for token in (f"    {ticker}:", f"'{ticker}':", f'"{ticker}":'))


def audit_initiation_followups(
    ticker: str,
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    risk_policy_path: Path = DEFAULT_RISK_POLICY_PATH,
    logos_dir: Path = DEFAULT_LOGOS_DIR,
    js_config_path: Path = DEFAULT_JS_CONFIG_PATH,
) -> List[str]:
    """Return human/agent follow-up reminders after initiating a new holding."""
    symbol = ticker.upper()
    notes: List[str] = []

    logo_file = logos_dir / f"{symbol.lower()}.png"
    if not logo_file.exists():
        notes.append(f"Add logo asset: assets/logos/{symbol.lower()}.png")
    if not _has_logo_map_entry(symbol, js_config_path):
        notes.append(f"Add TICKER_TO_LOGO_MAP.{symbol} entry in js/config.js")

    config_path = analysis_dir / f"{symbol}.json"
    if not config_path.exists():
        notes.append(
            f"No analysis config at data/analysis/{symbol}.json — run /watchlist-add {symbol} "
            f"(or /deep-research + /thesis-update) to create thesis & scenarios."
        )
        return notes

    try:
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        max_weight = (
            cfg.get("position", {}).get("constraints", {}).get("maxWeight")
            if isinstance(cfg, dict)
            else None
        )
        if isinstance(max_weight, (int, float)) and max_weight <= 0.05:
            notes.append(
                f"position.constraints.maxWeight is {max_weight:.2f} (probation_watchlist); "
                f"review tier promotion with user sign-off to avoid CAP_BREACH alerts."
            )
    except (OSError, json.JSONDecodeError):
        pass

    if risk_policy_path.exists():
        try:
            policy = json.loads(risk_policy_path.read_text(encoding="utf-8"))
            clusters = policy.get("thematicClusters", []) if isinstance(policy, dict) else []
            in_cluster = any(
                symbol in (c.get("tickers") or []) for c in clusters if isinstance(c, dict)
            )
            if not in_cluster:
                notes.append(
                    f"Check if {symbol} belongs in a thematicClusters entry in "
                    f"data/analysis/risk_policy.json."
                )
        except (OSError, json.JSONDecodeError):
            pass

    notes.append(
        f"Run /initiate-position {symbol} (or /thesis-update {symbol}) to log the BUY entry "
        f"in decision_journal and update docs/thesis/{symbol}.md from WATCH to held."
    )
    return notes


def graduate_new_holding(
    ticker: str,
    *,
    watchlist_path: Path = DEFAULT_WATCHLIST_PATH,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    risk_policy_path: Path = DEFAULT_RISK_POLICY_PATH,
    logos_dir: Path = DEFAULT_LOGOS_DIR,
    js_config_path: Path = DEFAULT_JS_CONFIG_PATH,
    step_runner: Optional[Callable[[List[str]], bool]] = None,
) -> Dict[str, object]:
    """Run deterministic post-buy graduation steps for a newly initiated ticker."""
    symbol = ticker.upper()
    runner = step_runner or _run_module_step
    removed_from_watchlist = remove_from_watchlist(symbol, watchlist_path)

    steps_to_run: List[List[str]] = [
        ["scripts.data.update_fund_data"],
        ["scripts.portfolio.reconcile_holdings", "--create-baseline"],
    ]
    if (analysis_dir / f"{symbol}.json").exists():
        steps_to_run.extend(
            [
                ["scripts.analysis.sync_configs", "--ticker", symbol],
                ["scripts.analysis.scenario_checkpoints", "--ticker", symbol, "--apply"],
                ["scripts.analysis.sync_configs", "--ticker", symbol],
                ["scripts.analysis.risk_alerts", "--write"],
            ]
        )

    failed_steps = [" ".join(step) for step in steps_to_run if not runner(step)]
    followups = audit_initiation_followups(
        symbol,
        analysis_dir=analysis_dir,
        risk_policy_path=risk_policy_path,
        logos_dir=logos_dir,
        js_config_path=js_config_path,
    )

    print(f"\nPost-initiation summary for {symbol}:")
    print(f"  - watchlist.json removed: {removed_from_watchlist}")
    print(f"  - pipeline steps run: {len(steps_to_run) - len(failed_steps)}/{len(steps_to_run)}")
    if failed_steps:
        print(f"  - failed steps: {', '.join(failed_steps)}")
    if followups:
        print("  - remaining manual/agent follow-ups:")
        for item in followups:
            print(f"    * {item}")

    return {
        "ticker": symbol,
        "watchlist_removed": removed_from_watchlist,
        "steps_run": len(steps_to_run),
        "failed_steps": failed_steps,
        "followups": followups,
    }


def _cashflow_type_arg(raw: str) -> str:
    normalized = raw.strip().title()
    if normalized not in ("External", "Internal"):
        raise argparse.ArgumentTypeError('Cashflow Type must be "External" or "Internal"')
    return normalized


def _allocations_to_string(allocations: Dict[str, Decimal]) -> str:
    return ";".join(
        f"{lot_id}:{reconcile_holdings.format_decimal(quantity)}"
        for lot_id, quantity in sorted(allocations.items())
    )


def _validate_decision(args: argparse.Namespace) -> None:
    if args.decision_id is None:
        return
    from scripts.analysis.decision_attribution import (
        _collect_journal_index,
        _match_fill_to_decision,
        load_analysis_universe,
    )

    configs, _, _ = load_analysis_universe(DEFAULT_ANALYSIS_DIR)
    fill = {
        "decisionId": args.decision_id.strip(),
        "ticker": args.ticker.upper(),
        "tradeDate": args.trade_date,
        "side": args.command.title(),
    }
    _, match = _match_fill_to_decision(fill, *_collect_journal_index(configs))
    if match != "explicit":
        raise ValueError(
            "Decision ID must identify one earlier journal entry for this ticker and side"
        )


def _extend_ledger(path: Path) -> None:
    """Upgrade recognized headers in a staged copy without inferring prior links."""
    full = BASE_LEDGER_COLUMNS + OPTIONAL_LEDGER_COLUMNS + [DECISION_ID_COLUMN]
    rows = []
    if path.exists() and path.stat().st_size:
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader)
            full.extend(name for name in REINVESTMENT_COLUMNS if name in header)
            if (
                header[:5] != BASE_LEDGER_COLUMNS
                or not set(header) <= set(full)
                or len(set(header)) != len(header)
            ):
                raise ValueError("Unrecognized transactions header")
            for row in reader:
                if len(row) != len(header):
                    raise ValueError("Invalid transactions row width")
                fields = dict(zip(header, row, strict=True))
                rows.append([fields.get(column, "") for column in full])
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(full)
        writer.writerows(rows)


def _contents(path: Path) -> Optional[bytes]:
    return path.read_bytes() if path.exists() else None


def _stage_trade(args: argparse.Namespace) -> Optional[str]:
    ledger, book = args.transactions, args.file
    if ledger.resolve() == book.resolve() or ledger.is_symlink() or book.is_symlink():
        raise ValueError("Expected two distinct regular ledger and holdings paths")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    lock = ledger.with_name("." + ledger.name + ".trade-lock")
    lock.mkdir()
    try:
        return _commit_trade(args, ledger, book)
    finally:
        lock.rmdir()


def _extend_with_anchor(args: argparse.Namespace, staged: Path, anchor: Path) -> Optional[Path]:
    """Check the old financial anchor before changing its transaction digest only."""
    if not anchor.exists():
        _extend_ledger(staged)
        return None
    if anchor.is_symlink() or anchor.resolve() in {
        args.file.resolve(),
        args.transactions.resolve(),
    }:
        raise ValueError("Invalid baseline path")
    baseline = reconcile_holdings.load_baseline(anchor)
    if reconcile_holdings.validate_baseline(baseline, staged, args.splits):
        raise ValueError("Cannot extend a stale holdings baseline")
    _extend_ledger(staged)
    data = json.loads(anchor.read_bytes())
    data["transactions"]["sha256"] = reconcile_holdings.hash_data_row_prefix(
        staged, baseline.transactions.row_count
    )
    new_anchor = staged.with_name("baseline.json")
    new_anchor.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    shutil.copymode(anchor, new_anchor)
    logging.info("Refreshing only the baseline transaction checksum for the extended schema")
    return new_anchor


def _commit_trade(args: argparse.Namespace, ledger: Path, book: Path) -> Optional[str]:
    originals = _contents(ledger), _contents(book)
    book.parent.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(dir=ledger.parent) as tx,
        tempfile.TemporaryDirectory(dir=book.parent) as positions,
    ):
        staged = argparse.Namespace(**vars(args))
        staged.transactions = Path(tx) / "ledger.csv"
        staged.file = Path(positions) / "holdings.json"
        if originals[0] is not None:
            staged.transactions.write_bytes(originals[0])
            shutil.copymode(ledger, staged.transactions)
        if originals[1] is not None:
            raw = json.loads(originals[1])
            if not isinstance(raw, (dict, list)):
                raise ValueError("Invalid holdings format")
            if isinstance(raw, dict):
                _process_dict_format(raw)
            elif any(
                not row.get("ticker") or row.get("cost") is None or row.get("shares") is None
                for row in raw
            ):
                raise ValueError("Incomplete legacy holdings")
            staged.file.write_bytes(originals[1])
            shutil.copymode(book, staged.file)
        anchor = ledger.with_name("holdings_baseline.json")
        old_anchor = _contents(anchor) if args.extend_ledger else None
        new_anchor = (
            _extend_with_anchor(args, staged.transactions, anchor) if args.extend_ledger else None
        )
        ticker = _trade(staged)
        if ticker is None:
            return None
        if originals != (_contents(ledger), _contents(book)):
            raise ValueError("Holdings or transactions changed during trade")
        # Keep a rollback copy on the same filesystem until both replacements finish.
        backup = Path(tx) / "previous.csv"
        if originals[0] is not None:
            backup.write_bytes(originals[0])
            shutil.copymode(ledger, backup)
        saved_anchor = Path(tx) / "previous-baseline.json"
        if args.extend_ledger and old_anchor != _contents(anchor):
            raise ValueError("Holdings baseline changed during trade")
        if new_anchor is not None:
            shutil.copy2(anchor, saved_anchor)
        staged.transactions.replace(ledger)
        try:
            if new_anchor is not None:
                new_anchor.replace(anchor)
            staged.file.replace(book)
        except OSError:
            if originals[0] is None:
                ledger.unlink()
            else:
                backup.replace(ledger)
            if new_anchor is not None and not new_anchor.exists():
                saved_anchor.replace(anchor)
            raise
        if new_anchor is not None:
            logging.warning(
                "Baseline financial values are unchanged. Verify the new trade and holdings "
                "before explicitly refreshing %s. Anchored reconciliation can report "
                "a share mismatch until then.",
                anchor,
            )
        return ticker


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Manage your stock holdings.")
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_HOLDINGS_FILE_PATH,
        help=f"Path to the holdings JSON file (default: {DEFAULT_HOLDINGS_FILE_PATH})",
    )
    parser.add_argument(
        "--transactions",
        type=Path,
        default=DEFAULT_TRANSACTIONS_FILE_PATH,
        help=f"Path to the transactions CSV file (default: {DEFAULT_TRANSACTIONS_FILE_PATH})",
    )
    parser.add_argument(
        "--splits",
        type=Path,
        default=DEFAULT_SPLITS_FILE_PATH,
        help=f"Path to the split history CSV file (default: {DEFAULT_SPLITS_FILE_PATH})",
    )

    subparsers = parser.add_subparsers(
        dest="command", required=True, help="Choose a holdings action"
    )

    buy_parser = subparsers.add_parser("buy", help="Record a buy transaction")
    buy_parser.add_argument("ticker", type=str, help="Ticker (e.g., AAPL)")
    buy_parser.add_argument("shares", type=str, help="Shares (can be fractional)")
    buy_parser.add_argument("price", type=str, help="Price per share")
    buy_parser.add_argument("--fee", type=str, default=None, help="Transaction fee (non-negative)")
    buy_parser.add_argument(
        "--cashflow-type",
        type=_cashflow_type_arg,
        default=None,
        help='Classify the fill as External or Internal',
    )
    buy_parser.add_argument(
        "--decision-id",
        type=str,
        default=None,
        help="Optional decision_journal linkage ID (e.g. ANET:2026-12-09:BUY)",
    )
    buy_parser.add_argument(
        "--init",
        action="store_true",
        help="Run post-initiation graduation (remove from watchlist, sync configs, checkpoints, baseline, alerts)",
    )

    sell_parser = subparsers.add_parser("sell", help="Record a sell transaction")
    sell_parser.add_argument("ticker", type=str, help="Ticker (e.g., AAPL)")
    sell_parser.add_argument("shares", type=str, help="Shares (can be fractional)")
    sell_parser.add_argument("price", type=str, help="Price per share")
    sell_parser.add_argument("--fee", type=str, default=None, help="Transaction fee (non-negative)")
    sell_parser.add_argument(
        "--cashflow-type",
        type=_cashflow_type_arg,
        default=None,
        help='Classify the fill as External or Internal',
    )
    sell_parser.add_argument(
        "--decision-id",
        type=str,
        default=None,
        help="Optional decision_journal linkage ID (e.g. ANET:2026-12-09:TRIM)",
    )
    sell_parser.add_argument(
        "--allocations",
        type=str,
        default=None,
        help=(
            "Lot allocations for this sell, e.g. 'lot_abc:5;lot_def:3' or "
            "1-based candidate indexes '1:5;2:3'. Without it, a TTY session "
            "prompts for candidate lots; non-interactive sessions fall back to "
            "an unallocated legacy sell."
        ),
    )

    subparsers.add_parser("list", help="List current holdings including pending fills")
    subparsers.add_parser("pending", help="Review fills awaiting a financial refresh")
    subparsers.add_parser("apply", help="Apply the batch locally after the close")

    for trade_parser in (buy_parser, sell_parser):
        trade_parser.add_argument(
            "--date",
            "--trade-date",
            dest="trade_date",
            type=date.fromisoformat,
            help="Broker trade date YYYY-MM-DD (default New York today)",
        )
        trade_parser.add_argument(
            "--extend-ledger",
            action="store_true",
            help="Add optional columns and refresh only the adjacent baseline transaction checksum",
        )
    args = parser.parse_args(argv)
    repo_ledger = args.transactions.resolve() == DEFAULT_TRANSACTIONS_FILE_PATH
    repo_book = args.file.resolve() == DEFAULT_HOLDINGS_FILE_PATH
    if args.command in ("buy", "sell"):
        today = market_today()
        explicit_date = args.trade_date is not None
        args.trade_date = args.trade_date or today
        if (explicit_date or repo_ledger) and (
            args.trade_date > today or not is_session(args.trade_date)
        ):
            parser.error(
                f"{args.trade_date} is not a past or current US session. "
                "Use --date YYYY-MM-DD from the broker confirmation."
            )
        _validate_decision(args)

    if repo_ledger and repo_book:
        from scripts.portfolio import pending_trades

        try:
            pending_trades.run(args, BASE_DIR)
        except (ValueError, OSError) as exc:
            parser.exit(1, f"Holdings: {exc}\n")
        return
    if args.command in ("pending", "apply"):
        parser.error("Pending trades use the repository holdings and transactions paths")
    if args.command == "list":
        list_holdings(load_holdings(args.file))
        return
    if repo_ledger or repo_book:
        parser.error(
            "For custom trades supply both --file and --transactions outside the released pair"
        )
    ticker = _stage_trade(args)
    if ticker and args.command == "buy" and args.init:
        graduate_new_holding(ticker)


def _trade(args: argparse.Namespace) -> Optional[str]:
    holdings = load_holdings(args.file)

    if args.command == "buy":
        result = buy_shares(holdings, args.ticker, args.shares, args.price)
        if result:
            ticker, shares_bought, purchase_price = result
            lot_id = generate_lot_id(
                args.transactions, ticker, shares_bought, purchase_price, args.trade_date
            )
            header = _read_ledger_header(args.transactions)
            persist_lot = not header or all(column in header for column in OPTIONAL_LEDGER_COLUMNS)
            if not persist_lot:
                logging.info(
                    f"Ledger uses the legacy five-column format; "
                    f"generated lot id {lot_id} is not persisted."
                )
            save_holdings(args.file, holdings)
            record_transaction(
                "Buy",
                ticker,
                shares_bought,
                purchase_price,
                args.transactions,
                fee=args.fee,
                cashflow_type=args.cashflow_type,
                lot_id=lot_id if persist_lot else None,
                decision_id=args.decision_id,
                trade_date=args.trade_date,
            )
            return ticker
    elif args.command == "sell":
        try:
            shares_to_sell = Decimal(args.shares)
        except InvalidOperation:
            logging.error("Shares must be a valid number.")
            return None
        allocations = resolve_sell_allocations(
            args.ticker.upper(),
            shares_to_sell,
            args.allocations,
            args.transactions,
            args.splits,
        )
        if allocations is None:
            return None
        result = sell_shares(holdings, args.ticker, args.shares, args.price)
        if result:
            ticker, shares_sold, sell_price = result
            save_holdings(args.file, holdings)
            record_transaction(
                "Sell",
                ticker,
                shares_sold,
                sell_price,
                args.transactions,
                fee=args.fee,
                cashflow_type=args.cashflow_type,
                lot_allocations=_allocations_to_string(allocations) or None,
                decision_id=args.decision_id,
                trade_date=args.trade_date,
            )
            return ticker
    return None


if __name__ == "__main__":
    main()
