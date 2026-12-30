---
name: watchlist-add
description: Onboard a new zero-position ticker to the tracked watchlist with full initial research, thesis, scenario, evidence, prediction, generated-data, and validation coverage. Use when the user asks to add a company to the watchlist or bring a new ticker to analysis parity with existing holdings and watchlist names.
---

# Watchlist Add Skill (/watchlist-add)

Usage: `/watchlist-add <TICKER>`.

Orchestrate the existing `/deep-research` and `/thesis-update` workflows. Do not
create a parallel thesis schema, JSON writer, market-data pipeline, or monitoring
path. An explicit invocation authorizes the full initial deep-research run; this
does not relax the escalation guardrail for later routine thesis updates.

Read `docs/fermat-pascal-kelly-system.md`, `docs/thesis-template.md`, and the
canonical `deep-research` and `thesis-update` skills before changing files.

## Boundaries

- Deliver analysis parity, not portfolio parity. Keep the ticker at zero shares
  and leave `data/holdings_details.json`, `data/transactions.csv`, TWRR data,
  and performance history untouched.
- Leave `data/analysis/risk_policy.json` and existing human-owned
  `position.constraints.maxWeight` values untouched; new watchlist configs
  default to `0.05` (`probation_watchlist` in `sync_configs.py` /
  `risk_policy.json` `positionCaps`), and any tier recommendation (audited by
  `CAP_POLICY_DRIFT` in `risk_alerts.py`) requires explicit human sign-off.
- Follow the ownership rules in `thesis-update`: authors own reasoning fields;
  `sync_configs` owns market, risk, position shares, derived outputs, history,
  and the analysis index. Never hand-edit generated values.
- Do not manually seed `data/analysis/event_flags.json`,
  `data/analysis/alerts.json`, or other global monitoring outputs.
- Keep changes scoped to the requested ticker. Record cross-ticker or industry
  read-throughs as follow-ups unless the user separately requests those edits.
- Stage and commit only when the repository's skill and commit rules authorize
  it. Keep one decision together per `deep-research`.

## Workflow

### 1. Preflight and identify

1. Normalize the ticker, then positively identify the company, exchange,
   currency, and security type from a reliable source. Resolve ticker collisions
   or ambiguous subjects before research.
2. Inspect `data/holdings_details.json`, `data/analysis/watchlist.json`,
   `data/analysis/`, and `docs/thesis/` for existing or partial coverage.
3. If the ticker is already held, stop and use `thesis-update`; this skill never
   converts a holding into a watchlist entry. If it is already fully watched,
   report that state instead of duplicating artifacts.
4. If onboarding is partial, inventory the existing artifacts and resume at the
   first incomplete stage. Preserve other sessions' uncommitted changes.

### 1.5 Stage 0: Business-Only Fast-Kill Gate (anti-anchoring)

Before launching the five-role `/deep-research` fan-out or inspecting valuation
multiples:

1. Check prior rejections via
   `venv/bin/python -m scripts.analysis.passed_tickers show --ticker <TICKER>`.
   If an active record exists without a met `revisit_trigger`, stop and confirm
   with the user whether anything changed.
2. Ingest the latest 10-K via
   `venv/bin/python -m scripts.analysis.filings_adapter ingest --ticker <TICKER> --forms 10-K`
   and read **Item 1 (Business)** to test business-model clarity, unit
   economics, and circle of competence without price/multiple anchoring.
3. If the business is outside circle of competence or structurally unattractive,
   **stop early** (do not fan out or create a thesis) and log the pass via
   `venv/bin/python -m scripts.analysis.passed_tickers record --date <YYYY-MM-DD> --ticker <TICKER> --category <too_hard|weak_moat|bad_economics|governance|better_peer|valuation> --reason "<REASON>" --source-ref "<10-K REF>" [--revisit-trigger "<TRIGGER>"]`.

### 2. Establish the research record

1. Invoke `deep-research` for initial coverage, including filings (with the
   4-point Footnote Audit), internal state, primary web sources (2–3 direct peer
   comparison + historical price-shock reaction function), and independent
   alpha and downside analysts. Rank the provisional segment build before
   fan-out. Defer market comparisons until registration in step 4.
2. Persist a dossier under `docs/research/tickers/` containing the executive
   summary, business and financial baseline (including footnote audit and
   2–3 peer comparison table), market reaction function (historical ±8%+ shock
   attribution), variant perception, Bull/Base/Bear inputs (plus secondary
   non-P/E valuation sanity check), both competing hypotheses, claim-to-source map, open
   questions, falsifiers, and candidate dated predictions.
3. Complete the independent confirm pass. Keep unsupported or transcript-only
   claims explicitly unverified rather than promoting them into thesis facts.
4. Follow `deep-research` for dossier persistence and for the boundary between
   research and subsequent thesis/config changes.

### 3. Register the tracked universe entry

Add the uppercase symbol to the sorted, unique `tickers` array in
`data/analysis/watchlist.json` before creating or syncing its analysis config.
This is the registration step already specified by `thesis-update`; it prevents
`sync_configs` from treating the new config as an orphan. Do not run an unscoped
analysis sync.

### 4. Author canonical thesis state

Require the independent cash-flow check in `thesis-update` for initial
coverage. Prepare the benchmark after syncing inputs and freeze the first
five-year operating build before revealing consensus. Include the private
review outcome and coverage gaps in the handoff. Keep incomplete cases
on research hold at zero position.

Invoke `thesis-update` using the confirmed dossier and complete the initial
coverage through that workflow:

- `docs/thesis/<TICKER>.md`, following `docs/thesis-template.md` without leaving
  unresolved template placeholders, completing the §2.2 peer comparison table,
  §3.2 market reaction function table, and §4.1 secondary valuation cross-check,
  and matching JSON scenario headings (`### 4.x Bull|Base|Bear`) and backticked
  fields (`` `prob`: ``, `` `growth.epsCagr`: ``, `` `valuation.exitPe`: ``). Any
  `drivers` block must align `horizonYears` within `±5%` and register every
  `falsifiers` ID in `predictions[]`.
- `valuation/assumptions/<TICKER>.json`, including the real company name, optional
  `industry_thesis` path when a matching `docs/thesis/industry/*.md` exists,
  model preferences, three sourced scenarios with probabilities summing to 1.0
  (anchored to an explicit outside-view base rate for tail/cycle risk — do not
  default blindly to `20/55/25`), belief state, open questions, dated
  falsification predictions (including 1–2 next-quarter micro-forecasts for
  faster calibration feedback), and an initial `WATCH` decision-journal entry
  with a review date.
- `valuation/evidence/<TICKER>.jsonl`, seeded with confirmed, append-only
  evidence records and valid citation locators.
- EPS or price overrides only when justified by the existing schema and sourced
  calculations. Do not infer thesis-intact probability from confidence, legacy
  probability, or scenario probabilities.

A negative expected return or zero Kelly recommendation can still produce a
complete `WATCH` onboarding. Do not bend assumptions to justify entry.

### 5. Generate and inspect derived artifacts

1. Run the ticker-scoped `sync_configs` step specified by `thesis-update`,
   then seed annual EPS checkpoints via
   `venv/bin/python -m scripts.analysis.scenario_checkpoints --ticker <TICKER> --apply`.
   Repeat the ticker sync to publish the new predictions to the generated config.
2. Run an early
   `venv/bin/python -m scripts.analysis.verify_thesis --ticker <TICKER> --base-ref <sha> --json`
   before finalizing dated engine-output snapshots in thesis §8.2 and
   `decision_journal`. Follow `thesis-update` to clear research holds. After
   any scenario correction, rerun the ticker-scoped sync/checkpoints and only
   then transcribe the final generated values. Do not refresh market data merely
   to update stale prose.
3. Inspect `data/analysis/<TICKER>.json` for populated market and risk data,
   recomputed derived outputs, zero watchlist shares, and timely market data.
   Flag stale or unavailable inputs rather than hiding them.
4. Confirm generation of `data/analysis/<TICKER>.history.json` and the ticker's
   entry in `data/analysis/index.json`.

5. Check the replay method in `valuation/replay_policy.json`. The default is
   quarterly equity. Select `annual` for annual filings or `fund` for a
   distribution-based fund when appropriate. With certified frozen inputs run
   `venv/bin/python -m scripts.analysis.decision_replay <archive> --ticker <TICKER>`.
   Keep inputs private. If no usable history can be reconstructed, document a
   specific public reason under the symbol's `unavailable` key. Never waive a
   failed anchor check or invent historical inputs.
6. Run `make ticker-coverage` for the entire universe. Resolve all errors.
   Report thin or unavailable replay, checkpoint applicability, manual
   predictions and opt-in coverage (risk clusters, screener, event files,
   local IR and RSS). Confirm applicable sources separately. Do not populate
   human-owned risk policy, private feeds or global snapshots to clear a gap.

### 6. Verify and close

1. Run the deterministic thesis gate and complete the Blind Checker pass when
   required by `thesis-update`; resolve every hard failure, `REVISE`, or
   `REJECT` before handoff.
2. Run the focused Markdown, evidence, sync, analysis, and document/math parity
   checks specified by `thesis-update`, followed by the repository quality gate.
3. Verify that the thesis and JSON agree, evidence JSONL is valid, predictions
   are dated, the analysis index and history exist, and no portfolio or
   human-owned risk files changed.
4. Hand off the thesis summary, valuation/Kelly result, strongest bear case,
   unresolved questions, next review or falsification checkpoint, changed files,
   and exact verification results. State explicitly if any step remains
   incomplete.

## Definition of done

Required authored artifacts:

- Initial confirmed dossier in `docs/research/tickers/`.
- Watchlist registration in `data/analysis/watchlist.json`.
- `docs/thesis/<TICKER>.md`.
- `valuation/assumptions/<TICKER>.json`.
- `valuation/evidence/<TICKER>.jsonl` with at least one relevant confirmed
  record.

Required generated outcomes:

- Refreshed ticker-scoped market, risk, and derived fields, or an explicit
  explanation of unavailable upstream data.
- `data/analysis/<TICKER>.history.json`.
- A matching entry in `data/analysis/index.json`.
- A validated `data/analysis/replay/<TICKER>.json` or a reviewed unavailability
  reason, with a passing `make ticker-coverage`.
- Inclusion in subsequent normal analysis synchronization and monitoring via
  the holdings-union-watchlist universe, without manual edits to global
  monitoring snapshots.
