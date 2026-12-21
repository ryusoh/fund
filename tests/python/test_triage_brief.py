"""Tests for event-driven pre-research triage brief CLI (scripts.analysis.triage_brief)."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import triage_brief


def test_extract_triage_triggers_filters_correctly() -> None:
    alerts: list[dict[str, Any]] = [
        {"id": "CAP_BREACH:ANET", "ticker": "ANET", "severity": "WARN", "title": "cap"},
        {"id": "SECTOR_CAP:Technology", "ticker": None, "severity": "WARN", "title": "sec"},
        {"id": "FILING:ANET:acc1", "ticker": "anet", "severity": "WARN", "title": "10-Q"},
        {"id": "ZONE:PDD:DEEP_VALUE", "ticker": "PDD", "severity": "OPPORTUNITY", "title": "dv"},
        {"id": "ZONE:ANET:OVERVALUED", "ticker": "ANET", "severity": "CRITICAL", "title": "ov"},
        {"id": "PRED_OVERDUE:p1", "ticker": "GOOG", "severity": "WARN", "title": "due"},
        {"id": "GATE1:CBRS", "ticker": "CBRS", "severity": "CRITICAL", "title": "broken"},
    ]
    grouped = triage_brief.extract_triage_triggers(alerts)
    assert sorted(grouped) == ["ANET", "CBRS", "GOOG", "PDD"]
    assert [a["id"] for a in grouped["ANET"]] == ["FILING:ANET:acc1", "ZONE:ANET:OVERVALUED"]


def _setup_triage_repo(tmp_path: Path) -> tuple[Path, Path, Path]:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    analysis_dir.mkdir(parents=True)
    (root_data / "fund_data.json").write_text(json.dumps({"ANET": 200.0}), encoding="utf-8")
    (root_data / "holdings_details.json").write_text(
        json.dumps({"ANET": {"shares": "100", "average_price": "100.0"}}),
        encoding="utf-8",
    )
    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "model": {
                    "preferences": {
                        "horizon": 5,
                        "targetCagr": 0.12,
                        "kellyScale": 0.5,
                        "benchmark": {"value": 0.065},
                    }
                },
                "market": {"price": 200.0, "eps": 4.0, "volatility": 0.5},
                "position": {"constraints": {"minWeight": 0.0, "maxWeight": 0.3}},
                "scenarios": [
                    {
                        "id": "bull",
                        "prob": 0.3,
                        "growth": {"epsCagr": 0.25},
                        "valuation": {"exitPe": 35.0},
                    },
                    {
                        "id": "base",
                        "prob": 0.5,
                        "growth": {"epsCagr": 0.15},
                        "valuation": {"exitPe": 28.0},
                    },
                    {
                        "id": "bear",
                        "prob": 0.2,
                        "growth": {"epsCagr": 0.05},
                        "valuation": {"exitPe": 18.0},
                    },
                ],
                "predictions": [],
                "belief_state": {"as_of": "2026-12-01", "confidence": 0.75},
            }
        ),
        encoding="utf-8",
    )
    lessons_path = analysis_dir / "lessons.jsonl"
    lessons_path.write_text(
        json.dumps(
            {
                "date": "2026-12-01",
                "ticker": "ANET",
                "regime_tag": "driver-horizon",
                "failure_mode": "horizon offset",
                "rule": "Align horizonYears",
                "source_ref": "data/analysis/ANET.json",
                "valid_to": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return analysis_dir, root_data, lessons_path


def test_triage_brief_state_file_ingest_and_privacy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    analysis_dir, root_data, lessons_path = _setup_triage_repo(tmp_path)
    state_path = tmp_path / "state.json"
    md_out = tmp_path / "out" / "triage.md"

    # Empty transitionAlerts -> empty markdown output.
    state_path.write_text(json.dumps({"transitionAlerts": []}), encoding="utf-8")
    rc_empty = triage_brief.main(
        [
            "--from-alerts-state",
            str(state_path),
            "--markdown-out",
            str(md_out),
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--lessons-path",
            str(lessons_path),
            "--as-of",
            "2026-12-09",
        ]
    )
    assert rc_empty == 0
    assert md_out.read_text(encoding="utf-8") == ""
    _ = capsys.readouterr()

    # Qualifying alert + mocked SEC_USER_AGENT filings_adapter.ingest_ticker.
    fake_adapter = types.ModuleType("scripts.analysis.filings_adapter")
    monkeypatch.setattr(
        fake_adapter, "ingest_ticker", lambda sym: [{"doc": f"{sym}_10Q"}], raising=False
    )
    monkeypatch.setitem(sys.modules, "scripts.analysis.filings_adapter", fake_adapter)
    monkeypatch.setenv("SEC_USER_AGENT", "FundTest/1.0 (test@example.com)")

    state_path.write_text(
        json.dumps(
            {
                "transitionAlerts": [
                    {
                        "id": "FILING:ANET:0001",
                        "ticker": "ANET",
                        "severity": "WARN",
                        "title": "ANET 10-Q",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    rc_hit = triage_brief.main(
        [
            "--from-alerts-state",
            str(state_path),
            "--ingest-filings",
            "--markdown-out",
            str(md_out),
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--lessons-path",
            str(lessons_path),
            "--as-of",
            "2026-12-09",
            "--json",
        ]
    )
    assert rc_hit == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["packetCount"] == 1
    assert payload["packets"][0]["filingsIngestStatus"] == "ok (1 doc(s) synced)"
    assert payload["packets"][0]["recommendedCommand"] == "/thesis-update ANET"
    md_text = md_out.read_text(encoding="utf-8")
    assert "Pre-Research Triage Brief" in md_text
    assert "Align horizonYears" in md_text
    assert "$" not in md_text  # privacy invariant: no dollar balances


def test_triage_brief_ticker_mode_and_live_smoke(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc_bad = triage_brief.main(["--as-of", "bad-date"])
    assert rc_bad == 2
    _ = capsys.readouterr()

    rc_ticker = triage_brief.main(["--ticker", "ANET", "--as-of", "2026-12-09", "--json"])
    assert rc_ticker == 0
    data = json.loads(capsys.readouterr().out)
    assert data["packetCount"] == 1
    assert data["packets"][0]["ticker"] == "ANET"

    # Active-alerts smoke against live repo state (should succeed cleanly with 0 network).
    rc_live = triage_brief.main(["--active-alerts", "--as-of", "2026-12-09"])
    assert rc_live == 0


def test_triage_brief_ingest_fallbacks_and_state_legacy_keys(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    assert triage_brief._maybe_ingest_filings("ANET", True) == "skipped (SEC_USER_AGENT unset)"

    monkeypatch.setenv("SEC_USER_AGENT", "FundTest/1.0")
    broken_adapter = types.ModuleType("scripts.analysis.filings_adapter")

    def _boom(_sym: str) -> list[dict[str, Any]]:
        raise RuntimeError("network down")

    monkeypatch.setattr(broken_adapter, "ingest_ticker", _boom, raising=False)
    monkeypatch.setitem(sys.modules, "scripts.analysis.filings_adapter", broken_adapter)
    assert "error (network down)" in triage_brief._maybe_ingest_filings("ANET", True)

    assert (
        triage_brief._recommended_command("PDD", [{"id": "ZONE:PDD:DEEP_VALUE"}])
        == "/thesis-update PDD gap"
    )

    state_legacy = tmp_path / "legacy.json"
    state_legacy.write_text(
        json.dumps(
            {
                "new": [{"id": "ZONE:PDD:DEEP_VALUE", "ticker": "PDD"}],
                "escalated": [{"id": "GATE1:ANET", "ticker": "ANET"}],
            }
        ),
        encoding="utf-8",
    )
    loaded = triage_brief._load_alerts_from_state(state_legacy)
    assert len(loaded) == 2
    assert triage_brief._load_alerts_from_state(tmp_path / "missing.json") == []


def test_triage_brief_includes_latest_price_shock_and_omits_when_missing(tmp_path: Path) -> None:
    analysis_dir, root_data, lessons_path = _setup_triage_repo(tmp_path)
    brief_no_hist = triage_brief.build_triage_brief(
        ticker="ANET",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        lessons_path=lessons_path,
    )
    assert "latestPriceShock" not in brief_no_hist["packets"][0]["snapshot"]

    (analysis_dir / "ANET.history.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "prices": [
                    {"d": "2026-01-05", "c": 100.0},
                    {"d": "2026-01-12", "c": 101.0},
                    {"d": "2026-01-19", "c": 100.0},
                    {"d": "2026-01-26", "c": 101.0},
                    {"d": "2026-02-02", "c": 100.0},
                    {"d": "2026-02-09", "c": 101.0},
                    {"d": "2026-02-16", "c": 100.0},
                    {"d": "2026-02-23", "c": 101.0},
                    {"d": "2026-03-02", "c": 75.0},
                ],
            }
        ),
        encoding="utf-8",
    )
    brief = triage_brief.build_triage_brief(
        ticker="ANET",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        lessons_path=lessons_path,
    )
    shock = brief["packets"][0]["snapshot"]["latestPriceShock"]
    assert shock["pctChange"] < -20.0
    assert shock["isShock"] is True
    md = triage_brief.format_triage_markdown(brief)
    assert "Catalysts & Insider Signals:" in md
    assert "[2σ+ SHOCK]" in md
    assert "$" not in md


def test_triage_brief_surfaces_parameter_proposal_when_drift_detected(tmp_path: Path) -> None:
    analysis_dir, root_data, lessons_path = _setup_triage_repo(tmp_path)
    cfg = json.loads((analysis_dir / "ANET.json").read_text(encoding="utf-8"))
    cfg["belief_state"]["thesis_intact_probability"] = 0.85
    cfg["position"]["constraints"]["maxWeight"] = 0.25
    cfg["model"]["preferences"]["horizon"] = 5
    (analysis_dir / "ANET.json").write_text(json.dumps(cfg), encoding="utf-8")

    brief = triage_brief.build_triage_brief(
        ticker="ANET",
        analysis_dir=analysis_dir,
        root_data_dir=root_data,
        lessons_path=lessons_path,
    )
    pprop = brief["packets"][0]["snapshot"]["parameterProposal"]
    assert pprop["driftDetected"] is True
    assert pprop["horizonCurrent"] == 5
    assert pprop["horizonProposed"] in (7, 10)
    md = triage_brief.format_triage_markdown(brief)
    assert "Parameter Proposal (read-only):" in md
    assert "$" not in md
