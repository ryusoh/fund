"""Review simultaneous earnings and multiple expansion on a dated equity basis."""

import math
from datetime import date

from scripts.analysis.kelly_math import _resolve_balance_adjustments
from scripts.analysis.research_evidence import source_ok, text
from scripts.analysis.scenario_math import _resolve_scenario_terminal_eps, is_retired_scenario
from scripts.analysis.valuation_consensus import Row, number


def _at_least(value: float, threshold: float) -> bool:
    return value >= threshold or math.isclose(value, threshold, rel_tol=1e-12)


def multiple_expands(pe: float, spot: float) -> bool:
    return _at_least(pe, 1.5 * spot)


def compare(ref: Row, terminal: float, selected: float) -> Row:
    """Keep the uncapped default visible even when an override resolves the risk."""
    if "gap" in ref:
        return {"gap": ref["gap"]}
    start, spot, default = (ref.get(k, 0) for k in ("reportedEps", "spot", "defaultPe"))
    if not all(number(x) and x > 0 for x in (start, spot, default, terminal, selected)):
        return {"gap": "need positive comparable EPS and equity multiples"}
    doubled = _at_least(terminal, 2 * start)
    return dict(
        symbol=ref["symbol"],
        observed=ref["observed"],
        years=ref["years"],
        reportedEps=start,
        terminalEps=terminal,
        epsFactor=terminal / start,
        spotPe=spot,
        unchangedPePrice=terminal * spot,
        defaultPe=default,
        defaultPeFactor=default / spot,
        defaultPrice=terminal * default,
        defaultFlag=doubled and multiple_expands(default, spot),
        selectedPe=selected,
        selectedPeFactor=selected / spot,
        selectedPrice=terminal * selected,
        selectedFlag=doubled and multiple_expands(selected, spot),
    )


def screen(config: Row, ref: Row, selected: float | None = None) -> Row:
    """Use the authored EPS basis or dated run rate, never a later quote or dividend."""
    if "defaultPe" not in ref:
        return {"gap": ref["gap"]}
    prefs = config["model"]["preferences"]
    cases = [s for s in config["scenarios"] if s["id"] == "base" and not is_retired_scenario(s)]
    if len(cases) != 1:
        return {"gap": "need one active base case"}
    base = cases[0]
    if selected is None:
        selected = base["valuation"].get("exitPe", ref["defaultPe"])
    eps = prefs.get("overrides", {}).get("eps")
    if eps is None or eps == "":
        eps = ref.get("marketEps", ref.get("reportedEps"))
    growth = base.get("growth", {})
    cagr = growth.get("epsCagr")
    years = ref["years"]
    adjustment = _resolve_balance_adjustments(prefs, {}, years)
    if not (number(eps) and eps > 0 and number(cagr) and cagr > -1 and adjustment):
        return {"gap": "need valid base EPS, growth and dilution"}
    terminal = _resolve_scenario_terminal_eps(eps, growth, cagr, years)
    if terminal is None:
        return {"gap": "invalid base earnings path"}
    return compare(ref, terminal / adjustment[0], selected)


def supported(note: Row, expansion: Row, today: date) -> bool:
    """Bind the source and post-exit assumptions to this exact decision."""
    return (
        isinstance(note, dict)
        and note.get("expansion") == expansion
        and source_ok(note, today)
        and text(note.get("reason"), 6)
        and text(note.get("falsifier"), 6)
        and all(
            number(note.get(k)) for k in ("sustainableGrowth", "reinvestmentRate", "cashConversion")
        )
        and note["sustainableGrowth"] > -1
    )
