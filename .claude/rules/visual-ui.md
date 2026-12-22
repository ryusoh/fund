---
paths:
    - 'css/**'
    - 'js/ui/**'
    - 'js/charts/**'
    - 'js/pages/**'
    - 'js/ambient/**'
    - 'js/plugins/**'
    - 'terminal/**'
    - 'position/**'
    - 'calendar/**'
    - 'DESIGN.md'
---

# Visual, CSS & Canvas Rules

- **Read `DESIGN.md` first** before changing UI, CSS, or Canvas styling — it defines the dark-only palette, typography, Canvas chart grammar, page-scoping boundaries, and liquid-glass conventions.
- **Page-scoped changes stay on their page:** e.g., terminal glass must leave `position/` and `calendar/` untouched.
- **Verification by observation:** Green tests first, then `make screenshot URL=/<page>/` (read the PNG) to confirm rendering and placement. Use `--probe <selector>` for element edges/dimensions on stderr, and `--swipe N` for the mobile carousel (e.g. `--width 390 --height 844 --swipe 19 --probe "#analysisSection"`).
- **Objectivity:** Report objectively checkable facts (DOM attribute, measured edge, contrast ratio, passing test) and leave aesthetic or "matches the reference" judgments to the user. For fidelity-sensitive effects (glass, lighting), have the user view the live page before changing a default.
- **Headless & token gates:** `make design-check`, `make smoke`, `make analysis-layout-check`, `make chart-crosshair-check`, `make chart-mobile-check` (all 19 charts need `make chart-data-fixtures` first; `make ensure-playwright` installs Chromium).
- **Local server & perf:** Use `make serve` (`scripts/dev_server.py`, sends `Cache-Control: no-store`; never bare `http.server` or port `8765`, which is AnkiConnect). Use `make latency [ARGS="--globalping --limit 5"]` for deployed-origin TTFB/throughput, and `make images` to regenerate AVIF/WebP background tiers.
- **Mobile & viewport invariants:** Keep `viewport-fit=cover` and `JetBrainsMono-Regular.woff2` `<link rel="preload">` across all 4 HTML entrypoints (`index.html`, `position/`, `calendar/`, `terminal/`). Guard `:hover` rules with `@media (hover: hover) and (pointer: fine)` (keep `:focus`/`:focus-visible` outside) and pair `100vh` with `100dvh`.
