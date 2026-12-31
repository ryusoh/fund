"""Review evidence, release guardrails and deployment checks without live publication."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.agents import deploy_check, release, review, review_report
from scripts.agents.work_orders import GateItem, TaskState


def test_deploy_verification(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(deploy_check.subprocess, "check_output", lambda *a, **kw: "abc")
    monkeypatch.setattr(deploy_check.time, "sleep", lambda _n: None)
    Path("CNAME").write_text("example.invalid")
    for name in ("index.html", "calendar/index.html", "position/index.html", "terminal/index.html"):
        path = Path(name)
        path.parent.mkdir(exist_ok=True)
        path.write_text(name)
    Path("sw.js").write_text("fund-cache-abc")

    def fake(host, path):
        if path == "/prices":
            return 400, b"Missing required query param: symbols"
        return 200, Path(path[1:].split("?")[0]).read_bytes()

    monkeypatch.setattr(deploy_check, "fetch", fake)
    assert deploy_check.main("pages") == 0
    assert deploy_check.main("worker") == 0
    with pytest.raises(ValueError):
        deploy_check.main("other")
    monkeypatch.setattr(deploy_check, "fetch", lambda *_: (200, b"stale"))
    assert deploy_check.main("pages") == 1

    def fail(*args):
        raise OSError("offline")

    monkeypatch.setattr(deploy_check, "fetch", fail)
    assert deploy_check.main("worker") == 1


def test_deploy_transport(monkeypatch):
    from unittest.mock import MagicMock

    connection = MagicMock()
    result = connection.getresponse.return_value
    result.status = 200
    result.read.return_value = b"ok"
    monkeypatch.setattr(deploy_check.http.client, "HTTPSConnection", lambda *a, **kw: connection)
    assert deploy_check.fetch("example.invalid", "/") == (200, b"ok")
    connection.close.assert_called_once()


def test_policy_and_capture(tmp_path, monkeypatch):
    assert [
        review.risk(p)
        for p in (
            "docs/README.md",
            "docs/a.md",
            "tests/python/a.py",
            "js/base.js",
            "scripts/x.py",
            "Makefile",
        )
    ] == [0, 1, 1, 2, 3, 3]
    assert review.pages(["index.html", "position/index.html", "js/main.js", "icons.svg"]) == [
        "/",
        "/calendar/",
        "/position/",
        "/terminal/",
    ]
    g = GateItem(1, "title", ["a"], "true", "")
    with pytest.raises(ValueError):
        review.agreed_check(g, ["true"])
    g.acceptance = ["check"]
    with pytest.raises(ValueError):
        review.agreed_check(g, ["true"])
    with pytest.raises(ValueError):
        review.ready(g)
    monkeypatch.setattr(review.subprocess, "run", lambda *a, **kw: None)
    with pytest.raises(ValueError):
        review.capture(tmp_path, "/", 1234, tmp_path / "missing")


@pytest.mark.parametrize("folder", ["scripts", "scripts/browser"])
def test_capture_uses_screenshot_from_target_checkout(tmp_path, folder):
    checkout = tmp_path / "checkout"
    script = checkout / folder / "screenshot.mjs"
    script.parent.mkdir(parents=True)
    script.write_text(
        "import { writeFileSync } from 'node:fs';\n"
        "writeFileSync(process.argv[process.argv.indexOf('--out') + 1], process.argv[2]);\n"
    )
    dest = tmp_path / "before.png"
    review.capture(checkout, "/calendar/", 8125, dest)
    assert dest.read_text() == "/calendar/"


def test_release_is_opt_in(tmp_path, monkeypatch):
    patch = tmp_path / "review.patch"
    patch.write_bytes(b"reviewed")
    g = GateItem(
        1,
        "index",
        ["docs/README.md"],
        "make docs-check",
        "",
        status="REVIEW",
        risk=0,
        reviewer="qa",
        approval="record",
        base="base",
        digest=hashlib.sha256(b"reviewed").hexdigest(),
    )
    states = {"task": TaskState("task", "", [g])}
    with pytest.raises(ValueError):
        release.merge(tmp_path, states, g, 3, "head")
    for n in range(20):
        states["task"].gates.append(
            GateItem(
                n + 2,
                "previous",
                [],
                "",
                "",
                risk=0,
                status="DONE",
                outcome="clean",
                commit=f"{n:040x}",
            )
        )
    last = states["task"].gates[-1]
    last.commit = states["task"].gates[-2].commit
    assert not release.eligible(states)
    last.commit = "a" * 40
    assert release.eligible(states)
    merged = []
    reviews = [[dict(state="APPROVED", commit_id="old", user=dict(id=1, type="User"))]]
    pr = dict(
        headRefOid="head",
        baseRefOid="base",
        baseRefName="main",
        state="OPEN",
        isDraft=False,
        isCrossRepository=False,
        reviewDecision="APPROVED",
        mergeStateStatus="CLEAN",
    )
    checks = [
        {"name": name, "bucket": "pass"} for name in ("web-ci", "page-smoke", "diff-coverage")
    ]
    monkeypatch.setattr(release.wt, "ref", lambda *_: "base")
    monkeypatch.setattr(
        release.wt, "git", lambda *a: b"docs/README.md" if "--name-only" in a else b"reviewed"
    )
    monkeypatch.setattr(release.wt, "patch_path", lambda *a: patch)
    monkeypatch.setattr(release.wt, "snapshot", lambda _: b"reviewed")
    monkeypatch.setattr(
        subprocess,
        "check_output",
        lambda cmd, **kw: json.dumps(pr if "view" in cmd else reviews if "api" in cmd else checks),
    )
    execute = subprocess.run

    def run(cmd, **kwargs):
        if cmd[0] == "git":
            return execute(cmd, **kwargs)
        merged.append(cmd)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ValueError):
        release.merge(tmp_path, states, g, 3, "different")
    with pytest.raises(ValueError):
        release.merge(tmp_path, states, g, 3, "head")
    reviews[0][0]["commit_id"] = "head"
    patch.write_bytes(b"changed")
    with pytest.raises(ValueError):
        release.merge(tmp_path, states, g, 3, "head")
    patch.write_bytes(b"reviewed")
    checks[0]["bucket"] = "fail"
    with pytest.raises(ValueError):
        release.merge(tmp_path, states, g, 3, "head")
    assert not merged
    checks[0]["bucket"] = "pass"
    release.merge(tmp_path, states, g, 3, "head")
    pinned = ["gh", "pr", "merge", "3", "--squash", "--match-head-commit", "head"]
    assert merged == [pinned]
    message = "Keep the explanation.\n\nagent-authored: Codex"
    pr["commits"] = [{"oid": "head", "messageBody": message}]
    release.merge(tmp_path, states, g, 3, "head")
    assert merged[-1] == [*pinned, "--body=" + message]


def test_local_gate_report(tmp_path, monkeypatch):
    monkeypatch.setattr(review_report.wt, "git", lambda *_: b"Makefile\0<tag>\0")
    monkeypatch.setattr(review_report.wt, "ref", lambda *_: "1234567")
    result = review_report.local_report(tmp_path, 1, "fingerprint").read_text()
    assert "R3" in result and "&lt;tag&gt;" in result and "Failed" in result


def test_both_hosts_call_session():
    codex = json.loads(Path(".codex/hooks.json").read_text())
    claude = json.loads(Path(".agents/settings.json").read_text())
    hook = codex["hooks"]["SessionStart"]
    assert hook == claude["hooks"]["SessionStart"]
    assert 'bin/agent" session' in hook[0]["hooks"][0]["command"]


def test_review_history(tmp_path, monkeypatch):
    from unittest.mock import Mock

    def row(state, uid=1, kind="User"):
        return dict(user=dict(id=uid, type=kind), state=state, commit_id="head")

    def approved(*pages):
        monkeypatch.setattr(subprocess, "check_output", Mock(return_value=json.dumps(pages)))
        return release.approved(tmp_path, 3, "head")

    assert not approved([row("APPROVED", kind="Bot")])
    assert not approved([row("APPROVED")], [row("DISMISSED")])
    assert not approved([row("APPROVED"), row("CHANGES_REQUESTED", 2)])
    assert approved([row("CHANGES_REQUESTED")], [row("APPROVED"), row("COMMENTED")])


@pytest.mark.parametrize(
    "case", ["ok", "missing", "malformed", "duplicate", "wrong", "symlink", "invalid"]
)
def test_private_capture_summary(tmp_path, monkeypatch, case):
    runtime = tmp_path / "scratch/runtime"
    runtime.mkdir(parents=True)
    record = dict(
        tool="screenshot",
        route="/",
        failed=False,
        localFailures=3,
        consoleErrors=2,
        exceptions=1,
        elapsedMs=52,
        timing={"firstPaintMs": 17.5, "domReadyMs": None},
        events=["private"],
    )
    old = runtime / "screenshot-old.json"
    old.write_text(json.dumps(record))
    dest = tmp_path / "abc-home-after.png"

    def run(*args, **kwargs):
        dest.write_bytes(b"image")
        new = runtime / "screenshot-new.json"
        if case == "missing":
            return
        if case == "symlink":
            new.symlink_to(old)
            return
        if case == "duplicate":
            (runtime / "screenshot-second.json").write_text(old.read_text())
        if case == "wrong":
            record["route"] = "/calendar/"
        if case == "invalid":
            record["exceptions"] = True
        new.write_text("{" if case == "malformed" else json.dumps(record))

    monkeypatch.setattr(review.subprocess, "run", run)
    review.capture(tmp_path, "/", 8125, dest)
    for file in runtime.iterdir():
        file.unlink()
    patch = tmp_path / "demo.patch"
    patch.write_bytes(b"diff")
    monkeypatch.setattr(review_report.wt, "patch_path", lambda *_: patch)
    g = GateItem(
        1, "title", ["index.html"], "test -s index.html", "", screenshots=[dest.name], digest="abc"
    )
    html = review_report.report(tmp_path, g).read_text()
    assert "private" not in html
    if case == "ok":
        assert "Local failures 3" in html and "First paint 17.5 ms" in html
        assert "Console errors 2" in html and "Exceptions 1" in html
        assert dest.with_suffix(".json").stat().st_mode & 0o077 == 0
    else:
        assert "Runtime evidence unavailable" in html


def test_exclude_linked_runtime_directory(tmp_path):
    (tmp_path / "scratch").mkdir()
    (tmp_path / "scratch/runtime").symlink_to(tmp_path, target_is_directory=True)
    (tmp_path / "screenshot-existing.json").write_text("{}")
    assert not review.runtime_files(tmp_path)


def test_report_only_enforces_human_signoff_for_reserved_changes(monkeypatch, capsys):
    monkeypatch.setattr(release, "approved", lambda *_: False)
    for paths in [
        ["scripts/analysis/valuation.py"],
        ["scripts/agents/benchmarks.py"],
        ["docs/test.md"],
    ]:
        release.report(paths, "abc", 9)
    assert "financial invariants" in capsys.readouterr().out
    for paths in [
        [],
        ["index.html"],
        ["assets/backgrounds/main_background.avif"],
        ["scripts/model.py", "assets/fonts/example.ttf"],
        ["images/example.PNG"],
        [".github/workflows/ci.yml"],
        ["scripts/agents/release.py"],
    ]:
        with pytest.raises(SystemExit):
            release.report(paths, "abc", 9)
    assert not review.needs_human(["scripts/analysis/valuation.py"])
    assert review.nonvisual("js/utils/date.js")
    assert not review.nonvisual("js/ui/menu.js")


@pytest.mark.parametrize(
    "file",
    [
        "js/utils/date.js",
        "js/utils/logger.js",
        "js/services/dataService.js",
        "js/utils/colors.js",
        "js/utils/formatting.js",
        "js/utils/easing.js",
    ],
)
def test_js_human_review_consistent(file):
    expected = file.endswith(("colors.js", "formatting.js", "easing.js"))
    assert review.needs_human([file]) is expected
    assert review.nonvisual(file) is not expected
    assert bool(review.pages([file])) is expected


def test_isolated_verification_and_review_are_protected():
    runner = "scripts/agents/isolated.py"
    assert not review.nonvisual(runner)
    assert review.needs_human([runner, "tests/python/test_agent_grade_timeouts.py"])
    assert review.nonvisual("scripts/agents/experiments.py")
    assert not review.needs_human(["scripts/agents/experiments.py"])


def test_private_report_only_is_nonvisual_and_keeps_review_controls():
    report = "scripts/agents/review_report.py"
    paths = [report, "tests/python/test_agent_feedback.py"]
    assert review.risk(report) == 3
    assert review.nonvisual(report)
    assert not review.needs_human(paths)
    assert not review.pages(paths)
    for extra in (
        "index.html",
        "css/main.css",
        "scripts/agents/review.py",
        "scripts/agents/release.py",
    ):
        assert review.needs_human([*paths, extra])
        assert not review.nonvisual(extra)


def test_skill_markdown_keeps_high_risk_review_and_limits_mirrors():
    source = ".agents/skills/branch-cleanup/SKILL.md"
    mirror = ".claude/commands/branch-cleanup.md"
    reference = ".agents/skills/sibling-repo-sync/references/ryusoh.github.io.md"
    for path in (source, mirror, reference):
        assert review.risk(path) == 3
        assert review.nonvisual(path)
    assert not review.needs_human([source, mirror])
    assert not review.needs_human([source, reference])
    assert review.needs_human([mirror])
    assert review.needs_human([source, ".claude/commands/other.md"])
    for path in (
        ".agents/skills/branch-cleanup/run.py",
        ".agents/skills/branch-cleanup/settings.json",
        ".agents/skills/branch-cleanup/references/../policy.md",
        ".agents/skills/branch-cleanup/other.md",
        ".agents/rules/approval.md",
        ".claude/commands/nested/skill.md",
        ".claude/agents/reviewer.md",
        "scripts/sync_commands.py",
        "scripts/agents/auto_merge.py",
        "index.html",
    ):
        assert not review.nonvisual(path)
        assert review.needs_human([source, mirror, path])


def test_publication_policy_matches_report_and_routes_data_logic(capsys):
    for path in ("README.md", "DESIGN.md", "docs/guide.md", *review.DATA_LOGIC):
        assert review.enrollment_blocker([path]) is None
        release.report([path], "head", None)
        assert "human sign-off" not in capsys.readouterr().out
    for path in (
        "worker/src/index.js",
        "tests/browser/foo.mjs",
        "AGENTS.md",
        "scripts/agents/merge_evidence.py",
        "js/pages/calendar/index.js",
    ):
        assert review.enrollment_blocker([path])
        release.report([path], "head", None)
        assert path in capsys.readouterr().out
    assert review.enrollment_blocker([".claude/commands/ship.md"])
    assert review.enrollment_blocker([])
    assert review.pages(["js/transactions/dataLoader.js", "js/pages/calendar/index.js"]) == [
        "/calendar/"
    ]
