"""Reconcile a checkout offline before publishing the closed equity ledger."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import numpy as np
import pandas as pd

from scripts.pnl.update_daily_pnl import CURRENCIES, DATA, from_ledger
from scripts.portfolio import financial_quality as quality
from scripts.portfolio import manual_fills
from scripts.portfolio.pending_trades import require_empty
from scripts.portfolio.reconcile_holdings import ACTIVE_SHARE_TOLERANCE
from scripts.twrr import step01_load_transactions as trades
from scripts.twrr import step02_apply_splits as splits
from scripts.twrr import step04_compute_holdings as positions
from scripts.twrr.step05_cashflows import compute_flow_legs
from scripts.utils.market_sessions import session_on_or_before

MANIFEST = "output/financial_release.json"
SOURCES = "fund_data.sources.json"
INPUTS = (
    SOURCES,
    "checkpoints/nominal_history.json",
    "transactions.csv",
    "split_history.csv",
    "holdings_details.json",
    "holdings_baseline.json",
    "historical_prices.parquet",
    "historical_prices.json",
    "historical_prices_overrides.parquet",
    "fund_data.json",
    "delisted_tickers.csv",
    "checkpoints/dividend_cache.json",
    "checkpoints/archive_units.json",
    "checkpoints/proxy_units.json",
    "checkpoints/quoted_closes.parquet",
)
OUTPUTS = (
    "checkpoints/transactions_clean.parquet",
    "checkpoints/transactions_with_splits.parquet",
    "checkpoints/holdings_daily.parquet",
    "checkpoints/holding_closes.json",
    "daily_market_value.parquet",
    "daily_cash_flow.parquet",
    "twrr_series.parquet",
    "historical_portfolio_values.csv",
    "yield_data.json",
    "output/transaction_stats.json",
    "output/holdings.json",
    "output/holdings.txt",
    "output/transaction_stats.txt",
    "output/balance_series.json",
    "output/contribution_series.json",
)
COMPRESSED = (
    "output/performance_series.json",
    "output/fx_daily_rates.json",
    *(
        f"output/series/{kind}_series-{currency}.json"
        for kind in ("balance", "contribution")
        for currency in CURRENCIES
    ),
)


def read(name: str) -> Any:
    return json.loads((DATA / name).read_bytes())


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def compare(actual: Any, expected: Any, name: str) -> None:
    require(
        bool(np.isfinite(actual).all() and np.allclose(actual, expected, rtol=1e-12, atol=1e-8)),
        f"Mismatch in {name}",
    )


def replay(days: pd.DatetimeIndex) -> dict[str, Any]:
    clean = trades.clean_transactions(trades.load_transactions())
    latest = clean.trade_date.max()
    if latest > days[-1]:
        raise ValueError(
            f"Trade dated {latest.date()} exceeds the ledger through {days[-1].date()}. "
            "Check the broker date and rebuild after the close. "
            "Use 'fund holdings pending' to review queued trades."
        )
    adjusted = splits.apply_split_adjustments(clean, splits.load_split_history())
    holdings = positions.build_holdings(adjusted, days.rename(None))
    flows = compute_flow_legs(clean, diagnostics=True)
    for name, expected in (
        ("checkpoints/transactions_clean", clean),
        ("checkpoints/transactions_with_splits", adjusted),
        ("checkpoints/holdings_daily", holdings),
        ("daily_cash_flow", flows),
    ):
        actual = pd.read_parquet(DATA / f"{name}.parquet")
        for key in expected.select_dtypes(include=["datetime"]).columns:
            expected[key] = expected[key].astype(actual[key].dtype)
        pd.testing.assert_frame_equal(
            actual,
            expected,
            check_freq=False,
            check_dtype=False,
            check_column_type=False,
            rtol=1e-12,
            atol=1e-10,
            obj=name,
        )
    prices = positions.load_prices()
    require(
        days[0] == clean.trade_date.min() and days[-1] == prices.index.max(),
        "Incomplete valuation window",
    )
    marks, income, _ = positions.build_ledger(holdings, prices, offline=True)
    require(
        positions.holding_closes(holdings, marks) == read("checkpoints/holding_closes.json"),
        "Held price mismatch",
    )
    values = pd.read_parquet(DATA / "daily_market_value.parquet")
    compare(values.market_value, positions.compute_market_value(holdings, marks), "market value")
    compare(values.income, income.sum(axis=1), "distribution income")
    positions.validate_split_basis(adjusted, marks)
    positions.validate_reinvestments(adjusted, income)
    active = holdings.iloc[-1]
    shares = {k: float(v["shares"]) for k, v in read("holdings_details.json").items()}
    require(set(active[active > 0.01].index) == set(shares), "Held symbol mismatch")
    require(
        all(abs(active[k] - v) <= float(ACTIVE_SHARE_TOLERANCE) for k, v in shares.items()),
        "Current share mismatch",
    )
    counts = {k: int(flows[k].sum()) for k in quality.COUNTS}
    quality.check_trades(DATA / "transactions.csv", counts)
    quality.check_coverage(holdings, read("historical_prices.json"))
    return {
        **counts,
        "costDifferenceUSD": quality.cost_differences(DATA),
        "unmatchedSales": quality.unmatched_sales(adjusted),
    }


def check_marks(session: str) -> None:
    from scripts.data.update_fund_data import ET_TZ, completed_session

    fund = read("fund_data.json")
    closes = read("checkpoints/holding_closes.json")
    prices = read("historical_prices.json")
    sources = read(SOURCES)
    require(set(fund) == set(read("holdings_details.json")), "Missing or extra fund price")
    require(set(fund) == set(sources), "Price source coverage")
    for symbol, value in fund.items():
        historical = prices[symbol].get(session)
        close = closes[symbol].get(session)
        require(
            all(x is not None and math.isfinite(x) and x > 0 for x in (value, historical, close))
            and math.isclose(value, close, rel_tol=0.001, abs_tol=0.01),
            f"Missing or divergent close for {symbol} on {session}",
        )
        row = sources[symbol]
        retrieved = datetime.fromisoformat(row["retrievedAt"])
        require(
            row["price"] == value
            and row["provider"] in ("Yahoo", "Alpaca", "Polygon")
            and row["currency"] == "USD"
            and row["basis"] == "regular close"
            and row["carried"] is False
            and row["session"] == session
            and retrieved.tzinfo is not None
            and retrieved <= datetime.now(timezone.utc)
            and completed_session(retrieved.astimezone(ET_TZ)) == session,
            f"Invalid price evidence for {symbol}",
        )


def check_series(report: pd.DataFrame, rates: pd.DataFrame) -> None:
    days = report.index.strftime("%Y-%m-%d").tolist()
    perf = read("output/performance_series.json")["^LZ"]
    require([p["date"] for p in perf] == days, "Performance date mismatch")
    compare([p["value"] for p in perf], (1 + report.return_usd).cumprod(), "wealth index")
    chart_fx = read("output/fx_daily_rates.json")["rates"]
    require(list(chart_fx) == rates.index.strftime("%Y-%m-%d").tolist(), "FX date mismatch")
    compare(
        [[row[c] for c in CURRENCIES] for row in chart_fx.values()], rates.to_numpy(), "FX series"
    )
    closes = rates.reindex(report.index, method="ffill")
    for currency in CURRENCIES[1:]:
        # The FX move applies to yesterday's equity only. Reconcile independently
        # of the projection's gross cash-flow arithmetic.
        fx = closes[currency]
        bridge = report.pnl_usd * fx + report.value_usd.shift(fill_value=0) * fx.diff().fillna(0)
        # Cancellation error scales with the two marked balances, even on a flat day.
        balance = report["value_" + currency.lower()]
        scale = np.maximum(balance, balance.shift(fill_value=0))
        tolerance = np.maximum(1e-8, 8 * np.spacing(scale))
        difference = (report["pnl_" + currency.lower()] - bridge).abs()
        require(bool(difference.le(tolerance).all()), currency + " cash bridge mismatch")
        expected = (1 + report["return_" + currency.lower()]).cumprod()
        compare(
            [row.get("wealth", {}).get(currency, np.nan) for row in perf],
            expected,
            currency + " wealth",
        )
        compare(
            perf[-1].get("closingFx", {}).get(currency, np.nan),
            closes[currency].iloc[-1],
            currency + " closing FX",
        )
    balances = read("output/balance_series.json")
    funding = read("output/contribution_series.json")
    stats = read("output/transaction_stats.json")["currency_values"]
    for code in CURRENCIES:
        for kind, rows in (("balance", balances[code]), ("contribution", funding[code])):
            require(
                rows == read(f"output/series/{kind}_series-{code}.json"),
                f"{kind} shard mismatch for {code}",
            )
        require([p["date"] for p in balances[code]] == days, "Balance date mismatch")
        compare(
            [p["value"] for p in balances[code]], report["value_" + code.lower()], code + " balance"
        )
        points = pd.DataFrame(funding[code])
        require(points.tradeDate.is_monotonic_increasing, "Unordered funding")
        compare(points.amount, points.netAmount.cumsum(), code + " running funding")
        totals = points.groupby("tradeDate").netAmount.sum()
        require(totals.loc[~totals.index.isin(days)].eq(0).all(), "Funding outside ledger window")
        dated = rates[code].reindex(report.index, method="ffill") * report.net_funding_usd
        compare(totals.reindex(days, fill_value=0), dated, code + " trade-date funding")
        compare(
            stats[code]["net_contributions"], points.amount.iloc[-1], code + " net contributions"
        )


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def release(*, live: bool = False) -> dict[str, Any]:
    report = from_ledger(DATA)
    days = pd.DatetimeIndex(report.index)
    cutoff = days[-1].date()
    session = session_on_or_before(cutoff).isoformat()
    require((DATA / SOURCES).is_file(), "Missing price provenance")
    check_marks(session)
    if live:
        from scripts.data.update_fund_data import ET_TZ, completed_session

        require(session == completed_session(datetime.now(ET_TZ)), "Stale closing session")
    calendar = pd.read_csv(
        DATA / "historical_portfolio_values.csv", index_col="date", parse_dates=True
    )
    pd.testing.assert_frame_equal(calendar, report, check_freq=False, rtol=1e-12, atol=1e-10)
    history = pd.read_csv(DATA / "fx_daily_rates.csv", index_col="date", parse_dates=True).loc[
        : days[-1]
    ]
    rates = history[list(CURRENCIES)]
    check_series(report, rates)
    warnings = replay(days)
    reviews = quality.archive_exceptions(DATA / "checkpoints")
    proxies = quality.proxy_exceptions(DATA / "checkpoints")
    warnings["archiveUnits"] = []
    warnings["acceptedLegacyArchiveUnits"] = sorted(quality.ACCEPTED_LEGACY_ARCHIVE_UNITS)
    warnings["proxyEstimatedArchiveUnits"] = proxies
    warnings["archiveEvidence"] = reviews
    accounting = read("output/transaction_stats.json")["accounting"]
    require(accounting["missingFees"] == warnings["missing_fees"], "Incomplete fee disclosure")
    warnings["unmatchedDustSales"] = len(warnings["unmatchedSales"])
    require(
        accounting["unmatchedDustSales"] == warnings["unmatchedDustSales"],
        "Incomplete sale disclosure",
    )
    warnings["unverifiedCosts"] = quality.check_cost_output(
        read("holdings_details.json"), read("output/holdings.json")["USD"]
    )
    require(
        set(warnings["costDifferenceUSD"]) <= set(warnings["unverifiedCosts"]),
        "Missing cost disclosure",
    )
    warnings["unverifiedQuotes"] = []
    for name in COMPRESSED:
        require(
            gzip.decompress((DATA / (name + ".gz")).read_bytes()) == (DATA / name).read_bytes(),
            f"Compressed copy differs for {name}",
        )
    inputs = {k: digest(DATA / k) for k in INPUTS}
    if (DATA / manual_fills.FILE).exists():
        inputs[manual_fills.FILE] = digest(DATA / manual_fills.FILE)
    # A first post-close update adds zero-filled age columns to the legacy prefix.
    ages = history.filter(regex="_AGE$").astype("int64")
    carried = ages.loc[:, ages.ne(0).any()].sort_index(axis=1)
    closed_fx = pd.concat([rates, carried], axis=1)
    inputs["fx_daily_rates.csv@through"] = hashlib.sha256(closed_fx.to_csv().encode()).hexdigest()
    outputs = {
        k: digest(DATA / k) for k in (*OUTPUTS, *COMPRESSED, *(name + ".gz" for name in COMPRESSED))
    }
    engine = {
        name: digest(DATA.parent / "scripts" / name)
        for name in (
            "portfolio/equity_ledger.py",
            "portfolio/financial_quality.py",
            "portfolio/manual_fills.py",
            "portfolio/nominal_history.py",
            "portfolio/archive_units.py",
            "portfolio/reconcile_holdings.py",
            "pnl/update_daily_pnl.py",
            "ratios/calculate_ratios.py",
            "twrr/step01_load_transactions.py",
            "twrr/step02_apply_splits.py",
            "twrr/step03_fetch_prices.py",
            "twrr/step04_compute_holdings.py",
            "twrr/step05_cashflows.py",
            "twrr/step06_compute_twrr.py",
            "utils/market_sessions.py",
            "utils/fx_history.py",
            "figures/generate_yield_data.py",
        )
    }
    return {
        "version": 1,
        "engine": engine,
        "through": cutoff.isoformat(),
        "session": session,
        "inputs": inputs,
        "outputs": outputs,
        "exceptions": {
            "owner": "portfolio maintainer",
            "reviewBy": quality.REVIEW_BY.isoformat(),
            "priorities": {
                "P1": ["archiveUnits", "costDifferenceUSD", "assumed_funding"],
                "P2": ["off_session", "missing_fees"],
                "P3": ["unmatchedSales"],
            },
            **warnings,
        },
    }


def run(*, write: bool = False, live: bool = False) -> None:
    if write or live:
        require_empty(DATA.parent)
    record = release(live=live)
    as_of = datetime.fromisoformat(record["through"]).date()
    if live or write:
        as_of = max(as_of, datetime.now(timezone.utc).date())
    quality.check_deadline(as_of)
    if write:
        path = DATA / MANIFEST
        with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
            json.dump(record, stream, sort_keys=True, indent=2)
            stream.write("\n")
        Path(stream.name).replace(path)
    else:
        require(record == read(MANIFEST), "Financial release changed. Rebuild before publication.")
    issues = record["exceptions"]
    counts = {
        k: len(issues[k]) if isinstance(issues[k], (dict, list)) else issues[k]
        for keys in issues["priorities"].values()
        for k in keys
    }
    print("Reconciled through", record["through"], "Review by", issues["reviewBy"], counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--live", action="store_true")
    run(**vars(parser.parse_args()))
