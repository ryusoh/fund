# CLS (Celestica Inc.) — Initial Watchlist Deep Research Dossier

- **Date:** 2026-12-14
- **Subject:** Celestica Inc. (`NYSE: CLS`, `TSX: CLS` | SEC CIK: `0001030894` | SEC File No.: `001-14832`)
- **Domicile & Accounting:** Incorporated in Ontario, Canada (5140 Yonge Street, Suite 1900, Toronto); U.S. GAAP Large Accelerated Filer (`10-K`/`10-Q`/`8-K`); reporting & trading currency **USD** (`currency == financialCurrency == USD`); fiscal year ends **December 31**.
- **Scope:** Initial zero-share watchlist onboarding (`/watchlist-add CLS`) via 4-stream `/deep-research` (SEC filings, internal repo state, primary web/IR sources, adversarial red team) plus independent fresh-context Confirm Pass (`14/14 PASS`).
- **Pre-sync Screener Context:** Curated in `data/analysis/screener_universe.json` (`ai_networking_silicon`) and ranked `#10` `FAT_PITCH` in `data/analysis/screener_public.json` (2026-12-08 snapshot) after a ~57%–60% drawdown from its `$474.03` 52-week high.

---

## 1. Executive Summary

Celestica has transformed from a low-margin (2.2%–3.6% operating margin in 2019–2022) contract electronics manufacturer into a premier hyperscaler **Joint Design & Manufacturing (JDM)** and **Hardware Platform Solutions (HPS)** partner for AI data center networking switches (`800G`/`1.6T` Tomahawk 5/6) and custom AI compute/TPU/ASIC racks. Dell'Oro Group ranked Celestica tied with NVIDIA for **#1 in AI back-end Ethernet switch sales in Q3 2026**, ahead of Arista (#3) and Cisco (#4). Fundamental momentum is extraordinary: Q3 2026 revenue jumped **+82.5% YoY to $5,829.7M** (`CCS` `$4,872.3M`,`+102% YoY`;`HPS` `~$2.3B`, `+70% YoY`), FY2026 outlook was raised to **$21.0B revenue / $11.55 Non-GAAP EPS**, and initial FY2027 guidance targets **$40.0B revenue / 9.0% adjusted operating margin / $21.50 Non-GAAP EPS**.

Yet primary SEC filings and adversarial analysis reveal why the stock fell ~57%–60% from `$474.03` (June 2026) and why **watchlist discipline (`WATCH`, 0 shares)** is warranted rather than chasing headline single-digit forward P/E:

1. **Cash-Conversion & CapEx Inflection:** Management cut FY2026 Non-GAAP FCF guidance by 23% (`$600M` → `$460M`) and explicitly disclosed in the Q3 2026 Form 10-Q that **FY2027 will be a "net use of cash" (negative FCF)** on **$1.5B–$2.0B CapEx** and heavy working capital. Inventories more than doubled in 9 months to **$4,509.7M** (only `12.4%` covered by `$560.7M` customer cash deposits), A/P stretched `+170%` to **$5,040.6M**, and off-balance-sheet sold A/R under the A/R sales program jumped from **$nil** at YE2025/Q2 2026 to **$700.8M** at September 30, 2026 (masking negative unfactored YTD FCF).
2. **August 2026 Dilution & GAAP TRS Noise:** On August 7, 2026, CLS issued **11,129,031 shares at $310/sh** (`$3,391.3M` net proceeds, `+9.7%` ending share expansion to `126.11M`as of Oct 21, 2026) to fund working capital and U.S./Thailand expansions. Trailing 4-quarter GAAP EPS (`$10.57` sum; `$10.60`Yahoo) is inflated by **`+$144.6M` net pre-tax Total Return Swap (TRS) fair value gains** (`+$253.0M`in FY2025) while Non-GAAP EPS (`$9.89`) strips `$84.1M`of real employee SBC. Stripping TRS/non-core items, including after-tax SBC (`$68.1M`), and normalizing to `126.11M` post-offering shares yields **`$8.70`** normalized trailing Operating EPS.
3. **Extreme Concentration & Cycle/Portfolio Risk:** Top-10 customers reached **85% of Q3 2026 revenue** (up from 64% in FY23), with three CCS hyperscalers at **35%, 17%, and 14% (66% combined)** under non-binding, cancellable POs and periodic price-down clauses. `59%` of FY2025 revenue was manufactured in Thailand (tax holidays expiring 2027–2029). Meanwhile, the existing fund portfolio already holds **52.41%** in the `ai_capex` cluster (`ANET` + `GOOG` + `NVDA` vs. `60%` warn cap).

---

## 2. Business & Financial Baseline (Verified SEC Filings)

### 2.1 Four-Quarter GAAP vs. Non-GAAP & Normalized Operating EPS Bridge

Per Q3 2026 Form 10-Q (`fil_0001030894-26-000050`) and 2026 Form 8-K Ex. 99.1 earnings releases (`0001030894-26-000006`, `0001030894-26-000030`, `0001030894-26-000043`, `0001030894-26-000049`):

| Metric ($M, except EPS & shares)                 |           Q4 2025 |           Q1 2026 |           Q2 2026 |           Q3 2026 |        TTM (4Q Sum) |           FY 2025 |
| ------------------------------------------------ | ----------------: | ----------------: | ----------------: | ----------------: | ------------------: | ----------------: |
| **GAAP Revenue**                                 |      **$3,654.9** |      **$4,047.0** |      **$4,698.6** |      **$5,829.7** |       **$18,230.2** |     **$12,390.9** |
| GAAP Operating Earnings                          |     $314.4 (8.6%) |     $272.1 (6.7%) |     $458.3 (9.8%) |     $460.0 (7.9%) |     $1,504.8 (8.3%) |   $1,040.7 (8.4%) |
| (+) Employee SBC (excluded in Non-GAAP)          |             $13.0 |             $30.5 |             $19.3 |             $21.3 |               $84.1 |             $69.8 |
| (+) TRS FVAs: losses (gains)                     |           $(61.4) |             $17.0 |          $(104.1) |              $3.9 |            $(144.6) |          $(253.0) |
| (+) Intangible Amort. (excl. SW)                 |              $9.9 |             $10.0 |              $9.9 |             $10.0 |               $39.8 |             $39.8 |
| (+) Restructuring & Other (recoveries)           |              $6.4 |            $(4.4) |              $2.9 |              $0.9 |                $5.8 |             $29.7 |
| **Non-GAAP Adjusted EBIAT**                      | **$282.3 (7.7%)** | **$325.2 (8.0%)** | **$386.3 (8.2%)** | **$496.1 (8.5%)** | **$1,489.9 (8.2%)** | **$927.0 (7.5%)** |
| **GAAP Net Earnings**                            |        **$267.5** |        **$212.3** |        **$368.8** |        **$397.2** |        **$1,245.8** |        **$832.5** |
| **Non-GAAP Adjusted Net Earnings**               |        **$218.8** |        **$249.5** |        **$295.4** |        **$402.1** |        **$1,165.8** |        **$703.2** |
| Less: After-tax Employee SBC (Non-GAAP tax rate) |           $(10.5) |           $(24.7) |           $(15.4) |           $(17.5) |             $(68.1) |           $(55.8) |
| **Normalized Operating Net Income (incl. SBC)**  |        **$208.3** |        **$224.8** |        **$280.0** |        **$384.6** |        **$1,097.7** |        **$647.4** |
| Diluted Weighted-Avg Shares (M)                  |             115.9 |             115.7 |             116.2 |             121.8 |                   — |             116.2 |
| **GAAP Diluted EPS**                             |         **$2.31** |         **$1.83** |         **$3.17** |         **$3.26** |          **$10.57** |         **$7.16** |
| **Non-GAAP Adjusted Diluted EPS (ex-SBC)**       |         **$1.89** |         **$2.16** |         **$2.54** |         **$3.30** |           **$9.89** |         **$6.05** |
| Non-GAAP Effective Tax Rate                      |               19% |               19% |               20% |               18% |                   — |               20% |

**Normalized Starting EPS Basis (`$8.70`):** Dividing 4-quarter Normalized Operating Net Income (`$1,097.7M`, which excludes `$144.6M` net pre-tax TRS fair value gains, restructuring, and non-software intangible amortization while deducting `$68.1M` after-tax SBC) by post-August-2026 outstanding shares (`126,111,808` as of Oct 21, 2026) yields **`$8.70`** (`$1,097.7M / 126.1118M = $8.704`). We pin `model.preferences.overrides.eps = 8.70` rather than letting unadjusted GAAP EPS (`$10.57`/`$10.60`) embed TRS mark-to-market windfalls or pre-offering share counts, and without substituting FY2027 consensus `forwardEps`.

### 2.2 Segment Mix & HPS Scaling

Effective Q3 2026 (`10-Q` Note 3), CCS end-markets were renamed from _Communications_ → **Networking** and _Enterprise_ → **Compute & Storage**.

| Segment / End Market ($M)             |            FY 2025 |            Q1 2026 |            Q2 2026 |            Q3 2026 |             9M 2026 |
| ------------------------------------- | -----------------: | -----------------: | -----------------: | -----------------: | ------------------: |
| **CCS — Networking**                  |     $7,126.4 (57%) |     $2,410.6 (60%) |     $2,653.2 (56%) |     $3,263.2 (56%) |      $8,327.0 (57%) |
| **CCS — Compute & Storage**           |     $2,062.1 (17%) |       $830.4 (20%) |     $1,157.1 (25%) |     $1,609.1 (28%) |      $3,596.6 (25%) |
| **CCS Total Revenue (% Total)**       | **$9,188.5 (74%)** | **$3,241.0 (80%)** | **$3,810.3 (81%)** | **$4,872.3 (84%)** | **$11,923.6 (82%)** |
| CCS Segment Income / Margin           |      $757.9 / 8.2% |      $277.2 / 8.6% |      $329.9 / 8.7% |      $433.2 / 8.9% |     $1,040.3 / 8.7% |
| **ATS Total Revenue (% Total)**       | **$3,202.4 (26%)** |   **$806.0 (20%)** |   **$888.3 (19%)** |   **$957.4 (16%)** |  **$2,651.7 (18%)** |
| ATS Segment Income / Margin           |      $169.1 / 5.3% |       $48.0 / 6.0% |       $56.4 / 6.3% |       $62.9 / 6.6% |       $167.3 / 6.3% |
| **HPS Revenue (within CCS, % Total)** |    **$5.0B (41%)** |         **~$1.7B** |         **~$1.9B** |   **~$2.3B (40%)** |    **~$5.9B (41%)** |

### 2.3 Balance Sheet, Cash Conversion & QMJ Quality Pillars

- **Liquidity & Debt (`Q3 2026 10-Q` Notes 6, 8, 9):** Cash & equivalents rose to **$3,961.3M** (vs. `$595.6M`at YE2025), driven by the Aug 7 public offering (`11,129,031` shares @ `$310.00/sh`, `$3,450.0M` gross / `$3,391.3M` net). Term Loans principal totaled **$735.6M** (`$246.9M` Term A maturing Apr 2031 + `$488.7M` Term B maturing Jun 2031; `$1,750.0M` revolver undrawn with `$1,739.3M` available), finance lease obligations **$88.0M**, and operating lease liabilities **$212.3M** (`$60.2M` current + `$152.1M` LT) — yielding **`$3,142.5M` net cash** vs. carrying debt + finance leases (`$2,930.2M` net cash including operating leases).
- **Cash Conversion & Off-BS A/R Factoring (`Q3 2026 10-Q` Notes 4, 5, 7 & MD&A):**
    - Q3 2026 OCF was `$389.7M` (`$1,156.9M` 9M) and net PP&E CapEx was `$262.2M` (`$744.4M` 9M; plus `$238.3M` unpaid PP&E additions vs. `$24.4M` a year earlier), producing `$127.5M` Q3 Non-GAAP FCF (`$412.5M` 9M).
    - However, in September 2026 CLS increased its uncommitted A/R sales program limit from `$450.0M` to **$1,000.0M**, sold **`$1,297.5M`** in Q3 (`$2,176.9M` 9M) under its A/R sales program and supplier financing programs (SFPs), and ended Q3 with **`$700.8M`of sold A/R outstanding** under the A/R sales program vs. **`$nil`** at both Dec 31, 2025 and Q2 2026. Stripping the `$700.8M` Q3 A/R factoring increase implies negative underlying 9M cash conversion.
    - Inventories surged `+106.1%` in 9M to **`$4,509.7M`** (`$3,537.8M` raw materials = `78.4%`), while customer cash deposits for inventory were **`$560.7M`** (`12.4%` coverage, vs. `18.6%` at YE2025). Accounts payable surged `+170%` to **`$5,040.6M`**.
- **Payout & Dilution Discipline:** After retiring 1.3M shares in FY2025 (`$150.7M`), CLS shifted in 2026 to issuing `11.13M` shares (`+9.7%` net share increase) and spent `$373.6M` on 9M SBC cash withholding settlements. A new TSX NCIB (`fil_0001030894-26-000054`, Nov 3, 2026 – Nov 2, 2027) authorizes up to `3,132,127` shares (~`2.5%` public float), though negative 2027 FCF limits near-term buyback capacity.
- **Official Guidance (`2026-10-26` 8-K Ex. 99.1 & Q3 10-Q MD&A):**
    - **Q4 2026:** `$6.275B–$6.575B` revenue, `8.7%` adj. OPM (midpoint), `$3.37–$3.57` adj. EPS.
    - **FY2026 Outlook:** `$21.0B` revenue (`+69%` YoY), `8.4%` adj. OPM, `$11.55` adj. EPS, `~$1.0B` CapEx, and **`$460M` FCF** (cut from `$600M`).
    - **Initial FY2027 Outlook:** **`$40.0B` revenue**, **`9.0%` adj. OPM**, **`$21.50` adj. EPS**, **`$1.5B–$2.0B` CapEx**, and explicit expectation of a **"net use of cash in 2027"**.

---

## 3. Internal Repo State, Competitive Landscape & Drawdown Diagnosis

### 3.1 Existing Repo Footprint & Portfolio Overlap

- `docs/thesis/industry/ai-networking.md` and `data/analysis/ANET.json` already track Celestica: Dell'Oro 2026 AI back-end Ethernet switch rankings place **Celestica (ODM) and NVIDIA tied at #1**, ahead of **Arista (#3)** and Cisco (#4).
- Existing portfolio holdings in `data/holdings_details.json` + `data/fund_data.json` (`$1,375,525.85` NAV) carry **52.41%** in `ai_capex` (`ANET` `27.57%` + `GOOG` `18.16%` + `NVDA` `6.68%`) vs. `risk_policy.json`'s `0.60` warn / `0.75` critical caps. Onboarding `CLS` at `0` shares adds `0.0%` cluster weight today, while future sizing would compete directly for the remaining `7.59 pp` cluster budget and require joint `ai_capex_bust` stress modeling.

### 3.2 Drawdown Diagnosis (~$474 Peak to ~$188–$202)

1. **Cash-Flow & Capital-Intensity Regime Shift:** August's `$3.45B` equity raise at `$310` (vs. `$362.76`), the FY2026 FCF cut (`$600M` → `$460M`), `$700.8M` Q3 A/R factoring surge, `$4.51B` inventory build, and negative 2027 FCF guidance broke the "asset-light compounder" narrative.
2. **Downstream Customer CapEx & Concentration Jitters:** Media reports of OpenAI cooling near-term revenue expectations, Oracle cash-burn scrutiny, TrendForce trimming 2027 AI server growth (`~36%` → `~30%`), and reports of Google diversifying TPU assembly toward Foxconn/Quanta/Inventec compressed CLS's forward multiple.
3. **Competitive Backdrop:** Broadcom's custom ASIC (`$125B` FY27 AI guide) and Tomahawk 6 (`DS6000`/`DS6005` CPO), AMD's `Helios` (`DS6010` scale-up switch), and OpenAI's `Jalapeño` inference rack partnership underpin 2027 growth, while **Accton/Edgecore**, **Foxconn**, **Quanta**, and **NVIDIA Spectrum-X** tightly contest share and margins.

---

## 4. Variant Perception & Fermat–Pascal Scenario Inputs

- **Variant Perception:** The market is caught between a backward/consensus screen (`~8.5x–9.1x` forward P/E on `$21.50` FY27 Non-GAAP EPS) and a peak-cycle EMS fear. Neither extreme is clean: CLS genuinely holds `#1`-tier engineering scale in 800G/1.6T AI Ethernet switching and hyperscaler JDM/HPS racks, **but** normalized earnings power (`$8.70` trailing Operating EPS ex-TRS/incl. SBC on `126.11M` shares), negative 2027 FCF, 85% top-10 concentration, and historical 7.7x–17.2x EMS/JDM valuation bands mean `WATCH` discipline is appropriate until price clears a `12%` hurdle with margin of safety or 2028 FCF durability is proven.
- **Model Preferences:** `horizon: 5`, `benchmark: 6.5%` (`SP500`), `targetCagr: 12%`, `kellyScale: 0.5`, `overrides.eps: 8.70`.
- **Three-State Scenarios (`prob` sums to `1.0`):**
    - **Bull (`prob: 0.20`, `macroState: "ai_capex_boom"`, `epsCagr: 0.25`, `exitPe: 18.0`):** `$40B` FY27 scale achieved cleanly across TPU, OpenAI Jalapeño, AMD Helios, and 1.6T/3.2T HPS switches; FCF inflects strongly positive in 2028+; Operating EPS compounds `25%`/yr (`~$26.55` in FY31) at top-of-band `18.0x` multiple.
    - **Base (`prob: 0.50`, `macroState: "ai_capex_normal"`, `epsCagr: 0.14`, `exitPe: 13.5`):** Near-term hyperscaler ramps peak below `$40B` or digest after 2027 as multi-sourcing, NVIDIA Spectrum-X, `$450M+` D&A, and Thailand tax-holiday expirations normalize revenue to `$35.5B` by FY31 (`CCS Networking $19.2B`, `CCS Compute & Storage $11.5B`, `ATS $4.8B`) at `5.95%` net margin (`7.5%` post-SBC OPM, `~21%` tax) on `126.0M` shares = **`$16.76` `derivedEps`** (matching `$8.70 * 1.14^5 = $16.75`, `+0.1%` drift). Exit P/E `13.5x` matches historical EMS/JDM mid-band.
    - **Bear (`prob: 0.30`, `macroState: "ai_capex_bust"`, `epsCagr: -0.08`, `exitPe: 10.0`):** Hyperscaler capex pause / program churn hits `$4.51B` inventory and `$1.5B–$2.0B` new CapEx; A/P stretches unwind; TRS mark-to-market losses and margin reversion (`~4.5%` OPM) compress EPS `-8%`/yr (`~$5.73`) at `10.0x` trough multiple.

---

## 5. Adversarial Red-Team Case

1. **Peak-Cycle Margin & Operating-Leverage Trap:** CLS earned `2.2%–3.6%` non-IFRS operating margins in 2019–2022 before surging to `8.5%` in Q3 2026 (`9.0%` guided for FY27). Net PP&E jumped `2.4x` in 9M 2026 (`$586.0M` → `$1,403.3M`) with `~$2.5B–$3.0B` combined 2026–2027 CapEx adding `~$300M–$400M` in incremental annual depreciation. If hyperscaler volume stalls, fixed depreciation + contractual price-downs compress operating leverage rapidly.
2. **Off-Balance-Sheet A/R Factoring & Working-Capital Fragility:** `Q3 2026` Non-GAAP FCF (`$127.5M`, YTD `$412.5M`) relied on ramping sold A/R outstanding under the A/R sales program from `$nil` (YE25 & Q2'26) to **`$700.8M`** (`$1,297.5M` sold in Q3 under A/R + SFP programs) and stretching A/P `+170%` to `$5,040.6M`. Customer inventory deposits (`$560.7M`) cover only `12.4%` of `$4,509.7M` inventories. Meanwhile, the `$3.39B` Aug 2026 equity cash is pre-committed to fund 2027 negative FCF (`net use of cash`).
3. **TRS Reversal & Governance/Concentration Exposure:** At Sept 30, 2026, CLS's TRS covered `1.25M` shares at a `$288.87` strike (`$90.4M` asset). With shares near `~$188–$202`, Q4 2026 faces `~$108M+` of GAAP TRS mark-to-market reversal. Top-10 concentration sits at `85%` (`35% / 17% / 14%` top-3) under non-binding POs (`10-K` Item 1A), while `59%` of FY25 revenue came from Thailand (tax holidays expiring 2027–2029).
4. **Portfolio `ai_capex` Contagion:** CLS directly overlaps `GOOG` (TPU customer), competes with `ANET` (AI switches), and faces `NVDA` Spectrum-X bundling — amplifying `ai_capex_bust` tail drawdown if sized prematurely.

---

## 6. Claim-to-Source Verification Map (Confirm Pass: 14 / 14 PASS)

All SEC claims were verified in a fresh-context Confirm Pass via `venv/bin/python -m scripts.analysis.filings_adapter verify --ticker CLS --doc <DOC>` (`>= 0.80` confidence, `numbers_anchored=true`) or direct verbatim inspection of EDGAR `.htm` exhibits:

| #   | Claim Summary                                                                                                                                                                 | Primary Source & Locator                                                                                                                                | Confirm Status  |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| 1   | Q3'26 rev `$5,829.7M`, 9M `$14,575.3M`; GAAP diluted EPS `$3.26` Q3 / `$8.30` 9M                                                                                              | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`fil_0001030894-26-000050`, `s_0002`/`s_0002_c02`) | PASS (80%)      |
| 2   | Q3'26 CCS `$4,872.3M` (`$433.2M` / `8.9%` inc.), ATS `$957.4M` (`$62.9M` / `6.6%` inc.)                                                                                       | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`s_0002` Note 3)                                   | PASS (80%)      |
| 3   | Sep 30, 2026 cash `$3,961.3M`, inv `$4,509.7M`, A/R `$3,763.1M`, A/P `$5,040.6M`                                                                                              | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`s_0002` Balance Sheet)                            | PASS (80%)      |
| 4   | A/R sales program limit `$1,000.0M` (from `$450.0M`); `$1,297.5M` Q3 / `$2,176.9M` YTD sold under A/R + SFPs; `$700.8M` A/R program outstanding (vs `nil`)                    | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`s_0002_c13` Note 4)                               | PASS (80%)      |
| 5   | Sep 30, 2026 Term Loans `$735.6M` (`$246.9M` A + `$488.7M` B), finance leases `$88.0M`, op leases `$212.3M` (`$60.2M`+`$152.1M`), customer inv deposits `$560.7M`             | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (Notes 6, 7, 8)                                     | PASS (80%)      |
| 6   | Aug 7, 2026 offering `11,129,031` sh @ `$310.00` (`$3,391.3M` net / `$3.45B` gross); `126,111,808` sh at Oct 21, 2026                                                         | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`s_0001`, `s_0003`) & Ex. 99.1                     | PASS (80%)      |
| 7   | Q3'26 top-3 CCS customers `35%`, `17%`, `14%` (`66%` derived sum); top-10 `85%` Q3 / `84%` 9M                                                                                 | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (Note 3, Item 2)                                    | PASS (80%)      |
| 8   | Expected "net use of cash in 2027" & `$1.5B–$2.0B` 2027 CapEx                                                                                                                 | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`s_0003` MD&A)                                     | PASS (80%)      |
| 9   | Non-GAAP Adj. EPS `$3.30` Q3 / `$8.03` 9M; SBC `$21.3M` Q3 / `$71.1M` 9M; TRS `-$3.9M` Q3 loss / `+$83.2M` 9M gain; `1.25M` sh @ `$288.87` strike                             | [Q3 2026 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) (`s_0003`, `s_0004`)                                | PASS (80%)      |
| 10  | FY25 rev `$12,390.9M` (CCS `74%` / ATS `26%`), GAAP EBIT `$1,040.7M` (incl. `$253.0M` TRS gain), GAAP NI `$832.5M` (`$7.16` EPS)                                              | [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000011/cls-20251231.htm) (`fil_0001030894-26-000011`, `s_0010`)               | PASS (80%)      |
| 11  | FY25 top-10 `79%` (`73%` FY24, `64%` FY23), top-3 `32%/14%/12%`, Thailand `59%` rev by mfg location                                                                           | [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000011/cls-20251231.htm) (`s_0002`, `s_0023` Note 21)                         | PASS (80%)      |
| 12  | Non-binding MSAs, cancellable POs, customer in-sourcing/second-sourcing                                                                                                       | [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000011/cls-20251231.htm) (`s_0002`, `s_0003` Item 1/1A)                       | PASS (80%)      |
| 13  | Q4'26 guide (`$6.275B–$6.575B`, `$3.37–$3.57`), FY26 (`$21.0B`, `$11.55`, `$460M` FCF), FY27 (`$40.0B`, `9.0%`, `$21.50`, `$1.5B–$2.0B` CapEx) & Q4'25–Q2'26 Non-GAAP actuals | [Oct 26, 2026 8-K Ex. 99.1](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000049/cls-20260930prcondensedfs.htm) + prior Ex. 99.1s         | PASS (verbatim) |
| 14  | TSX NCIB acceptance for up to `3,132,127` shares (`Nov 3, 2026 – Nov 2, 2027`, ~`2.5%` public float)                                                                          | [Oct 30, 2026 8-K](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000054/ncibpressrelease-oct302026.htm) (`fil_0001030894-26-000054`)      | PASS (80%)      |

Primary IR & partner sources: [Q3 2026 IR Release](https://corporate.celestica.com/news-releases/news-release-details/celestica-announces-third-quarter-2026-financial-results-and), [DS6000 1.6TbE Release](https://corporate.celestica.com/news-releases/news-release-details/celestica-accelerates-ai-scale-networking-ds6000-series-16tbe), [AMD Helios Release](https://corporate.celestica.com/news-releases/news-release-details/celestica-and-amd-announce-collaboration-advance-next-era-ai), [OpenAI/Broadcom Jalapeño](https://openai.com/index/openai-broadcom-jalapeno-inference-chip/), [Dell'Oro 3Q 2026](https://www.delloro.com/newsroom/ai-back-end-ethernet-sales-3q-2026/).

---

## 7. Open Questions & Unverified Claims

1. **Quarantined Transcript-Only Claims (`UNVERIFIED`):**
    - Exact OpenAI `Jalapeño` dual-rack configuration (`128` accelerators via cabled backplane, direct-to-chip liquid cooling, `1.6T` Tomahawk 6 switches) did not match primary Celestica/OpenAI/Broadcom press releases.
    - Explicit management target to **return to positive FCF in 2028** and multi-generational customer funnel commentary extending into 2029–2030 (Q3 2026 10-Q only explicitly states FY2027 net use of cash).
    - Customer-specific attribution of the `$40.0B` FY2027 revenue bridge (Google TPU vs. OpenAI Jalapeño vs. AMD Helios vs. Meta/AWS 1.6T switching).
2. **Customer & Inventory Durability:** Identities and contract terms (cancelability penalties, inventory deposit adequacy) for the `35%`, `17%`, and `14%` CCS customers, and whether Google TPU v7/8th-gen diversification to Foxconn/Quanta caps CLS's compute share.
3. **Working Capital & Tax Cliff:** Whether Q4 2026 FCF achieves `$460M` without expanding off-BS sold A/R beyond `$700.8M`, and the EPS/ETR impact of Thailand tax-holiday expirations in 2027–2029.

---

## 8. Falsifiers & Candidate Dated Predictions

1. `cls-q4-26-ar-factoring-dependence` (due `2027-03-01`, `p = 0.50`): FY2026 Form 10-K reports sold A/R remaining `<= $600M` at YE2026 AND Non-GAAP FCF `>= $460M` (FALSE if off-BS factoring stays elevated >`$600M` or FCF misses `$460M`).
2. `cls-fy27-rev-guide-cut` (due `2027-07-31`, `p = 0.70`): Through Q2 2027 filings/releases, management maintains FY2027 revenue outlook `>= $35.0B` and Non-GAAP Adj. EPS `>= $18.50` (FALSE if FY27 guide is cut below either threshold).
3. `cls-ccs-margin-ceiling` (due `2027-10-31`, `p = 0.65`): Through Q3 2027, quarterly CCS segment margin remains `>= 8.0%` and consolidated Non-GAAP operating margin remains `>= 7.8%`.
4. `cls-unfactored-fcf-drain` (due `2028-02-28`, `p = 0.65`): FY2027 unfactored FCF (Non-GAAP FCF minus YoY change in sold A/R outstanding) stays `>= -$1.2B` and ending cash remains `>= $2.2B` without >`$1.0B` new equity/debt issuance.
5. `cls-customer-disengagement` (due `2028-02-28`, `p = 0.70`): Through FY2027 Form 10-K, no top-3 CCS customer drops below `10%` of revenue (with top customer staying `>= 25%`) and annual inventory write-downs remain `<= $150M`.

---

## 9. Action Items & Cross-Ticker Read-Throughs (Follow-Ups Only)

- **CLS Onboarding (this task):** Register `CLS` in `data/analysis/watchlist.json`, author `data/analysis/CLS.json`, `data/analysis/CLS.evidence.jsonl`, and `docs/thesis/CLS.md`, run `sync_configs --ticker CLS` and `scenario_checkpoints --ticker CLS --apply`, and pass `verify_thesis` + Blind Checker.
- **Cross-Ticker Follow-Ups (out of scope for this PR; do not modify other tickers now):**
    - `ANET` / `docs/thesis/industry/ai-networking.md`: Incorporate Dell'Oro 3Q 2026 update (`Celestica` and `NVIDIA` tied `#1`, `1.6T` >1M ports) and CLS's `DS6000`/`DS6005` CPO / `DS6010` UALoE launches into the next `ANET` review.
    - `GOOG` / `NVDA`: Monitor CLS's `$4.51B` inventory / negative 2027 FCF trajectory and Broadcom/OpenAI `Jalapeño` + AMD `Helios` ramps as real-time read-throughs on custom ASIC vs. GPU share.
