"""Origin-only states, strictly lagged corrections and permanent issuer separation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analysis import forecast_eval as study
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.forecast_regimes import predict
from scripts.analysis.operating_regime import classify, direction


def _packet(rates: list[int]) -> dict:
    return dict(
        quarters=[
            dict(revenue=x, operating_income=x / 2) for x in [100] * 4 + [100 + r for r in rates]
        ]
    )


@pytest.mark.parametrize(
    ("rates", "label", "weight"),
    [
        ([10, 10, 20, 20], "expansion", 0.5),
        ([-10, -10, 20, 20], "upturn", 0.5),
        ([10, 10, -20, -20], "downturn", 0.5),
        ([-10, -10, -20, -20], "contraction", 0.5),
        ([-10, -10, -20, 20], "mixed", 0.0),
        ([10, 10, -10, 30], "expansion", 0.375),
    ],
)
def test_classification(rates: list[int], label: str, weight: float) -> None:
    masked = dict(quarterly_growth_pct=rates)
    packet = dict(revenue=masked, operating_income=masked, next_q1_sales_guidance_growth_pct=None)
    s = classify(_packet(rates), False)
    assert s == classify(packet, True)
    assert s.weight == weight and s.state == label
    assert direction(0.05) == direction(-0.05) == 0


def test_impulse_and_guidance() -> None:
    packet = _packet([-20, -10, 10, 30])
    signal = classify(packet, False, 96)
    assert signal.support == pytest.approx(1)
    assert signal.project(100, 80, 1) == pytest.approx(100)
    assert signal.project(100, 80, 2) == pytest.approx(112)
    assert classify(packet, False, 60).support == pytest.approx(2 / 3)
    packet["quarters"][0]["revenue"] = 0
    missing = classify(packet, False)
    assert missing.state == "unavailable" and missing.project(100, 120, 1) == 120
    packet = _packet([10, 10, 40, 40])
    for q in packet["quarters"][-2:]:
        q["operating_income"] = 40
    assert classify(packet, False).weight == 0
    with pytest.raises(ValueError, match="Masked guidance"):
        classify({}, True, 60)


def _fixtures(panel: Panel) -> tuple[dict, dict]:
    plan = dict(roster=panel.tasks(""))
    answers = {}
    for k, a in plan["roster"].items():
        vec = [120, 115, 80, 130] if a["masked"] else [110, 20 + a["rep"], 25, 7, 10, 40]
        answers[k] = dict(y1=vec, y2=vec, basis="Fixture", recognition=False)
    return plan, answers


def _setup(root: Path, sample: str) -> None:
    study.prepare(root, "test", sample=sample)
    plan = study.design(root)
    for k, answer in _fixtures(Panel(sample))[1].items():
        (root / k / "forecast.json").write_text(json.dumps(answer))
    study.seal(root, list(plan["roster"]))


def test_cli_and_lineage(tmp_path: Path) -> None:
    first, other = tmp_path / "first", tmp_path / "second"
    _setup(first, "primary")
    _setup(other, "external")
    study.lock(first)
    output = tmp_path / "report.json"
    cmd = ["regimes", str(first), str(other), str(output)]
    with pytest.raises(ValueError, match="Missing"):
        study.main(cmd)
    study.lock(other)
    with pytest.raises(ValueError, match="Incorrect sample"):
        study.main(["regimes", str(other), str(first), str(output)])
    with pytest.raises(ValueError, match="external"):
        study.main(["walk", str(other), str(output)])
    study.main(cmd)
    report = json.loads(output.read_text())
    assert len(report['primary']['cases']) == len(report['external']['cases']) == 66
    for sample in report.values():
        for r in sample["cases"]:
            prior = [
                p
                for p in report["primary"]["cases"]
                if p["filed"] < r["cutoff"]
                and p["masked"] == r["masked"]
                and p["horizon"] == r["horizon"]
            ]
            expected = {p["case"] for p in prior if p["signal"]["state"] == r["signal"]["state"]}
            assert {p["key"] for p in r["conditional"]["used"]} == expected
            assert r["pooled"]["n"] == len(prior)
            if not expected:
                assert r["estimates"]["combined"] == r["estimates"]["trend"]


def test_no_future_or_external_training(monkeypatch: pytest.MonkeyPatch) -> None:
    panels = {s: Panel(s) for s in ("primary", "external")}
    runs = {s: _fixtures(panel) for s, panel in panels.items()}
    before = predict(panels, runs)
    statement = panels["external"].statement

    def guarded(key: str, offset: int = 0, q: str = "FY") -> dict:
        assert offset <= 0, "holdout realization was consulted"
        return statement(key, offset, q)

    monkeypatch.setattr(panels["external"], "statement", guarded)
    for panel in panels.values():
        for (_, y, _), row in panel.statements.items():
            if y == 2025:
                row["operating_income"] = "0"
    assert before == predict(panels, runs)
    for a in runs["external"][1].values():
        a["y1"][1] += 500
    changed = predict(panels, runs)
    assert changed["primary"] == before["primary"]
    assert changed["external"] != before["external"]
    for a, b in zip(before["external"], changed["external"], strict=True):
        assert a[2]["conditional"]["used"] == b[2]["conditional"]["used"]
        assert a[2]["signal"] == b[2]["signal"]


def test_conditional_no_ineligible_lookups() -> None:
    from dataclasses import replace
    from datetime import date

    from scripts.analysis.operating_forecast import Forecast, Observation
    from scripts.analysis.operating_regime import compare_regimes

    current = Forecast("A", date(2022, 2, 4), 1, False, 200, 240, 260)
    f = Forecast("B", date(2021, 2, 4), 1, False, 100, 110, 130)
    old = Observation(f, date(2021, 12, 31), date(2022, 2, 3), 120, "first filing")
    same_day = replace(old, filed=current.cutoff)
    off = replace(old, origin=replace(f, masked=True))
    no_use = compare_regimes(current, "upturn", [same_day, off], {})
    assert no_use["conditional"]["n"] == no_use["pooled"]["n"] == 0
    with pytest.raises(ValueError, match="historical state"):
        compare_regimes(current, "upturn", [old], {})
    result = compare_regimes(current, "upturn", [old], {f: "upturn"})
    assert result["estimates"] == pytest.approx(
        dict(agent=240, pooled=244, state=244, trend=260, combined=256)
    )
    mismatch = compare_regimes(current, "expansion", [old], {f: "upturn"})
    assert mismatch["estimates"]["combined"] == 260
    assert mismatch["estimates"]["state"] == 240
    assert mismatch["estimates"]["pooled"] == 244


def test_loss_comparisons_keep_direction() -> None:
    from scripts.analysis.forecast_panel import _growth

    assert _growth(10, -10) == 200
    assert _growth(-20, -10) == -100
    with pytest.raises(ValueError, match="denominator"):
        _growth(1, 0)
    p = Panel("external")
    previous, current = [
        p.packet("CHD-2023", False)["quarters"][i]["operating_income"] for i in [3, 7]
    ]
    assert previous < 0 < current
    assert p.packet("CHD-2023", True)["operating_income"]["quarterly_growth_pct"][-1] > 0
