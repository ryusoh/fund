"""Private research fixtures, isolated from real portfolio inputs and quote providers."""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from scripts.analysis import opportunity_discovery as discovery
from scripts.analysis import opportunity_economics as econ
from scripts.analysis import opportunity_ledger as ledger
from scripts.analysis import opportunity_paper as paper
from scripts.analysis import valuation_opportunities as app
from scripts.analysis import valuation_risk_forward as grid

NOW = datetime(2026, 1, 2, 15, tzinfo=timezone.utc)
TOMORROW = NOW + timedelta(days=1)
LATER = NOW + timedelta(days=400)
COMPANIES = ("AAA", "BBB", "CCC", "DDD")
URL = "https://example.org/report"
CASE = dict(id="idea:1", symbol="AAA", independenceGroup="customer")
DECISION = dict(action="BUY", reason="qualification before the ramp", roundTripBps=100)


def save(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(row))


def quote(s, n=1):
    return dict(
        fetched=NOW.isoformat(),
        info=dict(
            symbol=s,
            exchange="NYQ",
            quoteType="EQUITY",
            currency="USD",
            financialCurrency="USD",
            regularMarketPrice=20,
            regularMarketTime=NOW.timestamp(),
            marketCap=600_000_000,
            averageVolume=1_000_000,
            operatingCashflow=50,
            freeCashflow=20 + n,
            totalDebt=40,
            totalCash=100,
            forwardPE=20 - n,
            operatingMargins=0.05 * n,
            revenueGrowth=0.1,
            enterpriseValue=200,
            sector="Industrials",
        ),
    )


def event(**overrides):
    return {
        **dict(
            symbol="AAA",
            kind="spinOff",
            source=URL,
            published=NOW.isoformat(),
            expires=(NOW + timedelta(days=20)).isoformat(),
        ),
        **overrides,
    }


def config(s="AAA"):
    return dict(
        symbol=s,
        market=dict(
            price=20, eps=2, currency="USD", marketDataUpdatedAt=NOW.isoformat(), dividendYield=2
        ),
        model=dict(preferences=dict(horizon=5)),
        position=dict(constraints=dict(maxWeight=0.15)),
        scenarios=[
            dict(
                id="base",
                name="Base",
                prob=1,
                growth=dict(epsCagr=0.1),
                valuation=dict(exitPe=12, exitCashPerShare=1),
            )
        ],
    )


@pytest.fixture
def setup(tmp_path):
    data = tmp_path / "data/analysis"
    state = tmp_path / "private"
    save(data / "index.json", dict(tickers=[dict(symbol="AAA"), dict(symbol="STOP")]))
    save(data / "AAA.json", config())
    held = config("STOP")
    held["model"]["preferences"]["researchHold"] = "wait"
    save(data / "STOP.json", held)
    save(data / "risk_policy.json", {})
    save(
        data / "screener_public.json",
        dict(
            generatedAt=NOW.isoformat(),
            candidates=[dict(symbol=s, screenBucket="PASS") for s in COMPANIES[:3]],
        ),
    )
    (data.parent / "transactions.csv").write_text(
        "Trade Date,Order Type,Security,Quantity,Executed Price,Decision ID,Fee\n"
    )
    save(
        state / "feed.json",
        dict(events=[event()], quotes={s: quote(s, n) for n, s in enumerate(COMPANIES, 1)}),
    )
    return tmp_path, state


def run(setup, now=NOW, provider=app._offline):
    return app.run(*setup, lambda: now, False, provider)


def call(setup, action, body=None, role=None, case="idea:1", now=NOW):
    p = setup[1] / "in.json"
    if body is not None:
        save(p, body)
    return app.command(
        argparse.Namespace(
            action=action, case=case, role=role, input=p if body else None, discover=False
        ),
        *setup,
        lambda: now,
    )


def answer(origin, role, probability=0.8):
    extra = dict(
        discovery=dict(mechanism="loose capacity"),
        fundamental=dict(salesM=200, margin=0.2, sharesM=10, ownerCashPerShare=3),
        expectations=dict(exitPE=15, basis="GAAP"),
        adversarial=dict(falsifier="cancelled", loss=0.5),
        catalyst=dict(days=60, upside=0.25, milestone="qualification"),
        portfolio=dict(alternative="ALT", weight=0.04, alternativeReturn=0.07),
    )
    return dict(
        worker=role,
        version="v1",
        key=ledger.packet(origin, role)["key"],
        probability=probability,
        source=URL,
        published=NOW.isoformat(),
        locator="p3",
        rationale="unit checks",
        **extra[role],
    )


def complete(setup, case=CASE, p=0.8, action="BUY", now=NOW):
    task = call(setup, "open", case, now=now)
    for role in ledger.ROLES:
        call(setup, "submit", answer(task, role, p), role, case["id"], now)
    return call(setup, "decide", {**DECISION, "action": action}, case=case["id"], now=now)[
        "snapshot"
    ]


def levels(s, start, end):
    scale = {"VT": 0.1, "AAA": 0.5, "ALT": 0.2}.get(s, 0.03)
    return {
        day: 100 * (1 + scale * (day - start).days / (end - start).days)
        for day in grid._sessions(start, end)
    }


def test_discovery_excludes_incomplete_data_without_waiving_currency_and_risk():
    q = quote("AAA")
    q["info"].update(country="Japan", financialCurrency="JPY", fiftyTwoWeekHigh=40, freeCashflow=-1)
    r = discovery.candidate("AAA", q, [event()], NOW, False)
    assert set(r["lanes"]) == {"small", "international", "recovery", "checkCapexCycle", "spinOff"}
    assert r["screenBucket"] == "REJECT" and r["metrics"]["fcfYield"] is None
    assert r["stressedDays"] == 0.2 and r["daysAtFivePercent"]["20"] == 2
    q["info"].update(
        financialCurrency="USD",
        totalDebt=None,
        marketCap=8e9,
        country="United States",
        fiftyTwoWeekHigh=21,
        freeCashflow=30,
    )
    mid = discovery.candidate("AAA", q, [], NOW, False)
    assert mid["lanes"] == ["mid"] and mid["disqualifiers"] == ["VERIFY_FINANCING"]
    q["info"]["marketCap"] = 10_000_000_001
    assert discovery.candidate("AAA", q, [], NOW, False)["disqualifiers"] == [
        "VERIFY_FINANCING",
        "NO_TRIGGER",
    ]
    for patch in [
        dict(regularMarketTime=None),
        dict(regularMarketTime=TOMORROW.timestamp()),
        dict(regularMarketTime=(NOW - discovery.WEEK).timestamp() - 1),
        dict(averageVolume=None),
        dict(exchange="PNK"),
        dict(currency="CNY"),
        dict(symbol="BBB"),
    ]:
        bad = {**q, "info": {**q["info"], **patch}}
        assert "AAA" in discovery.screen({"AAA": bad}, [], NOW, set())["excluded"]
    assert not discovery.events(dict(events=[event()]), LATER)
    with pytest.raises(ValueError):
        discovery.events(dict(events=[event(kind="rumor")]), NOW)


def test_live_search_is_separate_and_errors_are_redacted(monkeypatch):
    queries = []

    def search(q, **kw):
        queries.append(str(q))
        return dict(quotes=[dict(symbol="AAA")])

    def info(s):
        if s == "FAIL":
            raise RuntimeError("secret")
        return SimpleNamespace(info=quote(s)["info"])

    monkeypatch.setattr(discovery.screener.yf, "screen", search)
    monkeypatch.setattr(discovery.screener.yf, "Ticker", info)
    quotes, errors = discovery.collect({"BBB", "VT"}, {"FAIL"}, lambda: NOW)
    assert set(quotes) == {"AAA", "BBB"} and errors == {"FAIL": "RuntimeError"}
    assert len(queries) == 2 and "250000000" in queries[0]
    monkeypatch.setattr(discovery.screener.yf, "screen", lambda *a, **kw: dict(quotes=[]))
    assert discovery.collect(set(), set(), lambda: NOW) == ({}, {"market": "ValueError"})


def test_causal_paths_dedup_evidence_and_unit_bridge(tmp_path):
    source = dict(date="2025-12-31", source_url=URL + "#table")
    (tmp_path / "AAA.jsonl").write_text(
        "\n".join(
            map(
                json.dumps,
                [
                    source,
                    source,
                    dict(source, date="2028-01-01", source_url="future"),
                    dict(source, valid_to="2026-01-01", source_url="expired"),
                ],
            )
        )
    )
    links = {"AAA": ["BBB", "CCC"], "BBB": ["DDD"], "CCC": ["DDD"], "DDD": ["AAA"]}
    impact = dict(
        unitsM=100,
        price=10,
        margin=0.5,
        tax=0.2,
        capexM=100,
        workingCapitalM=20,
        sharesM=10,
        **{"yield": 0.8},
    )
    e = event(effects={"DDD": impact})
    out = econ.network(tmp_path, [e], links, NOW.date())
    [r] = out["disclosures"].values()
    assert r["paths"]["DDD"] == ["AAA", "BBB", "DDD"]
    assert r["effects"]["DDD"]["perShare"] == 20
    assert out["opticalMigrationDelta"]["mrvlSalesB"] == pytest.approx(-3.6)
    assert "LITE" in econ.impacts("GOOG", econ.LINKS)
    with pytest.raises(ValueError, match="duplicate"):
        econ.network(tmp_path, [e, e], links, NOW.date())
    with pytest.raises(ValueError):
        econ.cash_effect(dict(impact, sharesM=0))


def test_queue_orders_by_materiality_without_stacking_events(setup):
    _, state = setup
    source = state / "feed.json"
    feed = json.loads(source.read_text())
    feed["quotes"]["EEE"] = quote("EEE", 5)
    feed["quotes"]["DDD"]["info"]["averageVolume"] = 250000
    effect = dict(unitsM=1, price=10, margin=0.4, tax=0, capexM=0, workingCapitalM=0, sharesM=1)
    effect["yield"] = 1
    feed["events"] = [
        event(symbol="DDD", effects={"DDD": effect}),
        event(symbol="DDD", effects={"DDD": dict(effect, margin=-0.5)}, source=URL + "/other"),
    ]
    save(source, feed)
    queue = run(setup)["researchQueue"]
    assert [row["symbol"] for row in queue] == ["DDD", "EEE"]
    assert queue[0]["cashChangeToPrice"] == pytest.approx(-0.25)
    assert queue[0]["oneDayStressedFraction"]["20"] == pytest.approx(0.0625)
    call(setup, "open", dict(CASE, symbol="DDD"))
    assert [row["symbol"] for row in run(setup)["researchQueue"]] == ["EEE"]


def test_fresh_valuation_cannot_revive_a_rejected_or_stale_screen():
    monday = NOW + timedelta(days=3)
    saturday = monday + timedelta(days=5)
    quotes = {s: quote(s) for s in COMPANIES}
    quotes["AAA"]["info"]["averageVolume"] = 250000
    quotes["DDD"]["info"]["averageVolume"] = 5000
    screen = discovery.screen(quotes, [], monday, set())
    tracked = {s: dict(price=20, blocked=False, marketTime=saturday.isoformat()) for s in quotes}
    effects = {"AAA": dict(perShare=3), "BBB": dict(perShare=2)}
    graph = dict(disclosures={"event": dict(effects=effects)})
    queue = discovery.priorities(screen, tracked, graph, set(), monday)
    assert [row["symbol"] for row in queue] == ["BBB", "AAA", "CCC"]
    assert not discovery.priorities(screen, tracked, graph, set(), saturday)


def test_reverse_uses_cash_dividend_and_position_constraints(setup):
    r = call(setup, "run")
    assert not r["livePromotion"] and r["researchOnly"]
    assert r["holds"] == {"STOP": "research hold"}
    row = r["coverage"]["AAA"]
    assert row["cap"] == 0.15
    base = row["hurdles"]["cases"]["base"]
    assert base["requiredEPS"]["0.4"] == pytest.approx((20 * (1.4 / 1.02) ** 5 - 1) / 12)
    assert base["lowerMultipleReturn"] == pytest.approx(
        ((2 * 1.1**5 * 12 * 0.8 + 1) / 20) ** 0.2 * 1.02 - 1
    )
    assert r["newDisclosures"] and not run(setup)["newDisclosures"]
    assert run(setup, LATER)["captureError"]


def test_multiple_compression_can_wipe_out_equity(setup):
    cfg = config()
    cfg["scenarios"][0]["valuation"]["exitCashPerShare"] = -35
    save(setup[0] / "data/analysis/AAA.json", cfg)
    report = json.loads(json.dumps(run(setup), allow_nan=False))
    case = report["coverage"]["AAA"]["hurdles"]["cases"]["base"]
    assert case["annualReturn"] > -1
    assert case["lowerMultipleWipeout"] and case["lowerMultipleReturn"] == -1


def test_blind_commitment_freeze_and_chronology(setup):
    run(setup)
    origin = call(setup, "open", CASE)
    with pytest.raises(ValueError, match="Immutable"):
        call(setup, "open", dict(CASE, symbol="BBB"))
    assert call(setup, "packet", role="expectations")["priceUSD"] == 20
    assert "priceUSD" not in call(setup, "packet", role="fundamental")
    with pytest.raises(FileNotFoundError):
        call(setup, "reveal")
    call(setup, "submit", answer(origin, "discovery"), "discovery")
    assert "discovery" not in run(setup)["pending"][CASE["id"]]["awaiting"]
    for bad in (
        dict(worker="Discovery "),
        dict(probability=True),
        dict(probability=1.2),
        dict(published=TOMORROW.isoformat()),
        dict(key="wrong"),
    ):
        with pytest.raises(ValueError):
            call(setup, "submit", dict(answer(origin, "fundamental"), **bad), "fundamental")
    with pytest.raises(ValueError, match="window"):
        call(setup, "submit", answer(origin, "fundamental"), "fundamental", now=LATER)
    with pytest.raises(ValueError, match="Invalid ticker"):
        call(setup, "open", dict(CASE, symbol="../../outside"))


def test_decisions_mature_once_and_update_only_later_forecasts(setup):
    run(setup)
    d = complete(setup)
    assert d["scores"]["learned"] == pytest.approx(0.8) and d["training"] == []
    assert d["implied"]["operatingEPS"] == 4
    assert call(setup, "reveal")["responses"] == d["responses"]
    with pytest.raises(ValueError, match="Immutable"):
        call(setup, "decide", dict(DECISION, action="PASS"))
    assert run(setup)["monitor"][CASE["id"]]["latestMeanWealthCagr"] > 0
    assert run(setup, TOMORROW)["cases"]["pending"] == 1
    missing = run(setup, LATER)
    assert missing["cases"]["fit"]["blocked"] and missing["gaps"]["expanded"]
    scored = run(setup, LATER, levels)
    result = scored["cases"]["scored"][CASE["id"]]
    assert result["beatVT"] and result["brier"]["fundamental"] == pytest.approx(0.04)
    assert result["base"]["books"]["discovery"]["net"] == pytest.approx(1.5 * 0.995 / 1.005 - 1)
    assert result["base"]["switch"] > result["base"]["firstHit"]
    assert result["base"]["books"]["catalyst"]["traded"] > 2
    assert (
        result["doubleCost"]["books"]["selection"]["net"]
        < result["base"]["books"]["selection"]["net"]
    )
    assert result["base"]["excessVsNoChange"] == pytest.approx(0.30 * 0.995 / 1.005)
    assert result["base"]["sizingIncrement"] < 0
    assert scored["cases"]["fit"]["weights"] == {}
    assert scored["discoverySpreads"][0]["equalNetSpread"] != 0
    assert scored["monitor"][CASE["id"]]["reviewDue"]
    again = run(setup, LATER + timedelta(days=1))
    assert again["cases"]["scored"] == scored["cases"]["scored"]
    fit = again["cases"]["fit"]
    assert len(fit["training"]) == 1 and min(fit["weights"].values()) > 1
    assert again["cohorts"]["expanded"]["assessment"]["nonOverlappingWindows"] == 1


def test_missing_interior_session_and_tamper_never_train(setup):
    run(setup)
    complete(setup)

    def gap(s, start, end):
        p = levels(s, start, end)
        if s == "AAA":
            del p[list(p)[1]]
        return p

    r = run(setup, LATER, gap)
    assert "Incomplete" in r["gaps"]["decisions"][CASE["id"]]
    assert not r["cases"]["fit"]["training"]
    p = ledger.case_path(setup[1], CASE["id"]) / "decision.json"
    saved = json.loads(p.read_text())
    saved["snapshot"]["action"] = "PASS"
    save(p, saved)
    with pytest.raises(ValueError, match="Digest"):
        run(setup, LATER, levels)


def test_controlled_peer_overlay_includes_passes_and_avoids_duplicate_groups(setup):
    run(setup)
    for s, p in zip(COMPANIES, [0.8, 0.2, 0.6, 0.4], strict=True):
        complete(
            setup,
            dict(CASE, id=s, symbol=s, independenceGroup="same" if s in ("CCC", "DDD") else s),
            p,
            "PASS" if s == "AAA" else "BUY",
        )
    r = run(setup, TOMORROW)
    assert r["cohorts"]["reviewed"]["status"] == "registered"
    assert len(r["cohorts"]["reviewed"]["ranked"]) == 4
    run(setup, LATER, levels)
    next_day = run(setup, LATER + timedelta(days=1))
    cases = next_day["cases"]
    assert cases["fit"]["independentCases"] == 3 and cases["fit"]["sharedErrors"]
    assert cases["scored"]["AAA"]["base"]["excessVsNoChange"] == 0
    assert (
        next_day["cohorts"]["reviewed"]["assessment"]["scenarioOverlay"]["nonOverlappingWindows"]
        == 1
    )


def test_share_classes_cannot_double_training_weight():
    rows = [
        dict(
            digest=s,
            decision=dict(task=dict(id=s, symbol=s, group=s, observation={}), responses={}),
            start="2024-01-02",
            end="2025-01-02",
            observed="2025-01-03",
            result=dict(doubleCost=dict(learningIncrement=0), brier=dict(equal=0.25)),
        )
        for s in ("GOOG", "GOOGL")
    ]
    fit = paper.fit(rows, NOW.date(), False)
    assert fit["training"] == ["GOOG"]


def test_idle_cash_pays_no_cost_and_switch_drag_is_explicit(setup):
    run(setup)
    task = call(setup, "open", CASE)
    for role in ledger.ROLES:
        response = answer(task, role)
        if role == "portfolio":
            response.update(alternative=ledger.CASH)
            with pytest.raises(ValueError, match="Idle cash"):
                call(setup, "submit", response, role)
            response.update(alternativeReturn=0)
        call(setup, "submit", response, role)
    d = call(setup, "decide", dict(DECISION, switchTaxBps=200))["snapshot"]
    spread = d["opportunityCost"]["spreadsByDay"]
    assert spread["60"] == spread["425"]
    assert spread["60"]["afterSwitchTaxSpread"] == pytest.approx(1.25 * 0.995 / 1.005 * 0.98 - 1)
    out = run(setup, LATER, levels)["cases"]["scored"][CASE["id"]]["base"]
    books = out["books"]
    assert books["funding"] == dict(traded=0, net=0, drawdown=0)
    assert books["sized"]["net"] == pytest.approx(0.04 * (1.5 * 0.995 / 1.005 - 1))
    assert books["catalyst"]["traded"] == pytest.approx(
        0.04 / 1.005 + (books["catalyst"]["net"] + 0.04) / 0.995
    )
    assert books["catalyst"]["net"] < books["sized"]["net"]


def test_weekly_changes_model_attribution_and_blind_competence(setup):
    root, _ = setup
    scores = root / "data/analysis/anki_competence.json"
    save(scores, dict(generatedAt=TOMORROW.isoformat(), scores={"AAA": dict(ddTier="PARTIAL")}))
    original = run(setup)
    assert "familiarity" not in original["coverage"]["AAA"]
    assert original["weeklyChanges"]
    save(scores, dict(generatedAt=NOW.isoformat(), scores={"AAA": dict(ddTier="PARTIAL")}))
    run(setup)
    d = complete(setup)
    assert d["task"]["observation"]["familiarity"]["tier"] == "PARTIAL"
    assert "PARTIAL" not in json.dumps(call(setup, "packet", role="fundamental"))
    costs = d["opportunityCost"]["spreadsByDay"]
    assert costs["425"]["upsideSpread"] < costs["60"]["upsideSpread"]
    assert costs["60"]["afterSwitchTaxSpread"] is None
    fresh = config()
    fresh["market"]["price"] = 25
    save(root / "data/analysis/AAA.json", fresh)
    latest = run(setup, TOMORROW)
    assert latest["weeklyChanges"] == original["weeklyChanges"] and not latest["newDisclosures"]
    row = latest["monitor"][CASE["id"]]
    assert row["priceEffect"] < 0 and row["modelEffect"] == pytest.approx(0)
    assert not run(setup, NOW + discovery.WEEK)["weeklyChanges"]
    save(scores, dict(generatedAt=NOW.isoformat(), scores={"AAA": dict(ddTier="FULL")}))
    run(setup, LATER, levels)
    fit = run(setup, LATER + timedelta(days=1))["cases"]["fit"]
    assert fit["byFamiliarity"] == {"PARTIAL": dict(n=1, equalVoteBrier=pytest.approx(0.04))}


def test_fills_require_prior_matching_id_and_preserve_unknown_costs(setup):
    run(setup)
    d = complete(setup)
    f = setup[0] / "data/transactions.csv"
    with f.open("a") as output:
        output.write(
            "01/02/2026,Buy,AAA,2,10,idea:1,0\n01/05/2026,Buy,BBB,2,10,idea:1,0\n"
            "01/05/2026,Sell,AAA,2,10,idea:1,0\n01/05/2026,Buy,AAA,2,10,,0\n"
            "01/05/2026,Buy,AAA,2,10,idea:1,0.10\n"
        )
    r = ledger.fills(f, [d], LATER)
    assert r["invalid"] == 3 and r["unlinked"] == 1 and r["parents"]["idea:1"]["feeBps"] == 50
    with f.open("a") as output:
        output.write("01/06/2026,Buy,AAA,5,20,idea:1,\n")
    assert ledger.fills(f, [d], LATER)["parents"]["idea:1"]["feeBps"] is None
    assert "notional" not in json.dumps(r)


@pytest.mark.parametrize("venue", ["PNK", "OQX"])
def test_verified_otc_is_outside_both_exchange_universes(setup, venue):
    root, state = setup
    public = root / "data/analysis/screener_public.json"
    payload = json.loads(public.read_text())
    payload["candidates"].append(dict(symbol="OTCX", screenBucket="PASS"))
    save(public, payload)
    feed = json.loads((state / "feed.json").read_text())
    q = quote("OTCX")
    q["info"]["exchange"] = venue
    feed["quotes"]["OTCX"] = q
    save(state / "feed.json", feed)
    result = run(setup)
    assert result["cohorts"]["original"]["status"] == "registered"
    assert result["screen"]["missingControls"] == []
    assert result["screen"]["venueExclusions"]["OTCX"] == dict(
        exchange=venue, marketTime=NOW.isoformat(), marketFetchedAt=NOW.isoformat(), price=20
    )
    assert "OTCX" in result["screen"]["excluded"]
    for arm in ("original", "expanded"):
        assert "OTCX" not in result["cohorts"][arm]["ranked"]
    assert "OTCX" not in result["coverage"]
    assert run(setup, TOMORROW)["screen"] == result["screen"]


@pytest.mark.parametrize(
    "change",
    [
        dict(symbol="OTHER"),
        dict(exchange="UNKNOWN"),
        dict(currency="EUR"),
        dict(quoteType="ETF"),
        dict(regularMarketTime=NOW.timestamp() - 8 * 86400),
        dict(regularMarketTime=TOMORROW.timestamp()),
        dict(regularMarketPrice=0),
        dict(regularMarketPrice=None),
    ],
)
def test_unverified_control_still_blocks_and_is_reported(setup, change):
    _, state = setup
    feed = json.loads((state / "feed.json").read_text())
    info = feed["quotes"]["CCC"]["info"]
    info["exchange"] = "PNK"
    info.update(change)
    save(state / "feed.json", feed)
    r = run(setup)
    assert r["cohorts"]["original"]["status"] == "incomplete original screen"
    assert r["screen"]["missingControls"] == ["CCC"]
    assert not r["screen"]["venueExclusions"]
    assert r["gaps"]["missingControls"] == ["CCC"]


def test_new_week_rechecks_controls_without_rewriting_prior_gap(setup):
    root, state = setup
    public = root / "data/analysis/screener_public.json"
    payload = json.loads(public.read_text())
    payload["candidates"].append(dict(symbol="DDD", screenBucket="PASS"))
    save(public, payload)
    feed = json.loads((state / "feed.json").read_text())
    feed["quotes"]["CCC"]["info"]["exchange"] = "UNKNOWN"
    save(state / "feed.json", feed)
    assert run(setup)["gaps"]["missingControls"] == ["CCC"]
    prior = next((state / "screens").glob("*.json"))
    original = prior.read_bytes()
    feed["quotes"]["CCC"]["info"]["exchange"] = "OQX"
    save(state / "feed.json", feed)
    assert run(setup, TOMORROW)["screen"]["missingControls"] == ["CCC"]
    monday = NOW + timedelta(days=3)
    current = run(setup, monday)
    assert current["screen"]["missingControls"] == []
    assert current["screen"]["venueExclusions"]["CCC"]["exchange"] == "OQX"
    assert current["cohorts"]["original"]["status"] == "registered"
    assert prior.read_bytes() == original


def test_online_rollover_failure_and_offline_cli(setup, monkeypatch, capsys):
    root, state = setup
    save(state / "feed.json", {})

    def collected(*args):
        return {"AAA": quote("AAA")}, {}, {}

    monkeypatch.setattr(app, "_live", collected)
    with pytest.raises(ValueError, match="UTC day"):
        app._scan(root / "data/analysis", state, {}, NOW, lambda: TOMORROW, True)
    result = app.run(root, state, lambda: NOW, True)
    assert result["cohorts"]["original"]["status"] == "incomplete original screen"
    assert result["cohorts"]["expanded"]["status"] == "insufficient peers"
    monkeypatch.setattr(app, "ROOT", root)
    monkeypatch.setattr(app, "STATE", state)
    monkeypatch.setattr(
        app, "datetime", type("Clock", (datetime,), {"now": staticmethod(lambda tz: NOW)})
    )
    monkeypatch.setattr(sys, "argv", ["loop", "run"])
    app.main()
    assert json.loads(capsys.readouterr().out)["researchOnly"]


def test_milestone_changes_only_next_session_and_protects_time(setup):
    run(setup)
    complete(setup)
    day = NOW + timedelta(days=7)
    spec = dict(
        published=day.isoformat(),
        confirmed=False,
        source=URL,
        locator="table 2",
        evidence="cancelled",
    )
    with pytest.raises(ValueError, match="window"):
        call(setup, "observe", spec)
    with pytest.raises(ValueError, match="binary"):
        call(setup, "observe", dict(spec, confirmed=0), now=day)
    call(setup, "observe", spec, now=day)
    with pytest.raises(ValueError, match="Immutable"):
        call(setup, "observe", dict(spec, confirmed=True), now=day)
    with pytest.raises(ValueError, match="window"):
        call(setup, "observe", spec, now=LATER)
    r = run(setup, LATER, levels)["cases"]
    assert r["observations"][CASE["id"]]["confirmed"] is False
    row = r["scored"][CASE["id"]]["base"]
    assert row["switch"] == "2026-01-12" and row["firstHit"] > row["switch"]


def test_stale_marks_and_review_holds_cannot_be_traded(setup):
    root, state = setup
    feed = json.loads((state / "feed.json").read_text())
    feed["quotes"]["STOP"] = quote("STOP")
    save(state / "feed.json", feed)
    r = run(setup)
    assert r["coverage"]["STOP"]["blocked"] is True
    with pytest.raises(ValueError, match="new hold"):
        complete(setup, dict(CASE, symbol="STOP"))
    call(setup, "decide", dict(DECISION, action="PASS"))
    with pytest.raises(ValueError, match="recent"):
        call(setup, "open", dict(CASE, id="late"), now=LATER)


def test_commit_rechecks_live_expiry_and_lowered_cap_even_without_new_report(setup):
    root, state = setup
    path = root / "data/analysis/AAA.json"
    cfg = config()
    cutoff = NOW + timedelta(hours=7)
    cfg["refresh"] = dict(
        observedAt=NOW.isoformat(),
        valuationUntil=TOMORROW.isoformat(),
        sizingUntil=cutoff.isoformat(),
    )
    save(path, cfg)
    run(setup)
    origin = call(setup, "open", CASE)
    for role in ledger.ROLES:
        call(setup, "submit", answer(origin, role), role)
    cfg["position"]["constraints"]["maxWeight"] = 0.01
    save(path, cfg)
    with pytest.raises(ValueError, match="paper cap"):
        call(setup, "decide", DECISION)
    cfg["position"]["constraints"]["maxWeight"] = 0.1
    save(path, cfg)
    with pytest.raises(ValueError, match="new hold"):
        call(setup, "decide", DECISION, now=cutoff)
    assert run(setup, cutoff)["coverage"]["AAA"]["blocked"]
    with pytest.raises(ValueError, match="new hold"):
        call(setup, "decide", DECISION, now=cutoff)


def test_illiquid_tracked_name_and_weekend_entry_clock(setup):
    root, state = setup
    feed = json.loads((state / "feed.json").read_text())
    feed["quotes"]["AAA"]["info"]["averageVolume"] = 1000
    save(state / "feed.json", feed)
    r = run(setup)
    assert "ILLIQUID" in r["coverage"]["AAA"]["disqualifiers"]
    with pytest.raises(ValueError, match="new hold"):
        complete(setup)
    d = call(setup, "decide", dict(DECISION, action="PASS"))["snapshot"]
    assert d["entry"] == "2026-01-05" and d["review"] == "2026-03-06"
    monitor = app._monitor([d], {"AAA": dict(price=20, blocked=False)}, NOW + timedelta(days=60))
    assert monitor[CASE["id"]]["daysRemaining"] == 3 and not monitor[CASE["id"]]["reviewDue"]


def test_reviewed_arm_waits_for_same_day_peers_before_freezing(setup):
    run(setup)
    complete(setup, dict(CASE, id="AAA"), 0.8)
    early = run(setup)["cohorts"]["reviewed"]
    assert early["status"] == "insufficient peers"
    for s, probability in (("BBB", 0.2), ("CCC", 0.6)):
        complete(setup, dict(CASE, id=s, symbol=s), probability)
    ready = run(setup)["cohorts"]["reviewed"]
    assert ready["status"] == "registered"
    assert set(ready["ranked"]) == {"AAA", "BBB", "CCC"}
    complete(setup, dict(CASE, id="DDD", symbol="DDD"), 0.9)
    assert run(setup)["cohorts"]["reviewed"]["digest"] == ready["digest"]


def test_persisted_votes_reproduce_reviewed_portfolio_and_cross_vintage_gap(setup):
    run(setup)
    for s, p in zip(COMPANIES, [0.2, 0.5, 0.4, 0.9], strict=True):
        complete(setup, dict(CASE, id=s, symbol=s), p)
    run(setup, TOMORROW)
    state = setup[1]
    daily = app.cycle._read(next((state / "reviewed/daily").glob("*.json")))
    plan = app.cycle._read(next((state / "reviewed/plans").glob("*.json")))["snapshot"]
    assert daily["digest"] == plan["dailyDigest"]
    assert daily["snapshot"]["signals"]["AAA"]["forecast"] == pytest.approx(0.2)
    assert (
        app.learning.plan(daily["snapshot"], [], 100)["scenarioOverlay"] == plan["scenarioOverlay"]
    )
    assert plan["scenarioOverlay"]["signals"]
    for name, change in [("original", 1.0), ("expanded", 1.2)]:
        app.cycle._save(
            state / name / "outcomes/m-12m.json",
            dict(start="start", end="end", levels={"AAA": [1, change], "VT": [2, 2]}),
        )
    gaps = {}
    assert not app._comparison(state, gaps)
    assert gaps["m-12m"]["inconsistentTotalReturns"] == ["AAA"]


def test_bulk_lead_reaches_blind_paper_review_and_later_learning(setup, monkeypatch):
    root, state = setup
    save(state / "feed.json", {})
    requests = []

    def page(*args, offset, size, **kwargs):
        requests.append(offset)
        rows = [
            dict(
                quote(f"X{i}")["info"],
                averageDailyVolume3Month=300_000 + i,
                marketCap=800_000_000 if i < 1500 else 4_000_000_000,
                epsTrailingTwelveMonths=i % 10 + 1,
                fiftyTwoWeekHigh=30,
            )
            for i in range(offset, offset + size)
        ]
        return dict(start=offset, count=size, quotes=rows, total=3000)

    def detail(symbol):
        return SimpleNamespace(info=quote(symbol)["info"])

    monkeypatch.setattr(discovery.screener.yf, "screen", page)
    monkeypatch.setattr(discovery.screener.yf, "Ticker", detail)
    monkeypatch.setattr(discovery, "search", set)
    first = app.run(root, state, lambda: NOW, True, levels)
    assert len(requests) == 12 and not first["fetchErrors"]
    assert first["screen"]["breadth"]["reported"] == 3000
    assert not first["livePromotion"]
    symbol = first["researchQueue"][0]["symbol"]
    assert symbol in first["screen"]["breadth"]["selected"]
    decision = complete(setup, dict(CASE, symbol=symbol), action="PASS")
    assert decision["implied"]["requiredEPS"]["0.4"] == pytest.approx(20 * 1.4**5 / 15)
    assert len(decision["responses"]) == 6
    replay = app.run(root, state, lambda: TOMORROW, True, levels)
    assert len(requests) == 12 and symbol not in {r["symbol"] for r in replay["researchQueue"]}
    assert replay["cases"]["pending"] == 1
    assert run(setup, LATER)["cases"]["fit"]["blocked"]
    settled = run(setup, LATER, levels)["cases"]
    assert CASE["id"] in settled["scored"] and settled["fit"]["weights"] == {}
    fit = run(setup, LATER + timedelta(days=1), levels)["cases"]["fit"]
    assert fit["independentCases"] == 1 and len(fit["weights"]) == 6
