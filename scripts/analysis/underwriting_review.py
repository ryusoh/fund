"""Reproduce a private thesis archive before independent review and sizing."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date
from pathlib import Path

from scripts.analysis import blind_exit
from scripts.analysis import research_challenge as challenge
from scripts.analysis.underwriting import CASES, evaluate, fraction, need, validate
from scripts.analysis.underwriting_replay import reconstruct
from scripts.analysis.underwriting_validation import (
    attribute,
    backtest,
    present,
    reverse,
    score_quarters,
)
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
    if plan["version"] == 2:
        need(plan["fiscalEnds"][:5] == reference["ends"], "anchor fiscal mismatch")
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


def terminal_peers(plan: Row, controls: Row) -> list[str]:
    holds = []
    peers = controls.get("terminalPeers", [])
    names = {p["symbol"].strip().upper() for p in peers}
    need(
        "" not in names
        and len(names) == len(peers)
        and plan["symbol"].strip().upper() not in names,
        "invalid peer identities",
    )
    if len(names) < 2:
        holds.append("missing: acquisition-adjusted peer returns")
    for peer in peers:
        need(
            peer["symbol"] != plan["symbol"]
            and peer["source"].startswith("https://")
            and date.fromisoformat(peer["available"]) <= date.fromisoformat(plan["asOf"]),
            "invalid terminal peer",
        )
        capital = peer["organicInvestment"] + peer["acquisitionCost"]
        need(capital > 0 and peer["acquisitionCost"] >= 0, "invalid invested capital")
        if not math.isclose(peer["incrementalNOPAT"] / capital, peer["roic"], abs_tol=1e-6):
            holds.append("model: peer return mismatch")
    if peers:
        lo = min(p["roic"] for p in peers)
        hi = max(p["roic"] for p in peers)
        if not lo <= plan["cases"]["base"]["terminal"]["roic"] <= hi:
            holds.append("model: terminal ROIC outside peer range")
    return holds


def controls_v2(plan: Row, controls: Row) -> list[str]:
    holds = terminal_peers(plan, controls)
    for row in controls["history"]:
        need(
            row["plan"]["version"] == 2 and row["plan"]["asOf"] == row["close"], "unaligned vintage"
        )
        for key in ("peerAvailable", "priorAvailable", "epsAvailable"):
            need(
                date.fromisoformat(row[key]) <= date.fromisoformat(row["close"]),
                "future quarterly control",
            )
    return holds


def _plan_fiscal_end_month(plan: Row) -> int:
    ends = plan.get("fiscalEnds") or []
    if not ends:
        return 12
    months = {date.fromisoformat(end).month for end in ends}
    need(len(months) == 1, "inconsistent fiscal year-end months")
    return months.pop()


def diagnostics(original: Row, current: Row, config: Row, controls: Row) -> Row:
    plan = current["plan"]
    price = current["price"]
    holds = conflicts(plan, controls["shared"])
    caveats: list[str] = []
    if plan["version"] == 2:
        holds.extend(controls_v2(plan, controls))
    need(controls["holdout"] == original["plan"]["holdout"] == plan["holdout"], "changed holdout")
    if plan.get("totalLossProbability"):
        holds.append("zero recovery requires specialist sizing")
    elif any(h["summary"]["fullKelly"] is None for h in current["valuation"]["horizons"].values()):
        holds.append("missing risk inputs")
    for k, source in plan["evidence"].items():
        if source["strength"] == "weak":
            if source.get("undisclosed"):
                caveats.append(
                    f"structural: {k}" if plan["version"] == 2 else f"weak evidence: {k}"
                )
            else:
                holds.append(f"missing: {k}" if plan["version"] == 2 else f"weak evidence: {k}")
        if source["strength"] == "undisclosed":
            caveats.append(f"missing disclosure: {k}")
    for t, h in current["valuation"]["horizons"].items():
        if any(c["pe"] is None for c in h["cases"].values()):
            holds.append(f"specialist recovery review at {t}")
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
    if "reconstruction" in controls:
        need(not history, "cannot mix actual and reconstructed vintages")
        panel = controls["reconstruction"]
        fiscal_month = _plan_fiscal_end_month(plan)
        if "fiscalEndMonth" in panel:
            need(panel["fiscalEndMonth"] == fiscal_month, "mismatched replay fiscal year-end")
        rows = reconstruct(panel, plan["symbol"], plan["asOf"], fiscal_end_month=fiscal_month)
        test = score_quarters(rows, plan["asOf"], controls["holdout"])
        test.update(kind="retrospective", method=panel["method"], builtOn=panel["builtOn"])
    restrictions = []
    if not test or test["holdout"]["curve"]["n"] < 4:
        restrictions.append("limited quarterly holdout")
        caveats.append("limited quarterly holdout")
    if test and test["holdout"]["curve"]["mape"] > test["holdout"]["flat"]["mape"]:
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
        caveats=caveats,
        history=test,
        sizingRestrictions=restrictions,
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


def history_holds(controls: Row, current: Row | None) -> list[str]:
    """Bind the signed scenario comparisons to the same independently reviewed payload."""
    if not current or controls.get("exitPeAudit") != current:
        return ["refresh validation.exitPeAudit from the targeted verifier"]
    driver = controls.get("decisions", {}).get("exitPeAudit", {}).get("driver")
    if driver not in ("terminal", "rates"):
        return ["reconcile exitPeAudit with terminal economics or discount rates"]
    return list(current["holds"])


def verify(
    run: Path,
    config: Row,
    *,
    requests: Row | None = None,
    baseline: Row | None = None,
    exit_pe_audit: Row | None = None,
) -> Row:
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
    comparison = result["exitReview"] = blind_exit.audit(first["plan"], last["plan"])
    result["holds"] += comparison["holds"]
    if last["plan"]["version"] == 1:
        result["holds"] += terminal_peers(last["plan"], controls)
    authors = {first["plan"]["author"], last["plan"]["author"]}
    authors.update(comparison.get("agents", []))
    ranking, targets = challenge.questions(first["plan"], authors)
    if first["plan"]["investigations"]["probabilities"] != last["plan"].get(
        "investigations", {}
    ).get("probabilities"):
        result["holds"].append("restore frozen independent probabilities")
    result["matchedEffects"] = challenge.matched_effects(first["plan"], ranking)
    archived = controls.get("requests", {})
    eligibility = result["sizingRestrictions"]
    if "exitPeAudit" in archived or exit_pe_audit is not None:
        for issue in history_holds(controls, exit_pe_audit):
            if issue in (exit_pe_audit or {}).get("coverageLimits", []):
                eligibility.append(issue)
            else:
                result["holds"].append(issue)
        if exit_pe_audit:
            result["caveats"].extend(exit_pe_audit.get("caveats", []))
    if requests is not None and requests != archived:
        result["holds"].append("refresh research requests from the ticker check")
    needed = challenge.decisions(
        first["plan"], last["plan"], targets, archived if requests is None else requests
    )
    result["holds"] += challenge.reconcile(first["plan"], last["plan"], controls, needed, ranking)
    pinned = controls.get("baseline", {}) if baseline is None else baseline
    if not pinned.get("commit") or pinned != controls.get("baseline"):
        result["holds"].append("refresh pinned research baseline")
    result.update(
        baseline=pinned,
        questions=ranking,
        requiresDecision=needed,
        valueBridge=challenge.bridge(pinned.get("prior"), first, last, config),
    )
    if not (pinned.get("prior") or pinned.get("initial")) or not result["valueBridge"]["live"]:
        result["holds"].append("missing prior or live comparison")
    if restriction := config["model"]["preferences"].get("researchHold"):
        eligibility.append(restriction)
    key = digest(dict(original=original, review=reviewed, controls=controls, diagnostics=result))
    horizons = last["valuation"]["horizons"]
    result["holds"] += approvals(
        votes,
        authors,
        key,
        horizons["7"]["summary"]["bands"]["fair"],
    )
    result["digest"] = key
    result["economicReviewComplete"] = not result["holds"]
    result["holds"] += eligibility
    if not result["holds"]:
        result["shadowHorizons"] = horizons
    return result
