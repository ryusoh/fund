"""Mechanical forecasts, publication lags and sealed chronological replay."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from scripts.analysis import forecast_eval as study
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.forecast_walk import predict
from scripts.analysis.operating_forecast import (
    Forecast,
    Observation,
    full_model,
    issue,
    masked_model,
)


def test_mechanical_bridge() -> None:
    def row(sales: float, costs: float) -> dict:
        return dict(revenue=sales, gross_profit=sales * 0.6, operating_income=sales * 0.6 - costs)

    packet = dict(annual=[row(100, 20)] * 5, quarters=[row(25, 5)] * 6 + [row(30, 6), row(35, 6)])
    result = full_model(packet, 32)
    assert result["salesFactor"] == 1.28
    assert result["sales"] == pytest.approx([128, 128 * 1.28**0.5])
    assert result["operatingExpenses"] == pytest.approx([24, 24 * 1.2**0.5])
    assert result["profit"][0] == pytest.approx(128 * 0.6 - 24)
    assert full_model(packet, None)["sales"][0] == pytest.approx(130)
    hidden = dict(
        revenue=dict(annual_index=[100] * 5, quarterly_growth_pct=[0, 0, 0, 20]),
        operating_income=dict(annual_index=[100] * 5, quarterly_growth_pct=[0, 0, 20, 44]),
        next_q1_sales_guidance_growth_pct=10,
    )
    indexed = masked_model(hidden)
    assert indexed["profit"] == pytest.approx([132, 132 * 1.32**0.5])
    del packet["quarters"][0]
    with pytest.raises(ValueError, match="eight"):
        full_model(packet, None)


def test_lagged_error_history() -> None:
    f = Forecast("A", date(2021, 2, 1), 1, False, 100, 80, 120)
    earlier = Observation(f, date(2021, 12, 31), date(2022, 2, 1), 110, "annual report")
    now = replace(f, key="B", base=200, cutoff=date(2022, 2, 2))
    excluded = [
        replace(earlier, filed=now.cutoff),
        replace(earlier, filed=date(2022, 2, 3)),
        replace(earlier, origin=replace(f, masked=True)),
        replace(earlier, origin=replace(f, horizon=2)),
    ]
    cold = issue(now, excluded)
    assert cold["n"] == 0 and cold["adjusted"] == cold["raw"]
    result = issue(now, [earlier, *excluded])
    assert result["weight"] == 0.2
    assert result["adjusted"] == pytest.approx(dict(agent=92, model=116, blend=104))
    with pytest.raises(ValueError, match="Repeated"):
        issue(now, [earlier, earlier])
    with pytest.raises(ValueError, match="provenance"):
        issue(now, [replace(earlier, source="")])
    with pytest.raises(ValueError, match="base"):
        issue(replace(now, base=0), [])


def _answers(plan: dict) -> dict:
    results = {}
    for k, a in plan["roster"].items():
        v = [120, 115, 80, 130] if a["masked"] else [110, 20 + a["rep"], 25, 7, 10, 40]
        results[k] = dict(y1=v, y2=v, basis="Operating assumptions", recognition=False)
    return results


def test_locked_walk(tmp_path: Path) -> None:
    root = tmp_path / "run"
    study.prepare(root, "test")
    plan = study.design(root)
    for k, data in _answers(plan).items():
        (root / k / "forecast.json").write_text(json.dumps(data))
    study.seal(root, list(plan["roster"]))
    output = root / "walk.json"
    cmd = ["walk", str(root), str(output)]
    with pytest.raises(ValueError, match="Missing"):
        study.main(cmd)
    study.lock(root)
    study.main(cmd)
    result = json.loads(output.read_text())
    rows = result["cases"]
    assert len(rows) == 66
    for r in rows:
        assert r["raw"]["agent"] == (115 if r["masked"] else 22)
        eligible = {
            p["case"]
            for p in rows
            if p["filed"] < r["cutoff"]
            and (p["masked"], p["horizon"]) == (r["masked"], r["horizon"])
        }
        assert eligible == {p["key"] for p in r["used"]}
        assert len(eligible) == r["n"]
        assert r["errors"]["modelCal"] == pytest.approx(
            100 * (r["adjusted"]["model"] / r["actual"] - 1)
        )
    s = result["summary"]
    assert s["fullY1"]["all"]["origins"] == 18
    assert s["maskedY2"]["all"]["origins"] == 15
    assert s["fullY1"]["cold"]["methods"]["modelCal"]["vsRaw"]["tied"] == 4
    assert s["fullY1"]["exNVDA"]["origins"] == 12
    assert s["fullY2"]["cold"]["origins"] == 7
    assert s["fullY2"]["all"]["methods"]["agent"]["vsAgent"]["tied"] == 15


def test_future_invariance() -> None:
    panel = Panel()
    plan = dict(roster=panel.tasks(""))
    answers = _answers(plan)
    baseline = predict(panel, plan, answers)
    # No 2025 realization is public by the last decision time.
    for ticker in ("NVDA", "GOOG", "PLAB"):
        panel.statements[ticker, 2025, "FY"]["operating_income"] = "1"
    assert baseline == predict(panel, plan, answers)
    for k, a in plan["roster"].items():
        if a["case"] == "GOOG-2023":
            answers[k]["y1"][1] = 1000000
    changed = predict(panel, plan, answers)
    assert changed != baseline
    for old, new in zip(baseline, changed, strict=True):
        if old[0].cutoff < date(2024, 1, 31):
            assert old == new
    # A disclosure mid-panel can also be an input for a later packet.
    # Stop before the first such packet. No earlier decision may change.
    cutoff = panel.statements["GOOG", 2020, "FY"]["filed"]
    earlier = {
        k: a for k, a in plan["roster"].items() if panel.releases[a["case"]]["cutoff"] < cutoff
    }
    panel.statements["GOOG", 2020, "FY"]["operating_income"] = "1"
    assert predict(panel, dict(roster=earlier), answers) == [
        r for r in baseline if r[2]["cutoff"] < cutoff
    ]
