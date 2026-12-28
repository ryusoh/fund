"""Reprice each exit against observed equity multiples, independently of operating P/E."""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from datetime import date
from pathlib import Path
from typing import Any

from scripts.utils import strict_json

Row = dict[str, Any]


def _number(value: Any) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("invalid historical observation")
    return float(value)


def _annual_rows(history: Row, first: int, last: int) -> Row:
    positive: dict[int, float] = {}
    legacy: dict[int, float] = {}
    losses: list[int] = []
    missing = set(range(first, last + 1))
    if not isinstance(history["annual"], list):
        raise ValueError("supply annual fiscal rows")
    for row in history["annual"]:
        year = row["year"]
        if type(year) is not int or year not in missing:
            raise ValueError("duplicate or out-of-window fiscal year")
        missing.remove(year)
        close = _number(row["close"])
        if close <= 0:
            raise ValueError("invalid annual close")
        if "legacyEps" in row:
            amount = _number(row["legacyEps"])
            if amount <= 0 or "dilutedEps" in row:
                raise ValueError("ambiguous legacy EPS")
            legacy[year] = _number(close / amount)
        elif (eps := _number(row["dilutedEps"])) > 0:
            positive[year] = _number(close / eps)
        else:
            losses.append(year)
    result: Row = dict(
        missingYears=sorted(missing),
        nonpositiveYears=sorted(losses),
        legacyPe={str(y): legacy[y] for y in sorted(legacy)},
        count=len(positive),
    )
    if positive:
        low = min(positive, key=lambda y: (positive[y], y))
        result.update(minimum=positive[low], minimumYear=low)
    if len(positive) >= 2:
        q1, med, q3 = statistics.quantiles(positive.values(), n=4, method="inclusive")
        result.update(p25=q1, median=med, p75=q3)
    return result


def _annual(config: Row, symbol: str, folder: Path) -> Row:
    history = dict(config.get("exitPeHistory") or {})
    path = folder / f"{symbol}.json"
    if path.exists():
        archive = strict_json.loads(path.read_text(encoding="utf-8"))
        if archive["symbol"] != symbol:
            raise ValueError("wrong issuer in exit P/E history")
        history.update(archive)
    if not all(
        isinstance(history.get(k), str) and history[k].strip() for k in ("ipoSource", "source")
    ):
        raise ValueError("source the IPO and fiscal closes with matching EPS")
    if not history["ipoSource"].startswith("https://"):
        raise ValueError("cite a public IPO source URL")
    first = history["ipoYear"]
    month = history["fiscalEndMonth"]
    as_of = date.fromisoformat(config["meta"]["asOf"][:10])
    if type(month) is not int or not 1 <= month <= 12:
        raise ValueError("invalid fiscal year-end month")
    last = as_of.year - int(as_of.month <= month)
    if type(first) is not int or not 1800 <= first <= last:
        raise ValueError("invalid IPO year or no completed fiscal year")
    start = first
    if "ipoDate" in history:
        ipo = date.fromisoformat(history["ipoDate"])
        if ipo.year != first or ipo > as_of:
            raise ValueError("inconsistent IPO date")
        # A listing after the fiscal month cannot have a traded close in that year.
        start += int(ipo.month > month)
    stats = _annual_rows(history, start, last)
    return dict(
        ipoYear=first,
        firstTradedFiscalYear=start,
        through=last,
        ipoSource=history["ipoSource"],
        source=history["source"],
        historyDigest=digest(history),
        **stats,
    )


def digest(payload: Row) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _recent(config: Row) -> Row:
    raw = config.get("market", {}).get("historicalMultiples") or {}
    if not isinstance(raw, dict):
        raise ValueError("invalid recent sample")
    n = _number(raw.get("sampleCount"))
    a, b, c = (_number(raw.get(k)) for k in ("peP25", "peMedian", "peP75"))
    if n < 24 or not n.is_integer() or not 0 < a <= b <= c:
        raise ValueError("insufficient weekly history")
    return dict(count=int(n), p25=a, median=b, p75=c)


def _exits(config: Row, override: float | None) -> Row:
    from scripts.analysis.belief_gap import _build_scenario_outcomes, _extract_model_inputs

    # The reference price cancels out of all present values, even in an offline archive.
    p = _extract_model_inputs(config, 1.0)
    eps = p["eps"] if override is None else override
    years = p["horizon"]
    rows = _build_scenario_outcomes(config, eps or 0, 1.0, years, p["divRate"])
    if not rows or len(rows) != 3 or {r["id"] for r in rows} != {"bull", "base", "bear"}:
        raise ValueError("need three valid active exit cases")
    factor = (1 + p["divRate"]) ** years
    if p["benchmark"] <= -1:
        raise ValueError("invalid benchmark")
    discount = (1 + p["benchmark"]) ** years
    cases = {}
    for r in rows:
        earnings = r["terminalEps"]
        equity = r["terminalTotalValue"] / factor
        cases[r["id"]] = dict(
            eps=earnings,
            weight=r["prob"],
            statedPe=r["exitPe"],
            cash=r["cashTotalValue"] / factor,
            equityPe=equity / earnings,
            pvPerTurn=r["prob"] * earnings * factor / discount,
        )
    return dict(
        cases=cases,
        fair=sum(r["prob"] * r["terminalTotalValue"] / discount for r in rows),
        years=years,
        benchmark=p["benchmark"],
        dividendRate=p["divRate"],
    )


def _compare(window: Row, model: Row) -> None:
    base = model["cases"]["base"]
    for field in ("minimum", "median"):
        if field in window:
            window[field + "BaseDelta"] = (window[field] - base["equityPe"]) * base["pvPerTurn"]
    if "minimum" in window:
        window["belowMinimum"] = [
            k for k, c in model["cases"].items() if c["equityPe"] < window["minimum"]
        ]
    if "median" not in window:
        return
    median = window["median"]
    bounds = {
        "bull": (median, math.inf),
        "base": (window["p25"], window["p75"]),
        "bear": (0, median),
    }
    gaps = {}
    for name, (low, high) in bounds.items():
        case = model["cases"][name]
        pe = case["equityPe"]
        target = min(high, max(low, pe))
        gaps[name] = dict(
            targetPe=target, turns=target - pe, delta=(target - pe) * case["pvPerTurn"]
        )
    delta = sum(g["delta"] for g in gaps.values())
    window.update(gaps=gaps, delta=delta, alternativeFair=model["fair"] + delta)


EDGAR_START_YEAR = 1994
LEGACY_EPS_MAX_YEAR = 1997
MIN_QUANTILE_YEARS = 2
RECOMMENDED_PROFITABLE_YEARS = 10


def _coverage_issues(annual: Row) -> tuple[list[str], list[str]]:
    holds: list[str] = []
    caveats: list[str] = []
    modern_missing = [y for y in annual["missingYears"] if y >= EDGAR_START_YEAR]
    pre_edgar_missing = [y for y in annual["missingYears"] if y < EDGAR_START_YEAR]
    modern_legacy = [y for y in annual["legacyPe"] if int(y) > LEGACY_EPS_MAX_YEAR]
    pre_sfas128_legacy = [y for y in annual["legacyPe"] if int(y) <= LEGACY_EPS_MAX_YEAR]
    if modern_missing:
        holds.append("missing traded fiscal years")
    if modern_legacy:
        holds.append("legacy EPS basis")
    if pre_edgar_missing:
        caveats.append(f"pre-EDGAR missing years: {pre_edgar_missing}")
    if pre_sfas128_legacy:
        caveats.append(f"pre-SFAS-128 legacy EPS years: {pre_sfas128_legacy}")
    if annual["count"] < RECOMMENDED_PROFITABLE_YEARS:
        holds.append("fewer than ten positive diluted observations")
        if annual["count"] >= MIN_QUANTILE_YEARS:
            caveats.append(f"thin profitable-year P/E sample (n={annual['count']} < 10)")
    return holds, caveats


def audit(config: Row, symbol: str, folder: Path, override: float | None = None) -> Row:
    """Keep partial and recent samples visible even when the annual review is blocked."""
    result: Row = {"holds": [], "coverageLimits": [], "caveats": []}
    try:
        annual = result["annual"] = _annual(config, symbol, folder)
        holds, caveats = _coverage_issues(annual)
        result["holds"].extend(holds)
        result["caveats"].extend(caveats)
        result["coverageLimits"] = list(result["holds"])
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
        result["holds"].append(f"IPO history unavailable: {exc}")
    try:
        result["recent"] = _recent(config)
    except (ValueError, TypeError, ArithmeticError):
        pass
    try:
        result.update(_exits(config, override))
        for name in ("annual", "recent"):
            if name in result:
                _compare(result[name], result)
    except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
        result["holds"].append(f"exit comparison unavailable: {exc}")
    return result


def summary(result: Row) -> str:
    parts = [*result["holds"], *(f"caveat: {c}" for c in result.get("caveats", []))]
    a = result.get("annual", {})
    if a:
        parts.append(
            f"IPO {a['ipoYear']} first traded FY{a['firstTradedFiscalYear']} through FY{a['through']} n={a['count']} "
            f"missing={a['missingYears']} legacy={list(a['legacyPe'])} nonpositive={a['nonpositiveYears']}"
        )
    if "minimum" in a:
        parts.append(f"lowest annual close P/E {a['minimum']:.2f}x (FY{a['minimumYear']})")
    if "belowMinimum" in a:
        parts.append(
            f"below annual minimum={a['belowMinimum']}, Base to minimum alone {a['minimumBaseDelta']:+.2f}/share"
        )
    for name, case in result.get("cases", {}).items():
        parts.append(f"{name} stated/equity {case['statedPe']:.2f}/{case['equityPe']:.2f}x")
    for name in ("annual", "recent"):
        w = result.get(name, {})
        if "delta" in w:
            parts.append(
                f"{name} P25/50/75 {w['p25']:.2f}/{w['median']:.2f}/{w['p75']:.2f}x "
                f"band adjustment {w['delta']:+.2f}/share ({result['fair']:.2f} to {w['alternativeFair']:.2f}), "
                f"Base to median alone {w['medianBaseDelta']:+.2f}, "
                + ", ".join(f"{case} {gap['delta']:+.2f}" for case, gap in w["gaps"].items())
            )
    return " | ".join(parts)
