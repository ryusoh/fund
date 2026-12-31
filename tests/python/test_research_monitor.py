"""Read-only issuer checks and private routing at publication boundaries."""

from __future__ import annotations

import copy
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from scripts.analysis import monitor_warnings, risk_alerts, triage_brief, valuation_freshness
from scripts.analysis import research_monitor as monitor
from scripts.analysis import xbrl_fundamentals as sec
from scripts.analysis.research_conditions import CashPeriod, watch_for

Row = dict[str, Any]
TODAY = date(2027, 8, 1)
STAMP = TODAY.isoformat()


def issuer(symbol: str = "AEHR") -> Row:
    spec: Row = dict(predictions={"guidance": "Q4 guidance met"}, reviews=["branch odds"])
    if symbol == "AEHR":
        spec = dict(
            predictions={
                "reported": "FY27 reported FCF positive",
                "owner": "FY27 owner FCF positive",
            },
            cik=1040470,
            cashPeriods=[
                dict(
                    start="2026-06-27",
                    end="2027-06-25",
                    metrics=dict(fcf="reported", ownerFcf="owner"),
                )
            ],
        )
    if symbol == "PLAB":
        spec = dict(
            predictions={"reported": "FY27 consolidated FCF positive"},
            cik=810136,
            reviews=[
                "parent cash after investment",
                "capacity utilization",
                "independent underwriting",
            ],
            cashPeriods=[dict(start="2026-11-01", end="2027-10-31", metrics=dict(fcf="reported"))],
        )
    return dict(
        symbol=symbol,
        market={},
        refresh=dict(issues=[], lastSuccess={}),
        model=dict(researchMonitor=spec, preferences=dict(researchHold="private review detail")),
        forecastOrigins={k: dict(observed="2026-12-01") for k in spec["predictions"]},
        predictions=[
            dict(
                id=key,
                claim="registered claim",
                probability=0.5,
                registered_date="2026-12-01",
                resolved=False,
                target_date="2027-12-31" if symbol == "PLAB" else "2027-09-30",
                outcome=None,
            )
            for key in spec["predictions"]
        ],
    )


def period(symbol: str = "AEHR") -> CashPeriod:
    return watch_for(issuer(symbol)).periods[0]


def facts(**kwargs: Any) -> Row:
    base = dict(
        start="2026-06-27", end="2027-06-25", filed=STAMP, form="10-K", accn="0001234567-27-000004"
    )
    tags = {
        sec.CASH_TAGS[key]: {"units": {"USD": [{**base, "val": value, **kwargs}]}}
        for key, value in dict(ocf=10, ppe=7, withholding=3).items()
    }
    return {"cik": 1040470, "facts": {"us-gaap": tags}}


def readings(cfg: Row, directory: Path, today: date = TODAY) -> dict[str, str]:
    [alert] = monitor.alerts({cfg["symbol"]: cfg}, directory, today, [])
    return {k: v["status"] for k, v in alert["research"]["checks"].items()}


def test_sec_cash_flows_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Clock(date):
        @classmethod
        def today(cls) -> Clock:
            return cls.fromisoformat(STAMP)

    async def fetch(symbol: str, workspace: Path) -> Row:
        assert symbol == "AEHR"
        return facts()

    monkeypatch.setenv(sec.SEC_USER_AGENT_ENV, "synthetic fixture")
    monkeypatch.setattr(sec, "date", Clock)
    monkeypatch.setattr(sec, "_fetch_companyfacts", fetch)
    monkeypatch.setattr(sec, "_split_events", lambda *_: [])
    bundle = sec.fetch_xbrl_fundamentals("AEHR", workspace=tmp_path, research_periods=[period()])
    assert bundle and bundle["researchCash"][period().end]["ownerFcf"] == 0
    cfg = issuer()
    valuation_freshness.filings(cfg, bundle, None, TODAY)
    assert list(readings(cfg, tmp_path).values())[:2] == ["PASS", "FAIL"]
    original = cfg["predictions"][0].copy()
    for change in (
        dict(registered_date=None),
        dict(outcome=False),
        dict(outcome_source="stray"),
        dict(probability=True),
    ):
        cfg["predictions"][0] = dict(original, **change)
        assert list(readings(cfg, tmp_path).values())[0] == "UNKNOWN"
    cfg["predictions"][0] = original
    for corruption in (dict(ocf=None), dict(fcf=-1), dict(ppe=-1), dict(annual=True, form="10-Q")):
        cfg["refresh"]["researchCash"] = {
            period().end: dict(bundle["researchCash"][period().end], **corruption)
        }
        assert list(readings(cfg, tmp_path).values())[0] == "UNKNOWN"
    cfg["refresh"]["researchCash"] = bundle["researchCash"]
    p = cfg["predictions"][0]
    p.update(
        resolved=True,
        outcome=True,
        target_date=STAMP,
        resolved_date=STAMP,
        outcome_available_date=STAMP,
        outcome_observation="FY27 cash flow statement",
        outcome_source="https://www.sec.gov/Archives/edgar/data/1040470/000123456727000004/annual.htm",
        outcome_source_sha256="c" * 64,
    )
    assert readings(cfg, tmp_path)["FY27 reported FCF positive"] == "PASS"
    p["outcome"] = False
    assert readings(cfg, tmp_path)["FY27 reported FCF positive"] == "UNKNOWN"
    valuation_freshness.filings(cfg, None, None, TODAY)
    assert "researchCash" not in cfg["refresh"]
    assert list(readings(cfg, tmp_path).values())[:2] == ["UNKNOWN", "UNKNOWN"]


@pytest.mark.parametrize(
    "changes",
    [
        dict(start="2026-05-30"),
        dict(form="10-Q"),
        dict(filed="2027-08-02"),
        dict(accn="bad"),
        dict(val=float("inf")),
        dict(val=True),
        dict(val=-1),
    ],
)
def test_invalid_annual_evidence(changes: Row, tmp_path: Path) -> None:
    cfg = issuer()
    cfg["refresh"]["researchCash"] = {
        period(cfg["symbol"]).end: sec.cash_facts(period(), facts(**changes), TODAY)
    }
    assert list(readings(cfg, tmp_path).values())[:2] == ["UNKNOWN", "UNKNOWN"]


def test_no_mixing_cash_statements_or_missing_withholding(tmp_path: Path) -> None:
    for bad in [None, {"us-gaap": None}]:
        assert not sec.cash_facts(period(), {"cik": 1040470, "facts": bad}, TODAY)
    f = facts()
    assert not sec.cash_facts(period("PLAB"), f, TODAY)
    rows = f["facts"]["us-gaap"][sec.CASH_TAGS["withholding"]]["units"]["USD"]
    rows.append(dict(rows[0], val=0))
    rows.insert(0, None)
    cfg = issuer()
    cfg["refresh"]["researchCash"] = {period(cfg["symbol"]).end: sec.cash_facts(period(), f, TODAY)}
    assert list(readings(cfg, tmp_path).values())[:2] == ["PASS", "UNKNOWN"]
    rows[-1].update(accn="0001234567-27-000005")
    assert not sec.cash_facts(period(), f, TODAY)
    rows[-1].update(filed="2027-08-02", form="10-K/A")
    revised = sec.cash_facts(period(), f, TODAY + timedelta(days=1))
    assert "fcf" not in revised and revised["form"] == "10-K/A"


def test_interim_cash_is_never_annualized(tmp_path: Path) -> None:
    cfg = issuer()
    interim = facts(end="2026-09-25", filed="2026-11-06", form="10-Q")
    now = date(2026, 12, 15)
    cfg["refresh"]["researchCash"] = {
        period(cfg["symbol"]).end: sec.cash_facts(period(), interim, now)
    }
    assert list(readings(cfg, tmp_path, now).values())[:2] == ["PENDING", "PENDING"]
    assert list(readings(cfg, tmp_path).values())[:2] == ["UNKNOWN", "UNKNOWN"]


def test_only_dated_unambiguous_evidence_counts(tmp_path: Path) -> None:
    cfg = issuer("PLAB")
    record = dict(
        date=STAMP,
        reviewBy="2027-08-03",
        researchCheck="capacity utilization",
        result="PASS",
        claim="private excerpt",
        source_url="https://www.sec.gov/Archives/edgar/data/810136/000081013626000013/plab-20261222.htm",
    )
    evidence = tmp_path / "evidence/PLAB.jsonl"
    evidence.parent.mkdir()
    evidence.write_text(json.dumps(record))
    label = "capacity utilization"
    assert readings(cfg, tmp_path)[label] == "PASS"
    assert readings(cfg, tmp_path, TODAY - timedelta(days=1))[label] == "UNKNOWN"
    assert readings(cfg, tmp_path, TODAY + timedelta(days=2))[label] == "UNKNOWN"
    for change in (dict(result="FAIL"), dict(source_url=""), dict(valid_from="2028-01-01")):
        evidence.write_text(json.dumps(record) + "\n" + json.dumps(dict(record, **change)))
        assert readings(cfg, tmp_path)[label] == "UNKNOWN"
    renewal = dict(record, date=record["reviewBy"], reviewBy="2027-09-03")
    expired = dict(record, result="FAIL")
    for pair in ((expired, renewal), (renewal, expired)):
        evidence.write_text("\n".join(map(json.dumps, pair)))
        assert readings(cfg, tmp_path, date(2027, 8, 3))[label] == "PASS"
        assert readings(cfg, tmp_path, date(2027, 8, 2))[label] == "FAIL"
        assert readings(cfg, tmp_path, date(2027, 9, 3))[label] == "UNKNOWN"
    evidence.write_text(json.dumps(dict(record, valid_to=STAMP)))
    assert readings(cfg, tmp_path)[label] == "UNKNOWN"
    evidence.write_text("invalid")
    assert readings(cfg, tmp_path)[label] == "UNKNOWN"


def test_missing_overdue_and_unverified_outcomes(tmp_path: Path) -> None:
    cfg = issuer("MRVL")
    cfg["model"]["preferences"].clear()
    cfg["refresh"]["eventHold"] = True
    p = cfg["predictions"][0]
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "PENDING"
    p.update(target_date=STAMP)
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"
    p.update(resolved=True, outcome=True, resolved_date=STAMP, notes="verified")
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"
    p.update(
        resolved=True,
        outcome=False,
        resolved_date=STAMP,
        probability=0.5,
        registered_date="2026-12-01",
        outcome_available_date=STAMP,
        outcome_source="https://www.marvell.com/company/newsroom/results.html",
        outcome_source_sha256="a" * 64,
        outcome_observation="Q4 release table 1",
    )
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "FAIL"
    p.update(outcome=True)
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "PASS"
    for change in (
        dict(resolved_date="2027-08-02"),
        dict(outcome=1),
        dict(outcome_observation=""),
        dict(outcome_source="https://example.org/"),
        dict(outcome_available_date="2027-08-02"),
    ):
        cfg["predictions"] = [dict(p, **change)]
        assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"
    cfg["predictions"] = [p]
    del cfg["forecastOrigins"]
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"
    cfg["forecastOrigins"] = {}
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"
    cfg["forecastOrigins"] = {p["id"]: dict(observed=STAMP)}
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"
    cfg["predictions"] = [p, p]
    assert readings(cfg, tmp_path)["Q4 guidance met"] == "UNKNOWN"


def test_wake_only_on_material_changes_or_monthly(tmp_path: Path) -> None:
    cfg = issuer("CBRS")
    cfg["model"]["preferences"].clear()
    cfg["refresh"]["issues"] = ["retired thesis"]
    active = {"CBRS": cfg, "OTHER": dict(symbol="OTHER")}
    before = copy.deepcopy(active)
    first = monitor.alerts(active, tmp_path, TODAY, [])
    assert active == before
    assert len(first) == 1 and first[0]["id"] == "RESEARCH:CBRS"
    assert monitor_warnings.route(first[0]) == "RESEARCH_PENDING"
    assert triage_brief.research_tasks([], first, "abc")[0]["kind"] == "source_review"
    cfg["market"]["price"] = 100
    same = monitor.alerts(active, tmp_path, TODAY + timedelta(days=29), first)
    assert not triage_brief.research_tasks(first, same, "def")
    due = monitor.alerts(active, tmp_path, TODAY + timedelta(days=30), same)
    assert len(triage_brief.research_tasks(same, due, "ghi")) == 1
    assert not risk_alerts.diff_alerts(same, due)["new"]
    cfg["market"]["lookthrough"] = {"dilutedShares": 123456789}
    changed = monitor.alerts(active, tmp_path, TODAY, first)
    assert changed[0]["detail"] == first[0]["detail"]
    assert len(triage_brief.research_tasks(first, changed, "ghi")) == 1
    cfg["predictions"][0]["notes"] = "private note"
    result = monitor.alerts(active, tmp_path, TODAY, changed)
    assert "private" not in json.dumps(result) and "123456789" not in json.dumps(result)
    assert len(triage_brief.research_tasks(changed, result, "abc")) == 1
    assert "retired thesis" in cfg["refresh"]["issues"]


def test_monitor_extends_to_new_issuers_without_leaking_private_fields(tmp_path: Path) -> None:
    cfg = issuer()
    cfg["symbol"] = "OTHER"
    del cfg["model"]["researchMonitor"]
    assert readings(cfg, tmp_path) == {"independent underwriting": "UNKNOWN"}
    rows = monitor.alerts({"OTHER": cfg}, tmp_path, TODAY, [])
    body = risk_alerts.render_issue_body(rows, STAMP)
    assert "private" not in body
    assert "RESEARCH_PENDING" in body
    assert "RESEARCH:OTHER" in body
    assert triage_brief._valid_trigger("RESEARCH:OTHER", "OTHER", {"OTHER"})
    assert not triage_brief._valid_trigger("RESEARCH:ABC", "OTHER", {"OTHER"})


def test_consolidated_flow_does_not_clear_parent_underwriting(tmp_path: Path) -> None:
    cfg = issuer("PLAB")
    filed = date(2027, 12, 15)
    data = facts(start="2026-11-01", end="2027-10-31", filed=str(filed))
    data["cik"] = 810136
    cfg["refresh"]["researchCash"] = {
        period(cfg["symbol"]).end: sec.cash_facts(period("PLAB"), data, filed)
    }
    checks = readings(cfg, tmp_path, filed)
    assert checks["FY27 consolidated FCF positive"] == "PASS"
    assert checks["parent cash after investment"] == "UNKNOWN"
    assert checks["independent underwriting"] == "UNKNOWN"
    assert (
        readings(cfg, tmp_path, filed + timedelta(days=366))["FY27 consolidated FCF positive"]
        == "UNKNOWN"
    )
    assert cfg["model"]["preferences"]["researchHold"]


def test_new_issuer_and_two_years_only_need_configuration(tmp_path: Path) -> None:
    cfg = issuer()
    cfg["symbol"] = "XYZ"
    spec = cfg["model"]["researchMonitor"]
    spec["cik"] = 987654
    spec["predictions"]["next"] = "FY28 cash"
    spec["cashPeriods"].append(dict(start="2027-06-26", end="2028-06-30", metrics=dict(fcf="next")))
    cfg["forecastOrigins"]["next"] = dict(observed="2027-01-01")
    cfg["predictions"].append(dict(cfg["predictions"][0], id="next", target_date="2028-09-30"))
    first, second = watch_for(cfg).periods
    early = facts()
    early["cik"] = spec["cik"]
    late = facts(
        start=second.start, end=second.end, filed="2028-07-25", accn="0001234567-28-000001"
    )
    for name, tag in early["facts"]["us-gaap"].items():
        new = late["facts"]["us-gaap"][name]["units"]["USD"][0]
        if name == sec.CASH_TAGS["ppe"]:
            new["val"] = 11
        tag["units"]["USD"].append(new)
    as_of = date(2028, 7, 26)
    cfg["refresh"]["researchCash"] = {
        p.end: sec.cash_facts(p, early, as_of) for p in (first, second)
    }
    checks = readings(cfg, tmp_path, as_of)
    assert checks["FY27 reported FCF positive"] == "PASS"
    assert checks["FY28 cash"] == "FAIL"
    cfg["predictions"][-1]["target_date"] = "2027-09-30"
    assert readings(cfg, tmp_path, as_of)["FY28 cash"] == "UNKNOWN"


@pytest.mark.parametrize(
    "change",
    [
        dict(unrecognized=True),
        dict(predictions=[]),
        dict(reviews=["bad|label"]),
        dict(reviews=["duplicate", "duplicate"]),
        dict(cik=False),
        dict(
            cashPeriods=[dict(start="2026-06-27", end="2026-09-25", metrics=dict(fcf="reported"))]
        ),
        dict(cashPeriods=[dict(start="2026-06-27", end="2027-06-25", metrics=dict(fcf="typo"))]),
        dict(
            cashPeriods=[
                dict(start="2026-06-27", end="2027-06-25", metrics=dict(fcf="reported")),
                dict(start="2026-07-01", end="2027-06-30", metrics=dict(fcf="owner")),
            ]
        ),
    ],
)
def test_invalid_watch_is_rejected(change: Row) -> None:
    cfg = issuer()
    cfg["model"]["researchMonitor"].update(change)
    with pytest.raises(ValueError):
        watch_for(cfg)


def test_registered_watches_reference_existing_predictions() -> None:
    for path in (Path(__file__).resolve().parents[2] / "valuation/assumptions").glob("*.json"):
        cfg = json.loads(path.read_text())
        watch = watch_for(cfg)
        targets = {p["id"]: p["target_date"] for p in cfg.get("predictions", [])}
        assert set(watch.predictions) <= targets.keys(), path
        for period in watch.periods:
            assert all(targets[key] >= period.end for key in period.metrics.values()), path


def test_conditional_ownership_does_not_release_marvell_hold(tmp_path: Path) -> None:
    cfg = issuer("MRVL")
    cfg["model"]["preferences"].clear()
    label = "ownership and dilution"
    cfg["model"]["researchMonitor"]["reviews"].append(label)
    cfg["refresh"]["eventHold"] = True
    source = Path(__file__).resolve().parents[2] / "valuation/evidence/MRVL.jsonl"
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    (record,) = [r for r in rows if r.get("researchCheck") == label and r["date"] == "2026-12-31"]
    assert record["direction"] == "neutral" and record["strength"] == 0
    evidence = tmp_path / "evidence/MRVL.jsonl"
    evidence.parent.mkdir()
    evidence.write_text(json.dumps(record))
    before = copy.deepcopy(cfg)
    current = readings(cfg, tmp_path, date(2027, 1, 29))
    assert current[label] == "PASS" and current["branch odds"] == "UNKNOWN"
    assert readings(cfg, tmp_path, date(2027, 1, 30))[label] == "UNKNOWN"
    assert cfg == before
