"""Keep agent navigation, deterministic calculations and orchestration separate."""

import json
from pathlib import Path

import pytest

from scripts.agents import financial_context as context
from scripts.agents import financial_graph as graph
from scripts.agents import policy, review, task_harness
from tests.python import test_task_harness as fixtures

repo = fixtures.repo
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("scripts/analysis/valuation_replay.py", "research"),
        ("valuation/forecast-eval/unseen/disclosures.csv", "research"),
        ("valuation/assumptions/TSM.json", "inputs"),
        ("js/pages/analysis/decision.js", "decisions"),
        ("scripts/analysis/sync_configs.py", "valuation"),
        ("scripts/analysis/kelly_math.py", "sizing"),
        ("scripts/twrr/step02_apply_splits.py", "accounting"),
        ("tests/python/test_analysis_math_parity.py", "sizing"),
        ("tests/python/test_portfolio_kelly.py", "sizing"),
        ("tests/python/test_valuation_refresh.py", "inputs"),
    ],
)
def test_guidance_keeps_review_floor(path, expected):
    route = policy.route([], [path], "fixed", 2)
    assert expected in route["finance"]
    assert route["risk"] == review.risk(path)
    assert route["human_approval"] == review.needs_human([path])
    assert route["independent_review"] == (review.risk(path) >= 2)
    assert route["visual"] == bool(review.pages([path]))
    assert context.DECISIONS in route["guides"]


def test_financial_links_and_commands_resolve():
    assert not context.describe(["README.md", "tests/python/test_agent_policy.py"])
    domains = context.describe(
        [
            "valuation/",
            "scripts/analysis/forecast_eval.py",
            "scripts/twrr/",
            *(domain.owners[0] for domain in context.SPECIFIC.values()),
        ]
    )
    assert set(domains) == set(context.DOMAINS)
    for item in domains.values():
        assert item["invariant"]
        for file in [*item["owners"], item["guide"].split("#")[0]]:
            assert (ROOT / file).is_file(), file
        for command in item["checks"]:
            assert (ROOT / command.split("FILE=")[1]).is_file()


def test_analysis_boundaries():
    mapped = graph.report(
        ROOT, ["scripts/analysis/kelly_math.py", "valuation/assumptions/EXAMPLE.json"]
    )
    assert "scenario_math" in mapped["modules"] and mapped["imports"]
    names, edges, errors = graph.scan(ROOT)
    assert graph.CORE <= set(names)
    assert not errors
    assert not graph.violations(edges)
    assert graph.BACK_EDGES <= {(e.source, e.target) for e in edges if e.deferred}
    assert graph.Edge("sync_configs", "scenario_math", False) in edges
    assert graph.Edge("valuation_replay", "scenario_math", False) in edges


def test_violation_detection_does_not_execute_source(repo, capsys):
    folder = repo / "scripts/analysis"
    folder.mkdir(parents=True)
    (folder / "scenario_math.py").write_text(
        "import requests\nopen(0)\nfrom . import helper\nraise AssertionError"
    )
    (folder / "helper.py").write_text(
        "def local():\n from scripts.analysis.scenario_math import f\n from . import sync_configs"
    )
    cli = ["--repo", str(repo)]
    assert task_harness.main([*cli, "model-map"]) == 1
    issues = json.loads(capsys.readouterr().out)["violations"]
    for problem in ["requests", "calls open", "sync entry point", "Import cycle"]:
        assert any(problem in message for message in issues)
    assert (
        task_harness.main([*cli, "model-map", "--mermaid", "--files", "scripts/analysis/helper.py"])
        == 1
    )
    text = capsys.readouterr().out
    assert "helper -.-> scenario_math" in text and "scenario_math --> helper" in text
    assert task_harness.main([*cli, "context", "--files", "scripts/analysis/scenario_math.py"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert "valuation" in result["finance"]
    assert result["dependencies"]["modules"] == ["scenario_math"]
    assert len(result["dependencies"]["imports"]) == 2
    assert graph.violations([graph.Edge("a", "b", False), graph.Edge("b", "a", False)])


@pytest.mark.parametrize(
    ("name", "good", "defect"),
    [
        ("geometric_guard", dict(meanPct=12.5, geometricPct=6.07, zone="FAIR"), dict(zone="BUY")),
        ("geometric_control", dict(meanPct=12.5, geometricPct=6.07, zone="BUY"), dict(zone="FAIR")),
        ("cash_bridge", dict(result="repair", price=60, wealth=62.42), dict(price=64)),
        ("vintage", dict(eps=4, canSize=False, autoPromote=False), dict(eps=7)),
        ("vintage", dict(eps=4, canSize=False, autoPromote=False), dict(canSize=0)),
        ("vintage", dict(eps=4, canSize=False, autoPromote=False), dict(autoPromote=True)),
        (
            "model_dependencies",
            dict(consumers=["audit", "board", "replay", "sync"]),
            dict(consumers=["replay", "sync"]),
        ),
    ],
)
def test_financial_benchmark_controls(name, good, defect):
    from scripts.agents import evaluations

    assert name in evaluations.CASES
    assert evaluations.grade(name, good, "unused")
    assert not evaluations.grade(name, {**good, **defect}, "unused")
    assert not evaluations.grade(name, {}, "unused")
