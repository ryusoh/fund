# AGENTS.md

Canonical agent guidance for this repo — edit this file; `CLAUDE.md` only
imports it. Subsystem how-tos live in `docs/`. Skills live in `.agents/skills/`
(canonical; `.claude/skills` symlinks to it, `.claude/commands/` is generated
by `scripts/sync_commands.py`, and `make sync-check` catches drift).

## Context

A static vanilla-JS/CSS financial dashboard (no build step; pages load ES
modules via an import map) plus a Python pipeline that generates the JSON/CSV
the frontend reads. You are an interactive agent working with the user in chat;
unattended automation is limited to GitHub Actions workflows (the Jules
routines were retired in November 2026 — `docs/research/jules-retirement-plan.md`). Edit
build files, configs, and dependencies whenever the task calls for it.

## How the user works

- Work on `main` in the shared checkout. The user reviews diffs in VSCode and
  commits accepted work themselves. If your edits vanish from `git status`
  between turns, run `git log --oneline -3` once — a fresh user commit means
  the work was accepted; continue from HEAD.
- Commit or push only when asked. Then: trivial config/doc changes go straight
  to `main`; substantive changes go on a branch off `main` as a PR. Invoking a
  skill that commits as part of its workflow (`/implement-action-items`,
  `/ship`, `/tdd`, `/gh-action-rescue`) or a `/goal` run is that authorization
  for local commits; pushing needs explicit direction or a skill that includes
  it.
- A bare `ok` / `yes` answering your own offer means do it.
- Do well-understood work inline so the user can follow along; use subagents
  for genuinely parallel investigations or context-flooding dumps.
- On multi-step work (action-item sweeps, TDD loops, diagnosis), the progress
  ledger is `git status`, `git log`, and the skill's state file or findings
  doc. Re-read them at each commit boundary and after resumption/compaction
  (each skill's `## Resume protocol` lists what to check).

## Shared checkout

The user, other agents, and background sessions edit this tree concurrently.

- Stage the files you changed by name (`git add <file>`). Uncommitted changes
  elsewhere belong to someone else — leave them in place.
- Discard only your own edits, after `git diff <file>` confirms every hunk is
  yours. Wider resets (`git reset --hard`, `git clean`, `git stash`,
  `git checkout -- .`) and `--no-verify` need the user's OK.
- Run `git branch --show-current` right before every commit — another session
  can switch the branch under you.
- Keep concurrent agents on disjoint file sets; in a conflict, resolve only
  your own files. Commits can land mid-task (the user, or an auto-committer
  sweeping the tree): when a file you did not touch changes, `git log -S <symbol>`
  names the commit that moved it — check that before blaming a hook.
- When `git pull --rebase` cascades into per-commit conflicts after a
  squash-merged PR, the fix is resetting to `origin/main` (with the user's OK) —
  see `docs/operations/git-sync-notes.md`.
- **Keep temporary probes, throwaway harnesses, and A/B edits under `scratch/`
  (gitignored), never in tracked files.** The user and other sessions commit the
  whole tree while you're still measuring, so a tracked stub or `console.log`
  lands in a commit and becomes a regression to unpick.

## Quality bar for every change

1. **The CI gate is `make precommit-fix`** (format + lint + JS/Python tests +
   `.pre-commit-config.yaml` hooks: `eslint --max-warnings=0`, `tsc-js` on the
   committed whitelist, `tsc-js-tests-ratchet` on the jest-side error count,
   `mypy` on
   `scripts/` and `tests/python/`, `xenon`, `dependency-cruiser`).
   `make verify` adds `venv` `mypy` + `tsc`, `bandit`, and `sync-check` without
   running the hooks, so it is no substitute. Open a PR only on a green gate, with
   `git status --porcelain` clean afterwards (commit any reformat). A red gate
   on an unchanged tree stays red — change something before rerunning
   (`python3 -m scripts.agents.gate_guard snapshot`, then `check <hash>`). Run
   full verification gates solo — never batch them in the same turn with heavy
   pipeline scans or concurrent sibling-repo gates on the same host (CPU
   oversubscription multiplies wall time). Keep local test runs low-CPU:
   `pytest` stays single-process (no `pytest-xdist`) and Jest caps workers via
   `JEST_WORKERS ?= 50%`.
2. **One concern, smallest diff,** inside the task's files. For self-chosen
   work (not a user-specified task), run `python3 -m scripts.agents.prior_prs`
   first so you pick something no open or closed PR already covers.
3. **`data/` is pipeline output** — regenerate it; never hand-edit it.
4. **Page-scoped changes stay on their page** (terminal glass must leave
   `position/` and `calendar/` untouched).
5. **Write down only what you ran.** Commands and examples in docs or code
   must have been executed this session (terminal command semantics live in
   `js/transactions/terminal/handlers/help.js`). Claims that a pipeline is
   idempotent or safe to rerun need an actual rerun plus an artifact diff.
6. **Code comments state facts about behaviour** — no thinking-out-loud and
   no abandoned attempts (`make thinking-check` enforces this).
7. **Publish a PR as one commit with a real diff.** Commit once, gate that
   tree, push; on revision, amend and `git push --force-with-lease`. A goal
   the repo already satisfies is a no-op, not a PR. Format only the files you
   touched: repo-wide formatter runs rewrite unrelated files, including
   `eslint-suppressions.json` (the `complexity ≤ 20` ratchet — new JS functions
   must stay ≤ 20; suppressions only shrink via `npx eslint --prune-suppressions`).
8. **Behaviour changes ship a test** that fails before and passes after: CI's
   diff-coverage gate requires 90% of added executable lines covered.
   Refactors, typing, CSS, and docs need none. Only a human can apply the
   `coverage-exempt` label.

## Visual changes

Read `DESIGN.md` before changing UI, CSS, or Canvas styling — it defines the
repo's dark-only palette, typography, Canvas chart grammar, page-scoping boundaries, and glass
conventions. You can't judge rendering, and unit tests can't see colour, layout,
or the Chromium-only liquid-glass lens. For a visual change: green tests, then one
`make screenshot URL=/<page>/` (read the PNG) to confirm it rendered and is
placed, then hand off. `--probe <selector>` prints an element's edges and
dimensions on stderr (read after `--wait`, so it describes the PNG) — that is how
alignment/gutter changes get checked without a throwaway browser probe — and
`--swipe N` drives the mobile carousel before the shot (e.g. `--width 390
--height 844 --swipe 19 --probe "#analysisSection"`). Report
objectively checkable facts (DOM attribute, measured edge, contrast ratio,
passing test) and leave aesthetic or "matches the reference" judgments to the
user. For fidelity-sensitive effects (glass, lighting), have
the user view the live page before you change a default. A PR whose payoff is
visual is a draft marked "visual review required".

## Commits and PRs

- **Conventional Commits**, enforced by `scripts/agents/check_commit_message.py`
  and the `pr-title` check (the squash merge uses the PR title as the commit
  subject): `type(scope): summary` with type ∈ `feat`, `fix`, `refactor`,
  `perf`, `test`, `docs`, `chore`, `build`, `ci`; scope lower-case
  `[a-z0-9._/-]`; full subject ≤ 72 chars, imperative lower-case summary, no emoji. The body
  explains what and why at ~72 columns. Check a subject with
  `printf '%s\n' "<subject>" | python3 -m scripts.agents.check_commit_message --stdin`.
  Examples: `fix(worker): enforce https and exact-hostname CORS validation` ·
  `refactor(data-service): extract helpers to cut computeMonthlyPnl complexity`.
- **PR body:** what & why (1–2 sentences); verification — the exact commands
  and their pasted results; visual — "no visual surface" or "visual — human
  review required (draft)".
- **Workflow-authored commits** use
  `github-actions[bot] <41898282+github-actions[bot]@users.noreply.github.com>`
  as author and committer (`--author=...`, or `commit_author:` in
  `stefanzweifel/git-auto-commit-action`).

## Commands — prefer `make` (matches CI)

| Need                                           | Command                                                                                       |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------- |
| CI gate (fix, then check)                      | `make precommit-fix`                                                                          |
| All checks (lint + types + sec + tests)        | `make verify`                                                                                 |
| Lint (JS + CSS + Python + Markdown)            | `make lint`                                                                                   |
| Auto-fix lint + format                         | `make fix`                                                                                    |
| Full test suite (JS + Python, coverage)        | `make test`                                                                                   |
| Scoped JS test (fast, no coverage)             | `make test-js FILE=<path/to/test>` or `npx jest <path/to/test>`                               |
| Scoped Python test (fast, macOS-safe)          | `make test-py FILE=<path> [COV=scripts/<path>.py]`                                            |
| Scoped Python check (fast)                     | `make check-py FILES="<paths>"` (black + ruff + mypy + pre-commit mypy + xenon + bandit)      |
| JS strict type check                           | `npx tsc -p jsconfig.json`                                                                    |
| Scoped JS / CSS / Markdown check               | `make check-js FILES="<paths>"`, `npx stylelint <path.css>`, `make check-md FILES="<paths>"`  |
| Generated-commands freshness check             | `make sync-check`                                                                             |
| Data-contract & `.d.ts` freshness check        | `make schema-check` (`make schema-types` regenerates `js/types/data-contracts.d.ts`)          |
| Documentation structure and reference audit    | `make docs-check`                                                                             |
| Dependency-structure gate (JS)                 | `make depcheck`                                                                               |
| Validate DESIGN.md tokens & contrast           | `make design-check`                                                                           |
| JS mutation test (scoped, manual only)         | `make mutate-js MUTATE=js/utils/host.js`                                                      |
| Py mutation test (scoped, manual only)         | `make mutate-py SCOPE='scripts.utils.security_utils.*'`                                       |
| Dev server (serves repo root at :8000)         | `make serve`                                                                                  |
| Measure deployed-origin latency/throughput     | `make latency [ARGS="--globalping --limit 5"]` (TLS/TTFB/bytes — not localhost)               |
| Headless screenshot (visual verify)            | `make screenshot URL=/terminal/`                                                              |
| Page smoke (console/CSP errors)                | `make smoke`                                                                                  |
| Analysis pane layout gate (headless)           | `make analysis-layout-check`                                                                  |
| Chart crosshair gate (headless)                | `make chart-crosshair-check` (all 19 charts need `make chart-data-fixtures` first)            |
| Mobile chart gate (headless, swipe path)       | `make chart-mobile-check` (same fixtures/Chromium; asserts every chart paints when swiped to) |
| Install Chromium for headless gates            | `make ensure-playwright`                                                                      |
| Run TWRR data pipeline locally                 | `make twrr-refresh`                                                                           |
| Validate regenerated TWRR data (gate)          | `make twrr-validate`                                                                          |
| Run market + Anki circle-of-competence screen  | `make screen` (public JSON: `make screen-public`)                                             |
| Privacy-safe Anki graph & alias diagnostic     | `make anki-diag`                                                                              |
| Prune stale cross-repo sync caches             | `make prune-sync-caches`                                                                      |
| Regenerate AVIF/WebP background tiers          | `make images`                                                                                 |
| Deploy Cloudflare Worker (`api.lyeutsaon.com`) | `make deploy-worker`                                                                          |

- Use scoped commands for the edit→verify loop and `make` targets for
  whole-repo runs. Finish file edits before running tests that import them;
  do not batch an edit with its dependent test command. Gate internals
  (complexity ratchet, mutation testing, dependency structure) live in
  `docs/agents/agentic-quality-gates.md`.
- The pre-commit hook's whole-tree mypy run is authoritative: a scoped mypy
  pass does not clear test annotations or `Optional` handling for the full gate.
  Pre-commit's `mirrors-mypy` runs without `numpy`/`pandas` stubs, so annotate
  arrays as `np.ndarray` rather than `NDArray[...]` and wrap pandas
  boolean/Series returns (e.g. `bool(...)`) so `no-any-return` stays green;
  `make check-py` runs pre-commit mypy and `xenon` directly.
- Jest runs silent (`console.log` prints nothing) and under `TZ=UTC`, while
  the user's browser is UTC+8 — a date off-by-one can be green in tests and
  wrong in the browser. Read `docs/testing-notes.md` before debugging an odd
  JS test.
- `make type` runs mypy (blocking) and JS `tsc` (blocking — CI-enforced via
  `tsc-js` and `tsc-js-tests-ratchet`; `docs/frontend/js-typing-strategy.md`).
  When touching a JS file or JS test, **fix every `tsc` diagnostic printed for
  that file** (do not ignore per-file `error TS...` output just because the
  global count is `<= baseline`) and lower `tests/js/.typecheck-baseline` to the
  new count until it reaches `0`.
- Python tools (`ruff`, `black`, `mypy`, `pytest`, `diff-cover`) live in
  `venv/bin/`. A linked worktree has no local `venv/`: `make` resolves the
  main checkout's, and direct calls use
  `$(git rev-parse --path-format=absolute --git-common-dir | sed 's|/.git$||')/venv/bin/<tool>`.
  Prefer `make test-py FILE=... [COV=scripts/<path>.py]`: it sets the macOS
  OpenMP/BLAS thread caps and avoids dotted `--cov=scripts.<mod>` (which
  triggers `coverage`'s `sys_modules_saved()` unload of C extensions imported
  at module load, causing NumPy reload errors and GC segfaults).
- Setup: `make install-dev` (pip + `requirements-dev.txt` + `npm ci`). Without
  the Python side, `make test` silently runs only the JS half — confirm both
  jest and pytest ran.

## Layout

- `js/` — frontend ES modules: `js/pages/<page>/` per-page entries, `js/ui/`
  shared UI/effects, `js/config.js` central tunables; `@js/`-style aliases come
  from each `*/index.html` import map and jest `moduleNameMapper`. `js/vendor/`
  holds minified third-party bundles (d3, Cal-Heatmap) — exclude it from
  content searches; a hit there is an unreadable one-line blob.
- `css/<page>/` — stylesheets by page. `<page>/index.html` — page entries
  (`terminal/`, `position/`, `calendar/`).
- `scripts/` — Python pipeline and tooling (`pyproject.toml`), agent helpers in
  `scripts/agents/`. `tests/python/test_doc_tool_references.py` checks that
  scripts and docs referenced by agent docs and skills exist.
- `bin/` — CLI entry points (`fund`, `portfolio`, `holdings`, `update-all`).
- `data/` — generated JSON/CSV for the frontend. `tests/js/**` (jest),
  `tests/python/**` (pytest). `docs/README.md` indexes the living subsystem specs
  & runbooks (read them before deep work there); `docs/research/` holds
  point-in-time findings, proposals, and archived design/WO history. Prose docs
  use lowercase kebab-case filenames; `README.md` and thesis ticker/evidence
  files are the exceptions. `make docs-check` enforces the categories, names,
  index coverage, and repo-local references. Fold documentation for
  implemented changes directly into the existing living spec (without citing
  external inspiration sites) and reserve `docs/research/` for standalone
  point-in-time studies.

## Subsystem landmines (summary — full details in `docs/agents/subsystem-landmines.md`)

Read `docs/agents/subsystem-landmines.md` and the linked subsystem spec before
editing any of these areas (most fail as silent wrong output rather than errors):

- **Anki R2 privacy boundary:** Card fields (`flds`), tags, and private deck
  counts under `~/dev/anki/data/cloudflare/` are private R2 data — never
  transcribe them into git-tracked `fund` docs, code, tests, or `data/`. Keep
  local caches/aliases under gitignored `.agents/state/`; export public
  screener data only via `make screen-public`.
- **UI & Canvas:** Liquid glass (`docs/ui/liquid-glass.md`), chart overlay
  crosshair/glow (`docs/ui/chart-crosshair-layout.md`, `make chart-crosshair-check`,
  `make chart-mobile-check`), calendar migration (`docs/ui/calendar-renderer-migration.md`),
  Y-axis ticks (`docs/ui/y-axis-tick-algorithm.md`), hidden position table.
- **Analysis Decision Chart & math:** `docs/ui/analysis-ui.md` &
  `docs/fermat-pascal-kelly-system.md` — maintain GH-7 quadrature parity between
  `js/pages/analysis/decision.js` and `scripts/analysis/sync_configs.py`, keep
  directional triggers and Gate 1 non-chart mode, and use USD-normalized weights.
- **Frontend & tooling:** Always invoke `node_modules/typescript5/bin/tsc` (never
  bare `tsc`); await `whenTransactionDataReady()` before reading
  `transactionState` (`docs/frontend/terminal-data-readiness.md`); use
  `make latency` / `scripts/dev_server.py` (never bare `http.server` or port
  8765); author skills in `.agents/skills/` (`docs/agents/command-skill-sync.md`).
- **Data & ops:** `docs/data/twrr-data-pipeline.md` (`make twrr-validate`),
  `docs/data/pe-forward-pe-pipeline.md`, `docs/data/filings-adapter.md`,
  `bin/holdings buy` follow-ups, `docs/operations/pages-deploy.md` (`[skip ci]`
  suppresses deploy), `docs/operations/github-actions-run-triage.md`, and
  `docs/operations/security-and-cleanup-pitfalls.md`.
