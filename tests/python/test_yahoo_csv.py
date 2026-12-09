"""Offline tests for harness-neutral Yahoo stock-info CSV imports."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest

from scripts.analysis import screener, yahoo_csv

FIXTURE = Path(__file__).parent / "fixtures" / "yahoo_stock_info.csv"
FETCHED_AT = datetime.datetime(2026, 12, 9, 3, 0, tzinfo=datetime.timezone.utc)


def test_import_normalizes_metrics_and_preserves_existing_cache(tmp_path: Path) -> None:
    cache_path = tmp_path / "screener_cache.json"
    existing = {"COST": {"fetchedAt": "2026-12-08T00:00:00+00:00", "info": {"symbol": "COST"}}}
    cache_path.write_text(json.dumps(existing), encoding="utf-8")

    symbols = yahoo_csv.import_yahoo_csv(FIXTURE, cache_path, fetched_at=FETCHED_AT)

    assert symbols == ["AVGO"]
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    assert cache["COST"] == existing["COST"]
    entry = cache["AVGO"]
    assert entry["fetchedAt"] == "2026-12-09T03:00:00+00:00"
    info = entry["info"]
    assert info["symbol"] == "AVGO"
    assert info["longName"] == "Broadcom, Inc."
    assert info["regularMarketPrice"] == 150.0
    assert info["forwardPE"] == 18.0
    assert "currentPrice" not in info
    assert "grossMargins" not in info

    infos, errors = screener._resolve_info_map(
        ["AVGO"],
        cache_path,
        ttl_hours=24.0,
        refresh=False,
        offline=True,
        now_utc=FETCHED_AT + datetime.timedelta(hours=1),
    )
    assert errors == []
    metrics = screener.extract_metrics("AVGO", infos["AVGO"])
    assert metrics["price"] == 150.0
    assert metrics["forwardPE"] == 18.0
    assert metrics["fxMismatch"] is False
    assert screener.check_inversion_disqualifiers(metrics) == []


def test_main_imports_fixture_without_network(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cache_path = tmp_path / "cache.json"

    assert yahoo_csv.main([str(FIXTURE), "--cache", str(cache_path)]) == 0

    assert "Imported 1 Yahoo snapshot: AVGO" in capsys.readouterr().out
    assert json.loads(cache_path.read_text(encoding="utf-8"))["AVGO"]["info"]["ebitda"] == 30e9


def test_screener_cli_imports_csv_before_offline_run(tmp_path: Path) -> None:
    cache_path = tmp_path / "cache.json"
    out_path = tmp_path / "candidates.json"

    result = screener.main(
        [
            "--yahoo-csv",
            str(FIXTURE),
            "--cache",
            str(cache_path),
            "--tickers",
            "AVGO",
            "--offline",
            "--no-anki",
            "--out",
            str(out_path),
        ]
    )

    assert result == 0
    assert json.loads(cache_path.read_text(encoding="utf-8"))["AVGO"]["info"]["forwardPE"] == 18.0
    payload = json.loads(out_path.read_text(encoding="utf-8"))
    assert payload["candidates"][0]["symbol"] == "AVGO"
    assert payload["candidates"][0]["screenBucket"] == "FAT_PITCH"


def test_invalid_numeric_value_does_not_modify_cache(tmp_path: Path) -> None:
    csv_path = tmp_path / "invalid.csv"
    content = FIXTURE.read_text(encoding="utf-8")
    csv_path.write_text(content.replace(",18,20,12,", ",not-a-number,20,12,"), encoding="utf-8")
    cache_path = tmp_path / "cache.json"
    cache_path.write_text('{"KEEP": {"info": {}}}', encoding="utf-8")

    with pytest.raises(ValueError, match="row 2: forwardPE"):
        yahoo_csv.import_yahoo_csv(csv_path, cache_path, fetched_at=FETCHED_AT)

    assert cache_path.read_text(encoding="utf-8") == '{"KEEP": {"info": {}}}'


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("price\n150\n", "symbol"),
        ("symbol\nAVGO\navgo\n", "duplicate symbol 'AVGO'"),
        ("symbol,forwardPE\nAVGO,Infinity\n", "finite number"),
    ],
)
def test_rejects_invalid_csv(tmp_path: Path, content: str, message: str) -> None:
    csv_path = tmp_path / "invalid.csv"
    csv_path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        yahoo_csv.read_yahoo_stock_info(csv_path)


def test_rejects_invalid_existing_cache_and_naive_timestamp(tmp_path: Path) -> None:
    cache_path = tmp_path / "cache.json"
    cache_path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        yahoo_csv.import_yahoo_csv(FIXTURE, cache_path, fetched_at=FETCHED_AT)

    cache_path.unlink()
    with pytest.raises(ValueError, match="timezone-aware"):
        yahoo_csv.import_yahoo_csv(FIXTURE, cache_path, fetched_at=datetime.datetime(2026, 12, 9))
    assert not cache_path.exists()
