"""Prospective fiscal EPS comparisons in the private anchor archive."""

import json
import math
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from urllib.parse import urlparse

from scripts.analysis import eps_gaap, eps_growth
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.research_evidence import source_ok, text
from scripts.analysis.valuation_consensus import Row, eps_issue, number, validate_export
from scripts.analysis.valuation_scorecard import freeze


def _yahoo(feed: Row, end: str, today: date) -> Row:
    matches = [
        row
        for key in ("fy0", "fy1")
        if isinstance(row := feed.get(key), dict) and row.get("fiscalEnd") == end
    ]
    if len(matches) != 1:
        return {"gap": "missing or ambiguous fiscal end"}
    row = matches[0]
    stamp = feed.get("asOf")
    try:
        clock = datetime.fromisoformat(str(stamp))
        if clock.tzinfo is None or clock > datetime.now(timezone.utc):
            raise ValueError
        age = (today - clock.astimezone(timezone.utc).date()).days
    except ValueError:
        return {"gap": "invalid consensus clock"}
    if not 0 <= age <= 7:
        return {"gap": "stale or future consensus"}
    if issue := eps_issue(row):
        return {"gap": issue}
    return dict(
        provider="Yahoo Finance",
        asOf=clock.astimezone(timezone.utc).isoformat(),
        basis=row.get("vendorMethodology"),
        mean=row["epsAvg"],
        analysts=row.get("analysts"),
    )


def _direct(
    feed: Row, symbol: str, filings: list[Row], ends: list[str], horizon: int, today: date
) -> Row:
    base = filings[-1] if filings else {}
    rule = eps_gaap.calendar_rule(filings)
    if issue := eps_gaap.verify(feed, symbol, base, ends, horizon, today, rule):
        return {"gap": issue}
    row = feed[f"fy{horizon-1}"]
    quote = _yahoo(feed, row["fiscalEnd"], today)
    if "gap" in quote:
        return quote
    return dict(
        quote,
        provider="Yahoo Finance (GAAP)",
        low=row["epsLow"],
        high=row["epsHigh"],
        reconciliation=dict(
            module=feed["module"],
            currency=row["currency"],
            priorFiscalEnd=base["end"],
            providerEnd=row["fiscalEnd"],
            calendar=rule,
            calendarEnds=[r["end"] for r in filings[-4:]],
            filed=base["filed"],
            accession=base["accession"],
            filedEps=base["eps"],
            priorEps=feed["fy0"]["yearAgoEps"],
            yearAgoEps=row["yearAgoEps"],
            source=f"https://finance.yahoo.com/quote/{symbol}/analysis/",
        ),
    )


def _apply_basis(
    quote: Row, end: str, settings: Row, splits: list[tuple[date, float]], today: date
) -> None:
    if "gap" not in quote:
        if any(date.fromisoformat(quote["asOf"][:10]) <= day <= today for day, _ in splits):
            quote["gap"] = "split since consensus observation"
        elif (quote["analysts"] or 0) < 5:
            quote["gap"] = "thin EPS coverage"
        elif quote["basis"] == "gaap":
            quote["benchmark"] = quote["mean"]
        elif quote["basis"] == "normalized" and end in settings.get("epsToGaap", {}):
            bridge = settings["epsToGaap"][end]
            quote["benchmark"] = quote["mean"] + bridge["adjustment"]
            quote["conversion"] = bridge
        else:
            quote["gap"] = "no verified GAAP reconciliation"


def _alternative(
    data: Row,
    symbol: str,
    filings: list[Row],
    ends: list[str],
    today: date,
    splits: list[tuple[date, float]],
) -> list[Row]:
    """Accept a secondary export atomically on the registered USD diluted basis."""
    if "gap" in data or not filings or symbol in sec.ADS_RATIOS:
        raise ValueError("unavailable alternative or filing")
    verified = validate_export(data, symbol, "USD", ends, today)
    observed = date.fromisoformat(verified["asOf"])
    base = filings[-1]
    prior = data["prior"]
    source = urlparse(data["source"])
    if (
        (today - observed).days > 7
        or source.scheme != "https"
        or not source.hostname
        or source.username is not None
        or eps_gaap._base_issue(base, observed)
        or prior["end"] != base["end"]
        or not number(prior["eps"])
        or abs(prior["eps"] - base["eps"]) > 0.005000001
        or ends[:2] != eps_gaap.calendar(filings)[:2]
    ):
        raise ValueError("unverified alternative provenance or prior")
    result = []
    for h, end in enumerate(ends[:2], 1):
        cell = verified["periods"][end].get("eps")
        if not cell:
            raise ValueError("incomplete alternative pair")
        quote = dict(
            end=end,
            horizon=h,
            basis="gaap",
            provider=verified["provider"],
            asOf=verified["asOf"],
            mean=cell["mean"],
            low=cell["low"],
            high=cell["high"],
            analysts=cell["analysts"],
            reconciliation=dict(
                source=data["source"],
                currency="USD",
                priorFiscalEnd=base["end"],
                filed=base["filed"],
                accession=base["accession"],
                filedEps=base["eps"],
                priorEps=prior["eps"],
                providerEnd=end,
            ),
        )
        _apply_basis(quote, end, {}, splits, today)
        if "gap" in quote:
            raise ValueError(quote["gap"])
        result.append(quote)
    return result


def benchmarks(
    symbol: str,
    market: Row,
    export: Row | None,
    settings: Row,
    today: date,
    *,
    gaap: Row | None = None,
    filings: list[Row] | None = None,
) -> list[Row]:
    """Prefer the validated diluted GAAP export. Never infer basis from growth."""
    result = []
    splits = sec._split_events(symbol)
    preferred = False
    for horizon, end in enumerate(settings["ends"][:2], 1):
        quote = _yahoo(market.get("consensus") or {}, end, today)
        cell = export and export["periods"][end].get("eps")
        if export and cell and cell["analysts"] >= 5:
            quote = dict(provider=export["provider"], asOf=export["asOf"], basis="gaap", **cell)
        _apply_basis(quote, end, settings, splits, today)
        preferred |= "gap" not in quote
        if "gap" in quote and gaap is not None:
            direct = _direct(gaap, symbol, filings or [], settings["ends"], horizon, today)
            _apply_basis(direct, end, settings, splits, today)
            if "gap" in direct:
                quote["directGaapGap"] = direct["gap"]
            else:
                quote = direct
        result.append(dict(quote, end=end, horizon=horizon))
    if not preferred and gaap and "alternative" in gaap and any("gap" in r for r in result):
        try:
            return _alternative(
                gaap["alternative"], symbol, filings or [], settings["ends"], today, splits
            )
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError) as exc:
            for row in result:
                row["alternativeGap"] = (
                    str(exc) if type(exc) is ValueError else "invalid alternative"
                )
    return result


def compare(reference: Row, path: list[Row], gaps: Row) -> list[Row]:
    if "epsBenchmarks" not in reference:
        raise ValueError("legacy reference lacks EPS benchmarks, prepare a new blind registration")
    results = []
    for t, end in enumerate(reference["ends"][:2], 1):
        quote = reference["epsBenchmarks"][t - 1]
        if quote["end"] != end or quote["horizon"] != t:
            raise ValueError("unmatched EPS horizon")
        eps = path[t - 1]["eps"]
        row = dict(quote, analyst=eps)
        key = f"epsBenchmark.{t}"
        if "gap" in quote:
            gaps[key] = quote["gap"]
        else:
            delta = eps - quote["benchmark"]
            row["delta"] = delta
            row["deltaPct"] = delta / abs(quote["benchmark"]) if quote["benchmark"] else None
            if abs(delta) > 1e-8:
                gaps[key] = delta
        results.append(row)
    return results


def base_plan(reference: Row, path: list[Row], comparisons: list[Row]) -> list[Row]:
    """Set reported EPS targets without changing any operating or cash-flow driver."""
    plan = []
    growth = reference["epsGrowth"]
    for t, (end, row) in enumerate(zip(reference["ends"], path, strict=True), 1):
        mechanical = reference["history"]["path"][t - 1]["eps"]
        target, source = row["eps"], "operating"
        if t <= 2:
            quote = comparisons[t - 1]
            if "gap" in quote:
                target, source = mechanical, "mechanical"
            else:
                target, source = quote["benchmark"], "consensus"
        elif "growth" in growth:
            target, source = eps_growth.default(growth, t)
        delta = row["eps"] - target
        plan.append(
            dict(
                horizon=t,
                end=end,
                source=source,
                defaultEps=target,
                defaultModelEps=target + row["epsBridge"],
                impliedNetMargin=target * row["shares"] / row["revenue"],
                mechanicalEps=mechanical,
                defaultMinusMechanical=target - mechanical,
                proposedEps=row["eps"],
                requiredOverride=delta if abs(delta) > 1e-8 else 0.0,
            )
        )
    return plan


def reconciles(item: Row, delta: float) -> bool:
    """Each driver is a signed operational change times USD EPS per unit."""
    drivers = item.get("drivers")
    if not isinstance(drivers, list) or not drivers:
        return False
    effects = []
    for driver in drivers:
        if not isinstance(driver, dict):
            return False
        if not all(isinstance(driver.get(k), str) and driver[k].strip() for k in ("name", "unit")):
            return False
        if not all(number(driver.get(k)) and driver[k] != 0 for k in ("change", "epsPerUnit")):
            return False
        effects.append(driver["change"] * driver["epsPerUnit"])
    return math.isclose(sum(effects), delta, abs_tol=min(0.0001, abs(delta) * 0.01), rel_tol=0)


def _document(link: str) -> tuple[str | None, str]:
    url = urlparse(link)
    return url.hostname, url.path.rstrip("/")


def justified(item: Row, requirement: str | float, target: Row, today: date) -> bool:
    """Require an explicit signed override, including deviations from the fallback."""
    if isinstance(requirement, str) and item.get("unavailable") != requirement:
        return False
    delta = target["requiredOverride"]
    override = item.get("override", 0)
    if not number(override) or not math.isclose(override, delta, abs_tol=1e-8, rel_tol=0):
        return False
    if not delta:
        return True
    if not text(item.get("falsifier"), 4) or not reconciles(item, delta):
        return False
    if target["horizon"] == 1:
        return True
    support = item.get("persistence")
    return (
        isinstance(support, dict)
        and source_ok(support, today)
        and support.get("end") == target["end"]
        and text(support.get("reason"), 6)
        and _document(support["source"]) != _document(item["source"])
    )


def _forecasts(root: Path) -> Iterator[tuple[Path, Row, Row]]:
    seen = set()
    for path in sorted(root.glob("*/*/forecast.json")):
        forecast = json.loads(path.read_text())
        for row in forecast.get("epsComparison", []) + forecast.get("growthComparison", []):
            key = (forecast["symbol"], row["end"], row["horizon"])
            if "benchmark" in row:
                if key in seen:
                    row = dict(row, gap="repeat")
                seen.add(key)
            yield path.parent, forecast, row


def _output(run: Path, row: Row) -> Path:
    return run / f"eps-{date.fromisoformat(row['end'])}.json"


def outstanding(root: Path) -> set[str]:
    return {
        f["symbol"]
        for run, f, r in _forecasts(root)
        if "gap" not in r and not _output(run, r).exists()
    }


def residuals(root: Path, symbol: str, today: date) -> Row:
    """Latest matured forecast per other issuer and horizon, available before preparation."""
    latest: dict[str, dict[str, float]] = {str(h): {} for h in (3, 4, 5)}
    for run, f, row in _forecasts(root):
        if f["symbol"] == symbol or row.get("source") != "bounded" or "gap" in row:
            continue
        output = _output(run, row)
        if output.exists():
            saved = json.loads(output.read_text())
            if saved["scored"] < str(today):
                latest[str(row["horizon"])][f["symbol"]] = (saved["actual"] - row["benchmark"]) / f[
                    "epsGrowth"
                ]["anchor"]
    return {h: list(values.values()) for h, values in latest.items()}


def _actual(f: Row, row: Row, statements: list[Row], today: date) -> Row | str:
    base = f["history"]["base"]
    panel: dict[str, Row] = {}
    for statement in sorted(statements, key=lambda s: s["filed"]):
        if statement["filed"] <= today.isoformat():
            panel.setdefault(statement["end"], statement)
    prior = panel.get(base["end"])
    if (
        not prior
        or not base.get("accession")
        or not number(base.get("eps"))
        or any(prior.get(k) != base.get(k) for k in ("accession", "shares", "eps"))
    ):
        return "missing or changed base filing or share units"
    for end in f["ends"][: row["horizon"]]:
        target = panel.get(end)
        if not target:
            return (
                "pending" if today <= date.fromisoformat(end) + timedelta(days=120) else "overdue"
            )
        if (
            target["start"] != str(date.fromisoformat(prior["end"]) + timedelta(days=1))
            or not f["observed"] < end < target["filed"]
            or not number(target.get("eps"))
            or not target.get("accession")
            or target.get("comparativeMismatch")
            or not 2 / 3 <= target["shares"] / prior["shares"] <= 1.5
        ):
            return "fiscal period or share basis mismatch"
        prior = target
    return prior


def _score(run: Path, f: Row, row: Row, statements: list[Row], today: date) -> Row | str:
    output = _output(run, row)
    if output.exists():
        saved = json.loads(output.read_text())
        return saved if saved["scored"] <= str(today) else "pending"
    target = _actual(f, row, statements, today)
    if isinstance(target, str):
        return target
    if row["horizon"] > 2 and any(
        f["observed"] < str(d) <= str(today) for d, _ in sec._split_events(f["symbol"])
    ):
        return "split since registration"
    actual = target["eps"]
    predictions = dict(blind=row["analyst"], consensus=row["benchmark"])
    for method in ("fundamental", "reinvestment"):
        if method in row:
            predictions[method] = row[method]
    review = run / "review.json"
    policy = None
    if review.exists():
        reviewed = json.loads(review.read_text())["reviewed"]
        if any(
            reviewed.get(k) != f.get(k) for k in ("observed", "epsBenchmarks", "epsGrowth", "ends")
        ):
            raise ValueError("unmatched EPS review")
        index = row["horizon"] - 1
        predictions["reviewed"] = reviewed["paths"]["agent"][index]["eps"]
        if "epsPolicy" in reviewed:
            policy = "override" if reviewed["epsPolicy"][index]["requiredOverride"] else "default"
    saved = dict(
        actual=actual,
        accession=target["accession"],
        filed=target["filed"],
        scored=str(today),
        policy=policy,
        errors={k: v - actual for k, v in predictions.items()},
    )
    freeze(output, saved)
    return saved


def _summary(records: list[Row], method: str) -> Row:
    paired = [r["errors"] for r in records if method in r["errors"]]
    result: Row = {"pairs": len(paired)}
    if paired:
        for name in ("consensus", method):
            errors = [p[name] for p in paired]
            result[name] = dict(mae=mean(map(abs, errors)), bias=mean(errors))
        differences = [abs(p[method]) - abs(p["consensus"]) for p in paired]
        result["consensusWins"] = sum(d > 1e-8 for d in differences)
        result["ties"] = sum(abs(d) <= 1e-8 for d in differences)
        result["maeSavedByConsensus"] = mean(differences)
    return result


def _coverage(cohort: list[Row]) -> Row:
    sample = [r for r in cohort if "bull" in r["interval"]]
    if not sample:
        return {"pairs": 0}
    above = sum(r["actual"] > r["interval"]["bull"] for r in sample)
    below = sum(r["actual"] < r["interval"]["bear"] for r in sample)
    return dict(pairs=len(sample), above=above, below=below, covered=len(sample) - above - below)


def advance(root: Path, issuers: Row, today: date) -> Row:
    """Keep the first eligible registration per symbol, fiscal end and horizon."""
    rows = []
    for run, f, row in _forecasts(root):
        if f["observed"] > str(today):
            continue
        symbol = f["symbol"]
        entry = dict(row, symbol=symbol, observed=f["observed"])
        rows.append(entry)
        if "gap" in row:
            entry["status"] = row["gap"]
            continue
        result = _score(run, f, row, issuers.get(symbol, {}).get("statements", []), today)
        if isinstance(result, str):
            entry["status"] = result
        else:
            entry.update(result, status="scored")
    groups = {}
    for horizon in range(1, 6):
        for basis in (("gaap", "normalized") if horizon <= 2 else ("gaap",)):
            cohort = [
                r
                for r in rows
                if r["status"] == "scored" and r["horizon"] == horizon and r["basis"] == basis
            ]
            group: Row = {m: _summary(cohort, m) for m in ("blind", "reviewed")}
            group["consensusFirst"] = _summary([r for r in cohort if r.get("policy")], "reviewed")
            group["overrides"] = _summary(
                [r for r in cohort if r.get("policy") == "override"], "reviewed"
            )
            if horizon > 2:
                group["source"] = "bounded"
                group["interval"] = _coverage(cohort)
                group["fundamental"] = _summary(cohort, "fundamental")
                group["reinvestment"] = _summary(cohort, "reinvestment")
            groups[f"Y{horizon}.{basis}"] = group
    return dict(asOf=str(today), researchOnly=True, rows=rows, results=groups)
