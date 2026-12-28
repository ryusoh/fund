"""Deterministic fiscal paths for standard EPS × multiple scenarios.

A plan is authored once. The annual checkpoints, stage growth and optional
equivalent exit multiple are projections and may not be supplied twice.
"""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import date
from typing import Any

from scripts.analysis.valuation_consensus import Row, number

OUTPUTS = {"epsCagr", "nearTermCagr", "firstYearEps", "interimEps"}


def require(value: Any, reason: str) -> None:
    if not value:
        raise ValueError(reason)


def digest(data: Any) -> str:
    raw = json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def assumptions_key(config: Row) -> str:
    """Keep market refreshes, share ownership and generated estimates outside this key."""
    p = config["model"]["preferences"]
    return digest([config["symbol"], p, config["scenarios"]])


def _calendar(p: Row, plan: Row) -> list[str]:
    ends = plan["ends"]
    dates = list(map(date.fromisoformat, ends))
    reviews = list(map(date.fromisoformat, plan["reviewDates"]))
    require(
        len(dates) == p["horizon"] == len(reviews) and len(dates) > 1, "Incomplete annual calendar"
    )
    require(
        all(
            x.year + 1 == y.year and 350 <= (y - x).days <= 380
            for x, y in zip(dates, dates[1:], strict=False)
        ),
        "Invalid fiscal sequence",
    )
    require(all(e <= r for e, r in zip(dates, reviews, strict=True)), "Review before fiscal close")
    require(p.get("fiscalEnds", ends) == ends, "Conflicting fiscal calendars")
    if "baseEnd" in p["overrides"]:
        require(
            350 <= (dates[0] - date.fromisoformat(p["overrides"]["baseEnd"])).days <= 380,
            "First fiscal year misses base",
        )
    require(plan["currency"] == "USD" and plan["unit"] in ("share", "ADS"), "Unbridged units")
    if plan["unit"] == "ADS":
        require(
            number(plan.get("ordinaryPerADS")) and plan["ordinaryPerADS"] > 0, "Missing ADS ratio"
        )
    require(plan["intent"] in ("migration", "timing", "economics", "accounting"), "Missing intent")
    require(
        all(
            isinstance(plan.get(k), str) and plan[k].strip()
            for k in ("source", "basis", "reason", "parent")
        ),
        "Missing annual evidence or baseline",
    )
    require(p["overrides"].get("epsBasis", plan["basis"]) == plan["basis"], "Conflicting EPS basis")
    return list(ends)


def strip(config: Row) -> None:
    paths = config["model"].get("preferences", {}).get("annualPlan", {}).get("paths", {})
    if not paths:
        return
    for s in config["scenarios"]:
        if s["id"] in paths:
            for k in OUTPUTS:
                s["growth"].pop(k, None)
            if "exitEquityPerShare" in paths[s["id"]]:
                s["valuation"].pop("exitPe", None)


def _project(s: Row, path: Row, start: float, n: int) -> None:
    g = s["growth"]
    require(not OUTPUTS.intersection(g), "Annual path already supplies growth")
    values = path["eps"]
    require(len(values) == n and all(number(x) for x in values), "Incomplete annual EPS")
    require(number(start) and start > 0 and values[-1] > 0, "Invalid EPS denominator")
    near = g.get("nearTermYears", 0)
    require(number(near) and int(near) == near and 0 <= near < n, "Invalid stage length")
    pivot = values[int(near) - 1] if near else start
    require(pivot > 0, "Nonpositive stage boundary")
    if near:
        g["nearTermCagr"] = (pivot / start) ** (1 / near) - 1
        if near > 1 and values[0] > 0:
            g["firstYearEps"] = values[0]
    g["epsCagr"] = (values[-1] / pivot) ** (1 / (n - near)) - 1
    g["interimEps"] = values[:-1]
    if "exitEquityPerShare" in path:
        value = path["exitEquityPerShare"]
        require(
            "exitPe" not in s["valuation"]
            and number(value)
            and value > 0
            and not s["valuation"].get("exitCashPerShare"),
            "Conflicting exit values",
        )
        s["valuation"]["exitPe"] = value / values[-1]
    if "revenueB" in path:
        require(
            len(path["revenueB"]) == n and all(number(x) and x > 0 for x in path["revenueB"]),
            "Incomplete annual USD revenue",
        )


def project(config: Row) -> None:
    p = config["model"]["preferences"]
    if "annualPlan" not in p:
        return
    plan = p["annualPlan"]
    require(
        "burnIn" not in config["model"] and not config.get("refresh", {}).get("eventHold"),
        "Special model requires its own projection",
    )
    ends = _calendar(p, plan)
    paths = plan["paths"]
    cases = {s["id"]: s for s in config["scenarios"]}
    require(
        "base" in paths and paths.keys() <= cases.keys() and len(cases) == len(config["scenarios"]),
        "Invalid annual scenarios",
    )
    for sid, path in paths.items():
        if "exitEquityPerShare" in path:
            require(
                not p.get("dilutionRate") and not p.get("cashHaircut"),
                "Exit equity already includes shared adjustments",
            )
        _project(cases[sid], path, p["overrides"]["eps"], len(ends))


def verify(config: Row, previous: Row | None) -> None:
    """Check both static projection and the specific published parent of a revision."""
    current = config.get("model", {}).get("preferences", {}).get("annualPlan")
    old = (previous or {}).get("model", {}).get("preferences", {}).get("annualPlan")
    if current is None:
        require(old is None, "Cannot silently drop an annual plan")
        return
    replay = deepcopy(config)
    strip(replay)
    project(replay)
    require(replay["scenarios"] == config["scenarios"], "Annual projection drift")
    if previous and assumptions_key(previous) != assumptions_key(config):
        require(current["parent"] == assumptions_key(previous), "Stale assumptions parent")
        if current["intent"] in ("migration", "timing"):
            a_p = previous["model"]["preferences"]
            b_p = config["model"]["preferences"]
            require(
                {k: v for k, v in a_p.items() if k != "annualPlan"}
                == {k: v for k, v in b_p.items() if k != "annualPlan"},
                "Migration or timing changed shared pricing assumptions",
            )
            require(
                previous["model"]["preferences"]["horizon"] == len(current["ends"]),
                "Migration changed horizon",
            )
            if old:
                require(
                    all(old[k] == current[k] for k in ("ends", "basis", "unit", "reviewDates")),
                    "Migration changed fiscal path",
                )
                if current["intent"] == "migration":
                    require(old["paths"] == current["paths"], "Migration changed fiscal path")
            for a, b in zip(previous["scenarios"], config["scenarios"], strict=True):
                require(
                    (a["id"], a["prob"], a["valuation"]) == (b["id"], b["prob"], b["valuation"]),
                    "Migration changed probabilities or exit policy",
                )
                g = a["growth"]
                start = previous["model"]["preferences"]["overrides"]["eps"]
                n = g.get("nearTermYears", 0)
                terminal = (
                    start
                    * (1 + g.get("nearTermCagr", 0)) ** n
                    * (1 + g["epsCagr"]) ** (len(current["ends"]) - n)
                )
                if a["id"] in current["paths"]:
                    vals = current["paths"][a["id"]]["eps"]
                    if current["intent"] == "migration":
                        if "firstYearEps" in g:
                            require(
                                abs(g["firstYearEps"] - vals[0]) < 0.005,
                                "Changed first fiscal anchor",
                            )
                        if n:
                            require(
                                abs(start * (1 + g["nearTermCagr"]) ** n - vals[int(n) - 1])
                                < 0.005,
                                "Changed stage anchor",
                            )
                    require(
                        abs(terminal - current["paths"][a["id"]]["eps"][-1]) < 0.005,
                        "Migration changed terminal EPS",
                    )
                else:
                    require(g == b["growth"], "Migration changed an unplanned path")
