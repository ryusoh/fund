# Broadcom Inc. (`AVGO`) — Initial Watchlist Research Dossier

- **Date:** 2026-12-22
- **Security:** Broadcom Inc. (`NASDAQ: AVGO`, CIK `0001730168`, USD common equity)
- **Fiscal Year:** 52-week FY2026 ended November 1, 2026 (FY2025 ended November 2, 2025; FY2024 was 53 weeks)
- **Action Scope:** Zero-share `/watchlist-add AVGO` (`WATCH`, `position.shares = 0`, `maxWeight = 0.05` `probation_watchlist`)
- **Verification Basis:** Stage 0 business gate + 4-subagent read-only deep research (Filings & Footnote Audit, Internal State & Quantitative Context, Primary Web/Peers/Price Shocks, Adversarial Red Team) + independent fresh-context Confirm Pass (`15/15` SEC claims verified at `>= 60%` confidence via `filings_adapter verify` [S1, S2] plus 7 external/8-K primary records verified).

> **Quarantine Notice (`UNVERIFIED`):** Broadcom does not furnish SEC-filed earnings-call transcripts; its official replay sits behind the IR portal. Commentary sourced solely from third-party earnings-call recaps or press reports (including FY2027 full-year AI semiconductor guidance of US\$125B, Q4 XPU vs. AI networking mix, Q1 FY2027 Non-GAAP gross margin guidance of ~71%, >90% VCF enterprise conversion, 4/5 XPU customer counts, Ming-Chi Kuo's Nov 2026 Google TPU 8i rumor, and the Dec 2026 FT OpenAI backstop report) is strictly quarantined as `UNVERIFIED` in §10 and excluded from `valuation/evidence/AVGO.jsonl` and thesis facts.

---

## 1. Executive Summary

Broadcom Inc. is a premier dual-engine infrastructure franchise combining dominant custom AI accelerator (XPU) and merchant Ethernet switching silicon (`US$74.90B` FY2026 Semiconductor Solutions revenue, +103.2% YoY) with a high-margin enterprise infrastructure software business anchored by VMware Cloud Foundation (`US$31.63B` FY2026, +17.0% YoY) [S1]. In FY2026, consolidated revenue rose 66.7% YoY to `US$106.53B`, GAAP operating income more than doubled (+114.8%) to `US$54.74B`, Non-GAAP diluted EPS rose 71.8% to `US$11.72`, and free cash flow reached `US$45.28B` (42.5% FCF margin; `US$36.95B` or 34.7% ex-SBC) [S1, S2].

**Core Bull/Bear Tension:** At the dated 2026-12-21/22 market snapshot (`US$399.79`, `US$1,912.6B` market cap, `US$1,941.4B` EV), Broadcom trades at 42.9× FY2026 GAAP EPS, 34.1× FY2026 Non-GAAP EPS, 42.9× trailing EV/FCF, and 52.5× EV/(FCF − SBC), compressing to 20.2× FY2027 consensus (`US$19.75`) and 13.0× FY2028 consensus (`US$30.81`). The FY2026 10-K reveals four structural risks that sharply temper any "asset-light software compounder" framing:

1. **Massive off-balance-sheet AI-rack vendor financing:** Broadcom committed to `US$72.0B` in capped residual value guarantees (`US$43.0B` Oct 2026 unconsolidated SPE + `US$29.0B` June 2026 leasing entity), `US$5.5B` SPE swap credit-default guarantees, a `US$1.5B` SPE loan facility, a `US$15.7B` delayed-draw secured customer term loan, and up to `US$42.0B` in lessee convertible promissory notes solely to fund lease payments — sitting atop negative tangible equity (`-US$10.04B`) [S1, S3, S10, S11].
2. **Unconditional supply-commitment cliff:** Enforceable purchase commitments jumped 988× YoY from `US$132M` to `US$130.47B`, with **`US$96.50B` maturing in FY2028 alone** (matched economically against `US$186.0B` RPO, but creating severe cyclical inventory/deleverage risk if frontier-lab demand slips) [S1].
3. **Extreme concentration & gross margin compression:** One semiconductor distributor accounted for **49%** of FY2026 revenue (up from 32% FY2025) and one customer accounted for **68%** of net trade AR (`US$19.91B`, +178.7% YoY, even after `US$6.04B` non-recourse factoring). Non-GAAP gross margin fell 366 bps YoY in FY2026 (78.65% → 74.99%) and 535 bps YoY in Q4 FY2026 (77.93% → 72.58%) [S1, S2].
4. **Software accounting pull-forward & antitrust pressure:** In Q3 FY2026 (ended August 2, 2026), Broadcom removed termination-for-convenience (TFC) provisions from the majority of new software contracts, pulling forward upfront license revenue (+38.5% YoY to `US$10.80B`) and boosting Contract Assets (+48.2% to `US$13.22B`) while Contract Liabilities fell 7.1% to `US$12.09B`. Meanwhile, EU antitrust investigation Case AT.40924 (`Case T-280/26 R`) and CISPE's `Case T-503/25` challenge remain active [S1, S16, S17, S18].

**Conclusion:** Onboard `AVGO` as a zero-share **`WATCH`** position using a 2-stage Fermat–Pascal model anchored to sourced FY2026 Non-GAAP EPS (`US$11.72`), NOT Yahoo's rolled-over FY2028 `forwardEps` (`US$30.69`). Note the severe portfolio overlap: existing holdings (`ANET`, `GOOG`, `NVDA`) already occupy **55.8%–56.1%** of portfolio NAV inside the `ai_capex` cluster (vs. 60.0% warn cap), and AVGO's 60-day return correlation with `ANET` is **0.81**. Any future entry requires replacement-trade discipline or a deeper margin of safety.

---

## 2. Stage 0: Business-Only Fast-Kill Gate

- **Prior rejections (`passed_tickers`):** `0` active entries for `AVGO`.
- **Item 1 comprehension (FY2026 10-K) [S1]:** Broadcom operates two clean, understandable reportable segments:
    - **Semiconductor Solutions:** Custom AI accelerators/XPUs and XPU-based racks/systems; merchant Ethernet switching & routing silicon (`Tomahawk`, `Jericho`); Ethernet NICs, PHYs, and fiber-optic components (including internal III-V/InP lasers); wireless FBAR RF filters; PCIe switches, RAID/HBA, Fibre Channel, HDD/SSD controllers, and broadband access. Majority of leading-edge CMOS wafers are outsourced to TSMC, with assembly/test at TSMC, ASE, Foxconn, Amkor, and SPIL; proprietary III-V/FBAR wafer fabs operate internally in the U.S. and Singapore.
    - **Infrastructure Software:** VMware Cloud Foundation (`VCF`), private-cloud/Telco/Live Recovery/Tanzu/Avi/vDefend platforms, mainframe software, Symantec cybersecurity, enterprise devops/database software, and Fibre Channel networking software.
- **Gate verdict:** **PASS** — inside circle of competence, durable IP/switching-cost moats, cash-generative unit economics, zero structural fast-kill triggers.

---

## 3. Business & Financial Baseline (FY2024–FY2026, Q4 FY2026, Q1 FY2027 Guide)

![Broadcom FY2024-FY2026 segment revenue and FY2027-FY2031 obligations](visuals/avgo-revenue-obligations.png)

_Fig. 1. Broadcom financial baseline and fixed obligations from the FY2026 Form 10-K (Notes 10, 13, and 14) [S1]. (a) Segment revenue composition (`*`FY2024 was 53 weeks). (b) FY2027–FY2031 unconditional purchase commitments vs. principal debt maturities; excludes thereafter amounts (USD 0.3B commitments, USD 38.0B debt)._

All dollars and shares in millions except per-share data. FY2024 was a 53-week fiscal year (including VMware from November 22, 2023); FY2025 and FY2026 were 52-week years. Note that `Total revenue` is the exact FY2026 10-K line-item label [S1].

### 3.1 Income Statement — GAAP & Non-GAAP

| Metric (`US$M`, except EPS & %)          |   FY2024 (53 wks) |  FY2025 (52 wks) |         FY2026 (52 wks) |   YoY (FY26/25) |               Q4 FY2026 |       YoY (Q4) |
| :--------------------------------------- | ----------------: | ---------------: | ----------------------: | --------------: | ----------------------: | -------------: |
| **Total revenue**                        |            51,574 |           63,887 |             **106,531** |          +66.7% |              **35,442** |         +96.7% |
| — Semiconductor Solutions                |    30,096 (58.4%) |   36,858 (57.7%) |      **74,897 (70.3%)** |         +103.2% |          26,534 (74.9%) |        +139.6% |
| — Infrastructure Software                |    21,478 (41.6%) |   27,029 (42.3%) |      **31,634 (29.7%)** |          +17.0% |           8,908 (25.1%) |         +28.3% |
| _Memo: AI semi rev (Ex. 99.1 / DEF 14A)_ | _~12,200 (impl.)_ |         _20,200_ |   _~58,200 (Q1–Q4 sum)_ |        _~+188%_ |              **22,300** |          +245% |
| _Products / Subscriptions & Services_    |   34,960 / 16,614 |  44,847 / 19,040 |         85,483 / 21,048 | +90.6% / +10.5% |                     n/a |            n/a |
| **GAAP Gross Profit (GM%)**              |   32,509 (63.03%) |  43,294 (67.77%) |     **73,013 (68.54%)** |          +68.6% |         23,985 (67.67%) |         +95.8% |
| **Non-GAAP Gross Profit (GM%)**          |   39,459 (76.51%) |  50,245 (78.65%) |     **79,890 (74.99%)** |          +59.0% |     **25,722 (72.58%)** |         +83.2% |
| **GAAP Operating Income (OPM%)**         |   13,463 (26.10%) |  25,484 (39.89%) |     **54,742 (51.39%)** |         +114.8% |         19,436 (54.84%) |        +158.9% |
| **Non-GAAP Operating Income (OPM%)**     |   30,736 (59.60%) |  41,997 (65.74%) |     **71,400 (67.02%)** |          +70.0% |     **23,551 (66.45%)** |         +97.6% |
| **Adjusted EBITDA** _(retired Q3 FY26)_  |    31,897 (61.8%) |   43,004 (67.3%) | _~72,586 (impl. 68.1%)_ |  _+68.8% impl._ | _~23,814 (impl. 67.2%)_ | _+94.9% impl._ |
| **GAAP Net Income** _(total)_            |             5,895 |           23,126 |              **45,466** |          +96.6% |                  15,719 |         +84.5% |
| **Non-GAAP Net Income**                  |            23,733 |           33,728 |              **57,903** |          +71.7% |                  19,272 |         +98.4% |
| **GAAP Diluted Shares / EPS**            |  4,778 / US\$1.23 | 4,853 / US\$4.77 |    **4,883 / US\$9.31** |          +95.2% |        4,882 / US\$3.22 |         +85.1% |
| **Non-GAAP Diluted Shares / EPS**        |  4,877 / US\$4.87 | 4,943 / US\$6.82 |   **4,941 / US\$11.72** |          +71.8% |    4,932 / **US\$3.91** |        +100.5% |

_Notes:_ FY2024 includes a `-US$273M` (`-US$0.06/sh`) loss from discontinued operations (VMware EUC sold to KKR) [S1]. Beginning in Q3 FY2026 (first release under CFO Amie Thuener, formerly Alphabet's VP/CAO [S6]), Broadcom retired Adjusted EBITDA from earnings releases and guidance in favor of **Non-GAAP Operating Income**. Using the prior historical formula, implied FY2026 Adjusted EBITDA is `US$72,586M` (68.1% margin) [S2].

### 3.2 Cash Flow Statement & Capital Returns

| Metric (`US$M`)                          |                 FY2024 |                    FY2025 |                          FY2026 |                    Q4 FY2026 |
| :--------------------------------------- | ---------------------: | ------------------------: | ------------------------------: | ---------------------------: |
| **Operating Cash Flow (OCF)**            |                 19,962 |                    27,537 |                      **47,239** |                       14,289 |
| **Capital Expenditures (PP&E)**          |                  (548) |                     (623) |                     **(1,958)** |                        (945) |
| **Free Cash Flow (FCF = OCF − CapEx)**   |         19,414 (37.6%) |            26,914 (42.1%) |              **45,281 (42.5%)** |               13,344 (37.7%) |
| **Stock-Based Compensation (CF basis)**  |                  5,741 |                     7,568 |                       **8,328** |                        2,041 |
| **FCF minus SBC**                        |         13,673 (26.5%) |            19,346 (30.3%) |              **36,953 (34.7%)** |               11,303 (31.9%) |
| **Program Share Repurchases**            |                (7,176) |                   (2,450) |                     **(8,450)** |                            0 |
| **Employee Tax-Withholding Repurchases** |                (5,216) |                   (3,860) |                     **(1,843)** |                      (1,843) |
| **Dividends Paid**                       |                (9,814) |                  (11,142) |                    **(12,390)** |                      (3,109) |
| **Net Debt Issuance / (Repayment)**      |                +20,346 |                   (2,812) |                     **(8,306)** |                      (2,252) |
| _Working Capital: AR / Inventory / AP_   | _+2,327 / +150 / +121_ | _(2,717) / (510) / (118)_ | **(12,743) / (3,463) / +4,475** | _(6,199) / (1,210) / +2,162_ |
| _Cash Paid: Interest / Income Taxes_     |          3,250 / 3,155 |             2,672 / 2,589 |                   2,656 / 2,538 |                    668 / 310 |

CapEx more than tripled YoY (`US$623M` → `US$1,958M`; Q4 run rate ~`US$3.8B`), and MD&A guides higher CapEx in FY2027 [S1]. Operating working capital consumed `US$15.2B` in FY2026 (primarily AR `+US$12.7B`, Inventory `+US$3.5B`) even after factoring `US$6.04B` of trade receivables [S1].

### 3.3 Balance Sheet Snapshot (`2026-11-01` vs. `2025-11-02`)

| Line Item (`US$M`)                                                         |                 2026-11-01 |             2025-11-02 |          YoY Change |
| :------------------------------------------------------------------------- | -------------------------: | ---------------------: | ------------------: |
| **Cash and cash equivalents**                                              |                 **28,624** |                 16,178 |    +12,446 (+76.9%) |
| **Trade accounts receivable, net**                                         |                 **19,910** |                  7,145 |   +12,765 (+178.7%) |
| **Inventory** (FG 1,839 / WIP 2,574 / RM 1,320)                            |                  **5,733** |                  2,270 |    +3,463 (+152.6%) |
| **Other current assets** _(incl. 8,374 ST contract assets, 2,538 prepaid)_ |                     12,781 |                  5,980 |    +6,801 (+113.7%) |
| **PP&E, net**                                                              |                      3,908 |                  2,530 |     +1,378 (+54.5%) |
| **Goodwill** _(Semi 26,207; Software 71,788)_                              |                 **97,995** |                 97,801 |        +194 (+0.2%) |
| **Intangible assets, net** _(amortizable 24,457; IPR&D 75)_                |                 **24,532** |                 32,273 |    (7,741) (-24.0%) |
| **Total Assets**                                                           |                    203,203 |                171,092 |    +32,111 (+18.8%) |
| **Short-term debt**                                                        |                      **0** |                  3,152 |     (3,152) (-100%) |
| **Long-term debt (carrying / principal)**                                  |        **57,223 / 58,827** |        61,984 / 67,120 |   (4,761) / (8,293) |
| **Net Debt (carrying / principal)**                                        |        **28,599 / 30,203** |        48,958 / 50,942 | (20,359) / (20,739) |
| **Total Stockholders' Equity** _(Tangible Equity = −10,039)_               |                **112,488** |                 81,292 |    +31,196 (+38.4%) |
| **Common Shares Outstanding** _(Basic)_                                    |                     4,784M |                 4,741M |        +43M (+0.9%) |
| **Remaining Performance Obligations (RPO)** _(~35% in 12m)_                |               **~186,000** |                 33,300 |  +152,700 (+458.6%) |
| **Contract Assets (Total / Current)**                                      |         **13,223 / 8,374** |          8,922 / 5,005 |     +4,301 (+48.2%) |
| **Contract Liabilities / Deferred Rev (Total / ST / LT)**                  | **12,093** (9,749 / 2,344) | 13,016 (9,469 / 3,547) |       (923) (-7.1%) |

### 3.4 Official Q1 FY2027 Guidance & Capital Return (`Ex. 99.1`, `2026-12-09`) [S2]

- **Q1 FY2027 Revenue (ending `2027-01-31`):** approximately **`US$38.7B`** (+100% YoY; +9.2% QoQ).
- **Q1 FY2027 AI Semiconductor Revenue:** **`US$26.0B`** (+210% YoY vs. `US$8.4B` Q1 FY2026; +16.6% QoQ vs. `US$22.3B` Q4).
- **Q1 FY2027 Non-GAAP Operating Income Margin:** approximately **66%** of projected revenue.
- **Dividend:** Raised **+11% QoQ** from `US$0.65` to **`US$0.72/share`** (`US$2.88` annualized; payable `2026-12-31`, record `2026-12-21`).
- **Share Repurchase Authorization:** Up to **`US$20.0B`** through **December 31, 2027** (replacing the prior `US$10B` authorization).

---

## 4. 4-Point Footnote Audit (FY2026 Form 10-K)

### (a) Accounting Policy Changes & Revenue Recognition Quality

- **Software TFC Removal & Upfront License Pull-Forward (MD&A p. 32–33; Note 2; Note 3) [S1]:** Under ASC 606, contracts with termination-for-convenience (TFC) provisions are recognized ratably in Subscriptions & Services; contracts _without_ TFC book the software license **upfront at a point in time** inside Products revenue. MD&A states: _"As of the fiscal quarter ended August 2, 2026, we no longer have termination for convenience provisions for the majority of new software contracts."_ Upfront software license revenue jumped **+38.5% YoY** (and +135% vs. FY2024) to **`US$10,803M`** (FY2025: `US$7,800M`; FY2024: `US$4,601M`), driving +65.2% of Infrastructure Software's `US$4,605M` FY2026 growth. H1 FY2026 organic Software growth was only **+5.1% YoY** (`US$13,974M` vs. `US$13,300M`) before jumping to **+29.0% in Q3** and **+28.3% in Q4**. Simultaneously, unbilled Contract Assets surged **+48.2%** (`US$8,922M` → `US$13,223M`) while Contract Liabilities **fell −7.1%** (`US$13,016M` → `US$12,093M`, 51% still subject to TFC).
- **RPO Surge to `~US$186.0B` (Note 3) [S1]:** Up +459% from `US$33.3B` FY2025 (~35% expected in 12 months), explicitly driven by _"obligations under a long-term contract for custom AI accelerators executed in the fiscal quarter ended May 3, 2026"_ (consistent with the April 6, 2026 Google TPU / Anthropic 3.5 GW Form 8-K [S5]).
- **New FY2026 Financial Guarantees & VIE Policies (Note 2) [S1]:** Broadcom added accounting policies for residual value guarantees (stand-ready fair-value liability plus CECL expected credit-loss allowance) and unconsolidated VIEs, concluding it is _not_ the primary beneficiary of the October 2026 AI-rack SPE.
- **ASUs:** Adopted **ASU 2023-09** (_Income Tax Disclosures_) prospectively in FY2026; **ASU 2024-03** (_DISE_) takes effect in FY2028.

### (b) SBC, Dilution, Executive PSUs & GAAP-to-Non-GAAP Bridge

- **FY2026 GAAP-to-Non-GAAP Bridge (`Ex. 99.1`) [S2]:**
    - Operating Income: GAAP `US$54,742M` + Acquisition Intangible Amortization `US$7,948M` (`US$5,922M` COGS, `US$2,026M` OpEx) + SBC `US$8,328M` (`US$901M` COGS, `US$5,550M` R&D, `US$1,877M` SG&A) + Restructuring `US$380M` + Acq Costs `US$2M` = **Non-GAAP OpInc `US$71,400M`** (`US$16,658M` total add-backs, 15.6% of rev).
    - Net Income: GAAP `US$45,466M` + `US$16,658M` OpInc add-backs + Debt Extinguishment `US$161M` − VMware Excise Tax Reversal `US$315M` + Investment Losses `US$173M` − Tax Adjustments `US$4,240M` = **Non-GAAP NI `US$57,903M`** (Non-GAAP ETR 16.0% vs. GAAP ETR 13.0%).
- **Intangible Amortization Cliff (Note 7) [S1]:** Remaining amortizable intangibles of `US$24,457M` amortize sharply downward: **FY2027 `US$6,980M` → FY2028 `US$5,835M` → FY2029 `US$4,694M` → FY2030 `US$3,488M` → FY2031 `US$2,477M` → Thereafter `US$983M`**.
- **SBC & Real Economic Dilution (Note 11) [S1]:** GAAP SBC was `US$8,328M` (7.8% of rev; **18.3% of GAAP NI**; `US$16,427M` unrecognized over 2.7 years: FY2027 `US$7,332M`, FY2028 `US$5,240M`, FY2029 `US$2,985M`, FY2030 `US$870M`). Because Q2 FY2025 issued **Two-Year Equity Awards** (120M RSUs granted in FY2025 vs. 5M in FY2026), **the next regular employee grant cycle resets in Q2 FY2027**. Actual market value of RSUs vested in FY2026 (73M shares) was **`US$25,217M`** (**55.7% of total FY2026 FCF**). Basic shares _grew_ +0.9% (+43M) despite `US$10.29B` in buybacks and tax-withholding retirements. Note Broadcom switched to sell-to-cover in H2 FY2025–Q3 FY2026 before resuming net-share settlement (`US$1,843M`) in Q4 FY2026.
- **CEO Hock Tan (Age 75) 2025 PSU Extension (`2025-09-09` Form 8-K; 2026 DEF 14A) [S7]:** No written employment contract; retained through **FY2030** via 610,521 target PSUs (up to 1,831,563 max shares, 300% payout; ASC 718 FV `US$202.35M` target / `US$607.05M` max). Vesting depends strictly on peak **4-consecutive-quarter GAAP AI Revenue** during FY2028–FY2030: `≤US$60B` (0%), `US$90B` (100%), `US$105B` (200%), `≥US$120B` (300%) — with **zero gross margin, ROIC, FCF, or credit-loss hurdles**.

### (c) Off-Balance-Sheet Commitments, Vendor Financing, Debt & Taxes

- **Unconditional Purchase Commitments (Note 14) [S1]:** Exploded **988× YoY** from `US$132M` (FY2025) to **`US$130,471M`** (`US$27,318M` FY2027, **`US$96,499M` FY2028**, `US$5,789M` FY2029, `US$276M` FY2030, `US$272M` FY2031, `US$317M` thereafter), plus `US$3,660M` other IT/service commitments and `US$2,538M` prepaid expenses (+390% YoY for supplier capacity). Item 1A warns of memory-chip purchase commitments that may result in excess inventory.
- **Off-Balance-Sheet AI Rack Vendor Financing (Note 14; `2026-10-27` Form 8-K) [S1, S3, S10, S11]:**
    1. **Oct 2026 Unconsolidated SPE / VIE (`US$63B` BofA/Blackstone/Citi/MS SPV for Anthropic [S11]):** 5-year AI-rack leases. Broadcom provides: (i) **RVGs covering 72.5%** of remaining lease obligations less salvage, **capped at `US$43.0B`** (estimated peak **`US$40.0B` in Q2 FY2028**; `US$0` deployed at FYE26); (ii) **`US$1.5B`** SPE loan facility; (iii) **`US$5.5B`** max credit-default guarantees on SPE interest-rate swaps (Level 3 derivative); and (iv) an extraordinary clause allowing the lessee _"under certain circumstances and if needed"_ to issue Broadcom up to **`US$42.0B` in convertible promissory notes solely to fund its lease payments** (economically overlapping with the underlying SPE lease stream).
    2. **June 2026 Existing Leasing Entity (`US$35B` Apollo/Blackstone AI XPV Platform [S10]):** 5-year AI-rack leases. **RVGs covering 85%** of remaining obligations less rack value, **capped at `US$29.0B`** (estimated peak **`US$28.0B` by Q3 FY2027**; **`US$1.5B` maximum potential liability committed at `2026-11-01`**, FV immaterial, no trigger events).
    3. **Oct 2026 Secured Delayed-Draw Customer Term Loan:** Up to **`US$15.7B`** aggregate commitment (drawable `2026-10-30` to `2029-03-29`, 5-year tranches, first-priority liens on AI racks; `US$0` drawn at FYE26).
    - _Summary:_ Non-overlapping off-BS backstops reach **`US$94.7B`** (`US$72B` RVGs + `US$15.7B` loan + `US$5.5B` swaps + `US$1.5B` SPE loan), plus the overlapping `US$42B` convertible-note backstop — against `US$28.6B` cash and **`-US$10.04B` tangible book equity**.
- **Operating Leases (Note 6) [S1]:** ROU assets `US$1,195M`; lease liabilities `US$1,159M` PV (`US$1,503M` undiscounted); uncommenced FY2029 data-center lease of `US$394M`.
- **Debt Schedule & Liquidity (Note 10) [S1]:** Carrying `US$57,223M` / Principal `US$58,827M` (FV `US$51,847M`). Repaid `US$12,793M` in FY2026 (issued `US$4.5B` senior notes Jan 2026). Maturities: **FY2027 `US$0`**, **FY2028 `US$5,127M`**, **FY2029 `US$2,405M`**, **FY2030 `US$6,406M`**, **FY2031 `US$6,856M`**, Thereafter `US$38,033M`. Undrawn liquidity: `US$7.5B` revolver (maturing Jan 2030) + `US$4.0B` CP program. Compliant with all covenants.
- **Taxes & Legal Contingencies (Notes 5, 12, 14; Item 3) [S1]:**
    - **Singapore Global Minimum Tax (OECD Pillar Two):** FY2026 filing line item `"Singapore: Global minimum tax"` added **`US$3,351M` (+6.4 pts ETR)**, largely offsetting Broadcom's Singapore tax incentive (`-US$4,419M`, −8.4 pts, expiring Nov 2030). **`US$3,358M`** sits in Other Long-Term Liabilities as global minimum tax payable. FY2026 GAAP ETR rose to **13.0%** (vs. −1.7% FY2025, helped by a `US$2.1B` statute lapse).
    - Gross UTPs `US$3,413M` (+`US$691M` I&P = `US$4,104M` total; `US$1,853M` in OLTL); `US$1,321M` CAMT valuation allowance (total DTA VA `US$4,936M`); open tax audits Singapore FY2021+, IRS FY2022+, foreign entities FY2005+; Dell/VMware Sec. 355 spin-off tax indemnity.
    - No material legal/antitrust loss accruals in Note 14 (EU Case AT.40924 / `Case T-280/26 R` [S16] and CISPE `Case T-503/25` [S17, S18] are not individually named in the 10-K).

### (d) Segments, Concentration, Geography & Related-Party Transactions

- **Segments (Note 13) [S1]:** Unchanged. Semiconductor Solutions: `US$74,897M` rev, `US$45,688M` OpInc (**61.0% OPM** vs. 57.6% FY2025), **67.1% segment GM** (down from 68.1% FY2025; derived Q4 Semi GM fell to **65.34%** with Q3→Q4 incremental GM at **59.51%**). Infrastructure Software: `US$31,634M` rev, `US$25,712M` OpInc (**81.3% OPM** vs. 76.8% FY2025), 93.6% segment GM.
- **Concentration & Factoring (Notes 5 & 13) [S1]:** Direct sales to **one semiconductor solutions distributor reached 49% of consolidated revenue** (`~US$52.2B`) in FY2026 (FY2025: 32%; FY2024: 28%). **One customer represented 68% of net trade AR** (`~US$13.5B`) at `2026-11-01` (FY2025: 44%; FY2024: 18%), Note 13 does not state whether they are the same legal entity. Non-recourse AR factoring totaled **`US$6,042M`** in FY2026 (FY2025: `US$7,401M`; FY2024: `US$5,900M`).
- **Geography (shipment destination, Note 13) [S1]:** Taiwan **`US$25,793M` (24.2%, +300% YoY)**, Singapore **`US$21,895M` (20.6%, +103%)**, United States **`US$18,449M` (17.3%, +12%)**, China incl. HK **`US$14,470M` (13.6%, +30%)**, Other **`US$25,924M` (24.3%, +37%)**.
- **Bolt-on M&A / RPTs:** One unnamed Q4 semiconductor tuck-in acquisition for **`US$435M`** (`US$194M` goodwill); zero divestitures in FY2026; zero material Item 404(a) related-party transactions.

---

## 5. Direct Peer Comparison (`AVGO` vs. `NVDA`, `MRVL`, `ANET`)

Conventions: Synchronized latest TTM SEC EDGAR GAAP filings ending Sept–Nov 2026 (`AVGO` FY26 = `11/1/26`, `NVDA` Q3 FY27 = `10/25/26`, `MRVL` Q3 FY27 = `10/31/26`, `ANET` Q3 FY26 = `9/30/26`); ROIC = `OpInc × 85% / Avg(Debt + Equity − Cash & ST Marketable Debt)` on latest audited FY (excludes NVDA's non-operating equity portfolio); Simple EBITDA = `OpInc + D&A`; Net Debt excludes leases; dated multiples from Yahoo Finance `2026-12-21/22` (`AVGO US$399.79`, `NVDA US$141.44`, `MRVL US$174.90`, `ANET US$230.67`).

| Metric                        |                                     **AVGO** (FY26 TTM) |                                                                                                                 **NVDA** (Q3 FY27 TTM) |                                                                                                    **MRVL** (Q3 FY27 TTM) |                                                                                              **ANET** (Q3 FY26 TTM) |
| :---------------------------- | ------------------------------------------------------: | -------------------------------------------------------------------------------------------------------------------------------------: | ------------------------------------------------------------------------------------------------------------------------: | ------------------------------------------------------------------------------------------------------------------: |
| **TTM Revenue (`US$B`)**      |                                              **106.53** |                                                                                                                                 361.81 |                                                                                                                     10.53 |                                                                                                               11.89 |
| **3Y Audited Rev CAGR**       |                                    **43.81%** (FY23–26) |                                                                                                                      100.05% (FY23–26) |                                                                                                          11.45% (FY23–26) |                                                                                                    27.15% (FY22–25) |
| **GAAP Gross / Op Margin**    |                                     **68.54% / 51.39%** |                                                                                                                        74.92% / 66.08% |                                                                                                           52.53% / 17.54% |                                                                                                     62.88% / 43.83% |
| **FCF Margin (ex-SBC)**       |                                     **42.50%** (34.69%) |                                                                                                                                 41.11% |                                                                                                            17.24% (7.97%) |                                                                                                     42.20% (37.89%) |
| **Audited FY ROIC (15% tax)** |                                 **34.30%** _(incl. GW)_ |                                                                                                                         149.99% (FY26) |                                                                                                              6.88% (FY26) |                                                                                                      197.52% (FY25) |
| **Net Debt / TTM EBITDA**     |                                               **0.45×** |                                                                                                                                 −0.09× |                                                                                                                     0.33× |                                                                                                              −2.71× |
| **Dated Trailing P/E (GAAP)** |                                  **42.9×** _(34.1× NG)_ |                                                                                                                   14.8× _(16.9× OpNG)_ |                                                                                                       110.0× _(47.9× NG)_ |                                                                                                               60.1× |
| **Dated Forward P/E (Cons.)** |                           **13.0×** _(FY28 `US$30.69`)_ |                                                                                                                                   8.5× |                                                                                                                     20.2× |                                                                                                               38.0× |
| **Dated EV / TTM EBITDA**     |                                  **30.6×** _(30.4× YF)_ |                                                                                                                                  13.8× |                                                                                                                     49.1× |                                                                                                               52.2× |
| **Moat Edge vs. AVGO**        | _Baseline: custom XPUs + Ethernet silicon + VMware VCF_ | Wider full-stack ecosystem (CUDA/NVLink) & 3.4× scale, **impaired** by Nov–Dec 2026 governance/ICFR/DOJ crisis & `US$668B` obligations | Optical DSP/interconnect niche, **far weaker** scale (1/10th), margins, ROIC, plus `US$8.1B` warrants & Lumentum dilution | Sticky EOS NOS & debt-free balance sheet, **but** buys Broadcom silicon, faces Spectrum-X/ODM pressure, ~3× Fwd P/E |

**Better-Rival Check & Portfolio Overlap:**

- **vs. `MRVL`:** `AVGO` is decisively superior (10× scale, 3× OPM, 5× ROIC, 4.4× SBC-adjusted FCF margin, ~35% cheaper Forward P/E, no warrant contra-revenue).
- **vs. `ANET`:** `AVGO` is cheaper and broader (13.0× vs. 38.0× Forward P/E; owns the merchant silicon ANET buys), though `ANET` has zero debt, zero RVGs, and zero EU antitrust exposure.
- **vs. `NVDA`:** Nuanced — `NVDA` is cheaper (8.5× Fwd P/E, 13.8× EV/EBITDA) with higher margins, but carries acute governance/ICFR/DOJ/Taiwan legal overhangs; `AVGO` offers cleaner corporate governance and 30% recurring software, _yet shares NVDA-style off-BS credit/commitment leverage_ (`US$130.5B` commitments + `US$72B` RVG caps).
- **Portfolio Cluster Constraint:** Existing holdings (`ANET` 30.9%, `GOOG` 17.9%, `NVDA` 6.9%) put **`ai_capex` at 55.8%–56.1%** of total portfolio NAV vs. `risk_policy.json`'s **60.0% warn cap** (75.0% critical). AVGO's 252d / 60d daily return correlations are: **`ANET` 0.63 / 0.81 (CRITICAL)**, `CLS` 0.65 / 0.80, `MRVL` 0.59 / 0.75, `TSM` 0.64 / 0.74, `VT` 0.60 / 0.67, `NVDA` 0.49 / 0.50, `GOOG` 0.30 / 0.45. Any future entry above ~4% breaches `ai_capex` 60% unless funded as a replacement trade.

---

## 6. Historical Price-Shock Reaction Function (2025–2026)

From `yfinance` raw daily and weekly closes (`2024-12-20` to `2026-12-21`; 2Y range `US$138.10`–`US$495.00`; weekly std **6.92%**, annualized 252d vol **49.59%** / `sync_configs` ~49.7%):

|  #  | Window / Date                       |                       Move | Primary Catalyst & Status                                                           | Noise vs. Thesis-Killer                                    |
| :-: | :---------------------------------- | -------------------------: | :---------------------------------------------------------------------------------- | :--------------------------------------------------------- |
|  1  | `2025-01-27` (day)                  |                    −17.40% | DeepSeek-R1 efficiency shock (`CONFIRMED` market event)                             | **Noise** — inference scaling accelerated XPU demand       |
|  2  | Wk `2025-04-04` → `04-11`           |          −13.50% → +24.37% | U.S. reciprocal tariffs → 90-day pause (`CONFIRMED` macro)                          | **Noise** (absent permanent semi/Taiwan tariffs)           |
|  3  | Wk `2025-09-05` / `10-13`           |    +12.61% wk / +9.88% day | Hock Tan FY30 PSU 8-K [S7] + OpenAI 10 GW [S8] (`CONFIRMED`)                        | **Thesis-Strengthening** — multi-customer XPU TAM          |
|  4  | Wk `2025-11-28` → `12-12`           |   +18.45% wk → −11.43% day | Gemini/TPU buzz (`UNVERIFIED`); Q4 FY25 GM-dilution warning (`CONFIRMED`)           | **Noise / Watch-Item** — GM% fell, OPM/FCF held            |
|  5  | Wk `2026-04-10`                     |                    +18.12% | Google TPU 2031 + Anthropic 3.5 GW 8-K [S5], Meta 2nm [S9] (`CONFIRMED`)            | **Thesis-Strengthening** — refuted insourcing bear case    |
|  6  | Wk `2026-06-05`                     |                    −13.66% | Post-Q2 FY26 beat sell-the-news off `US$495` high (`CONFIRMED`)                     | **Noise** — valuation air-pocket; Q3/Q4 accelerated        |
|  7  | Wk `2026-11-13` → `11-20`           |          +18.16% → −12.28% | NVDA CEO resignation rotation (`CONFIRMED`); Kuo TPU 8i cut + PT cut (`UNVERIFIED`) | **Nov 13: Noise; Nov 20: Watch** — dual-sourcing risk      |
|  8  | `2026-12-04` → Wk `12-11` / `12-18` | −7.82% → +10.60% / +11.47% | WSJ OpenAI rev-run-rate press (`UNVERIFIED`); Q4 FY26 blowout [S2] (`CONFIRMED`)    | **Dec 4: Credit-Risk Signal**; **Dec 11–18: Confirmation** |

**Two-Regime Takeaway:** Macro/tariff panics, efficiency scares, and percentage-GM optics have been buyable noise while OPM (~66%) and FCF (`US$45.3B`) hold. **Counterparty credit stress** at Anthropic/OpenAI (`US$72B` RVGs / `US$42B` notes / `US$130.5B` supply commitments), **confirmed hyperscaler dual-sourcing**, and **binding EU antitrust remedies** are genuine thesis-killers.

---

## 7. Variant Perception, Secondary Valuation Cross-Checks & Scenario Inputs

### 7.1 Dated Valuation Snapshot (`2026-12-21/22`) & Fiscal-Year Rollover Trap

- Price **`US$399.79`** (prev close `US$390.33`; 52w range `US$278.00–US$495.00`, −19.2% off high; 50d MA `US$334.78`, 200d MA `US$368.24`).
- Market Cap **`US$1,912.6B`**, Enterprise Value **`US$1,941.4B`** (`EV/MC = 1.015×`), dividend **`US$2.88/sh`** (0.74% yield).
- **Critical Rollover Trap (`valuation/lessons.jsonl`):** Because FY2026 ended `2026-11-01`, Yahoo's `0y` (`consensus.fy0`) is **FY2027** (`avg = US$19.75`, +68.5% YoY; rev `US$179.12B`, n=38; note Yahoo's stale `low/high` bug on `0y`), and `+1y` (`consensus.fy1`) is **FY2028** (`avg = US$30.81`, +56.0% YoY, range `US$24.71–US$34.12`, **dispersion 30.5% > 30%**, n=49; rev `US$280.28B`, n=48). Yahoo's `forwardEps = US$30.69` (**13.0×**) is therefore **FY2028**, NOT next-year EPS — we pin `overrides.eps = 11.72` (sourced FY2026 Non-GAAP EPS) and NEVER substitute vendor `forwardEps`.
- **Secondary Non-P/E Cross-Checks (FY2026 backward-looking vs. EV `US$1,941.4B`):**
    - `EV / TTM EBITDA`: **30.4×** (Yahoo `US$63.88B`) / **26.7×** (implied Adj. EBITDA `US$72.59B`).
    - `EV / FY2026 FCF`: **42.9×** (`US$45.28B`, 2.33% yield).
    - `EV / (FCF − GAAP SBC)`: **52.5×** (`US$36.95B`, 1.90% yield).
    - `EV / (FCF − Vested RSU MV)`: **96.8×** (`US$20.06B`, 1.03% yield).
    - FY2026 GAAP P/E **42.9×** / Non-GAAP P/E **34.1×** / FY2027E P/E **20.2×** / FY2028E P/E **13.0×**.

### 7.2 Fermat–Pascal Scenario Parameters & Cross-Ticker Comparison

2-stage horizon = **5 years** (`nearTermYears = 2.0`, 3-year fade), `overrides.eps = 11.72` (FY2026 Non-GAAP), `benchmark = 6.5%`, `targetCagr = 12.0%`, `kellyScale = 0.5`, `maxWeight = 0.05` (`probation_watchlist`):

| Ticker (Horizon) | Prob (Bull/Base/Bear) | Stage-1 `nearTermCagr` (2y) | Stage-2 `epsCagr` (Y3–5/Y3–10) | `exitPe` (Bull/Base/Bear) |
| :--------------- | :-------------------- | :-------------------------- | :----------------------------- | :------------------------ |
| **`AVGO` (5y)**  | **20% / 55% / 25%**   | **65% / 50% / 20%**         | **+18% / +10% / −5%**          | **26× / 20× / 15×**       |
| `VT` (10y)       | 20% / 60% / 20%       | n/a                         | +8% / +5% / +2%                | 25× / 20× / 15×           |
| `ANET` (7y)      | 20% / 55% / 25%       | 33.0% / 23.0% / n/a         | +25% / +8.8% / +5%             | 48× / 32× / 20×           |
| `NVDA` (5y)      | 20% / 55% / 25%       | 36.5% / 26.5% / n/a         | +22% / +3.0% / −5%             | 28× / 20× / 15×           |
| `TSM` (5y)       | 20% / 55% / 25%       | 30.0% / 23.6% / 15.0%       | +20% / +10% / −2%              | 28× / 22× / 15×           |
| `MRVL` (5y)      | 20% / 55% / 25%       | 65.0% / 54.1% / 35.0%       | +45% / +18% / −5%              | 30× / 22× / 14×           |

_Calibration rationale:_ Base `nearTermCagr = 50%` (Y2 EPS `US$26.37` vs. FY2028 consensus `US$30.81`) deliberately haircuts consensus by ~14% for rack GM dilution, Pillar Two tax, and post-TFC software deceleration; Stage-2 `10%` fade and `20×` exit P/E match `VT`/`NVDA` Base multiples and clear `TERMINAL_PEG_CONSISTENCY` cleanly. Bull preserves upside above consensus (`Y2 US$31.91`, `Y5 US$52.42 × 26×`) without erasing unproved payoffs; Bear models cyclical digestion + partial credit friction (`Y2 US$16.88`, `Y5 US$14.47 × 15× = US$217`) without tail triple-counting.

---

## 8. Adversarial Red-Team Case (Dedicated Disconfirming View)

At ~`US$400`, the Red Team argues the market is capitalizing a **cyclical, hardware-heavy, vendor-financed AI rack boom** at a software-compounder multiple across five structural cracks:

1. **Extreme XPU Concentration, COT & Dual-Sourcing:** One distributor = **49%** of FY2026 revenue and **68%** of net trade AR; top 5 end customers ≈50% of total revenue (~65–70% of Semi). Item 1A explicitly warns on _customer-owned tooling (COT)_ and frontier labs having _"insufficient resources or capital."_ Google's qualification of MediaTek on TPU v8t/Zebrafish threatens Broadcom's turnkey BOM markup; Apple's in-house Wi-Fi/Bluetooth precedent shows hyperscalers insource once spend hits multi-billion scale.
2. **Rack Pass-Through Margin Dilution & Working-Capital Drain:** Consolidated Non-GAAP GM fell **−535 bps YoY** in Q4 FY2026 (77.93% → 72.58%); derived Semiconductor GM fell from 69.04% (H1 FY2026) → 66.93% (Q3) → 65.34% (Q4), with **Q3→Q4 incremental Semi GM dropping to 59.51%** _before_ the Oct 2026 SPE racks even start deploying (`US$0` deployed at `2026-11-01`). Meanwhile AR jumped +179% (`US$12.74B` cash drain) and inventory +153% (`US$3.46B` drain), stretching DSO from ~36d to ~51d (Q4 annualized) with only `US$1M` credit allowance.
3. **`US$130.5B` Supply Cliff + `US$94.7B` Off-BS Vendor Financing + Negative Tangible Equity:** Broadcom sits on **`-US$10.04B` tangible equity** and `US$58.8B` principal debt while guaranteeing up to `US$72B` in RVGs, `US$5.5B` swaps, `US$1.5B` SPE loan, `US$15.7B` customer loan, and `US$42B` convertible-note lease backstop, plus **`US$96.5B` unconditional FY2028 purchase commitments**. Bespoke ASIC racks lack the liquid resale market of merchant GPUs. CEO Hock Tan's 2025 PSU award rewards pure **AI revenue** up to `US$120B` (300% payout) with zero margin, ROIC, or credit-loss hurdles.
4. **VMware TFC Accounting Pull-Forward & Antitrust Escalation:** Eliminating TFC clauses in Q3 FY2026 pulled forward **`+US$3.0B` of upfront license revenue** (65% of Software's entire FY2026 growth) while Contract Liabilities shrank −7.1% — masking H1 FY2026's **+5.1%** organic growth rate and setting up a FY2027–FY2029 renewal air pocket. EU DG COMP probe `Case AT.40924` (Broadcom lost interim relief in `T-280/26 R` [S16]), CISPE `Case T-503/25` [S17, S18], and Korea/Japan inquiries threaten VCF bundling and VCSP partner terminations.
5. **Economic SBC, Pillar Two Tax, Key-Man & Portfolio Risk:** Actual vested RSU market value (`US$25.2B`) consumed 55.7% of FY2026 FCF (owner FCF yield ~1.03%); Singapore GMT permanently added +6.4 pts ETR (`US$3.35B`); Hock Tan is **75 years old** with no written contract or named successor; **58.4% of FY2026 revenue ships to Taiwan (24.2%), Singapore (20.6%), and China/HK (13.6%)** with TSMC manufacturing the vast majority of wafers; `US$20.8B` of debt matures FY2028–FY2031 right on top of peak RVG/commitment exposure; and adding AVGO piles straight onto an already 56% `ai_capex` portfolio (`0.81` 60d corr with `ANET`).

---

## 9. Claim-to-Source Map & Confirm-Pass Audit

All 15 atomic SEC claims passed `filings_adapter verify` at `>= 60%` confidence (`22` atomic calls) and were cross-checked verbatim via `filings_adapter read` / cached Exhibit 99.1 HTML [S1, S2].

| Claim Summary                                                                                                     | Source   | Filing Locator / Section                           | Verify Confidence |  Anchored   |
| :---------------------------------------------------------------------------------------------------------------- | :------- | :------------------------------------------------- | :---------------: | :---------: |
| FY26/25/24 Total rev `US$106,531M / 63,887M / 51,574M`                                                            | [S1]     | `s_0013_c06` Statements of Operations              |        80%        |    True     |
| FY26 Semi `US$74,897M`, Software `US$31,634M`                                                                     | [S1]     | `s_0011` MD&A; `s_0013_c45` Note 13                |        80%        |    True     |
| FY26 GAAP OpInc `US$54,742M`, NI `US$45,466M`, EPS `US$9.31`                                                      | [S1]     | `s_0013_c06`, `s_0013_c23`, `raw_01_029`           |     80% / 60%     |    True     |
| FY26 OCF `US$47,239M`, CapEx `US$1,958M`, SBC `US$8,328M`                                                         | [S1]     | `s_0013` Cash Flows; `s_0011_c14`                  |        80%        |    True     |
| Cash `US$28,624M`, AR `US$19,910M`, Inv `US$5,733M`, LT Debt `US$57,223M`, ST `US$0`                              | [S1]     | `s_0013` BS; `s_0013_c34` Note 10                  |        80%        |    True     |
| RPO `~US$186.0B`, ~35% in next 12 months                                                                          | [S1]     | `s_0013_c14` Note 3                                |        80%        |    True     |
| Purchase commitments `US$130,471M` (`US$27,318M` FY27, `US$96,499M` FY28)                                         | [S1]     | `s_0013_c48` Note 14                               |        80%        |    True     |
| Oct 2026 SPE RVG `US$43B` cap (72.5%, peak `US$40B` Q2 FY28), `US$5.5B` swap, `US$1.5B` loan, `US$42B` conv notes | [S1, S3] | `s_0013_c49` Note 14 (read-verified full)          |     80% / 60%     | True (read) |
| Jun 2026 Leasing RVG `US$29B` cap (85%, peak `US$28B` Q3 FY27, `US$1.5B` FYE26); Oct 2026 `US$15.7B` loan         | [S1]     | `s_0013_c50`, `s_0013_c51` Note 14 (read-verified) |     60% / 80%     | True (read) |
| Distributor 49% / 32% / 28% rev; one customer 68% / 44% net AR                                                    | [S1]     | `s_0013_c47` Note 13                               |        80%        |    True     |
| AR factoring `US$6,042M`; Goodwill `US$97,995M`; Intangibles `US$24,532M`                                         | [S1]     | `s_0013_c20` Note 5; `s_0013_c22` Note 7           |        80%        |    True     |
| Upfront license rev `US$10,803M`; Contract Assets `US$13,223M`; Liabilities `US$12,093M`; TFC removal             | [S1]     | `s_0013`, `s_0013_c13` Note 3; `s_0011_c10`        |        80%        |    True     |
| Singapore GMT `US$3,351M` (+6.4 pts), `US$3,358M` payable, GAAP ETR 13.0%                                         | [S1]     | `s_0013` Note 12; `s_0013` Note 5                  |        80%        |    True     |
| Q4 FY26 rev `US$35,442M`, AI `US$22.3B` (+245%), NG GP `US$25,722M`, NG OpInc `US$23,551M`, EPS `US$3.91 / 11.72` | [S2]     | `raw_01_001`, `raw_01_003` Ex. 99.1                |     95% / 80%     |    True     |
| Q1 FY27 guide `US$38.7B / US$26.0B AI / ~66% NG OPM`; div `US$0.72` (+11%); `US$20B` buyback                      | [S2]     | `raw_01_001` Ex. 99.1; `s_0002` 8-K                |     60% / 95%     |    True     |

_Minor phrasing note:_ In the FY2026 10-K, `"Pillar Two"` is not quoted verbatim — the table uses `"Singapore: Global minimum tax"`; `$1.5B` under the June 2026 RVG represents maximum potential liability committed at FY2026 year-end; and Note 13 does not confirm whether the 49% revenue distributor and 68% AR customer are the same legal entity.

### Primary Source References

- `[S1]` Broadcom Inc., FY2026 Form 10-K (period ended `2026-11-01`, filed `2026-12-16`): [avgo-20261101.htm](https://www.sec.gov/Archives/edgar/data/1730168/000173016826000094/avgo-20261101.htm)
- `[S2]` Broadcom Inc., Q4 FY2026 Form 8-K Exhibit 99.1 (`2026-12-09`): [avgo-11012026x8kxex99.htm](https://www.sec.gov/Archives/edgar/data/1730168/000173016826000089/avgo-11012026x8kxex99.htm)
- `[S3]` Broadcom Inc., SPV Backstop Form 8-K Item 2.03 (`2026-10-27`): [d148323d8k.htm](https://www.sec.gov/Archives/edgar/data/1730168/000119312526434271/d148323d8k.htm)
- `[S4]` Broadcom Inc., Apple Custom ASIC Form 8-K Item 8.01 (`2026-07-06`): [d84378d8k.htm](https://www.sec.gov/Archives/edgar/data/1730168/000119312526295589/d84378d8k.htm)
- `[S5]` Broadcom Inc., Google TPU 2031 & Anthropic 3.5 GW Form 8-K (`2026-04-06`): [d87999d8k.htm](https://www.sec.gov/Archives/edgar/data/1730168/000119312526144028/d87999d8k.htm)
- `[S6]` Broadcom Inc., CFO Transition Form 8-K (`2026-04-02`): [d109450d8k.htm](https://www.sec.gov/Archives/edgar/data/1730168/000119312526140574/d109450d8k.htm)
- `[S7]` Broadcom Inc., Hock Tan FY2030 PSU Form 8-K (`2025-09-09`): [d58273d8k.htm](https://www.sec.gov/Archives/edgar/data/1730168/000119312525199281/d58273d8k.htm)
- `[S8]` Broadcom, OpenAI 10 GW Collaboration Release (`Oct 2025`): [broadcom.com/63631](https://www.broadcom.com/company/news/product-releases/63631)
- `[S9]` Broadcom, Meta 2nm MTIA Extended Partnership (`2026-04-14`): [investors.broadcom.com](https://investors.broadcom.com/news-releases/news-release-details/broadcom-announces-extended-partnership-meta-deploy-technology)
- `[S10]` Broadcom / Apollo / Blackstone `US$35B` AI XPV Platform (`Jun 2026`): [investors.broadcom.com](https://investors.broadcom.com/news-releases/news-release-details/broadcom-apollo-and-blackstone-establish-landmark-strategic)
- `[S11]` BofA / Blackstone / Citi / MS `US$63B` Anthropic SPV (`Oct 2026`): [investors.broadcom.com](https://investors.broadcom.com/news-releases/news-release-details/bank-america-blackstone-citi-and-morgan-stanley-announce)
- `[S12]` Broadcom, Tomahawk 6 Shipping Release: [broadcom.com/64031](https://www.broadcom.com/company/news/product-releases/64031)
- `[S13]` Broadcom, Tomahawk 6-Davisson 102.4T CPO Release: [investors.broadcom.com](https://investors.broadcom.com/news-releases/news-release-details/broadcom-announces-tomahawkr-6-davisson-industrys-first-1024)
- `[S14]` Broadcom, Jericho 4 Shipping Release: [broadcom.com/63361](https://www.broadcom.com/company/news/product-releases/63361)
- `[S15]` OpenAI, "Jalapeño" Inference Chip (`Jun 2026`): [openai.com](https://openai.com/index/openai-broadcom-jalapeno-inference-chip/)
- `[S16]` EU General Court Order, _Broadcom v. Commission_, Case T-280/26 R (`ECLI:EU:T:2026:488`, `2026-08-03`): [infocuria.curia.europa.eu](https://infocuria.curia.europa.eu/tabs/document/T/2026/T-0280-26-00000000RD-01-R-01/ORD_NP/324857-EN-1-html)
- `[S17]` CISPE Competition Complaint Against Broadcom (`Mar 2026`): [cispe.cloud](https://www.cispe.cloud/cispe-files-competition-complaint-against-broadcom)
- `[S18]` CISPE EU General Court Confidentiality Ruling (`Nov 2026`): [cispe.cloud](https://www.cispe.cloud/eu-general-court-finds-for-cispe/)

[s1]: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000094/avgo-20261101.htm
[s2]: https://www.sec.gov/Archives/edgar/data/1730168/000173016826000089/avgo-11012026x8kxex99.htm
[s5]: https://www.sec.gov/Archives/edgar/data/1730168/000119312526144028/d87999d8k.htm
[s6]: https://www.sec.gov/Archives/edgar/data/1730168/000119312526140574/d109450d8k.htm
[s7]: https://www.sec.gov/Archives/edgar/data/1730168/000119312525199281/d58273d8k.htm
[s8]: https://www.broadcom.com/company/news/product-releases/63631
[s9]: https://investors.broadcom.com/news-releases/news-release-details/broadcom-announces-extended-partnership-meta-deploy-technology
[s10]: https://investors.broadcom.com/news-releases/news-release-details/broadcom-apollo-and-blackstone-establish-landmark-strategic
[s11]: https://investors.broadcom.com/news-releases/news-release-details/bank-america-blackstone-citi-and-morgan-stanley-announce
[s16]: https://infocuria.curia.europa.eu/tabs/document/T/2026/T-0280-26-00000000RD-01-R-01/ORD_NP/324857-EN-1-html

---

## 10. Open Questions, Quarantined `UNVERIFIED` Claims, Falsifiers & Predictions

### 10.1 Quarantined `UNVERIFIED` Claims (Not Promoted to Evidence/Thesis Facts)

- Q4 FY2026 call recaps (no SEC transcript): FY2027 full-year AI semi guide raised to `US$125B` (from `US$115B`); Q4 mix ~75% XPU / ~25% AI networking; Q1 FY2027 Non-GAAP GM guide ~71%; >90% VCF conversion across top 10,000 VMware accounts; 4 XPU customers in FY2027 / ≥5 designs in FY2028.
- Ming-Chi Kuo Nov 2026 report alleging Google cut 2027 TPU 8i orders ~20% toward MediaTek; FT Dec 2026 report of Broadcom backstopping OpenAI Jalapeño debt; WSJ Dec 2026 OpenAI revenue-run-rate press report.

### 10.2 Open Questions

1. What are the true underlying counterparty credit profiles, collateral recovery rates, and loss-given-default waterfalls across the `US$72B` RVGs, `US$15.7B` loan, and `US$42B` convertible-note backstop?
2. How much of FY2028's `US$96.5B` unconditional purchase commitments are strictly backed by take-or-pay obligations with investment-grade hyperscalers vs. frontier labs?
3. What is underlying organic Infrastructure Software ARR growth once the remaining 51% of legacy TFC contracts finish converting, and will DG COMP issue remedies in Case AT.40924?
4. How fast do Google TPU v8/v9 dual-sourcing (MediaTek) and COT architectures compress Broadcom's custom-silicon gross margins?
5. Where will normalized FY2027–FY2028 FCF conversion settle after working-capital absorption, rising CapEx, Q2 FY2027 employee RSU grant reset, and Pillar Two cash taxes?

### 10.3 Top 8 Ranked Thesis-Killers / Falsifiers

1. **SPE / Frontier-Lab default, restructuring, or convertible-note draw** (`Note 14` RVG accrual, note draw >`US$0`, credit-rating downgrade).
2. **AI capex digestion against the `US$96.5B` FY2028 supply cliff** (inventory days +25% QoQ, excess inventory charge >`US$1B`, FY28 AI rev growth <15%).
3. **Non-GAAP GM breaches below 66% (Semi GM <60%)** confirming structural hardware-OEM re-rating.
4. **Major XPU socket loss / COT squeeze** at Google (MediaTek >30% share), Meta, or OpenAI.
5. **Infrastructure Software growth stalls <5% YoY** post-TFC pull-forward with shrinking deferred revenue.
6. **Binding EU antitrust remedies / interim measures** in Case AT.40924 or General Court ruling in Case T-503/25.
7. **Unplanned CEO Hock Tan departure** without named successor (Form 8-K Item 5.02).
8. **Taiwan/TSMC disruption or tightened U.S.–China export controls** (58.4% rev shipped to TW/SG/CN-HK).

### 10.4 Candidate Dated Predictions (`predictions[]`)

1. `avgo-q1-fy27-guide` (`2027-03-15`, `p = 0.78`): Q1 FY2027 rev ≥`US$38.0B`, AI semi rev ≥`US$25.5B`, Non-GAAP OPM ≥65.0%.
2. `avgo-ng-gm-sub-68-fy27` (`2027-12-20`, `p = 0.60`): Non-GAAP GM <68.0% in at least one FY2027 quarter.
3. `avgo-sw-growth-decel-sub-10-fy27` (`2027-12-20`, `p = 0.65`): Infrastructure Software YoY growth <10.0% in Q3 or Q4 FY2027.
4. `avgo-fcf-margin-sub-38-fy27` (`2027-12-20`, `p = 0.55`): Full-year FY2027 FCF margin <38.0%.
5. `avgo-eu-vmware-formal-action-2027` (`2027-12-31`, `p = 0.40`): EC formal proceedings/SO/interim measures in AT.40924 or favorable CISPE T-503/25 ruling.
6. `avgo-rvg-or-loan-stress-fy28` (`2028-12-20`, `p = 0.35`): >`US$2.0B` drawn on loan/convertible note, OR >`US$1.0B` RVG/swap accrual, OR credit downgrade/negative outlook citing vendor financing.

### 10.5 Action Items

- Register `AVGO` in `data/analysis/watchlist.json`, author `data/analysis/AVGO.json`, `valuation/evidence/AVGO.jsonl`, and `docs/thesis/AVGO.md`.
- Run ticker-scoped `sync_configs`, `scenario_checkpoints --apply`, early `verify_thesis`, Blind Checker pass, and CI gate.
- Next review date: `2027-03-15` following Q1 FY2027 results (`nextEarningsDate` ~`2027-03-03/04`).
- Cross-ticker read-through follow-up (out of scope for this commit): monitor `NVDA`/`ANET`/`GOOG`/`CLS` exposure to frontier-lab financing structures and `ai_capex` cluster cap.
