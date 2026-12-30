"""Event-driven pre-research triage brief generator (scripts/analysis/triage_brief.py).

Produces concise, privacy-safe (percentages/ratios only; zero dollar balances or
share counts) pre-research triage packets strictly on high-signal state
transitions (new SEC filings, Gate 2 DEEP_VALUE/OVERVALUED flips, overdue
predictions, or Gate 1 breaks) while keeping capital execution human-gated.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis import watchlist_news
from scripts.analysis.belief_gap import analyze_portfolio_gaps, load_analysis_universe
from scripts.analysis.calibration_report import build_calibration_report
from scripts.analysis.investment_lessons import DEFAULT_LESSONS_PATH, load_lessons
from scripts.analysis.parameter_proposals import propose_ticker_parameters
from scripts.analysis.price_shocks import compute_latest_move, load_price_series
from scripts.analysis.risk_alerts import (
    SEVERITY_RANK,
    diff_alerts,
    evaluate_all_alerts,
    reference_status,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"

TRIAGE_ALERT_PREFIXES: tuple[str, ...] = ("FILING:", "PRED_OVERDUE:", "GATE1:")
TRIAGE_ZONE_SUFFIXES: tuple[str, ...] = (":DEEP_VALUE", ":OVERVALUED")


def _is_triage_alert(alert: dict[str, Any]) -> bool:
    alert_id = str(alert.get("id") or "")
    if alert_id.startswith(TRIAGE_ALERT_PREFIXES):
        return True
    return alert_id.startswith("ZONE:") and alert_id.endswith(TRIAGE_ZONE_SUFFIXES)


def extract_triage_triggers(alerts: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Filter and group qualifying transition alerts by uppercase ticker."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for alert in alerts:
        if not isinstance(alert, dict) or not _is_triage_alert(alert):
            continue
        raw_ticker = alert.get("ticker")
        if not isinstance(raw_ticker, str) or not raw_ticker.strip():
            continue
        sym = raw_ticker.strip().upper()
        grouped.setdefault(sym, []).append(alert)
    return {sym: grouped[sym] for sym in sorted(grouped)}


_TASK_KIND = {
    "GATE1": "human_review",
    "CAP_BREACH": "human_review",
    "CAP_POLICY_DRIFT": "human_review",
    "INPUT_REVIEW": "input_review",
    "STALE_MARK": "input_review",
    "FILING": "source_review",
    "RESEARCH": "source_review",
    "PRED_OVERDUE": "adjudication",
    "ZONE": "gap_diagnosis",
    "REFERENCE": "reference_review",
    "PRICE_SHOCK": "gap_diagnosis",
    "REVIEW_DUE": "source_review",
    "INSIDER_CLUSTER": "insider_review",
    "MACRO_STATE_PROB_DRIFT": "macro_review",
    "EDGAR_OUTAGE": "pipeline_review",
    "DATA_STALE": "pipeline_review",
}
_ALERTS_PATH = "data/analysis/alerts.json"
_MACRO = "MACRO_STATE_PROB_DRIFT"


def _scope(alert: dict[str, Any]) -> str:
    aid = str(alert["id"])
    prefix, _, suffix = aid.partition(":")
    if prefix == _MACRO:
        return "macro/" + suffix.rsplit("_", 1)[0]
    if prefix in ("CAP_BREACH", "CAP_POLICY_DRIFT"):
        return "risk/" + suffix
    if prefix == "INSIDER_CLUSTER":
        return "insider/" + suffix
    if prefix in ("DATA_STALE", "EDGAR_OUTAGE"):
        return "pipeline/" + aid
    if prefix in _TASK_KIND:
        return "issuer/" + str(alert["ticker"])
    return "review/" + aid


def research_tasks(
    before: list[dict[str, Any]], after: list[dict[str, Any]], commit: str
) -> list[dict[str, Any]]:
    """Route private investigations independently of public triage comments."""
    transitions = diff_alerts(before, after)
    prior = {a["id"]: a for a in before}
    changed = transitions["new"] + transitions["escalated"]
    for alert in transitions["unchanged"]:
        old = prior[alert["id"]]
        if alert["id"].startswith("REFERENCE:") and alert.get("referenceStatus") != old.get(
            "referenceStatus"
        ):
            changed.append(alert)
        elif alert["id"].startswith("RESEARCH:") and alert.get("research") != old.get("research"):
            changed.append(alert)
        elif alert["id"].startswith(("INPUT_REVIEW:", "MACRO_STATE_PROB_DRIFT:")) and alert.get(
            "detail"
        ) != old.get("detail"):
            changed.append(alert)
    groups: dict[str, dict[str, Any]] = {}
    for alert in changed:
        groups.setdefault(_scope(alert), {})[alert["id"]] = alert

    priority = {name: i for i, name in enumerate(_TASK_KIND)}
    tasks = []
    for scope, group in sorted(groups.items()):
        ids = sorted(
            group, key=lambda aid: (priority.get(aid.partition(":")[0], len(priority)), aid)
        )
        first = ids[0]
        kind = _TASK_KIND.get(first.partition(":")[0], "manual_triage")
        task = dict(
            commit=commit, scope=scope, ticker=group[first].get("ticker"), alertIds=ids, kind=kind
        )
        statuses = {
            aid: group[aid]["referenceStatus"]
            for aid in ids
            if aid.startswith("REFERENCE:") and "referenceStatus" in group[aid]
        }
        if statuses:
            task["references"] = statuses
        if any(a["severity"] == "CRITICAL" for a in group.values()):
            task["urgent"] = True
        tasks.append(task)
    return tasks


def _git(*args: str) -> str:
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, stderr=subprocess.PIPE, encoding="utf-8"
        ).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError("Cannot read the requested commit or analysis snapshot") from exc


def _rows(commit: str, path: str, key: str) -> list[dict[str, Any]]:
    data = json.loads(_git("show", f"{commit}:{path}"))
    rows = data.get(key) if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"Invalid {key} at {commit}")
    return rows


def _valid_trigger(aid: str, ticker: Any, symbols: set[str]) -> bool:
    if not aid.isprintable() or aid != aid.strip():
        return False
    prefix, _, suffix = aid.partition(":")
    if prefix not in _TASK_KIND:
        return ticker is None or (isinstance(ticker, str) and ticker in symbols)
    if any(not part.strip() for part in suffix.split(":")):
        return False
    if prefix == _MACRO:
        return ticker is None and bool(re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)+", suffix))
    if prefix == "DATA_STALE" or aid == "EDGAR_OUTAGE:SYSTEMIC":
        return ticker is None
    if not isinstance(ticker, str) or ticker not in symbols:
        return False
    if prefix in ("FILING", "REFERENCE"):
        return suffix.startswith(ticker + ":")
    if prefix == "ZONE":
        return suffix in (ticker + zone for zone in TRIAGE_ZONE_SUFFIXES)
    return prefix == "PRED_OVERDUE" or suffix == ticker


def _reference_context(commit: str, alerts: list[dict[str, Any]]) -> None:
    refs = [a for a in alerts if a["id"].startswith("REFERENCE:")]
    if not refs:
        return
    day = json.loads(_git("show", f"{commit}:{_ALERTS_PATH}")).get("asOf")
    if not isinstance(day, str):
        raise ValueError(f"Missing reference date at {commit}")
    configs = {
        sym: json.loads(_git("show", f"{commit}:data/analysis/{sym}.json"))
        for sym in {a["ticker"] for a in refs}
    }
    for item in refs:
        config = configs[item["ticker"]]
        if not isinstance(config, dict) or config.get("symbol") != item["ticker"]:
            raise ValueError(f"Invalid reference issuer at {commit}")
        item["referenceStatus"] = reference_status(config, day, item["id"].split(":", 2)[2])


def _snapshot(commit: str) -> list[dict[str, Any]]:
    symbols: set[str] = set()
    for item in _rows(commit, "data/analysis/index.json", "tickers"):
        symbol = item.get("symbol")
        if (
            not isinstance(symbol, str)
            or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]*", symbol)
            or symbol in symbols
        ):
            raise ValueError(f"Invalid tracked symbol at {commit}")
        symbols.add(symbol)
    alerts = _rows(commit, _ALERTS_PATH, "alerts")
    seen: set[str] = set()
    for alert in alerts:
        aid, severity = alert.get("id"), alert.get("severity")
        if (
            not isinstance(aid, str)
            or not aid.strip()
            or aid in seen
            or not isinstance(severity, str)
            or severity not in SEVERITY_RANK
            or not _valid_trigger(aid, alert.get("ticker"), symbols)
        ):
            raise ValueError(f"Invalid alert at {commit}")
        seen.add(aid)
        alert.pop("referenceStatus", None)
    return alerts


def _observation(commit: str) -> list[dict[str, Any]]:
    alerts = _snapshot(commit)
    _reference_context(commit, alerts)
    return alerts


def research_history(since: str, *, backfill: bool = False) -> dict[str, Any]:
    """Read first-parent alert transitions through a pinned HEAD without live data."""
    if not re.fullmatch(r"[0-9a-fA-F]{4,64}", since):
        raise ValueError("Supply a commit SHA for --changes-since")
    if _git("rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("Research replay requires complete Git history")
    head = _git("rev-parse", "--verify", "HEAD^{commit}")
    base = _git("rev-parse", "--verify", "--end-of-options", f"{since}^{{commit}}")
    if (
        not base.startswith(since.lower())
        or base not in _git("rev-list", "--first-parent", head).splitlines()
    ):
        raise ValueError("Cursor is not on the first-parent history of HEAD")
    # Ticker inputs can change between publications. Use the producing revision.
    origin = _git("log", "-1", "--first-parent", "--format=%H", base, "--", _ALERTS_PATH)
    if base != origin:
        _snapshot(base)
    before = _observation(origin)
    revisions = _git(
        "rev-list", "--first-parent", "--reverse", f"{base}..{head}", "--", _ALERTS_PATH
    )
    tasks = research_tasks([], before, origin) if backfill else []
    last_checked = base
    for commit in revisions.splitlines():
        after = _observation(commit)
        tasks.extend(research_tasks(before, after, commit))
        before = after
        last_checked = commit
    if head != last_checked:
        # The cursor must remain a valid baseline after index-only changes.
        _snapshot(head)
    return {"base": base, "head": head, "tasks": tasks}


def capture_inbox(
    journal: Path,
    initial: str | None = None,
    *,
    backfill: bool = False,
    expected_head: str | None = None,
) -> list[dict[str, Any]]:
    """Atomically capture transitions and return unfinished items oldest first."""
    with closing(sqlite3.connect(journal)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS cursor (id INTEGER PRIMARY KEY, revision TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS tasks (revision TEXT, scope TEXT, payload TEXT, done INTEGER DEFAULT 0, PRIMARY KEY (revision,scope))"
        )
        if "ticker" in {col[1] for col in db.execute("PRAGMA table_info(tasks)")}:
            db.execute("ALTER TABLE tasks RENAME COLUMN ticker TO scope")
            db.execute("UPDATE tasks SET scope = 'issuer/' || scope")
        row = db.execute("SELECT revision FROM cursor WHERE id=1").fetchone()
        start = row[0] if row else initial
        if not start:
            raise ValueError("An explicit initial commit is required for a new inbox")
        db.execute("CREATE TABLE IF NOT EXISTS imports (name TEXT PRIMARY KEY)")
        seed = (
            backfill and db.execute("INSERT OR IGNORE INTO imports VALUES ('active')").rowcount == 1
        )
        history = research_history(start, backfill=seed)
        if expected_head and expected_head != history["head"]:
            raise ValueError("Checkout moved during capture")
        for task in history["tasks"]:
            key = task["commit"], task["scope"]
            existing = db.execute(
                "SELECT payload FROM tasks WHERE revision=? AND scope=?", key
            ).fetchone()
            if existing:
                old = json.loads(existing[0])
                if set(task["alertIds"]).issubset(old["alertIds"]):
                    continue
                # An existing assignment at the import revision may only cover a zone.
                task["alertIds"] = sorted(set(old["alertIds"]) | set(task["alertIds"]))
                task["previous"] = old
                if old.get("pr"):
                    task["pr"] = old["pr"]
            db.execute(
                "INSERT OR REPLACE INTO tasks (revision,scope,payload) VALUES (?,?,?)",
                (*key, json.dumps(task)),
            )
        db.execute("INSERT OR REPLACE INTO cursor VALUES (1,?)", (history["head"],))
        pending = []
        for (payload,) in db.execute("SELECT payload FROM tasks WHERE done=0 ORDER BY rowid"):
            task = json.loads(payload)
            task.setdefault("scope", "issuer/" + str(task["ticker"]))
            pending.append(task)
        return pending


def _maybe_ingest_filings(ticker: str, enabled: bool) -> str:
    if not enabled:
        return "skipped (disabled)"
    if not os.environ.get("SEC_USER_AGENT", "").strip():
        return "skipped (SEC_USER_AGENT unset)"
    try:
        from scripts.analysis.filings_adapter import ingest_ticker

        docs = ingest_ticker(ticker)
        return f"ok ({len(docs)} doc(s) synced)"
    except Exception as exc:  # noqa: BLE001 — fail-open for CI/offline resilience
        return f"error ({exc})"


def _recommended_command(ticker: str, alerts: list[dict[str, Any]]) -> str:
    ids = [str(a.get("id") or "") for a in alerts]
    if any(aid.startswith(("ZONE:", "GATE1:")) for aid in ids):
        return f"/thesis-update {ticker} gap"
    return f"/thesis-update {ticker}"


def _read_market_signals(analysis_dir: Path, sym: str) -> dict[str, Any]:
    cfg_path = analysis_dir / f"{sym}.json"
    if not cfg_path.is_file():
        return {}
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    market = cfg.get("market") if isinstance(cfg, dict) else None
    if not isinstance(market, dict):
        return {}
    signals: dict[str, Any] = {}
    if isinstance(market.get("nextEarningsDate"), str) and market["nextEarningsDate"].strip():
        signals["nextEarningsDate"] = market["nextEarningsDate"].strip()
    if isinstance(market.get("insiderActivity"), dict):
        signals["insiderActivity"] = market["insiderActivity"]
    return signals


def _read_latest_price_shock(analysis_dir: Path, sym: str) -> dict[str, Any] | None:
    hist_path = analysis_dir / f"{sym}.history.json"
    if not hist_path.is_file():
        return None
    try:
        _symbol, series = load_price_series(hist_path)
        return compute_latest_move(series)
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _read_parameter_proposal_summary(
    sym: str, analysis_dir: Path, root_data_dir: Path, today: datetime.date
) -> dict[str, Any] | None:
    try:
        configs, fund_prices, _ = load_analysis_universe(
            analysis_dir,
            fund_file=root_data_dir / "fund_data.json",
            holdings_file=root_data_dir / "holdings_details.json",
        )
        if sym not in configs:
            return None
        prop = propose_ticker_parameters(
            sym, configs, fund_prices, analysis_dir=analysis_dir, as_of=today, snapshot_only=True
        )
    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        return None
    cur_v = prop.get("currentValuation") or {}
    prop_v = prop.get("proposedValuation") or {}
    return {
        "driftDetected": bool(prop.get("driftDetected")),
        "driftReasons": list(prop.get("driftReasons") or []),
        "horizonCurrent": prop["horizon"]["current"],
        "horizonProposed": prop["horizon"]["proposed"],
        "currentZone": cur_v.get("zone"),
        "proposedZone": prop_v.get("zone"),
        "expectedCagrDelta": prop.get("expectedCagrDelta"),
    }


def build_ticker_triage_packet(
    ticker: str,
    alerts: list[dict[str, Any]],
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    lessons_path: Path = DEFAULT_LESSONS_PATH,
    as_of: datetime.date | None = None,
    ingest_filings: bool = False,
    news: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a read-only pre-research triage packet for one ticker."""
    sym = ticker.strip().upper()
    today = as_of or datetime.datetime.now(datetime.timezone.utc).date()
    ingest_status = _maybe_ingest_filings(sym, ingest_filings)

    gaps = analyze_portfolio_gaps(
        analysis_dir,
        snapshot_only=True,
        as_of=today,
        fund_file=root_data_dir / "fund_data.json",
        holdings_file=root_data_dir / "holdings_details.json",
    )
    gap_row = next((g for g in gaps if str(g.get("symbol") or "").upper() == sym), {})
    val = gap_row.get("valuation") or {}
    cal_report = build_calibration_report(
        analysis_dir=analysis_dir,
        root_data_dir=root_data_dir,
        ticker=sym,
        as_of=today,
    )
    cal_row = (cal_report.get("perTicker") or [{}])[0]
    lessons = load_lessons(lessons_path, ticker=sym)
    market_signals = _read_market_signals(analysis_dir, sym)
    latest_shock = _read_latest_price_shock(analysis_dir, sym)
    if latest_shock is not None:
        market_signals["latestPriceShock"] = latest_shock
    param_prop = _read_parameter_proposal_summary(sym, analysis_dir, root_data_dir, today)
    if param_prop is not None:
        market_signals["parameterProposal"] = param_prop

    snapshot_block: dict[str, Any] = {
        "zone": val.get("zone"),
        "action": val.get("action"),
        "expectedCagr": val.get("expectedCagr"),
        "geometricCagr": val.get("geometricCagr"),
        "currentWeight": gap_row.get("currentWeight"),
        "targetWeight": val.get("targetWeight"),
        "maxWeight": gap_row.get("maxWeight"),
        "surprisalScore": gap_row.get("surprisalScore"),
        "hygieneFlags": [str(f.get("code") or "") for f in (gap_row.get("hygieneFlags") or [])],
    }
    snapshot_block.update(market_signals)

    return {
        "ticker": sym,
        "triggers": [
            {
                "id": str(a.get("id") or ""),
                "severity": str(a.get("severity") or ""),
                "title": str(a.get("title") or ""),
            }
            for a in alerts
        ],
        **({"watchlistNews": news} if news is not None else {}),
        "filingsIngestStatus": ingest_status,
        "snapshot": snapshot_block,
        "calibration": {
            "resolved": cal_row.get("resolved", 0),
            "open": cal_row.get("open", 0),
            "overdue": cal_row.get("overdue", 0),
            "brierScore": cal_row.get("brierScore"),
            "meanBias": cal_row.get("meanBias"),
        },
        "activeLessons": [
            {
                "date": str(item.get("date") or ""),
                "ticker": str(item.get("ticker") or ""),
                "regime_tag": str(item.get("regime_tag") or ""),
                "rule": str(item.get("rule") or ""),
            }
            for item in lessons[:4]
        ],
        "recommendedCommand": _recommended_command(sym, alerts),
    }


def _load_alerts_from_state(alerts_state_path: Path) -> list[dict[str, Any]]:
    if not alerts_state_path.is_file():
        return []
    try:
        state = json.loads(alerts_state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(state, dict):
        return []
    for key in ("transitionAlerts", "alerts"):
        raw = state.get(key)
        if isinstance(raw, list):
            return [a for a in raw if isinstance(a, dict)]
    collected: list[dict[str, Any]] = []
    for key in ("new", "escalated"):
        raw = state.get(key)
        if isinstance(raw, list):
            collected.extend(a for a in raw if isinstance(a, dict))
    return collected


def build_triage_brief(
    *,
    ticker: str | None = None,
    alerts_state_path: Path | None = None,
    active_alerts: bool = False,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    lessons_path: Path = DEFAULT_LESSONS_PATH,
    as_of: datetime.date | None = None,
    ingest_filings: bool = False,
    news: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build triage packets from a single ticker, a transition state file, or live alerts."""
    today = as_of or datetime.datetime.now(datetime.timezone.utc).date()

    if ticker:
        sym = ticker.strip().upper()
        packet = build_ticker_triage_packet(
            sym,
            [],
            analysis_dir=analysis_dir,
            root_data_dir=root_data_dir,
            lessons_path=lessons_path,
            as_of=today,
            ingest_filings=ingest_filings,
            news=news.get(sym) if news else None,
        )
        return {
            "asOf": today.isoformat(),
            "mode": "ticker",
            "packetCount": 1,
            "packets": [packet],
        }

    alerts: list[dict[str, Any]] = []
    mode = "active-alerts"
    if alerts_state_path is not None:
        mode = "transition-state"
        alerts = _load_alerts_from_state(alerts_state_path)
    elif active_alerts:
        res = evaluate_all_alerts(
            analysis_dir=analysis_dir,
            root_data_dir=root_data_dir,
            as_of=today,
            snapshot_only=True,
        )
        alerts = list((res.get("payload") or {}).get("alerts") or [])

    grouped = extract_triage_triggers(alerts)
    if news:
        if not active_alerts and alerts_state_path is None:
            mode = "watchlist-news"
        for sym in news:
            grouped.setdefault(sym, [])
    packets = [
        build_ticker_triage_packet(
            sym,
            sym_alerts,
            analysis_dir=analysis_dir,
            root_data_dir=root_data_dir,
            lessons_path=lessons_path,
            as_of=today,
            ingest_filings=ingest_filings,
            news=news.get(sym) if news else None,
        )
        for sym, sym_alerts in grouped.items()
    ]
    return {
        "asOf": today.isoformat(),
        "mode": mode,
        "packetCount": len(packets),
        "packets": packets,
    }


def _fmt_pct(val: Any, *, signed: bool = False) -> str:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return "n/a"
    return f"{float(val):+.1%}" if signed else f"{float(val):.1%}"


def format_triage_markdown(brief: dict[str, Any]) -> str:
    """Render triage packets as concise Markdown (empty string when 0 packets)."""
    packets = brief.get("packets") or []
    if not packets:
        return ""

    lines = [f"### Pre-Research Triage Brief (`{brief['asOf']}`)", ""]
    for pkt in packets:
        snap = pkt["snapshot"]
        cal = pkt["calibration"]
        trig_text = ", ".join(f"`{t['id']}`" for t in pkt["triggers"]) or "manual"
        flags_text = ", ".join(snap["hygieneFlags"]) if snap["hygieneFlags"] else "none"
        brier_str = f"{cal['brierScore']:.4f}" if cal.get("brierScore") is not None else "n/a"
        lines.extend(
            [
                f"#### `{pkt['ticker']}` — next: `{pkt['recommendedCommand']}`",
                f"- **Triggers:** {trig_text} (filings ingest: {pkt['filingsIngestStatus']})",
                (
                    f"- **Valuation & Sizing:** zone `{snap.get('zone') or 'n/a'}`, "
                    f"action `{snap.get('action') or 'n/a'}`, "
                    f"E[CAGR] `{_fmt_pct(snap.get('expectedCagr'))}`, "
                    f"Geo `{_fmt_pct(snap.get('geometricCagr'))}`, "
                    f"weight `{_fmt_pct(snap.get('currentWeight'))}` vs "
                    f"target `{_fmt_pct(snap.get('targetWeight'))}` "
                    f"(cap `{_fmt_pct(snap.get('maxWeight'))}`), flags: `{flags_text}`"
                ),
                (
                    f"- **Calibration:** resolved={cal.get('resolved', 0)}, "
                    f"open={cal.get('open', 0)}, overdue={cal.get('overdue', 0)}, "
                    f"Brier={brier_str}, bias={_fmt_pct(cal.get('meanBias'), signed=True)}"
                ),
            ]
        )
        if "watchlistNews" in pkt:
            news = pkt["watchlistNews"]
            verified = sum(r["verified"] for r in news["reviews"])
            lines.append(
                f"- **Watchlist news** ({news['collected']}): {verified} verified, "
                f"{len(news['reviews'])-verified} unverified, {news['pending']} pending, "
                f"{len(news['gaps'])} coverage gaps"
            )
        signal_bits: list[str] = []
        if snap.get("nextEarningsDate"):
            signal_bits.append(f"next earnings `{snap['nextEarningsDate']}`")
        insider = snap.get("insiderActivity")
        if isinstance(insider, dict):
            signal_bits.append(
                f"Form 4 90d `{insider.get('buys90d', 0)}B/{insider.get('sells90d', 0)}S` "
                f"(net `{insider.get('netShares90d', 0):+,.0f}` sh)"
            )
            if insider.get("form144Count90d", 0) > 0:
                val_m = float(insider.get("form144Value90d") or 0.0) / 1e6
                signal_bits.append(
                    f"Form 144 90d `{insider['form144Count90d']}` notice(s) "
                    f"(`{insider.get('form144Shares90d', 0):,.0f}` sh, `${val_m:.1f}M`)"
                )
        shock = snap.get("latestPriceShock")
        if isinstance(shock, dict):
            z_val = shock.get("zScore")
            z_bit = f" ({z_val:+.2f}σ)" if isinstance(z_val, (int, float)) else ""
            shock_tag = " [2σ+ SHOCK]" if shock.get("isShock") else ""
            signal_bits.append(
                f"latest move `{shock.get('pctChange', 0.0):+.2f}%`{z_bit}{shock_tag}"
            )
        if signal_bits:
            lines.append(f"- **Catalysts & Insider Signals:** {', '.join(signal_bits)}")
        pprop = snap.get("parameterProposal")
        if isinstance(pprop, dict) and pprop.get("driftDetected"):
            reasons_txt = ", ".join(pprop.get("driftReasons") or []) or "drift"
            lines.append(
                f"- **Parameter Proposal (read-only):** `{reasons_txt}` "
                f"(zone `{pprop.get('currentZone') or 'n/a'}` -> `{pprop.get('proposedZone') or 'n/a'}`, "
                f"ΔE[CAGR] `{_fmt_pct(pprop.get('expectedCagrDelta'), signed=True)}`)"
            )
        if pkt["activeLessons"]:
            lines.append("- **Active Lessons:**")
            for lesson in pkt["activeLessons"]:
                lines.append(f"  - [{lesson['ticker']}/{lesson['regime_tag']}] {lesson['rule']}")
        lines.append("")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--changes-since",
        metavar="SHA",
        help="Replay committed alert transitions as JSON without live inputs.",
    )
    parser.add_argument(
        "--backfill", action="store_true", help="Include the initial active backlog in replay."
    )
    parser.add_argument("--ticker", type=str, default=None)
    parser.add_argument("--from-alerts-state", type=Path, default=None)
    parser.add_argument("--active-alerts", action="store_true")
    parser.add_argument("--ingest-filings", action="store_true")
    parser.add_argument(
        "--news-dir", type=Path, help="Include local watchlist news and coverage gaps"
    )
    parser.add_argument("--markdown-out", type=Path, default=None)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--lessons-path", type=Path, default=DEFAULT_LESSONS_PATH)
    parser.add_argument("--as-of", type=str, default=None)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for event-driven pre-research triage briefs."""
    args = _build_parser().parse_args(argv)
    if args.backfill and args.changes_since is None:
        print("Error: --backfill requires --changes-since", file=sys.stderr)
        return 2
    if args.changes_since is not None:
        try:
            if (
                args.ticker is not None
                or args.active_alerts
                or args.from_alerts_state is not None
                or args.ingest_filings
                or args.news_dir is not None
                or args.markdown_out is not None
                or args.as_of is not None
                or args.data_dir != DEFAULT_ANALYSIS_DIR
                or args.root_data_dir != DEFAULT_ROOT_DATA_DIR
                or args.lessons_path != DEFAULT_LESSONS_PATH
            ):
                raise ValueError("--changes-since accepts only --json")
            result = research_history(args.changes_since, backfill=args.backfill)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2))
        return 0
    as_of_date: datetime.date | None = None
    if args.as_of:
        try:
            as_of_date = datetime.date.fromisoformat(args.as_of)
        except ValueError:
            sys.stderr.write(f"Error: invalid --as-of date: {args.as_of}\n")
            return 2

    news = None
    if args.news_dir:
        try:
            as_of_date = as_of_date or datetime.datetime.now(datetime.timezone.utc).date()
            news = watchlist_news.triage(args.news_dir, as_of_date)
            if args.ticker and args.ticker.strip().upper() not in news:
                raise ValueError("Ticker absent from news collection")
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            print(f"News error: {exc}", file=sys.stderr)
            return 2
    use_active = args.active_alerts or (
        not args.ticker and args.from_alerts_state is None and not news
    )
    brief = build_triage_brief(
        ticker=args.ticker,
        alerts_state_path=args.from_alerts_state,
        active_alerts=use_active,
        analysis_dir=args.data_dir,
        root_data_dir=args.root_data_dir,
        lessons_path=args.lessons_path,
        as_of=as_of_date,
        ingest_filings=args.ingest_filings,
        news=news,
    )
    markdown = format_triage_markdown(brief)
    if args.markdown_out is not None:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")

    if args.json:
        print(json.dumps(brief, indent=2, ensure_ascii=False))
    else:
        print(markdown or f"No qualifying triage triggers on {brief['asOf']}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
