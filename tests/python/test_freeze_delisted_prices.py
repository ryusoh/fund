"""Regression tests for scripts/twrr/freeze_delisted_prices.py."""

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

spec = importlib.util.spec_from_file_location(
    'freeze_delisted_under_test', PROJECT_ROOT / 'scripts' / 'twrr' / 'freeze_delisted_prices.py'
)
assert spec is not None and spec.loader is not None
freeze_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freeze_mod)


def test_is_usable_history_rejects_flatlined_and_truncated_series():
    dates = pd.date_range('2023-01-01', periods=5, freq='D')
    flat = pd.Series([55.0] * 5, index=dates)
    varying = pd.Series([50.0, 51.0, 52.0, 53.0, 54.0], index=dates)

    assert freeze_mod._is_usable_history(None) is False
    assert freeze_mod._is_usable_history(pd.Series(dtype='float64')) is False
    assert freeze_mod._is_usable_history(flat) is False
    assert (
        freeze_mod._is_usable_history(varying, min_required_date=pd.Timestamp('2023-01-01')) is True
    )
    assert (
        freeze_mod._is_usable_history(varying, min_required_date=pd.Timestamp('2022-12-01'))
        is False
    )


def test_main_without_search_history_rejects_flatlined_head(tmp_path, capsys):
    override_path = tmp_path / 'overrides.parquet'
    raw_head = {'CTRA': {'2020-06-25': 32.56, '2020-06-26': 32.56}}
    with (
        patch.object(freeze_mod, 'OVERRIDE_PATH', override_path),
        patch.object(freeze_mod, 'load_committed_raw_prices', return_value=raw_head),
        patch.object(freeze_mod, '_load_first_trade_dates', return_value={}),
    ):
        rc = freeze_mod.main(['CTRA'])

    assert rc == 1
    out = capsys.readouterr().out
    assert '--search-history' in out
    assert not override_path.exists()


def test_find_last_good_series_skips_flatlined_and_truncated_commits():
    # Mirror ROKU's real decay: HEAD has 2 rows, mid commit has 80 truncated rows
    # (starting after first trade date 2023-07-31), oldest commit has full varying history.
    rev_head = 'aaaa1111'
    rev_truncated = 'bbbb2222'
    rev_good = 'cccc3333'

    payload_head = json.dumps({'ROKU': {'2026-11-06': 160.52, '2026-11-09': 160.52}}).encode()
    payload_truncated = json.dumps(
        {
            'ROKU': {
                d.strftime('%Y-%m-%d'): 100.0 + i
                for i, d in enumerate(pd.date_range('2026-07-17', periods=80, freq='D'))
            }
        }
    ).encode()
    payload_good = json.dumps(
        {
            'ROKU': {
                d.strftime('%Y-%m-%d'): 80.0 + i
                for i, d in enumerate(pd.date_range('2023-07-01', periods=50, freq='D'))
            }
        }
    ).encode()

    def fake_run(cmd, **kwargs):
        class Result:
            def __init__(self, stdout):
                self.stdout = stdout

        if cmd[:3] == ['git', 'log', '--format=%H']:
            return Result(f'{rev_head}\n{rev_truncated}\n{rev_good}\n')
        spec_arg = cmd[2]
        if spec_arg.startswith(rev_head):
            return Result(payload_head)
        if spec_arg.startswith(rev_truncated):
            return Result(payload_truncated)
        if spec_arg.startswith(rev_good):
            return Result(payload_good)
        raise AssertionError(f'Unexpected git cmd: {cmd}')

    with patch.object(freeze_mod.subprocess, 'run', side_effect=fake_run):
        found = freeze_mod.find_last_good_series(
            ['ROKU'], first_trade_dates={'ROKU': pd.Timestamp('2023-07-31')}
        )

    assert 'ROKU' in found
    assert len(found['ROKU']) == 50
    assert found['ROKU'].index.min() == pd.Timestamp('2023-07-01')


def test_refreezing_purges_stale_weekend_override_rows(tmp_path):
    override_path = tmp_path / 'overrides.parquet'
    # Existing overrides have stale weekend/holiday rows for CTRA plus valid rows for BKI
    stale_overrides = pd.DataFrame(
        {
            'date': pd.to_datetime(['2026-07-04', '2026-07-05', '2026-07-06', '2023-07-11']),
            'ticker': ['CTRA', 'CTRA', 'CTRA', 'BKI'],
            'adj_close': [32.56, 32.56, 32.56, 36.5],
        }
    )
    stale_overrides.to_parquet(override_path)

    good_ctra = pd.Series(
        [25.0, 26.0], index=pd.to_datetime(['2023-07-11', '2023-07-12']), name='CTRA'
    )
    with (
        patch.object(freeze_mod, 'OVERRIDE_PATH', override_path),
        patch.object(freeze_mod, '_load_first_trade_dates', return_value={}),
        patch.object(freeze_mod, 'find_last_good_series', return_value={'CTRA': good_ctra}),
    ):
        rc = freeze_mod.main(['--search-history', 'CTRA'])

    assert rc == 0
    result = pd.read_parquet(override_path)
    ctra_rows = result[result['ticker'] == 'CTRA']
    assert len(ctra_rows) == 2
    assert set(ctra_rows['date'].dt.strftime('%Y-%m-%d')) == {'2023-07-11', '2023-07-12'}
    assert len(result[result['ticker'] == 'BKI']) == 1


def test_search_git_history_json_skips_json_loads_without_pending_ticker():
    rev_other = 'dddd4444'
    payload_other = json.dumps({'OTHER': {'2023-07-01': 10.0, '2023-07-02': 11.0}}).encode()

    def fake_run(cmd, **kwargs):
        class Result:
            def __init__(self, stdout):
                self.stdout = stdout

        if cmd[:3] == ['git', 'log', '--format=%H']:
            return Result(f'{rev_other}\n')
        return Result(payload_other)

    with (
        patch.object(freeze_mod.subprocess, 'run', side_effect=fake_run),
        patch.object(
            freeze_mod.json, 'loads', side_effect=AssertionError('should skip json.loads')
        ),
    ):
        found = freeze_mod._search_git_history_json(['CHX'], {})

    assert found == {}
