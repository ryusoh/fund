"""Only current, isolated, matched comparisons inform maintenance."""

from argparse import Namespace

import pytest

from scripts.agents import campaign, registry
from scripts.agents import worktrees as wt
from tests.python import test_agent_delivery as fixtures
from tests.python import test_agent_experiments as original

gate = fixtures.gate
repo = original.repo
trial = original.trial


def test_cycle(repo, trial):
    args = Namespace(
        name="loop",
        repo=repo,
        operation="cycle",
        checker="local",
        baseline="A",
        candidate="B",
        baseline_ref="HEAD",
        candidate_ref="HEAD",
        trials=1,
        job=None,
        cost=None,
        minutes=None,
        abandoned=False,
    )
    folder = wt.common(repo) / "fund-agents/experiments/loop"
    first = campaign.cycle(args, folder)
    assert first == campaign.cycle(args, folder)
    with pytest.raises(ValueError, match="Configuration"):
        campaign.cycle(Namespace(**(vars(args) | dict(candidate="X"))), folder)
    for _ in range(6):
        args.job = first["job"]
        first = campaign.cycle(args, folder)
    assert first["recommendation"] == "hold" and len(first["scores"]) == 6
    args.job = None
    assert campaign.cycle(args, folder) == first


def test_guidance_review(tmp_path, gate, monkeypatch):
    repo = tmp_path
    guide = repo / "AGENTS.md"
    guide.write_text("original")
    wt.git(repo, "add", "AGENTS.md")
    before = fixtures.commit(repo, "base")
    guide.unlink()
    wt.git(repo, "add", "AGENTS.md")
    after = fixtures.commit(repo, "base")

    def result(name, baseline, candidate, profile="solo"):
        arms = dict(
            baseline=dict(config="solo", revision=baseline),
            candidate=dict(config=profile, revision=candidate),
        )
        with registry.database(repo) as db:
            registry.append(
                db,
                "experiment",
                dict(name=name, plan=dict(arms=arms), recommendation="hold", effects={}),
            )

    result("profile", before, after, "team")
    result("unknown", before, "not-found")
    assert campaign.audit(repo, before)["due"] == ["AGENTS.md"]
    result("drop", before, after)
    report = campaign.audit(repo, before)
    assert report["unavailable"] == ["unknown"]
    assert report["components"]["AGENTS.md"]["experiment"] == "drop"
    assert not campaign.audit(repo, after)["components"]
    now = campaign.time.time()
    monkeypatch.setattr(campaign.time, "time", lambda: now + campaign.MONTH)
    assert campaign.audit(repo, before)["components"]["AGENTS.md"]["state"] == "expired"
    guide.write_text("edited")
    wt.git(repo, "add", "AGENTS.md")
    changed = fixtures.commit(repo, "base")
    assert campaign.audit(repo, changed)["components"]["AGENTS.md"]["state"] == "untested"


def test_audit_includes_reviewer_and_config_inputs(tmp_path, gate):
    paths = [".agents/agents/reviewer.md", ".agents/hooks.json", ".agents/settings.json"]
    for path in paths:
        file = tmp_path / path
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text("{}")
    wt.git(tmp_path, "add", *paths)
    sha = fixtures.commit(tmp_path, "base")
    assert campaign.audit(tmp_path, sha)["due"] == paths
