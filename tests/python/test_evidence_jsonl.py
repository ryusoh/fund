"""Integrity tests for data/analysis/*.evidence.jsonl append-only logs."""

from __future__ import annotations

import json
import re
from pathlib import Path

from scripts.analysis.provenance import (
    find_social_source_url,
    scan_forbidden_keys,
    validate_artifact_path,
)

ANALYSIS_DIR = Path(__file__).resolve().parents[2] / "data" / "analysis"
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VALID_DIRECTIONS = {"bullish", "bearish", "neutral"}


def test_evidence_jsonl_files_are_strict_jsonl() -> None:
    files = sorted(ANALYSIS_DIR.glob("*.evidence.jsonl"))
    assert files, f"No *.evidence.jsonl files found under {ANALYSIS_DIR}"

    for path in files:
        raw = path.read_text(encoding="utf-8")
        assert raw.endswith(
            "\n"
        ), f"{path.name} must end with a trailing newline (required by end-of-file-fixer)"
        lines = raw.splitlines()
        assert lines, f"{path.name} must not be empty"
        for idx, line in enumerate(lines, start=1):
            assert line.strip() != "", f"{path.name}:{idx} contains a blank line"
            obj = json.loads(line)
            assert isinstance(obj, dict), f"{path.name}:{idx} must be a JSON object"
            assert ISO_DATE_RE.match(
                str(obj.get("date", ""))
            ), f"{path.name}:{idx} invalid date: {obj.get('date')!r}"
            assert (
                isinstance(obj.get("claim"), str) and obj["claim"].strip()
            ), f"{path.name}:{idx} missing non-empty claim"
            assert (
                obj.get("direction") in VALID_DIRECTIONS
            ), f"{path.name}:{idx} invalid direction: {obj.get('direction')!r}"
            strength = obj.get("strength")
            assert isinstance(strength, (int, float)) and not isinstance(
                strength, bool
            ), f"{path.name}:{idx} non-numeric strength: {strength!r}"
            assert (
                0.0 <= float(strength) <= 1.0
            ), f"{path.name}:{idx} strength out of [0, 1]: {strength}"
            assert (
                isinstance(obj.get("source_url"), str) and obj["source_url"].strip()
            ), f"{path.name}:{idx} missing non-empty source_url"
            social_host = find_social_source_url(obj.get("source_url"))
            assert (
                social_host is None
            ), f"{path.name}:{idx} forbidden social/UGC source_url host: {social_host}"
            if "incorporated_at" in obj and obj["incorporated_at"] is not None:
                assert ISO_DATE_RE.match(
                    str(obj["incorporated_at"])
                ), f"{path.name}:{idx} invalid incorporated_at: {obj['incorporated_at']!r}"
            forbidden = scan_forbidden_keys(obj)
            assert not forbidden, f"{path.name}:{idx} {forbidden}"
            if "artifact_path" in obj and obj["artifact_path"] is not None:
                err = validate_artifact_path(obj["artifact_path"])
                assert err is None, f"{path.name}:{idx} {err}"
