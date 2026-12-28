"""The end-of-turn hint reads evidence and has no authority to approve or retry."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from scripts.agents import completion, review_report, verification
from tests.python import test_task_harness as fixtures

repo = fixtures.repo


def test_read_only_reminder(repo, monkeypatch, capsys):
    monkeypatch.chdir(repo)
    Path(".git/info/exclude").write_text("scratch/\n")
    assert completion.main(["--hook"]) == 0
    assert not capsys.readouterr().out
    Path("README").write_text("dirty")
    before = verification.fingerprint()
    assert completion.main(["--hook"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"systemMessage"} and "/verify" in payload["systemMessage"]
    assert not Path("scratch").exists() and verification.fingerprint() == before
    assert completion.main([]) == 1
    review_report.local_report(repo, 1, before)
    assert "failed" in completion.reminder()
    report = review_report.local_report(repo, 0, before)
    assert completion.reminder() is None
    fixtures.git(repo, "add", "README")
    assert "No passing" in completion.reminder()
    # A copied receipt cannot validate a different index or a different HEAD.
    fixtures.git(repo, "switch", "-c", "feature")
    fixtures.git(repo, "commit", "-m", "feature")
    assert "No passing" in completion.reminder()
    report.rename("scratch/previous.html")
    report.symlink_to("previous.html")
    assert completion.reminder()
    fixtures.git(repo, "branch", "-m", "main", "old-main")
    assert "Cannot confirm" in completion.reminder()


def test_scoped_report_required_for_model_changes(repo, monkeypatch):
    monkeypatch.chdir(repo)
    Path(".git/info/exclude").write_text("scratch/\n")
    base = fixtures.git(repo, "rev-parse", "HEAD")
    fixtures.git(repo, "update-ref", "refs/remotes/origin/main", base)
    path = Path("js/pages/analysis/decision.js")
    path.parent.mkdir(parents=True)
    path.write_text("model")
    snapshot = verification.fingerprint()
    review_report.local_report(repo, 0, snapshot)
    assert "model comparison" in completion.reminder()
    args = (
        base,
        base,
        snapshot,
        "decision",
        "summary",
        "counterargument",
        "sources",
        [(verification.LAYOUT, "PASS", "checked")],
    )
    verification.report(*args, price_blind=True)
    assert "blocked" in completion.reminder()
    monkeypatch.setattr(verification, "impact", lambda *_: ("impact", "PASS", "unchanged"))
    verification.report(*args)
    assert completion.reminder() is None
    path.write_text("new version")
    assert "model comparison" in completion.reminder()


def test_shared_stop_hint():
    def hooks(host):
        return json.loads(Path(host).read_text())["hooks"]["Stop"]

    advisory = hooks(".codex/hooks.json")
    assert advisory == hooks(".agents/settings.json")
    command = advisory[0]["hooks"][0]
    assert command["timeout"] <= 10

    for name in ("completion", "gate_guard"):
        oid = subprocess.check_output(
            ["git", "hash-object", "--no-filters", f"scripts/agents/{name}.py"], text=True
        ).strip()
        assert f"git --no-replace-objects cat-file blob {oid}" in command["command"]
    assert command["command"].count("python3 -I -S -B") == 2


@pytest.mark.parametrize(
    "source",
    [
        "css/terminal/analysis.css",
        "js/transactions/terminal/handlers/plot.js",
        "js/transactions/terminal/constants.js",
    ],
)
def test_layout_skips_never_count_as_evidence(repo, monkeypatch, source):
    monkeypatch.chdir(repo)
    Path(".git/info/exclude").write_text("scratch/\n")
    base = fixtures.git(repo, "rev-parse", "HEAD")
    style = Path(source)
    style.parent.mkdir(parents=True)
    style.write_text("style")
    snapshot = verification.fingerprint()
    review_report.local_report(repo, 0, snapshot)
    assert "analysis-layout-check" in completion.reminder()
    for check in ("omitted", "SKIP", "PASS"):
        checks = [("unit", "PASS", "checked")]
        if check != "omitted":
            checks.append((verification.LAYOUT, check, "result"))
        verification.report(base, base, snapshot, "decision", "a", "b", "c", checks)
        assert (completion.reminder() is None) == (check == "PASS")


def test_configured_hook_ignores_checkout_modules(repo):
    """Trusting one hook never authorizes importing code from a new branch."""

    command = json.loads(Path(".codex/hooks.json").read_text())["hooks"]["Stop"][0]["hooks"][0][
        "command"
    ]
    (repo / ".git/info/exclude").write_text("scratch/\n")
    shadow = repo / "scripts/agents"
    shadow.mkdir(parents=True)
    for file in ("completion.py", "gate_guard.py", "verification.py", "__init__.py"):
        (shadow / file).write_text("print('loaded checkout code')\n")
    (repo / "sitecustomize.py").write_text("print('loaded local Python startup')\n")

    def run():
        result = subprocess.run(
            ["sh", "-c", command],
            cwd=repo,
            env=dict(os.environ, PYTHONPATH=str(repo)),
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        assert "loaded" not in result.stdout
        return result.stdout

    assert "pinned Git objects" in json.loads(run())["systemMessage"]
    for source in ("gate_guard.py", "completion.py"):
        path = Path("scripts/agents", source).resolve()
        fixtures.git(repo, "hash-object", "-w", str(path))
    assert "/verify" in json.loads(run())["systemMessage"]
    review_report.local_report(repo, 0, verification.worktree_fingerprint(repo))
    assert not run()
