# JS typing strategy — TS migration? (analysis & decision)

Why this repo does **not** do a full TypeScript migration, and what the cheap,
architecture-preserving alternative is. Read before re-opening the "should we
move to TS" question — the answer was derived from the repo's actual shape, not
from generic best-practice essays.

## TL;DR

- **No full `.js`→`.ts` migration.** It would force a frontend build step, which
  destroys the repo's deliberate "no build step / import map" architecture
  (see `CLAUDE.md`). Net loss for a single-maintainer ~40k-LOC project.
- **The one real gap:** Python is type-checked in CI (`mypy`), JS is not checked
  at all. The two halves have inconsistent type discipline.
- **The cheap fix (DONE for the first whitelist):** `jsconfig.json` + `checkJs`
    - JSDoc on a small whitelist of core files, with `tsc` wired into `make verify`
      (the `type` target) **non-blocking**, alongside `mypy`. No `.ts`, no build
      step, no runtime change. See "Outcome" below.

## Outcome — phase 1 landed (2026-06)

Implemented the loose whitelist tier on `js/config.js`, `js/config/**`,
`js/utils/**`:

- **Errors: 12 → 0** under `strict:false`. The fixes were all JSDoc/contract
  corrections except one deletion — and crucially, **no `any`/`@ts-ignore`/
  `@ts-nocheck`** (the verifier-driven rule: never silence, only fix).
- **A real latent defect surfaced that ESLint here does _not_ flag:** a duplicate
  `VTSAX` key in `js/config/assetClasses.js` (benign — same value — but dead).
  This alone is the day-one payoff of `checkJs`.
- Other fixes: stale JSDoc `@param` names + wrong `@returns` on `getConvertedNum`
  in `formatting.js`; `number|string` widening on `formatCurrency`'s input;
  precise `(value:any)=>string` typing for the `formatValue` option objects.
- `process` (used by `logger.js`'s `isDevelopment()`) is satisfied by a tiny
  type-only ambient at `js/types/globals.d.ts` — **not** `@types/node`, which
  drags Node's builtin-shadow packages (`punycode`, `string_decoder`) into the
  program and re-introduces ~29 errors.
- Wiring: `npm run typecheck:js` (= `tsc -p jsconfig.json`) and `make verify` →
  `type` runs it after `mypy`, **blocking**. CI (`.github/workflows/ci.yml`) runs
  `make precommit-fix`, whose final phase runs the `tsc-js` pre-commit hook
  (`.pre-commit-config.yaml`), so the whitelist is type-gated in CI too.
- Verified: `tsc` 0 errors; touched-module jest suites green (formatting/
  assetClasses/logger/config, 197 tests); `eslint .` + `prettier --check` clean.

**Cost:** well under an hour of agent time, most of it spent on the `@types/node`
detour. The wiring itself is minutes.

## Phase 2 (2026-12-10)

- **`strict:true` is landed and green for the whitelist: 0 errors.** The
  do-it-properly tier (annotate-on-edit, TS7006) was finished; `jsconfig.json`
  now sets `"strict": true`.
- The whitelist gained `js/pages/performance/twrr.js` alongside `js/config.js`,
  `js/config/**`, `js/utils/**`.
- New ambient `js/types/vendor-globals.d.ts` declares the `<script>`-tag
  library globals first-party code uses (Chart.js v4, chartjs-plugin-datalabels,
  GSAP, d3 v7, Cal-Heatmap — all vendored UMD bundles under `js/vendor/`), each
  covering exactly the observed call surface, declared with `var` so jest tests
  reaching them via `global.*` see them as `globalThis.*` properties. This
  removed all 30 missing-name (TS2304) errors in app source.
- Whole-repo snapshot (2026-12-10, temporary whole-repo `jsconfig` with
  `checkJs`, `strict:false`, app + tests): ~14.4k errors, of which ~13.6k are
  tests blocked almost entirely on missing jest globals (`@types/jest` is not
  installed), 551 are vendored `js/vendor` bundles, and **279 → 238** are
  first-party app source — the remainder concentrated in `js/ui`,
  `js/transactions`, `js/pages/calendar`, `js/pages/position`.
- Caveat measured that day: a combined program containing both
  `js/types/globals.d.ts` and `@types/node` (dragged in by tests importing
  `fs`/`path`) narrows `process` to the ambient's shape (the block-scoped
  `const` shadows `@types/node`'s `var`; TypeScript 7 emits no
  duplicate-identifier error, only TS2339 on the missing members). The
  committed `jsconfig.json` never mixes them; keep it that way unless the
  ambient `process` is dropped in favour of `@types/node`.

## Phase 3 (2026-12-10) — test-suite typing starts

- `@types/jest@30.0.0` installed (matches jest 30.5.2; compile-time only,
  the committed gate is unaffected). Tests also need `types: ["node"]`:
  they use `global` (524 sites), `fs`/`path`, `Buffer`, `vm`, and
  `process.nextTick`, and app code uses `process.env`.
- New `jsconfig.test.json` (`npm run typecheck:js:tests`): whole-repo
  `checkJs` with `types: ["jest", "node"]`, including
  `js/types/vendor-globals.d.ts` but **not** `js/types/globals.d.ts`
  (shadowing caveat above). Measured 2026-12-10: **2,233 errors**
  (app 238, vendored 550, tests 1,445) vs 14,419 before jest types — a
  −81% drop. The script exits non-zero by design; it is a measurement
  config until the remaining errors are worked down, after which it can
  be promoted to a gate.
- Remaining test errors are real type debt, dominated by partial-mock
  shapes (canvas 2d contexts, `DOMRect`, `NodeListOf`, three.js mocks),
  `jest.fn()` reassigned onto the vendor-global signatures, and wrong
  arg counts.

### Phase 3 cleanup (2026-12-10) — codemod + ratchet

- `tests/js/helpers/mockGlobalFetch.js` / `mockGlobalGsap.js` replace the
  per-file `global.fetch` / `global.gsap` re-declaration pattern.
- `scripts/agents/codemod_js_test_types.js` mechanically fixes repetitive
  diagnostics at their positions (run to fixed point, ~2 passes):
    - **A** TS2339 `recv.mockX` → `jest.mocked(recv).mockX` (runtime identity).
    - **B** TS2353/2739/2740/2322 object literals → cast to the contextual
      type when it stringifies under 160 chars.
    - **C** TS2554 `jest.fn` impl arity → rest-param + destructure (rarely
      fires; symbol resolution misses destructured `require` results).
    - **D** TS2339 on the `url` param of
      `jest.mocked(fetch).mockImplementation((url) => …)` → annotate
      `/** @type {string} */` (SUTs always fetch by URL string).
- `js/vendor/three.module.js` and `js/vendor/cursor.js` carry
  `// @ts-nocheck` — vendored bundles, out of typing scope (they enter the
  program via dynamic/static import, so `exclude` cannot drop them).
- `js/types/vendor-globals.d.ts` gained the first-party `window.*` globals
  (`pieChartGlassEffect`, `cursorInstances`, `Sketch`, `AMBIENT_CONFIG`,
  `CDNLoader`, `__SW_FORCE_SW_HOSTNAME__`, `__testGlassHelpers`),
  `Navigator.connection` (+ vendor prefixes), and `CalHeatmap` is
  interface + `var` (class declarations are not visible on `globalThis`).
- Result: **14,419 → 1,057** measured the same way (tests-only program:
  2,233 → 1,057). Remaining backlog: TS2339 on `Element`/`Event` partial
  mocks, TS2345/TS2322 argument mismatches — absorbed below.
- Gotcha: a syntax error in ANY program file suppresses tsc's entire
  semantic pass — the error count then collapses to a handful of
  `error TS1xxx` parse errors. If the count ever drops implausibly, grep
  for `error TS1` before believing it.
- **Ratchet:** pre-commit hook `tsc-js-tests-ratchet` runs
  `scripts/agents/check_js_test_types.js`, which counts
  `tsc -p jsconfig.test.json` errors and fails when the count exceeds
  `tests/js/.typecheck-baseline` (822). Work the backlog down
  on edit; after landing intentional fixes, refresh with
  `node scripts/agents/check_js_test_types.js --update`. `npm run
typecheck:js:tests` stays the raw, non-gating count.
- **Toolchain pin:** every tsc invocation (ratchet script, `tsc-js`
  pre-commit hook, npm scripts, `make type`) calls
  `node_modules/typescript5/bin/tsc` (5.9.x) explicitly. The repo also
  ships the `typescript` 7.x preview, and BOTH packages claim the
  `node_modules/.bin/tsc` symlink — fresh `npm ci` installs resolve the
  contest differently (measured: the same tree scores 822 under 5.9 but
  841 under 7.0.2, which fails the baseline). Never invoke bare
  `tsc` or `.bin/tsc` in gates.

### Phase 3 iteration 1 (2026-12-10) — rules E + F: 1,057 → 968

- **Rule E** (TS18048/TS2722): `?.` does NOT silence "possibly
  'undefined'" when the type is EXACTLY `undefined` (verified against tsc
  5.9) — that is what a param-less `jest.fn` impl's `mock.calls[i][j]`
  capture types as (empty-tuple index). The rule resolves the identifier's
  declaration through the checker and annotates it with an any-cast JSDoc
  tag (initialized captures) or a bare-declaration tag (`let x;`).
- **Rule F** (TS2306): tests `require()` classic-script app files
  (js/ambient/*.js and similar IIFEs loaded via `<script>` tags, so they
  can never be ES modules). Rewrites the callee to `requireScript`
  (tests/js/helpers/requireScript.js) — runtime-identical, but the
  specifier becomes opaque to tsc's literal resolution. Root-relative
  specifiers plus a `@`-alias passthrough keep jest's moduleNameMapper
  working.

### Phase 3 iteration 3 (2026-12-10) — rule I: 874 → 822

- **Rule I** (TS2345): object-literal argument (missing properties / wrong
  shape) passed directly to a call or construct → cast to the contextual
  parameter type via `checker.getContextualType`, same 160-char sanity cap
  as rule B. 124 edits across 24 files; TS2345 188 → 126. The remainder
  are non-literal arguments (arrow-shape mismatches) left for on-edit.

### Phase 3 iteration 2 (2026-12-10) — TS8024 + chartVisibility + rules G & H: 968 → 874 (tsc 5.9) / 893 (tsc 7.0.2)

- **TS8024 (13 → 0)**: all 13 mismatched `@param` errors were stranded
  JSDoc blocks in app source left above extracted private helpers
  (`calendar/index.js`, `data/contribution.js`, `renderers/concentration.js`,
  `renderers/pe.js`). Relocated each block back onto its parent function.
- **Root-cause `chartVisibility` type**: annotated `transactionState.chartVisibility`
  in `js/transactions/state.js` as `Record<string, boolean>` (reflecting
  runtime dynamic ticker keys), eliminating 32 of 47 `TS2739` errors plus
  collateral `TS2339`/`TS2322` diagnostics with zero casts.
- **Rule G** (remaining TS2739, 15 → 0 under tsc 5.9): fallback when Rule B
  skips LHS-anchored assignment diagnostics (`window.gsap = {}`, `global.d3 = ...`,
  `global.Date = class ...`, `effect.webglLayer.uniforms = ...`) or arrow
  expression returns (`() => rect`, `() => ({ ... })`). Wraps the assigned or
  returned test double with `/** @type {any} */` while keeping the LHS type.
- **Rule H** (TS2349, 15 → 0): resolves non-callable call identifiers via the
  type checker and annotates bare/null-initialized `let` captures (which narrow
  to `never` inside `if (cb)`), `.mock.calls[i][j]` captures (e.g.
  `EventListenerOrEventListenerObject`), and untyped `jest.fn` callback params
  with `/** @type {any} */`.

**Still open (optional, incremental):** typing the remaining ~44k LOC of
first-party app source — expand the `include` whitelist a module at a time,
tackling a file's annotations only when you're already editing it. Tests
become worth typing only after `@types/jest` is installed.

## The real numbers (re-derive any time)

The "200k-line legacy monolith" framing does **not** apply here. Measured shape:

| Metric                               | Value            | How to re-check                                                                                  |
| ------------------------------------ | ---------------- | ------------------------------------------------------------------------------------------------ |
| Tracked `.js` LOC                    | ~146k            | `git ls-files '*.js' \| xargs wc -l \| tail -1`                                                  |
| …of which vendored/min/`cal-heatmap` | ~63k             | `git ls-files '*.js' \| grep -iE 'vendor\|min\.js\|dist\|cal-heatmap' \| xargs wc -l \| tail -1` |
| …of which tests                      | ~44.5k           | `git ls-files 'tests/*.js' \| xargs wc -l \| tail -1`                                            |
| **First-party app source**           | **~40k**         | remainder                                                                                        |
| Human contributors                   | **1** (`ryusoh`) | `git shortlog -sne --all` — the rest are bots                                                    |
| `@ts-check` / JSDoc type usage       | **0 files**      | `git grep -l '@ts-check' -- '*.js'`                                                              |
| `tsconfig`/`jsconfig`                | none             | `git ls-files \| grep -iE 'tsconfig\|jsconfig'`                                                  |
| `typescript` dependency              | none             | `package.json` devDeps                                                                           |

So the decision-matrix node is "single dev, ~40k LOC, strong tests, deliberately
no build" — the **least** urgent case for migration.

## Why pure JS is defensible here (not just inertia)

- **JS is the runtime; TS is erased at compile time.** TS guarantees hold at
  edit time, not run time. The frontend ships JS either way.
- **Zero build step is an architecture value, not laziness.** Pages are plain
  HTML loading ES modules via an import map. `.ts` files would require
  transpile/bundle — `esbuild` here only serves `scripts/build/build-calendar.js`, not
  the frontend.
- **Tests already absorb much of what types would catch.** ~44.5k LOC of tests +
  a 7-stage `verify:all` gate. The `undefined`/interface-drift class of bug is
  already heavily fenced.
- **The "JS vs TS" framing is a false binary.** The real spectrum is
  **bare JS → JS + JSDoc (with `checkJs`) → TS**. The middle keeps the no-build
  property while gaining type checking. Precedent: Svelte's own source moved
  TS→JS+JSDoc; DHH removed TS from Turbo 8. "Big teams keeping JS" almost always
  means JS+JSDoc-with-checking, not untyped JS.

## If we ever act: the staged, scoped plan

1. **`jsconfig.json` + `checkJs`, whitelist start.** No suffix changes, no build
   step. Start with the highest-value cores:
    - `js/config.js` (~757 lines, central tunables — the hidden contract every
      page depends on).
    - `js/utils/` (~1.5k lines, high call frequency).
      Add `// @ts-check` + JSDoc `@typedef` to those file heads.
2. **Wire `tsc --noEmit --checkJs` into `verify:all`, beside `mypy`.** Run it
   **non-blocking** first to gauge red-line density, then promote to a blocking
   gate so JS and Python type discipline match.
3. **Expand by need only.** Add JSDoc to a module _when you're already changing
   it_. Edge/stable pages stay plain JS forever.

## What NOT to do

- **No full `.js`→`.ts` rename.** Forces a frontend build step; kills the import
  map architecture. Net loss for this repo.
- **No `any`-spam to silence errors.** That's the "AnyScript" anti-pattern — pure
  cost, no safety.
- **Don't conflate this with the calendar migration.** The 36 in-tree `.ts` files
  are vendored cal-heatmap source under the DOM-renderer migration
  (`docs/ui/calendar-renderer-migration.md`); `esbuild`/`build-calendar.js` serve
  only that. It is **not** evidence the main frontend is "going TS."

## Bottom line

Typing this repo is optional polish, not a rescue. The single highest-value,
lowest-risk move is JSDoc + `checkJs` on `js/config.js` and `js/utils/`, gated by
`tsc --noEmit` next to the existing `mypy` step — closing the JS/Python type
asymmetry without touching the no-build architecture.
