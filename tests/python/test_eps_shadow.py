"""Two-year private EPS registration, review and prospective settlement."""

import json
from argparse import Namespace
from datetime import date, datetime, timezone

import pytest

from scripts.analysis import eps_shadow as shadow
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis.valuation_consensus import BASIS
from scripts.analysis.valuation_scorecard import freeze
from tests.python.test_valuation_anchors import inputs, outlook, rows

DAY = date(2025, 3, 1)
SOURCE = dict(
    source="https://example.org/results",
    locator="page 2",
    date="2025-02-11",
    reason="New capacity adds volume at contracted prices",
)
DRIVER = dict(name="volume", unit="million shipments", change=2, epsPerUnit=0.1)


PERSISTENCE = dict(
    SOURCE,
    source="https://example.org/orders",
    end="2026-12-31",
    reason="The new contracts extend through the following fiscal year",
)


def setup_case():
    settings, config, proposal = inputs()
    y1, y2 = settings["ends"][:2]
    quote = dict(vendorMethodology="gaap", epsAvg=1.8, analysts=5)
    config["market"]["consensus"] = dict(
        asOf="2025-03-01T11:00:00Z",
        fy0=dict(quote, fiscalEnd=y2, epsAvg=2.1),
        fy1=dict(quote, fiscalEnd=y1),
    )
    return settings, config, proposal


def statements():
    return [dict(r, eps=1.85, accession=r["end"]) for r in rows()] + [
        dict(
            rows()[-1],
            start="2026-01-01",
            end="2026-12-31",
            filed="2027-02-01",
            eps=2.1,
            accession="Y2",
        )
    ]


def test_consensus_first_review_preserves_registration_and_settles_defaults(tmp_path):
    settings, cfg, proposal = setup_case()
    ticker = tmp_path / "data/analysis/ABC.json"
    ticker.parent.mkdir(parents=True)
    freeze(ticker, cfg)
    run = tmp_path / "ABC" / str(DAY)
    ref = anchors.prepare(cfg, settings, statements(), DAY)
    freeze(run / "reference.json", ref)
    args = Namespace(
        action="register",
        symbol="ABC",
        archive=tmp_path,
        input=run / "proposal.json",
        evidence=run / "evidence.json",
    )
    freeze(args.input, proposal)
    original = anchors._run(args, tmp_path, DAY)
    before = (run / "forecast.json").read_bytes()
    assert [r["eps"] for r in original["paths"]["agent"]] == [2] * 5
    plan = original["epsPolicy"]
    assert [p["source"] for p in plan] == ["consensus"] * 2 + ["reinvestment"] * 3
    assert [p["defaultEps"] for p in plan] == pytest.approx(
        [1.8, 2.1] + [2.1 * (2.1 / 1.8) ** (i / 2) for i in (1, 2, 3)]
    )
    assert plan[0]["defaultMinusMechanical"] == pytest.approx(-0.2)
    evidence = dict.fromkeys(original["requiresEvidence"], SOURCE)
    evidence.update(outlook=outlook(), revision=SOURCE)
    evidence["epsBenchmark.1"] = dict(
        SOURCE, drivers=[DRIVER], falsifier="Shipments below two million units"
    )
    freeze(args.evidence, evidence)
    args.action = "review"
    missing = anchors._run(args, tmp_path, DAY)["unresolved"]
    assert {"epsBenchmark.1", "epsBenchmark.2", "epsTarget.3", "epsTarget.4", "epsTarget.5"} <= set(
        missing
    )
    assert not (run / "review.json").exists()
    for row, target in zip(proposal["path"], plan, strict=True):
        row["netMargin"] = target["impliedNetMargin"]
    args.input.write_text(json.dumps(proposal))
    aligned = anchors.audit(ref, cfg, proposal)
    assert not any(k.startswith("epsBenchmark.") for k in aligned["requiresEvidence"])
    notes = dict.fromkeys(aligned["requiresEvidence"], SOURCE)
    args.evidence.write_text(json.dumps(dict(notes, outlook=outlook(), revision=SOURCE)))
    result = anchors._run(args, tmp_path, DAY)
    assert result.get("reviewed") == "ABC", result
    assert [p["requiredOverride"] for p in result["epsPolicy"]] == [0] * 5
    assert (run / "forecast.json").read_bytes() == before
    stats = shadow.advance(tmp_path, dict(ABC=dict(statements=statements())), date(2027, 2, 11))
    for group in ("Y1.gaap", "Y2.gaap"):
        assert stats["results"][group]["consensusFirst"]["ties"] == 1
        assert stats["results"][group]["overrides"]["pairs"] == 0
    ref["epsBenchmarks"][0]["benchmark"] = 9
    (run / "reference.json").write_text(json.dumps(ref))
    with pytest.raises(ValueError, match="changed EPS registration"):
        anchors._run(args, tmp_path, DAY)


def test_legacy_forecast_can_settle_but_cannot_create_mixed_review(tmp_path):
    settings, cfg, proposal = setup_case()
    ref = anchors.prepare(cfg, settings, statements(), DAY)
    legacy = anchors.audit(ref, cfg, proposal)
    del legacy["epsPolicy"]
    run = tmp_path / "ABC" / str(DAY)
    freeze(run / "forecast.json", legacy)
    ticker = tmp_path / "data/analysis/ABC.json"
    ticker.parent.mkdir(parents=True)
    freeze(ticker, cfg)
    for action in ("parameters", "review"):
        args = Namespace(action=action, symbol="ABC", archive=tmp_path)
        with pytest.raises(ValueError, match="new blind registration"):
            anchors._run(args, tmp_path, DAY)
    assert not (run / "review.json").exists()
    freeze(run / "review.json", dict(reviewed=legacy))
    report = shadow.advance(tmp_path, dict(ABC=dict(statements=statements())), date(2027, 2, 11))
    stats = report["results"]["Y1.gaap"]
    assert stats["blind"]["pairs"] == stats["reviewed"]["pairs"] == 1
    assert stats["consensusFirst"]["pairs"] == stats["overrides"]["pairs"] == 0


def test_mixed_mechanical_fallback_needs_both_gap_and_signed_override():
    settings, cfg, proposal = setup_case()
    cfg["market"]["consensus"]["fy0"]["analysts"] = 4
    cfg["market"]["consensus"]["fy1"]["epsAvg"] = -0.4
    ref = anchors.prepare(cfg, settings, statements(), DAY)
    proposal["path"][1].update(netMargin=0.22, epsBridge=-0.2)
    record = anchors.audit(ref, cfg, proposal)
    first, second = record["epsPolicy"][:2]
    assert first["source"] == "consensus" and first["defaultEps"] == -0.4
    assert second["source"] == "mechanical" and second["defaultEps"] == 2
    assert second["defaultModelEps"] == 1.8
    assert second["requiredOverride"] == pytest.approx(0.2)
    key = "epsBenchmark.2"
    gap = dict(SOURCE, unavailable="thin EPS coverage")
    assert key in anchors.review(record, {key: gap}, DAY)
    override = dict(
        SOURCE,
        override=0.2,
        drivers=[DRIVER],
        persistence=PERSISTENCE,
        falsifier="Shipments below two million units",
    )
    assert key in anchors.review(record, {key: override}, DAY)
    assert key not in anchors.review(record, {key: gap | override}, DAY)


def test_required_reconciliation_both_years_even_small_differences():
    settings, config, proposal = setup_case()
    ref = anchors.prepare(config, settings, statements(), DAY)
    config["market"]["consensus"]["fy1"]["epsAvg"] = 2
    proposal["path"][0]["epsBridge"] = -0.2
    record = anchors.audit(ref, config, proposal)
    first, second = record["epsComparison"]
    assert first["analyst"] == 2 and first["benchmark"] == 1.8
    assert second["deltaPct"] == pytest.approx(-0.1 / 2.1)
    k1, k2 = "epsBenchmark.1", "epsBenchmark.2"
    reason = dict(
        SOURCE, override=0.2, drivers=[DRIVER], falsifier="Shipments below two million units"
    )
    evidence = {k1: reason, k2: reason}
    assert set(anchors.review(record, evidence, DAY)) & {k1, k2} == {k2}
    evidence[k2] = dict(
        reason,
        override=-0.1,
        persistence=PERSISTENCE,
        drivers=[DRIVER, dict(DRIVER, change=-3, name="returns")],
    )
    assert not set(anchors.review(record, evidence, DAY)) & {k1, k2}
    for bad in (
        None,
        dict(PERSISTENCE, end="2025-12-31"),
        dict(PERSISTENCE, reason="still valid"),
        dict(PERSISTENCE, date="2025-03-02"),
        dict(PERSISTENCE, source=SOURCE["source"] + "/?ref=2#page4"),
    ):
        assert k2 in anchors.review(record, {k2: dict(evidence[k2], persistence=bad)}, DAY)
    for invalid in (
        dict(date="2025-03-02"),
        dict(override=True),
        dict(override=-0.2),
        dict(falsifier=""),
        dict(drivers=[]),
        dict(drivers=[None]),
        dict(drivers=[dict(DRIVER, name="")]),
        dict(drivers=[dict(DRIVER, change=True)]),
        dict(drivers=[dict(DRIVER, change=float("nan"))]),
    ):
        assert k1 in anchors.review(record, {k1: reason | invalid}, DAY)
    proposal["path"][0]["netMargin"] = 0.18
    assert k1 not in anchors.audit(ref, config, proposal)["requiresEvidence"]
    with pytest.raises(ValueError, match="horizon"):
        anchors.audit(dict(ref, epsBenchmarks=ref["epsBenchmarks"][::-1]), config, proposal)


@pytest.mark.parametrize(
    "patch,issue",
    [
        (dict(asOf="2025-02-21T12:00Z"), "stale"),
        (dict(asOf="2025-03-02T12:00Z"), "future"),
        (dict(asOf="2025-03-01"), "clock"),
        (dict(fiscalEnd="2025-12-30"), "missing"),
        (dict(epsHigh=1.7), "range"),
        (dict(analysts=4), "thin"),
        (dict(vendorMethodology="normalized"), "reconciliation"),
        (dict(vendorMethodology="unverified"), "reconciliation"),
    ],
)
def test_ineligible_consensus_requires_explicit_gap(patch, issue):
    settings, config, proposal = setup_case()
    feed = config["market"]["consensus"]
    (feed if "asOf" in patch else feed["fy1"]).update(patch)
    ref = anchors.prepare(config, settings, statements(), DAY)
    result = anchors.audit(ref, config, proposal)
    assert issue in result["requiresEvidence"]["epsBenchmark.1"]
    assert "delta" not in result["epsComparison"][0]
    assert "epsBenchmark.1" in anchors.review(result, {"epsBenchmark.1": SOURCE}, DAY)
    explanation = dict(SOURCE, unavailable=result["requiresEvidence"]["epsBenchmark.1"])
    assert "epsBenchmark.1" not in anchors.review(result, {"epsBenchmark.1": explanation}, DAY)


def test_export_precedence_and_sourced_basis_conversion():
    settings, config, proposal = setup_case()
    y1, y2 = settings["ends"][:2]
    market = config["market"]
    market["consensus"]["fy0"]["vendorMethodology"] = "normalized"
    export = dict(
        provider="Research",
        symbol="ABC",
        currency="USD",
        basis=BASIS,
        asOf=str(DAY),
        periods={y1: dict(eps=dict(mean=0, low=-1, high=1, analysts=8))},
    )
    settings["epsToGaap"] = {y2: dict(SOURCE, adjustment=-0.3, drivers=[dict(DRIVER, change=-3)])}
    ref = anchors.prepare(config, settings, statements(), DAY, export)
    first, second = anchors.audit(ref, config, proposal)["epsComparison"]
    assert [p["defaultEps"] for p in anchors.audit(ref, config, proposal)["epsPolicy"][:2]] == [
        0,
        1.8,
    ]
    assert first["provider"] == "Research" and first["delta"] == 2 and first["deltaPct"] is None
    assert second["benchmark"] == 1.8 and second["mean"] == 2.1
    settings["epsToGaap"][y2]["adjustment"] = True
    with pytest.raises(ValueError, match="reconciliation"):
        anchors.prepare(config, settings, statements(), DAY)


def register(root, day=DAY, reviewed=True):
    settings, config, proposal = setup_case()
    ref = anchors.prepare(config, settings, statements(), day)
    f = anchors.audit(ref, config, proposal)
    run = root / "ABC" / str(day)
    freeze(run / "forecast.json", f)
    if reviewed:
        proposal["path"][0]["netMargin"] = 0.185
        review = anchors.audit(ref, config, proposal)
        freeze(run / "review.json", dict(reviewed=review))
    return run


def test_first_comparable_immutable_paired_settlement(tmp_path):
    run = register(tmp_path)
    register(tmp_path, date(2025, 3, 2))
    panel = dict(ABC=dict(statements=statements()))
    assert shadow.outstanding(tmp_path) == {"ABC"}
    assert not shadow.advance(tmp_path, panel, date(2025, 2, 28))["rows"]
    assert [r["status"] for r in shadow.advance(tmp_path, panel, date(2025, 3, 2))["rows"]] == [
        "pending",
        "pending",
        "pending",
        "pending",
        "pending",
        *(["repeat"] * 5),
    ]
    result = shadow.advance(tmp_path, panel, date(2026, 2, 10))
    stats = result["results"]["Y1.gaap"]
    assert stats["blind"]["consensusWins"] == 1
    assert stats["blind"]["maeSavedByConsensus"] == pytest.approx(0.1)
    assert stats["reviewed"]["reviewed"]["mae"] == 0
    assert stats["overrides"] == stats["consensusFirst"] == stats["reviewed"]
    assert stats["blind"]["consensus"]["bias"] == pytest.approx(-0.05)
    assert result["results"]["Y2.gaap"]["blind"]["pairs"] == 0
    assert shadow.advance(tmp_path, panel, DAY)["rows"][0]["status"] == "pending"
    panel["ABC"]["statements"][-2]["eps"] = 5
    later = shadow.advance(tmp_path, panel, date(2027, 2, 10))
    assert later["results"]["Y1.gaap"] == stats
    assert later["results"]["Y2.gaap"]["blind"]["pairs"] == 1
    assert later["results"]["Y2.normalized"]["blind"]["pairs"] == 0
    assert len(list(run.glob("eps-*.json"))) == 2
    assert shadow.outstanding(tmp_path) == {"ABC"}


def test_only_valid_share_and_period_matches(tmp_path):
    run = register(tmp_path, reviewed=False)

    def settle(data):
        return shadow.advance(tmp_path, dict(ABC=dict(statements=data)), date(2027, 2, 10))["rows"][
            0
        ]

    assert "base" in settle([])["status"]
    assert settle(statements()[:-2])["status"] == "overdue"
    for patch in [
        dict(start="2025-01-02"),
        dict(comparativeMismatch=True),
        dict(shares=20),
        dict(filed="2025-12-31"),
    ]:
        panel = statements()
        panel[-2].update(patch)
        assert "mismatch" in settle(panel)["status"]
    forecast = json.loads((run / "forecast.json").read_text())
    freeze(run / "review.json", dict(reviewed=dict(forecast, observed="2026-02-10")))
    with pytest.raises(ValueError, match="unmatched"):
        settle(statements())


def test_split_between_quote_and_registration_holds_both_sources(monkeypatch):
    settings, config, proposal = setup_case()
    y1 = settings["ends"][0]
    export = dict(
        provider="Research",
        symbol="ABC",
        currency="USD",
        basis=BASIS,
        asOf="2025-02-20",
        periods={y1: dict(eps=dict(mean=4, low=3, high=5, analysts=8))},
    )
    config["market"]["consensus"]["asOf"] = "2025-02-25T12:00Z"
    monkeypatch.setattr(shadow.sec, "_split_events", lambda symbol: [(date(2025, 2, 26), 2)])
    ref = anchors.prepare(config, settings, statements(), DAY, export)
    assert all("split" in row["gap"] and "benchmark" not in row for row in ref["epsBenchmarks"])
    del ref["epsBenchmarks"]
    with pytest.raises(ValueError, match="legacy reference"):
        anchors.audit(ref, config, proposal)


def test_symmetric_misses_are_ties():
    result = shadow._summary(
        [
            dict(errors=dict(blind=pred - 1, consensus=street - 1))
            for pred, street in ((1.1, 0.9), (0.9, 1.1))
        ],
        "blind",
    )
    assert result["ties"] == 2 and result["consensusWins"] == 0


@pytest.mark.parametrize("bad_step", ["outstanding", "advance"])
def test_broken_archive_leaves_daily_driver_report(tmp_path, monkeypatch, bad_step):
    from scripts.analysis import valuation_drivers as vd

    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text('{"tickers":[]}')
    monkeypatch.setattr(vd, "ROOT", tmp_path)
    monkeypatch.setenv(vd.sec.SEC_USER_AGENT_ENV, "offline fixture")

    def broken(*args):
        raise ValueError("private details")

    monkeypatch.setattr(shadow, bad_step, broken)
    with pytest.raises(SystemExit) as stopped:
        vd.main()
    assert stopped.value.code == 1
    file = next((tmp_path / ".agents/state/valuation_drivers").glob("*.json"))
    record = json.loads(file.read_text())
    assert "EPS" in record["gap"] and "private details" not in record["gap"]
    assert "prospective" in record and "epsShadow" not in record


def test_daily_follows_out_of_screen_forecast_and_scores(tmp_path, monkeypatch):
    from scripts.analysis import valuation_drivers as vd

    register(tmp_path / ".agents/state/valuation_anchors")
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text('{"tickers":[]}')
    monkeypatch.setattr(vd, "ROOT", tmp_path)
    monkeypatch.setenv(vd.sec.SEC_USER_AGENT_ENV, "offline fixture")
    monkeypatch.setattr(vd.sec, "_resolve_workspace", lambda _: tmp_path)

    async def fetch(symbol, workspace):
        assert symbol == "ABC"
        return {}

    monkeypatch.setattr(vd.sec, "_fetch_companyfacts", fetch)
    monkeypatch.setattr(
        vd,
        "research",
        lambda symbol, facts, today: dict(
            symbol=symbol, status="available", statements=statements()
        ),
    )

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 3, 1, tzinfo=timezone.utc)

    monkeypatch.setattr(vd, "datetime", Clock)
    vd.main()
    file = next((tmp_path / ".agents/state/valuation_drivers").glob("*.json"))
    report = json.loads(file.read_text())
    assert report["followupOnly"] == ["ABC"]
    assert report["epsShadow"]["results"]["Y2.gaap"]["blind"]["pairs"] == 1
