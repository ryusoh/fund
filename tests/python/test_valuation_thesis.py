"""Prospective thesis calibration and evidence safeguards."""

import json
from datetime import datetime, timezone

import pytest

from scripts.analysis import valuation_thesis as study

NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
CLAIM = {
    "id": "sales",
    "claim": "Sales above 100",
    "probability": 0.75,
    "target_date": "2026-01-05",
    "resolved": False,
}
ANSWER = {
    **CLAIM,
    "resolved": True,
    "outcome": False,
    "outcome_available_date": "2026-01-04",
    "resolved_date": "2026-01-05",
}


def write(root, **rows):
    (root / "index.json").write_text(json.dumps({"tickers": [{"symbol": s} for s in rows]}))
    for symbol, claims in rows.items():
        (root / f"{symbol}.json").write_text(json.dumps({"symbol": symbol, "predictions": claims}))


def run(root, day, **rows):
    write(root, **rows)
    return study.run(root, root / "state", lambda: NOW.replace(day=day))


def plan(root, symbol="A"):
    key = study._hash({"symbol": symbol, "id": "sales"})
    return study._read(root / "state/plans" / f"{key}.json")["snapshot"]


def test_no_backfill_or_checkpoint_or_leaked_answer(tmp_path):
    rejected = [
        ANSWER,
        {"target_date": "2026-01-01"},
        {"probability": True},
        {"probability": 1.1},
        {"registered_date": "2026-01-02"},
        {"outcome_available_date": "2026-01-02"},
        {"outcome": False},
        {"claim": " "},
    ]
    rows = [CLAIM | patch | {"id": str(i)} for i, patch in enumerate(rejected)]
    report = run(tmp_path, 1, A=[*rows, CLAIM, CLAIM | {"id": "checkpoint:auto"}])
    assert report["registered"] == 1 and len(report["excluded"]) == len(rejected)
    assert report["meanClaimBrier"] is None
    assert report["fit"]["shrinkage"] == 0
    assert plan(tmp_path)["probabilities"] == {"raw": 0.75, "adaptive": 0.75, "coin": 0.5}


def test_frozen_probability_deadline_and_prior_day_only(tmp_path):
    run(tmp_path, 1, A=[CLAIM])
    original = plan(tmp_path)
    revised = ANSWER | {"probability": 0.01}
    assert run(tmp_path, 2, A=[CLAIM | {"probability": 0.01}])["issues"] == {}
    assert plan(tmp_path) == original
    first = run(tmp_path, 6, A=[revised])
    assert first["meanClaimBrier"] == {"raw": 0.5625, "adaptive": 0.5625, "coin": 0.25}
    assert first["fit"]["unknown"] == 1 and first["fit"]["shrinkage"] == 0
    later = CLAIM | {"target_date": "2026-01-10"}
    next_day = run(tmp_path, 7, A=[revised], B=[later])
    assert next_day["fit"]["shrinkage"] == pytest.approx(0.6)
    assert plan(tmp_path, "B")["probabilities"]["adaptive"] == pytest.approx(0.6)
    assert run(tmp_path, 7, A=[revised], B=[later]) == next_day
    result = run(
        tmp_path,
        11,
        A=[revised],
        B=[
            ANSWER
            | {
                "target_date": "2026-01-10",
                "outcome_available_date": "2026-01-08",
                "resolved_date": "2026-01-10",
            }
        ],
    )
    assert result["scored"] == 2
    assert result["fit"]["worstBrierDelta"]["worstVsRaw"] > 0
    after = run(
        tmp_path,
        12,
        A=[revised],
        B=[
            ANSWER
            | {
                "target_date": "2026-01-10",
                "outcome_available_date": "2026-01-08",
                "resolved_date": "2026-01-10",
            }
        ],
    )
    assert after["fit"]["worstBrierDelta"]["worstVsRaw"] == pytest.approx((0.36 - 0.5625) / 2)
    assert after["fit"]["shrinkage"] == 0.8


@pytest.mark.parametrize(
    "patch",
    [
        {"outcome_available_date": "2026-01-01"},
        {"outcome_available_date": None},
        {"outcome_available_date": "2026-01-06"},
        {"resolved_date": "2026-01-12"},
        {"outcome": 0},
        {"claim": "Sales below 100"},
        {"target_date": "2026-01-04"},
    ],
)
def test_invalid_timing_and_changed_questions_are_unknown(tmp_path, patch):
    run(tmp_path, 1, A=[CLAIM])
    result = run(tmp_path, 7, A=[ANSWER | patch])
    assert result["scored"] == 0 and result["issues"]
    assert result["fit"]["unknown"] == 1 and not (tmp_path / "state/scores").exists()


def test_missing_overdue_and_corrected_evidence(tmp_path):
    run(tmp_path, 1, A=[CLAIM], B=[CLAIM])
    early = run(tmp_path, 5, A=[ANSWER], B=[CLAIM])
    assert early["scored"] == 1 and early["fit"]["mature"] == 0
    missing = run(tmp_path, 6, A=[ANSWER | {"outcome": True}], B=[CLAIM])
    assert {r["status"] for r in missing["issues"].values()} == {"changed evidence", "overdue"}
    assert missing["scored"] == 0 and missing["fit"]["unknown"] == 2
    gone = run(tmp_path, 7, A=[ANSWER])
    assert next(iter(gone["issues"].values()))["status"] == "missing claim"
    assert gone["fit"]["unknown"] == 1
    assert run(tmp_path, 8, A=[ANSWER], B=[ANSWER])["scored"] == 2


def test_equal_issuer_weight_and_worst_case_unknown(tmp_path):
    many = [CLAIM | {"id": str(i)} for i in range(10)]
    answers = [ANSWER | {"id": str(i)} for i in range(10)]
    run(tmp_path, 1, A=many, B=[CLAIM])
    run(tmp_path, 5, A=answers, B=[CLAIM])
    report = run(tmp_path, 6, A=answers, B=[CLAIM])
    assert report["fit"]["issuers"] == 2
    assert report["fit"]["shrinkage"] == pytest.approx((0.1875 - 0.0625) / (0.25 + 0.125))
    assert report["fit"]["unknown"] == 1


def test_reject_conflicts_future_records_and_clock_errors(tmp_path):
    with pytest.raises(ValueError, match="Duplicate"):
        run(tmp_path, 1, A=[CLAIM, CLAIM])
    with pytest.raises(ValueError, match="Missing"):
        run(tmp_path, 1, A=[CLAIM | {"id": ""}])
    run(tmp_path, 2, A=[CLAIM])
    with pytest.raises(ValueError, match="future"):
        run(tmp_path, 1, A=[CLAIM])
    run(tmp_path, 6, A=[ANSWER])
    with pytest.raises(ValueError, match="observation"):
        run(tmp_path, 5, A=[ANSWER])
    with pytest.raises(ValueError, match="timezone"):
        study.run(tmp_path, tmp_path / "state", lambda: NOW.replace(tzinfo=None))
    (tmp_path / "A.json").write_text('{"symbol":"B"}')
    with pytest.raises(ValueError, match="Mismatched"):
        study._load(tmp_path)


def test_cli_is_private(tmp_path, monkeypatch, capsys):
    directory = tmp_path / "data/analysis"
    directory.mkdir(parents=True)
    write(directory, A=[CLAIM | {"target_date": "2099-12-31"}])
    monkeypatch.setattr(study.calibration, "ROOT", tmp_path)
    study.main()
    assert json.loads(capsys.readouterr().out)["registered"] == 1
    assert (tmp_path / ".agents/state/valuation_thesis/latest.json").is_file()
