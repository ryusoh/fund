"""Tests for historical stock-price shock detection (scripts.analysis.price_shocks)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analysis import price_shocks


def _write_history(path: Path, symbol: str, prices: list[dict[str, object]]) -> Path:
    path.write_text(json.dumps({"symbol": symbol, "prices": prices}), encoding="utf-8")
    return path


def test_load_and_compute_price_shocks_filters_and_sorts(tmp_path: Path) -> None:
    hist_path = _write_history(
        tmp_path / "TEST.history.json",
        "test",
        [
            {"d": "2026-01-12", "c": 120.0},
            {"d": "2026-01-05", "c": 100.0},
            {"d": "2026-01-19", "c": 122.0},
            {"d": "2026-01-26", "c": 91.5},
            {"d": "2026-02-02", "c": "bad"},
            {"d": "2026-02-09", "c": -5.0},
        ],
    )
    symbol, series = price_shocks.load_price_series(hist_path)
    assert symbol == "TEST"
    assert len(series) == 4
    assert series[0] == ("2026-01-05", 100.0)

    report = price_shocks.compute_price_shocks(series, symbol=symbol, top=5, min_pct=8.0)
    assert report["thresholdFallback"] is False
    assert report["observations"] == 4
    assert isinstance(report["periodStdPct"], float)

    shocks = report["shocks"]
    assert len(shocks) == 2
    assert shocks[0]["date"] == "2026-01-26"
    assert shocks[0]["pctChange"] == pytest.approx(-25.0)
    assert shocks[0]["direction"] == "DOWN"
    assert shocks[0]["zScore"] < 0
    assert shocks[1]["date"] == "2026-01-12"
    assert shocks[1]["pctChange"] == pytest.approx(20.0)
    assert shocks[1]["direction"] == "UP"


def test_compute_price_shocks_threshold_fallback() -> None:
    series = [
        ("2026-01-05", 100.0),
        ("2026-01-12", 102.0),
        ("2026-01-19", 99.0),
        ("2026-01-26", 101.0),
    ]
    report = price_shocks.compute_price_shocks(series, symbol="VT", top=2, min_pct=8.0)
    assert report["thresholdFallback"] is True
    assert len(report["shocks"]) == 2
    assert report["shocks"][0]["date"] == "2026-01-19"
    assert report["shocks"][0]["direction"] == "DOWN"


def test_load_and_compute_error_cases(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        price_shocks.load_price_series(tmp_path / "missing.history.json")

    bad_payload = tmp_path / "bad.history.json"
    bad_payload.write_text(json.dumps({"symbol": "BAD", "prices": "not-a-list"}), encoding="utf-8")
    with pytest.raises(ValueError, match="missing 'prices' list"):
        price_shocks.load_price_series(bad_payload)

    short_path = _write_history(
        tmp_path / "SHORT.history.json", "SHORT", [{"d": "2026-01-05", "c": 10.0}]
    )
    _, short_series = price_shocks.load_price_series(short_path)
    with pytest.raises(ValueError, match="at least 2 valid price observations"):
        price_shocks.compute_price_shocks(short_series)


def test_cli_json_and_markdown_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    hist_path = _write_history(
        tmp_path / "NVDA.history.json",
        "NVDA",
        [
            {"d": "2026-01-05", "c": 100.0},
            {"d": "2026-01-12", "c": 115.0},
            {"d": "2026-01-19", "c": 116.0},
        ],
    )
    rc = price_shocks.main(["--history-file", str(hist_path), "--json"])
    assert rc == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["symbol"] == "NVDA"
    assert parsed["shocks"][0]["pctChange"] == pytest.approx(15.0)

    rc_md = price_shocks.main(["--history-file", str(hist_path)])
    assert rc_md == 0
    md_out = capsys.readouterr().out
    assert "### NVDA Historical Price Shocks" in md_out
    assert "+15.00%" in md_out

    assert price_shocks.main([]) == 2
    assert price_shocks.main(["--history-file", str(tmp_path / "nope.json")]) == 1


def test_live_aehr_history_smoke(capsys: pytest.CaptureFixture[str]) -> None:
    aehr_history = price_shocks.ANALYSIS_DIR / "AEHR.history.json"
    if not aehr_history.is_file():
        pytest.skip("AEHR.history.json not present in isolated runner")
    rc = price_shocks.main(["--ticker", "aehr", "--top", "3", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "AEHR"
    assert 1 <= len(payload["shocks"]) <= 3


def test_compute_latest_move_detects_two_sigma_shock() -> None:
    series = [
        ("2026-01-05", 100.0),
        ("2026-01-12", 101.0),
        ("2026-01-19", 100.0),
        ("2026-01-26", 101.0),
        ("2026-02-02", 100.0),
        ("2026-02-09", 101.0),
        ("2026-02-16", 100.0),
        ("2026-02-23", 101.0),
        ("2026-03-02", 125.0),
    ]
    latest = price_shocks.compute_latest_move(series)
    assert latest is not None
    assert latest["date"] == "2026-03-02"
    assert latest["pctChange"] == pytest.approx(23.76)
    assert latest["zScore"] >= 2.0
    assert latest["isShock"] is True
    assert price_shocks.compute_latest_move([("2026-01-05", 100.0)]) is None
