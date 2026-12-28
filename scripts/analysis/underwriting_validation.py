"""Walk-forward diagnostics and valuation attribution on private underwriting inputs."""

from __future__ import annotations

from copy import deepcopy
from datetime import date
from statistics import mean, median

from scripts.analysis.underwriting import (
    CASES,
    HORIZONS,
    accessible,
    amount,
    bridge,
    dated,
    elapsed,
    evaluate,
    fraction,
    need,
    paths,
    rates,
    validate,
)
from scripts.analysis.valuation_consensus import Row


def present(plan: Row, flat: float | None = None, *, shift: float = 0) -> float:
    """Direct operating DCF with opening net cash. No benchmark discount."""
    data = paths(plan)
    curve = rates(plan["rates"], plan["baseYear"], len(data["base"]))
    if flat is not None:
        curve = [amount(flat, 1e-12)] * len(curve)
    curve = [amount(r + shift, 1e-12) for r in curve]
    return discounted(plan, data, curve)


def discounted(plan: Row, data: Row, curve: list[float]) -> float:
    """Discount a fresh operating path, consuming its first stub in place."""
    initial = dict(
        year=plan["baseYear"],
        shares=plan["shares"],
        eps=1,
        cashPS=(plan["cash"] - plan["debt"]) / plan["shares"],
    )
    if dated(plan):
        current_shares = data["base"][0]["shares"]
        need(
            all(rows[0]["shares"] == current_shares for rows in data.values()),
            "inconsistent as-of shares",
        )
        initial["shares"] = current_shares
        initial["cashPS"] = accessible(plan["currentNetCash"], plan["access"]) / current_shares
        curve[0] = (1 + curve[0]) ** elapsed(plan, plan["fiscalEnds"][0]) - 1
        for rows in data.values():
            rows[0]["flow"] -= plan["elapsedFlow"] / rows[0]["shares"]
    return float(
        sum(
            (1 - fraction(plan.get("totalLossProbability", 0)))
            * plan["cases"][k]["prob"]
            * bridge([initial, *rows], [0.0, *curve], plan["cases"][k]["terminal"], 1, signed=True)[
                "equity"
            ]
            for k, rows in data.items()
        )
    )


def reverse(plan: Row, price: float) -> float | None:
    """Solve for a single flat rate. Do not extrapolate beyond the bracket."""
    low = max(0.0001, max(c["terminal"]["growth"] for c in plan["cases"].values()) + 0.0001)
    high = 0.75
    if low >= high or not present(plan, low) >= price >= present(plan, high):
        return None
    for _ in range(45):
        mid = (low + high) / 2
        if present(plan, mid) > price:
            low = mid
        else:
            high = mid
    return float((low + high) / 2)


def historical_price(row: Row) -> Row:
    """All dates describe availability, not fiscal period ends."""
    cutoff = date.fromisoformat(row["close"])
    plan = row["plan"]
    validate(plan)
    dates = [row["filed"], row["guideDate"], row["ratesDate"], row["betaThrough"], plan["asOf"]]
    need(all(date.fromisoformat(x) <= cutoff for x in dates), "lookahead in historical inputs")
    need(
        plan["baseYear"] <= cutoff.year
        and all(p["year"] < cutoff.year for p in plan["rates"]["pairs"]),
        "future fiscal or market inputs",
    )
    need(
        all(date.fromisoformat(v["date"]) <= cutoff for v in plan["evidence"].values()),
        "lookahead in evidence",
    )
    need(
        all(date.fromisoformat(x) <= date.fromisoformat(plan["asOf"]) for x in dates),
        "lookahead at forecast vintage",
    )
    need(row["source"].startswith("https://"), "missing vintage source")
    price = amount(row["price"], 1e-12)
    eps = amount(row["eps"], 1e-12)
    estimates = dict(
        curve=present(plan),
        flat=present(plan, 0.1),
        peer=amount(row["peerPe"], 1e-12) * eps,
        prior=amount(row["priorValue"], 1e-12),
    )
    return dict(
        close=row["close"],
        price=price,
        eps=eps,
        growth=amount(row["growth"], -1),
        regime=row["regime"],
        estimates=estimates,
    )


def _errors(rows: list[Row]) -> Row:
    result: Row = {}
    for model in rows[0]["estimates"]:
        changes = [row["estimates"][model] / row["price"] - 1 for row in rows]
        result[model] = dict(
            n=len(rows),
            bias=mean(changes),
            mape=mean(map(abs, changes)),
            medianAbsolute=median(map(abs, changes)),
            peMae=mean(abs(r["estimates"][model] - r["price"]) / r["eps"] for r in rows),
        )
    return result


def backtest(history: list[Row], through: str, holdout: str) -> Row:
    """Use only earlier multiples for the expanding and growth-conditioned controls."""
    rows = [historical_price(item) for item in history]
    return score_quarters(rows, through, holdout)


def score_quarters(rows: list[Row], through: str, holdout: str) -> Row:
    past: list[Row] = []
    scored = []
    quarters = set()
    for row in rows:
        close = date.fromisoformat(row["close"])
        key = (close.year, (close.month - 1) // 3)
        need(key not in quarters, "duplicate quarter")
        quarters.add(key)
        need(
            (not past or date.fromisoformat(past[-1]["close"]) < close)
            and close <= date.fromisoformat(through),
            "invalid vintage order",
        )
        if past:
            same = [p for p in past if (p["growth"] >= 0.15) == (row["growth"] >= 0.15)]
            for k, sample in (("median", past), ("conditioned", same or past)):
                row["estimates"][k] = row["eps"] * median(p["price"] / p["eps"] for p in sample)
            scored.append(row)
        past.append(row)
    cutoff = date.fromisoformat(holdout)
    test = [r for r in scored if date.fromisoformat(r["close"]) >= cutoff]
    need(0 < len(test) < len(scored), "require both development and holdout quarters")
    development = scored[: -len(test)]

    def by_regime(rows: list[Row]) -> Row:
        return {
            k: _errors([r for r in rows if r["regime"] == k]) for k in {r["regime"] for r in rows}
        }

    regimes = by_regime(scored)
    return dict(
        rows=scored,
        overall=_errors(scored),
        holdout=_errors(test),
        regimes=regimes,
        development=_errors(development),
        developmentByRegime=by_regime(development),
        missingHoldoutRegimes=sorted(set(regimes) - {r["regime"] for r in test}),
        holdoutByRegime=by_regime(test),
    )


def values(plan: Row, config: Row, price: float) -> Row:
    return {
        t: v["summary"]["bands"]["fair"]
        for t, v in evaluate(plan, config, price)["horizons"].items()
    }


def attribute(before: Row, after: Row, config: Row, price: float) -> Row:
    """Ordered substitutions. Interactions belong to the later step."""
    need(
        before["version"] == after["version"]
        and before.get("fiscalEnds") == after.get("fiscalEnds"),
        "changed calendar",
    )
    work = deepcopy(before)
    previous = values(work, config, price)
    deltas: Row = {}
    for name, keys in (
        ("operations", ("years",)),
        ("duration", ("stages",)),
        ("terminal", ("terminal",)),
        ("probabilities", ("prob",)),
        ("discount", ()),
    ):
        if name == "operations":
            work.pop("cashBasis", None)
            if "cashBasis" in after:
                work["cashBasis"] = after["cashBasis"]
            for key in ("cash", "debt", "shares", "drivers", "baseYear"):
                work[key] = after[key]
            if dated(after):
                for key in ("access", "currentNetCash", "elapsedFlow", "paidDividends"):
                    work[key] = after[key]
        if name == "probabilities":
            work["totalLossProbability"] = after.get("totalLossProbability", 0)
        if name == "discount":
            work["rates"] = after["rates"]
        for k in CASES:
            for key in keys:
                work["cases"][k][key] = after["cases"][k][key]
        current = values(work, config, price)
        deltas[name] = {t: current[t] - previous[t] for t in previous}
        previous = current
    return deltas


def outcomes(record: Row, actuals: list[Row], today: date) -> list[Row]:
    """Pair first observations once by fiscal horizon, never infer missing returns."""
    results = []
    obs = record["observed"]
    used = set()
    for a in sorted(actuals, key=lambda x: date.fromisoformat(x["filed"])):
        t = a["horizon"]
        need(t in HORIZONS and a["symbol"] == record["symbol"], "unmatched outcome")
        need(
            date.fromisoformat(obs)
            < date.fromisoformat(a["end"])
            <= date.fromisoformat(a["filed"])
            <= today,
            "future or stale outcome",
        )
        need(
            (
                a["end"] == record["valuation"]["horizons"][str(t)]["exitDate"]
                if dated(record["plan"])
                else date.fromisoformat(a["end"]).year == record["plan"]["baseYear"] + t
            ),
            "wrong fiscal end",
        )
        if t in used:
            continue
        used.add(t)
        exit_row = record["valuation"]["horizons"][str(t)]
        price = amount(a["price"], 1e-12)
        payout = amount(a["distributedPS"])
        realized = ((price + payout) / record["price"]) ** (1 / exit_row.get("elapsedYears", t)) - 1
        forecast = exit_row["summary"]
        results.append(
            dict(
                horizon=t,
                totalValueError=forecast["expectedTerminalTotalValue"] / (price + payout) - 1,
                returnError=forecast["expectedCagr"] - realized,
                epsError=exit_row["cases"]["base"]["eps"] - amount(a["eps"], -float("inf")),
            )
        )
    return results
