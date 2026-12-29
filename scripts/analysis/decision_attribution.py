"""End-to-end decision -> trade -> factor attribution CLI (scripts/analysis/decision_attribution.py).

Read-only, zero-network, privacy-safe (percentages, forward returns, and counts
only — never dollar balances or share counts). Joins:
1. Ledger fills (data/transactions.csv, split-adjusted via data/split_history.csv).
2. Investment decisions (data/analysis/<SYM>.json decision_journal[]).
3. 365-day close-to-close selection diagnostics vs. VT (data/historical_prices.json).
4. Governance / sizing discipline (CAP_BREACH overrides vs. trims/exits).
5. Offline FKP 6-factor context (.agents/state/factors/factors_usa.csv + performance_series.json).
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis import valuation_fees
from scripts.analysis.belief_gap import load_analysis_universe
from scripts.analysis.daily_bars import completed_closes, journal_window
from scripts.analysis.factor_attribution import (
    DEFAULT_CACHE_DIR,
    DEFAULT_PERF_PATH,
    analyze_portfolio_factors,
    load_or_fetch_factors,
    load_portfolio_monthly_returns,
)
from scripts.analysis.valuation_replay import _hash
from scripts.utils.market_sessions import is_session, session_on_or_after

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT_DATA_DIR = ROOT / "data"
DEFAULT_ANALYSIS_DIR = DEFAULT_ROOT_DATA_DIR / "analysis"
DEFAULT_FACTORS_CSV = DEFAULT_CACHE_DIR / "factors_usa.csv"

BULLISH_JOURNAL_ACTIONS = frozenset({"BUY", "ADD", "INITIATE", "STRONG BUY", "OPEN_LONG"})
BEARISH_JOURNAL_ACTIONS = frozenset({"TRIM", "SELL", "EXIT", "CLOSE_LONG"})
DATE_MATCH_WINDOW_DAYS = 14


def _load_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def _parse_date(raw: str) -> datetime.date | None:
    text = raw.strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _parse_split_ratio(row: dict[str, str]) -> float | None:
    raw_mult = (row.get("Split Multiplier") or "").strip()
    if raw_mult:
        try:
            val = float(raw_mult)
            if math.isfinite(val) and val > 0:
                return val
        except ValueError:
            pass
    raw_ratio = (row.get("Split Ratio") or "").strip()
    if ":" in raw_ratio:
        left, right = raw_ratio.split(":", 1)
        try:
            num, den = float(left), float(right)
            if den > 0 and num > 0:
                return num / den
        except ValueError:
            return None
    return None


def load_splits_map(splits_path: Path) -> dict[str, list[tuple[datetime.date, float]]]:
    """Load split events keyed by uppercase symbol."""
    if not splits_path.is_file():
        return {}
    splits: dict[str, list[tuple[datetime.date, float]]] = {}
    with splits_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            sym = str(row.get("Symbol") or "").strip().upper()
            dt = _parse_date(str(row.get("Split Date") or ""))
            ratio = _parse_split_ratio(row)
            if sym and dt is not None and ratio is not None:
                splits.setdefault(sym, []).append((dt, ratio))
    return splits


def adjust_price_for_splits(
    price: float,
    trade_date: datetime.date,
    symbol_splits: list[tuple[datetime.date, float]],
) -> float:
    """Adjust an unadjusted fill price forward to post-split basis."""
    mult = 1.0
    for split_date, ratio in symbol_splits:
        if split_date > trade_date:
            mult *= ratio
    return price / mult if mult > 0 else price


def load_transactions_for_attribution(
    transactions_path: Path,
    splits_map: dict[str, list[tuple[datetime.date, float]]],
    *,
    tracked_symbols: set[str],
    ticker_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Read Buy/Sell fills in the tracked universe without retaining share counts."""
    if not transactions_path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    target = ticker_filter.strip().upper() if ticker_filter else None

    with transactions_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            sym = str(row.get("Security") or "").strip().upper()
            if not sym or sym not in tracked_symbols:
                continue
            if target and sym != target:
                continue
            side = str(row.get("Order Type") or "").strip().title()
            if side not in {"Buy", "Sell"}:
                continue
            dt = _parse_date(str(row.get("Trade Date") or ""))
            try:
                raw_price = float(row.get("Executed Price") or "")
            except ValueError:
                continue
            if dt is None or not math.isfinite(raw_price) or raw_price <= 0:
                continue

            adj_price = adjust_price_for_splits(raw_price, dt, splits_map.get(sym, []))
            decision_id = str(row.get("Decision ID") or "").strip() or None
            rows.append(
                {
                    "ticker": sym,
                    "tradeDate": dt,
                    "side": side,
                    "adjustedPrice": adj_price,
                    "decisionId": decision_id,
                    "payment": (
                        valuation_fees._payment(row)
                        if (row.get("Fee") or "").strip() and row.get("Quantity")
                        else None
                    ),
                }
            )
    rows.sort(key=lambda r: (r["tradeDate"], r["ticker"], r["side"]))
    return rows


def _journal_direction(action: str) -> str | None:
    upper = action.strip().upper()
    if upper in BULLISH_JOURNAL_ACTIONS:
        return "Buy"
    if upper in BEARISH_JOURNAL_ACTIONS:
        return "Sell"
    return None


def _collect_journal_index(
    configs: dict[str, dict[str, Any]],
    cutoff: datetime.date | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    by_id: dict[str, dict[str, Any]] = {}
    by_ticker: dict[str, list[dict[str, Any]]] = {}
    ambiguous: set[str] = set()
    for sym, cfg in sorted(configs.items()):
        if not isinstance(cfg, dict):
            continue
        for entry in cfg.get("decision_journal") or []:
            if not isinstance(entry, dict):
                continue
            dt = _parse_date(str(entry.get("date") or ""))
            action = str(entry.get("action") or "").strip().upper()
            if dt is None or not action or (cutoff is not None and dt > cutoff):
                continue
            jid = str(entry.get("decision_id") or "").strip() or None
            rec = {
                "decisionId": jid,
                "ticker": sym,
                "date": dt,
                "action": action,
                "side": _journal_direction(action),
                "situation": str(entry.get("situation") or ""),
                "alternativesRejected": str(entry.get("alternatives_rejected") or ""),
                "thesisCommit": entry.get("thesis_commit"),
                "artifactPath": entry.get("artifact_path"),
            }
            if jid:
                if jid in by_id:
                    ambiguous.add(jid)
                by_id[jid] = rec
            by_ticker.setdefault(sym, []).append(rec)
    for jid in ambiguous:
        del by_id[jid]
    return by_id, by_ticker


def _match_fill_to_decision(
    fill: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    by_ticker: dict[str, list[dict[str, Any]]],
    *,
    window_days: int = DATE_MATCH_WINDOW_DAYS,
) -> tuple[dict[str, Any] | None, str]:
    explicit_id = fill.get("decisionId")
    if explicit_id:
        rec = by_id.get(explicit_id)
        if (
            rec is not None
            and rec["ticker"] == fill["ticker"]
            and rec["side"] == fill["side"]
            and rec["date"] < fill["tradeDate"]
        ):
            return rec, "explicit"
        return None, "unlinked"

    candidates = [
        rec
        for rec in by_ticker.get(fill["ticker"], [])
        if rec["side"] == fill["side"] and 0 < (fill["tradeDate"] - rec["date"]).days <= window_days
    ]
    if not candidates:
        return None, "unlinked"
    latest = max(rec["date"] for rec in candidates)
    matches = [rec for rec in candidates if rec["date"] == latest]
    if len(matches) != 1:
        return None, "unlinked"
    return matches[0], "date_window"


def _sorted_price_points(price_map: Any) -> list[tuple[datetime.date, float]]:
    if not isinstance(price_map, dict):
        return []
    out: list[tuple[datetime.date, float]] = []
    for raw_d, raw_p in price_map.items():
        if not isinstance(raw_d, str):
            continue
        price = _finite_float(raw_p)
        dt = _parse_date(raw_d)
        if dt is not None and price is not None and price > 0:
            out.append((dt, price))
    out.sort(key=lambda item: item[0])
    return out


def _matched_returns(
    fill: dict[str, Any],
    prices: dict[datetime.date, float],
    benchmark: dict[datetime.date, float],
) -> tuple[float | None, float | None, datetime.date | None]:
    """Compare matched closes over a fixed horizon. Selling reallocates to VT."""
    start = fill["tradeDate"]
    if start.year < 2018 or not is_session(start):
        return None, None, None
    end = session_on_or_after(start + datetime.timedelta(days=365))
    if any(d not in prices or d not in benchmark for d in (start, end)):
        return None, None, None
    asset_return = prices[end] / prices[start] - 1.0
    benchmark_return = benchmark[end] / benchmark[start] - 1.0
    if fill["side"] == "Buy":
        return asset_return, benchmark_return, end
    return benchmark_return, asset_return, end


def _registered(daily: Path, through: datetime.date, ticker: str | None) -> dict[str, Any]:
    """Recover explicit decisions even when an issuer has left the live universe."""
    records: dict[str, Any] = {}
    for path in sorted(daily.glob("*.json")):
        day = datetime.date.fromisoformat(path.stem)
        if day > through:
            continue
        saved = json.loads(path.read_text())
        snap = saved["snapshot"]
        registered_at = datetime.datetime.fromisoformat(snap["registeredAt"])
        if (
            _hash(snap) != saved["digest"]
            or registered_at.utcoffset() != datetime.timedelta(0)
            or registered_at.date() != day
        ):
            raise ValueError("Invalid daily decision record")
        board = snap.get("decisionBoard", {})
        for key, item in board.get("decisions", {}).items():
            symbol = item["ticker"]
            if ticker and ticker.strip().upper() != symbol:
                continue
            if key in records:
                raise ValueError("Reused frozen decision ID")
            records[key] = {
                **item,
                "date": day,
                "decisionId": key,
                "side": _journal_direction(item["action"]),
                "snapshotDigest": saved["digest"],
                "recommendation": board["recommendations"][symbol],
            }
    return records


def _parents(rows: list[dict[str, Any]], payments: dict[str, list[Any]]) -> list[dict[str, Any]]:
    decisions: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row["matchedBy"] == "explicit":
            decisions.setdefault(row["decisionId"], dict(row))
    for key, record in decisions.items():
        fees = payments[key]
        record["fillCount"] = len(fees)
        record["feeBps"] = (
            None
            if None in fees
            else 10000 * math.fsum(p[1] for p in fees) / math.fsum(p[0] for p in fees)
        )
    return list(decisions.values())


def _summarize_fill_group(rows: list[dict[str, Any]]) -> dict[str, Any]:
    with_alpha = [r for r in rows if r.get("selectionSpread") is not None]
    if not with_alpha:
        return {
            "count": len(rows),
            "scoredCount": 0,
            "avgSelectedReturn": None,
            "avgAlternativeReturn": None,
            "avgSelectionSpread": None,
            "beatAlternativeRate": None,
        }
    avg_fill = sum(float(r["selectedReturn"]) for r in with_alpha) / len(with_alpha)
    avg_vt = sum(float(r["alternativeReturn"]) for r in with_alpha) / len(with_alpha)
    avg_ex = sum(float(r["selectionSpread"]) for r in with_alpha) / len(with_alpha)
    beats = sum(1 for r in with_alpha if float(r["selectionSpread"]) > 0)
    return {
        "count": len(rows),
        "scoredCount": len(with_alpha),
        "avgSelectedReturn": round(avg_fill, 4),
        "avgAlternativeReturn": round(avg_vt, 4),
        "avgSelectionSpread": round(avg_ex, 4),
        "beatAlternativeRate": round(beats / len(with_alpha), 4),
    }


def _evaluate_sizing_discipline(
    configs: dict[str, dict[str, Any]],
    analysis_dir: Path,
    *,
    ticker_filter: str | None = None,
    cutoff: datetime.date,
) -> dict[str, Any]:
    target = ticker_filter.strip().upper() if ticker_filter else None
    rows: list[dict[str, Any]] = []
    for sym, cfg in sorted(configs.items()):
        if target and sym != target:
            continue
        hist_raw = _load_json_dict(analysis_dir / f"{sym}.history.json")
        closes = completed_closes(hist_raw, sym, cutoff)
        for entry in cfg.get("decision_journal") or []:
            if not isinstance(entry, dict):
                continue
            action = str(entry.get("action") or "").strip().upper()
            text = (
                f"{entry.get('situation') or ''} {entry.get('alternatives_rejected') or ''}"
            ).lower()
            is_trim = action in BEARISH_JOURNAL_ACTIONS
            is_override = action in {"HOLD", "WATCH"} and any(
                tok in text for tok in ("cap_breach", "override", "kelly", "cap ")
            )
            if not (is_trim or is_override):
                continue
            dt = _parse_date(str(entry.get("date") or ""))
            if dt is not None and dt > cutoff:
                continue
            window = journal_window(closes, dt, cutoff) if dt else {"status": "bad_date"}
            rows.append(
                {
                    "ticker": sym,
                    "date": str(entry.get("date") or ""),
                    "action": action,
                    "classification": "trim_or_exit" if is_trim else "cap_override",
                    "forwardReturn": None,
                    **window,
                }
            )
    return {
        "basis": "From next session to latest available, 13 and 26 weeks and 365 days. Price only.",
        "trimOrExitCount": sum(1 for r in rows if r["classification"] == "trim_or_exit"),
        "capOverrideCount": sum(1 for r in rows if r["classification"] == "cap_override"),
        "events": rows,
    }


def _load_offline_factor_context(
    perf_path: Path,
    factors_csv: Path,
    cutoff: datetime.date,
) -> dict[str, Any] | None:
    if not perf_path.is_file() or not factors_csv.is_file():
        return None
    try:
        port_m = load_portfolio_monthly_returns(perf_path, series_key="^LZ", as_of=cutoff)
        port_m = port_m.loc[port_m.index < cutoff.strftime("%Y-%m")]
        factors_df = load_or_fetch_factors(
            cache_dir=DEFAULT_CACHE_DIR, offline=True, factors_csv=factors_csv
        )
        report = analyze_portfolio_factors(port_m, factors_df, series_key="^LZ", region="USA")
    except (FileNotFoundError, KeyError, ValueError, ArithmeticError, np.linalg.LinAlgError):
        return None
    fkp = report["models"].get("Buffett-6 (FKP)")
    if not isinstance(fkp, dict):
        return None
    betas = fkp.get("betas") or {}
    return {
        "model": "Buffett-6 (FKP)",
        "startMonth": fkp.get("start_month"),
        "endMonth": fkp.get("end_month"),
        "nMonths": fkp.get("n_months"),
        "alphaAnnual": fkp.get("alpha_annual"),
        "alphaTHac": fkp.get("alpha_t_hac"),
        "betas": {
            k: round(float(betas[k]["beta"]), 4) for k in ("MKT", "BAB", "QMJ") if k in betas
        },
    }


def analyze_decision_attribution(
    *,
    analysis_dir: Path = DEFAULT_ANALYSIS_DIR,
    root_data_dir: Path = DEFAULT_ROOT_DATA_DIR,
    factors_csv: Path = DEFAULT_FACTORS_CSV,
    perf_path: Path | None = None,
    ticker: str | None = None,
    as_of: datetime.date | None = None,
    daily: Path | None = None,
) -> dict[str, Any]:
    """Join transactions, decision_journal entries, VT benchmarks, and offline FKP factors."""
    fund_file = root_data_dir / "fund_data.json"
    holdings_file = root_data_dir / "holdings_details.json"
    configs, _fund_data, _holdings = load_analysis_universe(
        analysis_dir, fund_file=fund_file, holdings_file=holdings_file
    )
    cutoff = as_of or datetime.datetime.now(datetime.timezone.utc).date()
    registered = _registered(
        daily or root_data_dir.parent / ".agents/state/valuation_learning/daily", cutoff, ticker
    )
    tracked_symbols = set(configs) | {r["ticker"] for r in registered.values()}
    splits_map = {
        sym: [(d, r) for d, r in values if d <= cutoff]
        for sym, values in load_splits_map(root_data_dir / "split_history.csv").items()
    }
    fills = load_transactions_for_attribution(
        root_data_dir / "transactions.csv",
        splits_map,
        tracked_symbols=tracked_symbols,
        ticker_filter=ticker,
    )
    by_id, by_ticker = _collect_journal_index(configs, cutoff)
    by_id.update(registered)
    payments: dict[str, list[Any]] = {}

    hist_prices = _load_json_dict(root_data_dir / "historical_prices.json")
    vt_points = {d: p for d, p in _sorted_price_points(hist_prices.get("VT")) if d <= cutoff}
    points_cache: dict[str, dict[datetime.date, float]] = {}

    joined_rows: list[dict[str, Any]] = []
    for fill in fills:
        if fill["tradeDate"] > cutoff:
            continue
        sym = fill["ticker"]
        if sym not in points_cache:
            points_cache[sym] = {
                d: p for d, p in _sorted_price_points(hist_prices.get(sym)) if d <= cutoff
            }
        fill_ret, vt_ret, end = _matched_returns(fill, points_cache[sym], vt_points)
        excess_vs_vt = fill_ret - vt_ret if fill_ret is not None and vt_ret is not None else None

        decision, matched_by = _match_fill_to_decision(fill, by_id, by_ticker)
        if decision and matched_by == "explicit":
            payments.setdefault(decision["decisionId"], []).append(fill["payment"])
        joined_rows.append(
            {
                "ticker": sym,
                "tradeDate": fill["tradeDate"].isoformat(),
                "side": fill["side"],
                "adjustedPrice": round(fill["adjustedPrice"], 4),
                "endDate": end.isoformat() if end else None,
                "selected": sym if fill["side"] == "Buy" else "VT",
                "alternative": "VT" if fill["side"] == "Buy" else sym,
                "matchedBy": matched_by,
                "decisionId": decision["decisionId"] if decision else None,
                "decisionDate": decision["date"].isoformat() if decision else None,
                "decisionAction": decision["action"] if decision else None,
                "selectedReturn": round(fill_ret, 4) if fill_ret is not None else None,
                "alternativeReturn": round(vt_ret, 4) if vt_ret is not None else None,
                "selectionSpread": round(excess_vs_vt, 4) if excess_vs_vt is not None else None,
            }
        )

    by_match_mode: dict[str, dict[str, Any]] = {}
    for mode in ("explicit", "date_window", "unlinked"):
        sub = [r for r in joined_rows if r["matchedBy"] == mode]
        by_match_mode[mode] = _summarize_fill_group(sub)

    parents = _parents(joined_rows, payments)
    frozen = [row for row in parents if row["decisionId"] in registered]
    by_sym: dict[str, dict[str, Any]] = {}
    for sym in sorted({r["ticker"] for r in parents}):
        by_sym[sym] = _summarize_fill_group([r for r in parents if r["ticker"] == sym])

    resolved_perf = (
        perf_path if perf_path is not None else root_data_dir / "output" / "performance_series.json"
    )
    if not resolved_perf.is_file() and perf_path is None and root_data_dir == DEFAULT_ROOT_DATA_DIR:
        resolved_perf = DEFAULT_PERF_PATH

    return {
        "asOf": cutoff.isoformat(),
        "tickerFilter": ticker.strip().upper() if ticker else None,
        "summary": _summarize_fill_group(parents),
        "parents": parents,
        "prospective": {
            "registered": len(registered),
            "unexecuted": sorted(set(registered) - {row["decisionId"] for row in frozen}),
            "summary": _summarize_fill_group(frozen),
            "evidence": {
                k: {
                    "digest": v["snapshotDigest"],
                    "recommendation": v["recommendation"],
                    "overrideReason": v["overrideReason"],
                }
                for k, v in registered.items()
            },
        },
        "trackedFillCount": len(joined_rows),
        "returnBasis": "365-day matched historical closes, first explicit fill per decision, sells switch to VT",
        "scope": "Tracked or frozen issuers. Explicit links measure selection at matched closes before costs. Prospective counts require a pre-trade daily snapshot.",
        "byMatchMode": by_match_mode,
        "byTicker": by_sym,
        "sizingDiscipline": _evaluate_sizing_discipline(
            configs, analysis_dir, ticker_filter=ticker, cutoff=cutoff
        ),
        "factorContext": _load_offline_factor_context(resolved_perf, factors_csv, cutoff),
        "fills": joined_rows,
    }


def _fmt_pct(val: float | None, *, signed: bool = False) -> str:
    if val is None:
        return "n/a"
    return f"{val:+.1%}" if signed else f"{val:.1%}"


def format_decision_attribution(report: dict[str, Any]) -> str:
    """Format decision-to-trade attribution cleanly without dollar balances or share counts."""
    s = report["summary"]
    bm = report["byMatchMode"]
    sd = report["sizingDiscipline"]
    fc = report["factorContext"]
    scope = report["tickerFilter"] or "ALL"

    lines = [
        f"=== Decision -> Trade -> Factor Attribution [{scope}] ===",
        f"Tracked fills={report['trackedFillCount']} | {report['returnBasis']}",
        report["scope"],
        f"Frozen before execution={report['prospective']['summary']['count']} | "
        f"unexecuted={len(report['prospective']['unexecuted'])}",
        (
            f"Decisions: count={s['count']} (scored={s['scoredCount']}) | "
            f"avgSelected={_fmt_pct(s['avgSelectedReturn'], signed=True)} vs "
            f"alternative={_fmt_pct(s['avgAlternativeReturn'], signed=True)} | "
            f"selectionSpread={_fmt_pct(s['avgSelectionSpread'], signed=True)} "
            f"(beatAlternative={_fmt_pct(s['beatAlternativeRate'])})"
        ),
        (
            f"Linkage: explicit={bm['explicit']['count']}, "
            f"date_window(prior 1–14d)={bm['date_window']['count']}, "
            f"unlinked={bm['unlinked']['count']}"
        ),
        (
            f"Sizing Governance Events: trim/exit={sd['trimOrExitCount']}, "
            f"cap_overrides={sd['capOverrideCount']}"
        ),
    ]
    if fc is not None:
        betas_str = ", ".join(f"{k}={v:+.2f}" for k, v in (fc.get("betas") or {}).items())
        lines.append(
            f"Factor Context ({fc['model']}, {fc['startMonth']}..{fc['endMonth']}, N={fc['nMonths']}m): "
            f"alpha={fc['alphaAnnual']:+.2%}/yr (t_HAC={fc['alphaTHac']:+.2f}) | {betas_str}"
        )
    if report["byTicker"]:
        lines.extend(["", "Per-Ticker Decision Attribution:"])
        for sym, row in report["byTicker"].items():
            lines.append(
                f"  - {sym}: n={row['count']} (scored={row['scoredCount']}) | "
                f"avgSelected={_fmt_pct(row['avgSelectedReturn'], signed=True)} | "
                f"selectionSpread={_fmt_pct(row['avgSelectionSpread'], signed=True)} "
                f"(beatAlternative={_fmt_pct(row['beatAlternativeRate'])})"
            )
    return "\n".join(lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", type=str, default=None)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_ANALYSIS_DIR)
    parser.add_argument("--root-data-dir", type=Path, default=DEFAULT_ROOT_DATA_DIR)
    parser.add_argument("--factors-csv", type=Path, default=DEFAULT_FACTORS_CSV)
    parser.add_argument("--perf-path", type=Path, default=None)
    parser.add_argument("--as-of", type=datetime.date.fromisoformat)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for decision -> trade -> factor attribution."""
    args = _build_parser().parse_args(argv)
    report = analyze_decision_attribution(
        analysis_dir=args.data_dir,
        root_data_dir=args.root_data_dir,
        factors_csv=args.factors_csv,
        perf_path=args.perf_path,
        ticker=args.ticker,
        as_of=args.as_of,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_decision_attribution(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
