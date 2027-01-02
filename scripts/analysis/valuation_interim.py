"""Private margin revisions between an annual forecast and its first filing outcome.

Keep the original margin experiment intact. Separately compare updating sales
with year-to-date growth and carrying forward last year's remaining earnings.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path

from scripts.analysis import valuation_drivers as drivers
from scripts.analysis import valuation_forward as forward
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_replay import _hash

METRICS = ("eps", "cash")
EXPERTS = ("annual", "ytd", "seasonal")
ARMS = (*EXPERTS, "equal", "blend")
REVISIONS = ("ytd", "pace", "carry")
PAIRED = (*ARMS, "pace", "carry", "revisionEqual", "magnitude")
DAY = timedelta(days=1)
Unknown = dict[int, dict[str, set[str]]]


def _quarter(days: int) -> int | None:
    for q in range(1, 4):
        if abs(days - 91 * q) <= 10:
            return q
    return None


def _disclosure(base: Row, facts: Row, today: date) -> Row | None:
    """Match both YTD periods within a single 10-Q on the original USD concepts."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    start = date.fromisoformat(base["end"]) + DAY
    prior = date.fromisoformat(base["start"])
    groups: dict[tuple[int, str, str], Row] = {}
    for key in ("revenue", "income", "cash", "capex", "sbc"):
        concept = base["concepts"].get(key)
        if not concept:
            continue
        for fact in sec._concept_unit_entries(gaap, concept, ("USD",)):
            if fact.get("form") != "10-Q" or not fact.get("accn"):
                continue
            a, b, stamp = (sec._parse_iso_day(fact.get(k)) for k in ("start", "end", "filed"))
            if not a or not b or not stamp or a not in (start, prior) or stamp > today:
                continue
            q = _quarter((b - a).days + 1)
            if not q or fact.get("fp") != f"Q{q}":
                continue
            if a == start and not 0 < (stamp - b).days <= 90:
                continue
            identity = (q, stamp.isoformat(), fact["accn"])
            side = groups.setdefault(identity, {}).setdefault(
                "current" if a == start else "prior", {}
            )
            side.setdefault("ends", set()).add(b)
            side.setdefault(key, set()).add(sec._to_finite(fact.get("val")))
    candidates = [k for k, v in groups.items() if "current" in v]
    if not candidates:
        return None
    q, filed, accession = min(candidates, key=lambda k: (-k[0], k[1], k[2]))
    if sum(k[:2] == (q, filed) for k in candidates) > 1:
        return None
    pair = groups[(q, filed, accession)]
    if "prior" not in pair or (today - date.fromisoformat(filed)).days > 120:
        return None
    ends = []
    for side in pair.values():
        if len(side["ends"]) != 1:
            return None
        ends.append(next(iter(side.pop("ends"))))
        for k, values in side.items():
            side[k] = next(iter(values)) if len(values) == 1 else None
        if side.get("income") is None or (side.get("revenue") or 0) <= 0:
            return None
    if (
        abs(abs((ends[0] - ends[1]).days) - (start - prior).days) > 7
        or pair["prior"]["revenue"] >= base["revenue"]
    ):
        return None
    return {
        "quarter": q,
        "filed": filed,
        "accession": accession,
        "ends": sorted(map(str, ends)),
        **pair,
    }


def _cash(side: Row) -> float | None:
    if any(side.get(k) is None for k in ("cash", "capex", "sbc")) or side["capex"] < 0:
        return None
    return float(side["cash"] - side["capex"] - side["sbc"])


def _margins(base: Row, pair: Row) -> Row:
    current, prior = pair["current"], pair["prior"]
    sales = current["revenue"] + base["revenue"] - prior["revenue"]
    result = {
        "eps": {
            "ytd": current["income"] / current["revenue"],
            "seasonal": (current["income"] + base["margin"] * base["revenue"] - prior["income"])
            / sales,
        }
    }
    a, b = _cash(current), _cash(prior)
    if (
        a is not None
        and b is not None
        and base["cashMargin"] is not None
        and base["sbcMargin"] is not None
    ):
        total = (base["cashMargin"] - base["sbcMargin"]) * base["revenue"]
        result["cash"] = {"ytd": a / current["revenue"], "seasonal": (a + total - b) / sales}
    return result


def _weights(past: list[Row], metric: str, unknown: set[str]) -> Row:
    """Split equal budgets for the three head-to-head comparisons."""
    weights = dict.fromkeys(EXPERTS, 0.0)
    for a, b in combinations(weights, 2):
        votes = [
            {
                "symbol": s["symbol"],
                metric: {"adaptive": s["errors"][metric][a], b: s["errors"][metric][b]},
            }
            for s in past
            if metric in s["errors"]
        ]
        share = forward._weight(votes, metric, b, unknown)
        weights[a] += share / 3
        weights[b] += (1 - share) / 3
    return weights


def _magnitude(past: list[Row], metric: str, missing: list[Row]) -> Row:
    """Choose a convex blend by issuer-balanced absolute loss relative to YTD.

    For an unavailable outcome, the worst possible relative loss is the
    distance between the two predictions. It is attained when YTD is exact.
    Remove the most favorable issuer before granting any departure from YTD.
    """
    groups: dict[str, list[Row]] = defaultdict(list)
    for score in past:
        if "pace" in score["errors"].get(metric, {}):
            groups[score["symbol"]].append(score["errors"][metric])
    for gap in missing:
        groups[gap["symbol"]].append(gap["distance"])
    best = 0.0
    weights = {"pace": 0.0, "carry": 0.0, "ytd": 1.0}
    if len(groups) > 1:
        for total in range(1, 5):
            for pace in range(total + 1):
                pace_weight = pace / 4
                carry_weight = (total - pace) / 4
                gains = []
                for rows in groups.values():
                    gains.append(
                        statistics.mean(
                            abs(r["ytd"])
                            - abs(
                                pace_weight * r["pace"]
                                + carry_weight * r["carry"]
                                + (1 - total / 4) * r["ytd"]
                            )
                            for r in rows
                        )
                    )
                floor = (math.fsum(gains) - max(gains)) / (len(groups) - 1)
                if floor > best + 1e-12:
                    best = floor
                    weights = {"pace": pace_weight, "carry": carry_weight, "ytd": 1 - total / 4}
    return {
        "weights": weights,
        "issuers": len(groups),
        "worstOmissionGain": best,
        "missingPlans": [g["plan"] for g in missing],
    }


def _plan(
    origin: Row, pair: Row, history: list[Row], unknown: Unknown, now: datetime, bounds: list[Row]
) -> Row:
    p = origin["snapshot"]
    q = pair["quarter"]
    point = p["point"]["adaptive"]
    scale = point["revenue"] / point["shares"]
    past = [s for s in history if s["quarter"] == q and s["observed"][:10] < str(now.date())]
    weights = {}
    forecasts = {}
    magnitude: Row = {}
    current, prior = pair["current"], pair["prior"]
    growth = current["revenue"] / prior["revenue"]
    pace_sales = growth * p["base"]["revenue"]
    carry_sales = current["revenue"] + p["base"]["revenue"] - prior["revenue"]
    for metric, updates in _margins(p["base"], pair).items():
        if metric not in p["predictions"]:
            continue
        annual = p["predictions"][metric]["adaptive"]
        estimates = {arm: value * scale for arm, value in updates.items()}
        estimates["annual"] = annual
        weights[metric] = _weights(past, metric, unknown[q][metric])
        estimates["equal"] = statistics.mean(estimates.values())
        estimates["blend"] = sum(w * estimates[k] for k, w in weights[metric].items())
        # Apply the YTD margin to sales at the observed growth rate. The
        # seasonal margin times carry_sales yields YTD plus last year's remainder.
        estimates["pace"] = updates["ytd"] * pace_sales / point["shares"]
        estimates["carry"] = updates["seasonal"] * carry_sales / point["shares"]
        estimates["revisionEqual"] = statistics.mean(estimates[k] for k in REVISIONS)
        gaps = [b for b in bounds if b["quarter"] == q and b["metric"] == metric]
        magnitude[metric] = _magnitude(past, metric, gaps)
        estimates["magnitude"] = math.fsum(
            w * estimates[k] for k, w in magnitude[metric]["weights"].items()
        )
        forecasts[metric] = estimates
    return {
        "registeredAt": now.isoformat(),
        "symbol": p["symbol"],
        "origin": origin["digest"],
        "quarter": q,
        "disclosure": pair,
        "scale": scale,
        "forecasts": forecasts,
        "weights": weights,
        "magnitude": magnitude,
        "sales": {"annual": point["revenue"], "pace": pace_sales, "carry": carry_sales},
        "concepts": p["base"]["concepts"],
        "training": [_hash(s) for s in past],
        "boundedIssuers": {k: sorted(v) for k, v in unknown[q].items()},
    }


def _score(record: Row, outcome: Row, now: datetime) -> Row:
    p = record["snapshot"]
    row = outcome["snapshot"]
    when = datetime.fromisoformat(p["registeredAt"])
    if (
        row["origin"] != p["origin"]
        or row["symbol"] != p["symbol"]
        or not str(when.date()) < row["target"]["end"] < row["target"]["filed"] <= str(now.date())
        or row["target"]["filed"] > row["observed"][:10]
        or not math.isfinite(row["splitFactor"])
        or row["splitFactor"] <= 0
        or datetime.fromisoformat(row["observed"]) > now
    ):
        raise ValueError("Mismatched annual outcome")
    errors = {}
    margins = {}
    target = row["target"]
    for metric, values in p["forecasts"].items():
        if metric in row["actual"]:
            actual = row["actual"][metric] * row["splitFactor"]
            errors[metric] = {arm: (pred - actual) / p["scale"] for arm, pred in values.items()}
            keys = ("revenue", "income") if metric == "eps" else ("revenue", "cash", "capex", "sbc")
            if all(p["concepts"][k] == target["concepts"].get(k) for k in keys):
                realized = (
                    target["margin"]
                    if metric == "eps"
                    else target["cashMargin"] - target["sbcMargin"]
                )
                margins[metric] = {
                    arm: pred / p["scale"] - realized for arm, pred in values.items() if arm in ARMS
                }
    return {
        "marginErrors": margins,
        "observed": now.isoformat(),
        "symbol": p["symbol"],
        "quarter": p["quarter"],
        "plan": record["digest"],
        "outcome": outcome["digest"],
        "errors": errors,
    }


def _history(
    state: Path, annual: Path, origins: Row, now: datetime
) -> tuple[list[Row], Row, Unknown, list[Row]]:
    scores = []
    gaps = {}
    bounds = []
    unknown: Unknown = {q: {m: set() for m in METRICS} for q in range(1, 4)}
    for path in sorted((state / "plans").glob("*.json")):
        record = _read(path)
        p = record["snapshot"]
        q = p["quarter"]
        key = path.stem.rsplit("-", 1)[0]
        origin = origins.get(key)
        if not origin or origin["digest"] != p["origin"] or path.stem != f"{key}-{q}":
            raise ValueError("Broken interim plan")
        source = annual / "scores" / f"{key}.json"
        dest = state / "scores" / path.name
        if source.exists():
            outcome = _read(source)
            if not dest.exists():
                _save(dest, _score(record, outcome, now))
            score = _read(dest)["snapshot"]
            if score["plan"] != record["digest"] or score["outcome"] != outcome["digest"]:
                raise ValueError("Broken interim score")
            if datetime.fromisoformat(score["observed"]) > now:
                raise ValueError("Future interim score")
            scores.append(score)
            missing = set(p["forecasts"]) - set(score["errors"])
        elif dest.exists():
            raise ValueError("Annual score disappeared")
        elif (now.date() - date.fromisoformat(origin["snapshot"]["base"]["end"])).days > 561:
            missing = set(p["forecasts"])
        else:
            continue
        if missing:
            gaps[path.stem] = sorted(missing)
            for metric in missing:
                unknown[q][metric].add(p["symbol"])
                estimates = p["forecasts"][metric]
                if "pace" not in estimates:
                    continue
                bounds.append(
                    {
                        "symbol": p["symbol"],
                        "plan": record["digest"],
                        "metric": metric,
                        "quarter": q,
                        "distance": {
                            k: (estimates[k] - estimates["ytd"]) / p["scale"] for k in REVISIONS
                        },
                    }
                )
    return scores, gaps, unknown, bounds


def _summary(scores: list[Row], field: str = "errors", *, paired: bool = False) -> Row:
    groups: dict[str, dict[str, list[Row]]] = defaultdict(lambda: defaultdict(list))
    for score in scores:
        for metric, errors in score[field].items():
            if paired and "magnitude" not in errors:
                continue
            groups[f'Q{score["quarter"]}.{metric}'][score["symbol"]].append(errors)
    return {
        key: {
            "issuers": len(group),
            "count": sum(map(len, group.values())),
            "meanAbsoluteError": {
                arm: statistics.mean(
                    statistics.mean(abs(r[arm]) for r in rows) for rows in group.values()
                )
                for arm in (PAIRED if paired else ARMS)
            },
        }
        for key, group in groups.items()
    }


def _same_basis(base: Row, current: Row) -> bool:
    fields = ("start", "end", "filed", "accession", "revenue", "margin", "cashMargin", "sbcMargin")
    if any(base[k] != current[k] for k in fields):
        return False
    # Older origins predate the operating margin series, which the 10-Q update never uses.
    frozen = base["concepts"]
    observed = current["concepts"]
    return observed == frozen or (
        "operatingIncome" not in frozen
        and observed == {**frozen, "operatingIncome": "OperatingIncomeLoss"}
    )


def _utc() -> datetime:
    return datetime.now(timezone.utc)


async def run(root: Path) -> Row:
    if not os.environ.get(sec.SEC_USER_AGENT_ENV, "").strip():
        raise ValueError("SEC_USER_AGENT required")
    state = root / "valuation_interim"
    annual = root / "valuation_forward"
    origins = forward._origins(annual)
    excluded = {}
    errors = {}
    today = _utc().date()
    pending = {}
    for key, origin in origins.items():
        p = origin["snapshot"]
        age = (today - date.fromisoformat(p["base"]["end"])).days
        if (annual / "scores" / f"{key}.json").exists() or (
            state / "plans" / f"{key}-3.json"
        ).exists():
            continue
        if not 81 <= age < 351:
            excluded[key] = "outside interim window"
            continue
        try:
            facts = await sec._fetch_companyfacts(p["symbol"], sec._resolve_workspace())
        except Exception as exc:
            errors[p["symbol"]] = type(exc).__name__
            continue
        rows = drivers.statements(facts, today, sec._split_events(p["symbol"]))
        if not rows or not _same_basis(p["base"], rows[-1]):
            excluded[key] = "changed annual basis"
            continue
        pair = _disclosure(p["base"], facts, today)
        if pair:
            pending[key] = pair
        else:
            excluded[key] = "no comparable current disclosure"
    now = _utc()
    if now.date() != today:
        raise ValueError("UTC day changed during collection")
    scores, gaps, unknown, bounds = _history(state, annual, origins, now)
    for key, pair in pending.items():
        path = state / "plans" / f'{key}-{pair["quarter"]}.json'
        if datetime.fromisoformat(origins[key]["snapshot"]["registeredAt"]) > now:
            raise ValueError("Future annual forecast")
        if not any(
            (state / "plans" / f"{key}-{q}.json").exists() for q in range(pair["quarter"], 4)
        ):
            _save(path, _plan(origins[key], pair, scores, unknown, now, bounds))
    report = {
        "asOf": now.isoformat(),
        "researchOnly": True,
        "fetchErrors": errors,
        "gaps": gaps,
        "excluded": excluded,
        "registered": len(list((state / "plans").glob("*.json"))),
        "scored": len(scores),
        "perShareScaledByForecastSales": _summary(scores),
        "margin": _summary(scores, "marginErrors"),
        "salesRevisionsScaledByOriginalForecastSales": _summary(scores, paired=True),
    }
    _save(state / "latest.json", report, replace=True)
    return report


if __name__ == "__main__":
    print(
        json.dumps(
            asyncio.run(run(Path(__file__).resolve().parents[2] / ".agents/state")), indent=2
        )
    )
