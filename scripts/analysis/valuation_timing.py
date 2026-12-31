"""Freeze and settle control and adaptive timing policies against the published valuation gates."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from datetime import date, datetime, time, timezone
from pathlib import Path

from scripts.analysis import daily_bars
from scripts.analysis import timing_books as books
from scripts.analysis import timing_evaluation as evaluation
from scripts.analysis import timing_forecast as state
from scripts.analysis import timing_learning as learning
from scripts.analysis import valuation_outcomes as market
from scripts.analysis import valuation_snapshot as snapshot
from scripts.analysis.valuation_cycle import _read, _save
from scripts.analysis.valuation_freshness import NY, permitted
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_risk_forward import DAY, Clock, _sessions, _utc

VERSION = "timing-v1"
BRIDGE = Path(__file__).with_name("timing_decisions.mjs")
PROXIES = {
    "Technology": "XLK",
    "Consumer Cyclical": "XLY",
    "Communication Services": "XLC",
    "Healthcare": "XLV",
    "Financial Services": "XLF",
    "Industrials": "XLI",
    "Consumer Defensive": "XLP",
    "Energy": "XLE",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
    "Basic Materials": "XLB",
}


def _entry(now: datetime) -> date | None:
    # Noon avoids assuming a full session on early-close days. Wait for marks after trading.
    ny = now.astimezone(NY)
    today = ny.date()
    if market._session(today) == today and 12 <= ny.hour < 17:
        return None
    return market._session(today + DAY if ny.hour >= 17 else today)


def _universe(folder: Path) -> tuple[Row, Row, Row]:
    record = snapshot.read_manifest(folder)
    snapshot.verify(folder, record, pages=True)
    metadata = json.loads((folder.parent / "ticker_metadata.json").read_text())
    screen = json.loads((folder / "screener_public.json").read_text())
    themes = {r["symbol"]: r["themeBucket"] for r in screen["candidates"]}
    configs, proxies, histories = {}, {}, {}
    for symbol in record["tickers"]:
        cfg = json.loads((folder / f"{symbol}.json").read_text())
        if snapshot.digest(cfg) != record["tickers"][symbol]["config"]:
            raise ValueError("Valuation changed during capture")
        event = folder / "events" / f"{symbol}.json"
        if event.exists():
            cfg["eventForecast"] = json.loads(event.read_text())
        if "history" in record["tickers"][symbol]:
            history = json.loads((folder / f"{symbol}.history.json").read_text())
            if snapshot.digest(history) != record["tickers"][symbol]["history"]:
                raise ValueError("History changed during capture")
            histories[symbol] = history
        configs[symbol] = cfg
        sector = metadata.get(symbol, {}).get("sector")
        proxies[symbol] = PROXIES.get(sector)
        if not sector and themes.get(symbol) == "ai_networking_silicon":
            proxies[symbol] = "XLK"
    source = {
        "histories": histories,
        "revision": snapshot.digest(record),
        "flags": json.loads((folder / "event_flags.json").read_text()),
        "clusters": json.loads((folder / "risk_policy.json").read_text())["thematicClusters"],
    }
    return configs, proxies, source


def _decisions(configs: Row, positions: Row, flags: Row, now: datetime) -> Row:
    node = shutil.which("node")
    if not node:
        raise ValueError("Node is required for valuation decisions")
    request = {
        "configs": list(configs.values()),
        "nowMs": int(now.timestamp() * 1000),
        "flags": flags,
        "weights": {
            key: {s: v / b["nav"] for s, v in b["assets"].items()} for key, b in positions.items()
        },
    }
    result = subprocess.run(
        [node, str(BRIDGE)],
        input=json.dumps(request, allow_nan=False),
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    decisions: Row = json.loads(result.stdout)
    return decisions


def _available(cfg: Row, now: datetime, entry: date) -> bool:
    close = datetime.combine(entry, time(16), NY)
    return (
        "refresh" in cfg
        and permitted(cfg, "sizing", now)
        and permitted(cfg, "sizing", close)
        and cfg["market"].get("currency") == "USD"
        and cfg["model"]["preferences"].get("overrides", {}).get("price") in (None, "")
    )


def _ratios(symbols: set[str], days: list[date], provider: market.Provider) -> Row:
    result: Row = {}
    for s in sorted(symbols):
        levels = market._read(provider, s, days[0], days[-1])
        if any(not math.isfinite(levels.get(d, math.nan)) or levels[d] <= 0 for d in days):
            raise ValueError(f"Incomplete timing series for {s}")
        result[s] = levels[days[-1]] / levels[days[0]]
    return result


def _signals(rows: Row, proxies: Row, entry: date, provider: market.Provider) -> Row:
    days = _sessions(entry - 45 * DAY, entry - DAY)[-21:]
    signals: Row = {}
    returns: Row = {}
    for s, decisions in rows.items():
        if not any(d["code"] in books.BUYS for d in decisions.values()):
            continue
        proxy = proxies[s]
        signal: Row = {"proxy": proxy, "start": str(days[0]), "through": str(days[-1])}
        signals[s] = signal
        if not proxy:
            signal["fallback"] = "unmapped sector"
            continue
        try:
            returns.update(_ratios({s, proxy} - returns.keys(), days, provider))
        except ValueError as exc:
            signal["fallback"] = str(exc)
            continue
        signal.update(
            stock=returns[s] - 1, sector=returns[proxy] - 1, weak=returns[s] < returns[proxy]
        )
    return signals


def _register(
    root: Path,
    entry: date,
    previous: Row | None,
    now: datetime,
    clock: Clock,
    provider: market.Provider,
) -> Row:
    configs, proxies, source = _universe(root / "data/analysis")
    decision = _utc(clock)
    if decision < now or decision.date() != now.date() or _entry(decision) != entry:
        raise ValueError("Timing cutoff changed before registration")
    prior = previous["snapshot"] if previous else None
    positions = learning.positions(prior)
    pairs = learning.paired_books(prior, positions)
    rows = _decisions(
        configs, positions | pairs | evaluation.positions(prior), source["flags"], decision
    )
    for symbol, decisions in rows.items():
        if not _available(configs[symbol], decision, entry):
            for d in decisions.values():
                if d["code"] != "EXIT_BROKEN":
                    d["code"] = "BLOCKED"
    active_rows = {s: {key: ds[key] for key in positions} for s, ds in rows.items()}
    signals = _signals(active_rows, proxies, entry, provider)
    for symbol, signal in signals.items():
        signal["technicals"] = daily_bars.features(source["histories"].get(symbol, {}), entry)
        if signal["technicals"] and "weak" in signal:
            signal["state"] = state.predict(source["histories"], symbol, entry)
    experiment = learning.register(prior, entry, rows, signals, positions, pairs)
    schedules = {
        key: books.schedule(key, book, rows, signals, entry) for key, book in positions.items()
    }
    plan = {"decisions": rows, "signals": signals, "schedules": schedules, **experiment}
    audit = evaluation.register(entry, prior, positions, plan)
    stamp = _utc(clock)
    if _entry(stamp) != entry or stamp.date() != now.date() or stamp < decision:
        raise ValueError("Timing cutoff changed during registration")
    return {
        "version": VERSION,
        "registeredAt": stamp.isoformat(),
        "decisionAt": decision.isoformat(),
        "entry": str(entry),
        "previous": previous["digest"] if previous else None,
        "revision": source["revision"],
        "missingHoldings": sorted(
            {s for book in positions.values() for s in book["assets"]} - rows.keys()
        ),
        "clusters": source["clusters"],
        "rates": books.RATES,
        **plan,
        "evaluation": audit,
    }


def _settle(day: date, previous: Row | None, plan: Row | None, provider: market.Provider) -> Row:
    prior = previous["snapshot"] if previous else None
    positions = prior["books"] if prior else books.initial()
    orders = plan["snapshot"] if plan else {}
    if "posterior" in orders:
        positions = learning.positions(prior, predictive="statePosterior" in orders)
    trial = orders.get("trial") or (prior or {}).get("trial", {})
    names = {s for b in (positions | trial.get("books", {})).values() for s in b["assets"]}
    names.update(s for t in trial.get("schedules", {}).values() for s in t["orders"])
    names.update(s for t in orders.get("schedules", {}).values() for s in t["orders"])
    for case in orders.get("evaluation", {}).get("comparisons", {}).values():
        names.update(s for b in case["books"].values() for s in b["assets"])
        names.update(s for t in case["schedules"].values() for s in t["orders"])
    start = date.fromisoformat(prior["session"]) if prior else day
    ratios = _ratios(names | {"VT"}, [start, day], provider)
    updated = {}
    for key, book in positions.items():
        if plan:
            scheduled = orders["schedules"][key]
        else:
            # Missing registration cancels deferred orders. Never invent a historical verdict.
            scheduled = {"orders": {}, "pending": {}}
        updated[key] = books.execute(
            book, scheduled, ratios, books.RATES[key[:-1]] / 10000, orders.get("clusters", [])
        )
    audit = {}
    if "evaluation" in orders or "timingDecisions" in (prior or {}):
        audit = evaluation.settle(day, prior, orders, ratios)
    return {
        "version": VERSION,
        "session": str(day),
        "previous": previous["digest"] if previous else None,
        "plan": plan["digest"] if plan else None,
        "benchmark": ratios["VT"],
        "ratios": ratios,
        "books": updated,
        **learning.settle(day, prior, orders, ratios),
        **audit,
    }


def _plans(state: Path, now: datetime) -> dict[date, Row]:
    plans: dict[date, Row] = {}
    for path in sorted((state / "plans").glob("*.json")):
        record = _read(path)
        p = record["snapshot"]
        stamp = datetime.fromisoformat(p["registeredAt"])
        decision = datetime.fromisoformat(p["decisionAt"])
        day = date.fromisoformat(p["entry"])
        predictive = "statePosterior" in p
        if (
            p["version"] != VERSION
            or p["rates"] != books.RATES
            or predictive != ("evaluation" in p)
            or (predictive and "posterior" not in p)
            or any((lane + "F" in p["schedules"]) != predictive for lane in books.RATES)
            or not decision <= stamp <= now
            or _entry(decision) != day
            or _entry(stamp) != day
            or path.stem != f"{day}_{stamp.date()}"
        ):
            raise ValueError("Invalid timing plan")
        # A newer UTC day's pre-cutoff review supersedes an earlier weekend registration.
        plans[day] = record
    return plans


def _check_parent(plan: Row, previous: Row | None) -> None:
    p = plan["snapshot"]
    if p["previous"] != (previous["digest"] if previous else None) or (
        previous
        and datetime.fromisoformat(previous["snapshot"]["observedAt"])
        > datetime.fromisoformat(p["decisionAt"])
    ):
        raise ValueError("Broken timing plan chain")


def _history(
    state: Path, now: datetime, clock: Clock, provider: market.Provider
) -> tuple[list[Row], str | None]:
    plans = _plans(state, now)
    existing = {date.fromisoformat(p.stem) for p in (state / "scores").glob("*.json")}
    ny = now.astimezone(NY)
    end = ny.date() if ny.hour >= 17 else ny.date() - DAY
    days = _sessions(min(plans, default=end + DAY), end)
    if existing != set(days[: len(existing)]):
        raise ValueError("Noncontiguous timing history")
    history: list[Row] = []
    for day in days:
        plan = plans.get(day)
        previous = history[-1] if history else None
        parent = previous["digest"] if previous else None
        if plan:
            _check_parent(plan, previous)
        path = state / "scores" / f"{day}.json"
        if day not in existing:
            try:
                score = _settle(day, previous, plan, provider)
            except ValueError as exc:
                return history, str(exc)
            score["observedAt"] = _utc(clock).isoformat()
            _save(path, score)
        record = _read(path)
        row = record["snapshot"]
        observed = datetime.fromisoformat(row["observedAt"])
        if (
            row["previous"] != parent
            or row["version"] != VERSION
            or row["session"] != str(day)
            or row["plan"] != (plan["digest"] if plan else None)
            or observed < datetime.combine(day, time(17), NY)
            or observed > _utc(clock)
        ):
            raise ValueError("Broken timing score chain")
        history.append(record)
    return history, None


def run(root: Path, clock: Clock, provider: market.Provider = market.adjusted) -> Row:
    state = root / ".agents/state/valuation_timing"
    now = _utc(clock)
    history, gap = _history(state, now, clock, provider)
    previous = history[-1] if history else None
    entry = _entry(now)
    plan = None
    status = "settlement blocked" if gap else "registration window closed"
    if not gap and entry:
        path = state / "plans" / f"{entry}_{now.date()}.json"
        if path.exists():
            plan = _read(path)
            status = "already registered"
        else:
            plan = _save(path, _register(root, entry, previous, now, clock, provider))
            status = "registered"
        _check_parent(plan, previous)
    scores = [r["snapshot"] for r in history]
    current = plan["snapshot"] if plan else {}
    active = current.get("trial") or (previous or {}).get("snapshot", {}).get("trial", {})
    stamp = _utc(clock)
    if stamp.date() != now.date():
        raise ValueError("Timing run crossed UTC day")
    report = {
        "asOf": stamp.isoformat(),
        "version": VERSION,
        "registration": status,
        "entry": current.get("entry"),
        "planDigest": plan["digest"] if plan else None,
        "fallbacks": {
            s: v["fallback"] for s, v in current.get("signals", {}).items() if "fallback" in v
        },
        "missingHoldings": current.get("missingHoldings", []),
        "review": [
            s
            for s, ds in current.get("decisions", {}).items()
            if any(d["code"] == "SELL_TRIM" for d in ds.values())
        ],
        "gap": gap,
        "sessions": len(scores),
        "unplanned": [r["session"] for r in scores if not r["plan"]],
        "through": scores[-1]["session"] if scores else None,
        "summary": evaluation.summarize(scores),
        "learning": {
            "posterior": (previous or {}).get("snapshot", {}).get("posterior")
            or learning.initial(),
            "registered": "posterior" in current,
            "statePosterior": (previous or {}).get("snapshot", {}).get("statePosterior")
            or current.get("statePosterior"),
            "predictiveRegistered": "statePosterior" in current,
            "missingState": sorted(
                s for s, v in current.get("signals", {}).items() if not v.get("state")
            ),
            "trialDue": active.get("due"),
            "missingTechnicals": sorted(
                s for s, v in current.get("signals", {}).items() if not v.get("technicals")
            ),
        },
        "livePromotion": False,
        "researchOnly": True,
    }
    _save(state / "latest.json", report, replace=True)
    return report


if __name__ == "__main__":
    print(
        json.dumps(
            run(Path(__file__).resolve().parents[2], lambda: datetime.now(timezone.utc)), indent=2
        )
    )
