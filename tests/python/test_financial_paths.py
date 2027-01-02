"""Small independent account paths, including the sessions between entry and exit."""

import json
import math
import statistics
import subprocess
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from scripts.figures import generate_yield_data as dividends
from scripts.pnl.update_daily_pnl import daily_report
from scripts.portfolio.equity_ledger import equity_ledger
from scripts.portfolio.financial_quality import check_coverage
from scripts.ratios import calculate_ratios as ratios
from scripts.twrr.step02_apply_splits import apply_split_adjustments
from scripts.twrr.step03_fetch_prices import compute_closed_position_windows
from scripts.twrr.step04_compute_holdings import (
    build_holdings,
    compute_market_value,
    holding_closes,
)
from scripts.twrr.step05_cashflows import compute_flow_legs
from scripts.twrr.step06_compute_twrr import compute_twrr
from scripts.twrr.step_validate import held_tickers


def _path(factor, quantity):
    days = pd.date_range("2026-01-05", periods=4)
    trades = pd.DataFrame(
        dict(
            trade_date=days[:3],
            security=["A", "B", "B"],
            order_type=["Buy", "Buy", "Sell"],
            quantity=[1.0, quantity, quantity],
            executed_price=[100.0, 100 / quantity, 100 / quantity],
            trade_value=[100.0] * 3,
        )
    )
    split = pd.DataFrame(dict(security=["B"], split_date=days[-1:], split_factor=[factor]))
    adjusted = apply_split_adjustments(trades, split)
    holdings = build_holdings(adjusted, days)
    quotes = pd.DataFrame({"A": 100.0, "B": 100 / (quantity * factor)}, index=days)
    return trades, adjusted, holdings, quotes


@pytest.mark.parametrize(
    "factor,quantity", [(1, 1), (0.02, 1), (0.01, 1), (0.001, 1), (1, 0.009), (1, 0.01)]
)
def test_flat_round_trip_is_flat_before_and_after_a_later_reverse_split(factor, quantity):
    trades, adjusted, holdings, quotes = _path(factor, quantity)
    days = holdings.index
    marks, income = equity_ledger(holdings, quotes, holdings * 0)
    values = compute_market_value(holdings, marks)
    flows = compute_flow_legs(trades).reindex(days, fill_value=0.0)
    levels = compute_twrr(values, income=income.sum(axis=1), **dict(flows.items()))
    assert levels.tolist() == pytest.approx([1.0] * 4)
    assert values.tolist() == pytest.approx([100, 200, 100, 100])
    assert holding_closes(holdings, marks)["B"] == {
        "2026-01-06": pytest.approx(100 / (quantity * factor))
    }
    assert "B" in held_tickers(holdings.iloc[:2])
    assert "B" in dividends._held_tickers_from_holdings(holdings.iloc[:2])
    assert "B" not in compute_closed_position_windows(adjusted.iloc[:2])
    assert "B" in compute_closed_position_windows(adjusted)
    with pytest.raises(ValueError, match="B"):
        check_coverage(holdings[["B"]], {"B": {}})


def test_fractional_opening_holder_earns_distribution_and_needs_a_close():
    _, _, h, quotes = _path(0.01, 1)
    payment = h * 0
    payment.loc[h.index[2], "B"] = 100
    _, income = equity_ledger(h, quotes, payment)
    assert income.B.tolist() == [0, 0, 1, 0]
    quotes.loc[h.index[1], "B"] = np.nan
    with pytest.raises(ValueError, match="B"):
        equity_ledger(h, quotes, payment)


def test_close_roundoff_is_not_a_new_position_and_reopening_is_not_dust():
    days = pd.date_range("2026-01-05", periods=4)
    trades = pd.DataFrame(
        dict(
            trade_date=days,
            security="A",
            order_type=["Buy", "Buy", "Sell", "Buy"],
            adjusted_quantity=[0.1, 0.2, 0.3, 0.0001],
        )
    )
    h = build_holdings(trades, days)
    assert h.A.iloc[2] == 0
    assert h.A.iloc[3] == pytest.approx(0.0001)
    assert compute_market_value(h, pd.DataFrame({"A": 1e6}, index=days)).iloc[-1] == pytest.approx(
        100
    )


def test_daily_foreign_wealth_matches_independent_cash_bridge():
    days = pd.date_range("2026-01-05", periods=4)
    values = pd.DataFrame(
        dict(market_value=[100.0, 200.0, 80.0, 95.0], income=[0.0, 0.0, 2.0, 0.0]), index=days
    )
    flows = pd.DataFrame(
        dict(
            cashflow=[-100.0, -100.0, 120.0, -10.0],
            contribution=[100.0, 100.0, 0.0, 10.0],
            withdrawal=[0.0, 0.0, 120.0, 0.0],
            internal_cash=[0.0, 0.0, 0.0, -5.0],
        ),
        index=days,
    )
    fx = pd.DataFrame(
        dict(
            USD=1.0,
            CNY=[7.0, 8.0, 6.0, 7.0],
            JPY=[140.0, 130.0, 130.0, 125.0],
            KRW=[1200.0, 1190.0, 1210.0, 1200.0],
        ),
        index=days,
    )
    wealth = compute_twrr(values.market_value, income=values.income, **dict(flows.items()))
    report = daily_report(values, flows, fx, wealth)
    assert wealth.tolist() == pytest.approx([1.0, 1.0, 1.01, 1.01])
    for code in fx:
        level = Decimal(1)
        for i in range(1, len(days)):
            rate = Decimal(str(fx[code].iloc[i]))
            prior = Decimal(str(fx[code].iloc[i - 1]))
            old = Decimal(str(values.market_value.iloc[i - 1]))
            profit = Decimal([0, 0, 2, 0][i]) * rate + old * (rate - prior)
            opening = old * prior + Decimal([0, 100, 0, 10][i]) * rate
            level *= 1 + profit / opening
            assert report["pnl_" + code.lower()].iloc[i] == pytest.approx(float(profit))
            assert (1 + report["return_" + code.lower()].iloc[: i + 1]).prod() == pytest.approx(
                float(level)
            )


def test_yield_is_a_percentage_and_exactly_one_year_exits_the_window(tmp_path, monkeypatch):
    days = pd.to_datetime(["2025-01-07", "2026-01-07"])
    shares = pd.DataFrame({"A": [0.01, 0.01]}, index=days)
    paid = pd.DataFrame({"A": [500.0, 0.0]}, index=days)
    path = tmp_path / "yield.json"
    monkeypatch.setattr(dividends, "OUTPUT_FILE", path)
    dividends.write_yield_data(shares, pd.Series(100.0, index=days), shares * paid, paid)
    data = json.loads(path.read_text())
    assert [d["forward_yield"] for d in data] == [5.0, 0.0]
    assert [d["ttm_income"] for d in data] == [5.0, 0.0]


def test_benchmark_weekend_quote_and_missing_endpoint(tmp_path, monkeypatch):
    days = pd.date_range("2026-01-08", periods=5)
    monkeypatch.setattr(ratios, "DATA_DIR", tmp_path)
    pd.DataFrame({"twrr": [1.0] * 5}, index=days).to_parquet(tmp_path / "twrr_series.parquet")
    samples = {"2026-01-08": 100, "2026-01-09": 110, "2026-01-10": 150}
    (tmp_path / "historical_prices.json").write_text(
        json.dumps({"^GSPC": samples, "^N225": samples})
    )
    series = ratios.get_performance_series()
    assert [p["value"] for p in series["^GSPC"]] == [1, 1.1, 1.1, 1.1, 1.1]
    assert series["^N225"][2]["value"] == 1.5
    assert series["^GSPC"][-1]["carried"]
    row = next(line for line in ratios.calculate_cagr(series).splitlines() if "^GSPC" in line)
    assert row.count("N/A") == 2
    for name in series:
        series[name].pop()
    row = next(line for line in ratios.calculate_cagr(series).splitlines() if "^GSPC" in line)
    assert "10.00%" in row
    series["^GSPC"][1]["carried"] = True
    assert (
        next(line for line in ratios.calculate_cagr(series).splitlines() if "^GSPC" in line).count(
            "N/A"
        )
        == 2
    )


def test_session_paths_match_across_runtimes_including_total_loss():
    days = ratios.sessions(pd.Timestamp("2025-01-02").date(), pd.Timestamp("2025-09-30").date())[
        :91
    ]
    levels = [1.0]
    for change in [-0.01, 0.01] * 45:
        levels.append(levels[-1] * (1 + change))
    paths = [
        [dict(date=str(d.date()), value=v) for d, v in zip(days, values, strict=False)]
        for values in (levels, [1, 0.8, 0, 1])
    ]
    result = json.loads(
        subprocess.check_output(
            [
                "node",
                "--input-type=module",
                "-e",
                """
        import fs from 'node:fs';
        import {sessionReturns,rollingVolatility} from './js/transactions/sessionReturns.js';
        const [daily, loss]=JSON.parse(fs.readFileSync(0,'utf8'));
        console.log(JSON.stringify([rollingVolatility(daily),sessionReturns(loss,undefined,true)]));
    """,
            ],
            text=True,
            input=json.dumps(paths),
            timeout=20,
        )
    )
    ref = statistics.stdev([-0.01, 0.01] * 45) * math.sqrt(252)
    assert result[0][0]["value"] == pytest.approx(ref * 100)
    assert ratios._compute_weekday_daily_returns(paths[0]).std() * math.sqrt(252) == pytest.approx(
        ref
    )
    assert [r["value"] for r in result[1]] == pytest.approx([-0.2, -1.0])
    assert ratios._compute_weekday_daily_returns(paths[1], wealth=True).tolist() == pytest.approx(
        [-0.2, -1.0]
    )
    assert ratios._compute_weekday_daily_returns(paths[1]).tolist() == pytest.approx([-0.2])


def test_same_day_roundoff_and_negative_residue_do_not_leak_across_positions():
    days = pd.date_range("2026-01-05", periods=3)
    tx = pd.DataFrame(
        dict(
            security=["A", "A", "A", "B", "B", "B"],
            trade_date=[days[0], days[0], days[0], *days],
            order_type=["Buy", "Buy", "Sell", "Buy", "Sell", "Buy"],
            adjusted_quantity=[0.1, 0.2, 0.3, 1.0, 1.00074, 0.0005],
        )
    )
    h = build_holdings(tx, days)
    assert h.A.tolist() == [0.0, 0.0, 0.0]
    assert h.B.iloc[2] == pytest.approx(0.0005)
    assert set(compute_closed_position_windows(tx)) == {"A"}


def test_total_loss_is_reported_and_cannot_be_used_as_an_opening_denominator():
    levels = [
        {"date": d, "value": x}
        for d, x in zip(
            ["2023-12-29", "2024-12-30", "2024-12-31", "2025-01-02"],
            [1.0, 1.2, 0.0, 0.0],
            strict=True,
        )
    ]
    assert ratios.calculate_cagr({"^LZ": levels}).count("-100.00%") == 2
    table = ratios.calculate_annual_returns({"^LZ": levels})
    assert "-100.00%" in table and "N/A" in table
    quote = next(
        s
        for s in ratios.calculate_cagr({"^LZ": levels, "^DJI": levels}).splitlines()
        if "^DJI" in s
    )
    assert quote.count("N/A") == 2
