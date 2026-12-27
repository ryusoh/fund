# Terminal Valuation UI (`plot valuation`)

Canonical specification of valuation terminal output and the ticker chart pane
(`#analysisSection`) inside `/terminal/`, covering
`js/transactions/terminal/handlers/analysis.js`, `js/pages/analysis/lab.js`, and
`js/pages/analysis/decisionChart.js`.

For the underlying scenario math, GH-7 Kelly sizing, and 3-Gate verdict rules,
see [docs/fermat-pascal-kelly-system.md](../fermat-pascal-kelly-system.md). For
original visual/architecture rationale and completed work orders, see
[docs/research/analysis-decision-chart-design.md](../research/analysis-decision-chart-design.md)
and [docs/research/terminal-analysis-merge.md](../research/terminal-analysis-merge.md).

---

## 1. Command Grammar & Pane Lifecycle

- **Commands (`js/transactions/terminal/handlers/analysis.js` and `stats.js`):**
    - `plot valuation` (alias `p val`) — prints the full Portfolio Decision
      Board (`PORT`) as a dynamically sized monospace table in
      `#terminalOutput`, including per-ticker warning details and the budget
      line (`Σw_curr`, `Σw_rec`, `Residual Target Cash`). It does not reveal a
      portfolio pane; repeating the command reprints the table. If a ticker
      chart is open, the command hides it.
    - `plot valuation <TICKER> [all|default]` (alias `p val <TICKER> [all|default]`) —
      opens or toggles that ticker's Decision Chart (`2y` forward cone by
      default; `all` for full horizon $T$; `default` to return to `2y`) and
      prints the ticker's decision snapshot line. While the pane stays open,
      switching tickers without an explicit flag preserves the current horizon;
      reopening from closed resets to `2y`.
- **Contextual shortcuts while a ticker chart in `#analysisSection` is visible
  (`handleActiveValuationShortcut`):**
    - `<TICKER> [all|default]` switches directly to that ticker's Decision Chart
      (preserving the current horizon when omitted).
    - `all` expands the currently active ticker chart to its full horizon $T$;
      `default` switches it back to the `2y` default window.
- **Mobile carousel (chart-first layout, below `768px`):**
    - `js/pages/terminal/mobileControls.js` appends one per-ticker Decision
      Chart per tracked symbol **after** the 19 plot charts, in
      `getValuationSymbols()` order: held positions first, watchlist tickers
      after (analysis index order inside each group). The portfolio Decision
      Board is not in the carousel (no `PORT` entry).
    - `index.js` prewarms the lab after boot (`prewarmAnalysis()` in
      `handlers/analysis.js`) and calls `setValuationCharts(symbols)` so the
      first valuation swipe does not stall on a fetch; entries are replaced, not
      duplicated, when the symbol list is re-registered.
    - On `#decisionChartCanvas`, pinching fingers together selects the full
      horizon and spreading them selects the `2y` horizon. The two discrete
      states use ratio thresholds of `<= 0.8` and `>= 1.2`, one transition per
      gesture; boundary gestures are no-ops. Valuation charts have no
      continuous zoom or pan state, so ordinary one-finger horizontal swipes on
      `#analysisSection` always navigate the carousel. The active horizon is
      shared by valuation charts and survives ticker switches. Entering
      valuation from an all-time/full plot explicitly selects the full
      valuation horizon, even when valuation was previously `2y`; entering from
      a default, YTD, or custom plot range preserves the existing valuation
      horizon. The plot range remains unchanged during the valuation visit and
      is restored exactly on return. `make chart-mobile-check` enumerates all
      eight plot range × prior valuation horizon pairings with real two-way
      swipes and separately reproduces full → valuation full → full using only
      real pinch/swipe gestures, comparing the plot's rendered time layout
      before and after. On the plot pane, pinch/spread cycles
      `chartDateRange` through the 3-step ladder:
      all-time (`{ from: null, to: null }`) ↔ default
      (`INITIAL_CHART_DATE_RANGE`) ↔ YTD (`${year}-01-01` to `null`), one step
      per gesture; boundary gestures are no-ops, and custom ranges spread to YTD
      and pinch to all-time.
    - A valuation entry sets `activeChart = null` and reveals
      `#analysisSection` via `openTickerValuation()` (selecting full from an
      all-time plot and otherwise preserving the active horizon), i.e. no
      terminal snapshot is printed. Gate 1
      (thesis broken) tickers are
      **excluded from the carousel** — no forward valuation to chart, and their
      summary text is a desktop/terminal surface.
    - The mobile pane fills the same flex slot as the plot card (`max-height:
none` at the 768px breakpoint), so `#decisionChartCanvas` shares the plot
      chart's box — at 390×844 both are 318×676 CSS px.
- **Lazy loading & pane exclusivity:**
    - `handlers/analysis.js` lazy-loads `@pages/analysis/lab.js` on first use,
      initializes `#analysisSection`, and registers tracked symbols with
      `autocomplete.js` (`setAnalysisAutocompleteSymbols`). Portfolio-only
      output leaves the section hidden.
    - Ticker terminal pane switches (`#runningAmountSection`, `#analysisSection`,
      `.table-responsive-container`) route through `showOnlyTerminalPane()` /
      `hideAllTerminalPanes()` in `js/transactions/paneVisibility.js` (gated by
      structural invariant tests in `tests/js/transactions/paneVisibility.test.js`),
      guaranteeing single-pane exclusivity across commands, `reset`/`clear`, and
      mobile swipe controls.

---

## 2. Layout, Glass & Accessibility Contract

- **Pane shell & viewport gate:** `#analysisSection` lives inside `.chart-card`
  (`320px–480px` desktop height; `DESIGN.md`). `checkPaneViewportFit()` and
  `make analysis-layout-check` (`tests/browser/check_analysis_pane_layout.mjs`) gate
  `scrollHeight - clientHeight <= 1px` across ticker chart views at `1280×580`
  (`320px` pane floor). The same check verifies that the portfolio table prints
  to the terminal while `#analysisSection` stays hidden.
- **Liquid glass & tokens:** Inherits `/terminal/` `.chart-card` glass
  (`docs/ui/liquid-glass.md`); colors read dynamically from `css/terminal/base.css`
  custom properties (`--text-color`, `--muted-text`, `--primary-color`,
  `--green-color`, `--red-color`, `--blue-color`) mapped to `.tone-green`,
  `.tone-gold`, `.tone-red`, and `.tone-muted` (`DESIGN.md`), always paired with
  text labels or numeric signs.
- **Keyboard-first & debiasing rules:**
    - Navigation is keyboard-driven (`plot valuation` / `p val`, ticker
      shortcuts, autocomplete); interactive pointer hover is limited to the
      chart crosshair on `#decisionChartCanvas`.
    - Historical cost basis (`average_price`) and past trade markers are omitted
      from the chart so visual anchoring stays on forward expected return.

---

## 3. Portfolio Decision Board (`PORT`)

Printed to `#terminalOutput` using the rows and totals from
`buildBoardSnapshot()`. The table uses ASCII `+`/`-`/`|` borders without a
redundant title. Column widths grow to fit their contents up to a character
budget measured from `#terminalOutput`'s available pixel width and the actual
monospace font's measured character width; wider content wraps within cells so
the border stays inside the terminal. Terminal scrollback provides vertical
scaling as the tracked universe grows. There is no portfolio chart/pane or fixed
row-count viewport.

- **Columns:** `TICKER` | `VERDICT` | `VALUATION` (zone + directional trigger,
  price, and signed distance) | `MEAN` (`expectedCagr`) | `SIZING`
  (`w_curr → w_rec`, or current weight + `Kelly n/a`) | `PROBS / FLAGS`
  (`Bull/Base/Bear · c<Conf>%` + `⚑` badge).
- **Warning details:** Tickers with warnings add a post-table `Flags <TICKER>:`
  line listing the exact filing, review, prediction, confidence, or market-data
  warnings. Board-wide warnings appear after the budget line.
- **Live price & weight normalization (`js/pages/analysis/lab.js`):**
    - Reads freshest `fetchRealTimeData()` (localhost reads static
      `data/fund_data.json`; production queries the Worker with fallback; offline
      falls back to `holdings_details.json` × `market.price`).
    - Portfolio weights normalize USD values: `tickerWeights[sym] / balance` or
      `composition[i].percent / 100` (never raw USD `tickerWeights[sym]` or
      unnormalized `composition.percent` values).
- **Budget summary (`buildBoardSnapshot`):** Printed in terminal output
  (`Σw_curr`, `Σw_rec`, `Residual Target Cash = 100% - Σw_rec`; `Σw_rec`
  includes watchlist recommendations and is a modeled target allocation, not
  actual cash).

---

## 4. Single-Ticker Decision Chart (`#decisionChartCanvas`)

Rendered on a DPR-scaled (`<= 2`) canvas via `renderDecisionChart` in
`js/pages/analysis/decisionChart.js`, paired with an accessible `aria-label`
(`buildChartAriaLabel`) and a terminal text snapshot (`buildDecisionSnapshot`).
Gate 1 tickers render that snapshot as text in the pane instead (see Mode 2):

- **Logarithmic USD Y-axis & plot frame:** Reuses the strict no-overlap tick
  collision pipeline (`docs/ui/y-axis-tick-algorithm.md`,
  `CHART_FONT_SIZE = 11` desktop / `9px` mobile, FX conversion via
  `LATEST_FX_DATE = '9999-12-31'`) inside a `1px` `rgba(128, 128, 128, 0.5)`
  4-sided outer plot rectangle matching `plot composition`.
- **X-axis split at `TODAY`:**
    - `splitRatio = clamp(pastYears / (pastYears + futureYears), 0.30, 0.60)`,
      yielding `50% / 50%` in default `2y` `pit-valuation` / `eps-corridor`
      mode, `33.3% / 66.7%` in `2y` horizontal-band mode (`1y` past / `2y`
      future), and clamping to `30%` when compressed in `all` mode
      (`hasScaleBreak`).
    - Calendar year/month ticks and vertical grid lines use
      `generateYearBasedTicks` + `renderXAxis` (`js/transactions/chart/core.js`)
      over the piecewise `xTimeScale` (`minPastMs` to `maxFutureMs`), matching
      `plot composition` and other terminal charts.
- **Left side (Past — `data/analysis/<SYM>.history.json`, weekly closes
  `auto_adjust=False`):**
    - _Mode 0 (`pit-valuation`, default when `valuationHistory` exists):_ Renders
      recorded daily iso-CAGR bands (`strongBuy`, `buy`, `fair`,
      `sell`) backfilled by `scripts/analysis/sync_configs.py` from git history
      of `data/analysis/<SYM>.json` plus live sync snapshots. Legacy backfills
      use current formulas and cannot certify old decisions. Sync keeps the first
      daily snapshot once frozen and writes corrections separately under
      `restatedValuationHistory`. The chart uses `valuationHistory`. Step-holds each
      recorded valuation starting at the first tracked thesis date (never
      fabricating bands before tracking began; crosshair reports `Untracked`
      prior to `valuationHistory[0].d`, and omits past band polygons when
      tracking starts within 2 px of `TODAY`). On untracked dates prior to
      `valuationHistory[0].d`, when `peReferenceHistory` (strictly
      backward-looking rolling 5Y P/E `P25 / Median / P75 × PIT EPS` computed
      by `compute_pit_pe_reference_bands()` from fresh split-adjusted XBRL EPS
      with `3.0 <= P/E <= 200.0` and `min_samples = 26`) is present, paints a
      muted slate envelope (`P25..P75` dotted borders, dashed `Median`, excluded
      from Y-domain) separated from tracked PIT bands by a subtle vertical
      dashed seam and surfaces `Hist P/E` in the untracked crosshair readout.
    - _Mode 1 (`eps-corridor`, `Thesis×EPS · cached` fallback):_ When
      `valuationHistory` is absent and `history.eps` has at least two positive
      points overlapping the past window, scales step-held TTM EPS (certified
      filing-date PIT via `scripts/analysis/xbrl_fundamentals.py` when
      `epsPointInTimeCertified: true`, or cached legacy EPS otherwise) by
      today's model multiples normalized to the latest EPS at `TODAY` —
      **unless** `model.preferences.overrides.eps` diverges from
      `epsHistAtToday` by more than 15% (accounting-basis mismatch guard), in
      which case it refuses the corridor and falls back to Mode 2. Legacy cached
      EPS is disclosed in crosshair/details as not strictly point-in-time
      (`docs/data/pe-forward-pe-pipeline.md`).
    - _Mode 2 (`horizontal-bands`):_ When neither PIT bands nor a consistent
      positive EPS history is available (or when a Gate 1 broken ticker renders
      without forward curves), plots 1Y closes against horizontal current-thesis
      bands clamped across `[plotLeft, xToday]`.
    - _Snapshot `Quality:` line (`buildDecisionSnapshot`):_ When `market` carries
      `fcfConversion`, `netShareChange3y`, `historicalMultiples`,
      `consensusEpsCagr2y`, or `model.preferences.preferredMetric`, emits a
      compact `Quality:` line in terminal text and populates `qualitySummary`
      (omitted when absent).
    - Gate 1 (`THESIS BROKEN`) is **not** a chart mode and has **no chart**:
      terminal commands (`plot valuation <TICKER>` / `p val <TICKER>` and the
      `<TICKER>` shortcut) treat it like a `stats` command — printing
      `buildDecisionSnapshot().text` to `#terminalOutput` without opening or
      altering `#analysisSection`; mobile omits these tickers from the carousel
      entirely. The detail line is
      `Gate 1 THESIS BROKEN (<reasons>, thesis-intact p N%)`. A broken thesis has
      no forward terminal value left, so a corridor would render empty.
- **Right side (Future — `2y` default via `default` or full horizon `T` via `all`):**
    - Plots dashed iso-CAGR entry-value curves $V(r, t) = E[TV_T]/(1 + r)^{T - t}$
      and three scenario total-return account-value rays $V_i(t) = P_0(1 + r_i)^t$
      over a shaded Bear–Bull envelope (`Scenario range (3 states)`), with
      greedily packed right-edge end-value labels.
- **Today price pills & bottom `.chart-legend` (`#decisionChartLegend`):**
    - `TODAY` (`xToday`) displays color-coded formatted prices inside dark rounded
      pills (`rgba(0, 0, 0, 0.45)`, matching right-edge scenario labels): the
      four valuation thresholds (`Sell`, `Rich`, `Buy`, `Deep`) are
      collision-packed just left of `xToday`, and the current price (`Current`,
      white) is anchored just right of `xToday` beside the white dot.
    - `#decisionChartLegend` renders the semantic swatches (`Current`, `Sell`,
      `Rich`, `Buy`, `Deep`) in the 36px footer slot below `#decisionChartWrap` on
      desktop (matching `#runningAmountSection`, hidden below 768px and hidden
      for Gate 1 broken notes).
- **Hover crosshair (`attachDecisionChartInteractions`):** rAF-throttled pointer
  tracking renders past (`Date · Raw/Legacy Close · Zone · Sell/Rich/Buy/Deep` on
  tracked dates, or `Hist P/E` on untracked dates) or future (`Date (+X.Xy) ·
Bull/Base/Bear · Sell/Rich/Buy/Deep`) readouts via `updateCrosshairUI`
  (`js/transactions/chart/interaction.js`).

## Daily rate sensitivity

- `stats rates` (alias `s rates`) shows daily Treasury yields, moves since
  the previous observation, benchmark shocks and scaled Kelly sensitivity
  before portfolio limits. Holdings with positive synced shares appear
  above the watchlist. Each group keeps its analysis index order. Closed
  theses and unavailable prices appear below both groups with the reason
  for exclusion.
- `stats rates <ticker>` (alias `s rates <ticker>`) shows all six benchmark
  shocks for an eligible USD ticker. `s rates ANET` also shows the
  operating curve, parallel shocks and break-even shift.
- `p val <ticker>` prints the same dated USD comparison alongside the live
  decision. Hover over a board valuation to see the comparison. The live
  quote, trading verdict, portfolio caps and recorded history retain their
  existing rules.

The weekday `sync_configs` run reads Treasury yields once and writes each
ticker's approved valuation (`derived.fundamental`), daily comparison
(`derived.marketAdjusted`) and dated inputs and shocks
(`derived.rateSensitivity`) into `data/analysis/<ticker>.json`.
The dashboard and both rate commands read these fields. The GitHub Actions
summary uses the same calculations. Each refresh starts from approved
scenarios, so successive rate moves never compound.

Run `venv/bin/python -m scripts.analysis.sync_configs --rates-only` to refresh
just these fields. Use `--ticker ANET` to scope the run and
`--rate-summary scratch/rates.md` to append the table. For a manual
[US Treasury par yield](https://home.treasury.gov/resource-center/data-chart-center/interest-rates)
input, pass `--rates-csv scratch/yields.csv` with columns
`Date,3 Mo,10 Yr,20 Yr` and rows such as `12/24/2026,4.46,5.04,5.46`.
For a read-only preview, run
`venv/bin/python -m scripts.analysis.rate_sensitivity` with optional `--csv`.

The feed selects the latest complete observation through the UTC run date.
The UI suppresses price or yield snapshots older than four calendar days.
A failed Treasury refresh clears the daily valuation and records the reason.
The portfolio view separates tickers with different Treasury observations.

The three-month yield proxies annual cash return for scaled GH-7 Kelly.
The benchmark stress holds approved scenario proceeds fixed. Without an
approved operating curve, fair value and CAGR stay fixed as rates change.

The seven-year ANET case uses the
[research assumptions in #959](https://github.com/ryusoh/fund/pull/959).
It subtracts each case's FY2033 liquidity from the configured exit value,
rescales the operating portion by the ratio of new to reference discounted
cash flow per unit of operating profit, then adds the liquidity back once.
The market case substitutes the ten-year Treasury for the 4.96% starting
yield and the three-month yield for cash. The ten-year yield fades to its estimated long-run mean
over ten years from FY2026. The twenty-year yield is a review reference only.
Parallel shocks shift every remaining operating discount rate including the
perpetuity. Break-even solves for fair value equal to the dated price within
±300 bp.

### Automatic valuation inputs

The weekday workflow runs `sync_configs --auto` (also `-auto`, enabled by
default). Valid estimates immediately enter `derived.marketAdjusted`.
The thesis in `derived.fundamental` and the yield-only calculation in
`derived.rateSensitivity.ratesOnly` provide separate comparisons. Pass
`--no-auto` to use only daily yields. Benchmark, hurdle, operating cash,
terminal growth, fade durations and position limits stay fixed.

An asterisk on `stats rates` flags divergence or unavailable inputs.
The ticker command, dashboard, Actions summary and rolling risk monitor
show details. Inspect `derived.rateSensitivity.auto` for source dates,
estimates, applied values and fallback reasons. The next run retries
automatically. These thresholds bound model changes and have no statistical
confidence interpretation.

- **Rates and equity risk premium (ERP).** ANET is currently the only
  model with an operating discount curve. Use the latest 20 complete paired
  [year-end Treasury and FCFE implied ERP observations](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histimpl.html).
  Compare each mean with its ten-year counterpart. Use the latest
  [trailing adjusted payout ERP](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/home.htm)
  within 45 days for the starting premium. Flag deviations of 25 bp from
  the thesis and 50 bp between windows. An outage reuses only a still-valid
  estimate, otherwise the thesis input. If the mature spread fails the
  −300 bp break-even stress, restore the thesis curve.
- **Beta.** Fit ANET to the S&P 500 with an intercept using 60 complete
  monthly returns, with matching closes near month-end. Require a positive
  slope exceeding twice its standard error. Multiply by market cap / EV.
  The mature beta uses the median of similarly adjusted Cisco, F5, HPE and
  Ciena betas. Refresh the four-company sample every 90 days from Yahoo
  Finance, starting with the December 24 sample in #959. Flag a 0.15 gap.
- **EPS growth.** Combine quantified estimates using the existing Bayesian
  estimator. Require two independent groups and exclude conflicts. Limit
  updates to 5 percentage points for near-term growth and 2 for subsequent
  growth. Otherwise, for eligible base cases with a near-term stage, blend
  one quarter of the FY1/FY0 EPS growth gap into one forecast year, capped
  at 5 points. Require five analysts per year, dispersion at most 30%,
  positive paired means and a gap at most 25 points. Flag gaps of 5 points.
- **Scenario probabilities.** Start from the thesis weights each time.
  Use directional evidence from at least three groups over 180 days,
  excluding incorporated and quantified records. Add signed forecast
  surprises only with at least ten eligible resolutions. Cap the log-odds
  adjustment at ±0.20 and preserve the existing bear floors. Flag moves of
  2 percentage points and reject moves above 3 points. Reject scenarios
  that lose their bull, base and bear exit ordering.
