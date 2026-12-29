# Terminal commands vs. the initial data load (readiness gate)

## The race class

On `/terminal/` the input is interactive immediately, but
`js/pages/terminal/index.js` populates `transactionState` (`allTransactions`,
`portfolioSeries`, `runningAmountSeries`, FX maps…) asynchronously via
`loadTransactions()`. A command that loses this race does **not** error — it
renders a plausible empty state. Example: `p balance` printed
`(no data for selected range)` for both Contribution and Balance while the
chart looked fine (the chart re-renders after load via `filterAndSort('')` →
`chartManager.update()`; the printed text never does). The wrong text stays in
the scrollback forever.

## The gate

`js/transactions/state.js` exposes:

- `trackTransactionDataLoad(promise)` — registered once by page init
  (`trackTransactionDataLoad(loadTransactions())`). Settles even if the load
  fails, so awaiting can never hang a command.
- `isTransactionDataReady()` / `whenTransactionDataReady()` — sync check +
  awaitable. Default is "ready" when no load was registered (keeps tests and
  other pages unaffected).

**Rule:** a terminal command handler whose _output text_ reads
`transactionState` series must gate first, with feedback so the terminal
doesn't look frozen:

```js
if (!isTransactionDataReady()) {
    appendMessage('Loading portfolio data...');
    await whenTransactionDataReady();
}
```

`handlePlotCommand` (`js/transactions/terminal/handlers/plot.js`) is the
reference implementation. Regression test: `"waits for a pending initial data
load"` in `tests/js/transactions/terminal_plot.test.js` — pattern: register a
controlled promise, submit the command, assert the loading notice and the
_absence_ of the empty-state text, then resolve and assert the real summary.

The `stats` command handler is gated the same way (unit-level regression:
`"waits for a pending initial data load"` in
`tests/js/transactions/terminal/handlers/stats.test.js`, which stubs the
readiness helpers in the mocked `state.js`). No known remaining offenders —
apply the gate when adding any new handler whose output reads state series.

## Verifying the race in a live browser

`import('@js/transactions/state.js')` from the console (or preview eval)
resolves through the page's import map and returns the **same module instance**
the app uses. So you can reproduce the race deterministically on a fast local
server:

```js
const state = await import('@js/transactions/state.js');
let finish;
state.trackTransactionDataLoad(new Promise((r) => (finish = r)));
// run the command in the terminal → expect "Loading portfolio data..."
finish(); // → the correct summary appears once
```

## Realtime intraday merge (non-blocking)

Intraday quotes arrive on the cross-origin Worker chain (`fetchRealTimeData()` in `js/transactions/realtimeData.js`: holdings → prices → market ratios). Chart renderers must **not** block first paint on `fetchRealTimeData()`. Instead:

1. Load the static/historical payload immediately with `{ realtime: false, onRealtimeUpdate: () => chartManager.update() }` (or `chartManager.redraw()`).
2. `scheduleRealtimeSnapshotMerge` in `js/transactions/dataLoader.js` shares the singleton `fetchRealTimeData()` promise in the background, mutates the cached payload in-place, and triggers the repaint callback once resolved.
3. Terminal text snapshots (`getCompositionSnapshotLine`) call `loadCompositionSnapshotData()` without `{ realtime: false }` so text output awaits the merged point.

- **Portfolio & FX (`js/pages/terminal/index.js`):** Boot loads `portfolioSeries` with `{ realtime: false }`, then `fetchRealTimeData().then(...)` runs `mergeRealtimeIntoPortfolioSeries` and `mergeRealtimeIntoFxRates` and calls `chartManager.update()`.
- **Performance-derived (`performance`, `drawdown`, `rolling`, `volatility`, `beta`):** `loadPerformanceSeries` returns `performance_series.json` immediately (and `js/pages/terminal/index.js` idle-prefetches `ensurePerformanceSeries()` after boot), then runs `fetchRealTimeData()` + `_estimateRealtimePerformance` (checking the USD opening mark, `closingWeights` and `closingPrices` against the current basket and complete dated next-session quotes, keeping the result provisional) and `fetchRealtimeBenchmarks()` + `_mergeRealtimeBenchmarks` (fetching all 6 indices from the Worker `/quotes` endpoint with Yahoo's `000001.SS` alias for `^SSEC` and exchange-local quote dates) in the background and dispatches `performanceRealtimeUpdated` so `chartManager.update()` repaints if `^LZ` or any benchmark changed. `getContributionSummaryText()` (`plot balance` / `contribution` text summary) also awaits `ensurePerformanceSeries()` inside a `try/catch` when unfiltered so the `Appreciation` line shows `TWRR` without adding `contribution` to `chartNeedsPerformanceSeries()` (which avoids printing `"Loading performance data..."` in `plot.js`).
- **Snapshot figures (`composition`, `concentration`, `sectors`, `geography`, `marketcap`):** `load*SnapshotData` share `scheduleRealtimeSnapshotMerge` (category charts use `mergeRealtimeCategorySnapshot` + `fund_*` / `ticker_metadata.json` / `market_caps.json`).
- **PE & Yield (`pe.js`, `yield.js`):** `pe.js` scales realtime portfolio PE to the historical EPS basis and scales trailing/forward `^GSPC` benchmark P/E via `fetchRealtimeBenchmarks()` (`price / prevClose`); `yield.js` recomputes `forward_yield` and `market_value` via `mergeRealtimeIntoYieldData`.
- **Stats text (`stats return`, `stats cagr`, `stats ratio`):** `js/transactions/terminal/stats/static.js` awaits `ensurePerformanceSeries()` + `whenPerformanceRealtimeReady()` and formats `ANNUAL RETURNS`, `PERFORMANCE CAGR`, and `RISK RATIOS` (loading `data/rf_daily_rates.csv` for historical `^IRX` risk-free alignment and PSR/CAPM/Sortino parity with `calculate_ratios.py`) from `performanceSeries` using only published closes, excluding new indicative points and restoring the original close under any same-day index overlay, falling back to `annual_returns.txt` / `cagr.txt` / `ratios.txt` if unavailable.
- **Cache-invalidation contract for in-place realtime merges:** Any layer, pipeline, or derived-series cache sitting downstream of an in-place merge must either clear its cache inside the update callback or fingerprint the mutated tail (`length`, last entry/date/value, or FX rate) — object identity alone misses in-place updates. Specifically: `compositionStaticLayerCache` clears in `onRealtimeUpdate` and fingerprints `dates`/`total_values`/FX; `mergeRealtimeIntoFxRates` calls `clearFxRateCache()` and returns a new top-level map reference when any rate changes (so `getCachedSeriesData`'s `fxRef` busts); `contribution.js` `pipelineCache` tracks `yieldDataLength` and `yieldDataLast`.
