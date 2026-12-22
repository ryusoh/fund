"""Tests for scripts.agents.runmark."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.agents import runmark


def test_fingerprint_text_and_paths_deterministic(tmp_path: Path) -> None:
    assert runmark.fingerprint_text("abc") == runmark.fingerprint_text("abc")
    assert runmark.fingerprint_text("abc") != runmark.fingerprint_text("abd")

    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("one", encoding="utf-8")
    b.write_text("two", encoding="utf-8")
    missing = tmp_path / "missing.txt"

    h1 = runmark.fingerprint_paths([b, a, missing], base=tmp_path)
    h2 = runmark.fingerprint_paths([missing, a, b], base=tmp_path)
    assert h1 == h2

    a.write_text("changed", encoding="utf-8")
    assert runmark.fingerprint_paths([a, b, missing], base=tmp_path) != h1


def test_write_read_is_complete_and_why_not(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    assert runmark.read_mark(cache_dir) is None
    assert runmark.is_complete(cache_dir) is False
    assert "no valid .runmark.json" in runmark.why_not(cache_dir)

    mark_path = runmark.write_mark(
        cache_dir,
        run_id="r1",
        config_hash="cfg1",
        inputs_hash="in1",
        extra={"ticker": "NVDA"},
    )
    assert mark_path.is_file()
    assert not list(cache_dir.glob("*.tmp"))

    data = runmark.read_mark(cache_dir)
    assert data is not None
    assert data["run_id"] == "r1"
    assert data["ticker"] == "NVDA"

    assert runmark.is_complete(cache_dir, config_hash="cfg1", inputs_hash="in1") is True
    assert runmark.why_not(cache_dir, config_hash="cfg1", inputs_hash="in1") == "reusable"

    assert runmark.is_complete(cache_dir, config_hash="cfg1", inputs_hash="in2") is False
    assert "inputs_hash" in runmark.why_not(cache_dir, config_hash="cfg1", inputs_hash="in2")

    assert runmark.is_complete(cache_dir, config_hash="cfg2", inputs_hash="in1") is False
    assert "config_hash" in runmark.why_not(cache_dir, config_hash="cfg2", inputs_hash="in1")


def test_legacy_corrupt_and_wrong_version_markers(tmp_path: Path) -> None:
    cache_dir = tmp_path / "legacy"
    runmark.write_mark(cache_dir, run_id="old", config_hash="cfg1")
    # Missing inputs_hash stays reusable for backward compatibility.
    assert runmark.is_complete(cache_dir, config_hash="cfg1", inputs_hash="in1") is True

    mark_path = cache_dir / runmark.MARK_FILENAME
    mark_path.write_text(json.dumps({"version": 99, "run_id": "bad"}), encoding="utf-8")
    assert runmark.is_complete(cache_dir) is False
    assert "marker version 99" in runmark.why_not(cache_dir)

    mark_path.write_text("{not json", encoding="utf-8")
    assert runmark.read_mark(cache_dir) is None
    assert runmark.is_complete(cache_dir) is False
