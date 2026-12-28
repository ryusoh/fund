---
name: deep-research
description: Orchestrate multi-agent deep research fanning out to parallel subagents across SEC filings, internal thesis state, and primary web sources, with a grounded confirm pass.
---

# Deep Research Skill (/deep-research)

Multi-agent parallel research for complex, thesis-affecting questions
(`{{args}}`). Reserve for thesis-affecting work — fan-out costs ~15× a
single-agent chat turn. Design context: `docs/research/frontier-enhancements.md`
(WO-6b).

Use the `blind-v2` protocol for new valuation runs. Follow **Blind estimates,
fiscal plans and forecast trials** in `docs/operations/valuation-research.md`.
Require primary event IDs and independent immutable driver answers. Pass
only the assigned packet into each fresh context. Freeze the operating path
before exposing earlier scenarios, market expectations or warnings. Report
any contamination. Run randomized anchor trials separately from decisions.

For an inbox follow-up apply **Independent research after thesis closure**
in `docs/operations/valuation-research.md`. Give each blind worker only
its packet and primary texts. Ask how a new business case could work even
without the original catalyst. Use the filings, web, internal comparison
and fresh confirmation roles below. Record that version privately in the
inbox. A follow-up cannot register a valuation or release a hold.

## Workflow

0. **Disambiguate the subject & Stage-0 triage before fan-out:** this repo is
   a fund, so treat a bare uppercase token as a **stock ticker first**. When a
   token collides with a non-ticker acronym, check thematic adjacency against
   `data/analysis/`, `docs/thesis/`, and `docs/thesis/industry/`. If two
   readings both touch portfolio holdings or industry docs, ask the user one
   clarifying question before launching subagents. For new tickers, check
   `venv/bin/python -m scripts.analysis.passed_tickers show --ticker <TICKER>`
   first and establish business comprehension from 10-K Item 1 before anchoring
   on valuation multiples (if clearly outside circle of competence or
   structurally unattractive, stop and log via `passed_tickers record`).
   Before collecting evidence, pin `as_of` (the decision date) and
   `cutoff` (the inclusive UTC timestamp for public information) in the
   run record. Give every worker and the confirm pass those same values.
   Check both when resuming across days. If either is absent or differs,
   stop synthesis and recover the original pair or register a new run.
   Cite publication times, quarantine later or undated evidence, and include
   both pins in the dossier. Never roll the cutoff forward during a run.
1. **Rank questions before allocating search time.** For an investment
   decision follow the blind build in `docs/operations/valuation-research.md`.
   Start with a provisional segment model. Run
   `python -m scripts.analysis.valuation_anchors rank --input "$PROPOSAL"`.
   Prioritize the largest uncertain per-share effects per hour. Record what
   evidence could reverse the decision and which questions can wait.
   Use the returned driver `checks` alongside the universal evidence tests.
   For a resumable underwriting run, follow “Resume a private research run”
   in `docs/operations/valuation-research.md`. Only the coordinator handles
   `research_inbox work` packets, checkpoints and repeated-call warnings.
   Share only the assigned question and its permitted dated inputs.
   Run five independent read-only roles in waves as capacity allows. Keep
   each to 8–12 tool steps at most. Return partial evidence and identify
   untested assumptions when time runs out. Keep a hold on material gaps.
    - **Alpha discovery:** Work independently from the adversary and the
      prior thesis. Look for omitted segments, adoption inflections, pricing,
      repeat sales or better capital efficiency. Quantify one overlooked
      mechanism from physical demand through capture, margin, reinvestment
      and per-share value. Cross-check customer or supplier disclosures,
      industry forecasts and management commentary for units, timing and
      overlap. State the observation that would invalidate it.
    - **Downside analyst:** Independently model the strongest reason those
      economics might disappoint. Quantify substitution, competitive supply,
      customer economics, funding or dilution. Give the same evidence,
      valuation and falsification standard to both sides. Freeze both
      investigations before revealing the prior, price or consensus.
    - **Probability analyst:** Give a separate analyst only the issuer,
      dated primary evidence, horizon and unweighted state definitions.
      Withhold price, prior weights, valuations and other workers' views.
      Estimate all three probabilities conditional on survival. Explain
      the issuer-specific base rate, dependence between events and what
      would reverse the estimate. Freeze the sourced distribution in
      `underwriting.investigations.probabilities` before comparison.
      Keep this analyst separate from the approval panel.
    - **Filings:** query SEC filings via
      `venv/bin/python -m scripts.analysis.filings_adapter` (`ingest` first
      for new tickers — `docs/data/filings-adapter.md`). Extract financials, risk
      disclosures, customer concentration, and management commentary, and run a
      **4-point Footnote Audit** on Notes to Financial Statements: (a) accounting
      policy changes & revenue recognition, (b) SBC/dilution & Non-GAAP-to-GAAP
      bridge (including non-operating marks), (c) off-balance-sheet leases,
      commitments & debt covenants, and (d) segment reclassifications, customer
      concentration & related-party transactions. For earnings 8-Ks, `ingest`
      often fetches only the body and misses Exhibit 99.1 — inspect the filing
      index and fetch the SEC exhibit directly before confirming earnings numbers.
    - **Internal state after registration:** Run
      `venv/bin/python -m scripts.analysis.belief_gap --ticker <TICKER>` and
      `venv/bin/python -m scripts.analysis.investment_lessons --ticker <TICKER>`.
      Compare locked estimates with expectations, sensitivity, prediction
      history, previous assumptions, evidence and open questions. Defer
      this step for new tickers until a configuration exists. Challenge
      the most valuable disagreement in either direction.
      After registration, run
      `venv/bin/python -m scripts.analysis.research_notes --revision "$REV" --path "docs/thesis/$TICKER.md" --commitments`.
      Compare each milestone separately against dated issuer evidence.
      Keep missing, ambiguous and future outcomes open.
    - **Web (defer multiples and price history until registration):** Use primary regulatory disclosures, IR decks,
      earnings-call transcripts, and standards bodies (skip blogs and
      aggregators). Also build: (a) a **2–3 direct peer comparison table**
      (revenue growth, gross/operating/FCF margins, ROIC, net leverage, valuation
      multiple, and whether a rival is a better bet), and (b) a **historical
      price-shock reaction function** (run
      `venv/bin/python -m scripts.analysis.price_shocks --ticker <TICKER>` if
      `data/analysis/<TICKER>.history.json` exists, or inspect the 2Y chart, and
      attribute top 5–8 large moves to catalysts as noise vs. thesis killer).
2. **Synthesis:** Merge the five reports into a claim-to-source map. Give
   every number a locator. Show the strongest upside and downside cases
   separately. Explain why each survives or fails and identify the next
   discriminating observation. Report the valuation bridge, the
   footnote audit, 2–3 peer comparison table, price-shock reaction function, and
   a secondary non-P/E valuation sanity check (`EV/FCF`, `EV/EBITDA`, or `P/B`
   vs. `ROE`). If workers disagree on verification status, reconcile against the
   strongest primary source before synthesizing.
3. **Fresh-context confirm pass:** launch a **new** subagent (independent of
   synthesis) to verify every quantitative SEC claim via
   `venv/bin/python -m scripts.analysis.filings_adapter verify --ticker <T> --claim "<claim>"`
   (threshold confidence ≥ 0.60) and directly inspect critical web citations.
   Pin each objection to the exact heading and passage. Correct a citation,
   withdraw the unsupported claim or reopen the driver. Recheck the revised
   synthesis. Build the overview only from independently reviewed lines.
   Recommend whether to continue, pause or stop the investigation. Record
   the reason, blocker and trigger. Keep conflicting conclusions tentative.
4. **Persist findings first:** write to `docs/research/tickers/<topic>.md`
   (keeps ticker research separate from engineering docs at `docs/research/`).
   Sections: executive summary, baseline vs. new evidence, upside and downside cases,
   claim-by-claim evidence with anchors, open questions / unverified claims,
   and action items. Define every `[S#]` citation label, separate multi-source
   citations as `[S1, S2]` rather than adjacent `[S1][S2]` (avoids markdownlint
   MD052), and use compact reference links instead of raw URLs in wide
   claim-source tables; spell out currency codes where adjacent `$` tokens could
   form false inline math. Run
   `make check-md FILES="docs/research/tickers/<topic>.md"` before downstream
   thesis/config edits. For high-density quantitative dossiers, optionally invoke
   `/research-visuals` to add 1–2 IEEE figures under
   `docs/research/tickers/visuals/`. Keep the dossier, evidence,
   assumptions, thesis and checkpoints for one investment decision in
   one verified commit. A standalone research request ends with findings.
   When updating the ticker set `decision_journal[].artifact_path` to the
   `docs/research/tickers/<topic>.md` path and optionally log the local
   session via `venv/bin/python -m scripts.analysis.provenance record`.

## Quarterly primary-source sweep & evidence discipline

- **Quarterly sweep:** once per quarter per covered ticker (and before any
  thesis-affecting run after a new print), include the latest earnings-call
  transcript, IR/analyst-day decks, supplemental outlook decks, and official
  webcast captions. Treat management Q&A as primary evidence for guidance
  intent and capital allocation, while anchoring hard numbers to SEC filings
  or official decks.
- After registration, check the private call archive in
  `docs/operations/valuation-research.md`
  for missing quarters and compare management language with prior calls.
- **Transcript quarantine (all workers, including red team):** for third-party
  copies or automated transcripts, keep numeric claims
  and verbatim quotes marked `UNVERIFIED` in open questions until confirmed by
  a primary source.
- **Prospective forecast discipline (Paleka et al.):** evaluate forecast
  quality and Brier scores only through prospective, dated resolution — leave
  self-scoring out of research runs.
- **Repro tool failures before escalating:** if a subagent reports a local
  tool or adapter as broken, run a minimal direct repro in the orchestrator
  first (field misreads often look like tool defects).
