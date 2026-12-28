"""Independent operating benchmarks and lagged forecast error calibration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import sqrt
from statistics import median

from scripts.analysis.annual_plan import require
from scripts.analysis.valuation_consensus import Row, number

METHODS = ("agent", "model", "blend")
PRIOR_WEIGHT = 4


def _ratio(new: float, old: float) -> float:
    require(number(new) and number(old) and old > 0 and new > 0, "Need positive comparable levels")
    return new / old


def _second(recent: float, last: float, earlier: float) -> float:
    """Geometric midpoint of recent momentum and three-year compound growth factors."""
    return sqrt(recent * _ratio(last, earlier) ** (1 / 3))


def _expenses(row: Row) -> float:
    return float(row["gross_profit"] - row["operating_income"])


def _factor(factors: list[float], outlook: float | None) -> float:
    if outlook is not None:
        require(number(outlook) and outlook > 0, "Invalid sales guidance")
        return median([*factors, outlook])
    return median(factors)


def full_model(packet: Row, midpoint: float | None) -> Row:
    """Two annual levels on the common sales scale. No prior or agent forecast."""
    years, q = packet["annual"], packet["quarters"]
    require(len(years) == 5 and len(q) == 8, "Need five annual and eight quarterly rows")
    latest, prior = years[-1], years[-4]
    recent = [_ratio(q[i]["revenue"], q[i - 4]["revenue"]) for i in (6, 7)]
    q1 = q[4]["revenue"]
    growth = _factor(recent, None if midpoint is None else _ratio(midpoint, q1))
    sales = (latest["revenue"] - q1) * growth + (q1 * growth if midpoint is None else midpoint)
    gm = _ratio(sum(r["gross_profit"] for r in q[-2:]), sum(r["revenue"] for r in q[-2:]))
    costs = _ratio(sum(map(_expenses, q[-2:])), sum(map(_expenses, q[2:4])))
    opex = _expenses(latest) * costs
    sales2 = sales * _second(growth, latest["revenue"], prior["revenue"])
    opex2 = opex * _second(costs, _expenses(latest), _expenses(prior))
    return dict(
        profit=[sales * gm - opex, sales2 * gm - opex2],
        sales=[sales, sales2],
        grossMargin=gm,
        operatingExpenses=[opex, opex2],
        salesFactor=growth,
        expenseFactor=costs,
        guidance=midpoint,
    )


def masked_model(packet: Row) -> Row:
    """Separate indices imply a margin index, never a level of margins."""
    rev, op = packet["revenue"], packet["operating_income"]
    sales, profit = rev['annual_index'], op['annual_index']
    guide = packet["next_q1_sales_guidance_growth_pct"]
    rates = [1 + x / 100 for x in rev["quarterly_growth_pct"][-2:]]
    earnings = [1 + x / 100 for x in op["quarterly_growth_pct"][-2:]]
    growth = _factor(rates, None if guide is None else 1 + guide / 100)
    shift = median(_ratio(p, s) for p, s in zip(earnings, rates, strict=True))
    margin = _ratio(profit[-1], sales[-1])
    sales1 = sales[-1] * growth
    sales2 = sales1 * _second(growth, sales[-1], sales[-4])
    margin1 = margin * shift
    margin2 = margin1 * _second(shift, margin, _ratio(profit[-4], sales[-4]))
    return dict(
        profit=[sales1 * margin1, sales2 * margin2],
        sales=[sales1, sales2],
        relativeMargins=[margin1, margin2],
        salesFactor=growth,
        marginFactor=shift,
    )


@dataclass(frozen=True)
class Forecast:
    key: str
    cutoff: date
    horizon: int
    masked: bool
    base: float
    agent: float
    model: float

    def estimates(self) -> dict[str, float]:
        require(
            type(self.horizon) is int
            and self.horizon in (1, 2)
            and number(self.base)
            and self.base > 0,
            "Invalid base or horizon",
        )
        require(self.key.strip() and type(self.masked) is bool, "Missing origin or cohort")
        require(number(self.agent) and number(self.model), "Invalid forecasts")
        return dict(agent=self.agent, model=self.model, blend=self.agent / 2 + self.model / 2)


@dataclass(frozen=True)
class Observation:
    origin: Forecast
    end: date
    filed: date
    actual: float
    source: str

    def residuals(self) -> Row:
        f = self.origin
        require(
            f.cutoff < self.end < self.filed and self.source.strip(),
            "Invalid realization provenance",
        )
        require(number(self.actual), "Invalid realization")
        return dict(
            key=f.key,
            origin=f.cutoff.isoformat(),
            end=self.end.isoformat(),
            filed=self.filed.isoformat(),
            source=self.source,
            residuals={k: (self.actual - v) / f.base for k, v in f.estimates().items()},
        )


def issue(current: Forecast, history: list[Observation]) -> Row:
    """Only earlier, already published errors of the same kind can affect this call."""
    raw = current.estimates()
    used = []
    for row in history:
        old = row.origin
        if (old.horizon, old.masked) != (current.horizon, current.masked):
            continue
        if row.filed >= current.cutoff or old.cutoff >= current.cutoff:
            continue
        require(current.key != old.key, "In-sample realization")
        used.append(row.residuals())
    n = len(used)
    require(len({r["key"] for r in used}) == n, "Repeated calibration origin")
    weight = n / (n + PRIOR_WEIGHT)
    offsets = {m: median(r["residuals"][m] for r in used) if n else 0.0 for m in METHODS}
    adjusted = {m: raw[m] + current.base * weight * offsets[m] for m in METHODS}
    require(all(map(number, adjusted.values())), "Nonfinite adjusted forecast")
    return dict(n=n, weight=weight, offsets=offsets, used=used, raw=raw, adjusted=adjusted)
