"""Replay the frozen claim and public outcome of each reviewed settlement."""

import json
from pathlib import Path

from scripts.agents.outcome_review import pin

PINS: list[str] = []


def test_published_settlements():
    folder = Path(__file__).resolve().parents[2] / "data/analysis"
    actual = {
        pin(cfg["symbol"], p)
        for ticker in json.loads((folder / "index.json").read_text())["tickers"]
        for cfg in [json.loads((folder / (ticker["symbol"] + ".json")).read_text())]
        for p in cfg["predictions"]
        if p.get("resolved") and p.get("outcome_source")
    }
    assert len(PINS) == len(set(PINS))
    assert set(PINS) <= actual
