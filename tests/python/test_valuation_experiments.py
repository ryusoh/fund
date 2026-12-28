"""Controlled probability, operating and return tests on a synthetic issuer."""

import json
from copy import deepcopy
from datetime import date

import pytest

from scripts.analysis import belief_gap as gap
from scripts.analysis import valuation_experiments as ex
from scripts.analysis.burn_in import operating_pe
from tests.python.test_belief_gap import _make_config
from tests.python.test_underwriting import discoveries

DAY = date(2026, 12, 22)


def setup_case():
    cfg = _make_config(price=100, eps=5, dividend_yield=2)
    cfg["market"]["marketDataUpdatedAt"] = DAY.isoformat()
    cfg["model"]["preferences"]["researchHold"] = "Pending review"
    packet = dict(
        symbol="TST",
        snapshotDigest=ex.snapshot_digest(cfg),
        marketDataUpdatedAt=DAY.isoformat(),
        probabilities=[dict(discoveries()["probabilities"], symbol="TST")],
        matched=[dict(parentNetCashPS=15, reservePS=2, afterTaxInterestPS=0.5, operatingPe=20)],
    )
    return cfg, packet


def replay_current(cfg, packet):
    return ex.replay(cfg, dict(packet, snapshotDigest=ex.snapshot_digest(cfg)), DAY)


def analyze(cfg):
    return gap.analyze_ticker_gap("TST", {"TST": cfg}, {}, {}, snapshot_only=True, as_of=DAY)


def test_symmetric_grid_reprices_distributions_and_cash_once():
    cfg, _ = setup_case()
    base = cfg["scenarios"][1]
    base["growth"].update(nearTermYears=1, nearTermCagr=-0.05)
    base["valuation"]["exitCashPerShare"] = 6
    original = deepcopy(cfg)
    result = analyze(cfg)
    grid = result["jointSensitivity"]
    assert len(grid["grid"]) == 63
    assert grid["crossesReturns"] and grid["researchHold"]
    assert result["valuation"]["recommendedWeight"] is None
    assert "return threshold crossed" in gap.format_ticker_report(result)
    for row in grid["grid"]:
        weights = row["weights"]
        assert sum(weights.values()) == pytest.approx(1)
        dg = row["growthDelta"]
        eps = 5 * (0.95 + dg) * (1.1 + dg) ** 4
        tv = {
            "bull": 5 * 1.2**5 * 28,
            "base": eps * 20 * (1 + row["multipleChange"]) + 6,
            "bear": 60,
        }
        expected = sum(weights[k] * tv[k] for k in tv) * 1.02**5
        geo = 1.02**5
        for k in tv:
            geo *= tv[k] ** weights[k]
        assert row["fair"] == pytest.approx(expected / 1.065**5)
        assert row["buyBoundary"] == pytest.approx(min(expected / 1.12**5, geo / 1.065**5))
    assert cfg == original


def test_joint_skips_invalid_moves_and_unmatched_cases():
    cfg, _ = setup_case()
    cfg["scenarios"][0]["prob"] = 0.02
    cfg["scenarios"][1]["prob"] = 0.73
    rows = analyze(cfg)["jointSensitivity"]["grid"]
    assert len(rows) < 63 and all(min(r["weights"].values()) >= 0 for r in rows)
    cfg["scenarios"][0]["id"] = "up"
    assert analyze(cfg)["jointSensitivity"] is None


def test_matched_cash_keeps_weights_and_removes_interest_and_prior_cash():
    cfg, packet = setup_case()
    cfg["scenarios"][1]["valuation"]["exitCashPerShare"] = 8
    original = deepcopy(cfg)
    result = replay_current(cfg, packet)
    assert result["researchHold"] and cfg == original
    assert result["reference"]["fair"] == pytest.approx(analyze(cfg)["valuation"]["bands"]["fair"])
    odds, cash = result["tests"]
    assert odds["weights"] == packet["probabilities"][0]["weights"]
    assert cash["fairDelta"] == pytest.approx(0.5 * (15 - 2 - 8 - 0.5 * 20) * (1.02 / 1.065) ** 5)
    cfg["model"]["preferences"]["overrides"]["epsBasis"] = "taxedOperating"
    with pytest.raises(ValueError, match="exclude interest"):
        replay_current(cfg, packet)


def test_matched_duration_freezes_operating_cash_and_discount_rate():
    cfg, packet = setup_case()
    fade = dict(years=6, required=0.12, initial=0.09, perpetual=0.03, roic=0.2)
    base = cfg["scenarios"][1]
    base["drivers"] = dict(burnIn=dict(fade=fade))
    base["valuation"].update(exitCashPerShare=4, exitPe=operating_pe(fade))
    packet["matched"] = [dict(durationYears=n) for n in (2, 6, 10)]
    with pytest.raises(ValueError, match="matching operating exit"):
        replay_current(cfg, packet)
    cfg["model"]["preferences"]["overrides"]["epsBasis"] = "taxedOperating"
    _, short, same, long = replay_current(cfg, packet)["tests"]
    assert short["fairDelta"] < 0 < long["fairDelta"]
    assert same["fairDelta"] == pytest.approx(0)
    base["valuation"]["exitPe"] += 1
    with pytest.raises(ValueError, match="matching operating exit"):
        replay_current(cfg, packet)
    base["drivers"]["burnIn"]["nwcRecoveryM"] = 0
    with pytest.raises(ValueError, match="liquidation"):
        replay_current(cfg, packet)


def test_replay_requires_frozen_evidence_and_matching_snapshot():
    cfg, packet = setup_case()
    with pytest.raises(ValueError, match="snapshot"):
        ex.replay(cfg, dict(packet, symbol="XYZ"), DAY)
    with pytest.raises(ValueError, match="duplicate"):
        ex.replay(cfg, dict(packet, probabilities=packet["probabilities"] * 2), DAY)
    newer = dict(packet["probabilities"][0], date="2026-12-23")
    with pytest.raises(ValueError, match="issuer"):
        ex.replay(cfg, dict(packet, probabilities=[newer]), date(2026, 12, 24))
    changed = deepcopy(cfg)
    changed["scenarios"][1]["valuation"]["exitPe"] += 1
    with pytest.raises(ValueError, match="snapshot"):
        ex.replay(changed, packet, DAY)
    for change in [
        dict(symbol="XYZ"),
        dict(price=10),
        dict(date="2027-01-01"),
        dict(weights=dict(bull=0.1, base=0.2, bear=0.3)),
    ]:
        with pytest.raises(ValueError):
            ex.replay(cfg, dict(packet, probabilities=[packet["probabilities"][0] | change]), DAY)


@pytest.mark.parametrize("stamp", [None, "2026-12-23"])
def test_replay_requires_earnings_known_by_quote_date(stamp):
    cfg, packet = setup_case()
    overrides = cfg["model"]["preferences"]["overrides"]
    overrides.update(eps=10, epsAsOf=stamp)
    with pytest.raises(ValueError, match="earnings override"):
        replay_current(cfg, packet)
    overrides["epsAsOf"] = DAY.isoformat()
    assert replay_current(cfg, packet)["reference"]["fair"] == pytest.approx(
        analyze(cfg)["valuation"]["bands"]["fair"]
    )


def test_replay_rejects_price_override_even_on_matching_snapshot():
    cfg, packet = setup_case()
    cfg["model"]["preferences"]["overrides"]["price"] = 50
    assert analyze(cfg)["price"] == 50
    with pytest.raises(ValueError, match="price overrides"):
        replay_current(cfg, packet)


def test_cli_snapshot_only(tmp_path, monkeypatch, capsys):
    cfg, packet = setup_case()
    monkeypatch.setattr(gap, "load_analysis_universe", lambda *_: ({"TST": cfg}, {}, {}))
    p = tmp_path / "input.json"
    p.write_text(json.dumps(packet))
    args = [
        "--ticker",
        "TST",
        "--experiment",
        str(p),
        "--data-dir",
        str(tmp_path),
        "--as-of",
        DAY.isoformat(),
    ]
    assert (
        gap.main(["--ticker", "TST", "--snapshot-only", "--json", "--data-dir", str(tmp_path)]) == 0
    )
    assert json.loads(capsys.readouterr().out)["snapshotDigest"] == packet["snapshotDigest"]
    assert ex.main(args) == 0
    assert json.loads(capsys.readouterr().out)["experiment"]["researchHold"]
    cfg["refresh"] = dict(eventHold=True)
    assert ex.main(args) == 2
