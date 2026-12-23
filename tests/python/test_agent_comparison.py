"""A replay is one sample even when a session runs hundreds of checks."""

import pytest

from scripts.agents import comparison as cmp


def sample(n=6):
    return [
        dict(
            trial=i,
            phase=0,
            arm=arm,
            checks={"a": True, "b": True},
            cost=1,
            seconds=10,
            minutes=0,
            abandoned=False,
        )
        for i in range(n)
        for arm in cmp.ARMS
    ]


def test_no_pseudoreplication():
    scores = sample(3)
    for r in scores:
        r["checks"] = {str(i): r["arm"] == "candidate" for i in range(100)}
        if r["arm"] == "candidate":
            r["seconds"] += 0.035
    result = cmp.summarize(scores)
    assert result["recommendation"] == "hold"
    assert result["effects"]["quality"] == dict(n=3, median=1, ci95=None)
    assert result["gained"] == 300
    assert cmp.interval(list(range(10)))["ci95"] == [1, 8]


def test_credible_improvement_requires_complete_data():
    scores = sample()
    for r in scores[1::2]:
        r["cost"] = 0.9
        r["seconds"] += 0.035
    assert cmp.summarize(scores)["recommendation"] == "review"
    scores[1]["minutes"] = None
    assert cmp.summarize(scores)["recommendation"] == "hold"
    scores[1]["minutes"] = 0
    scores[1]["seconds"] = 100
    assert cmp.summarize(scores)["recommendation"] == "hold"
    for r in scores[1::2]:
        r["seconds"] = 15
    assert cmp.summarize(scores)["recommendation"] == "rollback"


def test_quality_and_abandonment():
    scores = sample()
    assert cmp.summarize(scores)["recommendation"] == "hold"
    for r in scores[::2]:
        r["checks"]["a"] = False
    assert cmp.summarize(scores)["recommendation"] == "review"
    scores[1]["checks"]["b"] = False
    assert cmp.summarize(scores)["recommendation"] == "rollback"
    scores = sample(1)
    scores[1]["abandoned"] = True
    assert cmp.summarize(scores)["recommendation"] == "rollback"


def test_invalid_pairs():
    with pytest.raises(ValueError):
        cmp.summarize([])
    with pytest.raises(ValueError):
        cmp.summarize(sample(1)[:1])
    with pytest.raises(ValueError):
        cmp.summarize(sample(1) * 2)
    rows = sample(1)
    rows[0]["cost"] = float("nan")
    with pytest.raises(ValueError):
        cmp.summarize(rows)
    rows[0]["checks"] = {"z": True}
    with pytest.raises(ValueError):
        cmp.summarize(rows)


@pytest.mark.parametrize(
    "price,expected", [(0.95, "hold"), (1.05, "hold"), (0.94999, "review"), (1.05001, "rollback")]
)
def test_exact_threshold_is_a_tie(price, expected):
    rows = sample(8)
    for r in rows[1::2]:
        r["cost"] = price
    assert cmp.summarize(rows)["recommendation"] == expected
