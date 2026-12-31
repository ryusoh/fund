# Liquid Glass Effects (terminal page)

> **"Caustics" names three different things in this repo** — disambiguate before
> diagnosing: (1) the refraction lens's `causticGain` rim brightening (this doc,
> `js/ui/liquidGlassRefraction.js`, all glass panes); (2) the painted caustic
> light ring inside the donut's shadow pass (`js/plugins/glass3dPlugin.js`,
> `drawShadow`, position page only). A third implementation, the `WebGLCaustics`
> fluid sim on the calendar zoom pane, was removed in 2026-08.

The "liquid glass" panes on `terminal/index.html` (the terminal, the chart card,
and the transaction table) are built from **three independent layers**. This doc
captures how they fit together and the hard-won gotchas — read it before touching
any `*GlassEffect*` / `*Refraction*` code so you don't re-derive them.

## Scope

`TableGlassEffect` (`tableGlassEffect.js`) is wired up on four `terminal/index.html`
selectors in `js/pages/terminal/index.js` (`glassTargets`: `.terminal`, `.chart-card`,
`#analysisSection`, `.table-responsive-container`) and on `position/index.html`'s
`.table-responsive-container`. Do not let terminal-specific options (e.g.
`TERMINAL_GLASS_MAGNIFICATION`) leak to other pages.

## What CSS alone can and can't do (read before "just do it in CSS")

CSS `box-shadow` + gradients can fake a **static** rim/top-light (the bottom row
of the table below) — fine for a flat bevel. They **cannot** reproduce **specular
lighting**: there is no surface-normal/light model in CSS, so a "glass pillow"
built from stacked gradients reads as cheap/tacky next to the real thing. Real
specular/refraction needs an actual model — **SVG filter** (`feSpecularLighting`,
`feDisplacementMap`), **WebGL**, or **Canvas**. If the goal is convincing glass,
reach for those layers below, not more gradient layers. (Cautionary tale: the
calendar DOM-renderer tried to match the SVG glass in pure CSS and failed the
eye test — see `docs/ui/calendar-renderer-migration.md`.)

## The three layers

| Layer                                                                                                | File                                                 | Tech                                                                | Browser support                                            |
| ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------- | ------------------------------------------------------------------- | ---------------------------------------------------------- |
| Backdrop refraction (the real lens: Snell shift, Abbe dispersion, caustics, interior magnification)  | `js/ui/liquidGlassRefraction.js`                     | SVG `backdrop-filter: url(#…)` with `feImage` + `feDisplacementMap` | **Chromium only** (gated by `supportsSvgBackdropFilter()`) |
| Decorative overlay (thin-film oil iridescence, rim glow, mouse spotlight)                            | `js/ui/tableGlassWebGL.js`                           | WebGL fragment shader                                               | WebGL                                                      |
| Decorative overlay (electric trails, particles, reflection sweep, ambient glow, row hover spotlight) | `js/ui/tableGlassEffect.js`                          | Canvas 2D                                                           | all                                                        |
| Static rim/top-light (bevel highlight, occlusion edges, slab depth)                                  | `css/terminal/{terminal,table,chart}.css` box-shadow | CSS                                                                 | all                                                        |

`TableGlassEffect` owns the Canvas 2D layer and the refraction lens. It creates
the WebGL overlay on the first row highlight. Panes without data rows never
allocate one. Static glass repaints on resize, input and context restoration,
then stops once the spotlight settles or fades.

## Config knobs

All in `js/config.js`:

- `TABLE_GLASS_EFFECT` / `PIE_CHART_GLASS_EFFECT` — per-pane effect settings; `.refraction` holds the lens params (`bezelWidth`, `thickness`, `ior`, `abbeNumber`, `dispersionGain`, `causticGain`, `magnification`, `magnificationPower`).
- `TERMINAL_GLASS_MAGNIFICATION` — the interior "bulge" strength, applied **only** to the terminal panes. Kept out of `TABLE_GLASS_EFFECT.refraction` (which defaults `magnification: 0`) so the donut (`DONUT_REFRACTION`) and calendar (`CALENDAR_ZOOM_REFRACTION`) lenses, which spread that object, stay unmagnified.

## Gotchas (each one cost a debugging round-trip — respect them)

1. **The SVG filter region is the element's _border-box_.** Build the displacement
   map from `offsetWidth`/`offsetHeight`, **not** `clientWidth`/`clientHeight` —
   the latter exclude the scrollbar gutter, so on a scrollable pane (the table)
   the map is narrower than the painted region and `feImage` stretches it,
   shifting the caustic rim off the right/bottom edge.
   Pinned by: `builds the lens at the border-box…` test.

2. **Displacement must sample _inward_ (toward the pane centre).** A pixel that
   samples _outside_ the element renders transparent (`feDisplacementMap` has no
   edge clamp). Outward displacement ⇒ a transparent ring.

3. **Keep ONE displacement stage reading `SourceGraphic`.** Chrome's
   `backdrop-filter` drops the trailing (right/bottom) edges to **transparent**
   when a displacement reads a _displaced intermediate_ instead of `SourceGraphic`
   directly (a chained `feImage → feDisplacementMap → feDisplacementMap`). This is
   why interior magnification is **folded into the single rim displacement map**
   rather than run as its own pass. Do not reintroduce a chained pass.
   Pinned by: `magnification stays a single displacement stage reading SourceGraphic`.

4. **Magnification tapers to ~0 at the rim.** The bulge uses a `sin(π·s)` hump
   over the superellipse distance `s` (0 at centre, 1 at rim), so it peaks in the
   interior and vanishes at the edge — keeping the rim covered (see #2/#3).
   Pinned by: `tapers to ~zero added shift at the rim…`.

5. **The normalisation (`maxShift`) cancels out of the per-channel scale.** Widening
   it to fit the folded bulge leaves the rim refraction and chromatic dispersion
   numerically unchanged — folding magnification in is safe by construction.

6. **Position donut slices must remain translucent (`≤ 0.45`, synced with `pieChartGlassEffect.opacity`).**
   The `DONUT_REFRACTION` lens sits under the pie chart canvas (`fundPieChart`).
   If slice background colors use high alpha (e.g. `0.9`), the slices render
   opaque dark grey and completely occlude the underlying refraction lens and background
   photo with no thrown error. Always derive slice alpha from `window.pieChartGlassEffect.opacity`
   and keep active chart dataset colors synced on resize.

7. **Donut slice dividers come from `customArcBordersPlugin`, not the dataset border.**
   Chart.js strokes each arc (outer ring + radial seams + inner ring) in a single
   `borderColor`/`borderWidth` style, so "restoring" a dataset border to bring back
   slice dividers also paints a uniform bright ring around the cutout and outer edge,
   breaking glass coherence. Keep the dataset at `borderColor: 'transparent',
borderWidth: 0` (`updateTableAndPrepareChartData` in `dataService.js`) and style
   the two parts separately via `options.plugins.customArcBorders` in
   `allocationChartManager.js`: `width`/`color` paint subtle inner/outer rings
   (`PIE_CHART_GLASS_EFFECT.borders.arcWidth`/`arcColor`), while
   `dividerWidth`/`dividerColor` draw the radial seam lines
   (`CHART_DEFAULTS.BORDER_WIDTH`/`BORDER_COLOR`).
   Pinned by: `should keep dataset arc borders transparent…` (dataService.test.js),
   `should overdraw the inner/outer arc rings…` (allocationChartManager.test.js),
   `should draw a radial divider line at each slice seam…` (customArcBordersPlugin.test.js).

8. **Every WebGL surface must handle context loss/restoration and pause while hidden.**
   Backgrounded Chrome tabs evict WebGL contexts (`CONTEXT_LOST_WEBGL`). Every
   non-vendor module creating a WebGL context (`thinFilmPlugin.js`,
   `tableGlassWebGL.js`, `quantum_renderer.js`) must listen for `webglcontextlost`
   with `event.preventDefault()`, rebuild or resize on `webglcontextrestored`,
   guard draws/resizes with `isContextLost()`, never throw out of a Chart.js
   hook on shader/program failure, and remove listeners before calling
   `WEBGL_lose_context.loseContext()` during teardown. Continuous `rAF` loops
   (`TableGlassEffect.startLoop`, `glass3dPlugin`, `waveAnimationPlugin`,
   `quantum_shader`) must skip work and reset `lastTime` while `document.hidden`
   is true. The position donut creates its overlay on the first slice
   highlight and clears it once at the end of the fade. Its glass and wave
   animations pause after 30 seconds without input and resume on interaction
   or tab return. Scheduled data refreshes still update the chart while idle.
   Pinned by: `tests/js/ui/webglContextGuard.test.js` plus the context-loss
   tests in `thinFilmPlugin.test.js`, `tableGlassWebGL.test.js`,
   `tableGlassEffect.test.js`, and `quantum_shader.test.js`.

## How to change it safely

1. Edit the math in `liquidGlassRefraction.js` (pure functions: `buildDisplacementMap`, `refractionShift`, `dispersionRatios`, …).
2. Run the unit tests: `npx jest tests/js/ui/liquidGlassRefraction.test.js`. They pin the invariants above — keep them green.
3. **Verify visually** — these are Chromium-only and the unit tests cannot see a
   transparent edge or a misaligned rim. Capture a headless screenshot and look at
   all four edges of each pane:

    ```sh
    make screenshot URL=/terminal/
    make screenshot URL=/position/
    ```

    It prints the PNG path (under `screenshots/`, gitignored). The **terminal panes
    and position table are hidden until triggered**, so reveal them first:

    ```sh
    make screenshot URL=/terminal/ ARGS='--type transaction'    # reveals the table (toggle)
    make screenshot URL=/terminal/ ARGS='--type "plot balance"' # reveals the chart (plot needs a subcommand)
    make screenshot URL=/terminal/ ARGS='--type reset'          # reveals both
    make screenshot URL=/position/ ARGS='--click "#fundPieChart"' # reveals position table
    ```

    Note: `--type` runs a real terminal command, so use the actual command names
    from `help` — e.g. `all` only clears filters and does **not** show the table;
    bare `plot` does nothing without a subcommand.
