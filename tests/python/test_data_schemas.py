"""Tests for schemas/*.schema.json validation and TypeScript .d.ts codegen."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.agents.generate_schema_types import main as gen_main
from scripts.agents.generate_schema_types import render_declarations
from scripts.agents.validate_data_schemas import (
    DEFAULT_DATA_DIR,
    DEFAULT_SCHEMAS_DIR,
    validate_all,
    validate_file,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_live_analysis_data_matches_schemas() -> None:
    checked, errors = validate_all(DEFAULT_SCHEMAS_DIR, DEFAULT_DATA_DIR)
    # 42 tracked JSON files on a fresh checkout; 45 when gitignored deploy figures exist.
    assert checked >= 42
    assert errors == []


def test_validate_file_reports_missing_required_field(tmp_path: Path) -> None:
    schema_path = DEFAULT_SCHEMAS_DIR / "analysis_index.schema.json"
    bad_json = tmp_path / "index.json"
    bad_json.write_text(json.dumps({"tickers": [{"symbol": "NVDA"}]}), encoding="utf-8")

    errors = validate_file(schema_path, bad_json)
    assert errors
    assert "name" in errors[0] or "path" in errors[0]


def test_generated_data_contracts_are_up_to_date(tmp_path: Path) -> None:
    contracts_path = REPO_ROOT / "js" / "types" / "data-contracts.d.ts"
    assert contracts_path.is_file()
    expected = render_declarations(DEFAULT_SCHEMAS_DIR)
    assert contracts_path.read_text(encoding="utf-8") == expected
    assert gen_main(["--check", "--out", str(contracts_path)]) == 0

    stale = tmp_path / "stale.d.ts"
    stale.write_text("// stale\n", encoding="utf-8")
    assert gen_main(["--check", "--out", str(stale)]) == 1
