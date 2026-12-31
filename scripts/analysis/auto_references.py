"""Point-in-time reference estimates for the automatic valuation case."""

from __future__ import annotations

import calendar
import json
import math
import re
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from statistics import mean, median
from typing import Any

import requests
from bs4 import BeautifulSoup

from scripts.analysis import belief_gap as model
from scripts.analysis import parameter_proposals as proposals
from scripts.analysis.valuation_consensus import eps_issue, number
from scripts.analysis.valuation_inputs import evidence_dir
from scripts.utils.yf_cache import configure_yfinance_cache

Row = dict[str, Any]
ANNUAL = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html"
MONTHLY = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm"
# ANET #959 section 5.2. The reference denominator stays on the thesis curve.
REFERENCE = dict(rf=0.0288, erp=0.05158, startErp=0.0462, startBeta=1.68, beta=1.20)
PEERS = ("CSCO", "FFIV", "HPE", "CIEN")
SEED = {
    "date": "2026-12-24",
    "source": "ANET #959 §5.2",
    "betas": [
        1.01 * 525.25 / 540.86,
        1.09 * 25.63 / 24.28,
        1.52 * 66.89 / 81.70,
        1.39 * 37.90 / 38.87,
    ],
}


def _page(url: str) -> BeautifulSoup:
    response = requests.get(url, timeout=12)
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def annual_estimate(today: date) -> Row:
    """Use only full, adjacent years with both components of the same return."""
    rows = _page(ANNUAL).find_all("tr")
    pairs: dict[int, tuple[float, float]] = {}
    header = [" ".join(cell.get_text().split()) for cell in rows[0].find_all(["td", "th"])]
    bond, premium = header.index("T.Bond Rate"), header.index("Implied ERP (FCFE)")
    for row in rows[1:]:
        cells = [c.get_text(strip=True) for c in row.find_all("td")]
        if not cells or not cells[0].isdigit():
            continue
        year = int(cells[0])
        if not today.year - 20 <= year < today.year:
            continue
        rf, erp = cells[bond], cells[premium]
        if year in pairs or not (rf.endswith("%") and erp.endswith("%")):
            raise ValueError("unpaired annual inputs")
        r, e = float(rf[:-1]) / 100, float(erp[:-1]) / 100
        if not (0 <= r < 0.20 and 0 < e < 0.20):
            raise ValueError("invalid annual inputs")
        pairs[year] = r, e
    if len(pairs) != 20:
        raise ValueError("incomplete year-end window")

    def avg(index: int, years: int) -> float:
        return round(mean(pairs[y][index] for y in range(today.year - years, today.year)), 6)

    return dict(
        source=ANNUAL,
        through=today.year - 1,
        rf=avg(0, 20),
        erp=avg(1, 20),
        rf10=avg(0, 10),
        erp10=avg(1, 10),
    )


def monthly_estimate(today: date) -> Row:
    text = " ".join(_page(MONTHLY).stripped_strings)
    match = re.search(
        r"Implied ERP on (\w+ \d+, \d{4})\s*=\s*([\d.]+)\s*%\s*\(Trailing 12 month, with adjusted payout\)",
        text,
    )
    if not match:
        raise ValueError("missing adjusted payout ERP")
    stamp = datetime.strptime(match[1], "%B %d, %Y").date()
    value = float(match[2]) / 100
    if not 0 <= (today - stamp).days <= 45 or not 0 < value < 0.20:
        raise ValueError("stale or invalid monthly ERP")
    return dict(date=stamp.isoformat(), startErp=round(value, 6), source=MONTHLY)


def operating_beta(history: Path, market: Row, today: date) -> Row:
    """OLS with intercept using the prior 60 complete monthly return pairs."""
    prices = json.loads(history.read_text())
    stock, index = prices["ANET"], prices["^GSPC"]
    closes = {}
    for day in sorted(stock.keys() & index.keys()):
        closes[day[:7]] = day
    days = []
    for n in range(61, 0, -1):
        year, m = divmod(today.year * 12 + today.month - 1 - n, 12)
        day = closes[f"{year:04d}-{m+1:02d}"]
        if calendar.monthrange(year, m + 1)[1] - date.fromisoformat(day).day > 4:
            raise ValueError("incomplete closing month")
        days.append(day)

    def returns(series: Row) -> list[float]:
        if any(not number(series[d]) or series[d] <= 0 for d in days):
            raise ValueError("invalid close")
        return [series[b] / series[a] - 1 for a, b in zip(days, days[1:], strict=False)]

    x, y = returns(index), returns(stock)
    mx, my = mean(x), mean(y)
    ss = sum((v - mx) ** 2 for v in x)
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True)) / ss
    error = math.sqrt(
        sum((b - my - slope * (a - mx)) ** 2 for a, b in zip(x, y, strict=True)) / 58 / ss
    )
    ratio = market["marketCap"] / market["enterpriseValue"]
    if not (0.5 <= ratio <= 1.5 and 0 < slope * ratio < 4 and error < slope / 2):
        raise ValueError("unreliable operating beta")
    return dict(
        through=days[-1],
        months=60,
        equity=round(slope, 4),
        standardError=round(error, 4),
        startBeta=round(slope * ratio, 4),
    )


def peer_estimate(previous: Row, today: date) -> Row:
    """Refresh the complete four-company cross-section once per quarter."""
    cached = previous.get("peers", SEED)
    stamp = date.fromisoformat(cached["date"])
    if stamp > today:
        raise ValueError("future peer sample")
    if (today - stamp).days < 90:
        return dict(cached)
    import yfinance as yf

    configure_yfinance_cache(yf)
    betas = []
    for symbol in PEERS:
        info = yf.Ticker(symbol).info
        betas.append(round(info["beta"] * info["marketCap"] / info["enterpriseValue"], 6))
    return dict(date=today.isoformat(), source="Yahoo Finance", betas=betas)


def curve_inputs(config: Row, today: date, history: Path, auto: Row) -> Row:
    previous = config.get("derived", {}).get("rateSensitivity", {}).get("auto", {})
    alerts = auto["alerts"]
    curve = REFERENCE.copy()
    for key, fetch in (("annual", annual_estimate), ("monthly", monthly_estimate)):
        try:
            value = fetch(today)
        except (requests.RequestException, IndexError, ValueError):
            alerts[key] = f"{key.title()} source unavailable or stale, retry next sync"
            value = previous.get(key, {})
            if key == "annual" and value.get("through") != today.year - 1:
                continue
            if (
                key == "monthly"
                and not 0
                <= (today - date.fromisoformat(value.get("date", "0001-01-01"))).days
                <= 45
            ):
                continue
        auto[key] = value
        for field in ("rf", "erp", "startErp"):
            if field in value:
                curve[field] = value[field]
    try:
        auto["regression"] = operating_beta(history, config["market"], today)
        curve["startBeta"] = auto["regression"]["startBeta"]
    except (KeyError, TypeError, OSError, ValueError, ArithmeticError):
        alerts["regression"] = "Insufficient matched returns or imprecise beta"
    try:
        peers = peer_estimate(previous, today)
        if len(peers["betas"]) != 4 or not all(0 < b < 4 for b in peers["betas"]):
            raise ValueError("invalid peer set")
        auto["peers"] = peers
        curve["beta"] = round(median(peers["betas"]), 4)
    except Exception:
        # Yahoo errors vary by client version. Keep the thesis endpoint on outage.
        alerts["peers"] = "Peer sample unavailable, retry next sync"
    for key, applied in curve.items():
        if abs(applied - REFERENCE[key]) >= (0.15 if 'Beta' in key or key == 'beta' else 0.0025):
            alerts[key] = f"{key} {REFERENCE[key]:.5g} → {applied:.5g}"
    for key in ("rf", "erp"):
        ten = auto.get("annual", {}).get(key + "10")
        if ten is not None and abs(ten - curve[key]) >= 0.005:
            alerts[key + "Window"] = f"10y {ten:.2%} vs 20y {curve[key]:.2%}"
    auto["curve"] = curve
    return curve


def consensus_growth(market: Row, growth: Row, auto: Row) -> None:
    """Blend only one forward year, preserving the remaining growth horizon."""
    consensus = market.get("consensus") or {}
    current, following = (consensus.get(k) or {} for k in ("fy0", "fy1"))
    prior = model._to_finite(growth.get("nearTermCagr"))
    years = model._to_finite(growth.get("nearTermYears"))
    if prior is None or years is None or years < 1:
        return
    if any(eps_issue(row) or row["epsAvg"] <= 0 for row in (current, following)):
        auto["consensus"] = {"status": "missing paired EPS"}
        return
    forecast = following["epsAvg"] / current["epsAvg"] - 1
    if not math.isfinite(forecast):
        return
    estimate = auto["consensus"] = dict(prior=prior, fy1Growth=round(forecast, 6), applied=prior)
    gap = forecast - prior
    if consensus.get("asOf", market["marketDataUpdatedAt"]) != market["marketDataUpdatedAt"]:
        estimate["status"] = "stale consensus"
        return
    if abs(gap) >= 0.05:
        auto["alerts"]["growth"] = f"FY1 EPS growth {forecast:.1%} vs base {prior:.1%}"
    if any(
        not number(row.get("analysts"))
        or row["analysts"] < 5
        or not number(row.get("epsDispersionPct"))
        or not 0 <= row["epsDispersionPct"] <= 0.30
        for row in (current, following)
    ):
        estimate["status"] = "thin or dispersed consensus"
        return
    if abs(gap) > 0.25:
        estimate["status"] = "inconsistent growth"
        return
    # One quarter of the gap, at most five percentage points for FY1.
    first = prior + max(-0.05, min(0.05, gap / 4))
    value = ((1 + first) * (1 + prior) ** (years - 1)) ** (1 / years) - 1
    growth["nearTermCagr"] = estimate["applied"] = round(value, 8)
    estimate["status"] = "adopted"


def update_growth(config: Row, cases: Row, path: Path, today: date, auto: Row) -> None:
    posteriors, conflicts = proposals._collect_posterior_map(config, path, today)
    blocked = {(r["scenarioId"], r["parameter"]) for r in conflicts}
    for key, result in posteriors.items():
        sid, field = key
        if field not in ("nearTermCagr", "epsCagr", "exitPe") or sid not in cases:
            continue
        if (
            key == ("base", "exitPe")
            and (path.parent.parent / "exit-pe" / f"{config['symbol']}.json").is_file()
        ):
            auto["alerts"][
                "base.exitPe"
            ] = "Review posterior against the frozen exit P/E before adoption"
            continue
        growth = cases[sid]["valuation" if field == "exitPe" else "growth"]
        prior = growth.get(field)
        if not number(prior) or key in blocked or result["acceptedGroupCount"] < 2:
            continue
        candidate = result["posterior"]["mean"]
        limit = {"nearTermCagr": 0.05, "epsCagr": 0.02, "exitPe": 1.0}[field]
        if not number(candidate) or (field == "exitPe" and candidate <= 0):
            continue
        change = candidate - prior
        if abs(change) >= limit:
            auto["alerts"][f"{sid}.{field}"] = f"{sid} {field} {candidate:.3g} vs {prior:.3g}"
        growth[field] = round(prior + max(-limit, min(limit, change)), 8)
        sigma = result["posterior"].get("sigma")
        if number(sigma) and sigma > 0 and abs(change) <= limit:
            growth[field + "Sigma"] = sigma
        auto.setdefault("valuation" if field == "exitPe" else "growth", {})[f"{sid}.{field}"] = (
            dict(
                prior=prior,
                estimate=candidate,
                applied=growth[field],
                groups=result["acceptedGroupCount"],
            )
        )
    if blocked:
        auto["alerts"]["evidence"] = "Conflicting parameter observations excluded"
    if (
        "base.nearTermCagr" not in auto.get("growth", {})
        and ("base", "nearTermCagr") not in blocked
    ):
        if config.get("symbol") == "VT":
            if config.get("refresh", {}).get("eps", {}).get("status") == "paired sponsor inputs":
                auto["fundBasis"] = "paired sponsor inputs"
            else:
                auto["alerts"]["basis"] = "Review paired sponsor portfolio P/E and fund price"
        elif "refresh" in config:
            street = config["refresh"].get("matchedGrowth")
            if street is not None:
                growth = cases["base"]["growth"]
                growth["nearTermCagr"] = street
                auto["consensus"] = {"status": "matched fiscal anchor", "applied": street}
            else:
                auto["alerts"]["basis"] = "Review consensus fiscal period and EPS basis"
        else:
            consensus_growth(config["market"], cases["base"]["growth"], auto)


def update_probabilities(config: Row, cases: Row, path: Path, today: date, auto: Row) -> None:
    prior = {k: v["prob"] for k, v in cases.items()}
    _, signals = proposals._compute_evidence_and_checkpoint_tilt(
        config, path, today, unincorporated_only=True
    )
    # Separate event predictions from realized terminal scenarios. A small
    # number of event resolutions alone cannot establish scenario frequencies.
    tilt = 0.0
    if signals["resolvedPredictionCount"] >= 10:
        tilt += 0.35 * signals["predictionSurpriseMean"]
    if signals["recentEvidenceGroups"] >= 3:
        tilt += 0.45 * signals["evidenceDirectionSignal"]
    tilt = max(-0.2, min(0.2, tilt))
    floor = (
        proposals.BEAR_PROB_FLOOR_ETF
        if config["symbol"] == "VT"
        else proposals.BEAR_PROB_FLOOR_STOCK
    )
    proposed = proposals._apply_log_odds_tilt(prior, tilt, bear_floor=floor)
    gap = max(abs(prior[k] - proposed[k]) for k in prior)
    apply = abs(tilt) > 0 and 0 < gap <= 0.030001
    auto["probabilities"] = dict(
        prior=prior,
        estimate=proposed,
        applied=proposed if apply else prior,
        groups=signals["recentEvidenceGroups"],
        resolved=signals["resolvedPredictionCount"],
        status="adopted" if apply else "baseline",
    )
    if gap >= 0.019999:
        auto["alerts"]["odds"] = f"Scenario weight gap {gap:.1%}"
    if apply:
        for k, case in cases.items():
            case["prob"] = proposed[k]


def scenario_outcomes(
    config: Row, inputs: Row, outcomes: list[Row], data: Path, today: date, auto: Row
) -> list[Row]:
    active = deepcopy(model._active_scenarios(config))
    cases = {str(s.get("id")): s for s in active}
    if len(active) != 3 or set(cases) != {"bear", "base", "bull"}:
        auto["alerts"]["cases"] = "Unrecognized scenario set, using baseline"
        return outcomes
    path = evidence_dir(data) / f"{config['symbol']}.jsonl"
    try:
        update_growth(config, cases, path, today, auto)
        update_probabilities(config, cases, path, today, auto)
        result = model._build_scenario_outcomes(
            dict(config, scenarios=active),
            inputs["eps"],
            inputs["price"],
            inputs["horizon"],
            inputs["divRate"],
        )
        values = {s["id"]: s["terminalTotalValue"] for s in result or []}
        if result and values["bull"] > values["base"] > values["bear"]:
            return result
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError):
        pass
    auto.clear()
    auto["alerts"] = {"cases": "Invalid automatic scenarios, using baseline"}
    return outcomes
