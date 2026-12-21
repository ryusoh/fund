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
    assert "scripts/mutation_diff_scope.py" in workflow


def test_mutmut_also_copy_includes_cross_language_and_schema_dirs() -> None:
    """Parity and schema tests read js/ and schemas/ relative to the sandbox root."""
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    also_copy = config["tool"]["mutmut"]["also_copy"]
    assert "js/" in also_copy
    assert "schemas/" in also_copy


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
