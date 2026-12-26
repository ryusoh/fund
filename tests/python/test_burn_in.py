"""Executable operating and valuation bridges with self-contained inputs."""

from copy import deepcopy
from datetime import date
from typing import Any

import pytest

from scripts.analysis import belief_gap as bg
from scripts.analysis import burn_in as model
from scripts.analysis import (
    parameter_proposals,
    portfolio_kelly,
    rate_sensitivity,
    scenario_checkpoints,
    sync_configs,
    verify_thesis,
)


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
    assert sc["valuation"]["exitPe"] == pytest.approx(12.611741)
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
        + (20.92 + 22.64 * 12.611741225) / 1.105**1.5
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
    assert scenario_checkpoints.build_quarterly_checkpoints(cfg, day) == []
    cfg["model"]["burnIn"]["priorQ4EbitM"] = -1.2
    quarters = scenario_checkpoints.build_quarterly_checkpoints(cfg, day)
    assert quarters[0]["id"] == "checkpoint:X:q3fy2027:base"
    assert quarters[0]["target_date"] == "2027-03-26"
    assert [p["modeled_value"] for p in quarters[:2]] == [0.97, 1.36]
    # Prior Q4 drops out, then each subsequent quarter replaces the prior year's quarter.
    assert quarters[2]["modeled_value"] == round((17 - 6 + 28.3 / 4) * 0.8 / 10, 2)
    assert scenario_checkpoints.build_quarterly_checkpoints(cfg, date(2027, 7, 1))[0] == quarters[
        2
    ] | dict(notes="auto-proposed 2027-07-01 quarterly from scenario 'base'")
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


def test_wlbi_orders_and_equipment_sales_linkage():
    ai_inputs = dict(
        acceleratorsM=16.0,
        diesPerPkg=2.0,
        wlbiShare=0.12,
        winRate=0.6,
        hours=24,
        goodPerWafer=55.0,
        slots=9,
        utilization=0.75,
        siteBuffer=2,
        shared=0,
        prior=12,
        unitB=0.003,
    )
    assert model.wlbi_orders(ai_inputs) == 8
    assert model.wlbi_orders(ai_inputs | dict(winRate=0)) == 0
    legs = [
        dict(id="ai-wlbi-fox", inputs=deepcopy(ai_inputs)),
        dict(id="ai-wlbi-waferpak", inputs=dict(designSets=6, cardsPerCell=9, unitB=0.00015)),
        dict(id="sonoma", inputs=dict(equivalents=100, unitB=0.0003)),
    ]
    assert model.equipment_sales(legs) == pytest.approx(24.0 + 18.9 + 30.0)
    assert legs[1]["inputs"]["newCells"] == 8
    assert legs[1]["inputs"]["paidDesignSets"] == 6
    # Losing the AI WLBI socket zeros both new cells and paid design sets.
    legs[0]["inputs"]["winRate"] = 0
    assert model.equipment_sales(legs) == pytest.approx(30.0)
    assert legs[1]["inputs"]["paidDesignSets"] == 0
    # Standalone tool leg without a matching contactor leg still prices cleanly.
    assert model.equipment_sales([dict(id="ai-wlbi-fox", inputs=deepcopy(ai_inputs))]) == 24.0
    with pytest.raises(ValueError, match="fraction"):
        model.wlbi_orders(ai_inputs | dict(wlbiShare=1.5))
    with pytest.raises(ValueError, match="WLBI"):
        model.wlbi_orders(ai_inputs | dict(goodPerWafer=0))


def test_cogs_split_vesting_sbc_and_uncapped_nol_shield():
    cfg = fixture()
    opening = cfg["model"]["burnIn"]
    opening.update(uncappedShieldM=2.0, shieldM=3.0, q1SbcCashM=3.0, q1OwnerM=-6.0)
    sc = cfg["scenarios"][0]
    years = sc["drivers"]["burnIn"]["years"]
    for y in years:
        y.update(cogsSbcM=0.5, cogsDaM=1.5, sbcCashM=8.0)
    a, b = model.project(cfg["model"], sc)
    # EBIT = 90*0.5 - 20 - (5-0.5) - (3-1.5) = 19.0; tax = 3.8.
    # Uncapped uses 2.0 at 100%; capped uses min(3.0, 0.8 * (3.8 - 2.0)) = 1.44 -> total 3.44.
    assert a["ebit"] == pytest.approx(19.0)
    assert a["shield"] == pytest.approx(3.44)
    assert b["shield"] == pytest.approx(1.56)
    # Owner flow strips extra vesting SBC cash cost (sbcM - sbcCashM = -3.0) while reportedFcf adds back sbcCashM.
    assert a["reportedFcf"] - a["ownerFcf"] == pytest.approx(8.0)
    assert b["reportedFcf"] - b["ownerFcf"] == pytest.approx(8.0)
    # Fail-closed validation on invalid COGS shares and negative cash SBC.
    years[0]["cogsSbcM"] = 6.0
    with pytest.raises(ValueError, match="COGS share"):
        model.project(cfg["model"], sc)
    years[0]["cogsSbcM"] = 0.5
    years[0]["sbcCashM"] = -1.0
    with pytest.raises(ValueError, match="SBC cash"):
        model.project(cfg["model"], sc)


def test_quarterly_ttm_start_anchor_and_coupled_burn_in_rate_curve():
    cfg = fixture()
    cfg["model"]["preferences"]["overrides"]["ttmEps"] = 0.2
    cfg["market"].update(currency="USD", marketDataUpdatedAt="2026-12-25T15:00:00Z")
    cfg["risk"] = dict(volatility=0.8)
    model.rebuild(cfg)
    base = cfg["scenarios"][0]
    base["prob"] = 0.6
    bear = deepcopy(base)
    bear.update(id="bear", prob=0.4)
    bear["drivers"]["revenueBuild"][0]["inputs"]["winRate"] = 0
    bear["drivers"]["revenueBuild"][2]["inputs"]["equivalents"] = 60
    bear["drivers"]["burnIn"].update(
        remainingOnly=True,
        fade=dict(years=0, initial=0, perpetual=0, required=0.115, roic=0.2),
    )
    bear["drivers"]["burnIn"]["years"][0].update(
        salesM=20, grossMargin=0.3, cashOpexM=20, sbcM=5, daM=3, capexM=3, wcM=0
    )
    cfg["scenarios"].append(bear)
    model.rebuild(cfg)
    day = date(2026, 12, 26)
    quarters = scenario_checkpoints.build_quarterly_checkpoints(cfg, day, quarters=2)
    # Q3 FY27 interpolates from ttmEps (0.2) to FY27 (1.36) -> 0.78 instead of 1.18; Q4 stays 1.36.
    assert [p["modeled_value"] for p in quarters] == [0.78, 1.36]
    assert (
        bg.resolve_scenario_eps_at_time(1.0, base["growth"], 0.25, 1.5, start_eps=float("nan"))
        is None
    )
    assert scenario_checkpoints._finite_float(True) is None
    assert scenario_checkpoints._finite_float("bad") is None
    # Coupled rate curve shifts fade.required, burnIn.yield, and benchmark together.
    rates = dict(date="2026-12-24", cash=0.0446, ten=0.0504, twenty=0.0546)
    row = rate_sensitivity.ticker(cfg, rates, day)
    curve = row["curve"]
    assert curve["referenceTen"] == pytest.approx(0.0504)
    assert len(curve["parallel"]) == 6
    bench_span = row["benchmarkStress"][0]["fair"] - row["benchmarkStress"][-1]["fair"]
    curve_span = curve["parallel"][0]["fair"] - curve["parallel"][-1]["fair"]
    assert curve_span > bench_span * 1.5
    # Verify breakEvenBp resolves when price lies inside the ±300 bp coupled band.
    cfg_near = deepcopy(cfg)
    cfg_near["market"]["price"] = row["fundamental"]["fair"] * 1.05
    near_row = rate_sensitivity.ticker(cfg_near, rates, day)
    assert near_row["curve"]["breakEvenBp"] is not None
    assert -300 <= near_row["curve"]["breakEvenBp"] <= 0
    # Lower-bound spread violation falls back cleanly to breakEvenBp = None.
    cfg_tight = deepcopy(cfg)
    cfg_tight["scenarios"][0]["drivers"]["burnIn"]["fade"].update(perpetual=0.08, initial=0.085)
    model.rebuild(cfg_tight)
    tight_row = rate_sensitivity.ticker(cfg_tight, rates, day)
    assert tight_row["curve"]["breakEvenBp"] is None


def test_research_hold_preserves_value_and_blocks_mixed_basis_sizing():
    cfg = fixture()
    cfg["market"].update(forwardEps=4.5, price=2)
    cfg["risk"] = dict(volatility=0.4)
    cfg["model"]["preferences"]["researchHold"] = "Await collections"
    model.rebuild(cfg)
    cfg["decision_journal"] = [dict(date="2026-12-26", action="WATCH")]
    with pytest.raises(ValueError, match="Research hold"):
        portfolio_kelly._select_active_tickers({"X": cfg}, {}, ["X"])
    report = bg.analyze_ticker_gap("X", {"X": cfg}, {}, {}, snapshot_only=True)
    assert report["valuation"]["recommendedWeight"] is None
    assert report["valuation"]["researchHold"] == "Await collections"
    assert report["valuation"]["expectedCagr"] > 0.12
    assert report["kellyInversion"]["forwardEpsHalfKelly"] is None
    assert "FWD_EPS_DIVERGENCE" not in str(report["hygieneFlags"])
    assert "Await collections" in bg.format_ticker_report(report)
    assert "RESEARCH" in bg.format_portfolio_summary([report])
    assert "JOURNAL_ACTION_CONFLICT" not in str(report["hygieneFlags"])
    del cfg["model"]["preferences"]["researchHold"]
    cfg["model"]["preferences"]["overrides"].pop("epsBasis")
    current = bg.analyze_ticker_gap("X", {"X": cfg}, {}, {}, snapshot_only=True)
    assert current["valuation"]["recommendedWeight"] > 0
    assert current["kellyInversion"]["forwardEpsHalfKelly"] is not None
    assert "FWD_EPS_DIVERGENCE" in str(current["hygieneFlags"])


def test_geometric_guard_binds_below_mean_wealth_price():
    cfg = fixture()
    cfg["model"]["preferences"]["horizon"] = 4.5
    cfg["market"].update(price=13.33, netCashPerShare=0)
    cfg["scenarios"] = [
        dict(id=sid, prob=p, valuation=dict(exitPe=v), growth=dict(epsCagr=0))
        for sid, p, v in [("bull", 0.2, 56.06), ("base", 0.5, 21.45), ("bear", 0.3, 0.89)]
    ]
    report = bg.analyze_ticker_gap("X", {"X": cfg}, {}, {}, snapshot_only=True)
    v = report["valuation"]
    assert v["zone"] == "FAIR"
    assert v["bands"]["buy"] == pytest.approx(13.33, abs=0.01)
    assert v["buyBoundary"] == pytest.approx(7.54, abs=0.01)
    assert "BUY boundary $7.54" in bg.format_ticker_report(report)


def test_fleet_carries_capacity_and_prices_initial_and_repeat_kits_once():
    cfg = fixture()
    sc = cfg["scenarios"][0]
    drivers = sc["drivers"]
    legs = drivers["revenueBuild"]
    legs[0]["inputs"]["winRate"] = 0
    ai = dict(
        acceleratorsM=0.05,
        diesPerPkg=1,
        wlbiShare=0.4,
        winRate=0,
        utilization=0.75,
        slots=9,
        goodPerWafer=50,
        hours=24,
        siteBuffer=0,
        shared=0,
        prior=0,
        unitB=0.003,
    )
    legs[2:] = [dict(id="ai-wlbi-fox", inputs=ai)] + [
        dict(id=k, inputs=dict(equivalents=q, unitB=0.001))
        for k, q in [
            ("photonics-fox", 1),
            ("memory-wlbi", 1),
            ("power-wlbi", 1),
            ("sonoma", 0),
            ("service", 20),
            ("contactors", 0),
        ]
    ]
    plan = drivers["burnIn"]
    fleet = plan["fleet"] = dict(
        openingTools=10,
        sites=10,
        utilization=0.5,
        hours=43.8,
        packageOnly=0.6,
        dual=0.4,
        winRate=0.5,
        packageKits=1,
        foxKits=9,
        powerKits=18,
        packageWear=1,
        packageDesign=2,
        waferWear=3,
        waferDesign=4,
    )
    plan["years"][0].update(devicesM=0.04, retired=0, otherSalesM=69)
    plan["years"][-1]["retired"] = 0
    path = model.project(cfg["model"], sc)
    # 1,000 tests per tool. Need 20 then 25. Buy 10 then 5. 46 kits independent of new Sonoma.
    assert plan["years"][0]["salesM"] == 89
    assert drivers["derivedRevenueB"] == 0.079
    assert legs[-1]["inputs"]["equivalents"] == 51
    plan["years"][-1]["retired"] = 3
    assert model.project(cfg["model"], sc)[-1]["cash"] > path[-1]["cash"]
    assert drivers["derivedRevenueB"] == 0.085
    fleet.update(dual=0, openingTools=20)
    model.project(cfg["model"], sc)
    assert drivers["derivedRevenueB"] == 0.069
    assert legs[6]["inputs"]["equivalents"] == 0
    for bad in (
        dict(utilization=0),
        dict(winRate=1.1),
        dict(dual=0.9),
        dict(packageKits=-1),
        dict(openingTools=-1),
    ):
        with pytest.raises(ValueError):
            model.fleet_sales(plan | dict(fleet=fleet | bad), legs)
    plan["years"][0]["devicesM"] = -1
    with pytest.raises(ValueError, match="demand"):
        model.fleet_sales(plan, legs)


def test_gaap_gross_profit_to_ebit_charges_allocated_expenses_once():
    cfg = fixture()
    sc = cfg["scenarios"][0]
    year = sc["drivers"]["burnIn"]["years"][0]
    year.update(
        salesM=33.007,
        grossMargin=15.663 / 33.007,
        cashOpexM=9.616 - 1.709 - 0.507,
        sbcM=1.88,
        daM=0.707,
        cogsSbcM=0.171,
        cogsDaM=0.2,
    )
    row = model.project(cfg["model"], sc)[0]
    assert row["ebit"] == pytest.approx(6.047)
    assert row["reportedFcf"] - row["ownerFcf"] == pytest.approx(1.88)
    year.update(sbcM=0, daM=0, cogsSbcM=0, cogsDaM=0, cashOpexM=9.616)
    other = model.project(cfg["model"], sc)[0]
    assert row["ownerFcf"] - other["ownerFcf"] == pytest.approx(0.707)


def test_stresses_preserve_the_reference_and_rebuild_both_prices():
    from scripts.analysis import burn_in_stress as stress

    cfg = fixture()
    cfg["model"]["preferences"].update(benchmark={"value": 0.065}, targetCagr=0.12)
    cfg["market"]["consensus"] = {"fy1": {"revAvg": 150e6}}
    base = cfg["scenarios"][0]
    base["prob"] = 0.5
    base["drivers"]["burnIn"]["fade"]["required"] = 0.115
    legs = base["drivers"]["revenueBuild"]
    legs[2]["id"] = "sonoma"
    legs.append(dict(id="contactors", inputs=dict(equivalents=10, unitB=0.001)))
    cfg["scenarios"].extend(
        [deepcopy(base) | dict(id="bull", prob=0.2), deepcopy(base) | dict(id="bear", prob=0.3)]
    )
    frozen = deepcopy(cfg)
    prices = stress.sensitivities(cfg)
    assert cfg == frozen
    assert prices["Both -25%"][0] < prices["Sonoma -25%"][0] < prices["Reference"][0]
    assert prices["No dedicated CPO"][1] < prices["Reference"][1]
    assert prices["Half of bear weight to delay"][0] < prices["Reference"][0]
    assert prices["No cuts in downturn"] == prices["Reference"]
    assert prices["FY28 consensus then 20%"][0] > prices["Reference"][0]
    assert prices["Both +25%"][0] > prices["Reference"][0]
    assert prices["Gross margin -3 points"][0] < prices["Reference"][0]
    assert prices["Exit required return 9.0%"][0] > prices["Reference"][0]
    assert prices["Exit required return 11.0%"][0] < prices["Exit required return 9.0%"][0]
    assert prices["Prior EPS with exit cash"][0] < prices["Reference"][0]
    assert all(guard <= mean for mean, guard in prices.values())
    base["prob"] = 0.6
    with pytest.raises(ValueError, match="weighted"):
        stress.sensitivities(cfg)


def test_refresh_checks_physical_drivers_without_mutating_stale_inputs():
    from scripts.analysis import valuation_refresh

    cfg = fixture()
    cfg["refresh"] = dict(issues=[])
    cfg["scenarios"][0]["drivers"]["asOf"] = "2026-12-26"
    model.rebuild(cfg)
    valuation_refresh._review_drivers(cfg, date(2026, 12, 26))
    assert cfg["refresh"]["issues"] == []
    cfg["scenarios"][0]["drivers"]["burnIn"]["years"][1]["wcM"] += 5
    valuation_refresh._review_drivers(cfg, date(2026, 12, 26))
    assert cfg["refresh"]["drivers"]["base"]["aligned"] is False
    assert "require review" in cfg["refresh"]["issues"][0]
    assert model.rebuild(cfg)


def _opportunity_fixture() -> dict[str, Any]:
    cfg = fixture()
    cfg["model"]["preferences"].update(benchmark={"value": 0.065}, targetCagr=0.12)
    cfg["market"]["consensus"] = {"fy1": {"revAvg": 150e6}}
    base = cfg["scenarios"][0]
    base["prob"] = 0.5
    drivers = base["drivers"]
    plan = drivers["burnIn"]
    plan["fade"]["roic"] = 0.4
    plan["fleet"] = dict(
        openingTools=0,
        sites=10,
        utilization=0.5,
        hours=43.8,
        packageOnly=0.45,
        dual=0.05,
        winRate=0.5,
        packageKits=1,
        foxKits=9,
        powerKits=18,
        packageWear=1,
        packageDesign=2,
        waferWear=3,
        waferDesign=4,
    )
    plan["years"][0].update(devicesM=0.05, retired=0, otherSalesM=100)
    plan["years"][-1]["retired"] = 0
    tools = dict(
        acceleratorsM=0.1,
        diesPerPkg=1,
        wlbiShare=0.2,
        winRate=0.5,
        utilization=0.5,
        slots=1,
        goodPerWafer=10,
        hours=43.8,
        siteBuffer=2,
        shared=0,
        prior=6,
        unitB=0.003,
    )
    drivers["revenueBuild"] = [
        dict(id="ai-wlbi-fox", inputs=tools),
        dict(id="ai-wlbi-waferpak", inputs=dict(designSets=3, cardsPerCell=1, unitB=0.0002)),
    ] + [
        dict(id=k, inputs=dict(equivalents=q, unitB=0.001))
        for k, q in [
            ("photonics-fox", 1),
            ("memory-wlbi", 1),
            ("power-wlbi", 1),
            ("sonoma", 0),
            ("service", 50),
            ("contactors", 0),
        ]
    ]
    # Add an earlier year so the FY28 bridge has a separate non-package budget.
    plan["years"].insert(0, plan["years"][0] | dict(devicesM=0.01))
    cfg["model"]["preferences"].update(
        horizon=2.5, fiscalEnds=["2027-06-25", "2028-06-30", "2029-06-29"]
    )
    model.project(cfg["model"], base)
    high = deepcopy(base) | dict(id="bull", prob=0.2)
    high["drivers"]["sharesM"] = 5
    cfg["scenarios"].extend([high, deepcopy(base) | dict(id="bear", prob=0.3)])
    return cfg


def test_delivery_timing_moves_whole_packages_and_reverses_working_capital():
    from scripts.analysis import burn_in_stress as stress

    cfg = _opportunity_fixture()
    cfg["model"]["preferences"].update(
        horizon=4.5, fiscalEnds=[f"{y}-06-25" for y in range(2027, 2032)]
    )
    for scenario in cfg["scenarios"]:
        years = scenario["drivers"]["burnIn"]["years"]
        years[2:2] = [years[1] | dict(devicesM=v) for v in (0.07, 0.09)]
    opening = cfg["model"]["burnIn"]
    drivers = stress._project_states(cfg)[0]["base"]["drivers"]
    baseline = drivers["burnIn"]["years"][1]["salesM"]
    cfg["market"]["consensus"]["fy1"]["revAvg"] = (baseline + 4.3) * 1e6
    saved = deepcopy(drivers)
    unchanged = stress.delivery_timing(opening, drivers, baseline)
    moved = stress.delivery_timing(opening, drivers, baseline + 4.3)
    assert moved["units"] == 2  # $1M system plus $1M first fill
    assert moved["sales"] == pytest.approx(
        [sales + delta for sales, delta in zip(unchanged["sales"], (0, 4, -4, 0), strict=True)]
    )
    assert moved["eps"] == pytest.approx(
        [eps + delta for eps, delta in zip(unchanged["eps"], (0, 0.096, -0.096, 0, 0), strict=True)]
    )
    # At zero yield, only timing changes. Working capital and capex fully reverse.
    no_interest = dict(opening, **{"yield": 0.0})
    flat = stress.delivery_timing(no_interest, drivers, baseline)
    shifted = stress.delivery_timing(no_interest, drivers, baseline + 4.3)
    assert shifted["terminal"] == pytest.approx(flat["terminal"])
    assert shifted["ownerFcf"][1] < flat["ownerFcf"][1]
    assert shifted["ownerFcf"][3] == pytest.approx(flat["ownerFcf"][3] - 1.6)
    assert drivers == saved
    assert "FY28 timing only" in stress.sensitivities(cfg)
    with pytest.raises(ValueError, match="insufficient"):
        stress.delivery_timing(opening, drivers, baseline + 80)
    with pytest.raises(ValueError, match="invalid delivery"):
        stress.delivery_timing(opening, drivers, float("nan"))
    with pytest.raises(ValueError, match="funding gap"):
        stress.delivery_timing(dict(opening, cashM=-500), drivers, baseline)


def test_preinstalled_tools_move_sales_earlier_and_can_earn_refresh_orders():
    from scripts.analysis import burn_in_stress as stress

    cfg = _opportunity_fixture()
    drivers = cfg["scenarios"][0]["drivers"]
    opening = cfg["model"]["burnIn"]
    saved = deepcopy(cfg)
    # 1,000 dies per tool-year and 10,000 screened dies. Hold two spare cells.
    original = stress.production_case(opening, drivers, 43.8)
    early = stress.production_case(opening, drivers, 87.6)
    late = stress.production_case(opening, drivers, 87.6, late=True)
    assert original["orders"] == 6
    assert original["sales"] == pytest.approx(drivers["derivedRevenueB"] * 1000)
    assert original["terminal"] == pytest.approx(
        stress._terminal(opening, drivers, original["sales"])
    )
    assert early["prior"] == 10 and early["orders"] == 12 and early["refresh"] == 5
    assert late["prior"] == 6 and late["orders"] == 16 and late["refresh"] == 3
    assert early["priorSales"] - late["priorSales"] == pytest.approx(4 * 3.2)
    assert late["sales"] - early["sales"] == pytest.approx(4 * 3.2 - 2 * 0.2)
    # Same wafer load via adoption. Losing package-only work also removes its first fills.
    assert early == stress.production_case(opening, drivers, 43.8, adoption=2)
    displaced = stress.production_case(opening, drivers, 43.8, adoption=2, substitute=True)
    assert early["orders"] == displaced["orders"]
    assert early["priorSales"] - displaced["priorSales"] == pytest.approx(5 * 2)
    assert early["sales"] - displaced["sales"] == pytest.approx(5 * 2)
    assert displaced["terminal"] < early["terminal"] < late["terminal"]
    # Half of tests at half the parallelism takes 50% more tool time from year two.
    hot = stress.production_case(opening, drivers, 43.8, positions=5)
    assert hot["rampSales"] - original["rampSales"] == pytest.approx((19 - 13) * 2)
    assert hot["packageOrders"] == 38 - 19
    assert hot["orders"] == original["orders"]
    assert stress.production_case(opening, drivers, 43.8, positions=5, mix=0) == original
    with pytest.raises(ValueError, match="positions"):
        stress.production_case(opening, drivers, 43.8, positions=0)
    assert stress.overlap_sales(drivers, 2, 1) == pytest.approx(100 + 24 * 2 + 3.2)
    assert stress.customer_cost(drivers, 43.8) == pytest.approx(
        10 + (3200 * 0.1 / (1 - 1.1**-5) + 100)
    )
    assert cfg == saved
    for kwargs in (dict(adoption=0), dict(adoption=3), dict(adoption=4, substitute=True)):
        with pytest.raises(ValueError):
            stress.production_case(opening, drivers, 43.8, **kwargs)
    with pytest.raises(ValueError):
        stress.production_case(opening, drivers, 0)


def test_bull_weight_solves_both_price_tests_and_reports_impossibility():
    from scripts.analysis import burn_in_stress as stress

    cfg = _opportunity_fixture()
    prefs = cfg["model"]["preferences"]
    values = dict(bull=120.0, base=35.0, bear=2.0)
    for loss in (0, 0.10):
        weight = stress.required_bull_weight(prefs, values, 50, loss)
        _, guard = stress._prices(
            prefs, values, dict(bull=weight, base=1 - loss - weight, bear=loss)
        )
        assert guard == pytest.approx(50)
    assert stress.required_bull_weight(prefs, values, 50, 0.8) == float("inf")


def test_opportunity_report_is_read_only(monkeypatch, capsys):
    from scripts.analysis import burn_in_stress as stress

    cfg = _opportunity_fixture()
    saved = deepcopy(cfg)
    monkeypatch.setattr(stress, "load_config", lambda ticker: cfg)
    stress.main()
    report = capsys.readouterr().out
    assert "FY28 Sonoma" in report and "2x, 36h, substitution" in report
    assert "minimum bull weight" in report
    assert cfg == saved


def _cpo_fixture() -> dict[str, Any]:
    cfg = fixture()
    cfg["model"]["preferences"].update(
        benchmark={"value": 0.065},
        targetCagr=0.12,
        horizon=4.5,
        fiscalEnds=[f"{y}-06-25" for y in range(2027, 2032)],
    )
    bull = cfg["scenarios"][0]
    bull.update(id="bull", prob=0.2)
    years = bull["drivers"]["burnIn"]["years"]
    years[:1] = [deepcopy(years[0]) for _ in range(4)]
    base = deepcopy(bull) | dict(id="base", prob=0.5)
    tools, cards = base["drivers"]["revenueBuild"][:2]
    tools["inputs"].update(integrated=0.05, hours=24, winRate=0.5, siteBuffer=0)
    cards["inputs"]["designSets"] = 0
    bear = deepcopy(base) | dict(id="bear", prob=0.3)
    bear["drivers"]["revenueBuild"][0]["inputs"]["winRate"] = 0
    cfg["scenarios"] = [base, bull, bear]
    return cfg


def test_cpo_market_prices_net_additions_before_customer_share():
    from scripts.analysis import cpo_burn_in as cpo

    tools, cards = [
        leg["inputs"] for leg in fixture()["scenarios"][0]["drivers"]["revenueBuild"][:2]
    ]
    central = cpo.industry_spend(cpo.Market(), tools, cards)
    assert [r.year for r in central] == list(range(2027, 2032))
    assert central[-2].ends_m == pytest.approx(25)
    assert central[-1].ends_m == pytest.approx(25 * 38 / 21)
    assert [r.total_m for r in central] == pytest.approx(
        [1.95024, 5.34265, 11.56965, 20.98479, 32.27242], abs=1e-5
    )
    # Cost of the FY31/32 average required fleet less the half FY27 opening fleet.
    end_external = (28 * 0.90 + 48 * 0.875) * 0.5
    channels_m = (end_external - 0.25) * 25 / 21 * 2 * 0.9 * 24 / 6570
    assert sum(r.external_m for r in central) == pytest.approx(channels_m * 250)
    assert sum(r.wafer_m for r in central) == pytest.approx(6.855556, abs=1e-5)
    assert (
        cpo.industry_spend(cpo.Market(net_els_share=0.1), tools | dict(winRate=0), cards) == central
    )
    assert all(r.wafer_m == 0 for r in cpo.industry_spend(cpo.Market(integrated=0), tools, cards))
    for bad in (
        dict(ends_2030_m=-1),
        dict(net_els_share=1.1),
        dict(extra_pic_share=-0.1),
        dict(wafer_hours=0),
        dict(channel_usd=float("nan")),
    ):
        with pytest.raises(ValueError):
            cpo.Market(**bad)
    with pytest.raises(ValueError, match="utilization"):
        cpo.industry_spend(cpo.Market(), tools | dict(utilization=0), cards)


def test_cpo_expansion_uses_prior_cells_first_fills_and_one_design_set():
    from scripts.analysis import cpo_burn_in as cpo

    tools, cards = [
        leg["inputs"] for leg in fixture()["scenarios"][0]["drivers"]["revenueBuild"][:2]
    ]
    rows = cpo.aehr_orders(cpo.CASES["High intensity"], tools, cards)
    assert [r.new_cells for r in rows] == [0, 2, 2, 6, 10]
    assert [r.wafer_m for r in rows] == pytest.approx([0, 8.7, 7.8, 23.4, 39])
    assert sum(r.wafer_m for r in rows) == pytest.approx(20 * 3.9 + 0.9)
    assert all(r.external_m == 0 for r in rows)
    assert all(r.total_m == 0 for r in cpo.aehr_orders(cpo.Market(), tools | dict(shared=4), cards))
    assert all(r.total_m == 0 for r in cpo.aehr_orders(cpo.Market(), tools | dict(prior=4), cards))
    net = cpo.aehr_orders(cpo.Market(net_els_share=0.1), tools, cards)
    assert net[0].external_m == pytest.approx(0.5 * 25 / 21 * 2 * 0.9 * 24 / 6570 * 250 * 0.1 * 0.5)
    assert net[-1].external_m == pytest.approx(1.972603, abs=1e-6)
    assert net[-1].wafer_m == 16.5


def test_cpo_valuation_replaces_dedicated_revenue_and_preserves_other_sales(capsys):
    from scripts.analysis import burn_in_stress as stress

    cfg = _cpo_fixture()
    saved = deepcopy(cfg)
    results = stress.cpo_scenarios(cfg)
    central = results["Central"]
    for label, total in (
        ("800G ports", 36.06),
        ("Central", 72.12),
        ("3.2T ports", 144.24),
        ("Broader PIC screening", 132.29),
        ("High intensity", 199.31),
    ):
        assert results[label]["tamM"] == pytest.approx(total, abs=0.005)
    assert results["ELS channel $500"]["terminal"] == central["terminal"]
    assert results["10% net ELS win"]["tamM"] == central["tamM"]
    assert results["10% net ELS win"]["hurdle"] > central["hurdle"]
    assert results["High intensity"]["guarded"] > central["guarded"]
    assert all(r["terminal"]["bear"] == central["terminal"]["bear"] for r in results.values())
    # Only one more $3.9M cell bundle than the three already modeled in bull.
    bull = deepcopy(cfg["scenarios"][1])
    model.project(cfg["model"], bull)
    d = bull["drivers"]
    reference = stress._terminal(cfg["model"]["burnIn"], d, 112.6)
    extra_profit = 3.9 * 0.30 * 0.8
    extra_value = extra_profit * (1 + bull["valuation"]["exitPe"]) - 3.9 * (0.40 + 0.05)
    assert central["terminal"]["bull"] == pytest.approx(reference + extra_value / 10)
    assert central["orders"]["base"][-1].total_m == 0
    assert central["benchmark"] == pytest.approx(central["hurdle"] * (1.12 / 1.065) ** 4.5)
    stress._print_cpo(cfg)
    report = capsys.readouterr().out
    assert "CY2031" in report and "High intensity" in report and "72.12" in report
    assert cfg == saved
    cfg["model"]["preferences"]["fiscalEnds"][-1] = "2032-06-25"
    with pytest.raises(ValueError, match="FY27-31"):
        stress.cpo_scenarios(cfg)


def test_operating_pe_starts_year_one_at_initial_growth():
    # n=1: year 1 grows at initial (10%), year 2+ at perpetual (4%) with 10% CoE and 40% ROIC.
    fade = dict(years=1, initial=0.10, perpetual=0.04, required=0.10, roic=0.40)
    y1 = (1.10 / 1.10) * (1 - 0.10 / 0.40)
    terminal = (1.10 / 1.10) * (1.04 * (1 - 0.04 / 0.40) / (0.10 - 0.04))
    assert model.operating_pe(fade) == pytest.approx(y1 + terminal)
    # Constant growth (initial == perpetual) collapses to Gordon growth regardless of n.
    flat = dict(years=6, initial=0.04, perpetual=0.04, required=0.10, roic=0.40)
    assert model.operating_pe(flat) == pytest.approx(1.04 * (1 - 0.04 / 0.40) / 0.06)


def test_loss_year_interest_offset_83h_tax_benefit_and_liquidation_floor():
    from scripts.analysis import burn_in_stress as stress

    # 1. Operating losses shield interest income from cash tax (full and partial offsets).
    cfg = fixture()
    opening = cfg["model"]["burnIn"]
    opening.update(**{"yield": 0.04, "tax": 0.25, "shieldM": 0.0})
    sc = cfg["scenarios"][0]
    plan = sc["drivers"]["burnIn"]
    plan.update(
        remainingOnly=True,
        reserveM=10,
        impairmentM=0,
        nwcRecoveryM=25,
        fade=dict(years=0, initial=0.0, perpetual=0.0, required=0.10, roic=0.20),
    )
    # FY1 run-rate EBIT = 60*0.3 - 28 - 4 - 2 = -16 -> Q2-Q4 EBIT = -12 fully offsets $3M pre-tax interest.
    plan["years"][0].update(
        salesM=60, grossMargin=0.3, cashOpexM=28, sbcM=4, daM=2, capexM=2, wcM=0
    )
    # FY2 EBIT = 112.6*0.20 - 20 - 3 - 1 = -1.48 partially offsets FY2 pre-tax interest (~$3.56M).
    plan["years"][1].update(grossMargin=0.2, cashOpexM=20, sbcM=3, daM=1, capexM=1, wcM=0)
    a, b = model.cash_path(opening, plan, 112.6)
    assert a["interest"] == pytest.approx(100 * 0.04 * 0.75)
    pre_int_2 = a["cash"] * 0.04
    assert b["ebit"] < 0 and abs(b["ebit"]) < pre_int_2
    assert b["interest"] == pytest.approx(pre_int_2 - (pre_int_2 + b["ebit"]) * 0.25)

    # 2. Liquidation floor binds in both exit_valuation() and burn_in_stress._terminal() when EBIT <= 0.
    pe, non_op, eq = model.exit_valuation(b, plan)
    assert pe == pytest.approx(10.0)
    assert eq == pytest.approx(b["cash"] + 25.0)
    assert non_op == pytest.approx(eq)
    assert stress._terminal(opening, sc["drivers"], 112.6) == pytest.approx(eq / 10)

    # When going-concern exceeds liquidation, going-concern controls.
    plan["years"][1].update(grossMargin=0.5, cashOpexM=10, sbcM=3, daM=1, capexM=1, wcM=0)
    model.project(cfg["model"], sc)
    _, b_pos = model.cash_path(opening, plan, 112.6)
    assert sc["valuation"]["exitCashPerShare"] == pytest.approx((b_pos["cash"] - 10) / 10)

    # Low positive EBIT where going-concern < liquidation lifts exitCashPerShare to hit floor exactly.
    plan["years"][1].update(grossMargin=0.23, cashOpexM=20, sbcM=3, daM=1, capexM=1, wcM=0)
    _, b_low = model.project(cfg["model"], sc)
    assert b_low["nopat"] > 0
    expected_floor = (b_low["cash"] + 25.0) / 10
    assert (
        sc["drivers"]["derivedEps"] * sc["valuation"]["exitPe"]
        + sc["valuation"]["exitCashPerShare"]
    ) == pytest.approx(expected_floor)

    # 3. IRC 83(h) cash tax benefit on excess vesting spread above GAAP SBC.
    cfg2 = fixture()
    cfg2["model"]["burnIn"].update(tax=0.25, shieldM=0.0, sbcExcessDeductible=0.70)
    sc2 = cfg2["scenarios"][0]
    for yr in sc2["drivers"]["burnIn"]["years"]:
        yr["sbcCashM"] = 9.0  # $4M spread over $5M GAAP SBC -> 4 * 0.25 * 0.70 = $0.70M benefit
    r1, r2 = model.project(cfg2["model"], sc2)
    assert r1["sbcTaxBenefit"] == pytest.approx(0.70)
    assert r2["sbcTaxBenefit"] == pytest.approx(0.70)

    # Fail-closed validation on invalid sbcExcessDeductible and nwcRecoveryM.
    cfg2["model"]["burnIn"]["sbcExcessDeductible"] = 1.2
    with pytest.raises(ValueError, match="SBC excess tax"):
        model.project(cfg2["model"], sc2)
    cfg2["model"]["burnIn"]["sbcExcessDeductible"] = 0.7
    sc2["drivers"]["burnIn"]["nwcRecoveryM"] = -5.0
    with pytest.raises(ValueError, match="liquidation NWC"):
        model.project(cfg2["model"], sc2)
