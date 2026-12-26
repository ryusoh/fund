"""Executable operating and valuation bridges with self-contained inputs."""

from copy import deepcopy
from datetime import date
from typing import Any

import pytest

from scripts.analysis import belief_gap as bg
from scripts.analysis import burn_in as model
from scripts.analysis import parameter_proposals, scenario_checkpoints, sync_configs, verify_thesis


def fixture() -> dict[str, Any]:
    inputs = dict(
        endsM=28,
        integrated=0.2,
        screened=0.9,
        winRate=0.75,
        hours=48,
        endsPerPic=2,
        goodPerWafer=561.75,
        slots=9,
        utilization=0.75,
        siteBuffer=1,
        shared=1,
        prior=0,
        unitB=0.003,
    )
    legs = [
        dict(id="cpo-fox", inputs=inputs),
        dict(id="cpo-waferpak", inputs=dict(designSets=1, cardsPerCell=9, unitB=0.0001)),
        dict(id="other", inputs=dict(equivalents=100, unitB=0.001)),
    ]
    year = dict(grossMargin=0.5, cashOpexM=20, sbcM=5, daM=3, capexM=4, wcM=2)
    plan = dict(
        years=[year | dict(salesM=90), year],
        reserveM=10,
        impairmentM=2,
        fade=dict(years=5, initial=0.08, perpetual=0.03, required=0.105, roic=0.20),
    )
    opening = dict(
        cashM=100,
        shieldM=4,
        tax=0.20,
        shieldCap=0.8,
        q1OwnerM=-4,
        q1SbcM=1,
        q1InterestM=1,
        q1EbitM=6,
        **{"yield": 0.025},
    )
    prefs = dict(
        horizon=1.5,
        overrides=dict(eps=1, epsBasis="taxedOperating"),
        fiscalEnds=["2027-06-25", "2028-06-30"],
        cashHaircut=0.5,
    )
    sc = dict(
        id="base",
        name="Base",
        prob=1.0,
        valuation={},
        growth={},
        drivers=dict(revenueBuild=legs, sharesM=10, burnIn=plan),
    )
    return dict(
        symbol="X",
        model=dict(preferences=prefs, burnIn=opening),
        market=dict(price=50, eps=1, netCashPerShare=100, consensusEpsCagr2y=1.95),
        scenarios=[sc],
    )


def test_cpo_flows_through_cash_eps_and_live_pricing():
    cfg = fixture()
    assert sync_configs.recompute_derived(cfg)
    assert not sync_configs.recompute_derived(cfg)
    assert "consensusEpsCagr2y" not in cfg["market"]
    assert bg.evaluate_scenario_consensus_gap(cfg)["status"] == "SKIP"
    sc = cfg["scenarios"][0]
    legs = sc["drivers"]["revenueBuild"]
    tools = legs[0]["inputs"]
    assert model.cpo_orders(tools) == 3
    assert model.cpo_orders(tools | dict(slots=8)) == 4
    assert model.cpo_orders(tools | dict(prior=3)) == 0
    assert [x["valueB"] for x in legs] == [0.009, 0.0036, 0.1]
    assert sc["drivers"]["derivedEps"] == pytest.approx(28.3 * 0.8 / 10)
    assert sc["valuation"]["exitPe"] == pytest.approx(12.303679)
    assert all(x["status"] == "PASS" for x in verify_thesis.check_driver_reconciliation(cfg))
    old = cfg["derived"]["expectedMultiple"]
    tools["winRate"] = 0
    assert any(x["status"] == "FAIL" for x in verify_thesis.check_driver_reconciliation(cfg))
    assert sync_configs.recompute_derived(cfg)
    fresh = cfg["scenarios"][0]
    assert fresh["drivers"]["derivedRevenueB"] == 0.1
    assert fresh["drivers"]["derivedEps"] == pytest.approx(22 * 0.8 / 10)
    assert fresh["valuation"]["exitCashPerShare"] == pytest.approx(
        sc["valuation"]["exitCashPerShare"] - 0.504
    )
    assert cfg["derived"]["expectedMultiple"] < old
    assert fresh["drivers"]["ownerDcf"] < sc["drivers"]["ownerDcf"]
    assert bg._compute_horizon_sensitivity(cfg, dict(price=50, eps=1, riskFreeRate=0.04)) == []
    clean = sync_configs.ensure_structure("X", deepcopy(cfg))
    assert not model.rebuild(clean)
    assert clean["scenarios"][0]["growth"]["interimEps"] == fresh["growth"]["interimEps"]
    assert (
        clean["scenarios"][0]["valuation"]["exitCashPerShare"]
        == fresh["valuation"]["exitCashPerShare"]
    )


def test_cash_does_not_scale_with_eps_or_stack_with_market_cash():
    cfg = fixture()
    model.rebuild(cfg)
    sc = cfg["scenarios"][0]
    for cash in (0, 7, 8):
        sc["valuation"] = dict(exitPe=10, exitCashPerShare=cash)
        for rate in (0, 0.50):
            sc["growth"]["epsCagr"] = rate
            expected = 10 * (1 + rate) ** 1.5 + cash
            metrics = sync_configs._compute_scenario_metrics(cfg)
            assert metrics and metrics[0] * 50 == pytest.approx(expected)
            outcomes = bg._build_scenario_outcomes(cfg, 1, 50, 1.5, 0)
            assert outcomes and outcomes[0]["terminalTotalValue"] == pytest.approx(expected)
            assert outcomes[0]["cashTotalValue"] == cash
            g, pe, _ = bg._solve_base_inversion(
                outcomes, dict(eps=1, horizon=1.5, divRate=0), expected
            )
            assert (g, pe) == pytest.approx((rate, 10))
    sc["valuation"]["exitCashPerShare"] = False
    assert sync_configs._compute_scenario_metrics(cfg) is None
    assert bg._build_scenario_outcomes(cfg, 1, 50, 1.5, 0) is None


def test_tax_shield_owner_flow_and_distribution_timing():
    cfg = fixture()
    sc = cfg["scenarios"][0]
    a, b = model.project(cfg["model"], sc)
    assert (a["shield"], b["shield"]) == pytest.approx((2.72, 1.28))
    # FY1 owner operating cash = 13.6 + 2.72 + 3 - 4 - 2. Q1 operating = -4 - 0.8.
    assert a["flow"] == pytest.approx(18.12)
    assert a["interest"] == pytest.approx(1.5)
    assert a["cash"] == pytest.approx(119.62)
    assert a["reportedFcf"] == pytest.approx(20.62)
    assert a["ownerFcf"] == pytest.approx(15.62)
    assert b["cash"] == pytest.approx(119.62 * 1.02 + 22.64 + 1.28 - 3)
    assert sc["valuation"]["exitCashPerShare"] == pytest.approx((b["cash"] - 12) / 10)
    pv = (
        100
        + 19.62 / 3
        - 12
        + 18.12 * 2 / 3 / 1.105**0.5
        + (20.92 + 22.64 * 12.303679259) / 1.105**1.5
    )
    assert sc["drivers"]["ownerDcf"] == pytest.approx(pv / 10)


def test_downturn_charges_replacement_and_preserves_signed_eps():
    cfg = fixture()
    sc = cfg["scenarios"][0]
    plan = sc["drivers"]["burnIn"]
    plan.update(
        remainingOnly=True, fade=dict(years=0, required=0.115, perpetual=0, initial=0, roic=0.2)
    )
    plan["years"][0].update(
        salesM=60, grossMargin=0.33, cashOpexM=28, sbcM=6, daM=2.5, capexM=2.5, wcM=3
    )
    a, _ = model.project(cfg["model"], sc)
    assert a["flow"] == pytest.approx(-19.7 * 0.75)
    assert a["ebit"] == pytest.approx(-6.525)
    assert a["shield"] == 0
    assert sc["valuation"]["exitPe"] == pytest.approx(1 / 0.115)
    assert bg.resolve_scenario_eps_at_time(1, sc["growth"], 0.5, 1.5) == pytest.approx(-0.6525)
    plan["years"][-1]["cashOpexM"] = 60
    with pytest.raises(ValueError, match="recovery"):
        model.project(cfg["model"], sc)


def test_invalid_forecasts_fail_closed():
    cfg = fixture()
    sc = cfg["scenarios"][0]
    legs = sc["drivers"]["revenueBuild"]
    with pytest.raises(ValueError, match="duplicate"):
        model.equipment_sales(legs + legs)
    with pytest.raises(ValueError, match="capacity"):
        model.cpo_orders(legs[0]["inputs"] | dict(utilization=0))
    with pytest.raises(ValueError, match="equipment count"):
        model.cpo_orders(legs[0]["inputs"] | dict(shared=-1))
    with pytest.raises(ValueError, match="units or price"):
        model.equipment_sales(
            deepcopy(legs[:2]) + [dict(id="x", inputs=dict(equivalents=2, unitB=float("nan")))]
        )
    legs[0]["inputs"]["winRate"] = 1.1
    assert any(c["status"] == "FAIL" for c in verify_thesis.check_driver_reconciliation(cfg))
    with pytest.raises(ValueError, match="fade"):
        model.operating_pe(sc["drivers"]["burnIn"]["fade"] | dict(required=0.02))
    assert bg.resolve_scenario_eps_at_time(1, dict(epsCagr=0.1, interimEps=[]), 0.5, 1.5) is None


def test_dated_checkpoint_refresh_and_rollover():
    cfg = fixture()
    model.rebuild(cfg)
    base = cfg["scenarios"][0]
    base["prob"] = 0.6
    cfg["scenarios"].append(
        dict(id="bear", prob=0.4, growth=dict(epsCagr=-0.3), valuation=dict(exitPe=5))
    )
    day = date(2026, 12, 26)
    rows = scenario_checkpoints.build_checkpoints(cfg, day)
    assert [p["target_date"] for p in rows] == ["2027-09-30", "2028-09-30"]
    assert [p["modeled_value"] for p in rows] == [1.36, 2.26]
    assert all("taxed operating EPS" in p["claim"] for p in rows)
    quarters = scenario_checkpoints.build_quarterly_checkpoints(cfg, day)
    assert quarters[0]["id"] == "checkpoint:X:q3fy2027:base"
    assert quarters[0]["target_date"] == "2027-03-26"
    assert [p["modeled_value"] for p in quarters[:2]] == [1.18, 1.36]
    cfg["predictions"] = rows
    check = verify_thesis.check_checkpoint_scenario_parity
    assert check(cfg)["status"] == "PASS"
    rows[1]["modeled_value"] = 1.9
    assert check(cfg)["status"] == "WARN"
    rows[1]["modeled_value"] = 2.26
    rows[0]["resolved"] = True
    assert check(cfg)["status"] == "PASS"
    refreshed = scenario_checkpoints.build_checkpoints(cfg, date(2027, 10, 1), refresh=True)
    assert [p["modeled_value"] for p in refreshed] == [2.26]
    assert parameter_proposals._propose_horizon(cfg, dict(horizon=1.5), {})["proposed"] == 1.5
    rows[1]["id"] = "checkpoint:X:fy2030:base"
    assert check(cfg)["status"] == "WARN"
    base["growth"]["interimEps"] = []
    with pytest.raises(ValueError, match="interim EPS"):
        scenario_checkpoints.build_quarterly_checkpoints(cfg, day)
    cfg["model"]["preferences"]["fiscalEnds"].pop()
    assert check(cfg)["status"] == "FAIL"
    with pytest.raises(ValueError, match="fiscal"):
        scenario_checkpoints.build_checkpoints(cfg, day)
