# Testing notes (Jest gotchas that cost a debugging round-trip)

Small, hard-won facts about this repo's Jest setup. Read before debugging a
flaky/odd JS test so you don't re-derive them.

## Ordered fetch mocks: `fetchPortfolioData`'s call order is load-bearing

`tests/js/transactions/dataLoader.test.js` (and similar suites) mock
`global.fetch` with **ordered** `mockResolvedValueOnce` queues — matched by call
position, not URL. Adding a new fetch inside `fetchPortfolioData` shifts every
later response by one slot; the symptom is downstream weirdness ("real-time
point not appended", wrong payload shapes), not a fetch error.

Rule: a new fetch goes **last** in `fetchPortfolioData` (after the prices fetch
resolves), and the call-order comment in `dataLoader.test.js` gets updated to
match. (Added 2026-09 when an extra sidecar fetch cost a full red-suite cycle

- a stash A/B to diagnose.)

## Position footer visibility rules are split across TWO stylesheets

The `/position/` mobile footer toggle has rules in **both** `css/layout.css`
(cursor, legacy display rules) and `css/table.css` (`.pnl-all-time` collapse,
`.pnl-expanded` swap). Editing one without checking the other shipped a "still
no show" bug (stale `.total-pnl { display: none }` in layout.css) and a "broke
the swap" regression (total value must hide when expanded) in the same session.

Rule: before changing any toggle/visibility behavior, `rg '<selector>' css/`
across ALL stylesheets — not just the page-scoped one. And when rewriting a
toggle, state the full state matrix (default/expanded × each element) in the
test names so a dropped branch fails loudly, not silently.

`package.json` → `jest` config sets **`"silent": true`** and
**`testEnvironmentOptions.console: "off"`**. So `console.log` / `console.error`
inside a test or the code under test produce **no output**. Debug prints look
like they "did nothing."

To surface a value while debugging, fail an assertion with it (the matcher diff
is always printed):

```js
expect({ onCalls: mock.mock.calls.map((c) => c[0]) }).toBe('DBG'); // dump via failure
// or, for an exception inside code-under-test, capture and assert its stack:
const errSpy = jest.spyOn(console, 'error').mockImplementation(() => {});
await thing();
expect(errSpy.mock.calls.map((c) => String(c[1]?.stack))).toBe('DBG');
```

(Don't try to "turn on" console for one test — just dump via a failing matcher,
then remove it. `process.stderr.write` also bypasses the silent console and
prints to stderr during Jest runs, which is handy for quick pipeline/cache
debugging.)

## Module-level caches leak across tests in the same file

If a module keeps a module-level cache (e.g. a render pipeline cache, a WeakMap
of derived series), `jest.clearAllMocks()` in `beforeEach` does **not** clear
it. A second test that draws the same state will silently reuse the previous
test's cached output, making new mocks look "not called."

Fix pattern: export a `__resetXxxCache()` function from the module and call it
in `beforeEach` before `jest.clearAllMocks()`:

```js
beforeEach(() => {
    __resetContributionPipelineCache();
    jest.clearAllMocks();
});
```

(Example: `tests/js/transactions/chart/renderers/contribution.test.js`.)

When a module is replaced with `jest.mock('mod', () => ({ fn: jest.fn(() => X) }))`,
the exported `fn` is a mock with a default implementation. If a test then does
`jest.spyOn(mod, 'fn').mockReturnValue(...)` and later `mockRestore()`,
**`mockRestore()` does not restore the factory's implementation** — it leaves a
bare mock that returns `undefined` for every _subsequent_ test that relied on the
default.

Symptom seen in the calendar suite: tests passed in isolation but the _later_
date tests failed in a full-file run because `getNyDate()` had silently become
`undefined` (→ `initCalendar()` threw at `todayNy.getFullYear()` before doing
anything). It was masked for a long time because the old tests read a property
that _persisted across tests_ (`clearAllMocks` doesn't delete custom props).

**Fix pattern:** re-establish the default in `beforeEach` after `clearAllMocks()`:

```js
beforeEach(() => {
    jest.clearAllMocks();
    dateUtils.getNyDate.mockImplementation(() => new Date('2025-01-15T12:00:00Z'));
});
```

Corollary: a guarded `if (handler) { ...assertions... }` that silently skips when
setup half-failed is a **vacuous pass** — prefer asserting the precondition
(`expect(handler).toBeDefined()`) so a broken setup fails loudly.

## Why `js/ui/cal-heatmap-src/**` is NOT in jest coverage (decided, don't re-add)

It's a maintained fork of the cal-heatmap library, but it's **build source**:
`scripts/build/build-calendar.js` esbuild-bundles it to `js/vendor/cal-heatmap.js`, which
the page loads via `<script>`. Jest **mocks** `global.CalHeatmap` and never imports
the `.ts` source or the bundle, and there's no TS transform configured. So adding
`cal-heatmap-src/**/*.ts` to `collectCoverageFrom` would report ~0% across the whole
library — noise that buries real gaps, not signal. Coverage only means something
where tests execute the code.

**What protects it instead (added because autonomous agents — bolt/architect —
edit `cal-heatmap-src/*.ts`, so CI is the only gate):**

- `make verify-calendar-build` — esbuild-compiles the `.ts` to a **temp file**
  (catches syntax/resolve breakage before anyone rebuilds). Runs in `precommit-fix`.
- `tests/js/pages/calendar/calHeatmapSmoke.test.js` — loads the **committed**
  bundle + UMD d3 (like the page) and paints, asserting day cells render. Catches
  runtime breakage the `CalHeatmap` mock hides. Verified non-vacuous: it fails when
  the bundle renders nothing.

**Rejected: byte-`diff`ing the bundle against a fresh build.** The minified output
isn't reproducible across esbuild versions — a rebuild changes only esbuild's
internal variable names (pure noise), so a diff gate would false-positive. It would
also forbid an intentionally useful hand-tweak to the bundle. So the gate tests the
**committed** artifact (what ships) and builds the compile-check to a throwaway temp
— source↔bundle drift, stale **or** useful, is tolerated as long as what ships works.

## Prettier won't converge on over-indented Markdown list paragraphs

`make fmt-check` runs Prettier. A continuation paragraph under a list item must be
indented to **the same column as the marker's text** — 6 spaces for a `- [x]`
task item, 2 for a plain dash bullet. Indent it deeper (8+) and Prettier reads it as an indented **code
block**, can't reformat it cleanly, and `--write`/`--check` flip back and forth
(non-idempotent) — the failure looks mysterious. This has bitten the calendar
migration doc 3×. Fix: dedent the stray paragraph to the marker's text column
(don't add blank-line-separated deep-indented prose inside a bullet).

## Visual changes aren't testable here — observe the page (it rendered ≠ it looks good)

Unit tests can't see colour/layout/glass. Use `make screenshot URL=/<page>/` and
read the PNG. `scripts/browser/screenshot.mjs` prints page console errors/exceptions to
stderr; pages with an entrance fade-in (e.g. `/calendar/`) need `--wait 2500` or
they shoot blank. (`timeout` is not on macOS — don't wrap commands in it.)

## Page-smoke navigation timeouts: reproduce the single page

`make smoke` loads every page, but `tests/browser/page_smoke.mjs` also accepts one page.
For a page-specific navigation timeout, reproduce it with a command such as
`node tests/browser/page_smoke.mjs /terminal/` before blaming product code or changing
the timeout. A scoped pass does not erase the failed full run: report both results,
and don't rerun the unchanged full gate or raise the timeout merely to force green.
A persistent scoped failure needs diagnosis of the page or its environment.

### Isolating simultaneous browser runs

Smoke tests and screenshots each launch a loopback server for the current
checkout. The OS assigns a free port unless a screenshot specifies `--port`.
The browser waits for that child to report a successful bind. An occupied
explicit port fails startup. This prevents one worker testing another
worker's checkout.

Both commands print a `[runtime]` JSON file path on stderr for each page.
The files live in `scratch/runtime/` inside that checkout. Group pages by
`runId`. Use `localFailures` and the ordered `events` to distinguish local
HTTP failures, external dependencies, console errors and uncaught exceptions.
A local request failure fails smoke even if the console text matches an
offline exception. The screenshot tool still captures broken states for
diagnosis. Its `failed` flag describes capture success.

The trace keeps at most 200 events and counts dropped entries. Times are
milliseconds. Elapsed time includes the configured wait. DOM readiness
and first contentful paint come from the browser. If the renderer fails
to respond within one second, the report records `timing` as `null`.
The JSON excludes response bodies, console text, raw request URLs and
query strings. Keep screenshots and full stderr local. Collect evidence
before removing a disposable worktree.

## Timezone: Jest runs in UTC — and why `.toISOString()` is a footgun

`package.json` sets **`TZ=UTC`** in the `test` script so all Jest tests run in
UTC regardless of the developer's local timezone. This eliminates a class of
flaky off-by-one failures that surface only in timezones east or west of UTC.

**The flip side: `make test`/CI are blind to timezone bugs.** Production
browsers here run **Asia/Shanghai (UTC+8)**. If a chart/data value is wrong in
the browser but every test is green, suspect the landmine below before
theorizing about the math. Worked example: the filtered-ticker appreciation
line spiked by the buy amount at every buy because `buildFilteredBalanceSeries`
keyed days via `toISOString()` (previous calendar day in UTC+8) while the
contribution series used local parsing — 2,644 UTC tests never saw it.

**You cannot switch timezones inside a Jest test.** Jest sandboxes
`process.env`, so `process.env.TZ = 'Asia/Shanghai'` in a test does **not**
change `Date` behavior (verified empirically — the assignment succeeds and does
nothing). The TZ is fixed when the worker process starts. So:

- To exercise a timezone bug, run the whole process in the target zone:
  `TZ=Asia/Shanghai npx jest <file>` (plain `npx jest` inherits your shell's
  UTC+8; `make test`/CI always run UTC).
- Regression tests for TZ bugs pass trivially under CI's UTC — say so in a
  comment so nobody "simplifies" them away
  (see "date alignment in UTC+ timezones" in `tests/js/transactions/chart_core.test.js`).

**The mirror-image landmine (bites UTC− zones: NYC/California):** constructing
with `Date.UTC(...)`/`new Date('YYYY-MM-DD')` and then reading **local** getters
(`getMonth()`, `setHours(0,0,0,0)`) lands on the previous day/month west of
UTC. The calendar page's month domain and `normalizeDateOnly` both had this.
Rule of thumb: pick ONE domain per value and stay in it — local-construct +
local-read (`parseLocalDate`/`toLocalIsoDate`), or UTC-construct + UTC-read.

**Fixing a domain mismatch: pick the direction from the CONSUMERS, not the
nearest line.** A mismatch has two valid fixes (flip the constructor or flip
the reader) and only one is right. Before changing either side, grep the module
for what the dates feed into — an explicit declaration like Cal-Heatmap's
`timezone: 'utc'` in the paint config, or sibling helpers' getters — and fix
the minority side toward that convention. Flipping the constructors on the
calendar page (whose consumer is UTC-declared) repaired UTC− browsers and
shifted the whole calendar a month back for UTC+ ones; the one-line correct fix
was the reader. Corollary for tests: **assert in the consumer's domain** —
those calendar tests asserted `getMonth()` (local) on dates consumed under
`timezone: 'utc'`, so they stayed green while the page regressed. And when
verifying a date UI in the browser, compare the rendered value to a computed
expectation ("rightmost month === current NY month"), not just "it rendered
without errors" — the regression was visible in a screenshot and got
rationalized away as no-change.
For date-handling changes, run `make test-tz` (full suite under
America/New_York and Asia/Shanghai; also part of `make precommit-fix`, so CI
fires the timezone regression tests too). For a scoped loop:
`TZ=America/New_York npx jest <file>`.

**Related dead ends:** `js/` modules can't be run with `node` directly — the
`@js/` import aliases only resolve via Jest's `moduleNameMapper` or the pages'
import maps, so write a scratch Jest test instead of `node --input-type=module`.
And `npx jest -t <pattern>` is a **regex** — a name containing `+` (e.g.
"UTC+ timezones") silently matches nothing unless escaped.

### The `.toISOString().split('T')[0]` landmine

**Never use `.toISOString().split('T')[0]` on a local `Date` to extract a
YYYY-MM-DD string.** `.toISOString()` outputs in UTC; if the `Date` was
constructed with local getters (e.g. via `parseLocalDate`), a timezone offset
shifts the UTC representation to the previous or next day:

```js
// BAD — drifts in non-UTC timezones:
const d = new Date(2024, 11, 31); // Dec 31 local midnight
d.toISOString().split('T')[0]; // "2024-12-30" in UTC+8!

// GOOD — always correct:
`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
// Or use toIsoDate() from js/utils/date.js (but note it also uses toISOString internally)
```

### Safe test Date construction

Don't use `new Date(isoStr).toLocaleString('en-US', { timeZone })` to create
"NY-aligned" dates for `isTradingDay` / `isMarketHoliday` tests. The
`toLocaleString` output is locale-dependent and the re-parse uses the system
timezone, producing wrong day-of-week in UTC+8.

Instead, construct dates directly with the local components you want to test:

```js
// BAD — double-parse, locale-dependent:
const july4 = new Date(
    new Date('2024-07-04T12:00:00-04:00').toLocaleString('en-US', {
        timeZone: 'America/New_York',
    })
);

// GOOD — explicit components, no ambiguity:
const july4 = new Date('2024-07-04T12:00:00');
```

### 21:00 ET overnight rollover in real-time tests

`realtimeData.js` and `dataService.js` key intraday dates via
`toLocalIsoDate(getEffectiveTradingDate(getNyDate()))`, which rolls forward to
the next calendar day during 21:00–23:59 ET Sun–Thu (02:00–05:00 UTC /
10:00–13:00 UTC+8). Tests asserting against the real-time date must compute it
through `getEffectiveTradingDate(getNyDate())` (never raw
`toLocaleDateString('en-CA', { timeZone: 'America/New_York' })`) and pin
rollover timestamps deterministically with `jest.useFakeTimers().setSystemTime(...)`.

### `jest.unstable_mockModule` is a no-op under `babel-jest`

Jest executes tests in CommonJS mode via `babel-jest`, so
`jest.unstable_mockModule(...)` silently does nothing (banned via
`no-restricted-syntax` in `eslint.config.cjs`). Use `jest.mock()` or
`jest.spyOn()` instead.

### Scratch files go in the artifact dir, not the repo root

When debugging, don't create `scratch.js` / `fix_*.js` in the repo root — ESLint
will flag them and they'll leak into git. Use the session artifact scratch
directory or a temp file outside the repo.

## `tests/js/transactions/terminal_core.test.js:400` is genuinely flaky (rAF vs setTimeout race)

Discovered by the StrykerJS dry run (2026-07-26): the test passes standalone
but flakes ~50% under Stryker's sandbox (passes 3/3 standalone; make/direct
runs split 3 pass / 2 fail). Root cause is a `requestAnimationFrame` vs
`setTimeout(0)` ordering race in the test, not in prod code. The mutation
scaffold mitigates with a documented single retry in `make mutate-js` and the
weekly workflow. Fixing the test properly is a separate test-only cleanup — if
you see this test fail intermittently anywhere else, this note is why.

## Partial Canvas 2D stubs in analysis tests

`mockCtx` in `tests/js/pages/analysis/lab.test.js` and `makeStubCanvas` in
`tests/js/pages/analysis/decisionChart.test.js` implement only a minimal subset of
`CanvasRenderingContext2D` (`beginPath`, `rect`, `stroke`, `fill` exist;
`strokeRect` is missing and `createLinearGradient` is omitted unless opted into).
Draw plot frames with `ctx.beginPath(); ctx.rect(...); ctx.stroke();` and guard
optional methods like `typeof ctx.createLinearGradient === 'function'` (or update
every affected test stub together).

## Python unit test network isolation

The [shared fixtures](../tests/python/conftest.py) block non-local calls through
Python’s `socket.socket.connect`, `connect_ex` and `socket.create_connection`.
Localhost and Unix sockets stay available. Explicit live integration tests
can opt out with `@pytest.mark.network` (registered in `pytest.ini`).

Native clients such as the `curl_cffi` backend of `yfinance` can make requests
outside those Python hooks. Stub each provider the test reaches. For ticker
sync tests, request `sync_sandbox` to use temporary files and offline providers.
A metadata stub alone still allows weekly history, filings and insider lookups.

When testing scripts via `runpy.run_path`, patching a previously imported
function does not intercept the freshly executed module — patch the underlying
client boundary (`requests.get`, `yfinance.Ticker`) instead.
