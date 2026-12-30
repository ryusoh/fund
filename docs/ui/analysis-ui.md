# Terminal Decision UI (`plot decision`)

Canonical specification of decision terminal output and the ticker chart pane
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
    - `plot decision` (alias `p dec`) — prints the full Portfolio Decision
      Board (`PORT`) as a dynamically sized monospace table in
      `#terminalOutput`, including per-ticker warning details and the budget
      line (`Σw_curr`, `Σw_rec`, `Residual Target Cash`). It does not reveal a
      portfolio pane; repeating the command reprints the table. If a ticker
      chart is open, the command hides it.
    - `plot decision <TICKER> [all|default|date]` (alias `p dec <TICKER>`) —
      opens or toggles that ticker's Decision Chart (`2y` forward cone by
      default; `all` for full horizon $T$; `default` to return to `2y`) and
      prints the ticker's decision snapshot line. While the pane stays open,
      switching tickers without an explicit flag preserves the current horizon;
      reopening from closed resets to `2y` unless a calendar filter is active.
    - Use the existing terminal date syntax with a ticker, or enter a date
      on its own while the chart is open. Examples include `p dec NVDA 2026q3`,
      `ANET 2027`, `q1`, `from 2025q2`, `to:2026`, `2025q2:2026q1` and
      `2026q4 to 2027q1`. A quarter token has no internal space. The date
      selection travels with the shared plot range across ticker and pane
      switches. The terminal boot preset retains the usual decision split.
    - A filtered chart shows the intersection of the selected dates with
      recorded prices and the full forecast horizon. A historical start
      without an end runs through today. A future start without an end runs
      through the model horizon. Dates wholly outside the data yield an
      empty state. The `summary` command follows the visible ticker and range.
      Its filtered output dates the last completed week and identifies any
      projected values at the right edge. Current decisions remain available
      through `default` or `all`.
- **Contextual shortcuts while a ticker chart in `#analysisSection` is visible
  (`handleActiveValuationShortcut`):**
    - `<TICKER> [all|default|date]` switches directly to that ticker's Decision Chart
      (preserving the current horizon when omitted).
    - `all` and `alltime` clear the date filter and expand the active ticker
      to its full horizon $T$. Use `default` for the `2y` window.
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
    - Spread two fingers on either chart to narrow the time window. Pinch
      them together to widen it. A gesture changes one step when the distance
      reaches 120% or 80% of the starting distance. Further movement and
      gestures beyond either endpoint leave the window unchanged. A one-finger
      horizontal swipe still moves through the carousel.
    - The shared steps, from widest to narrowest, are
        - **All time** on a portfolio chart and the full forecast horizon on a ticker.
        - **Default** (`INITIAL_CHART_DATE_RANGE`) on a portfolio chart and the
          usual `2y` forecast on a ticker.
        - **YTD** (January 1 through today) on a portfolio chart and **one year
          either side of TODAY** on a ticker. The ticker view centers the
          snapshot date, uses calendar anniversaries (February 28 for a leap
          day), and projects one year without changing the model horizon.
    - Swiping between plots and tickers preserves the selected step in both
      directions. A typed date filter keeps its calendar bounds, even if
      they match a preset. Spreading from a custom range selects the shortest
      step and pinching selects the widest. `make chart-mobile-check` checks
      all 12 combinations of plot ranges and prior ticker horizons. It also
      compares the time axes after gesture-only round trips at both endpoints.
    - A valuation entry sets `activeChart = null` and reveals
      `#analysisSection` via `openTickerValuation()` without printing a
      terminal snapshot. Gate 1
      (thesis broken) tickers are
      **excluded from the carousel** — no forward valuation to chart, and their
      summary text is a desktop/terminal surface.
    - The mobile pane fills the same flex slot as the plot card (`max-height:
none` at the 768px breakpoint), so `#decisionChartCanvas` shares the plot
      chart's box — at 390×844 both are 318×676 CSS px.
- **Lazy loading & pane exclusivity:**
    - On first use, `handlers/analysis.js` loads `@pages/analysis/lab.js` and
      starts the requests in `decisionData.js` in parallel. It initializes
      `#analysisSection` once and registers the symbols with
      `autocomplete.js` (`setAnalysisAutocompleteSymbols`).
    - The terminal board skips hidden rows and prints before price histories load.
      Desktop starts fetching chartable histories immediately after the first
      result unless data saving is enabled. A ticker switch shows the available
      quote and forward valuation immediately. Prices, studies and the original
      terminal message update when history arrives only if
      that view is still active. A failed history retains the unverified warning.
      Mobile preloads histories before registering the carousel. Both paths
      share each history request.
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
    - Navigation is keyboard-driven (`plot decision` / `p dec`, ticker
      shortcuts, autocomplete); interactive pointer hover is limited to the
      chart crosshair on `#decisionChartCanvas`.
    - Historical cost basis (`average_price`) and past trade markers are omitted
      from the chart so visual anchoring stays on forward expected return.

---

## 3. Portfolio Decision Board (`PORT`)

Printed to `#terminalOutput` using the rows and totals from
`buildBoardSnapshot()`. The table uses ASCII `+`/`-`/`|` borders without a
redundant title. The terminal measures the available width in monospace
characters. It shows all six columns when they fit. Otherwise each ticker uses
two lines, with valuation below the verdict and probabilities below sizing.
Narrow panes stack the details in a bordered block per ticker. Resizing the
pane reflows boards in scrollback using their original values and warnings.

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
Gate 1 tickers print the snapshot in the terminal and skip the chart.

- **Logarithmic USD Y-axis & plot frame:** Reuses the strict no-overlap tick
  collision pipeline (`docs/ui/y-axis-tick-algorithm.md`,
  `CHART_FONT_SIZE = 11` desktop / `9px` mobile, FX conversion via
  `LATEST_FX_DATE = '9999-12-31'`) inside a `1px` `rgba(128, 128, 128, 0.5)`
  4-sided outer plot rectangle matching `plot composition`.
    - Visible closes, the quote when in range, and scenario values
      over the visible period set the core log-price span. Include a valuation
      curve in the scale calculation only if its entire visible segment stays
      within an extra 30% of that span on each side. Apply 8% padding to each
      end. Clip lines at the frame and omit out-of-frame price labels.
      The crosshair retains all boundaries. A discounted entry hurdle and
      a bear-case projected account value answer different questions.
    - A calendar filter uses a continuous time scale. It removes the today
      marker when the date lies outside the selection. Weekly studies retain
      pre-window history and omit Monday-stamped closes unavailable by the
      selected end. Forecast values use elapsed time since the snapshot,
      including when the window opens in a later forecast year.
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
- **Left side (Past — `data/analysis/<SYM>.history.json`)**
    - Use verified daily regular-session closes when available. Keep the
      pre-window bars for warm-up. Derive weekly studies from the last
      completed session in each exchange week, including short weeks.
      With only verified weekly history, keep weekly studies. Unverified
      histories show the price trace alone.
    - An open ticker checks the existing quote feed every minute and when
      the tab becomes visible. Hidden charts pause. A quote from the next
      published regular session, under two minutes old, can preview one
      daily close. Each update replaces that preview. Static prices, overrides
      and extended-hours quotes never produce a preview. After the session
      ends the chart checks for a new verified publication, starting one
      hour after close and retrying every 15 minutes. A weekly-only chart
      checks for its first daily publication at the same 15-minute interval.
      Preview quotes never enter history or train the timing model.
    - The silver Bollinger envelope spans two population standard deviations
      around the last 20 completed weekly closes. A dotted line marks the
      average. Each daily point uses the most recent completed week, including
      during a live preview. Desktop hover shows `BB 20W`. The envelope starts
      after 20 weeks. A log axis omits nonpositive lower edges.
    - The blue logarithmic linear regression channel (QSTDD) fits 104
      consecutive completed weeks by default. The one-year mobile view and
      calendar selections with at most one year of visible history use 52 weeks.
      If a gap or short history prevents a 104-week fit, use the most recent
      52 consecutive weeks. Show only one channel at a time. Regress natural
      log price on bar number.
      The dashed trend sits between lighter ±1σ guides and stronger ±2σ
      boundaries. Each step is one population standard deviation of the log
      residuals. The `QSTDD` row shows the window length, the last weekly
      close’s signed distance in σ and the five prices from low to high in
      the same slash-separated format as `BB 20W`. On canvases narrower than
      500px the window and distance move to the date line. When the full row would
      wrap, keep the outer ±2σ prices and the trend price. The chart still
      draws all five lines. The accessible chart description includes the
      close's signed distance in σ. An exact fit shows just the
      trend and its price. The channel has no fill and ends at
      the last completed week. Moving the crosshair over history refits it
      through that week. It disappears when fewer than 52 bars qualify.
    - The weekly fallback uses Monday labels. A Monday-stamped bar contributes
      to technicals from Saturday UTC, subject to both the history capture
      date and the decision date. Missing weeks reset the studies.
    - Two higher swing highs and two higher swing lows establish a rising
      trend. A close below the latest confirmed swing low marks a top with
      a peach downward triangle. Two lower highs and lower lows followed by
      a close above the last swing high mark a bottom with a blue upward
      triangle. Swings require two closes on each side. The break week
      receives the mark and hovering reveals the crossed price. These
      describe changes in price structure, with no claim about future returns.
    - Weekly RSI(14) divergence compares consecutive confirmed swing highs
      or consecutive confirmed swing lows. A higher high with RSI at least
      one point lower is bearish (peach). A lower low with RSI at least
      one point higher is bullish (ice blue). A dashed segment joins the two
      pivots. A ring marks the close that confirmed the second pivot two
      completed weeks later. Hover over the ring for both weekly RSI values.
      Moving the crosshair before confirmation hides the signal. The weekly
      summary includes it for the confirmation week. Divergence does not
      change the structure triangles, timing model, verdict or sizing.
    - The price line turns peach when Wilder RSI(14) reaches 70 or above
      and ice blue at 30 or below. Read `RSI 14D` on desktop hover or in
      the summary. Price uses the full height of the chart.
    - Count the ninth consecutive close above or below the close four
      bars earlier after a strict reversal. A solid diamond marks a daily
      setup and an outlined diamond a weekly one. Nest the two on a
      same-direction coincidence. Peach above the close indicates an
      upward setup and ice blue below it a downward setup. Desktop hover
      shows `Setup 9 · 1D` or `Setup 9 · 1W`. A provisional ninth day adds
      a ring to the current price and shows `9? · 1D` until it expires,
      reverses or a confirmed bar replaces it.
    - A single column beside the scenario prices shows up to four Square
      of Nine references, the next half and whole turns above and below the
      quote. Starting at twelve o'clock, fill the right half clockwise
      for an upward half turn and the left half counterclockwise for a
      downward half turn. An open ring marks a whole turn. A weekly
      close strictly below (above) its two neighbors on each side becomes
      the upward (downward) anchor after the second later close. A lower
      (higher) close invalidates it.
      For positive integer steps `k` of 180°, square the positive roots
      `sqrt(low) + k` and `sqrt(high) − k` in USD. Skip reached levels.
      Convert only for display. The weekly summary lists each angle,
      price and anchor. Dotted horizontal guides run from today through
      each marker to the right edge at its actual price. Crowded labels
      and out-of-range levels are omitted. These references
      have no target dates and do not affect eligibility, sizing, execution,
      the vertical scale or forward curves.
    - Historical valuation appears as a borderless backdrop at 55% of
      the forward bands' opacity. In `pit-valuation` mode each daily
      `valuationHistory` entry applies until the next snapshot. Earlier
      dates can show the dated research estimates described below. Hover shows historical rolling
      five-year P/E quartiles where available and omits missing zones. Sync preserves the first frozen
      daily snapshot. Legacy backfills use current formulas and cannot certify
      past decisions. Restated snapshots are kept separately.
    - `plot decision <TICKER> all` includes older weekly closes and the full
      projection. Default and mobile windows retain their usual spans.
      An optional `data/analysis/replay/<SYM>.json` file supplies earlier
      closes and [reconstructed estimates](../operations/valuation-research.md#historical-decision-replay).
      Require verified raw history and a matching dated close to check
      share units. Draw lighter zones and a gold fair-value line. Keep the
      method and Wednesday estimate date on hover. Each estimate
      stops after seven days, at the archive cutoff or
      the first recorded valuation, whichever comes first. Leave gaps blank.
      A mixed view never certifies a fully recorded history. The chart
      continues to work without a replay file. Gate 1 remains text-only.
    - Without recorded or reconstructed history, `eps-corridor` uses current multiples against
      historical EPS when the bases agree within 15%. Otherwise
      `horizontal-bands` uses today's thresholds for comparison. These
      reconstructions and P/E references appear on hover only. They are
      unsuitable for backtesting. Historical valuations never set the price range.
    - _Snapshot `Quality:` line (`buildDecisionSnapshot`):_ When `market` carries
      `fcfConversion`, `netShareChange3y`, `historicalMultiples`,
      `consensusEpsCagr2y`, or `model.preferences.preferredMetric`, emits a
      compact `Quality:` line in terminal text and populates `qualitySummary`
      (omitted when absent).
    - Gate 1 (`THESIS BROKEN`) is **not** a chart mode and has **no chart**:
      terminal commands (`plot decision <TICKER>` / `p dec <TICKER>` and the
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
- **Today price pills & accessible legend (`#decisionChartLegend`):**
    - All price labels and the private schedule marker share the ordinary
      terminal chart background, black at 40% opacity.
    - The four valuation thresholds (`Sell`, `Rich`, `Buy`, `Deep`) use
      collision-packed labels just right of `xToday`. The white quote retains
      its price position and moves into a separate column on crowded charts.
    - The decision chart keeps the color legend available to assistive
      technology. The visible plot uses prices and bands without a legend row.
- **Desktop crosshair (`attachDecisionChartInteractions`)** — Hover over
  history for prices and indicators on the left and available valuation
  data on the right. Collapse to one column when either group has just one
  row, such as a historical P/E reference. On narrow desktops, use the
  available side margins, then stack whole groups if the remaining three
  prices cannot fit alongside valuation. Keep each price sequence on one
  line at the normal text size. Forward dates replace indicators
  with scenario values. Align the last reading in each column above the
  shared terminal panel's bottom rule. Group names are accessible labels only.
  Touch gestures and layouts at or below 768 px never show a crosshair or
  floating panel.

### Private paper timing

Run `make serve` in the checkout with the
[private research ledger](../operations/valuation-research.md#tier-2-timing-portfolios).
Open `http://127.0.0.1:8000/terminal/` and enter `p dec <TICKER>`. Reload after
a new registration. Timing uses a single symbol beside the current price.
A full white dot with a mint rim means the whole paper order is scheduled.
Two halves show a split. The white half is scheduled for the first close.
The gold half awaits approval. A hollow first circle means wait. The dotted
connector sits inside the price label and has no calendar or price scale.
The terminal summary gives the dates, review and 20-session comparison with
the sector ETF. When the signal includes dates, the corresponding stretch
of the price line uses gold for trailing the ETF or mint for leading it.
The tint summarizes one comparison for that window and takes precedence over
RSI accents. A staged order retains its original review date.
Paper amounts belong to portfolio C at the base cost. The terminal's weights,
valuation verdict, scenario curves and portfolio table remain independent.

Only a local same-origin request to the loopback dev server can load the
current paper cue. The server verifies the private report and plan digests
and sends only the dates, schedule type, ETF and relative return. The public
site makes no timing request. A missing plan, blocked settlement, missing
signal for a new purchase, unverified price history, hidden chart labels or a
current verdict other than initiate or add suppresses the cue. The cue expires at the noon New York
registration cutoff on the entry date, including early closes. The date describes
the registered plan. It does not confirm a fill.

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
- `p dec <ticker>` prints the same dated USD comparison alongside the live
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
