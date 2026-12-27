"""Large private screen, from paged quotes to the bounded research queue."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from scripts.analysis import opportunity_universe as universe
from scripts.analysis import valuation_opportunities as app

NOW = datetime(2026, 2, 2, 14, tzinfo=timezone.utc)


def listing(i, **overrides):
    return {
        **dict(
            symbol=f"S{i}",
            exchange="NMS",
            currency="USD",
            quoteType="EQUITY",
            regularMarketPrice=30,
            regularMarketTime=NOW.timestamp(),
            averageDailyVolume3Month=200_000 + i * 100,
            marketCap=800_000_000 if i < 1500 else 7_000_000_000,
            financialCurrency="USD",
            epsTrailingTwelveMonths=1 + i % 100,
            fiftyTwoWeekHigh=45 + i % 71,
        ),
        **overrides,
    }


def pages(monkeypatch, rows):
    calls = []

    def page(query, *, size, offset, **kwargs):
        calls.append(offset)
        quotes = rows[offset : offset + size]
        return dict(total=len(rows), start=offset, count=len(quotes), quotes=quotes)

    monkeypatch.setattr(universe.screener.yf, "screen", page)
    return calls


def test_large_universe_is_balanced_and_bounded(monkeypatch):
    rows = [listing(i) for i in range(3000)]
    rows[2].update(epsTrailingTwelveMonths=-1, fiftyTwoWeekHigh=1000)
    rows[3].update(financialCurrency="JPY", fiftyTwoWeekHigh=999)
    calls = pages(monkeypatch, rows)
    result = universe.scan({"S99"}, lambda: NOW)
    assert calls == list(range(0, 3000, 250))
    assert result["reported"] == 3000 and len(result["rows"]) == 2999
    assert result["excluded"] == {"S99": "already covered"}
    picks = result["selected"]
    assert len(picks) == 40 and "S99" not in picks
    for band in ("small", "mid"):
        group = [r for r in picks.values() if r["band"] == band]
        assert len(group) == 20 and sum(r["lowerTurnover"] for r in group) == 12
    for s in ("S2", "S3"):
        assert picks[s]["requiredEps40"] == pytest.approx(30 * 1.4**5 / 15)
        assert picks[s]["requiredGrowth"] is None
    assert result["rows"]["S9"]["requiredGrowth"] == pytest.approx((30 * 1.4**5 / 150) ** 0.2 - 1)


@pytest.mark.parametrize(
    "change",
    [
        dict(regularMarketTime=(NOW - timedelta(days=8)).timestamp()),
        dict(regularMarketTime=(NOW + timedelta(seconds=1)).timestamp()),
        dict(currency="CAD"),
        dict(exchange="PNK"),
        dict(quoteType="ETF"),
        dict(marketCap=None),
        dict(marketCap=10_000_000_001),
        dict(averageDailyVolume3Month=100),
        dict(regularMarketPrice=-10),
        dict(shortName="Example Acquisition Corp"),
        dict(symbol="NAME-PA"),
        dict(longName="Example Equity Trust"),
        dict(longName="Example Bond Fund"),
    ],
)
def test_cannot_rank_ineligible_rows(monkeypatch, change):
    pages(monkeypatch, [listing(1, **change), listing(2)])
    b = universe.scan(set(), lambda: NOW)
    assert list(b["selected"]) == ["S2"] and len(b["excluded"]) == 1


@pytest.mark.parametrize(
    "patch",
    [
        {"count": 1},
        {"start": 250},
        {"total": 251},
        {"total": 10001},
        {"quotes": []},
    ],
)
def test_refuse_bad_pages(monkeypatch, patch):
    page = dict(start=0, total=2, count=2, quotes=[listing(1), listing(2)])
    monkeypatch.setattr(universe.screener.yf, "screen", lambda *a, **k: {**page, **patch})
    with pytest.raises(ValueError):
        universe.scan(set(), lambda: NOW)


def test_duplicate_and_unusable_listing_guard(monkeypatch):
    pages(monkeypatch, [listing(1), listing(1)])
    with pytest.raises(ValueError, match="Duplicate"):
        universe.scan(set(), lambda: NOW)
    pages(monkeypatch, [listing(1, regularMarketPrice=0)])
    with pytest.raises(ValueError, match="No usable"):
        universe.scan(set(), lambda: NOW)
    pages(monkeypatch, [listing(i, fiftyTwoWeekHigh=None) for i in range(100)])
    assert len(universe.scan(set(), lambda: NOW)["selected"]) == 20


def test_weekly_scan_is_atomic_and_skips_individual_calls_on_replay(monkeypatch, tmp_path):
    state = tmp_path / "state"
    (tmp_path / "screener_public.json").write_text(
        '{"generatedAt":"2026-02-02T12:00:00+00:00","candidates":[]}'
    )
    calls = []

    def detail(symbol):
        calls.append(symbol)
        return SimpleNamespace(
            info=dict(
                listing(int(symbol[1:])),
                averageVolume=1_000_000,
                operatingCashflow=50,
                totalDebt=2,
                totalCash=4,
                freeCashflow=20,
                sector="Industrials",
            )
        )

    def scan(now=NOW):
        return app._scan(tmp_path, state, {}, now, lambda: now, True)[0]

    monkeypatch.setattr(app.discovery, "search", lambda: {"S123"})
    monkeypatch.setattr(universe.screener.yf, "Ticker", detail)

    def failed(*args, **kwargs):
        raise RuntimeError("private provider text")

    monkeypatch.setattr(universe.screener.yf, "screen", failed)
    partial = scan()
    assert partial["fetchErrors"] == {"bulk": "RuntimeError"}
    assert not app.discovery.priorities(partial, {}, {}, set(), NOW)
    assert not (state / "screens").exists()
    calls.clear()
    paged = pages(monkeypatch, [listing(i) for i in range(3000)])
    screen = scan()
    assert not screen["fetchErrors"] and len(calls) == len(set(calls)) <= 41
    assert screen["breadth"]["reported"] == 3000 and "universe" not in screen
    archive = app.cycle._read(next((state / "screens").glob("*.json")))["snapshot"]
    assert len(archive["universe"]["rows"]) == 3000
    assert len(screen["breadth"]["selected"]) == 40
    coverage = {s: dict(blocked=False, price=30) for s in calls}
    queue = app.discovery.priorities(screen, coverage, dict(disclosures={}), set(), NOW)
    assert len(queue) == len(calls) and queue[0]["lowerTurnover"] and not queue[-1]["lowerTurnover"]
    before = (len(calls), len(paged))
    assert scan(NOW + timedelta(days=1)) == screen
    assert (len(calls), len(paged)) == before


@pytest.mark.parametrize("key", ["currency", "quoteType", "regularMarketTime"])
def test_missing_identity_fields_exclude_only_the_identifiable_symbol(monkeypatch, key):
    bad = listing(1)
    del bad[key]
    pages(monkeypatch, [bad, listing(2)])
    result = universe.scan(set(), lambda: NOW)
    assert list(result["selected"]) == ["S2"]
    assert list(result["excluded"]) == ["S1"]
