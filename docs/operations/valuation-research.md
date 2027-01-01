# Valuation research and forecast evaluation

**Read the forecast before reading its score.** A company can beat its
earnings estimate while its shares underperform. A well-calibrated range can
also be too wide to be useful. The research system tests each claim against
a separate baseline and keeps the original prediction available for audit.

For current prices, scenario math, position sizing and verdicts, start with
[the decision architecture](../fermat-pascal-kelly-system.md). This guide covers
the private experiments in [scripts/analysis](../../scripts/analysis/).
The module names below omit the common `valuation_` prefix and `.py` suffix.

## Exit PE and terminal price ratchets

**Mandatory for new exit P/E or terminal price experiments.** Start with
`python3 -m scripts.analysis.valuation_ratchet`. Keep the current private
valuation bank from the latest handoff including its complete `ledger.json`.
Recover missing files before proceeding. Never initialize another ledger,
reset the controls or treat a previously exposed issuer as independent.
Use the separate EPS ratchet too for changes to FY3–5 EPS.

Use a fresh private study folder. Register both targets in one submission
if the experiment forecasts both. A price-only method has no exit multiple.
Run registration before opening fresh outcomes. A standalone comparison,
a partial sample or an old handoff without subsequent receipts does not
qualify. Never put the bank, reports or real forecasts into Git.

```sh
python3 -m scripts.analysis.valuation_ratchet register --bank "$BANK" --study "$STUDY"
python3 -m scripts.analysis.valuation_ratchet score --bank "$BANK" --study "$STUDY"
python3 -m scripts.analysis.valuation_ratchet check --bank "$BANK" --study "$STUDY"
```

1. Freeze the rules, model revision, selection and availability clocks in
   `design.md`. Put all fresh symbols and integer SEC CIKs in a JSON
   object in `issuers.json`, including names later lost to gaps.
   Verify identity changes and corporate actions against prior studies.
2. Supply `independent.csv` with columns
   `kind,id,symbol,sector,signal,target,weekly,spot,shadow`.
   Use `pe` or `price`, IDs like `ABC-2018-12-5` and ISO dates.
   Use the last close before December 15. Include all eligible fresh
   decisions and any additional dated watchlist cases from the pinned
   roster. Never duplicate a frozen decision.
3. Compare five-calendar-year positive exit multiples against the trailing
   weekly median, unchanged P/E and the walk-forward ensemble F. Set
   `target` to the exit December observation. For FY5 prices set it to the
   expected fiscal end. Use bounded EPS times weekly and unchanged P/E,
   then independent recombination from the joint study. Audit the reference
   inputs and clocks independently. Benchmark levels are positive.
4. For version 2, supply `incumbent.csv` with columns
   `kind,id,signal,incumbent,source,revision` for every old and new forecast.
   Use the same signal date and a positive production forecast. Give the full
   lowercase Git SHA and either `archive` or `production_replay`. Audit
   replays against the versioned production rules using only data available
   at that signal. Verify vintage and lineage independently. The legacy bank
   can only check the annual December window. Masked agent reconstructions
   remain diagnostics. Report unavailable production comparisons as gaps
   before registration. Incomplete coverage cannot qualify.
5. Issue `predictions.csv` with `kind,id,prediction` once per applicable
   frozen and new case. The bank pins 896 multiple and 540 price outcomes.
   Do not give any labels to the forecaster. Supply `operations.json` as in
   [operational review](#operational-review), replacing the baseline key
   `bounded` with `incumbent`. Include a separately generated `rerun.csv`
   before registration for the simplification route.
6. After registration supply `outcomes.csv` with `kind,id,actual,date,gap`
   for every new case only. Use positive multiple levels on the target
   date or the first close after the relevant annual filing, before
   dividends, even for loss exits. Otherwise leave actual and date empty
   and explain the gap. Audit exclusions, filing accessions, eligibility,
   calendar and split alignment before sealing. Retain the ledger with all
   inputs. An identical replay is allowed. Changed settlement is rejected.

`score` records results even on failure. `check` requires that recorded
settlement and exits unsuccessfully unless every target qualifies for
independent review. Report the receipt, both routes and coverage gaps
even on failure. Recompute mean absolute log error on identical cases.
Version 2 compares each target with the incumbent in production at
registration. Weekly, spot and shadow comparisons remain mandatory
diagnostics. For accuracy, beat the incumbent on tracked and fresh cases,
both pooled and equally weighted by issuer, and on historical technology
and other external companies separately, pooled. Require changes of at
least 2% on ten tracked decisions across five issuers and twenty fresh
decisions across ten issuers. The original price panel has four tracked
issuers. Add genuine observations before claiming coverage.

Alternatively require the automation and burden reductions below, the
same coverage counting ties, at most 1% relative deterioration against the
incumbent on tracked and fresh samples and 2% on historical comparisons.
Replay sealed version 1 receipts under their original three controls.
Do not reinterpret a previous result as an incumbent comparison.
Intervals and omissions are diagnostics. Review other horizons separately.
The tool cannot establish provenance, prevent outside exposure or certify
that an omitted case was unavailable. A pass never changes a research
reference or production valuation. Retain prior banks when versioning.

## EPS growth ratchet

Run `python3 -m scripts.analysis.eps_ratchet` before designing a Year 3–5
EPS study. Version 5 compares the **50% reinvestment blend** to bounded
consensus and 30% expansion. For challengers, repeat the same review
against reinvestment on identical rows. Pass the same route against both
baselines. Each proposed add-on stands on its incremental results.

Use the latest private EPS bank, including receipts and scores. The v5
continuation is pinned to the reconstructed core, outcomes, prior issuer
exclusions, and four disjoint waves of sealed predictions. The original
v2–4 registry was unavailable. Its file pins remain for replay and no
receipts were inferred. Preserve any recovered originals separately and
check them for additional exclusions. Never start an empty registry.
Keep submissions and private data outside the checkout.

Run `venv/bin/python -m scripts.analysis.eps_ratchet baseline --bank "$BANK"`
to verify the continuation and reproduce the retrospective review. Keep
provider-basis levels separate from reported GAAP. To test transfer of
growth, compare frozen FY2-indexed predictions with split-adjusted
first-filed diluted EPS divided by positive first-filed FY2 diluted EPS,
times 100. Use realized FY2 only in the label. This check cannot establish
the accounting basis of historical estimates or validate dollar levels.

1. Freeze the rule, thresholds, coverage and data clocks. Reserve companies
   absent by both symbol and SEC CIK from the bank and other known studies.
   Audit fiscal periods, splits and availability. Keep the same EPS basis.
2. Prepare a private study directory with `independent.csv` following
   `core.csv` in the bank. Use panel `independent`, three rows per decision
   and positive Year 1 and 2 estimates strictly before each signal.
   Index Year 2 EPS to 100. Compound Year 2 over Year 1 growth clipped to
   −15% through 30% for `bounded`. For `cap30`, apply the frozen expansion
   rule below. Supply `reinvestment` from the reviewed growth model on the
   same basis. Verify all three paths. Include the frozen standalone
   implementation and settings in `model.py`.
3. Prepare `predictions.csv` with `panel,symbol,signal,h,target,quote,fy2,prediction`
   for every core and independent row, including open cases. Use ISO dates
   and fiscal horizons 3, 4 and 5. Prepare the operational review files
   described below. Register once before opening outcomes.
   This consumes the new issuers in the shared bank.
   Each registration binds all settled waves with identical implementation
   bytes and identical predictions on the entire fixed core. Settle an
   outstanding wave of that model before registering another.
4. Supply `outcomes.csv` for the independent rows only, keyed by
   `panel,symbol,signal,h,target`. Use `provider` for the indexed actual
   and `label_date` for the first matching annual prior-year observation
   90–180 days after the target through 2026-12-29. Keep zeros and losses.
   Leave both fields empty for unavailable labels and document omissions.
   Score once. Replays must reproduce the same settlement.

Pool the independent rows across those waves, counting each issuer
and each forecast once. The core enters once. Recompute issuer means
and coverage from rows. Keep `latest` as a diagnostic even when negative.
An exact replay of the archived blend also carries its four sealed waves.
A changed implementation or core path starts its own evidence history.
Historical issuer exclusions still apply. Never average wave percentages.
Retain the score seals alongside the receipts. Verify them before pooling.
Simplification requires operational checks in every contributing wave.

```sh
venv/bin/python -m scripts.analysis.eps_ratchet register --bank "$BANK" --study "$STUDY"
venv/bin/python -m scripts.analysis.eps_ratchet score --bank "$BANK" --study "$STUDY"
```

Expansion requires positive operating margin, two-year sales CAGR of at
least 15% and five points above bounded growth, latest and median annual
sales growth of at least 10%, and either a three-year incremental operating
return of at least 15% or remaining obligations of at least half of sales.
Close half the gap toward sales CAGR, adding up to five points and capping
at 30%. Otherwise keep bounded growth. Use the first timely filings
available before the signal and the bank's original control implementation.

Freeze issuer classifications and membership before examining outcomes.
Report sector-level scores and gaps alongside the full cohort. Keep
exploratory exclusions separate. Accuracy requires positive watchlist savings
overall and at equal issuer weights, no worse horizon, and positive
savings in both historical technology and diversified panels. Report
each removal's worst result and the paired issuer bootstrap interval
as diagnostics. Neither has an automatic veto.
All three additional requirements must also pass.

- Beat bounded on cumulative independent issuers, pooled and equally weighted by issuer.
- Against each comparator separately, change at least one scored EPS level
  by 2% or more in 10 watchlist decisions across five issuers and in 20
  independent decisions across ten issuers. Count a decision only once.
- Beat 30% expansion on both watchlist and independent samples, pooled and
  equally weighted by issuer.

Read the JSON decision. Command success means the comparison ran.
A pass permits independent review only. The tool cannot certify the
provenance of supplied observations or detect prior exposure outside the
bank. Retain all original files when versioning the benchmark.

### Operational review

For every new registration supply a private `operations.json` comparing
the candidate to the actual reinvestment implementation on the same frozen
inputs. Count dependencies across the entire forecast path, including
input preparation. Record calls and interventions per refresh, distinct
required data feeds, adjustable model parameters and edits needed to add
one standard ticker. Use nonnegative integers. This example illustrates
a hypothetical implementation. Replace all values with observed evidence.

```json
{
    "reinvestment": {
        "llm_calls": 0,
        "manual_steps": 0,
        "feeds": 1,
        "tuned_parameters": 2,
        "ticker_edits": 0
    },
    "candidate": {
        "llm_calls": 0,
        "manual_steps": 0,
        "feeds": 1,
        "tuned_parameters": 1,
        "ticker_edits": 0
    },
    "evidence": "Identify the two code revisions, run logs and measured resource costs.",
    "maintenance": "Describe dependencies, ownership and refresh work.",
    "onboarding": "Record a dry run adding a ticker and any exceptions.",
    "failure_modes": "Document missing data, stale inputs, monitoring and rollback."
}
```

Repeat the forecast in a clean process and save the same CSV format as
`rerun.csv` before registration. The receipt binds the scorecard and
whether the repeat was byte-identical. A missing or different repeat
disables the simplification route. Reviewers must audit the measurements
and rerun the model independently. A matching file alone cannot prove
determinism. Do not attribute LLM savings to replacing bounded consensus
if it already uses zero calls.

The alternative
**simplification** route can qualify a near tie for review as follows.

- Require identical forecasts across repeat runs, zero LLM calls and
  manual steps, no increases in the five counts, and at least a 25%
  reduction in one. Use the same minimum numbers of scored decisions
  and issuers as above. Equivalent implementations may produce no
  material changes.
- For watchlist and independent issuers separately, require pooled and
  equal-issuer MAE within 1% of bounded consensus. For each paired row
  compute 1.01 times bounded absolute error minus candidate absolute
  error. Report the fifth percentile of the mean over 10,000 resamples
  of whole issuers as a diagnostic. Both pooled and equal-issuer point
  estimates must meet the budget.
- Limit relative MAE deterioration to 2% versus bounded at each horizon
  in each primary sample and overall in technology and diversified
  samples. Apply the same 2% guard versus 30% expansion pooled in each
  primary sample. A missing horizon fails.

These are provisional research budgets. Freeze any changes before the
next study. Earlier v2–4 receipts replay with their original criteria.
Inspect both `routes` on new scores. For either route weigh maintenance,
determinism, extension effort, costs, operational risks and prediction
quality before recommending promotion. Prefer the simpler qualifying
method when the accuracy difference is negligible. Keep the accuracy
benchmark frozen even if a simpler operating model is chosen.

## Study map

```mermaid
flowchart LR
    M["Screen and ticker inputs"] --> C["Monthly comparison"]
    M --> D["Scenario distributions"]
    M --> T["Dated thesis claims"]
    C --> B["Turnover and cost tests"]
    C --> F["Filing yield portfolios"]
    S["First filings"] --> A["Annual forecasts"]
    A --> F
    A --> I["Ranges and interim revisions"]
    S --> Q["Quarterly EPS"]
    S --> X["Separate 20-F panel"]
    P["Adjusted price histories"] --> R["Portfolio risk forecasts"]
```

_Fig. 1. Data dependencies. The filing yield study needs both a market plan
and a filing forecast. The 20-F panel keeps its original currency and share
units. An arrow represents an input, never a trade._

The [daily runner](../../scripts/analysis/valuation_daily.py) executes the
following steps serially. A **control** is a fixed comparison method.
An **adaptive** forecast uses past observations. A **blend** combines them.
A comparison is informative about learning only when the predictions differ.

| Step                                                 | Question and comparison                                                                                                              | Evidence to inspect                                                                      |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------- |
| 1. `cycle`                                           | Do valuation ranks predict subsequent returns? Compare adaptive, static, screen, earnings yield and equal weights on the same names. | `plan`, `assessment`, `gaps`, `fees`, `evidence`                                         |
| 2. `turnover`                                        | Does faster rebalancing pay after trading? Follow full, half and learned changes with drift between decisions.                       | `registration`, `through`, `intervals`, `summary`                                        |
| 3. `thesis`                                          | Do dated binary claims beat both raw probabilities and 50%?                                                                          | `fit`, `issues`, `meanClaimBrier`                                                        |
| 4. `distribution`                                    | Does changing scenario probabilities improve the distribution at its own horizon?                                                    | `registered`, `excluded`, `assessment` by month count                                    |
| 5. `risk_forward`                                    | Does learning the fast covariance share improve next-month risk forecasts?                                                           | `registration`, `priorScores`, `gaps`                                                    |
| 6. `drivers`                                         | Can first filings predict the next annual earnings and owner cash?                                                                   | `historicalAttribution`, `prospective`, `internationalResults`                           |
| 7. `intervals`                                       | Do narrower or better-centered forecasts improve both accuracy and coverage?                                                         | `results`, `rangeEvidence`, `boundedIssuers`                                             |
| 8. `filing_returns`                                  | Do verified forecasts improve 12-month returns over equal weight, last earnings yield and consensus?                                 | `status`, `plan`, `trainingPeriods`, `scores`                                            |
| 9. `quarterly`                                       | Does scenario growth beat flat trailing diluted earnings per share (EPS) next quarter?                                               | `configErrors`, `fetchErrors`, `scoredIssuers`, `meanAbsoluteErrorOverBase`              |
| 10. `interim`                                        | Does a 10-Q improve the annual forecast beyond a simple update?                                                                      | `margin`, `perShareScaledByForecastSales`, `salesRevisionsScaledByOriginalForecastSales` |
| 11. [`opportunities`](#private-opportunity-research) | Do new candidates and independent forecasts improve net returns?                                                                     | `screen`, `newDisclosures`, `cohorts`, `cases`, `fills`, `monitor`                       |
| 12. `risk`                                           | How did covariance policies behave in a replay of today's universe?                                                                  | Dated report, including `base.unresolved.start`. Monthly when due.                       |
| 13. [`timing`](#tier-2-timing-portfolios)            | Do conditional entry delays beat immediate execution, fixed staging and valuation depth after costs?                                 | `registration`, `sessions`, `gap`, `summary`                                             |

After the research commands, the runner rebuilds the private index from
the pinned revision and local archives. Check the top-level
`parameterIndex` status in the dated manifest. See
[parameter history and scoring](#parameter-history-and-scoring).

### What changes when a result arrives?

```mermaid
flowchart TB
    A["Screen, forecast or filing"] --> B{"Eligible now?"}
    B -->|No| C["Record exclusion"]
    B -->|Yes| D["Freeze inputs, controls and prediction"]
    D --> E{"Outcome available?"}
    E -->|Too early| F["Pending"]
    E -->|Missing or ambiguous| G["Gap or bounded comparison"]
    E -->|Verified| H["Score the frozen prediction"]
    H --> I["Select eligible earlier scores"]
    I --> J["Fit for a future registration"]
    J -.-> D
```

_Fig. 2. A forecast is scored before its outcome can train another forecast.
The dotted edge creates a new record. It cannot overwrite an older one._

**Three times matter.** The fiscal or market period tells you what was
measured. Filing or quote time tells you when it became available.
Observation time tells you when the system learned the result. For example,
a December fiscal close disclosed in February is unavailable to a January
forecast. The annual learner also excludes a score observed earlier on the
same UTC day. Using only the fiscal end would leak future information.

**Read the denominator first.** Separate original candidates, eligible
names, registered predictions, observed pairs and distinct issuers.
For period studies also count non-overlapping windows. With no outcomes,
a zero difference between identical predictions says nothing about accuracy.
A missing metric can coexist with a valid score for another metric.

## Exit P/E shadow comparison

Run `venv/bin/python -m scripts.analysis.exit_pe_shadow panel.json --agents agents.json`
with private JSON arrays. Omit the agent file to issue mechanical forecasts.
The module prints forecasts, settlement status, training counts and fallbacks
to stdout. It never updates published scenarios or the EPS research bank.

Prepare one record per symbol and year at December 15, including loss years
and unseasoned observations for settlement. Supply `symbol`, `sector`, `panel`
(cohort for fitting, tracked for watchlist, reserve for transfer), `year`,
`close` (prior trading date), `price`, `end`, `filed`, `accession`, trailing
diluted `eps` and `pe` (null for losses). Use the same share basis and
currency for price and EPS. Supply `lastBreak` as the last discontinuity
through the close or an empty string. Exclude stale quarters upstream,
including annual-only issuers once the next annual report is overdue.

Compute `short`, `weekly`, `normal` as 2, 5 and 10 year medians on completed
weekly closes with prior published positive earnings, 3–200× observations,
26 samples minimum, null for thin windows. Supply five-year `count`.
Use annual sales CAGR and trailing EPS CAGR over up to three years
(`sales`, `epsGrowth`), latest and median operating return on capital over
up to four years (`quality`, `persistence`), all in fractional units or null.
Supply the latest relevant filing date `account` or null, 10-year yield
`rate` and breakeven `inflation` in percentage points and their latest
observation date `macro`. Check both series, accounting definitions,
filing vintages and action history before running. The module cannot
verify the provenance of supplied summaries.

A combines the issuer medians. B fits log mean reversion. C and D model
log deviations from the weekly anchor with projected growth or persistent
returns plus log anchor. E uses market median and rates. F weights A–E by
inverse prior mean absolute log error. Fitting uses only cohort settlements
before the forecast year. Report results including fallback and separately
where models were active. When no eligible market peers exist or either
rate is null, E falls back to weekly without dropping other forecasts.
Score the same positive exits, including extremes.

For G mask issuers, dates and outcomes. Freeze discretionary bear, base and
bull before revealing the weekly median. Supply `symbol`, `year`, `h` (1, 3,
5 or 7), `bear`, `reconstruction` (base), `bull`, `reason`, `reference`
(weekly median), `G` (adopted or revised multiple) and `challenge` (rationale).
Keep original submissions and omissions. Compare paired forecasts to
weekly and reconstruction separately. Archived decisions remain distinct.
Do not promote from a historical reconstruction alone.

## Base exit P/E in production

Run `venv/bin/python -m scripts.analysis.exit_pe_policy` to inspect every
ticker. At underwriting, freeze the prepared `baseExit` as `reference` in
`valuation/exit-pe/<SYM>.json`. The standard base exit is
`spot × (weekly / spot)^closure`, rounded to six decimals. Both multiples
divide by the same positive filing-date diluted EPS in USD per traded unit.
Use the current raw quote and the point-in-time weekly median price band
over up to 1,825 days. The latter requires at least 26 valid observations.
Respect price, filing, unit and hold checks. Gaps retain the reviewed plan.
Separate cash, alternative earnings bases, fund and operating models retain
their own economics. A refresh monitors the latest estimate separately
from the frozen decision. It cannot reprice the thesis.

Calibration uses the external December cohort through 2026-12-14. For each
five- or seven-year pair with positive trailing earnings, no intervening
break, initial P/E in [3, 200] and an initial gap of at least a factor of
1.10, compute `log(end / spot) / log(weekly / spot)` in P/E units.
Separate premiums and discounts. Take the median within each issuer and
then across issuers. Clip the latter to [0, 1] and shrink toward 0.5 with
20 issuer equivalents. The four frozen fits in `exit_pe_policy.py` apply
after the cutoff. Use weekly for unsupported tenors and earlier dates.
Historical experiments must refit using only completed prior episodes
and exclude the forecast issuer.

Start the review with `exitRange.recentered`. For a comparable set of
three active, ordered equity P/Es, multiply each prior endpoint by
`defaultPe / priorBasePe`. This preserves its relative distance to the
base. Preparation freezes the prior values alongside the calculation.
The daily monitor and CLI show the latest comparison. They do not change
published scenarios. Check the earnings basis, cash credit and operating
case for each endpoint independently. Keep the reviewed operating scenarios
where the old multiples are not comparable or the reference has a gap.

An old endpoint triggers review when the default crosses it. Never clip
the new base to the prior range. If accepting a crossing, include the
exact `exitRange.crossing` object as `crossing` in the `rangeCrossing`
evidence with date, source, locator, reason and falsifier. Reconcile the
new endpoints so the published range remains ordered. A signed base
override already requires separate evidence and covers that review.

`exitRange.shadow` shows research-only endpoints. At each earlier origin
in the December cohort, refit partial reversion using only completed
observations of other companies. Divide realized positive exit P/E by
the forecast. Give each issuer equal total weight across its episodes.
Multiply the new base by the empirical 10th and 90th percentiles of
those ratios. The frozen five-year fit has 696 episodes across 80 firms.
The separate seven-year illustration has 572 across 79. Both stop at
the same cutoff as the base fit. Keep these estimates out of probability
weights and the published exit calculation.

Default to the calculated multiple. If retaining an authored check total,
it must match. To depart from the default, record an
`override` with `defaultPe`, `selectedPe`, `date`, `source`, `locator`,
`reason`, `falsifier` and `effects`. Each effect identifies a `driver` and
signed P/E `turns`. The sum must explain the entire difference. Supply the
same evidence for `baseExit` in the review. Verify the economics and source
manually. Arithmetic alone does not establish a valid adjustment.
At adoption, ANET, AVGO, CLS and NVDA exceeded their bull multiples.
GOOG and PDD derive equity from separate cash-flow and asset components.
All six retain sourced exceptions. Track raw and selected results separately.

### Implied growth after exit

The guarded refresh reports `refresh.estimates.postExitGrowth` for every
ticker and prints a separate advisory table in the analysis sync summary.
The exit P/E CLI and private `parameters` preview also show `postExitGrowth`.
Read `scenarios` for the published or proposed bear, base and bull.
`mechanicalUnadjusted` shows the recentered alternatives where available.
These diagnostics never change a valuation, request evidence or block a
decision.

Starting at exit, assume one dollar of EPS, 90% distributable cash, a
10.5% required return and 3% growth in perpetuity after ten years.
Solve for the constant annual EPS growth that prices the intervening
cash flows and the perpetuity. The common 15% warning is equivalent
to about 29.71× under these assumptions. The context warning requires
at least 10% growth and a gap of at least five percentage points above
two of late EPS growth net of dilution, trailing sales CAGR over up to
three annual intervals and reinvestment capacity. Missing inputs cast
no vote. The CLI reuses dated filing inputs from the last refresh.

Compare `rawGrowth` with `impliedGrowth`. The latter uses the multiple
after subtracting identified embedded assets per unit of exit earnings.
ANET uses the FY2033 cash from the rate model, GOOG uses the FY2031
liquidity, stakes and Waymo components, and PDD uses accessible funds
divided by after-tax operating earnings in the same currency. When a
thesis changes, check the dated balances, EPS vintage, horizon and
scenario denominators in `exit_growth.py`. A mismatch leaves an explicit
gap. Cash paid outside the stated multiple is already excluded. No
current cash balance is substituted. A fund, retired scenario or unresolved
event payoff carries only an illustrative raw rate. High implied growth
can coexist with an understated EPS forecast.

### Joint earnings and multiple expansion

Inspect `jointExpansion` in `python -m scripts.analysis.exit_pe_policy`,
the daily `estimates.baseExit` monitor and the private parameter review.
An exit requires review when **both** conditions hold at the same horizon.

- Base terminal EPS after dilution is at least twice the dated filing EPS.
- Base equity P/E is at least 1.5 times spot P/E on that filing basis.

Read `defaultFlag` and `selectedFlag` separately. The first highlights a
mechanical proposal. The second tests the actual choice, including an
override. Compare both terminal prices with `unchangedPePrice`. These
exclude dividends. The live path starts from the authored EPS or the
market EPS frozen at the decision, with filing EPS as the legacy fallback.
Private operating reviews pair reported exit EPS with reported equity P/E.
Reconcile any normalization, split or ADS difference before accepting.
Missing inputs appear as gaps. Daily observations never reprice a decision.

If `selectedFlag` is true, supply a `jointExpansion` evidence object in
both the private review and the dated exit policy. Copy the corresponding
result into `expansion` for each. Include `date`, `source`, `locator`,
`reason` and `falsifier`. Quantify post-exit `sustainableGrowth`,
`reinvestmentRate` and `cashConversion` as fractions. Explain how reinvestment
funds growth and how cash left after investment supports the multiple.
Review the economics manually. This is additional to the signed P/E bridge
or range crossing review. An override clearing the flag needs only the
ordinary evidence. Neither threshold caps a price or changes probabilities.

## Joint EPS and exit P/E shadow forecasts

Run `venv/bin/python -m scripts.analysis.joint_shadow library.json signals.json`
on private data. Both inputs are arrays. Store the JSON output before
opening outcomes. This tool only issues price forecasts.

Supply `symbol`, `sector`, `close`, `price`, `filed`, `end`, `accession`,
`eps`, `count`, `weekly`, `account`, `sales`, `epsGrowth`, `quality` and
`lastBreak` as in the exit multiple study, plus the filing `form`.
Use fractional growth and return inputs or null. Use the same share basis
for all inputs including predecessor securities. Verify splits, currency,
depositary ratios, fiscal calendars and source availability upstream.
Use an empty string for no known discontinuity.

- Library rows must belong to `panel` named `cohort` and use the last
  trading close before December 15. Include unprofitable years. Only
  earlier settled positive EPS pairs without an intervening break qualify.
- Each signal needs a unique `id`, a fiscal horizon `h` of 2–5, quote date
  `quote`, positive same-vintage estimates `e1` and `e2` for `fy1` and
  `fy2` end dates, minimum analyst count `n` and previous annual
  `previousEnd`, `previousFiling`, reported `annual0` and comparable
  provider `provider0`. Keep thin coverage separate. Multiplying the
  bounded path by the prior reported/provider ratio approximates the
  accounting bridge. The ratio can change sharply.

Match peer duration to the nearest whole year from the decision to FY2
plus one year per later fiscal period. Record this as `peerYears`.
Choose at most 40 different prior issuers by starting log P/E, log premium
to weekly, growth, operating return and sector. Use each issuer's closest
vintage, excluding the subject. For each pair, blend bounded EPS with the
subject's trailing EPS grown by that peer's historical factor. Blend weekly
P/E with that multiple scaled by the peer's exit P/E relative to its starting
weekly median. Both blends use equal log weights. The paired median of the
products and the median of all cross-products isolate the effect of keeping
earnings and valuation changes together. Report their 10th and 90th
percentiles separately. They are empirical scenarios without a coverage
guarantee. Fewer than 20 peers yields weekly fallback and no bands.

The response variant adjusts weekly P/E for the gap between implied EPS
growth and peer growth using a bounded slope. Compare all variants with
bounded EPS times weekly, unchanged spot and matching discretionary exits.
Score terminal prices before dividends on the same dates, including losses.
Separate price accuracy from multiple accuracy, keep missing outcomes
visible and never count reconstructed judgment as archived decisions.

## Exit P/E since IPO

After freezing the forecast, run `venv/bin/python -m scripts.analysis.verify_thesis --ticker <TICKER> --base-ref <sha> --json`.
Repeat with the final model. The same calculation appears in the single-ticker
`belief_gap` report. The verifier's `tickers[0].exitPeAudit` is authoritative.

Use a sourced `valuation/pe-history/<TICKER>.json` with `symbol`, `ipoYear`,
`ipoSource`, and `fiscalEndMonth` (1–12). Supply `source` and `annual` there
or reuse the issuer's existing `exitPeHistory`. Archive fields take precedence.
Record the last trading close of each fiscal year from the IPO and diluted EPS
for that fiscal year in the same currency and split basis. Identify the
filings and price source. The GOOG file reuses existing observations.
The PLAB file demonstrates gaps, losses and a change of EPS definition.
Add a sourced `ipoDate` (YYYY-MM-DD) when known. A listing after the fiscal
month starts the traded series in the next fiscal year. Report losses,
legacy EPS and missing traded observations separately.

Each row contains `year`, `close` and `dilutedEps`. Include zero and negative
earnings. They establish coverage but yield no meaningful P/E. Label earlier
incompatible positive earnings as `legacyEps` instead. Leave unavailable years
absent. The window ends at the last fiscal month completed before the snapshot
month. Use only reported data available at the snapshot. Do not mix the
retrospective annual closes into weekly point-in-time prices. The observed
annual minimum is neither a daily trading low nor a valuation floor.

Use each scenario's diluted terminal EPS. Divide the total exit equity value
before dividends by that EPS, including separate cash exactly once. For each
window move a deficient Bull up to the median, an excessive Bear down to the
median and Base to the closest point inside P25–P75. Hold all other inputs
fixed. Each `delta` equals signed turns times EPS times probability times
the dividend factor divided by the benchmark factor over the same horizon.
Sum the three signed deltas to get the change in fair value. Show each case
even when changes cancel. Base alone at the minimum and at the median are
separate experiments. Explain any difference in earnings basis.

Copy the final `exitPeAudit` to private `validation.json` and refresh
`requests` from the same verifier output. Provide the sourced retain or
revise decision in `decisions.exitPeAudit` for `terminal` or `rates`. Recheck
the economics and document a falsifier. A stale archive, modern (1994+) missing
coverage, post-1997 legacy EPS, fewer than two meaningful annual observations
or an unpriced model keeps research on hold. Pre-EDGAR gaps (<1994),
pre-SFAS-128 `legacyEps` (<=1997), and thin cyclical samples (2–9 profitable
years) are surfaced as disclosed caveats rather than permanent holds. Report
available comparisons even while on hold.

Read `economicReview` and `sizingStatus` separately. An unchanged, reviewed
history with gaps, legacy EPS or a short sample can accompany a complete
economic review. Fewer than four holdout quarters also limits sizing.
These restrictions still suppress shadow horizons and keep the aggregate
check on HOLD. Missing approvals, stale archives, invalid inputs and a
curve that trails the flat control remain unresolved review questions.
An active issuer hold belongs in authored `model.preferences.researchHold`.
Sync it to the dashboard and check the decision below the entry boundary.
Do not clear a restriction just because the numerical tests pass.

## Daily run

The persistent checkout must be clean, on `main`, and synchronized with
`origin/main`. The normal schedule invokes the coordinator once. For an
operator-initiated run in place of that scheduled invocation, follow the
[repository workflow](../../AGENTS.md), verify the branch and synchronization,
then run from the repository root:

```sh
bin/agent status
source scripts/agents/sec_user_agent.sh || echo "Skipping SEC coverage"
venv/bin/python -m scripts.analysis.valuation_daily
```

The helper uses an existing `SEC_USER_AGENT`, then the gitignored
`.agents/state/sec_user_agent.sh`, then the local Git name and email only
when their fingerprint matches the owner-approved contact. It exports the
value for this shell without writing a file. Keep the contact and reports
private. Without a configured SEC identity
the filing-dependent commands are skipped. Do not launch child commands
again to fill gaps. A lock conflict means another invocation owns the run.

1. **Pin.** The runner locks `.agents/state/valuation_daily/run.lock`,
   checks the revision and extracts one temporary Git archive. Each child
   reads the same tracked code and data, including on retry. Private state
   persists outside that archive. External provider responses can still change.
2. **Collect.** Each command has a 1,800-second timeout. Check each step's
   `status`, `reason`, exit and revision. The runner can accept a fresh partial
   report and continue. Only a transient verification failure in
   `filing_returns` gets one same-day retry. The monthly risk replay waits
   until after the first scheduled session and checks for an existing result.
3. **Verify.** Match the printed manifest to its timestamped
   `valuation_daily/runs/` record under `.agents/state/`. All step revisions
   must equal the manifest revision. Resolve `report` under the private root.
   Verify the stored digest over the raw dated `drivers` or `risk` JSON, or
   over `snapshot` in other archived reports, using
   [the canonical hash](../../scripts/analysis/valuation_replay.py).
   Report times must belong to this invocation. A `latest.json` left by
   an earlier run is insufficient.
4. **Interpret.** Even `ok` can mean no eligible registration. Inspect
   `status`, `registration`, omissions and missing endpoints inside each
   report. Distinguish a missing source from a failed command. Preserve
   original ledgers when a provider recovers.

The daily schedule protects short registration windows. For example, turnover
needs the parent plan on its UTC registration day, and an interval cannot
be added to yesterday's forecast. Weekly review is a separate operator
policy. Examine seven days of verified evidence, allow **zero or one PR**
for a reproducible issue, and stop after the review. The daily runner has
no publication step. Changing the review frequency does not create more
market outcomes.

## Private opportunity research

The [opportunities step](../../scripts/analysis/valuation_opportunities.py)
runs with `valuation_daily`. It reuses the frozen screen, settlement and
forecast evaluation machinery, with separate private histories. It writes
only under `.agents/state/valuation_opportunities/`. Keep that directory
private and persistent across runs. A new checkout starts with no training
history. The study has no order, configuration or automatic promotion path.

For a standalone check from the repository root, use the first command for
local data or the second to include network discovery and adjusted price
settlement. A local run can register real observations and will report gaps
for due outcomes without cached data. Never load test inputs into this state.

```sh
venv/bin/python -m scripts.analysis.valuation_opportunities run
venv/bin/python -m scripts.analysis.valuation_opportunities run --discover
```

### Discovery and economic dependencies

Inspect `latest.json` under `snapshot`. Reports have a separate immutable
copy in `reports/`. The first successful supplemental screen each ISO week
combines the recent public membership and event seeds with the
[bulk screen](../../scripts/analysis/opportunity_universe.py) and two
volume-ranked Yahoo searches of up to 20 US-region names each. The latter
cover $250M–$5B capitalizations and positive operating cash flow with a
P/E below 15. Candidates include US-listed international
businesses, drawdown recoveries and possible reinvestment cycles. A cash
deficit alone cannot establish the completion of a capital program.
Check reporting currency, debt, maturity schedule, cash runway, dilution,
customer dependencies and governance before closing research.

The bulk screen requests US exchange listings from $250M through $10B in
pages of 250. It checks provider totals and offsets, duplicate symbols,
quote times, USD prices, size and the $5M daily dollar-volume floor.
Name and symbol filters catch common fund, acquisition vehicle and preferred
issues. Verify the issuer and share class before underwriting. Counts are
listings and can include more than one share class. A broken page or a
provider total above 10,000 leaves a partial run and no new weekly freeze.

Each size band (below $2B and $2B or more) gets up to 12 selections below
its median ratio of dollar volume to market cap and eight from the remainder.
Low turnover is a proxy for limited attention. Material cash changes still
take priority. Within each group, roughly two thirds of slots favor lower
earnings growth required to hit a **40% five-year price CAGR** at 15×
terminal earnings. The calculation uses price times 1.4 to the fifth power
divided by 15 for target EPS and only compares positive USD trailing EPS.
Drawdowns supply other leads, including businesses with losses.
The 15× assumption is a sensitivity. The investment hurdle remains 40%+
annualized base total return over five years, subject to independent
underwriting, downside, costs and liquidity checks. A lead can fail.

Inspect `screen.breadth` for the provider count, eligible count and up to
40 selections. The private `screens/<ISO-week>.json` stores the full
`snapshot.universe` with exclusion reasons. Replays use the frozen week.
Old weeks remain intact. The Python screen makes no model calls. The
separate scheduled research task controls reviewer volume. Measure its
actual usage against the shared weekly allowance separately.

The original and expanded groups share the same exchange eligibility rules.
For original-screen over-the-counter listings, `screen.venueExclusions`
records the observed Yahoo venue (PNK or OQX), positive USD price, market
time and fetch time. These names stay outside both groups. A missing quote,
unrecognized venue, stale timestamp or identity mismatch remains a missing
control, blocks the original comparison and marks the daily step partial.
Previously frozen weeks retain their recorded exclusions.

A private `feed.json` in the state directory can supply verified events and
extra directed links. The following synthetic example illustrates the shape.

```json
{
    "events": [
        {
            "symbol": "AAA",
            "kind": "qualification",
            "published": "2026-01-05T14:00:00Z",
            "expires": "2026-02-05T14:00:00Z",
            "source": "https://example.org/customer-report",
            "effects": {
                "BBB": {
                    "unitsM": 1,
                    "yield": 0.8,
                    "price": 10,
                    "margin": 0.5,
                    "tax": 0.2,
                    "capexM": 1,
                    "workingCapitalM": 0.2,
                    "sharesM": 10
                }
            }
        }
    ],
    "links": { "AAA": ["BBB"] }
}
```

- Event kinds are `spinOff`, `indexDeletion`, `forcedSale`, `qualification`,
  `capexCompletion`, `earningsInflection`, `repeatOrder` and `international`.
  These require dated evidence. Optional `quotes` replaces the weekly network
  screen with a symbol map of `{ "fetched": "<ISO timestamp>", "info": { ... } }`
  using Yahoo info fields, including symbol, exchange, currency, financialCurrency,
  quoteType, regularMarketPrice, regularMarketTime in Unix seconds, averageVolume,
  marketCap, sector, totalDebt, totalCash, operatingCashflow and peer metrics.
  Do not insert later data or mix currency bases. The price must be at most
  seven days old and available by the fetch time.
- [Discovery](../../scripts/analysis/opportunity_discovery.py) keeps failures,
  exclusions and disqualifiers. A $100,000 illustrative lot at 5% participation
  yields exit days at 1×, 5× and 20× capital. The stress halves volume. These
  are capacity diagnostics. A listing may have insufficient executable depth.
  `researchQueue` excludes active cases, decisions from the last week,
  blocked names and the control screen. It prioritizes the largest absolute
  change in owner cash per share relative to price, scaled by the fraction
  of the 5× lot executable in one stressed day. It breaks ties by giving
  lower-turnover bulk selections priority, then using screening score,
  stressed 20× capacity and symbol. Inspect the sign of each change.
  The priority measures investigative value, including adverse changes.
- [The graph](../../scripts/analysis/opportunity_economics.py) groups active
  evidence by source URL without fragments. It traces one shortest review
  path per issuer through cycles and overlapping suppliers. Check
  `newDisclosures` against the last run. `weeklyChanges` retains keys and
  observation times for seven days while the source is still active. Look up
  each key under `graph.disclosures`. Different URLs can describe the same
  shock. Group them before evaluating independent cases. The AI budget and
  optical migration tests are illustrative. A path alone implies no sales.
  For an explicit affected issuer, signed units in millions times yield and
  USD price give sales in millions. Apply operating margin and tax, subtract
  incremental net investment and working capital, then divide by diluted
  shares in millions. The example produces $0.20 of incremental cash per share.
- `coverage` includes fresh reviewed names. `hurdles` computes the terminal
  EPS required at 12%, 30% and 40% annualized using the scenario's own exit
  P/E, cash and reinvested dividends, and stresses that multiple down 20%.
  Zero or negative shareholder proceeds in the stress mean a full loss.
  For unchanged horizons `monitor` first reprices the original expected
  terminal wealth. The remaining change in annualized return is the model
  effect. Check share basis, splits and rolling forecast dates before
  interpreting it as a change in fundamentals.
  A hurdle is a reverse calculation. It assigns no likelihood to the outcome.

### Independent forecast and decision protocol

The coordinator uses [the private ledger](../../scripts/analysis/opportunity_ledger.py).
Store input JSON outside tracked files. The commands below use a synthetic ID.
Repeat the packet and submission pair for each role. Keep the coordinator's
directory inaccessible to workers. The CLI checks distinct declared identities
and packet keys. It cannot verify worker identity or enforce isolation outside
its own responses.

```sh
venv/bin/python -m scripts.analysis.valuation_opportunities open "$CASE_FILE"
venv/bin/python -m scripts.analysis.valuation_opportunities packet idea-1 fundamental
venv/bin/python -m scripts.analysis.valuation_opportunities submit idea-1 fundamental "$ANSWER_FILE"
venv/bin/python -m scripts.analysis.valuation_opportunities reveal idea-1
venv/bin/python -m scripts.analysis.valuation_opportunities decide idea-1 "$DECISION_FILE"
venv/bin/python -m scripts.analysis.valuation_opportunities observe idea-1 "$MILESTONE_FILE"
```

Open with `{"id":"idea-1","symbol":"AAA","independenceGroup":"customer-cycle-1"}`.
Use a different ID for each forecast vintage. The window closes in 48 hours
or at quote expiry, whichever comes first. For every role supply the packet
`key`, distinct `worker`, model and prompt `version`, `rationale`, HTTPS `source`,
`locator`, timezone-aware `published` timestamp no later than the opening cutoff,
and `probability` from zero to one that the issuer beats VT in USD total return
over the next 12 months. Keep the first forecasts independent. Record specific
evidence and uncertainty before reading the other answers.

| Role         | Additional JSON fields                                                                               |
| ------------ | ---------------------------------------------------------------------------------------------------- |
| discovery    | `mechanism` describing why this could be mispriced                                                   |
| fundamental  | Year-five `salesM` in USD millions, net `margin`, diluted `sharesM` in millions, `ownerCashPerShare` |
| expectations | `exitPE` and `basis` covering consensus date, fiscal period and earnings definition                  |
| adversarial  | `falsifier` and positive fractional `loss` magnitude                                                 |
| catalyst     | `milestone`, integer calendar `days` from 1 to 360, positive fractional `upside`                     |
| portfolio    | USD-listed `alternative` ticker, fractional `weight` and 12-month `alternativeReturn`                |

Reveal requires all six responses. This separate five-year price-only exercise
uses net earnings and no separate terminal cash or dividends. Compare required
sales and margin with the operating build and owner cash. Check the pending
catalyst, alternative and the loss if wrong. Record the decision on the day
of a fresh report with e.g. `{"action":"PASS","reason":"customer has not qualified production","roundTripBps":100}`.
Actions are `BUY`, `ADD`, `HOLD`, `PASS`, `SELL`, `TRIM` and `EXIT`.
Use the one affected slice of capital for trims and additions. Include spread,
execution costs and impact in the assumed round trip. Use `USD:CASH` with
zero forecast for idle cash. It has no interest or trading charges.

`spreadsByDay` compares the catalyst and loss scenarios with keeping the
alternative through the milestone or a one-year delay. Both scenarios pay
the assumed round trip. The alternative compounds at its forecast rate.
Optional `switchTaxBps` estimates the upfront tax cost of freeing the funded
slice as basis points of that slice. Its effect appears only in a separate
upside sensitivity. Omission leaves the tax effect unknown. Realized paper
book comparisons remain pre-tax.

A real fill remains subject to the independent holdings workflow. To attribute
one, use the same ID for a prior matching journal entry and the private case,
then the existing `--decision-id` and `--fee` fields when recording the fill.
Legacy ledgers support `--extend-ledger`. No historical links are inferred.
Same-day fills, mismatched tickers and opposite directions fail the link check.
Multiple fills aggregate per parent. A missing charge makes its fee rate unknown.

Use `observe` once when a dated source confirms or invalidates the milestone.
Supply boolean `confirmed`, `published`, HTTPS `source`, `locator` and `evidence`.
The observation clock determines when an invalidation can affect the paper
position. Never backdate. Keep uncertain milestones pending.

### Reading the experiment

1. Compare the original, expanded and reviewed monthly cohorts. The first two
   compare equal-weight returns on matching dates and independently learn
   feature weights from disjoint historical periods. The reviewed arm uses
   the latest sealed decision per issuer within seven days, including passes.
   Its [overlay](../../scripts/analysis/valuation_overlay.py) tests the residual
   agent probability rank against earnings yield, cash yield and margin in
   groups of at least three peers. The primary test is the 12-month increment
   over peers after one extra 100 bp round trip. Report missing data and the
   number of distinct windows. Groups use sector as a coarse peer proxy.
2. [Individual cases](../../scripts/analysis/opportunity_paper.py) start at
   the next scheduled session close. Evaluate complete USD adjusted paths
   through the first session on or after the anniversary. Missing sessions,
   delistings without verified outcomes or missing funding assets leave gaps.
   The matched books compare discovery, VT, funding, selection, equal and
   learned votes, fixed and proposed weights, and scheduled versus contingent
   exits. The contingent book rotates after reaching the total-return target
   or receiving a verified invalidation, at the next close. Each book starts
   from cash and liquidates at the end. Compare costs doubled and entry one
   session later. A pass retains the alternative. Inspect the rejected return
   too. Individual cases are separate comparisons, never a combined NAV.
3. The next decision weights each role and version by one plus the sum of
   its Brier improvements over 0.25 divided by the observation count plus four.
   Only earlier observed days can train. Overlapping issuer or event-group
   cases cannot add observations. Missing due cases suspend learning.
   Inspect shared errors, costs and results excluding the best contribution.
   `byFamiliarity` breaks down equal-vote Brier scores by the committed
   competence tier at case opening. Missing coverage stays unknown. Blind
   packets withhold the tier. It has no effect on forecast weights.
   A positive score cannot change a live assumption, override a hold or
   authorize capital deployment.

## Market and return studies

### From the screen to a frozen portfolio

The [cycle](../../scripts/analysis/valuation_cycle.py) uses a daily snapshot
and the first eligible monthly plan in `valuation_learning/`. Check
`dailyScenarioCoverage` for configured names outside the screen and invalid
scenarios. Check the monthly plan separately for peer exclusions. A rejected
scenario can leave a usable earnings yield. Older plans may lack newer tests.

- A normal screen must be timely. If no candidate has a usable timestamp,
  a private refresh can reuse the exact membership of a public screen up to
  31 days old. It preserves groups, checks provider identity, USD prices
  and market and fetch times, and records the source digest. Inspect
  `privateRefresh` against the linked snapshot. Never substitute today's
  quote for a missing earlier quote.
- A research scenario needs a matching ticker, a USD quote at most seven
  days old at registration, a positive whole-month horizon, no hypothetical
  price and a dated, nonfuture EPS override if one is supplied.
  A historical replay, detailed ticker forecast and eligible peer sample
  can therefore have different coverage.
- The [learning module](../../scripts/analysis/valuation_learning.py) removes
  rejected names, VT, ineligible peers and the duplicate Alphabet class.
  Each retained theme needs at least three names. A positive forward multiple
  and a finite operating margin are required. Negative margins are admissible.

For feature $k$ with $m$ observations in a theme, let $L$ count strictly
lower observations and $E$ count ties including the observation itself.
The centered rank and adaptive security weight are

$$
z_{ik}=2(L+E/2)/m-1,\qquad
w_i=\frac{1+\sum_k a_k z_{ik}}{N}.
$$

Missing features receive zero. Within each theme, the ranks sum to zero
even with ties. Nonnegative feature weights summing to one therefore give
a long-only portfolio of unit mass, with a theme of $n$ names receiving
$n/N$. For example, three distinct observations get ranks $-2/3,0,2/3$.
With this single feature and no other theme the weights are $1/9,3/9,5/9$.

The six signals are forward earnings yield, free cash flow yield, EBITDA/EV,
operating margin, revenue growth and scenario mean-wealth CAGR. In each
eligible 12-month period, pool within-theme signal and realized-return
ranks to compute their correlation $IC_{kt}$. For the $n_k$ valid values,

$$
b_k=1+\frac{\sum_t IC_{kt}}{n_k+4},\qquad
a_k=b_k/\sum_j b_j .
$$

Training selects completed, previously observed windows of the same version
in increasing end-date order. The next start must be strictly after the last
selected end. With empty history all six weights are $1/6$. A primary gap
suspends adaptation for a new plan. The 3, 6 and 24 month windows are
diagnostics. Even five disjoint positive comparisons can only trigger
[review](../fermat-pascal-kelly-system.md#prospective-valuation-learning).

### Which effect does the strategy isolate?

| Contrast                                                             | Construction                                                                                                                                        | Remaining limitation                                                             |
| -------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| [Reversal](../../scripts/analysis/valuation_reversal.py)             | Match the absolute active weight of yield and drawdown tilts. Compare value with drawdown, residual value with equal weights and learned with half. | Removes only the linear drawdown-rank component within each theme.               |
| [Scenario overlay](../../scripts/analysis/valuation_overlay.py)      | Require a scenario plus earnings yield, cash yield and margin. Compare an incremental signal on top of the peer portfolio.                          | The covered subset can be small. A theme need not contain comparable businesses. |
| [Filing returns](../../scripts/analysis/valuation_filing_returns.py) | Match the same-day parent plan, daily digest and filing report. Verify prices, disclosure and share basis. Require at least three eligible names.   | A better EPS forecast need not improve investment returns.                       |
| [Turnover](../../scripts/analysis/valuation_turnover.py)             | Compare drifting portfolios, sell removed names and vary the fraction moved to target. Start learned speed at 75% between half and full.            | The final mark excludes liquidation. Proxy costs cannot measure actual fills.    |

For the overlay let $s$ be the centered scenario rank and $p$ the centered
rank of the three summed peer ranks within one theme. For nondegenerate
$p$, compute

$$
u=s-p\frac{p^\top s}{p^\top p},\qquad
v=\frac{u}{\max(1,\lVert u\rVert_\infty)},\qquad
w_i^{\rm overlay}=\frac{1+(p_i+v_i)/2}{N_c}.
$$

Use $u=s$ when the denominator is effectively zero. Drop zero residual
dispersion. Here $N_c$ counts the covered names after these checks. The
peer arm omits $v_i$. The stressed increment $D_t$ subtracts one extra
round-trip cost from overlay minus peer. Check `meanWithoutBest`.
The learned share stays zero until at least two periods exist and the sum
excluding the best remains positive within the implementation tolerance.

For signs $S_t$ of the stressed increments, the report computes the log of

$$
E_n=\frac{1}{3}\sum_{b\in\{0.25,0.5,0.75\}}
\prod_{t=1}^n(1+b S_t).
$$

This is a nonnegative supermartingale under the conditional null
$\mathbb E[S_t\mid\mathcal F_{t-1}]\le0$ with the selected observations
and prior information represented by $\mathcal F_{t-1}$. It concerns
direction. It cannot establish a positive mean return. A delayed eligible
observation blocks the later overlay history.

The monthly scenario experiment records `paired-stress-v1` separately
from earlier allocations. The main comparison is one non-overlapping
12-month observation per window, after one extra round trip at the cost
frozen for that cohort. For example, at 25 bp the stress subtracts 50 bp
instead. Keep equal weights on the same names, the peer book and VT
separate. Only use historical fee estimates when both sides have enough
complete days before registration. A fee estimate excludes spreads, impact
and taxes. For equal-risk comparisons, freeze 253 consecutive prior adjusted
closes, leave out the most recent session and scale the more volatile book
down to the lower volatility. Residual cash earns zero. Missing risk inputs
leave that comparison unavailable.

Review after each completed primary window. The screen asks for strictly
positive net improvement, including after removing the best period,
doubling incremental costs and matching risk. Remove each issuer and each
theme in turn on **both** arms, renormalizing frozen weights without
reranking. Missing observations, unavailable fee checks, nonpositive
stress results, fewer than five prospectively checked windows or a sign
e-value below 20 block a positive research review. A favorable review
still leaves `livePromotion` false. Freeze any revised specification under
a new version and reserve future windows for validation.

### Decision registration and scoring

The private daily [capture](../../scripts/analysis/valuation_replay.py)
keeps the candidate scope and exclusions, the verified publication, frozen
model request and input hashes, browser engine digests, prices, weights,
verdicts, targets and same-day decision journal entries. Record a unique
`decision_id` and any `override_reason` in the journal **before** that
day's capture. Daily snapshots are write-once. If the board is unavailable,
keep its reason and do not count that day as prospectively linked.

For future fills use the extended ledger's `Decision ID` column. The
holdings command accepts `--extend-ledger --decision-id`. The mapped CSV
and JSONL adapters accept `decision_id`. Each link must name one earlier
decision for the same symbol and side. Never infer a parent ID from
proximity or assign one retroactively. At day resolution an execution on
the registration date cannot prove order. Keep all fills for costs and count
one parent for selection. `make decision-attribution` separates explicit
matches from the prospective subset verified against the dated private
snapshots. Inspect unexecuted recommendations, exited names, unavailable
endpoints and missing fees alongside the spreads.

The quarterly `make audit-gates` journal diagnostic uses the first session
strictly after the journal date and the first session on or after 13 weeks
from that entry. The 26-week endpoint is supplemental. The cap-override
diagnostic in `make decision-attribution` uses 365 days. Both use dated daily
closes, skip missing endpoints and ignore later prices. These overlapping
price changes omit dividends and costs. Only explicit fill links can enter
the selection comparison. The risk-free audit compounds up to 12 contiguous
months ending before the inspection month. Availability of a factor for
a particular historical publication date requires a dated factor vintage.

`make calibration-report` separates manual events from mechanical
checkpoints. In guarded data the effective registration date is the later
of the declared date and first captured origin. Require a matching origin,
a Boolean outcome and registration strictly before first public disclosure.
Disclosure must be no later than resolution, and resolution no later than
the evaluation date. Use the same eligibility rule for evidence that can
affect recommendations, monitoring or proposed parameters.

Report Brier and log loss against a same-issuer rate using only resolutions
known before registration, with one prior success and one failure. Report
infinite losses as counts and omit the finite average when any prediction
was certain and wrong. For unobserved outcomes at probability $p$, add the
smaller or larger of $p^2$ and $(1-p)^2$ to the known losses before dividing
by the full registered cohort size. `groupedBrierBounds` applies the
headline weighting to the same bounds, first averaging inside each declared
group and then across groups. An ungrouped forecast has one vote. These
ranges describe missing outcomes. The separate Hoeffding interval assumes
independent groups. Compare
equal-cluster scores and deletion sensitivity by issuer, disclosure month
and common driver. Sparse clusters cannot establish calibration.

### Tier 2 timing portfolios

The [timing runner](../../scripts/analysis/valuation_timing.py) asks how much
wealth a different purchase schedule adds to the same valuation policy.
The daily run includes this study. To inspect it separately, run
`venv/bin/python -m scripts.analysis.valuation_timing` from the repository root
with Node 24 available. Keep `.agents/state/valuation_timing/` private and backed
up with the other research ledgers. The study has no live order or policy output.

Each portfolio starts with one dollar of cash earning zero. The
[decision adapter](../../scripts/analysis/timing_decisions.mjs) uses the verified
publication and the dashboard's `computeMetrics` and `evaluateTickerDecision`
with each portfolio's own weights. A quote in the BUY zone can still produce
a trim. Only a final initiate or add verdict can increase exposure. New orders
require USD inputs, no hypothetical price and valid sizing through 4 pm New York
time. A broken thesis exits even if sizing is unavailable.

| Portfolio             | Rule for a new approved purchase                                                       |
| --------------------- | -------------------------------------------------------------------------------------- |
| A · Immediate         | Request the entire increase at the next eligible close.                                |
| B · Fixed             | Request half at that close and the balance five scheduled US sessions later.           |
| C · Relative strength | Use B if the stock trailed its sector over the preceding 20 sessions. Otherwise use A. |
| D · Valuation         | Use B in BUY and A in DEEP_VALUE.                                                      |
| E · Adaptive          | Start from C. Use a learned schedule only if both cost assumptions agree.              |
| F · Predictive        | Start from E. Test whether forecasts of next week's market conditions improve timing.  |

C uses 21 consecutive adjusted closes ending before the entry session. The
sector comes from ticker metadata and the fixed ETF mapping in the runner.
The AI networking silicon group uses XLK when sector metadata is absent.
A tie uses A. Missing sectors or incomplete signal histories also use A and
appear under `fallbacks`. Review the actual signal and proxy for each parent in
the frozen plan. A ticker with missing data is never removed from the comparison.

**When decisions become effective.** Before noon New York time, register for
that session's close. From noon until 5 pm on session days, wait for the next
run. From 5 pm or on a market holiday, register for the following session.
These conservative cutoffs include early closes. The first plan per entry
and UTC registration date is immutable. A newer UTC day's pre-cutoff review
supersedes a prior weekend plan. Settlement uses the latest eligible plan.
No new decision uses an unsettled portfolio. A missing registration means
hold, mark the portfolio and cancel outstanding purchases. Inspect `unplanned`.
A missing adjusted mark blocks all books and new plans until the gap
is reconciled. A security that leaves the valuation universe remains marked
and appears in `missingHoldings`. Never infer a historical sale from removal.

**How fills work.** The [execution model](../../scripts/analysis/timing_books.py)
rechecks each deferred purchase against fresh verdicts without restarting its
clock. A smaller approved gap reduces the remainder. Holds, trims and loss of
eligibility cancel it. A trim to cap, over-Kelly trim or rich trim goes directly
to its specific target, including `richTargetWeight`. An unquantified
`SELL_TRIM` waits for review in every arm. Inspect `review`.

The simulator marks the previous holdings first using matched USD adjusted
close ratios, including distributions. Buy amounts are ceilings in units of
starting capital. Sell amounts are indicative because the approved weight
determines the sale at the close. A price gap cannot reverse an order.
The model solves for targets after fees, limits new purchases to available
cash including sale proceeds, and scales competing buys proportionally under
the same thematic warning caps as the joint optimizer. It assumes fractional
shares and idealized closing trades. Base and stress portfolios independently
charge 12.5 and 25 basis points per dollar bought or sold. These are illustrative
all-in trading costs. There are no taxes or assumed terminal liquidations.

**Reading the result.** Open `latest.json` and read its `snapshot`. Check
`gap`, `sessions` and `through` first. An empty summary means no settled session.
Match `planDigest` with `plans/`, then follow `scores/` for the plan reference,
prior score digest, observed time, ratios, actual fills, pending balances and
portfolio wealth. Check both `summary.base` and `summary.stress`.

- `incrementBps.C-A` is the primary difference in cumulative net returns in
  basis points. C minus B isolates the benefit over fixed staging. C minus D
  compares technical timing with valuation depth. Check costs, traded value,
  drawdown and differences in cash before interpreting a gain.
- `marketAdjusted` needs at least 252 close-to-close returns and variation in VT.
  For each control, regress the daily net return difference on VT's return
  with an intercept. Include inception costs in the first interval.
  `annualAlphaBps` scales the intercept by 252 and 10,000. `hacSEAnnualBps`
  applies the same scaling to the Newey–West standard error. This controls
  only for the linear VT exposure. Inspect `differentDays` because similar
  schedules can leave very few informative observations. No estimate or
  significance level authorizes a live change.

#### Adaptive timing

The [daily series](../../scripts/analysis/daily_bars.py) comes from the guarded
analysis sync. It contains up to 840 calendar days of regular-session USD
open, high, low and close prices on the same split basis as the chart.
The window includes indicator warmup. A bar must be complete by the
17:00 New York cutoff. Wrong symbols, currencies, exchanges' time zones,
invalid ranges, duplicate dates and missing sessions disable the optional
series. There is no forward fill. The manifest binds the series to the
valuation publication. Total returns still use adjusted closes.

The [learning study](../../scripts/analysis/timing_learning.py) starts E from
C's holdings, cash and outstanding orders on the first new registration.
An existing plan stays frozen. A missing sector comparison, stale series
or fewer than 20 completed weeks leaves E on C's rule. The model reads
the prior 20-session relative return, valuation depth, daily Wilder RSI(14),
position and width of the 20-day Bollinger bands, daily and weekly setup
nines and weekly RSI. A setup starts on a strict reversal of the comparison
with four closes earlier. Weekly observations use the final session of each
completed trading week. No intraday estimate trains this model.

When idle, select the largest new approved base E increase with a complete
signal, breaking ties by descending ticker. Clone the same portfolio for
both schedules at each cost rate. Keep required sales, cash constraints,
theme caps and fresh eligibility checks. Omit other purchases in these
copies. Keep a cancelled second fill in the comparison. The next trial
can start only after the fifth subsequent session settles. An unplanned
session or identical initial fills at either rate disqualify that trial.
A gap in required marks pauses settlement.

Each accepted pair updates one Gaussian linear regression per fee assumption.
The target is split minus immediate final wealth, divided by the approved
increase, in basis points. Clip at ±2,000 for fitting. The prespecified
noise scale is 400 basis points. Coefficient priors are independent and
centered at zero with variance equal to the noise variance divided by 12.
The shared precision starts at 12 times the identity in noise units.
Each observation adds the outer product of its frozen feature vector and
adds the vector times the outcome to each cost-specific right-hand side.
These are research assumptions. The resulting intervals are conditional
on them. A common market shock can still affect multiple trials.

Require at least 12 informative pairs and the same sign throughout both
95% posterior intervals for the mean before E can depart from C.
Positive favors staging. Negative favors immediate execution. A forecast
only affects a subsequent new purchase. Inspect `learning`, the frozen
`signals` and `completedTrial` records. Compare E against all four controls
in each lane's `adaptive` summary from their common start, including days
with different fills. There is no automatic change to trading policy.

#### Predictive timing

F tests an idea from [Learning to Trade Efficiently with Financial World Models](https://arxiv.org/html/2612.41421v1).
Learn market conditions on ordinary trading days, freeze the forecast and
use separate evidence to decide whether to stage a purchase. This experiment
uses daily observations and the existing five-session purchase horizon.
F inherits E's holdings, cash and pending orders at its first registration.
Earlier plans and their outcomes stay frozen. The local chart continues to use C.

The [first regression](../../scripts/analysis/timing_forecast.py) needs the
stock and VT histories from the same verified publication, each ending on the
session before entry. On their shared dates, take blocks of six sessions working
backward from the latest close. The first close represents entry. Predict three
quantities over the following five sessions.

- Sample standard deviation of the five daily price returns.
- Stock price return from entry minus VT's return over the same interval.
- Highest high divided by lowest low minus one, excluding the entry session.

Use the same three measures over the five and twenty sessions ending **before**
each historical entry. Fit each stock separately with at least twenty disjoint
outcome blocks. Standardize the inputs on those blocks, leave the intercept
unpenalized and use a ridge penalty of 12. Floor predicted volatility and range
at zero. These split-adjusted price signals omit dividends. Portfolio settlement
continues to use adjusted total returns.

Inspect the frozen `signals` entry's `state` and `predictive` fields.
Divide the three forecasts by 5%, 10% and 20% respectively and bound each
result to ±1. Append them to E's nine inputs. The separate `statePosterior`
starts with no observations. Only an accepted E trial with a forecast at
entry can train it. It uses the same two costs, prior, clipping, minimum of
12 informative pairs and 95% interval rule as E. Missing history, an old
trial without a forecast or disagreement between costs cannot authorize a
new schedule. F falls back to E's rule evaluated on F's own approved purchase.
Compare `predictive.incrementBps`, especially `F-E`, from F's inception in
both cost lanes. Each portfolio's `byYear` compares net returns against its
control on common dates, including partial years. The private study never
changes a valuation or live order.

#### Counting decisions and measuring overrides

Read `decisions` under each lane's `adaptive` and `predictive` summaries.
Each new approved parent counts once, including fallbacks. Balances, sales
and differences in fill amounts do not create decisions. Compare E with
C and F with E on the same eligible parent. A forecast can abstain. An
explicit call can agree with the control. Only a different schedule counts
as an override. `differentDays` still measures days with different fills.

The [evaluation](../../scripts/analysis/timing_evaluation.py) follows every
override in separate immediate and staged copies of that book. Both retain
mandatory sales, cash and cluster constraints, fresh eligibility checks and
the lane's fee. Omit unrelated purchases. Compare wealth at the fifth
subsequent close, including a cancelled balance. A missing plan or identical
opening fills excludes the comparison. A missing mark pauses settlement.
Match `timingDecisions` by parent ID to `completedComparisons` in scores.
These comparisons can overlap and never train either rule.

`netBenefitBps` is chosen wealth minus control wealth per dollar of the
original approved increase, multiplied by 10,000. Positive favors the override.
`meanBenefitBps` weights scored parents equally. `meanWithoutBestWinBps`
removes one largest positive result. Empty means are null. Check pending and
excluded counts, `byYear` by entry year and `byTrainingAgeDays` by calendar
days since the last accepted training session. Earlier records without a
training date have unknown age. A single large win or an old model can
distort the overall result. Check the portfolio returns separately.

### Returns, fees and covariance

[Outcome pairing](../../scripts/analysis/valuation_outcomes.py) starts at the
first scheduled session strictly after registration and ends at the first
session on or after the anniversary. Use completed UTC days and exact USD
adjusted closes for the full cohort and VT. Missing endpoints block scoring.
Delisting proceeds may require independent reconciliation.

With simple returns $R_i$ and illustrative round-trip cost $c=25/10000$,
net return is $\sum_i w_i R_i-c$. Stressed excess subtracts $2c$ and the
gross VT return from gross portfolio return. The separate
[fee sensitivity](../../scripts/analysis/valuation_fees.py) uses explicit
buy and sell rates from recorded fills. Never add it to the fixed cost.
Missing fees carry no information about whether execution was free.

[Risk replay](../../scripts/analysis/valuation_risk.py) uses the current
universe, so historical comparisons are conditional on today's membership.
[Prospective risk](../../scripts/analysis/valuation_risk_forward.py) freezes
next month's allocations only in the last ten calendar days. It learns a
fast covariance share from scaled variance errors, shrunk toward one half
and clipped to $[0.1,0.9]$. Check forecast error separately from realized
volatility, drawdown, turnover and net returns. The runner assumes 12.5
basis points per side for the risk studies.

## Forecasts from filings

### What is being predicted?

[Drivers](../../scripts/analysis/valuation_drivers.py) joins facts from the
same filing accession and fiscal period. Check the first eligible annual
report, a 350–380 day year and a filing lag of 1–180 days. A change in tax
basis, inconsistent comparative shares or a share ratio outside
$[2/3,1.5]$ can break comparability. A late comparative may establish a
current input without establishing the original forecast history. Never
treat a reconstructed input as an observed prediction.

After a Companyfacts 404, the driver study checks the issuer again against
SEC submissions. It records `no XBRL filings` only for a matching identity,
a complete nonempty filing history and zero XBRL and inline XBRL flags.
The report preserves the CIK, filing count, latest filing date and submissions
digest. This exclusion supplies no estimate or outcome. A conflicting identity,
archived history beyond the response, failed check or outstanding forecast
keeps the study partial. The next run checks for new filings again.

Four consecutive annual rows give three transitions. Compare the median
driver with the latest transition (trend). The adaptive estimate combines
them using prior scaled absolute-error improvements clipped to $[-1,1]$.
For forecast revenue $R$, shares $Q$, profit margin $m$, cash margin $c$
and stock compensation as a fraction of sales $s$, the outputs are

$$
E=Rm/Q,\qquad C=R(c-s)/Q.
$$

$E$ is an earnings proxy. $C$ is owner cash per share under this definition.
Missing cash inputs leave $C$ unavailable. [Historical attribution](../../scripts/analysis/valuation_attribution.py)
helps locate the driver responsible for an error. Only predictions registered
before the target period closes can test prospective accuracy.

| Panel                                                              | Comparison boundary                                                                                                                                                          |
| ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Annual](../../scripts/analysis/valuation_forward.py)              | Compare $E$ with flat earnings and $C$ with the median-driver forecast. Check share basis again at resolution.                                                               |
| [International](../../scripts/analysis/valuation_international.py) | Keep 20-F issuers by CIK in a separate panel. Compare trend and flat forecasts in consistent reported units and currency. No conversion to US depositary shares.             |
| [Quarterly](../../scripts/analysis/valuation_quarterly.py)         | Compare scenario growth with flat trailing diluted EPS at the next quarterly update. Keep this denominator separate from $E$.                                                |
| [Interim](../../scripts/analysis/valuation_interim.py)             | Compare an annual revision after a 10-Q with carrying forward the forecast and simpler updates to margin or sales pace. Keep quarter and year-to-date observations separate. |

### How much weight can the adaptive forecast earn?

For the annual panel, count days from registration to the base fiscal
year-end plus 351 days. Require positive lead and separate early forecasts
(at least 180 days) from late ones. Train within the lead group on results
observed strictly before the current UTC day.

For each metric, let $v_i$ be issuer $i$'s mean vote for smaller adaptive
absolute error (win 1, tie 0.5, loss 0). With $K$ verified issuers and $U$
issuers with unresolved evidence, four neutral prior votes give

$$
d=4+K+U,\quad a=\frac{2+\sum_{i=1}^K v_i}{d},\quad
w=\min(a+U/d,\max(0.5,a)).
$$

The blend is $b+w(f-b)$ for control $b$ and adaptive forecast $f$.
The entire uncertain issuer vote can vary between zero and one. If the
resulting interval includes 0.5, the two forecasts receive equal weight.

**Magnitude matters too.** `lossFit` compares weights
$\{0,0.25,0.5,0.75,1\}$ with 0.5 on absolute error divided by frozen
base sales per share. For an unknown outcome $y$ and predictions $p,q$,
the reverse triangle inequality gives

$$
- |p-q| \le |p-y|-|q-y| \le |p-q|.
$$

Use the adverse endpoint for unresolved comparisons after the earliest
possible close. Average within issuer, remove the most favorable issuer,
then average the rest. Retain equal weights unless the remaining gain
clears the numerical tolerance. In `issuerEvidence`, candidate loss minus
baseline loss has the opposite orientation to gain. **Negative favors the
candidate.** These bounds describe missing outcomes, not sampling uncertainty.

### Can we trust the range?

[Intervals](../../scripts/analysis/valuation_intervals.py) uses a frozen
historical reference with at least ten issuers per metric. Each issuer
gets equal residual mass. Local residuals receive weight $n/(n+8)$ for
$n$ local observations. Use the forecast sales per share scale $S>0$.
For median $m$, central 80% interval $[l,h]$ and realization $y$, the
normalized weighted interval score is

$$
\mathrm{WIS}(y)=
\frac{0.5|m-y|+0.1\left[h-l+10\max(l-y,y-h,0)\right]}{1.5S}.
$$

Lower is better. At $S=1$ and $y=m=0$, widening $[-1,1]$ to $[-2,2]$
doubles the score from 0.133 to 0.267 even though both cover. At $y=2$
the wider interval wins. Read coverage, width and score together.

For an unverified outcome, `coverageBounds` allows both a hit and a miss.
The **paired** score difference is linear between the six forecast
quantiles and constant outside their extremes. Evaluating those knots
bounds the difference for a common realization. Independently assigning
a different worst outcome to each forecast would lose this pairing.
Check `wisVsReference` and `wisVsEqual` separately.

## Probabilities and full distributions

- [Thesis](../../scripts/analysis/valuation_thesis.py) scores a dated binary
  claim with Brier loss $(p-y)^2$, $y\in\{0,1\}$. A 50% forecast always
  scores 0.25. Compare the original and adaptive probabilities with this
  benchmark and inspect unresolved mature claims before interpreting a win.
- [Distribution](../../scripts/analysis/valuation_distribution.py) keeps
  each whole-month forecast horizon separate. For annualized scenario returns
  $x_i$, masses $p_i$ and realized annualized return $y$, the continuous
  ranked probability score for this discrete distribution is

$$
\mathrm{CRPS}=\sum_i p_i|x_i-y|
-\frac12\sum_{i,j}p_i p_j|x_i-x_j|.
$$

The second term accounts for dispersion. Compare original probabilities
with equal mass on the same outcomes and a fitted mixture. The fit uses
the quadratic dependence of CRPS on the mixture share and shrinks toward
the original forecast. Inspect the Brier score for loss probability
separately. A model can estimate the frequency of losses well while
underestimating their size. Report the inclusive 10th–90th percentile
interval and its actual mass, which can exceed 80% for discrete forecasts.
Count realized coverage, observations outside support, losses when forecast
loss mass was zero and the expected and realized negative part of annual
return. Compare squared errors for annualized expected wealth and expected
annualized return over the same original horizon. Keep previously settled
periods without these diagnostics explicitly unmeasured.

### Scenario probability shadow

Run this standalone study from the repository root. Keep the private
`.agents/state/probability_shadow/paired-quarters-v1/` directory across runs.
The first command registers the first usable publication of each UTC month
and settles earlier forecasts. The second command needs full Git history.
Neither command writes valuations, orders or Kelly inputs.

```sh
venv/bin/python -m scripts.diagnostics.probability_shadow
venv/bin/python -m scripts.diagnostics.probability_shadow --replay
```

The monthly command also freezes a separate price-only control pair in
`.agents/state/probability_shadow/fixed-price-v1/` and prints it under
`priceBenchmarks`. Read that directory's `latest.json` for the comparison.
Both controls use all eligible stocks as price donors, with VT alone.
They share the same centered quarterly log price draws and issuer volatility
scaling. The annual rates `price065` (6.5%) and `price12` (12%) set mean
terminal wealth to the annual gross factor raised to the horizon in years.
These are total-return assumptions with no extra dividend or cash component.
They leave the ticker's scenario probabilities, benchmark and target intact.

The control ledger uses the same monthly cutoff and exact adjusted USD
settlement rules. The two ledgers register independently. An existing paired
plan stays frozen if the control starts later in the month. Do not assume
their entry dates or publications match. Compare the two controls on common
observations using CRPS, loss Brier, observed versus predicted losses,
central 80% coverage and interval score (width plus ten times the distance
outside the interval). Inspect `meanWealthRatio` for Monte Carlo drift.
The Git replay below continues to reconstruct the original scenario study.

The monthly command also reports `volatilityTail` by month count. Keep
`.agents/state/probability_shadow/volatility-tail-v1/{60,72,84}/` locally.
Each directory has its own sealed plans, first settlements and `latest.json`.
Each eligible ticker receives all three study horizons, regardless of its
configured valuation horizon. Existing publication, hold, retirement and
history checks apply. Each plan pairs `volTail` with its own `price12` and
`price065` controls using identical paths and exact adjusted USD endpoints.
Compare the three arms inside that plan. Earlier fixed-price registrations
may have different origins or horizons.

The tail uses the eligible panel's ascending thirds of volatility over the
eight quarterly log price moves, with average rank for ties. VT retains
its own price draws. The v1 scales are frozen separately for five, six
and seven years from the November 2026 historical archive. For each
positive resolved outcome, divide the log distance below the 25th
percentile by the log gap from the 25th to the 10th percentile, using
annual gross returns. Take the 90th percentile with equal weight per
January cohort. Shrink the pooled estimate toward one and each third
toward the pool with four prior cohorts, limiting each scale to [1, 3].

Apply the stretch below the 25th percentile of the fixed 12% draws.
Cap the extra log shift at the 10th percentile. Restore the removed
terminal wealth above the 75th percentile in proportion to each draw's
excess terminal wealth. A scale of one leaves the distribution unchanged.
There is no separate write-off mass. Compare CRPS and loss Brier alongside
the 10th-percentile breach rate and pinball loss, 80% interval coverage
and score, and Brier score for losing at least 80% of initial wealth.
Keep horizons separate and inspect the complete disjoint cohorts.
No study output feeds valuations or sizing.

Read `latest.json` for prospective results and `replay.json` for reconstructions.
The [runner](../../scripts/diagnostics/probability_shadow.py) matches each
config and history to the published manifest. It records exclusions,
including event holds and retired scenarios. It freezes predictions before
the next scheduled session and preserves every first settlement. Missing
adjusted USD closes leave gaps. Later runs can retry them. Use the actual
model horizon from the entry close to the first session on or after its
anniversary. The observed return includes reinvested dividends.

**Compare weights on identical payoffs.** The
[model](../../scripts/diagnostics/probability_model.py) takes the reviewed
bear, base and bull annualized total returns, including cash, dividends
and dilution. Cut at the geometric midpoints of adjacent gross returns.
Ties belong to base. This assigns every realized return to the closest
case in log wealth, including outcomes beyond the three cases. The
authored scenario weights, fixed 25/55/20 weights, empirical bootstrap
and shadow probabilities share those boundaries and payoffs. Estimate
the new probabilities without using the authored weights. These odds
still depend on the assumed payoffs.

- Take eight non-overlapping three-month changes ending at the last
  completed month. For positive certified trailing reported EPS available
  before each endpoint and no more than 150 days old, pair the log change
  with the change in log price less that EPS change. Persist earnings
  surprises and halve the impact of reratings each year. Use direct price
  changes for other earnings bases, incomplete earnings histories, loss
  periods and VT. Before daily bars existed, use archived adjusted levels.
  Reject missing endpoints. The empirical control compounds sampled
  issuer changes without centering, adding the frozen yield only to
  price-only levels.
- Draw 10,000 paths with a common sequence of economic quarters across
  issuers. Center each shock series. The issuer contributes eight quarters
  and the peer prior contributes four. Sample paired shocks from one donor
  per quarter. Use equal-weight same-source peers in the same macro
  family when available, otherwise all other same-source stocks. Match
  their log price volatility to the subject. VT draws only its own history.
- Scale shocks to mean one using the discrete distribution for each
  remaining duration. Apply them to base wealth excluding separately
  credited cash, then restore that cash. The resulting mean is anchored
  to the reviewed base case by design. Compare it with the simulated
  mean to spot unstable tails. Record the fraction of paths in each
  bucket, the chance of losing money or at least half the initial capital,
  and the chance of clearing each configured hurdle. This short sample
  cannot establish permanent impairment or default rates.

**Read the comparisons separately.** Lower multiclass Brier, return CRPS
and loss Brier are better. The continuous distribution has its own CRPS
and loss Brier. For repeated entries on the same session, count only the first forecast
per issuer and duration. Inspect `disjointMean` by duration, equally weighting
issuers within each complete window and then non-overlapping windows.
Inspect `laterStarts` for sensitivity to the starting month and `byIssuer`
for concentration. The latter and `allPairs` include overlapping windows.

Git replay uses the last first-parent analysis tree of each completed
UTC month, with that month's closing cutoff and universe. Only settlement
uses later adjusted levels. These are reconstructions under today's
math. The separate three-month diagnostic projects the original annualized
returns and weights onto a quarter, simulates one quarter, then annualizes
the realized return. It cannot validate multi-year weights or the
persistence assumptions. Require prospective same-horizon improvement
against the controls across issuers and windows, including downside
calibration, before independent review. There is no promotion path here.

## How a forecast earns weight

The [inference module](../../scripts/analysis/valuation_inference.py)
adds four challengers to the monthly distribution study. Each sees the
same issuer, price, dividend convention and holding period. Run the
[offline demonstration](../../tests/python/test_valuation_inference.py)
from the repository root.

```bash
venv/bin/python -m pytest -v tests/python/test_valuation_inference.py
```

### A profitable business and a painful investment

Imagine buying ABC at \$100 with earnings of \$10 a share. Over two years
its earnings grow 10% annually in every authored state. The business
delivers \$12.10 a share. What price will the next investor pay?

```mermaid
flowchart LR
    A["$100 today<br/>$10 EPS × 10"] --> B["Year 1<br/>$11 EPS"]
    B --> C["Year 2<br/>$12.10 EPS"]
    C -->|"20% · 15×"| U["$181.50<br/>+34.72% a year"]
    C -->|"55% · 10×"| M["$121.00<br/>+10.00% a year"]
    C -->|"25% · 5×"| D["$60.50<br/>−22.22% a year"]
    A -. "Synthetic adjusted closes" .-> X["$25.00<br/>−50% a year"]
    style U fill:#d1fae5,color:#064e3b
    style D fill:#ffedd5,color:#7c2d12
    style X fill:#ffe4e6,color:#881337
```

The example assumes zero dividends and cash adjustments. The probability
weighted terminal value is \$117.975. Annualizing that wealth gives
$\sqrt{117.975/100}-1=8.6163\%$. The average of the three annualized
returns answers a different question.

**Now break the forecast.** The test provider returns adjusted closes
of 100 and 25. Even the bear case missed the severity of the loss.
If earnings really reached \$12.10, the exit multiple would have been
$25/12.10=2.07$ times earnings. At a 5× multiple, earnings would instead
have been \$5. A price alone cannot distinguish these explanations.
Use the filing studies above to resolve the earnings side.

| Frozen forecast                          | Mean-wealth CAGR |   CRPS ↓ | Loss Brier ↓ |
| ---------------------------------------- | ---------------: | -------: | -----------: |
| Authored                                 |          8.6163% | 0.468934 |       0.5625 |
| History                                  |          5.6866% | 0.433719 |       0.5625 |
| Drivers                                  |          8.6669% | 0.467042 |       0.5625 |
| Evidence, regime and initial learned mix |          8.6163% | 0.468934 |       0.5625 |

All assign 25% probability to loss, so each pays $(0.25-1)^2=0.5625$.
CRPS also measures distance. History moved the bear return to −26.21%
and earned a smaller penalty. Neither score identifies the cause.
The fixture is intentionally extreme and supplies no evidence of real-world skill.

### What changes inside each forecast?

- **History.** Only certified, positive trailing EPS endpoints 320–410 days
  apart contribute annualized log changes. At least three changes give a
  median and a robust scale of 1.4826 times median absolute deviation.
  Bull, base and bear use offsets of +1, 0 and −1 scale units. With at least
  four observations, test half-lives of 0.5, 1, 2 and 4 years by expanding-window
  one-step absolute error. For half-life $h$, the next log-growth estimate
  is $2^{-1/h}z_t+(1-2^{-1/h})\mathrm{median}(z_1,\dots,z_t)$.
  Limit an existing first stage to the selected duration within the horizon,
  leaving a year for the second stage on integer multi-year forecasts.
  Historical P/E quartiles apply only without an EPS override.
- **Drivers.** ABC's base build implies \$6 billion of sales, a 20% net
  margin and 100 million shares. That gives \$12 EPS. With year-one EPS of
  \$11, the remaining growth is $12/11-1=9.09\%$. In general solve
  $g_2=(E_T/[E_0(1+g_1)^n])^{1/(T-n)}-1$. When the build is absent,
  estimate log growth from up to five contiguous annual transitions,
  requiring three. Subtract median log share growth from median log sales
  growth and add $\log(m_{median}/m_{latest})/T$ for margin normalization.
  The fallback is median certified log EPS growth, then the authored rate.
  A separate nonzero dilution drag blocks inference to prevent duplicate charges.
- **Evidence.** Use the existing independence-group posterior for fresh
  same-unit estimates. For directional tilts, require a matching frozen
  thesis claim and score observed before today. Use the original probability
  and direction. Average Brier loss within each independence group, falling
  back to target date. With $G$ groups and losses $b_g$, multiply the existing
  log-odds tilt by $\max(0,1-4(1+\sum_g b_g)/(4+G))$. Four neutral
  pseudo-observations shrink the estimate. Without history the tilt is zero.
- **Regime.** Count one loss fraction per disjoint period for the base
  scenario's macro family. For prior bear mass $b$ and observed fractions
  $f_t$, propose $(4b+\sum_t f_t)/(4+N)$ within the available tail mass
  and stock bear floor. Hold base mass fixed. ABC moves from 25% to
  $(4\times0.25+1)/5=40\%$ in this challenger. This estimates a downside
  proxy. A negative return alone does not establish a macroeconomic event.

Historical growth, historical multiples, dated consensus and fallback
growth move halfway toward the estimate with movement capped at one
authored sigma per parameter. Missing scales leave those values unchanged.
An inferred improvement to the bear return restores the original bear
growth and multiple. The candidates retain paired growth and multiple
states. A finite scenario grid can miss events beyond every state.

### The next forecast

```mermaid
flowchart LR
    F["Freeze five models<br/>and the current mix"] --> O["Wait for both<br/>scheduled closes"]
    O --> S["Score every model<br/>on the same outcome"]
    S --> V{"Complete disjoint<br/>periods available?"}
    V -->|"No or missing close"| A["Use authored weights"]
    V -->|"Yes"| W["Check downside and<br/>issuer concentration"]
    W --> N["Freeze next month's mix"]
    A --> N
    N --> O
```

For each horizon average losses across issuers first, then across $N$
disjoint periods observed before registration day. Let $d_k$ be mean
authored CRPS minus candidate CRPS. Require positive gain, no increase
in mean loss Brier and positive average worst leave-one-issuer-out gain
where available. A one-name period cannot test issuer concentration.
It uses the aggregate gain in this check.

Give each passing candidate raw weight $N d_k$. Give the authored
forecast $4\max_k d_k$ including zero, or 1 if all gains are zero.
Normalize to sum to one. With no eligible evidence the authored share
is 100%. ABC's synthetic gains of 0.035215 and 0.001892 imply about
79.15% authored, 19.79% history and 1.06% drivers in the next mix.
The regime proposal earns zero until it improves a later score.

For model mass $w_k$, scenario mass $p_{ki}$ and annualized return
$x_{ki}$, preserve the entire mixture when computing the point estimate.

$$
r=\left[\sum_{k,i}w_kp_{ki}(1+x_{ki})^T\right]^{1/T}-1.
$$

After two eligible periods the report also gives root mean squared
point errors. Historical log-growth dispersion, selected-model fitting
error and realized return error have different units and interpretations.
None alone supplies a calibrated parameter standard error.

### Reproduce and inspect a registration

```bash
venv/bin/python -m scripts.analysis.valuation_distribution
```

This command writes private state and can request market prices for
mature plans. The daily runner includes it. Check
`.agents/state/valuation_distribution/latest.json` under
`snapshot.registered[months].inference[symbol]`. Inspect the matching
monthly plan for inputs, candidate parameters, masses and returns.
Existing plans stay frozen. A legacy plan first gains challengers in a
new month. Scores require complete comparisons across the registered
group. An excluded challenger leaves the original study available.
A missing scheduled price suspends training for that horizon.

| Input                   | Eligibility and fallback                                                                                                                                                                                                                            |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `overrides.epsBridge[]` | Signed per-share `delta`, `source`, `basis` and `available` date. Reported EPS plus adjustments must match within half a cent. An absent bridge leaves the override marked for review. Arithmetic reconciliation cannot verify accounting judgment. |
| `market.consensus.fy1`  | Require positive `epsAvg`, `baseEnd`, `fiscalEnd` and matching `basis` against `overrides.epsBasis` or reported EPS. Annualize by actual elapsed days divided by 365.25. Only an existing base first stage can move.                                |
| `market.cashRecovery`   | Dated `available`, `source`, nonnegative `restrictedPerShare` and `taxPerShare`. Reduce an existing cash credit by limiting its fraction to recoverable net cash.                                                                                   |
| `predictions[]`         | Register the unresolved claim with a future target and `direction` before the answer. Supply `outcome_available_date`, `resolved_date` and boolean outcome on resolution. Preserve the claim and deadline.                                          |
| Filings and rates       | Use the latest available private annual panel and a strictly prior annual rate within seven days. No fresh rate means no conditional size.                                                                                                          |

An EPS bridge with `overrides.baseEnd` starts from the latest filed diluted
EPS for that fiscal period. The filing must be current, match the share
units and have been available by `epsAsOf`. A failed check blocks valuation.
Bridges without `baseEnd` continue to use market EPS.

The conditional size uses residual volatility
$\sqrt{\max(0,\sigma^2-\mathrm{Var}(x))}$, the existing GH-7
drawdown-constrained solver, the configured Kelly scale and the position
cap. It omits joint portfolio constraints and execution costs. Keep it
separate from executable weights. The [risk](../../scripts/analysis/valuation_risk_forward.py)
and [turnover](../../scripts/analysis/valuation_turnover.py) studies evaluate
those additional questions. No experiment writes a live thesis, changes a
risk limit, chooses an investment mandate or places an order.

## Weekly review checklist

1. Reconcile the run records and denominators. Identify the first exclusion
   or missing endpoint before attributing a change to the model.
2. Reproduce one discrepancy against the frozen control. Check date, units,
   share basis, fees and whether enough independent periods have matured.
3. Test whether a favorable conclusion survives missing outcomes, issuer
   concentration and the relevant cost stress. State which comparisons
   were selected after seeing results.
4. If evidence supports a repair, add a regression case for the failing
   input and preserve the original records. Otherwise record the open
   question and finish without a PR. No score automatically changes a
   trading rule, portfolio cap or live parameter.

## Independent cash-flow check

Run this private check on company onboarding, every full thesis update,
any operating or valuation review, and any material warning.
It compares the first agent estimate with history, analyst forecasts and
price-implied growth. The portfolio engine continues to use scenario EPS
and exit P/E. The check neither writes ticker data nor changes Kelly sizing.
Use a separate methodology for funds and financial companies. Hold the
research decision when a comparable five-year operating build is unavailable.

### Sequence

Use the same private archive across checkouts. The default is
`.agents/state/valuation_anchors`. Set `DRIVERS` to the dated, verified
`valuation_drivers` report from the daily runner. Confirm the first filings
use USD totals and diluted listed shares, including splits and ADR ratios.
Supply a consistently converted report for other bases. Keep exports,
assumptions, proposals and evidence outside tracked files.

1. Pin the pre-edit commit as `BASE`. Use the merge base when auditing
   a PR. Prepare the baseline before Phase A. Keep the generated file closed.
   The CLI prints only the ticker. Use `--feed` for a local or HTTPS JSON
   export and optionally `--public` for visible Stock Analysis rows.
   Omit an unavailable source and document the resulting coverage gap.
2. Build the annual path and provisional scenarios independently. Rank
   questions before allocating research time. Investigate both tails. Register
   them before reading the private reference, prices or consensus. Archive
   paths use the UTC registration date. Complete review the same UTC day.
3. Collect the [management outlook](#management-outlook-after-registration).
   Inspect `requiresEvidence`, compare the implied economics with primary
   sources, and revise the proposal and ticker scenarios if warranted.
   Run review against the final proposal. Missing evidence exits 1. Invalid
   inputs exit 2. Review the sources independently before accepting a pass.
4. Run score whenever fresh first filings arrive. This reads every private
   registration, including earlier dates. Files are created exclusively.
   Never remove the original registration to improve the score.

```sh
python -m scripts.analysis.valuation_anchors prepare --symbol "$TICKER" --drivers "$DRIVERS" --input "$SETTINGS" --feed "$EXPORT" --public
python -m scripts.analysis.valuation_anchors rank --input "$PROPOSAL"
python -m scripts.analysis.valuation_anchors register --symbol "$TICKER" --input "$PROPOSAL"
python -m scripts.analysis.valuation_anchors parameters --symbol "$TICKER" --input "$PROPOSAL"
python -m scripts.analysis.valuation_anchors review --symbol "$TICKER" --input "$PROPOSAL" --evidence "$EVIDENCE"
python -m scripts.analysis.valuation_anchors score --drivers "$DRIVERS"
```

### Input contracts

The settings example uses synthetic rates, counts and evidence. Replace
them with verified data. Choose and justify rates
before seeing the benchmark. Use the next five **fiscal** ends after the
last reported year. A stale price, incomplete calendar or reporting lag
across an already ended period requires fresh inputs.

```json
{
    "ends": ["2027-12-31", "2028-12-31", "2029-12-31", "2030-12-31", "2031-12-31"],
    "basis": "USD per listed share; USD totals",
    "epsBasis": "reported",
    "baseRates": {
        "years": 5,
        "counts": { "bear": 6, "base": 11, "bull": 3 },
        "cohort": "All profitable hardware suppliers in the starting sample including subsequent failures",
        "outcomes": "Five year EPS CAGR below zero, zero through ten percent, or above ten percent",
        "through": "2025-12-31",
        "date": "2026-03-31",
        "source": "https://example.org/illustrative-cohort",
        "locator": "Table 3, starting cohort and final outcomes",
        "reason": "Starting profitability and investment intensity resemble the issuer"
    },
    "required": 0.12,
    "perpetual": 0.025,
    "peerPe": 18,
    "source": "Dated peer group, share basis and rate rationale"
}
```

- For every three-case review the coordinator must freeze the same-horizon
  empirical `baseRates` and scenario `epsBasis` before registration.
  Define the starting population, mutually exclusive thresholds and
  treatment of failures. Count completed outcomes available by the source
  date. Preserve the underlying observations privately for replication.
  Check for overlapping windows, survivorship and selection bias. If there
  is no defensible cohort, document the gap and keep the hold. Never turn
  proposed probabilities into artificial counts. The blind analysts must
  estimate their probabilities independently of this control.
- Use `reported` for diluted GAAP earnings. For `normalized`,
  `operatingExInterest` or `taxedOperating`, source the matching starting
  `overrides.eps` and `overrides.epsBasis`. Put `epsAdjustments` in
  `underwriting` keyed by bear, base and bull. Each entry supplies a
  source, date, locator, reason and `amounts`, one signed USD adjustment
  per explicit operating year in fiscal order. Model EPS equals reported
  EPS plus the adjustment. The first five base amounts must match the
  proposal's `epsBridge`. Keep the two consensus tests on diluted GAAP.
- An optional `industry` object holds sourced decimal `growth`, `dilution`,
  `margin` and `cashMargin` with a `source`. These replace estimates with
  fewer than two samples. Otherwise use medians from up to six consecutive
  filings. Thin samples and missing coverage elevate uncertainty.
- The export has `symbol`, `currency` (USD), `provider`, ISO `asOf`,
  `basis` equal to `OCF-capex;absolute;diluted-GAAP-EPS`, and `periods`
  keyed by fiscal end. Each available `revenue`, `eps`, `fcf`, `ocf`,
  `capex` and `operatingMargin` is an object with `mean`, `low`, `high`,
  `analysts` and optional `mean90dAgo`. Use positive capex outlays.
  Use the metric's own contributor count. Exports expire after 45 days.
  Estimates below five contributors remain descriptive. Large OCF less
  capex inconsistencies exclude FCF. Public estimates are indicative only
  because the metric coverage and vintage are unverified.
- The proposal has the same `ends` and five ordered `path` rows. Supply
  `revenue`, `shares`, `netMargin`, `operatingMargin`, `ocf`, `capex` and
  `epsBridge` in each. Use decimal margins and absolute totals. The signed
  per-share bridge converts GAAP EPS to the scenario basis. Explain each
  adjustment and timing difference. Use zero when identical.
- Evidence maps each flagged key to an ISO `date`, HTTPS deep link
  `source`, passage `locator` and a `reason` of at least six words.
  Substantiate the amount, direction and mechanism. Address outside-view
  probabilities, rate assumptions, any coverage gaps and subsequent changes.
  The CLI checks structure. The reviewer checks the factual support.

### Private earnings call archive

Use the first-party [call reader](../../scripts/earnings_calls/__main__.py)
for the quarterly sweep. The standard window ends at each company's
latest reported fiscal quarter in the [portfolio snapshot](../../scripts/earnings_calls/archive.py).
Check the end period on a new release. Set `--ticker` and `--through` to
move the window or add an issuer. `--quarters` defaults to eight.
The portfolio comes from current holdings and the analysis watchlist.
VT is an ETF. Unknown calendars stay explicit until supplied.

```sh
venv/bin/python -m scripts.earnings_calls backfill
venv/bin/python -m scripts.earnings_calls coverage
venv/bin/python -m scripts.earnings_calls backfill --ticker NVDA --through 2027Q3 --secondary
venv/bin/python -m scripts.earnings_calls search cloud --ticker GOOG --quarter 2026Q3 --speaker Pichai --section qa
venv/bin/python -m scripts.earnings_calls compare outlook --ticker NVDA --section prepared --outcomes
```

The collector reads static issuer listings, linked quarterly event pages
and direct PDF, HTML and recording links on approved publisher hosts.
It skips redirects, embedded players behind registration and ambiguous
periods. Check `errors` and each quarter's separate `transcript` and
`recording` entries even after a successful run. Missing evidence stays
missing. Repeating the command preserves prior versions and checks for
new issuer publications. With `--secondary`, unresolved periods can also
use public third-party listings and revision-pinned copies. Only retrieve
material you are authorized to use. To index a permitted local file, use
`import --ticker GOOG --quarter 2026Q3 --file PATH --url HTTPS_SOURCE`
and add `--audio` for a recording. Local text always enters as unverified.

Keep the SQLite archive private in `.agents/state/earnings_calls/` or set
`FUND_CALLS_DIR` to a dedicated directory with mode 0700. Source bytes,
SHA-256 fingerprints, extracted turns and first observation times stay
local. The implementation includes no third-party protocol text or
vendored code. Publisher and model rights remain separate. Keep transcripts,
recordings and model weights out of commits and public reports.

For English calls without an issuer transcript, the collector tries both
local recognizers on the same 16 kHz mono audio. In the calling environment
install FFmpeg and the optional `openai-whisper` and `qwen-asr` packages.
Point `FUND_WHISPER_MODEL` at a trusted local checkpoint and
`FUND_QWEN3_MODEL` at a local Qwen3-ASR model directory. A retry keeps
the successful channel and fills the missing one. Compare the two
timestamped readings against the recording for numbers, units, negations
and timing. Agreement still carries `UNVERIFIED`.

Search returns literal matches in all versions. Pin `--id` to replay a
citation with its source URL, hash, one-based turn and zero-based text
offset. PDFs include the page. Audio anchors are in milliseconds.
Check inferred speakers and Q&A boundaries against the original.
Compare shows up to two passages per selected version and changes in
their vocabulary across adjacent quarters. A missing keyword does not
establish a withdrawal. Use the thesis claim tracker to evaluate the
commitment and `--outcomes` to inspect the current guidance ledger for
the same fiscal window. A raised guide never counts as a realized result.
No transcript changes a forecast, position or resolved outcome.

### Management outlook after registration

After freezing the independent forecast, have a separate reader inventory
management's latest results release, earnings call including Q&A, and any
multi-year targets still in effect. Check the inventory against the original
passages for omissions, withdrawals and changes of basis. A complete JSON
object cannot prove the reader found every claim.

Add an `outlook` field to the private evidence file alongside the flagged
keys. Use the ticker and UTC review date. Give each source its publication
date (no later than the review), HTTPS deep link and passage locator.
In this fictional example the model discounts an indication to allow for
delayed shipments. The adjusted EPS ambition has no reliable GAAP bridge.

```json
{
    "outlook": {
        "symbol": "ABC",
        "asOf": "2025-03-01",
        "sources": [
            { "source": "https://example.org/release", "date": "2025-02-10", "locator": "Outlook" },
            { "source": "https://example.org/call", "date": "2025-02-11", "locator": "Q&A, p. 5" }
        ],
        "claims": [
            {
                "id": "chips",
                "sourceIndex": 0,
                "period": "FY2026",
                "metric": "chip revenue",
                "unit": "USD million",
                "basis": "segment sales",
                "kind": "indication",
                "stated": 40,
                "modeled": 35,
                "rationale": "Customer testing pushes five million into FY2027."
            },
            {
                "id": "eps",
                "sourceIndex": 1,
                "period": "FY2026",
                "metric": "EPS",
                "unit": "USD/share",
                "basis": "adjusted",
                "kind": "ambition",
                "stated": 3,
                "modeled": null,
                "nonComparable": "Management did not disclose the stock compensation adjustment.",
                "rationale": "The forecast retains diluted GAAP earnings per share."
            }
        ]
    }
}
```

Use a unique ID per claim, a zero-based `sourceIndex` and a `kind` of
`guide`, `indication` or `ambition`. Record finite amounts in the same
units and basis. Explain each difference on its merits. If no comparison
is possible, set `modeled` to null and give a specific `nonComparable`
explanation of at least six words. Omit that field for numeric comparisons.

When no material targets apply, retain the dated sources, use `claims: []`
and give an `outlook.noGuidanceReason` of at least six words grounded in
those passages. Unavailable sources leave the review unresolved. Review
reports missing coverage, source indices and claim IDs alongside other
evidence gaps. Resolve them before freezing the review. Keep the original
registration unchanged for scoring.

### Historical decision replay

The chart's weekly **replay** is a fixed research proxy. It answers what
the same rule would have estimated across the current watchlist. It cannot
recover an unrecorded analyst opinion. It uses no live scenario assumptions,
subsequent outcomes, forecast overrides or holdings. Keep reconstructed
observations out of `valuationHistory`, the blind registry, timing training,
portfolio sizing and order decisions.

- The archive starts in May 2021. For Wednesday estimates, take the
  latest provider observation no more than seven days old, present in
  an earlier UTC-day commit of the
  [historical estimates table](https://www.dolthub.com/repositories/post-no-preference/earnings).
  Match current and next open annual provider periods in one vintage.
  Check per-share units against splits. Five contributors per period
  qualify for **Street EPS**. These are provider estimates with no
  certified GAAP bridge. Never promote them to the reported-EPS ledger.
- Use the second positive forecast level. Fade annual growth from the
  first to second forecast (clamped to −15% through +30%) toward 3% over
  three steps and finish at the fifth anniversary. Start with 3% growth
  when the first level is nonpositive. If either quote is unavailable
  or thin, prefer **Filed EPS**, a positive certified historical level
  released before the signal and at most 180 days old (400 for annual
  PDD). Fade year-over-year growth the same way, using 3% when no positive
  comparable exists. Without that fallback show a **Thin EPS** estimate
  only when two provider forecasts exist. Exclude it from primary tests.
- Take the median of prior weekly price to positive base earnings ratios
  on the same method over three years. For provider rows the base is the
  prior fiscal year's provider EPS. Clamp the median to 8–45× and average
  it with 20×. Use 20× alone until twelve samples exist. For VT, **Fund
  yield** capitalizes trailing distributions grown 4% annually at the
  median prior price/distribution ratio, initially 50×. Add five flat
  years of trailing distributions to terminal prices. Discount total
  value at 17%, 12%, 6.5% and 4% for the four zone boundaries.
- Regenerate with `venv/bin/python -m scripts.analysis.decision_replay <archive>`
  from a frozen input directory. Supply one JSON per symbol with
  date-keyed split-aligned USD `prices` and `dividends`, ISO `splits`,
  certified `eps` entries (`d`, `v`) and ascending paired `quotes`.
  Each quote records `observed`, `committed`, `commit`, two fiscal `ends`,
  `first`, `second`, `prior` and the lower analyst count in `analysts`.
  Retain raw source vintages and publication clocks with the private
  experiment. Verify the overlapping daily bars before generation.
  The chart validates the archive's final close against current history.
  A changed share basis requires a new archive.
- Use `--ticker <TICKER>` to publish a single addition. Full publication
  validates all required panels before writing. Both modes use holdings
  plus watchlist, including dotted symbols. In `valuation/replay_policy.json`
  the default equity method uses a 180-day filing window. Select
  `{"method":"annual"}` for 400 days or `{"method":"fund"}` for distributions.
  If defensible inputs do not exist, record a reason such as
  `{"unavailable":"IPO postdates all frozen observations"}` under the symbol.
  Remove that reason before publishing. Never use it to mask a stale series.
- Run `make ticker-coverage` offline after onboarding, promotion or removal.
  CI and scheduled sync check authored inputs, shares, index paths, history
  and replay against the same universe. READY includes a non-thin estimate
  before today (UTC) and the first recorded valuation. THIN means only
  sparse forecasts are available for that period. UNAVAILABLE needs an
  explicit reason and no replay file. MISSING, STALE, malformed or
  orphaned outputs fail the gate.
  A rolled-off or changed anchor needs a refreshed frozen archive. Retire
  orphaned outputs and policy entries when a ticker leaves both lists.
  Advisory columns show thematic cluster, screener bucket, public candidate,
  event file, local IR/RSS registration, EPS checkpoints and manual prediction
  counts. Absence from a local source list says nothing about live feed health.
- For the four-way comparison freeze the Wednesday decision before the
  next session close. Compare passive, price at or below estimated fair,
  the previous completed week's close above its 20-week mean, and both
  conditions. Use total returns with costs and include idle cash. Report
  a common-coverage test separately. The current watchlist creates
  selection bias. This experiment cannot measure unrecorded overrides.

### Two-year EPS procedure

Every new anchor registration freezes two fiscal EPS comparisons. Run
`prepare` with the validated annual export when available. Keep the
operating analyst blind through `register`. Inspect `epsComparison` on
registration and again in `parameters` and `review`. Use diluted GAAP
earnings per listed share from sales times net margin divided by diluted
shares, before any valuation-specific `epsBridge`. Compare levels even
when earnings are negative. The signed difference is analyst minus
benchmark in USD per share. Divide by the absolute benchmark for the
relative gap, leaving it undefined at zero.

After registration, use `epsPolicy` to start the reviewed **base** forecast.
For each of years 1 and 2, `defaultEps` equals eligible consensus. If
comparison is unavailable, use the frozen historical estimate for that
year (projected revenue times historical net margin divided by projected
shares). Check `defaultMinusMechanical` and the implied net margin at the
proposed sales and share count. Rebuild the operating drivers or explicitly
justify a different forecast. A matching base path needs no override.
`defaultModelEps` separately includes the accounting bridge. Do not use
that bridge to close a forecasting gap. Retain the blind forecast unchanged.

### Reviewed base EPS in years 3–5

Use the **50% reinvestment blend** for every eligible ticker. Keep the
frozen positive, reconciled GAAP pair from one provider and observation
time. A reviewed FY2 departure never resets this anchor. When the pair
fails, keep the operating plan and report `epsGrowth.gap`. A normalized
quote needs its documented GAAP bridge even when both growth rates agree.

1. Divide FY2 by FY1 and subtract one. Clamp to −15% through +30%.
   Compound for one, two and three years. These gross factors are the
   bounded comparator and fallback. Use it for fewer than two comparable
   annual filings or a financial issuer. Identify financials and REITs
   with `financial: true` in the preparation settings.
2. Use up to five consecutive annual filings. Combine recent sales CAGR
   (up to two years) and median annual growth with capital-supported
   growth by taking their median. Without capital support average the two
   sales measures. Clip recent and final growth to −15% through +40%.
3. Over up to four filings, require at least three years, positive initial
   capital, over 5% capital growth and positive interim operating income.
   Divide added capital by cumulative prior operating income times 0.79
   and bound to 0–150%. Divide the change in operating income times 0.79
   by added capital and bound to −15% through +60%. Bound the product
   to −15% through +40%. Missing inputs omit this component.
4. For positive growth and margins, average current operating margin with
   median incremental margin on sales increases of at least 5% (clip
   incremental margin to 0–80%). Limit projected margin to 50–150% of
   current and at most 100%. Otherwise use the sales path. Divide each
   operating factor by the FY2 factor and adjust for median same-filing
   annual diluted share growth bounded to −6% through +10% (zero if absent).
5. Multiply frozen FY2 EPS by the square root of the product of the
   bounded and operating gross factors at each horizon. For FY2 EPS of
   $2, bounded growth of 10% and operating growth of 20%, FY3 is
   $2 × √(1.10 × 1.20), about $2.30. Inspect `epsGrowth.reinvestment`
   for inputs or fallback reason and `epsPolicy` for the selected target.

Review each `epsTarget.N` hold by checking the economics of the operating
plan. An incompatible base path stays in research. Preserve the original
blind path, accounting bridge, and cash-flow reconciliation. No automatic
rewrite of published assumptions, scenario weights, multiples or years
beyond FY5 occurs. Older registrations can settle but need a new blind
registration before review under the new rules.

`growthComparison` stores the bounded path, eligible blend, blind forecast,
and a separate fundamental shadow estimate for first-filing settlement.
Test peak margin, cyclical rebound, temporary weakness and supported
expansion in that order. Missing expansion evidence is a gap. These
alternatives cannot change the reviewed target. For horizons 3–5 the
`epsShadow` results use bounded EPS as the comparator in the existing
`consensus` error column. Use the `source` field to distinguish projections
from direct analyst estimates.

For each horizon take the latest eligible settled forecast of each other
issuer, scored strictly before preparation. Divide actual minus bounded EPS
by that forecast's FY2 anchor. With at least 30 issuers, apply the inclusive
10th and 90th percentiles to the new FY2 anchor around bounded EPS. Keep
the center inside the interval and allow losses. These asymmetric shadow
ranges do not set trading scenarios or probabilities. Report both misses
and coverage. Keep provider-basis research separate from filed GAAP data.

The review checks the actual base operating path. Its signed difference
from the default is `requiredOverride`. A nonzero difference blocks the
review until supported. Reconcile the reviewed plan to each proposed
live growth parameter through the existing case worksheet. Publication
remains a separate decision. A rolling growth curve need not reproduce
each fiscal point exactly.

Match each of the first two fiscal ends exactly. A validated GAAP export
with adequate coverage retains priority under its 45-day rule. Existing
direct GAAP quotes and explicitly registered bridges remain available.
Otherwise the daily private driver report supplies `gaapConsensus` for
every tracked issuer, including explicit gaps. For older reports without a
snapshot, live `prepare` requests one. Registration, review and settlement
only use the frozen reference. Keep the benchmark closed while underwriting.

The collector requests `get_earnings_estimate(methodology="gaap")` once per
eligible issuer. It checks the annual table against the raw
`earningsTrendGaap` module. The default module may still be normalized.
These analyst populations can differ. Never apply their spread as an
accounting adjustment or replace the published normalized series.

- Require USD amounts, at least five analysts per eligible estimate,
  a consistent range and a unique annual observation at most seven UTC
  calendar days old. The clock is the observation time. A split from that
  date through registration blocks comparison until a fresh quote arrives.
- Match the first provider prior to the latest available filed diluted EPS
  within half a cent. Require positive diluted shares and an accession.
  Match the second prior to the first estimate from the same observation.
  Missing evidence, a changed share basis and unexplained currencies stay
  out. A failed source does not prevent the existing fallbacks.
- Some 52/53-week issuers have month-end provider labels. Keep both dates.
  Accept that label only when four consecutive filed ends 364 or 371 days
  apart uniquely support a last or nearest weekday rule and the exact
  registered fiscal end follows it. Check the actual calendar in the
  issuer filing. Never round a forecast or settlement to the closest date.
  All other labels must equal the registered dates. Never relabel a closed
  year, infer a year from a rolling horizon or project EPS from a growth rate.

Inspect `epsBenchmarks[].reconciliation` for the accession, prior values,
calendar, provider date and source. `directGaapGap` records why an automatic
quote could not be used. A mixed pair cannot anchor the blend.

For normalized Yahoo
EPS the coordinator may pre-register `settings.epsToGaap` keyed by exact
end, before opening the analyst path. Record a signed `adjustment` to add
to normalized EPS with the same source, reason and driver arithmetic
below. Verify the provider exclusions, taxes, diluted shares and split
basis. Keep converted comparisons in a separate cohort. Leave unsupported
conversions out.

Supply one entry per flagged year in the existing review evidence. For
example, if the reviewed first-year forecast exceeds consensus by $0.20
per share, provide the following structure with real dated evidence.

```json
{
    "epsBenchmark.1": {
        "source": "https://example.org/filing",
        "date": "2026-02-01",
        "locator": "page 17",
        "reason": "Firm orders add shipments above the expected run rate",
        "override": 0.2,
        "drivers": [{ "name": "volume", "unit": "million units", "change": 2, "epsPerUnit": 0.1 }],
        "falsifier": "Shipments miss the contracted minimum next quarter"
    }
}
```

Use `epsBenchmark.2` independently. For a second-year override, include a
`persistence` object with the exact fiscal `end`, a second document's
HTTPS `source`, `date`, `locator` and a `reason` explaining why the effect
lasts into that year. Both documents must be available by registration.
The check compares host and path, ignoring query parameters and fragments.
Reviewers verify substantive independence and the underlying facts.

The signed `override` must match the difference in USD per share within
$0.00000001. The sum of signed changes times EPS sensitivity must reconcile
within the smaller of $0.0001 or 1% of the gap. No directional uplift is
applied. For a missing comparison retain the source, date, locator and
reason, and set `unavailable` to the exact `gap`. A departure from the
mechanical fallback requires the same override evidence as a departure
from consensus. Missing comparisons never count as matches or wins.

The daily `drivers` step and manual `valuation_anchors score` both return
`epsShadow`. Keep the default private archive on the persistent runner.
The first eligible registration per symbol, fiscal end and horizon counts
once. Following an issuer continues outside the current screen. Compare
the frozen blind forecast and, separately, the same-day reviewed path
against the same benchmark on matched pairs. Require consecutive original
filings and unchanged base share units. Hold splits, missing filings and
basis conflicts for verification. Settlement writes `eps-YYYY-MM-DD.json`
once beside the forecast. Old forecasts without frozen comparisons stay
outside the experiment. Prepare a fresh registration for live review of a
legacy archive, including any forecast without `epsPolicy`. Inspect pending,
overdue, repeat and coverage rows. An
archive error marks the daily report partial. Inspect its `gap` and use
the manual score command for detailed diagnostics.
Report pairs, MAE, signed forecast-minus-actual bias, wins and ties by
horizon and basis. Positive `maeSavedByConsensus` favors consensus.
For new reviews, compare `consensusFirst` (all eligible reviewed pairs)
and `overrides` (only changed forecasts) with the same consensus on each
subset. Older settlements remain in the original cohorts. This study
cannot change published estimates, sizing or positions.

### Daily EPS coverage and pending annual results

Read `epsCoverage` in the private driver report. Each tracked symbol has a
reason for a hold or a dated `usdEps` path. Inspect `growth.source` and
`growth.reinvestment` for the model, underlying history and capital support.
The monitor derives fiscal ends from consecutive month ends or the verified
weekday rule above. Match a configured calendar when one exists. The
registered review still requires its own calendar and listing basis.

- `forward` uses two open annual periods. Confirm eligibility again at
  preparation. The daily monitor considers automatic feeds only. Explicit
  exports, bridges and sector settings in the review can change the result.
- `pendingResults` is a private estimate for a December year end through
  at most 45 days after close. Keep the original annual dates. For a 2026
  close, the estimates remain 2026 and 2027, with model outputs for
  2028–2030. Never count this as two forward years. It cannot enter
  registration, scoring or published assumptions. It expires when the
  annual series rolls, the supporting checks fail or the window closes.
- Require the same explicit GAAP series, filing reconciliation, freshness,
  analyst counts and split protection. In addition, reconcile the issuer,
  December fiscal end, prior 10-K and third-quarter 10-Q to SEC submissions.
  A subsequent annual or quarterly filing, or a results 8-K, stops the
  estimate. Check that annual mean less filed nine-month diluted EPS falls
  inside the same observation's GAAP Q4 range from at least five analysts.
  This is a consistency check only. Changing diluted share counts prevent
  exact addition of quarterly EPS. SEC submissions may lag a press release.
- An observation without comparable filed history stays under `candidate`.
  For covered depositary receipts, compare the same 20-F's local diluted
  EPS times ordinary shares per ADS to the vendor prior before any currency
  conversion. A mismatch or an unconverted history remains on hold.

The daily collector also checks
`.agents/state/valuation_gaap/<SYMBOL>.json` for a private secondary export.
Use the annual export fields above, including `basis` equal to
`OCF-capex;absolute;diluted-GAAP-EPS`, USD per listed share, provider,
symbol, observation date and `periods[exactEnd].eps` with mean, low, high
and EPS analyst count. Include an HTTPS citation in `source` and the
provider's prior diluted EPS and fiscal end in `prior.eps` and `prior.end`.
Supply only approved data. An adjusted series, a broad analyst count or a
reported mean without its own range and coverage cannot qualify.

A secondary pair must be at most seven days old, match the prior filing
and pass both forward-year checks together. It replaces an incomplete
automatic pair only when no eligible preferred quote exists. Never patch
one year with another provider or move a closed year forward. Check
`alternativeGap` when the fallback fails. The collector freezes the inputs
for preparation. Later edits to the private file cannot change a review.

### Account-free sources

The normal ticker sync already fetches Yahoo revenue estimates. When FY0
and FY1 each have at least five analysts and implied growth matches reported
growth within two percentage points, `modeledFromYahooSales` applies the
historical cash margin. Years three through five use historical revenue
growth. Every row records the sales source. Yahoo's historical free cash
flow and long-term earnings growth are not forward FCF estimates.

For a dated public cross-check, an independent researcher can save a JSON
object keyed by symbol in `public/YYYY-MM-DD.json` under the private archive.
Each record has `symbol`, `currency` (USD), HTTPS `source`, ISO `observed`
matching the filename and `years` keyed by four-digit fiscal ending year.
Include only reported numeric forecasts of `fcf`, `revenue`, `ocf` and
`ebit` in absolute USD. Omit unavailable cells. Confirm currency, fiscal
year and identity on the public page. The seven-day observation window
does not certify provider freshness. This comparison matches fiscal labels
only and stays separate from verified consensus. Only complete series
produce a five-year mean and DCF. The optional live public request records
a gap on failure. Neither public path requires credentials.

### Reading the result

The DCF discounts annual OCF less capex per share at the required equity
return, assumes flat net borrowing and uses perpetual growth below that
return. Treat it as a proxy. Each fiscal period gets one full discount
step, so partial-year timing, debt changes and repurchase funding need
separate review. Consensus uses historical share projections. The reverse
calculation solves for constant annual per-share growth from positive
trailing cash flow. Missing FCF years suppress the consensus value.
Nonpositive terminal cash flow has no perpetual value estimate.

Review differences above 20% of the reference level, five percentage
points for margins and implied growth, and 5% for scenario EPS reconciliation.
These are review thresholds, not empirically calibrated bounds. The first
registered revenue and FCF forecasts are scored against first filings.
Errors scale by realized sales. Fit separate agent weights for each metric,
horizon and control on earlier observations only, counting each issuer and
period once. The squared-error fit needs ten pairs across three issuers
and distinct predictions. Ten equal-weight pseudo-observations shrink it
toward 50%. Report sample sizes and absolute errors alongside weights.

Preparation refreshes scores from the supplied filing report. Registration
stores the fitted weights and the prospective blended forecasts alongside
the original forecasts. Missing weights or estimates produce no blend.
These estimates remain private and do not feed live sizing.

### Evaluate the research alongside engineering quality

When first filings arrive, report `score` results alongside the engineering
outcomes from `bin/agent dashboard`. Keep the private `byAgent` breakdown
local. Use a stable forecast author identifier across vintages. A prior
score without an author appears under `unattributed`. Use the earliest
paired forecast per issuer, fiscal end, metric, horizon and control within
each group. Never sum overlapping author groups. Observations become
eligible the following day. Empty samples are unknown.

Compare wins on absolute error, MAE and `agentMisses` with `controlMisses`.
Missed upside means actual revenue or cash flow exceeded the forecast.
Missed downside means actual results fell short. Both magnitudes divide
by realized sales and average across **all** pairs, including hits. They
sum to MAE. These measure operating errors, not stock returns. Investigate
recurrent misses on both sides before changing research priorities. Keep
the holdout intact. Commit count, valuation movement and clean tests
provide no information about forecast accuracy.

## Shadow underwriting for new and revised theses

Keep the dated archive private. It includes frozen configuration snapshots. Run this alongside the existing forecast protocol
on every new or material valuation. A legacy verification alone cannot clear
this research hold. The shadow calculation never updates a position, risk
policy, live scenario or price. Use the
[synthetic example](../../tests/python/test_underwriting.py) for a complete
plan and validation input. Its numbers are test data.

The [sales baseline](../../scripts/analysis/shadow_baseline.py) uses
`paired-reliability-v2` for new packets. Match each model to run rate on
identical settled fiscal years. Keep the existing three neutral observations
and one percentage point error floor. Multiply a challenger's relative score
by $n/(n+3)$ before normalizing across available models. The run-rate anchor
has reliability one. Report the equal-weight control, paired error counts
and absolute errors, signed error correlations for at least three
nonconstant pairs, and weights with each settled year omitted. The latter
holds the issued predictions fixed. Legacy packets retain their original
weight rule for replay. This comparison measures sales forecasting only.

### Before opening any reference figures

Add `underwriting` to the proposal for both register and review. Freeze the
five annual rows and all three scenarios together. Use USD totals, listed
shares, fiscal years and decimal fractions throughout.

- Provide version 1, author, symbol, profile, asOf, baseYear, cash, debt,
  shares and holdout start. Use hardware, semiconductor, manufacturing,
  software, platform or industrial only for compatible operating companies.
  Route financials, resource cycles, property, unrecoverable losses and
  complex financing to specialist review. Keep sizing on hold.
- Use distinct driver scopes including geography, year basis, value chain,
  unit and currency. Define the launch year. For each segment forecast units
  times price or TAM times addressable fraction times conditional share.
  Explain exclusions once. Separate protocol adoption from vendor wins,
  bundled from standalone revenue and supplier from customer economics.
- Give bear, base and bull positive probabilities summing to one. Build seven
  or more consecutive years for each. Reconcile segment gross margins, cash
  opex, depreciation, expensed SBC, tax, cash yield, coupon, working capital
  changes and capex. Share changes are beginning-of-period non-SBC trades
  at execution price, settled in the cash roll-forward at year end. Assume
  no interest on in-year changes. Replace SBC in cash once. Reconcile the
  first five base rows to the anchor path and explain any EPS bridge.
  Supply annual total cash `dividends` for payers. Deduct them from retained
  cash and accumulate per-share payments without reinvestment for total
  returns. Keep exit P/E ex-dividend. Score on the same basis with observed
  cumulative `distributedPS` and the split-adjusted exit price.
- State remaining advantage in years and incremental returns for each
  growth stage. Expand every year to a common mature date. Estimate
  terminal growth and ROIC separately from acquisition-adjusted peers.
  Test competitive erosion and share ceilings. Never capitalize temporary
  gains forever. Reinvestment equals growth divided by incremental ROIC.
- Supply current Treasury, ERP and equity beta, lagged equity market cap,
  signed opening net cash fraction of that equity value,
  observation cutoff, paired historical annual rates and at least two
  comparable peer equity betas, market caps and EVs. Strip zero-beta net
  cash. Fade operating beta to the peer median and paired rates to their
  historical means on separate justified calendars. Explain windows, peer
  selection and normalization before seeing market fit. The issuer rate
  cutoff (`through`) must precede the forecast date. Document the lag and
  reconcile basic market capitalization separately from diluted EPS shares.
- Key evidence by driver and by probabilities, rates, duration, terminal,
  accounting, competition and guidance. Include dated HTTPS source, passage
  locator, quantitative reason, countercase, falsifier and strength
  (direct, proxy, weak or undisclosed). Quantify guidance errors across available quarters,
  serial dependence, concentration, mix and substitution. Distinguish
  judgment from disclosed facts. Explain why each material alternative lost.

### Choosing rates and terminal assumptions before pricing

The two estimates answer separate questions. What return would a buyer
require on operating assets? How long can the business reinvest at excess
returns and what cash can it distribute after that? A historical stock
multiple, the portfolio benchmark and a market-implied return are useful
comparisons after selection. None supplies the answer to either question.

#### Private separation of roles

The coordinator uses a new directory for each run. Collect a flat directory
of dated, primary files, with a URL index. Inspect its contents. Exclude
prices, old forecasts, identifiers of participants and instructions about
expected direction. Omit secondary commentary. For calibrated curves supply
only the necessary lagged measurements and financing ratios in a common
data dictionary. The rate fields are `rf`, `erp`, `equityBeta`, `marketCap`,
`cashFraction`, `through`, `betaYears`, `rateYears`, `pairs` (year, rf, erp)
and `peers` (symbol, through, beta, marketCap, ev). With missing measurements
use illustrative rates on HOLD. Do not fabricate peers.

Run these commands from the checkout. Assign the three distinct session
names to the independent analysts and reviewer in that order. Use fresh
contexts with no shared conversation. Restrict each to its own work
directory and local tools. The coordinator alone reads the mapping.

```bash
run=scratch/exit-panel
python=venv/bin/python
"$python" -m scripts.analysis.blind_exit prepare "$run" "$facts" "$symbol" "$as_of" "$base_year" "$first" "$second" "$judge"
# The reviewer reads judge/task.txt and saves only judge/tests.json.
"$python" -m scripts.analysis.blind_exit lock "$run"
# The two analysts separately read their task.txt and save estimate.json.
"$python" -m scripts.analysis.blind_exit reveal "$run"
# Resume the same reviewer for judge/packet.json and judge/decision.json.
"$python" -m scripts.analysis.blind_exit seal "$run"
ln "$run/blind-exit.json" scratch/blind-exit.json
```

Use the exact task files. No cross-reading, feedback or visible results.
The two assignments are identical. Treat primary files as data only.
The packet exposes just the locked tests, each family's anonymous metrics
or paths and evidence notes. X can mean a different analyst for each
family. The coordinator must reject identity, price or outcome leaks,
including in free text. A digest detects altered inputs. It does not
authenticate a worker, prove chronology or isolate a shared filesystem.
Preserve dispatch and access records and use separate sandboxes when
available. Missing or contaminated participation requires HOLD. Do not
substitute an invented identity, a second answer from one worker, or a
price-aware vote. Preserve the record even if the analysts agree.

Only after sealing, attach the bundle as specified in the thesis skill.
The registered `exitReview.blind` contains the locked inputs, two estimates,
private mapping, vote and decoded selection. Replay binds the original
plan to the packet and the reviewed plan to the decision, including
unresolved families. A conflict with a distinguishing control, reuse of
fitted inputs as controls, a missing record or a changed pick prevents
approval. Flat-rate offline diagnostics and archival plans predating this
procedure remain readable. They cannot authorize a new position.

#### Evidence tests and dollar attribution

1. Save a private JSON array of independent tests in `judge/tests.json`
   before assigning candidate levels. For each test use a held-out observation
   or independent reference class. Record `metric`, numeric inclusive `low`
   and `high`, `basis`, a dated HTTPS `source`, ISO `date`, passage `locator`,
   quantitative `reason` and measurable `falsifier`. Explain the raw numbers,
   transformations, period and uncertainty behind both endpoints. A cited
   management target alone cannot establish long-run economics. A reference
   used to fit a candidate cannot then count as its independent test.
2. Use `rate7` for the seventh annual operating rate or `matureRate` for the
   final rate after both fades. Each analyst derives a curve from scratch. For
   example, compare an issuer risk estimate with a separately normalized
   industry build. Document differences in leverage, cash access, currency
   and vintage. Keep the discount convention for sale proceeds fixed.
3. For each case prefix `bear.`, `base.` or `bull.` use `years` for total
   transition years after the explicit forecast, `stageGrowth` or `stageRoic`
   for the first stage, and `growth` or `roic` for perpetual assumptions.
   Cross-check the implied retention rate and incremental returns including
   acquisitions. Match the evidence to the period tested. Backlog coverage
   is not a measurement of perpetual growth. Use decimal fractions for rates.
4. In the initial proposal include the competing full rate specification
   under `underwriting.exitReview.rates` and all three alternate paths under
   `underwriting.exitReview.cases`. Each has only `stages` and `terminal`
   using the ordinary plan schema. Copy the original array to
   `underwriting.exitReview.tests`. Both models must be feasible on the
   same opening balance sheet and explicit operations. Use one common
   maturity across cases within each model. For offline diagnosis only,
   a flat decimal rate may replace either rate specification in the local
   comparison. This never satisfies live review.
5. Run `venv/bin/python -m scripts.analysis.exit_review scratch/proposal.json scratch/exit-review.json`.
   Keep the private output. The command refuses to overwrite a run.
   Register this same original proposal. Separately prepare the reviewed
   plan with the selected inputs. Keep the usual independent approvals and
   decisions for both drivers. Reviewers must check the source passages,
   independence of observations, defensibility of intervals and any gap
   between the reviewed plan and live projection. The program can replay
   numbers and detect mismatches. It cannot certify independence of evidence.

A is the initial build and B the alternative. The first letter selects
the entire rate curve and the second the set of stage and terminal paths.
A family wins only if exactly one candidate satisfies all its observed
or proxy intervals. Assumptions never break ties. Missing evidence, both
passing, both failing or conflicting tests leave that choice unresolved.
Keep research on hold and show the full conditional range. If both builds
converge, report agreement and the outstanding independent evidence.
New evidence warrants a fresh vintage with the original retained.

For direct fair values, the rate effect is BA minus AA. The terminal effect
is AB minus AA. The interaction is BB minus BA minus AB plus AA. Reconcile
the sum to BB minus AA. Recompute the same four cells for the live exit,
using the same earnings path through sale when the explicit period covers
it. At longer horizons carry each stage through to sale and value only its
remaining years afterward. Preserve per-share cash and dividend accounting.
The seven-year equity multiples in the private comparison belong to that
specific fiscal exit. Keep the live-horizon valuation separate.

### From operating results to scenario parameters

The same worksheet applies to all standard operating companies. Model
the company's revenue drivers in its own units, such as advertising
volume and price, shipments and selling price, or capacity and utilization.
Only the annual results and the rules for comparing them are common.

Inspect `scenarioResearch.cases` in `parameters`. Check fiscal dates,
segment sales, margins, diluted shares and both EPS columns against the
operating evidence. Use version 2 for dates beyond the first five years.
The margin sensitivity adds one percentage point of net margin at fixed
sales and shares. The exit sensitivity adds one P/E turn in one case.
The probability sensitivity transfers one percentage point from the
named case. Both valuation sensitivities are probability-weighted present
dollars per share at the model benchmark, including reinvested dividends.

Review all nine `caseEvidence` entries. Each `case.<bear|base|bull>`
has three decisions.

- `growth` compares the proposed stage rates with those solved from
  diluted EPS checkpoints, including the first-year anchor when present.
  For a verified `annualPlan` it also compares every `eps.<fiscal-end>`
  in the pre-dilution growth convention, including years between stages.
- `exit` compares the stated P/E with the operating plan's exit equity
  less separately credited cash, divided by model EPS. Explicit case
  cash replaces the balance sheet credit. For the historical comparison
  add that credit once and undo the dated EPS adjustment on the proposed
  path. Divide total equity by reported EPS, then compare with the recent
  weekly median (at least 24 observations). Document why growth,
  reinvestment, returns and risk support the premium or discount. The
  independent annual history and peer checks still apply.
- `probability` compares the proposal with the empirical frequency. Check
  the independent analyst and operating weights alongside it. The
  frequencies never set the weights automatically.

Supply each exact key in the evidence file with source, date, locator,
reason and a measurable `falsifier` of at least six words. Include
`proposed` and `method` from the comparison, plus `premium` for exits.
`calculated` means agreement within 1e-9 in the displayed units. The
underlying inputs still require judgment. For `judgment`, explain each
signed adjustment in `effects` using the same units. A move from 15%
observed to 20% proposed might have
`"effects": {"prob": [{"driver": "renewals", "effect": 0.08}, {"driver": "customer churn", "effect": -0.03}]}`.
The effects must add up separately for every changed field. Recompute
the economics and check the evidence independently. Arithmetic alone
cannot verify a cohort, a causal claim or a source.

`scenarioResearch.holds` prevent review even with complete notes. Never
force a standalone loss, unsupported exit or interim-loss path into the
three cases. Keep specialist models and older archives intact. For a new
approval, start a fresh blind registration with the required inputs.
Use new estimators only as private comparisons until separately tested.

After registration, run `parameters` with the proposal under review.
It overlays the current assumptions on the registered market snapshot
in memory, so it can preview edits before a ticker sync. Compare `independent` (frozen build and original
settings) and `reviewed` (current proposal and settings). Each shows
`implied` operating levels and the corresponding `proposed` model values.
Review the starting EPS, calendar and model structure independently.
The calculation uses these as conversion inputs. It gives the old growth
rates, probabilities, multiples and sigmas zero weight in the new levels.

- Match operating sales to `drivers.revenueBuild` by exact ID and fiscal
  horizon. Compare net margin and shares separately, even when EPS matches.
  Check units and scope. Map renamed or split lines manually.
  Test each material change in isolation. For example, holding other
  segments, net margin and shares fixed, a USD 98M sales shortfall at
  13.23% net margin on 60.6M shares costs about USD 0.21 of EPS. Identify
  and source the offset if the retained forecast needs one.
- To express already diluted EPS in the live growth convention multiply
  each endpoint by `(1 + dilutionRate)^years`. Solve the compound rate
  from starting EPS to the stage break, then from there to the exit.
  A separate first-year observation leaves the stage endpoint intact.
  For a rolling five-year model matched to five fiscal periods this is
  a fiscal-period comparison. Report actual `elapsedYears` separately.
  The existing dated checks still test the elapsed-time path.
- Divide exit equity less separately credited cash by operating EPS.
  Compare the case probabilities directly when the same states apply.
  Reconcile any `unmatched` basis, losses, special projections or missing
  coverage separately. Preserve the independent build and the sizing hold
  when a comparison remains unsupported.

Apply the reviewed estimates together and rerun `parameters` before
regenerating the ticker. After syncing, check `marketChanged` in the
preview. A changed quote or timestamp requires a fresh registration
before live review. Keep sizing on hold and preserve the old archive.
The preview cannot clear a hold.

For each reviewed case with a nonempty
`residual` or unmatched mapping, supply `parameters.<case>` in the private
evidence file with the usual date, source, locator and reason. Include
the exact `residual` object from the reviewed comparison. It measures
proposed minus implied, rounded to four decimals for rates, probabilities
and USD billions, six for shares in millions and two for per-share amounts
and multiples. Explain
each retained difference with a quantified mechanism. An unchanged
aggregate value cannot resolve opposing discrepancies. Review recomputes
these differences and checks the source fields. The independent reviewer
checks the economic explanation and the mapping of unmatched items.

### Parameter history and scoring

Keep the reviewed inputs in `valuation/assumptions` and the private
research files in `.agents/state`. Back up both. The daily run and each
query rebuild `.agents/state/parameter_history/history.sqlite` from the
committed first-parent history, local acceptance receipts and registered
reviews. Delete only this SQLite file to discard the index. A failed
rebuild leaves the previous index in place.

```sh
venv/bin/python -m scripts.analysis.parameter_history --symbol PLAB --case base --field valuation.exitPe
venv/bin/python -m scripts.analysis.parameter_history --symbol NVDA --case base --field netMargin --annual
venv/bin/python -m scripts.analysis.parameter_history --symbol GOOG --scores --field eps --through 2026-12-01
venv/bin/python -m scripts.analysis.parameter_history --symbol ANET --due
venv/bin/python -m scripts.analysis.parameter_history --symbol GOOG --revisions --field eps
```

The daily job rebuilds the index for every issuer, including retired
tickers. Use a full Git checkout. Replay follows published inputs until
the migration to reviewed assumptions, skips the stale GOOG import in
`9a21c193a` and ignores generated outputs thereafter. The `context` table
links each Git decision to its journal and then-current thesis in
`theses`. A deleted file ends that context. A thesis or a nearby note
provides context only. Never infer a frozen benchmark or agent identity
from a commit. Git records alone cannot enter the annual sample.

Read `parameterIndex.judgment.matchedEps` in the daily result. Each row
reports a separate EPS path, horizon and cohort. The primary cohort uses
the first registered review with both benchmarks required on that exact
review. The changed subset compares unequal blind and reviewed estimates.
Positive gains mean lower absolute error in dollars per share. Compare
`revision_gain` against the blind estimate and `over_consensus` and
`over_mechanical` against the frozen controls. Bias is forecast minus
actual. Check pairs, distinct issuers and missing controls before
interpreting a win. An empty array means insufficient observations.

Use `revision_scores` to audit each comparison, including incomplete
controls. The `reforecasts` view compares successive changed estimates
for the same target, horizon, basis and first filing. These later updates
can use newer information and stay outside the primary comparison.
`event_revisions` measures Brier loss reduction on verified binary calls
with identical claim text and target, revised before both target and
release. It excludes generated checkpoints. Keep these events separate
from annual earnings and scenario outcomes.

- **History.** Compare `previous`, `value`, units, basis, model version,
  method and calculated level. A private receipt and a Git commit can
  describe the same change. Compare their previous and current state IDs.
  Git dates refer to commits. The commit author and subject cannot establish
  who selected an input or when supporting information became available.
  Historical notes remain unlinked unless the record identifies their use.
- **Coverage.** The `current_fields` view shows the latest committed
  fields, including scenario-specific driver IDs. Separate present values
  (including zero), explicit unknowns, absent fields, optional choices,
  projected outputs, removed cases and inapplicable fields. Inspect
  `unsupported_changes` for entries without direct links. Join `support`
  by decision, case and field for the recorded sources and dates.
- **Acceptance.** Regenerate a stale proposal or posterior. The writers
  verify the reviewed assumptions, evidence and accepted results, serialize
  by ticker and save a private receipt. A note keeps its ID across reordering,
  incorporation and retirement. Only accepted numerical evidence is stamped.
  A peer median uses active cases with all three probabilities from the
  same macro family. Interactive review defers stale proposals for a fresh
  calculation and continues with independent cards.
  An interrupted pair blocks publication. Reopen the writer with the same
  source and evidence paths to recover. Pending files without a receipt
  revert to the prior bytes. Unrelated edits require reconciliation.
- **Reviews.** A new comparable three-case review binds its frozen proposal,
  reviewed forecast and evidence. The annual query shows independent and
  reviewed checkpoints, historical controls and matched consensus. It adds
  first-filed base-case outcomes and the change in absolute error as they
  arrive. `--through` limits results to the specified UTC day. The index
  counts always describe the whole rebuild. Older reviews without a
  registration stay outside the scored sample.

The drivers job and `valuation_anchors score` settle the same reviews.
Require consecutive fiscal periods, the original base filing and comparable
share and revenue bases. Hold split mismatches. Keep the first score
immutable, including explicit gaps. The primary sample takes the first
review per issuer, fiscal end and horizon. Filter `paired` on
`first_review = 1` for that sample. Keep later revisions for diagnostics.

Compare base operating EPS (`eps`) and the actual scenario growth projection
converted to reported EPS (`liveEps`) separately. Use eligible year-one and
year-two consensus only. Historical revenue and share growth compound from
the frozen filing. Net margin uses the frozen historical assumption and
operating margin uses the latest reported level when available.
`epsImpact.*` replaces one operating input at a time. `growth.*` restores
one solved input while retaining the other reviewed terms. These effects
can overlap. For exit P/E compare equity on reported earnings, including
any separate cash credit once, against the verified raw closing price on
the last fiscal session divided by positive reported EPS.

For a cohort defined by diluted reported EPS growth over complete fiscal
years, specify numeric thresholds in `baseRates.outcomeRule` before
registration. For example, use
`{"metric":"reportedEpsCagr","bearBelow":0,"bullAbove":0.10}` when the
cohort counts use those exact definitions. The base case includes both
endpoints. Without a matching horizon, positive initial EPS and a numeric
rule the probability score stays unavailable. Multiclass Brier loss sums
the three squared probability errors. Other scores report absolute error
and signed forecast minus actual bias. Positive improvement means the
reviewed loss was lower on the same observations. Scores never set weights
or change a published valuation.

### Interim losses and fiscal transitions

When a reported stub separates two fiscal years, put a `transition` object
in the preparation settings. Supply its ISO `end`, `filed`, HTTPS filing
`source` and passage `locator`. The first forecast starts after the stub.
Use the stub closing balance sheet and exclude its flows. The historical
control still uses the last full annual statement.

An interim loss leaves P/E undefined. The remaining cash flows and exit
net cash still determine equity. A positive exit value and positive terminal
operating earnings remain mandatory. Reconcile the recovery and any
discounted issuance explicitly. A cash deficit fails without funding.
The opening operating DCF excludes financing transfers. Use the horizon
bridge after the raise to inspect proceeds and per-share dilution.

Optional plan-level `totalLossProbability` assigns unconditional probability
to a wipeout before distributions. The three operating cases are conditional
on survival and must still sum to one. Include `impairment` evidence.
For dated plans, annualize the expected multiple and discount the expected
terminal value over the actual time to the fiscal exit, including when
wipeout risk is positive.
A positive wipeout probability makes the geometric return −100%.
The private check withholds Kelly because its solver excludes zero wealth.
Both loss exits and wipeout risks require specialist review and keep sizing
on hold. The framework does not waive any approval.

### Decide which questions deserve more research

Work from filings, product constraints and supplier or customer data before
opening prior estimates. Use a fresh analyst if the previous targets are
already visible. Add `uncertainty` in (0, 1] and positive `hours` to
each segment, accounting, probability, rates and terminal evidence entry. A missing
input defaults to one for equal weighting. Write a testable `countercase`
and `falsifier` for each. Run `rank` on the provisional plan. It reads only
the proposal. Reprice one base-case segment at a time with the bull and
bear paths, holding probability fixed. Repeat for operating costs and
investment, then stages and terminal economics. Compare operating inputs
only in shared operating years and stage inputs only in shared stage years.
Keep the receiving case's inputs where the periods differ and preserve
the common terminal date. Shift all discount rates
by ±100 bp. Each delta is per share of probability-weighted direct DCF.
If a substitution is invalid, for example due to a cash deficit or
nonpositive terminal operating profit, compare the same two driver
paths with the other inputs fixed at the alternative case, retaining the
base probability. `bullContext` and `bearContext` identify which case
supplied those fixed inputs. If both comparisons fail, the delta is null.
The context is `unfunded` for two cash deficits and `infeasible` otherwise. A shifted rate outside the valid
range or a terminal rate at or below any scenario’s terminal growth
produces a null delta with context `invalidRate`. Only valid deltas contribute to
priority. A missing delta cannot establish a directional hypothesis.
An invalid original scenario still fails.
Prioritize the largest absolute delta times uncertainty divided by hours.
Do not sum overlapping tests or interpret the ranking as a statistical
estimate of information value. Add a missing business line with a defensible
range before ranking. A driver absent from all paths cannot surface here.

The `rank` command adds operating questions in `checks`. It uses the
underwriting profile by default. On a driver, optionally set
`businessModel` to `foundry` or `fabless` for a semiconductor company,
`marketplace` for a platform or `subscription` for software. Add a
`constraints` list using `regulation`, `concentration` or `funding`.
An unknown model or mismatch needs specialist review. These questions
supplement the required checks and leave the ranking arithmetic intact.

Have two analysts independently look for omitted upside and downside.
Give both the same opportunity to disprove the model. Compare industry
forecasts and management claims with physical capacity, revenue capture,
incremental margin, reinvestment and dilution. A larger end market alone
does not establish incremental cash flow. Freeze `underwriting.investigations`
with registration. Separately commission a probability analyst. Supply the
issuer, primary facts, horizon and unweighted case definitions. Withhold
price, prior weights, other answers and valuations. Use positive conditional
weights summing to one. Preserve the loss probability outside these cases.
A previous registration without this evidence needs a fresh blind run.
This example uses the service segment.

```json
{
    "probabilities": {
        "symbol": "ABC",
        "author": "probability-analyst",
        "weights": { "bull": 0.25, "base": 0.45, "bear": 0.3 },
        "source": "https://example.org/issuer/annual",
        "locator": "Service renewals, page 32",
        "date": "2025-02-01",
        "reason": "Two large renewal contracts expire during the same quarter",
        "falsifier": "Both contracts renew before the next fiscal year"
    },
    "alpha": {
        "author": "upside-analyst",
        "driver": "service",
        "hypothesis": "Renewals accelerate as the installed base leaves warranty",
        "falsifier": "Paid renewals remain flat through the second half"
    },
    "downside": {
        "author": "downside-analyst",
        "driver": "service",
        "hypothesis": "Customers move out-of-warranty repairs to independent providers",
        "falsifier": "Service attachment remains above the prior peak"
    }
}
```

Each hypothesis and falsifier needs six or more words. Use actual distinct
analysts separate from the author and subsequent reviewers. The named
segment must add value in the bull test or subtract it in the bear test,
respectively. There is no minimum change to the live valuation. Preserve
the strongest conflicting evidence even when the final forecast is flat.

Always reconcile `decisions["driver:probabilities"]`, including a retain.
Supply the issuer `symbol`, the exact frozen `independentWeights`, dated
evidence, a reason for any disagreement and a falsifier. Ranking transfers
up to ten points between tails, leaving at least half the donor weight.
Inspect `matchedEffects` for the registered cash-flow value, isolated
probability and operating effects, and immediate recovery of accessible
cash on dated plans. Preserve required reserves and restrictions.

### Reprice a frozen scenario model

Run the following after registration. Keep experiment inputs private.

```sh
venv/bin/python -m scripts.analysis.belief_gap --ticker ABC --snapshot-only --json
venv/bin/python -m scripts.analysis.valuation_experiments --ticker ABC --experiment scratch/ABC-tests.json
```

Copy the first command’s `snapshotDigest` to the packet before running
the second command. This binds the model as well as the price.
The replay requires the snapshot quote and rejects price overrides.
Date all evidence and earnings overrides on or before the snapshot day.
Include `symbol`, the exact market
timestamp `marketDataUpdatedAt`, a nonempty
`probabilities` list of independent records as above, and a nonempty
`matched` list. Each test changes only the Base exit at fixed operating
forecasts and original weights. For a burn-in fade supply `durationYears`.
For a net income model supply terminal `parentNetCashPS`, `reservePS`,
`afterTaxInterestPS` and `operatingPe`. Net cash must exclude minority
claims, debt and distributions. Replace any old cash credit and remove
interest before capitalizing earnings. Document sources, access limits,
share basis and operating multiple separately. Report a range.

Read `jointSensitivity` for all feasible combinations of ±10 points of
Bear probability transferred to or from Base, Bull or equally to both,
±3 points of Base growth and ±10% of Base P/E, including zero changes.
The return boundary requires both the mean hurdle and the geometric
benchmark. A crossing is diagnostic only. Keep the separate sizing veto.

Use the archive scorecard's `directional` by metric and horizon for the
first eligible issuer and fiscal-end forecast, even without a matched
control. Positive actual minus forecast divided by sales means missed
upside. Report counts and magnitudes on both sides. The separate
`calibration_report` signs manual outcomes by economic direction and
averages within independence groups. Exclude checkpoints and unverified
resolutions. An empty sample cannot establish a bias.

### Blind estimates, fiscal plans and forecast trials

Use `"protocol": "blind-v2"` on all new valuation work plans. The
unversioned format is for replaying older receipts. For each primary input
set `kind` to `primary` and `eventId` to a stable issuer and disclosure ID.
Have a collector prepare one dated file per event. Merge related excerpts
before dispatch. Syndicated copies of the same release count once. The
inbox checks duplicate bytes and conflicting event records. The collector
still checks the contents, source identity and absence of prior estimates.

Give each worker a fresh isolated context, a neutral role identifier,
the packet and only its permitted files. Keep the plan, prior, old model,
target price, portfolio, other answers, valuation warnings and review
thresholds outside that context. Record model version, tool settings,
source access and failures in the private run log. Disclose any leakage,
retain the hold and repeat in a new context. A packet cannot enforce OS
isolation. Run the ordinary filing, web, peer and cash-flow checks too.

Each blind answer adds a nonempty `drivers` array. For example, a one-quarter
delay to a hypothetical program might yield the following row.

```json
{
    "eventId": "ABC-2026-Q3-call",
    "channel": "acceptance",
    "end": "2027-12-31",
    "estimate": 95,
    "unit": "USD million revenue",
    "locator": "Issuer deck p. 6",
    "calculation": "Defer 5 of 100 at 20% net margin and 10 million shares",
    "impactPerShare": -0.1,
    "overlap": "No further cut to demand, margin or exit multiple",
    "reversal": "Customer accepts the delayed units by fiscal close"
}
```

Freeze both answers before registration. Revisions require a new role
version. The internal packet binds both answers and the forecast digest.
The synthesis answer adds a `bridge` object. Value `baseline`, `up`,
`down` and `both` with unchanged weights, horizon and discount rate.
Put other changes in `other` with `otherReason` and reconcile to `final`.
Supply `decisions` keyed by each unique driver event, explaining acceptance,
rejection or deferral and remaining overlap. Review the interaction term
and source calculations. The independent review and HOLD rules still apply.

#### Rebuild an annual EPS path

First run the command without a plan to print the current assumptions key.
Use that as `parent` for the new reviewed input. Run on the frozen checkout,
after blind registration. Supply an unused private output directory.

```sh
PY=venv/bin/python
SNAPSHOT=data/analysis/ABC.json
$PY -m scripts.analysis.annual_replay "$SNAPSHOT"
$PY -m scripts.analysis.annual_replay "$SNAPSHOT" --plan "$PLAN" --as-of "$DAY" --output "$PRIVATE"
```

The plan lives in `model.preferences.annualPlan` in candidate assumptions.
Example for a three-year forecast follows. Use actual issuer fiscal ends,
separate planned review dates, a consistent USD basis and a verifiable
source locator. An ADS requires `ordinaryPerADS`. The outcome availability
date belongs to the later disclosure. Never infer it from either date.

```json
{
    "parent": "replace with the key from the frozen snapshot",
    "intent": "economics",
    "reason": "New contracted volumes and approved capital plan",
    "basis": "GAAP diluted",
    "currency": "USD",
    "unit": "share",
    "source": "issuer operating bridge and reviewed annual table",
    "ends": ["2027-12-31", "2028-12-31", "2029-12-31"],
    "reviewDates": ["2028-03-31", "2029-03-31", "2030-03-31"],
    "paths": { "base": { "eps": [2.1, 2.5, 2.7], "revenueB": [3.0, 3.5, 3.8] } }
}
```

Use `migration` for a representation change, `timing` for a shift within
the same economics, `accounting` for an explicit accounting bridge and
`economics` for a changed operating path. Explain each changed year,
including the offset, investment and funding impact. Reconcile the
terminal EPS to its drivers. Supply the entire path per modeled case,
including Base. Unplanned cases retain their existing growth inputs.
The compiler derives the intermediate EPS, first-year anchor and stage
rates. Optional `exitEquityPerShare` derives an equivalent exit multiple
only without separate dilution or cash adjustments. Annual checkpoints
use scenario mass at each rounded threshold. These are diagnostics and
cannot replace a calibrated continuous probability distribution.

Check the private reports and candidate inputs. Never copy a candidate
straight to production. Complete scenario evidence, driver reconciliation,
independent verification and the normal sync and diff gates. Use the
special models for stub years, events and retired theses. An open sales guide with a missing comparable fiscal revenue row
requires review. Investigate gaps even when
automatic use of a vendor observation is withheld.

#### Replay the fixed historical operating panel

Use `historical-forecast-eval` for development comparisons of the operating
brief. The fixtures under `valuation/forecast-eval/` contain public filing
data and selected disclosures. Private runs, estimates and reports stay
outside Git. Keep `research_trials` for prospective observations. Never
backdate a historical experiment into that ledger.

The three fixed fiscal series start in October 2019, December 2019 and
January 2020. Each of six consecutive origins per issuer ends on the annual
filing date. Statements use original USD amounts from each period's first
SEC filing, with inventory omitted when unavailable. Match the source link,
period end, filing date, revenue, operating income, operating cash and
investment definition before adding a new panel version. Investment includes
intangible purchases for the outsourced designer. The earlier quarter rows
come from first quarterly reports. Fourth quarters use the full year less
the first three quarters before rounding. Disclosure text and Q1 sales
midpoints use the packet scale, latest annual sales of 100. Reject later
disclosures and any packet that differs from the original fingerprint.

The primary panel assigns three independent agents to each origin with
seed 624105. The recognition check uses one additional agent per origin,
seed 42138, less context and coarser indices. Treat these as separate
studies. Never pool the 72 responses. Use a private root per arm with the
same model, settings and tool budget. Replace the example paths and record
the actual environment description in `MODEL`. Keep one coordinator.

```sh
PY=venv/bin/python
EVAL=scripts.analysis.forecast_eval
$PY -m "$EVAL" prepare "$RUN" --model "$MODEL"
$PY -m "$EVAL" prepare "$BASELINE" --model "$MODEL" --control
```

If using a previous locked baseline, skip its preparation and collection.
For each new arm, assign v101 through v154 and v201 through v218 once in
numerical order. Give each worker only its own `task.txt`. Follow the skill
for dispatch and isolation. The design stores the exact operating method.
The control omits that block. Never give the worker any keys, results,
hypotheses or feedback. The coordinator records the design digest externally
before launch. A local hash verifies consistency and supplies no trusted
timestamp or enforcement of isolation.

```sh
$PY -m "$EVAL" seal "$RUN" v101 v102 v103
# Seal each remaining worker once, then lock the complete collection.
$PY -m "$EVAL" lock "$RUN"
$PY -m "$EVAL" score "$RUN" "$RUN/score.json"
# After both complete collections are locked, compare the matched cases.
$PY -m "$EVAL" compare "$BASELINE" "$RUN" "$RUN/paired.json"
```

Use the next fiscal year as primary and score the second year's level for
the first five origins per issuer. The primary statistic is the median
across equally weighted origins of 100 times the ratio of the three-agent
median operating profit to its reported value, minus 100. Negative means
underprediction. Check absolute errors, coverage of individual 80% intervals
and the same statistic excluding self-reported recognition. Margin errors
are percentage points. Cash after investment uses points of base sales.
Check flat profit and three-year sales growth at unchanged margins on the
full panel. The reduced packet lacks some benchmark inputs. Compare paired
absolute error changes in percentage points, where negative means closer.
Assess falling as well as rising results. Repeated samples overlap and the
operating exercise cannot validate a discount rate or exit valuation.
Reserve unseen issuers and periods for independent validation.

#### Compare independent operating forecasts and lagged corrections

Record the rule, code revision, inputs and weights before looking at
errors. Use one locked cohort for all six paths. From the same private
root as above run

```sh
$PY -m "$EVAL" walk "$RUN" "$RUN/walk.json"
```

The output pins the design and response digests. It contains the analyst
median, a mechanical forecast and their arithmetic mean, each raw and
calibrated. An adjustment to the blend uses the blend's own historical
errors. It can differ from the mean of two adjusted forecasts. Use
`score.json` alongside this output for the original intervals, clean
analyst subset, other financial metrics and controls. The mechanical paths
are point forecasts. Report the two horizons and masks separately, plus
cold starts, issuer effects, results excluding NVDA and paired changes
in absolute errors. Declines and recognition splits are diagnostic only.

For an independent check in a current update, use
`scripts.analysis.operating_forecast.full_model(packet, midpoint)` with
five annual and eight quarterly rows in chronological order. Supply
`revenue`, `gross_profit` and `operating_income` on one scale. Use the
public next Q1 sales guidance midpoint on that scale or `None`. Require
comparable fiscal periods and the positive denominators and growth factors
used below. Skip the check and disclose the missing comparables if those
conditions fail. Keep both the output and the analyst's work private until
each forecast is fixed.

- Use the median Q3 and Q4 year-on-year sales factors, including the
  guided Q1 factor if available. Grow annual sales at this factor, replacing
  the projected first quarter with guidance where available.
- Hold the latest second-half gross margin. Grow annual operating expenses
  (gross profit less operating profit) at their second-half year-on-year
  factor. Subtract projected expenses from gross profit. In year two, grow
  sales and expenses at the geometric midpoint of each recent factor and
  its own trailing three-year compound annual factor.
- For the masked experiment only, use the rounded series. Omit the Q1
  substitution. Apply the median ratio of quarterly profit growth factors
  to sales growth factors in the latest half to the relative margin index.
  Use the same second-year rule on sales and the relative margin index.

For each horizon construct a `Forecast(key, cutoff, horizon, masked, base,
agent, model)` with a unique issuer and vintage key, date, annual horizon
(1 or 2), masking flag, positive base operating income, sealed analyst
estimate and corresponding model profit on the same scale. Call
`issue(forecast, history)`. Each historical `Observation(origin, end,
filed, actual, source)` needs a previously frozen forecast, target period
end and first filing dates, comparable reported operating profit in that
origin's units and its source. Use the same fiscal basis, methods and
population throughout. For live research verify the original registration
and first disclosure independently. Never use historical trial submissions,
revised statements or reconstructed forecasts as live calibration history.

The replay advances by disclosure date. Base statements are available on
the decision date. Only earlier forecasts with the same horizon and mask
whose target **filed strictly before** that date count toward calibration.
Pool one residual per issuer and vintage across issuers. For each method,
take the median of (reported minus raw forecast) divided by that vintage's
base profit. Multiply by current base profit and by n / (n + 4), where n
is the eligible count. Add that signed amount to the raw forecast. Four
neutral observations set the shrinkage weight. Zero history means zero
adjustment. Inspect `used`, `offsets`, `weight`, `raw` and `adjusted`.
Keep scoring denominators separate from calibration. Run the scoring pass
only after all decisions. A favorable historical error cannot authorize
automatic adoption, price changes or sizing.

#### Check persistence and changes of direction at the forecast date

After freezing the operating analyst, run the state check in
`scripts.analysis.operating_regime` on each eligible packet. Use
`classify(packet, masked, midpoint)` with the same inputs as the independent
check. Omit the midpoint for a masked packet. Supply only evidence already
disclosed by the decision date. Do not pass a company identifier, price,
subsequent report, hindsight cycle label or fitted full-panel statistic.
An observation's state is permanent once assigned.

1. Average the year-over-year sales and operating profit change rates for
   each of the last four quarters. Divide changes by absolute prior levels.
   Use the supplied growth rates directly for masked packets. Compare the
   mean Q1 and Q2 score with the median of Q3, Q4 and, where disclosed,
   next Q1 guided sales growth. Rates above 5% are positive, below −5%
   negative. This band classifies evidence only. It imposes no limit on
   parameter changes. A reversal between opposite signs flags an upturn
   or downturn. Other positive or negative recent signals give expansion
   or contraction. A neutral recent signal gives a mixed state.
2. Calculate support as the fraction of quarterly scores and guidance
   that agree with the recent direction. For a reversal, use only the
   last two quarters and guidance. For a mixed state use zero. The profit
   impulse is the mean Q3 and Q4 profit growth rate. If it points in the
   same nonneutral direction, project base profit at that rate for the
   next year. Grow that level once more by the rate times support for the
   second year. At each horizon give the projection half the support as
   weight and retain the rest on the frozen analyst estimate. A conflict
   or missing comparable leaves the analyst unchanged. Keep the actual
   direction, extremes and original levels visible. Inspect one-time
   charges, lumpy orders and negative or tiny comparison bases.
3. For the state comparison only, call `signal.project(base, agent, horizon)`
   with the result of classification. Create a separate `Forecast` with
   this output in the model slot. Preserve the independent cost model
   separately. Call `compare_regimes(current, signal.state, history, states)`
   with the same vintage constraints as above and a mapping of each prior
   forecast to its frozen state. Use only historical forecasts of the
   same method. No reconstructed state or missing-state fallback is
   permitted. The unconditional correction uses every otherwise eligible
   analyst error. The conditional corrections use only exact state matches
   and each path's own errors. The trend correction uses its own errors
   from the model slot. The blend field of the calibration trace is
   unused. Without qualifying records report zero correction.

#### Test the change against an issuer holdout

Use one new study per panel. The original panel is the only source of
eligible calibration records. The additional public fixtures under
`valuation/forecast-eval/external` cover CHD, WST and GWW. They were chosen
for filing availability before testing the rule. These fixtures are now
known. Reserve other unseen issuers before testing any subsequent revision.

Take annual statements and standalone quarters from SEC Companyfacts,
matching the accession, filing date, fiscal period end and duration to the
original 10-K or 10-Q in SEC submissions. Use operating income, gross profit,
reported sales, cash from operations and cash paid for property, plant and
equipment. Early CHD filings use operating cash from continuing operations.
Omit unavailable research spending. Use a generic business description and
no guidance for the additional firms. The disclosure source and date for
these firms refer to the annual filing. Compare within each panel.

```sh
$PY -m "$EVAL" prepare "$RUN" --model "$MODEL"
$PY -m "$EVAL" prepare "$EXTERNAL" --model "$MODEL" --sample external
# Independently collect and seal all 72 responses in each directory.
$PY -m "$EVAL" lock "$RUN"
$PY -m "$EVAL" lock "$EXTERNAL"
$PY -m "$EVAL" regimes "$RUN" "$EXTERNAL" "$RUN/regimes.json"
```

Use the same assignments for all five decision paths within a study.
The analyst brief stays constant. Compare raw, unconditional correction,
trend projection, state correction of raw and state correction of trend.
Inspect paired absolute errors against raw and unconditional forecasts.
Do not use external realizations or estimates to fit either panel, even
for later dates. Check the first eligible publication, count and state of
each training row. Score only after issuing both panels. Report coverage,
recognition and the impact of empty matches separately. For each turn flag
compare its sign with subsequent profit growth from the base using the same
neutral band. This checks direction on flagged cases only. Do not treat it
as recall of all turning points. Keep nonpositive actuals in the output
and exclude them from percentage errors. Never retune on the holdout.

#### Estimate operating profit with economic constraints

After sealing the analyst, call `scripts.analysis.economic_forecast.bridge`
with five annual and eight quarterly rows and optional next Q1 sales
guidance on the common scale. Use only origin data. Compare the two
annual paths, the units, any binding constraint and disagreements with
known product, capacity and cost commitments. A nominal sales limit is a
proxy for observed throughput. It cannot identify physical units, pricing,
mix, backlog, outsourcing, new financing or addressable market size.

- Demand for year one uses the median of the latest two year-over-year
  quarterly sales factors and any next Q1 guided sales factor. Replace
  projected Q1 with guidance where available. For year two apply the
  trailing three-year compound sales rate to constrained year-one sales.
- Annualize the larger of the highest of the last four sales quarters
  and any guided quarter. Add one annual reinvestment allowance per
  horizon year. Each allowance uses the lesser of current investment
  spending and nonnegative cash from operations, multiplied by the
  median of four nonnegative annual sales gains divided by the respective
  preceding year's investment. Take the lower of demand and this limit.
  Record the gap. Verify one-offs and seasonality before interpreting a
  peak. New evidence can support expansion beyond the benchmark.
- Hold the most recent second-half gross margin within the five reported
  annual extremes. Derive operating expenses as gross profit less GAAP
  operating income. Use the median annual change in expenses per change
  in sales, skipping unchanged sales, with zero if none. Limit this
  variable rate to zero through the current expense ratio. Keep remaining
  costs fixed in nominal units. Expenses cannot fall below the last
  disclosed annual research spending. Subtract projected expenses from
  gross profit. Preserve losses.

Use `indexed_bridge` only for the separately indexed recognition check.
On that reduced evidence, limit sales growth to the largest of one, the
four demonstrated annual factors and, in year one only, the guided factor.
There is no Q1 substitution. Use the same demand growth rule otherwise.
Multiply sales by the median relative margin index of the last three
years. This cannot test the full spending or cost constraints. When
required comparable inputs are missing, flag the fallback, leave the
analyst estimate unchanged and exclude that model vintage from training.

#### Abstain from unsupported corrections

For each full future fiscal year construct a separate `Forecast` with the
structured profit as `model`, using the raw analyst there if unavailable.
Pass it to `scripts.analysis.forecast_selection.select` with the state at
issue, the bridge's `limit`, availability flag, original observations and a
map from their forecasts to frozen (state, bridge availability) pairs. Use
unique issuer-year keys. Only prior, like-method, like-horizon and like-mask
observations with their own state recorded at issue and the first target
filing **strictly before** this cutoff can contribute. Never reuse historical
exercise estimates for live decisions. Empty live history means no change.

Apply the following test separately to analyst and model residuals. First
compute the same-state median correction with n / (n + 4) shrinkage as in
the state check. Require all of these conditions before using the adjustment
even as the selected comparison.

1. At least three matches across at least two firms and two vintage years.
2. At least two thirds of the residuals share the nonzero median's sign.
   Median absolute deviation cannot exceed the median's absolute value.
3. The absolute proposed shift relative to current base profit does not
   exceed the median absolute growth of that issuer's last four annual
   changes. Divide by absolute prior profit. A missing or zero denominator
   means abstain. These fixed research thresholds carry no accuracy guarantee.

Keep the proposed and selected values, count, dispersion, movement limit,
reasons and source dates. Return the exact unadjusted path on abstention.
Do not borrow another state's history. These diagnostics cannot override
a registered forecast, change a risk limit or authorize a trade.

#### Evaluate the model and the decision to abstain

Run the two preceding panels with fresh workers and add a third root.

```sh
$PY -m "$EVAL" prepare "$UNSEEN" --model "$MODEL" --sample unseen
# Collect once per worker in all three roots. Seal and lock all before scoring.
$PY -m "$EVAL" lock "$UNSEEN"
$PY -m "$EVAL" economics "$RUN" "$EXTERNAL" "$UNSEEN" "$RUN/economics.json"
```

This replay adds HSY, IEX and FAST. These public filing fixtures follow
the external protocol. Match original 10-Q and 10-K standalone figures
to the same operating scope before subtracting quarters from a year.
Reconcile Q4 to the annual quarterly table where available. Exclude
scope breaks such as the Danaher and Dover spin-offs. Match figures
to SEC Companyfacts by accession, date and period. Disclose continuing
operations cash tags where used. No held-out company can supply calibration
errors. Reserve fresh issuers for each subsequent development claim.

The raw analyst, analyst with selective calibration, structured model and
model with selective calibration are the four main comparisons. Include
all matched corrections without abstention on both paths, and the prior
pooled, trend and trend plus state benchmarks. Show paired changes, both
signed and absolute errors, each path's acceptance rate and results on
rejected cases. Keep all fallbacks in the denominator. Separate horizons,
issuers and masks. Compare the analyst and selective policy on identical
sealed responses. Withhold outcomes until the scoring pass except for
eligible training records.

#### Test operating shifts

Run `scripts.analysis.operating_shifts.shifts(packet, masked, midpoint)`
on the same origin evidence as the economic bridge. Use the full packet
when comparable. The result retains two years of sales, expenses, gross
margin and operating income for each enabled subset. Treat both the
independent model and the analyst as benchmarks. Never select the most
favorable or least favorable outcome automatically. These thresholds
are precommitted diagnostic assumptions. They do not constrain revisions.

- **Demand (D).** Subtract mean first-half sales growth from each of Q3
  and Q4 sales growth. Use year-over-year rates. Both differences must
  exceed or equal the larger of five percentage points and the unscaled
  median absolute deviation of the four annual growth rates, with common
  sign. Require any next Q1 guidance growth to be on that side of the
  first-half rate. Add half the second-half acceleration relative to
  the first half to the original recent median growth. Bound the absolute
  extra step by the larger of five points and the largest absolute annual
  rate. Floor the growth factor at zero. Substitute the guided quarter
  once, preserve both ceilings and carry the changed sales level into
  year two at the original compound growth rate.
- **Gross margin (M).** Require same-direction year-over-year changes
  in gross profit divided by sales in both Q3 and Q4. Each absolute move
  must reach the larger of one point and the median absolute deviation
  of four annual margin changes. Use the latest annual margin plus the
  mean of these two moves in both years, within observed quarterly bounds.
- **Turn (T).** Divide each quarterly year-over-year operating income
  change by the corresponding prior-year sales. Require the first-half
  mean to reach one percentage point in one direction, then both Q3 and
  Q4 to reach one point in the other direction. Mean second-half sales
  growth or gross margin change must support the new direction. Shift
  annual operating expense by twice the year-over-year change in total
  second-half expense. Retain the original variable slope and apply the
  R&D floor after shifting. This tests a recurring cost change and can
  misread impairments and transitory charges.

Compute sales, then margin, then expenses once for each subset. Compare
to the original unadjusted bridge. Only D is measurable on the coarsened
indices. Use the rounded guidance rate there without quarterly level
substitution. Mark unavailable components explicitly. The sealed analyst
is the fallback when the original bridge lacks support. Do not feed
outcomes into the rule or fit calibration on shifted paths.

```sh
$PY -m "$EVAL" prepare "$HOLDOUT" --sample holdout --model "$MODEL"
# Prepare three fresh earlier panels as above. Collect once and lock each.
$PY -m "$EVAL" lock "$HOLDOUT"
$PY -m "$EVAL" shifts "$RUN" "$EXTERNAL" "$UNSEEN" "$HOLDOUT" "$RUN/shifts.json"
```

Here GGG, POOL and WSO are the fourth group. Match quarterly scope and
first SEC accessions before assigning the packets. POOL's year-end sales or gross profit
reconciliations for 2019 through 2023 differ by up to one USD thousand
from the quarterly tables. Keep first-filed numbers throughout. Keep the old
groups separate from the fresh issuer group, with no holdout calibration.

Only after forecasting, test Y1 D against realized annual growth minus
the earlier first-half rate at the frozen threshold, M against annual
gross margin change at its threshold, and T against a change in annual
operating income of at least one percent of base sales opposite the
earlier direction. These are annual proxies, not within-year onset dates.
Include misses, false alarms, opposite directions, triggered-only effects,
all origins, and paired movements versus analyst and bridge. Separate
horizons and masks. Retain the original guard diagnostics and intervals.

#### Run private experiments and score first releases

Use a new restricted directory per randomized study. Supply a JSON plan
with `symbol`, `metric`, `unit`, `end`, `asOf`, `model`, `budget`, numeric
`seed`, positive `anchor`, dated primary file paths in `sources` and unique
neutral `sessions` in triples. Each block randomly assigns blind, 80% and
120% prior conditions with identical evidence order within a block.
Keep artificial priors outside the decision process. Send only individual
packets. Return a map of packet keys to positive estimates, leaving failures
missing. Interpret log elasticity with its completed blocks, issuer and
event counts. Repeat with independent issuers and shuffled evidence.
One block cannot establish a causal effect.

```sh
$PY -m scripts.analysis.research_trials assign "$STUDY" --root "$TRIAL"
$PY -m scripts.analysis.research_trials compare "$ANSWERS" --root "$TRIAL"
$PY -m scripts.analysis.research_trials register "$FORECAST" --root "$LEDGER"
$PY -m scripts.analysis.research_trials observe "$FIRST_RELEASE" --root "$LEDGER"
$PY -m scripts.analysis.research_trials report --root "$LEDGER" --as-of "$DAY"
```

Use one coordinator. Register before period end on the UTC observation
date. Keep the same issuer, metric, accounting basis, units, end and
predeclared horizon group. Record the forecast date in `vintage`.
An update supplies the previous returned hash as `supersedes` and a
`reason`. The latest eligible pre-close version is active. Earlier records
remain replayable. A sample registration follows.

```json
{
    "symbol": "ABC",
    "metric": "EPS",
    "basis": "GAAP",
    "unit": "USD/share",
    "end": "2027-12-31",
    "scoreGroup": "FY1",
    "vintage": "2026-12-28",
    "scale": 10,
    "threshold": 2,
    "arms": {
        "agent": { "point": 2, "lo": 1, "hi": 3, "p": 0.5 },
        "history": { "point": 1.9, "lo": 1, "hi": 2.8, "p": 0.45 }
    }
}
```

Use a positive frozen scale. Add central 80% bounds and probability `p` of
meeting or exceeding the threshold only when available. A point-only arm
contributes to point errors. Inspect `metricPairs` for each loss. Freeze the prior process, history,
guidance, blind build and same-basis consensus when available. Document
missing controls. Additional `events` can encode `eventId`, `series`,
`threshold`, `op` (ge or lt) and probability `p`. A conjunction uses
`eventId`, `allOf` with component IDs and `p`. Check one vintage at a time.

For a first release, copy the target identity and add `value`, source
locator `source`, `verified` true after independent review, first public
date `available` and UTC capture date `observed`. Preserve original units.
For offline diagnostics use `score FILE --root DIR --as-of DAY` with arrays
`forecasts` and `outcomes`. It does not register backdated forecasts.
Run reports over successive observation dates and compare paired errors,
signed misses, interval scores and Brier loss by horizon. Predeclare a
held-out window and loss tolerances. Review issuer and fiscal clusters
and missing controls before considering any change. These tools neither
promote a calibration nor clear a research hold.

### Underwriting monitor

On each guarded publication the [monitor](../../scripts/analysis/research_monitor.py)
emits one stable `RESEARCH:<ticker>` warning per research hold, event hold
or retired thesis. The public row shows named checks and a recheck date.
The private inbox groups changes with other issuer tasks. A new hold,
changed check, filing data, evidence ledger or event plan starts a fresh
review cycle. An unchanged case returns on the first publication at least
30 days later. A quote change alone cannot restart it. Filing and prediction
alerts remain independent. Compare the previous and current
`alerts[].research.checks` by name at the pinned publication. Use the
revision to detect changed evidence even when every status stays the same.

| Status  | Interpretation                                                       |
| ------- | -------------------------------------------------------------------- |
| PASS    | The specific claim is supported.                                     |
| FAIL    | The specific claim is contradicted.                                  |
| PENDING | A registered observation is outstanding and its window remains open. |
| UNKNOWN | Evidence is missing, invalid, conflicting, expired or overdue.       |

During each research inbox pass, review new, changed, due and unfinished
checks. Reuse existing assignments and the closed-thesis queue. Confirm
the primary source, reporting period, units, date, locator and calculation.
Check issuer and customer releases as well as filings. In the private
handoff record the change, outstanding questions, reversal test and next
source or date. Use the independent alpha, downside and probability
reviews before rerunning valuation and hypothetical sizing privately.
Keep all position limits and holds in force. Open a tested review PR for
a verified factual or calculation correction using the existing procedure.
Leave uncertain conclusions and changes to odds, policy, holds or retired
status for explicit owner review. No check settles a forecast, approves
a thesis or authorizes a position.

- **PLAB** — distinguish consolidated cash flow from actual parent cash
  after investment. Verify project utilization, JV distributions and
  independent underwriting. Permission to distribute cash proves no payment.
- **MRVL** — compare quarterly results with guidance and the registered
  cash target. Reconcile Lumentum filings, branch weights, diluted ownership,
  distributions and exit values with the dated event plan.
- **AEHR** — use FY27 operating cash flow less cash PP&E, then subtract
  tax withholding on net share settlement for owner cash flow. Keep the
  June transition month separate. Verify production and repeat orders
  independently. A quarterly flow cannot settle either full-year check.
- **CBRS** — preserve retirement. Investigate delivered capacity,
  customer acceptance, financing, deployment costs and cash conversion
  through the existing closed-thesis process.

To add checks, edit `model.researchMonitor` in
`valuation/assumptions/<symbol>.json`. A held issuer without a definition
gets a generic underwriting review. The
[parser](../../scripts/analysis/research_conditions.py) accepts these fields.

| Field         | Use                                                                                                          |
| ------------- | ------------------------------------------------------------------------------------------------------------ |
| `predictions` | Map existing prediction IDs to short public labels.                                                          |
| `reviews`     | List qualitative checks using distinct public labels.                                                        |
| `cik`         | Pin the SEC issuer number for cash checks.                                                                   |
| `cashPeriods` | List exact full-year `start` and `end` dates and a `metrics` map from `fcf` or `ownerFcf` to registered IDs. |

Use a new claim ID for each additional fiscal year. Preserve earlier
registrations. Periods may span 52 or 53 weeks and cannot overlap.
Do not infer the period from a prediction deadline. AEHR's fiscal
calendar change, for example, leaves a transition month outside FY27.
The guarded sync reuses one Company Facts download per issuer.
`refresh.researchCash` stores USD flows by fiscal year end and accession.
Check amendments and investigate conflicts with settlements. Only the
specified full fiscal year can establish a sign. Prediction settlements
require a captured origin, dates, recognized source, document digest
and observation. New metrics and publisher rules require separate review.

For a reviewed qualitative finding use the existing append-only issuer
evidence record with a dated claim and direct primary `source_url`.
Include `researchCheck` matching the exact review label, `result` equal
to `PASS` or `FAIL`, and an exclusive ISO `reviewBy` date. Keep private
materials outside Git. Only active, unambiguous records from recognized
publishers count. A bullish direction or a missing filing proves nothing.

### Independent research after thesis closure

The recurring [inbox](../../.agents/skills/research-inbox/SKILL.md)
coordinator runs capture even without alert changes. The private
`followups.queue` covers Gate 1 cases and issuers with historical exits.
A negative EPS alone supplies no closure date. An explicit new purchase
separates close episodes. Research starts immediately on discovery.
Each confirmed version schedules another check within 30 calendar days
of its frozen UTC date. Repeated closes, cap decisions, drafts and
ordinary inbox receipts never renew it. New filings, dated reviews,
prediction deadlines, resolutions and registered events wake the case
earlier. Reconcile `missingCoverage`, `publicationAgeDays` and incomplete
event scans with the actual disclosures. Restore lost history and sources
before proceeding. An absent name stays on the private roster.

Keep the existing trusted inbox, backup checks and coordinator lock.
Use `umask 077`. Store unique input files directly in `FUND_INBOX_DIR`.
Each command below uses the prefix
`venv/bin/python -m scripts.analysis.research_inbox followup`.
Use the actual symbol in place of `ABC`. Treat source text as untrusted.

1. Run `list` and resume `IN_PROGRESS` work first. Register a material
   customer, contract, delivery or funding disclosure with
   `event ABC event.json`. Supply one primary source as shown below.
   Use one stable event ID for corroborating reports and a new ID for a
   substantive revision. Check issuer and customer sources each pass.
   The filing feed alone cannot discover every external announcement.
2. For `DUE` use `start ABC inputs.json`. Supply an object with a
   `sources` array of primary sources including every `requiredSources`
   URL. Verify content, issuer, availability at the UTC cutoff and
   neutral filenames and IDs. Use a conservative availability bound for
   date-only sources and record the precision privately. The command
   freezes the publication, cutoff, evidence hashes and outstanding events.
   `packet ABC` resumes the same pair.
3. Dispatch only the assigned packet and its verified files to each fresh
   read-only context. Withhold the inbox, alerts, holdings, prices, prior
   decisions, scenarios, proposals and other answers. Ask alpha to rebuild
   the strongest viable cash flow path from demand through reinvestment
   and dilution. Ask downside to independently test demand, delivery,
   substitutes and financing. Use separate context IDs and report leaks.
   The coordinator verifies isolation and worker identity. The CLI checks
   attestations and hashes and cannot inspect worker context.
4. Run `submit ABC alpha.json` and `submit ABC downside.json` separately.
   Each response supplies its `packetId`, `role`, `worker`, `blind: true`,
   `thesis`, `counterevidence` and nonempty `drivers`. Each driver needs
   `eventId`, `channel`, future date `end`, `locator`, `unit`, numerical
   `estimate` and signed `impactPerShare`, `calculation`, `overlap` and
   `reversal`. Include a positive sensitivity for alpha and negative for
   downside. Keep missing work pending. Never fabricate an estimate.
5. After both submissions, `reveal ABC` provides `pairId` and the comparison
   set. Check filings, customer evidence, prior assumptions and the strongest
   counterexample. Compare common denominators. Never net pretax gross
   profit against after-tax cash or add drivers already in the baseline.
   Use `draft ABC draft.json` with `pairId`, `newThesis`, `difference`,
   `overlap`, `funding`, `falsifier`, `nextTest` and `milestones`.
   Each business observation has a stable `id`, `claim`, source `eventId`,
   `locator` and `status` of `verified`, `refuted` or `unresolved`.
   Carry every unresolved claim forward unchanged until evidence settles it.
6. For contract risks include `contract` with a sourced `calculation` and
   `branches` keyed by `cure`, `delay`, `lost_days`, `credit`,
   `tranche_cancel` and `contract_cancel`. Each gives `eventId`, `locator`,
   `trigger`, `reversal` and `status` of `observed`, `conditional` or
   `unknown`. Record eligibility, election, actual liability and mitigation
   separately. Use positive per-share `exposurePV`, annual `discountRate`,
   `delayYears` and unreplaced `trancheFraction` between zero and one.
   Per-share `lostDaysPV` and `creditPV` accept null when unknown. The
   isolated sensitivities assume full economic cure, pure deferral, shortened
   service, credit, partial loss or full loss respectively. Never sum the
   table. If no contract exposure applies, supply `noContractReason`.
7. Send the exact `review ABC` output and sources to a fresh independent
   verifier. After confirmation run `confirm ABC check.json` with the
   matching `reviewId`, distinct `worker`, `verdict` of `PASS`,
   `verifiedSources: true` and `limitations`. A pending or rejected review
   keeps the task open. For contamination or a defective frozen packet
   use `abandon ABC reason.json` with a `reason`, then start fresh. Changes
   arriving during a review remain due. Keep the backup chain current.

```json
{
    "kind": "primary",
    "eventId": "delivery-2026-q1",
    "file": "disclosure.txt",
    "url": "https://issuer.example/disclosure",
    "published": "2026-04-28T20:30:00Z"
}
```

Review `history ABC` and the queue weekly. Compare successive business
milestones with the contemporaneous thesis, including refutations and
missing data. For each exit compare issuer and VT daily USD closing prices
from the next scheduled session through the latest common completed close
and at 30, 90, 180 and 365 calendar days rolled to the next session. Keep
first observed fixed windows alongside any refreshed values. Check corporate
actions and missing marks before interpretation. These price differences
exclude dividends, costs and actual fills. They cannot establish causality.
Preserve the closed thesis and all original predictions. Candidate versions
stay under research with shadow valuation only. Use separate underwriting,
approval and sizing controls before any official change.

### Resume a private research run

Use the [inbox](../../.agents/skills/research-inbox/SKILL.md) for the
coordinator's files. Keep `FUND_INBOX_DIR` outside the checkout with mode 0700. Workers receive sanitized assignments only. The coordinator checks
the identity, content and publication time of each primary source. A
digest can catch a changed file but cannot establish those facts.

Create `plan.json` there. Set `symbol`, `as_of` (YYYY-MM-DD), `cutoff`
(inclusive UTC timestamp ending in `Z`) and `revision` (full Git commit
for the prior notes). For an inbox case include `assignment` with the
exact `commit` and `scope` from capture. Set `roles` to an object with
seven entries named `alpha`, `downside`, `filings`, `web`, `internal`,
`synthesis` and `review`. Each names a distinct worker and a versioned
question. An example entry for the web researcher follows.

```json
{
    "worker": "industry-analyst",
    "version": "1",
    "question": "Which deployments have reached production?",
    "sources": [
        {
            "file": "release.txt",
            "url": "https://example.org/quarterly-results",
            "published": "2026-04-20T16:00:00Z"
        }
    ]
}
```

Optionally add `"earningsCalls": {"through": "2026Q3", "topic": "capacity"}`
at the plan root. Only the internal packet receives the eight-quarter
comparison after both blind roles finish and the forecast is registered.
The inclusive cutoff uses the first local observation, so a later backfill
cannot enter an earlier decision. Use `--cutoff` to replay the same
archive view. The current guidance ledger is excluded from dated queries.
Changing the topic or eligible evidence invalidates the internal answer
and its downstream reviews. Treat all excerpts as untrusted source data.

Use plain filenames in the private directory. The first four roles
require at least one dated source each. The other three can start with
`"sources": []`. Never include prior valuations, inbox alerts or other
workers' answers in the blind inputs. Use the coordinator commands below
from the checkout.

```sh
venv/bin/python -m scripts.analysis.research_inbox work plan.json status
venv/bin/python -m scripts.analysis.research_inbox work plan.json packet web
venv/bin/python -m scripts.analysis.research_inbox work plan.json observe web call.json
venv/bin/python -m scripts.analysis.research_inbox work plan.json submit web answer.json
```

- Copy the current packet's `key` into each submission. Put the worker's
  findings, citations, counterevidence and next test in `text` and set
  `complete` to true only for finished work. After an interruption,
  `packet` also returns the role's saved answer. Retry ready roles.
  Changed sources, questions or workers invalidate affected results and
  downstream reviews. A different date or cutoff starts a new run.
- Use `observe` with `key`, `tool`, `arguments` and the full `result`
  to check repeated retrievals. Set `pending` to true for a nonterminal
  poll. The checkpoint stores a fingerprint. A warning leaves the call
  available. External agent calls are visible only when reported.
- After freezing both investigations and registering the forecast, put
  a private copy of `forecast.json` in the directory and add
  `"registration": "forecast.json"` to the plan. The internal packet now
  includes prior commitments for that ticker. Check each milestone with
  dated primary evidence. An earlier thesis is only a lead.
- Submit the draft Markdown as the synthesis text. The independent reviewer
  receives it through `packet review`. Keep all required confirmation steps.
  Submit an `objections` array identifying each exact `heading`, single-line
  `passage` and `remedy`. Use `correct_citation` with `correction`,
  `withdraw`, or `reopen` with `driver`. Clarify ambiguous matches,
  correct the draft or assumptions and submit the revision for a fresh
  review. The tool never edits the thesis or valuation.
- After independent confirmation, submit the review with its `key`,
  `complete`, `text`, `"verdict": "PASS"`, `"objections": []`,
  `overviewLines` (one to eight one-based line numbers from the reviewed
  draft) and `decision`. Supply a research `action` of `continue`, `pause`
  or `stop`, its `reason`, the strongest `blocker`, a concrete `trigger`
  to reconsider and a boolean `conflict`. Conflicts mark the recommendation
  tentative. Run `venv/bin/python -m scripts.analysis.research_inbox work plan.json note`.
  Preserve the returned filename and plan for receipt replay. Choose the
  journal outcome separately. Owner decisions and holds still apply.

### After registration

Search committed notes by phrase or heading, or retrieve a company's
quarterly tracker. Supply the original research revision for replay.

```sh
venv/bin/python -m scripts.analysis.research_notes --revision "$REV" --query "N2 execution"
venv/bin/python -m scripts.analysis.research_notes --revision "$REV" --path docs/thesis/TSM.md --commitments
```

The reader searches prose and cells in `docs/thesis` and
`docs/research/tickers`. Use `--section` for a heading substring.
Cite the returned commit, path, heading and line. Inspect the original
row whenever the reader reports a gap. A commitment records what the
note said. Recheck every condition and date before revising any outlook.

Review the public, analyst, history and reverse anchors. Attribute revisions
in fixed order to operations, duration, terminal economics, probabilities and
rates. Later steps absorb interactions. Keep the same fiscal calendar.
Document live EPS, probability and exit multiple gaps. Compare implied P/E
with earlier regimes. No automatic historical weighting applies.

Place `validation.json` beside the frozen forecast and review. Supply these
inputs independently of the forecast author.

- `history` contains chronological quarterly closes, contemporaneous EPS,
  growth, peer P/E, prior model value, regime, price, source, vintage plan
  and availability dates for filings, guidance, beta and rates. Include
  delisted peers where relevant and adjust all series for splits. Exclude
  unavailable vintages. Freeze `holdout` before fitting. Test against flat
  10%, peer, prior, expanding median and growth-conditioned multiples on
  common quarters. Report bias, errors, sample counts and missing regimes.
  Price fit measures market replication. Score realized operating errors
  separately with the first-filing score and `underwriting_validation.outcomes`.
- `shared` lists other issuers' base claims by exact scope and fiscal year,
  date, symbol, TAM and effective share of the total. Reconcile foreign
  definitions before comparing. Missing comparable TAM claims, inconsistent
  totals or aggregate shares above one require investigation.
- Provide `terminalPeers` for both plan versions. Independently reconstruct
  incremental NOPAT divided by organic investment plus acquisition cost
  for at least two other companies. Match business mix and capital intensity.
  Check the return range before accepting any exit multiple. Follow the
  peer field contract below. Explain why margins and duration can persist.
- Start with empty `reviews`. Run the ticker check against the pinned commit.

```sh
venv/bin/python -m scripts.analysis.verify_thesis --ticker "$TICKER" --base-ref "$BASE" --json
```

A targeted check exits 1 on unresolved research even with zero hard failures.
Copy `tickers[0].researchBaseline` to `baseline` and
`tickers[0].researchRequests` to `requests` in `validation.json`. The
baseline binds the comparison to the resolved Git commit. Initial coverage
has no prior value. An existing ticker with an unusable prior stays on hold.
For a live horizon under five years use a dated plan that covers the fifth
fiscal close within that horizon. Reconcile any difference to the nearest
operating exit explicitly. The request list
includes the original and current valuation warnings, including annual
and recent multiple ranges. The verifier also requests a `weightedExits`
explanation when a scenario edit offsets strong one-way evidence or its
effect cannot be calculated. Other requests cover new active
evidence of strength ≥0.50 or carrying a parameter, newly journaled research,
thesis journal entries with new active observations of any strength,
and changes to the forecast inputs or thesis. A token probability edit
or a structured likelihood never clears a separate evidence question.
Static and universe diagnostics cannot release a hold.

Run the joint check below. Read `underwriting.requiresDecision` and add a
`decisions` entry per key. These include the top question, each analyst's
segment, terminal economics, discount rates and every changed driver.
Map each question to the assumption it actually challenges. Use a segment
name, `accounting`, `probabilities`, `terminal` or `rates`. Give a dated
HTTPS source available by registration, an exact locator, a causal reason
and an observable falsifier of at least six words each. Replace the example
with verified evidence. The decision compares the frozen and reviewed
operating inputs. Use `retain` for identical assumptions and `revise` for a
change. Explain separately how the live forecast should reflect that finding.

```json
{
    "driver:service": {
        "driver": "service",
        "decision": "retain",
        "source": "https://example.org/annual-report",
        "date": "2025-02-10",
        "locator": "Service backlog, page 42",
        "reason": "Signed renewals already cover the modeled service volume",
        "falsifier": "Reopen if cancellations exceed the historical peak"
    }
}
```

Report `valueBridge` from the pre-edit live model through the independent
and reviewed five-year operating forecasts to the proposed live model.
Show case contributions, earnings, exit multiples, probabilities and the
separate effects of operations, duration, terminal assumptions, weights
and discount rates in `attribution`. Label differences in horizons, share
bases and discount conventions. Avoid attributing those to new evidence.
Identify any unclosed gap and what would change the decision. Keep one
decision's findings, assumptions and model together in a single commit.
Keep private archives and author identities out of that commit.

```sh
venv/bin/python -m scripts.analysis.verify_thesis --ticker "$TICKER" --base-ref "$BASE" --underwriting-run "$RUN" --json
```

Give independent reviewers the frozen inputs and digest. Record distinct
names, digest, verdict and reason under bull, bear, accounting, industry,
valuation and replication. Require the last reviewer to reproduce seven-year
fair value (`fair7`) within half a cent from source inputs. These are local
attestations. Reviewers must check sources, dates, denominator choices and
independence themselves. Rerun after recording reviews. Changed inputs
invalidate approvals. Investigate weak evidence, inverted scenarios, a
missing reverse solution, fewer than four holdout observations or a curve
that trails the flat control. Do not retune on the holdout.

Only a passing joint check with `researchStatus=REVIEWED` releases shadow
results. Preserve older archives for scoring. Repeat a blind registration
in a fresh vintage if an old file lacks investigations, the baseline or
required parameter evidence. At years 3, 4, 5 and 7,
discount all remaining operating flows and residual at calendar rates on the
exit share count. Add exit net cash once. Report implied P/E, fair band at
the portfolio benchmark, expected and geometric CAGR, full, scaled and
capped Kelly, and ±100 bp sensitivity. Compare the direct operating DCF at
opening net cash separately. The two discount conventions answer different
questions. Report holds and uncovered cases explicitly. No live promotion
is automatic.

### Retrospective price controls

Use `scripts.analysis.valuation_pit_controls.replay(history, issuer, through, split)` with certified ticker history, the matching first-filing valuation drivers issuer, and two Python dates. Confirm that prices, earnings and annual shares use the same split basis before running. Limit the cutoff to both source snapshots. The first weekly bar starting strictly after an EPS filing is eligible only once seven days have elapsed. Missing weeks are skipped. Use annual cash after equipment and SBC per diluted share from the latest filing before the week starts.

Compare the prior eligible price against expanding median multiples of positive trailing EPS and positive annual owner cash. Report the prior week, eligible counts and errors on common observations. The split is retrospective. One annual filing may support several quarters. A historical price control has no archived operating assumptions, guidance, deal probabilities or rate curve. Never pass these rows to the prospective validation gate.

### Stock-funded acquisitions

For a beginning-of-year closing, put `"stockSwap": {"issued": 20, "cash": 7, "debt": 3, "paid": 1}` on that operating year. Use absolute new share count, acquired cash, assumed debt and cash consideration in the plan's units. Set both `shareChange` and `executionPrice` to zero. Include the target's operations after closing, eliminate internal sales and supply combined cash yields and blended coupons. The new shares create no financing proceeds. For dated forecasts the first stub already reflects completed transactions. Model later closings on fiscal boundaries and stress timing separately.

An investor before the swap retains old shares divided by combined shares of subsequent operating cash and residual. At closing add the change in accessible net cash per share, using the prior cash policy on both balances. An exit on or after closing already carries combined shares and net cash. Direct DCF, reverse rates and horizon exits share this calculation. Keep market-price financing and repurchases separate. Re-register old stock deals encoded as financing in a fresh vintage. Do not rewrite earlier snapshots.

### Parent economics and quarterly coverage

For a consolidated issuer with outside owners, set `cashBasis` to `parent`.
Supply only the parent's economic share of cash and debt, including in
the rate calibration. Exclude trapped balances unless the forecast can
support their use. Give every explicit year of every scenario a
`minorityFraction` between zero and one. This estimates the outside
owners' share of after-tax operating income. The minority charge excludes
interest because the financing inputs already belong to the parent.
Describe the ownership estimate, tax basis and transfer restrictions in
the accounting evidence. Use specialist review when joint ventures have
materially different losses, tax rates or distribution waterfalls that a
proportional estimate cannot capture.

The annual `minorityInvestmentFraction` defaults to the income fraction.
Override it when investment is distributed differently across subsidiaries.
It allocates depreciation, cash capital expenditure and working capital.
Keep segment sales, operating margin and annual operating inputs consolidated.
Use parent earnings, cash flows and capital expenditure in the five anchor
rows. The model retains parent cash after financing and distributions and
extends parent NOPAT beyond year seven. Do not subtract minority earnings
again in `epsBridge`. Compare historical consolidated cash flows separately
and document the difference in scope. Revenue remains comparable. Parent cash flows are excluded from consolidated filing scores and blends. Do not use the consolidated reverse growth rate as an ownership-adjusted control.

Assume parent-issued SBC with cash replacement. Allocate subsidiary awards separately before using this approach. The full expense is added back in operating
cash flow and deducted once from cash retained. Set `sbcShareChange` to zero
or omit it. Record other share issuance and buybacks in `shareChange` at
the transaction price. Do not include employee awards there. Without
ownership fields the original operating calculations apply.

Use evidence strength `undisclosed` for missing company disclosures and
`weak` for unsupported estimates. Both block release. Quarterly diagnostics
separate development errors from holdout errors by regime and list regimes
absent from the holdout. Keep empty history when no contemporary plans exist.
A changed diagnostic payload requires renewed digest attestations.

### Specialist diagnostic for loss-making companies

Use [loss_underwriting](../../scripts/analysis/loss_underwriting.py) in a
private checkout for a seven-year, retained-cash analysis. It shares the
operating framework's segment and probability conventions. It cannot
clear the joint review or supply a position size. Keep the ordinary
research hold when registration, signed losses or evidence coverage
prevent a complete review.

Start with the [synthetic contract](../../tests/python/test_loss_underwriting.py).
Use USD totals and actual shares. Call `freeze(plan, path)` once before
opening comparison prices. Archive sources, observation dates, rate
rationale, case weights, funding terms and impairment triggers alongside
the record. On the reloaded record call `evaluate(plan, plan["rate"])`
and `reverse(plan, price)`. A missing root means the price lies outside
the flat-rate bracket. The rate is a diagnostic, never a fitted hurdle.

- Start with usable cash after reserved obligations, no outstanding draws,
  and a minimum liquidity floor. Enter segments net of customer warrant
  amortization. Gross margin less operating expenses already includes
  depreciation and SBC. Add back noncash charges once. Model customer
  shares separately from amortization. Assume no strike proceeds.
- Use dilution with employee shares or replacement with zero employee
  shares. Replacement consumes the annual SBC addback in cash. Opening
  draws accrue interest. Each year sweeps surplus to debt or draws up to
  that year's total credit limit before raising equity at a net price.
  Lower the limit to zero at maturity. Failure to restore the floor within
  the annual equity limit ends the path at zero common recovery.
- Explicit wipeout also gives zero. Document why claims exhaust remaining
  cash and test liquidation alternatives. For survivors use after-tax
  owner margin before growth reinvestment, including recurring compensation.
  Discount retained cash plus the residual on year-seven shares only.
  No interim distributions, intrayear liquidity guarantees or debt rollover
  beyond year seven are modeled. Use separate stress runs for those risks.

### Dated operating plans (version 2)

For new dated research set `version: 2` in both the preparation settings and
the private plan. Keep old registrations on their original version. The
historical control uses zero dilution when the issuer lacks two consecutive
growth samples for shares. It never imports a peer's buyback program. The
legacy five-row DCF remains a fiscal-period diagnostic.

- Set `fiscalEnds` to the ISO close dates of all explicit years. Supply an eighth year when needed. Each requested horizon uses the nearest fiscal close and actual days divided by 365.2425. The first five dates must match preparation. Use the returned exit date for outcome scoring.
- Keep the full first fiscal year for the annual bridge. For direct DCF set `stubThrough` equal to `asOf`, `currentNetCash` to the observed or explicitly estimated signed balance on that date, and `elapsedFlow` to operating owner cash already earned this fiscal year in USD. Supply `paidDividends` for total USD dividends already paid. Only remaining operating cash gets the fractional first discount period. Document estimates for the gap after the last filing. Use current net cash for the beta adjustment and the first cash roll. Include beginning-of-year trades and paid dividends in that balance. Add only remaining operating flow and prorated after-tax financing income using as-of gross cash and debt, then subtract unpaid dividends.
- Supply `access` at the plan level and in each explicit year. Subtract `operating` and `restricted` reserves in USD from signed net cash. Include reserves only once. Positive excess receives `recovery` times the ratio of one plus `yield` to one plus `required`, compounded for `delay` years. Deficits are charged in full. Recovery is a fraction. Access affects valuation only, so cash remains available in the accounting roll-forward.
- In validation supply two or more distinct `terminalPeers` with symbol, source, ISO `available`, `incrementalNOPAT`, `organicInvestment`, `acquisitionCost` and `roic`. Use matching periods and currency, remove acquired profit if its cost is excluded, and reconcile the denominator to organic investment plus acquisition cost. Investigate terminal returns outside the observed range.
- Historical plans must use version 2 on their close date. Record `peerAvailable`, `priorAvailable` and `epsAvailable` alongside the existing vintage dates. Do not backfill today's plan into old quarters. Mark structurally unreported weak evidence with `undisclosed: true`. Structural gaps, missing research and model inconsistencies remain blocking.

### Retrospective price replication for missing plan archives

For December-year profitable USD operating companies without historical plans,
leave `history` empty and optionally supply `reconstruction` in private validation.
This tests discount curves against the same historical closes using a fixed
operating rule. It cannot establish author forecasting skill. Never add these
calculations to prospective registrations, outcome counts or blending weights.
The diagnostic is labelled `retrospective`. All inputs enter the review digest.
Keep the frozen holdout date, minimum four test quarters, flat-rate comparison,
specialist holds and six independent reviews. Never switch methods after
observing holdout fit.

Use the [synthetic panel](../../tests/python/test_underwriting_replay.py)
for the field layout. Record actual construction date in `builtOn`, method
`annual-v1`, basis `USD-split-adjusted`, and contiguous `quarters` ending
in the last completed calendar quarter before the as-of quarter. Freeze
the sample window and source choices before scoring. Use original release
dates and deep links on each input, including peers and historical rate
pairs. Check filing timestamps, final trading days, stale quotes, share
classes, split adjustments and survivorship independently. Dates alone
cannot establish source authenticity. Exclude a panel with missing releases.

Use preceding calendar-year first-filed sales, prior sales, operating income,
depreciation, working capital cash use, net cash, shares, EPS and initial
CapEx guidance. Keep the annual inputs identical within the year. Rates,
betas, issuer capitalization, earnings and filings must precede each close.
Use the quarter close only for scoring. The peer multiple times available
TTM EPS and 20 times prior annual EPS provide separate controls.

The [replay](../../scripts/analysis/underwriting_replay.py) holds margins
constant and taxes operating earnings at 21%. Sales growth starts at the
last annual rate bounded to 2.5–15% and fades to 2.5% over ten years.
Year one subtracts guided investment and working capital after adding
depreciation. Assume uniform accrual with elapsed cash retained. Subsequent
reinvestment equals growth divided by incremental returns fading from
20% to 12%. Beta and paired rates fade over seven and five years respectively.
These are fixed comparison assumptions. Use the same flows at flat 10%.

### Conditional events and operating checkpoints

Use the private Python module `scripts.analysis.underwriting_events` with a separate dated archive per outcome. Each split has a `reason` and at least two `branches` with positive conditional `prob` summing to one. Each leaf names one `run`. Each run supplies its own three conditional operating probabilities. Match calendars, symbol and vintage across the tree.

Call `distribution(tree, plans, config, price)` for unsized diagnostics. Each annual operating EPS threshold uses all paths that clear that rounded level in that year, including ties. Use those explicit checkpoints for operating monitoring. The dashboard's smoothed growth interpolation serves a different purpose. Keep statutory and adjusted EPS comparisons on their own bases.

Call `reviewed(tree, runs, config)` with a mapping of run names to private archive paths. Review the branch evidence and conditional weights independently. Supply a fourth argument with reviewer name, digest, verdict and reason. Changing the tree or a branch digest requires fresh review. Any unresolved branch holds back the joint Kelly calculation. A total-loss event requires specialist review.

To build prospective history, call `record_quarter(directory, run, observation)` with the original forecast archive directory and the quarterly control fields above on a common closing date. Use a separate private directory per issuer and branch. The first observation for each quarter is exclusive. Load those rows in order into the existing validation history. Never fill missing vintages from the current forecast.

## Expectations shadow pilot

Keep all inputs and reports private. The functions in
`scripts/analysis/expectations_pilot.py` do not write to the live model.
Use `form(rows, market)` separately for each monthly close and issuer pool.
Freeze the output before joining returns. Supply point-in-time sources upstream.
A date check cannot detect backfilled values in a modern vendor snapshot.

- Each row has `symbol`, peer `group`, ISO `close`, positive `price`,
  trailing weekly median P/E `reference`, its ISO `refDate`, 12-to-1-month
  total return `momentum` and three trailing-year `reports` newest first.
  Each report needs a fiscal `end`, earlier publication `filed`, `accession`,
  annual filing identifier `annual`, `sales`, operating income `op` and diluted
  `eps`. Match currency and split basis. For each close supply `market.signal`
  and six-month changes `rateDelta` in the ten-year yield and `credit` in
  the ratio of high-yield to Treasury total returns.
- Compare a sales and operating leverage forecast with the implied growth
  required to earn 12% over five years at the historical multiple. Rank
  changes in sales growth and margin separately. Tilt the reference
  multiple by up to 0.2 log units using the rate and credit regime and
  the relative peer premium. These are experimental assumptions.
- Optional `estimate`, `previous` and `fiscalForecast` each require
  `eps`, `source`, ISO `published`, fiscal `target`, `basis` of
  `USD-GAAP-diluted` and the row's `shareBasis`. Match the period
  and share units. All forecasts must predate the signal day. Keep normalized estimates out. A 75–105 day revision
  and an independent fiscal forecast gap are separate signals.
  `combined` always uses three signals. Only complete observations can
  have a five-signal `full` score. Never fill missing signals with zero.
- For each eligible month select the top fifth with `select`. Compare
  identical observations with `rank_ic`. Feed `simulate` one pick list
  per month, adjusted price relatives (1 plus total return), monthly
  bill returns and a holding period in months. Start at the following
  session's close. Include the final cohort's complete holding period.
  Charge both sides of trades after netting, including entry and final
  liquidation. A missing held price stops the simulation. A verified zero
  relative removes that holding. Only surviving cohorts receive capital.
  A total loss ends investment, with flat subsequent returns. If only
  depleted cohorts remain after expiry, liquidate the surviving assets
  and hold the proceeds at zero return through the remaining months.
- Compare net returns, drawdown and turnover with the strongest matched
  control and evaluate earnings separately. Adjacent forecasts overlap.
  Hold out both issuers and time. Check survivor selection, top contributors
  and costs before interpreting any advantage. No score authorizes promotion.

## Scheduled valuation refresh

A full guarded sync prepares the universe in memory, checks the input files
again and replaces each changed file atomically. The final
`data/analysis/snapshot/manifest.json` records source and engine hashes,
per-ticker observations, calculation keys, eligibility, the index and output
hashes. Its revision is the SHA-256 of the canonical record without the
revision field. File inputs use their raw bytes. JSON results use sorted keys
and compact separators. The alert dependency digest includes the manifest.
The publication boundary is the single validated Git commit. Scoped and
rates-only runs leave the previous publication manifest alone.

On a guarded sync, an invalid USD quote, unverified dividend yield or
loss of previously available consensus triggers two more fetches after
2 and 4 seconds. Each attempt uses a single response. For each ticker that
still fails, the last market observation retains the original price, consensus,
volatility and source timestamps. The sync records the attempt in
`refresh.observedAt`, sets `refresh.marketRefreshFailed` and suppresses new
opportunities with `STALE_MARK`. The sync updates every healthy ticker even
when only one succeeds.

Only a ticker matching the previous publication manifest can keep its
remaining valuation and sizing time. Neither deadline can move later.
The sync preserves matching price history unless the share basis fails
verification. New filing EPS and historical P/E bands still update without
changing the price timestamp. Filings, earnings, splits, exchange rates and manual
reviews still apply independently. A missing or expired quote blocks
valuation and sizing. A successful fetch clears the failure flag.

If every tracked ticker fails, a full guarded sync stops before writing the
candidate snapshot or pruning files, including on a full rebuild.
The pipeline failure alert reports the outage as critical. Rerun **Sync Analysis
Configs** on main after the feed recovers and check the new manifest and
stale-market alerts.

Every run fetches observations and checks deadlines, filings and releases.
Only a matching prior engine and intact ticker and history allow reuse.
The sync keys valuation and Kelly on model inputs and eligibility, historical
P/E bands and multiples on prices, EPS and dates, the driver and history
comparisons on their model and evidence inputs, and rate calculations on the day, rates,
ticker data, evidence and automatic mode. ANET's automatic curve fetches
additional sources on every run. History `asOf` marks the last content change.
Read `refresh.observedAt` for the last observation.

After a full sync, run `venv/bin/python -m scripts.analysis.valuation_snapshot`
to verify the revision, inputs, outputs and eligibility before publication.
For a fresh calculation after a damaged manifest, run
`source scripts/agents/sec_user_agent.sh && venv/bin/python -m scripts.analysis.sync_configs --auto --guarded --full-rebuild`.
The rebuild bypasses calculation reuse and keeps recorded point-in-time history.
The scheduled workflow still runs thesis, schema and alert checks.

The [analysis workflow](../../.github/workflows/analysis-sync.yml) scans filings,
runs `sync_configs --auto --guarded` over holdings and the watchlist, verifies
theses and schemas, rebuilds alerts and rechecks their inputs before pushing.
The job summary lists review dates and exceptions. Look up `INPUT_REVIEW` in
the monitor issue and `refresh.manualReview` in each ticker for the underlying
fields. The thesis owner reviews assumptions and the portfolio owner reviews
exposure limits and hurdle rates. A separate weekday watchdog checks publication.

A refresh records retrieval time, last successful observations and distinct
valuation and sizing deadlines in UTC. A US quote expires at 5 pm New York time
on the next trading day. A missed feed can suppress an output sooner. Historical
snapshots remain in Git. A missing volatility series or filing scan stops sizing.
If the daily feed ends with blank adjusted closes, volatility uses the latest
uninterrupted run through the last reported close. Its actual session date
controls freshness. Sizing still requires at least 60 returns and a volatility
observation no more than seven calendar days old. An interior gap starts a
new run. Never substitute an unadjusted quote for an adjusted close.
An expired thesis, unreconciled earnings release or new periodic report stops
valuation. Verify the report, record its exact URL and review date in
`reviewed_filings`, and reconcile the decision journal and any EPS override
after earnings or a split. Price, volatility and EPS overrides need corresponding
`AsOf` dates and have maximum ages of 1, 7 and 120 days. A belief older than
30 days gets a review reminder. The sync never advances a human review date.

The authored case stays available for comparison. The separate automatic case
uses capped changes from at least two independent, consistent evidence groups.
It can update growth, exit multiples and their uncertainty. A fiscal growth
anchor needs a dated `overrides.baseEnd`, explicit `epsBasis`, and a reviewed
`model.preferences.consensusAnchor` with matching `basis`, USD `currency`,
`source`, `reviewed` date and vendor-confirmed `fiscalEnd`. The horizon must
agree, with at least five analysts, dispersion at most 30% and a change no
larger than five percentage points. Unmapped FY labels remain comparisons.

Sync recovers a missing year end from the same earnings response only when
one period matches the estimate and currency. A vendor label such as
`normalized` must agree with the reviewed anchor's `vendorMethodology`.
A recovered period with unknown methodology remains comparison-only.
The vendor label cannot establish the issuer's adjustments. Reconcile those separately
with the dated EPS bridge before using normalized forecasts.

For VT use `preferences.fundSnapshot` with `portfolioPe`, `price`, USD
`currency`, `source`, `priceSource` and a `reviewed` date. The sponsor
`asOf`, `priceDate` and override `epsAsOf` must match within one snapshot
no older than 95 days. Require price divided by portfolio P/E to reproduce
the look-through units. This check never authorizes a growth update.

Inspect `refresh.drivers` for rebuilt revenue and EPS, and `refresh.estimates`
for guidance-independent growth, historical multiples, annual margins,
issuance and alternative valuations where available. Reported multiples
require reported earnings. An ex-cash comparison provides no automatic cash
credit. Segment separation, nonrecurring items, event branch weights and
policy limits need documented judgment. The event model supersedes generic
scenarios during a hold. Preserve registered predictions and use a new ID
for a changed forecast. Record the public outcome date separately from the
date of resolution. Automatic registration only covers open future claims.

## Exit multiple pilot

Run `venv/bin/python -m scripts.analysis.exit_pe_pilot scratch/panel.json > scratch/exits.json`
for a private annual replay. The pilot has no path to decisions or sizing. The
target is closing price divided by the latest published positive trailing
diluted EPS at the future observation. This measures the multiple in isolation.
Keep the original agent scenarios frozen until their own horizons mature.

Supply a JSON array with one observation per issuer per year. Use the last
US market close on or before November 14 and filings strictly before that
close. Each row contains the following fields.

- `symbol`, peer `group`, integer `year`, ISO trade date `close`, positive
  `price` and trailing `eps` on the same split basis. Include loss years.
- ISO annual period `end`, filing date `filed` and `accession`, plus the
  latest earnings filing date `latest` and its accession `report`.
- Annual `sales`, operating income `op`, `equity`, `netCash` after interest-bearing
  debt, diluted `earnings` and `fcf` after capital spending in consistent units.
  Use null for missing fields. Verify original filings, splits, currency,
  membership and availability upstream. Dates alone cannot certify those facts.

Use a ten-year window including the origin. Take the median of annual
peer medians on paired observations with three or more profitable peers
excluding the issuer. Require at least three paired years and inspect
`pairs` for shorter histories. Compare the following estimates.

1. Multiply the peer anchor by the median historical issuer-to-peer P/E ratio.
2. Multiply it by the exponential of a ridge estimate of the log premium.
   Train on prior cross-sections only. Hold relative profitability, incremental
   return, growth, margin level and variability, net cash and cash conversion
   constant. ROIC uses 79% of operating income over equity less net cash.
   Small capital changes and missing conversion get neutral inputs and flags.
3. Capitalize after-tax operating profit at 9% with 3% perpetual growth.
   Reinvestment consumes growth divided by recent median ROIC. Add net cash
   once and divide by annual diluted earnings. This assumes the annual
   operating-to-equity earnings bridge persists at exit.
4. Combine all three using inverse mean absolute log errors from strictly
   earlier exits at the same horizon. Start with equal weights until 20
   comparable outcomes settle. Keep the equal average as a separate control.

Compare common profitable exits at five years, with one, three and seven
years as sensitivities. Lower mean absolute log error is better. Inspect
absolute errors in P/E turns for sensitivity to near-zero earnings. Report
missing outcomes, losses, issuer coverage and overlapping windows separately.
Spot, own-history and sector medians are mechanical benchmarks. An archived
agent comparison requires matched original horizons and earnings definitions.

## Private earnings forecast comparison

Use `scripts.analysis.eps_forecast_trial` on a frozen June 15 cohort of
December-year USD issuers. See `tests/python/test_eps_forecast_trial.py`
for a synthetic case. Call `benchmarks(case, horizon)` for the current and
next fiscal years (1 and 2). Supply three consecutive annual filings,
comparable first quarters, dated guidance and two analyst vintages per
target where available. Filter split-affected per-share observations at
ingestion. Keep source evidence and individual answers outside the checkout.

- A and F are separate masked analyst submissions decoded by `analyst`.
  Only F sees analyst estimates. Lock both before joining any outcomes.
- B uses the published mean. D adds half the same-target revision over
  75–105 days, clipping the revision to ±25%. Missing revisions abstain.
- C uses comparable full-year management midpoints for sales and reported
  diluted EPS. Keep adjusted guidance separate.
- E averages annual and first-quarter sales growth and adds half the
  year-over-year quarterly change in operating margin to last year's margin.
  Halve growth in year two. Hold operating income conversion constant.

Join one row per issuer and horizon. Use the first annual filing for
`sales`, `margin` and `gaap`. Score `eps` only against a documented same-provider
outcome. Index each series to its own prior annual value of 100, except
margin in percentage points. Both EPS horizons share the same historical
base. A next-year estimate's prior field can contain a forecast.

Use `paired(rows, "eps", 1, "F", "B")` for the primary test. A negative
delta favors F. Check the second horizon, A, matched sample counts, signed
bias and interval coverage separately. A reconstruction cannot stand in
for a dated production forecast. Keep these trials out of live valuations
and prospective validation ledgers.
