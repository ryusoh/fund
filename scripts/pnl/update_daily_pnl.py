"""Project the closed equity ledger into the calendar, including historical corrections."""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parents[2]))

from scripts.twrr.step06_compute_twrr import compute_twrr
from scripts.utils.fx_history import align_fx
from scripts.utils.market_sessions import is_session

CURRENCIES = ("USD", "CNY", "JPY", "KRW")
DATA = Path(__file__).resolve().parents[2] / "data"


def daily_report(
    values: pd.DataFrame, flows: pd.DataFrame, fx: pd.DataFrame, wealth: pd.Series
) -> pd.DataFrame:
    days = pd.DatetimeIndex(values.index)
    if not days.equals(wealth.index) or not days.equals(pd.date_range(days.min(), days.max())):
        raise ValueError("Calendar and daily equity index must cover the same complete window")
    if not flows.index.is_unique or not flows.index.isin(days).all():
        raise ValueError("Duplicate or unpriced cash flow")
    cash = flows.reindex(days, fill_value=0.0)
    legs = {k: cash[k] for k in ("cashflow", "withdrawal", "contribution", "internal_cash")}
    linked = compute_twrr(values.market_value, income=values.income, **legs)
    if not np.allclose(wealth, linked, rtol=1e-12, atol=1e-12):
        raise ValueError("Published performance does not reconcile to the equity ledger")
    if not fx.index.is_unique or not fx.index.is_monotonic_increasing:
        raise ValueError("Duplicate or unordered FX dates")
    rates = align_fx(fx, days).loc[:, list(CURRENCIES)]
    if (
        not np.isfinite(rates.to_numpy()).all()
        or (rates <= 0).any().any()
        or not rates.USD.eq(1).all()
    ):
        raise ValueError("Invalid, missing or stale FX observation")
    report = pd.DataFrame(index=days)
    report["is_session"] = [int(is_session(d.date())) for d in days]
    report["net_funding_usd"] = -cash.cashflow
    report["income_usd"] = values.income
    report["internal_cash_usd"] = cash.internal_cash
    for code, rate in rates.items():
        suffix = str(code).lower()
        close = values.market_value * rate
        opening = close.shift(fill_value=0.0) + cash.contribution * rate
        end = close + (cash.withdrawal + values.income + cash.internal_cash) * rate
        # The first close establishes wealth. Empty days link at par.
        pnl = end - opening
        pnl.iloc[0] = 0
        report[f"value_{suffix}"] = close
        report[f"pnl_{suffix}"] = pnl
        report[f"return_{suffix}"] = pnl / opening.where(opening.ne(0), 1)
    return report.rename_axis("date")


def attach_local_wealth(points: list[dict], report: pd.DataFrame, rates: pd.DataFrame) -> None:
    """Publish the same daily link used by the calendar, not a converted USD index."""
    if not points or [p["date"] for p in points] != report.index.strftime("%Y-%m-%d").tolist():
        raise ValueError("Performance dates differ from ledger dates")
    levels = pd.DataFrame(
        {code: (1 + report["return_" + code.lower()]).cumprod() for code in CURRENCIES[1:]}
    )
    for point, values in zip(points, levels.to_dict("records"), strict=True):
        point["wealth"] = values
    points[-1]["closingFx"] = {code: float(rates[code].iloc[-1]) for code in CURRENCIES[1:]}


def from_ledger(data: Path) -> pd.DataFrame:
    return daily_report(
        pd.read_parquet(data / "daily_market_value.parquet"),
        pd.read_parquet(data / "daily_cash_flow.parquet"),
        pd.read_csv(data / "fx_daily_rates.csv", index_col="date", parse_dates=True),
        pd.read_parquet(data / "twrr_series.parquet").twrr,
    )


def main() -> None:
    report = from_ledger(DATA)
    with NamedTemporaryFile("w", dir=DATA, delete=False, encoding="utf-8") as stream:
        tmp = Path(stream.name)
        report.to_csv(stream, date_format="%Y-%m-%d")
    tmp.replace(DATA / "historical_portfolio_values.csv")


if __name__ == "__main__":
    main()
