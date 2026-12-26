"""Prospective quarterly test of scenario growth on first-filed US diluted EPS.

Use reported trailing earnings as the common starting point, independently of
analyst EPS overrides. Forecast the next fiscal quarter's trailing EPS, with a
flat control, a probability-weighted growth path and a learned blend. This is
a diagnostic of the growth assumptions, not an investment return forecast.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from scripts.analysis import valuation_forward as forward
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.belief_gap import resolve_scenario_eps_at_time
from scripts.analysis.sync_configs import _is_retired_scenario
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_learning import Row, _number
from scripts.analysis.valuation_replay import ROOT, _hash

EPS = "EarningsPerShareDiluted"


def _shares(point: Row, facts: list[Row], splits: list[tuple[date, float]]) -> float | None:
    """Use the shortest common reporting interval at the same filing and period end."""
    by_start: dict[str, set[float]] = {}
    for fact in facts:
        if (
            fact.get("accn") not in point["accessions"]
            or fact.get("end") != point["end"]
            or fact.get("filed") != point["d"]
            or not sec._parse_iso_day(fact.get("start"))
        ):
            continue
        value = _number(fact.get("val"))
        if value is not None:
            by_start.setdefault(fact["start"], set()).add(value)
    if not by_start:
        return None
    values = by_start[max(by_start)]
    if len(values) != 1 or min(values) <= 0:
        return None
    factor = math.prod(m for day, m in splits if day.isoformat() > point["d"])
    return min(values) * factor


def _series(symbol: str, data: Row, today: date) -> list[Row]:
    """Retain timely original USD disclosures and reject conflicting first values."""
    entries = sec._concept_unit_entries(
        data.get("facts", {}).get("us-gaap", {}), EPS, ("USD/shares",)
    )
    selected: dict[tuple[date, date], list[Row]] = {}
    for item in entries:
        start, end, filed = (sec._parse_iso_day(item.get(k)) for k in ("start", "end", "filed"))
        if not (start and end and filed and item.get("accn") and end < filed <= today):
            continue
        span = (end - start).days
        form = item.get("form")
        annual = form == "10-K" and 350 <= span <= 380
        interim = form == "10-Q" and any(
            lo <= span <= hi for lo, hi in ((75, 105), (165, 200), (255, 290))
        )
        if not (annual or interim) or (filed - end).days > 120:
            continue
        selected.setdefault((start, end), []).append(item)
    first = []
    for items in selected.values():
        stamp = min(r["filed"] for r in items)
        rows = [r for r in items if r["filed"] == stamp]
        if _number(rows[0].get("val")) is None or any(r.get("val") != rows[0]["val"] for r in rows):
            continue
        first.append(rows[0])
    facts = {"facts": {"us-gaap": {EPS: {"units": {"USD/shares": first}}}}}
    splits = [s for s in sec._split_events(symbol) if s[0] <= today]
    points = sec.extract_pit_ttm_eps(facts, split_events=splits)
    shares = sec._concept_unit_entries(
        data.get("facts", {}).get("us-gaap", {}), sec.SHARES_CONCEPTS[0], ("shares",)
    )
    for pt in points:
        pt["accessions"] = sorted(
            {f["accn"] for f in first if f["end"] == pt["end"] and f["filed"] == pt["d"]}
        )
        pt["shares"] = _shares(pt, shares, splits)
    return sorted((p for p in points if p["accessions"]), key=lambda p: p["end"])


def _proposal(cfg: Row, base: Row, now: datetime) -> Row:
    if (now.date() - date.fromisoformat(base["end"])).days >= 76:
        raise ValueError("outside next-quarter registration window")
    if not base["shares"]:
        raise ValueError("missing diluted shares")
    if base["v"] <= 0:
        raise ValueError("nonpositive reported EPS")
    prefs = cfg["model"]["preferences"]
    horizon = _number(prefs.get("horizon"))
    dilution = _number(prefs.get("dilutionRate", 0))
    if horizon is None or horizon < 0.25 or dilution is None or not 0 <= dilution < 1:
        raise ValueError("invalid horizon or dilution")
    paths = []
    for scenario in cfg["scenarios"]:
        if _is_retired_scenario(scenario):
            continue
        p = _number(scenario.get("prob"))
        # First-filed diluted EPS can differ from the basis of absolute model forecasts.
        growth = scenario.get("growth")
        if not isinstance(growth, dict):
            raise ValueError("invalid scenario")
        rates = {k: growth.get(k) for k in ("epsCagr", "nearTermCagr", "nearTermYears")}
        projected = resolve_scenario_eps_at_time(base["v"], rates, 0.25, horizon)
        if p is None or not 0 <= p <= 1 or projected is None:
            raise ValueError("invalid scenario")
        paths.append(
            {"id": scenario.get("id"), "probability": p, "eps": projected / (1 + dilution) ** 0.25}
        )
    if not math.isclose(sum(r["probability"] for r in paths), 1, abs_tol=1e-9):
        raise ValueError("invalid probability mass")
    return {
        "paths": paths,
        "flat": base["v"],
        "scenario": math.fsum(r["eps"] * r["probability"] for r in paths),
        "configDigest": _hash(cfg),
    }


def _settle(record: Row, series: list[Row], now: datetime) -> Row | str | None:
    plan = record["snapshot"]
    base = plan["base"]
    registered = date.fromisoformat(plan["registeredAt"][:10])
    today = now.date()
    factor = math.prod(
        m for day, m in sec._split_events(plan["symbol"]) if registered < day <= today
    )
    prior = next((p for p in series if p["end"] == base["end"]), None)
    if (
        not prior
        or prior["accessions"] != base["accessions"]
        or prior["d"] != base["d"]
        or not prior["shares"]
        or not math.isclose(prior["shares"], base["shares"] * factor)
        or not math.isclose(prior["v"], base["v"] / factor, abs_tol=0.0001)
    ):
        return "missing or changed base filing"
    end = date.fromisoformat(base["end"])
    target = next((p for p in series if p["end"] > base["end"]), None)
    if not target:
        return "overdue" if (today - end).days > 226 else None
    close = date.fromisoformat(target["end"])
    if not (
        76 <= (close - end).days <= 106
        and registered < close < date.fromisoformat(target["d"]) <= today
    ):
        return "nonconsecutive fiscal quarter"
    if not target["shares"] or not 2 / 3 <= target["shares"] / prior["shares"] <= 1.5:
        return "unverified diluted share basis"
    errors = {k: plan[k] / factor - target["v"] for k in ("flat", "scenario", "blend")}
    return {
        "origin": record["digest"],
        "symbol": plan["symbol"],
        "target": target,
        "observed": now.isoformat(),
        "splitFactor": factor,
        "errors": errors,
        "relativeAbsoluteError": {k: abs(v) * factor / base["v"] for k, v in errors.items()},
    }


def _history(state: Path, origins: Row, series: Row, now: datetime) -> tuple[list[Row], Row]:
    scores = []
    gaps = {}
    for key, record in origins.items():
        symbol = record["snapshot"]["symbol"]
        path = state / "scores" / f"{key}.json"
        if not path.exists():
            result = _settle(record, series.get(symbol, []), now)
            if isinstance(result, str):
                gaps[key] = {"symbol": symbol, "reason": result}
                continue
            if result is None:
                continue
            _save(path, result)
        score = _read(path)["snapshot"]
        if score["origin"] != record["digest"] or datetime.fromisoformat(score["observed"]) > now:
            raise ValueError("Invalid quarterly score link or observation time")
        scores.append(score)
    return scores, gaps


def _advance(state: Path, configs: Row, series: Row, now: datetime) -> Row:
    origins = forward._origins(state)
    scores, gaps = _history(state, origins, series, now)
    past = [s for s in scores if s["observed"][:10] < now.date().isoformat()]
    votes = [
        {
            "symbol": s["symbol"],
            "eps": {"adaptive": s["errors"]["scenario"], "flat": s["errors"]["flat"]},
        }
        for s in past
    ]
    uncertain = {r["symbol"] for r in gaps.values()}
    weight = forward._weight(votes, "eps", "flat", uncertain)
    excluded = {}
    config_errors = {}
    for symbol, cfg in configs.items():
        if not series.get(symbol):
            excluded[symbol] = "no verified trailing diluted EPS"
            continue
        base = series[symbol][-1]
        key = forward._key(symbol, base["end"])
        if key in origins:
            continue
        try:
            proposal = _proposal(cfg, base, now)
        except (KeyError, TypeError, AttributeError, ArithmeticError) as exc:
            config_errors[symbol] = type(exc).__name__
            continue
        except ValueError as exc:
            excluded[symbol] = str(exc)
            continue
        plan = {
            **proposal,
            "registeredAt": now.isoformat(),
            "symbol": symbol,
            "base": base,
            "scenarioShare": weight,
            "training": [_hash(s) for s in past],
            "uncertain": sorted(uncertain),
            "blend": proposal["flat"] + weight * (proposal["scenario"] - proposal["flat"]),
        }
        origins[key] = _save(state / "origins" / f"{key}.json", plan)
    comparison = {}
    for arm in ("scenario", "blend"):
        gains = [abs(s["errors"]["flat"]) - abs(s["errors"][arm]) for s in scores]
        comparison[arm] = {
            "lower": sum(d > 0 for d in gains),
            "tied": sum(d == 0 for d in gains),
            "higher": sum(d < 0 for d in gains),
        }
    return {
        "asOf": now.isoformat(),
        "researchOnly": True,
        "pending": len(origins) - len(scores),
        "scored": len(scores),
        "nextScenarioShare": weight,
        "absoluteErrorVsFlat": comparison,
        "scoredIssuers": len({s["symbol"] for s in scores}),
        "meanAbsoluteErrorOverBase": (
            {
                arm: statistics.mean(s["relativeAbsoluteError"][arm] for s in scores)
                for arm in ("flat", "scenario", "blend")
            }
            if scores
            else None
        ),
        "gaps": gaps,
        "excluded": excluded,
        "configErrors": config_errors,
    }


async def run(root: Path, clock: Callable[[], datetime]) -> Row:
    if not os.environ.get(sec.SEC_USER_AGENT_ENV, "").strip():
        raise ValueError("SEC_USER_AGENT required")
    state = root / ".agents/state/valuation_quarterly"
    directory = root / "data/analysis"
    names = [row["symbol"] for row in json.loads((directory / "index.json").read_text())["tickers"]]
    if len(names) != len(set(names)):
        raise ValueError("Invalid ticker index")
    configs = {}
    config_errors = {}
    for symbol in names:
        if symbol in sec.EDGAR_SKIP_TICKERS:
            continue
        try:
            cfg = json.loads((directory / f"{symbol}.json").read_text())
            if cfg["symbol"] != symbol:
                config_errors[symbol] = "Wrong symbol"
                continue
            configs[symbol] = cfg
        except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
            config_errors[symbol] = type(exc).__name__
    # A missing current model cannot invalidate a forecast already on file.
    data = {}
    errors = {}
    for symbol in sorted(set(configs) | forward.outstanding(state)):
        try:
            data[symbol] = await sec._fetch_companyfacts(symbol, sec._resolve_workspace())
        except Exception as exc:
            errors[symbol] = type(exc).__name__
    stamp = clock()
    if stamp.utcoffset() is None:
        raise ValueError("Timezone-aware clock required")
    now = stamp.astimezone(timezone.utc)
    series = {}
    for symbol, raw in data.items():
        try:
            series[symbol] = _series(symbol, raw, now.date())
        except (TypeError, AttributeError, ArithmeticError) as exc:
            errors[symbol] = type(exc).__name__
    report = {**_advance(state, configs, series, now), "fetchErrors": errors}
    report["configErrors"].update(config_errors)
    _save(state / "latest.json", report, replace=True)
    return report


def main() -> None:
    report = asyncio.run(run(ROOT, lambda: datetime.now(timezone.utc)))
    print(json.dumps(report, indent=2))
    if report["gaps"] or report["fetchErrors"] or report["configErrors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
