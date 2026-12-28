"""As-of break signals, factorial controls, holdout integrity and outcome isolation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analysis import forecast_eval as cli
from scripts.analysis.economic_forecast import bridge
from scripts.analysis.forecast_panel import Panel, mask
from scripts.analysis.forecast_shifts import evaluate, predict
from scripts.analysis.operating_shifts import SUBSETS, band, shifts

SAMPLES = ("primary", "external", "unseen", "holdout")


def _packet(sign: int) -> dict:
    quarters = []
    for d in [0, 0, 0, 0, -sign, -sign, sign, sign]:
        sales = 25 + 3 * d
        quarters.append(
            dict(revenue=sales, gross_profit=sales * (0.5 + d * 0.04), operating_income=5 + d)
        )
    annual = [
        dict(
            revenue=100,
            gross_profit=50,
            operating_income=20,
            capex=5,
            cash_from_operations=10,
            research=3,
        )
        for _ in range(5)
    ]
    return dict(annual=annual, quarters=quarters)


@pytest.mark.parametrize("sign", (-1, 1))
def test_standalone_and_joint(sign: int) -> None:
    packet = _packet(sign)
    base = bridge(packet)
    result = shifts(packet, False)
    flags, paths = result["flags"], result["paths"]
    assert {k: f["direction"] for k, f in flags.items()} == dict(D=sign, M=sign, T=sign)
    assert flags["D"]["step"] == pytest.approx(0.05 * sign)
    assert paths["D"]["sales"][0] == pytest.approx(min(112, 100 + 17 * sign))
    assert paths["M"]["grossMargin"] == pytest.approx(0.5 + sign * 0.04)
    assert paths["M"]["sales"] == paths["T"]["sales"] == base["sales"]
    assert flags["T"]["expenseShift"] == pytest.approx(4 * (1.5 * sign + 0.12))
    for key in SUBSETS:
        p = paths[key]
        assert p["grossMargin"] == (
            paths["M"]["grossMargin"] if "M" in key else base["grossMargin"]
        )
        assert p["sales"] == (paths["D"]["sales"] if "D" in key else base["sales"])
        for i, x in enumerate(p["sales"]):
            assert p["expenses"][i] == pytest.approx(
                30 + (flags["T"]["expenseShift"] if "T" in key else 0)
            )
            assert p["profit"][i] == pytest.approx(x * p["grossMargin"] - p["expenses"][i])
    assert shifts(packet, False, 25 - 8 * sign)["flags"]["D"]["direction"] == 0


def test_no_signal_and_missing_support() -> None:
    packet = _packet(0)
    base = bridge(packet)
    assert all(p["profit"] == base["profit"] for p in shifts(packet, False)["paths"].values())
    packet = _packet(1)
    packet["quarters"][-1] = packet["quarters"][4].copy()
    assert not any(f["direction"] for f in shifts(packet, False)["flags"].values())
    packet = _packet(1)
    packet["quarters"][-1].pop("operating_income")
    assert shifts(packet, False)["flags"]["T"]["direction"] is None
    packet["annual"][0].pop("capex")
    assert not shifts(packet, False)["paths"]
    indexed = mask(_packet(1), "26")
    result = shifts(indexed, True)
    assert list(result["paths"]) == ["D"]
    assert result["flags"]["M"]["direction"] is None
    with pytest.raises(ValueError, match="rounded"):
        shifts(indexed, True, 26)


def _fixture(s: str) -> tuple[dict, dict]:
    tasks = Panel(s).tasks("")
    plan = dict(sample=s, roster=tasks, model="test", prompt="", method="")
    answers = {}
    for k, t in tasks.items():
        v = [108, 110, 50, 150] if t["masked"] else [105, 20, 26, 5, 5, 35]
        answers[k] = dict(y1=v, y2=v, basis="fixture", recognition=False)
    return plan, answers


def test_no_future_or_analyst_leakage() -> None:
    panels = {s: Panel(s) for s in SAMPLES}
    runs = {s: _fixture(s) for s in SAMPLES}
    before = predict(panels, runs)
    for p in panels.values():
        for (_, year, _), item in p.statements.items():
            if year == 2025:
                for metric in ("revenue", "gross_profit", "operating_income"):
                    item[metric] = "REDACTED"
    assert before == predict(panels, runs)
    for a in runs["holdout"][1].values():
        a["y1"][1] += 1
    after = predict(panels, runs)
    assert after["holdout"] != before["holdout"]
    for s in SAMPLES[:-1]:
        assert after[s] == before[s]
    for a, b in zip(after["holdout"], before["holdout"], strict=True):
        assert a[2]["shifts"] == b[2]["shifts"]
    with pytest.raises(ValueError, match="four"):
        evaluate({})


def test_locked_factorial_replay(tmp_path: Path) -> None:
    roots = [tmp_path / s for s in SAMPLES]
    out = tmp_path / "study.json"
    args = ["shifts", *map(str, roots), str(out)]
    for s, root in zip(SAMPLES, roots, strict=True):
        cli.prepare(root, "fixture", sample=s)
        _, answers = _fixture(s)
        for k, a in answers.items():
            (root / k / "forecast.json").write_text(json.dumps(a))
        cli.seal(root, list(answers))
    with pytest.raises(ValueError, match="Missing"):
        cli.main(args)
    for root in roots:
        cli.lock(root)
    cli.main(args)
    studies = json.loads(out.read_text())
    for s in SAMPLES:
        report = studies[s]
        assert len(report["cases"]) == 66
        for r in report["cases"]:
            flags = r["shifts"]["flags"]
            keys = ("D",) if r["masked"] else SUBSETS
            assert bool(r["events"]) == (r["horizon"] == 1)
            assert set(r["shifts"]["paths"]) == set(keys)
            for k in keys:
                if not any(flags[c]["direction"] for c in k):
                    assert r["estimates"][k] == r["estimates"]["structural"]
            for g in r["guard"].values():
                for h in g["used"]:
                    assert h["key"].split("-")[0] in {"GOOG", "PLAB", "NVDA"}
                    assert h["filed"] < r["cutoff"]
        for f in report["summary"]["fullY1"]["detection"].values():
            assert f["eligible"] == 18
            assert f["flagged"] == f["correct"] + f["falseAlarm"] + f["wrongDirection"]
            assert f["events"] == f["correct"] + f["missed"] + f["wrongDirection"]


def test_holdout_quarterly_tables() -> None:
    # Standalone sales and gross profit in USD thousands from the original 10-K tables.
    figures = {
        "GGG": [(406438, 208756), (412292, 209381), (470340, 244824)],
        "POOL": [(543082, 160442), (582234, 162050), (839261, 239095)],
        "WSO": [(991326, 249644), (1072315, 260521), (1154716, 282244)],
    }
    p = Panel("holdout")
    assert set(figures) == {s.split("-")[0] for s in p.releases}
    for issuer, history in figures.items():
        for year, pair in enumerate(history, 2018):
            origin = max(year, 2019)
            key = f"{issuer}-{origin}"
            for field, reported in zip(("revenue", "gross_profit"), pair, strict=True):
                prior = sum(int(p.statement(key, year - origin, str(q))[field]) for q in (1, 2, 3))
                implied = int(p.statement(key, year - origin)[field]) - prior
                rounding = 1000 if issuer == "POOL" and year > 2018 else 0
                assert reported * 1000 - implied == rounding


def test_exact_thresholds_and_strict_confirmation() -> None:
    assert [band(x, 0.05) for x in (0.05 - 1e-8, 0.05, 0.05 + 1e-8)] == [0, 1, 1]
    packet = mask(_packet(0), "")
    rev = packet["revenue"]
    rev["annual_index"] = [64, 72, 80, 88, 100]
    rev["quarterly_growth_pct"] = [15, 15, 10, 10]
    result = shifts(packet, True)
    assert result["flags"]["D"]["direction"] == -1
    assert result["paths"]["D"]["sales"][0] == pytest.approx(107.5)
    rev["quarterly_growth_pct"] = [10, 20, 5, 5]
    packet["next_q1_sales_guidance_growth_pct"] = 15
    assert shifts(packet, True)["flags"]["D"]["direction"] == 0
    for changes in [[None, None, 5, 5], [0, 5, 5]]:
        rev["quarterly_growth_pct"] = changes
        trace = shifts(packet, True)
        assert trace["flags"]["D"]["direction"] is None
        assert not trace["paths"]
    full = _packet(0)
    for q in full["quarters"]:
        q["gross_profit"] = 8.5
    for q in full["quarters"][-2:]:
        q["gross_profit"] = 8.75
    assert shifts(full, False)["flags"]["M"]["direction"] == 1
