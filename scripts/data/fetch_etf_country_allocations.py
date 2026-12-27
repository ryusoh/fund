#!/usr/bin/env python3
"""
Fetch country allocations for ETFs from stockanalysis.com using ScraperAPI.
Similar to update_vt_sectors.py but for country breakdowns.
"""

import json
import os
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.utils.security_utils import scrub_secrets


def _build_request_url(target_url: str, scraper_api_key: str | None, etf_ticker: str) -> str:
    """Build the URL for the request, using ScraperAPI if a key is provided."""
    if scraper_api_key:
        print(f"  Using ScraperAPI for {etf_ticker}...")
        payload = {
            'api_key': scraper_api_key,
            'url': target_url,
            'country_code': 'us',
        }
        # Security fix: use HTTPS to prevent insecure transmission of API keys
        return 'https://api.scraperapi.com/?' + urllib.parse.urlencode(payload)

    print(f"  ScraperAPI key not found, fetching directly for {etf_ticker}...")
    return target_url


def _fetch_page_content(
    etf_ticker: str, target_url: str, scraper_api_key: str | None
) -> str | None:
    """Fetch the HTML content of the target URL."""
    url = _build_request_url(target_url, scraper_api_key, etf_ticker)
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }

    try:
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.text
    except Exception as e:
        error_msg = str(e)
        if scraper_api_key:
            error_msg = scrub_secrets(error_msg, [scraper_api_key])
        print(f"  Error fetching {etf_ticker}: {error_msg}")
        return None


def _parse_new_pattern(content: str, etf_ticker: str) -> dict[str, float] | None:
    """Parse the page content using the new embedded JavaScript pattern."""
    country_data = {}

    # New pattern for stockanalysis.com format: {code:"XX",weight:NN.NNN,country:"Name"}
    pattern = r'\{code:"[^"]+",weight:([^,]+),country:"([^"]+)"'
    matches = re.findall(pattern, content)

    if matches:
        for weight, country in matches:
            try:
                country_data[country] = float(weight)
            except ValueError:
                continue
        print(f"  Found {len(country_data)} countries for {etf_ticker}")
        return country_data

    return None


def _parse_fallback_patterns(content: str, etf_ticker: str) -> dict[str, float]:
    """Parse the page content using old/fallback embedded JavaScript patterns."""
    country_data = {}

    patterns = [
        r'countries:\s*\[(.*?)\]',
        r'allocationByCountry:\s*\[(.*?)\]',
        r'countryAllocation:\s*\[(.*?)\]',
        r'geographicAllocation:\s*\[(.*?)\]',
    ]

    for pattern in patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            try:
                js_data = '[' + match.group(1) + ']'
                # Convert JS-like object to valid JSON
                js_data = re.sub(r'(\w+):', r'"\1":', js_data)
                js_data = re.sub(r"'([^']*)'", r'"\1"', js_data)
                # StockAnalysis writes fractional percentage points as JS literals like y:.8.
                js_data = re.sub(r'("(?:y|value)"\s*:\s*)\.(?=[0-9])', r'\g<1>0.', js_data)
                countries_list = json.loads(js_data)

                for item in countries_list:
                    name = item.get('name')
                    value = item.get('y')
                    if value in (None, ''):
                        value = item.get('value')
                    if not name or value is None or isinstance(value, bool):
                        raise ValueError("Incomplete country allocation")
                    weight = float(value)
                    if not 0 <= weight <= 100:
                        raise ValueError("Invalid country weight")
                    country_data[name] = weight

                if country_data:
                    print(f"  Found {len(country_data)} countries for {etf_ticker}")
                    break
            except Exception as e:
                country_data.clear()
                print(f"  Error parsing JSON for {etf_ticker}: {e}")
                continue

    return country_data


def fetch_etf_country_allocation(etf_ticker: str) -> dict[str, float]:
    """
    Fetch country allocation for an ETF from stockanalysis.com.

    Args:
        etf_ticker: ETF ticker symbol (e.g., 'VT', 'VWO', 'VEA')

    Returns:
        Dictionary of {country: percentage}
    """
    target_url = f"https://stockanalysis.com/etf/{etf_ticker.lower()}/holdings/"
    scraper_api_key = os.environ.get("SCRAPER_API_KEY")

    content = _fetch_page_content(etf_ticker, target_url, scraper_api_key)
    if content is None:
        return {}

    # StockAnalysis embeds country data in JavaScript
    # Look for patterns like: country:"United States" with weight values
    country_data = _parse_new_pattern(content, etf_ticker)

    if country_data is None:
        # Fallback to old patterns
        country_data = _parse_fallback_patterns(content, etf_ticker)

    if not country_data:
        print(f"  No country data found for {etf_ticker}")
        return {}

    return country_data


def normalize_country_name(country: str) -> str:
    """Normalize country names for consistency."""
    if not country:
        return 'Other'

    country = country.strip()

    normalizations = {
        'USA': 'United States',
        'US': 'United States',
        'United States': 'United States',
        'United States of America': 'United States',
        'UK': 'United Kingdom',
        'United Kingdom': 'United Kingdom',
        'Great Britain': 'United Kingdom',
        'China': 'China',
        'PRC': 'China',
        'Hong Kong': 'Hong Kong',
        'Hongkong': 'Hong Kong',
        'Japan': 'Japan',
        'Germany': 'Germany',
        'France': 'France',
        'Switzerland': 'Switzerland',
        'Canada': 'Canada',
        'Australia': 'Australia',
        'India': 'India',
        'South Korea': 'South Korea',
        'Korea': 'South Korea',
        'Taiwan': 'Taiwan',
        'Singapore': 'Singapore',
        'Netherlands': 'Netherlands',
        'Sweden': 'Sweden',
        'Denmark': 'Denmark',
        'Norway': 'Norway',
        'Finland': 'Finland',
        'Spain': 'Spain',
        'Italy': 'Italy',
        'Brazil': 'Brazil',
        'Mexico': 'Mexico',
        'Israel': 'Israel',
        'Ireland': 'Ireland',
        'Luxembourg': 'Luxembourg',
        'Cayman Islands': 'Cayman Islands',
        'Bermuda': 'Bermuda',
    }

    country_lower = country.lower()
    return normalizations.get(country_lower, country)


def main():
    """Main function to fetch country allocations for ETFs."""
    # Only fetch VT country data since it's the only international ETF currently held
    # Other ETFs are either US-only or mutual funds (not tracked by stockanalysis.com)
    etfs_to_fetch = [
        'VT',  # Total World Stock - only international ETF currently held
    ]

    # Note: Mutual funds (VTMGX, FSGGX, VIEIX, VTPSX, VFFSX, FBCGX, VEMRX)
    # are not on stockanalysis.com - use hardcoded allocations in generate_geography_data.py

    # Load existing allocations
    allocations_path = Path('data/fund_country_allocations.json')
    if allocations_path.exists():
        with open(allocations_path, 'r') as f:
            allocations = json.load(f)
    else:
        allocations = {}

    print(f"Fetching country allocations for {len(etfs_to_fetch)} ETFs...")
    print()

    # Concurrent fetch using ThreadPoolExecutor
    # Adjust max_workers as needed; 5 is a reasonable default for network I/O
    with ThreadPoolExecutor(max_workers=5) as executor:
        results = list(executor.map(fetch_etf_country_allocation, etfs_to_fetch))

    for etf, country_data in zip(etfs_to_fetch, results, strict=False):
        if country_data:
            # Normalize country names
            normalized = {}
            for country, pct in country_data.items():
                norm_country = normalize_country_name(country)
                normalized[norm_country] = pct

            allocations[etf] = normalized
            print(f"  {etf}: {len(normalized)} countries")
        else:
            print(f"  {etf}: Failed to fetch")

        print()

    # Save to file
    allocations_path.parent.mkdir(parents=True, exist_ok=True)
    with open(allocations_path, 'w') as f:
        json.dump(allocations, f, indent=2)

    print(f"Saved country allocations to {allocations_path}")
    print()
    print("Sample allocations:")
    for etf, countries in list(allocations.items())[:3]:
        print(f"  {etf}:")
        for country, pct in sorted(countries.items(), key=lambda x: -x[1])[:5]:
            print(f"    {country}: {pct}%")


if __name__ == '__main__':
    main()
