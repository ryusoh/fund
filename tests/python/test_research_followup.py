"""Closing or repricing a position cannot complete independent issuer research."""

import json
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone

import pytest

from scripts.analysis import research_followup as followup
from scripts.analysis import research_inbox as inbox
from scripts.analysis import research_rebuild as rebuild
from scripts.analysis import research_watch as watch
from scripts.analysis.valuation_snapshot import digest

DAY = date(2026, 5, 12)
SOURCE = dict(
    eventId="launch",
    url="https://issuer.example/release",
    kind="primary",
    published="2026-05-07T13:00:00Z",
    file="source.txt",
)
INPUT = dict(sources=[SOURCE], thesis="BROKEN", price=12, maxWeight=0)
MILESTONE = dict(
    id="renewal", claim="Renewal signed", eventId="launch", locator="p.2", status="unresolved"
)


def issuer():
    return dict(
        symbol="ABC",
        market=dict(eps=-2),
        position=dict(shares=0, constraints=dict(maxWeight=0)),
        scenarios=[dict(name="RETIRED bull")],
        decision_journal=[dict(date=d, action="CLOSE_LONG") for d in ("2026-05-11", "2026-04-10")],
        belief_state=dict(thesis_intact_probability=0.05),
        predictions=[],
    )


def prices(ticker, a=100, b=110):
    return dict(
        symbol=ticker,
        priceBasis="rawClose",
        priceBasisVerified=True,
        daily=dict(bars=[dict(d="2026-04-13", c=a), dict(d=str(DAY), c=b)]),
    )


def manifest(stock, market):
    data = dict(tickers={row["symbol"]: dict(history=digest(row)) for row in (stock, market)})
    return dict(data, revision=digest(data))


@pytest.fixture()
def desk(tmp_path, monkeypatch, capsys):
    tmp_path.chmod(0o700)
    monkeypatch.setenv("FUND_INBOX_DIR", str(tmp_path))
    journal = tmp_path / "research.sqlite"
    journal.touch(mode=0o600)
    (tmp_path / "source.txt").write_text("Issuer primary")
    configs = {"ABC": issuer(), "XYZ": dict(symbol="XYZ", market=dict(eps=1))}
    scan = dict(generatedAt="2026-05-12T00:00:00Z", edgarCheckedCount=2, flags=[], errors=[])
    feed = {
        "analysis/ABC.history": prices("ABC"),
        "analysis/VT.history": prices("VT", 100, 104),
        "analysis/event_flags": scan,
    }
    feed["analysis/snapshot/manifest"] = manifest(
        feed["analysis/ABC.history"], feed["analysis/VT.history"]
    )
    clock = [datetime(2026, 5, 12, 12, tzinfo=timezone.utc)]
    monkeypatch.setattr(followup, "_now", lambda: clock[0])
    monkeypatch.setattr(inbox, "_read", lambda rev, path: feed[path])
    monkeypatch.setattr(
        inbox, "_publication", lambda head: ("pub", dict(asOf=str(DAY), alerts=[]), configs)
    )
    monkeypatch.setattr(inbox.triage, "_git", lambda *args: "head")

    def call(action="list", payload=None, *, error="", symbol="ABC"):
        argv = ["followup", action]
        if action != "list":
            argv.append(symbol)
        if payload is not None:
            (tmp_path / "in.json").write_text(json.dumps(payload))
            argv.append("in.json")
        status = inbox.main(argv)
        result = capsys.readouterr()
        if error:
            assert status == 2 and error in result.err and not result.out, result
            return None
        assert status == 0, result
        return json.loads(result.out)

    return call, clock, configs, feed, journal


def answer(packet):
    role = packet["role"]
    return dict(
        role=role,
        worker=role,
        blind=True,
        packetId=packet["packetId"],
        thesis="sale",
        counterevidence="pilot",
        drivers=[
            dict(
                eventId="launch",
                channel="hardware",
                end="2027-10-01",
                locator="p.2",
                unit="units",
                calculation="volume times profit",
                overlap="one order",
                reversal="no renewal",
                estimate=10,
                impactPerShare=1 if role == "alpha" else -1,
            )
        ],
    )


def proposal(call):
    return dict(
        pairId=call("reveal")["pairId"],
        newThesis="new market",
        difference="new buyers",
        funding="leases",
        overlap="no netting",
        falsifier="no orders",
        nextTest="next filing",
        milestones=[MILESTONE],
        noContractReason="spot sales",
    )


def review(packet):
    return dict(
        reviewId=packet["reviewId"],
        verdict="PASS",
        worker="check",
        verifiedSources=True,
        limitations="funding not validated",
    )


def freeze(call, data=INPUT):
    packets = call("start", data)
    for packet in packets.values():
        call("submit", answer(packet))
    return proposal(call)


def test_quiet_publication_repeats_without_reopening_trades(desk):
    call, clock, configs, feed, journal = desk
    first = call()
    assert set(first["queue"]) == {"ABC"} and first["eventScanComplete"]
    task = first["queue"]["ABC"]
    assert task["closures"] == ["2026-04-10"] and task["nextReview"] == "2026-05-10"
    assert task["research"] == "DUE" and len(task["reasons"]) == 4
    assert task["opportunity"]["2026-04-10"]["spreadPp"] == pytest.approx(6)
    assert call() == first
    with closing(sqlite3.connect(journal)) as db:
        assert db.execute("SELECT count(*) FROM followups").fetchone() == (1,)
    sealed = call("draft", freeze(call))
    assert call("review") == sealed
    v1 = call("confirm", review(sealed))
    assert v1["version"] == 1 and v1["parent"] is None and not v1["tradeAuthorized"]
    assert configs["ABC"] == issuer()
    configs["ABC"]["decision_journal"].append(dict(date="2026-05-13", action="EXIT"))
    clock[0] += timedelta(days=29)
    assert not call()["eventScanComplete"]
    assert call()["queue"]["ABC"]["research"] == "TRACK"
    call("start", INPUT, error="not due")
    clock[0] += timedelta(days=1)
    assert call()["queue"]["ABC"]["research"] == "DUE"
    second = freeze(call)
    call("draft", dict(second, milestones=[dict(MILESTONE, id="other")]), error="Carry forward")
    second["milestones"] = [dict(MILESTONE, status="refuted")]
    v2 = call("confirm", review(call("draft", second)))
    assert v2["parent"] == v1["reviewId"] and v2["version"] == 2
    assert call("history")["versions"] == [v1, v2]
    del configs["ABC"]
    clock[0] += timedelta(days=30)
    task = call()["queue"]["ABC"]
    assert task["missingCoverage"] and task["research"] == "DUE"
    assert task["milestones"][0]["status"] == "refuted"
    assert task["valuation"] == "SHADOW_ONLY" and task["tradeAuthorized"] is False


def test_isolation_and_receipt_integrity(desk, tmp_path):
    call, clock, _, _, journal = desk
    call("packet", error="No open")
    call("start", INPUT, symbol="XYZ", error="Not enrolled")
    call("start", dict(sources=[dict(SOURCE, kind="internal")]), error="Primary")
    call(
        "start",
        dict(sources=[dict(SOURCE, published="2026-05-12T12:01:00Z")]),
        error="after cutoff",
    )
    call("start", dict(sources=[SOURCE, SOURCE]), error="Duplicate")
    packets = call("start", INPUT)
    assert call("packet") == packets
    assert set(packets["alpha"]) == {"symbol", "role", "as_of", "cutoff", "sources", "packetId"}
    assert "BROKEN" not in json.dumps(packets)
    call("start", INPUT, error="Resume")
    a, b = map(answer, packets.values())
    call("submit", dict(a, blind=False), error="Contaminated")
    call("submit", dict(a, packetId=b["packetId"]), error="Wrong packet")
    call("submit", dict(a, drivers=b["drivers"]), error="assigned side")
    assert call("submit", a) == dict(frozen=["alpha"])
    call("reveal", error="Freeze both")
    call("submit", a, error="frozen")
    call("submit", dict(b, worker="ALPHA "), error="independent")
    (tmp_path / "source.txt").write_text("replaced")
    call("submit", b, error="Source changed")
    (tmp_path / "source.txt").write_text("Issuer primary")
    call("submit", b)
    data = proposal(call)
    call("draft", dict(data, pairId="fake"), error="Wrong frozen")
    call("draft", dict(data, milestones=[]), error="business outcomes")
    draft = call("draft", data)
    call("draft", data, error="Draft frozen")
    check = review(draft)
    call("confirm", dict(check, reviewId="wrong"), error="Wrong draft")
    call("confirm", dict(check, worker="alpha"), error="Independent review")
    call("confirm", dict(check, verdict="HOLD"), error="pending")
    assert call()["queue"]["ABC"]["research"] == "IN_PROGRESS"
    call("abandon", dict(reason="contamination"))
    assert call()["queue"]["ABC"]["research"] == "DUE" and not call("history")["versions"]
    clock[0] += timedelta(seconds=1)
    call("start", INPUT)
    call("submit", a, error="Wrong packet")
    with closing(sqlite3.connect(journal)) as db, db:
        db.execute("UPDATE followups SET digest='broken'")
    call(error="Damaged")


def test_new_information_survives_concurrent_research(desk, tmp_path):
    call, clock, configs, feed, _ = desk
    due = dict(id="check", target_date="2026-05-17", resolved=False)
    configs["ABC"]["predictions"] = [due]
    configs["ABC"]["decision_journal"][0]["review_date"] = "2026-05-19"
    data = freeze(call)
    event = call("event", SOURCE)
    assert call("event", SOURCE) == event
    call("confirm", review(call("draft", data)))
    assert call()["queue"]["ABC"]["pendingSignals"] == [event["signal"]]
    (tmp_path / "other.txt").write_text("New release")
    other = dict(SOURCE, file="other.txt", url="https://issuer.example/other", eventId="other")
    call("start", dict(sources=[other]), error="Missing new event")
    call("start", dict(sources=[dict(SOURCE, eventId="changed")]), error="Changed event")
    clock[0] += timedelta(seconds=1)
    call("confirm", review(call("draft", freeze(call))))
    call("event", SOURCE)
    task = call()["queue"]["ABC"]
    assert task["research"] == "TRACK" and task["nextReview"] == "2026-05-17"
    clock[0] += timedelta(days=5)
    assert call()["queue"]["ABC"]["pendingSignals"] == ["due/check/2026-05-17"]
    call("confirm", review(call("draft", freeze(call))))
    assert call()["queue"]["ABC"]["nextReview"] == "2026-05-19"
    clock[0] += timedelta(days=2)
    due.update(resolved=True, resolved_date="2026-05-19", outcome=False)
    feed["analysis/event_flags"]["flags"] = [dict(ticker="ABC", url=other["url"])]
    assert len(call()["queue"]["ABC"]["pendingSignals"]) == 3
    feed["analysis/event_flags"]["flags"] = []
    call("start", INPUT, error="Missing new event")
    call("confirm", review(call("draft", freeze(call, dict(sources=[SOURCE, other])))))
    configs["ABC"]["pendingReports"] = [other["url"]]
    assert call()["queue"]["ABC"]["research"] == "TRACK"


def test_contract_stresses_are_separate(desk):
    call = desk[0]
    data = freeze(call)
    branch = dict(
        status="unknown", trigger="breach", reversal="extension", eventId="launch", locator="p.2"
    )
    risk = dict(
        exposurePV=11,
        delayYears=1,
        discountRate=0.1,
        trancheFraction=0.1,
        creditPV=2,
        lostDaysPV=3,
        calculation="constant contribution",
        branches=dict.fromkeys(rebuild.BRANCHES, branch),
    )
    call("draft", dict(data, contract=dict(risk, branches={})), error="Incomplete")
    call("draft", dict(data, contract=dict(risk, trancheFraction=1)), error="partial loss")
    receipt = call("draft", dict(data, contract=risk))
    assert receipt["draft"]["alternativeStressPerShare"] == pytest.approx(
        dict(cure=0, delay=-1, credit=-2, lost_days=-3, tranche_cancel=-1.1, contract_cancel=-11)
    )


def test_closures_and_eligibility_are_independent():
    company = issuer()
    company["decision_journal"].extend(
        [dict(date="2026-05-15", action="BUY"), dict(date="2026-05-16", action="EXIT")]
    )
    assert watch.closures(company) == ["2026-04-10", "2026-05-16"]
    assert watch.candidates({"DEF": dict(market=dict(eps=-1))}) == {
        "DEF": dict(closures=[], reasons=["non-positive-eps"])
    }
    assert "XYZ" in watch.candidates(
        {"XYZ": dict(market=dict(eps=2), scenarios=[dict(name="RETIRED")])}
    )


def test_no_proxy_for_missing_mismatched_or_unverified_marks():
    stock, market = prices("ABC"), prices("VT")

    def score(end=DAY):
        feed = {
            "analysis/snapshot/manifest": manifest(stock, market),
            "analysis/ABC.history": stock,
            "analysis/VT.history": market,
        }
        return watch.opportunity("ABC", "2026-04-10", "pub", end, lambda rev, path: feed[path])

    assert score(DAY + timedelta(days=5))["status"] == "UNAVAILABLE"
    market["priceBasisVerified"] = False
    assert score()["status"] == "UNAVAILABLE"
    market["priceBasisVerified"] = True
    market["daily"]["bars"][0]["d"] = "2026-04-14"
    assert score()["status"] == "UNAVAILABLE"
    market["daily"]["bars"][0]["d"] = "2026-04-13"
    market["daily"]["bars"].append(dict(d="2026-05-13", c=130))
    assert score(DAY + watch.DAY)["status"] == "UNAVAILABLE"
    stock["daily"]["bars"].append(dict(d="2026-05-13", c=120))
    assert score(DAY + watch.DAY)["horizons"]["30"]["spreadPp"] == pytest.approx(-10)
    assert score()["end"] == str(DAY)


def test_corroboration_keeps_distinct_sources_and_late_receipts(desk, tmp_path):
    call, clock, configs, feed, journal = desk
    (tmp_path / "customer.txt").write_text("Customer corroboration")
    customer = dict(SOURCE, file="customer.txt", url="https://buyer.example/pilot")
    call("event", SOURCE)
    first = freeze(call)
    call("event", customer)
    assert set(call()["queue"]["ABC"]["requiredSources"]) == {SOURCE["url"], customer["url"]}
    call("confirm", review(call("draft", first)))
    task = call()["queue"]["ABC"]
    assert task["research"] == "DUE" and task["requiredSources"] == [customer["url"]]
    call("start", INPUT, error="Missing new event")
    (tmp_path / "customer.txt").write_text("Changed")
    call("event", customer, error="Changed event source")
    (tmp_path / "customer.txt").write_text("Customer corroboration")
    clock[0] += timedelta(seconds=1)
    second = freeze(call, dict(sources=[SOURCE, customer]))
    call("confirm", review(call("draft", second)))
    call("event", customer)
    assert call()["queue"]["ABC"]["research"] == "TRACK"


def test_reaffirmation_does_not_cancel_an_earlier_review(desk):
    call, clock, configs, feed, journal = desk
    entries = configs["ABC"]["decision_journal"]
    entries[0]["review_date"] = "2026-05-19"
    call("confirm", review(call("draft", freeze(call))))
    entries.append(dict(date="2026-05-13", action="CLOSE_LONG", review_date="2026-05-28"))
    clock[0] += timedelta(days=1)
    assert call()["queue"]["ABC"]["nextReview"] == "2026-05-19"
    del entries[0]["review_date"]
    clock[0] += timedelta(days=6)
    assert call()["queue"]["ABC"]["pendingSignals"] == ["review/2026-05-19"]
    call("confirm", review(call("draft", freeze(call))))
    assert call()["queue"]["ABC"]["nextReview"] == "2026-05-28"


def test_first_observed_outcome_survives_missing_history(desk):
    call, clock, configs, feed, journal = desk
    for name in ("ABC", "VT"):
        feed[f"analysis/{name}.history"]["daily"]["bars"][0]["d"] = "2026-04-10"
    configs["ABC"]["decision_journal"][1]["date"] = "2026-04-09"
    feed["analysis/snapshot/manifest"] = manifest(
        feed["analysis/ABC.history"], feed["analysis/VT.history"]
    )
    first = call()["queue"]["ABC"]["opportunity"]["2026-04-09"]
    assert first["horizons"]["30"] == {"status": "UNAVAILABLE"}
    for name in ("ABC", "VT"):
        feed[f"analysis/{name}.history"]["daily"]["bars"].insert(1, dict(d="2026-05-11", c=120))
    feed["analysis/snapshot/manifest"] = manifest(
        feed["analysis/ABC.history"], feed["analysis/VT.history"]
    )
    observed = call()["queue"]["ABC"]["opportunity"]["2026-04-09"]["firstObserved"]
    del feed["analysis/VT.history"]
    current = call()["queue"]["ABC"]["opportunity"]["2026-04-09"]
    assert current["status"] == "UNAVAILABLE" and current["firstObserved"] == observed
    assert observed["30"]["publication"] == "pub"


def test_missing_coverage_retains_claim_until_resolution(desk):
    call, clock, configs, _, _ = desk
    p = dict(id="orders", target_date="2026-05-17", resolved=False)
    configs["ABC"]["predictions"] = [p]
    call("confirm", review(call("draft", freeze(call))))
    company = configs.pop("ABC")
    assert call()["queue"]["ABC"]["nextPrediction"] == "2026-05-17"
    clock[0] += timedelta(days=5)
    task = call()["queue"]["ABC"]
    assert task["research"] == "DUE" and task["openPredictions"] == 1
    configs["ABC"] = company
    p.update(resolved=True, resolved_date="2026-05-17", outcome=True)
    assert call()["queue"]["ABC"]["openPredictions"] == 0


@pytest.mark.parametrize("ticker", ["ABC", "VT"])
def test_manifest_mismatch_never_becomes_performance(desk, ticker):
    call, clock, configs, feed, _ = desk
    feed[f"analysis/{ticker}.history"]["daily"]["bars"][0]["c"] = 200
    score = call()["queue"]["ABC"]["opportunity"]["2026-04-10"]
    assert score["status"] == "UNAVAILABLE" and not score["firstObserved"]
    assert "digest" in score["reason"]


def test_conflicting_registrations_never_strand_original_event(desk, tmp_path):
    call = desk[0]
    call("event", SOURCE)
    call("event", dict(SOURCE, eventId="orders"), error="Duplicate evidence")
    (tmp_path / "source.txt").write_text("Other evidence")
    call("event", dict(SOURCE, eventId="orders"), error="Reserved filename")
    (tmp_path / "source.txt").write_text("Issuer primary")
    assert call("start", INPUT)["alpha"]["sources"][0]["eventId"] == "launch"


def test_postponement_preserves_both_dates_until_resolution(desk):
    call, clock, configs, _, _ = desk
    claim = dict(id="sales", target_date="2026-05-17", resolved=False)
    configs["ABC"]["predictions"] = [claim]
    call("confirm", review(call("draft", freeze(call))))
    clock[0] += timedelta(days=1)
    claim["target_date"] = "2026-05-28"
    task = call()["queue"]["ABC"]
    assert task["openPredictions"] == 1 and task["nextReview"] == "2026-05-17"
    clock[0] += timedelta(days=4)
    assert call()["queue"]["ABC"]["pendingSignals"] == ["due/sales/2026-05-17"]
    call("confirm", review(call("draft", freeze(call))))
    assert call()["queue"]["ABC"]["nextReview"] == "2026-05-28"
    clock[0] += timedelta(days=11)
    assert call()["queue"]["ABC"]["pendingSignals"] == ["due/sales/2026-05-28"]
    claim["target_date"] = "2026-06-05"
    call()
    claim.update(resolved=True, resolved_date="2026-05-28", outcome=True)
    call("confirm", review(call("draft", freeze(call))))
    clock[0] += timedelta(days=8)
    task = call()["queue"]["ABC"]
    assert task["research"] == "TRACK" and task["openPredictions"] == 0


@pytest.mark.parametrize("early_event", [False, True])
def test_later_exit_and_early_event_have_independent_clocks(desk, tmp_path, early_event):
    call, clock, configs, _, journal = desk
    first = call("confirm", review(call("draft", freeze(call))))
    assert set(call()["queue"]) == {"ABC"}
    clock[0] += timedelta(days=1)
    configs["XYZ"]["decision_journal"] = [dict(date="2026-05-13", action="EXIT")]
    queue = call()["queue"]
    assert queue["XYZ"]["research"] == "DUE"
    assert queue["ABC"]["research"] == "TRACK"

    def second(action, payload=None):
        return call(action, payload, symbol="XYZ")

    other = second("confirm", review(second("draft", freeze(second))))
    assert other["version"] == first["version"] == 1
    assert other["reviewId"] != first["reviewId"]

    def rows():
        with closing(sqlite3.connect(journal)) as db:
            return db.execute("SELECT rowid,body,digest FROM followups ORDER BY rowid").fetchall()

    if early_event:
        (tmp_path / "later.txt").write_text("Later customer disclosure")
        source = dict(SOURCE, eventId="later", url="https://issuer.example/later", file="later.txt")
        event = second("event", source)
        changed = rows()
        assert second("event", source) == event
        queue = call()["queue"]
        assert queue["XYZ"]["research"] == "DUE"
        assert queue["XYZ"]["pendingSignals"] == [event["signal"]]
        assert queue["ABC"]["research"] == "TRACK"
        assert queue["ABC"]["nextReview"] == "2026-06-11"
        assert rows() == changed
        return

    confirmed = rows()
    for _ in range(29):
        queue = call()["queue"]
        assert queue["ABC"]["nextReview"] == "2026-06-11"
        assert queue["XYZ"]["nextReview"] == "2026-06-12"
        assert all(item["research"] == "TRACK" for item in queue.values())
        clock[0] += timedelta(days=1)
    assert rows() == confirmed
    queue = call()["queue"]
    assert queue["ABC"]["research"] == "DUE"
    assert queue["XYZ"]["research"] == "TRACK"
    assert call("history")["versions"] == [first]
    assert second("history")["versions"] == [other]
    assert rows() == confirmed
