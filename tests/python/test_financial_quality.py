"""Regression tests for the reviewed exception boundaries."""

from datetime import timedelta
from decimal import Decimal, localcontext
from types import SimpleNamespace

import pandas as pd
import pytest

from scripts.portfolio import financial_quality as quality
from scripts.portfolio import reconcile_holdings as lots


def test_deadline_cannot_roll_with_the_next_refresh():
    quality.check_deadline(quality.REVIEW_BY)
    with pytest.raises(ValueError, match="Overdue"):
        quality.check_deadline(quality.REVIEW_BY + timedelta(days=1))


def test_reviewed_exception_identity_and_limits(tmp_path, monkeypatch):
    path = tmp_path / "trades.csv"
    path.write_text("field\npaid\n")
    monkeypatch.setattr(quality, "LEGACY_ROWS", 1)
    monkeypatch.setattr(quality, "TRADE_PREFIX", lots.hash_data_row_prefix(path, 1))
    path.write_text("field\npaid\nnew\n")
    quality.check_trades(path, quality.COUNTS)
    for key, count in quality.COUNTS.items():
        with pytest.raises(ValueError, match=key):
            quality.check_trades(path, {**quality.COUNTS, key: count + 1})
    path.write_text("field\nreplacement\nnew\n")
    with pytest.raises(ValueError, match="Historical"):
        quality.check_trades(path, quality.COUNTS)


def test_pinned_observations_and_review_set(tmp_path, monkeypatch):
    path = tmp_path / quality.nominal_history.FILE
    path.write_text("{}")
    with pytest.raises(ValueError, match="nominal"):
        quality.archive_exceptions(tmp_path)
    monkeypatch.setattr(quality, "NOMINAL_DIGEST", quality.hashlib.sha256(b"{}").hexdigest())
    with pytest.raises(ValueError, match="Archive"):
        quality.archive_exceptions(tmp_path)


def test_pinned_proxy_evidence_and_set(tmp_path, monkeypatch):
    import json

    path = tmp_path / quality.PROXY_CHECKPOINT
    with pytest.raises(ValueError, match="proxy"):
        quality.proxy_exceptions(tmp_path)
    payload = json.dumps(
        {
            "VFFSX": {
                "status": "ESTIMATED",
                "basis": "total_return_scaled_from_mutual_fund_proxy",
                "window": ["2024-04-12", "2025-03-17"],
                "anchor_factor": 0.83147085,
                "max_residual": 0.02,
            }
        }
    ).encode()
    path.write_bytes(payload)
    monkeypatch.setattr(quality, "PROXY_DIGEST", quality.hashlib.sha256(payload).hexdigest())
    with pytest.raises(ValueError, match="Proxy exceptions"):
        quality.proxy_exceptions(tmp_path)
    payload2 = json.dumps(
        {
            "VFFSX": {
                "status": "ESTIMATED",
                "basis": "total_return_scaled_from_mutual_fund_proxy",
                "window": ["2024-04-12", "2025-03-17"],
                "anchor_factor": 0.83147085,
                "max_residual": 0.02,
            },
            "VIEIX": {
                "status": "ESTIMATED",
                "basis": "total_return_scaled_from_mutual_fund_proxy",
                "window": ["2024-04-26", "2024-12-18"],
                "anchor_factor": 0.13324499,
                "max_residual": 0.02,
            },
        }
    ).encode()
    path.write_bytes(payload2)
    monkeypatch.setattr(quality, "PROXY_DIGEST", quality.hashlib.sha256(payload2).hexdigest())
    result = quality.proxy_exceptions(tmp_path)
    assert set(result) == {"VFFSX", "VIEIX"}
    assert result["VIEIX"]["status"] == "ESTIMATED"


def test_session_marks_include_sale_date_and_skip_weekend():
    days = pd.date_range("2024-02-02", periods=4)
    held = pd.DataFrame({"F": [1, 1, 1, 0]}, index=days)
    history = {"F": {"2024-02-02": 10, "2024-02-05": 12}}
    quality.check_coverage(held, history)
    for value in [None, 0, float("nan"), True]:
        history["F"]["2024-02-05"] = value
        with pytest.raises(ValueError, match="2024-02-05"):
            quality.check_coverage(held, history)
    del history["F"]["2024-02-05"]
    with pytest.raises(ValueError, match="2024-02-05"):
        quality.check_coverage(held, history)


def test_disposal_cannot_reuse_dust_or_grow_it(monkeypatch):
    monkeypatch.setattr(quality, "DUST", {("F", "2026-01-02"): 0.001})
    sale = pd.DataFrame(
        {
            "security": ["F"],
            "trade_date": pd.to_datetime(["2026-01-02"]),
            "order_type": ["Sell"],
            "adjusted_quantity": [0.001],
            "trade_value": [0.13],
        }
    )
    assert quality.unmatched_sales(sale)[0]["grossProceedsUSD"] == 0.13
    for bad in (
        sale.assign(adjusted_quantity=0.002),
        sale.assign(security="G"),
        pd.concat([sale, sale]),
    ):
        with pytest.raises(ValueError, match="unreviewed unmatched"):
            quality.unmatched_sales(bad)


def test_cost_report_cannot_hide_estimates():
    holdings = {"F": {"shares": "4", "average_price": "10"}}
    row = dict(
        security="F",
        shares=4,
        average_price=10,
        total_cost=40,
        cost_quality="UNVERIFIED",
        cost_basis="holdings_details",
    )
    assert quality.check_cost_output(holdings, [row]) == ["F"]
    with pytest.raises(ValueError, match="Incomplete"):
        quality.check_cost_output(holdings, [])
    for bad in (dict(total_cost=39), dict(cost_quality="VERIFIED"), dict(shares=3)):
        with pytest.raises(ValueError, match="inconsistent"):
            quality.check_cost_output(holdings, [{**row, **bad}])


def test_bounded_cost_discrepancy_and_anchor(monkeypatch, tmp_path):
    lot = SimpleNamespace(quantity=Decimal(4), total_cost=Decimal(40), broker=None)
    monkeypatch.setattr(lots, "load_baseline", lambda _: SimpleNamespace(lots={"F": lot}))
    monkeypatch.setattr(lots, "load_transactions", lambda _: [])
    monkeypatch.setattr(lots, "load_splits", lambda _: {})
    source = {"F": {"shares": Decimal(4), "average_price": Decimal(10)}}
    monkeypatch.setattr(lots, "load_holdings", lambda _: source)
    position = lots.Position(shares=Decimal(4), total_cost=Decimal(41), cost_quality="ESTIMATED")
    monkeypatch.setattr(
        lots,
        "reconcile_anchored",
        lambda *args: lots.ReconciliationReport(positions={"F": position}),
    )
    monkeypatch.setattr(quality, "COST_LIMITS", {"F": "1"})
    assert quality.cost_differences(tmp_path) == {"F": "1.000000"}
    position.total_cost = Decimal("41.01")
    with pytest.raises(ValueError, match="cost discrepancy"):
        quality.cost_differences(tmp_path)
    position.cost_quality = "EXACT"
    with pytest.raises(ValueError, match="AVERAGE_COST_MISMATCH"):
        quality.cost_differences(tmp_path)
    position.total_cost = Decimal(40)
    assert quality.cost_differences(tmp_path) == {}
    lot.total_cost = Decimal(41)
    with pytest.raises(ValueError, match="anchor"):
        quality.cost_differences(tmp_path)
    lot.total_cost = source["F"]["average_price"] = position.total_cost = Decimal(0)
    with pytest.raises(ValueError, match="missing cost"):
        quality.cost_differences(tmp_path)


def test_anet_broker_correction_bounds_estimated_lot_difference(monkeypatch, tmp_path):
    # Frozen at the 2026-12-31 close. The broker and estimated lots have different precision.
    shares = Decimal("1956.0234")
    average = Decimal("56.96")
    anchor = lots.BaselineLot("ANET", shares, Decimal("111415.092864"))
    estimate = lots.Position(
        shares=Decimal("1956.02341"),
        total_cost=Decimal("135114.70529146867"),
        cost_quality="ESTIMATED",
    )
    monkeypatch.setattr(lots, "load_baseline", lambda _: SimpleNamespace(lots={"ANET": anchor}))
    monkeypatch.setattr(lots, "load_transactions", lambda _: [])
    monkeypatch.setattr(lots, "load_splits", lambda _: {})
    book = {"ANET": {"shares": shares, "average_price": average}}
    monkeypatch.setattr(lots, "load_holdings", lambda _: book)
    monkeypatch.setattr(
        lots,
        "reconcile_anchored",
        lambda *args: lots.ReconciliationReport(positions={"ANET": estimate}),
    )
    assert quality.cost_differences(tmp_path) == {"ANET": "23699.611737"}
    estimate.total_cost += Decimal("0.000001")
    with pytest.raises(ValueError, match="ANET: unreviewed cost discrepancy"):
        quality.cost_differences(tmp_path)


def test_reporting_does_not_depend_on_or_mutate_callers_precision():
    from scripts.ratios import calculate_ratios as ratios

    expected = quality.cost_differences(ratios.DATA_DIR)
    rates = {"USD": 1.0}
    report = ratios.calculate_holdings(rates)
    with localcontext() as context:
        context.prec = 9
        assert quality.cost_differences(ratios.DATA_DIR) == expected
        assert ratios.calculate_holdings(rates) == report
        assert context.prec == 9
