# Forward P/E pipeline & the PER column

The position-page table's **PER** column shows `trailing/forward` P/E per holding.
The forward number is produced by a Python scrape, written into a generated JSON,
and **derived again on the frontend**. The two ends are coupled by one field name,
and a missing value degrades **silently** (trailing-only, no error) — so read this
before touching forward-PE in either `scripts/figures/generate_pe_data.py` or
`js/services/dataService.js`.

Live trailing and forward P/E each use the market value of the holdings
with positive, finite multiples for that measure. An absent or null forward
multiple can use the sidecar. With no eligible holdings the result is
unavailable. A partial universe must never add unpriced earnings to the
denominator or missing holdings to the numerator.

Check the final harmonic mean as well as its inputs. Implied earnings
can underflow to zero or overflow even with finite prices and multiples.
Only publish a positive, finite result. The chart keeps its last close
when neither historical rescaling nor live data supplies a valid multiple.
An invalid position value or portfolio total invalidates the live basket.

In the terminal financial snapshot, EV/EBITDA uses a finite direct
multiple first, including zero. Otherwise it requires finite enterprise
value and finite, nonzero EBITDA. Decimal strings are accepted. Blank
strings, booleans, arrays and missing amounts display as unavailable.

## Data flow

[`write_pe_outputs`](../../scripts/figures/generate_pe_data.py) publishes two
files under `data/output/figures/` when the forward section is a dictionary.

- **`forward_pe.json`** supplies the [position service](../../js/services/dataService.js).
  `fetchMarketRatiosForTickers` reads `ticker_forward_pe` and `msci_pe_ratio`
  at the root for fallback values.
- **`pe_ratio.json`** supplies the [transaction chart](../../js/transactions/chart/renderers/pe.js)
  and [terminal statistics](../../js/transactions/terminal/stats/financial.js).
  It includes the full historical series and the nested `forward_pe` section.

The compact file must equal the full file's `forward_pe` section.
A missing section skips the compact write. Check for stale output before publishing.

## The VT special case (why this is fragile)

VT (Vanguard Total World, an index fund) has **no native forward estimate** —
`data/analysis/VT.json` has `market.forwardPe = null` and `market.forwardEps = null`.
So VT's forward P/E is **derived**, not fetched:

```text
forwardPE_VT = trailingPE_VT / msci_pe_ratio.ratio
```

The position page reads `msci_pe_ratio` directly from `forward_pe.json`
(`{trailing_pe, forward_pe, ratio, last_updated}`). The frontend applies the
derivation in **two** places — keep them in sync:

1. `fetchMarketRatiosForTickers`: builds the snapshot and
   attaches `snapshot.msciPeRatio` for VT.
2. `_calculateDynamicPeValues`: the daily derivation that
   actually feeds the cell. Guarded by `ratioSnapshot.msciPeRatio > 0`.

**If `ratio` is missing/null, both guards fail and VT shows trailing-only.** It is
not an error — the cell just renders `24.81` instead of `24.81/19.66`. This is the
same silent-degradation class as the chart-crosshair `dates`-field gotcha
(`docs/ui/chart-crosshair-layout.md`): a dropped data field reads as a plausible wrong
value, not a crash. **Verify forward-PE changes in the rendered table**, not just
green unit tests.

## The scrape is flaky → fail-open architecture

`scrape_msci_pe_data` (`generate_pe_data.py`) is a regex scrape of an MSCI HTML page.
It fails intermittently. When it failed on 2026-06-24, `msci_pe_ratio` went `null`
and VT's forward P/E silently vanished. The pipeline now defends in three layers —
each loads the **previous** `pe_ratio.json` (`existing_pe_data`) and carries good
values forward:

- `carry_forward_msci_pe_ratio` — if a run produces a `forward_pe` block but the
  MSCI sub-scrape failed (block present, `msci_pe_ratio` absent), reuse the last
  good ratio. Without this, a _partial_ success overwrites the good ratio with
  nothing.
- `carry_forward_ticker_series` — per-ticker net for `ticker_pe`/`ticker_weights`.
  A single flaky fetch (e.g. yfinance `info.trailingPE` returning null for VT)
  makes that ticker all-null on every date, and `valid_ticker_mask` then drops
  it from the file — silently recomputing the whole historical curve without
  one of the portfolio's holdings (this happened on 2026-07-23: VT, IHF, VNQ,
  VOO, VOX vanished and the curve rewrote ~2 points lower). If a ticker had data
  in the previous file but this run produced none, the previous series is
  rebuilt date-aligned (preserving `null` on closed/unheld dates, masking
  against `holdings_df` `abs(shares) > 0.01` to self-heal already-smeared closed
  positions, and forward-filling only genuinely new tail dates when active at
  the prior tail), and its anchor price is carried into `ticker_prices` (the
  frontend's realtime scaling needs it to keep the same EPS basis). Fresh data
  is never overwritten.
  Caveat: it carries from the _previous_ file, so if a broken file is already
  committed, the hole heals only on the next successful fetch.
- `recompute_portfolio_pe_from_ticker_series` — consistency net. `portfolio_pe`
  is computed from the run's `pe_map` **before** the per-ticker carry-forward,
  so without this step a restored ticker's line is present in the file while
  the portfolio line still excludes it (this happened on 2026-07-29: VT, ~29%
  weight, dropped from the harmonic mean across all history — the curve sat
  ~1.3 points low while the frontend realtime point still included VT, a
  visible seam jump with no portfolio-value move). This step recomputes
  `portfolio_pe` from the per-ticker series actually written, so fresh and
  carried data contribute to the harmonic mean on equal footing. Dates with no
  per-ticker data at all keep the run's value.
- `apply_fail_open_backstop` — general net before write: any top-level key the
  previous file had that this run produced empty/missing (`{}`/`[]`/absent) is
  restored. Covers `benchmark_pe`, `^IXIC` forward, etc. Fresh data is never
  overwritten.
- `warn_if_msci_ratio_stale` + `last_updated` stamp + `MSCI_RATIO_STALE_DAYS` —
  a successful scrape stamps `last_updated`; a carried-forward ratio that ages past
  the threshold logs a `WARNING` so a prolonged outage is visible, not silent.

These carry forward because each run writes the (possibly carried) value back, and
the next run reads it as its baseline — the good value propagates indefinitely until
a fresh scrape replaces it.

**Tests:** `tests/python/test_generate_pe_data.py` (helpers, fail-open, staleness)
and `tests/js/services/dataService.test.js` (`_calculateDynamicPeValues` VT
derivation). No unit test can catch a live scrape failing — the fail-open + stale
warning _is_ the guard.

## Historical PE is point-in-time (must not rewrite itself)

The trailing PE history in `pe_ratio.json` is built so past dates stay frozen:

- **Stocks**: `build_point_in_time_eps_series` is a step function over EPS
  anchors — each date uses the latest anchor reported on/before it. No time
  interpolation (it smeared future earnings into the past, so every earnings
  report rewrote the trailing year) and no bfill (dates before the first
  anchor stay empty).
- **Annual `income_stmt` EPS is deep-history fallback only.** Where ≥4
  quarterly reports cover a fiscal year, the annual anchor is skipped: it's a
  duplicate keyed at period-end (a ~2-month look-ahead leak), and for tickers
  like BRKB whose GAAP EPS includes unrealized investment gains it contradicts
  the quarterly series — that produced ±11% portfolio-PE cliffs at each FY-end
  and Q4 report date (fixed 2026-07-24).
- **ETFs have no historical EPS source** — Yahoo exposes only the current
  trailing PE, so non-manual ETFs render flat at today's value and their
  history still wobbles daily. `MANUAL_TICKER_PE_CURVES` (hand-sourced yearly
  anchors) is the only fix mechanism. VT is the big one.
- Residual: `quarterly_income_stmt` TTM anchors are keyed at quarter-end, a
  ~3-week look-ahead at quarter boundaries vs. the actual report date.
- **The earnings-dates feed can contradict the GAAP income statement.** On
  2026-09-29 Yahoo's `get_earnings_dates()` started serving _adjusted_ EPS for
  GOOG Q1/Q2 2026 (2.76/2.85 — excluding the unrealized investment gains that
  dominate GAAP EPS 5.11/9.11, while `quarterly_income_stmt` and
  `info.trailingEps` stayed GAAP). Because report-date anchors sort after
  quarter-end anchors, the step function adopted the adjusted TTM (11.30
  instead of 19.91) and restated ~2 quarters of GOOG (PE 17 → 30), lifting
  the portfolio curve ~2 points. `reconcile_ttm_with_quarterly` now replaces
  any earnings-dates TTM that diverges >10%
  (`EARNINGS_DATES_TTM_MAX_DIVERGENCE`) from the quarterly-statement TTM for
  the same quarter — the income statement is the authoritative GAAP source,
  same precedence as the BRKB annual-anchor rule. The two affected GOOG
  anchors are also pinned in `data/manual_eps_patch.json`.

## Repair and verification

Correct the inputs or generator and regenerate with `make twrr-refresh`.
Never edit generated data by hand. Run `make twrr-validate`, compare the
published files as described in [Data flow](#data-flow) and check the rendered
table. The [producer tests](../../tests/python/test_generate_pe_data.py)
cover both presence and absence of the forward section. The
[consumer tests](../../tests/js/services/dataService.test.js) check that
the fallback reads the compact file and avoids fetching the full history.

## Annual earnings research

Use `source scripts/agents/sec_user_agent.sh` with the configured private
EDGAR identity, then `venv/bin/python -m scripts.analysis.valuation_drivers`.
This independent research run writes dated private observations below
`.agents/state/valuation_drivers/`. It leaves the displayed PER, live EPS,
target multiples and trades unchanged. Unavailable downloads are recorded
and return a nonzero exit. Review missing and stale names before interpreting
any summary. Do not treat an old forecast as current after a failed refresh.
If a current-month shadow plan exists, check its date and digest and add
its symbols to the tracked universe. Record the digest and identify tickers
missing from the SEC map separately. Foreign issuers may lack eligible USD
US-GAAP statements. Per-share estimates refer to the filing share basis.

The model groups USD US-GAAP annual facts from
[SEC company facts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
by accession and fiscal period. It uses the first annual filing in the
180 days after year end and rejects incomplete or ambiguous observations.
Require positive sales and diluted shares. Reject an earnings proxy that
differs from reported diluted EPS by more than both 10% of the larger
absolute value and USD 0.02 before split normalization. This is a quality
screen. It can exclude real differences in numerator definition. Prefer
income available to common holders, then net income, then profit or loss.
Missing capex, operating cash or stock compensation disables the affected
cash forecast while leaving the earnings test available.
Annual periods must span 350–380 days with no gap between fiscal years.
Normalize per-share values and diluted shares for documented splits.
Compare the prior fiscal year's diluted shares with the comparative in
the next annual filing on the same adjusted basis. A difference above 1%
or a year-to-year share ratio outside two-thirds through 1.5 starts a new
history and clears training errors. This conservative screen can also exclude
legitimate recapitalizations. Keep earlier outcomes for audit and compute
mean errors only within the latest share basis. Count each issuer once when
comparing those errors across companies.
A gap restarts the rolling history. The next forecast needs four consecutive
filings, including one filed within the last 400 days.

For each of revenue growth, net margin, diluted share growth, free cash
flow margin and stock compensation as a fraction of sales, compare the
latest observation with its trailing three-year median. Start halfway
between the two. Shift toward the more accurate input using bounded
historical differences in absolute error and four neutral prior observations.
Evaluate only after the following annual filing becomes available.

The earnings proxy divides projected net income by projected diluted shares.
Differences from reported diluted EPS include numerator and accounting
effects. The cash proxy deducts capital spending and stock compensation from
operating cash flow. Report per-issuer mean absolute errors separately against
the fixed median and trend controls and, for earnings, last reported EPS.
A separate guarded EPS estimate retains last reported EPS until the adaptive
model beats that baseline in mean absolute error over at least three prior
resolutions. It then weights the adaptive estimate by the number of prior
resolutions divided by that count plus four. Reassess at each origin.
Use the same resolved periods per comparison. This retrospective replay uses
today's tracked universe and the current provider archive. It is subject to
survivorship and archive revisions. Prospective evidence starts with retained
dated outputs. Do not infer investment performance from these errors.

### Prospective annual forecasts

The same command keeps a private ledger under
`.agents/state/valuation_forward/`. A forecast is registered once per
symbol and fiscal year, at the actual UTC run time. The original filing,
per-share predictions, model file digests, blend weights and training
references stay frozen. A rerun cannot replace the original forecast.
The oldest eligible year-end is 351 days after the previous one, based
on the minimum annual span. Registration closes before that date. Forecasts
with at least 180 days remaining until this cutoff train separately from
shorter forecasts. Earlier archive replays do not count as prospective
observations.

Follow outstanding symbols until a valid next filing appears, including
companies that leave the current screen. Compare the original forecast with
reported diluted EPS and, when available, owner cash per share. Apply only
documented share splits since registration. Missing filings, inconsistent
share bases or discontinuities appear under `prospective.gaps`. For each affected
issuer, bound its entire vote between a loss and a win. Use the attainable
weight closest to one half. If the bounds span one half, keep equal weights.
A missing cash outcome bounds only cash when a cash prediction was issued.

For each target and lead-time group, compare the adaptive driver model with
last EPS or median-driver cash. Each issuer contributes its historical
fraction of wins on absolute error, with half credit for ties. Four neutral
issuer votes shrink the adaptive weight toward one half. Use only scores
observed before the current UTC date. The separate blend starts at equal
weights and is itself scored against the control. Inspect
`prospective.blendVsControl` for lower, higher and tied absolute error counts.
Compare with `prospective.blendVsEqual` to isolate the effect of learning
relative to a constant 50/50 mixture of the same two estimates.
No forecast changes live assumptions, orders or portfolio sizing.
