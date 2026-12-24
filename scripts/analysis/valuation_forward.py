"""Immutable annual forecasts and paired errors observed after registration."""

from __future__ import annotations

import hashlib
import math
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from scripts.analysis import valuation_attribution as attribution
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_replay import _hash

Row = dict[str, Any]
CONTROLS = {"eps": "flat", "cash": "median"}
# The driver imports this module before fetching filings. A shared checkout can
# advance during collection while the running process keeps the original code.
_MODEL = tuple(
    (path.name, hashlib.sha256(path.read_bytes()).hexdigest())
    for path in (Path(__file__), Path(__file__).with_name("valuation_drivers.py"))
)


def _key(symbol: str, end: str) -> str:
    return _hash({"symbol": symbol, "end": end})


def _origins(state: Path) -> dict[str, Row]:
    result = {}
    for path in sorted((state / "origins").glob("*.json")):
        record = _read(path)
        p = record["snapshot"]
        if path.stem != _key(p["symbol"], p["base"]["end"]):
            raise ValueError("Misplaced forecast")
        result[path.stem] = record
    return result


def outstanding(state: Path) -> set[str]:
    """Continue following prior forecasts even after a name leaves the universe."""
    return {
        r["snapshot"]["symbol"]
        for key, r in _origins(state).items()
        if not (state / "scores" / f"{key}.json").exists()
    }


def _weight(
    history: list[Row], metric: str, control: str, unknown: set[str] | None = None
) -> float:
    # Equal issuer influence, with four neutral issuers of prior mass.
    votes: dict[str, list[float]] = {}
    for score in history:
        if metric in score:
            a, b = abs(score[metric]["adaptive"]), abs(score[metric][control])
            votes.setdefault(score["symbol"], []).append(float(a < b) + 0.5 * (a == b))
    # Bound the entire vote of an issuer with an unverified outcome.
    missing = unknown or set()
    known = [statistics.mean(v) for symbol, v in votes.items() if symbol not in missing]
    total = 4 + len(known) + len(missing)
    lower = (2 + sum(known)) / total
    upper = (2 + sum(known) + len(missing)) / total
    return min(upper, max(0.5, lower))


def _loss_fit(origins: Row, history: list[Row], group: str, metric: str, today: date) -> Row:
    """Compare blends with equal weighting on the frozen base sales per share scale."""
    scores = {r["origin"]: r for r in history if r["observed"][:10] < today.isoformat()}
    groups: dict[str, list[tuple[float, float | None]]] = {}
    unresolved = []
    for record in origins.values():
        plan = record["snapshot"]
        if plan["group"] != group or metric not in plan["predictions"]:
            continue
        base = plan["base"]
        # Include even delayed or missing filings after the earliest possible fiscal close.
        if date.fromisoformat(base["end"]) + timedelta(days=351) >= today:
            continue
        values = plan["predictions"][metric]
        scale = base["revenue"] / base["shares"]
        control = values[CONTROLS[metric]]
        spread = (values["adaptive"] - control) / scale
        score = scores.get(record["digest"])
        target = None
        if score and metric in score:
            target = (score["actual"][metric] * score["splitFactor"] - control) / scale
        else:
            unresolved.append(record["digest"])
        groups.setdefault(plan["symbol"], []).append((spread, target))

    best, share = 0.0, 0.5
    if len(groups) > 1:
        for weight in (0.25, 0.75, 0.0, 1.0):
            gains = [
                statistics.mean(
                    (
                        abs(0.5 * spread - target) - abs(weight * spread - target)
                        if target is not None
                        else -abs((weight - 0.5) * spread)
                    )
                    for spread, target in pairs
                )
                for pairs in groups.values()
            ]
            # Require improvement even after dropping the most favorable issuer.
            floor = (math.fsum(gains) - max(gains)) / (len(gains) - 1)
            if floor > best + 1e-12:
                best, share = floor, weight
    return {
        "share": share,
        "worstGain": best,
        "issuerCount": len(groups),
        "unresolved": sorted(unresolved),
    }


def _issue(
    symbol: str, item: Row, now: datetime, history: list[Row], uncertain: list[Row]
) -> Row | None:
    point = item.get("pending")
    if not point or item["status"] != "available":
        return None
    base = item["statements"][-1]
    # Annual periods span at least 350 elapsed days, starting after the base end.
    lead = (date.fromisoformat(base["end"]) + timedelta(days=351) - now.date()).days
    if (
        lead <= 0
        or base["filed"] > now.date().isoformat()
        or point["source"] != base["accession"]
        or point["fiscalEnd"] != base["end"]
        or point["origin"] != base["filed"]
    ):
        return None
    group = "early" if lead >= 180 else "late"
    past = [
        s for s in history if s["group"] == group and s["observed"][:10] < now.date().isoformat()
    ]
    unknown = {
        metric: sorted(
            {p["symbol"] for p in uncertain if p["group"] == group and metric in p["predictions"]}
        )
        for metric in CONTROLS
    }
    weights = {
        metric: _weight(past, metric, control, set(unknown[metric]))
        for metric, control in CONTROLS.items()
    }
    arms = ("adaptive", "median", "trend")
    predictions = {"eps": {arm: point[arm]["epsProxy"] for arm in arms}}
    predictions["eps"].update(flat=point["flatEps"], guarded=point["guardedEps"])
    if all(point[arm]["ownerCashPerShare"] is not None for arm in arms):
        predictions["cash"] = {arm: point[arm]["ownerCashPerShare"] for arm in arms}
    for metric, values in predictions.items():
        if metric in point.get("correction", {}):
            values["corrected"] = point["correction"][metric]["estimate"]
        anchor = values[CONTROLS[metric]]
        values["blend"] = anchor + weights[metric] * (values["adaptive"] - anchor)
    return {
        "registeredAt": now.isoformat(),
        "symbol": symbol,
        "base": base,
        "group": group,
        "minimumLeadDays": lead,
        "training": [_hash(row) for row in past],
        "weights": weights,
        "boundedIssuers": unknown,
        "predictions": predictions,
        "point": point,
        "model": dict(_MODEL),
    }


def _settle(origin: Row, item: Row, now: datetime) -> Row | str | None:
    p = origin["snapshot"]
    base = p["base"]
    registered = date.fromisoformat(p["registeredAt"][:10])
    today = now.date()
    rows = item.get("statements", [])
    prior = next((r for r in rows if r["end"] == base["end"]), None)
    if prior is None:
        return "missing original filing"
    factor = math.prod(m for day, m in sec._split_events(p["symbol"]) if registered < day <= today)
    if (
        prior["accession"] != base["accession"]
        or not math.isclose(prior["shares"], base["shares"] * factor)
        or not math.isclose(prior["eps"], base["eps"] / factor)
    ):
        return "original share basis changed"
    target = next((r for r in rows if r["end"] > base["end"]), None)
    if target is None:
        return "overdue" if (today - date.fromisoformat(base["end"])).days > 561 else None
    start = date.fromisoformat(target["start"])
    end = date.fromisoformat(target["end"])
    filed = date.fromisoformat(target["filed"])
    if (
        start != date.fromisoformat(base["end"]) + timedelta(days=1)
        or not 350 <= (end - start).days <= 380
        or not registered < end < filed <= today
        or target.get("comparativeMismatch")
        or not 2 / 3 <= target["shares"] / prior["shares"] <= 1.5
    ):
        return "fiscal period or share basis mismatch"
    actual = {"eps": target["eps"]}
    if target["cashMargin"] is not None and target["sbcMargin"] is not None:
        actual["cash"] = (
            target["revenue"] * (target["cashMargin"] - target["sbcMargin"]) / target["shares"]
        )
    errors = {
        metric: {arm: v / factor - actual[metric] for arm, v in predictions.items()}
        for metric, predictions in p["predictions"].items()
        if metric in actual
    }
    details = {}
    point = p["point"]
    if (
        "drivers" in point["adaptive"]
        and "margin" in target
        and attribution.includes_tax(base) == attribution.includes_tax(target)
    ):
        details = attribution.explain(point["adaptive"], target, factor)
    return {
        "attribution": details,
        "origin": origin["digest"],
        "observed": now.isoformat(),
        "symbol": p["symbol"],
        "group": p["group"],
        "target": target,
        "splitFactor": factor,
        "actual": actual,
        **errors,
    }


def _counts(history: list[Row], *, neutral: bool = False, corrected: bool = False) -> Row:
    comparisons = {}
    for group in ("early", "late"):
        for metric, control in CONTROLS.items():
            paired = [row[metric] for row in history if row["group"] == group and metric in row]
            gaps = []
            for errors in paired:
                if corrected and (
                    "corrected" not in errors or errors["corrected"] == errors["adaptive"]
                ):
                    continue
                reference = (
                    (errors["adaptive"] + errors[control]) / 2 if neutral else errors[control]
                )
                if corrected:
                    reference = errors["adaptive"]
                actual = abs(errors["corrected" if corrected else "blend"])
                gaps.append(
                    0.0
                    if math.isclose(actual, abs(reference), abs_tol=1e-12)
                    else actual - abs(reference)
                )
            comparisons[f"{group}.{metric}"] = {
                "lower": sum(x < 0 for x in gaps),
                "higher": sum(x > 0 for x in gaps),
                "tied": sum(x == 0 for x in gaps),
            }
    return comparisons


def _issuer_mean(values: dict[str, list[float]]) -> float | None:
    return statistics.mean(statistics.mean(v) for v in values.values()) if values else None


def _loss_summary(records: list[Row], scores: Row, gaps: Row, metric: str, comparison: str) -> Row:
    """Candidate minus baseline absolute error, in units of frozen base sales per share.

    Average periods within issuer first. For an unknown outcome the triangle
    inequality bounds the error change by the distance between the predictions.
    """
    observed: dict[str, list[float]] = {}
    lower: dict[str, list[float]] = {}
    upper: dict[str, list[float]] = {}
    changed = unverified = 0
    for record in records:
        plan = record["snapshot"]
        forecasts = plan["predictions"][metric]
        if comparison == "correctedVsAdaptive":
            if "corrected" not in forecasts:
                continue
            candidate, baseline = forecasts["corrected"], forecasts["adaptive"]
        else:
            arm = "lossBlend" if comparison.startswith("lossVs") else "blend"
            if arm == "lossBlend" and arm not in forecasts:
                continue
            candidate = forecasts[arm]
            baseline = forecasts[CONTROLS[metric]]
            if comparison == "lossVsBlend":
                baseline = forecasts["blend"]
            elif comparison.endswith("VsEqual"):
                # Match the operations in _issue even when rounding differs by one bit.
                baseline += 0.5 * (forecasts["adaptive"] - baseline)
        symbol, base = plan["symbol"], plan["base"]
        scale = base["revenue"] / base["shares"]
        distance = abs(candidate - baseline) / scale
        changed += int(distance > 0)
        score = scores.get(record["digest"])
        if score is not None and metric in score:
            actual = score["actual"][metric] * score["splitFactor"]
            delta = (abs(candidate - actual) - abs(baseline - actual)) / scale
            observed.setdefault(symbol, []).append(delta)
            lo = hi = delta
        else:
            unverified += int(score is not None or f'{symbol}:{base["end"]}' in gaps)
            lo, hi = -distance, distance
        lower.setdefault(symbol, []).append(lo)
        upper.setdefault(symbol, []).append(hi)
    return {
        "registered": sum(map(len, lower.values())),
        "changed": changed,
        "issuers": len(lower),
        "observed": sum(map(len, observed.values())),
        "observedIssuers": len(observed),
        "unverified": unverified,
        "observedMean": _issuer_mean(observed),
        "allBounds": [_issuer_mean(lower), _issuer_mean(upper)] if lower else None,
    }


def _evidence(origins: Row, history: list[Row], gaps: Row) -> Row:
    scores = {score["origin"]: score for score in history}
    result = {}
    for group in ("early", "late"):
        for metric in CONTROLS:
            records = [
                r
                for r in origins.values()
                if r["snapshot"]["group"] == group and metric in r["snapshot"]["predictions"]
            ]
            result[f"{group}.{metric}"] = {
                name: _loss_summary(records, scores, gaps, metric, name)
                for name in (
                    "blendVsControl",
                    "blendVsEqual",
                    "correctedVsAdaptive",
                    "lossVsControl",
                    "lossVsEqual",
                    "lossVsBlend",
                )
            }
    return result


def advance(state: Path, report: Row, now: datetime) -> Row:
    """Freeze new estimates and retain the first eligible observation per origin."""
    if now.tzinfo is None or report["asOf"] != now.astimezone(timezone.utc).date().isoformat():
        raise ValueError("Expected current UTC filing report")
    now = now.astimezone(timezone.utc)
    issuers = report["issuers"]
    history = []
    uncertain = []
    gaps = {}
    origins = _origins(state)
    for key, origin in origins.items():
        p = origin["snapshot"]
        registered = datetime.fromisoformat(p["registeredAt"])
        if registered.utcoffset() is None or registered > now:
            raise ValueError("Invalid annual registration time")
        path = state / "scores" / f"{key}.json"
        if not path.exists():
            result = _settle(origin, issuers.get(p["symbol"], {}), now)
            if isinstance(result, str):
                gaps[f'{p["symbol"]}:{p["base"]["end"]}'] = result
                uncertain.append(p)
                continue
            if result is None:
                continue
            _save(path, result)
        score = _read(path)["snapshot"]
        if score["origin"] != origin["digest"]:
            raise ValueError("Score linked to wrong forecast")
        observed = datetime.fromisoformat(score["observed"])
        if observed.utcoffset() is None or not registered <= observed <= now:
            raise ValueError("Invalid annual observation time")
        if "cash" in p["predictions"] and "cash" not in score:
            uncertain.append({**p, "predictions": {"cash": p["predictions"]["cash"]}})
        history.append(score)
    fits: dict[tuple[str, str], Row] = {}
    excluded = []
    for symbol, item in issuers.items():
        point = item.get("pending")
        if not point or symbol in report.get("followupOnly", []):
            continue
        key = _key(symbol, point["fiscalEnd"])
        if key not in origins:
            new = _issue(symbol, item, now, history, uncertain)
            if new:
                new["lossFit"] = {}
                for metric, values in new["predictions"].items():
                    cohort = (new["group"], metric)
                    if cohort not in fits:
                        fits[cohort] = _loss_fit(origins, history, new["group"], metric, now.date())
                    fit = fits[cohort]
                    new["lossFit"][metric] = fit
                    anchor = values[CONTROLS[metric]]
                    values["lossBlend"] = anchor + fit["share"] * (values["adaptive"] - anchor)
                origins[key] = _save(state / "origins" / f"{key}.json", new)
            else:
                excluded.append(symbol)
    return {
        "unregistered": sorted(excluded),
        "scored": len(history),
        "issuerEvidence": _evidence(origins, history, gaps),
        "correctedVsAdaptive": _counts(history, corrected=True),
        "blendVsControl": _counts(history),
        "blendVsEqual": _counts(history, neutral=True),
        "pending": len(origins) - len(history),
        "gaps": gaps,
        "livePromotion": False,
        "boundedOutcomes": len(uncertain),
    }
