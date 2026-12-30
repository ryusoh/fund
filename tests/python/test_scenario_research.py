"""Three-case private research requirements and exact unit comparisons."""

from copy import deepcopy

import pytest

from scripts.analysis import valuation_anchors as anchors
from tests.python.test_operating_parameters import DAY, setup_case
from tests.python.test_valuation_anchors import case_evidence, rows


def cases_missing(report, evidence):
    return [k for k in anchors.review(report, evidence, DAY) if k.startswith("case.")]


def test_audited_decisions_and_finite_differences():
    ref, cfg, proposal = setup_case()
    cfg["scenarios"][0]["growth"]["nearTermCagr"] = 0.25
    cfg["scenarios"][0]["valuation"]["exitCashPerShare"] = 2
    cfg["market"]["netCashPerShare"] = 4
    cfg["model"]["preferences"]["cashHaircut"] = 0.75
    before = deepcopy((ref, cfg, proposal))
    report = anchors.audit(ref, cfg, proposal)
    assert before == (ref, cfg, proposal)
    assert report["scenarioResearch"]["holds"] == []
    cases = report["scenarioResearch"]["cases"]
    assert set(cases) == {"bull", "base", "bear"}
    dates = cases["bull"]["checkpoints"]
    assert [r["fiscalEnd"] for r in dates] == ref["ends"]
    assert dates[-1]["sales"] == {"box": 50, "service": 70}
    assert dates[-1]["dilutedShares"] == 10
    assert dates[-1]["epsPerMarginPoint"] == pytest.approx(0.12)

    requirements = report["requiresEvidence"]
    growth = requirements["case.bull.growth"]
    assert growth["calculated"]["nearTermCagr"] == pytest.approx(
        (dates[1]["modelEps"] / 2) ** 0.5 - 1
    )
    assert growth["proposed"]["nearTermCagr"] == 0.25
    assert growth["method"] == "judgment"
    exit_value = requirements["case.bull.exit"]
    assert exit_value["cashTreatment"] == "scenario"
    assert exit_value["cashPerShare"] == 2
    assert exit_value["calculated"]["exitPe"] == pytest.approx(
        (exit_value["fundamentalEquity"] - exit_value["calculated"]["exitCashPerShare"])
        / dates[-1]["reportedEps"]
    )
    eps = 2 * 1.25**2 * 1.1**3
    assert exit_value["reportedEquityPe"] == pytest.approx(20 + 2 / eps)
    assert exit_value["premium"] == pytest.approx((20 + 2 / eps) / 20 - 1)
    assert exit_value["pvPerPeTurn"] == pytest.approx(0.25 * eps / 1.065**5)
    base = requirements["case.base.exit"]
    assert base["cashPerShare"] == 3
    assert base["cashTreatment"] == "balanceSheet"

    odds = requirements["case.bull.probability"]
    assert odds["calculated"] == {"prob": 0.1}
    assert odds["independent"] == 0.25
    assert odds["conditionalOperating"] == 0.2
    assert odds["adjustments"]["prob"] == pytest.approx(0.15)
    assert odds["transferFrom"] == "base"
    change = ((eps * 20 + 2) - (2 * 1.15**2 * 1.1**3 * 20 + 3)) * 0.01 / 1.065**5
    assert odds["pvPerProbabilityPoint"] == pytest.approx(change)


def test_exact_numeric_attribution_per_case():
    ref, cfg, proposal = setup_case()
    report = anchors.audit(ref, cfg, proposal)
    assert len(cases_missing(report, {})) == 9
    evidence = case_evidence(report)
    key = "case.bull.probability"
    item = evidence[key]
    effects = [dict(driver="retention", effect=0.25), dict(driver="cycle", effect=-0.1)]
    item["effects"]["prob"] = effects
    assert not cases_missing(report, evidence)
    for invalid in [[], [dict(effect=0.15)], [dict(driver="x", effect=True)], effects[:1]]:
        assert cases_missing(report, evidence | {key: dict(item, effects=dict(prob=invalid))}) == [
            key
        ]
    for patch in [
        dict(falsifier=""),
        dict(method="calculated"),
        dict(date="2025-03-02"),
        dict(proposed=dict(prob=0.15)),
        dict(effects={}),
        dict(source="unverified"),
    ]:
        assert cases_missing(report, evidence | {key: item | patch}) == [key]
    evidence["case.bear.exit"]["premium"] = 0.99
    evidence["case.base.growth"]["effects"].pop("firstYearEps")
    assert set(cases_missing(report, evidence)) == {"case.bear.exit", "case.base.growth"}


def test_calculated_levels_still_require_support():
    ref, cfg, proposal = setup_case()
    cfg["scenarios"][1]["growth"] = dict(epsCagr=0)
    report = anchors.audit(ref, cfg, proposal)
    item = report["requiresEvidence"]["case.base.growth"]
    assert item["method"] == "calculated"
    assert item["adjustments"] == {}
    assert item["calculated"]["epsCagr"] == pytest.approx(0)
    evidence = case_evidence(report)
    assert cases_missing(report, evidence) == []
    evidence["case.base.growth"].pop("reason")
    assert cases_missing(report, evidence) == ["case.base.growth"]


@pytest.mark.parametrize(
    "patch",
    [
        dict(counts=dict(bull=0, base=0, bear=0)),
        dict(counts=dict(bull=1, base=2)),
        dict(counts=dict(bull=True, base=2, bear=4)),
        dict(counts=dict(bull=-1, base=4, bear=2)),
        dict(counts=dict(bull=0.2, base=0.5, bear=0.3)),
        dict(through="2025-02-10"),
        dict(date="2025-03-04"),
        dict(source="http://example.org/b"),
        dict(cohort=""),
        dict(outcomes=""),
        dict(years=4),
    ],
)
def test_empirical_prior_cannot_be_a_guess(patch):
    ref, cfg, _ = setup_case()
    settings = ref["settings"]
    settings["baseRates"].update(patch)
    with pytest.raises(ValueError, match="cohort|counts|base rates"):
        anchors.prepare(cfg, settings, rows(), DAY)


def test_missing_inputs_changed_controls_and_cases():
    ref, cfg, proposal = setup_case()
    settings = ref["settings"]
    with pytest.raises(ValueError, match="epsBasis"):
        anchors.prepare(cfg, settings | dict(epsBasis=""), rows(), DAY)
    with pytest.raises(ValueError, match="source"):
        anchors.prepare(cfg, settings | dict(baseRates=None), rows(), DAY)
    cfg["market"]["historicalMultiples"]["peMedian"] = 16
    with pytest.raises(ValueError, match="controls changed"):
        anchors.audit(ref, cfg, proposal)
    cfg["scenarios"].pop()
    with pytest.raises(ValueError, match="controls changed"):
        anchors.audit(ref, cfg, proposal)
    cfg["scenarios"] += [cfg["scenarios"][0]]
    with pytest.raises(ValueError, match="three active"):
        anchors.prepare(cfg, settings, rows(), DAY)


def test_mandatory_holds_cannot_be_explained_away():
    ref, cfg, proposal = setup_case()
    del cfg["market"]["historicalMultiples"]
    ref = anchors.prepare(cfg, ref["settings"], rows(), DAY)
    report = anchors.audit(ref, cfg, proposal)
    assert "insufficient historical P/E coverage" in anchors.review(
        report, case_evidence(report), DAY
    )
    cfg["scenarios"][0]["prob"] += 0.1
    report = anchors.audit(ref, cfg, proposal)
    assert "need three valid active exit cases" in anchors.review(report, {}, DAY)
    del proposal["underwriting"]
    report = anchors.audit(ref, cfg, proposal)
    assert "missing three operating forecasts" in anchors.review(report, {}, DAY)


def test_no_invented_growth_loss_or_calendar_mapping():
    ref, cfg, proposal = setup_case()
    plan = proposal["underwriting"]
    plan["totalLossProbability"] = 0.1
    plan["evidence"]["impairment"] = plan["evidence"]["accounting"]
    cfg["scenarios"][0]["growth"] = dict(epsCagr=0.1, interimEps=[2] * 4)
    report = anchors.audit(ref, cfg, proposal)
    assert set(report["scenarioResearch"]["holds"]) == {
        "separate total loss state",
        "bull lacks a comparable growth path",
    }
    cfg["model"]["preferences"]["horizon"] = 7
    ref["settings"]["baseRates"]["years"] = 7
    ref = anchors.prepare(cfg, ref["settings"], rows(), DAY)
    report = anchors.audit(ref, cfg, proposal)
    assert "bear lacks a comparable fiscal exit" in anchors.review(report, {}, DAY)


def test_adjusted_case_growth_and_historical_pe_reconcile_to_different_bases():
    ref, cfg, proposal = setup_case()
    proposal["path"][0]["epsBridge"] = -0.2
    with pytest.raises(ValueError, match="reported EPS"):
        anchors.audit(ref, cfg, proposal)
    cfg["model"]["preferences"].update(overrides=dict(eps=2, epsBasis="operatingExInterest"))
    with pytest.raises(ValueError, match="matching scenario"):
        anchors.prepare(cfg, ref["settings"], rows(), DAY)
    ref = anchors.prepare(cfg, ref["settings"] | dict(epsBasis="operatingExInterest"), rows(), DAY)
    with pytest.raises(ValueError, match="bridge all"):
        anchors.audit(ref, cfg, proposal)
    plan = proposal["underwriting"]
    plan["epsAdjustments"] = {
        name: dict(plan["evidence"]["accounting"], amounts=[-0.2] * 7) for name in plan["cases"]
    }
    with pytest.raises(ValueError, match="inconsistent base"):
        anchors.audit(ref, cfg, proposal)
    for row in proposal["path"]:
        row["epsBridge"] = -0.2
    report = anchors.audit(ref, cfg, proposal)
    case = report["scenarioResearch"]["cases"]["base"]["checkpoints"][-1]
    checks = report["requiresEvidence"]
    assert case["reportedEps"] == pytest.approx(2)
    assert case["modelEps"] == pytest.approx(1.8)
    rates = checks["case.base.growth"]["calculated"]
    assert rates["firstYearEps"] == pytest.approx(1.8)
    assert rates["nearTermCagr"] == pytest.approx(0.9**0.5 - 1)
    assert rates["epsCagr"] == pytest.approx(0)
    check = checks["case.base.exit"]
    assert check["calculated"]["exitPe"] == pytest.approx(check["fundamentalEquity"] / 1.8)
    assert check["reportedEquityPe"] == pytest.approx(
        check["proposedEps"] * 20 / (check["proposedEps"] + 0.2)
    )
    assert report["epsComparison"][0]["analyst"] == pytest.approx(2)
    plan["epsAdjustments"]["bull"]["amounts"][0] = True
    with pytest.raises(ValueError, match="signed EPS"):
        anchors.audit(ref, cfg, proposal)


def test_positive_annual_schedule_compares_every_date_and_rejects_projection_drift():
    from scripts.analysis import annual_plan

    ref, cfg, proposal = setup_case()
    schedule = dict(
        ends=ref["ends"].copy(),
        reviewDates=ref["ends"].copy(),
        basis="GAAP diluted",
        paths={"base": dict(eps=[2, 2, 2.25, 2, 2])},
        parent="original",
        currency="USD",
        unit="share",
        reason="New renewal timing",
        source="Issuer update",
        intent="timing",
    )
    cfg["model"]["preferences"].update(horizon=5, overrides=dict(eps=2), annualPlan=schedule)
    base = cfg["scenarios"][1]
    base["growth"] = dict(nearTermYears=2)
    annual_plan.project(cfg)
    report = anchors.audit(ref, cfg, proposal)
    assert not report["scenarioResearch"]["holds"]
    key = "case.base.growth"
    assert report["requiresEvidence"][key]["adjustments"] == {"eps.2027-12-31": pytest.approx(0.25)}
    evidence = case_evidence(report)
    assert cases_missing(report, evidence) == []
    schedule["paths"]["base"]["eps"][2] = 2
    with pytest.raises(ValueError, match="projection drift"):
        anchors.audit(ref, cfg, proposal)
    annual_plan.strip(cfg)
    annual_plan.project(cfg)
    matched = anchors.audit(ref, cfg, proposal)
    assert matched["requiresEvidence"][key]["method"] == "calculated"
    assert cases_missing(matched, evidence) == [key]
    schedule["ends"][0] = "2025-12-30"
    with pytest.raises(ValueError, match="annual plan dates"):
        anchors.audit(ref, cfg, proposal)
    schedule["basis"] = "normalized"
    with pytest.raises(ValueError, match="matching scenario"):
        anchors.audit(ref, cfg, proposal)


def test_balance_sheet_credit_agrees_across_shadow_and_worksheet():
    ref, cfg, proposal = setup_case()
    cfg["market"]["netCashPerShare"] = 4
    cfg["model"]["preferences"]["cashHaircut"] = 0.75
    cfg["scenarios"][1]["valuation"]["exitPe"] = (22.917355371900822 - 3) / 2
    report = anchors.audit(ref, cfg, proposal)
    required = report["requiresEvidence"]
    assert "shadow.base.exitPe" not in required
    assert required["case.base.exit"]["method"] == "calculated"
    assert required["case.base.exit"]["cashPerShare"] == 3


def test_adjusted_earnings_require_a_like_basis_start():
    ref, cfg, _ = setup_case()
    settings = ref["settings"] | dict(epsBasis="operatingExInterest")
    with pytest.raises(ValueError, match="matching scenario"):
        anchors.prepare(cfg, settings, rows(), DAY)
    cfg["model"]["preferences"]["overrides"] = dict(epsBasis="operatingExInterest")
    with pytest.raises(ValueError, match="matching scenario"):
        anchors.prepare(cfg, settings, rows(), DAY)
