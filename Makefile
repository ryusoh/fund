VENV_PYTHON := venv/bin/python

# Linked git worktrees have no local venv/ — resolve the main checkout's venv
# via the repo's common .git dir.
ifeq ($(wildcard $(VENV_PYTHON)),)
GIT_COMMON_DIR := $(shell git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
ifneq ($(GIT_COMMON_DIR),)
VENV_PYTHON := $(patsubst %/.git,%,$(GIT_COMMON_DIR))/venv/bin/python
endif
endif

# If a venv exists, use it; otherwise, fall back to system python3
ifeq ($(wildcard $(VENV_PYTHON)),)
	PY := python3
else
	PY := $(VENV_PYTHON)
endif
PIP := $(PY) -m pip

.PHONY: help install-dev hooks precommit precommit-fix perms check-perms lint depcheck design-check docs-check schema-types schema-check fmt fmt-check lint-fix markdownlint-fix type sec test test-js test-py check-js check-py check-md test-tz verify sync-check thinking-check bot-pr-check js-lint js-test _js-all-tests vendor-fetch vendor-verify vendor-clean verify-calendar-build serve screenshot smoke analysis-layout-check chart-crosshair-check chart-mobile-check chart-data-fixtures ensure-playwright fund fix check completion update-hooks twrr-refresh twrr-validate reconcile-holdings deploy-worker ci-parity mutate-js mutate-py mutate-ratchet-update images belief-gap parameter-proposals parameter-proposals-review portfolio-kelly factor-attribution risk-alerts calibration-report verify-thesis lessons price-shocks passed-tickers xbrl-fundamentals insider-activity audit-gates triage-brief decision-attribution provenance screen screen-market screen-public screen-refresh anki-diag prune-sync-caches _fmt-black _fmt-prettier _lintfix-eslint _lintfix-stylelint _lintfix-markdown _lintfix-ruff _pytest

PYTHON_BIN := $(PY)
NODE_BIN = $(if $(wildcard ./node_modules/.bin/$(1)),./node_modules/.bin/$(1),npx --yes $(1))
PRETTIER_CACHE := --cache --cache-location node_modules/.cache/prettiercache
STYLELINT_CACHE := --cache --cache-location node_modules/.cache/stylelintcache
ESLINT_CACHE := --cache --cache-location node_modules/.cache/eslintcache
# Local suites share the host with pytest and the verification hooks.
LOCAL_JEST_WORKERS := $(or $(JEST_WORKERS),34%)
JEST_WORKERS ?= 50%
TWRR_STEPS := scripts/twrr/step01_load_transactions.py \
		 scripts/twrr/step02_apply_splits.py \
		 scripts/twrr/step03_fetch_prices.py \
		 scripts/twrr/step04_compute_holdings.py \
	 scripts/data/fetch_ticker_metadata.py \
	 scripts/data/fetch_market_caps.py \
	 scripts/figures/generate_composition_data.py \
	 scripts/figures/generate_geography_data.py \
	 scripts/figures/generate_marketcap_from_composition.py \
	 scripts/figures/generate_pe_data.py \
	 scripts/twrr/step05_cashflows.py \
	 scripts/twrr/step06_compute_twrr.py \
	 scripts/data/fetch_rf_rates.py \
	 scripts/ratios/calculate_ratios.py \
	 scripts/pnl/update_daily_pnl.py \
	 scripts/twrr/step07_plot_twrr.py

ifeq ($(TWRR_OFFLINE),1)
# Replay the existing transaction, split, price, FX and fundamentals checkpoints.
TWRR_STEPS := $(filter-out scripts/data/% scripts/twrr/step01% scripts/twrr/step02% scripts/twrr/step03%,$(TWRR_STEPS))
endif

PRETTIER_FILE_LIST = $(shell git ls-files --cached --others --exclude-standard '*.js' '*.jsx' '*.ts' '*.tsx' '*.mjs' '*.cjs' '*.css' '*.json' '*.md' '*.html' '*.yml' '*.yaml' \
	':!assets/**' ':!js/vendor/**' ':!data/**' ':!.claude/**' \
	':!package-lock.json' ':!pnpm-lock.yaml' ':!eslint-suppressions.json' \
	':!docs/research/cursor-performance.md' ':!**/*.min.js' ':!ai/status/**' 2>/dev/null | while read -r file; do if [ -f "$$file" ]; then printf '%s ' "$$file"; fi; done)

# Cross-repo sync-cache janitor: local checkouts whose .agents/state may hold
# sibling-repo staging copies (all gitignored, regenerable).
SYNC_CACHE_ROOTS ?= $(HOME)/dev/fund $(HOME)/dev/anki $(HOME)/dev/networking $(HOME)/dev/ryusoh.github.io

help:
	@echo "Targets:"
	@echo "  agent-preflight Check publication target and TCP. Add BROWSER=1 for Chromium and fixtures"
	@echo "  install-dev   Install Python and Node dev deps"
	@echo "  hooks         Install pre-commit git hooks"
	@echo "  precommit-fix Format, lint, run both suites and verify all hooks"
	@echo "  GATE_WAIT_SECONDS=<n>  Limit the full gate lock wait (0 if busy, default unlimited)"
	@echo "  lint          Run ruff and JS/CSS linters"
	@echo "  design-check  Validate DESIGN.md tokens and WCAG contrast"
	@echo "  docs-check    Validate documentation structure, index, and references"
	@echo "  schema-types  Regenerate js/types/data-contracts.d.ts from schemas/*.schema.json"
	@echo "  schema-check  Validate data/*.json against schemas/ and check .d.ts freshness"
	@echo "  lint-fix      Apply ESLint/Stylelint auto-fixes"
	@echo "  fmt           Run black and prettier (write)"
	@echo "  fmt-check     Run Prettier in check mode"
	@echo "  type          Run mypy type checking"
	@echo "  sec           Run bandit security checks"
	@echo "  test          Run Python and JS tests"
	@echo "  test-js       Scoped fast JS test, no coverage (FILE=path/to.test.js)"
	@echo "  test-py       Scoped fast Python test with macOS thread caps (FILE=path [COV=path|mod])"
	@echo "  check-js      Scoped JS eslint --fix, whitelist tsc, and test-type check (FILES='js/... tests/js/...')"
	@echo "  check-py      Scoped Python format, ruff fix, mypy, and bandit (FILES='scripts/... tests/...')"
	@echo "  check-md      Scoped Markdown format, box/LaTeX fix, markdownlint, and docs-check (FILES='docs/...')"
	@echo "  analysis CLIs verify-thesis | lessons | price-shocks | passed-tickers | xbrl-fundamentals | insider-activity | audit-gates | triage-brief | decision-attribution | portfolio-kelly | risk-alerts | factor-attribution | calibration-report | belief-gap | parameter-proposals | parameter-proposals-review | provenance"
	@echo "  test-tz       JS suite under UTC− and UTC+ zones (fires TZ regression tests)"
	@echo "  verify        Lint, type, sec, and tests"
	@echo "  mutate-js     Scoped JS mutation test (MUTATE=path; manual/scheduled only)"
	@echo "  mutate-py     Scoped Python mutation test (SCOPE=filter; manual/scheduled only)"
	@echo "  check         Run fmt-check + lint (quick CI parity)"
	@echo "  fix           Run fmt + lint-fix"
	@echo "  thinking-check Stream-of-consciousness scan (thinking comments, abandoned test bodies)"
	@echo "  bot-pr-check  Fail on empty/placeholder commits, test deletions, stray artifacts, or ratchet violations in bot PR commits"
	@echo "  vendor-*      Manage vendor assets"
	@echo "  serve         Start dev server"
	@echo "  screenshot    Headless PNG of a page (URL=/terminal/) for visual checks"
	@echo "  smoke         Headless load of all pages; fails on pageerrors/console errors"
	@echo "  analysis-layout-check Headless 1280x580 viewport-fit gate for analysis pane"
	@echo "  chart-crosshair-check Headless per-chart crosshair-layer gate (hover repaints only the overlay)"
	@echo "  chart-mobile-check   Headless mobile-swipe gate: every chart must paint when swiped to"
	@echo "  chart-data-fixtures Regenerate the offline chart fixtures the browser gates read"
	@echo "  ensure-playwright Install Playwright Chromium binary for headless gates"
	@echo "  images        Regenerate AVIF/WebP tiers for CSS background JPEGs"
	@echo "  screen        Run market + Anki circle-of-competence screener (local .agents/state/)"
	@echo "  screen-public Regenerate financial-only data/analysis/screener_public.json"
	@echo "  screen-refresh Regenerate anki_competence.json + screener_public.json in one pass"
	@echo "  anki-diag     Run privacy-safe Anki graph & alias diagnostic"
	@echo "  fund          Show CLI help"
	@echo "  deploy-worker Deploy Cloudflare Worker"

install-dev:
	@if [ ! -e .git/HEAD ] && [ -f .git ] && { [ -L venv ] || [ ! -x venv/bin/python ]; }; then echo "Create a private venv before installing dependencies in a linked worktree."; exit 1; fi
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements-dev.txt
	npm ci

hooks:
	@# Install git hooks unless core.hooksPath is managed externally or hooks are already installed
	@if git config --get core.hooksPath >/dev/null 2>&1; then \
		echo "Note: core.hooksPath is set; skipping pre-commit hook installation."; \
	else \
		PC_HOOK=$$(git rev-parse --git-path hooks/pre-commit 2>/dev/null); \
		POST_HOOK=$$(git rev-parse --git-path hooks/post-commit 2>/dev/null); \
		if [ -f "$$PC_HOOK" ] && grep -q 'pre-commit' "$$PC_HOOK" && [ -f "$$POST_HOOK" ] && grep -q 'pre-commit' "$$POST_HOOK"; then \
			true; \
		else \
			$(PY) -m pre_commit install; \
			$(PY) -m pre_commit install --hook-type post-commit; \
		fi; \
	fi

.PHONY: _locked-precommit _locked-precommit-fix _locked-test _locked-verify
precommit:
	@$(PY) -m scripts.agents.gate_guard run $@

precommit-fix:
	@$(PY) -m scripts.agents.gate_guard run $@

.PHONY: financial-mutations
financial-mutations:
	$(PY) tests/financial_mutations.py

test:
	@$(PY) -m scripts.agents.gate_guard run $@

verify:
	@$(PY) -m scripts.agents.gate_guard run $@


HOOK_RUN = $(PY) -m pre_commit run --all-files --show-diff-on-failure --color never
# The full gate already formats Markdown and runs the entire Jest suite.
FULL_GATE_DUPLICATES := jest-related,prettier,md-box-align,md-latex-fix,markdownlint-cli2
.PHONY: _gate-preflight ticker-coverage
ticker-coverage:
	$(PY) -m scripts.analysis.ticker_coverage

_locked-precommit: schema-check ticker-coverage
_gate-preflight: schema-check ticker-coverage thinking-check bot-pr-check sync-check
_locked-precommit _gate-preflight: hooks fmt-check reconcile-holdings docs-check
	@# Run pre-commit only if a config exists
	@if [ -f .pre-commit-config.yaml ]; then \
		$(HOOK_RUN); \
	else \
		echo "No .pre-commit-config.yaml; skipping pre-commit."; \
	fi

# ⚠️ CI PARITY NOTE: This target is called by GitHub Actions CI (.github/workflows/ci.yml)
# Any new checks added here must work in CI (no local-only tools/paths)
# The guard keeps the same lock across both makes and snapshots the fixed tree.
.PHONY: _gate-fix _verify-after-tests _readonly-hooks _ci-verify ci-browser ci-diff-coverage
_gate-fix:
	@# Phase 1: Format (black + prettier touch different file types)
	@$(MAKE) -j2 _fmt-black _fmt-prettier
	@# Phase 2: Lint-fix (eslint, stylelint, markdownlint, ruff — all different file types)
	@$(MAKE) -j4 _lintfix-eslint _lintfix-stylelint _lintfix-markdown _lintfix-ruff

.PHONY: _verify-static
ifeq ($(SHIP_CHECK),1)
_locked-precommit-fix: _verify-static
endif
_locked-precommit-fix:
	@# verify-calendar-build first: confirm cal-heatmap-src/*.ts still compiles
	@# (autonomous agents edit it; the shipped bundle is otherwise only mocked).
	@$(MAKE) verify-calendar-build
	@$(MAKE) financial-mutations
ifeq ($(CI_PARALLEL),1)
	@rm -f coverage/lcov.info scratch/coverage.xml
	@$(MAKE) -j3 _js-all-tests _pytest _ci-verify
else
	@# Run all potential writers before starting readers in this checkout.
	@echo "Deferring read-only hooks to run alongside Jest and pytest."
	@$(MAKE) -j3 _gate-preflight SKIP=$(FULL_GATE_DUPLICATES),gate-readonly
	@$(MAKE) -j3 _js-all-tests _pytest _readonly-hooks JEST_WORKERS=$(LOCAL_JEST_WORKERS)
endif

_readonly-hooks:
	@SKIP= PRE_COMMIT_NO_CONCURRENCY=1 $(HOOK_RUN) gate-readonly

# The committed CI tree is immutable. Keep all hook writes away from live tests.
_ci-verify:
	$(PY) -m scripts.agents.ci_gate

_verify-after-tests:
	@$(MAKE) -j2 _gate-preflight SKIP=$(FULL_GATE_DUPLICATES)

_fmt-black:
	$(PY) -m black .

_fmt-prettier:
	@files="$(strip $(PRETTIER_FILE_LIST))"; \
	if [ -n "$$files" ]; then \
		$(call NODE_BIN,prettier) --write $(PRETTIER_CACHE) --log-level warn --ignore-path .prettierignore $$files; \
	else \
		echo "No Prettier targets"; \
	fi

_lintfix-eslint:
	$(call NODE_BIN,eslint) . --ext .js $(ESLINT_CACHE) --fix || true

_lintfix-stylelint:
	$(call NODE_BIN,stylelint) "**/*.css" $(STYLELINT_CACHE) --fix || true

_lintfix-markdown:
	$(PY) -m scripts.agents.check_md_boxes --fix
	$(PY) -m scripts.agents.check_md_latex --fix
	$(call NODE_BIN,markdownlint-cli2) --fix "**/*.md" "#**/node_modules/**" "#venv/**" "#.qwen/**" "#.claude/**"

_lintfix-ruff:
	$(PY) -m ruff check --fix scripts tests

# Keep the shared gate exclusive. Only the local pytest phase uses the
# host's CPU budget and selected Apple Git. Scoped tests stay serial.
PYTEST_RUNNER = scripts.agents.local_gate
ifeq ($(CI_PARALLEL),1)
_pytest: PYTEST_RUNNER = pytest
_pytest: PYTEST_GATE_ARGS = -n 2 --dist=loadfile --durations=20 --cov-report=xml:scratch/coverage.xml
endif
_pytest:
	OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 $(PY) -m $(PYTEST_RUNNER) --cov=scripts --cov-report=term-missing $(PYTEST_GATE_ARGS)

ci-diff-coverage:
	@test -s coverage/lcov.info && test -s scratch/coverage.xml
	$(PY) $(dir $(firstword $(MAKEFILE_LIST)))scripts/agents/check_coverage_sources.py origin/main
	$(PY) -m diff_cover.diff_cover_tool coverage/lcov.info --compare-branch origin/main --fail-under 90
	$(PY) -m diff_cover.diff_cover_tool scratch/coverage.xml --compare-branch origin/main --fail-under 90

ci-browser:
	@$(MAKE) -j3 -k smoke chart-crosshair-check chart-mobile-check ARGS=--require-data

perms:
	chmod +x bin/fund bin/portfolio bin/holdings bin/update-all

lint: js-lint depcheck design-check docs-check
	$(PY) -m ruff check scripts tests
	@# Complexity ratchet (docs/agents/agentic-quality-gates.md): xenon fails if the
	@# average/worst cyclomatic-complexity rank regresses past these ceilings.
	$(PY) -m xenon --max-average C --max-modules F --max-absolute F scripts tests
	$(call NODE_BIN,stylelint) "**/*.css" $(STYLELINT_CACHE)
	$(call NODE_BIN,markdownlint-cli2) "**/*.md" "#**/node_modules/**" "#venv/**" "#.qwen/**" "#.claude/**"
	$(PY) -m scripts.agents.check_md_boxes
	$(PY) -m scripts.agents.check_md_latex

design-check:
	@# Validate DESIGN.md structure, token references, and WCAG contrast.
	@if [ -x ./node_modules/.bin/designmd ]; then \
		./node_modules/.bin/designmd lint DESIGN.md; \
	else \
		npx --yes @google/design.md lint DESIGN.md; \
	fi

docs-check:
	$(PY) -m scripts.agents.doc_structure check

schema-types:
	$(PY) -m scripts.agents.generate_schema_types

.PHONY: financial-check financial-release
financial-check:
	$(PYTHON_BIN) -m scripts.twrr.financial_release

financial-release:
	$(PYTHON_BIN) -m scripts.twrr.financial_release --write

schema-check:
	@$(MAKE) financial-check
	$(PY) -m scripts.agents.validate_data_schemas
	$(PY) -m scripts.agents.generate_schema_types --check

depcheck:
	@# Dependency-structure gate (docs/agents/agentic-quality-gates.md §3): no cycles,
	@# no cross-page imports, no direct vendor imports. Rules: .dependency-cruiser.cjs
	$(call NODE_BIN,dependency-cruiser) js sw.js worker/src --config .dependency-cruiser.cjs

fmt:
	$(PY) -m black .
	@files="$(strip $(PRETTIER_FILE_LIST))"; \
	if [ -n "$$files" ]; then \
		$(call NODE_BIN,prettier) --write $(PRETTIER_CACHE) --log-level warn --ignore-path .prettierignore $$files; \
	else \
		echo "No Prettier targets"; \
	fi

fmt-check:
	@echo "Checking formatting..."
	@files="$(strip $(PRETTIER_FILE_LIST))"; \
	if [ -n "$$files" ]; then \
		$(call NODE_BIN,prettier) --check $(PRETTIER_CACHE) --log-level warn --ignore-path .prettierignore $$files; \
	else \
		echo "No Prettier targets"; \
	fi

type:
	$(PY) -m mypy --python-version 3.12
	@echo "JS type check (tsc --checkJs on whitelist; blocking — see docs/frontend/js-typing-strategy.md):"
	@if [ -x ./node_modules/typescript5/bin/tsc ]; then ./node_modules/typescript5/bin/tsc -p jsconfig.json; else npx --yes typescript@5.9 -p jsconfig.json; fi
	@echo "JS test type ratchet (jsconfig.test.json):"
	@node scripts/agents/check_js_test_types.js

sec:
	$(PY) -m bandit -r scripts -lll
	@echo "Note: Dependency CVE audits (npm audit + pip-audit) run in .github/workflows/npm-audit.yml"

js-lint:
	@# eslint-suppressions.json baselines the legacy complexity violations
	@# (see eslint.config.cjs); any new one is an error and fails here.
	$(call NODE_BIN,eslint) . --ext .js $(ESLINT_CACHE)

lint-fix:
	$(call NODE_BIN,eslint) . --ext .js $(ESLINT_CACHE) --fix || true
	@# Ensure stylistic plugin availability if needed
	$(call NODE_BIN,stylelint) "**/*.css" $(STYLELINT_CACHE) --fix || true

markdownlint-fix:
	$(PY) -m scripts.agents.check_md_boxes --fix
	$(PY) -m scripts.agents.check_md_latex --fix
	$(call NODE_BIN,markdownlint-cli2) --fix "**/*.md" "#**/node_modules/**" "#venv/**" "#.qwen/**" "#.claude/**"

js-test:
	npm test -- --maxWorkers=$(JEST_WORKERS)

# Scoped, fast JS test for the tight edit→verify loop (skips coverage):
#   make test-js FILE=tests/js/ui/liquidGlassRefraction.test.js
test-js:
	$(call NODE_BIN,jest) $(FILE)

# Run Jest tests related to edited source files (catches indirect static-check tests like chart_feature_parity):
#   make test-js-related FILES="js/transactions/dataLoader.js"
test-js-related:
	@test -n "$(FILES)" || { echo "Usage: make test-js-related FILES='js/...'"; exit 2; }
	$(call NODE_BIN,jest) --findRelatedTests $(FILES) --maxWorkers=$(JEST_WORKERS)

# Scoped, fast Python test with macOS OpenMP/BLAS thread caps.
# Uses directory `--cov=scripts` + `coverage report --include` rather than dotted
# `--cov=scripts.<mod>`: coverage's `source_pkgs` lookup runs inside
# `sys_modules_saved()`, which unloads C extensions imported at module load
# (`numpy`/`pandas`/`pyarrow`/`yfinance`) and causes NumPy reload errors or GC segfaults.
#   make test-py FILE=tests/python/test_factor_attribution.py
#   make test-py FILE=tests/python/test_factor_attribution.py COV=scripts/analysis/factor_attribution.py
test-py:
	@if [ -n "$(COV)" ]; then \
		COV_INC="$(COV)"; \
		case "$$COV_INC" in */*|*.py) ;; *) COV_INC="$$(printf '%s' "$$COV_INC" | tr '.' '/').py" ;; esac; \
		OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 $(PY) -m pytest --cov=scripts --cov-report= $(FILE) && \
		$(PY) -m coverage report -m --include="$$COV_INC"; \
	else \
		OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 $(PY) -m pytest $(FILE); \
	fi

# Scoped fast Python gate (format + ruff fix + mypy + bandit) on explicit paths:
#   make check-py FILES="scripts/analysis/factor_attribution.py tests/python/test_factor_attribution.py"
check-py:
	@test -n "$(FILES)" || { echo "Usage: make check-py FILES='scripts/... tests/...'"; exit 2; }
	$(PY) -m black $(FILES)
	$(PY) -m ruff check --fix $(FILES)
	$(PY) -m mypy --python-version 3.12 $(FILES)
	@if $(PY) -c "import pre_commit" >/dev/null 2>&1; then $(PY) -m pre_commit run mypy --files $(FILES); fi
	$(PY) -m xenon --max-average C --max-modules F --max-absolute F $(FILES)
	$(PY) -m bandit -q -lll $(FILES)

# Scoped fast Markdown gate (prettier + box/LaTeX fix + markdownlint + docs-check):
#   make check-md FILES="docs/fermat-pascal-kelly-system.md"
check-md:
	@test -n "$(FILES)" || { echo "Usage: make check-md FILES='docs/...'"; exit 2; }
	$(call NODE_BIN,prettier) --write --ignore-path .prettierignore $(FILES)
	$(PY) -m scripts.agents.check_md_boxes --fix $(FILES)
	$(PY) -m scripts.agents.check_md_latex --fix $(FILES)
	$(call NODE_BIN,markdownlint-cli2) --fix $(FILES)
	$(MAKE) docs-check

# Scoped fast JS gate (eslint --fix + prettier --write + whitelist tsc + test-type ratchet):
#   make check-js FILES="js/pages/analysis/lab.js tests/js/pages/analysis/lab.test.js"
check-js:
	@test -n "$(FILES)" || { echo "Usage: make check-js FILES='js/... tests/js/...'"; exit 2; }
	$(call NODE_BIN,eslint) --fix --max-warnings=0 $(FILES)
	$(call NODE_BIN,prettier) --write $(PRETTIER_CACHE) --ignore-path .prettierignore $(FILES)
	@$(PY) -c 'import pathlib, subprocess, sys; tsc = "./node_modules/typescript5/bin/tsc"; cmd = [tsc if pathlib.Path(tsc).exists() else "npx", *(["--yes", "typescript@5.9"] if not pathlib.Path(tsc).exists() else []), "-p", "jsconfig.json", "--noEmit"]; raise SystemExit(subprocess.run(cmd).returncode)'
	@node scripts/agents/check_js_test_types.js --files $(FILES)

# JS suite under a UTC− and a UTC+ zone (no coverage). The default suite runs
# TZ=UTC, where timezone regression tests pass trivially; these two runs are
# what actually fire them (docs/testing-notes.md § Timezone).
test-tz:
	TZ=America/New_York $(call NODE_BIN,jest) --maxWorkers=$(JEST_WORKERS)
	TZ=Asia/Shanghai $(call NODE_BIN,jest) --maxWorkers=$(JEST_WORKERS)

# Run sequentially in the recipe (not prerequisites) so `$(MAKE) -j2` never runs both Jest passes concurrently alongside `_pytest`.
_js-all-tests:
	@$(MAKE) js-test && $(MAKE) test-tz

_locked-test:
	@$(MAKE) -j2 js-test _pytest JEST_WORKERS=$(LOCAL_JEST_WORKERS)

_verify-static:
	@$(MAKE) -j2 lint type sec sync-check thinking-check bot-pr-check

_locked-verify: _verify-static
	@$(MAKE) _locked-test

sync-check:
	@$(PY) scripts/sync_commands.py --check
	@$(PY) -m scripts.agents.validate_harness

# Stream-of-consciousness gate (AGENTS.md non-negotiable #9): deterministic
# scan of all tracked Python/JS/TS/CSS sources for thinking-out-loud comments
# and abandoned test bodies (pass-only pytest functions, empty it()/test()
# callbacks). Whole-codebase, not just tests — unattended agents write both
# languages. Implementation: scripts/agents/check_thinking_comments.py.
thinking-check:
	@echo "🧠 Stream-of-consciousness scan (py/js/ts/css)..."
	@$(PY) scripts/agents/check_thinking_comments.py

# Bot PR hygiene gate (AGENTS.md non-negotiable #10): deterministic scan of
# commits authored by google-labs-jules[bot] in origin/main..HEAD — fails on
# empty commits, zero-content placeholder files, test deletions (bot lanes
# are append-only in tests), stray artifacts, and complexity ratchet violations
# in eslint-suppressions.json. Human commits are skipped. Implementation:
# scripts/agents/check_bot_pr_hygiene.py. Also runs as a dedicated CI step on
# every PR (.github/workflows/ci.yml).
bot-pr-check:
	@$(PY) -m scripts.agents.check_bot_pr_hygiene

# Mutation testing (docs/agents/agentic-quality-gates.md §2) — manual/scheduled only.
# NEVER part of verify/precommit-fix: a full run multiplies test-suite time by
# the mutant count. Always run diff-scoped.
#   make mutate-js MUTATE=js/utils/host.js        (comma-separated globs/files)
#   make mutate-py SCOPE='scripts.utils.security_utils.*'  (mutant-name filters)
MUTATE ?= js/utils/host.js
SCOPE ?= scripts.utils.security_utils.*

mutate-js:
	@# One retry: belt-and-braces against sandbox flakes (the terminal_core
	@# rAF race itself was fixed — docs/agents/agentic-quality-gates.md §2).
	TZ=UTC npx --yes stryker run --mutate $(MUTATE) || TZ=UTC npx --yes stryker run --mutate $(MUTATE)
	$(PY) scripts/agents/check_mutation_ratchet.py stryker --score-file reports/mutation/mutation.json

mutate-py:
	$(PY) -m mutmut run $(SCOPE)
	$(PY) -m mutmut export-cicd-stats
	$(PY) scripts/agents/check_mutation_ratchet.py mutmut --score-file mutants/mutmut-cicd-stats.json

# Ratchet the floors in mutation-ratchet.json UP to the last measured scores
# (never lowers them). Run after reviewing a scheduled-run report.
mutate-ratchet-update:
	-$(PY) scripts/agents/check_mutation_ratchet.py stryker --score-file reports/mutation/mutation.json --update
	-$(PY) scripts/agents/check_mutation_ratchet.py mutmut --score-file mutants/mutmut-cicd-stats.json --update

check: fmt-check lint

fix: fmt lint-fix

check-perms:
	@test -x bin/fund
	@test -x bin/portfolio
	@test -x bin/holdings
	@test -x bin/update-all

vendor-fetch:
	npm run vendor:fetch

vendor-verify:
	npm run vendor:verify

vendor-clean:
	npm run vendor:clean

serve:
	python3 scripts/dev/dev_server.py $(or $(PORT),8000)

# Measure deployed-origin latency (DNS/TCP/TLS/TTFB + warm throughput), because
# the local dev server does not gzip or honour Range, so localhost byte/timing
# numbers are wrong for the live site (GitHub Pages gzips JSON/CSV 5-13x).
#   make latency
#   make latency ARGS="--globalping --limit 5"
#   make latency ARGS="--host some-cdn.example.com --path /terminal/"
latency:
	node scripts/diagnostics/probe_latency.mjs $(ARGS)

# Headless screenshot for visual verification (Chromium-only effects render).
# Writes a PNG under screenshots/ and prints its path. Run `make ensure-playwright`
# once after `npm install` to install the Chromium binary.
#   make screenshot URL=/terminal/
#   make screenshot URL=/terminal/ ARGS="--full --wait 1500"
screenshot:
	node scripts/browser/screenshot.mjs $(URL) $(ARGS)

# Headless smoke test: load every page in Chromium and fail on uncaught
# exceptions or non-allowlisted console errors (CSP violations included — they
# surface only as console text while the effect they power silently dies).
# Requires the Chromium binary: run `make ensure-playwright` once.
smoke:
	node --test tests/browser/browser_runtime.test.mjs tests/browser/browser_checkout.test.mjs tests/browser/position_cache.test.mjs tests/browser/financial_replay.test.mjs
	node tests/browser/page_smoke.mjs

# Deterministic analysis-pane viewport-fit gate: drives every function view
# at the minimum desktop viewport (pane at its 320px worst case) and fails if
# any active section overflows the .analysis-stage viewport. Requires the
# Chromium binary: run `make ensure-playwright` once.
analysis-layout-check:
	node tests/browser/check_analysis_pane_layout.mjs

# Headless gate for the terminal chart crosshair layer: opens every `plot <chart>`,
# hovers it, and fails unless the crosshair painted on #runningAmountOverlay, the
# tooltip listed series rows, the chart bitmap stayed byte-identical through the
# hover, and no page errors fired. Glow halos paint on that same overlay, so no
# chart re-renders while idle; `animates` still measures any future exception.
# Requires the Chromium binary: run `make ensure-playwright` once.
#   make chart-crosshair-check
#   make chart-crosshair-check ARGS="--only balance,pe --measure"
chart-crosshair-check:
	node tests/browser/check_chart_crosshair.mjs $(ARGS)

# Headless mobile chart gate: below 768px the terminal is hidden and charts switch
# by touch swipe (js/pages/terminal/mobileControls.js) — a second activation path
# the `plot` gate never exercises. Swipes through all 19 charts at 390x844, then
# through the per-ticker valuation tail (holdings first, watchlist after, Gate 1
# tickers excluded), then checks discrete valuation horizon gestures, long-press
# labels, state preservation, and swipe navigation. Fails if a view paints nothing (or the
# wrong pane is shown / a page error fires). The lazy `performanceSeries` gate
# is the known trap: its five renderers
# draw nothing when the series is empty. Requires the Chromium binary
# (`make ensure-playwright`) and, for the stacked-area charts,
# `make chart-data-fixtures` (missing fixtures SKIP).
#   make chart-mobile-check
#   make chart-mobile-check ARGS="--only performance,beta --measure"
chart-mobile-check:
	node tests/browser/check_chart_mobile.mjs $(ARGS)

# Generate the offline chart fixtures the browser gates need: the composition,
# sectors and marketcap JSON under data/output/figures/ are gitignored pipeline
# artifacts, so a fresh checkout has no data for those charts. Every input here is
# tracked (holdings_daily.parquet, historical_prices.json, ticker_metadata.json,
# fund_sector_allocations.json, fund_marketcap_breakdown.json, market_caps.json),
# so this runs offline in seconds; `make chart-crosshair-check` then covers all 19
# charts instead of skipping the ones without a fixture. Usage:
#   make chart-data-fixtures
chart-data-fixtures:
	@mkdir -p data/output/figures
	$(PYTHON_BIN) scripts/figures/generate_composition_data.py
	$(PYTHON_BIN) scripts/figures/generate_marketcap_from_composition.py

# Install the Playwright Chromium binary required by `make screenshot` and by
# any headless browser measurement (e.g. counting DOM nodes for perf work).
ensure-playwright:
	npx playwright install chromium

# Regenerate the AVIF/WebP tiers served by CSS image-set() for the large
# page-background JPEGs (assets/backgrounds/*.jpg + assets/mobile_bg.jpg).
# Requires the sharp devDependency; scrubs GPS/serial EXIF from the source
# JPEGs when exiftool is installed. Re-run after replacing a background.
images:
	node scripts/build/build-images.mjs

.PHONY: agent-preflight
agent-preflight:
	@$(PY) -m scripts.agents.preflight
ifeq ($(BROWSER),1)
	@node scripts/browser/preflight.mjs
endif

# Confirm js/ui/cal-heatmap-src/*.ts still compiles (esbuild bundle succeeds).
# Builds to a throwaway temp file so the committed bundle is never touched or
# diffed — source↔bundle drift (stale or intentional) is intentionally tolerated;
# the smoke test (tests/js/pages/calendar/calHeatmapSmoke.test.js) verifies the
# *committed* bundle still paints. Catches a broken .ts before anyone rebuilds.
verify-calendar-build:
	@echo "Verifying cal-heatmap-src compiles..."
	@out=$$(mktemp "$${TMPDIR:-/tmp}/calheatmap.XXXXXXXX") || exit 1; \
	trap 'rm -f "$$out"' EXIT; \
	CALHEATMAP_OUT="$$out" npm run --silent vendor:build-calendar >/dev/null

fund:
	$(PY) -m scripts.cli --help

completion:
	@echo 'To enable completion in current shell:'
	@echo '  eval "$$((command -v register-python-argcomplete >/dev/null 2>&1 && register-python-argcomplete fund) || python -m argcomplete.register-python-argcomplete fund)"'
	@echo 'Then `source ~/.zshrc` to reload your rc if needed.'

update-hooks:
	$(PY) -m pre_commit autoupdate --repo https://github.com/pre-commit/pre-commit-hooks

ci-parity:
	@echo "Checking CI parity..."
	$(PY) -m pytest tests/python/test_ci_parity.py -v

deploy-worker:
	@echo "Deploying Cloudflare Worker..."
	cd worker && npx --yes wrangler deploy

twrr-refresh:
	@$(PYTHON_BIN) -m scripts.portfolio.pending_trades
	@# Note: Requires yfinance, polygon-api-client, pandas, numpy, matplotlib (see requirements.txt)
	@# API keys needed: ALPACA_API_KEY, ALPACA_API_SECRET, POLYGON_KEY
	@# Runtime: typically 5-10 minutes depending on network fetch latency.
	@mkdir -p data/checkpoints data/output/figures
	@echo 'Running TWRR pipeline...'
	@for step in $(TWRR_STEPS); do \
		echo "Running $$step"; \
		$(PYTHON_BIN) $$step || exit $$?; \
	done
	@$(MAKE) financial-release

twrr-validate: financial-check
	@# Pre-commit data gate: fails when regenerated data violates invariants
	@# (held ticker without recent prices, coverage regression vs HEAD,
	@# historical/real-time seam gap). Run after twrr-refresh, before committing.
	$(PYTHON_BIN) scripts/twrr/step_validate.py
	$(PYTHON_BIN) scripts/figures/validate_frontend_figures.py data/output/figures
	@$(MAKE) reconcile-holdings

reconcile-holdings:
	@# Holdings gate: replay the transaction ledger against the versioned
	@# baseline anchor (data/holdings_baseline.json). Fails on share
	@# mismatches, stale baselines, and exact-position cost drift; labelled
	@# ESTIMATED/INFERRED approximation stays a warning. Offline, ~1s.
	$(PYTHON_BIN) scripts/portfolio/reconcile_holdings.py --summary

belief-gap:
	$(PY) -m scripts.analysis.belief_gap --all

parameter-proposals:
	$(PY) -m scripts.analysis.parameter_proposals --all

parameter-proposals-review:
	$(PY) -m scripts.analysis.parameter_proposals --all --interactive

portfolio-kelly:
	$(PY) -m scripts.analysis.portfolio_kelly

factor-attribution:
	$(PY) -m scripts.analysis.factor_attribution

risk-alerts:
	$(PY) -m scripts.analysis.risk_alerts

calibration-report:
	$(PY) -m scripts.analysis.calibration_report

verify-thesis:
	$(PY) -m scripts.analysis.verify_thesis --all --no-git-diff

lessons:
	$(PY) -m scripts.analysis.investment_lessons

price-shocks:
	$(PY) -m scripts.analysis.price_shocks --all

passed-tickers:
	$(PY) -m scripts.analysis.passed_tickers show

xbrl-fundamentals:
	$(PY) -m scripts.analysis.xbrl_fundamentals --ticker NVDA

insider-activity:
	$(PY) -m scripts.analysis.insider_activity --ticker NVDA

audit-gates:
	$(PY) -m scripts.analysis.audit_gates

triage-brief:
	$(PY) -m scripts.analysis.triage_brief --active-alerts

decision-attribution:
	$(PY) -m scripts.analysis.decision_attribution

provenance:
	$(PY) -m scripts.analysis.provenance show

screen:
	$(PY) -m scripts.analysis.screener --market

screen-market:
	$(PY) -m scripts.analysis.screener --market

screen-public:
	$(PY) -m scripts.analysis.screener --market --no-anki --public-out data/analysis/screener_public.json

anki-competence:
	$(PY) -m scripts.analysis.screener --market --competence-out data/analysis/anki_competence.json

screen-refresh:
	$(PY) -m scripts.analysis.screener --market --competence-out data/analysis/anki_competence.json --public-out data/analysis/screener_public.json

anki-diag:
	$(PY) -m scripts.analysis.anki_screener_seed --diagnose

prune-sync-caches:
	$(PY) -m scripts.agents.prune_sync_caches prune --roots $(SYNC_CACHE_ROOTS)
