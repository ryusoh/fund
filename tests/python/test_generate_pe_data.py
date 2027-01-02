import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, mock_open, patch

import pandas as pd

from scripts.figures.generate_pe_data import (
    _build_etf_pe_series,
    _fetch_fallback_trailing_pe,
    _update_benchmark_history,
    fetch_etf_pe,
)

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from scripts.figures.generate_pe_data import (  # noqa: E402
    ETF_TICKERS,
    EXEMPT_TICKERS,
    build_point_in_time_eps_series,
    calculate_harmonic_pe,
    fetch_stock_eps_data,
    is_etf,
    write_pe_outputs,
    yf_symbol,
)


class TestGeneratePEData(unittest.TestCase):
    def test_build_point_in_time_eps_series(self) -> None:
        """Step function: each date uses the latest anchor on/before it."""
        dates = pd.date_range(start="2023-01-01", end="2023-01-05")

        stock_data: Dict[str, Any] = {
            "points": [
                {"date": pd.Timestamp("2023-01-01"), "eps": 1.0},
                {"date": pd.Timestamp("2023-01-05"), "eps": 5.0},
            ],
            "current_ttm": None,
            "currency": "USD",
        }

        series = build_point_in_time_eps_series(stock_data, dates)

        self.assertAlmostEqual(series["2023-01-01"], 1.0)
        self.assertAlmostEqual(series["2023-01-05"], 5.0)
        # Point-in-time: no interpolation toward the future anchor.
        self.assertAlmostEqual(series["2023-01-02"], 1.0)
        self.assertAlmostEqual(series["2023-01-04"], 1.0)

    def test_build_point_in_time_eps_series_history_is_stable(self) -> None:
        """Regression: a new earnings anchor must not rewrite past dates.

        The old time-interpolation blended each date toward the NEXT anchor,
        so every earnings report shifted the trailing year of the PE curve
        retroactively. With the step function, past values are frozen.
        """
        dates = pd.date_range(start="2023-01-01", end="2023-06-01")
        base: Dict[str, Any] = {
            "points": [{"date": pd.Timestamp("2023-01-01"), "eps": 1.0}],
            "current_ttm": None,
            "currency": "USD",
        }
        before = build_point_in_time_eps_series(base, dates)

        with_report: Dict[str, Any] = {
            "points": [
                {"date": pd.Timestamp("2023-01-01"), "eps": 1.0},
                {"date": pd.Timestamp("2023-04-01"), "eps": 10.0},
            ],
            "current_ttm": None,
            "currency": "USD",
        }
        after = build_point_in_time_eps_series(with_report, dates)

        # Every date before the new report is unchanged...
        before_report = before.index <= pd.Timestamp("2023-03-31")
        pd.testing.assert_series_equal(before[before_report], after[before_report])
        # ...and the step takes effect only from the report date onward.
        self.assertAlmostEqual(after["2023-03-31"], 1.0)
        self.assertAlmostEqual(after["2023-04-01"], 10.0)

    def test_build_point_in_time_eps_series_no_bfill(self) -> None:
        """Dates before the first anchor have no knowable EPS (NaN), not a
        future value back-filled into the past."""
        dates = pd.date_range(start="2023-01-01", end="2023-01-03")
        stock_data: Dict[str, Any] = {
            "points": [{"date": pd.Timestamp("2023-01-03"), "eps": 2.0}],
            "current_ttm": None,
            "currency": "USD",
        }
        series = build_point_in_time_eps_series(stock_data, dates)
        self.assertTrue(pd.isna(series["2023-01-01"]))
        self.assertAlmostEqual(series["2023-01-03"], 2.0)

    def test_calculate_harmonic_pe_basic(self) -> None:
        """Test basic weighted harmonic mean calculation."""
        mv_map = {"A": 100.0, "B": 100.0}
        pe_map = {"A": 10.0, "B": 20.0}
        pe = calculate_harmonic_pe(mv_map, pe_map)
        self.assertIsNotNone(pe)
        assert pe is not None
        # Weighted Yield = 0.5/10 + 0.5/20 = 0.05 + 0.025 = 0.075. PE = 1/0.075 = 13.33
        self.assertAlmostEqual(pe, 13.3333, places=4)

    def test_calculate_harmonic_pe_outlier(self) -> None:
        """Test robustness against near-zero earnings (high PE)."""
        mv_map = {"A": 100.0, "B": 100.0}
        pe_map = {"A": 20.0, "B": 8000.0}
        pe = calculate_harmonic_pe(mv_map, pe_map)
        self.assertIsNotNone(pe)
        assert pe is not None
        self.assertLess(pe, 50.0)

    def test_exempt_tickers_presence(self) -> None:
        """Verify that known non-equity assets are in the exempt list."""
        self.assertIn("SH", EXEMPT_TICKERS)
        self.assertIn("PSQ", EXEMPT_TICKERS)
        self.assertIn("GLD", EXEMPT_TICKERS)
        self.assertIn("SJB", EXEMPT_TICKERS)
        # FNSFX, BNDW, BOXX are ETFs with manual PE curves, NOT exempt
        self.assertNotIn("FNSFX", EXEMPT_TICKERS)

    def test_yf_symbol_aliases(self) -> None:
        """Test that yf_symbol correctly maps ticker aliases."""
        self.assertEqual(yf_symbol("BRKB"), "BRK-B")
        self.assertEqual(yf_symbol("BRK.B"), "BRK-B")
        self.assertEqual(yf_symbol("BRK/B"), "BRK-B")
        self.assertEqual(yf_symbol("BFB"), "BF-B")
        # Non-aliased tickers should pass through unchanged
        self.assertEqual(yf_symbol("AAPL"), "AAPL")
        self.assertEqual(yf_symbol("MSFT"), "MSFT")
        self.assertEqual(yf_symbol("ANET"), "ANET")

    def test_is_etf(self) -> None:
        """Test ETF classification logic."""
        # Known ETFs
        self.assertTrue(is_etf("SOXX"))
        self.assertTrue(is_etf("QQQ"))
        self.assertTrue(is_etf("SPY"))
        self.assertTrue(is_etf("SCHD"))
        self.assertTrue(is_etf("SOXL"))
        # Mutual funds ending in X with >4 chars
        self.assertTrue(is_etf("FSKAX"))
        self.assertTrue(is_etf("VTSAX"))
        # Stocks should NOT be classified as ETFs
        self.assertFalse(is_etf("AAPL"))
        self.assertFalse(is_etf("ANET"))
        self.assertFalse(is_etf("NVDA"))
        self.assertFalse(is_etf("GOOG"))
        self.assertFalse(is_etf("BRKB"))

    def test_etf_tickers_contains_soxx(self) -> None:
        """Verify SOXX is in the ETF list."""
        self.assertIn("SOXX", ETF_TICKERS)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    @patch("scripts.figures.generate_pe_data.get_fx_history")
    @patch("scripts.figures.generate_pe_data.load_eps_cache")
    @patch("scripts.figures.generate_pe_data.load_manual_patch")
    @patch("scripts.figures.generate_pe_data.save_eps_cache")
    def test_fetch_eps_currency_conversion(
        self, mock_save, mock_patch, mock_cache, mock_fx, mock_ticker
    ) -> None:
        """Test that EPS is converted when Financial Currency != Price Currency."""
        # Setup Mocks
        mock_cache.return_value = {}
        mock_patch.return_value = {}  # No manual patch

        # Mock Stock: BABA (Price in USD, Financials in CNY)
        mock_stock = MagicMock()
        mock_stock.info = {"currency": "USD", "financialCurrency": "CNY", "trailingEps": 5.0}
        mock_stock.splits = pd.Series(dtype=float)

        # Mock Financials (income_stmt)
        # 2023 EPS = 10.0 CNY
        dates = pd.to_datetime(["2023-12-31"])
        mock_financials = pd.DataFrame({"2023-12-31": [10.0]}, index=["Basic EPS"])
        mock_stock.income_stmt = mock_financials
        mock_stock.quarterly_income_stmt = pd.DataFrame()
        mock_stock.get_earnings_dates.return_value = pd.DataFrame()

        mock_ticker.return_value = mock_stock

        # Mock FX: CNYUSD=X -> Rate 0.15
        mock_fx_series = pd.Series([0.15], index=dates)
        mock_fx.return_value = mock_fx_series

        # Execute
        results = fetch_stock_eps_data(["BABA"])

        # Verify
        baba = results["BABA"]
        self.assertEqual(baba["currency"], "USD")
        self.assertEqual(len(baba["points"]), 1)

        point = baba["points"][0]
        # Expected: 10.0 CNY * 0.15 = 1.5 USD
        self.assertAlmostEqual(point["eps"], 1.5)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    @patch("scripts.figures.generate_pe_data.load_eps_cache")
    @patch("scripts.figures.generate_pe_data.load_manual_patch")
    @patch("scripts.figures.generate_pe_data.save_eps_cache")
    def test_fetch_eps_annual_anchor_skipped_when_quarterly_coverage(
        self, mock_save, mock_patch, mock_cache, mock_ticker
    ) -> None:
        """Regression (BRKB PE cliffs): an annual income_stmt anchor whose fiscal
        year is covered by >=4 quarterly reports must be skipped. Berkshire's
        GAAP annual EPS includes unrealized investment gains (44.27 for FY2023
        vs ~17 reported TTM), so the FY-end anchor contradicted the quarterly
        series and produced single-day ~10% portfolio-PE cliffs at FY-end and
        at the Q4 report date. Annual anchors remain as fallback for years the
        quarterly reports don't reach."""
        mock_cache.return_value = {}
        mock_patch.return_value = {}

        mock_stock = MagicMock()
        mock_stock.info = {"currency": "USD", "trailingEps": 5.0}
        mock_stock.splits = pd.Series(dtype=float)
        # Annual GAAP EPS: FY2023 wildly inconsistent (investment gains),
        # FY2010 beyond the quarterly window (fallback must keep it).
        mock_stock.income_stmt = pd.DataFrame(
            {"2010-12-31": [3.0], "2023-12-31": [44.27]}, index=["Basic EPS"]
        )
        mock_stock.quarterly_income_stmt = pd.DataFrame()
        # 8 quarters of reported EPS (~4/quarter → TTM 16), true report dates.
        q_dates = pd.to_datetime(
            [
                "2022-02-26",
                "2022-05-07",
                "2022-08-06",
                "2022-11-05",
                "2023-02-25",
                "2023-05-06",
                "2023-08-05",
                "2023-11-04",
            ]
        )
        mock_stock.get_earnings_dates.return_value = pd.DataFrame(
            {"Reported EPS": [4.0] * 8}, index=q_dates
        )
        mock_ticker.return_value = mock_stock

        results = fetch_stock_eps_data(["BRKB"])
        points = {p["date"].strftime("%Y-%m-%d"): p["eps"] for p in results["BRKB"]["points"]}

        # Inconsistent FY2023 anchor dropped — quarterly TTM series wins.
        self.assertNotIn("2023-12-31", points)
        self.assertAlmostEqual(points["2023-11-04"], 16.0)
        # Deep-history annual anchor (no quarterly coverage) kept as fallback.
        self.assertAlmostEqual(points["2010-12-31"], 3.0)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    @patch("scripts.figures.generate_pe_data.load_eps_cache")
    @patch("scripts.figures.generate_pe_data.load_manual_patch")
    @patch("scripts.figures.generate_pe_data.save_eps_cache")
    def test_fetch_eps_earnings_dates_divergence_prefers_gaap_quarterly(
        self, mock_save, mock_patch, mock_cache, mock_ticker
    ) -> None:
        """Regression (GOOG 2026-09-29): Yahoo's earnings-dates feed served
        adjusted EPS for Q1/Q2 2026 (2.76/2.85 — excluding the unrealized
        investment gains that dominate GAAP EPS 5.11/9.11) while the quarterly
        income statement stayed GAAP. The report-date anchors sort after the
        quarter-end anchors, so the step function adopted the adjusted TTM
        (11.30 instead of 19.91) and restated ~2 quarters of GOOG's PE curve
        from ~17 to ~30. A divergent earnings-dates TTM must yield to the GAAP
        quarterly-statement TTM for the same quarter."""
        mock_cache.return_value = {}
        mock_patch.return_value = {}

        mock_stock = MagicMock()
        mock_stock.info = {"currency": "USD", "trailingEps": 19.94}
        mock_stock.splits = pd.Series(dtype=float)
        mock_stock.income_stmt = pd.DataFrame()  # no annual → no calibration interference
        q_ends = ["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"]
        q_eps = [2.31, 2.87, 2.82, 5.11, 9.11]  # GAAP quarterly
        mock_stock.quarterly_income_stmt = pd.DataFrame(
            {d: [v] for d, v in zip(q_ends, q_eps, strict=True)}, index=["Basic EPS"]
        )
        ed_dates = ["2025-07-23", "2025-10-29", "2026-02-04", "2026-04-29", "2026-07-22"]
        ed_eps = [2.31, 2.87, 2.82, 2.76, 2.85]  # last two: adjusted, not GAAP
        mock_stock.get_earnings_dates.return_value = pd.DataFrame(
            {"Reported EPS": ed_eps}, index=pd.to_datetime(ed_dates)
        )
        mock_ticker.return_value = mock_stock

        results = fetch_stock_eps_data(["GOOG"])
        points = {p["date"].strftime("%Y-%m-%d"): p["eps"] for p in results["GOOG"]["points"]}

        # Raw earnings-dates TTM would be 10.76 / 11.30; both diverge >10% from
        # the GAAP quarterly TTM and must be replaced by it.
        self.assertAlmostEqual(points["2026-04-29"], 2.31 + 2.87 + 2.82 + 5.11)
        self.assertAlmostEqual(points["2026-07-22"], 2.87 + 2.82 + 5.11 + 9.11)

    def test_reconcile_ttm_with_quarterly(self) -> None:
        from scripts.figures.generate_pe_data import reconcile_ttm_with_quarterly

        qmap = {pd.Timestamp("2026-06-30"): 20.0}
        # Within tolerance (diluted-vs-basic noise) → keep the earnings-dates value.
        self.assertEqual(
            reconcile_ttm_with_quarterly("X", pd.Timestamp("2026-07-22"), 19.0, qmap), 19.0
        )
        # No quarterly-statement coverage for the quarter → keep, never crash.
        self.assertEqual(
            reconcile_ttm_with_quarterly("X", pd.Timestamp("2020-07-22"), 19.0, qmap), 19.0
        )
        self.assertEqual(
            reconcile_ttm_with_quarterly("X", pd.Timestamp("2026-07-22"), 19.0, {}), 19.0
        )
        # Past the divergence threshold → the GAAP quarterly-statement TTM wins.
        self.assertEqual(
            reconcile_ttm_with_quarterly("X", pd.Timestamp("2026-07-22"), 11.3, qmap), 20.0
        )

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    @patch("scripts.figures.generate_pe_data.load_eps_cache")
    @patch("scripts.figures.generate_pe_data.load_manual_patch")
    @patch("scripts.figures.generate_pe_data.save_eps_cache")
    def test_fetch_eps_manual_patch(self, mock_save, mock_patch, mock_cache, mock_ticker) -> None:
        """Test that manual patch overrides/augments fetched data."""
        # Setup Mocks
        mock_cache.return_value = {}

        # Patch contains a fix for 2020
        mock_patch.return_value = {"TEST": {"2020-12-31": 9.99}}

        # Mock Stock returns NO data (empty financials)
        mock_stock = MagicMock()
        mock_stock.info = {"currency": "USD"}
        mock_stock.income_stmt = pd.DataFrame()
        mock_stock.quarterly_income_stmt = pd.DataFrame()
        mock_stock.splits = pd.Series(dtype=float)
        mock_stock.get_earnings_dates.return_value = pd.DataFrame()
        mock_ticker.return_value = mock_stock

        # Execute
        results = fetch_stock_eps_data(["TEST"])

        # Verify
        data = results["TEST"]
        self.assertEqual(len(data["points"]), 1)
        self.assertEqual(data["points"][0]["eps"], 9.99)
        self.assertEqual(data["points"][0]["date"], pd.Timestamp("2020-12-31"))

    @patch("scripts.figures.generate_pe_data.requests.get")
    @patch.dict("os.environ", {"SCRAPER_API_KEY": "test_key"})
    def test_scrape_wsj_forward_pe_https(self, mock_get) -> None:
        """Test that scrape_wsj_forward_pe uses HTTPS when API key is present."""
        from scripts.figures.generate_pe_data import scrape_wsj_forward_pe

        # Setup mock to return dummy content to avoid parsing errors if possible
        mock_response = MagicMock()
        mock_response.text = "dummy content"
        mock_get.return_value = mock_response

        # Call the function
        scrape_wsj_forward_pe()

        # Check the URL passed to requests.get
        mock_get.assert_called_once()
        args, kwargs = mock_get.call_args
        url = args[0]

        # Verify the URL uses HTTPS
        self.assertTrue(url.startswith("https://api.scraperapi.com/"))
        self.assertIn("api_key=test_key", url)
        self.assertNotIn("http://api.scraperapi.com", url)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_get_fx_history_success(self, mock_ticker):
        from scripts.figures.generate_pe_data import FX_CACHE, get_fx_history

        FX_CACHE.clear()

        mock_stock = MagicMock()
        mock_hist = pd.DataFrame(
            {"Close": [1.2, 1.3]}, index=pd.to_datetime(["2023-01-01", "2023-01-02"], utc=True)
        )
        mock_stock.history.return_value = mock_hist
        mock_ticker.return_value = mock_stock

        result = get_fx_history("EURUSD=X")

        self.assertIsNotNone(result)
        self.assertEqual(len(result), 2)
        self.assertEqual(list(result), [1.2, 1.3])
        # Check that index is normalized and tz-naive
        self.assertIsNone(result.index.tz)

        # Check cache hit
        mock_ticker.reset_mock()
        get_fx_history("EURUSD=X")
        mock_ticker.assert_not_called()

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_get_fx_history_exception(self, mock_ticker):
        from scripts.figures.generate_pe_data import FX_CACHE, get_fx_history

        FX_CACHE.clear()

        mock_ticker.side_effect = Exception("Failed")

        result = get_fx_history("EURUSD=X")

        self.assertIsNone(result)

    def test_get_closest_fx(self):
        from scripts.figures.generate_pe_data import get_closest_fx

        fx_series = pd.Series([1.2, 1.3], index=pd.to_datetime(["2023-01-01", "2023-01-05"]))

        # Exact match
        self.assertEqual(get_closest_fx(fx_series, pd.Timestamp("2023-01-01")), 1.2)

        # Pad (forward fill)
        self.assertEqual(get_closest_fx(fx_series, pd.Timestamp("2023-01-03")), 1.2)

        # Backfill
        self.assertEqual(get_closest_fx(fx_series, pd.Timestamp("2022-12-31")), 1.2)

        # Exception handling
        self.assertEqual(get_closest_fx(pd.Series(dtype=float), pd.Timestamp("2023-01-01")), 1.0)

    @patch("scripts.figures.generate_pe_data.EPS_CACHE_PATH")
    def test_load_eps_cache_exists(self, mock_path):

        from scripts.figures.generate_pe_data import load_eps_cache

        mock_path.exists.return_value = True

        # We need to mock open
        with patch("builtins.open", unittest.mock.mock_open(read_data='{"A": 1}')) as mock_file:
            result = load_eps_cache()
            self.assertEqual(result, {"A": 1})
            mock_file.assert_called_once_with(mock_path, "r")

    @patch("scripts.figures.generate_pe_data.EPS_CACHE_PATH")
    def test_load_eps_cache_not_exists(self, mock_path):
        from scripts.figures.generate_pe_data import load_eps_cache

        mock_path.exists.return_value = False

        result = load_eps_cache()
        self.assertEqual(result, {})

    @patch("scripts.figures.generate_pe_data.EPS_CACHE_PATH")
    def test_load_eps_cache_error(self, mock_path):
        from scripts.figures.generate_pe_data import load_eps_cache

        mock_path.exists.return_value = True

        with patch("builtins.open", side_effect=Exception("Failed")):
            result = load_eps_cache()
            self.assertEqual(result, {})

    @patch("scripts.figures.generate_pe_data.EPS_CACHE_PATH")
    def test_save_eps_cache_success(self, mock_path):
        from scripts.figures.generate_pe_data import save_eps_cache

        mock_parent = MagicMock()
        mock_path.parent = mock_parent

        with patch("builtins.open", unittest.mock.mock_open()) as mock_file:
            save_eps_cache({"A": 1})
            mock_parent.mkdir.assert_called_once_with(parents=True, exist_ok=True)
            mock_file.assert_called_once_with(mock_path, "w")

            # Check json was written
            handle = mock_file()
            handle.write.assert_called()

    @patch("scripts.figures.generate_pe_data.EPS_CACHE_PATH")
    def test_save_eps_cache_error(self, mock_path):
        from scripts.figures.generate_pe_data import save_eps_cache

        mock_parent = MagicMock()
        mock_parent.mkdir.side_effect = Exception("Failed")
        mock_path.parent = mock_parent

        # Should catch exception and not raise
        save_eps_cache({"A": 1})

    @patch("scripts.figures.generate_pe_data.MANUAL_PATCH_PATH")
    def test_load_manual_patch_exists(self, mock_path):
        from scripts.figures.generate_pe_data import load_manual_patch

        mock_path.exists.return_value = True

        with patch(
            "builtins.open", unittest.mock.mock_open(read_data='{"A": {"2020-01-01": 1.0}}')
        ):
            result = load_manual_patch()
            self.assertEqual(result, {"A": {"2020-01-01": 1.0}})

    @patch("scripts.figures.generate_pe_data.MANUAL_PATCH_PATH")
    def test_load_manual_patch_not_exists(self, mock_path):
        from scripts.figures.generate_pe_data import load_manual_patch

        mock_path.exists.return_value = False

        result = load_manual_patch()
        self.assertEqual(result, {})

    @patch("scripts.figures.generate_pe_data.MANUAL_PATCH_PATH")
    def test_load_manual_patch_error(self, mock_path):
        from scripts.figures.generate_pe_data import load_manual_patch

        mock_path.exists.return_value = True

        with patch("builtins.open", side_effect=Exception("Failed")):
            result = load_manual_patch()
            self.assertEqual(result, {})

    @patch("scripts.figures.generate_pe_data.SPLIT_HISTORY_PATH")
    def test_load_split_history_exists(self, mock_path):
        from scripts.figures.generate_pe_data import load_split_history

        mock_path.exists.return_value = True

        with patch("pandas.read_csv") as mock_read_csv:
            mock_read_csv.return_value = pd.DataFrame({"Split Date": ["2020-01-01"]})
            result = load_split_history()

            self.assertEqual(len(result), 1)
            self.assertTrue(pd.api.types.is_datetime64_any_dtype(result["Split Date"]))
            mock_read_csv.assert_called_once_with(mock_path)

    @patch("scripts.figures.generate_pe_data.SPLIT_HISTORY_PATH")
    def test_load_split_history_not_exists(self, mock_path):
        from scripts.figures.generate_pe_data import load_split_history

        mock_path.exists.return_value = False

        result = load_split_history()
        self.assertTrue(result.empty)

    @patch("scripts.figures.generate_pe_data.SPLIT_HISTORY_PATH")
    def test_load_split_history_error(self, mock_path):
        from scripts.figures.generate_pe_data import load_split_history

        mock_path.exists.return_value = True

        with patch("pandas.read_csv", side_effect=Exception("Failed")):
            result = load_split_history()
            self.assertTrue(result.empty)

    def test_calculate_harmonic_pe_missing_pe(self):
        from scripts.figures.generate_pe_data import calculate_harmonic_pe

        self.assertIsNone(calculate_harmonic_pe({"A": 100}, {}))

    def test_calculate_harmonic_pe_zero_total_mv(self):
        from scripts.figures.generate_pe_data import calculate_harmonic_pe

        self.assertIsNone(calculate_harmonic_pe({"A": 0}, {"A": 10}))

    def test_calculate_harmonic_pe_zero_pe(self):
        from scripts.figures.generate_pe_data import calculate_harmonic_pe

        self.assertIsNone(calculate_harmonic_pe({"A": 100}, {"A": 0}))

    def test_get_closest_fx_exception(self):
        from scripts.figures.generate_pe_data import get_closest_fx

        fx_series = pd.Series([1.2], index=pd.to_datetime(["2023-01-01"]))
        with patch.object(pd.Index, 'get_indexer', side_effect=Exception("Failed")):
            self.assertEqual(get_closest_fx(fx_series, pd.Timestamp("2023-01-01")), 1.0)

    @patch("scripts.figures.generate_pe_data.HOLDINGS_DETAILS_PATH")
    def test_fetch_forward_pe_no_holdings_file(self, mock_path):
        from scripts.figures.generate_pe_data import fetch_forward_pe

        mock_path.exists.return_value = False
        self.assertIsNone(fetch_forward_pe())

    @patch("scripts.figures.generate_pe_data.HOLDINGS_DETAILS_PATH")
    def test_fetch_forward_pe_empty_holdings(self, mock_path):
        from scripts.figures.generate_pe_data import fetch_forward_pe

        mock_path.exists.return_value = True
        with patch("builtins.open", unittest.mock.mock_open(read_data="{}")):
            self.assertIsNone(fetch_forward_pe())

    @patch("scripts.figures.generate_pe_data.HOLDINGS_DETAILS_PATH")
    def test_fetch_forward_pe_with_holdings(self, mock_path):
        from scripts.figures.generate_pe_data import fetch_forward_pe

        mock_path.exists.return_value = True
        with patch(
            "builtins.open",
            unittest.mock.mock_open(
                read_data='{"AAPL": {"shares": 10}, "INVALID": {"shares": -1}}'
            ),
        ):
            with (
                patch("scripts.figures.generate_pe_data.yf.Ticker") as mock_ticker,
                patch("scripts.figures.generate_pe_data.scrape_msci_pe_data", return_value=None),
            ):
                mock_stock = unittest.mock.MagicMock()
                mock_stock.info = {"currentPrice": 150.0, "forwardPE": 20.0}
                mock_ticker.return_value = mock_stock
                res = fetch_forward_pe()
                self.assertIsNotNone(res)
                self.assertIn("AAPL", res["ticker_forward_pe"])
                self.assertEqual(res["ticker_forward_pe"]["AAPL"], 20.0)

    @patch("scripts.figures.generate_pe_data.HOLDINGS_DETAILS_PATH")
    def test_fetch_forward_pe_vt_fallback(self, mock_path):
        from scripts.figures.generate_pe_data import fetch_forward_pe

        mock_path.exists.return_value = True
        with patch("builtins.open", unittest.mock.mock_open(read_data='{"VT": {"shares": 10}}')):
            with patch("scripts.figures.generate_pe_data.yf.Ticker") as mock_ticker:
                mock_stock = unittest.mock.MagicMock()
                mock_stock.info = {"currentPrice": 150.0, "forwardPE": None}
                mock_ticker.return_value = mock_stock
                with patch(
                    "scripts.figures.generate_pe_data.scrape_msci_pe_data",
                    return_value={"forward_pe": 15.0, "trailing_pe": 20.0, "ratio": 1.33},
                ):
                    res = fetch_forward_pe()
                    self.assertIsNotNone(res)
                    self.assertEqual(res["ticker_forward_pe"]["VT"], 15.0)

    def test_msci_ratio_age_days(self):
        from datetime import date

        from scripts.figures.generate_pe_data import msci_ratio_age_days

        today = date(2026, 6, 25)
        self.assertEqual(msci_ratio_age_days({"last_updated": "2026-06-18"}, today=today), 7)
        self.assertEqual(msci_ratio_age_days({"last_updated": "2026-06-25"}, today=today), 0)
        # Missing/invalid stamp or non-dict → unknown age (None), never a crash.
        self.assertIsNone(msci_ratio_age_days({"ratio": 1.2}, today=today))
        self.assertIsNone(msci_ratio_age_days({"last_updated": "garbage"}, today=today))
        self.assertIsNone(msci_ratio_age_days(None, today=today))

    def test_warn_if_msci_ratio_stale(self):
        from datetime import date

        from scripts.figures.generate_pe_data import warn_if_msci_ratio_stale

        today = date(2026, 6, 25)
        # Fresh enough → no warning.
        with patch("builtins.print") as mock_print:
            warn_if_msci_ratio_stale(
                {"msci_pe_ratio": {"ratio": 1.2, "last_updated": "2026-06-23"}}, today=today
            )
        self.assertFalse(any("stale" in str(c).lower() for c in mock_print.call_args_list))
        # Past the staleness threshold → a warning is surfaced.
        with patch("builtins.print") as mock_print:
            warn_if_msci_ratio_stale(
                {"msci_pe_ratio": {"ratio": 1.2, "last_updated": "2026-06-01"}}, today=today
            )
        self.assertTrue(any("stale" in str(c).lower() for c in mock_print.call_args_list))
        # No stamp / no block → silent, no crash.
        with patch("builtins.print") as mock_print:
            warn_if_msci_ratio_stale({"msci_pe_ratio": {"ratio": 1.2}}, today=today)
            warn_if_msci_ratio_stale(None, today=today)
        self.assertFalse(any("stale" in str(c).lower() for c in mock_print.call_args_list))

    def test_carry_forward_msci_pe_ratio_reuses_last_good(self):
        # Regression: VT's forward P/E is derived on the frontend from
        # msci_pe_ratio.ratio. When the flaky MSCI scrape fails, the fresh
        # forward_pe block omits msci_pe_ratio; without fail-open the table's
        # VT forward P/E silently vanishes. Carry the last good ratio forward.
        from scripts.figures.generate_pe_data import carry_forward_msci_pe_ratio

        fresh = {"portfolio_forward_pe": 21.0, "ticker_forward_pe": {"ANET": 30.0}}
        existing = {
            "forward_pe": {
                "msci_pe_ratio": {"trailing_pe": 24.74, "forward_pe": 19.6, "ratio": 1.2622},
            }
        }
        result = carry_forward_msci_pe_ratio(fresh, existing)
        self.assertEqual(result["msci_pe_ratio"]["ratio"], 1.2622)

    def test_carry_forward_msci_pe_ratio_keeps_fresh(self):
        from scripts.figures.generate_pe_data import carry_forward_msci_pe_ratio

        fresh = {"msci_pe_ratio": {"ratio": 1.30}}
        existing = {"forward_pe": {"msci_pe_ratio": {"ratio": 1.2622}}}
        result = carry_forward_msci_pe_ratio(fresh, existing)
        self.assertEqual(result["msci_pe_ratio"]["ratio"], 1.30)

    def test_carry_forward_msci_pe_ratio_noop_when_none(self):
        from scripts.figures.generate_pe_data import carry_forward_msci_pe_ratio

        self.assertIsNone(carry_forward_msci_pe_ratio(None, {}))
        fresh = {"portfolio_forward_pe": 21.0}
        # Nothing to carry forward; leave the block untouched.
        result = carry_forward_msci_pe_ratio(fresh, {})
        self.assertNotIn("msci_pe_ratio", result)

    def test_apply_fail_open_backstop_restores_omitted_key(self):
        # General fail-open: if a run fails to produce a top-level block that the
        # previous file had (e.g. benchmark_pe when every benchmark fetch fails),
        # restore the old value instead of writing the dashboard blank.
        from scripts.figures.generate_pe_data import apply_fail_open_backstop

        fresh = {"dates": ["2026-06-25"], "portfolio_pe": [21.0]}
        existing = {"benchmark_pe": {"^GSPC": [25.0]}, "portfolio_pe": [99.0]}
        result = apply_fail_open_backstop(fresh, existing)
        self.assertEqual(result["benchmark_pe"], {"^GSPC": [25.0]})

    def test_apply_fail_open_backstop_keeps_fresh_data(self):
        from scripts.figures.generate_pe_data import apply_fail_open_backstop

        fresh = {"portfolio_pe": [21.0], "benchmark_pe": {"^GSPC": [26.0]}}
        existing = {"portfolio_pe": [99.0], "benchmark_pe": {"^GSPC": [25.0]}}
        result = apply_fail_open_backstop(fresh, existing)
        # Real fresh data must never be overwritten by stale fallback.
        self.assertEqual(result["portfolio_pe"], [21.0])
        self.assertEqual(result["benchmark_pe"], {"^GSPC": [26.0]})

    def test_apply_fail_open_backstop_restores_empty_container(self):
        from scripts.figures.generate_pe_data import apply_fail_open_backstop

        # An empty {} produced this run is treated as "nothing fetched".
        fresh = {"benchmark_pe": {}}
        existing = {"benchmark_pe": {"^GSPC": [25.0]}}
        result = apply_fail_open_backstop(fresh, existing)
        self.assertEqual(result["benchmark_pe"], {"^GSPC": [25.0]})

    def test_apply_fail_open_backstop_ignores_empty_existing(self):
        from scripts.figures.generate_pe_data import apply_fail_open_backstop

        fresh = {"portfolio_pe": [21.0]}
        # Nothing useful to fall back to; no spurious keys added.
        self.assertEqual(
            apply_fail_open_backstop(fresh, {"benchmark_pe": {}}), {"portfolio_pe": [21.0]}
        )
        self.assertEqual(apply_fail_open_backstop(fresh, None), {"portfolio_pe": [21.0]})

    def test_carry_forward_ticker_series_restores_dropped_ticker(self):
        # Regression: one flaky yfinance run returned no trailingPE for VT, so
        # VT came out all-None on every date and valid_ticker_mask dropped it
        # from the file — silently recomputing the whole historical curve
        # without a ~29%-weight holding. Carry the previous series forward,
        # date-aligned, forward-filling dates added since the last good run.
        from scripts.figures.generate_pe_data import carry_forward_ticker_series

        fresh = {
            "dates": ["2026-06-01", "2026-06-02", "2026-06-03"],
            "ticker_pe": {"GOOG": [22.1, 22.2, 22.3]},
            "ticker_weights": {"GOOG": [0.5, 0.5, 0.5]},
        }
        existing = {
            "dates": ["2026-06-01", "2026-06-02"],
            "ticker_pe": {"VT": [22.3, 22.4], "GOOG": [28.4, 28.5]},
            "ticker_weights": {"VT": [0.29, 0.29], "GOOG": [0.5, 0.5]},
        }
        result = carry_forward_ticker_series(fresh, existing)
        # VT restored; the new 2026-06-03 date forward-fills the last value.
        self.assertEqual(result["ticker_pe"]["VT"], [22.3, 22.4, 22.4])
        self.assertEqual(result["ticker_weights"]["VT"], [0.29, 0.29, 0.29])
        # Fresh GOOG data must never be overwritten by stale fallback.
        self.assertEqual(result["ticker_pe"]["GOOG"], [22.1, 22.2, 22.3])

    def test_carry_forward_ticker_series_restores_all_none_series(self):
        # An all-None series this run counts as "nothing fetched", same as a
        # dropped key.
        from scripts.figures.generate_pe_data import carry_forward_ticker_series

        fresh = {
            "dates": ["2026-06-01"],
            "ticker_pe": {"VT": [None]},
        }
        existing = {
            "dates": ["2026-06-01"],
            "ticker_pe": {"VT": [22.3]},
        }
        result = carry_forward_ticker_series(fresh, existing)
        self.assertEqual(result["ticker_pe"]["VT"], [22.3])

    def test_carry_forward_ticker_series_noop_without_existing(self):
        from scripts.figures.generate_pe_data import carry_forward_ticker_series

        fresh = {"dates": ["2026-06-01"], "ticker_pe": {"GOOG": [22.1]}}
        self.assertEqual(carry_forward_ticker_series(fresh, None), fresh)
        # Existing file has no usable series for the ticker — nothing added.
        existing = {"dates": ["2026-06-01"], "ticker_pe": {"VT": [None]}}
        result = carry_forward_ticker_series(fresh, existing)
        self.assertNotIn("VT", result["ticker_pe"])

    def test_carry_forward_ticker_series_restores_ticker_prices(self):
        # A carried ticker needs its anchor price: the frontend scales the last
        # historical PE by live/anchor, and a missing anchor falls back to a
        # different EPS basis. Fresh prices are never overwritten.
        from scripts.figures.generate_pe_data import carry_forward_ticker_series

        fresh = {
            "dates": ["2026-06-01", "2026-06-02"],
            "ticker_pe": {"GOOG": [22.1, 22.2]},
            "ticker_weights": {"GOOG": [0.5, 0.5]},
            "ticker_prices": {"GOOG": 200.0},
        }
        existing = {
            "dates": ["2026-06-01", "2026-06-02"],
            "ticker_pe": {"VT": [22.3, 22.4], "GOOG": [28.4, 28.5]},
            "ticker_weights": {"VT": [0.29, 0.29], "GOOG": [0.5, 0.5]},
            "ticker_prices": {"VT": 150.0, "GOOG": 199.0},
        }
        result = carry_forward_ticker_series(fresh, existing)
        self.assertEqual(result["ticker_prices"]["VT"], 150.0)
        self.assertEqual(result["ticker_prices"]["GOOG"], 200.0)

    def test_recompute_portfolio_pe_includes_carried_ticker(self):
        # Regression: portfolio_pe is computed from this run's pe_map before
        # carry_forward_ticker_series restores a dropped ticker, so the written
        # file disagreed with its own per-ticker series (VT — ~29% weight —
        # silently excluded from the harmonic mean). After the fail-open
        # repairs, portfolio_pe must be recomputed from the written series.
        from scripts.figures.generate_pe_data import (
            carry_forward_ticker_series,
            recompute_portfolio_pe_from_ticker_series,
        )

        fresh = {
            "dates": ["2026-06-01", "2026-06-02"],
            # Stale: computed without VT (harmonic of GOOG alone).
            "portfolio_pe": [20.0, 20.0],
            "ticker_pe": {"GOOG": [20.0, 20.0]},
            "ticker_weights": {"GOOG": [0.71, 0.71]},
        }
        existing = {
            "dates": ["2026-06-01", "2026-06-02"],
            "ticker_pe": {"VT": [40.0, 40.0]},
            "ticker_weights": {"VT": [0.29, 0.29]},
        }
        result = carry_forward_ticker_series(fresh, existing)
        result = recompute_portfolio_pe_from_ticker_series(result)
        # Harmonic over both: (0.71+0.29) / (0.71/20 + 0.29/40) = 23.42...
        expected = 1.0 / (0.71 / 20.0 + 0.29 / 40.0)
        for val in result["portfolio_pe"]:
            self.assertAlmostEqual(val, expected, places=2)

    def test_recompute_portfolio_pe_keeps_value_without_ticker_data(self):
        # A date with no per-ticker data has nothing to recompute from — keep
        # this run's value rather than blanking it.
        from scripts.figures.generate_pe_data import recompute_portfolio_pe_from_ticker_series

        fresh = {
            "dates": ["2026-06-01", "2026-06-02"],
            "portfolio_pe": [21.0, 21.5],
            "ticker_pe": {"GOOG": [None, 20.0]},
            "ticker_weights": {"GOOG": [None, 1.0]},
        }
        result = recompute_portfolio_pe_from_ticker_series(fresh)
        self.assertEqual(result["portfolio_pe"], [21.0, 20.0])

    def test_recompute_portfolio_pe_noop_on_malformed(self):
        from scripts.figures.generate_pe_data import recompute_portfolio_pe_from_ticker_series

        fresh = {"dates": ["2026-06-01"], "portfolio_pe": [21.0]}
        self.assertEqual(recompute_portfolio_pe_from_ticker_series(fresh), fresh)
        self.assertEqual(recompute_portfolio_pe_from_ticker_series({"dates": []}), {"dates": []})

    def test_carry_forward_ticker_series_does_not_smear_closed_position_after_none(self):
        from scripts.figures.generate_pe_data import carry_forward_ticker_series

        fresh = {
            "dates": ["2023-07-31", "2023-08-01", "2023-09-13", "2023-09-14"],
            "ticker_pe": {"GOOG": [20.0, 20.1, 20.2, 20.3]},
            "ticker_weights": {"GOOG": [1.0, 1.0, 1.0, 1.0]},
        }
        existing = {
            "dates": ["2023-07-31", "2023-08-01", "2023-09-13"],
            "ticker_pe": {"CBZ": [25.0, 25.56, None]},
            "ticker_weights": {"CBZ": [0.1, 0.1, None]},
        }
        result = carry_forward_ticker_series(fresh, existing)
        self.assertEqual(result["ticker_pe"]["CBZ"], [25.0, 25.56, None, None])
        self.assertEqual(result["ticker_weights"]["CBZ"], [0.1, 0.1, None, None])

    def test_carry_forward_ticker_series_heals_smeared_closed_position_with_holdings(self):
        from scripts.figures.generate_pe_data import (
            carry_forward_ticker_series,
            recompute_portfolio_pe_from_ticker_series,
        )

        dates = ["2023-07-31", "2023-08-01", "2023-09-13", "2023-09-14"]
        holdings_df = pd.DataFrame(
            {"CBZ": [1.0, 1.0, 0.0, 0.0], "GOOG": [10.0, 10.0, 10.0, 10.0]},
            index=pd.to_datetime(dates),
        )
        fresh = {
            "dates": dates,
            "portfolio_pe": [20.0, 20.0, 20.0, 20.0],
            "ticker_pe": {"GOOG": [20.0, 20.0, 20.0, 20.0]},
            "ticker_weights": {"GOOG": [0.9, 0.9, 1.0, 1.0]},
        }
        existing = {
            "dates": ["2023-07-31", "2023-08-01", "2023-09-13"],
            "ticker_pe": {"CBZ": [25.0, 25.56, 25.56]},
            "ticker_weights": {"CBZ": [0.1, 0.1, 0.1]},
        }
        result = carry_forward_ticker_series(fresh, existing, holdings_df=holdings_df)
        self.assertEqual(result["ticker_pe"]["CBZ"], [25.0, 25.56, None, None])
        self.assertEqual(result["ticker_weights"]["CBZ"], [0.1, 0.1, None, None])

        recomputed = recompute_portfolio_pe_from_ticker_series(result)
        self.assertAlmostEqual(recomputed["portfolio_pe"][-1], 20.0, places=2)
        self.assertAlmostEqual(recomputed["portfolio_pe"][-2], 20.0, places=2)

    @patch("scripts.figures.generate_pe_data.HOLDINGS_DETAILS_PATH")
    def test_fetch_forward_pe_exception(self, mock_path):
        from scripts.figures.generate_pe_data import fetch_forward_pe

        mock_path.exists.return_value = True
        with patch("builtins.open", unittest.mock.mock_open(read_data='{"AAPL": {"shares": 10}}')):
            with (
                patch(
                    "scripts.figures.generate_pe_data.yf.Ticker", side_effect=Exception("Failed")
                ),
                patch("scripts.figures.generate_pe_data.scrape_msci_pe_data", return_value=None),
            ):
                res = fetch_forward_pe()
                self.assertIsNone(res)

    def test_scrape_msci_forward_pe_success(self):
        from scripts.figures.generate_pe_data import scrape_msci_forward_pe

        with patch("scripts.figures.generate_pe_data.requests.get") as mock_get:
            mock_response = unittest.mock.MagicMock()
            mock_response.text = "<html><body>P/E Fwd 15.5</body></html>"
            mock_get.return_value = mock_response
            res = scrape_msci_forward_pe()
            self.assertEqual(res, 15.5)

    def test_scrape_msci_forward_pe_no_match(self):
        from scripts.figures.generate_pe_data import scrape_msci_forward_pe

        with patch("scripts.figures.generate_pe_data.requests.get") as mock_get:
            mock_response = unittest.mock.MagicMock()
            mock_response.text = "<html><body>No data</body></html>"
            mock_get.return_value = mock_response
            res = scrape_msci_forward_pe()
            self.assertIsNone(res)

    def test_scrape_msci_forward_pe_exception(self):
        from scripts.figures.generate_pe_data import scrape_msci_forward_pe

        with patch("scripts.figures.generate_pe_data.requests.get") as mock_get:
            mock_get.side_effect = Exception("Failed")
            res = scrape_msci_forward_pe()
            self.assertIsNone(res)

    def test_scrape_wsj_forward_pe_success(self):
        from scripts.figures.generate_pe_data import scrape_wsj_forward_pe

        with patch("scripts.figures.generate_pe_data.requests.get") as mock_get:
            mock_response = unittest.mock.MagicMock()
            mock_response.text = 'P 500 Index "priceEarningsRatioEstimate": 20.5'
            mock_get.return_value = mock_response
            res = scrape_wsj_forward_pe()
            self.assertEqual(res, 20.5)

    def test_scrape_wsj_forward_pe_no_match(self):
        from scripts.figures.generate_pe_data import scrape_wsj_forward_pe

        with patch("scripts.figures.generate_pe_data.requests.get") as mock_get:
            mock_response = unittest.mock.MagicMock()
            mock_response.text = 'P 500 Index xyz'
            mock_get.return_value = mock_response
            res = scrape_wsj_forward_pe()
            self.assertIsNone(res)

    def test_scrape_wsj_forward_pe_exception(self):
        from scripts.figures.generate_pe_data import scrape_wsj_forward_pe

        with patch("scripts.figures.generate_pe_data.requests.get") as mock_get:
            mock_get.side_effect = Exception("Failed")
            res = scrape_wsj_forward_pe()
            self.assertIsNone(res)

    def test_fetch_etf_pe_yf(self):
        from scripts.figures.generate_pe_data import fetch_etf_pe

        with patch('scripts.figures.generate_pe_data.yf.Ticker') as mock_ticker:
            mock_stock = MagicMock()
            mock_stock.info = {"trailingPE": 20.0}
            mock_ticker.return_value = mock_stock
            dates = pd.DatetimeIndex([pd.Timestamp("2020-01-01")])
            result = fetch_etf_pe("AAPL", dates)
            self.assertEqual(result.iloc[0], 20.0)

    def test_fetch_etf_pe_yf_none(self):
        from scripts.figures.generate_pe_data import fetch_etf_pe

        with patch('scripts.figures.generate_pe_data.yf.Ticker') as mock_ticker:
            mock_stock = MagicMock()
            mock_stock.info = None
            mock_ticker.return_value = mock_stock
            dates = pd.DatetimeIndex([pd.Timestamp("2020-01-01")])
            result = fetch_etf_pe("AAPL", dates)
            self.assertIsNone(result)

    def test_fetch_etf_pe_yf_exception(self):
        from scripts.figures.generate_pe_data import fetch_etf_pe

        with patch('scripts.figures.generate_pe_data.yf.Ticker') as mock_ticker:
            mock_ticker.side_effect = Exception("Failed")
            dates = pd.DatetimeIndex([pd.Timestamp("2020-01-01")])
            result = fetch_etf_pe("AAPL", dates)
            self.assertIsNone(result)

    def test_fetch_stock_eps_data_exception(self):
        from scripts.figures.generate_pe_data import fetch_stock_eps_data

        with patch('scripts.figures.generate_pe_data.yf.Ticker') as mock_ticker:
            mock_ticker.side_effect = Exception("Failed")
            with patch('scripts.figures.generate_pe_data.load_eps_cache', return_value={}):
                with patch('scripts.figures.generate_pe_data.load_manual_patch', return_value={}):
                    with patch('scripts.figures.generate_pe_data.save_eps_cache'):
                        result = fetch_stock_eps_data(["AAPL"])
                        self.assertNotIn("AAPL", result)

    def test_fetch_etf_pe_manual(self):
        from scripts.figures.generate_pe_data import fetch_etf_pe

        with patch.dict(
            'scripts.figures.generate_pe_data.MANUAL_TICKER_PE_CURVES',
            {"TEST": {pd.Timestamp("2020-01-01"): 15.0}},
        ):
            dates = pd.DatetimeIndex([pd.Timestamp("2020-01-01")])
            result = fetch_etf_pe("TEST", dates)
            self.assertEqual(result.iloc[0], 15.0)

    def test_build_point_in_time_eps_series_exception(self):
        from scripts.figures.generate_pe_data import build_point_in_time_eps_series

        stock_data = {
            "points": [{"date": pd.Timestamp("2023-01-01"), "eps": 1.0}],
            "current_ttm": None,
        }
        dates = pd.DatetimeIndex([pd.Timestamp("2023-01-01"), pd.Timestamp("2023-01-02")])
        res = build_point_in_time_eps_series(stock_data, dates)
        self.assertEqual(res.iloc[0], 1.0)
        self.assertEqual(res.iloc[1], 1.0)


class TestFetchBenchmarkPEDaily(unittest.TestCase):
    """Tests for fetch_benchmark_pe_daily — the orchestrator that fetches
    proxy price/EPS and calls compute_benchmark_pe_from_proxy."""

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_produces_daily_granularity(self, mock_ticker) -> None:
        """End-to-end: fetched proxy data produces daily PE variation."""
        from scripts.figures.generate_pe_data import fetch_benchmark_pe_daily

        dates = pd.date_range("2024-06-01", "2024-06-10")

        # Mock SPY price history
        mock_stock = MagicMock()
        price_data = pd.DataFrame(
            {"Close": [530, 532, 528, 535, 531, 540, 538, 542, 537, 545]},
            index=dates,
        )
        mock_stock.history.return_value = price_data
        mock_stock.info = {"trailingPE": 27.0, "trailingEps": 20.0}
        mock_stock.income_stmt = pd.DataFrame()
        mock_stock.quarterly_income_stmt = pd.DataFrame()
        mock_stock.splits = pd.Series(dtype=float)
        mock_stock.get_earnings_dates.return_value = pd.DataFrame()
        mock_ticker.return_value = mock_stock

        result = fetch_benchmark_pe_daily("SPY", dates)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(len(result), 10)
        # Should have daily variation (not flat stretches)
        self.assertGreater(result.nunique(), 5)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_fallback_to_manual_when_no_history(self, mock_ticker) -> None:
        """When yfinance history fails, falls back to manual anchors."""
        from scripts.figures.generate_pe_data import fetch_benchmark_pe_daily

        dates = pd.date_range("2024-01-01", "2024-01-05")

        mock_stock = MagicMock()
        mock_stock.history.return_value = pd.DataFrame()  # No history
        mock_stock.info = {"trailingPE": 25.0, "trailingEps": None}
        mock_stock.income_stmt = pd.DataFrame()
        mock_stock.quarterly_income_stmt = pd.DataFrame()
        mock_stock.splits = pd.Series(dtype=float)
        mock_stock.get_earnings_dates.return_value = pd.DataFrame()
        mock_ticker.return_value = mock_stock

        manual = {"2024-01-01": 24.0, "2024-01-05": 25.0}
        result = fetch_benchmark_pe_daily("SPY", dates, manual_anchors=manual)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertAlmostEqual(result.iloc[0], 24.0, places=1)
        self.assertAlmostEqual(result.iloc[4], 25.0, places=1)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_returns_none_on_total_failure(self, mock_ticker) -> None:
        """Returns None when both proxy fetch and manual anchors fail."""
        from scripts.figures.generate_pe_data import fetch_benchmark_pe_daily

        dates = pd.date_range("2024-01-01", "2024-01-05")
        mock_ticker.side_effect = Exception("Network error")

        result = fetch_benchmark_pe_daily("SPY", dates)
        self.assertIsNone(result)


class TestComputeBenchmarkPEFromProxy(unittest.TestCase):
    """Tests for compute_benchmark_pe_from_proxy — derives daily benchmark PE
    from a proxy ETF's price history and EPS, replacing the old approach of
    interpolating sparse monthly manual anchors."""

    def test_basic_daily_pe_from_price_and_eps(self) -> None:
        """Given daily prices and EPS anchors, PE = price / interpolated TTM EPS."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-05")
        prices = pd.Series([500.0, 510.0, 505.0, 515.0, 520.0], index=dates)
        # Single EPS anchor covering the whole range
        eps_points = [{"date": pd.Timestamp("2024-01-01"), "eps": 20.0}]

        result = compute_benchmark_pe_from_proxy(prices, eps_points, dates)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(len(result), 5)
        # PE = price / EPS: 500/20=25, 510/20=25.5, etc.
        self.assertAlmostEqual(result.iloc[0], 25.0, places=1)
        self.assertAlmostEqual(result.iloc[1], 25.5, places=1)
        self.assertAlmostEqual(result.iloc[4], 26.0, places=1)

    def test_eps_interpolation_between_anchors(self) -> None:
        """EPS should be linearly interpolated between anchor points."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-05")
        prices = pd.Series([500.0] * 5, index=dates)
        eps_points = [
            {"date": pd.Timestamp("2024-01-01"), "eps": 20.0},
            {"date": pd.Timestamp("2024-01-05"), "eps": 25.0},
        ]

        result = compute_benchmark_pe_from_proxy(prices, eps_points, dates)

        self.assertIsNotNone(result)
        assert result is not None
        # At day 1: PE = 500/20 = 25.0
        self.assertAlmostEqual(result.iloc[0], 25.0, places=1)
        # At day 5: PE = 500/25 = 20.0
        self.assertAlmostEqual(result.iloc[4], 20.0, places=1)
        # Mid-range PE should be between 20 and 25
        self.assertGreater(result.iloc[2], 20.0)
        self.assertLess(result.iloc[2], 25.0)

    def test_daily_granularity_not_flat(self) -> None:
        """Result should show daily price-driven variation, not flat stretches."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-10")
        # Simulate realistic daily price movement
        prices = pd.Series(
            [500, 505, 498, 512, 507, 515, 503, 520, 510, 525],
            index=dates,
            dtype=float,
        )
        eps_points = [{"date": pd.Timestamp("2024-01-01"), "eps": 20.0}]

        result = compute_benchmark_pe_from_proxy(prices, eps_points, dates)

        self.assertIsNotNone(result)
        assert result is not None
        # Count unique PE values — should be 10 (one per day) since prices differ
        unique_values = result.nunique()
        self.assertEqual(unique_values, 10)

    def test_manual_anchors_used_as_fallback(self) -> None:
        """When no price data exists for early dates, manual anchors fill in."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-05")
        # Prices only available for last 3 days
        prices = pd.Series([None, None, 505.0, 515.0, 520.0], index=dates)
        eps_points = [{"date": pd.Timestamp("2024-01-01"), "eps": 20.0}]
        manual_anchors = {
            "2024-01-01": 24.0,
            "2024-01-02": 24.5,
        }

        result = compute_benchmark_pe_from_proxy(
            prices, eps_points, dates, manual_anchors=manual_anchors
        )

        self.assertIsNotNone(result)
        assert result is not None
        # Early dates should use manual anchors
        self.assertAlmostEqual(result.iloc[0], 24.0, places=1)
        self.assertAlmostEqual(result.iloc[1], 24.5, places=1)
        # Later dates should use price / EPS
        self.assertAlmostEqual(result.iloc[2], 505.0 / 20.0, places=1)

    def test_returns_none_for_no_data(self) -> None:
        """Should return None when no prices and no anchors are available."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-05")
        prices = pd.Series([None] * 5, index=dates)
        eps_points: list[dict] = []

        result = compute_benchmark_pe_from_proxy(prices, eps_points, dates)

        self.assertIsNone(result)

    def test_zero_or_negative_eps_excluded(self) -> None:
        """PE should be NaN/skipped for dates where EPS <= 0."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-03")
        prices = pd.Series([500.0, 500.0, 500.0], index=dates)
        eps_points = [
            {"date": pd.Timestamp("2024-01-01"), "eps": -5.0},
            {"date": pd.Timestamp("2024-01-03"), "eps": 20.0},
        ]

        result = compute_benchmark_pe_from_proxy(prices, eps_points, dates)

        self.assertIsNotNone(result)
        assert result is not None
        # Day 3 with positive EPS should have valid PE
        self.assertTrue(pd.notna(result.iloc[2]))
        self.assertAlmostEqual(result.iloc[2], 25.0, places=1)

    def test_derive_eps_from_anchors_and_prices(self) -> None:
        """When no EPS points given, derive EPS from manual_anchors + prices."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-10")
        # Prices vary daily
        prices = pd.Series(
            [500, 505, 498, 512, 507, 515, 503, 520, 510, 525],
            index=dates,
            dtype=float,
        )
        # Manual anchor says PE=25 on day 1 → implied EPS = 500/25 = 20
        manual_anchors = {"2024-01-01": 25.0}
        # No EPS points — should derive from anchor
        result = compute_benchmark_pe_from_proxy(prices, [], dates, manual_anchors=manual_anchors)

        self.assertIsNotNone(result)
        assert result is not None
        # Day 1: PE should be ~25.0 (anchor)
        self.assertAlmostEqual(result.iloc[0], 25.0, places=1)
        # Day 2: price=505, EPS=20 → PE=25.25 (different from day 1)
        self.assertAlmostEqual(result.iloc[1], 505.0 / 20.0, places=1)
        # All 10 days should have unique PE values
        self.assertEqual(result.nunique(), 10)

    def test_derive_eps_from_multiple_anchors(self) -> None:
        """EPS derived from anchors should interpolate between anchor dates."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2024-01-01", "2024-01-05")
        prices = pd.Series([500.0] * 5, index=dates)
        # Two anchors: PE=25 on day 1 (EPS=20), PE=20 on day 5 (EPS=25)
        manual_anchors = {
            "2024-01-01": 25.0,  # implies EPS = 500/25 = 20
            "2024-01-05": 20.0,  # implies EPS = 500/20 = 25
        }

        result = compute_benchmark_pe_from_proxy(prices, [], dates, manual_anchors=manual_anchors)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertAlmostEqual(result.iloc[0], 25.0, places=1)
        self.assertAlmostEqual(result.iloc[4], 20.0, places=1)
        # Mid-point EPS interpolated → PE between 20 and 25
        self.assertGreater(result.iloc[2], 20.0)
        self.assertLess(result.iloc[2], 25.0)

    def test_result_length_matches_dates(self) -> None:
        """Output series length must match input dates index."""
        from scripts.figures.generate_pe_data import compute_benchmark_pe_from_proxy

        dates = pd.date_range("2023-06-01", "2024-06-01")
        prices = pd.Series(500.0, index=dates)
        eps_points = [{"date": pd.Timestamp("2023-06-01"), "eps": 20.0}]

        result = compute_benchmark_pe_from_proxy(prices, eps_points, dates)

        self.assertIsNotNone(result)
        assert result is not None

        self.assertEqual(len(result), len(dates))


class TestWritePeOutputs(unittest.TestCase):
    def test_writes_sidecar_when_forward_pe_present(self) -> None:
        final_output = {
            "dates": ["2024-01-02"],
            "portfolio_pe": [25.0],
            "forward_pe": {"ticker_forward_pe": {"AAPL": 30.1}, "msci_pe_ratio": 0.95},
        }
        with tempfile.TemporaryDirectory() as tmp:
            write_pe_outputs(final_output, Path(tmp))
            pe_file = Path(tmp) / "pe_ratio.json"
            sidecar = Path(tmp) / "forward_pe.json"
            self.assertTrue(pe_file.exists())
            self.assertTrue(sidecar.exists())
            self.assertEqual(json.loads(pe_file.read_text()), final_output)
            self.assertEqual(json.loads(sidecar.read_text()), final_output["forward_pe"])

    def test_skips_sidecar_when_forward_pe_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            write_pe_outputs({"dates": ["2024-01-02"]}, Path(tmp))
            self.assertTrue((Path(tmp) / "pe_ratio.json").exists())
            self.assertFalse((Path(tmp) / "forward_pe.json").exists())


if __name__ == "__main__":
    unittest.main()


class TestFetchEtfPeExtract(unittest.TestCase):
    @patch("scripts.figures.generate_pe_data.BENCHMARK_HISTORY_PATH")
    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_update_benchmark_history(self, mock_ticker, mock_path):
        mock_path.exists.return_value = True
        mock_info = {"trailingPE": 15.5}
        mock_ticker.return_value.info = mock_info

        m_open = mock_open(read_data='{"TEST": {"2023-01-01": 10.0}}')

        with patch("scripts.figures.generate_pe_data.open", m_open):
            points = {}
            _update_benchmark_history("TEST", "PROXY", points)

            today_str = datetime.now().strftime("%Y-%m-%d")
            self.assertEqual(points[today_str], 15.5)

    def test_build_etf_pe_series(self):
        dates = pd.date_range("2023-01-01", "2023-01-05")
        points = {"2023-01-01": 10.0, "2023-01-05": 20.0}

        s = _build_etf_pe_series(points, dates)

        self.assertEqual(s.loc["2023-01-01"], 10.0)
        self.assertEqual(s.loc["2023-01-05"], 20.0)
        self.assertEqual(s.loc["2023-01-03"], 15.0)  # check interpolation

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_fetch_fallback_trailing_pe(self, mock_ticker):
        dates = pd.date_range("2023-01-01", "2023-01-02")
        mock_info = {"trailingPE": 25.0}
        mock_ticker.return_value.info = mock_info

        s = _fetch_fallback_trailing_pe("TEST", "TEST", dates)

        self.assertEqual(len(s), 2)
        self.assertEqual(s.loc["2023-01-01"], 25.0)

    @patch("scripts.figures.generate_pe_data.BENCHMARK_HISTORY_PATH")
    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_update_benchmark_history_invalid_json(self, mock_ticker, mock_path):
        mock_path.exists.return_value = True
        mock_info = {"trailingPE": 15.5}
        mock_ticker.return_value.info = mock_info

        m_open = mock_open(read_data='INVALID JSON')

        with patch("scripts.figures.generate_pe_data.open", m_open):
            points = {}
            _update_benchmark_history("TEST", "PROXY", points)

            today_str = datetime.now().strftime("%Y-%m-%d")
            self.assertEqual(points[today_str], 15.5)

    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_fetch_fallback_trailing_pe_exception(self, mock_ticker):
        dates = pd.date_range("2023-01-01", "2023-01-02")
        mock_ticker.return_value.info = property(lambda self: Exception("Test"))

        with patch('sys.stderr'):
            s = _fetch_fallback_trailing_pe("TEST", "TEST", dates)

        self.assertIsNone(s)

    def test_build_etf_pe_series_no_match(self):
        dates = pd.date_range("2023-01-01", "2023-01-02")
        points = {"2024-01-01": 10.0}

        s = _build_etf_pe_series(points, dates)

        self.assertEqual(s.loc["2023-01-01"], 10.0)

    @patch("scripts.figures.generate_pe_data.BENCHMARK_HISTORY_PATH")
    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_update_benchmark_history_no_file(self, mock_ticker, mock_path):
        mock_path.exists.return_value = False
        mock_info = {"trailingPE": 15.5}
        mock_ticker.return_value.info = mock_info

        m_open = mock_open()

        with patch("scripts.figures.generate_pe_data.open", m_open):
            points = {}
            _update_benchmark_history("TEST", "PROXY", points)

            today_str = datetime.now().strftime("%Y-%m-%d")
            self.assertEqual(points[today_str], 15.5)

    @patch("scripts.figures.generate_pe_data.BENCHMARK_HISTORY_PATH")
    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_update_benchmark_history_exception(self, mock_ticker, mock_path):
        mock_path.exists.return_value = True
        mock_ticker.return_value.info = property(lambda self: Exception("Test"))

        m_open = mock_open(read_data='{"TEST": {"2023-01-01": 10.0}}')

        with patch("scripts.figures.generate_pe_data.open", m_open):
            with patch('builtins.print') as mock_print:
                points = {}
                _update_benchmark_history("TEST", "PROXY", points)

                mock_print.assert_called()

    @patch("scripts.figures.generate_pe_data.BENCHMARK_HISTORY_PATH")
    @patch("scripts.figures.generate_pe_data.yf.Ticker")
    def test_fetch_etf_pe(self, mock_ticker, mock_path):
        dates = pd.date_range("2023-01-01", "2023-01-02")
        mock_path.exists.return_value = False

        with patch(
            "scripts.figures.generate_pe_data.BENCHMARK_PE_TICKERS", {"TEST_TICKER": "PROXY"}
        ):
            with patch(
                "scripts.figures.generate_pe_data.MANUAL_TICKER_PE_CURVES", {"TEST_TICKER": {}}
            ):
                s = fetch_etf_pe("TEST_TICKER", dates)

        self.assertIsNotNone(s)

    def test_fetch_stock_eps_data_uses_cache_for_closed_tickers(self) -> None:
        from scripts.figures.generate_pe_data import fetch_stock_eps_data

        cached = {
            "CLOSED": {
                "points": {"2023-01-01": 5.0},
                "current_ttm": 5.0,
                "currency": "USD",
            },
            "HELD": {
                "points": {"2025-01-01": 10.0},
                "current_ttm": 10.0,
                "currency": "USD",
            },
        }
        with (
            patch("scripts.figures.generate_pe_data.yf.Ticker") as mock_ticker,
            patch("scripts.figures.generate_pe_data.load_eps_cache", return_value=cached),
            patch("scripts.figures.generate_pe_data.load_manual_patch", return_value={}),
            patch("scripts.figures.generate_pe_data.save_eps_cache"),
        ):
            mock_ticker.side_effect = RuntimeError("transient error")
            res = fetch_stock_eps_data(
                ["CLOSED", "HELD", "UNCACHED"], held_tickers=frozenset({"HELD"})
            )

        fetched_symbols = {call.args[0] for call in mock_ticker.call_args_list}
        assert "CLOSED" not in fetched_symbols
        assert fetched_symbols == {"HELD", "UNCACHED"}
        assert res["CLOSED"]["points"][0]["eps"] == 5.0
        assert res["HELD"]["points"][0]["eps"] == 10.0

    def test_series_from_existing_pe_and_load_delisted(self) -> None:
        import tempfile
        from pathlib import Path

        from scripts.figures.generate_pe_data import _series_from_existing_pe, load_delisted_tickers

        existing = {
            "dates": ["2023-01-01", "2023-01-02"],
            "ticker_pe": {"SCHD": [14.5, 14.8]},
        }
        dates = pd.date_range("2023-01-01", "2023-01-03", freq="D")
        series = _series_from_existing_pe(existing, "SCHD", dates)
        assert series is not None
        assert series.tolist() == [14.5, 14.8, 14.8]
        assert _series_from_existing_pe(existing, "MISSING", dates) is None

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "delisted_tickers.csv"
            csv_path.write_text(
                "ticker,reason,delisted_date\nCBZ,Delisted,2026-11-02\n", encoding="utf-8"
            )
            delisted = load_delisted_tickers(csv_path)
            assert {"CBZ", "BKI"}.issubset(delisted)

    def test_vt_in_manual_ticker_pe_curves(self) -> None:
        from scripts.figures.generate_pe_data import MANUAL_TICKER_PE_CURVES

        assert "VT" in MANUAL_TICKER_PE_CURVES
        assert len(MANUAL_TICKER_PE_CURVES["VT"]) >= 10

    def test_freeze_etf_pe_history_preserves_past_and_updates_tail(self) -> None:
        from scripts.figures.generate_pe_data import _freeze_etf_pe_history

        dates = pd.date_range("2026-12-13", "2026-12-17", freq="D")
        fresh = pd.Series([20.0] * len(dates), index=dates)
        existing = {
            "dates": ["2026-12-13", "2026-12-14", "2026-12-15"],
            "ticker_pe": {"VTI": [None, 22.0, 22.1]},
        }

        frozen = _freeze_etf_pe_history("VTI", fresh, existing, dates)
        assert frozen.tolist() == [20.0, 22.0, 22.1, 20.0, 20.0]

        # Manual ETFs are never frozen over their curve
        manual = _freeze_etf_pe_history("VT", fresh, existing, dates)
        assert manual.tolist() == [20.0] * len(dates)

        # Missing or malformed existing data returns fresh series unchanged
        assert _freeze_etf_pe_history("UNKNOWN", fresh, existing, dates).tolist() == [20.0] * 5
        assert _freeze_etf_pe_history("VTI", fresh, {}, dates).tolist() == [20.0] * 5

    def test_resolve_etf_pe_series_freezes_held_fallback_etf_history(self) -> None:
        from scripts.figures.generate_pe_data import _resolve_etf_pe_series

        dates = pd.date_range("2026-12-14", "2026-12-16", freq="D")
        existing = {
            "dates": ["2026-12-14", "2026-12-15"],
            "ticker_pe": {"VFFSX": [22.4, 22.5]},
        }

        with patch("scripts.figures.generate_pe_data.yf.Ticker") as mock_ticker:
            mock_stock = MagicMock()
            mock_stock.info = {"trailingPE": 21.0}
            mock_ticker.return_value = mock_stock
            resolved = _resolve_etf_pe_series(["VFFSX"], dates, frozenset({"VFFSX"}), existing)

        assert "VFFSX" in resolved
        assert resolved["VFFSX"].tolist() == [22.4, 22.5, 21.0]


def test_offline_replay_preserves_cached_benchmarks_and_uses_nominal_prices(tmp_path, monkeypatch):
    import pytest

    from scripts.figures import generate_pe_data as pe

    monkeypatch.setenv("TWRR_OFFLINE", "1")
    days = pd.date_range("2025-01-02", periods=2)
    holdings = pd.DataFrame({"VT": [1, 1], "AAPL": [1, 1], "OLD": [1, -0.0004]}, index=days)
    prices = {
        "VT": {"2025-01-02": 100, "2025-01-03": 100},
        "AAPL": {"2025-01-02": 100, "2025-01-03": 200},
        "OLD": {"2025-01-02": 200},
    }
    monkeypatch.setattr(pe, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pe, "load_data", lambda: (holdings, prices))
    monkeypatch.setattr(pe, "load_eps_cache", lambda: {"AAPL": {"points": {"2025-01-01": 5}}})
    monkeypatch.setattr(pe, "load_manual_patch", lambda: {})
    for name in ("save_eps_cache", "fetch_etf_pe", "fetch_forward_pe", "_update_benchmark_history"):
        monkeypatch.setattr(pe, name, lambda *a: pytest.fail("unexpected refresh"))
    written = []
    monkeypatch.setattr(pe, "write_pe_outputs", written.append)
    with pytest.raises(ValueError, match="same session window"):
        pe.main()
    old = {
        "dates": ["2025-01-02", "2025-01-03"],
        "ticker_pe": {"VT": [20, 21], "OLD": [15, None]},
        "ticker_weights": {"OLD": [0.1, 0.0001]},
        "benchmark_pe": {"^GSPC": [15, 15]},
        "forward_pe": {"portfolio_forward_pe": 19},
    }
    (tmp_path / "pe_ratio.json").write_text(json.dumps(old))
    pe.main()
    result = written[0]
    assert result["ticker_pe"]["VT"] == [20, 21]
    assert result["ticker_pe"]["AAPL"] == [20, 40]
    assert result["ticker_weights"]["OLD"] == [0.5, None]
    assert result["ticker_weights"]["AAPL"] == [0.25, 0.66667]
    for key in ("benchmark_pe", "forward_pe"):
        assert result[key] == old[key]
    del prices["AAPL"]["2025-01-03"]
    with pytest.raises(ValueError, match="Missing held close"):
        pe.main()
