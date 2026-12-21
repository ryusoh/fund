---
paths:
    - 'scripts/**'
    - 'tests/python/**'
    - 'bin/**'
    - 'schemas/**'
    - 'pyproject.toml'
    - 'mypy.ini'
---

# Python & Pipeline Rules

- **Scoped checks:** `make check-py FILES="<paths>"` runs black + ruff + mypy + pre-commit mypy + xenon + bandit. `make test-py FILE=<path> [COV=scripts/<path>.py]` runs single-process pytest with macOS OpenMP/BLAS caps.
- **Avoid dotted `--cov=scripts.<mod>`:** It triggers `coverage`'s `sys_modules_saved()` unload of C extensions imported at module load, causing NumPy reload errors and GC segfaults.
- **Venv in worktrees:** `venv/bin/python` and Python tools (`ruff`, `black`, `mypy`, `pytest`, `diff-cover`) live in `venv/bin/` (system `python3` lacks `pandas`/`yfinance`). Linked worktrees have no local `venv/`; `make` resolves the main checkout's, or use `$(git rev-parse --path-format=absolute --git-common-dir | sed 's|/.git$||')/venv/bin/<tool>`.
- **Pre-commit `mirrors-mypy`:** Whole-tree mypy runs without `numpy`/`pandas` stubs. Annotate arrays as `np.ndarray` rather than `NDArray[...]` and wrap pandas boolean/Series returns (e.g. `bool(...)`) so `no-any-return` stays green.
- **Data & schemas:** `data/` is pipeline output — regenerate via `bin/update-all` or `make twrr-refresh`, never hand-edit. `make schema-check` validates `data/**/*.json` against `schemas/*.schema.json` and checks `js/types/data-contracts.d.ts` freshness (`make schema-types` regenerates it — never hand-edit). `make twrr-validate` validates TWRR figures.
- **Pipeline & Anki commands:** `make screen` / `make screen-refresh` (updates `data/analysis/anki_competence.json` + `data/analysis/screener_public.json` in one pass) / `make screen-public`, `make anki-diag`, `make prune-sync-caches`. Keep local Anki caches/aliases under gitignored `.agents/state/`; never transcribe private R2 data (`~/dev/anki/data/cloudflare/`) into git-tracked files.
- **Mutation testing (manual only):** `make mutate-py SCOPE='scripts.utils.security_utils.*'`.
- **Live-data test isolation:** Keep unit-test fixtures self-contained (never load live `data/analysis/<SYM>.json` as partial fixture bases). Live-data gates must discover tickers dynamically from `index.json`/globs and assert invariants, not hardcoded symbols or warning names.
