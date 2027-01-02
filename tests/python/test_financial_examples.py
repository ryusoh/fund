"""Small independent economic controls. All amounts are per share unless noted."""

import json
import math
import subprocess
from copy import deepcopy
from datetime import date, datetime

import pandas as pd
import pytest

from scripts.analysis import kelly_math as kelly
from scripts.analysis import sync_configs as sync
from scripts.analysis import valuation_freshness as clocks
from scripts.analysis.valuation_pit_controls import annual_cash
from tests.python.test_step02_apply_splits_values import _splits, _transactions, step02
from tests.python.test_step06_compute_twrr import step06

STAMP = "2026-01-07T18:00:00Z"


def example():
    return dict(
        symbol="EXAMPLE",
        market=dict(price=100, eps=5, marketDataUpdatedAt=STAMP, currency="USD"),
        risk=dict(volatility=0),
        position=dict(constraints=dict(maxWeight=0.1)),
        model=dict(preferences=dict(horizon=1, targetCagr=0.1, benchmark=0.065, kellyScale=0.5)),
        scenarios=[
            dict(id=name, name=name, prob=0.5, growth=dict(epsCagr=g), valuation=dict(exitPe=pe))
            for name, g, pe in [("Down", 0, 15), ("Up", 0.2, 25)]
        ],
    )


def board(cfg):
    script = """
    import fs from 'node:fs';
    import {computeMetrics,evaluateTickerDecision} from './js/pages/analysis/decision.js';
    const {cfg,stamp}=JSON.parse(fs.readFileSync(0,'utf8'));
    Date.now=()=>Date.parse(stamp);
    const m=computeMetrics(cfg);
    console.log(JSON.stringify([m,evaluateTickerDecision(cfg,m,{nowMs:Date.now()})]));
    """
    return json.loads(
        subprocess.check_output(
            ["node", "--input-type=module", "-e", script],
            text=True,
            input=json.dumps(dict(cfg=cfg, stamp=STAMP)),
            timeout=20,
        )
    )


def test_asymmetric_payoffs_and_geometric_guard():
    cfg = example()
    multiple, mean, states = sync._compute_scenario_metrics(cfg)
    assert (multiple, mean) == pytest.approx((1.125, 0.125))
    # Zero residual volatility gives a two-state first-order condition.
    full = 1.04 * (0.46 - 0.29) / (2 * 0.46 * 0.29)
    assert kelly.solve_gh7_kelly(states, 0) == pytest.approx(full)
    bounded = kelly.solve_brb_kelly(states, 0)
    assert 0 < bounded < full
    assert kelly.compute_brb_drawdown_bound(states, 0, bounded) <= 0.050001
    for benchmark, zone in [(0.065, "FAIR"), (0.06, "BUY")]:
        cfg["model"]["preferences"]["benchmark"] = benchmark
        m, d = board(cfg)
        assert m["expectedCagr"] == pytest.approx(0.125)
        assert m["geometricCagr"] == pytest.approx(math.sqrt(0.75 * 1.5) - 1)
        assert m["scaledKelly"] == pytest.approx(full / 2)
        assert d["bands"]["buy"] == pytest.approx(112.5 / 1.1)
        assert d["zone"] == zone
        assert d["targetWeight"] == 0.1


@pytest.mark.parametrize(("dilution", "cash"), [(0.1, None), (0, 0), (0, 3)])
def test_share_count_cash_and_reinvested_distribution(dilution, cash):
    cfg = example()
    cfg["market"].update(netCashPerShare=10, dividendYield=2)
    cfg["model"]["preferences"].update(dilutionRate=dilution, cashHaircut=0.5)
    if cash is not None:
        for scenario in cfg["scenarios"]:
            scenario["valuation"]["exitCashPerShare"] = cash
    # Dated zero removes the credit.
    price = 112.5 / (1 + dilution) + (5 if cash is None else cash)
    wealth = price * 1.02
    assert sync._compute_scenario_metrics(cfg)[0] == pytest.approx(wealth / 100)
    m, _ = board(cfg)
    assert m["expectedTerminalPrice"] == pytest.approx(price)
    assert m["expectedTerminalTotalValue"] == pytest.approx(wealth)


def test_buyback_changes_eps_once():
    cfg = example()
    # Unchanged profit of 50 over eight remaining shares instead of ten.
    cfg["market"]["eps"] = 50 / 8
    assert sync._compute_scenario_metrics(cfg)[0] == pytest.approx(1.125 * 10 / 8)
    cfg["model"]["preferences"]["dilutionRate"] = -0.2
    assert sync._compute_scenario_metrics(cfg) is None
    assert board(cfg)[0]["expectedCagr"] is None


def test_exact_deadlines_hold_and_thesis_precedence():
    cfg = example()
    refresh = cfg["refresh"] = dict(
        observedAt=STAMP, sizingUntil=STAMP, valuationUntil="2026-01-08T00:00:00Z"
    )
    now = datetime.fromisoformat(STAMP)
    assert clocks.eligibility(cfg, now) == clocks.Eligibility.VALUATION_ONLY
    m, _ = board(cfg)
    assert m["expectedCagr"] == 0.125 and m["fullKelly"] is None
    refresh["eventHold"] = True
    assert clocks.eligibility(cfg, now) == clocks.Eligibility.EVENT_ONLY
    assert board(cfg)[0]["expectedCagr"] is None
    refresh["valuationUntil"] = STAMP
    assert clocks.eligibility(cfg, now) == clocks.Eligibility.BLOCKED
    cfg["belief_state"] = dict(thesis_intact_probability=0.14)
    m, d = board(cfg)
    assert m["expectedCagr"] is None and d["zone"] == "THESIS_BROKEN"


def test_fx_is_applied_once_to_aggregate_financials(monkeypatch):
    epoch = datetime.fromisoformat(STAMP).timestamp()
    monkeypatch.setattr(sync, "_twd_per_usd", lambda day: 30 if str(day) == STAMP[:10] else None)
    info = dict(
        financialCurrency="TWD",
        mostRecentQuarter=epoch - 86400,
        sharesOutstanding=10,
        totalCash=600,
        totalDebt=300,
        ebitda=150,
    )
    quote = dict(currency="USD", quoteEpoch=epoch, price=10, marketCap=100)
    market = quote.copy()
    sync._tsm_enterprise(info, market)
    assert (market["enterpriseValue"], market["ebitda"]) == (90, 5)
    sync._tsm_enterprise(dict(info, sharesOutstanding=50), quote)
    assert "enterpriseValue" not in quote


def test_split_and_external_flows_cannot_manufacture_performance():
    lots = step02.apply_split_adjustments(
        _transactions([("2026-01-01", "X", 1)]), _splits([("X", "2026-01-02", 2)])
    )
    value = lots["adjusted_quantity"].iloc[0] * 50
    # Split, deposit 50, withdraw 30, then earn 10%.
    index = step06.compute_twrr(
        pd.Series([100, value, 150, 120, 132]), pd.Series([0, 0, -50, 30, 0])
    )
    assert index.tolist() == pytest.approx([1, 1, 1, 1, 1.1])


def test_research_respects_information_cutoff_and_preserves_source():
    filing = dict(
        filed="2026-01-06",
        accession="old",
        comparativeMismatch=False,
        revenue=100,
        cashMargin=0.3,
        sbcMargin=0.1,
        shares=10,
    )
    issuer = dict(statements=[filing, dict(filing, filed="2026-01-07", revenue=999)])
    before = deepcopy(issuer)
    _, owner = annual_cash(issuer, date(2026, 1, 7))
    assert owner == pytest.approx(2)
    assert issuer == before


@pytest.mark.parametrize(
    "alias", ["multiple", "precomputedMultiple", "precomputedCagr", "scenarioCagr"]
)
def test_diagnostic_core_and_dashboard_share_scenario_contract(alias):
    from scripts.analysis.belief_gap import analyze_ticker_gap

    cfg = example()
    cfg["scenarios"][0][alias] = 0.75 if "multiple" in alias.lower() else -0.25

    def check():
        core = sync._compute_scenario_metrics(cfg)
        metrics, _ = board(cfg)
        diagnostic = analyze_ticker_gap(
            "EXAMPLE", {"EXAMPLE": cfg}, {}, {}, snapshot_only=True, as_of=date(2026, 1, 7)
        )["valuation"]
        return core, metrics, diagnostic

    core, metrics, diagnostic = check()
    assert core[0] == metrics["expectedMultiple"] == diagnostic["expectedMultiple"] == 1.125
    assert diagnostic["recommendedWeight"] == pytest.approx(0.10)
    assert diagnostic["bands"]["strongBuy"] == pytest.approx(112.5 / 1.15)
    cfg["scenarios"][0][alias] += 0.1
    core, metrics, diagnostic = check()
    assert core is None
    assert metrics["expectedMultiple"] is None
    assert diagnostic is None
