"""Point-in-time operating states and a separately scored trend projection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import mean, median

from scripts.analysis.annual_plan import require
from scripts.analysis.operating_forecast import Forecast, Observation, issue
from scripts.analysis.valuation_consensus import Row, number

BAND = 0.05


def direction(rate: float) -> int:
    return int(rate > BAND) - int(rate < -BAND)


def _rate(current: float, previous: float) -> float:
    return (current - previous) / abs(previous)


@dataclass(frozen=True)
class Regime:
    state: str
    early: float
    recent: float
    scores: tuple[float, ...]
    guidance: float | None
    support: float
    impulse: float
    weight: float

    def project(self, base: float, analyst: float, horizon: int) -> float:
        require(
            horizon in (1, 2) and number(base) and base > 0 and number(analyst),
            "Invalid projection",
        )
        first = base * (1 + self.impulse)
        path = first if horizon == 1 else first * (1 + self.support * self.impulse)
        return (1 - self.weight) * analyst + self.weight * path

    def details(self) -> Row:
        return asdict(self)


def _classify(sales: list[float], profits: list[float], guide: float | None) -> Regime:
    require(len(sales) == len(profits) == 4, "Need four comparable quarters")
    scores = tuple((s + p) / 2 for s, p in zip(sales, profits, strict=True))
    extra = [] if guide is None else [guide]
    early = mean(scores[:2])
    recent = median([*scores[-2:], *extra])
    sign = direction(recent)
    turn = direction(early) * sign < 0
    if turn:
        label = "upturn" if sign > 0 else "downturn"
    else:
        label = {1: "expansion", -1: "contraction", 0: "mixed"}[sign]
    votes = [*(scores[2:] if turn else scores), *extra]
    support = sum(direction(v) == sign for v in votes) / len(votes) if sign else 0.0
    impulse = mean(profits[-2:])
    weight = support / 2 if sign == direction(impulse) else 0.0
    return Regime(label, early, recent, scores, guide, support, impulse, weight)


def classify(packet: Row, masked: bool, midpoint: float | None = None) -> Regime:
    """Use only disclosed packet figures. Never infer levels from separate indices."""
    unavailable = Regime("unavailable", 0, 0, (), None, 0, 0, 0)
    if masked:
        require(midpoint is None, "Masked guidance must come from the masked packet")
        s = packet["revenue"]["quarterly_growth_pct"]
        p = packet["operating_income"]["quarterly_growth_pct"]
        guide = packet["next_q1_sales_guidance_growth_pct"]
        if not all(map(number, s + p)) or len(s) != 4 or len(p) != 4:
            return unavailable
        return _classify(
            [v / 100 for v in s], [v / 100 for v in p], None if guide is None else guide / 100
        )
    q = packet["quarters"]
    if len(q) != 8 or not all(number(r.get(k)) for r in q for k in ("revenue", "operating_income")):
        return unavailable
    if any(not r[k] for r in q[:4] for k in ("revenue", "operating_income")):
        return unavailable

    def changes(metric: str) -> list[float]:
        return [_rate(q[i + 4][metric], q[i][metric]) for i in range(4)]

    if midpoint is not None and not q[4]["revenue"]:
        return unavailable
    guide_rate = None if midpoint is None else _rate(midpoint, q[4]["revenue"])
    return _classify(changes("revenue"), changes("operating_income"), guide_rate)


def compare_regimes(
    current: Forecast, state: str, history: list[Observation], states: dict[Forecast, str]
) -> Row:
    """Use the trend path as Forecast.model and freeze each state at issuance."""
    valid = {"mixed", "expansion", "contraction", "upturn", "downturn", "unavailable"}
    require(state in valid, "Unknown state")
    matched = []
    for obs in history:
        prior = obs.origin
        if obs.filed >= current.cutoff or prior.cutoff >= current.cutoff:
            continue
        if (prior.masked, prior.horizon) != (current.masked, current.horizon):
            continue
        require(states.get(prior) in valid, "Missing historical state")
        if state != "unavailable" and states[prior] == state:
            matched.append(obs)
    previous = issue(current, history)
    conditional = issue(current, matched)
    return dict(
        estimates=dict(
            agent=current.agent,
            pooled=previous["adjusted"]["agent"],
            trend=current.model,
            state=conditional["adjusted"]["agent"],
            combined=conditional["adjusted"]["model"],
        ),
        pooled=previous,
        conditional=conditional,
    )
