import asyncio
import json
from datetime import date

import httpx
import pytest

from scripts.analysis import valuation_drivers as vd


def facts():
    gaap = {}
    for i, year in enumerate(range(2017, 2024)):
        numbers = dict(
            revenue=100 + 10 * i,
            income=10 + i * i,
            cash=15 + 2 * i,
            capex=4,
            sbc=1,
            shares=10,
            eps=1 + i * i / 10,
        )
        for k, v in numbers.items():
            name = vd.CONCEPTS[k][0]
            unit = {"eps": "USD/shares", "shares": "shares"}.get(k, "USD")
            points = gaap.setdefault(name, {"units": {unit: []}})["units"][unit]
            points.append(
                dict(
                    start=f"{year}-01-01",
                    end=f"{year}-12-31",
                    val=v,
                    filed=f"{year+1}-02-01",
                    accn=f"filing-{year}",
                    form="10-K",
                )
            )
    return {"facts": {"us-gaap": gaap}}


def test_annual_as_of_and_later_facts():
    raw = facts()
    data = raw["facts"]["us-gaap"]
    eps = data["EarningsPerShareDiluted"]["units"]["USD/shares"]
    eps.append(eps[0] | dict(filed="2018-03-01", accn="revision", val=999))
    rows = vd.statements(raw, date(2022, 1, 1), [(date(2019, 1, 1), 2), (date(2023, 1, 1), 5)])
    assert len(rows) == 4
    assert rows[0]["eps"] == 0.5 and rows[0]["shares"] == 20
    assert rows[1]["shares"] == 10
    assert rows[0]["accession"] == "filing-2017"
    eps.append(eps[0] | {"val": 123})
    eps[1]["accn"] = "different"
    eps[2]["form"] = "10-Q"
    data[vd.CONCEPTS["income"][0]]["units"]["USD"][3]["filed"] = "2024-02-01"
    assert vd.statements(raw, date(2022, 1, 1), []) == []


def test_forward_only_replay_and_cash_reconciliation():
    rows = vd.statements(facts(), date(2024, 2, 1), [])
    report = vd.replay(rows)
    assert len(report["resolved"]) == 3
    assert report["pending"]["trainingCount"] == 3
    assert report["pending"]["trendWeights"]["margin"] != 0.5
    assert set(report["meanAbsoluteError"]["epsErrors"]) == {
        "flat",
        "median",
        "trend",
        "adaptive",
        "guarded",
    }
    assert report["resolved"][0]["actual"]["ownerCashPerShare"] == pytest.approx((23 - 4 - 1) / 10)
    for i in range(4, len(rows)):
        issued = vd.replay(rows[:i])["pending"]
        outcome = report["resolved"][i - 4]
        assert all(outcome[k] == v for k, v in issued.items())
        assert outcome["origin"] < outcome["resolved"]
        assert issued["trainingCount"] == i - 4
    assert vd.replay(rows[:4] + rows[5:])["pending"] is None
    assert vd.replay(rows[:4] + rows[5:])["resolved"] == []


def test_invalid_and_stale_statements():
    raw = facts()
    raw["facts"]["us-gaap"][vd.CONCEPTS["shares"][0]]["units"]["shares"][0]["val"] = 0
    assert len(vd.statements(raw, date(2024, 3, 1), [])) == 6
    assert vd.research("TEST", raw, date(2024, 2, 2))["status"] == "available"
    report = vd.research("TEST", raw, date(2026, 2, 2))
    assert report["pending"] is None and report["status"] == "stale"
    assert vd.research("TEST", {}, date(2026, 2, 2))["status"].startswith("insufficient")


def test_collector_fails_closed_without_identity_and_tracks_missing(tmp_path, monkeypatch):
    monkeypatch.delenv(vd.sec.SEC_USER_AGENT_ENV, raising=False)
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        asyncio.run(vd.collect(tmp_path, date.today()))
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(
        json.dumps({"tickers": [{"symbol": s} for s in ["VT", "TEST", "MISS", "OTHER"]]})
    )

    async def stub(symbol, workspace):
        if symbol == "OTHER":
            raise RuntimeError("ticker=OTHER not found in the SEC ticker map")
        if symbol == "MISS":
            raise TimeoutError
        return facts()

    monkeypatch.setattr(vd.sec, "_fetch_companyfacts", stub)
    monkeypatch.setattr(vd.sec, "_resolve_workspace", lambda _: tmp_path)
    monkeypatch.setattr(vd, "ROOT", tmp_path)
    monkeypatch.setenv(vd.sec.SEC_USER_AGENT_ENV, "offline fixture")
    with pytest.raises(SystemExit):
        vd.main()
    files = list((tmp_path / ".agents/state/valuation_drivers").glob("*.json"))
    results = json.loads(files[0].read_text())["issuers"]
    assert set(results) == {"TEST", "MISS", "OTHER"}
    assert results["OTHER"]["status"] == "unmapped"
    assert results["MISS"] == {"status": "unavailable", "error": "TimeoutError"}


def submissions():
    return dict(
        cik="0000000123",
        name="Example",
        tickers=[],
        filings=dict(
            files=[],
            recent=dict(
                accessionNumber=["a", "b"],
                filingDate=["2025-01-01", "2024-01-01"],
                isXBRL=[0, 0],
                isInlineXBRL=[0, 0],
            ),
        ),
    )


@pytest.mark.parametrize(
    "change",
    [
        {"isXBRL": [0, 1]},
        {"isInlineXBRL": [1, 0]},
        {"isXBRL": [0]},
        {"isInlineXBRL": [0, False]},
        {"accessionNumber": ["a", "a"]},
        {"filingDate": ["2025-01-01", "2026-01-01"]},
    ],
)
def test_no_exclusion_on_ambiguous_or_tagged_history(change):
    data = submissions()
    data["filings"]["recent"].update(change)
    with pytest.raises(ValueError):
        vd._filing_history(data, date(2025, 1, 1))


@pytest.mark.parametrize(
    "scenario",
    ["deregistered", "mapped", "pending", "archive", "conflict", "changed", "outage", "failed"],
)
def test_driver_requires_confirmed_absence_after_http_failure(tmp_path, monkeypatch, scenario):
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text('{"tickers":[{"symbol":"TEST"}]}')
    monkeypatch.setattr(vd, "ROOT", tmp_path)
    monkeypatch.setattr(vd.sec, "_resolve_workspace", lambda _: tmp_path)
    monkeypatch.setenv(vd.sec.SEC_USER_AGENT_ENV, "offline fixture")
    if scenario == "pending":
        monkeypatch.setattr(vd.forward, "outstanding", lambda _: {"TEST"})
    data = submissions()
    if scenario == "archive":
        data["filings"]["files"] = [{"name": "more.json"}]
    if scenario == "conflict":
        data["cik"] = "0000000124"
    if scenario == "mapped":
        data["tickers"] = ["TEST"]
    paths = []

    async def get(self, url, **kwargs):
        paths.append(url)
        request = httpx.Request("GET", url)
        if url.endswith("/company_tickers.json"):
            cik = 124 if scenario == "changed" and len(paths) > 1 else 123
            row = dict(ticker="TEST", cik_str=cik, title="Example")
            return httpx.Response(200, request=request, json={"0": row})
        if "/companyfacts/" in url:
            return httpx.Response(500 if scenario == "outage" else 404, request=request)
        assert "/submissions/" in url
        return httpx.Response(403 if scenario == "failed" else 200, request=request, json=data)

    async def skip_sleep(self, *args):
        pass

    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    monkeypatch.setattr(vd.sec.SecDownloader, "_rate_limit", skip_sleep)
    monkeypatch.setattr(vd.sec.SecDownloader, "_retry_backoff", skip_sleep)
    verified = scenario in {"mapped", "deregistered"}
    if verified:
        vd.main()
    else:
        with pytest.raises(SystemExit, match="1"):
            vd.main()
    report = json.loads(
        next((tmp_path / ".agents/state/valuation_drivers").glob("*.json")).read_text()
    )
    item = report["issuers"]["TEST"]
    if verified:
        assert item == dict(
            status="no XBRL filings",
            cik=data["cik"],
            latestFiled="2025-01-01",
            filingCount=2,
            submissionsDigest=vd._hash(data),
        )
    else:
        assert item["status"] == "unavailable"
    if scenario in {"pending", "outage", "changed"}:
        assert all("/submissions/" not in url for url in paths)
    assert not report["international"] and not report["prospective"]["pending"]


def test_reject_inconsistent_share_scale_and_keep_eps_without_capex():
    raw = facts()
    gaap = raw["facts"]["us-gaap"]
    shares = gaap[vd.CONCEPTS["shares"][0]]["units"]["shares"]
    shares[0]["val"] /= 1000
    del gaap[vd.CONCEPTS["capex"][0]]
    gaap["ProfitLoss"] = gaap.pop(vd.CONCEPTS["income"][0])
    rows = vd.statements(raw, date(2025, 1, 1), [])
    assert len(rows) == 6 and rows[0]["end"] == "2018-12-31"
    result = vd.replay(rows)
    assert result["cashPairs"] == 0 and "cashErrors" not in result["meanAbsoluteError"]
    assert result["pending"]["adaptive"]["ownerCashPerShare"] is None
    assert result["pending"]["guardedEps"] == rows[-1]["eps"]


def test_guarded_eps_uses_only_prior_completed_errors():
    rows = vd.statements(facts(), date(2024, 3, 1), [])
    for i, row in enumerate(rows):
        row.update(revenue=100 * 1.1**i, margin=0.1, eps=1.1**i)
    r = vd.replay(rows)
    assert all(point["adaptiveShare"] == 0 for point in r["resolved"])
    assert r["pending"]["adaptiveShare"] == pytest.approx(3 / 7)
    assert rows[-1]["eps"] < r["pending"]["guardedEps"] < r["pending"]["adaptive"]["epsProxy"]


def test_share_basis_break_never_teaches_dilution():
    raw = facts()
    gaap = raw["facts"]["us-gaap"]
    shares = gaap[vd.CONCEPTS["shares"][0]]["units"]["shares"]
    eps = gaap["EarningsPerShareDiluted"]["units"]["USD/shares"]
    for i in (5, 6):
        shares[i]["val"] *= 10
        eps[i]["val"] /= 10
    through = date(2024, 3, 1)
    result = vd.replay(vd.statements(raw, through, []))
    assert result["basisBreaks"] == ["filing-2022"]
    assert result["pending"] is None
    assert len(result["resolved"]) == 1
    assert result["resolved"][0]["resolved"] == "2022-02-01"
    shares.append(shares[4] | {"val": 100, "filed": shares[5]["filed"], "accn": shares[5]["accn"]})
    repaired = vd.replay(vd.statements(raw, through, [(date(2022, 6, 1), 10)]))
    assert repaired["basisBreaks"] == []
    assert len(repaired["resolved"]) == 3
    # A smaller restatement can escape the gross share-count guard.
    shares[-1]["val"] = 110
    assert vd.replay(vd.statements(raw, through, [(date(2022, 6, 1), 10)]))["basisBreaks"]
    assert not vd.replay(vd.statements(raw, date(2022, 3, 1), []))["basisBreaks"]


def test_training_restarts_after_unverified_basis():
    rows = vd.statements(facts(), date(2024, 3, 1), [])
    later = [
        r | {"start": f"{y}-01-01", "end": f"{y}-12-31", "filed": f"{y+1}-02-01", "shares": 100}
        for y, r in enumerate(rows[:4], 2024)
    ]
    replayed = vd.replay(rows + later)
    assert len(replayed["resolved"]) == 3
    assert replayed["pending"]["trainingCount"] == 0
    assert replayed["currentBasisPairs"] == 0 and not replayed["meanAbsoluteError"]


def test_frozen_universe_join_is_optional_and_verified(tmp_path):
    folder = tmp_path / ".agents/state/valuation_learning/plans"
    folder.mkdir(parents=True)
    plan = {"registeredAt": "2024-01-02T01:00:00+00:00", "rows": {"TEST": {}, "EXTRA": {}}}
    path = folder / "2024-01.json"
    record = {"snapshot": plan, "digest": vd._hash(plan)}
    path.write_text(json.dumps(record))
    assert vd._universe(tmp_path, date(2024, 1, 3), ["TEST"]) == (
        ["TEST", "EXTRA"],
        record["digest"],
    )
    assert vd._universe(tmp_path, date(2024, 2, 3), ["TEST"]) == (["TEST"], None)
    with pytest.raises(ValueError):
        vd._universe(tmp_path, date(2024, 1, 1), [])
    plan["rows"]["BAD"] = {}
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        vd._universe(tmp_path, date(2024, 1, 3), [])


def test_comparisons_do_not_pool_per_share_errors_across_companies():
    def issuer(flat, adaptive):
        return {
            "meanAbsoluteError": {
                "epsErrors": {"flat": flat, "median": flat, "adaptive": adaptive, "guarded": flat}
            }
        }

    results = vd.comparisons(
        {"A": issuer(1, 2), "B": issuer(1000, 10), "C": {"status": "unavailable"}}
    )
    assert results["epsErrors.adaptive.flat"] == {"lower": 1, "higher": 1, "tied": 0}
    assert results["epsErrors.guarded.flat"]["tied"] == 2
    assert sum(results["cashErrors.adaptive.trend"].values()) == 0


def test_amazon_split_preserves_prior_forecast_and_comparable_shares():
    raw = facts()
    gaap = raw["facts"]["us-gaap"]
    shares = gaap[vd.CONCEPTS["shares"][0]]["units"]["shares"]
    earnings = gaap["EarningsPerShareDiluted"]["units"]["USD/shares"]
    for i in (5, 6):
        shares[i]["val"] *= 20
        earnings[i]["val"] /= 20
    shares.append(shares[4] | {"filed": shares[5]["filed"], "accn": shares[5]["accn"], "val": 200})
    events = vd.sec._split_events("AMZN")
    before = vd.statements(raw, date(2022, 6, 5), events)
    after = vd.statements(raw, date(2022, 6, 6), events)
    assert before[-1]["shares"] == 10
    assert after[-1]["shares"] == 200
    assert after[-1]["eps"] == pytest.approx(before[-1]["eps"] / 20)
    outcome = vd.research("AMZN", raw, date(2024, 3, 1))
    assert outcome["basisBreaks"] == []
    assert len(outcome["resolved"]) == 3
    assert outcome["pending"]["trainingCount"] == 3


def test_dilution_comparative_uses_same_filing_and_split_basis():
    raw = facts()
    shares = raw["facts"]["us-gaap"][vd.CONCEPTS["shares"][0]]["units"]["shares"]
    comparison = dict(shares[0], filed=shares[1]["filed"], accn=shares[1]["accn"])
    shares.append(comparison)
    rows = vd.statements(raw, date(2022, 1, 1), [(date(2020, 1, 1), 2)])
    assert rows[1]["priorShares"] == rows[1]["shares"] == 20
    assert rows[2]["priorShares"] is None
    shares.append(dict(comparison, val=25))
    assert vd.statements(raw, date(2022, 1, 1), [])[1]["priorShares"] is None
