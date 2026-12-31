"""Joint expansion is a dated evidence requirement, never a repricing rule."""

from copy import deepcopy

import pytest

from scripts.analysis import exit_expansion, valuation_anchors
from scripts.analysis import exit_pe_policy as policy
from tests.python.test_exit_pe_policy import NOW, fixture, note
from tests.python.test_operating_parameters import DAY, setup_case


def evidence(expansion, day=NOW):
    return dict(
        date=str(day),
        source="https://issuer.example/capital",
        locator="Capital plan p. 12",
        reason="Recurring sales fund capacity investment and growth after exit",
        falsifier="Revisit if recurring revenue falls below plan",
        sustainableGrowth=0.06,
        reinvestmentRate=0.3,
        cashConversion=0.8,
        expansion=expansion,
    )


def expanding():
    cfg, history = fixture()
    history["peReferenceHistory"][-1]["median"] = 60
    cfg["scenarios"][1]["growth"] = dict(epsCagr=0, nearTermYears=1, nearTermCagr=1)
    return cfg, history, policy.reference(cfg, history, NOW)


def test_two_inclusive_thresholds_and_both_multiple_choices():
    cfg, _, ref = expanding()
    report = exit_expansion.screen(cfg, ref, 22.5)
    assert report["epsFactor"] == 2 and report["selectedPeFactor"] == 1.5
    assert report["defaultFlag"] and report["selectedFlag"]
    assert report["unchangedPePrice"] == 60 and report["selectedPrice"] == 90
    assert report["defaultPrice"] == 4 * ref["defaultPe"]
    below = exit_expansion.compare(ref, 3.999999, 30)
    assert not below["selectedFlag"] and not below["defaultFlag"]
    lower = exit_expansion.compare(ref, 4, 22.499999)
    assert lower["defaultFlag"] and not lower["selectedFlag"]
    raised = exit_expansion.compare(ref | dict(defaultPe=18), 4, 23)
    assert raised["selectedFlag"] and not raised["defaultFlag"]


def test_horizon_dilution_override_and_no_dividends():
    cfg, history, _ = expanding()
    cfg["market"].update(eps=200, dividendYield=9, price=30)
    cfg["model"]["preferences"].update(horizon=7, overrides=dict(eps=3), dilutionRate=0.04)
    cfg["scenarios"][1]["growth"] = dict(epsCagr=0.03, nearTermYears=2, nearTermCagr=0.2)
    ref = policy.reference(cfg, history, NOW)
    value = exit_expansion.screen(cfg, ref)
    expected = 3 * 1.2**2 * 1.03**5 / 1.04**7
    assert value["terminalEps"] == pytest.approx(expected)
    assert value["epsFactor"] == pytest.approx(expected / 2)
    assert value["defaultPrice"] == pytest.approx(expected * ref["defaultPe"])
    assert not value["defaultFlag"]
    cfg["model"]["preferences"]["dilutionRate"] = 0
    assert exit_expansion.screen(cfg, ref)["defaultFlag"]


def test_monitor_and_cli_preserve_published_override(tmp_path):
    import json

    cfg, history, ref = expanding()
    cfg["scenarios"][1]["valuation"]["exitPe"] = 18
    frozen = dict(reference=ref, override=note(ref["defaultPe"], 18))
    cfg["refresh"] = dict(
        issues=[],
        observedAt="2026-12-31T00:00:00+00:00",
        valuationUntil="2027-01-01T00:00:00+00:00",
    )
    before = deepcopy(cfg)
    policy.apply(cfg, frozen, NOW)
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps(dict(tickers=[dict(symbol="ABC")])))
    (folder / "ABC.json").write_text(json.dumps(cfg))
    (folder / "ABC.history.json").write_text(json.dumps(history))
    path = tmp_path / "valuation/exit-pe/ABC.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(frozen))
    value = policy.universe(folder, NOW)[0]["jointExpansion"]
    assert value["defaultFlag"] and not value["selectedFlag"]
    assert policy.monitor(cfg, history, NOW, path.parents[1])["jointExpansion"] == value
    assert cfg == before and json.loads(path.read_text()) == frozen


def test_default_and_override_both_require_evidence_before_projection():
    cfg, _, ref = expanding()
    raw = dict(reference=ref)
    for selected in (ref["defaultPe"], 22.5):
        candidate = deepcopy(cfg)
        decision = dict(raw)
        if selected != ref["defaultPe"]:
            decision["override"] = note(ref["defaultPe"], selected)
        with pytest.raises(ValueError, match="joint EPS"):
            policy.apply(candidate, decision, NOW)
        assert candidate == cfg
        review = exit_expansion.screen(cfg, ref, selected)
        decision["jointExpansion"] = evidence(review)
        policy.apply(candidate, decision, NOW)
        assert candidate["scenarios"][1]["valuation"]["exitPe"] == selected
        candidate["scenarios"][1]["growth"]["nearTermCagr"] = 1.1
        with pytest.raises(ValueError, match="joint EPS"):
            policy.apply(candidate, decision, NOW)


def test_reject_malformed_undated_or_reused_justification():
    cfg, _, ref = expanding()
    expansion = exit_expansion.screen(cfg, ref)
    valid = evidence(expansion)
    for changes in (
        dict(date="2027-01-01"),
        dict(source="internal"),
        dict(reason="cheap"),
        dict(falsifier=""),
        dict(expansion=expansion | dict(symbol="OTHER")),
        dict(cashConversion=True),
        dict(sustainableGrowth=-1),
        dict(reinvestmentRate=float("nan")),
        dict(cashConversion=None),
    ):
        assert not exit_expansion.supported(valid | changes, expansion, NOW)


def test_gaps_never_pass_as_a_clear_review():
    cfg, _, ref = expanding()
    assert exit_expansion.screen(cfg, {"gap": "hold"}) == {"gap": "hold"}
    assert exit_expansion.compare({"gap": "stale"}, 1, 2) == {"gap": "stale"}
    for bad in (None, False, float("nan"), -1):
        assert "gap" in exit_expansion.compare(ref, bad, 30)
    cfg["scenarios"][1]["growth"]["nearTermCagr"] = -1
    assert "gap" in exit_expansion.screen(cfg, ref)
    cfg["scenarios"][1].pop("growth")
    with pytest.raises(ValueError, match="growth"):
        policy.apply(cfg, dict(reference=ref), NOW)
    cfg["scenarios"][1]["name"] = "RETIRED legacy"
    assert "gap" in exit_expansion.screen(cfg, ref)


def test_private_underwriting_requires_evidence_in_addition_to_signed_bridge():
    ref, cfg, proposal = setup_case()
    ref["baseExit"] = dict(
        observed=str(DAY), symbol=cfg["symbol"], years=5, reportedEps=1, spot=10, defaultPe=12
    )
    current = valuation_anchors.audit(ref, cfg, proposal)
    review = current["jointExpansion"]
    assert review == current["requiresEvidence"]["jointExpansion"]
    assert review["terminalEps"] == current["requiresEvidence"]["case.base.exit"]["reportedExitEps"]
    assert review["selectedFlag"] and not review["defaultFlag"]
    support = {"baseExit": note(12, review["selectedPe"], DAY)}
    assert "jointExpansion" in valuation_anchors.review(current, support, DAY)
    support["jointExpansion"] = evidence(review, DAY)
    assert "jointExpansion" not in valuation_anchors.review(current, support, DAY)
    ref["baseExit"]["defaultPe"] = review["selectedPe"]
    accepted = valuation_anchors.audit(ref, cfg, proposal)
    assert "baseExit" not in accepted["requiresEvidence"]
    assert "jointExpansion" in valuation_anchors.review(accepted, support, DAY)


def test_market_run_rate_is_frozen_and_distinct_from_filing_denominator():
    cfg, history, _ = expanding()
    cfg["market"]["eps"] = 1.8
    ref = policy.reference(cfg, history, NOW)
    cfg["market"]["eps"] = 3.1
    frozen = exit_expansion.screen(cfg, ref)
    assert frozen["terminalEps"] == 3.6 and frozen["reportedEps"] == 2
    assert not frozen["defaultFlag"]
    assert exit_expansion.screen(cfg, policy.reference(cfg, history, NOW))["defaultFlag"]
    policy.apply(cfg, dict(reference=ref), NOW)


def test_decimal_roundoff_cannot_skip_an_inclusive_threshold():
    cfg, history, _ = expanding()
    cfg["market"]["price"] = 20.10
    ref = policy.reference(cfg, history, NOW)
    selected = 15.075
    assert exit_expansion.compare(ref, 3.9999999999999996, selected)["selectedFlag"]
    assert not exit_expansion.compare(ref, 4, selected - 1e-8)["selectedFlag"]
    bridge = note(ref["defaultPe"], selected)
    with pytest.raises(ValueError, match="joint EPS"):
        policy.apply(cfg, dict(reference=ref, override=bridge), NOW)


def test_dropping_an_override_restores_the_original_market_run_rate():
    cfg, history, _ = expanding()
    cfg["market"]["eps"] = 3
    cfg["model"]["preferences"]["overrides"] = dict(eps=1)
    cfg["scenarios"][1]["growth"]["nearTermCagr"] = 0.5
    ref = policy.reference(cfg, history, NOW)
    assert exit_expansion.screen(cfg, ref)["terminalEps"] == 1.5
    del cfg["model"]["preferences"]["overrides"]
    cfg["market"]["eps"] = 2.1
    assert exit_expansion.screen(cfg, ref)["terminalEps"] == 4.5
    with pytest.raises(ValueError, match="joint EPS"):
        policy.apply(cfg, dict(reference=ref), NOW)
