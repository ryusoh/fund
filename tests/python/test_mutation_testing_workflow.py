"""Guard the weekly mutation-testing workflow and mutmut sandbox config."""

import re
import tomllib
from pathlib import Path

import yaml  # type: ignore[import-untyped]

WORKFLOW = Path(".github/workflows/mutation-testing.yml")
PYPROJECT = Path("pyproject.toml")
STRYKER_CONFIG = Path("stryker.config.mjs")
STRYKER_IGNORED_TESTS = (
    "tests/js/cursor/cursor_init_timing.test.js",
    "tests/js/transactions/chart/coreMountainFill.test.js",
)
JEST_ENV_DOCBLOCK_RE = re.compile(r"@jest-environment\s+\S+")


def test_mutation_workflow_pins_supported_python_runtime() -> None:
    """A floating 3.x runtime can select Python 3.15 whose native stack segfaults."""
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "python-version: '3.12'" in workflow
    assert "python-version: '3.x'" not in workflow


def test_mutation_workflow_splits_js_and_py_with_line_scoping() -> None:
    """JS and Python run in separate jobs and JS uses changed-line scoping."""
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "mutation-js:" in workflow
    assert "mutation-py:" in workflow
    assert "scripts/agents/mutation_diff_scope.py" in workflow


def test_mutmut_also_copy_includes_cross_language_and_schema_dirs() -> None:
    """Parity and schema tests read js/ and schemas/ relative to the sandbox root."""
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    also_copy = config["tool"]["mutmut"]["also_copy"]
    assert "js/" in also_copy
    assert "schemas/" in also_copy


def test_mutmut_sandbox_supplies_repository_fixtures() -> None:
    """The stats pass runs repository checks before testing any mutant."""
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    copied = [Path(path) for path in config["tool"]["mutmut"]["also_copy"]]
    for fixture in (
        ".python-version",
        ".nvmrc",
        ".pre-commit-config.yaml",
        "stryker.config.mjs",
        "index.html",
        "calendar/index.html",
        "position/index.html",
        "terminal/index.html",
        "valuation/assumptions/GOOG.json",
        "valuation/evidence/GOOG.jsonl",
        "valuation/events/MRVL.json",
        "valuation/lessons.jsonl",
        "valuation/parameter-evaluations.json",
        ".agents/settings.json",
        ".agents/skills/verify/SKILL.md",
        ".agents/skills/thesis-update/SKILL.md",
        ".claude/commands/verify.md",
        ".codex/hooks.json",
        "docs/research/analysis-pane-visual-design.md",
    ):
        path = Path(fixture)
        assert any(path.is_relative_to(root) for root in copied), fixture
        assert path.is_file(), fixture


def test_stryker_uses_per_test_coverage_and_ignores_incompatible_suites() -> None:
    """perTest avoids full-suite runs per mutant; docblock/source suites are excluded."""
    config = STRYKER_CONFIG.read_text(encoding="utf-8")
    assert "coverageAnalysis: 'perTest'" in config
    for test_path in STRYKER_IGNORED_TESTS:
        assert test_path in config, f"stryker.config.mjs must exclude {test_path}"


def test_js_tests_do_not_bypass_stryker_per_test_environment() -> None:
    """Any unignored `@jest-environment` docblock breaks Stryker perTest coverage."""
    allowed = set(STRYKER_IGNORED_TESTS)
    offenders: list[str] = []
    for path in sorted(Path("tests/js").rglob("*.test.js")):
        rel = path.as_posix()
        if rel in allowed:
            continue
        env = JEST_ENV_DOCBLOCK_RE.search(path.read_text(encoding="utf-8"))
        if env and env.group() != "@jest-environment @stryker-mutator/jest-runner/jest-env/node":
            offenders.append(rel)
    assert offenders == [], (
        "Remove redundant `@jest-environment jsdom` docblocks (jsdom is the default in "
        f"package.json) or exclude the suite in stryker.config.mjs: {offenders}"
    )


def test_mutmut_pytest_args_exclude_sandbox_incompatible_tests() -> None:
    """mutmut runs pytest inside mutants/ without .git or full repo root files."""
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    args = config["tool"]["mutmut"]["pytest_add_cli_args"]
    required_filters = (
        "--ignore=tests/python/test_csp_consistency.py",
        "--ignore=tests/python/test_doc_tool_references.py",
        "--ignore=tests/python/test_skills.py",
        "--deselect=tests/python/test_check_thinking_comments.py::test_iter_tracked_sources_excludes_vendor_and_minified",
        "--deselect=tests/python/test_generate_composition_data.py::test_deploy_figures_clean_generation",
    )
    for item in required_filters:
        assert item in args, f"[tool.mutmut].pytest_add_cli_args missing {item}"


def test_cloud_review_receives_only_current_run_reports() -> None:
    """No cached reports or uploads for jobs with an empty scope."""
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    for job in jobs.values():
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/cache"):
                assert step["with"]["path"] in {
                    "reports/stryker-incremental.json",
                    "mutants/mutmut-stats.json",
                    "mutants/scripts/**/*.meta",
                    ".mutation-state/mutmut.json",
                    ".mutation-state/stryker.json",
                }
                if step["with"]["path"] == "mutants/mutmut-stats.json":
                    assert "${{ github.sha }}" in step["with"]["key"]
                    assert "restore-keys" not in step["with"]
    js = jobs["mutation-js"]["steps"]
    js_ratchet = next(s for s in js if "check_mutation_ratchet.py" in s.get("run", ""))
    assert js_ratchet["if"] == "steps.scope.outputs.js_scope != ''"
    assert "--score-file reports/mutation/mutation.json" in js_ratchet["run"]
    assert js[-1]["if"] == "always() && steps.scope.outputs.js_scope != ''"
    assert jobs["mutation-py-shard"]["if"] == "needs.mutation-py-plan.outputs.shards != ''"
    report = jobs["mutation-py"]
    assert report["needs"] == ["mutation-py-plan", "mutation-py-shard"]
    assert "if" not in report
    merge = next(s for s in report["steps"] if s.get("id") == "merge")
    ratchet = next(s for s in report["steps"] if "check_mutation_ratchet.py" in s.get("run", ""))
    upload = report["steps"][-1]
    assert "mutation_shards.py merge" in merge["run"]
    assert "--score-file mutants/mutmut-cicd-stats.json" in ratchet["run"]
    assert upload["if"] == "always() && steps.merge.outcome == 'success'"
    assert upload["with"]["name"] == "mutation-reports-py"
    assert upload["with"]["path"].splitlines() == [
        "mutants/mutmut-cicd-stats.json",
        "mutants/mutmut-results.txt",
        "mutants/observations.json",
    ]


def test_python_shards_save_diagnostics_before_job_timeout() -> None:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    job = jobs["mutation-py-shard"]
    assert job["strategy"]["fail-fast"] is False
    restore, stage, run, export, upload, save = job["steps"][-6:]
    assert stage["id"] == "stage"
    assert run["if"] == "steps.stage.outputs.uncovered != 'true'"
    assert "timeout --signal=INT" in run["run"]
    limit = re.search(r" (\d+)m python -m mutmut run", run["run"])
    assert limit and int(limit[1]) < job["timeout-minutes"]
    assert "mutmut results --all true > mutants/mutmut-results.txt" in export["run"]
    assert upload["with"]["if-no-files-found"] == "error"
    assert save["uses"].startswith("actions/cache/save@")
    prefix = restore["with"]["restore-keys"]
    assert "${{ github.run_id }}-${{ matrix.shard }}-" in prefix
    assert save["with"]["key"] == prefix + "${{ github.run_attempt }}"
    for step in (export, upload, save):
        assert step["if"] == "always() && steps.stage.outcome == 'success'"


def test_worker_suites_collect_coverage_in_jest_and_stryker():
    import json

    jest = json.loads(Path("package.json").read_text())["jest"]
    assert {"sw.js", "worker/src/**/*.js"} <= set(jest["collectCoverageFrom"])
    assert "tests/js/worker/index.test.js" not in STRYKER_CONFIG.read_text()
    assert (
        "@jest-environment @stryker-mutator/jest-runner/jest-env/node"
        in Path("tests/js/worker/index.test.js").read_text()
    )


def test_schedule_augments_diff_and_records_only_successful_current_observations():
    jobs = yaml.safe_load(WORKFLOW.read_text())["jobs"]
    plan = next(s["run"] for s in jobs["mutation-py-plan"]["steps"] if s.get("id") == "plan")
    assert plan.index('if [ -z "$PY_SCOPE" ]') < plan.index("git diff --diff-filter=ACMRT")
    assert plan.index("mutation_diff_scope.py --python") < plan.index("mutation_shards.py prepare")
    assert 'PY_SCOPE="$PY_SCOPE"' in plan
    for job, tool in (("mutation-js", "stryker"), ("mutation-py", "mutmut")):
        steps = jobs[job]["steps"]
        cache = next(
            s for s in steps if s.get("with", {}).get("path") == f".mutation-state/{tool}.json"
        )
        history = next(s for s in steps if "mutation_history.py" in s.get("run", ""))
        ratchet = next(s for s in steps if "check_mutation_ratchet.py" in s.get("run", ""))
        assert steps.index(ratchet) < steps.index(cache) < steps.index(history) < len(steps) - 1
        assert cache["if"] == history["if"]
        assert "github.event_name == 'schedule'" in history["if"]
        assert "always()" not in history["if"]
        assert tool in history["run"]
        assert cache["with"]["restore-keys"] == f"mutation-history-v1-{tool}-"
        assert cache["with"]["key"].endswith("${{ github.run_id }}-${{ github.run_attempt }}")
        if tool == "stryker":
            assert "steps.scope.outputs.js_scope != ''" in history["if"]
            assert history["env"] == {"JS_SCOPE": "${{ steps.scope.outputs.js_scope }}"}
        else:
            assert any(step.get("with", {}).get("name") == "mutmut-plan" for step in steps)
