"""Read-only thesis research. No writes, sizing or refresh."""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from scripts.analysis import (
    exit_pe_history,
    operating_leverage,
    shadow_baseline,
    valuation_snapshot,
)
from scripts.analysis.annual_plan import digest, require
from scripts.analysis.scenario_math import compute_scenario_metrics
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_freshness import eligibility, quote_deadline, recent
from scripts.utils import strict_json

ROOT = Path(__file__).resolve().parents[2]
CASES = ("low", "central", "high")
PERCENTAGES = ("cashTaxPct", "parentPct", "reinvestPct")
COMMENTARY = ("funding", "years2to3", "years4to5", "limitations")
CHALLENGE = ("expectation", "evidence", "counterevidence", "overlap", "falsifier")


def _read(path: Path) -> Row:
    data = strict_json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected object in {path.name}")
    return data


def _positive(value: Any) -> float:
    require(number(value) and value > 0, "Expected positive finite amount")
    return float(value)


def _text(row: Row, keys: tuple[str, ...]) -> None:
    for key in keys:
        require(isinstance(row[key], str) and row[key].strip(), f"Missing {key}")


def _stamp(value: str) -> datetime:
    t = datetime.fromisoformat(value)
    require(t.utcoffset() is not None, "Timestamp needs an offset")
    return t


def _sources(run: Path, manifest: Row, today: date) -> dict[str, str]:
    texts = {}
    for name, info in manifest["sources"].items():
        require(re.fullmatch(r"[\w.-]+\.txt", name), "Use a source basename")
        path = run / "sources" / name
        require(not path.is_symlink(), "Use a regular source copy")
        link = urlsplit(info["url"])
        require(link.scheme == "https" and link.hostname and link.path.strip("/"), "Need deep link")
        require(date.fromisoformat(info["date"]) <= today, "Future document")
        texts[name] = path.read_text(encoding="utf-8")
    require(texts, "No evidence")
    return texts


def _cite(ref: Row, sources: dict[str, str]) -> None:
    require(set(ref) == {"file", "quote"}, "Invalid citation fields")
    _text(ref, ("file", "quote"))
    quote = " ".join(ref["quote"].split())
    text = " ".join(sources.get(ref["file"], "").split())
    require(len(quote) >= 15 and quote in text, "Unmatched citation")


def _source_hashes(sources: dict[str, str]) -> Row:
    return {name: hashlib.sha256(text.encode()).hexdigest() for name, text in sources.items()}


def _demand_lock(run: Path, manifest: Row, sources: dict[str, str]) -> Row:
    raw = _read(run / "demand.json")
    require(
        set(raw) == {"symbol", "fiscalEnd", "salesM", "driver", "falsifier", "citation"},
        "Demand fields",
    )
    for key in ("symbol", "fiscalEnd"):
        require(raw[key] == manifest[key], f"Wrong demand {key}")
    _text(raw, ("driver", "falsifier"))
    _cite(raw["citation"], sources)
    return dict(
        salesM=_positive(raw["salesM"]), demandId=digest([manifest, _source_hashes(sources), raw])
    )


def demand(run: Path) -> Row:
    """Issue the central sales constraint without exposing controls or reading the cost path."""
    manifest = _read(run / "manifest.json")
    now = _stamp(manifest["asOf"])
    require(now.utcoffset() == timedelta(0), "Use UTC")
    return _demand_lock(run, manifest, _sources(run, manifest, now.date()))


def _forecast(raw: Row, manifest: Row, sources: dict[str, str], lock: Row | None) -> Row:
    require(
        set(raw) == {"symbol", "fiscalEnd", *CASES, *COMMENTARY, *PERCENTAGES}, "Forecast fields"
    )
    for field in ("symbol", "fiscalEnd"):
        require(raw[field] == manifest[field], f"Wrong {field}")
    _text(raw, COMMENTARY)
    for field in PERCENTAGES:
        require(number(raw[field]) and 0 <= raw[field] <= 100, f"Invalid {field}")
    levels = {}
    fields = ("marginPct",) if lock is None else operating_leverage.COSTS
    for key in CASES:
        case = raw[key]
        require(set(case) == {"salesM", *fields, "driver", "falsifier", "citation"}, "Case fields")
        _text(case, ("driver", "falsifier"))
        _cite(case["citation"], sources)
        if lock is not None:
            levels[key] = operating_leverage.operating_case(case)
            continue
        # Retain reproducibility of archived margin-only comparisons.
        margin = case["marginPct"]
        require(number(margin) and margin <= 100, "Invalid operating margin")
        profit = _positive(case["salesM"]) * margin / 100
        levels[key] = dict(**case, operatingProfitM=profit)
    if lock is not None:
        require(levels["central"]["salesM"] == lock["salesM"], "Changed central demand")
    amounts = [v["operatingProfitM"] for v in levels.values()]
    require(amounts[0] < amounts[1] < amounts[2], "Need distinct ordered profit estimates")
    return levels


def _street(cfg: Row, end: date, now: datetime) -> Row:
    """Compare only the same fiscal year and metric, without inferring Street operating profit."""
    data = cfg["market"].get("consensus") or {}
    stamp = data.get("asOf")
    success = cfg["refresh"]["lastSuccess"].get("consensus")
    if not stamp or stamp != success or not now - timedelta(days=7) <= _stamp(stamp) <= now:
        return {"gap": "Missing or stale consensus clock"}
    rows = [
        data[k] for k in ("fy0", "fy1") if (data.get(k) or {}).get("fiscalEnd") == end.isoformat()
    ]
    if len(rows) != 1:
        return {"gap": "No unique matching fiscal end"}
    row = rows[0]
    n = row.get("revAnalysts")
    if type(n) is not int or n < 2 or not number(row.get("revAvg")) or row["revAvg"] <= 0:
        return {"gap": "Missing comparable multi-analyst revenue"}
    return dict(
        asOf=stamp,
        salesM=row["revAvg"] / 1e6,
        analysts=n,
        epsContext={k: row.get(k) for k in ("vendorMethodology", "epsAvg", "analysts")},
    )


def _control(cfg: Row, end: date, now: datetime) -> Row:
    m = cfg["market"]
    trail = m["lookthrough"]
    require(m["currency"] == trail["currency"] == "USD", "Need comparable USD data")
    stop = date.fromisoformat(trail["periodEnd"])
    require(
        350 <= (stop - date.fromisoformat(trail["periodStart"])).days <= 378, "Need trailing year"
    )
    require(stop < date.fromisoformat(trail["filed"]) <= now.date(), "Invalid filing date")
    require(recent(trail["filed"], now.date(), 135), "Stale filing")
    require(cfg["refresh"]["filingThrough"] == trail["filed"], "Unmatched filing clock")
    years = (end - stop).days / 365.25
    growth = 1.05**years
    revenue = _positive(trail["revenue"])
    profit = trail["operatingIncome"]
    require(number(profit) and profit <= revenue, "Invalid operating income")
    return dict(
        filed=trail["filed"],
        through=trail["periodEnd"],
        annualGrowthPct=5,
        salesM=revenue * growth / 1e6,
        marginPct=100 * profit / revenue,
        operatingProfitM=profit * growth / 1e6,
        dilutedSharesM=_positive(trail["dilutedShares"]) / 1e6,
    )


def _publication(cfg: Row, now: datetime) -> None:
    require(eligibility(cfg, now).standard, "Unavailable standard valuation")
    require(_stamp(cfg["meta"]["asOf"]) <= now, "Future publication")
    observed = _stamp(cfg["refresh"]["observedAt"])
    updated = _stamp(cfg["market"]["marketDataUpdatedAt"])
    quote = _stamp(cfg["refresh"]["lastSuccess"]["quote"])
    success = _stamp(cfg["refresh"]["lastSuccess"]["price"])
    require(
        quote <= updated <= success == observed <= now and quote_deadline(quote.timestamp(), now),
        "Invalid quote clock",
    )
    prefs = cfg["model"]["preferences"]
    benchmark = prefs["benchmark"]["value"]
    require(number(benchmark) and benchmark > -1, "Missing financial benchmark")
    require(
        prefs["horizon"] == 5 and "price" not in prefs.get("overrides", {}),
        "Need standard five-year market basis",
    )


def compare(run: Path, root: Path) -> Row:
    return _compare(run, root, archived=False)


def _compare(run: Path, root: Path, *, archived: bool, legacy: bool = False) -> Row:
    manifest = _read(run / "manifest.json")
    symbol = manifest["symbol"]
    require(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", symbol), "Invalid ticker")
    now = _stamp(manifest["asOf"])
    require(now.utcoffset() == timedelta(0), "Use UTC")
    end = date.fromisoformat(manifest["fiscalEnd"])
    require(180 <= (end - now.date()).days <= 550, "Need a fiscal target around one year out")
    sources = _sources(run, manifest, now.date())
    lock = None
    if not archived:
        lock = _demand_lock(run, manifest, sources)
        require(digest(_read(run / "sales-lock.json")) == digest(lock), "Frozen sales lock changed")
    raw = _read(run / "forecast.json")
    levels = _forecast(raw, manifest, sources, lock)
    folder = root / "data/analysis"
    cfg = _read(folder / f"{symbol}.json")
    published = valuation_snapshot.read_manifest(folder).get("tickers", {}).get(symbol, {})
    require(
        published.get("config") == valuation_snapshot.digest(cfg), "Frozen publication mismatch"
    )
    require(cfg["symbol"] == symbol, "Wrong published issuer")
    require(
        not (root / "data/analysis/events" / f"{symbol}.json").exists(),
        "Event plan requires separate review",
    )
    _publication(cfg, now)
    model = _control(cfg, end, now)
    street = _street(cfg, end, now)
    baseline = shadow_baseline.build(
        _read(run / "baseline.json"), manifest, now.date(), street, model["through"], legacy=legacy
    )
    baseline["marginPct"] = model["marginPct"]
    baseline["profitProxyM"] = baseline["salesM"] * model["marginPct"] / 100
    comparison = dict(
        baseline=baseline,
        manifest=manifest,
        forecast=raw,
        levels=levels,
        rule=model,
        street=street,
        sources=_source_hashes(sources),
        snapshotId=digest(cfg),
    )
    if lock is not None:
        comparison.update(
            salesLock=lock,
            demand=_read(run / "demand.json"),
            leverage=operating_leverage.leverage(levels, model["marginPct"]),
        )
    return dict(**comparison, comparisonId=digest(comparison))


def _review(run: Path, packet: Row) -> Row:
    row = _read(run / "challenge.json")
    tests = ("expansion", "contraction") if "leverage" in packet else ()
    require(
        set(row) == {"comparisonId", "citation", "nextCheck", "finding", *CHALLENGE, *tests},
        "Challenge fields",
    )
    require(row["comparisonId"] == packet["comparisonId"], "Wrong comparison")
    _text(row, CHALLENGE)
    today = _stamp(packet["manifest"]["asOf"]).date()
    require(date.fromisoformat(row["nextCheck"]) > today, "Need a future check date")
    sources = _sources(run, packet["manifest"], today)
    _cite(row["citation"], sources)
    for side in tests:
        test = row[side]
        require(set(test) == {"condition", "obstacle", "citation"}, "Margin test fields")
        _text(test, ("condition", "obstacle"))
        _cite(test["citation"], sources)
    if tests:
        require(
            row["expansion"]["condition"].strip() != row["contraction"]["condition"].strip(),
            "Need distinct margin tests",
        )
        require(
            date.fromisoformat(row["nextCheck"])
            <= date.fromisoformat(packet["baseline"]["issuerEnd"]),
            "Check after fiscal target",
        )
    require(row["finding"] in ("investigate", "no_edge", "unresolved"), "Unknown finding")
    if "gap" in packet["street"]:
        require(row["finding"] == "unresolved", "Cannot resolve missing Street evidence")
    return row


def _bridge(case: Row, packet: Row, benchmark: float) -> Row:
    """Compare levels once. The sales and margin decomposition is exact."""
    rule = packet["rule"]
    street = packet["street"].get("salesM")
    raw = packet["forecast"]
    gap = case["salesM"] - packet["baseline"]["salesM"]
    volume = gap * rule["marginPct"] / 100
    margin = case["salesM"] * (case["marginPct"] - rule["marginPct"]) / 100
    eps = (
        (volume + margin)
        * (1 - raw["cashTaxPct"] / 100)
        * raw["parentPct"]
        / 100
        / rule["dilutedSharesM"]
    )
    cash = eps * (1 - raw["reinvestPct"] / 100)
    start = _stamp(packet["manifest"]["asOf"]).date()
    term = (date.fromisoformat(raw["fiscalEnd"]) - start).days / 365.25
    return dict(
        salesVsStreetM=None if street is None else case["salesM"] - street,
        salesVsBaselineM=gap,
        salesVsRuleM=case["salesM"] - rule["salesM"],
        volumeProfitM=volume,
        marginProfitM=margin,
        operatingProfitDeltaM=volume + margin,
        operatingEpsDelta=eps,
        incrementalCashPerShare=cash,
        conditionalPv={
            str(n): sum(cash / (1 + benchmark) ** (term + j) for j in range(n)) for n in (1, 3, 5)
        },
    )


def _values(cfg: Row, root: Path) -> Row:
    metrics = compute_scenario_metrics(cfg)
    if metrics is None:
        raise ValueError("Cannot reconstruct published valuation")
    audit = exit_pe_history.audit(cfg, cfg["symbol"], root / "valuation/pe-history")
    require("cases" in audit, "Cannot reconstruct published exit cases")
    price = _positive(cfg["market"]["price"])
    prefs = cfg["model"]["preferences"]
    hurdle = _positive(prefs["targetCagr"])
    years = audit["years"]
    wealth = price * metrics[0]
    bear = audit["cases"]["bear"]
    adverse = bear["eps"] * bear["equityPe"] * (1 + audit["dividendRate"]) ** years
    return dict(
        quote=price,
        quoteAsOf=cfg["refresh"]["lastSuccess"]["quote"],
        marketDataUpdatedAt=cfg["market"]["marketDataUpdatedAt"],
        expectedTerminalWealth=wealth,
        benchmarkPV=audit["fair"],
        benchmark=audit["benchmark"],
        bearTerminalWealth=adverse,
        bearTotalReturn=adverse / price - 1,
        hurdle=hurdle,
        hurdleEntry=wealth / (1 + hurdle) ** years,
        researchHold=prefs.get("researchHold"),
        issues=cfg["refresh"]["issues"],
        exitPeAudit=audit,
    )


def _calendar(run: Path, packet: Row) -> Row:
    """Require a cited, same-month bridge for a vendor month-end label."""
    label = date.fromisoformat(packet["manifest"]["fiscalEnd"])
    path = run / "calendar.json"
    if not path.exists():
        return dict(issuerEnd=label.isoformat())
    bridge = _read(path)
    require(bridge["comparisonId"] == packet["comparisonId"], "Wrong calendar comparison")
    end = date.fromisoformat(bridge["issuerEnd"])
    require(
        (label + timedelta(days=1)).day == 1 and 0 < (label - end).days < 7,
        "Need final weekday in the same fiscal month",
    )
    ref = bridge["citation"]
    name = ref["file"]
    require(name in packet["sources"], "Unknown calendar source")
    source = (run / "sources" / name).read_text(encoding="utf-8")
    require(
        hashlib.sha256(source.encode()).hexdigest() == packet["sources"][name],
        "Changed calendar source",
    )
    _cite(ref, {name: source})
    policy = (
        f"ending on the last {calendar.day_name[end.weekday()]} in {calendar.month_name[end.month]}"
    )
    require(policy in " ".join(ref["quote"].split()), "Unverified reporting calendar")
    return dict(issuerEnd=end.isoformat(), vendorLabel=label.isoformat(), citation=ref)


def _settlement_period(run: Path, packet: Row) -> Row:
    calendar_row = _calendar(run, packet)
    if "baseline" in packet:
        require(
            calendar_row["issuerEnd"] == packet["baseline"]["issuerEnd"],
            "Baseline calendar mismatch",
        )
    return calendar_row


def report(run: Path, root: Path) -> Row:
    packet = _read(run / "comparison.json")
    rebuilt = _compare(
        run,
        root,
        archived="salesLock" not in packet,
        legacy="blendVersion" not in packet.get("baseline", {}),
    )
    require(digest(packet) == digest(rebuilt), "Frozen comparison changed")
    review = _review(run, packet)
    cfg = _read(root / "data/analysis" / (packet["manifest"]["symbol"] + ".json"))
    require(digest(cfg) == packet["snapshotId"], "Published snapshot changed")
    reference = _values(cfg, root)
    return dict(
        mode="shadow",
        status="investor_decision_required",
        comparison=packet,
        calendar=_settlement_period(run, packet),
        challenge=review,
        published=reference,
        sensitivities={
            k: _bridge(v, packet, reference["benchmark"]) for k, v in packet["levels"].items()
        },
    )


def score(run: Path) -> Row:
    """Settle a sealed fiscal forecast without consulting a newer market snapshot."""
    packet = _read(run / "comparison.json")
    expected = packet.pop("comparisonId")
    require(digest(packet) == expected, "Changed comparison")
    actual = _read(run / "actual.json")
    period = _settlement_period(run, dict(**packet, comparisonId=expected))
    require(actual["symbol"] == packet["manifest"]["symbol"], "Actual symbol mismatch")
    require(actual["fiscalEnd"] == period["issuerEnd"], "Actual fiscalEnd mismatch")
    require(actual["basis"] == "USD millions GAAP", "Check first reported GAAP amounts")
    end = date.fromisoformat(actual["fiscalEnd"])
    require(
        end < date.fromisoformat(actual["filed"]) <= date.fromisoformat(actual["asOf"]),
        "Invalid actual clock",
    )
    require(
        actual["source"].startswith("https://")
        and urlsplit(actual["source"]).hostname
        and urlsplit(actual["source"]).path.strip("/"),
        "Need actual source",
    )
    sales = _positive(actual["salesM"])
    profit = actual["operatingProfitM"]
    require(number(profit) and profit <= sales, "Invalid actual profit")
    controls = {
        "analyst": packet["levels"]["central"],
        "rule": packet["rule"],
        "street": packet["street"],
    }
    if "baseline" in packet:
        controls["baseline"] = packet["baseline"]
        if "equalSalesM" in packet["baseline"]:
            controls["equal"] = dict(salesM=packet["baseline"]["equalSalesM"])
        for model, value in packet["baseline"]["models"].items():
            if model != "street":
                controls[model] = dict(salesM=value)
    errors: dict[str, Row] = {}
    for name, row in controls.items():
        errors[name] = {}
        for key in ("salesM", "operatingProfitM"):
            if key in row:
                delta = row[key] - actual[key]
                errors[name][key] = dict(signed=delta, absolute=abs(delta))
    return dict(
        comparisonId=expected,
        actual=actual,
        calendar=period,
        errors=errors,
        operating=operating_leverage.settle(
            controls["analyst"], packet["rule"]["marginPct"], sales, profit
        ),
        below=profit < packet["levels"]["low"]["operatingProfitM"],
        above=profit > packet["levels"]["high"]["operatingProfitM"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("demand", "compare", "report", "score"))
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    try:
        if args.stage in ("demand", "score"):
            result = (score if args.stage == "score" else demand)(args.run)
        else:
            result = (compare if args.stage == "compare" else report)(args.run, ROOT)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
