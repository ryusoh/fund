"""Tests for cross-ticker investment lessons ledger (scripts.analysis.investment_lessons)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import investment_lessons


def _sample_lesson(
    *,
    date_str: str = "2026-12-09",
    ticker: str = "ANET",
    regime_tag: str = "driver-horizon",
    valid_to: str | None = None,
) -> dict[str, Any]:
    return {
        "date": date_str,
        "ticker": ticker,
        "regime_tag": regime_tag,
        "failure_mode": "Fixed fiscal year vs rolling 5Y mismatch",
        "rule": "Set drivers.horizonYears explicitly",
        "source_ref": "data/analysis/ANET.json",
        "valid_to": valid_to,
    }


def test_validate_lesson_record_and_privacy_guard() -> None:
    assert investment_lessons.validate_lesson_record(_sample_lesson()) == []
    assert investment_lessons.validate_lesson_record("not-a-dict")

    bad = _sample_lesson(date_str="12-09-2026", regime_tag="Bad Tag!")
    bad["rule"] = "   "
    bad["session_id"] = "secret-uuid"
    errs = investment_lessons.validate_lesson_record(bad, line_no=3)
    assert any("invalid ISO date" in e for e in errs)
    assert any("invalid regime_tag" in e for e in errs)
    assert any("missing or empty 'rule'" in e for e in errs)
    assert any("session_id" in e for e in errs)

    bad_valid_to = _sample_lesson(valid_to="not-a-date")
    assert any(
        "invalid valid_to" in e for e in investment_lessons.validate_lesson_record(bad_valid_to)
    )


def test_validate_lessons_file_contracts(tmp_path: Path) -> None:
    missing = tmp_path / "missing.jsonl"
    assert investment_lessons.validate_lessons_file(missing)

    no_nl = tmp_path / "no_nl.jsonl"
    no_nl.write_text(json.dumps(_sample_lesson()), encoding="utf-8")
    assert any("trailing newline" in e for e in investment_lessons.validate_lessons_file(no_nl))

    empty_file = tmp_path / "empty.jsonl"
    empty_file.write_text("\n", encoding="utf-8")
    assert any("blank line" in e for e in investment_lessons.validate_lessons_file(empty_file))

    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("{broken\n", encoding="utf-8")
    assert any("invalid JSON" in e for e in investment_lessons.validate_lessons_file(bad_json))

    clean = tmp_path / "clean.jsonl"
    clean.write_text(json.dumps(_sample_lesson()) + "\n", encoding="utf-8")
    assert investment_lessons.validate_lessons_file(clean) == []


def test_load_and_record_lessons_filtering(tmp_path: Path) -> None:
    path = tmp_path / "lessons.jsonl"
    investment_lessons.record_lesson(
        path,
        date_str="2026-12-01",
        ticker="PORTFOLIO",
        regime_tag="earnings-basis",
        failure_mode="FY+2 forwardEps rollover",
        rule="Build 4Q SEC bridge",
        source_ref="docs/fermat-pascal-kelly-system.md",
    )
    investment_lessons.record_lesson(
        path,
        date_str="2026-12-05",
        ticker="ANET",
        regime_tag="driver-horizon",
        failure_mode="Horizon offset",
        rule="Set horizonYears",
        source_ref="data/analysis/ANET.json",
    )
    investment_lessons.record_lesson(
        path,
        date_str="2026-12-02",
        ticker="GOOG",
        regime_tag="earnings-basis",
        failure_mode="Non-op mark",
        rule="Pin overrides.eps",
        source_ref="data/analysis/GOOG.json",
        valid_to="2026-12-08",
    )

    anet_rows = investment_lessons.load_lessons(path, ticker="ANET")
    assert [r["ticker"] for r in anet_rows] == ["ANET", "PORTFOLIO"]

    basis_rows = investment_lessons.load_lessons(
        path, regime_tag="earnings-basis", active_only=False
    )
    assert [r["ticker"] for r in basis_rows] == ["GOOG", "PORTFOLIO"]

    with pytest.raises(ValueError):
        investment_lessons.record_lesson(
            path,
            date_str="bad",
            ticker="ANET",
            regime_tag="ok",
            failure_mode="m",
            rule="r",
            source_ref="s",
        )


def test_cli_show_record_verify_and_live_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "lessons.jsonl"
    assert investment_lessons.main(["--path", str(path)]) == 0
    assert "0 matching rules" in capsys.readouterr().out

    rc_bad_rec = investment_lessons.main(
        [
            "record",
            "--date",
            "bad-date",
            "--ticker",
            "ANET",
            "--regime",
            "earnings-basis",
            "--failure-mode",
            "x",
            "--rule",
            "y",
            "--source-ref",
            "z",
            "--path",
            str(path),
        ]
    )
    assert rc_bad_rec == 2
    _ = capsys.readouterr()

    rc_rec = investment_lessons.main(
        [
            "record",
            "--date",
            "2026-12-09",
            "--ticker",
            "ANET",
            "--regime",
            "earnings-basis",
            "--failure-mode",
            "stale eps",
            "--rule",
            "use 10-Q bridge",
            "--source-ref",
            "data/analysis/ANET.json",
            "--path",
            str(path),
        ]
    )
    assert rc_rec == 0
    _ = capsys.readouterr()

    assert investment_lessons.main(["verify", "--path", str(path)]) == 0
    _ = capsys.readouterr()
    assert investment_lessons.main(["--ticker", "ANET", "--path", str(path), "--json"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert len(parsed) == 1
    assert "RULE:" in investment_lessons.format_lessons(parsed, ticker="ANET")

    # Live committed data/analysis/lessons.jsonl validation.
    assert investment_lessons.main(["verify"]) == 0
    assert len(investment_lessons.load_lessons(ticker="ANET")) >= 3
