"""Content-addressed valuation publications and per-ticker computation keys."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.analysis.valuation_freshness import eligibility
from scripts.analysis.valuation_inputs import (
    ROOT,
    event_plans,
    evidence_dir,
    source_path,
    valuation_dir,
    write_json,
)
from scripts.utils import strict_json

Row = dict[str, Any]
MANIFEST = Path("snapshot/manifest.json")


def digest(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def fingerprint(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def engine_files() -> Row:
    """Include the shared session calendar in cache invalidation and frozen research."""
    folder = Path(__file__).parent
    return {
        **{p.name: fingerprint(p) for p in folder.glob("*.py")},
        "utils/market_sessions.py": fingerprint(folder.parent / "utils/market_sessions.py"),
    }


def inputs(folder: Path) -> Row:
    """Capture file membership as well as contents, including optional inputs."""
    data = folder.parent
    if any((data.parent / ".agents/state/parameter_history").glob("*/pending.json")):
        raise ValueError("Recover the unfinished parameter update before publishing")
    paths = [
        data / name
        for name in (
            "fund_data.json",
            "holdings_details.json",
            "historical_prices.json",
            "fx_data.json",
            "checkpoints/fetched_eps_cache.json",
            "fund_sector_allocations.json",
            "ticker_metadata.json",
            "output/performance_series.json",
        )
    ]
    paths.extend(
        folder / name
        for name in (
            "watchlist.json",
            "risk_policy.json",
            "event_flags.json",
            "screener_public.json",
        )
    )
    paths.extend(valuation_dir(folder).glob("events/*.json"))
    paths.extend(valuation_dir(folder).glob("exit-pe/*.json"))
    paths.extend(evidence_dir(folder).glob("*.jsonl"))
    sources = source_path(folder / "index.json").parent
    if sources != folder:
        paths.extend(sources.glob("*.json"))
    result = {p.relative_to(data.parent).as_posix(): fingerprint(p) for p in sorted(paths)}
    result["engine"] = digest(engine_files())
    return result


def read_manifest(folder: Path) -> Row:
    path = folder / MANIFEST
    if not path.exists():
        return {}
    record: Row = strict_json.loads(path.read_text(encoding="utf-8"))
    revision = record.pop("revision", None)
    if digest(record) != revision:
        raise ValueError("Invalid valuation manifest revision")
    return record


def scenario_inputs(config: Row) -> list[Row]:
    return [{k: v for k, v in scenario.items() if k != "notes"} for scenario in config["scenarios"]]


class Stages:
    """Only reuse results from a verified prior ticker and identical stage dependencies."""

    def __init__(self, prior: Row) -> None:
        self.eligibility = ""
        self.prior = prior
        self.keys: dict[str, str] = {}

    def unchanged(self, stage: str, values: Any) -> bool:
        self.keys[stage] = digest(values)
        return self.prior.get(stage) == self.keys[stage]


def previous_keys(previous: Row, engine: str, cfg: Row, history: Row | None) -> Row:
    ticker = previous.get("tickers", {}).get(cfg.get("symbol"), {})
    if (
        previous.get("inputs", {}).get("engine") == engine
        and ticker.get("config") == digest(cfg)
        and ticker.get("history") == digest(history)
    ):
        return dict(ticker["stages"])
    return {}


def entry(cfg: Row, history: Row, stages: Stages) -> Row:
    refresh = cfg["refresh"]
    return {
        "observedAt": refresh["observedAt"],
        "eligibility": stages.eligibility,
        "observations": digest([cfg["market"], cfg["risk"], refresh]),
        "stages": stages.keys,
        "config": digest(cfg),
        "history": digest(history),
    }


def _dashboard_inputs(values: Row) -> Row:
    """Unrelated publications such as standalone FX updates can deploy independently."""
    return {
        k: v
        for k, v in values.items()
        if k.startswith(
            (
                "valuation/assumptions/",
                "valuation/events/",
                "valuation/evidence/",
                "valuation/exit-pe/",
            )
        )
        or k
        in (
            "engine",
            "data/fund_data.json",
            "data/historical_prices.json",
            "data/output/performance_series.json",
            "data/checkpoints/fetched_eps_cache.json",
            "data/holdings_details.json",
            "data/analysis/event_flags.json",
            "data/analysis/risk_policy.json",
            "data/analysis/watchlist.json",
        )
    }


def verify(folder: Path, record: Row, *, pages: bool = False) -> None:
    current, expected_inputs = inputs(folder), record.get("inputs", {})
    if pages:
        current, expected_inputs = _dashboard_inputs(current), _dashboard_inputs(expected_inputs)
    if not record or current != expected_inputs:
        raise ValueError("Valuation inputs changed. Run a full guarded sync.")
    index = strict_json.loads((folder / "index.json").read_text(encoding="utf-8"))
    if digest(index) != record["index"] or [r["symbol"] for r in index["tickers"]] != sorted(
        record["tickers"]
    ):
        raise ValueError("Valuation index changed")
    published = {
        path.name: strict_json.loads(path.read_text(encoding="utf-8"))
        for path in folder.glob("events/*.json")
    }
    if digest(published) != digest(event_plans(folder, set(record["tickers"]))):
        raise ValueError("Published event plans changed. Run a full guarded sync.")
    now = datetime.now(timezone.utc)
    for symbol, expected in record["tickers"].items():
        cfg = strict_json.loads((folder / f"{symbol}.json").read_text(encoding="utf-8"))
        history = strict_json.loads((folder / f"{symbol}.history.json").read_text(encoding="utf-8"))
        if (
            cfg["symbol"] != symbol
            or history["symbol"] != symbol
            or digest(cfg) != expected["config"]
            or digest(history) != expected["history"]
            or (not pages and eligibility(cfg, now).value != expected["eligibility"])
        ):
            raise ValueError(f"{symbol} output or eligibility changed. Run a full guarded sync.")


def publish(folder: Path, captured: Row, index: Row, tickers: Row) -> None:
    record = {"version": 1, "inputs": captured, "index": digest(index), "tickers": tickers}
    verify(folder, record)
    path = folder / MANIFEST
    path.parent.mkdir(exist_ok=True)
    write_json(path, dict(record, revision=digest(record)))


def pages_ready(directory: Path) -> bool:
    """Leave the last coherent release online while analysis-sync builds a replacement."""
    record = read_manifest(directory)
    try:
        verify(directory, record, pages=True)
    except (FileNotFoundError, ValueError):
        return False
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", action="store_true")
    directory = ROOT / "data" / "analysis"
    if parser.parse_args().pages:
        print("ready=" + str(pages_ready(directory)).lower())
    else:
        verify(directory, read_manifest(directory))
