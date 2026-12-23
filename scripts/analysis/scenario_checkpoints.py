"""Propose (and optionally apply) dated EPS-checkpoint predictions from scenario configs.

Reads ``data/analysis/<TICKER>.json`` and prints proposed prediction entries as
JSON to stdout. Remains read-only by default; pass ``--apply`` to append new
non-duplicate checkpoints to ``predictions[]`` and ``--quarterly`` to generate
upcoming quarter-end TTM EPS milestones. Design:
docs/research/kelly-tier-b-design.md (Design 4) & compounding-research-engine.md (L5).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from scripts.analysis.belief_gap import resolve_scenario_eps_at_time

ANALYSIS_DIR = Path(__file__).resolve().parents[2] / "data" / "analysis"
_QUARTER_END_MONTH_DAYS: tuple[tuple[int, int], ...] = (
    (3, 31),
    (6, 30),
    (9, 30),
    (12, 31),
)


def load_config(ticker: str, analysis_dir: Path | None = None) -> dict[str, Any]:
    directory = analysis_dir or ANALYSIS_DIR
    with open(directory / f"{ticker.upper()}.json", encoding="utf-8") as f:
        config: dict[str, Any] = json.load(f)
    return config


def _positive_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) and val > 0 else None


def _scenario_terminal_eps(scenario: dict[str, Any], eps: float, horizon: int) -> float:
    projected = resolve_scenario_eps_at_time(
        eps, scenario.get("growth"), float(horizon), float(horizon)
    )
    if projected is not None:
        return projected
    return eps * (1.0 + float(scenario["growth"]["epsCagr"])) ** horizon


def _extract_valid_scenarios(
    config: dict[str, Any], *, eps: float = 1.0, horizon: int = 5
) -> list[dict[str, Any]]:
    raw_scenarios = config.get("scenarios")
    if not isinstance(raw_scenarios, list):
        return []

    scenarios = []
    for scenario in raw_scenarios:
        if not isinstance(scenario, dict):
            continue
        if str(scenario.get("name") or "").upper().startswith("RETIRED"):
            continue
        growth = scenario.get("growth")
        if not isinstance(growth, dict):
            continue
        cagr = growth.get("epsCagr")
        if (
            isinstance(cagr, bool)
            or not isinstance(cagr, (int, float))
            or not math.isfinite(float(cagr))
            or float(cagr) <= -1.0
        ):
            continue
        scenarios.append(scenario)

    scenarios.sort(key=lambda s: _scenario_terminal_eps(s, max(eps, 1e-6), horizon))
    return scenarios


def _validate_scenarios(scenarios: list[dict[str, Any]]) -> None:
    seen_ids: set[str] = set()
    for idx, scenario in enumerate(scenarios):
        raw_probability = scenario.get("prob")
        probability = 0.0 if raw_probability is None else raw_probability
        if (
            isinstance(probability, bool)
            or not isinstance(probability, (int, float))
            or not math.isfinite(float(probability))
            or not 0.0 <= float(probability) <= 1.0
        ):
            raise ValueError("Scenario probability must be a finite number in [0, 1]")

        scenario_id = str(scenario.get("id") or scenario.get("name") or f"s{idx}")
        if scenario_id in seen_ids:
            raise ValueError(f"Scenario identifiers must be unique: {scenario_id}")
        seen_ids.add(scenario_id)


def _get_existing_prediction_ids(config: dict[str, Any]) -> set[str]:
    return {
        str(p.get("id"))
        for p in (config.get("predictions") or [])
        if isinstance(p, dict) and p.get("id") is not None
    }


def _get_blocking_prediction_ids(config: dict[str, Any], *, refresh: bool = False) -> set[str]:
    if not refresh:
        return _get_existing_prediction_ids(config)
    return {
        str(p.get("id"))
        for p in (config.get("predictions") or [])
        if isinstance(p, dict)
        and p.get("id") is not None
        and (not str(p.get("id")).startswith("checkpoint:") or bool(p.get("resolved")))
    }


def _make_checkpoint_entry(
    *,
    pred_id: str,
    claim: str,
    target_date: str,
    prob: float,
    checkpoint: float,
    notes: str,
) -> dict[str, Any]:
    return {
        "id": pred_id,
        "claim": claim,
        "target_date": target_date,
        "probability": round(prob, 4),
        "resolved": False,
        "outcome": None,
        "modeled_value": checkpoint,
        "unit": "USD/share",
        "notes": notes,
    }


def _build_scenario_proposals(
    scenario: dict[str, Any],
    idx: int,
    scenarios: list[dict[str, Any]],
    total_prob: float,
    eps: float,
    symbol: str,
    horizon: int,
    as_of: date,
    existing_ids: set[str],
) -> list[dict[str, Any]]:
    proposals = []
    growth = scenario["growth"]
    g = float(growth["epsCagr"])
    prob = sum(float(s.get("prob") or 0) for s in scenarios[idx:]) / total_prob
    sid = str(scenario.get("id") or scenario.get("name") or f"s{idx}")
    for t in range(1, horizon + 1):
        year = as_of.year + t
        projected = resolve_scenario_eps_at_time(eps, growth, float(t), float(horizon))
        checkpoint = round(projected if projected is not None else eps * (1 + g) ** t, 2)
        pred_id = f"checkpoint:{symbol}:fy{year}:{sid}"
        if pred_id in existing_ids:
            continue
        proposals.append(
            _make_checkpoint_entry(
                pred_id=pred_id,
                claim=f"FY{year} EPS >= {checkpoint} ({sid}-path checkpoint)",
                target_date=f"{year}-12-31",
                prob=prob,
                checkpoint=checkpoint,
                notes=f"auto-proposed {as_of.isoformat()} from scenario '{sid}'",
            )
        )
    return proposals


def _upcoming_quarter_ends(as_of: date, quarters: int) -> list[tuple[int, int, date]]:
    year = as_of.year
    q_idx = (as_of.month - 1) // 3  # 0..3
    out: list[tuple[int, int, date]] = []
    while len(out) < quarters:
        month, day = _QUARTER_END_MONTH_DAYS[q_idx]
        q_end = date(year, month, day)
        if q_end > as_of:
            out.append((year, q_idx + 1, q_end))
        q_idx += 1
        if q_idx == 4:
            q_idx = 0
            year += 1
    return out


def _build_quarterly_proposals(
    scenario: dict[str, Any],
    idx: int,
    scenarios: list[dict[str, Any]],
    total_prob: float,
    eps: float,
    symbol: str,
    quarters: int,
    as_of: date,
    existing_ids: set[str],
    horizon: int = 5,
) -> list[dict[str, Any]]:
    proposals = []
    growth = scenario["growth"]
    g = float(growth["epsCagr"])
    prob = sum(float(s.get("prob") or 0) for s in scenarios[idx:]) / total_prob
    sid = str(scenario.get("id") or scenario.get("name") or f"s{idx}")
    for step, (year, q_num, q_end) in enumerate(_upcoming_quarter_ends(as_of, quarters), start=1):
        projected = resolve_scenario_eps_at_time(eps, growth, step / 4.0, float(horizon))
        checkpoint = round(projected if projected is not None else eps * (1 + g) ** (step / 4.0), 2)
        pred_id = f"checkpoint:{symbol}:q{q_num}fy{year}:{sid}"
        if pred_id in existing_ids:
            continue
        proposals.append(
            _make_checkpoint_entry(
                pred_id=pred_id,
                claim=f"Q{q_num} FY{year} TTM EPS >= {checkpoint} ({sid}-path quarterly checkpoint)",
                target_date=q_end.isoformat(),
                prob=prob,
                checkpoint=checkpoint,
                notes=f"auto-proposed {as_of.isoformat()} quarterly from scenario '{sid}'",
            )
        )
    return proposals


def _extract_config_params(config: dict[str, Any]) -> tuple[str, float, int]:
    symbol = str(config.get("symbol", "?")).upper()
    preferences = (config.get("model") or {}).get("preferences") or {}
    overrides = preferences.get("overrides") or {}
    market = config.get("market") or {}
    eps = _positive_float(overrides.get("eps")) or _positive_float(market.get("eps")) or 0.0
    raw_horizon = preferences.get("horizon", 5)
    if raw_horizon is None:
        raw_horizon = 5
    if isinstance(raw_horizon, bool) or not isinstance(raw_horizon, int) or raw_horizon <= 0:
        raise ValueError("Scenario horizon must be a positive integer")
    horizon = raw_horizon
    return symbol, eps, horizon


def build_checkpoints(
    config: dict[str, Any], as_of: date, *, refresh: bool = False
) -> list[dict[str, Any]]:
    """Build annual EPS checkpoints above the worst-case scenario."""
    symbol, eps, horizon = _extract_config_params(config)

    scenarios = _extract_valid_scenarios(config, eps=eps, horizon=horizon)
    if eps <= 0 or not scenarios:
        return []

    _validate_scenarios(scenarios)
    total_prob = sum(float(s.get("prob") or 0) for s in scenarios)
    if total_prob <= 0:
        return []

    existing_ids = _get_blocking_prediction_ids(config, refresh=refresh)
    proposals = []
    # The worst scenario's checkpoint is almost surely cleared; skip it.
    for idx, scenario in enumerate(scenarios[1:], start=1):
        proposals.extend(
            _build_scenario_proposals(
                scenario, idx, scenarios, total_prob, eps, symbol, horizon, as_of, existing_ids
            )
        )
    return proposals


def build_quarterly_checkpoints(
    config: dict[str, Any],
    as_of: date,
    *,
    quarters: int = 4,
    refresh: bool = False,
) -> list[dict[str, Any]]:
    """Build upcoming quarterly TTM EPS path checkpoints above the worst-case scenario."""
    symbol, eps, horizon = _extract_config_params(config)
    scenarios = _extract_valid_scenarios(config, eps=eps, horizon=horizon)
    if eps <= 0 or not scenarios or quarters <= 0:
        return []

    _validate_scenarios(scenarios)
    total_prob = sum(float(s.get("prob") or 0) for s in scenarios)
    if total_prob <= 0:
        return []

    existing_ids = _get_blocking_prediction_ids(config, refresh=refresh)
    proposals = []
    for idx, scenario in enumerate(scenarios[1:], start=1):
        proposals.extend(
            _build_quarterly_proposals(
                scenario,
                idx,
                scenarios,
                total_prob,
                eps,
                symbol,
                quarters,
                as_of,
                existing_ids,
                horizon=horizon,
            )
        )
    return proposals


def _prune_unresolved_checkpoints(
    preds: list[Any], proposal_ids: set[str]
) -> tuple[list[Any], bool]:
    kept: list[Any] = []
    removed = False
    for p in preds:
        is_drop = (
            isinstance(p, dict)
            and str(p.get("id") or "") in proposal_ids
            and str(p.get("id") or "").startswith("checkpoint:")
            and not bool(p.get("resolved"))
        )
        if is_drop:
            removed = True
        else:
            kept.append(p)
    return kept, removed


def apply_checkpoints(
    ticker: str,
    proposals: list[dict[str, Any]],
    analysis_dir: Path | None = None,
    *,
    refresh: bool = False,
) -> int:
    """Append non-duplicate proposed checkpoints into <TICKER>.json predictions[]."""
    directory = analysis_dir or ANALYSIS_DIR
    config_path = directory / f"{ticker.upper()}.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"Expected JSON object in {config_path}")

    preds = config.get("predictions")
    if not isinstance(preds, list):
        preds = []
    removed = False
    if refresh and proposals:
        proposal_ids = {str(item.get("id") or "") for item in proposals if item.get("id")}
        preds, removed = _prune_unresolved_checkpoints(preds, proposal_ids)
    config["predictions"] = preds

    existing_ids = _get_existing_prediction_ids(config)
    added = 0
    for item in proposals:
        pid = str(item.get("id") or "")
        if not pid or pid in existing_ids:
            continue
        preds.append({**item, "registered_date": datetime.now(timezone.utc).date().isoformat()})
        existing_ids.add(pid)
        added += 1

    if added > 0 or removed:
        config_path.write_text(
            json.dumps(config, indent=4, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return added


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True)
    parser.add_argument("--as-of", default=date.today().isoformat())
    parser.add_argument(
        "--quarterly",
        action="store_true",
        help="Propose upcoming quarterly TTM EPS checkpoints instead of annual ones.",
    )
    parser.add_argument("--quarters", type=int, default=4)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Append non-duplicate proposals into data/analysis/<TICKER>.json.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Overwrite unresolved checkpoint:* entries with updated scenario paths.",
    )
    args = parser.parse_args(argv)
    as_of = date.fromisoformat(args.as_of)
    config = load_config(args.ticker)
    proposals = (
        build_quarterly_checkpoints(config, as_of, quarters=args.quarters, refresh=args.refresh)
        if args.quarterly
        else build_checkpoints(config, as_of, refresh=args.refresh)
    )
    if args.apply:
        added = apply_checkpoints(args.ticker, proposals, refresh=args.refresh)
        sys.stderr.write(
            f"Applied {added} checkpoint(s) to {(ANALYSIS_DIR / f'{args.ticker.upper()}.json').name}\n"
        )
    json.dump(proposals, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
