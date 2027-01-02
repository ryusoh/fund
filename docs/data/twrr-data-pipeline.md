# TWRR data pipeline — silent-failure modes and the validation gate

Read this before touching `scripts/twrr/`, `scripts/ratios/calculate_ratios.py`,
or anything that consumes `data/output/balance_series.json`.

## The data path (balance chart)

```text
transactions.csv
  → step01 load → step02 splits → step03 fetch prices (yfinance batch
    → single-ticker → stooq fallbacks; writes historical_prices.parquet/.json)
  → step04 holdings × split-only closes, ex-date income → daily_market_value.parquet
    → checkpoints/holding_closes.json → composition, geography, P/E
    → yield_data.json
  → step05 cashflows → step06 TWRR → step07 plot
  → ratios/calculate_ratios.py → data/output/balance_series.json
  → js/transactions/dataLoader.js loadPortfolioSeries()
    merges a real-time point from realtimeData.js
    (holdings_details.json × fund_data.json / Cloudflare Worker prices)
  → terminal `plot balance` / contribution chart
```

The real-time point comes from a **different share-count source**
(`holdings_details.json`) than the historical series (transactions checkpoint).
Drift between the two shows up as a jump at the seam.

`data/transactions.csv` columns are Title Case (`Trade Date`, `Order Type`,
`Security`, `Quantity`, `Executed Price`), while `step01`/`step02` checkpoints
(`data/checkpoints/transactions_with_splits.parquet`) use snake_case
(`trade_date`, `order_type`, `security`, `quantity`, `adjusted_quantity`,
`executed_price`).

The broker split ledger uses the first trading date in the new units.
Only trades strictly before that date change quantity. A repeated ratio
for the same symbol and date applies once, including equivalent fractions.
A conflicting multiplier or a repeated factor on consecutive sessions
stops the run for review. Before 2018 the check uses consecutive calendar
days. Different ratios on the same date require manual verification.
Automatic imports reject these before writing any trades. Step 04 also
checks paid executions against the
final split-only closes. A persistent split-sized discrepancy across at
least two trade dates triggers review. It never sets a conversion factor.

## Closed calendar, controls and recovery

Use the [holdings CLI](../operations/cli-commands.md#record-trades) to log
executions in `trades/pending.csv`. Each row identifies the released ledger
it extends. The CLI records a checksum of the batch. The nightly job checks
that checksum, the released inputs, projected holdings, cost limits and the
completed US session before applying the fills
and rebuilding the holdings baseline in its isolated checkout. It commits
the cleared queue, trades, holdings, baseline and regenerated reports together
only after validation. Pages defers
while any fills are pending. `make financial-check` still verifies the entire
last closed release, including its original input digests.

Finalized cells and monthly P&L come exclusively from
`historical_portfolio_values.csv`. Until the next trading session has a
ledger row, its cell can show provisional P&L from current-session quotes
and the latest FX rates. Published ex-date dividends from
`checkpoints/dividend_cache.json` count toward P&L on opening shares,
without increasing equity value. The calendar reprices the published USD
shares in `output/holdings.json` against the latest `^LZ` closing prices in
`output/performance_series.json`. The date, position weights and total must
match the last ledger close. The positions table uses a separate price
feed that can differ by cents. Trades since publication enter P&L with
the next ledger refresh, which replaces the estimate. Inconsistent opening
data, missing quotes or dividend histories, invalid rates or a gap in
sessions leave the cell blank.

Step 06 and the calendar share an opening-capital convention. Convert the previous
close at its own rate. Convert today's trades, income, internal settlement
and closing value at today's last known rate. Subtract opening value and
external contributions from closing value plus withdrawals, gross income
and internal cash. Divide that gain by opening value plus contributions.
The first close establishes the baseline. Link daily growth factors within
each month and sum gains in each reporting currency. A balance change can
include deposits and appears separately. Intraday quotes never replace a
closed day. Transaction turnover and estimated FIFO gains use closing FX,
while cumulative investment sums external flows at their individual dates.
Holdings costs use the separate holdings-detail anchor. Missing fees are
assumed zero. The reports cannot establish tax basis.

The portfolio points in `performance_series.json` carry a USD index and
`wealth` levels linked separately in CNY, JPY and KRW. The last point also
holds `closingFx`. A live price estimate scales each prior local level by
the price factor and the ratio of live to closing FX. If FX expires, the
foreign series stops at the last close. Benchmark levels still convert at
the observation rate. The release reconciles daily local P&L independently
as USD P&L at today's FX plus yesterday's equity times the change in FX.

Ignore off-session quotes before restoring dividends, including for delisted
stocks. LLAP's frozen opening on 2023-12-17 at 0.86 is the single exception
when it is both the first holding and the first archived quote. A disposal
consumes FIFO lots even if fees eat all the proceeds. A carried US index
close is unavailable as an annual boundary. Constant excess returns have
no Sharpe ratio and a singular market fit has no beta or alpha.

Generate each release in a clean checkout. The nightly job uses an isolated
runner. A successful Git push switches the entire dataset and Pages uploads
only a checked revision. `make financial-release` replays the trades,
splits, distributions, positions and cash flows offline before writing
`data/output/financial_release.json`. `make financial-check` repeats the
replay and compares the manifest, calendar, four balance and funding series,
compressed copies and transaction statistics. Required schemas and shards
must exist. Composition, sectors and marketcap are generated together during
deployment. Use `venv/bin/python scripts/figures/generate_deploy_figures.py`
before `make twrr-validate` in a fresh checkout.

- A missing position, missing price, wrong session, invalid FX, unmatched
  sale above 0.01 share, stale checkpoint or mismatched report blocks the
  batch. Each USD regular close must agree with the corresponding ledger
  mark within the larger of one cent and 0.1%. Every symbol requires a dated
  regular close in `fund_data.sources.json`. Check the last completed
  session at retrieval, the currency and the price. Reject future retrievals.
  The nightly `--live` check also requires the latest completed session.
  Revalidate after rebase and rebuild if inputs changed.
- The independent FX snapshot records the oldest observation date, retrieval
  time and each currency's carry status. Reject observations older than four
  calendar days and do not roll a failed quote into a new snapshot.
  The historical CSV stores the calendar age of each non-USD rate in
  `<currency>_AGE`. The original quote date equals the row date minus that age.
  Backfilled rows and daily snapshots retain the days already used. The
  calendar, balance backfill and ratio pipeline add the distance to the
  requested date before applying the four-day limit. For legacy rows the
  only available date is the recorded row date. Chart payloads contain
  only rates.
  A later FX row can publish independently. A revision inside the closed
  window requires a new ledger release.
- The valuation snapshot owns its own inputs and output digests.
  `venv/bin/python -m scripts.analysis.valuation_snapshot --pages` defers Pages on a mismatch in
  closing prices, performance, cached EPS or the analysis engine until
  analysis sync completes. Standalone FX does not change this dependency.

### Financial exceptions

The portfolio maintainer owns the exceptions in
`data/output/financial_release.json`. [Release limits](../../scripts/portfolio/financial_quality.py)
pin the reviewed trade prefix, cost differences, disposal quantities and
archived evidence. The review date stays fixed across refreshes. Writes and
live checks block overdue P1 exceptions using the later of UTC today and the
ledger cutoff. Historical checks use the release cutoff.

The holdings CLI permits ordinary manual fills without fees or funding
tags. The release counts these defaults in the same disclosures as the
legacy exceptions. Each CLI fill gets a row number and content digest in
`data/checkpoints/manual_fills.json`. The gate verifies these rows separately
from the pinned historical prefix. A changed receipt, an undocumented import
with missing fields, a new off-session fill or inferred reinvestment still
blocks the release.

- **P1** requires broker lot allocations, contribution or reinvestment
  records, and original share units or dated corporate action notices.
- **P2** requires execution dates with exchange time zones and explicit
  fees, including a reported zero.
- **P3** requires fractional share quantities and cash in lieu for each
  unmatched disposal.

Keep identifying statements private. Reconcile the affected trades and splits
to those records, then regenerate the anchor and reports. Update the limits
only after reviewing the old and new values and evidence together. A smaller
count alone cannot establish that the same trades were reviewed. Never advance
the date automatically or book unknown costs as realized gains. The signed
`costDifferenceUSD` measures the replay average less the recorded average,
multiplied by the recorded share quantity. It does not measure investment loss.

### Nominal closing history

[Nominal history](../../scripts/portfolio/nominal_history.py) verifies the
unadjusted Stock Analysis daily low, close and high over each exited holding
window. Source URLs and bars in that order after the date are retained in
`data/checkpoints/nominal_history.json`. The source field `c` is the close.
Use `capture` with the checkpoints directory, a symbol-to-response-path map
and the distribution frame to stage additional observations for review.
Review the source identity and corporate actions before pinning the digest.
Require a complete exchange calendar, a flat ending position, no intervening
splits or payments, and every fill within one cent of the daily range.
The verified window supersedes the vendor adjustment for ledger prices.
A later purchase uses the subsequent feed. Rebuild the series offline and
check trade cash, income and terminal value before accepting the revision.

### Revisions and restoration

Keep the source commit and correction reason in the review. Read the
original and revised series independently. This example records every
changed date, field, before and after value and delta. Blanks indicate an
absent row or field. Keep these working files private.

```sh
mkdir -p scratch
git show "$previous":data/historical_portfolio_values.csv >scratch/original.csv
venv/bin/python -m scripts.pnl.calendar_revisions scratch/original.csv \
  --reason "$reason" >scratch/revisions.csv
```

Restore the entire last verified commit into an empty directory with
`git archive "$verified" | tar -x -C "$empty"`. Use the matching dependencies,
run the figure generator, `make financial-check`, `make twrr-validate` and
the valuation readiness check there. Compare the closing value, wealth
index and funding totals with the archived release before promotion.
A release rollback loses updates since that commit until replayed.

Broker imports serialize on the ledger, split and state directories. A
private undo journal precedes all replacements. Resume the same statement
with `--apply` after a crash. An unexpected file or account stops recovery.
Back up the private state directory, including activation, journal and
receipts, consistently with the CSVs while the writer is stopped. Public
Git snapshots cannot restore private source IDs. If the receipts or the
journal are missing after an interruption, reconcile with the original
statements before resuming imports. Never publish private recovery files.

## Equity returns and the valuation clock

`bin/update-all` fetches FX and fund prices, then runs `make twrr-refresh`
to rebuild the ledger, calendar and release manifest. Both fetches must
succeed before the rebuild starts. The command validates the release against
the latest completed session before reporting success.

For a repeatable check on
existing inputs use `TWRR_OFFLINE=1 make twrr-refresh` followed by
`make twrr-validate`. Offline mode starts from the existing clean and
split-adjusted transaction checkpoints. It also uses cached dividends,
metadata, earnings, FX, rates, and the P/E benchmark window. It cannot
incorporate newly edited CSVs or extend the window. Use a fresh full run
for those changes. The plot renderer needs its local Chromium dependency.

**Units and income.** The equity sleeve measures trades as funding or
redemptions. The first close sets the index to one. Step 03 keeps the
unfilled observation dates in `historical_prices.json`. On a fresh
download it also saves split-only `Close` values for traded names in
`checkpoints/quoted_closes.parquet`. Market value uses shares and prices
on the same split basis. It credits the previous close's shares with the
gross distribution on the ex-date, including positions sold that day.
The trailing yield report uses the same ledger. Tax withholding, broker
cash balances and intraday trade timestamps are unavailable.

The original checkpoint used `Close` for names ending in `X` and
dividend-adjusted prices for other names. When the original close is
unavailable, infer the latter names' prices from the vendor's backward
adjustment convention. If $A_t$ is the adjusted price, $P_t$ is the
split-only close, and $D_s$ the distribution on $s$, anchor the final
observed close at adjustment factor one. Then

$$
P_t = A_t\left(1 + \sum_{s>t}\frac{D_s}{A_{\mathrm{prev}(s)}}\right).
$$

This estimate assumes complete split-adjusted distributions and an
aligned price history. A changed corporate action, incomplete distribution
history or provider rebase requires reconciliation. Missing held-session
prices fail the ledger except for explicitly delisted positions, where a
prior mark is carried with a warning during diagnostics. The release gate
requires observed quotes even for these positions and their sale dates. An earned distribution without an
ex-date observation fails. There is no backward fill of an opening mark.

**Archived units after an exit.** A provider can restate old bars after
a later corporate action. If the account already sold the shares, the split
need not exist in the broker ledger. The
[unit check](../../scripts/portfolio/archive_units.py) uses only dated
provider actions to set a candidate conversion. It requires a closed
position, consistent split factors at every fill, matching historical closes
and distributions throughout the traded window, and every paid execution
inside the converted daily range within one cent. Only whole-number
splits, their reciprocals and three-for-two qualify. An unusual action or a
systematic range mismatch stays on the review list at its original units.
Resolve these exceptions against the broker and the issuer.

CVLG's [2024 Form 10-K](https://www.sec.gov/Archives/edgar/data/928658/000143774925005696/cvti20241231_10k.htm)
reports one two-for-one split after the close on December 31. When the
archive contains a factor of two both that day and on January 2, 2025,
count it once on the first trading day after the action. This exception
applies only to a position already closed before December 31 and retains
every price, distribution and execution check.

`data/checkpoints/archive_units.json` records the dated actions, hashes of
the evidence and inputs, and unresolved checks. A certified factor multiplies
the historical price, distribution and per-share earnings. Share counts and
execution cash stay in ledger units. A changed trade, price or distribution
in the certified window interrupts replay. Never estimate a conversion by
dividing a fill by the closing price. Ordinary offline runs reuse the
checkpoint without downloading evidence.

**Accepted legacy and disclosed proxy exceptions (closed positions only).**
For the seven legacy positions lacking recoverable broker statements, the
portfolio maintainer approved a hybrid disposition on 2026-12-30:

- **`VFFSX` and `VIEIX`** (which otherwise create −\$5.7k and −\$22.1k exit-day
  valuation artifacts and distort Dec 2024 and Mar 2025 monthly returns) use a
  pinned, explicitly labeled `ESTIMATED` total-return proxy in
  `data/checkpoints/proxy_units.json` (SHA-256 pinned in
  `scripts/portfolio/financial_quality.py` and tracked in
  `financial_release.json` under `proxyEstimatedArchiveUnits`). Retained
  quarterly distributions are folded into the unit NAV (ex-date cash zeroed),
  while `VFFSX`'s `2024-12-23` distribution is scaled to match its
  reinvestment fill. Every paid fill is checked against the pinned proxy within
  \$0.02/share (actual max residuals: \$0.0073 `VFFSX`, \$0.0056 `VIEIX`).
- **`HHH`, `LH`, `VMVAX`, `VSIAX`, and `VTPSX`** (< 0.01 pp combined cumulative
  TWRR impact) stay at their raw observed prices and trades with no estimated
  conversion, listed under `acceptedLegacyArchiveUnits` and `archiveEvidence`
  in `financial_release.json`.
- Do not add new symbols to `proxy_units.json` without explicit maintainer
  sign-off; replace these entries immediately if original plan/broker
  statements are recovered.

To check a new archive, retain the source outside Git. Use a sorted Parquet
table with a two-level index named `security` and `date`. Use the ledger
symbol and the exchange-local date with no timezone. For each closed name,
request `yfinance.download` with `auto_adjust=False` and `actions=True`,
using the aliases in step 03. Include the full traded interval and later
corporate actions through the inspection date. Drop rows without a close,
keep `Close`, `Low`, `High`, `Stock Splits` and `Dividends`, plus `Capital
Gains` for funds. Retain zero cash on non-payment dates. A partial file
cannot replace a previously checked name or silently downgrade a conversion.

```sh
TWRR_ARCHIVE_QUOTES=scratch/quotes.parquet TWRR_OFFLINE=1 make twrr-refresh
make twrr-validate
venv/bin/python -m scripts.analysis.return_inference
```

The last command checks the daily accounting identity before reporting
inference on the common sample. Read `accounting.pendingArchiveReviews`,
`missingFeeFills`, `assumedFundingFills` and `offSessionFills` with the
estimates. These counts measure different issues and may overlap. A blank
fee remains unknown even when the calculation uses zero. A reported zero
is a known fee. Late postings keep the recorded trade date.

**Cash timing.** The daily approximation places gross external purchases
$C_t$ at the open and net sale proceeds $W_t$ at the close. Fees increase
purchase cost and reduce proceeds. The investor-signed `cashflow` equals
$W_t-C_t$. Let $V_t$ be closing market value, $I_t$ the ex-date entitlement
and $J_t$ the signed settlement cash of explicitly internal transactions.

$$
1+r_t=\frac{V_t+W_t+I_t+J_t}{V_{t-1}+C_t}.
$$

Internal buys consume recognized cash, so a tagged dividend reinvestment
does not earn income twice. Untagged trades retain the external default.
An empty day with no flows links at one. Unfunded positive value or
negative proceeds fail. A sale at 110 against 100 of opening equity links
at 1.10 even after full liquidation. This daily convention can differ
from an intraday, cash-account TWRR.

**Reinvestment evidence.** A linked buy carries `Cashflow Type=Internal`
and the distribution's `Reinvestment Ex Date` in YYYY-MM-DD format.
`Reinvestment Source=Broker` requires a positive `Reinvestment Amount`
in the trade currency before separately recorded fees. This principal
overrides quantity times the recorded price for settlement and lot cost.
`Inferred` uses quantity times price, leaves the amount blank and counts
as assumed funding in the audit. The pipeline never infers a link from
the size or timing of a new trade. A standalone cash distribution adds
no shares. Filtered and full transaction totals include reinvested
principal in gross purchases. Net contributions include only external
funding, with fees.

OFX `REINVEST` records lack a verified ex-date and principal mapping.
The importer stops before writing the statement. Supply a mapped USD
CSV with a verified symbol, `cashflow_type=Internal`, `reinvestment_ex_date`
and `reinvestment_amount` (principal exclusive of any separate fee).
Before writing, the importer replays the combined trades and splits.
It checks the local dividend cache against opening split-adjusted shares
and earlier purchases for the same claim. A late trade preceding an
ex-date or a new split also triggers a check of affected earlier claims.
Failed validation leaves trades, splits and receipts unchanged.
Reconcile any closed-position unit conversion before reopening that symbol.

On the ex-date only opening shares earn income. Each linked purchase
deducts its cost on the trade date, including later purchases and partial
reinvestments. Total linked principal per security and ex-date cannot
exceed 101% of the entitlement. The 1% allowance covers rounding of
per-share cash and quantities. The check applies across multiple fills
and dates. Ordinary purchases on those dates retain their own funding.

The historical reconciliation through 2026-12-28 linked 27 purchases to
unique reinvestment descriptions and net debits in the ledger at
`37f19da05`. Another 31 purchases matched the split-aligned entitlement
within 1% over a 45-day search window, individually or as a same-day
group. Fourteen were fund purchases at the ex-date NAV within 1%.
Seventeen settled as purchases on the first market session after the
published payment date. These 31 remain estimates. To replay a corrected
CSV against the same frozen window, first run
`python scripts/twrr/step01_load_transactions.py` and
`python scripts/twrr/step02_apply_splits.py`, then the offline refresh
and validation commands above.

**Live prices and benchmarks.** A later price-only point can be appended
only for the next scheduled US session. Each dated quote must give
the same previous close within a cent. The total and every position must
reconcile to the published USD balance and `closingWeights` within one
part per million of that balance. The terminal excludes provisional equity
points and restores the published value under a same-day benchmark update.
An index level carried through a US session is marked `carried`. It can be
drawn but cannot create an observation or bridge two missing returns. The filtered balance chart and its snapshot use split-only
per-symbol shards under `data/historical_prices/held/`, backed by the
same `holding_closes.json`. A missing held mark ends the series at its
last verifiable date. Net cash returned for appreciation includes internal
settlements, so reinvestment does not add a second dividend.
Balances use the last available FX rate on or before each valuation date.
For each currency the updater chooses the latest eligible observation by
date, rejects conflicting same-day values and counts calendar days from
the original observation. A gap fill cannot replace an existing row or
restart the four-day limit. A same-day retry cannot regress freshness.
Contributions convert each cash flow at its own as-of rate before summing.
An FX move alone cannot change historical net funding. Price index overlays
start on the first available as-of close. Each CAGR uses its own date span
and reports any difference from the portfolio window. For the S&P 500,
Nasdaq Composite and Dow, ignore off-session prints and require a real
scheduled closing observation beneath any weekend padding. A carried close
cannot establish CAGR or a year-end return. Account wealth can reach zero
and records a total loss. A zero opening level cannot start another return.
For matched CAPM and HAC intervals
see [performance attribution](../fermat-pascal-kelly-system.md#6-portfolio-risk-performance--factor-attribution).

## Silent-failure modes (all produce wrong data with no error)

1. **All-NaN batch column counted as fetch success.** yfinance sometimes
   returns a ticker column that exists but is entirely NaN (rate limit,
   transient upstream gap). Fixed 2026-09-03: `step03` treats all-NaN as a
   failure so fallbacks run. (The 2026-09-02 ANET incident: one flaky run
   wiped ANET's entire history → balance understated ~45%.)
2. **Missing price during valuation** — `step04` forward-fills only from a
   previously observed quote; it never backfills from the future. If a
   positive position still has a missing, non-finite, or non-positive
   price, the run fails before writing either holdings or market-value
   checkpoint instead of silently valuing the position at $0.
3. **Flat-lining staleness** — `ffill().bfill()` in step03/step04 carries a
   stopped series at its last price forever, no error. Two variants: a ticker
   that stops trading, and a **stale upstream snapshot** — 2026-09-22: an
   Actions-congested run hit Yahoo at 20:04 ET while its equity daily bars
   still ended at Friday, though the index bars in the same response had
   Monday. All 172 tickers counted as fetch successes and the ffill
   flat-lined a real trading day. Defenses: step03 ends the date range at
   the last _completed_ session (a forming today-bar is never a close),
   `refresh_stale_tails` refetches tickers whose tail lags the benchmark
   indices (the market-was-open oracle), and the gate's fleet freshness
   check (below) fails the run when the refetch doesn't cure it.
   **The ~20:00-22:00 ET Yahoo rollover window is a systematic variant of
   this**: at the 20:00 ET overnight open Yahoo rolls equity daily bars to
   the next session and the just-completed session's bar temporarily
   vanishes (indices don't trade overnight, so they stay current). Actions
   congestion regularly delays the 21:15 UTC run into this window —
   2026-10-07/08: all 165 equities missing the just-completed session and
   the yfinance/stooq refetch no-opped for every one (a 21:57 ET run was
   clean, so the window settles by ~22:00 ET). The recovery layers are:
   (1) when a majority of the fleet is stale and the run is inside
   20:00-23:30 ET, step03 waits 15 minutes and refetches, up to 15 attempts
   spanning the full window (four attempts exhausted run #340 at 21:22 ET);
   (2) `fetch_polygon_daily_closes` backstops still-stale tails with Polygon
   grouped daily bars (one call per missing date covers all US tickers) as a
   fail-open extra layer. It uses the version-stable grouped-daily REST API
   directly, with bearer credentials kept out of query parameters, because
   run #340's unpinned SDK no longer exposed `get_grouped_daily_aggs`.
   `update_fund_data.py` likewise calls the snapshot REST endpoint directly;
   no Polygon SDK remains in the dependency graph (the 1.x SDK also conflicts
   with the repository's `certifi` security floor);
   (3) `fetch_alpaca_daily_closes` backstops whatever is still stale with
   Alpaca bulk daily bars; (4) `fetch_alpaca_snapshot_closes` independently
   recovers from a bulk-bars 403 (also run #340), requesting bounded symbol
   chunks and accepting only `dailyBar`/`prevDailyBar` entries whose own
   session date exactly matches the missing close. A forming overnight bar or
   latest trade is never substituted. Alpaca needs
   `ALPACA_API_KEY`/`ALPACA_API_SECRET` in the "Run TWRR pipeline" step env
   and only covers US-listed equities/ETFs (mutual funds and indices come
   back absent). `refresh_stale_tails` returns the post-backstop laggards, so
   a rescued fleet does not keep polling Yahoo through the window. Finally,
   Yahoo can stamp the benchmark tail date while repeating the prior equity
   close, which date-only recovery cannot detect (2026-11-03 run #335: all
   four held tickers failed the gate's forward-fill check).
   `_correct_flatlined_tail` detects that fleet-wide signature when a
   benchmark moved and tries both Alpaca endpoints for same-date official
   closes; unresolved tickers remain in the rollover retry path, and the
   validation gate still refuses to commit if every provider stays stale.
4. **`delisted_tickers.csv` ∩ holdings** — a held ticker wrongly on the list
   is skipped by step03 → $0 forever.
5. **Delisting decay (silent history collapse → purge outage)** — when a
   previously traded ticker is acquired/delisted, Yahoo Finance often decays it
   in two phases: first shrinking its history to 1–2 final bars (or a partial
   trailing slice, e.g. `ROKU` `1601 -> 80 -> 2`), then dropping it completely
   (`possibly delisted; no price data found`) while `pandas-datareader >= 0.11`
   no longer implements `stooq`. Phase 1 silently overwrote 6+ years of history
   with the final acquisition price via `step03`'s `ffill().bfill()` while the
   parquet row-count check saw `2358 == 2358` (`CTRA` and `GTLS` were also
   corrupted this way before being frozen in `overrides` with `nunique == 1`),
   and Phase 2 broke `TWRR Refresh` in Dec 2026 (`CBZ`, `ROKU`, `WBD` regressed
   `2358 -> 0`). Defenses:
   - `step03` (`load_existing_raw_prices` + `preserve_existing_history`) loads
     the committed `data/historical_prices.json` and preserves any ticker whose
     fresh response is missing or collapsed (`_is_collapsed_history`), so an
     unannounced delisting never wipes committed history or breaks the pipeline.
   - `step03` (`select_live_and_frozen_tickers`) also automatically freezes
     closed positions (zero or a bounded negative residue) once raw prices or
     overrides cover their `[first_trade_date, last_trade_date]` window
     (with a 7-day buffer on exit, and `nunique > 1`). Only currently held
     tickers, benchmarks, and uncovered/recently closed positions are fetched
     live from Yahoo — preventing future delisting failures on closed
     micro-positions and protecting historical TWRR from retroactive post-exit
     stock splits. Any positive reopening resumes live fetching.
   - Downstream generators extend the same closed-position / cache protection:
     `generate_yield_data.py` skips delisted and already-cached closed tickers
     without overwriting non-empty cached dividends on transient errors;
     `generate_geography_data.py` caches resolved stock countries in
     `data/ticker_metadata.json` and skips delisted tickers; `generate_pe_data.py`
     loads `data/delisted_tickers.csv`, serves closed stocks from
     `fetched_eps_cache.json`, and reuses committed ETF P/E series for closed
     ETFs; `step07_plot_twrr.py` reuses local benchmarks from
     the unfilled `data/historical_prices.json`; and `twrr-refresh.yaml` enables pip
     caching with `concurrency` serialization.
   - `step_validate` (`check_no_raw_coverage_regression`) checks raw
     `data/historical_prices.json` against `HEAD` for row-count or
     unique-price collapses hidden behind `ffill().bfill()` (allowing repairs
     where `nunique <= 1` becomes multi-valued).
   - `freeze_delisted_prices.py` rejects flatlined (`nunique <= 1`) or
     post-first-trade-truncated series, searches `historical_prices.json` git
     history newest-first, and purges stale prior override rows for re-frozen
     tickers before concatenating.
6. **Fractional positions and closure** — the price and valuation steps
   use the same trade-date balances. Include positive shares even after a
   reverse split. On sales, cancel roundoff relative to gross share turnover
   since the previous closure. Preserve the review of unmatched proceeds
   independently. A bounded legacy oversale (for example, `-0.00074` shares)
   does not need live quotes and cannot consume the next funded purchase.
   The lot replay retains estimated or indeterminate cost flags when a
   positive legacy lot remains. Check daily marks, distributions and the
   entire linked path after a split, including positions already sold.
7. **Bot data commits carry `[skip ci]`** — the generated-data commit bypasses
   the CI gate entirely; only `twrr-refresh.yaml`'s own steps guard it.
8. **Generated-but-not-committed artifacts freeze silently** — a data file the
   workflow writes but omits from its `git add` list never updates on the
   deployed site, with no error anywhere. (2026-09-08: `data/prev_close.json`
   froze at its first commit; /position/ day-change diffed live prices against
   a days-old baseline. The sidecar was removed 2026-09-09 — the baseline is
   now `fund_data.json` itself.) `tests/python/test_twrr_refresh_workflow.py`
   guards the commit list for the price artifacts.

## Position day-change baseline (`fund_data.json`)

The `/position/` day-change column diffs live prices (Cloudflare Worker, static
fallback) against `data/fund_data.json` itself — the latest official
regular-session close per held ticker, written nightly by
`scripts/data/update_fund_data.py`. Consumed in `js/services/dataService.js`
`processAndEnrichHoldings` as a plain `{ticker: price}` map, gated to trading
days by `isTradingDay`.

- **The fetchers must return the official close of the last _completed_
  session, never a forming bar or latest trade** — latest-trade fields carry
  after-hours drift, and a provider's "current daily bar" is only the
  completed session between the 16:00 ET close and the 20:00 ET overnight
  open. The scheduled run lands at 21:15 UTC (17:15 ET), but Actions
  congestion can delay it past 20:00 ET (2026-09-22 incident: a ~3h delay made
  Alpaca's `dailyBar` the forming _overnight_ bar, and the next trading day
  diffed live prices against mid-overnight quotes). So each fetcher selects by
  session date vs. run time instead of position: yfinance drops today's daily
  bar while the session is still open (`_last_completed_close`), Alpaca picks
  `dailyBar.c` vs `prevDailyBar.c` (`_select_alpaca_close`), Polygon `day.close`
  vs `prev_day.close` (`_select_polygon_close`), each falling back to the
  latest trade when no daily bar is available. A bar dated before today
  (weekend/holiday run) is always completed and used as-is.
  **Yahoo rolls its daily bar to the _next_ trading day at the 20:00 ET
  overnight open**, so during the 20:00-24:00 ET window the forming bar is
  dated _tomorrow_ and a same-day comparison does not catch it (2026-09-30
  incident: a run at 20:27 ET wrote overnight quotes as the baseline — VT's
  baseline landed 0.8% high and flipped the next session's day-change sign —
  and PDD's fetch failed outright, so `main()`'s retain-on-failure kept the
  previous night's forming-bar value for a second day).
  `_last_completed_close` therefore drops the last bar whenever it is dated
  _after_ ET-today, not only when dated today before 16:00 ET.
- **Never pass `feed=overnight` to the Alpaca snapshots call.** With the
  overnight feed, `dailyBar`/`prevDailyBar` are overnight-_session_ bars
  (20:00-04:00 ET), not regular-session bars, so `_select_alpaca_close`
  returns an overnight-session close as the baseline (2026-10-01 incident:
  the 20:45 ET run wrote VT 158.75 / GOOG 348.48 vs. true closes 157.80 /
  334.93; the prior night Alpaca 403'd and the yfinance fallback wrote
  correct values). The feed parameter dates from when this script fetched
  _live_ prices via `latestTrade`; for a completed-session baseline it is
  pure poison. The default feed keeps the daily bars regular-session, which
  the session-date selection handles in every window.
- **Alpaca and yfinance disagree on the same official close by cents** —
  verified 2026-10-14: Alpaca's 2026-10-13 closes were VT 159.73 / GOOG 349.60
  where yfinance (and the TWRR parquet) had 159.76 / 349.52. Fetch priority
  flips with run time (yfinance-first 04:00-20:00 ET, Alpaca-first overnight),
  so the committed baseline's provider depends on when the run landed.
  Negligible at cent scale, but it makes a same-evening rerun non-idempotent
  and can move the /position/ day-change by a tick; if that column ever looks
  off by a few cents, check which provider wrote the baseline.
- After-hours the live quote ≈ the baseline, so the day change reads ~0 / the
  pure after-hours drift by design.
- The previous `prev_close.json` sidecar was removed (2026-09-09): written
  before the pipeline appended the latest close, it was always one trading
  session stale during the following session (two after a holiday).

## Real-time prices & 23/5 schedule (`worker/src/index.js`)

Live quotes (`api.lyeutsaon.com`) and the nightly baseline (`data/fund_data.json`)
are intentionally split:

- **`data/fund_data.json`** (`scripts/data/update_fund_data.py`) holds the
  `16:00 ET` official regular-session close for day-change baselines and offline
  fallback. `_OVERNIGHT_START = 20:00 ET` stays conservative because official
  closes are still set at `16:00 ET` and Yahoo/ATS rollovers can still begin at
  `20:00 ET`.
- **`worker/src/index.js`** serves live prices across five ET session states:
    - `regular` (`09:30–16:00` Mon–Fri, `60s` TTL): Alpaca default feed → Yahoo
      fallback.
    - `extended` (`04:00–09:30` & `16:00–20:00` Mon–Fri, `300s` TTL): skips Alpaca
      IEX and serves Yahoo `preMarketPrice` / `postMarketPrice`.
    - `pause` (`20:00–21:00` Mon–Thu maintenance halt, `300s` TTL): skips Alpaca
      IEX so Yahoo retains the `20:00 ET` post-market quote instead of reverting
      to `16:00 ET`.
    - `overnight` (`21:00–04:00` Sun–Thu nights, `300s` TTL): Alpaca
      `feed=overnight` → Yahoo `overnightMarketPrice` fallback.
    - `closed` (Fri `20:00`–Sun `21:00`, `3600s` TTL).
- **Frontend session rollover:** `getEffectiveTradingDate()` in
  `js/utils/date.js` rolls Sun–Thu `>= 21:00 ET` forward one calendar day so
  `/position/` day-change, `/calendar/` live PnL, and `/terminal/` realtime
  points light up when the 23/5 week opens on Sunday at `21:00 ET`.

Both Worker caches, including last-known-good prices, belong to one dated
ET trading window. A weekend shares one closure key. The overnight window
uses the following session date on the evening before midnight. Crossing
a session boundary requires a fresh quote. A partial fallback never refreshes
the stored observation. The live dashboard checks each FX observation's age
at the target session before using its rate.

## The gate

`make twrr-validate` (`scripts/twrr/step_validate.py`) runs in
`twrr-refresh.yaml` **between the pipeline and the auto-commit** and fails the
run — so nothing is committed — when:

- a held ticker lacks a non-NaN price in the last 7 days (modes 1–4),
- any ticker's non-null price count drops vs the committed parquet at `HEAD`
  (full-history wipes, deterministically) or its raw `historical_prices.json`
  count / unique-price count collapses vs `HEAD` (mode 5, Phase-1 delisting
  collapse hidden behind `ffill().bfill()`),
- a held ticker is on the delisted list (mode 4),
- the held fleet lags the benchmark indices' (`^GSPC`/`^IXIC`/`^DJI`) last
  price date — one lagger is a halt or a non-US calendar, a majority means
  the upstream snapshot was stale (mode 3, second variant),
- the historical tail and the real-time balance differ by > 10% (seam drift).

Since WO-P5e, `make twrr-validate` also runs `make reconcile-holdings`
(`scripts/portfolio/reconcile_holdings.py`): a Decimal replay of
`data/transactions.csv` against the versioned anchor in
`data/holdings_baseline.json`. It fails the run on share mismatches, stale
baselines (the anchor stores SHA-256 prefixes of the ledger and split files,
tolerant of appends but not edits), and average-cost drift on positions the
replay labels `EXACT`. Labelled `ESTIMATED`/`INFERRED` approximation of
legacy tax-lot truth — the broker average cost a FIFO-style replay cannot
reproduce — stays a warning, not a failure. The gate is offline and takes
~1s; it also runs as part of `make precommit`.

The one-shot migration behind the anchor lives in
`scripts/portfolio/migrate_holdings.py`: it derives the optional
`Lot Allocations` column for legacy sells from repository files alone,
non-interactively. When a deterministic disposal rule (fifo/lifo/hifo/lofo)
reproduces the anchored total cost the sell is labelled INFERRED and written
with explicit lot hashes; otherwise it honestly falls back to the aggregate
estimate (`AGGREGATE_ESTIMATE`) and keeps consuming the pro-rata legacy pool.
Migration output is a mathematical approximation, never recovered brokerage
tax-lot fact. Re-anchor after the holdings actually change:
`python3 -m scripts.portfolio.reconcile_holdings --create-baseline`.

The workflow also has a **safety-net cron at 05:12 UTC Tue–Sat** (~00:12 ET,
past Yahoo's rollover window) that rescues the day when the main run failed or
was congestion-delayed into the window. The pipeline is **not idempotent** —
verified 2026-10-14: a same-evening rerun rewrote `fund_data.json` (Alpaca is
the overnight-first provider and its closes differ from yfinance's by cents),
re-adjusted historical prices (2023 annual return moved 37.41% → 37.39%), and
stamped fresh `generated_at` metadata — so a redundant run would commit a
provider flip-flop and dispatch Pages every night. A precheck step therefore
skips the whole job when a bot data commit already exists since the most recent
`16:00 ET` market close (ignoring delayed previous-day runs and daytime manual
dispatches); the skip applies only to the safety-net cron expression, never to
the main cron or manual dispatches.

Regression tests: `tests/python/test_step_validate.py` (includes a smoke test
running the gate against the real repo data) and
`tests/python/test_step03_fetch_prices.py` (all-NaN batch handling).

## Debugging a suspected data regression

The bots commit `data/`, so use git forensics: `git log --oneline --
data/historical_prices.parquet`, then `git show <rev>:<file>` and diff the
same logical record (one date, one ticker) across revisions. When a value
changed tells you which step; which tickers changed tells you why.

To test whether a rerun changes the data (an idempotency question), don't
reason from the code — exercise it. Back up first (`cp -a data
/tmp/data_backup`), rerun the workflow steps (`venv/bin/python
scripts/data/update_fund_data.py`, `venv/bin/python
scripts/pnl/update_daily_pnl.py`, `make twrr-refresh`), inspect `git status
--porcelain data/`, and compare parquet contents against HEAD with
`git show HEAD:<path>` piped through `pd.read_parquet(io.BytesIO(...))`.
Restore with `rm -rf data && cp -a /tmp/data_backup data` — never
`git checkout -- data/` (AGENTS.md non-negotiable 11: concurrent agents share
the worktree). As of 2026-10-14 the pipeline is **not** idempotent: a rerun
rewrites `fund_data.json` (provider flip, see above), re-adjusts history, and
restamps `generated_at` metadata.
