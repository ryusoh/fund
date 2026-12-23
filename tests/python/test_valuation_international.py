"""Isolated 20-F disclosure and prospective scoring checks."""

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from scripts.analysis import valuation_drivers as drivers
from scripts.analysis import valuation_international as m

NOW = datetime(2024, 4, 2, tzinfo=timezone.utc)
LATER = NOW.replace(year=2025)


def facts(end=2024, namespace="ifrs-full", unit="EUR"):
    tree = {}
    for year in range(2020, end + 1):
        for y in (year - 1, year):
            profit = 100 + 10 * (y - 2020)
            data = dict(
                profit=profit,
                parent=profit,
                eps=profit / 10,
                shares=10,
                revenue=profit * 5,
                operatingCash=profit * 2,
            )
            for key, value in data.items():
                units = tree.setdefault(m.TAGS[namespace][key], {"units": {}})["units"]
                currency = {"shares": "shares", "eps": unit + "/shares"}.get(key, unit)
                units.setdefault(currency, []).append(
                    dict(
                        form="20-F",
                        filed=f"{year+1}-04-01",
                        start=f"{y}-01-01",
                        end=f"{y}-12-31",
                        accn=f"a{year}",
                        val=value,
                    )
                )
    return {"facts": {namespace: tree}, "cik": 124}


def entries(raw, key):
    return raw["facts"]["ifrs-full"][m.TAGS["ifrs-full"][key]]["units"]


def series(now=NOW, raw=None):
    return m.statements(raw or facts(), now.date())


@pytest.mark.parametrize("namespace", list(m.TAGS))
def test_comparatives_control_currency_and_time(namespace):
    raw = facts(namespace=namespace)
    profit = raw["facts"][namespace][m.TAGS[namespace]["profit"]]["units"]
    profit["USD"] = deepcopy(profit["EUR"][1::2])
    rows = series(NOW, raw)
    assert len(rows) == 4 and rows[-1]["currency"] == "EUR"
    point = m.replay(rows)["pending"]["profit"]
    assert point["estimates"] == {"flat": 130, "trend": 140, "equal": 135, "adaptive": 135}
    later = m.replay(series(LATER, raw))
    assert later["historical"]["profit"][0]["point"] == point
    assert later["pending"]["profit"]["trendWeight"] == pytest.approx(0.6)
    profit["USD"] = deepcopy(profit["EUR"])
    assert not m.replay(series(NOW, raw))["pending"]


def test_reject_unverified_eps_and_keep_operating_results():
    raw = facts()
    entries(raw, "eps")["EUR/shares"][-2]["val"] /= 2
    entries(raw, "shares")["shares"][-2]["val"] *= 2
    item = m.replay(series(LATER, raw))
    assert item["unmatchedOrigins"]["eps"] == ["a2023"]
    assert not item["historical"]["eps"] and "eps" not in item["pending"]
    assert set(item["pending"]) == {"revenue", "profit", "operatingCash"}
    entries(raw, "revenue")["EUR"][-1]["val"] = -1
    entries(raw, "operatingCash")["EUR"][-1]["accn"] = "other"
    entries(raw, "operatingCash")["EUR"][-1]["filed"] = "2025-04-02"
    assert set(m.replay(series(LATER, raw))["pending"]) == {"profit"}


def test_first_accession_conflicts_stubs_and_ambiguity():
    raw = facts()
    cells = entries(raw, "profit")["EUR"]
    final = cells[-1]
    cells.extend(
        [
            final | {"form": "20-F/A"},
            final | {"start": "2024-09-01"},
            final | {"val": None, "form": "6-K"},
        ]
    )
    assert series(LATER, raw)[-1]["current"]["profit"] == 140
    cells.append(final | {"accn": "alternate"})
    assert "current" not in series(LATER, raw)[-1]
    cells[-1] = final | {"val": 999}
    assert "current" not in series(LATER, raw)[-1]
    assert m._predict([0, 0, 0, 0], []) is None


def test_freeze_score_and_learn_only_after_observation(tmp_path):
    initial = m.replay(series())
    panel = {"A": initial}
    assert m.advance(tmp_path, panel, [], NOW)["registered"] == 1
    (origin,) = m.forward._origins(tmp_path).values()
    assert origin["snapshot"]["pending"]["profit"]["estimates"]["blend"] == 132.5
    assert "blend" not in initial["pending"]["profit"]["estimates"]
    assert m.advance(tmp_path, panel, [], NOW)["registered"] == 1
    assert m.advance(tmp_path, {}, [], NOW)["gaps"]
    panel["A"] = m.replay(series(LATER))
    r = m.advance(tmp_path, panel, [], LATER)
    assert r["scored"] == 1 and r["registered"] == 2
    assert r["prospective"]["profit"]["meanScaledAbsoluteError"]["blend"] == pytest.approx(
        7.5 / 115
    )
    assert all(not x["snapshot"]["training"] for x in m.forward._origins(tmp_path).values())
    r = m.advance(tmp_path, {"B": panel["A"], **panel}, [], LATER + timedelta(days=1))
    assert r["registered"] == 3 and not r["livePromotion"]
    latest = m.forward._origins(tmp_path)[m.forward._key("B", "2024-12-31")]["snapshot"]
    assert latest["pending"]["profit"]["adaptiveWeight"] == pytest.approx(0.6)
    assert len(latest["training"]) == 1
    with pytest.raises(ValueError, match="origin"):
        m.advance(tmp_path, {}, [], NOW - timedelta(days=2))


def test_partial_outcome_and_closed_windows(tmp_path):
    rows = series()
    panel = {"A": m.replay(rows), "B": m.replay(rows[:2])}
    with pytest.raises(ValueError, match="timezone"):
        m.advance(tmp_path, panel, [], NOW.replace(tzinfo=None))
    assert not m.advance(tmp_path, panel, ["A"], NOW)["registered"]
    assert not m.advance(tmp_path, panel, [], LATER)["registered"]
    m.advance(tmp_path, panel, [], NOW)
    (origin,) = m.forward._origins(tmp_path).values()
    assert m._score(origin, rows, LATER.replace(year=2026)) == "overdue"
    later = series(LATER)
    assert m._score(origin, later, NOW) == "invalid target date"
    later[-1]["currency"] = "USD"
    assert m._score(origin, later, LATER) == "unmatched filing basis"
    later[-1]["currency"] = "EUR"
    del later[-1]["current"]["eps"]
    r = m.advance(tmp_path, {"A": m.replay(later)}, ["A"], LATER)
    assert list(r["gaps"].values()) == [["eps"]]
    assert "eps" not in r["prospective"]
    with pytest.raises(ValueError, match="outcome"):
        m.advance(tmp_path, {}, [], NOW)


def test_collect_outstanding_without_changing_domestic_panel(tmp_path, monkeypatch):
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps({"tickers": []}))
    m.advance(
        tmp_path / ".agents/state/valuation_international", {"A": m.replay(series())}, [], NOW
    )

    async def fetch(symbol, workspace):
        assert symbol == "A"
        return facts()

    monkeypatch.setattr(m.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setattr(m.sec, "_resolve_workspace", lambda _: tmp_path)
    monkeypatch.setenv(m.sec.SEC_USER_AGENT_ENV, "offline fixture")
    r = asyncio.run(drivers.collect(tmp_path, LATER.date()))
    assert r["followupOnly"] == ["A"]
    assert not r["issuers"]["A"]["pending"]
    assert r["international"]["A"]["pending"]


def test_identity_and_no_duplicate_issuer_vote(tmp_path):
    raw = facts()
    assert not series(NOW, raw | {"cik": 0})
    a = m.replay(series(LATER, raw))
    b = m.replay(series(LATER, raw | {"cik": "0000000124"}))
    assert a == b
    panel = {"AAA": a, "BBB": b}
    assert m.advance(tmp_path, panel, [], LATER)["historical"]["profit"]["issuers"] == 1
