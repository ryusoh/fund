# Free Energy Principle (FEP) Belief-Update & Epistemic Foraging Design

**Status: Locked Design & Executable Implementation Plan (`Q1–Q7` Implemented · Phase 2 `Q8–Q13` `/grill-me` Resolved)**
**Date: 2026-11-29 (Phase 2 locked 2026-12-02)**
**Related Docs:** `docs/fermat-pascal-kelly-system.md` · `docs/analysis-decision-chart-design.md` · `docs/ai_update_flow.md` · `docs/research/compounding-research-engine.md` · `docs/research/cross-repo-anki-synergy.md` · `docs/research/kelly-tier-b-design.md`

---

## Locked Design Decisions

Resolved interactively via `/grill-me` (two rounds, Q1–Q7) and live codebase/math verification:

| Branch                                     | Locked Decision                                                                                                                                                                                                                                                                                                                                             |
| :----------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Q1 · Surface & UI Coupling**             | **CLI & skill-only — zero changes to `event_scanner.py`, `event_flags.json`, or `decision.js`.** Keep `plot valuation` deterministic and uncluttered, avoid market-noise CI failures in `prediction-sweep.yml`, and put all FEP diagnostics into `scripts/analysis/belief_gap.py` + `/thesis-update`.                                                       |
| **Q2 · Expectations-Inversion Anchor**     | **Dual-anchor: `targetCagr` (`V_buy` hurdle, e.g. `12%` stocks / `8%` `VT`) primary + `benchmark` (`V_fair`, e.g. `6.5%` / `5%`) secondary.** Avoids the `10y` discounting distortion where `6.5%` makes `GOOG` look `-62%` undervalued (`g_base* = -11.5%`), while `12%` yields realistic hurdle expectations (`g_base* = 5.4%`).                          |
| **Q3 · Surprisal Scope**                   | **Audit both Price-vs-Value surprisal AND Revealed-Preference Kelly surprisal.** Decompose both market-vs-model price divergence ($\lvert \ln(P_0 / V_{\text{buy}}) \rvert$) and portfolio-vs-model weight divergence ($\lvert w_{\text{curr}} - w_{\text{rec}} \rvert > \delta$, especially when `decision_journal` logs `HOLD`).                          |
| **Q4 · Investigation & Clearance Storage** | **Reuse existing `data/analysis/<TICKER>.json` schema (`open_questions`, `predictions[]`, `decision_journal`, `belief_state.as_of`) + `/thesis-update <SYM> gap` mode.** Zero new JSON keys in `sync_configs.py` and zero orphan TODO markdown files.                                                                                                       |
| **Q5 · Price & Weight Parity Source**      | **Match `lab.js` localhost parity by default** (`data/fund_data.json` prices + `data/holdings_details.json` normalized weights for held tickers, falling back to `<SYM>.json` `market.price` for watchlist tickers; honor `overrides.price`), with `--snapshot-only` to use `<SYM>.json` strictly as-is.                                                    |
| **Q6 · GH-7 Kelly Surprisal Inversion**    | **Solve all three Kelly-justifying levers** for $\min(w_{\text{curr}}, w_{\text{max}})$ (flagging any $w_{\text{curr}} > w_{\text{max}}$ cap breach separately): **(1)** implied volatility $\sigma^{\ast}$, **(2)** implied uniform scenario growth shift $\Delta g_{\text{kelly}}^{\ast}$, and **(3)** counterfactual $\tfrac{1}{2}K(\text{forwardEps})$. |
| **Q7 · Skill Escalation Boundary**         | **Default to inline single-agent `/thesis-update <SYM> gap`** (`belief_gap.py` + `filings_adapter` + primary web check), and **prompt the user before escalating** to 4-subagent `/deep-research` (`~15x` token cost).                                                                                                                                      |

---

## 1. Problem Statement & Active Inference Framing

Under Karl Friston's **Free Energy Principle (Active Inference)**, an investor maintaining a generative model $q(\theta)$ of an asset's fundamental value faces **variational prediction error (surprisal)** in two channels:

1. **Sensory / Price Surprisal** ($P_0 \neq V_{\text{buy}}$): The market price implies expectations that diverge sharply from modeled scenarios (`DEEP_VALUE`, `OVERVALUED`, or silent mid-quarter trigger crossings).
2. **Policy / Revealed-Preference Surprisal** ($w_{\text{curr}} \neq w_{\text{rec}}$): Actual portfolio allocation diverges substantially from the model's GH-7 Half-Kelly recommendation beyond the Constantinides no-trade deadband $\delta = \max(0.005, 0.10 \cdot w_{\text{max}})$, while `decision_journal` continues recording `HOLD`.

Minimizing variational free energy $F$ requires choosing between **Pragmatic Action** (buy/add/trim/sell in the world) and **Epistemic Inference** (foraging for missing primary evidence or fixing basis/parameter drift in $q(\theta)$).

`plot valuation` (`js/pages/analysis/decision.js`) already solves the **pragmatic action** mapping deterministically, assuming infinite model precision whenever Gate 1 (`thesis_intact_probability >= 0.15` and effective `eps > 0`) holds. However, asking an LLM ad-hoc for "a TODO list to investigate" lacks mathematical grounding: without inverting the generative model first, ad-hoc checklists produce generic boilerplate ("check margins, check competition") and confirmation bias.

```mermaid
flowchart LR
    PV["plot valuation (p val)"] -->|"Price or Kelly gap spotted"| BG["belief_gap.py (Deterministic CLI)"]
    BG -->|"Step 0: Hygiene"| H["Basis Check: fwdEPS, drivers drift, EV/MC, stale as_of"]
    BG -->|"Step 1: Invert P0 & w_curr"| I["Implied p_bear*, g_base*, Δg*, exitPe*, σ*, ½K(fwdEPS)"]
    BG -->|"Step 2: Rank EIG"| S["Scenario & drivers log-elasticities + industry_thesis peers"]
    H & I & S --> TU["/thesis-update <SYM> gap (Prove Market Right)"]
    TU -->|"Evidence found"| U["Patch scenarios / drivers / predictions[] / evidence.jsonl"]
    TU -->|"Market wrong / thesis intact"| C["Log decision_journal + bump belief_state.as_of -> Act"]
```

---

## 2. Verified Ground Truth on Live Portfolio (`lab.js` Localhost Parity)

Running both the **Price-vs-Hurdle Inversion** and the **GH-7 Kelly Surprisal Inversion** (`scripts.analysis.sync_configs.solve_gh7_kelly`) with `data/fund_data.json` + `data/holdings_details.json` parity (`2026-11-29`) exposes concrete, high-signal diagnostics across every active symbol:

### 2.1 Price-vs-Value Expectations Inversion (`V_buy` Primary Anchor)

| Ticker | `P0` (`fund_data` / cfg) | `V_buy` / `V_fair`  | Hurdle `ln(P0/V_buy)` | Implied `p_bear*` (vs. Model) | Implied `g_base*` (vs. Model) | Uniform `Δg*` | Implied `exitPe_base*` (vs. Model) |
| :----- | :----------------------- | :------------------ | :-------------------- | :---------------------------- | :---------------------------- | :------------ | :--------------------------------- |
| `GOOG` | `$272.28`                | `$306.2` / `$506.6` | `-11.7%`              | `34.2%` (vs. `20%`)           | `5.5%` (vs. `8.0%`)           | `-1.3%/yr`    | `15.9x` (vs. `20.0x`)              |
| `ANET` | `$174.70`                | `$173.8` / `$223.6` | `+0.5%`               | `14.4%` (vs. `15%`)           | `18.3%` (vs. `18.0%`)         | `+0.1%/yr`    | `28.3x` (vs. `28.0x`)              |
| `PDD`  | `$88.47`                 | `$70.1` / `$90.2`   | `+23.2%`              | `3.3%` (vs. `35%`)            | `15.8%` (vs. `7.0%`)          | `+5.0%/yr`    | `15.5x` (vs. `10.5x`)              |
| `VT`   | `$149.89`                | `$153.2` / `$176.3` | `-2.2%`               | `24.8%` (vs. `20%`)           | `4.3%` (vs. `5.0%`)           | `-0.4%/yr`    | `19.3x` (vs. `20.0x`)              |
| `AEHR` | `$42.25`                 | `$47.8` / `$61.5`   | `-12.4%`              | `37.0%` (vs. `25%`)           | `11.9%` (vs. `20.0%`)         | `-3.1%/yr`    | `21.2x` (vs. `30.0x`)              |
| `CBRS` | `$92.75`                 | `n/a` (Gate 1)      | `n/a`                 | `n/a`                         | `n/a`                         | `n/a`         | `n/a` (`eps = -$5.17`, `RETIRED`)  |

### 2.2 Revealed-Preference GH-7 Kelly Surprisal & Basis Audit

| Ticker | `w_curr` vs. `w_rec` (`½K`, Cap)     | Counterfactual `½K(fwdEps)`   | Kelly-Implied `σ*` (vs. Model `σ`) | Kelly-Implied `Δg_kelly*` | Key FEP Diagnostic Uncovered                                                                                                                                                                                                                         |
| :----- | :----------------------------------- | :---------------------------- | :--------------------------------- | :------------------------ | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GOOG` | `19.1%` vs. `25.0%` (`33.7%`, `25%`) | **`23.3%`** (`fwdEps $15.30`) | `43.6%` (vs. `32.9%`)              | `-3.4%/yr`                | **False `ADD` from GAAP EPS basis:** Trailing `$19.15` includes securities marks; on `forwardEps` `$15.30` (`-20.1%`), `V_buy` drops to `$244.6` and `½K` drops to `23.3%` (within `4.2%` of held `19.1%`). Matches `open_questions[3]`.             |
| `ANET` | `31.4%` vs. `6.9%` (`6.9%`, `30%`)   | **`20.6%`** (`fwdEps $6.04`)  | `28.6%` (vs. `59.2%`)              | `+20.6%/yr`               | **Cap breach + triple tension:** Breaches `30%` cap (`+1.4%`); even on FY27 `forwardEps` (`$6.04`), `½K` only reaches `20.6%` (`-10.8%` below held). Meanwhile Base `18%` CAGR (`$8.53` EPS) exceeds `drivers.derivedEps` (`$7.49`, `+13.9%` drift). |
| `PDD`  | `20.6%` vs. `2.6%` (`2.6%`, `25%`)   | **`27.7%`** (`fwdEps $12.61`) | `8.7%` (vs. `35.0%`)               | `+5.1%/yr`                | **Binary consensus-vs-thesis fork:** Entire `18.0%` sizing gap hinges on whether consensus `forwardEps` (`$12.61`, `½K = 27.7%`) + `53%` net cash (`EV/MC = 0.47`) holds, or post-tariff/HNTE model (`$9.07` × `7%`, `½K = 2.6%`) dominates.         |
| `VT`   | `28.9%` vs. `30.0%` (`50.0%`, `30%`) | `n/a`                         | `24.8%` (vs. `15.9%`)              | `-2.2%/yr`                | **Equilibrium:** Inside `3.0%` deadband (`belief_state.as_of` `60d` old).                                                                                                                                                                            |
| `AEHR` | `0.0%` vs. `0.7%` (`0.7%`, `5%`)     | `2.9%` (`fwdEps $1.68`)       | `n/a` (`w_curr = 0%`)              | `n/a`                     | **Silent `-34.5%` regime crossing:** Fell from `$64.52` (`2026-11-04` `WATCH` journal) to `$42.25` below `$47.81` `V_buy` with no SEC filing while `evidence_against[0]` still states it misses the `12%` hurdle.                                    |

---

## 3. Mathematical & CLI Specification (`scripts/analysis/belief_gap.py`)

### 3.1 CLI Interface & Parity Rules

```bash
# Single ticker human-readable brief (localhost parity: fund_data.json + holdings_details.json)
venv/bin/python -m scripts.analysis.belief_gap --ticker ANET

# Portfolio-wide summary table + ranked surprisal queue across all tracked configs
venv/bin/python -m scripts.analysis.belief_gap --all

# Ignore fund_data.json price override; evaluate <SYM>.json snapshot strictly on-disk
venv/bin/python -m scripts.analysis.belief_gap --ticker GOOG --snapshot-only

# Machine-readable JSON output for tests and agent consumption
venv/bin/python -m scripts.analysis.belief_gap --ticker PDD --json
```

- **Read-only guarantee:** Never mutates `data/`, never makes network calls, runs in `<100ms` using stdlib + `scripts.analysis.sync_configs.solve_gh7_kelly`.
- **Price & weight resolution (matching `js/pages/analysis/lab.js`):**
    1. Effective `price`: `model.preferences.overrides.price` if finite and `> 0`; else `data/fund_data.json[SYM]` (unless `--snapshot-only`); else `market.price`.
    2. Portfolio weights `w_curr`: For symbols in `data/holdings_details.json`, compute `value_i = float(shares_i) * price_i` across all held symbols and normalize `w_curr = value_sym / sum(value)`. If `holdings_details.json` is absent or `--snapshot-only` is passed without holdings, fall back to `position.shares * price` across `data/analysis/*.json`.
    3. Effective `eps`: `model.preferences.overrides.eps` if finite and `!= 0`, else `market.eps`.
    4. Effective `div`: $\text{clamp}(\text{dividendYield} / 100, 0, 0.25)$.
    5. Deadband: $\delta = \max(0.005, 0.10 \cdot w_{\text{max}})$, matching `decision.js:856`.

### 3.2 Step 0 — Basis & Hygiene Checks (False-Surprise Filter)

Emit structured anomaly flags before scenario inversions:

1. **`FWD_EPS_DIVERGENCE`:** Triggered when `market.forwardEps > 0` and $\lvert \text{forwardEps} / \text{eps} - 1 \rvert > 0.15$. Report counterfactual `V_buy(forwardEps)`, `E[CAGR](forwardEps)`, and `½K(forwardEps)`.
2. **`DRIVER_SCENARIO_DRIFT`:** For any active scenario with `drivers.derivedEps > 0`, compare against $\text{eps} \cdot (1 + g_i)^T$; trigger when relative gap exceeds `5%`.
3. **`EV_MC_DISTORTION`:** Triggered when `enterpriseValue > 0`, `marketCap > 0`, and `enterpriseValue / marketCap` lies outside `[0.75, 1.25]` (net-cash pile or heavy net debt distorting P/E).
4. **`JOURNAL_ACTION_CONFLICT`:** Triggered when latest `decision_journal` (sorted ascending by ISO `date`, matching `decision.js:163-187`) records `WATCH` while `P_0 <= V_buy`, or records `HOLD` while $\lvert w_{\text{curr}} - w_{\text{rec}} \rvert > \delta$, or `belief_state.as_of` is older than `30` days.
5. **`CAP_BREACH`:** Triggered when $w_{\text{curr}} > w_{\text{max}} + \delta$.

### 3.3 Step 1A — Price-vs-Value Expectations Inversion (`V_buy` Primary, `V_fair` Secondary)

For anchor rate $r \in \{r_{\text{target}}, r_{\text{bench}}\}$ and required terminal wealth $TV^{\ast}(r) = P_0 (1 + r)^T$:

- **Implied Bear Probability** ($p_{\text{bear}}^{\ast}$): Let $TV_{\text{non-bear}} = \frac{\sum_{i \neq \text{bear}} p_i TV_{i,T}}{1 - p_{\text{bear}}}$. When $TV_{\text{non-bear}} \neq TV_{\text{bear}, T}$:

$$
p_{\text{bear}}^{\ast}(r) = \frac{TV_{\text{non-bear}} - TV^{\ast}(r)}{TV_{\text{non-bear}} - TV_{\text{bear}, T}}
$$

- **Tail-Space Diagnostics:**
    - If $TV^{\ast}(r) < \min_i TV_{i,T}$ ($p_{\text{bear}}^{\ast} > 1$): emit **`UNMODELED_LEFT_TAIL`** (market prices a catastrophe state worse than 100% Bear).
    - If $TV^{\ast}(r) > \max_i TV_{i,T}$: emit **`UNMODELED_RIGHT_TAIL`** (market prices S-curve optionality above 100% Bull).
- **Implied Base EPS CAGR** ($g_{\text{base}}^{\ast}$): With $TV_{\text{base}}^{\ast}(r) = \frac{TV^{\ast}(r) - \sum_{i \neq \text{base}} p_i TV_{i,T}}{p_{\text{base}}}$, return $\bigl(TV_{\text{base}}^{\ast}(r) / [\text{eps} \cdot PE_{\text{base}} (1 + d)^T]\bigr)^{1/T} - 1$ if $TV_{\text{base}}^{\ast}(r) > 0$, else `null` (`IMPOSSIBLE_BASE_ONLY`).
- **Implied Uniform Growth Shift** ($\Delta g^{\ast}$): 80-step bisection on $\Delta g \in [-0.95, 2.0]$ solving $\sum_i p_i \text{eps} \max(10^{-9}, 1 + g_i + \Delta g)^T PE_i (1 + d)^T = TV^{\ast}(r)$.
- **Implied Base Exit P/E** ($PE_{\text{base}}^{\ast}$): $TV_{\text{base}}^{\ast}(r) / [\text{eps} (1 + g_{\text{base}})^T (1 + d)^T]$ when $TV_{\text{base}}^{\ast}(r) > 0$, plus uniform multiple scalar $\kappa^{\ast}(r) = P_0 / V(r)$.

### 3.4 Step 1B — Revealed-Preference GH-7 Kelly Inversion

When $w_{\text{curr}} > 0$ and $\lvert w_{\text{curr}} - w_{\text{rec}} \rvert > \delta$, let $w_{\text{target}} = \min(w_{\text{curr}}, w_{\text{max}})$ (capped at `kellyScale * 1.0`, since `KELLY_FRACTION_CAP = 1.0`):

1. **Implied Volatility** ($\sigma^{\ast}$): Since GH-7 Kelly is monotonically non-increasing in $\sigma$ for excess-return distributions, bisect $\sigma \in [0, 3.0]$ (60 iterations) to solve $\text{kellyScale} \cdot \text{solveGh7Kelly}(\text{rets}, \sigma^{\ast}) = w_{\text{target}}$ when reachable (`UNREACHABLE` if even $\sigma = 0$ falls short of $w_{\text{target}}$ or $w_{\text{target}} > \text{kellyScale}$).
2. **Implied Kelly Growth Shift** ($\Delta g_{\text{kelly}}^{\ast}$): Holding $\sigma$ fixed, bisect $\Delta g \in [-0.8, 2.0]$ (60 iterations) solving $\text{kellyScale} \cdot \text{solveGh7Kelly}(\text{rets}(\Delta g), \sigma) = w_{\text{target}}$.
3. **Counterfactual Forward-EPS Half-Kelly** ($\tfrac{1}{2}K(\text{forwardEps})$): Recompute annualized scenario returns replacing `eps` with `market.forwardEps` (when `> 0`) and report $\text{kellyScale} \cdot \text{solveGh7Kelly}(\text{rets}_{\text{fwd}}, \sigma)$.

### 3.5 Step 2 — Expected Information Gain (EIG) Sensitivity & Epistemic Context

Rank investigation targets deterministically so `/thesis-update <SYM> gap` starts from the highest-leverage assumptions:

1. **Scenario Wealth Shares & Elasticities:** For each active scenario $i$, compute terminal-wealth contribution $s_i = \frac{p_i TV_{i,T}}{E[TV_T]}$, exit-multiple elasticity $E_{\text{exitPe}, i} = s_i$, and growth-factor elasticity $E_{1 + g_i} = T \cdot s_i$, sorted descending by $s_i$.
2. **Driver Build Shares:** For any scenario carrying `drivers.revenueBuild`, rank each revenue leg $k$ by revenue share $\text{valueB}(k) / \text{derivedRevenueB}$ alongside its `sources` and `drivers.falsifiers` prediction IDs.
3. **Active Epistemic State Digest:** Surface `belief_state.as_of`, `thesis_intact_probability`, `confidence`, `belief_state.open_questions`, unresolved `predictions[]` sorted by `target_date` (marking overdue / due within 30 days), and `industry_thesis` path (for Markov-blanket peer checks).

---

## 4. `/thesis-update <TICKER> gap` Protocol Specification

Extend `.agents/skills/thesis-update/SKILL.md` (with a matching cross-reference in `.agents/skills/deep-research/SKILL.md`):

1. **Step 0 — Run Deterministic Gap Brief:**
    - Execute `venv/bin/python -m scripts.analysis.belief_gap --ticker <TICKER>`.
    - Triage **Step 0 Hygiene Flags** first: if the gap is explained by `FWD_EPS_DIVERGENCE`, `DRIVER_SCENARIO_DRIFT`, or `EV_MC_DISTORTION`, verify the exact accounting basis in the latest 10-Q/10-K/20-F via `filings_adapter` before searching external narratives.
2. **Step 1 — Bayesian Hypothesis Reversal ("Prove Market / Sizing Gap Right"):**
    - Frame the investigation explicitly around the inverted numbers: _"To justify `P_0` at hurdle (`12%`), Base EPS CAGR must be `g_base*` (or Bear prob `p_bear*`); to justify held weight `w_curr`, volatility must be `σ*` or forward EPS `fwdEps` must hold."_
    - Query `filings_adapter` (`list`, `candidates`, `verify`), check `industry_thesis` peer/customer catalysts if `industry_thesis` is set, and inspect primary IR/regulatory sources since `belief_state.as_of`.
    - **Escalation guardrail (Q7):** Stay single-agent inline by default. If `UNMODELED_LEFT_TAIL` / `UNMODELED_RIGHT_TAIL` fires or primary evidence spans multiple un-ingested filings/peers, ask the user before invoking 4-subagent `/deep-research` (`~15x` token cost).
3. **Step 2 — Close the Free-Energy Loop in Canonical Git Artifacts:**
    - **Case A — Model was missing real evidence / basis drift:** Propose surgical patches to `data/analysis/<TICKER>.json` (`scenarios`, `drivers`, `overrides.eps`, `thesis_intact_probability`), `docs/thesis/<TICKER>.md`, and `data/analysis/<TICKER>.evidence.jsonl`; convert new falsifiers into dated `predictions[]` entries; re-run `venv/bin/python -m scripts.analysis.sync_configs --ticker <TICKER>`.
    - **Case B — Market is overreacting / existing scenarios confirmed:** Append a `decision_journal` entry recording the rejected market-implied numbers (`g_base*`, `p_bear*`, or `½K` tension rationale) with a next `review_date`, bump `belief_state.as_of`, and surface the validated pragmatic action (`BUY`, `ADD`, `TRIM`, or explicit cap-override rationale).

---

## 5. Implementation Plan — Locked Work Orders

Ready for execution via `/implement-action-items` or inline step-by-step verification:

### `WO1` — Implement `scripts/analysis/belief_gap.py` & `tests/python/test_belief_gap.py`

- **Files to create/touch:**
    - Create `scripts/analysis/belief_gap.py`
    - Create `tests/python/test_belief_gap.py`
    - Optionally add convenience target `belief-gap` to `Makefile` (`$(PY) -m scripts.analysis.belief_gap --all`)
- **Implementation details:**
    - Reuse `solve_gh7_kelly` from `scripts.analysis.sync_configs` (zero duplicated quadrature code).
    - Implement `analyze_ticker_gap(...)` and `analyze_portfolio_gaps(...)` returning a typed dict (`--json`) plus a concise human/agent CLI formatter (`--ticker <SYM>`, `--all`, `--snapshot-only`, `--data-dir`).
    - Keep all functions within `xenon` complexity bounds (cyclomatic complexity `<= B` / small pure helpers) and strict `mypy` typing (`scripts/` + `tests/python/`).
- **Test coverage (`>= 90%` diff-coverage):**
    - Normal 3-scenario inversion parity: verify `V_buy(g_base*) == P_0` and `V_buy(p_bear*) == P_0` to `1e-6` round-trip accuracy.
    - Tail-bound detection: `UNMODELED_LEFT_TAIL` when $P_0 < TV_{\text{bear}} / (1 + r)^T$ and `UNMODELED_RIGHT_TAIL` when $P_0 > TV_{\text{bull}} / (1 + r)^T$.
    - Kelly inversions: verify `solve_gh7_kelly` at solved $\sigma^{\ast}$ and $\Delta g_{\text{kelly}}^{\ast}$ reproduces $\min(w_{\text{curr}}, w_{\text{max}}) / \text{kellyScale}$ within `1e-4`, plus `UNREACHABLE` handling when $w_{\text{curr}} = 0$ or target exceeds cap.
    - Basis & hygiene flags: `FWD_EPS_DIVERGENCE`, `DRIVER_SCENARIO_DRIFT`, `EV_MC_DISTORTION`, `JOURNAL_ACTION_CONFLICT`, `CAP_BREACH`, `--snapshot-only` vs. `fund_data.json` + `holdings_details.json` weighting, and Gate-1 broken graceful degradation (`CBRS` fixture).
- **Verify:**

```bash
venv/bin/pytest tests/python/test_belief_gap.py -q && venv/bin/ruff check scripts/analysis/belief_gap.py tests/python/test_belief_gap.py && venv/bin/mypy scripts/analysis/belief_gap.py tests/python/test_belief_gap.py && venv/bin/xenon --max-absolute B --max-modules A --max-average A scripts/analysis/belief_gap.py
```

### `WO2` — Wire `/thesis-update <TICKER> gap` & `/deep-research` + Sync Commands

- **Files to touch:**
    - `.agents/skills/thesis-update/SKILL.md`
    - `.agents/skills/deep-research/SKILL.md`
    - `.claude/commands/thesis-update.md` & `.claude/commands/deep-research.md` (via `scripts/sync_commands.py`)
- **Implementation details:**
    - Add `gap` usage mode (`/thesis-update <TICKER> gap`) to `.agents/skills/thesis-update/SKILL.md` documenting the 3-step FEP Gap-Audit flow (`belief_gap.py` Step 0 → "Prove Market Right" confirm pass + `industry_thesis` check + Q7 escalation prompt → canonical JSON/journal/predictions closure).
    - Add a 2-line pre-flight note to `.agents/skills/deep-research/SKILL.md` Step 1 (`Internal state` worker) instructing ticker runs to execute `venv/bin/python -m scripts.analysis.belief_gap --ticker <TICKER>` so all four workers + red team anchor on exact market-implied expectations.
    - Run `venv/bin/python scripts/sync_commands.py` to regenerate `.claude/commands/`.
- **Note on ordering:** Execute `WO2` **after** `WO1` creates `scripts/analysis/belief_gap.py` so `tests/python/test_doc_tool_references.py` passes immediately.
- **Verify:**

```bash
venv/bin/python scripts/sync_commands.py && make sync-check && venv/bin/pytest tests/python/test_skills.py tests/python/test_doc_tool_references.py -q && npx markdownlint-cli2 .agents/skills/thesis-update/SKILL.md .agents/skills/deep-research/SKILL.md
```

### `WO3` — Architecture Cross-Links & Full CI Gate Verification

- **Files to touch:**
    - `docs/fermat-pascal-kelly-system.md` (add 1-line pointer in §4 Bayesian Updating Layer to `docs/research/fep-belief-update-design.md`)
    - `docs/analysis-decision-chart-design.md` (add pointer for out-of-band belief auditing when `plot valuation` surfaces large valuation/Kelly gaps)
- **Verify:**

```bash
npx prettier --write docs/fermat-pascal-kelly-system.md docs/analysis-decision-chart-design.md docs/research/fep-belief-update-design.md && make precommit-fix
```

---

## 6. Phase 2 — Hierarchical First-Principles Prior (`金融` Deck) & Bi-Directional Memory Reconsolidation

### 6.1 The Missing Generative Layer: $q_{\text{json}}(\theta)$ as a Lossy Projection of $\psi_{\text{anki}}$

Phase 1 (`WO1–WO3`) closed the loop between Market Price ($P_0$), Portfolio Allocation ($w_{\text{curr}}$), and the Parametric Scenario Config ($q_{\text{json}}(\theta)$ in `data/analysis/<TICKER>.json`), treating Anki strictly as a **downstream write sink (`COMMIT → DISTILL`)** via `/anki-capture`.

However, the investor's first-principles knowledge universe was researched and consolidated into the **`金融` Anki deck** _before_ `data/analysis/<TICKER>.json` and `docs/thesis/<TICKER>.md` existed. Under Active Inference, variational free energy decomposes into a **hierarchical prior-divergence (complexity)** term plus an **empirical observation-accuracy** term:

$$
F = \underbrace{D_{\text{KL}}\!\bigl[q_{\text{json}}(\theta) \,\|\, p(\theta \mid \psi_{\text{anki}})\bigr]}_{\text{Projection loss vs. 金融 first-principles prior}} - \underbrace{\mathbb{E}_{q_{\text{json}}}[\ln p(o_{\text{filings}, P_0} \mid \theta)]}_{\text{Empirical accuracy on recent filings \& price}}
$$

Auditing only $q_{\text{json}}(\theta)$ against $o_{\text{filings}, P_0}$ leaves `/thesis-update <TICKER> gap` blind to $p(\theta \mid \psi_{\text{anki}})$:

1. **Revealed-Preference Misattribution:** When $w_{\text{curr}} \gg w_{\text{rec}}$, a 2-way audit cannot distinguish **(a)** uncompiled causal priors in `金融` (structural unit-economics floors or switching-cost mechanics) that justify tighter downside bounds from **(b)** a stale pre-system mental card refuted by post-card disclosures, or **(c)** unanchored sizing drift.
2. **Missing Prior Precision** ($\Pi$): In FEP, prediction error updates are scaled by inverse-variance precision ($\Pi_{\text{obs}} / (\Pi_{\text{prior}} + \Pi_{\text{obs}})$). The local Anki graph and review logs already encode both **structural precision** (PageRank centrality over explicit cross-references) and **cognitive consolidation precision** (review stability: `reps`, `ivl`, `lapses`).
3. **Unreconsolidated Biological Memory:** When a `gap` audit falsifies a pre-system causal syllogism (e.g., _"Ethernet wins therefore Arista wins"_ in `data/analysis/ANET.json`), patching `<TICKER>.json` alone leaves any corresponding flashcard intact — so FSRS continues rehearsing a refuted prior across future review cycles.

```mermaid
flowchart LR
    ANKI["金融 Deck (Local Staged Notes, Graph & FSRS Stats)"] -->|"Step 0B: anki_prior"| PRIOR["Prior Brief: Consolidated Hubs, Fragile Gaps, 1-Hop Blanket"]
    PV["plot valuation"] --> BG["belief_gap.py (Inversions + EIG)"]
    BG & PRIOR --> TRI["Step 1: 3-Way FEP Triangulation (P0 x q_json x q_anki)"]
    TRI -->|"1. Uncompiled Prior"| COMP["Compile mechanism -> scenarios / drivers / thesis"]
    TRI -->|"2. Falsified Card"| DUAL["Patch JSON + stage 金融 card reconsolidation"]
    TRI -->|"3. Market Mispricing"| ACT["High-Π conviction -> decision_journal -> Act"]
    TRI -->|"4. Unanchored Drift"| TRIM["Flag governance cap / sizing trim"]
```

---

### 6.2 Local Architecture, Privacy Boundary & Cross-Repo Wiring Gaps

**Strict Privacy Invariant (matching `~/dev/anki/docs/anki-knowledge-graph-architecture.md`):** Full card fields (`flds`), user `tags`, and private topic distributions under `~/dev/anki/data/cloudflare/` are private R2-gated data and must **never** be copied, quoted, hardcoded, or summarized into git-tracked docs, source code, test fixtures, or `data/` artifacts in public repositories. All local prior caches live strictly under gitignored `.agents/state/`.

Read-side prior retrieval requires **zero external APIs and zero live Anki Desktop dependency**, reading local exports in `~/dev/anki` when present and failing open cleanly in CI:

- **Private Staged Note Fields (`~/dev/anki/data/cloudflare/collection/notes.json.gz`):** Local R2-staged note records (`guid`, `mid`, `flds`, `tags`, `deck`) filtered at runtime to `deck == "金融"`.
- **Precomputed Knowledge Graph (`~/dev/anki/graph/graph_data.json`):** Deck-scoped nodes (`id` = `guid`, `label`, `pagerank`) and weighted intra-deck cross-reference edges (`source`, `target`, `weight`).
- **Offline Review Telemetry (`~/dev/anki/data/anki/{notes,cards}.json.gz`):** Anonymized scheduling records joinable offline via `guid ↔ nid` to obtain `reps`, `lapses`, `ivl`, `factor`, and `due`.

| FEP Capability                                                                       | Existing Infrastructure                                                                                                                             | Code-Verified Gap                                                                                                                                                                                                                     |
| :----------------------------------------------------------------------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Bilingual Prior Retrieval** ($\psi_{\text{anki}}$)                                 | Local staged `notes.json.gz` (`~/dev/anki`) · BM25 + dense RRF in `~/dev/networking/tools/research/search_chunks.py` · `jieba` in `anki_density.py` | `search_chunks.py` indexes `networking/research/` courseware only using `\b\w+\b`; `fund`'s `venv` is stdlib-only (`stdlib` CJK unigrams/bigrams + ASCII tokens avoid new pip deps).                                                  |
| **Structural Precision & 1-Hop Markov Blanket** ($\Pi_{\text{struct}}, \mathcal{B}$) | `graph_data.json` (`~/dev/anki`) · `~/dev/networking/tools/research/anki_graph_bridge.py`                                                           | `AnkiGraphBridge` matches front `label` with ASCII-only `\b[A-Za-z0-9_-]{3,}\b`, missing CJK concept titles and ignoring `links` 1-hop neighborhood traversal.                                                                        |
| **Offline Memory Precision** ($\Pi_{\text{mem}}$)                                    | `cards.json.gz` + `notes.json.gz` (`~/dev/anki`) · `~/dev/networking/tools/research/anki_retention.py`                                              | `anki_retention.py` queries live `AnkiConnect` (`127.0.0.1:8765`) — failing open to `[]` whenever Anki Desktop is closed instead of reading local `.json.gz` exports.                                                                 |
| **Legacy Card Reconsolidation**                                                      | `~/dev/networking/tools/research/anki_generator.py` (`--import`, `--update`) + `anki_card_validator.py` + `anki_density_gate.py`                    | `update_reviewed_cards()` resolves `note_id` exclusively via `networking/research/.anki_coverage.json` (`chunk_id`), so pre-system cards (keyed by `guid`/`nid`) cannot be updated in place without explicit `guid`/`note_id` lookup. |

---

### 6.3 Enhanced `/thesis-update <TICKER> gap` Architecture

1. **Step 0B — Offline Prior & Blanket Brief (`scripts/analysis/anki_prior.py`):**
    - Run alongside `belief_gap.py` over local `~/dev/anki` exports (caching a gitignored index under `.agents/state/` keyed on source `mtime`, and gracefully returning a skipped status in CI or hosts without `~/dev/anki`).
    - Auto-seed queries from public `<TICKER>.json` fields (`symbol`, `name`, `drivers`, `open_questions`, `industry_thesis`) plus optional gitignored local alias/tag-exclusion rules (`.agents/state/anki_prior_config.json`) and CLI `--query`; rank with CJK-bigram + ASCII BM25 and expand 1-hop along `graph_data.json` edges to surface Markov-blanket mechanism hubs.
    - Partition retrieved priors into **Consolidated Hyperpriors** (`ivl >= 180d`, `reps >= 3`, `lapses == 0`), **Fragile / Recent Priors** (`lapses >= 1` or `ivl < 90d` or `reps <= 2`), and **Uncovered EIG Drivers** (`0` matching cards).
2. **Step 1 — Three-Way Surprisal Triangulation** ($P_0 \times q_{\text{json}} \times q_{\text{anki}}$):
    - Classify each price or Kelly gap into one of four regimes before proposing edits:
        - **Regime 1 · Uncompiled Prior (Projection Loss):** High-precision `金融` mechanisms explain the conviction behind `w_curr` and hold up against primary SEC/IR sources, but `<TICKER>.json` lacks them → compile into `scenarios`, `drivers`, `exitPe` anchors, or `thesis_intact_probability` (strictly after `verify >= 0.60` primary-source confirmation; `risk.volatility` stays market-derived).
        - **Regime 2 · Falsified Legacy Prior:** Market + recent primary disclosures refute a causal rule recorded in a pre-system `金融` card → update `<TICKER>.json` **and** stage a surprisal-matched `金融` reconsolidation action (suspend + tag refuted note `superseded` via AnkiConnect, and import a fresh `ivl = 0` replacement card via `/anki-capture` so FSRS actively rehearses the new posterior).
        - **Regime 3 · High-Precision Market Mispricing:** Both $q_{\text{anki}}$ and $q_{\text{json}}$ align and survive the "Prove Market Right" confirm pass → log high-$\Pi$ conviction in `decision_journal` (citing public primary sources only) and surface pragmatic action (`BUY`/`ADD`/`HOLD`).
        - **Regime 4 · Unanchored Sizing Drift:** Neither `金融` priors nor primary filings support `σ*` / `Δg_kelly*` → surface explicit governance `TRIM` / cap-override decision without bending scenario inputs.
3. **Step 2 — Precision-Modulated EIG & Bayesian Inertia:**
    - Prioritize inline primary-source checks on `driverSensitivity × PriorFragility` (uncovered drivers and fragile/lapsed hubs first).
    - Apply precision-weighted inertia: overturning a high-PageRank, consolidated structural prior requires direct primary-source falsification (`filings_adapter verify >= 0.60`), whereas peripheral/unconsolidated assumptions update readily.
4. **Step 3 — Bi-Directional Memory Reconsolidation (`金融` Write-Back):**
    - **New structural discoveries & falsified-prior replacements:** Feed into `/anki-capture` (`ivl = 0`) using CJK-aware hub matching so new card fronts wire into existing `金融` PageRank hubs; suspend + tag any falsified legacy `note_id` as `superseded` after user confirmation.
    - **Non-falsifying refinements on Basic cards:** Stage an explicit `note_id` update in `.agents/state/anki_cards.jsonl` via `anki_generator.py --update` to preserve FSRS `ivl`/`reps`.

---

### 6.4 Locked Phase 2 Design Decisions (`Q8–Q13`, `/grill-me` Resolved)

| Branch                                                                   | Locked Decision                                                                                                                                                                                                                                                                                                                                                                                                      |
| :----------------------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Q8 · Repo Ownership & Read CLI Surface**                               | **Standalone stdlib `scripts/analysis/anki_prior.py` in `fund`.** Reads local `~/dev/anki` exports offline, caches deck-scoped index state in gitignored `.agents/state/`, and fails open cleanly when `~/dev/anki` is absent (e.g., CI); AnkiConnect write/validation/bridge gates remain in `~/dev/networking`.                                                                                                    |
| **Q9 · Retrieval & Markov-Blanket Scope**                                | **Two-stage Graph-Seeded Hybrid Retrieval.** Auto-seed queries from public `<SYM>.json` (`symbol`, `name`, `drivers`, `open_questions`, `industry_thesis`) + optional gitignored `.agents/state/anki_prior_config.json` (for private CJK aliases and off-domain tag exclusions) + `--query`; rank via stdlib CJK unigram/bigram + ASCII BM25 and expand 1-hop along `graph_data.json` edges for Markov-blanket hubs. |
| **Q10 · Prior Precision** ($\Pi_c$) **Definition**                       | **Orthogonal 2D Buckets (`PageRank ⊥ FSRS`).** Rank retrieved priors by relevance × `PageRank` percentile, tagging each card `Consolidated` (`ivl >= 180d`, `reps >= 3`, `lapses == 0`) vs `Fragile/Recent` (`lapses >= 1` or `ivl < 90d` or `reps <= 2`), plus flagging `Uncovered EIG Drivers` (`0` matching cards).                                                                                               |
| **Q11 · Allowed Model Coupling** ($q_{\text{anki}} \to q_{\text{json}}$) | **Scenarios, `drivers`, `exitPe` anchors, and `thesis_intact_probability` only (after primary-source confirm pass `>= 0.60`).** Keep `risk.volatility` market-derived — never override `volatility` downward from qualitative card conviction.                                                                                                                                                                       |
| **Q12 · Legacy Card Reconsolidation Policy**                             | **Surprisal-Matched Reconsolidation (Human-Gated).** When primary evidence falsifies a legacy card, suspend + tag the old `note_id` as `superseded` via AnkiConnect and import a fresh `ivl = 0` posterior card via `/anki-capture` so FSRS actively schedules early repetitions; reserve in-place `updateNoteFields` (by `note_id`) for non-falsifying refinements on Basic cards.                                  |
| **Q13 · Public Repo Provenance & Privacy Boundary**                      | **Strictly Ephemeral Anki Reads, Public-Source-Only Git Writes.** Keep `anki_prior.py` outputs strictly in chat + gitignored `.agents/state/`; git-tracked `fund` files (`docs/thesis/`, `decision_journal`, `*.evidence.jsonl`) cite only public primary sources — zero private card text, tags, counts, or `guid`s.                                                                                                |

---

## 7. Phase 2 Implementation Plan — Locked Work Orders (`WO4–WO6`)

Ready for execution via `/implement-action-items` or inline step-by-step verification:

### `WO4` — Implement `scripts/analysis/anki_prior.py` & `tests/python/test_anki_prior.py` (`fund` repo)

- **Status (2026-12-02):** **Complete.** Implementation notes: the entity seed group needs one matching term, other groups need `max(2, ceil(0.3 × terms))`; CJK is tokenized as bigrams (isolated characters as unigrams); pure-digit tokens and generic corporate suffixes are dropped; ranking is BM25 × `(0.25 + 0.75 × PageRank percentile)`; blanket hubs rank by seed-link count, then PageRank.

- **Files to create/touch:**
    - Create `scripts/analysis/anki_prior.py`
    - Create `tests/python/test_anki_prior.py`
- **CLI & Architecture Details:**
    - Interface: `venv/bin/python -m scripts.analysis.anki_prior --ticker <SYM> [--query "<extra terms>"] [--top <N>] [--anki-root <PATH>] [--config <PATH>] [--no-cache] [--json]`.
    - **Fail-open guarantee:** When `--anki-root` (default `~/dev/anki` or `$ANKI_REPO_ROOT`) or staged files (`data/cloudflare/collection/notes.json.gz`, `data/anki/notes.json.gz`, `data/anki/cards.json.gz`, `graph/graph_data.json`) are absent, exit `0` with `{"available": false, "reason": "..."}` (or a 1-line human notice) and never fail CI.
    - **Mtime-keyed local cache:** Materialize deck-filtered index metadata in gitignored `.agents/state/anki_prior_cache.json.gz` keyed on input files' `(mtime_ns, size)` so a warm-cache run takes ~1.5s versus ~9s cold on the real corpus (measured 2026-12-02).
    - **Privacy-clean config:** Read optional gitignored `.agents/state/anki_prior_config.json` (`{"aliases": {"SYM": [...]}, "exclude_tags": [...]}`) with zero private tags or private card strings hardcoded in source or tests.
    - **Retrieval & Precision:** Tokenize normalized HTML-stripped `flds` into ASCII alphanumeric tokens + CJK unigrams/bigrams; compute Okapi BM25 per seed group (`ticker/entity`, each `drivers.revenueBuild` leg, `open_questions`); expand 1-hop `graph_data.json` neighbors to emit Markov-blanket hubs; classify `Consolidated` (`ivl >= 180`, `reps >= 3`, `lapses == 0`) vs `Fragile/Recent` (`lapses >= 1` or `ivl < 90` or `reps <= 2`) and list `uncoveredDrivers`.
    - Keep all functions within `xenon` complexity bounds (`<= B`) and strict `mypy` typing.
- **Test coverage (`>= 90%` diff-coverage using synthetic fixtures only):**
    - Synthetic `.json.gz` + `graph_data.json` tmpdir fixtures testing CJK + English BM25 ranking, tag exclusion via config, 1-hop Markov-blanket neighbor expansion, `guid ↔ nid` review join (`Consolidated` vs `Fragile/Recent`), `uncoveredDrivers` detection, cache invalidation on `mtime` change, and fail-open behavior when `anki_root` is missing.
- **Verify:**

```bash
venv/bin/pytest tests/python/test_anki_prior.py -q && venv/bin/ruff check scripts/analysis/anki_prior.py tests/python/test_anki_prior.py && venv/bin/mypy scripts/analysis/anki_prior.py tests/python/test_anki_prior.py && venv/bin/xenon --max-absolute B --max-modules A --max-average A scripts/analysis/anki_prior.py
```

### `WO5` — Upgrade CJK Graph Bridge, Offline Retention & Reconsolidation Gates (`networking` repo)

- **Status (2026-12-02):** **Complete** (implemented in `~/dev/networking`: CJK bigram + longest-run indexing and `get_neighbor_hubs()` in `anki_graph_bridge.py`, offline staged-export fallback in `anki_retention.py`, explicit `"note_id"` `--update` + `--supersede-notes` in `anki_generator.py`, and synthetic-fixture tests in `tools/research/__tests__/`; verified via `xenon`, `make test-py`, `make test`, `make test-nas`, `make lint`, `thinking-check`, `bot-pr-check`, `type`, `sync-check`, and `prettier --check` over tracked files).

- **Files to touch in `~/dev/networking` (separate commit & `make precommit` gate in `~/dev/networking`):**
    - `~/dev/networking/tools/research/anki_graph_bridge.py`: extend node indexing and `get_related_hubs()` to tokenize CJK concept terms alongside ASCII tokens and expose `get_neighbor_hubs(guids, top_n)` over `self.links`.
    - `~/dev/networking/tools/research/anki_retention.py`: add offline fallback reading `~/dev/anki/data/anki/{notes,cards}.json.gz` when `AnkiConnect` (`127.0.0.1:8765`) is unreachable so `--gaps` and `--stable` work offline.
    - `~/dev/networking/tools/research/anki_generator.py`: (1) allow optional explicit `"note_id"` in `anki_cards.jsonl` entries during `--update` for in-place Basic card refinements without requiring a prior `.anki_coverage.json` entry; (2) add `--supersede-notes <nid1> [<nid2> ...]` (suspends cards of those notes via AnkiConnect `suspend` and appends tag `superseded` via `addTags`, logging to `anki_review.jsonl`).
    - `~/dev/networking/tools/research/__tests__/`: unit tests with synthetic fixtures covering CJK hub matching, offline retention fallback, explicit `note_id` `--update`, and `--supersede-notes`.
- **Verify:**

```bash
cd ~/dev/networking && python3 -m pytest tools/research/__tests__/ -q && make precommit
```

### `WO6` — Wire `/thesis-update` & `/anki-capture` Skills + Full CI Gate (`fund` repo)

- **Status (2026-12-02):** **Complete.**

- **Files to touch (execute after `WO4` lands `scripts/analysis/anki_prior.py`):**
    - `.agents/skills/thesis-update/SKILL.md`: add Step 0B (`venv/bin/python -m scripts.analysis.anki_prior --ticker <TICKER>`), the 4-regime 3-way FEP triangulation (`Uncompiled Prior`, `Falsified Legacy Prior`, `Market Mispricing`, `Unanchored Sizing Drift`), `Q11` volatility guardrail, `Q12` surprisal-matched reconsolidation handoff, and `Q13` public-source-only git privacy rule.
    - `.agents/skills/anki-capture/SKILL.md`: document `--supersede-notes <nid>` for falsified legacy cards and explicit `"note_id"` support in `--update` for Basic refinements.
    - `.claude/commands/thesis-update.md` & `.claude/commands/anki-capture.md` (regenerated via `scripts/sync_commands.py`).
- **Verify:**

```bash
venv/bin/python scripts/sync_commands.py && make sync-check && venv/bin/pytest tests/python/test_skills.py tests/python/test_doc_tool_references.py -q && npx prettier --write .agents/skills/thesis-update/SKILL.md .agents/skills/anki-capture/SKILL.md docs/research/fep-belief-update-design.md && npx markdownlint-cli2 .agents/skills/thesis-update/SKILL.md .agents/skills/anki-capture/SKILL.md docs/research/fep-belief-update-design.md && make precommit-fix
```
