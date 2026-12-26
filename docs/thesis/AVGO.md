# AVGO – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: AVGO – Broadcom Inc.
- **Date**: 2026-12-25
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5% (SP500)
- **Target CAGR (Hurdle)**: 12%
- **Findings docs**: [initial thesis](../research/tickers/avgo-initial-thesis.md) (2026-12-22; 4-subagent deep research + 15/15 SEC fresh-context confirm pass)
- **Industry docs**: [ai-networking.md](industry/ai-networking.md) · [cloud-ai-ecosystem.md](industry/cloud-ai-ecosystem.md)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 10000
    - Kelly scale: 0.35

- **Position**
    - Watchlist: 0 shares (tracked via `data/analysis/watchlist.json`); live portfolio data is pipeline-owned — see `data/analysis/AVGO.json`.
    - Constraints: min 0%, max 5%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/AVGO.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Semiconductor Solutions** (70.3% of FY2026 revenue, `US$74.897bn`): custom AI accelerators/XPUs and XPU-based racks/systems; merchant Ethernet switching and routing silicon (`Tomahawk`, `Jericho`); Ethernet NICs, PHYs, and optical/III-V laser components; wireless FBAR RF filters; PCIe switches, RAID/HBA, Fibre Channel, storage controllers, and broadband access.
    - **Infrastructure Software** (29.7% of FY2026 revenue, `US$31.634bn`): VMware Cloud Foundation (`VCF`), private-cloud/Telco/security/application-networking platforms, mainframe software, Symantec cybersecurity, enterprise devops/databases, and Fibre Channel networking software.
- Geography / customer concentration:
    - FY2026 shipment-destination mix: Taiwan 24.2%, Singapore 20.6%, United States 17.3%, China including Hong Kong 13.6%, and other foreign countries 24.3% (majority of semiconductor title transfers in Penang, Malaysia).
    - Direct sales to one semiconductor solutions distributor represented 49% of FY2026 total revenue (up from 32% FY2025 and 28% FY2024), and one customer accounted for 68% of net trade accounts receivable (up from 44% FY2025). Leading-edge CMOS wafers are predominantly manufactured by TSMC.
- Business model in one sentence:
    - Broadcom pairs fabless custom-AI and merchant-networking silicon leadership with a recurring enterprise infrastructure software franchise while deploying proprietary III-V/FBAR fabs where IP protection matters most.

### 1.2 Why this is in my universe

- Thesis type:
    - High-ROIC AI custom-silicon and Ethernet networking leader paired with a cash-generative software segment, transitioning into a more hardware-intensive and vendor-financed AI-rack phase; zero-share `WATCH` onboarding.
- My edge / variant perception vs market:
    - The market either extrapolates explosive custom-XPU revenue as software-quality compounding or panics over headline percentage gross-margin dilution. The differentiated underwriting treats both sides rigorously: (a) Base credits strong near-term committed RPO growth (`US$186.0bn`) while applying a haircut to FY2028 consensus and fading Stage-2 growth to 10% as rack pass-through mix, dual-sourcing, and post-TFC software deceleration bite; and (b) Bear explicitly underwrites supply-commitment cyclicality (`US$96.5bn` FY2028) and partial off-balance-sheet RVG/vendor-financing credit friction (`US$72bn` capped RVGs, `US$15.7bn` loan, `US$42bn` convertible-note backstop). Unproved upside in multi-customer XPUs, scale-up Ethernet, and CPO is preserved in Bull rather than set to zero.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/AVGO.json` (`market` auto-refreshed by `sync_configs`; `derived` recomputed from scenarios and market data) and the analysis lab. Dated prices, vendor multiples, and engine outputs belong strictly in §8.2 and `decision_journal`.

Valuation basis controls:

- FY2026 normalized diluted EPS is US$10.33. Section 4 reconciles GAAP, adjusted and cash measures.
- Exclude inconsistent FY0 EPS and any unbridged forward EPS. Use the dated sales checks in §8.2 only as diagnostics.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **High-speed SerDes & custom-ASIC platform:** Integrating processor cores, HBM, 224G SerDes, and advanced 2D/3D packaging at leading nodes creates multi-year co-design switching costs with hyperscalers and frontier AI labs.
    - **Merchant Ethernet silicon dominance:** `Tomahawk` (shallow-buffer, low-latency) and `Jericho` (deep-buffer, cell-based VOQ) remain the industry benchmark for open AI back-end and scale-across Ethernet fabrics.
    - **Enterprise software lock-in:** VMware Cloud Foundation, mainframe, and Symantec suites run mission-critical enterprise workloads with high switching friction.
    - **Proprietary III-V / optical & RF IP:** Internal U.S. and Singapore fabs protect FBAR and InP laser processes critical for wireless and optical interconnects.
- Moat durability / erosion paths:
    - Durability rests on executing multi-generation custom-XPU ramps (Google/Apple/Meta LTAs through 2029–2031), Tomahawk 6 / Jericho 4 / scale-up Ethernet adoption, and durable VCF retention.
    - Erosion risks include customer-owned tooling (COT) and dual-sourcing (e.g., Google/MediaTek), full-rack pass-through commoditizing gross margins, EU antitrust remedies on VMware bundling/VCSP partners, and frontier-lab financing losses.

### 2.2 Unit economics & returns

- Unit / contract economics:
    - Traditional silicon and software carry extraordinary margins (FY2026 Infrastructure Software 81.3% segment operating margin; Semiconductor Solutions 61.0% segment operating margin). However, shifting toward full custom-XPU racks introduces pass-through HBM, packaging, and chassis BOM, compressing percentage gross margins and dramatically lifting working-capital intensity (AR `+178.7%`, inventory `+152.6%` in FY2026).
- Returns on capital:
    - FY2026 GAAP gross margin was 68.54% (Non-GAAP 74.99%), GAAP operating margin 51.39% (Non-GAAP 67.02%), and FCF margin 42.50% (`US$45.281bn` on `US$106.531bn` revenue). Normalized 15%-tax ROIC on average debt + equity − cash (including `US$98.0bn` goodwill) was ~34.30%.
- Cyclicality:
    - Historically cushioned by software, FY2026 shifted Semiconductor Solutions to 70.3% of revenue (74.9% in Q4). `US$130.471bn` of unconditional purchase commitments (`US$96.499bn` maturing FY2028) amplifies both upside delivery and downside digestion risk.
- QMJ Quality Scorecard:
    - **Profitability & cash conversion:** elite GAAP/Non-GAAP margins, though FY2026 OCF lagged Non-GAAP net income by `US$10.7bn` due to working-capital expansion even after `US$6.042bn` non-recourse AR factoring.
    - **Profitability growth:** FY2023–FY2026 revenue CAGR was 43.81% (aided by VMware acquisition and AI ramp); maintaining incremental ROIC on rack systems and vendor financing is the core test ahead.
    - **Safety:** FY2026 net debt / simple EBITDA improved to 0.45× (`US$28.6bn` cash vs. `US$57.2bn` carrying debt, `US$0` short-term), **but** tangible equity is `-US$10.04bn` and off-balance-sheet AI-rack RVGs/loans/swaps add substantial contingent credit exposure.
    - **Payout & dilution discipline:** quarterly dividend raised 11% to `US$0.72/sh` and `US$20bn` buyback authorized through Dec 2027, yet FY2026 basic shares still rose +0.9% (+43M) against `US$25.2bn` in vested RSU market value.

#### Peer comparison (3 direct competitors)

Common conventions: synchronized latest TTM SEC EDGAR GAAP filings ending Sept–Nov 2026 (`AVGO` FY26, `NVDA` Q3 FY27, `MRVL` Q3 FY27, `ANET` Q3 FY26); FCF = OCF − CapEx; audited FY ROIC = `OpInc × 85% / average(debt + equity − cash & ST marketable debt)` (excluding NVDA non-operating equity portfolio); simple EBITDA = `OpInc + D&A`. Dated valuation multiples live in the [research dossier](../research/tickers/avgo-initial-thesis.md) rather than in this living thesis.

| Ticker | Rev CAGR (3Y) | Gross / Op / FCF Margin (TTM) | ROIC (FY) | Net Debt / EBITDA | P/E basis              | Moat Edge vs. Subject                                                                                |
| ------ | ------------: | ----------------------------: | --------: | ----------------: | ---------------------- | ---------------------------------------------------------------------------------------------------- |
| AVGO   |        43.81% |      68.54% / 51.39% / 42.50% |    34.30% |             0.45× | Pipeline-owned USD P/E | Custom XPUs + dominant Ethernet silicon + VMware VCF software franchise                              |
| NVDA   |       100.05% |      74.92% / 66.08% / 41.11% |   149.99% |            −0.09× | Pipeline-owned USD P/E | Wider CUDA/NVLink full-stack ecosystem & scale, impaired by governance/ICFR/legal overhangs          |
| MRVL   |        11.45% |      52.53% / 17.54% / 17.24% |     6.88% |             0.33× | Pipeline-owned USD P/E | Optical DSP/interconnect niche; far smaller scale, lower margins/ROIC, warrant & M&A dilution        |
| ANET   |        27.15% |      62.88% / 43.83% / 42.20% |   197.52% |            −2.71× | Pipeline-owned USD P/E | Sticky EOS NOS & debt-free balance sheet, but buys Broadcom silicon and faces Spectrum-X/ODM rivalry |

- Better-rival check:
    - Broadcom is decisively superior to `MRVL` on scale, margins, ROIC, SBC-adjusted FCF, and balance-sheet simplicity (no customer-warrant contra revenue). Against `ANET`, Broadcom offers broader custom-compute exposure and owns the underlying merchant silicon, though `ANET` carries zero debt, zero RVGs, and zero EU antitrust exposure. Against `NVDA`, Broadcom offers cleaner corporate governance and 30% recurring software cash flows, though both now carry heavy off-balance-sheet AI-infrastructure commitments and credit backstops.

### 2.3 Management & capital allocation

- Management quality:
    - CEO Hock Tan (age 75, no written employment contract) has an exceptional 20-year M&A, operational-efficiency, and silicon-execution record. Effective June 12, 2026, Amie Thuener (formerly Alphabet VP & Chief Accounting Officer) succeeded Kirsten Spears as CFO, standardizing reporting on Non-GAAP Operating Income (retiring Adjusted EBITDA).
- Capital allocation:
    - FY2026 returned `US$12.39bn` in dividends, `US$8.45bn` in program buybacks, `US$1.84bn` in tax-withholding retirements, and repaid `US$8.31bn` net debt. However, H2 FY2026 pivoted aggressively toward using Broadcom's balance sheet for customer financing (RVGs, delayed-draw loans, convertible-note backstops), raising capital-allocation risk substantially.
- Alignment:
    - Mr. Tan's September 2025 PSU extension award (610,521 target / 1.83M max shares) retains him through FY2030 with a strict lock-up, **but** vests exclusively on peak 4-quarter GAAP AI revenue (`US$60bn/90bn/105bn/120bn`) during FY2028–FY2030 — zero margin, ROIC, FCF, or credit-loss hurdles.

#### Cross-quarter management claim tracker

| Quarter / Event          | Operating Question      | Management Claim & Conditions                                                              | Subsequent Actions & Verified Outcome                                           | Delta                        |
| ------------------------ | ----------------------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------- | ---------------------------- |
| 2025-Q4 / PSU Extension  | CEO retention & AI goal | Retain Hock Tan through FY2030 tied to `US$60bn–US$120bn` 4Q AI rev                        | Q4 FY26 AI rev hit `US$22.3bn`; Q1 FY27 guided `US$26.0bn` (`US$104bn` runrate) | `strengthened`               |
| 2026-Q2 / Apr–Jul 8-Ks   | Custom-XPU durability   | Multi-year Google TPU/supply, Anthropic ~3.5 GW, Meta 2nm, Apple ASIC LTAs                 | RPO surged +459% YoY to `~US$186.0bn` by FY2026 year-end                        | `strengthened`               |
| 2026-Q3 / CFO Transition | Reporting metric        | Retire Adjusted EBITDA in favor of Non-GAAP Operating Income                               | Maintained in Q4 FY26 release and Q1 FY27 guidance (~66% Non-GAAP OPM)          | `continued`                  |
| 2026-Q3 / Software TFC   | Contract structure      | Removed TFC clauses for majority of new software contracts (effective Q3)                  | Upfront license rev jumped +38.5% to `US$10.8bn`; deferred rev fell −7.1%       | `continued`, outcome pending |
| 2026-Q4 / Ex. 99.1       | Q1 FY2027 outlook       | `~US$38.7bn` rev, `US$26.0bn` AI semi, `~66%` Non-GAAP OPM, `US$0.72` div, `US$20bn` repos | Future commitment; Q1 FY2027 release pending (~March 2027)                      | `continued`, outcome pending |

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - Multi-customer custom AI XPU deployments, `Tomahawk 6` / `Jericho 4` / scale-up Ethernet fabrics, wireless/storage/broadband stability, and VCF enterprise private-cloud renewals.
- Price / mix:
    - Shift from bare silicon dies toward full AI racks raises revenue per accelerator while lowering percentage gross margins; software mix shifts toward renewals after TFC pull-forward.
- Margin drivers:
    - OpEx discipline sustaining high Non-GAAP operating margins despite lower percentage gross margins, offset by Singapore global minimum tax (+6.4 pts ETR in FY2026), rising CapEx, and the Q2 FY2027 employee RSU grant reset.
- Balance sheet:
    - `US$58.8bn` principal debt (`US$20.8bn` maturing FY2028–FY2031) and `US$7.5bn` undrawn revolver alongside off-balance-sheet AI-rack RVGs, swap guarantees, customer term loan, and `US$130.5bn` supply commitments.
- Optionality:
    - Intra-rack Scale-Up Ethernet (`SUE`), 102.4T co-packaged optics (`TH6-Davisson`), sovereign/enterprise Private AI on VCF, and new frontier-lab custom XPU generations.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Extreme concentration (49% single distributor revenue; 68% single customer AR), hyperscaler dual-sourcing (MediaTek/COT), Taiwan/TSMC wafer dependency, U.S.–China export controls, and VMware enterprise churn post-repricing.
- Financial risks:
    - `US$72bn` capped off-balance-sheet RVGs (`US$43bn` Oct 2026 SPE + `US$29bn` June 2026 leasing entity), `US$5.5bn` swap guarantees, `US$1.5bn` SPE loan, `US$15.7bn` customer term loan, `US$42bn` lessee convertible-note backstop, `US$96.5bn` FY2028 unconditional purchase commitments, negative tangible equity (`-US$10.04bn`), and `US$25.2bn` FY2026 vested RSU market value.
- Governance / headline risks:
    - CEO Hock Tan age 75 with no written contract or named successor; revenue-only PSU incentives; EU antitrust `Case AT.40924` / `T-280/26 R` and CISPE `Case T-503/25`; Dell/VMware Sec. 355 tax indemnity.
- Explicit thesis-kill triggers:
    - Frontier-lab lessee default, RVG payout/loss accrual, or draw on the `US$42bn` convertible-note backstop.
    - AI capex digestion hitting the `US$96.5bn` FY2028 purchase-commitment cliff (excess inventory charges or negative FCF).
    - Consolidated Non-GAAP gross margin falling below 66% (Semi GM <60%) indicating structural hardware-OEM re-rating.
    - Loss of a major custom-XPU socket or >30% MediaTek dual-sourcing share at Google.
    - Infrastructure Software stalling below 5% YoY post-TFC conversion or binding EU antitrust remedies.
    - Unplanned CEO departure without a credible named successor.

#### Market reaction function (historical shocks)

Two-year weekly volatility was 6.92% (`2024-12-20` to `2026-12-21`).

| Period                |              Move | Catalyst                                                                              | Noise vs. Thesis-Killer                                          |
| --------------------- | ----------------: | ------------------------------------------------------------------------------------- | ---------------------------------------------------------------- |
| 2025-01-27 (day)      |           −17.40% | DeepSeek-R1 efficiency shock                                                          | Overreaction noise — inference scaling boosted XPU demand        |
| Wk 2025-04-04 → 04-11 | −13.50% → +24.37% | U.S. reciprocal tariffs → 90-day pause                                                | Macro noise (absent permanent semi/Taiwan tariffs)               |
| Wk 2025-09-05 / 10-13 | +12.61% / +9.88%d | Hock Tan FY30 PSU extension + OpenAI 10 GW collaboration                              | Thesis-strengthening multi-customer XPU signal                   |
| Wk 2025-11-28 → 12-12 | +18.45% → −11.43% | Gemini/TPU buzz (unverified); Q4 FY25 GM-dilution warning                             | Noise / watch-item — percentage GM fell while OPM/FCF surged     |
| Wk 2026-04-10         |           +18.12% | Google TPU 2031 + Anthropic 3.5 GW 8-K; Meta 2nm MTIA release                         | Thesis-strengthening — refuted insourcing fears                  |
| Wk 2026-06-05         |           −13.66% | Post-Q2 FY26 beat sell-the-news off 52w high                                          | Peak-multiple valuation air-pocket noise                         |
| Wk 2026-11-13 → 11-20 | +18.16% → −12.28% | NVDA CEO resignation rotation; unverified Kuo TPU 8i / PT-cut report                  | Nov 13 flow noise; Nov 20 dual-sourcing watch-item               |
| 2026-12-04 → Wk 12-18 |  −7.82% → +11.47% | Unverified OpenAI rev-shortfall press; Q4 FY26 blowout & Q1 FY27 guide (`2026-12-09`) | Dec 4 counterparty-credit risk signal; Dec 11–18 backlog confirm |

- Short-term price drivers vs. long-term fundamentals:
    - Macro/tariff headlines, AI-efficiency scares, and percentage-GM optics drive routine ±10–20% noise. Five-year owner earnings are governed by counterparty credit health across the `US$72bn+` vendor-financing stack, custom-XPU retention/margins, FY2028 supply-commitment absorption, and organic software retention post-TFC conversion.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

**December 25, 2026 [optical market check](industry/ai-networking.md).** FY31 scale-out and scale-up at $18B and $13B consume 18.75% and 21.7% of assumed Ethernet system spending if fully comparable. Adding $5B of Marvell switching pushes scale-out silicon to 24% before captive parts. A 25% spending cut would require 32% content, above the 30% test. Separate the $34B connectivity line and custom XPUs. Check merchant chip orders against actual system deployments before raising either forecast.

The [FY2026 release](https://www.sec.gov/Archives/edgar/data/1730168/000173016826000089/avgo-11012026x8kxex99.htm) reconciles GAAP income of 45.466 to adjusted 57.903 (USD bn). Add 7.948 acquisition amortization, 8.328 SBC, 0.380 restructuring, 0.002 deal costs, 0.161 debt extinguishment and 0.173 investment losses. Subtract 0.315 excise reversal and 4.240 tax adjustments. GAAP uses 4.883bn shares ($9.31), adjusted uses 4.941bn ($11.72). For repeatable earnings, take GAAP EBIT 54.742 plus amortization only, subtract 2.656 cash interest and tax at 16%, then divide by 4.883bn. This gives $10.33 with recurring compensation and restructuring expensed. No interest on excess cash or future M&A assumed.

OCF 47.239 less 1.958 CapEx yields $9.27 per share, or $7.57 after SBC. The latter is a replacement-cost sensitivity. Using vested value of 25.217 instead gives $4.11, sensitive to past appreciation. Do not charge both or deduct buybacks again. Amortization runoff alone adds about $0.94 per share by FY2031 at fixed tax and shares, distorting GAAP growth. FY2024 GAAP $1.23 versus adjusted $4.87 also makes a historical GAAP P/E floor inappropriate.

#### Annual operating and cash model

| USD bn except as marked                 |    FY27 |    FY28 |    FY29 |    FY30 |    FY31 |    FY32 |    FY33 |
| --------------------------------------- | ------: | ------: | ------: | ------: | ------: | ------: | ------: |
| Custom AI incl. rack content            |   95.00 |  165.00 |  191.00 |  207.00 |  222.00 |  236.00 |  250.00 |
| AI networking                           |   30.00 |   50.00 |   55.00 |   60.00 |   65.00 |   70.00 |   76.00 |
| Scale-out                               |    7.00 |   10.00 |   13.00 |   16.00 |   18.00 |   20.00 |   22.00 |
| Scale-up                                |    1.00 |    4.00 |    7.00 |   11.00 |   13.00 |   14.00 |   16.00 |
| Across and connectivity                 |   22.00 |   36.00 |   35.00 |   33.00 |   34.00 |   36.00 |   38.00 |
| Other semiconductors                    |   17.00 |   18.00 |   19.00 |   20.00 |   21.00 |   22.00 |   23.00 |
| Infrastructure software                 |   34.00 |   36.00 |   38.00 |   40.00 |   42.00 |   44.00 |   46.00 |
| Revenue                                 |  176.00 |  269.00 |  303.00 |  327.00 |  350.00 |  372.00 |  395.00 |
| Adjusted operating profit               |  111.46 |  163.31 |  179.18 |  188.40 |  197.19 |  207.18 |  217.49 |
| Custom adjusted profit                  |   58.90 |   97.35 |  107.91 |  111.78 |  115.44 |  120.36 |  125.00 |
| Scale-out adjusted profit               |    4.55 |    6.50 |    8.45 |   10.40 |   11.70 |   13.00 |   14.30 |
| Scale-up adjusted profit                |    0.60 |    2.40 |    4.20 |    6.60 |    7.80 |    8.40 |    9.60 |
| Across and connectivity adjusted profit |   11.88 |   19.44 |   18.90 |   17.82 |   18.36 |   19.44 |   20.52 |
| Other chips adjusted profit             |    8.67 |    9.18 |    9.69 |   10.20 |   10.71 |   11.22 |   11.73 |
| Software adjusted profit                |   26.86 |   28.44 |   30.02 |   31.60 |   33.18 |   34.76 |   36.34 |
| Acquisition amortization                |    6.98 |    5.83 |    4.69 |    3.49 |    2.48 |    0.65 |    0.33 |
| SBC                                     |   10.00 |   12.00 |   14.00 |   16.00 |   18.00 |   20.00 |   22.00 |
| GAAP EBIT                               |   94.08 |  145.07 |  160.08 |  168.51 |  176.31 |  186.13 |  194.76 |
| GAAP operating margin (%)               |   53.45 |   53.93 |   52.83 |   51.53 |   50.38 |   50.03 |   49.31 |
| Interest                                |    2.65 |    2.55 |    2.37 |    2.16 |    1.85 |    1.71 |    1.71 |
| Tax rate (%)                            |   16.00 |   16.00 |   17.00 |   17.00 |   19.00 |   19.00 |   19.00 |
| GAAP net income                         |   76.80 |  119.72 |  130.90 |  138.07 |  141.32 |  149.38 |  156.37 |
| Diluted shares (M)                      | 4910.00 | 4925.00 | 4920.00 | 4895.00 | 4850.00 | 4800.00 | 4750.00 |
| GAAP EPS                                |   15.64 |   24.31 |   26.61 |   28.21 |   29.14 |   31.12 |   32.92 |
| Adjusted proxy on GAAP shares           |   18.62 |   27.42 |   29.83 |   31.58 |   32.62 |   34.67 |   36.80 |
| Normalized EPS                          |   16.84 |   25.30 |   27.40 |   28.80 |   29.55 |   31.23 |   32.98 |
| Working capital and other use           |   23.00 |   29.00 |   10.00 |    9.00 |   10.00 |   10.00 |   11.00 |
| Operating cash flow                     |   73.86 |  112.68 |  144.27 |  153.51 |  157.29 |  166.08 |  174.30 |
| CapEx                                   |    5.60 |    7.50 |    8.50 |    9.00 |   10.00 |   11.00 |   12.00 |
| FCF                                     |   68.26 |  105.18 |  135.77 |  144.51 |  147.29 |  155.08 |  162.30 |
| FCF per share                           |   13.90 |   21.36 |   27.60 |   29.52 |   30.37 |   32.31 |   34.17 |
| FCF less SBC per share                  |   11.87 |   18.92 |   24.75 |   26.25 |   26.66 |   28.14 |   29.54 |
| Principal paid                          |    0.00 |    5.13 |    2.40 |    6.41 |    6.86 |    0.00 |    0.00 |
| Closing principal                       |   58.83 |   53.70 |   51.29 |   44.89 |   38.03 |   38.03 |   38.03 |
| Dividends                               |   14.00 |   16.00 |   19.00 |   22.00 |   25.00 |   28.00 |   31.00 |
| Total buybacks incl. withholding        |   18.00 |   35.00 |   50.00 |   65.00 |   80.00 |   90.00 |   95.00 |
| Closing cash                            |   64.89 |  113.94 |  178.30 |  229.41 |  264.84 |  301.92 |  338.22 |

Fiscal years end on the Sunday nearest October 31. FY2030 includes 53 weeks. All splits within semiconductors are estimates. See the [10-K](https://www.sec.gov/Archives/edgar/data/1730168/000173016826000094/avgo-20261101.htm), Notes 7, 10, 11, 13 and 14.

- FY2027 AI needs quarterly sales of 26, 29, 33 and 37 versus Q4’s 22.3. Only about 65.1 of 186 RPO converts within twelve months across the company. The remaining 111 of total sales needs other orders or short contracts. Never add RPO to guidance. Eight recent revenue beats support execution over one quarter only.
- The [September call](https://www.roic.ai/quote/AVGO/transcripts/2026-year/3-quarter) identified supply for 230 of FY2028 AI sales, comparable networking and XPU growth and an ambition above $30 EPS. The [December call](https://stockanalysis.com/stocks/avgo/transcripts/742996-q4-2026/) raised FY2027 AI to 125 and retained the prior direction. Tan declined to update the FY2028 figure in Q&A. Neither 250 from doubling the new base nor a numerical FY2029 target follows from that exchange.
- At the September estimate of $20–30bn content per GW, 230 implies 7.7–11.5 equivalent GW if applied to the entire mix. This is a rough capacity check. Anthropic’s prospective 10 incremental GW alone illustrates why adding customer power roadmaps as annual shipments would overstate sales. Four customers and at least five high-volume designs leave meaningful timing risk. The December call already assumed about 60% of 40 prospective sites deploy. Do not discount the entire outlook again for the other sites. Model one further quarter of acceptance slippage on a 60 annual program including connectivity, about a quarter of the book. That takes 230 to 215. Two such slips give 200. The previous 171 required nearly a full year lost on that program despite management’s supply and site-readiness statements. Neither orders nor acceptance dates are guaranteed.
- Allocate FY2028 custom sales of 165 across five illustrative programs at 46/39/32/28/20. The largest two represent 52%. The 49% distributor and 68% receivables exposures do not identify end users. FY2029 includes the 15 timing recovery in aggregate AI sales, with only 16 additional organic AI growth on top of 230. FY2031 custom of 222 implies 10.4% compound growth from FY2028 as dual sourcing and internal development limit capture. Losing 30% of half the book costs 33.3 sales and $2.89 normalized EPS at 52% contribution.
- The EPS ambition has no explicit long-term GAAP bridge. Test it as an adjusted sensitivity. At 230 AI plus 18 legacy and 36 software, interest 2.55, tax 16% and 4.93bn shares, $30 needs 62.9% operating margin. At 215 AI it needs 66.4%. At 60.7% and 269 revenue the adjusted proxy is $27.42 on 4.925bn shares. Deduct 12 SBC and 0.4 restructuring after tax to reach $25.30 normalized, then 5.835 amortization after tax to reach $24.31 GAAP. Under the same costs $30 adjusted corresponds to roughly $27.89 normalized. Do not put forward earnings at time zero.
- Other silicon starts near 4.1 quarterly and grows about 5% on storage recovery. FY2032–33 extend the operating check. Assume refinancing at par after FY2031, with $38.033bn still outstanding at 4.5%. The remaining 0.983 amortization is allocated over two years as an estimate.
- Software starts near 8.6 quarterly. A 96% retained revenue base times 1.10 for pricing and expansion gives 5.6% annual growth. VCF migration costs help renewals, while bundling can drive smaller estates away. Double-digit ARR growth does not validate cash receipts. Upfront license sales rose from 7.8 to 10.8 as contract assets rose 4.3 and liabilities fell 0.9. At 90% retention and unchanged expansion, FY2031 software falls to about 33.
- Adjusted operating contributions assume 62/59/56.5/54/52/51/50% on custom as pass-through content rises, 65/60/54% on scale-out, scale-up and connectivity, 51% on legacy and 79% on software versus 81.3% reported segment profitability. Subtract amortization, SBC including new grants, and 0.4 annual restructuring. FY2027 implies 63.3% adjusted margin versus Q1 guidance of 66%. Holding 66% through FY2031 adds $5.65 normalized EPS. Tax rises as Singapore incentives expire. Adjusted EPS proxies hold GAAP shares constant within each year for comparability.
- OCF adds amortization, SBC and depreciation at 55% of CapEx to net income, less the indicated cash use. FY2027 CapEx assumes four quarters at the Q1 outlook of 1.4. FY2028 adjusted costs of 105.69 less illustrative operating expenses of 18 imply 87.69 cost of sales. Against 96.50 binding purchases, allow 9 of inventory build plus 20 of receivables and other uses (about 22% of incremental sales). Purchase timing and contract coverage differ from recognized costs. Supply secured supports deliveries but is not guaranteed demand. Expense components once. FY2028 FCF is 105.18, or 93.18 after SBC. A further 15 of delayed collections lowers both dollar figures by 15 without changing EPS. FY2029 onward assumes positive working capital uses without a forced inventory release.
- Interest is already in OCF. Retire scheduled principal without refinancing. Cash starts at 28.624 and funds payouts after CapEx, without another acquisition or guarantee draw. Only 20 of repurchases authorized through December 2027. At illustrative prices of 400/450/500/550/600 the budgets retire 45/78/100/118/133 million shares. Implied annual diluted issuance and timing offsets are about 72/93/95/93/88 million. The projected counts already include dilution. Halving buying without changing grants adds roughly 237M shares by exit. No separate cash premium in the multiple.
- The 43 and 29 guarantee caps exceed actual exposure at year-end (zero and 1.5, respectively, with immaterial measured exposure on the latter). The separate 1.5 SPE facility and 5.5 swap cap add contingent exposure. Swap fair value was immaterial. Both the 15.7 loan and 42 convertible facility were undrawn. The 42 convertible backstop overlaps lease exposure. A 15.7 secured draw plus a 10 loss uses 25.7 cash, nearly FY2026 liquidity. Loans tie up cash before any impairment. Avoid treating all caps as debt.

#### Ethernet capture across system vendors

[Celestica Investor Day](https://celestica.gcs-web.com/static-files/eae1cdfa-c5fe-40df-84d4-fa8f145491aa#page=32), slides 27 and 32–36, shows annual Ethernet systems, front-end/out/up 23/20/1 in 2026 and 34/84/55 in 2030. Keep front-end in other silicon. [Dell’Oro’s broader forecast](https://www.delloro.com/newsroom/ai-back-end-switch-sales-to-approach-1-trillion-over-the-next-five-years/) approaches a trillion cumulatively across back-end fabrics including proprietary technologies and inter-site links. Its scale-up share can exceed half while Ethernet alone is 55/139. Do not add the two forecasts. Map calendar demand to the nearby October fiscal year without a supplier lead premium. A one-year delay moves FY2031 switch sales from 31 to 27.

| Annual estimates                               | 2027 | 2028 | 2029 | 2030 | 2031 | 2032 | 2033 |
| ---------------------------------------------- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Scale-out systems                              |   35 |   50 |   67 |   84 |   96 |  107 |  118 |
| Scale-up systems                               |    5 |   20 |   35 |   55 |   65 |   72 |   80 |
| Out ASIC content per system, USD thousands     |   10 |   11 |   12 |   13 |   14 |   15 |   16 |
| Up ASICs per dual tray, USD thousands combined |   14 |   15 |   16 |   16 |   17 |   18 |   19 |

These are equivalent boxes, not price disclosures. Assume processing silicon is 25% of scale-out price and 32% of scale-up. Thus 2030 requires 1.62M equivalent $52k switches and 1.10M $50k trays. At 85% merchant penetration and 90% share of merchant out, capture 16.1. At 80% and 78% respectively in up, capture 11.0. Round to the operating path. Annual implied combined shares are out 80/80/78/76/75/75/75% and up 63/63/63/63/63/61/63%. These are demanding assumptions. At 60% combined out and 45% up, FY2031 switch revenue falls to 23.8. If throughput doubles from 102.4 to 204.8 Tb/s as out content rises from 10 to 13, price per bit falls 35%.

[ANET #954](https://github.com/ryusoh/fund/pull/954) assumes 12% out and 7% up by 2030. [CLS #952](https://github.com/ryusoh/fund/pull/952) implies 18.595/5.505 in sales. Together that is 28.675/9.355, leaving 55.325/45.645 for others if comparable and disjoint. Embedded Broadcom economics at average penetration are about 5.5/1.9 inside those two vendors, leaving 10.5/9.1 via others. If an ODM builds a branded box, eliminate its overlapping sale before addition. CLS slide 27 includes 1.2 optical and other within 11.8. Slide 36’s 31% revenue and 44% ports cover 800G+ only. The CLS 65k rack model at six trays, 97% acceptance and 90% recognition yields 340k eligible trays, about 31% of the modeled worldwide equivalent volume. Its allocation cannot be applied worldwide.

[DS6010](https://cls.celestica.com/hardware-platforms/ds6010/) and slide 33 demonstrate two [Tomahawk 6](https://www.broadcom.com/company/news/product-releases/63146) devices supporting 72 GPUs at rack level via UALink over Ethernet. [Tomahawk Ultra](https://docs.broadcom.com/doc/78920-PB) targets low latency at 51.2 Tb/s. TH7 at 200T is a roadmap assumption from the call. [Marvell’s December pivot](https://www.sdxcentral.com/news/marvell-ditches-ualink-switches-to-double-down-on-ethernet/) reduces dedicated switch fragmentation while bringing another Ethernet competitor. Ethernet carriage can support multiple transaction protocols. Common framing alone does not establish ESUN interoperability, ordering, flow control or collectives. [Arista SU-144](https://blogs.arista.com/blog/next-gen-scale-up-networking-for-ai-fabrics) and [Maia co-design and Raptor’s 128-XPU plan](https://solutions.arista.com/rack-scale-architectures-for-scale-up-and-scale-out-ai-fabrics-quotes) establish paths to qualification only. [NVLink Fusion](https://nvidianews.nvidia.com/news/nvidia-nvlink-fusion-semi-custom-ai-infrastructure-partner-ecosystem) can retain custom accelerators outside Ethernet scale-up. Spectrum-X, [Silicon One](https://newsroom.cisco.com/c/r/newsroom/en/us/a/y2026/m02/cisco-announces-new-silicon-one-g300.html) and customer designs can displace the ASIC even when Ethernet wins.

[OpenAI MRC](https://cdn.openai.com/pdf/resilient-ai-supercomputer-networking-using-mrc-and-srv6.pdf#page=2) documents SRv6 in EOS on TH5. Endpoint path choice reduces dependence on proprietary adaptive routing. It expands interchangeable supplier options while weakening the premium for the switch itself. Buffering, telemetry, radix and time to qualification still matter. Count Jericho inter-site routing once, outside the out estimate. Embedded inter-site sales would require a matching deduction.

[Alphabet](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) describes external TPU systems with networking. [Broadcom](https://investors.broadcom.com/static-files/c906d370-921b-4bc2-bb7b-57877dfcf1ae#page=2) covers future TPU development and rack components through up to 2031. [Anthropic](https://www.anthropic.com/news/google-broadcom-partnership-compute) expects capacity starting in 2027. The roughly 3.5 GW arrangement is part of this build, with no separate revenue increment. No confirmed universal 7060XE bundle, Broadcom-only network or supplier allocation. Custom includes non-network rack pass-through. Carve any separately modeled switch and optical value out of rack billings.

#### Connectivity economics

Q4’s approximately 75% XPU mix leaves 5.58 quarterly for all AI networking. The FY2027 residual of 30 after 95 custom implies 24% of AI sales. After 8 of switching, 22 must come from other connections. Model inter-site routing and endpoint controllers at 7/16/16/15/16/17/18, leaving optics and discrete PHY at 15/20/19/18/18/19/20. FY2028 networking of 50 grows 67% versus 74% custom. Holding FY2027 mix exactly gives 51.6. The principal uncertainty is the increase from 7 to 16 in non-optical connectivity, including PCIe scale-in. It requires roughly 40M equivalent controllers at $400 each, an assumption without unit disclosure. Holding that pool at 9 cuts normalized EPS by $0.64. A demanding FY2031 check is 200M eligible optical ends × 50% capture × $180 component content. As a physical check, 96bn at 56k per box and 64 ports gives 110M switch ports. Two ends per port would yield 220M only if every link were optical and single-ended at a switch. Inter-switch links consume two ports, so 200M needs additional inter-site or higher-radix connectivity. At 35% and $140 this drops to 9.8. Volumes, content and channel splits are unverified. The residual is a material risk even in Base.

[XPO](https://www.arista.com/en/company/news/press-release/23697-pr-20260311) extends pluggable density. Near-package optics shorten electrical paths. [Co-packaging](https://docs.broadcom.com/doc/BCM78919-PB) may exchange standalone [DSP](https://www.broadcom.com/company/news/apj/product-releases/64016) and retimer revenue for optical engines, with [Marvell](https://www.marvell.com/company/newsroom/marvell-unveils-industrys-first-3nm-1-6tbps-pam4-interconnect-platform.html) competing on pluggables. Embedded SerDes stays in ASIC content. Only incremental optical engine value counts outside it. CLS expects late 2027 production on a 1.6T award and broader adoption at 3.2T, without identifying chip supplier. Assume co-packaging displaces 20% of a 20 optical pool and recaptures half, yielding 18 by FY2031. Copper trays receive no optical attach.

The two-year Base ramp fits FY2028 normalized EPS. Smoothing gives $16.17 for FY2027 versus $16.84 modeled. Bull assumes $31 normalized in FY2028, requiring sales of about 305 at 64.5% adjusted operating margin with Base costs. The existing Bear retains the one-year ramp and execution failure. Exit multiples assume 90% cash conversion with ten further years of 14%, 10% or 5% per-share growth before 3% perpetual growth, discounted at 10.5%. This yields 27.6×, 20.6× and 14.3×. Using the explicit FY2032–33 levels then 10% for eight years reduces Base to 19.02×, within half a turn of the retained 19.5×. That reacceleration needs continued software retention and an additional product cycle. The immediate steady-state DCF tests a shorter moat.

These are judgmental probabilities with no resolved manual sample. One material disruption in four paths reflects dependence on a few programs through one procurement peak. Assign roughly one in four remaining paths to superior pricing or network share and the rest to ordinary execution. No evidence supports precise odds or a change in the independent thesis-intact assessment.

### 4.2 Bull Case – Custom XPU & Ethernet Franchise Scale

- `prob`: 0.2
- `growth.epsCagr`: 0.116804
- `valuation.exitPe`: 27.0
- First two years grow at 73.23% compounded, then the fade applies for three years.

Multiple hyperscalers renew at premium content or higher network attach offsets concessions. FY2031 custom/network/other/software sales of 270/100/23/48 billion at 47.00% normalized net margin on 4800M shares imply $43.18 EPS.

### 4.3 Base Case – Backlog Ramp Then Hardware-Mix Normalization

- `prob`: 0.55
- `growth.epsCagr`: 0.053079
- `valuation.exitPe`: 19.5
- First two years grow at 56.51% compounded, then the fade applies for three years.

Custom volume grows as rack content compresses mix. Software renewals slow and cash conversion improves. FY2031 custom/network/other/software sales of 222/65/21/42 billion at 40.95% normalized net margin on 4850M shares imply $29.55 EPS.

### 4.4 Bear Case – AI Digestion, Margin Compression & Credit Friction

- `prob`: 0.25
- `growth.epsCagr`: -0.067439
- `valuation.exitPe`: 14.0
- Year one grows 35.53%, then the fade rate applies for four years.

A lost socket or financing interruption leaves excess commitments and flat software. FY2031 custom/network/other/software sales of 85/30/18/30 billion at 33.00% normalized net margin on 5080M shares imply $10.59 EPS.

#### 4.4.5 Tail risks beyond modeled Bear

- Severe frontier-lab insolvency forcing full RVG/convertible-note payouts, Taiwan/TSMC military or blockade shock, sweeping U.S. export bans, or sudden unplanned CEO departure during crisis. These extreme tails are excluded from Bear parameters to avoid tail triple-counting.

---

## 5. Quantitative Summary & Model Check

Pipeline-owned outputs computed by `scripts/analysis/sync_configs.py --ticker AVGO` and the frontend decision engine — see `data/analysis/AVGO.json`:

- Expected annualized return (CAGR): `derived.expectedCagr`
- Expected exit multiple: `derived.expectedMultiple`
- Fair value range today: `derived.fairValueRange`; dated `V_buy` / `V_fair` snapshots live strictly in §8.2 and `decision_journal`
- Kelly outputs: `derived.kelly.fullKelly` and `derived.kelly.scaledKelly`

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5% (`SP500`)
- Target (hurdle) CAGR: 12.0%
- Commentary:
    - Post-sync results are logged exclusively in §8.2 and `decision_journal`. Even when standalone expected CAGR clears the hurdle, `ai_capex` cluster concentration (already near the 60% warning cap) and AVGO's off-balance-sheet credit backstops govern portfolio entry decisions.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 0% (`WATCH` — zero shares)
    - Max allowed (constraints): 5% (`position.constraints.maxWeight = 0.05`, `probation_watchlist` tier per `data/analysis/risk_policy.json` `positionCaps`)
    - Model-justified max (scaled Kelly): see `data/analysis/AVGO.json` `derived.kelly.scaledKelly`
- Entry / add rules:
    - Treat any future initiation strictly as a **replacement trade** inside the `ai_capex` cluster (trimming `ANET` [0.81 60d corr] or `NVDA`) rather than additive beta — existing `ai_capex` weight is already near the 60% warning threshold. Require clean Q1 FY2027 execution, visibility into FY2028 purchase-commitment coverage, and price offering a margin of safety against RVG/credit risk.
- Trim / exit rules:
    - Any future holding would be reassessed immediately on a Gate 1 break, RVG/convertible-note draw, Non-GAAP GM <66%, major Google XPU socket loss, binding EU VMware remedies, or expected CAGR below the 6.5% benchmark.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Mega-cap Nasdaq common stock with massive daily institutional volume; capacity is unrestricted at portfolio size.
- Execution notes:
    - Not applicable while `WATCH` at zero shares. Use limit orders rather than chasing post-earnings or AI-headline gaps.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - Quarterly AI semiconductor revenue, custom-XPU customer count and ramp status, `Tomahawk 6` / `Jericho 4` / Scale-Up Ethernet adoption, distributor/AR concentration %, and organic Infrastructure Software ARR/deferred revenue.
- Financials:
    - GAAP vs. Non-GAAP gross and operating margins, Semiconductor segment GM, OCF/CapEx/FCF conversion, AR/inventory/DSO, factoring volume, Note 14 RVG deployments and fair values, delayed-draw loan / convertible-note draws, unconditional purchase commitments, SBC and vested RSU value, Singapore GMT cash taxes, and net share count.
- Qualitative:
    - Google/MediaTek TPU v8/v9 dual-sourcing disclosures, COT trends, Anthropic/OpenAI financing & credit health, EU Case AT.40924 / CISPE Case T-503/25 rulings, and CEO succession updates.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - Q1–Q4 FY2027 AI revenue exceeds outlook with Non-GAAP OPM ≥65%, zero RVG/loan stress, Software sustains ≥10% YoY post-TFC conversion, and FCF margin holds ≥40%.
- Signals toward Bear:
    - Non-GAAP GM breaches <68% (or Semi GM <60%), Software decelerates <5% YoY, RVG/loan accruals or draws appear, purchase-commitment inventory builds sharply, or EU issues formal antitrust remedies.
- Signals we remain in Base:
    - Backlog converts near guide with GM stabilizing in high-60s%, Software slows to mid-single digits cleanly, and counterparty credit remains intact.

---

## 8. Evidence Log & Updates

Machine-readable confirmed records live in `data/analysis/AVGO.evidence.jsonl`; dated research dossiers live under `docs/research/tickers/`.

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/AVGO.evidence.jsonl`
- Initial deep-research dossier: `docs/research/tickers/avgo-initial-thesis.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-25 – FY2028 guidance correction

The earlier networking review omitted September’s supply-backed outlook. This revision preserves the original registration. At $399.58, FY2028 AI sales rise from 171 to 215 and adjusted EPS proxy from $21.96 to $27.42. Sales of 269 are 4% below the 280.28 analyst observation. The unbridged 30.81 vendor EPS remains excluded, as does the automated mixed-basis forward growth ratio. The reported 56% vendor growth rate cannot be compared directly with the normalized checkpoint. The historical GAAP P/E band still embeds acquisition accounting. The H-model range of 9.9–16.5× uses trailing 73% cash conversion versus 90% modeled at maturity. At 16.5× Base the blended fair value falls to $407.73, CAGR to 6.93% and Kelly to zero. Retaining 19.5× depends on the post-2033 reacceleration in §4.

FY2031 normalized EPS rises from $25.52 to $29.55. At unchanged probability weights and exits, fair value rises from $411.91 to $444.66, hurdle value from $320.23 to $345.69, expected CAGR from 7.15% to 8.80%, full Kelly from zero to 4.32% and scaled Kelly from zero to 1.51%. WATCH at zero shares. The same-day historical band retains the first snapshot by design.

The revised 10.5%/3% DCF rises from $295.62 to $341.92 or $300.59 after SBC. FCF/share compounds at 26.8% versus 32.6% required. Public FY2028 FCF of 135.32 requires 30.14 more cash, including roughly 5.4 from higher sales at the public margin. Collection speed, pass-through and capacity spending explain why the full public conversion assumption remains outside Base. Recheck on Q1 delivery, site acceptance and cash receipts. Reopen if management withdraws its trajectory or annual AI deliveries fall below 200.

#### 2026-12-25 – Networking review

At the Dec 24 $399.58 snapshot the prior draft gives $442.97 fair, $344.38 buy, 8.72% CAGR and 4.36/1.53% full/scaled Kelly. The new path gives $411.91, $320.23, 7.15% and zero for both. The unchanged 5% limit is a ceiling. Retain WATCH. Using 21× alone gives $427.86 and 7.97%. Raising Base networking alone to 70 or 100 at 60% incremental margin gives $420.05 or $444.47 and 7.57% or 8.79%. Reaching 70 with 29 connectivity requires 41/44.8 or 92% combined chip capture. Scale-up adds 13 through FY2031 but only 3 more by FY2033.

A simultaneous shock cuts custom sales 20% from insourcing and margin to 42%, switch demand 20% for delays and relative share 25% for NVIDIA or other losses, connectivity 20% at 50% margin and shares rise to 5.08bn. At blended 59.5% switching margin and unchanged other operations, normalized EPS falls to $17.46. Replacing Base alone gives $346.42 fair and 3.50% CAGR without another probability or multiple cut.

FY0 EPS is now absent. FY2028 vendor 30.81 remains unbridged. Compare the annual normalized 19.84 with the smoothed 18.21 checkpoint only on the same basis. Ignore the generated forward ratio, which mixes accounting bases and is not annualized. Against the sales observations in the previous entry FY2027/28 are 1.7/19.7% lower. FY2028 requires 185.28 custom at unchanged other sales versus 130 modeled. At that higher total, 311 by FY2031 needs only 3.5% annual growth. Revisit if programs reach that scale without margin erosion. Public FY2027–30 FCF exceeds this model by 19.40/63.35/62.11/72.74. The missing fifth observation still precludes a comparable public DCF. Historical and extrapolated sales controls give $299.11 and $508.90. The frozen FCF path gives $295.62 at 10.5% and 3% perpetual growth, $343.55/$259.02 at 9.5/11.5%, or $254.29 after SBC at 10.5%. Reverse DCF needs 32.59% versus 23.3% modeled per share. No paired forecast outcomes yet.

#### 2026-12-24 – Fiscal-year and owner earnings rebuild

- December 23 snapshot $397.92. Starting EPS $11.72 → $10.33. Bull/Base/Bear move from 65/50/20% for two years and 18/10/−5% thereafter to 88.8/62.4/35.5% for one year and 22.0/12.8/−5.9% thereafter. Exit P/E changes from 26/20/15 to 27/21/14. Probabilities remain 20/55/25%. Mean wealth multiple 1.859 → 1.5252, CAGR 13.20% → 8.81%, full Kelly 22.48% → 4.69%, 0.35× Kelly 7.87% → 1.64%. Buy/fair thresholds $419.74/$539.91 → $344.38/$442.97. WATCH with zero shares. The 5% cap is unchanged.
- Supersedes the December 22 EPS comparison. FY0 mean 19.7517 exceeds 11.35–12.38 with zero contributors. FY2028 30.8086 has 49 and lies within 24.71–34.12 but lacks a confirmed bridge. Exclude both, the dependent growth rate and the vendor forward ratio. FY2027/28 revenue 179.12/280.28 (38/48 contributors) reconciles to reported growth. Base is 1.2/17.9% lower. FY2028 requires 226.28 AI at unchanged non-AI sales, or five 36.06 programs at unchanged networking. If durable, $321bn by FY2031 implies just 4.6% growth from that higher level and merits upward review. [Reuters](https://www.reuters.com/business/broadcom-forecasts-first-quarter-revenue-above-estimates-ai-demand-2026-12-09/) corroborates the $125bn AI outlook against our independently modeled 126.
- Frozen annual FCF was 68.46/92.97/113.37/127.98/136.00. Rephasing $16bn through inventory reduces the DCF from $313.46 to $313.11 at 10.5% required return and 3% perpetual growth. Treating SBC as a cash replacement cost gives $271.77. At 9.5/11.5% required the standard values are $363.95/$274.28. These full-period proxies assume flat borrowing and no separate cash add-back. Actual principal repayment uses $20.8bn. Reverse DCF requires 32.47% annual FCF/share growth versus 24.77% modeled. Reaching the 12% scenario hurdle at spot requires about 27.1× Base exit or 20.2% fade, one variable at a time.
- [Public fiscal table](https://www.finanzen.net/schaetzungen/broadcom), observed December 24, shows FY2027–30 FCF 85.37/135.32/177.76/201.91, respectively 16.91/58.35/56.39/65.93 above the revised model. FY2028 sales explain 25.87 of the gap at the public 47.6% cash margin, conversion the remaining 32.48. FY2031 sales of 501.21 require 438.21 AI holding other sales fixed, versus 258 modeled. FY2031 OCF of 261.08 lacks matching FCF. Contributor counts and forecast vintage are unverified. No five-year public DCF or validated consensus DCF. The $508.90 sales extrapolation assumes 45.5% historical conversion and growth beyond two visible years. The history-only control gives $299.11. Neither determines the position.

#### 2026-12-22 – Initial Watchlist Onboarding (`/watchlist-add AVGO`)

- What happened:
    - Completed Stage 0 business gate, 4-subagent read-only deep research (FY2026 10-K 4-point footnote audit, Q4 FY2026 8-K/Ex. 99.1, Q3 10-Q, 2025–2026 material 8-Ks, peer comparison vs. `NVDA`/`MRVL`/`ANET`, 2025–2026 price-shock reaction function, and adversarial red team), and independent fresh-context Confirm Pass (`15/15` atomic SEC claims verified `>= 60%` confidence via `filings_adapter verify`).
    - Quarantined non-SEC earnings-call recap figures (`US$125bn` FY2027 AI guide, ~75/25 XPU/networking mix, ~71% Q1 GM guide, >90% VCF conversion) and press rumors (Kuo TPU 8i, FT OpenAI backstop) as `UNVERIFIED`.
    - Dated market snapshot (`marketDataUpdatedAt = 2026-12-22T01:36:22Z`, `nextEarningsDate = 2027-03-03`): price **`US$399.79`**, vendor GAAP EPS `US$9.36` (P/E 42.71×), Yahoo `forwardEps` `US$30.69` (rolled to FY2028 consensus, 13.03×), market cap `US$1,912.6bn`, EV `US$1,941.4bn`, `dividendYield = 0.74` (percent), trailing 252d vol `49.68%`. Static secondary cross-checks: `EV/EBITDA` 30.39×, `EV/FY26 FCF` 42.9×, `EV/(FCF − GAAP SBC)` 52.5×, `EV/(FCF − vested RSU MV)` 96.8×. Insider telemetry: 90d `0B/49S` (`-1.40M` sh, 9 Form 144 notices), 365d `1B/103S` (`-2.15M` sh).
    - Actual synced engine outputs at **`US$399.79`** (effective EPS `overrides.eps = 11.72`): **Zone `BUY`**, `expectedMultiple = 1.8503×`, `expectedCagr = 13.10%` (geometric `9.18%`), `V_buy = US$419.74`, `V_fair = US$539.91`, `fullKelly = 22.10%`, `scaledKelly = 11.05%`, recommended weight **`5.0%`** (capped at `maxWeight = 5.0%` `probation_watchlist`), `BRB(30%,5%) = 22.1%`. Belief-gap inversion at `V_buy`: `p_bear* = 30.1%`, `g_base* = 6.7%`, `exitPe* = 18.2×`.
    - Hygiene & calibration triage (`verify_thesis --ticker AVGO --json`: **0 HARD failures**, 1 WARN): `EPS_OVERRIDE_DRIFT` (+25.2% vs. GAAP) is intentional and dated `2026-12-22`; `FWD_EPS_DIVERGENCE` (+161.8%, cf. `V_buy US$1,099.03` / `½K 50.0%`) is rejected because FY2028 substitution double-counts the two-year ramp; `FCF_EPS_DIVERGENCE` (SBC-adjusted FCF/EPS 64.6%) and `HIGH_DILUTION` (`netShareChange3y = +4.56%/yr`, reflecting FY2024 VMware issuance plus recurring SBC) are genuine quality flags reflected in H-model `q_fcf = 65%` and bounded `26×/20×/15×` exit multiples; `STREET_DISPERSION_WIDE` (FY2028 spread 30.5%, `US$24.71–34.12`, n=49); `TERMINAL_PEG_CONSISTENCY` PASS (Base `20.0×`, PEG 1.86 vs. H-model `18.4×` `[13.8×–23.0×]`); `SCENARIO_CONSENSUS_GAP` PASS; `EXIT_PE_ANCHOR_DRIFT` WARN (`Bull 26.0× < curr 34.1× & GAAP P25 65.2×`) is accepted because GAAP history (`median 82.6×`, `P90 158.8×`) is distorted by post-VMware intangible amortization rather than sustainable Non-GAAP terminal multiples; `JOURNAL_ACTION_CONFLICT` is intentional (`WATCH` zero shares plus ~56% existing `ai_capex` cluster weight and 0.81 60d `ANET` correlation).
    - Checkpoint alignment: generated annual checkpoints carry **no level-versus-label lag** — Base `FY2027` `US$17.58` (smooth CAGR interpolation vs. FY2027 consensus `US$19.75`) and `FY2028` `US$26.37` (~14.4% haircut vs. FY2028 consensus `US$30.81`); Bull `FY2027` `US$19.34` and `FY2028` `US$31.91`.
- Impact on scenarios:
    - Initialized Bull 0.20 (65% near-term / 18% fade / 26×), Base 0.55 (50% near-term / 10% fade / 20×), Bear 0.25 (20% near-term / −5% fade / 15×), with `overrides.eps = 11.72` (FY2026 Non-GAAP EPS) and `thesis_intact_probability = 0.78` (independently of legacy `probability = 0.65` and `confidence = 0.70`).
- Action:
    - `WATCH` (0 shares); next review `2027-03-15` following anticipated Q1 FY2027 results (`nextEarningsDate` ~`2027-03-03`).
- TODO:
    - Run Blind Checker pass and record verdict; review Q1 FY2027 release, GM trajectory, Software post-TFC growth, Note 14 RVG/loan disclosures, and EU Case AT.40924 before any initiation consideration.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - Counterparty credit quality, collateral recovery rates, and loss-given-default waterfalls across the `US$72bn` RVGs, `US$15.7bn` customer loan, and `US$42bn` convertible-note backstop.
    - Take-or-pay backing behind FY2028's `US$96.5bn` unconditional purchase commitments.
    - True organic Infrastructure Software ARR growth post-TFC conversion and EU Case AT.40924 / CISPE Case T-503/25 outcomes.
    - Google TPU v8/v9 dual-sourcing (MediaTek) and COT margin pressure.
    - Normalized FY2027–FY2028 FCF conversion after working-capital absorption, rising CapEx, Q2 FY2027 RSU grant reset, and Singapore global minimum tax cash payments.
    - Track actual deliveries against the corroborated FY2027 AI outlook. Direct confirmation of the mix and Q1 gross margin remains open.
- Planned research:
    - Review Q1 FY2027 Form 8-K Ex. 99.1 and Form 10-Q (~March 2027), tracking AI revenue, Non-GAAP/Semi gross margins, Software YoY growth, Note 14 RVG/loan updates, AR/inventory, and EU antitrust developments.
    - Re-evaluate `ai_capex` cluster trade-offs before any future initiation request.
