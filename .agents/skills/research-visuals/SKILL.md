---
name: research-visuals
description: Turn verified numbers from a research dossier into IEEE-standard inline HTML/SVG charts rendered at 300/600 DPI PNG via Playwright (no external API keys). Targets dated dossiers in docs/research/tickers/; keeps tables native and enforces the docs/thesis living-doc guardrail.
---

# Research Visuals Skill (/research-visuals)

Create crisp, publication-grade static visuals (`{{args}}`) following **IEEE
Author Center figure standards by default**, rendered from **already verified**
evidence using inline HTML/SVG and the repo's installed Playwright Chromium
(zero external API keys, zero `GEMINI_API_KEY`, zero external URLs or CDNs).

## Placement guardrail (`docs/research/tickers/` vs. `docs/thesis/`)

- **`docs/research/tickers/` (dated archive — primary target):** Write final PNGs
  to `docs/research/tickers/visuals/<ticker>-<slug>.png` and embed with a
  relative path (`![Fig. 1 short alt](<visuals/ticker-slug.png>)` — drop the
  angle brackets in real docs) plus an italic IEEE caption line (`*Fig. 1. ...
Sources: ...*`) immediately below. Because dossiers are frozen point-in-time
  snapshots, baked numbers stay permanently accurate.
- **`docs/thesis/<TICKER>.md` (living current state — strict limit):** Do
  **not** embed PNGs containing live or dated prices, multiples, EPS, scenario
  weights, shares, or quarterly bars — `docs/thesis-template.md` §1.3 forbids
  transcribing pipeline-owned values and `scripts/analysis/verify_thesis.py`
  cannot inspect text inside pixels. Instead, **link** to the dated dossier
  chart. Only embed timeless structural diagrams (supply-chain maps, product or
  rack architecture) — and prefer Mermaid for simple editable flows.
- **`docs/thesis/industry/`:** Timeless sector/value-chain diagrams are allowed.
- **No committed intermediates:** Keep all HTML sources, drafts, and scratch
  scripts under gitignored `scratch/research-visuals/`. Only final audited PNGs
  go under `docs/research/tickers/visuals/` (or `docs/thesis/industry/visuals/`).

## Format routing & restraint

- **Tables and spec matrices:** Native Markdown tables — never a PNG.
- **Simple flows / state graphs:** Mermaid blocks (diffable in git).
- **Quantitative charts & exact layouts:** Inline HTML + SVG rendered via
  Playwright (`0–2` visuals on text-first dossiers; `2–4` distinct chart families
  on major deep-research dossiers; `0` on text-only asks).
    - Good fits: segment revenue/margin bridges, obligation/debt maturity cliffs,
      GAAP-to-Non-GAAP waterfalls, aligned small multiples, peer bubble scatters,
      annotated price-shock timelines.

## IEEE figure standard (default)

Follow these defaults unless the user explicitly asks for an editorial light
layout or dark `DESIGN.md` styling (`#05070d` ground, `#f0b90b` accent,
`JetBrains Mono`):

- **Physical width:** Exact IEEE column widths — **`3.5in`** (single column,
  `336` CSS px at 96 dpi) or **`7.16in`** (double column, `687.36` CSS px).
- **Resolution:**
    - Color / grayscale PNG: **`300 DPI`** (`deviceScaleFactor: 3.125`).
    - Pure B&W line-art PNG: **`600 DPI`** (`deviceScaleFactor: 6.25`).
    - Vector PDF (when requested for LaTeX/print): `page.pdf({ width, height })`
      with system fonts embedded.
- **Typography (strict 1:1 scale):**
    - Font family: `Helvetica, Arial, sans-serif` (or `Times New Roman`,
      `Cambria`, `Symbol`). Consistent across all panels and figures.
    - Size: **`8–10 pt`** at final printed width (hard floor **`6 pt`**) with
      `font-variant-numeric: tabular-nums`.
    - Match each `<svg>` `viewBox` **1:1** to its rendered CSS box in `px`/`pt`
      so SVG font sizes print at their exact declared point size.
- **Axis labels & units:** Use **parentheses `( )`** or a comma — never
  brackets `[ ]` (e.g., `Revenue (USD billions)`, `Forward P/E (ratio)`,
  `FCF margin (%)`).
- **Grayscale & colorblind safety:** Never distinguish series by color alone.
  Pair high-contrast fills/strokes (e.g., `#1a365d` vs. `#e5e9f0`) with SVG
  `<pattern>` diagonal hatching, distinct dash styles (solid / dashed /
  dotted), or unique markers (`○`, `×`, `□`, `△`). Reserve hatching strictly for
  semantically distinct series that match the legend (never alternate row fills
  decoratively). Add thin white text halos (`paint-order: stroke`) when placing
  labels over hatching.
- **Axes & chrome:** Pure `#FFFFFF` ground, boxed `0.75 pt` black axes, short
  inward ticks on opposite spines, optional faint dotted grid (`#d1d5db`,
  `0.45 pt`). No card boxes, drop shadows, gradients, pills, or dual axes.
- **No embedded figure title:** Omit `<h1>` inside the graphic. Label
  multi-panel subfigures with centered **`(a)`**, **`(b)`** below each panel,
  and place the full caption (`*Fig. 1. ... Sources: ...*`) in Markdown below
  the image.
- **Data integrity:** Keep axes linear with uniform ticks unless explicitly
  labeled log or broken, size scatter bubbles strictly by area
  (`r ∝ sqrt(value)`), and verify every plotted ratio, delta, and subtotal
  matches the cited dossier text verbatim before rendering.

## Render workflow (Playwright PNG / PDF)

If Chromium is missing, run `make ensure-playwright` first. Write the HTML to
`scratch/research-visuals/<slug>.html` with `html, body` sized in `in` (e.g.,
`width: 7.16in; height: 2.75in`), leaving `>= 40 px` right margin inside any
plot box carrying outside bar labels. Render with the repo helper (checks
viewport overflow and prints exact pixels, KB, and effective DPI):

```sh
node scripts/browser/render_research_visual.mjs scratch/research-visuals/<slug>.html docs/research/tickers/visuals/<slug>.png --dpi 300
```

Pass `--dpi 600` for pure B&W line art, `--width-in 3.5` for single-column IEEE
figures, or a `.pdf` output path for embedded-font vector PDF. Keep
`min-height: 0` on flex/grid containers holding `<svg>` so legends and
`(a)`/`(b)` labels never clip.

## Mandatory visual audit loop

1. Open **every** rendered PNG and inspect all four edges and labels:
    - Effective DPI meets IEEE target (`width_px / width_in ≥ 300` color/gray,
      `≥ 600` B&W line art).
    - No clipped legends, `(a)`/`(b)` labels, bars, annotations, or wrapped text.
    - Series remain unambiguously distinguishable in grayscale (hatching, dashes,
      or marker shapes).
    - Exact spelling, `()` units, signs, and verbatim match against the dossier.
2. If any defect appears, fix the HTML in `scratch/research-visuals/`,
   re-render, and re-inspect once; if still flawed, fall back to a native
   Markdown table or Mermaid diagram rather than committing a broken PNG.
3. Run `make check-md FILES="docs/research/tickers/<topic>.md"` after embedding
   the PNG link.
