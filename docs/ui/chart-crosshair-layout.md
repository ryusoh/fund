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
