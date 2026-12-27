# The Compounding Research Engine — Integrated Design

**Status: Implemented (archived synthesis — audited 2026-12-15)**
**Date: 2026-09-29**
**Component findings** (evidence lives there, not repeated here):

- `docs/research/cross-repo-anki-synergy.md` — the loop: chat → docs → cards → PageRank
- `docs/research/analysis-lab-revival.md` — the feedback surface: what the human sees
- `docs/research/external-filings-agent-evaluation.md` — the data source: primary-source filings

The synergy doc's loop lacks a primary-source data plane (supplied by the
filings evaluation) and a human feedback surface (supplied by the lab revival).
Integrated, they form one engine with a single invariant: **every session starts
smarter than the last, because the last session left durable, ranked, testable
artifacts behind.**

```text
            ┌─────────────────────────────────────────────────────┐
            │                    ASK (entry)                      │
            │  fund chat: thesis-affecting research               │
            │  networking chat: pure domain study                 │
            └──────────────┬──────────────────────────────────────┘
                           ▼
            ┌─────────────────────────────────────────────────────┐
            │                 RETRIEVE (data plane)               │
            │  fund pipeline (yfinance, P/E) · vendored filings   │
            │  layer (SEC/CNINFO/HKEX, XBRL) · networking         │
            │  courseware corpus · web primary sources            │
            └──────────────┬──────────────────────────────────────┘
                           ▼
            ┌─────────────────────────────────────────────────────┐
            │                 REASON (agent plane)                │
            │  host code agent + parallel subagents               │
            │  (fundamentals / industry / valuation split),       │
            │  citation contract, belief-state update             │
            └──────────────┬──────────────────────────────────────┘
                           ▼
            ┌─────────────────────────────────────────────────────┐
            │              COMMIT (durable artifacts)             │
            │  findings docs · thesis patches (md+json) ·         │
            │  belief-state JSON · evidence logs ·                │
            │  decision-journal entries  — all git-reviewed       │
            └──────────────┬──────────────────────────────────────┘
                           ▼
            ┌─────────────────────────────────────────────────────┐
            │              DISTILL (Anki plane)                   │
            │  LLM authors anki_cards.jsonl → validator →         │
            │  density gate → confirm pass → AnkiConnect → deck   │
            └──────────────┬──────────────────────────────────────┘
                           ▼
            ┌─────────────────────────────────────────────────────┐
            │           RENDER + RANK (feedback plane)            │
            │  Lab page: probability history, Kelly curves, fan   │
            │  charts, calibration — read-only over data/         │
            │  anki repo: graph rebuild → PageRank hubs           │
            └──────────────┬──────────────────────────────────────┘
                           │
                           └── feedback into next ASK ──►
                 (hubs steer card/research priorities;
                  Brier scores discipline future probabilities;
                  retro turns friction into gates/skills)
```

## Design invariants (each traced to a component doc)

1. **LLM authors, code gates** — card prose is agent-written; structure,
   density, dedup, and (with the filings layer) factuality are machine-checked
   (synergy §4.2; evaluation §2).
2. **Cards are downstream of docs** — the git-versioned doc is the source of
   truth; cards derive from it and cite it (synergy §3).
3. **The UI never writes state** — the Lab page renders derived views only;
   judgment artifacts live in git (lab revival §5).
4. **PageRank ⊥ FSRS** — centrality decides _what_ to learn/emphasize; the
   scheduler decides _when_ (synergy §4.3).
5. **Domain ownership of sessions** — ask in the repo that owns the artifact;
   networking's research-agent serves pure-study questions directly (synergy
   §3, question-surface subsection).
6. **Evidence has an anchor or it didn't happen** — thesis claims, report
   chapters, and cards all carry `source | locator` citations; the confirm
   pass re-verifies them (evaluation §2, §7.2).

## Component status

| Engine piece                                           | Home              | Status                                                              |
| ------------------------------------------------------ | ----------------- | ------------------------------------------------------------------- |
| Findings/thesis capture (`/research`, thesis flow)     | fund              | **Exists**                                                          |
| Card pipeline (validator, density, dedup, AnkiConnect) | networking        | **Exists**; ad-hoc path usable from fund today                      |
| PageRank graph + bridge                                | anki + networking | **Exists**; rebuild already hooked to anki's `precommit-fix YOLO=1` |
| Fund `/anki-capture` skill + finance tags              | fund + networking | **Implemented** (`.agents/skills/anki-capture/`)                    |
| Belief-state schema + evidence logs                    | fund              | **Implemented** (`valuation/evidence/*.jsonl`, BLF schema)          |
| Lab page revival (read-only derived views)             | fund              | **Implemented** (repaired, inverted, consensus visuals, nav links)  |
| Filings layer (vendored subset)                        | fund              | **Unevaluated** — appliance test first (evaluation §6.1)            |
| Filings→cards manifest adapter + confirm pass          | fund + networking | **Missing** (evaluation §7)                                         |
| Industry-thesis layer + covariance Kelly               | fund              | **Implemented** (`docs/thesis/industry/`, cross-asset covariance)   |
| Research orchestration (parallel subagents)            | fund              | **Missing** (synergy Phase 3)                                       |

## Build order (dependencies respected)

- **Phase 0 — this week, zero new infra.** Repair the Lab's four bugs (lab
  revival §3a); use networking's ad-hoc card path after research chats
  (synergy Phase 0).
- **Phase 1 — the skill.** Fund `/anki-capture` (JSONL schema + card-format
  contract + invocation of networking's gates); add finance tags to
  `CANONICAL_TAGS` in networking.
- **Phase 2 — the feedback surface.** Belief-state schema + `valuation/evidence/*.jsonl`
  in `data/analysis/`; Lab page renders probability history, Kelly curves,
  calibration; resolution criteria added to thesis template.
- **Phase 3 — the data plane.** Appliance-test the external filings project on
  ANET/GOOG/PDD; if it beats plain `edgartools`, vendor the subset; build the
  sections→chunks adapter so filings become coverage-tracked card corpora with
  a confirm pass.
- **Phase 4 — orchestration.** Finance research skill fanning out parallel
  subagents; industry-thesis layer; covariance-aware (or explicitly
  industry-scenario) Kelly on the Lab's PORT view.

## What the engine buys that the pieces don't

- **Ranking closes the loop**: PageRank hubs over the unified 金融 deck
  identify which concepts are load-bearing for both domain understanding and
  the (networking-concentrated) portfolio — steering both study and research
  priorities (synergy §3, concentration subsection).
- **Scoring closes the loop**: dated falsifiable predictions + Brier
  calibration turn thesis probabilities from decoration into a feedback
  signal (lab revival §4.1, §5.4).
- **Provenance closes the loop**: machine-checked evidence anchors flow from
  filings → reports → theses → cards, so every artifact can be re-verified
  against its source (evaluation §7.2).

## Open questions

Consolidated, unresolved: extraction quality of the filings candidate on our
tickers (evaluation §8.1); whether the Lab stays a page or folds into the
terminal (lab revival §6.1); PORT Monte Carlo semantics (lab revival §6.3);
finance-card density behavior vs. the pinned baseline — monitor, revisit only
on empirical divergence (synergy §5.5).

## Action items

### Preamble — rules for the implementer

- Work **one work order per change, in order**. Commit after each item
  (Conventional Commits, e.g. `fix(analysis): guard monte carlo worker on
port scenarios`); **never push** — pushing is a human decision.
- `Find` strings are exact unique anchors verified against the files on
  2026-09-29. Line numbers may drift; if a `Find` string does not match,
  **STOP and report** — do not improvise.
- Never edit `data/` (generated). Never run repo-wide formatters; format only
  files you touched (`npx prettier --write <file>`).
- WO-2 touches the **networking repo** (`~/dev/networking`) — that change gets
  its own commit _in that repo_; its gate is `make precommit` there (read
  `~/dev/networking/AGENTS.md` before editing).
- After each JS/CSS/HTML edit, run the item's `Verify` commands. If the
  diff-coverage gate complains about new uncovered branches in `lab.js`
  (WO-1), add a `lab_dom` test covering the error branch — the existing DOM
  tests mock the worker, so follow `tests/js/pages/analysis/lab_dom.test.js`'s
  mocking pattern.

### WO-1 [low] — Fix the Monte Carlo crash on PORT (default view)

PORT scenarios carry `precomputedMultiple`/`precomputedCagr` but no
`growth`/`valuation` blocks, so the worker dies on
`scenario.growth.epsCagrSigma` and the button spins forever.

**File:** `js/pages/analysis/monte_carlo.worker.js`
**Find:**

```js
function runSimulation(config) {
    const { scenarios, volatility, horizon, paths = 10000 } = config;
```

**Change:** insert immediately after the destructuring line:

```js
if (!scenarios.length || scenarios.some((s) => !s.growth || !s.valuation)) {
    return { error: 'Scenario data lacks growth/valuation blocks' };
}
```

**File:** `js/pages/analysis/lab.js`
**Find:**

```js
state.monteCarloWorker.onmessage = function (e) {
    const { type, result } = e.data;
    if (type === 'SIMULATION_COMPLETE') {
        renderMonteCarloResults(result);
        btnRunMonteCarlo.textContent = 'Run 10k Paths';
        btnRunMonteCarlo.disabled = false;
        btnRunMonteCarlo.removeAttribute('aria-busy');
    }
};
```

**Change:** replace with:

```js
state.monteCarloWorker.onmessage = function (e) {
    const { type, result } = e.data;
    if (type === 'SIMULATION_COMPLETE') {
        if (result && result.error) {
            riskMetricsEl.replaceChildren(document.createTextNode(result.error));
        } else {
            renderMonteCarloResults(result);
        }
        btnRunMonteCarlo.textContent = 'Run 10k Paths';
        btnRunMonteCarlo.disabled = false;
        btnRunMonteCarlo.removeAttribute('aria-busy');
    }
};

state.monteCarloWorker.onerror = function () {
    riskMetricsEl.replaceChildren(
        document.createTextNode('Monte Carlo simulation failed; see console for details.')
    );
    btnRunMonteCarlo.textContent = 'Run 10k Paths';
    btnRunMonteCarlo.disabled = false;
    btnRunMonteCarlo.removeAttribute('aria-busy');
};
```

**File:** `tests/js/pages/analysis/monte_carlo.worker.test.js`
**Find:** the closing of the first test (`expect(typeof arg.result.histogram.binSize).toBe('number');` … `});`)
**Change:** add a new test following the existing `initWorker(global.self)` /
`mockPostMessage` pattern in that file:

```js
it('returns an error for scenarios missing growth/valuation blocks (PORT view)', () => {
    const payload = {
        scenarios: [{ prob: 1.0, precomputedCagr: 0.1 }],
        volatility: 0.2,
        horizon: 5,
        paths: 100,
        eps: 10,
    };
    global.self.onmessage({ data: { type: 'RUN_SIMULATION', payload } });
    const arg = mockPostMessage.mock.calls[0][0];
    expect(arg.type).toBe('SIMULATION_COMPLETE');
    expect(arg.result.error).toMatch(/lacks growth\/valuation/);
});
```

**Verify:** `npx jest tests/js/pages/analysis/`
**Guardrail:** proper PORT Monte Carlo _semantics_ (portfolio-level sigmas) is
a design decision — out of scope here; see `docs/research/analysis-lab-revival.md`
§6.3.

### WO-2 [low] — Add a finance tag vocabulary to the card validator (networking repo)

Unblocks fund-authored cards (they currently fail the validator's
canonical-tag gate). Deliberately excludes per-ticker tags to avoid vocabulary
sprawl; add later if a real need appears.

**File:** `~/dev/networking/tools/research/anki_card_validator.py`
**Find:**

```python
        "fault_tolerance",
    }
)
```

**Change:** insert before the closing `}`:

```python
        # finance
        "finance",
        "valuation",
        "moat",
        "earnings",
        "industry",
        "macro",
```

**Verify:** `cd ~/dev/networking && python3 -m pytest tools/research/__tests__/test_anki_card_validator.py -q`
**Guardrail:** commit in the networking repo separately
(`feat(research): add finance tags to anki card vocabulary`); that repo's
full gate is `make precommit` (run it before opening any PR there).

### WO-3 [trivial] — Remove the duplicated background canvas

**File:** `analysis/index.html`
**Find:**

```html
<canvas id="holo-bg"></canvas> <canvas id="holo-bg"></canvas>
```

**Change:** delete the second `<canvas id="holo-bg"></canvas>` line (keep one).
**Verify:** `npx prettier --check analysis/index.html && make smoke`

### WO-4 [visual] — Define the three missing CSS custom properties

`--accent`, `--border-thin`, `--ink` are referenced but never defined, so
several borders/colors silently fall back.

**File:** `css/analysis-proto.css`
**Find:**

```css
    --font-display: 'JetBrains Mono', monospace;
    --font-mono: 'JetBrains Mono', monospace;
}
```

**Change:** insert before the closing `}`:

```css
--accent: var(--accent-primary);
--border-thin: 1px solid var(--border-color);
--ink: var(--text-main);
```

**Verify:** `npx stylelint css/analysis-proto.css`, then
`make screenshot URL=/analysis/` and have a human glance at the PNG (borders
and the reset-button accent change appearance).

### WO-5 [visual] — Prune dead CSS and the unused font

Render-neutral cleanup confirmed by audit (no `grid-template-areas` exists
anywhere in the file, so the `grid-area` declarations are inert; the second of
the two duplicate card rules wins today, so deleting the _first_ changes
nothing).

**File:** `css/analysis-proto.css`
**Changes:**

1. **Find** the first of the two identical selector blocks:

```css
.scenario-block,
.value-card,
.bayes-lab,
.risk-sim {
    background: rgba(0, 10, 0, 0.9);
    border: 1px solid var(--border-color);
    padding: 15px;
    position: relative;
    flex-shrink: 0;
    /* Prevent shrinking */
}
```

Delete it (the block with `padding: 15px` — the later `padding: 20px` copy
must stay; it is the one that actually renders). 2. **Find** `grid-area: scenarios;` — delete that one declaration.
Same for `grid-area: values;`, `grid-area: bayes;`,
`grid-area: risk;`. Keep the rest of those rule blocks (they carry
`display: flex` etc.). 3. **Find** the `.nav-brand { … }` rule (font-size 1.2rem, uppercase; no
element uses this class) — delete the whole rule.

**File:** `analysis/index.html`
**Find:** `family=Space+Grotesk:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;500;700`
**Change:** `family=JetBrains+Mono:wght@400;500;700` (Space Grotesk is loaded
but referenced by no rule).
**Verify:** `npx stylelint css/analysis-proto.css && npx prettier --check analysis/index.html && make smoke`;
`make screenshot URL=/analysis/` for a human glance.

### WO-6 [done] — Author the fund `/anki-capture` skill

Needs skill-authorship judgment, not mechanics. Spec:
`docs/research/cross-repo-anki-synergy.md` §3 (Phase 1) — reads the session's
findings doc / thesis diff, authors candidate cards in networking's JSONL
schema (card-format contract: `~/dev/networking/docs/research/anki-card-pipeline-spec.md`
§8), then invokes `anki_card_validator.py` + `anki_generator.py --import
--cards <path>` with `cwd=~/dev/networking`. Remember `.agents/skills/` is
canonical; run `make sync-check` after adding.

### WO-7 [done] — Belief-state schema + evidence log + Lab read-only rework

Completed. Spec: `docs/research/analysis-lab-revival.md` §5 items 1–8.

- BLF semi-structured belief state (`belief_state`: probability, confidence, evidence_for, evidence_against, open_questions, as_of) in `data/analysis/<TICKER>.json`.
- Per-ticker sequential evidence logs: `valuation/evidence/<TICKER>.jsonl`.
- Dated falsifiable predictions with binary resolution criteria and live Brier score tracking.
- Farnam Street decision journal entries (`decision_journal` array: action, situation, alternatives_rejected, review_date).
- Bayesian replay engine (`js/pages/analysis/bayes.js`) replaying JSONL logs to compute historical posterior trajectories.
- Read-only UI inversion (`js/pages/analysis/lab.js`, `analysis/index.html`): primary is read-only record; sandbox is local session only.
- Visualizations consensus trio: Bank of England percentile fan chart, 20% & 5% VaR tail histograms, Kelly growth curve with 1/4, 1/2, full Kelly and 2x Kelly cliff.
- Lab navigation: Deliberately kept unlisted from main nav container (`index.html`, `position/`, `calendar/`, `terminal/`) per product decision; internal header on `analysis/` provides outbound links.

### WO-8 [done] — Appliance-test the external filings project

Interactive evaluation, not a mechanical edit. Spec:
`docs/research/external-filings-agent-evaluation.md` §6.1 — isolated venv, set
API keys via env (its `init` writes shell profiles — do not run it), download
ANET/GOOG 10-Ks and PDD's 20-F, judge extraction quality vs. plain
`edgartools`. Outcome decides vendor-vs-skip.

### WO-9 [done] — Industry-thesis layer + PORT Kelly semantics

Completed.

- Authored industry thesis layers:
    - `docs/thesis/industry/ai-networking.md`: AI interconnects, Broadcom vs Arista vs Nvidia, Ethernet vs InfiniBand, transceivers, hyperscaler capex sensitivity, portfolio failure modes.
    - `docs/thesis/industry/cloud-ai-ecosystem.md`: Hyperscaler capex, custom silicon (TPU, Maia, Trainium), optical circuit switching, token unit economics, cloud margins.
- Linked industry theses in `docs/thesis/ANET.md`, `docs/thesis/GOOG.md` and referenced in `data/analysis/ANET.json`, `GOOG.json`.
- Implemented multi-asset covariance Kelly semantics in `js/pages/analysis/lab.js`:
    - Calibrated cross-asset correlation matrix (`ANET:GOOG`, `ANET:VT`, `GOOG:VT`, `ANET:PDD`, `GOOG:PDD`, `PDD:VT`).
    - Portfolio covariance volatility $\sigma_{\text{cov}} = \sqrt{\mathbf{w}^T \mathbf{\Sigma} \mathbf{w}}$ vs diagonal volatility $\sigma_{\text{diag}}$.
    - Dampens inflated independent Kelly sizing on PORT to realistic levels while maintaining fallback for uncorrelated assets.

---

## Next-Wave Backlog (2026-12-08 Workflow Audit: P1–P5)

An audit of the live financial agentic loop against the four-stage closed-loop
workflow (`Screening -> Deep Research -> Portfolio Construction -> Monitoring, Risk & Post-Mortem`)
confirms strong deterministic boundaries (`sync_configs.py` owns `market`/`derived`/`position.shares`,
LLM authors scenarios and `belief_state`, SEC claims pass numeric-anchored verification), while
identifying five concrete gaps where passive diagnostics or manual steps leave the loop incomplete:

| Item | Focus                                                     | Status                                |
| ---- | --------------------------------------------------------- | ------------------------------------- |
| P1   | Active monitoring, risk-redline & pipeline-failure alerts | Implemented (`2f2403d2`)              |
| P2   | Post-mortem & calibration feedback loop                   | Implemented (`e0d72a2f`)              |
| P3   | Structured artifact & session provenance                  | Implemented (`c8d83fde`)              |
| P4   | Deterministic screening funnel                            | Implemented (`4268776e` + WO-P4d)     |
| P5   | Broker trade import & holdings reconciliation             | Design locked; implementation pending |

### P1 — Active Monitoring, Risk-Redline & Pipeline-Failure Alerting

- **Verified anchors & gap:**
    - `scripts/analysis/belief_gap.py` computes `CAP_BREACH`, `JOURNAL_ACTION_CONFLICT`,
      `BELIEF_STALE`, `FWD_EPS_DIVERGENCE`, and `DRIVER_SCENARIO_DRIFT`, but is never invoked
      in any GitHub Actions workflow (manual `make belief-gap` only).
    - `.github/workflows/prediction-sweep.yml` runs once weekly (`cron: '17 7 * * 1'`) and relies
      solely on failed-job email noise.
    - `scripts/analysis/event_scanner.py` is fail-open on EDGAR errors (stderr warning, exit 0),
      and `.github/workflows/analysis-sync.yml` writes `data/analysis/event_flags.json` passively
      without active alert routing.
    - `.github/workflows/twrr-refresh.yaml` has a safety-net cron and `make twrr-validate`, but
      no push alert if both slots fail.
    - Portfolio constraints check only single-name `position.constraints.maxWeight`;
      `data/fund_sector_allocations.json` and `data/ticker_metadata.json` (`market.averageVolume`)
      exist, yet neither look-through sector caps nor ADV liquidity checks are enforced in
      `scripts/analysis/belief_gap.py` or `js/pages/analysis/decision.js`.
- **Locked Design Decisions (2026-12-08):**
    1. **Transport & deduplication — Rolling GitHub Issue only (zero external secrets):**
        - Decouple alerting from data commits in `.github/workflows/analysis-sync.yml` so
          refreshed market data and GitHub Pages deploys always proceed even when risk alerts fire.
        - Persist active alert state in git-tracked `data/analysis/alerts.json` (keyed by stable
          alert `id`, e.g., `GATE1:AEHR`, `CAP_BREACH:ANET`, `ZONE:ANET:OVERVALUED`,
          `ZONE:PDD:DEEP_VALUE`, `SECTOR_CAP:Technology`, `CLUSTER_CAP:ai_capex`,
          `FILING:ANET:<accession>`, `PRED_OVERDUE:<id>`, `EDGAR_OUTAGE:<ticker>`).
        - A pure diff function `(prev_alerts, current_alerts) -> {new, escalated, unchanged, resolved}`
          drives edge-triggered updates to **one rolling GitHub Issue** titled
          `[Monitor] Active Portfolio & Pipeline Alerts` (label `monitor`, synced via
          `.github/workflows/sync-labels.yml`):
            - Edit the issue body in place whenever active alerts change (percentages and rule
              codes only — never dollar balances, since `ryusoh/fund` is public).
            - Post a comment **only** on `NEW` or `ESCALATED` transitions (zero weekday spam on
              intentional chronic overrides).
            - Auto-close the issue when 0 active alerts remain; reopen or create when a new alert
              appears.
        - Repurpose `.github/workflows/prediction-sweep.yml` (Monday 07:17 UTC) into a **weekly
          digest comment** on the rolling issue listing still-open `CRITICAL` alerts and overdue
          predictions (no-op if empty).
        - Add `.github/workflows/pipeline-failure-alert.yml` triggered by `workflow_run`
          (`conclusion == 'failure'`) watching `TWRR Refresh`, `Sync Analysis Configs`,
          `Daily Forex Update`, and `Update VT Sectors`. For `TWRR Refresh`, alert only on the
          `05:12 UTC` safety-net run or `workflow_dispatch` (or if no TWRR commit landed in the
          prior 12h), avoiding false alarms when the `21:15 UTC` run is rescued by the safety net.
    2. **Munger-calibrated risk policy (`data/analysis/risk_policy.json`):**
        - Philosophy: concentration in intact, high-conviction businesses is a feature (avoid
          "deworsification"); redlines target **inversion / permanent capital loss**, **zero margin
          of safety**, **extreme correlated single-regime bets**, and **exit liquidity traps**,
          while ringing an opportunity bell on **fat pitches** (`DEEP_VALUE`).
        - **Alert severity taxonomy:**
            - `CRITICAL`: Gate 1 `THESIS BROKEN` (held); Gate 2 `OVERVALUED` (held,
              `P0 > V(r_f, 0)`); `CAP_BREACH` while in `RICH` or `OVERVALUED` zone (concentrated
              with no margin of safety); look-through sector `>= 0.75`; correlated thematic cluster `>= 0.75`;
              liquidity `> 5.0` days at 10% ADV (or `avg_dollar_volume < 1_000_000` USD);
              pipeline failure (safety-net TWRR / `analysis-sync`); EDGAR outage `>= 50%` of tracked
              tickers.
            - `OPPORTUNITY`: Gate 2 `DEEP_VALUE` (held or watchlist — fat-pitch alert).
            - `WARN`: `CAP_BREACH` while in `BUY` or `FAIR` zone (soft governance review above
              ticker's own `position.constraints.maxWeight` + deadband); look-through sector >=
              `0.60`; correlated thematic cluster >= `0.60`; liquidity `> 3.0` days at 10% ADV (or
              `avg_dollar_volume < 5_000_000` USD); unreviewed SEC filing (`event_flags.json`);
              overdue prediction (`prediction_sweeper.py`); past-due `decision_journal`
              `review_date`; missing `SEC_USER_AGENT` or single-ticker EDGAR failure for 2
              consecutive nightly runs.
            - **Silenced from alerts (remain interactive CLI diagnostics in `belief_gap.py` only):**
              `JOURNAL_ACTION_CONFLICT`, `FWD_EPS_DIVERGENCE`, `DRIVER_SCENARIO_DRIFT`,
              `BELIEF_STALE` (prevents alert fatigue for a patient sit-on-your-ass investor).
        - **Initial `data/analysis/risk_policy.json` defaults:**
            - `lookthroughSectorCap`: `{"warn": 0.60, "critical": 0.75}` (current portfolio:
              Technology 42.0%, Consumer Cyclical 22.0%, Communication Services 21.1% — zero noise
              today).
            - `thematicClusters`:
              `[{"id": "ai_capex", "tickers": ["ANET", "GOOG", "AEHR", "CBRS"], "warn": 0.60, "critical": 0.75}]`
              (current portfolio: 52.5% — tracks real cross-sector correlation without nagging).
            - `liquidity`:
              `{"participationRate": 0.10, "warnDays": 3.0, "criticalDays": 5.0, "minAdvUsdWarn": 5000000, "minAdvUsdCritical": 1000000}`.
    3. **EDGAR outage telemetry (`scripts/analysis/event_scanner.py`):**
        - Stay fail-open for commits so transient SEC hiccups never block nightly `sync_configs.py`.
        - Add backward-compatible `errors: [{"ticker": "...", "error": "..."}]` (and optional
          `edgarSkippedReason`) to `data/analysis/event_flags.json` (`js/pages/analysis/lab.js`
          reads only `flags` and `generatedAt`).
        - Track `consecutiveEdgarErrors` per ticker in `data/analysis/alerts.json`; alert `WARN` at
          2 consecutive failures or `CRITICAL` when >= 50% of EDGAR tickers fail in one run.
- **Implementation landmine & work-order breakdown:**
    - **Critical skip-list landmine:** `scripts/analysis/sync_configs.py` unlinks any
      `data/analysis/*.json` outside its skip set, and `event_scanner.py`, `belief_gap.py`, and
      `prediction_sweeper.py` also scan `data/analysis/*.json`. Extract a shared
      `NON_TICKER_ANALYSIS_FILES` constant (including `risk_policy.json` and `alerts.json`) and
      cover preservation in `tests/python/test_sync_configs_watchlist.py`,
      `tests/python/test_event_scanner.py`, and `tests/python/test_belief_gap.py`.
    - `WO-P1a` [done]: Shared `NON_TICKER_ANALYSIS_FILES` constant (`scripts/analysis/constants.py`)
        - `data/analysis/risk_policy.json` + structured `errors[]` in
          `scripts/analysis/event_scanner.py` (+ unit tests).
    - `WO-P1b` [done]: Deterministic `scripts/analysis/risk_alerts.py` (evaluates `belief_gap` +
      `event_flags` + `prediction_sweeper` + look-through sector/cluster/ADV policy, diffs against
      prior `data/analysis/alerts.json`, emits Markdown issue body and transition comment) (+ full
      pytest suite).
    - `WO-P1c` [done]: Wired `monitor` label in `.github/workflows/sync-labels.yml`, nightly
      rolling-issue upsert in `.github/workflows/analysis-sync.yml` (`issues: write`), Monday
      weekly digest in `.github/workflows/prediction-sweep.yml`, and `workflow_run` failure watcher
      in `.github/workflows/pipeline-failure-alert.yml`.

### P2 — Post-Mortem & Calibration Feedback Loop

- **Verified anchors & baseline (2026-12-08):**
    - `32` predictions across 6 tickers (`AEHR`: 5, `ANET`: 12, `CBRS`: 5, `GOOG`: 4, `PDD`: 5,
      `VT`: 1); `7` resolved (`AEHR`: 1, `ANET`: 3, `CBRS`: 2, `GOOG`: 1, `PDD`: 0, `VT`: 0);
      live portfolio Brier score = `0.2311` vs. `0.25` naive 50/50 baseline (`+0.05` mean
      `p - outcome` overconfidence bias).
    - `computeBrierScore()` in `js/pages/analysis/bayes.js` is unused in `js/`;
      `docs/fermat-pascal-kelly-system.md` (§1.3) still references a nonexistent `BayesianEngine`.
    - `scripts/analysis/theme_timeline.py` regenerates gitignored `data/analysis/theme_timeline.json`
      on every `scripts/analysis/sync_configs.py` run with zero consumers.
    - `scripts/analysis/scenario_checkpoints.py` is standalone and not wired into
      `.agents/skills/thesis-update/SKILL.md` or any scorecard; only `ANET` (`base`) currently
      carries a `drivers` block.
- **Locked Design Decisions (2026-12-08):**
    1. **Sample-size guardrails & Brier surfaces:**
        - **Terminal UI (`plot valuation <TICKER>`):** Wire `computeBrierScore()`
          (`js/pages/analysis/bayes.js`) into `buildDecisionSnapshot()`
          (`js/pages/analysis/decision.js`), appending `Brier 0.271 (n=3 · low-N)` to the sizing
          line when `n >= 1` (`· low-N` suffix when `n < 5`; omitted when `n == 0`) and exposing
          `brierScore` / `resolvedPredictions` fields on the snapshot object.
        - **CLI scorecard (`scripts/analysis/calibration_report.py`, `make calibration-report`):**
          Pure read-only CLI (`--ticker`, `--json`, `--as-of`) outputting portfolio Brier score,
          Brier Skill Score (`1 - brier / 0.25`), mean bias (`mean(p - outcome)`), hit rate, and
          probability-bucket calibration (`0–25%`, `25–50%`, `50–75%`, `75–100%`) with an explicit
          `low-N` banner while portfolio `n < 10`, plus a per-ticker breakdown (`resolved`,
          `open`, `overdue`, `brierScore`).
        - **`belief_gap.py` integration:** Include per-ticker `brierScore` and
          `resolvedPredictionCount` in `_build_epistemic_context()` and render
          `brier=<val> (n=<N>)` in `format_ticker_report()`.
    2. **Driver & EPS-checkpoint reconciliation (zero new hand-maintained files):**
        - Support optional backward-compatible fields `modeled_value`, `actual_value`, `unit` on
          `predictions[]` entries so resolved numeric predictions report signed `%` forecast error
          (`(actual - modeled) / |modeled|`) in `calibration_report.py`.
        - Audit `drivers.falsifiers[]` against `predictions[]` (flagging dangling IDs, open vs.
          resolved falsifiers, and driver-implied EPS vs. scenario EPS drift) and flag held tickers
          with zero `checkpoint:*` predictions (printing the `scenario_checkpoints --ticker <SYM>`
          command).
        - Wire `scripts/analysis/scenario_checkpoints.py` into `.agents/skills/thesis-update/SKILL.md`
          as a standard step on annual / major thesis updates.
    3. **Doc fix & retire `theme_timeline` (Option A — Prune):**
        - Fix `docs/fermat-pascal-kelly-system.md` §1.3 to remove the nonexistent `BayesianEngine`
          reference and accurately describe `computeBrierScore()` in `js/pages/analysis/bayes.js`.
        - Retire `scripts/analysis/theme_timeline.py`, delete
          `tests/python/test_theme_timeline.py`, remove `theme_timeline` generation from
          `scripts/analysis/sync_configs.py`, drop `"theme_timeline.json"` from
          `scripts/analysis/constants.py`, `.gitignore`, and `docs/fermat-pascal-kelly-system.md`
          §1.1, and update references in `tests/python/test_event_scanner.py`,
          `tests/python/test_sync_configs_history.py`, and
          `.agents/skills/implement-action-items/SKILL.md` (then run `scripts/sync_commands.py` /
          `make sync-check`).
- **Work-order breakdown:**
    - `WO-P2a` [done]: Created `scripts/analysis/calibration_report.py` (`make calibration-report`),
      added `brierScore` / `resolvedPredictionCount` to `scripts/analysis/belief_gap.py`, and added
      unit tests in `tests/python/test_calibration_report.py` + `tests/python/test_belief_gap.py`.
    - `WO-P2b` [done]: Wired `computeBrierScore()` (`js/pages/analysis/bayes.js`) into
      `buildDecisionSnapshot()` (`js/pages/analysis/decision.js`), added JS tests in
      `tests/js/pages/analysis/decision.test.js`, and wired `scenario_checkpoints.py` into
      `.agents/skills/thesis-update/SKILL.md` (+ `scripts/sync_commands.py`).
    - `WO-P2c` [done]: Fixed stale `BayesianEngine` doc in `docs/fermat-pascal-kelly-system.md`
      §1.3, retired `scripts/analysis/theme_timeline.py` and `tests/python/test_theme_timeline.py`,
      cleaned up all repo-wide references (`sync_configs.py`, `constants.py`, `.gitignore`,
      `test_sync_configs_history.py`, `test_event_scanner.py`,
      `implement-action-items/SKILL.md` + `sync_commands.py`, `fermat-pascal-kelly-system.md` §1.1),
      and removed gitignored `data/analysis/theme_timeline.json`.

### P3 — Structured Artifact & Session Provenance

- **Verified anchors & baseline (2026-12-08):**
    - `26` `decision_journal[]` entries across 6 tickers (`AEHR`: 3, `ANET`: 7, `CBRS`: 6,
      `GOOG`: 4, `PDD`: 4, `VT`: 2), all sharing 7 keys (`action`, `alternatives_rejected`, `date`,
      `expected_outcomes`, `review_date`, `shares_changed`, `situation`).
    - `10` ticker research reports exist under `docs/research/tickers/`; `6` existing journal
      entries (`AEHR` 2026-11-04, `ANET` 2026-10-28 & 2026-11-04, `CBRS` 2026-10-23, 2026-11-07 &
      2026-11-13) already cite a single `docs/research/tickers/*.md` file inside `situation` prose.
    - `js/transactions/terminal/handlers/analysis.js` prints `snapshot.text` as plain text via
      `appendMessage()`.
- **Locked Design Decisions (2026-12-08):**
    1. **Public-git vs. local-only provenance boundary:**
        - **Git-tracked (`data/analysis/<TICKER>.json` `decision_journal[]` and
          `valuation/evidence/*.jsonl`):** optional `artifact_path` (repo-relative `docs/...` Markdown path)
          and optional `thesis_commit` on `decision_journal[]` (`7–40` char lowercase git SHA;
          existing `thesis_commit_ref` in `valuation/evidence/*.jsonl` stays untouched for backward
          compatibility).
        - **Local-only in gitignored `.agents/state/session_index.json` (never committed):**
          `{ticker, date, artifact_path, agent_provider, session_id, resume_hint}` managed via
          `scripts/analysis/provenance.py` (`record` / `show` / `verify`, `make provenance`), keeping
          workstation session UUIDs out of the public repo while preserving one-command local
          session lookup.
        - **Backfill:** Populate `artifact_path` on the 6 existing journal entries whose
          `situation` prose already explicitly cites a `docs/research/tickers/*.md` file.
    2. **Schema & privacy validation rules:**
        - New fields remain optional and backward-compatible.
        - Enforce via `tests/python/test_evidence_jsonl.py` and new `tests/python/test_provenance.py`:
            - When `artifact_path` is present, it must start with `docs/`, contain no `..`, and
              exist on disk.
            - When `thesis_commit` is present, it must match `^[0-9a-f]{7,40}$`.
            - Privacy guard: reject any `session_id` or `agent_provider` keys inside git-tracked
              `data/analysis/*.json` or `valuation/evidence/*.jsonl`.
    3. **Terminal UI (`plot valuation`), `belief_gap`, & skills:**
        - `js/pages/analysis/decision.js` (`buildDecisionSnapshot`): resolve `latestArtifactPath`
          from the latest `decision_journal` entry carrying `artifact_path` (or `null`), expose
          `latestArtifactPath` on the snapshot object, and append a plain-text 4th line
          `Ref: <artifact_path>` to `snapshot.text` when non-null.
        - `scripts/analysis/belief_gap.py`: include `artifactPath` on
          `epistemicContext.latestJournal` and render it in `format_ticker_report()` when present.
        - `.agents/skills/thesis-update/SKILL.md` and `.agents/skills/deep-research/SKILL.md` (+
          `scripts/sync_commands.py`): instruct runs to record `artifact_path` on new
          `decision_journal[]` entries and optionally log local `session_id` via
          `scripts/analysis/provenance.py record`.
- **Work-order breakdown:**
    - `WO-P3a` [done]: Created `scripts/analysis/provenance.py` (`record` / `show` / `verify`,
      `make provenance`), backfilled `artifact_path` on the 6 matching journal entries in
      `data/analysis/{AEHR,ANET,CBRS}.json`, and added schema/privacy tests in
      `tests/python/test_provenance.py` + `tests/python/test_evidence_jsonl.py`.
    - `WO-P3b` [done]: Surfaced `latestArtifactPath` / `Ref: <artifact_path>` in
      `js/pages/analysis/decision.js` (+ `tests/js/pages/analysis/decision.test.js`) and
      `artifactPath` in `scripts/analysis/belief_gap.py` (+ `tests/python/test_belief_gap.py`).
    - `WO-P3c` [done]: Updated `.agents/skills/thesis-update/SKILL.md`,
      `.agents/skills/deep-research/SKILL.md` (+ `scripts/sync_commands.py`), and
      `docs/fermat-pascal-kelly-system.md` (§1.2, §1.3, §5).

### P4 — Deterministic Screening Funnel

- **Verified anchors & baseline (2026-12-08):**
    - Tracked universe is strictly manual: 4 holdings (`data/holdings_details.json`) plus 2 watchlist
      tickers (`data/analysis/watchlist.json`), with `scripts/analysis/sync_configs.py` pruning
      configs outside that union.
    - Existing industry theses (`docs/thesis/industry/ai-networking.md`,
      `docs/thesis/industry/cloud-ai-ecosystem.md`) already map core value-chain peers, and
      `yfinance` is already installed in `requirements.txt`.
- **Locked Design Decisions (2026-12-08):**
    1. **Candidate universe & cadence (`data/analysis/screener_universe.json`):**
        - Author-owned, git-tracked circle-of-competence list exempt from `sync_configs.py` pruning
          via `NON_TICKER_ANALYSIS_FILES` (`scripts/analysis/constants.py`), seeded with 3
          thematic buckets:
            - `ai_networking_silicon`: `AVGO`, `MRVL`, `NVDA`, `CSCO`, `CLS`, `COHR`, `LITE`, `GLW`,
              `AMD`, `TSM`, `ASML`
            - `hyperscale_cloud`: `MSFT`, `AMZN`, `META`, `ORCL`
            - `global_compounders`: `COST`, `BRK-B`, `BABA`, `JD`, `MELI`
        - Supports ad-hoc `--tickers SYM1,SYM2` override and automatically tags each candidate as
          `HELD` / `WATCHLIST` / `NEW` against `data/holdings_details.json` and
          `data/analysis/watchlist.json`.
        - On-demand CLI (`make screen`) only — never runs in nightly CI and never auto-mutates
          `watchlist.json` (human promotion into `watchlist.json` and `/deep-research` stays
          strictly gated).
    2. **Data provider & local cache:**
        - Uses existing `yfinance` (`Ticker.info`) with zero external API keys, fail-open per
          ticker.
        - Persists raw per-ticker snapshots in gitignored `.agents/state/screener_cache.json` (`24h`
          TTL; `--refresh` forces live fetch; `--offline` replays cached snapshots deterministically
          without network) and writes ranked output to gitignored
          `.agents/state/screener_candidates.json` (plus stdout table and `--json`).
    3. **Munger quality & fat-pitch scoring:**
        - **Hard inversion disqualifiers (`REJECT`):** `operatingCashflow <= 0`, fragile leverage
          (`netDebt / EBITDA > 3.5` when debt exceeds cash and EBITDA is positive), illiquid
          micro-cap (`avg_dollar_volume < 5_000_000` USD), or extreme valuation with weak growth
          (`forwardPE > 45` and `revenueGrowth < 0.15`).
        - **Quality Score (`0–100`, 4 QMJ pillars, 25 pts each):** Profitability (operating margin +
          ROE), Cash Conversion (FCF margin + FCF/OCF), Balance-Sheet Safety (net cash bonus / low
          net-debt-to-EBITDA), Growth Durability (`revenueGrowth`).
        - **Valuation / Fat-Pitch Score (`0–100`):** Forward P/E, EV/EBITDA, FCF yield
          (`FCF / EV`), and 52-week high drawdown.
        - **Buckets:** `FAT_PITCH` (no disqualifiers, `quality >= 65`, `valuation >= 60`),
          `QUALITY_WATCH` (no disqualifiers, `quality >= 65`, `valuation < 60`), `PASS` (no
          disqualifiers, `quality < 65`), `REJECT` (`>= 1` hard disqualifier, displayed with explicit
          red-flag codes).
    4. **Anki Circle-of-Competence seeding & DD-effort tiering (`scripts/analysis/anki_screener_seed.py`):**
        - Reuses `scripts/analysis/anki_prior.py` (`load_corpus`, `classify_bucket`, PageRank
          percentiles) fail-open to extract acronym-filtered ticker seeds (`>= 2` notes, `>= 1`
          consolidated note, or top-quartile PageRank) into gitignored
          `.agents/state/anki_screener_seeds.json` without writing private R2 data to git.
        - Scores every candidate as `WARM`, `PARTIAL`, or `COLD` (plus domain-hub spillover) and
          ranks `WARM > PARTIAL > COLD` **within** each financial bucket so low-DD-effort fat
          pitches surface first without overriding quality or price gates.
    5. **Composite centrality, CJK-safe extraction & deterministic graph-centroid domain
       resolution (`WO-P4e`):**
        - **Composite structural centrality (`max(PR_pct, degree_pct)` — shipped in `806820a8`):**
          Neutralizes directed-PageRank quantization plateaus and in-degree bias on long CJK prose
          fronts (which cite many concepts outgoing without being matched verbatim as incoming
          substrings), ensuring both canonical short-front terms and deep CJK first-principles
          prose cards qualify fairly as top-quartile structural hubs.
        - **ASCII-boundary ticker extraction (`806820a8`):** Uses
          `(?<![A-Za-z0-9])...(?![A-Za-z0-9])` so unspaced CJK+ticker mentions match while
          dropping un-whitelisted parenthesized `(ACRONYM)` matching so physics/math/networking
          acronyms in CJK prose do not create false-positive ticker seeds.
        - **Why static bucket `keywords` are retired (`WO-P4e`):** Static JSON keywords drift
          behind the live Anki deck, require manual bilingual guesswork, and flood every ticker in a
          bucket with the same broad `domain_guids`, inflating `graphScore` for unfamiliar tickers
          and washing out per-ticker `compute_holding_overlap()` (`ORTHOGONAL` vs.
          `CORRELATED:<SYM>`) distinctions.
        - **Two-tier deterministic graph-centroid resolver (`WO-P4e`):**
            - **Direct-first rule (zero cross-bucket pollution):** Tickers with `>= 1` direct Anki
              notes (and all `holding_neighborhoods`) walk 1–2 hops strictly from `direct_guids`,
              never mixing in bucket-wide seeds.
            - **Tier 1 — Peer-ticker 1-hop graph centroid (for 0-direct-note tickers):**
              Precompute each curated bucket's shared 1-hop Markov-blanket hubs across bucket peers'
              `direct_guids`, keeping consolidated/intermediate nodes linked to `>= 2` distinct peers
              (`PEER_CENTROID_MIN_PEERS = 2`), ranked deterministically by
              `(peer_count, centrality, pagerank, guid)` and capped at `PEER_CENTROID_TOP_K = 10`.
              Automatically language-agnostic (English, CJK prose, physics/math hubs) and strictly
              in-memory / gitignored (zero R2 privacy leakage).
            - **Tier 2 — Bounded BM25 fallback (only when both `direct_guids` and peer centroid are
              empty):** Run `anki_prior.score_groups()` using `yfinance` `industry` + `sector` (plus
              optional `keywords` override if present), filtered to `consolidated`/`intermediate`
              notes and capped at `DOMAIN_FALLBACK_TOP_K = 5`.
        - **Universe schema cleanup:** Remove hardcoded `keywords` arrays from
          `data/analysis/screener_universe.json` (keeping `keywords` optional in `_load_universe()`
          for ad-hoc cold-start buckets).
- **Work-order breakdown:**
    - `WO-P4a` [done]: Added `"screener_universe.json"` to `NON_TICKER_ANALYSIS_FILES`
      (`scripts/analysis/constants.py` + preservation tests in
      `tests/python/test_sync_configs_watchlist.py` and `tests/python/test_event_scanner.py`) and
      created `data/analysis/screener_universe.json`.
    - `WO-P4b` [done]: Created `scripts/analysis/screener.py` (`make screen` in `Makefile`,
      `--tickers`, `--bucket`, `--refresh`, `--offline`, `--no-anki`, `--json`, `--out`), added
      unit tests in `tests/python/test_screener.py`, and documented in
      `docs/fermat-pascal-kelly-system.md` (§1.1, §5).
    - `WO-P4c` [done]: Created `scripts/analysis/anki_screener_seed.py` for Anki `金融`-deck
      seeding and `WARM` / `PARTIAL` / `COLD` DD-effort ranking under `.agents/state/`.
    - `WO-P4d` [done]: Upgraded `scripts/analysis/anki_screener_seed.py` and
      `scripts/analysis/screener.py` with 1–2 hop PageRank graph competence (`graphScore`,
      `firstPrinciplesHits`) and holding-hub overlap (`ORTHOGONAL` / `CORRELATED:<SYM>`), and
      added 2-hop consolidated top-quartile PageRank **First-Principles Anchors** to
      `scripts/analysis/anki_prior.py` (`+ tests/python/test_anki_prior.py` and
      `.agents/skills/thesis-update/SKILL.md`).
    - `WO-P4e` [done]: Replaced hardcoded bucket `keywords` in
      `data/analysis/screener_universe.json` with `find_direct_ticker_guids()`,
      `build_peer_graph_centroid()`, and bounded `_bm25_domain_fallback_guids()` in
      `scripts/analysis/anki_screener_seed.py`; wired clean holding neighborhoods + per-bucket peer
      centroids in `scripts/analysis/screener.py`; updated synthetic tests in
      `tests/python/test_screener.py` and living spec in `docs/fermat-pascal-kelly-system.md` §5.
    - `WO-P4f` [done]: Replaced unbounded small-world BFS and Jaccard size-biased overlap with
      symmetric degree-dampened bounded expansion (`HOP1_MAX_NODES = 25`, `HOP2_MAX_NODES = 50`),
      hop-1 centroid transfer alignment (`seed_hop = 1`), and L2-normalized cosine holding overlap
      (`OVERLAP_CORRELATED_THRESHOLD = 0.08`), verified with synthetic unit tests and local graph
      diagnostics (`scripts/analysis/anki_screener_seed.py`, `tests/python/test_screener.py`,
      `docs/fermat-pascal-kelly-system.md`).
    - `WO-P4g` [done]: Added reusable privacy-safe `--diagnose` (`make anki-diag`), 30-day cached
      SEC `company_tickers.json` whitelist auto-refresh (`SEC_USER_AGENT` gated), and opt-in
      `yfinance.screen()` market-wide Munger pre-screen (`--market` / `make screen-market`)
      with industry-level peer graph centroids (`scripts/analysis/anki_screener_seed.py`,
      `scripts/analysis/screener.py`, `Makefile`, `tests/python/test_screener.py`,
      `docs/fermat-pascal-kelly-system.md`).
    - `WO-P4h` [done]: Fixed four live `make screen-market` bugs — expanded corporate/generic
      stopwords + word-boundary matching for `shortName` (`_company_name_matchers`), neutralized
      cross-currency `enterpriseValue` distortions (`financialCurrency != currency`), filtered
      illiquid 5-letter OTC `*F` ordinaries (plus `avgdailyvol3m > 500k`), and aligned table
      `cur+mkt` formatting (`scripts/analysis/anki_screener_seed.py`, `scripts/analysis/screener.py`,
      `tests/python/test_screener.py`, `docs/fermat-pascal-kelly-system.md`).
    - `WO-P4i` [done]: Automated public weekly screening (`data/analysis/screener_public.json` via
      `.github/workflows/screener-sync.yml` with `--no-anki --public-out`, stripping all private Anki
      fields), added `/terminal/` `stats screen [fat|watch|all|<SYM>]` (`screenerSummary.js`,
      `stats.js`, `help.js`, `constants.js`), and made `--market` default in `make screen`.

### P5 — Broker Trade Import & Holdings Reconciliation

- **Verified anchors & baseline (2026-12-08):**
    - Trades are recorded manually via `./bin/holdings buy/sell`
      (`scripts/portfolio/manage_holdings.py`), with `scripts/twrr/watch_transactions.py` polling
      `data/transactions.csv` and `data/split_history.csv` to rerun `make twrr-refresh`.
      `manage_holdings.py` uses moving weighted-average cost, keeps the remaining average unchanged
      on sells, supports fractional shares with `Decimal`, and rounds persisted average prices to
      six decimal places. That is only the manual CLI's current behavior: the owner confirms that
      historical broker sells used specific tax-lot dispositions, so weighted-average disposal is
      not a valid assumption for historical replay.
    - TWRR `step01` accepts only `Buy`/`Sell`; `step02` adjusts every trade strictly before a split
      date; `step04` derives share counts; `step05` treats every non-zero-priced buy/sell as an
      external cash flow. Thus a DRIP row at a real reinvestment price would currently inflate
      contributions, while a zero-priced transfer would destroy average-cost provenance.
    - `calculate_ratios.calculate_holdings()` independently replays split-adjusted shares but merges
      `average_price` from `holdings_details.json` without checking equality. `step_validate.py`
      checks only the aggregate historical/live seam at a coarse 10% tolerance, so per-ticker share
      and cost drift can pass silently.
    - A read-only Decimal replay probe against the live ledger found all four current positions
      within `0.00001` share of `holdings_details.json`, plus five closed positions with negative
      dust no larger than `0.00084` share. Its average-cost differences are explained by the probe's
      incorrect moving-weighted-average disposal assumption: the actual sells consumed specific tax
      lots, but `transactions.csv` records no lot allocations. Historical average cost is therefore
      **indeterminate from the existing CSV**, not evidence that `holdings_details.json` is wrong.
      The default gate therefore anchors current aggregate cost directly from `holdings_details.json`
      and labels earlier lot-level history indeterminate; repository-only inference is optional
      granularity, never a backfill requirement.
    - Yahoo Finance stock-actions cross-check (retrieved 2026-12-08): ANET `4:1` on `2021-11-18`
      and `2024-12-04`, and NVDA `4:1` on `2021-07-20` plus `10:1` on `2024-06-10`, agree with
      `split_history.csv`. SCHD is `3:1` on `2024-10-11` in Yahoo versus `2024-10-10` locally;
      VT has dividend rows but no split rows. Yahoo is therefore an advisory cross-check, not an
      authority that may silently rewrite corporate-action dates.
- **Locked Design Decisions (2026-12-08):**
    1. **Repository-only history; broker import is implemented for future transactions only:**
        - The default implementation uses only `transactions.csv`, `split_history.csv`, and
          `holdings_details.json`. **No brokerage statement re-import, open-lot document collection,
          or account-by-account migration is required.** Existing transactions supply observed
          dates, sides, quantities, and prices; splits supply adjustment events; current holdings
          supply the accepted share and total-cost anchor.
        - Every result carries a fidelity label: `OBSERVED` for source fields, `DERIVED_EXACT` for
          share/cash-flow arithmetic, `INFERRED` for mathematical lot allocations, and `ESTIMATED`
          for aggregate-lot disposals. Improving fidelity must never mean presenting an inference
          as recovered brokerage fact.
        - Broker import is still implemented, but only for executions **strictly after a recorded
          per-account activation watermark**. Older rows are ignored as history and can never
          rewrite the historical ledger or anchor. Future imported acquisitions/dispositions become
          `OBSERVED`; historical `INFERRED`/`LEGACY_AGGREGATE` state remains untouched and naturally
          runs down through future sales.
        - Raw statements, account identifiers, parsed payloads, source IDs, backups, and receipts
          remain local-only under `.agents/state/broker_imports/`, are never sent to an LLM or
          network service, and use synthetic committed fixtures only.
        - Future-transaction import is local CLI-only and dry-run by default. Explicit apply writes
          only after parsing, duplicate review, watermark checks, and reconciliation against
          temporary outputs pass; it never auto-commits, pushes, re-baselines history, or invokes
          the TWRR network pipeline itself.
    2. **Future-transaction import formats and deterministic identity:**
        - Initial adapters: **IBKR Flex XML** (`Trade`, `CorporateAction`, `CashTransaction`, and
          position snapshots), **OFX 2.x XML** investment-statement transactions plus `INVPOSLIST`,
          and **generic CSV only through an explicit saved column mapping**. Arbitrary CSV header
          guessing and OFX 1.x SGML are rejected with actionable errors rather than parsed
          heuristically.
        - Normalize into an internal event containing broker/account alias, source event ID,
          execution timestamp, canonical symbol, event kind, signed side, quantity, execution
          price, total fees, currency, acquisition lot ID, per-lot disposition quantities, and
          source fingerprint. XML parsing rejects DTD/entity declarations and never fetches
          external schemas.
        - Deduplicate first by `(broker, account_alias, source_event_id)` in local receipts, then
          adopt legacy rows through a SHA-256 canonical-event **multiset** fingerprint. Multiset
          counts preserve two genuinely identical fills; a boolean hash must not collapse them.
          Ambiguous duplicates are quarantined for review, never silently dropped.
        - Only USD events are initially importable. Non-USD rows, missing broker symbols, and
          unmapped CUSIP/ISIN identifiers block apply; there is no implicit FX conversion or
          ticker lookup. Trade/execution date, not settlement date, enters the ledger.
    3. **Backward-compatible ledger extension for cash and specific-lot semantics:**
        - Keep the existing five CSV columns and add optional `Fee`, `Cashflow Type`, `Lot ID`, and
          `Lot Allocations` columns. `Fee` is a non-negative USD total of commissions, taxes, and
          transaction charges; blank legacy fees mean zero. `Cashflow Type` is `External` (blank
          legacy default) or `Internal` (DRIP, transfer, or corporate-action cash-in-lieu).
        - Every new acquisition lot carries a stable pseudonymous `Lot ID`, generated from the
          source event ID when available or from the canonical buy row plus occurrence index when
          not. The broker transaction ID is therefore optional; users see only a short hash.
        - For a new sell, the interactive CLI displays candidate open lots (short ID, acquisition
          date, remaining quantity, unit cost, and holding period) and supports splitting across
          lots. Non-interactive use requires explicit allocations or a configured default rule.
          Every sell stores semicolon-separated `lot_id:quantity` entries in `Lot Allocations`,
          fully allocated with no oversell. Blank legacy allocations mean **unknown**, never
          weighted-average or FIFO by implication.
        - `step01` parses and validates these fields; `step05` computes external buy cash flow as
          `-(quantity * price + fee)` and external sell cash flow as
          `quantity * price - fee`, while internal events contribute zero. Preserve the legacy
          zero-price cash-flow exemption. `step02`/`step04` continue to consume only side,
          quantity, symbol, and date.
        - Buy fees enter the acquisition lot's total cost; sell fees affect proceeds but not the
          remaining lots. `Executed Price` remains the actual fill price—fees are never folded into
          it. No account IDs, raw broker source IDs, or raw currency metadata enter public CSV;
          only pseudonymous lot IDs and their quantities are added.
    4. **Decimal tax-lot replay, explicit tolerances, and a current-cost anchor:**
        - `scripts/portfolio/reconcile_holdings.py` uses `Decimal` end to end (no binary floats) and
          original CSV row number as the deterministic tiebreaker for same-day trades. Each buy,
          DRIP, or incoming transfer creates a lot; each sell consumes its explicitly allocated
          quantities from those lots. A partial sale leaves the lot's unit cost unchanged, while
          the ticker's displayed average is `sum(open_lot_total_cost) / sum(open_lot_quantity)`.
        - Before a split's first post-split trading date, every open lot's quantity is multiplied
          and per-share cost divided by the ratio; total lot cost is unchanged. Specific-lot sells
          can therefore change the remaining ticker average, unlike the old weighted-average probe.
        - Active-position share tolerance is `0.0001` share per ticker. An absent closed position
          accepts replay dust up to `0.01` share (matching TWRR's existing held-position floor);
          anything more negative than `-0.01`, any true oversell, or a non-dust missing/extra
          position is an error. Average-cost tolerance is
          `max(0.0001 USD/share, expected_average * Decimal("1e-8"))`; calculations never round
          mid-replay.
        - Generate one git-reviewed `data/holdings_reconciliation_baseline.json` directly from the
          existing `holdings_details.json`: one `LEGACY_AGGREGATE` opening lot per ticker with its
          current shares and total cost. This is the default Schwab consolidation path and requires
          zero historical sold-lot documents. The anchor records an as-of date, transaction and
          split-history prefix counts plus canonical hashes, and each opening lot's pseudonymous ID,
          quantity, and total cost. Append-only future events keep it valid; editing either prefix
          makes it stale. CI replays forward from the anchor and strictly checks shares; average
          cost is exact for known lots and explicitly estimated for aggregate-pool disposals.
        - New purchases always create separately tracked lots. A sale allocated to a
          `LEGACY_AGGREGATE` lot consumes that pool at its average unit cost and is labeled
          `ESTIMATED`: portfolio shares and aggregate average-cost bookkeeping remain consistent,
          but the allocation is not tax-lot truth. Optional inference may subdivide the aggregate
          into candidate open lots while preserving its exact total quantity and cost; future
          imported transactions add observed lots alongside it. No historical open-lot import or
          replacement is part of P5. Full-history replay over unallocated legacy sells reports cost
          as indeterminate. Re-baselining is never an importer side effect or an automatic fix for
          a red gate.
        - **Repository-only lot inference improves granularity without claiming recovery.** The
          solver consumes only existing buy/sell rows, splits, and current holdings. Allocation
          variables must satisfy sell quantities, chronological per-lot inventory, splits, current
          shares, and current total cost. Constraint solving enumerates feasible allocations;
          integer optimization or Bayesian ranking can prefer sparse specific-lot choices, broker-
          like disposal rules, holding-period/tax behavior, and stable candidates across objective
          perturbations. No additional statements are required.
        - Current shares plus one current average price provide only two aggregate constraints and
          normally admit many solutions. Report candidate count, feasible cost interval, heuristic
          score, and sensitivity—not a unique recovery or uncalibrated probability. Fitting current
          average is not independent validation. Inferred open lots may drive CLI suggestions and
          portfolio analytics, but remain `INFERRED`, never become tax-lot truth, and are not used
          to prove reconciliation accuracy. The aggregate anchor always remains a valid fallback.
    5. **Corporate actions, dividends, DRIP, and Yahoo's limited role:**
        - `Split Date` means the **ex-date / first post-split trading date**, because `step02`
          adjusts trades strictly before it. Audit the SCHD `2024-10-10` versus Yahoo
          `2024-10-11` discrepancy before enabling the gate; no trade exists on that boundary in
          the current ledger, but the convention still needs a regression fixture.
        - Forward and reverse splits live only in `split_history.csv`, deduplicated by
          `(symbol, ex_date, ratio)`. Broker rows may propose a reviewed split edit; Yahoo
          `Ticker.actions` is an optional on-demand secondary check only, never a nightly/CI
          dependency and never an automatic writer. Yahoo dividend history is not a source for
          broker cash amounts, execution prices, fees, taxes, or DRIP fills.
        - Ordinary cash dividends create no stock-ledger row. DRIP creates a new acquisition lot
          through a `Buy` at the broker's actual reinvestment price with `Cashflow Type=Internal`;
          split/corporate-action fractional cash-in-lieu creates an `Internal` sell allocated to
          the affected lot at actual proceeds. This keeps TWRR contributions and remaining-lot
          cost correct.
        - Incoming transfers must preserve their original lot IDs, acquisition dates, quantities,
          and carried-over basis. Transfers lacking that lot detail, mergers, spin-offs, ticker
          changes, and other complex corporate actions are quarantined for manual review. No zero-
          priced buy may invent basis. Tax optimization, wash-sale/tax advice, and cash-dividend
          total-return accounting are explicit non-goals; specific-lot accounting is in scope.
    6. **Read-only repository gate and failure-closed future apply:**
        - Add `make reconcile-holdings` for the deterministic repository-only report, fidelity
          labels, and JSON diagnostics; future imported transactions add observed fields without
          introducing a historical-import dependency. Wire the anchored gate into both
          `make precommit` (therefore CI) and `make twrr-validate` before generated outputs can be
          committed. Importers and Yahoo checks never run in CI.
        - Apply stages transaction, split, and holdings-projection changes in temporary files,
          reruns reconciliation, then uses same-directory atomic replacement with local backup /
          rollback across the multi-file write. Any unsupported event, negative position, stale
          baseline, or post-apply mismatch aborts without publishing partial state.
- **Work-order breakdown:**
    - `WO-P5a` [done]: Build the pure Decimal tax-lot replay/read-only report in
      `scripts/portfolio/reconcile_holdings.py`; add fixtures for specific-lot and partial-lot
      sells, fractional fills, repeated identical fills, same-day ordering, forward/reverse splits,
      split-date boundary trades, unallocated legacy sells, dust, lot oversells, and extra/missing
      positions in `tests/python/test_reconcile_holdings.py`.
    - `WO-P5b` [done]: Add optional `Fee`, `Cashflow Type`, `Lot ID`, and `Lot Allocations`
      handling to TWRR `step01`/`step05` and `manage_holdings.py`; add the interactive candidate-
      lot prompt and non-interactive allocation flags, generate stable internal lot hashes, and
      create the `LEGACY_AGGREGATE` anchor directly from existing holdings. Extend tests with
      external, internal, fee-bearing, aggregate-lot estimated sells, stale-anchor, and
      indeterminate-legacy-cost cases.
    - `WO-P5c` [done]: Implement deterministic repository-only lot inference with hard
      quantity/inventory/split/current-cost constraints, ranked candidate open-lot decompositions,
      feasible intervals, fidelity labels, and sensitivity analysis. Evaluate against synthetic
      known-lot histories; prove determinism, exact preservation of current aggregate cost, and
      graceful fallback when candidates are non-unique. No brokerage files or network are inputs.
    - `WO-P5d` [done]: Add split proposal/deduplication across open lots, ordinary-dividend
      exclusion, new-lot DRIP and lot-allocated cash-in-lieu internal events, and the optional
      cached Yahoo actions cross-check. Cover ANET/NVDA agreements, the SCHD date discrepancy,
      reverse splits, and quarantined complex actions; default reconcile/inference paths stay
      offline.
    - `WO-P5e` [done]: Wire `make reconcile-holdings`, `make precommit`, and
      `make twrr-validate`; update `docs/data/twrr-data-pipeline.md` and CLI help. Prove the complete
      migration runs from existing repository files alone, inferred output preserves current
      holdings cost, aggregate fallback needs no prompt, and a deliberate share mismatch fails.
    - `WO-P5f` [done]: Implement `scripts/portfolio/import_broker_trades.py`
      with per-account activation watermarks, normalized acquisition/disposition events, local-only
      receipts, source-ID + multiset dedupe, redacted dry-run diagnostics, and failure-closed staged
      apply/rollback. Test repeated imports, boundary and pre-activation rows, identical legitimate
      fills, ambiguous duplicates, missing lot allocations, unsupported currencies, and write
      failures without real statements.
    - `WO-P5g` [done]: Add IBKR Flex, OFX 2.x, and explicitly mapped CSV adapters with
      synthetic fixtures. Cover execution-vs-settlement dates, post-activation position snapshots
      and as-of dates, broker closed-lot/disposition records, pseudonymous lot mapping, symbol mapping,
      fees, fractional quantities, DTD/entity rejection, malformed rows, and unsupported OFX 1.x /
      ambiguous CSV fail-closed behavior.
    - `WO-P5h` [done]: Extend the importer with post-activation broker
      corporate actions and observed acquisition/disposition lots; prove repeated import is a no-op,
      pre-activation corporate actions never rewrite history, and new observed lots coexist with
      inferred/aggregate history without changing its anchored shares or total cost.

### WO-P6 [done] — Read-only per-sale LP/MILP lot inference

- **Motivation and boundary:**
    - WO-P5c applies one ticker-wide disposal rule (`fifo`, `lifo`, `hifo`, `lofo`, or pro-rata) to
      every legacy sell. It therefore cannot represent actual specific-lot behavior that varies by
      sale. The 2026-12-08 read-only live probe found no acceptable match for ANET, GOOG, PDD, or VT;
      all four correctly remained `AGGREGATE_ESTIMATE`.
    - Replace the ticker-wide rule search with a deterministic per-sale constrained optimizer. Monte
      Carlo may remain a cross-check, but it is not the primary solver: sampling cannot prove
      feasibility, optimality, or the feasible cost interval.
    - The first implementation is read-only and offline. It consumes only existing repository files,
      writes no ledger/baseline/holdings changes, does not run in TWRR/CI, and never promotes an
      optimized allocation to brokerage tax-lot truth. Observed explicit allocations remain fixed.
    - No solver dependency is assumed by this design. Audit installed/back-end options and obtain
      owner approval before adding a dependency; every solver call has explicit time, node/iteration,
      solution-count, and memory limits with a deterministic fallback report on exhaustion.

- **Terminal-share linear model (per ticker):**
    - Convert every buy-lot quantity `Q[b]` and legacy-sell quantity `Q[s]` into terminal-share
      equivalents using the cumulative forward/reverse-split factors between the event and the
      anchor date. Total lot basis is unchanged by splits, so each lot has constant terminal-share
      unit cost `c[b] = total_basis[b] / Q[b]`. Buy fees included in the ledger enter `total_basis`;
      sell fees affect proceeds, not remaining basis.
    - For every unallocated legacy sell `s` and earlier acquisition lot `b`, define continuous
      `x[s,b] >= 0` as the terminal-share-equivalent quantity consumed. Later lots and same-day rows
      after the sell have `x[s,b] = 0`; explicit observed allocations are constants, not variables.
    - Hard constraints:
        - Full disposal: `sum_b x[s,b] = Q[s]` for every legacy sell.
        - Chronological inventory: for every lot and every event prefix, cumulative consumption from
          that lot is `<= Q[b]`; a lot cannot be oversold at an intermediate date even if later
          splits or purchases make the final aggregate feasible.
        - Final shares: `sum_b Q[b] - sum_s Q[s] = anchored_shares` after including fixed
          acquisitions/dispositions. This is normally redundant with the observed share ledger but
          remains an explicit model invariant.
        - Remaining cost: `C(x) = sum_b c[b] * (Q[b] - sum_s x[s,b])`, including unchanged
          unallocated lots and fixed observed events.
    - Represent the brokerage basis as an interval `[C_anchor_low, C_anchor_high]`, derived from the
      displayed average-price precision and share quantity, rather than an infinitely exact target.
      Basis adjustments absent from the CSV (wash sales, unsupported corporate actions, undocumented
      fees) can make the interval unreachable; the solver must report that instead of forcing a fit.

- **Solve sequence and identifiability:**
    1. **Feasible envelope:** minimize and maximize `C(x)` under the hard constraints. If the anchor
       interval does not intersect the feasible envelope, return `INFERENCE_ANCHOR_MISMATCH` and
       retain the aggregate fallback.
    2. **Closest fit:** minimize absolute distance from `C(x)` to the anchor interval using linear
       under/over deviation variables. This is an LP; squared error adds no statistical meaning when
       each ticker has only one current aggregate-cost anchor.
    3. **Near-optimal set:** freeze the achieved cost tolerance and solve a bounded, deterministic set
       of alternative objectives. For material sell/lot pairs, re-solve selected `min/max x[s,b]`
       queries to obtain allocation bounds. A continuous feasible polytope can contain infinitely
       many solutions, so report ranges and representative solutions—not a misleading finite
       "candidate count".
    4. **Stability:** perturb the anchor within its rounding interval and replay the bounded solves.
       Report per-lot min/max allocations, unchanged allocation fraction, cost residual, feasible
       envelope, and sensitivity. Exact cost equality establishes feasibility only, never uniqueness
       or independent validation.
    5. **Optional sparsity:** only after the LP result is understood, MILP may introduce binary
       `y[s,b]` with `x[s,b] <= Q[s] * y[s,b]`. Lexicographically preserve the accepted cost tolerance,
       then minimize `sum y[s,b]` to prefer fewer sell/lot pairs. Sparsity is a presentation heuristic,
       not evidence of actual broker behavior; resource exhaustion returns the LP result unchanged.

- **Read-only report contract:**
    - Include model version, canonical input hashes, ticker, solver/backend, deterministic settings,
      resource limits and termination reason, anchor interval, feasible cost envelope, best residual,
      representative `INFERRED` allocations, per-lot allocation bounds, stability metrics, and issues.
    - Full share-count/allocation reports default to gitignored `.agents/state/lot_inference/`; stdout
      summarizes status and cost distances. No raw statement data, account identifiers, network calls,
      automatic migration, re-baseline, commit, or push is involved.
    - The ordinary `make reconcile-holdings` / `make twrr-validate` pro-rata gate remains unchanged.
      A separate future reviewed-migration work order is required before any inferred allocation can
      be written to the ledger.

- **Acceptance tests:**
    - A synthetic history with different disposal rules on different sells is feasible and matches its
      known final cost even though every ticker-wide WO-P5c rule fails.
    - Full-disposal, intermediate-inventory, same-day row-order, forward/reverse-split, fractional-
      quantity, buy-fee, and fixed observed-allocation fixtures cannot oversell or change basis.
    - An underdetermined fixture reports non-trivial allocation bounds and multiple representative
      optima; tests never assert that the generating allocation was uniquely recovered.
    - An anchor below/above the feasible envelope returns `INFERENCE_ANCHOR_MISMATCH` and
      `AGGREGATE_ESTIMATE`; anchor-rounding interval edges classify correctly.
    - Identical inputs and limits produce byte-identical reports across repeated runs. Solver timeout/
      node/memory exhaustion produces a bounded partial report and leaves every input hash unchanged.
    - ANET/GOOG/PDD/VT live probes are diagnostic only (no golden inferred lots): assert valid model
      construction, finite bounded output, and no file writes, never that an exact match must exist.

- **Backend audit (2026-12-08, no installation performed):**
    - No LP/MILP backend is installed or declared in this repository. Current candidates were audited
      against Python 3.11 compatibility, wheel/runtime footprint, dependency risk, and the eventual
      LP + optional MILP path.
    - **Recommended: `highspy==1.16.1`.** It supports Python `>=3.9`, has an approximately `2.2 MiB`
      macOS arm64 wheel, exposes HiGHS LP/MIP through one small Python wrapper, and its `numpy` runtime
      dependency is already present transitively through pandas. Pin the exact version so report output
      records a stable backend; set solver time/random/parallel options explicitly.
    - **Viable but heavier: `scipy==1.17.1`.** The Python 3.11-compatible wheel is approximately
      `19.4 MiB`; SciPy 1.18 has already dropped Python 3.11, creating a future upgrade ceiling. Use
      only if a broader SciPy dependency is wanted for unrelated numerical work.
    - **Not recommended:** OR-Tools 9.15 is approximately `20.9 MiB` with five runtime dependencies;
      Python 3.11-stable PuLP is an older 3.3.x line with solver-packaging extras; CVXPY brings a
      multi-solver modeling stack we do not need.
    - A dependency-free min-cost-flow implementation is theoretically possible because the model is a
      transportation network, but the repository would then own solver numerical correctness,
      performance, timeout behavior, and MILP extension. Keep it as a fallback idea, not the primary
      WO-P6b backend.
    - **Approval gate:** Resolved 2026-12-08 — the owner approved adding `highspy==1.16.1` to
      `requirements-dev.txt` (development-only; the TWRR runtime does not install it), and the
      backend was installed and verified in `venv`.

- **Work-order breakdown:**
    - `WO-P6a` [done]: Built and independently verified the terminal-share event/model transformer in
      `scripts/portfolio/lot_lp_model.py`; added synthetic full-disposal, chronological-inventory,
      split-boundary/reverse-split, fractional-quantity, buy-fee, fixed-allocation, failure-closed, and
      deterministic-report fixtures in `tests/python/test_lot_lp_model.py` without selecting a solver
      backend.
    - `WO-P6b` [done]: Implemented bounded LP feasible-envelope (min/max remaining cost) and
      closest-fit solves in `scripts/portfolio/lot_lp_solver.py` on the approved `highspy==1.16.1`
      backend, with deterministic options (`random_seed=0`, one thread, logging off, 5 s time limit),
      three bounded solves per ticker, Decimal revalidation of disposal/inventory/bound feasibility,
      and machine-readable reports that label `INFERRED` only when shares match and the anchor
      residual is within one cent; otherwise the report retains `AGGREGATE_ESTIMATE` semantics.
      Ten synthetic fixtures in `tests/python/test_lot_lp_solver.py` cover varying-per-sale
      histories, underdetermined allocations, out-of-envelope anchors, fixed allocations,
      forward/reverse splits, missing-backend and build-error fallbacks, and deterministic
      serialization. A per-lot inventory-filtering regression (sell demand must pool across lots)
      was found by the live probe and locked by test. Read-only live probe (2026-12-08): GOOG is
      `INFERRED` (anchor cost 186,632.50 inside the feasible envelope [186,595.38, 186,668.49]);
      ANET, PDD, and VT stay `AGGREGATE_ESTIMATE` with the brokerage anchor 3,037.26 below,
      0.56 above, and 9.60 below their respective feasible envelopes — recorded buy basis in the
      ledger cannot reproduce the brokerage basis exactly, which the design reports instead of
      forcing a fit.
    - `WO-P6c` [done]: Implemented read-only diagnostics in
      `scripts/portfolio/lot_lp_diagnostics.py` on top of an accepted WO-P6b
      solve: five representative solutions (min-cost, max-cost, closest-fit,
      and both anchor rounding edges) with positive per-pair allocations;
      min/max allocation bounds for material pairs (>= 1% of the sell, capped
      at 128 pairs, ranked by representative allocation) under the achieved
      cost frozen to +-1 cent; per-lot remaining-quantity bounds; an unchanged
      allocation fraction measured against the cost-free share width
      (`cost_tolerance / min_unit_cost_gap`, none when lots share a unit
      cost); and anchor-edge sensitivity points. Every solve is a fresh,
      bounded, deterministic LP; truncation and solve counts are reported.
      Eight synthetic fixtures in `tests/python/test_lot_lp_diagnostics.py`
      cover underdetermined and degenerate bounds, deterministic truncation,
      out-of-envelope anchors, skip paths, missing backend, and serialization.
      Read-only live probe (2026-12-08): GOOG `INFERRED` with
      unchanged_fraction 1.0 (the anchor-exact allocation is fully determined
      given the recorded ledger); PDD unchanged_fraction 1.0 but the anchor
      stays 0.56 above the feasible envelope; ANET (4.9% unchanged) and VT
      (52.1% unchanged, 1498 pairs truncated) retain large near-optimal sets
      and anchors outside the envelope. VT diagnostics take ~42 s offline
      under the 128-solve cap; the probe remains offline-only with no CLI,
      ledger, or CI wiring.
    - `WO-P6d` [done]: Evaluated MILP sparsity in
      `scripts/portfolio/lot_lp_sparsity.py` against the live read-only
      probes. Binary gating variables `y[s,b]` with `x[s,b] <= upper_bound *
y[s,b]` minimize active pairs while lexicographically freezing the
      achieved remaining cost to +-1 cent; time limits, infeasible freezes,
      and cost-tolerance violations all fall back to the LP representative
      unchanged. Verdict: **rejected as a default presentation path**. LP
      closest-fit vertices are already near-minimal on real data — GOOG
      4→4 pairs (0.01 s, optimal), PDD 3→3 (0.01 s, optimal), VT 27→25
      (0.69 s, optimal) — and ANET's 29→21 improvement (27% fewer pairs)
      could not be proven optimal within the 30 s deterministic limit
      (7.1% MIP gap on the incumbent). The module and its six synthetic
      fixtures remain as tested, opt-in evaluation artifacts with no
      diagnostics/CI wiring; sparsity stays a presentation heuristic, not
      evidence of actual broker behavior.
    - **One-off ANET 600 s probe (2026-12-08, implementation unchanged):** with a 600 s budget HiGHS
      proved optimality in ~82 s — 20 active pairs (MIP dual bound 19.998125, gap 0.00996%),
      31% fewer than the LP closest-fit vertex (29) and one fewer than the 30 s incumbent (21).
      The proven sparse allocation sits exactly at the +0.01 cost-freeze edge; its Decimal-recomputed
      deviation is 0.010000005953 (5.95e-9 beyond tolerance, float noise at the constraint
      boundary), so the library's failure-closed cost validation correctly rejected it and kept the
      LP representative. Conclusion: the 30 s default is conservative but the model is solvable at
      modest budgets; no default change was requested or made. Raw reports live in gitignored
      `.agents/state/lot_inference/anet_sparse_600s.json` and `anet_sparse_600s_raw.json`.

### Explicit Non-Goals (2026-12-08 Audit)

- Keep Git-tracked JSON/JSONL/Markdown and Parquet for core research state instead of migrating to
  SQLite (only consider gitignored local SQLite under `.agents/state/` or `~/.cache/` if P4 screens
  thousands of tickers).
- Keep GitHub Actions for scheduled pipelines rather than local OS schedulers (close reliability
  gaps via P1 alerting).
- Keep stateless, file-backed agent execution (`docs/agentic-harness-architecture.md`) for
  substantive updates; use P3 `session_id` links for auditability rather than resuming long
  multi-turn chats.
- Keep CLI-first agent tools rather than building an MCP server unless non-shell GUI clients are
  introduced.
- Treat holdings privacy (raw share counts / `data/transactions.csv` in git vs. normalized
  weights-only export) as a standalone policy choice outside P1–P5.

---

## Loop-Engineering Follow-Up (2026-12-09 Audit)

A practitioner synthesis (_Loop Engineering for Self-Improving Hedge Funds_, v1.0) frames
autonomous trading around six primitives (automation, skill, state, verifier, worktree, and
connector) and a five-stage maker–checker loop. Because this repo runs a **concentrated, 5-year
Fermat–Pascal–Kelly fundamental engine** (`docs/fermat-pascal-kelly-system.md`) rather than an
intraday systematic desk, its control-loop architecture applies directly while its high-turnover
trading mechanics are **explicit non-goals**:

- **No autonomous MCP broker execution or 1-minute flatten-all kill switch:** Consistent with
  `docs/fermat-pascal-kelly-system.md` §5, position exits stay thesis- and calibration-driven via
  Gate 1 (`thesis_intact_probability`) and `calibration_report.py`, with trade execution strictly
  human-gated.
- **No hourly LLM signal loops:** Clock-driven hourly maker/checker cycles burn roughly \$40–\$90/day
  and induce narrative churn on multi-year theses; triggers remain event-driven (SEC filings,
  Gate 2 zone flips, or overdue predictions).
- **No 1,000-trade backtest-Sharpe overfitting:** With a 4–6 position concentrated book,
  statistical rigor comes from quarterly micro-checkpoints and Newey–West factor attribution rather
  than trade-level backtests.

| Item | Domain           | Focus                                                                          | Priority | Status      |
| ---- | ---------------- | ------------------------------------------------------------------------------ | -------- | ----------- |
| L1   | Agentic System   | Blind Checker pass & deterministic thesis verification gate (`/thesis-update`) | High     | Implemented |
| L2   | Agentic System   | Event-driven pre-research triage loop (without auto-trading)                   | Medium   | Implemented |
| L3   | Agentic System   | Structured cross-ticker investment lessons ledger (separate from `/retro`)     | High     | Implemented |
| L4   | Agentic System   | Comprehension-debt defense, weekly Curiosity Budget & risk-monitor isolation   | High     | Proposed    |
| L5   | Valuation & Risk | High-cadence falsifiable checkpoints for small-N calibration                   | High     | Implemented |
| L6   | Valuation & Risk | Verification-debt & rot closure (calibration -> sizing & quarterly gate audit) | High     | Implemented |
| L7   | Valuation & Risk | End-to-end decision -> trade -> factor attribution join key                    | Medium   | Implemented |
| L8   | Valuation & Risk | Discrete `macroState` stress tests & portfolio drawdown / alpha-decay alert    | Medium   | Implemented |

### Agentic System Improvements (L1–L4)

- **`L1` — Blind Checker Pass & Deterministic Thesis Verification Gate for `/thesis-update`:**
    - **Baseline (2026-12-09):** `/deep-research` already runs a fresh-context confirm pass, whereas
      routine `/thesis-update` and `/thesis-update <SYM> gap` execute single-agent inline (the maker
      grades its own edits). Live `scripts/analysis/calibration_report.py` output shows `ANET` at
      `+28.3%` overconfidence bias (`Brier = 0.2708`, worse than the `0.25` coin-flip baseline) and
      `-12.2%` drift between its base driver build (`driverEPS = 7.49`) and scenario EPS
      (`scenEPS = 8.53`).
    - **Proposal:** Add a blind Checker subagent step to `.agents/skills/thesis-update/SKILL.md`
      with zero exposure to maker prose—passing only the JSON diff, `belief_gap` output,
      `calibration_report` bias, `filings_adapter verify` spans, and `data/analysis/risk_policy.json`—backed
      by a proposed deterministic thesis verifier script enforcing hard inequalities:
        - `|driverEPS - scenEPS| / scenEPS <= 0.05` (blocks silent driver-to-scenario drift).
        - Every `prob`, `epsCagr`, or `exitPe` change cites an active `valuation/evidence/*.jsonl` record with
          a primary-source locator (`verify >= 0.60` for SEC claims).
        - Every held ticker carries active `checkpoint:*` predictions.
        - `data/analysis/risk_policy.json` and `position.constraints.maxWeight` remain untouched
          during routine thesis updates.
    - Track checker rejection/revision rate over time; a 0% rejection rate indicates checker
      looseness rather than maker perfection.
    - **Implemented (2026-12-09):** Added `scripts/analysis/verify_thesis.py` (`make verify-thesis`,
      `check` / `record` / `stats`, `tests/python/test_verify_thesis.py`) enforcing all deterministic
      hard gates plus `CALIBRATION_OVERCONFIDENCE` warnings and local verdict telemetry in
      `.agents/state/checker_verdicts.jsonl`, and wired the Blind Checker pass into
      `.agents/skills/thesis-update/SKILL.md` (Step 4).

- **`L2` — Event-Driven Pre-Research Triage Loop (Without Auto-Trading):**
    - **Baseline:** `.github/workflows/analysis-sync.yml` (`event_scanner.py` + `risk_alerts.py`)
      surfaces transitions (such as `CAP_BREACH:ANET` in `data/analysis/alerts.json`) to the
      rolling GitHub Issue and stops, leaving the human as the clock for initiating research.
    - **Proposal:** Trigger a read-only pre-research packet strictly on state transitions (a new SEC
      10-Q/10-K/8-K in `data/analysis/event_flags.json`, a Gate 2 zone flip to `DEEP_VALUE` or
      `OVERVALUED`, or an overdue prediction). The automated step runs `filings_adapter ingest`,
      `belief_gap --ticker <SYM>`, and `calibration_report` to publish a structured triage brief for
      human review while keeping capital allocation and execution human-gated.
    - **Implemented (2026-12-09):** Added `scripts/analysis/triage_brief.py` (`make triage-brief`,
      `tests/python/test_triage_brief.py`), exported `transitionAlerts` from
      `scripts/analysis/risk_alerts.py`, and wired transition-triggered triage brief generation into
      `.github/workflows/analysis-sync.yml` monitor comments.

- **`L3` — Structured Investment Lessons Ledger (Separate from Engineering `/retro`):**
    - **Baseline:** `.agents/skills/retro/SKILL.md` compounds software-engineering friction into
      `AGENTS.md` and skills, whereas investment mistakes stay buried inside per-ticker
      `decision_journal[]` entries and thesis prose (with only ad-hoc modeling traps recorded in
      `.agents/skills/thesis-update/SKILL.md`, such as late-year FY+2 `forwardEps` rollover and ADR
      spot-FX GAAP distortions).
    - **Proposal:** Maintain a compact, git-tracked cross-ticker investment post-mortem ledger
      (proposed schema: `{date, ticker, regime_tag, failure_mode, rule, source_ref}`) loaded at the
      start of every `/thesis-update` and `/deep-research` run. Require a brief Maker + Checker
      retrospective whenever (1) a prediction resolves wrong with `|p - outcome| >= 0.65`, (2) a
      position is trimmed or exited, or (3) a `gap` audit uncovers a repeatable modeling trap.
    - **Implemented (2026-12-09):** Added `valuation/lessons.jsonl` (seeded with four
      publicly sourced modeling rules) and `scripts/analysis/investment_lessons.py` (`make lessons`,
      `show` / `record` / `verify`, `tests/python/test_investment_lessons.py`), and wired pre-flight
      reads plus post-mortem capture into `.agents/skills/thesis-update/SKILL.md` and
      `.agents/skills/deep-research/SKILL.md`.

- **`L4` — Comprehension-Debt Defense, Curiosity Budget & Risk-Monitor Isolation:**
    - Pair `scripts/analysis/anki_prior.py` + `/anki-capture` (FSRS active recall of causal mental
      models) with a scheduled weekly Curiosity Budget (60–90 minutes reviewing `make belief-gap`,
      `make calibration-report`, and one holding's red-team falsifiers even when
      `data/analysis/alerts.json` is quiet) as the primary defense against cognitive surrender and
      comprehension debt.
    - Preserve the structural isolation of the CI risk monitor (`scripts/analysis/risk_alerts.py` in
      GitHub Actions) by keeping `data/analysis/risk_policy.json` strictly human-edited so no chat
      agent can relax caps or thresholds to clear an active warning.

### Valuation & Risk System Improvements (L5–L8)

- **`L5` — High-Cadence Falsifiable Checkpoints for Small-N Learning:**
    - **Baseline (2026-12-09):** Live `scripts/analysis/calibration_report.py` reports
      `resolved = 7` across the portfolio (`low-N < 10`), `0/7` `ANET` driver falsifiers resolved,
      and all four held tickers (`ANET`, `GOOG`, `PDD`, `VT`) missing `checkpoint:*` EPS
      predictions.
    - **Proposal:** Compensate for low portfolio turnover by treating each quarterly print as a
      calibration observation without trading the position: make annual `checkpoint:*` EPS
      predictions (`scripts/analysis/scenario_checkpoints.py`) mandatory on every holding and add
      quarterly revenue/margin driver milestones so the engine accumulates 40–60 resolved
      predictions per year.
    - **Implemented (2026-12-09):** Upgraded `scripts/analysis/scenario_checkpoints.py` to honor
      `model.preferences.overrides.eps`, attach `modeled_value`/`unit`, and support `--quarterly`
      and opt-in `--apply` (`tests/python/test_scenario_checkpoints.py`), and seeded annual
      `checkpoint:*` EPS predictions across all four current holdings (`ANET`, `GOOG`, `PDD`,
      `VT`).

- **`L6` — Verification-Debt & Verification-Rot Closure (Calibration -> Sizing Loop & Quarterly Gate Audit):**
    - **Baseline:** Core valuation and sizing thresholds (`DEFAULT_RISK_FREE_RATE = 0.04` in
      `scripts/analysis/kelly_math.py` and `js/pages/analysis/decision.js`, fixed `kellyScale = 0.5`)
      are static, and `calibration_report.py` Brier/bias metrics do not feed back into sizing or
      alerts. (Trailing 60-day realized correlation monitoring already landed in `058cab6bd` via
      `risk_alerts.py`.)
    - **Proposal:**
        - Couple `calibration_report.py` to `scripts/analysis/risk_alerts.py`: once resolved sample
          size clears `N >= 10`, emit a `CALIBRATION_ROT` alert when rolling `BSS < 0` or
          `meanBias > +0.15`, recommending a tightened `kellyScale` haircut (e.g., `0.50 -> 0.30–0.35`)
          until calibration recovers.
        - Add a quarterly deterministic gate-recalibration audit verifying `DEFAULT_RISK_FREE_RATE`
          against realized Ken French `RF` (`scripts/analysis/factor_attribution.py`), fixed
          `kellyScale` assumptions, and historical alert hit rates (whether `DEEP_VALUE` /
          `OVERVALUED` / `TRIM` alerts preceded superior forward risk-adjusted outcomes).
    - **Implemented (2026-12-09):** Added `CALIBRATION_ROT` (`data/analysis/risk_policy.json`
      `calibration`, `scripts/analysis/risk_alerts.py`, `tests/python/test_risk_alerts.py`) and
      created `scripts/analysis/audit_gates.py` (`make audit-gates`,
      `tests/python/test_audit_gates.py`) auditing trailing 12M Ken French `RF` drift, calibration
      rot vs. `kellyScale`, `decision_journal[]` forward-return hit rates, and static
      `verify_thesis` + Blind Checker health.

- **`L7` — End-to-End Decision -> Trade -> Factor Attribution:**
    - **Baseline:** `data/transactions.csv`, `decision_journal[]`, `scripts/analysis/provenance.py`,
      and `scripts/analysis/factor_attribution.py` (which computes FKP 6-factor Newey–West HAC
      alpha) exist side by side without a join key.
    - **Proposal:** Add an optional `decision_id` (or `journal_date` + `thesis_commit`) link
      between recorded fills and the `decision_journal[]` entry that motivated them, enabling
      quarterly attribution that separates selection alpha, sizing discipline (following vs.
      overriding `CAP_BREACH` / `TRIM`), and factor beta (`MKT`, `BAB`, `QMJ`).
    - **Implemented (2026-12-09):** Added optional `Decision ID` column support across
      `scripts/twrr/step01_load_transactions.py` and `scripts/portfolio/manage_holdings.py`
      (`--decision-id`) and created `scripts/analysis/decision_attribution.py`
      (`make decision-attribution`, `tests/python/test_decision_attribution.py`) joining fills,
      `decision_journal[]`, `VT` selection excess returns, sizing overrides, and offline FKP factors.

- **`L8` — Explicit Shared Macro-State Stress Testing & Portfolio Drawdown / Alpha-Decay Review Alert:**
    - **Baseline (post-`058cab6bd`):** Single-asset and empirical-covariance BRB
      drawdown-constrained Kelly (`scripts/analysis/kelly_math.py`, `js/pages/analysis/decision.js`,
      `scripts/analysis/portfolio_kelly.py`) and trailing 60-day correlation guardrails
      (`CORR_PAIR`, `CORR_PORTFOLIO_AVG` in `scripts/analysis/risk_alerts.py`) are implemented.
      However, discrete `macroState` fields in `data/analysis/<SYM>.json` remain `null`, and
      `risk_alerts.py` has no portfolio-level realized drawdown or factor-alpha decay trigger.
    - **Proposal:** Populate explicit shared `macroState` scenarios across correlated clusters
      (e.g., `ai_capex`: `ANET`, `GOOG`, `AEHR`, `CBRS`; Tier-B Design 3 in
      `docs/research/kelly-tier-b-design.md`) to stress-test regime breaks beyond trailing 60-day
      covariance, and add a portfolio-level drawdown / Newey–West alpha-decay review alert in
      `scripts/analysis/risk_alerts.py` (reading `data/output/performance_series.json` /
      `factor_attribution.py`) whose action is **"freeze new adds & run full portfolio audit"**
      rather than forced liquidation.
    - **Implemented (2026-12-09):** Populated discrete `macroState` tags in
      `data/analysis/{ANET,GOOG,AEHR,CBRS,VT,PDD}.json`, added `compute_macro_state_stress()` to
      `scripts/analysis/portfolio_kelly.py` (`tests/python/test_portfolio_kelly.py`), and added
      `PORTFOLIO_DRAWDOWN` + fail-open offline `ALPHA_DECAY:PORTFOLIO` review alerts to
      `data/analysis/risk_policy.json` and `scripts/analysis/risk_alerts.py`
      (`tests/python/test_risk_alerts.py`).

### Recommended Sequencing (Highest ROI First)

1. **Wave 1 (`L1`):** Deterministic thesis verification gate + blind Checker pass in
   `/thesis-update`.
2. **Wave 2 (`L3` + `L5` + `L6`):** Investment lessons ledger, mandatory `checkpoint:*` coverage
   across holdings, and the `CALIBRATION_ROT` feedback loop + quarterly gate audit.
3. **Wave 3 (`L2` + `L7` + `L8`):** Event-driven pre-brief triage, decision-to-trade attribution
   join, discrete `macroState` stress tests, and portfolio drawdown / alpha-decay review alert — with
   `L4` adopted immediately as an operating discipline.
