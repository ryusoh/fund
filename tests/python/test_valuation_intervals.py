"""Synthetic annual panels, prospective scoring and cutoff tests."""

import json
from datetime import datetime, timezone

import pytest

from scripts.analysis import valuation_intervals as vi


def moment(day):
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc)


def statement(year, eps):
    return dict(
        start=f"{year}-01-01",
        end=f"{year}-12-31",
        filed=f"{year+1}-02-01",
        accession=f"acc-{year}",
        revenue=100,
        shares=10,
        eps=eps,
        margin=eps / 10,
        cashMargin=eps / 10,
        sbcMargin=0,
    )


def panel(root, n=10):
    directory = root / "valuation_drivers"
    directory.mkdir(exist_ok=True)
    path = directory / "20240201T000000000000.json"
    issuers = {
        f"S{i}": {
            "statements": [statement(y, 0) for y in range(2018, 2022)]
            + [statement(2022, i), statement(2023, 999)]
        }
        for i in range(n)
    }
    path.write_text(json.dumps(dict(asOf="2024-02-01", issuers=issuers)))
    return path


def register(root, symbol="S9", day="2024-02-01"):
    end = f"{int(day[:4])-1}-12-31"
    key = vi.forward._key(symbol, end)
    p = {
        "registeredAt": moment(day).isoformat(),
        "symbol": symbol,
        "base": {"end": end},
        "point": {"adaptive": {"revenue": 100, "shares": 10}},
        "predictions": {"eps": {"adaptive": -1}, "cash": {"adaptive": 0}},
    }
    return key, vi._save(root / "valuation_forward/origins" / (key + ".json"), p)


def load(root, key, kind="plans"):
    return vi._read(root / "valuation_intervals" / kind / (key + ".json"))["snapshot"]


def test_issuer_mass_and_loss_match_quantile_errors():
    assert vi._quantiles({"a": [0] * 100, "b": [1]}) == [0, 0, 1]
    assert vi._fit({"a": [0] * 100, "b": [1]}, "new") == [0, 0, 1]
    with pytest.raises(ValueError, match="scale"):
        vi._scale({"adaptive": {"revenue": -1, "shares": 1}})
    for y in (-8, -3, 0, 1, 4, 15):
        x = [-3, 0, 4]
        score = vi._loss(x, y, 2)
        assert score["covered"] == (-3 <= y <= 4)
        pin = sum(
            max(q * (y - z), (q - 1) * (y - z)) for q, z in zip([0.1, 0.5, 0.9], x, strict=True)
        )
        assert score["wis"] == pytest.approx(pin / 3)
        assert score["width"] == 3.5


def test_initial_panel_no_same_day_or_backfill(tmp_path):
    now = moment("2024-02-01")
    with pytest.raises(ValueError, match="UTC"):
        vi.run(tmp_path, now.replace(tzinfo=None))
    assert vi.run(tmp_path, now)["status"].startswith("awaiting")
    panel(tmp_path, 9)
    assert vi.run(tmp_path, now)["status"].startswith("awaiting")
    path = panel(tmp_path)
    key, _ = register(tmp_path)
    old, _ = register(tmp_path, "OLD", "2024-01-01")
    report = vi.run(tmp_path, now)
    assert report["unregistered"] == [old] and report["registered"] == 1
    p = load(tmp_path, key)
    assert p["ranges"]["eps"]["reference"] == pytest.approx([-1, 3, 7])
    assert p["ranges"]["cash"]["adaptive"][1] == pytest.approx(4 + 5 / 9)
    assert not p["training"]
    path.unlink()
    assert vi.run(tmp_path, now) == report
    with pytest.raises(ValueError, match="Future"):
        vi.run(tmp_path, moment("2024-01-01"))
    assert vi.run(tmp_path, moment("2025-10-01"))["boundedIssuers"] == {
        "cash": ["S9"],
        "eps": ["S9"],
    }
    (tmp_path / "valuation_intervals/reference.json").unlink()
    with pytest.raises(ValueError, match="Missing interval"):
        vi.run(tmp_path, now)


def test_prospective_learning_split_and_missing_metric(tmp_path):
    panel(tmp_path)
    key, record = register(tmp_path)
    vi.run(tmp_path, moment("2024-02-01"))
    file = tmp_path / "valuation_forward/scores" / (key + ".json")
    score = dict(
        observed=moment("2025-02-01").isoformat(),
        symbol="S9",
        actual={"eps": 4},
        splitFactor=2,
        origin=record["digest"],
    )
    vi._save(file, score)
    second, _ = register(tmp_path, "S9", "2025-02-01")
    report = vi.run(tmp_path, moment("2025-02-01"))
    assert report["boundedIssuers"] == {"cash": ["S9"], "eps": []}
    assert report["results"]["cash"]["count"] == 0
    assert report["results"]["eps"]["count"] == 1
    assert not load(tmp_path, second)["training"]
    assert load(tmp_path, second)["adaptiveShares"] == {"cash": 0.5, "eps": 0.5}
    paired = load(tmp_path, key, "scores")["metrics"]["eps"]
    assert paired["residual"] == 0.9
    assert paired["adaptive"]["wis"] < paired["reference"]["wis"]
    third, _ = register(tmp_path, "NEXT", "2025-02-02")
    vi.run(tmp_path, moment("2025-02-02"))
    later = load(tmp_path, third)
    assert len(later["training"]) == 1 and later["adaptiveShares"]["eps"] == 0.6
    assert later["ranges"]["cash"]["blend"] == later["ranges"]["cash"]["reference"]
    with pytest.raises(ValueError, match="Future interval score"):
        vi.run(tmp_path, moment("2025-01-01"))
    vi._save(file, score | {"splitFactor": 3}, replace=True)
    with pytest.raises(ValueError, match="Broken interval score"):
        vi.run(tmp_path, moment("2025-02-03"))
    file.unlink()
    with pytest.raises(ValueError, match="Missing annual"):
        vi.run(tmp_path, moment("2025-02-03"))


def test_reject_inconsistent_sources(tmp_path):
    path = panel(tmp_path)
    path.write_text(json.dumps({"asOf": "2024-02-02"}))
    with pytest.raises(ValueError, match="report date"):
        vi.run(tmp_path, moment("2024-02-01"))
    panel(tmp_path)
    key, _ = register(tmp_path)
    vi.run(tmp_path, moment("2024-02-01"))
    vi._save(
        tmp_path / "valuation_forward/scores" / (key + ".json"),
        dict(observed="2024-02-02T00:00:00+00:00", origin="wrong"),
    )
    with pytest.raises(ValueError, match="Incompatible"):
        vi.run(tmp_path, moment("2024-02-02"))
    (tmp_path / "valuation_forward/origins" / (key + ".json")).unlink()
    with pytest.raises(ValueError, match="Broken interval source"):
        vi.run(tmp_path, moment("2024-02-02"))


def test_interval_bounds_include_unverified_cash_and_overdue_filings(tmp_path):
    panel(tmp_path)
    key, origin = register(tmp_path)
    register(tmp_path, "OTHER")
    first = vi.run(tmp_path, moment("2024-02-01"))
    initial = first["rangeEvidence"]["eps"]
    assert initial["registered"] == initial["issuers"] == initial["pending"] == 2
    assert initial["coverageBounds"] == [0, 1]
    assert initial["wisVsEqual"] == [0, 0]
    assert initial["wisVsReference"][0] < 0 < initial["wisVsReference"][1]
    score = dict(
        observed=moment("2025-02-01").isoformat(),
        symbol="S9",
        actual={"eps": 4},
        splitFactor=2,
        origin=origin["digest"],
    )
    vi._save(tmp_path / "valuation_forward/scores" / (key + ".json"), score)
    now = moment("2025-10-01")
    r = vi.run(tmp_path, now)
    cash = r["rangeEvidence"]["cash"]
    assert cash["unverified"] == 2 and cash["pending"] == cash["observed"] == 0
    assert cash["coverageBounds"] == [0, 1]
    eps = r["rangeEvidence"]["eps"]
    assert eps["observed"] == eps["unverified"] == 1
    assert eps["coverageBounds"] == [0, 0.5]
    assert eps["above"] == 1 and eps["below"] == 0
    paired = load(tmp_path, key, "scores")["metrics"]["eps"]
    change = paired["blend"]["wis"] - paired["reference"]["wis"]
    assert eps["wisVsReference"] == pytest.approx([change / 2, change / 2])
    assert vi.run(tmp_path, now) == r


def test_wis_bounds_are_attainable_and_include_both_tails():
    a, b = [-4, 0, 2], [-2, -1, 5]

    def delta(y):
        return vi._loss(a, y, 4)["wis"] - vi._loss(b, y, 4)["wis"]

    values = [delta(i / 10) for i in range(-1000, 1001)]
    assert vi._wis_bounds(a, b, 4, None) == pytest.approx([min(values), max(values)])
    assert vi._wis_bounds(a, b, 4, 0) == pytest.approx([delta(0)] * 2)
    assert vi._wis_bounds(a, a, 4, None) == (0, 0)


def test_evidence_equal_issuer_mass_and_empty_metric():
    ranges = {"adaptive": [2, 3, 4], "reference": [0, 1, 2], "blend": [2, 3, 4]}
    plan = {"symbol": "A", "ranges": {"eps": ranges}, "scale": 1, "adaptiveShares": {"eps": 1}}
    plans = {"one": plan, "two": plan, "three": plan | {"symbol": "B"}}
    actual = {"one": {"eps": 3}, "two": {"eps": 3}, "three": {"eps": 0}}
    eps = vi._range_evidence(plans, actual, {}, "eps")
    assert eps["coverageBounds"] == [0.5, 0.5]
    assert eps["below"] == 1 and eps["observed"] == 3
    # A improves by 1/3 in both periods. B loses 1 in its only period.
    assert eps["wisVsEqual"] == pytest.approx([1 / 3, 1 / 3])
    empty = vi._range_evidence(plans, actual, {}, "cash")
    assert empty["coverageBounds"] is None and empty["wisVsEqual"] is None


def test_interval_evidence_refuses_orphan_score(tmp_path):
    panel(tmp_path)
    key, _ = register(tmp_path)
    vi.run(tmp_path, moment("2024-02-01"))
    (tmp_path / "valuation_intervals/plans" / (key + ".json")).unlink()
    vi._save(tmp_path / "valuation_intervals/scores" / (key + ".json"), {})
    with pytest.raises(ValueError, match="Missing interval plan"):
        vi.run(tmp_path, moment("2025-02-01"))


def test_unsettled_future_plan_cannot_enter_calibration(tmp_path):
    panel(tmp_path)
    vi.run(tmp_path, moment("2024-02-01"))
    register(tmp_path, day="2024-02-03")
    vi.run(tmp_path, moment("2024-02-03"))
    with pytest.raises(ValueError, match="Future interval plan"):
        vi.run(tmp_path, moment("2024-02-02"))
