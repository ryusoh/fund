"""Freeze local valuation cohorts and compare paired next-session total returns.

Inputs for scoring are session-indexed total-return levels in USD. Never substitute
a missing security or drop a missing exit from a scored cohort.
"""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import math
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from scripts.analysis.sync_configs import _compute_scenario_metrics

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / ".agents/state/valuation_cohorts"
Record = dict[str, Any]


def _hash(record: Record) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _signal(candidate: Record, cfg: Record, today: date) -> Record:
    metrics = candidate["metrics"]
    pe = metrics.get("forwardPE")
    fcf = metrics.get("fcfYield")
    margin = metrics.get("operatingMargins")
    baseline = None
    if pe and pe > 0 and fcf is not None and margin is not None:
        baseline = [1 / pe, fcf, margin]
    market = cfg.get("market", {})
    stamp = market.get("marketDataUpdatedAt")
    forecast = (
        _compute_scenario_metrics(cfg)
        if stamp and 0 <= (today - date.fromisoformat(stamp[:10])).days <= 7
        else None
    )
    return {
        "group": candidate.get("themeBucket"),
        "peerInputs": baseline,
        "forecast": forecast[1] if forecast else None,
        "bucket": candidate["screenBucket"],
    }


def _timely(candidate: Record, generated: datetime, now: datetime) -> bool:
    try:
        stamp = datetime.fromisoformat(candidate.get("marketFetchedAt") or "")
    except (TypeError, ValueError):
        return False
    return stamp.tzinfo is not None and now - timedelta(days=7) <= stamp <= generated


def capture(data: Path, ledger: Path, now: datetime, *, screen: Record | None = None) -> Path:
    """Create an exclusive daily vintage. The CLI always uses the current UTC clock."""
    analysis = data / "analysis"
    if screen is None:
        screen = json.loads((analysis / "screener_public.json").read_text())
    day = now.date()
    generated = datetime.fromisoformat(screen["generatedAt"])
    if now.tzinfo is None or generated.tzinfo is None or generated > now:
        raise ValueError("Future screen")
    if now - generated > timedelta(days=7):
        raise ValueError("Refresh screener before freezing a cohort")
    names = json.loads((analysis / "index.json").read_text())["tickers"]
    configs = {
        r["symbol"]: json.loads((analysis / (r["symbol"] + ".json")).read_text()) for r in names
    }
    signals = {}
    for candidate in screen["candidates"]:
        sym = candidate["symbol"]
        if _timely(candidate, generated, now):
            signals[sym] = _signal(candidate, configs.get(sym, {}), day)
        else:
            signals[sym] = {
                "bucket": "REJECT",
                "forecast": None,
                "peerInputs": None,
                "group": candidate.get("themeBucket"),
                "inputError": "Missing, stale or future market timestamp",
            }
    if not signals or len(signals) != len(screen["candidates"]):
        raise ValueError("Empty or duplicate universe")
    if all("inputError" in r for r in signals.values()):
        raise ValueError("Refresh screener with verified market timestamps")
    snapshot = {
        "registeredAt": now.isoformat(),
        "screen": screen,
        "configs": configs,
        "signals": signals,
        "policy": json.loads((analysis / "risk_policy.json").read_text()),
        "model": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in Path(__file__).parent.glob("*.py")
        },
    }
    ledger.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = ledger / f"{day}.json"
    with path.open("x") as out:
        json.dump({"snapshot": snapshot, "digest": _hash(snapshot)}, out, allow_nan=False)
    return path


def _rank(values: list[float]) -> list[float]:
    return [sum((x < v) + 0.5 * (x == v) for x in values) / len(values) for v in values]


def _compare(rows: list[Record], costs: float) -> Record:
    """Use identical eligible names and tie-aware fractional ranks for both arms."""
    controls = [_rank(list(col)) for col in zip(*(r["peerInputs"] for r in rows), strict=True)]
    baseline = [statistics.mean(items) for items in zip(*controls, strict=True)]
    realized = [r["excess"] for r in rows]
    report: Record = {"count": len(rows), "equalWeightNet": statistics.mean(realized) - costs}
    for label, signal in (("peer", baseline), ("scenario", [r["forecast"] for r in rows])):
        ranks = _rank(signal)
        outcomes = _rank(realized)
        ic = (
            statistics.correlation(ranks, outcomes)
            if len(set(ranks)) > 1 and len(set(outcomes)) > 1
            else None
        )
        selected = [y for y, x in zip(realized, ranks, strict=True) if x >= 0.5]
        report[label] = {"rankIC": ic, "topHalfNet": statistics.mean(selected) - costs}
    report["incrementalNet"] = report["scenario"]["topHalfNet"] - report["peer"]["topHalfNet"]
    return report


def score(path: Path, levels: Record, round_trip_bps: float, months: int = 12) -> Record:
    if not math.isfinite(round_trip_bps) or round_trip_bps < 0 or months not in (3, 6, 12, 24):
        raise ValueError("Invalid cost or horizon")
    raw = json.loads(path.read_text())
    snap = raw["snapshot"]
    if _hash(snap) != raw["digest"]:
        raise ValueError("Cohort digest mismatch")
    day = datetime.fromisoformat(snap["registeredAt"]).date()
    sessions = sorted(date.fromisoformat(d) for d in levels["VT"] if date.fromisoformat(d) > day)
    if not sessions:
        return {"status": "pending"}
    entry = sessions[0]
    year, month = divmod(entry.month - 1 + months, 12)
    target = entry.replace(
        year=entry.year + year,
        month=month + 1,
        day=min(entry.day, calendar.monthrange(entry.year + year, month + 1)[1]),
    )
    end = next((d for d in sessions if d >= target), None)
    if not end:
        return {"status": "pending"}
    if (entry - day).days > 7 or (end - target).days > 7:
        raise ValueError("Benchmark session gap")

    def gross(sym: str) -> float | None:
        a, b = (levels.get(sym, {}).get(d.isoformat()) for d in (entry, end))
        if any(v is None or not math.isfinite(v) for v in (a, b)) or a <= 0 or b < 0:
            return None
        return float(b / a)

    benchmark = gross("VT")
    if benchmark is None:
        raise ValueError("Invalid benchmark")
    groups: dict[str, list[Record]] = {}
    missing = []
    for sym, r in snap["signals"].items():
        if (
            sym == "VT"
            or r["bucket"] == "REJECT"
            or r["forecast"] is None
            or not r["peerInputs"]
            or not r["group"]
        ):
            continue
        value = gross(sym)
        if value is None:
            missing.append(sym)
        else:
            groups.setdefault(r["group"], []).append({**r, "excess": value - benchmark})
    if missing:
        return {"status": "incomplete", "missing": missing}
    results = {
        k: _compare(rows, round_trip_bps / 10000) for k, rows in groups.items() if len(rows) >= 3
    }
    return {
        "status": "scored" if results else "insufficient peers",
        "start": str(entry),
        "end": str(end),
        "roundTripBps": round_trip_bps,
        "groups": results,
        "digest": raw["digest"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("capture")
    replay = sub.add_parser("score")
    replay.add_argument("cohort", type=Path)
    replay.add_argument("levels", type=Path)
    replay.add_argument("--round-trip-bps", type=float, required=True)
    replay.add_argument("--months", type=int, default=12)
    args = parser.parse_args()
    if args.action == "capture":
        print(capture(ROOT / "data", LEDGER, datetime.now(timezone.utc)))
    else:
        print(
            json.dumps(
                score(
                    args.cohort,
                    json.loads(args.levels.read_text()),
                    args.round_trip_bps,
                    args.months,
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
