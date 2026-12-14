"""Tests for ledger recording, stable lot ids, and sell lot allocation."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest

from scripts.portfolio import manage_holdings as mh
from scripts.portfolio import reconcile_holdings as reconcile

BASE_HEADER = ["Trade Date", "Order Type", "Security", "Quantity", "Executed Price"]
FULL_HEADER = BASE_HEADER + ["Fee", "Cashflow Type", "Lot ID", "Lot Allocations"]


def _read_rows(path: Path) -> list:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def _ledger(path: Path, rows: list) -> None:
    lines = [",".join(row) if isinstance(row, (list, tuple)) else row for row in rows]
    path.write_text(
        ",".join(BASE_HEADER) + "\n" + "".join(line + "\n" for line in lines),
        encoding="utf-8",
    )


def _splits(path: Path) -> None:
    path.write_text("Symbol,Split Date,Split Ratio\n", encoding="utf-8")


def _holdings(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


class TestRecordTransaction:
    def test_new_file_writes_legacy_header_without_optional_values(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        mh.record_transaction("Buy", "AAPL", Decimal("2"), Decimal("10"), ledger)

        rows = _read_rows(ledger)
        assert rows[0] == BASE_HEADER
        assert len(rows[1]) == 5

    def test_new_file_writes_extended_header_when_optional_values_present(
        self, tmp_path: Path
    ) -> None:
        ledger = tmp_path / "transactions.csv"
        mh.record_transaction(
            "Buy",
            "AAPL",
            Decimal("2"),
            Decimal("10"),
            ledger,
            fee="2.5",
            cashflow_type="External",
            lot_id="lot_abc",
        )

        rows = _read_rows(ledger)
        assert rows[0] == FULL_HEADER
        assert rows[1][5:] == ["2.5", "External", "lot_abc", ""]

    def test_legacy_five_column_file_rejects_optional_values(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        _ledger(ledger, [["01/01/2026", "Buy", "AAPL", "2", "10"]])

        with pytest.raises(ValueError, match="legacy five-column"):
            mh.record_transaction("Buy", "AAPL", Decimal("2"), Decimal("10"), ledger, fee="1")

    def test_legacy_file_appends_plain_row_without_optional_values(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        _ledger(ledger, [["01/01/2026", "Buy", "AAPL", "2", "10"]])

        mh.record_transaction("Buy", "AAPL", Decimal("3"), Decimal("11"), ledger)

        rows = _read_rows(ledger)
        assert rows[0] == BASE_HEADER
        assert len(rows[2]) == 5

    def test_extended_file_fills_missing_optionals_with_blank(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        ledger.write_text(
            ",".join(FULL_HEADER) + "\n01/01/2026,Buy,AAPL,2,10,,,lot_abc,\n",
            encoding="utf-8",
        )

        mh.record_transaction("Sell", "AAPL", Decimal("1"), Decimal("12"), ledger)

        rows = _read_rows(ledger)
        assert rows[2][5:] == ["", "", "", ""]

    def test_negative_fee_and_invalid_cashflow_type_rejected(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        with pytest.raises(ValueError, match="non-negative"):
            mh.record_transaction("Buy", "AAPL", Decimal("1"), Decimal("10"), ledger, fee="-1")
        with pytest.raises(ValueError, match="External"):
            mh.record_transaction(
                "Buy", "AAPL", Decimal("1"), Decimal("10"), ledger, cashflow_type="Transfer"
            )


class TestGenerateLotId:
    def test_occurrence_counts_identical_rows(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        first = mh.generate_lot_id(ledger, "AAPL", Decimal("2"), Decimal("10"))
        mh.record_transaction("Buy", "AAPL", Decimal("2"), Decimal("10"), ledger)

        second = mh.generate_lot_id(ledger, "AAPL", Decimal("2"), Decimal("10"))
        mh.record_transaction("Buy", "AAPL", Decimal("2"), Decimal("10"), ledger)

        third = mh.generate_lot_id(ledger, "AAPL", Decimal("2"), Decimal("11"))

        assert first != second
        assert second != third
        assert all(lot_id.startswith("lot_") for lot_id in (first, second, third))

    def test_generated_id_matches_replay(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        lot_id = mh.generate_lot_id(ledger, "AAPL", Decimal("2"), Decimal("10"))
        mh.record_transaction("Buy", "AAPL", Decimal("2"), Decimal("10"), ledger)

        transactions = reconcile.load_transactions(ledger)
        replayed = reconcile.replay_report(transactions, {})

        assert replayed.positions["AAPL"].lots[lot_id].quantity == Decimal("2")
        assert transactions[0].trade_date.isoformat() == mh.datetime.now().strftime("%Y-%m-%d")


class TestParseAllocationSelection:
    def _candidates(self) -> list:
        return [
            reconcile.OpenLot(lot_id="lot_a", quantity=Decimal("10"), total_cost=Decimal("100")),
            reconcile.OpenLot(lot_id="lot_b", quantity=Decimal("5"), total_cost=Decimal("150")),
        ]

    def test_index_based_selection(self) -> None:
        allocations = mh.parse_allocation_selection("1:7;2:3", self._candidates(), Decimal("10"))
        assert allocations == {"lot_a": Decimal("7"), "lot_b": Decimal("3")}

    def test_lot_id_based_selection(self) -> None:
        allocations = mh.parse_allocation_selection("lot_a:10", self._candidates(), Decimal("10"))
        assert allocations == {"lot_a": Decimal("10")}

    def test_sum_must_equal_shares_sold(self) -> None:
        with pytest.raises(ValueError, match="sum to"):
            mh.parse_allocation_selection("1:7", self._candidates(), Decimal("10"))

    def test_oversell_and_unknown_lot_rejected(self) -> None:
        with pytest.raises(ValueError, match="exceeds"):
            mh.parse_allocation_selection("1:11", self._candidates(), Decimal("11"))
        with pytest.raises(ValueError, match="Unknown lot"):
            mh.parse_allocation_selection("lot_x:5;1:5", self._candidates(), Decimal("10"))


class TestPromptForAllocations:
    def _candidates(self) -> list:
        return [
            reconcile.OpenLot(lot_id="lot_a", quantity=Decimal("10"), total_cost=Decimal("100")),
        ]

    def test_aggregate_fallback_keyword(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
    ) -> None:
        monkeypatch.setattr("builtins.input", lambda prompt="": "a")
        assert mh.prompt_for_allocations("XYZ", Decimal("5"), self._candidates()) == {}

    def test_eof_aborts(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def raise_eof(prompt: str = "") -> str:
            raise EOFError

        monkeypatch.setattr("builtins.input", raise_eof)
        assert mh.prompt_for_allocations("XYZ", Decimal("5"), self._candidates()) is None

    def test_invalid_input_retries(self, monkeypatch: pytest.MonkeyPatch) -> None:
        answers = iter(["1:99", "1:5"])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
        assert mh.prompt_for_allocations("XYZ", Decimal("5"), self._candidates()) == {
            "lot_a": Decimal("5")
        }


class FakeStdin:
    def isatty(self) -> bool:
        return True


class TestResolveSellAllocations:
    def test_no_candidates_falls_back_to_aggregate(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _ledger(ledger, [])
        _splits(splits)

        assert mh.resolve_sell_allocations("XYZ", Decimal("5"), None, ledger, splits) == {}

    def test_non_tty_without_allocations_warns_and_falls_back(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _ledger(ledger, ["01/01/2026,Buy,XYZ,10,100"])
        _splits(splits)

        assert mh.resolve_sell_allocations("XYZ", Decimal("5"), None, ledger, splits) == {}

    def test_invalid_allocations_arg_aborts(self, tmp_path: Path) -> None:
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _ledger(ledger, ["01/01/2026,Buy,XYZ,10,100"])
        _splits(splits)

        assert mh.resolve_sell_allocations("XYZ", Decimal("5"), "1:99", ledger, splits) is None

    def test_tty_prompts_for_candidates(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _ledger(ledger, ["01/01/2026,Buy,XYZ,10,100"])
        _splits(splits)
        monkeypatch.setattr(mh.sys, "stdin", FakeStdin())
        monkeypatch.setattr("builtins.input", lambda prompt="": "1:5")

        allocations = mh.resolve_sell_allocations("XYZ", Decimal("5"), None, ledger, splits)
        assert allocations is not None
        assert len(allocations) == 1


class TestMainIntegration:
    def _write_ledger_full(self, path: Path, rows: list) -> None:
        path.write_text(
            ",".join(FULL_HEADER) + "\n" + "".join(",".join(row) + "\n" for row in rows),
            encoding="utf-8",
        )

    def test_buy_persists_generated_lot_id_on_extended_ledger(self, tmp_path: Path) -> None:
        holdings = tmp_path / "holdings.json"
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _splits(splits)
        _holdings(holdings, {})

        mh.main(
            [
                "--file",
                str(holdings),
                "--transactions",
                str(ledger),
                "--splits",
                str(splits),
                "buy",
                "XYZ",
                "5",
                "100",
            ]
        )

        rows = _read_rows(ledger)
        assert rows[0] == FULL_HEADER
        assert rows[1][2] == "XYZ"
        assert rows[1][7].startswith("lot_")
        assert json.loads(holdings.read_text(encoding="utf-8"))["XYZ"]["shares"] == "5"

    def test_sell_with_allocations_records_lot_allocations(self, tmp_path: Path) -> None:
        holdings = tmp_path / "holdings.json"
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _splits(splits)
        _holdings(holdings, {"XYZ": {"shares": "10", "average_price": "100"}})
        self._write_ledger_full(
            ledger, [["01/01/2026", "Buy", "XYZ", "10", "100", "", "", "lot_a", ""]]
        )

        mh.main(
            [
                "--file",
                str(holdings),
                "--transactions",
                str(ledger),
                "--splits",
                str(splits),
                "sell",
                "XYZ",
                "4",
                "120",
                "--allocations",
                "lot_a:4",
                "--fee",
                "1",
            ]
        )

        rows = _read_rows(ledger)
        assert rows[2][5:] == ["1", "", "", "lot_a:4"]
        assert json.loads(holdings.read_text(encoding="utf-8"))["XYZ"]["shares"] == "6"

    def test_sell_aborts_when_allocations_invalid(self, tmp_path: Path) -> None:
        holdings = tmp_path / "holdings.json"
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _splits(splits)
        _holdings(holdings, {"XYZ": {"shares": "10", "average_price": "100"}})
        self._write_ledger_full(
            ledger, [["01/01/2026", "Buy", "XYZ", "10", "100", "", "", "lot_a", ""]]
        )

        mh.main(
            [
                "--file",
                str(holdings),
                "--transactions",
                str(ledger),
                "--splits",
                str(splits),
                "sell",
                "XYZ",
                "4",
                "120",
                "--allocations",
                "lot_a:99",
            ]
        )

        assert len(_read_rows(ledger)) == 2
        assert json.loads(holdings.read_text(encoding="utf-8"))["XYZ"]["shares"] == "10"

    def test_buy_new_ticker_prints_next_steps_reminder(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        holdings = tmp_path / "holdings.json"
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _splits(splits)
        _holdings(holdings, {})

        mh.main(
            [
                "--file",
                str(holdings),
                "--transactions",
                str(ledger),
                "--splits",
                str(splits),
                "buy",
                "NEWCO",
                "10",
                "50",
            ]
        )

        out = capsys.readouterr().out
        assert "update_fund_data" in out
        assert "scenario_checkpoints" in out
        assert "TICKER_TO_LOGO_MAP" in out
        assert "create-baseline" in out

    def test_buy_existing_ticker_no_reminder(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        holdings = tmp_path / "holdings.json"
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _splits(splits)
        _holdings(holdings, {"XYZ": {"shares": "5", "average_price": "100"}})

        mh.main(
            [
                "--file",
                str(holdings),
                "--transactions",
                str(ledger),
                "--splits",
                str(splits),
                "buy",
                "XYZ",
                "5",
                "110",
            ]
        )

        out = capsys.readouterr().out
        assert "update_fund_data" not in out


class TestPostBuyInitiation:
    def test_remove_from_watchlist_removes_case_insensitively(self, tmp_path: Path) -> None:
        watchlist = tmp_path / "watchlist.json"
        watchlist.write_text(json.dumps({"tickers": ["AEHR", "CLS", "NVDA"]}), encoding="utf-8")

        assert mh.remove_from_watchlist("nvda", watchlist) is True
        assert json.loads(watchlist.read_text(encoding="utf-8")) == {"tickers": ["AEHR", "CLS"]}
        assert mh.remove_from_watchlist("NVDA", watchlist) is False

    def test_graduate_new_holding_runs_all_steps_when_analysis_config_exists(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        analysis_dir = tmp_path / "analysis"
        analysis_dir.mkdir()
        watchlist = analysis_dir / "watchlist.json"
        watchlist.write_text(json.dumps({"tickers": ["AEHR", "CLS"]}), encoding="utf-8")
        (analysis_dir / "CLS.json").write_text(
            json.dumps({"position": {"constraints": {"maxWeight": 0.05}}}),
            encoding="utf-8",
        )
        risk_policy = analysis_dir / "risk_policy.json"
        risk_policy.write_text(
            json.dumps({"thematicClusters": [{"id": "ai_capex", "tickers": ["ANET"]}]}),
            encoding="utf-8",
        )
        logos_dir = tmp_path / "logos"
        logos_dir.mkdir()
        js_config = tmp_path / "config.js"
        js_config.write_text("export const TICKER_TO_LOGO_MAP = {};\n", encoding="utf-8")

        recorded: list[list[str]] = []

        def fake_runner(args: list[str]) -> bool:
            recorded.append(args)
            return True

        summary = mh.graduate_new_holding(
            "cls",
            watchlist_path=watchlist,
            analysis_dir=analysis_dir,
            risk_policy_path=risk_policy,
            logos_dir=logos_dir,
            js_config_path=js_config,
            step_runner=fake_runner,
        )

        assert summary["watchlist_removed"] is True
        assert summary["failed_steps"] == []
        assert recorded == [
            ["scripts.data.update_fund_data"],
            ["scripts.portfolio.reconcile_holdings", "--create-baseline"],
            ["scripts.analysis.sync_configs", "--ticker", "CLS"],
            ["scripts.analysis.scenario_checkpoints", "--ticker", "CLS", "--apply"],
            ["scripts.analysis.risk_alerts", "--write"],
        ]
        assert json.loads(watchlist.read_text(encoding="utf-8")) == {"tickers": ["AEHR"]}
        followups = summary["followups"]
        assert isinstance(followups, list)
        assert any("assets/logos/cls.png" in note for note in followups)
        assert any("TICKER_TO_LOGO_MAP.CLS" in note for note in followups)
        assert any("probation_watchlist" in note for note in followups)
        assert any("thematicClusters" in note for note in followups)
        assert any("/initiate-position CLS" in note for note in followups)

        out = capsys.readouterr().out
        assert "Post-initiation summary for CLS" in out

    def test_buy_with_init_flag_invokes_graduate_new_holding(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        holdings = tmp_path / "holdings.json"
        ledger = tmp_path / "transactions.csv"
        splits = tmp_path / "splits.csv"
        _splits(splits)
        _holdings(holdings, {})

        called: list[str] = []

        def fake_graduate(ticker: str) -> dict[str, object]:
            called.append(ticker)
            return {"ticker": ticker}

        monkeypatch.setattr(mh, "graduate_new_holding", fake_graduate)

        mh.main(
            [
                "--file",
                str(holdings),
                "--transactions",
                str(ledger),
                "--splits",
                str(splits),
                "buy",
                "CLS",
                "10",
                "50",
                "--init",
            ]
        )

        assert called == ["CLS"]
