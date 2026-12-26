"""GOOG auction and hosted-hour assumptions. Sources in goog-monetization.md."""

from statistics import median

Series = tuple[float, ...]

# FY27–33 click and CPC growth rates. The late fade is an underwriting assumption.
BASE_CLICKS = (0.07, 0.065, 0.06, 0.05, 0.045, 0.04, 0.035)
BASE_CPC = (0.04, 0.04, 0.035, 0.035, 0.03, 0.025, 0.025)
BULL_CLICKS = (0.11, 0.10, 0.09, 0.08, 0.07, 0.06, 0.05)
BULL_CPC = (0.04, 0.04, 0.04, 0.04, 0.035, 0.03, 0.025)

# Year-over-year percentage changes at four 2026 quarter ends (Q4 through Dec 24).
# Same machine and zone throughout. Aggregate zones within region before taking ratios.
SPOT_CHANGES = {
    "tpu-v5litepod-1 asia-southeast1": (0.0, 0.0, 0.0, 0.0),
    "tpu-v5litepod-1 europe-west1": (-20.0, -20.0, -20.0, 0.0),
    "tpu-v5litepod-1 europe-west4": (-7.51, 7.76, 49.49, 73.41),
    "tpu-v5litepod-1 us-central1": (-39.97, -3.82, 39.72, 54.04),
    "tpu-v5litepod-1 us-east1": (-39.97, -3.82, 39.72, 54.04),
    "tpu-v5litepod-1 us-east5": (0.0, 0.0, -5.0, -5.0),
    "tpu-v5litepod-1 us-south1": (0.0, 15.5, 39.75, 50.0),
    "tpu-v5litepod-1 us-west1": (-39.97, -3.82, 39.72, 54.04),
    "tpu-v5litepod-1 us-west4": (0.0, -0.5, 8.39, 30.16),
    "tpu-v5p-8 europe-west1": (-20.2, -9.75, -5.69, -6.84),
    "tpu-v5p-8 europe-west4": (-6.73, -18.75, -20.51, -12.56),
    "tpu-v5p-8 us-central1": (-38.84, -51.1, -28.14, -31.81),
    "tpu-v5p-8 us-east1": (-38.84, -51.1, -28.14, -31.81),
    "tpu-v5p-8 us-east5": (0.0, -4.18, -43.26, -28.44),
    "tpu-v5p-8 us-south1": (-53.02, -65.47, -72.22, -65.86),
    "tpu-v6e-1 asia-southeast1": (-85.08, -73.53, -56.9, -38.64),
    "tpu-v6e-1 europe-west4": (18.67, 123.9, 117.28, 88.94),
    "tpu-v6e-1 us-central1": (-40.87, -5.94, -4.97, -23.35),
    "tpu-v6e-1 us-east1": (-40.87, -5.94, -4.97, -23.35),
    "tpu-v6e-1 us-east4": (-54.27, -53.47, -75.38, -71.04),
    "tpu-v6e-1 us-east5": (12.5, 18.12, 50.0, 50.0),
    "tpu-v6e-1 us-south1": (-28.57, -35.54, -61.4, -59.56),
    "tpu-v6e-1 us-west1": (-40.87, -5.94, -4.97, -23.35),
}
# One vote per region and machine. The reset share is a sensitivity, not RPO coverage.
RESET_DISCOUNT = -median(median(row) for row in SPOT_CHANGES.values()) / 100
RESET_SHARE = 1 / 3


def blended_prices(
    billed: Series,
    alternative: Series,
    opening: float,
    reset_share: float = RESET_SHARE,
    discount: float = RESET_DISCOUNT,
) -> Series:
    """Reprice retained hours and index incremental contracts to the buyer's outside cost."""
    if not 0 <= reset_share <= 1 or not 0 <= discount < 1:
        raise ValueError("Invalid renewal assumptions")
    if not billed or min(billed) < 0 or opening <= 0 or not alternative or min(alternative) <= 0:
        raise ValueError("Invalid hours or replacement economics")
    result: list[float] = []
    previous = 0.0
    for hours, cost in zip(billed, alternative, strict=True):
        new_price = opening * cost / alternative[0]
        retained = min(previous, hours)
        if retained:
            renewal = result[-1] * (1 - reset_share * discount)
            result.append((retained * renewal + (hours - retained) * new_price) / hours)
        else:
            result.append(new_price)
        previous = hours
    return tuple(result)
