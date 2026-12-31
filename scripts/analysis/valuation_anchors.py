"""Independent five-year cash-flow benchmarks for private thesis review."""

import argparse
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median
from urllib.parse import urlparse

from scripts.analysis import (
    eps_gaap,
    eps_growth,
    eps_reinvestment,
    eps_shadow,
    exit_expansion,
    exit_growth,
    exit_pe_policy,
    parameter_scores,
    scenario_research,
)
from scripts.analysis import research_challenge as challenge
from scripts.analysis.belief_gap import resolve_scenario_eps_at_time
from scripts.analysis.operating_parameters import (
    balance_cash,
    comparison_eps,
    matched_exit,
    parameter_bridge,
)
from scripts.analysis.research_evidence import source_ok as _source_ok
from scripts.analysis.research_evidence import text as _text
from scripts.analysis.valuation_attribution import includes_tax
from scripts.analysis.valuation_consensus import (
    Row,
    number,
    public_annual,
    public_forecast,
    read_export,
    revenue_proxy,
    validate_export,
)
from scripts.analysis.valuation_inputs import compose
from scripts.analysis.valuation_scorecard import freeze, registration_blends, score_archive


def dcf(cash: list[float], required: float, perpetual: float) -> float | None:
    """Equity proxy using annual OCF less capex per share and flat net borrowing."""
    if len(cash) != 5 or not all(map(number, [*cash, required, perpetual])):
        raise ValueError("expected five annual cash flows and finite rates")
    if not -1 < perpetual < required or required <= 0:
        raise ValueError("required equity return must exceed perpetual growth and zero")
    if cash[-1] <= 0:
        return None
    terminal = cash[-1] * (1 + perpetual) / (required - perpetual)
    return (
        sum(c / (1 + required) ** t for t, c in enumerate(cash, 1)) + terminal / (1 + required) ** 5
    )


def reverse_dcf(price: float, start: float, required: float, perpetual: float) -> float | None:
    """Constant per-share growth implied by the price within [-95%, 200%]."""
    if not all(number(v) and v > 0 for v in (price, start)):
        return None

    def value(rate: float) -> float:
        result = dcf([start * (1 + rate) ** t for t in range(1, 6)], required, perpetual)
        assert result is not None
        return result

    low, high = -0.95, 2.0
    if not value(low) <= price <= value(high):
        return None
    for _ in range(70):
        mid = (low + high) / 2
        if value(mid) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def _window(statements: list[Row], today: date) -> list[Row]:
    history: list[Row] = []
    for row in reversed(statements):
        if date.fromisoformat(row["filed"]) > today:
            continue
        if (
            history
            and (date.fromisoformat(history[-1]["start"]) - date.fromisoformat(row["end"])).days
            != 1
        ):
            break
        if any(not number(row.get(field)) or row[field] <= 0 for field in ("shares", "revenue")):
            raise ValueError("invalid filing units")
        if history and (
            includes_tax(row) != includes_tax(history[-1])
            or not 2 / 3 <= history[-1]["shares"] / row["shares"] <= 1.5
        ):
            break
        history.append(row)
        if len(history) == 6 or row.get("comparativeMismatch"):
            break
    if not history or (today - date.fromisoformat(history[0]["filed"])).days > 400:
        raise ValueError("no recent filing")
    return history


def historical(
    statements: list[Row],
    today: date,
    industry: Row | None = None,
    *,
    neutral_dilution: bool = False,
) -> Row:
    """Estimate annual economics from up to six consecutive first filings."""
    history = _window(statements, today)
    latest = history[0]
    drivers: dict[str, list[float]] = {"growth": [], "dilution": [], "margin": [], "cashMargin": []}
    for newer, older in zip(history, history[1:], strict=False):
        for field, target in (("revenue", "growth"), ("shares", "dilution")):
            drivers[target].append(newer[field] / older[field] - 1)
    for key in ("margin", "cashMargin"):
        drivers[key] = [r[key] for r in history if number(r.get(key))]
    assumptions = {}
    fallback = []
    for key, samples in drivers.items():
        if neutral_dilution and key == "dilution" and len(samples) < 2:
            assumptions[key] = 0.0
        elif len(samples) < 2 and industry and number(industry.get(key)) and industry.get("source"):
            assumptions[key] = industry[key]
            fallback.append(key)
        elif samples:
            assumptions[key] = median(samples)
        else:
            raise ValueError(f"missing historical or industry {key}")
    if min(assumptions["growth"], assumptions["dilution"]) <= -1:
        raise ValueError("invalid historical growth")
    path = []
    for t in range(1, 6):
        revenue = latest["revenue"] * (1 + assumptions["growth"]) ** t
        shares = latest["shares"] * (1 + assumptions["dilution"]) ** t
        path.append(
            dict(
                revenue=revenue,
                shares=shares,
                eps=revenue * assumptions["margin"] / shares,
                fcf=revenue * assumptions["cashMargin"],
            )
        )
    return dict(
        assumptions=assumptions,
        path=path,
        industryFields=fallback,
        limitedHistory=min(map(len, drivers.values())) < 3,
        base=latest,
    )


def cash_value(path: list[Row], required: float, perpetual: float) -> float | None:
    return dcf([row["fcf"] / row["shares"] for row in path], required, perpetual)


def analyst_path(feed: Row, history: list[Row]) -> list[Row]:
    """Use the independent share path for all analyst cash-flow projections."""
    return [
        dict(shares=h["shares"], **{k: v["mean"] for k, v in period.items() if v["analysts"] >= 5})
        for period, h in zip(feed["periods"].values(), history, strict=True)
    ]


def _validate_calendar(
    ends: list[str], base: Row, today: date, transition: Row | None = None
) -> None:
    dates = [date.fromisoformat(x) for x in [base["end"], *ends]]
    if transition is not None:
        stub = date.fromisoformat(transition["end"])
        link = urlparse(transition["source"])
        if not (
            dates[0] < stub <= today
            and (stub - dates[0]).days < 350
            and date.fromisoformat(transition["filed"]) <= today
            and date.fromisoformat(transition["filed"]) >= stub
            and link.scheme == "https"
            and link.hostname
            and link.path.strip("/")
            and transition["locator"].strip()
        ):
            raise ValueError("invalid fiscal transition")
        dates[0] = stub
    if (
        len(ends) != 5
        or not dates[0] <= today < dates[1]
        or any(not 350 <= (b - a).days <= 380 for a, b in zip(dates, dates[1:], strict=False))
    ):
        raise ValueError("expected next five fiscal ends from latest annual filing")


def financial(config: Row, settings: Row) -> bool:
    return (
        settings.get("financial") is True
        or str(settings.get("sector", config.get("sector", ""))).casefold()
        in {"finance", "financial", "financials", "financial services", "reit"}
        or str(settings.get("sic")) == "6798"
    )


def exit_growth_context(
    config: Row, annual: list[Row], today: date, settings: Row | None = None
) -> Row:
    """Use the same contiguous, first-filed accounts as the underwriting model."""

    try:
        rows = _window(annual, today)[::-1]
        steps = min(3, len(rows) - 1)
        if not steps:
            return {}
        last = rows[-1]
        sales = (last["revenue"] / rows[-steps - 1]["revenue"]) ** (1 / steps) - 1
        inputs: Row = dict(filed=last["filed"], salesYears=steps, salesGrowth=sales)
        if not financial(config, settings or {}):
            funding = eps_reinvestment._funding(rows, last["end"])
            if funding:
                inputs["capacity"] = funding["capacity"]
        return inputs
    except (KeyError, ValueError, TypeError, ArithmeticError):
        return {}


def prepare(
    config: Row,
    settings: Row,
    statements: list[Row],
    today: date,
    feed: Row | None = None,
    public: Row | None = None,
    annual: Row | None = None,
    *,
    gaap: Row | None = None,
    prices: Row | None = None,
) -> Row:
    market = config["market"]
    symbol = config["symbol"]
    if market["currency"] != "USD" or settings["basis"] != "USD per listed share; USD totals":
        raise ValueError("require converted USD filings on listed share basis")
    if not settings.get("source"):
        raise ValueError("missing input provenance")
    required, perpetual = settings["required"], settings["perpetual"]
    industry = settings.get("industry")
    history = historical(statements, today, industry, neutral_dilution=settings.get("version") == 2)
    base = history["base"]
    ends = settings["ends"]
    _validate_calendar(ends, base, today, settings.get("transition"))
    paths = {"history": history["path"]}
    issues = []
    proxy = revenue_proxy(market.get("consensus") or {}, history)
    if proxy:
        paths["modeledFromYahooSales"] = proxy
    if annual:
        paths["publicAnnual"] = [
            dict(values, shares=h["shares"])
            for values, h in zip(annual["rows"], paths["history"], strict=True)
        ]
        issues.append("public fiscal labels only, analyst count and vintage unknown")
    if public and public.get("error"):
        issues.append(public["error"])
    consensus = None
    if feed is not None:
        consensus = validate_export(feed, symbol, "USD", ends, today)
        paths["consensus"] = analyst_path(consensus, paths["history"])
        issues.extend(consensus["issues"])
    else:
        issues.append("no verified analyst export")
    if history["limitedHistory"]:
        issues.append("limited filing history")
    if "consensus" not in paths or any("fcf" not in x for x in paths["consensus"]):
        issues.append("incomplete five-year FCF coverage")
    values = {
        k: cash_value(path, required, perpetual)
        for k, path in paths.items()
        if all("fcf" in row for row in path)
    }
    price = market["price"]
    if (
        not number(price)
        or price <= 0
        or not 0 <= (today - date.fromisoformat(market["marketDataUpdatedAt"][:10])).days <= 7
    ):
        raise ValueError("invalid or stale price")
    start = (
        base["cashMargin"] * base["revenue"] / base["shares"]
        if number(base.get("cashMargin"))
        else None
    )
    for end, bridge in settings.get("epsToGaap", {}).items():
        if (
            end not in ends[:2]
            or not isinstance(bridge, dict)
            or not _source_ok(bridge, today)
            or not _text(bridge.get("reason"), 6)
            or not number(bridge.get("adjustment"))
            or not eps_shadow.reconciles(bridge, bridge["adjustment"])
        ):
            raise ValueError("invalid normalized EPS reconciliation")
    window = _window(statements, today)[::-1]
    quotes = eps_shadow.benchmarks(
        symbol, market, consensus, settings, today, gaap=gaap, filings=window
    )
    base_exit = exit_pe_policy.reference(config, prices or {}, today)
    return dict(
        epsGrowth=eps_growth.policy(
            quotes,
            window,
            financial=financial(config, settings),
        ),
        baseExit=base_exit,
        exitRange=exit_pe_policy.range_review(config, base_exit),
        exitGrowthContext=exit_growth_context(config, statements, today, settings),
        scenarioControls=scenario_research.controls(config, settings, today),
        epsBenchmarks=quotes,
        symbol=symbol,
        observed=today.isoformat(),
        ends=ends,
        settings=settings,
        history=history,
        paths=paths,
        consensus=consensus,
        public=public,
        annual=annual,
        fiveYearMeanFcf={k: sum(y["fcf"] for y in paths[k]) / 5 for k in values},
        values=values,
        price=price,
        priceAsOf=market["marketDataUpdatedAt"],
        impliedGrowth=reverse_dcf(price, start, required, perpetual) if start is not None else None,
        historicalPe=(market.get("historicalMultiples") or {}).get("peMedian"),
        issues=issues,
        uncertainty="elevated" if issues else "standard",
    )


def _agent_year(row: Row) -> Row:
    fields = ("revenue", "shares", "netMargin", "operatingMargin", "ocf", "capex", "epsBridge")
    if (
        not all(number(row.get(k)) for k in fields)
        or min(row["shares"], row["revenue"]) <= 0
        or row["capex"] < 0
    ):
        raise ValueError("invalid agent operating drivers")
    eps = row["revenue"] * row["netMargin"] / row["shares"]
    return dict(row, eps=eps, modelEps=eps + row["epsBridge"], fcf=row["ocf"] - row["capex"])


def _gap(
    gaps: Row, key: str, value: float, anchor: float, tolerance: float, absolute: bool = False
) -> None:
    delta = value - anchor
    if abs(delta) > (tolerance if absolute else tolerance * abs(anchor)):
        gaps[key] = dict(agent=value, anchor=anchor, delta=delta)


def _compare(path: list[Row], controls: Row, gaps: Row) -> None:
    for label, control in controls.items():
        for year, (row, ref) in enumerate(zip(path, control, strict=True), 1):
            for k in ("revenue", "eps", "fcf", "capex", "ocf", "operatingMargin"):
                if k in ref:
                    margin = k == "operatingMargin"
                    _gap(
                        gaps, f"{label}.{year}.{k}", row[k], ref[k], 0.05 if margin else 0.2, margin
                    )
            if ref.get("revenue", 0) > 0 and "fcf" in ref:
                _gap(
                    gaps,
                    f"{label}.{year}.cashMargin",
                    row["fcf"] / row["revenue"],
                    ref["fcf"] / ref["revenue"],
                    0.05,
                    True,
                )


def _scenario_checks(
    config: Row, path: list[Row], gaps: Row, times: list[float] | None = None
) -> Row:
    prefs = config["model"]["preferences"]
    horizon = prefs.get("horizon", 5)
    eps = prefs.get("overrides", {}).get("eps", config["market"].get("eps"))
    scenarios = {s["id"]: s for s in config["scenarios"]}
    base = scenarios["base"]
    required = times[-1] if times else 5
    if not number(eps) or eps <= 0 or horizon + 1e-6 < required:
        raise ValueError(
            "reconciliation requires positive EPS and coverage through the fifth fiscal close"
        )
    for t, row in enumerate(path, 1):
        age = times[t - 1] if times else t
        model = resolve_scenario_eps_at_time(eps, base["growth"], age, horizon)
        if model is None:
            raise ValueError("invalid scenario EPS")
        model /= (1 + prefs.get("dilutionRate", 0)) ** age
        _gap(gaps, f"scenario.{t}.eps", row["modelEps"], model, 0.05)
        if row["epsBridge"]:
            gaps[f"bridge.{t}"] = row["epsBridge"]
    return dict(
        scenarios=scenarios, eps=eps, horizon=horizon, dilution=prefs.get("dilutionRate", 0)
    )


def audit(reference: Row, config: Row, proposal: Row) -> Row:
    if (
        config["symbol"] != reference["symbol"]
        or proposal["ends"] != reference["ends"]
        or len(proposal["path"]) != 5
    ):
        raise ValueError("unmatched forecast")
    path = [_agent_year(r) for r in proposal["path"]]
    gaps: Row = {
        "probabilities": "outside-view base rates",
        "rates": "equity return and perpetual growth",
    }
    times = None
    if "underwriting" in proposal and proposal["underwriting"]["version"] != reference[
        "settings"
    ].get("version", 1):
        raise ValueError("prepare with matching version")
    if proposal.get("underwriting", {}).get("version") == 2:
        times = [
            (date.fromisoformat(e) - date.fromisoformat(reference["observed"])).days / 365.2425
            for e in reference["ends"]
        ]
    prefs = config["model"]["preferences"]
    if prefs.get("fiscalEnds"):
        ends = prefs["fiscalEnds"]
        if ends[:5] != reference["ends"]:
            raise ValueError("live and reference fiscal ends differ")
        duration = (
            date.fromisoformat(ends[-1]) - date.fromisoformat(reference["observed"])
        ).days / 365.2425
        if abs(duration - prefs["horizon"]) > 0.03:
            raise ValueError("live horizon misses fiscal exit")
        times = [prefs["horizon"] - len(ends) + i for i in range(1, 6)]
    snapshot = _scenario_checks(config, path, gaps, times)
    settings = reference["settings"]
    controls = scenario_research.controls(
        config, settings, date.fromisoformat(reference["observed"])
    )
    if controls != reference.get("scenarioControls", {}):
        raise ValueError("scenario controls changed since preparation")
    agent = cash_value(path, settings["required"], settings["perpetual"])
    _compare(path, reference["paths"], gaps)
    if reference["public"]:
        public = [reference["public"]["periods"].get(e, {}) for e in reference["ends"]]
        _compare(path, {"indicative": public}, gaps)
    for key, value in reference["values"].items():
        if agent is None or value is None:
            gaps[f"{key}.value"] = "nonpositive terminal cash flow"
        else:
            _gap(gaps, f"{key}.value", agent, value, 0.2)
    pe = snapshot["scenarios"]["base"]["valuation"]["exitPe"]
    anchors = {"peers": settings.get("peerPe")}
    if not controls:
        anchors["history"] = reference["historicalPe"]
    for name, anchor in anchors.items():
        if number(anchor) and anchor > 0:
            _gap(gaps, f"{name}.exitPe", pe, anchor, 0.2)
        else:
            gaps[f"{name}.exitPe"] = "missing multiple anchor"
    start = reference["history"]["base"]
    if reference["impliedGrowth"] is not None and path[-1]["fcf"] > 0:
        first = start["revenue"] * start["cashMargin"] / start["shares"]
        growth = ((path[-1]["fcf"] / path[-1]["shares"]) / first) ** 0.2 - 1
        _gap(gaps, "market.growth", growth, reference["impliedGrowth"], 0.05, True)
    elif not number(start.get("cashMargin")) or start["cashMargin"] <= 0:
        gaps["market.growth"] = "no positive starting cash flow"
    elif reference["impliedGrowth"] is None:
        gaps["market.growth"] = "price outside reverse DCF bracket"
    else:
        gaps["market.growth"] = "no positive terminal cash flow"
    if reference["issues"]:
        gaps["coverage"] = reference["issues"]
    comparisons = eps_shadow.compare(reference, path, gaps)
    result = dict(
        reference,
        paths=dict(reference["paths"], agent=path),
        snapshot=snapshot,
        epsComparison=comparisons,
        growthComparison=eps_growth.comparisons(reference, path),
        epsPolicy=eps_shadow.base_plan(reference, path, comparisons),
        values=dict(reference["values"], agent=agent),
        requiresEvidence=gaps,
    )
    if "underwriting" in proposal:
        from scripts.analysis.underwriting_review import register

        record = register(reference, config, proposal)
        result["underwriting"] = record
        if controls:
            scenario_research.reconcile_basis(result)
        horizon = snapshot["horizon"]
        if times and horizon < 5:
            gaps["shadow.horizon"] = "reconcile live horizon to the nearest dated operating exit"
        exit_row = matched_exit(record, horizon, prefs.get("fiscalEnds"))
        exit_cases = exit_row.get("cases", {})
        credited_cash = balance_cash(config, horizon)
        duration = float(exit_row["elapsedYears"]) if "elapsedYears" in exit_row else horizon
        loss = record["plan"].get("totalLossProbability", 0)
        if loss:
            gaps["shadow.totalLossProbability"] = "no standalone live wipeout state"
        for case, assumptions in record["plan"]["cases"].items():
            live = snapshot["scenarios"].get(case, {})
            if case not in exit_cases or not number(live.get("prob")):
                gaps[f"shadow.{case}"] = "missing comparable live scenario or horizon"
                continue
            _gap(
                gaps,
                f"shadow.{case}.prob",
                (1 - loss) * assumptions["prob"],
                live["prob"],
                0.001,
                True,
            )
            shadow = exit_cases[case]
            annual = record["valuation"]["annual"][case]
            sale = annual[shadow["exitYear"] - record["plan"]["baseYear"] - 1]
            comparable = comparison_eps(sale)
            pe = (shadow["equity"] - credited_cash) / comparable if comparable > 0 else None
            key = f"shadow.{case}.exitPe"
            valuation = live["valuation"]
            eps = resolve_scenario_eps_at_time(
                snapshot["eps"],
                live["growth"],
                horizon if prefs.get("fiscalEnds") else duration,
                horizon,
            )
            if eps is None:
                raise ValueError("invalid live exit EPS")
            if "exitCashPerShare" in valuation:
                _gap(
                    gaps, f"shadow.{case}.cash", shadow["cash"], valuation["exitCashPerShare"], 0.05
                )
                _gap(
                    gaps,
                    f"shadow.{case}.operations",
                    shadow["equity"] - shadow["cash"],
                    eps * valuation["exitPe"] / (1 + snapshot["dilution"]) ** duration,
                    0.05,
                )
            elif pe is None:
                gaps[key] = "nonpositive EPS: reconcile remaining cash flows"
            else:
                _gap(gaps, key, pe, valuation["exitPe"], 0.05)
            _gap(
                gaps,
                f"shadow.{case}.eps",
                comparable,
                eps / (1 + snapshot["dilution"]) ** duration,
                0.05,
            )
    if controls:
        result["scenarioResearch"] = scenario_research.worksheet(result)
    default = reference.get("baseExit", {})
    if "defaultPe" in default:
        if default["years"] != snapshot["horizon"]:
            raise ValueError("base exit horizon changed since preparation")
        exit_case = gaps.get("case.base.exit", {})
        selected = exit_case.get(
            "reportedEquityPe", snapshot["scenarios"]["base"]["valuation"]["exitPe"]
        )
        if not number(selected) or selected <= 0:
            raise ValueError("base exit requires positive comparable earnings")
        expansion = (
            exit_expansion.compare(default, exit_case["reportedExitEps"], selected)
            if exit_case
            else exit_expansion.screen(config, default, selected)
        )
        result["jointExpansion"] = expansion
        if expansion.get("selectedFlag"):
            gaps["jointExpansion"] = expansion
        if round(selected, 6) != default["defaultPe"]:
            gaps["baseExit"] = dict(
                defaultPe=default["defaultPe"],
                selectedPe=selected,
                turns=selected - default["defaultPe"],
            )
        elif crossing := reference.get("exitRange", {}).get("crossing"):
            gaps["rangeCrossing"] = crossing
    return result


def _claim_amount(value: object) -> bool:
    try:
        return number(value)
    except OverflowError:
        return False


def _claim_ok(claim: Row, sources: set[int]) -> bool:
    index = claim.get("sourceIndex")
    if (
        type(index) is not int
        or index not in sources
        or claim.get("kind") not in ("guide", "indication", "ambition")
        or not all(_text(claim.get(k)) for k in ("period", "metric", "unit", "basis", "rationale"))
        or not _claim_amount(claim.get("stated"))
        or "modeled" not in claim
    ):
        return False
    if claim["modeled"] is None:
        return _text(claim.get("nonComparable"), 6)
    return _claim_amount(claim["modeled"]) and "nonComparable" not in claim


def _claim_gaps(claims: list[Row], sources: set[int]) -> list[str]:
    seen: set[str] = set()
    gaps: dict[str, None] = {}
    for i, claim in enumerate(claims):
        identity = claim.get("id")
        if not isinstance(identity, str) or not identity.strip():
            gaps[f"outlook.claim[{i}]"] = None
            continue
        identity = identity.strip()
        if identity in seen or not _claim_ok(claim, sources):
            gaps[f"outlook.claim.{identity}"] = None
        seen.add(identity)
    return list(gaps)


def outlook_gaps(evidence: Row, symbol: str, today: date) -> list[str]:
    """Identify missing or unsupported management claims in the private review."""
    if "outlook" not in evidence:
        return ["outlook"]
    item = evidence["outlook"]
    if not isinstance(item, dict):
        raise ValueError("expected an outlook object")
    sources = item.get("sources", [])
    claims = item.get("claims", [])
    for rows in (sources, claims):
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError("outlook sources and claims must be arrays of objects")
    if item.get("symbol") != symbol:
        return ["outlook.symbol"]
    if item.get("asOf") != today.isoformat():
        return ["outlook.asOf"]

    if not sources:
        return ["outlook.sources"]
    valid = {i for i, source in enumerate(sources) if _source_ok(source, today)}
    gaps = [f"outlook.source.{i}" for i in range(len(sources)) if i not in valid]
    if "claims" not in item:
        gaps.append("outlook.claims")
    elif claims:
        gaps.extend(_claim_gaps(claims, valid))
        if "noGuidanceReason" in item:
            gaps.append("outlook.noGuidanceReason")
    elif not _text(item.get("noGuidanceReason"), 6):
        gaps.append("outlook.noGuidanceReason")
    return gaps


def review(record: Row, evidence: Row, today: date) -> list[str]:
    """Require a dated, attributable explanation for each individual departure."""
    unresolved = list(record.get("scenarioResearch", {}).get("holds", []))
    unresolved.extend(
        f"epsTarget.{r['horizon']}"
        for r in record["epsPolicy"][2:]
        if r["source"] in ("bounded", "reinvestment") and r["requiredOverride"]
    )
    residuals = {
        f"parameters.{name}": row["residual"]
        for name, row in parameter_bridge(record).items()
        if "residual" in row and (row["residual"] or row["unmatched"])
    }
    targets = {f"epsBenchmark.{r['horizon']}": r for r in record["epsPolicy"][:2]}
    for key in (*record["requiresEvidence"], *residuals):
        item = evidence.get(key, {})
        if not isinstance(item, dict):
            raise ValueError(f"expected an evidence object for {key}")
        if (
            not _source_ok(item, today)
            or not _text(item.get("reason"), 6)
            or (
                key in targets
                and not eps_shadow.justified(
                    item, record["requiresEvidence"][key], targets[key], today
                )
            )
            or (
                key == "baseExit"
                and not exit_pe_policy.justified(
                    item,
                    record["baseExit"]["defaultPe"],
                    record["requiresEvidence"][key]["selectedPe"],
                    today,
                )
            )
            or (
                key == "jointExpansion"
                and not exit_expansion.supported(item, record["requiresEvidence"][key], today)
            )
            or (
                key == "rangeCrossing"
                and (
                    item.get("crossing") != record["requiresEvidence"][key]
                    or not _text(item.get("falsifier"), 6)
                )
            )
            or (key in residuals and item.get("residual") != residuals[key])
            or (
                key.startswith("case.")
                and not scenario_research.justified(item, record["requiresEvidence"][key])
            )
        ):
            unresolved.append(key)
    return unresolved + outlook_gaps(evidence, record["symbol"], today)


def _read(path: Path) -> Row:
    return read_export(str(path))


def _run(args: argparse.Namespace, root: Path, today: date) -> Row:
    archive = Path(args.archive)
    if args.action == "rank":
        return {"questions": challenge.brief(_read(Path(args.input))["underwriting"])}
    if args.action == "score":
        issuers = _read(Path(args.drivers))["issuers"]
        return dict(
            score_archive(archive, issuers, today, by_agent=True),
            epsShadow=eps_shadow.advance(archive, issuers, today),
            parameterScores=parameter_scores.advance(root, archive, issuers, today),
        )
    if not args.symbol or not re.fullmatch("[A-Z][A-Z0-9.-]*", args.symbol):
        raise ValueError("supply a listed ticker")
    symbol = args.symbol
    ticker = root / "data" / "analysis" / f"{symbol}.json"
    config = _read(ticker)
    run = archive / symbol / today.isoformat()
    ref = run / "reference.json"
    forecast = run / "forecast.json"
    if args.action == "prepare":
        settings = _read(Path(args.input))
        drivers = _read(Path(args.drivers))
        issuers = drivers["issuers"]
        statements = issuers[symbol]["statements"]
        gaap = drivers.get("gaapConsensus", {}).get(symbol)
        if gaap is None and today == datetime.now(timezone.utc).date():
            gaap = eps_gaap.capture(symbol)
        export = read_export(args.feed) if args.feed else None
        try:
            visible = public_forecast(symbol, settings["ends"], today) if args.public else None
        except (OSError, ValueError, IndexError, KeyError):
            visible = {"periods": {}, "error": "public quote unavailable"}
        annual = public_annual(archive, symbol, settings["ends"], today)
        prices = ticker.with_suffix(".history.json")
        reference = prepare(
            config,
            settings,
            statements,
            today,
            export,
            visible,
            annual,
            gaap=gaap,
            prices=_read(prices) if prices.is_file() else None,
        )
        reference["epsResiduals"] = eps_shadow.residuals(archive, symbol, today)
        reference["calibration"] = score_archive(archive, issuers, today)
        freeze(ref, reference)
        return {"prepared": symbol}
    if args.action == "register":
        proposal = _read(Path(args.input))
        if "underwriting" in proposal:
            plan = proposal["underwriting"]
            challenge.questions(plan, {plan["author"]})
        result = audit(_read(ref), config, proposal)
        result["paths"].update(registration_blends(result))
        freeze(forecast, result)
        return result
    original = _read(forecast)
    policy = original.get("epsGrowth", {})
    if "epsPolicy" not in original or not ("gap" in policy or "reinvestment" in policy):
        raise ValueError("legacy forecast lacks EPS policy, prepare a new blind registration")
    if args.action == "parameters":
        if "underwriting" not in original:
            raise ValueError("parameters require a registered operating plan")
        frozen = original["underwriting"]["frozenConfig"]
        market_changed = any(
            config["market"].get(field) != frozen["market"].get(field)
            for field in ("price", "marketDataUpdatedAt")
        )
        # Standalone fixtures can keep their authored sections in the ticker itself.
        config = compose(ticker, dict(frozen, model=config["model"], scenarios=config["scenarios"]))
    current = audit(_read(ref), config, _read(Path(args.input)))
    if any(
        original.get(k) != current.get(k)
        for k in (
            "epsBenchmarks",
            "epsGrowth",
            "epsResiduals",
            "ends",
            "history",
            "observed",
            "baseExit",
            "exitRange",
        )
    ):
        raise ValueError("changed EPS registration")
    if ("underwriting" in original) != ("underwriting" in current):
        raise ValueError("inconsistent registration")
    if args.action == "parameters":
        return dict(
            registeredMarketAsOf=original["priceAsOf"],
            marketChanged=market_changed,
            independent=parameter_bridge(original),
            reviewed=parameter_bridge(current),
            baseExit=current.get("baseExit"),
            jointExpansion=current.get("jointExpansion"),
            postExitGrowth=exit_growth.report(
                config,
                date.fromisoformat(current["observed"]),
                current.get("exitRange", {}),
                current.get("exitGrowthContext", {}),
            ),
            exitRange=current.get("exitRange"),
            baseExitOverride=current["requiresEvidence"].get("baseExit"),
            scenarioControls=current.get("scenarioControls"),
            scenarioResearch=current.get("scenarioResearch"),
            caseEvidence={
                k: v for k, v in current["requiresEvidence"].items() if k.startswith("case.")
            },
            growthComparison=current["growthComparison"],
            epsComparison=current["epsComparison"],
            epsPolicy=current["epsPolicy"],
        )
    evidence = _read(Path(args.evidence))
    if (
        current.get("underwriting") != original.get("underwriting")
        or current["snapshot"] != original["snapshot"]
        or current["paths"]["agent"] != original["paths"]["agent"]
    ):
        current["requiresEvidence"]["revision"] = "change since blind registration"
    missing = review(current, evidence, today)
    if missing:
        return {"unresolved": missing}
    receipt = dict(original=original["values"], reviewed=current, evidence=evidence)
    if current.get("scenarioResearch"):
        receipt["parameterRun"] = parameter_scores.binding(original, current, evidence)
    freeze(run / "review.json", receipt)
    return {
        "reviewed": symbol,
        "values": current["values"],
        "epsComparison": current["epsComparison"],
        "epsPolicy": current["epsPolicy"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["prepare", "rank", "register", "parameters", "review", "score"]
    )
    parser.add_argument("--symbol")
    parser.add_argument("--input")
    parser.add_argument("--drivers")
    parser.add_argument("--feed")
    parser.add_argument("--public", action="store_true")
    parser.add_argument("--evidence")
    parser.add_argument("--archive", default=".agents/state/valuation_anchors")
    args = parser.parse_args()
    try:
        result = _run(args, Path(__file__).resolve().parents[2], datetime.now(timezone.utc).date())
    except (OSError, KeyError, ValueError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    if result.get("unresolved"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
