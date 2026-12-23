# anki

JS + Python Anki addons; no `.pre-commit-config.yaml`. CI
gate: `make precommit SKIP=1` (`fmt-check lint typecheck-js quality-py check
sync-check docs-check thinking-check bot-pr-check`, with `lint` including `design-check`);
`precommit-fix` with `YOLO=1`/`MSG=` runs `git add -A`. Aliases via
`package.json` `imports` (`#js/*`, `#ui/*`). Addon dirs are real Python
packages (`__init__.py` present — import-linter works). Has a generated
`data/` dir (`data/anki/`) and Conventional Commits. Jest runs only under
`review_heatmap/tests/`; scoped Python tests run from repo root (`conftest.py`
mocks `aqt`/`anki`) via `make test-py SUITE=<addon>/tests` or
`make test-addon ADDON=<dir>`; `xenon --max-average A` (`complexity-py`) scans
all of `$(PY_ALL)` excluding vendored dirs. Doc gates:
`tools/test_doc_tool_references.py` checks `tools/*` and `bin/*` citations in
`AGENTS.md`/skills; `tests/test_docs_liquid_guard.py` blocks bare `{{` in
tracked Pages-visible markdown (`git ls-files "*.md"`, so check untracked
`.md` files directly before staging); `tests/test_docs_index.py` requires
every `docs/*.md` to be linked in `docs/README.md`; `make docs-check`
(`tools/doc_structure.py`, in `VERIFY_GATE`) covers structure, naming,
links, and the same index, with `REQUIRE_INDEX = True`. Tests under
`tools/` use flat imports (`import doc_structure`, never
`from tools import doc_structure` — mypy maps the same file twice under
different module names). Durable guidance:
`AGENTS.md`, `lint-and-quality.md` and `gotchas.md` under Anki’s docs directory.
`tools/test_mobile_invariants.py` guards `viewport-fit=cover` across
`index.html`, `graph/index.html`, and `terminal/index.html` plus
`JetBrainsMono-Regular.woff2` preload on `terminal/index.html` (`index.html`
omits preload; `graph/` uses `JetBrainsMono-Medium.ttf`).
`tools/gate_guard.py` implements `snapshot`/`check` only (no `record`
subcommand or `gate_telemetry.jsonl`). No `bin/` or `scripts/` directories.
