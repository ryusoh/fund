"""US equity sessions for historical returns and prospective outcome dates."""

from __future__ import annotations

import math
from datetime import date, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING, Any

US_PRICE_INDICES = frozenset({"^GSPC", "^IXIC", "^DJI"})

if TYPE_CHECKING:
    import pandas as pd


def _good_friday(year: int) -> date:
    """Gregorian computus, two days before Easter Sunday."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    offset = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * offset) // 451
    month, day = divmod(h + offset - 7 * m + 114, 31)
    return date(year, month, day + 1) - timedelta(days=2)


@lru_cache(maxsize=16)
def _closures(year: int) -> frozenset[date]:
    """US equity closures. Early closes remain sessions. Weekly alerts use only stdlib."""

    # https://www.nyse.com/trade/hours-calendars
    def weekday_from(month: int, day: int, target: int = 0) -> date:
        start = date(year, month, day)
        return start + timedelta(days=(target - start.weekday()) % 7)

    def observed(month: int, day: int) -> date:
        actual = date(year, month, day)
        # A Saturday New Year does not close the preceding December 31.
        return actual + timedelta(days={5: 0 if month == 1 else -1, 6: 1}.get(actual.weekday(), 0))

    closed = {
        observed(1, 1),
        weekday_from(1, 15),  # MLK Day
        weekday_from(2, 15),  # Washington's Birthday
        _good_friday(year),
        weekday_from(5, 25),  # Memorial Day
        observed(7, 4),
        weekday_from(9, 1),  # Labor Day
        weekday_from(11, 22, 3),  # Thanksgiving
        observed(12, 25),
    }
    if year >= 2022:
        closed.add(observed(6, 19))
    closed.update(d for d in (date(2018, 12, 5), date(2025, 1, 9)) if d.year == year)
    return frozenset(closed)


def is_session(day: date) -> bool:
    """Return whether the US equity market is scheduled to trade on this date."""
    if day.year < 2018:
        raise ValueError("Unsupported US session calendar before 2018")
    return day.weekday() < 5 and day not in _closures(day.year)


def session_on_or_after(target: date) -> date:
    """Choose the scheduled close independently of quote availability."""
    while not is_session(target):
        target += timedelta(days=1)
    return target


def session_on_or_before(target: date) -> date:
    """Map an off-session posting to the preceding scheduled close for unit checks."""
    while not is_session(target):
        target -= timedelta(days=1)
    return target


def sessions(start: date, end: date) -> pd.DatetimeIndex:
    import pandas as pd

    days = pd.date_range(start, end)
    return days[[is_session(day.date()) for day in days]]


def price_returns(
    price_map: Any, lookback_days: int = 0, through: date | None = None
) -> dict[str, float]:
    """Select adjacent equity sessions from a sparse, date-keyed quote archive."""
    if not isinstance(price_map, dict):
        return {}
    levels: dict[date, float] = {}
    for key, price in price_map.items():
        if (
            not isinstance(key, str)
            or isinstance(price, bool)
            or not isinstance(price, (int, float))
        ):
            continue
        try:
            day = date.fromisoformat(key[:10])
        except ValueError:
            continue
        if day.year < 2018 or (through and day > through) or not is_session(day):
            continue
        if day in levels:
            raise ValueError("Duplicate session close")
        levels[day] = float(price)
    ordered = sorted(levels.items())
    if lookback_days > 0:
        ordered = ordered[-(lookback_days + 1) :]
    return {
        b.isoformat(): current / prior - 1
        for (a, prior), (b, current) in zip(ordered, ordered[1:], strict=False)
        if session_on_or_after(a + timedelta(days=1)) == b
        and 0 < prior < math.inf
        and 0 < current < math.inf
    }


def session_returns(
    levels: pd.Series, *, latest_run: bool = False, wealth: bool = False
) -> pd.Series:
    """Compound across closures only. A missing quote invalidates both adjacent returns."""
    import numpy as np
    import pandas as pd

    if levels.empty:
        return pd.Series(dtype=float)
    series = levels.copy()
    series.index = pd.DatetimeIndex(series.index).tz_localize(None).normalize()
    if not series.index.is_unique or series.index.hasnans:
        raise ValueError('Invalid or duplicate price dates.')
    series = series.reindex(sessions(series.index.min().date(), series.index.max().date()))
    if latest_run:
        # A provider can publish volume before the adjusted close. End the
        # calibration at the last reported observation, keeping interior gaps.
        # A reported zero, negative or infinite price must still break the run.
        series = series.loc[: series.last_valid_index()]
    if wealth:
        previous = series.shift()
        valid = np.isfinite(series) & series.ge(0) & np.isfinite(previous) & previous.gt(0)
        return (series[valid] / previous[valid] - 1).dropna()
    series = series.where(np.isfinite(series) & (series > 0))
    if latest_run and series.isna().any():
        # A rolling calibration block may not jump over a missing price.
        series = series.loc[series.isna()[::-1].idxmax() :]
    return series.pct_change(fill_method=None).dropna()
