"""Independent source clocks for live valuation. No network or private ledger access."""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Any
from zoneinfo import ZoneInfo

from scripts.analysis.kelly_math import is_finite_number

Row = dict[str, Any]
FILING_FIELDS = (
    "fcfPerShare",
    "sbcAdjustedFcfPerShare",
    "fcfConversion",
    "netShareChange3y",
    "fundamentalStability",
    "historicalMultiples",
)
NY = ZoneInfo("America/New_York")


def day(raw: Any) -> date | None:
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def recent(raw: Any, today: date, limit: int) -> bool:
    when = day(raw)
    return when is not None and 0 <= (today - when).days <= limit


def quote_deadline(epoch: Any, now: datetime) -> str | None:
    """Permit a regular-market print through the next scheduled US close plus processing time."""
    from scripts.analysis.valuation_outcomes import _session

    if not is_finite_number(epoch) or not 1640995200 <= epoch <= now.timestamp():
        return None
    session = datetime.fromtimestamp(epoch, NY).date()
    if _session(session) != session:
        return None
    nxt = _session(session + timedelta(days=1))
    end = datetime(nxt.year, nxt.month, nxt.day, 17, tzinfo=NY)
    return end.astimezone(timezone.utc).isoformat() if end > now else None


class Eligibility(str, Enum):
    """Source eligibility. Financial and thesis gates still apply to eligible inputs."""

    BLOCKED = "blocked"
    EVENT_ONLY = "event_only"
    VALUATION_ONLY = "valuation_only"
    SIZABLE = "valuation_and_sizing"

    @property
    def standard(self) -> bool:
        return self in (Eligibility.VALUATION_ONLY, Eligibility.SIZABLE)


def eligibility(cfg: Row, now: datetime | None = None) -> Eligibility:
    """Re-evaluate on each observation and deadline, including when no values changed."""
    if "refresh" not in cfg:  # Legacy point-in-time snapshots predate the source ledger.
        return Eligibility.SIZABLE
    state = cfg["refresh"]
    stamp = now or datetime.now(timezone.utc)
    try:
        if (
            not datetime.fromisoformat(state["observedAt"])
            <= stamp
            < datetime.fromisoformat(state["valuationUntil"])
        ):
            return Eligibility.BLOCKED
    except (KeyError, TypeError, ValueError):
        return Eligibility.BLOCKED
    if state.get("eventHold"):
        return Eligibility.EVENT_ONLY
    try:
        if stamp < datetime.fromisoformat(state["sizingUntil"]):
            return Eligibility.SIZABLE
    except (KeyError, TypeError, ValueError):
        pass
    return Eligibility.VALUATION_ONLY


def permitted(cfg: Row, output: str, now: datetime | None = None) -> bool:
    status = eligibility(cfg, now)
    if output == "valuation":
        return status != Eligibility.BLOCKED
    return output == "sizing" and status == Eligibility.SIZABLE


def manual_expiry(cfg: Row, today: date, issues: list[str]) -> date:
    prefs = cfg["model"]["preferences"]
    overrides = prefs["overrides"]
    journal = (cfg.get("decision_journal") or [{}])[-1]
    due = day(journal.get("review_date"))
    last = day(journal.get("date"))
    if not due or not last or last > today or due < today:
        issues.append("missing or overdue thesis review")
        return today
    expiry = due + timedelta(days=1)
    for key in ("eps", "price", "volatility"):
        if overrides.get(key) is None:
            continue
        stamp = day(overrides.get(key + "AsOf"))
        limit = {"eps": 120, "price": 1, "volatility": 7}[key]
        if not stamp or not recent(stamp, today, limit):
            issues.append("expired or undated " + key + " override")
            if key != "volatility":
                expiry = today
        elif key != "volatility":
            expiry = min(expiry, stamp + timedelta(days=limit + 1))
    return expiry


def constrain(state: Row, expiry: date, *, sizing_only: bool = False) -> None:
    for key in (("sizingUntil",) if sizing_only else ("valuationUntil", "sizingUntil")):
        if state.get(key):
            state[key] = min(state[key], expiry.isoformat() + "T00:00:00+00:00")


def market_deadline(fresh: Row, now: datetime) -> str | None:
    """Validate a single vendor response without borrowing cached fields."""
    until = quote_deadline(fresh.get("quoteEpoch"), now)
    if (
        not until
        or not recent(fresh.get("marketDataUpdatedAt"), now.date(), 1)
        or fresh.get("currency") != "USD"
        or not is_finite_number(fresh.get("price"))
        or fresh["price"] <= 0
        or not (
            is_finite_number(fresh.get("eps"))
            or (is_finite_number(fresh.get("pe")) and fresh["pe"] > 0)
        )
    ):
        return None
    return until


def verified_yield(fresh: Row) -> bool:
    value = fresh.get("dividendYield")
    return is_finite_number(value) and 0 <= value <= 25


def record(
    cfg: Row, fresh: Row, vendor_keys: set[str], now: datetime, previous_earnings: str | None = None
) -> None:
    """A missing field never inherits another field's timestamp."""
    market = cfg["market"]
    prior = cfg.get("refresh", {})
    success = dict(prior.get("lastSuccess", {}))
    issues: list[str] = []
    until = market_deadline(fresh, now)
    if not until:
        issues.append("missing or stale USD market session")
        market["marketDataUpdatedAt"] = None
    for k in sorted(vendor_keys):
        if fresh.get(k) is not None and until:
            success[k] = now.isoformat()
        elif k not in ("price", "eps", "currency", "nextEarningsDate"):
            market.pop(k, None)
    if until:
        success["quote"] = datetime.fromtimestamp(fresh["quoteEpoch"], timezone.utc).isoformat()
    if not verified_yield(fresh):
        issues.append("unverified dividend yield")
        until = None
    if until and market.get("consensus") and fresh.get("consensus"):
        market["consensus"]["asOf"] = now.isoformat()
    elif cfg["symbol"] != "VT":
        issues.append("consensus unavailable")
    if (
        not until
        or not all(
            is_finite_number(fresh.get(k)) for k in ("enterpriseValue", "marketCap", "ebitda")
        )
        or not fresh["ebitda"]
    ):
        market.pop("evToEbitda", None)
    market.pop("consensusEpsCagr2y", None)
    if cfg["symbol"] != "VT" and (
        "enterpriseValue" not in fresh or (cfg["symbol"] == "TSM" and not until)
    ):
        issues.append("enterprise value or currency unverified")
    cfg["refresh"] = dict(
        observedAt=now.isoformat(),
        lastSuccess=success,
        issues=issues,
        valuationUntil=until,
        sizingUntil=until,
    )
    _review(cfg, prior, fresh, now, previous_earnings)


def retain_market(
    cfg: Row, now: datetime, previous_earnings: str | None, split: Any, *, verified: bool
) -> None:
    """Record a failed attempt without treating old market fields as new observations."""
    cfg["market"].setdefault("currency", "")
    cfg["market"].setdefault("marketDataUpdatedAt", None)
    cfg["risk"].setdefault("volatility", None)
    prior = cfg.get("refresh", {})
    success = dict(prior.get("lastSuccess", {}))
    usable = verified and "quote" in success and permitted(cfg, "valuation", now)
    state = cfg["refresh"] = dict(
        observedAt=now.isoformat(),
        lastSuccess=success,
        marketRefreshFailed=True,
        issues=["market refresh failed, check last successful quote"],
        valuationUntil=prior.get("valuationUntil") if usable else None,
        sizingUntil=prior.get("sizingUntil") if usable else None,
    )
    if "volatilityMethod" in prior:
        state["volatilityMethod"] = prior["volatilityMethod"]
    if prior.get("eventHold"):
        state["eventHold"] = True
    _review(cfg, prior, {"splitEpoch": split}, now, previous_earnings)


def _review(cfg: Row, prior: Row, fresh: Row, now: datetime, previous_earnings: str | None) -> None:
    today = now.date()
    state = cfg["refresh"]
    issues = state["issues"]
    constrain(state, manual_expiry(cfg, today, issues))
    ov = cfg["model"]["preferences"]["overrides"]
    # A forecast earnings date may disappear from the feed as soon as it passes.
    # Keep the pending review until the journal and any EPS override catch up.
    releases = [day(previous_earnings), day(prior.get("pendingRelease"))]
    split = fresh.get("splitEpoch")
    if is_finite_number(split) and 0 < split <= now.timestamp():
        releases.append(datetime.fromtimestamp(split, timezone.utc).date())
    release = max((d for d in releases if d and d <= today), default=None)
    journal = (cfg.get("decision_journal") or [{}])[-1]
    if release and (
        (day(journal.get("date")) or date.min) < release
        or (ov.get("eps") is not None and (day(ov.get("epsAsOf")) or date.min) < release)
    ):
        state["pendingRelease"] = str(release)
        issues.append("reconcile expected earnings or share split")
        constrain(state, today)
    if ov.get("volatility") is not None:
        stamp = day(ov.get("volatilityAsOf"))
        constrain(
            state,
            stamp + timedelta(days=8) if stamp and stamp <= today else today,
            sizing_only=True,
        )
    elif state.get("marketRefreshFailed"):
        if not recent(state["lastSuccess"].get("volatility"), today, 7):
            state["sizingUntil"] = None
    elif (
        not is_finite_number(fresh.get("volatility"))
        or fresh["volatility"] <= 0
        or not recent(fresh.get("volatilityThrough"), today, 7)
        or fresh.get("volatilitySamples", 0) < 60
    ):
        cfg["risk"]["volatility"] = None
        state["sizingUntil"] = None
        issues.append("volatility unavailable")
    else:
        state["lastSuccess"]["volatility"] = fresh["volatilityThrough"]
        through = date.fromisoformat(fresh["volatilityThrough"][:10])
        constrain(state, through + timedelta(days=8), sizing_only=True)
        state["volatilityMethod"] = fresh["volatilityMethod"]
    if not cfg.get("belief_state", {}).get("as_of") or not recent(
        cfg["belief_state"]["as_of"], today, 30
    ):
        issues.append("review thesis survival and confidence")
    if not permitted(cfg, "valuation", now):
        state["sizingUntil"] = None


def recent_filing(symbol: str, stamp: Any, today: date) -> bool:
    return recent(stamp, today, 400 if symbol == "PDD" else 135)


def filings(
    cfg: Row, bundle: Row | None, insider: Row | None, today: date, *, share_mismatch: bool = False
) -> None:
    market = cfg["market"]
    state = cfg["refresh"]
    success = state["lastSuccess"]
    data = bundle or {}
    state.pop("researchCash", None)
    if data.get("researchCash") and not share_mismatch:
        state["researchCash"] = data["researchCash"]
    points = data.get("pitEps") or []
    stamp = points[-1]["d"] if points else None
    valid = not share_mismatch and recent_filing(cfg["symbol"], stamp, today)
    for key in FILING_FIELDS:
        if (
            valid
            and (key == "historicalMultiples" or data.get(key) is not None)
            and market.get(key) is not None
        ):
            success[key] = state["observedAt"]
        else:
            market.pop(key, None)
    if valid:
        state["filingThrough"] = stamp
    elif cfg["symbol"] != "VT":
        if share_mismatch:
            reason = "share count mismatch"
        elif bundle is None:
            reason = "source unavailable"
        elif not stamp:
            reason = "no comparable trailing USD EPS"
        else:
            reason = "stale or invalid filing date"
        state["issues"].append(f"filing period or share basis unavailable ({reason})")
    if insider and recent(insider.get("asOf"), today, 1) and insider.get("complete"):
        success["insiderActivity"] = state["observedAt"]
    else:
        market.pop("insiderActivity", None)
        if cfg["symbol"] != "VT":
            state["issues"].append("insider coverage incomplete")


def volatility(returns: list[float]) -> tuple[float, str]:
    """Select a short/long variance blend on lagged 21-session realized blocks."""
    from statistics import mean, stdev

    long = stdev(returns) * math.sqrt(252)
    if len(returns) < 231:
        return long, "annual"

    def variance(end: int, n: int) -> float:
        return stdev(returns[end - n : end]) ** 2 * 252

    # A challenger must improve both typical and aggregate forecast error.
    errors = []
    for end in range(len(returns) - 105, len(returns), 21):
        slow = variance(end, end)
        blended = 0.5 * (variance(end, 126) + variance(end, 42))
        realized = variance(end + 21, 21)
        errors.append((abs(slow - realized), abs(blended - realized)))
    if sum(a > b for a, b in errors) >= 4 and mean(b for a, b in errors) < 0.9 * mean(
        a for a, b in errors
    ):
        return (
            math.sqrt(0.5 * (variance(len(returns), 126) + variance(len(returns), 42))),
            "validated_42_126",
        )
    return long, "annual"
