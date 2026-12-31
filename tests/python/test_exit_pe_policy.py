"""Regression coverage for the dated base-case exit decision and independent evidence."""

import json
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone

import pytest

from scripts.analysis import exit_pe_policy as policy
from scripts.analysis import parameter_scores, valuation_anchors, valuation_inputs
from tests.python.test_operating_parameters import DAY, setup_case

NOW = date(2026, 12, 31)


def fixture():
    config = dict(
        symbol="ABC",
        name="Example",
        position={},
        model=dict(preferences=dict(horizon=5)),
        market=dict(price=30.0, marketDataUpdatedAt=str(NOW), currency="USD"),
        scenarios=[
            dict(id="bear", prob=0.25, valuation=dict(exitPe=8)),
            dict(id="base", prob=0.5, valuation={}),
            dict(id="bull", prob=0.25, valuation=dict(exitPe=35)),
        ],
    )
    history = dict(
        symbol="ABC",
        asOf=str(NOW),
        priceBasisVerified=True,
        priceBasis="rawClose",
        epsPointInTimeCertified=True,
        eps=[dict(d="2026-11-09", v=2)],
        prices=[dict(d="2026-12-28", c=31)],
        peReferenceHistory=[dict(d="2026-12-28", median=40)],
    )
    return config, history


def note(default, selected, day=NOW):
    return dict(
        defaultPe=default,
        selectedPe=selected,
        date=str(day),
        source="https://issuer.example/release",
        locator="p 12",
        reason="The contract backlog limits further growth next year",
        falsifier="Recheck if organic revenue beats the stated guidance",
        effects=[
            dict(driver="Lower renewal rates", turns=selected - default - 1),
            dict(driver="Gross margin expansion", turns=1),
        ],
    )


def test_asymmetric_log_closure_and_weekly_fallback():
    a = policy.estimate(15, 20, 5, NOW)
    assert a["defaultPe"] == round(15 * (20 / 15) ** (84 / 94), 6)
    assert a["issuers"] == 74 and a["method"] == "partial"
    b = policy.estimate(40, 20, 5, NOW)
    assert b["closure"] == pytest.approx((76 * 0.2846446096323033 + 10) / 96)
    assert 20 < b["defaultPe"] < 40
    assert policy.estimate(20, 20, 7, NOW)["defaultPe"] == 20
    for years, day in ((3, NOW), (5, policy.THROUGH)):
        fallback = policy.estimate(10, 22, years, day)
        assert fallback["defaultPe"] == 22 and fallback["method"] == "weekly"
    for value in (False, float("nan"), float("inf"), -3, 201):
        with pytest.raises(ValueError, match="equity"):
            policy.estimate(value, 5, 5, NOW)
    with pytest.raises(ValueError, match="horizon"):
        policy.estimate(10, 10, 0, NOW)


def test_uses_point_in_time_share_units_and_preserves_tails():
    cfg, hist = fixture()
    cfg["market"].update(pe=900, eps=200, historicalMultiples={"peMedian": 42})
    cfg["model"]["preferences"]["overrides"] = {"eps": 20}
    ref = policy.reference(cfg, hist, NOW)
    assert (ref["spot"], ref["weekly"]) == (15, 20)
    old = deepcopy(cfg)
    policy.apply(cfg, dict(reference=ref), NOW)
    old["scenarios"][1]["valuation"]["exitPe"] = ref["defaultPe"]
    assert cfg == old
    for edit in (
        dict(symbol="R"),
        dict(years=7),
        dict(observed="2027-01-01"),
        dict(reportedEps=0),
        dict(bandDate="2026-11-30"),
        dict(epsDate="2027-01-01"),
        dict(unit="CNY"),
        dict(closure=0.7),
        dict(price=34),
        dict(defaultPe=3),
    ):
        with pytest.raises(ValueError, match="base exit"):
            policy.apply(cfg, dict(reference=ref | edit), NOW)
    with pytest.raises(ValueError, match="outside"):
        policy.apply(cfg, dict(reference=ref, override=note(ref["defaultPe"], 40)), NOW)
    with pytest.raises(ValueError, match="differs"):
        policy.apply(cfg, dict(reference=ref, override=note(ref["defaultPe"], 18)), NOW)


def test_clock_basis_and_missing_data():
    cfg, h = fixture()
    for change in (
        dict(eps=[]),
        dict(prices=[]),
        dict(peReferenceHistory=[]),
        dict(symbol="ABC.B"),
        dict(epsPointInTimeCertified=False),
        dict(priceBasisVerified=False),
        dict(asOf="2027-01-01"),
        dict(eps=[dict(v=-2, d="2026-11-09")]),
        dict(eps=[dict(v=0.01, d="2026-12-15")]),
        dict(eps=[dict(v=3, d="2026-12-31")]),
        dict(xbrlShareBasis="CNY"),
        dict(prices=[dict(d="2026-12-21", c=30)]),
    ):
        assert "gap" in policy.reference(cfg, h | change, NOW)
    assert "gap" in policy.reference(cfg, h, NOW + timedelta(days=8))
    assert "gap" in policy.reference(cfg | dict(refresh={}), h, NOW)
    h["eps"][0]["d"] = "2026-04-01"
    assert "gap" in policy.reference(cfg, h, NOW)
    ads = cfg | dict(symbol="PDD")
    assert "gap" in policy.reference(ads, h | dict(symbol="PDD"), NOW)
    assert (
        policy.reference(ads, h | dict(symbol="PDD", xbrlShareBasis="USD/ADS"), NOW)["spot"] == 15
    )
    for change in (
        dict(fundSnapshot={}),
        dict(researchHold=True),
        dict(cashHaircut=0.5),
        dict(overrides=dict(epsBasis="taxedOperating")),
        dict(annualPlan=dict(paths=dict(base=dict(exitEquityPerShare=14)))),
    ):
        cfg["model"]["preferences"] = change
        assert policy.exclusion(cfg)
    cfg, h = fixture()
    cfg["scenarios"][1]["valuation"]["exitCashPerShare"] = 3
    assert policy.exclusion(cfg)
    assert policy.exclusion(cfg | dict(refresh=dict(eventHold=True)))


def test_quantified_override_and_tamper_resistance():
    cfg, h = fixture()
    ref = policy.reference(cfg, h, NOW)
    default = ref["defaultPe"]
    valid = note(default, 16)
    for change in (
        dict(effects=[]),
        dict(date="2027-01-01"),
        dict(source="local"),
        dict(reason="lower"),
        dict(locator=""),
        dict(falsifier=""),
        dict(defaultPe=3),
        dict(selectedPe=True),
        dict(selectedPe=default),
        dict(effects=[dict(driver="earnings quality", turns=16 - default + 0.1)]),
        dict(effects=[dict(driver="earnings quality", turns=float("nan"))]),
    ):
        with pytest.raises(ValueError, match="signed"):
            policy.apply(cfg, dict(reference=ref, override=valid | change), NOW)
    policy.apply(cfg, dict(reference=ref, override=valid), NOW)
    assert cfg["scenarios"][1]["valuation"]["exitPe"] == 16


def test_live_projection_freezes_the_decision(tmp_path):
    cfg, h = fixture()
    out = tmp_path / "data/analysis/ABC.json"
    src = tmp_path / "valuation/assumptions/ABC.json"
    path = tmp_path / "valuation/exit-pe/ABC.json"
    for f in (out, src, path):
        f.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cfg))
    out.with_suffix(".history.json").write_text(json.dumps(h))
    (out.parent / "index.json").write_text(json.dumps(dict(tickers=[dict(symbol="ABC")])))
    src.write_text(json.dumps({k: v for k, v in cfg.items() if k != "market"}))
    ref = policy.reference(cfg, h, NOW)
    with pytest.raises(ValueError, match="freeze"):
        policy.project(cfg, out, NOW, {})
    path.write_text(json.dumps(dict(reference=ref)))
    policy.project(cfg, out, NOW, {})
    assert cfg["scenarios"][1]["valuation"]["exitPe"] == ref["defaultPe"]
    out.write_text(json.dumps(cfg))
    report = policy.universe(out.parent, NOW)[0]
    assert report["reference"] == report["reviewed"]["reference"]
    cfg["market"]["price"] = 50
    policy.project(cfg, out, NOW + timedelta(days=10), cfg)
    assert cfg["scenarios"][1]["valuation"]["exitPe"] == ref["defaultPe"]
    cfg["model"]["preferences"]["researchHold"] = True
    policy.project(cfg, out, NOW, {})
    assert policy.reference(cfg, h, NOW).get("gap")


def test_review_requires_exact_reported_equity_bridge_and_preserves_other_cases():
    ref, cfg, proposal = setup_case()
    ref["baseExit"] = dict(years=5, defaultPe=17)
    result = valuation_anchors.audit(ref, cfg, proposal)
    selected = result["requiresEvidence"]["case.base.exit"]["reportedEquityPe"]
    assert result["requiresEvidence"]["baseExit"] == dict(
        defaultPe=17, selectedPe=selected, turns=selected - 17
    )
    assert "baseExit" in valuation_anchors.review(result, {}, DAY)
    assert "baseExit" not in valuation_anchors.review(
        result, {"baseExit": note(17, selected, DAY)}, DAY
    )
    accepted = valuation_anchors.audit(
        ref | dict(baseExit=dict(defaultPe=round(selected, 6), years=5)), cfg, proposal
    )
    assert "baseExit" not in accepted["requiresEvidence"]
    with pytest.raises(ValueError, match="changed parameter"):
        parameter_scores.binding(result, accepted, {})
    with pytest.raises(ValueError, match="horizon"):
        valuation_anchors.audit(ref | dict(baseExit=dict(defaultPe=17, years=7)), cfg, proposal)


def test_compose_does_not_accept_an_unexplained_override(tmp_path):
    cfg, h = fixture()
    day = date(2025, 1, 1)
    h["asOf"] = cfg["market"]["marketDataUpdatedAt"] = str(day)
    h["peReferenceHistory"][-1]["d"] = h["prices"][-1]["d"] = "2024-12-30"
    h["eps"][-1]["d"] = "2024-11-20"
    ref = policy.reference(cfg, h, day)
    out = tmp_path / "data/analysis/ABC.json"
    src = tmp_path / "valuation/assumptions/ABC.json"
    path = tmp_path / "valuation/exit-pe/ABC.json"
    for f in (src, path):
        f.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(reference=ref)))
    src.write_text(json.dumps({k: v for k, v in cfg.items() if k != "market"}))
    result = valuation_inputs.compose(out, cfg)
    assert result["scenarios"][1]["valuation"]["exitPe"] == 20
    cfg["scenarios"][1]["valuation"]["exitPe"] = 16
    src.write_text(json.dumps({k: v for k, v in cfg.items() if k != "market"}))
    with pytest.raises(ValueError, match="differs"):
        valuation_inputs.compose(out, cfg)


def test_posterior_and_automated_writers_respect_frozen_base(tmp_path, monkeypatch):
    from scripts.analysis import auto_references, parameter_store

    cfg, h = fixture()
    cfg["scenarios"][1]["valuation"]["exitPe"] = 18
    cfg["scenarios"][1]["growth"] = {}
    directory = tmp_path / "valuation"
    path = directory / "exit-pe/ABC.json"
    path.parent.mkdir(parents=True)
    evidence = directory / "evidence/ABC.jsonl"
    src = directory / "assumptions/ABC.json"
    src.parent.mkdir()
    src.write_text(json.dumps(cfg))
    day = date(2025, 1, 1)
    h["asOf"] = cfg["market"]["marketDataUpdatedAt"] = str(day)
    h["peReferenceHistory"][-1]["d"] = h["prices"][-1]["d"] = "2024-12-30"
    h["eps"][-1]["d"] = "2024-11-20"
    ref = policy.reference(cfg, h, day)
    path.write_text(json.dumps(dict(reference=ref, override=note(20, 18, day))))
    monkeypatch.setattr(
        auto_references.proposals,
        "_collect_posterior_map",
        lambda *args: (
            {("base", "exitPe"): dict(acceptedGroupCount=2, posterior=dict(mean=22))},
            [],
        ),
    )
    auto = {"alerts": {}}
    auto_references.update_growth(cfg, {"base": cfg["scenarios"][1]}, evidence, day, auto)
    assert "base.exitPe" in auto["alerts"] and cfg["scenarios"][1]["valuation"]["exitPe"] == 18
    proposed = deepcopy(cfg)
    proposed["scenarios"][1]["valuation"]["exitPe"] = 19
    with pytest.raises(ValueError, match="differs"):
        parameter_store.commit(
            src,
            evidence,
            parameter_store.pins(src, evidence),
            proposed,
            method="automatic",
            reasons={},
            notes=[],
        )
    assert json.loads(src.read_text())["scenarios"][1]["valuation"]["exitPe"] == 18
    assert not evidence.exists()


def test_coverage_transition_and_frozen_clocks(tmp_path):
    cfg, h = fixture()
    state = cfg["refresh"] = dict(
        issues=[],
        observedAt="2026-12-31T06:00:00+00:00",
        valuationUntil="2026-12-31T22:00:00+00:00",
    )
    folder = tmp_path / "valuation"
    before = datetime.fromisoformat("2026-12-31T21:59:59+00:00")
    assert policy.reference(cfg, h, NOW, instant=before)["defaultPe"]
    expired = datetime.fromisoformat(state["valuationUntil"])
    assert "gap" in policy.reference(cfg, h, NOW, instant=expired)
    state.update(observedAt="2026-12-31T00:00:00+00:00", valuationUntil="2027-01-01T00:00:00+00:00")
    report = policy.monitor(cfg, h, NOW, folder)
    assert report["defaultPe"] and state["issues"]
    assert "gap" in policy.reference(cfg, h, NOW - timedelta(days=1))
    assert "gap" in policy.reference(cfg, h, NOW + timedelta(days=1))
    out = tmp_path / "data/analysis/ABC.json"
    policy.project(cfg, out, NOW, cfg)
    path = folder / "exit-pe/ABC.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(reference=report)))
    monitored = policy.monitor(cfg, h, NOW, folder)
    assert not monitored["overridden"] and monitored["reviewedDefault"] == report["defaultPe"]
    prior = deepcopy(cfg)
    prior["refresh"]["estimates"] = {"baseExit": monitored}
    with pytest.raises(ValueError, match="missing reviewed"):
        policy.project(cfg, out.with_name("XYZ.json"), NOW, prior)


def test_writer_requires_first_anchor_before_changing_a_newly_eligible_exit(tmp_path):
    from scripts.analysis import parameter_store

    cfg, h = fixture()
    cfg["scenarios"][1]["valuation"]["exitPe"] = 18
    today = datetime.now(timezone.utc).date()
    out = tmp_path / "data/analysis/ABC.json"
    out.parent.mkdir(parents=True)
    h["asOf"] = cfg["market"]["marketDataUpdatedAt"] = str(today)
    for k in ("prices", "eps", "peReferenceHistory"):
        h[k][-1]["d"] = str(today)
    out.write_text(json.dumps(cfg))
    out.with_suffix(".history.json").write_text(json.dumps(h))
    cfg.pop("market")
    src = tmp_path / "valuation/assumptions/ABC.json"
    src.parent.mkdir(parents=True)
    evidence = tmp_path / "valuation/evidence/ABC.jsonl"
    src.write_text(json.dumps(cfg))
    proposed = deepcopy(cfg)
    proposed["scenarios"][1]["valuation"]["exitPe"] = 19
    with pytest.raises(ValueError, match="freeze an eligible"):
        parameter_store.commit(
            src,
            evidence,
            parameter_store.pins(src, evidence),
            proposed,
            method="automatic",
            reasons={},
            notes=[],
        )
    assert json.loads(src.read_text()) == cfg


def test_partial_underwriting_bridge_uses_the_base_assumption():
    ref, cfg, proposal = setup_case()
    cfg["scenarios"] = cfg["scenarios"][:2]
    ref["scenarioControls"] = {}
    ref["baseExit"] = dict(years=5, defaultPe=17)
    result = valuation_anchors.audit(ref, cfg, proposal)
    assert result["requiresEvidence"]["baseExit"]["selectedPe"] == 20


def test_review_recenters_without_clipping_or_changing_live_scenarios():
    cfg, h = fixture()
    cfg["scenarios"][1]["valuation"]["exitPe"] = 15
    cfg["scenarios"][2]["valuation"]["exitPe"] = 18
    prior = deepcopy(cfg)
    ref = policy.reference(cfg, h, NOW)
    review = policy.range_review(cfg, ref)
    assert review["prior"] == dict(bear=8, base=15, bull=18)
    p = ref["defaultPe"]
    assert review["recentered"] == dict(
        bear=round(p * 8 / 15, 6), base=p, bull=round(p * 18 / 15, 6)
    )
    assert review["crossing"] == dict(
        boundary="bull", priorPe=18, defaultPe=p, turns=round(p - 18, 6)
    )
    assert review["shadow"]["bull"] == round(p * 2.250863187312516, 6)
    assert review["shadow"]["bear"] == round(p * 0.4592584342095645, 6)
    assert cfg == prior
    for case in cfg["scenarios"]:
        case["valuation"]["exitPe"] = review["recentered"][case["id"]]
    policy.apply(cfg, dict(reference=ref), NOW)
    assert cfg["scenarios"][1]["valuation"]["exitPe"] == p
    assert cfg["scenarios"][2]["valuation"]["exitPe"] != review["shadow"]["bull"]
    assert [s["prob"] for s in cfg["scenarios"]] == [0.25, 0.5, 0.25]


def test_review_requires_comparable_active_range_and_partial_fit():
    cfg, h = fixture()
    ref = policy.reference(cfg, h, NOW)
    assert "gap" in policy.range_review(cfg, ref)
    cfg["scenarios"][1]["valuation"]["exitPe"] = 12
    assert "gap" in policy.range_review(cfg, {"gap": "stale"})
    assert "gap" in policy.range_review(cfg, ref | dict(method="weekly"))
    assert not policy.range_review(cfg, ref | dict(defaultPe=8))["crossing"]
    assert not policy.range_review(cfg, ref | dict(defaultPe=35))["crossing"]
    low = policy.range_review(cfg, ref | dict(defaultPe=6, years=7))
    assert low["crossing"] == dict(boundary="bear", priorPe=8, defaultPe=6, turns=-2)
    assert low["shadow"]["bull"] == round(6 * 2.4170905641594276, 6)
    for change in [dict(exitPe=-1), dict(exitPe=True), dict(exitPe=20), dict(exitCashPerShare=2)]:
        edited = deepcopy(cfg)
        edited["scenarios"][0]["valuation"].update(change)
        assert "gap" in policy.range_review(edited, ref)
    cfg["scenarios"][2]["name"] = "RETIRED legacy"
    assert "gap" in policy.range_review(cfg, ref)


def test_frozen_range_crossing_survives_edits_and_requires_review():
    ref, cfg, proposal = setup_case()
    accepted = valuation_anchors.audit(ref, cfg, proposal)
    chosen = round(accepted["requiresEvidence"]["case.base.exit"]["reportedEquityPe"], 6)
    ref["baseExit"] = dict(years=5, defaultPe=chosen, method="partial")
    initial = deepcopy(cfg)
    for i, s in enumerate(initial["scenarios"]):
        s["valuation"]["exitPe"] = chosen * (0.9, 0.8, 0.7)[i]
    ref["exitRange"] = policy.range_review(initial, ref["baseExit"])
    result = valuation_anchors.audit(ref, cfg, proposal)
    cross = result["requiresEvidence"]["rangeCrossing"]
    assert cross["boundary"] == "bull" and cross["priorPe"] == chosen * 0.9
    note_for_crossing = note(chosen, chosen + 1, DAY)
    note_for_crossing["crossing"] = cross
    assert "rangeCrossing" not in valuation_anchors.review(
        result, {"rangeCrossing": note_for_crossing}, DAY
    )
    for change in [dict(crossing={}), dict(falsifier=""), dict(crossing=cross | dict(turns=0))]:
        assert "rangeCrossing" in valuation_anchors.review(
            result, {"rangeCrossing": note_for_crossing | change}, DAY
        )
    changed = result | dict(exitRange={})
    with pytest.raises(ValueError, match="changed parameter"):
        parameter_scores.binding(result, changed, {})
    ref["baseExit"]["defaultPe"] = chosen + 2
    ref["exitRange"] = policy.range_review(initial, ref["baseExit"])
    override = valuation_anchors.audit(ref, cfg, proposal)
    assert "baseExit" in override["requiresEvidence"]
    assert "rangeCrossing" not in override["requiresEvidence"]


def test_monitor_and_prepare_use_same_review_but_keep_the_old_decision(tmp_path, monkeypatch):
    from tests.python.test_valuation_anchors import rows

    cfg, h = fixture()
    cfg["scenarios"][1]["valuation"]["exitPe"] = 15
    ref = policy.reference(cfg, h, NOW)
    observed = policy.monitor(
        cfg
        | dict(
            refresh=dict(
                issues=[],
                observedAt="2026-12-31T00:00:00+00:00",
                valuationUntil="2027-01-01T00:00:00+00:00",
            )
        ),
        h,
        NOW,
        tmp_path,
    )
    assert observed["exitRange"] == policy.range_review(cfg, ref)
    old, full, _ = setup_case()
    monkeypatch.setattr(policy, "reference", lambda *args: ref)
    frozen = valuation_anchors.prepare(full, old["settings"], rows(), DAY)
    full["scenarios"][0]["valuation"]["exitPe"] = 99
    assert frozen["exitRange"]["prior"]["bull"] == 20
    assert frozen["exitRange"]["recentered"]["base"] == ref["defaultPe"]
    assert "exitRange" not in frozen["baseExit"]
