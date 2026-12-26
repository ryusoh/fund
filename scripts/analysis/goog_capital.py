"""December 2026 USD operating hurdle for Alphabet. All inputs are frozen at the review.

Source and estimation windows: docs/research/tickers/goog-upside-underwriting.md.
The scenario engine never fetches market data at runtime.
"""

from __future__ import annotations

from statistics import median

# Five and ten years of weekly adjusted GOOG and S&P 500 total returns to Dec 24.
BETA = 1.19
LONG_BETA = 1.0753
TREASURY = 0.0504
AA_SPREAD = 0.0068
EQUITY_B = 3555.424731136
DEBT_B = 141.118
DEBT_WEIGHT = DEBT_B / (EQUITY_B + DEBT_B)
TAX_RATE = 0.17

# NYU Stern ERPbymonth.xlsx, sheet 1, columns C and J. Monthly 10Y Treasury and
# trailing cash yield ERP in basis points, Jan 2022 through Dec 2026, in order.
# fmt: off
MONTHLY_BP = (
    (151, 424), (179, 456), (183, 475), (233, 473), (289, 514), (286, 507),
    (302, 601), (265, 542), (319, 545), (382, 621), (405, 548), (361, 526),
    (388, 594), (352, 554), (392, 558), (347, 544), (342, 530), (364, 525),
    (381, 500), (397, 483), (411, 490), (458, 484), (493, 488), (433, 453),
    (388, 460), (394, 450), (427, 433), (421, 423), (469, 440), (438, 427),
    (436, 412), (409, 412), (390, 406), (381, 394), (428, 431), (418, 407),
    (458, 433), (454, 427), (422, 435), (424, 461), (417, 458), (441, 423),
    (424, 421), (437, 415), (423, 394), (416, 401), (411, 395), (402, 399),
    (418, 423), (426, 425), (395, 437), (432, 477), (440, 436), (444, 431),
    (445, 420), (474, 423), (475, 409), (529, 370), (494, 379), (496, 397),
)
# fmt: on


def operating_rate(
    treasury: float, erp: float, beta: float = BETA, *, spread: float = AA_SPREAD
) -> float:
    """Levered equity beta, gross funding weights and an after-tax borrowing proxy."""
    equity = treasury + beta * erp
    debt = (treasury + spread) * (1 - TAX_RATE)
    return (1 - DEBT_WEIGHT) * equity + DEBT_WEIGHT * debt


def through_cycle(beta: float = BETA) -> float:
    """Reprice today's financing mix on paired observations to preserve rate/ERP covariance."""
    return median(operating_rate(r / 10000, e / 10000, beta) for r, e in MONTHLY_BP)


# Avoid spurious basis-point precision in a multi-decade forecast.
WACC = round(through_cycle() * 400) / 400


def rate_cases() -> dict[str, float]:
    """December 1 ERP alternatives on the December 24 Treasury, plus matched-month controls."""
    return {
        "underwritten": WACC,
        "paired_median": through_cycle(),
        "paired_long_beta": through_cycle(LONG_BETA),
        "dec_1_matched": operating_rate(0.0496, 0.0397),
        "cash_yield": operating_rate(TREASURY, 0.0397),
        "sustainable_payout": operating_rate(TREASURY, 0.0462),
        "normalized": operating_rate(TREASURY, 0.0355),
        "long_beta": operating_rate(TREASURY, 0.0397, LONG_BETA),
        "wide_spread": operating_rate(TREASURY, 0.0397, spread=AA_SPREAD + 0.01),
    }
