"""Cross-check the GOOG parts against the corrected operating and equity paths."""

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
        assert product["da"] == product["capex"] == 0.0
        assert product["ebit"] == pytest.approx(0.20 * product["sales"])
        assert product["wc"] == pytest.approx(group["product_wc"] - prior_product_wc)
        prior_product_wc = group["product_wc"]
    assert [
        y["Cloud services"]["sales"] + y["TPU systems"]["sales"] for y in years[4:6]
    ] == pytest.approx([326.502, 352.478])
    # YouTube and Platforms/Devices carry realistic non-AI CapEx shares (4% and 2%).
    assert sotp.ALLOCATION["YouTube"][1] == 0.04
    assert sotp.ALLOCATION["Platforms and devices"][1] == 0.02
    assert sotp.ALLOCATION["Cloud services"][1] == 0.53


@pytest.mark.parametrize(
    ("rate", "price"), [(0.08, 199.00), (cash.WACC, 185.46), (0.09, 166.85), (0.10, 143.49)]
)
def test_direct_dcf_linearity_and_bets_replacement(rate, price):
    direct = 0.0
    for weight, path in sotp.central_paths():
        rows = cash.forecast(path)
        for row, wc in zip(rows, path.other_wc, strict=True):
            parts = sotp.split_year(row, wc)
            core = [p for k, p in parts.items() if k != "Other Bets"]
            assert sum(p["nopat"] for p in core) == pytest.approx(row["core_nopat"])
            assert sum(p["fcff"] for p in core) == pytest.approx(
                row["core_nopat"] - row["core_invested"]
            )
        path_dcf = cash.direct_operating_dcf(path, rows, discount_rate=rate)
        assert sum(
            sotp.equity(sotp.path_pv(path, rate), rate).values()
        ) / cash.SHARES == pytest.approx(path_dcf)
        direct += weight * path_dcf
    adjustments = sotp.equity(sotp.segment_pv(rate), rate)
    assert sum(adjustments.values()) / cash.SHARES == pytest.approx(direct)
    assert adjustments["net_cash"] == pytest.approx(cash.NET_CASH - cash.RESERVE - cash.WAYMO_CASH)
    assert adjustments["anthropic"] + adjustments["spacex"] == pytest.approx(cash.STAKES)
    assert adjustments["waymo"] == pytest.approx(cash.waymo_value_fy26())
    assert adjustments["remaining_bets"] == pytest.approx(-2 * (1 - (1 + rate) ** -6) / rate)
    assert sum(adjustments.values()) / cash.SHARES == pytest.approx(price, abs=0.01)


def test_central_to_all_paths_bridge():
    bridge = sotp.bridge()
    assert bridge["sotp_9pct"] == pytest.approx(166.85, abs=0.005)
    assert bridge["sotp_wacc"] == pytest.approx(bridge["central_wacc_dcf"])
    assert bridge["all_paths_wacc_dcf"] == pytest.approx(198.87, abs=0.005)
    assert bridge["central_5y_ex_div"] * (1 + sotp.DIVIDEND_YIELD) ** 5 == pytest.approx(
        bridge["central_canonical"]
    )
    prices = [
        cash.exit_components(p, cash.forecast(p))["price"] * (1.003 / 1.065) ** 5
        for p in cash.PATHS
    ]
    central = 0.6 * prices[2] + 0.4 * prices[3]
    assert bridge["central_canonical"] == pytest.approx(central)
    assert bridge["canonical"] == pytest.approx(
        0.15 * prices[0] + 0.10 * prices[1] + 0.50 * central + 0.25 * prices[4]
    )
    assert bridge["canonical"] == pytest.approx(214.96, abs=0.005)
    assert bridge["rate_effect"] == pytest.approx(
        bridge["proceeds"] * (1 / 1.065**5 - 1 / 1.0838**5)
    )
    assert bridge["cash_flow_effect"] == pytest.approx(-1.92, abs=0.005)
    assert bridge["all_paths_wacc_dcf"] + bridge["cash_flow_effect"] + bridge[
        "rate_effect"
    ] == pytest.approx(bridge["canonical"])
