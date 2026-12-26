"""Cash and valuation reconciliations for the December 2026 GOOG forecast."""

from dataclasses import replace

import pytest

from scripts.analysis import goog_cash_flows as model
from scripts.analysis import sync_configs


def test_commissioning_shell_reuse_and_legacy_da():
    # A dollar is fully expensed over its life, including the two half charges.
    assert sum(model.depreciation((1.0,) + (0.0,) * i) for i in range(22)) == pytest.approx(1.0)
    # Note 7 YE25 Net PP&E is $246.60B; FY26 ($32B) + FY27-33 legacy D&A leaves $67.6B NBV.
    assert 246.597 - (32.0 + sum(model.LEGACY_DA)) == pytest.approx(67.597)
    # Hosted server cost tracks external TPU pod COGS (+15% host/storage) plus $14B/GW shell.
    assert model.server_cost_per_gw(0) == pytest.approx(28 * 0.72 * 1.15)
    assert model.greenfield_cost_per_gw(0) == pytest.approx(28 * 0.72 * 1.15 + 14.0)
    assert model.greenfield_cost_per_gw(6) < model.greenfield_cost_per_gw(0)
    # Shell reuse on FY32/FY33 retirements yields strictly more GW than greenfield-only replacement.
    hosted = model.PATHS[0]
    cohorts = model.cohorts_gw(hosted)
    greenfield_fy33 = hosted.ai_capex[5] / model.greenfield_cost_per_gw(5)
    assert cohorts[7] > greenfield_fy33
    assert model.capacity(hosted, 0) == pytest.approx(1.05 + 1.82 / 2 + 0.37)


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
        expected_px = max(10.0, 0.95 * comp["price"] / (1 + model.WACC) ** (4 - idx))
        assert issue_px == pytest.approx(expected_px, rel=1e-4)
        # Never issue above intrinsic exit price (eliminates the old $200 Bear subsidy).
        assert issue_px < comp["price"]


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
        ({}, 226.16),
        ({"terminal_rate": 0.0738}, 252.94),
        ({"terminal_rate": 0.0938}, 207.43),
        ({"bear_recovery": 1.0}, 228.46),
        ({"stakes": 0.0}, 210.69),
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
