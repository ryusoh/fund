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

from scripts.analysis.kelly_math import is_finite_number
from scripts.analysis.scenario_math import compute_scenario_metrics
from scripts.analysis.valuation_snapshot import engine_files
from scripts.utils.market_sessions import session_on_or_after

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / ".agents/state/valuation_cohorts"
Record = dict[str, Any]


def _hash(record: Record) -> str:
    return hashlib.sha256(json.dumps(record, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _scenario_inputs(
    cfg: Record, now: datetime
) -> tuple[datetime, int, float, list[tuple[float, float]]]:
    """Validate a scenario against the registration instant before using its return."""
    from scripts.analysis.valuation_freshness import permitted

    if not permitted(cfg, "valuation", now) or cfg.get("refresh", {}).get("eventHold"):
        raise ValueError("Expired valuation or event hold")
    quote = cfg.get("market")
    if not isinstance(quote, dict) or quote.get("currency") != "USD":
        raise ValueError("Missing USD quote")
    try:
        stamp = datetime.fromisoformat(quote.get("marketDataUpdatedAt") or "")
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid quote timestamp") from exc
    if stamp.utcoffset() is None or not now - timedelta(days=7) <= stamp <= now:
        raise ValueError("Missing timely USD quote")
    prefs = cfg["model"]["preferences"]
    overrides = prefs.get("overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("Invalid overrides")
    if overrides.get("price") not in (None, ""):
        raise ValueError("Hypothetical price")
    as_of = overrides.get("epsAsOf")
    if as_of or overrides.get("eps") not in (None, ""):
        try:
            reviewed = date.fromisoformat(as_of or "")
        except (ValueError, TypeError) as exc:
            raise ValueError("Undated earnings override") from exc
        if reviewed > now.astimezone(timezone.utc).date():
            raise ValueError("Future earnings override")
    years = prefs.get("horizon")
    if not is_finite_number(years) or years <= 0 or not (12 * float(years)).is_integer():
        raise ValueError("Expected positive whole-month horizon")
    metrics = compute_scenario_metrics(cfg)
    if metrics is None:
        raise ValueError("Incomplete scenario")
    _, point, states = metrics
    return stamp, int(12 * float(years)), point, states


def _signal(candidate: Record, cfg: Record | None, now: datetime) -> Record:
    metrics = candidate["metrics"]
    pe = metrics.get("forwardPE")
    fcf = metrics.get("fcfYield")
    margin = metrics.get("operatingMargins")
    baseline = None
    if all(is_finite_number(x) for x in (pe, fcf, margin)) and pe > 0:
        baseline = [1 / pe, fcf, margin]
    row: Record = {
        "group": candidate.get("themeBucket"),
        "peerInputs": baseline,
        "forecast": None,
        "bucket": candidate["screenBucket"],
    }
    if cfg is None:
        return row
    if cfg.get("symbol") != candidate["symbol"]:
        row["forecastError"] = "Wrong symbol"
        return row
    try:
        _, _, row["forecast"], _ = _scenario_inputs(cfg, now)
    except ValueError as error:
        row["forecastError"] = str(error)
    except (KeyError, TypeError, AttributeError, ArithmeticError):
        row["forecastError"] = "Invalid scenario config"
    return row


def _coverage(names: set[str], signals: Record) -> Record:
    tracked = names - {"VT"}
    excluded = {}
    available = []
    for symbol in sorted(tracked.intersection(signals)):
        row = signals[symbol]
        if row.get("inputError"):
            excluded[symbol] = row["inputError"]
        elif row["bucket"] == "REJECT":
            excluded[symbol] = "Screen rejected"
        elif row["forecast"] is None:
            excluded[symbol] = row.get("forecastError", "Unreadable config")
        else:
            available.append(symbol)
    return {
        "available": available,
        "excluded": excluded,
        "outsideScreen": sorted(tracked - set(signals)),
        "untrackedScreenCount": len(set(signals) - names - {"VT"}),
    }


def _timely(candidate: Record, generated: datetime, now: datetime) -> bool:
    try:
        stamp = datetime.fromisoformat(candidate.get("marketFetchedAt") or "")
    except (TypeError, ValueError):
        return False
    return stamp.tzinfo is not None and now - timedelta(days=7) <= stamp <= generated


def _decision_board(root: Path, now: datetime, configs: Record) -> Record:
    """Keep that day's published recommendations and contemporaneous journal links."""
    from scripts.diagnostics import model_report

    if not (root / "data/analysis/snapshot/manifest.json").is_file():
        return {"unavailable": "No published decision snapshot"}
    try:
        request, meta = model_report.capture(root, now.isoformat())
        if {
            c["symbol"]: {k: v for k, v in c.items() if k != "eventForecast"}
            for c in request["configs"]
        } != configs:
            raise ValueError("Configs changed during registration")
        rows = model_report.evaluate(model_report.ROOT, request)
    except (OSError, ValueError) as exc:
        return {"unavailable": str(exc)}
    registered = {}
    recommendations = {}
    for symbol, result in sorted(rows.items()):
        gate = result["gates"]
        recommendations[symbol] = {
            "price": result["metrics"]["price"],
            "verdict": gate["verdictCode"],
            "targetWeight": gate["targetWeight"],
            "richTargetWeight": gate["richTargetWeight"],
            "currentWeight": gate["currentWeight"],
            "reasons": gate["gate1Reasons"],
        }
        for entry in configs[symbol].get("decision_journal", []):
            key = str(entry.get("decision_id") or "").strip()
            if not key or entry.get("date") != now.date().isoformat():
                continue
            if key in registered:
                raise ValueError("Duplicate decision ID")
            registered[key] = {
                "ticker": symbol,
                "action": entry["action"],
                "overrideReason": entry.get("override_reason"),
                "journalDigest": _hash(entry),
            }
    engine = model_report.ROOT / "js/pages/analysis"
    return dict(
        publication=meta["publication"],
        frozenInputs=meta["frozenInputs"],
        request=request,
        engine={
            file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in engine.glob("*.js")
        },
        recommendations=recommendations,
        decisions=registered,
    )


def capture(data: Path, ledger: Path, now: datetime, *, screen: Record | None = None) -> Path:
    """Create an exclusive daily vintage. The CLI always uses the current UTC clock."""
    analysis = data / "analysis"
    if screen is None:
        screen = json.loads((analysis / "screener_public.json").read_text())
    generated = datetime.fromisoformat(screen["generatedAt"])
    if now.tzinfo is None or generated.tzinfo is None or generated > now:
        raise ValueError("Future screen")
    now = now.astimezone(timezone.utc)
    day = now.date()
    if now - generated > timedelta(days=7):
        raise ValueError("Refresh screener before freezing a cohort")
    names = json.loads((analysis / "index.json").read_text())["tickers"]
    tracked = {r["symbol"] for r in names}
    if len(tracked) != len(names):
        raise ValueError("Duplicate ticker")
    configs = {}
    for symbol in sorted(tracked):
        try:
            cfg = json.loads((analysis / (symbol + ".json")).read_text())
            if isinstance(cfg, dict):
                _hash(cfg)
                configs[symbol] = cfg
        except (FileNotFoundError, ValueError):
            continue
    signals = {}
    for candidate in screen["candidates"]:
        sym = candidate["symbol"]
        if _timely(candidate, generated, now):
            signals[sym] = _signal(candidate, configs.get(sym), now)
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
        "decisionBoard": _decision_board(data.parent, now, configs),
        "signals": signals,
        "scenarioCoverage": _coverage(tracked, signals),
        "policy": json.loads((analysis / "risk_policy.json").read_text()),
        "model": engine_files(),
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
    entry = session_on_or_after(day + timedelta(days=1))
    year, month = divmod(entry.month - 1 + months, 12)
    target = entry.replace(
        year=entry.year + year,
        month=month + 1,
        day=min(entry.day, calendar.monthrange(entry.year + year, month + 1)[1]),
    )
    end = session_on_or_after(target)
    if entry not in sessions:
        raise ValueError("Benchmark entry session gap")
    if sessions[-1] < end:
        return {"status": "pending"}
    if end not in sessions:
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
