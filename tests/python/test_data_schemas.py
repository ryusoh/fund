"""Tests for schemas/*.schema.json validation and TypeScript .d.ts codegen."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema  # type: ignore[import-untyped]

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


def test_reviewed_filings_require_dated_exact_sec_document_urls() -> None:
    schema = json.loads(
        (DEFAULT_SCHEMAS_DIR / "analysis_ticker.schema.json").read_text(encoding="utf-8")
    )
    validator = jsonschema.Draft202012Validator(schema["properties"]["reviewed_filings"])
    sec_document = (
        "https://www.sec.gov/Archives/edgar/data/1046179/" "000104617926000878/a20261217.htm"
    )
    valid = [
        {"url": sec_document, "reviewed_date": "2026-12-21"},
        {"url": "https://pr.tsmc.com/english/news/3361", "reviewed_date": "2026-12-21"},
    ]
    assert list(validator.iter_errors(valid)) == []

    directory_url = sec_document.rsplit("/", 1)[0] + "/"
    directory_errors = list(
        validator.iter_errors([{"url": directory_url, "reviewed_date": "2026-12-21"}])
    )
    assert directory_errors

    undated_errors = list(validator.iter_errors([{"url": sec_document}]))
    assert any("reviewed_date" in error.message for error in undated_errors)


def test_generated_data_contracts_are_up_to_date(tmp_path: Path) -> None:
    contracts_path = REPO_ROOT / "js" / "types" / "data-contracts.d.ts"
    assert contracts_path.is_file()
    expected = render_declarations(DEFAULT_SCHEMAS_DIR)
    assert contracts_path.read_text(encoding="utf-8") == expected
    assert gen_main(["--check", "--out", str(contracts_path)]) == 0

    stale = tmp_path / "stale.d.ts"
    stale.write_text("// stale\n", encoding="utf-8")
    assert gen_main(["--check", "--out", str(stale)]) == 1


def test_required_reports_shards_and_history_cannot_disappear(tmp_path):
    (tmp_path / "fund_data.json").write_text('{"VT":100}')
    directory = tmp_path / "analysis"
    directory.mkdir()
    (directory / "index.json").write_text('{"tickers":[{"symbol":"VT"}]}')
    _, errors = validate_all(DEFAULT_SCHEMAS_DIR, tmp_path)
    for name in (
        "holdings_details.json",
        "contribution_series-CNY.json",
        "VT.history.json",
        "balance_series.json",
    ):
        assert any(name in e for e in errors)
    assert not any("composition.json" in e for e in errors)
    figures = tmp_path / "output" / "figures"
    figures.mkdir(parents=True)
    (figures / "sectors.json").write_text("{}")
    assert any("composition.json" in e for e in validate_all(DEFAULT_SCHEMAS_DIR, tmp_path)[1])
