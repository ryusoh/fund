"""Public fixture with a non-calendar close. No live market dependencies."""

import json
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import annual_plan as ap
from scripts.analysis import annual_replay as replay
from scripts.analysis import scenario_checkpoints as ck
from scripts.analysis import valuation_inputs as vi
from scripts.analysis import verify_thesis as vt
from scripts.analysis.belief_gap import resolve_scenario_eps_at_time

DAY = date(2026, 12, 27)


@pytest.fixture()
def case():
    cfg = dict(
        symbol="ONE",
        market=dict(price=20, eps=2, dividendYield=0),
        position=dict(shares=0),
        predictions=[dict(id="manual", registered_date="2026-12-01")],
        derived=dict(fairValueRange={}),
        model=dict(preferences=dict(horizon=3, overrides=dict(eps=2), benchmark=dict(value=0.1))),
        scenarios=[
            dict(id=s, name=s, prob=p, growth=dict(epsCagr=r), valuation=dict(exitPe=10))
            for s, p, r in [("bear", 0.25, 0), ("base", 0.5, 0.1), ("bull", 0.25, 0.4)]
        ],
    )
    cfg["scenarios"][1]["growth"].update(nearTermYears=2, nearTermCagr=0.1)
    plan = dict(
        intent="migration",
        basis="GAAP",
        unit="share",
        currency="USD",
        source="issuer table",
        parent=ap.assumptions_key(cfg),
        reason="Preserve terminal",
        paths=dict(base=dict(eps=[2.3, 2.42, 2.662], revenueB=[3, 4, 5])),
        ends=[f"{y}-01-31" for y in range(2028, 2031)],
        reviewDates=[f"{y}-03-31" for y in range(2028, 2031)],
    )
    return cfg, plan


def test_projection(case, tmp_path, capsys):
    cfg, plan = case
    root = tmp_path / "repo"
    path = root / "data/analysis/ONE.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(cfg))
    src = root / "valuation/assumptions/ONE.json"
    src.parent.mkdir(parents=True)
    src.write_text(json.dumps(vi.authored(cfg)))
    inp = tmp_path / "plan.json"
    inp.write_text(json.dumps(plan))
    replay.main([str(path)])
    assert capsys.readouterr().out.strip() == plan["parent"]
    dest = tmp_path / "private"
    args = [str(path), "--plan", str(inp), "--output", str(dest), "--as-of", str(DAY)]
    replay.main(args)
    result = json.loads(capsys.readouterr().out)
    assert abs(result["change"]) < 1e-7
    assert result["after"]["checkpoints"]["checkpoint:ONE:fy2028:base"] == 2.3
    with pytest.raises(FileExistsError):
        replay.main(args)
    with pytest.raises(ValueError, match="outside"):
        replay.main(args + ["--output", str(root)])
    cfg2 = vi.compose(dest / "data/analysis/ONE.json", cfg)
    assert cfg2["predictions"][0] == cfg["predictions"][0]
    new = ck.build_checkpoints(cfg2, date(2027, 1, 1), refresh=True)
    assert new[0]["target_date"] == "2028-03-31" and "GAAP EPS" in new[0]["claim"]
    assert vt.check_annual_plan(cfg2, cfg)["status"] == "PASS"
    assert vt.check_annual_plan(cfg, cfg2)["status"] == "FAIL"
    assert vt.check_annual_plan(cfg2, cfg2)["status"] == "PASS"
    assert json.loads(path.read_text()) == cfg
    g = cfg2["scenarios"][1]["growth"]
    assert resolve_scenario_eps_at_time(2, g, 2.5, 3) == pytest.approx((2.42 + 2.662) / 2)
    cfg2["predictions"][1]["target_date"] = "2029-05-31"
    assert vt.check_checkpoint_scenario_parity(cfg2)["status"] == "FAIL"
    g["epsCagr"] = 0.12
    assert vt.check_annual_plan(cfg2, cfg)["status"] == "FAIL"


def test_migration_and_repricing(case):
    cfg, p = case
    p["unit"] = "ADS"
    p["ordinaryPerADS"] = 5
    new = replay.candidate(cfg, p, DAY)
    assert new["predictions"][-1]["unit"] == "USD/ADS"
    q = deepcopy(p)
    q.update(parent=ap.assumptions_key(new), reason="More precision")
    replay.candidate(new, q, DAY)
    q["paths"]["base"]["eps"][0] = 2.31
    with pytest.raises(ValueError, match="fiscal path"):
        replay.candidate(new, q, DAY)
    q["intent"] = "economics"
    q["paths"]["base"]["exitEquityPerShare"] = 27
    revised = replay.candidate(new, q, DAY)
    assert revised["scenarios"][1]["valuation"]["exitPe"] == pytest.approx(27 / 2.662)
    assert "exitPe" not in vi.authored(revised)["scenarios"][1]["valuation"]
    with pytest.raises(ValueError, match="already supplies"):
        ap.project(revised)
    with pytest.raises(ValueError, match="parent"):
        replay.candidate(cfg, q, DAY)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("ends", ["2027-01-31"] * 3),
        ("reviewDates", ["2027-01-31"] * 3),
        ("currency", "EUR"),
        ("unit", "ADS"),
        ("intent", ""),
        ("source", ""),
        ("paths", dict(other={})),
        ("paths", dict(base=dict(eps=[1, 2, 4]))),
        ("paths", dict(base=dict(eps=[1, 2, float("nan")]))),
        ("paths", dict(base=dict(eps=[1, 2, 2.662], revenueB=[1]))),
    ],
)
def test_invalid_plans(case, field, bad):
    cfg, plan = case
    plan[field] = bad
    with pytest.raises(ValueError):
        replay.candidate(cfg, plan, DAY)


def test_invariant_intents_and_crossings(case):
    cfg, plan = case
    plan["intent"] = "timing"
    plan["paths"]["base"]["eps"][-1] = 4
    with pytest.raises(ValueError, match="terminal"):
        replay.candidate(cfg, plan, DAY)
    plan["intent"] = "economics"
    plan["paths"]["base"]["eps"][0] = 3.0
    result = replay.candidate(cfg, plan, DAY)
    annual = {r["id"]: r for r in result["predictions"]}
    assert annual["checkpoint:ONE:fy2028:base"]["probability"] == 0.5
    assert annual["checkpoint:ONE:fy2028:bull"]["probability"] == 0.75
    result["predictions"].pop()
    assert vt.check_checkpoint_scenario_parity(result)["status"] == "FAIL"
    plan["paths"]["base"]["exitEquityPerShare"] = 50
    for item in ("dilutionRate", "cashHaircut"):
        copy = deepcopy(cfg)
        copy["model"]["preferences"][item] = 0.1
        assert ap.assumptions_key(copy) != plan["parent"]
        with pytest.raises(ValueError, match="adjustments"):
            replay.candidate(copy, dict(plan, parent=ap.assumptions_key(copy)), DAY)
    cfg["model"]["preferences"]["overrides"]["baseEnd"] = "2025-12-31"
    with pytest.raises(ValueError, match="misses base"):
        replay.candidate(cfg, dict(plan, parent=ap.assumptions_key(cfg)), DAY)


def test_preserve_existing_schedule(case):
    cfg, _ = case
    cfg["predictions"] += [
        dict(
            id=f"checkpoint:ONE:fy{y}:base",
            target_date=f"{y}-03-31",
            claim=f"FY{y} normalized EPS >= 1",
        )
        for y in range(2028, 2031)
    ]
    for today in (DAY, date(2027, 1, 1)):
        props = ck.build_checkpoints(cfg, today, refresh=True)
        assert props[0]["target_date"] == "2028-03-31"
        assert props[0]["claim"].startswith("FY2028 normalized EPS")


def test_resolved_archive(case):
    cfg, plan = case
    prior = dict(id="checkpoint:ONE:fy2026:base", resolved=True, modeled_value=3.1)
    cfg["predictions"].append(prior)
    updated = replay.candidate(cfg, plan, DAY)
    assert prior in updated["predictions"]
    updated["predictions"].append(dict(prior))
    assert vt.check_checkpoint_scenario_parity(updated)["status"] == "FAIL"
