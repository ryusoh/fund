---
name: deep-research
description: Orchestrate multi-agent deep research fanning out to parallel subagents across SEC filings, internal thesis state, and primary web sources, with a grounded confirm pass.
---

# Deep Research Skill (/deep-research)

Multi-agent parallel research for complex, thesis-affecting questions
(`{{args}}`). Reserve for thesis-affecting work — fan-out costs ~15× a
single-agent chat turn. Design context: `docs/research/frontier-enhancements.md`
(WO-6b).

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
1. **Parallel read-only fan-out (4 subagents):**
   Give each subagent a distinct angle, time frame, and source scope with a
   budget of **at most 8–12 web searches or tool steps**; if a worker hits its
   budget, it must return partial verified findings plus remaining gaps rather
   than looping. If most subagents finish and one track stalls, cancel the
   stalled worker and move on to synthesis (note the gap in open questions).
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
    - **Internal state:** run
      `venv/bin/python -m scripts.analysis.belief_gap --ticker <TICKER>` and
      `venv/bin/python -m scripts.analysis.investment_lessons --ticker <TICKER>`
      as pre-flight so all workers and the red team anchor on exact
      market-implied expectations, EIG driver sensitivities, and active
      cross-ticker lessons (for pre-onboarding tickers without
      `data/analysis/<TICKER>.json`, pass `--name "<Company>" --query "<topic>"`
      to `scripts.analysis.anki_prior` and run `belief_gap` only once
      `<TICKER>.json` exists), then audit `data/analysis/<TICKER>.json`,
      `*.evidence.jsonl`, and `docs/thesis/**` for prior beliefs, prediction
      track records, and open questions.
    - **Web (primary sources only):** regulatory disclosures, IR decks,
      earnings-call transcripts, and standards bodies (skip blogs and
      aggregators). Also build: (a) a **2–3 direct peer comparison table**
      (revenue growth, gross/operating/FCF margins, ROIC, net leverage, valuation
      multiple, and whether a rival is a better bet), and (b) a **historical
      price-shock reaction function** (run
      `venv/bin/python -m scripts.analysis.price_shocks --ticker <TICKER>` if
      `data/analysis/<TICKER>.history.json` exists, or inspect the 2Y chart, and
      attribute top 5–8 large moves to catalysts as noise vs. thesis killer).
    - **Red team (adversarial):** argue the strongest case against
      `data/analysis/<TICKER>.json` `belief_state`, attack load-bearing
      claims, and list concrete falsifiers ranked by thesis-killing potential.
2. **Synthesis:** merge all four outputs into a claim-to-source map where
   every quantitative claim carries an exact locator or URL. Preserve the red
   team's disconfirming case in its own dedicated section, and include the
   footnote audit, 2–3 peer comparison table, price-shock reaction function, and
   a secondary non-P/E valuation sanity check (`EV/FCF`, `EV/EBITDA`, or `P/B`
   vs. `ROE`). If workers disagree on verification status, reconcile against the
   strongest primary source before synthesizing.
3. **Fresh-context confirm pass:** launch a **new** subagent (independent of
   synthesis) to verify every quantitative SEC claim via
   `venv/bin/python -m scripts.analysis.filings_adapter verify --ticker <T> --claim "<claim>"`
   (threshold confidence ≥ 0.60) and directly inspect critical web citations.
4. **Persist findings first:** write to `docs/research/tickers/<topic>.md`
   (keeps ticker research separate from engineering docs at `docs/research/`).
   Sections: executive summary, baseline vs. new evidence, red-team case,
   claim-by-claim evidence with anchors, open questions / unverified claims,
   and action items. Define every `[S#]` citation label, separate multi-source
   citations as `[S1, S2]` rather than adjacent `[S1][S2]` (avoids markdownlint
   MD052), and use compact reference links instead of raw URLs in wide
   claim-source tables; spell out currency codes where adjacent `$` tokens could
   form false inline math. Run
   `make check-md FILES="docs/research/tickers/<topic>.md"` before downstream
   thesis/config edits. For high-density quantitative dossiers, optionally invoke
   `/research-visuals` to add 1–2 IEEE figures under
   `docs/research/tickers/visuals/`. Commit findings before updating
   `docs/thesis/<TICKER>.md` or `data/analysis/*.json`. When updating `data/analysis/<TICKER>.json`
   afterwards, set `decision_journal[].artifact_path` to the committed
   `docs/research/tickers/<topic>.md` path and optionally log the local
   session via `venv/bin/python -m scripts.analysis.provenance record`.

## Quarterly primary-source sweep & evidence discipline

- **Quarterly sweep:** once per quarter per covered ticker (and before any
  thesis-affecting run after a new print), include the latest earnings-call
  transcript, IR/analyst-day decks, supplemental outlook decks, and official
  webcast captions. Treat management Q&A as primary evidence for guidance
  intent and capital allocation, while anchoring hard numbers to SEC filings
  or official decks.
- **Automated-transcript quarantine (all workers, including red team):** when
  only an automated fallback transcript is available, keep its numeric claims
  and verbatim quotes marked `UNVERIFIED` in open questions until confirmed by
  a primary source.
- **Prospective forecast discipline (Paleka et al.):** evaluate forecast
  quality and Brier scores only through prospective, dated resolution — leave
  self-scoring out of research runs.
- **Repro tool failures before escalating:** if a subagent reports a local
  tool or adapter as broken, run a minimal direct repro in the orchestrator
  first (field misreads often look like tool defects).
