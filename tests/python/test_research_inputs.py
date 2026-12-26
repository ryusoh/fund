"""Validation boundaries for research evidence and issuer calendars."""

import datetime
import json
from pathlib import Path

import pytest

from scripts.agents.validate_data_schemas import DEFAULT_SCHEMAS_DIR, validate_file
from scripts.analysis import monitor_report, verify_thesis
from scripts.utils import strict_json


@pytest.mark.parametrize(
    "content",
    ['{"n":1,"n":2}', '{"x":{"a":1,"\\u0061":2}}', "[NaN]", "Infinity", "-Infinity", "1e999"],
)
def test_research_inputs_reject_ambiguous_json(tmp_path: Path, content: str) -> None:
    p = tmp_path / "TEST.json"
    p.write_text(content)
    with pytest.raises(json.JSONDecodeError):
        validate_file(DEFAULT_SCHEMAS_DIR / "analysis_ticker.schema.json", p)
    with pytest.raises(ValueError, match="Invalid TEST.json"):
        verify_thesis.verify_universe(
            analysis_dir=tmp_path, root_data_dir=tmp_path, use_git_diff=False
        )
    evidence, errors = verify_thesis.parse_evidence_jsonl(content)
    assert not evidence and "invalid JSON" in errors[0]
    assert strict_json.loads('{"n":1.1,"items":[{"n":2}]}') == {"n": 1.1, "items": [{"n": 2}]}


def test_confirmations_never_inherit_vendor_estimates() -> None:
    cfg = {
        "market": {"nextEarningsDate": "2026-12-14"},
        "disclosures": [
            {
                "type": "call",
                "date": "2026-12-16",
                "timezone": "Asia/Taipei",
                "source_url": "https://example.org/ir",
            },
            {"type": "earnings_release", "date": None, "timezone": None, "source_url": None},
        ],
    }
    assert verify_thesis.check_disclosures(cfg)["status"] == "PASS"
    entries = monitor_report.build_catalyst_calendar(
        {}, [], {"TEST": cfg}, datetime.date(2026, 12, 12)
    )
    assert [(e["date"], e["kind"]) for e in entries] == [
        ("2026-12-14", "Earnings"),
        ("2026-12-16", "call"),
    ]
    assert "Vendor estimate" in entries[0]["detail"]
    assert "Confirmed · Asia/Taipei" in entries[1]["detail"]
    assert verify_thesis.check_disclosures({"disclosures": None})["status"] == "FAIL"


def test_official_dates_require_provenance_and_valid_calendar_fields() -> None:
    valid = {
        "type": "AGM",
        "date": "2026-12-16",
        "timezone": None,
        "source_url": "https://example.org/agm",
    }
    assert verify_thesis.valid_disclosure(valid)
    for invalid in (
        None,
        {},
        dict(valid, type="guess"),
        dict(valid, date="2026-02-30"),
        dict(valid, timezone=8),
        dict(valid, timezone="unknown"),
        dict(valid, source_url=None),
        dict(valid, source_url="https://user@example.org/agm"),
        dict(valid, source_url="https://[example.org/agm"),
        dict(valid, source_url="https://example.org/"),
    ):
        assert not verify_thesis.valid_disclosure(invalid)
