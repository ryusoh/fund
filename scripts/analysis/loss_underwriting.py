"""Private specialist diagnostics for loss-making issuers. No live sizing."""

from __future__ import annotations

import json
import math
from pathlib import Path

from scripts.analysis.underwriting import CASES, amount, fraction, need, segment_sales
from scripts.analysis.valuation_consensus import Row


def _income(year: Row, interest: float) -> Row:
    """Reported sales and margins are net of customer warrant amortization."""
    revenue = amount(sum(segment_sales(s) for s in year["segments"].values()))
    ebit = revenue * amount(year["margin"], -math.inf, 1) - amount(year["opex"])
    tax = fraction(year["tax"])
    profit = ebit - max(ebit, 0) * tax
    pretax = ebit - interest
    net = pretax - max(pretax, 0) * tax
    sbc = amount(year["sbc"])
    warrants = amount(year["warrants"])
    ocf = net + amount(year["da"]) + sbc + warrants - amount(year["deltaWC"], -math.inf)
    return dict(
        year=year["year"],
        revenue=revenue,
        ebit=ebit,
        profit=profit,
        interest=interest,
        net=net,
        ocf=ocf,
        fcf=ocf - amount(year["capex"]),
        sbc=sbc,
        warrants=warrants,
    )


def _exceeds(value: float, limit: float) -> bool:
    return value > limit and not math.isclose(value, limit, rel_tol=1e-14, abs_tol=1e-6)


def _fund(state: Row, year: Row, row: Row, mode: str) -> Row:
    """Equity settles at year end. Insufficient committed capacity means failure."""
    awards = amount(year["employeeShares"])
    need(mode != "replacement" or awards == 0, "duplicate employee dilution")
    need(mode != "dilution" or not row["sbc"] or awards > 0, "missing employee dilution")
    cash = state["cash"] + row["fcf"] - (row["sbc"] if mode == "replacement" else 0)
    limit = amount(year["creditLimit"])
    debt = min(limit, max(0.0, state["debt"] + state["floor"] - cash))
    cash += debt - state["debt"]
    required = max(0.0, state["floor"] - cash)
    available = amount(year["equityLimit"])
    price = amount(year["issuePrice"], 1e-12)
    failed = _exceeds(required, available)
    raised = 0.0 if failed else min(required, available)
    shares = state["shares"] + awards + amount(year["customerShares"]) + raised / price
    return dict(
        row,
        cash=cash + raised,
        shares=shares,
        raised=raised,
        debt=debt,
        required=required,
        failed=failed,
        floor=state["floor"],
    )


def _exit(last: Row, case: Row, rate: float) -> float:
    if last["failed"] or case["wipeout"]:
        return 0.0
    terminal = case["terminal"]
    growth = fraction(terminal["growth"])
    roic = amount(terminal["roic"], 1e-12)
    need(growth < min(rate, roic), "invalid perpetuity")
    margin = fraction(terminal["ownerMargin"])
    need(
        last["profit"] > 0 and not _exceeds(last["revenue"] * margin, last["profit"]),
        "terminal profit unsupported",
    )
    owner = last["revenue"] * margin * (1 + growth) * (1 - growth / roic)
    return float((last["cash"] + owner / (rate - growth)) / last["shares"])


def _schedule(plan: Row, case: Row) -> list[Row]:
    years = case["years"]
    need(len(years) == 7 and type(case["wipeout"]) is bool, "seven years and exit required")
    state = dict(
        debt=0.0,
        cash=amount(plan["cash"]),
        shares=amount(plan["shares"], 1e-12),
        floor=amount(plan["floor"]),
    )
    rows = []
    for i, year in enumerate(years, 1):
        need(year["year"] == plan["baseYear"] + i, "fiscal gap")
        need(set(year["segments"]) == set(plan["drivers"]), "segment mismatch")
        interest = state["debt"] * fraction(year["coupon"])
        state = _fund(state, year, _income(year, interest), plan["mode"])
        rows.append(state)
        if state["failed"]:
            break
    need(
        not state["debt"] or bool(state["failed"]) or case["wipeout"],
        "repay credit before terminal",
    )
    need(
        not any(r["warrants"] for r in rows)
        or any(y["customerShares"] for y in years[: len(rows)])
        or case.get("alreadyIssued") is True
        or state["failed"] is True,
        "unreconciled customer warrants",
    )
    return rows


def _case(plan: Row, case: Row, rate: float) -> Row:
    rows = _schedule(plan, case)
    exit_ps = _exit(rows[-1], case, rate)
    return dict(
        rows=rows,
        exitPS=exit_ps,
        pv=exit_ps / (1 + rate) ** 7,
        funding=sum(r["raised"] for r in rows),
    )


def evaluate(plan: Row, rate: float) -> Row:
    """Discount retained cash and operating residual once, at the year-seven share count."""
    amount(rate, 1e-12)
    need(plan["mode"] in ("dilution", "replacement"), "invalid compensation mode")
    need(
        bool(plan["drivers"]) and len(set(plan["drivers"])) == len(plan["drivers"]),
        "invalid drivers",
    )
    cases = plan["cases"]
    need(set(cases) == set(CASES), "three cases required")
    total = sum(amount(c["prob"], 1e-12, 1) for c in cases.values())
    need(math.isclose(total, 1), "invalid probabilities")
    values = {k: _case(plan, c, rate) for k, c in cases.items()}
    pv = amount(sum(cases[k]["prob"] * v["pv"] for k, v in values.items()))
    return dict(cases=values, weightedPV=pv, holds=["specialist review required"])


def reverse(plan: Row, price: float) -> float | None:
    """Flat rate consistent with price for a fixed financing schedule."""
    amount(price, 1e-12)
    low = (
        max(
            [0.0]
            + [
                fraction(c["terminal"]["growth"])
                for c in plan["cases"].values()
                if not c["wipeout"] and not _schedule(plan, c)[-1]["failed"]
            ]
        )
        + 0.0001
    )
    high = 0.75
    if (
        low >= high
        or not evaluate(plan, low)["weightedPV"] >= price >= evaluate(plan, high)["weightedPV"]
    ):
        return None
    for _ in range(48):
        mid = (low + high) / 2
        if evaluate(plan, mid)["weightedPV"] > price:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def freeze(plan: Row, path: Path) -> None:
    """Create a private, exclusive operating record before supplying comparison prices."""
    need(
        set(plan)
        == {"symbol", "baseYear", "drivers", "cash", "floor", "shares", "mode", "cases", "rate"},
        "invalid forecast fields",
    )
    evaluate(plan, plan["rate"])
    data = json.dumps(plan, sort_keys=True, allow_nan=False)
    with path.open("x", encoding="utf-8") as dest:
        dest.write(data)
