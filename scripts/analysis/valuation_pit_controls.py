"""Retrospective pricing controls from weekly raw closes and first-filed fundamentals."""

import math
from datetime import date, timedelta
from statistics import mean, median
from typing import Any

Row = dict[str, Any]


def annual_cash(issuer: Row, start: date) -> tuple[Row, float] | None:
    annual = max(
        (a for a in issuer["statements"] if date.fromisoformat(a["filed"]) < start),
        key=lambda a: a["filed"],
        default=None,
    )
    if (
        not annual
        or not annual["accession"]
        or annual["comparativeMismatch"]
        or (start - date.fromisoformat(annual["filed"])).days > 400
    ):
        return None
    fields = [annual[k] for k in ("revenue", "cashMargin", "sbcMargin", "shares")]
    if any(x is None or not math.isfinite(x) for x in fields) or fields[3] <= 0:
        return None
    owner = fields[0] * (fields[1] - fields[2]) / fields[3]
    return annual, owner


def observations(history: Row, issuer: Row, through: date) -> list[Row]:
    """First complete week after each EPS release, using only earlier annual filings."""
    if (
        history["symbol"] != issuer["symbol"]
        or history["priceBasis"] != "rawClose"
        or history["priceBasisVerified"] is not True
        or history["epsPointInTimeCertified"] is not True
    ):
        raise ValueError("uncertified price or earnings basis")
    through = min(through, date.fromisoformat(history["asOf"][:10]))
    prices = [(date.fromisoformat(x["d"]), x["c"]) for x in history["prices"]]
    if any(a[0] >= b[0] for a, b in zip(prices, prices[1:], strict=False)):
        raise ValueError("unordered weekly closes")
    seen = set()
    rows = []
    for release in history["eps"]:
        filed = date.fromisoformat(release["d"])
        # A weekly bar can carry a Monday label. Wait seven days before using its value.
        week = next(((d, c) for d, c in prices if filed < d <= filed + timedelta(days=7)), None)
        if not week or week[0] + timedelta(days=7) > through:
            continue
        start, price = week
        if (
            filed in seen
            or not math.isfinite(price)
            or price <= 0
            or not math.isfinite(release["v"])
        ):
            raise ValueError("duplicate release or invalid observation")
        seen.add(filed)
        result = annual_cash(issuer, start)
        if result is None:
            continue
        annual, owner = result
        rows.append(
            dict(
                week=start.isoformat(),
                filed=release["d"],
                annual=annual["filed"],
                accession=annual["accession"],
                eps=release["v"],
                owner=owner,
                price=price,
            )
        )
    return sorted(rows, key=lambda row: row["week"])


def replay(history: Row, issuer: Row, through: date, split: date) -> Row:
    """Estimate a multiple from prior observations only. Never synthesize archived plans."""
    rows = observations(history, issuer, through)
    if any(
        date.fromisoformat(a["week"]) + timedelta(days=7) > date.fromisoformat(b["week"])
        for a, b in zip(rows, rows[1:], strict=False)
    ):
        raise ValueError("overlapping observation weeks")
    scored: list[Row] = []
    for i, row in enumerate(rows):
        if date.fromisoformat(row["week"]) < split or not i:
            continue
        past = rows[:i]
        counts = {}
        estimates = {"previous": past[-1]["price"]}
        for field in ("eps", "owner"):
            multiples = [x["price"] / x[field] for x in past if x[field] > 0]
            counts[field] = len(multiples)
            if multiples and row[field] > 0:
                estimates[field] = median(multiples) * row[field]
        scored.append(
            dict(row, previousWeek=past[-1]["week"], priorCounts=counts, estimates=estimates)
        )
    common = [x for x in scored if len(x["estimates"]) == 3]
    metrics = {}
    for k in ("previous", "eps", "owner"):
        errors = [x["estimates"][k] / x["price"] - 1 for x in common]
        if errors:
            metrics[k] = dict(bias=mean(errors), mape=mean(map(abs, errors)))
    return dict(
        kind="retrospective controls",
        observations=len(rows),
        common=len(common),
        split=split.isoformat(),
        metrics=metrics,
        scored=scored,
    )
