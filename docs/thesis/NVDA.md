# NVDA – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: NVDA – NVIDIA Corporation
- **Date**: 2026-12-11
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5%
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) · [ai-networking](industry/ai-networking.md)
- **Findings docs**: [initial thesis](../research/tickers/nvda-initial-thesis.md) (2026-12-11; 4-stream `/deep-research` + independent confirm pass: 11/11 SEC claim groups PASS at 80% confidence)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/NVDA.json` (`position` block, synced from holdings by `sync_configs`) and the analysis lab. Do not hand-copy numbers here.
    - Constraints: min 0%, max 15%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/NVDA.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Compute & Networking** (`$105,970M` Q3 FY27 revenue, `91.5%` of total): Data Center accelerated computing platforms (Blackwell Ultra, Vera Rubin NVL72, standalone Vera CPUs), proprietary interconnects and Ethernet/InfiniBand fabrics (NVLink, Spectrum-X, BlueField DPUs), CUDA/Nemotron/Cosmos software, and automotive/physical AI (`$107.6B` Data Center in Q3: Hyperscale `$60.1B`, ACIE `$47.5B`).
    - **Graphics** (`$9,874M` Q3 FY27 revenue, `8.5%` of total): GeForce gaming GPUs and RTX/Quadro enterprise workstations (`$8.2B` Edge Computing market platform alongside robotics/auto).
- Geography / customer concentration:
    - Revenue by direct customer headquarters (Q3 FY27): US `62.9%` (`$72,899M`), Taiwan `26.2%` (`$30,295M`), China incl. Hong Kong `9.5%` (`$11,050M`), Other `1.4%`.
    - Direct customer concentration: three direct customers represented `14%`, `11%`, and `11%` of Q3 FY27 revenue (four represented `13%`, `12%`, `12%`, `11%` in 9M FY27). Indirect concentration: one AI research and deployment company (OpenAI) drives meaningful cloud-purchased revenue.
- Business model in one sentence:
    - Sells full-stack accelerated computing silicon, rack-scale systems, high-speed networking, and CUDA software to hyperscalers, neoclouds, enterprises, and sovereigns — increasingly paired with strategic equity investments, credit guarantees, and overseas retained-ownership leasing.

### 1.2 Why this is in my universe

- Thesis type:
    - Active `cyclical_or_discount` position (`BUY`, initiated `2026-12-11`): dominant AI compute/networking franchise in an acute governance, regulatory, and capital-structure transition after an operational boom and ~48% equity drawdown.
- My edge / variant perception vs market:
    - The market is wrestling with whether NVIDIA is a cheap mega-cap compounder or a cyclical peak wrapped in a governance/export-control scandal. Separating real operating earnings (`$8.36` TTM Operating Non-GAAP EPS including SBC, stripping `+$30.97B` equity-securities marks) from balance-sheet mark-to-market noise, `$668B` off-BS commitment leverage, and the Dec 10 overseas leasing overhaul prevents chasing optical P/E without prematurely dismissing CUDA/rack-scale durability.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/NVDA.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong strictly in §8.2 log entries and `decision_journal`.

Valuation-relevant accounting basis (from Q4 FY26 – Q3 FY27 SEC Exhibits 99.2 & Q3 FY27 10-Q):

- `model.preferences.overrides.eps` is pinned at **$8.36** (4-quarter Operating Non-GAAP diluted EPS: `$1.59 + $1.87 + $2.22 + $2.68`). Starting Q1 FY27, NVIDIA includes stock-based compensation in Non-GAAP EPS, while stripping **`+$30,965M`** of TTM pre-tax equity-securities gains (`+$25,474M` in 9M FY27) that inflate GAAP EPS (`$9.31` 4Q sum / `$9.52` vendor trailing).
- Net liquid cash (ex-equity/VC holdings) is **`+$21,141M`** (`$53,512M` cash & marketable debt minus `$32,371M` long-term debt after June 2026 `$25.0B` senior unsecured notes), while correlated marketable/non-marketable equity investments total **`$109,747M`**.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **CUDA + full-stack ecosystem lock-in:** Deep developer tooling, libraries, and pending acquisition of Hugging Face (`~$11.9B` cash, subject to HSR/EU/DOJ review) reinforce software inertia across training and complex reasoning workloads.
    - **Rack-scale & interconnect co-design:** Annual cadence (Blackwell Ultra → Vera Rubin NVL72) combining GPUs, custom Vera CPUs, NVLink domains, and Spectrum-X Ethernet / Photonics CPO switches raises system-level switching costs.
    - **Supply-chain priority:** `$390B` multi-year supply and memory/foundry commitments lock up leading-edge HBM4 and CoWoS capacity.
- Moat durability / erosion paths:
    - **Custom ASICs at hyperscale:** Broadcom (`$125B` FY27 AI guidance, 4–5 scaling XPU customers), Google external TPUs, and AWS Trainium directly attack inference cost-per-token where CUDA training lock-in is weakest.
    - **Export controls & forced leasing:** Retained-ownership leasing for overseas regional clouds (`2026-12-10`) plus licensing uncertainty weaken pre/post-sale competitiveness outside the US and invite sovereign/non-US alternatives.

### 2.2 Unit economics & returns

- Historically extraordinary gross margins (`74.8%` GAAP in Q3 FY27) and operating margins (`66.9%` in Q3) are inflecting downward on rack-scale system BOM and Vera Rubin ramp (`71.0%–72.0%` Q4 FY27 guidance).
- QMJ Quality Scorecard (Frazzini–Kabiller–Pedersen; anchor for `exitPe` and bear-case durability):
    - **Profitability & cash conversion:** Very high operating profitability (`66.9%` OPM), **but deteriorating cash conversion and rising accruals** — 9M FY27 FCF (`$113.67B`) converted only **`69.2%`** of Non-GAAP net income (`$164.37B`) due to `-$42.64B` AR expansion (`$81.03B`, 64 DSO) and `-$18.35B` inventory build (`$39.72B`), while GAAP NI (`$183.30B`) included `$25.47B` unrealized/equity gains.
    - **Profitability growth:** Revenue more than doubled YoY in Q3 (`+103%`), yet Q4 GM guidance (`71.0%–72.0%`, down ~330 bps) signals peak gross-margin expansion is likely behind the business.
    - **Safety:** Modest on-BS debt (`$32.37B` LT debt vs `$53.51B` cash & marketable debt) masks **$668.0B of off-balance-sheet commitments and guarantees** (`$390B` supply, `$74B` uncommenced 20y leases, `$105B`SB Energy/OpenAI credit support), high realized volatility (`~52%`), and acute regulatory/ICFR governance risk.
    - **Payout & dilution discipline:** Aggressive shareholder returns — `303M` shares repurchased for `$62.1B` in 9M FY27 (`$227.3B` authorization remaining) and dividend raised 25× to `$0.25/qtr` (`$12.3B` paid in 9M) — offset by `$6.04B` 9M SBC, `$60M+` executive retention RSUs (`2026-12-09`), and `$25B` new debt issuance to fund equity investments and buybacks simultaneously.

### 2.3 Management & capital allocation

- **Governance & leadership crisis (Nov–Dec 2026):** Following a `2026-11-08` independent Board probe into undisclosed relationships (with a former Megaspeed executive, NVIDIA employees, and former EVP Ajay K. Puri's Super Micro relationship) and export-control compliance, CEO Jen-Hsun Huang resigned on `2026-11-11` for "lack of candor" (forfeiting `~$189M` unvested equity) and was reinstated 11 days later (`2026-11-22`) at a `$1` base salary through FY28. Reinstating an ousted CEO within two weeks exposes weak succession bench and board-independence tension.
- **Internal control failures:** Q3 FY27 10-Q Item 4 disclosed `"tone at the top"` ICFR material weaknesses, failure to escalate Speak Up Hotline reports, and non-reliance on FY26 ICFR and PwC's FY26 ICFR audit opinion (historical financial statements stand with no restatement).
- **Capital allocation:** Shifted aggressively from pure fabless capital return toward **ecosystem balance-sheet engineering** — `$58.1B` 9M equity/VC purchases (`$109.75B` portfolio), `$17B` Groq license, `$6.6B` Poolside license, pending `$11.9B` Hugging Face acquisition, and `$105B` OpenAI/SB Energy lease guarantees.

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume & architecture cadence: Vera Rubin NVL72 ramp (2026–2027), Rubin Ultra, and Feynman roadmap scaling AI cluster compute density.
- Networking & CPU attach: Spectrum-X Ethernet, NVLink Fusion, Photonics CPO, and standalone Vera CPUs capturing rack-level share of wallet.
- Inference & software monetization: Groq low-latency inference integration, Hugging Face developer distribution (if approved), and physical AI / robotics / Edge Computing.
- Margin & capital efficiency: Defending `>65%` gross margins against rack BOM inflation, custom-ASIC pricing, and overseas retained-ownership leasing CapEx/depreciation.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Custom-ASIC substitution (Google external TPUs, Broadcom XPUs, AWS Trainium) and AMD MI400 compressing inference pricing and hyperscaler share.
    - `$668.0B` fixed commitment & guarantee wall (`$203B` FY28 supply commitments + `$74B` 20-year leases + `$105B` OpenAI/SB Energy credit backstop) inverting operating leverage during any AI capex digestion.
    - Forced overseas retained-ownership leasing (`2026-12-10`) deferring revenue, bloating PP&E, and adding GPU residual-value risk.
- Financial risks:
    - Working-capital and circular-financing exposure (`$81.03B` AR with 35% in two customers; `$109.75B` correlated equity/VC book; `69.2%` 9M FCF conversion).
- Governance / regulatory / legal risks:
    - Dec 2025 NDCA grand jury subpoena (Megaspeed), active DOJ/SEC/Commerce/state probes, Taiwan export-control review (`"reasonably possible and could be material"` penalties), securities class actions, and DOJ antitrust scrutiny on Groq/Hugging Face.
- Explicit thesis-kill triggers:
    - Criminal plea, `>= $5B` DOJ/BIS/SEC penalty or crippling export/product ban, or CEO re-ouster under enforcement pressure.
    - Accounting restatement of FY26/FY27 financial statements arising from ICFR or Taiwan/related-party reviews.
    - Structural gross margin break `< 62%` paired with multi-quarter Data Center contraction and supply-commitment / OpenAI guarantee impairment.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

**December 25, 2026 [optical market check](industry/ai-networking.md).** January FY32 hyperscale plus ACIE totals $931.64B. If networking accounts for 10% and comparable Ethernet switches for 40% of networking, $37.27B requires 23.9% of a $156B pool or 31.9% after a quarter cut. These are tests of embedded sales. Do not add a networking segment. Track Spectrum-X acceptance separately from native NVLink and recognize that nonexclusive laser sourcing does not guarantee supply to any one switch vendor.

- Starting EPS: **`$8.36`** (`model.preferences.overrides.eps` — 4-quarter Operating Non-GAAP diluted EPS including SBC, excluding `$30,965M` TTM pre-tax equity-securities gains).
- Starting PE: computed by the engine from live pipeline price divided by `$8.36`; dated snapshots belong strictly in §8.2.
- Time horizon: 5 years (FY27–FY32).
- Share count: assumes modest net share shrinkage (~4% cumulative over 5 years in Base, `24,186M` → `23,150M`) as buybacks offset SBC/retention RSUs, tempered by leasing/supply cash demands.
- Macro: `ai_capex_*` regime shared with `ANET`, `GOOG`, `AEHR`, and `CBRS` in `portfolio_kelly.py`.

---

### 4.2 Bull Case – Governance Cleared & Full-Stack AI Dominance

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.20 (2-stage: `nearTermCagr` `0.41` × `2.0y` → `0.20` fade)
    - `valuation.exitPe`: 28

#### 4.2.1 Narrative (world description)

- DOJ/SEC/Commerce/Taiwan reviews conclude with manageable monetary settlements and no severe export or product disruptions; ICFR material weaknesses are remediated in FY27 without restatement.
- Vera Rubin and Rubin Ultra sustain `70%+` gross margins across hyperscalers, sovereigns, and enterprises while Spectrum-X, Vera CPUs, Groq inference, and Hugging Face (approved with behavioural remedies) deepen full-stack lock-in.

#### 4.2.2 Key assumptions

- Revenue / volume: AI factory demand clears `$203B` FY28 supply commitments cleanly; Stage-1 tracks Street FY28 consensus annualized pace from TTM (`+41.0%/yr` → `$16.62` Y2), then Data Center compounds high-teens through FY32.
- Margin structure: Gross margin stabilizes at `70%–73%`; operating leverage and buybacks drive `20.0%` Stage-2 EPS CAGR (`~$28.72` Y5 EPS, correcting the prior stale `~$22.59` single-stage note).
- Capital allocation: Retained-ownership overseas leasing earns attractive risk-adjusted returns without starving buybacks (`$227.3B` authorization).

#### 4.2.3 Why these numbers are reasonable

- EPS CAGR rationale (`0.20`): Stage-1 (`+41.0% × 2y`) matches TTM-to-FY28 consensus pace before decelerating to `+20.0%/yr` in Years 3–5 given `$362B` TTM revenue scale.
- Exit PE rationale (`28`): Above Base (`20x`) for a clean-governance compounder, yet below peak 30–35x multiples given `$360B+` starting scale and capital-intensive commitments.

#### 4.2.4 Evidence & supporting material (Bull)

- Q3 FY27 revenue `$115.84B` (`+103% YoY`), Q4 guide `$130.0B ± 3%`, FY26 Networking `$31.38B`, and `$227.3B` buyback authorization (`docs/research/tickers/nvda-initial-thesis.md`).

---

### 4.3 Base Case – Rubin Ramp, Then ASIC Competition & Governance Discount

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.123 (2-stage: `nearTermCagr` `0.315` × `2.0y` → `0.123` fade to `$20.47` Y5 driver EPS)
    - `valuation.exitPe`: 20

#### 4.3.1 Narrative (world description)

- Clean-sheet re-underwrite separating operating demand from legal/governance tail risk: customers do not boycott CUDA/Vera Rubin over leadership/ICFR headlines, so FY28 grows strongly even after applying a **`-$103B` haircut vs Street FY28 (`$725.8B`)** — combining an illustrative **`~$27B–$46B`** overseas retained-ownership leasing deferral haircut (qualitative scenario assumption, since Note 13 geo mix reports direct customer HQ and Taiwan `26.2%` is ODM-heavy rather than end-deployment location) plus **`~$57B–$76B`** for neocloud credit tightening, timing, and conservatism — followed by steady deceleration as hyperscalers shift inference workloads to custom ASICs (Broadcom XPUs, Google external TPUs, AWS Trainium) and AMD MI450/Helios.
- Regulatory settlements (fines/compliance monitorship) and the overseas leasing transition impose ongoing capital-intensity friction and keep a persistent governance/regulatory multiple discount (`20x`, ~38% below historical P25 `32.3x`), while binary DOJ/ICFR/guarantee tail risk sits explicitly in Bear (`25%`, immediate Y1 `-5%` / `15x`) and the `15%` cap.

#### 4.3.2 Key assumptions

- Revenue / volume (`drivers` block in `NVDA.json`, `FY27E → FY28E → FY32E`): Starting from FY27E (`~$423.7B` implied by `$293.7B` 9M + `$130B` Q4 guide), **FY28E reaches `$623.0B` (`+47% YoY`, `-$103B` below Street FY28 `$725.8B`)** — Hyperscale `$330B` (`+50%`), ACIE/sovereign `$255B` (`+50%`, absorbing overseas leasing deferrals & neocloud discipline), Edge/Graphics `$38B` (`+13%`). Over the next 4 years (FY28E → FY32E), Hyperscale compounds `+11%` (`$500.96B`), ACIE `+14%` (`$430.68B`), and Edge/Graphics `+10%` (`$55.64B`) = **`$987.28B` FY32E revenue**.
- Margin structure: Gross margin normalizes `~400–500 bps` below Q4 FY27's `71%–72%` trough to `~67%` (`9%` OpEx, `17%` tax → **`48%` net margin**; `$473.9B` net income ÷ `23,150M` diluted shares = **`$20.47` FY32E EPS**).
- Rolling-quarter alignment & margin glidepath: Because `Year 0` (`$8.36` TTM `Q4 FY26–Q3 FY27`) trails FY27 (`~$9.59E`, `~54.7%` Operating NM) by ~3 months, intermediate Base glidepath assumes FY28E `$623.0B` at `~50.8%` NM (`~70%` GM, `8.5%` OpEx, `17%` tax ÷ `23.9B` sh = **`$13.24` EPS**) and FY29E `$698.8B` at `~50.0%` NM (`~69%` GM, `8.8%` OpEx, `17%` tax ÷ `23.7B` sh = **`$14.74` EPS**) fading to FY32E **`48.0%` NM**. Blended rolling `Q4 FY28–Q3 FY29` (`1/4 × $13.24 + 3/4 × $14.74 ≈ $14.37`) matches engine `Y2` (`$14.46` at `+31.5%/yr × 2y`).
- Capital allocation: Cash flow splits between `$390B` supply/lease commitments, overseas leasing CapEx, and disciplined share repurchases.

#### 4.3.3 Why these numbers are reasonable

- EPS CAGR rationale (`0.123`): Stage-2 post-Rubin normalization fade (`+12.3%/yr`) after `+31.5%/yr` Stage-1 ramp (`$8.36` → `$14.46` Y2), landing on `$20.47` Y5 driver EPS (`~19.6%` blended 5Y CAGR) and resolving the prior `PEG 5.42` distortion (`1.53` terminal PEG vs H-model `21.7x [16.3x–27.1x]`). Note: H-model uses default `q_fcf=80%`, above 9M FY27's growth-depressed `69.2%` actual FCF conversion (`nvda-fcf-conversion-fy28` tracks `>= 65%`), so `20.0x` stays conservative relative to both the band and historical P25 (`32.3x`).
- Exit PE rationale (`20`): Mature mega-cap semiconductor/systems multiple sitting inside the H-model band while carrying a persistent ~38% discount to NVDA's `32.3x` historical P25 for lingering governance, antitrust, and leasing capital intensity.

#### 4.3.4 Evidence & supporting material (Base)

- Q3 FY27 10-Q / Ex. 99.2 geo mix (US `62.9%`, Taiwan `26.2%`, China `9.5%`, Other `1.4%`), Q4 FY27 guide (`$130B`, `71%–72%` GM, `$10.7B` Non-GAAP OpEx, `17%` tax), Broadcom `$125B` FY27 AI guidance, Dec 10 House Intelligence leasing overhaul, and Q3 10-Q commitment/ICFR disclosures (`docs/research/tickers/nvda-initial-thesis.md`).

---

### 4.4 Bear Case – Capex Digestion, $668B Commitment Leverage & Enforcement Shock

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: -0.05
    - `valuation.exitPe`: 15

#### 4.4.1 Narrative (world description)

- Hyperscaler/neocloud AI capex enters a multi-year digestion cycle right as `$203B` of FY28 supply commitments come due, while Broadcom/Google/AMD pricing pressure pushes gross margins below `62%` and overseas leasing ties up balance-sheet capital.
- Concurrently, DOJ/BIS/SEC enforcement imposes heavy fines/export restrictions/monitorship, or OpenAI/neocloud funding stress triggers impairments across the `$109.75B` equity book, `$81.03B` receivables, and `$118.0B` credit-support guarantees.

#### 4.4.2 Key assumptions

- Revenue / volume: Revenue plateaus/contracts toward `~$310B–$340B` by FY32 after a digestion air-pocket.
- Margin structure: Gross margin compresses toward `~58%–62%` on underutilization, commitment penalties, leasing depreciation, and custom-ASIC competition; Operating EPS contracts `-5%` CAGR to `~$6.47` by FY32.
- Capital allocation: Buybacks pause to preserve liquidity against debt maturities (`$32.37B`), lease obligations, and credit-support calls.

#### 4.4.3 Why these numbers are reasonable

- EPS CAGR rationale (`-0.05`): Starting from `$8.36` at `66.9%` operating margins, negative operating leverage plus margin normalization shrinks EPS by ~22.6% over 5 years without assuming AI disappears. Keeping `p_bear = 0.25` aligns with `20/55/25` `ai_capex` peers (`GOOG`, `ANET`, `AVGO`, `TSM`) and clears `TAIL_TRIPLE_COUNT` while still imposing an immediate `-5%` Y1 decline below guided FY27E.
- Exit PE rationale (`15`): Cyclical, capital-intensive hardware vendor exiting a capex bust with legal/governance scars re-rates toward a trough-to-low-band multiple without triple-counting tail risk.

#### 4.4.4 Evidence & supporting material (Bear)

- Red Team synthesis in `docs/research/tickers/nvda-initial-thesis.md`: `$668.0B` commitments/guarantees (`$105B` SB Energy/OpenAI), `69.2%` 9M FCF conversion, ICFR non-reliance, NDCA grand jury subpoena, Taiwan export review (`"reasonably possible and could be material"`), and Dec 10 leasing mandate.

#### 4.4.5 Tail risks beyond modeled Bear

- Criminal corporate conviction, sweeping BIS export-denial order, or forced CEO removal triggering structural customer migration.
- Systemic OpenAI / neocloud credit collapse triggering simultaneous calls on the `$105B` SB Energy guarantee, `$81B` AR, and `$110B` equity/VC portfolio.
- Taiwan Strait supply disruption halting TSMC leading-edge wafer/CoWoS production.

---

## 5. Quantitative Summary & Model Check

Pipeline-owned engine outputs live in `data/analysis/NVDA.json` (`derived.*`) and the analysis lab; dated model outputs are logged strictly in §8.2 after `sync_configs` executes.

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark: `6.5%`; Target hurdle: `12%`.
- Explicit Gate 1 thesis-intact assessment (`belief_state.thesis_intact_probability = 0.65`, distinct from legacy `probability = 0.50` and `confidence = 0.55`): the core CUDA + NVLink + Vera Rubin compute-and-networking moat remains intact (`$115.84B` Q3 revenue, `74.8%` GM, `$130.0B` Q4 guide), while the `~35%` structural break hazard reflects unresolved NDCA grand jury / DOJ / SEC / Commerce / Taiwan export-control probes, Item 4 ICFR material weaknesses with FY26 PwC non-reliance, `2026-12-10` forced overseas retained-ownership leasing, and `$668.0B` off-balance-sheet commitment/guarantee leverage against Broadcom/Google custom-ASIC competition.
- At `$125.06` avg entry (below `V_buy` `$134.53`), the initial `WATCH` override was lifted on `2026-12-11` for a `720.7313`-share starter position (~6.6% weight, funded by trimming `ANET` and `PDD`), while three non-price constraints still cap sizing under the `15%` `cyclical_or_discount` ceiling: (1) unresolved criminal/regulatory/ICFR binary outcomes, (2) unquantified accounting/capital-intensity impacts of the `2026-12-10` overseas leasing overhaul, and (3) portfolio-level `ai_capex` cluster concentration (`ANET` + `GOOG` + `NVDA` monitored against `risk_policy.json`'s `60%` warn cap).

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Live shares / portfolio weight: pipeline-owned — see `data/analysis/NVDA.json` (`position` block, synced from holdings by `sync_configs`). Hard constraint: `15%` (`position.constraints.maxWeight: 0.15`, `cyclical_or_discount` tier while ICFR/regulatory/leasing probes remain open; promotable to `25%` `core_compounder` after a clean FY27 10-K and bounded probe resolution).
- Entry / add rules:
    - Do **not** add above the `15%` `cyclical_or_discount` cap or breach `risk_policy.json`'s `ai_capex` cluster budget while ICFR remediation, NDCA grand jury / Taiwan export-control outcomes, and Dec 10 leasing accounting remain opaque.
    - Re-evaluate for promotion toward `25%` `core_compounder` only after Q4 FY27 / FY27 10-K confirms zero restatement, regulatory/export exposures are bounded, and expected CAGR remains `>= 12%`.
- Trim / exit rules:
    - Thesis-kill triggers in §3.2 (`thesis_intact_probability < 0.15`, restatement, `>= $5B` enforcement/ban, or structural GM `< 62%` bust).

### 6.2 Liquidity & execution

- Mega-cap Nasdaq liquidity (`~$2.9T–$3.0T` cap, `>50%` annualized realized volatility) allows instant execution, but regulatory headlines create large overnight gap risk; stagger any future entry only across confirmed filing milestones.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Q4 FY27 revenue (`>= $126.1B` guide low end) and GAAP/Non-GAAP gross margin (`71.0%–72.0%` guide vs FY28 `>= 67.0%` floor).
- FY27 Form 10-K filing cleanliness (zero restatement, remediation progress on ICFR material weaknesses, PwC audit report).
- DOJ/NDCA grand jury, SEC, Commerce/BIS, and Taiwan export-control disclosures and any fine/monitorship settlement.
- Balance sheet & cash conversion: FCF / Non-GAAP net income (`>= 65%`), AR DSO (`64` days baseline), inventory (`$39.72B`), PP&E / leased-hardware expansion under overseas leasing, and any credit-loss accruals on `$118B` guarantees / `$109.75B` equity portfolio.
- Custom ASIC competitive cadence: Broadcom FY27 AI trajectory (`$125B` guide), Google external TPU sales, and Hyperscale vs. ACIE growth split.

### 7.2 Scenario update triggers

- Signals toward Bull: Clean FY27 10-K (no restatement, ICFR remediation underway), DOJ/BIS resolution below `$5B` without crippling bans, FY28 GM rebounding `>= 70%`, and FCF conversion recovering `> 75%`.
- Signals toward Bear: FY28 GM cracking `< 67%`, FCF conversion `< 65%`, Data Center YoY growth `< +15%` against `$203B` FY28 supply commitments, `>= $5B` enforcement penalty / monitor / CEO removal, or OpenAI/neocloud guarantee impairment.
- Signals we remain in Base: Q4 guide met, no restatement, GM normalizing in the mid-to-high 60s, and gradual custom-ASIC share sharing.

---

## 8. Evidence Log & Updates

Append-only log. Machine-readable records: `data/analysis/NVDA.evidence.jsonl`.

### 8.1 Log index

- Initial research dossier: [nvda-initial-thesis.md](../research/tickers/nvda-initial-thesis.md)

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-22 – Clean-sheet FY27→FY28→FY32 re-underwrite (removing governance double-count)

- What happened:
    - Audit of `SCENARIO_CONSENSUS_GAP` and `TERMINAL_PEG_CONSISTENCY` (`PEG 5.42 WARN`) revealed the prior `2026-12-14` Base model assumed 5 years (`FY32E $734.78B`) to reach 1-year Street FY28 revenue (`$725.82B`) and Nov 17 pre-leasing outlook (`~+75% YoY ≈ $741B`), crushing Y3–Y5 fade to `+2.96%/yr` and double-counting governance headlines inside customer demand.
    - Rebuilt Base bottom-up from primary Q3 FY27 Ex. 99.2 segments and Q4 FY27 guide (`$130B`, `71.0%–72.0%` GM, `$10.7B` Non-GAAP OpEx, `17%` tax → `~$9.59` FY27E EPS). FY28E `$623.0B` applies a `-$103B` haircut vs Street `$725.8B`: an illustrative `~$27B–$46B` overseas regional-cloud leasing deferral assumption (caveat: Note 13 geo mix US `62.9%` / Taiwan `26.2%` / China `9.5%` / Other `1.4%` is direct customer HQ — ODM-heavy Taiwan is not end-deployment geo) plus `~$57B–$76B` for neocloud credit tightening, timing, and conservatism.
- Impact on scenarios:
    - **Base (`0.55`):** `31.5% × 2y → 12.3%` / `20x` (`FY28E $623.0B` → `FY32E $987.28B` @ `48%` NM / `23,150M` shares = `$20.47` EPS; `Y2 $14.46` aligns with rolling `Q4 FY28–Q3 FY29` `$14.37`; H-model `PASS` at `PEG 1.53` vs `21.7x [16.3x–27.1x]`). Note: checkpoint label `fy2028` maps to engine `Y2` (~3-month TTM lag behind Jan FY end), and `q_fcf=80%` exceeds 9M actual `69.2%`.
    - **Bull (`0.20`):** `41.0% × 2y → 20.0%` / `28x` (aligns Stage-1 with TTM→FY28 Street pace `$16.62`, Y5 `~$28.72`; fixes stale `~$22.59` prose note).
    - **Bear (`0.25`):** `-5%` / `15x` (aligned with `20/55/25` `ai_capex` peers to clear `TAIL_TRIPLE_COUNT` while retaining immediate Y1 `-5%` severity for DOJ/ICFR/`$118B` guarantee tail risk). `maxWeight` remains `15%` untouched; live `ai_capex` cluster (`ANET + GOOG + NVDA`) sits near the `60%` warn limit.
- Action:
    - **`HOLD`** (starter position unchanged pending Q4 FY27 print and FY27 10-K ICFR/DOJ/leasing milestones; next formal review `2027-03-05`).

#### 2026-12-14 – Scenario calibration audit against cross-sectional anchors

- What happened:
    - Cross-sectional calibration audit (`verify_thesis.py`) flagged Bear tail triple-counting (`30%` prob + `-10%` EPS CAGR + `12x` exit P/E) and Base growth/exit-multiple compression below `VT` (`20x / 15x`) and NVDA historical P25 (`32.9x`) against `$16.64` FY28 street consensus EPS (`cons2y = +78.8%`).
- Impact on scenarios:
    - Rebalanced to Bull `0.20` (`22%` / `28x`), Base `0.55` (`12%` / `20x`, driver build updated to `$734.78B` FY32 revenue @ `46%` net margin = `$14.60` `derivedEps`, `-0.9%` drift), and Bear `0.25` (`-5%` / `15x`).

#### 2026-12-14 – Cross-ticker read-through from CLS onboarding (Dell'Oro #1 tie & custom-ASIC/AMD rack ramps)

- What happened:
    - Cross-ticker audit from the `CLS` watchlist onboarding ([cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md)) confirmed via [Dell'Oro 3Q 2026](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/) that NVIDIA `Spectrum-X` tied with Celestica (`ODM`) for `#1` globally in AI back-end Ethernet switches (`1.6Tbps` ports `>1M` units), reinforcing NVIDIA's networking moat (`>$21B` Q3 FY27).
    - Offsetting competitive & cycle signal: Celestica's [Oct 26, 2026 8-K Ex. 99.1](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000049/cls-20260930prcondensedfs.htm) (`$40.0B` FY27 outlook), [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm), and partner releases corroborate accelerating non-NVIDIA rack-scale ecosystems (`Google TPU` U.S. expansion, `OpenAI/Broadcom Jalapeno` inference racks, and `AMD Helios MI450` racks with `DS6010` `UALoE/UEC` scale-up switches) alongside downstream hardware working-capital stretch (`CLS` `$4.51B` inventory, `$700.8M` sold A/R, projected 2027 net use of cash). Updated [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) and [ai-networking](industry/ai-networking.md).
- Impact on scenarios:
    - **Scenarios (`0.20 / 0.50 / 0.30`, `20% / 8% / -10%`, `24x / 18x / 12x`), `overrides.eps` (`$8.36`), and `thesis_intact_probability` (`0.65`) unchanged.** Scheduled review remains `2027-03-05`.

#### 2026-12-11 – Position initiation (720.7313 shares @ $125.06 avg)

- What happened:
    - Initiated `720.7313` shares at `$125.0633` avg (`$90,137.05` cost basis across 3 tranches in `data/transactions.csv`), funded by trimming `ANET` (`418` shares) and `PDD` (`138` shares).
    - Updated `position.constraints.maxWeight` to `0.15` (`cyclical_or_discount` tier), added `NVDA` to `risk_policy.json`'s `ai_capex` cluster (`5f35abceb`), and seeded 10 annual `checkpoint:NVDA:*` EPS checkpoints.
- Impact on scenarios & assumptions:
    - **Scenarios (`0.20 / 0.50 / 0.30`, `20% / 8% / -10%`, `24x / 18x / 12x`), `overrides.eps` (`$8.36`), and `thesis_intact_probability` (`0.65`) unchanged.**
- Action:
    - **`BUY` / `720.7313` shares** (lifted `WATCH` override below `$134.53` `V_buy`, sized within the `15%` `cyclical_or_discount` cap). Next formal review **`2027-03-05`** (Q4 FY27 earnings & FY27 10-K window).

#### 2026-12-11 – Initial watchlist onboarding from deep-research run

- What happened:
    - Completed `/watchlist-add NVDA` onboarding backed by 4-stream `/deep-research NVDA` and independent confirm pass (11/11 SEC claim groups PASS at 80% confidence via `filings_adapter verify`, plus direct SEC EDGAR Ex. 99.1/99.2/99.3 cross-checks). Findings persisted in `docs/research/tickers/nvda-initial-thesis.md`.
    - Pinned `model.preferences.overrides.eps = $8.36` (4-quarter Operating Non-GAAP EPS including SBC, stripping `+$30,965M` TTM pre-tax equity-securities marks).
    - Verified official Q3 FY27 IR transcript PDF ([NVDA-3Q27-Earnings-Transcript.pdf](https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf)): confirmed `>$21B` Q3 total networking (validating `ANET`'s citation), `~$20B` Vera Rubin debut quarter, and pre-leasing FY28 `~75% YoY` growth / `72%–73%` GM recovery outlook (caveat: `2026-11-17` call predated the Dec 9 ICFR 10-Q and Dec 10 overseas leasing shift).
- Impact on scenarios:
    - Initial 5-year Fermat–Pascal grid set: **Bull `0.20` (`+20%` CAGR / `24x`), Base `0.50` (`+8%` CAGR / `18x`, driver-backed `$631.64B` FY32 revenue / `45%` net margin / `23,150M` shares = `$12.28` EPS), Bear `0.30` (`-10%` CAGR / `12x`)**, shared `ai_capex_*` macroState.
- Impact on assumptions:
    - Explicit Gate 1 `belief_state.thesis_intact_probability = 0.65` (independent of legacy `probability = 0.50` and `confidence = 0.55`): core hardware/CUDA/networking moat intact, offset by `~35%` structural break hazard from NDCA grand jury / DOJ / SEC / Commerce / Taiwan export-control investigations, Item 4 ICFR material weaknesses (FY26 PwC non-reliance), Dec 10 overseas retained-ownership leasing, and `$668.0B` off-BS commitments/guarantees.
    - Dated valuation snapshot at the `2026-12-11` pipeline price of **`$125.57`** (`risk.volatility = 53.6%`, `dividendYield = 0.77%`, `overrides.eps = $8.36`): `expectedMultiple` **`1.8882×`**, `expectedCagr` **`13.56%`** (Geo `7.72%`), `V_buy` **`$134.53`**, `V_fair` **`$173.05`**, `fullKelly` **`13.86%`**, `scaledKelly` **`6.93%`** (above the `5%` watchlist cap). Market-implied `V_buy` expectations: `p_bear* = 36.3%`, `g_base* = 4.9%`, `exitPe* = 15.5×`.
- Action:
    - **`WATCH` / 0 shares** (intentional Gate 2 `BUY` override: active NDCA grand jury / DOJ / SEC / Commerce / Taiwan export-control investigations, Nov–Dec ICFR material weaknesses, Dec 10 forced shift to overseas retained-ownership leasing, and `>52%` existing portfolio `ai_capex` cluster weight across `ANET` + `GOOG`). Registered six dated predictions in `data/analysis/NVDA.json`; next formal review **`2027-03-05`** (Q4 FY27 earnings & FY27 10-K window).
- TODO:
    - Monitor Q4 FY27 print (`>= $126.1B`), FY27 10-K ICFR remediation & restatement risk, DOJ/BIS/Taiwan export-control developments, and Dec 10 leasing accounting disclosures; evaluate adding `NVDA` to `risk_policy.json`'s `ai_capex` cluster with user approval.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties (mirrors `belief_state.open_questions`):
    - Outcomes and financial penalties/monitorships from the Board independent investigation, NDCA grand jury subpoena, SEC/DOJ/Commerce probes, and Taiwan deliveries export-control compliance review.
    - Accounting, margin, PP&E/capex, and revenue-deferral mechanics of the `2026-12-10` overseas regional-cloud retained-ownership leasing overhaul.
    - Remediation timeline for ICFR material weaknesses and whether PwC issues an unqualified FY2027 ICFR opinion with zero restatement.
    - Standalone counterparty credit quality of OpenAI (`$105B` SB Energy Ohio guarantee + indirect revenue concentration) and neocloud partners (`$32B` agreements, `$109.75B` equity book), plus cancelability of `$390B` supply commitments.
    - HSR/EU/DOJ antitrust disposition of the pending `$11.9B` Hugging Face acquisition and DOJ scrutiny of the `$17B` Groq license/acqui-hire.
    - Whether the `2026-12-10` overseas regional-cloud retained-ownership leasing overhaul forces management to revise its pre-leasing `2026-11-17` FY28 outlook (`~75% YoY` revenue growth, `72%–73%` GM).
- Planned research:
    - Audit FY27 10-K ICFR remediation and leasing disclosures on filing (`2027-03-05` review window); cross-ticker `ai_capex` cluster (`5f35abceb`) and `ANET` `>$21B` citation audit completed `2026-12-11`.
