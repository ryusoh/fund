---
name: historical-forecast-eval
description: Run historical operating forecast trials or mandatory exit P/E and terminal price comparisons.
---

# Historical operating forecast evaluation

For exit P/E or terminal price experiments first run
`python3 -m scripts.analysis.valuation_ratchet`. Follow the mandatory
registration, scoring and check procedure in
`docs/operations/valuation-research.md`. Use the latest private valuation
bank with its ledger. Register all applicable targets together before
opening outcomes. Report failed checks and missing coverage. Only a
passing check permits promotion review. The operating trial steps below
do not apply to standalone multiple or price comparisons.

For Year 3–5 EPS growth experiments start with
`python3 -m scripts.analysis.eps_ratchet` and the EPS growth ratchet in
`docs/operations/valuation-research.md`. Reserve fresh issuers and register
all predictions against the 50% reinvestment blend, bounded consensus
and 30% expansion before accessing outcomes. Use the pinned v5 continuation.
Include model.py and operations.json plus a clean rerun.csv for the
simplification route. Pool disjoint waves only for the identical model
and core forecasts. Report the latest wave separately.
Review accuracy and operational tradeoffs before any promotion. The
remaining instructions cover the separate operating forecast trials.

Use the historical panel procedure in
`docs/operations/valuation-research.md`. Work in a new private directory
outside the checkout. Never send a worker the repository, this skill,
the allocation, old predictions, company names or outcomes. Keep these
retrospective experiments separate from prospective research ledgers.

Pin the code revision, model settings, seed, budget, protocol and cohort
before launch. For a new run use `scripts.analysis.forecast_eval prepare`.
The default treatment comes from the operating section of `thesis-update`.
Use `--control` only for the frozen original brief. For a comparison with a
previously locked arm verify the matched packets and metadata. Reuse those
answers unchanged. Distinguish replay from fresh inference in the report.

For each ID in the design launch one new subagent with no inherited history.
Use the recorded prompt verbatim, replacing only `{dir}` with that worker's
absolute directory. Use separate isolated environments when available.
Keep networking disabled. Record limitations, failed workers or leakage.
Collect each assignment once with `seal`. Never steer, retry or substitute
a worker based on output. A missing or invalid response invalidates a
complete run. Wait for both cohorts to finish and run `lock` before scoring.
If subagents are unavailable, only replay existing locked studies.

For calibration or model comparisons pin the rule and code before scoring.
Run `walk` on one locked arm. Share the raw answers across methods.
Verify every training filing strictly predates its decision, and split
out cold starts. Keep the mechanical forecast independent of analyst
estimates. Compare each correction with its own raw series and each path
with the raw analyst. Report both horizons and masking conditions separately.

For an operating state evaluation prepare an additional run with
`--sample external`. Use a fresh agent for every task on both panels.
Freeze the rules and reserve unseen issuers before collecting data. Keep
the panels apart. Lock both roots before running `regimes`. Verify that
only prior primary-panel filings enter any correction on either panel.
Show the two comparators, trend alone, state calibration alone and joint
effects. Report flagged directions and no-match cases. Reusing the
included external fixtures in future development is historical replay.

For an economic constraints study add a third root with `--sample unseen`.
Use 72 new workers per panel. Pin the method, selection order and
abstention criteria before launch. Lock all three, then run `economics`.
Only the original panel can supply calibration records. Compare the two
paths with no correction, matching-state correction and selective
correction. Check abstentions preserve the exact raw estimate. Keep the
reduced indexed check separate. The third panel is a holdout only on
first use. Replace it with fresh firms for future independent tests.

For operating shifts add a fourth root with `--sample holdout`. Freeze
the three signal rules, issuer queue and cutoffs before extraction. Use
fresh workers on all four panels, 288 assignments. Check fiscal scope
against original filings before dispatch. Run `shifts` after all four
locks. Compare all eight subsets on the same forecasts against the raw
economic bridge and sealed analysts. Separate missing signals from no
trigger. Score detection only after issuance, including missed and
wrong-way signals. The masked check supports demand only. The fourth
panel becomes replay after first use. Reserve new firms for new claims.

Report signed and absolute errors, paired changes, upside and downside
misses, recognition, interval coverage and mechanical controls. Keep the
two horizons and the stronger masking check separate. These estimates do
not authorize changes to holdings, model overrides or risk limits.
