"""Run the CI interfaces in throwaway repositories, with deliberate failure controls."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml  # type: ignore[import-untyped]

from scripts.agents import ci_gate

WORKFLOW = Path(".github/workflows/ci.yml").resolve()
MAKEFILE = Path("Makefile").resolve()


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "MAKEFLAGS", "MAKELEVEL"):
        monkeypatch.delenv(key, raising=False)
    git("init", "-q", "-b", "main")
    git("config", "user.email", "ci@example.invalid")
    git("config", "user.name", "CI fixture")
    Path("Makefile").write_text("_verify-after-tests:\n\t@test -L node_modules\n\t@$(CHECK)\n")
    Path(".gitignore").write_text("node_modules/\n")
    Path("node_modules").mkdir()
    git("add", "Makefile", ".gitignore")
    git("commit", "-qm", "base")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


@pytest.mark.parametrize("command", ["true", "false", "touch unexpected", "echo drift >> Makefile"])
def test_isolated_verification_checks_exit_and_cleanliness(repo, monkeypatch, command):
    monkeypatch.setenv("CHECK", command)
    if command == "true":
        ci_gate.verify()
    else:
        with pytest.raises(subprocess.CalledProcessError if command == "false" else RuntimeError):
            ci_gate.verify()
    assert not git("status", "--porcelain")
    assert len(git("worktree", "list").splitlines()) == 1


def test_hooks_see_the_same_project_python(repo, monkeypatch):
    python = repo / "venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    Path(".git/info/exclude").write_text("venv\n")
    monkeypatch.setenv("CHECK", f'test venv/bin/python -ef "{python}"')
    ci_gate.verify()
    assert python.exists()


def test_dirty_fixer_output_rejected_before_verification(repo):
    Path("unexpected").touch()
    with pytest.raises(RuntimeError, match="unexpected"):
        ci_gate.verify()


def run_make(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "-f", str(MAKEFILE), "PY=" + sys.executable, *args],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("failure", ["none", "js", "py", "missing"])
def test_real_diff_thresholds(repo, failure):
    for name in ("a.py", "b.js"):
        Path(name).write_text("x = 1\n")
    git("add", "a.py", "b.js")
    git("commit", "-qm", "change")
    Path("coverage").mkdir()
    Path("scratch").mkdir()
    Path("coverage/lcov.info").write_text(
        f"TN:\nSF:b.js\nDA:1,{int(failure != 'js')}\nend_of_record\n"
    )
    if failure != "missing":
        Path("scratch/coverage.xml").write_text(
            '<coverage><packages><package><classes><class filename="a.py"><lines>'
            f'<line number="1" hits="{int(failure != "py")}"/>'
            '</lines></class></classes></package></packages></coverage>'
        )
    result = run_make("ci-diff-coverage")
    assert (result.returncode == 0) == (failure == "none"), result
    if failure in ("js", "py"):
        assert "below 90%" in result.stderr


def test_browser_collects_all_failures(repo):
    Path("probe").write_text(
        '#!/bin/sh\necho "$@" >> calls\ncase "$*" in *crosshair*) exit 1;; esac\n'
    )
    Path("probe").chmod(0o755)
    result = run_make(f"MAKE={repo}/probe", "ci-browser")
    args = Path("calls").read_text().split()
    assert {
        "-j3",
        "-k",
        "smoke",
        "chart-crosshair-check",
        "chart-mobile-check",
        "ARGS=--require-data",
    } <= set(args)
    assert result.returncode != 0


@pytest.mark.parametrize(
    "status,evidence",
    [
        ("success", "123-abc"),
        ("failure", "123-abc"),
        ("success", ""),
        ("success", "123-old"),
        ("success", "122-abc"),
    ],
)
def test_required_status_bound_to_producer(status, evidence):
    jobs = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)["jobs"]
    gate = jobs["diff-coverage"]
    assert gate["needs"] == "web-ci" and "always()" in gate["if"]
    step = gate["steps"][0]
    assert step["env"]["VERIFIED"] == "${{ needs.web-ci.outputs.coverage }}"
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        env=dict(
            os.environ, RESULT=status, VERIFIED=evidence, GITHUB_RUN_ID="123", GITHUB_SHA="abc"
        ),
        check=False,
    )
    assert (result.returncode == 0) == (status == "success" and evidence == "123-abc")


def test_producer_runs_once_with_full_history_and_both_reports():
    jobs = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)["jobs"]
    web = jobs["web-ci"]
    assert web["outputs"]["coverage"] == "${{ steps.coverage.outputs.verified }}"
    assert "blob:none" in web["steps"][0]["with"]["filter"]
    steps = [step.get("run", "") for step in web["steps"]]
    assert steps.count("make precommit-fix CI_PARALLEL=1") == 1
    coverage = next(step for step in web["steps"] if step.get("id") == "coverage")
    assert coverage["run"].index("make ci-diff-coverage") < coverage["run"].index("verified=")
    for guard in ("coverage-exempt", "dependabot[bot]", "pull_request"):
        assert guard in coverage["if"] and guard in jobs["diff-coverage"]["if"]
    assert jobs["page-smoke"]["steps"][-1]["run"] == "make ci-browser"
    make = MAKEFILE.read_text()
    assert "-j3 _js-all-tests _pytest _ci-verify" in make
    assert "-n 2 --dist=loadfile" in make
    assert make.count("--fail-under 90") == 2
    assert not WORKFLOW.with_name("diff-coverage.yml").exists()


def test_filtered_checkout_hydrates_intermediate_and_deleted_blobs(repo, monkeypatch):
    steps = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)["jobs"]["web-ci"]["steps"]
    step = next(s for s in steps if s.get("id") == "hydrate")
    git("config", "uploadpack.allowFilter", "true")
    git("config", "uploadpack.allowAnySHA1InWant", "true")
    Path("deleted.py").write_text("old\n")
    git("add", "deleted.py")
    git("commit", "-qm", "last base commit")
    base_blob = git("rev-parse", "HEAD:deleted.py")
    git("switch", "-qc", "topic")
    Path("deleted.py").write_text("intermediate\n")
    git("commit", "-qam", "intermediate")
    middle_blob = git("rev-parse", "HEAD:deleted.py")
    git("rm", "-q", "deleted.py")
    git("commit", "-qm", "delete")
    git("clone", "-q", "--filter=blob:none", repo.as_uri(), "clone")
    monkeypatch.chdir("clone")
    missing = git("rev-list", "--objects", "--missing=print", "HEAD")
    assert all("?" + oid in missing for oid in (base_blob, middle_blob))
    subprocess.run(
        ["bash", "-e", "-c", step["run"].replace("${{ github.base_ref }}", "main")],
        check=True,
        env=dict(os.environ, RUNNER_TEMP=str(repo)),
    )
    assert "?" not in git("rev-list", "--objects", "--missing=print", "--no-object-names", "HEAD")
    assert git("rev-list", "--count", "origin/main..HEAD") == "2"


@pytest.mark.parametrize("job", ["web-ci", "page-smoke"])
def test_integration_tests_both_pinned_parents(repo, monkeypatch, job):
    steps = yaml.load(WORKFLOW.read_text(), Loader=yaml.BaseLoader)["jobs"][job]["steps"]
    integrate = next(s for s in steps if s.get("id") == "integrate")
    git("config", "uploadpack.allowFilter", "true")
    git("switch", "-qc", "reviewed")
    Path("proposal").write_text("branch")
    git("add", "proposal")
    git("commit", "-qm", "proposal")
    head = git("rev-parse", "HEAD")
    git("switch", "-q", "main")
    Path("newer").write_text("main")
    git("add", "newer")
    git("commit", "-qm", "advance main")
    base = git("rev-parse", "HEAD")
    git("init", "-q", "-b", "runner", "runner")
    monkeypatch.chdir("runner")
    git("remote", "add", "origin", repo.as_uri())
    git("fetch", "--depth=1", "origin", base)
    git("checkout", "--detach", "-q", "FETCH_HEAD")
    assert not git("branch", "-a", "--list", "main", "remotes/origin/main")
    command = ["bash", "-e", "-c", integrate["run"]]
    with pytest.raises(subprocess.CalledProcessError):
        subprocess.run(command, check=True, env=dict(os.environ, BASE=head, REVIEWED=head))
    subprocess.run(command, check=True, env=dict(os.environ, BASE=base, REVIEWED=head))
    assert git("rev-parse", "origin/main") == base
    assert git("show", "-s", "--format=%P") == f"{base} {head}"
    assert Path("newer").read_text() == "main" and Path("proposal").read_text() == "branch"
    assert not git("status", "--porcelain")


def test_ship_gate_adds_static_checks_without_repeating_tests(repo):
    # Replace the recursive make only. Inspect the actual target dependency graph.
    def calls(target, *args):
        return subprocess.check_output(
            [
                "make",
                "--no-print-directory",
                "-f",
                str(MAKEFILE),
                target,
                "MAKE=echo",
                "CI_PARALLEL=0",
                "SHIP_CHECK=0",
                *args,
            ],
            text=True,
        )

    normal = calls("_locked-precommit-fix")
    ship = calls("_locked-precommit-fix", "SHIP_CHECK=1")
    verify = calls("_locked-verify")
    static = "lint type sec sync-check thinking-check bot-pr-check"
    assert static not in normal and static in ship and static in verify
    assert ship.count("_js-all-tests") == ship.count("_pytest") == 1
    assert "_locked-test" not in ship and "_locked-test" in verify
    assert "verify-calendar-build" in ship and "_gate-preflight" in ship


@pytest.mark.parametrize(
    ("name", "body", "covered", "passes"),
    [
        ("worker/src/index.js", "export const quote = 1", False, False),
        ("sw.js", "fetch(request)", False, False),
        ("js/app.js", "start()", False, False),
        ("scripts/model.py", "run()", False, False),
        ("worker/src/index.js", "export const quote = 1", True, True),
        ("sw.js", "fetch(request)", True, True),
        ("scripts/model.py", "run()", True, True),
        ("docs/example.md", "example", False, True),
        ("js/vendor/library.js", "start()", False, True),
        ("js/comment.js", "// comment only", False, True),
        ("js/comment.js", "/**\n * notes\n */", False, True),
        ("scripts/example/__init__.py", '"""Package docs."""', False, True),
        ("scripts/example/__init__.py", '"""Package docs."""\nrun()', False, False),
        ("scripts/notes.py", "# comment only", False, True),
    ],
)
def test_diff_requires_production_sources_in_nonempty_reports(repo, name, body, covered, passes):
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + "\n")
    git("add", name)
    git("commit", "-qm", "one changed file")
    Path("coverage").mkdir()
    Path("scratch").mkdir()
    js = name if covered and name.endswith(".js") else "js/other.js"
    py = name.removeprefix("scripts/") if covered and name.endswith(".py") else "other.py"
    Path("coverage/lcov.info").write_text(f"TN:\nSF:{js}\nDA:1,1\nend_of_record\n")
    Path("scratch/coverage.xml").write_text(
        '<coverage><sources><source>scripts</source></sources><packages><package><classes>'
        f'<class filename="{py}"><lines><line number="1" hits="1"/></lines></class>'
        '</classes></package></packages></coverage>'
    )
    result = run_make("ci-diff-coverage")
    assert (result.returncode == 0) == passes, result
    if not passes:
        assert name in result.stderr


def test_jest_related_uses_package_config_and_propagates_failure(repo):
    import shlex

    config = yaml.safe_load((MAKEFILE.parent / ".pre-commit-config.yaml").read_text())
    hook = next(
        h for source in config["repos"] for h in source["hooks"] if h["id"] == "jest-related"
    )
    Path("package.json").write_text('{"jest":{}}')
    jest = Path("node_modules/.bin/jest")
    jest.parent.mkdir()
    jest.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > args\nexit 17\n')
    jest.chmod(0o755)
    result = subprocess.run(
        [*shlex.split(hook["entry"]), "js/services/dataService.js"], check=False
    )
    assert result.returncode == 17
    assert Path("args").read_text().splitlines() == [
        "--findRelatedTests",
        "--passWithNoTests",
        "js/services/dataService.js",
    ]


def test_coverage_inventory_handles_mixed_changes_and_ignores_deletions(repo):
    from scripts.agents.check_coverage_sources import missing_sources

    Path("coverage").mkdir()
    Path("scratch").mkdir()
    Path("coverage/lcov.info").write_text(
        "SF:js/ok.js\nDA:1,1\nend_of_record\nSF:sw.js\nend_of_record\n"
    )
    Path("scratch/coverage.xml").write_text(
        '<coverage><class filename="ok.py"><lines><line number="1" hits="1"/></lines></class></coverage>'
    )
    for name in (
        "js/ok.js",
        "scripts/ok.py",
        "scripts/bad.py",
        "worker/src/index.js",
        "sw.js",
        "js/comments.js",
        "js/vendor/lib.js",
    ):
        path = Path(name)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("/* comment */\n// more\n" if name.endswith("comments.js") else "start()\n")
        git("add", name)
    assert set(missing_sources("origin/main")) == {"scripts/bad.py", "worker/src/index.js", "sw.js"}
