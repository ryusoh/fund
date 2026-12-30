"""Release-level assertions across the financial snapshot and dashboard."""

import json

import pytest

from scripts.twrr import financial_release as gate


def test_replay_committed_ledger_and_reject_mixed_release(tmp_path, monkeypatch):
    expected = gate.read(gate.MANIFEST)
    record = gate.release()
    assert record == expected
    monkeypatch.setattr(gate, "release", lambda **kwargs: record)
    monkeypatch.setattr(gate, "DATA", tmp_path)
    path = tmp_path / gate.MANIFEST
    path.parent.mkdir()
    gate.run(write=True)
    gate.run()
    path.write_text(json.dumps(dict(record, through="1999-12-31")))
    with pytest.raises(ValueError, match="Rebuild"):
        gate.run()


def test_price_dates_coverage_and_per_position_seam(monkeypatch):
    session = "2026-01-05"
    source = {
        "provider": "Yahoo",
        "currency": "USD",
        "basis": "regular close",
        "price": 100,
        "session": session,
        "retrievedAt": "2026-01-05T18:00:00-05:00",
        "carried": False,
    }
    symbols = ["A", "B"]
    prices = {s: {session: 100} for s in symbols}
    data = {
        "fund_data.json": dict.fromkeys(symbols, 100),
        "historical_prices.json": prices,
        "checkpoints/holding_closes.json": prices,
        "holdings_details.json": dict.fromkeys(symbols),
        gate.SOURCES: {s: source.copy() for s in symbols},
    }
    monkeypatch.setattr(gate, "read", data.__getitem__)
    gate.check_marks(session)
    for bad in (
        {"session": "2026-01-02"},
        {"carried": True},
        {"price": 101},
        {"currency": "CAD"},
        {"provider": ""},
        {"retrievedAt": "2026-01-05T14:00:00-05:00"},
        {"retrievedAt": "2099-01-05T18:00:00-05:00"},
    ):
        data[gate.SOURCES]["B"] = {**source, **bad}
        with pytest.raises(ValueError, match="evidence"):
            gate.check_marks(session)
    data[gate.SOURCES]["B"] = source
    data["fund_data.json"].update(A=101, B=99)
    with pytest.raises(ValueError, match="divergent"):
        gate.check_marks(session)
    del data["fund_data.json"]["A"]
    with pytest.raises(ValueError, match="Missing"):
        gate.check_marks(session)


def test_bad_funding_and_missing_shard_fail_before_manifest(monkeypatch):
    actual = gate.read
    report = gate.from_ledger(gate.DATA)
    fx = gate.pd.read_csv(gate.DATA / "fx_daily_rates.csv", index_col="date", parse_dates=True).loc[
        : report.index[-1], list(gate.CURRENCIES)
    ]
    stats = actual("output/transaction_stats.json")
    stats["currency_values"]["CNY"]["net_contributions"] += 10
    monkeypatch.setattr(
        gate,
        "read",
        lambda path: stats if path == "output/transaction_stats.json" else actual(path),
    )
    with pytest.raises(ValueError, match="net contributions"):
        gate.check_series(report, fx)
    monkeypatch.setattr(
        gate, "read", lambda path: [] if path.endswith("balance_series-USD.json") else actual(path)
    )
    with pytest.raises(ValueError, match="shard"):
        gate.check_series(report, fx)
