---
name: sibling-repo-sync
description: Propagate a tooling/gate improvement from this repo to the sibling repos (ryusoh.github.io, anki, networking) — adapt, don't copy
argument-hint: "[what to sync, e.g. 'the complexity gate' or 'depcheck']"
---

Propagate an improvement from `~/dev/fund` to the sibling repos (verify
against each repo's current `AGENTS.md` and `Makefile`, as details drift).

## Shared sibling traits vs. fund-only quirks

- **All three siblings** generate `.claude/{commands,rules,settings.json}`
  from `.agents/` via `tools/sync_commands.py` (no `.claude/agents/` in any
  sibling today) with a naive `content.split("---", 2)` parser for skills — omit
  `---` horizontal rules in skill bodies (anki also expects single-line
  `description`/`argument-hint` frontmatter). All four repos enforce
  `AGENTS.md <= 10,000` bytes in their doc-tool reference tests (fund:
  `<= 20,000` bytes) AND run `validate_harness` (`tools/validate_harness.py` in
  siblings; `scripts/agents/validate_harness.py` in fund) inside
  `make sync-check` to enforce a combined `AGENTS.md` + `.agents/rules/*.md`
  cap of `16,384` bytes, skill frontmatter/`{{args}}`, script/module refs, and
  optional `.agents/hooks.json` schema.
- **Fund-only (absent in all siblings):** `.husky/pre-push`
  fast-forward/deletion guard, `.github/workflows/commit-lint.yml` +
  `scripts/agents/check_commit_message.py` (keep commit-title guidance generic
  per target `AGENTS.md`). Jules routines and `bot-pr-rescue` are retired
  across all four repos.
- **Lint targets must never include gitignored cache dirs** (`.agents/state/`
  holds sibling-repo sync copies; a gate that globs them lints another repo's
  files). Current protections: fund — `.markdownlint-cli2.jsonc` with
  `gitignore: true` (CLI2 does not read `.markdownlintignore`), plus
  `.agents/state/**` in `eslint.config.cjs`/`.stylelintignore`; ryusoh.github.io
  — CLI-glob `"#.agents/state/**"`, same eslint ignore, `.agents/state/` in
  `.prettierignore`; anki — all md tools take `git ls-files` lists and prettier
  runs with `--ignore-path .gitignore`; networking — no md linter, but
  `.prettierignore` lists caches without `.agents/` (no state dir today).
  When adding a gate to any repo, prefer gitignore-aware targeting or an
  explicit ignore entry for `.agents/state/`. Staging dirs themselves
  (`sibling-sync`, `sibling-consolidate-sync`) must be deleted when a run
  finishes; fund's `make prune-sync-caches` prunes stale ones across all four
  checkouts.
- This skill exists in all four repos with perspective flipped to the home
  repo; sync improvements to this skill back to the other three copies.
- **`research-visuals` (all 4 repos):** IEEE-default HTML/SVG renderer lives
  solely at `~/dev/fund/scripts/render_research_visual.mjs` (no `playwright`
  devDep in any sibling); all three siblings call it locally for interactive
  doc figures.

## Sibling repo profiles

- **`~/dev/ryusoh.github.io`** — JS-only static site (plain `<script>`, no ES
  modules, no Python data pipeline); Python tooling lives under
  `tools/sync_commands.py` + `tools/__tests__/` (pytest via
  `/Users/lz/dev/.venv`, wired into a pre-push hook `pytest -q || [ $? -eq 5 ]`,
  unwired in Makefile; mypy requires `--explicit-package-bases` on `tools/`
  because `tools/` lacks `__init__.py` and collides with legacy
  `scripts/sync_commands.py` — note `.agents/hooks.json` still calls that
  legacy path; no `pyproject.toml` or black hook, so `ruff format` defaults to
  88-col). Default branch:
  **`master`**. CI gate: `make precommit-fix` (runs `.pre-commit-config.yaml`
  hooks with `--hook-stage manual` while CI runs the default `pre-commit` stage,
  so local hooks need `stages: [pre-commit, manual]`; also runs `sync-check`,
  `bot-pr-check`, Jest+coverage, and `git add -u` — use `make gate`, which
  includes `design-check`, `sync-pages-check`, and `thinking-check`, while
  iterating or with dirty trees; `.pre-commit-config.yaml` includes
  `design-md-lint` for `DESIGN.md`). `lint-js` uses `--max-warnings=0`;
  prettier runs via `./scripts/run-npx.sh prettier` (under `npm@12`,
  `git commit` from an agent PTY needs `< /dev/null` so the `prettier@3.8.1`
  hook does not stall on open stdin). `tests/js/doc-tool-references.test.js`
  verifies bare `scripts/`/`tools/`/`bin/` paths in `AGENTS.md` and skills, so
  prefix cross-repo paths with `~/dev/<repo>/`. `package-lock.json` is
  authoritative (`pnpm-lock.yaml` drifts out-of-band). `make docs-check`
  (`tools/doc_structure.py`, wired into `lint`) audits the two-tier docs
  layout, kebab-case names, and repo-local Markdown links; after editing
  `.agents/skills/`, regenerate `.claude/commands/` with the repo's own
  `python3 tools/sync_commands.py` — hand-copied or cross-repo-staged
  generated files drift (its formatter canonicalizes them, and `sync-check`
  fails on the difference). Its `ship` skill is a
  single `master` flow (`make check` + `make test`, asks before push). No
  screenshot/smoke/serve targets. `tools/__tests__/test_mobile_invariants.py`
  guards `viewport-fit=cover` and `/assets/fonts/syne-latin.woff2` preload
  across `index.html`, `about/index.html`,
  `scripts/templates/portfolio-shell.html`, and `p1`–`p6/index.html` (generated
  via `make sync-pages`).
- **`~/dev/anki`** — JS + Python Anki addons; no `.pre-commit-config.yaml`. CI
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
  `AGENTS.md`, `docs/lint-and-quality.md`, `docs/gotchas.md`.
  `tools/test_mobile_invariants.py` guards `viewport-fit=cover` across
  `index.html`, `graph/index.html`, and `terminal/index.html` plus
  `JetBrainsMono-Regular.woff2` preload on `terminal/index.html` (`index.html`
  omits preload; `graph/` uses `JetBrainsMono-Medium.ttf`).
  `tools/gate_guard.py` implements `snapshot`/`check` only (no `record`
  subcommand or `gate_telemetry.jsonl`). No `bin/` or `scripts/` directories.
- **`~/dev/networking`** — JS + Python; no `.pre-commit-config.yaml`. CI gate:
  `make precommit` (on macOS: `make precommit-docker`, because raw-socket
  tests fail on host; host `make test-py`/`lint`/`thinking-check` need
  `PY=/Users/lz/dev/.venv/bin/python3` when system `python3` lacks
  `pytest`/`xenon`; on host `make fmt-check` runs `prettier --check .` and
  trips on `.mypy_cache/` once mypy has run, so invoke
  `lint thinking-check bot-pr-check type test test-py sync-check` directly when
  skipping Docker). `precommit-docker` exits 0 amid noisy logs — judge by
  exit code; the image build reuses cached apt/pip/npm layers (it no longer
  copies the source tree — the run bind-mounts it over /app), so only
  dependency-manifest changes pay a multi-minute rebuild, and the gate run
  itself takes a few minutes. `Dockerfile.precommit` installs
  `requirements-dev.txt` + `npm ci`. `AGENTS.md` #6 restricts unrequested
  dep/config edits (#5 pins jest v29); covers `adblock/` (no `gov_bypass/`).
  No stylelint or `markdownlint-cli2` (Prettier via `make fmt-check` covers
  CSS/MD; unanchored `research/` in `.prettierignore` also ignores
  `.agents/skills/research/`). `tools/__tests__/test_doc_tool_references.py`
  validates cited `tools/*.py`/`bin/*` paths and `test_docs_naming.py` enforces
  kebab-case `docs/*.md`; `make docs-check` (`tools/doc_structure.py`, wired
  into `lint`) audits structure, naming, and links across living docs, with
  root `research/` courseware Markdown excluded from the link contract.
  `ci.yml` already rejects empty PRs. `ship` uses
  `<primary-branch>`/`<branch_name>` placeholders and asks before push.
  Generated outputs: `coverage/`, `adblock/dist/`, `nas_proxy/out/`,
  `.claude/commands/`, command logs. No `.agents/hooks.json` (hooks live in
  `.agents/settings.json`), `xenon` excludes `tools/`, and `tools/` lacks
  `__init__.py` (`mypy --explicit-package-bases` required). No HTML entrypoints,
  no `visual-ui.md`, and single-agent `research-agent` (local courseware
  search).

## Process

Delegate one subagent per sibling repo to research, edit, and run scoped fast
checks in parallel, **but serialize `npm install` / uncached `npx` calls
(shared `~/.npm` cache lock) and the final full-repo CI-parity gate (one repo
at a time) to avoid cache-lock hangs and CPU oversubscription on the shared
host**. When installing npm devDependencies, pass `--prefer-offline --no-audit
--no-fund` with a bounded timeout. Brief each with:

1. **Reference implementation:** concrete files in `~/dev/fund` carrying the
   pattern (config, Makefile target, hook, doc).
2. **Adapt to the target:** measure rules/ceilings against the target's own
   structure and `AGENTS.md` — drop decorative rules that match nothing it
   cares about, and enable checks that fit (e.g. `no-cross-page-imports`
   dropped where no `js/pages/` exists; Python import-linter enabled in `anki`
   where real packages exist).
3. **Wire into the real CI gate:** read `.github/workflows`, `Makefile`, and
   `.pre-commit-config.yaml` first so the check runs in the actual CI path.
4. **Baselines and ratchets:** for legacy violations, pair error severity with
   a shrink-only baseline (ESLint bulk suppressions model); zero violations
   ships baseline-free.
5. **Probe protocol:** append a violating probe to a tracked file → confirm
   gate fails → `git restore` → confirm gate passes and `git status` is clean
   (let restore errors surface rather than masking with `|| true`).
6. **Dependency-cruiser alias proof:** wire aliases via a webpack-config stub
   (avoids TS v7's `missing-typescript-transpiler` warning on
   `options.tsConfig`; `enhancedResolveOptions` rejects alias keys). Prove
   resolution by comparing `"N modules, M dependencies"` with and without
   aliases — identical dependency counts and no inflated external-node count.
   Skip stubs when a repo has no aliases.
7. **Python import-linter:** `grimp` lacks PEP 420 namespace-package support,
   so check `__init__.py` and edge visibility first; if invisible, document
   the skip with measurements and unblock criteria. Invoke via the click entry
   point (`python -m importlinter.cli` silently no-ops) and gitignore/delete
   `.grimp_cache/`.
8. **Finish per repo:** iterate with scoped checks, then run the full
   CI-parity gate once at the end sequentially across repos after parallel
   scoped edits finish (for docs-only changes in `networking`, decide whether the
   10-min container run is warranted first). Format new config files, update the repo's `AGENTS.md` and gate docs, leave changes
   uncommitted, and report: violation counts, resolution proof, files changed,
   probe exit codes, gate result, and evidenced skip decisions.

## After the sync & resilience

- Update the sibling profiles above with any newly discovered drift; keep
  repo-specific docs inside each sibling repo.
- Because each subagent is isolated to its own repo, if a provider error kills
  parallel workers mid-flight, resume each failed worker to audit `git status`
  / `git log` and continue. Any parallel work touching `~/dev/fund` follows
  AGENTS.md "Shared checkout".
