import json
from copy import deepcopy

import pytest

from scripts.analysis import underwriting_events as e
from tests.python.test_underwriting import dated_plan, inputs


def split():
    return dict(
        reason="two votes",
        branches=[
            dict(run="a", prob=0.2),
            dict(
                prob=0.8,
                reason="clearance",
                branches=[dict(run="b", prob=0.25), dict(run="c", prob=0.75)],
            ),
        ],
    )


def test_joint_tree(tmp_path, monkeypatch):
    plans = {k: dated_plan() for k in 'abc'}
    cfg = inputs()[1]
    cfg['market']['price'] = 10
    runs = {}
    for k, p in plans.items():
        runs[k] = tmp_path / k
        runs[k].mkdir()
        (runs[k] / "forecast.json").write_text(
            json.dumps(dict(underwriting=dict(plan=dict(author="Maker"))))
        )
        (runs[k] / 'review.json').write_text(
            json.dumps(dict(reviewed=dict(underwriting=dict(plan=p))))
        )
    assert dict(e.leaves(split())) == pytest.approx(dict(a=0.2, b=0.2, c=0.6))
    monkeypatch.setattr(
        e,
        'verify',
        lambda run, cfg: dict(digest="id", holds=['missing history'] if run == runs['b'] else []),
    )
    report = e.reviewed(split(), runs, cfg)
    assert report["checkpoints"][-1]["year"] == 2032
    assert report['holds'] == ['b: missing history', 'review event weights']
    assert 'summary' not in report['exits']['5']
    assert report['checkpoints'][1]['prob'] == pytest.approx(0.8)
    monkeypatch.setattr(e, 'verify', lambda run, cfg: dict(digest="id", holds=[]))
    vote = dict(
        name="checker",
        verdict="PASS",
        reason="reviewed conditional weights",
        digest=report["digest"],
    )
    assert e.reviewed(split(), runs, cfg, dict(vote, name=" maker "))["holds"] == [
        "review event weights"
    ]
    h = e.reviewed(split(), runs, cfg, vote)["exits"]["5"]
    assert len(h['outcomes']) == 9 and h['elapsedYears'] != 5
    assert h['summary']['expectedMultiple'] == pytest.approx(
        sum(x['prob'] * x['multiple'] for x in h['outcomes'])
    )


def test_errors():
    tree = split()
    plans = {k: dated_plan() for k in 'abc'}
    cfg = inputs()[1]
    for bad in (
        dict(run='a', branches=[]),
        dict(branches=[]),
        dict(reason='x', branches=[dict(prob=0.1)] * 2),
    ):
        with pytest.raises(ValueError):
            list(e.leaves(bad))
    with pytest.raises(ValueError, match='unmatched'):
        e.expand(tree, {}, cfg, 10)
    plans['b']['holdout'] = '2023-02-01'
    with pytest.raises(ValueError, match='calendars'):
        e.expand(tree, plans, cfg, 10)
    plans['b'] = deepcopy(plans['a'])
    plans['b']['evidence']['impairment'] = plans['b']['evidence']['rates']
    plans['b']['totalLossProbability'] = 0.1
    with pytest.raises(ValueError, match='specialist'):
        e.expand(tree, plans, cfg, 10)


def test_crossing_paths():
    states = [
        dict(prob=w, annual=[dict(year=2028, eps=x), dict(year=2029, eps=y)])
        for w, x, y in ((0.2, 5, 1), (0.5, 3, 2), (0.3, 3, 3))
    ]
    levels = e.checkpoints(states)
    assert [x['prob'] for x in levels] == pytest.approx([1, 0.2, 1, 0.8, 0.3])


def test_freeze_quarter(tmp_path):
    p = dated_plan()
    obs = dict(
        close=p["asOf"],
        price=20,
        eps=1,
        peerPe=18,
        priorValue=17,
        growth=0.2,
        regime="fast",
        source="https://example.org/quote",
        filed="2025-12-02",
        guideDate="2025-12-03",
        ratesDate="2025-12-01",
        betaThrough="2025-11-30",
    )
    f = tmp_path / "run"
    f.mkdir()
    data = dict(priceAsOf=p["asOf"], observed=p["asOf"], price=20, underwriting=dict(plan=p))
    path = f / "forecast.json"
    path.write_text(json.dumps(dict(data, priceAsOf="2025-01-02")))
    with pytest.raises(ValueError, match="contemporaneous"):
        e.record_quarter(tmp_path, f, obs)
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="missing quarterly"):
        e.record_quarter(tmp_path, f, obs)
    obs.update(peerAvailable=p["asOf"], epsAvailable=p["asOf"], priorAvailable=p["asOf"])
    with pytest.raises(ValueError, match="future quarterly"):
        e.record_quarter(tmp_path, f, dict(obs, peerAvailable="2026-01-01"))
    assert not list(tmp_path.glob("*.json"))
    path = e.record_quarter(tmp_path, f, obs)
    assert path.name == "2025-Q4.json"
    with pytest.raises(FileExistsError):
        e.record_quarter(tmp_path, f, obs)
    with pytest.raises(ValueError, match="contemporaneous"):
        e.record_quarter(tmp_path, f, dict(obs, close="2026-01-01"))
    with pytest.raises(ValueError, match="different quote"):
        e.record_quarter(tmp_path, f, dict(obs, price=19))
