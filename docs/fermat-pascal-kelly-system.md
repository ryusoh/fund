# Financial Valuation & Portfolio Decision Architecture

**Start with the question you need to answer.** A scenario describes what a
business could earn. Its probability and terminal value determine a return
distribution. Sizing asks how much risk to accept. A separate private process
records forecasts before outcomes arrive and measures how well they worked.

- **What is the business worth?** Follow the [worked example](#23-worked-example)
  and the return equations in §2.
- **Why did a verdict change?** Check input ownership in §1, then follow
  [the decision gates](#4-deterministic-3-gate-decision-engine) and sizing in §3.
- **Is the model improving?** Use the [research guide](operations/valuation-research.md)
  for the experiment map, denominators, controls and interpretation.
  A research result cannot issue an order or change the live policy.

For offline traces and before/after comparisons, see
[maintaining the financial model](agents/financial-maintenance.md).

This is the canonical specification for the Python pipeline and browser.
The historical filename keeps existing references stable.

## System Map

| Layer                          | Sections | Responsibility                                                                |
| ------------------------------ | -------- | ----------------------------------------------------------------------------- |
| Evidence & data foundation     | §1       | Universe, field ownership, generated-data boundaries, and evidence provenance |
| Valuation                      | §2       | Fermat–Pascal scenario total return, expected CAGR, and entry-value curves    |
| Position sizing                | §3       | GH-7 Kelly, BRB drawdown constraints, and joint portfolio optimization        |
| Decisions                      | §4       | Deterministic thesis, valuation, and sizing gates                             |
| Learning & research operations | §5       | Belief gaps, knowledge priors, calibration, monitoring, and audit workflows   |
| Portfolio attribution          | §6       | Risk-adjusted performance and multi-factor attribution                        |
| Extensions                     | §7       | Implemented and deferred research layers, with promotion rationale            |

### End-to-End Architecture & Feedback Loop

```mermaid
flowchart TB
    A["Thesis and scenario assumptions"] --> C["Validated ticker configuration"]
    B["Quotes and holdings"] --> C
    C --> D["Terminal wealth by scenario"]
    D --> E["Return and entry thresholds"]
    D --> F["Kelly sizing and policy cap"]
    E --> G["Decision gates"]
    F --> G
    G --> H["Board and chart"]
    C -.-> I["Private forecast records"]
    J["Filings and adjusted closes"] --> I
    I --> K["Paired scores and uncertainty"]
    K -.-> L["Research review"]
```

_Fig. 1. Decision and research paths. Solid arrows show calculation inputs.
The dotted branch copies evidence into research and sends results to review.
A reviewed change to assumptions starts a new decision cycle._

**Trace one symbol.** The pipeline reconciles holdings and the watchlist,
refreshes market fields and derives metrics in
[`sync_configs.py`](../scripts/analysis/sync_configs.py). The browser
[`decision.js`](../js/pages/analysis/decision.js) evaluates the inputs and
displays a verdict. The joint portfolio optimizer answers a different question
about correlated positions (§3.4). The monitoring and attribution reports
in §§5–6 help diagnose a change. Neither a favorable backtest nor a new
research weight replaces a reviewed ticker assumption.

**Two clocks.** A quote can move a decision today. The private ledger keeps
the original input, forecast and scoring rule for that decision date.
A later outcome can inform a future research forecast without revising
the original. Follow [the study map](operations/valuation-research.md#study-map)
before comparing two reports.

## Documentation Map

| Concern                               | Canonical Location                                                                            | Notes                                                   |
| ------------------------------------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Math, data contract & decision engine | [docs/fermat-pascal-kelly-system.md](fermat-pascal-kelly-system.md)                           | This document                                           |
| Terminal decision UI & charts         | [docs/ui/analysis-ui.md](ui/analysis-ui.md)                                                   | `plot decision` (`p dec`), Decision Board & Chart       |
| Thesis authoring & gap-audit workflow | [thesis-update SKILL](../.agents/skills/thesis-update/SKILL.md)                               | `/thesis-update`, `/deep-research`, `/anki-capture`     |
| Watchlist ticker onboarding           | [watchlist-add SKILL](../.agents/skills/watchlist-add/SKILL.md)                               | `/watchlist-add <TICKER>`; full initial analysis parity |
| Investment thesis markdown template   | [docs/thesis-template.md](thesis-template.md)                                                 | Template for `docs/thesis/<TICKER>.md`                  |
| SEC EDGAR filings adapter             | [docs/data/filings-adapter.md](data/filings-adapter.md)                                       | `scripts.analysis.filings_adapter` CLI & confirm pass   |
| Portfolio risk & factor attribution   | [scripts/ratios/calculate_ratios.py](../scripts/ratios/calculate_ratios.py)                   | Plus `scripts/analysis/factor_attribution.py`           |
| FEP belief-gap & Anki prior design    | [docs/research/fep-belief-update-design.md](research/fep-belief-update-design.md)             | `belief_gap.py` & `anki_prior.py` rationale + work logs |
| Decision chart design rationale       | [docs/research/analysis-decision-chart-design.md](research/analysis-decision-chart-design.md) | Archived research & completed WO1–WO8 history           |
| Tier-B extensions & review rationale  | [docs/research/kelly-tier-b-design.md](research/kelly-tier-b-design.md)                       | Roadmap designs; see also `kelly-system-review.md`      |
| Compounding research & Anki loop      | [docs/research/compounding-research-engine.md](research/compounding-research-engine.md)       | Synthesis of filings, evidence logs, and `金融` capture |

---

## 1. Data Contract, Universe & Ownership

### 1.1 Tracked Universe & Sync Hygiene

- **Universe definition:** `data/holdings_details.json` (active positions)
  $\cup$ `data/analysis/watchlist.json` (zero-position watchlist, e.g.
  `{"tickers": ["AEHR"]}`).
- **Orphan pruning:** `scripts/analysis/sync_configs.py` deletes any
  `data/analysis/<SYM>.json` outside that union — register a new watchlist
  ticker in `data/analysis/watchlist.json` before creating its config. Non-ticker
  metadata files exempt from pruning are defined centrally in
  `scripts/analysis/constants.py` (`NON_TICKER_ANALYSIS_FILES`: `index.json`,
  `watchlist.json`, `event_flags.json`, `risk_policy.json`, `alerts.json`,
  `screener_universe.json`, `screener_public.json`).
- **Scoped updates:** For single-ticker thesis updates, always pass
  `--ticker <SYM>` (`venv/bin/python -m scripts.analysis.sync_configs --ticker <SYM>`).
  Other configs are read to rebuild `data/analysis/index.json` without
  refreshing unrelated tickers' `market` blocks. Full-universe refreshes are
  handled by the nightly `analysis-sync.yml` workflow.
- **Generated & policy auxiliary artifacts:** `data/analysis/<SYM>.history.json` holds
  compact 2Y weekly unadjusted closes (`auto_adjust=False`) plus cached TTM EPS
  for Decision Chart rendering. `data/analysis/risk_policy.json` holds the
  author-owned Munger-calibrated portfolio risk policy,
  `data/analysis/screener_universe.json` holds the curated circle-of-competence
  screening buckets, `data/analysis/screener_public.json` holds the weekly
  public financial-only screener snapshot (populated by
  `.github/workflows/screener-sync.yml` with zero Anki fields for `/terminal/`
  `stats screen`), and `data/analysis/alerts.json` holds the pipeline-owned
  active monitor snapshot.

### 1.2 Field Ownership & Schema Contracts

Edit [reviewed assumptions](../valuation/assumptions/) in
`valuation/assumptions/<SYM>.json`. Each file holds the full authored sections
for one company. The sync replaces those sections together, so deleting a
reviewed override clears it. It preserves registered forecast origins and
unreviewed filing obligations across runs. Keep `position.constraints` in the
source and put a discretionary range in top-level `fairValueRange`. The sync
projects it to `derived.fairValueRange`. For operating models, edit the fleet
and equipment inputs. The sync calculates the exit economics and EPS path.
Other driver schedules keep the author's check totals for reconciliation.

Run the ticker sync after any source edit or accepted parameter or checkpoint
update. Review both the source and the generated `data/analysis/<SYM>.json`.
Register new symbols and create their source first. Removing an investment
from the tracked universe leaves its reviewed assumptions available.

Keep reviewed event plans in `valuation/events/<SYM>.json`. Sync publishes
plans for tracked tickers to `data/analysis/events/<SYM>.json` for the
dashboard. A ticker sync updates only that ticker's plan. A full sync
removes obsolete exports and verifies the published plans against their sources.

- **Pipeline-owned (`sync_configs.py`):** `market.*` (including
  `nextEarningsDate`, `consensusEpsCagr2y`, `fcfPerShare`,
  `sbcAdjustedFcfPerShare`, `fcfConversion`, `netShareChange3y`,
  `fundamentalStability`, `historicalMultiples`, and `insiderActivity`),
  `position.shares`, `derived` (`expectedMultiple`, `expectedCagr`, `kelly`,
  `entryPriceForTarget`, `edge`), and `<SYM>.history.json`. Live prices,
  multiples, and engine outputs belong only in pipeline-owned fields and dated
  historical logs (`decision_journal` and thesis §8.2), never in `belief_state`,
  scenario notes, or evidence prose.
- TSM enterprise value uses USD market capitalization plus TWD debt less
  cash converted at the matching session's TWD per USD close. The same
  rate converts EBITDA. Inspect `market.enterpriseFx` for inputs. Require a
  recent quarter and agreement between quoted ADS price times share count
  and market capitalization. Per-share filing evidence is a separate check.
  Missing comparable trailing earnings, stale periods and inconsistent
  share counts each leave filing coverage pending.
- The original [TSM bridge](thesis/TSM.md) has a dated source in the
  December 24 review. Its exact driver block can carry that date into
  `refresh.drivers.base.sourceDate`. A modified model needs its own
  date. The usual 120-day expiry and model reconciliation still apply.
- **Author-owned (Human / `/thesis-update`):** `scenarios[]` (`prob`,
  `growth.epsCagr`, `valuation.exitPe`), optional `drivers`, `belief_state`,
  `predictions[]`, `decision_journal[]` (including optional git-tracked
  `artifact_path` under `docs/` and `thesis_commit` git SHA; local
  `session_id` / `agent_provider` / `resume_hint` live strictly in gitignored
  `.agents/state/session_index.json`), `model.preferences.overrides.*`, and
  optional `model.preferences.preferredMetric` (`pe` | `pfcf` | `ev_ebitda` |
  `pb_roe` | `p_affo`).
- **Dividend yield unit:** `market.dividendYield` is stored in percentage points
  (`0.32` means `0.32%`) and normalized via
  `clamp(dividendYield / 100, 0, 0.25)` in both `scenario_math.py` and
  `js/pages/analysis/decision.js`.
- **EPS resolution & overrides:** When `trailingEps` is omitted by upstream
  metadata (e.g., ETFs such as `VT`), `sync_configs.py` derives
  `market.eps = price / pe`. To model guided non-GAAP or normalized operating
  EPS, set `model.preferences.overrides.eps` from a sourced calculation; when
  positive and finite, it supersedes `market.eps`.
- **Thesis-intact probability:** `belief_state.thesis_intact_probability`
  (`0`–`1`, optional) is set only from an explicit primary-source thesis review
  and is the sole field eligible for Decision Gate 1's `< 0.15` kill check.
  Legacy `belief_state.probability` is preserved untouched and never copied or
  inferred from scenario probabilities or `confidence`.

#### Eligibility and publication

[Source eligibility](../scripts/analysis/valuation_freshness.py) is evaluated
at observation time and again at use. Deadlines are exclusive. The first
matching row applies, and every new observation re-evaluates all conditions.

| Condition                                              | State                  | Available outputs                                        |
| ------------------------------------------------------ | ---------------------- | -------------------------------------------------------- |
| Missing, future or expired valuation clock             | `blocked`              | Neither                                                  |
| Current valuation with an event hold                   | `event_only`           | Reviewed event case only                                 |
| Current valuation with missing or expired sizing clock | `valuation_only`       | Standard valuation                                       |
| Both clocks current                                    | `valuation_and_sizing` | Standard valuation and sizing subject to financial gates |

Legacy research snapshots without a refresh ledger retain their original
behavior. The current sync always applies the clocks to reviewed sources.
See [the refresh procedure](operations/valuation-research.md#scheduled-valuation-refresh)
for incremental rebuilds and publication checks.

### 1.3 Sequential Evidence Log (`valuation/evidence/<SYM>.jsonl`)

Each `valuation/evidence/<SYM>.jsonl` is an append-only JSONL stream of
evidence entries (`date`, `claim`, `source_url`, `direction`, `strength`,
`valid_from`, `valid_to`, optional `thesis_commit_ref`, and optional
`artifact_path`), validated by `tests/python/test_evidence_jsonl.py`
(`valid_to: null` while active; set `valid_to` when superseded rather than
mutating history). Primary SEC filings are ingested and claim-verified via
`scripts/analysis/filings_adapter.py` (`ingest` before `list` / `verify`; see
[docs/data/filings-adapter.md](data/filings-adapter.md)), whose confirm-pass
confidence feeds `valuation/evidence/<SYM>.jsonl` and `verify_thesis.py`'s
`SEC_CONFIRM_GATE`. Prediction Brier scoring is implemented by
`computeBrierScore()` in `js/pages/analysis/bayes.js` and surfaced in
`buildDecisionSnapshot()` (`js/pages/analysis/decision.js`).

### 1.4 Frontend Consumption & Verification Parity Gates

Generated artifacts (`data/analysis/index.json`, `<SYM>.json`,
`<SYM>.history.json`, `event_flags.json`, and `screener_public.json`) are
consumed client-side with zero backend compute: `js/pages/analysis/decision.js`
executes valuation, GH-7/BRB Kelly, and 3-Gate verdicts;
`js/transactions/terminal/handlers/analysis.js` prints the `/terminal/` `plot
valuation` Portfolio Decision Board as a terminal text table, while
`js/pages/analysis/decisionChart.js` renders per-ticker Decision Charts (UI
layout spec in [docs/ui/analysis-ui.md](ui/analysis-ui.md)); and
`js/pages/analysis/lab.js` powers interactive belief-gap scenario testing.

Every new `scripts/analysis/*.py` module should wire its execution path on first
landing: nightly refresh (`sync_configs.py` / `analysis-sync.yml`), periodic
audit (`prediction-sweep.yml` / `quarterly-audit.yml`), live-repo `pytest`
ledger validation, or intentionally local/interactive CLI usage.

Cross-layer mathematical and documentation consistency is enforced continuously:

| Verification Gate                                          | Scope & Invariants Enforced                                                                                             |
| ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `tests/python/test_math_properties.py`                     | Hypothesis invariants: GH-7 FOC & monotonicity, BRB duality, Jensen & scaling identities, capped-simplex & joint KKT    |
| `tests/python/test_analysis_math_parity.py`                | Live, edge, and randomized Hypothesis Python-vs-JS differential fuzzing (`1e-4` tolerance)                              |
| `tests/python/test_doc_math_parity.py`                     | Canonical spec constants vs. Python/JS defaults and live `docs/thesis/*.md` vs. `data/analysis/*.json` scenarios        |
| `scripts/analysis/verify_thesis.py` (`make verify-thesis`) | Thesis-update gates (`SCENARIO_PROB_SUM`, `THESIS_MD_SCENARIO_PARITY`, driver drift, checkpoints, SEC confirm, privacy) |

```mermaid
flowchart LR
    S["Documented defaults"] --> T["Contract tests"]
    M["Thesis scenarios"] --> T
    J["Ticker JSON"] --> T
    P["Python math"] --> D["Differential tests"]
    B["Browser math"] --> D
    P --> I["Property tests"]
    T --> V["Verification"]
    D --> V
    I --> V
```

_Fig. 2. Verification checks consistency, implementation agreement and mathematical
invariants. Forecast accuracy requires separate out-of-sample outcomes._

---

## 2. Scenario Total-Return & Expected CAGR Model

Python ([`scenario_math.py`](../scripts/analysis/scenario_math.py)) and JS
(`js/pages/analysis/decision.js`) implement identical calculations and are
gated for parity within `1e-4` on `expectedMultiple`, `expectedCagr`,
`fullKelly`, and `scaledKelly`.

### 2.1 Scenario Design Invariants

- Use a discrete scenario set (typically Bull / Base / Bear with
  $\sum_i p_i = 1$). Include an explicit bear / left-tail state so tail metrics
  and Kelly feasibility bounds remain well-posed.
- For eligible base cases, freeze partial P/E reversion at underwriting
  in `valuation/exit-pe/<SYM>.json`. Document departures with a sourced
  numerical reconciliation. See the [calculation and evidence rules](operations/valuation-research.md#base-exit-pe-in-production).
  Review bear and bull by preserving their prior percentage distances
  around the new base. Review crossings without clipping the base. Verify
  each scenario’s operating economics and reconcile final ordering.
- Scenario returns are total return: reinvested dividends/distributions over
  horizon $T$ compound alongside terminal price appreciation.

### 2.2 Core Formulas

For scenario $i$ over horizon $T$ with effective entry price $P_0$, effective
EPS $\text{eps}$, normalized dividend rate $d$, growth rate $g_i$ (`epsCagr`),
optional 2-stage near-term growth $(g_{\text{near},i}, T_{\text{near},i})$,
optional annual dilution drag $\delta_{\text{dil}}$ (`dilutionRate`),
optional net cash per share $C_{\text{net}} \cdot h_{\text{cash}}$ (`netCashPerShare` $\times$ `cashHaircut`),
and exit multiple $\text{exitPe}_i$:

$$
\begin{aligned}
\text{eps}_{i,T} &=
\frac{\text{eps}\,(1+g_{\text{near},i})^{T_{\text{near},i}}
(1+g_i)^{T-T_{\text{near},i}}}{(1+\delta_{\text{dil}})^T},\\
P_{i,T} &= \text{eps}_{i,T}\,\text{exitPe}_i+C_{\text{net}}h_{\text{cash}},\\
TV_{i,T} &= P_{i,T}(1+d)^T,\\
M_i &= TV_{i,T}/P_0,\qquad r_i=M_i^{1/T}-1 .
\end{aligned}
$$

Use a common currency per share and annual decimal rates. Without a valid
near-term stage set $T_{\text{near},i}=0$. Dilution defaults to zero and
must lie in $[0,1)$. The cash coefficient credits the stated fraction of
net cash only for a finite amount and $0<h_{\text{cash}}\le1$. Otherwise
the credit is zero. The Python calculation divides dividend percentage
points by 100 and clamps the rate to $[0,0.25]$. Missing yield defaults
to zero. Invalid or nonpositive terminal prices invalidate the calculation.

When a scenario supplies `valuation.exitCashPerShare`, that amount replaces
the market cash credit, including when the amount is zero. Use an operating
multiple and operating EPS with interest removed. The scenario balance is
already per diluted share at the stated exit. Rerun the cash schedule for
a different horizon. A dated model can set `preferences.fiscalEnds` and
`growth.interimEps` for signed interim observations. The first observation
falls after the fractional stub, followed by annual steps. The terminal
CAGR still determines the final EPS. Annual checkpoints preserve fiscal
years after resolution. Quarterly monitoring interpolates the observations
on the modeled 52/53-week calendar, using optional `overrides.ttmEps` as the
starting trailing-four-quarter anchor when `overrides.eps` is an annualized
run rate. A taxed operating forecast without a trailing anchor skips quarterly
proposals. With `burnIn.priorQ4EbitM`, roll four quarters of EBIT before tax
using prior Q4 and current Q1 actuals, equal remaining quarters in the first
year and even quarterly allocations thereafter. This takes precedence over
interpolation. Suppress forward EPS counterfactuals on the operating basis.
For models with `model.burnIn`, rate-sensitivity curves shift the
operating fade required return, cash yield, and benchmark in parallel.

- `terminalPrice` stays price-only ($P_{i,T}$); `terminalTotalValue` ($TV_{i,T}$),
  CAGRs, and Kelly sizing compound reinvested dividends ($d$).
- **Expected terminal wealth & Mean-wealth CAGR (`expectedCagr`):**

$$
E[TV_T] = \sum_i p_i\,TV_{i,T}, \qquad
\text{Mean-wealth CAGR} = \left(\sum_i p_i M_i\right)^{1/T} - 1
$$

- **Geometric expected CAGR (`Geo`):**

$$
\text{Geo} = \exp\!\left(\frac{1}{T}\sum_i p_i \ln M_i\right) - 1
$$

`Mean-wealth CAGR` measures expected terminal wealth growth (the UI labels it
`Mean`, while the JSON schema key remains `expectedCagr`). `Geo` penalizes
dispersion (Jensen's inequality) and gates `DEEP_VALUE` in Gate 2.

- **Benchmark edge (display only):** `edge = Mean-wealth CAGR - benchmark`
  (Kelly sizing uses the risk-free rate $r_f$, never the benchmark index).
- **Iso-CAGR entry-value curves:**

$$
V(r, t) = \frac{E[TV_T]}{(1 + r)^{T - t}}, \qquad 0 \le t \le T
$$

At $t = 0$, $V(r_{\text{tgt}}, 0)$ is `entryPriceForTarget` (the Buy/Fair
boundary) and $V(r_f, 0)$ is the risk-free floor (the Rich/Overvalued
boundary).

---

### 2.3 Worked example

Suppose a one-year investment costs 100 currency units per share. Starting
EPS is 5. With no dividends, dilution or cash credit, two equally probable
outcomes give the following values.

| Outcome | EPS growth | Terminal EPS | Exit P/E | Terminal value | Return |
| ------- | ---------: | -----------: | -------: | -------------: | -----: |
| Down    |         0% |            5 |       15 |             75 |   −25% |
| Up      |        20% |            6 |       25 |            150 |   +50% |

Expected wealth is 112.50. The mean return is 12.50%, while
$\sqrt{0.75\times1.50}-1\approx6.07\%$ is the geometric rate. At a
10% target the entry threshold is $112.50/1.10\approx102.27$.
Even though 100 clears the price test, a 6.5% benchmark exceeds the
geometric rate, so Gate 2 assigns FAIR. A favorable expected payoff
alone cannot establish a buy verdict.

For a 4% cash rate and zero residual volatility, the excess returns are
$-0.29$ and $0.46$. The first-order condition in §3 gives
$f^{\ast}=1.04(0.46-0.29)/(2\times0.46\times0.29)\approx0.663$.
Half-Kelly gives 33.1% before caps. A hypothetical 10% cap limits the
sizing target to 10%. Gate 3 still uses the valuation zone and current
holding. These are synthetic inputs for checking units and decision order.

---

## 3. GH-7 Volatility-Blended Discrete Kelly Sizing

Single source of truth: `solve_gh7_kelly` in
`scripts/analysis/kelly_math.py` and `solveGh7Kelly` in
`js/pages/analysis/decision.js`.

### 3.1 Quadrature Expansion & Monotone Bisection

**Volatility decomposition.** Read $\sigma$ from `overrides.volatility`,
`risk.volatility` or `market.volatility`, in that order. For sizing, interpret
the annualized estimate as the target standard deviation of a single draw
of the annualized return. This is a modeling assumption. Let $G_i=1+r_i$
denote annualized gross growth in scenario $i$. For an independent shock
$Z$ with mean one,

$$
\mathrm{Var}(GZ)=\mathrm{Var}(G)+\mathbb{E}[G^2]\mathrm{Var}(Z),
\qquad
\sigma_{\mathrm{resid}}^2 =
\frac{\max(0,\sigma^2-\mathrm{Var}(G))}{\sum_i p_i G_i^2}.
$$

`residualVolatility` is the standard deviation of the multiplier. When
the scenario spread already exceeds the target, the board reports
`SCENARIO VOL FLOOR` and retains the scenario distribution. Missing,
negative, non-finite or unrepresentable risk inputs withhold sizing.

**Discrete GH-7 shock.** Solve for $s \ge 0$ by bisection at the seven
probabilists' Gauss–Hermite nodes. Enforce the two moments on the actual
discrete support.

$$
Z_k(s)=\frac{\exp(s z_k)}{\sum_j w_j\exp(s z_j)},\qquad
\sum_k w_k (Z_k-1)^2 = \sigma_{\mathrm{resid}}^2,\qquad
1 + R_{i,k} = G_i Z_k,\qquad p_{i,k}=p_iw_k .
$$

With zero residual risk retain $(p_i,r_i)$ directly.

**Long-only log-utility optimization:** With risk-free numeraire
`DEFAULT_RISK_FREE_RATE = 0.04` and `KELLY_FRACTION_CAP = 1.0`, solve:

$$
f^{\ast} = \arg\max_{f \in [0, 1]} \sum_{i,k} p_{i,k} \ln\!\bigl(1 + r_f + f(R_{i,k} - r_f)\bigr)
$$

via 80-step monotone bisection on the first-order condition
$\sum p_{i,k}(R_{i,k} - r_f)/(1 + r_f + f(R_{i,k} - r_f)) = 0$, tightening
the upper bound below $(1 + r_f)/(r_f - R_{i,k})$ for every losing state
$R_{i,k} < r_f$. Assets with non-positive excess log-utility derivative at
$f = 0$ receive $f^{\ast} = 0$.

**Scaled & capped recommendation:** $f_{\text{scaled}} = \text{kellyScale} \cdot f^{\ast}$
uses the ticker's configured scale, with `0.5` as a fallback. The capped target is
$w_{\text{rec}} = \min(f_{\text{scaled}}, w_{\max})$. Legacy hand-set
`position.maxKellyWeight` values are never used as overrides.

### 3.2 Financing Asymmetry & BAB Guardrail

Per Frazzini–Kabiller–Pedersen (2018), long-only sizing (`cap = 1.0`) uses
$r_f = 4\%$. Any future levered extension (`cap > 1.0`) must step up financing
cost above $f = 1$ to real margin borrowing cost ($r_{\text{borrow}} > r_f$) and
pair with drawdown-constrained sizing
([docs/research/kelly-tier-b-design.md](research/kelly-tier-b-design.md), Design 2) — retail margin is callable and expensive, unlike Berkshire's sticky,
non-callable insurance float. Pair high-volatility concentrated holdings against
risk-adjusted Sharpe / `BAB` attribution (§6) so leverage-constrained high-beta
exposure is not mistaken for alpha.

### 3.3 Busseti–Ryu–Boyd Drawdown-Constrained Kelly & Probability Bound

Following Busseti, Ryu & Boyd (2016, _Risk-Constrained Kelly Gambling_,
arXiv:1603.06183), we pair unconstrained GH-7 Kelly with a convex moment bound
over the exact same GH-7 state set $(p_{i,k}, R_{i,k})$. For drawdown tolerance
$(\alpha, \beta)$ — defaulting to `DEFAULT_MAX_DRAWDOWN = 0.30` ($\alpha = 1 -
0.30$) and `DEFAULT_DRAWDOWN_TOLERANCE = 0.05` — define risk-aversion exponent
$\lambda = \ln\beta / \ln(1 - d_{\max})$. When portfolio gross returns satisfy

$$
\mathbb{E}\!\left[\bigl(1 + r_f + f(R_{i,k} - r_f)\bigr)^{-\lambda}\right] \le 1
$$

the model gives a bound on the probability of crossing a fixed wealth
floor **if this inequality holds conditionally at every step**. With
positive gross wealth factors and a position chosen before each return,
$(W_t/W_0)^{-\lambda}$ is then a nonnegative supermartingale. Ville's
inequality yields

$$
\Pr\!\left(\inf_{t\ge0} W_t < \alpha W_0\right)
\le \alpha^\lambda = \beta .
$$

This concerns initial wealth. A 30% decline from a later peak can occur
entirely above the floor. A fitted one-period distribution alone cannot
verify the conditional assumption for future markets.

- **Implementation:** `solve_brb_kelly` and `compute_brb_drawdown_bound` in
  [kelly_math.py](../scripts/analysis/kelly_math.py) correspond to
  `solveBrbKelly` and `computeBrbDrawdownBound` in the browser. See the
  differential tests in §1.4.

- **Single-asset raw vs. excess-over-risk-free behavior:** In 1D isolation against
  $r_f = 4\%$, the raw moment bound is naturally slack on single stocks with
  moderate `fullKelly` (the cash cushion $(1+r_f)^{-\lambda} < 1$ absorbs most
  of the risk, binding mainly on near-100% positions such as `VT`), whereas the
  discounted excess over $r_f$ variant (`excess_only=True`) reduces near
  lognormality to $f_{\text{BRB}} \approx \frac{2}{\lambda+1} f^{\ast}$ while
  penalizing severe discrete Bear tails more sharply than uniform Half-Kelly.
- **Role in Gate 3.** The configured fractional Kelly and position cap set
  `targetWeight` for single-ticker verdicts. `brbKelly` and
  `brbDrawdownBound` (evaluated at `scaledKelly`) are diagnostic risk readouts
  and prerequisites for any future `cap > 1.0` levered sizing.

With negative cash returns, the raw constraint may fail at zero and
at full Kelly but hold between them. Both engines first search the convex
moment for a feasible point, then solve toward full Kelly. Infeasible cases
return an unavailable diagnostic. Cash-relative constraints keep their
original reference.

For ticker scenarios, growth and exit assumptions determine terminal wealth.
Conflicting stored multiples or annualized returns invalidate the scenario.
The diagnostic checks cached multiples and annual returns against the
authored scenario before repricing a counterfactual. A held position with
missing shares or an unavailable mark blocks normalization of the book.
Standalone event outcomes can supply a precomputed multiple, with its
annualized return derived from the same horizon.

### 3.4 Joint Multi-Asset BRB Portfolio Optimizer

Single-ticker sizing treats each holding against cash in isolation and misses
cross-asset co-movement. The
offline CLI `scripts/analysis/portfolio_kelly.py` (`make portfolio-kelly`) solves
the joint multi-asset BRB problem over `data/historical_prices.json` and
per-ticker `data/analysis/<SYM>.json` expectations:

1. **Expected return and historical risk.** Align the most recent 252
   consecutive returns across names on the scheduled US equity calendar.
   Intersect these dates with the unfilled `^GSPC` observations. A missing
   asset or reference price invalidates both adjacent returns. Reject gaps
   in the fitted window and a stale endpoint. Use the most recently completed
   New York session by default. For historical inputs pass `--as-of YYYY-MM-DD`
   with the matching archived snapshot. The reference must be present.
   The risk backtest also checks the scheduled sessions independently of VT,
   including the training period. For single-name volatility
   use only the latest uninterrupted run. Recenter each risky gross column
   multiplicatively to mean $(1+\sum_i p_i r_i)^{1/252}$ and add cash.
   Correlations and contemporaneous shock dates are preserved. Volatility
   scales with the column. The annual mean matches the single-name Kelly
   distribution. The annualized expected terminal wealth in `targetCagrs`
   remains a separate valuation quantity. The daily model assumes constant
   weights with rebalancing and a repeatable empirical risk distribution.
2. **Dual-bisection projected-gradient solver:** Maximizes
   $\mathbb{E}[\ln(r_t^\top b)] - \nu\,\mathbb{E}[(r_t^\top b)^{-\lambda}]$ over
   the capped simplex intersected with `thematicClusters` linear constraints
   $\{0 \le b \le w_{\max},\; \sum_{i \in C} b_i \le w_{\text{cluster},C},\; \sum b_i = 1\}$
   via Barzilai–Borwein projected gradient (`solve_penalized_kelly`, using
   exact KKT breakpoint projection `project_constrained_simplex` for disjoint
   clusters with Dykstra alternating-projection fallback for overlapping
   clusters) and bisection on
   $\nu \ge 0$ (`solve_joint_brb_kelly`) until $\mathbb{E}[(r_t^\top b)^{-\lambda}] \le 1$.
   The policy must declare a list of clusters. An empty list explicitly
   opts out. Supply unique identifiers, unique members within each group
   and fractional thresholds with `0 <= warn <= critical <= 1`. Invalid or
   unreadable inputs stop the optimizer before a constrained result is emitted.
   The step-size estimate removes the gradient component normal to the
   simplex. The solver checks projected stationarity before returning and
   reports an error when it cannot certify a feasible allocation.
3. **Diagnostic output.** Compare current, scaled, capped, uncapped and
   stressed allocations under base returns. The table reports pre-cost
   annualized geometric growth, volatility, exact empirical 5% expected
   shortfall (including fractional tail observations), the initial wealth
   floor bound, PCA concentration, theme exposure and shared macro stress.
   For repeated macro states, compute the conditional probability-weighted
   five-year wealth and derive its annual equivalent. A repeated state
   with no probability mass is undefined. A sum of
   standalone targets has its own risk bound.
4. **Re-optimization.** The `robust` block compares fixed and refitted
   allocations under initial turnover costs, adverse means, then an extra
   simultaneous worst-marginal day per 252 observations (at least one).
   Illustrative defaults are 10 bp on each risky purchase or sale,
   a shift of up to five probability points from the highest-return
   states to the lowest, and a three percentage point annual haircut.
   Change these with `--trade-cost-bps`, `--probability-mass` and
   `--stress-haircut`. The separate `forecastSensitivity` table keeps
   weights fixed. These are scenarios without estimated frequencies.
5. **Cost and feasibility.** If the initial cost reserve is $c$ as a
   fraction of starting wealth, the remaining loss budget is
   $(d_{\max}-c)/(1-c)$. Bound turnover by current risky exposure plus
   the maximum post-cost risky exposure. Use the resulting conservative
   budget for optimization, then solve the actual self-financing trade
   and check the moment, limits, budget and floor bound. The fitted bound
   excludes later trading costs, impact and taxes. An infeasible budget
   fails the diagnostic.
6. **Sensitivity at fixed weights and after refitting.** `riskSensitivity`
   evaluates 126, 252 and 504 consecutive returns and separately tests the
   annualized expected terminal value, a three-point annual haircut, a 10%
   exit-multiple change in either direction and a five-point bull-to-bear
   probability transfer. The last three perturbations retain the annual
   scenario-mean convention. Missing inputs leave the case unavailable.
   Compare `fixedBound` with `refitBound`, the refitted cash share and
   risky weights under the same caps. The historical section applies current
   and optimized constant weights to raw returns, includes the initial
   wealth in the running peak, and reports the worst session, expected
   shortfall and simultaneous losses. The conditional BRB event refers to
   the initial wealth floor. A peak-to-trough loss measures a different event.

`venv/bin/python -m scripts.analysis.portfolio_stability --samples 64`
resamples 21-session blocks, preserving same-day cross-asset moves. It also
fits 252 sessions before each disjoint 63-session holdout, charges entry,
daily rebalancing and liquidation, and reports traded notional, initial
floor breaches and peak drawdown separately. Current universe, policy and
forecasts are held fixed. This measures risk-sample sensitivity and has
survivorship bias. It cannot establish historical forecasting skill.

### 3.5 Position-Cap Policy (`positionCaps`) & Munger-Calibrated Hybrid Rubric

Single-name `position.constraints.maxWeight` values are **human-owned**
(immutable during `/thesis-update` per `POSITION_CAP_IMMUTABLE` in
`scripts/analysis/verify_thesis.py`) rather than derived from trailing return
volatility. Three structural reasons motivate this boundary:

1. **No volatility double-counting:** GH-7 Kelly, the BRB drawdown bound, and
   `portfolio_kelly.py` already penalize volatility ($\sigma$), discrete Bear
   tails, and empirical cross-asset correlation.
2. **Anti-pro-cyclicality:** Pure volatility caps expand during calm market
   tops and contract during drawdowns when `E[CAGR]` is highest.
3. **Knightian & governance uncertainty + Munger concentration:** Unresolved
   legal/ICFR probes, accounting shifts, and model-misspecification risk are not
   visible in 252-day realized $\sigma$; conversely, high-conviction compounders
   inside the circle of competence should not be artificially "diworsified" to
   pod-shop 5% limits. Separately enforcing `thematicClusters` caps inside
   `portfolio_kelly.py` prevents first-mover bias where an older holding crowds
   out a newer idea's standalone cap.

Each ticker's ceiling follows the hybrid rubric in
`data/analysis/risk_policy.json` (`positionCaps`):

$$
w_{\max,i} = \min\!\Bigl(w_{\text{tier},i},\; w_{\text{loss},i},\; w_{\text{liq},i}\Bigr)
$$

where $w_{\text{loss},i}$ is `maxSingleNameBearNavLoss / bearDrawdown` (`0.10`
max permanent NAV hit, `+0.02` tolerance) and $w_{\text{liq},i}$ is the ADV
exit ceiling from `risk_policy.json` (`liquidity`).

| Tier                   | Qualification Rule                                                         | Tier Cap | Assigned Tickers               |
| :--------------------- | :------------------------------------------------------------------------- | -------: | :----------------------------- |
| `broad_etf`            | Diversified multi-sector ETF (`>= broadEtfMinSectors` sectors)             |    `30%` | `VT` (`30%`)                   |
| `core_compounder`      | `thesis_intact_probability >= 0.80`, clean governance                      |    `25%` | `ANET` (`25%`), `GOOG` (`25%`) |
| `cyclical_or_discount` | `0.50 <= thesis_intact_probability < 0.80` or governance/capex discount    |    `15%` | `NVDA` (`15%`), `PDD` (`15%`)  |
| `probation_watchlist`  | `< 0.50` / unverified ramp / small-cap concentration (`sync_configs` def.) |     `5%` | `AEHR` (`5%`)                  |
| `retired`              | Gate 1 broken / closed thesis                                              |     `0%` | `CBRS` (`0%`)                  |

`scripts/analysis/risk_alerts.py` (`evaluate_cap_policy_alerts`) audits every
tracked config against its tier ceiling and the `10%` (`+2%` tolerance) single-name
bear-loss budget, emitting `CAP_POLICY_DRIFT:<SYM>` on breaches while allowing
stricter discretionary caps (e.g., `AEHR` at `5%`).

---

## 4. Deterministic 3-Gate Decision Engine

`evaluateTickerDecision` in `js/pages/analysis/decision.js` maps market inputs,
scenario model outputs, and live portfolio weights into one deterministic
action verdict.

```mermaid
flowchart TB
    A{"1. Thesis broken?"} -->|Yes| B["Exit if held, otherwise avoid"]
    A -->|No| C["2. Classify price and geometric return"]
    C --> D{"Bands, zone and Kelly available?"}
    D -->|No| E["Hold or watch for data"]
    D -->|Yes| F["3. Apply cap and deadband"]
    F --> G["Verdict for the current position"]
```

_Fig. 3. The thesis override precedes price classification. Missing sizing
inputs suppress a numeric target even in the overvalued zone._

### Gate 1 — Thesis & Data Validity (Value-Trap Override)

Sets `gate1Broken = true` and emits `AVOID · THESIS BROKEN` ($w_{\text{curr}} = 0$)
or `EXIT · THESIS BROKEN` ($w_{\text{curr}} > 0$) when **any** condition holds:

- Latest `decision_journal` entry (sorted ascending by ISO `date`) has
  `action` in `{'CLOSE_LONG', 'EXIT'}`.
- All scenarios have `name` starting with `'RETIRED'` (case-insensitive).
- Effective `eps <= 0` after `model.preferences.overrides.eps`.
- Explicitly reviewed `belief_state.thesis_intact_probability` is present and
  `< 0.15`.

**Two separate staleness scopes:**

- **Per-ticker market staleness:** `market.marketDataUpdatedAt` older than 7
  days marks `⚑ MARKET STALE`; missing timestamp marks `⚑ MARKET AGE UNKNOWN`.
- **Global flag staleness:** `event_flags.generatedAt` older than 7 days marks
  the entire board and every ticker `⚑ FLAGS STALE`.
- **Event & confidence modifiers:** `review-date` flags are active on/before the
  snapshot date; `filing` flags stay active for 30 calendar days; overdue
  predictions require an explicit `review_date` / `dueDate` before the snapshot
  date; `belief_state.confidence < 0.50` adds a review warning.

### Gate 2 — Iso-CAGR Valuation Zones (with `Geo` Guard)

Read these tests **in order**. The first match wins. Invalid bands or
a nonpositive price return `UNAVAILABLE`. The strong hurdle defaults to the
target plus five percentage points. The browser permits a missing geometric
rate in BUY, but requires a finite value for DEEP_VALUE.

| Zone         | First matching condition                                                                          |
| ------------ | ------------------------------------------------------------------------------------------------- |
| `DEEP_VALUE` | $P_0\le V(r_{\text{strong}},0)$ and finite $\text{Geo}\ge r_{\text{tgt}}$                         |
| `BUY`        | $P_0\le V(r_{\text{tgt}},0)$ and either missing/nonfinite Geo or $\text{Geo}\ge r_{\text{bench}}$ |
| `FAIR`       | $P_0\le V(r_{\text{bench}},0)$                                                                    |
| `RICH`       | $P_0\le V(r_f,0)$                                                                                 |
| `OVERVALUED` | Remaining valid prices                                                                            |

Directional trigger readout tracks the Buy/Fair boundary $V_{\text{buy}} = V(r_{\text{tgt}}, 0)$:
`Fair > V_buy` when $P_0 \le V_{\text{buy}}$, `Buy < V_buy` otherwise, with
`triggerDistancePct = V_buy / P_0 - 1` and `nearBoundary = |triggerDistancePct| < 0.02`.

For taxed operating forecasts, the dashboard also discounts probability-weighted
geometric terminal wealth at the benchmark for BUY and at the target for DEEP_VALUE.
Each trigger and chart boundary uses the lower of its mean and geometric prices.
The mean hurdle remains separate for reverse valuation. A nonempty
`preferences.researchHold` explains what remains to verify. Keep the valuation
zone visible, label the threshold for review and withhold sizing until cleared.

### Gate 3 — Sizing Synthesis (Proportional Constantinides Deadband)

With proportional deadband $\delta = \max(0.005, 0.10 \cdot w_{\max})$ and
$\Delta w = w_{\text{rec}} - w_{\text{curr}}$:

- **Kelly unavailable (`null`):** Preserve Gate 2 zone, set `targetWeight = null`,
  flag `⚑ KELLY UNAVAILABLE`, and return `HOLD · DATA` (held) or `WATCH · DATA`
  (unheld) rather than treating Kelly as zero.
- **Deep Value / Buy:** `STRONG BUY` / `BUY · INITIATE` when $w_{\text{curr}} = 0$
  and $w_{\text{rec}} > 0$; `TRIM TO CAP` when $w_{\text{curr}} > w_{\max} + \delta$
  and $w_{\text{rec}} \ge w_{\max}$; `TRIM · OVER KELLY` when
  $w_{\text{curr}} > w_{\text{rec}} + \delta$; `STRONG BUY` / `ADD` when
  $\Delta w > \delta$; `HOLD · AT CAP` when $w_{\max} < w_{\text{curr}} \le w_{\max} + \delta$;
  `WATCH` when $w_{\text{curr}} = w_{\text{rec}} = 0$; otherwise `HOLD · AT TARGET`.
- **Fair:** `TRIM TO CAP` / `TRIM · OVER KELLY` on the same over-target rules;
  otherwise `HOLD` ($w_{\text{curr}} > 0$) or `WATCH` ($w_{\text{curr}} = 0$).
- **Rich:** $w_{\text{rich}} = \min(w_{\text{rec}}, 0.5\,w_{\max})$; `TRIM` if
  $w_{\text{curr}} > w_{\text{rich}} + \delta$, else `HOLD · RICH` (held) or
  `PASS` (unheld).
- **Overvalued:** `SELL / TRIM` ($w_{\text{curr}} > 0$) or `AVOID`
  ($w_{\text{curr}} = 0$).

---

`bin/fund explain VT` runs a local sensitivity scan using the selected
publication and the browser gates. It moves one input at a time, with fixed
shares and all other prices held constant. Price and exit P/E move in
relative units, both EPS growth stages move in percentage points, and
probability moves between the best and worst scenarios. Each direction
uses a 50-step grid and refines the first detected change by bisection.
A null result gives no verified flip within the tested range. A narrow
reversal can escape the grid. The output records assumptions separately
from evidence and leaves holds in force.

## 5. Evidence, Belief, Calibration & Research Operations

Full mathematical derivations and `/grill-me` decisions live in
[docs/research/fep-belief-update-design.md](research/fep-belief-update-design.md).

### 5.1 Belief-gap and knowledge priors

For a first stage longer than one year, optional `growth.firstYearEps`
sets the year-one checkpoint on the same per-share basis as starting EPS.
Interpolate geometrically to that value and then to the original stage target
`starting EPS × (1 + nearTermCagr)^nearTermYears`. Later growth starts from
that target. Changing the timing alone leaves terminal returns and Kelly
unchanged. The historical comparison estimates its own growth when available.

- **Expectations & Kelly Inverter (`scripts/analysis/belief_gap.py`,
  `make belief-gap`):** Read-only, zero-network CLI matching `lab.js` localhost
  parity (`--ticker`, `--all`, `--snapshot-only`, `--json`, `--eps`) with full
  1-stage and 2-stage (`nearTermCagr` / `nearTermYears`) support:
    1. _Step 0 (Hygiene):_ Flags `FWD_EPS_DIVERGENCE`, `DRIVER_SCENARIO_DRIFT`,
       `EV_MC_DISTORTION`, `FCF_EPS_DIVERGENCE`, `HIGH_DILUTION`,
       `EXIT_PE_ABOVE_HISTORY`, `TERMINAL_PEG_CONSISTENCY` (Lynch PEGY +
       Fuller–Hsia H-model FCF-adjusted exit-P/E band), `JOURNAL_ACTION_CONFLICT`,
       and `CAP_BREACH`.
    2. _Step 1A (Price-vs-Value Inversion):_ Dual-anchor (`V_buy` primary,
       `V_fair` secondary) exact market-implied `p_bear*`, `g_base*` (inverting
       Stage-2 fade when 2-stage is active), uniform `Δg*`, and `exitPe_base*`.
    3. _Step 1B (Revealed-Preference GH-7 Kelly Inversion):_ Solves implied
       volatility `σ*`, uniform growth shift `Δg_kelly*`, and counterfactual
       `½K(forwardEps)`.
    4. _Step 2 (EIG Ranking & Structural Diagnostics):_ Ranks scenario parameters
       and `drivers` by log elasticity to prioritize epistemic foraging in
       `/thesis-update <SYM> gap`, and reports `horizonSensitivity` (`T = 3, 5, 10`),
       `priorSensitivity` (3×3 `p_bear ±10pp` × `g_base ±3pp` band with
       `FRAGILE`/`ROBUST` `scaledKelly` spread flag at `15pp`),
       `terminalPegAnchor`, plus `persistentBearBrbBound` (bear-regime BRB drawdown bound).
- **Parameter Proposal Engine (`scripts/analysis/parameter_proposals.py`,
  `make parameter-proposals` / `make parameter-proposals-review`):** Synthesizes
  tier-aligned `horizon` proposals, Stage-1 (`nearTermCagr` / `nearTermYears`)
  Street-anchored proposals (preserving conservative Bear downside),
  driver-reconciled Stage-2 fade rates, Terminal-PEG / H-model exit-P/E checks
  (including proposed-state `PROPOSED_TPEG_WARN` flags), `macroRegimes`/peer-median
  × evidence/checkpoint log-odds probability tilts (with Bear tail floors), and
  `parameter_posteriors.py` (`epsCagr`, `exitPe`, `nearTermCagr`) updates into a
  counterfactual diff surfaced in `triage_brief.py` and `/thesis-update`. Read-only
  by default; opt-in `--interactive` (`y`/`n`/`q`) writes accepted fields to
  `data/analysis/<SYM>.json` only (reconcile `docs/thesis/<SYM>.md` and
  checkpoints afterward so `THESIS_MD_SCENARIO_PARITY` / `test_doc_math_parity.py`
  stay green). Never auto-mutates configs or `risk_policy.json`.

For anchor rate $r \in \{r_{\text{tgt}}, r_{\text{bench}}\}$, define required terminal wealth $TV^{\ast}(r) = P_0 (1 + r)^T$, non-bear wealth $TV_{\text{non-bear}} = \frac{\sum_{i \neq \text{bear}} p_i TV_{i,T}}{1 - p_{\text{bear}}}$, and required base wealth $TV_{\text{base}}^{\ast}(r) = \frac{TV^{\ast}(r) - \sum_{i \neq \text{base}} p_i TV_{i,T}}{p_{\text{base}}}$ (flagging `UNMODELED_LEFT_TAIL` if $TV^{\ast}(r) < \min_i TV_{i,T}$ and `UNMODELED_RIGHT_TAIL` if $TV^{\ast}(r) > \max_i TV_{i,T}$):

$$
p_{\text{bear}}^{\ast}(r) = \frac{TV_{\text{non-bear}} - TV^{\ast}(r)}{TV_{\text{non-bear}} - TV_{\text{bear},T}}, \qquad
g_{\text{base}}^{\ast}(r) = \left(\frac{TV_{\text{base}}^{\ast}(r)}{\text{eps} \cdot \text{exitPe}_{\text{base}} (1 + d)^T}\right)^{1/T} - 1, \qquad
\text{exitPe}_{\text{base}}^{\ast}(r) = \frac{TV_{\text{base}}^{\ast}(r)}{\text{eps}\,(1 + g_{\text{base}})^T (1 + d)^T}
$$

where $g_{\text{base}}^{\ast}(r)$ and the implied base exit multiple require $TV_{\text{base}}^{\ast}(r) > 0$. Uniform growth shift $\Delta g^{\ast}$ runs an 80-step bisection on $[\max(-0.95,\,-(1 + \min_i g_i) + 10^{-4}),\,2.0]$ solving $\sum_i p_i TV_{i,T}(\Delta g) = TV^{\ast}(r)$; Kelly inversions run 60-step bisections toward $w_{\text{target}} = \min(w_{\text{curr}}, w_{\max})$ for $\sigma^{\ast} \in [0, 3.0]$ solving $\text{kellyScale} \cdot f^{\ast}(\sigma^{\ast}) = w_{\text{target}}$ and $\Delta g_{\text{kelly}}^{\ast} \in [\max(-0.8,\,-(1 + \min_i g_i) + 10^{-4}),\,2.0]$ at fixed $\sigma$. Scenario EIG sensitivities rank descending by terminal-wealth share $s_i$:

$$
s_i = \frac{p_i\,TV_{i,T}}{E[TV_T]}, \qquad
E_{\text{exitPe},i} = s_i, \qquad
E_{1 + g_i} = T \cdot s_i
$$

- **Offline `金融` Anki Prior (`scripts/analysis/anki_prior.py`):** Read-only,
  fail-open prior brief from local `~/dev/anki` exports (`--ticker`,
  `--show-body`, `--query`). Surfaces 1-hop Markov-blanket hubs plus 2-hop
  consolidated top-quartile **First-Principles Anchors** (physics/math
  scaling limits qualified by composite structural centrality
  `max(PR_pct, degree_pct)` so long CJK prose fronts with depressed directed
  PageRank still qualify) while respecting the R2 privacy boundary: card
  fields, tags, counts, and `noteId`s stay in chat or gitignored `.agents/state/`
  and are never transcribed into git-tracked `fund` files.

### 5.2 Monitoring, calibration & decision governance

- **Event, Risk-Alert & Calibration Sweeps:**
    - A refresh with `eventHold` blocks ordinary valuation and sizing.
      The analysis page may show a validated event forecast for research.
      Without that forecast the calculation returns no valuation. Both
      paths withhold Kelly sizing until the event review clears.
    - `scripts/analysis/event_scanner.py` scans EDGAR filings
      (`8-K`, `8-K/A`, `6-K`, `6-K/A`, `10-Q`, `10-K`, `20-F`, `40-F`, `S-1`, `424B4`),
      journal `review_date`s and
      upcoming `market.nextEarningsDate` (`earnings_upcoming`) to emit
      `data/analysis/event_flags.json` (with structured `errors[]`,
      `edgarCheckedCount`, and optional `edgarSkippedReason` telemetry). Filing
      acknowledgments live in each `valuation/assumptions/<TICKER>.json` `reviewed_filings[]`
      entry (`url`, `reviewed_date`, and `note`); matching requires the exact filing
      URL, so `/thesis-update` records each explicitly reviewed trigger and regenerates
      `event_flags.json`. `edgarSkippedReason` means EDGAR coverage was skipped (for
      example, when `SEC_USER_AGENT` is unset), not that no filings exist.
    - `scripts/analysis/risk_alerts.py` (`make risk-alerts`) evaluates
      Munger-calibrated Gate 1, valuation zones (`OVERVALUED`/`DEEP_VALUE`),
      `MACRO_STATE_PROB_DRIFT` (divergent probabilities across tickers sharing a
      `macroState`), `CAP_BREACH`, `CAP_POLICY_DRIFT` (tier and `10%` bear NAV-loss cap-policy
      audit via `positionCaps`), look-through sector and thematic cluster caps, trailing
      60-day realized return correlation (`CORR_PAIR` excluding broad
      multi-sector ETFs, plus `CORR_PORTFOLIO_AVG` and the diversification Sharpe
      multiplier $\sqrt{N/(1+(N-1)\bar{\rho})}$, configured in
      `data/analysis/risk_policy.json` `correlation`), `CALIBRATION_ROT`
      (triggered once resolved `N >= minResolved` when rolling `BSS < 0` or
      `meanBias > maxMeanBias`, recommending a `kellyScale` haircut via
      `data/analysis/risk_policy.json` `calibration`), `PORTFOLIO_DRAWDOWN`
      (peak-to-trough `^LZ` drawdown freeze-adds & audit alert via
      `portfolioDrawdown`), `ALPHA_DECAY:PORTFOLIO` (offline-cached FKP
      Newey–West HAC alpha-decay review alert via `alphaDecay`), ADV exit
      liquidity, `PRICE_SHOCK:<SYM>` (recent $2\sigma+$ daily moves),
      `INSIDER_CLUSTER:<SYM>` (Form 4 open-market cluster buying),
      `DATA_STALE:<SOURCE>` (embedded-timestamp freshness SLAs),
      unreviewed filings, overdue predictions, and EDGAR outage telemetry
      against `data/analysis/risk_policy.json`, persists state-diffed
      `data/analysis/alerts.json`, and — together with
      `scripts/analysis/monitor_report.py` (which renders the daily
      performance strip, 14-day catalyst calendar, tracked universe board,
      scenario parameters &amp; proposal-drift table (including `MD_DRIFT` and
      Terminal PEG flags), risk budget/correlation telemetry, top `NEW`
      `FAT_PITCH` screener highlights, and calibration/pipeline health table) — keeps the rolling GitHub Issue
      (`[Monitor] Active Portfolio & Pipeline Alerts`, label `monitor`) open
      and refreshed daily via `.github/workflows/analysis-sync.yml` (with
      edge-triggered comments on transitions),
      `.github/workflows/prediction-sweep.yml` (Monday digest), and
      `.github/workflows/pipeline-failure-alert.yml` (`workflow_run` failure
      watcher). Mechanical $-5\% / -7.5\%$ price stop-losses from pod-shop
      playbooks are intentionally **not** used: at $34\text{--}60\%$ equity
      volatility they fire on routine short-term noise, so position exits remain
      thesis- and calibration-driven via Gate 1 (`thesis_intact_probability`)
      and `calibration_report.py`.
    - `scripts/analysis/prediction_sweeper.py` reports overdue unresolved
      predictions in `data/analysis/*.json`.
    - `scripts/analysis/calibration_report.py` (`make calibration-report`)
      reports portfolio and per-ticker Brier scores, Brier Skill Score, mean
      bias, probability-bucket event rates, numeric forecast `%` errors, scenario
      driver falsifier reconciliation, and missing `checkpoint:*` holdings.
      `compute_brier_summary` excludes auto-derived `checkpoint:*` rows by
      default (surfaced separately under `checkpointSummary`) so headline
      calibration and `CALIBRATION_ROT` use manual forecasts with dated
      registration and outcome availability. Require `registered_date` before
      `outcome_available_date`, then `resolved_date` on or after publication
      and no later than the report date. Preserve the original probability in
      version control. Unverified legacy outcomes stay outside scored counts.
      Weight the mean Brier loss of each `independenceGroup` equally,
      both overall and within each reliability bucket. Each ungrouped
      forecast counts once. The group count sets the low-sample warning
      and alert threshold. Hoeffding intervals assume independent bounded
      group losses. Overlapping horizons and shared shocks can violate
      that assumption. A minimum count alone cannot establish skill.
      Probability proposals additionally require `direction` of `bullish`
      or `bearish` describing what a true outcome means for the thesis.
    - `scripts/analysis/scenario_checkpoints.py` proposes dated annual and
      quarterly (`--quarterly`) EPS-checkpoint predictions from scenario configs
      (honoring `overrides.eps` ahead of `market.eps`, populating
      `modeled_value`/`unit`, and supporting opt-in `--apply` persistence;
      `kelly-tier-b-design.md`, Design 4).
    - `scripts/analysis/parameter_posteriors.py` computes guarded, read-only
      Gaussian parameter diagnostics over `epsCagr`, `exitPe`, and `nearTermCagr`
      from explicit same-unit estimates and standard errors, with
      correlated-evidence caps, conflict review, and disclosed variance floors.
      It cannot modify scenarios, verdicts, or sizing.
    - `scripts/analysis/rolling_origin_evaluation.py` evaluates frozen origins in
      `valuation/parameter-evaluations.json` at historical cutoffs. Resolved
      records score baseline, diagnostic, and eligible posterior errors and
      interval coverage; unresolved or uncertainty-free records remain pending
      or point-estimate-only. No report automatically authorizes promotion.
    - `scripts/analysis/investment_lessons.py` (`make lessons`, `show` /
      `record` / `verify`) maintains the git-tracked cross-ticker investment
      post-mortem ledger (`valuation/lessons.jsonl`), loaded at the start
      of `/thesis-update` and `/deep-research`.
    - `scripts/analysis/price_shocks.py` (`make price-shocks`, `--ticker` /
      `--all` / `--history-file`) ranks the largest historical price moves in
      `data/analysis/<TICKER>.history.json` with period z-scores so research
      dossiers and `/thesis-update` attribute short-term market reaction
      functions (noise vs. Gate 1 thesis killers).
    - `scripts/analysis/passed_tickers.py` (`make passed-tickers`, `show` /
      `record` / `verify`) maintains the git-tracked Stage-0 "Too Hard / Passed"
      ledger (`data/analysis/passed_tickers.jsonl`) checked before launching
      `/deep-research` or `/watchlist-add` fan-outs.
    - `scripts/analysis/xbrl_fundamentals.py` (`make xbrl-fundamentals`, fail-open
      on missing `SEC_USER_AGENT` / `VT`) extracts filing-date-stamped PIT TTM
      diluted EPS (`epsPointInTimeCertified: true` in `<SYM>.history.json`),
      owner-earnings `sbcAdjustedFcfPerShare = (OCF - CapEx - SBC) / dilutedShares`,
      `fcfConversion = FCF / Net Income`, 3Y diluted share-count CAGR
      (`netShareChange3y`), 0–100 `fundamentalStability`
      ($\mathrm{clamp}(100(1 - \sigma/\lvert\mu\rvert), 0, 100)$ across
      Revenue, Net Income, and FCF), and step-held historical P/E quantile bands
      (`peMedian`, `peP25`, `peP75`, `peP90`, `currentPePercentile`) for
      `sync_configs.py` and `belief_gap.py` (`FCF_EPS_DIVERGENCE`: `FCF/NI < 70%`
      or `SBC-adj FCF/EPS < 65%`; `HIGH_DILUTION`: `netShareChange3y > +2.0%/yr`;
      `EXIT_PE_ABOVE_HISTORY`: Base `exitPe > peP90`).
    - `scripts/analysis/insider_activity.py` (`make insider-activity`, fail-open
      on missing `SEC_USER_AGENT` / `VT`) parses Form 4 XML (open-market `P`/`S`
      only, excluding awards/exercises `A`/`M`/`F` and rejecting `DOCTYPE`/`ENTITY`),
      aggregates 90d/365d net share flows, detects multi-insider 90d cluster
      buying (`clusterBuySignal` when $\ge 2$ distinct insiders buy), and feeds
      `sync_configs.py` (`market.insiderActivity`) and `triage_brief.py`
      alongside `event_scanner.py`'s `earnings_upcoming` (`market.nextEarningsDate`
      within 14 days). A repeated accession counts once. Cluster counts use
      reporting-owner CIKs where available, fall back to normalized names and
      exclude unknown owners. Linked employee purchase plan rows are excluded.
      Known depositary ratios convert Form 4 flows to ordinary shares.
      The guarded sync checks the full 365-day filing window, including
      overlapping SEC submission archives. It downloads each distinct Form 4
      and Form 144 in sequence through the shared SEC throttle. Filing volume
      affects runtime. An incomplete index, conflicting accession or failed
      document keeps coverage incomplete and suppresses the opportunity
      signal. Form 144 notices of intent stay separate from executed sales.
    - `scripts/analysis/audit_gates.py` (`make audit-gates`) performs the
      read-only quarterly gate-recalibration audit (trailing 12M Ken French `RF`
      vs. `DEFAULT_RISK_FREE_RATE`, `CALIBRATION_ROT` vs. `kellyScale`,
      `lowSampleKellyAdvisories` while manual `N` is below `minResolved`,
      `scenarioProbMonoculture` across active non-retired scenario vectors,
      `decision_journal[]` directional forward-return hit rates, and static
      `verify_thesis` + Blind Checker telemetry health), scheduled quarterly via
      `.github/workflows/quarterly-audit.yml` onto `[Monitor] Active Portfolio & Pipeline Alerts`.
      Directional journal entries use verified daily USD closes from the
      session after the decision date. Count one direction per ticker and
      entry session. Exclude opposing calls at the same close. Report the
      latest price move separately from fixed 13- and 26-week horizons,
      each rolled forward to a scheduled session. Mark gaps as missing
      and later maturities as pending. Price returns exclude income and
      trading costs. `--as-of` limits observable outcomes. Current
      configurations and holdings still define the universe.
    - `scripts/analysis/triage_brief.py` (`make triage-brief`) builds
      privacy-safe pre-research triage packets (`belief_gap`,
      `calibration_report`, `investment_lessons`, `price_shocks.compute_latest_move`
      2σ move alerts, `market.nextEarningsDate` / `market.insiderActivity`, and
      optional `SEC_USER_AGENT`-gated `filings_adapter` ingest) triggered by
      high-signal alert transitions in `.github/workflows/analysis-sync.yml`.
      The [private research inbox](agentic-harness-architecture.md#from-a-monitor-alert-to-a-verified-fix)
      also groups valuation references, source reviews, insider clusters,
      risk decisions and shared macro families. Compare each reference with
      the automatic estimator's adoption status at publication. When the next
      comparison is unavailable, the previous alert stays pending without
      displaying its stale estimate. The cap-policy report shows the excess
      in basis points using the same loss calculation as the threshold test.
    - `scripts/analysis/decision_attribution.py` (`make decision-attribution`)
      joins `data/transactions.csv` (including optional `Decision ID` linkage
      from `manage_holdings.py` / `step01_load_transactions.py`) with
      `decision_journal[]`, `VT` forward-return benchmarks, sizing-override
      governance events, and offline FKP 6-factor attribution (also reported
      quarterly in `.github/workflows/quarterly-audit.yml`). Selection uses
      matched historical closes at execution and exactly 365 days later,
      rolling the endpoint to the next scheduled US session. Missing
      quotes withhold the comparison. Only the first explicitly linked fill per earlier
      parent decision enters the headline. A sale compares VT with holding
      the original security. Execution costs are excluded.
    - `scripts/analysis/provenance.py` (`make provenance`, `record` / `show` /
      `verify`) links git-tracked `artifact_path` / `thesis_commit` provenance
      with gitignored `.agents/state/session_index.json` session records and
      enforces the public-repo privacy guard.
    - `scripts/analysis/verify_thesis.py` (`make verify-thesis`, `check` /
      `record` / `stats`) enforces deterministic thesis-update invariants
      (`SCENARIO_PROB_SUM`, `SCENARIO_MONOTONICITY`,
      `THESIS_MD_SCENARIO_PARITY`, `DRIVER_EPS_DRIFT`, `DRIVER_ARITHMETIC`,
      `DRIVER_FALSIFIER_MISSING`, `HOLDING_CHECKPOINT_COVERAGE`,
      `SCENARIO_EDIT_EVIDENCE` (rejecting circular-only internal sources),
      `SEC_CONFIRM_GATE`, `RISK_POLICY_IMMUTABLE`, `POSITION_CAP_IMMUTABLE`,
      `PROVENANCE_PRIVACY_GUARD`, and `WARN` gates including
      `CALIBRATION_OVERCONFIDENCE`, `CHECKPOINT_SCENARIO_PARITY`,
      `DRIVER_HORIZON_IMPLICIT`, `SCENARIO_EVIDENCE_DIRECTION`,
      `SCENARIO_CONSENSUS_GAP`, `EXIT_PE_ANCHOR_DRIFT` upper/lower bounds,
      rolling 7-day `SCENARIO_EDIT_SHOCK`, and local
      `CHECKER_VERDICT_RECORDED`) and logs Blind Checker verdicts
      (`PASS`/`REVISE`/`REJECT`) locally in gitignored
      `.agents/state/checker_verdicts.jsonl`.
    - The verifier checks Base against the reported P25 and P75 for samples
      of at least 24, Bull below the median and Bear above it. The lower
      bound has its own `EXIT_PE_BELOW_P25` warning. `EXIT_PE_SCENARIO_RANGE`
      covers the other bounds. `EXIT_PE_ANNUAL_RANGE` independently tests
      all four against annual diluted P/E. The separate
      [IPO coverage and dollar comparison](operations/valuation-research.md#exit-pe-since-ipo)
      uses sourced fiscal closes and compares the total equity multiple,
      including separate exit cash. Incomplete history stays visible and
      blocks research approval even when a legacy range check skips.
      These sensitivities leave the selected valuation unchanged.
    - Calibration flags large event errors of either sign and tests signed
      surprises grouped by independenceGroup. Positive surprise means a
      better investment outcome than forecast. Strong one-way evidence
      with a flat or opposite change in weighted exit per unit of starting
      EPS prompts a review of offsets. These diagnostics never adjust prices
      or probabilities automatically.
    - `scripts/analysis/screener.py` (`make screen`, `make screen-market`,
      `make screen-public`) and `scripts/analysis/anki_screener_seed.py`
      (`--diagnose` / `make anki-diag`, `--refresh-sec`) combine curated buckets
      (`data/analysis/screener_universe.json`), Anki `金融`-deck
      Circle-of-Competence seeds (auto-cached SEC ticker whitelist when
      `SEC_USER_AGENT` is set plus ASCII-boundary extraction safe against
      unspaced CJK+ticker mentions and un-whitelisted math/physics acronyms), and
      market-wide financial pre-screens (`--market`, now default in `make screen`
      and run weekly without Anki in `.github/workflows/screener-sync.yml` to
      refresh `data/analysis/screener_public.json` for `/terminal/`
      `stats screen`). Ranks candidates on Munger QMJ quality, valuation,
      inversion disqualifiers, `0–100` bounded degree-dampened 1–2 hop
      composite-centrality graph familiarity (`HOP1_MAX_NODES = 25`,
      `HOP2_MAX_NODES = 50`, `graphScore`, `firstPrinciplesHits`; `direct_mass`
      applies monotonic stub floor `STUB_FLOOR = 0.5` up to
      `STUB_FULL_WEIGHT_TOKENS = 20` unique non-stopword tokens and
      `1 / sqrt(mention_count)` dampening across share-class-canonicalized
      tickers), share-class
      parity (`SHARE_CLASS_CANONICAL`), `WARM` /
      `PARTIAL` / `COLD` DD effort tiers, and L2-normalized cosine holding-hub
      overlap (`ORTHOGONAL` / `CORRELATED:<SYM>`,
      `OVERLAP_CORRELATED_THRESHOLD = 0.08`). Direct-note tickers and holdings
      walk strictly from `direct_guids` (`seed_hop = 0`); 0-direct-note bucket
      and `market_screen` peers resolve deterministically via shared peer-ticker
      1-hop bucket or industry graph centroids (`build_peer_graph_centroid()`,
      weighted at `seed_hop = 1`, no hardcoded keywords needed) with bounded BM25
      `industry`/`sector` fallback (`DOMAIN_FALLBACK_TOP_K = 5`), guards against
      Yahoo cross-currency EV mismatches (`financialCurrency != currency` skips
      `FCF/EV` and `EV/EBITDA`), filters 5-letter OTC `*F` foreign ordinaries and
      boilerplate `shortName` tokens, and persists private Anki outputs strictly
      to gitignored `.agents/state/` while `--public-out` writes strictly
      financial-only JSON for git/Pages.

#### Guarded Parameter Posteriors (`parameter_posteriors.py`)

For each `(scenarioId, parameter)` (`parameter` in `epsCagr`, `exitPe`) with authored prior $(\mu_0, \sigma_0)$ ($\sigma_0 > 0$) and explicit same-unit observations $(x_i, \mathrm{SE}_i)$ grouped by `independenceGroup` $g$:

$$
q_i = \frac{1}{\mathrm{SE}_i^2}, \qquad
x_g = \frac{\sum_{i \in g} q_i x_i}{\sum_{i \in g} q_i}, \qquad
Q_g = \min\!\left(\sum_{i \in g} q_i,\; \max_{i \in g} q_i\right) = \max_{i \in g} q_i, \qquad
z_g = \frac{x_g - \mu_0}{\sqrt{\sigma_0^2 + 1/Q_g}}
$$

Groups with $\lvert z_g \rvert > 3.0$ (`CONFLICT_Z_THRESHOLD = 3.0`) are excluded and emitted as `CONFLICT` diagnostics without widening variance. Over accepted groups $g \in \mathcal{A}$ with explicit unit-specific floor $\sigma_{\text{floor}}$:

$$
\sigma_{\text{raw}}^2 = \left(\sigma_0^{-2} + \sum_{g \in \mathcal{A}} Q_g\right)^{-1}, \qquad
\mu_{+} = \sigma_{\text{raw}}^2 \left(\mu_0 \sigma_0^{-2} + \sum_{g \in \mathcal{A}} Q_g x_g\right), \qquad
\sigma_{+} = \sqrt{\max\!\left(\sigma_{\text{raw}}^2,\; \sigma_{\text{floor}}^2\right)}
$$

### 5.3 Harness-Neutral Yahoo CSV Screener Input

`scripts/analysis/screener.py --yahoo-csv PATH` imports Yahoo-compatible
stock-info CSV rows into the selected `--cache` before screening. The importer
(`scripts/analysis/yahoo_csv.py`) uses only the Python standard library: any
agent harness, direct export, or manual acquisition step can produce the input.
It normalizes known numeric metrics, uppercases symbols, omits null fields, and
rejects malformed values or duplicate symbols without modifying an existing
cache. Unrelated cache entries are preserved, and no production `data/` files
are written.

Use `--offline` to prevent live fetches. This verified smoke command screens the
synthetic AVGO fixture without network or Anki access:

```bash
venv/bin/python -m scripts.analysis.screener \
  --yahoo-csv tests/python/fixtures/yahoo_stock_info.csv \
  --cache .agents/state/yahoo_csv_smoke_cache.json \
  --tickers AVGO \
  --offline --no-anki \
  --out .agents/state/yahoo_csv_smoke_out.json
```

For an actual snapshot, replace the fixture path with the exported CSV. Omit the
custom `--cache` and `--out` options to use the screener's normal gitignored
`.agents/state/` locations.

---

### Filing and risk input checks

Use filing dates on or after the fiscal close, one unambiguous value per
fact and non-overlapping consecutive periods. A partial latest filing
cannot silently supply older free cash flow. The share growth rate uses
elapsed fiscal years. An ambiguous unit change or conflicting latest
disclosure invalidates the prior dilution estimate. Collapse identical
daily quotes before computing P/E percentiles and reject conflicting dates.

Drawdown compares the latest dated wealth with its peak through the cutoff.
Thresholds include equality. Zero wealth after a positive peak is a total
loss. Duplicate dates, invalid levels and missing held marks are errors.

## 6. Portfolio Risk, Performance & Factor Attribution

Month-end factor samples require observed closes. Keep calendar labels for
already monthly account exports. For ill-conditioned designs use the
design matrix directly for covariance propagation. Rank-deficient designs
remain unavailable.

- **Terminal `stats ratio` (`scripts/ratios/calculate_ratios.py`):** Computes
  portfolio and benchmark risk metrics from adjacent US trading sessions,
  excluding carried quotes and provisional updates. The terminal charts
  use 90 consecutive returns for volatility and 126 paired returns against
  the S&P 500 price index for rolling beta. The historical
  13-week T-bill (`^IRX`) annualized rates come from
  `data/rf_daily_rates.csv`, refreshed by `scripts/data/fetch_rf_rates.py`.
  Use a 4% fallback for display when no observation exists in the previous
  seven days. Metrics include excess-return Sharpe (`σ(R - r_f)`), full-sample downside semi-deviation below
  the daily risk-free minimum acceptable return (`r_f(t) / 252`),
  skew/kurtosis-adjusted Probabilistic Sharpe Ratio (`PSR(>0)` via
  `scripts/utils/sharpe_stats.py`), and relative risk metrics against
  adjusted SPY. Apply the latest available yield from **before** the return
  date. Fit beta and Jensen's alpha to paired session excess returns, with
  the information ratio from active returns. Annualize the daily intercept
  by 252 and report an approximate 95% interval using a Bartlett Newey–West
  covariance with 21 lags and a degrees-of-freedom correction.
  `data/output/capm.json` compares SPY, IVV, VOO and price-only `^GSPC`
  on identical portfolio intervals without filling missing proxy quotes.
  Check the dates and sample size. The terminal withholds unmatched
  estimates. ETF expenses, tracking and selection of the window matter.
  PSR measures evidence against zero Sharpe under its sampling assumptions.
  It omits serial dependence and selection of the strategy.
- **Joint daily uncertainty.** Run `venv/bin/python -m scripts.analysis.return_inference`
  to add adjusted VT and recompute all five regressions on common dates.
  Missing quotes inside the sample or unavailable prior rates stop inference.
  The report gives HAC intervals at 5, 21 and 63 lags, a Bonferroni family
  interval for the five contrasts at 21 lags, and a separate paired circular
  block bootstrap. Each of 10,000 draws samples 21-session blocks and
  refits both coefficients. The seed is `20261228`. Intervals condition on
  the historical accounting inputs and cannot attribute returns to a rule
  that was registered later.
- **Offline Multi-Factor Attribution (`scripts/analysis/factor_attribution.py`,
  `make factor-attribution`):** Regresses monthly TWRR excess returns
  (`data/output/performance_series.json` minus real Ken French 1-month T-bill
  `RF`) against Ken French 5-Factor + Momentum and AQR `BAB` & `QMJ` monthly
  factor series cached under gitignored `.agents/state/factors/` (never fetched
  during nightly CI). Reports CAPM, Carhart 4-Factor, FF5+MOM, and
  Frazzini–Kabiller–Pedersen 6-Factor (`MKT + SMB + HML + UMD + BAB + QMJ`) with
  classical OLS and Newey–West HAC t-statistics, `R²`, residual volatility,
  appraisal ratio, and monthly `PSR(>0)` / Sharpe t-stat. Use the same
  complete, contiguous months for all four models. Take only verified
  month-end levels and compare the individual HAC intervals with their
  four-model Bonferroni intervals in the JSON report.

---

## 7. Research Roadmap & Deferred Layers

Deferred Tier-B layers are specified in
[docs/research/kelly-tier-b-design.md](research/kelly-tier-b-design.md);
legacy browser Monte Carlo was removed from the terminal pane during the
Decision Chart redesign.

| Layer                          | Status                                                     | Design Reference                                                         |
| ------------------------------ | ---------------------------------------------------------- | ------------------------------------------------------------------------ |
| Monte Carlo path simulation    | Deferred; diagnostic-only if a path-dependent need emerges | `kelly-tier-b-design.md` Design 1 (correlated CAGR/PE + path simulation) |
| Drawdown-constrained sizing    | Implemented (BRB convex bound)                             | §3.3 (`kelly_math.py`, `decision.js`, `portfolio_kelly.py`)              |
| Joint multi-asset macro states | Implemented (BRB CLI + `macroState` stress)                | §3.4 (`portfolio_kelly.py`, `data/analysis/*.json`)                      |
| Calibration checkpoints        | Implemented (annual + quarterly CLI)                       | `scenario_checkpoints.py` + `prediction_sweeper.py` (Design 4)           |
| Bayesian parameter posteriors  | Offline diagnostic implemented; production deferred        | `kelly-tier-b-design.md` Design 5                                        |
| Option-implied RND comparison  | Deferred; prefer simpler IV/skew/expected-move diagnostics | Breeden–Litzenberger smile extraction vs. subjective scenario tails      |

### 7.1 Roadmap Decision Rationale (2026-12-09)

- **Monte Carlo path simulation:** GH-7 already evaluates terminal scenario
  uncertainty deterministically, BRB owns drawdown-constrained sizing, and the
  joint optimizer uses empirical cross-asset returns and macro-state stress.
  Simulation would add sampling and process assumptions without improving those
  interfaces. Revisit only for sequence-of-returns, rebalancing, or other
  explicitly path-dependent diagnostics; annual Brownian bridges must not be
  presented as calibrated intra-year drawdown estimates.
- **Bayesian parameter posteriors:** Implemented as an offline diagnostic because
  EPS CAGR and exit PE are judgmental, not as the original sequential browser update.
  Design 5 now requires same-unit numerical estimates and standard errors,
  explicit scenario and independence mappings, order-independent correlated
  evidence caps, conflict review, variance floors, and out-of-sample evaluation.
  It cannot modify scenarios, verdicts, or Kelly sizing. The original claim that
  contradictory normal–normal observations widen variance was mathematically
  incorrect and has been removed.
- **Option-implied RND:** Deferred because option-derived densities are
  risk-neutral rather than physical probabilities, liquid expiries do not match
  multi-year fundamental scenarios, and robust smile extraction requires clean
  rates, dividends, synchronized quotes, interpolation, and no-arbitrage checks.
  If market-implied context is needed, begin with read-only implied-volatility,
  skew, and event expected-move diagnostics instead of full density extraction.

The immediate priority is therefore resolved-evidence quality and calibration,
not additional stochastic machinery. Bayesian diagnostics may be promoted only
after a pre-registered rolling-origin evaluation improves numerical parameter
error or interval coverage over the authored baseline; binary checkpoint Brier
scores alone are insufficient.

### 7.2 Upstream Research Ingestion, Normalization & Portfolio-View Roadmap (2026-12-15)

The following implementation status was checked on 2026-12-26. Research
tools run locally. The scheduled sync supplies eligible XBRL data.

| Priority | Work order                                 | Implementation and limits                                                                                                                                                                                                                                                                                                                                  |
| -------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1       | 1. Filing coverage                         | The scanner includes 20-F and 6-K. Use [filings_adapter index](data/filings-adapter.md#local-exhibits-and-structural-indexes) on a saved submission, prospectus or deck for byte-exact exhibits, SHA-256 receipts and bounded HTML, inline XBRL and PDF locators. Check index issues before citing a source. Scanned pages require separate reading.       |
| P1       | Management tracking                        | [Thesis §2.3](thesis-template.md#23-management--capital-allocation) records dated claims and subsequent outcomes. Keep unavailable transcripts distinct from omitted topics. The optional local dual-ASR tool remains deferred.                                                                                                                            |
| P2       | 2. Normalized EPS                          | Under `model.preferences`, use `eps_adjustments[]` with reported or derived evidence and `accounting_notes[]` for comparability. The [thesis workflow](../.agents/skills/thesis-update/SKILL.md) describes the fields. Verification rejects unsupported active adjustments and reversed windows. It flags disclosure gaps and stale entries.               |
| P2       | 3. Watchlist news                          | The [watchlist news commands](operations/cli-commands.md#watchlist-news) collect configured RSS and investor relations pages, report coverage gaps and produce numbered packets. Review quotes and digests before applying judgments. Verified and unverified events have separate histories. Export verified evidence explicitly.                         |
| P2       | 4. Portfolio look-through                  | `stats lookthrough` multiplies each eligible holding's shares divided by reported diluted shares by LTM revenue, operating income, net income, OCF and FCF. The USD table shows each period end and per-metric coverage. Missing values, ETFs and pre-IPO positions contribute no estimates to these totals. Market and model estimates appear separately. |
| P3       | 5. Disclosure calendar and research checks | Open **Disclosures** on `/calendar/`. Top-level `disclosures[]` keeps dated issuer events and unknown dates separate from `market.nextEarningsDate`. A dated event needs a primary link. Pin both `as_of` and `cutoff` for multi-day research. The schema, thesis, TWRR and figure validators reject duplicate JSON keys and non-finite numbers.           |

The XBRL bridge uses a full fiscal year or a fiscal year plus current
year-to-date flows minus the comparable prior period. It uses the latest
reported year-to-date or annual diluted share count on the traded share
basis. This approximates ownership and can differ from current shares
outstanding. Only compatible USD reports enter the table. Refresh through
`sync_configs` with SEC access. The terminal shows missing coverage when
the pipeline has no eligible report.

#### Architectural Non-Goals (Explicitly Rejected)

- **Local daemonized web server or OS-specific sandbox:** Retain the static GitHub Pages + Cloudflare Worker architecture rather than maintaining multi-process local web daemons.
- **Heavy manual statement-admission & freeze ceremonies:** Deterministic XBRL/market pipelines, Git PR review, `verify_thesis.py`, and `make precommit-fix` already provide strong provenance without manual financial-statement transcription locks or publication transaction logs.
- **Replacing Fermat–Pascal–Kelly + BRB sizing:** Keep scenario total-return CAGR and GH-7/BRB sizing as the primary decision engine; cash payback-time metrics are at most an optional cross-check.
- **Local cron/messaging daemons:** Retain GitHub Actions workflows for scheduled syncs, sweeps, and audits.

## Prospective valuation cohorts

**For the normal daily workflow**, use the [private research coordinator](operations/valuation-research.md#daily-run).
The commands below describe the standalone cohort diagnostic and the
monthly learning component. Running them in addition to the coordinator
is unnecessary.

### Standalone matched comparison

Run `venv/bin/python -m scripts.analysis.valuation_replay capture` locally
after the chosen monthly cutoff. The command stores one private, exclusive
UTC-day snapshot under `.agents/state/valuation_cohorts/`. Keep the printed file
in private durable storage. A digest detects changes relative to the stored
hash. This is a local record, without independent timestamp certification.
Do not publish raw cohorts, which include complete ticker configs.

Run `venv/bin/python -m scripts.analysis.valuation_replay score COHORT LEVELS --round-trip-bps COST`
with the captured path, a JSON mapping of symbol to ISO trading session date
to USD total-return level and an explicit round-trip cost estimate in basis
points. Include VT, distributions and delisting proceeds. Supply actual sessions
only. Calendar-filled series can produce artificial entry dates. The first VT
session after registration anchors both arms. The default endpoint is 12
months. Use `--months` for 3, 6 or 24 months as secondary diagnostics.

Within a screen theme with at least three eligible names, compare the upper
half by forecast mean-wealth CAGR against the upper half by average rank of
forward earnings yield, cash flow yield and operating margin. Include median
ties. Results show rank correlation and equal-weight excess returns relative
to VT less the same cost assumption in each arm. Missing endpoints invalidate
the cohort. Sparse coverage, overlapping periods and uniform costs limit
inference. These diagnostics never set weights or change policy.

### Prospective valuation learning

The [worked inference example](operations/valuation-research.md#how-a-forecast-earns-weight)
follows a two-year investment from earnings through a 75% price decline,
then computes the next forecast weights. The monthly distribution study
compares historical growth, operating drivers, grouped evidence and macro
downside against the original valuation. This study retains the authored
horizon and runs separately from live decisions.

The coordinator invokes `valuation_cycle` with `--round-trip-bps 25` on its pinned source tree.
The cost is an illustrative assumption in basis points. The first eligible
run of each UTC month fixes it for that cohort. This experiment runs in
shadow mode. It never changes live valuation configs, risk policy or orders.

Keep `.agents/state/valuation_learning/` private and backed up. Daily
records contain the full replay inputs and model hashes. Monthly plans
contain the feature coverage, exclusions, learned weights, per-name ranks
and allocations. Outcomes retain paired entry and exit levels and the plan
digest. Exclusive file creation prevents replacement on reruns. Digests
detect accidental edits, without providing independent time certification.
Only `latest.json` is replaced. It reports missing results, sample size,
forecast calibration, parameter errors, driver reconciliation and explicit
decision attribution. A nonzero exit indicates an input or scoring problem.
Retry after restoring the source. Never fill a missing exit with the last
quote. Use a new version and preserve old records when changing the rule.

The broader experiment includes eligible screen names without a detailed
scenario. It excludes rejected names, VT, the duplicate GOOGL listing when
GOOG is eligible, missing or nonpositive forward multiples, missing operating margins,
and groups of fewer than three. The market-wide bucket is heterogeneous.
For each group, center fractional ranks of forward earnings yield, free cash
flow yield, EBITDA/EV, operating margin, revenue growth and scenario CAGR
on zero, with absent inputs neutral. A rank score of zero gives equal weight.
Each sleeve allocates (1 + score) / eligible count, preserving the group's
total weight. Compare the learned mix with a fixed equal-feature mix, the
screen rank, single inputs and equal weighting. These research portfolios
do not model trade capacity or guarantee point-in-time provider data.

The outcome adapter requests daily USD adjusted closes for VT and the
frozen names. Use the first scheduled US session strictly after registration, verified against VT,
and the first session on or after each 3, 6, 12 and 24 month anniversary.
Only completed UTC days are eligible. Missing endpoints, unverified currencies
or provider failures block the cohort. Adjusted closes are a total-return
proxy. An unavailable delisting payout needs independent reconciliation.
Subtract the same round-trip cost from each arm and also report double-cost
excess versus VT. These are separate buy-and-hold portfolios.

The cycle separately estimates explicit ledger fees. It assumes a common
ledger currency and fees in the same units as quantity times execution
price. It measures neither spread nor market impact, taxes or timing.
For buys and sells separately, divide total daily fees by total traded
value. Consider up to 20 trade dates in the prior 90 calendar days. A
missing or invalid fee discards that side's entire day and earlier history.
Explicit zero is valid. Counts cover all prior ledger fills, including
securities outside the tracked universe.

After five complete days on a side, blend the most recent rate and the
median. Score both against each following day before updating the blend.
The latest rate's weight is its fraction of wins with half credit for ties
and four neutral prior observations. The daily errors are a retrospective
replay of the current ledger. They may change after ledger corrections.
Freeze both estimates with the next monthly plan. When both are available,
`afterEstimatedFees` multiplies gross ending wealth by one minus the sell
rate and divides by one plus the buy rate, then subtracts one. This
sensitivity stands alone. It leaves the primary fixed-cost series and
training rules unchanged. Older frozen plans have no fee estimate.

Only prior, fully observed, non-overlapping 12-month windows train the next
plan. For each input start with one, add the sum of within-group rank
correlations divided by the number of valid observations plus four, then
normalize across inputs. Missing primary outcomes suspend adaptation.
A blocked cycle can still freeze a new plan using empty training history.
The other horizons are diagnostic. After five disjoint windows a review
flag requires positive mean net differences against all four controls and
positive mean stressed excess over VT. This is a triage heuristic. It does
not establish statistical significance, independence or investability.
