"""No unmeasured profile can displace a measured one or relax review requirements."""

import json
from dataclasses import replace

import pytest

from scripts.agents import policy, registry
from scripts.agents.work_orders import GateItem, TaskState
from tests.python import test_task_harness as fixtures

repo = fixtures.repo
run = fixtures.run


def cohort(strategy="solo", cost=1):
    return [
        dict(
            model="fixture",
            reasoning="high",
            strategy=strategy,
            cost=cost,
            elapsed=30,
            repairs=0,
            failures=0,
            minutes=5,
            commit=str(i),
            outcome="clean",
            risk=3,
            harness="fixed",
            status="DONE",
        )
        for i in range(3)
    ]


def test_prefer_lower_cost_only_with_complete_evidence():
    rows = cohort("team") + cohort(cost=2)

    def decide():
        return policy.route(rows, ["scripts/new.py"], "fixed", 9)

    assert decide()["limit"] == 4 and decide()["profile"]["strategy"] == "team"
    assert decide()["independent_review"] and not decide()["human_approval"]
    for key, value in (
        ("outcome", "defect"),
        ("outcome", None),
        ("cost", None),
        ("harness", "other"),
        ("commit", "2"),
        ("minutes", None),
        ("failures", 1),
        ("risk", 1),
        ("model", None),
    ):
        old = rows[0][key]
        rows[0][key] = value
        assert decide()["profile"]["strategy"] == "solo" and decide()["limit"] == 1
        rows[0][key] = old
    visual = policy.route(rows, ["css/main.css"], "fixed", 3)
    assert visual["human_approval"] and visual["profile"] is None
    assert ".agents/rules/visual-ui.md" in visual["guides"]
    rows[0]["outcome"] = "defect"
    assert decide()["recommend_extra_review"] and decide()["observed_regressions"] == 1
    with pytest.raises(ValueError):
        policy.route(rows, ["file"], "fixed", 0)


def test_review_queue():
    g = GateItem(
        1,
        "job",
        ["scripts/a.py"],
        "true",
        "",
        status="REVIEW",
        risk=3,
        digest="abc",
        changed=["scripts/a.py"],
    )
    pending = replace(g, number=2, reviewer="reader", changed=["scripts/agents/auto_merge.py"])
    complete = replace(pending, number=3, approval="approved")
    result = policy.queue({"job": TaskState("job", "", [g, pending, complete])})
    assert [(r["number"], r["reason"]) for r in result] == [
        (2, "Explicit human approval required"),
        (1, "Independent review required"),
    ]
    assert all(r["digest"] == "abc" for r in result)


def test_route_and_adaptive_dispatch(repo, capsys, monkeypatch):
    from scripts.agents import task_harness as h

    assert run(repo, "route", "--files", "scripts/agents/new.py") == 0
    assert json.loads(capsys.readouterr().out)["profile"] is None
    assert run(repo, "feedback", "--queue") == 0
    assert json.loads(capsys.readouterr().out) == []
    args = ["dispatch", "demo", "plan.md", "--adaptive"]
    assert run(repo, *args, "--model", "a") == 1
    monkeypatch.setattr(h, "harness_version", lambda: "fixed")
    monkeypatch.setattr(h.feedback, "summary", lambda *a: {"assignments": cohort("team")})
    (repo / "plan.md").write_text((repo / "plan.md").read_text().replace("src/", "scripts/"))
    assert run(repo, "dispatch", "work", "plan.md", "--adaptive") == 0
    launched = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert len(launched) == 2 and launched[0]["profile"]["model"] == "fixture"
    assert run(repo, "dispatch", "work", "plan.md", "--adaptive") == 0
    events = registry.events(repo)
    assert sum(e.get("strategy") == "team" for e in events) == 2


def test_adaptive_dispatch_excludes_blocked_and_different_risks(repo, capsys, monkeypatch):
    from scripts.agents import task_harness as h

    monkeypatch.setattr(h, "harness_version", lambda: "fixed")
    monkeypatch.setattr(h.feedback, "summary", lambda *a: {"assignments": cohort("team")})
    first = GateItem(1, "first", ["docs/a.md"], "true", "")
    second = replace(first, number=2, files=["docs/b.md"])
    blocked = replace(first, number=3, files=["scripts/c.py"], depends=[1, 2])
    with registry.registry(repo) as states:
        states["jobs"] = TaskState("jobs", "plan.md", [first, second, blocked])
    assert run(repo, "dispatch", "jobs", "plan.md", "--adaptive") == 0
    output = capsys.readouterr()
    assert json.loads(output.err)["risk"] == 1
    assert json.loads(output.out)["number"] == 1
    with registry.registry(repo) as states:
        states["jobs"].gates.extend(
            [
                replace(first, number=4, files=["scripts/d.py"]),
                replace(first, number=5, files=["docs/e.md"]),
            ]
        )
    monkeypatch.setattr(
        h.feedback, "summary", lambda *a: {"assignments": [dict(r, risk=1) for r in cohort("team")]}
    )
    assert run(repo, "dispatch", "jobs", "plan.md", "--adaptive") == 0
    assert [json.loads(line)["number"] for line in capsys.readouterr().out.splitlines()] == [2, 5]


@pytest.mark.parametrize("outcome", [None, "clean", "reverted", "defect"])
def test_reversal_prompts_extra_review_once_per_matching_assignment(outcome):
    rows = cohort("team")
    rows[0].update(outcome=outcome, reversal="inverse")
    rows.extend([dict(rows[0], risk=1), dict(rows[0], harness="older")])
    result = policy.route(rows, ["scripts/new.py"], "fixed", 4)
    assert result["profile"] is None
    assert result["recommend_extra_review"]
    assert result["observed_regressions"] == 1
