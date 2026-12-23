"""Prospective calibration of manual investment theses, separate from live beliefs.

Freeze a claim once, before its deadline. Only train after its deadline and
after observation. Score frozen probabilities against dated public outcomes
reported in the source records. Equalize issuer influence and bound the effect
of unresolved claims over both binary answers.
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from scripts.analysis import calibration_report as calibration
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row, _number
from scripts.analysis.valuation_replay import _hash


def _load(directory: Path) -> Row:
    records = {}
    for ticker in json.loads((directory / "index.json").read_text())["tickers"]:
        symbol = ticker["symbol"]
        cfg = json.loads((directory / f"{symbol}.json").read_text())
        if cfg["symbol"] != symbol:
            raise ValueError("Mismatched ticker")
        for p in cfg.get("predictions", []):
            if calibration.is_checkpoint_prediction(p):
                continue
            if not isinstance(p.get("id"), str) or not p["id"].strip():
                raise ValueError("Missing claim ID")
            key = _hash({"symbol": symbol, "id": p["id"]})
            if key in records:
                raise ValueError("Duplicate claim ID for issuer")
            records[key] = {**p, "symbol": symbol}
    return records


def _eligible(p: Row, day: date) -> bool:
    probability = _number(p.get("probability"))
    target = calibration._iso_day(p.get("target_date"))
    registered = calibration._iso_day(p.get("registered_date"))
    return (
        p.get("resolved") is False
        and all(p.get(k) is None for k in ("outcome", "resolved_date", "outcome_available_date"))
        and (p.get("registered_date") is None or registered is not None and registered <= day)
        and isinstance(p.get("claim"), str)
        and bool(p["claim"].strip())
        and probability is not None
        and 0 <= probability <= 1
        and target is not None
        and target > day
    )


def _answer(origin: Row, current: Row | None, day: date) -> Row | str:
    p = origin["source"]
    if current is None:
        return "missing claim"
    if any(current.get(k) != p[k] for k in ("symbol", "id", "claim", "target_date")):
        return "changed claim or deadline"
    if current.get("resolved") is False:
        return "overdue" if p["target_date"] < day.isoformat() else "pending"
    # Reuse the public evidence chronology, substituting the immutable registration.
    candidate = {
        **current,
        "registered_date": origin["registeredAt"][:10],
        "probability": p["probability"],
    }
    if not isinstance(candidate.get("outcome"), bool) or not calibration.is_scorable_forecast(
        candidate, day
    ):
        return "unverified outcome or dates"
    return {k: candidate[k] for k in ("outcome", "outcome_available_date", "resolved_date")}


def _losses(plan: Row, outcome: bool) -> Row:
    return {name: (prob - int(outcome)) ** 2 for name, prob in plan["probabilities"].items()}


def _settle(
    state: Path, record: Row, current: Row | None, stamp: datetime
) -> tuple[str, Row | None]:
    origin = record["snapshot"]
    answer = _answer(origin, current, stamp.date())
    path = state / "scores" / f"{record['digest']}.json"
    if not path.exists():
        if isinstance(answer, str):
            return answer, None
        _save(
            path,
            {
                "origin": record["digest"],
                "observed": stamp.isoformat(),
                "answer": answer,
                "brier": _losses(origin, answer["outcome"]),
            },
        )
    saved = _read(path)["snapshot"]
    if saved["origin"] != record["digest"] or datetime.fromisoformat(saved["observed"]) > stamp:
        raise ValueError("Invalid thesis score link or observation time")
    if saved["answer"] != answer:
        return "changed evidence", None
    return "scored", saved


def _fit(mature: list[tuple[Row, Row | None]]) -> Row:
    """Minimize worst-case Brier change versus raw with four neutral issuer priors.

    For distance d = 0.5 - p, the loss change at shrinkage t is
    t² d² + 2 t d (p - y). For t >= 0 the largest possible linear term
    gives the exact worst case for each unknown binary outcome.
    """
    groups: dict[str, list[Row]] = defaultdict(list)
    for record, score in mature:
        plan = record["snapshot"]
        p = plan["probabilities"]["raw"]
        d = 0.5 - p
        answers = [score["answer"]["outcome"]] if score else [False, True]
        losses = [_losses(plan, y) for y in answers]
        groups[plan["source"]["symbol"]].append(
            {
                "quadratic": d * d,
                "linear": max(d * (p - int(y)) for y in answers),
                "worstVsRaw": max(x["adaptive"] - x["raw"] for x in losses),
                "worstVsCoin": max(x["adaptive"] - x["coin"] for x in losses),
            }
        )

    def total(key: str) -> float:
        return sum(statistics.mean(float(item[key]) for item in rows) for rows in groups.values())

    # Four prior issuers at a 25 percentage point distance, with zero slope.
    tilt = min(0.8, max(0.0, -total("linear") / (total("quadratic") + 4 * 0.25**2)))
    return {
        "shrinkage": tilt,
        "issuers": len(groups),
        "mature": len(mature),
        "unknown": sum(score is None for _, score in mature),
        "worstBrierDelta": {
            key: total(key) / len(groups) if groups else None
            for key in ("worstVsRaw", "worstVsCoin")
        },
        "training": [{"origin": r["digest"], "score": _hash(s) if s else None} for r, s in mature],
    }


def _review(state: Path, records: Row, now: datetime) -> tuple[Row, Row, set[str], Row]:
    mature = []
    issues = {}
    registered = set()
    scores = []
    today = now.date().isoformat()
    for path in sorted((state / "plans").glob("*.json")):
        record = _read(path)
        plan = record["snapshot"]
        p = plan["source"]
        if (
            path.stem != _hash({"symbol": p["symbol"], "id": p["id"]})
            or datetime.fromisoformat(plan["registeredAt"]) > now
        ):
            raise ValueError("Invalid claim key or future registration")
        registered.add(path.stem)
        status, score = _settle(state, record, records.get(path.stem), now)
        if status not in ("pending", "scored"):
            issues[path.stem] = {"symbol": p["symbol"], "id": p["id"], "status": status}
        if score:
            scores.append(score)
        if p["target_date"] < today:
            mature.append((record, score if score and score["observed"][:10] < today else None))
    summary = {
        "scored": len(scores),
        "meanClaimBrier": (
            {k: statistics.mean(s["brier"][k] for s in scores) for k in ("raw", "adaptive", "coin")}
            if scores
            else None
        ),
    }
    return _fit(mature), issues, registered, summary


def run(directory: Path, state: Path, clock: Callable[[], datetime]) -> Row:
    records = _load(directory)
    stamp = clock()
    if stamp.utcoffset() is None:
        raise ValueError("Expected timezone-aware clock")
    now = stamp.astimezone(timezone.utc)
    fit, issues, registered, summary = _review(state, records, now)
    excluded = []
    for key, source in records.items():
        if key in registered:
            continue
        if not _eligible(source, now.date()):
            excluded.append(key)
            continue
        p = source["probability"]
        plan = {
            "registeredAt": now.isoformat(),
            "source": source,
            "fit": fit,
            "probabilities": {"raw": p, "adaptive": p + fit["shrinkage"] * (0.5 - p), "coin": 0.5},
        }
        _save(state / "plans" / f"{key}.json", plan)
        registered.add(key)
    report = {
        "asOf": now.isoformat(),
        "researchOnly": True,
        "registered": len(registered),
        "excluded": excluded,
        "issues": issues,
        "fit": fit,
        **summary,
    }
    _save(state / "latest.json", report, replace=True)
    return report


def main() -> None:
    root = calibration.ROOT
    report = run(
        root / "data/analysis",
        root / ".agents/state/valuation_thesis",
        lambda: datetime.now(timezone.utc),
    )
    print(
        json.dumps(
            {k: report[k] for k in ("asOf", "registered", "scored", "meanClaimBrier", "issues")},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
