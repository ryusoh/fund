#!/usr/bin/env python3
"""
Verify that GitHub Actions CI workflow calls 'make precommit-fix'.

This ensures CI parity with local development - any checks added to
'make precommit-fix' will automatically run in CI.
"""

import ast
import csv
import re
import runpy
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest

CI_WORKFLOW = Path(".github/workflows/ci.yml")
MAKEFILE = Path("Makefile")


def get_ci_workflow_content() -> str:
    """Read CI workflow file."""
    if not CI_WORKFLOW.exists():
        pytest.skip(f"CI workflow not found: {CI_WORKFLOW}")
    return CI_WORKFLOW.read_text()


def get_makefile_content() -> str:
    """Read Makefile."""
    if not MAKEFILE.exists():
        pytest.skip(f"Makefile not found: {MAKEFILE}")
    return MAKEFILE.read_text()


class TestCIParity:
    """Test suite for CI parity verification."""

    def test_makefile_has_precommit_fix_target(self):
        """Verify Makefile has 'precommit-fix' target."""
        content = get_makefile_content()
        assert "precommit-fix:" in content, "Makefile missing 'precommit-fix' target"

    def test_ci_calls_makefile_target(self):
        """Verify CI workflow calls 'make precommit-fix' directly."""
        content = get_ci_workflow_content()
        assert (
            "make precommit-fix" in content
        ), "CI workflow should call 'make precommit-fix' to ensure parity"

    def test_pr_checkout_fetches_full_history_for_bot_hygiene(self):
        """String '0' stays truthy so PR checkout receives full history."""
        content = get_ci_workflow_content()
        match = re.search(r"^\s*fetch-depth:\s*(.+)$", content, re.MULTILINE)
        assert match is not None, "CI workflow must set actions/checkout fetch-depth"
        assert match.group(1).strip() == (
            "${{ github.event_name == 'pull_request' && '0' || '1' }}"
        ), "PR bot-hygiene checks need full history; numeric 0 falls through to 1"

    def test_ci_no_duplicate_ruff(self):
        """Verify CI doesn't duplicate ruff check."""
        content = get_ci_workflow_content()
        assert (
            "ruff check" not in content
        ), "CI should not call 'ruff check' directly - use Makefile"

    def test_ci_no_duplicate_pytest(self):
        """Verify CI doesn't duplicate pytest."""
        content = get_ci_workflow_content()
        # Allow 'python -m pytest' only if it's within a make command
        lines = content.split("\n")
        for line in lines:
            if "pytest" in line and "make" not in line:
                pytest.fail(
                    f"CI should not call 'pytest' directly - use Makefile. Found: {line.strip()}"
                )

    def test_ci_no_duplicate_eslint(self):
        """Verify CI doesn't duplicate eslint."""
        content = get_ci_workflow_content()
        assert "eslint" not in content, "CI should not call 'eslint' directly - use Makefile"

    def test_ci_no_duplicate_stylelint(self):
        """Verify CI doesn't duplicate stylelint."""
        content = get_ci_workflow_content()
        assert "stylelint" not in content, "CI should not call 'stylelint' directly - use Makefile"

    def test_ci_no_duplicate_prettier(self):
        """Verify CI doesn't duplicate prettier."""
        content = get_ci_workflow_content()
        assert "prettier" not in content, "CI should not call 'prettier' directly - use Makefile"

    def test_ci_no_duplicate_black(self):
        """Verify CI doesn't duplicate black."""
        content = get_ci_workflow_content()
        assert "black" not in content, "CI should not call 'black' directly - use Makefile"

    def test_ci_no_duplicate_mypy(self):
        """Verify CI doesn't duplicate mypy."""
        content = get_ci_workflow_content()
        # mypy is allowed via pre-commit hooks
        if "mypy" in content:
            # Check it's only in pre-commit context, not as direct run
            assert "run: mypy" not in content, "CI should not call 'mypy' directly - use Makefile"

    def test_ci_no_duplicate_bandit(self):
        """Verify CI doesn't duplicate bandit."""
        content = get_ci_workflow_content()
        assert "bandit" not in content, "CI should not call 'bandit' directly - use Makefile"

    def test_wrangler_in_package_json(self):
        """Verify wrangler is in package.json for deploy-worker target."""
        pkg_json = Path("package.json")
        if not pkg_json.exists():
            pytest.skip("package.json not found")

        import json

        data = json.loads(pkg_json.read_text())
        dev_deps = data.get("devDependencies", {})

        assert (
            "wrangler" in dev_deps
        ), "wrangler should be in devDependencies for deploy-worker target"

    def test_twrr_steps_include_all_figure_generators(self):
        """Verify TWRR_STEPS includes all figure data generators.

        Regression: geography and marketcap plots were stale because their
        generation scripts were only in the weekly VT workflow, not in the
        main TWRR pipeline.  All generate_*_data.py / generate_*_from_*.py
        scripts that produce figures must run on every twrr-refresh.
        """
        content = get_makefile_content()

        required_scripts = [
            "scripts/figures/generate_composition_data.py",
            "scripts/figures/generate_geography_data.py",
            "scripts/figures/generate_marketcap_from_composition.py",
        ]
        for script in required_scripts:
            assert script in content, (
                f"TWRR_STEPS missing {script} — "
                "figure data will be stale between weekly VT updates"
            )

    def test_makefile_uses_npx_yes_for_wrangler(self):
        """Verify Makefile uses npx --yes for wrangler."""
        content = get_makefile_content()
        # Check that deploy-worker uses npx --yes wrangler or wrangler is in package.json
        if "wrangler deploy" in content:
            assert (
                "npx --yes wrangler deploy" in content
            ), "Makefile should use 'npx --yes wrangler deploy' for CI compatibility"

    def test_python_imports_declared_in_requirements(self):
        """Verify top-level Python imports exist in requirements*.txt (CI parity)."""
        req_files = [Path("requirements.txt"), Path("requirements-dev.txt")]
        if not all(p.exists() for p in req_files):
            pytest.skip("requirements files not found")

        declared = _load_declared_python_imports(req_files)
        local_modules = _collect_local_python_modules()
        scan_files = [
            p
            for p in sorted(Path("scripts").rglob("*.py"))
            if "vendor" not in p.parts and "filings" not in p.parts
        ] + sorted(Path("tests/python").glob("test_*.py"))

        undeclared = _find_undeclared_imports(scan_files, declared, local_modules)
        assert (
            not undeclared
        ), "Top-level imports missing from requirements.txt / requirements-dev.txt:\n" + "\n".join(
            f"  - {mod}: {', '.join(files)}" for mod, files in sorted(undeclared.items())
        )

    def test_undeclared_import_scanner_flags_missing_package(self, tmp_path: Path):
        """Verify the AST import scanner rejects undeclared packages like defusedxml."""
        probe = tmp_path / "probe.py"
        probe.write_text("import defusedxml.ElementTree\n", encoding="utf-8")
        undeclared = _find_undeclared_imports([probe], {"pandas", "numpy"}, {"scripts"})
        assert undeclared == {"defusedxml": [str(probe)]}

    def test_all_pipeline_delisted_loaders_match_csv(self) -> None:
        """Every TWRR pipeline delisted-ticker loader must cover data/delisted_tickers.csv."""
        csv_path = Path("data/delisted_tickers.csv")
        if not csv_path.exists():
            pytest.skip("delisted_tickers.csv not found")
        with csv_path.open("r", encoding="utf-8") as f:
            expected = {
                (row.get("ticker") or "").strip().upper()
                for row in csv.DictReader(f)
                if (row.get("ticker") or "").strip()
            }
        assert expected

        from scripts.data.fetch_market_caps import load_delisted_tickers as load_mcaps_delisted
        from scripts.data.fetch_ticker_metadata import load_delisted_tickers as load_meta_delisted
        from scripts.figures.generate_geography_data import (
            load_delisted_tickers as load_geo_delisted,
        )
        from scripts.figures.generate_pe_data import load_delisted_tickers as load_pe_delisted
        from scripts.figures.generate_yield_data import load_delisted_tickers as load_yield_delisted
        from scripts.twrr.step_validate import load_delisted_tickers as load_validate_delisted
        from scripts.twrr.utils import load_delisted_tickers as load_twrr_delisted

        loaders: dict[str, Callable[[], Iterable[str]]] = {
            "twrr.utils": load_twrr_delisted,
            "twrr.step_validate": load_validate_delisted,
            "fetch_ticker_metadata": load_meta_delisted,
            "fetch_market_caps": load_mcaps_delisted,
            "generate_yield_data": load_yield_delisted,
            "generate_geography_data": load_geo_delisted,
            "generate_pe_data": load_pe_delisted,
        }
        for name, loader in loaders.items():
            loaded = {str(t).upper() for t in loader()}
            missing = expected - loaded
            assert not missing, f"{name} is missing delisted tickers from CSV: {sorted(missing)}"

    def test_js_all_tests_runs_sequentially_under_parallel_make(self) -> None:
        """Keep _js-all-tests sequential in its recipe so make -j2 runs one Jest at a time."""
        content = get_makefile_content()
        match = re.search(
            r"^_js-all-tests:\s*\n((?:\t.*\n)+)",
            content,
            re.MULTILINE,
        )
        assert match is not None, "Makefile missing _js-all-tests target with empty prerequisites"
        recipe = match.group(1)
        assert (
            "js-test" in recipe and "&&" in recipe and "test-tz" in recipe
        ), "_js-all-tests must run js-test && test-tz sequentially inside the recipe"

    def test_workflows_cache_dependency_installs(self) -> None:
        """Every workflow running pip/npm install must enable setup-python/setup-node caching."""
        workflows_dir = Path(".github/workflows")
        if not workflows_dir.is_dir():
            pytest.skip("workflows directory not found")

        for wf in sorted(workflows_dir.glob("*.yml")):
            text = wf.read_text(encoding="utf-8")
            if re.search(r"pip install[^\n]*-r\s+requirements", text):
                assert re.search(
                    r"cache:\s*['\"]?pip['\"]?", text
                ), f"{wf.name} installs requirements* without setup-python cache: 'pip'"
            if "npm ci" in text:
                assert re.search(
                    r"cache:\s*['\"]?npm['\"]?", text
                ), f"{wf.name} runs npm ci without setup-node cache: 'npm'"

    def test_screener_sync_installs_httpx_import_dependency(self) -> None:
        """The screener imports SEC-backed config modules that require httpx."""
        workflow = Path(".github/workflows/screener-sync.yml")
        content = workflow.read_text(encoding="utf-8")
        match = re.search(
            r"^\s*run:\s*pip install\b([^\n]*)",
            content,
            re.MULTILINE,
        )
        assert match is not None, "Screener sync must declare its pip dependencies"
        assert re.search(r"\bhttpx\b", match.group(1)), (
            "Screener sync imports sync_configs, which imports SecDownloader; "
            "install httpx before running the screener"
        )

    def test_pages_installs_valuation_import_dependencies(self) -> None:
        """The Pages readiness check imports valuation consensus and SEC downloader dependencies."""
        workflow = Path(".github/workflows/pages.yml")
        content = workflow.read_text(encoding="utf-8")
        valuation_job = content.split("    deploy:", 1)[0]
        match = re.search(
            r"^\s*run:\s*pip install\b([^\n]*)",
            valuation_job,
            re.MULTILINE,
        )
        assert match is not None, "Pages valuation must declare its pip dependencies"
        for package in ("requests", "beautifulsoup4", "httpx"):
            assert re.search(
                rf"\b{package}\b", match.group(1)
            ), f"Pages valuation imports {package} through valuation_snapshot"

    def test_non_ci_workflows_do_not_duplicate_npm_test(self) -> None:
        """Auxiliary workflows must not duplicate the full Jest suite already run in CI."""
        workflows_dir = Path(".github/workflows")
        if not workflows_dir.is_dir():
            pytest.skip("workflows directory not found")

        allowed = {"ci.yml", "mutation-testing.yml"}
        for wf in sorted(workflows_dir.glob("*.yml")):
            if wf.name in allowed:
                continue
            text = wf.read_text(encoding="utf-8")
            assert not re.search(
                r"\bnpm test\b", text
            ), f"{wf.name} duplicates `npm test` outside CI/diff-coverage"

    def test_workflows_no_env_context_in_job_level_if(self) -> None:
        """GitHub Actions rejects env.* inside jobs.<id>.if (only valid in steps)."""
        workflows_dir = Path(".github/workflows")
        if not workflows_dir.is_dir():
            pytest.skip("workflows directory not found")

        for wf in sorted(workflows_dir.glob("*.yml")):
            bad = _find_job_level_env_ifs(wf.read_text(encoding="utf-8"))
            assert (
                not bad
            ), f"{wf.name} uses disallowed `env.` context in job-level `if:`: " + ", ".join(
                f"L{ln}: {line}" for ln, line in bad
            )

    def test_job_level_env_if_scanner_catches_invalid_expression(self) -> None:
        """Verify job-level env if scanner rejects job-level env.* and allows step-level."""
        sample = (
            "name: Test\n"
            "jobs:\n"
            "    build:\n"
            "        if: ${{ env.FOO == 'true' }}\n"
            "        runs-on: ubuntu-latest\n"
            "        steps:\n"
            "            - if: ${{ env.FOO == 'true' }}\n"
            "              run: echo ok\n"
        )
        assert _find_job_level_env_ifs(sample) == [(4, "if: ${{ env.FOO == 'true' }}")]


_DIST_IMPORT_MAP: dict[str, set[str]] = {
    "pillow": {"PIL"},
    "beautifulsoup4": {"bs4"},
    "edgartools": {"edgar"},
    "pandas": {"pandas", "numpy"},
    "pyyaml": {"yaml"},
    "pytest-mock": {"pytest_mock"},
    "pytest-cov": {"pytest_cov"},
}

_OPTIONAL_LOCAL_IMPORTS: set[str] = set()


def _load_declared_python_imports(req_files: list[Path]) -> set[str]:
    imports = set(_OPTIONAL_LOCAL_IMPORTS)
    for req_path in req_files:
        for raw_line in req_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            pkg_raw = re.split(r"[;\[<>=!~ ]", line, maxsplit=1)[0].strip()
            if not pkg_raw:
                continue
            norm = re.sub(r"[-_.]+", "-", pkg_raw).lower()
            imports.add(norm.replace("-", "_"))
            imports.update(_DIST_IMPORT_MAP.get(norm, ()))
    return imports


def _collect_local_python_modules() -> set[str]:
    local = {"scripts", "tests", "bin"}
    scripts_dir = Path("scripts")
    if scripts_dir.is_dir():
        for path in scripts_dir.rglob("*.py"):
            local.add(path.stem)
        for path in scripts_dir.rglob("*"):
            if path.is_dir() and not path.name.startswith(("__", ".")):
                local.add(path.name)
    return local


def _top_level_unconditional_imports(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".", 1)[0])
    return modules


def _find_undeclared_imports(
    py_files: list[Path],
    declared: set[str],
    local_modules: set[str],
) -> dict[str, list[str]]:
    allowed = set(sys.stdlib_module_names) | declared | local_modules
    undeclared: dict[str, list[str]] = {}
    for py_path in py_files:
        for mod in _top_level_unconditional_imports(py_path):
            if mod not in allowed:
                undeclared.setdefault(mod, []).append(str(py_path))
    return undeclared


def _find_job_level_env_ifs(text: str) -> list[tuple[int, str]]:
    bad: list[tuple[int, str]] = []
    in_jobs = False
    job_indent: int | None = None
    steps_indent: int | None = None

    for lineno, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        if indent == 0:
            in_jobs = stripped == "jobs:"
            job_indent = None
            steps_indent = None
            continue
        if not in_jobs:
            continue
        if job_indent is None or indent <= job_indent:
            job_indent = indent
            steps_indent = None
            continue
        if steps_indent is not None and indent <= steps_indent:
            steps_indent = None
        if steps_indent is None and stripped.startswith("steps:"):
            steps_indent = indent
            continue
        if steps_indent is None and re.match(r"if:\s*.*\benv\.", stripped):
            bad.append((lineno, stripped))

    return bad


def test_toolchain_version_pins_match_ci() -> None:
    """Verify .python-version and .nvmrc match CI PYTHON_VERSION and NODE_VERSION."""
    ci_text = get_ci_workflow_content()
    py_match = re.search(r"PYTHON_VERSION:\s*['\"]?([0-9.]+)['\"]?", ci_text)
    node_match = re.search(r"NODE_VERSION:\s*['\"]?([0-9.]+)['\"]?", ci_text)
    assert py_match is not None, "CI workflow missing PYTHON_VERSION"
    assert node_match is not None, "CI workflow missing NODE_VERSION"

    py_pin = Path(".python-version")
    nvmrc = Path(".nvmrc")
    assert py_pin.is_file(), ".python-version missing"
    assert nvmrc.is_file(), ".nvmrc missing"
    assert py_pin.read_text(encoding="utf-8").strip() == py_match.group(1)
    assert nvmrc.read_text(encoding="utf-8").strip() == node_match.group(1)


def _first_scripts_import_line(tree: ast.Module) -> int | None:
    """Return line number of first top-level `import scripts...` / `from scripts...`, if any."""
    for node in tree.body:
        if isinstance(node, ast.Import) and any(
            alias.name == "scripts" or alias.name.startswith("scripts.") for alias in node.names
        ):
            return node.lineno
        if (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module is not None
            and (node.module == "scripts" or node.module.startswith("scripts."))
        ):
            return node.lineno
    return None


def _first_sys_path_line(tree: ast.Module) -> int | None:
    """Return line number of first top-level statement referencing `sys.path`."""
    for node in tree.body:
        for child in ast.walk(node):
            if (
                isinstance(child, ast.Attribute)
                and child.attr == "path"
                and isinstance(child.value, ast.Name)
                and child.value.id == "sys"
            ):
                return node.lineno
    return None


def test_twrr_steps_resolve_scripts_imports() -> None:
    """TWRR_STEPS run via `python <script>`; top-level `scripts.*` imports need `sys.path` first."""
    mk = get_makefile_content()
    match = re.search(r"TWRR_STEPS\s*:=\s*(.*?)\n\n", mk, re.DOTALL)
    assert match is not None, "TWRR_STEPS not found in Makefile"

    steps = [
        line.strip().rstrip("\\").strip() for line in match.group(1).splitlines() if line.strip()
    ]
    assert steps, "TWRR_STEPS is empty"

    for step in steps:
        path = Path(step)
        assert path.is_file(), f"TWRR_STEPS entry missing: {step}"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imp_line = _first_scripts_import_line(tree)
        if imp_line is None:
            continue
        sys_line = _first_sys_path_line(tree)
        assert sys_line is not None and sys_line < imp_line, (
            f"{step}:{imp_line} imports `scripts.*` without adding repo root to `sys.path` "
            f"beforehand; `make twrr-refresh` invokes `$(PYTHON_BIN) {step}` directly."
        )


@pytest.mark.parametrize(
    "script",
    [
        "scripts/data/update_vt_hhi.py",
        "scripts/data/update_vt_marketcap.py",
        "scripts/data/update_vt_sectors.py",
        "scripts/data/fetch_etf_country_allocations.py",
        "scripts/figures/generate_pe_data.py",
        "scripts/figures/generate_geography_data.py",
        "scripts/figures/generate_yield_data.py",
        "scripts/figures/generate_deploy_figures.py",
        "scripts/figures/validate_frontend_figures.py",
    ],
)
def test_direct_pipeline_imports(script, monkeypatch):
    """Load workflow scripts without pytest's repo path or running live-data main functions."""
    root = Path.cwd()
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p).resolve() != root])
    module = runpy.run_path(script)
    assert str(root) in sys.path
    if "PROJECT_ROOT" in module:
        assert module["PROJECT_ROOT"] == root
