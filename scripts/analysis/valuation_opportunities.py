"""Private discovery, independent forecasts, shadow decisions and prospective scores."""

import argparse
import fcntl
import json
import math
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from scripts.analysis import opportunity_discovery as discovery
from scripts.analysis import opportunity_economics as economics
from scripts.analysis import opportunity_ledger as ledger
from scripts.analysis import opportunity_paper as paper
from scripts.analysis import opportunity_universe as universe
from scripts.analysis import valuation_cycle as cycle
from scripts.analysis import valuation_learning as learning
from scripts.analysis import valuation_outcomes as market
from scripts.analysis import valuation_replay as replay
from scripts.analysis.research_review import require
from scripts.analysis.valuation_freshness import permitted
from scripts.analysis.valuation_learning import Row
from scripts.utils.strict_json import loads

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".agents/state/valuation_opportunities"


def _tracked(data: Path, now: datetime) -> tuple[Row, Row]:
    result: Row = {}
    issues: Row = {}
    for item in loads((data / "index.json").read_text())["tickers"]:
        s = discovery.ticker(item["symbol"])
        cfg = loads((data / (s + ".json")).read_text())
        require(s == cfg["symbol"] and s not in result, "Wrong or repeated issuer")
        try:
            h = economics.hurdles(cfg, now)
        except ValueError as exc:
            issues[s] = str(exc)
            continue
        if s != "VT":
            result[s] = dict(
                price=h["price"],
                marketTime=cfg["market"]["marketDataUpdatedAt"],
                cap=cfg["position"]["constraints"]["maxWeight"],
                hurdles=h,
                blocked=not permitted(cfg, "sizing", now),
            )
    return result, issues


def _coverage(analysis: Path, screen: Row, now: datetime) -> tuple[Row, Row]:
    coverage, holds = _tracked(analysis, now)
    for r in screen["candidates"]:
        s = r["symbol"]
        if datetime.fromisoformat(r["marketTime"]) < now - discovery.WEEK:
            continue
        row = coverage.setdefault(
            s,
            dict(
                price=r["metrics"]["price"],
                marketTime=r["marketTime"],
                cap=0.05,
                blocked=s in holds,
            ),
        )
        if r["disqualifiers"]:
            row["blocked"] = True
            row["disqualifiers"] = r["disqualifiers"]
    familiarity = discovery.familiarity(analysis, now)
    for s, row in coverage.items():
        if s in familiarity:
            row["familiarity"] = familiarity[s]
        if row["blocked"]:
            holds.setdefault(s, ", ".join(row.get("disqualifiers", [])) or "Sizing unavailable")
    return coverage, holds


def _live(
    control: set[str], seeds: set[str], clock: Callable[[], datetime]
) -> tuple[Row, Row, Row]:
    bulk: Row = {}
    errors: Row = {}
    try:
        bulk = universe.scan(control | seeds, clock)
    except Exception as exc:
        errors["bulk"] = type(exc).__name__
    quotes, failures = discovery.collect(control, seeds | set(bulk.get("selected", {})), clock)
    return quotes, {**errors, **failures}, bulk


def _scan(
    data: Path, state: Path, feed: Row, now: datetime, clock: Callable[[], datetime], online: bool
) -> tuple[Row, datetime]:
    day = now.date()
    key = day.strftime("%G-W%V")
    path = state / "screens" / (key + ".json")
    if path.exists():
        snapshot = cycle._read(path)["snapshot"]
        require(snapshot["generatedAt"] <= now.isoformat(), "Future weekly observation")
        snapshot.pop("universe", None)
        return snapshot, now
    public = loads((data / "screener_public.json").read_text())
    source = datetime.fromisoformat(public["generatedAt"])
    control = set()
    if source.tzinfo and now - discovery.WEEK <= source <= now:
        control = {r["symbol"] for r in public["candidates"] if r["screenBucket"] != "REJECT"} - {
            "VT"
        }
    triggers = discovery.events(feed, now)
    seeds = {r["symbol"] for r in triggers}
    quotes = feed.get("quotes", {})
    errors: Row = {}
    bulk: Row = {}
    if not quotes and online:
        quotes, errors, bulk = _live(control, seeds, clock)
        now = clock()
        require(now.date() == day, "UTC day changed during discovery")
    screen = discovery.screen(quotes, triggers, now, control)
    screen["events"] = triggers
    observed = {r["symbol"] for r in screen["candidates"]}
    screen["missingSeeds"] = sorted(seeds - observed)
    screen["missingControls"] = sorted(control - observed - screen["venueExclusions"].keys())
    screen["controlAsOf"] = source.isoformat() if control else None
    screen["fetchErrors"] = errors
    if screen["candidates"] and not errors:
        if bulk:
            screen["breadth"] = dict(
                reported=bulk["reported"],
                eligible=len(bulk["rows"]),
                selected=bulk["selected"],
            )
        # Store the audit rows once with the weekly screen, outside daily reports.
        cycle._save(path, dict(screen, universe=bulk) if bulk else screen)
    return screen, now


def _cohort(
    root: Path,
    state: Path,
    screen: Row,
    now: datetime,
    provider: market.Provider,
    decisions: list[Row],
    holds: Row,
) -> Row:
    day = now.date()
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    history, gaps = cycle._history(state, day, provider)
    blocked = any(k.endswith("-12m") for k in gaps)
    monthly = state / "plans" / (day.isoformat()[:7] + ".json")
    report: Row = dict(gaps=gaps, assessment=learning.assessment(history, day), blocked=blocked)
    if blocked:
        report["assessment"] = {"status": "incomplete primary outcomes"}
    if not monthly.exists() and screen["candidates"] and not screen["fetchErrors"]:
        original = state.name == "original"
        agent = state.name == "reviewed"
        votes: Row = {}
        for d in sorted(decisions, key=lambda d: d["registeredAt"]):
            if now - discovery.WEEK <= datetime.fromisoformat(d["registeredAt"]) <= now:
                votes[d["task"]["symbol"]] = dict(
                    digest=replay._hash(d), probability=d["scores"]["learned"]
                )
        names = []
        for row in screen["candidates"]:
            s = row["symbol"]
            if original and not row["originalScreen"] or agent and s not in votes:
                continue
            r = row.copy()
            if (
                s in holds
                or r["themeBucket"] == "unknown"
                or datetime.fromisoformat(r["marketTime"]) < now - discovery.WEEK
            ):
                r["screenBucket"] = "REJECT"
            if agent:
                r["vote"] = votes[s]
            names.append(r)
        if original and (not names or screen["missingControls"]):
            return {**report, "status": "incomplete original screen"}
        if agent and not names:
            return {**report, "status": "awaiting reviewed peers"}
        payload = {**screen, "candidates": names}
        daily_path = state / "daily" / f"{day}.json"
        if agent and not daily_path.exists():
            with tempfile.TemporaryDirectory(dir=state) as folder:
                raw = cycle._daily(root / "data", Path(folder), now, payload)["snapshot"]
            for r in raw["screen"]["candidates"]:
                raw["signals"][r["symbol"]]["forecast"] = r["vote"]["probability"]
            raw["signalType"] = "sealed probability of beating VT"
            raw.pop("scenarioCoverage")
        else:
            raw = cycle._daily(root / "data", state, now, payload)["snapshot"]
        frozen = learning.plan(raw, [] if blocked else history, 100)
        if frozen["rows"] and (not agent or frozen["scenarioOverlay"]["signals"]):
            # Reviews can arrive throughout the day. Only seal a usable reviewed portfolio.
            if agent:
                saved = cycle._save(daily_path, raw)
                require(saved["digest"] == replay._hash(raw), "Conflicting reviewed inputs")
            cycle._save(monthly, dict(**frozen, dailyDigest=replay._hash(raw)))
        else:
            return {
                **report,
                "status": "insufficient peers",
                "excluded": {**frozen["excluded"], **frozen["scenarioOverlay"]["excluded"]},
            }
    if monthly.exists():
        plan = cycle._read(monthly)
        f = plan["snapshot"]
        report.update(
            status="registered",
            digest=plan["digest"],
            registeredAt=f["registeredAt"],
            excluded=f["excluded"],
            training=f["training"],
            weights=f["weights"],
            ranked=sorted(f["rows"], key=lambda s: -f["rows"][s]["scores"]["adaptive"]),
        )
    else:
        report["status"] = "no complete screen"
    return report


def _comparison(state: Path, gaps: Row) -> list[Row]:
    paired = []
    for path in sorted((state / "expanded/outcomes").glob("*-12m.json")):
        other = state / "original/outcomes" / path.name
        if not other.exists():
            continue
        a, b = [cycle._read(f)["snapshot"] for f in (path, other)]
        if a["start"] == b["start"] and a["end"] == b["end"]:
            common = a["levels"].keys() & b["levels"].keys()
            mismatched = [
                s
                for s in sorted(common)
                if not math.isclose(
                    a["levels"][s][1] / a["levels"][s][0],
                    b["levels"][s][1] / b["levels"][s][0],
                    rel_tol=1e-10,
                )
            ]
            if mismatched:
                gaps[path.stem] = dict(inconsistentTotalReturns=mismatched)
                continue
            paired.append(
                dict(
                    start=a["start"],
                    end=a["end"],
                    equalNetSpread=a["portfolios"]["equal"]["net"]
                    - b["portfolios"]["equal"]["net"],
                )
            )
    return paired


def _reprice(before: Row, current: Row) -> Row:
    old, new = before["hurdles"], current["hurdles"]
    baseline, updated = old["meanWealthCagr"], new["meanWealthCagr"]
    result = dict(originalMeanWealthCagr=baseline, latestMeanWealthCagr=updated)
    if old["years"] == new["years"]:
        price_only = (1 + baseline) * (old["price"] / new["price"]) ** (1 / old["years"]) - 1
        result.update(priceEffect=price_only - baseline, modelEffect=updated - price_only)
    return result


def _monitor(decisions: list[Row], coverage: Row, now: datetime) -> Row:
    reviews: Row = {}
    for d in decisions:
        task = d["task"]
        s = task["symbol"]
        catalyst = d["responses"]["catalyst"]
        remaining = (date.fromisoformat(d["review"]) - now.date()).days
        current = coverage.get(s)
        before = task["observation"]
        row: Row = dict(
            symbol=s,
            daysRemaining=remaining,
            milestone=catalyst["milestone"],
            falsifier=d["responses"]["adversarial"]["falsifier"],
            funding=d["opportunityCost"]["alternative"],
            reviewDue=remaining <= 0,
        )
        if current and not current["blocked"]:
            row["latestPrice"] = current["price"]
            row["originalPrice"] = before["price"]
            if "hurdles" in before and "hurdles" in current:
                row.update(_reprice(before, current))
        else:
            row["reviewDue"] = True
            row["reason"] = "missing mark or review hold"
        reviews[task["id"]] = row
    return reviews


def run(
    root: Path,
    state: Path,
    clock: Callable[[], datetime],
    online: bool,
    provider: market.Provider = market.adjusted,
) -> Row:
    now = clock()
    require(now.tzinfo == timezone.utc, "Expected UTC")
    analysis = root / "data/analysis"
    source = state / "feed.json"
    feed = loads(source.read_text()) if source.is_file() else {}
    screen, now = _scan(analysis, state, feed, now, clock, online)
    triggers = discovery.events(feed, now)
    graph = economics.network(
        root / "valuation/evidence", triggers, feed.get("links", {}), now.date()
    )
    coverage, holds = _coverage(analysis, screen, now)
    cases, decisions = paper.evaluate(state, now, provider)
    reports = {
        k: _cohort(root, state / k, screen, now, provider, decisions, holds)
        for k in ("original", "expanded", "reviewed")
    }
    pending = {}
    for path in (state / "cases").glob("*/case.json"):
        if not (path.parent / "decision.json").exists():
            task = cycle._read(path)["snapshot"]
            pending[task["id"]] = dict(
                symbol=task["symbol"],
                expired=task["expires"] <= now.isoformat(),
                awaiting=[r for r in ledger.ROLES if not (path.parent / (r + ".json")).exists()],
            )
    latest = state / "latest.json"
    prior = cycle._read(latest)["snapshot"] if latest.exists() else {}
    old = prior.get("graph", {}).get("disclosures", {})
    changes = {k: v for k, v in graph["disclosures"].items() if old.get(k) != v}
    recent = {
        k: stamp
        for k, stamp in prior.get("weeklyChanges", {}).items()
        if k in graph["disclosures"] and datetime.fromisoformat(stamp) > now - discovery.WEEK
    }
    recent.update(dict.fromkeys(changes, now.isoformat()))
    gaps = {k: v["gaps"] for k, v in reports.items() if v["gaps"]}
    if cases["gaps"]:
        gaps["decisions"] = cases["gaps"]
    if screen["missingControls"]:
        gaps["missingControls"] = screen["missingControls"]
    recent_reviews = {
        d["task"]["symbol"]
        for d in decisions
        if datetime.fromisoformat(d["registeredAt"]) > now - discovery.WEEK
    }
    recent_reviews.update(r["symbol"] for r in pending.values() if not r["expired"])
    result = dict(
        asOf=now.isoformat(),
        researchOnly=True,
        livePromotion=False,
        coverage=coverage,
        holds=holds,
        graph=graph,
        newDisclosures=changes,
        weeklyChanges=recent,
        screen=screen,
        researchQueue=discovery.priorities(screen, coverage, graph, recent_reviews, now),
        cohorts=reports,
        discoverySpreads=_comparison(state, gaps),
        cases=cases,
        pending=pending,
        monitor=_monitor(decisions, coverage, now),
        gaps=gaps,
        fetchErrors=screen["fetchErrors"],
        fills=ledger.fills(root / "data/transactions.csv", decisions, now),
    )
    if not screen["candidates"]:
        result["captureError"] = "No verified supplemental screen"
    cycle._save(state / "reports" / (replay._hash(result) + ".json"), result)
    cycle._save(latest, result, replace=True)
    return result


def _offline(symbol: str, start: date, end: date) -> dict[date, float]:
    raise ValueError("Offline mode")


def command(
    args: argparse.Namespace, root: Path, state: Path, clock: Callable[[], datetime]
) -> Row:
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (state / "loop.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "run":
            return run(
                root, state, clock, args.discover, market.adjusted if args.discover else _offline
            )
        spec = loads(args.input.read_text()) if args.input else {}
        now = clock()
        if args.action == "open":
            return ledger.open_case(state, spec, now)
        folder = ledger.case_path(state, args.case)
        if args.action == "packet":
            return ledger.packet(cycle._read(folder / "case.json"), args.role)
        if args.action == "submit":
            return ledger.submit(folder, args.role, spec, now)
        if args.action == "reveal":
            return ledger.reveal(folder, now)
        if args.action == "observe":
            return ledger.observe(folder, spec, now)
        report = cycle._read(state / "latest.json")["snapshot"]
        require(
            report["asOf"][:10] == str(now.date()) and report["asOf"] <= now.isoformat(),
            "Run today first",
        )
        task = cycle._read(folder / "case.json")["snapshot"]
        coverage, _ = _coverage(root / "data/analysis", report["screen"], now)
        row = coverage.get(task["symbol"])
        if not row or ("hurdles" in task["observation"] and "hurdles" not in row):
            row = dict(blocked=True, cap=0.0)
        return ledger.decide(folder, spec, report["cases"]["fit"], now, row)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action")
    parser.set_defaults(action="run", discover=False)
    commands.add_parser("run").add_argument("--discover", action="store_true")
    for action in ("open", "packet", "submit", "reveal", "decide", "observe"):
        sub = commands.add_parser(action)
        if action != "open":
            sub.add_argument("case")
        if action in {"packet", "submit"}:
            sub.add_argument("role", choices=ledger.ROLES)
        if action in {"open", "submit", "decide", "observe"}:
            sub.add_argument("input", type=Path)
    result = command(parser.parse_args(), ROOT, STATE, lambda: datetime.now(timezone.utc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
