"""Alphabet cycle frequencies. Annual filing locators in goog-cycle-calibration.md."""

from __future__ import annotations

from collections.abc import Sequence

# Cash purchases of PP&E, positive USD millions. FY2013–25 by fiscal end year.
CAPEX = {
    "GOOG": (
        7358,
        11014,
        9950,
        10212,
        13184,
        25139,
        23548,
        22281,
        24640,
        31485,
        32251,
        52535,
        91447,
    ),
    "MSFT": (4257, 5485, 5944, 8343, 8129, 11632, 13925, 15441, 20622, 23886, 28107, 44477, 64551),
    "META": (1362, 1831, 2523, 4491, 6733, 13915, 15102, 15163, 18690, 31186, 27045, 37256, 69691),
    "ORCL": (650, 580, 1391, 1189, 2021, 1736, 1660, 1564, 2135, 4511, 8695, 6866, 21215),
    "INTC": (
        10711,
        10105,
        7326,
        9625,
        11778,
        15181,
        16213,
        14259,
        18733,
        24844,
        25750,
        23944,
        14646,
    ),
    "MU": (1442, 3107, 4021, 5817, 4734, 8879, 9780, 8223, 10030, 12067, 7676, 8386, 15857),
    "TXN": (412, 385, 551, 531, 695, 1131, 847, 649, 2462, 2797, 5071, 4820, 4550),
}
# FY2005–12 extends only Google's own history. FY2005–09 reported in thousands.
EARLY = (838.217, 1902.798, 2402.840, 2358.461, 809.888, 4018, 3438, 3273)
SEARCH = dict(
    enumerate((69811, 85296, 98115, 104062, 148951, 162450, 175033, 198084, 224532), 2017)
)
OWNED_ADS = (14413826, 15722486)  # FY2008–09 in thousands, broader than Search.


def starts(series: Sequence[float], first: int, *, multiple: float = 2.0) -> dict[int, int]:
    """First doubling of a run with two complete follow-ups. Zero means no severe cut."""
    result = {}
    active = False
    for i in range(2, len(series) - 2):
        boom = series[i] >= multiple * series[i - 2]
        if boom and not active:
            result[first + i] = next(
                (j for j in (1, 2) if series[i + j] <= 0.60 * series[i + j - 1]), 0
            )
        active = boom
    return result


def cohorts() -> dict[int, int]:
    """Count concurrent starts once, using the earliest severe cut in the group."""
    events: dict[int, int] = {}
    for ticker in ("GOOG", "MSFT", "META", "ORCL"):
        series = CAPEX[ticker]
        rows = starts(EARLY + series, 2005) if ticker == "GOOG" else starts(series, 2013)
        for year, lag in rows.items():
            if not events.get(year) or (lag and lag < events[year]):
                events[year] = lag
    return events


def search_controls() -> dict[int, bool]:
    """Weak analogues. Google 2009 and distinct chip capex drawdown years with Search data."""
    losses = {2009: OWNED_ADS[1] < OWNED_ADS[0]}
    for ticker in ("INTC", "MU", "TXN"):
        series = CAPEX[ticker]
        for year in SEARCH:
            i = year - 2013
            if year - 1 in SEARCH and series[i] <= 0.70 * series[i - 1]:
                losses[year] = SEARCH[year] < SEARCH[year - 1]
    return losses


def estimate(events: int, total: int, weight: float = 1.0) -> float:
    """Uniform Beta prior on each binary event, rounded to whole points for use."""
    return round((1 + events * weight) / (2 + total * weight), 2)


_LAGS = tuple(cohorts().values())
_LOSSES = tuple(search_controls().values())
CUT_FY28 = estimate(_LAGS.count(1), len(_LAGS))
CUT_BY_FY29 = estimate(sum(bool(lag) for lag in _LAGS), len(_LAGS))
SEARCH_LOSS = estimate(sum(_LOSSES), len(_LOSSES), 0.5)
