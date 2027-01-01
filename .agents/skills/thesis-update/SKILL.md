---
name: thesis-update
description: Research thesis changes against five historically weighted sales models, run private shadow reviews, and implement only investor-selected assumptions.
---

# Thesis Update Skill (/thesis-update)

## Route before reading the portfolio

Use `/thesis-update <TICKER> [filing ref, topic, or clip]`,
`/thesis-update <TICKER> gap` for FEP valuation/Kelly divergence or
`/thesis-update <TICKER> shadow` for a private comparison. Use local tools
and fresh contexts without external LLM APIs.

**Shadow is a separate, read-only route.** Follow
the private research instructions in `.agents/skills/thesis-update/references/shadow.md`
and stop after its handoff. This takes precedence over every instruction
below, including refresh, registration in shared systems, Anki, writing,
sync and PR steps. Keep the existing snapshot, positions and holds intact.
Never treat shadow as completed underwriting or approval to size.

**Ordinary and gap reviews** keep the full underwriting process below.
For supported issuers, freeze the five-model baseline inputs and run the separate demand and cost forecasts in the private
research instructions alongside the independent investigations. Complete
the required multiyear operating paths, blind exit work and private
registration **before** steps 2–4 expose the Street, controls, quote or
prior. Never substitute the one-year estimate or challenge for those
checks. Retain the evidence, freshness, two-sided review and sizing gates. If a control is
unavailable, explain why. For every material departure, report the matched
expectation, new public fact, sales and margin bridge, incremental earnings,
per-share value sensitivity, prior credit and dated falsifier. Report
“No identifiable informational advantage” when supported. Separate the
expected economic value, downside and hurdle entry. Trace each risk to
its treatment in cash flows, probabilities, rates or sizing to avoid
counting it twice. Preserve dissent and signed differences in both directions.

**Investor decision before adoption.** Propose levels privately first.
The investor chooses which assumptions to adopt. Without explicit
authorization for the specific levels, end at the proposal, including in
gap and zero-base mode. All later instructions to change tracked files,
register in shared systems, sync, ship or clear a hold apply only within
the authorized scope and after the applicable checks. Neither the agent,
a reviewer, the Street nor a mechanical rule can authorize those changes.

Design context: `docs/fermat-pascal-kelly-system.md`,
`docs/research/compounding-research-engine.md`,
`docs/research/fep-belief-update-design.md`.

Closing a thesis keeps the issuer under independent review. Preserve the
first close, predictions and evidence when reaffirming a decision. Check
**Independent research after thesis closure** in
`docs/operations/valuation-research.md` at the next verified inbox capture.
Keep each replacement case private until separately underwritten.
Distinguish failure of the original milestone, lost cash flows and the
evidence needed for a new business thesis.

## Choose levels before comparing changes

For **every** update, including a single clip, quarterly follow-up or gap
review, identify the operating assumptions the material could overturn.
Trace each claim to a dated source, units, scenario and period. For each
affected driver, estimate the level you would use if the old value were
missing. Carry it through revenue, costs, reinvestment, diluted EPS and
exit value. Freeze the estimates, range, base rates and falsifiers before
opening the prior. Give a fresh analyst just the source material if needed.

Use the best-supported reviewed levels in the model in one revision, in
either direction. There is **no 5% cap or minimum**. A large change needs
the same evidence as a small one. Never average toward the old number,
phase in a change to avoid a warning or make a token edit to show activity.
Weak, duplicate or already modeled evidence can warrant zero.
Show where the old build already includes it or what evidence refutes it.

A research hold blocks sizing. Record an active issuer restriction and
release criteria in the authored `model.preferences.researchHold`. Verify
the synced snapshot carries the reason and a simulated price below the
entry boundary yields no target. Keep it through the next refresh until
a reviewed change clears the restriction. Report economic review and
sizing status separately. Still deliver the supported parameter
proposal and quantify any missing bridge. When coverage is incomplete,
label the sensitivity and what would settle it. Preserve unsupported
fields and read-only audit scope. A stable action, small net valuation
change or unchanged position limit tells you nothing about whether the
underlying drivers changed.

## Ownership & data boundaries

- **LLM authors reasoning; code owns volatile data & gates:**
  `sync_configs` owns `market`, `position.shares`, and `derived`
  (`expectedCagr` = Mean-wealth CAGR, `expectedMultiple`, and GH-7
  `derived.kelly`, computed identically to `js/pages/analysis/decision.js`).
  Keep live prices, multiples, and engine outputs out of `belief_state`,
  scenario notes, evidence arrays, and thesis body prose — dated valuations
  belong strictly in historical logs (`decision_journal` and thesis §8.2).
- **Explicit thesis-intact probability (`belief_state.thesis_intact_probability`):**
  Preserve `belief_state.probability` as an ambiguous legacy field (never copy or
  infer `thesis_intact_probability` from `belief_state.probability`,
  Bull/Base/Bear scenario probabilities, or `confidence`). Set or update the
  optional `belief_state.thesis_intact_probability` (`[0, 1]`) only from an
  explicit primary-source thesis review; it is the sole probability eligible for
  Decision Gate 1's `< 0.15` kill test.
- **Guided non-GAAP EPS:** when intentionally modeling guided non-GAAP EPS
  (especially with negative trailing GAAP EPS), set
  `model.preferences.overrides.eps` from a sourced calculation rather than
  substituting vendor `market.forwardEps`.
- For a normalized EPS bridge, record each reviewed item under
  `model.preferences.eps_adjustments[]` with a stable `id`, `item`, `period`,
  `direction` (add or subtract), per-share `amount`, `as_of` and `adjust`.
  Mark sourced facts `fact_status: complete` with `source_kind` (reported
  or derived), a primary HTTPS deep link in `source_ref`, a verbatim `quote`
  and the `formula` for derived amounts. Use `adjust: false` for items
  deliberately retained and for unresolved facts (`fact_status: gap`).
  Reconcile to market EPS and revisit the entries after each filing.
- Use sibling `accounting_notes[]` for changes in comparability. Record
  `id`, `item`, `period` and `source_ref`. For `kind: basis_change` include the
  verbatim `quote` and inclusive ISO dates `comparable_from` and
  `comparable_to`. For `kind: not_disclosed` cite the document searched
  and leave the window absent. Keep missing amounts out of the arithmetic.
- Record issuer-confirmed dates in top-level `disclosures[]`. Use
  `type` (`earnings_release`, `10-Q`, `20-F`, `10-K`, `call` or `AGM`),
  ISO `date`, IANA `timezone` and a primary HTTPS `source_url`. Keep
  unknown dates, timezones and sources null. Never copy a vendor estimate
  from `market.nextEarningsDate` into the official schedule.
- **Primary-source anchor:** verify empirical SEC claims via the confirm pass
  (confidence ≥ 0.60 with primary text spans) before promoting them.
- **Public primary sources only:** Git-tracked research dossiers,
  `docs/thesis/<TICKER>.md`, `decision_journal`, and `valuation/evidence/*.jsonl` must cite
  primary filings, official regulatory releases, or corroborated public press
  deep-links — never social/UGC URLs (`xueqiu.com`, `mp.weixin.qq.com`,
  `bilibili.com`, `zhihu.com`, `x.com`, `reddit.com`, `substack.com`), user
  IDs, or author handles (`SOURCE_HYGIENE_GUARD`), and never bare domain
  homepages on new evidence rows (`EVIDENCE_BARE_HOMEPAGE`).
- **Human-owned risk boundaries:** `data/analysis/risk_policy.json` and
  `position.constraints.maxWeight` are human-owned and must remain untouched
  during `/thesis-update` (enforced by `scripts/analysis/verify_thesis.py`). When
  an update crosses a `positionCaps` tier threshold or Gate 1 kill, surface the
  `CAP_POLICY_DRIFT` realignment recommendation for human sign-off rather than
  editing `maxWeight` silently.

## Protocol

**Upside or alpha audit.** Start with the strongest omitted source of cash
even if every verifier check passes. After the independent forecast is frozen,
compare it with what the prior model already credits. Label any price-aware
review. For each material opportunity show the evidence, incremental cash
after costs and reinvestment, overlap, dollars per share and reversal trigger.
Hold probabilities and discount rates fixed for this comparison. Show a
matched exit at the identical operating forecast before changing demand.
For accessible cash remove overlapping interest, reserve required funds
and deduct minority claims. For duration vary only the fade period.
Report the joint return range from `belief_gap` alongside isolated effects. Reconcile
the upside separately from required corrections, rate changes and the net
revision. A lower total can coexist with missed upside. If the prior already
credits the cash, show where and count zero additional value.

For new runs use `blind-v2` in the private inbox and follow **Blind estimates,
fiscal plans and forecast trials** in `docs/operations/valuation-research.md`.
Freeze the independent driver rows before opening old numbers. Reconcile
each primary event once and quantify both signs at fixed probabilities.
For standard annual paths run `annual_replay` in a private directory before
sync. Reconcile every fiscal EPS and separate timing from permanent changes.
Record the parent key, intent, review dates and source. Register scoreable
forecasts and matched controls with `research_trials` before the outcome.
Keep hypothetical anchor trials separate. Treat SKIP as missing evidence.

### Build the operating path from quarterly evidence

Before fixing any operating estimates, reconstruct the latest demand and
cost trajectory. Compare the last two quarterly year-on-year changes with
the earlier two. Separate seasonality, rolling comparisons, one-offs and
changes in capacity or mix. Bridge next-quarter guidance into a full year
using comparable quarters. Show what the remaining quarters must deliver.

Build a continuation path and a break path, both quantified. On each path
carry sales through gross profit, fixed and variable expenses, investment
and cash conversion where disclosed. Use recent incremental or decremental
margins to check the profit swing. Test them against utilization, mix and
cost commitments. With separately indexed series, compare growth and
relative margin changes only. Never subtract incompatible index levels.

Assign the timing and likelihood of persistence or reversal from the
evidence. Select the median outcome across plausible paths. Carry the
resulting exit run rate into year two. A fade or acceleration needs an
identified mechanism, onset and magnitude. Compare the implied profit
change with the range of observed swings in both directions. If smaller,
identify what absorbs the shock. If larger, identify what amplifies it.
Quantify an upside and a downside surprise when sizing uncertainty.
Keep missing drivers explicit. Do not force a direction or minimum move.

Apply this procedure in every update, including gap and offline reviews.
Lock the revenue path before forecasting expenses. Report gross profit,
fixed and variable operating expenses and the resulting margin against
trailing for each comparable year. Test both a two-point expansion and
a two-point contraction from trailing using the required sales and gross
margin in the private research instructions. Identify evidence for each
and a dated reversal condition. Keep unsupported splits explicit. Use the
analyst margin as the primary research estimate. Separate sales from
margin errors at settlement. No automatic uplift or valuation change.
Include the full section above verbatim in the independent operating
analyst's brief. Freeze both paths, the preferred annual levels and the
reversal conditions before registration. Show the difference in dollars
and percentage points, then reconcile diluted EPS and funding. If only
annual data exist, use the available periods and disclose the limitation.
Keep the existing evidence, blind exit and sizing gates. Use
`historical-forecast-eval` to evaluate changes to this procedure privately.

### Check operating forecasts independently

Freeze the analyst's estimates before showing the benchmark. Where the
quarterly inputs are comparable, use the independent operating model in
`scripts.analysis.operating_forecast` as described in
`docs/operations/valuation-research.md`. Compare years one and two in
dollars. Show the model, analyst and equal blend before and after lagged
error calibration, eligible count, last disclosure and signed adjustment.
With no eligible records show zero correction. Identify missing inputs if
the benchmark cannot run. Never use backfilled forecasts, unpublished
results or retrospective study errors in a live update.

Also run the point-in-time persistence and reversal check in
`scripts.analysis.operating_regime` following the operating state procedure
in the same guide. Keep the sealed analyst brief unchanged. Report the
earlier and recent scores, direction, supporting quarters, turn flag and
implied profit at each horizon. Test the flag against capacity, mix,
committed costs and exceptional items using only contemporaneous sources.
Compare raw, unconditional, trend, state-only and joint estimates. For
state corrections use only forecasts whose state was frozen at issue and
whose first result was published strictly before this decision. With no
matches give the adjustment zero weight. Never classify a period from
its eventual outcome. The classification band cannot limit revisions.

After sealing, run the economic bridge and the abstention test in the
same guide. Compare analyst and structured paths, with and without the
selective correction. Show the demand and investment limits, margins,
cost floor and any binding assumptions. Identify unsupported inputs.
The sales ceiling is a proxy, never a physical fact. Do not mechanically
compound profit growth. Show every reason to abstain and retain the
unadjusted estimate whenever the evidence test fails. No cross-state
fallback or automatic update from an experimental estimate.

Check for changes in demand, gross margin and operating direction with
`scripts.analysis.operating_shifts.shifts` on the same as-of evidence.
Use the operating shifts procedure in the guide. Show both recent
quarterly changes, the earlier comparison, guidance conflicts and which
signals fired. Compare sales, margin, expenses and profit at both horizons
for the unchanged bridge, each signal alone and their combination. Test
the mechanism against contemporary orders, pricing, mix and committed
costs. A flag is a hypothesis. Record missing inputs, possible false
alarms and contrary evidence. Do not infer missing margins from separately
indexed figures, force a revision or choose a path by its valuation.

Reconcile material gaps on sales, gross margin and expenses from the
sources. Retain both original paths and explain the adopted estimate.
Treat adjustments as diagnostics. They cannot set a price, override a
registered forecast or relax a review or sizing gate.

### Blind discount rates and terminal economics before pricing

**Mandatory in every valuation, gap and offline review.** Before ranking,
registration, market comparison or pricing, obtain a private sealed
`scratch/blind-exit.json` for this issuer and vintage. If the coordinator
supplied one, use it unchanged. Otherwise follow the blind exit procedure
in `docs/operations/valuation-research.md` with **three fresh subagents**
without conversation history. This is separate from the Blind Checker,
the operating analyst, independent investigations and the approval panel.

1. Give each role only its own clean directory, task and identical primary
   documents. Omit the prior, ticker JSON, quote, P/E history, desired
   outcome, ownership, other conversations and analyst identities. The
   reviewer first freezes independent evidence intervals and falsifiers
   before either analyst receives the assignment.
2. Each analyst independently derives **one** operating cost of capital
   and one funded bear/base/bull terminal path. Rebuild Treasury, premium,
   operating beta, financing adjustments and fades. Test duration, growth,
   incremental ROIC and reinvestment against competitive entry, replacement
   cycles and margins. Use no opinion about valuation direction. Do not
   manufacture a spread or force disagreements.
3. Release the anonymous, separately shuffled alternatives to the original
   reviewer. Require a reason, reversal test and independent evidence check
   for each choice. Freeze the decision **before** any price or valuation
   is available. No rerolls, steering or changes after seeing the spread.
   If a role is unavailable, record the gap, give a conditional sensitivity
   and HOLD. Never invent a role, a vote, a source or a calibrated curve.
4. Freeze your explicit operating forecast independently. Use a common
   opening balance, share bridge, operating path and probabilities. Apply
   the sealed bundle to the proposal and save all four prices.

    ```bash
    venv/bin/python -m scripts.analysis.blind_exit attach scratch/operations.json scratch/blind-exit.json scratch/proposal.json
    venv/bin/python -m scripts.analysis.exit_review scratch/proposal.json scratch/exit-review.json
    ```

5. Keep this first proposal intact. Read `exitReview.blind.selection` for
   the decoded pre-price pick, rate first and terminal second. A and B map
   to the two analysts. Use `exit_review.alternative(plan, selection)` for
   the reviewed inputs. Compare with the independent interval verdict.
   A `?`, overlapping evidence, contradiction or flat rate requires HOLD.
   Show the full range and any quote crossings. Carry the conditional pick
   into the provisional calculation. On conflict report the evidence case
   separately and reopen research. Do not switch after pricing. If later
   evidence invalidates a test, retain the original and open a new vintage.

**Required in the answer:** show each build, bounds, verdict, sealed pick,
all four direct and matched sale values AA/BA/AB/BB, effect of rate,
terminal and interaction, initial and selected duration, growth, ROIC,
multiple and value, and evidence that could reverse the choice. Write
`scratch/exit-sales.json` as the four keys AA, BA, AB, BB with numeric
probability-weighted present values at the live horizon. Reconcile to the
proposed EPS, cash and P/E at that horizon. Preserve all other checks.

### Independent cash-flow check

For onboarding, any operating or valuation review, or a material warning,
pin the pre-edit commit with `git rev-parse HEAD` (use the merge base for
an existing PR). Follow
`docs/operations/valuation-research.md#independent-cash-flow-check`. Have the
coordinator run `valuation_anchors prepare` and leave the output closed.
For a standard three-case review, freeze the EPS basis and sourced
same-horizon outcome counts in the private settings before registration.
Keep the cohort and its frequencies hidden from the independent analysts.
Use company-specific drivers for all three operating paths. For adjusted
earnings include a dated annual EPS reconciliation for every case.
If the prior is already visible, give the operating build to a fresh analyst
with only primary facts. Preserve read-only scope for audit requests.

Run `rank` on provisional seven-year scenarios before committing search
time. Use the independent alpha, downside and probability roles in
`deep-research`. Freeze the hypotheses, issuer probabilities, falsifiers,
operating plan and five-year path with
`register` before opening the old scenarios, market data or consensus. If
independent coverage is unavailable, identify it and keep the hold. After
registration compare the business with two or more peers on incremental
returns including acquisitions. Derive terminal economics before choosing
multiples. Report the prior, independent, reviewed and proposed live values,
the drivers of disagreement and any unmatched horizons. Report the result
even when the best-supported decision is to leave the model unchanged.

**Consensus-first base EPS for fiscal years 1–5 in every review.**
Keep the analyst blind through registration. Then use `epsPolicy` and
`epsComparison` from `valuation_anchors` and the two-year EPS procedure in
the research guide. Start the reviewed base case at each `defaultEps`.
After registration check the automatic GAAP quote against the diluted
filing and issuer fiscal calendar in `epsBenchmarks[].reconciliation`.
Report any `directGaapGap`. Keep normalized quotes on their own basis.
Reconcile the operating plan to eligible consensus or, for a missing
comparison, the frozen mechanical estimate. Check the implied margins.
Never plug a margin or use the accounting bridge to force agreement.
For each departure supply a signed `override`, dated source, driver math
and falsifier under `epsBenchmark.1` or `epsBenchmark.2`. Year 2 also
requires separate dated `persistence` evidence. Record each `unavailable`
gap even when accepting the fallback. Report the fiscal end, provider,
clock, count, basis, consensus, mechanical, blind and reviewed diluted
EPS, signed dollars per share and relative gap. Never substitute growth
or compare normalized EPS directly with GAAP. Use the 50% reinvestment blend
for FY3–5 when both reconciled benchmarks are positive and share one
vintage and provider. Use the geometric mean of bounded and per-share
operating growth factors from frozen FY2. Check `epsGrowth.reinvestment`
for capital support and dilution. Mark financial issuers and REITs with
`financial: true`. They and short histories use bounded consensus
(FY2/FY1 growth clipped to −15% through +30%). Report `epsGrowth.gap`
and retain the operating plan when the pair is unavailable. Resolve
`epsTarget.N` through dated operating evidence or hold the review. Keep
fundamental overrides, guidance and calibrated `growthComparison` ranges
in shadow. Preserve independent bull and bear plans and the private
archive for first-filing scoring.

Run `venv/bin/python -m scripts.analysis.exit_pe_policy` and inspect the
prepared `baseExit`. Freeze that reference for each eligible decision in
`valuation/exit-pe/<SYM>.json` after the independent proposal. Use partial
reversion by default. Match the authored base check total. Explain every
departure with dated evidence, a falsifier and signed P/E effects that
reconcile the full difference in both the file and the `baseExit` review.
After blind registration, start with `exitRange.recentered` for comparable
multiples. Preserve the prior bear/base and bull/base ratios. Show prior,
recentered and selected exits, the raw base and gaps. Check each earnings
basis and cash treatment. Keep `exitRange.shadow` out of valuation.
Review any `exitRange.crossing` without clipping the base. If accepting it,
supply `rangeCrossing` evidence with the exact `crossing` object, a dated
source, locator, reason and falsifier. A signed base override covers the
crossing otherwise. Reconcile final ordering before sync. Follow the
base exit P/E section of
`docs/operations/valuation-research.md` for units and fallback rules.

**Required exit P/E table in every final answer, including gap and offline
reviews.** After freezing, run the targeted verifier below. Repeat after sync
on the selected model. Read `tickers[0].exitPeAudit` even on PASS. Show:

- IPO year and source, last completed fiscal year, positive observations,
  missing years, losses and basis exceptions. Retrieve missing fiscal closes
  and matching split-adjusted diluted EPS from public records. Record sources
  in `valuation/pe-history/<TICKER>.json` per the research guide. Never call
  a partial series complete or an annual minimum an intraday low.
- Annual minimum and year, P25/median/P75, and the separate recent window.
  For Bull/Base/Bear show stated P/E, cash credit, equity P/E, historical
  boundary and signed weighted dollars per share. Give selected fair value,
  annual and recent alternative fair values and signed gaps, even if zero.
  Show Base at the annual minimum and median as separate sensitivities.
  Use the available partial sample and label gaps if history is incomplete.
- Reprice the historical alternative before deciding. Identify the operating
  evidence, duration or return assumption and falsifier that favor the
  selected level. Rebuild unsupported assumptions. Leave unresolved cases
  on HOLD. Never add cash twice or impose a historical floor.

Archive the exact final `exitPeAudit` in private `validation.json` alongside
`requests` whenever `exitPeAudit` is requested (modern coverage holds,
changed forecast inputs, or exits outside historical bands). Reconcile
`decisions.exitPeAudit` against `terminal` or `rates`. Pre-EDGAR (<1994),
pre-SFAS-128 (`<=1997`), and thin profitable-year (`2–9`) samples report as
disclosed caveats rather than permanent holds. Missing numerical comparisons,
stale results, and modern coverage gaps block approval. A qualitative
explanation alone cannot clear the review.

Use the same baseline for every check. Require
`verify_thesis --ticker <TICKER> --base-ref <sha> --underwriting-run <dated-run> --json`
and `researchStatus=REVIEWED` before sizing. Preserve risk limits. A gap
diagnostic can inform the investigation. It cannot release a research hold.

Before publishing financial JSON, verify the destination is the intended
public repo. Compare against its current public base by field. Identify
unchanged holdings and constraints separately from new position, policy
or journal disclosures. Give the reviewer the base SHA and changed field
names. Keep private research local. Respect upload review and request
specific authorization for any blocked disclosure. Prior publication of
one snapshot does not authorize future disclosures.

For preparation, collect dated public fiscal estimates from annual tables
such as finanzen.net Schätzungen using the account-free format in the guide.
Keep observations separate from confirmed consensus and record missing
periods. Use an independent collector or a previously archived snapshot to
avoid showing the forecast author any reference figures before freezing.

After registration, have an independent reader check the latest results
release, call including Q&A and still-current multi-year targets. Follow
the guide's “Management outlook after registration” format for the private
`evidence.outlook` inventory. Reconcile each guide, indication and ambition
to the model on a consistent basis. Explain any disagreement or missing
bridge. If no material claims apply, cite the passages supporting that
conclusion. Check the inventory for omitted claims before accepting a pass.
Keep the independent forecast frozen.

After registration and again after editing assumptions, before syncing, run
`venv/bin/python -m scripts.analysis.valuation_anchors parameters --symbol <TICKER> --input <proposal.json>`.
Start with the operating plan's implied levels. Show **prior → independent
→ reviewed → proposed** by case for affected sales lines, margins, shares,
starting EPS, each growth stage, probability and exit valuation. Show the
signed remaining gaps even if the total is flat. Check fiscal dates, cash,
dilution, omitted segments and accounting basis. For unlike bases rebuild
the comparison by hand. Follow the guide for `parameters.<case>` evidence.
Complete all nine `caseEvidence` entries under their exact `case.*` keys.
Check the operating growth calculation, the exit equity premium to
reported P/E history and the shift from empirical frequencies. Attribute
each adjustment to signed driver effects with a source and a falsifier.
Resolve `scenarioResearch.holds` before approval. The worksheet never
updates the live assumptions. Keep new estimators in shadow evaluation.

For each material driver disagreement, substitute the new level alone,
show the EPS and valuation effect and solve for the offset required to
keep the old forecast. For example, a smaller segment at unchanged
margins cuts earnings. Quantify and source any margin expansion needed
to offset it. Update the driver and all dependent fields together or
document why the evidence supports another level.

The preview uses the registered market snapshot. After syncing, check
`marketChanged`. If the quote or timestamp changed, keep sizing on hold
and use a fresh registration for live review. Keep the original snapshot.
Run `review` on the revised path and matching live scenarios.
Require dated evidence for every flagged difference, both optimistic and
pessimistic. Inspect source passages, reconcile GAAP to modeled EPS, and
explain the probability base rates and exit multiple. Treat an incomplete
registration or unresolved review as a research hold before sizing. Report
missing data and unsupported company types explicitly. Keep the archive
private. Run `score` against new first filings and report paired counts.

### 1. Gather inputs and confirm facts

**Phase A (independent estimate).** Freeze the operating forecast before
inspecting `market.price`, `derived.expectedCagr`, `V_buy`, positions or
`belief_gap`. This applies in gap mode too. Only after registration read `docs/thesis/<TICKER>.md` (especially §4.1 baseline
`overrides.eps` rationale before treating an `EPS_OVERRIDE_DRIFT` /
`FWD_EPS_DIVERGENCE` flag as stale), `data/analysis/<TICKER>.json` (read only scenarios,
prior sigmas, `belief_state`, `predictions`, `open_questions`), and
`valuation/evidence/<TICKER>.jsonl`, and load active cross-ticker lessons
from `valuation/lessons.jsonl` first (`venv/bin/python -m scripts.analysis.investment_lessons --ticker <TICKER>`).
When revising EPS, `exitPe`, or bear-case durability from a 10-K/10-Q, audit
**Notes to Financial Statements (Footnotes)** for accounting policy changes,
non-operating marks, SBC/dilution, and off-balance-sheet obligations; separate
liquid cash and marketable debt from concentrated/restricted/marked-up equity
securities (and non-current DTLs), and pair gross contingent notionals with
balance-sheet fair-value liabilities and overlap caveats. Check
`venv/bin/python -m scripts.analysis.price_shocks --ticker <TICKER>` when
triaging sharp post-print moves against the ticker's historical reaction
function.
Derive probabilities from outside-view base rates before seeing price.
After registration, use `parameter_posteriors` and `parameter_proposals`
only as read-only cross-checks. A tight prior can absorb a large signal
or exclude it as `CONFLICT`. Investigate conflicting observations and
`UPDATED_WITH_CONFLICTS` against the sources and rebuilt drivers. Neither
sigma floors nor `Drift: none` determine the revision.

**Phase B (market comparison and sizing).** Compare the registered
fundamentals with the market. After editing and previewing the inputs,
sync in Step 3 and rerun `belief_gap --ticker <TICKER>` with the updated
snapshot.

Pull new material from the user prompt or SEC filings (including `20-F`/`6-K` for foreign private issuers and `8-K` Exhibit 99.1 earnings releases). When `filings ingest` is skipped/disabled, query `https://data.sec.gov/submissions/CIK<cik10>.json` directly with `User-Agent` (`market.insiderActivity` already filters Form 4 to open-market `P`/`S` trades and tracks Form 144 notices separately — inspect the full 90d/365d window rather than only the newest filings before reconciling counts):

```bash
venv/bin/python -m scripts.analysis.filings_adapter ingest --ticker <TICKER> --forms 10-K,10-Q  # or 20-F,6-K / 8-K
venv/bin/python -m scripts.analysis.filings_adapter list --ticker <TICKER>
venv/bin/python -m scripts.analysis.filings_adapter sections --ticker <TICKER> --doc <DOC> [--all | --filter "<TOPIC>"]
venv/bin/python -m scripts.analysis.filings_adapter read --ticker <TICKER> --doc <DOC> --ref <REF>
venv/bin/python -m scripts.analysis.filings_adapter candidates --ticker <TICKER>
venv/bin/python -m scripts.analysis.filings_adapter verify --ticker <TICKER> --doc <DOC> --claim '<EXACT CLAIM TEXT>'  # --doc required for 10-Q/8-K; defaults to latest annual report
```

**Targeted external corroboration:** When the subject company's own filing cannot disambiguate a key driver (e.g., customer concentration, hyperscaler capex, or pricing power), cross-check customers', suppliers', or direct competitors' primary filings before finalizing the scenario update. Official regulatory/process milestones verify only the stated process; adjacent operational claims (system restoration, revenue/profit recovery) require separate corroboration or an explicit `unverified` label.

### 2. Synthesize in chat

Present:

1. **Classification:** Bull / Base / Bear / Neutral.
2. **Key insight:** 3–5 concise bullets on moat, unit economics, or tail risks.
   Whenever revising `exitPe` or bear-case durability, sanity-check the 4 QMJ
   quality pillars (profitability & owner-earnings cash conversion vs. accruals,
   profitability growth, balance-sheet safety, and net share issuance/buybacks).
   For a material exit assumption, test shorter and longer periods of excess
   returns independently in Bull and Base. Equipment life sets a replacement
   schedule. Use retention, pricing and returns after replacement to justify
   competitive duration. Rebuild WACC separately from dated market inputs.
   Reverse-solve proposed multiples for funded growth, duration or WACC one
   at a time. Compare the resulting P/Es with basis-matched recent and long-run
   history where available. Treat outliers as questions, never price targets.
3. **Scenario impact:** proposed edits to `prob` (summing to 1.0), `epsCagr`,
   exit P/E, `belief_state` (`thesis_intact_probability`, `confidence`,
   `evidence_for`, `evidence_against`, `open_questions`; never overwrite or infer
   `thesis_intact_probability` from legacy `probability`, scenario `prob`s, or
   `confidence`), dated `predictions`, and `decision_journal`. If a scenario has
   a `drivers` block, reconcile modeled vs. actual revenue per driver, update
   inputs with sources, register each named falsification driver as a dated
   `predictions` entry for `prediction_sweeper.py`, and align start/end periods
   before comparing fixed-fiscal-year driver CAGR against the engine's rolling
   five-year `epsCagr`. On annual or major scenario revisions, run
   `venv/bin/python -m scripts.analysis.scenario_checkpoints --ticker <TICKER> --apply --refresh`
   to refresh unresolved EPS checkpoints (`checkpoint:<SYM>:fy<YYYY>:<sid>`).
   When anchoring `nearTermCagr` to vendor FY+1 consensus, inspect the generated
   checkpoint fiscal-year labels before claiming a scenario reaches that FY:
   near year-end, engine Year 2 can map to FY+2. Document any level-versus-label
   lag in thesis §8.2 and `decision_journal`. Optionally record `modeled_value`,
   `actual_value`, and `unit` on resolved numeric predictions for
   `make calibration-report`. When proposing `prob`,
   `epsCagr`, or `exitPe` changes, compare side-by-side against `VT`
   (read its pinned inputs after registration) and 1–2 held peers, and reconcile
   `Base epsCagr` against basis-matched `consensusEpsCagr2y` (Years 1–2 vs.
   Years 3–5 reinvestment blend or bounded fallback). **Anti-anchoring on probabilities:** derive `prob` from an
   outside-view base rate (business durability, balance-sheet/cycle volatility,
   customer/governance/geopolitical tail risk) _before_ inspecting price or Kelly
   outputs — never inherit `20/55/25` by default. Price `prob` as the **union
   (`OR`)** of paths reaching that terminal-value bucket (never stack unrelated
   `AND` conditions into `Bull`; verify each sub-path hits the target TV), and
   re-estimate all three weights together. Evidence can raise or lower
   either tail. Change a risk's weight only when its likelihood changes. On each quarterly review, add
   1–2 crisp binary next-quarter predictions (so manual calibration resolves
   within 12 months rather than waiting on multi-year checkpoints) and evaluate
   sizing against `belief_gap`'s `Prior Sensitivity` range (`p_bear ±10pp`,
   `g_base ±3pp`), not point Kelly decimals.
4. **Cross-quarter management claim check:** Whenever an earnings call or new
   filing updates prior-quarter commitments, update thesis §2.3's cross-quarter
   claim tracker. Use `venv/bin/python -m scripts.earnings_calls compare TOPIC --ticker SYMBOL --outcomes`
   after registration. Verify numeric claims and quotes against primary
   evidence before assigning a delta (`continued`, `strengthened`, `narrowed`, `pivoted`,
   `retracted`, `unverified`). Never backfill later outcomes into earlier
   quarters, distinguish _"not discussed"_ from _"transcript unavailable"_, and
   register falsifiable commitments in `predictions[]` and `valuation/evidence/*.jsonl`.
5. **Guidance realization (`guidance_history[]`):** On Q4/FY prints (for annual
   guiders) or quarterly prints (for `period: "Q"` guiders), flip the resolved
   row from `open`/`raised_guide` to `actual` with primary deep-link
   `sourceUrl` and append the next period's initial guide as `open` (verify via
   `venv/bin/python -m scripts.analysis.guidance_calibration --ticker <TICKER>`).

### 3. Write the reviewed levels

Keep the diff focused on affected fields. Include every consequential
change to the economics and the linked assumptions.

1. **`valuation/assumptions/<TICKER>.json`:**
    - For watchlist / initial coverage outside current holdings, register
      `<TICKER>` in `data/analysis/watchlist.json` first (`sync_configs`
      prunes configs outside holdings ∪ watchlist — `docs/fermat-pascal-kelly-system.md`
      §1.1).
    - When a `decision_journal[]` entry is backed by a committed research or
      thesis doc, set optional `artifact_path` (`docs/...`) and optional
      `thesis_commit` (lowercase git SHA). Never write `session_id`,
      `agent_provider`, or `resume_hint` into git-tracked files — log local
      session references via
      `venv/bin/python -m scripts.analysis.provenance record --ticker <TICKER> --date <YYYY-MM-DD> --provider <PROVIDER> --session-id <ID> --artifact-path <DOCS_PATH>`
      into gitignored `.agents/state/session_index.json`.
    - For every filing trigger explicitly reviewed during the update, append
      `{url, reviewed_date, note}` to `reviewed_filings[]`; use the exact primary
      filing document URL, not an EDGAR accession-directory URL, so the event
      scanner acknowledges that filing rather than clearing the whole ticker.
      Use the review date and a concise disposition note. Regenerate the derived
      payload with
      `venv/bin/python -m scripts.analysis.event_scanner --json-out data/analysis/event_flags.json`
      (run `source scripts/agents/sec_user_agent.sh` first), and report any
      `edgarSkippedReason` as skipped EDGAR coverage, not a clean no-filings result.
    - After editing assumptions or applying checkpoints, regenerate `data/analysis/<TICKER>.json` with
      `venv/bin/python -m scripts.analysis.sync_configs --ticker <TICKER>`
      (run `source scripts/agents/sec_user_agent.sh` before refreshing SEC XBRL
      fundamentals such as `fcfPerShare`, `netShareChange3y`,
      `fundamentalStability`, or `historicalMultiples`; `market.eps` always comes
      from Yahoo `trailingEps` rather than XBRL `pitEps`).
      Always pass `--ticker` so only this ticker refreshes (leave full
      refreshes to the nightly bot; if an unscoped run happens, commit
      incidental refreshes separately as `chore(data)`).
    - When correcting a past scenario-calibration error (rather than a genuine
      thesis change), add a `{from, to, reason}` entry to
      `valuation_restatements` in `valuation/assumptions/<TICKER>.json` so
      `sync_configs.py` restates that date window in `valuationHistory` without
      rewriting git history.
    - Inspect `market.eps`, `marketDataUpdatedAt`, and price timeliness
      afterward; if they predate the new print, flag that `derived.expectedCagr`
      still reflects pre-earnings market inputs.
2. **`docs/thesis/<TICKER>.md`:** edit the specific numbered sections (e.g.
   §4.2, §8.2 dated log) and link `docs/thesis/industry/` docs when relevant.
   When the update creates or cites a new dated dossier under
   `docs/research/tickers/` with material financial shifts, invoke
   `/research-visuals` for `docs/research/tickers/visuals/` and link to it from
   §8.2 (update `docs/thesis/industry/visuals/` only on structural value-chain
   shifts; never embed live/dated numeric PNGs inside `docs/thesis/<TICKER>.md`).
3. **`valuation/evidence/<TICKER>.jsonl`:** append one JSON line per primary
   filing/source (one filing per `source_url`; keep forward inferences out of
   SEC `confirm_confidence`, checked by `SEC_CONFIRM_HYGIENE`) with date, direction,
   strength, citation locator, optional `"confirm_confidence"` (`0`–`1`, required
   `>= 0.60` for SEC claims), `valid_from` (defaults to record date), and
   `valid_to` (`null` while active; set `valid_to` when later evidence
   supersedes a record so history stays append-only), and keep a trailing
   newline at EOF (`end-of-file-fixer` / `test_evidence_jsonl.py`). Verify
   management non-GAAP ROIC/`EBIAT` numerators against tax and SBC lines (and
   invested-capital deductions against provisions/taxes payable) before citing.
   Reassess uncertainty (`epsCagrSigma`, `nearTermCagrSigma`, `exitPeSigma`)
   from the supported range. For genuine same-unit estimates log
   `scenarioId`, `parameter`, `estimate`, `standardError`, `independenceGroup`.
   Compare using
   `venv/bin/python -m scripts.analysis.parameter_posteriors --ticker <TICKER> --sigma-floor epsCagr=0.01 --sigma-floor exitPe=1.0 --sigma-floor nearTermCagr=0.02`
   before editing the prior. Stamp only evidence actually used in the
   reviewed model with `incorporated_at` (ISO date) to prevent reuse.
   Keep unresolved observations open. Never bulk-apply either diagnostic.

### 4. Deterministic Gate & Blind Checker Pass

1. **Deterministic gate (`verify_thesis.py`):** Run
   `venv/bin/python -m scripts.analysis.verify_thesis --ticker <TICKER> --base-ref <sha> --json`
   and resolve any hard failures (`SCENARIO_MONOTONICITY`, `DRIVER_EPS_DRIFT`,
   `DRIVER_ARITHMETIC`, `HOLDING_CHECKPOINT_COVERAGE`,
   `SCENARIO_EDIT_EVIDENCE` (non-circular), `SEC_CONFIRM_GATE`,
   `RISK_POLICY_IMMUTABLE`, `POSITION_CAP_IMMUTABLE`,
   `PROVENANCE_PRIVACY_GUARD`). Explicitly justify or resolve any calibration
   `WARN` gates (`PROB_SKEW_GUARD`, `EXIT_PE_ANCHOR_DRIFT`, `EXIT_PE_BELOW_P25`,
   `EXIT_PE_SCENARIO_RANGE`, `EXIT_PE_ANNUAL_RANGE`,
   `TERMINAL_PEG_CONSISTENCY`, `REV_HORIZON_INVERSION`,
   `BASE_UNDER_GUIDE_CHECK`, `HORIZON_TIER_ALIGNMENT`, `TAIL_TRIPLE_COUNT`,
   `BEAR_FLOOR_OPTIMISM`, `CHECKPOINT_SCENARIO_PARITY`,
   `DRIVER_HORIZON_IMPLICIT`, `SCENARIO_EVIDENCE_DIRECTION`,
   `SCENARIO_CONSENSUS_GAP`, `SCENARIO_EDIT_SHOCK`, `PRIOR_SIGMA_MISSING`,
   `SEC_CONFIRM_HYGIENE`, `UNABSORBED_EVIDENCE_INERTIA`,
   `CHECKER_VERDICT_RECORDED`) during the Blind Checker pass.
   When `researchStatus=HOLD`, resolve each `researchRequests` entry and
   each required driver in private validation. A numerical likelihood,
   probability edit or disappearance of the original warning leaves the
   evidence question open until independently reconciled. For a retained
   assumption require a specific source, mechanism and falsifier. Require
   the same support for a change. Never target a particular direction or
   minimum valuation move. Keep any unsupported conclusion on hold.
   Check the numerical comparison even on a clean legacy report.
   `SCENARIO_EDIT_SHOCK` requests review at a five **percentage point**
   growth change. Keep the supported level and explain the change.
   Include all clean-sheet triggers below. Splitting an already-incorporated
   evidence row vs `HEAD` can trigger `UNABSORBED_EVIDENCE_INERTIA`. Inspect
   the diff and preserve the evidence strength. Keeping an
   anchor flagged for under-crediting requires fresh primary-source refutation
   and a Blind Checker `PASS` explicitly auditing the missing upside.
2. **Blind Checker subagent:** For any research request, clean-sheet warning
   or change to `scenarios`, `drivers`, `belief_state.thesis_intact_probability`
   or `overrides.eps`, launch a fresh-context
   **Blind Checker** subagent (`research` or read-only subagent) with **zero
   maker reasoning prose** — pass only:
    - `git diff valuation/assumptions/<TICKER>.json data/analysis/<TICKER>.json valuation/evidence/<TICKER>.jsonl`
      (for brand-new untracked files such as `/watchlist-add`, pass the full file
      contents or `git diff --no-index /dev/null <file>`)
    - `verify_thesis --ticker <TICKER> --base-ref <sha> --json` output
    - `belief_gap --ticker <TICKER>` and `calibration_report --ticker <TICKER>`
      outputs
    - Claim-level primary SEC text for every material SEC claim in the diff:
      map each claimed period, value, and basis to a visible supporting excerpt.
      `filings_adapter verify` spans qualify only when they contain that support;
      supplement truncated, unrelated, low-coverage, or `UNANCHORED` results with
      direct filing excerpts. A retrieval `PASS`/confidence score alone is not
      sufficient, and do not submit raw adapter logs without this coverage check.
    - The numeric `parameters` comparison and independent operating inputs.
      Check both unexplained retention and unsupported changes. Recompute
      the effect of the biggest disputed driver on EPS and value per share.
    - `data/analysis/risk_policy.json`
    - **Two-sided evidence & under-crediting check:** Audit **both** failure
      modes equally:
        - _Downside check:_ omitted liabilities, dilution, over-optimism, or
          linear extrapolation of peak spending.
        - _Alpha / under-crediting check:_ verify the model is not structurally
          too conservative by double-penalizing peak CapEx (stale TTM EPS +
          trailing `q_fcf` multiple penalty + Bear haircut), ignoring contracted
          backlog/RPO or operating leverage vs. Street consensus, or omitting
          SOTP optionality.

    If a fresh read-only subagent is unavailable or disallowed by the runtime,
    perform the same review locally from only those inputs. Record the limitation
    in the verdict notes and handoff, and do not describe it as a Blind Checker
    pass.

3. **Verdict telemetry:** Record the review verdict (`PASS`,
   `REVISE`, or `REJECT`) locally in gitignored
   `.agents/state/checker_verdicts.jsonl` (and inspect rejection rates via
   `stats` to guard against rubber-stamping):

```bash
venv/bin/python -m scripts.analysis.verify_thesis record --ticker <TICKER> --verdict <PASS|REVISE|REJECT> [--failed-gates "<GATES>"] --notes '<SUMMARY>' [--cue '<PATTERN>'] [--lesson '<TRANSFERABLE_CHECK>'] [--evidence '<CONTRAST>'] [--confidence <high|medium|low>]  # omit --failed-gates on PASS
venv/bin/python -m scripts.analysis.verify_thesis stats
venv/bin/python -m scripts.analysis.verify_thesis lessons  # retrieve prior reusable cue/lesson entries
```

When logging `--cue`/`--lesson`, capture the general pattern (not ticker-specific
facts) so later updates can retrieve it cleanly. Resolve any `REVISE` or `REJECT`
findings and re-run `verify_thesis` before handing off. 4. **Investment lesson capture:** Whenever (a) a prediction resolves wrong with
`|p - outcome| >= 0.65`, (b) a position is trimmed or exited, or (c) a `gap`
audit uncovers a repeatable modeling trap, record a structured rule in
`valuation/lessons.jsonl`:

```bash
venv/bin/python -m scripts.analysis.investment_lessons record --date <YYYY-MM-DD> --ticker <TICKER|PORTFOLIO> --regime <SLUG> --failure-mode '<WHAT_FAILED>' --rule '<FUTURE_CONSTRAINT>' --source-ref '<DOCS_OR_EVIDENCE_REF>'
```

### 5. Verify & hand off

```bash
make check-md FILES="docs/thesis/<TICKER>.md" && npx jest tests/js/pages/analysis/ && venv/bin/pytest tests/python/test_sync_configs_currency.py tests/python/test_sync_configs_watchlist.py tests/python/test_belief_gap.py tests/python/test_evidence_jsonl.py tests/python/test_data_schemas.py tests/python/test_verify_thesis.py tests/python/test_doc_math_parity.py -q
```

Unless the user requests local-only work, the coordinator follows the review
PR workflow in `AGENTS.md`. Group related findings, decision, model and
checkpoints in one verified commit. Push and open
or update the PR without waiting for a separate acknowledgment. Return the PR
link. Workers hand off locally. Keep all required reviews and merge approvals.

Suggest `/anki-capture` to convert the new thesis insights into 金融 deck flashcards.

## Gap-audit mode (`/thesis-update <TICKER> gap`)

A valuation gap can come from the business, the quote, the earnings
basis or position sizing. **Freeze the operating cases first.** If the
trigger already revealed price or weight, have a fresh analyst build
from primary facts. For a price-only diagnostic label the result
price-aware and leave fundamental inputs untouched. Keep any missing
independent coverage explicit. Include the required exit P/E table from
`exitPeAudit` in the final answer even when no assumption changes.

1. **Check the data and compare the market.** Inspect `DEEP_VALUE`,
   `OVERVALUED`, sizing and journal conflicts in both directions.
   Check a fresh primary release, call, filing or peer disclosure and
   run `guidance_calibration --ticker <TICKER>` before concluding no change.
   If `marketDataUpdatedAt` is stale or `market.price` lags `data/fund_data.json`,
   refresh first via
   `source scripts/agents/sec_user_agent.sh && venv/bin/python -m scripts.analysis.sync_configs --ticker <TICKER>`
   (if no approved contact is available, omit `source` and report skipped
   XBRL fundamentals). Refresh before preparing the reference. Preserve the
   registered market vintage for the joint check. After registration run:
    - `venv/bin/python -m scripts.analysis.belief_gap --ticker <TICKER>` (Step
      0A: expectations inversion, Kelly sizing inversion, Terminal-PEG anchor,
      guidance realization line, EIG driver sensitivities, and hygiene flags).
    - `venv/bin/python -m scripts.analysis.verify_thesis --ticker <TICKER> --base-ref <sha> --json`
      (Step 0A-gates: surfaces `REV_HORIZON_INVERSION`,
      `BASE_UNDER_GUIDE_CHECK`, the exit P/E checks and
      `DECISION_JOURNAL_INTEGRITY` up front, before drafting).
    - `venv/bin/python -m scripts.analysis.guidance_calibration --ticker <TICKER>`
      (when reviewing FY/Q beat-rate history and open-guide adjustment).
    - `venv/bin/python -m scripts.analysis.parameter_proposals --ticker <TICKER>`
      (read-only diagnostic for the coordinator). Keep this and the
      price-aware gap analysis out of the independent forecast. Any
      proposed revision follows the same operating comparison above.
    - `venv/bin/python -m scripts.analysis.anki_prior --ticker <TICKER>` (Step
      0B: offline `金融` deck prior brief, failing open cleanly if `~/dev/anki`
      exports are absent). Surfaces **Consolidated** hubs
      (`ivl >= 180d, reps >= 3, lapses == 0`), **Fragile/Recent** priors
      (`lapses >= 1`, `ivl < 90d`, or `reps <= 2`), **Uncovered EIG Drivers**,
      1-hop Markov-blanket hubs, and **First-Principles Anchors** (2-hop
      consolidated top-quartile PageRank physics/math hubs), along with
      `noteId`s for `--supersede-notes` / `--update`. Pass `--show-body` to
      inspect truncated note bodies inline, and repeatable
      `--query "<中文关键词>"` when English `open_questions` come back
      `UNCOVERED` against Chinese cards.

    Triage Step 0A/0A-gates flags (`FWD_EPS_DIVERGENCE`, `SCENARIO_CONSENSUS_GAP`,
    `REV_HORIZON_INVERSION`, `BASE_UNDER_GUIDE_CHECK`, the exit P/E checks,
    `DRIVER_SCENARIO_DRIFT`, `EV_MC_DISTORTION`, `CAP_BREACH`,
    `JOURNAL_ACTION_CONFLICT`) against the
    latest 10-Q/10-K/20-F/6-K via `filings_adapter` (or EDGAR for 6-K exhibits)
    before searching external narratives. Use
    `belief_gap --ticker <TICKER> --eps <VAL> [--price <VAL>]` to test
    counterfactual EPS or SOTP operating-price bases
    (e.g. spot-FX GAAP for ADRs or TTM Non-GAAP; check whether late-year
    `forwardEps` has rolled to FY+2 consensus, and treat negative
    `FWD_EPS_DIVERGENCE` where `forwardEps << trailing GAAP eps` as a signal of
    non-operating gains such as equity-securities marks inflating GAAP EPS —
    build a 4-quarter SEC operating-EPS bridge and pin it in `overrides.eps`).

2. **Explain the gap in both directions.** Compare the frozen operating
   forecast, prior model and market-implied expectations (`p_bear*`,
   `g_base*`, `exitPe*`). Test what volumes, margins and returns on
   investment would have to hold. Probe the strongest omitted upside and
   downside against the same standard of primary evidence. Cross-check
   customers and peers. A stale trailing cash conversion ratio, a Bear
   haircut and a lower multiple can all charge for the same investment.
   Check for duplicated upside in EPS, exit cash and multiples as well.

    - **Business assumptions.** Recompute the case from the evidence.
      Test growth, duration, margins and probability separately. Treat
      diagnostic probability floors, peer weights and P/E bands as
      cross-checks. Explain any rejected opportunity and any rejected risk.
    - **Comparability.** Hold the quote, horizon and discount convention
      fixed while measuring operating changes. Separate basis corrections,
      calendar changes, rate changes and probability effects. Show both
      gross gains and losses before netting.
    - **Market disagreement.** A supported forecast may widen the gap.
      Recheck both sides and record a falsifier. A higher quote alone
      lowers expected return at fixed payoffs without reducing fair value.
    - **Sizing.** Compare `w_curr` with `w_rec` last. Report overweights
      and underweights symmetrically. Keep volatility market-derived.
      Preserve risk caps and research holds. A sizing discrepancy by
      itself warrants neither a valuation edit nor a trade recommendation.

    If `UNMODELED_LEFT_TAIL` or `UNMODELED_RIGHT_TAIL` fires or evidence spans
    multiple un-ingested filings or peers, **ask the user before escalating** to
    five-role `/deep-research` (`~15×` token cost).

3. **Close the loop in canonical git state (Public-Source-Only Privacy Rule):**
   Keep `anki_prior.py` outputs strictly ephemeral in chat and gitignored
   `.agents/state/`; git-tracked `fund` files (`docs/thesis/`,
   `decision_journal`, `valuation/evidence/*.jsonl`) must cite **only public primary
   sources** — never copy private card text, tags, counts, or `guid`s into git.
   A filing re-review with no novel fact belongs in `reviewed_filings[]` and
   `decision_journal`, not a duplicate `strength >= 0.50` evidence row; reserve
   evidence rows for new or superseding observations so
   `UNABSORBED_EVIDENCE_INERTIA` measures genuine evidence inertia.
    - **Model missed evidence / basis drift / uncompiled prior:** Patch
      `scenarios`, `drivers`, `overrides.eps`, `exitPe`, or
      `thesis_intact_probability` in `valuation/assumptions/<TICKER>.json`, update
      `docs/thesis/<TICKER>.md` and `valuation/evidence/*.jsonl`, add new falsifiers to
      `predictions[]`, and run
      `venv/bin/python -m scripts.analysis.sync_configs --ticker <TICKER>`.
    - **Market overreaction / thesis confirmed:** Append a `decision_journal`
      entry documenting why the inverted market numbers (`g_base*`, `p_bear*`,
      or `½K` tension) were rejected with a next `review_date`, and update
      `belief_state.as_of`.
    - **Bi-directional `金融` reconsolidation (human-gated via `/anki-capture`):**
      For a **falsified** legacy card, show the diff and ask confirmation before
      running `anki_generator.py --supersede-notes <note_id ...>` (space-separated;
      suspends cards and tags `superseded`) + importing a fresh `ivl = 0`
      replacement card; for non-falsifying Basic card refinements, stage an
      explicit `"note_id"` update via `--update`.

## Clean-sheet / zero-base re-underwriting mode

Rebuild **all linked assumptions** on annual reviews, for holdings without
bottom-up `drivers`, when a driver, accounting basis or business regime
changes, or when primary evidence or independent work disputes a material
input. Also rebuild when any of `SCENARIO_CONSENSUS_GAP`,
`REV_HORIZON_INVERSION`, `BASE_UNDER_GUIDE_CHECK`, `EXIT_PE_BELOW_P25`,
`EXIT_PE_SCENARIO_RANGE`, `EXIT_PE_ANNUAL_RANGE`, `TERMINAL_PEG_CONSISTENCY`
or `UNABSORBED_EVIDENCE_INERTIA` warns. Without drivers, `parameter_proposals` echoes
old authored anchors as `Drift: none`.

0. **Test missed upside first.** Before reviewing downside, identify the
   strongest ways cash flows could exceed expectations and what would
   disprove each. Hide prior `epsCagr`, `exitPe` and the quote for a fresh build.
   Freeze independent alpha, downside and probability investigations before comparison.
   Reconcile even retained probabilities to issuer evidence. Report signed
   forecast errors and missed upside and downside on eligible outcomes.
   Flag small or empty samples and preserve the original forecast.
1. **Build and freeze** a bottom-up segment `drivers` block
   (`revenueBuild`, `derivedRevenueB`, `netMargin`, `sharesM`, `derivedEps`,
   `horizonYears`, `falsifiers`) from primary 10-Q/10-K/transcript disclosures.
2. **Reconcile Stage 1 (`nearTermCagr`) and Stage 2 (`epsCagr`)** with the
   driver build and basis-matched FY+1 Street revenue, margins and earnings.
   After registration compare guidance accuracy, open guidance, consensus
   sales and margins, historical multiples and backlog with the rebuilt paths.
   If a warning emerges after the fact, commission a fresh blind build and
   preserve the original warning.
   Document checkpoint year-label lag. Complete the upside audit above using
   `guidance_calibration.py`, open FY guidance, backlog and addressable demand.
   Inspect each P/E warning by scenario and window. Low Bull or Base multiples
   can miss upside. High Base or Bear multiples can overstate resilience.
   Check both directions against cash flows. Include the required exit P/E
   table above even if a legacy history check returns `SKIP`.
3. Document an actual `drivers`-backed rebuild with `"reanchor": true`
   in `decision_journal`. Explain the source and arithmetic behind the
   full change. Reserve that marker for genuine rebuilds.
4. Run `scenario_checkpoints --ticker <TICKER> --apply --refresh`,
   `sync_configs --ticker <TICKER>`, and the two-sided Blind Checker pass.
