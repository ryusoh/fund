"""Common private valuation fields. Preserve business-specific numeric drivers by ID."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from typing import Any

from scripts.analysis.belief_gap import _is_retired_scenario
from scripts.analysis.valuation_consensus import Row, number

VERSION = 1
UNITS = {
    "prob": "fraction",
    "growth.nearTermYears": "years",
    "growth.nearTermCagr": "fraction",
    "growth.nearTermCagrSigma": "fraction",
    "growth.epsCagr": "fraction",
    "growth.epsCagrSigma": "fraction",
    "growth.firstYearEps": "USD/share",
    "valuation.exitPe": "multiple",
    "valuation.exitPeSigma": "multiple",
    "valuation.exitCashPerShare": "USD/share",
    "drivers.derivedRevenueB": "USD billions",
    "drivers.netMargin": "fraction",
    "drivers.sharesM": "million shares",
    "drivers.derivedEps": "USD/share",
    "drivers.horizonYears": "years",
    "preferences.horizon": "years",
    "preferences.overrides.eps": "USD/share",
    "preferences.overrides.epsBasis": "category",
    "preferences.cashHaircut": "fraction",
    "preferences.dilutionRate": "fraction",
}


def digest(data: object) -> str:
    raw = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def evidence_id(note: Row) -> str:
    """A note retains its identity when reordered, incorporated or retired."""
    return digest({k: v for k, v in note.items() if k not in {"valid_to", "incorporated_at"}})


def _leaves(obj: Any, prefix: str) -> Iterator[tuple[str, Any]]:
    if isinstance(obj, dict):
        for key, child in obj.items():
            yield from _leaves(child, f"{prefix}.{key}")
    elif isinstance(obj, list):
        for i, child in enumerate(obj):
            key = child.get("id", i) if isinstance(child, dict) else i
            yield from _leaves(child, f"{prefix}[{key}]")
    elif (
        number(obj)
        or prefix.endswith((".epsBasis", ".basis", ".epsAsOf", ".asOf"))
        or "fiscalEnds[" in prefix
        or ".ends[" in prefix
        or obj is None
    ):
        yield prefix, obj
    elif prefix in UNITS:
        raise ValueError(f"invalid numeric parameter {prefix}")


def _flatten(row: Row, sections: tuple[str, ...]) -> Row:
    result: Row = {}
    for section in sections:
        if section not in row:
            continue
        for key, value in _leaves(row[section], section):
            if key in result:
                raise ValueError(f"duplicate driver {key}")
            result[key] = value
    return result


def snapshot(config: Row) -> Row:
    """Normalize reviewed fields only. Exclude prices, holdings and generated decisions."""
    model = config.get("model", {})
    prefs = model.get("preferences", {})
    fields = {"shared": _flatten(model, ("preferences", "burnIn"))}
    retired = []
    for case in config["scenarios"]:
        name = case["id"]
        if _is_retired_scenario(case):
            retired.append(name)
        if name in fields:
            raise ValueError("duplicate scenario")
        fields[name] = _flatten(case, ("prob", "growth", "valuation", "drivers"))
    return dict(
        version=VERSION,
        symbol=config["symbol"],
        modelVersion=model.get("version"),
        retired=retired,
        fund="fundSnapshot" in prefs,
        projected="burnIn" in model or "annualPlan" in prefs,
        basis=prefs.get("overrides", {}).get("epsBasis")
        or prefs.get("annualPlan", {}).get("basis"),
        fields=fields,
    )


def units(field: str) -> str:
    if field.endswith(".valueB"):
        return "USD billions"
    if "interimEps[" in field or ".eps[" in field:
        return "USD/share"
    return UNITS.get(field, "model-specific")


def _status(new: Row, case: str, field: str) -> str:
    fields = new["fields"].get(case)
    if fields is None:
        return "removed"
    if field in fields:
        return "present" if fields[field] is not None else "unknown"
    if case in new["retired"] or (new["fund"] and field.startswith("drivers.")):
        return "notApplicable"
    if new["projected"] and field in {"growth.epsCagr", "valuation.exitPe", "drivers.derivedEps"}:
        return "projected"
    if field in {
        "growth.firstYearEps",
        "valuation.exitCashPerShare",
        "preferences.cashHaircut",
        "preferences.dilutionRate",
    }:
        return "optional"
    return "absent"


def compare(old: Row, new: Row) -> Iterator[Row]:
    """Each row stores an observed value, an addition/removal, or an explicit coverage gap."""
    left, right = old.get("fields", {}), new.get("fields", {})
    for case in sorted(left.keys() | right.keys()):
        before, after = left.get(case, {}), right.get(case, {})
        required = {k for k in UNITS if k.startswith("preferences.") == (case == "shared")}
        for field in sorted(before.keys() | after.keys() | required):
            a, b = before.get(field), after.get(field)
            yield dict(
                scenario=case,
                field=field,
                unit=units(field),
                previous=a,
                value=b,
                changed=a != b or (field in before) != (field in after),
                present=field in after,
                status=_status(new, case, field),
            )
