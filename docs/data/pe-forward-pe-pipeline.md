# Forward P/E pipeline & the PER column

The position-page table's **PER** column shows `trailing/forward` P/E per holding.
The forward number is produced by a Python scrape, written into a generated JSON,
and **derived again on the frontend**. The two ends are coupled by one field name,
and a missing value degrades **silently** (trailing-only, no error) — so read this
before touching forward-PE in either `scripts/generate_pe_data.py` or
`js/services/dataService.js`.

## Data flow (Python writes → JS reads)

```text
scripts/generate_pe_data.py  ──writes──►  data/output/figures/pe_ratio.json
        (fetch_forward_pe)                        forward_pe.msci_pe_ratio
                                                          │
                                                          ▼
js/services/dataService.js   ──reads──►  PER column in position/ table
   fetchMarketRatiosForTickers → _calculateDynamicPeValues → formatPerDisplayForTicker
```

- `pe_ratio.json` is **also** consumed by the transactions P/E chart
  (`js/transactions/chart/renderers/pe.js`) — don't assume the table is the only reader.

## The VT special case (why this is fragile)

VT (Vanguard Total World, an index fund) has **no native forward estimate** —
`data/analysis/VT.json` has `market.forwardPe = null` and `market.forwardEps = null`.
So VT's forward P/E is **derived**, not fetched:

```text
forwardPE_VT = trailingPE_VT / msci_pe_ratio.ratio
```

`msci_pe_ratio` lives in `pe_ratio.json` under `forward_pe.msci_pe_ratio`
(`{trailing_pe, forward_pe, ratio, last_updated}`). The frontend applies the
derivation in **two** places — keep them in sync:

1. `fetchMarketRatiosForTickers` (`dataService.js` ~L179): builds the snapshot and
   attaches `snapshot.msciPeRatio` for VT.
2. `_calculateDynamicPeValues` (`dataService.js` ~L280): the daily derivation that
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

## Gotcha: repairing pe_ratio.json by hand

`data/` is generated (don't hand-edit — see CLAUDE.md). But a one-time regression
repair is occasionally warranted. If so: the file is written **compact** with
`json.dump(..., separators=(",", ":"))`. Re-serializing with `indent=` produces a
~660k-line diff. Match the original format:

```python
json.dump(data, f, separators=(",", ":"))   # not indent=2
```
