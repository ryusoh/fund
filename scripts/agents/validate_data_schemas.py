"""Validate generated JSON payloads in data/ against schemas/*.schema.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import jsonschema  # type: ignore[import-untyped]

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMAS_DIR = REPO_ROOT / "schemas"
DEFAULT_DATA_DIR = REPO_ROOT / "data"

NON_TICKER_ANALYSIS_FILES = frozenset(
    {
        "alerts.json",
        "anki_competence.json",
        "event_flags.json",
        "index.json",
        "risk_policy.json",
        "screener_public.json",
        "screener_universe.json",
        "watchlist.json",
    }
)


def resolve_schema_targets(
    schemas_dir: Path = DEFAULT_SCHEMAS_DIR,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> list[tuple[Path, Path]]:
    """Return sorted (schema_path, data_path) pairs for all mapped Tier 1 files."""
    analysis_dir = data_dir / "analysis"
    pairs: list[tuple[Path, Path]] = []

    fixed_mappings = (
        ("analysis_index.schema.json", analysis_dir / "index.json"),
        ("event_flags.schema.json", analysis_dir / "event_flags.json"),
        ("risk_policy.schema.json", analysis_dir / "risk_policy.json"),
        ("screener_public.schema.json", analysis_dir / "screener_public.json"),
        ("anki_competence.schema.json", analysis_dir / "anki_competence.json"),
        ("fund_data.schema.json", data_dir / "fund_data.json"),
        ("holdings_details.schema.json", data_dir / "holdings_details.json"),
        ("fx_data.schema.json", data_dir / "fx_data.json"),
        ("figure_series.schema.json", data_dir / "output" / "figures" / "composition.json"),
        ("figure_series.schema.json", data_dir / "output" / "figures" / "sectors.json"),
        ("figure_series.schema.json", data_dir / "output" / "figures" / "marketcap.json"),
        ("figure_series.schema.json", data_dir / "output" / "figures" / "geography.json"),
        ("balance_series.schema.json", data_dir / "output" / "balance_series.json"),
        ("contribution_series.schema.json", data_dir / "output" / "contribution_series.json"),
        ("performance_series.schema.json", data_dir / "output" / "performance_series.json"),
        ("holdings_output.schema.json", data_dir / "output" / "holdings.json"),
        ("transaction_stats.schema.json", data_dir / "output" / "transaction_stats.json"),
        ("fx_daily_rates.schema.json", data_dir / "output" / "fx_daily_rates.json"),
        ("twrr_figure.schema.json", data_dir / "output" / "figures" / "twrr.json"),
        ("pe_ratio_figure.schema.json", data_dir / "output" / "figures" / "pe_ratio.json"),
        ("forward_pe_figure.schema.json", data_dir / "output" / "figures" / "forward_pe.json"),
        (
            "geography_aggregated.schema.json",
            data_dir / "output" / "figures" / "geography_aggregated.json",
        ),
    )
    for schema_name, data_path in fixed_mappings:
        schema_path = schemas_dir / schema_name
        if schema_path.is_file() and data_path.is_file():
            pairs.append((schema_path, data_path))

    ticker_schema = schemas_dir / "analysis_ticker.schema.json"
    history_schema = schemas_dir / "analysis_history.schema.json"
    if analysis_dir.is_dir():
        for data_path in sorted(analysis_dir.glob("*.json")):
            if data_path.name in NON_TICKER_ANALYSIS_FILES:
                continue
            if data_path.name.endswith(".history.json"):
                if history_schema.is_file():
                    pairs.append((history_schema, data_path))
                continue
            if ticker_schema.is_file():
                pairs.append((ticker_schema, data_path))

    series_dir = data_dir / "output" / "series"
    bal_shard_schema = schemas_dir / "balance_series_shard.schema.json"
    contrib_shard_schema = schemas_dir / "contribution_series_shard.schema.json"
    if series_dir.is_dir():
        if bal_shard_schema.is_file():
            for data_path in sorted(series_dir.glob("balance_series-*.json")):
                pairs.append((bal_shard_schema, data_path))
        if contrib_shard_schema.is_file():
            for data_path in sorted(series_dir.glob("contribution_series-*.json")):
                pairs.append((contrib_shard_schema, data_path))

    return pairs


def validate_file(schema_path: Path, data_path: Path) -> list[str]:
    """Validate one JSON file against a JSON Schema. Return formatted error strings."""
    schema: dict[str, Any] = json.loads(schema_path.read_text(encoding="utf-8"))
    payload: Any = json.loads(data_path.read_text(encoding="utf-8"))

    validator = jsonschema.Draft202012Validator(schema)
    errors: list[str] = []
    for err in sorted(validator.iter_errors(payload), key=lambda e: list(e.path)):
        loc = ".".join(str(part) for part in err.path) or "<root>"
        errors.append(f"{data_path.name} ({schema_path.name}) at {loc}: {err.message}")
    return errors


def validate_all(
    schemas_dir: Path = DEFAULT_SCHEMAS_DIR,
    data_dir: Path = DEFAULT_DATA_DIR,
) -> tuple[int, list[str]]:
    """Validate all mapped files. Returns (checked_count, error_messages)."""
    targets = resolve_schema_targets(schemas_dir=schemas_dir, data_dir=data_dir)
    all_errors: list[str] = []
    for schema_path, data_path in targets:
        try:
            all_errors.extend(validate_file(schema_path, data_path))
        except (OSError, json.JSONDecodeError, jsonschema.SchemaError) as exc:
            all_errors.append(f"{data_path.name} ({schema_path.name}): {exc}")
    return len(targets), all_errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate data/*.json payloads against schemas/*.schema.json."
    )
    parser.add_argument("--schemas-dir", type=Path, default=DEFAULT_SCHEMAS_DIR)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args(argv)

    checked, errors = validate_all(schemas_dir=args.schemas_dir, data_dir=args.data_dir)
    if checked == 0:
        print("ERROR: No schema/data targets resolved.", file=sys.stderr)
        return 1
    if errors:
        for msg in errors:
            print(f"ERROR: {msg}", file=sys.stderr)
        return 1
    print(f"schema-check: validated {checked} JSON file(s) with 0 error(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
