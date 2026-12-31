"""Corporate actions after sale may change vendor share units, never the trade ledger."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from scripts.portfolio.archive_units import align_archives, pending_reviews, read_factors


@pytest.fixture()
def archive(tmp_path):
    days = pd.date_range("2024-02-05", periods=4)
    trades = pd.DataFrame(
        {
            "security": ["ETF", "ETF"],
            "trade_date": days[[0, 2]],
            "trade_value": [100.0, 98.0],
            "adjusted_quantity": [10.0, 10.0],
            "order_type": ["Buy", "Sell"],
            "split_adjustment_factor": [1.0, 1.0],
        }
    )
    trades.to_parquet(tmp_path / "transactions_with_splits.parquet")
    raw = pd.DataFrame(
        {
            "Close": [40.0, 39.2, 39.2, 40.0],
            "Low": [39.0, 39.0, 39.0, 39.0],
            "High": [41.0, 41.0, 41.0, 41.0],
            "Capital Gains": [float("nan")] * 4,
            "Dividends": [0.0, 0.8, 0.0, 0.0],
            "Stock Splits": [0.0, 0.0, 0.0, 0.25],
        },
        index=days,
    )
    source = tmp_path / "quotes.parquet"
    pd.concat({"ETF": raw}, names=["security", "date"]).to_parquet(source)
    marks = raw.Close.to_frame("ETF")
    cash = raw.Dividends.to_frame("ETF")
    return (tmp_path, marks, cash), source


def test_scale_price_distributions_and_income_once_and_verify_replays(archive):
    inputs, source = archive
    folder, marks, div = inputs
    scaled, adjusted = align_archives(*inputs, source=source)
    assert read_factors(folder) == {"ETF": 0.25}
    assert scaled.ETF.tolist() == [10, 9.8, 9.8, 10]
    assert adjusted.ETF.tolist() == [0, 0.2, 0, 0]
    assert (scaled.ETF.iloc[1] + adjusted.ETF.iloc[1]) / scaled.ETF.iloc[0] == 1
    assert marks.ETF.iloc[0] == 40 and div.ETF.iloc[1] == 0.8
    assert align_archives(*inputs)[0].equals(scaled)
    assert align_archives(*inputs, source=source)[1].equals(adjusted)
    with pytest.raises(ValueError, match="changed"):
        align_archives(folder, marks / 4, div)
    with pytest.raises(ValueError, match="changed"):
        align_archives(folder, marks, div * 2)
    path = folder / "transactions_with_splits.parquet"
    t = pd.read_parquet(path)
    t.loc[1, "split_adjustment_factor"] = 0.25
    t.to_parquet(path)
    with pytest.raises(ValueError, match="changed"):
        align_archives(*inputs)


@pytest.mark.parametrize(
    "field,index,value",
    [
        ("Low", 0, 41.0),
        ("High", 2, 39.0),
        ("High", 2, float("inf")),
        ("Close", 1, 30.0),
        ("Dividends", 1, 1.0),
        ("Capital Gains", 1, 1.0),
        ("Stock Splits", 3, 1.472),
        ("Stock Splits", 1, 2.0),
        ("Stock Splits", 3, 0.0),
        ("Stock Splits", 3, -2.0),
        ("Stock Splits", 3, float('nan')),
    ],
)
def test_reject_unverified_conversions(archive, field, index, value):
    inputs, source = archive
    raw = pd.read_parquet(source)
    raw.loc[raw.index[index], field] = value
    raw.to_parquet(source)
    assert align_archives(*inputs, source=source)[0].equals(inputs[1])
    assert read_factors(inputs[0]) == {}


def test_partial_evidence_cannot_erase_verified_units(archive):
    inputs, source = archive
    align_archives(*inputs, source=source)
    raw = pd.read_parquet(source)
    raw.iloc[1:].to_parquet(source)
    with pytest.raises(ValueError, match="lost"):
        align_archives(*inputs, source=source)
    assert read_factors(inputs[0]) == {"ETF": 0.25}
    checkpoint = inputs[0] / "archive_units.json"
    data = json.loads(checkpoint.read_text())
    data["ETF"]["events"]["2024-02-08"] = 1.1
    checkpoint.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Invalid"):
        align_archives(*inputs)


def test_reopened_or_already_adjusted_trades_cannot_be_rescaled(archive):
    inputs, source = archive
    folder = inputs[0]
    path = folder / "transactions_with_splits.parquet"
    t = pd.read_parquet(path)
    t["adjusted_quantity"] = [2.5, 2.5]
    t["split_adjustment_factor"] = 0.25
    t.to_parquet(path)
    assert align_archives(*inputs, source=source)[0].equals(inputs[1])
    assert read_factors(folder) == {}
    t["adjusted_quantity"] = [10.0, 5.0]
    t["split_adjustment_factor"] = 1.0
    t.to_parquet(path)
    assert align_archives(*inputs, source=source)[0].equals(inputs[1])
    assert read_factors(folder) == {}


def test_unexplained_archives_keep_nominal_prices_and_replay_warnings(archive, caplog):
    inputs, source = archive
    original = pd.read_parquet(source)
    quotes = original.copy()
    quotes["Stock Splits"] = 0.0
    quotes.to_parquet(source)
    folder = inputs[0]
    assert align_archives(*inputs, source=source)[0].equals(inputs[1])
    assert "outside" in pending_reviews(folder)["ETF"]
    assert not read_factors(folder)
    caplog.clear()
    assert align_archives(*inputs)[1].equals(inputs[2])
    assert "No conversion for ETF" in caplog.text
    quotes.loc[quotes.index[1], "Stock Splits"] = 1.164
    quotes.to_parquet(source)
    align_archives(*inputs, source=source)
    assert "In-position" in pending_reviews(folder)["ETF"]
    original.to_parquet(source)
    align_archives(*inputs, source=source)
    assert read_factors(folder) == {"ETF": 0.25}
    assert pending_reviews(folder) == {}
    quotes.to_parquet(source)
    with pytest.raises(ValueError, match="lost"):
        align_archives(*inputs, source=source)
    assert read_factors(folder) == {"ETF": 0.25}


def test_unit_audit_ignores_normal_fills_without_a_conversion(archive):
    inputs, source = archive
    raw = pd.read_parquet(source)
    raw["Stock Splits"] = 0.0
    raw[["Low", "High"]] *= 0.25
    raw.to_parquet(source)
    align_archives(*inputs, source=source)
    assert not pending_reviews(inputs[0])
    assert not read_factors(inputs[0])


@pytest.mark.parametrize(
    "symbol,first,second,expected",
    [("CVLG", 2, 2, 2), ("CVLG", 0, 2, 2), ("CVLG", 3, 2, None), ("ETF", 2, 2, None)],
)
def test_issuer_confirms_one_action_on_two_vendor_dates(archive, symbol, first, second, expected):
    (folder, marks, cash), source = archive
    path = folder / "transactions_with_splits.parquet"
    trades = pd.read_parquet(path)
    trades["security"] = symbol
    trades["trade_value"] *= 8
    trades.to_parquet(path)
    bars = pd.read_parquet(source).loc["ETF"]
    bars.loc[bars.index[-1], "Stock Splits"] = 0
    for day, ratio in [("2024-12-31", first), ("2025-01-02", second)]:
        bars.loc[pd.Timestamp(day)] = bars.iloc[-1]
        bars.loc[pd.Timestamp(day), "Stock Splits"] = ratio
    pd.concat({symbol: bars}, names=["security", "date"]).to_parquet(source)
    marks.columns = cash.columns = [symbol]
    result, _ = align_archives(folder, marks, cash, source=source)
    assert read_factors(folder).get(symbol) == expected
    assert result.equals(marks * (expected or 1))
    if expected is not None:
        row = json.loads((folder / "archive_units.json").read_text())[symbol]
        assert row["events"] == {"2025-01-02": 2.0}
    else:
        assert symbol in pending_reviews(folder)


def test_restore_observed_closes_without_inventing_a_conversion(archive):
    from scripts.portfolio import nominal_history as observed

    (folder, marks, cash), _ = archive
    cash["ETF"] = 0
    path = folder / "transactions_with_splits.parquet"
    trades = pd.read_parquet(path)
    trades["executed_price"] = trades.trade_value / trades.adjusted_quantity
    trades.to_parquet(path)
    source = folder / "source.json"
    payload = {
        "data": [
            {"t": str(day.date()), "l": 9, "h": 11, "c": price}
            for day, price in zip(marks.index, [10, 9.5, 9.8, 10], strict=True)
        ]
    }
    source.write_text(json.dumps(payload))
    observed.capture(folder, {"ETF": source}, cash)
    checkpoint = folder / "archive_units.json"
    checkpoint.write_text(json.dumps({"ETF": {"review": "nonstandard corporate action"}}))
    restored, _ = align_archives(folder, marks, cash)
    assert restored.ETF.tolist() == [10, 9.5, 9.8, 40]
    assert pending_reviews(folder) == {}
    assert read_factors(folder) == {}
    checkpoint.write_text(json.dumps({"ETF": {"events": {"2024-02-08": 2}}}))
    with pytest.raises(ValueError, match="conflicting"):
        align_archives(folder, marks, cash)
    row = observed.records(folder)["ETF"]
    reopened = pd.concat([trades, trades.iloc[:1].assign(trade_date=marks.index[-1])])
    assert observed.verified_closes("ETF", row, reopened, cash.ETF).tolist() == [10, 9.5, 9.8]
    for column, value, match in [
        ("split_adjustment_factor", 2, "units"),
        ("order_type", "Buy", "closed"),
        ("executed_price", 12, "outside"),
    ]:
        with pytest.raises(ValueError, match=match):
            observed.verified_closes("ETF", row, trades.assign(**{column: value}), cash.ETF)
    with pytest.raises(ValueError, match="distribution"):
        observed.verified_closes("ETF", row, trades, cash.ETF + 1)
    original = (folder / observed.FILE).read_bytes()
    payload["data"].pop(1)
    source.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="incomplete"):
        observed.capture(folder, {"ETF": source}, cash)
    assert (folder / observed.FILE).read_bytes() == original


def test_estimated_proxy_scales_closes_and_handles_dividends_fail_closed(tmp_path, caplog):
    from scripts.portfolio import archive_units as units

    days = pd.date_range("2024-06-03", periods=4)
    trades = pd.DataFrame(
        {
            "security": ["FUND", "FUND"],
            "trade_date": days[[0, 3]],
            "trade_value": [50.0, 52.0],
            "adjusted_quantity": [1.0, 1.0],
            "order_type": ["Buy", "Sell"],
            "split_adjustment_factor": [1.0, 1.0],
        }
    )
    trades.to_parquet(tmp_path / "transactions_with_splits.parquet")
    marks = pd.DataFrame({"FUND": [100.0, 99.0, 101.0, 102.0]}, index=days)
    cash = pd.DataFrame({"FUND": [0.0, 1.0, 0.5, 0.0]}, index=days)
    # Retained div on day 1: mult = 1 + 1/99. Day 2 scaled div: 0.5 * anchor * mult.
    anchor = 0.5
    spec = {
        "status": "ESTIMATED",
        "basis": units.PROXY_BASIS,
        "window": [str(days[0].date()), str(days[3].date())],
        "dividend_dates_retained": [str(days[1].date())],
        "dividend_dates_scaled": [str(days[2].date())],
        "anchor_factor": anchor,
        "max_residual": 1.0,
    }
    spec["inputs"] = units.proxy_inputs(trades, marks["FUND"], cash["FUND"], spec)
    proxy_path = tmp_path / units.PROXY_CHECKPOINT
    proxy_path.write_text(json.dumps({"FUND": spec}))
    (tmp_path / units.CHECKPOINT).write_text(json.dumps({"FUND": {"review": "outside range"}}))

    caplog.clear()
    out_marks, out_cash = align_archives(tmp_path, marks, cash)
    mult = 1.0 + 1.0 / 99.0
    assert out_marks.loc[days[0], "FUND"] == pytest.approx(50.0)
    assert out_marks.loc[days[1], "FUND"] == pytest.approx(99.0 * mult * anchor)
    assert out_marks.loc[days[3], "FUND"] == pytest.approx(102.0 * mult * anchor)
    assert out_cash.loc[days[1], "FUND"] == 0.0
    assert out_cash.loc[days[2], "FUND"] == pytest.approx(0.5 * anchor * mult)
    assert "Estimated proxy for FUND" in caplog.text
    assert "No conversion for FUND" not in caplog.text

    # Conflict with verified archive conversion fails closed.
    (tmp_path / units.CHECKPOINT).write_text(json.dumps({"FUND": {"events": {"2024-07-01": 2.0}}}))
    with pytest.raises(ValueError, match="conflicting"):
        align_archives(tmp_path, marks, cash)
    (tmp_path / units.CHECKPOINT).write_text(json.dumps({"FUND": {"review": "outside range"}}))

    # Tampered inputs or invalid metadata fail closed.
    with pytest.raises(ValueError, match="changed"):
        units.verified_proxy("FUND", spec, trades, marks["FUND"] * 1.1, cash["FUND"])
    with pytest.raises(ValueError, match="ESTIMATED"):
        units.verified_proxy(
            "FUND", {**spec, "status": "VERIFIED"}, trades, marks["FUND"], cash["FUND"]
        )
    with pytest.raises(ValueError, match="window"):
        units.verified_proxy(
            "FUND", {**spec, "window": ["2024-06-03"]}, trades, marks["FUND"], cash["FUND"]
        )
    with pytest.raises(ValueError, match="parameters"):
        units.verified_proxy(
            "FUND", {**spec, "anchor_factor": 0.0}, trades, marks["FUND"], cash["FUND"]
        )

    # Unclosed position or unmatched trade window fails closed.
    with pytest.raises(ValueError, match="closed"):
        units.verified_proxy(
            "FUND", spec, trades.assign(adjusted_quantity=[2.0, 1.0]), marks["FUND"], cash["FUND"]
        )
    with pytest.raises(ValueError, match="unmatched"):
        units.verified_proxy(
            "FUND",
            spec,
            trades.assign(split_adjustment_factor=[2.0, 1.0]),
            marks["FUND"],
            cash["FUND"],
        )

    # Overlapping or unclassified ex-dates fail closed.
    overlap = {
        **spec,
        "dividend_dates_retained": [str(days[1].date())],
        "dividend_dates_scaled": [str(days[1].date()), str(days[2].date())],
    }
    overlap["inputs"] = units.proxy_inputs(trades, marks["FUND"], cash["FUND"], overlap)
    with pytest.raises(ValueError, match="overlapping"):
        units.verified_proxy("FUND", overlap, trades, marks["FUND"], cash["FUND"])

    missing_div = {**spec, "dividend_dates_scaled": []}
    missing_div["inputs"] = units.proxy_inputs(trades, marks["FUND"], cash["FUND"], missing_div)
    with pytest.raises(ValueError, match="unclassified"):
        units.verified_proxy("FUND", missing_div, trades, marks["FUND"], cash["FUND"])

    # Residual exceeded fails closed.
    tight = {**spec, "max_residual": 0.01}
    tight["inputs"] = units.proxy_inputs(trades, marks["FUND"], cash["FUND"], tight)
    with pytest.raises(ValueError, match="residual"):
        units.verified_proxy("FUND", tight, trades, marks["FUND"], cash["FUND"])

    # No paid fills fails closed.
    zero_val = trades.assign(trade_value=[0.0, 0.0])
    zero_spec = {**spec}
    zero_spec["inputs"] = units.proxy_inputs(zero_val, marks["FUND"], cash["FUND"], zero_spec)
    with pytest.raises(ValueError, match="paid fills"):
        units.verified_proxy("FUND", zero_spec, zero_val, marks["FUND"], cash["FUND"])

    # Invalid prices in window fail closed.
    bad_marks = marks["FUND"].copy()
    bad_marks.iloc[1] = 0.0
    bad_spec = {**spec}
    bad_spec["inputs"] = units.proxy_inputs(trades, bad_marks, cash["FUND"], bad_spec)
    with pytest.raises(ValueError, match="invalid prices"):
        units.verified_proxy("FUND", bad_spec, trades, bad_marks, cash["FUND"])
