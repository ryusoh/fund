import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add project root to path so we can import scripts
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))


class TestCalculateRatios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import numpy as np  # noqa: F401
            import pandas as pd  # noqa: F401

            cls.has_pandas = True
        except ImportError:
            cls.has_pandas = False

        if cls.has_pandas:
            import scripts.ratios.calculate_ratios as cr

            cls.cr = cr
        else:
            # Mock numpy and pandas before they are imported by calculate_ratios
            cls.mock_np = MagicMock()

            # Simple implementation of isfinite for the purpose of these tests
            def mock_isfinite(x):
                if x is None or isinstance(x, str):
                    raise TypeError("ufunc 'isfinite' not supported for the input types")
                return isinstance(x, (int, float)) and not (
                    x != x or x == float("inf") or x == float("-inf")
                )

            cls.mock_np.isfinite.side_effect = mock_isfinite
            cls.mock_np.nan = float("nan")
            cls.mock_np.inf = float("inf")

            cls.mock_pd = MagicMock()

            from datetime import datetime

            def mock_to_datetime(arg):
                if (
                    isinstance(arg, (datetime, pd.Timestamp))
                    if cls.has_pandas
                    else isinstance(arg, datetime)
                ):
                    return arg
                if isinstance(arg, str):
                    return datetime.strptime(arg, '%Y-%m-%d')
                return arg

            cls.mock_pd.to_datetime.side_effect = mock_to_datetime

            # Use a temporary patch of sys.modules to import the script with mocked dependencies
            with patch.dict(sys.modules, {"numpy": cls.mock_np, "pandas": cls.mock_pd}):
                import scripts.ratios.calculate_ratios as cr

                cls.cr = cr

    def test_format_currency(self):
        format_currency = self.cr.format_currency
        # Happy paths
        self.assertEqual(format_currency(1234.56), "$1,234.56")
        self.assertEqual(format_currency(1234.567), "$1,234.57")
        self.assertEqual(format_currency(1234.564), "$1,234.56")
        self.assertEqual(format_currency(0), "$0.00")
        self.assertEqual(format_currency(-1234.56), "$-1,234.56")
        self.assertEqual(format_currency(1000000), "$1,000,000.00")

        # Large and boundary values
        self.assertEqual(format_currency(999999999.99), "$999,999,999.99")
        self.assertEqual(format_currency(-0.005), "$-0.01")
        self.assertEqual(format_currency(0.005), "$0.01")

        # Small values
        self.assertEqual(format_currency(0.001), "$0.00")
        self.assertEqual(format_currency(-0.001), "$-0.00")

        # Edge cases (non-finite)
        self.assertEqual(format_currency(float("nan")), "N/A")
        self.assertEqual(format_currency(float("inf")), "N/A")
        self.assertEqual(format_currency(float("-inf")), "N/A")

        # Explicit nan/inf checks to improve coverage
        import math

        self.assertEqual(format_currency(math.nan), "N/A")
        self.assertEqual(format_currency(math.inf), "N/A")
        self.assertEqual(format_currency(-math.inf), "N/A")

        # Invalid types
        with self.assertRaises(TypeError):
            format_currency(None)
        with self.assertRaises(TypeError):
            format_currency("123")

    def test_format_percent(self):
        format_percent = self.cr.format_percent
        # Happy paths
        self.assertEqual(format_percent(0.1234), "12.34%")
        self.assertEqual(format_percent(0.12345), "12.35%")
        self.assertEqual(format_percent(0), "0.00%")
        self.assertEqual(format_percent(-0.1234), "-12.34%")
        self.assertEqual(format_percent(1.5), "150.00%")

        # Edge cases (non-finite)
        self.assertEqual(format_percent(float("nan")), "N/A")
        self.assertEqual(format_percent(float("inf")), "N/A")
        self.assertEqual(format_percent(float("-inf")), "N/A")

        # Invalid types
        with self.assertRaises(TypeError):
            format_percent(None)
        with self.assertRaises(TypeError):
            format_percent("123")

    def test_get_latest_rates(self):
        get_latest_rates = self.cr.get_latest_rates
        import pandas as pd

        rates = {"USD": 1.0, "JPY": 105.0, "CNY": 7.1, "KRW": 1200.0}
        frame = pd.DataFrame([rates])
        self.assertEqual(get_latest_rates(frame), rates)
        for bad in (
            pd.DataFrame(),
            frame.drop(columns="JPY"),
            frame.assign(JPY=0),
            frame.assign(USD=2),
        ):
            with self.assertRaisesRegex(ValueError, "FX"):
                get_latest_rates(bad)

    def test_order_series_names(self):
        order_series_names = self.cr.order_series_names
        PORTFOLIO_SERIES_KEY = self.cr.PORTFOLIO_SERIES_KEY

        # PORTFOLIO_SERIES_KEY should always be first, rest sorted
        names = ['Z', 'A', PORTFOLIO_SERIES_KEY, 'C']
        expected = [PORTFOLIO_SERIES_KEY, 'A', 'C', 'Z']
        self.assertEqual(order_series_names(names), expected)

        # Without PORTFOLIO_SERIES_KEY
        names = ['Z', 'A', 'C']
        expected = ['A', 'C', 'Z']
        self.assertEqual(order_series_names(names), expected)

        # Empty list
        self.assertEqual(order_series_names([]), [])

    def test_compute_cagr(self):
        compute_cagr = self.cr.compute_cagr

        # Happy paths
        # 1 year doubling = 100%
        self.assertAlmostEqual(compute_cagr([{"value": 100}, {"value": 200}], 1), 1.0)
        # 2 year quadrupling = 100%
        self.assertAlmostEqual(compute_cagr([{"value": 100}, {"value": 400}], 2), 1.0)
        # fractional years
        self.assertAlmostEqual(compute_cagr([{"value": 100}, {"value": 150}], 0.5), 1.25)

        # Additional Happy path
        series = [{'value': 100}, {'value': 150}, {'value': 200}]
        # (200/100)^(1/2) - 1 = 2^0.5 - 1 = 1.41421356 - 1 = 0.41421356
        self.assertAlmostEqual(compute_cagr(series, 2), 0.41421356237309515)

        # Edge cases and error conditions
        # empty series
        self.assertIsNone(compute_cagr([], 1))
        # series length < 2
        self.assertIsNone(compute_cagr([{"value": 100}], 1))
        # years <= 0
        self.assertIsNone(compute_cagr([{"value": 100}, {"value": 200}], 0))
        self.assertIsNone(compute_cagr([{"value": 100}, {"value": 200}], -1))
        # start_val <= 0
        self.assertIsNone(compute_cagr([{"value": 0}, {"value": 200}], 1))
        self.assertIsNone(compute_cagr([{"value": -100}, {"value": 200}], 1))
        # end_val <= 0
        self.assertIsNone(compute_cagr([{"value": 100}, {"value": 0}], 1))
        self.assertIsNone(compute_cagr([{"value": 100}, {"value": -200}], 1))

    def test_render_box_table(self):
        render_box_table = self.cr.render_box_table

        table, width = render_box_table(
            title='TEST',
            headers=['Col1', 'Col2'],
            rows=[['Val1', 'Val2'], ['A', 'B']],
            alignments=['left', 'right'],
        )

        expected_table = (
            "+------+------+\n"
            "|     TEST    |\n"
            "+------+------+\n"
            "| Col1 | Col2 |\n"
            "+======+======+\n"
            "| Val1 | Val2 |\n"
            "| A    |    B |\n"
            "+------+------+"
        )
        self.assertEqual(table, expected_table)
        self.assertEqual(width, 15)

        # Edge cases
        # Empty rows and headers
        empty_table, empty_width = render_box_table()
        self.assertEqual(empty_table, "")
        self.assertEqual(empty_width, 0)

        # Empty table with title
        empty_table_title, empty_width_title = render_box_table(title="TITLE")
        self.assertEqual(empty_table_title, "")
        self.assertEqual(empty_width_title, 5)

        # Width hint
        table_hint, width_hint = render_box_table(headers=['A'], rows=[['1']], width_hint=10)
        expected_hint = "+--------+\n" "| A      |\n" "+========+\n" "| 1      |\n" "+--------+"
        self.assertEqual(table_hint, expected_hint)
        self.assertEqual(width_hint, 10)

        # Long title expands columns evenly and keeps all borders aligned with padding
        long_title = 'PERFORMANCE CAGR (2020-06-25 → 2026-12-31, 6.52y)'
        long_table, long_width = render_box_table(
            title=long_title,
            headers=['Series', 'Total Return (%)', 'CAGR (%)'],
            rows=[['^LZ', '252.56%', '21.33%']],
            alignments=['left', 'right', 'right'],
        )
        long_lines = long_table.splitlines()
        self.assertEqual(long_width, len(long_title) + 4)
        self.assertEqual({len(line) for line in long_lines}, {long_width})
        self.assertEqual(long_lines[1], f'| {long_title} |')
        self.assertEqual(
            long_lines[0],
            '+-------------+----------------------+--------------+',
        )

        # Long title overrides smaller width_hint
        hint_table, hint_width = render_box_table(
            title='A VERY LONG TITLE',
            headers=['A', 'B'],
            rows=[['1', '2']],
            width_hint=10,
        )
        self.assertEqual(hint_width, len('A VERY LONG TITLE') + 4)
        self.assertEqual({len(line) for line in hint_table.splitlines()}, {hint_width})

        # Title that only fits without spaces expands to keep 1-space padding on both sides
        tight_title = '1234567890123'
        tight_table, tight_width = render_box_table(
            title=tight_title,
            headers=['Col1', 'Col2'],
            rows=[['a', 'b']],
        )
        self.assertEqual(tight_width, len(tight_title) + 4)
        self.assertEqual(tight_table.splitlines()[1], f'| {tight_title} |')
        self.assertEqual({len(line) for line in tight_table.splitlines()}, {tight_width})

        # Incorrect number of columns in row
        with self.assertRaises(ValueError):
            render_box_table(headers=['Col1', 'Col2'], rows=[['Val1']])

    def test_normalize_symbol_index(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import pandas as pd

        df = pd.DataFrame({'price': [150.0, 200.0]}, index=['AAPL', 'BRK-B'])
        res = self.cr.normalize_symbol_index(df)

        self.assertEqual(res.index.tolist(), ['AAPL', 'BRKB'])
        self.assertEqual(res['display_symbol'].tolist(), ['AAPL', 'BRK-B'])
        self.assertNotIn('shares', res.columns)

        df_with_shares = pd.DataFrame({'shares': [10, 20]}, index=['AAPL', 'BRK-B'])
        res2 = self.cr.normalize_symbol_index(df_with_shares)
        self.assertIn('broker_shares', res2.columns)
        self.assertNotIn('shares', res2.columns)

        # Test empty df
        empty_df = pd.DataFrame()
        self.assertTrue(self.cr.normalize_symbol_index(empty_df).empty)

    def test_build_fx_json(self):
        SUPPORTED_CURRENCIES = self.cr.SUPPORTED_CURRENCIES
        if not self.has_pandas:
            # Mock the DataFrame and its methods
            mock_df = MagicMock()
            mock_subset = MagicMock()
            mock_copy = MagicMock()
            mock_index = MagicMock()

            mock_df.__getitem__.return_value = mock_subset
            mock_subset.copy.return_value = mock_copy
            mock_copy.index = mock_index

            # Mock strftime and to_dict
            mock_index.strftime.return_value = ['2023-01-01', '2023-01-02']
            mock_copy.to_dict.return_value = {
                '2023-01-01': {'USD': 1.0, 'CNY': 6.9, 'JPY': 130.0, 'KRW': 1200.0},
                '2023-01-02': {'USD': 1.0, 'CNY': 7.0, 'JPY': 131.0, 'KRW': 1210.0},
            }

            res = self.cr.build_fx_json(mock_df)

            # Verify mock calls
            mock_df.__getitem__.assert_called_with(SUPPORTED_CURRENCIES)
            mock_index.strftime.assert_called_with('%Y-%m-%d')
            mock_copy.to_dict.assert_called_with(orient='index')

            self.assertEqual(res['base'], 'USD')
            self.assertEqual(res['currencies'], SUPPORTED_CURRENCIES)
            self.assertEqual(
                res['rates']['2023-01-01'], {'USD': 1.0, 'CNY': 6.9, 'JPY': 130.0, 'KRW': 1200.0}
            )
        else:
            import pandas as pd

            fx_df = pd.DataFrame(
                {
                    'date': pd.to_datetime(['2023-01-01', '2023-01-02']),
                    'USD': [1.0, 1.0],
                    'CNY': [6.9, 7.0],
                    'JPY': [130.0, 131.0],
                    'KRW': [1200.0, 1210.0],
                }
            ).set_index('date')

            res = self.cr.build_fx_json(fx_df)
            self.assertEqual(res['base'], 'USD')
            self.assertEqual(res['currencies'], SUPPORTED_CURRENCIES)
            self.assertEqual(
                res['rates']['2023-01-01'], {'USD': 1.0, 'CNY': 6.9, 'JPY': 130.0, 'KRW': 1200.0}
            )

    def test_compute_returns(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import pandas as pd

        points = [
            {'date': '2023-01-01', 'value': 100.0},
            {'date': '2023-01-02', 'value': 105.0},
            {'date': '2023-01-03', 'value': 102.9},
        ]

        # Daily
        res_daily = self.cr.compute_returns(points, 'daily')
        self.assertTrue(isinstance(res_daily, pd.Series))
        self.assertAlmostEqual(res_daily.iloc[0], 0.05)
        self.assertAlmostEqual(res_daily.iloc[1], -0.02)

        # Monthly
        points_monthly = [
            {'date': '2023-01-31', 'value': 100.0},
            {'date': '2023-02-28', 'value': 110.0},
            {'date': '2023-03-31', 'value': 104.5},
        ]
        res_monthly = self.cr.compute_returns(points_monthly, 'monthly')
        self.assertAlmostEqual(res_monthly['2023-02'], 0.1)
        self.assertAlmostEqual(res_monthly['2023-03'], -0.05)

        # Annual
        points_annual = [
            {'date': '2022-12-31', 'value': 100.0},
            {'date': '2023-12-31', 'value': 120.0},
            {'date': '2024-12-31', 'value': 150.0},
        ]
        res_annual = self.cr.compute_returns(points_annual, 'annual')
        self.assertAlmostEqual(res_annual['2023'], 0.2)
        self.assertAlmostEqual(res_annual['2024'], 0.25)

        # Empty
        self.assertTrue(self.cr.compute_returns([], 'daily').empty)

    def test_calculate_annual_returns(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        points = [
            {'date': '2022-12-31', 'value': 100.0},
            {'date': '2023-12-31', 'value': 120.0},
            {'date': '2024-12-31', 'value': 150.0},
        ]
        series_map = {'^LZ': points}
        res = self.cr.calculate_annual_returns(series_map)
        self.assertIn("2023", res)
        self.assertIn("20.00%", res)
        self.assertIn("2024", res)
        self.assertIn("25.00%", res)

        self.assertEqual(
            self.cr.calculate_annual_returns({}), "Return breakdown unavailable: no annual data."
        )

    def test_calculate_ratios(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        points = [{'date': f'2023-01-{i:02d}', 'value': 100.0 * (1.001**i)} for i in range(1, 31)]
        series_map = {'^LZ': points}

        with patch.object(self.cr, 'load_rf_rates', return_value=None):
            res = self.cr.calculate_ratios(series_map)
        self.assertIn("RISK RATIOS", res)
        self.assertIn("^LZ", res)
        self.assertIn("4.0% risk-free rate", res)
        self.assertIn("N/A", res)

    def test_calculate_ratios_weekday_filtering_and_nonzero_rf(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import pandas as pd

        # Create 20 weekdays with alternating returns, then ffill across weekends
        bdays = pd.bdate_range('2025-01-01', periods=20)
        rets = [0.01 if i % 2 == 0 else -0.005 for i in range(19)]
        vals = [100.0]
        for r in rets:
            vals.append(vals[-1] * (1.0 + r))
        wk_series = pd.Series(vals, index=bdays)
        cal_series = wk_series.reindex(pd.date_range(bdays[0], bdays[-1], freq='D')).ffill()

        wk_points = [
            {'date': d.strftime('%Y-%m-%d'), 'value': float(v)} for d, v in wk_series.items()
        ]
        cal_points = [
            {'date': d.strftime('%Y-%m-%d'), 'value': float(v)} for d, v in cal_series.items()
        ]

        out_wk = self.cr.calculate_ratios({'^LZ': wk_points}, risk_free_rate=0.04)
        out_cal = self.cr.calculate_ratios({'^LZ': cal_points}, risk_free_rate=0.04)
        self.assertEqual(out_wk, out_cal)

        # Custom rf=0.0 produces higher Sharpe than default rf=0.04
        wk_ret = self.cr._compute_weekday_daily_returns(cal_points)
        m_default = self.cr._compute_series_ratios(wk_ret, None, 0.04)
        m_zero = self.cr._compute_series_ratios(wk_ret, None, 0.0)
        self.assertIsNotNone(m_default['sharpe'])
        self.assertIsNotNone(m_zero['sharpe'])
        self.assertGreater(m_zero['sharpe'], m_default['sharpe'])
        # Full-sample semi-deviation on positive-drift mixed series yields Sortino > Sharpe
        self.assertIsNotNone(m_default['sortino'])
        self.assertGreater(m_default['sortino'], m_default['sharpe'])

    def test_calculate_ratios_capm_beta_alpha_and_ir(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import numpy as np
        import pandas as pd

        rng = np.random.default_rng(101)
        bdays = pd.bdate_range('2024-01-02', periods=62).difference(
            pd.to_datetime(['2024-01-15', '2024-02-19'])
        )
        rf_daily = 0.04 / 252.0
        r_m = rng.normal(0.0005, 0.01, size=59)
        # Construct r_p = rf_daily + 0.0002 + 1.5 * (r_m - rf_daily) + tiny orthogonal noise
        eps = rng.normal(0.0, 0.0005, size=59)
        eps = eps - eps.mean()
        eps = eps - (np.dot(eps, r_m - r_m.mean()) / np.dot(r_m - r_m.mean(), r_m - r_m.mean())) * (
            r_m - r_m.mean()
        )
        r_p = rf_daily + 0.0002 + 1.5 * (r_m - rf_daily) + eps

        def to_pts(rets):
            v = [100.0]
            for r in rets:
                v.append(v[-1] * (1.0 + float(r)))
            return [
                {'date': d.strftime('%Y-%m-%d'), 'value': val}
                for d, val in zip(bdays, v, strict=False)
            ]

        series_map = {'^LZ': to_pts(r_p), '^GSPC': to_pts(r_m)}
        wk_p = self.cr._compute_weekday_daily_returns(series_map['^LZ'])
        wk_m = self.cr._compute_weekday_daily_returns(series_map['^GSPC'])

        m_p = self.cr._compute_series_ratios(wk_p, wk_m, 0.04)
        self.assertAlmostEqual(m_p['beta'], 1.50, places=2)
        self.assertAlmostEqual(m_p['alpha'], 0.0002 * 252, places=3)
        self.assertIsNotNone(m_p['info_ratio'])
        self.assertIsNotNone(m_p['psr'])
        self.assertGreater(m_p['psr'], 0.5)

        m_m = self.cr._compute_series_ratios(wk_m, wk_m, 0.04)
        self.assertAlmostEqual(m_m['beta'], 1.0, places=6)
        self.assertAlmostEqual(m_m['alpha'], 0.0, places=6)
        self.assertIsNone(m_m['info_ratio'])
        self.assertIsNotNone(m_m['psr'])

        table = self.cr.calculate_ratios(series_map, risk_free_rate=0.04, benchmark_key="^GSPC")
        self.assertIn("PSR(>0)", table)
        self.assertIn("1.50", table)
        self.assertIn("+5.04%", table)

    def test_weekend_only_series_cannot_supply_trading_returns(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        points = [
            {'date': '2025-01-04', 'value': 100.0},
            {'date': '2025-01-05', 'value': 110.0},
        ]

        returns = self.cr._compute_weekday_daily_returns(points)

        self.assertTrue(returns.empty)

    def test_us_sessions_and_rates_use_only_available_observations(self):
        import pandas as pd

        days = pd.to_datetime(['2026-01-16', '2026-01-19', '2026-01-20', '2026-01-22'])
        points = [dict(date=d, value=v) for d, v in zip(days, [100, 200, 102, 112], strict=True)]
        returns = self.cr._compute_weekday_daily_returns(points)
        self.assertEqual(returns.index.tolist(), [days[2]])
        self.assertAlmostEqual(returns.iloc[0], 0.02)
        rates = pd.Series([0.03, 0.05], index=days[[1, 3]])
        aligned = self.cr._resolve_daily_rf(days[[0, 2, 3]], rates)
        self.assertEqual(
            aligned.tolist(), [self.cr.DEFAULT_RISK_FREE_RATE / 252, 0.03 / 252, 0.03 / 252]
        )

    def test_constant_benchmark_and_disjoint_dates_return_no_relative_metrics(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import pandas as pd

        portfolio = pd.Series(
            [0.01, -0.01, 0.02], index=pd.date_range('2025-01-01', periods=3), name='portfolio'
        )
        constant_benchmark = pd.Series([0.0, 0.0, 0.0], index=portfolio.index, name='benchmark')
        disjoint_benchmark = pd.Series(
            [0.01, 0.02], index=pd.date_range('2025-02-01', periods=2), name='benchmark'
        )

        constant_metrics = self.cr._compute_relative_metrics(portfolio, constant_benchmark, 0.04)
        disjoint_metrics = self.cr._compute_relative_metrics(portfolio, disjoint_benchmark, 0.04)

        self.assertIsNone(constant_metrics[0])
        self.assertIsNone(constant_metrics[1])
        self.assertIsNotNone(constant_metrics[2])
        self.assertEqual(disjoint_metrics, (None, None, None))

    def test_calculate_stats(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import pandas as pd

        # Test calculate_stats directly with real pandas
        mock_transactions = pd.DataFrame(
            {
                'trade_date': ['2023-01-01', '2023-01-02'],
                'security': ['AAPL', 'AAPL'],
                'order_type': ['buy', 'sell'],
                'trade_value': [1500.0, 1600.0],
                'executed_price': [150.0, 160.0],
                'adjusted_quantity': [10.0, 10.0],
            }
        )

        with patch(
            'scripts.ratios.calculate_ratios.pd.read_parquet', return_value=mock_transactions
        ):
            with patch.object(self.cr, 'DATA_DIR', new_callable=MagicMock):
                res_text, res_json = self.cr.calculate_stats({'USD': 1.0})

                self.assertIn("TRANSACTION STATS", res_text)
                self.assertEqual(res_json['counts']['total_transactions'], 2)
                self.assertEqual(res_json['counts']['buy_orders'], 1)
                self.assertEqual(res_json['counts']['sell_orders'], 1)
                self.assertEqual(res_json['currency_values']['USD']['realized_gain'], 100.0)
                self.assertEqual(res_json['currency_values']['USD']['net_contributions'], -100.0)

                mock_transactions.loc[1, "adjusted_quantity"] = 10.001
                _, dust = self.cr.calculate_stats({"USD": 1.0, "JPY": 100}, {"JPY": -8000.0})
                self.assertEqual(dust["accounting"]["unmatchedDustSales"], 1)
                self.assertEqual(dust["currency_values"]["JPY"]["net_contributions"], -8000.0)
                mock_transactions.loc[1, "adjusted_quantity"] = 11
                with self.assertRaisesRegex(ValueError, "FIFO"):
                    self.cr.calculate_stats({"USD": 1.0})

    def test_calculate_holdings(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")

        # Mock empty case
        with patch.object(self.cr.Path, 'exists', return_value=False):
            res_text, res_json = self.cr.calculate_holdings({'USD': 1.0})
            self.assertEqual(res_text, "No current holdings.")
            self.assertEqual(res_json, {})

    def test_holdings_use_the_same_split_units_as_the_ledger(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder, patch.object(self.cr, 'DATA_DIR', Path(folder)):
            root = Path(folder)
            (root / 'transactions.csv').write_text(
                'Trade Date,Order Type,Security,Quantity,Executed Price\n'
                '01/02/2024,Buy,ABC-A,10,10\n'
                '01/03/2024,Sell,ABC-A,3,20\n'
            )
            (root / 'split_history.csv').write_text(
                'Symbol,Split Date,Split Ratio,Split Multiplier\n'
                'ABC-A,2024-01-03,1:2,0.5\nABCA,2024-01-03,2:4,0.5\n'
            )
            (root / 'holdings_details.json').write_text('{"ABC-A":{"shares":2,"average_price":20}}')
            _, snapshot = self.cr.calculate_holdings({'USD': 1, 'CNY': 7})
            self.assertEqual(snapshot['USD'][0]['shares'], 2)
            self.assertEqual(snapshot['CNY'][0]['total_cost'], 280)

    def test_get_performance_series(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import pandas as pd

        # Mock pd.read_parquet
        mock_prices = pd.DataFrame(
            {'^AAPL': [100.0, 105.0]}, index=pd.to_datetime(['2023-01-01', '2023-01-02'])
        )
        mock_twrr = pd.DataFrame(
            {'value': [1.0, 1.05]}, index=pd.to_datetime(['2023-01-01', '2023-01-02'])
        )

        with (
            patch.object(self.cr, "read_price_indices", return_value=mock_prices),
            patch('scripts.ratios.calculate_ratios.pd.read_parquet', return_value=mock_twrr),
        ):

            res = self.cr.get_performance_series()
            self.assertIn(self.cr.PORTFOLIO_SERIES_KEY, res)
            self.assertIn('^AAPL', res)
            self.assertEqual(res['^AAPL'][0]['value'], 1.0)
            self.assertEqual(res['^AAPL'][1]['value'], 1.05)

    def test_calculate_cagr(self):
        calculate_cagr = self.cr.calculate_cagr
        PORTFOLIO_SERIES_KEY = self.cr.PORTFOLIO_SERIES_KEY

        # Test case: missing portfolio series
        res = calculate_cagr({})
        self.assertEqual(res, "CAGR unavailable: insufficient portfolio observations.")

        # Test case: insufficient observations
        res = calculate_cagr({PORTFOLIO_SERIES_KEY: [{'date': '2020-01-01', 'value': 100}]})
        self.assertEqual(res, "CAGR unavailable: insufficient portfolio observations.")

        # Test case: invalid measurement period (same day)
        res = calculate_cagr(
            {
                PORTFOLIO_SERIES_KEY: [
                    {'date': '2020-01-01', 'value': 100},
                    {'date': '2020-01-01', 'value': 200},
                ]
            }
        )
        self.assertEqual(res, "CAGR unavailable: invalid measurement period.")

        # Happy path testing
        if self.has_pandas:
            # Test case: valid measurement period, multiple series
            # One year exactly (roughly 365.25 days)
            series_map = {
                PORTFOLIO_SERIES_KEY: [
                    {'date': '2020-01-01', 'value': 100},
                    {'date': '2020-12-31', 'value': 200},
                ],
                '^SPX': [
                    {'date': '2020-01-01', 'value': 100},
                    {'date': '2020-12-31', 'value': 150},
                ],
            }
            res = calculate_cagr(series_map)

            # Check that expected strings appear in the result
            self.assertIn("PERFORMANCE CAGR", res)
            self.assertIn(PORTFOLIO_SERIES_KEY, res)
            self.assertIn("^SPX", res)
            # Portfolio return: 100 -> 200 = 100%
            self.assertIn("100.00%", res)
            # SPX return: 100 -> 150 = 50%
            self.assertIn("50.00%", res)
        else:
            # Mock pd.to_datetime behavior
            from datetime import datetime

            def mock_to_datetime(date_str):
                if isinstance(date_str, datetime):
                    return date_str
                return datetime.strptime(date_str, '%Y-%m-%d')

            self.mock_pd.to_datetime.side_effect = mock_to_datetime

            # Minimal happy path test with mocks
            series_map = {
                PORTFOLIO_SERIES_KEY: [
                    {'date': '2020-01-01', 'value': 100},
                    {'date': '2020-12-31', 'value': 200},
                ]
            }

            # Ensure years comparison works when pandas is mocked
            mock_years = MagicMock()
            mock_years.__le__.return_value = False
            mock_years.__gt__.return_value = True
            mock_years.days = 365

            with patch.object(self.cr.pd, 'to_datetime') as mock_dt:
                d1 = datetime(2020, 1, 1)
                d2 = datetime(2020, 12, 31)
                mock_dt.side_effect = [d1, d2]
                with patch.object(self.cr, 'compute_cagr', return_value=1.0):
                    res = calculate_cagr(series_map)

            self.assertIn("PERFORMANCE CAGR", res)
            self.assertIn(PORTFOLIO_SERIES_KEY, res)

    def test_time_varying_rf_series_and_load_rf_rates(self):
        if not self.has_pandas:
            self.skipTest("pandas is not available")
        import tempfile

        import pandas as pd

        bdays = pd.bdate_range('2024-01-02', periods=40)
        p_vals = [100.0 * (1.001**i) for i in range(40)]
        m_vals = [100.0 * (1.0005**i) for i in range(40)]
        series_map = {
            '^LZ': [
                {'date': d.strftime('%Y-%m-%d'), 'value': v}
                for d, v in zip(bdays, p_vals, strict=False)
            ],
            '^GSPC': [
                {'date': d.strftime('%Y-%m-%d'), 'value': v}
                for d, v in zip(bdays, m_vals, strict=False)
            ],
        }

        rf_low = pd.Series(0.005, index=bdays)
        table_low = self.cr.calculate_ratios(series_map, risk_free_rate=rf_low)
        table_high = self.cr.calculate_ratios(series_map, risk_free_rate=0.04)
        self.assertIn("historical ^IRX risk-free rate", table_low)
        self.assertIn("avg 0.50%", table_low)
        self.assertNotEqual(table_low, table_high)

        wk_p = self.cr._compute_weekday_daily_returns(series_map['^LZ'])
        wk_m = self.cr._compute_weekday_daily_returns(series_map['^GSPC'])
        m_low = self.cr._compute_series_ratios(wk_p, wk_m, rf_low)
        m_high = self.cr._compute_series_ratios(wk_p, wk_m, 0.04)
        self.assertGreater(m_low['sharpe'], m_high['sharpe'])

        # All-NaN RF series falls back to DEFAULT_RISK_FREE_RATE
        all_nan_rf = pd.Series([float('nan')] * len(bdays), index=bdays)
        resolved_fallback = self.cr._resolve_daily_rf(wk_p.index, all_nan_rf)
        self.assertAlmostEqual(
            float(resolved_fallback),
            self.cr.DEFAULT_RISK_FREE_RATE / self.cr.TRADING_DAYS_PER_YEAR,
        )

        # load_rf_rates handles missing, invalid, and valid CSVs
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            self.assertIsNone(self.cr.load_rf_rates(tmp / 'missing.csv'))

            bad_csv = tmp / 'bad.csv'
            bad_csv.write_text('foo,bar\n1,2\n', encoding='utf-8')
            self.assertIsNone(self.cr.load_rf_rates(bad_csv))

            good_csv = tmp / 'rf.csv'
            good_csv.write_text(
                'date,rf_annual\n2024-01-02,0.050000\n2024-01-03,0.051000\n',
                encoding='utf-8',
            )
            loaded = self.cr.load_rf_rates(good_csv)
            self.assertIsNotNone(loaded)
            self.assertEqual(len(loaded), 2)
            self.assertAlmostEqual(float(loaded.iloc[-1]), 0.051)


if __name__ == "__main__":
    unittest.main()
