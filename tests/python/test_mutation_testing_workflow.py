"""Guard the weekly mutation-testing workflow and mutmut sandbox config."""

import re
import tomllib
from pathlib import Path

WORKFLOW = Path(".github/workflows/mutation-testing.yml")
PYPROJECT = Path("pyproject.toml")
STRYKER_CONFIG = Path("stryker.config.mjs")
STRYKER_IGNORED_TESTS = (
    "tests/js/cursor/cursor_init_timing.test.js",
    "tests/js/transactions/chart/coreMountainFill.test.js",
    "tests/js/worker/index.test.js",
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
        if JEST_ENV_DOCBLOCK_RE.search(path.read_text(encoding="utf-8")):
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
    workflow = WORKFLOW.read_text(encoding="utf-8")
    for language, report in (
        ("js", "reports/mutation/mutation.json"),
        ("py", "mutants/mutmut-cicd-stats.json"),
    ):
        job = workflow.split(f"    mutation-{language}:\n", 1)[1].split("\n    mutation-", 1)[0]
        cache = job.split("uses: actions/cache@", 1)[1].split("key:", 1)[0]
        assert report not in cache
        assert f"path: {report.split('/')[0]}/\n" not in cache
        ratchet = job.split("- name: Ratchet check", 1)[1]
        assert f"if: steps.scope.outputs.{language}_scope != ''" in ratchet
        assert f"--score-file {report}" in ratchet
        assert f"if: always() && steps.scope.outputs.{language}_scope != ''" in ratchet
    assert "python -m mutmut results > mutants/mutmut-results.txt" in workflow
    assert "mutants/mutmut-results.txt" in workflow.split("name: mutation-reports-py")[1]
