# Free Energy Principle (FEP) Belief-Update & Epistemic Foraging Design

**Status: Draft Design & Implementation Plan (Pending `/grill-me` Lock)**
**Date: 2026-11-29**
**Related Docs:** `docs/fermat-pascal-kelly-system.md` · `docs/analysis-decision-chart-design.md` · `docs/ai_update_flow.md` · `docs/research/compounding-research-engine.md` · `docs/research/kelly-tier-b-design.md`

---

## 1. Problem Statement & Active Inference Framing

Under Karl Friston's **Free Energy Principle (Active Inference)**, an agent maintaining a generative model $q(\theta)$ of an asset's fundamental value faces **variational prediction error (surprisal)** whenever observable market state ($P_0$, consensus forward estimates, or actual portfolio weight $w_{\text{curr}}$) diverges sharply from model-implied state ($V_{\text{buy}}$, $V_{\text{fair}}$, $w_{\text{rec}}$).

Minimizing variational free energy $F$ offers two dual levers:

1. **Pragmatic Action (change portfolio exposure to match the model):** Execute `STRONG BUY`, `ADD`, `TRIM`, or `SELL / TRIM` when price deviates from iso-CAGR bands or position weight drifts outside the GH-7 Half-Kelly deadband.
2. **Epistemic / Perceptual Inference (forage for missing observations and update $q(\theta)$):** Audit whether model inputs are stale, mis-anchored on basis (GAAP vs. forward EPS, EV vs. market cap), missing a structural regime shift, or missing a left/right-tail state—updating `scenarios`, `drivers`, `belief_state`, `predictions`, or `decision_journal`.

### 1.1 Architectural Asymmetry in Current `plot valuation`

`js/pages/analysis/decision.js` (`evaluateTickerDecision`) automates the **pragmatic action** channel cleanly via its 3-Gate engine, but treats the subjective scenario set as **infinitely precise** whenever Gate 1 (`thesis_intact_probability >= 0.15` and effective `eps > 0`) passes:

- Deep price drops below `bands.strongBuy` unconditionally emit `STRONG BUY`; spikes above `bands.sell` unconditionally emit `SELL / TRIM`.
- `scripts/analysis/event_scanner.py` only scans **calendar and filing events** (EDGAR `{8-K, 10-Q, 10-K, S-1, 424B4}` within 14 days and `decision_journal` `review_date`), never **price-vs-value surprisal** or **mid-quarter regime shifts** driven by peer prints, customer capex revisions, or regulatory actions outside SEC forms.
- Prompting an LLM ad-hoc for "a TODO list to investigate" lacks mathematical anchoring: without inverting the valuation model first, free-form checklists gravitate toward generic boilerplate ("check margins, check competition") and confirmation bias, then rot outside the git-versioned `data/analysis/<TICKER>.json` schema.

```mermaid
flowchart LR
    M["Market State (P0, fwdEPS, EV/MC)"] --> E["Surprisal / Prediction Error"]
    B["Generative Model (scenarios, drivers, belief_state)"] --> E
    E -->|"High Model Precision (fresh audit)"| A["Pragmatic Action: BUY / ADD / TRIM / SELL"]
    E -->|"Decayed Precision or Basis Anomaly"| F["Epistemic Foraging: belief_gap.py -> Adversarial Audit"]
    F -->|"Thesis Revised"| U["Update scenarios / drivers / predictions / evidence.jsonl"]
    F -->|"Thesis Confirmed"| C["Log decision_journal + bump belief_state.as_of"]
    U --> B
    C --> A
```

---

## 2. Verified Ground Truth on Live Portfolio (`2026-11-27` Snapshot)

Running exact Fermat–Pascal scenario inversions and basis checks against all six live `data/analysis/*.json` configs exposes **four distinct real-world surprisal modes** already active in the repository:

| Ticker | Weight vs. Target (`½K` / Cap)   | `P0` vs. `V_buy` / `V_fair`       | Model `E[CAGR]`  | Hurdle `ln(P0/V_buy)` | Hurdle-Implied `p_bear*` (vs. Model) | Hurdle-Implied `g_base*` (vs. Model) | Uniform `Δg*` | Basis / Hygiene Anomaly Uncovered                                                                                                                                                                                                                                                                                                                            |
| :----- | :------------------------------- | :-------------------------------- | :--------------- | :-------------------- | :----------------------------------- | :----------------------------------- | :------------ | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GOOG` | `19.0%` vs. `25.0%` (`½K 33.9%`) | `$271.09` vs. `$306.2` / `$506.6` | `13.37%` (`10y`) | `-12.2%`              | `34.8%` (vs. `20%`)                  | `5.4%` (vs. `8.0%`)                  | `-1.3%/yr`    | **Trailing/Forward EPS inversion:** `market.eps` is `$19.15` (inflated by securities marks) vs. `forwardEps` `$15.30` (`-20.1%`). Re-anchoring on `$15.30` cuts `V_buy` to `$244.6` (`ADD` flips to `HOLD`), matching `open_questions[3]`. Also `belief_state.as_of` is `31d` old with an unreviewed `2026-11-24` `8-K`.                                     |
| `ANET` | `31.3%` vs. `6.9%` (`½K 6.9%`)   | `$174.35` vs. `$173.8` / `$223.6` | `11.93%` (`5y`)  | `+0.3%`               | `14.6%` (vs. `15%`)                  | `18.2%` (vs. `18.0%`)                | `+0.1%/yr`    | **Action-Model & Driver drift:** Price matches `V_buy` (`+0.3%`), yet held weight (`31.3%`) exceeds `½K` (`6.9%`) by `+24.4%` while `decision_journal` logs `HOLD`. Meanwhile `forwardEps` (`$6.04`) is `+61.8%` above `market.eps` (`$3.73`), and Base `epsCagr` (`18%` → `$8.53` EPS) sits `+13.9%` above `drivers.derivedEps` (`$7.49`, or `15.0%` CAGR). |
| `PDD`  | `20.8%` vs. `2.2%` (`½K 2.2%`)   | `$89.01` vs. `$70.1` / `$90.2`    | `6.78%` (`5y`)   | `+23.9%`              | `2.3%` (vs. `35%`)                   | `16.0%` (vs. `7.0%`)                 | `+5.2%/yr`    | **EV/Market-Cap & Sizing gap:** `EV/MC = 0.47` (`53%` net cash/deposits unmodeled in P/E) and `forwardEps` (`$12.61`) is `+39.1%` above trailing `$9.07`, explaining why `20.8%` is held despite `½K = 2.2%`. Clearing `12%` at `$89` requires `exitPe* = 15.7x` (capital-return catalyst).                                                                  |
| `VT`   | `28.9%` vs. `30.0%` (`½K 50.0%`) | `$149.72` vs. `$153.2` / `$176.3` | `8.49%` (`5y`)   | `-2.3%`               | `25.0%` (vs. `20%`)                  | `4.2%` (vs. `5.0%`)                  | `-0.5%/yr`    | **Equilibrium:** Price and weight sit inside the proportional no-trade deadband (`belief_state.as_of` `60d` old, passive index).                                                                                                                                                                                                                             |
| `AEHR` | `0.0%` vs. `0.7%` (`½K 0.7%`)    | `$42.25` vs. `$47.8` / `$61.5`    | `14.81%` (`5y`)  | `-12.4%`              | `37.0%` (vs. `25%`)                  | `11.9%` (vs. `20.0%`)                | `-3.1%/yr`    | **Silent mid-quarter regime shift:** Dropped `-34.5%` from `$64.52` (`2026-11-04` `WATCH` journal) to `$42.25` without any new SEC filing, crossing below `$47.81` into `BUY · INITIATE` while `evidence_against[0]` still claims it fails the `12%` hurdle.                                                                                                 |
| `CBRS` | `0.0%` vs. `n/a`                 | `$92.75` vs. `n/a`                | `n/a`            | `n/a`                 | `n/a`                                | `n/a`                                | `n/a`         | **Gate 1 Broken:** `eps = -$5.17`, all scenarios `RETIRED`, `CLOSE_LONG`.                                                                                                                                                                                                                                                                                    |

> [!IMPORTANT]
> **Key empirical lesson on inversion anchor rates:** Discounting 10-year `GOOG` at `benchmark = 6.5%` (`V_fair = $506.6`) creates an artificial `-62.5%` log-gap (`g_base* = -11.5%`) because $(1.12 / 1.065)^{10} = 1.655\times$. Inverting against `targetCagr` (`V_buy`, the required single-stock hurdle rate of `12%`, or `8%` for `VT`) yields economically realistic market-implied expectations (`g_base* = 5.4%`, `p_bear* = 34.8%`), so `V_buy` should serve as the primary expectations-inversion anchor alongside `V_fair` as secondary context.

---

## 3. System Architecture & Mathematical Specification

### 3.1 Core Design Invariants

1. **Zero UI Clutter in `/terminal/`:** Keep the 2-view `plot valuation` grammar (`PORT` Decision Board + Single-Ticker Decision Chart) untouched in layout budget (`320px` desktop floor). Any UI surfacing uses the existing `event_flags.json` → `tickerWarnings` pipe in `js/pages/analysis/decision.js`.
2. **Deterministic Math Before LLM Reasoning:** A pure-Python, read-only CLI (`scripts/analysis/belief_gap.py`) computes basis hygiene checks, exact scenario inversions, and driver sensitivities before `/thesis-update` or `/deep-research` forages for qualitative causes.
3. **Single Canonical Belief Store:** Investigation outputs never live in orphan TODO markdown files; they land in `belief_state.open_questions`, `predictions[]` (monitored weekly by `prediction_sweeper.py`), `*.evidence.jsonl`, `scenarios`/`drivers`, and `decision_journal`.

---

### 3.2 Component 1 — Deterministic Expectations Inverter & Sensitivity Brief (`scripts/analysis/belief_gap.py`)

A standalone, side-effect-free CLI (`venv/bin/python -m scripts.analysis.belief_gap --ticker <SYM> [--all] [--json]`) sharing exact parity with `sync_configs.py` and `decision.js`:

#### A. Step 0 — Basis & Internal Consistency Audit (False-Surprise Filter)

Before blaming "market inefficiency" or "broken thesis", inspect four deterministic data-hygiene ratios:

1. **Trailing vs. Forward EPS Ratio:** Flag when `market.forwardEps` differs from effective `eps` (`overrides.eps ?? market.eps`) by `> 15%`, and compute counterfactual `V_buy(forwardEps)` (catching `GOOG` `-20.1%`, `ANET` `+61.8%`, `PDD` `+39.1%`, `AEHR` `+88.0%`).
2. **Scenario vs. Driver Build Drift:** When `scenarios[i].drivers.derivedEps` exists, compare it against `eps * (1 + epsCagr)^T` and flag drift `> 5%` (catching `ANET` Base `$7.49` build vs. `$8.53` curve = `+13.9%` drift).
3. **Enterprise Value vs. Market Cap Distortion:** Flag when `enterpriseValue / marketCap < 0.75` or `> 1.25` (catching `PDD` `0.47x` net-cash distortion and `CBRS` `0.70x`—where P/E misstates operating multiple).
4. **Journal-Prose / Crossing Drift:** Compare `P_0` against `bands` and the latest `decision_journal` action/date; flag silent zone crossings since the last review (catching `AEHR`'s `-34.5%` drop into `BUY · INITIATE`).

#### B. Step 1 — Analytic Fermat–Pascal Market-Implied Expectations

Given effective `eps`, dividend rate $d = \text{clamp}(\text{dividendYield}/100, 0, 0.25)$, horizon $T$, and scenario terminal total values $TV_{i,T} = \text{eps}(1 + g_i)^T \text{exitPe}_i (1 + d)^T$:

For anchor discount rate $r \in \{r_{\text{target}}, r_{\text{bench}}\}$, market price $P_0$ requires expected terminal total value:

$$
TV^{\ast}(r) = P_0 (1 + r)^T
$$

Solve four exact single-lever inversions explaining $TV^{\ast}(r)$:

- **1. Implied Bear Weight** ($p_{\text{bear}}^{\ast}(r)$, scaling non-Bear probabilities proportionally via $TV_{\text{non-bear}} = \frac{\sum_{i \neq \text{bear}} p_i TV_{i,T}}{1 - p_{\text{bear}}}$):

$$
p_{\text{bear}}^{\ast}(r) = \frac{TV_{\text{non-bear}} - TV^{\ast}(r)}{TV_{\text{non-bear}} - TV_{\text{bear}, T}}
$$

- **Tail interpretation of** $p_{\text{bear}}^{\ast}(r)$:
    - $p_{\text{bear}}^{\ast} \in [0, 1]$: Market disagreement fits inside existing scenario bounds.
    - $p_{\text{bear}}^{\ast} > 1$ ($TV^{\ast} < TV_{\text{bear}, T}$): Flag **`UNMODELED_LEFT_TAIL`** — $P_0$ prices a catastrophe state worse than 100% Bear.
    - $TV^{\ast}(r) > TV_{\text{bull}, T}$: Flag **`UNMODELED_RIGHT_TAIL`** — $P_0$ prices S-curve optionality above 100% Bull.

- **2. Implied Base EPS CAGR** ($g_{\text{base}}^{\ast}(r)$, holding non-Base scenarios and `exitPe` fixed, where $TV_{\text{base}}^{\ast} = \frac{TV^{\ast}(r) - \sum_{i \neq \text{base}} p_i TV_{i,T}}{p_{\text{base}}}$):

$$
g_{\text{base}}^{\ast}(r) = \left(\frac{TV_{\text{base}}^{\ast}}{\text{eps} \cdot \text{exitPe}_{\text{base}} \cdot (1 + d)^T}\right)^{1/T} - 1 \quad (\text{defined when } TV_{\text{base}}^{\ast} > 0)
$$

- **3. Uniform Scenario Growth Shift** ($\Delta g^{\ast}(r)$, monotone bisection on $\sum_i p_i \cdot \text{eps}(1 + g_i + \Delta g)^T \text{exitPe}_i (1 + d)^T = TV^{\ast}(r)$):
    - Always well-defined even when $TV_{\text{base}}^{\ast} \le 0$ (long-horizon high-Bull-skew configs).

- **4. Implied Base Exit P/E & Uniform Valuation Ratio** ($PE_{\text{base}}^{\ast}(r)$ and $\kappa^{\ast}(r) = P_0 / V(r)$):

$$
PE_{\text{base}}^{\ast}(r) = \frac{TV_{\text{base}}^{\ast}}{\text{eps} \cdot (1 + g_{\text{base}})^T (1 + d)^T}
$$

#### C. Step 2 — Expected Information Gain (EIG) Sensitivity Ranking

Rank model parameters and `drivers.revenueBuild` items by dimensionless log-elasticity of fair value ($E_x = \frac{\partial \ln E[TV_T]}{\partial \ln x}$):

- **Scenario-level elasticities:** Terminal-wealth share $s_i = \frac{p_i TV_{i,T}}{E[TV_T]}$ determines exact elasticity with respect to each scenario's `exitPe` ($E_{\text{exitPe}_i} = s_i$) and gross growth factor $1 + g_i$ ($E_{1+g_i} = T \cdot s_i$).
- **Bottom-up `drivers` elasticities** (when `scenarios[i].drivers` is present, e.g. `ANET`): Each revenue leg $k$ has revenue-build share $w_k = \text{valueB}_k / \text{derivedRevenueB}$ (for `ANET` Base: `classic-dc` `41.9%`, `ai-backend` `36.6%`, `service` `12.5%`, `campus` `8.9%`), ranking the exact operational assumptions whose verification reduces free energy fastest.

---

### 3.3 Component 2 — Surprisal × Staleness Scanner Leg (`event_scanner.py` → `event_flags.json`)

Extend `scripts/analysis/event_scanner.py` with a stateless 3rd scanner leg (`scan_belief_divergence`) alongside `scan_edgar_leg` and `scan_review_dates`:

- **Trigger Condition (High Surprisal $\land$ Unreviewed / Decayed Precision):**
    1. **Valuation Surprisal:** Ticker is Gate-1 intact and sits in `DEEP_VALUE` ($P_0 \le V_{\text{strongBuy}}$), `OVERVALUED` ($P_0 > V_{\text{sell}}$), or crossed into an actionable zone (`BUY` / `RICH` / `OVERVALUED`) that contradicts the latest `decision_journal` action (`WATCH` while in `BUY`, or `HOLD` while $|\ln(P_0 / V_{\text{buy}})| > \tau_p$), **OR** (subject to `/grill-me` Q3) **Revealed-Preference Sizing Surprisal** ($|w_{\text{curr}} - w_{\text{rec}}| > 2\delta$ while latest `decision_journal.action == 'HOLD'`).
    2. **Precision Decay:** `belief_state.as_of` is older than `DIVERGENCE_STALE_DAYS` (e.g., `21` days) **or** no `decision_journal` entry post-dates the price regime shift.
- **Contract Output (`data/analysis/event_flags.json`):**

```json
{
    "ticker": "AEHR",
    "kind": "divergence",
    "date": "2026-11-27",
    "reason": "zone-crossed-buy (-12.4% vs V_buy; last journal WATCH)"
}
```

- **Frontend Handling (`js/pages/analysis/decision.js`):**
    - `isTickerFlagActive` and `collectTickerWarnings` recognize `flag.kind === 'divergence'` and append `BELIEF GAP` to `tickerWarnings` (rendered in the existing context/risk strip with zero height increase).
    - Whether `divergence` remains advisory or caps `STRONG BUY` verdicts is locked via `/grill-me` Q1.

---

### 3.4 Component 3 — Adversarial "Market-Is-Right" Foraging Protocol (`/thesis-update` & `/deep-research`)

Upgrade the unstructured "TODO list" idea into a deterministic **Gap-Audit Workflow** inside `.agents/skills/thesis-update/SKILL.md` (and `.agents/skills/deep-research/SKILL.md` for heavy 4-agent sweeps):

1. **Run `belief_gap.py --ticker <TICKER>` first** to print:
    - Basis & consistency warnings (`forwardEps` gap, `drivers` drift, `EV/MC` ratio).
    - Market-implied `p_bear*`, `g_base*`, `Δg*`, `exitPe*`.
    - Top EIG-ranked scenario/driver sensitivities + existing `open_questions` + upcoming/stale `predictions` + `industry_thesis` Markov-blanket peers.
2. **Execute Bayesian Hypothesis Reversal ("Prove $P_0$ Right"):**
    - Instead of defending the prior thesis, search post-`belief_state.as_of` SEC filings (`filings_adapter`), `industry_thesis` peer/customer disclosures (e.g., `NVDA`/`META`/`MSFT` for `ANET`), regulatory dockets, and earnings captions to test whether real-world evidence justifies $(p_{\text{bear}}^{\ast}, g_{\text{base}}^{\ast}, PE_{\text{base}}^{\ast})$.
3. **Commit Every Investigation Output Into Durable Git State:**
    - **Basis bug / stale override found** → Patch `model.preferences.overrides.eps` (sourced) or scenario anchor.
    - **New fundamental evidence confirmed** → Patch `scenarios` / `drivers` / `thesis_intact_probability`, append `*.evidence.jsonl`, update `docs/thesis/<TICKER>.md`.
    - **Unresolved high-EIG unknowns** → Record qualitative unknowns in `belief_state.open_questions` and convert dated quantitative falsifiers into `predictions[]` entries (tracked by `prediction_sweeper.py` and Brier-scored upon resolution).
    - **Market overreaction / thesis intact** → Append a `decision_journal` entry recording why market-implied expectations (`g_base*`, `p_bear*`) were rejected and bump `belief_state.as_of`, restoring model precision and clearing `BELIEF GAP` so pragmatic action (`BUY` / `ADD` / `TRIM`) proceeds with conviction.

---

## 4. Open Design Decisions (Pending `/grill-me` Lock)

| #      | Branch                                      | Options Under Consideration                                                                                                                                                                                                                                                                   | Recommended Default                   |
| :----- | :------------------------------------------ | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------ |
| **Q1** | **UI / Verdict coupling on `BELIEF GAP`**   | **(A)** Advisory `BELIEF GAP` badge in `tickerWarnings` only; keep `decision.js` action badges pure · **(B)** Gate `STRONG BUY` → `BUY · AUDIT GAP` (or half-size) while `divergence` is unreviewed · **(C)** CLI/skill-only (`belief_gap.py`), zero `event_scanner.py` / `decision.js` edits | **(A)** Advisory warning flag         |
| **Q2** | **Expectations-inversion anchor rate**      | **(A)** Dual-anchor: `targetCagr` (`V_buy` hurdle) primary + `benchmark` (`V_fair`) secondary · **(B)** Zone-adaptive (`V_buy` when cheap, `V_fair`/`V_sell` when rich) · **(C)** `V_fair` (`benchmark`) only                                                                                 | **(A)** Dual-anchor (`V_buy` primary) |
| **Q3** | **Surprisal scope (`P0` vs. Kelly gap)**    | **(A)** Both Price-vs-Value surprisal and Revealed-Preference Kelly surprisal (`abs(w_curr - w_rec) >> delta` with `HOLD` journal) · **(B)** Price-vs-Value surprisal only                                                                                                                    | **(A)** Both Price & Kelly surprisal  |
| **Q4** | **Investigation queue & clearance storage** | **(A)** Reuse existing `open_questions` + `predictions[]` + `decision_journal` + `belief_state.as_of` + `/thesis-update <SYM> gap` mode · **(B)** Add structured `epistemic_queue[]` in `<TICKER>.json` (`sync_configs.py`) · **(C)** Scratch `docs/thesis/<SYM>/<SYM>-gap-todo.md`           | **(A)** Reuse existing JSON schema    |

---

## 5. Phased Implementation Plan (`/plan` Draft — Finalized Post-`/grill-me`)

Once Q1–Q4 are locked, execution splits into four small, independently testable work orders:

### Phase 1 (`WO1`) — `scripts/analysis/belief_gap.py` + Unit & Live-Parity Tests

- **Scope:** Implement pure-Python `scripts/analysis/belief_gap.py` (reusing scenario/GH-7 helpers or shared math parity with `sync_configs.py`) with `--ticker <SYM>`, `--all`, and `--json` modes:
    - Basis & hygiene checks (`forwardEps` counterfactual `V_buy`, `drivers.derivedEps` vs. `epsCagr` drift, `EV/marketCap` distortion, silent zone-crossing vs. `decision_journal`).
    - Exact analytic inversions ($p_{\text{bear}}^{\ast}$, $g_{\text{base}}^{\ast}$, bisection $\Delta g^{\ast}$, $PE_{\text{base}}^{\ast}$, tail-breach flags `UNMODELED_LEFT_TAIL` / `UNMODELED_RIGHT_TAIL`).
    - EIG log-elasticity ranking across scenarios and `drivers.revenueBuild`, plus `industry_thesis` peer-blanket pointer and active `open_questions` / `predictions`.
- **Tests:** `tests/python/test_belief_gap.py` covering normal 3-state configs, `UNMODELED_LEFT_TAIL` / `UNMODELED_RIGHT_TAIL` boundary cases, negative/retired Gate-1 configs (`CBRS`), `drivers` elasticity ranking, and `forwardEps` counterfactual math (`>= 90%` diff-coverage, `mypy` + `ruff` + `xenon` clean).

### Phase 2 (`WO2`) — `divergence` Scanner Leg in `event_scanner.py` & Warning Badge in `decision.js` _(if Q1 ∈ {A, B})_

- **Scope:**
    - Add `scan_belief_divergence` to `scripts/analysis/event_scanner.py` emitting `{"ticker", "kind": "divergence", "date", "reason"}` when surprisal exceeds threshold and `belief_state.as_of` / `decision_journal` predates the shift (with `--skip-divergence` or clean CLI flags so `prediction-sweep.yml` behavior is explicit).
    - Extend `isTickerFlagActive` and `collectTickerWarnings` in `js/pages/analysis/decision.js` to surface `BELIEF GAP` (and verdict modifier if Q1 = B).
- **Tests:** `tests/python/test_event_scanner.py` + `tests/js/pages/analysis/decision.test.js` + `make analysis-layout-check` (confirming `<= 1px` overflow at `1280x580`).

### Phase 3 (`WO3`) — Gap-Audit Mode in `/thesis-update` & `/deep-research` + Command Sync

- **Scope:**
    - Update `.agents/skills/thesis-update/SKILL.md` and `.agents/skills/deep-research/SKILL.md` with the FEP Gap-Audit protocol (`belief_gap.py` Step 0 → "Prove $P_0$ Right" primary-source search + `industry_thesis` peer check → structured routing into `predictions[]`, `open_questions`, `evidence.jsonl`, or `decision_journal` clearance).
    - Run `venv/bin/python scripts/sync_commands.py` so `.claude/commands/` stays synchronized (`make sync-check` + `tests/python/test_doc_tool_references.py` + `tests/python/test_skills.py` green).

### Phase 4 (`WO4`) — Documentation Cross-Links & Full Gate Verification

- **Scope:** Cross-link `docs/research/fep-belief-update-design.md` from `docs/fermat-pascal-kelly-system.md` (§4 Bayesian Layer) and `docs/analysis-decision-chart-design.md`, then run `make precommit-fix` solo to verify full repo parity.
