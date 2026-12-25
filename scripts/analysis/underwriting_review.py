"""Reproduce a private thesis archive before independent review and sizing."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from pathlib import Path

from scripts.analysis.underwriting import CASES, evaluate, fraction, need, validate
from scripts.analysis.underwriting_validation import attribute, backtest, present, reverse
from scripts.analysis.valuation_anchors import audit, review
from scripts.analysis.valuation_consensus import Row
from scripts.analysis.valuation_scorecard import registration_blends

ROLES = ("bull", "bear", "accounting", "industry", "valuation", "replication")


def digest(payload: Row) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()


def register(reference: Row, config: Row, proposal: Row) -> Row:
    plan = proposal["underwriting"]
    validate(plan)
    need(plan["asOf"] == reference["observed"], "wrong registration date")
    need(
        config["market"]["price"] == reference["price"]
        and config["market"]["marketDataUpdatedAt"] == reference["priceAsOf"],
        "market changed since preparation",
    )
    value = evaluate(plan, config, reference["price"])
    for end, row, annual in zip(
        reference["ends"], proposal["path"], value["annual"]["base"][:5], strict=True
    ):
        need(date.fromisoformat(end).year == annual["year"], "fiscal mismatch")
        for k in ("shares", "revenue", "netMargin", "operatingMargin", "ocf", "capex"):
            need(math.isclose(row[k], annual[k], abs_tol=1e-9), f"path mismatch: {k}")
    return dict(
        plan=plan,
        frozenConfig=config,
        valuation=value,
        price=reference["price"],
        observed=plan["asOf"],
        symbol=plan["symbol"],
    )


def conflicts(plan: Row, shared: list[Row]) -> list[str]:
    holds = []
    for y in plan["cases"]["base"]["years"]:
        for key, line in y["segments"].items():
            if "tam" not in line:
                continue
            scope = plan["drivers"][key]["scope"]
            matches = [r for r in shared if r["scope"] == scope and r["year"] == y["year"]]
            seen = {plan["symbol"]}
            share = line["share"] * line["addressable"]
            for r in matches:
                need(
                    r["symbol"] not in seen
                    and date.fromisoformat(r["date"]) <= date.fromisoformat(plan["asOf"]),
                    "duplicate or future claim",
                )
                seen.add(r["symbol"])
                share += fraction(r["effectiveShare"])
            if (
                not matches
                or share > 1 + 1e-9
                or any(not math.isclose(r["tam"], line["tam"]) for r in matches)
            ):
                holds.append(f"reconcile {scope} {y['year']}")
    return holds


def diagnostics(original: Row, current: Row, config: Row, controls: Row) -> Row:
    plan = current["plan"]
    price = current["price"]
    holds = conflicts(plan, controls["shared"])
    need(controls["holdout"] == original["plan"]["holdout"] == plan["holdout"], "changed holdout")
    if any(h["summary"]["fullKelly"] is None for h in current["valuation"]["horizons"].values()):
        holds.append("missing risk inputs")
    for k, source in plan["evidence"].items():
        if source["strength"] == "weak":
            holds.append(f"weak evidence: {k}")
        if source["strength"] == "undisclosed":
            holds.append(f"missing disclosure: {k}")
    for t, h in current["valuation"]["horizons"].items():
        for field in ("equity", "eps"):
            ordered = [h["cases"][k][field] for k in CASES]
            if ordered != sorted(ordered):
                holds.append(f"inverted {field} at {t}")
    implied = reverse(plan, price)
    if implied is None:
        holds.append("reverse outside bracket")
    history = controls["history"]
    need(all(r["plan"]["symbol"] == plan["symbol"] for r in history), "wrong historical issuer")
    test = backtest(history, plan["asOf"], controls["holdout"]) if history else {}
    if not test or test["holdout"]["curve"]["n"] < 4:
        holds.append("limited quarterly holdout")
    elif test["holdout"]["curve"]["mape"] > test["holdout"]["flat"]["mape"]:
        holds.append("curve trails flat control")
    sensitivity = {
        k: {
            t: h["summary"]["bands"]["fair"]
            for t, h in evaluate(plan, config, price, shift=s)["horizons"].items()
        }
        for k, s in (("lower", -0.01), ("higher", 0.01))
    }
    return dict(
        holds=holds,
        history=test,
        direct=present(plan),
        flat=present(plan, 0.1),
        impliedRate=implied,
        sensitivity=sensitivity,
        attribution=attribute(original["plan"], plan, config, price),
    )


def approvals(reviews: Row, authors: set[str], key: str, fair: float) -> list[str]:
    seen = {a.strip().casefold() for a in authors}
    holds = []
    for role in ROLES:
        r = reviews.get(role, {})
        name = r.get("name", "").strip().casefold()
        if (
            not name
            or name in seen
            or r.get("digest") != key
            or r.get("verdict") != "PASS"
            or not r.get("reason", "").strip()
        ):
            holds.append(f"review required: {role}")
        elif role == "replication" and not math.isclose(r.get("fair7", 0), fair, abs_tol=0.005):
            holds.append("independent value mismatch")
        seen.add(name)
    return holds


def verify(run: Path, config: Row) -> Row:
    def read(name: str) -> Row:
        return dict(json.loads((run / f"{name}.json").read_text()))

    original = read("forecast")
    reviewed = read("review")
    controls = read("validation")
    votes = controls.pop("reviews", {})
    current = reviewed["reviewed"]
    first = original["underwriting"]
    last = current["underwriting"]
    ref = read("reference")
    proposal = dict(ends=current["ends"], path=current["paths"]["agent"], underwriting=last["plan"])
    need(
        first["observed"] == last["observed"] == ref["observed"]
        and first["symbol"] == config["symbol"],
        "foreign registration",
    )
    blind = audit(
        ref,
        first["frozenConfig"],
        dict(ends=original["ends"], path=original["paths"]["agent"], underwriting=first["plan"]),
    )
    blind["paths"].update(registration_blends(blind))
    need(blind == original, "inconsistent original registration")
    replay = audit(ref, config, proposal)
    if (
        first != last
        or original["snapshot"] != current["snapshot"]
        or original["paths"]["agent"] != proposal["path"]
    ):
        replay["requiresEvidence"]["revision"] = "change since blind registration"
    need(replay == current and original["values"] == reviewed["original"], "stale review or config")
    need(
        not review(replay, reviewed["evidence"], date.fromisoformat(ref["observed"])),
        "unresolved anchors",
    )
    result = diagnostics(first, last, config, controls)
    key = digest(dict(original=original, review=reviewed, controls=controls, diagnostics=result))
    horizons = last["valuation"]["horizons"]
    result["holds"] += approvals(
        votes,
        {first["plan"]["author"], last["plan"]["author"]},
        key,
        horizons["7"]["summary"]["bands"]["fair"],
    )
    result["digest"] = key
    if not result["holds"]:
        result["shadowHorizons"] = horizons
    return result
