"""Cross-check the GOOG parts against the corrected operating and equity paths."""

import pytest

from scripts.analysis import goog_cash_flows as cash
from scripts.analysis import goog_sotp as sotp


def test_parts_recover_each_central_forecast_year():
    paths = sotp.central_paths()
    assert {p.name: w for w, p in paths} == pytest.approx(
        dict(Build=0.36, Restraint=0.16, Overbuild=0.24, Tight=0.24)
    )
    forecasts = [(w, cash.forecast(p)) for w, p in paths]
    years = sotp.central_years()
    prior_product_wc = 6.05
    for i, parts in enumerate(years):
        group = {k: sum(w * rows[i][k] for w, rows in forecasts) for k in forecasts[0][1][i]}
        assert parts["Search"]["ebit"] + parts["Search"]["da"] == pytest.approx(
            group["search_profit"]
        )
        for key in ("sales", "ebit", "da", "capex", "deferred_tax", "wc", "nopat"):
            assert sum(p[key] for p in parts.values()) == pytest.approx(group[key])
        assert sum(p["fcff"] for p in parts.values()) == pytest.approx(
            group["nopat"] - group["invested"] + group["deferred_tax"]
        )
        services = parts["Cloud services"]
        assert services["sales"] == pytest.approx(group["other"] + group["ai"])
        assert services["ebit"] + services["da"] == pytest.approx(group["cloud_services_profit"])
        product = parts["TPU systems"]
        assert product["sales"] == pytest.approx(group["systems"])
        assert product["da"] == product["capex"] == product["deferred_tax"] == 0.0
        assert product["ebit"] == pytest.approx((cash.PRODUCT_MARGIN - 0.08) * product["sales"])
        assert product["wc"] == pytest.approx(group["product_wc"] - prior_product_wc)
        prior_product_wc = group["product_wc"]
    assert [
        y["Cloud services"]["sales"] + y["TPU systems"]["sales"] for y in years[4:6]
    ] == pytest.approx([381.931, 396.876], abs=0.01)
    assert sotp.ALLOCATION["YouTube"][1] == 0.04
    assert sotp.ALLOCATION["Platforms and devices"][1] == 0.02
    assert sotp.ALLOCATION["Cloud services"][1] == 0.53


@pytest.mark.parametrize(("rate", "price"), [(0.085, 314.62), (cash.WACC, 276.23), (0.10, 246.24)])
def test_direct_dcf_linearity_and_bets_replacement(rate, price):
    direct = 0.0
    for weight, path in sotp.central_paths():
        rows = cash.forecast(path)
        for row in rows:
            parts = sotp.split_year(row)
            core = [p for k, p in parts.items() if k != "Other Bets"]
            assert sum(p["nopat"] for p in core) == pytest.approx(row["core_nopat"])
            assert sum(p["fcff"] for p in core) == pytest.approx(
                row["core_nopat"] - row["core_invested"] + row["core_deferred_tax"]
            )
        path_dcf = cash.direct_operating_dcf(path, rows, discount_rate=rate)
        assert sum(
            sotp.equity(sotp.path_pv(path, rate), rate).values()
        ) / cash.SHARES == pytest.approx(path_dcf)
        direct += weight * path_dcf
    adjustments = sotp.equity(sotp.segment_pv(rate), rate)
    assert sum(adjustments.values()) / cash.SHARES == pytest.approx(direct)
    assert adjustments["net_cash"] == pytest.approx(cash.NET_CASH - cash.RESERVE - cash.WAYMO_CASH)
    assert (
        adjustments["anthropic"] + adjustments["spacex"] + adjustments["other_marketable_eq"]
    ) == pytest.approx(cash.STAKES)
    assert adjustments["waymo"] == pytest.approx(cash.waymo_value_fy26())
    assert adjustments["remaining_bets"] == pytest.approx(-2 * (1 - (1 + rate) ** -6) / rate)
    assert sum(adjustments.values()) / cash.SHARES == pytest.approx(price, abs=0.01)


def test_central_to_all_paths_bridge():
    bridge = sotp.bridge()
    assert bridge["sotp_85pct"] == pytest.approx(314.62, abs=0.01)
    assert bridge["sotp_wacc"] == pytest.approx(bridge["central_wacc_dcf"])
    assert bridge["sotp_10pct"] == pytest.approx(246.24, abs=0.01)
    assert bridge["all_paths_wacc_dcf"] == pytest.approx(266.24, abs=0.01)
    assert bridge["central_5y_ex_div"] * (1 + sotp.DIVIDEND_YIELD) ** 5 == pytest.approx(
        bridge["central_canonical"]
    )
    prices = [
        cash.exit_components(p, cash.forecast(p))["price"] * (1.003 / 1.065) ** 5
        for p in cash.PATHS
    ]
    central = (
        sum(
            p.weight * price
            for p, price in zip(cash.PATHS, prices, strict=True)
            if p.state == "base"
        )
        / 0.55
    )
    assert bridge["central_canonical"] == pytest.approx(central)
    assert bridge["canonical"] == pytest.approx(
        0.12 * prices[0] + 0.08 * prices[1] + 0.55 * central + 0.25 * prices[-1]
    )
    assert bridge["canonical"] == pytest.approx(300.52, abs=0.01)
    expected = sum(
        p.weight * v * (1.065 / (1 + cash.path_wacc(p.state))) ** 5
        for p, v in zip(cash.PATHS, prices, strict=True)
    )
    assert bridge["five_year_wacc"] == pytest.approx(expected)
    assert bridge["spread_effect"] == pytest.approx(1.17, abs=0.01)
    assert bridge["rate_effect"] == pytest.approx(
        bridge["proceeds"] * (1 / 1.065**5 - 1 / (1 + cash.WACC) ** 5)
    )
    assert bridge["cash_flow_effect"] == pytest.approx(-2.85, abs=0.01)
    assert bridge["all_paths_wacc_dcf"] + bridge["cash_flow_effect"] + bridge[
        "spread_effect"
    ] + bridge["rate_effect"] == pytest.approx(bridge["canonical"])


def test_independent_margin_cap_changes_funding_and_earnings():
    from dataclasses import replace

    path = replace(cash.BUILD, cloud_margin_cap=0.30)
    capped = cash.forecast(path)
    for row in capped:
        parts = sotp.split_year(row)
        segments = [parts["Cloud services"], parts["TPU systems"]]
        assert sum(p["ebit"] for p in segments) <= 0.30 * sum(p["sales"] for p in segments) + 1e-8
    assert capped[4]["cash"] < cash.forecast(cash.BUILD)[4]["cash"]


def test_repricing_shocks_and_reverse_expectations():
    from scripts.analysis import goog_sensitivities as stress

    cases = stress.cases()
    assert cases["reference"]["fair"] == pytest.approx(sotp.bridge()["canonical"])
    assert (
        cases["prior_plan_and_paired"]["fair"]
        < cases["paired"]["fair"]
        < cases["external_only"]["fair"]
    )
    assert cases["prior_plan_and_paired"]["nav_loss"] > 0.12
    assert cases["two_years_and_paired"]["nav_loss"] > 0.12
    assert cases["search_flat_in_bear"]["bear"] > cases["reference"]["bear"]
    assert cases["cloud_30"]["fair"] < cases["cloud_q3"]["fair"] < cases["reference"]["fair"]
    assert cases["half_systems_after_27"]["fair"] < cases["reference"]["fair"]
    points = stress.break_even()
    assert stress.evaluate(price=points["hosted_price_factor"])["fair"] == pytest.approx(
        stress.QUOTE
    )
    assert stress.evaluate(wacc=points["wacc"])["fair"] == pytest.approx(stress.QUOTE)
    assert stress.evaluate(wacc=points["direct_wacc"])["direct"] == pytest.approx(stress.QUOTE)
    shifted = tuple(stress.search_shift(p, points["search_growth_delta"]) for p in cash.PATHS)
    assert stress.evaluate(shifted)["fair"] == pytest.approx(stress.QUOTE)
    assert 0 < points["bull_weight"] < 0.20 < points["bull_weight_at_12pct"] < 0.75
    for key, rate in (("bull_weight", cash.BENCHMARK), ("bull_weight_at_12pct", 0.12)):
        w = points[key]
        u, b, d = (r["price"] for r in cash.scenarios().values())
        assert (w * u + (0.75 - w) * b + 0.25 * d) * (1.003 / (1 + rate)) ** 5 == pytest.approx(
            stress.QUOTE
        )
    with pytest.raises(ValueError, match="outside"):
        stress.solve(lambda x: x, 0, 1)


def test_signed_replay_allocates_interactions_and_separates_resilience():
    from scripts.analysis import goog_sensitivities as stress

    bridge = stress.update_bridge(cash.POLICY)
    frozen = stress.update_bridge()
    assert frozen["prior"]["fair"] == pytest.approx(250.9477, abs=0.0001)
    assert frozen["prior"]["direct"] == pytest.approx(223.0551, abs=0.0001)
    assert frozen["updated"] == pytest.approx(stress.evaluate(policy=cash.PREVIOUS))
    assert bridge["updated"] == pytest.approx(stress.evaluate())
    cases = stress.cases()
    for key in ("fair", "direct"):
        start = bridge["prior"][key]
        end = bridge["updated"][key]
        assert sum(bridge[k][key] for k in ("clicks", "cpc", "orders")) == pytest.approx(
            end - start
        )
        assert bridge["matched_reverse"][key] < start < end
        assert start < cases["search_reset_fy30"][key] < end
        assert (
            end < cases["funded_normal_search_in_bust"][key] < cases["normal_search_in_bust"][key]
        )
        assert end < cases["search_q3_through_fy33"][key] < cases["search_and_slow_decay"][key]
    assert bridge["prior"]["bear"] == bridge["matched_reverse"]["bear"] == bridge["updated"]["bear"]
    for path, old in zip(cash.PATHS, cash.PRIOR_PATHS, strict=True):
        reset = stress.search_duration(path, old, sustain=False)
        for i in range(3, 7):
            assert reset.search.revenue(i) == pytest.approx(old.search.revenue(i))
            assert reset.non_ai_capex[i] == pytest.approx(old.non_ai_capex[i])


def test_duration_replay_and_reverse_multiples():
    from dataclasses import replace

    from scripts.analysis import goog_sensitivities as stress

    cases = stress.duration_cases()
    assert cases["prior"]["fair"] == pytest.approx(259.18336, abs=0.0001)
    assert cases["prior"]["direct"] == pytest.approx(230.38673, abs=0.0001)
    assert cases["one_cycle"]["fair"] == pytest.approx(288.05217, abs=0.0001)
    assert cases["one_cycle"]["direct"] == pytest.approx(255.42297, abs=0.0001)
    assert cases["underwritten"]["fair"] == pytest.approx(sotp.bridge()["canonical"])
    assert cases["underwritten"]["bull_pe"] == cases["two_cycles"]["bull_pe"]
    assert cases["underwritten"]["base_pe"] == cases["one_cycle"]["base_pe"]
    assert len({r["bear"] for r in cases.values()}) == 1
    bull_only = [cases[n] for n in ("one_cycle", "bull_nine", "underwritten", "bull_eighteen")]
    assert len({r["base_pe"] for r in bull_only}) == 1
    for metric in ("fair", "direct", "bull_pe"):
        assert all(a[metric] < b[metric] for a, b in zip(bull_only, bull_only[1:], strict=False))
    for key in ["bull_pe", "base_pe", "fair", "direct"]:
        assert (
            cases["lagged"][key]
            < cases["half_cycle"][key]
            < cases["one_cycle"][key]
            < cases["two_cycles"][key]
        )
        assert cases["lower_growth"][key] < cases["underwritten"][key] < cases["higher_growth"][key]
    assert cases["two_cycles"]["bull_pe"] == pytest.approx(25, abs=0.01)
    assert cases["two_cycles"]["base_pe"] < 20
    pair = stress.target_pair()
    assert pair["combined"]["fair"] == pytest.approx(330.31, abs=0.01)
    assert pair["combined"]["cagr"] == pytest.approx(0.09369, abs=0.00001)
    assert pair["base"]["eps"] < cash.scenarios()["base"]["eps"]
    for state, target, years in [("bull", 25, 13), ("base", 22, 32)]:
        answer = pair[state]
        assert answer["years"] == years
        assert answer["previous_pe"] < target <= answer["reached_pe"]
        growth, roi = cash.FADE[state][0]
        policy = replace(cash.POLICY, growth_delta=answer["growth_target"] - growth)
        assert cash.scenarios(policy=policy)[state]["exitPe"] == pytest.approx(target)
        assert answer["retention"] == pytest.approx(answer["growth_target"] / roi)
        assert cash.scenarios(wacc=answer["wacc"])[state]["exitPe"] == pytest.approx(target)
    with pytest.raises(ValueError, match="duration"):
        stress.reverse_exit("base", 1000)


def test_operating_hurdle_and_duration_sensitivities():
    from scripts.analysis import goog_capital as capital
    from scripts.analysis import goog_sensitivities as stress

    assert len(capital.MONTHLY_BP) == 60
    assert capital.DEBT_WEIGHT == pytest.approx(0.03818, abs=0.00001)
    assert capital.through_cycle() == pytest.approx(0.09263925)
    assert cash.WACC == sotp.HURDLE == 0.0925
    rates = stress.cost_of_capital()
    assert rates["cash_yield"]["wacc"] == pytest.approx(0.09572784)
    assert rates["paired_long_beta"]["wacc"] == pytest.approx(0.08808436)
    current = rates["underwritten"]
    assert current["fair"] == pytest.approx(sotp.bridge()["canonical"])
    for name, case in rates.items():
        if name != "mature_perpetuity":
            assert case["fair"] > case["one_cycle"]
    assert stress.evaluate(terminal_wacc=capital.WACC) == pytest.approx(stress.evaluate())
    limited = stress.franchise_only()
    assert (limited["Hosted"], limited["Systems"]) == pytest.approx((0.45053, 0.59578), abs=0.00001)
    assert limited["fair"] == pytest.approx(294.22, abs=0.01)
    assert limited["direct"] == pytest.approx(260.77, abs=0.01)
    old = stress.evaluate(policy=cash.ONE_CYCLE)
    for key in ("fair", "direct"):
        assert old[key] < limited[key] < current[key]
        assert (
            rates["cash_yield"][key]
            < current[key]
            < rates["mature_perpetuity"][key]
            < rates["paired_long_beta"][key]
        )
