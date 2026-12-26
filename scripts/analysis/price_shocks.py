"""Historical stock-price shock detection for ticker reaction-function analysis.

Reads ``data/analysis/<TICKER>.history.json`` (or an explicit ``--history-file``)
and ranks the largest period-to-period price jumps and drawdowns so research
dossiers can attribute historical moves to catalysts (noise vs. thesis killer).
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ANALYSIS_DIR = ROOT / "data" / "analysis"


def load_price_series(path: Path) -> tuple[str, list[tuple[str, float]]]:
    """Load and validate chronological (date, close) pairs from a history JSON file."""
    if not path.is_file():
        raise FileNotFoundError(f"History file not found: {path}")

    return parse_price_series(json.loads(path.read_text(encoding="utf-8")), path)


def parse_price_series(raw: Any, path: Path) -> tuple[str, list[tuple[str, float]]]:
    """Parse a working-tree file or its decoded historical Git blob identically."""
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid history payload in {path}: expected JSON object")

    symbol = str(raw.get("symbol") or path.name.split(".")[0]).strip().upper()
    prices_raw = raw.get("prices")
    if not isinstance(prices_raw, list):
        raise ValueError(f"Invalid history payload in {path}: missing 'prices' list")

    series: list[tuple[str, float]] = []
    for item in prices_raw:
        if not isinstance(item, dict):
            continue
        date_str = item.get("d")
        close_val = item.get("c")
        if not isinstance(date_str, str) or not date_str.strip():
            continue
        if isinstance(close_val, bool) or not isinstance(close_val, (int, float)):
            continue
        close_num = float(close_val)
        if not math.isfinite(close_num) or close_num <= 0:
            continue
        series.append((date_str.strip(), close_num))

    series.sort(key=lambda pair: pair[0])
    return symbol, series


def compute_price_shocks(
    series: list[tuple[str, float]],
    *,
    symbol: str = "",
    top: int = 8,
    min_pct: float = 8.0,
) -> dict[str, Any]:
    """Compute top period-to-period price shocks and z-scores from a price series."""
    if len(series) < 2:
        raise ValueError("Need at least 2 valid price observations to compute shocks")
    if top < 1:
        raise ValueError("top must be >= 1")
    if min_pct < 0:
        raise ValueError("min_pct must be >= 0")

    moves: list[dict[str, Any]] = []
    returns_pct: list[float] = []
    for idx in range(1, len(series)):
        prev_date, prev_close = series[idx - 1]
        curr_date, curr_close = series[idx]
        pct_change = ((curr_close / prev_close) - 1.0) * 100.0
        returns_pct.append(pct_change)
        moves.append(
            {
                "prevDate": prev_date,
                "date": curr_date,
                "prevClose": round(prev_close, 4),
                "close": round(curr_close, 4),
                "pctChange": round(pct_change, 2),
                "direction": "UP" if pct_change >= 0 else "DOWN",
                "_absPct": abs(pct_change),
            }
        )

    std_pct = statistics.stdev(returns_pct) if len(returns_pct) >= 2 else None
    for move in moves:
        z_val = (move["pctChange"] / std_pct) if (std_pct is not None and std_pct > 0) else None
        move["zScore"] = round(z_val, 2) if z_val is not None else None

    filtered = [m for m in moves if m["_absPct"] >= min_pct]
    threshold_fallback = False
    if not filtered:
        filtered = list(moves)
        threshold_fallback = True

    filtered.sort(key=lambda m: (m["_absPct"], m["date"]), reverse=True)
    selected = filtered[:top]
    for item in selected:
        item.pop("_absPct", None)

    return {
        "symbol": symbol,
        "observations": len(series),
        "periodStdPct": round(std_pct, 2) if std_pct is not None else None,
        "minPct": min_pct,
        "thresholdFallback": threshold_fallback,
        "shocks": selected,
    }


def compute_latest_move(series: list[tuple[str, float]]) -> dict[str, Any] | None:
    """Return the latest period-to-period move, z-score, and 2-sigma shock flag."""
    if len(series) < 2:
        return None
    returns_pct = [
        ((series[idx][1] / series[idx - 1][1]) - 1.0) * 100.0 for idx in range(1, len(series))
    ]
    latest_pct = returns_pct[-1]
    std_pct = statistics.stdev(returns_pct) if len(returns_pct) >= 2 else None
    z_val = (latest_pct / std_pct) if (std_pct is not None and std_pct > 0) else None
    return {
        "prevDate": series[-2][0],
        "date": series[-1][0],
        "pctChange": round(latest_pct, 2),
        "zScore": round(z_val, 2) if z_val is not None else None,
        "isShock": bool(z_val is not None and abs(z_val) >= 2.0),
    }


def format_markdown(report: dict[str, Any]) -> str:
    """Render a price-shock report as concise Markdown for dossiers and chat."""
    sym = report.get("symbol") or "UNKNOWN"
    std_val = report.get("periodStdPct")
    std_str = f"{std_val:.2f}%" if isinstance(std_val, (int, float)) else "n/a"
    fallback_note = (
        " (threshold fallback: top moves shown)" if report.get("thresholdFallback") else ""
    )
    lines = [
        f"### {sym} Historical Price Shocks (obs={report['observations']}, period_std={std_str}, min_pct={report['minPct']:.1f}%{fallback_note})",
        "",
        "| Period | Prev -> Close | Move | Z-Score | Direction |",
        "| --- | --- | --- | --- | --- |",
    ]
    for shock in report.get("shocks", []):
        z_val = shock.get("zScore")
        z_str = f"{z_val:+.2f}" if isinstance(z_val, (int, float)) else "n/a"
        lines.append(
            f"| {shock['prevDate']} -> {shock['date']} | "
            f"{shock['prevClose']:.2f} -> {shock['close']:.2f} | "
            f"{shock['pctChange']:+.2f}% | {z_str} | {shock['direction']} |"
        )
    return "\n".join(lines) + "\n"


def _analyze_file(
    path: Path, *, top: int, min_pct: float, ticker_override: str | None = None
) -> dict[str, Any]:
    """Load one history file and return its shock report."""
    symbol, series = load_price_series(path)
    if ticker_override:
        symbol = ticker_override.strip().upper()
    return compute_price_shocks(series, symbol=symbol, top=top, min_pct=min_pct)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ticker", type=str, default=None, help="Ticker symbol under data/analysis/."
    )
    parser.add_argument(
        "--all", action="store_true", help="Analyze all *.history.json files in data/analysis/."
    )
    parser.add_argument(
        "--history-file", type=Path, default=None, help="Explicit path to a *.history.json file."
    )
    parser.add_argument(
        "--top", type=int, default=8, help="Maximum number of shocks to return (default: 8)."
    )
    parser.add_argument(
        "--min-pct", type=float, default=8.0, help="Minimum abs(%%) move threshold (default: 8.0)."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output instead of Markdown.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for historical price-shock analysis."""
    args = _build_parser().parse_args(argv)
    if args.history_file is None and not args.ticker and not args.all:
        sys.stderr.write("Error: provide --ticker <SYM>, --all, or --history-file <PATH>\n")
        return 2

    try:
        if args.all:
            files = sorted(ANALYSIS_DIR.glob("*.history.json"))
            if not files:
                sys.stderr.write(f"Error: no *.history.json files found in {ANALYSIS_DIR}\n")
                return 1
            reports = [_analyze_file(p, top=args.top, min_pct=args.min_pct) for p in files]
            if args.json:
                print(json.dumps(reports, indent=2))
            else:
                print("\n".join(format_markdown(rep).rstrip() for rep in reports))
            return 0

        target_path = (
            args.history_file
            if args.history_file is not None
            else ANALYSIS_DIR / f"{args.ticker.strip().upper()}.history.json"
        )
        report = _analyze_file(
            target_path,
            top=args.top,
            min_pct=args.min_pct,
            ticker_override=args.ticker,
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_markdown(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
