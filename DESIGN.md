---
version: alpha
name: Fund Dashboard
description: Dark-only, high-density Bloomberg-inspired financial dashboard with Apple dark-mode surfaces and Chromium liquid-glass terminal panes.
colors:
    primary: '#f0b90b'
    secondary: '#64b5f6'
    tertiary: '#34a853'
    error: '#ea4335'
    neutral: '#8b949e'
    surface: '#05070d'
    on-surface: '#c9d1d9'
    surface-canvas: '#000000'
    label-primary: 'rgba(255, 255, 255, 0.85)'
    label-secondary: 'rgba(235, 235, 245, 0.6)'
typography:
    headline-md:
        fontFamily: 'JetBrains Mono'
        fontSize: 16px
        fontWeight: 700
        lineHeight: 1.3
        letterSpacing: 1px
    body-md:
        fontFamily: 'JetBrains Mono'
        fontSize: 12px
        fontWeight: 400
        lineHeight: 1.5
    body-sm:
        fontFamily: 'JetBrains Mono'
        fontSize: 11px
        fontWeight: 400
        lineHeight: 1.4
    label-md:
        fontFamily: 'JetBrains Mono'
        fontSize: 12px
        fontWeight: 600
        lineHeight: 1.3
        letterSpacing: 0.08em
    label-sm:
        fontFamily: 'JetBrains Mono'
        fontSize: 10px
        fontWeight: 600
        lineHeight: 1.3
        letterSpacing: 0.6px
    data-row:
        fontFamily: 'JetBrains Mono'
        fontSize: 10.5px
        fontWeight: 400
        lineHeight: 1.4
spacing:
    xs: 4px
    sm: 8px
    md: 16px
    lg: 24px
    dock-padding: 3px
    pane-padding: 16px
    card-padding-x: 24px
    card-padding-y: 22px
    table-cell-x: 16px
    table-cell-y: 7px
    terminal-cell-x: 6px
    terminal-cell-y: 4px
    breakpoint-mobile: 768px
    breakpoint-desktop-table: 1024px
    container-max-width: 900px
rounded:
    xs: 2px
    sm: 4px
    dock: 6px
    md: 8px
    lg: 16px
    xl: 18px
    full: 9999px
components:
    nav-dock:
        backgroundColor: '{colors.surface-canvas}'
        textColor: '{colors.label-primary}'
        typography: '{typography.body-md}'
        rounded: '{rounded.dock}'
        padding: '{spacing.dock-padding}'
    terminal-pane:
        backgroundColor: '{colors.surface}'
        textColor: '{colors.on-surface}'
        typography: '{typography.body-md}'
        rounded: '{rounded.lg}'
        padding: '{spacing.pane-padding}'
    chart-card:
        backgroundColor: '{colors.surface}'
        textColor: '{colors.on-surface}'
        typography: '{typography.body-md}'
        rounded: '{rounded.xl}'
        padding: '{spacing.card-padding-y}'
    analysis-pane:
        backgroundColor: '{colors.surface}'
        textColor: '{colors.on-surface}'
        typography: '{typography.body-md}'
        rounded: '{rounded.xl}'
    content-block:
        backgroundColor: '{colors.surface-canvas}'
        textColor: '{colors.label-primary}'
        typography: '{typography.body-md}'
        rounded: '{rounded.md}'
    table-header:
        backgroundColor: '{colors.surface}'
        textColor: '{colors.neutral}'
        typography: '{typography.label-sm}'
    position-table-header:
        backgroundColor: '{colors.surface-canvas}'
        textColor: '{colors.label-secondary}'
        typography: '{typography.label-md}'
---

# Fund Dashboard Design System

## Overview

This repository is a static vanilla-JS/CSS personal fund dashboard (no build step) serving four visual pages: `/` (landing), `/position/` (allocation donut and holdings table), `/calendar/` (return heatmap), and `/terminal/` (interactive transaction terminal, charts, and valuation decision pane).

The visual identity pairs **Bloomberg-terminal density** (flat monospace typography, hairline dividers, zero ornamental chrome, single gold attention accent) with **Apple dark-mode glass surfaces** over deep photographic backgrounds. Every screen is dark-only and prioritizes scan speed over decoration.

## Colors

All semantic color tokens originate in `css/terminal/base.css` and are mirrored for Canvas/Chart.js rendering in `js/config.js` (`COLORS`, `CHART_DEFAULTS`, `COLOR_PALETTES`). Keep CSS and Canvas values synchronized.

- **Primary (`#f0b90b`, `--primary-color`):** Gold accent reserved exclusively for active state, attention flags, section titles, and selected items (`--hover-bg: rgba(240, 185, 11, 0.15)` for hover wash). Never use gold as a decorative fill.
- **Secondary (`#64b5f6`, `--blue-color`):** Informational accents and neutral technical highlights.
- **Tertiary / Positive (`#34a853`, `--green-color`, `COLORS.POSITIVE_PNL`):** Bullish states, gains, `BUY`/`ADD` verdicts, and the terminal prompt user prefix.
- **Error / Negative (`#ea4335`, `--red-color`, `COLORS.NEGATIVE_PNL`):** Bearish states, losses, overdue/broken thesis warnings, and `TRIM`/`SELL`/`AVOID` verdicts.
- **Neutral (`#8b949e`, `--muted-text`):** Secondary metadata, column headers, axis captions, and inactive legends.
- **Surfaces & hairlines:** `#000000` page canvas, `#05070d` terminal base (`--bg-color`), `rgba(13, 18, 30, 0.78)` panel backing (`--panel-bg`), `rgba(30, 30, 33, 0.4)` fluid glass base, `rgba(44, 44, 46, 0.9)` fallback card, `rgba(109, 121, 155, 0.35)` primary hairline (`--border-color`), `rgba(109, 121, 155, 0.16)` row separator, and `rgba(255, 255, 255, 0.06)` glass edge (`--glass-border`).
- **Chart lines & palettes (`css/terminal/base.css`, `js/config.js`):** `--contribution-line: #b3b3b3`, `--portfolio-line: #7a7a7a`, neutral grayscale ramp (`#2B2B2B`–`#BDBDBD`) for allocation donut slices (`PIE_CHART_SLICE_COLORS`), and deep-space blue hues (`COMPOSITION_CHART_COLORS`) for stacked composition series.

## Typography

- **Primary UI & Data (`JetBrains Mono`):** Self-hosted WOFF2 (`100`, `400`, `800` + italics) loaded in `css/base.css` and `css/terminal/base.css`, falling back to Apple/system sans (`-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif`).
- **Numeric alignment:** Use `font-variant-numeric: tabular-nums` on every financial figure, percentage, and decision-board column so values align vertically during live refreshes.
- **Hierarchy:** `16px` bold uppercase gold titles (`1px` tracking) for pane headers; `12px` (`line-height: 1.5`) for terminal and analysis body text; `10px`–`11px` compact rows for transaction tables; uppercase `0.75em` (`0.08em` tracking) muted headers on `/position/` tables.
- **Icons:** Embedded Font Awesome 4.7.0 subset (`FundIcons` base64 WOFF) to avoid external icon font requests.

## Layout

- **Page-scoped layouts (strict isolation):**
    - `/` (`css/main_index.css`): Full-viewport dark backdrop (AVIF/WebP/JPEG on desktop, ambient video on `<= 768px`) with fixed bottom navigation footer.
    - `/position/` (`css/layout.css`, `css/table.css`): Centered `1:1` donut container (`max-width: 400px` desktop, `min(80vw, 360px)` mobile) paired with a `.content-block` holdings table (`max-width: 900px`) that starts hidden (`display: none`) until toggled from the donut center.
    - `/calendar/` (`css/calendar.css`): Vertically centered heatmap container with horizontal scroll on narrow viewports.
    - `/terminal/` (`css/terminal/*.css`): Stacked desktop panes separated by `24px` vertical gaps; `.chart-card` and `#analysisSection` clamp height to `max(320px, min(clamp(320px, 50vh, 480px), calc(100vh - 260px)))` — the `320px` floor keeps a usable plot on short viewports (`max-height: min(560px, 62vh)` on `.analysis-pane`).
- **Breakpoints:** `768px` separates mobile and desktop across every page (`.terminal` is hidden below `768px`, and mobile inputs force `16px` font size to prevent iOS Safari zoom). The split is width-only — a landscape phone (≥`769px` wide) gets the desktop pane stack — which is why the chart and analysis panes keep a `320px` height floor on short viewports. `1024px` expands `/position/` tables to full intrinsic width.
- **Content alignment (mobile):** The fixed docks are the horizontal reference. `--dock-inset` (`20px`, `css/container.css`) is the canonical gutter for the nav (right) and currency (left) docks, and mobile content wrappers derive from it — `.content-block` on `/position/` (the table) and `.transaction-container` on `/terminal/` (terminal, chart and table panes) — so pane borders share the chrome's left and right lines. Safe-area insets add to the gutter on both edges.
- **Safe areas:** Separate backdrop painting from content clearance. Static mobile background images belong on the root `html` canvas, which covers the full PWA viewport; the main-page `.video-background` extends through the top and bottom insets with negative `env(safe-area-inset-*)` offsets inside `@supports`. Content margins and viewport-height calculations do not paint a backdrop. Fixed docks (`top: calc(16px + env(safe-area-inset-top))`, `right`/`left: calc(var(--dock-inset) + env(safe-area-inset-*))`), mobile containers, and overscroll guards continue to use the relevant insets.
- **Cross-Document View Transitions (`css/container.css`):** `@view-transition { navigation: auto; }` keeps `.nav-container` (`main-nav`), `#currencyToggleContainer` (`currency-toggle`), `footer` (`site-footer`), and `.custom-cursor--wrapper` (`custom-cursor`) snapped in place (`0s`) while cross-fading `root` over `0.18s`, disabled under `prefers-reduced-motion: reduce`.

## Elevation & Depth

Depth is conveyed through **translucent glass layering and optical refraction**, never flat opaque light cards:

- **Terminal panes (`.terminal`, `.chart-card`, `.table-responsive-container`, `#analysisSection`):** Three-layer liquid glass system documented in `docs/ui/liquid-glass.md`:
    1. Chromium-only SVG `backdrop-filter: url(#...)` refraction lens (`js/ui/liquidGlassRefraction.js`).
    2. WebGL thin-film iridescence and spotlight shader (`js/ui/tableGlassWebGL.js`) plus Canvas 2D ambient trails (`js/ui/tableGlassEffect.js`).
    3. CSS static volumetric sheen (`rgba(30, 30, 33, 0.4)` base, `160deg` specular wash gradient, `backdrop-filter: blur(24px|36px) saturate(180%)`, and inset catchlight/occlusion `box-shadow` with `border: none` to prevent Safari backdrop bleed).
- **Floating Chrome ("The Obsidian Monolith", `css/container.css`, `css/toggle.css`):** Compact top-right `.nav-container` and symmetric top-left `#currencyToggleContainer` docks (`rgba(50, 50, 50, 0.4)`, `backdrop-filter: blur(10px)`, `box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3)`), with `rgba(0, 0, 0, 0.5)` active pill backing and `rgba(40, 40, 40, 0.6)` on `/calendar/`.
- **Non-terminal containers (`.content-block` on `/position/`):** Uses the CSS fluid-glass base (`blur(24px) saturate(180%)`) without the terminal-only JS refraction stack.
- **Custom cursor (`css/cursor.css`):** `20px` `#fff` `mix-blend-mode: difference` ring (`scale(3)` on hover) with `view-transition-name: custom-cursor` so it persists cleanly across page navigations.
- **Focus visibility:** Keyboard focus uses a `2px solid rgba(255, 255, 255, 0.5)` inset outline (`outline-offset: -2px`) matching the container's radius.

## Shapes

- **Glass panes:** `16px` radius on `.terminal` and `.table-responsive-container`; `18px` radius on `.chart-card` (charts and analysis pane).
- **Standard cards & docks:** `8px` radius on `.content-block`, scrollbars, and calendar focus rings; `6px` on `.nav-container` and `#currencyToggleContainer`.
- **Micro-elements:** `4px` on active dock buttons and focus outlines/inputs; `2px` on compact progress tracks (`.val-spark-track`, `.mini-bullet-track`); `50%` on sparkline dots and the custom cursor ring.

## Components

- **Navigation & Currency Docks (`.nav-container`, `#currencyToggleContainer`):** Fixed `top: 16px` horizontal pill bars (`right: var(--dock-inset)` nav, `left: var(--dock-inset)` currency, `3px` padding, `6px` radius, `30px × 30px` icon buttons with `4px` active radius) matching the shared cross-site dock layout. The `--dock-inset` gutter (`20px`) is defined once in `css/container.css`; content panes reference it rather than repeating literals.
- **Terminal Pane (`.terminal`):** `16px` radius, `16px` padding, `270px` scrollable output history (`170px` mobile), green bold prompt prefix (`.prompt-user`), transparent borderless mono input (`.terminal-input`).
- **Chart Card & Analysis Pane (`.chart-card`, `.analysis-pane`):** `18px` radius, `22px 24px 26px` padding, flex column layout (`min-height: 0` on children so canvases never overflow the `320px` desktop floor). The analysis pane houses the single-ticker Decision Chart; the Portfolio Decision Board is terminal text (`docs/ui/analysis-ui.md`).
- **Terminal Canvas Charts (`#runningAmountCanvas`, `#decisionChartCanvas`):**
    - **Fills & depth:** Derive area/band fills from deep low-luminance bases (`COMPOSITION_CHART_COLORS` or `~0.55×`-darkened `css/terminal/base.css` semantic tokens) at `0.26–0.50` alpha — never faint `< 0.15` washes of bright badge hexes.
    - **Frame & edge clamping:** Stroke a `1px` `rgba(128, 128, 128, 0.5)` 4-sided outer plot rectangle around `(plotLeft, plotTop, plotWidth, plotHeight)` and clamp band/area polygons edge-to-edge (`plotLeft` → `plotRight`) so sparse weekly dates never leave an unfilled sliver against the border.
    - **Lines, grid & typography:** Use `1px–1.5px` strokes with left-to-right luminance gradients (`BENCHMARK_GRADIENTS` or alpha ramps), white-alpha grid/dividers (`0.08` horizontal, `0.15–0.25` vertical), and `11px` desktop / `9px` mobile `JetBrains Mono` axis labels (`core.js` parity).
    - **Minimalist chrome.** Show the active time window and scale the plot to its visible data. Tie price markers to their exact levels with short guides. Keep explanations, scale caveats and distant projections in the terminal summary. Preserve accessible descriptions when removing visible headings or legends.
    - **Desktop readings.** Reuse the panel from `plot performance` and `plot pe`, including its glass, dots, type and bottom rule. Show a date, short labels and values. Align unequal columns by their last rows. Use one column for sparse data. Separate related prices with slashes on one line. If space runs out, keep the low, middle and high prices, then stack whole groups. Keep the plot intact and the text at its regular size. Touch and mobile views omit the floating panel.
- **Holdings & Transaction Tables:** Borderless cells separated only by subtle bottom hairlines (`rgba(109, 121, 155, 0.16)`–`0.35`), sticky headers on scrollable terminal tables, tabular numerals, and right-aligned numeric columns.
- **Verdict Badges & Spark Bars (`.analysis-pane`):** Semantic tone classes (`.tone-green`, `.tone-gold`, `.tone-red`, `.tone-muted`) mapped strictly to `css/terminal/base.css` variables, paired with compact `6px`-tall horizontal tracks.

## Do's and Don'ts

- **Do** reuse the existing tokens in `css/terminal/base.css` and `js/config.js` instead of introducing new hex colors or parallel palettes.
- **Do** keep page-scoped styles isolated — terminal liquid-glass CSS/JS must never leak onto `/position/` or `/calendar/`.
- **Do** pair every semantic color with a text label or numeric sign (`+`/`-`, `BUY`/`HOLD`/`TRIM`) — never rely on color alone.
- **Do** keep every number drawn on a Canvas duplicated in accessible DOM text (or `aria-label`) and render canvases at DPR resolution.
- **Do** measure hidden `/position/` table geometry only on reveal (e.g., via `ResizeObserver`), since `.content-block` starts `display: none`.
- **Don't** try to fake specular glass lighting with stacked pure-CSS gradients; use or leave intact the SVG/WebGL/Canvas stack documented in `docs/ui/liquid-glass.md`.
- **Don't** add physical CSS `border` rules on `backdrop-filter` glass panes (use inset `box-shadow` rims to avoid Safari bleed artifacts).
- **Don't** introduce light mode, extra font families, or build-step CSS frameworks (e.g., Tailwind).
- **Do** compare the same hover state with an ordinary chart on the current revision. Check uneven columns, decimal prices and a single reference at the narrowest desktop width (769px) and on a wide screen. Measure row heights and the gap above the bottom rule. A panel can fit while its prices wrap. Run `make analysis-layout-check` for the [Decision Chart](docs/ui/analysis-ui.md).
- **Don't** change visual defaults (glass parameters, lighting, layout spacing) without verifying via `make screenshot URL=/<page>/` (comparing a reference chart screenshot like `plot composition` side-by-side when tuning `/terminal/` charts) and getting human visual review.
