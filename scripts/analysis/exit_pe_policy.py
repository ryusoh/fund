"""Base-case equity P/E at a dated underwriting decision. No intraday repricing."""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from pathlib import Path

from scripts.analysis import exit_expansion, exit_growth
from scripts.analysis import valuation_freshness as clocks
from scripts.analysis.research_evidence import source_ok, text
from scripts.analysis.scenario_math import is_retired_scenario
from scripts.analysis.valuation_consensus import Row, number
from scripts.analysis.xbrl_fundamentals import ADS_RATIOS
from scripts.utils import strict_json

# One completed episode slope median per other issuer, then median across issuers.
# The fit predates these decisions. See the research guide for the calibration recipe.
THROUGH = date(2026, 12, 14)
FIT: dict[tuple[float, str], tuple[int, float]] = {
    (5, "discount"): (74, 1.339074359050104),
    (5, "premium"): (76, 0.2846446096323033),
    (7, "discount"): (67, 1.5437775362366204),
    (7, "premium"): (72, 0.2223111568283765),
}


def estimate(spot: float, weekly: float, years: float, observed: date) -> Row:
    """Use the tested log-gap closure, with a weekly fallback for unsupported fits."""
    if not all(number(v) and 3 <= v <= 200 for v in (spot, weekly)):
        raise ValueError("invalid spot or weekly equity P/E")
    if not number(years) or years <= 0:
        raise ValueError("invalid exit horizon")
    side = "discount" if spot < weekly else "premium"
    n, slope = FIT.get((years, side), (0, 0)) if observed > THROUGH else (0, 0)
    weight = (n * min(1, max(0, slope)) + 10) / (n + 20) if n else 1.0
    return dict(
        method="partial" if n else "weekly",
        issuers=n,
        closure=weight,
        spot=spot,
        weekly=weekly,
        defaultPe=round(spot * (weekly / spot) ** weight, 6),
    )


def exclusion(config: Row) -> str:
    prefs = config["model"]["preferences"]
    if "fundSnapshot" in prefs or "burnIn" in config["model"]:
        return "fund or operating model"
    if config.get("refresh", {}).get("eventHold") or prefs.get("researchHold"):
        return "event or research hold"
    if "exitEquityPerShare" in prefs.get("annualPlan", {}).get("paths", {}).get("base", {}):
        return "annual plan sets equity"
    if prefs.get("overrides", {}).get("epsBasis", "reported") != "reported":
        return "separate earnings basis"
    if prefs.get("cashHaircut") or any(
        "exitCashPerShare" in s.get("valuation", {})
        for s in config["scenarios"]
        if s["id"] == "base"
    ):
        return "separate cash credit"
    return ""


def _unit(symbol: str) -> str:
    return "USD/ADS" if symbol in ADS_RATIOS else "USD/share"


def _available(config: Row, today: date, instant: datetime) -> bool:
    state = config.get("refresh")
    if state is None:
        return True
    try:
        observed = datetime.fromisoformat(state["observedAt"])
    except (TypeError, KeyError, ValueError):
        return False
    if observed.tzinfo is None or observed.date() > today:
        return False
    if instant.date() != today:
        # A date-only historical replay starts at the first observable instant.
        instant = max(observed, datetime.combine(today, datetime.min.time(), timezone.utc))
    return clocks.eligibility(config, instant).standard


def reference(config: Row, history: Row, today: date, *, instant: datetime | None = None) -> Row:
    """The certified 1,825-day band is in price units, using filing-date diluted EPS."""
    if reason := exclusion(config):
        return {"gap": reason}
    m = config["market"]
    prefs = config["model"]["preferences"]
    if not _available(config, today, instant or datetime.now(timezone.utc)):
        return {"gap": "unavailable valuation clock"}
    if (
        m.get("currency") != "USD"
        or prefs.get("overrides", {}).get("price") is not None
        or not clocks.recent(m.get("marketDataUpdatedAt"), today, 7)
        or not number(m.get("price"))
        or m["price"] <= 0
    ):
        return {"gap": "unavailable current USD market quote"}
    if (
        history.get("symbol") != config["symbol"]
        or history.get("priceBasis") != "rawClose"
        or history.get("priceBasisVerified") is not True
        or history.get("epsPointInTimeCertified") is not True
        or history.get("xbrlShareBasis", "USD/share") != _unit(config["symbol"])
    ):
        return {"gap": "unverified price or earnings basis"}
    if not clocks.recent(history.get("asOf"), today, 7):
        return {"gap": "unavailable weekly history clock"}
    prices, eps, bands = (history.get(k) or [] for k in ("prices", "eps", "peReferenceHistory"))
    if not prices or not eps or not bands:
        return {"gap": "missing weekly band or earnings"}
    band, point = bands[-1], eps[-1]
    day = clocks.day(band.get("d"))
    quote = date.fromisoformat(m["marketDataUpdatedAt"][:10])
    if (
        not day
        or not clocks.recent(day, today, 7)
        or day.isoformat() != prices[-1].get("d")
        or not clocks.recent(day, quote, 7)
        or not clocks.recent(
            point.get("d"), day, 425 if history.get("xbrlShareBasis") == "USD/ADS" else 210
        )
        or not all(
            number(v) and v > 0 for v in (point.get("v"), band.get("median"), prices[-1].get("c"))
        )
    ):
        return {"gap": "stale, unmatched or nonpositive filing and weekly band"}
    spot, weekly = m["price"] / point["v"], band["median"] / point["v"]
    if not 3 <= spot <= 200 or not 3 <= weekly <= 200:
        return {"gap": "P/E outside the calibration domain"}
    years = prefs.get("horizon", 5)
    return dict(
        symbol=config["symbol"],
        observed=str(quote),
        years=years,
        bandDate=str(day),
        epsDate=point["d"],
        reportedEps=point["v"],
        price=m["price"],
        bandPrice=band["median"],
        unit=history.get("xbrlShareBasis", "USD/share"),
        **({"marketEps": m["eps"]} if number(m.get("eps")) else {}),
        **estimate(spot, weekly, years, quote),
    )


# Issuer-weighted 10th and 90th percentiles of completed partial P/E error ratios.
# The second pair is a seven-year diagnostic, outside the five-year comparison.
_SHADOW_FACTORS = {
    5: (0.4592584342095645, 2.250863187312516),
    7: (0.5308428241599426, 2.4170905641594276),
}


def range_review(config: Row, ref: Row) -> Row:
    """Preserve prior relative distances around the uncapped default for review only."""
    if ref.get("method") != "partial":
        return {"gap": ref.get("gap", "no partial fit")}
    cases = [s for s in config["scenarios"] if not is_retired_scenario(s)]
    values = {s["id"]: s.get("valuation", {}) for s in cases}
    if (
        len(cases) != 3
        or set(values) != {"bear", "base", "bull"}
        or any("exitCashPerShare" in v for v in values.values())
    ):
        return {"gap": "need three comparable equity multiples"}
    prior = {name: v.get("exitPe") for name, v in values.items()}
    if not all(number(x) for x in prior.values()) or not (
        0 < prior["bear"] <= prior["base"] <= prior["bull"]
    ):
        return {"gap": "need positive ordered prior multiples"}
    base = ref["defaultPe"]
    recentered = {k: round(base * v / prior["base"], 6) for k, v in prior.items()}
    crossing = {}
    if base > prior["bull"] or base < prior["bear"]:
        boundary = "bull" if base > prior["bull"] else "bear"
        old = prior[boundary]
        crossing = dict(boundary=boundary, priorPe=old, defaultPe=base, turns=round(base - old, 6))
    lo, hi = _SHADOW_FACTORS[ref["years"]]
    return dict(
        prior=prior,
        recentered=recentered,
        crossing=crossing,
        shadow=dict(bear=round(base * lo, 6), base=base, bull=round(base * hi, 6)),
    )


def justified(note: Row, default: float, selected: float, today: date) -> bool:
    """Validate the signed P/E bridge, including its exact endpoints."""
    effects = note.get("effects")
    return bool(
        source_ok(note, today)
        and text(note.get("reason"), 6)
        and text(note.get("falsifier"), 6)
        and number(note.get("defaultPe"))
        and note["defaultPe"] == default
        and number(note.get("selectedPe"))
        and note["selectedPe"] == selected
        and isinstance(effects, list)
        and effects
        and all(
            isinstance(e, dict)
            and text(e.get("driver"), 2)
            and number(e.get("turns"))
            and e["turns"] != 0
            for e in effects
        )
        and math.isclose(
            math.fsum(e["turns"] for e in effects), selected - default, rel_tol=0, abs_tol=1e-6
        )
    )


def apply(config: Row, policy: Row, today: date) -> None:
    """Project a reviewed reference, keeping the authored exit as a parity check."""
    ref = policy["reference"]
    observed = date.fromisoformat(ref["observed"])
    years = config["model"]["preferences"]["horizon"]
    if (
        ref["symbol"] != config["symbol"]
        or ref["years"] != years
        or observed > today
        or not clocks.recent(ref["bandDate"], observed, 7)
        or not all(number(ref[k]) and ref[k] > 0 for k in ("reportedEps", "price", "bandPrice"))
        or ref["unit"] != _unit(config["symbol"])
        or not clocks.recent(
            ref["epsDate"],
            date.fromisoformat(ref["bandDate"]),
            425 if ref["unit"] == "USD/ADS" else 210,
        )
    ):
        raise ValueError("stale or mismatched base exit reference")
    calc = estimate(
        ref["price"] / ref["reportedEps"], ref["bandPrice"] / ref["reportedEps"], years, observed
    )
    if any(ref.get(k) != v for k, v in calc.items()):
        raise ValueError("changed base exit calculation")
    cases = {s["id"]: s["valuation"] for s in config["scenarios"] if not is_retired_scenario(s)}
    default = calc["defaultPe"]
    chosen = default
    if "override" in policy:
        note = policy["override"]
        chosen = note.get("selectedPe")
        if (
            not number(chosen)
            or chosen == default
            or not justified(note, default, chosen, observed)
        ):
            raise ValueError("base exit override needs a sourced, signed P/E bridge")
    if not 0 < cases["bear"]["exitPe"] <= chosen <= cases["bull"]["exitPe"]:
        raise ValueError(
            "base exit outside scenario range, reconcile the multiple before publication"
        )
    base = cases["base"]
    if not number(base.get("exitPe", chosen)) or base.get("exitPe", chosen) != chosen:
        raise ValueError("base exit differs from default or reviewed override")
    if exit_expansion.multiple_expands(chosen, calc["spot"]):
        expansion = exit_expansion.screen(config, ref, chosen)
        if "gap" in expansion:
            raise ValueError(expansion["gap"])
        if expansion["selectedFlag"] and not exit_expansion.supported(
            policy.get("jointExpansion", {}), expansion, observed
        ):
            raise ValueError("joint EPS and P/E expansion requires sourced operating evidence")
    base["exitPe"] = chosen


def _base(config: Row) -> Row:
    return next((s["valuation"] for s in config.get("scenarios", []) if s.get("id") == "base"), {})


def project(config: Row, output: Path, today: date, prior: Row) -> None:
    """The reviewed vintage is frozen. Today's market can only inform the next decision."""
    path = output.parents[2] / "valuation" / "exit-pe" / output.name
    if exclusion(config):
        return
    if path.is_file():
        apply(config, strict_json.loads(path.read_text()), today)
        return
    previous = prior.get("refresh", {}).get("estimates", {}).get("baseExit", {})
    if previous.get("reviewedOn"):
        raise ValueError("missing reviewed base exit policy")
    if _base(config) == _base(prior) and prior.get("scenarios"):
        return
    history = output.with_suffix(".history.json")
    if history.is_file() and config.get("market"):
        ref = reference(config, strict_json.loads(history.read_text()), today)
        if "defaultPe" in ref:
            raise ValueError("freeze an eligible base exit reference before publication")


def monitor(config: Row, history: Row, today: date, folder: Path) -> Row:
    fresh = reference(config, history, today)
    fresh["exitRange"] = range_review(config, fresh)
    fresh["jointExpansion"] = exit_expansion.screen(config, fresh)
    path = folder / "exit-pe" / (config["symbol"] + ".json")
    if path.is_file():
        decision = strict_json.loads(path.read_text())
        fresh.update(
            reviewedOn=decision["reference"]["observed"],
            reviewedDefault=decision["reference"]["defaultPe"],
            overridden="override" in decision,
        )
    elif "defaultPe" in fresh:
        config["refresh"]["issues"].append("freeze a base exit P/E at the next underwriting review")
    return fresh


def universe(folder: Path, today: date) -> list[Row]:
    rows = []
    for item in strict_json.loads((folder / "index.json").read_text())["tickers"]:
        symbol = item["symbol"]
        cfg = strict_json.loads((folder / f"{symbol}.json").read_text())
        hist = strict_json.loads((folder / f"{symbol}.history.json").read_text())
        ref = reference(cfg, hist, today)
        exit_range = range_review(cfg, ref)
        values = {
            s["id"]: s["valuation"]["exitPe"]
            for s in cfg["scenarios"]
            if not is_retired_scenario(s)
        }
        record = folder.parents[1] / "valuation" / "exit-pe" / f"{symbol}.json"
        policy = strict_json.loads(record.read_text()) if record.exists() else {}
        rows.append(
            dict(
                symbol=symbol,
                reference=ref,
                scenarios=values,
                reviewed=policy,
                exitRange=exit_range,
                postExitGrowth=exit_growth.report(cfg, today, exit_range),
                jointExpansion=exit_expansion.screen(cfg, ref),
            )
        )
    return rows


if __name__ == "__main__":
    folder = Path(__file__).resolve().parents[2] / "data" / "analysis"
    print(
        json.dumps(universe(folder, datetime.now(timezone.utc).date()), indent=2, allow_nan=False)
    )
