"""Trading calendar for both the minimal weekly workflow and the data pipeline."""

import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar,
    GoodFriday,
    Holiday,
    USLaborDay,
    USMartinLutherKingJr,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
    sunday_to_monday,
)

from scripts.utils import market_sessions as market


def test_weekly_price_changes_need_no_scientific_packages() -> None:
    # The weekly digest installs only requests and beautifulsoup4.
    code = """
from scripts.utils.market_sessions import price_returns
changes = price_returns({'2026-04-02': 100, '2026-04-06': 125})
assert changes == {'2026-04-06': .25}
"""
    subprocess.run(
        [sys.executable, "-S", "-c", code], cwd=Path(__file__).resolve().parents[2], check=True
    )


def test_session_dates_match_independent_holiday_reference() -> None:
    dates = pd.bdate_range("2018-01-01", "2050-12-31")
    holidays = AbstractHolidayCalendar(
        rules=[
            Holiday("New Year", month=1, day=1, observance=sunday_to_monday),
            USMartinLutherKingJr,
            USPresidentsDay,
            GoodFriday,
            USMemorialDay,
            Holiday(
                "Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday
            ),
            Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
            USLaborDay,
            USThanksgivingDay,
            Holiday("Christmas", month=12, day=25, observance=nearest_workday),
        ]
    ).holidays(start=dates[0], end=dates[-1])
    mourning = pd.to_datetime(["2018-12-05", "2025-01-09"])
    expected = dates.difference(holidays).difference(mourning)
    actual = market.sessions(date(2018, 1, 1), date(2050, 12, 31))
    assert list(actual.date) == list(expected.date)


def test_calibration_only_uses_the_latest_uninterrupted_history():
    days = pd.to_datetime(["2026-01-15", "2026-01-16", "2026-01-20", "2026-01-22", "2026-01-23"])
    values = pd.Series([100, 102, 104, 109, 115], index=days)
    assert market.session_returns(values).index.tolist() == days[[1, 2, 4]].tolist()
    assert market.session_returns(values, latest_run=True).index.tolist() == [days[-1]]
    values.iloc[-1] = 0
    assert market.session_returns(values, latest_run=True).empty


def test_calibration_ends_at_last_reported_close_without_bridging_gaps() -> None:
    days = market.sessions(date(2026, 12, 18), date(2026, 12, 30)).tz_localize("America/New_York")
    closes = pd.Series([100, 101, None, 104, 105, 103, None, None], index=days)
    expected = market.session_returns(closes.iloc[:-2], latest_run=True)
    assert expected.index.tolist() == days[[4, 5]].tz_localize(None).tolist()
    pd.testing.assert_series_equal(market.session_returns(closes, latest_run=True), expected)
    assert market.session_returns(closes.iloc[-2:], latest_run=True).empty
    for invalid in (0, -1, float("inf")):
        closes.iloc[-2] = invalid
        assert market.session_returns(closes, latest_run=True).empty
