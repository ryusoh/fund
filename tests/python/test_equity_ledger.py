"""Independent checks of share units, distributions and price clocks."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.portfolio.equity_ledger import distributions, equity_ledger, legacy_closes
from tests.python.test_step04_compute_holdings import step04
from tests.python.test_step06_compute_twrr import step06


def test_figure_values_reconcile_after_fractional_position_closes(monkeypatch):
    from scripts.figures import generate_composition_data as composition
    from scripts.figures import generate_geography_data as geography

    dates = pd.date_range("2026-01-05", periods=2)
    h = pd.DataFrame({"A-B": [1.0, -0.0005], "C": [0.5, 0.5]}, index=dates)
    prices = pd.DataFrame({"A-B": [1000, np.nan], "C": [2, 3]}, index=dates)
    closes = step04.holding_closes(h, prices)
    expected = step04.compute_market_value(h, prices).tolist()
    monkeypatch.setattr(geography, "get_country_for_ticker", lambda *a, **kw: "United States")
    monkeypatch.setattr(geography, "load_country_allocations", lambda: {})
    comp, sectors = composition.calculate_daily_composition(h, closes, {}, {})
    geo = geography.calculate_daily_geography(h, closes, {})
    for frame in (comp, sectors, pd.DataFrame(geo)):
        assert frame["total_value"].tolist() == expected == [1001, 1.5]


def test_future_distributions_cannot_change_the_pre_ex_return():
    days = pd.date_range("2026-01-05", periods=4)
    shares = pd.DataFrame({"ETF": [10, 20, 10, 0]}, index=days)
    # Two 50-cent ex-dates with no economic loss and sales at both closes.
    prices = pd.DataFrame({"ETF": [9, 9, 9, 9]}, index=days)
    payments = distributions({"ETF": [[str(d.date()), 0.5] for d in days[2:]]}, shares.columns)
    marks, income = equity_ledger(shares, prices, payments)
    assert marks["ETF"].tolist() == pytest.approx([10, 10, 9.5, 9])
    assert income["ETF"].tolist() == [0, 0, 10, 5]
    wealth = step04.compute_market_value(shares, marks)
    flows = pd.Series([-100, -100, 95, 90], index=days)
    chain = step06.compute_twrr(wealth, flows, income=income.sum(axis=1))
    assert chain.tolist() == pytest.approx([1, 1, 1, 1])
    for n in (2, 3):
        observed = prices.iloc[:n] + (4 - n) * 0.5
        partial, cash = equity_ledger(shares.iloc[:n], observed, payments)
        np.testing.assert_allclose(marks.iloc[:n], partial)
        np.testing.assert_allclose(income.iloc[:n], cash)


def test_ex_day_purchase_and_frozen_quote_do_not_receive_retroactive_income():
    days = pd.date_range("2026-01-05", periods=4)
    shares = pd.DataFrame({"ETF": [10, 20, 0, 0], "FUNDX": [5, 0, 0, 0]}, index=days)
    prices = pd.DataFrame({"ETF": [9, 9, 9, np.nan], "FUNDX": [10, 9, 9, 9]}, index=days)
    payments = pd.DataFrame({"ETF": [0, 1, 0, 1], "FUNDX": [0, 1, 0, 0]}, index=days)
    marks, income = equity_ledger(shares, prices, payments)
    assert marks.iloc[0].tolist() == pytest.approx([10, 10])
    assert income.iloc[1].tolist() == [10, 5]
    assert income.iloc[-1].sum() == 0


def test_prefer_observed_split_basis_quote_and_reject_unexplained_adjustments():
    days = pd.date_range("2026-01-05", periods=2)
    holdings = pd.DataFrame({"ETF": [10, 0]}, index=days)
    adjusted = pd.DataFrame({"ETF": [9.500001, 9.5]}, index=days)
    close = pd.DataFrame({"ETF": [10, 9.5]}, index=days)
    dividends = pd.DataFrame({"ETF": [0.0, 0.5]}, index=days)
    marks, cash = equity_ledger(holdings, adjusted, dividends, quoted_closes=close)
    pd.testing.assert_frame_equal(marks, close)
    assert cash.iloc[1, 0] == 5
    with pytest.raises(ValueError, match="Unreconciled"):
        equity_ledger(holdings, adjusted, dividends * 0, quoted_closes=close)
    with pytest.raises(ValueError, match="Invalid nominal"):
        equity_ledger(holdings, adjusted, dividends, quoted_closes=close * 0)


def test_missing_quote_cannot_earn_unverified_income_or_fill_from_future(caplog):
    days = pd.date_range("2026-01-05", periods=2)
    holdings = pd.DataFrame({"A": [1, 1]}, index=days)
    prices = pd.DataFrame({"A": [1, np.nan], "^GSPC": [1, 2]}, index=days)
    dividends = pd.DataFrame({"A": [0, 0]}, index=days)
    with pytest.raises(ValueError, match="held session"):
        equity_ledger(holdings, prices, dividends)
    marks, _ = equity_ledger(holdings, prices, dividends, delisted=frozenset({"A"}))
    assert marks.A.tolist() == [1, 1] and "delisted" in caplog.text
    with pytest.raises(ValueError, match="Missing ex-date"):
        equity_ledger(holdings, prices[["A"]], holdings)
    with pytest.raises(ValueError, match="pre-dividend"):
        legacy_closes(prices.A[::-1], holdings.A[::-1])
    for bad in (-holdings, holdings.iloc[::-1]):
        with pytest.raises(ValueError):
            equity_ledger(bad, prices, dividends)


@pytest.mark.parametrize(
    "cache",
    [
        {},
        {"A": [["2024-01-01", -1]]},
        {"A": [["2024-01-01", np.inf]]},
        {"A": [["2024-01-01", 1]] * 2},
    ],
)
def test_reject_invalid_distributions(cache):
    with pytest.raises(ValueError, match="dividend"):
        distributions(cache, pd.Index(["A"]))


def test_stale_archive_cannot_supply_a_closed_day_or_hide_wrong_dividend():
    # Thursday and Friday trade. A Saturday quote from a different vintage must not leak in.
    dates = pd.date_range("2026-01-08", periods=3)
    h = pd.DataFrame({"ETF": [1, 1, 1]}, index=dates)
    prices = pd.DataFrame({"ETF": [9, 9, np.nan]}, index=dates)
    actual = pd.DataFrame({"ETF": [10, 9, 77]}, index=dates)
    dividends = pd.DataFrame({"ETF": [0, 1, 0]}, index=dates)
    marks, _ = equity_ledger(h, prices, dividends, quoted_closes=actual)
    assert marks.ETF.tolist() == [10, 9, 9]
    with pytest.raises(ValueError, match="Unreconciled"):
        equity_ledger(h, prices, dividends * 0.5, quoted_closes=actual)
    with pytest.raises(ValueError, match="Invalid observed"):
        equity_ledger(h, prices * 0, dividends, quoted_closes=actual)


def test_off_session_price_does_not_move_live_or_delisted_holdings():
    days = pd.date_range("2026-01-09", periods=4)
    prices = pd.DataFrame({"AAA": [10, 15, None, 11], "OLD": [10, 15, None, 11]}, index=days)
    holdings = pd.DataFrame(1, index=days, columns=prices.columns)
    marks, _ = equity_ledger(holdings, prices, holdings * 0, delisted=frozenset({"OLD"}))
    assert marks.AAA.tolist() == [10, 10, 10, 11]
    assert marks.OLD.tolist() == [10, 10, 10, 11]


def test_frozen_opening_is_bound_to_the_first_trade_quote_and_date():
    days = pd.date_range("2023-12-17", periods=3)
    holdings = pd.DataFrame({"LLAP": [5, 5, 6]}, index=days)
    quotes = pd.DataFrame({"LLAP": [0.86, 0.88, 0.90]}, index=days)
    closes = pd.DataFrame({"LLAP": [5, 0.88, 0.90]}, index=days)
    frozen = frozenset({"LLAP"})
    marks, _ = equity_ledger(holdings, quotes, holdings * 0, quoted_closes=closes, delisted=frozen)
    assert marks.LLAP.tolist() == [0.86, 0.88, 0.90]
    with pytest.raises(ValueError, match="LLAP.*2023-12-17"):
        equity_ledger(holdings, quotes, holdings * 0)
    quotes.iloc[0, 0] = 1.50
    with pytest.raises(ValueError, match="LLAP.*2023-12-17"):
        equity_ledger(holdings, quotes, holdings * 0, delisted=frozen)


@pytest.mark.parametrize("bad", [0, -1, np.inf])
def test_session_filter_still_rejects_invalid_observed_prices(bad):
    days = pd.date_range("2026-01-09", periods=2)
    holdings = pd.DataFrame({"AAA": [1, 1]}, index=days)
    prices = pd.DataFrame({"AAA": [100, bad]}, index=days)
    with pytest.raises(ValueError, match="Invalid observed price for AAA"):
        equity_ledger(holdings, prices, holdings * 0)


@pytest.mark.parametrize("delisted", [frozenset(), frozenset({"AAA"})])
def test_no_opening_mark_from_weekend_quote_or_later_session(delisted):
    days = pd.date_range("2026-01-10", periods=3)
    holdings = pd.DataFrame({"AAA": [1, 1, 1]}, index=days)
    prices = pd.DataFrame({"AAA": [150, None, 100]}, index=days)
    with pytest.raises(ValueError, match="AAA.*2026-01-10"):
        equity_ledger(holdings, prices, holdings * 0, delisted=delisted)


@pytest.mark.parametrize("closing", [0, 1])
def test_missing_session_fails_even_when_index_quote_is_also_missing(closing):
    days = pd.date_range("2026-01-16", "2026-01-20")
    holdings = pd.DataFrame({"ETF": [1, 1, 1, 1, closing]}, index=days)
    quotes = pd.DataFrame(
        {"ETF": [10, None, None, None, None], "^GSPC": [5, None, None, None, None]}, index=days
    )
    with pytest.raises(ValueError, match="2026-01-20"):
        equity_ledger(holdings, quotes, holdings * 0)
    quotes.loc[days[-1], "ETF"] = 11
    assert equity_ledger(holdings, quotes, holdings * 0)[0].ETF.tolist() == [10, 10, 10, 10, 11]


@pytest.mark.parametrize("factor", [0.1, 0.2, 0.25, 0.5, 1.5, 2, 3, 5, 8, 9, 10])
def test_closed_security_with_unrecorded_rebase_fails(factor):
    from scripts.portfolio.equity_ledger import validate_split_basis

    dates = pd.date_range('2024-01-02', periods=3)
    marks = pd.DataFrame({'XYZ': [20 / factor, 19 / factor, 18 / factor]}, index=dates)
    trades = pd.DataFrame(
        dict(
            security=['XYZ', 'XYZ'],
            trade_date=dates[[0, 2]],
            executed_price=[20.04, 17.97],
            split_adjustment_factor=[1.0, 1.0],
            order_type=['Buy', 'Sell'],
        )
    )
    with pytest.raises(ValueError, match='XYZ'):
        validate_split_basis(trades, marks)
    trades['split_adjustment_factor'] = factor
    validate_split_basis(trades, marks)


def test_basis_screen_ignores_single_day_and_zero_price_grants():
    from scripts.portfolio.equity_ledger import validate_split_basis

    dates = pd.date_range('2024-01-02', periods=3)
    marks = pd.DataFrame({'XYZ': [20, 19, 18]}, index=dates)
    trades = pd.DataFrame(
        dict(
            security=['XYZ'] * 3,
            trade_date=dates[[0, 0, 2]],
            executed_price=[10, 10, 0],
            split_adjustment_factor=[1.0, 1.0, 1.0],
        )
    )
    validate_split_basis(trades, marks)


def test_only_linked_reinvestment_spends_prior_income_once():
    from scripts.portfolio.equity_ledger import validate_reinvestments

    dates = pd.date_range('2024-01-02', periods=4)
    earned = pd.DataFrame({'XYZ': [0, 10, 0, 0]}, index=dates)
    t = pd.DataFrame(
        dict(
            security=['XYZ'] * 3,
            trade_date=dates[[1, 1, 3]],
            order_type=['Buy'] * 3,
            cashflow_type=['Internal', 'External', 'Internal'],
            trade_value=[4, 1000, 6],
            reinvestment_ex_date=[dates[1], pd.NaT, dates[1]],
        )
    )
    validate_reinvestments(t, earned)
    with pytest.raises(ValueError, match="XYZ"):
        validate_reinvestments(pd.concat([t, t.tail(1)]), earned)
    with pytest.raises(ValueError, match="XYZ"):
        validate_reinvestments(t, earned * 0)
    with pytest.raises(ValueError, match="XYZ"):
        validate_reinvestments(t, earned.rename(columns={'XYZ': 'ELSE'}))
