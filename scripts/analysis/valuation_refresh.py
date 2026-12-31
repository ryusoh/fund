"""Compute daily references without changing authored scenarios or resolved forecasts."""

from __future__ import annotations

import hashlib
import json
import math
import re
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from statistics import median
from typing import Any

from scripts.analysis import burn_in, exit_growth, exit_pe_policy
from scripts.analysis import valuation_freshness as clocks
from scripts.analysis import valuation_inference as inference
from scripts.analysis.calibration_report import (
    is_checkpoint_prediction,
    is_scorable_forecast,
    manual_forecasts,
)
from scripts.analysis.guidance_calibration import evaluate_guidance_calibration
from scripts.analysis.kelly_math import is_finite_number as finite
from scripts.analysis.valuation_anchors import exit_growth_context
from scripts.analysis.valuation_inputs import valuation_dir
from scripts.analysis.valuation_snapshot import Stages
from scripts.analysis.verify_thesis import check_eps_adjustments

Row = dict[str, Any]


def revenue(leg: Row) -> float:
    """Allow only typed formulas. Config strings are never evaluated as code."""
    f = leg["formula"]
    x = leg["inputs"]
    if not all(finite(n) for n in x.values()):
        raise ValueError("Invalid input")
    if f in ("networkB", "edgeB", "netB"):
        return float(x[f])
    if f == "fy2031B + increment2032B + increment2033B":
        return float(x["fy2031B"] + x["increment2032B"] + x["increment2033B"])
    if f == "volumeRmbB * rate / rmbPerUsd" and x["rmbPerUsd"] > 0:
        return float(x["volumeRmbB"] * x["rate"] / x["rmbPerUsd"])
    if f in ("close * externalB", "unitsM * aspK"):
        a, b = f.split(" * ")
        return float(x[a] * x[b])
    m = re.fullmatch(r"(fy\d+(?:Est)?B|baseB) \* \(1 \+ cagr\)\^(\d{1,2})", f)
    if not m or x["cagr"] <= -1:
        raise ValueError("Unverified formula")
    return float(x[m[1]] * (1 + x["cagr"]) ** int(m[2]))


def rebuild(d: Row) -> Row:
    legs = d["revenueBuild"]
    values = [revenue(leg) for leg in legs]
    total = math.fsum(values)
    eps = total * d["netMargin"] * 1000 / d["sharesM"]
    if not legs or d["sharesM"] <= 0 or not math.isfinite(eps):
        raise ValueError("Invalid driver economics")
    aligned = all(
        math.isclose(v, leg["valueB"], abs_tol=0.005001)
        for v, leg in zip(values, legs, strict=True)
    )
    aligned &= math.isclose(total, d["derivedRevenueB"], abs_tol=0.005 * len(legs))
    aligned &= math.isclose(eps, d["derivedEps"], abs_tol=0.01, rel_tol=0.005)
    return dict(revenueB=round(total, 6), eps=round(eps, 6), aligned=aligned)


def register(cfg: Row, today: date) -> None:
    """Preserve the first observed forecast. Never infer the outcome publication date."""
    ledger = cfg.setdefault("forecastOrigins", {})
    unsigned = 0
    seen: set[str] = set()
    for p in cfg.get("predictions", []):
        if is_checkpoint_prediction(p):
            continue
        key = p["id"]
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError("Invalid or duplicate forecast ID")
        seen.add(key)
        target = clocks.day(p.get("target_date"))
        fields = {
            k: p.get(k)
            for k in ("claim", "probability", "target_date", "direction", "independenceGroup")
        }
        if (
            target
            and target > today
            and p.get("resolved") is False
            and all(
                p.get(k) is None for k in ("outcome", "outcome_available_date", "resolved_date")
            )
        ):
            registered = clocks.day(p.get("registered_date", str(today)))
            if registered is None or registered > today:
                raise ValueError("Invalid or future forecast registration")
            ledger.setdefault(
                key,
                dict(
                    observed=str(today),
                    registered=p.get("registered_date", str(today)),
                    fields=fields,
                ),
            )
            p.setdefault("registered_date", ledger[key]["observed"])
        if key in ledger and (
            ledger[key]["fields"] != fields or p.get("registered_date") != ledger[key]["registered"]
        ):
            raise ValueError("Registered forecast changed. Preserve the original and use a new id")
        unsigned += p.get("direction") not in ("bearish", "bullish")
    invalid = sum(
        bool(p.get("resolved") and not is_scorable_forecast(p, today))
        for p in manual_forecasts(cfg)
    )
    if invalid or unsigned:
        cfg["refresh"]["issues"].append(
            f"forecasts need review ({invalid} unscorable, {unsigned} unsigned)"
        )


def _burn_in_reference(model: Row, scenario: Row) -> Row:
    """Rebuild from operating inputs including the shared fleet, cash and fade."""
    projected = deepcopy(scenario)
    burn_in.project(model, projected)
    d = projected["drivers"]
    return dict(revenueB=d["derivedRevenueB"], eps=d["derivedEps"], aligned=projected == scenario)


# The dated FY2031 operating bridge in docs/thesis/TSM.md at ce36ff4e3
# predates required driver dates. Only the original complete block qualifies.
DRIVER_ORIGINS = {
    (
        "TSM",
        "base",
        "ee090b22627c1ab4e18bd4a60a904630609ace4e27826b27ba29a559ee6fe6b4",
    ): "2026-12-24",
}


def driver_date(symbol: str, scenario: str, drivers: Row) -> str | None:
    if "asOf" in drivers:
        return str(drivers["asOf"])
    payload = json.dumps(drivers, sort_keys=True, separators=(",", ":")).encode()
    return DRIVER_ORIGINS.get((symbol, scenario, hashlib.sha256(payload).hexdigest()))


def _review_drivers(cfg: Row, today: date) -> None:
    state = cfg["refresh"]
    results = state["drivers"] = {}
    for s in cfg["scenarios"]:
        if str(s.get("name", "")).upper().startswith("RETIRED"):
            continue
        operating = "burnIn" in cfg["model"]
        overrides = cfg["model"].get("preferences", {}).get("overrides") or {}
        # A dated balance replaces market cash when operating EPS excludes interest.
        scenario_cash = overrides.get("epsBasis") in (
            "operatingExInterest",
            "taxedOperating",
        ) and finite(s["valuation"].get("exitCashPerShare"))
        if (
            set(s) - {"id", "name", "notes", "macroState", "prob", "growth", "valuation", "drivers"}
            or set(s["growth"])
            - {"firstYearEps"}
            - {"nearTermYears", "nearTermCagr", "nearTermCagrSigma", "epsCagr", "epsCagrSigma"}
            - (
                {"interimEps"}
                if operating
                or s["id"]
                in cfg["model"].get("preferences", {}).get("annualPlan", {}).get("paths", {})
                else set()
            )
            or set(s["valuation"])
            - {"exitPe", "exitPeSigma"}
            - ({"exitCashPerShare"} if operating or scenario_cash else set())
        ):
            state["issues"].append("unclassified scenario fields")
        d = s.get("drivers")
        if not d:
            continue
        try:
            result = results[s["id"]] = (
                _burn_in_reference(cfg["model"], s) if operating else rebuild(d)
            )
            stamp = driver_date(cfg["symbol"], s["id"], d)
            if stamp and "asOf" not in d:
                result["sourceDate"] = stamp
            if result["aligned"] and clocks.recent(stamp, today, 120):
                continue
        except (ValueError, KeyError, TypeError, ArithmeticError):
            pass
        state["issues"].append(f"{s['id']} driver dates, formula or totals require review")


def _fund_basis(prefs: Row, today: date) -> bool:
    """Reproduce look-through units from one dated fund snapshot."""
    ov = prefs["overrides"]
    pair = prefs.get("fundSnapshot")
    if not isinstance(pair, dict):
        return False
    day = clocks.day(pair.get("asOf"))
    reviewed = clocks.day(pair.get("reviewed"))
    price, pe, units = pair.get("price"), pair.get("portfolioPe"), ov.get("eps")
    return bool(
        day
        and reviewed
        and day <= reviewed <= today
        and clocks.recent(day, today, 95)
        and day == clocks.day(pair.get("priceDate")) == clocks.day(ov.get("epsAsOf"))
        and pair.get("currency") == "USD"
        and all(isinstance(pair.get(k), str) and pair[k].strip() for k in ("source", "priceSource"))
        and all(finite(n) and n > 0 for n in (price, pe, units))
        and math.isclose(pair["price"] / pair["portfolioPe"], units, abs_tol=0.000001)
    )


def _review_basis(cfg: Row, today: date) -> None:
    state = cfg["refresh"]
    prefs = cfg["model"]["preferences"]
    ov = prefs["overrides"]
    try:
        state["eps"] = inference.bridge(cfg, today)
        state["cash"] = inference.cash_credit(cfg, today)
        if any(c["status"] in ("WARN", "FAIL") for c in check_eps_adjustments(cfg)):
            raise ValueError("Adjustment mismatch")
        if any(not clocks.recent(e["available"], today, 120) for e in ov.get("epsBridge", [])):
            raise ValueError("Stale bridge")
        if prefs.get("cashHaircut", 0) > 0 and (
            not state["cash"]
            or not clocks.recent(state["cash"]["proof"]["available"], today, 120)
            or prefs["cashHaircut"] > state["cash"]["haircut"]
        ):
            raise ValueError("Unverified recovery")
    except (ValueError, KeyError, TypeError, ArithmeticError):
        state["issues"].append("unreconciled EPS or cash recovery")
        clocks.constrain(state, today)
        return
    if cfg["symbol"] == "VT":
        if _fund_basis(prefs, today):
            state["eps"]["status"] = "paired sponsor inputs"
        else:
            state["issues"].append("review paired sponsor portfolio P/E and fund price")
    elif state["eps"]["status"] == "review":
        state["issues"].append("review normalized EPS basis and adjustments")


def prepare(cfg: Row, directory: Path, today: date) -> None:
    state = cfg["refresh"]
    state["manualReview"] = [
        "model.preferences.horizon",
        "model.preferences.benchmark",
        "model.preferences.riskFreeRate",
        "model.preferences.kellyScale",
        "model.preferences.targetCagr",
        "position.constraints",
        "belief_state",
        "scenarios.*.prob",
        "scenarios.*.macroState",
        "scenarios.*.growth",
        "scenarios.*.valuation",
    ]
    if "annualPlan" in cfg["model"]["preferences"]:
        state["manualReview"].append("model.preferences.annualPlan")
    state["manualReview"].extend(
        "model.preferences.overrides." + key for key in cfg["model"]["preferences"]["overrides"]
    )
    for s in cfg["scenarios"]:
        if s.get("drivers"):
            state["manualReview"].extend(
                f"scenarios.{s['id']}.drivers.{key}"
                for key in s["drivers"]
                if key not in ("derivedRevenueB", "derivedEps")
            )
    for key in ("predictions", "guidance_history"):
        if cfg.get(key):
            state["manualReview"].append(key)
    filing_review(cfg, directory, today)
    register(cfg, today)
    _review_drivers(cfg, today)
    _review_basis(cfg, today)
    symbol = cfg["symbol"]
    event_path = valuation_dir(directory) / "events" / f"{symbol}.json"
    if event_path.exists() or symbol == "MRVL":
        plan = json.loads(event_path.read_text()) if event_path.exists() else {}
        deadline = clocks.day(plan.get("reviewBy"))
        valid = plan.get("symbol") == symbol and plan.get("eps") == state.get("eps", {}).get("base")
        state["manualReview"].append(f"valuation/events/{symbol}.json")
        state["eventHold"] = True
        clocks.constrain(state, deadline if valid and deadline else today)
        clocks.constrain(state, today, sizing_only=True)
        state["issues"].append("event hold: review branch odds, ownership, distributions and exits")
    if not any(not str(s.get("name", "")).upper().startswith("RETIRED") for s in cfg["scenarios"]):
        clocks.constrain(state, today)
        state["issues"].append("retired thesis")


def estimate(
    cfg: Row,
    history: Row,
    annual: list[Row] | None = None,
    *,
    stages: Stages | None = None,
    previous: Row | None = None,
    directory: Path | None = None,
) -> None:
    state = cfg["refresh"]
    today = date.fromisoformat(state["observedAt"][:10])
    guide = evaluate_guidance_calibration(cfg, include_raised=False)
    if guide:
        state["guidance"] = {
            k: guide[k] for k in ("sampleCount", "shrunkRatio", "openGuide", "cadence")
        }
    if any(i.get("status") in ("open", "raised_guide") for i in cfg.get("guidance_history", [])):
        state["issues"].append("confirm guidance outcomes at next release")
    samples = inference.growth_samples(history, today) if state.get("filingThrough") else []
    estimate: Row = dict(
        annual=inference.economics(annual or [], today),
        persistence=inference.persistence(samples),
        skill=inference.reliability(cfg, today),
    )
    state["estimates"] = estimate
    if len(samples) >= 3:
        center = median(samples)
        estimate.update(
            logGrowth=center, logGrowthSigma=1.4826 * median(abs(x - center) for x in samples)
        )
    m = cfg["market"]
    pe = m.get("historicalMultiples") or {}
    if pe.get("sampleCount", 0) >= 24:
        estimate["reportedPe"] = {k: pe[k] for k in ("peP25", "peMedian", "peP75")}
    if m.get("netShareChange3y") is not None:
        estimate["netIssuance"] = m["netShareChange3y"]
    permitted = clocks.permitted(
        cfg, "valuation", datetime.fromisoformat(state["observedAt"])
    ) and not state.get("eventHold")
    if permitted and directory is not None:
        estimate["baseExit"] = exit_pe_policy.monitor(cfg, history, today, valuation_dir(directory))
    estimate["postExitGrowth"] = exit_growth.report(
        cfg,
        today,
        estimate.get("baseExit", {}).get("exitRange", {}),
        exit_growth_context(cfg, annual or [], today),
    )
    if not permitted:
        return
    from scripts.analysis.belief_gap import _compute_ex_cash_sotp

    estimate["exCash"] = _compute_ex_cash_sotp(cfg, m["price"])
    street = fiscal_anchor(cfg, today)
    if not street and m.get("consensus") and cfg["symbol"] != "VT":
        state["issues"].append("verify consensus fiscal year and earnings basis")
    for arm in ("drivers", "history"):
        if arm == "drivers" and any("driver dates" in msg for msg in state["issues"]):
            continue
        info = dict(
            bridge=state["eps"],
            cash=state["cash"],
            drivers=estimate["annual"],
            street=street,
            logGrowth=samples,
            fit=estimate["persistence"],
        )
        if (
            stages
            and stages.unchanged(arm, [stages.keys["valuation"], info, pe])
            and previous
            and arm in previous
        ):
            estimate[arm] = previous[arm]
            continue
        try:
            estimate[arm] = inference.challenger(cfg, info, arm)
        except (ValueError, KeyError, TypeError, ArithmeticError):
            state["issues"].append(f"{arm} comparison unavailable")


def fiscal_anchor(cfg: Row, today: date) -> Row:
    """An issuer-reviewed mapping must agree with the current vendor period."""
    cfg["refresh"].pop("matchedGrowth", None)
    cfg["refresh"].pop("comparableGrowth", None)
    if cfg["symbol"] == "VT":
        return {}
    prefs = cfg["model"]["preferences"]
    ov = prefs["overrides"]
    market = cfg["market"]
    cons = market.get("consensus") or {}
    fy = cons.get("fy1", {})
    zero = cons.get("fy0", {})
    estimates = cfg["refresh"]["estimates"]
    if all(finite(r.get("epsAvg")) and r["epsAvg"] > 0 for r in (zero, fy)):
        estimates["pairedVendorGrowth"] = round(fy["epsAvg"] / zero["epsAvg"] - 1, 6)
    contract = prefs.get("consensusAnchor") or {}
    start = clocks.day(ov.get("baseEnd"))
    end = clocks.day(fy.get("fiscalEnd"))
    if not (
        end
        and start
        and start <= today < end
        and end == clocks.day(contract.get("fiscalEnd"))
        and clocks.recent(ov.get("epsAsOf"), today, 120)
        and contract.get("basis")
        and contract["basis"] == ov.get("epsBasis")
        and fy.get("vendorMethodology") in (None, "gaap", "normalized")
        and fy.get("vendorMethodology") == contract.get("vendorMethodology")
        and (
            fy.get("vendorMethodology") != "normalized"
            or cfg["refresh"].get("eps", {}).get("status") == "reconciled"
        )
        and contract.get("currency") == market["currency"] == "USD"
        and contract.get("source")
        and clocks.recent(contract.get("reviewed"), today, 120)
        and clocks.recent(cons.get("asOf"), today, 1)
        and finite(fy.get("epsAvg"))
        and fy["epsAvg"] > 0
        and finite(ov.get("eps"))
        and ov["eps"] > 0
        and finite(fy.get("analysts"))
        and fy["analysts"] >= 5
        and finite(fy.get("epsDispersionPct"))
        and 0 <= fy["epsDispersionPct"] <= 0.30
    ):
        return {}
    years = (end - start).days / 365.25
    growth: Row = next((s["growth"] for s in cfg["scenarios"] if s["id"] == "base"), {})
    if not math.isclose(years, growth.get("nearTermYears", 0), abs_tol=0.05):
        return {}
    plan = prefs.get("annualPlan")
    if plan and (
        str(end) not in plan["ends"]
        or plan["ends"].index(str(end)) + 1 != growth["nearTermYears"]
        or plan["unit"] != contract.get("unit")
        or plan["basis"] != contract["basis"]
    ):
        return {}
    rate = (fy["epsAvg"] / ov["eps"]) ** (1 / growth["nearTermYears"]) - 1
    cfg["refresh"]["comparableGrowth"] = dict(
        rate=round(rate, 8),
        end=str(end),
        years=growth["nearTermYears"],
        eps=fy["epsAvg"],
        basis=contract["basis"],
        asOf=cons["asOf"],
        start=str(start),
        initial=ov["eps"],
    )
    if abs(rate - growth["nearTermCagr"]) > 0.05:
        cfg["refresh"]["issues"].append("fiscal anchor drift exceeds five points")
        return {}
    cfg["refresh"]["matchedGrowth"] = round(rate, 8)
    return dict(
        earliest=str(start),
        fiscalEnd=str(end),
        basis=contract["basis"],
        eps=fy["epsAvg"],
        years=years,
    )


def filing_review(cfg: Row, directory: Path, today: date) -> None:
    path = directory / "event_flags.json"
    state = cfg["refresh"]
    if cfg["symbol"] == "VT":
        return
    data = json.loads(path.read_text()) if path.exists() else {}
    if (
        data.get("edgarSkippedReason")
        or not clocks.recent(data.get("generatedAt"), today, 1)
        or any(r["ticker"] == cfg["symbol"] for r in data.get("errors", []))
    ):
        state["issues"].append("filing scan unavailable")
        clocks.constrain(state, today, sizing_only=True)
    pending = set(cfg.get("pendingReports", []))
    reviewed = {i.get("url") for i in cfg.get("reviewed_filings", []) if i.get("reviewed_date")}
    for item in data.get("flags", []):
        if item["ticker"] != cfg["symbol"] or item["kind"] != "filing":
            continue
        if item["form"] in ("10-Q", "10-K", "20-F", "40-F"):
            pending.add(item["url"])
        else:
            state["issues"].append("review new corporate filing")
    cfg["pendingReports"] = sorted(pending - reviewed)
    if cfg["pendingReports"]:
        state["issues"].append("new periodic filing requires reconciliation")
        clocks.constrain(state, today)


def review_summary(directory: Path) -> str:
    growth = []
    lines = [
        "### Valuation inputs",
        "",
        "Review scenario odds, growth duration, exit multiples, uncertainty, survival, exposure caps and policy hurdles at each listed review. Driver inputs include segment mix, future margins and dilution. Held event forecasts require separate clearance.",
        "",
        "| Ticker | Review by | Drivers | Annual observations | Review queue |",
        "|---|---|---:|---:|---|",
    ]
    for ticker in json.loads((directory / "index.json").read_text())["tickers"]:
        sym = ticker["symbol"]
        cfg = json.loads((directory / f"{sym}.json").read_text())
        state = cfg["refresh"]
        due = (cfg.get("decision_journal") or [{}])[-1].get("review_date", "missing")
        n = state["estimates"]["annual"].get("n", 0)
        if report := state["estimates"].get("postExitGrowth"):
            growth.append(exit_growth.summary(sym, report))
        lines.append(
            f"| {sym} | {due} | {len(state['drivers'])} | {n} | {' · '.join(dict.fromkeys(state['issues'])) or 'scheduled review'} |"
        )
    if growth:
        lines.extend(
            [
                "",
                "### Implied annual EPS growth for ten years after exit (advisory)",
                "",
                "Arrows show the effect of removing identified embedded assets. Mechanical warnings use unadjusted P/Es.",
                "",
                "| Ticker | Bear | Base | Bull | Mechanical warnings |",
                "|---|---:|---:|---:|---|",
                *growth,
            ]
        )
    return "\n".join(lines)
