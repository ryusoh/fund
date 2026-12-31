"""Check the inverse, asset basis and advisory isolation on synthetic cases."""

import json
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import exit_growth as growth
from scripts.analysis import exit_pe_policy as policy
from scripts.analysis import valuation_refresh as refresh
from scripts.analysis.valuation_anchors import exit_growth_context
from tests.python.test_exit_pe_policy import NOW, fixture, note
from tests.python.test_guarded_refresh import sample
from tests.python.test_valuation_anchors import rows


def price(g):
    z = (1 + g) / 1.105
    return 0.9 * (sum(z**t for t in range(1, 11)) + z**10 * 1.03 / 0.075)


def example(symbol="ABC", *, years=5, case="base", pe=20, eps=2):
    cfg, _ = fixture()
    cfg["symbol"] = symbol
    for s in cfg["scenarios"]:
        s["growth"] = dict(epsCagr=0)
        if s["id"] == case:
            s["valuation"]["exitPe"] = pe
    cfg["model"]["preferences"] = dict(
        horizon=years,
        overrides=dict(eps=eps, epsAsOf="2026-12-25" if symbol == "GOOG" else "2026-12-24"),
    )
    return cfg


@pytest.mark.parametrize("g", [-0.4, 0, 0.03, 0.105, 0.15, 0.4, 1.5])
def test_inverse_including_negative_and_extreme_growth(g):
    assert growth.implied(price(g)) == pytest.approx(g, abs=1e-12)


@pytest.mark.parametrize("bad", [None, True, 0, -1, float("inf"), float("nan")])
def test_invalid_multiples_are_gaps(bad):
    cfg = example(pe=bad)
    result = growth.report(cfg, NOW, {})["scenarios"]
    assert "gap" in result["base"] and "flag" not in result["base"]
    assert result["bull"]["flag"]


def test_thresholds_dilution_and_no_imputation():
    cfg = example(pe=price(0.10))
    cfg["scenarios"][1]["growth"]["epsCagr"] = 0.071
    cfg["model"]["preferences"]["dilutionRate"] = 0.02
    context = dict(filed="2026-12-01", salesGrowth=0.05)

    def base():
        return growth.report(cfg, NOW, {}, context)["scenarios"]["base"]

    assert base()["lateEpsGrowth"] == pytest.approx(0.05)
    assert base()["above"] == ["lateEpsGrowth", "salesGrowth"] and base()["contextFlag"]
    context["salesGrowth"] = 0.051
    assert not base()["flag"]
    context["capacity"] = 0.02
    assert base()["flag"]
    cfg["scenarios"][1]["valuation"]["exitPe"] = price(0.09999)
    assert not base()["flag"]
    context["filed"] = "2027-01-01"
    cfg["scenarios"][1]["valuation"]["exitPe"] = price(0.14999)
    assert not base()["flag"]
    cfg["scenarios"][1]["valuation"]["exitPe"] = price(0.15)
    assert base()["highGrowth"] and not base()["contextFlag"]


@pytest.mark.parametrize(
    "sym,case,years,pe,eps,turns",
    [
        ("ANET", "bull", 7, 32.24734, 18.553392865, 97.53 / 18.553392865),
        ("GOOG", "base", 5, 18.99249, 23.39541017, (57.55 + 30.98 + 9.76) / 23.39541017),
        ("PDD", "bear", 5, 12.109, 6.71963849, 274.63 / 69.8312),
    ],
)
def test_embedded_assets(sym, case, years, pe, eps, turns):
    cfg = example(sym, case=case, years=years, pe=pe, eps=eps)
    before = deepcopy(cfg)
    r = growth.report(cfg, NOW, dict(recentered={case: pe}))
    a = r["scenarios"][case]
    assert a["basis"] == "embedded"
    assert a["assetTurns"] == pytest.approx(turns, abs=0.001)
    assert price(a["impliedGrowth"]) == pytest.approx(pe - turns, abs=0.001)
    assert r["mechanicalUnadjusted"][case]["impliedGrowth"] == a["rawGrowth"]
    assert not a["flag"] and cfg == before
    if sym == "ANET":
        assert a["rawGrowth"] == pytest.approx(0.1612, abs=0.00005)
        assert a["impliedGrowth"] == pytest.approx(0.1369, abs=0.00005)
        assert "16.12% → 13.69%" in growth.summary(sym, r)


def test_embedded_assets_bound_to_earnings_path_and_vintage():
    cfg = example("ANET", pe=27.63532, years=7, eps=14.507829)
    prefs = cfg["model"]["preferences"]

    def base():
        return growth.report(cfg, NOW, {})["scenarios"]["base"]

    assert base()["basis"] == "embedded"
    prefs["overrides"]["epsAsOf"] = "2027-01-01"
    assert "gap" in base()
    prefs["overrides"]["epsAsOf"] = "2026-12-24"
    prefs["horizon"] = 5
    assert "gap" in base()
    prefs["horizon"] = 7
    prefs["dilutionRate"] = 0.1
    assert "gap" in base()
    prefs["dilutionRate"] = 0
    cfg["scenarios"][1]["valuation"]["exitPe"] = 36
    assert "gap" in base() and "flag" not in base()
    cfg["scenarios"][1]["valuation"].update(exitPe=27.63532, exitCashPerShare=83.06)
    assert "gap" in base()


def test_separate_cash_dividends_and_current_cash_cannot_change_the_multiple():
    cfg = example(pe=35)
    cfg["market"].update(netCashPerShare=30, dividendYield=10)
    cfg["model"]["preferences"]["cashHaircut"] = 0.8
    cfg["scenarios"][1]["valuation"]["exitCashPerShare"] = 28
    for a in growth.report(cfg, NOW, {})["scenarios"].values():
        assert a["basis"] == "separateCash" and a["assetTurns"] == 0
        assert a["rawGrowth"] == a["impliedGrowth"]


def test_special_cases_keep_raw_readings_outside_warnings():
    cfg = example()
    cfg["scenarios"][2]["name"] = "RETIRED BULL"
    cfg["model"]["preferences"]["fundSnapshot"] = {}
    r = growth.report(cfg, NOW, {})["scenarios"]
    assert "fund" in r["base"]["gap"] and "retired" in r["bull"]["gap"]
    assert r["bull"]["rawGrowth"] > 0.15 and "flag" not in r["bull"]
    cfg["scenarios"].pop()
    assert "gap" in growth.report(cfg, NOW, {})["scenarios"]["bull"]


def test_first_filings_and_context_freshness():
    cfg = example()
    annual = rows()
    for i, row in enumerate(annual):
        row.update(investedCapital=50 + 10 * i, operatingIncome=20 + i, revenue=100 * 1.2**i)
    ctx = exit_growth_context(cfg, annual, NOW)
    assert ctx["salesGrowth"] == pytest.approx(0.2) and ctx["salesYears"] == 3
    assert ctx["capacity"] > 0
    assert "capacity" not in exit_growth_context(cfg, annual, NOW, dict(financial=True))
    cfg["refresh"] = {"estimates": {"postExitGrowth": dict(anchors=ctx)}}
    assert growth.report(cfg, NOW, {})["anchors"] == ctx
    assert growth.report(cfg, date(2028, 1, 1), {})["anchors"] == {}
    assert exit_growth_context(cfg, annual, date(2025, 3, 1))["filed"] == annual[-2]["filed"]
    assert exit_growth_context(cfg, annual[-1:], NOW) == {}
    assert exit_growth_context(cfg, [], NOW) == {}


def test_event_hold_preserves_review_queue_and_summary(tmp_path):
    cfg = sample()
    cfg["scenarios"] = example()["scenarios"]
    state = cfg["refresh"]
    state.update(eventHold=True, drivers={}, issues=["hold"])
    before = deepcopy(cfg)
    refresh.estimate(cfg, {}, directory=tmp_path)
    estimates = state.pop("estimates")
    assert cfg == before and "baseExit" not in estimates
    state["estimates"] = estimates
    r = estimates["postExitGrowth"]
    assert r["advisory"] and r["mechanicalUnadjusted"] == {}
    assert all("gap" in x and "flag" not in x for x in r["scenarios"].values())
    (tmp_path / "index.json").write_text(json.dumps(dict(tickers=[dict(symbol="XYZ")])))
    (tmp_path / "XYZ.json").write_text(json.dumps(cfg))
    assert "event payoff" in refresh.review_summary(tmp_path)


def test_flag_is_not_a_publication_requirement_or_issue(tmp_path):
    cfg = example(pe=32)
    _, history = fixture()
    ref = policy.reference(cfg, history, NOW)
    decision = dict(reference=ref, override=note(ref["defaultPe"], 32, NOW))
    before = deepcopy(cfg)
    policy.apply(cfg, decision, NOW)
    assert cfg == before
    folder = tmp_path / "data" / "analysis"
    folder.mkdir(parents=True)
    (folder / "index.json").write_text(json.dumps(dict(tickers=[dict(symbol="ABC")])))
    (folder / "ABC.json").write_text(json.dumps(cfg))
    (folder / "ABC.history.json").write_text(json.dumps(history))
    result = policy.universe(folder, NOW)[0]
    assert result["postExitGrowth"]["scenarios"]["base"]["flag"]
    assert "postExitGrowth" not in result["reference"]
    assert not result["jointExpansion"]["selectedFlag"]
    assert "(high)" in growth.summary("ABC", result["postExitGrowth"])
