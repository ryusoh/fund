# CLS – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: CLS – Celestica Inc.
- **Date**: 2026-12-14
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5% (SP500)
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [ai-networking](industry/ai-networking.md) · [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md)
- **Findings docs**: [initial thesis](../research/tickers/cls-initial-thesis.md) (2026-12-14; 4-stream `/deep-research` + independent confirm pass: 14/14 PASS at >= 80% confidence / verbatim EDGAR inspection)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Watchlist: 0 shares (tracked via `data/analysis/watchlist.json`); live portfolio data is pipeline-owned — see `data/analysis/CLS.json`.
    - Constraints: min 0%, max 5%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/CLS.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments (per Q3 2026 Form 10-Q Note 3; FY2025 Form 10-K):
    - **Connectivity & Cloud Solutions (`CCS`)** (`$4,872.3M` Q3 2026 revenue, `84%` of total; `+102% YoY`, `8.9%` segment operating margin): Divided into **Networking** (formerly _Communications_, `$3,263.2M` Q3, `56%` of total; high-speed `400G/800G/1.6T` white-box and JDM/HPS Ethernet switches built on Broadcom Tomahawk 5/6) and **Compute & Storage** (formerly _Enterprise_, `$1,609.1M` Q3, `28%` of total; custom AI/TPU/ASIC server racks and storage). Hardware Platform Solutions (`HPS`) within `CCS` reached `~$2.3B` in Q3 2026 (`40%` of total revenue; `$5.0B` / `41%` in FY2025).
    - **Advanced Technology Solutions (`ATS`)** (`$957.4M` Q3 2026 revenue, `16%` of total; `+23% YoY`, `6.6%` segment operating margin): Aerospace & Defense, Industrial, HealthTech, and Semiconductor Capital Equipment electronics manufacturing.
- Geography / customer concentration:
    - Manufacturing revenue allocation (FY2025 10-K Note 21): **Thailand** `59%`, **U.S.** `10%` (expanding aggressively in Fort Worth and Richardson, Texas), **Malaysia** `10%`, plus operations in Mexico, Europe, and Asia.
    - Customer concentration (Q3 2026 10-Q Note 3 & MD&A): Top-10 customers accounted for **`85%`** of Q3 2026 revenue (`84%` 9M 2026; up from `79%` FY25, `73%` FY24, `64%` FY23), with three CCS hyperscalers at **`35%`**, **`17%`**, and **`14%`** (`66%` combined). Named CCS customers include Amazon, Meta, Google, Ciena, Dell, HPE, and IBM, alongside AMD (`Helios`) and OpenAI/Broadcom (`Jalapeño`) production programs.
- Business model in one sentence:
    - Designs and manufactures custom high-speed AI Ethernet switches (`HPS`/`JDM`) and hyperscale custom-silicon compute/TPU racks (`CCS`), alongside specialized industrial/A&D electronics (`ATS`), converting hyperscaler capex into scale manufacturing and engineering margin.

### 1.2 Why this is in my universe

- Thesis type:
    - Watchlist (`WATCH`, 0 shares): `#1`-tier AI data center Ethernet switch (`Dell'Oro 3Q 2026`) and custom-ASIC rack JDM scaling into `$40B` FY2027 guidance, tempered by EMS capital intensity, negative 2027 FCF, off-balance-sheet A/R factoring, and `85%` top-10 concentration.
- My edge / variant perception vs market:
    - Surface quant screens flag `CLS` on single-digit forward consensus multiples after a sharp drawdown, while EMS bears dismiss it as a 3% commodity assembler. The real underwriting problem is separating genuine HPS/JDM switching moat from **peak-cycle EMS operating leverage, `$144.6M` TTM TRS mark-to-market noise, `$700.8M` off-BS A/R factoring, `9.7%` equity dilution, and negative 2027 cash generation**. Pinning normalized trailing Operating EPS (`$8.70`) and demanding margin of safety preserves discipline without missing a structural winner if FCF proves durable in 2028+.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/CLS.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong strictly in §8.2 log entries and `decision_journal`.

Valuation-relevant accounting basis (from FY2025 10-K, Q1–Q3 2026 10-Qs, and 2026 8-K Exhibits 99.1):

- **Reporting & trading currency parity:** Both SEC reporting currency and equity trading currency are **USD** (`currency == financialCurrency == USD`), avoiding cross-currency EV distortions.
- **`model.preferences.overrides.eps` is pinned at `$8.70`:** Over Q4 2025 – Q3 2026, GAAP Net Earnings (`$1,245.8M`; `$10.57` 4Q diluted EPS sum) included **`+$144.6M` net pre-tax Total Return Swap (`TRS`) fair value gains** (`+$253.0M` in FY2025) from share-price appreciation. Meanwhile, Celestica's reported Non-GAAP Adjusted Net Earnings (`$1,165.8M`; `$9.89` 4Q diluted EPS sum) strips `$84.1M` of real Employee SBC (`$68.1M` after tax at quarterly Non-GAAP tax rates). Subtracting `$68.1M` after-tax SBC yields **`$1,097.7M`** 4Q Normalized Operating Net Income; dividing by post-August-2026 outstanding shares (`126,111,808` as of Oct 21, 2026 after the `11.13M`-share offering) gives **`$8.70`/share**.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **JDM / HPS Co-Design & Switching Scale:** Celestica co-develops high-radix `800G/1.6T` open-networking switches (`DS6000`/`DS6001` on Broadcom Tomahawk 6, `DS6005` CPO, `DS6010` 204.8 Tbps UALoE/UEC switch for AMD `Helios`) with SONiC/UEC firmware integration, driving `~40%` HPS revenue mix and `#1`-tied AI back-end Ethernet switch share (`Dell'Oro 3Q 2026`).
    - **Hyperscaler Qualification & Footprint:** Multi-year production qualification on Google TPU (expanding Fort Worth/Richardson TX), OpenAI/Broadcom `Jalapeño` inference racks, and liquid-cooled power/thermal manufacturing across Thailand and the U.S.
- Moat durability / erosion paths:
    - **Non-binding MSAs & Multi-Sourcing:** Master supply agreements guarantee neither volumes nor fixed pricing (`FY25 10-K` Item 1/1A); Google and peers regularly second-source to Foxconn, Quanta, Inventec, and Accton (`Edgecore`), compressing margins as platforms mature.
    - **NVIDIA Full-Stack Bundling:** NVIDIA's `Spectrum-X` Ethernet + `NVLink` + `Vera Rubin NVL72` bundling competes directly against open Broadcom/white-box Ethernet clusters.

### 2.2 Unit economics & returns

- QMJ Quality Scorecard (Frazzini–Kabiller–Pedersen; anchor for `exitPe` and bear-case durability):
    - **Profitability & cash conversion:** Headline margins and capital efficiency rose sharply (`8.5%` Q3 Non-GAAP OPM, `8.9%` CCS margin vs. `2.2%–3.6%` non-IFRS OPM in 2019–2022; headline `'Non-GAAP adjusted ROIC'` reported in `Oct 27, 2026` 8-K Ex. 99.1 expanded from `20.7%` FY23 → `27.2%` FY24 → `37.1%` FY25 → **`56.7%` annualized 9M 2026** / `64.7%` Q3'26, though note the numerator labeled `'EBIAT'` is **pre-tax and ex-SBC** — taxing at ~`20%` puts 9M'26 near `~45.4%` — and Q3 ending Net Invested Capital `$3,220.4M` deducts `$7,682.3M` of A/P, accrued/other liabilities, provisions, and income taxes payable), **but cash conversion deteriorated sharply** (trailing XBRL `FCF/NI` `44%`): FY2026 FCF guidance was cut 23% (`$600M` → `$460M`), Q3 OCF (`$389.7M`) leaned on expanding off-balance-sheet sold A/R from `$nil` to **`$700.8M`** (`$1,297.5M` sold in Q3 under A/R + SFPs; adding back `$700.8M` sold A/R drops Q3 exit after-tax ROIC to `~40–41%`), inventories surged `+106%` to **`$4,509.7M`** (`12.4%` deposit coverage), A/P stretched `+170%` to **`$5,040.6M`**, and FY2027 guides to **negative FCF (`net use of cash`)** on `$1.5B–$2.0B` CapEx.
    - **Profitability growth:** Exceptional recent trajectory (`+82.5%` YoY Q3 revenue, `CCS` `+102%` YoY), though rising CapEx depreciation (`$2.5B–$3.0B` cumulative 2026–2027 CapEx vs. `$586.0M` YE25 net PP&E) and contractual price-downs create operating-leverage sensitivity.
    - **Safety:** Strong post-offering liquidity (**`$3,961.3M` cash** vs. `$735.6M` Term Loans principal and `$88.0M` finance leases / `$212.3M` operating leases; `$1,739.3M` undrawn revolver), offset by `85%` top-10 customer concentration, `59%` Thailand manufacturing concentration, and high equity beta/volatility.
    - **Payout & dilution discipline:** Reversed 2025 buybacks in August 2026 by issuing `11,129,031` shares (`$3,391.3M` net, `+9.7%` share expansion to `126.11M`), alongside `$373.6M` 9M SBC cash withholding settlements; newly authorized Nov 2026 NCIB (`3,132,127` shares) is constrained in 2027 by negative FCF.

### 2.3 Management & capital allocation

- **Execution & leadership transitions:** CEO Rob Mionis (also Chair since Mar 2026) steered the pivot from commodity EMS to `40%+` HPS mix; CFO Mandeep Chawla transitioned to Group President, Global Markets with Tony Ankenmann appointed CFO effective Oct 1, 2026, and Steve Dorwart succeeded Jason Phillips as President, CCS (`2026-07-06` 8-K).
- **Capital allocation:** Prudently tapped equity capital (`$3.39B` net) to de-risk balance-sheet leverage ahead of a massive U.S./Thailand facility buildout, though investors must monitor ROIC discipline as net PP&E scales 3–4× over 24 months.

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- **1.6T / 3.2T Ethernet Switch Upgrade:** Hyperscaler migration from 400G/800G to 1.6T (`DS6000`/`DS6001` Tomahawk 6) and Co-Packaged Optics (`DS6005`) plus UEC/UALoE scale-up fabrics (`DS6010`).
- **Custom AI Accelerator Rack Ramps:** Volume production for Google TPU (U.S. & Thailand), OpenAI/Broadcom `Jalapeño` inference racks, and AMD `Helios` MI450 platforms.
- **Working Capital & CapEx Harvest:** Transitioning from 2027 negative-FCF buildout (`$1.5B–$2.0B` CapEx, `$4.51B` inventory) back to organic positive FCF in 2028+ without A/R factoring dependence.
- **ATS Stability:** Aerospace, defense, and semi-cap equipment providing ~16%–18% revenue diversification.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Extreme customer concentration (`85%` top-10; `35% / 17% / 14%` top-3) under non-binding, cancellable POs and scheduled price-downs.
    - Hyperscaler multi-sourcing (`Foxconn`, `Quanta`, `Inventec`, `Accton`) and `NVIDIA Spectrum-X` full-stack GPU rack bundling capping switch/rack margins.
    - `59%` Thailand manufacturing revenue exposure with income tax holidays expiring 2027–2029 and U.S. tariff/trade-compliance sensitivity.
- Financial risks:
    - Off-balance-sheet A/R factoring (`$700.8M` outstanding under `$1,000.0M` limit) and `$5,040.6M` stretched A/P masking underlying cash burn; thin `12.4%` customer inventory deposit coverage on `$4,509.7M` inventories.
    - `1.25M` share TRS derivative at `$288.87` strike creating GAAP earnings and cash-settlement headwinds when the share price trades below strike.
- Explicit thesis-kill triggers:
    - Major `>= 10%` CCS customer program loss or FY2027 revenue/EPS guidance reset below `$35.0B` / `$18.50` paired with inventory write-downs `> $150M`.
    - Consolidated Non-GAAP operating margin breaking structurally below `6.0%` as `$450M+` D&A hits underutilized capacity, or further dilutive equity raises needed to fund working capital.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

- Starting EPS: **`$8.70`** (`model.preferences.overrides.eps` — 4-quarter Normalized Operating Net Income `$1,097.7M` ex-TRS/restructuring/amortization and incl. `$68.1M` after-tax SBC, divided by `126.11M` post-offering shares).
- Starting PE: computed by the engine from live pipeline price divided by `$8.70`; dated snapshots belong strictly in §8.2.
- Time horizon: 5 years (FY26–FY31).
- Share count: assumes `~126.1M` flat net share count (NCIB buybacks roughly offset ongoing RSU/PSU equity grants).
- Macro: `ai_capex_*` regime shared with `ANET`, `GOOG`, `NVDA`, `AEHR`, and `CBRS` in `portfolio_kelly.py`.

---

### 4.2 Bull Case – $40B AI Ramp Executed & Positive 2028+ FCF Inflection

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.11 (2-stage: `nearTermCagr` `0.65` × `2.0y` → `0.11` fade to `$32.39` FY31 normalized EPS)
    - `valuation.exitPe`: 22

#### 4.2.1 Narrative (world description)

- Hyperscaler AI infrastructure capex remains elevated through 2028–2031 (corroborated by Broadcom's `$22.3B` Q4 FY26 AI semi revenue `+245% YoY` and long-term Google TPU supply agreement through 2031); Celestica delivers the FY2027 `$40.0B+` / `9.0%` adjusted operating margin ramp cleanly across Google TPU, OpenAI `Jalapeño`, AMD `Helios`, and `1.6T/3.2T` HPS Ethernet switches.
- Facility expansions in Texas and Thailand reach high utilization, CapEx normalizes below `3%` of revenue in 2028+, and organic FCF inflects strongly positive, enabling meaningful NCIB buybacks.

#### 4.2.2 Key assumptions

- Revenue / volume: Revenue scales past `$40B` in FY27 (`$42.55B` sandbagger-calibrated) and compounds ~`9%`/yr thereafter (`~$60B` by FY31).
- Margin structure: High HPS/JDM mix defends `~8.5%` post-SBC operating margin (`~6.8%` post-SBC net margin at `~20%` ETR) on `126.1M` shares, reaching **`~$32.39` FY31 normalized Operating EPS** (`+30.0%` 5Y blended CAGR from `$8.70`).
- Capital allocation: Cash hoard (`$3.96B`) funds 2027 working capital cleanly without new equity issuance; 2028+ FCF funds share repurchases.

#### 4.2.3 Why these numbers are reasonable

- EPS CAGR rationale (`0.11`): After a `+65%/yr` Stage-1 ramp (`$8.70` → `$23.69` Y2), Stage-2 fades to `+11%/yr` through FY31 (`$32.39`, ~`1.5x` FY27 Non-GAAP `$21.50` over four years), fixing the accidental `$42.51` inflation created by the Dec 22 two-stage migration.
- Exit PE rationale (`22`): Credits a hybrid HPS/JDM AI-networking re-rating if elevated post-tax ROIC (`~45.4%` 9M'26 ann.; `~40–41%` Q3 exit unfactored) and positive 2028+ FCF prove durable, while remaining below `ANET` Base (`30x`) and Yahoo's 95-week AI-peak P25 (`31.9x`).

#### 4.2.4 Evidence & supporting material (Bull)

- `Dell'Oro 3Q 2026` `#1`-tied AI Ethernet switch rank, FY2027 `$40.0B` / `$21.50` outlook (`Oct 26, 2026` 8-K Ex. 99.1), `Oct 27, 2026` 8-K Ex. 99.1 (`56.7%` headline pre-tax/ex-SBC 9M'26 ROIC), Broadcom Q4 FY26 `8-K Ex. 99.1` (`$22.3B` AI semi `+245% YoY`, Q1 FY27 `$26.0B` guide) & Apr 6, 2026 `8-K` (Google TPU agreement through 2031), and named OpenAI `Jalapeño` / AMD `Helios` / Broadcom TH6 programs (`docs/research/tickers/cls-initial-thesis.md`).

---

### 4.3 Base Case – $40B FY27 Ramp Followed by Moderate Post-2027 Growth & Margin Normalization

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.0513 (2-stage: `nearTermCagr` `0.5` × `2.0y` → `0.0513` fade to `$22.74` FY31 normalized EPS)
    - `valuation.exitPe`: 15

#### 4.3.1 Narrative (world description)

- Near-term AI switching and custom-rack programs ramp into the FY2027 `$40.0B` outlook before decelerating sharply to **`+5.4%/yr`** post-FY27 as hyperscaler digestion, multi-sourcing (`Foxconn`, `Quanta`, `Inventec`, `Accton`), `NVIDIA Spectrum-X` competition, and scheduled price-downs moderate growth and normalize operating margins.

#### 4.3.2 Key assumptions

- Revenue / volume: Clean-sheet Base `drivers.revenueBuild` models FY26E `$21.0B` → FY31E **`$49.45B`** (`1.23x` Street FY+1 `$40.27B`): `CCS Networking $11.6B` @ `+17.5%` → **`$25.98B`** (`52.5%` share); `CCS Compute & Storage $5.8B` @ `+26.0%` → **`$18.42B`** (`37.2%` share); `ATS $3.6B` @ `+7.0%` → **`$5.05B`** (`10.2%` share).
- Margin structure: Rising D&A (`~$450M+`), price-downs, and Thailand tax-holiday expirations (2027–2029) compress post-SBC operating margin toward `~7.39%` (`~-110 bps` vs. FY27 `~8.5%` post-SBC OPM implied; **`5.8%` post-SBC net margin** at `~21.5%` ETR, `~-76 bps` vs. FY27 `~6.56%` post-SBC net margin implied) on `126.1M` shares = **`$22.74` `derivedEps`** (`0.0%` drift; `+21.2%` 5Y blended CAGR from `$8.70`, `+1.4%/yr` vs. FY27 Non-GAAP `$21.50`).
- Capital allocation: `$3.96B` cash absorbs 2027 negative FCF (`net use of cash`), leaving modest post-2028 FCF for NCIB offset of SBC.

#### 4.3.3 Why these numbers are reasonable

- EPS CAGR rationale (`0.0513`): Stage-2 post-2027 growth fades to `+5.13%/yr` after a `+50.0%/yr` Stage-1 ramp (`$8.70` → `$19.57` Y2 `FY2028` label, conservatively below FY27 Non-GAAP `$21.50` / FY+1 Street `$21.78` for SBC and execution haircut; note checkpoint year-label lag since FY2026 ends in 9 days while TTM `overrides.eps` ends Q3 2026). Clears `REV_HORIZON_INVERSION` (`1.23x` FY+1 Street) without assuming hyper-growth persists past 2027.
- Exit PE rationale (`15`): Terminal PEG `2.92` (`< 3.5`). Reflects a disciplined hardware/JDM discount below `VT`/`GOOG`/`NVDA` (`20x`) and `TSM` (`22x`) given `85%` customer concentration and capital intensity (`-53%` vs. Yahoo's 95-week AI-peak P25 `31.9x`, which spans <2 years of AI re-rating). Trailing `q_fcf = 50%` (`FCF/NI = 44%`) depresses the mechanical H-model band (`5.8x–9.6x`) due to peak-buildout growth CapEx and is not applied mechanically to avoid double-penalizing steady-state FY31 valuation.

#### 4.3.4 Evidence & supporting material (Base)

- Q3 2026 10-Q Note 3 (`CCS` `$4.87B`, `ATS` `$0.96B`), FY26 `$21.0B` / FY27 `$40.0B` outlook, `$1.5B–$2.0B` 2027 CapEx / net use of cash warning, Thailand 2027–2029 tax-holiday expiration, Broadcom Q4 FY26 `8-K Ex. 99.1` & Apr 6 `8-K` Google TPU pact through 2031, and `Oct 27, 2026` 8-K Ex. 99.1 ROIC table (`docs/research/tickers/cls-initial-thesis.md`).

---

### 4.4 Bear Case – AI Capex Pause, Margin Reversion & Working-Capital Bullwhip

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: -0.05
    - `valuation.exitPe`: 11

#### 4.4.1 Narrative (world description)

- Hyperscaler AI capex digestion or top-customer program churn (`35%` #1 account) hits cancellable POs just as CLS carries `$4.51B` inventory, `$5.04B` stretched A/P, `$700.8M` off-BS sold A/R, and `$2.5B–$3.0B` of newly built Texas/Thailand fixed assets.

#### 4.4.2 Key assumptions

- Revenue / volume: Revenue stagnates or retreats toward `$18B–$24B` as custom compute programs multi-source and switching slows.
- Margin structure: Unabsorbed fixed D&A, inventory write-downs, and price concessions compress operating margin back toward `~4.5%–5.0%`, cutting Operating EPS `-5%`/yr (`~$6.73` by FY31).
- Capital allocation: Working-capital unwind (`A/P` normalization + A/R factoring withdrawal) consumes cash reserves; buybacks remain suspended.

#### 4.4.3 Why these numbers are reasonable

- EPS CAGR rationale (`-0.05`): Consistent with historical EMS cyclical down-cycles amplified by new fixed PP&E depreciation without triple-counting an extreme left tail alongside Bear probability and multiple compression.
- Exit PE rationale (`11`): Low-band EMS/JDM cyclical multiple (`7.7x–12x` historical trough band).

#### 4.4.4 Evidence & supporting material (Bear)

- `FY25 10-K` Item 1/1A non-binding MSAs and cancellable POs; `Q3 2026 10-Q` `$700.8M` A/R factoring surge, `12.4%` inventory deposit coverage, `85%` top-10 concentration, and `2019–2022` `2.2%–3.6%` historical margin baseline (`docs/research/tickers/cls-initial-thesis.md`).

#### 4.4.5 Tail risks beyond modeled Bear

- Simultaneous cancellation by two top-3 hyperscalers triggering severe inventory impairment (`>$500M`), liquidity covenant tightening if uncommitted A/R facilities freeze, or adverse U.S. Section 301 / export-control trade disruptions on Thailand/Asian production (`59%` of FY25 revenue).

---

## 5. Quantitative Summary & Model Check

Pipeline-owned outputs computed by `scripts/analysis/sync_configs.py --ticker CLS` and the frontend `decision.js` engine — see `data/analysis/CLS.json` (`derived` block):

- Expected annualized return (CAGR): see `data/analysis/CLS.json` (`derived.expectedCagr`)
- Expected exit multiple: see `data/analysis/CLS.json` (`derived.expectedMultiple`)
- Fair value range today: see `data/analysis/CLS.json` (`derived.fairValueRange` / `V_buy` and `V_fair` in §8.2)
- Kelly outputs: see `data/analysis/CLS.json` (`derived.kelly.fullKelly`, `derived.kelly.scaledKelly`)

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: `6.5%` (`SP500`)
- Target (hurdle) CAGR: `12.0%`
- Commentary:
    - Checked post-sync in §8.2 and `decision_journal`: disciplined `WATCH` onboarding requires expected CAGR `>= 12%` (Gate 2 `BUY` / `DEEP_VALUE`) and positive Kelly, alongside resolution of 2027 cash-burn and factoring risks.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: `0%` (`WATCH` — zero shares)
    - Max allowed (constraints): `5%` (`position.constraints.maxWeight = 0.05`, probation watchlist tier)
    - Model-justified max (scaled Kelly): see `data/analysis/CLS.json` `derived.kelly.scaledKelly`
    - Portfolio cluster guardrail: `ai_capex` cluster (`ANET`, `GOOG`, `NVDA`, `AEHR`, `CBRS`) already represents `>52%` of portfolio NAV vs. `60%` warn / `75%` critical limits in `data/analysis/risk_policy.json`. Any future `CLS` entry must be evaluated jointly against `ANET`/`GOOG`/`NVDA` correlation.
- Entry / add rules:
    - Only consider initiating a starter position if price falls below Gate 2 `V_buy` (`12%` hurdle) **and** Q4'26–FY27 filings verify organic cash conversion (off-BS sold A/R stabilizing without masking cash burn, customer concentration diversifying, and `CCS` margin defending `>= 8.0%`).
- Trim / exit rules:
    - Any future holding would exit on Gate 1 thesis break (`thesis_intact_probability < 0.15`), loss of a `>= 10%` CCS customer paired with structural margin erosion `< 6.0%`, or `expectedCagr` falling below the `6.5%` benchmark.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Liquid NYSE/TSX large-cap (`~3.0M` average daily shares on NYSE); no ADV liquidity bottleneck at `<= 5%` portfolio size.
- Execution notes:
    - Not applicable while `WATCH` (`0` shares).

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - `CCS` Networking vs. Compute & Storage revenue and `HPS` mix (`%` of total revenue).
    - Top-3 and top-10 customer revenue shares, plus Dell'Oro quarterly AI back-end Ethernet switch rankings.
- Financials:
    - Off-balance-sheet sold A/R outstanding (`10-Q Note 4`), A/P days, inventory turns vs. customer inventory deposits (`Note 7`), CapEx cadence, and unfactored FCF (`Non-GAAP FCF - ΔSold A/R`).
    - Consolidated GAAP vs. Non-GAAP operating margin, Employee SBC, and TRS mark-to-market impact (`Note 15` / Item 3).
- Qualitative:
    - Execution on Google TPU (Texas), OpenAI `Jalapeño`, and AMD `Helios` ramps; multi-sourcing updates from Foxconn, Quanta, and Accton; Thailand tax-holiday expirations (2027–2029) and U.S. tariff/export rules.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - FY2027 `$40B` / `9.0%` / `$21.50` targets affirmed through 1H 2027 with unfactored FCF staying better than `-$0.8B` and visible 2028 FCF inflection.
- Signals toward Bear:
    - FY2027 guide cut below `$35.0B` / `$18.50`, `CCS` margin `< 8.0%`, `> $150M` inventory write-downs, or `>= 10%` customer attrition.
- Signals we remain in Base:
    - FY2027 ramps near `$34B–$40B` with modest margin compression (`7.8%–8.7%`) and elevated CapEx/working capital as projected.

---

## 8. Evidence Log & Updates

Detailed evidence stream is maintained in `data/analysis/CLS.evidence.jsonl`; research dossier in [cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md).

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/CLS.evidence.jsonl`
- Initial deep-research dossier: `docs/research/tickers/cls-initial-thesis.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-22 – Clean-Sheet Gap Audit & Re-Underwriting (`/thesis-update CLS gap`)

- What happened:
    - Step 0 `verify_thesis` fired 5 under-crediting/anchor-inertia warnings (`REV_HORIZON_INVERSION`, `BASE_UNDER_GUIDE_CHECK`, `SCENARIO_CONSENSUS_GAP`, `EXIT_PE_BELOW_P25`, `TERMINAL_PEG_CONSISTENCY`), plus two internal contradictions from the Dec 22 two-stage migration: Bull accidentally compounded to `$42.51` (vs. `$26.55` prose, inflating Bull to `54%` of expected wealth!) and Base `epsCagr` turned `-3.83%` (vs. `14%` prose) with FY31 revenue `$35.53B` sitting `0.88x` below Street FY+1 `$40.27B` (`19` analysts).
    - Escalated automatically to Clean-Sheet Zero-Base Re-Underwriting (`"reanchor": true`). Audited previously unlogged **Oct 27, 2026 Investor & Analyst Day 8-K Ex. 99.1** (`tm2628147d1_ex99-1.htm`): headline pre-tax/ex-SBC `'Non-GAAP adjusted ROIC'` expanded `20.7%` (FY23) → `27.2%` (FY24) → `37.1%` (FY25) → **`56.7%` annualized (9M 2026; `64.7%` Q3)** on `$3,220.4M` ending Net Invested Capital (post-tax `~45.4%` 9M'26 ann.; `~40–41%` Q3 exit after adding back `$700.8M` sold A/R; `$7,682.3M` deduction includes A/P, accrued/other, provisions, and income taxes payable). Added separate primary ecosystem filings: **Broadcom Q4 FY26 8-K Ex. 99.1** (`$22.3B` AI semi `+245% YoY`, Q1 FY27 `$26.0B` guide) and **Broadcom Apr 6, 2026 8-K** (Google TPU & networking supply pact through up to 2031; non-exclusive to CLS).
    - Refreshed via `sync_configs --ticker CLS` (`$224.60`, `sigma = 81.28%`, `dividendYield = 0.0%`; SEC XBRL now populates trailing `FCF/NI = 44%`, `SBC-adj FCF/EPS = 45%`). Post-sync outputs: **`Zone: FAIR`**, `expectedMultiple = 1.5525x`, `expectedCagr = 9.20%` (`Geo = 3.74%`), `V_buy = $197.85`, `V_fair = $254.50`, `fullKelly = 1.07%`, `scaledKelly (0.35×K) = 0.37%` (`w_curr = 0.0%`, `Δ -0.4%`). Prior sensitivity (`p_bear ±10pp`, `g_base ±3pp`): `E[CAGR] 6.2%–12.5%`, `scaledK 0.0%–2.2% [ROBUST]`.
    - Market-implied expectations at `$224.60`: `V_buy (12.0%)` requires `p_bear* = 12.1%` (vs. `25%`), `g_base* = 13.3%` (vs. `5.1%`), or `exitPe* = 18.8x` (vs. `15.0x`); `V_fair (6.5%)` implies `p_bear* = 36.2%`, `g_base* = -3.2%`, or `exitPe* = 11.7x`.
- Impact on scenarios:
    - **Bull (`0.20`):** `+65%/yr × 2y` → `+11.0%/yr × 3y` = **`$32.39`** (`~$60B` × `6.8%` post-SBC net margin; fixed phantom `$42.51`), `exitPe = 22x`.
    - **Base (`0.55`):** Bottom-up FY31E **`$49.45B`** (`1.23x` Street FY+1 `$40.27B`, `+5.4%/yr` post-FY27: Networking `$25.98B`, Compute & Storage `$18.42B`, ATS `$5.05B`) × `5.8%` post-SBC net margin (`~7.39%` post-SBC OPM at `21.5%` ETR; `~-110 bps` OPM / `~-76 bps` net margin vs. FY27 post-SBC guide implied) ÷ `126.1M` = **`$22.74`** (`0.0%` drift; `+50.0%/yr × 2y` to `$19.57` Y2 → `+5.13%/yr × 3y`), `exitPe = 15x` (`Terminal PEG 2.92`). Checkpoint label lag noted: engine `FY2027` (`$13.05`, `p=0.75`) transitions off Q4'25–Q3'26 TTM `$8.70` while `FY2026` ends in 9 days (treat `FY2028` label `$19.57` as post-SBC FY2027 run-rate, not literal `FY2027` calibration).
    - **Bear (`0.25`):** `-5.0%/yr` (`$6.73`), `exitPe = 11x` (re-centered inside `7.7x–12x` EMS/JDM cyclical trough band alongside the `22x/15x/11x` clean-sheet reset). Unchanged: `overrides.eps = $8.70`, `thesis_intact_probability = 0.72`, `maxWeight = 0.05`. Expected wealth share rebalanced from `Bull 54% / Base 41%` to **`Base 54% / Bull 41% / Bear 5%`**.
    - Added 2 crisp binary Q4'26 predictions (`cls-q4-26-rev-eps-beat` `p=0.72`, `cls-fy27-guide-affirmed-q4` `p=0.75`, due `2027-02-15`) and refreshed 10 checkpoints.
- Action:
    - `WATCH` (`0` shares; below `12%` Gate 2 hurdle); next review after Q4/FY2026 results (`2027-02-05`).

#### 2026-12-21 – FEP Gap Audit (`/thesis-update CLS gap`)

- What happened:
    - Refreshed market data via `sync_configs --ticker CLS` (`$243.80`, `+20.5%` from `$202.33` on `2026-12-14`, `sigma = 81.28%`, `dividendYield = 0.0%`). Engine outputs: **`Zone: RICH`**, `expectedMultiple = 1.2480x`, `expectedCagr = 4.53%` (`Geo = 0.03%`), `V_buy = $172.65`, `V_fair = $222.07`, `fullKelly = 0.0%`, `scaledKelly = 0.0%` (`w_curr = w_rec = 0.0%`, no sizing drift).
    - No new operating SEC filings since Oct 30, 2026; audited the full 90-day EDGAR Form 4 window: the 8 `2026-12-02` filings are RSU vesting (`M`) + tax withholding (`F`), while `market.insiderActivity.sells90d = 9` (`-43,514` shares) accurately captures `2026-09-23` open-market `S` sales (filed `2026-09-24`) by President Cooper (`20,118` @ `$360`) and CEO Mionis (`8` tranches, `23,396` @ `$360.36–$367.34`).
    - Triaged Step 0 hygiene flags: kept `overrides.eps = $8.70` pinned (verified 4Q trailing ex-TRS/incl. after-tax SBC on `126.11M` post-offering shares; Q1–Q3 normalized op NI `$7.05/sh` + Q4 guided midpoint `~$3.32` post-SBC implies `~$10.38` FY2026E, so Yahoo `market.eps = $11.99` overshoots even FY2026 Non-GAAP guidance `$11.55`); rejected substituting FY2027 `forwardEps` (`$22.30`) or raising Bull `exitPe` toward Yahoo's 94-week AI-peak P25 (`32.3x`); explained why screener `FAT_PITCH` (`79.1`) conflicts with `RICH` (static `10.93x` forward P/E and trailing `2.89%` FCF yield ignoring negative 2027 FCF and `$700.8M` A/R factoring).
    - Justified `SCENARIO_CONSENSUS_GAP` (FY+1 consensus `$21.78`, `n=9`, `+12.5%` 90d vs. Base `+14.0%` → `$16.75` FY31 EPS, `-6.35%/yr` 4Y fade from FY+1): retains deliberate fade for negative 2027 FCF (`$1.5B–$2.0B` CapEx), `$700.8M` off-BS sold A/R, `12.4%` inventory deposit coverage, `85%` top-10 concentration under cancellable POs, rising D&A, and Thailand 2027–2029 tax-holiday expirations, aligned with peer fade discipline (`NVDA` 2Y consensus `+98.8%` vs. Base `+12%`).
- Impact on scenarios:
    - No numeric scenario changes (`20/55/25`, `25%/14%/-5%`, `24x/17x/12x`, `overrides.eps = $8.70`, `thesis_intact_probability = 0.72` unchanged). Cleaned up stale pre-audit prose (`18x`/`13.5x`/`-8%`/`10x`) in §4.2.3–§4.4.3 and `CLS.json` scenario `notes`.
- Action:
    - `WATCH` (`0` shares); next review after Q4/FY2026 results (`2027-02-05`).

#### 2026-12-14 – Scenario calibration audit against cross-sectional anchors

- What happened:
    - Cross-sectional calibration audit (`verify_thesis.py`) flagged `EXIT_PE_ANCHOR_DRIFT` (Bull `18x` below current `23.3x` and historical P25 `32.5x`) and Bear `TAIL_TRIPLE_COUNT` (`30%` / `-8%` / `10x`), which compressed modeled `E[CAGR]` to `2.2%` despite `14%` Base growth and `107%` 2Y consensus.
- Impact on scenarios:
    - Recalibrated to Bull `0.20` (`25%` / `24x`), Base `0.55` (`14%` / `17x`, keeping existing driver build at `$16.76` `derivedEps`, `+0.1%` drift), and Bear `0.25` (`-5%` / `12x`).

#### 2026-12-14 – Initial Watchlist Onboarding (`/watchlist-add CLS`)

- What happened:
    - Completed 4-stream `/deep-research` + independent confirm pass (`14/14 PASS`) and registered `CLS` on the watchlist (`0` shares) with normalized starting Operating EPS pinned at **`$8.70`** (ex-TRS/non-core items, incl. after-tax SBC, diluted for `126.11M` post-offering shares).
    - At the `2026-12-14` pipeline snapshot (`$202.33`, `sigma = 80.76%`, `dividendYield = 0.0%`), the Fermat–Pascal engine outputs `expectedMultiple = 1.1163x`, `expectedCagr = 2.22%` (`Geo = -2.97%`), `V_buy = $128.16`, `V_fair = $164.85`, and `fullKelly = 0.0%` (`scaledKelly = 0.0%`, Gate 2 `OVERVALUED` vs. `12%` hurdle). Triaged `FWD_EPS_DIVERGENCE` (`forwardEps $22.30` vs. `$8.70`, `+156.4%`): `$22.30` embeds FY2027 `$40B` / `$21.50` stretch guidance before working-capital and EMS margin normalization and is not substituted for the trailing operating base.
- Impact on scenarios:
    - Initialized Bull (`0.20`, `+25%` EPS CAGR, `18x`), Base (`0.50`, `+14%` EPS CAGR, `13.5x`), and Bear (`0.30`, `-8%` EPS CAGR, `10x`), plus Base `drivers` build (`$35.53B` FY31 revenue, `5.95%` net margin, `$16.76` `derivedEps`) and `thesis_intact_probability = 0.72`.
- Impact on assumptions:
    - Baseline model established and synced via `sync_configs --ticker CLS` (`CLS.history.json` and `index.json` generated; `position.shares = 0`).
- Action:
    - `WATCH` (`0` shares); next review after Q4/FY2026 results (`2027-02-05`).
- TODO:
    - Verify Q4 2026 FCF quality (`$460M` target vs. `$700.8M` sold A/R) and monitor FY2027 guidance updates.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - **Transcript-only claims awaiting SEC 10-K/10-Q disclosure:** Exact OpenAI `Jalapeño` dual-rack 128-accelerator architecture, customer-level 2027 `$40B` revenue attribution, and formalization of the Oct 27 call commentary targeting positive FCF return in 2028 (now corroborated across multiple call transcripts, still absent from 10-Q/8-K filings).
    - Identities and contractual protections of the `35%`, `17%`, and `14%` CCS customers, and extent of Google TPU v7/8th-gen multi-sourcing to Foxconn, Quanta, and Inventec.
    - Effective tax-rate trajectory as Thailand income tax holidays expire across 2027–2029.
- Planned research:
    - Audit FY2026 Form 10-K (expected late Feb 2027) for YE2026 sold A/R (`Note 4`), A/P days, inventory deposits (`Note 7`), and A/R customer concentration (`Note 21`).
    - Track cross-ticker read-throughs against `ANET`, `NVDA`, and `GOOG` in subsequent scheduled reviews.
