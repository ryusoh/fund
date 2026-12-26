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
- **Normalized EPS** uses FY26 operating earnings after employee compensation on the post-offering share count. See §4 for the swap and cash adjustments.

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

**December 25, 2026 [optical market check](industry/ai-networking.md).** FY31 scale-out and scale-up of $19.635B and $6.215B equal 20.5% and 10.4% of illustrative system spending at factory prices. With 25% less spending those ratios rise to 27.3% and 13.8%. The 21M 1.6T and 14M 3.2T scale-out ports alone require 49M bandwidth equivalents. Check accepted shipments and test yields. A packaged optical switch can contain Broadcom silicon and be resold under another brand.

The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) anchors the build in Note 3, Note 4, the cash flow statement and MD&A. Figures below are independent estimates in USD millions except EPS, percentages and days. FY26 combines nine months of results with a $6,425M fourth quarter. FY31 connects the five fiscal forecasts to the December 2026 decision date.

| Fiscal year | Networking | Custom AI compute | Other compute/storage |   CCS |  ATS | Sales | CCS margin | ATS margin |
| ----------- | ---------: | ----------------: | --------------------: | ----: | ---: | ----: | ---------: | ---------: |
| 2026        |      11900 |              4240 |                  1200 | 17340 | 3660 | 21000 |      8.85% |       6.4% |
| 2027        |      19400 |             13300 |                  1450 | 34150 | 4000 | 38150 |      9.25% |       6.5% |
| 2028        |      24700 |             18700 |                  1600 | 45000 | 4360 | 49360 |      9.50% |       6.6% |
| 2029        |      28400 |             22100 |                  1730 | 52230 | 4700 | 56930 |      9.60% |       6.5% |
| 2030        |      30900 |             24400 |                  1850 | 57150 | 5000 | 62150 |      9.50% |       6.5% |
| 2031        |      33100 |             26100 |                  1950 | 61150 | 5300 | 66450 |      9.25% |       6.4% |

AI infrastructure overlaps both CCS lines. HPS accounts for 40% of Q3 sales and is included once. The custom split assumes $300M per quarter of other compute/storage in FY26. The company reports only the combined category. Q3 networking of $3,263M and compute/storage of $1,609M imply Q4 of $3,573M and $1,843M from nine-month totals. FY27 requires quarterly averages of $4,850M and $3,688M, respectively. At flat content per system, the latter requires twice Q4 throughput. A 25% richer rack still requires 60% more units. A quarter delay on half the $9,060M incremental custom ramp costs about $1,133M of sales.

Switch design, thermal validation, firmware integration and factory yields make switching costly during a generation. Hyperscalers can reclaim design work or split the next build between Accton, Quanta and Foxconn. The [FY25 10-K](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000011/cls-20251231.htm) describes program bidding, limited price and volume protection, some scheduled price cuts and majority coverage for unused forecast inventory. Those terms leave collection timing and idle lines exposed. Q3 customers represented 35%, 17% and 14%. Transferring a quarter of the largest allocation would remove 8.75% of sales at unchanged mix. Thailand and US expansion must qualify on schedule. FY27 sales per dollar of cumulative FY26–27 capex reach 13.9, a throughput test that includes legacy plants and purchased components.

#### Networking revenue bridge

The [October Investor Day presentation](https://celestica.gcs-web.com/static-files/eae1cdfa-c5fe-40df-84d4-fa8f145491aa#page=27) splits FY26 guidance into $10.6B networking technology and $1.2B optical and other. Nine-month sales of $8.327B plus 65% growth on Q4 FY25 sales of $2.1146B imply $11.816B. The $11.90B estimate requires 69% Q4 growth. The difference sits in the assumed switch mix.

The table allocates the sales above in USD billions. Scale-out equals the four speed groups, with 1.6T split by use. Only the new sale enters revenue on replacement. Scale-up is the residual after scale-out and other networking. Its steep implied growth from a small starting point is a check on required awards. Exclude trays already in compute and optics already in switch prices.

| FY  |  400G |  800G | 1.6T replacement | 1.6T new |   3.2T | Scale-out | Scale-up | Other |  Total |
| --- | ----: | ----: | ---------------: | -------: | -----: | --------: | -------: | ----: | -----: |
| 26  |  .400 | 5.600 |             .140 |     .910 |      0 |     7.050 |     .250 | 4.600 | 11.900 |
| 27  |  .400 | 6.660 |             .975 |    4.875 |      0 |    12.910 |    1.290 | 5.200 | 19.400 |
| 28  | .2625 | 4.800 |            2.900 |    7.540 |      0 |   15.5025 |   3.4475 | 5.750 | 24.700 |
| 29  |  .160 | 2.700 |            3.500 |    8.500 |  2.300 |    17.160 |    4.990 | 6.250 | 28.400 |
| 30  |  .135 | 1.500 |            3.080 |    7.480 |  6.400 |    18.595 |    5.505 | 6.800 | 30.900 |
| 31  |  .090 |  .960 |            2.430 |    6.075 | 10.080 |    19.635 |    6.215 | 7.250 | 33.100 |

Networking grows 22.7% annually over five years but only 10.3% after FY28. Modeled 1.6T scale-out ports rise from 18M in FY28 to 24M in FY29–30 and ease to 21M in FY31. Revenue per port falls from $580 to $405 as customers renegotiate. The 3.2T ramp reaches 14M ports at $720 in FY31. Delaying one quarter of FY30 3.2T volume puts $1.6B at risk before substitution or work-in-progress recognition. Management identified six scale-out and four scale-up 1.6T wins in the [Q3 call](https://www.fool.com/earnings/call-transcripts/2026/10/27/celestica-cls-q3-2026-earnings-call-transcript/). No award sizes or factory throughput limits were disclosed.

FY30 other networking assumes $1.80B optical and other, $3.10B front-end, $0.85B inter-site and $1.05B of other manufacturing. Assuming comparable manufacturer revenue, the annual Ethernet pools on slide 32 imply 22.1% scale-out share ($18.595B of $84B) and 10.0% scale-up ($5.505B of $55B). Include UALink over Ethernet once and exclude native UALink and NVLink. [Dell’Oro](https://www.delloro.com/research/data-center-infrastructure/data-center-switch-ai-back-end-networks/) includes scale-across in its broader coverage. Moving all $0.85B inside scale-out raises its share to 23.1% without changing revenue. Attribution of branded resale versus ODM invoices remains uncertain. Count one sale per switch. Slide 36 customer and port statistics cannot establish global scale-up share.

The [HPE Helios specification](https://www.hpe.com/us/en/collaterals/collateral.a50014674enw.html) illustrates six dual-chip trays for 72 GPUs. Slide 33 identifies Celestica’s DS6010 design. Assume 65,000 eligible rack equivalents across architectures, 97% accepted, 90% separately recognized and $50,000 per tray. The FY30 residual needs 32.3% allocation. At 45% it reaches $7.66B. Extending that sensitivity to 78,000 equivalent racks and $47,000 per tray produces $8.64B in FY31, or $35.53B networking. Keep $33–36B as the central planning range pending allocation and yield data.

#### CCS operating leverage

Q3 CCS margin rose 60 bp to 8.9% through leverage. Management expects FY27 gross margins around 11% and sees networking as accretive. The base assumes more engineering revenue per design and better absorption of factory and administrative costs. It reaches 9.60% CCS margin in FY29 before price cuts and second sourcing give back 35 bp. The [optics roadmap](https://celestica.gcs-web.com/static-files/eae1cdfa-c5fe-40df-84d4-fa8f145491aa#page=34) includes XPO, CPO and NPO. The hyperscaler CPO award targets late FY27 production. Clean-room investment and rework can delay the benefit.

At an assumed 8% compute/storage operating margin, networking needs about 10.77% in FY30 and 10.31% in FY31 to support the blended path. These are inferred operating margins. Supplier price reductions or silicon pass-through could prevent that outcome. Each 50 bp on FY30 CCS changes operating profit by $286M and after-tax EPS by $1.73. At unchanged sales, FY31 CCS margins of 8.65%, 9.25% and 10.50% imply normalized EPS of $32.28, $34.50 and $39.14. The $35.53B networking sensitivity at 9.25% adds about $1.36 to base EPS before extra financing. No multiple or probability uplift accompanies these estimates.

| FY  | Adjusted operating % | GAAP operating % | Net finance |             Tax | Net income | Shares M | GAAP EPS | Adjusted EPS | Normalized EPS |
| --- | -------------------: | ---------------: | ----------: | --------------: | ---------: | -------: | -------: | -----------: | -------------: |
| 26  |                 8.42 |             8.18 |        43.8 | actual + Q4 20% |       1395 |      120 |    11.63 |        11.59 |          10.95 |
| 27  |                 8.96 |             8.47 |          85 |             20% |       2518 |      127 |    19.83 |        21.00 |          20.05 |
| 28  |                 9.24 |             8.81 |         110 |             21% |       3348 |      127 |    26.36 |        27.70 |          26.55 |
| 29  |                 9.34 |             8.93 |          98 |             22% |       3890 |      127 |    30.63 |        32.07 |          30.78 |
| 30  |                 9.26 |             8.86 |          83 |             23% |       4178 |      127 |    32.90 |        34.38 |          33.02 |
| 31  |                 9.02 |             8.64 |          65 |             23% |       4370 |      127 |    34.41 |        35.96 |          34.50 |

Nine-month GAAP $978.3M plus SBC $71.1M, less swap gains $83.2M, plus amortization $29.9M, less recoveries and miscellaneous income $1.7M and tax adjustments $47.4M yields adjusted $947M. Q4 adds $561M segment profit before $23.9M SBC, $10M amortization and $6M finance. Normalize by charging SBC at an assumed 19% FY26 tax shield, then annual rates above. Thai holidays expire in stages during 2027–29. The four-point tax increase is a stress assumption including mix, worth about $1.71 per FY30 share versus 19%. Assume zero further swap gains and $35/30/25/20/15M annual excluded amortization after FY26. The August issue of 11.13M shares raised $3,391M. Divide $1,314M normalized FY26 earnings by 127M prospective diluted shares for $10.35 at inception. Assume cash offsets for awards and no net repurchases. The larger denominator already reflects issuance.

| FY  | Gross AR | Sold AR | Inventory | Payables | Deposits | Change in gross working capital |  D&A | SBC |  OCF | Gross capex |  FCF | Owner cash | Incremental ROIC |
| --- | -------: | ------: | --------: | -------: | -------: | ------------------------------: | ---: | --: | ---: | ----------: | ---: | ---------: | ---------------: |
| 26  |     4545 |     750 |      4762 |     5274 |      563 |                             917 |  190 |  95 | 1607 |        1000 |  607 |       −238 |              39% |
| 27  |     6794 |     900 |      6512 |     7070 |      837 |                            1929 |  367 | 151 | 1258 |        1750 | -492 |       -793 |            38.0% |
| 28  |     8520 |     900 |      7944 |     8906 |     1083 |                            1075 |  599 | 185 | 3057 |        1500 | 1557 |       1372 |            42.7% |
| 29  |     9670 |     900 |      8745 |     9995 |     1111 |                             837 |  800 | 210 | 4063 |        1350 | 2713 |       2503 |            38.0% |
| 30  |    10387 |     900 |      9244 |    10608 |     1212 |                             500 |  970 | 225 | 4873 |        1250 | 3623 |       3398 |            34.9% |
| 31  |    11105 |     900 |      9884 |    11342 |     1296 |                             540 | 1070 | 240 | 5140 |        1260 | 3880 |       3640 |            23.9% |

Gross AR uses 79/65/63/62/61/61 days of sales. Inventory, payables and deposits use 93/70/66/63/61/61, 103/76/74/72/70/70 and 11/9/9/8/8/8 days on 89% cost of sales. These ending balances use annual throughput. Rapid growth inflates FY26 ratios relative to quarterly average days. Q3 reported cycle improvement from 61 days at FY25 close to 42 includes supplier credit and receivable sales. D&A lags commissioning, with roughly $180–230M annual additions as $1.35–1.75B cohorts enter service over roughly seven years.

OCF equals earnings plus D&A and SBC less gross working capital growth plus change in outstanding sold AR. FY26 retains actual nine-month OCF of $1,156.9M and models only Q4 changes from September. Gross capex of $767.4M through September gives $389.5M cash versus company FCF $412.5M including disposal proceeds. Deduct the $700.8M increase in outstanding sales once, then SBC, leaving −$382.4M. Deducting all $2,176.9M of receivables turnover would count collections twice. Owner cash applies this same convention annually. The $3,961M September cash balance covers the modeled FY27 deficit, subject to operating liquidity needs.

Incremental ROIC divides change in tax-adjusted segment profit after SBC by gross working capital investment plus capex less D&A. FY25 starts at ($927M − $69.8M) × 80%. FY26 uses 19%. This proxy excludes acquisition capital and lease changes. Supplier credit can inflate it. A ten-day FY27 payment acceleration costs $930M, ten extra inventory days another $930M and ten extra collection days $1,045M. Together they nearly exhaust September cash after the base deficit. A factoring unwind removes $900M from reported year-end funding versus plan with no second charge to owner cash.

### 4.2 Bull Case – Repeat design wins

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.14
    - `valuation.exitPe`: 20

- EPS CAGR rationale (`0.14`): Two years at 78% followed by three at 14% require $85B sales and 7.26% normalized net margin on 127M shares. Success requires share gains across two product transitions and pricing for design content.
- Exit PE rationale (`20`): Ten further years near 10% earnings growth at 80% cash conversion, improving to 90% in maturity, support about 20×. Failure to generate positive organic cash in FY28 invalidates this premium.

### 4.3 Base Case – Utilization catches up

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.091289
    - `valuation.exitPe`: 14

- EPS CAGR rationale (`0.091289`): FY27 operating EPS of $20.05 rises to $26.55 in FY28, a two-year CAGR of 60.1554% from FY26. Subsequent sales growth of 15%, 9% and 7%, utilization and tax normalization lead to $34.50.
- Exit PE rationale (`14`): [Flex FY26](https://www.sec.gov/Archives/edgar/data/866374/000086637426000009/flexex991-3312026.htm) earned 6.3% adjusted operating margin and [Jabil FY26](https://investors.jabil.com/news/news-details/2026/Jabil-Posts-Fourth-Quarter-and-Fiscal-Year-2026-Results/default.aspx) earned 5.8% core. Allow about 300 bp over their midpoint for engineering and CCS mix. At 10.5% required return, ten years of 5.5% growth and 80% owner conversion followed by 3% growth and 90% conversion yield roughly 14×. Recent trailing multiples reflect a smaller earnings denominator before the ramp.

### 4.4 Bear Case – Allocation loss

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: -0.025
    - `valuation.exitPe`: 10

- EPS CAGR rationale (`-0.025`): Two years at 25% capture existing orders before annual declines of 2.5%. At $40B sales, 4.95% normalized margin and 132M shares after a hypothetical 5M-share funding round, EPS is $15. Complete cancellation could produce a deeper loss.
- Exit PE rationale (`10`): At 3% growth and 73% conversion, the same discount rate implies 10×. Lower utilization hits margins. Poorer collection and replacement spending reduce cash conversion. Use the common discount rate throughout.

The central state requires one successful ramp. The 25% downside allows for a program reset despite inventory protections. The 20% upside requires both successive wins and cash recovery. These judgmental weights are close to the portfolio regime check of 24/55/21 for bear/base/bull. Four guidance beats support the upside but provide little evidence about funding a near doubling.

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
    - FY2027 sales of $35B–$40B with adjusted operating margin near 9% and elevated investment. Check FY28 CCS margin against 9.25% and the 9.50% plan.

Score FY28 owner cash above $1B independently. A miss triggers a review of customer allocations, overdue receivables, inventory aging, deposits and line utilization. A faster ramp can consume cash through qualified tooling and order-backed inventory. Recheck conversion within two quarters. Cut the margin path if lost awards or aging stock coincide with weaker utilization and continued cash shortfalls.

---

## 8. Evidence Log & Updates

Detailed evidence stream is maintained in `data/analysis/CLS.evidence.jsonl`; research dossier in [cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md).

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/CLS.evidence.jsonl`
- Initial deep-research dossier: `docs/research/tickers/cls-initial-thesis.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-26 – First-year earnings checkpoints

The FY27 base build gives $21.00 adjusted EPS on $38.15B sales. Deducting $0.95 per share for stock compensation gives $20.05. Applying the same deduction to management’s $21.50 outlook gives $20.55 in Bull. The FY28 targets remain $26.55 and $32.79. That leaves about 32% base growth in FY28 after the roughly 94% FY27 increase.

#### 2026-12-24 – Networking and CCS margin review

The $33.10B FY31 networking base includes scale-up. Compared with the initial registration below, FY31 CCS margin rises from 8.65% to 9.25% and normalized EPS from $32.28 to $34.50. Correcting the earlier incremental ROIC calculation gives 28.3%, 24.1% and 27.4% for FY29–31 under the original margins. Section 4 uses the revised path.

At the same $227.075 snapshot, mean CAGR reaches 16.98%, geometric CAGR 12.80%, full Kelly 11.20% and scaled Kelly 3.92%. Buy and fair thresholds reach $282.28 and $363.10. FY27–31 owner cash discounted at 10.5% with 3% perpetual growth supports $292 per share, falling to $248 with $500M recurring additional investment from FY28. WATCH pending conversion evidence.

#### 2026-12-24 – Owner earnings and the capacity cycle

At the December 23 stored quote of $227.075, expected CAGR rose from 8.96% to 16.17%, geometric CAGR reached 11.97% and scaled Kelly moved from 0.29% to 3.55%. The model buy and fair thresholds reached $272.56 and $350.60. Maintain WATCH pending conversion evidence. FY27 adjusted EPS of $20.79 trails the $21.50 guide because average compute throughput must double. The original FY28 owner-cash test is $1B. See the revised interpretation in §7.2. Revisit at the January results and after each capacity qualification.

Discounting FY27–31 owner cash at 10.5% with 3% perpetual growth gives $268 per share before separate cash or debt adjustments. A $500M recurring investment increase from FY28 lowers this to $224. The five-fiscal-year FY26–30 gross FCF control gives $256, versus $150 on historical economics. Gross FCF grew from $303M in FY24 to $458M in FY25. A higher structural margin and lower growth investment support recovery, but annual cash remains much less certain than recognized sales.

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
