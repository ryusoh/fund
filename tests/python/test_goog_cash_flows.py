"""Cash and valuation reconciliations for the December 2026 GOOG forecast."""

from dataclasses import replace

import pytest

from scripts.analysis import goog_cash_flows as model
from scripts.analysis import sync_configs


def test_commissioning_shell_reuse_and_legacy_da():
    for vintage in (model.Vintage(0, 1, 0), model.Vintage(0, 0, 1)):
        charges = [
            model.depreciation((vintage,) + (model.Vintage(0, 0, 0),) * i) for i in range(22)
        ]
        assert sum(charges) == pytest.approx(1.0)
    # Note 7 YE25 Net PP&E is $246.60B; FY26 ($32B) + FY27-33 legacy D&A leaves $67.6B NBV.
    assert 246.597 - (32.0 + sum(model.LEGACY_DA)) == pytest.approx(67.597)
    # Hosted server cost tracks external TPU pod COGS (+15% host/storage) plus $14B/GW shell.
    assert model.server_cost_per_gw(0) == pytest.approx(28 * 0.72 * 1.15)
    assert model.greenfield_cost_per_gw(0) == pytest.approx(28 * 0.72 * 1.15 + 14.0)
    assert model.greenfield_cost_per_gw(6) < model.greenfield_cost_per_gw(0)
    # Shell reuse on FY32/FY33 retirements yields strictly more GW than greenfield-only replacement.
    hosted = model.PATHS[0]
    assets = model.vintages(hosted)
    greenfield_fy33 = hosted.ai_capex[5] / model.greenfield_cost_per_gw(5)
    assert assets[6].gw > greenfield_fy33
    assert model.capacity(assets, 0) == pytest.approx(1.05 + 1.82 / 2 + 0.37)
    for path in model.PATHS:
        for asset, spend in zip(model.vintages(path)[1:], path.capex, strict=True):
            assert asset.servers + asset.buildings == pytest.approx(spend)
    bear = model.PATHS[-1]
    refresh = model.vintages(bear)[5]
    assert refresh.buildings == pytest.approx(0.35 * bear.non_ai_capex[4])
    assert refresh.servers == pytest.approx(15 + 0.65 * bear.non_ai_capex[4])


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


def test_committed_spend_delay_and_loss_limits():
    stresses = [model.spending_stress(n) for n in range(3)]
    assert [s["price"] for s in stresses] == pytest.approx([76.68, 65.36, 49.90], abs=0.005)
    assert model.PATHS[-1].capex[:2] == model.PATHS[2].capex[:2]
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
    assert changed[3]["wc"] - original[3]["wc"] == pytest.approx(24 * 0.72 * 45 / 365)
    assert changed[4]["ebit"] - original[4]["ebit"] == pytest.approx(24 * (0.28 - 0.08))
    assert changed[4]["product_wc"] - original[4]["product_wc"] == pytest.approx(24 * 45 / 365)
    for a, b in zip(original, changed, strict=True):
        assert a["da"] == b["da"]
        assert a["ai"] == b["ai"]
        assert a["capex"] == b["capex"]
    cheap = model.forecast(path, product_margin=0.2)
    assert cheap[4]["ebit"] == pytest.approx(original[4]["ebit"] - 0.08 * original[4]["systems"])
    assert cheap[4]["product_wc"] > original[4]["product_wc"]


def test_distinguish_hosted_hours_from_hardware():
    weights = dict.fromkeys(("hosted", "systems", "sales"), 0.0)
    for path in model.PATHS:
        tests = model.checkpoints(model.forecast(path)[0])
        for key, passes in tests.items():
            if passes:
                weights[key] += path.weight
    assert weights == dict(hosted=0.15, systems=0.10, sales=0.10)
    hosted, systems = model.PATHS[:2]
    assert model.checkpoints(model.forecast(hosted)[0]) == dict(
        hosted=True, systems=False, sales=False
    )
    stress = model.forecast(systems, price=0.9, hours=-0.10)[0]
    assert model.checkpoints(stress) == dict(hosted=False, systems=True, sales=True)
    assert stress["ai"] + stress["systems"] + stress["other"] > 200.0


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_funding_bridge_debt_and_equity_bridge(path):
    cash, shares = model.NET_CASH, model.SHARES
    rows = model.forecast(path)
    for i, r in enumerate(rows):
        assert r["fcf"] == pytest.approx(
            r["income"] + r["da"] + path.awards[i] - r["capex"] - r["wc"]
        )
        cash += (
            r["fcf"]
            - path.awards[i]
            - r["dividend"] * shares
            - path.guarantee_calls[i]
            + r["issue"]
            - r["buyback"]
        )
        shares += (r["issue"] / r["issue_price"] if r["issue"] else 0.0) - r["buyback"] / 250.0
        assert r["cash"] == pytest.approx(cash)
        assert r["shares"] == pytest.approx(shares)
        assert cash + r["gross_debt"] >= 35.0 - 1e-8
        assert -cash <= r["ebit"] + r["da"] + 1e-8
        assert not (r["issue"] and r["buyback"])
    priced = model.exit_components(path, rows)
    stripped = model.exit_components(path, rows, stakes=0.0)
    stakes_factor = 0.5 if path.state == "bear" else (1 + model.BENCHMARK) ** 5
    assert priced["price"] - stripped["price"] == pytest.approx(
        model.STAKES * stakes_factor / rows[4]["shares"]
    )
    assert priced["price"] == pytest.approx(
        sum(priced[key] for key in ("explicit", "residual", "liquidity", "stakes", "waymo"))
    )


def test_self_consistent_equity_issuance_has_no_phantom_subsidy():
    # Stress Erosion with zero bridge debt and larger guarantee call to force equity issuance.
    stressed_bear = replace(model.PATHS[4], guarantee_calls=(0.0, 45.0, 45.0, 0.0, 0.0, 0.0, 0.0))
    rows = model.forecast(stressed_bear, max_net_debt_ebitda=0.0)
    comp = model.exit_components(stressed_bear, rows)
    issued = [(i, r["issue"], r["issue_price"]) for i, r in enumerate(rows[:5]) if r["issue"] > 0]
    assert issued
    for idx, _, issue_px in issued:
        expected_px = 0.95 * comp["price"] / (1 + model.WACC) ** (4 - idx)
        assert issue_px == pytest.approx(expected_px, rel=1e-4)
        assert issue_px < comp["price"]


def test_falling_ebitda_and_distressed_financing():
    high, _, build, _, bear = model.PATHS
    sticky = replace(
        bear,
        ai_capex=high.ai_capex[:2] + bear.ai_capex[2:],
        non_ai_capex=high.non_ai_capex[:2] + bear.non_ai_capex[2:],
    )
    rows = model.forecast(sticky)
    assert rows[2]["issue"] > 0
    for row in rows:
        assert -row["cash"] <= row["ebit"] + row["da"] + 1e-8
        assert row["cash"] + row["gross_debt"] >= 35 - 1e-8
    severe = replace(bear, guarantee_calls=(0, 156, 156, 0, 0, 0, 0))
    rows = model.forecast(severe)
    exit_price = model.exit_components(severe, rows)["price"]
    assert rows[1]["issue"] > 0
    assert 0 < rows[1]["issue_price"] < 10
    assert rows[1]["issue_price"] == pytest.approx(0.95 * exit_price / (1 + model.WACC) ** 3)
    for path in (build, high):
        with pytest.raises(model.FundingError):
            model.forecast(replace(bear, ai_capex=path.ai_capex, non_ai_capex=path.non_ai_capex))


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
        (profit + 0.25 * rows[-1]["core_invested"]) * baseline
    )


def test_recovery_applies_to_assets_only_and_sensitivity_reprices_issuance():
    bear = model.PATHS[-1]
    rows = model.forecast(bear, bear_recovery=0.0)
    exit_values = model.exit_components(bear, rows, bear_recovery=0.0)
    assert exit_values["waymo"] * rows[4]["shares"] == pytest.approx(-2 / (1 + model.WACC))
    assert rows[2]["issue_price"] == pytest.approx(
        0.95 * exit_values["price"] / (1 + model.WACC) ** 2
    )
    full = model.direct_operating_dcf(bear, rows, bear_recovery=1.0)
    impaired = model.direct_operating_dcf(bear, rows, bear_recovery=0.0)
    assert (full - impaired) * model.SHARES == pytest.approx(
        model.STAKES / (1 + model.WACC) ** 5 + model.waymo_value_fy31() / 1.12**5
    )


def test_exits_smooth_fade_and_residual_sensitivity():
    for path in model.PATHS[:2]:
        rows = model.forecast(path)
        comp = model.exit_components(path, rows)
        with pytest.raises(ValueError):
            model.exit_components(path, rows, terminal_rate=0.03)
        assert comp["earned"] > model.WACC
    # Bear earns negative incremental ROIC and collapses post-FY33 to a flat level perpetuity.
    bear = model.PATHS[4]
    bear_rows = model.forecast(bear)
    bear_comp = model.exit_components(bear, bear_rows)
    assert bear_comp["earned"] < 0
    exp_m, res_m = model.post_fy33_multiplier("bear", bear_comp["earned"])
    assert exp_m + res_m == pytest.approx(1.0 / model.WACC)
    for options, expected in [
        ({}, 214.96),
        ({"terminal_rate": 0.0738}, 240.58),
        ({"terminal_rate": 0.0938}, 197.06),
        ({"bear_recovery": 1.0}, 217.27),
        ({"stakes": 0.0}, 199.48),
    ]:
        buckets = model.scenarios(**options)
        price = sum(r["price"] * r["prob"] for r in buckets.values())
        assert price * (1.003 / 1.065) ** 5 == pytest.approx(expected, abs=0.01)


def test_dashboard_matches_independent_five_path_valuation():
    outcomes = model.scenarios()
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
    assert config["derived"]["kelly"] == dict(fullKelly=0, scaledKelly=0)
