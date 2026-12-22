"""Sliding-window management guidance realization & Empirical-Bayes calibration.

Read-only diagnostic CLI and library that tracks initial full-year management
revenue guidance versus realized actuals (or mid-year raised guides with lower
weight) over a trailing sliding window. Uses the revenue realization ratio
``R = Actual_Rev / Initial_Guide_Rev`` (falling back to
``(1 + actualGrowth) / (1 + initialGuideGrowth)``) shrunk toward ``1.0`` via
Empirical-Bayes shrinkage ``w = n_eff / (n_eff + prior_k)`` and clamped to
prevent cycle-peak extrapolation.

Designed strictly for Stage-1 near-term anchoring (never applied to Bear or
multi-year terminal fade assumptions).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).resolve().parents[2]))
from scripts.analysis.constants import NON_TICKER_ANALYSIS_FILES

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT / "data" / "analysis"
SKIP_FILES = NON_TICKER_ANALYSIS_FILES

DEFAULT_WINDOW_YEARS = 5
DEFAULT_QUARTERLY_WINDOW = 8
SHRINKAGE_PRIOR_K = 3.0
RAISED_GUIDE_WEIGHT = 0.5
MAX_UPWARD_RATIO = 1.10
MIN_DOWNWARD_RATIO = 0.85
BEAT_RATIO_THRESHOLD = 1.005
SANDBAGGER_MIN_RATIO = 1.02
SANDBAGGER_MIN_BEAT_RATE = 0.75
OVER_PROMISER_MAX_RATIO = 0.98
OVER_PROMISER_MAX_BEAT_RATE = 0.25


def _to_finite(raw: Any) -> float | None:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    val = float(raw)
    return val if math.isfinite(val) else None


def _to_positive_finite(raw: Any) -> float | None:
    val = _to_finite(raw)
    return val if val is not None and val > 0 else None


def _clamp(val: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, val))


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _compute_realization_ratio(row: dict[str, Any]) -> float | None:
    init_rev = _to_positive_finite(row.get("initialGuideRevB"))
    act_rev = _to_positive_finite(row.get("actualRevB"))
    if init_rev is not None and act_rev is not None:
        return act_rev / init_rev
    init_g = _to_finite(row.get("initialGuideGrowth"))
    act_g = _to_finite(row.get("actualGrowth"))
    if init_g is None or act_g is None or 1.0 + init_g <= 0 or 1.0 + act_g <= 0:
        return None
    return (1.0 + act_g) / (1.0 + init_g)


def _period_label(row: dict[str, Any]) -> str:
    fy = int(row["fiscalYear"])
    if row.get("period") == "Q" and row.get("fiscalQuarter") is not None:
        return f"Q{int(row['fiscalQuarter'])} FY{fy}"
    return f"FY{fy}"


def _parse_period_meta(raw: dict[str, Any]) -> tuple[str, int | None] | None:
    raw_q = raw.get("fiscalQuarter")
    fq: int | None = None
    if raw_q is not None:
        if isinstance(raw_q, bool) or not isinstance(raw_q, int) or not (1 <= raw_q <= 4):
            return None
        fq = raw_q
    period = str(raw.get("period") or ("Q" if fq is not None else "FY")).strip().upper()
    if period not in ("FY", "Q"):
        return None
    if period == "Q" and fq is None:
        return None
    return period, fq


def _parse_single_guidance_row(
    raw: dict[str, Any], *, include_raised: bool
) -> tuple[str, dict[str, Any]] | None:
    fy = raw.get("fiscalYear")
    if isinstance(fy, bool) or not isinstance(fy, int):
        return None
    meta = _parse_period_meta(raw)
    if meta is None:
        return None
    period, fq = meta
    init_g = _to_finite(raw.get("initialGuideGrowth"))
    init_rev = _to_positive_finite(raw.get("initialGuideRevB"))
    if init_g is not None and 1.0 + init_g <= 0:
        return None
    if init_g is None and init_rev is None:
        return None

    status = str(raw.get("status") or "").strip().lower()
    if not status:
        has_actual = raw.get("actualGrowth") is not None or raw.get("actualRevB") is not None
        status = "open" if not has_actual else "actual"

    if status == "open":
        return (
            "open",
            {
                "fiscalYear": fy,
                "period": period,
                "fiscalQuarter": fq,
                "initialGuideGrowth": init_g,
                "initialGuideRevB": init_rev,
                "sourceUrl": raw.get("sourceUrl"),
            },
        )
    if status == "raised_guide" and not include_raised:
        return None
    if status not in ("actual", "raised_guide"):
        return None

    ratio = _compute_realization_ratio(raw)
    if ratio is None or ratio <= 0:
        return None
    act_g = _to_finite(raw.get("actualGrowth"))
    weight = 1.0 if status == "actual" else RAISED_GUIDE_WEIGHT
    return (
        "resolved",
        {
            "fiscalYear": fy,
            "period": period,
            "fiscalQuarter": fq,
            "status": status,
            "weight": weight,
            "initialGuideGrowth": init_g,
            "actualGrowth": act_g,
            "initialGuideRevB": init_rev,
            "actualRevB": _to_positive_finite(raw.get("actualRevB")),
            "realizationRatio": round(ratio, 4),
            "logRatio": math.log(ratio),
            "growthBeat": (
                round(act_g - init_g, 4) if (act_g is not None and init_g is not None) else None
            ),
            "beat": ratio > BEAT_RATIO_THRESHOLD,
            "sourceUrl": raw.get("sourceUrl"),
        },
    )


def _row_sort_key(row: dict[str, Any]) -> tuple[int, int]:
    return int(row["fiscalYear"]), int(row.get("fiscalQuarter") or 0)


def extract_guidance_rows(
    config: dict[str, Any],
    *,
    window: int | None = None,
    include_raised: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Return trailing resolved guidance rows (chronological) and latest open guide row."""
    raw_items = config.get("guidance_history")
    if not isinstance(raw_items, list) or not raw_items:
        return [], None
    resolved: list[dict[str, Any]] = []
    open_rows: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        parsed = _parse_single_guidance_row(item, include_raised=include_raised)
        if parsed is None:
            continue
        kind, payload = parsed
        if kind == "open":
            open_rows.append(payload)
        else:
            resolved.append(payload)

    resolved.sort(key=_row_sort_key)
    open_rows.sort(key=_row_sort_key)
    is_quarterly = any(r.get("period") == "Q" for r in resolved + open_rows)
    eff_window = (
        window
        if window is not None
        else (DEFAULT_QUARTERLY_WINDOW if is_quarterly else DEFAULT_WINDOW_YEARS)
    )
    if eff_window > 0 and len(resolved) > eff_window:
        resolved = resolved[-eff_window:]
    return resolved, (open_rows[-1] if open_rows else None)


def _classify_regime(shrunk_ratio: float, beat_rate: float) -> str:
    if shrunk_ratio >= SANDBAGGER_MIN_RATIO and beat_rate >= SANDBAGGER_MIN_BEAT_RATE:
        return "SANDBAGGER"
    if shrunk_ratio <= OVER_PROMISER_MAX_RATIO and beat_rate <= OVER_PROMISER_MAX_BEAT_RATE:
        return "OVER_PROMISER"
    return "CALIBRATED"


def _build_open_adjustment(
    open_row: dict[str, Any] | None, shrunk_ratio: float
) -> dict[str, Any] | None:
    if open_row is None:
        return None
    raw_g = open_row.get("initialGuideGrowth")
    init_g = float(raw_g) if isinstance(raw_g, (int, float)) else None
    adj_g = round((1.0 + init_g) * shrunk_ratio - 1.0, 4) if init_g is not None else None
    init_rev = open_row.get("initialGuideRevB")
    adj_rev = round(float(init_rev) * shrunk_ratio, 4) if init_rev is not None else None
    return {
        "fiscalYear": int(open_row["fiscalYear"]),
        "period": open_row.get("period") or "FY",
        "fiscalQuarter": open_row.get("fiscalQuarter"),
        "periodLabel": _period_label(open_row),
        "initialGuideGrowth": round(init_g, 4) if init_g is not None else None,
        "adjustedGrowth": adj_g,
        "initialGuideRevB": init_rev,
        "adjustedRevB": adj_rev,
        "sourceUrl": open_row.get("sourceUrl"),
    }


def apply_guidance_calibration(guide_growth: float, calibration: dict[str, Any] | None) -> float:
    """Apply Stage-1 shrunk realization multiplier to an initial growth guide."""
    if not isinstance(calibration, dict):
        return guide_growth
    ratio = _to_positive_finite(calibration.get("shrunkRatio"))
    if ratio is None or 1.0 + guide_growth <= 0:
        return guide_growth
    return (1.0 + guide_growth) * ratio - 1.0


def evaluate_guidance_calibration(
    config: dict[str, Any],
    *,
    window: int | None = None,
    include_raised: bool = True,
    prior_k: float = SHRINKAGE_PRIOR_K,
) -> dict[str, Any] | None:
    """Compute sliding-window Empirical-Bayes guidance realization calibration."""
    resolved, open_row = extract_guidance_rows(config, window=window, include_raised=include_raised)
    if not resolved:
        return None

    total_w = sum(float(r["weight"]) for r in resolved)
    if total_w <= 0:
        return None
    cadence = "Q" if any(r.get("period") == "Q" for r in resolved) else "FY"
    eff_window = (
        window
        if window is not None
        else (DEFAULT_QUARTERLY_WINDOW if cadence == "Q" else DEFAULT_WINDOW_YEARS)
    )
    mu_log = sum(float(r["weight"]) * float(r["logRatio"]) for r in resolved) / total_w
    raw_ratio = math.exp(mu_log)
    k = max(0.0, float(prior_k))
    shrink_w = total_w / (total_w + k) if (total_w + k) > 0 else 0.0
    shrunk_ratio = _clamp(math.exp(shrink_w * mu_log), MIN_DOWNWARD_RATIO, MAX_UPWARD_RATIO)

    beat_count = sum(1 for r in resolved if r["beat"])
    beat_rate = sum(float(r["weight"]) for r in resolved if r["beat"]) / total_w
    growth_beats = [
        (float(r["weight"]), float(r["growthBeat"]))
        for r in resolved
        if r["growthBeat"] is not None
    ]
    mean_growth_beat = (
        sum(w * b for w, b in growth_beats) / sum(w for w, _ in growth_beats)
        if growth_beats
        else None
    )

    return {
        "symbol": str(config.get("symbol") or "").upper() or None,
        "cadence": cadence,
        "windowYears": eff_window,
        "sampleCount": len(resolved),
        "effectiveWeight": round(total_w, 4),
        "priorK": k,
        "shrinkageWeight": round(shrink_w, 4),
        "includeRaised": include_raised,
        "rawRatio": round(raw_ratio, 4),
        "shrunkRatio": round(shrunk_ratio, 4),
        "rawBiasPct": round(raw_ratio - 1.0, 4),
        "shrunkBiasPct": round(shrunk_ratio - 1.0, 4),
        "beatCount": beat_count,
        "beatRate": round(beat_rate, 4),
        "meanGrowthBeat": round(mean_growth_beat, 4) if mean_growth_beat is not None else None,
        "regime": _classify_regime(shrunk_ratio, beat_rate),
        "stage1Only": True,
        "applyToBear": False,
        "fiscalYears": [int(r["fiscalYear"]) for r in resolved],
        "periods": [_period_label(r) for r in resolved],
        "rows": resolved,
        "openGuide": _build_open_adjustment(open_row, shrunk_ratio),
    }


def format_guidance_brief_line(cal: dict[str, Any]) -> str:
    """Return a single compact diagnostic line suitable for belief_gap reports."""
    n = int(cal["sampleCount"])
    unit = "q" if cal.get("cadence") == "Q" else "y"
    base = (
        f"Guidance Realization ({n}{unit}, {cal['regime']}): "
        f"raw {cal['rawBiasPct']:+.1%} -> shrunk {cal['shrunkBiasPct']:+.1%} "
        f"({cal['shrunkRatio']:.3f}x, {cal['beatCount']}/{n} beats)"
    )
    open_g = cal.get("openGuide")
    if isinstance(open_g, dict):
        label = open_g.get("periodLabel") or f"FY{open_g['fiscalYear']}"
        if (
            open_g.get("initialGuideGrowth") is not None
            and open_g.get("adjustedGrowth") is not None
        ):
            return (
                f"{base} | {label} guide {open_g['initialGuideGrowth']:+.1%} -> "
                f"adj {open_g['adjustedGrowth']:+.1%} [Stage-1 only]"
            )
        if open_g.get("initialGuideRevB") is not None and open_g.get("adjustedRevB") is not None:
            return (
                f"{base} | {label} guide ${open_g['initialGuideRevB']:.2f}B -> "
                f"adj ${open_g['adjustedRevB']:.2f}B [Stage-1 only]"
            )
    return f"{base} [Stage-1 only]"


def format_guidance_report(cal: dict[str, Any]) -> str:
    """Format a multi-line human-readable guidance calibration report."""
    sym = cal.get("symbol") or "TICKER"
    unit = "q" if cal.get("cadence") == "Q" else "y"
    lines = [
        f"=== {sym} — Guidance Realization Calibration "
        f"(window={cal['windowYears']}{unit}, k={cal['priorK']:g}) ===",
        format_guidance_brief_line(cal),
        f"  Effective n={cal['effectiveWeight']:.2f} | shrink_w={cal['shrinkageWeight']:.2f} | "
        f"stage1Only={cal['stage1Only']} | applyToBear={cal['applyToBear']}",
    ]
    for r in cal.get("rows") or []:
        label = _period_label(r)
        if r.get("initialGuideGrowth") is not None and r.get("actualGrowth") is not None:
            beat_txt = (
                f"{r['growthBeat']:+.1%}"
                if isinstance(r.get("growthBeat"), (int, float))
                else "n/a"
            )
            lines.append(
                f"  - {label} [{r['status']}, w={r['weight']:.1f}]: "
                f"guide {r['initialGuideGrowth']:+.1%} -> {r['actualGrowth']:+.1%} "
                f"(R={r['realizationRatio']:.3f}x, Δg={beat_txt})"
            )
        else:
            ig = r.get("initialGuideRevB")
            ag = r.get("actualRevB")
            ig_s = f"${ig:.2f}B" if isinstance(ig, (int, float)) else "n/a"
            ag_s = f"${ag:.2f}B" if isinstance(ag, (int, float)) else "n/a"
            lines.append(
                f"  - {label} [{r['status']}, w={r['weight']:.1f}]: "
                f"guide {ig_s} -> {ag_s} (R={r['realizationRatio']:.3f}x)"
            )
    open_g = cal.get("openGuide")
    if isinstance(open_g, dict):
        label = open_g.get("periodLabel") or f"FY{open_g['fiscalYear']}"
        rev_txt = ""
        if open_g.get("initialGuideRevB") is not None and open_g.get("adjustedRevB") is not None:
            rev_txt = f"${open_g['initialGuideRevB']:.2f}B -> ${open_g['adjustedRevB']:.2f}B"
        if (
            open_g.get("initialGuideGrowth") is not None
            and open_g.get("adjustedGrowth") is not None
        ):
            rev_bit = f" ({rev_txt})" if rev_txt else ""
            lines.append(
                f"  - Open {label}: guide {open_g['initialGuideGrowth']:+.1%} -> "
                f"adj {open_g['adjustedGrowth']:+.1%}{rev_bit}"
            )
        elif rev_txt:
            lines.append(f"  - Open {label}: guide {rev_txt}")
    return "\n".join(lines)


def _tracked_symbols(data_dir: Path) -> list[str]:
    if not data_dir.is_dir():
        return []
    return sorted(
        p.stem.upper()
        for p in data_dir.glob("*.json")
        if p.name not in SKIP_FILES and not p.name.endswith(".history.json")
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--ticker", type=str, help="Ticker symbol to evaluate.")
    group.add_argument("--all", action="store_true", help="Evaluate all tracked tickers.")
    parser.add_argument(
        "--window",
        type=int,
        default=None,
        help="Sliding window size (defaults to 5y for annual FY, 8q for quarterly Q).",
    )
    parser.add_argument(
        "--actual-only",
        action="store_true",
        help="Exclude in-flight raised_guide rows from the realization ratio.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for guidance realization calibration."""
    args = _build_parser().parse_args(argv)
    include_raised = not bool(args.actual_only)

    if args.all:
        results: list[dict[str, Any]] = []
        for sym in _tracked_symbols(args.data_dir):
            cfg = _load_json(args.data_dir / f"{sym}.json")
            if cfg is None:
                continue
            cfg.setdefault("symbol", sym)
            cal = evaluate_guidance_calibration(
                cfg, window=args.window, include_raised=include_raised
            )
            if cal is not None:
                results.append(cal)
        if args.json:
            print(json.dumps(results, indent=2))
        elif not results:
            print("No guidance_history[] entries configured.")
        else:
            print("\n\n".join(format_guidance_report(r) for r in results))
        return 0

    sym = args.ticker.upper()
    cfg = _load_json(args.data_dir / f"{sym}.json")
    if cfg is None:
        sys.stderr.write(f"Error: ticker {sym} not found in {args.data_dir}\n")
        return 1
    cfg.setdefault("symbol", sym)
    cal = evaluate_guidance_calibration(cfg, window=args.window, include_raised=include_raised)
    if cal is None:
        if args.json:
            print(json.dumps({"symbol": sym, "available": False}, indent=2))
        else:
            print(f"{sym}: no guidance_history[] data available.")
        return 0
    print(json.dumps(cal, indent=2) if args.json else format_guidance_report(cal))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
