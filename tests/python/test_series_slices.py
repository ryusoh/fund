"""Check the terminal's compressed transport against its canonical inputs."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from scripts.ratios import series_slices


def test_regenerate_companions(tmp_path: Path) -> None:
    payloads = {
        "balance_series": {"USD": [{"date": "2020-01-01", "value": 1.12345678901234}]},
        "contribution_series": {"KRW": [{"amount": 0, "orderType": "padding"}]},
        "performance_series": {"^LZ": [{"date": "2020-01-01", "value": 1.01}]},
        "fx_daily_rates": {"rates": {"2020-01-01": {"JPY": 143.12}}},
    }
    for name, data in payloads.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    series_slices.write_all_slices(tmp_path)
    files = sorted(tmp_path.rglob("*.json.gz"))
    assert len(files) == 4
    original = [file.read_bytes() for file in files]
    for file in files:
        assert gzip.decompress(file.read_bytes()) == file.with_suffix("").read_bytes()
    series_slices.write_all_slices(tmp_path)
    assert [file.read_bytes() for file in files] == original
    series_slices.write_series_slices("balance_series", {"USD": []}, tmp_path)
    assert gzip.decompress((tmp_path / "series/balance_series-USD.json.gz").read_bytes()) == b"[]"


def test_committed_transport_matches_source() -> None:
    root = series_slices.OUTPUT_DIR
    for stem in series_slices.SERIES_STEMS:
        payload = json.loads((root / f"{stem}.json").read_bytes())
        for currency, entries in payload.items():
            source = root / "series" / f"{stem}-{currency}.json"
            assert json.loads(source.read_bytes()) == entries
            assert (
                gzip.decompress(source.with_suffix(".json.gz").read_bytes()) == source.read_bytes()
            )
    for stem in ("performance_series", "fx_daily_rates"):
        source = root / f"{stem}.json"
        assert gzip.decompress(source.with_suffix(".json.gz").read_bytes()) == source.read_bytes()


def test_missing_sources(tmp_path: Path) -> None:
    assert series_slices.write_all_slices(tmp_path) == []


def test_pipeline_refreshes_all_transports(tmp_path: Path, monkeypatch) -> None:
    import pandas as pd

    from scripts.ratios import calculate_ratios as pipeline

    output = tmp_path / "output"
    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", output)
    monkeypatch.setattr(series_slices, "OUTPUT_DIR", output)
    (tmp_path / "fx_daily_rates.csv").write_text(
        "date,USD,CNY,JPY,KRW\n2024-01-01,1,7,143,1300\n", encoding="utf-8"
    )
    balance = pd.DataFrame(
        {"market_value": [42.0], "income": [0.0]}, index=pd.to_datetime(["2024-01-01"])
    )
    (tmp_path / "historical_prices.json").write_text("{}", encoding="utf-8")
    transactions = pd.DataFrame(
        columns=["trade_date", "order_type", "security", "quantity", "executed_price"]
    )
    inputs = {
        "daily_market_value.parquet": balance,
        "daily_cash_flow.parquet": pd.DataFrame(
            {
                "cashflow": [-42.0],
                "contribution": [42.0],
                "withdrawal": [0.0],
                "internal_cash": [0.0],
            },
            index=balance.index,
        ),
        "twrr_series.parquet": pd.DataFrame({"twrr": [1.0]}, index=balance.index),
        "transactions_with_splits.parquet": transactions,
    }
    monkeypatch.setattr(pd, "read_parquet", lambda path: inputs[path.name])
    history = {"^LZ": [{"date": "2024-01-01", "value": 1.0}]}
    monkeypatch.setattr(pipeline, "get_performance_series", lambda: history)
    for name in ("calculate_stats", "calculate_holdings"):
        monkeypatch.setattr(pipeline, name, lambda rates, dated_funding=None: ("", {}))
    for name in ("calculate_cagr", "calculate_annual_returns"):
        monkeypatch.setattr(pipeline, name, lambda series: "")

    pipeline.main()

    assert json.loads((output / "capm.json").read_text())["status"] == "unavailable"
    assert json.loads((output / "contribution_series.json").read_text())["USD"] == []
    sources = [output / "performance_series.json", output / "fx_daily_rates.json"]
    point = json.loads(sources[0].read_bytes())["^LZ"][0]
    assert point["wealth"] == {"CNY": 1, "JPY": 1, "KRW": 1}
    assert point["closingFx"] == {"CNY": 7, "JPY": 143, "KRW": 1300}
    sources.extend((output / "series").glob("*.json"))
    assert len(sources) == 10
    for source in sources:
        assert gzip.decompress(source.with_suffix(".json.gz").read_bytes()) == source.read_bytes()
