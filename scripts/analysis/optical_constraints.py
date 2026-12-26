"""Annual optical endpoint and overlapping vendor exposures. See ai-networking.md."""

import json
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Fabric:
    links: float
    copper: float
    dsp: float
    linear: float
    xpo: float
    npo: float
    cpo: float

    def endpoints(self, accelerators: float) -> dict[str, float]:
        mix = vars(self).copy()
        links = mix.pop("links")
        if (
            not math.isfinite(links * accelerators)
            or min(links, accelerators) <= 0
            or not all(0 <= x <= 1 for x in mix.values())
            or not math.isclose(sum(mix.values()), 1)
        ):
            raise ValueError("invalid links or architecture mix")
        return {key: 2 * links * accelerators * x for key, x in mix.items()}


OUT = Fabric(4, 0.05, 0.75, 0.05, 0.05, 0.04, 0.06)
UP = Fabric(6, 0.80, 0.02, 0.01, 0.07, 0.04, 0.06)


def exposure(
    accelerators: float = 60,
    out: Fabric = OUT,
    up: Fabric = UP,
    dsp_share: float = 0.625,
    engine_share: float = 20 / 72,
    laser_share: float = 0.25,
    spending: float = 1,
) -> dict[str, float]:
    """Millions of 1.6T ends, billions of USD. Freeze peer sales to test required share."""
    if not all(0 <= x <= 1 for x in (dsp_share, engine_share, laser_share)):
        raise ValueError("invalid share")
    if not math.isfinite(spending) or spending <= 0:
        raise ValueError("invalid spending")
    a, b = out.endpoints(accelerators), up.endpoints(accelerators)
    integrated = sum(row["cpo"] + row["npo"] for row in (a, b))
    dsp = a["dsp"] * dsp_share
    engines = (b["cpo"] + b["npo"]) * engine_share
    lasers = integrated * 2 * laser_share
    scale_out, scale_up = 96 * spending, 60 * spending
    return dict(
        dspM=dsp,
        enginesM=engines,
        lasersM=lasers,
        integratedM=integrated,
        xpoM=a["xpo"] + b["xpo"],
        otherComponentsM=195 - lasers,
        mrvlSalesB=dsp * 0.08 + engines * 0.2,
        mrvlContributionB=dsp * 0.08 * 0.63 + engines * 0.2 * 0.58,
        liteLaserB=lasers * 0.04,
        anetOut=11.52 / scale_out,
        anetUp=4.8 / scale_up,
        clsOut=19.635 / scale_out,
        clsUp=6.215 / scale_up,
        merchantOut=(18 + 5) / scale_out,
        merchantUp=13 / scale_up,
        nvdaEthernet=(500.96 + 430.68) * 0.1 * 0.4 / (scale_out + scale_up),
    )


def combination(wins: float, lost: float, displaced: float, prior: float = 0) -> dict[str, float]:
    """Volumes in millions. Prior gross package sales in USD billions."""
    if not all(math.isfinite(x) and x >= 0 for x in (wins, lost, displaced, prior)):
        raise ValueError("invalid volumes")
    gross = wins * 0.2
    sales = gross - lost * 0.08 - displaced * 0.04
    profit = gross * 0.50 - lost * 0.08 * 0.63 - displaced * 0.04 * 0.57
    return dict(
        salesB=sales,
        profitB=profit,
        ownerB=profit * 0.84 - gross * 0.10 - max(0, gross - prior) * 0.16,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                base=exposure(),
                digestion=exposure(45, spending=0.75),
                migration=exposure(out=Fabric(4, 0.05, 0.6, 0.05, 0.05, 0.04, 0.21)),
                joint=combination(8, 5, 4, 0.8),
            ),
            indent=2,
        )
    )
