"""Tests for Stage-0 passed-ticker ledger (scripts.analysis.passed_tickers)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import passed_tickers


def _sample_record(
    *,
    date_str: str = "2026-12-14",
    ticker: str = "XYZ",
    category: str = "too_hard",
    valid_to: str | None = None,
) -> dict[str, Any]:
    return {
        "date": date_str,
        "ticker": ticker,
        "category": category,
        "reason": "Opaque bilateral OTC derivatives book outside circle of competence.",
        "source_ref": "SEC 10-K FY2025 Item 1",
        "revisit_trigger": "Simplified disclosures or divestiture of trading arm",
        "valid_to": valid_to,
    }


def test_validate_passed_record_and_privacy_guard() -> None:
    assert passed_tickers.validate_passed_record(_sample_record()) == []
    assert passed_tickers.validate_passed_record("not-a-dict")

    bad = _sample_record(date_str="14-12-2026", ticker="bad_ticker", category="unknown_cat")
    bad["reason"] = "   "
    bad["session_id"] = "private-session"
    errs = passed_tickers.validate_passed_record(bad, line_no=2)
    assert any("invalid ISO date" in e for e in errs)
    assert any("invalid uppercase ticker" in e for e in errs)
    assert any("invalid category" in e for e in errs)
    assert any("missing or empty 'reason'" in e for e in errs)
    assert any("session_id" in e for e in errs)

    bad_valid_to = _sample_record(valid_to="bad-date")
    assert any("invalid valid_to" in e for e in passed_tickers.validate_passed_record(bad_valid_to))


def test_validate_passed_file_contracts(tmp_path: Path) -> None:
    missing = tmp_path / "missing.jsonl"
    assert passed_tickers.validate_passed_file(missing) == []

    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    assert passed_tickers.validate_passed_file(empty) == []

    no_nl = tmp_path / "no_nl.jsonl"
    no_nl.write_text(json.dumps(_sample_record()), encoding="utf-8")
    assert any("trailing newline" in e for e in passed_tickers.validate_passed_file(no_nl))

    blank_line = tmp_path / "blank.jsonl"
    blank_line.write_text("\n", encoding="utf-8")
    assert any("blank line" in e for e in passed_tickers.validate_passed_file(blank_line))

    bad_json = tmp_path / "bad.jsonl"
    bad_json.write_text("{broken\n", encoding="utf-8")
    assert any("invalid JSON" in e for e in passed_tickers.validate_passed_file(bad_json))

    clean = tmp_path / "clean.jsonl"
    clean.write_text(json.dumps(_sample_record()) + "\n", encoding="utf-8")
    assert passed_tickers.validate_passed_file(clean) == []


def test_record_and_load_passed_tickers_filtering(tmp_path: Path) -> None:
    path = tmp_path / "passed_tickers.jsonl"
    passed_tickers.record_passed_ticker(
        path,
        date_str="2026-12-10",
        ticker="gs",
        category="too_hard",
        reason="Complex FICC trading balance sheet.",
        source_ref="SEC 10-K Item 1",
        revisit_trigger="Higher mix of recurring asset management fees",
    )
    passed_tickers.record_passed_ticker(
        path,
        date_str="2026-12-12",
        ticker="ACME",
        category="weak_moat",
        reason="Zero switching costs vs hyperscalers.",
        source_ref="SEC 10-K Item 1",
        valid_to="2026-12-14",
    )

    assert passed_tickers.validate_passed_file(path) == []
    active_all = passed_tickers.load_passed_tickers(path)
    assert [r["ticker"] for r in active_all] == ["GS"]

    gs_only = passed_tickers.load_passed_tickers(path, ticker="gs")
    assert len(gs_only) == 1
    assert gs_only[0]["revisit_trigger"] == "Higher mix of recurring asset management fees"

    with_superseded = passed_tickers.load_passed_tickers(path, active_only=False)
    assert [r["ticker"] for r in with_superseded] == ["ACME", "GS"]

    with pytest.raises(ValueError):
        passed_tickers.record_passed_ticker(
            path,
            date_str="bad",
            ticker="GS",
            category="too_hard",
            reason="reason",
            source_ref="ref",
        )


def test_cli_subcommands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ledger = tmp_path / "passed.jsonl"
    assert passed_tickers.main(["verify", "--path", str(ledger)]) == 0
    assert "0 errors" in capsys.readouterr().out

    rc_rec = passed_tickers.main(
        [
            "record",
            "--path",
            str(ledger),
            "--date",
            "2026-12-14",
            "--ticker",
            "COIN",
            "--category",
            "better_peer",
            "--reason",
            "Fee compression risk vs direct custody rails.",
            "--source-ref",
            "SEC 10-K Item 1",
        ]
    )
    assert rc_rec == 0
    recorded = json.loads(capsys.readouterr().out)
    assert recorded["ticker"] == "COIN"

    rc_show = passed_tickers.main(["show", "--path", str(ledger), "--ticker", "coin", "--json"])
    assert rc_show == 0
    shown = json.loads(capsys.readouterr().out)
    assert len(shown) == 1
    assert shown[0]["category"] == "better_peer"

    assert passed_tickers.main(["verify", "--path", str(ledger)]) == 0


def test_live_passed_tickers_ledger_valid() -> None:
    assert passed_tickers.validate_passed_file(passed_tickers.DEFAULT_PASSED_PATH) == []
    assert passed_tickers.main(["verify"]) == 0
