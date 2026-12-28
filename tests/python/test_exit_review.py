"""Contrary evidence must be able to displace either initial input independently."""

import json
import runpy
import sys
from copy import deepcopy

import pytest

from scripts.analysis import exit_review as e
from scripts.analysis import underwriting_validation as v
from tests.python.test_underwriting import competing_plan, dated_plan, plan


def contest(pair):
    p = competing_plan(plan(), prefer_rate_b=pair[0] == "B")
    if pair[1] == "B":
        p["exitReview"]["tests"][1].update(low=0.14, high=0.16, basis="observed")
    return p


def swap(p):
    rev = e.alternative(p, "BB")
    rev["exitReview"].update(rates=p["rates"], cases=e.terminal(p))
    return rev


@pytest.mark.parametrize("pair", ["AA", "AB", "BA", "BB"])
def test_choice_is_symmetric_and_enforced(pair):
    p = contest(pair)
    original = deepcopy(p)
    chosen = e.alternative(p, pair)
    outcome = e.replay(p, chosen)
    assert not outcome["holds"] and outcome["choice"] == pair
    switched = e.replay(swap(p), chosen)
    assert not switched["holds"]
    flip = str.maketrans("AB", "BA")
    assert switched["choice"] == pair.translate(flip)
    for cell, row in outcome["prices"].items():
        assert row == switched["prices"][cell.translate(flip)]
        candidate = e.alternative(p, cell)
        assert v.present(candidate) == pytest.approx(row["direct"])
        assert candidate["cases"]["bull"]["years"] == p["cases"]["bull"]["years"]
        assert candidate["cases"]["base"]["prob"] == p["cases"]["base"]["prob"]
    assert outcome["joint"] == pytest.approx(
        outcome["rateOnly"] + outcome["terminalOnly"] + outcome["interaction"]
    )
    assert abs(outcome["interaction"]) > 0.001
    assert len(e.replay(p, e.alternative(p, pair.translate(flip)))["holds"]) == 2
    assert p == original


@pytest.mark.parametrize("change", ["ambiguous", "conflict", "bothMiss", "assumption", "absent"])
def test_indecision_stays_unresolved(change):
    p = contest("BA")
    trial = p["exitReview"]
    rate, tail = trial["tests"]
    if change == "ambiguous":
        rate.update(low=0, high=0.25)
    elif change == "conflict":
        trial["tests"].append(dict(rate, metric="rate7", low=0.099, high=0.101))
    elif change == "bothMiss":
        rate.update(low=0.2, high=0.3)
    elif change == "assumption":
        rate["basis"] = "assumption"
    else:
        trial["tests"] = [tail]
    result = e.replay(p, p)
    assert result["choice"] == "?A"
    assert result["holds"] == ["unresolved rates: need distinguishing independent evidence"]


def test_converged_analysts_inside_evidence_pass_without_hold():
    p = contest("BA")
    p["exitReview"]["rates"] = deepcopy(p["rates"])
    p["exitReview"]["cases"] = e.terminal(p)
    p["exitReview"]["tests"][0].update(low=0.098, high=0.102)
    p["exitReview"]["tests"][1].update(low=0.19, high=0.21)
    result = e.replay(p, p)
    assert result["choice"] == "=="
    assert result["holds"] == []

    # Converged within tolerance (40 bps on matureRate) still passes without hold
    near = deepcopy(p)
    near["exitReview"]["rates"]["pairs"] = [dict(year=y, rf=0.04, erp=0.056) for y in (2021, 2022)]
    near["exitReview"]["tests"][0].update(low=0.095, high=0.102)
    near_res = e.replay(near, e.alternative(near, "BA"))
    assert near_res["choice"] == "=="
    assert near_res["holds"] == []

    # Unreviewed third curve still blocked even when A and B converged
    rogue = deepcopy(p)
    rogue["rates"]["rf"] = 0.06
    rogue_res = e.replay(p, rogue)
    assert any("differ from supported choice =" in h for h in rogue_res["holds"])


def test_divergent_transition_stage_stays_unresolved():
    p = contest("BA")
    p["exitReview"]["rates"] = deepcopy(p["rates"])
    p["exitReview"]["cases"] = e.terminal(p)
    for k in e.u.CASES:
        p["exitReview"]["cases"][k]["stages"] = [dict(years=3, growth=0.30, roic=0.60)]
    p["exitReview"]["tests"][0].update(low=0.098, high=0.102)
    p["exitReview"]["tests"][1].update(low=0.19, high=0.21)
    result = e.replay(p, p)
    assert result["choice"] == "=?"
    assert result["holds"] == ["unresolved terminal: need distinguishing independent evidence"]
    assert abs(result["prices"]["AA"]["direct"] - result["prices"]["AB"]["direct"]) > 1.0


def test_divergent_early_discount_curve_stays_unresolved():
    p = contest("BA")
    p["exitReview"]["rates"] = deepcopy(p["rates"])
    p["exitReview"]["rates"]["rf"] = 0.12
    p["exitReview"]["rates"]["equityBeta"] = 3.0
    p["exitReview"]["cases"] = e.terminal(p)
    p["exitReview"]["tests"][0].update(low=0.098, high=0.102)
    p["exitReview"]["tests"][1].update(low=0.19, high=0.21)
    result = e.replay(p, p)
    assert result["prices"]["AA"]["metrics"]["rate7"] == pytest.approx(
        result["prices"]["BA"]["metrics"]["rate7"]
    )
    assert result["prices"]["AA"]["metrics"]["matureRate"] == pytest.approx(
        result["prices"]["BA"]["metrics"]["matureRate"]
    )
    assert abs(result["prices"]["AA"]["direct"] - result["prices"]["BA"]["direct"]) > 1.0
    assert result["choice"] == "?="
    assert result["holds"] == ["unresolved rates: need distinguishing independent evidence"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("source", ""),
        ("date", "2026-01-01"),
        ("locator", ""),
        ("reason", "because"),
        ("falsifier", "nothing"),
        ("low", True),
        ("low", float("nan")),
        ("high", 0.01),
        ("metric", "price"),
        ("basis", "fabricated"),
    ],
)
def test_bad_controls_block_approval(field, value):
    p = contest("AA")
    p["exitReview"]["tests"][0][field] = value
    assert "invalid registered" in e.replay(p, p)["holds"][0]


def test_economic_changes_only():
    p = plan()
    assert "exitReview" in e.replay(p, p)["holds"][0]
    p = contest("BB")
    p["exitReview"]["cases"]["base"]["prob"] = 0.85
    assert "change only" in e.replay(p, p)["holds"][0]
    p = contest("AB")
    p["exitReview"]["cases"]["base"]["terminal"]["growth"] = 0.10
    assert "invalid terminal" in e.replay(p, p)["holds"][0]


def test_dated_flat_offline_comparison(tmp_path, monkeypatch, capsys):
    p = competing_plan(dated_plan())
    expected = v.present(p, flat=0.10)
    p["rates"] = 0.10
    p["exitReview"]["rates"] = 0.085
    p["exitReview"]["tests"][1].update(metric="base.years", low=3, high=3)
    for k in e.u.CASES:
        p["exitReview"]["cases"][k]["stages"] = [dict(years=6, growth=0.04, roic=0.2)]
    proposal = tmp_path / "proposal.json"
    output = tmp_path / "exit-review.json"
    proposal.write_text(json.dumps(dict(underwriting=p)))
    monkeypatch.setattr(sys, "argv", ["exit_review", str(proposal), str(output)])
    runpy.run_path(e.__file__, run_name="__main__")
    read = json.loads(output.read_text())
    assert read["underwriting"] == p
    report = read["comparison"]
    assert report == json.loads(capsys.readouterr().out)
    assert report["choice"] == "AA"
    assert report["prices"]["AA"]["direct"] == pytest.approx(expected)
    assert report["prices"]["BB"]["metrics"]["base.stageGrowth"] == 0.04
    assert "flat rates" in str(report["holds"])
    with pytest.raises(FileExistsError):
        e.main()
