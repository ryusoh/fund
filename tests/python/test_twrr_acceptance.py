"""Acceptance-layer behaviour tests for the TWRR pipeline (scripts/twrr/).

See docs/agents/agentic-quality-gates.md section 5: these are the cheapest honest
acceptance stream — a handful of end-to-end cases phrased as portfolio
behaviours, each with tiny hand-computable fixtures, independent of the
unit tests' mock-heavy structure (tests/python/test_step02_apply_splits.py
mocks pandas/numpy and asserts calls, not values).

Every expected number below is computed by hand in the test comments, not
derived from the production code.
"""

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

from scripts.portfolio.equity_ledger import equity_ledger

# Add project root to path so we can import scripts
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

TWRR_DIR = PROJECT_ROOT / 'scripts' / 'twrr'


def _load_twrr_module(module_name):
    """Load a scripts/twrr module by file path, isolated from sys.modules.

    The step modules do `from utils import append_changelog_entry`, but other
    test files put `scripts/` on sys.path, so a bare `import utils` can
    resolve to `scripts/utils/` instead of `scripts/twrr/utils.py`. Loading
    by file path sidesteps sys.modules name collisions (including the mocked
    pandas/numpy module that test_step02_apply_splits.py leaves behind); the
    real twrr utils is bound under the name 'utils' only for the duration of
    each module's execution, then the previous binding is restored.
    """
    utils_spec = importlib.util.spec_from_file_location(
        'twrr_acceptance_utils', TWRR_DIR / 'utils.py'
    )
    twrr_utils = importlib.util.module_from_spec(utils_spec)
    utils_spec.loader.exec_module(twrr_utils)

    spec = importlib.util.spec_from_file_location(
        f'twrr_acceptance_{module_name}', TWRR_DIR / f'{module_name}.py'
    )
    module = importlib.util.module_from_spec(spec)
    previous_utils = sys.modules.get('utils')
    sys.modules['utils'] = twrr_utils
    try:
        spec.loader.exec_module(module)
    finally:
        if previous_utils is None:
            del sys.modules['utils']
        else:
            sys.modules['utils'] = previous_utils
    return module


step01 = _load_twrr_module('step01_load_transactions')
step02 = _load_twrr_module('step02_apply_splits')
step04 = _load_twrr_module('step04_compute_holdings')
step05 = _load_twrr_module('step05_cashflows')
step06 = _load_twrr_module('step06_compute_twrr')


def _transactions(rows):
    """Build a transactions frame: (day, order_type, security, qty, price)."""
    return pd.DataFrame(
        {
            'trade_date': pd.to_datetime([r[0] for r in rows]),
            'order_type': [r[1] for r in rows],
            'security': [r[2] for r in rows],
            'quantity': [float(r[3]) for r in rows],
            'executed_price': [float(r[4]) for r in rows],
            'trade_value': [float(r[3]) * float(r[4]) for r in rows],
        }
    )


def _splits(rows):
    """Build a split-history frame: (security, split_day, factor)."""
    if not rows:
        return pd.DataFrame(
            {
                'security': pd.Series(dtype='object'),
                'split_date': pd.Series(dtype='datetime64[ns]'),
                'split_factor': pd.Series(dtype='float64'),
            }
        )
    return pd.DataFrame(
        {
            'security': [r[0] for r in rows],
            'split_date': pd.to_datetime([r[1] for r in rows]),
            'split_factor': [float(r[2]) for r in rows],
        }
    )


def _run_pipeline(transactions, prices_by_day, splits=None):
    """Chain steps 02 -> 04 -> 05 -> 06 the way each step's main() does.

    prices_by_day: {day_string: {security: price}}. Returns
    (adjusted_transactions, holdings, market_value, twrr_index).
    """
    # Step 02: splits adjust share counts, prices are untouched.
    adjusted = step02.apply_split_adjustments(transactions, _splits(splits or []))

    # Step 04: trades accumulate into daily holdings, valued at daily prices.
    prices = pd.DataFrame(prices_by_day, dtype='float64').T
    prices.index = pd.DatetimeIndex(prices.index)
    start = pd.to_datetime(transactions['trade_date']).min().normalize()
    date_index = pd.date_range(start=start, end=prices.index.max().normalize(), freq='D')
    holdings = step04.build_holdings(adjusted, date_index)
    market_value = step04.compute_market_value(holdings, prices)
    legs = step05.compute_flow_legs(transactions).reindex(date_index, fill_value=0.0)
    twrr_index = step06.compute_twrr(market_value, **{col: legs[col] for col in legs})
    return adjusted, holdings, market_value, twrr_index


def test_buy_and_hold_earns_exactly_the_price_return():
    # Given an investor who buys 10 shares of ACME at $10 on day 1 and holds,
    # while the price rises $10 -> $11 -> $12 over three days.
    transactions = _transactions([('2024-01-01', 'BUY', 'ACME', 10, 10.0)])
    prices = {
        '2024-01-01': {'ACME': 10.0},
        '2024-01-02': {'ACME': 11.0},
        '2024-01-03': {'ACME': 12.0},
    }

    # When the pipeline computes the time-weighted return.
    _, holdings, market_value, twrr_index = _run_pipeline(transactions, prices)

    # Then the position is 10 shares throughout, the portfolio is worth
    # 100 -> 110 -> 120, and the total TWRR is exactly the price return:
    # 120/100 - 1 = +20%.
    assert holdings['ACME'].tolist() == [10.0, 10.0, 10.0]
    assert market_value.tolist() == [100.0, 110.0, 120.0]
    assert twrr_index.iloc[-1] == pytest.approx(1.20)


@pytest.mark.parametrize('factor', [1.0, 2.0, 0.25])
def test_post_exit_split_and_reinvested_income_are_neutral(factor):
    """A $10 distribution pays for two fills, alongside a separate $9 contribution."""
    raw = pd.DataFrame(
        [
            ('01/08/2024', 'Buy', 10, 10, '', '', '', ''),
            ('01/09/2024', 'Buy', 1, 9, '', '', '', ''),
            ('01/09/2024', 'Buy', 0.5, 9, 'Internal', '2024-01-09', 'Inferred', ''),
            ('01/10/2024', 'Buy', 0.5, 9.1, 'Internal', '2024-01-09', 'Broker', '4.50'),
            ('01/11/2024', 'Sell', 12, 9, '', '', '', ''),
        ],
        columns=[
            'Trade Date',
            'Order Type',
            'Quantity',
            'Executed Price',
            'Cashflow Type',
            'Reinvestment Ex Date',
            'Reinvestment Source',
            'Reinvestment Amount',
        ],
    )
    raw['Security'] = 'FUNDX'
    clean = step01.clean_transactions(raw)
    trades = step02.apply_split_adjustments(clean, _splits([('FUNDX', '2024-01-12', factor)]))
    days = pd.date_range('2024-01-08', periods=4)
    holdings = step04.build_holdings(trades, days)
    closes = pd.DataFrame({'FUNDX': [10, 9, 9, 9]}, index=days) / factor
    payouts = pd.DataFrame({'FUNDX': [0, 1, 0, 0]}, index=days) / factor
    marks, income = equity_ledger(holdings, closes, payouts)
    step04.validate_split_basis(trades, marks)
    step04.validate_reinvestments(trades, income)
    value = step04.compute_market_value(holdings, marks)
    legs = step05.compute_flow_legs(trades)
    assert value.tolist() == pytest.approx([100, 103.5, 108, 0])
    assert income['FUNDX'].tolist() == [0, 10, 0, 0]
    assert legs['contribution'].tolist() == [100, 9, 0, 0]
    assert legs['internal_cash'].tolist() == [0, -4.5, -4.5, 0]
    # Ex day (103.5 + 10 - 4.5) / (100 + 9), next day (108 - 4.5) / 103.5.
    result = step06.compute_twrr(value, income=income['FUNDX'], **dict(legs.items()))
    assert result.tolist() == pytest.approx([1, 1, 1, 1])


@pytest.mark.parametrize('saturday, archived', [(None, None), (150, None), (150, 150)])
def test_weekend_quote_cannot_turn_a_monday_deposit_into_a_gain(saturday, archived):
    days = pd.date_range('2026-01-30', periods=4)
    trades = _transactions(
        [('2026-01-30', 'Buy', 'AAA', 1, 100), ('2026-02-02', 'Buy', 'AAA', 1, 100)]
    )
    holdings = step04.build_holdings(step02.apply_split_adjustments(trades, _splits([])), days)
    quotes = pd.DataFrame({'AAA': [100, saturday, None, 100]}, index=days)
    closes = pd.DataFrame({'AAA': [100, archived, None, 100]}, index=days)
    marks, _ = equity_ledger(holdings, quotes, holdings * 0, quoted_closes=closes)
    values = step04.compute_market_value(holdings, marks)
    legs = step05.compute_flow_legs(trades).reindex(days, fill_value=0.0)
    wealth = step06.compute_twrr(values, **dict(legs.items()))
    # Monday's $200 equals Friday's $100 plus the new $100 contribution.
    assert wealth.tolist() == pytest.approx([1, 1, 1, 1])
    assert values.tolist() == [100, 100, 100, 200]


@pytest.mark.parametrize('factor', [0.5, 1.0, 2.0])
@pytest.mark.parametrize('scale', [1, 5])
def test_split_and_ex_date_cash_preserve_wealth_across_a_holiday(factor, scale):
    days = pd.date_range('2026-01-16', periods=6)
    trades = _transactions(
        [
            ('2026-01-16', 'Buy', 'AAA', scale, 100),
            ('2026-01-20', 'Buy', 'AAA', scale * factor, 98 / factor),
            ('2026-01-21', 'Sell', 'AAA', 2 * scale * factor, 107.8 / factor),
        ]
    )
    adjusted = step02.apply_split_adjustments(trades, _splits([('AAA', '2026-01-20', factor)]))
    holdings = step04.build_holdings(adjusted, days)
    # Monday is a US holiday. Only Friday's adjusted close backs out the $2 distribution.
    quotes = pd.DataFrame({'AAA': [98, None, None, 150, 98, 107.8]}, index=days) / factor
    payments = pd.DataFrame({'AAA': [0, 0, 0, 0, 2, 0]}, index=days) / factor
    marks, income = equity_ledger(holdings, quotes, payments)
    values = step04.compute_market_value(holdings, marks)
    legs = step05.compute_flow_legs(adjusted).reindex(days, fill_value=0.0)
    wealth = step06.compute_twrr(values, income=income['AAA'], **dict(legs.items()))
    # Per opening share Tuesday closes at $196 plus $2 cash on $100 + $98 capital.
    # Wednesday's $215.60 liquidation leaves a 10% return at every scale.
    assert (values / scale).tolist() == pytest.approx([100, 100, 100, 100, 196, 0])
    assert (income['AAA'] / scale).tolist() == [0, 0, 0, 0, 2, 0]
    assert wealth.tolist() == pytest.approx([1, 1, 1, 1, 1, 1.1])


def test_an_external_deposit_is_not_counted_as_investment_return():
    # Given an investor with 10 shares worth $100 who deposits another $100
    # on day 2 to buy 10 more shares at the same $10 price, before the price
    # rises to $11 on day 3.
    transactions = _transactions(
        [
            ('2024-01-01', 'BUY', 'ACME', 10, 10.0),
            ('2024-01-02', 'BUY', 'ACME', 10, 10.0),
        ]
    )
    prices = {
        '2024-01-01': {'ACME': 10.0},
        '2024-01-02': {'ACME': 10.0},
        '2024-01-03': {'ACME': 11.0},
    }

    # When the pipeline computes the time-weighted return.
    _, holdings, market_value, twrr_index = _run_pipeline(transactions, prices)

    # Then day 2's value doubles only because money was added (daily factor
    # 200/(100+100) = 1.0, i.e. no return), and the total TWRR is exactly the
    # price return $10 -> $11 = +10% — the deposit itself earned nothing.
    assert holdings['ACME'].tolist() == [10.0, 20.0, 20.0]
    assert market_value.tolist() == [100.0, 200.0, 220.0]
    assert twrr_index.iloc[-1] == pytest.approx(1.10)


def test_a_split_mid_holding_multiplies_shares_without_changing_the_return():
    # Given an investor holding 10 shares of ACME when a 2-for-1 split happens
    # on day 2 (prices below are split-adjusted: $5 flat, then $5.50 on day 3).
    transactions = _transactions([('2024-01-01', 'BUY', 'ACME', 10, 5.0)])
    splits = [('ACME', '2024-01-02', 2.0)]
    prices = {
        '2024-01-01': {'ACME': 5.0},
        '2024-01-02': {'ACME': 5.0},
        '2024-01-03': {'ACME': 5.5},
    }

    # When the pipeline applies the split and computes the return.
    adjusted, holdings, market_value, twrr_index = _run_pipeline(transactions, prices, splits)

    # Then the split doubles the share count (10 -> 20) rather than altering
    # any price, the split day itself produces zero return (value stays $100),
    # and the total TWRR is exactly the real price move 5.50/5 - 1 = +10%.
    assert adjusted['adjusted_quantity'].tolist() == [20.0]
    assert holdings['ACME'].tolist() == [20.0, 20.0, 20.0]
    assert market_value.tolist() == [100.0, 100.0, 110.0]
    assert twrr_index.iloc[-1] == pytest.approx(1.10)


def test_a_withdrawal_takes_money_out_without_distorting_the_return():
    # Given an investor with 10 shares worth $100 who sells 5 of them at the
    # same $10 price on day 2 (withdrawing $50), before the price rises to
    # $11 on day 3.
    transactions = _transactions(
        [
            ('2024-01-01', 'BUY', 'ACME', 10, 10.0),
            ('2024-01-02', 'SELL', 'ACME', 5, 10.0),
        ]
    )
    prices = {
        '2024-01-01': {'ACME': 10.0},
        '2024-01-02': {'ACME': 10.0},
        '2024-01-03': {'ACME': 11.0},
    }

    # When the pipeline computes the time-weighted return.
    _, holdings, market_value, twrr_index = _run_pipeline(transactions, prices)

    # Then day 2's value halves only because money left (daily factor
    # 50/(100-50) = 1.0, i.e. no return), and the total TWRR is exactly the
    # price return $10 -> $11 = +10% — the withdrawal distorted nothing.
    assert holdings['ACME'].tolist() == [10.0, 5.0, 5.0]
    assert market_value.tolist() == [100.0, 50.0, 55.0]
    assert twrr_index.iloc[-1] == pytest.approx(1.10)


def test_full_liquidation_and_reinvestment_preserve_the_linked_return():
    # Given an investor who sells every share at cost, then later contributes
    # $50 to buy back in before the price rises from $10 to $11.
    transactions = _transactions(
        [
            ('2024-01-01', 'BUY', 'ACME', 10, 10.0),
            ('2024-01-02', 'SELL', 'ACME', 10, 10.0),
            ('2024-01-03', 'BUY', 'ACME', 5, 10.0),
        ]
    )
    prices = {
        '2024-01-01': {'ACME': 10.0},
        '2024-01-02': {'ACME': 10.0},
        '2024-01-03': {'ACME': 10.0},
        '2024-01-04': {'ACME': 11.0},
    }

    # When the pipeline links the returns through the zero-balance day.
    _, holdings, market_value, twrr_index = _run_pipeline(transactions, prices)

    # Then the complete withdrawal and new deposit are neutral flows, while
    # only the later $10 -> $11 price move contributes +10% to total TWRR.
    assert holdings['ACME'].tolist() == [10.0, 0.0, 5.0, 5.0]
    assert market_value.tolist() == [100.0, 0.0, 50.0, 55.0]
    assert twrr_index.tolist() == pytest.approx([1.0, 1.0, 1.0, 1.1])


def test_a_zero_price_transaction_creates_no_external_cashflow():
    # Given an investor who buys 10 shares of ACME for $100 on day 1 and also
    # receives 3 free shares of SPINOFF recorded at a zero price (a spin-off
    # or gift is not money moving in or out of the portfolio).
    transactions = _transactions(
        [
            ('2024-01-01', 'BUY', 'ACME', 10, 10.0),
            ('2024-01-01', 'BUY', 'SPINOFF', 3, 0.0),
        ]
    )

    # When the pipeline computes daily external cashflows.
    daily_cashflow = step05.compute_cashflows(transactions)

    # Then day 1's cashflow is exactly the $100 paid for ACME (contributions
    # are negative); the zero-price shares contribute nothing.
    assert daily_cashflow.tolist() == [-100.0]


def test_split_effective_date_adjusts_only_pre_split_transactions():
    transactions = _transactions(
        [
            ('2024-01-02', 'BUY', 'ACME', 10, 10.0),
            ('2024-01-02', 'SELL', 'ACME', 3, 10.0),
            ('2024-01-03', 'BUY', 'ACME', 2, 5.0),
        ]
    )

    adjusted = step02.apply_split_adjustments(transactions, _splits([('ACME', '2024-01-03', 2.0)]))

    assert adjusted['split_adjustment_factor'].tolist() == [2.0, 2.0, 1.0]
    assert adjusted['adjusted_quantity'].tolist() == [20.0, 6.0, 2.0]


def test_multiple_splits_compound_only_for_trades_before_each_split():
    transactions = _transactions(
        [
            ('2024-01-02', 'BUY', 'ACME', 1, 10.0),
            ('2024-01-03', 'BUY', 'ACME', 2, 10.0),
            ('2024-01-05', 'BUY', 'ACME', 4, 10.0),
        ]
    )
    splits = _splits([('ACME', '2024-01-03', 2.0), ('ACME', '2024-01-05', 3.0)])

    adjusted = step02.apply_split_adjustments(transactions, splits)

    assert adjusted['split_adjustment_factor'].tolist() == [6.0, 3.0, 1.0]
    assert adjusted['adjusted_quantity'].tolist() == [6.0, 6.0, 4.0]


@pytest.mark.parametrize(("sale", "quantity"), [(11, 10), (9, 10), (11, 5), (9, 5)])
def test_realized_and_unrealized_gains_match_on_sale(sale, quantity):
    trades = _transactions(
        [
            ("2024-01-02", "BUY", "ACME", 10, 10),
            ("2024-01-03", "SELL", "ACME", quantity, sale),
        ]
    )
    prices = {"2024-01-02": {"ACME": 10}, "2024-01-03": {"ACME": sale}}
    *_, nav = _run_pipeline(trades, prices)
    assert nav.tolist() == pytest.approx([1, sale / 10])


def test_same_day_gross_deposit_withdrawal_and_fees():
    trades = _transactions(
        [
            ("2024-01-02", "BUY", "ACME", 10, 10),
            ("2024-01-03", "SELL", "ACME", 10, 11),
            ("2024-01-03", "BUY", "XYZ", 10, 10),
        ]
    )
    trades["fee"] = [0, 2, 1]
    prices = {"2024-01-02": {"ACME": 10}, "2024-01-03": {"ACME": 11, "XYZ": 10}}
    *_, nav = _run_pipeline(trades, prices)
    assert nav.iloc[-1] == pytest.approx((100 + 110 - 2) / (100 + 100 + 1))


def test_reinvesting_a_distribution_does_not_create_a_second_return():
    trades = _transactions(
        [
            ("2024-01-02", "BUY", "ACME", 10, 10),
            ("2024-01-03", "BUY", "ACME", 1, 10),
        ]
    )
    trades["cashflow_type"] = ["External", "Internal"]
    trades["fee"] = [0, 0.5]
    legs = step05.compute_flow_legs(trades)
    assert legs["cashflow"].tolist() == [-100, 0]
    nav = step06.compute_twrr(
        pd.Series([100, 110], index=legs.index),
        income=pd.Series([0, 10], index=legs.index),
        **{col: legs[col] for col in legs},
    )
    assert nav.iloc[-1] == pytest.approx(1.095)


def test_settled_files_reconcile_across_returns_charts_and_stats(tmp_path, monkeypatch):
    """A flat deposit followed by an ex-date sale must preserve every period's wealth."""
    import json

    from scripts.figures import generate_geography_data as geo
    from scripts.figures import generate_yield_data as payouts
    from scripts.ratios import calculate_ratios as ratios

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TWRR_OFFLINE", "1")
    folder = tmp_path / "data"
    check = folder / "checkpoints"
    check.mkdir(parents=True)
    for module in (step04, step05, step06):
        for field, path in vars(module).items():
            if isinstance(path, Path) and path.is_relative_to(PROJECT_ROOT):
                monkeypatch.setattr(module, field, tmp_path / path.relative_to(PROJECT_ROOT))
        monkeypatch.setattr(module, "append_changelog_entry", lambda *args: None)
    monkeypatch.setattr(payouts, "HOLDINGS_PATH", step04.HOLDINGS_PATH)
    monkeypatch.setattr(payouts, "PRICES_PATH", step04.PRICES_PATH)
    monkeypatch.setattr(payouts, "DIVIDEND_CACHE_PATH", check / "dividend_cache.json")
    monkeypatch.setattr(payouts, "OUTPUT_FILE", folder / "yield_data.json")
    monkeypatch.setattr(ratios, "DATA_DIR", folder)
    monkeypatch.setattr(ratios, "OUTPUT_DIR", folder / "output")
    monkeypatch.setattr(ratios, "load_rf_rates", lambda: None)
    days = pd.date_range("2026-01-05", periods=3)
    tx = _transactions(
        [
            ("2026-01-05", "Buy", "AAA", 10, 10),
            ("2026-01-06", "Buy", "AAA", 10, 10),
            ("2026-01-07", "Sell", "AAA", 20, 9.5),
        ]
    )
    tx.to_parquet(step05.TRANSACTIONS_PATH)
    tx.assign(adjusted_quantity=tx.quantity).to_parquet(step04.TRANSACTIONS_PATH)
    panel = pd.DataFrame({"AAA": 9.5, "^GSPC": 100.0}, index=days)
    panel.to_parquet(step04.PRICES_PATH)
    panel.index = days.strftime("%Y-%m-%d")
    panel.to_json(folder / "historical_prices.json")
    payouts.DIVIDEND_CACHE_PATH.write_text(json.dumps({"AAA": [["2026-01-07", 0.5]]}))
    step04.main()
    step04.write_holdings(pd.read_parquet(step04.HOLDINGS_PATH))
    step05.main()
    step06.main()
    assert pd.read_parquet(step06.TWRR_PATH).twrr.tolist() == [1, 1, 1]
    assert pd.read_parquet(step06.MARKET_VALUE_PATH).income.tolist() == [0, 0, 10]
    assert json.loads(payouts.OUTPUT_FILE.read_text())[-1]["ttm_income"] == 10
    _, marks, _ = geo.load_data()
    assert marks["AAA"] == {"2026-01-05": 10, "2026-01-06": 10}
    assert geo.get_country_for_ticker("UNKNOWN", {}) == "Other"
    assert geo.get_etf_country_allocation("UNKNOWN") == {}
    rates = pd.DataFrame(
        {"USD": 1, "JPY": 150, "CNY": [7, 8, 9, 50], "KRW": 1400},
        index=pd.date_range("2026-01-04", periods=4),
    )
    rates.loc[pd.Timestamp("2026-01-08")] = [1, 150, 999, 1400]
    rates.to_csv(folder / "fx_daily_rates.csv", index_label="date")
    ratios.main()
    out = folder / "output"
    assert json.loads((out / "capm.json").read_text())["status"] == "unavailable"
    assert json.loads((out / "series/balance_series-CNY.json").read_text())[0]["value"] == 800
    assert json.loads((out / "series/contribution_series-USD.json").read_text())[-1]["amount"] == 10
    assert (
        json.loads((out / "transaction_stats.json").read_text())["currency_values"]["CNY"][
            "net_contributions"
        ]
        == json.loads((out / "series/contribution_series-CNY.json").read_text())[-1]["amount"]
        == 100 * 8 + 100 * 9 - 190 * 50
    )
    perf = json.loads((out / "performance_series.json").read_text())["^LZ"]
    assert perf[1]["wealth"]["CNY"] == pytest.approx(1800 / 1700)
    assert perf[-1]["wealth"]["CNY"] == pytest.approx((1800 / 1700) * (50 / 9))
    assert perf[-1]["closingFx"]["CNY"] == 50
    assert "2026-01-08" not in json.loads((out / "fx_daily_rates.json").read_text())["rates"]
    rates.iloc[0, 0] = 0
    rates.to_csv(folder / "fx_daily_rates.csv", index_label="date")
    with pytest.raises(ValueError, match="positive FX"):
        ratios.load_fx_rates()
