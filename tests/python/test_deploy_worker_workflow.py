"""Guard the Cloudflare Worker deploy workflow conventions and secrets check."""

import re
from pathlib import Path

import pytest

WORKFLOW = Path(".github/workflows/deploy-worker.yml")


def _read_workflow() -> str:
    """Read the deploy-worker workflow text."""
    if not WORKFLOW.exists():
        pytest.skip(f"Workflow not found: {WORKFLOW}")
    return WORKFLOW.read_text(encoding="utf-8")


def test_deploy_worker_triggers_and_concurrency() -> None:
    """Workflow triggers on worker changes to main and never cancels an active deploy."""
    workflow = _read_workflow()
    assert re.search(r"branches:\s*\['main'\]", workflow)
    assert "worker/**" in workflow
    assert ".github/workflows/deploy-worker.yml" in workflow
    assert "workflow_dispatch:" in workflow
    assert "cancel-in-progress: false" in workflow


def test_deploy_worker_runtime_and_steps() -> None:
    """Workflow follows repo Node/action pins, tests worker, checks secrets, and deploys."""
    workflow = _read_workflow()
    assert "NODE_VERSION: '24'" in workflow
    assert "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24: true" in workflow
    assert "actions/checkout@v7" in workflow
    assert "actions/setup-node@v7" in workflow
    assert "tests/js/worker/index.test.js" in workflow
    assert "CLOUDFLARE_API_TOKEN" in workflow
    assert "CLOUDFLARE_ACCOUNT_ID" in workflow
    assert "working-directory: worker" in workflow
    assert "wrangler deploy" in workflow
