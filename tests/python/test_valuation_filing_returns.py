"""Paired filing and portfolio attribution with isolated time and data sources."""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.analysis import valuation_filing_returns as study

NOW = datetime(2026, 3, 10, 18, tzinfo=timezone.utc)
NAMES = "ABCD"


def seed(root, stamp=NOW):
    day = stamp.date().isoformat()
    state = root / "valuation_learning"
    signals = [
        dict(symbol=s, marketFetchedAt=stamp.isoformat(), metrics={"price": 10}) for s in NAMES
    ]
    daily = study._save(
        state / "daily" / f"{day}.json",
        {"registeredAt": stamp.isoformat(), "screen": {"candidates": signals}},
    )
    parent = study._save(
        state / "plans" / f"{day[:7]}.json",
        {
            "version": study.VERSION,
            "registeredAt": stamp.isoformat(),
            "dailyDigest": daily["digest"],
            "roundTripBps": 25,
            "rows": {s: {"values": {"earnings": 0.1}} for s in NAMES},
        },
    )
    issuers = {}
    for i, s in enumerate(NAMES):
        point = {
            "source": s,
            "origin": f"{stamp.year}-02-01",
            "fiscalEnd": f"{stamp.year-1}-12-31",
            "flatEps": i + 1,
            "guardedEps": 4 - i,
            "adaptive": {"epsProxy": 4 - i, "ownerCashPerShare": None if i == 0 else i},
        }
        issuers[s] = {"status": "available", "pending": point}
    report = {"asOf": day, "planDigest": parent["digest"], "issuers": issuers}
    path = root / "valuation_drivers" / stamp.strftime("%Y%m%dT%H%M%S%f.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report))
    return parent, report, path


async def facts(symbol, workspace):
    return {
        "facts": {
            "us-gaap": {
                "EarningsPerShareDiluted": {
                    "units": {
                        "USD/shares": [
                            {
                                "form": "10-K" if symbol != "D" else "20-F",
                                "accn": symbol,
                                "val": 1 + NAMES.index(symbol),
                                "start": "2025-01-01",
                                "end": "2025-12-31",
                                "filed": "2026-02-01",
                            }
                        ]
                    }
                }
            }
        }
    }


@pytest.fixture(autouse=True)
def patch(monkeypatch):
    monkeypatch.setattr(study.sec, "_fetch_companyfacts", facts)
    monkeypatch.setattr(study.sec, "_resolve_workspace", lambda _: Path("."))
    monkeypatch.setattr(study.sec, "_split_events", lambda _: [])
    monkeypatch.setenv(study.sec.SEC_USER_AGENT_ENV, "offline fixture")


def run(root, clock=NOW):
    return asyncio.run(study.run(root, lambda: clock))


def settle(root, parent):
    data = {
        "planDigest": parent["digest"],
        "version": study.VERSION,
        "months": 12,
        "status": "scored",
        "start": "2026-03-11",
        "end": "2027-03-11",
        "observed": "2027-03-12",
        "levels": {"A": [1, 2], "B": [1, 1], "C": [1, 0.5], "D": [1, 0.8], "VT": [1, 1.1]},
    }
    return study._save(root / "valuation_learning/outcomes/2026-03-12m.json", data)


def test_freeze_then_score_and_train_only_on_earlier_observations(tmp_path, monkeypatch):
    parent, _, file = seed(tmp_path)
    first = run(tmp_path)
    assert first["plan"]["size"] == 3 and first["plan"]["tilt"] == 0
    frozen = study._read(tmp_path / "valuation_filing_returns/plans/2026-03.json")["snapshot"]
    assert set(frozen["rows"]) == set("ABC")
    assert frozen["rows"]["A"]["weights"]["cash"] == pytest.approx(1 / 3)
    for k in frozen["rows"]["A"]["weights"]:
        assert sum(x["weights"][k] for x in frozen["rows"].values()) == pytest.approx(1)
    file.unlink()
    assert run(tmp_path)["plan"] == first["plan"]
    settle(tmp_path, parent)
    today = datetime(2027, 3, 12, 18, tzinfo=timezone.utc)
    assert run(tmp_path, today)["trainingPeriods"] == 0
    later = today.replace(month=4)
    seed(tmp_path, later)

    async def more(symbol, workspace):
        payload = await facts(symbol, workspace)
        entry = payload["facts"]["us-gaap"]["EarningsPerShareDiluted"]["units"]["USD/shares"][0]
        entry.update(start="2026-01-01", end="2026-12-31", filed="2027-02-01")
        return payload

    monkeypatch.setattr(study.sec, "_fetch_companyfacts", more)
    learned = run(tmp_path, later)
    assert learned["trainingPeriods"] == 1
    assert 0 < learned["plan"]["tilt"] <= 0.5
    result = learned["scores"]["2026-03"]
    assert result["net"]["guarded"] > result["net"]["equal"] > result["net"]["flat"]
    assert result["net"]["equal"] == pytest.approx(0.5 / 3 - 0.0025)
    assert result["benchmark"] == pytest.approx(0.1)
    assert not learned["livePromotion"]


def test_no_backfill_and_alignment(tmp_path):
    parent, report, path = seed(tmp_path)
    assert run(tmp_path, NOW.replace(day=11))["plan"] is None
    report["planDigest"] = "wrong"
    path.write_text(json.dumps(report))
    assert run(tmp_path)["plan"] is None
    report["planDigest"] = parent["digest"]
    report["issuers"]["A"]["pending"]["origin"] = "2027-01-01"
    path.write_text(json.dumps(report))
    assert run(tmp_path)["plan"] is None
    assert not (tmp_path / "valuation_filing_returns/plans").exists()


def test_refuse_bad_outcome_links_and_missing_primary(tmp_path):
    parent, _, _ = seed(tmp_path)
    run(tmp_path)
    later = NOW.replace(year=2028)
    assert run(tmp_path, later)["gaps"]
    score = settle(tmp_path, parent)["snapshot"]
    path = tmp_path / "valuation_learning/outcomes/2026-03-12m.json"
    for update in [{"planDigest": "wrong"}, {"start": "2026-03-10"}, {"levels": {}}, {"months": 3}]:
        study._save(path, score | update, replace=True)
        with pytest.raises(ValueError):
            run(tmp_path, later)


def test_no_identity_or_failed_fetch(tmp_path, monkeypatch):
    seed(tmp_path)
    monkeypatch.delenv(study.sec.SEC_USER_AGENT_ENV)
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        run(tmp_path)
    monkeypatch.setenv(study.sec.SEC_USER_AGENT_ENV, "fixture")

    async def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(study.sec, "_fetch_companyfacts", fail)
    assert run(tmp_path)["plan"] is None


def test_no_revised_returns_or_future_observations(tmp_path):
    parent, _, _ = seed(tmp_path)
    run(tmp_path)
    data = settle(tmp_path, parent)["snapshot"]
    with pytest.raises(ValueError, match="Future"):
        run(tmp_path)
    clock = NOW.replace(year=2028)
    run(tmp_path, clock)
    path = tmp_path / "valuation_learning/outcomes/2026-03-12m.json"
    for key, value, reason in [
        ("end", "2026-03-12", "horizon"),
        ("levels", data["levels"] | {"VT": [1, 0]}, "level"),
        ("levels", data["levels"] | {"B": [2, 1]}, "changed"),
    ]:
        study._save(path, data | {key: value}, replace=True)
        with pytest.raises(ValueError, match=reason):
            run(tmp_path, clock)
    study._save(tmp_path / "valuation_learning/plans/2026-03.json", {}, replace=True)
    with pytest.raises(ValueError, match="Parent"):
        run(tmp_path, clock)


def test_refuse_stale_price_or_subsequent_split(tmp_path, monkeypatch):
    _, report, _ = seed(tmp_path)
    item = report["issuers"]["A"]
    candidate = {"metrics": {"price": 10}, "symbol": "A"}
    for stamp in (None, "bad", "2026-01-01T00:00:00+00:00", "2026-03-10T19:00:00+00:00"):
        assert study._inputs(candidate | {"marketFetchedAt": stamp}, item, NOW) is None
    assert study._inputs(candidate, {}, NOW) is None
    monkeypatch.setattr(study.sec, "_split_events", lambda s: [(NOW.date(), 2)])
    assert study._inputs(candidate | {"marketFetchedAt": "2026-03-09T18:00:00Z"}, item, NOW) is None


def test_wrong_daily_vintage_and_clock_rollover(tmp_path):
    seed(tmp_path)
    times = iter([NOW, NOW, NOW.replace(day=11)])
    assert asyncio.run(study.run(tmp_path, lambda: next(times)))["plan"] is None
    study._save(tmp_path / "valuation_learning/daily/2026-03-10.json", {}, replace=True)
    with pytest.raises(ValueError, match="daily"):
        run(tmp_path)


def test_no_plan_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(study, "__file__", str(tmp_path / "scripts/analysis/file.py"))
    study.main()
    assert json.loads(capsys.readouterr().out)["status"] == "awaiting monthly plan"


def test_screener_through_frozen_plan_to_returns(tmp_path, monkeypatch):
    from scripts.analysis import screener, valuation_cycle, valuation_drivers

    analysis = tmp_path / "data/analysis"
    analysis.mkdir(parents=True)
    (analysis / "index.json").write_text('{"tickers":[]}')
    (analysis / "risk_policy.json").write_text("{}")
    info = {
        "currentPrice": 10,
        "fiftyTwoWeekHigh": 15,
        "averageVolume": 8000000,
        "enterpriseValue": 100000000000,
        "ebitda": 10000000000,
        "totalDebt": 2000000000,
        "totalCash": 5000000000,
        "operatingCashflow": 9000000000,
        "freeCashflow": 8000000000,
        "totalRevenue": 25000000000,
        "operatingMargins": 0.3,
        "returnOnEquity": 0.28,
        "forwardPE": 16,
        "enterpriseToEbitda": 10,
        "revenueGrowth": 0.22,
    }
    monkeypatch.setattr(screener, "_fetch_yfinance_info", lambda sym: dict(info, shortName=sym))
    target = analysis / "screener_public.json"
    screener.run_screener(
        universe_path=analysis / "empty",
        holdings_path=analysis / "empty",
        watchlist_path=analysis / "empty",
        cache_path=tmp_path / "quotes.json",
        out_path=None,
        public_out_path=target,
        competence_in_path=None,
        cli_tickers="A,B,C,D",
        refresh=True,
        use_anki=False,
        now_utc=NOW,
    )
    published = json.loads(target.read_text())["candidates"]
    assert len(published) == 4 and all(c["marketFetchedAt"] == NOW.isoformat() for c in published)
    monkeypatch.setattr(valuation_cycle, "diagnostics", lambda *_: {})
    root = tmp_path / ".agents/state"
    parent = valuation_cycle.run(tmp_path, root / "valuation_learning", NOW, 25)
    assert parent["plan"]["size"] == 4

    class Clock:
        @staticmethod
        def now(tz):
            return NOW.astimezone(tz)

    async def annual_facts(symbol, workspace):
        gaap = {}
        for year in range(2022, 2026):
            eps = NAMES.index(symbol) + 1
            for key, value in (
                ("eps", eps),
                ("income", eps * 100),
                ("shares", 100),
                ("revenue", 1000),
            ):
                unit = {"eps": "USD/shares", "shares": "shares"}.get(key, "USD")
                name = valuation_drivers.CONCEPTS[key][0]
                entries = gaap.setdefault(name, {"units": {unit: []}})["units"][unit]
                entries.append(
                    {
                        "start": f"{year}-01-01",
                        "end": f"{year}-12-31",
                        "filed": f"{year+1}-02-01",
                        "accn": f"{symbol}-{year}",
                        "form": "10-K" if symbol != "D" else "20-F",
                        "val": value,
                    }
                )
        return {"facts": {"us-gaap": gaap}}

    monkeypatch.setattr(valuation_drivers, "ROOT", tmp_path)
    monkeypatch.setattr(valuation_drivers, "datetime", Clock)
    monkeypatch.setattr(study.sec, "_fetch_companyfacts", annual_facts)
    valuation_drivers.main()
    result = run(root)
    assert result["plan"]["size"] == 3
    assert result["plan"]["excluded"] == {"D": "unverified filing or share basis"}


def test_wait_for_parent_settlement_before_suspending_training(tmp_path):
    seed(tmp_path)
    run(tmp_path)
    for day in (10, 11):
        assert not run(tmp_path, NOW.replace(year=2027, day=day))["trainingSuspended"]
    later = NOW.replace(year=2027, day=12)
    assert run(tmp_path, later)["trainingSuspended"]
    # A weekend or holiday can keep the parent's session pending.
    path = tmp_path / "valuation_learning/latest.json"
    report = {"asOf": later.isoformat(), "gaps": {}}
    study._save(path, report)
    assert not run(tmp_path, later)["trainingSuspended"]
    assert run(tmp_path, later.replace(day=13))["trainingSuspended"]
    report["gaps"]["2026-03-12m"] = {"status": "incomplete"}
    study._save(path, report, replace=True)
    assert run(tmp_path, later)["trainingSuspended"]
