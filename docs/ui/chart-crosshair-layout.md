# Transaction chart crosshair: the layout contract

The hover crosshair (line, dots, tip pane) is drawn by **one** consumer —
`drawCrosshairOverlay()` in `js/transactions/chart/interaction.js` — for **every**
chart. Each renderer under `js/transactions/chart/renderers/` is a **producer**: it
builds a `chartLayouts[key]` object and hands it to the consumer. The consumer reads
fields **by name**. A renderer that omits a field doesn't crash — the value silently
degrades. That is the trap this doc exists to prevent.

## Where the crosshair paints: `#runningAmountOverlay`

`drawCrosshairOverlay(ctx, layout)` paints into `#runningAmountOverlay` whenever that
canvas is registered: `syncCrosshairOverlay()` in `js/transactions/chart.js` sizes it
to the chart canvas on every render and `setCrosshairOverlayCanvas()` stores it. The
overlay is a transparent canvas stacked over `#runningAmountCanvas` (same CSS box,
`pointer-events: none`), so the pointer handlers keep binding to the chart canvas.

Renderers still call `drawCrosshairOverlay(ctx, layout)` with their chart `ctx`; when
the overlay exists that argument is ignored and the chart canvas is left untouched.
That is what makes a pointer move cost a handful of strokes instead of a full chart
re-render and re-raster (`paintCrosshair()` on the chart manager paints only the
overlay, and only falls back to `redraw()` when the page has no overlay canvas).

Rules that follow from this:

- Anything that depends on `crosshairState` belongs inside `drawCrosshairOverlay()`
  (hover dots, tip pane, range band). Drawing it straight onto the chart `ctx` would
  bake a stale crosshair into the chart bitmap, which is no longer repainted on hover.
- Every renderer must keep calling `drawCrosshairOverlay()` at the end of its draw —
  it is also the hook that refreshes the overlay when the chart re-renders.
- The overlay is cleared when the layout is missing or the crosshair is inactive, so a
  stale crosshair cannot outlive the chart it was drawn for.

## What repaints, when — the cost model

The overlay owns **both** per-frame visuals: the crosshair and the glow halo. The chart
canvas is a static bitmap between content changes.

| Trigger                                                       | Repaints                             |
| ------------------------------------------------------------- | ------------------------------------ |
| pointer move / drag / leave                                   | overlay canvas only (~10 canvas ops) |
| content change (`update()`, data load, resize, legend toggle) | full chart, then the overlay         |
| glow-trail animation frame                                    | overlay canvas only (halo replay)    |

The glow-trail animation (`ANIMATED_LINE_SETTINGS` + `advance*Animation()` in
`js/transactions/chart/animation.js`) used to schedule a `chartManager.redraw()` every
frame, re-rasterizing a 1–2 MP canvas behind CSS filters at animation rate. Now a
renderer calls `drawSeriesGlow()` once per render, which paints the static tail on the
chart canvas and **registers** the series endpoint; the animator's loop calls
`chartManager.paintGlow()`, and `drawCrosshairOverlay()` replays the halo on the overlay
via `setCrosshairOverlayGlowPainter()`. Charts with a glow renderer: `contribution`
(balance), `performance`, `drawdown`, `beta`, `fx`, `yield`, `pe`, `concentration`.
`composition`, `sectors`, `geography`, `marketcap`, `rolling`, `volatility` never paint
between content changes.

Rules that follow from the cost model:

- Hovering must never be added to the list of full-repaint triggers. If a hover-driven
  visual needs more than the overlay can hold, extend `drawCrosshairOverlay()`; do not
  call `chartManager.redraw()` from a pointer handler.
- Per-frame work belongs on the overlay. Never put a CSS `filter` on `.chart-overlay`
  (the `#runningAmountCanvas` drop shadow is fine — that canvas repaints per content
  change): a full-layer blur on a 2 MP transparent surface re-runs on every glow frame.
  Removing it measured 17 → 30 fps for a glow chart at a 390x844 viewport.
- The ambient glass overlay (`js/ui/tableGlassEffect.js`) paints its own canvas every
  frame; it is capped to ~30 fps at the mobile breakpoint so it does not stack with the
  chart's animation cost.

## Verify the layer with `make chart-crosshair-check`

`tests/browser/check_chart_crosshair.mjs` opens every `plot <chart>` in headless Chromium,
hovers it, and fails unless the overlay exists, is box-aligned over the chart canvas,
`position: absolute`, `pointer-events: none`, has painted pixels, the DOM tooltip listed
series rows, and a chart that is render-free at rest started zero chart renders while
hovering. The gate measures idle renders from each chart's own behaviour instead of
hardcoding a list — and it counts full-canvas clears, not bitmap hashes, because
rasterization lands on its own schedule.

```bash
make chart-crosshair-check                      # every plot subcommand (~60s)
make chart-crosshair-check ARGS="--only balance,pe --measure"
make chart-mobile-check                         # the swipe path (~30s)
```

`--measure` also prints the per-frame canvas op count and the CDP main-thread
`TaskDuration` share at idle vs hovering — the numbers to quote in a perf change. Use
the `TaskDuration` share, not the frame rate: headless software raster makes fps noisy.

The gate runs in the `page-smoke` CI job, which already installs Chromium. That job also
runs `make chart-data-fixtures` first: the charts above read `data/output/figures/*.json`,
which is gitignored pipeline output, but every input to those generators is tracked, so
the fixtures are rebuilt offline in ~2s and all 19 charts are checked. CI passes
`--require-data`, so a missing fixture fails the job instead of quietly skipping charts.

On a checkout without the fixtures the gate reports `SKIP` instead of failing: either
`missing fixture: <url> (404)`, or `chart rendered empty` when the loader had already
cached the failed fetch. A blank chart that also raised a JS error still fails — that is
the "plot broke before drawing" case.

### The mobile path has its own gate

Below 768px the terminal is hidden and charts switch by touch swipe
(`js/pages/terminal/mobileControls.js`), so the `plot` handler — and anything it loads
on the way in — is bypassed. `tests/browser/check_chart_mobile.mjs` (`make chart-mobile-check`)
runs at 390x844 with touch enabled, swipes through all 19 plot charts and every valuation
chart, then uses real CDP gestures to check discrete valuation horizon switching,
long-press labels at both horizons, every plot-range/valuation-horizon pairing, and
ordinary swipe navigation. It fails if a chart paints nothing, the
wrong pane is visible, a swipe leaves the active chart unchanged, or a page error fires.
Direct DOM `Event` dispatch covers handler logic but not native hit targeting or delivery;
use this browser gate for canvas gesture changes. A blank chart is only a `SKIP` when a
`/data/` request 404ed; the lazy
`performanceSeries` charts read committed data, so a blank one there is always a failure.
Charts that need a lazy series must go through
`js/transactions/chart/dataRequirements.js` (`ensureChartData`), which is the same gate
the `plot` handler uses.

## The stacked-area family (composition / sectors / geography / marketcap)

These four share the absolute-vs-percent code path in the consumer. Their layout
object **must** carry all of:

| Field                                                   | Consumed for                                                      |
| ------------------------------------------------------- | ----------------------------------------------------------------- |
| `series[].getValueAtTime(time)`                         | per-series value at hover (abs currency in abs mode, % in % mode) |
| `valueMode`                                             | `'absolute'` vs `'percent'` branch                                |
| `percentSeriesMap`                                      | per-ticker `%` arrays, **parallel to `dates`**                    |
| `dates`                                                 | time axis the `percentSeriesMap` interpolator is built from       |
| `getTotalValueAtTime`                                   | denominator for the abs→% fallback                                |
| `stackMaxValue`                                         | Y-band hit-testing in `findHoveredHolding`                        |
| `chartBounds`, `xScale`, `yScale`, `minTime`, `maxTime` | geometry                                                          |

`sectors.js`, `geography.js`, and `marketcap.js` all include `dates`. `composition.js`
once **didn't** — that was the bug below. When adding a 5th stacked chart, copy the
layout block from a sibling, not from `composition.js`'s git history.

## Gotcha: a missing field reads as a legitimate `0`, not an error

In absolute mode the tip pane shows `$value (percent%)`. The percent is interpolated:

```js
const dates = layout.dates || []; // undefined → []
const timePoints = new Array(dates.length); // length 0
interpolator = createTimeInterpolator(timePoints); // createTimeInterpolator([]) → () => null
percentValue = interpolator(time) ?? 0; // null ?? 0  →  0
```

So **abs values render correctly while every percentage collapses to `0.00%`** — the
symptom looks like a math bug but is really a missing-field bug. `createTimeInterpolator`
returns `() => null` for empty input, and `null ?? 0` swallows it.

The consumer is now defensive: the `percentSeriesMap` branch is guarded by
`Array.isArray(layout.dates) && layout.dates.length > 0`, so a renderer that forgets
`dates` falls back to `holding.value / getTotalValueAtTime * 100` (correct, just not
interpolated between data points) instead of emitting `0`. Keep that guard — it's the
backstop against this whole class of parity drift.

## Unit-testing `drawCrosshairOverlay` without a real canvas

You don't need a chart or jsdom canvas. Capture the snapshot and stub the 2D context:

```js
import {
    drawCrosshairOverlay,
    crosshairState,
    setCrosshairExternalUpdate,
} from '@js/transactions/chart/interaction.js';

let captured;
setCrosshairExternalUpdate((snapshot) => {
    captured = snapshot;
});
crosshairState.active = true;
crosshairState.hoverTime = someTime; // match a `dates` entry for an exact value
crosshairState.hoverY = 100;

drawCrosshairOverlay(ctxStub, layout); // ctxStub = no-op save/restore/arc/fillText/...
// measureText: () => ({ width: 10 })
const aapl = captured.series.find((s) => s.key === 'AAPL');
expect(aapl.percent).toBeCloseTo(55);
```

Worked example: `tests/js/transactions/chart/composition_crosshair_percent.test.js`.
Reset `crosshairState` and call `setCrosshairExternalUpdate(null)` in `afterEach` — the
state and the external-update hook are module-level singletons shared across tests.

With no overlay canvas registered (the jsdom default) `drawCrosshairOverlay` paints
onto the `ctxStub` you pass in, so these tests keep working. To check the overlay
routing itself, register a second stub with `setCrosshairOverlayCanvas(canvas)` and
assert the chart-context stub received no drawing calls — `tests/js/transactions/chart/chart_overlay_layer.test.js`
does exactly that.
