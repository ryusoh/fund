"""Run daily private valuation research without updating live configs or orders."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts.analysis import valuation_fees, valuation_overlay
from scripts.analysis import valuation_learning as model
from scripts.analysis import valuation_outcomes as outcomes
from scripts.analysis import valuation_replay as replay
from scripts.analysis.calibration_report import build_calibration_report
from scripts.analysis.decision_attribution import analyze_decision_attribution
from scripts.analysis.rolling_origin_evaluation import build_report
from scripts.analysis.valuation_learning import Row


def _read(path: Path) -> Row:
    record: Row = json.loads(path.read_text())
    if replay._hash(record["snapshot"]) != record["digest"]:
        raise ValueError(f"Digest mismatch: {path.name}")
    return record


def _save(path: Path, snapshot: Row, *, replace: bool = False) -> Row:
    """Publish a complete record atomically. Only the latest report can be replaced."""
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        temp = Path(folder) / "record"
        temp.write_text(
            json.dumps({"digest": replay._hash(snapshot), "snapshot": snapshot}, allow_nan=False)
        )
        if replace:
            temp.replace(path)
        else:
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
    return _read(path)


def _refresh(data: Path, state: Path, now: datetime) -> Row | None:
    """Refresh a recent public universe only when no usable market timestamps remain."""
    if (state / "daily" / f"{now.date()}.json").exists():
        return None
    original = json.loads((data / "analysis/screener_public.json").read_text())
    stamp = datetime.fromisoformat(original["generatedAt"])
    names = {row["symbol"]: row for row in original["candidates"]}
    if (
        stamp.tzinfo is None
        or not now - timedelta(days=31) <= stamp <= now
        or not names
        or len(names) != len(original["candidates"])
        or any(replay._timely(row, stamp, now) for row in names.values())
    ):
        return None

    from scripts.analysis import screener

    with tempfile.TemporaryDirectory(dir=state) as folder:
        cache = Path(folder) / "quotes.json"
        payload = screener.run_screener(
            cli_tickers=",".join(sorted(names)),
            cache_path=cache,
            out_path=None,
            competence_in_path=None,
            use_anki=False,
            refresh=True,
        )
        screen = screener.build_public_screener_payload(payload)
        if payload["errors"] or {r["symbol"] for r in screen["candidates"]} != set(names):
            raise ValueError("Incomplete private market refresh")
        quotes = json.loads(cache.read_text())

    generated = datetime.fromisoformat(screen["generatedAt"])
    for candidate in screen["candidates"]:
        symbol = candidate["symbol"]
        info = quotes[symbol]["info"]
        fetched = datetime.fromisoformat(candidate["marketFetchedAt"])
        market = model._number(info.get("regularMarketTime"))
        price = model._number(candidate["metrics"]["price"])
        if (
            info.get("symbol") != symbol
            or info.get("currency") != "USD"
            or price is None
            or price <= 0
            or market is None
            or not now <= fetched <= generated
            # Provider times use whole seconds. Never accept a mark after generation.
            or not (generated - timedelta(days=7)).timestamp() <= market <= generated.timestamp()
            or market > fetched.timestamp() + 1
        ):
            raise ValueError(f"Unverified private market quote for {symbol}")
        candidate["marketTime"] = datetime.fromtimestamp(market, timezone.utc).isoformat()
        for key in ("themeBucket", "source"):
            candidate[key] = names[symbol].get(key)
    screen["privateRefresh"] = {
        "sourceDigest": replay._hash(original),
        "sourceDate": original["generatedAt"],
    }
    return screen


def _daily(data: Path, state: Path, now: datetime, screen: Row | None = None) -> Row:
    path = state / "daily" / f"{now.date()}.json"
    if path.exists():
        return _read(path)
    with tempfile.TemporaryDirectory(dir=state) as folder:
        raw = _read(replay.capture(data, Path(folder), now, screen=screen))["snapshot"]
        return _save(path, raw)


def _collect(state: Path, plan: Row, months: int, day: date, provider: outcomes.Provider) -> Row:
    """Keep both adjusted endpoints from one response, never splice quote vintages."""
    digest = plan["digest"]
    folder = state / "pairs" / digest / str(months)
    observed: Row = {}
    failures: Row = {}

    def paired(symbol: str, start: date, end: date) -> dict[date, float]:
        path = folder / (replay._hash({"symbol": symbol}) + ".json")
        identity = {
            "symbol": symbol,
            "planDigest": digest,
            "months": months,
            "start": str(start),
            "end": str(end),
        }
        if path.exists():
            saved = _read(path)
        else:
            try:
                levels = provider(symbol, start, end)
            except Exception as exc:
                failures[symbol] = type(exc).__name__
                return {}
            values = outcomes._pair(levels, start, end)
            if values is None or (symbol == "VT" and values[1] == 0):
                failures[symbol] = "invalid or missing endpoint"
                return {}
            saved = _save(path, {**identity, "observed": str(day), "levels": values})
        row = saved["snapshot"]
        if (
            any(row[k] != v for k, v in identity.items())
            or not end < date.fromisoformat(row["observed"]) <= day
        ):
            raise ValueError("Invalid cached pair")
        a, b = row["levels"]
        observed[symbol] = {"observed": row["observed"], "digest": saved["digest"]}
        return {start: a, end: b}

    try:
        result = outcomes.settle(plan["snapshot"], digest, months, day, paired)
    except ValueError as error:
        result = {"status": "incomplete", "reason": str(error)}
    if result["status"] == "scored":
        result["pairSources"] = observed
    elif result["status"] == "incomplete":
        result.update(verifiedPairs=len(observed), fetchErrors=failures)
    return result


def _verify_sources(row: Row, frozen: Row, day: date) -> None:
    """Reconstruct each original record from the final immutable outcome."""
    if "pairSources" not in row:
        return
    symbols = set(frozen["rows"]) | {"VT"}
    if (
        set(row["pairSources"]) != symbols
        or set(row["levels"]) != symbols
        or not row["observed"] <= str(day)
    ):
        raise ValueError("Incomplete or future outcome")
    for symbol, source in row["pairSources"].items():
        pair = {k: row[k] for k in ("planDigest", "months", "start", "end")}
        pair.update(symbol=symbol, levels=row["levels"][symbol], observed=source["observed"])
        if (
            not row["end"] < source["observed"] <= row["observed"]
            or replay._hash(pair) != source["digest"]
        ):
            raise ValueError("Unverified outcome pair")


def _history(state: Path, day: date, provider: outcomes.Provider) -> tuple[list[Row], Row]:
    history = []
    gaps: Row = {}
    for file in sorted((state / "plans").glob("*.json")):
        plan = _read(file)
        frozen = plan["snapshot"]
        daily = state / "daily" / (frozen["registeredAt"][:10] + ".json")
        if frozen["dailyDigest"] != _read(daily)["digest"] or frozen["version"] != model.VERSION:
            raise ValueError("Incompatible or missing training vintage")
        for months in model.HORIZONS:
            key = f"{file.stem}-{months}m"
            path = state / "outcomes" / (key + ".json")
            if not path.exists():
                result = _collect(state, plan, months, day, provider)
                if result["status"] != "scored":
                    if result["status"] != "pending":
                        gaps[key] = result
                    continue
                _save(path, result)
            row = _read(path)["snapshot"]
            if row["planDigest"] != plan["digest"] or row["months"] != months:
                raise ValueError("Outcome linked to wrong plan")
            _verify_sources(row, frozen, day)
            history.append(row)
    return history, gaps


def diagnostics(root: Path, day: date, state: Path) -> Row:
    data = root / "data"
    calibration = build_calibration_report(
        analysis_dir=data / "analysis", root_data_dir=data, as_of=day
    )
    decisions = analyze_decision_attribution(
        analysis_dir=data / "analysis", root_data_dir=data, as_of=day, daily=state / "daily"
    )
    registry = json.loads((root / "valuation/parameter-evaluations.json").read_text())
    parameters = build_report(registry, as_of=day)
    return {
        "calibration": calibration["portfolio"],
        "calibrationEvidence": calibration.get("evidence"),
        "prospectiveSelection": decisions.get("prospective"),
        "excludedResolutions": calibration["excludedResolutions"],
        "drivers": calibration["driverReconciliation"],
        "fillCounts": {k: v["count"] for k, v in decisions["byMatchMode"].items()},
        "selection": decisions["summary"],
        "parameters": parameters["statusCounts"],
        "parameterErrors": parameters["metrics"],
    }


def run(
    root: Path,
    state: Path,
    now: datetime,
    cost_bps: float,
    provider: outcomes.Provider = outcomes.adjusted,
    refresh: bool = False,
) -> Row:
    if now.tzinfo is None:
        raise ValueError("Expected a timezone-aware clock")
    now = now.astimezone(timezone.utc)
    day = now.date()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    history, gaps = _history(state, day, provider)
    blocked = any(key.endswith(f"-{model.PRIMARY}m") for key in gaps)
    report: Row = {
        "asOf": now.isoformat(),
        "fees": valuation_fees.estimate(root / "data/transactions.csv", day),
        "gaps": gaps,
        "assessment": model.assessment(history, day),
        "scored": {str(h): sum(r["months"] == h for r in history) for h in model.HORIZONS},
    }
    if blocked:
        report["assessment"]["status"] = "incomplete primary outcomes"
        report["assessment"]["scenarioOverlay"] = {
            "status": "incomplete primary outcomes",
            "livePromotion": False,
        }
    try:
        screen = _refresh(root / "data", state, now) if refresh else None
        if screen is not None:
            now = datetime.now(timezone.utc)
            if now.date() != day:
                raise ValueError("UTC day changed during market refresh")
            report["asOf"] = now.isoformat()
        daily = _daily(root / "data", state, now, screen)
        board = daily["snapshot"].get("decisionBoard", {})
        report["decisionBoard"] = {
            "registered": len(board.get("decisions", {})),
            "recommendations": len(board.get("recommendations", {})),
            "unavailable": board.get("unavailable"),
        }
        if "scenarioCoverage" in daily["snapshot"]:
            report["dailyScenarioCoverage"] = daily["snapshot"]["scenarioCoverage"]
        if source := daily["snapshot"].get("screen", {}).get("privateRefresh"):
            report["privateRefresh"] = source
    except ValueError as exc:
        report["captureError"] = str(exc)
    else:
        monthly = state / "plans" / (day.isoformat()[:7] + ".json")
        if not monthly.exists():
            proposed = model.plan(daily["snapshot"], [] if blocked else history, cost_bps)
            source = provider if refresh or provider is not outcomes.adjusted else None
            proposed["scenarioOverlay"]["riskMatch"] = valuation_overlay.risk_match(
                proposed["scenarioOverlay"],
                day,
                (lambda s, a, b: outcomes._read(source, s, a, b)) if source else None,
            )
            if refresh and datetime.now(timezone.utc).date() != day:
                raise ValueError("UTC day changed during risk freeze")
            proposed["fees"] = report["fees"]
            proposed["dailyDigest"] = daily["digest"]
            if proposed["rows"]:
                _save(monthly, proposed)
            else:
                report["captureError"] = "insufficient peers"
        if monthly.exists():
            saved = _read(monthly)
            frozen = saved["snapshot"]
            report["plan"] = {
                "digest": saved["digest"],
                "size": len(frozen["rows"]),
                "fees": frozen.get("fees"),
                **{
                    k: frozen[k]
                    for k in (
                        "registeredAt",
                        "training",
                        "coverage",
                        "weights",
                        "roundTripBps",
                        "excluded",
                    )
                },
            }
            if "scenarioOverlay" in frozen:
                overlay = frozen["scenarioOverlay"]
                report["plan"]["scenarioOverlay"] = {
                    "version": overlay["version"],
                    "riskMatch": {
                        k: v
                        for k, v in overlay.get("riskMatch", {}).items()
                        if k not in {"levels", "dates"}
                    },
                    "review": overlay.get("review"),
                    "size": len(overlay["signals"]),
                    "themes": sorted({r["theme"] for r in overlay["signals"].values()}),
                    "overlayShare": overlay["overlayShare"],
                    "excluded": overlay["excluded"],
                }
    report["evidence"] = diagnostics(root, day, state)
    _save(state / "latest.json", report, replace=True)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round-trip-bps", required=True, type=float)
    args = parser.parse_args()
    root = replay.ROOT
    state = root / ".agents/state/valuation_learning"
    report = run(
        root, state, datetime.now(timezone.utc), args.round_trip_bps, outcomes.adjusted, True
    )
    print(json.dumps({k: v for k, v in report.items() if k != "evidence"}, indent=2))
    if report["gaps"] or report.get("captureError"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
