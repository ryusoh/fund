"""Offline paired return and parameter experiments."""

import json
import math
from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from scripts.analysis import sync_configs
from scripts.analysis import valuation_distribution as study
from scripts.analysis import valuation_inference as model

NOW = datetime(2026, 1, 2, 16, tzinfo=timezone.utc)


def fixture(root, now=NOW):
    directory = root / "analysis"
    directory.mkdir(exist_ok=True)
    (directory / "index.json").write_text('{"tickers":[{"symbol":"ABC"}]}')
    cfg = dict(
        symbol="ABC",
        model=dict(preferences=dict(horizon=2, kellyScale=0.35)),
        market=dict(
            price=100,
            eps=10,
            currency="USD",
            marketDataUpdatedAt=now.isoformat(),
            historicalMultiples=dict(peP25=4, peMedian=8, peP75=12),
        ),
        risk=dict(volatility=0.3),
        position=dict(constraints=dict(maxWeight=0.1)),
        scenarios=[
            dict(
                id=k,
                macroState="ai_capex_" + k,
                prob=p,
                growth=dict(
                    nearTermYears=1,
                    nearTermCagr=0.1,
                    nearTermCagrSigma=0.03,
                    epsCagr=0.1,
                    epsCagrSigma=0.02,
                ),
                valuation=dict(exitPe=pe, exitPeSigma=1),
            )
            for k, p, pe in zip(
                ("bull", "base", "bear"), (0.2, 0.55, 0.25), (15, 10, 5), strict=True
            )
        ],
    )
    cfg["scenarios"][1]["drivers"] = dict(
        horizonYears=2, derivedRevenueB=6, netMargin=0.2, sharesM=100
    )
    (directory / "ABC.json").write_text(json.dumps(cfg))
    history = dict(
        symbol="ABC",
        asOf=now.isoformat(),
        epsPointInTimeCertified=True,
        eps=[dict(d=f"{2020+i}-01-01", v=2**i) for i in range(6)],
    )
    (directory / "ABC.history.json").write_text(json.dumps(history))
    (root / "rf_daily_rates.csv").write_text("date,rf_annual\n2026-01-01,0.03\n2026-01-02,0.99\n")
    return directory, cfg


def test_replay_and_delayed_learning(tmp_path):
    directory, cfg = fixture(tmp_path)
    state = tmp_path / "study"

    def run(now):
        return study.run(directory, state, lambda: now, lambda _, a, b: {a: 100, b: 25})

    report = run(NOW)
    item = report["registered"]["24"]["inference"]["ABC"]
    assert item["points"]["authored"] == pytest.approx(item["points"]["learned"])
    assert 0 <= item["conditionalSize"] <= 0.1
    path = state / "plans/2026-01.json"
    before = path.read_bytes()
    record = study._read(path)["snapshot"]["groups"][0]["rows"]["ABC"]["inference"]
    assert record["inputs"]["rate"]["value"] == 0.03
    assert record["inputs"]["fit"]["trials"] == 3
    assert record["arms"]["drivers"]["values"][1] == pytest.approx(math.sqrt(1.2) - 1)
    assert record["arms"]["history"]["parameters"][0]["growth"]["epsCagr"] == pytest.approx(0.12)
    assert record["arms"]["history"]["values"][2] <= record["arms"]["authored"]["values"][2]
    assert cfg == json.loads((directory / "ABC.json").read_text())
    due = NOW.replace(year=2028, month=2)
    fixture(tmp_path, due)
    assert not run(due)["assessment"]
    later = due + timedelta(days=31)
    fixture(tmp_path, later)
    result = run(later)
    score = result["assessment"]["24"]["inferenceScores"][0]
    assert score["families"] == {"ai_capex": 1}
    assert score["crps"]["authored"] == pytest.approx(score["crps"]["learned"])
    assert before == path.read_bytes()
    assert model._regime_mass(dict(bull=0.2, base=0.55, bear=0.25), [1])["bear"] == pytest.approx(
        0.4
    )


def test_version_downside_and_shrinkage():
    a = dict.fromkeys(model.ARMS, 0.4)
    loss = dict(
        version=model.VERSION,
        crps={**a, "history": 0.2, "drivers": 0.1},
        brier={**a, "drivers": 0.5},
    )
    mix = model.weights([{"inference": loss}])
    assert mix["drivers"] == 0 and 0 < mix["history"] < 0.2
    assert sum(mix.values()) == pytest.approx(1)
    assert model.weights([{"inference": {**loss, "version": "old"}}])["authored"] == 1


def test_ticker_sync_preserves_inference_inputs(tmp_path):
    _, cfg = fixture(tmp_path)
    day = NOW.date()
    entries = [dict(source="statement", basis="adjusted", delta=1, available="2025-12-31")]
    cfg["model"]["preferences"]["overrides"] = dict(
        eps=11, epsBasis="adjusted", epsBridge=entries, unrelated=["discard"]
    )
    cfg["market"]["consensus"] = dict(
        fy1=dict(fiscalEnd="2027-01-01", baseEnd="2025-01-01", basis="adjusted", epsAvg=14)
    )
    synced = sync_configs.ensure_structure("ABC", cfg)
    assert model.bridge(synced, day)["status"] == "reconciled"
    assert model._street(synced, day)
    assert "unrelated" not in synced["model"]["preferences"]["overrides"]
    synced["market"]["consensus"]["fy1"]["basis"] = "reported"
    assert not model._street(synced, day)


def test_bridge_inputs_and_eligibility(tmp_path):
    directory, cfg = fixture(tmp_path)
    day = NOW.date()
    assert model.rate(directory, day + timedelta(days=30)) == {}
    assert model.growth_samples({}, day) == []
    assert model.persistence([0, 1]) == {}
    assert model._bounded(2, 10, None) == 2
    ov = dict(
        eps=11,
        epsBasis="adjusted",
        epsBridge=[dict(source="statement", basis="adjusted", delta=1, available="2025-12-31")],
    )
    cfg["model"]["preferences"]["overrides"] = ov
    assert model.bridge(cfg, day)["status"] == "reconciled"
    ov["eps"] = 12
    with pytest.raises(ValueError, match="mismatch"):
        model.bridge(cfg, day)
    ov["epsBridge"][0]["available"] = "2027-01-01"
    with pytest.raises(ValueError, match="Unverified"):
        model.bridge(cfg, day)
    fy = dict(fiscalEnd="2027-01-01", baseEnd="2025-01-01", basis="reported", epsAvg=14)
    cfg["market"]["consensus"] = dict(fy1=fy)
    assert not model._street(cfg, day)
    fy["basis"] = "adjusted"
    assert model._street(cfg, day)["years"] == pytest.approx(2, abs=0.01)
    cfg["predictions"] = [
        dict(
            id="p",
            direction="bullish",
            registered_date="2025-01-01",
            target_date="2025-10-01",
            resolved_date="2025-11-01",
            outcome_available_date="2025-10-01",
            resolved=True,
            outcome=True,
            probability=0.9,
        )
    ] * 2
    assert model.reliability(cfg, day)["groups"] == 1
    assert model.reliability(cfg, day)["weight"] > 0
    assert not model.reliability(cfg, day.replace(year=2025))["groups"]


def test_panel_and_evidence(tmp_path):
    directory, cfg = fixture(tmp_path)
    rows = [
        dict(
            start=f"{y}-01-01",
            end=f"{y}-12-31",
            filed=f"{y+1}-01-01",
            accession=str(y),
            margin=0.2,
            shares=100,
            revenue=100 * 1.1 ** (y - 2022),
        )
        for y in range(2022, 2026)
    ]
    panel = tmp_path / "valuation_drivers"
    panel.mkdir()
    (panel / "20260101T000000000000.json").write_text(
        json.dumps(dict(asOf="2026-01-01", issuers={"ABC": {"statements": rows}}))
    )
    data = model.panel_at(tmp_path / "study", NOW)
    info = model.inputs(directory, cfg, NOW, data["issuers"])
    assert model._anchor(info, 2) == pytest.approx(math.log(1.1))
    rows[-1]["comparativeMismatch"] = True
    assert not model.economics(rows, NOW.date())
    info.update(
        tilt=0.4,
        skill={"weight": 1},
        posterior={
            "base.exitPe": {"mean": 12, "sigma": 0.8},
            "bear.exitPe": {"mean": 7, "sigma": 1},
        },
    )
    orig = deepcopy(cfg)
    item = model.challenger(cfg, info, "evidence")
    assert item["mass"][0] > 0.2
    assert item["parameters"][1]["valuation"]["exitPe"] == 12
    assert item["parameters"][2]["valuation"]["exitPe"] == 5
    assert orig == cfg
    cfg["model"]["preferences"]["dilutionRate"] = 0.02
    with pytest.raises(ValueError, match="dilution"):
        model.challenger(cfg, info, "drivers")


def test_frozen_signed_forecasts_and_cash(tmp_path):
    _, cfg = fixture(tmp_path)
    p = dict(
        id="x", direction="bullish", claim="unit volume", target_date="2025-11-01", probability=0.7
    )
    answer = dict(outcome=True, resolved_date="2025-12-01", outcome_available_date="2025-11-15")
    cfg["predictions"] = [dict(p, **answer, resolved=True, direction="bearish")]
    ledger = tmp_path / "valuation_thesis"
    state = tmp_path / "study"
    day = NOW.date()
    key = model._hash(dict(symbol="ABC", id="x"))
    plan = study._save(
        ledger / "plans" / f"{key}.json",
        dict(source=dict(p, symbol="ABC"), registeredAt="2025-01-01"),
    )
    assert not model.frozen_claims(state, cfg, day)["predictions"]
    digest = plan["digest"]
    study._save(
        ledger / "scores" / f"{digest}.json",
        dict(origin=digest, answer=answer, observed="2025-12-23"),
    )
    assert model.frozen_claims(state, cfg, day)["predictions"][0]["direction"] == "bullish"
    assert not model.frozen_claims(state, cfg, day.replace(year=2025))["predictions"]
    cfg["market"].update(
        netCashPerShare=10,
        cashRecovery=dict(
            source="report", available="2025-01-01", restrictedPerShare=2, taxPerShare=1
        ),
    )
    assert model.cash_credit(cfg, day)["haircut"] == 0.7
    with pytest.raises(ValueError, match="cash recovery"):
        model.cash_credit(cfg, day.replace(year=2024))


def test_robustness_drops_single_winner():
    row = dict(values=[0], mass=[1], point=0)
    arms = dict.fromkeys((*model.ARMS, "learned"), row)
    arms["history"] = dict(values=[0.5], mass=[1], point=0.5)
    registration = {
        "inference": dict(version=model.VERSION, inputs={"regime": {"family": None}}, arms=arms)
    }
    scores = study._compare(
        dict.fromkeys("ABC", registration),
        {"A": {"annualized": 0.5}, "B": {"annualized": 0.2}, "C": {"annualized": 0.2}},
    )
    assert scores["crps"]["history"] < scores["crps"]["authored"]
    assert scores["leaveOneOutGain"]["history"] < 0
    periods = [{"inference": scores}]
    assert model.weights(periods)["history"] == 0
    assert model.uncertainty(periods) == {}
    assert model.uncertainty(periods * 2)["authored"] == pytest.approx(math.sqrt(0.11))


def test_photronics_operating_bridge_excludes_nonoperating_income_once():
    day = datetime(2026, 12, 31, tzinfo=timezone.utc).date()
    reported = 122.703 / 58.624
    normalized = 223.337 * 0.79 * 0.69 / 58.624
    excluded = 35.326 * 0.79 * 0.69 / 58.624
    entries = [
        dict(source="FY26 10-K", basis=basis, delta=round(delta, 8), available="2026-12-28")
        for basis, delta in [
            ("rounding", reported - 2.09),
            ("tax and minority interests", normalized - reported),
            ("net other income", -excluded),
        ]
    ]
    overrides = dict(eps=1.75, epsAsOf="2026-12-28", baseEnd="2026-10-31", epsBridge=entries)
    cfg = dict(
        symbol="PLAB", market=dict(eps=2.09), model=dict(preferences=dict(overrides=overrides))
    )
    # Even a matching vendor number cannot replace a missing or stale filing.
    with pytest.raises(ValueError, match="filing period"):
        model.bridge(cfg, day)
    cfg["refresh"] = dict(filedEps=dict(end="2026-10-31", d="2026-12-17", v=2.09))
    with pytest.raises(ValueError, match="filing period"):
        model.bridge(cfg, day + timedelta(days=136))
    cfg["market"]["eps"] = 2.84
    assert model.bridge(cfg, day)["status"] == "reconciled"
    entries.append(entries[-1])
    with pytest.raises(ValueError, match="mismatch"):
        model.bridge(cfg, day)


def test_fy26_broadcom_and_trailing_marvell_eps_reconcile_once():
    day = datetime(2026, 12, 31, tzinfo=timezone.utc).date()
    cases = [
        (
            9.31,
            10.33,
            (54.742 + 7.948 - 2.656) * 0.84 / 4.883,
            "FY26 10-K and December 25 model tax",
            [0.00107925, 1.89965185, 1.08375998, -1.96711857],
        ),
        (
            3.07 - 2.61 + 1.14,
            3.65,
            2.84 - 2.05 + 2.86,
            "FY26 and Q3 FY27 earnings releases",
            [-1.60, 3.65],
        ),
    ]
    for reported, target, expected, source, deltas in cases:
        entries = [
            dict(delta=d, basis="diluted EPS", source=source, available="2026-12-25")
            for d in deltas
        ]
        overrides = dict(eps=target, epsBridge=entries)
        cfg = dict(
            market=dict(eps=round(reported, 2)), model=dict(preferences=dict(overrides=overrides))
        )
        result = model.bridge(cfg, day)
        assert result["status"] == "reconciled"
        assert result["base"] == pytest.approx(expected, abs=0.005)
        assert reported + math.fsum(r["delta"] for r in result["entries"]) == pytest.approx(
            expected, abs=1e-7
        )
        cfg["market"]["eps"] += 0.01
        with pytest.raises(ValueError, match="mismatch"):
            model.bridge(cfg, day)
