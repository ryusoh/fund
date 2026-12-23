"""Synthetic year-to-date filings and immutable interim estimates."""

import asyncio
from datetime import datetime, timezone

import pytest

from scripts.analysis import valuation_daily
from scripts.analysis import valuation_interim as m


def utc(day):
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc)


NOW = utc("2024-05-01")
BASE = dict(
    start="2023-01-01",
    end="2023-12-31",
    filed="2024-02-01",
    accession="base",
    revenue=100,
    margin=0.1,
    cashMargin=0.16,
    sbcMargin=0.02,
    concepts={k: k for k in ("revenue", "income", "cash", "capex", "sbc")},
)


def facts():
    gaap = {}
    for key, (a, b) in dict(
        revenue=(20, 30), income=(1, 6), cash=(5, 7), capex=(1, 2), sbc=(1, 1)
    ).items():
        gaap[key] = {
            "units": {
                "USD": [
                    dict(
                        start=f"{y}-01-01",
                        end=f"{y}-03-31",
                        filed="2024-04-30",
                        accn="q1",
                        fp="Q1",
                        form="10-Q",
                        val=v,
                    )
                    for y, v in [(2023, a), (2024, b)]
                ]
            }
        }
    return {"facts": {"us-gaap": gaap}}


def origin(root, s="X", day="2024-02-02"):
    key = m.forward._key(s, BASE["end"])
    p = dict(
        symbol=s,
        registeredAt=utc(day).isoformat(),
        base=BASE,
        predictions={"eps": {"adaptive": 1}, "cash": {"adaptive": 1.4}},
        point={"adaptive": {"revenue": 100, "shares": 10}},
    )
    return key, m._save(root / "valuation_forward/origins" / (key + ".json"), p)


def test_timely_seasonal_estimates_and_ambiguous_cash():
    data = facts()
    assert not m._disclosure(BASE, data, utc("2024-04-29").date())
    assert not m._disclosure(BASE, data, utc("2024-09-01").date())
    pair = m._disclosure(BASE, data, NOW.date())
    margins = m._margins(BASE, pair)
    assert margins["eps"] == pytest.approx({"ytd": 0.2, "seasonal": 15 / 110})
    assert margins["cash"] == pytest.approx({"ytd": 4 / 30, "seasonal": 15 / 110})
    capex = data["facts"]["us-gaap"]["capex"]["units"]["USD"]
    capex.append(capex[-1] | {"val": -1})
    assert "cash" not in m._margins(BASE, m._disclosure(BASE, data, NOW.date()))
    assert m._quarter(180) == 2 and m._quarter(270) == 3 and m._quarter(365) is None


@pytest.mark.parametrize(
    "patch",
    [
        {"fp": "Q2"},
        {"form": "10-K"},
        {"end": "2023-03-22"},
        {"accn": "other"},
        {"val": 101},
        {"val": 0},
        {"start": "bad"},
    ],
)
def test_reject_mismatched_or_invalid_ytd(patch):
    data = facts()
    data["facts"]["us-gaap"]["revenue"]["units"]["USD"][0].update(patch)
    assert m._disclosure(BASE, data, NOW.date()) is None


def test_reject_conflicting_accession_and_period():
    for patch in ({"accn": "conflict"}, {"end": "2024-03-30"}, {"val": 19}):
        data = facts()
        entries = data["facts"]["us-gaap"]["income"]["units"]["USD"]
        entries.append(entries[1] | patch)
        assert not m._disclosure(BASE, data, NOW.date())


def test_issuer_balance_late_scores_and_metric_specific_learning(tmp_path):
    _, item = origin(tmp_path)
    pair = m._disclosure(BASE, facts(), NOW.date())
    win = {
        "quarter": 1,
        "symbol": "A",
        "observed": "2024-04-30",
        "errors": {"eps": {"annual": 1, "seasonal": 0.5, "ytd": 0}},
    }
    unknown = {1: {"eps": set(), "cash": set()}}
    p = m._plan(
        item, pair, [win, win | {"quarter": 2}, win | {"observed": "2024-05-01"}], unknown, NOW
    )
    assert len(p["training"]) == 1
    weights = p["weights"]["eps"]
    assert weights["ytd"] > weights["seasonal"] > weights["annual"]
    assert sum(weights.values()) == pytest.approx(1)
    assert p["weights"]["cash"]["ytd"] == pytest.approx(1 / 3)
    assert m._weights([win] * 9, "eps", set()) == weights
    assert m._weights([win], "eps", {"A"})["ytd"] == pytest.approx(1 / 3)


@pytest.fixture
def active(monkeypatch):
    monkeypatch.setenv(m.sec.SEC_USER_AGENT_ENV, "synthetic")
    monkeypatch.setattr(m, "_utc", lambda: NOW)
    monkeypatch.setattr(m.drivers, "statements", lambda *_: [BASE])
    monkeypatch.setattr(m.sec, "_resolve_workspace", lambda: None)
    monkeypatch.setattr(m.sec, "_split_events", lambda *_: [])

    async def fetch(symbol, workspace):
        if symbol == "BAD":
            raise RuntimeError("not stored")
        return {} if symbol == "EMPTY" else facts()

    monkeypatch.setattr(m.sec, "_fetch_companyfacts", fetch)


def test_first_registration_final_split_and_incomplete_cash(tmp_path, active, monkeypatch):
    key, record = origin(tmp_path)
    origin(tmp_path, "EMPTY")
    origin(tmp_path, "BAD")
    state = tmp_path / "valuation_interim"
    report = asyncio.run(m.run(tmp_path))
    assert report["registered"] == 1 and report["fetchErrors"] == {"BAD": "RuntimeError"}
    path = state / "plans" / f"{key}-1.json"
    plan = m._read(path)
    assert asyncio.run(m.run(tmp_path)) == report
    assert plan == m._read(path)
    target = dict(end="2024-12-31", filed="2025-02-01", margin=0.2, concepts=BASE["concepts"])
    outcome = dict(
        origin=record["digest"],
        symbol="X",
        target=target,
        observed=utc("2025-02-01").isoformat(),
        splitFactor=2,
        actual={"eps": 1},
    )
    source = tmp_path / "valuation_forward/scores" / (key + ".json")
    m._save(source, outcome)
    with pytest.raises(ValueError, match="Mismatched"):
        asyncio.run(m.run(tmp_path))
    monkeypatch.setattr(m, "_utc", lambda: utc("2025-02-03"))
    scored = asyncio.run(m.run(tmp_path))
    assert scored["scored"] == 1 and scored["gaps"] == {path.stem: ["cash"]}
    eps = scored["perShareScaledByForecastSales"]["Q1.eps"]["meanAbsoluteError"]
    assert eps["ytd"] == 0 and eps["annual"] == pytest.approx(0.1)
    assert scored["margin"]["Q1.eps"]["meanAbsoluteError"]["seasonal"] == pytest.approx(
        0.2 - 15 / 110
    )
    assert asyncio.run(m.run(tmp_path)) == scored
    monkeypatch.setattr(m, "_utc", lambda: utc("2025-02-02"))
    with pytest.raises(ValueError, match="Future interim"):
        asyncio.run(m.run(tmp_path))
    m._save(source, outcome | {"splitFactor": 3}, replace=True)
    with pytest.raises(ValueError, match="Broken interim score"):
        asyncio.run(m.run(tmp_path))
    source.unlink()
    with pytest.raises(ValueError, match="disappeared"):
        asyncio.run(m.run(tmp_path))


def test_changed_or_missing_origin_and_overdue(tmp_path, active, monkeypatch):
    key, _ = origin(tmp_path)
    asyncio.run(m.run(tmp_path))
    monkeypatch.setattr(m.drivers, "statements", lambda *_: [])
    assert asyncio.run(m.run(tmp_path))["excluded"][key] == "changed annual basis"
    monkeypatch.setattr(m, "_utc", lambda: utc("2025-09-01"))
    assert asyncio.run(m.run(tmp_path))["gaps"] == {key + "-1": ["cash", "eps"]}
    (tmp_path / "valuation_forward/origins" / f"{key}.json").unlink()
    with pytest.raises(ValueError, match="Broken interim plan"):
        asyncio.run(m.run(tmp_path))


def test_clock_identity_and_daily_step(tmp_path, active, monkeypatch):
    assert "interim" in valuation_daily.STEPS
    origin(tmp_path, day="2024-06-02")
    with pytest.raises(ValueError, match="Future annual"):
        asyncio.run(m.run(tmp_path))
    times = iter([NOW, utc("2024-05-02")])
    monkeypatch.setattr(m, "_utc", lambda: next(times))
    with pytest.raises(ValueError, match="UTC day"):
        asyncio.run(m.run(tmp_path))
    monkeypatch.delenv(m.sec.SEC_USER_AGENT_ENV)
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        asyncio.run(m.run(tmp_path))


def test_latest_ytd_only_and_no_regression_to_old_quarter(tmp_path, active, monkeypatch):
    raw = facts()
    for block in raw["facts"]["us-gaap"].values():
        entries = block["units"]["USD"]
        for r in list(entries):
            entries.append(
                r | dict(end=r["start"][:4] + "-09-30", filed="2024-10-15", fp="Q3", accn="q3")
            )
    assert m._disclosure(BASE, raw, NOW.date())["quarter"] == 1
    monkeypatch.setattr(m, "_utc", lambda: utc("2024-11-01"))

    async def fetch(*_):
        return raw

    monkeypatch.setattr(m.sec, "_fetch_companyfacts", fetch)
    key, _ = origin(tmp_path)
    assert asyncio.run(m.run(tmp_path))["registered"] == 1
    plans = tmp_path / "valuation_interim/plans"
    assert [f.stem for f in plans.glob("*.json")] == [key + "-3"]
    assert asyncio.run(m.run(tmp_path))["registered"] == 1
