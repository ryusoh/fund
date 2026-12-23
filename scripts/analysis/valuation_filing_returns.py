"""Track whether annual earnings estimates improve subsequent investment returns.

Run after the daily portfolio and driver jobs. Only a plan registered in the
same UTC day can join this comparison. Reuse its exact 12-month USD endpoints.
This research never modifies the parent plan, live assumptions or allocations.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import VERSION, Row, _number, disjoint
from scripts.analysis.valuation_outcomes import anniversary
from scripts.analysis.valuation_replay import _hash, _rank

Clock = Callable[[], datetime]


def _report(root: Path, now: datetime, parent: Row) -> Row | None:
    for path in sorted(
        (root / "valuation_drivers").glob(now.strftime("%Y%m%dT*.json")), reverse=True
    ):
        stamp = datetime.strptime(path.stem, "%Y%m%dT%H%M%S%f").replace(tzinfo=timezone.utc)
        if not datetime.fromisoformat(parent["snapshot"]["registeredAt"]) <= stamp <= now:
            continue
        report: Row = json.loads(path.read_text())
        if report["planDigest"] == parent["digest"] and report["asOf"] == now.date().isoformat():
            return report
    return None


def _inputs(candidate: Row, item: Row, now: datetime) -> Row | None:
    point = item.get("pending")
    price = _number(candidate["metrics"].get("price"))
    if item.get("status") != "available" or not point or not price or price < 0:
        return None
    try:
        mark = datetime.fromisoformat(candidate.get("marketFetchedAt") or "")
        filed = datetime.fromisoformat(point["origin"]).date()
        end = datetime.fromisoformat(point["fiscalEnd"]).date()
    except (ValueError, TypeError):
        return None
    if (
        mark.tzinfo is None
        or not now - timedelta(days=7) <= mark <= now
        or not end < filed <= mark.date()
        or end + timedelta(days=351) <= now.date()
    ):
        return None
    if any(mark.date() < day <= now.date() for day, _ in sec._split_events(candidate["symbol"])):
        return None
    cash = point["adaptive"]["ownerCashPerShare"]
    return {
        "source": point["source"],
        "filed": point["origin"],
        "end": point["fiscalEnd"],
        "price": price,
        "mark": mark.isoformat(),
        "values": {
            "flat": point["flatEps"] / price,
            "guarded": point["guardedEps"] / price,
            "driver": point["adaptive"]["epsProxy"] / price,
            "cash": cash / price if cash is not None else None,
        },
    }


async def _verified(symbol: str, row: Row, now: datetime) -> bool:
    facts = await sec._fetch_companyfacts(symbol, sec._resolve_workspace(None))
    entries = sec._concept_unit_entries(
        facts["facts"]["us-gaap"], "EarningsPerShareDiluted", ("USD/shares",)
    )
    matched = [
        e
        for e in entries
        if e.get("accn") == row["source"]
        and e.get("end") == row["end"]
        and e.get("filed") == row["filed"]
        and sec._parse_iso_day(e.get("start"))
        and 350
        <= (datetime.fromisoformat(row["end"]) - datetime.fromisoformat(e["start"])).days
        <= 380
    ]
    factor = math.prod(
        m
        for d, m in sec._split_events(symbol)
        if row["filed"] < d.isoformat() <= now.date().isoformat()
    )
    return bool(matched) and all(
        e.get("form") == "10-K"
        and math.isclose(e["val"] / factor, row["values"]["flat"] * row["price"], abs_tol=1e-9)
        for e in matched
    )


def _allocate(rows: Row, periods: list[Row]) -> float:
    # Use a bounded tilt only when the guarded arm beat both fixed controls.
    differences = [p["net"]["guarded"] - max(p["net"]["flat"], p["net"]["equal"]) for p in periods]
    edge = sum((d > 0) - (d < 0) for d in differences)
    tilt = 0.5 * max(0, edge) / (len(periods) + 4) if sum(differences) > 0 else 0.0
    for row in rows.values():
        row["weights"] = {"equal": 1 / len(rows)}
    for key in ("flat", "guarded", "driver", "cash", "consensus"):
        observed = {s: r["values"][key] for s, r in rows.items() if r["values"][key] is not None}
        ranks = dict(zip(observed, _rank(list(observed.values())), strict=True))
        for symbol, row in rows.items():
            row["weights"][key] = 2 * ranks.get(symbol, 0.5) / len(rows)
    for row in rows.values():
        weights = row["weights"]
        weights["learned"] = weights["equal"] + tilt * (weights["guarded"] - weights["equal"])
    return tilt


async def _register(root: Path, path: Path, clock: Clock, periods: list[Row]) -> str:
    now = clock().astimezone(timezone.utc)
    day = now.date().isoformat()
    plans = root / "valuation_learning"
    src = plans / "plans" / path.name
    if path.stem != day[:7]:
        return "registration closed"
    if not src.exists():
        return "awaiting monthly plan"
    parent = _read(src)
    plan = parent["snapshot"]
    if plan["registeredAt"][:10] != day or plan["version"] != VERSION:
        return "registration closed"
    report = _report(root, now, parent)
    if report is None:
        return "awaiting same-day driver report"
    daily = _read(plans / "daily" / f"{day}.json")
    if (
        daily["digest"] != plan["dailyDigest"]
        or daily["snapshot"]["registeredAt"] != plan["registeredAt"]
    ):
        raise ValueError("Wrong daily input")
    if not os.environ.get(sec.SEC_USER_AGENT_ENV, "").strip():
        raise ValueError("SEC_USER_AGENT required")
    rows = {}
    excluded = {}
    for candidate in daily["snapshot"]["screen"]["candidates"]:
        sym = candidate["symbol"]
        if sym not in plan["rows"]:
            continue
        item = report["issuers"].get(sym, {})
        row = _inputs(candidate, item, now)
        if row is None:
            excluded[sym] = (
                item.get("status", "missing") if not item.get("pending") else "price or timing"
            )
            continue
        try:
            verified = await _verified(sym, row, now)
        except Exception:
            return f"verification failed for {sym}"
        if not verified:
            excluded[sym] = "unverified filing or share basis"
            continue
        row["values"]["consensus"] = plan["rows"][sym]["values"]["earnings"]
        rows[sym] = row
    if (set(rows) | set(excluded)) != set(plan["rows"]):
        raise ValueError("Parent universe mismatch")
    if len(rows) < 3:
        return "insufficient verified forecasts"
    tilt = _allocate(rows, periods)
    registered = clock().astimezone(timezone.utc)
    if registered.date() != now.date() or registered < now:
        return "registration closed"
    _save(
        path,
        {
            "registeredAt": registered.isoformat(),
            "parent": parent["digest"],
            "driverDigest": _hash(report),
            "rows": rows,
            "excluded": excluded,
            "tilt": tilt,
            "roundTripBps": plan["roundTripBps"],
            "training": [p["scoreDigest"] for p in periods],
        },
    )
    return "registered"


def _score(record: Row, original: Row, observation: Row) -> Row:
    frozen = record["snapshot"]
    point = observation["snapshot"]
    if (
        frozen["parent"] != original["digest"]
        or point["planDigest"] != original["digest"]
        or point["status"] != "scored"
        or point["months"] != 12
        or point["version"] != VERSION
        or not frozen["registeredAt"][:10] < point["start"] < point["end"] < point["observed"]
        or not set(frozen["rows"]).issubset(original["snapshot"]["rows"])
        or set(point["levels"]) != set(original["snapshot"]["rows"]) | {"VT"}
    ):
        raise ValueError("Invalid paired outcome")
    start = date.fromisoformat(point["start"])
    end = date.fromisoformat(point["end"])
    if (start - date.fromisoformat(frozen["registeredAt"][:10])).days > 8 or not 0 <= (
        end - anniversary(start, 12)
    ).days <= 7:
        raise ValueError("Unexpected annual horizon")
    realized = {}
    for s, (a, b) in point["levels"].items():
        if _number(a) is None or _number(b) is None or a <= 0 or b < 0 or (s == "VT" and b == 0):
            raise ValueError("Invalid settlement level")
        realized[s] = b / a - 1
    rows = frozen["rows"]
    cost = frozen["roundTripBps"] / 10000
    net = {
        key: math.fsum(row["weights"][key] * realized[s] for s, row in rows.items()) - cost
        for key in next(iter(rows.values()))["weights"]
    }
    return {
        **{k: point[k] for k in ("version", "months", "start", "end", "observed")},
        "origin": record["digest"],
        "scoreDigest": observation["digest"],
        "net": net,
        "benchmark": realized["VT"],
        "stressedExcess": net["learned"] - cost - realized["VT"],
    }


async def run(root: Path, clock: Clock) -> Row:
    now = clock().astimezone(timezone.utc)
    state = root / "valuation_filing_returns"
    parent = root / "valuation_learning"
    scores = {}
    gaps = []
    for path in sorted((state / "plans").glob("*.json")):
        record = _read(path)
        source = _read(parent / "plans" / path.name)
        if source["digest"] != record["snapshot"]["parent"]:
            raise ValueError("Parent changed after registration")
        obs = parent / "outcomes" / f"{path.stem}-12m.json"
        if obs.is_file():
            score = _score(record, source, _read(obs))
            if score["observed"] > now.date().isoformat():
                raise ValueError("Future outcome")
            saved_score = _save(state / "scores" / path.name, score)
            if saved_score["digest"] != _hash(score):
                raise ValueError("Previously scored outcome changed")
            scores[path.stem] = score
        else:
            earliest = date.fromisoformat(source["snapshot"]["registeredAt"][:10]) + timedelta(
                days=1
            )
            if now.date() <= anniversary(earliest, 12):
                continue
            # The parent distinguishes pending exchange sessions from missing prices.
            latest = parent / "latest.json"
            if latest.is_file():
                report = _read(latest)["snapshot"]
                if report["asOf"][:10] == now.date().isoformat() and obs.stem not in report["gaps"]:
                    continue
            gaps.append(path.stem)
    periods = disjoint(list(scores.values()), now.date())
    path = state / "plans" / f"{now:%Y-%m}.json"
    status = (
        "registered"
        if path.exists()
        else await _register(root, path, clock, [] if gaps else periods)
    )
    plan = None
    if path.exists():
        saved = _read(path)
        frozen = saved["snapshot"]
        plan = {
            "size": len(frozen["rows"]),
            "digest": saved["digest"],
            "tilt": frozen["tilt"],
            "excluded": frozen["excluded"],
        }
    differences = {
        k: statistics.mean(r["net"]["guarded"] - r["net"][k] for r in periods) if periods else None
        for k in ("equal", "flat", "consensus")
    }
    result = {
        "asOf": now.isoformat(),
        "status": status,
        "plan": plan,
        "gaps": gaps,
        "scores": scores,
        "trainingPeriods": len(periods),
        "trainingSuspended": bool(gaps),
        "meanGuardedDifference": differences,
        "livePromotion": False,
    }
    _save(state / "latest.json", result, replace=True)
    return result


def main() -> None:
    root = Path(__file__).resolve().parents[2] / ".agents/state"
    report = asyncio.run(run(root, lambda: datetime.now(timezone.utc)))
    print(json.dumps({k: v for k, v in report.items() if k != "scores"}, indent=2))


if __name__ == "__main__":
    main()
