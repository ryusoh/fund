"""Guard currency, filing coverage and provenance during a scheduled sync."""

from datetime import date, datetime, timezone
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest

from scripts.analysis import sync_configs as sync
from scripts.analysis import valuation_freshness as clocks
from scripts.analysis import valuation_refresh as refresh

DAY = date(2026, 12, 24)
QUOTE = datetime(2026, 12, 24, 18, tzinfo=timezone.utc).timestamp()


def test_same_session_enterprise_value(monkeypatch: pytest.MonkeyPatch) -> None:
    info: dict[str, Any] = dict(
        regularMarketTime=QUOTE,
        currency="USD",
        financialCurrency="TWD",
        marketCap=1000,
        sharesOutstanding=10,
        regularMarketPrice=100,
        enterpriseValue=99999,
        totalCash=960,
        totalDebt=320,
        ebitda=640,
        mostRecentQuarter=QUOTE - 86400 * 80,
    )
    meta = dict(currency="TWD", symbol="TWD=X", instrumentType="CURRENCY")
    frame = pd.DataFrame(
        dict(Close=[32, 99]), index=pd.to_datetime(["2026-12-24", "2026-12-25"], utc=True)
    )
    fx = SimpleNamespace(history_metadata=meta, history=lambda **kw: frame)
    stock = SimpleNamespace(info=info)
    monkeypatch.setattr(
        sync, "yf", SimpleNamespace(Ticker=lambda symbol: fx if symbol == "TWD=X" else stock)
    )
    data = sync.fetch_market_metadata("TSM")
    assert data["enterpriseValue"] == 980
    assert data["ebitda"] == 20
    assert data["enterpriseFx"]["date"] == str(DAY)
    for k, v in (
        ("regularMarketTime", None),
        ("financialCurrency", "CNY"),
        ("totalCash", None),
        ("totalDebt", -1),
        ("sharesOutstanding", 50),
        ("mostRecentQuarter", QUOTE + 86400),
        ("mostRecentQuarter", QUOTE - 86400 * 180),
        ("ebitda", float("nan")),
        ("currency", None),
    ):
        with monkeypatch.context() as m:
            m.setitem(info, k, v)
            bad = sync.fetch_market_metadata("TSM")
            assert not {"enterpriseValue", "ebitda", "enterpriseFx"}.intersection(bad), k
    meta["symbol"] = "CNY=X"
    assert "enterpriseValue" not in sync.fetch_market_metadata("TSM")
    meta["symbol"] = "TWD=X"
    frame.iloc[0, 0] = 0
    assert "enterpriseValue" not in sync.fetch_market_metadata("TSM")
    frame = frame.iloc[1:]
    assert "enterpriseValue" not in sync.fetch_market_metadata("TSM")
    fx.history = lambda **kw: None
    assert "enterpriseValue" not in sync.fetch_market_metadata("TSM")


def test_filing_gaps_stay_open() -> None:
    cfg: dict[str, Any] = dict(symbol="ABC", market={})
    bundle: dict[str, Any] | None
    for bundle, reason in (
        (None, "source"),
        ({"pitEps": []}, "trailing"),
        ({"pitEps": [{"d": "2026-01-01"}]}, "stale"),
    ):
        cfg["refresh"] = dict(issues=[], lastSuccess={})
        clocks.filings(cfg, bundle, None, DAY)
        assert reason in cfg["refresh"]["issues"][0]
        assert "filingThrough" not in cfg["refresh"]
        assert "insider coverage incomplete" in cfg["refresh"]["issues"]


def test_undated_driver_origin_requires_exact_match(monkeypatch: pytest.MonkeyPatch) -> None:
    import hashlib
    import json

    d: dict[str, Any] = dict(
        netMargin=0.4,
        sharesM=80,
        derivedEps=5,
        derivedRevenueB=1,
        revenueBuild=[dict(formula="netB", inputs=dict(netB=1), valueB=1)],
    )
    digest = hashlib.sha256(
        json.dumps(d, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    monkeypatch.setattr(refresh, "DRIVER_ORIGINS", {("ABC", "base", digest): "2026-12-24"})
    assert refresh.driver_date("ABC", "base", d) == "2026-12-24"
    cfg: dict[str, Any] = dict(
        symbol="ABC",
        model={},
        refresh=dict(issues=[]),
        scenarios=[dict(id="base", drivers=d, growth={}, valuation={})],
    )
    refresh._review_drivers(cfg, DAY)
    assert cfg["refresh"]["drivers"]["base"]["sourceDate"] == str(DAY)
    assert not cfg["refresh"]["issues"] and "asOf" not in d
    refresh._review_drivers(cfg, date(2027, 6, 1))
    assert "driver dates" in cfg["refresh"]["issues"][0]
    assert refresh.driver_date("ABC", "bull", d) is None
    assert refresh.driver_date("XYZ", "base", d) is None
    assert refresh.driver_date("ABC", "base", dict(d, netMargin=0.41)) is None
    assert refresh.driver_date("ABC", "base", dict(d, asOf="2026-01-01")) == "2026-01-01"


def test_inconsistent_shares_cannot_advance_filing_clock() -> None:
    cfg: dict[str, Any] = dict(
        symbol="ABC", market=dict(fcfPerShare=8), refresh=dict(issues=[], lastSuccess={})
    )
    clocks.filings(
        cfg, dict(pitEps=[{"d": str(DAY)}], fcfPerShare=8), None, DAY, share_mismatch=True
    )
    assert "mismatch" in cfg["refresh"]["issues"][0]
    assert "fcfPerShare" not in cfg["market"]
    assert "filingThrough" not in cfg["refresh"]
