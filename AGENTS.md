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
  When touching a JS file or JS test, clear any `tsc` errors in that file along
  the way and lower `tests/js/.typecheck-baseline` to the new count until it
  reaches `0`.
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
  holds minified third-party bundles (d3, GSAP, Cal-Heatmap) — exclude it from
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

## Subsystem landmines

Several of these fail as silent wrong output rather than an error. Read the
doc before touching the area.

- **Liquid glass** (terminal panes, position donut) → `docs/ui/liquid-glass.md`.
  Layered Canvas/WebGL/SVG, Chromium-only; verify in Chrome (`make serve`,
  `/terminal/`). The doc's gotcha checklist saves a debugging round-trip.
- **Terminal chart overlay (crosshair + glow)** → `docs/ui/chart-crosshair-layout.md`.
  `interaction.js` reads layout fields by name; a stacked renderer that omits
  one (e.g. `dates`) renders 0%. Per-frame work (hover, glow halo) paints only
  `#runningAmountOverlay` — the chart canvas is static between content changes,
  and `.chart-overlay` must stay filter-free. `make chart-crosshair-check` gates
  the layer; `make chart-mobile-check` gates the swipe activation path (below
  768px the terminal is hidden, so `plot`-only loading is bypassed).
- **Calendar renderer migration** (Cal-Heatmap → DOM/CSS behind a flag) →
  `docs/ui/calendar-renderer-migration.md`, before touching `js/pages/calendar/`
  or `js/ui/cal-heatmap-src/`.
- **Y-axis ticks** → `docs/ui/y-axis-tick-algorithm.md`: a generate→collide
  pipeline with a strict no-overlap invariant (`generateConcreteTicks`, the
  `drawAxes` collision filter in `core.js`).
- **tsc toolchain** → all type gates (`tsc-js` hook, `tsc-js-tests-ratchet`,
  `typecheck:js*` scripts, `make type`) call `node_modules/typescript5/bin/tsc`
  explicitly: the `typescript` 7.x preview and the `typescript5` 5.9 alias
  both claim `node_modules/.bin/tsc`, and fresh installs resolve the contest
  differently (same tree: 822 errors under 5.9, 841 under 7.0.2). Bare
  `tsc`/`.bin/tsc` in a gate is a CI-only failure waiting to happen.
- **PE pipeline** → `docs/data/pe-forward-pe-pipeline.md`. VT's forward P/E derives
  from `forward_pe.msci_pe_ratio` in `pe_ratio.json`; a null ratio renders the
  cell trailing-only. Historical PE is point-in-time by design — past dates
  stay fixed (the doc lists what can still rewrite them).
- **Pages deploy and bot data workflows** → `docs/operations/pages-deploy.md`. Bot
  commits reach the live site only via an explicit `workflow_dispatch` of
  `pages.yml`; a skip-ci marker anywhere in a commit message (even quoted in
  the body) suppresses every push workflow, including the deploy. A run that did
  nothing (`startup_failure` or `action_required`, zero jobs) is a platform
  refusal — event-policy allowlist or maintainer approval, not YAML; a
  `workflow_dispatch` run is never held. Triage table, policy id/update recipe,
  and the `git credential fill` token that performs API writes without
  `gh auth login` → `docs/operations/github-actions-run-triage.md`.
- **Terminal output vs. data load** → `docs/frontend/terminal-data-readiness.md`.
  Commands run before `loadTransactions()` settles; output that reads
  `transactionState` must await `whenTransactionDataReady()` or it prints
  "(no data)".
- **Perf measurement** → `make latency` (`scripts/probe_latency.mjs`). The local
  dev server (`make serve`, `scripts/dev_server.py`) sends
  `Cache-Control: no-store` (bare `python -m http.server` omits it, causing
  Chrome to cache stale ES modules and CSS across reloads) and serves no gzip
  and no `Range`, while GitHub Pages gzips JSON/CSV 5–13× and supports `Range`
  — so localhost byte counts and timings are not the deployed numbers.
  Port 8765 is AnkiConnect's local HTTP API; pick another port for probes/dev
  servers. In-browser paint work is a CDP `Performance.getMetrics`
  `TaskDuration` share, not headless fps (noisy), with hover driven by a
  synthetic `PointerEvent` (`page.mouse.move` round-trips ~170ms here);
  `scripts/check_chart_crosshair.mjs --measure` is the worked example, and
  `scripts/check_chart_mobile.mjs --measure` reports the mobile swipe path
  (chart renders/s, overlay repaints/s, `TaskDuration` share).
- **Position table starts hidden** (`display:none` until the donut-center
  toggle, `setTableVisibilityState` in `js/charts/allocationChartManager.js`).
  Layout measurements during the initial render return 0 — measure on reveal
  (e.g. ResizeObserver), as `alignDayChangeStacks` in
  `js/services/dataService.js` does.
- **Skill sync** → `docs/agents/command-skill-sync.md`. Author skills in
  `.agents/skills/<name>/SKILL.md` and keep helper scripts and assets inside
  the skill directory. `scripts/sync_commands.py` regenerates
  `.claude/commands/` from scratch, so edits made there are lost;
  `tests/python/test_skills.py` validates every skill.
- **Data flow** → `docs/README.md`, `docs/fermat-pascal-kelly-system.md`.
- **TWRR price pipeline** → `docs/data/twrr-data-pipeline.md`. `step03` fetch
  failures plus `step04`'s `fillna(0.0)` turn missing prices into $0
  valuations across all history; stale upstream snapshots pass as success and
  get flat-lined by ffill. `make twrr-validate` gates the bot's auto-commit.
- **Position day-change baseline (`fund_data.json`) & live quotes** →
  baseline & 23/5 sections of `docs/data/twrr-data-pipeline.md`, plus
  `docs/operations/pages-deploy.md` for Worker deploys. `update_fund_data.py` writes the
  16:00 ET official regular-session close (fetchers pick bars by session date
  vs. run time because Actions delays can push runs past overnight open). Live
  quotes come from `worker/src/index.js` (`api.lyeutsaon.com`, deployed via
  `.github/workflows/deploy-worker.yml` on `worker/**` pushes to `main` or
  manually via `make deploy-worker` — not `pages.yml`), and frontend
  intraday/realtime dates roll forward at 21:00 ET Sun–Thu via
  `getEffectiveTradingDate()` in `js/utils/date.js`.
- **Adding a new holding** — use `bin/holdings buy <TICKER> <shares> <price>` (or
  `fund holdings buy …`). When the ticker is brand-new the CLI prints the three
  follow-up commands to run before committing: regenerate `fund_data.json`,
  generate scenario checkpoints (required by the `test_live_repo_gate_audit_smoke`
  CI gate), and add a logo entry to `TICKER_TO_LOGO_MAP` in `js/config.js`
  (`assets/logos/<ticker>.png`; omitting the map entry leaves the donut slice
  with no icon, which is intentional — the fallback is `null`, not VT's logo).
- **SEC filings adapter** → `docs/data/filings-adapter.md`. Run it as
  `venv/bin/python -m scripts.analysis.filings_adapter`; `ingest` a new ticker
  before `list`/`verify`; `verify` confidence is numeric-anchored, so confirm
  claims by reading the cited section.
- **Security, error handling, dead-code removal** →
  `docs/operations/security-and-cleanup-pitfalls.md` (CORS origin matching, secret
  scrubbing across URL encodings, fail-closed financial RNG, repo-wide
  reference search before deleting).
- **Portfolio math & valuation engine** → `docs/fermat-pascal-kelly-system.md`.
- **Analysis Decision Chart pane** → `docs/ui/analysis-ui.md`.
  The terminal `plot valuation` (`p val`) command has a 2-view toggle grammar
  (`plot valuation` → Decision Board; `plot valuation <ticker> [all]` → Decision
  Chart; repeat to hide; while open, `<ticker>` switches tickers and `all`
  expands the active ticker's time span). Mobile appends one per-ticker Decision
  Chart per tracked non-broken symbol after the 19 plot charts (no board), Gate 1
  tickers excluded. Gate 1 "thesis broken" renders as a summary-text pane view
  (no chart) plus a snapshot-text line; it is not a chart mode.
  JS (`js/pages/analysis/decision.js`) and Python (`scripts/analysis/sync_configs.py`)
  must maintain GH-7 quadrature parity for Kelly sizing and Total Return
  compounding; scenario `terminalPrice` stays price-only while
  `terminalTotalValue`, CAGR, and Kelly compound dividends (`dividendYield`).
  `PORT` sizing uses USD-normalized weights from `realTimeData.tickerWeights`
  divided by `balance` (never raw `composition.percent` percentages without
  normalization). Directional triggers (`BUY`/`ADD`/`TRIM`/`EXIT`) fire only in
  their direction (overvalued names never trigger `BUY`). Market data uses two
  staleness scopes: per-ticker `market.marketDataUpdatedAt` vs. global
  `event_flags.generatedAt`.
- **Anki R2 privacy boundary & graph/screener quirks**
  (`~/dev/anki/docs/anki-knowledge-graph-architecture.md`, `make anki-diag`).
  Card fields (`flds`), user tags, and private deck topic counts under
  `~/dev/anki/data/cloudflare/` are private R2 data — never transcribe them into
  git-tracked `fund` docs, code, tests, or `data/`. Keep local aliases, caches,
  and staged card JSONLs under gitignored `.agents/state/`. `graph_data.json`
  quantizes directed PageRank to `1e-06` and under-links long CJK prose
  fronts, while unbounded 2-hop BFS hits super-hubs; `anki_prior.py` /
  `anki_screener_seed.py` use composite centrality `max(PR_pct, deg_pct)` and
  degree-dampened bounded hops (re-check live with `make anki-diag`). In
  `screener.py`, `yfinance` corrupts `enterpriseValue` when
  `financialCurrency != currency` and `yfinance.screen()` returns 5-letter OTC
  `*F` duplicates; `make screen-public` exports financial-only
  `data/analysis/screener_public.json` (gated by
  `test_committed_screener_public_privacy_and_hygiene`).
