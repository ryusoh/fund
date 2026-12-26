"""CPO production burn-in, calendar 2027–31 spending and Aehr fiscal orders.

See AEHR thesis §4.1. Quantities are millions of 1.6T endpoints and USD millions,
except whole tools and USD per parallel laser channel.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from itertools import pairwise

from scripts.analysis.burn_in import Row, cpo_cells, equipment_sales

# FY26–32. CY30 averages FY30 and FY31. FY32 contributes to CY31, never FY31.
_ENDS_M = (0, 0.5, 2, 6, 14, 28, 48)
_INTEGRATION_RAMP = (0, 0, 0.15, 0.30, 0.60, 1, 1.25)


@dataclass(frozen=True)
class Market:
    """Market assumptions, separate from Aehr's win rate and booked photonics sales."""

    ends_2030_m: float = 25
    integrated: float = 0.10
    wafer_hours: float = 24
    ends_per_pic: float = 2
    extra_pic_share: float = 0
    laser_hours: float = 24
    channel_usd: float = 250
    net_els_share: float = 0

    def __post_init__(self) -> None:
        if not all(math.isfinite(x) for x in vars(self).values()) or self.ends_2030_m < 0:
            raise ValueError("invalid CPO demand")
        if not all(
            0 <= x <= 1 for x in (self.integrated, self.extra_pic_share, self.net_els_share)
        ):
            raise ValueError("invalid CPO share")
        if min(self.wafer_hours, self.ends_per_pic, self.laser_hours, self.channel_usd) <= 0:
            raise ValueError("invalid CPO hours, bandwidth or price")


CASES = {
    "800G ports": Market(ends_2030_m=12.5),
    "Central": Market(),
    "ELS channel $125": Market(channel_usd=125),
    "ELS channel $500": Market(channel_usd=500),
    "3.2T ports": Market(ends_2030_m=50),
    "10% net ELS win": Market(net_els_share=0.10),
    "Broader PIC screening": Market(wafer_hours=48, extra_pic_share=0.5),
    "High intensity": Market(wafer_hours=48, extra_pic_share=0.5, ends_per_pic=1),
    "Zero CPO volume": Market(ends_2030_m=0),
}


@dataclass(frozen=True)
class Spend:
    year: int
    ends_m: float
    wafer_m: float
    external_m: float
    new_cells: float

    @property
    def total_m(self) -> float:
        return self.wafer_m + self.external_m


def _workloads(market: Market, tools: Row) -> list[tuple[Row, float]]:
    """Return FY26–32 PIC workloads and the cost of installed laser capacity."""
    anchor = (_ENDS_M[4] + _ENDS_M[5]) / 2
    if not 0 < tools["utilization"] <= 1:
        raise ValueError("invalid CPO utilization")
    path = []
    for volume, ramp in zip(_ENDS_M, _INTEGRATION_RAMP, strict=True):
        ends = volume * market.ends_2030_m / anchor
        integrated = min(1, market.integrated * ramp)
        external = ends * (1 - integrated)
        # The optional second operation screens the externally lit PIC itself.
        pic = tools | dict(
            endsM=ends,
            integrated=integrated + (1 - integrated) * market.extra_pic_share,
            endsPerPic=market.ends_per_pic,
            hours=market.wafer_hours,
        )
        # Eight lasers per 32 lanes at 200G gives two lasers per 1.6T end.
        channels_m = (
            external * 2 * tools["screened"] * market.laser_hours / (8760 * tools["utilization"])
        )
        path.append((pic, channels_m * market.channel_usd))
    return path


def industry_spend(market: Market, tools: Row, cards: Row) -> list[Spend]:
    """Price new pooled capacity and annual refreshes on opening cell equivalents."""
    fiscal = [
        (pic["endsM"], cpo_cells(pic | dict(winRate=1.0)), laser)
        for pic, laser in _workloads(market, tools)
    ]
    calendar = [
        tuple((a + b) / 2 for a, b in zip(left, right, strict=True))
        for left, right in pairwise(fiscal)
    ]
    set_m = cards["cardsPerCell"] * cards["unitB"] * 1000
    cell_m = tools["unitB"] * 1000 + set_m
    _, installed, lasers = calendar[0]
    rows = []
    for year, (ends, cells, required) in enumerate(calendar[1:], 2027):
        new = max(0.0, cells - installed)
        wafer = new * cell_m + installed * 0.25 * set_m
        rows.append(Spend(year, ends, wafer, max(0.0, required - lasers), new))
        installed += new
        lasers = max(lasers, required)
    return rows


def aehr_orders(market: Market, tools: Row, cards: Row) -> list[Spend]:
    """Price FY27–31 orders, carrying forward qualified tools across generations."""
    rows = []
    installed = tools["prior"]
    # Apply the same market shock to each state's FY31 mix and duration.
    anchor = Market()
    program = replace(
        market,
        integrated=min(1.0, tools["integrated"] * market.integrated / anchor.integrated),
        wafer_hours=min(48.0, tools["hours"] * market.wafer_hours / anchor.wafer_hours),
    )
    path = _workloads(program, tools)
    lasers = path[0][1]
    for year, (pic, required) in enumerate(path[1:-1], 2027):
        # Add a spare and one design set only when demand outgrows shared capacity.
        dedicated = cpo_cells(pic) > tools["shared"]
        pic.update(prior=installed, siteBuffer=int(dedicated))
        kits = cards | dict(designSets=int(dedicated and installed == 0))
        wafer = equipment_sales(
            [dict(id="cpo-fox", inputs=pic), dict(id="cpo-waferpak", inputs=kits)]
        )
        installed += kits["newCells"]
        # Only consider sales beyond the broad photonics line. FY27 is half elapsed.
        net = max(0.0, required - lasers) * market.net_els_share * (0.5 if year == 2027 else 1)
        rows.append(Spend(year, pic["endsM"], wafer, net, kits["newCells"]))
        lasers = max(lasers, required)
    return rows
