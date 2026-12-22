---
paths:
    - 'js/**'
    - 'tests/js/**'
    - 'worker/**'
    - 'jsconfig.json'
    - 'eslint.config.cjs'
---

# Frontend JS & TypeScript Rules

- **Type checking (`tsc`):** Always invoke `./node_modules/typescript5/bin/tsc` (or `npm run typecheck:js` / `make type`) — never bare `tsc` or `npx tsc` (both `typescript` 7.x preview and `typescript5` 5.9 alias claim `node_modules/.bin/tsc`). Target is pre-ES2022: use `Object.prototype.hasOwnProperty.call(...)` instead of `Object.hasOwn`, and `async` callbacks in `mockGlobalFetch`. See `docs/frontend/js-typing-strategy.md`.
- **Per-file `tsc` discipline:** When touching a JS file or JS test, fix **every** `tsc` diagnostic printed for that file (do not ignore per-file `error TS...` output just because the global count is `<= baseline`) and lower `tests/js/.typecheck-baseline` to the new count until it reaches `0`. Keep tests in their canonical test file and clear its backlog rather than moving them to a cleaner file to bypass the ratchet. `eslint.config.cjs` uses a minimal `globals` allowlist (e.g. `HTMLElement` is not in `globals`), so prefer JSDoc casts (`/** @type {HTMLElement | null} */`) over `instanceof HTMLElement` for `tsc` narrowing, `Object.getPrototypeOf(el)` over `HTMLElement.prototype` in tests (avoids `no-undef`), and `.getTime()` for `Date` subtraction (`TS2362`/`TS2363`).
- **ESLint & complexity:** `eslint --max-warnings=0`; new JS functions must stay `complexity <= 20`. Format only touched files — repo-wide formatter runs rewrite `eslint-suppressions.json` (suppressions only shrink via `npx eslint --prune-suppressions`).
- **Scoped checks:** `make check-js FILES="<paths>"` (eslint --fix + prettier --write + whitelist tsc + test-type ratchet — include any edited `tests/js/...` files too) and `make test-js-related FILES="<source-paths>"` first when editing shared helpers or handlers (replaces hand-picked `make test-js FILE=...` loops and catches partial `jest.mock` drift and downstream exact-string assertions before `make precommit-fix`). Use `make test-js FILE=<path/to/test>` for single-file iteration. `make depcheck` enforces JS module boundaries. `make mutate-js MUTATE=<path>` is manual only.
- **Jest environment:** Jest runs silent (`console.log` prints nothing) under `TZ=UTC`, while the user's browser is `UTC+8`. Read `docs/testing-notes.md` before debugging date off-by-one issues. Keep unit-test snapshot fixtures self-contained rather than reading live `data/analysis/<SYM>.json` as partial bases.
- **Data contracts:** `make schema-check` validates `data/**/*.json` and checks `js/types/data-contracts.d.ts` freshness (`make schema-types` regenerates it).
- **Vendor & readiness:** Exclude `js/vendor/` from content searches (minified third-party bundles). Await `whenTransactionDataReady()` before reading `transactionState` (`docs/frontend/terminal-data-readiness.md`).
- **Anki R2 privacy boundary:** Never transcribe card fields (`flds`), tags, or private deck counts from `~/dev/anki/data/cloudflare/` into git-tracked code, tests, or `data/`.
