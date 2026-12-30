import csv
import json
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict
from unittest.mock import patch

import pandas as pd

# Add project root to path so we can import scripts
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from scripts.data.backfill_portfolio_history import (  # noqa: E402
    BackfillResult,
    backfill_portfolio_history,
)
from scripts.data.fetch_forex import fetch_forex_data  # noqa: E402
from scripts.data.update_fund_data import main as update_fund_data  # noqa: E402
from scripts.pnl.extract_pnl_history import main as process_pnl_history  # noqa: E402
from scripts.pnl.update_daily_pnl import main as update_daily_pnl  # noqa: E402
from scripts.portfolio.manage_holdings import main  # noqa: E402


class TestFundScripts(unittest.TestCase):

    # Test for extract_pnl_history.py
    @patch("scripts.pnl.extract_pnl_history.pd.DataFrame.to_csv")
    @patch("scripts.pnl.extract_pnl_history.get_file_content_at_commit")
    @patch("scripts.pnl.extract_pnl_history.get_commit_history_for_file")
    def test_process_pnl_history(self, mock_get_history, mock_get_content, mock_to_csv) -> None:
        # Arrange
        mock_get_history.return_value = [(1672531200, "hash1"), (1672617600, "hash2")]
        mock_get_content.side_effect = [
            {"AAPL": {"shares": 100}},  # holdings at hash1
            {"data": [{"ticker": "AAPL", "price": 150, "currency": "USD"}]},  # fund_data at hash1
            {"rates": {"USD": 1.0}},  # forex at hash1
            {"AAPL": {"shares": 120}},  # holdings at hash2
            {"data": [{"ticker": "AAPL", "price": 155, "currency": "USD"}]},  # fund_data at hash2
            {"rates": {"USD": 1.0}},  # forex at hash2
        ]

        # Act
        process_pnl_history()

        # Assert
        self.assertEqual(mock_to_csv.call_count, 1)
        # The first argument of to_csv is the path
        path_arg = mock_to_csv.call_args[0][0]
        self.assertEqual(path_arg.name, "as_published_estimates.csv")

    # Test for fetch_forex.py
    @patch("scripts.data.fetch_forex.yf.download")
    def test_fetch_forex_data(self, mock_yf_download) -> None:
        # Mocking the yfinance download output

        # It needs to return a multiindex dataframe with "Close" level
        columns = pd.MultiIndex.from_tuples(
            [("Close", "USDCNY=X"), ("Close", "USDJPY=X"), ("Close", "USDKRW=X")]
        )
        mock_yf_download.return_value = pd.DataFrame(
            [[7.2, 145.0, 1300.0]],
            columns=columns,
            index=pd.to_datetime([pd.Timestamp.now(tz="UTC").date()]),
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "fx.json"
            with (
                patch("scripts.data.fetch_forex.FX_DATA_FILE", str(output)),
                patch("scripts.data.fetch_forex.FX_DAILY_RATES_FILE", str(Path(tmpdir) / "fx.csv")),
            ):
                assert fetch_forex_data()
            written_data = json.loads(output.read_text())

        self.assertEqual(written_data["rates"]["CNY"], 7.2)
        self.assertEqual(written_data["rates"]["JPY"], 145.0)
        self.assertEqual(written_data["rates"]["KRW"], 1300.0)

    # Test for manage_holdings.py
    @patch("scripts.portfolio.manage_holdings.record_transaction")
    @patch("scripts.portfolio.manage_holdings.save_holdings")
    @patch("scripts.portfolio.manage_holdings.load_holdings")
    def test_manage_holdings_add(
        self, mock_load_holdings, mock_save_holdings, mock_record_transaction
    ) -> None:
        # Mock the loaded holdings to be empty
        mock_load_holdings.return_value = {}

        # Mock sys.argv to simulate command line arguments for a buy command
        with patch("sys.argv", ["manage_holdings.py", "buy", "AAPL", "100", "150.0"]):
            main()

        # Assert that save_holdings was called with the correct data
        expected_holdings = {"AAPL": {"shares": Decimal("100"), "average_price": Decimal("150.0")}}
        mock_save_holdings.assert_called_once()
        # The first argument to save_holdings is the filepath, the second is the data.
        called_args, _ = mock_save_holdings.call_args
        self.assertEqual(called_args[1], expected_holdings)
        mock_record_transaction.assert_called_once()

    @patch("scripts.pnl.update_daily_pnl.from_ledger", side_effect=ValueError("missing ledger"))
    def test_update_daily_pnl_aborts_without_essential_data(self, load) -> None:
        with self.assertRaisesRegex(ValueError, "missing ledger"):
            update_daily_pnl()
        load.assert_called_once()

    def test_daily_pnl_initializes_history_from_the_ledger_without_fetching(self):
        history = pd.DataFrame(
            {"value_usd": [16000.0], "pnl_usd": [0.0], "return_usd": [0.0]},
            index=pd.DatetimeIndex(["2026-01-02"], name="date"),
        )
        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch("scripts.pnl.update_daily_pnl.DATA", Path(tmpdir)),
            patch("scripts.pnl.update_daily_pnl.from_ledger", return_value=history) as source,
        ):
            update_daily_pnl()
            source.assert_called_once_with(Path(tmpdir))
            path = Path(tmpdir) / "historical_portfolio_values.csv"
            with path.open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["date"], "2026-01-02")
            self.assertEqual(float(rows[0]["value_usd"]), 16000.0)
            self.assertEqual(float(rows[0]["pnl_usd"]), 0.0)

    def test_incomplete_holdings_input_preserves_last_quote_and_evidence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            quotes = Path(tmpdir) / "fund_data.json"
            sources = quotes.with_suffix(".sources.json")
            quotes.write_text('{"TEST":100}')
            sources.write_text('{"TEST":{"provider":"Yahoo"}}')
            with self.assertRaisesRegex(ValueError, "No holdings"):
                update_fund_data(Path(tmpdir) / "missing.json", quotes)
            self.assertEqual(json.loads(quotes.read_text()), {"TEST": 100})
            self.assertEqual(json.loads(sources.read_text())["TEST"]["provider"], "Yahoo")

    # Test for update_fund_data.py
    @patch("scripts.data.update_fund_data.get_prices")
    @patch("scripts.data.update_fund_data.get_tickers_from_holdings")
    def test_update_fund_data(self, mock_get_tickers, mock_get_prices) -> None:
        # Arrange
        with tempfile.TemporaryDirectory() as tmpdir:
            mock_holdings_path = Path(tmpdir) / "holdings.json"
            mock_output_path = Path(tmpdir) / "output.json"

            with open(mock_holdings_path, "w") as f:
                json.dump({"AAPL": {}, "GOOG": {}}, f)

            mock_get_tickers.return_value = ["AAPL", "GOOG"]

            def prices(tickers, *, sources):
                sources.update(dict.fromkeys(tickers, "Yahoo"))
                return {"AAPL": 150.0, "GOOG": 2800.0}

            mock_get_prices.side_effect = prices

            # Act
            update_fund_data(mock_holdings_path, mock_output_path)

            # Assert
            with open(mock_output_path, "r") as f:
                written_data = json.load(f)

            self.assertEqual(written_data["AAPL"], 150.0)
            self.assertEqual(written_data["GOOG"], 2800.0)

    def test_backfill_portfolio_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "historical_portfolio_values.csv"
            holdings_path = Path(tmpdir) / "holdings_details.json"

            csv_path.write_text(
                "date,value_usd,value_cny,value_jpy,value_krw\n"
                "2025-06-05,100.0,700.0,15000.0,130000.0\n",
                encoding="utf-8",
            )
            holdings_path.write_text(
                json.dumps(
                    {
                        "AAPL": {"shares": "10"},
                        "MSFT": {"shares": "5"},
                    }
                ),
                encoding="utf-8",
            )

            trading_days = [
                date(2025, 5, 30),
                date(2025, 6, 2),
                date(2025, 6, 3),
                date(2025, 6, 4),
            ]

            def fake_price_fetcher(tickers, dates) -> Dict[str, Dict[date, Decimal]]:
                self.assertEqual(list(tickers), ["AAPL", "MSFT"])
                self.assertEqual(list(dates), trading_days)
                return {
                    "AAPL": {
                        trading_days[0]: Decimal("188"),
                        trading_days[1]: Decimal("190"),
                        trading_days[2]: Decimal("191"),
                        trading_days[3]: Decimal("192"),
                    },
                    "MSFT": {
                        trading_days[0]: Decimal("295"),
                        trading_days[1]: Decimal("300"),
                        trading_days[2]: Decimal("310"),
                        trading_days[3]: Decimal("305"),
                    },
                }

            def fake_fx_fetcher(currencies, dates) -> Dict[date, Dict[str, Decimal]]:
                self.assertEqual(currencies, ["CNY", "JPY", "KRW"])
                self.assertEqual(list(dates), trading_days)
                base_rates = {
                    trading_days[0]: {
                        "CNY": Decimal("6.99"),
                        "JPY": Decimal("139"),
                        "KRW": Decimal("1348"),
                    },
                    trading_days[1]: {
                        "CNY": Decimal("7.00"),
                        "JPY": Decimal("140"),
                        "KRW": Decimal("1350"),
                    },
                    trading_days[2]: {
                        "CNY": Decimal("7.01"),
                        "JPY": Decimal("141"),
                        "KRW": Decimal("1351"),
                    },
                    trading_days[3]: {
                        "CNY": Decimal("7.02"),
                        "JPY": Decimal("142"),
                        "KRW": Decimal("1352"),
                    },
                }
                return {day: dict(base_rates[day]) for day in dates}

            result: BackfillResult = backfill_portfolio_history(
                date(2025, 6, 2),
                csv_path,
                holdings_path,
                price_fetcher=fake_price_fetcher,
                fx_fetcher=fake_fx_fetcher,
            )

            self.assertEqual(len(result.added_rows), 4)
            self.assertEqual(
                [row["date"] for row in result.added_rows], [d.isoformat() for d in trading_days]
            )

            with csv_path.open("r", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(
                [row["date"] for row in rows][:4],
                ["2025-05-30", "2025-06-02", "2025-06-03", "2025-06-04"],
            )
            self.assertEqual(rows[0]["value_usd"], "3355.0000000000")
            self.assertEqual(rows[0]["value_cny"], "23451.4500000000")
            self.assertEqual(rows[1]["value_usd"], "3400.0000000000")
            self.assertEqual(rows[1]["value_cny"], "23800.0000000000")
            self.assertEqual(rows[2]["value_usd"], "3460.0000000000")
            self.assertEqual(rows[2]["value_cny"], "24254.6000000000")

    def test_backfill_includes_start_date_when_matching_earliest(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "historical_portfolio_values.csv"
            holdings_path = Path(tmpdir) / "holdings_details.json"

            csv_path.write_text(
                "date,value_usd,value_cny,value_jpy,value_krw\n"
                "2025-06-05,100.0,700.0,15000.0,130000.0\n",
                encoding="utf-8",
            )
            holdings_path.write_text(
                json.dumps({"AAPL": {"shares": "10"}}),
                encoding="utf-8",
            )

            called = {}

            def fake_price_fetcher(tickers, dates):
                called["tickers"] = list(tickers)
                called["dates"] = list(dates)
                return {
                    "AAPL": {
                        dates[0]: Decimal("180"),
                        dates[1]: Decimal("190"),
                    }
                }

            def fake_fx_fetcher(currencies, dates):
                called["currencies"] = list(currencies)
                return {
                    dates[0]: {
                        "CNY": Decimal("6.95"),
                        "JPY": Decimal("138"),
                        "KRW": Decimal("1340"),
                        "USD": Decimal("1.0"),
                    },
                    dates[1]: {
                        "CNY": Decimal("7.00"),
                        "JPY": Decimal("140"),
                        "KRW": Decimal("1350"),
                        "USD": Decimal("1.0"),
                    },
                }

            result = backfill_portfolio_history(
                date(2025, 6, 5),
                csv_path,
                holdings_path,
                price_fetcher=fake_price_fetcher,
                fx_fetcher=fake_fx_fetcher,
            )

            self.assertEqual(len(result.trading_dates), 2)
            self.assertEqual(result.trading_dates[0], date(2025, 6, 4))
            self.assertEqual(result.trading_dates[1], date(2025, 6, 5))
            self.assertEqual(called["tickers"], ["AAPL"])
            self.assertEqual(called["dates"], [date(2025, 6, 4), date(2025, 6, 5)])
            self.assertEqual(called["currencies"], ["CNY", "JPY", "KRW"])

            with csv_path.open("r", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["date"], "2025-06-04")
            self.assertEqual(rows[0]["value_usd"], "1800.0000000000")


if __name__ == "__main__":
    unittest.main()
