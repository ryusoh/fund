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
