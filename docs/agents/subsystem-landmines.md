# Subsystem landmines

Detailed gotchas and invariants offloaded from `AGENTS.md` to keep auto-loaded
context under the harness byte budget. Read the relevant section before editing
that subsystem.

## Offline agent repairs

The [managed runner](parallel-work.md#supervised-offline-execution)
keeps rejected patches under the common Git directory in `fund-agents/`.
A repair that repeats any rejected patch in that assignment escalates
before another reviewer can pass the same change. This includes returning
to an earlier version after an intervening edit or restart. Inspect the
rejected patches and reviewer feedback before rejecting and reassigning
the work. A timeout during verification can still resume the pending
check. Keep the patch files private.

A stopped coordinator can leave a claim without a checkout. Rerun the
same command while the lease is valid. Before the first builder call,
the runner can create a missing worktree if the branch is also absent.
It reuses a clean checkout. Existing edits, an orphan branch or an
expired claim require inspection. These stops consume no builder attempt.

## UI & Canvas

- **Liquid glass** (terminal panes, position donut) → `docs/ui/liquid-glass.md`.
  Layered Canvas/WebGL/SVG, Chromium-only; verify in Chrome (`make serve`,
  `/terminal/`). The doc's gotcha checklist saves a debugging round-trip.
- **Terminal chart overlay (crosshair + glow)** →
  `docs/ui/chart-crosshair-layout.md`. `interaction.js` reads layout fields by
  name; a stacked renderer that omits one (e.g. `dates`) renders 0%. Per-frame
  work (hover, glow halo) paints only `#runningAmountOverlay` — the chart canvas
  is static between content changes, and `.chart-overlay` must stay
  filter-free. `make chart-crosshair-check` gates the layer;
  `make chart-mobile-check` gates the swipe activation path (below 768px the
  terminal is hidden, so `plot`-only loading is bypassed). Lazy chart
  renderers must paint static JSON first and merge `fetchRealTimeData()` in
  the background (as `yield.js` does) — blocking first paint on realtime
  fetches leaves a blank canvas under load, and the mobile gate polls for
  painted pixels after the first post-swipe clear. Appending `plot` summary
  text above the chart shifts the canvas without a scroll/redraw; hover reads
  a fresh canvas rect per pointer event for this reason. Touch-gesture
  surfaces also need `-webkit-user-select: none; user-select: none;
-webkit-touch-callout: none;` alongside `touch-action: none` to block
  mobile long-press selection boxes (`.analysis-pane .decision-note` explicitly
  keeps `user-select: text`).
- **Calendar renderer migration** (Cal-Heatmap → DOM/CSS behind a flag) →
  `docs/ui/calendar-renderer-migration.md`, before touching
  `js/pages/calendar/` or `js/ui/cal-heatmap-src/`.
- **Y-axis ticks** → `docs/ui/y-axis-tick-algorithm.md`: a generate→collide
  pipeline with a strict no-overlap invariant (`generateConcreteTicks`, the
  `drawAxes` collision filter in `core.js`).
- **Position table starts hidden** (`display:none` until the donut-center
  toggle, `setTableVisibilityState` in `js/charts/allocationChartManager.js`).
  Layout measurements during the initial render return 0 — measure on reveal
  (e.g. `ResizeObserver`), as `alignDayChangeStacks` in
  `js/services/dataService.js` does.
- **WebGL contexts & background `rAF` loops** (`thinFilmPlugin.js`,
  `tableGlassWebGL.js`, `quantum_shader.js`) → `docs/ui/liquid-glass.md`
  (Gotcha #8). Every WebGL module must handle `webglcontextlost`
  (`preventDefault()`), `webglcontextrestored`, and `isContextLost()`, and
  remove listeners before teardown `loseContext()`; gated by
  `tests/js/ui/webglContextGuard.test.js`.

## Analysis Decision Chart & Portfolio Math

See `docs/ui/analysis-ui.md` and `docs/fermat-pascal-kelly-system.md`:

- The terminal `plot decision` (`p dec`) command prints the portfolio Decision
  Board as terminal text without revealing a portfolio pane;
  `plot decision <ticker> [all]` opens the Decision Chart (repeat to hide;
  while open, `<ticker>` switches tickers and `all` expands the active ticker's
  time span).
- Mobile appends one per-ticker Decision Chart per tracked non-broken symbol
  after the 19 plot charts (no board), Gate 1 tickers excluded. Gate 1 "thesis
  broken" renders as a summary-text pane view (no chart) plus a snapshot-text
  line; it is not a chart mode.
- Decision Chart renders dark-box labels in two places — `drawEndValue`
  (`paintCurvesAndRays`) and `drawPricePill` (`paintTodayPriceTags`) — both
  gated by `getShowChartLabels()`. Because `no-cross-page-imports` blocks
  `js/pages/terminal/` from importing `js/pages/analysis/`, cross-pane redraws
  use `document` `CustomEvent`s (`chartLabelsChanged`, `currencyChangedGlobal`).
- JS (`js/pages/analysis/decision.js`) and Python
  (`scripts/analysis/sync_configs.py`) must maintain GH-7 quadrature parity for
  Kelly sizing and Total Return compounding; scenario `terminalPrice` stays
  price-only while `terminalTotalValue`, CAGR, and Kelly compound dividends
  (`dividendYield`).
- `PORT` sizing uses USD-normalized weights from `realTimeData.tickerWeights`
  divided by `balance` (never raw `composition.percent` percentages without
  normalization). Directional triggers (`BUY`/`ADD`/`TRIM`/`EXIT`) fire only in
  their direction (overvalued names never trigger `BUY`). Market data uses two
  staleness scopes: per-ticker `market.marketDataUpdatedAt` vs. global
  `event_flags.generatedAt`.

## Frontend & Tooling

- **`tsc` toolchain** → all type gates (`tsc-js` hook, `tsc-js-tests-ratchet`,
  `typecheck:js*` scripts, `make type`) call
  `node_modules/typescript5/bin/tsc` explicitly: the `typescript` 7.x preview
  and the `typescript5` 5.9 alias both claim `node_modules/.bin/tsc`, and fresh
  installs resolve the contest differently (same tree: 822 errors under 5.9,
  841 under 7.0.2). Bare `tsc`/`.bin/tsc` in a gate is a CI-only failure waiting
  to happen.
- **Terminal output vs. data load** →
  `docs/frontend/terminal-data-readiness.md`. Commands run before
  `loadTransactions()` settles; output that reads `transactionState` must await
  `whenTransactionDataReady()` or it prints "(no data)".
- **Terminal text wrapping (`js/transactions/terminal/textWrap.js`)** —
  Terminal handlers live under `js/transactions/terminal/` (not `js/terminal/`).
  Reuse `measureTerminalChars()` and `wrapTerminalText()` (exact minimum-line-count,
  minimum-cubic-raggedness DP with hanging indents; callers: `help.js`, `stats.js`,
  `plot.js`, `stats/static.js` notes, and `analysis.js` board sizing) rather than
  adding ad-hoc line wrappers or hard-wrapped prose. Do **not** wrap centrally inside
  `appendMessage()` (`js/transactions/terminal.js`): `screenerSummary.js` emits
  borderless space-aligned table rows and `geography_summary.txt` mixes aligned
  columns with `█` bars, which prose wrapping would break.
- **Perf measurement** → `make latency` (`scripts/diagnostics/probe_latency.mjs`). The local
  dev server (`make serve`, `scripts/dev/dev_server.py`) sends
  `Cache-Control: no-store` (bare `python -m http.server` omits it, causing
  Chrome to cache stale ES modules and CSS across reloads) and serves no gzip
  and no `Range`, while GitHub Pages gzips JSON/CSV 5–13× and supports `Range`
  — so localhost byte counts and timings are not the deployed numbers. Port 8765
  is AnkiConnect's local HTTP API; pick another port for probes/dev servers.
  In-browser paint work is a CDP `Performance.getMetrics` `TaskDuration` share,
  not headless fps (noisy), with hover driven by a synthetic `PointerEvent`
  (`page.mouse.move` round-trips ~170ms here);
  `tests/browser/check_chart_crosshair.mjs --measure` is the worked example, and
  `tests/browser/check_chart_mobile.mjs --measure` reports the mobile swipe path
  (chart renders/s, overlay repaints/s, `TaskDuration` share).
- **Skill sync** → `docs/agents/command-skill-sync.md`. Author skills in
  `.agents/skills/<name>/SKILL.md` and keep helper scripts and assets inside the
  skill directory. `scripts/sync_commands.py` regenerates `.claude/commands/`
  from scratch, so edits made there are lost; `tests/python/test_skills.py`
  validates every skill.

## Data Pipelines & Holdings

- **PE pipeline** → [data flow](../data/pe-forward-pe-pipeline.md#data-flow).
  The position page derives VT's forward P/E from `msci_pe_ratio` in
  `forward_pe.json`. A null ratio renders the cell trailing-only. Historical PE is point-in-time by design —
  past dates stay fixed (the doc lists what can still rewrite them).
- **TWRR price pipeline** → `docs/data/twrr-data-pipeline.md`. `step03` fetch
  failures plus `step04`'s `fillna(0.0)` turn missing prices into $0 valuations
  across all history; stale upstream snapshots pass as success and get
  flat-lined by ffill. `make twrr-validate` gates the bot's auto-commit. Any new
  `data/*` output produced by `TWRR_STEPS` in `Makefile` must also be added to
  the `git add` list in `.github/workflows/twrr-refresh.yaml`, or nightly CI will
  regenerate and silently drop it.
- **Position day-change baseline (`fund_data.json`) & live quotes** → baseline &
  23/5 sections of `docs/data/twrr-data-pipeline.md`, plus
  `docs/operations/pages-deploy.md` for Worker deploys. `update_fund_data.py`
  writes the 16:00 ET official regular-session close (fetchers pick bars by
  session date vs. run time because Actions delays can push runs past overnight
  open). Live quotes come from `worker/src/index.js` (`api.lyeutsaon.com`,
  deployed via `.github/workflows/deploy-worker.yml` on `worker/**` pushes to
  `main` or manually via `make deploy-worker` — not `pages.yml`), and frontend
  intraday/realtime dates roll forward at 21:00 ET Sun–Thu via
  `getEffectiveTradingDate()` in `js/utils/date.js`.
- **Adding a new holding** — use `bin/holdings buy <TICKER> <shares> <price>`
  (or `fund holdings buy …`). When the ticker is brand-new the CLI prints the
  three follow-up commands to run before committing: regenerate `fund_data.json`,
  generate scenario checkpoints (required by the
  `test_live_repo_gate_audit_smoke` CI gate), and add a logo entry to
  `TICKER_TO_LOGO_MAP` in `js/config.js` (`assets/logos/<ticker>.png`; omitting
  the map entry leaves the donut slice with no icon, which is intentional — the
  fallback is `null`, not VT's logo).
- **SEC filings adapter** → `docs/data/filings-adapter.md`. Run it as
  `venv/bin/python -m scripts.analysis.filings_adapter`; `ingest` a new ticker
  before `list`/`verify`; `verify` confidence is numeric-anchored, so confirm
  claims by reading the cited section.
- **`sync_configs.py` `market.eps` vs. XBRL & `fund_data.json` shape** —
  `SEC_USER_AGENT` enables `_apply_xbrl_fundamentals()` for `fcfPerShare`,
  `sbcAdjustedFcfPerShare`, `fcfConversion`, `netShareChange3y`,
  `fundamentalStability`, and `historicalMultiples` — **not** `market.eps`,
  which always comes from Yahoo `trailingEps` (fallback `price / pe` via
  `derive_market_eps`). `data/fund_data.json` is a flat `{ticker: close_price}`
  map (shares live in `data/holdings_details.json` / `data/analysis/<TICKER>.json`).
- **`yfinance` ADR currency split** — `ticker.info["forwardEps"]` is returned in
  the trading currency (`USD` for ADRs like `PDD`), whereas
  `earnings_estimate`, `revenue_estimate`, and `eps_trend` report in the
  company's financial reporting currency (`CNY`), and ETFs (`VT`) raise 404/empty
  tables. Always convert table amounts via `convert_financial_currency()` and
  fail open on empty tables (`sync_configs.py`).

## Operations & Privacy

- **Pages deploy and bot data workflows** →
  `docs/operations/pages-deploy.md`. Bot commits reach the live site only via an
  explicit `workflow_dispatch` of `pages.yml`; a skip-ci marker anywhere in a
  commit message (even quoted in the body) suppresses every push workflow,
  including the deploy. A run that did nothing (`startup_failure` or
  `action_required`, zero jobs) is a platform refusal — event-policy allowlist or
  maintainer approval, not YAML; a `workflow_dispatch` run is never held. Triage
  table, policy id/update recipe, and the `git credential fill` token that
  performs API writes without `gh auth login` →
  `docs/operations/github-actions-run-triage.md`.
- **Security, error handling, dead-code removal** →
  `docs/operations/security-and-cleanup-pitfalls.md` (CORS origin matching,
  secret scrubbing across URL encodings, fail-closed financial RNG, repo-wide
  reference search before deleting).
- **Anki R2 privacy boundary & graph/screener quirks**
  (`~/dev/anki/docs/anki-knowledge-graph-architecture.md`, `make anki-diag`).
  Card fields (`flds`), user tags, and private deck topic counts under
  `~/dev/anki/data/cloudflare/` are private R2 data — never transcribe them into
  git-tracked `fund` docs, code, tests, or `data/`. Keep local aliases, caches,
  and staged card JSONLs under gitignored `.agents/state/`. `graph_data.json`
  computes per-deck directed PageRank (`tol=1e-12`, rounded to `1e-10`), though
  more than half of `金融` notes sit on the zero-in-degree teleportation floor
  and long CJK prose fronts stay under-linked, while unbounded 2-hop BFS hits
  super-hubs; `anki_prior.py` / `anki_screener_seed.py` use composite centrality
  `max(PR_pct, deg_pct)` and degree-dampened bounded hops (re-check live with
  `make anki-diag`). In
  `screener.py`, `yfinance` corrupts `enterpriseValue` when
  `financialCurrency != currency` and `yfinance.screen()` returns 5-letter OTC
  `*F` duplicates; `make anki-competence` exports derived per-ticker
  `graphScore`/`ddTier` to `data/analysis/anki_competence.json`, and
  `make screen-public` merges them into `data/analysis/screener_public.json`
  (while `test_committed_screener_public_privacy_and_hygiene` blocks raw Anki
  note counts, tags, overlap, and Anki-only seeds). Always pass
  `build_corpus_search_index(..., known_tickers=load_known_tickers())` into
  per-ticker scoring/diagnostic loops (omitting `known_tickers` undercounts
  bare SEC-listed tickers in `mentionCounts`; never
  call unindexed `score_groups()` or unprefiltered `(?<![A-Za-z0-9])`
  lookbehind regexes across all docs per ticker — that turns a ~15s
  `make screen-refresh` into 5+ minutes of CPU). `load_corpus()` ungzip+JSON is
  now the main floor (~8s) and writes `anki_prior_cache.json.gz` non-atomically
  (so pass `cache_path=None` in read-only parity probes). Passing `out_path=None`
  to `run_screener()` suppresses both seed and `DEFAULT_COMPETENCE_PATH` writes.
