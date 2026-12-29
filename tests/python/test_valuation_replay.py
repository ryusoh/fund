import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.analysis import valuation_replay as vr


def test_exclusive_vintage_paired_excess_and_missing_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "analysis"
    folder.mkdir()
    names = ["A", "B", "C"]
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candidates = []
    for i, name in enumerate(names):
        cfg = {
            "symbol": name,
            "market": {
                "currency": "USD",
                "price": 10,
                "eps": 1,
                "marketDataUpdatedAt": now.isoformat(),
            },
            "model": {"preferences": {"horizon": 5}},
            "scenarios": [{"prob": 1, "growth": {"epsCagr": i / 10}, "valuation": {"exitPe": 10}}],
        }
        (folder / f"{name}.json").write_text(json.dumps(cfg))
        candidates.append(
            dict(
                symbol=name,
                themeBucket="peer",
                screenBucket="PASS",
                marketFetchedAt=now.isoformat(),
                metrics=dict(forwardPE=10 + i, fcfYield=0.05, operatingMargins=0.1),
            )
        )
    (folder / "index.json").write_text(json.dumps({"tickers": [dict(symbol=s) for s in names]}))
    (folder / "risk_policy.json").write_text("{}")
    screen = folder / "screener_public.json"
    screen.write_text(json.dumps(dict(generatedAt=now.isoformat(), candidates=candidates)))
    ledger = tmp_path / "ledger"
    published = {file: file.read_bytes() for file in folder.iterdir()}
    path = vr.capture(tmp_path, ledger, now)
    registered = path.read_bytes()
    with pytest.raises(FileExistsError):
        vr.capture(tmp_path, ledger, now)
    levels = {
        n: {"2026-01-01": 999, "2026-01-02": 100, "2027-01-04": 100 + i * 10}
        for i, n in enumerate(["VT", *names])
    }
    scores = vr.score(path, levels, 25)["groups"]["peer"]
    assert scores["scenario"]["rankIC"] == pytest.approx(1)
    assert scores["scenario"]["topHalfNet"] == pytest.approx(0.2475)
    assert scores["incrementalNet"] == pytest.approx(0.1)
    assert vr.score(path, levels, 25, 24)["status"] == "pending"
    series = tmp_path / "levels.json"
    series.write_text(json.dumps(levels))
    monkeypatch.setattr(
        sys, "argv", ["replay", "score", str(path), str(series), "--round-trip-bps", "25"]
    )
    vr.main()
    assert json.loads(capsys.readouterr().out)["status"] == "scored"
    del levels["A"]["2027-01-04"]
    assert vr.score(path, levels, 25)["missing"] == ["A"]
    with pytest.raises(ValueError, match="cost"):
        vr.score(path, levels, -1)
    with pytest.raises(ValueError, match="session"):
        vr.score(path, levels, 5, 3)
    assert vr.score(path, {"VT": {}}, 5)["status"] == "pending"
    # A successful score and follow-up diagnostics cannot promote a new policy.
    assert published == {file: file.read_bytes() for file in folder.iterdir()}
    assert path.read_bytes() == registered
    path.write_text(path.read_text().replace('"PASS"', '"REJECT"'))
    with pytest.raises(ValueError, match="digest"):
        vr.score(path, levels, 25)


def test_daily_recommendations_link_contemporaneous_decisions_only(tmp_path, monkeypatch):
    from scripts.diagnostics import model_report

    now = datetime(2026, 1, 2, tzinfo=timezone.utc)
    manifest = tmp_path / "data/analysis/snapshot/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}")
    entry = dict(decision_id="s1", action="TRIM", date="2026-01-02", override_reason="cap")
    cfg = dict(
        symbol="AA", decision_journal=[entry, dict(entry, decision_id="old", date="2026-01-01")]
    )
    request = dict(configs=[dict(cfg, eventForecast={})], nowMs=1)
    monkeypatch.setattr(
        model_report, "capture", lambda *_: (request, dict(publication="x", frozenInputs="z"))
    )
    row = dict(
        gates=dict(
            verdictCode="HOLD",
            targetWeight=0.01,
            richTargetWeight=0.02,
            currentWeight=0.015,
            gate1Reasons=["check"],
        ),
        metrics={"price": 10},
    )
    monkeypatch.setattr(model_report, "evaluate", lambda *_: {"AA": row})
    board = vr._decision_board(tmp_path, now, {"AA": cfg})
    assert board["recommendations"]["AA"]["verdict"] == "HOLD"
    assert board["request"] == request and "decision.js" in board["engine"]
    assert list(board["decisions"]) == ["s1"]
    assert board["decisions"]["s1"]["overrideReason"] == "cap"
    assert "Configs changed" in vr._decision_board(tmp_path, now, {})["unavailable"]
    cfg["decision_journal"].append(entry)
    with pytest.raises(ValueError, match="Duplicate"):
        vr._decision_board(tmp_path, now, {"AA": cfg})
