"""Cash, monotonicity and valuation reconciliations for the December 2026 GOOG forecast."""

from dataclasses import replace

import pytest

from scripts.analysis import goog_cash_flows as model
from scripts.analysis import sync_configs


def test_commissioning_shell_reuse_and_legacy_da():
    for vintage in (model.Vintage(0, 1, 0, 1, 0), model.Vintage(0, 0, 1, 1, 0)):
        charges = [
            model.depreciation((vintage,) + (model.Vintage(0, 0, 0, 0, 0),) * i) for i in range(22)
        ]
        assert sum(charges) == pytest.approx(1.0)
    # Note 7 YE25 Net PP&E is $246.60B; FY26 ($32B) + FY27-33 legacy D&A leaves $67.6B NBV.
    assert 246.597 - (32.0 + sum(model.LEGACY_DA)) == pytest.approx(67.597)
    # Hosted server cost tracks external TPU pod COGS (55% of $28->22B, +15% host) + $14B shell.
    assert model.server_cost_per_gw(0) == pytest.approx(28 * 0.55 * 1.15)
    assert model.greenfield_cost_per_gw(0) == pytest.approx(28 * 0.55 * 1.15 + 14.0)
    assert model.greenfield_cost_per_gw(6) < model.greenfield_cost_per_gw(0)
    # Shell reuse on FY32/FY33 retirements lowers AI capex below greenfield-only replacement.
    hosted = model.PATHS[0]
    assets = model.vintages(hosted)
    greenfield_cost_fy33 = assets[6].gw * model.greenfield_cost_per_gw(5)
    assert assets[6].ai_capex < greenfield_cost_fy33
    assert model.capacity(assets, 0) == pytest.approx(1.05 + 1.82 / 2 + 0.37)
    for path in model.PATHS:
        for asset in model.vintages(path)[1:]:
            assert asset.servers + asset.buildings == pytest.approx(
                asset.ai_capex + asset.non_ai_capex
            )
    # In Erosion FY31 (0.45 GW <= 1.05 GW retiring), full shell reuse adds zero new AI buildings.
    bear = model.PATHS[-1]
    refresh = model.vintages(bear)[5]
    assert refresh.buildings == pytest.approx(0.35 * bear.non_ai_capex[4])
    assert refresh.servers == pytest.approx(
        bear.ai_gw_adds[4] * model.server_cost_per_gw(4) + 0.65 * bear.non_ai_capex[4]
    )


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_repricing_does_not_change_cost_or_demand(path):
    neutral = replace(path, price_factor=1.0)
    for i in range(7):
        row = model.operating(path, i)
        assert row == pytest.approx(model.operating(neutral, i, price=path.price_factor))
        cheaper = model.operating(replace(path, price_factor=path.price_factor - 0.05), i)
        assert cheaper["paid"] == row["paid"]
        assert cheaper["ebit"] - row["ebit"] == pytest.approx(cheaper["ai"] - row["ai"])
        assert model.operating(path, i, hours=0.5)["paid"] <= 0.85 + 1e-12


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_monotonicity_in_tpu_cost_server_life_margin_yield_and_wacc(path):
    """Cheaper TPUs, longer lives, higher margins, slower decay and lower WACC must raise value."""
    base_rows = model.forecast(path)
    base_exit = model.exit_components(path, base_rows)["price"]
    base_dcf = model.direct_operating_dcf(path, base_rows)

    cheap_rows = model.forecast(path, cost_ratio=0.45)
    assert model.exit_components(path, cheap_rows)["price"] > base_exit
    assert model.direct_operating_dcf(path, cheap_rows) > base_dcf

    short_rows = model.forecast(path, server_life=4)
    assert model.exit_components(path, short_rows)["price"] < base_exit
    assert model.direct_operating_dcf(path, short_rows) < base_dcf

    hi_gm_rows = model.forecast(path, product_margin=0.55)
    assert model.exit_components(path, hi_gm_rows)["price"] > base_exit

    fast_decay = (4.25, 3.91, 3.60, 3.31, 3.04, 2.80, 2.58)
    decay_rows = model.forecast(path, yield_series=fast_decay)
    assert model.exit_components(path, decay_rows)["price"] < base_exit

    hi_wacc_rows = model.forecast(path, wacc=model.WACC + 0.01)
    assert model.exit_components(path, hi_wacc_rows, wacc=model.WACC + 0.01)["price"] < base_exit
    assert (
        model.direct_operating_dcf(
            path, base_rows, discount_rate=model.path_wacc(path.state, model.WACC + 0.01)
        )
        < base_dcf
    )


def test_committed_spend_delay_and_loss_limits():
    stresses = [model.spending_stress(n) for n in range(4)]
    assert [s["price"] for s in stresses] == pytest.approx([124.00, 108.64, 97.29, 87.52], abs=0.01)
    assert model.PATHS[-1].ai_gw_adds[:1] == model.PATHS[2].ai_gw_adds[:1]
    # The committed Build budget predates the traffic-dependent expansion.
    assert model.EROSION.non_ai_capex[:1] == model.PRIOR_PATHS[2].non_ai_capex[:1]
    traffic = model.BUILD.search.incremental_volume_sales[0]
    assert model.BUILD.non_ai_capex[0] == pytest.approx(
        model.EROSION.non_ai_capex[0] + 0.15 * traffic
    )
    assert traffic > 0
    for s in stresses:
        assert s["budget"] * (1 - s["price"] / 289.20) == pytest.approx(0.10)
        assert s["tolerance"] * s["loss"] == pytest.approx(0.12)
    with pytest.raises(ValueError):
        model.delayed_spend(8)


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_hardware_inventory_never_enters_hosted_capacity(path):
    original = model.forecast(path)
    more = replace(
        path, delivered=(*path.delivered[:4], path.delivered[4] + 1, *path.delivered[5:])
    )
    changed = model.forecast(more)
    assert changed[3]["wc"] - original[3]["wc"] == pytest.approx(24 * 0.55 * 45 / 365)
    assert changed[4]["ebit"] - original[4]["ebit"] == pytest.approx(24 * (0.45 - 0.08))
    assert changed[4]["product_wc"] - original[4]["product_wc"] == pytest.approx(24 * 45 / 365)
    for a, b in zip(original, changed, strict=True):
        assert a["da"] == b["da"]
        assert a["ai"] == b["ai"]
        assert a["capex"] == b["capex"]
    cheap = model.forecast(path, product_margin=0.28)
    assert cheap[4]["ebit"] == pytest.approx(original[4]["ebit"] - 0.17 * original[4]["systems"])
    assert cheap[4]["product_wc"] > original[4]["product_wc"]


def test_distinguish_hosted_hours_from_hardware_and_macro_weights():
    weights = dict.fromkeys(("hosted", "systems", "sales"), 0.0)
    by_state = dict.fromkeys(("bull", "base", "bear"), 0.0)
    for path in model.PATHS:
        by_state[path.state] += path.weight
        tests = model.checkpoints(model.forecast(path)[0])
        for key, passes in tests.items():
            if passes:
                weights[key] += path.weight
    assert by_state == pytest.approx(dict(bull=0.20, base=0.58, bear=0.22))
    assert weights == pytest.approx(dict(hosted=0.12, systems=0.08, sales=0.12))
    hosted, systems = model.PATHS[:2]
    assert model.checkpoints(model.forecast(hosted)[0]) == dict(
        hosted=True, systems=False, sales=True
    )
    stress = model.forecast(systems, price=0.9, hours=-0.10)[0]
    assert model.checkpoints(stress) == dict(hosted=False, systems=True, sales=False)
    assert stress["ai"] + stress["systems"] + stress["other"] > 200.0


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_funding_bridge_debt_obba_float_and_buyback_pricing(path):
    cash, shares = model.NET_CASH, model.SHARES
    rows = model.forecast(path)
    # OBBBA bonus depreciation generates a positive float during FY27-28 ramp.
    assert rows[0]["deferred_tax"] > 0
    for i, r in enumerate(rows):
        assert r["fcf"] == pytest.approx(
            r["income"] + r["da"] + r["deferred_tax"] + path.awards[i] - r["capex"] - r["wc"]
        )
        cash += (
            r["fcf"]
            - path.awards[i]
            - r["dividend"] * shares
            - path.guarantee_calls[i]
            + r["stake_sale"]
            + r["issue"]
            - r["buyback"]
        )
        shares += (r["issue"] / r["issue_price"] if r["issue"] else 0.0) - (
            r["buyback"] / r["buyback_price"] if r["buyback"] else 0.0
        )
        assert r["cash"] == pytest.approx(cash)
        assert r["shares"] == pytest.approx(shares)
        assert cash + r["gross_debt"] >= 35.0 - 1e-8
        assert -cash <= r["ebit"] + r["da"] + 1e-8
        assert not (r["issue"] and r["buyback"])
    # Restraint pricing uses self-consistent discounted intrinsic value rather than a fixed $250.
    if path.name == "Restraint":
        assert rows[3]["buyback"] > 0
        priced_r = model.exit_components(path, rows)["price"]
        assert rows[3]["buyback_price"] == pytest.approx(priced_r / (1 + model.WACC))
    # Erosion reverses its deferred tax float when server CapEx falls below server D&A.
    if path.state == "bear":
        assert rows[4]["deferred_tax"] < 0
    priced = model.exit_components(path, rows)
    stripped = model.exit_components(path, rows, stakes_scale=0.0)
    assert priced["price"] - stripped["price"] == pytest.approx(
        model.stakes_fy31_value(path.state, rows[4]["stake_liq_used"]) / rows[4]["shares"]
    )
    assert priced["price"] == pytest.approx(
        sum(priced[key] for key in ("explicit", "residual", "liquidity", "stakes", "waymo"))
    )


def test_financing_hierarchy_sells_stakes_before_distressed_equity():
    bear = model.PATHS[-1]
    # Moderate Bear shock with zero bridge debt: liquid public stakes absorb shortfall first.
    moderate = replace(bear, guarantee_calls=(0.0, 50.0, 50.0, 0.0, 0.0, 0.0, 0.0))
    rows_mod = model.forecast(moderate, max_net_debt_ebitda=0.0)
    assert sum(r["stake_sale"] for r in rows_mod[:5]) > 0
    assert sum(r["issue"] for r in rows_mod[:5]) == pytest.approx(0.0)
    assert rows_mod[0]["dividend"] == 0.0
    # Disabling stake sales forces self-consistent equity issuance with zero phantom subsidy.
    rows_eq = model.forecast(moderate, max_net_debt_ebitda=0.0, allow_stake_sale=False)
    comp_eq = model.exit_components(moderate, rows_eq)
    bear_rate = model.path_wacc("bear")
    issued = [
        (i, r["issue"], r["issue_price"]) for i, r in enumerate(rows_eq[:5]) if r["issue"] > 0
    ]
    assert issued
    for idx, _, issue_px in issued:
        expected_px = 0.95 * comp_eq["price"] / (1 + bear_rate) ** (4 - idx)
        assert issue_px == pytest.approx(expected_px, rel=1e-4)
        assert issue_px < comp_eq["price"]


def test_falling_ebitda_and_insolvent_stress_raises():
    bear = model.PATHS[-1]
    severe = replace(bear, guarantee_calls=(0.0, 210.0, 210.0, 0.0, 0.0, 0.0, 0.0))
    rows = model.forecast(severe, allow_stake_sale=False)
    exit_price = model.exit_components(severe, rows)["price"]
    bear_rate = model.path_wacc("bear")
    assert rows[2]["issue"] > 0
    assert rows[2]["issue_price"] == pytest.approx(0.95 * exit_price / (1 + bear_rate) ** 2)
    insolvent = replace(bear, guarantee_calls=(0.0, 900.0, 900.0, 0.0, 0.0, 0.0, 0.0))
    with pytest.raises(model.FundingError):
        model.forecast(insolvent, allow_stake_sale=False)
    zero_rev = replace(bear, price_factor=0.0, delivered=(0.0,) * 7)
    with pytest.raises(model.FundingError):
        model.tail_multipliers(zero_rev, [{"core_nopat": 0.0, "core_invested": 0.0}])


def test_no_jump_at_hurdle_and_first_growth_uses_funded_investment():
    for rate in [0.08, model.WACC, 0.10]:
        for earned in [rate - 1e-10, rate, rate + 1e-10]:
            pv = sum(model.post_fy33_multiplier("base", earned, rate, opening_reinvestment=0.20))
            assert pv == pytest.approx((1 + 0.20 * rate) / rate, abs=1e-7)
    path = model.PATHS[0]
    rows = model.forecast(path)
    profit = rows[-1]["core_nopat"]
    baseline = sum(model.post_fy33_multiplier("bull", model.core_return(rows)))
    assert profit * sum(model.tail_multipliers(path, rows)) == pytest.approx(
        (profit + 0.32 * max(0.0, rows[-1]["core_invested"])) * baseline
    )


def test_recovery_applies_to_assets_only_and_sensitivities():
    bear = model.PATHS[-1]
    bear_rate = model.path_wacc("bear")
    rows = model.forecast(bear, bear_recovery=0.0, bear_uncorr=0.0)
    exit_values = model.exit_components(bear, rows, bear_recovery=0.0, bear_uncorr=0.0)
    assert exit_values["waymo"] * rows[4]["shares"] == pytest.approx(-2.0 / (1 + bear_rate))
    assert exit_values["stakes"] == pytest.approx(0.0)
    full = model.direct_operating_dcf(bear, rows, bear_recovery=1.0, bear_uncorr=1.0)
    impaired = model.direct_operating_dcf(bear, rows, bear_recovery=0.0, bear_uncorr=0.0)
    assert (full - impaired) * model.SHARES == pytest.approx(
        model.STAKES / (1 + bear_rate) ** 5 + model.waymo_value_fy31() / 1.12**5
    )


def test_exits_smooth_fade_and_residual_sensitivity():
    for path in model.PATHS[:2]:
        rows = model.forecast(path)
        comp = model.exit_components(path, rows)
        with pytest.raises(ValueError):
            model.exit_components(path, rows, terminal_rate=0.03)
        assert comp["earned"] > model.WACC
    bear = model.EROSION
    bear_rows = model.forecast(bear)
    bear_comp = model.exit_components(bear, bear_rows)
    assert bear_comp["earned"] < 0
    bear_rate = model.path_wacc("bear")
    exp_m, res_m = model.post_fy33_multiplier("bear", bear_comp["earned"])
    assert exp_m + res_m == pytest.approx(1.0 / bear_rate)
    for options, expected in [
        ({}, 332.45),
        ({"wacc": 0.0825}, 389.24),
        ({"wacc": 0.1025}, 292.17),
        ({"terminal_rate": 0.0825}, 355.40),
        ({"terminal_rate": 0.1025}, 317.53),
        ({"bear_recovery": 1.0, "bear_uncorr": 1.0}, 334.18),
        ({"stakes_scale": 0.0}, 311.51),
        ({"product_margin": 0.28}, 319.57),
        ({"server_life": 4}, 315.11),
    ]:
        buckets = model.scenarios(**options)
        price = sum(r["price"] * r["prob"] for r in buckets.values())
        assert price * (1.003 / 1.065) ** 5 == pytest.approx(expected, abs=0.02)


def test_dashboard_matches_independent_ten_path_valuation():
    outcomes = model.scenarios()
    # Strict Bear <= Base <= Bull ordering on both growth and exit multiples.
    assert outcomes["bear"]["epsCagr"] <= outcomes["base"]["epsCagr"] <= outcomes["bull"]["epsCagr"]
    assert outcomes["bear"]["exitPe"] <= outcomes["base"]["exitPe"] <= outcomes["bull"]["exitPe"]
    config = {
        "symbol": "GOOG",
        "market": {"price": 289.2, "dividendYield": 0.3, "eps": model.EPS0},
        "risk": {"volatility": 0.3422},
        "model": {"preferences": {"horizon": 5, "benchmark": {"value": 0.065}, "kellyScale": 0.35}},
        "scenarios": [
            dict(
                id=name,
                prob=r["prob"],
                growth=dict(
                    nearTermCagr=round(r["nearTermCagr"], 8),
                    nearTermYears=2,
                    epsCagr=round(r["epsCagr"], 8),
                ),
                valuation=dict(exitPe=round(r["exitPe"], 6)),
            )
            for name, r in outcomes.items()
        ],
    }
    value = sum(
        p.weight * model.exit_components(p, model.forecast(p))["price"] for p in model.PATHS
    )
    assert sync_configs.recompute_derived(config)
    assert sync_configs.compute_iso_cagr_bands_from_config(config)["fair"] == pytest.approx(
        value * (1.003 / 1.065) ** 5, abs=0.0001
    )
    assert config["derived"]["expectedCagr"] == round((value / 289.2) ** 0.2 * 1.003 - 1, 4)
    # A 64-node lognormal integral at total volatility 0.3422 gives 0.268262.
    assert config["derived"]["kelly"] == dict(fullKelly=0.2683, scaledKelly=0.0939)


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_matched_fleet_shells_replacements_and_tax_basis(path):
    baseline = model.forecast(path)
    for life in (4, 6, 7):
        assets = model.vintages(path, server_life=life)
        rows = model.forecast(path, server_life=life)
        for i, row in enumerate(rows):
            assert row["gw"] == pytest.approx(baseline[i]["gw"])
            assert row["billed"] == pytest.approx(baseline[i]["billed"])
            assert row["billed"] <= path.ai_demand[i]
            assert row["commissioned_servers"] == assets[i].servers
            assert row["purchased_servers"] == assets[i + 1].servers
            due = assets[i + 1 - life].internal_servers if i + 1 >= life else 0
            assert row["internal_refresh"] == due
            assert row["non_ai_capex"] == pytest.approx(
                max(0.65 * path.non_ai_capex[i], due) + 0.35 * path.non_ai_capex[i]
            )
            assert row["internal_expansion"] >= 0
            book = model.depreciation_split(assets[: i + 1], server_life=life)[1]
            assert row["deferred_tax"] == pytest.approx(
                model.US_BONUS_DEPR_RATE * (assets[i].servers - book)
            )
        # FY33 additions commission in FY34. Last reversal is half a year of D&A.
        tail = model.tax_runoff(rows)
        assert tail[-1] == pytest.approx(
            -model.US_BONUS_DEPR_RATE * assets[-1].servers / (2 * life)
        )
        assert sum(r["deferred_tax"] for r in rows) + sum(tail) == pytest.approx(0, abs=1e-9)
    extended = model.forecast(path, server_life=7)
    assert sum(r["capex"] for r in extended) < sum(r["capex"] for r in baseline)
    assert (
        model.exit_components(path, extended)["price"]
        > model.exit_components(path, baseline)["price"]
    )
    with pytest.raises(ValueError, match="Server life"):
        model.vintages(path, server_life=1)


def test_plan_order_independence_and_search_costs():
    hosted, systems, build, restraint, overbuild, tight, *_ = model.PATHS
    assert model.operating(systems, 4)["paid"] < model.operating(hosted, 4)["paid"] < 0.85
    for planned, other in ((build, overbuild), (restraint, tight)):
        assert planned.ai_demand != other.ai_demand
        assert planned.delivered != other.delivered
        assert model.vintages(planned) == model.vintages(other)
    assert tight.ai_demand == build.ai_demand
    assert overbuild.ai_demand == restraint.ai_demand
    assert model.operating(tight, 4)["paid"] == pytest.approx(0.85)
    stressed = replace(build, search=replace(build.search, extra_tac=0.01, extra_inference=0.02))
    for i in range(7):
        base = model.operating(build, i)
        cheaper = model.operating(
            build, i, yield_series=tuple(v * 0.8 for v in build.hosted_prices)
        )
        assert cheaper["variable_cost"] == base["variable_cost"]
        assert cheaper["ebit"] - base["ebit"] == pytest.approx(-0.2 * base["ai"])
        row = model.operating(stressed, i)
        assert row["ebit"] - base["ebit"] == pytest.approx(-0.03 * base["search"])
        assert row["cloud_services_profit"] == base["cloud_services_profit"]


def test_annual_earnings_are_distinct_from_dashboard_interpolation():
    for state, annual_eps, checkpoint in (("base", 14.1734, 13.79), ("bull", 15.6335, 14.95)):
        case = model.scenarios()[state]
        paths = [p for p in model.PATHS if p.state == state]
        annual = sum(p.weight * model.forecast(p)[0]["eps"] for p in paths) / case["prob"]
        assert annual == pytest.approx(annual_eps, abs=0.0001)
        assert model.EPS0 * (1 + case["nearTermCagr"]) == pytest.approx(checkpoint, abs=0.005)


def test_paid_volume_and_price_are_costed_once_and_fade_separately():
    prior = model.PRIOR_PATHS
    assert model.reforecast(clicks=0, cpc=0, orders=0) == prior
    pricing = model.reforecast(clicks=0, orders=0)
    volume = model.reforecast(cpc=0, orders=0)
    for old, new, auction, traffic in zip(prior, model.JOINT_PATHS, pricing, volume, strict=True):
        assert (new.weight, new.state, new.delivered, new.ai_gw_adds) == (
            old.weight,
            old.state,
            old.delivered,
            old.ai_gw_adds,
        )
        assert new.search.clicks[3:] == old.search.clicks[3:]
        assert new.search.cpc[3:] == old.search.cpc[3:]
        assert auction.non_ai_capex == old.non_ai_capex
        assert new.non_ai_capex == traffic.non_ai_capex
        if new.state == "bear":
            assert new == old
            continue
        v, p = (0.11, 0.04) if new.state == "bull" else (0.08, 0.03)
        assert new.search.revenue(0) == pytest.approx(258.52 * (1 + v) * (1 + p))
        for i in range(7):
            base = model.operating(old, i)
            for path, margin in ((traffic, 0.44), (auction, 0.54)):
                row = model.operating(path, i)
                increment = row["search"] - base["search"]
                assert row["search_profit"] - base["search_profit"] == pytest.approx(
                    margin * increment
                )
            assert new.non_ai_capex[i] - old.non_ai_capex[i] == pytest.approx(
                0.15 * (traffic.search.revenue(i) - old.search.revenue(i))
            )


def test_higher_orders_fill_only_available_hours_and_expire():
    for old, new in zip(model.PRIOR_PATHS, model.reforecast(clicks=0, cpc=0), strict=True):
        assert model.vintages(old) == model.vintages(new)
        if old.name not in {"Hosted", "Build", "Tight"}:
            assert old == new
            continue
        for i in range(7):
            base = model.operating(old, i)
            row = model.operating(new, i)
            assert row["billed"] == pytest.approx(
                min(new.ai_demand[i], row["gw"] * model.CHIP_HOURS * 0.85)
            )
            assert row["systems"] == base["systems"]
            if i == 0 or i >= 4:
                assert row == base
            if i == 1:
                assert row["billed"] > base["billed"]
                assert row["variable_cost"] > base["variable_cost"]


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_earned_return_matches_commissioned_capital_and_current_working_capital(path):
    rows = model.forecast(path)
    net_ppe = 200 - 32 + sum(row["capex"] - row["da"] for row in rows[:-1])
    wc = sum(row["wc"] - 0.01 * row["other_wc"] for row in rows)
    profit = rows[-1]["core_nopat"] - (168.59 + 8 + 0.32) * 0.83
    assert model.core_return(rows) == pytest.approx(profit / (net_ppe * 0.99 + wc))
    # Additional FY33 plant earns its first return next year.
    new = [
        *rows[:-1],
        dict(rows[-1], capex=rows[-1]["capex"] + 10, core_invested=rows[-1]["core_invested"] + 9.9),
    ]
    assert model.core_return(new) == pytest.approx(model.core_return(rows))
    with pytest.raises(model.FundingError, match="growth capital"):
        model.core_return([dict(rows[-1], core_invested=-500)])


def test_reinvestment_budget_and_fade_timing():
    # Earn 20% against the 25% Base target. Reconstruct every investment and cash distribution.
    earned = 0.20
    level = 1 + 0.10 * earned
    pv = 0.0
    for year in range(2034, 2047):
        t = max(0, year - 2039) / 7
        roi = 0.25 - 0.13 * t
        investment = level * (0.06 - 0.03 * t) / roi
        pv += (level - investment) / (1.0925 ** (year - 2033))
        level += investment * min(earned, roi)
    residual = level * 0.75 / (0.0925 - 0.03) / 1.0925**13
    assert model.post_fy33_multiplier("base", earned, opening_reinvestment=0.10) == pytest.approx(
        (pv, residual)
    )
    for invalid in [model.Continuation(renewal_years=-1), model.Continuation(growth_delta=0.2)]:
        with pytest.raises(ValueError, match="renewal"):
            model.post_fy33_multiplier("base", earned, policy=invalid)


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_competitive_duration_changes_only_bull_continuation(path):
    assert model.POLICY.years(path.state) == {"bull": 12, "base": 6, "bear": 0}[path.state]
    rows = model.forecast(path)
    prior = model.forecast(path, policy=model.ONE_CYCLE)
    # Implied equity prices change, but no Bull path issues or retires shares.
    for new, old in zip(rows, prior, strict=True):
        assert {k for k in new if new[k] != old[k]} <= {"buyback_price", "issue_price"}
    before = model.exit_components(path, prior, policy=model.ONE_CYCLE)
    after = model.exit_components(path, rows)
    if path.state != "bull":
        assert before == after
        return
    assert after["price"] > before["price"]
    for key in ("earned", "liquidity", "waymo", "stakes"):
        assert after[key] == before[key]
    # Investments through FY45 fund FY46 earnings. The last fade year funds FY53.
    earned = after["earned"]
    profit = rows[-1]["core_nopat"]
    level = profit + rows[-1]["core_invested"] * min(earned, 0.32)
    pv = 0.0
    for year in range(2034, 2053):
        fade = max(0, year - 2045) / 7
        roi = 0.32 - 0.18 * fade
        investment = level * (0.085 - 0.05 * fade) / roi
        pv += (level - investment) / 1.0925 ** (year - 2033)
        level += investment * min(earned, roi)
    residual = level * 0.75 / (0.0925 - 0.035) / 1.0925**19
    assert model.tail_multipliers(path, rows) == pytest.approx((pv / profit, residual / profit))


def test_bust_does_not_require_search_erosion():
    resilient, erosion = model.RESILIENT, model.EROSION
    assert (resilient.weight, erosion.weight) == pytest.approx((0.0781, 0.0319))
    for old, new in zip(model.JOINT_PATHS[:-1], model.CYCLE_PATHS[:6], strict=True):
        assert replace(new, weight=old.weight) == old
    assert erosion == replace(model.JOINT_PATHS[-1], weight=0.0319)
    assert (
        replace(
            resilient,
            weight=erosion.weight,
            name=erosion.name,
            search=erosion.search,
            non_ai_capex=erosion.non_ai_capex,
        )
        == erosion
    )
    for i in range(7):
        strong = model.operating(resilient, i)
        weak = model.operating(erosion, i)
        assert strong["search"] == pytest.approx(258.52 * 1.04 * 1.02**i)
        assert weak["search"] == pytest.approx(258.52 * 0.96 ** (i + 1))
        for key in ("billed", "yield_per_hour", "systems", "ai_capex", "variable_cost"):
            assert strong[key] == weak[key]
        extra = strong["search"] * (0.96 / 0.98) ** (i + 1) - weak["search"]
        assert resilient.non_ai_capex[i] - erosion.non_ai_capex[i] == pytest.approx(0.15 * extra)
        assert strong["search_profit"] == pytest.approx(0.54 * strong["search"] - 0.10 * extra)
    rows = model.forecast(resilient)
    assert rows[0]["fcf"] > 0 > model.forecast(erosion)[0]["fcf"]
    assert model.core_return(rows) < 0
    exits = [model.exit_components(p, model.forecast(p))["price"] for p in (resilient, erosion)]
    assert exits == pytest.approx([144.377, 108.639], abs=0.001)
    assert model.scenarios()["bear"]["price"] == pytest.approx(128.33884)


def test_conditional_probabilities_and_spending_commitments():
    for bad in (dict(bust=-0.01), dict(bust=0.81), dict(erosion_given_bust=1.01)):
        with pytest.raises(ValueError, match="probability"):
            model.scenario_paths(**bad)
    for bust in (0, 0.15, 0.25, 0.35, 0.80):
        paths = model.scenario_paths(bust=bust, erosion_given_bust=0.75, delay=3)
        assert sum(p.weight for p in paths) == pytest.approx(1)
        assert sum(p.weight for p in paths if p.state == "base") == pytest.approx(0.80 - bust)
        assert [p.weight for p in paths[-2:]] == pytest.approx([0.25 * bust, 0.75 * bust])
        for p in paths[-2:]:
            assert p.ai_gw_adds == model.delayed_spend(3)[0]
            assert p.non_ai_capex[1] == pytest.approx(
                model.BUILD_NON_AI[1] + 0.15 * p.search.incremental_volume_sales[1]
            )


def test_severe_cuts_use_nonconsecutive_starts_and_complete_windows():
    from scripts.analysis import goog_cycles as cycles

    assert cycles.starts((10, 11, 20, 22), 2018) == {}
    assert cycles.starts((10, 11, 20, 22, 12, 5), 2018) == {2020: 2}
    assert cycles.starts((10, 11, 20, 12, 6), 2018) == {2020: 1}
    assert cycles.cohorts() == {2007: 2, 2011: 0, 2013: 0, 2015: 0, 2016: 0, 2018: 0, 2022: 0}
    assert cycles.search_controls() == {2009: False, 2023: False, 2025: False}
    assert cycles.estimate(0, 0) == 0.5
    assert cycles.estimate(1, 3, 0.5) == 0.43
    assert (cycles.CUT_FY28, cycles.CUT_BY_FY29, cycles.SEARCH_LOSS) == (0.11, 0.22, 0.29)


@pytest.mark.parametrize(
    "early,bust,loss",
    [(0, 0, 0), (0, 0.25, 1), (0.11, 0.22, 0.29), (0.25, 0.25, 0.5), (0.12, 0.8, 0.6)],
)
def test_recover_event_probabilities_from_funded_paths(early, bust, loss):
    paths = model.cycle_paths(early=early, bust=bust, erosion_given_bust=loss)
    assert sum(p.weight for p in paths) == pytest.approx(1)
    assert len({p.name for p in paths}) == len(paths)
    early_cut = any_cut = joint = delayed_joint = 0.0
    for p in paths:
        a, b, c = model.forecast(p)[:3]
        if b["capex"] <= 0.60 * a["capex"]:
            early_cut += p.weight
            any_cut += p.weight
            if b["search"] < a["search"]:
                joint += p.weight
        elif c["capex"] <= 0.60 * b["capex"]:
            any_cut += p.weight
            if c["search"] < b["search"]:
                delayed_joint += p.weight
    assert (early_cut, any_cut, joint, delayed_joint) == pytest.approx(
        (early, bust, early * loss, (bust - early) * loss)
    )
    with pytest.raises(ValueError, match="probabilities"):
        model.cycle_paths(early=0.30, bust=0.25)


def test_billing_and_renewal_discounts_do_not_compound_on_new_hours():
    from scripts.analysis import goog_monetization as rates

    assert len(rates.SPOT_CHANGES) == 23
    assert rates.RESET_DISCOUNT == pytest.approx(0.14645)
    # Two retained hours reset by 10%, two new hours start at 80% of opening.
    # Contraction keeps only the repriced book. No book survives a year at zero.
    assert rates.blended_prices((2, 4, 1, 0, 1), (5, 4, 3, 2, 1), 10, 0.5, 0.2) == pytest.approx(
        (10, 8.5, 7.65, 4, 2)
    )
    with pytest.raises(ValueError, match="renewal"):
        rates.blended_prices((1,), (1,), 1, 1.01)
    with pytest.raises(ValueError, match="hours"):
        rates.blended_prices((-1,), (1,), 1)
    with pytest.raises(ValueError):
        rates.blended_prices((1,), (1, 2), 1)


def test_calibrated_auction_charges_incremental_traffic_once():
    assert model.monetized_paths(search=False, cloud=False) == model.CYCLE_PATHS
    assert model.monetized_paths(model.PATHS) == model.PATHS
    assert model.PATHS[6:] == model.CYCLE_PATHS[6:]
    assert model.BUILD.search.revenue(0) == pytest.approx(258.52 * 1.07 * 1.04)
    assert model.HOSTED.search.revenue(0) == pytest.approx(258.52 * 1.11 * 1.04)
    for p, original, old in zip(
        model.PATHS[:6], model.PRIOR_PATHS[:6], model.CYCLE_PATHS[:6], strict=True
    ):
        assert (p.weight, p.ai_demand, p.delivered) == (old.weight, old.ai_demand, old.delivered)
        assert p.hosted_prices[0] == model.YIELD[0]
        for i, capex in enumerate(p.non_ai_capex):
            traffic = replace(original.search, clicks=p.search.clicks)
            assert capex == pytest.approx(
                original.non_ai_capex[i] + 0.15 * (traffic.revenue(i) - original.search.revenue(i))
            )
            now, then = model.operating(p, i), model.operating(old, i)
            assert now["billed"] == then["billed"]
            assert now["variable_cost"] == then["variable_cost"]
            assert now["ai"] == pytest.approx(now["billed"] * p.hosted_prices[i] * p.price_factor)
    assert model.ownership_cost(0) == pytest.approx(2.4334682)
    assert model.BUILD.hosted_prices[-1] == pytest.approx(3.2735956)
