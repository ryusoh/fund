"""Tests for the advisory Yahoo corporate-actions cross-check and split dedup."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Dict

import pytest

from scripts.portfolio import corporate_actions as actions
from scripts.portfolio import reconcile_holdings as reconcile


def _split(day: str, ratio: str) -> reconcile.Split:
    return reconcile.Split(
        split_date=date.fromisoformat(day), factor=reconcile.parse_split_ratio(ratio), ratio=ratio
    )


class TestCanonicalRatio:
    def test_strips_whitespace(self) -> None:
        assert actions.canonical_ratio(' 4 : 1 ') == '4:1'

    def test_rejects_non_ratio(self) -> None:
        with pytest.raises(actions.ActionsCacheError, match='Invalid split ratio'):
            actions.canonical_ratio('4-1')


class TestLoadActionsCache:
    def test_parses_valid_cache(self, tmp_path: Path) -> None:
        cache = tmp_path / 'actions.json'
        cache.write_text(
            json.dumps(
                {
                    'ANET': [
                        {
                            'kind': 'split',
                            'ex_date': '2024-12-04',
                            'ratio': '4:1',
                        }
                    ]
                }
            )
        )

        parsed = actions.load_actions_cache(cache)

        assert parsed['ANET'][0].kind == 'split'
        assert parsed['ANET'][0].ex_date == date(2024, 12, 4)
        assert parsed['ANET'][0].ratio == '4:1'

    def test_rejects_malformed_inputs(self, tmp_path: Path) -> None:
        cache = tmp_path / 'actions.json'

        cache.write_text('not json', encoding='utf-8')
        with pytest.raises(actions.ActionsCacheError, match='JSON'):
            actions.load_actions_cache(cache)

        cache.write_text(json.dumps(['not', 'a', 'dict']), encoding='utf-8')
        with pytest.raises(actions.ActionsCacheError, match='object'):
            actions.load_actions_cache(cache)

        cache.write_text(json.dumps({'A': [{'kind': 'merger'}]}), encoding='utf-8')
        with pytest.raises(actions.ActionsCacheError, match='unknown kind'):
            actions.load_actions_cache(cache)

        cache.write_text(
            json.dumps({'A': [{'kind': 'split', 'ex_date': 'bogus'}]}), encoding='utf-8'
        )
        with pytest.raises(actions.ActionsCacheError, match='invalid ex_date'):
            actions.load_actions_cache(cache)

    def test_missing_cache_raises_file_not_found(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            actions.load_actions_cache(tmp_path / 'absent.json')


class TestCompareActions:
    def test_anet_nvda_agreements_and_schd_date_mismatch(self) -> None:
        local = {
            'ANET': [_split('2021-11-18', '4:1'), _split('2024-12-04', '4:1')],
            'NVDA': [_split('2021-07-20', '4:1'), _split('2024-06-10', '10:1')],
            'SCHD': [_split('2024-10-10', '3:1')],
        }
        yahoo = {
            'ANET': [
                actions.YahooAction('ANET', 'split', date(2021, 11, 18), '4:1'),
                actions.YahooAction('ANET', 'split', date(2024, 12, 4), '4:1'),
            ],
            'NVDA': [
                actions.YahooAction('NVDA', 'split', date(2021, 7, 20), '4:1'),
                actions.YahooAction('NVDA', 'split', date(2024, 6, 10), '10:1'),
            ],
            'SCHD': [actions.YahooAction('SCHD', 'split', date(2024, 10, 11), '3:1')],
        }

        report = actions.compare_actions(local, yahoo)

        matches = [c for c in report.comparisons if c.status == actions.STATUS_MATCH]
        mismatches = [c for c in report.comparisons if c.status == actions.STATUS_DATE_MISMATCH]
        assert len(matches) == 4
        assert len(mismatches) == 1
        schd = mismatches[0]
        assert schd.ticker == 'SCHD'
        assert schd.local_date == date(2024, 10, 10)
        assert schd.yahoo_date == date(2024, 10, 11)

    def test_reverse_split_and_local_only_yahoo_only(self) -> None:
        local = {'TUP': [_split('2024-06-17', '1:10')]}
        yahoo = {
            'TUP': [actions.YahooAction('TUP', 'split', date(2024, 6, 17), '1:10')],
            'NEWCO': [actions.YahooAction('NEWCO', 'split', date(2025, 1, 2), '2:1')],
        }

        report = actions.compare_actions(local, yahoo)

        by_status: Dict[str, list] = {}
        for item in report.comparisons:
            by_status.setdefault(item.status, []).append(item)
        assert [c.ratio for c in by_status[actions.STATUS_MATCH]] == ['1:10']
        assert by_status.get(actions.STATUS_LOCAL_ONLY, []) == []
        assert [(c.ticker, c.ratio) for c in by_status[actions.STATUS_YAHOO_ONLY]] == [
            ('NEWCO', '2:1')
        ]

    def test_local_only_reported(self) -> None:
        local = {'OLD': [_split('2020-01-01', '2:1')]}
        report = actions.compare_actions(local, {})
        assert [c.status for c in report.comparisons] == [actions.STATUS_LOCAL_ONLY]

    def test_dividends_excluded_and_complex_quarantined(self) -> None:
        yahoo = {
            'ABC': [
                actions.YahooAction('ABC', 'dividend', date(2024, 3, 1)),
                actions.YahooAction(
                    'ABC', 'complex', date(2023, 11, 1), description='spin-off of XYZ'
                ),
                actions.YahooAction('ABC', 'split', date(2024, 6, 1), 'not-a-ratio'),
                actions.YahooAction('ABC', 'split', date(2024, 6, 1), None),
            ]
        }

        report = actions.compare_actions({}, yahoo)

        assert report.comparisons == []
        assert [action.kind for action in report.quarantined] == [
            'complex',
            'split',
            'split',
        ]
        assert report.quarantined[0].description == 'spin-off of XYZ'

    def test_zero_factor_ratio_quarantined(self) -> None:
        yahoo = {'ABC': [actions.YahooAction('ABC', 'split', date(2024, 6, 1), '0:1')]}
        report = actions.compare_actions({}, yahoo)
        assert len(report.quarantined) == 1
        assert report.comparisons == []


class TestMain:
    def test_compare_cli_json_exit_zero(
        self, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        cache = tmp_path / 'actions.json'
        cache.write_text(
            json.dumps({'ANET': [{'kind': 'split', 'ex_date': '2024-12-04', 'ratio': '4:1'}]}),
            encoding='utf-8',
        )
        splits = tmp_path / 'splits.csv'
        splits.write_text('Symbol,Split Date,Split Ratio\nANET,2024-12-04,4:1\n', encoding='utf-8')

        exit_code = actions.main(
            ['compare', '--cache', str(cache), '--splits', str(splits), '--json']
        )

        assert exit_code == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload['comparisons'][0]['status'] == actions.STATUS_MATCH

    def test_compare_cli_malformed_cache_exit_two(self, tmp_path: Path) -> None:
        cache = tmp_path / 'actions.json'
        cache.write_text('not json', encoding='utf-8')
        splits = tmp_path / 'splits.csv'
        splits.write_text('Symbol,Split Date,Split Ratio\n', encoding='utf-8')

        assert actions.main(['compare', '--cache', str(cache), '--splits', str(splits)]) == 2


class TestSplitDeduplication:
    def test_duplicate_split_rows_apply_once(self, tmp_path: Path) -> None:
        splits_file = tmp_path / 'splits.csv'
        splits_file.write_text(
            'Symbol,Split Date,Split Ratio\n' 'XYZ,2026-01-03,2:1\n' 'XYZ,2026-01-03,2:1\n',
            encoding='utf-8',
        )

        splits = reconcile.load_splits(splits_file)

        assert len(splits['XYZ']) == 1

    def test_distinct_ratios_same_date_both_apply(self, tmp_path: Path) -> None:
        splits_file = tmp_path / 'splits.csv'
        splits_file.write_text(
            'Symbol,Split Date,Split Ratio\n' 'XYZ,2026-01-03,2:1\n' 'XYZ,2026-01-03,3:1\n',
            encoding='utf-8',
        )

        splits = reconcile.load_splits(splits_file)

        assert len(splits['XYZ']) == 2


class TestDripAndCashInLieu:
    def _write_ledger(self, path: Path, rows: str) -> None:
        path.write_text(
            'Trade Date,Order Type,Security,Quantity,Executed Price,Fee,Cashflow Type,Lot ID,Lot Allocations\n'
            + rows,
            encoding='utf-8',
        )

    def test_drip_internal_buy_creates_lot_with_zero_cashflow(self, tmp_path: Path) -> None:
        ledger = tmp_path / 'transactions.csv'
        self._write_ledger(
            ledger,
            '01/01/2026,Buy,XYZ,10,100,,,lot_a,\n' '02/01/2026,Buy,XYZ,2,50,,Internal,lot_drip,\n',
        )

        transactions = reconcile.load_transactions(ledger)
        positions = reconcile.replay_lots(transactions, {})

        assert positions['XYZ'].lots['lot_drip'].quantity == Decimal('2')
        assert positions['XYZ'].lots['lot_drip'].total_cost == Decimal('100')

    def test_cash_in_lieu_internal_sell_consumes_allocated_lot(self, tmp_path: Path) -> None:
        ledger = tmp_path / 'transactions.csv'
        self._write_ledger(
            ledger,
            '01/01/2026,Buy,XYZ,10,100,,,lot_a,\n' '02/01/2026,Sell,XYZ,1,7.5,,Internal,,lot_a:1\n',
        )

        transactions = reconcile.load_transactions(ledger)
        positions = reconcile.replay_lots(transactions, {})

        lot = positions['XYZ'].lots['lot_a']
        assert lot.quantity == Decimal('9')
        assert lot.total_cost == Decimal('900')

    def test_drip_flow_through_step01_and_step05_is_zero_cashflow(self, tmp_path: Path) -> None:
        import importlib.util
        import sys

        ledger = tmp_path / 'transactions.csv'
        self._write_ledger(
            ledger,
            '01/01/2026,Buy,XYZ,10,100,5,External,lot_a,\n'
            '02/01/2026,Buy,XYZ,2,50,0,Internal,lot_drip,\n'
            '03/01/2026,Sell,XYZ,1,7.5,0,Internal,,lot_a:1\n',
        )
        twrr_dir = Path(__file__).resolve().parent.parent.parent / 'scripts' / 'twrr'

        def load_step(name):
            utils_spec = importlib.util.spec_from_file_location(
                f'p5d_utils_{name}', twrr_dir / 'utils.py'
            )
            twrr_utils = importlib.util.module_from_spec(utils_spec)
            utils_spec.loader.exec_module(twrr_utils)
            spec = importlib.util.spec_from_file_location(f'p5d_{name}', twrr_dir / f'{name}.py')
            module = importlib.util.module_from_spec(spec)
            previous = sys.modules.get('utils')
            sys.modules['utils'] = twrr_utils
            try:
                spec.loader.exec_module(module)
            finally:
                if previous is None:
                    del sys.modules['utils']
                else:
                    sys.modules['utils'] = previous
            return module

        step01 = load_step('step01_load_transactions')
        step05 = load_step('step05_cashflows')
        step01.RAW_TRANSACTIONS_PATH = ledger

        df = step01.clean_transactions(step01.load_transactions())
        daily = step05.compute_cashflows(df)

        import pandas as pd

        assert daily.loc[pd.Timestamp('2026-01-01')] == -1005.0
        assert daily.loc[pd.Timestamp('2026-02-01')] == 0.0
        assert daily.loc[pd.Timestamp('2026-03-01')] == 0.0
