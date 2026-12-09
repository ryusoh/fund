"""Tests for decision -> trade -> factor attribution & Decision ID ledger linkage."""

from __future__ import annotations

import csv
import json
import math
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import decision_attribution
from scripts.portfolio import manage_holdings


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def test_manage_holdings_decision_id_ledger_and_legacy_rejection(tmp_path: Path) -> None:
    new_ledger = tmp_path / "tx_new.csv"
    manage_holdings.record_transaction(
        "Buy",
        "ANET",
        Decimal("5"),
        Decimal("100.0"),
        new_ledger,
        decision_id="ANET:2026-12-09:BUY",
    )
    with new_ledger.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0][-1] == "Decision ID"
    assert rows[1][-1] == "ANET:2026-12-09:BUY"

    legacy_ledger = tmp_path / "tx_legacy.csv"
    _write_csv(
        legacy_ledger,
        ["Trade Date", "Order Type", "Security", "Quantity", "Executed Price"],
        [["01/05/2026", "Buy", "ANET", "1", "100"]],
    )
    with pytest.raises(ValueError, match="Decision ID"):
        manage_holdings.record_transaction(
            "Buy",
            "ANET",
            Decimal("1"),
            Decimal("100"),
            legacy_ledger,
            decision_id="ANET:2026-12-09:BUY",
        )


def test_decision_attribution_joins_splits_sizing_and_factors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root_data = tmp_path / "data"
    analysis_dir = root_data / "analysis"
    out_dir = root_data / "output"
    analysis_dir.mkdir(parents=True)
    out_dir.mkdir(parents=True)

    (root_data / "holdings_details.json").write_text("{}", encoding="utf-8")
    (root_data / "fund_data.json").write_text(
        json.dumps({"ANET": 200.0, "VT": 110.0}), encoding="utf-8"
    )
    (root_data / "historical_prices.json").write_text(
        json.dumps(
            {
                "ANET": {"2025-01-10": 100.0, "2026-06-01": 220.0, "2026-12-09": 200.0},
                "VT": {"2025-01-10": 100.0, "2026-06-01": 105.0, "2026-12-09": 110.0},
            }
        ),
        encoding="utf-8",
    )
    _write_csv(
        root_data / "split_history.csv",
        ["Symbol", "Split Date", "Split Ratio", "Split Multiplier", "Notes"],
        [["ANET", "2025-06-01", "2:1", "2.0", "2-for-1"]],
    )
    # Fill 1: pre-split Buy at $200 (-> $100 post-split) with explicit decision_id -> +100% vs VT +10%
    # Fill 2: Sell near TRIM journal entry (+/-14d) at $220 -> avoided -9.1% vs VT -4.8%
    # Fill 3: unlinked Buy at $190 -> +5.3%
    _write_csv(
        root_data / "transactions.csv",
        ["Trade Date", "Order Type", "Security", "Quantity", "Executed Price", "Decision ID"],
        [
            ["01/10/2025", "Buy", "ANET", "10", "200.0", "anet-dec-1"],
            ["06/03/2026", "Sell", "ANET", "2", "220.0", ""],
            ["11/01/2026", "Buy", "ANET", "1", "190.0", ""],
        ],
    )
    (analysis_dir / "ANET.json").write_text(
        json.dumps(
            {
                "symbol": "ANET",
                "decision_journal": [
                    {
                        "date": "2025-01-08",
                        "action": "BUY",
                        "decision_id": "anet-dec-1",
                        "situation": "Initiate",
                    },
                    {
                        "date": "2026-06-01",
                        "action": "TRIM",
                        "situation": "Trim over cap",
                    },
                    {
                        "date": "2026-09-01",
                        "action": "HOLD",
                        "situation": "Intentional CAP_BREACH override",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    (analysis_dir / "ANET.history.json").write_text(
        json.dumps(
            {
                "prices": [
                    {"d": "2026-06-01", "c": 220.0},
                    {"d": "2026-09-01", "c": 180.0},
                    {"d": "2026-12-09", "c": 200.0},
                ]
            }
        ),
        encoding="utf-8",
    )

    # Synthetic monthly performance + linearly independent factor cache for offline FKP context.
    perf_rows: list[dict[str, Any]] = []
    factor_lines = ["month,MKT,SMB,HML,RMW,CMA,RF,UMD,BAB,QMJ"]
    for idx in range(18):
        year = 2025 + idx // 12
        month = (idx % 12) + 1
        val = round(1.0 * (1.015 ** (idx + 1)), 6)
        perf_rows.append({"date": f"{year}-{month:02d}-28", "value": val})
        mkt = round(0.015 * math.sin(idx * 1.1 + 0.1), 5)
        smb = round(0.008 * math.cos(idx * 1.7 + 0.3), 5)
        hml = round(0.009 * math.sin(idx * 2.3 + 0.5), 5)
        rmw = round(0.007 * math.cos(idx * 2.7 + 0.2), 5)
        cma = round(0.006 * math.sin(idx * 3.1 + 0.9), 5)
        umd = round(0.011 * math.cos(idx * 2.9 + 0.7), 5)
        bab = round(0.007 * math.sin(idx * 3.7 + 1.1), 5)
        qmj = round(0.006 * math.cos(idx * 4.3 + 1.3), 5)
        factor_lines.append(
            f"{year}-{month:02d},{mkt},{smb},{hml},{rmw},{cma},0.003,{umd},{bab},{qmj}"
        )
    perf_path = out_dir / "performance_series.json"
    perf_path.write_text(json.dumps({"^LZ": perf_rows}), encoding="utf-8")
    factors_csv = tmp_path / "factors_usa.csv"
    factors_csv.write_text("\n".join(factor_lines) + "\n", encoding="utf-8")

    rc = decision_attribution.main(
        [
            "--ticker",
            "ANET",
            "--data-dir",
            str(analysis_dir),
            "--root-data-dir",
            str(root_data),
            "--factors-csv",
            str(factors_csv),
            "--perf-path",
            str(perf_path),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["byMatchMode"]["explicit"]["count"] == 1
    assert payload["byMatchMode"]["date_window"]["count"] == 1
    assert payload["byMatchMode"]["unlinked"]["count"] == 1
    assert payload["fills"][0]["adjustedPrice"] == pytest.approx(100.0, abs=1e-4)
    assert payload["fills"][0]["excessReturnVsVt"] == pytest.approx(0.90, abs=1e-4)
    assert payload["sizingDiscipline"]["trimOrExitCount"] == 1
    assert payload["sizingDiscipline"]["capOverrideCount"] == 1
    assert payload["factorContext"]["model"] == "Buffett-6 (FKP)"

    text = decision_attribution.format_decision_attribution(payload)
    assert "Decision -> Trade -> Factor Attribution" in text
    assert "$" not in text  # privacy invariant


def test_live_repo_decision_attribution_smoke(capsys: pytest.CaptureFixture[str]) -> None:
    rc = decision_attribution.main(["--factors-csv", "/nonexistent/factors.csv"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Decision -> Trade -> Factor Attribution" in out
    assert "$" not in out


def test_decision_attribution_edge_helpers(tmp_path: Path) -> None:
    assert decision_attribution._parse_split_ratio({"Split Ratio": "3:1"}) == 3.0
    assert decision_attribution._parse_split_ratio({"Split Ratio": "bad"}) is None
    assert decision_attribution._parse_date("") is None
    assert decision_attribution._parse_date("not-a-date") is None
    assert decision_attribution._load_json_dict(tmp_path / "missing.json") == {}
    assert decision_attribution._finite_float(True) is None
    assert decision_attribution._finite_float(float("nan")) is None
    assert decision_attribution.load_splits_map(tmp_path / "missing.csv") == {}
    assert (
        decision_attribution.load_transactions_for_attribution(
            tmp_path / "missing.csv", {}, tracked_symbols={"ANET"}
        )
        == []
    )
    assert decision_attribution._summarize_fill_group([])["scoredCount"] == 0
