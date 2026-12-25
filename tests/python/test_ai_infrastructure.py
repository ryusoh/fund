from dataclasses import replace

import pytest

from scripts.analysis import ai_infrastructure as ai


def test_separate_equipment_and_silicon_ledgers():
    result = ai.report()
    mixed = result["mixed"]
    assert mixed["out"]["nvda_ceiling"] == 16
    assert mixed["out"]["other_systems"] == pytest.approx(40.325)
    assert mixed["out"]["other_silicon"] == pytest.approx(0.25)
    assert mixed["nvda_network_outside_backend_ethernet"] == 140
    assert mixed["nvda_dc"] == 839
    assert mixed["equipment_spend"] == 1286
    assert mixed["gross_gw"] == 30
    assert mixed["out"]["captive_headroom_at_peer_mix"] == pytest.approx(-2.4)
    assert mixed["out"]["avgo_minimum_merchant_share"] == pytest.approx(16 / 17.25)
    assert result["bundled"]["out"]["other_silicon"] == -1.5
    assert result["bundled"]["out"]["nvda_ceiling"] == 18
    assert ai.OUT.reconcile(84, 0)["avgo_minimum_merchant_share"] is None
    assert mixed["conflicts"] == []
    assert mixed["peer_mix_conflicts"] == ["out"]
    assert result["open"]["peer_mix_conflicts"] == []
    assert result["bundled"]["conflicts"] == ["out.other_silicon"]
    assert result["open"]["conflicts"] == []
    assert sum(row["weight"] for row in result.values()) == 1


def test_overlap_and_budget_stress():
    state = ai.STATES["mixed"]
    assert ai.OUT.reconcile(15, 1, 2)["other_systems"] == pytest.approx(42.325)
    assert ai.budget(state, overlap=10)["equipment_spend"] == 1276
    assert ai.budget(state, equipment_share=0.5)["conflicts"] == ["customer_budget"]
    assert "out.other_systems" in ai.budget(replace(state, nvda_out=60))["conflicts"]
    assert ai.budget(replace(state, mrvl_out=2))["equipment_spend"] == 1286


def test_invalid_inputs(monkeypatch):
    for market in (float("inf"), -1):
        with pytest.raises(ValueError):
            replace(ai.OUT, market=market).reconcile(1, 0)
    with pytest.raises(ValueError):
        ai.OUT.reconcile(1, 0, 11)
    for args in ({"units": -1}, {"weight": 2}, {"network_per_unit": 0}):
        with pytest.raises(ValueError):
            ai.budget(replace(ai.STATES["mixed"], **args))
    with pytest.raises(ValueError):
        ai.budget(ai.STATES["mixed"], overlap=140)
    monkeypatch.delitem(ai.STATES, "mixed")
    with pytest.raises(ValueError):
        ai.report()
