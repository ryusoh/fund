"""The operating case sets the level independently of the old scenario values."""

import json
from argparse import Namespace
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import valuation_anchors as anchors
from scripts.analysis.belief_gap import _build_scenario_outcomes
from tests.python.test_underwriting import discoveries, plan
from tests.python.test_valuation_anchors import inputs, outlook, rows

DAY = date(2025, 3, 1)


def setup_case():
    settings, cfg, proposal = inputs()
    proposal["underwriting"] = dict(plan(), investigations=discoveries())
    cfg["scenarios"] = [
        dict(
            id=name,
            prob=prob,
            growth=dict(nearTermYears=2, nearTermCagr=0.15, firstYearEps=2.3, epsCagr=0.1),
            valuation=dict(exitPe=20),
        )
        for name, prob in (("bull", 0.25), ("base", 0.5), ("bear", 0.25))
    ]
    return anchors.prepare(cfg, settings, rows(), DAY), cfg, proposal


def test_unshrunk_levels_round_trip_and_ignore_prior():
    ref, cfg, proposal = setup_case()
    cfg["model"]["preferences"]["dilutionRate"] = 0.02
    cfg["market"]["netCashPerShare"] = 2
    cfg["model"]["preferences"]["cashHaircut"] = 0.5
    cfg["scenarios"][1]["valuation"]["exitCashPerShare"] = 50
    forecast = anchors.audit(ref, cfg, proposal)
    bridge = anchors.parameter_bridge(forecast)
    assert bridge["bull"]["implied"]["nearTermCagr"] > 0.17
    assert bridge["bear"]["implied"]["nearTermCagr"] < -0.15
    assert bridge["base"]["implied"]["epsCagr"] == pytest.approx(0.02)
    assert bridge["base"]["implied"]["firstYearEps"] == pytest.approx(2.04)
    assert bridge["base"]["implied"]["prob"] == 0.6
    assert bridge["base"]["implied"]["exitPe"] < 10
    changed = deepcopy(cfg)
    changed["market"]["price"] = 90
    changed["position"] = dict(shares=1000)
    new_ref = anchors.prepare(changed, ref["settings"], rows(), DAY)
    for case in changed["scenarios"]:
        case["growth"].update(nearTermCagr=-0.1, firstYearEps=1, epsCagr=-0.1, epsCagrSigma=0.01)
        case["valuation"]["exitPe"] = 7
        case["prob"] = 1 / 3
    other = anchors.parameter_bridge(anchors.audit(new_ref, changed, proposal))
    for case in cfg["scenarios"]:
        name = case["id"]
        target = bridge[name]["implied"]
        assert other[name]["implied"] == target
        for key, value in target.items():
            if key == "prob":
                case[key] = value
            else:
                case["growth" if key in case["growth"] else "valuation"][key] = value
    cases = forecast["underwriting"]["valuation"]["horizons"]["5"]["cases"]
    outcomes = _build_scenario_outcomes(cfg, 2, 10, 5, 0)
    for outcome in outcomes:
        expected = cases[outcome["id"]]
        assert outcome["terminalEps"] == pytest.approx(expected["eps"])
        assert outcome["terminalTotalValue"] == pytest.approx(expected["equity"])
    aligned = anchors.parameter_bridge(anchors.audit(ref, cfg, proposal))
    assert all(not row["residual"] for row in aligned.values())
    assert aligned["base"]["unmatched"] == ["missing live drivers"]


def test_small_edit_cannot_hide_offsetting_stage_errors():
    ref, cfg, proposal = setup_case()
    base = cfg["scenarios"][1]
    base["growth"].update(nearTermCagr=0.014, epsCagr=1.014 ** (-2 / 3) - 1, firstYearEps=2)
    base.update(prob=0.6, valuation=dict(exitPe=11.46))
    current = anchors.audit(ref, cfg, proposal)
    assert not any(k.startswith(("shadow.base.", "scenario.")) for k in current["requiresEvidence"])
    evidence = dict.fromkeys(current["requiresEvidence"], plan()["evidence"]["rates"])
    evidence["outlook"] = outlook()
    key = "parameters.base"
    assert key in anchors.review(current, evidence, DAY)
    residual = anchors.parameter_bridge(current)["base"]["residual"]
    assert set(residual) == {"nearTermCagr", "epsCagr"}
    evidence[key] = dict(plan()["evidence"]["service"], residual=residual)
    assert key not in anchors.review(current, evidence, DAY)
    base["growth"]["nearTermCagr"] = 0.013
    assert key in anchors.review(anchors.audit(ref, cfg, proposal), evidence, DAY)


def test_parameters_reads_frozen_and_revised_plans_without_writing(tmp_path):
    ref, cfg, proposal = setup_case()
    ticker = tmp_path / "data" / "analysis" / "ABC.json"
    ticker.parent.mkdir(parents=True)
    ticker.write_text(json.dumps(cfg))
    run = tmp_path / "ABC" / DAY.isoformat()
    run.mkdir(parents=True)
    (run / "reference.json").write_text(json.dumps(ref))
    source = tmp_path / "proposal.json"
    source.write_text(json.dumps(proposal))
    args = Namespace(action="register", symbol="ABC", input=source, archive=tmp_path)
    anchors._run(args, tmp_path, DAY)
    forecast = (run / "forecast.json").read_bytes()
    proposal["underwriting"]["cases"]["bull"]["years"][4]["segments"]["service"]["units"] = 11
    source.write_text(json.dumps(proposal))
    args.action = "parameters"
    report = anchors._run(args, tmp_path, DAY)
    assert report["reviewed"]["bull"]["implied"]["epsCagr"] > 0.1
    assert report["independent"]["bull"]["implied"]["epsCagr"] == pytest.approx(0)
    assert ticker.read_text() == json.dumps(cfg)
    assert (run / "forecast.json").read_bytes() == forecast
    assert not (run / "review.json").exists()
    assert not report["marketChanged"]
    # Preview revised inputs before a sync and even if a refresh changed the market clock.
    assumptions = tmp_path / "valuation" / "assumptions" / "ABC.json"
    assumptions.parent.mkdir(parents=True)
    revised = dict(
        symbol="ABC",
        model=dict(preferences=dict(horizon=5)),
        scenarios=deepcopy(cfg["scenarios"]),
        position={},
    )
    revised["scenarios"][1]["valuation"]["exitPe"] = 30
    assumptions.write_text(json.dumps(revised))
    cfg["market"].update(marketDataUpdatedAt="2025-03-01T10:00:00Z", eps=5)
    ticker.write_text(json.dumps(cfg))
    preview = anchors._run(args, tmp_path, DAY)
    assert preview["marketChanged"]
    assert preview["registeredMarketAsOf"] == "2025-03-01"
    assert preview["reviewed"]["base"]["startingEps"] == 2
    assert preview["reviewed"]["base"]["proposed"]["exitPe"] == 30
    assert preview["postExitGrowth"]["scenarios"]["base"]["highGrowth"]
    assert not report["postExitGrowth"]["scenarios"]["base"]["flag"]
    assert preview["independent"] == report["independent"]
    assert ticker.read_text() == json.dumps(cfg)
    assert assumptions.read_text() == json.dumps(revised)
    args.action = "review"
    with pytest.raises(ValueError, match="market changed"):
        anchors._run(args, tmp_path, DAY)
    assert not (run / "review.json").exists()


def test_offsetting_segment_forecasts_survive_a_flat_total():
    ref, cfg, proposal = setup_case()
    base = cfg["scenarios"][1]
    base["drivers"] = dict(
        horizonYears=5,
        netMargin=0.2,
        sharesM=10 / 1e6,
        revenueBuild=[dict(id="box", valueB=0.502), dict(id="service", valueB=0.498)],
    )
    current = anchors.audit(ref, cfg, proposal)
    record = current["underwriting"]
    # Two forecasts have identical total revenue and earnings but different mix.
    record["valuation"]["annual"]["base"][4]["sales"] = {"box": 404e6, "service": 596e6}
    result = anchors.parameter_bridge(current)["base"]
    assert result["residual"]["salesB.box"] == 0.098
    assert result["residual"]["salesB.service"] == -0.098
    assert result["unmatched"] == []
    base["drivers"]["revenueBuild"][0]["id"] = "other"
    assert "map unmatched segments" in anchors.parameter_bridge(current)["base"]["unmatched"]
    base["drivers"]["horizonYears"] = 4
    assert "reconcile driver horizon" in anchors.parameter_bridge(current)["base"]["unmatched"]


def test_dates_and_incomparable_bases():
    from tests.python.test_underwriting import dated_plan

    settings, cfg, proposal = inputs()
    p = dated_plan()
    day = date(2025, 3, 1)
    p.update(asOf=day.isoformat(), stubThrough=day.isoformat())
    proposal["underwriting"] = p
    ref = anchors.prepare(cfg, settings | dict(version=2), rows(), day)
    base = cfg["scenarios"][0]
    base.update(prob=0.6, growth=dict(nearTermYears=1, nearTermCagr=0.1, epsCagr=0.12))

    def compare():
        return anchors.parameter_bridge(anchors.audit(ref, cfg, proposal))["base"]

    result = compare()
    assert result["modelYears"] == 5
    assert result["elapsedYears"] == pytest.approx(4.84, abs=0.01)
    assert result["implied"]["epsCagr"] == pytest.approx(0)
    cfg["model"]["preferences"].update(horizon=4.84, fiscalEnds=settings["ends"])
    assert "epsCagr" not in compare()["implied"]
    base.update(growth=dict(epsCagr=0.12, interimEps=[2] * 4))
    assert "epsCagr" not in compare()["implied"]
    base.update(growth=dict(epsCagr=0.12))
    assert compare()["implied"]["epsCagr"] == pytest.approx(0)
    proposal["path"][0]["epsBridge"] = 0.07
    assert compare()["implied"] == {"prob": 0.6}
    cfg["model"]["preferences"] = dict(horizon=10)
    assert compare()["unmatched"] == ["unmatched operating exit"]


def test_infeasible_growth_and_cash_do_not_fall_back_to_prior():
    ref, cfg, proposal = setup_case()
    current = anchors.audit(ref, cfg, proposal)
    base = cfg["scenarios"][1]
    base["growth"]["nearTermYears"] = 1.5
    assert "epsCagr" not in anchors.parameter_bridge(current)["base"]["implied"]
    base["growth"]["nearTermYears"] = 2
    annual = current["underwriting"]["valuation"]["annual"]["base"]
    for i in range(2):
        annual[i]["eps"] = -1
        assert "epsCagr" not in anchors.parameter_bridge(current)["base"]["implied"]
        annual[i]["eps"] = 2
    cfg["model"]["preferences"]["cashHaircut"] = 1
    cfg["market"]["netCashPerShare"] = 100
    assert "exitPe" not in anchors.parameter_bridge(current)["base"]["implied"]
    cfg["model"]["preferences"]["dilutionRate"] = 1
    with pytest.raises(ValueError, match="invalid balance"):
        anchors.parameter_bridge(current)


def test_equal_earnings_do_not_hide_changed_margin_and_share_count():
    ref, cfg, proposal = setup_case()
    base = cfg["scenarios"][1]
    base.update(growth=dict(epsCagr=0), prob=0.6, valuation=dict(exitPe=11.46))
    base["drivers"] = dict(horizonYears=5, netMargin=0.4, sharesM=20 / 1e6)
    current = anchors.audit(ref, cfg, proposal)
    check = anchors.parameter_bridge(current)["base"]
    assert check["residual"] == {"netMargin": 0.2, "sharesM": 0.00001}
    assert "parameters.base" in anchors.review(current, {}, DAY)


@pytest.mark.parametrize("units, direction", [(7, 1), (3, -1), (5, 0)])
def test_evidence_can_raise_lower_or_confirm_the_same_base(units, direction):
    ref, cfg, proposal = setup_case()
    base = cfg["scenarios"][1]
    base.update(growth=dict(epsCagr=0), prob=0.6, valuation=dict(exitPe=11.46))
    base["drivers"] = dict(
        horizonYears=5,
        netMargin=0.2,
        sharesM=10 / 1e6,
        revenueBuild=[dict(id="box", valueB=50 / 1e9), dict(id="service", valueB=50 / 1e9)],
    )
    for year, row in zip(
        proposal["underwriting"]["cases"]["base"]["years"], proposal["path"], strict=False
    ):
        year["segments"]["service"]["units"] = units
        sales = 50 + 10 * units
        profit = sales / 2 - 20
        row.update(
            revenue=sales,
            netMargin=profit * (2 / 3) / sales,
            operatingMargin=profit / sales,
            ocf=profit * (2 / 3) - 8,
        )
    current = anchors.audit(ref, cfg, proposal)
    case = anchors.parameter_bridge(current)["base"]
    assert not case["unmatched"]
    if direction:
        assert case["implied"]["epsCagr"] * direction > 0.05
        assert (case["operatingExitEquity"] - 22.92) * direction > 0
        assert "parameters.base" in anchors.review(current, {}, DAY)
    else:
        assert not case["residual"]
        assert "parameters.base" not in anchors.review(current, {}, DAY)


def test_parameter_preview_requires_frozen_underwriting(tmp_path):
    ref, cfg, proposal = setup_case()
    proposal.pop("underwriting")
    ticker = tmp_path / "data" / "analysis" / "ABC.json"
    ticker.parent.mkdir(parents=True)
    ticker.write_text(json.dumps(cfg))
    run = tmp_path / "ABC" / DAY.isoformat()
    run.mkdir(parents=True)
    (run / "forecast.json").write_text(json.dumps(anchors.audit(ref, cfg, proposal)))
    args = Namespace(action="parameters", symbol="ABC", archive=tmp_path)
    with pytest.raises(ValueError, match="registered operating plan"):
        anchors._run(args, tmp_path, DAY)
