#!/usr/bin/env python3.11
"""Issuer dividend fallback and append-only history merging."""

from __future__ import annotations

import html
import json
import math
import re
from datetime import datetime
from typing import Any, Dict, List

import requests

# Vanguard publishes only a recent window on each fund profile. The cached
# Yahoo history supplies older events; issuer rows fill gaps and improve
# precision for the recent window.
VANGUARD_ETF_PROFILES: Dict[str, str] = {
    'VT': 'vt',
}
VANGUARD_PROFILE_URL = 'https://investor.vanguard.com/investment-products/etfs/profile/{slug}'
REQUEST_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml',
}
REQUEST_TIMEOUT_SECONDS = 30


def parse_vanguard_dividends(page_html: str) -> List[List[Any]]:
    """Extract dividend ex-dates and amounts from Vanguard's embedded fund JSON."""
    decoded = html.unescape(page_html)
    match = re.search(r'"incomeCapitalGains"\s*:\s*(\[[^\]]*\])', decoded)
    if match is None:
        raise ValueError('Vanguard response has no incomeCapitalGains history')
    try:
        events = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise ValueError('Vanguard distribution history is invalid JSON') from exc
    if not isinstance(events, list):
        raise ValueError('Vanguard distribution history is not a list')

    by_date: Dict[str, float] = {}
    for event in events:
        if not isinstance(event, dict) or event.get('type') != 'Dividend':
            continue
        raw_date = event.get('reInvestDate') or event.get('recordDate')
        raw_amount = event.get('share')
        if not isinstance(raw_date, str) or not isinstance(raw_amount, str):
            raise ValueError('Vanguard dividend event is missing its date or amount')
        try:
            ex_date = datetime.strptime(raw_date, '%m/%d/%Y').date().isoformat()
            amount = float(raw_amount.replace('$', '').replace(',', '').strip())
        except ValueError as exc:
            raise ValueError(f'Invalid Vanguard dividend event: {event!r}') from exc
        if not math.isfinite(amount) or amount < 0:
            raise ValueError(f'Invalid Vanguard dividend amount: {raw_amount!r}')
        by_date[ex_date] = by_date.get(ex_date, 0.0) + amount

    return [[ex_date, by_date[ex_date]] for ex_date in sorted(by_date)]


def fetch_vanguard_dividends(ticker: str) -> List[List[Any]]:
    """Fetch recent dividends for supported Vanguard ETFs; unsupported tickers return []."""
    slug = VANGUARD_ETF_PROFILES.get(ticker.strip().upper())
    if slug is None:
        return []
    response = requests.get(
        VANGUARD_PROFILE_URL.format(slug=slug),
        headers=REQUEST_HEADERS,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return parse_vanguard_dividends(response.text)


def merge_dividend_histories(*histories: List[List[Any]]) -> List[List[Any]]:
    """Merge by ex-date without dropping events; later sources take precedence."""
    merged: Dict[str, float] = {}
    for history in histories:
        for raw_date, raw_amount in history:
            merged[str(raw_date)] = float(raw_amount)
    return [[ex_date, merged[ex_date]] for ex_date in sorted(merged)]
