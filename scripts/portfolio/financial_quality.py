"""Independently check the bounded legacy exceptions before sealing a financial release."""

from __future__ import annotations

import hashlib
import math
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

import pandas as pd

from scripts.portfolio import manual_fills, nominal_history
from scripts.portfolio import reconcile_holdings as lots
from scripts.portfolio.archive_units import PROXY_CHECKPOINT, pending_reviews, proxy_records
from scripts.utils.market_sessions import sessions

# Limits apply only to the reviewed source rows. A routine refresh cannot renew them.
REVIEW_BY = date(2027, 1, 28)
LEGACY_ROWS = 2722
TRADE_PREFIX = "c5ac6d504af4f9415c5ab92ba47194120636d98887204d460ab4676d6ce4deb2"
NOMINAL_DIGEST = "700c97a741bd7a6cab3d4c3ca8bc75e8f12b43c140cdc8ea006ea1a9b8b5a4d1"
PROXY_DIGEST = "8bd861502bda6a5801bd654e85a01a68a85beac959e1878e83b90f1c9538d936"
ACCEPTED_LEGACY_ARCHIVE_UNITS = frozenset({"HHH", "LH", "VMVAX", "VSIAX", "VTPSX"})
PROXY_ARCHIVE_UNITS = frozenset({"VFFSX", "VIEIX"})
COUNTS = {"missing_fees": 2722, "assumed_funding": 2695, "off_session": 28}
COST_LIMITS = {
    # Broker confirmed $56.96 on 1,956.0234 shares at 2026-12-31 close (estimated lots).
    "ANET": "23699.611737",
    "GOOG": "20.942256",
    "NVDA": "0.000856",
    "PDD": "1815.768005",
    "VT": "18296.059317",
}
DUST = {
    ("TSLA", "2023-11-22"): 0.000047,
    ("VIEIX", "2024-12-18"): 0.000001,
    ("COST", "2025-01-10"): 0.00074,
    ("MSFT", "2025-02-07"): 0.0006,
    ("WM", "2025-02-20"): 0.00084,
}


def check_trades(path: Path, counts: dict[str, int]) -> None:
    if lots.hash_data_row_prefix(path, LEGACY_ROWS) != TRADE_PREFIX:
        raise ValueError("Historical trades changed. Reconcile the reviewed exceptions.")
    manual = manual_fills.defaults(path, LEGACY_ROWS)
    for key, limit in COUNTS.items():
        if counts[key] != limit + manual.get(key, 0):
            raise ValueError(f"Changed {key} exceptions. Provide the original trade evidence.")


def cost_differences(data: Path) -> dict[str, str]:
    with localcontext() as context:
        context.prec = lots.REPLAY_DECIMAL_PRECISION
        return _cost_differences(data)


class CostReviewRequired(ValueError):
    """A known legacy holding exceeds its reviewed estimate."""


def _confirmed_estimate(
    data: Path,
    anchor: lots.BaselineLot,
    current: lots.Position,
) -> bool:
    """Reproduce the confirmed estimate without giving later positions a higher limit."""
    broker = anchor.broker
    if broker is None or broker.ticker != anchor.ticker or current.cost_quality != "ESTIMATED":
        return False
    ledger, splits = data / "transactions.csv", data / "split_history.csv"
    history = lots.load_transactions(ledger)
    rows = broker.transactions.row_count
    if (
        not 0 < rows <= len(history)
        or lots.hash_data_row_prefix(ledger, rows) != broker.transactions.sha256
        or broker.splits.row_count > lots.count_data_rows(splits)
        or lots.hash_data_row_prefix(splits, broker.splits.row_count) != broker.splits.sha256
    ):
        return False
    confirmed_splits = lots.load_splits(splits, row_limit=broker.splits.row_count)
    original = lots.replay_lots(history[:rows], confirmed_splits).get(anchor.ticker)
    if (
        original is None
        or original.cost_quality != "ESTIMATED"
        or abs(original.shares - broker.quantity) > lots.ACTIVE_SHARE_TOLERANCE
        or not original.lots.keys() & current.lots.keys()
    ):
        return False
    confirmed_cost = broker.quantity * broker.average_price
    if not any(t.security == anchor.ticker for t in history[rows:]):
        # Later splits change units, not total cost. Allow only the rounding
        # introduced by storing the adjusted average to twelve decimal places.
        adjusted = broker.quantity
        for event in lots.load_splits(splits).get(anchor.ticker, []):
            if event not in confirmed_splits.get(anchor.ticker, []):
                adjusted *= event.factor
        if adjusted == broker.quantity:
            return anchor.quantity == adjusted and anchor.total_cost == confirmed_cost
        return abs(anchor.quantity - adjusted) <= lots.ACTIVE_SHARE_TOLERANCE and abs(
            anchor.total_cost - confirmed_cost
        ) <= anchor.quantity * Decimal("5e-13")
    # Compare dollars after fills. Fractional share rounding can move the replayed
    # per-share difference on a buy even when both books add identical cash cost.
    initial_gap = original.total_cost - confirmed_cost
    remaining_gap = current.total_cost - anchor.total_cost
    return initial_gap * remaining_gap > 0 and abs(remaining_gap) <= abs(initial_gap) + Decimal(
        "0.000001"
    )


def _cost_differences(data: Path) -> dict[str, str]:
    ledger, splits = data / "transactions.csv", data / "split_history.csv"
    baseline = lots.load_baseline(data / "holdings_baseline.json")
    report = lots.reconcile_anchored(
        lots.load_transactions(ledger),
        lots.load_splits(splits),
        baseline,
        ledger,
        splits,
    )
    holdings = lots.load_holdings(data / "holdings_details.json")
    report.issues.extend(lots.compare_holdings(report.positions, holdings))
    errors = lots.gate_issues(report)
    if errors:
        raise ValueError(f"Holdings reconciliation failed: {errors[0].code} {errors[0].ticker}")
    differences = {}
    for name, row in holdings.items():
        anchor = baseline.lots[name]
        if (
            anchor.quantity != row["shares"]
            or anchor.total_cost != row["average_price"] * row["shares"]
        ):
            raise ValueError(f"{name}: holdings differ from recorded cost anchor")
        replay = report.positions[name]
        average = replay.average_price
        if average is None or row["average_price"] <= 0:
            raise ValueError(f"{name}: missing cost basis")
        difference = (average - row["average_price"]) * row["shares"]
        if replay.cost_quality != "EXACT":
            if name not in COST_LIMITS:
                raise ValueError(f"{name}: unreviewed cost discrepancy")
            if abs(difference) > Decimal(COST_LIMITS[name]) and not _confirmed_estimate(
                data, anchor, replay
            ):
                if replay.cost_quality != "ESTIMATED":
                    raise ValueError(f"{name}: unreviewed cost discrepancy")
                raise CostReviewRequired(
                    f"{name}: unreviewed cost discrepancy of ${abs(difference):.6f} "
                    f"exceeds the ${COST_LIMITS[name]} estimate limit."
                )
            differences[name] = format(difference, ".6f")
    return differences


def unmatched_sales(adjusted: pd.DataFrame) -> list[dict[str, Any]]:
    """Track residual proceeds by disposal independently of the reported FIFO totals."""
    remaining: dict[str, float] = {}
    residuals = []
    allowed = DUST.copy()
    for row in adjusted.sort_values(["trade_date", "security", "order_type"]).itertuples():
        name = row.security
        quantity = row.adjusted_quantity
        signed = quantity if row.order_type == "Buy" else -quantity
        shares = remaining.get(name, 0.0) + signed
        remaining[name] = max(shares, 0.0)
        if shares >= -1e-9:
            continue
        day = row.trade_date.date().isoformat()
        if -shares > allowed.pop((name, day), 0.0) + 1e-9:
            raise ValueError(f"{name}: unreviewed unmatched sale on {day}")
        residuals.append(
            {
                "security": name,
                "date": day,
                "shares": round(-shares, 9),
                "grossProceedsUSD": round(-shares * row.trade_value / quantity, 8),
            }
        )
    return residuals


def check_coverage(holdings: pd.DataFrame, history: dict) -> None:
    """Include the liquidation session and reject imputed delisted prices."""
    days = sessions(holdings.index[0].date(), holdings.index[-1].date())
    held = holdings.gt(0.01)
    needed = (held | held.shift(fill_value=False)).loc[days]
    labels = days.strftime("%Y-%m-%d")
    for name in needed:
        dates = labels[needed[name].to_numpy()]
        observed = history.get(name, {})
        for day in dates:
            price = observed.get(day)
            if type(price) not in (float, int) or not math.isfinite(price) or price <= 0:
                raise ValueError(f"Missing held session quote for {name} on {day}")


def archive_exceptions(folder: Path) -> dict[str, str]:
    if hashlib.sha256((folder / nominal_history.FILE).read_bytes()).hexdigest() != NOMINAL_DIGEST:
        raise ValueError("Unreviewed nominal close evidence")
    reviews = pending_reviews(folder)
    if set(reviews) != (ACCEPTED_LEGACY_ARCHIVE_UNITS | PROXY_ARCHIVE_UNITS):
        raise ValueError("Archive exceptions changed. Verify the share-unit evidence.")
    return reviews


def proxy_exceptions(folder: Path) -> dict[str, dict[str, Any]]:
    path = folder / PROXY_CHECKPOINT
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != PROXY_DIGEST:
        raise ValueError("Unreviewed proxy valuation evidence")
    records = proxy_records(folder)
    if set(records) != PROXY_ARCHIVE_UNITS:
        raise ValueError("Proxy exceptions changed. Verify the proxy valuation evidence.")
    return {
        name: {
            "status": row["status"],
            "basis": row["basis"],
            "window": row["window"],
            "anchorFactor": row["anchor_factor"],
            "maxResidual": row["max_residual"],
        }
        for name, row in sorted(records.items())
    }


def check_deadline(as_of: date) -> None:
    if as_of > REVIEW_BY:
        raise ValueError(
            "Overdue P1 financial exceptions. Review source evidence before publication."
        )


def check_cost_output(holdings: dict, report: list[dict]) -> list[str]:
    """The aggregate holdings file has no broker lot verification flag."""
    if len(report) != len(holdings) or {row["security"] for row in report} != set(holdings):
        raise ValueError("Incomplete cost report")
    for row in report:
        name = row["security"]
        expected = holdings[name]
        shares = float(expected["shares"])
        price = float(expected["average_price"])
        if not (
            row["cost_quality"] == "UNVERIFIED"
            and abs(row["shares"] - shares) <= float(lots.ACTIVE_SHARE_TOLERANCE)
            and row["cost_basis"] == "holdings_details"
            and math.isclose(row["average_price"], price, rel_tol=1e-12)
            and math.isclose(row["total_cost"], price * row["shares"], rel_tol=1e-12)
        ):
            raise ValueError(f"{name}: inconsistent cost disclosure")
    return sorted(holdings)
