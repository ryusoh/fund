"""Reviewed valuation inputs and their projection into dashboard configurations."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from scripts.utils import strict_json

Row = dict[str, Any]
ROOT = Path(__file__).resolve().parents[2]
FIELDS = {
    "symbol",
    "name",
    "model",
    "scenarios",
    "industry_thesis",
    "belief_state",
    "reviewed_filings",
    "predictions",
    "decision_journal",
    "guidance_history",
    "valuation_restatements",
    "exitPeHistory",
    "disclosures",
}


def valuation_dir(analysis: Path) -> Path:
    """Resolve inputs within the selected checkout or a standalone analysis directory."""
    if analysis.parts[-2:] == ("data", "analysis"):
        return analysis.parent.parent / "valuation"
    return analysis


def evidence_dir(analysis: Path) -> Path:
    return valuation_dir(analysis) / "evidence"


def source_path(output: Path) -> Path:
    """Standalone archives predating the split still use their single file."""
    if output.parent.parts[-2:] != ("data", "analysis"):
        return output
    folder = valuation_dir(output.parent) / "assumptions"
    if folder.is_dir() or output.parent.resolve() == ROOT / "data" / "analysis":
        return folder / output.name
    return output


def event_plans(analysis: Path, symbols: set[str]) -> dict[str, Row]:
    """Select only tracked, reviewed event exports for the dashboard."""
    plans = {}
    for path in (valuation_dir(analysis) / "events").glob("*.json"):
        if path.stem in symbols:
            plan = strict_json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(plan, dict) or plan.get("symbol") != path.stem:
                raise ValueError(f"Invalid event plan in {path}")
            plans[path.name] = plan
    return plans


def publish_events(analysis: Path, plans: dict[str, Row], scoped: str | None) -> None:
    """Mirror reviewed events without changing other tickers during a scoped sync."""
    folder = analysis / "events"
    if plans:
        folder.mkdir(exist_ok=True)
        for name, plan in plans.items():
            write_json(folder / name, plan)
    for path in folder.glob("*.json"):
        if path.name not in plans and (not scoped or path.stem == scoped):
            path.unlink()


def write_json(path: Path, data: Row) -> None:
    text = json.dumps(data, indent=4, ensure_ascii=False, allow_nan=False) + "\n"
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as handle:
        handle.write(text)
    Path(handle.name).replace(path)


def _strip_projection(scenario: Row) -> None:
    """Operating cases supply equipment and fleet inputs to burn_in.project."""
    for section, fields in (
        ("growth", ("interimEps", "epsCagr")),
        ("valuation", ("exitPe", "exitCashPerShare")),
        ("drivers", ("derivedRevenueB", "derivedEps", "netMargin", "horizonYears", "ownerDcf")),
    ):
        for field in fields:
            scenario[section].pop(field, None)
    drivers = scenario["drivers"]
    plan = drivers["burnIn"]
    for leg in drivers["revenueBuild"]:
        leg.pop("valueB", None)
        if leg["id"] in ("cpo-waferpak", "ai-wlbi-waferpak"):
            for key in ("newCells", "paidDesignSets"):
                leg["inputs"].pop(key, None)
        if "fleet" in plan and leg["id"] in ("sonoma", "contactors"):
            leg["inputs"].pop("equivalents", None)
    if "fleet" in plan:
        for year in plan["years"][:-1]:
            year.pop("salesM", None)


def authored(cfg: Row) -> Row:
    from scripts.analysis import annual_plan

    result = {k: deepcopy(v) for k, v in cfg.items() if k in FIELDS}
    result["position"] = {k: v for k, v in cfg["position"].items() if k != "shares"}
    result["fairValueRange"] = cfg["derived"].get("fairValueRange")
    if "burnIn" in result["model"]:
        for scenario in result["scenarios"]:
            _strip_projection(scenario)
    annual_plan.strip(result)
    return result


def compose(path: Path, previous: Row) -> Row:
    """Replace whole authored sections so removing an override actually clears it."""
    # The Pages snapshot check imports path helpers without the forecasting dependencies.
    from scripts.analysis import annual_plan, burn_in, exit_pe_policy

    source = source_path(path)
    if path == source:
        return previous
    src = strict_json.loads(source.read_text(encoding="utf-8"))
    if (
        src["symbol"] != path.stem
        or previous.get("symbol", path.stem) != path.stem
        or set(src) - FIELDS - {"position", "fairValueRange"}
        or "shares" in src["position"]
        or not src["model"]["preferences"]
        or not src["scenarios"]
    ):
        raise ValueError(f"Invalid assumptions or generated fields in {source}")
    result = {k: v for k, v in previous.items() if k not in FIELDS or k in src}
    shares = previous.get("position", {}).get("shares", 0)
    result["derived"] = dict(
        previous.get("derived", {}), fairValueRange=src.pop("fairValueRange", None)
    )
    result.update(src)
    result["position"] = {"shares": shares, **src["position"]}
    origins = result.get("forecastOrigins", {})
    if origins.keys() - {item["id"] for item in result.get("predictions", [])}:
        raise ValueError(f"Registered forecasts missing from {source}")
    for item in result.get("predictions", []):
        if item["id"] in origins:
            item.setdefault("registered_date", origins[item["id"]]["registered"])
    if "burnIn" in result["model"]:
        if authored(result)["scenarios"] != result["scenarios"]:
            raise ValueError("Operating model outputs cannot be supplied as assumptions")
        burn_in.rebuild(result)
    annual_plan.project(result)
    exit_pe_policy.project(result, path, datetime.now(timezone.utc).date(), previous)
    if previous.get('model', {}).get('preferences', {}).get('annualPlan') or (
        'annualPlan' in result['model']['preferences'] and previous.get('scenarios')
    ):
        annual_plan.verify(result, previous)
    return result
