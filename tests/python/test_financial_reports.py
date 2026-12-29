"""Read-only replay must distinguish financial changes from data or clock drift."""

import argparse
import io
import json
import shutil
import subprocess
import sys

import pytest

from scripts.analysis import valuation_freshness, valuation_snapshot
from scripts.commands import financial
from scripts.diagnostics import model_derived
from scripts.diagnostics import model_report as report
from tests.python import test_task_harness as fixtures
from tests.python.test_financial_examples import STAMP, example

repo = fixtures.repo


def save(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def publication(repo):
    data = repo / "data"
    folder = data / "analysis"
    cfg = example()
    cfg["position"]["shares"] = 2
    cfg["refresh"] = dict(
        observedAt=STAMP, sizingUntil="2026-01-08T15:00:00Z", valuationUntil="2026-01-09T15:00:00Z"
    )
    save(folder / "EXAMPLE.json", cfg)
    save(folder / "EXAMPLE.history.json", dict(symbol="EXAMPLE"))
    index = dict(tickers=[dict(symbol="EXAMPLE")])
    save(folder / "index.json", index)
    save(folder / "event_flags.json", dict(generatedAt=STAMP, flags=[]))
    save(data / "holdings_details.json", dict(EXAMPLE=dict(shares="2")))
    record = dict(
        version=1,
        inputs=valuation_snapshot.inputs(folder),
        index=valuation_snapshot.digest(index),
        tickers=dict(
            EXAMPLE=dict(
                config=valuation_snapshot.digest(cfg),
                history=valuation_snapshot.digest(dict(symbol="EXAMPLE")),
            )
        ),
    )
    save(
        folder / valuation_snapshot.MANIFEST,
        dict(record, revision=valuation_snapshot.digest(record)),
    )
    return repo


def test_published_guard_and_clock(publication, monkeypatch):
    root = publication
    request, meta = report.capture(root, None)
    assert request["weights"] == {"EXAMPLE": 1}
    assert meta["asOf"].startswith("2026-01-07T18:00:00")
    result = report.evaluate(report.ROOT, request)["EXAMPLE"]
    assert result["gates"]["zone"] == "FAIR"
    assert result["python"]["expectedCagr"] == 0.125
    late, later = report.capture(root, "2026-01-09T15:00:00Z")
    assert later["frozenInputs"] != meta["frozenInputs"]
    ended = report.evaluate(report.ROOT, late)["EXAMPLE"]
    assert ended["metrics"]["expectedCagr"] is None
    assert ended["python"]["eligibility"] == "blocked"
    with pytest.raises(ValueError, match="backdate"):
        report.capture(root, "2026-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="timezone"):
        report.capture(root, "2026-01-10")
    with pytest.raises(ValueError, match="Unknown"):
        report.report(root, "explain", "../EXAMPLE")
    save(root / "data/analysis/EXAMPLE.json", {"symbol": "EXAMPLE"})
    with pytest.raises(ValueError):
        report.capture(root, None)
    monkeypatch.setattr(valuation_snapshot, "verify", lambda *a, **kw: None)
    with pytest.raises(ValueError, match="Ticker changed"):
        report.capture(root, None)
    with pytest.raises(ValueError, match="input changed"):
        report.read_input(root, {"inputs": {}}, "data/analysis/event_flags.json")


def test_held_book_rejects_invalid_marks():
    cfg = example()
    cfg["position"]["shares"] = 1
    held = {"EXAMPLE": {"shares": 1}}
    now = report.timestamp(STAMP)
    with pytest.raises(ValueError, match="Unpriced"):
        report.weights({}, held, now)
    with pytest.raises(ValueError, match="No priced"):
        report.weights({}, {}, now)
    with pytest.raises(ValueError, match="absent from holdings"):
        report.weights({"EXAMPLE": cfg, "OMITTED": cfg}, held, now)
    with pytest.raises(ValueError, match="Invalid or stale"):
        report.weights({"EXAMPLE": cfg}, {"EXAMPLE": {"shares": True}}, now)
    for key, value in [
        ("currency", "EUR"),
        ("price", 0),
        ("marketDataUpdatedAt", "2025-12-01T00:00:00Z"),
    ]:
        bad = dict(cfg, market=dict(cfg["market"], **{key: value}))
        with pytest.raises(ValueError, match="Invalid or stale"):
            report.weights({"EXAMPLE": bad}, held, now)


def test_impact_uses_both_engines_with_same_frozen_request(publication):
    root = publication
    # A tiny Python pipeline makes changes to one runtime distinguishable from the other.
    module = root / "scripts/analysis"
    module.mkdir(parents=True)
    for file in ["kelly_math.py", "valuation_freshness.py"]:
        shutil.copy(report.ROOT / "scripts/analysis" / file, module)
    sync = module / "sync_configs.py"
    sync.write_text(
        "def recompute_derived(cfg):\n cfg['derived']=dict(expectedCagr=0.125, expectedMultiple=1.125, kelly={})\ndef _compute_scenario_metrics(cfg): return None\n"
    )
    js = root / "js/pages/analysis"
    js.mkdir(parents=True)
    for file in ["decision.js", "eventModel.js", "bayes.js"]:
        shutil.copy(report.ROOT / "js/pages/analysis" / file, js)
    fixtures.git(root, "add", "scripts", "js")
    fixtures.git(root, "commit", "-m", "base")
    assert report.report(root, "impact", "main")["changes"] == {}
    sync.write_text(sync.read_text().replace("0.125", "0.2"))
    board = js / "decision.js"
    board.write_text(board.read_text().replace("geometricCagr >= benchmark", "true"))
    result = report.report(root, "impact", "main")
    assert result["changed"] == 1
    diff = result["changes"]["EXAMPLE"]
    assert diff["gates.zone"] == dict(before="FAIR", after="BUY")
    assert diff["python.expectedCagr"] == dict(before=0.125, after=0.2)
    assert "metrics.expectedCagr" not in diff
    trace = report.report(root, "explain", "example")
    assert trace["frozenInputs"] == result["frozenInputs"]
    assert trace["inputs"]["refresh"]["observedAt"] == STAMP
    assert trace["metrics"]["outcomes"][0]["terminalPrice"] == 75
    assert trace["gates"]["zone"] == "BUY"
    assert trace["summary"]["buyThreshold"] == pytest.approx(112.5 / 1.1)
    assert not list((root / "scratch").iterdir())
    with pytest.raises(ValueError, match="ancestor"):
        report.ancestor(root, "--help")
    with pytest.raises(ValueError, match="Cannot replay"):
        report.evaluate(root, dict(configs=[{}], nowMs=0))
    with pytest.raises(ValueError, match="different universes"):
        report.differences({"X": {}}, {})


def test_event_trace_and_clock_in_worker(publication, monkeypatch, capsys):
    payload, _ = report.capture(publication, None)
    cfg = payload["configs"][0]
    cfg["eventForecast"] = dict(exits={"1": dict(elapsedYears=1)})
    cfg["refresh"]["eventHold"] = True
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    monkeypatch.setattr(sys, "path", sys.path.copy())
    real_clock = valuation_freshness.datetime
    model_derived.main()
    python = json.loads(capsys.readouterr().out)["EXAMPLE"]
    assert valuation_freshness.datetime is real_clock
    assert python["eligibility"] == "event_only" and python["unrounded"] is None
    trace = report.explain(cfg, report.evaluate(report.ROOT, payload)["EXAMPLE"])
    assert trace["inputs"]["eventExit"] == dict(elapsedYears=1)
    assert trace["sources"]["event"].endswith("EXAMPLE.json")


def test_subcommands_and_failure(monkeypatch):
    parser = argparse.ArgumentParser()
    financial.add_parser(parser.add_subparsers(dest="command"))
    calls = []

    def execute(command):
        calls.append(command)
        return subprocess.CompletedProcess(command, int(len(calls) > 1))

    monkeypatch.setattr(subprocess, "run", execute)
    args = parser.parse_args(["explain", "ABC", "--as-of", STAMP])
    args.func(args)
    assert calls[0][-3:] == ["explain", "ABC", STAMP]
    args = parser.parse_args(["impact", "--base", "main"])
    with pytest.raises(SystemExit):
        args.func(args)
    assert calls[1][-2:] == ["impact", "main"]


def test_rich_trim_reports_effective_target(publication):
    payload, _ = report.capture(publication, None)
    cfg = payload["configs"][0]
    # A certain 5% payoff is between the 4% cash rate and the 6.5% benchmark.
    cfg["scenarios"] = [dict(id="base", prob=1, growth=dict(epsCagr=0), valuation=dict(exitPe=21))]
    payload["weights"]["EXAMPLE"] = 0.08
    row = report.evaluate(report.ROOT, payload)["EXAMPLE"]
    trace = report.explain(cfg, row)
    assert trace["gates"]["targetWeight"] == 0.1
    assert trace["summary"]["verdict"] == "TRIM_RICH"
    assert trace["summary"]["targetWeight"] == 0.05


def test_sensitivity_uses_real_gates_and_preserves_restrictions(publication):
    payload, _ = report.capture(publication, None)
    payload["weights"]["EXAMPLE"] = 0.0
    payload["sensitivity"] = True
    result = report.evaluate(report.ROOT, payload)["EXAMPLE"]
    check = result["sensitivity"]
    assert check["status"] == "diagnostic"
    assert "SCENARIO VOL FLOOR" in result["gates"]["tickerWarnings"]
    assert check["adverseProbability"]["from"] == "Up"
    assert check["adverseProbability"]["to"] == "Down"
    assert check["adverseProbability"]["mass"] == 0.05
    lower = check["changes"]["price"]["down"]
    assert lower["verdict"] != result["gates"]["verdictCode"]
    # sqrt(.75 * 1.5) / (1 + price change) must clear the geometric hurdle.
    threshold = (0.75 * 1.5) ** 0.5 / 1.065 - 1
    assert lower["changed"] <= threshold <= lower["same"]
    assert lower["same"] - lower["changed"] < 1e-6
    assert set(check["changes"]) == {"price", "growth", "exitPe", "probability"}
    payload["configs"][0]["model"]["preferences"]["researchHold"] = "review"
    held = report.evaluate(report.ROOT, payload)["EXAMPLE"]
    assert held["sensitivity"] == {"status": "restricted"}
