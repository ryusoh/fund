"""Boundary coverage for SEC toolkit ticker canonicalization."""

from __future__ import annotations

import pytest

from scripts.filings.fins.ticker_normalization import (
    normalize_ticker,
    ticker_to_company_id,
    try_normalize_ticker,
)


@pytest.mark.parametrize(
    ("raw", "canonical", "market", "exchange"),
    [
        ("1", "0001", "HK", "HKEX"),
        ("700", "0700", "HK", "HKEX"),
        ("00700", "0700", "HK", "HKEX"),
        ("0000", "0000", "HK", "HKEX"),
        ("89988", "89988", "HK", "HKEX"),
        ("HK.0700", "0700", "HK", "HKEX"),
        ("hk:700", "0700", "HK", "HKEX"),
        ("0700.HK", "0700", "HK", "HKEX"),
        ("700HK", "0700", "HK", "HKEX"),
        ("HKEX-89988", "89988", "HK", "HKEX"),
        ("000001.HK", "0001", "HK", "HKEX"),
        ("600519", "600519", "CN", "SSE"),
        ("688981", "688981", "CN", "SSE"),
        ("SH:600519", "600519", "CN", "SSE"),
        ("600519.SS", "600519", "CN", "SSE"),
        ("600519.SSE", "600519", "CN", "SSE"),
        ("000001", "000001", "CN", "SZSE"),
        ("300750", "300750", "CN", "SZSE"),
        ("SZ.000001", "000001", "CN", "SZSE"),
        ("000001SZ", "000001", "CN", "SZSE"),
        ("000001.SZSE", "000001", "CN", "SZSE"),
        ("AAPL", "AAPL", "US", None),
        (" aapl ", "AAPL", "US", None),
        ("AAPL.US", "AAPL", "US", None),
        ("US:AAPL", "AAPL", "US", None),
        ("NASDAQ-AAPL", "AAPL", "US", None),
        ("NASDAQ-PK", "PK", "US", None),
        ("AAPL.O", "AAPL", "US", None),
        ("AAPL.OQ", "AAPL", "US", None),
        ("BRK.B", "BRK-B", "US", None),
        ("BRK-B", "BRK-B", "US", None),
        ("BF.B", "BF-B", "US", None),
        ("SHEL", "SHEL", "US", None),
        ("SHOP", "SHOP", "US", None),
        ("OPEN", "OPEN", "US", None),
        ("ABCDEFGH", "ABCDEFGH", "US", None),
        ("ABC-123", "ABC-123", "US", None),
        ("ＡＡＰＬ", "AAPL", "US", None),
        ("６００５１９", "600519", "CN", "SSE"),
    ],
)
def test_normalize_ticker_canonicalizes_supported_market_forms(
    raw: str, canonical: str, market: str, exchange: str | None
) -> None:
    ticker = normalize_ticker(raw)
    assert (ticker.canonical, ticker.market, ticker.exchange, ticker.raw) == (
        canonical,
        market,
        exchange,
        raw,
    )


@pytest.mark.parametrize(
    "raw",
    [
        "",
        " ",
        "\t\n",
        "not a ticker",
        "AAPL.SW",
        "BRK.BB",
        "ABC..B",
        "ABC--B",
        "AAPL/",
        "AAPL$",
        "1234567",
        "200001",
        "500001",
        "700000",
        "100000",
        "60051A",
        "6005199",
        "600519.SHX",
        "HK.AAPL",
        "SH.000001",
        "SZ.600519",
        "NASDAQ.",
        "ABCDEFGHI",
        "-AAPL",
        "AAPL-",
        "A.B.C",
        "A.12",
        "AAPL.OTC",
        "600519.US",
    ],
)
def test_normalize_ticker_rejects_malformed_or_wrong_market_forms(raw: str) -> None:
    with pytest.raises(ValueError, match="ticker|unrecognized"):
        normalize_ticker(raw)


@pytest.mark.parametrize("raw", [None, 0, 123, [], {}, object()])
def test_try_normalize_ticker_returns_none_for_non_string_or_invalid_input(
    raw: str,
) -> None:
    assert try_normalize_ticker(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("700", "0700_HKEX"),
        ("89988", "89988_HKEX"),
        ("600519", "600519_SSE"),
        ("300750", "300750_SZSE"),
        ("AAPL", "AAPL_US"),
        ("BRK.B", "BRK-B_US"),
        ("AAPL.O", "AAPL_US"),
        ("HK.0005", "0005_HKEX"),
        ("SSE:601318", "601318_SSE"),
        ("SZSE-300750", "300750_SZSE"),
    ],
)
def test_company_id_uses_canonical_code_and_exchange_or_market(raw: str, expected: str) -> None:
    assert ticker_to_company_id(normalize_ticker(raw)) == expected


@pytest.mark.parametrize(
    ("raw", "canonical", "market"),
    [
        (" AAPL ", "AAPL", "US"),
        ("hk.700", "0700", "HK"),
        ("SH:600519", "600519", "CN"),
        ("SZ.300750", "300750", "CN"),
    ],
)
def test_normalize_ticker_preserves_the_original_input_for_diagnostics(
    raw: str, canonical: str, market: str
) -> None:
    ticker = try_normalize_ticker(raw)
    assert ticker is not None
    assert ticker.raw == raw
    assert ticker.canonical == canonical
    assert ticker.market == market


@pytest.mark.parametrize(
    "symbol",
    ["TMUS", "USB", "USFD", "CRUS", "CPK", "OPK", "US", "PLUS", "USB-PA", "BAC-PK"],
)
def test_literal_us_symbols_survive_repeated_normalization(symbol: str) -> None:
    for raw in (symbol, symbol.lower(), f"NASDAQ:{symbol}", f"{symbol}.US"):
        canonical = normalize_ticker(raw).canonical
        assert canonical == symbol
        assert normalize_ticker(canonical).canonical == symbol


@pytest.mark.parametrize("raw", ["SHOP.US", "SHEL.OQ", "US.SHOP", "NYSE-SHOP", "SHOP.PK"])
def test_explicit_market_codes_survive_ambiguous_prefixes(raw: str) -> None:
    assert normalize_ticker(raw).canonical == ("SHEL" if raw.startswith("SHEL") else "SHOP")
