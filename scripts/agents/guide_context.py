"""Section-level navigation shared by task routing and private handoff reports."""

from __future__ import annotations

from typing import Any

from scripts.agents.financial_context import Domain, describe

TOPICS = {
    "crosshair": Domain(
        "docs/ui/chart-crosshair-layout.md#where-the-crosshair-paints-runningamountoverlay",
        "Paint pointer changes on the overlay. Keep renderer layout fields aligned.",
        ("js/transactions/chart/interaction.js", "js/transactions/chart.js"),
        (
            "tests/js/transactions/chart_interaction.test.js",
            "tests/js/transactions/chart_interaction_logic.test.js",
        ),
    ),
    "ticks": Domain(
        "docs/ui/y-axis-tick-algorithm.md#overview",
        "Generate dense ticks and resolve collisions in drawAxes.",
        ("js/transactions/chart/core.js",),
        (
            "tests/js/transactions/chart_core.test.js",
            "tests/js/transactions/drawAxes_labels.test.js",
        ),
    ),
    "readiness": Domain(
        "docs/frontend/terminal-data-readiness.md#the-gate",
        "Wait for transaction data before emitting command output.",
        ("js/transactions/state.js", "js/transactions/terminal/handlers/plot.js"),
        ("tests/js/transactions/state.test.js", "tests/js/transactions/terminal_plot.test.js"),
    ),
    "glass": Domain(
        "docs/ui/liquid-glass.md#how-to-change-it-safely",
        "Keep terminal settings scoped to that page and verify the affected views.",
        ("js/ui/liquidGlassRefraction.js", "js/ui/tableGlassEffect.js"),
        ("tests/js/ui/liquidGlassRefraction.test.js", "tests/js/ui/tableGlassEffect.test.js"),
    ),
    "analysis_ui": Domain(
        "docs/ui/analysis-ui.md#1-command-grammar--pane-lifecycle",
        "Preserve the terminal command grammar and pane lifecycle.",
        ("js/pages/analysis/lab.js",),
        ("tests/js/pages/analysis/lab.test.js",),
    ),
    "sync": Domain(
        "docs/agents/command-skill-sync.md#adding-or-editing-a-skill",
        "Edit canonical .agents sources, regenerate with scripts/sync_commands.py and run make sync-check.",
        ("scripts/sync_commands.py",),
        ("tests/python/test_sync_commands.py", "tests/python/test_skills.py"),
    ),
    "pages": Domain(
        "docs/operations/pages-deploy.md#deploy-paths",
        "Preserve the valuation publication check and service worker revision stamp. Deployment requires sign-off.",
        (".github/workflows/pages.yml",),
        ("tests/python/test_ci_parity.py",),
    ),
    "commands": Domain(
        "docs/operations/cli-commands.md#add-a-new-cli-subcommand",
        "Register the parser and callable in the command module.",
        ("scripts/cli.py",),
        ("tests/python/test_cli.py", "tests/python/test_commands.py"),
    ),
    "feedback": Domain(
        "docs/agents/feedback.md#record-delivery-and-subsequent-outcomes",
        "Keep inferred delivery separate from observed outcomes.",
        ("scripts/agents/feedback.py", "scripts/agents/delivery.py"),
        ("tests/python/test_agent_feedback.py", "tests/python/test_agent_delivery.py"),
    ),
    "plans": Domain(
        "docs/agents/parallel-work.md#register-a-plan-once",
        "Only verified accepted commits satisfy dependencies. Preserve registration and review boundaries.",
        ("scripts/agents/work_orders.py", "scripts/agents/task_harness.py"),
        ("tests/python/test_task_harness.py", "tests/python/test_documentation_lifecycle.py"),
    ),
    "documentation": Domain(
        "docs/README.md#document-lifecycle",
        "Check the owning guide and its behavioral tests. Preview moves before applying them.",
        (
            "scripts/agents/doc_structure.py",
            "scripts/agents/guide_context.py",
            "scripts/agents/policy.py",
        ),
        ("tests/python/test_doc_structure.py", "tests/python/test_guide_context.py"),
    ),
}

PREFIXES = {
    "sync": (".agents/skills/", ".agents/rules/", ".agents/agents/", ".claude/", ".codex/agents/"),
    "commands": ("scripts/commands/",),
    "crosshair": ("js/transactions/chart/renderers/",),
}


def topics(paths: list[str]) -> dict[str, dict[str, Any]]:
    return {
        name: topic.details()
        for name, topic in TOPICS.items()
        if any(
            path in topic.owners or path in topic.tests or path.startswith(PREFIXES.get(name, ()))
            for path in paths
        )
    }


def affected_sections(paths: list[str]) -> list[str]:
    """Advisory only. Report related sections once across the changed paths."""
    inputs = [p for p in paths if not p.startswith("docs/")]
    items = {**describe(inputs), **topics(inputs)}
    return sorted({item["guide"] for item in items.values()})
