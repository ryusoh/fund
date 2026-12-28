"""Point-in-time evidence gates, operating identities and paired issuer separation."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from scripts.analysis import forecast_eval as cli
from scripts.analysis.economic_forecast import bridge, indexed_bridge
from scripts.analysis.forecast_economics import predict
from scripts.analysis.forecast_panel import Panel
from scripts.analysis.forecast_selection import select
from scripts.analysis.operating_forecast import Forecast, Observation


def test_economic_bridge() -> None:
    def annual(v: int) -> dict:
        return dict(
            revenue=v,
            gross_profit=0.5 * v,
            operating_income=0.3 * v - 10,
            capex=10,
            cash_from_operations=5,
        )

    years = [annual(v) for v in (60, 70, 80, 90, 100)]
    years[-1]["research"] = 35
    quarters = [dict(revenue=v, gross_profit=0.6 * v) for v in [10, 10, 10, 10, 25, 25, 25, 25]]
    packet = dict(annual=years, quarters=quarters)
    result = bridge(packet, 25)
    assert result["demand"][0] == pytest.approx(212.5)
    assert result["sales"] == [105, 110]
    assert result["allowance"] == 5 and result["grossMargin"] == 0.5
    assert result["fixed"] == pytest.approx(10)
    assert result["variableRate"] == pytest.approx(0.2)
    assert result["profit"] == pytest.approx([17.5, 20])
    assert result["unfundedDemand"][0] == 107.5
    years[-1]["cash_from_operations"] = -1
    assert bridge(packet)["sales"] == [100, 100]
    del years[0]["capex"]
    assert not bridge(packet)["available"]
    with pytest.raises(ValueError, match="guidance"):
        bridge(packet, -2)


def test_indexed_proxy() -> None:
    series = dict(annual_index=[100] * 5, quarterly_growth_pct=[-5, 10, 30, 60])
    packet = dict(
        revenue=series,
        operating_income=dict(annual_index=[20, 40, 110, 120, 100]),
        next_q1_sales_guidance_growth_pct=10,
    )
    result = indexed_bridge(packet)
    assert result["sales"] == pytest.approx([110, 110])
    assert result["profit"] == pytest.approx([121, 121])
    series["annual_index"][0] = 0
    assert not indexed_bridge(packet)["available"]


def _prior() -> tuple[Forecast, list[Observation], dict]:
    now = Forecast("NEW-2023", date(2024, 2, 1), 1, False, 200, 240, 220)
    history = []
    for name, year, actual in [("A", 2018, 120), ("B", 2018, 110), ("A", 2019, 115)]:
        old = Forecast(f"{name}-{year}", date(year + 1, 2, 1), 1, False, 100, 100, 115)
        history.append(
            Observation(old, date(year + 1, 12, 31), date(year + 2, 2, 1), actual, "first")
        )
    return now, history, {r.origin: ("expansion", True) for r in history}


def test_path_specific_abstention() -> None:
    now, history, states = _prior()
    trial = select(now, "expansion", 0.2, True, history, states)
    assert trial["analyst"]["accepted"]
    assert trial["analyst"]["selected"] == pytest.approx(240 + 200 * 0.15 * 3 / 7)
    assert not trial["model"]["accepted"]
    assert trial["model"]["selected"] == 220
    assert "no_consensus" in trial["model"]["reasons"]
    for limit, reason in ((None, "missing_scale"), (0.05, "excessive")):
        r = select(now, "expansion", limit, True, history, states)["analyst"]
        assert reason in r["reasons"] and r["selected"] == 240
    fallback = select(replace(now, model=240), "expansion", 0.2, False, history, states)
    assert fallback["model"]["selected"] == 240 and fallback["model"]["n"] == 0
    assert "missing_path" in fallback["model"]["reasons"]
    states[history[-1].origin] = ("expansion", False)
    assert select(now, "expansion", 0.2, True, history, states)["model"]["n"] == 2


def test_exclusion_and_dispersion() -> None:
    f, history, states = _prior()
    late = replace(history[0], filed=f.cutoff, actual=9999)
    other = replace(history[1], origin=replace(history[1].origin, masked=True))
    assert select(f, "expansion", 1, True, [late, other], {})["analyst"]["n"] == 0
    assert select(f, "mixed", 1, True, history, states)["analyst"]["selected"] == 240
    assert "no_state" in select(f, "unavailable", 1, True, history, states)["analyst"]["reasons"]
    r = select(f, "expansion", 1, True, history[:1], states)["analyst"]
    assert {"few_records", "few_issuers", "few_vintages"}.issubset(r["reasons"])
    dispersed = [replace(obs, actual=a) for obs, a in zip(history, [50, 110, 200], strict=True)]
    assert "dispersed" in select(f, "expansion", 1, True, dispersed, states)["analyst"]["reasons"]


def _fixture(sample: str) -> tuple[dict, dict]:
    plan = dict(roster=Panel(sample).tasks(""))
    answers = {}
    for k, a in plan["roster"].items():
        vec = [120, 115, 80, 130] if a["masked"] else [110, 20 + a["rep"], 25, 7, 10, 40]
        answers[k] = dict(y1=vec, y2=vec, basis="Synthetic", recognition=False)
    return plan, answers


SAMPLES = ("primary", "external", "unseen")


def test_future_and_holdout_independence() -> None:
    panels = {s: Panel(s) for s in SAMPLES}
    runs = {s: _fixture(s) for s in SAMPLES}
    before = predict(panels, runs)
    for panel in panels.values():
        for (_ticker, y, _q), row in panel.statements.items():
            if y == 2025:
                row["operating_income"] = "REDACTED"
    assert predict(panels, runs) == before
    for a in runs["unseen"][1].values():
        a["y1"][1] += 1e6
    after = predict(panels, runs)
    for s in ("primary", "external"):
        assert before[s] == after[s]
    assert after["unseen"] != before["unseen"]
    for old, new in zip(before["unseen"], after["unseen"], strict=True):
        assert old[2]["guard"]["model"] == new[2]["guard"]["model"]
        assert old[2]["guard"]["analyst"]["used"] == new[2]["guard"]["analyst"]["used"]


def test_sealed_three_panel_cli(tmp_path: Path) -> None:
    roots = [tmp_path / s for s in SAMPLES]
    for sample, root in zip(SAMPLES, roots, strict=True):
        cli.main(["prepare", str(root), "--model", "test", "--sample", sample])
        _, answers = _fixture(sample)
        for k, a in answers.items():
            (root / k / "forecast.json").write_text(json.dumps(a))
        cli.seal(root, list(answers))
    output = tmp_path / "out.json"
    args = ["economics", *map(str, roots), str(output)]
    with pytest.raises(ValueError, match="Missing"):
        cli.main(args)
    for root in roots:
        cli.lock(root)
    with pytest.raises(ValueError, match="Incorrect sample"):
        cli.main(["economics", *map(str, reversed(roots)), str(output)])
    cli.main(args)
    report = json.loads(output.read_text())
    for s in SAMPLES:
        rows = report[s]["cases"]
        assert len(rows) == 66
        for r in rows:
            assert r["estimates"]["state"] == r["guard"]["analyst"]["automatic"]
            for key in ("analyst", "model"):
                guard = r["guard"][key]
                assert all(v["filed"] < r["cutoff"] for v in guard["used"])
                assert all(
                    v["key"].split("-")[0] in {"GOOG", "NVDA", "PLAB"} for v in guard["used"]
                )
                assert guard["selected"] == (
                    guard["automatic"] if guard["accepted"] else guard["raw"]
                )


def test_last_known_research_and_zero_current_spending() -> None:
    years = [
        dict(
            revenue=x,
            gross_profit=x * 0.5,
            operating_income=x * 0.2,
            capex=5,
            cash_from_operations=10,
        )
        for x in (80, 90, 100, 110, 100)
    ]
    quarters = [dict(revenue=x, gross_profit=x * 0.5) for x in [27.5] * 4 + [40, 40, 10, 10]]
    years[-2]["research"] = 25
    years[-1]["capex"] = 0
    packet = dict(annual=years, quarters=quarters)
    model = bridge(packet)
    assert model["allowance"] == 0 and model["researchFloor"] == 25
    assert model["profit"][0] == pytest.approx(100 * 10 / 27.5 * 0.5 - 25)
    years[-1]["research"] = 0
    assert bridge(packet)["researchFloor"] == 0
    years[1]["capex"] = 0
    assert not bridge(packet)["available"]


def test_holdout_quarterly_scope() -> None:
    """Tie Q4 to the quarterly tables in each original 2018–20 10-K, in USD thousands."""
    # Accessions in unseen/statements.csv. Only IEX tags standalone Q4 OperatingIncomeLoss.
    tables: dict[str, list[tuple[int, ...]]] = {
        "HSY": [(1987902, 944352), (2068125, 911912), (2185244, 962071)],
        "IEX": [(614094, 273643, 139441), (605997, 266885, 134173), (614822, 269168, 138965)],
        "FAST": [(1231600, 587800), (1276900, 598400), (1358000, 618800)],
    }
    panel = Panel("unseen")
    assert {k.split("-")[0] for k in panel.releases} == set(tables)
    for ticker, years in tables.items():
        for year, reported in enumerate(years, start=2018):
            origin = max(2019, year)
            key = f"{ticker}-{origin}"
            scale = int(panel.statement(key)["revenue"]) / 100
            q4 = panel.packet(key, False)["quarters"][-5 if year < origin else -1]
            for metric, value in zip(
                ("revenue", "gross_profit", "operating_income"), reported, strict=False
            ):
                ytd = sum(
                    int(panel.statement(key, year - origin, str(i))[metric]) for i in range(1, 4)
                )
                assert int(panel.statement(key, year - origin)[metric]) - ytd == value * 1000
                assert q4[metric] == round(value * 1000 / scale, 2)
