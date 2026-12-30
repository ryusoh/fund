"""One routing policy for the published table and the private coordinator."""

from __future__ import annotations

from typing import Any

Row = dict[str, Any]
ROUTES = ("OWNER_DECISION", "AUTO_FIX", "RESEARCH_PENDING", "MONITOR")
_BASIS = {
    "Review consensus fiscal period and EPS basis": "verify consensus fiscal year and earnings basis",
    "Review paired sponsor portfolio P/E and fund price": "review paired sponsor portfolio P/E and fund price",
}


def route(alert: Row) -> str:
    """A repair candidate still requires a reproducible repository defect."""
    if alert["severity"] != "WARN":
        return ""
    family, _, key = alert["id"].partition(":")
    if family == "DATA_STALE":
        return "AUTO_FIX"
    if family == "MACRO_STATE_PROB_DRIFT":
        return "MONITOR"
    if (
        family == "REFERENCE"
        and key.endswith(":odds")
        and str(alert.get("detail", "")).startswith("Scenario weight gap ")
    ):
        return "MONITOR"
    if family in {
        "INPUT_REVIEW",
        "RESEARCH",
        "REFERENCE",
        "STALE_MARK",
        "EDGAR_OUTAGE",
        "FILING",
        "REVIEW_DUE",
        "PRED_OVERDUE",
        "PRICE_SHOCK",
    }:
        return "RESEARCH_PENDING"
    # Caps, portfolio risk and unknown warnings go to the owner.
    return "OWNER_DECISION"


def groups(alerts: list[Row]) -> list[list[Row]]:
    """Fold only exact duplicate reasons. Preserve identities, severity and transitions."""
    warnings = {a["id"]: a for a in alerts if a["severity"] == "WARN"}
    pairs = {}
    for aid, item in warnings.items():
        ticker = item.get("ticker")
        if not ticker or aid != f"INPUT_REVIEW:{ticker}":
            continue
        basis = warnings.get(f"REFERENCE:{ticker}:basis")
        if (
            basis
            and basis.get("ticker") == ticker
            and _BASIS.get(str(basis.get("detail", ""))) in item.get("detail", "").split(" · ")
        ):
            pairs[aid] = basis
    folded = {a["id"] for a in pairs.values()}
    return [
        [a, pairs[a["id"]]] if a["id"] in pairs else [a] for a in alerts if a["id"] not in folded
    ]


def queue(alerts: list[Row]) -> list[Row]:
    """Cover unchanged WARNs too, without exposing account data or free-form detail."""
    rows = [
        dict(
            route=route(group[0]),
            ticker=group[0].get("ticker"),
            alertIds=[item["id"] for item in group],
        )
        for group in groups(alerts)
        if group[0]["severity"] == "WARN"
    ]
    return sorted(rows, key=lambda item: (ROUTES.index(item["route"]), item["alertIds"]))
