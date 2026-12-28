"""Private, two-sided thesis rebuilds. These receipts grant no underwriting authority."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from scripts.analysis import research_run as run
from scripts.analysis.research_review import field, require
from scripts.analysis.valuation_consensus import number

Row = dict[str, Any]
ROLES = ("alpha", "downside")
BRANCHES = {"cure", "delay", "lost_days", "credit", "tranche_cancel", "contract_cancel"}


def sources(root: Path, entries: list[Row], now: dt.datetime) -> list[Row]:
    """Project only dated primary evidence. Corroborating sources share an event ID."""
    require(isinstance(entries, list) and entries, "Primary material required")
    rows = []
    for entry in entries:
        require(entry["kind"] == "primary", "Primary evidence only")
        rows.append(
            dict(run._source(root, entry, now), kind="primary", eventId=field(entry, "eventId"))
        )
    require(len({r["sha256"] for r in rows}) == len(rows), "Duplicate source")
    return rows


def packet(active: Row, role: str) -> Row:
    require(role in ROLES, "Unknown role")
    isolated = dict(
        symbol=active["symbol"],
        role=role,
        as_of=active["as_of"],
        cutoff=active["cutoff"],
        sources=active["sources"],
    )
    return dict(isolated, packetId=run._digest(isolated))


def _worker(answer: Row) -> str:
    return field(answer, "worker").strip().casefold()


def submit(active: Row, answer: Row) -> None:
    role = field(answer, "role")
    inputs = packet(active, role)
    require(answer["packetId"] == inputs["packetId"], "Wrong packet")
    require(answer["blind"] is True and role not in active["answers"], "Contaminated or frozen")
    require(
        _worker(answer) not in {_worker(a) for a in active["answers"].values()},
        "Require independent workers",
    )
    field(answer, "thesis")
    field(answer, "counterevidence")
    drivers = run._drivers(answer, inputs)
    direction = 1 if role == "alpha" else -1
    require(any(direction * d["impactPerShare"] > 0 for d in drivers), "Quantify assigned side")
    active["answers"][role] = answer


def reveal(active: Row) -> Row:
    require(set(active["answers"]) == set(ROLES), "Freeze both sides first")
    return dict(answers=active["answers"], pairId=run._digest(active["answers"]))


def _losses(contract: Row, events: set[str]) -> Row:
    """Single exposures in PV per share. Mutually exclusive stress tests, never summed."""
    require(set(contract["branches"]) == BRANCHES, "Incomplete contract states")
    for branch in contract["branches"].values():
        require(branch["status"] in {"observed", "conditional", "unknown"}, "Unknown status")
        require(field(branch, "eventId") in events, "Unknown contract evidence")
        for key in ("locator", "trigger", "reversal"):
            field(branch, key)
    for key in ("exposurePV", "delayYears", "discountRate", "trancheFraction"):
        require(number(contract[key]) and contract[key] > 0, "Positive stress inputs required")
    pv, rate, delay = contract["exposurePV"], contract["discountRate"], contract["delayYears"]
    share = contract["trancheFraction"]
    require(share < 1 and rate <= 1 and delay <= 100, "Invalid partial loss or timing")
    field(contract, "calculation")
    for key in ("lostDaysPV", "creditPV"):
        value = contract[key]
        require(value is None or (number(value) and value >= 0), "Invalid loss")
    return dict(
        cure=0,
        delay=pv * ((1 + rate) ** (-delay) - 1),
        lost_days=None if contract["lostDaysPV"] is None else -contract["lostDaysPV"],
        credit=None if contract["creditPV"] is None else -contract["creditPV"],
        tranche_cancel=-pv * share,
        contract_cancel=-pv,
    )


def draft(active: Row, proposal: Row) -> Row:
    require(proposal["pairId"] == reveal(active)["pairId"], "Wrong frozen pair")
    require("draft" not in active, "Draft frozen")
    for key in ("newThesis", "difference", "overlap", "funding", "falsifier", "nextTest"):
        field(proposal, key)
    events = {s["eventId"] for s in active["sources"]}
    milestones = proposal["milestones"]
    require(isinstance(milestones, list) and milestones, "Record business outcomes")
    seen = set()
    for row in milestones:
        key = field(row, "id")
        require(key not in seen, "Repeated milestone")
        seen.add(key)
        require(field(row, "eventId") in events, "Unknown milestone evidence")
        require(row["status"] in {"verified", "refuted", "unresolved"}, "Invalid milestone")
        claim = field(row, "claim")
        require(active["outstanding"].get(key, claim) == claim, "Changed open milestone")
        field(row, "locator")
    require(set(active["outstanding"]) <= seen, "Carry forward open milestones")
    if proposal.get("contract") is not None:
        stress = _losses(proposal["contract"], events)
    else:
        field(proposal, "noContractReason")
        stress = None
    active["draft"] = dict(proposal, alternativeStressPerShare=stress)
    return review_packet(active)


def review_packet(active: Row) -> Row:
    require("draft" in active, "Missing draft")
    return dict(active, reviewId=run._digest(active))


def confirm(active: Row, answer: Row, now: dt.datetime) -> Row:
    require(answer["reviewId"] == review_packet(active)["reviewId"], "Wrong draft")
    require(
        _worker(answer) not in {_worker(a) for a in active["answers"].values()},
        "Independent review required",
    )
    require(answer["verdict"] == "PASS" and answer["verifiedSources"] is True, "Review pending")
    field(answer, "limitations")
    require(run._utc(active["cutoff"]) <= now, "Future review")
    return dict(
        active,
        confirmation=answer,
        confirmed=now.isoformat(),
        research="UNDER_RESEARCH",
        valuation="SHADOW_ONLY",
        tradeAuthorized=False,
    )
