"""Annual filing replay for operating drivers and per-share estimates, research only."""

from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from scripts.analysis import eps_coverage, eps_gaap, eps_shadow, parameter_scores
from scripts.analysis import valuation_attribution as attribution
from scripts.analysis import valuation_forward as forward
from scripts.analysis import valuation_international as international
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.valuation_replay import _hash

ROOT = Path(__file__).resolve().parents[2]
Row = dict[str, Any]
TAX_INCLUSIVE_REVENUE = attribution.TAX_INCLUSIVE_REVENUE
TAX_EXCLUSIVE_REVENUE = "RevenueFromContractWithCustomerExcludingAssessedTax"
CONCEPTS = {
    "revenue": (*sec.REVENUE_CONCEPTS, TAX_INCLUSIVE_REVENUE),
    "income": (
        "NetIncomeLossAvailableToCommonStockholdersBasic",
        *sec.NET_INCOME_CONCEPTS,
        "ProfitLoss",
    ),
    "cash": sec.OCF_CONCEPTS,
    "capex": sec.CAPEX_CONCEPTS,
    "sbc": sec.SBC_CONCEPTS,
    "shares": sec.SHARES_CONCEPTS,
    "eps": ("EarningsPerShareDiluted",),
    "operatingIncome": ("OperatingIncomeLoss",),
}
SHADOW_ERRORS = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
    ArithmeticError,
)
SCALES = {"growth": 0.1, "margin": 0.05, "dilution": 0.05, "cashMargin": 0.05, "sbcMargin": 0.02}


def _annual(fact: Row, through: date, *, comparative: bool = False) -> bool:
    start, end, filed = (sec._parse_iso_day(fact.get(k)) for k in ("start", "end", "filed"))
    return bool(
        start
        and end
        and filed
        and 350 <= (end - start).days <= 380
        and (350 <= (filed - end).days <= 940 if comparative else 0 < (filed - end).days <= 180)
        and filed <= through
        and fact.get("form") in sec.ANNUAL_FORMS
        and fact.get("accn")
    )


def _comparatives(gaap: Row) -> dict[tuple[str, str, str, str], set[float]]:
    """Prior-period shares as shown in the later filing, on the same basis as current shares."""
    result: dict[tuple[str, str, str, str], set[float]] = {}
    for fact in sec._concept_unit_entries(gaap, CONCEPTS["shares"][0], ("shares",)):
        value = sec._to_finite(fact.get("val"))
        if value is not None:
            key = (
                str(fact.get("accn")),
                str(fact.get("filed")),
                str(fact.get("start")),
                str(fact.get("end")),
            )
            result.setdefault(key, set()).add(value)
    return result


def _capital(gaap: Row, end: str, filed: str, accession: str) -> Row:
    """Same-accession USD balances for the private expansion comparison."""

    def balance(tag: str) -> float | None:
        values = {
            sec._to_finite(x.get("val"))
            for x in sec._concept_unit_entries(gaap, tag, ("USD",))
            if (x.get("end"), x.get("filed"), x.get("accn")) == (end, filed, accession)
            and not x.get("start")
        }
        if len(values) == 1:
            return values.pop()
        return None

    out: Row = {}
    assets = balance("Assets")
    cash = balance("CashAndCashEquivalentsAtCarryingValue")
    current = balance("LiabilitiesCurrent")
    if assets is not None and cash is not None and current is not None:
        out["investedCapital"] = (
            assets
            - current
            - cash
            + (balance("LongTermDebtCurrent") or 0)
            + (balance("ShortTermBorrowings") or 0)
        )
    rpo = balance("RevenueRemainingPerformanceObligation")
    if rpo is not None:
        out["remainingPerformanceObligation"] = rpo
    return out


def statements(
    facts: Row,
    through: date,
    splits: list[tuple[date, float]],
    *,
    comparative_sources: set[tuple[str, str]] | None = None,
) -> list[Row]:
    """Join values only within one accession and fiscal period. Reject ambiguous facts."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    comparisons = _comparatives(gaap)
    groups: dict[tuple[str, str, str, str], Row] = {}
    for key, concepts in CONCEPTS.items():
        unit = {"eps": "USD/shares", "shares": "shares"}.get(key, "USD")
        for concept in concepts:
            for fact in sec._concept_unit_entries(gaap, concept, (unit,)):
                val = sec._to_finite(fact.get("val"))
                if (
                    comparative_sources is not None
                    and (fact.get("accn"), fact.get("filed")) not in comparative_sources
                ):
                    continue
                if val is None or not _annual(
                    fact, through, comparative=comparative_sources is not None
                ):
                    continue
                identity = (fact["end"], fact["filed"], fact["accn"], fact["start"])
                if key == "operatingIncome" and identity not in groups:
                    continue
                cells = groups.setdefault(identity, {})
                chosen = cells.setdefault(key, {"concept": concept, "value": val})
                if chosen["concept"] == concept and chosen["value"] != val:
                    chosen["value"] = None
    rows: list[Row] = []
    seen = set()
    for (end, filed, accession, start), cells in sorted(groups.items()):
        if end in seen:
            continue
        # Replay is bound to the first filing, even if it is incomplete.
        # A current estimate can wait for a complete comparative disclosure.
        if comparative_sources is None:
            seen.add(end)
        if any(
            k not in cells or cells[k]["value"] is None
            for k in ("revenue", "shares", "income", "eps")
        ):
            continue
        v = {k: c["value"] for k, c in cells.items()}
        if v["shares"] <= 0 or v["revenue"] <= 0:
            continue
        # Reported income and the diluted EPS numerator can differ. Reject large basis mismatches.
        if not math.isclose(v["income"] / v["shares"], v["eps"], abs_tol=0.02, rel_tol=0.10):
            continue
        seen.add(end)
        cash_margin = None
        if v.get("cash") is not None and v.get("capex") is not None and v["capex"] >= 0:
            cash_margin = (v["cash"] - v["capex"]) / v["revenue"]
        factor = math.prod(m for d, m in splits if date.fromisoformat(filed) < d <= through)
        prior = rows[-1] if rows else {}
        comparative = comparisons.get(
            (accession, filed, prior.get("start", ""), prior.get("end", "")), set()
        )
        inconsistent = any(
            not math.isclose(value * factor, prior["shares"], rel_tol=0.01) for value in comparative
        )
        rows.append(
            dict(
                **_capital(gaap, end, filed, accession),
                comparativeMismatch=inconsistent,
                priorShares=(
                    next(iter(comparative)) * factor
                    if len(comparative) == 1 and not inconsistent
                    else None
                ),
                start=start,
                end=end,
                filed=filed,
                accession=accession,
                concepts={k: c["concept"] for k, c in cells.items()},
                revenue=v["revenue"],
                shares=v["shares"] * factor,
                eps=v["eps"] / factor,
                margin=v["income"] / v["revenue"],
                operatingMargin=(
                    v["operatingIncome"] / v["revenue"]
                    if v.get("operatingIncome") is not None
                    else None
                ),
                cashMargin=cash_margin,
                sbcMargin=v["sbc"] / v["revenue"] if v.get("sbc") is not None else None,
            )
        )
    return rows


def _consecutive(left: Row, right: Row) -> bool:
    return (
        left["filed"] < right["filed"]
        and (date.fromisoformat(right["start"]) - date.fromisoformat(left["end"])).days == 1
    )


def _drivers(prior: Row, current: Row) -> Row:
    return {
        "growth": current["revenue"] / prior["revenue"] - 1,
        "dilution": current["shares"] / prior["shares"] - 1,
        **{k: current[k] for k in ("margin", "cashMargin", "sbcMargin") if current[k] is not None},
    }


def _project(base: Row, drivers: Row) -> Row:
    revenue = base["revenue"] * (1 + drivers["growth"])
    shares = base["shares"] * (1 + drivers["dilution"])
    return {
        "drivers": drivers,
        "revenue": revenue,
        "shares": shares,
        "epsProxy": revenue * drivers["margin"] / shares,
        "ownerCashPerShare": (
            revenue * (drivers["cashMargin"] - drivers["sbcMargin"]) / shares
            if "cashMargin" in drivers and "sbcMargin" in drivers
            else None
        ),
    }


def _fit(rows: list[Row], settled: list[Row]) -> Row:
    """Fit a separate trend weight per driver with shrinkage toward the trailing median."""
    past = [_drivers(a, b) for a, b in zip(rows[:-1], rows[1:], strict=True)]
    median = {
        k: statistics.median(item[k] for item in past)
        for k in SCALES
        if all(k in item for item in past)
    }
    trend = {k: past[-1][k] for k in median}
    weights = {}
    for key in median:
        scale = SCALES[key]
        # Prior mass of four equally weighted observations. Limit outlier influence.
        edge = 0.0
        count = 0
        for r in settled:
            if key not in r["median"]["drivers"] or key not in r["actual"]["drivers"]:
                continue
            count += 1
            target = r["actual"]["drivers"][key]
            edge += max(
                -1.0,
                min(
                    1.0,
                    (
                        abs(r["median"]["drivers"][key] - target)
                        - abs(r["trend"]["drivers"][key] - target)
                    )
                    / scale,
                ),
            )
        weights[key] = 0.5 + 0.5 * edge / (4 + count)
    adaptive = {k: median[k] + weights[k] * (trend[k] - median[k]) for k in weights}
    last = rows[-1]
    # The carry-forward baseline keeps its full weight until the adaptive arm beats it.
    edge = sum(abs(r["epsErrors"]["flat"]) - abs(r["epsErrors"]["adaptive"]) for r in settled)
    weight = len(settled) / (len(settled) + 4) if len(settled) >= 3 and edge > 0 else 0.0
    forecast = _project(last, adaptive)
    return {
        "adaptiveShare": weight,
        "guardedEps": last["eps"] + weight * (forecast["epsProxy"] - last["eps"]),
        "origin": last["filed"],
        "source": last["accession"],
        "fiscalEnd": last["end"],
        "trainingCount": len(settled),
        "trendWeights": weights,
        "median": _project(last, median),
        "trend": _project(last, trend),
        "adaptive": forecast,
        "correction": attribution.adjust(forecast, settled),
        "flatEps": last["eps"],
    }


def replay(rows: list[Row]) -> Row:
    """Issue one-year estimates at filing time. Resolve only at the next annual filing."""
    settled: list[Row] = []
    pending = None
    training_start = 0
    breaks = []
    consecutive: list[Row] = []
    for row in rows:
        # A switch to or from tax-inclusive revenue changes the basis of both
        # growth and margins. Preserve earlier results but restart the fit.
        if consecutive and (
            attribution.includes_tax(row) != attribution.includes_tax(consecutive[-1])
            or row.get("comparativeMismatch")
            or not 2 / 3 <= row["shares"] / consecutive[-1]["shares"] <= 1.5
        ):
            breaks.append(row["accession"])
            training_start = len(settled)
            consecutive = []
            pending = None
        if consecutive and not _consecutive(consecutive[-1], row):
            consecutive = []
            pending = None
        if pending:
            target = _project(consecutive[-1], _drivers(consecutive[-1], row))
            target["reportedEps"] = row["eps"]
            pending.update(actual=target, resolved=row["filed"], resultSource=row["accession"])
            errors = {
                m: pending[m]["epsProxy"] - row["eps"] for m in ("median", "trend", "adaptive")
            }
            errors["flat"] = pending["flatEps"] - row["eps"]
            errors["guarded"] = pending["guardedEps"] - row["eps"]
            pending["epsErrors"] = errors
            if (
                target["ownerCashPerShare"] is not None
                and pending["adaptive"]["ownerCashPerShare"] is not None
            ):
                pending["cashErrors"] = {
                    m: pending[m]["ownerCashPerShare"] - target["ownerCashPerShare"]
                    for m in ("median", "trend", "adaptive")
                }
            pending["attribution"] = attribution.explain(pending["adaptive"], row)
            settled.append(pending)
        consecutive.append(row)
        pending = (
            _fit(consecutive[-4:], settled[training_start:]) if len(consecutive) >= 4 else None
        )
    summary = {}
    if settled:
        for metric in ("epsErrors", "cashErrors"):
            paired = [s for s in settled[training_start:] if metric in s]
            if not paired:
                continue
            summary[metric] = {
                arm: statistics.mean(abs(s[metric][arm]) for s in paired)
                for arm in paired[0][metric]
            }
    return {
        "observations": len(rows),
        "basisBreaks": breaks,
        "currentBasisPairs": len(settled) - training_start,
        "correctionComparison": attribution.comparison(settled[training_start:]),
        "cashPairs": sum("cashErrors" in item for item in settled),
        "resolved": settled,
        "pending": pending,
        "meanAbsoluteError": summary,
    }


def _dual_revenue(
    gaap: Row, original: Row, comparative: Row, sources: set[tuple[str, str]]
) -> bool:
    """Verify that a later filing reports the original amount under both tax tags."""
    net = TAX_EXCLUSIVE_REVENUE
    if not attribution.includes_tax(original) or comparative["concepts"]["revenue"] != net:
        return False
    if original["filed"] >= comparative["filed"] or original["comparativeMismatch"]:
        return False
    fields = ("start", "end", "revenue", "shares", "eps", "margin", "cashMargin", "sbcMargin")
    if any(original[key] != comparative[key] for key in fields):
        return False
    pair = (comparative["accession"], comparative["filed"])
    for tag in (net, TAX_INCLUSIVE_REVENUE):
        matched = False
        for fact in sec._concept_unit_entries(gaap, tag, ("USD",)):
            source = (fact.get("accn"), fact.get("filed"))
            if (
                source not in sources
                or fact.get("start") != original["start"]
                or fact.get("end") != original["end"]
            ):
                continue
            if (
                fact.get("form") not in sec.ANNUAL_FORMS
                or sec._to_finite(fact.get("val")) != original["revenue"]
            ):
                return False
            matched |= source == pair
        if not matched:
            return False
    return True


def _current_estimate(
    facts: Row, rows: list[Row], today: date, splits: list[tuple[date, float]]
) -> Row | None:
    """Fill gaps only for the current estimate, preserving each input's actual disclosure date."""
    sources = {(row["accession"], row["filed"]) for row in rows[-3:]}
    late = statements(facts, today, splits, comparative_sources=sources)
    by_end = {r["end"]: r for r in late}
    original = {r["end"]: r for r in rows}
    use_net = rows[-1]["concepts"]["revenue"] == TAX_EXCLUSIVE_REVENUE
    for end, row in original.items():
        if (
            use_net
            and end in by_end
            and _dual_revenue(facts["facts"]["us-gaap"], row, by_end[end], sources)
        ):
            by_end[end] = {**by_end[end], "originalAccession": row["accession"]}
        else:
            by_end[end] = row
    window = [rows[-1]]
    for _ in range(3):
        end = (date.fromisoformat(window[0]["start"]) - timedelta(days=1)).isoformat()
        if end not in by_end:
            return None
        window.insert(0, by_end[end])
    if all(r is original.get(r["end"]) for r in window):
        return None
    gross = TAX_INCLUSIVE_REVENUE
    if len({r["concepts"]["revenue"] == gross for r in window}) > 1:
        return None
    for left, right in zip(window[:-1], window[1:], strict=True):
        if right["comparativeMismatch"] or not 2 / 3 <= right["shares"] / left["shares"] <= 1.5:
            return None
    comparisons = _comparatives(facts["facts"]["us-gaap"])
    for accession, filed in sources:
        factor = math.prod(m for d, m in splits if date.fromisoformat(filed) < d <= today)
        for row in window:
            key = (accession, filed, row["start"], row["end"])
            if any(
                not math.isclose(value * factor, row["shares"], rel_tol=0.01)
                for value in comparisons.get(key, set())
            ):
                return None
    # Same-day comparative periods are features, never settled model errors.
    return {**_fit(window, []), "comparativeWindow": window}


def research(symbol: str, facts: Row, today: date) -> Row:
    splits = sec._split_events(symbol)
    rows = statements(facts, today, splits)
    result = replay(rows)
    if rows and (today - date.fromisoformat(rows[-1]["filed"])).days > 400:
        result["pending"] = None
        result["status"] = "stale"
    else:
        if rows and not result["pending"]:
            result["pending"] = _current_estimate(facts, rows, today, splits)
        result["status"] = (
            "available" if result["pending"] else "insufficient consecutive statements"
        )
    return {"symbol": symbol, "statements": rows, **result}


def _universe(root: Path, today: date, tracked: list[str]) -> tuple[list[str], str | None]:
    """Supplement the tracked list only with a verified current-month research plan."""
    path = root / ".agents/state/valuation_learning/plans" / f"{today:%Y-%m}.json"
    if not path.exists():
        return tracked, None
    record = json.loads(path.read_text())
    plan = record["snapshot"]
    registered = date.fromisoformat(plan["registeredAt"][:10])
    digest = _hash(plan)
    if digest != record["digest"] or not today.replace(day=1) <= registered <= today:
        raise ValueError("Invalid frozen valuation plan")
    return tracked + sorted(set(plan["rows"]) - set(tracked)), digest


def comparisons(results: Row) -> Row:
    """Give each issuer one vote on paired errors measured in its current share units."""
    report = {}
    for metric, candidate, control in (
        ("epsErrors", "guarded", "flat"),
        ("epsErrors", "adaptive", "flat"),
        ("epsErrors", "adaptive", "median"),
        ("cashErrors", "adaptive", "median"),
        ("cashErrors", "adaptive", "trend"),
    ):
        votes = {"lower": 0, "higher": 0, "tied": 0}
        for issuer in results.values():
            errors = issuer.get("meanAbsoluteError", {}).get(metric)
            if errors is None:
                continue
            left, right = errors[candidate], errors[control]
            if math.isclose(left, right, abs_tol=1e-12):
                votes["tied"] += 1
            elif left < right:
                votes["lower"] += 1
            else:
                votes["higher"] += 1
        report[f"{metric}.{candidate}.{control}"] = votes
    return report


def _filing_history(data: Row, today: date) -> Row:
    """Require a complete SEC submissions history with both tagging flags."""
    filings = data["filings"]
    recent = filings["recent"]
    accessions = recent["accessionNumber"]
    columns = [recent[k] for k in ("filingDate", "isXBRL", "isInlineXBRL")]
    if (
        filings["files"] != []
        or not accessions
        or any(type(c) is not list or len(c) != len(accessions) for c in [accessions, *columns])
        or not all(isinstance(a, str) and a.strip() for a in accessions)
        or len(set(accessions)) != len(accessions)
        or any(type(flag) is not int or flag != 0 for col in columns[1:] for flag in col)
    ):
        raise ValueError("Incomplete submissions or tagged filings")
    latest = max(date.fromisoformat(day) for day in columns[0])
    if latest > today:
        raise ValueError("Future filing")
    return dict(
        status="no XBRL filings",
        cik=data["cik"],
        filingCount=len(accessions),
        latestFiled=latest.isoformat(),
        submissionsDigest=_hash(data),
    )


async def _verify_absence(symbol: str, url: httpx.URL, today: date) -> Row:
    downloader = sec.SecDownloader(sec._resolve_workspace(None))
    try:
        _, name, cik = await downloader.resolve_company(symbol)
        if str(url) != sec.EDGAR_COMPANYFACTS_URL.format(cik10=cik):
            raise ValueError("Unexpected Companyfacts URL")
        data = await downloader.fetch_submissions(cik)
    finally:
        await downloader.close()
    # Deregistered issuers can have an empty submissions ticker list.
    tickers = data["tickers"]
    if (
        data["cik"] != cik
        or not name
        or data["name"] != name
        or not isinstance(tickers, list)
        or (tickers and symbol not in tickers)
    ):
        raise ValueError("Conflicting SEC identity")
    return _filing_history(data, today)


async def _failure(symbol: str, error: Exception, today: date, waiting: set[str]) -> Row:
    result = dict(status="unavailable", error=type(error).__name__)
    if symbol in waiting:
        return result
    if isinstance(error, RuntimeError) and "not found in the SEC ticker map" in str(error):
        result["status"] = "unmapped"
    cause = error.__cause__
    if isinstance(cause, httpx.HTTPStatusError) and cause.response.status_code == 404:
        try:
            return await _verify_absence(symbol, cause.request.url, today)
        except Exception as exc:
            result["verificationError"] = type(exc).__name__
    return result


async def _coverage(
    root: Path, symbol: str, issuer: Row, facts: Row, today: date
) -> tuple[Row, Row]:
    rows = issuer.get("statements", [])
    if today != datetime.now(timezone.utc).date() or (
        issuer["status"] == "stale" and symbol not in sec.ADS_RATIOS
    ):
        gap = {"gap": "no current GAAP observation"}
        return gap, gap
    if symbol in sec.ADS_RATIOS:
        feed = await asyncio.to_thread(eps_gaap.capture, symbol)
        report = eps_coverage.ads_check(symbol, feed, facts, today)
        return dict(feed, gap=report["gap"]), report
    if not rows:
        gap = {"gap": "no diluted GAAP filing"}
        if facts.get("cik"):
            return dict(gap, candidate=await asyncio.to_thread(eps_gaap.capture, symbol)), gap
        return gap, gap
    feed = await asyncio.to_thread(eps_gaap.capture, symbol)
    if extra := eps_coverage.alternative(root, symbol):
        feed = dict(feed, alternative=extra)
    try:
        config = json.loads((root / "data/analysis" / f"{symbol}.json").read_text())
        report = await eps_coverage.monitor(symbol, feed, rows, facts, today, config)
    except ValueError as exc:
        report = {"gap": str(exc)}
    except Exception as error:
        report = {"gap": f"EPS monitor unavailable ({type(error).__name__})"}
    return feed, report


async def collect(root: Path, today: date) -> Row:
    if not os.environ.get(sec.SEC_USER_AGENT_ENV, "").strip():
        raise ValueError("SEC_USER_AGENT required")
    tickers = json.loads((root / "data/analysis/index.json").read_text())["tickers"]
    results = {}
    gaap: Row = {}
    coverage: Row = {}
    tracked = {item["symbol"] for item in tickers}
    symbols, digest = _universe(root, today, [item["symbol"] for item in tickers])
    waiting = forward.outstanding(root / ".agents/state/valuation_forward")
    foreign: Row = {}
    waiting |= forward.outstanding(root / ".agents/state/valuation_international")
    failures: Row = {}
    try:
        waiting |= eps_shadow.outstanding(root / ".agents/state/valuation_anchors")
        waiting |= parameter_scores.outstanding(root / ".agents/state/valuation_anchors")
    except SHADOW_ERRORS as error:
        failures["gap"] = f"EPS archive unavailable: {type(error).__name__}"
    followup = sorted(waiting - set(symbols))
    symbols.extend(followup)
    for symbol in symbols:
        if symbol in sec.EDGAR_SKIP_TICKERS:
            continue
        try:
            facts = await sec._fetch_companyfacts(symbol, sec._resolve_workspace(None))
        except Exception as error:
            results[symbol] = await _failure(symbol, error, today, waiting)
            continue
        results[symbol] = research(symbol, facts, today)
        if symbol in tracked:
            gaap[symbol], coverage[symbol] = await _coverage(
                root, symbol, results[symbol], facts, today
            )
        rows = international.statements(facts, today)
        if rows:
            foreign[symbol] = international.replay(rows)
    primary = {k: v for k, v in results.items() if k not in followup}
    for symbol in sorted(tracked - gaap.keys()):
        reason = (
            "not an operating company"
            if symbol in sec.EDGAR_SKIP_TICKERS
            else "no diluted GAAP filing"
        )
        gaap[symbol] = coverage[symbol] = {"gap": reason}
    return {
        "epsCoverage": coverage,
        "gaapConsensus": gaap,
        "asOf": today.isoformat(),
        **failures,
        "planDigest": digest,
        "followupOnly": followup,
        "researchOnly": True,
        "issuers": results,
        "international": foreign,
        "issuerErrorComparisons": comparisons(primary),
        "historicalAttribution": attribution.summary(primary),
    }


def main() -> None:
    today = datetime.now(timezone.utc).date()
    report = asyncio.run(collect(ROOT, today))
    now = datetime.now(timezone.utc)
    if "gap" not in report:
        try:
            report["epsShadow"] = eps_shadow.advance(
                ROOT / ".agents/state/valuation_anchors", report["issuers"], today
            )
            report["parameterScores"] = parameter_scores.advance(
                ROOT, ROOT / ".agents/state/valuation_anchors", report["issuers"], today
            )
        except SHADOW_ERRORS as error:
            report["gap"] = f"EPS settlement unavailable: {type(error).__name__}"
    report["prospective"] = forward.advance(ROOT / ".agents/state/valuation_forward", report, now)
    report["internationalResults"] = international.advance(
        ROOT / ".agents/state/valuation_international",
        report["international"],
        followup=report["followupOnly"],
        now=now,
    )
    folder = ROOT / ".agents/state/valuation_drivers"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')}.json"
    with path.open("x") as stream:
        json.dump(report, stream, allow_nan=False)
    print(path)
    for sym, item in report["issuers"].items():
        print(sym, item["status"], len(item.get("resolved", [])))
    if (
        report.get("gap")
        or report["internationalResults"]["gaps"]
        or any(r["status"] == "unavailable" for r in report["issuers"].values())
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
