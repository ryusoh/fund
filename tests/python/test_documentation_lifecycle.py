"""Registration, authoring examples and historical records have different lifetimes."""

import re
from pathlib import Path

import pytest

from scripts.agents import task_harness, work_orders
from tests.python import test_task_harness as fixtures

repo = fixtures.repo
run = fixtures.run
PLAN = "docs/research/pilot.md"
ACTIVE = """# Pilot

**Plan state:** Active

### Work Order 1: Example [docs]

- **Status:** Pending
- **Files:** README
- **Find:** base
- **Change:** Add instructions.
- **Verify:** make docs-check
"""


def write_plan(root, content):
    path = root / PLAN
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


@pytest.mark.parametrize("command", ["init", "dispatch"])
def test_historical_documents_cannot_register(repo, command):
    for study in (
        "agent-state-machine-harness",
        "analysis-pane-visual-design",
        "arista-sysdb-agent-harness-architecture",
        "google-jupiter-orion-agent-harness-architecture",
    ):
        contents = Path(f"docs/research/{study}.md").read_text()
        assert work_orders.parse_work_orders(contents).gates
        write_plan(repo, contents)
        assert run(repo, command, "study", PLAN) == 1
        assert not task_harness.snapshot(repo)


@pytest.mark.parametrize(
    "content",
    [
        ACTIVE.replace("Active", "Superseded"),
        ACTIVE.replace("**Plan state:** Active", ""),
        ACTIVE.replace("Active", "Active\n**Plan state:** Completed"),
        ACTIVE.replace("Pending", "Completed"),
        ACTIVE.replace("Pending", "Pending\n- **Status:** Completed"),
        ACTIVE.replace("- **Status:** Pending", ""),
        ACTIVE.replace("make docs-check", "make docs-check && make sync-check"),
        ACTIVE.replace("make docs-check", "make docs-check | cat"),
        ACTIVE.replace("make docs-check", "  "),
        ACTIVE.replace("### Work", "```markdown\n### Work") + "```\n",
        "~~~md\n" + ACTIVE + "~~~\n",
    ],
)
def test_reject_inactive_ambiguous_and_example_plans(repo, content):
    write_plan(repo, content)
    assert run(repo, "init", "inactive", PLAN) == 1
    assert not task_harness.snapshot(repo)


def test_living_guides_and_completed_standalone_orders_are_not_plans(repo):
    write_plan(repo, ACTIVE).rename(repo / "docs" / "guide.md")
    assert run(repo, "init", "docs", "docs/guide.md") == 1
    (repo / "private.md").write_text(ACTIVE.replace("Pending", "Completed"))
    assert run(repo, "init", "private", "private.md") == 1


def test_active_research_plan_and_retirement(repo):
    source = write_plan(repo, ACTIVE)
    assert run(repo, "init", "pilot", PLAN) == 0
    source.write_text(ACTIVE.replace("Active", "Completed"))
    assert run(repo, "dispatch", "pilot", PLAN) == 1
    source.write_text(ACTIVE.replace("Pending", "Completed"))
    assert run(repo, "start", "pilot", "--owner", "worker") == 1
    source.write_text(ACTIVE.replace("README", "other"))
    assert run(repo, "dispatch", "pilot", PLAN) == 1
    assert task_harness.snapshot(repo)["pilot"].gate(1).status == "PENDING"
    source.write_text(ACTIVE)
    assert run(repo, "dispatch", "pilot", PLAN) == 0
    assert task_harness.snapshot(repo)["pilot"].gate(1).status == "IN_PROGRESS"


def test_live_example_has_unique_anchors_and_scoped_checks():
    guide = Path("docs/agents/parallel-work.md").read_text()
    example = re.search(r"```markdown\n(.*?)\n```", guide, re.S)
    assert example
    plan = work_orders.registration_plan(example[1], PLAN)
    assert [(g.number, g.depends, g.files) for g in plan.gates] == [
        (1, [], ["docs/agents/parallel-work.md"]),
        (2, [1], ["docs/README.md"]),
    ]
    for gate in plan.gates:
        needle = work_orders._fields(gate.body)["find"].strip("`")
        target = Path(gate.files[0]).read_text().replace(example[0], "")
        assert target.count(needle) == 1
        assert gate.verification == "make docs-check"


def test_audit_measures_routes_and_active_plans_without_registration(repo, capsys):
    import json

    from scripts.agents import doc_structure

    write_plan(repo, ACTIVE)
    (repo / "docs/research/history.md").write_text(ACTIVE.replace("Active", "Completed"))
    guide = repo / "docs/data/pe-forward-pe-pipeline.md"
    guide.parent.mkdir()
    guide.write_text("# Data flow")
    owner = repo / "scripts/figures/generate_pe_data.py"
    owner.parent.mkdir(parents=True)
    owner.write_text("")
    fixtures.git(repo, "add", ".")
    assert doc_structure.main(["audit"], root=repo) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["eligible_research_orders"] == {PLAN: 1}
    assert data["paths_per_guide"] == {"docs/data/pe-forward-pe-pipeline.md": 1}
    assert data["direct_guides"] == 1
    assert not task_harness.snapshot(repo)


def test_closed_order_cannot_claim_or_satisfy_pending_dependency(repo):
    second = ACTIVE[ACTIVE.index("### Work Order") :].replace("Order 1", "Order 2")
    plan = ACTIVE + "\n" + second.replace("- **Files:", "- **Depends:** 1\n- **Files:")
    path = write_plan(repo, plan)
    assert run(repo, "init", "pilot", PLAN) == 0
    path.write_text(plan.replace("Pending", "Completed", 1))
    assert run(repo, "start", "pilot", "1", "--owner", "worker") == 1
    assert run(repo, "start", "pilot", "2", "--owner", "worker") == 1
    assert [g.status for g in task_harness.snapshot(repo)["pilot"].gates] == ["PENDING", "PENDING"]


@pytest.mark.parametrize("command", ["start", "dispatch"])
@pytest.mark.parametrize("closed", ["plan", "order"])
def test_private_plan_retired_after_registration(repo, command, closed):
    assert run(repo, "init", "pilot", "plan.md") == 0
    source = repo / "plan.md"
    content = source.read_text()
    if closed == "plan":
        source.write_text("**Plan state:** Completed\n" + content)
    else:
        source.write_text(content.replace("- **File**:", "- **Status:** Completed\n- **File**:", 1))
    args = ["--owner", "worker"] if command == "start" else ["plan.md"]
    assert run(repo, command, "pilot", *args) == 1
    assert task_harness.snapshot(repo)["pilot"].gate(1).status == "PENDING"


def test_reopen_specified_research_order_without_status(repo):
    deferred = ACTIVE.replace("[docs]", "[skip]").replace("- **Status:** Pending\n", "")
    path = write_plan(repo, deferred)
    assert run(repo, "init", "later", PLAN) == 0
    assert run(repo, "start", "later", "--owner", "worker") == 1
    assert task_harness.snapshot(repo)["later"].gate(1).status == "SKIPPED"
    assert run(repo, "reopen", "later", "1") == 0
    path.write_text(deferred.replace("Active", "Completed"))
    assert run(repo, "start", "later", "--owner", "worker") == 1
    path.write_text(deferred.replace("README", "other"))
    assert run(repo, "start", "later", "--owner", "worker") == 1
    path.write_text(deferred)
    assert run(repo, "start", "later", "--owner", "worker") == 0
    state = task_harness.snapshot(repo)["later"]
    assert state.gate(1).status == "IN_PROGRESS"
    assert "reopened this deferred order" in work_orders.render_worker_prompt(state, "1")


def test_reopening_cannot_override_a_closed_order_status(repo):
    write_plan(repo, ACTIVE.replace("[docs]", "[skip]").replace("Pending", "Completed"))
    assert run(repo, "init", "closed", PLAN) == 0
    assert run(repo, "reopen", "closed", "1") == 0
    assert run(repo, "start", "closed", "--owner", "worker") == 1
    assert not task_harness.snapshot(repo)["closed"].gate(1).worktree
