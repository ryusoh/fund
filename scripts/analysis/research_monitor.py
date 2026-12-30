"""Read-only checks for underwriting holds. No prices, weights or policy writes."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from scripts.agents.outcome_review import ANSWER, primary_source
from scripts.analysis.calibration_report import is_scorable_forecast, manual_forecasts
from scripts.analysis.kelly_math import is_finite_number
from scripts.analysis.research_conditions import CashPeriod, watch_for
from scripts.analysis.valuation_freshness import recent
from scripts.analysis.valuation_inputs import evidence_dir, valuation_dir
from scripts.analysis.valuation_snapshot import digest, fingerprint
from scripts.analysis.verify_thesis import parse_evidence_jsonl
from scripts.analysis.xbrl_fundamentals import research_flow

Row = dict[str, Any]


def _day(value: Any) -> date | None:
    try:
        parsed = date.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if str(parsed) == value else None


def _open(p: Row) -> bool:
    return p.get("resolved") is False and all(p.get(k) is None for k in ANSWER)


def _registered(p: Row, today: date) -> bool:
    start, due = _day(p.get("registered_date")), _day(p.get("target_date"))
    prob = p.get("probability")
    return bool(
        start
        and due
        and start <= today
        and start < due
        and isinstance(p.get("claim"), str)
        and p["claim"].strip()
        and is_finite_number(prob)
        and 0 <= prob <= 1
    )


def _status(symbol: str, p: Row, today: date) -> str:
    due = _day(p.get("target_date"))
    if _open(p) and due and today < due:
        return "PENDING"
    stamp = _day(p.get("resolved_date"))
    observation = p.get("outcome_observation")
    if (
        due
        and stamp
        and due <= stamp
        and is_scorable_forecast(p, today)
        and primary_source(symbol, str(p.get("outcome_source")))
        and re.fullmatch("[a-f0-9]{64}", str(p.get("outcome_source_sha256")))
        and isinstance(observation, str)
        and observation.isprintable()
        and 10 <= len(observation.strip()) <= 500
    ):
        return "PASS" if p["outcome"] else "FAIL"
    return "UNKNOWN"


def _review(symbol: str, rows: list[Row], label: str, today: date) -> str:
    """Only explicit, dated attestations count. Direction and sentiment have no vote."""
    votes = set()
    for row in rows:
        if row.get("researchCheck") != label or row.get("valid_to") is not None:
            continue
        observed = _day(row.get("date"))
        start = _day(row.get("valid_from", row.get("date")))
        until = _day(row.get("reviewBy"))
        if not observed or not start or not until or max(start, observed) >= until:
            return "UNKNOWN"
        if not max(start, observed) <= today < until:
            continue
        if not (
            row.get("result") in ("PASS", "FAIL")
            and isinstance(row.get("claim"), str)
            and row["claim"].strip()
            and primary_source(symbol, str(row.get("source_url")))
        ):
            return "UNKNOWN"
        votes.add(row["result"])
    return votes.pop() if len(votes) == 1 else "UNKNOWN"


def _checks(cfg: Row, directory: Path, today: date) -> Row:
    symbol = cfg["symbol"]
    watch = watch_for(cfg)
    claims = {
        key: (period, metric) for period in watch.periods for metric, key in period.metrics.items()
    }
    evidence = evidence_dir(directory) / f"{symbol}.jsonl"
    rows, errors = parse_evidence_jsonl(evidence.read_text() if evidence.is_file() else "")
    checks: Row = {}
    predictions = manual_forecasts(cfg) if isinstance(cfg.get("forecastOrigins"), dict) else []
    for key, label in watch.predictions.items():
        matches = [p for p in predictions if p.get("id") == key]
        p = matches[0] if len(matches) == 1 and _registered(matches[0], today) else {}
        status = _status(symbol, p, today)
        if key in claims:
            period, metric = claims[key]
            cash = cfg.get("refresh", {}).get("researchCash", {}).get(period.end, {})
            observed = _cash_status(cash, period, metric, today)
            if (
                not p
                or p["target_date"] < period.end
                or (cash.get("annual") and p["registered_date"] >= str(cash.get("filed")))
            ):
                status = "UNKNOWN"
            elif _open(p):
                status = observed
            elif status != observed:
                status = "UNKNOWN"
        checks[label] = dict(
            status=status, prediction=key, due=p.get("target_date"), version=digest(matches)
        )
    for label in watch.reviews:
        checks[label] = dict(status="UNKNOWN" if errors else _review(symbol, rows, label, today))
    return checks


def _cash_status(cash: Row, period: CashPeriod, metric: str, today: date) -> str:
    start, end = period.start, period.end
    if cash.get("yearEnd") != end or cash.get("cik") != period.cik:
        return "UNKNOWN"
    if cash.get("annual") is False and today <= date.fromisoformat(end):
        return "PENDING"
    value = research_flow(cash, metric)
    if (
        cash.get("annual") is True
        and cash.get("start") == start
        and cash.get("end") == end
        and cash.get("form") in ("10-K", "10-K/A")
        and re.fullmatch(r"\d{10}-\d{2}-\d{6}", str(cash.get("accession")))
        and _day(cash.get("filed"))
        and end <= str(cash.get("filed"))
        and recent(cash.get("filed"), today, 365)
        and value is not None
        and is_finite_number(cash.get(metric))
        and cash[metric] == value
    ):
        return "PASS" if value > 0 else "FAIL"
    return "UNKNOWN"


def alerts(
    configs: dict[str, Row], directory: Path, today: date, previous: Iterable[Row]
) -> list[Row]:
    """Keep one stable warning per held issuer and a separate evidence revision."""
    prior = {a.get("id"): a.get("research") or {} for a in previous}
    result = []
    for symbol, cfg in configs.items():
        state = cfg.get("refresh", {})
        hold = cfg.get("model", {}).get("preferences", {}).get("researchHold")
        retired = "retired thesis" in state.get("issues", [])
        if not (hold or retired or state.get("eventHold")):
            continue
        kind = "retired" if retired else "event" if state.get("eventHold") else "research"
        checks = _checks(cfg, directory, today)
        cash = state.get("researchCash", {})
        plan = valuation_dir(directory) / "events" / f"{symbol}.json"
        aid = f"RESEARCH:{symbol}"
        old = prior.get(aid, {})
        report = cfg.get("market", {}).get("lookthrough") or {}
        revision = digest(
            [
                kind,
                hold,
                cfg.get("model", {}).get("researchMonitor"),
                checks,
                cash,
                report,
                fingerprint(plan),
                fingerprint(evidence_dir(directory) / f"{symbol}.jsonl"),
            ]
        )
        start = _day(old.get("cycleStart"))
        if revision != old.get("revision") or start is None or not recent(start, today, 29):
            start = today
        due = start + timedelta(days=30)
        detail = [f"{row['status']} {name}" for name, row in checks.items()]
        result.append(
            dict(
                id=aid,
                severity="WARN",
                category="research",
                ticker=symbol,
                title=f"{symbol} {kind} review",
                detail=" · ".join(detail + [f"Recheck by {due}"]),
                research=dict(checks=checks, revision=revision, cycleStart=start.isoformat()),
            )
        )
    return result
