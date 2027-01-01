"""Known tasks must reach the right section without changing any review decision."""

from pathlib import Path

import pytest

from scripts.agents import doc_structure, policy, review, review_report


@pytest.mark.parametrize(
    ("path", "section"),
    [
        ("scripts/analysis/scenario_math.py", "fermat-pascal-kelly-system.md#22-core-formulas"),
        ("scripts/analysis/valuation_replay.py", "operations/valuation-research.md#study-map"),
        (
            "scripts/twrr/step06_compute_twrr.py",
            "data/twrr-data-pipeline.md#equity-returns-and-the-valuation-clock",
        ),
        (
            "scripts/agents/feedback.py",
            "agents/feedback.md#record-delivery-and-subsequent-outcomes",
        ),
        ("scripts/figures/generate_pe_data.py", "data/pe-forward-pe-pipeline.md#data-flow"),
        ("js/services/dataService.js", "data/pe-forward-pe-pipeline.md#data-flow"),
        ("scripts/analysis/eps_ratchet.py", "operations/valuation-research.md#eps-growth-ratchet"),
        ("scripts/analysis/filings_adapter.py", "data/filings-adapter.md#invocation"),
        (
            "js/transactions/chart/interaction.js",
            "ui/chart-crosshair-layout.md#where-the-crosshair-paints-runningamountoverlay",
        ),
        ("js/transactions/chart/core.js", "ui/y-axis-tick-algorithm.md#overview"),
        ("js/transactions/state.js", "frontend/terminal-data-readiness.md#the-gate"),
        ("scripts/sync_commands.py", "agents/command-skill-sync.md#adding-or-editing-a-skill"),
        (".github/workflows/pages.yml", "operations/pages-deploy.md#deploy-paths"),
    ],
)
def test_task_guidance(path, section):
    assert Path(path).is_file()
    route = policy.route([], [path], "fixed", 1)
    topics = {**route.get("finance", {}), **route.get("topics", {})}
    assert "docs/" + section.partition("#")[0] in route["guides"]
    assert "docs/" + section in {t["guide"] for t in topics.values()}
    assert 1 <= len(topics) <= 3
    assert route["risk"] == review.risk(path)
    assert route["independent_review"] == (review.risk(path) >= 2)
    assert route["human_approval"] == (review.enrollment_blocker([path]) is not None)
    assert route["visual"] == bool(review.pages([path]))


def test_mixed_and_unrelated_paths():
    paths = [
        "tests/python/test_generate_pe_data.py",
        "tests/js/services/dataService.test.js",
        "tests/js/transactions/chart_interaction.test.js",
    ]
    route = policy.route([], paths, "fixed", 1)
    assert set(route["finance"]) == {"forward_pe"}
    assert set(route["topics"]) == {"crosshair"}
    assert route["guides"].count("docs/data/pe-forward-pe-pipeline.md") == 1
    assert (
        "make test-js FILE=tests/js/services/dataService.test.js"
        in route["finance"]["forward_pe"]["checks"]
    )
    assert (
        "make test-py FILE=tests/python/test_generate_pe_data.py"
        in route["finance"]["forward_pe"]["checks"]
    )
    assert route["human_approval"] == (review.enrollment_blocker(paths) is not None)
    unrelated = policy.route(
        [], ["README.md", "js/other/core.js", "scripts/utils/eps_ratchet.py"], "fixed", 1
    )
    assert not unrelated.get("finance") and not unrelated.get("topics")
    assert all(not guide.startswith("docs/") for guide in unrelated["guides"])


def test_handoff_uses_same_guide_and_reports_coverage():
    paths = ["scripts/agents/work_orders.py", "scripts/agents/task_harness.py"]
    html = review_report.guide_review(paths)
    guide = "docs/agents/parallel-work.md"
    assert html.count(guide + "#register-a-plan-once") == 1
    assert "Review" in html
    assert "Updated" in review_report.guide_review(paths + [guide])
    assert not review_report.guide_review(["README.md"])


def test_routed_sections_resolve_and_reject_missing_fragments(tmp_path):
    from scripts.agents import guide_context

    assert not doc_structure.guide_errors(doc_structure.REPO_ROOT)
    for name, topic in guide_context.TOPICS.items():
        assert topic.invariant
        for path in [*topic.owners, *topic.tests]:
            assert name in policy.route([], [path], "fixed", 1)["topics"]
    (tmp_path / "docs/data").mkdir(parents=True)
    (tmp_path / "docs/data/pe-forward-pe-pipeline.md").write_text("# Renamed\n")
    errors = doc_structure.guide_errors(tmp_path)
    assert any("pe-forward-pe-pipeline.md#data-flow" in e for e in errors)
    assert any("scripts/analysis/eps_ratchet.py" in e for e in errors)
