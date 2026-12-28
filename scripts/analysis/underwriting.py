"""Private operating-company underwriting. No production configuration writes."""

from __future__ import annotations

import math
from datetime import date
from statistics import mean, median
from urllib.parse import urlparse

from scripts.analysis.belief_gap import _compute_valuation_summary, _extract_model_inputs
from scripts.analysis.valuation_consensus import Row, number

CASES = ("bear", "base", "bull")
HORIZONS = (3, 4, 5, 7)
PROFILES = {"hardware", "semiconductor", "manufacturing", "software", "platform", "industrial"}


class CashDeficit(ValueError):
    """A projected operating path requires additional financing."""


def need(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def amount(x: float, minimum: float = 0, maximum: float = math.inf) -> float:
    need(number(x) and minimum <= x <= maximum, "invalid operating input")
    return x


def fraction(x: float) -> float:
    return amount(x, 0, 1)


def slope(start: float, end: float, year: int, duration: int) -> float:
    need(type(duration) is int and duration > 0, "invalid fade duration")
    return start + min(year / duration, 1) * (end - start)


def calibrate(spec: Row, year: int) -> Row:
    """Keep Treasury and premium observations paired. Neutral debt and cash betas."""
    peers = spec["peers"]
    pairs = spec["pairs"]
    need(len(peers) >= 2 and len(pairs) >= 2, "insufficient rate controls")
    need(len({p["symbol"] for p in peers}) == len(peers), "duplicate peer")
    need(len({p["year"] for p in pairs}) == len(pairs), "duplicate rate year")
    need(all(type(p["year"]) is int and p["year"] < year for p in pairs), "future rate observation")
    betas = [
        amount(p["beta"]) * amount(p["marketCap"], 1e-12) / amount(p["ev"], 1e-12) for p in peers
    ]
    start = amount(spec["equityBeta"]) / (1 - amount(spec["cashFraction"], -math.inf, 0.999999))
    return dict(
        start=start,
        target=median(betas),
        peerBetas=betas,
        rf=mean(fraction(p["rf"]) for p in pairs),
        erp=mean(fraction(p["erp"]) for p in pairs),
    )


def rates(spec: Row, year: int, length: int) -> list[float]:
    c = calibrate(spec, year)
    need(max(spec["betaYears"], spec["rateYears"]) <= length, "rate fade extends beyond terminal")

    def rate(t: int) -> float:
        b = slope(c["start"], c["target"], t, spec["betaYears"])
        rf = slope(fraction(spec["rf"]), c["rf"], t, spec["rateYears"])
        erp = slope(fraction(spec["erp"]), c["erp"], t, spec["rateYears"])
        return amount(rf + b * erp, 1e-12)

    return [rate(i + 1) for i in range(length)]


def segment_sales(line: Row) -> float:
    if "tam" in line:
        need("units" not in line and "price" not in line, "ambiguous demand model")
        return amount(line["tam"]) * fraction(line["addressable"]) * fraction(line["share"])
    need("share" not in line and "addressable" not in line, "ambiguous share")
    return amount(line["units"]) * amount(line["price"])


def parent_bridge(plan: Row, y: Row, nopat: float, net: float, wc: float, capex: float) -> Row:
    """Allocate operating profit and investment, retaining parent-only financing."""
    part = fraction(y["minorityFraction"])
    invest = fraction(y.get("minorityInvestmentFraction", part))
    need(plan.get("cashBasis") == "parent", "require parent opening balances")
    minority = nopat * part
    return dict(
        minorityIncome=minority,
        parentNopat=nopat - minority,
        parentIncome=net - minority,
        parentDa=y["da"] * (1 - invest),
        parentWC=wc * (1 - invest),
        parentCapex=capex * (1 - invest),
    )


def dated(plan: Row) -> bool:
    return bool(plan["version"] == 2)


def elapsed(plan: Row, end: str) -> float:
    return (date.fromisoformat(end) - date.fromisoformat(plan["asOf"])).days / 365.2425


def sale_period(plan: Row, horizon: int) -> tuple[int, float]:
    if not dated(plan):
        return horizon, float(horizon)
    ends = plan["fiscalEnds"]
    times = [elapsed(plan, end) for end in ends]
    need(0 < times[0] <= 1.02, "invalid stub period")
    need(
        all(0.95 < b - a < 1.05 for a, b in zip(times, times[1:], strict=False)),
        "invalid fiscal spacing",
    )
    i = min(range(len(times)), key=lambda i: abs(times[i] - horizon))
    need(times[-1] >= horizon - 0.5, "missing exit year")
    need(abs(times[i] - horizon) <= 0.52, "missing exit year")
    return i + 1, times[i]


def accessible(net: float, policy: Row) -> float:
    """Reserve operating and legally unavailable balances before applying delay."""
    free = net - amount(policy["operating"]) - amount(policy["restricted"])
    factor = ((1 + fraction(policy["yield"])) / (1 + fraction(policy["required"]))) ** amount(
        policy["delay"]
    )
    need(factor <= 1, "cash credit above par")
    return float(min(free, 0) + max(free, 0) * factor * fraction(policy["recovery"]))


def stock_swap(y: Row, shares: float, cash: float, debt: float, policy: Row | None) -> Row:
    """Beginning-of-year transfer. Consideration shares raise no financing cash."""
    if "stockSwap" not in y:
        return {}
    swap = y["stockSwap"]
    need(
        isinstance(swap, dict) and set(swap) == {"issued", "cash", "debt", "paid"},
        "invalid stock swap",
    )
    need(y["shareChange"] == y["executionPrice"] == 0, "separate financing from stock swap")
    issued = amount(swap["issued"], 1e-12)
    net = cash - debt
    after = net + amount(swap["cash"]) - amount(swap["debt"]) - amount(swap["paid"])
    if policy is not None:
        net, after = accessible(net, policy), accessible(after, policy)
    return dict(
        retained=shares / (shares + issued), balanceDeltaPS=after / (shares + issued) - net / shares
    )


def operations(plan: Row, case: Row) -> list[Row]:
    """SBC is expensed as replacement cost. No addback or duplicate SBC dilution."""
    cash = amount(plan["cash"])
    debt = amount(plan["debt"])
    shares = amount(plan["shares"], 1e-12)
    out: list[Row] = []
    for i, y in enumerate(case["years"], 1):
        need(y["year"] == plan["baseYear"] + i, "non-contiguous fiscal path")
        policy = case["years"][i - 2]["access"] if dated(plan) and i > 1 else None
        transfer = stock_swap(y, shares, cash, debt, policy)
        if transfer:
            need(i > 1 or not dated(plan), "dated opening already includes completed swaps")
            swap = y["stockSwap"]
            shares += swap["issued"]
            cash += swap["cash"] - swap["paid"]
            debt += swap["debt"]
            need(cash >= 0, "unfunded stock swap")
        lines = y["segments"]
        need(set(lines) == set(plan["drivers"]), "missing or duplicate segment")
        sales = {k: segment_sales(v) for k, v in sorted(lines.items())}
        for k, v in sales.items():
            need(not v or y["year"] >= plan["drivers"][k]["launch"], "pre-launch revenue")
        revenue = amount(sum(sales.values()), 1e-12)
        gross = sum(sales[k] * fraction(v["grossMargin"]) for k, v in sorted(lines.items()))
        ebit = gross - amount(y["cashOpex"]) - amount(y["da"]) - amount(y["sbc"])
        tax = fraction(y["tax"])
        nopat = ebit - max(0, ebit) * tax
        pretax = ebit + cash * fraction(y["yield"]) - debt * fraction(y["coupon"])
        net = pretax - max(0, pretax) * tax
        wc = amount(y["deltaWC"], -math.inf)
        capex = amount(y["capex"])
        allocation: Row = {}
        da = y["da"]
        if "minorityFraction" in y:
            allocation = parent_bridge(plan, y, nopat, net, wc, capex)
            nopat, net = allocation["parentNopat"], allocation["parentIncome"]
            da, wc, capex = (
                allocation["parentDa"],
                allocation["parentWC"],
                allocation["parentCapex"],
            )
        op = nopat + da - wc - capex
        ocf = net + da + y["sbc"] - wc
        fcf = ocf - capex
        # Model the cash equivalent of replacing SBC awards. Other issuance
        # and buybacks change shares and cash at the stated execution price.
        change = amount(y["shareChange"], -math.inf)
        price = amount(y["executionPrice"], 1e-12 if change else 0)
        payout = amount(y.get("dividends", 0))
        if i == 1 and dated(plan):
            # The current balance already includes trades and paid dividends.
            remaining = elapsed(plan, plan["fiscalEnds"][0])
            current = amount(plan["currentNetCash"] + debt)
            financed = ebit + current * y["yield"] - debt * y["coupon"]
            interest = financed - max(0, financed) * tax - (ebit - max(0, ebit) * tax)
            cash = (
                current
                + op
                - plan["elapsedFlow"]
                + interest * remaining
                - (payout - plan["paidDividends"])
            )
        else:
            cash += fcf - y["sbc"] + change * price - payout
        shares = amount(shares + change, 1e-12)
        if not cash >= 0:
            raise CashDeficit("cash deficit requires explicit financing")
        out.append(
            dict(
                **allocation,
                **transfer,
                year=y["year"],
                dividendsPS=payout / shares,
                sales=sales,
                revenue=revenue,
                grossProfit=gross,
                sbc=y["sbc"],
                operatingIncome=ebit,
                operatingMargin=ebit / revenue,
                netIncome=net,
                netMargin=net / revenue,
                eps=net / shares,
                shares=shares,
                ocf=ocf,
                capex=capex,
                deltaWC=wc,
                fcf=fcf,
                netCash=cash - debt,
                cashPS=(cash - debt) / shares,
                nopatPS=nopat / shares,
                flow=op / shares,
            )
        )
    need(len(out) >= max(HORIZONS), "seven explicit operating years required")
    if dated(plan):
        ends = plan["fiscalEnds"]
        need(
            len(out) == len(ends)
            and all(
                date.fromisoformat(e).year == y["year"] for e, y in zip(ends, out, strict=True)
            ),
            "wrong operating calendar",
        )
        sale_period(plan, 7)
        for row, y in zip(out, case["years"], strict=True):
            row["cashPS"] = accessible(row["netCash"], y["access"]) / row["shares"]
        paid = amount(plan["paidDividends"])
        total = case["years"][0].get("dividends", 0)
        need(paid <= total, "paid dividends exceed annual total")
        out[0]["dividendsPS"] = (total - paid) / out[0]["shares"]
    return out


def extend(path: list[Row], case: Row) -> list[Row]:
    rows = list(path)
    for stage in case["stages"]:
        n = stage["years"]
        need(type(n) is int and 0 < n <= 100, "invalid duration")
        g = amount(stage["growth"], -0.99)
        reinvest = g / amount(stage["roic"], 1e-12)
        for _ in range(n):
            prior = rows[-1]
            profit = prior["nopatPS"] * (1 + g)
            rows.append(
                dict(
                    year=prior["year"] + 1,
                    shares=prior["shares"],
                    nopatPS=profit,
                    flow=profit * (1 - reinvest),
                )
            )
    return rows


def residual(last: Row, terminal: Row, rate: float) -> float:
    g = fraction(terminal["growth"])
    roic = amount(terminal["roic"], 1e-12)
    need(rate > g and roic > g and last["nopatPS"] > 0, "invalid terminal economics")
    return float(last["nopatPS"] * (1 + g) * (1 - g / roic) / (rate - g))


def bridge(
    rows: list[Row], curve: list[float], terminal: Row, t: int, *, signed: bool = False
) -> Row:
    """Ex-date value. The buyer never receives pre-sale flows a second time."""
    need(len(curve) == len(rows) and 0 < t <= len(rows), "calendar mismatch")
    sale = rows[t - 1]
    factor = 1.0
    flows = 0.0
    ownership = 1.0
    for row, r in zip(rows[t:], curve[t:], strict=True):
        if "retained" in row:
            # Transfer opening balances before discounting the new year's operations.
            ownership *= row["retained"]
            flows += factor * ownership * row["balanceDeltaPS"] * row["shares"] / sale["shares"]
        factor /= 1 + r
        flows += row["flow"] * factor * row["shares"] * ownership / sale["shares"]
    tail = (
        residual(rows[-1], terminal, curve[-1])
        * factor
        * rows[-1]["shares"]
        * ownership
        / sale["shares"]
    )
    equity = flows + tail + sale["cashPS"]
    need(
        math.isfinite(equity) and (signed or equity > 0) and math.isfinite(sale["eps"]),
        "nonpositive exit needs specialist valuation",
    )
    return dict(
        exitYear=sale["year"],
        flowPV=flows,
        tailPV=tail,
        cash=sale["cashPS"],
        eps=sale["eps"],
        equity=equity,
        pe=equity / sale["eps"] if sale["eps"] > 0 else None,
    )


def validate_ownership(plan: Row) -> None:
    years = [y for c in plan["cases"].values() for y in c["years"]]
    if "cashBasis" in plan or any(
        "minorityFraction" in y or "minorityInvestmentFraction" in y for y in years
    ):
        need(plan.get("cashBasis") == "parent", "require parent opening balances")
        need(all("minorityFraction" in y for y in years), "incomplete minority schedule")
    for y in years:
        need(y.get("sbcShareChange", 0) == 0, "cash replacement precludes SBC issuance")


def paths(plan: Row) -> dict[str, list[Row]]:
    need(plan["profile"] in PROFILES, "unsupported company type: specialist review required")
    need(set(plan["cases"]) == set(CASES), "three scenarios required")
    need(
        math.isclose(sum(amount(c["prob"], 1e-12, 1) for c in plan["cases"].values()), 1),
        "probabilities must sum to one",
    )
    keys = [d["scope"] for d in plan["drivers"].values()]
    need(len(set(keys)) == len(keys) and all(keys), "overlapping market scopes")
    validate_ownership(plan)
    result = {k: extend(operations(plan, c), c) for k, c in sorted(plan["cases"].items())}
    need(len({len(v) for v in result.values()}) == 1, "mismatched terminal years")
    return result


def loss_summary(outcomes: list[Row], inputs: Row, loss: float) -> Row:
    """Zero recovery before any payout. The live log-return solver excludes zero."""
    value = (1 - loss) * sum(x["prob"] * x["terminalTotalValue"] for x in outcomes)
    multiple = value / inputs["price"]
    t = inputs["horizon"]
    return dict(
        totalLossProbability=loss,
        expectedTerminalTotalValue=value,
        expectedMultiple=multiple,
        expectedCagr=multiple ** (1 / t) - 1,
        geometricCagr=-1.0,
        bands=dict(fair=value / (1 + inputs["benchmark"]) ** t),
        fullKelly=None,
        scaledKelly=None,
        recommendedWeight=None,
    )


def evaluate(
    plan: Row, config: Row, price: float, *, shift: float = 0, flat: float | None = None
) -> Row:
    need(config["symbol"] == plan["symbol"], "ticker mismatch")
    data = paths(plan)
    inputs = _extract_model_inputs(config, amount(price, 1e-12))
    if inputs["divRate"]:
        need(
            all("dividends" in y for c in plan["cases"].values() for y in c["years"]),
            "explicit dividends required",
        )
    length = len(data["base"])
    curve = rates(plan["rates"], plan["baseYear"], length)
    curve = [amount((flat if flat is not None else r) + shift, 1e-12) for r in curve]
    horizons: Row = {}
    for t in HORIZONS:
        index, years = sale_period(plan, t)
        cases = {k: bridge(data[k], curve, plan["cases"][k]["terminal"], index) for k in CASES}
        outcomes = []
        for k, v in cases.items():
            v["distributed"] = sum(y["dividendsPS"] for y in data[k][:index])
            total = v["equity"] + v["distributed"]
            multiple = total / price
            outcomes.append(
                dict(
                    prob=plan["cases"][k]["prob"],
                    terminalTotalValue=total,
                    multiple=multiple,
                    totalReturnCagr=multiple ** (1 / years) - 1,
                )
            )
        params = dict(inputs, horizon=years if dated(plan) else t)
        loss = fraction(plan.get("totalLossProbability", 0))
        summary = (
            loss_summary(outcomes, params, loss)
            if loss
            else _compute_valuation_summary(outcomes, params)
        )
        horizons[str(t)] = dict(cases=cases, summary=summary)
        if dated(plan):
            horizons[str(t)].update(exitDate=plan["fiscalEnds"][index - 1], elapsedYears=years)
    return dict(curve=curve, annual=data, horizons=horizons)


def validate(plan: Row) -> None:
    as_of = date.fromisoformat(plan["asOf"])
    need(
        plan["version"] in (1, 2) and plan["author"].strip() and plan["baseYear"] <= as_of.year,
        "invalid plan header",
    )
    need(
        not {"price", "consensus", "exitPe", "target"} & plan.keys(),
        "keep controls out of blind plan",
    )
    need(date.fromisoformat(plan["holdout"]) <= as_of, "future holdout")
    required = {
        "probabilities",
        "rates",
        "duration",
        "terminal",
        "accounting",
        "competition",
        "guidance",
        *plan["drivers"],
    }
    if fraction(plan.get("totalLossProbability", 0)):
        required.add("impairment")
    need(required <= plan["evidence"].keys(), "missing driver evidence")
    for item in plan["evidence"].values():
        link = urlparse(item["source"])
        need(
            link.scheme == "https"
            and link.hostname
            and link.path.strip("/")
            and date.fromisoformat(item["date"]) <= as_of,
            "invalid evidence vintage",
        )
        need(
            all(item[k].strip() for k in ("locator", "reason", "countercase", "falsifier"))
            and item["strength"] in ("direct", "proxy", "weak", "undisclosed"),
            "incomplete evidence",
        )
    if dated(plan):
        sale_period(plan, 7)
        need(plan["stubThrough"] == plan["asOf"], "stale opening cash")
        amount(plan["elapsedFlow"], -math.inf)
        accessible(plan["currentNetCash"], plan["access"])
    amount(plan["rates"]["marketCap"], 1e-12)
    need(
        math.isclose(
            excess_cash_fraction(plan),
            plan["rates"]["cashFraction"],
            abs_tol=1e-8,
        ),
        "inconsistent net cash fraction",
    )
    for peer in plan["rates"]["peers"]:
        need(
            peer["symbol"] != plan["symbol"] and date.fromisoformat(peer["through"]) <= as_of,
            "invalid peer vintage",
        )
    need(date.fromisoformat(plan["rates"]["through"]) < as_of, "use lagged issuer market data")


def excess_cash_fraction(plan: Row) -> float:
    """Use accessible excess cash for beta unlevering on dated plans so cash is not double-penalized."""
    cap = amount(plan["rates"]["marketCap"], 1e-12)
    if not dated(plan):
        return float((plan["cash"] - plan["debt"]) / cap)
    net = amount(plan["currentNetCash"], -math.inf)
    effective = max(0.0, accessible(net, plan["access"])) if net > 0 else net
    return float(effective / cap)
