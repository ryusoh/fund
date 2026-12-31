"""Settle private parameter decisions on matched first filings without updating prices."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime
from pathlib import Path
from statistics import mean

from scripts.analysis import eps_shadow
from scripts.analysis.belief_gap import resolve_scenario_eps_at_time
from scripts.analysis.parameter_schema import VERSION, digest
from scripts.analysis.valuation_attribution import includes_tax
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.valuation_scorecard import freeze
from scripts.utils import strict_json
from scripts.utils.market_sessions import session_on_or_before


def binding(forecast: Row, current: Row, evidence: Row) -> Row:
    """Bind the score to both immutable vintages and the reviewed evidence."""
    if any(forecast.get(k) != current.get(k) for k in ("baseExit", "exitRange")) or any(
        forecast[k] != current[k]
        for k in (
            "observed",
            "symbol",
            "ends",
            "history",
            "epsBenchmarks",
            "settings",
            "scenarioControls",
        )
    ):
        raise ValueError("changed parameter registration inputs")
    calendar = None
    for record in (forecast, current):
        cases = record.get("scenarioResearch", {}).get("cases", {})
        if set(cases) != {"base", "bull", "bear"}:
            raise ValueError("new blind registration required for all three comparable cases")
        for case in cases.values():
            dates = [p["fiscalEnd"] for p in case["checkpoints"]]
            schedule = (dates, case["exitEnd"])
            if (
                (calendar is not None and calendar != schedule)
                or case["exitEnd"] not in dates
                or dates[: len(record["ends"])] != record["ends"]
            ):
                raise ValueError("changed fiscal scoring calendar")
            calendar = schedule
    return dict(version=VERSION, id=digest([VERSION, forecast, current, evidence]))


def reviews(archive: Path) -> Iterator[tuple[Path, Row, Row]]:
    for path in sorted(archive.glob("*/*/review.json")):
        run = path.parent
        review = strict_json.loads(path.read_text())
        if "parameterRun" not in review:
            continue
        blind = strict_json.loads((run / "forecast.json").read_text())
        current = review["reviewed"]
        if (
            run.name != current["observed"]
            or run.parent.name != current["symbol"]
            or binding(blind, current, review["evidence"]) != review["parameterRun"]
        ):
            raise ValueError("changed parameter registration")
        yield run, blind, review


def ends(record: Row) -> list[str]:
    base = record["scenarioResearch"]["cases"]["base"]
    return [row["fiscalEnd"] for row in base["checkpoints"] if row["fiscalEnd"] <= base["exitEnd"]]


def outstanding(root: Path) -> set[str]:
    return {
        review["reviewed"]["symbol"]
        for run, _, review in reviews(root)
        if any(not (run / f"parameters-{end}.json").exists() for end in ends(review["reviewed"]))
    }


def _error(field: str, unit: str, actual: float, **levels: float | None) -> Row:
    valid = {k: v for k, v in levels.items() if number(v)}
    return dict(
        field=field,
        unit=unit,
        actual=actual,
        estimates=valid,
        errors={k: v - actual for k, v in valid.items() if v is not None},
    )


def _drivers(record: Row, t: int) -> Row:
    y = record["scenarioResearch"]["cases"]["base"]["checkpoints"][t - 1]
    return dict(
        revenue=y["revenue"],
        shares=y["dilutedShares"],
        netMargin=y["netMargin"],
        operatingMargin=y["operatingMargin"],
        eps=y["reportedEps"],
    )


def _mechanical(blind: Row, t: int) -> Row:
    history = blind["history"]
    base, rates = history["base"], history["assumptions"]
    revenue = base["revenue"] * (1 + rates["growth"]) ** t
    shares = base["shares"] * (1 + rates["dilution"]) ** t
    return dict(
        revenue=revenue,
        shares=shares,
        netMargin=rates["margin"],
        operatingMargin=base.get("operatingMargin"),
        eps=revenue * rates["margin"] / shares,
    )


def _live(current: Row, t: int) -> tuple[float, float, float, float]:
    """Translate this vintage's live assumptions to reported EPS on its own bridge."""
    inputs = current["snapshot"]
    years = inputs["horizon"]
    growth = inputs["scenarios"]["base"]["growth"]
    point = current["scenarioResearch"]["cases"]["base"]["checkpoints"][t - 1]
    elapsed = float(t)
    prefs = current["underwriting"]["frozenConfig"]["model"]["preferences"]
    if prefs.get("fiscalEnds"):
        elapsed = years - len(ends(current)) + t
    elif current["underwriting"]["plan"]["version"] == 2:
        elapsed = (
            date.fromisoformat(point["fiscalEnd"]) - date.fromisoformat(current["observed"])
        ).days / 365.2425
    bridge = point["modelEps"] - point["reportedEps"]
    discount = (1 + inputs["dilution"]) ** elapsed
    live = resolve_scenario_eps_at_time(inputs["eps"], growth, elapsed, years)
    if live is None:
        raise ValueError("unusable frozen growth path")
    return live / discount - bridge, elapsed, discount, bridge


def _growth(
    blind: Row, current: Row, t: int, actual: float, consensus: float | None
) -> Iterator[Row]:
    """Compare the two frozen paths and isolate the effect of growth adjustments."""
    inputs = current["snapshot"]
    years = inputs["horizon"]
    growth = inputs["scenarios"]["base"]["growth"]
    decision = current["requiresEvidence"]["case.base.growth"]
    point = current["scenarioResearch"]["cases"]["base"]["checkpoints"][t - 1]
    reported, elapsed, discount, bridge = _live(current, t)
    yield _error(
        "liveEps",
        "USD/share",
        actual,
        reviewed=reported,
        blind=_live(blind, t)[0],
        operating=point["reportedEps"],
        mechanical=_mechanical(current, t)["eps"],
        consensus=consensus,
    )
    fields = (
        [f"eps.{point['fiscalEnd']}"] if "interimEps" in growth else list(decision["adjustments"])
    )
    for key in fields:
        if key not in decision["adjustments"]:
            continue
        values = {}
        prior = blind["requiresEvidence"]["case.base.growth"]["proposed"]
        for label, source in (
            ("reviewed", decision["proposed"]),
            ("mechanical", decision["calculated"]),
            ("blind", prior),
        ):
            if key not in source:
                continue
            level = source[key]
            if key.startswith("eps."):
                value = level
            else:
                value = resolve_scenario_eps_at_time(
                    inputs["eps"], growth | {key: level}, elapsed, years
                )
            if value is not None:
                values[label] = value / discount - bridge
        if (
            "mechanical" in values
            and "reviewed" in values
            and abs(values["mechanical"] - values["reviewed"]) > 1e-9
        ):
            yield _error("growth." + key, "USD/share", actual, consensus=consensus, **values)


def _annual(blind: Row, current: Row, t: int, target: Row) -> list[Row]:
    forecast, reviewed = _drivers(blind, t), _drivers(current, t)
    control = _mechanical(blind, t)
    quote = blind["epsBenchmarks"][t - 1] if t <= 2 else {}
    if quote and (quote["end"] != target["end"] or quote["horizon"] != t):
        raise ValueError("unmatched parameter benchmark")
    consensus = quote.get("benchmark") if "gap" not in quote else None
    rows = []
    for field, unit in (
        ("eps", "USD/share"),
        ("revenue", "USD"),
        ("shares", "shares"),
        ("netMargin", "fraction"),
        ("operatingMargin", "fraction"),
    ):
        actual = target.get("margin" if field == "netMargin" else field)
        if actual is None or not number(actual) or not number(reviewed[field]):
            continue
        rows.append(
            _error(
                field,
                unit,
                actual,
                blind=forecast[field],
                reviewed=reviewed[field],
                mechanical=control[field],
                consensus=consensus if field == "eps" else None,
            )
        )
        if field in ("revenue", "shares", "netMargin"):
            reset = reviewed | {field: control[field]}
            alternative = reset["revenue"] * reset["netMargin"] / reset["shares"]
            prior = reviewed | {field: forecast[field]}
            original = prior["revenue"] * prior["netMargin"] / prior["shares"]
            if abs(alternative - reviewed["eps"]) > 1e-9 or abs(original - reviewed["eps"]) > 1e-9:
                rows.append(
                    _error(
                        "epsImpact." + field,
                        "USD/share",
                        target["eps"],
                        mechanical=alternative,
                        blind=original,
                        reviewed=reviewed["eps"],
                        consensus=consensus,
                    )
                )
    return [*rows, *_growth(blind, current, t, target["eps"], consensus)]


def _close(root: Path, symbol: str, end: str, today: date) -> float | None:
    path = root / "data/analysis" / f"{symbol}.history.json"
    if not path.is_file():
        return None
    history = strict_json.loads(path.read_text())
    day = session_on_or_before(date.fromisoformat(end))
    if (
        history["symbol"] != symbol
        or history.get("priceBasis") != "rawClose"
        or history.get("priceBasisVerified") is not True
        or not day <= datetime.fromisoformat(history["asOf"]).date() <= today
    ):
        return None
    prices = [
        bar.get("c") for bar in history.get("daily", {}).get("bars", []) if bar.get("d") == str(day)
    ]
    if len(prices) != 1 or not number(prices[0]) or prices[0] <= 0:
        return None
    return float(prices[0])


def _probability(record: Row, actual: float, t: int) -> Row | None:
    rule = record["settings"]["baseRates"].get("outcomeRule")
    base = record["history"]["base"]["eps"]
    if not rule or base <= 0 or t != record["settings"]["baseRates"]["years"]:
        return None
    lower = base * (1 + rule["bearBelow"]) ** t
    upper = base * (1 + rule["bullAbove"]) ** t
    outcome = "bear" if actual < lower else "bull" if actual > upper else "base"
    decisions = {
        s: record["requiresEvidence"][f"case.{s}.probability"] for s in ("bear", "base", "bull")
    }
    losses = {}
    for name, key in (("mechanical", "calculated"), ("reviewed", "proposed")):
        losses[name] = sum((r[key]["prob"] - (s == outcome)) ** 2 for s, r in decisions.items())
    return dict(
        field="probability", unit="multiclass Brier", actual=outcome, estimates={}, errors=losses
    )


def _exit(
    root: Path, blind: Row, current: Row, target: Row, t: int, today: date, gaps: list[str]
) -> Iterator[Row]:
    if prob := _probability(current, target["eps"], t):
        prior = _probability(blind, target["eps"], t)
        if prior:
            prob["errors"]["blind"] = prior["errors"]["reviewed"]
        yield prob
    else:
        gaps.append("no preregistered outcome rule or positive starting EPS")
    price = _close(root, current["symbol"], target["end"], today)
    point = current["scenarioResearch"]["cases"]["base"]["checkpoints"][t - 1]
    decision = current["requiresEvidence"]["case.base.exit"]
    if price is None or min(target["eps"], point["reportedEps"]) <= 0:
        gaps.append("missing verified close or nonpositive reported EPS")
    else:
        yield _error(
            "valuation.exitPe",
            "multiple",
            price / target["eps"],
            mechanical=decision["fundamentalEquity"] / point["reportedEps"],
            reviewed=decision["reportedEquityPe"],
            blind=blind["requiresEvidence"]["case.base.exit"]["reportedEquityPe"],
            history=decision["historicalMedian"],
            baseExit=current.get("baseExit", {}).get("defaultPe"),
        )


def _settle(
    run: Path, blind: Row, review: Row, t: int, panel: list[Row], today: date, root: Path
) -> Row:
    current = review["reviewed"]
    calendar = ends(current)
    end = calendar[t - 1]
    identity = dict(
        decision=review["parameterRun"]["id"],
        symbol=current["symbol"],
        observed=current["observed"],
        end=end,
        horizon=t,
    )
    path = run / f"parameters-{end}.json"
    if path.exists():
        saved = read_score(path, identity)
        return saved if saved["scored"] <= str(today) else dict(identity, status="pending")
    target = eps_shadow._actual(dict(blind, ends=calendar), identity, panel, today)
    if isinstance(target, str):
        return dict(identity, status=target)
    if includes_tax(target) != includes_tax(blind["history"]["base"]) or any(
        date.fromisoformat(current["observed"]) < split <= today
        for split, _ in eps_shadow.sec._split_events(current["symbol"])
    ):
        return dict(identity, status="accounting or split basis mismatch")
    rows = _annual(blind, current, t, target)
    gaps: list[str] = []
    if t == len(calendar):
        rows.extend(_exit(root, blind, current, target, t, today, gaps))
    saved = dict(
        identity,
        status="scored",
        accession=target["accession"],
        filed=target["filed"],
        scored=str(today),
        rows=rows,
        gaps=gaps,
    )
    saved["checksum"] = digest(saved)
    freeze(path, saved)
    return saved


def read_score(path: Path, identity: Row) -> Row:
    saved: Row = strict_json.loads(path.read_text())
    if any(saved[k] != v for k, v in identity.items()) or saved.get("checksum") != digest(
        {k: v for k, v in saved.items() if k != "checksum"}
    ):
        raise ValueError("mismatched parameter score")
    return saved


def summary(scores: list[Row]) -> list[Row]:
    """Only pair methods with the same issuer, horizon, date, metric and realization."""
    groups: dict[tuple[str, str, int, str, str], list[tuple[float, float]]] = {}
    for score in scores:
        if score["status"] != "scored" or not score["primary"]:
            continue
        for row in score["rows"]:
            errors = row["errors"]
            for name in errors.keys() - {"reviewed"}:
                key = (score["symbol"], row["field"], score["horizon"], row["unit"], name)
                groups.setdefault(key, []).append((errors["reviewed"], errors[name]))
    result = []
    for (symbol, field, t, unit, control), pairs in sorted(groups.items()):
        reviewed = mean(abs(a) for a, _ in pairs)
        reference = mean(abs(b) for _, b in pairs)
        result.append(
            dict(
                symbol=symbol,
                field=field,
                horizon=t,
                unit=unit,
                benchmark=control,
                pairs=len(pairs),
                reviewedLoss=reviewed,
                benchmarkLoss=reference,
                improvement=reference - reviewed,
                reviewedBias=None if field == "probability" else mean(a for a, _ in pairs),
            )
        )
    return result


def advance(root: Path, archive: Path, issuers: Row, today: date) -> Row:
    scores = []
    seen = set()
    for run, blind, review in reviews(archive):
        if blind["observed"] > str(today):
            continue
        symbol = blind["symbol"]
        panel = issuers.get(symbol, {}).get("statements", [])
        for t, end in enumerate(ends(review["reviewed"]), 1):
            key = (symbol, t, end)
            result = _settle(run, blind, review, t, panel, today, root)
            scores.append(dict(result, primary=key not in seen))
            seen.add(key)
    return dict(researchOnly=True, asOf=str(today), scores=scores, paired=summary(scores))
