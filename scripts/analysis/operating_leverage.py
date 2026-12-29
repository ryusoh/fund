"""Shadow operating economics in USD millions and percentage points."""

from __future__ import annotations

from math import isclose

from scripts.analysis.annual_plan import require
from scripts.analysis.valuation_consensus import Row, number

MOVE_PP = 2.0
COSTS = ("grossMarginPct", "variableOpexPct", "fixedOpexM")


def operating_case(case: Row) -> Row:
    """Price one annual GAAP path. Cost of revenue is already in gross margin."""
    sales = case["salesM"]
    require(number(sales) and sales > 0, "Invalid annual sales")
    gross, variable, fixed = (case[k] for k in COSTS)
    require(number(gross) and gross <= 100, "Invalid gross margin")
    require(number(variable) and 0 <= variable <= 100, "Invalid variable expense rate")
    require(number(fixed) and fixed >= 0, "Invalid fixed expense")
    gp = sales * gross / 100
    expenses = sales * variable / 100
    profit = gp - expenses - fixed
    margin = 100 * profit / sales
    require(number(margin) and margin <= 100, "Invalid implied operating margin")
    return dict(
        **case,
        grossProfitM=gp,
        variableOpexM=expenses,
        operatingProfitM=profit,
        marginPct=margin,
    )


def _swing(base: Row, path: Row) -> Row:
    """Move sales at base unit economics first, then change costs on path sales."""
    sales = path["salesM"]
    return dict(
        volumeM=(sales - base["salesM"]) * (base["grossMarginPct"] - base["variableOpexPct"]) / 100,
        grossMarginM=sales * (path["grossMarginPct"] - base["grossMarginPct"]) / 100,
        variableRateM=sales * (base["variableOpexPct"] - path["variableOpexPct"]) / 100,
        fixedM=base["fixedOpexM"] - path["fixedOpexM"],
        profitChangeM=path["operatingProfitM"] - base["operatingProfitM"],
        marginChangePp=path["marginPct"] - base["marginPct"],
    )


def _threshold(base: Row, target: float, up: bool) -> Row:
    """Reverse-solve each driver separately. Flat or asymptotic paths may never cross."""
    sales = base["salesM"]
    variable = base["variableOpexPct"]
    fixed = base["fixedOpexM"]
    room = base["grossMarginPct"] - variable - target
    if isclose(room, 0, abs_tol=1e-10):
        room = 0.0
    required_gross = target + variable + 100 * fixed / sales
    crossing = None
    if fixed > 0 and room > 0:
        crossing = 100 * fixed / room
        rule = "atLeast" if up else "atMost"
    else:
        # With positive fixed costs the contribution rate is an unattainable ceiling.
        meets = (room >= 0 and fixed == 0) if up else room <= 0
        rule = "all" if meets else "none"
    return dict(
        targetMarginPct=target,
        profitAtCentralSalesM=sales * target / 100,
        requiredGrossMarginPct=required_gross,
        grossMarginChangePp=required_gross - base["grossMarginPct"],
        salesRule=rule,
        salesBoundaryM=crossing,
    )


def leverage(levels: Row, trailing: float) -> Row:
    base = levels["central"]
    return dict(
        trailingMarginPct=trailing,
        forecastChangePp=base["marginPct"] - trailing,
        expansion=_threshold(base, trailing + MOVE_PP, True),
        contraction=_threshold(base, trailing - MOVE_PP, False),
        swings={key: _swing(base, levels[key]) for key in ("low", "high")},
    )


def _direction(move: float) -> str:
    if abs(move) < MOVE_PP and not isclose(abs(move), MOVE_PP, rel_tol=0, abs_tol=1e-10):
        return "inside"
    return "expansion" if move > 0 else "contraction"


def settle(forecast: Row, trailing: float, sales: float, profit: float) -> Row:
    """Allocate the sales/margin interaction to margin. Use reported sales as denominator."""
    actual = 100 * profit / sales
    predicted = forecast["marginPct"]
    error = predicted - actual
    volume = (forecast["salesM"] - sales) * actual / 100
    margin = forecast["salesM"] * error / 100
    return dict(
        actualMarginPct=actual,
        analystErrorPp=error,
        analystAbsolutePp=abs(error),
        trailingErrorPp=trailing - actual,
        trailingAbsolutePp=abs(trailing - actual),
        forecastMove=_direction(predicted - trailing),
        actualMove=_direction(actual - trailing),
        salesEffectM=volume,
        marginEffectM=margin,
        salesEffectPctOfSales=100 * volume / sales,
        marginEffectPctOfSales=100 * margin / sales,
    )
