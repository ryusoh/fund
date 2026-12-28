# AEHR – Investment Thesis

- **Ticker / Name**: AEHR – Aehr Test Systems
- **Date**: 2026-12-26
- **Time Horizon**: 4.5 years (to FY2031 end, 2031-06-27)
- **Benchmark (annual)**: 6.5%
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: none yet (candidate: semiconductor test / SiC–GaN power; AI angle overlaps [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md))
- **Findings docs**: [initial thesis](../research/tickers/aehr-initial-thesis.md) (2026-10-12; confirm pass 6/6 PASS ≥ 0.80); [Q1 FY2027 earnings](../research/tickers/aehr-q1-fy2027-earnings.md) (2026-11-04; fresh-context confirm pass 9 groups confirmed, 2 wording revisions)

- **Model Settings**
    - Engine: fermat-pascal-v1
    - Monte Carlo: false, paths: 0
    - Kelly scale: 0.35

- **Position**
    - Watchlist: 0 shares (tracked via `data/analysis/watchlist.json`); live portfolio data is pipeline-owned — see `data/analysis/AEHR.json`.
    - Constraints: min 0%, max 5%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/AEHR.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Wafer-level test & burn-in (FOX platform)**: FOX-XP/NP/CP systems plus proprietary **WaferPak** full-wafer contactors and DiePak carriers — burn-in and stabilization of every die on up to 300mm wafers in parallel.
    - **Package-level burn-in (Sonoma/Tahoe/Echo, via Incal acquisition)**: ultra-high-power package burn-in targeting AI accelerators, GPUs, HPC processors.
    - **Consumables + services**: WaferPaks fit individual designs. Separate first fills from paid redesigns and wear replacements.

- Geography / customer concentration:
    - FY2026: Asia 45.6%, US 41.3%, Europe & ME 13.1%.
    - Top-5 customers ~70% of revenue; top customer 26.3% (down from 67.3% in FY2024). Customers are never named in filings.

- Business model in one sentence:
    - Sells incremental test capacity and contactors. Revenue depends on stress hours, tool reuse and design turnover as well as chip volumes.

### 1.2 Why this is in my universe

**Cooling limits could drive an earnings surprise.** Two processor generations may need new Sonoma systems at the same time. If higher power cuts the number of active positions in half on the second design, Aehr can beat FY28 sales expectations at unchanged chip volumes. Spare tools or better cooling could absorb that demand. Check the mix and active positions before revising shipment estimates.

**Screening before assembly could expand the market.** Detecting a small number of defective dies before attaching expensive memory can justify testing a much larger share of processors. A qualification win can then generate a new contactor order on each design change. The upside is largest if wafer screening wins additional designs while package tests continue. The reference bull assumes 22% wafer adoption. Section 8.2 tests a doubling and identifies what customers would need to save.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/AEHR.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

Valuation-relevant context after Q1 FY2027 (reported 2026-11-02):

- Starting EPS is annualized, taxed operating profit per diluted share (`$0.541` at 25% blended federal+CA tax); quarterly checkpoints roll four quarters of EBIT, including explicit estimates for unreported periods. Section 4 tests how much of the quarter can recur.
- Q1 GAAP net income was $7.181M ($0.21 diluted), but FY2026 GAAP EPS was −$0.23; one profitable quarter does not erase the prior loss history.
- Unrestricted cash was $104.902M ($101.1M in Level 1 MMFs; $105.052M incl. restricted) at Q1 with no debt. FY2026 reported +$97.4M net ATM proceeds; on July 27, 2026 Aehr filed an unlimited automatic WKSI [Form S-3ASR](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006922/aehr_s3asr.htm) shelf.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **WaferPak design-lock**: contactors are custom per device; qualification cycles are long, so consumables recur once a device ramps.
    - **Full-wafer contact capability**: parallel burn-in of entire 300mm wafers (up to 3.5 kW/wafer on 9-wafer FOX-XP) is a hard engineering problem; AEHR is the established ex-China supplier for SiC WLBI.
    - **Dual wafer-level + package-level portfolio**: FOX-XP/NP/CP paired with Incal's Sonoma/Tahoe/Echo package burn-in platforms (Incal contributed $18.6M revenue and $3.8M GAAP net income in its first ~10 months post-acquisition per [FY26 10-K Note 4](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm)).
    - Installed base + correlation data with lead customers create switching costs.

- Moat durability / erosion paths (named competitors verified from primary sources):
    - **Multi-kW package burn-in & SLT convergence directly challenges Sonoma**: on December 7, 2026, [Advantest launched the 6037 Burn-In Test System](https://www.advantest.com/en/news/2026/20261207.html) (individual Active Thermal Control up to 3 kW per DUT, up to 192 sites for AI chiplet/HBM packages) alongside its 7038 SLT family; [Teradyne expanded Titan HP](https://investors.teradyne.com/news-events/press-releases/detail/452/teradyne-introduces-titan-hp-platform-with-burn-in-capabilities-for-advanced-ai-data-center-devices) with per-site multi-kW ATC burn-in; AEM Holdings (>2 kW, Intel Foundry ecosystem) and Chroma ATE (1.8 kW 31000R, deeply entrenched at Taiwan OSATs and CPO) target the same AI sockets.
    - **China WLBI IP loss (Suzhou Semight Instruments)**: [Q1 FY27 10-Q Note 6](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) discloses that Aehr sued STAR-listed Chinese competitor Suzhou Semight Instruments on two wafer burn-in patents and suffered a first-instance infringement dismissal in December 2025 (appeals heard at China's Supreme People's Court in June and October 2026 alongside Semight invalidation petitions), structurally impairing China SiC WLBI pricing and creating a low-cost Asian photonics rival.
    - **WLBI vs. package overlap and yield obsolescence**: customer yield improvements or sampling reduce required burn-in intensity (explicit 10-K risk factor), and wider pre-packaging KGD wafer burn-in can partially cannibalize post-package Sonoma burn-in hours.

### 2.2 Unit economics & returns

- Systems are capital equipment (lumpy, cancellable POs); contactors (WaferPaks and package BIBs/sockets) are volume- and design-cycle-tied consumables — FY2026 contactor revenue fell $19.9M on EV softness.
- Gross margin swung 49.1% → 35.3% (FY2024→FY2026) with mix and volume, then recovered to 47.5% GAAP / 48.5% non-GAAP in Q1 FY2027 (with 40.9% contactors). Holding high-40s GAAP margin requires strong WaferPak/contactor attach rather than relying purely on lower-margin package systems.
- Capital-light fabless-style model ($8.82M net PP&E; subcontractor for Sonoma final integration), but working capital and inventory risk are material: Q1 OCF was −$3.054M as inventory rose to $53.120M ($37.53M raw materials) against $7.529M customer deposits, and auditor BPM LLP flagged excess/obsolete inventory valuation as the sole Critical Audit Matter in the FY26 10-K.

### 2.3 Management & capital allocation

- Long-tenured team; executed the $22.2M Incal acquisition (July 2024) that created the AI package-level leg (37% of FY2026 revenue vs 2% in FY2024).
- **Hyperscaler board upgrade**: on October 28, 2026 Aehr appointed Narsing "Vijay" Rao — 13 years at Meta Platforms through August 2026 (most recently VP of Infrastructure overseeing AI compute, memory and optical networking) and prior 10 years at AMD — to its Board ([Form 8-K, 2026-10-29](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009242/aehr_8k.htm)).
- **Opportunistic ATM & asymmetric valuation impact**: FY2026 ATM sales ($25.89 → $73.87) built the cash balance, and the July 27, 2026 automatic WKSI Form S-3ASR provides unlimited shelf capacity. Crucially, issuing equity above intrinsic value (e.g., $100M at $50.70 when fair value is ~$34) is _accretive_ per share (+$0.71/sh expected terminal equity at 3% after-tax yield), whereas distressed trough issuance would destroy value.
- **Compensation & dilution watch**: [Q1 10-Q Note 8](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) shows 124K RSUs/PRSUs granted in Q1 at $94.37 ($11.70M) and $4.474M cash spent on RSU tax withholdings (2.38× Q1 GAAP SBC of $1.880M) while net shares still rose +172K. Separately, the [Sept 2026 DEF 14A](https://www.sec.gov/Archives/edgar/data/1040470/000165495426008222/aehr_def14a.htm) discloses that Packaged Burn-In EVP Alberto Salamone earned $433.6K in FY26 commissions paid at _booking_ rather than cash collection. (Note: the $0.7M R&D officer-passing severance occurred in FY2025, not FY2026, per FY26 10-K Item 7.)

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- AI processor burn-in intensity: wafer-level KGD migration for reticle-limit custom ASICs/GPUs (lead hyperscaler ramping; second supplier evaluating FOX-XP at Taiwan OSAT; Meta/AMD board network via Vijay Rao).
- Silicon photonics and optical I/O depend on where customers screen for early failures. OpenLight validates integrated-laser wafer screening. A separate paid test on externally lit chips could expand the opportunity beyond laser stabilization. See §4.1 and §8.2.
- Power & memory WLBI optionality: ex-China 200mm SiC + 800V DC AI rack GaN power, plus HBM4 logic base-die and NAND flash WLBI engagements.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Multi-kW SLT/burn-in competition from Advantest 6037 (3 kW), Teradyne Titan HP, AEM, and Chroma ATE compressing Sonoma share and margins beyond the lead hyperscaler.
    - China WLBI IP erosion following the Dec 2025 first-instance dismissal against Suzhou Semight Instruments.
    - Burn-in intensity falls (yield improvement / sampling substitution) — category-level risk stated in the 10-K.
    - Backlog quality: most POs are cancellable/reschedulable with limited penalties; effective backlog was $109.3M at 2026-11-01, with undisclosed fiscal-quarter delivery dates.
    - Customer re-concentration: Q1 Customer A and B reached 47.5% and 25.1% of revenue (72.6% combined).
- Financial risks:
    - Valuation leaves little room for guide slippage; see live engine outputs and the dated §8.2 snapshot.
    - Real vesting-price SBC cash cost ($4.474M Q1 RSU tax withholdings) exceeds grant-date GAAP SBC ($1.880M), and Q1 OCF was negative (−$3.054M) with inventory at $53.120M (auditor E&O CAM).
    - California/state income taxes (~4.7% net of federal per FY26 10-K Note 6) lift normalized post-shield ETR toward ~25%; no formal Section 382 NOL study completed in FY25–FY26.
    - Tariffs raising cost of revenue (73.3% of Q1 sales shipped outside the US, 67.2% to Asia).
- Governance / headline risks:
    - Booking-based commissions for Packaged Burn-In EVP on cancellable POs; dismissed-then-stayed securities class action tied to Lucid litigation.
- Explicit thesis-kill triggers (for the watchlist thesis itself):
    - ~~Q1 FY2027 revenue materially below ~$25M~~ — **did not fire**: actual revenue was $33.007M on 2026-11-02.
    - Evidence of Advantest 6037, Teradyne Titan HP, or a credible second WLBI supplier displacing AEHR at the lead hyperscaler.
    - Lead AI customer pauses/cancels Sonoma or WLBI orders.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) separates the four weeks ending June 26 from FY27, which ends June 25, 2027. As of December 26, 2026, FY27 is half complete (Q2 closed December 25) and FY31 (ending June 27, 2031) is **4.5 years** away (`model.preferences.horizon = 4.5`), avoiding a half-year over-discount of terminal equity value.

Starting EPS is **$0.541** at a normalized **25% blended federal + California/state tax rate** (FY26 10-K Note 6 ASU 2023-09 reconciliation shows 4.7% state tax net of federal). Q1 GAAP operating income of $6.047M × 4 × (1 − 0.25) ÷ 33.520M diluted shares = $0.541. All annual EPS checkpoints resolve on operating profit less 25% of positive operating profit, divided by actual diluted weighted-average shares (zero tax credit on losses).

Quarterly estimates use [FY26 Q4 EBIT](https://www.aehr.com/wp-content/uploads/2026/11/1793654830819-c420e37a-4d00-4b31-8ff1-6e6190027442_66.png) of −$1.206M, actual Q1 and an equal split of remaining FY27 EBIT over Q2–Q4. Later years split evenly across quarters. Exclude the transition month. Roll four quarters, then tax the aggregate. Q3 base is (−1.206 + 6.047 + 2 × (28.900 − 6.047) / 3) × 75% / 33.52, or **$0.45**. Replace estimates with each print. The FY27 and FY28 sell-side estimates of $1.0033 and $1.6825 imply 67.7% growth on their own non-GAAP basis. Exclude the sell-side EPS from comparisons with the operating override and forward Kelly calculations.

The [operating model](../../scripts/analysis/burn_in.py) projects FY27–31 from the [annual inputs](../../data/analysis/AEHR.json). COGS SBC (~10% of total SBC, matching Q1's $171K / $1,880K = 9.1%) and COGS D&A (~50% of total D&A, reflecting $0.76M/yr Incal developed-technology amortization plus manufacturing depreciation) are stripped from OpEx so GAAP gross margin and GAAP OpEx never double-count. [Q1 GAAP gross profit](https://www.aehr.com/wp-content/uploads/2026/11/1793654830819-c420e37a-4d00-4b31-8ff1-6e6190027442_7.png) of $15.663M less $9.616M GAAP OpEx equals $6.047M EBIT. Of $1.880M SBC, $0.171M is already in gross profit and $1.709M in OpEx. Add back company-wide SBC and D&A once for reported cash flow. Charge a separate price-consistent equity replacement budget (`sbcCashM`) for owner cash flow, crediting 70% IRC §83(h) cash tax deductibility (excluding §162(m) covered executives) whenever vesting-price cash replacement exceeds GAAP SBC in profitable years. Q1 RSU tax withholding of $4.474M reflected 56K withheld shares at $79.89/share during the summer spike (vs. $2.4M/$0.8M/$1.6M full-year FY26/25/24 withholdings and 685K total unvested RSUs). Base sets FY27 `sbcCashM` to $10.5M (absorbing Q1 actuals plus normalized Q2–Q4 replacement) and keeps FY28–31 at parity with GAAP SBC (`sbcCashM = sbcM`) because Base terminal value sits below Q1's $94.37 grant price; Bull models ~1.23–1.25× GAAP SBC on rising share prices, while Bear resets SBC to $4.0M/yr in FY28–31 (matching FY25's $3.7M RSU expense). Check net shares delivered and any repurchases before assuming the budget keeps diluted shares at 33.52M.

The [November release](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009385/aehr_ex991.htm) puts Q1 bookings at $46.7M against $33.007M sales, backlog at $100.9M, and effective backlog at $109.3M (all 12-month shippable POs). With Q2 already closed and no guide cut, Base FY27 models **$150.0M** revenue (matching management's $150M guide and Street's $150.45M mean, coherent with the 55% `aehr-fy27-revised-guide-dec26` forecast). Base FY28 models **$214.6M** (−6.7% vs. Street's $229.9M mean, reflecting Advantest 6037 and Teradyne Titan HP share capture at a moderated 55% package win rate), scaling to **$332.75M** in FY31 (1.45× Street FY28). Model Sonoma at $0.30M per equivalent, FOX AI/photonics/memory at $3M, power WLBI (SiC/GaN) at $2M, high-power 300mm AI WaferPaks at $150k, and other contactors at $100k per set.

Annual Base model in USD millions except percentages and EPS (Q1 actual cash OpEx annualized was ~$30.4M before Q2–Q4 scaling):

| FY  | Sales  | GM    | Cash OpEx | GAAP OpEx | SBC (GAAP/Cash) | ΔWC  | EBIT  | EPS   | Shield | Rep FCF | Owner FCF | End cash |
| --- | ------ | ----- | --------- | --------- | --------------- | ---- | ----- | ----- | ------ | ------- | --------- | -------- |
| 27  | 150.00 | 47.0% | 32.0      | 41.60     | 9.0 / 10.5      | 25.0 | 28.90 | 0.647 | 6.34   | 13.31   | 2.81      | 115.29   |
| 28  | 214.60 | 47.5% | 39.0      | 50.35     | 10.5 / 10.5     | 16.0 | 51.58 | 1.154 | 10.32  | 43.76   | 33.26     | 148.56   |
| 29  | 259.60 | 48.0% | 45.0      | 58.10     | 12.0 / 12.0     | 11.5 | 66.51 | 1.488 | 2.84   | 53.78   | 41.78     | 190.34   |
| 30  | 300.00 | 48.0% | 51.0      | 65.85     | 13.5 / 13.5     | 10.0 | 78.15 | 1.749 | 0.00   | 63.72   | 50.22     | 240.56   |
| 31  | 332.75 | 48.0% | 56.5      | 73.10     | 15.0 / 15.0     | 9.5  | 86.62 | 1.938 | 0.00   | 73.38   | 58.38     | 298.94   |

- **Sonoma moderation & mix consistency**: Base Sonoma moderates to a 55% win rate under Advantest 6037 / Teradyne Titan HP / AEM / Chroma competition, reaching 321 equivalents ($96.3M, 28.9% of FY31 sales, ~26.8/month within >40/month Fremont + subcontractor capacity) as Gen-1 tools retire on 4-year power-obsolescence cycles (0/0/20/45/70 in FY27–31). Total contactors ($28.35M AI WaferPaks + $99.10M BIBs/sockets/other WaferPaks = $127.45M) hold **38.3%** of FY31 sales (consistent with Q1's 40.9%), but mix alone cannot establish replacement rates or the assumed 48.0% margin.
- **Physical AI processor WLBI model (`wlbi_orders`)**: Reticle-limit AI accelerator dies (~700–850 mm²) yield ~55 good dies per 300mm wafer (vs. 562 PICs/wafer for CPO). On a 9-wafer 3.5 kW/wafer FOX-XP at 75% utilization and 24-hour screening, each tool processes 2,464 wafers (~135.5K dies) annually (~15 tools per 1M dual-die packages at full adoption and win rate). Base FY31 models 23M high-power AI accelerators × 2 dies/package × 14% WLBI adoption × 55% AEHR win rate = 27 fleet tools + 2 site buffer − 16 prior installed = **13 new FY31 AI WLBI FOX-XP tools** ($39.0M) plus 189 high-power WaferPaks ($28.35M across 13 new + 8 annual die-revision sets at $150k). Bull scales to 28M accelerators, 22% WLBI adoption, 65% win rate, 4 site buffer, 30 prior = **34 new AI WLBI tools** ($102.0M) and 459 WaferPaks ($68.85M).
- **Adjacent TAM legs explicitly tracked**: Broad photonics & external-laser CW InP wafer stabilization ($30M Base / $42M Bull), ex-China Power WLBI covering SiC + 800V DC GaN ($12M Base / $20M Bull, capped in China by Semight), and Memory WLBI covering HBM4 base-die / NAND ($9M Base / $24M Bull).
- **Cash flow, NOL/DTA tax shield, and working capital**: Per [FY26 10-K Note 6](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) and Q1 10-Q ($25.12M net DTAs, zero valuation allowance), AEHR holds $13.4M pre-2018 uncapped federal NOLs ($2.814M cash value at 100% utilization per IRC §172), $38.1M indefinite federal NOLs ($8.00M at 80% cap), $3.1M federal R&D credits, $3.155M Section 174 capitalized R&D DTA, plus $35.9M state NOLs and $7.1M indefinite CA R&D credits. Cash flow applies **$19.50M total finite shield** ($2.814M uncapped + $16.686M capped at 80% of remaining tax) across FY27–FY29 ($6.34M / $10.32M / $2.84M in Base), still conservative vs. $25.12M net DTA, plus 70% IRC §83(h) cash tax deductions on excess vesting spread above GAAP SBC ($0.26M Base FY27; $3.06M cumulative in Bull). Operating losses offset interest income before cash tax is levied (`cash_path`). Working capital absorbs $25M in FY27 (~25% of +$100M ΔSales; Q1 already absorbed $12.6M), then ~25–30% of ΔSales ($16.0/11.5/10.0/9.5M in Base), aligning FY31 NWC/Sales with fabless ATE peers (~35–40% declining from bloated Q1 trough) instead of 49%.
- **Opening cash, MMF yield, and rate coupling**: September unrestricted cash ($104.902M; $101.1M in Level 1 MMFs) already reflects Q1 GAAP FCF (−$3.103M) and Q1 cash RSU tax withholdings (−$4.474M), totaling −$7.577M (`q1OwnerM`). Cash earns **4.0%** pre-tax (3.0% after 25% tax in profitable years, anchored to 4.46% live 3-month Treasury; un-taxed to the extent shielded by operating losses). `rate_sensitivity.py` shifts `fade.required`, `burnIn.yield`, and `benchmark` in parallel via `rateSensitivity.curve` so reported duration reflects full operating-multiple rate sensitivity.
- **Valuation**: Each scenario multiplies taxed operating EPS by `operating_pe` (starting Year 1 at `initial` growth and fading linearly to `perpetual` by Year `n + 1`) using mature ATE required return (**10.0%** across Bull/Base/Bear, ~500 bp ERP over 5.04% 10Y Treasury) paired with fabless operating ROIC (**40%** Base, **45%** Bull — conservative vs. >65% modeled FY28–31 incremental ROIC), then adds accessible FY31 cash per share once. Bear also enforces a $25M realizable-NWC orderly liquidation floor (`nwcRecoveryM`) via `exit_valuation` so severe downturn stresses never price a debt-free balance sheet below net realizable assets.

- FY23–25 guide realization gives zero beats in three observations and a 9.3% shortfall after shrinkage. [FY24 initially targeted $100M](https://www.aehr.com/2023/10/aehr-reports-continued-strong-revenue-and-earnings-for-the-first-quarter-of-fiscal-2024-on-strength-of-production-wafer-level-burn-in-products-for-silicon-carbide-semiconductors/) and delivered $66.2M. Use **20/55/25** judgment weights (matching repo semiconductor-hardware peers): Base FY27 at $150M aligns with the 55% `aehr-fy27-revised-guide-dec26` forecast (~20% Bull plus the upper half of 55% Base), while 25% Bear preserves severe design-loss downside without over-weighting permanent cancellation after Q2 close. Preserve all original forecast registrations. Compare a temporary pause with a loss in §8.2.
- Peer context (Dec 2026): Teradyne (~18–21× Non-GAAP forward P/E, ~46% ROIC), FormFactor (~18–23×), Camtek (~16–19×, ~21% ROIC), Cohu (~17×), Onto (~13–21×). Because peer multiples are reported on a Non-GAAP total-equity basis (ex-SBC, ex-amortization, incl. net cash), our **17.55× Base / 24.89× Bull** taxed GAAP operating multiples translate to ~13.9× ex-cash / **17.3× total Non-GAAP P/E in Base** (on ~$2.44 Non-GAAP EPS) and ~20.9× ex-cash / **22.9× total Non-GAAP P/E in Bull** (on ~$5.09 Non-GAAP EPS) — aligned apples-to-apples with ATE peers while retaining a concentration discount to Teradyne and FormFactor in Base.

#### Incremental package capacity and paid attachments

The [second processor draws twice the power](https://www.aehr.com/2026/07/aehr-test-systems-reports-fiscal-2026-fourth-quarter-and-full-year-financial-results-with-record-quarterly-bookings-and-100-million-effective-backlog/) and the [customer forecasts higher ultimate volume](https://www.aehr.com/2026/11/aehr-test-systems-reports-record-first-quarter-fiscal-2027-revenue-of-33-0-million-raises-full-year-revenue-outlook-to-150-million-triple-fiscal-2026-revenue/). Cooling limits could reduce active positions and increase tool demand faster than shipments of chips. Verify powered positions, utilization and paid installations by design and site. Twice the power alone cannot establish the number of tools.

The [October order](https://www.aehr.com/2026/10/aehr-receives-follow-on-sonoma-production-orders-for-lead-hyperscale-customer-s-next-generation-ai-processor/) permits wafer, package or both screens. Multiply annual devices by the sum of package-only and dual shares, win rate and test hours. Divide by active positions × 8,760 hours × utilization and round up. Subtract qualified opening tools and prior additions net of retirements, flooring new orders at zero. The model pools interchangeable capacity. Check redeployment and upgrades before assigning new orders. Moving a design to wafer-only removes its package hours. Require a separate paid FOX order before increasing wafer sales.

**Calibration.** Assume 22 active positions, 75% utilization and 24 hours per package, or 6,022.5 tests per tool-year. The [product specification](https://www.aehr.com/solutions/packaged-parts-test-and-burn-in-solutions/) allows up to 88 positions. At 44 positions and 12 hours, each tool could handle four times as many devices. Assume 45% package-only plus 5% dual screening and Aehr wins moderated for multi-kW competition to 55% base and 62% bull. The dual share is included in wafer adoption. Use the same 23M/28M FY31 high-power AI processor pool for both screens, with 4-year power-obsolescence retirements of 0/0/20/45/70 tools over FY27–31 as thermal envelopes double across generations. Start with zero reusable spare tools. These remain calibrated assumptions; validate the opening fleet, retirements and throughput before changing weights.

| FY27–31 | Annual processor pool, millions | Retirements          | New Sonoma equivalents      | Installed additions |
| ------- | ------------------------------- | -------------------- | --------------------------- | ------------------: |
| Base    | 3.45 / 7.8 / 12.5 / 17.5 / 23.0 | 0 / 0 / 20 / 45 / 70 | 158 / 199 / 234 / 274 / 321 |               1,186 |
| Bull    | 3.1 / 7.6 / 13.5 / 20.5 / 28.0  | 0 / 0 / 20 / 45 / 70 | 160 / 232 / 323 / 406 / 456 |               1,577 |

Interim sales equal the remaining revenue budget plus new package systems and first fills. FY31 rebuilds all revenue lines. Bear uses its own recovery budget after a design loss.

**First fills and repeat orders.** [Note 7 and MD&A](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) combine wafer and package attachments. [Sonoma orders](https://www.aehr.com/2026/04/aehr-receives-record-41-million-production-order-from-lead-hyperscale-ai-customer-second-half-bookings-exceed-92-million/) include modules and sockets. [FOX orders](https://www.aehr.com/2026/08/aehr-receives-22-million-follow-on-order-for-ai-processor-wafer-level-burn-in-systems/) include aligners and contactors. Split the bundle once. Assume one initial $100k equivalent per Sonoma, nine per photonics or memory FOX and eighteen per power system. Dedicated AI and CPO WaferPaks are separate. FY31 base needs 546 initial and 445 repeat equivalents (991 total, $99.1M). Bull needs 834 initial and 445 repeat (1,279 total, $127.9M). Repeat equivalents are split 180/90/130/45 across package redesign, package wear, wafer redesign and wafer wear. Use blended margins until channel data exist. The [10-K](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) describes design lives of two to seven years. Look for [standalone follow-on orders](https://www.aehr.com/2026/07/aehr-receives-more-than-8-million-in-new-silicon-carbide-wafer-level-burn-in-orders-as-global-electric-vehicle-programs-accelerate/) before capitalizing repeat purchases.

#### Co-packaged optics and wafer burn-in

[OpenLight’s December order](https://openlightphotonics.com/newsroom/aehr-test-systems-receives-first-fox-xp-production-wafer-level-burn-in-order-from-openlight-photonics) covers one production FOX-XP with an initial set of WaferPaks for integrated-laser screening (installation April–June 2027); keep it in broad photonics demand. [NVIDIA’s Quantum-X and Spectrum-X designs](https://developer.nvidia.com/blog/how-industry-collaboration-fosters-nvidia-co-packaged-optics) use external laser modules — assign zero _integrated-laser PIC_ wafer demand to that route, while tracking external CW InP laser wafer stabilization inside broad photonics/ELS FOX demand rather than assuming zero laser-wafer screening TAM.

The [network capacity check](../../scripts/analysis/optical_constraints.py) gives 72M annual 1.6T CPO ends at 60M accelerators × 10 links × two ends × 6% CPO as an FY33 bull stress (half in base), excluding NPO and pluggables. [OpenLight’s 3.2T sample](https://openlightphotonics.com/newsroom/openlight-introduces-3-2t-dr8-silicon-photonics-pics-as-well-as-1-6t-dr8-lro-and-lpo-variants) and [Tower’s PH18DA schedule](https://towersemi.com/wp-content/uploads/2026/10/MPW-Schedule_External_10_20_2026-2.pdf) motivate one PIC per two ends on a 200 mm wafer (36 mm² die, `D_eff = 194 mm` → **749 gross / 561.75 good PICs per wafer** at 75% yield). Screening 90% of integrated-laser PICs with 50%/75% AEHR win rate and 24h/48h burn-in at 75% utilization across 9 slots gives 2,464 / 1,232 wafers/year per tool:

| FY  | Ends M base / bull | Integrated share base / bull | Cells needed base / bull | New bull cells | CPO WaferPaks | Bull sales included ($M) |
| --- | ------------------ | ---------------------------- | ------------------------ | -------------- | ------------- | ------------------------ |
| 27  | 0.25 / 0.5         | 0% / 0%                      | 0 / 0                    | 0              | 0             | 0.0                      |
| 28  | 1 / 2              | 1% / 3%                      | 0.002 / 0.029            | 0              | 0             | 0.0                      |
| 29  | 3 / 6              | 2% / 6%                      | 0.010 / 0.176            | 0              | 0             | 0.0                      |
| 30  | 7 / 14             | 3% / 12%                     | 0.034 / 0.819            | 0              | 0             | 0.0                      |
| 31  | 14 / 28            | 5% / 20%                     | 0.114 / 2.731            | 3              | 36            | 12.6                     |
| 32  | 24 / 48            | 7% / 25%                     | 0.273 / 5.853            | 3              | 27            | 11.7                     |
| 33  | 36 / 72            | 10% / 30%                    | 0.585 / 10.535           | 5              | 45            | 19.5                     |

With `shared = 1` (OpenLight site) and `siteBuffer = 1` in FY31+ Bull, Bull buys 3 dedicated CPO FOX-XP tools ($9.0M) and 36 CPO WaferPaks ($3.6M = $12.6M total, 2.2% of $560.15M FY31 Bull revenue); Base and Bear buy zero dedicated cells. Eight effective slots raise FY31 Bull load to 3.07 cells (4 tools); 300 mm migration (`1,332` good PICs/wafer) drops load to 1.15 cells (2 tools).

#### Five-year market for CPO production burn-in

The [equipment model](../../scripts/analysis/cpo_burn_in.py) estimates **$72.12M of worldwide spending over calendar 2027–31**, reaching $32.27M in 2031. It covers new laser screening capacity, wafer systems and contactors. It excludes pluggables, near-package optics, optical alignment, routine functional tests, qualification studies, final module and switch testing, and outsourced testing fees. Existing non-CPO capacity could absorb some of the modeled demand.

| Calendar year  | 1.6T endpoints M | External laser equipment $M | Wafer tools and contactors $M |  Total $M |
| -------------- | ---------------: | --------------------------: | ----------------------------: | --------: |
| 2027           |             1.49 |                        1.93 |                          0.02 |      1.95 |
| 2028           |             4.76 |                        5.21 |                          0.14 |      5.34 |
| 2029           |            11.90 |                       10.95 |                          0.62 |     11.57 |
| 2030           |            25.00 |                       18.96 |                          2.02 |     20.98 |
| 2031           |            45.24 |                       28.22 |                          4.05 |     32.27 |
| **Five years** |        **88.39** |                   **65.26** |                      **6.86** | **72.12** |

**Port speed determines the workload.** [Cignal AI](https://cignal.ai/2026/04/cpo-and-elsfp-1q26-update/) sees potential for over 25M CPO ports annually by 2030. The public summary leaves their speed mix open. Use 25M ports averaging 1.6T, with no further doubling for link ends. At 800G or 3.2T the same port count represents 12.5M or 50M equivalent ends. Scale the FY27–32 bull volume curve above by selected 2030 ends divided by 21M, the average of FY30 and FY31. Average each adjacent pair of fiscal workloads to estimate a calendar year. Assume zero FY26 and half of FY27 capacity at the CY26 starting point. FY32 enters the CY31 market estimate only. Aehr valuation stops in June 2031.

**External laser sources (ELS) account for 90.5% of central spending.** [NVIDIA](https://developer.nvidia.com/blog/how-industry-collaboration-fosters-nvidia-co-packaged-optics/) describes eight lasers serving 32 transmit lanes at 200G each, equivalent to two lasers per 1.6T end. [Lumentum](https://www.lumentum.com/en/products/data-center/cw-lasers/uhp-lasers-cpo) describes multiple optical engines sharing an external source. Multiply externally lit ends by two lasers, 90% screening and 24 hours, then divide by 6,570 available hours per channel. Price newly required channels at an assumed $250 each. A [2,048-device production rack](https://www.yelo.co.uk/index.php/products/laser-diode-testing/laser-diode-burn-in/y1000p-low-power-laser-diode-burn-in-system) illustrates the scale. Its implied $512k cost, applicability to high-power CPO lasers and production test time are unverified. At $125–500 per channel, five-year total spending spans **$39.49M–$137.38M**. Aehr needs a paid win beyond its $30M base or $42M bull broad photonics equipment line for this price sensitivity to affect valuation.

**The larger upside for Aehr is a separate screen on the PIC itself.** The central industry estimate assumes 10% integrated lasers in FY31 and 24 hours per wafer. Integrated shares in FY27–32 are 0%, 1.5%, 3%, 6%, 10% and 12.5%. Use the die yield above, 90% screening, 75% utilization and [nine parallel blades](https://www.aehr.com/2026/08/aehr-test-systems-expands-silicon-photonics-production-momentum-with-follow-on-production-order-from-lead-customer/). Count capacity added above the installed fleet at $3M per tool plus nine $100k contactors. Allow one extra contactor set per four opening tools annually. Industry capacity is pooled before vendor share. The upside cases add wafer testing on some externally lit engines only if customers also pay to screen that distinct component. See §8.2 for the order and valuation implications.

### 4.2 Bull Case – Multiple production wins

- JSON mapping — `prob`: 0.20, `growth.epsCagr`: 0.539918, `valuation.exitPe`: 24.886771, `valuation.exitCashPerShare`: 9.667019

Multi-hyperscaler AI WLBI conversion (34 FY31 FOX-XP tools, $102M + $68.85M high-power WaferPaks, conditional on production validation and paid orders, with no revenue attributed to board affiliations) plus Photonics/ELS ($42M), CPO ($12.6M), Power SiC+GaN ($20M), and Memory HBM/NAND ($24M) lift FY31 revenue to **$560.15M** with Sonoma moderated to 456 equivalents ($136.8M, 24.4% of sales, 38.0/month within existing >40/month Fremont + subcontractor capacity) under Advantest 6037 / Teradyne Titan HP competition and WLBI overlap. Contactor mix stays 35.8%, supporting 50.0% GAAP gross margin. The price-consistent equity replacement budget reaches $26.5M/yr against $21.5M GAAP SBC (~1.23× on rising share prices), with 70% IRC §83(h) cash tax deductibility on the vesting spread ($3.06M cumulative). Verify actual dilution.

| FY  | Sales  | GM    | Cash OpEx | GAAP OpEx | SBC (GAAP/Cash) | Capex | ΔWC | EPS   | Shield | End cash |
| --- | ------ | ----- | --------- | --------- | --------------- | ----- | --- | ----- | ------ | -------- |
| 27  | 162.00 | 47.5% | 33.0      | 42.60     | 9.0 / 11.0      | 5.0   | 27  | 0.769 | 7.43   | 118.06   |
| 28  | 244.80 | 48.5% | 44.0      | 56.35     | 11.5 / 14.0     | 8.5   | 22  | 1.396 | 12.07  | 151.89   |
| 29  | 335.20 | 49.0% | 57.0      | 72.65     | 14.5 / 18.0     | 11.5  | 24  | 2.049 | 0.00   | 191.96   |
| 30  | 452.40 | 49.5% | 72.0      | 91.45     | 18.0 / 22.5     | 14.5  | 27  | 2.964 | 0.00   | 258.37   |
| 31  | 560.15 | 50.0% | 88.0      | 111.35    | 21.5 / 26.5     | 17.5  | 30  | 3.775 | 0.00   | 349.04   |

The Q2 FY27–FY31 operating owner flows total $220.17M including the $19.50M NOL shield and $3.06M IRC §83(h) benefit. Opening cash plus those flows and $23.97M after-tax interest less a $25M reserve leaves $324.04M accessible ($9.67/share). An eight-year fade starting at 18% to 4% growth at 10.0% cost of equity and 45% incremental ROIC gives 24.89× operating P/E ($93.95 operating value) plus $9.67 cash, or **$103.62** terminal equity per share (distribution owner DCF **$68.43**).

### 4.3 Base Case – Measured AI deployments

- JSON mapping — `prob`: 0.55, `growth.epsCagr`: 0.327855, `valuation.exitPe`: 17.553602, `valuation.exitCashPerShare`: 8.321621

FY31 revenue reaches **$332.75M** (321 Sonoma = $96.3M; 13 physical AI WLBI FOX = $39M + 189 AI WaferPaks = $28.35M; 10 Photonics/ELS FOX = $30M; 6 Power WLBI = $12M; 3 Memory WLBI = $9M; 991 other contactors = $99.1M; 950 service = $19M). A six-year fade starting at 11% to 3.5% perpetual growth at 10.0% required return and 40% incremental ROIC gives 17.55× operating P/E ($34.02 operating value) plus $8.32 excess cash ($298.94M less $20M reserve) = **$42.34** terminal equity per share. Discounting retained equity at 10.0% yields **$27.57** today.

For comparison, distributing excess cash immediately (December opening estimate $108.37M before the $20M reserve) and discounting subsequent operating owner flows ($5.354M, $29.806M, $37.321M, $44.513M and $51.165M at 0.5–4.5 years) plus the same $34.02 operating exit yields **$28.54** (`ownerDcf`). Raising the required return to 11.0% gives **$24.57** distributed or **$23.49** retained.

### 4.4 Bear Case – Design loss and downturn

- JSON mapping — `prob`: 0.25, `growth.epsCagr`: -0.259134, `valuation.exitPe`: 10.000000, `valuation.exitCashPerShare`: 2.745082

After Q1, multi-kW SLT competition and Semight China erosion trigger a design loss: remaining FY27 runs at a $65M annual sales rate (total FY27 ~$81.8M, reflecting Q1 actuals and closed Q2) and FY28–FY29 drop to $60M at 33% gross margin. Only $48.75M of FY27 revenue remains after Q1, at most 44.6% of effective backlog. Look for cancellations, a lost design or a concentrated collection failure before extrapolating a temporary pause. Post-ramp cash OpEx stays sticky at $28M through FY29 while downturn SBC resets to $4.0M/yr in FY28–31 (matching FY25's $3.7M actual RSU expense on a depressed share price), burning cash from $104.9M down to an **$88.11M** FY29 trough. Crucially, collapsing sales collect hyperscaler accounts receivable ($26.63M balance with $0 credit-loss allowance) — releasing $6M in Q2–Q4 FY27 (`wcM = −8` annualized) and $2M in FY28 — and operating losses shield MMF interest income from cash tax in FY27–FY29 (`cash_path`), rather than draining WC or taxing interest during losses (`impairmentM = 0`).

| FY  | Sales | Cash OpEx | GAAP OpEx | SBC (GAAP/Cash) | ΔWC    | EBIT   | EPS    | Owner FCF | End cash |
| --- | ----- | --------- | --------- | --------------- | ------ | ------ | ------ | --------- | -------- |
| 27  | 81.76 | 28.0 (3Q) | 34.65(3Q) | 6.38 / 8.97     | −8(3Q) | −3.85  | −0.115 | −8.33     | 104.15   |
| 28  | 60.0  | 28.0      | 32.85     | 4 / 4           | −2.0   | −13.05 | −0.389 | −6.88     | 97.27    |
| 29  | 60.0  | 28.0      | 32.85     | 4 / 4           | 0.0    | −13.05 | −0.389 | −9.16     | 88.11    |
| 30  | 82.0  | 22.5      | 27.35     | 4 / 4           | 4.0    | 6.27   | 0.140  | 4.91      | 93.02    |
| 31  | 82.0  | 22.5      | 27.35     | 4 / 4           | 0.0    | 6.27   | 0.140  | 9.00      | 102.02   |

Recovery reaches $82.0M (80 Sonoma, 4 photonics FOX, 2 ex-China power WLBI, 360 contactors, 300 service; 0 incremental AI WLBI/CPO/memory) at 41% gross margin after restructuring cash OpEx to $22.5M (GAAP OpEx $27.35M, still +22% above FY24's $22.4M pre-Incal level). Zero-growth 100% payout at 10.0% (10.00× cyclical trough P/E, matching small-cap peer PLAB) values operations at $1.40/share; excess cash ($102.02M less $10M proportional reserve) adds $2.75/share for **$4.15** total ($139M market cap, +$37M positive EV = 0.45× EV/Sales, ~0.73× tangible book) — avoiding a negative-EV below-cash valuation while still modeling a −91.8% crash from spot.

**No-cut stress.** Holding cash OpEx at $28M in FY30–31 cuts EBIT to $0.77M and ending cash to $90.91M ($2.59/share going-concern); the explicit **$25M** realizable-NWC orderly liquidation floor (`nwcRecoveryM`, ~42% net recovery on ~$60M ex-cash NWC after closure costs) binds at $115.91M (**$3.46/share**).

The [10-Q cash flow statement](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) bridges $112.308M of unrestricted June cash to $104.902M at September 25 after $3.103M negative FCF, $4.298M net financing outflow ($4.474M RSU tax withholdings, +$0.337M employee stock plans, −$0.161M offering fees), and $5k FX ($150k restricted excluded throughout).

## 5. Quantitative Summary & Model Check

### 5.1 Interpretation vs benchmark and hurdle

See the dated reconciliation in §8.2. Hold sizing pending cash conversion, capacity evidence and credible forecast coverage.

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Current: 0 shares (watchlist). Max allowed on entry: 5% (`probation_watchlist` discretionary cap due to small-cap concentration; Kelly currently 0%).
- Entry requires realized positive full-year reported OCF less PP&E **and** positive owner FCF after SBC, plus a fresh hurdle and sizing review. Although the FY27 base model projects +$13.31M reported FCF and +$2.81M owner FCF after $10.5M cash SBC, Q1 actual OCF was −$3.054M (−$7.577M after capex and RSU withholdings), so `preferences.researchHold` remains set until actual cash conversion, production evidence and the paid follow-on review clear. A cheaper quote alone cannot authorize initiation.
- Add rule: raise toward scaled-Kelly sizing only after concentration, cash-conversion, and second-supplier predictions resolve favorably.
- Kill rule: thesis-kill triggers in §3.2 end coverage of the long thesis entirely.

### 6.2 Liquidity & execution

- Small-cap, high-beta trading can produce violent moves in both directions; check live pipeline metrics before execution, stagger any entry, and never chase post-earnings spikes.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

Review January 31, 2027 and again on Q2 results (calendar estimate February 4). Check the Taiwan installation and validation, then require a disclosed multi-system volume order and a separate paid reorder. Preserve the original pilot-inclusive prediction. Assign 30% to a public volume order by June 2028 and 20% to a public reorder by June 2029. These disclosure forecasts are separate from scenario weights. Treat follow-ons and revisions for one event as related observations when scoring.

- Q2–Q4 revenue vs the **$38.998M quarterly average** required to reach $150M after Q1; nine-month revenue below ~$105M would require >$45M in Q4.
- Follow each booking through acceptance, payment and any cancellation. The [proxy](https://www.sec.gov/Archives/edgar/data/1040470/000165495426008222/aehr_def14a.htm) reports $433,557 in FY26 package executive booking commissions, accrued at booking and paid the next month. The incentive precedes collections.
- Customer count >10% and top-customer share in each 10-K/10-Q; Q1 Customer A/B were 47.5%/25.1%, so A must supply at most 25.1% of remaining FY27 base/guided revenue to stay within 30% for FY27. Track end customers separately from assembly partners. A second chip can increase concentration.
- Gross-margin durability after Q1's 47.5% GAAP / 48.5% non-GAAP recovery.
- Q2–Q4 owner FCF must exceed $7.577M to offset Q1. Base projects +$2.81M full-year owner FCF on $5.0M capex, $25.0M ΔWC, and $10.5M cash SBC; the registered 40% positive-owner-FCF forecast preserves cautious working-capital slippage risk (above $27.81M ΔWC or $7.81M capex flips the year negative). Q1 cash capex was $0.049M (vs. $2.065M [FY26 capex](https://www.aehr.com/2026/07/aehr-test-systems-reports-fiscal-2026-fourth-quarter-and-full-year-financial-results-with-record-quarterly-bookings-and-100-million-effective-backlog/)). Separate collections from supplier financing ($6.23M payables support), deferred revenue ($1.275M) and inventory conversion. Raw materials and subassemblies accounted for 86% of the inventory increase. Track cash after withholding separately from the modeled cost of replacing all equity awards.
- Second-supplier FOX-XP installation, validation, and any HVM production order.
- The prior ATM was exhausted. The new [automatic shelf](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006922/aehr_s3asr.htm) became effective July 27, correcting the August date in the original seed. The [EDGAR index](https://data.sec.gov/submissions/CIK0001040470.json) reviewed through December 3 showed no later 424B5. Look for supplements and model issuance price, net proceeds and share count together. Raising equity above intrinsic value can improve value per share.

### 7.2 Scenario update triggers

- Check OpenLight installation by June 2027. Resolve the 15% public CPO production order prediction by June 30, 2030 (ahead of modeled FY31 shipments). Exclude evaluations and generic photonics orders. Without such disclosure, revisit the bull mix and remove the three FY31 CPO tool sales if cumulative qualified load stays at or below one cell. Require evidence of new tools and paid initial/design-set contactors before adding sales above plan.
- At the central volume, integrated designs alone need over 18.45% share in FY31 to exhaust one shared cell at base throughput and win rate. Check laser channels per port, wafer duration and paid redesigns. Raise CPO sales on qualified production orders above the photonics budget. Retire the extra PIC cases if customers confirm laser-only screening. Keep those signals separate from the registered integrated-laser prediction.
- Check the second processor’s share of package tests and powered positions per system at each print. Separate new deliveries from upgrades and tools released by the first program. Track both FOX and Sonoma orders by design to distinguish additional testing from substitution. See §8.2 for the FY28 sales thresholds.
- Toward Bull: second AI supplier HVM production order; HBM/memory WLBI win; SiC orders from a second device maker; FY2028 guide consistent with the Bull path; strong cash conversion. The FY2027 guide raise fired, but was insufficient alone to raise Bull probability.
- Toward Bear: official FY2027 guide cut; nine-month revenue below ~$105M without identified Q4 coverage; backlog decline QoQ; lead-customer pause/insourcing; persistent negative cash conversion; new dilution without per-share earnings momentum.
- Base needs $39.00M quarterly after Q1 (matching the $150M guide). Reopen downside below 45% FY27 gross margin, $45M contactors or nonpositive reported FCF. Reassess upside on production qualification plus two quarters above $39M with positive FCF.

---

## 8. Evidence Log & Updates

Append-only log. Machine-readable records: `valuation/evidence/AEHR.jsonl`.

### 8.1 Initial scenario evidence seed (2026-10-12, folded from retired `docs/thesis/AEHR/`)

Source: `docs/research/tickers/aehr-initial-thesis.md` (2026-10-12).

- **Bull seed:**
    - Backlog $80.6M at FYE2026 vs $15.2M prior (5.3×); record Q4 bookings $60.7M; effective backlog $100.6M. [Q4 FY2026 release, 2026-07-14](https://www.aehr.com/2026/07/aehr-test-systems-reports-fiscal-2026-fourth-quarter-and-full-year-financial-results-with-record-quarterly-bookings-and-100-million-effective-backlog/)
    - FY2027 guidance $130–150M revenue, 18–22% non-GAAP net margin. [same release]
    - AI order cadence: $41M Sonoma follow-on (2026-04-16); ~$22M AI WLBI follow-on (~2026-08-12); ~$6M Sonoma follow-on for a second AI processor with CY2027 OSAT ramp (2026-10-07). [aehr.com newsroom](https://www.aehr.com/2026/10/aehr-receives-follow-on-sonoma-production-orders-for-lead-hyperscale-customer-s-next-generation-ai-processor/)
    - WLBI benchmark with "a major supplier of AI accelerators, CPUs, and network processors" exceeded expectations; pilot interest expressed. [Q4 FY2026 release]
    - Diversification: top customer 67.3% → 26.3% (FY2024→FY2026); three customers >10%. [10-K FY2026, Item 1](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) — confirm-pass verified.
    - Silicon photonics: new "global leader in networking" customer (2026-03-31) plus follow-on orders Jun/Jul/Aug 2026.
    - SiC demand recovering: 17.2% SiC attach in Q1 2026 EV inverters; 800V vehicles +21% YoY. [PCIM/TrendForce, 2026-07-29](https://news.pcim.mesago.com/sic-vs-gan-in-2026-and-beyond-a-947d5edd20f5b5a7f22b8fbecd6f9ec3/)
    - Cash $116.4M, no debt. [10-K FY2026, Item 8] — confirm-pass verified.
- **Base seed:**
    - FY2026 revenue $50.0M (GAAP EPS −$0.23) with mix rotated: wafer-level 63% vs 98% in FY2024; package-level (Incal) 37%. [10-K FY2026](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) — confirm-pass verified.
    - FY2027 guide is backed by booked orders ($100.6M effective backlog), so "meets guide then decelerates" is the modal path, not a stretch.
    - SiC overcapacity expected to persist until 2027–2028 (Yole: ~50% substrate utilization 2025); recovery is a slow leg, not a 2026 driver. [PCIM, 2026-07-29](https://news.pcim.mesago.com/sic-vs-gan-in-2026-and-beyond-a-947d5edd20f5b5a7f22b8fbecd6f9ec3/)
    - Growth stays concentrated: AI exposure currently rides on one lead hyperscale customer (identity undisclosed).
    - Gross margin recovery expected with volume but not to the FY2024 49.1% peak near-term (tariffs, mix, new subcontractor ramp).
    - Management expects "a return to profitability in fiscal 2027" (goodwill-impairment assessment language). [10-K FY2026, Item 7]
- **Bear seed:**
    - Valuation pre-pays the bull case: ~90× guided FY2027 non-GAAP EPS, ~55× trailing P/S, +244.8% over 52 weeks, beta 3.48, 16% short interest. [stockanalysis.com, 2026-10-12](https://stockanalysis.com/stocks/aehr/statistics/)
    - Backlog is cancellable: "most customer purchase orders are subject to cancellation or rescheduling … with limited penalties, and … backlog at any particular date is not necessarily indicative of actual sales." [10-K FY2026, Item 1A] — confirm-pass verified (backlog figures).
    - Category risk stated by the company: decreasing device failure rates or a shift to sampling (vs 100% burn-in) reduce demand. [10-K FY2026, Item 1A]
    - Two consecutive GAAP-loss years (FY2025 −$0.13, FY2026 −$0.23); revenue fell in both years; gross margin 49.1% → 35.3%. [10-K FY2026]
    - Cash is dilution-funded: +$97.2M FY2026 financing from ATM sales ($25.89 → $73.87); $100M shelf fully utilized; new S-3 filed Aug 2026 (terms unverified). [10-K FY2026, Note 10]
    - SiC glut could persist past 2028; Chinese substrate price war (~$400/6-inch) pressures the whole chain. [PCIM/Yole, 2026-07-29]
    - History shows speed of reversal: EV/power revenue fell from 92% to 17% of total in two years.
    - Governance watch: severance paid "due to the passing of an officer" (unnamed); securities class action stayed pending Lucid litigation; CEO ~40k-share sale Aug 2026 (Form 4, secondary source — unverified).

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-28 – What would justify the December 24 close?

**WATCH. Keep the research hold.** The $50.70 close exceeded the probability-weighted value of $33.93 at 6.5%. Even if Bear falls from 25% to zero and Bull and Base absorb its weight in proportion, the result is $44.20. The quote needs a larger payoff or a different mix of production wins.

| Return required | Present value | Implied Bear weight | Implied Base EPS growth | Implied Base operating P/E |
| --------------- | ------------: | ------------------: | ----------------------: | -------------------------: |
| 6.5%            |        $33.93 |              −15.8% |                   58.0% |                     38.44× |
| 12%             |        $27.05 |              −47.2% |                   70.8% |                     54.50× |

Each column solves for one change over 4.5 years. Negative weights are infeasible. At the existing 17.55× multiple and $8.32 cash credit, Base needs $4.24 of FY31 taxed operating EPS to match the quote at 6.5%. That takes roughly $729M of sales at the modeled 19.52% after-tax operating margin, above even Bull's $560M. At Base sales of $332.75M it requires a 42.75% after-tax operating margin, or 57.0% before tax, above the 48% gross margin.

- **Test the ramp.** The [November outlook](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009385/aehr_ex991.htm) leaves $116.993M after Q1 to reach $150M. If 85% of the $109.3M effective backlog ships and earns revenue by June 25, another $24.09M must convert. November's figure already includes $8.4M booked after quarter-end. The $127M calibration uses July's $140M midpoint and three earlier years. The current outlook is $150M. The [December 1 OpenLight order](https://www.aehr.com/2026/12/aehr-test-systems-receives-first-fox-xp-production-wafer-level-burn-in-order-from-openlight-photonics/) covers one production cell and its initial contacts. No price or repeat order was disclosed.
- **Count the second processor once.** Base already increases annual Sonoma shipments from 158 to 199 equivalents. At $0.30M plus one $0.10M kit each, that adds $16.4M in FY28. Qualification alone does not establish another $16M beyond this increase. Look for additional paid systems after reuse. Check Q2 sales against $39M, orders against shipments and collections against the [September filing](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm). The two largest customers supplied 72.6% of Q1 sales. Receivables and inventory absorbed $19.72M before offsets.
- **Separate recovery from durable growth.** Annualized Q1 taxed operating EPS of $0.541 grows 32.8% annually to $1.94, but FY30–31 growth is 10.8%. Extending the recovery rate into the terminal period would capitalize the same expansion twice. A two-, six- or ten-year fade from 11% growth at 40% incremental return gives 15.83×, 17.55× or 19.24×. The 38.44× case requires the operating discount rate to fall from 10% to about 6.56% at six years. Revisit duration when a replacement cycle shows retention, pricing and returns after investment.
- **Check the historical alternative.** The [fiscal series](../../valuation/pe-history/AEHR.json) starts in FY1998 because the August 1997 IPO followed that year's fiscal close. Only nine of 29 years have positive diluted GAAP EPS. Their median is 24.65×. Comparing total equity to operating EPS gives 27.45×, 21.85× and 29.57× in Bull, Base and Bear. Only Bear exceeds its historical boundary. Moving it to the median reduces fair value by $0.13 to $33.80. Its $2.75 of accessible cash accounts for most of the ratio on $0.14 of earnings. Retain the separate cash calculation pending collections and inventory recovery. Historical net EPS includes financing and tax effects, including the FY24 tax benefit.

Recheck by January 31, 2027. Require positive full-year free cash flow both before and after stock compensation, repeat orders and renewed underwriting before sizing. The official call replay requires registration. Call-only claims remain unverified.

#### 2026-12-26 – How much CPO spending reaches Aehr?

**A higher port forecast adds about $0.08 per share to the 12% hurdle price.** A second paid test on externally lit PICs matters more. The high-intensity sensitivity adds $1.43 per share. Keep the existing reference and research hold pending evidence of customer test times, spare capacity and repeat orders.

Run `python -m scripts.analysis.burn_in_stress` using the [valuation model](../../scripts/analysis/burn_in_stress.py). The first column of amounts is cumulative industry spending under the market assumptions in §4.1. The next two columns are annual Aehr sales assigned to CPO in the respective operating scenarios. Prices use unrounded inputs.

| Scenario              | CY27–31 TAM $M | FY31 base sales $M | FY31 bull sales $M | Bull exit | Value at 6.5% | 12% hurdle | Guarded price |
| --------------------- | -------------: | -----------------: | -----------------: | --------: | ------------: | ---------: | ------------: |
| Existing forecast     |              — |               0.00 |              12.60 |   $103.62 |        $33.93 |     $27.05 |        $21.34 |
| 800G average port     |          36.06 |               0.00 |               8.70 |   $102.99 |        $33.84 |     $26.98 |        $21.31 |
| Central, 1.6T         |          72.12 |               0.00 |              16.50 |   $104.24 |        $34.03 |     $27.13 |        $21.37 |
| 3.2T average port     |         144.24 |               0.00 |              19.50 |   $104.77 |        $34.11 |     $27.19 |        $21.39 |
| 10% net ELS win       |          72.12 |               2.55 |              18.47 |   $104.57 |        $34.20 |     $27.26 |        $21.46 |
| Broader PIC screening |         132.29 |              11.70 |              19.50 |   $104.83 |        $34.68 |     $27.65 |        $21.77 |
| High intensity        |         199.31 |              23.40 |              39.00 |   $108.06 |        $35.73 |     $28.48 |        $22.27 |

- **Translate the market into orders.** Apply the same volume curve to both states. Keep 5%/20% FY31 integrated shares, 24/48 hours and 50%/75% win rates in base/bull for the central case. Scale each integrated share through time in proportion to the industry path. At 33.33M FY31 equivalent ends, base needs 0.27 cells and bull needs 3.25. The shared cell absorbs base demand. Once its capacity is exhausted, round up, add one spare, deduct the shared cell and earlier purchases, and charge one design set at first expansion. Central bull buys four tools and 45 cards. Only **$3.90M** is incremental to the three tools and 36 cards already modeled.
- **Reconcile the apparent mismatch.** The $6.86M central wafer market uses 10% integration and 24 hours. Bull doubles both assumptions. At those settings the five-year industry wafer opportunity is **$27.42M** before capture. Site spares, whole orders and dedicated contactors also affect purchase timing. Calendar spending and fiscal orders need not coincide.
- **Test the upside separately.** Apply 10% net ELS capture only to incremental channel spending beyond the existing photonics budget, with half of FY27 remaining. Broader PIC screening assumes 48 hours in both states and a separate paid screen for half of externally lit PICs. High intensity also moves from two 1.6T ends per PIC to one. Both PIC cases assume zero incremental ELS capture. High-intensity bull buys 0/2/2/6/10 new cells over FY27–31, so just ten of the twenty systems enter FY31 revenue.
- **Reprice the cash flows.** Replace the dedicated FY31 tool and contactor lines once. Apply 30% incremental EBIT margin, 5% capex and 40% working capital on changes in incremental sales. Recompute shield usage, interest and cash each year. Preserve bear, 20/55/25 weights, shares, multiples and 4.5 years. Capitalizing FY31 earnings assumes sustainable demand. For comparison, zero CPO volume under these variable costs gives a $26.81 hurdle. The fixed-cost removal test gives $26.61.

#### 2026-12-26 – What would make the long work?

**The best near-term opportunity is a surprise in tools per chip.** Our $214.6M FY28 base sits 6.7% below the [four-analyst sales mean](../../data/analysis/AEHR.json) of $229.90M (while Bull reaches $244.8M, +6.5% above consensus). At unchanged chip volumes, fewer devices running simultaneously on each high-power system could lift base from $214.6M to **$285.8M** (+24.3% above consensus). A larger investment return needs repeat business or higher demand for screening before assembly. Run `python -m scripts.analysis.burn_in_stress` for the comparisons below.

**Can two processor generations overlap?** Aehr [expected parallel deployments](https://www.aehr.com/2026/02/aehr-secures-key-ai-production-burn-in-win-with-initial-order-of-sonoma-systems-for-lead-hyperscale-customers-next-generation-ai-asic-processors/), [received follow-on orders](https://www.aehr.com/2026/10/aehr-receives-follow-on-sonoma-production-orders-for-lead-hyperscale-customer-s-next-generation-ai-processor/) and [reported qualification plus more than twelve monthly first-program shipments](https://www.aehr.com/2026/11/aehr-test-systems-reports-record-first-quarter-fiscal-2027-revenue-of-33-0-million-raises-full-year-revenue-outlook-to-150-million-triple-fiscal-2026-revenue/). [Fremont infrastructure](https://www.aehr.com/wp-content/company-presentation/2026/AEHR-June-2026-Company-Presentation.pdf#page=3) supports up to 20 package systems a month. The [contract facility](https://www.aehr.com/2026/04/aehr-receives-record-41-million-production-order-from-lead-hyperscale-ai-customer-second-half-bookings-exceed-92-million/) adds capacity for over 20. Check staffing, configuration and actual throughput at both sites.

FY28 base requires 356.16 tool equivalents before rounding at 22 powered positions. At second-program share `m` of won tests and `p` simultaneous positions on that program, multiply by `(1 − m) + m × 22/p`. Round the pooled requirement up and deduct 158 FY27 additions. Apply $0.30M per new system plus $0.10M per first fill to the $135.0M remaining budget. Hold mix at 50% from FY28 and keep all other package assumptions in §4.1. [Twice the power](https://www.aehr.com/2026/07/aehr-test-systems-reports-fiscal-2026-fourth-quarter-and-full-year-financial-results-with-record-quarterly-bookings-and-100-million-effective-backlog/) motivates testing 11 positions under a fixed power budget. Actual parallelism is undisclosed.

| Second design positions | Base FY28 new Sonoma | Base FY28 sales | vs Street | Bull FY28 sales |
| ----------------------- | -------------------: | --------------: | --------: | --------------: |
| 44                      |                  110 |         $179.0M |    −22.1% |         $205.6M |
| 22                      |                  199 |         $214.6M |     −6.7% |         $244.8M |
| 16                      |                  265 |         $241.0M |     +4.8% |         $274.0M |
| 11                      |                  377 |         $285.8M |    +24.3% |         $322.8M |

At base volumes and pricing, beating consensus takes **238 new units**. At 11 positions that requires the second program to account for more than 10.90% of tests. At 377 units, 30% incremental EBIT margin, 25% tax and 33.52M shares, FY28 operating EPS rises from $1.154 to **$1.63**. Keep non-GAAP consensus EPS separate. Three announcements total 20 systems ([six](https://www.aehr.com/2024/09/aehr-secures-first-multisystem-orders-for-sonoma-ultra-high-power-systems-to-support-volume-production-test-and-burn-in-of-ai-processors/), [eight](https://www.aehr.com/2025/07/aehr-strengthens-ai-market-share-with-additional-orders-for-sonoma-production-test-and-burn-in-systems/), [six more](https://www.aehr.com/2025/08/major-hyperscaler-expands-ai-processor-production-capacity-with-additional-aehr-test-package-level-test-and-burn-in-systems/)). If all 20 become reusable for the first time in FY28, 357 new systems yield **$277.8M**. Verify site, configuration and spare hours. Never subtract tools already credited in FY27.

A second route at 24 Sonoma per month gives $250.2M base. Two extra fully configured FOX cells at $4.35M each bring it to **$258.9M**. At 18 per month with no extra FOX, sales reach $221.4M. Replace planned package deliveries in each comparison. Count FOX cells only above the remaining budget and upon [transfer of control](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm), generally shipment or delivery. Exclude evaluation units and avoid adding disclosed orders already in backlog.

**What would a customer pay to protect an expensive package?** [NVIDIA describes two reticle-sized dies](https://www.nvidia.com/en-us/data-center/technologies/blackwell-architecture/) and [up to 288 GB of HBM4 on Rubin](https://developer.nvidia.com/blog/inside-the-nvidia-rubin-platform-six-new-chips-one-ai-supercomputer/). These are architecture examples only. Aehr reports a [lead customer moving to all-wafer burn-in](https://www.aehr.com/2026/07/aehr-test-systems-reports-fiscal-2026-fourth-quarter-and-full-year-financial-results-with-record-quarterly-bookings-and-100-million-effective-backlog/) and [a $22M follow-on order](https://www.aehr.com/2026/08/aehr-receives-22-million-follow-on-order-for-ai-processor-wafer-level-burn-in-systems/). The [ISE Labs partnership](https://www.aehr.com/2025/11/aehr-test-systems-and-ise-labs-announce-partnership-on-wafer-level-test-and-burn-in-for-high-performance-computing-and-artificial-intelligence-processors/) offers a route from qualification to additional designs. Measure failures caught **incrementally** after alternatives such as [Teradyne and TEL screening](https://investors.teradyne.com/news-events/press-releases/detail/443/teradyne-introduces-integrated-test-solution-for-ai-and-data-center-devices-in-collaboration-with-tokyo-electron).

At 24 hours one cell screens 67,753 dual-die package equivalents per year. Finance the $4.35M initial purchase over five years at 10%, add a $1.35M design set every two years on average and allow $10 per package for operations and false rejects. This illustrative cost is **$36.90 per package**. With $10,000 avoidable loss per failed assembly, preventing 37 failures per 10,000 covers the screen. At 36 hours, cost is $50.35 and the threshold rises to 51. Halving or doubling the loss to $5,000 or $20,000 changes the latter threshold to 101 or 26. Validate net scrap after salvage, extra touchdowns, qualification time and true rejects with the assembly partner. [Aehr's 2–48 hours](https://www.aehr.com/wp-content/company-presentation/2026/AEHR-June-2026-Company-Presentation.pdf#page=16) is a general production range. Its 1,000-hour qualification test has different economics.

**Which wins change the investment return?** The table shows FY31 bull sales and terminal equity per share at the December $50.70 snapshot. The final two columns reprice both base and bull at unchanged 20/55/25 weights with bear held fixed. The mean price targets 12%. The guarded price also requires 6.5% geometric growth.

| Operating path                                | Bull FY31 sales | Bull exit | Bull CAGR | Mean price | Guarded price |
| --------------------------------------------- | --------------: | --------: | --------: | ---------: | ------------: |
| 12h wafer screen                              |         $476.8M |    $89.96 |    13.59% |     $24.21 |        $19.74 |
| Reference, 24h                                |         $560.2M |   $103.62 |    17.22% |     $27.05 |        $21.34 |
| 11 package positions on second design         |         $637.4M |   $117.09 |    20.44% |     $30.79 |        $23.64 |
| 48h from FY30 or double wafer adoption at 24h |         $724.0M |   $130.45 |    23.37% |     $32.64 |        $24.35 |
| Double adoption, 16 package positions         |         $752.8M |   $135.48 |    24.41% |     $34.05 |        $25.19 |
| Double adoption, 11 package positions         |         $801.2M |   $143.92 |    26.09% |     $36.38 |        $26.56 |
| Double adoption, 36h, replaces package tests  |         $795.2M |   $141.63 |    25.64% |     $35.17 |        $25.73 |
| Double adoption, 36h, retains package tests   |         $886.4M |   $157.06 |    28.57% |     $38.20 |        $27.22 |
| Same, with longer growth after FY31           |         $886.4M |   $252.08 |    42.82% |     $67.54 |        $43.30 |

- **The main distinction is where the extra wafer wins come from.** Double adoption to 28% base and 44% bull, keeping win rates fixed. At 36 hours, bull needs 82 prior tools, 100 new and 46 paid refresh sets. Winning previously unscreened volume keeps 456 new Sonoma orders. Moving the extra share entirely from package-only testing reduces orders to 228 after reuse. That separation moves FY31 bull exit from $141.63 to $157.06 at the same 24.89× multiple. The 11-position alternative requires 649 new Sonoma in FY31, or 54.1 per month. Verify capacity expansion before relying on it.
- **Timing matters.** Scale productive prior tools by adoption and hours from FY30, rounding up. Hold 2/4 base/bull spares fixed. Charge the change in tools plus first fills to FY30 sales. Scale FY31 paid refresh sets with prior fleet and keep other repeat orders fixed. Starting 48 hours only in FY31 gives 30 prior plus 93 new tools and **$144.77** bull exit. Starting a year earlier gives 56 prior plus 67 new and **$130.45** including earlier cash. Both end with 123. Capitalizing a one-year installation surge can overstate recurring earnings.
- **Common economics.** Apply 30% incremental EBIT margin, 5% incremental capex and working capital of 40% of the sales difference, charging only its annual change in both directions. Recompute taxes, shield, interest and cash. Extend growth separately to a 12-year fade from 25% in both base and bull. At existing ROIC and required returns that yields 37.18× base and 40.82× bull. Base terminal equity rises from $56.65 to $110.93 in the 36-hour additive case.
- **What would justify paying $50.70?** Under extended growth, illustrative 50/45/5 bull/base/bear weights give **$105.79 mean and guarded**. Holding severe loss at 5%–15% already clears $50.70 in Base alone (0% bull required); at 25% severe loss, bull weight would need to reach 39.23% for both tests at $50.70. These are reverse calculations. Both Sonoma programs still depend on one hyperscaler. Evidence for reducing permanent-loss odds would include collections across multiple end customers and paid redesigns after the first generation.

**Research decision.** Prioritize the FY28 package mix and parallelism check now. Revisit sales on evidence of 238 FY28 Sonoma deliveries or 216 plus two incremental FOX cells. Reassess the fade and severe-loss weight separately on repeat wafer orders and evidence the package business survives the transition. A delayed shipment with unchanged orders supports the temporary-pause case below. The 25% severe-loss weight still presumes just $48.75M of remaining FY27 sales against $109.3M of effective backlog. Preserve the existing position and sizing hold while these questions remain open.

#### 2026-12-26 – Cash-inclusive rebuild, physical AI WLBI/CPO model, and competitive/filing audit

At the retained $50.70 snapshot over 4.5 years the three scenarios imply **$45.05** expected terminal wealth, **$33.93** at 6.5%, a **$27.05** price for 12% growth in mean wealth, **−2.59%** mean-wealth CAGR and zero Kelly. The $23–31 range is a bull-weight sensitivity only. It wraps the $23.37–$30.73 hurdle sensitivity (Bull 10–30%, Bear held at 25%) and spans the Base owner DCF ($28.54). The model uses $0.541 starting EPS (25% federal+CA tax), rolling quarterly EBIT (Q3 FY27 TTM EPS of $0.45 Base / $0.53 Bull), and 20/55/25% weights. Keep the research hold pending realized full-year positive reported and owner FCF (FY27 Base projects +$13.31M reported / +$2.81M owner FCF after $10.5M cash SBC, but Q1 actual OCF was −$3.054M). No change to shares or position limits.

Base contributes 51.7% and Bull 46.0% of expected terminal wealth; Bull earns 17.22% annually at $50.70. Clearing 12% from $50.70 needs $84.43 expected terminal equity. Coupled parallel rate shocks (`rateSensitivity.curve`, shifting `fade.required`, `burnIn.yield`, and `benchmark` together) move fair value from $41.41 (−100 bp) to $28.60 (+100 bp). The $12.81 range is about 4.5× the $2.87 range from benchmark-only shocks with fixed exits.

**Decision rule.** Geometric terminal wealth is $28.3317. Discount it at 6.5% over 4.5 years and take the lower of that price and the mean hurdle. The binding limit is **$21.3402**. At $27.05 mean growth clears 12%, geometric growth is +1.03% and scaled Kelly is zero. At $21.35 the geometric rule still fails. At $21.34 it passes with diagnostic scaled Kelly of 0.44%, but the hold blocks a target. Refresh all inputs before acting.

The reference case incorporates four audit-reconciled changes.

- Named multi-kW SLT/burn-in competition ([Advantest 6037](https://www.advantest.com/en/news/2026/20261207.html) 3 kW launched Dec 7, 2026; [Teradyne Titan HP](https://investors.teradyne.com/news-events/press-releases/detail/452/teradyne-introduces-titan-hp-platform-with-burn-in-capabilities-for-advanced-ai-data-center-devices); AEM; Chroma) moderates Sonoma win rates (55% Base / 62% Bull) alongside 4-year power-obsolescence retirements, reconciling Base FY27–28 to $150M guide and $214.6M (−6.7% vs. Street $229.9M) and FY31 to $332.75M (1.45× Street FY28, clearing `REV_HORIZON_INVERSION`), while China patent dismissal against Suzhou Semight (Q1 10-Q Note 6) caps China SiC recovery.
- Added physical `wlbi_orders()` sizing for AI processor WLBI alongside CPO, explicit HBM/NAND, GaN 800V DC, and ELS photonics legs, plus the Oct 29 8-K Board appointment of former Meta VP of Infrastructure Narsing Vijayrao.
- Fixed `operating_pe` so Year 1 begins at `initial` growth rather than stepping down early, re-anchored mature CoE to 10.0% (~500 bp ERP) with 40%/45% ROIC (17.55× Base / 24.89× Bull GAAP operating P/E, matching ATE peers on a Non-GAAP basis), aligned `sbcCashM` with scenario share prices plus 70% IRC §83(h) excess-vesting deductibility, and removed fictional 25% tax on Bear interest during operating losses.
- Floored Bear at positive EV ($4.15/share = $139M cap vs. $102.02M cash on $22.5M restructured OpEx, $4M downturn SBC, $10M reserve, 10× trough P/E, and a $25M realizable-NWC liquidation floor for no-cut stress) at 20/55/25 weights, preserved registered guide and concentration probabilities alongside December 26 revisions, and verified the July 27 WKSI S-3ASR shelf and FY25 officer-severance date.

**CPO sensitivity.** Zero FY31 integrated-laser CPO qualification with no backfill removes $9M tools and $3.6M cards, reducing the mean hurdle by **$0.44** ($27.05 → $26.61). Verify timing, design-specific orders and capacity before assuming a permanent loss.

**Sensitivity to the operating assumptions.** Run `python -m scripts.analysis.burn_in_stress` on this revision. Each row changes only the stated exposure. Prices are diagnostics rounded to cents.

| Alternative                  | Mean hurdle | Guarded price |
| ---------------------------- | ----------: | ------------: |
| Reference                    |      $27.05 |        $21.34 |
| FY28 timing only             |      $27.05 |        $21.34 |
| FY28 consensus then 10%      |      $26.03 |        $20.47 |
| FY28 consensus then 20%      |      $29.59 |        $23.39 |
| FY28 consensus then 25%      |      $31.60 |        $24.92 |
| Half of bear weight to delay |      $29.32 |        $27.80 |
| No cuts in downturn          |      $26.95 |        $20.39 |
| No dedicated AI wafer sales  |      $16.68 |        $15.20 |
| No dedicated CPO             |      $26.61 |        $21.19 |
| Sonoma -25%                  |      $24.28 |        $19.58 |
| Other contactors -25%        |      $24.31 |        $19.56 |
| Both -25%                    |      $21.54 |        $17.74 |
| Sonoma +25%                  |      $29.83 |        $23.06 |
| Other contactors +25%        |      $29.79 |        $23.07 |
| Both +25%                    |      $32.57 |        $24.74 |
| Gross margin -3 points       |      $24.19 |        $19.54 |
| Gross margin +3 points       |      $29.91 |        $23.09 |
| Exit required return 9.0%    |      $31.72 |        $23.95 |
| Exit required return 11.0%   |      $23.69 |        $19.37 |
| Prior EPS with exit cash     |      $23.53 |        $19.54 |

- **Wafer demand.** Removing all dedicated AI wafer tools and WaferPaks cuts the mean hurdle by $10.38. The comparable CPO effect is $0.44. Verify powered wafer slots, good die yields, the 16 base or 30 bull prior tools, design turnover and signed orders before refining optics projections.
- **Delay.** Shift half the bear weight to a one-year delay. Keep FY27 base, then model $150M/$214.6M/$259.6M/$300M at 47/47.5/48/48% margins with $0M/$16M/$11.5M/$10M working-capital use. Keep scheduled operating costs, capex and fade. This yields $34.37 at exit. The split illustrates downside uncertainty.
- **Earlier deliveries.** Base already grows FY28 sales 43.1% and taxed operating EPS 78.5% from FY27. The four-analyst EPS growth estimate of 67.7% uses a different starting point. To isolate timing, move 38 Sonoma systems with first fills ($0.40M each) from FY29 to FY28. That brings FY28 to 237 systems and $229.8M sales, the nearest whole-system match to $229.9M. FY29 falls to $244.4M. Charge 30% incremental EBIT, 5% capex and 40% working capital on the change in incremental sales, reversing those effects as deliveries catch up. FY28/FY29 operating EPS becomes $1.256/$1.386. FY28 owner FCF falls from $33.26M to $30.76M as the build consumes cash. FY31 EPS remains $1.938 and exit cash rises by about $0.003 per share from interest timing. Keep this conditional until delivery schedules establish the shift.
- **Faster ramp.** The four-analyst FY28 mean ($229.9M) sits between base ($214.6M) and bull ($244.8M), above the weighted forecast ($182.0M). Replace only base with $229.9M in FY28 and 10–25% growth thereafter. Apply a 30% incremental EBIT margin and working capital equal to 40% of extra revenue, charging only the annual change. Keeping planned capex is favorable. At 20% growth FY31 reaches $397.3M and $50.03 terminal equity.
- **Market hurdle.** The required $84.43 exit at bull cash implies 19.80× operating EPS or $3.00 EPS at 24.89×. A twelve-year bull fade from 25% at 45% incremental ROIC yields $163.75 in that state. At unchanged weights and other outcomes, bull alone must reach $300.52.
- **Volume and durability.** Sonoma and other contactors represent 58.7% of base exit sales. Vary each FY31 revenue line independently in base and bull, holding margin, costs, capex and working capital fixed. Recalculate cash and capitalize the resulting earnings. Avoid layering these shocks on a fleet change that already affects first fills. Separately test all five gross margins, the post-FY31 required return alone, or capitalizing FY30 earnings with FY31 cash. Keep the 12% purchase hurdle fixed throughout.

#### 2026-12-25 – Research hold

Retain the watchlist restriction. Positive remaining cash flows can coexist with operating losses at an interim exit. Treat P/E as undefined in a loss year and test cash, financing and dilution separately. An inventory unwind can temporarily support cash flow while demand falls.

The [September filing](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) reports a combined systems category. The unit prices and system mix in §4 remain estimates. The [April capacity update](https://www.aehr.com/2026/04/aehr-receives-record-41-million-production-order-from-lead-hyperscale-ai-customer-second-half-bookings-exceed-92-million/) describes expanded manufacturing capacity. Test actual deliveries and repeat orders separately. Require dated validation history, production evidence and recovery review before using the model for sizing.

#### 2026-12-24 – Independent operating rebuild

- Initial December 24 clean-sheet rebuild from taxed Q1 operating profit ($0.57 starting EPS); superseded on 2026-12-26 after correcting omitted terminal net cash, SBC double-counting, NOL tax shields, Bear downturn burn/wipeout compression, terminal discount-rate consistency, and 4.5-year fiscal timing.
- After freezing, FY28 external sales near $230M would require another $65M, equivalent to 217 incremental Sonoma units at fixed mix or materially higher attachment. This explains the FY31 versus FY28 warning. A depressed earnings denominator inflates spot P/E. Keep the mature anchor. Public cash estimates exceed OCF in both observed years. Exclude them and do not blend unverified EPS bases. Original guide predictions remain dated forecasts.

#### 2026-12-14 – Bear floor recalibration (`BEAR_FLOOR_OPTIMISM` fix)

- What happened:
    - Cross-sectional calibration audit flagged `BEAR_FLOOR_OPTIMISM`: despite `135%` realized volatility and `-$0.23` GAAP EPS, Bear still projected `+5%` 5Y EPS growth and a `20x` exit P/E.
- Impact on scenarios:
    - Recalibrated Bear to `prob: 0.25`, `growth.epsCagr: -0.05`, `valuation.exitPe: 15` (anchored near historical P25 `16.7x`); Bull (`0.25 / 35% / 45x`) and Base (`0.50 / 20% / 30x`) unchanged.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.60`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: Q1 FY2027 cleared the `$25M` revenue checkpoint (`$33.0M`), raised FY2027 revenue guidance to `$150M`, and won a second AI supplier `FOX-XP` evaluation cell, keeping the watchlist mechanism plausible; ~40% break hazard reflects `72.6%` two-customer Q1 10-Q concentration, negative Q1 OCF (`-$3.05M`), serial ATM dilution, and unverified long-term burn-in intensity durability.
- Action:
    - **WATCH / 0 shares.** Scheduled review remains `2027-01-31`.

#### 2026-11-17 – Q1 FY2027 10-Q: concentration and inventory reviewed

- What happened:
    - The [Q1 FY2027 10-Q](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) disclosed Customer A at **47.5%** and Customer B at **25.1%** of quarterly revenue (**72.6% combined**). They represented **44.3%** and **22.7%** of gross accounts receivable, respectively (adapter confirm pass 80%).
    - Inventory increased to **$53.120M** from **$44.410M** at June 26. The concentration disclosure corrects the earlier "undisclosed" placeholder and preserves the working-capital caution from the earnings review.
- Impact on scenarios:
    - **Bull 0.25 / Base 0.50 / Bear 0.25 unchanged; EPS CAGRs and exit P/Es unchanged.** One quarter does not resolve the FY2027 full-year concentration prediction.
- Action:
    - **WATCH / 0 shares.** Log the concentration and inventory evidence as bearish; no decision-journal or review-date change.
- TODO:
    - Establish Customer A/B identity and relationship durability, full-year concentration, and subsequent inventory conversion.

#### 2026-11-04 – Q1 FY2027 print: execution upgraded, WATCH retained

- What happened:
    - Aehr reported Q1 on 2026-11-02 (November 1 was the effective-backlog cutoff). Primary source: [SEC Exhibit 99.1](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009385/aehr_ex991.htm). Findings: `docs/research/tickers/aehr-q1-fy2027-earnings.md` (four research workstreams + fresh-context confirm pass; 9 groups confirmed, 2 wording revisions).
    - Revenue $33.007M (+200% YoY, +75% sequentially); bookings $46.7M; backlog $100.9M; effective backlog $109.3M; GAAP/non-GAAP GM 47.5%/48.5%; GAAP EPS $0.21; non-GAAP EPS $0.28. FY2027 guide raised to $150M with non-GAAP net income at least 20% of revenue.
    - Second AI supplier has decided to purchase one FOX-XP evaluation cell for Taiwan OSAT validation, not an HVM award. Lead Sonoma customer ships/installs >12 systems/month and qualified a second processor. OCF was −$3.054M; receivables and inventory consumed $19.723M combined.
    - Official webcast exists, but no official public transcript/captions were found. Third-party transcript claims are quarantined in the findings doc and were not used for numeric scenario changes.
- Impact on scenarios:
    - Bull 0.25 unchanged / Base 0.45 → 0.50 / Bear 0.30 → 0.25. Near-term execution risk fell; durable multi-year Bull evidence did not increase enough to upgrade Bull.
- Impact on assumptions:
    - Starting EPS override $0.85 → **$0.895** ($30M guided minimum non-GAAP net income ÷ 33.520M Q1 diluted shares); EPS CAGRs 35%/20%/5% and exit P/Es 45/30/20 unchanged.
    - Dated valuation snapshot at the 2026-11-03 pipeline price of **$64.52**: expectedMultiple **1.3060×**, expectedCagr **5.4849%**, 12%-hurdle entry **$47.81**, fair-value judgment range **$45–50**. Full/scaled Kelly remain 0%.
- Action:
    - **WATCH / 0 shares.** `aehr-q1fy27-revenue` resolved TRUE ($33.007M ≥ $25M); `aehr-second-ai-supplier` remains open. Added a separate revised-guide prediction ($150M revenue and $30M non-GAAP net income).
- TODO:
    - Confirm Q1 10-Q concentration, inventory, receivables, equity, subsequent events, and backlog timing when filed; verify transcript-only claims against official audio/captions; track the $38.998M Q2–Q4 average revenue requirement and cash conversion.

#### 2026-10-12 – Initial thesis from deep-research run

- What happened:
    - First coverage. Findings doc: `docs/research/tickers/aehr-initial-thesis.md` (3-subagent deep research; confirm pass 6/6 PASS ≥ 0.80 vs FY2026 10-K). Fiscal calendar corrected: FY ends Friday nearest May 31, moving to June 30 from FY2027; Q1 FY2027 prints 2026-11-02.
- Impact on scenarios:
    - Initial probabilities set: Bull 0.25 / Base 0.45 / Bear 0.30.
- Impact on assumptions:
    - EPS base = $0.85 guided FY2027 non-GAAP midpoint; entry PE ~94×.
- Action:
    - WATCH (no position). Four dated predictions registered (`data/analysis/AEHR.json`).
- TODO:
    - Q1 FY2027 print 2026-11-02; resolve proxy/S-3/competitor open questions before any entry.

#### {{YYYY-MM-DD}} – {{Event title}}

- What happened:
    - {{Short description + link / source}}
- Impact on scenarios:
    - Bull: {{…}} / Base: {{…}} / Bear: {{…}}
- Impact on assumptions:
    - {{Changes to epsCagr / exitPe?}}
- Action:
    - {{Watch / enter / add / trim / exit}}
- TODO:
    - {{Next data to watch}}

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties (mirrors `belief_state.open_questions`):
    - Customer A/B identity and whether Sonoma holds share beyond the lead hyperscaler against Advantest 6037, Teradyne Titan HP, AEM, and Chroma ATE.
    - Second AI supplier FOX-XP installation/validation timeline at Taiwan OSAT and whether high-volume production converts in CY2027.
    - China Supreme People's Court appeal outcome against Suzhou Semight Instruments and its impact on Asia SiC and photonics WLBI pricing.
    - Inventory obsolescence exposure within the $53.120M balance ($37.53M raw materials) and whether Q2–Q4 cash conversion turns positive on both reported and owner-FCF bases.
    - Whether AI WLBI, HBM4 base-die, NAND flash, GaN 800V DC power, or external-laser CW InP stabilization convert into multi-system production orders.
    - Official audio/caption confirmation of transcript-only consumables, margin, capacity, and market-opportunity claims, plus Section 382 NOL testing after FY26 ATM turnover.
    - Which designs require both screens, how many sites run under power, and what portion of sales represents reuse, upgrades and repeat purchases?
- Planned research:
    - Track FY2027 concentration and inventory conversion in subsequent filings.
    - Consider authoring `docs/thesis/industry/semiconductor-test.md` if a second test-chain name joins coverage.
    - ~~Fix vendored XBRL value extraction~~ — done 2026-10-13: XBRL statements return values and the FY2026 figures were cross-checked against the 10-K XBRL (see initial findings doc §Filings-layer evaluation).
