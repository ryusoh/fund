"""Dated 2030 AI infrastructure consistency checks. See the AI networking thesis.

All amounts are USD billions except shares, million devices, thousand dollars
per device and gigawatts. This is a reverse budget test, not a sizing input.
"""

import json
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Fabric:
    """Compare finished equipment and embedded silicon on separate ledgers."""

    market: float
    anet: float
    cls: float
    avgo: float
    content: float
    merchant_fraction: float

    def reconcile(self, nvda: float, mrvl: float, overlap: float = 0) -> dict[str, float | None]:
        """Overlap is CLS manufacturing already included in branded ANET sales."""
        amounts = (self.market, self.anet, self.cls, self.avgo, nvda, mrvl, overlap)
        if not all(math.isfinite(x) and x >= 0 for x in amounts):
            raise ValueError("invalid equipment or silicon amount")
        if not (
            0 < self.content <= 1
            and 0 <= self.merchant_fraction <= 1
            and 0 <= overlap <= min(self.anet, self.cls)
        ):
            raise ValueError("invalid chip fraction or manufacturing overlap")
        equipment = self.market - self.anet - self.cls + overlap
        # Spectrum switches use captive silicon. Merchant content fits only
        # inside the remaining boxes, including eligible ANET and CLS systems.
        merchant = self.market - (self.avgo + mrvl) / self.content
        return {
            "other_systems": equipment - nvda,
            "other_silicon": (self.market - nvda) * self.content - self.avgo - mrvl,
            "nvda_ceiling": min(equipment, merchant),
            "captive_headroom_at_peer_mix": self.market * (1 - self.merchant_fraction) - nvda,
            "avgo_minimum_merchant_share": (
                self.avgo / ((self.market - nvda) * self.content) if self.market > nvda else None
            ),
        }


OUT = Fabric(84, 10.08, 18.595, 16, 0.25, 0.85)
UP = Fabric(55, 3.85, 5.505, 11, 0.32, 0.80)


@dataclass(frozen=True)
class State:
    """Joint architecture and demand shocks conditional on fixed peer claims."""

    weight: float
    units: float
    asp: float
    network_per_unit: float
    nvda_out: float
    nvda_up: float
    mrvl_out: float
    mrvl_up: float
    custom: float
    other_compute: float


# Same cycle weights as the ticker draft. These are independent stress inputs.
STATES = {
    "bundled": State(0.20, 24, 37, 185 / 24, 24, 8, 0.5, 0.5, 170, 100),
    "mixed": State(0.55, 20, 34, 159 / 20, 15, 4, 1, 1, 207, 120),
    "open": State(0.25, 13.5, 29, 86 / 13.5, 8, 1, 2, 2, 240, 140),
}


def budget(
    state: State, *, equipment_share: float = 0.65, overlap: float = 0, annual_capex: float = 2500
) -> dict:
    """Minimum global customer spend, excluding unallocated infrastructure."""
    values = vars(state).values()
    if not all(math.isfinite(x) and x >= 0 for x in (*values, annual_capex)):
        raise ValueError("invalid scenario input")
    if not 0 < equipment_share <= 1 or state.weight > 1:
        raise ValueError("invalid fraction")
    out = OUT.reconcile(state.nvda_out, state.mrvl_out)
    up = UP.reconcile(state.nvda_up, state.mrvl_up)
    compute = state.units * state.asp
    network = state.units * state.network_per_unit
    outside = network - state.nvda_out - state.nvda_up
    if outside < 0 or not 0 <= overlap <= min(
        state.custom + state.other_compute, OUT.market + UP.market
    ):
        raise ValueError("inconsistent product allocation")
    # Deduct switches supplied inside custom racks. Other compute excludes
    # NVIDIA and AVGO and includes any Marvell custom silicon once.
    demand = (
        compute + outside + state.custom + state.other_compute + OUT.market + UP.market - overlap
    )
    slack = annual_capex * equipment_share - demand
    gaps = [
        f"{fabric}.{key}"
        for fabric, row in (("out", out), ("up", up))
        for key in ("other_systems", "other_silicon")
        if (balance := row[key]) is not None and balance < -1e-9
    ]
    if slack < 0:
        gaps.append("customer_budget")
    return {
        "out": out,
        "up": up,
        "nvda_dc": compute + network,
        "nvda_network_outside_backend_ethernet": outside,
        "gross_gw": state.units * 1.5,
        "equipment_spend": demand,
        "minimum_capex": demand / equipment_share,
        "equipment_headroom": slack,
        "annual_customer_contribution": demand * 0.12 / (1 - 1.12**-4),
        "conflicts": gaps,
        "peer_mix_conflicts": [
            label
            for label, row in (("out", out), ("up", up))
            if (headroom := row["captive_headroom_at_peer_mix"]) is not None and headroom < -1e-9
        ],
    }


def report() -> dict:
    """Report incompatible states without dropping or renormalizing them."""
    if not math.isclose(sum(s.weight for s in STATES.values()), 1):
        raise ValueError("scenario weights must sum to one")
    return {key: {"weight": s.weight, **budget(s)} for key, s in STATES.items()}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
