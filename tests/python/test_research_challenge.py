"""Blind question ranking and decision-level evidence checks."""

import json
from argparse import Namespace
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import research_challenge as challenge
from scripts.analysis import underwriting_review, valuation_anchors, verify_thesis
from tests.python.test_underwriting import decision, discoveries, plan


def test_blind_rank_and_registration(tmp_path):
    p = plan()
    path = tmp_path / "input.json"
    path.write_text(json.dumps(dict(underwriting=p)))
    args = Namespace(action="rank", input=path, archive=tmp_path)
    questions = valuation_anchors._run(args, tmp_path, date.today())["questions"]
    assert questions[0]["driver"] == "service"
    assert questions[0]["bullDelta"] == pytest.approx(4)
    assert questions[0]["bearDelta"] == pytest.approx(-4)
    assert questions[0]["priority"] == pytest.approx(4)
    p["evidence"]["service"].update(hours=4, uncertainty=0.5)
    updated = challenge.rank(p)
    assert next(r for r in updated if r["driver"] == "service")["priority"] == pytest.approx(0.5)
    assert next(r for r in updated if r["driver"] == "probabilities")["priority"] == pytest.approx(
        4 / 3
    )
    p["evidence"]["service"]["uncertainty"] = 1.1
    with pytest.raises(ValueError):
        challenge.rank(p)


def test_separate_investigators():
    p = plan()
    names = {"author"}
    with pytest.raises(ValueError, match="alpha"):
        challenge.investigations(p, names)
    p["investigations"] = discoveries()
    p["investigations"]["downside"]["author"] = "  ALPHA Analyst"
    with pytest.raises(ValueError, match="downside"):
        challenge.investigations(p, names)
    p["investigations"] = discoveries()
    assert challenge.investigations(p, names) == {"service", "probabilities"}
    assert names == {"author", "alpha analyst", "downside analyst", "odds analyst"}
    assert underwriting_review.terminal_peers(p, {})
    with pytest.raises(ValueError, match="identities"):
        underwriting_review.terminal_peers(p, dict(terminalPeers=[dict(symbol="abc")]))


def test_retain_must_match_actual_driver_and_be_sourced():
    original = dict(plan(), investigations=discoveries())
    revised = deepcopy(original)
    ranking = challenge.rank(original)
    issue = "driver:service"
    entry = decision("service")

    def check(item):
        return challenge.reconcile(
            original, revised, dict(decisions={issue: item}), {issue: "renewals"}, ranking
        )

    assert not check(entry)
    assert check(decision("box"))
    assert check(dict(entry, date="2031-01-01"))
    assert check(dict(entry, reason="Already reflected"))
    assert check(dict(entry, decision="revise"))
    revised["cases"]["bear"]["years"][0]["segments"]["service"]["units"] = 2
    assert check(entry) and not check(decision("service", "revise"))
    for driver in ("rates", "terminal", "accounting", "probabilities"):
        key = f"driver:{driver}"
        assert not challenge.reconcile(
            original, revised, dict(decisions={key: decision(driver)}), {key: "test"}, ranking
        )


def test_original_warning_survives_even_after_forecast_edited():
    before = dict(
        market=dict(consensus=dict(fy1=dict(revAvg=200e6, revAnalysts=7))),
        scenarios=[dict(id="base", drivers=dict(derivedRevenueB=0.212, horizonYears=4.5))],
    )
    assert "REV_HORIZON_INVERSION" in verify_thesis._research_requests([], before)


def test_require_real_operating_scenarios_and_coverage_of_other_revisions():
    initial = dict(plan(), investigations=discoveries())
    initial["investigations"]["alpha"]["driver"] = "box"
    with pytest.raises(ValueError, match="model the alpha"):
        challenge.questions(initial, {"author"})
    initial["investigations"]["alpha"]["driver"] = "service"
    ranked, targets = challenge.questions(initial, {"author"})
    current = deepcopy(initial)
    current["shares"] = 20
    needed = challenge.decisions(initial, current, targets, {})
    assert set(needed) == {
        "driver:" + k for k in ("service", "accounting", "terminal", "rates", "probabilities")
    }
    assert "reconcile driver:accounting" in challenge.reconcile(
        initial, current, {}, needed, ranked
    )


def test_duplicate_scenario_names_cannot_understate_prior():
    from tests.python.test_valuation_anchors import inputs

    _, cfg, _ = inputs()
    cfg["scenarios"] = [dict(cfg["scenarios"][0], prob=0.5)] * 2
    assert challenge.live_value(cfg) is None


def test_paired_bear_cost_cuts_keep_service_stress_funded():
    p = dict(plan(), investigations=discoveries())
    for row in p["cases"]["bear"]["years"]:
        row["segments"]["service"]["units"] = 1
        row["cashOpex"] = 6
    original = deepcopy(p)
    challenge.validate(p)
    challenge.present(p)
    ranking, targets = challenge.questions(p, {"author"})
    service = next(r for r in ranking if r["driver"] == "service")
    assert service["bearDelta"] == pytest.approx(-8)
    assert service["bearContext"] == "bear"
    assert service["bullDelta"] == pytest.approx(4)
    assert service["priority"] == pytest.approx(8)
    assert "service" in targets
    assert p == original

    for row in p["cases"]["bear"]["years"]:
        row["cashOpex"] = 16
    with pytest.raises(ValueError, match="cash deficit"):
        challenge.rank(p)


def test_unfunded_in_both_contexts_has_no_invented_direction():
    p = dict(plan(), investigations=discoveries())
    for i, row in enumerate(p["cases"]["bear"]["years"]):
        row["segments"]["service"]["units"] = 1 if i < 2 else 12
        row["cashOpex"] = 6 if i < 2 else 51
    ranking = challenge.rank(p)
    service = next(r for r in ranking if r["driver"] == "service")
    assert service["bearDelta"] is None
    assert service["bearContext"] == "unfunded"
    assert service["priority"] == pytest.approx(4)
    with pytest.raises(ValueError, match="model the downside"):
        challenge.questions(p, {"author"})


@pytest.mark.parametrize("longer", ["bull", "base"])
def test_stresses_match_operating_and_stage_calendars(longer):
    p = dict(plan(), investigations=discoveries())
    extended = p["cases"][longer]
    extended["years"].append(dict(deepcopy(extended["years"][-1]), year=2032))
    extended["stages"][0]["years"] = 2
    p["cases"]["bull"]["stages"] = [
        dict(years=1, growth=0.05, roic=0.2),
        dict(years=1 if longer == "bull" else 2, growth=0.02, roic=0.2),
    ]
    original = deepcopy(p)
    challenge.validate(p)
    reference = challenge.present(p)
    ranking, _ = challenge.questions(p, {"author"})
    ranked = {r["driver"]: r for r in ranking}

    expected = deepcopy(p)
    base = expected["cases"]["base"]
    for row in base["years"][:7]:
        row["segments"]["service"]["units"] = 7
    assert ranked["service"]["bullDelta"] == pytest.approx(challenge.present(expected) - reference)

    expected = deepcopy(p)
    base = expected["cases"]["base"]
    if longer == "bull":
        base["stages"] = [dict(years=1, growth=0, roic=0.2), *p["cases"]["bull"]["stages"]]
    else:
        base["stages"] = [dict(years=2, growth=0.02, roic=0.2)]
    assert ranked["terminal"]["bullDelta"] == pytest.approx(challenge.present(expected) - reference)
    assert p == original
    extended["stages"][-1]["years"] += 1
    with pytest.raises(ValueError, match="mismatched terminal years"):
        challenge.rank(p)


def test_rate_stress_below_terminal_growth_is_unavailable():
    p = dict(plan(), investigations=discoveries())
    for row in [p["rates"], *p["rates"]["pairs"]]:
        row.update(rf=0.015, erp=0.015)
    for case in p["cases"].values():
        case["terminal"]["growth"] = 0.025
    reference = challenge.present(p)
    ranking, targets = challenge.questions(p, {"author"})
    rates = next(r for r in ranking if r["driver"] == "rates")
    assert rates["bullDelta"] is None
    assert rates["bullContext"] == "invalidRate"
    assert rates["bearDelta"] == pytest.approx(challenge.present(p, shift=0.01) - reference)
    assert rates["priority"] == pytest.approx(abs(rates["bearDelta"]))
    assert "rates" in targets
    p["cases"]["base"]["terminal"]["growth"] = 0.035
    with pytest.raises(ValueError, match="invalid terminal economics"):
        challenge.rank(p)


def test_funded_stress_with_negative_terminal_profit_uses_valid_context():
    p = dict(plan(), investigations=discoveries(), cash=1000)
    p["rates"]["marketCap"] = 5000
    for row in p["cases"]["base"]["years"]:
        row["cashOpex"] = 30
    for row in p["cases"]["bear"]["years"]:
        row["segments"]["service"]["units"] = 1
        row["cashOpex"] = 6
    challenge.validate(p)
    challenge.present(p)
    original = deepcopy(p)
    ranking, _ = challenge.questions(p, {"author"})
    service = next(r for r in ranking if r["driver"] == "service")
    assert service["bearContext"] == "bear"
    assert service["bearDelta"] == pytest.approx(-8)
    assert p == original
    p["cases"]["bear"]["years"][-1]["cashOpex"] = 30
    with pytest.raises(ValueError, match="invalid terminal economics"):
        challenge.rank(p)


def test_mixed_synthetic_failures_are_not_reported_as_zero():
    p = plan()
    p["cases"]["base"]["years"][-1]["cashOpex"] = 30
    for row in p["cases"]["bear"]["years"][:-1]:
        row["segments"]["service"]["units"] = 12
        row["cashOpex"] = 51
    last = p["cases"]["bear"]["years"][-1]
    last["segments"]["service"]["units"] = 1
    last["cashOpex"] = 6
    service = next(r for r in challenge.rank(p) if r["driver"] == "service")
    assert service["bearDelta"] is None
    assert service["bearContext"] == "infeasible"


def test_rank_tailors_checks_without_changing_economics(tmp_path):
    p = plan()
    p["profile"] = "semiconductor"
    p["drivers"]["service"].update(businessModel="foundry", constraints=["regulation"])
    source = tmp_path / "proposal.json"
    source.write_text(json.dumps(dict(underwriting=p)))
    result = valuation_anchors._run(
        Namespace(action="rank", input=source, archive=tmp_path), tmp_path, date.today()
    )
    ranked = result["questions"]
    checks = ranked[0].pop("checks")
    assert "yield" in checks[0] and "utilization" in checks[0] and "regulatory" in checks[1]
    assert "bank" not in str(checks) and "subsidies" not in str(checks)
    assert len(next(r for r in ranked if r["driver"] == "box").pop("checks")) == 1
    assert ranked == challenge.rank(p)
    p["profile"] = "platform"
    p["drivers"]["service"]["businessModel"] = "marketplace"
    assert "subsidies" in challenge.brief(p)[0]["checks"][0]
    p["drivers"]["service"]["businessModel"] = "foundry"
    with pytest.raises(ValueError, match="specialist"):
        challenge.brief(p)
    p["drivers"]["service"].update(businessModel="bank", constraints=["regulation"])
    with pytest.raises(ValueError, match="specialist"):
        challenge.brief(p)
    p["drivers"]["service"].update(businessModel="marketplace", constraints=["unknown"])
    with pytest.raises(ValueError, match="constraint"):
        challenge.brief(p)


def test_probability_research_needs_separate_analyst_and_review_even_if_unchanged():
    p = dict(plan(), investigations=discoveries())
    odds = p["investigations"]["probabilities"]
    original = deepcopy(p)
    ranking, targets = challenge.questions(p, {"author"})
    required = challenge.decisions(p, p, targets, {})
    assert "driver:probabilities" in required
    weights = next(row for row in ranking if row["driver"] == "probabilities")
    assert weights["bullDelta"] == pytest.approx(-weights["bearDelta"])
    matched = challenge.matched_effects(p, ranking)
    assert matched["probabilityDelta"] == pytest.approx(weights["bullDelta"] / 2)
    assert matched["alpha"]["delta"] == pytest.approx(4)
    assert matched["downside"]["delta"] == pytest.approx(-4)
    assert p == original
    issue = "driver:probabilities"
    for changes in [dict(symbol="OTHER"), dict(independentWeights={}), dict(reason="habit")]:
        controls = dict(decisions={issue: decision("probabilities") | changes})
        assert challenge.reconcile(p, p, controls, {issue: "check odds"}, ranking)
    odds["author"] = " Alpha Analyst "
    with pytest.raises(ValueError, match="probability analyst"):
        challenge.questions(p, {"author"})
    del p["investigations"]["probabilities"]
    with pytest.raises(ValueError, match="independent issuer"):
        challenge.questions(p, {"author"})
