"""End-to-end prospective review, frozen filing and private index tests."""

import json
from argparse import Namespace
from copy import deepcopy
from datetime import date, timedelta

import pytest

from scripts.analysis import parameter_history as history
from scripts.analysis import parameter_scores as scores
from scripts.analysis import valuation_anchors as anchors
from scripts.analysis import valuation_drivers
from scripts.analysis.valuation_scorecard import freeze
from tests.python.test_eps_shadow import DRIVER, PERSISTENCE, SOURCE, statements
from tests.python.test_eps_shadow import setup_case as quote
from tests.python.test_operating_parameters import DAY, setup_case
from tests.python.test_valuation_anchors import case_evidence, outlook
from tests.python.test_valuation_drivers import facts

FINAL = date(2030, 2, 10)
RULE = dict(metric="reportedEpsCagr", bearBelow=0, bullAbove=0.1)


def filings():
    rows = [dict(r, operatingMargin=0.26, margin=0.185) for r in statements()]
    for year in range(2027, 2030):
        rows.append(
            dict(
                rows[-1],
                start=f"{year}-01-01",
                end=f"{year}-12-31",
                filed=f"{year+1}-02-02",
                accession=f"first-{year}",
                eps=2.5,
                margin=0.25,
            )
        )
    rows.append(dict(rows[-1], filed="2030-02-08", accession="restatement", eps=99))
    return rows


def register(
    root,
    day=DAY,
    *,
    rule=RULE,
    consensus=True,
    incomplete=False,
    records=None,
    original_eps=2.3,
    revised_eps=2.3,
):
    ref, cfg, proposal = setup_case()
    proposal["underwriting"]["asOf"] = str(day)
    settings = ref["settings"]
    if rule:
        settings["baseRates"]["outcomeRule"] = rule
    if consensus:
        cfg["market"]["consensus"] = quote()[1]["market"]["consensus"]
        cfg["market"]["consensus"]["fy0"]["epsAvg"] = 1.8
        # Flat consensus at $1.80. The fixture earns $18 after tax on ten shares.
        for year, row in zip(
            proposal["underwriting"]["cases"]["base"]["years"][2:5],
            proposal["path"][2:],
            strict=True,
        ):
            year["cashOpex"] = 19
            row.update(operatingMargin=0.27, netMargin=0.18, ocf=10)
    ref = anchors.prepare(cfg, settings, records or filings(), day)
    archive = root / ".agents/state/valuation_anchors"
    run = archive / "ABC" / str(day)
    freeze(run / "reference.json", ref)
    ticker = root / "data/analysis/ABC.json"
    ticker.parent.mkdir(parents=True, exist_ok=True)
    initial = deepcopy(cfg)
    initial["scenarios"][1]["growth"]["firstYearEps"] = original_eps
    cfg["scenarios"][1]["growth"]["firstYearEps"] = revised_eps
    if incomplete:
        initial["scenarios"][0]["growth"] = dict(epsCagr=0.1, interimEps=[2] * 4)
    ticker.write_text(json.dumps(initial))
    args = Namespace(
        action="register",
        symbol="ABC",
        input=run / "input.json",
        archive=archive,
        evidence=run / "evidence.json",
    )
    freeze(args.input, proposal)
    anchors._run(args, root, day)
    cfg["scenarios"][1]["valuation"]["exitPe"] = 19
    ticker.write_text(json.dumps(cfg))
    current = anchors.audit(ref, cfg, proposal)
    plan = proposal["underwriting"]
    note = plan["evidence"]["rates"]
    evidence = dict.fromkeys(current["requiresEvidence"], note)
    evidence.update(case_evidence(current), revision=note, outlook=dict(outlook(), asOf=str(day)))
    for key in ("epsBenchmark.1", "epsBenchmark.2"):
        gap = current["requiresEvidence"][key]
        delta = current["epsPolicy"][int(key[-1]) - 1]["requiredOverride"]
        evidence[key] = dict(
            SOURCE,
            override=delta,
            drivers=[dict(DRIVER, change=delta / 0.1)],
            falsifier="Shipments below two million units",
        )
        if isinstance(gap, str):
            evidence[key]["unavailable"] = gap
        if key == "epsBenchmark.2":
            evidence[key]["persistence"] = PERSISTENCE
    for k, row in anchors.parameter_bridge(current).items():
        evidence[f"parameters.{k}"] = dict(plan["evidence"]["service"], residual=row["residual"])
    freeze(args.evidence, evidence)
    args.action = "review"
    result = anchors._run(args, root, day)
    assert result.get("reviewed") == "ABC", result
    return archive, run


def test_incomplete_blind_or_changed_calendar_held_before_freeze(tmp_path):
    with pytest.raises(ValueError, match="new blind registration"):
        register(tmp_path, incomplete=True)
    assert not list(tmp_path.rglob("review.json"))
    archive, _ = register(tmp_path / "valid")
    _, blind, receipt = next(scores.reviews(archive))
    revised = receipt["reviewed"]
    revised["scenarioResearch"]["cases"]["bull"]["checkpoints"].pop()
    with pytest.raises(ValueError, match="calendar"):
        scores.binding(blind, revised, receipt["evidence"])
    revised["epsBenchmarks"].reverse()
    with pytest.raises(ValueError, match="inputs"):
        scores.binding(blind, revised, receipt["evidence"])


def prices(root):
    path = root / "data/analysis/ABC.history.json"
    freeze(
        path,
        dict(
            symbol="ABC",
            priceBasis="rawClose",
            priceBasisVerified=True,
            asOf="2030-02-03T00:00:00Z",
            daily=dict(bars=[dict(d="2029-12-31", c=50)]),
        ),
    )
    return path


def test_first_filing_paired_controls_and_immutable_results(tmp_path):
    archive, run = register(tmp_path)
    prices(tmp_path)
    assert scores.outstanding(archive) == {"ABC"}
    issuers = dict(ABC=dict(statements=filings()))
    assert scores.advance(tmp_path, archive, issuers, DAY - timedelta(days=1))["scores"] == []
    assert not scores.advance(tmp_path, archive, issuers, date(2026, 1, 1))["paired"]
    assert not list(run.glob("parameters-*.json"))
    drivers = tmp_path / "drivers.json"
    freeze(drivers, dict(issuers=issuers))
    args = Namespace(action="score", archive=archive, drivers=drivers)
    result = anchors._run(args, tmp_path, FINAL)["parameterScores"]
    assert len(result["scores"]) == 5
    first, last = result["scores"][0], result["scores"][-1]
    assert last["accession"] == "first-2029"
    by_field = {r["field"]: r for r in first["rows"]}
    assert by_field["eps"]["estimates"] == pytest.approx(
        dict(blind=2, reviewed=2, mechanical=1.85, consensus=1.8)
    )
    assert by_field["liveEps"]["estimates"]["reviewed"] == pytest.approx(2.3)
    assert by_field["growth.firstYearEps"]["estimates"]["mechanical"] == pytest.approx(2)
    assert by_field["epsImpact.netMargin"]["errors"]["mechanical"] == pytest.approx(0)
    assert by_field["operatingMargin"]["errors"]["reviewed"] == pytest.approx(0.04)
    assert by_field["netMargin"]["unit"] == "fraction"
    end = {r["field"]: r for r in last["rows"]}
    assert "consensus" not in end["eps"]["estimates"]
    assert end["valuation.exitPe"]["actual"] == 20
    assert end["valuation.exitPe"]["estimates"]["reviewed"] == 19
    assert end["probability"]["actual"] == "base"
    assert end["probability"]["errors"] == pytest.approx(
        dict(reviewed=0.375, mechanical=0.26, blind=0.375)
    )
    pair = next(
        r
        for r in result["paired"]
        if r["field"] == "eps" and r["horizon"] == 1 and r["benchmark"] == "consensus"
    )
    assert pair["reviewedBias"] == pytest.approx(0.15)
    assert pair["improvement"] == pytest.approx(-0.1)
    assert not scores.outstanding(archive)
    assert not scores.advance(tmp_path, archive, issuers, DAY)["paired"]
    assert scores.advance(tmp_path, archive, {}, FINAL) == result
    saved = run / "parameters-2025-12-31.json"
    saved.write_text(saved.read_text().replace("2025-12-31", "2025-12-30"))
    with pytest.raises(ValueError, match="mismatched"):
        scores.advance(tmp_path, archive, {}, FINAL)


def test_missing_controls_are_gaps_and_basis_breaks_hold(tmp_path, monkeypatch):
    archive, run = register(tmp_path, rule=None, consensus=False)
    rows = filings()
    issuers = {"ABC": {"statements": rows}}
    with monkeypatch.context() as patch:
        patch.setattr(scores.eps_shadow.sec, "_split_events", lambda s: [(date(2025, 10, 1), 2)])
        assert all(
            "split" in r["status"]
            for r in scores.advance(tmp_path, archive, issuers, FINAL)["scores"]
        )
    altered = deepcopy(rows)
    next(r for r in altered if r["end"] == "2024-12-31")["accession"] = "different"
    assert not scores.advance(tmp_path, archive, dict(ABC=dict(statements=altered)), FINAL)[
        "paired"
    ]
    assert not list(run.glob("parameters-*.json"))
    for r in rows:
        r.pop("operatingMargin", None)
    result = scores.advance(tmp_path, archive, issuers, FINAL)
    assert len(result["scores"][-1]["gaps"]) == 2
    assert all(
        r["field"] not in ("valuation.exitPe", "probability", "operatingMargin")
        and r["benchmark"] != "consensus"
        for r in result["paired"]
    )
    path = run / "review.json"
    data = json.loads(path.read_text())
    data["evidence"]["revision"]["reason"] = "modified"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="changed parameter registration"):
        scores.outstanding(archive)


def test_numeric_rule_and_raw_fiscal_close_only(tmp_path):
    with pytest.raises(ValueError, match="outcome rule"):
        register(tmp_path, rule=dict(RULE, bullAbove=-0.1))
    archive, _ = register(tmp_path)
    _, blind, receipt = next(scores.reviews(archive))
    assert scores._probability(blind, -2, 5)["actual"] == "bear"
    assert scores._probability(blind, 8, 5)["actual"] == "bull"
    assert scores._probability(blind, 1.85, 5)["actual"] == "base"
    assert scores._probability(blind, 1.85, 4) is None
    blind["epsBenchmarks"].reverse()
    with pytest.raises(ValueError, match="unmatched"):
        scores._annual(blind, receipt["reviewed"], 1, {"end": "2025-12-31"})
    path = prices(tmp_path)
    assert scores._close(tmp_path, "ABC", "2029-12-31", date(2030, 2, 2)) is None
    assert scores._close(tmp_path, "ABC", "2029-12-30", FINAL) is None
    raw = json.loads(path.read_text())
    raw["priceBasisVerified"] = False
    path.write_text(json.dumps(raw))
    assert scores._close(tmp_path, "ABC", "2029-12-31", FINAL) is None


def test_operating_income_same_accession_only():
    raw = facts()
    gaap = raw["facts"]["us-gaap"]
    value = dict(gaap["EarningsPerShareDiluted"]["units"]["USD/shares"][0], val=25)
    gaap["OperatingIncomeLoss"] = dict(
        units={"USD": [value, dict(value, filed="2018-01-31", accn="another")]}
    )
    rows = valuation_drivers.statements(raw, DAY, [])
    assert rows[0]["operatingMargin"] == 0.25 and rows[1]["operatingMargin"] is None
    gaap["OperatingIncomeLoss"]["units"]["USD"].append(dict(value, val=22))
    assert valuation_drivers.statements(raw, DAY, [])[0]["operatingMargin"] is None


def test_known_result_survives_an_unavailable_comparator(tmp_path, monkeypatch):
    rows = filings()
    next(r for r in rows if r["end"] == "2024-12-31").pop("operatingMargin")
    archive, _ = register(tmp_path, records=rows)
    monkeypatch.setattr(
        history, "_git", lambda root, *args: "abc" if args[0] == "rev-parse" else ""
    )
    scores.advance(tmp_path, archive, dict(ABC=dict(statements=rows)), FINAL)
    history.rebuild(tmp_path)
    first = history.query(tmp_path, "ABC", "base", "operatingMargin", annual=True)[0]
    assert first["actual"] == 0.26 and first["filed"]
    assert first["mechanical"] is None and first["improvement_vs_mechanical"] is None


def test_index_separates_repeated_reviews_and_earlier_information(tmp_path, monkeypatch):
    archive, _ = register(tmp_path)
    register(tmp_path, DAY + timedelta(days=1))
    freeze(archive / "OLD" / str(DAY) / "review.json", dict(legacy=True))
    monkeypatch.setattr(
        history, "_git", lambda root, *args: "abc" if args[0] == "rev-parse" else ""
    )
    counts = history.rebuild(tmp_path)
    assert counts["decisions"] == 2 and counts["due"] == 10 and counts["checkpoints"] == 150
    assert counts["links"] > 0
    early = history.query(tmp_path, "abc", "base", "valuation.exitPe", through=DAY)
    assert len(early) == 1 and early[0]["previous"] == 20 and early[0]["value"] == 19
    assert (
        early[0]["evidence_ids"] and early[0]["method"] == "judgment" and early[0]["calculated"] > 0
    )
    margins = history.query(tmp_path, "ABC", "base", "netMargin", annual=True)
    assert margins[0]["reviewed"] == 0.2 and margins[0]["mechanical"] == 0.185
    assert history.query(tmp_path, "ABC", "base", "eps", annual=True)[0]["consensus"] == 1.8
    result = scores.advance(tmp_path, archive, dict(ABC=dict(statements=filings())), FINAL)
    assert len(result["scores"]) == 10 and not scores.outstanding(archive)
    assert all(item["pairs"] == 1 for item in result["paired"])
    assert history.rebuild(tmp_path)["due"] == 0
    settled = history.query(tmp_path, "ABC", "base", "netMargin", annual=True)
    assert settled[0]["growth_reason"] and settled[0]["accounting_reason"]
    assert settled[0]["actual"] == 0.185 and settled[0][
        "improvement_vs_mechanical"
    ] == pytest.approx(-0.015)
    assert not history.query(tmp_path, "ABC", "base", "netMargin", annual=True, through=DAY)[0][
        "actual"
    ]
    assert len(history.query(tmp_path, "ABC", due=True, through=DAY)) == 5
    assert not history.query(tmp_path, "ABC", scores=True, through=DAY)
    pairs = history.query(tmp_path, "ABC", field="eps", scores=True)
    assert len(pairs) == 24 and sum(p["first_review"] for p in pairs) == 12
    with pytest.raises(ValueError, match="base"):
        history.query(tmp_path, "ABC", "bear", scores=True)


def test_joint_scores_and_updates_use_one_frozen_observation(tmp_path, monkeypatch):
    archive, _ = register(tmp_path, original_eps=1.9)
    register(tmp_path, DAY + timedelta(days=1), original_eps=2.3, revised_eps=2.2)
    monkeypatch.setattr(
        history, "_git", lambda root, *args: "abc" if args[0] == "rev-parse" else ""
    )
    assert history.rebuild(tmp_path)["judgment"]["matchedEps"] == []
    scores.advance(tmp_path, archive, {"ABC": {"statements": filings()}}, FINAL)
    report = history.rebuild(tmp_path)["judgment"]
    (changed,) = [r for r in report["matchedEps"] if r["cohort"] == "changed" and r["horizon"] == 1]
    assert changed["pairs"] == changed["issuers"] == 1
    assert changed["field"] == "liveEps"
    assert changed["revision_gain"] == pytest.approx(-0.4)
    assert changed["over_consensus"] == pytest.approx(-0.4)
    assert changed["over_mechanical"] == pytest.approx(-0.45)
    assert changed["beat_both"] == 0
    assert not history.query(tmp_path, "ABC", field="eps", revisions=True, through=DAY)
    with pytest.raises(ValueError, match="base"):
        history.query(tmp_path, "ABC", "bull", revisions=True)
    rows = history.query(tmp_path, "ABC", field="valuation.exitPe", revisions=True)
    assert not rows  # No verified fiscal close was supplied.
    with history.sqlite3.connect(history.database(tmp_path)) as db:
        update = db.execute(
            "select update_gain from reforecasts where field='liveEps' and horizon=1"
        ).fetchone()
        assert update[0] == pytest.approx(0.1)
        db.execute(
            "UPDATE scores SET accession='different' WHERE decision=(SELECT id FROM decisions ORDER BY recorded DESC LIMIT 1)"
        )
        assert not db.execute("select * from reforecasts").fetchall()
        db.execute("DELETE FROM scores where method='consensus'")
        assert not db.execute("select * from matched_eps").fetchall()
        assert (
            db.execute(
                "select count(*) from revision_scores where over_consensus IS NULL"
            ).fetchone()[0]
            > 0
        )
