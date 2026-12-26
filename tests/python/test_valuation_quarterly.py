"""Offline fiscal quarter registration, settlement and calibration."""

import asyncio
import json
from datetime import date, datetime, timezone

import pytest

from scripts.analysis import valuation_quarterly as q

NOW = datetime(2026, 2, 4, 12, tzinfo=timezone.utc)
LATER = NOW.replace(month=5)
CFG = {
    "symbol": "ABC",
    "model": {"preferences": {"horizon": 5, "overrides": {"eps": 999}}},
    "scenarios": [
        {
            "id": "base",
            "prob": 0.75,
            "growth": {"epsCagr": 0.1, "nearTermYears": 2, "nearTermCagr": 0.4641},
        },
        {"id": "bear", "prob": 0.25, "growth": {"epsCagr": 0}},
        {"name": "RETIRED high", "prob": 1.0},
    ],
}


def fact(start, end, filed, val, form="10-Q"):
    return dict(start=start, end=end, filed=filed, val=val, accn="filing-" + filed, form=form)


Q1 = fact("2025-01-01", "2025-03-31", "2025-05-01", 2)
FY = fact("2025-01-01", "2025-12-31", "2026-02-01", 10, "10-K")
NEXT = fact("2026-01-01", "2026-03-31", "2026-05-01", 3)


def facts(*entries):
    shares = [e | {"val": e.get("shares", 100)} for e in entries]
    return {
        "facts": {
            "us-gaap": {
                q.EPS: {"units": {"USD/shares": list(entries)}},
                q.sec.SHARES_CONCEPTS[0]: {"units": {"shares": shares}},
            }
        }
    }


def series(on=NOW):
    return q._series("ABC", facts(Q1, FY, NEXT), on.date())


def test_diluted_first_filing_and_ambiguous_facts():
    data = facts(
        Q1,
        FY,
        NEXT,
        NEXT | {"filed": "2026-05-02", "val": 999},
        NEXT | {"form": "20-F", "val": 111},
        NEXT | {"filed": "2026-03-29", "val": 123},
        NEXT | {"accn": None, "val": 222},
    )
    assert q._series("ABC", data, NOW.date()) == series()
    result = q._series("ABC", data, LATER.date())
    assert len(result) == 2 and result[-1]["v"] == 11
    assert result[-1]["accessions"] == [NEXT["accn"]]
    data["facts"]["us-gaap"][q.EPS]["units"]["USD/shares"].append(NEXT | {"val": 9})
    assert q._series("ABC", data, LATER.date()) == series()
    assert not q._series("ABC", facts(FY | {"form": "10-Q"}), NOW.date())


def test_reported_eps_calibration_uses_rates_only():
    growth = dict(epsCagr=0.31, nearTermYears=2, nearTermCagr=0.44, firstYearEps=4.33)
    cfg = {
        "model": {"preferences": {"horizon": 5, "overrides": {"eps": 3.65}}},
        "scenarios": [{"id": "base", "prob": 1.0, "growth": growth}],
    }
    proposed = q._proposal(cfg, series()[0] | {"v": 1.60}, NOW)
    assert proposed["scenario"] == pytest.approx(1.60 * 1.44**0.25)
    assert growth["firstYearEps"] == 4.33
    with pytest.raises(ValueError, match="invalid scenario"):
        q._proposal(cfg | {"scenarios": [{"prob": 1.0}]}, series()[0], NOW)


def test_freeze_growth_and_score_next_quarter_only(tmp_path):
    cfg = {"ABC": CFG}
    first = q._advance(tmp_path, cfg, {"ABC": series()}, NOW)
    assert first["pending"] == 1
    key = q.forward._key("ABC", FY["end"])
    frozen = q.forward._origins(tmp_path)[key]["snapshot"]
    assert frozen["flat"] == 10
    assert frozen["scenario"] == pytest.approx(10.75)
    assert frozen["blend"] == pytest.approx(10.375)
    assert q._advance(tmp_path, {"ABC": {}}, {"ABC": series()}, NOW) == first
    report = q._advance(tmp_path, cfg, {"ABC": series(LATER)}, LATER)
    assert report["scored"] == 1 and report["pending"] == 1
    assert report["absoluteErrorVsFlat"]["scenario"]["lower"] == 1
    assert report["scoredIssuers"] == 1
    assert report["meanAbsoluteErrorOverBase"]["flat"] == pytest.approx(0.1)
    assert report["meanAbsoluteErrorOverBase"]["scenario"] == pytest.approx(0.025)
    assert report["nextScenarioShare"] == 0.5
    second = q.forward._origins(tmp_path)[q.forward._key("ABC", NEXT["end"])]["snapshot"]
    assert second["training"] == [] and second["flat"] == 11
    later = q._advance(
        tmp_path, {"B": CFG}, {"ABC": series(LATER), "B": series(LATER)}, LATER.replace(day=5)
    )
    assert later["nextScenarioShare"] == pytest.approx(0.6)
    assert q.forward._origins(tmp_path)[key]["snapshot"] == frozen
    assert q._read(tmp_path / "scores" / f"{key}.json")["snapshot"]["errors"][
        "blend"
    ] == pytest.approx(-0.625)
    with pytest.raises(ValueError, match="score link"):
        q._advance(tmp_path, cfg, {}, NOW)


def test_split_scales_all_forecasts_and_preserves_origin(tmp_path, monkeypatch):
    q._advance(tmp_path, {"ABC": CFG}, {"ABC": series()}, NOW)
    record = next(iter(q.forward._origins(tmp_path).values()))
    monkeypatch.setattr(q.sec, "_split_events", lambda _: [(date(2026, 3, 1), 10)])
    points = q._series("ABC", facts(Q1, FY, NEXT | {"val": 0.3, "shares": 1000}), LATER.date())
    score = q._settle(record, points, LATER)
    assert score["splitFactor"] == 10
    assert score["relativeAbsoluteError"]["scenario"] == pytest.approx(0.025)
    assert score["errors"]["scenario"] == pytest.approx(-0.025)
    assert record["snapshot"]["flat"] == 10


def test_refuse_missing_revised_or_nonadjacent_quarters(tmp_path):
    q._advance(tmp_path, {"ABC": CFG}, {"ABC": series()}, NOW)
    record = next(iter(q.forward._origins(tmp_path).values()))
    assert q._settle(record, [], LATER) == "missing or changed base filing"
    assert q._settle(record, series(), LATER) is None
    assert q._settle(record, series(), LATER.replace(month=10)) == "overdue"
    points = series(LATER)
    points[1]["end"] = "2026-06-30"
    assert q._settle(record, points, LATER) == "nonconsecutive fiscal quarter"
    assert q._advance(tmp_path, {}, {}, LATER)["gaps"]


def test_eligibility_and_dilution(tmp_path):
    base = series()[0]
    with pytest.raises(ValueError, match="outside"):
        q._proposal(CFG, base, NOW.replace(month=3, day=17))
    with pytest.raises(ValueError, match="nonpositive"):
        q._proposal(CFG, base | {"v": -1}, NOW)
    with pytest.raises(ValueError, match="invalid horizon"):
        q._proposal(CFG | {"model": {"preferences": {"horizon": 0}}}, base, NOW)
    with pytest.raises(ValueError, match="invalid scenario"):
        q._proposal(CFG | {"scenarios": [{"prob": 1, "growth": {"epsCagr": -1}}]}, base, NOW)
    diluted = CFG | {"model": {"preferences": {"horizon": 5, "dilutionRate": 0.1}}}
    assert q._proposal(diluted, base, NOW)["scenario"] == pytest.approx(10.75 / 1.1**0.25)
    result = q._advance(tmp_path, {"ABC": CFG | {"scenarios": []}, "D": CFG}, {"ABC": [base]}, NOW)
    assert result["pending"] == 0 and len(result["excluded"]) == 2


def test_fetch_retry_and_follow_removed_issuer(tmp_path, monkeypatch):
    directory = tmp_path / "data/analysis"
    directory.mkdir(parents=True)
    index = directory / "index.json"
    index.write_text(json.dumps({"tickers": [{"symbol": "ABC"}, {"symbol": "VT"}]}))
    (directory / "ABC.json").write_text(json.dumps(CFG))
    calls = []

    async def fetch(symbol, workspace):
        calls.append(symbol)
        if len(calls) == 2:
            raise RuntimeError("offline")
        return facts(Q1, FY, NEXT)

    monkeypatch.setattr(q.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setenv(q.sec.SEC_USER_AGENT_ENV, "offline fixture")

    def run(stamp):
        return asyncio.run(q.run(tmp_path, lambda: stamp))

    with pytest.raises(ValueError, match="Timezone"):

        async def fake(*_):
            return {}

        with monkeypatch.context() as patch:
            patch.setattr(q.sec, "_fetch_companyfacts", fake)
            run(NOW.replace(tzinfo=None))
    assert run(NOW)["pending"] == 1
    index.write_text('{"tickers":[]}')
    assert run(LATER)["fetchErrors"] == {"ABC": "RuntimeError"}
    assert run(LATER)["scored"] == 1
    assert run(LATER)["scored"] == 1
    assert calls == ["ABC"] * 3
    index.write_text('{"tickers":[{"symbol":"ABC"},{"symbol":"ABC"}]}')
    with pytest.raises(ValueError, match="ticker"):
        run(NOW)
    monkeypatch.delenv(q.sec.SEC_USER_AGENT_ENV)
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        run(NOW)


def test_cli_alerts_on_missing_sources(monkeypatch):
    async def fake(*_):
        return {"fetchErrors": {"ABC": "unavailable"}, "gaps": {}}

    monkeypatch.setattr(q, "run", fake)
    with pytest.raises(SystemExit):
        q.main()


def test_undocumented_share_shift_and_ambiguous_input(tmp_path):
    q._advance(tmp_path, {"ABC": CFG}, {"ABC": series()}, NOW)
    record = next(iter(q.forward._origins(tmp_path).values()))
    data = facts(Q1, FY, NEXT | {"shares": 1000})
    assert (
        q._settle(record, q._series("ABC", data, LATER.date()), LATER)
        == "unverified diluted share basis"
    )
    shares = data["facts"]["us-gaap"][q.sec.SHARES_CONCEPTS[0]]["units"]["shares"]
    shares.append(shares[1] | {"val": 1000})
    with pytest.raises(ValueError, match="missing diluted shares"):
        q._proposal(CFG, q._series("ABC", data, NOW.date())[0], NOW)
    shares.clear()
    assert q._series("ABC", data, NOW.date())[0]["shares"] is None


def test_local_and_provider_errors_do_not_block_quarterly_settlement(tmp_path, monkeypatch):
    directory = tmp_path / "data/analysis"
    directory.mkdir(parents=True)
    names = ["ABC", "NEW", "BAD", "OTHER", "BROKEN", "NULL"]
    (directory / "index.json").write_text(json.dumps({"tickers": [{"symbol": s} for s in names]}))
    for name in names:
        (directory / f"{name}.json").write_text(json.dumps(CFG | {"symbol": name}))
    state = tmp_path / ".agents/state/valuation_quarterly"
    q._advance(state, {"ABC": CFG}, {"ABC": series()}, NOW)
    origins = q.forward._origins(state)
    (directory / "ABC.json").unlink()
    (directory / "BAD.json").write_text("private broken content")
    (directory / "OTHER.json").write_text(json.dumps(CFG))
    (directory / "NULL.json").write_text(json.dumps(CFG | {"symbol": "NULL", "scenarios": [None]}))
    calls = []

    async def fetch(symbol, workspace):
        calls.append(symbol)
        if symbol == "BROKEN":
            return {"facts": None}
        return facts(Q1, FY, NEXT)

    monkeypatch.setattr(q.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setenv(q.sec.SEC_USER_AGENT_ENV, "offline fixture")
    result = asyncio.run(q.run(tmp_path, lambda: LATER))
    assert calls == ["ABC", "BROKEN", "NEW", "NULL"]
    assert result["scored"] == result["pending"] == 1
    assert set(result["configErrors"]) == {"ABC", "BAD", "OTHER", "NULL"}
    assert set(result["fetchErrors"]) == {"BROKEN"}
    assert "private" not in json.dumps(result)
    assert q._read(state / "latest.json")["snapshot"] == result
    assert all(q.forward._origins(state)[k] == r for k, r in origins.items())
    assert {v["snapshot"]["symbol"] for v in q.forward._origins(state).values()} == {"ABC", "NEW"}
    calls.clear()
    assert asyncio.run(q.run(tmp_path, lambda: LATER)) == result
    assert "ABC" not in calls


def test_cli_alerts_on_missing_config(monkeypatch):
    async def fake(*_):
        return {"fetchErrors": {}, "gaps": {}, "configErrors": {"ABC": "FileNotFoundError"}}

    monkeypatch.setattr(q, "run", fake)
    with pytest.raises(SystemExit):
        q.main()


def test_invalid_split_ledger_still_stops_registration(tmp_path, monkeypatch):
    directory = tmp_path / "data/analysis"
    directory.mkdir(parents=True)
    (directory / "index.json").write_text('{"tickers":[{"symbol":"ABC"}]}')
    (directory / "ABC.json").write_text(json.dumps(CFG))

    async def fetch(*_):
        return facts(Q1, FY)

    def invalid(symbol):
        raise ValueError("Invalid split ledger")

    monkeypatch.setattr(q.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setattr(q.sec, "_split_events", invalid)
    monkeypatch.setenv(q.sec.SEC_USER_AGENT_ENV, "offline fixture")
    with pytest.raises(ValueError, match="split ledger"):
        asyncio.run(q.run(tmp_path, lambda: NOW))
