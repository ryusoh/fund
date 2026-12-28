"""Historical operating forecast panel and pre-price isolation checks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analysis import forecast_eval as study
from scripts.analysis.forecast_panel import Panel, method


def test_fixed_assignment_and_mask() -> None:
    panel = Panel()
    old = panel.tasks("")
    current = panel.tasks(method())
    assert len(current) == 72
    for k, v in current.items():
        text = v["task"]
        assert text.count(method()) == 1
        assert text.replace(method() + "\n", "") == old[k]["task"]
        assert all(
            z not in text for z in ("GOOG", "PLAB", "NVDA", "https://", "2025-", "actual_op")
        )
    full = panel.packet("GOOG-2019", False)
    assert full["annual"][-1]["revenue"] == 100
    assert len(full["quarters"]) == 8
    hidden = panel.packet("NVDA-2023", True)
    assert set(hidden) == {"revenue", "operating_income", "next_q1_sales_guidance_growth_pct"}
    assert hidden["operating_income"]["annual_index"][-1] == 100
    assert panel.packet("GOOG-2020", True)["next_q1_sales_guidance_growth_pct"] is None
    panel.statements["GOOG", 2018, "FY"]["filed"] = "2023-01-01"
    with pytest.raises(ValueError, match="after cutoff"):
        panel.packet("GOOG-2019", False)


def fake(masked: bool, level: float = 20.0) -> dict:
    v = (
        [120, level, level - 10, level + 10]
        if masked
        else [120, level, 25, 10, level - 10, level + 10]
    )
    return dict(y1=v, y2=v, basis="Demand and spending hold.", recognition=False)


def create(root: Path, control: bool) -> None:
    study.main(["prepare", str(root), "--model", "test", *(["--control"] if control else [])])
    plan = study.design(root)
    for k, a in plan['roster'].items():
        assert {p.name for p in (root / k).iterdir()} == {"task.txt"}
        value = (100 if a['masked'] else 20) + int(a['rep']) + int(control)
        (root / k / 'forecast.json').write_text(json.dumps(fake(a['masked'], value)))
    study.main(["seal", str(root), *plan["roster"]])
    study.main(["lock", str(root)])


def test_matched_cli(tmp_path: Path) -> None:
    old, new = tmp_path / "old", tmp_path / "new"
    create(old, True)
    create(new, False)
    target = tmp_path / "score.json"
    study.main(["score", str(new), str(target)])
    data = json.loads(target.read_text())
    assert len(data['cases']) == 66
    first = data['cases'][0]
    assert first['case'] == 'GOOG-2019'
    assert first['estimate']['profit'] == 22
    assert first['actual']['profit'] == pytest.approx(41224 / 161857 * 100)
    assert first['errors']['profit'] == pytest.approx(100 * (22 * 161857 / 100 / 41224 - 1))
    assert len(first['individual']) == 3 and first['covered'] == 3
    assert first['errors']['fcf'] == pytest.approx(15 - first['actual']['fcf'])
    assert data['summary'][0]['origins'] == 18
    assert data['summary'][0]['votes'] == 54
    with pytest.raises(FileExistsError):
        study.lock(new)
    with pytest.raises(ValueError, match="Identical forecast methods"):
        study.compare(new, new)
    comparison = tmp_path / "paired.json"
    study.main(["compare", str(old), str(new), str(comparison)])
    delta = json.loads(comparison.read_text())
    assert len(delta['pairs']) == 66
    assert all(x['change'] < 0 for x in delta['pairs'])
    assert delta['pairs'][0]['absoluteChange'] > 0
    changed = new / 'sealed/v101.json'
    record = json.loads(changed.read_text())
    record['answer']['y1'][1] += 1
    changed.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="after lock"):
        study.read_run(new)


def test_fail_closed(tmp_path: Path) -> None:
    root = tmp_path / 'trial'
    study.prepare(root, "test")
    key = 'v102'
    worker = root / key
    result = worker / 'forecast.json'
    result.write_text('[]')
    with pytest.raises(ValueError, match="Expected an object"):
        study.seal(root, [key])
    for invalid in ([1, 1, 1, 0, 2, 3], [1, True, 3, 1, 0, 2], [1, 1, 3, -1, 0, 2], [1, 1, 0, 2]):
        with pytest.raises(ValueError):
            study.validate(dict(fake(False), y1=invalid), False)
    result.write_text(json.dumps(fake(False)))
    study.seal(root, [key])
    with pytest.raises(FileExistsError):
        study.seal(root, [key])
    with pytest.raises(ValueError, match="one sealed answer"):
        study.lock(root)
    with pytest.raises(ValueError, match="Unknown worker"):
        study.seal(root, ["../hidden"])
    (worker / 'task.txt').write_text('new')
    with pytest.raises(ValueError, match="Task changed"):
        study.seal(root, [key])


def test_answer_is_bound_to_worker_before_lock(tmp_path: Path) -> None:
    root = tmp_path / "case"
    study.prepare(root, "test")
    for worker in ("v101", "v154"):
        (root / worker / "forecast.json").write_text(json.dumps(fake(False)))
    study.seal(root, ["v101", "v154"])
    folder = root / "sealed"
    result = folder / "v101.json"
    result.write_bytes((folder / "v154.json").read_bytes())
    plan = study.design(root)
    for k in plan["roster"]:
        if k not in ("v101", "v154"):
            (root / k / "forecast.json").write_text(json.dumps(fake(plan["roster"][k]["masked"])))
    study.seal(root, [k for k in plan["roster"] if k not in ("v101", "v154")])
    with pytest.raises(ValueError, match="assignment"):
        study.lock(root)


@pytest.mark.parametrize(
    ("field", "value"), [("released", ""), ("released", "2040-01-01"), ("midpoint", "42")]
)
def test_reject_bad_guidance(field: str, value: str) -> None:
    panel = Panel()
    panel.releases["PLAB-2019"][field] = value
    with pytest.raises(ValueError):
        panel.packet('PLAB-2019', True)
