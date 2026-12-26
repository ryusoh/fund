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
    - **Consumables + services**: WaferPak contactors are recurring, design-locked consumables.

- Geography / customer concentration:
    - FY2026: Asia 45.6%, US 41.3%, Europe & ME 13.1%.
    - Top-5 customers ~70% of revenue; top customer 26.3% (down from 67.3% in FY2024). Customers are never named in filings.

- Business model in one sentence:
    - Sells burn-in/test capital equipment plus design-locked consumable contactors whose volume tracks customer device production.

### 1.2 Why this is in my universe

- Thesis type:
    - Watchlist: niche monopoly-ish capital-equipment story undergoing a demand-base rotation (SiC/EV → AI infrastructure); Q1 FY2027 strengthened near-term execution, but the scenario return still fails the hurdle.

- My edge / variant perception vs market:
    - The market prices AEHR as an AI momentum stock; the scenario math continues to separate a strong one-year equipment ramp from a durable multi-year, cash-generative annuity.
    - The under-appreciated structural question is burn-in _intensity_: if AI-package values keep rising, 100% WLBI becomes standard (bull); if yields improve or sampling suffices, the category shrinks (bear, per AEHR's own risk factor).

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/AEHR.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

Valuation-relevant context after Q1 FY2027 (reported 2026-11-02):

- Starting EPS is annualized, taxed operating profit per diluted share. Section 4 tests how much of the quarter can recur.
- Q1 GAAP net income was $7.181M ($0.21 diluted), but FY2026 GAAP EPS was −$0.23; one profitable quarter does not erase the prior loss history.
- Cash, equivalents, and restricted cash were $105.052M at Q1. FY2026 reported no debt and +$97.2M financing from dilutive ATM sales; remaining shelf capacity is unverified.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **WaferPak design-lock**: contactors are custom per device; qualification cycles are long, so consumables recur once a device ramps.
    - **Full-wafer contact capability**: parallel burn-in of entire 300mm wafers is a hard engineering problem; AEHR is the established supplier for SiC WLBI.
    - **Only vendor spanning wafer-level + package-level burn-in** (Sonoma) — sell-side claim (Jefferies), not yet verified against named competitors.
    - Installed base + correlation data with lead customers create switching costs.

- Moat durability / erosion paths:
    - Customer yield improvements reduce required burn-in intensity (explicit 10-K risk factor).
    - Lengthy customer qualification cuts both ways: new competitors face the same barrier, but so does AEHR at new accounts.
    - Named competitors are not established from primary sources — moat breadth is an open question, not a verified fact.

### 2.2 Unit economics & returns

- Systems are capital equipment (lumpy, cancellable POs); contactors are recurring consumables — FY2026 contactor revenue fell $19.9M on EV softness, showing consumables are volume-tied, not annuity-tied.
- Gross margin swung 49.1% → 35.3% (FY2024→FY2026) with mix and volume, then recovered to 47.5% GAAP / 48.5% non-GAAP in Q1 FY2027. Full-year durability remains unproven; Q1 operating cash flow was −$3.054M as receivables and inventory absorbed cash.
- Capital-light fabless-style model; new subcontractor for Sonoma final integration expands capacity without heavy capex.

### 2.3 Management & capital allocation

- Long-tenured team; executed the Incal acquisition that created the AI package-level leg (37% of FY2026 revenue vs 2% in FY2024).
- Opportunistic ATM issuance into strength ($25.89 → $73.87 tranches) built the cash fortress — good timing, but dilutive and repeated (remaining S-3/ATM shelf capacity unverified).
- Governance watch item: severance paid in FY2026 "due to the passing of an officer" (unnamed); CEO sold ~40k shares Aug 2026 (Form 4, secondary-source).

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- AI processor burn-in intensity: wafer-level migration for custom ASICs/GPUs (lead hyperscaler ramping; second supplier benchmarked).
- Silicon photonics: two customers ramping (lead + "global leader in networking" won Mar 2026).
- SiC recovery: 200mm transition + 800V datacenter power (~2027) re-opening the WLBI installed base; SiC glut clears 2027–28 (Yole).
- GaN and HBM/memory WLBI as optionality legs.

### 3.2 Risk map and thesis killers

- Structural risks:
    - Burn-in intensity falls (yield improvement / sampling substitution) — category-level risk stated in the 10-K.
    - Backlog quality: most POs are cancellable/reschedulable with limited penalties; effective backlog was $109.3M at 2026-11-01, but its fiscal-quarter delivery schedule is undisclosed.
    - Customer re-concentration into 1–2 hyperscale AI accounts; the second Sonoma processor increases exposure to the same lead customer.
- Financial risks:
    - Valuation leaves little room for guide slippage; see live engine outputs and the dated §8.2 snapshot.
    - Q1 operating cash flow was negative despite strong earnings; receivables and inventory amplify downside if orders slip.
    - Serial dilution via ATM/S-3.
    - Tariffs raising cost of revenue (59% of FY2026 sales delivered outside the US).
- Governance / headline risks:
    - Key-person: unnamed officer death in FY2026; dismissed-then-stayed securities class action tied to the Lucid litigation.
- Explicit thesis-kill triggers (for the watchlist thesis itself):
    - ~~Q1 FY2027 revenue materially below ~$25M~~ — **did not fire**: actual revenue was $33.007M on 2026-11-02.
    - Evidence of a credible second WLBI supplier winning at the lead hyperscaler.
    - Lead AI customer pauses/cancels Sonoma or WLBI orders.

---

## 4. Scenario Design – Fermat–Pascal Three States

### 4.1 Shared baseline assumptions

The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) separates the four weeks ending June 26 from FY27, which ends June 25, 2027. As of December 26, 2026, FY27 is half complete and FY31 (ending June 27, 2031) is **4.5 years** away (`model.preferences.horizon = 4.5`), avoiding a half-year over-discount of terminal equity value.

Starting EPS is **$0.57**. Q1 net income of $7.181M less $0.254M tax benefit and $0.899M net interest, plus $0.019M other loss, leaves $6.047M operating income. Multiply by four and 79%, divide by 33.520M diluted shares. Retain stock compensation and amortization in operating profit. Because SBC is expensed in EBIT and also deducted as cash replacement cost in the Owner FCF bridge below (no addback, matching `underwriting.py`), diluted share count stays flat at **33.52M** across Bull, Base, and Bear rather than double-counting SBC via simultaneous 2% share dilution. Note that `market.forwardEps` ($1.6825) is FY28 non-GAAP consensus while `overrides.eps` ($0.57) is annualized Q1 GAAP operating EPS, so pipeline `consensusEpsCagr2y` reflects a cross-basis ratio rather than like-for-like growth.

The [November release](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009385/aehr_ex991.htm) puts bookings at $46.7M against $33.007M sales. Quarter-end backlog of $100.9M implies $87.2M opening before adjustments. Effective orders of $109.3M include $8.4M added subsequently. Recognize 80% of that pool, defer 15%, lose 5% and ship $14.55M from newer orders to reach $135M including Q1. The $150M guide needs $29.55M of newer deliveries under identical conversion. A ten-point conversion miss costs $10.93M revenue and $0.118 EPS before inventory losses. Cancellation rates and shipment dates remain undisclosed. [FY26 risk factors](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) allow customer delays while some supplier commitments resist cancellation.

Annual model in USD millions except units, percentages and EPS. Q1 systems, contactors and service were $17.316M, $13.489M and $2.202M. Model Sonoma at $0.30M per equivalent, FOX AI and photonics at $3M, SiC at $2M. These are mix assumptions, not disclosed prices or counts.

| FY  | Sonoma | FOX | SiC | Sys | Cont | Svc | Sales | GM  | OpEx | EBIT  | EPS   | Shield | GAAP FCF | Owner FCF | End Cash |
| --- | ------ | --- | --- | --- | ---- | --- | ----- | --- | ---- | ----- | ----- | ------ | -------- | --------- | -------- |
| 27  | 150    | 8   | 2   | 73  | 53   | 9   | 135   | 46% | 40   | 22.10 | 0.521 | 3.71   | 3.17     | -4.83     | 106.92   |
| 28  | 190    | 10  | 3   | 93  | 62   | 10  | 165   | 47% | 46   | 31.55 | 0.744 | 5.30   | 23.72    | 14.72     | 124.18   |
| 29  | 230    | 12  | 4   | 113 | 72   | 9   | 194   | 48% | 52   | 41.12 | 0.969 | 4.89   | 32.37    | 22.37     | 149.50   |
| 30  | 260    | 14  | 5   | 130 | 77   | 13  | 220   | 48% | 57   | 48.60 | 1.145 | 0.00   | 35.89    | 24.89     | 177.93   |
| 31  | 300    | 16  | 5   | 148 | 80   | 14  | 242   | 48% | 62   | 54.16 | 1.276 | 0.00   | 41.79    | 29.79     | 211.94   |

- Capacity rises from 12.5 to 25 Sonoma installations per month against management's reported pace above twelve. FY28 assumes 150 first-program and 40 second-program equivalents. The [April capacity announcement](https://www.aehr.com/2026/04/aehr-receives-record-41-million-production-order-from-lead-hyperscale-ai-customer-second-half-bookings-exceed-92-million/) supports parallel assembly. Require evidence of sustained deliveries before assuming the added capacity runs full. At unchanged 150 units FY31 loses $45M and $0.509 EPS at fixed costs.
- Assume 450 active service equivalents initially, $20k service per equivalent, 500/450/650/700 thereafter. Model contactors at $100k per design set with 530/620/720/770/800 sets including initial attach and replacement. The FY29 service dip assumes delayed renewals. Neither fleet nor utilization is disclosed. [OpenLight](https://www.aehr.com/2026/12/aehr-test-systems-receives-first-fox-xp-production-wafer-level-burn-in-order-from-openlight-photonics/) validates bundled attachment. Taiwan OSAT evaluation in early 2027 needs months of validation. Allow production from FY28 only. SiC reaches just $10M equipment sales by FY31.
- **Cash flow, NOL tax shield, and balance-sheet cash bridge:** Per the [FY26 10-K](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) Income Taxes note and Q1 10-Q ($25.12M net DTAs, zero valuation allowance), AEHR holds $51.5M federal NOLs ($13.4M pre-2018 plus $38.1M indefinite with an 80% annual cap) and $3.1M federal R&D credits (~$13.9M cash tax value; $35.9M state NOLs and $7.1M state credits conservatively excluded). While normalized EPS applies a full 21% tax rate, cash flow applies the finite $13.9M federal shield (capped at 80% of annual 21% tax) across FY27–FY29 ($3.71M / $5.30M / $4.89M). GAAP OCF equals taxed EBIT plus shield, D&A ($3.0–5.0M, +$0.5M/yr) and SBC ($8.0–12.0M, +$1.0M/yr), less operating capital absorption ($24/13/12/10/9M); GAAP FCF deducts CapEx ($5–9M). Owner FCF deducts SBC cash replacement cost so shares remain flat at 33.52M. Starting from September 25 unrestricted cash of $104.902M (which already reflects Q1's −$3.103M GAAP FCF / −$4.983M owner FCF) and adding Q2 FY27–FY31 Owner FCF plus 3% pre-tax (2.37% after-tax) interest on cash builds Base FY31 cash to **$211.94M**($6.32/sh; **$191.94M** or **$5.73/sh** excess above a $20M operating cash reserve). Following the `ANET.md` and `PDD.md` zero-dividend convention, each scenario's FY31 excess accessible cash per share is explicitly added to its operating multiple in `exitPe`.
- FY23–25 guide realization gives zero beats in three observations and a 9.3% shortfall after shrinkage. [FY24 initially targeted $100M](https://www.aehr.com/2023/10/aehr-reports-continued-strong-revenue-and-earnings-for-the-first-quarter-of-fiscal-2024-on-strength-of-production-wafer-level-burn-in-products-for-silicon-carbide-semiconductors/) and delivered $66.2M. Two of five FY22–26 years had negative FCF. Use 30% downside below that 40% frequency given liquidity and orders. Assign 20% upside for simultaneous qualification and margin success (40% production chance times 50% conditional scale), leaving 50% central. These are judgments from small samples.
- [Cohu FY25](https://ir.cohu.com/node/19416) lost money at 42.7% gross margin. [Teradyne Q4 2025](https://investors.teradyne.com/news-events/press-releases/detail/433/teradyne-reports-fourth-quarter-and-full-year-2025-results) earned 23.7% net at much larger scale. Both bracket operating leverage imperfectly. Profitable quarters alone offer weak historical multiple evidence.

#### Co-packaged optics and wafer burn-in

[OpenLight’s December order](https://openlightphotonics.com/newsroom/aehr-test-systems-receives-first-fox-xp-production-wafer-level-burn-in-order-from-openlight-photonics) covers one production FOX-XP with an initial set of WaferPaks for integrated-laser screening. Installation is scheduled for April–June 2027. Keep it in existing photonics demand. The release does not identify a co-packaged optics (CPO) volume contract. [NVIDIA’s Quantum-X and Spectrum-X designs](https://developer.nvidia.com/blog/how-industry-collaboration-fosters-nvidia-co-packaged-optics) use external laser modules. Those lasers can require their own testing. Assign zero integrated-laser wafer demand to that route unless separate screening wins emerge.

The [network capacity check](../../scripts/analysis/optical_constraints.py) gives 72M annual 1.6T CPO ends at 60M accelerators × 10 links × two ends × 6% CPO. Use that as an FY33 bull stress and half as base. Exclude near-packaged optics and pluggables. [OpenLight’s 3.2T sample](https://openlightphotonics.com/newsroom/openlight-introduces-3-2t-dr8-silicon-photonics-pics-as-well-as-1-6t-dr8-lro-and-lpo-variants) and [Tower’s PH18DA schedule](https://towersemi.com/wp-content/uploads/2026/10/MPW-Schedule_External_10_20_2026-2.pdf) motivate one photonic integrated circuit (PIC) per two ends on a 200 mm wafer. Ground die area at **36 mm²** (matching OpenLight's published ~5.1 × 7.1 mm 3.2T DR8 PIC layout) with 3 mm wafer edge exclusion (`D_eff = 194 mm`). Rounding `πD_eff²/(4A) − πD_eff/√(2A)` down gives **749 gross die**, or **561.75 good PICs per wafer** at 75% yield.

Allow integration and qualification through FY27. Assume wafer screening of 90% of integrated-laser PICs, with Aehr winning 50% of that workload in base and 75% in bull. Bear loses the socket. Use 24 and 48 hours respectively within [Aehr’s generic range, slide 16](https://www.aehr.com/wp-content/company-presentation/2026/AEHR-June-2026-Company-Presentation.pdf). At 75% utilization, nine slots give 2,464 or 1,232 wafers per year. [Nine-way operation](https://www.aehr.com/2026/03/aehr-receives-follow-on-order-for-fully-automated-wafer-level-burn-in-systems-powering-ai-optical-i-o-and-data-center-interconnects/) is a configuration assumption subject to power and channel limits. Multiply ends by integrated share, screening fraction and win rate, then divide by two, good PICs per wafer and annual wafer throughput.

| FY  | Ends M base / bull | Integrated share base / bull | Cells needed base / bull | New bull cells | CPO WaferPaks | Bull sales included ($M) |
| --- | ------------------ | ---------------------------- | ------------------------ | -------------- | ------------- | ------------------------ |
| 27  | 0.25 / 0.5         | 0% / 0%                      | 0 / 0                    | 0              | 0             | 0.0                      |
| 28  | 1 / 2              | 1% / 3%                      | 0.002 / 0.029            | 0              | 0             | 0.0                      |
| 29  | 3 / 6              | 2% / 6%                      | 0.010 / 0.176            | 0              | 0             | 0.0                      |
| 30  | 7 / 14             | 3% / 12%                     | 0.034 / 0.819            | 0              | 0             | 0.0                      |
| 31  | 14 / 28            | 5% / 20%                     | 0.114 / 2.731            | 3              | 36            | 12.6                     |
| 32  | 24 / 48            | 7% / 25%                     | 0.273 / 5.853            | 3              | 27            | 11.7                     |
| 33  | 36 / 72            | 10% / 30%                    | 0.585 / 10.535           | 5              | 45            | 19.5                     |

Assume one shared cell equivalent in the installed photonics fleet (`shared = 1`) for OpenLight's existing site, plus a multi-site / N+1 redundancy buffer (`siteBuffer = 1`) in FY31+ Bull to reflect that distinct foundries/OSATs cannot pool wafers onto one tool. Round required cells up, add `siteBuffer`, subtract shared capacity and all prior purchases, and floor new orders at zero (`ceil(2.731) + 1 − 1 = 3` new Bull cells in FY31). Include nine initial WaferPaks at $100k apiece per $3M tool plus one incremental design-driven WaferPak set (9 cards) in FY31 for distinct PIC reticle layouts (`36` WaferPaks = $3.6M). Base and bear buy zero dedicated cells under shared capacity. **300 mm migration sensitivity:** if FY31–33 CPO shifts to 300 mm wafers (`D_eff = 294 mm`, 1,776 gross / 1,332 good PICs per wafer), throughput rises 2.37× and FY31 Bull utilization demand drops from 2.73 to 1.15 cells (still requiring 2 new cells with multi-site redundancy).

In FY31 bull, integer equipment counts — 28 other FOX ($84.0M) plus 3 CPO FOX ($9.0M), and 1,404 other contactors ($140.4M) plus 36 CPO WaferPaks ($3.6M) — sum to the $460.0M total cleanly with no fractional tool counts. Later years test scale and earn no separate terminal premium. Reopen the allocation if a customer requires a dedicated line earlier or documents separate screening of external-laser designs.

### 4.2 Bull Case – Multiple production wins

- JSON mapping: `prob`: 0.20, `growth.epsCagr`: 0.4395, `valuation.exitPe`: 19.93

Several production wins double base Sonoma capacity to 50 monthly, with integer unit builds across all lines ($460.0M sales at 21.4% net margin on 33.52M flat shares = **$2.94 EPS**, compounding at 43.95% over 4.5 years from $0.57). Operating valuation uses a finite **8-year linear fade** from 16% down to **3.5% perpetual growth** (at/below nominal GDP) at **10.5% mature cost of equity** and 28% incremental ROIC, yielding **16.97× operating P/E** ($49.84/sh). Adding FY31 excess accessible cash of**$290.8M** ($104.9M opening + ~$175M Q2 FY27–FY31 Owner FCF + $13.9M federal NOL/credit shield + ~$22M after-tax interest, less $25M operating reserve = **$8.68/sh**, or **+2.95×** EPS) gives **$58.52/sh** terminal equity value (**19.93×** combined `exitPe`).

### 4.3 Base Case – Measured AI deployments

- JSON mapping: `prob`: 0.50, `growth.epsCagr`: 0.2512, `valuation.exitPe`: 16.79

Q1 contactors were 40.9% of sales versus 33.1% at exit. Assume larger package deployments reuse designs, so replacement sets grow more slowly than systems. Holding 40.9% on $162M of other revenue gives $274M sales. At 48% gross margin and unchanged $62M costs on 33.52M shares, EPS reaches $1.64 ($27.50 at 16.79×). This upside still requires sustained orders. Effective backlog already covers 93.4% of remaining guidance before timing risk.

The remaining half-year of FY27 steps down to $0.521 (`nearTermYears = 0.5`, `nearTermCagr = −16.5%` annualized), followed by four fiscal years at **25.12%** to reach **$1.276**in FY31 (implied 4.5-year CAGR 19.62%). Operating valuation uses a **5-year linear fade** from 8% to **3.0% perpetual growth** at the same **10.5% mature cost of equity** and 20% incremental ROIC, yielding **12.30× operating P/E** ($15.70/sh). Adding FY31 excess accessible cash of **$191.94M** ($211.94M ending cash less $20M operating reserve = **$5.73/sh**, or **+4.49×** EPS) gives **$21.43/sh** terminal equity value (**16.79×** combined `exitPe`). On the exact same **10.5% discount rate and 3.5% perpetuity**, discounting Q2 FY27–FY31 Owner FCF (after SBC replacement, zero duplicate dilution) over `[0.5..4.5]` years plus $2.53/sh opening excess cash yields **$12.91/sh** (**$11.07/sh** under an 11.5% / 3.0% small-cap stress).

### 4.4 Bear Case – Design loss and financing

- JSON mapping: `prob`: 0.30, `growth.epsCagr`: -0.1856, `valuation.exitPe`: 13.68

Ground the downturn burn in actual filings: FY26 at $50.0M revenue had $31.8M GAAP OpEx (~$23–24M cash OpEx after $5.97M OpEx SBC and D&A), $2.07M CapEx, and −$5.38M FCF; Q1 FY27 at a $132M run-rate had ~$30.2M annualized cash OpEx. Stress a 3-year design-loss downturn to **$60M sales** at **33% gross margin** ($19.8M GP) against **$28M/yr cash OpEx**, **$2.5M/yr CapEx**, and **$3M/yr non-cancellable supplier/WC drag** — burning **$13.7M/yr** ($41.1M over three years). Starting from $104.902M unrestricted cash and zero financial debt, AEHR **self-funds the downturn** down to ~$63.8M without forced insolvency or a compressed zero-equity wipeout (which would distort log-utility Kelly sizing at lower prices).

Years 4–5 recover to **$80.0M sales** (integer units: 100 Sonoma, 4 FOX, 2 SiC, 280 contactors, 300 service), 42% gross margin ($33.6M GP), and $24M GAAP OpEx → $9.6M EBIT and **$7.584M net income** (9.48% net margin) on 33.52M flat shares = **$0.226 EPS** (−18.56% CAGR over 4.5 years). With zero perpetual growth (`g = 0%`), growth reinvestment is zero (**100% payout**), so at an 11.5% distressed cost of equity operating P/E is **8.70×** ($1.97/sh). After ~$4M Years 4–5 Owner FCF and ~$5M after-tax interest, FY31 cash is ~$72.8M; deducting a $20M operating buffer and a $15M inventory/receivable obsolescence reserve leaves **$37.8M** accessible excess cash (**$1.13/sh**, or **+4.98×** EPS), giving **$3.10/sh** terminal equity value (**13.68×** combined `exitPe`). Severe insolvency/distressed-ATM tail risk remains monitored qualitatively outside the three-state average; withhold sizing until cash conversion proves durable.

The [10-Q cash flow statement](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) bridges $112.308M of unrestricted June cash to $104.902M at September 25 after $3.103M negative FCF, $4.298M net financing outflow (mostly $4.474M RSU tax withholdings), and $5k negative FX ($150k restricted excluded throughout).

## 5. Quantitative Summary & Model Check

### 5.1 Interpretation vs benchmark and hurdle

See the dated reconciliation in §8.2. Hold sizing pending cash conversion, capacity evidence and credible forecast coverage.

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Current: 0 shares (watchlist). Max allowed on entry: 5% (`probation_watchlist` discretionary cap due to small-cap concentration; Kelly currently 0%).
- Entry requires verified positive cash conversion and a fresh hurdle and sizing review.
- Add rule: raise toward scaled-Kelly sizing only after concentration, cash-conversion, and second-supplier predictions resolve favorably.
- Kill rule: thesis-kill triggers in §3.2 end coverage of the long thesis entirely.

### 6.2 Liquidity & execution

- Small-cap, high-beta trading can produce violent moves in both directions; check live pipeline metrics before execution, stagger any entry, and never chase post-earnings spikes.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Q2–Q4 revenue vs the **$38.998M quarterly average** required to reach $150M after Q1; nine-month revenue below ~$105M would require >$45M in Q4.
- Bookings/backlog cadence and fiscal-quarter delivery timing (watch for cancellation/rescheduling language).
- Customer count >10% and top-customer share in each 10-K/10-Q; Q1 Customer A/B were 47.5%/25.1%, so track full-year concentration and relationship durability.
- Gross-margin durability after Q1's 47.5% GAAP / 48.5% non-GAAP recovery.
- Operating cash flow, receivables, and inventory conversion versus non-GAAP earnings.
- Second-supplier FOX-XP installation, validation, and any HVM production order.
- S-3/ATM usage and diluted share count (dilution vs per-share earnings growth).

### 7.2 Scenario update triggers

- Check OpenLight installation by June 2027. Resolve the 15% public CPO production order prediction by June 30, 2030 (ahead of modeled FY31 shipments). Exclude evaluations and generic photonics orders. Without such disclosure, revisit the bull mix and remove the three FY31 CPO tool sales if cumulative qualified load stays at or below one cell. Require evidence of new tools and paid initial/design-set contactors before adding sales above plan.
- Toward Bull: second AI supplier HVM production order; HBM/memory WLBI win; SiC orders from a second device maker; FY2028 guide consistent with the Bull path; strong cash conversion. The FY2027 guide raise fired, but was insufficient alone to raise Bull probability.
- Toward Bear: official FY2027 guide cut; nine-month revenue below ~$105M without identified Q4 coverage; backlog decline QoQ; lead-customer pause/insourcing; persistent negative cash conversion; new dilution without per-share earnings momentum.
- Base needs $34M quarterly after Q1. Reopen downside below 45% FY27 gross margin, $45M contactors or zero FCF. Reassess upside on production qualification plus two quarters above $39M with positive FCF.

---

## 8. Evidence Log & Updates

Append-only log. Machine-readable records: `data/analysis/AEHR.evidence.jsonl`.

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

#### 2026-12-26 – Cash-inclusive rebuild and CPO separation

At the retained $50.70 snapshot over the actual 4.5-year horizon to FY31 end (2031-06-27), fair value at 6.5% is **$17.59**, the 12% hurdle value is **$14.02**, mean-wealth CAGR is **−15.83%**, and Kelly remains zero (`fairValueRange` **$11–15** spanning the $11.07 stressed owner-FCF DCF, $12.91 base owner-FCF DCF, and $14.02 hurdle). Starting EPS ($0.57) and scenario weights (20/50/30%) stay fixed. Key modeling corrections incorporated in this revision: (1) added each scenario's FY31 excess accessible cash ($8.68 / $5.73 / $1.13 per share) into `exitPe`, matching `ANET.md` and `PDD.md`; (2) eliminated SBC double-counting by holding shares flat at 33.52M while expensing SBC as cash replacement cost; (3) included the $13.9M federal NOL and R&D credit cash tax shield across FY27–FY29 (flipping FY27 Base GAAP FCF to +$3.17M); (4) replaced the >GDP 5.5% Bull perpetuity, conflicting 9% vs. 13% Base discount rates, and 0%-growth/70%-payout Bear multiple with unified 10.5% fade multiples (11.5% / 100% payout in Bear) and a filing-grounded cash-funded Bear downturn; (5) updated CPO geometry to 36 mm² die area with 3 mm edge exclusion, multi-site redundancy, design-set WaferPaks, integer residual FOX counts, and a FY30-end falsifier (`aehr-cpo-production`, 15% by 2030-06-30); and (6) stamped `incorporated_at: "2026-12-26"` on newly logged evidence so `marketAdjusted` stays aligned with `fundamental`.

The two public annual revenue observations cover only FY27–28. Neither identifies incremental CPO sales. FY28 at $231.87M would require $66.87M more than the central path, over 17 extra fully attached cells at constant mix. At $231.87M sales, 48% gross margin and $46M costs on 33.52M shares, taxed FY28 EPS would reach $1.54. Retain the slower path pending production orders and collections. Legacy prediction `aehr-fy27-revised-guide` (registered 2026-11-04 at 0.70) is preserved as an immutable dated forecast and superseded for live Base assumptions ($135M) by `aehr-fy27-margin`, `aehr-fy27-cash`, and `aehr-fy27-attach`.

If FY31's three bull CPO cells and 36 WaferPaks ($12.6M) slip a year without backfill, bull EPS falls $0.143 at 48% incremental gross margin, fixed OpEx, 21% tax, and 33.52M shares. At 19.93× and 20% probability over 4.5 years, the 12% hurdle value falls $0.34 per share. For a single shipment deducting 20% working capital and 4% capex, the $1.75M first-year cash contribution is worth $0.0063 per share probability-weighted and discounted. Under the Base owner-FCF DCF ($12.91 at 10.5% / 3.5% including $2.53/sh opening excess cash), a one-year delay with $10M initial burn and FY30 exit gives $10.42, and losing five gross-margin points throughout gives $9.40. At $50.70 over 4.5 years, clearing 12% requires $84.43 terminal value ($5.03 EPS at 16.79×, or $6.40 operating EPS ex-$5.73 cash = ~$1.21B sales at modeled margin and share count).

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
    - Customer A/B identity and relationship durability; whether any single customer remains below 30% of FY2027 full-year revenue.
    - Identity/durability of lead hyperscale AI relationships; second-supplier evaluation, validation, and HVM conversion.
    - Remaining S-3/ATM shelf capacity and post-quarter dilution intent.
    - Named WLBI competitors; validity of the "only vendor offering both" claim.
    - Official audio/caption confirmation of transcript-only consumables, margin, capacity, and market-opportunity claims.
    - Deceased-officer identity and key-person exposure (Sep 2026 proxy, DEF 14A filed 2026-09-09).
    - Which CPO customers need integrated-laser wafer screening, how many hours per lot, and can an installed cell serve more than one design?
- Planned research:
    - Track FY2027 concentration and inventory conversion in subsequent filings.
    - Consider authoring `docs/thesis/industry/semiconductor-test.md` if a second test-chain name joins coverage.
    - ~~Fix vendored XBRL value extraction~~ — done 2026-10-13: XBRL statements return values and the FY2026 figures were cross-checked against the 10-K XBRL (see initial findings doc §Filings-layer evaluation).
