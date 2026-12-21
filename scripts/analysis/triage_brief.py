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
import sys
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.belief_gap import analyze_portfolio_gaps, load_analysis_universe
from scripts.analysis.calibration_report import build_calibration_report
from scripts.analysis.investment_lessons import DEFAULT_LESSONS_PATH, load_lessons
from scripts.analysis.parameter_proposals import propose_ticker_parameters
from scripts.analysis.price_shocks import compute_latest_move, load_price_series
from scripts.analysis.risk_alerts import evaluate_all_alerts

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
    packets = [
        build_ticker_triage_packet(
            sym,
            sym_alerts,
            analysis_dir=analysis_dir,
            root_data_dir=root_data_dir,
            lessons_path=lessons_path,
            as_of=today,
            ingest_filings=ingest_filings,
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
    parser.add_argument("--ticker", type=str, default=None)
    parser.add_argument("--from-alerts-state", type=Path, default=None)
    parser.add_argument("--active-alerts", action="store_true")
    parser.add_argument("--ingest-filings", action="store_true")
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
    as_of_date: datetime.date | None = None
    if args.as_of:
        try:
            as_of_date = datetime.date.fromisoformat(args.as_of)
        except ValueError:
            sys.stderr.write(f"Error: invalid --as-of date: {args.as_of}\n")
            return 2

    use_active = args.active_alerts or (not args.ticker and args.from_alerts_state is None)
    brief = build_triage_brief(
        ticker=args.ticker,
        alerts_state_path=args.from_alerts_state,
        active_alerts=use_active,
        analysis_dir=args.data_dir,
        root_data_dir=args.root_data_dir,
        lessons_path=args.lessons_path,
        as_of=as_of_date,
        ingest_filings=args.ingest_filings,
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
