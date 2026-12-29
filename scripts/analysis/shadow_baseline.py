"""Walk-forward revenue forecasts from dated first filings, outlooks and archived estimates."""

from __future__ import annotations

import calendar
import math
import re
from datetime import date, timedelta
from itertools import combinations
from statistics import correlation, mean, median
from urllib.parse import urlsplit

from scripts.analysis.annual_plan import digest, require
from scripts.analysis.valuation_consensus import Row, number

BLEND_VERSION = "paired-reliability-v2"
MODELS = ("runRate", "guidance", "trend", "structural", "street")
Ledger = dict[tuple[int, int], Row]
DAY = timedelta(days=1)


def _amount(value: float) -> float:
    require(number(value) and value > 0, "Invalid sales, cost or capacity level")
    return value


def _link(row: Row) -> None:
    url = urlsplit(row["source"])
    require(url.scheme == "https" and url.hostname and url.path.strip("/"), "Need source URL")


def _end(label: date, policy: str) -> date:
    if policy == "lastSunday":
        return label - timedelta(days=(label.weekday() + 1) % 7)
    require(policy == "monthEnd", "Unsupported year-end convention")
    return label


def _shift(day: date, n: int, last: bool = False) -> date:
    year = day.year + n
    stop = calendar.monthrange(year, day.month)[1]
    return date(year, day.month, stop if last else min(stop, day.day))


def _known(rows: list[Row], as_of: date) -> Ledger:
    """Only original YTD statements. Reject duplicates instead of revising an earlier issue."""
    known: Ledger = {}
    for row in rows:
        filed = date.fromisoformat(row["filed"])
        if filed >= as_of:
            continue
        _link(row)
        start = date.fromisoformat(row["start"])
        end = date.fromisoformat(row["end"])
        q = row["q"]
        fy = row["fy"]
        require(type(q) is int and 1 <= q <= 4 and type(fy) is int, "Invalid fiscal key")
        require(end.year <= fy <= end.year + int(q < 4), "Invalid fiscal year")
        require(0 < (filed - end).days <= 120, "Invalid filing clock")
        require(abs((end - start).days + 1 - 91 * q) <= 14, "Need original cumulative period")
        _amount(row["salesM"])
        for key in ("capacityM", "costM"):
            if key in row:
                _amount(row[key])
        require((fy, q) not in known, "Duplicate original filing")
        known[fy, q] = row
    return known


def _quarter(rows: Ledger, y: int, q: int) -> Row | None:
    row = rows.get((y, q))
    prior = rows.get((y, q - 1)) if q > 1 else None
    if row is None or (q > 1 and prior is None):
        return None
    start = date.fromisoformat(row["start"])
    if prior:
        require(prior["start"] == row["start"] and prior["filed"] < row["filed"], "Mixed YTD basis")
        start = date.fromisoformat(prior["end"]) + DAY
    days = (date.fromisoformat(row["end"]) - start).days + 1
    require(72 <= days <= 112, "Invalid fiscal quarter")
    result: Row = dict(days=days)
    for field in ("salesM", "costM"):
        if field in row and (not prior or field in prior):
            result[field] = _amount(row[field] - (prior[field] if prior else 0))
    return result


def _season(rows: Ledger, y: int, q: int) -> float | None:
    """Center daily sales around the quarter so a rising trend is not seasonality."""
    ratios = []
    for year in range(y - 3, y):
        window = []
        for offset in range(-2, 3):
            delta, index = divmod(q - 1 + offset, 4)
            part = _quarter(rows, year + delta, index + 1)
            if part:
                window.append(part["salesM"] / part["days"])
        if len(window) == 5:
            center = (0.5 * window[0] + sum(window[1:4]) + 0.5 * window[4]) / 4
            ratios.append(center / window[2])
    return median(ratios) if len(ratios) >= 2 else None


def _outlook(data: Row, rows: Ledger, y: int, stop: date, decision: date, days: int) -> Row:
    q = data["quarter"]
    fy, next_q = (y, 4) if q == 3 else (y + 1, 1)
    guides = [
        row
        for row in data["guidance"]
        if date.fromisoformat(row["filed"]) < decision and (row["fy"], row["q"]) == (fy, next_q)
    ]
    if not guides:
        return {}
    g = max(guides, key=lambda r: r["filed"])
    _link(g)
    require(sum(r["filed"] == g["filed"] for r in guides) == 1, "Ambiguous guidance")
    last = date.fromisoformat(rows[y, q]["end"])
    if next_q == 4:
        length = (stop - last).days
    elif data["calendar"] == "lastSunday":
        length = 91
    else:
        length = round(days / 4)
    # The normalized quarterly run rate is separate from the legal reporting date.
    deadline = last + DAY * length
    if next_q == 1 and data["calendar"] == "monthEnd":
        year, month = divmod(last.month + 2, 12)
        deadline = date(
            last.year + year, month + 1, calendar.monthrange(last.year + year, month + 1)[1]
        )
    require(
        72 <= length <= 112 and last < date.fromisoformat(g["filed"]) <= deadline,
        "Wrong guidance period",
    )
    require(isinstance(g["quote"], str) and len(g["quote"].strip()) >= 15, "Need outlook excerpt")
    require(_amount(g["lowM"]) <= _amount(g["highM"]), "Invalid guidance range")
    seasonal = _season(rows, fy, next_q)
    if not seasonal:
        return {}
    midpoint = (g["lowM"] + g["highM"]) / 2
    return dict(salesM=midpoint / length * days * seasonal, days=length, seasonal=seasonal, input=g)


def _vintage(rows: list[Row], label: date, decision: date) -> Row:
    available = []
    for row in rows:
        capture = date.fromisoformat(row["capture"])
        if capture >= decision or row["fiscalEnd"] != label.isoformat():
            continue
        observed = date.fromisoformat(row["asOf"])
        if (
            not decision - DAY * 120 <= observed <= capture
            or type(row["analysts"]) is not int
            or row["analysts"] < 2
        ):
            continue
        _link(row)
        require(re.fullmatch(r"[a-f0-9]{64}", row["archiveHash"]), "Missing archive digest")
        _amount(row["salesM"])
        available.append(row)
    return max(available, key=lambda v: (v["asOf"], v["capture"], v["archiveHash"]), default={})


def _structural(rows: Ledger, y: int, q: int, run: float, days: int) -> Row:
    """COGS is a throughput proxy. Carry current price/mix only once."""
    current = _quarter(rows, y, q)
    prior = _quarter(rows, y - 1, q)
    stock = rows[y, q].get("capacityM")
    if not (current and prior and current.get("costM") and prior.get("costM") and stock):
        return {}
    turns = []
    for year in range(y - 3, y):
        part = _quarter(rows, year, q)
        capacity = rows.get((year, q), {}).get("capacityM")
        if part and part.get("costM") and capacity:
            turns.append(part["costM"] / part["days"] / capacity)
    if len(turns) < 2:
        return {}
    demand = current["costM"] / prior["costM"] * prior["days"] / current["days"]
    price_mix = current["salesM"] / current["costM"]
    demand_sales = run * demand
    supply_sales = stock * max(turns) * days * price_mix
    return dict(
        salesM=min(demand_sales, supply_sales),
        demandM=demand_sales,
        capacityM=supply_sales,
        salesPerCost=price_mix,
        installedM=stock,
        peakDailyTurns=max(turns),
    )


def _persistence(settled: list[Row]) -> float | None:
    """Fit log sales growth through the origin using previously settled same-horizon cases."""
    if len(settled) < 2:
        return None
    xx = sum(r["signal"] ** 2 for r in settled)
    if not xx:
        return 0.0
    xy = sum(r["signal"] * math.log(r["actualM"] / r["models"]["runRate"]) for r in settled)
    return max(0.0, min(1.0, float(xy / xx)))


def _weights(models: Row, settled: list[Row], legacy: bool) -> Row:
    """Relative absolute error against run-rate on paired years, shrunk toward parity."""
    stats: Row = {}
    for name in MODELS:
        pairs = [r for r in settled if name in r["models"]]
        n = len(pairs)
        score = 0.0
        if n:
            error = sum(abs(r["models"][name] / r["actualM"] - 1) for r in pairs) / n
            anchor = sum(abs(r["models"]["runRate"] / r["actualM"] - 1) for r in pairs) / n
            # Three neutral observations and a symmetric one-point error floor.
            loss = (n * error + 3 * anchor) / (n + 3)
            if name in models:
                score = (anchor + 0.01) / (loss + 0.01)
        stats[name] = dict(
            n=n,
            mape=error if n else None,
            matchedRunMape=anchor if n else None,
            rawWeight=score,
            weight=0.0,
        )
        if not legacy:
            # The run rate is available without estimating a relative advantage.
            reliability = 1.0 if name == "runRate" else n / (n + 3)
            stats[name].update(reliability=reliability, effectiveWeight=score * reliability)
    key = "rawWeight" if legacy else "effectiveWeight"
    total = sum(x[key] for x in stats.values())
    if not total:
        return dict(stats=stats, salesM=None)
    for row in stats.values():
        row["weight"] = row[key] / total
    return dict(stats=stats, salesM=sum(stats[k]["weight"] * v for k, v in models.items()))


def _paired_errors(settled: list[Row]) -> Row:
    """Compare only simultaneous forecasts of the same issuer's same fiscal year."""
    errors = []
    for row in settled:
        predictions = dict(row["models"], equal=mean(row["models"].values()))
        if row.get("salesM") is not None:
            predictions["baseline"] = row["salesM"]
        errors.append({k: v / row["actualM"] - 1 for k, v in predictions.items()})
    comparisons = {}
    for a, b in combinations((*MODELS, "equal", "baseline"), 2):
        pairs = [(e[a], e[b]) for e in errors if a in e and b in e]
        if not pairs:
            continue
        x, y = zip(*pairs, strict=True)
        comparisons[f"{a}/{b}"] = dict(
            n=len(pairs),
            mape={a: mean(map(abs, x)), b: mean(map(abs, y))},
            signedErrorCorrelation=(
                correlation(x, y) if len(pairs) >= 3 and min(len(set(x)), len(set(y))) > 1 else None
            ),
        )
    return comparisons


def _blend(models: Row, settled: list[Row], *, legacy: bool = False) -> Row:
    result = _weights(models, settled, legacy)
    if legacy:
        return result
    # Delete one settled error at a time while keeping each issued forecast fixed.
    influence = []
    for i, row in enumerate(settled):
        fit = _weights(models, settled[:i] + settled[i + 1 :], False)
        influence.append(
            dict(
                omittedEnd=row.get("issuerEnd"),
                salesM=fit["salesM"],
                weights={k: v["weight"] for k, v in fit["stats"].items()},
            )
        )
    return dict(
        **result,
        blendVersion=BLEND_VERSION,
        equalSalesM=mean(models.values()),
        pairedErrors=_paired_errors(settled),
        leaveOneYearOut=influence,
    )


def _issue(
    data: Row,
    rows: Ledger,
    label: date,
    decision: date,
    settled: list[Row],
    street: Row,
    *,
    legacy: bool = False,
) -> Row:
    y = label.year - 1
    q = data["quarter"]
    if not rows or rows.get((y, q), {}).get("end") != max(row["end"] for row in rows.values()):
        return {}
    current = _quarter(rows, y, q)
    prior = _quarter(rows, y - 1, q)
    season = _season(rows, y, q)
    stop = _end(_shift(label, -1, True), data["calendar"])
    end = _end(label, data["calendar"])
    if not (current and prior and season):
        return {}
    last = date.fromisoformat(rows[y, q]["end"])
    if not (
        0 < (decision - last).days <= 150
        and (last == stop if q == 4 else 72 <= (stop - last).days <= 112)
    ):
        return {}
    days = (end - stop).days
    run = current["salesM"] / current["days"] * days * season
    signal = (
        math.log(current["salesM"] / prior["salesM"] * prior["days"] / current["days"])
        * (end - last).days
        / 365.25
    )
    slope = _persistence(settled)
    guide = _outlook(data, rows, y, stop, decision, days)
    structure = _structural(rows, y, q, run, days)
    models: Row = dict(runRate=run)
    if slope is not None:
        models["trend"] = run * math.exp(slope * signal)
    for name, record in (("guidance", guide), ("structural", structure), ("street", street)):
        if "salesM" in record:
            models[name] = _amount(record["salesM"])
    return dict(
        decision=decision.isoformat(),
        issuerEnd=end.isoformat(),
        models=models,
        signal=signal,
        persistence=slope,
        seasonal=season,
        quarterDays=current["days"],
        targetDays=days,
        guidance=guide,
        structural=structure,
        street=street,
        trainingCount=len(settled),
        **_blend(models, settled, legacy=legacy),
    )


def build(
    data: Row, manifest: Row, decision: date, street: Row, through: str, *, legacy: bool = False
) -> Row:
    """Issue each historical year before revealing its first annual filing to later origins."""
    require(
        data["symbol"] == manifest["symbol"] and data["currency"] == "USD",
        "Wrong baseline issuer or currency",
    )
    for key, clock in (("statements", "filed"), ("guidance", "filed"), ("vintages", "capture")):
        require(
            all(date.fromisoformat(r[clock]) < decision for r in data[key]),
            "Post-cutoff baseline record",
        )
    require(
        data["quarter"] in (3, 4) and data["capacity"] in ("inventory", "netPpe"),
        "Unsupported basis",
    )
    label = date.fromisoformat(manifest["fiscalEnd"])
    require(
        label.month == data["fiscalMonth"] and (label + DAY).day == 1,
        "Need matching month-end label",
    )
    known = _known(data["statements"], decision)
    require(
        known
        and max(row["end"] for row in known.values()) == through
        and known.get((label.year - 1, data["quarter"]), {}).get("end") == through,
        "Unmatched baseline period",
    )
    history: list[Row] = []
    issue: Row = {}
    settled: list[Row] = []
    for i in range(label.year - min(y for y, _ in known), -1, -1):
        day = _shift(decision, -i)
        target = _shift(label, -i, True)
        rows = _known(data["statements"], day)
        settled = []
        for old in history:
            actual = rows.get((int(old["issuerEnd"][:4]), 4))
            if actual and actual["end"] == old["issuerEnd"]:
                settled.append(
                    dict(
                        **old,
                        actualM=actual["salesM"],
                        actualFiled=actual["filed"],
                        source=actual["source"],
                    )
                )
        benchmark = _vintage(data["vintages"], target, day) if i else street
        issue = _issue(data, rows, target, day, settled, benchmark, legacy=legacy)
        if i and issue:
            history.append(issue)
    require(
        issue and issue["salesM"] and sum(v["weight"] > 0 for v in issue["stats"].values()) >= 2,
        "Insufficient settled baseline history",
    )
    return dict(**issue, capacity=data["capacity"], history=settled, inputId=digest(data))
