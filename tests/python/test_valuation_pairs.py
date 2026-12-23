"""Interrupted cohort settlement must preserve verified observations and block partial training."""

from datetime import date, timedelta

import pytest

from scripts.analysis import valuation_cycle as cycle
from scripts.analysis import valuation_outcomes as outcomes

DAY = date(2024, 4, 3)


@pytest.fixture()
def plan(tmp_path):
    daily = cycle._save(
        tmp_path / "daily/2024-01-01.json",
        {
            "registeredAt": "2024-01-01T12:00:00+00:00",
            "screen": {
                "candidates": [
                    {"symbol": s, "metrics": {"forwardPE": i + 5, "operatingMargins": i / 10}}
                    for i, s in enumerate("ABC")
                ]
            },
            "signals": {s: {"group": "g", "bucket": "PASS", "forecast": None} for s in "ABC"},
        },
    )
    frozen = cycle.model.plan(daily["snapshot"], [], 25)
    frozen["dailyDigest"] = daily["digest"]
    return cycle._save(tmp_path / "plans/2024-01.json", frozen)


def test_retry_only_gaps_without_splicing_or_partial_training(tmp_path, plan):
    def partial(s, start, end):
        if s == "A":
            raise TimeoutError("provider detail")
        if s == "B":
            return {start: 123}
        return {start: 10, end: 11}

    history, gaps = cycle._history(tmp_path, DAY, partial)
    assert not history and not (tmp_path / "outcomes").exists()
    gap = gaps["2024-01-3m"]
    assert gap["verifiedPairs"] == 2 and gap["missing"] == ["A", "B"]
    assert gap["fetchErrors"] == {"A": "TimeoutError", "B": "invalid or missing endpoint"}
    calls = []

    def retry(s, start, end):
        calls.append(s)
        return {start: 20, end: 0 if s == "A" else 24}

    later = DAY + timedelta(days=2)
    history, gaps = cycle._history(tmp_path, later, retry)
    assert not gaps and sorted(calls) == ["A", "B"]
    (row,) = history
    assert row["observed"] == str(later)
    assert row["levels"] == {"A": [20, 0], "B": [20, 24], "C": [10, 11], "VT": [10, 11]}
    assert row["pairSources"]["VT"]["observed"] == str(DAY)
    assert row["pairSources"]["B"]["observed"] == str(later)
    assert row["portfolios"]["equal"]["gross"] == pytest.approx((-1 + 0.2 + 0.1) / 3)
    assert not cycle.model.disjoint(history, later, 3)
    assert cycle.model.disjoint(history, later + timedelta(days=1), 3) == history
    assert cycle._history(tmp_path, later, None) == (history, {})
    with pytest.raises(ValueError, match="future outcome"):
        cycle._history(tmp_path, DAY, None)
    row["levels"]["A"][1] = 100
    cycle._save(tmp_path / "outcomes/2024-01-3m.json", row, replace=True)
    with pytest.raises(ValueError, match="Unverified"):
        cycle._history(tmp_path, later, None)


@pytest.mark.parametrize("bad", [0, False, None, float("nan"), float("inf"), -1, "3"])
def test_invalid_benchmark_never_cached(tmp_path, plan, bad):
    calls = []

    def provider(symbol, start, end):
        calls.append(symbol)
        return {start: 2, end: bad}

    result = cycle._collect(tmp_path, plan, 3, DAY, provider)
    assert calls == ["VT"] and result["verifiedPairs"] == 0
    assert result["status"] == "incomplete" and not (tmp_path / "pairs").exists()


@pytest.mark.parametrize(
    "change",
    [{"symbol": "Z"}, {"months": 12}, {"observed": "2025-01-01"}, {"observed": "2024-04-02"}],
)
def test_reject_wrong_or_late_saved_pair(tmp_path, plan, change):
    def provider(s, a, b):
        return {a: 1, b: 2} if s == "VT" else {}

    assert cycle._collect(tmp_path, plan, 3, DAY, provider)["verifiedPairs"] == 1
    (path,) = (tmp_path / "pairs").rglob("*.json")
    cycle._save(path, cycle._read(path)["snapshot"] | change, replace=True)
    result = cycle._collect(tmp_path, plan, 3, DAY, provider)
    assert result["status"] == "incomplete" and result["verifiedPairs"] == 0


def test_separate_windows_no_reuse_and_legacy_compatibility(tmp_path, plan):
    def provider(s, a, b):
        return {a: 1, b: b.month}

    assert cycle._collect(tmp_path, plan, 6, DAY, provider) == {"status": "pending"}
    for horizon in (3, 6):
        r = cycle._collect(tmp_path, plan, horizon, date(2024, 7, 3), provider)
        assert r["levels"]["B"] == [1, horizon + 1]
    assert len(list((tmp_path / "pairs").rglob("*.json"))) == 8
    legacy = outcomes.settle(plan["snapshot"], plan["digest"], 3, DAY, provider)
    cycle._save(tmp_path / "outcomes/2024-01-3m.json", legacy)
    assert cycle._history(tmp_path, DAY, None) == ([legacy], {})
