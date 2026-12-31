"""Frozen challengers for the prospective distribution study. No trading authority."""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean, median, stdev

from scripts.analysis import kelly_math as km
from scripts.analysis import parameter_proposals as proposals
from scripts.analysis.calibration_report import is_scorable_forecast, manual_forecasts
from scripts.analysis.scenario_math import compute_scenario_metrics, is_retired_scenario
from scripts.analysis.valuation_cycle import _read
from scripts.analysis.valuation_freshness import recent_filing
from scripts.analysis.valuation_inputs import evidence_dir
from scripts.analysis.valuation_learning import Row
from scripts.analysis.valuation_replay import _hash

VERSION = "inference-v1"
ARMS = ("authored", "history", "drivers", "evidence", "regime")


def _positive(x: object) -> bool:
    return km.is_finite_number(x) and x > 0


def rate(directory: Path, day: date) -> Row:
    path = directory.parent / "rf_daily_rates.csv"
    if not path.exists():
        return {}
    with path.open() as stream:
        rows = [
            r
            for r in csv.DictReader(stream)
            if day - timedelta(days=7) <= date.fromisoformat(r["date"]) < day
        ]
    if not rows:
        return {}
    row = max(rows, key=lambda r: r["date"])
    value = float(row["rf_annual"])
    if not math.isfinite(value) or value <= -1:
        raise ValueError("Invalid annual rate")
    return dict(date=row["date"], value=value)


def growth_samples(history: Row, day: date) -> list[float]:
    """One non-overlapping trailing EPS transition per approximately annual interval."""
    if history.get("epsPointInTimeCertified") is not True:
        return []
    rows = sorted(
        (date.fromisoformat(r["d"]), r["v"]) for r in history["eps"] if r["d"] <= str(day)
    )
    result = []
    while rows:
        end, y = rows.pop()
        while rows and (end - rows[-1][0]).days < 320:
            rows.pop()
        if not rows:
            break
        start, x = rows[-1]
        days = (end - start).days
        if days <= 410 and _positive(x) and _positive(y):
            result.append(math.log(y / x) * 365.25 / days)
    return result


def economics(rows: list[Row], day: date) -> Row:
    """Estimate annual driver changes from contiguous first filings in common units."""
    records = [r for r in rows if r["filed"] <= str(day)]
    if not records or (day - date.fromisoformat(records[-1]["filed"])).days > 400:
        return {}
    changes = []
    for a, b in reversed(list(zip(records, records[1:], strict=False))):
        if (
            b.get("comparativeMismatch")
            or b["filed"] <= a["filed"]
            or date.fromisoformat(b["start"]) - date.fromisoformat(a["end"]) != timedelta(days=1)
            or not all(_positive(r[k]) for r in (a, b) for k in ("revenue", "shares"))
            or not 2 / 3 <= b["shares"] / a["shares"] <= 1.5
        ):
            break
        changes.append(
            (
                math.log(b["revenue"] / a["revenue"]),
                b["margin"],
                math.log(b["shares"] / a["shares"]),
            )
        )
    if len(changes) < 3:
        return {}
    g, m, d = map(median, zip(*changes[:5], strict=True))
    last = records[-1]
    if min(m, last["margin"]) <= 0:
        return {}
    return dict(
        revenue=last["revenue"],
        shares=last["shares"],
        margin=m,
        initialMargin=last["margin"],
        revenueGrowth=math.expm1(g),
        shareGrowth=math.expm1(d),
        accession=last["accession"],
        n=min(len(changes), 5),
    )


def bridge(cfg: Row, day: date) -> Row:
    """Reconcile an optional dated, per-share normalization ledger."""
    ov = cfg["model"]["preferences"].get("overrides", {})
    reported = cfg["market"].get("eps")
    entries = ov.get("epsBridge")
    if entries and "baseEnd" in ov:
        point = cfg.get("refresh", {}).get("filedEps") or {}
        if (
            point.get("end") != ov["baseEnd"]
            or not recent_filing(cfg["symbol"], point.get("d"), day)
            or not (
                date.fromisoformat(ov["baseEnd"])
                <= date.fromisoformat(point["d"])
                <= date.fromisoformat(ov["epsAsOf"])
                <= day
            )
        ):
            raise ValueError("Unverified EPS filing period")
        reported = point.get("v")
    base = ov.get("eps", reported)
    result = dict(
        reported=reported,
        base=base,
        asOf=ov.get("epsAsOf"),
        status="review" if "eps" in ov else "market",
    )
    if entries:
        if not km.is_finite_number(reported) or any(
            not r["source"]
            or not r["basis"]
            or not km.is_finite_number(r["delta"])
            or date.fromisoformat(r["available"]) > day
            for r in entries
        ):
            raise ValueError("Unverified EPS bridge")
        rebuilt = reported + math.fsum(r["delta"] for r in entries)
        if not math.isclose(rebuilt, base, abs_tol=0.005):
            raise ValueError("EPS bridge mismatch")
        result.update(status="reconciled", entries=entries)
    return result


def reliability(cfg: Row, day: date) -> Row:
    """Only signed, pre-registered, resolved manual predictions inform direction."""
    grouped: dict[str, list[float]] = defaultdict(list)
    for p in manual_forecasts(cfg):
        if not is_scorable_forecast(p, day - timedelta(days=1)):
            continue
        if p.get("direction") in ("bullish", "bearish"):
            grouped[p.get("independenceGroup") or p["target_date"]].append(
                (p["outcome"] - p["probability"]) ** 2
            )
    errors = [mean(v) for v in grouped.values()]
    brier = (sum(errors) + 1) / (len(errors) + 4)
    return dict(groups=len(errors), shrunkBrier=brier, weight=max(0.0, 1 - 4 * brier))


def frozen_claims(state: Path, cfg: Row, day: date) -> Row:
    """Require a matching private origin and score, using the original sign and probability."""
    ledger = state.parent / "valuation_thesis"
    claims = []
    for pred in cfg.get("predictions", []):
        key = _hash({"symbol": cfg["symbol"], "id": pred["id"]})
        path = ledger / "plans" / f"{key}.json"
        if not path.exists():
            continue
        record = _read(path)
        score_path = ledger / "scores" / f"{record['digest']}.json"
        if not score_path.exists():
            continue
        score = _read(score_path)["snapshot"]
        origin = record["snapshot"]
        source = origin["source"]
        answer = score["answer"]
        if (
            score["origin"] != record["digest"]
            or score["observed"][:10] >= str(day)
            or source["symbol"] != cfg["symbol"]
            or pred.get("resolved") is not True
            or any(source[k] != pred[k] for k in ("claim", "target_date", "id"))
            or any(
                pred.get(k) != answer[k]
                for k in ("outcome", "resolved_date", "outcome_available_date")
            )
        ):
            continue
        claims.append(
            {**source, **answer, "resolved": True, "registered_date": origin["registeredAt"][:10]}
        )
    return {**cfg, "predictions": claims}


def cash_credit(cfg: Row, day: date) -> Row:
    market = cfg["market"]
    cash = market.get("netCashPerShare")
    proof = market.get("cashRecovery")
    if not proof or not _positive(cash):
        return {}
    if (
        not proof["source"]
        or date.fromisoformat(proof["available"]) > day
        or not all(
            km.is_finite_number(proof[k]) and proof[k] >= 0
            for k in ("restrictedPerShare", "taxPerShare")
        )
    ):
        raise ValueError("Invalid cash recovery")
    return dict(
        haircut=max(0.0, 1 - (proof["restrictedPerShare"] + proof["taxPerShare"]) / cash),
        proof=proof,
    )


def persistence(samples: list[float]) -> Row:
    """Choose a damped growth path from expanding-window, one-step absolute errors."""
    xs = samples[::-1]
    if len(xs) < 4:
        return {}
    errors = {}
    for life in (0.5, 1.0, 2.0, 4.0):
        rho = 0.5 ** (1 / life)
        errors[life] = [
            xs[i] - rho * xs[i - 1] - (1 - rho) * median(xs[:i]) for i in range(2, len(xs))
        ]
    best = min(errors, key=lambda k: mean(map(abs, errors[k])))
    return dict(halfLife=best, rmse=math.sqrt(mean(e**2 for e in errors[best])), trials=len(xs) - 2)


def _bounded(x: float, target: float, sigma: float | None) -> float:
    if sigma is None or not _positive(sigma):
        return x
    return x + max(-sigma, min(sigma, (target - x) / 2))


def _street(cfg: Row, day: date) -> Row:
    fy = (cfg["market"].get("consensus") or {}).get("fy1") or {}
    ov = cfg["model"]["preferences"].get("overrides", {})
    if not all(fy.get(k) for k in ("fiscalEnd", "basis", "baseEnd", "epsAvg")):
        return {}
    if fy["basis"] != ov.get("epsBasis", "reported" if "eps" not in ov else None):
        return {}
    start, end = map(date.fromisoformat, (fy["baseEnd"], fy["fiscalEnd"]))
    if not start <= day < end or not _positive(fy["epsAvg"]):
        return {}
    years = (end - start).days / 365.25
    return dict(years=years, eps=fy["epsAvg"], basis=fy["basis"])


def inputs(directory: Path, cfg: Row, now: datetime, panel: Row) -> Row:
    symbol = cfg["symbol"]
    day = now.date()
    path = directory / f"{symbol}.history.json"
    history = json.loads(path.read_text()) if path.exists() else {}
    if history and (history["symbol"] != symbol or datetime.fromisoformat(history["asOf"]) > now):
        raise ValueError("Mismatched or future history")
    samples = growth_samples(history, day)
    filings = economics(panel.get(symbol, {}).get("statements", []), day)
    path = evidence_dir(directory) / f"{symbol}.jsonl"
    post, conflicts = proposals._collect_posterior_map(cfg, path, day)
    tilt, signals = proposals._compute_evidence_and_checkpoint_tilt(cfg, path, day)
    return dict(
        bridge=bridge(cfg, day),
        cash=cash_credit(cfg, day),
        rate=rate(directory, day),
        drivers=filings,
        logGrowth=samples,
        fit=persistence(samples),
        street=_street(cfg, day),
        signals=signals,
        tilt=tilt,
        skill=reliability(cfg, day),
        posterior={f"{sid}.{param}": v["posterior"] for (sid, param), v in post.items()},
        conflicts=conflicts,
    )


def _anchor(info: Row, years: float) -> float | None:
    if info["drivers"]:
        d = info["drivers"]
        return (
            math.log((1 + d["revenueGrowth"]) / (1 + d["shareGrowth"]))
            + math.log(d["margin"] / d["initialMargin"]) / years
        )
    samples = info["logGrowth"]
    return median(samples) if len(samples) >= 3 else None


def _driver_eps(s: Row, years: float) -> float | None:
    d = s.get("drivers", {})
    if d.get("horizonYears") != years or not all(
        _positive(d.get(k)) for k in ("derivedRevenueB", "sharesM", "netMargin")
    ):
        return None
    return float(d["derivedRevenueB"] * 1000 * d["netMargin"] / d["sharesM"])


def _historical(g: Row, sid: str, info: Row, years: float) -> None:
    samples = info["logGrowth"]
    if len(samples) < 3:
        return
    g.pop("firstYearEps", None)  # This comparison estimates its own initial growth from history.
    g.pop("interimEps", None)
    center = median(samples)
    spread = median(abs(x - center) for x in samples) * 1.4826
    shock = {"bull": 1, "base": 0, "bear": -1}[sid] * spread
    fit = info["fit"]
    if fit and years > 1 and "nearTermYears" in g:
        g["nearTermYears"] = min(years - 1, max(1.0, fit["halfLife"]))
    for key in (["nearTermCagr", "epsCagr"] if g.get("nearTermYears") else ["epsCagr"]):
        rho = 0.5 ** (1 / fit["halfLife"]) if fit and key == "nearTermCagr" else 0.0
        target = math.expm1(center + rho * (samples[0] - center) + shock)
        shifted = _bounded(g[key], target, g.get(key + "Sigma"))
        g[key] = min(g[key], shifted) if sid == "bear" else shifted


def _path(s: Row, info: Row, years: float, arm: str, pe: Row) -> None:
    g, v = s["growth"], s["valuation"]
    sid = s["id"]
    early = g.get("nearTermYears", 0)
    if arm == "evidence":
        for k in ("nearTermCagr", "epsCagr", "exitPe"):
            post = info["posterior"].get(f"{sid}.{k}")
            if post and (k != "nearTermCagr" or early):
                field = v if k == "exitPe" else g
                field[k] = post["mean"]
                field[k + "Sigma"] = post["sigma"]
        return
    anchor = _anchor(info, years)
    if arm == "drivers":
        street = info["street"]
        if street and early and sid == "base":
            target = (street["eps"] / info["bridge"]["base"]) ** (1 / street["years"]) - 1
            g["nearTermCagr"] = _bounded(g["nearTermCagr"], target, g.get("nearTermCagrSigma"))
        endpoint = _driver_eps(s, years)
        if endpoint:
            first = info["bridge"]["base"] * (1 + g.get("nearTermCagr", 0)) ** early
            g["epsCagr"] = (endpoint / first) ** (1 / (years - early)) - 1
        elif anchor is not None:
            g["epsCagr"] = _bounded(g["epsCagr"], math.expm1(anchor), g.get("epsCagrSigma"))
        return
    _historical(g, sid, info, years)
    # Historical trailing P/E is comparable only on a reported earnings basis.
    multiple = pe.get({"bull": "peP75", "base": "peMedian", "bear": "peP25"}[sid])
    if info["bridge"]["status"] == "market" and multiple is not None and _positive(multiple):
        v["exitPe"] = _bounded(v["exitPe"], multiple, v.get("exitPeSigma"))


def regime(cfg: Row, periods: list[Row]) -> Row:
    base: Row = next((s for s in cfg["scenarios"] if s["id"] == "base"), {})
    family = proposals._macro_family(base.get("macroState"))
    rates = [
        p["inference"]["families"][family]
        for p in periods
        if p.get("inference", {}).get("version") == VERSION
        and family in p["inference"].get("families", {})
    ]
    return dict(family=family, lossRates=rates)


def _regime_mass(probs: Row, rates: list[float]) -> Row:
    # Only transfer probability between tails. One vote per disjoint period.
    if not rates:
        return probs
    bear = (4 * probs["bear"] + sum(rates)) / (4 + len(rates))
    tails = probs["bear"] + probs["bull"]
    bear = min(tails, max(proposals.BEAR_PROB_FLOOR_STOCK, bear))
    return dict(base=probs["base"], bear=bear, bull=tails - bear)


def challenger(cfg: Row, info: Row, arm: str) -> Row:
    model = deepcopy(cfg)
    prefs = model["model"]["preferences"]
    scenarios = [s for s in model["scenarios"] if not is_retired_scenario(s)]
    years = prefs["horizon"]
    if {s["id"] for s in scenarios} != {"bull", "base", "bear"} or len(scenarios) != 3:
        raise ValueError("Expected bull/base/bear")
    probs = {s["id"]: s["prob"] for s in scenarios}
    if arm == "evidence" and info["skill"]["weight"] and info["tilt"]:
        probs = proposals._apply_log_odds_tilt(
            probs,
            info["tilt"] * info["skill"]["weight"],
            bear_floor=proposals.BEAR_PROB_FLOOR_STOCK,
        )
    if arm == "regime":
        probs = _regime_mass(probs, info["regime"]["lossRates"])
    if arm == "drivers" and info["cash"] and prefs.get("cashHaircut"):
        prefs["cashHaircut"] = min(prefs["cashHaircut"], info["cash"]["haircut"])
    if arm == "drivers" and prefs.get("dilutionRate"):
        raise ValueError("Reconcile explicit dilution before per-share inference")
    for s in scenarios:
        s["prob"] = probs[s["id"]]
        if arm not in ("authored", "regime"):
            _path(s, info, years, arm, model["market"].get("historicalMultiples") or {})
    metrics = compute_scenario_metrics(model)
    if metrics is None:
        raise ValueError("Invalid inferred valuation")
    _, point, states = metrics
    if arm != "authored":
        original = compute_scenario_metrics(cfg)
        assert original is not None
        for i, s in enumerate(scenarios):
            if s["id"] == "bear" and states[i][1] > original[2][i][1]:
                old = next(
                    r for r in cfg["scenarios"] if r["id"] == "bear" and not is_retired_scenario(r)
                )
                s.update(growth=old["growth"], valuation=old["valuation"])
                adjusted = compute_scenario_metrics(model)
                assert adjusted is not None
                _, point, states = adjusted
    return dict(
        point=point,
        values=[x for _, x in states],
        mass=[p for p, _ in states],
        parameters=[{k: s[k] for k in ("id", "prob", "growth", "valuation")} for s in scenarios],
    )


def uncertainty(periods: list[Row]) -> Row:
    eligible = [
        p["inference"]["squaredError"]
        for p in periods
        if p.get("inference", {}).get("version") == VERSION and p["inference"].get("squaredError")
    ]
    if len(eligible) < 2:
        return {}
    return {k: math.sqrt(mean(r[k] for r in eligible)) for k in (*ARMS, "learned")}


def weights(periods: list[Row]) -> Row:
    """Use only previously observed, complete disjoint comparisons, with downside veto."""
    valid = [p["inference"] for p in periods if p.get("inference", {}).get("version") == VERSION]
    w = dict.fromkeys(ARMS, 0.0)
    w["authored"] = 1.0
    if valid:
        gains = {k: mean(p["crps"]["authored"] - p["crps"][k] for p in valid) for k in ARMS}
        for k in ARMS[1:]:
            robust = mean(p.get("leaveOneOutGain", {}).get(k, gains[k]) for p in valid)
            if (
                min(robust, gains[k]) > 0
                and sum(p["brier"][k] - p["brier"]["authored"] for p in valid) <= 0
            ):
                w[k] = len(valid) * gains[k]
        w["authored"] = 4 * max(gains.values()) or 1.0
    return {k: v / sum(w.values()) for k, v in w.items()}


def forecast(cfg: Row, info: Row, mix: Row) -> Row:
    arms = {k: challenger(cfg, info, k) for k in ARMS}
    pairs = [
        (mix[k] * p, x)
        for k, a in arms.items()
        for p, x in zip(a["mass"], a["values"], strict=True)
    ]
    years = cfg["model"]["preferences"]["horizon"]
    point = sum(p * (1 + x) ** years for p, x in pairs) ** (1 / years) - 1
    arms["learned"] = dict(values=[x for _, x in pairs], mass=[p for p, _ in pairs], point=point)
    sigma = km.compute_residual_volatility(cfg.get("risk", {}).get("volatility"), pairs)
    size = None
    intact = cfg.get("belief_state", {}).get("thesis_intact_probability")
    if sigma is not None and info["rate"] and (intact is None or intact >= 0.15):
        cap = cfg.get("position", {}).get("constraints", {}).get("maxWeight")
        scale = cfg["model"]["preferences"].get("kellyScale")
        brb = km.solve_brb_kelly(pairs, sigma, info["rate"]["value"])
        if brb is not None and all(km.is_finite_number(x) and 0 <= x <= 1 for x in (cap, scale)):
            size = min(cap, scale * brb)
    return dict(
        version=VERSION,
        inputs=info,
        arms=arms,
        weights=mix,
        conditionalSize=size,
        scenarioVolatility=km.compute_scenario_volatility(pairs),
        residualVolatility=sigma,
        logGrowthSD=stdev(info["logGrowth"]) if len(info["logGrowth"]) >= 3 else None,
    )


def panel_at(state: Path, now: datetime) -> Row:
    folder = state.parent / "valuation_drivers"
    for path in sorted(folder.glob("????????T*.json"), reverse=True):
        if path.stem <= now.strftime("%Y%m%dT%H%M%S%f"):
            data = json.loads(path.read_text())
            if data["asOf"] <= str(now.date()):
                return dict(issuers=data["issuers"], digest=_hash(data))
    return {}
