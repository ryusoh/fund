"""Two-year private EPS registration, review and prospective settlement."""

import json
from datetime import date, datetime, timezone

import pytest

from scripts.analysis import eps_shadow as shadow
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis.valuation_consensus import BASIS
from scripts.analysis.valuation_scorecard import freeze
from tests.python.test_valuation_anchors import inputs, rows

DAY = date(2025, 3, 1)
SOURCE = dict(
    source="https://example.org/results",
    locator="page 2",
    date="2025-02-11",
    reason="New capacity adds volume at contracted prices",
)
DRIVER = dict(name="volume", unit="million shipments", change=2, epsPerUnit=0.1)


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
    reason = dict(SOURCE, drivers=[DRIVER], falsifier="Shipments below two million units")
    evidence = {k1: reason, k2: reason}
    assert set(anchors.review(record, evidence, DAY)) & {k1, k2} == {k2}
    evidence[k2] = dict(reason, drivers=[DRIVER, dict(DRIVER, change=-3, name="returns")])
    assert not set(anchors.review(record, evidence, DAY)) & {k1, k2}
    for invalid in (
        dict(date="2025-03-02"),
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
        "repeat",
        "repeat",
    ]
    result = shadow.advance(tmp_path, panel, date(2026, 2, 10))
    stats = result["results"]["Y1.gaap"]
    assert stats["blind"]["consensusWins"] == 1
    assert stats["blind"]["maeSavedByConsensus"] == pytest.approx(0.1)
    assert stats["reviewed"]["reviewed"]["mae"] == 0
    assert stats["blind"]["consensus"]["bias"] == pytest.approx(-0.05)
    assert result["results"]["Y2.gaap"]["blind"]["pairs"] == 0
    assert shadow.advance(tmp_path, panel, DAY)["rows"][0]["status"] == "pending"
    panel["ABC"]["statements"][-2]["eps"] = 5
    later = shadow.advance(tmp_path, panel, date(2027, 2, 10))
    assert later["results"]["Y1.gaap"] == stats
    assert later["results"]["Y2.gaap"]["blind"]["pairs"] == 1
    assert later["results"]["Y2.normalized"]["blind"]["pairs"] == 0
    assert len(list(run.glob("eps-*.json"))) == 2
    assert not shadow.outstanding(tmp_path)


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
