import json

import pandas as pd

from scripts.figures.generate_geography_data import calculate_daily_geography, save_chart_json


def test_calculate_daily_geography_fail_open_allocations():
    # Test that when no external allocations exist, it successfully falls open and uses US defaults or handles missing gracefully
    dates = pd.date_range(start="2023-01-01", end="2023-01-02", freq="D")
    holdings_df = pd.DataFrame(
        {
            'VTI': [100, 100],  # US ETF default
            'UNKNOWN_FUND': [50, 50],  # Unknown fund fallback
            'AAPL': [10, 10],  # Individual stock
        },
        index=dates,
    )

    prices_data = {
        'VTI': {'2023-01-01': 150, '2023-01-02': 150},
        'UNKNOWN_FUND': {'2023-01-01': 100, '2023-01-02': 100},
        'AAPL': {'2023-01-01': 200, '2023-01-02': 200},
    }

    metadata = {
        'VTI': {'quoteType': 'ETF'},
        'UNKNOWN_FUND': {'quoteType': 'ETF'},
        'AAPL': {'quoteType': 'EQUITY'},
    }

    # We patch load_country_allocations to return empty dictionary to simulate missing or empty file
    from unittest.mock import patch

    import scripts.figures.generate_geography_data as ggd

    original_load = ggd.load_country_allocations
    ggd.load_country_allocations = lambda: {}

    try:
        with patch.object(ggd.yf, 'Ticker') as mock_ticker:
            mock_ticker.return_value.info = {'country': 'United States'}
            # Run it with our mocked missing allocations
            result = calculate_daily_geography(holdings_df, prices_data, metadata)

        assert len(result) == 2
        assert 'total_value' in result[0]

        # VTI and AAPL both default to US
        assert result[0]['United States'] > 0
        assert result[0]['Other'] > 0  # UNKNOWN_FUND goes to 'Other'

    finally:
        # Restore
        ggd.load_country_allocations = original_load


def test_save_chart_json_writes_compact_json(tmp_path):
    payload = {"dates": ["2023-01-01"], "series": {"United States": [100.0]}}
    out = tmp_path / "nested" / "geography.json"
    save_chart_json(payload, out)

    text = out.read_text()
    assert "\n" not in text  # compact: single line
    assert json.loads(text) == payload


def test_get_country_for_ticker_uses_cached_country_and_skips_delisted(tmp_path) -> None:
    from unittest.mock import patch

    import scripts.figures.generate_geography_data as ggd

    metadata = {'ASML': {'quoteType': 'EQUITY', 'country': 'Netherlands'}}
    with patch.object(ggd.yf, 'Ticker') as mock_ticker:
        assert ggd.get_country_for_ticker('ASML', metadata) == 'Netherlands'
        assert ggd.get_country_for_ticker('CBZ', {}, delisted=frozenset({'CBZ'})) == 'United States'
        mock_ticker.assert_not_called()

    updates: dict[str, str] = {}
    with patch.object(ggd.yf, 'Ticker') as mock_ticker:
        mock_ticker.return_value.info = {'country': 'United States'}
        assert (
            ggd.get_country_for_ticker('AAPL', metadata, metadata_updates=updates)
            == 'United States'
        )
    assert updates == {'AAPL': 'United States'}

    meta_file = tmp_path / 'ticker_metadata.json'
    ggd._persist_country_metadata(metadata, updates, path=meta_file)
    persisted = json.loads(meta_file.read_text(encoding='utf-8'))
    assert persisted['AAPL']['country'] == 'United States'
