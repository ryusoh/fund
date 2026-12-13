"""Focused tests for portfolio-history backfill boundaries and data fetchers."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from scripts.data import backfill_portfolio_history as backfill


def _input_files(tmp_path: Path, currencies: str = '') -> tuple[Path, Path]:
    csv_path = tmp_path / 'history.csv'
    holdings_path = tmp_path / 'holdings.json'
    csv_path.write_text(
        f'date,value_usd{currencies}\n2025-06-05,100.0\n',
        encoding='utf-8',
    )
    holdings_path.write_text(json.dumps({'AAPL': {'shares': '2'}}), encoding='utf-8')
    return csv_path, holdings_path


def _prices(tickers, dates):
    return {ticker: {day: Decimal('10') for day in dates} for ticker in tickers}


def test_trading_dates_exclude_thanksgiving_but_include_adjacent_sessions():
    dates = backfill._compute_trading_dates(date(2025, 11, 26), date(2025, 11, 28))

    assert dates == [date(2025, 11, 26), date(2025, 11, 28)]


def test_future_start_date_does_not_fetch_or_rewrite_history(tmp_path: Path) -> None:
    csv_path, holdings_path = _input_files(tmp_path)
    original = csv_path.read_bytes()

    result = backfill.backfill_portfolio_history(
        date(2025, 6, 6),
        csv_path,
        holdings_path,
        price_fetcher=lambda *_: pytest.fail('price fetch should not run'),
        fx_fetcher=lambda *_: pytest.fail('FX fetch should not run'),
    )

    assert result.added_rows == []
    assert result.trading_dates == []
    assert csv_path.read_bytes() == original


def test_rerunning_backfill_with_existing_baseline_does_not_duplicate_dates(
    tmp_path: Path,
) -> None:
    csv_path, holdings_path = _input_files(tmp_path)

    def fetch_prices(tickers, dates):
        return _prices(tickers, dates)

    backfill.backfill_portfolio_history(
        date(2025, 6, 2),
        csv_path,
        holdings_path,
        price_fetcher=fetch_prices,
        fx_fetcher=lambda _currencies, dates: {day: {'USD': Decimal('1')} for day in dates},
    )
    after_first_run = csv_path.read_bytes()

    second_result = backfill.backfill_portfolio_history(
        date(2025, 6, 2),
        csv_path,
        holdings_path,
        price_fetcher=lambda *_: pytest.fail('completed backfill should not fetch again'),
        fx_fetcher=lambda *_: pytest.fail('completed backfill should not fetch again'),
    )

    rows = pd.read_csv(csv_path)
    assert second_result.added_rows == []
    assert second_result.trading_dates == []
    assert rows['date'].is_unique
    assert csv_path.read_bytes() == after_first_run


def test_missing_price_does_not_rewrite_history(tmp_path: Path) -> None:
    csv_path, holdings_path = _input_files(tmp_path)
    original = csv_path.read_bytes()

    with pytest.raises(ValueError, match='Missing prices for AAPL'):
        backfill.backfill_portfolio_history(
            date(2025, 6, 5),
            csv_path,
            holdings_path,
            price_fetcher=lambda _tickers, _dates: {'AAPL': {}},
            fx_fetcher=lambda _currencies, dates: {day: {'USD': Decimal('1')} for day in dates},
        )

    assert csv_path.read_bytes() == original


def test_missing_fx_rate_does_not_rewrite_history(tmp_path: Path) -> None:
    csv_path, holdings_path = _input_files(tmp_path, currencies=',value_cny')
    original = csv_path.read_bytes()

    with pytest.raises(ValueError, match='Missing FX rate for CNY'):
        backfill.backfill_portfolio_history(
            date(2025, 6, 5),
            csv_path,
            holdings_path,
            price_fetcher=_prices,
            fx_fetcher=lambda _currencies, dates: {day: {'USD': Decimal('1')} for day in dates},
        )

    assert csv_path.read_bytes() == original


def test_default_price_fetcher_maps_multi_ticker_close_columns(monkeypatch: pytest.MonkeyPatch):
    dates = [date(2025, 1, 2), date(2025, 1, 3)]
    columns = pd.MultiIndex.from_product([['Close'], ['MSFT', 'AAPL']])
    history = pd.DataFrame(
        [[20.0, 10.0], [22.0, 11.0]],
        columns=columns,
        index=pd.to_datetime(['2025-01-02', '2025-01-03']),
    )
    monkeypatch.setattr(backfill.yf, 'download', lambda *_args, **_kwargs: history)

    prices = backfill._default_price_fetcher(['AAPL', 'MSFT'], dates)

    assert prices == {
        'AAPL': {dates[0]: Decimal('10.0'), dates[1]: Decimal('11.0')},
        'MSFT': {dates[0]: Decimal('20.0'), dates[1]: Decimal('22.0')},
    }


def test_default_price_fetcher_filters_single_ticker_series_to_requested_dates(
    monkeypatch: pytest.MonkeyPatch,
):
    dates = [date(2025, 1, 2)]
    history = pd.DataFrame(
        {'Close': [9.0, 10.0, 11.0]},
        index=pd.to_datetime(['2025-01-01', '2025-01-02', '2025-01-03']),
    )
    monkeypatch.setattr(backfill.yf, 'download', lambda *_args, **_kwargs: history)

    prices = backfill._default_price_fetcher(['AAPL'], dates)

    assert prices == {'AAPL': {dates[0]: Decimal('10.0')}}


def test_default_price_fetcher_rejects_missing_ticker(monkeypatch: pytest.MonkeyPatch):
    dates = [date(2025, 1, 2)]
    columns = pd.MultiIndex.from_product([['Close'], ['AAPL', 'MSFT']])
    history = pd.DataFrame([[10.0, float('nan')]], columns=columns, index=pd.to_datetime(dates))
    monkeypatch.setattr(backfill.yf, 'download', lambda *_args, **_kwargs: history)

    with pytest.raises(ValueError, match='No historical price data returned for MSFT'):
        backfill._default_price_fetcher(['AAPL', 'MSFT'], dates)


def test_default_fx_fetcher_maps_symbols_and_sets_usd_to_one(monkeypatch: pytest.MonkeyPatch):
    dates = [date(2025, 1, 2)]
    columns = pd.MultiIndex.from_product([['Close'], ['USDJPY=X', 'USDCNY=X']])
    history = pd.DataFrame([[150.0, 7.2]], columns=columns, index=pd.to_datetime(dates))
    monkeypatch.setattr(backfill.yf, 'download', lambda *_args, **_kwargs: history)

    rates = backfill._default_fx_fetcher(['CNY', 'JPY'], dates)

    assert rates == {
        dates[0]: {'JPY': Decimal('150.0'), 'CNY': Decimal('7.2'), 'USD': Decimal('1.0')}
    }


@pytest.mark.parametrize('payload', [[], 'holdings', None])
def test_read_holdings_rejects_non_object_roots(tmp_path: Path, payload) -> None:
    path = tmp_path / 'holdings.json'
    path.write_text(json.dumps(payload), encoding='utf-8')

    with pytest.raises(ValueError, match='non-empty JSON object'):
        backfill._read_holdings(path)


@pytest.mark.parametrize(
    'holding',
    [
        {},
        {'shares': None},
        {'shares': True},
        {'shares': []},
        {'shares': {}},
        {'shares': 'not-a-number'},
    ],
)
def test_read_holdings_rejects_missing_or_unparseable_shares(tmp_path: Path, holding: dict) -> None:
    path = tmp_path / 'holdings.json'
    path.write_text(json.dumps({'AAPL': holding}), encoding='utf-8')

    with pytest.raises(ValueError, match='Invalid shares value for AAPL'):
        backfill._read_holdings(path)


@pytest.mark.parametrize('shares', ['NaN', 'Infinity', '-Infinity'])
def test_read_holdings_rejects_non_finite_shares(tmp_path: Path, shares: str) -> None:
    path = tmp_path / 'holdings.json'
    path.write_text(json.dumps({'AAPL': {'shares': shares}}), encoding='utf-8')

    with pytest.raises(ValueError, match='finite'):
        backfill._read_holdings(path)


@pytest.mark.parametrize(
    ('payload', 'expected'),
    [
        ({'AAPL': '2.125'}, Decimal('2.125')),
        ({'AAPL': {'shares': '0.00000001'}}, Decimal('0.00000001')),
        ({'AAPL': {'shares': '-3'}}, Decimal('-3')),
    ],
)
def test_read_holdings_preserves_exact_signed_decimal_shares(
    tmp_path: Path, payload: dict, expected: Decimal
) -> None:
    path = tmp_path / 'holdings.json'
    path.write_text(json.dumps(payload), encoding='utf-8')

    assert backfill._read_holdings(path) == {'AAPL': expected}


def test_read_holdings_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match='Holdings file not found'):
        backfill._read_holdings(tmp_path / 'missing.json')


@pytest.mark.parametrize(
    ('contents', 'message'),
    [
        ('date,value_usd\n', 'no data rows'),
        ('day,value_usd\n2025-06-05,100\n', "missing 'date'"),
        ('date,value_cny\n2025-06-05,700\n', "missing 'value_usd'"),
        ('date,date,value_usd\n2025-06-05,2025-06-05,100\n', 'duplicate columns'),
    ],
)
def test_read_history_rejects_empty_or_invalid_headers(
    tmp_path: Path, contents: str, message: str
) -> None:
    path = tmp_path / 'history.csv'
    path.write_text(contents, encoding='utf-8')

    with pytest.raises(ValueError, match=message):
        backfill._read_history(path)


@pytest.mark.parametrize(
    'raw_date',
    ['', '   ', 'not-a-date', '2025/06/05', '2025-02-30'],
)
def test_read_history_rejects_blank_or_malformed_dates(tmp_path: Path, raw_date: str) -> None:
    path = tmp_path / 'history.csv'
    path.write_text(f'date,value_usd\n{raw_date},100\n', encoding='utf-8')

    with pytest.raises(ValueError, match='date'):
        backfill._read_history(path)


def test_read_history_rejects_duplicate_session_dates(tmp_path: Path) -> None:
    path = tmp_path / 'history.csv'
    path.write_text(
        'date,value_usd\n2025-06-05,100\n2025-06-05,101\n',
        encoding='utf-8',
    )

    with pytest.raises(ValueError, match='duplicate dates'):
        backfill._read_history(path)


def test_read_history_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match='History CSV not found'):
        backfill._read_history(tmp_path / 'missing.csv')


@pytest.mark.parametrize(
    ('holiday', 'label'),
    [
        ('2025-01-01', 'New Year'),
        ('2025-01-20', 'MLK Day'),
        ('2025-02-17', 'Presidents Day'),
        ('2025-04-18', 'Good Friday'),
        ('2025-05-26', 'Memorial Day'),
        ('2025-06-19', 'Juneteenth'),
        ('2025-07-04', 'Independence Day'),
        ('2025-09-01', 'Labor Day'),
        ('2025-11-27', 'Thanksgiving'),
        ('2025-12-25', 'Christmas'),
    ],
)
def test_trading_calendar_excludes_exchange_holidays(holiday: str, label: str) -> None:
    holiday_date = date.fromisoformat(holiday)

    assert backfill._compute_trading_dates(holiday_date, holiday_date) == [], label


@pytest.mark.parametrize(
    ('day', 'expected'),
    [
        ('2025-01-06', '2025-01-03'),
        ('2025-01-21', '2025-01-17'),
        ('2025-06-20', '2025-06-18'),
        ('2025-07-07', '2025-07-03'),
        ('2026-01-02', '2025-12-31'),
    ],
)
def test_previous_trading_day_skips_weekends_and_holidays(day: str, expected: str) -> None:
    assert backfill._previous_trading_day(date.fromisoformat(day)) == date.fromisoformat(expected)


def test_trading_calendar_handles_reversed_and_single_holiday_ranges() -> None:
    assert backfill._compute_trading_dates(date(2025, 1, 6), date(2025, 1, 3)) == []
    assert backfill._compute_trading_dates(date(2025, 1, 1), date(2025, 1, 1)) == []


@pytest.mark.parametrize(
    ('tickers', 'dates', 'expected'),
    [
        ([], [date(2025, 1, 2)], {}),
        (['AAPL'], [], {'AAPL': {}}),
    ],
)
def test_default_price_fetcher_skips_download_for_empty_inputs(
    monkeypatch: pytest.MonkeyPatch, tickers: list[str], dates: list[date], expected: dict
) -> None:
    monkeypatch.setattr(
        backfill.yf, 'download', lambda *_args, **_kwargs: pytest.fail('unexpected download')
    )

    assert backfill._default_price_fetcher(tickers, dates) == expected


@pytest.mark.parametrize(
    ('currencies', 'dates', 'expected'),
    [
        ([], [date(2025, 1, 2)], {date(2025, 1, 2): {'USD': Decimal('1.0')}}),
        (['CNY'], [], {}),
        ([], [], {}),
    ],
)
def test_default_fx_fetcher_skips_download_for_empty_inputs(
    monkeypatch: pytest.MonkeyPatch,
    currencies: list[str],
    dates: list[date],
    expected: dict,
) -> None:
    monkeypatch.setattr(
        backfill.yf, 'download', lambda *_args, **_kwargs: pytest.fail('unexpected download')
    )

    assert backfill._default_fx_fetcher(currencies, dates) == expected


@pytest.mark.parametrize(
    'fetcher',
    [
        backfill._default_price_fetcher,
        backfill._default_fx_fetcher,
    ],
)
def test_default_fetchers_propagate_provider_failures(
    monkeypatch: pytest.MonkeyPatch, fetcher
) -> None:
    def fail_download(*_args, **_kwargs):
        raise RuntimeError('provider unavailable')

    monkeypatch.setattr(backfill.yf, 'download', fail_download)
    currencies_or_tickers = ['AAPL'] if fetcher is backfill._default_price_fetcher else ['CNY']

    with pytest.raises(RuntimeError, match='provider unavailable'):
        fetcher(currencies_or_tickers, [date(2025, 1, 2)])


@pytest.mark.parametrize(
    ('fetcher', 'history', 'message'),
    [
        (backfill._default_price_fetcher, pd.DataFrame(), 'No historical price data'),
        (
            backfill._default_price_fetcher,
            pd.DataFrame({'Open': [10.0]}, index=pd.to_datetime(['2025-01-02'])),
            'Missing close prices',
        ),
        (backfill._default_fx_fetcher, pd.DataFrame(), 'No FX data'),
        (
            backfill._default_fx_fetcher,
            pd.DataFrame({'Open': [7.0]}, index=pd.to_datetime(['2025-01-02'])),
            'Missing FX close prices',
        ),
    ],
)
def test_default_fetchers_fail_closed_on_empty_or_close_less_responses(
    monkeypatch: pytest.MonkeyPatch, fetcher, history: pd.DataFrame, message: str
) -> None:
    monkeypatch.setattr(backfill.yf, 'download', lambda *_args, **_kwargs: history)
    symbol = ['AAPL'] if fetcher is backfill._default_price_fetcher else ['CNY']

    with pytest.raises(ValueError, match=message):
        fetcher(symbol, [date(2025, 1, 2)])


def test_default_fx_fetcher_maps_single_currency_and_filters_unrequested_dates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history = pd.DataFrame(
        {'Close': [7.0, 7.1, 7.2]},
        index=pd.to_datetime(['2025-01-01', '2025-01-02', '2025-01-03']),
    )
    monkeypatch.setattr(backfill.yf, 'download', lambda *_args, **_kwargs: history)

    result = backfill._default_fx_fetcher(['CNY'], [date(2025, 1, 2)])

    assert result == {date(2025, 1, 2): {'CNY': Decimal('7.1'), 'USD': Decimal('1.0')}}


@pytest.mark.parametrize(
    'bad_value',
    [Decimal('0'), Decimal('-1'), Decimal('NaN'), Decimal('Infinity')],
)
def test_price_coverage_rejects_non_positive_or_non_finite_prices(bad_value: Decimal) -> None:
    with pytest.raises(ValueError, match='Invalid price for AAPL'):
        backfill._ensure_price_coverage(
            ['AAPL'], [date(2025, 1, 2)], {'AAPL': {date(2025, 1, 2): bad_value}}
        )


@pytest.mark.parametrize(
    'bad_value',
    [Decimal('0'), Decimal('-1'), Decimal('NaN'), Decimal('Infinity')],
)
def test_fx_coverage_rejects_non_positive_or_non_finite_rates(bad_value: Decimal) -> None:
    with pytest.raises(ValueError, match='Invalid FX rate for CNY'):
        backfill._ensure_fx_coverage(
            ['CNY'],
            [date(2025, 1, 2)],
            {date(2025, 1, 2): {'CNY': bad_value}},
        )


@pytest.mark.parametrize(
    ('validator', 'args', 'message'),
    [
        (backfill._ensure_price_coverage, (['AAPL'], [date(2025, 1, 2)], {}), 'Missing prices'),
        (
            backfill._ensure_price_coverage,
            (['AAPL'], [date(2025, 1, 2)], {'AAPL': {}}),
            'Missing prices',
        ),
        (backfill._ensure_fx_coverage, (['CNY'], [date(2025, 1, 2)], {}), 'Missing FX rates'),
        (
            backfill._ensure_fx_coverage,
            (['CNY'], [date(2025, 1, 2)], {date(2025, 1, 2): {}}),
            'Missing FX rate for CNY',
        ),
    ],
)
def test_coverage_validators_report_missing_series_or_sessions(validator, args, message: str):
    with pytest.raises(ValueError, match=message):
        validator(*args)


@pytest.mark.parametrize('source', ['price', 'fx'])
def test_invalid_provider_values_do_not_truncate_history(tmp_path: Path, source: str) -> None:
    csv_path, holdings_path = _input_files(
        tmp_path, currencies=',value_cny' if source == 'fx' else ''
    )
    original = csv_path.read_bytes()
    invalid = Decimal('NaN')

    def fetch_prices(tickers, dates):
        return {
            ticker: {day: invalid if day == date(2025, 6, 5) else Decimal('10') for day in dates}
            for ticker in tickers
        }

    def fetch_fx(currencies, dates):
        return {day: {'CNY': invalid, 'USD': Decimal('1')} for day in dates}

    with pytest.raises(ValueError, match='Invalid'):
        backfill.backfill_portfolio_history(
            date(2025, 6, 5),
            csv_path,
            holdings_path,
            price_fetcher=fetch_prices,
            fx_fetcher=fetch_fx,
        )

    assert csv_path.read_bytes() == original


def test_backfill_preserves_existing_columns_and_sorts_output_rows(tmp_path: Path) -> None:
    csv_path = tmp_path / 'history.csv'
    holdings_path = tmp_path / 'holdings.json'
    csv_path.write_text(
        'date,value_usd,notes\n2025-06-05,100,keep this note\n2025-06-06,101,later row\n',
        encoding='utf-8',
    )
    holdings_path.write_text(json.dumps({'AAPL': {'shares': '2'}}), encoding='utf-8')

    result = backfill.backfill_portfolio_history(
        date(2025, 6, 2),
        csv_path,
        holdings_path,
        price_fetcher=_prices,
        fx_fetcher=lambda _currencies, dates: {day: {'USD': Decimal('1')} for day in dates},
    )

    rows = pd.read_csv(csv_path).to_dict('records')
    assert [row['date'] for row in rows] == [
        '2025-05-30',
        '2025-06-02',
        '2025-06-03',
        '2025-06-04',
        '2025-06-05',
        '2025-06-06',
    ]
    assert rows[-2]['notes'] == 'keep this note'
    assert rows[-1]['notes'] == 'later row'
    assert pd.isna(rows[0]['notes'])
    assert len(result.added_rows) == 4
