"""Regression tests for issuer dividend fallback and history merging."""

from __future__ import annotations

import html
import json
from unittest.mock import MagicMock, patch

import pytest

from scripts.portfolio import dividend_sources as sources


def _vanguard_page() -> str:
    payload = {
        'distributions': {
            'incomeCapitalGains': [
                {
                    'recordDate': '12/18/2026',
                    'reInvestDate': '12/18/2026',
                    'share': '$1.1642000000',
                    'payableDate': '12/22/2026',
                    'type': 'Dividend',
                },
                {
                    'recordDate': '09/18/2026',
                    'reInvestDate': '09/18/2026',
                    'share': '$0.4084000000',
                    'payableDate': '09/22/2026',
                    'type': 'Dividend',
                },
                {
                    'recordDate': '12/18/2026',
                    'reInvestDate': '12/18/2026',
                    'share': '$9.99',
                    'type': 'Capital Gain',
                },
            ]
        }
    }
    return html.escape(json.dumps(payload), quote=True)


def test_parse_vanguard_dividends_extracts_exact_ex_dates_and_amounts() -> None:
    assert sources.parse_vanguard_dividends(_vanguard_page()) == [
        ['2026-09-18', 0.4084],
        ['2026-12-18', 1.1642],
    ]


def test_parse_vanguard_dividends_rejects_missing_history() -> None:
    with pytest.raises(ValueError, match='incomeCapitalGains'):
        sources.parse_vanguard_dividends('<html>no fund data</html>')


def test_fetch_vanguard_dividends_uses_profile_only_for_supported_etfs() -> None:
    response = MagicMock()
    response.text = _vanguard_page()
    with patch.object(sources.requests, 'get', return_value=response) as mock_get:
        assert sources.fetch_vanguard_dividends('GOOG') == []
        mock_get.assert_not_called()
        result = sources.fetch_vanguard_dividends('vt')

    assert result[-1] == ['2026-12-18', 1.1642]
    response.raise_for_status.assert_called_once()
    assert mock_get.call_count == 1


def test_merge_dividend_histories_preserves_events_and_prefers_issuer_precision() -> None:
    cached = [['2025-12-19', 1.115], ['2026-12-18', 1.1642]]
    stale_yahoo = [['2025-12-19', 1.115], ['2026-09-18', 0.408]]
    issuer = [['2026-09-18', 0.4084], ['2026-12-18', 1.1642]]

    assert sources.merge_dividend_histories(cached, stale_yahoo, issuer) == [
        ['2025-12-19', 1.115],
        ['2026-09-18', 0.4084],
        ['2026-12-18', 1.1642],
    ]
