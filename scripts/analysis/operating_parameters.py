"""Translate private operating outcomes into the live model's units, without prior weights."""

from __future__ import annotations

from scripts.analysis.kelly_math import _resolve_balance_adjustments
from scripts.analysis.valuation_consensus import Row, number


def matched_exit(record: Row, horizon: float, ends: list[str] | None) -> Row:
    """Use the same exit for the operating comparison and the parameter calculation."""
    horizons: dict[str, Row] = record["valuation"]["horizons"]
    if ends:
        return next((row for row in horizons.values() if row.get("exitDate") == ends[-1]), {})
    if record["plan"]["version"] == 2 and horizon < 5:
        return min(horizons.values(), key=lambda row: abs(row["elapsedYears"] - horizon))
    return horizons.get(f"{horizon:g}", {})


def comparison_eps(row: Row) -> float:
    """Use the reconciled scenario basis only where the underwriting provides it."""
    return float(row["modelEps"] if "modelEps" in row else row["eps"])


def balance_cash(config: Row, horizon: float) -> float:
    adjustments = _resolve_balance_adjustments(
        config["model"]["preferences"], config["market"], horizon
    )
    if adjustments is None:
        raise ValueError("invalid balance adjustments")
    return adjustments[1]


def _growth(
    growth: Row, annual: list[Row], start: float, end: float, years: float, dilution: float
) -> Row:
    """Invert the one- or two-stage EPS projection. Operating EPS is already diluted."""
    split = growth.get("nearTermYears")
    target = end * (1 + dilution) ** years
    if split is None or split == 0:
        return dict(epsCagr=(target / start) ** (1 / years) - 1)
    if not number(split) or not 0 < split < years or not float(split).is_integer():
        return {}
    mid = comparison_eps(annual[int(split) - 1]) * (1 + dilution) ** split
    if mid <= 0:
        return {}
    levels = dict(
        nearTermCagr=(mid / start) ** (1 / split) - 1,
        epsCagr=(target / mid) ** (1 / (years - split)) - 1,
    )
    if growth.get("firstYearEps") is not None and split > 1:
        first = comparison_eps(annual[0])
        if first <= 0:
            return {}
        levels["firstYearEps"] = first * (1 + dilution)
    return levels


def _levels(report: Row, name: str, live: Row, sale: Row, fixed_cash: float) -> tuple[Row, str]:
    record = report["underwriting"]
    snapshot = report["snapshot"]
    plan = record["plan"]
    levels = {}
    if not plan.get("totalLossProbability"):
        levels["prob"] = plan["cases"][name]["prob"]
    if name not in sale.get("cases", {}):
        return levels, "unmatched operating exit"
    case = sale["cases"][name]
    periods = case["exitYear"] - plan["baseYear"]
    annual = record["valuation"]["annual"][name]
    end = comparison_eps(annual[periods - 1])
    if end <= 0 or (
        "modelEps" not in annual[0] and any(y["epsBridge"] for y in report["paths"]["agent"])
    ):
        return levels, "reconcile nonpositive or adjusted earnings on the live basis"
    if "exitCashPerShare" in live["valuation"]:
        fixed_cash = levels["exitCashPerShare"] = case["cash"]
    if case["equity"] <= fixed_cash:
        return levels, "cash credit exhausts exit equity"
    levels["exitPe"] = (case["equity"] - fixed_cash) / end
    growth = live["growth"]
    years = snapshot["horizon"]
    paths = record["frozenConfig"]["model"]["preferences"].get("annualPlan", {}).get("paths", {})
    if ("interimEps" in growth and name not in paths) or "burnIn" in (live.get("drivers") or {}):
        return levels, "rebuild the underlying fiscal path"
    if years != periods and (
        growth.get("nearTermYears") or abs(sale.get("elapsedYears", years) - years) > 0.03
    ):
        return levels, "align the operating and live calendars"
    rates = _growth(
        growth,
        annual,
        snapshot["eps"],
        end,
        years,
        snapshot["dilution"],
    )
    if not rates:
        return levels, "reconcile stage dates and nonpositive earnings"
    return levels | rates, ""


def _drivers(record: Row, name: str, case: Row, drivers: Row) -> tuple[Row, Row, str]:
    """Compare matched fiscal amounts before offsetting changes in mix, margins or shares."""
    if not case:
        return {}, {}, ""
    if not drivers:
        return {}, {}, "missing live drivers"
    periods = case["exitYear"] - record["plan"]["baseYear"]
    if drivers.get("horizonYears") != periods:
        return {}, {}, "reconcile driver horizon"
    annual = record["valuation"]["annual"][name][periods - 1]
    implied = {"netMargin": annual["netMargin"], "sharesM": annual["shares"] / 1e6}
    if "modelEps" in annual:
        implied["netMargin"] = annual["modelEps"] * annual["shares"] / annual["revenue"]
    proposed = {key: drivers.get(key) for key in implied}
    legs = drivers.get("revenueBuild") or []
    sales = annual["sales"]
    authored = {leg["id"]: leg.get("valueB") for leg in legs if leg.get("id")}
    issue = (
        ""
        if len(legs) == len(authored) and sales.keys() == authored.keys()
        else "map unmatched segments"
    )
    implied.update({f"salesB.{key}": value / 1e9 for key, value in sales.items()})
    proposed.update({f"salesB.{key}": value for key, value in authored.items()})
    return implied, proposed, issue


_PRECISION = {"firstYearEps": 2, "exitPe": 2, "exitCashPerShare": 2, "sharesM": 6}


def parameter_bridge(report: Row) -> Row:
    """Compare level estimates with the proposal. Only display precision absorbs a residual."""
    if "underwriting" not in report:
        return {}
    record = report["underwriting"]
    config = record["frozenConfig"]
    prefs = config["model"]["preferences"]
    horizon = report["snapshot"]["horizon"]
    sale = matched_exit(record, horizon, prefs.get("fiscalEnds"))
    fixed_cash = balance_cash(config, horizon)
    result: Row = {}
    for name in record["plan"]["cases"]:
        live = report["snapshot"]["scenarios"].get(name)
        if not live:
            result[name] = dict(unmatched=["missing live case"])
            continue
        implied, issue = _levels(report, name, live, sale, fixed_cash)
        case = sale.get("cases", {}).get(name, {})
        drivers, authored, mapping = _drivers(record, name, case, live.get("drivers") or {})
        fields = live["growth"] | live["valuation"] | {"prob": live.get("prob")}
        proposed = {key: fields.get(key) for key in implied} | authored
        implied.update(drivers)
        residual = {}
        for key, target in implied.items():
            if not number(proposed.get(key)):
                issue = issue or f"missing live {key}"
                continue
            delta = round(proposed[key] - target, _PRECISION.get(key, 4))
            if delta:
                residual[key] = delta
        result[name] = dict(
            implied=implied,
            proposed=proposed,
            residual=residual,
            unmatched=[reason for reason in (issue, mapping) if reason],
            exitYear=case.get("exitYear"),
            elapsedYears=sale.get("elapsedYears", horizon) if case else None,
            modelYears=horizon,
            startingEps=report["snapshot"]["eps"],
            operatingExitEps=case.get("eps"),
            operatingExitEquity=case.get("equity"),
        )
    return result
