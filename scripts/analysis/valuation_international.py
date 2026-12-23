"""Private 20-F forecasts in filing units, isolated from USD portfolio signals."""

from __future__ import annotations

import math
import re
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts.analysis import valuation_forward as forward
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_replay import _hash

TAGS = {
    "ifrs-full": {
        "profit": "ProfitLoss",
        "operatingCash": "CashFlowsFromUsedInOperatingActivities",
        "revenue": "Revenue",
        "parent": "ProfitLossAttributableToOwnersOfParent",
        "eps": "DilutedEarningsLossPerShare",
        "shares": "AdjustedWeightedAverageShares",
    },
    "us-gaap": {
        "profit": "NetIncomeLoss",
        "operatingCash": "NetCashProvidedByUsedInOperatingActivities",
        "revenue": "RevenueFromContractWithCustomerExcludingAssessedTax",
        "parent": "NetIncomeLossAvailableToCommonStockholdersBasic",
        "eps": "EarningsPerShareDiluted",
        "shares": "WeightedAverageNumberOfDilutedSharesOutstanding",
    },
}
METRICS = ("profit", "operatingCash", "revenue", "eps")
DAY = timedelta(days=1)
MODEL = "20f-delta-v1"


def _periods(
    facts: Row, today: date
) -> dict[tuple[date, str], dict[tuple[date, date, str, str], Row]]:
    groups: dict[tuple[date, str], dict[tuple[date, date, str, str], Row]] = {}
    for namespace, tags in TAGS.items():
        tree = facts.get("facts", {}).get(namespace, {})
        for metric, tag in tags.items():
            for unit, entries in tree.get(tag, {}).get("units", {}).items():
                pattern = {"eps": "[A-Z]{3}/shares", "shares": "shares"}.get(metric, "[A-Z]{3}")
                if not re.fullmatch(pattern, unit):
                    continue
                for item in entries:
                    if item.get("form") != "20-F" or not item.get("accn"):
                        continue
                    a, b, stamp = (
                        sec._parse_iso_day(item.get(k)) for k in ("start", "end", "filed")
                    )
                    if (
                        not a
                        or not b
                        or not stamp
                        or not b < stamp <= today
                        or not 350 <= (b - a).days <= 380
                    ):
                        continue
                    key = (a, b, namespace, unit.split("/")[0])
                    cells = groups.setdefault((stamp, item["accn"]), {}).setdefault(key, {})
                    v = sec._to_finite(item.get("val"))
                    if cells.setdefault(metric, v) != v:
                        cells[metric] = None
    return groups


def _values(cells: Row, shares: float | None) -> Row:
    values = {k: cells[k] for k in METRICS[:-1] if cells.get(k) is not None}
    if values.get("revenue", 1) <= 0:
        del values["revenue"]
    income = cells.get("parent")
    if "parent" not in cells:
        income = cells.get("profit")
    eps = cells.get("eps")
    if (
        shares
        and shares > 0
        and eps is not None
        and income is not None
        and math.isclose(income / shares, eps, rel_tol=0.03, abs_tol=0.01)
    ):
        values.update(eps=eps, shares=shares)
    return values


def statements(facts: Row, today: date) -> list[Row]:
    """Require current and comparative profit in exactly one currency per first filing."""
    cik = str(facts.get("cik", "")).lstrip("0")
    if not re.fullmatch("[0-9]{1,10}", cik):
        return []
    by_end: dict[date, Row] = {}
    for (filed, accession), periods in sorted(_periods(facts, today).items()):
        end = max(key[1] for key in periods)
        if (filed - end).days > 180:
            continue
        if end in by_end:
            if by_end[end]["filed"] == str(filed):
                by_end[end].pop("current", None)
            continue
        row: Row = {
            "end": str(end),
            "filed": str(filed),
            "accession": accession,
            "cik": cik,
        }
        by_end[end] = row
        choices = []
        for (start, b, ns, unit), current in periods.items():
            if b != end or current.get("profit") is None:
                continue
            for (a, prior_end, other, currency), prior in periods.items():
                if (other, currency, prior_end) != (ns, unit, start - DAY) or prior.get(
                    "profit"
                ) is None:
                    continue

                choices.append(
                    dict(
                        start=str(start),
                        priorStart=str(a),
                        namespace=ns,
                        currency=unit,
                        current=_values(
                            current, periods.get((start, end, ns, "shares"), {}).get("shares")
                        ),
                        prior=_values(
                            prior, periods.get((a, prior_end, ns, "shares"), {}).get("shares")
                        ),
                    )
                )
        if len(choices) == 1:
            row.update(choices[0])
    return [by_end[end] for end in sorted(by_end)]


def _linked(left: Row, right: Row, metric: str) -> bool:
    keys = (metric, "shares") if metric == "eps" else (metric,)
    return bool(
        left.get("current")
        and right.get("current")
        and left["filed"] < right["filed"]
        and left["start"] == right["priorStart"]
        and date.fromisoformat(left["end"]) + DAY == date.fromisoformat(right["start"])
        and all(left[k] == right[k] for k in ("namespace", "currency", "cik"))
        and metric in right["current"]
        and (
            metric != "eps"
            or 2 / 3 <= right["current"]["shares"] / right["prior"].get("shares", math.inf) <= 1.5
        )
        and all(
            k in left["current"]
            and k in right["prior"]
            and math.isclose(left["current"][k], right["prior"][k], rel_tol=0.001)
            for k in keys
        )
    )


def _predict(values: list[float], past: list[Row]) -> Row | None:
    scale = statistics.median(map(abs, values))
    if not scale:
        return None
    flat = values[-1]
    trend = flat + statistics.median(b - a for a, b in zip(values[:-1], values[1:], strict=True))
    wins = sum(
        (abs(r["trend"]) < abs(r["flat"])) - (abs(r["trend"]) > abs(r["flat"])) for r in past
    )
    weight = 0.5 + 0.5 * wins / (4 + len(past))
    return {
        "scale": scale,
        "training": len(past),
        "trendWeight": weight,
        "estimates": {
            "flat": flat,
            "trend": trend,
            "equal": (flat + trend) / 2,
            "adaptive": flat + weight * (trend - flat),
        },
    }


def _errors(point: Row, actual: float) -> Row:
    return {k: (v - actual) / point["scale"] for k, v in point["estimates"].items()}


def replay(rows: list[Row]) -> Row:
    """Restart each metric after restatement, unit change or missing period."""
    pending = {}
    history: Row = {}
    breaks: Row = {}
    for metric in METRICS:
        breaks[metric] = []
        window: list[float] = []
        past: list[Row] = []
        records = []
        point = None
        for i, row in enumerate(rows):
            if not i or not _linked(rows[i - 1], row, metric):
                if point:
                    breaks[metric].append(rows[i - 1]["accession"])
                window = []
                past = []
                point = None
            if metric not in row.get("current", {}):
                continue
            actual = row["current"][metric]
            if point:
                errors = _errors(point, actual)
                past.append(errors)
                records.append(
                    {
                        "filed": row["filed"],
                        "source": rows[i - 1]["accession"],
                        "target": row["accession"],
                        "point": point,
                        "errors": errors,
                    }
                )
            window.append(actual)
            point = _predict(window[-4:], past) if len(window) >= 4 else None
        if point:
            pending[metric] = point
        history[metric] = records
    return {
        "statements": rows,
        "pending": pending,
        "historical": history,
        "unmatchedOrigins": breaks,
    }


def summary(scores: list[Row], *, prospective: bool = False) -> Row:
    arms = ["flat", "trend", "equal", "adaptive"]
    if prospective:
        arms.append("blend")
    groups: dict[str, dict[str, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for score in scores:
        for metric, errors in score["errors"].items():
            groups[metric][score["cik"]].append(errors)
    return {
        metric: {
            "issuers": len(issuers),
            "count": sum(map(len, issuers.values())),
            "meanScaledAbsoluteError": {
                arm: statistics.mean(
                    statistics.mean(abs(r[arm]) for r in records) for records in issuers.values()
                )
                for arm in arms
            },
        }
        for metric, issuers in groups.items()
    }


def _score(origin: Row, rows: list[Row], now: datetime) -> Row | str | None:
    p = origin["snapshot"]
    base = p["base"]
    if base not in rows:
        return "original filing missing or changed"
    later = [r for r in rows if r["end"] > base["end"]]
    if not later:
        return "overdue" if (now.date() - date.fromisoformat(base["end"])).days > 561 else None
    target = later[0]
    if not p["registeredAt"][:10] < target["end"] < target["filed"] <= str(now.date()):
        return "invalid target date"
    errors = {
        metric: _errors(point, target["current"][metric])
        for metric, point in p["pending"].items()
        if _linked(base, target, metric)
    }
    if not errors:
        return "unmatched filing basis"
    return {
        "observed": now.isoformat(),
        "origin": origin["digest"],
        "target": target,
        "symbol": p["symbol"],
        "cik": base["cik"],
        "errors": errors,
    }


def advance(state: Path, panel: Row, followup: list[str], now: datetime) -> Row:
    if now.tzinfo is None:
        raise ValueError("Expected timezone-aware registration")
    now = now.astimezone(timezone.utc)
    origins = forward._origins(state)
    gaps: Row = {}
    scores = []
    for key, origin in origins.items():
        p = origin["snapshot"]
        symbol = p["symbol"]
        if datetime.fromisoformat(p["registeredAt"]) > now or p["model"] != MODEL:
            raise ValueError("Invalid international origin")
        path = state / "scores" / f"{key}.json"
        if not path.exists():
            result = _score(origin, panel.get(symbol, {}).get("statements", []), now)
            if isinstance(result, str):
                gaps[key] = result
                continue
            if result is None:
                continue
            _save(path, result)
        score = _read(path)["snapshot"]
        if score["origin"] != origin["digest"] or datetime.fromisoformat(score["observed"]) > now:
            raise ValueError("Invalid international outcome")
        missing = sorted(set(p["pending"]) - set(score["errors"]))
        if missing:
            gaps[key] = missing
        scores.append(score)
    prior_scores = [s for s in scores if s["observed"][:10] < str(now.date())]
    votes = [{"symbol": s["cik"], **s["errors"]} for s in prior_scores]
    unknown: dict[str, set[str]] = defaultdict(set)
    for key, reason in gaps.items():
        missed = origins[key]["snapshot"]
        for name in (reason if isinstance(reason, list) else missed["pending"]):
            unknown[name].add(missed["base"]["cik"])
    excluded = {}
    historical: list[Row] = []
    for symbol, item in panel.items():
        if symbol in followup:
            continue
        base = item["statements"][-1]
        historical.extend(
            {"cik": base["cik"], "errors": {k: r["errors"]}}
            for k, records in item["historical"].items()
            for r in records
        )
        if not item["pending"]:
            excluded[symbol] = "insufficient comparable periods"
            continue
        if (
            base["filed"] > str(now.date())
            or (now.date() - date.fromisoformat(base["end"])).days >= 351
        ):
            excluded[symbol] = "closed registration window"
            continue
        key = forward._key(symbol, base["end"])
        if key not in origins:
            predictions = {}
            for metric, point in item["pending"].items():
                weight = forward._weight(votes, metric, "flat", unknown[metric])
                estimates = point["estimates"]
                blend = estimates["flat"] + weight * (estimates["adaptive"] - estimates["flat"])
                predictions[metric] = {
                    **point,
                    "adaptiveWeight": weight,
                    "estimates": {**estimates, "blend": blend},
                }
            origins[key] = _save(
                state / "origins" / f"{key}.json",
                {
                    "model": MODEL,
                    "registeredAt": now.isoformat(),
                    "symbol": symbol,
                    "base": base,
                    "pending": predictions,
                    "training": [_hash(s) for s in prior_scores],
                    "boundedIssuers": {k: sorted(unknown[k]) for k in predictions},
                    "historyDigest": _hash(item["statements"]),
                },
            )
    return {
        "registered": len(origins),
        "scored": len(scores),
        "gaps": gaps,
        "excluded": excluded,
        "historical": summary(historical),
        "prospective": summary(scores, prospective=True),
        "livePromotion": False,
    }
