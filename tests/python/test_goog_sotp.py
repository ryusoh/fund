"""Cross-check the GOOG parts against the corrected operating and equity paths."""

from dataclasses import replace

import pytest

from scripts.analysis import goog_cash_flows as cash
from scripts.analysis import goog_sotp as sotp


def test_parts_recover_each_central_forecast_year():
    build, restraint = cash.PATHS[2:4]
    assert sotp.central_paths() == [(0.6, build), (0.4, restraint)]
    years = sotp.central_years()
    prior_product_wc = 6.05
    for parts, b, r in zip(years, cash.forecast(build), cash.forecast(restraint), strict=True):
        group = {k: 0.6 * b[k] + 0.4 * r[k] for k in b}
        for key in ("sales", "ebit", "da", "capex", "wc", "nopat"):
            assert sum(p[key] for p in parts.values()) == pytest.approx(group[key])
        assert sum(p["fcff"] for p in parts.values()) == pytest.approx(
            group["nopat"] - group["invested"]
        )
        services = parts["Cloud services"]
        assert services["sales"] == pytest.approx(group["other"] + group["ai"])
        assert services["ebit"] + services["da"] == pytest.approx(group["cloud_services_profit"])
        product = parts["TPU systems"]
        assert product["sales"] == pytest.approx(group["systems"])
        assert product["da"] == product["capex"] == 0
        assert product["ebit"] == pytest.approx(0.20 * product["sales"])
        assert product["wc"] == pytest.approx(group["product_wc"] - prior_product_wc)
        prior_product_wc = group["product_wc"]
    assert [
        y["Cloud services"]["sales"] + y["TPU systems"]["sales"] for y in years[4:6]
    ] == pytest.approx([326.502, 352.478])
    assert sum(p["capex"] for p in years[4].values()) == pytest.approx(221)
    assert sum(p["da"] for p in years[4].values()) == pytest.approx(157.52175)


@pytest.mark.parametrize(("rate", "price"), [(0.08, 139.61), (0.09, 120.84), (0.10, 106.06)])
def test_direct_dcf_and_bets_replacement(rate, price):
    # Independently price consolidated cash flows before carving out Other Bets.
    consolidated = 0
    for weight, path in sotp.central_paths():
        rows = cash.forecast(path)
        consolidated += weight * sum(
            (0.8 * r["ebit"] + r["da"] - r["capex"] - r["wc"]) / (1 + rate) ** t
            for t, r in enumerate(rows, 1)
        )
        consolidated += weight * 0.8 * rows[-1]["ebit"] / rate / (1 + rate) ** 7
    parts = sotp.segment_pv(sotp.central_years(), rate)
    assert sum(p["value"] for p in parts.values()) == pytest.approx(consolidated)
    adjustments = sotp.equity(parts, rate)
    assert adjustments["core"] == pytest.approx(consolidated - parts["Other Bets"]["value"])
    assert adjustments["net_cash"] == pytest.approx(-9.316 - 8 - 20)
    assert adjustments["anthropic"] + adjustments["spacex"] == pytest.approx(211.982628)
    assert adjustments["waymo"] == pytest.approx(43.352211)
    assert adjustments["remaining_bets"] == pytest.approx(-2 * (1 - (1 + rate) ** -6) / rate)
    assert sum(adjustments.values()) / 12.348458 == pytest.approx(price, abs=0.005)


def test_central_to_all_paths_bridge():
    bridge = sotp.bridge(sotp.central_years())
    assert bridge["sotp"] == pytest.approx(120.84247)
    assert bridge["consolidated_bets"] == pytest.approx(109.90182)
    assert bridge["operating_rate"] == pytest.approx(120.33175)
    assert bridge["five_year_benchmark"] == pytest.approx(130.43098)
    assert bridge["stakes_at_exit"] - bridge["five_year_benchmark"] == pytest.approx(
        cash.STAKES * (1.065**-5 - 1) / cash.SHARES
    )
    assert bridge["closing_cash"] == pytest.approx(125.50292)
    assert bridge["closing_shares"] * 1.003**5 == pytest.approx(bridge["central"])
    # Average path-specific per-share values after financing and dilution.
    prices = [
        cash.exit_components(p, cash.forecast(p))["price"] * (1.003 / 1.065) ** 5
        for p in cash.PATHS
    ]
    central = 0.6 * prices[2] + 0.4 * prices[3]
    assert bridge["central"] == pytest.approx(central)
    assert central == pytest.approx(126.26180)
    assert bridge["canonical"] == pytest.approx(
        0.15 * prices[0] + 0.10 * prices[1] + 0.50 * central + 0.25 * prices[4]
    )
    assert bridge["canonical"] == pytest.approx(142.96843)


def test_revisit_perpetuity_if_expansion_earns_the_hurdle(monkeypatch):
    monkeypatch.setattr(cash, "PATHS", (replace(cash.PATHS[2], ai_demand=None, price_factor=1.2),))
    with pytest.raises(ValueError, match="flat terminal"):
        sotp.central_years()
