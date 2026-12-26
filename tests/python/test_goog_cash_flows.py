"""Cash and valuation reconciliations for the December 2026 GOOG forecast."""

from dataclasses import replace

import pytest

from scripts.analysis import goog_cash_flows as model
from scripts.analysis import sync_configs


def test_commissioning_and_retirement():
    # A dollar is fully expensed over its life, including the two half charges.
    assert sum(model.depreciation((1,) + (0,) * i) for i in range(22)) == pytest.approx(1)
    build, restraint = model.PATHS[2:4]
    savings = [
        a["da"] - b["da"]
        for a, b in zip(model.forecast(build), model.forecast(restraint), strict=True)
    ]
    assert savings[:5] == pytest.approx([0, 0.62917, 5.78833, 16.54708, 29.0675], abs=0.00001)
    assert model.capacity(build, 0) == pytest.approx(1.05 + 1.82 / 2 + 0.37)
    assert model.capacity(build, 6) == pytest.approx(
        1.82 / 2 + (sum(build.capex[:5]) + build.capex[5] / 2) * 0.28 / 48
    )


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
    assert stress["ai"] + stress["systems"] + stress["other"] == pytest.approx(221.28, abs=0.005)


@pytest.mark.parametrize("path", model.PATHS, ids=lambda p: p.name)
def test_funding_and_equity_bridge(path):
    cash, shares = model.NET_CASH, model.SHARES
    rows = model.forecast(path)
    for i, r in enumerate(rows):
        assert r["fcf"] == pytest.approx(
            r["income"] + r["da"] + path.awards[i] - r["capex"] - r["wc"]
        )
        cash += r["fcf"] - path.awards[i] - r["dividend"] * shares + r["issue"] - r["buyback"]
        shares += r["issue"] / path.issue_price - r["buyback"] / 250
        assert r["cash"] == pytest.approx(cash)
        assert r["shares"] == pytest.approx(shares)
        assert cash + model.DEBT >= 35 - 1e-8
        assert not (r["issue"] and r["buyback"])
    priced = model.exit_components(path, rows)
    stripped = model.exit_components(path, rows, stakes=0)
    recovery = 0.5 if path.state == "bear" else 1
    assert priced["price"] - stripped["price"] == pytest.approx(
        model.STAKES * recovery / rows[4]["shares"]
    )
    assert priced["price"] == pytest.approx(
        sum(priced[key] for key in ("explicit", "residual", "liquidity", "stakes"))
    )
    if path.state != "bull":
        # All cash flows from FY34 onward collapse to a level perpetuity at FY33.
        operating = sum(
            (r["nopat"] - r["invested"]) / (1 + model.WACC) ** t for t, r in enumerate(rows[5:], 1)
        )
        operating += rows[-1]["nopat"] / model.WACC / (1 + model.WACC) ** 2
        assert stripped["price"] == pytest.approx(
            (operating + rows[4]["cash"] - 20) / rows[4]["shares"]
        )


def test_exits_and_residual_sensitivity():
    for path in model.PATHS[:2]:
        rows = model.forecast(path)
        comp = model.exit_components(path, rows)
        earned = comp["earned"]
        profit = rows[-1]["nopat"] * (1 + 0.4 * earned) ** 3 * (1 + 0.055 / 0.16 * earned) ** 4
        perpetuity = profit * 1.03 * (1 - 0.03 / earned) / (0.0838 - 0.03)
        assert comp["residual"] == pytest.approx(perpetuity / 1.0838**9 / rows[4]["shares"])
        with pytest.raises(ValueError):
            model.exit_components(path, rows, terminal_rate=0.03)
    for options, expected in [
        ({}, 142.97),
        ({"terminal_rate": 0.0738}, 158.35),
        ({"terminal_rate": 0.0938}, 131.96),
        ({"prior_returns": True}, 165.18),
    ]:
        buckets = model.scenarios(**options)
        price = sum(r["price"] * r["prob"] for r in buckets.values())
        assert price * (1.003 / 1.065) ** 5 == pytest.approx(expected, abs=0.005)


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
