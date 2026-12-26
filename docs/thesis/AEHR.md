# AEHR – Investment Thesis

- **Ticker / Name**: AEHR – Aehr Test Systems
- **Date**: 2026-12-26
- **Time Horizon**: 5 years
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

The [September 10-Q](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) separates the four weeks ending June 26 from FY27, which ends June 25, 2027. Use five full fiscal years without the stub. This discounts FY27 by a full year despite its partial completion.

Starting EPS is **$0.57**. Q1 net income of $7.181M less $0.254M tax benefit and $0.899M net interest, plus $0.019M other loss, leaves $6.047M operating income. Multiply by four and 79%, divide by 33.520M diluted shares. Retain stock compensation and amortization. The 21% federal rate is a normalization assumption. The run rate depends on one unusually profitable quarter. FY26 lost $0.23 per share. Projected EPS excludes treasury income, assumes no further discrete tax benefits and includes compensation. No separate engine dilution charge applies.

The [November release](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009385/aehr_ex991.htm) puts bookings at $46.7M against $33.007M sales. Quarter-end backlog of $100.9M implies $87.2M opening before adjustments. Effective orders of $109.3M include $8.4M added subsequently. Recognize 80% of that pool, defer 15%, lose 5% and ship $14.55M from newer orders to reach $135M including Q1. The $150M guide needs $29.55M of newer deliveries under identical conversion. A ten-point conversion miss costs $10.93M revenue and $0.116 EPS before inventory losses. Cancellation rates and shipment dates remain undisclosed. [FY26 risk factors](https://www.sec.gov/Archives/edgar/data/1040470/000165495426006919/aehr_10k.htm) allow customer delays while some supplier commitments resist cancellation.

Annual model in USD millions except units, percentages and EPS. Q1 systems, contactors and service were $17.316M, $13.489M and $2.202M. Model Sonoma at $0.30M per equivalent, FOX AI and photonics at $3M, SiC at $2M. These are mix assumptions, not disclosed prices or counts.

| FY  | Sonoma units | FOX cells | SiC cells | Systems | Contactors | Service | Sales | GM  | OpEx | EBIT  | Shares M | EPS   | OCF   | CapEx | FCF   |
| --- | ------------ | --------- | --------- | ------- | ---------- | ------- | ----- | --- | ---- | ----- | -------- | ----- | ----- | ----- | ----- |
| 27  | 150          | 8         | 2         | 73      | 53         | 9       | 135   | 46% | 40   | 22.10 | 34.19    | 0.511 | 4.46  | 5     | -0.54 |
| 28  | 190          | 10        | 3         | 93      | 62         | 10      | 165   | 47% | 46   | 31.55 | 34.87    | 0.715 | 24.42 | 6     | 18.42 |
| 29  | 230          | 12        | 4         | 113     | 72         | 9       | 194   | 48% | 52   | 41.12 | 35.57    | 0.913 | 34.48 | 7     | 27.48 |
| 30  | 260          | 14        | 5         | 130     | 77         | 13      | 220   | 48% | 57   | 48.60 | 36.28    | 1.058 | 43.89 | 8     | 35.89 |
| 31  | 300          | 16        | 5         | 148     | 80         | 14      | 242   | 48% | 62   | 54.16 | 37.01    | 1.156 | 50.79 | 9     | 41.79 |

- Capacity rises from 12.5 to 25 Sonoma installations per month against management's reported pace above twelve. FY28 assumes 150 first-program and 40 second-program equivalents. The [April capacity announcement](https://www.aehr.com/2026/04/aehr-receives-record-41-million-production-order-from-lead-hyperscale-ai-customer-second-half-bookings-exceed-92-million/) supports parallel assembly. Require evidence of sustained deliveries before assuming the added capacity runs full. At unchanged 150 units FY31 loses $45M and $0.46 EPS at fixed costs.
- Assume 450 active service equivalents initially, $20k service per equivalent, 500/450/650/700 thereafter. Model contactors at $100k per design set with 530/620/720/770/800 sets including initial attach and replacement. The FY29 service dip assumes delayed renewals. Neither fleet nor utilization is disclosed. [OpenLight](https://www.aehr.com/2026/12/aehr-test-systems-receives-first-fox-xp-production-wafer-level-burn-in-order-from-openlight-photonics/) validates bundled attachment. Taiwan OSAT evaluation in early 2027 needs months of validation. Allow production from FY28 only. SiC reaches just $10M equipment sales by FY31.
- OCF equals taxed EBIT plus D&A of $3M rising $0.5M annually and SBC of $8M rising $1M annually, less operating capital absorption of $24/13/12/10/9M. Q1 receivables and inventories absorbed $19.72M offset partly by $6.23M payables. FY27 assumes another roughly $10M net requirement. Q1 capex was only $49k, so the $5M allowance stresses fixtures and integration. Shares grow 2% annually against historical median 2.53%.
- FY23–25 guide realization gives zero beats in three observations and a 9.3% shortfall after shrinkage. [FY24 initially targeted $100M](https://www.aehr.com/2023/10/aehr-reports-continued-strong-revenue-and-earnings-for-the-first-quarter-of-fiscal-2024-on-strength-of-production-wafer-level-burn-in-products-for-silicon-carbide-semiconductors/) and delivered $66.2M. Two of five FY22–26 years had negative FCF. Use 30% downside below that 40% frequency given liquidity and orders. Assign 20% upside for simultaneous qualification and margin success (40% production chance times 50% conditional scale), leaving 50% central. These are judgments from small samples.
- [Cohu FY25](https://ir.cohu.com/node/19416) lost money at 42.7% gross margin. [Teradyne Q4 2025](https://investors.teradyne.com/news-events/press-releases/detail/433/teradyne-reports-fourth-quarter-and-full-year-2025-results) earned 23.7% net at much larger scale. Both bracket operating leverage imperfectly. Profitable quarters alone offer weak historical multiple evidence.

#### Co-packaged optics and wafer burn-in

[OpenLight’s December order](https://openlightphotonics.com/newsroom/aehr-test-systems-receives-first-fox-xp-production-wafer-level-burn-in-order-from-openlight-photonics) covers one production FOX-XP with an initial set of WaferPaks for integrated-laser screening. Installation is scheduled for April–June 2027. Keep it in existing photonics demand. The release does not identify a co-packaged optics (CPO) volume contract. [NVIDIA’s Quantum-X and Spectrum-X designs](https://developer.nvidia.com/blog/how-industry-collaboration-fosters-nvidia-co-packaged-optics) use external laser modules. Those lasers can require their own testing. Assign zero integrated-laser wafer demand to that route unless separate screening wins emerge.

The [network capacity check](../../scripts/analysis/optical_constraints.py) gives 72M annual 1.6T CPO ends at 60M accelerators × 10 links × two ends × 6% CPO. Use that as an FY33 bull stress and half as base. Exclude near-packaged optics and pluggables. [OpenLight’s 3.2T sample](https://openlightphotonics.com/newsroom/openlight-introduces-3-2t-dr8-silicon-photonics-pics-as-well-as-1-6t-dr8-lro-and-lpo-variants) and [Tower’s PH18DA schedule](https://towersemi.com/wp-content/uploads/2026/10/MPW-Schedule_External_10_20_2026-2.pdf) motivate one photonic integrated circuit (PIC) per two ends on a 200 mm wafer. Neither proves the production design. Assume 32 mm² per die including streets. With diameter D and area A, round πD²/(4A) − πD/√(2A) down to 903 gross die. At 75% yield this gives 677.25 good PICs per wafer.

Allow integration and qualification through FY27. Assume wafer screening of 90% of integrated-laser PICs, with Aehr winning 50% of that workload in base and 75% in bull. Bear loses the socket. Use 24 and 48 hours respectively within [Aehr’s generic range, slide 16](https://www.aehr.com/wp-content/company-presentation/2026/AEHR-June-2026-Company-Presentation.pdf). At 75% utilization, nine slots give 2,464 or 1,232 wafers per year. [Nine-way operation](https://www.aehr.com/2026/03/aehr-receives-follow-on-order-for-fully-automated-wafer-level-burn-in-systems-powering-ai-optical-i-o-and-data-center-interconnects/) is a configuration assumption subject to power and channel limits. Multiply ends by integrated share, screening fraction and win rate, then divide by two, good PICs per wafer and annual wafer throughput.

| FY  | Ends M base / bull | Integrated share base / bull | Cells needed base / bull | New bull cells | Initial WaferPaks | Bull sales included ($M) |
| --- | ------------------ | ---------------------------- | ------------------------ | -------------- | ----------------- | ------------------------ |
| 27  | 0.25 / 0.5         | 0% / 0%                      | 0 / 0                    | 0              | 0                 | 0                        |
| 28  | 1 / 2              | 1% / 3%                      | 0.001 / 0.024            | 0              | 0                 | 0                        |
| 29  | 3 / 6              | 2% / 6%                      | 0.008 / 0.146            | 0              | 0                 | 0                        |
| 30  | 7 / 14             | 3% / 12%                     | 0.028 / 0.680            | 0              | 0                 | 0                        |
| 31  | 14 / 28            | 5% / 20%                     | 0.094 / 2.265            | 2              | 18                | 7.8                      |
| 32  | 24 / 48            | 7% / 25%                     | 0.227 / 4.854            | 2              | 18                | 7.8                      |
| 33  | 36 / 72            | 10% / 30%                    | 0.485 / 8.738            | 4              | 36                | 15.6                     |

Assume one shared cell equivalent in the installed photonics fleet. Actual spare capacity and site compatibility are unknown. Round required cells up, subtract shared capacity and all prior purchases, and floor new orders at zero. Recognize on assumed same-year acceptance. Include nine initial contactors at $100k apiece per $3M tool. Existing attach assumptions cover design changes. No automatic annual replacement. Base and bear buy zero dedicated cells. Without sharing, base and bull each buy one earlier in FY28. At 24 hours, bull buys only one in FY31. With two shared cells, it also buys one. Doubling area to 64 mm² brings the first base order into FY33. Using one, two or four 1.6T ends per PIC gives 17, eight or four cumulative bull purchases respectively.

In FY31 bull, $86M other FOX plus $6M CPO systems and $143.2M other contactors plus $1.8M initial WaferPaks preserve both original category totals. Later years test scale and earn no separate terminal premium. Reopen the allocation if a customer requires a dedicated line or documents separate screening of external-laser designs.

### 4.2 Bull Case – Multiple production wins

- JSON mapping: `prob`: 0.20, `growth.epsCagr`: 0.36, `valuation.exitPe`: 24

Several production wins double base Sonoma capacity to 50 monthly. $460M sales at 21.4% net on 37M shares yields $2.66. An 84% distributable fraction divided by a 9% mature return less 5.5% sustained growth requires persistent design lock and strong replacement sales.

### 4.3 Base Case – Measured AI deployments

- JSON mapping: `prob`: 0.50, `growth.epsCagr`: 0.2265, `valuation.exitPe`: 16

Q1 contactors were 40.9% of sales versus 33.1% at exit. Assume larger package deployments reuse designs, so replacement sets grow more slowly than systems. Holding 40.9% on $162M of other revenue gives $274M sales. At 48% gross margin and unchanged $62M costs, EPS reaches $1.49. At 20× this yields $29.80 at exit. This upside still requires sustained orders. Effective backlog already covers 93.4% of remaining guidance before timing risk.

Year one falls 10.4% from the annualized quarter. Four years at 22.65% interpolate to FY31. Use annual operating figures for interim tests because smooth growth understates early leverage. At maturity 80% distributable earnings divided by 9% less 4% growth implies 16×. A 20% reinvestment rate needs 20% incremental returns. The cash check uses a separate 13% small-company hurdle and 2.5% nominal perpetual growth. No further cancellation discount applies.

### 4.4 Bear Case – Design loss and financing

- JSON mapping: `prob`: 0.30, `growth.epsCagr`: -0.27, `valuation.exitPe`: 7

Stress a fall to $60M sales at 30% gross margin against $40M cash operating costs, $8M annual supplier prepayments and $5M capex. That consumes $35M annually for three years against $104.9M unrestricted cash. Raising $40M at a hypothetical $5 adds 8M shares to the 37M organic diluted path before fees. At the Q1 burn rate alone no such issue is required. At $80M sales, 9.9% survivor net margin and 45M shares, EPS is $0.176. Allocate 20 percentage points to recovery and ten to permanent zero equity. The compressed bear represents $0.117 weighted conditional EPS at a flat-growth 70% payout and 10% return. The live three-state engine compresses the wipeout into the bear average. The independent cash-flow forecast funds its milder bear from cash. A separate stress splits the 30% downside weight into 20% survival and 10% zero recovery. The $40M issue is a stress assumption. The three-year shortfall before fees or a liquidity buffer is only $98k on $104.902M of September cash. Withhold sizing.

The [10-Q cash flow statement](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) bridges $112.308M of unrestricted June cash to September after $3.103M negative FCF, $4.298M net financing outflow and $5k negative FX. Exclude $150k restricted throughout. December cash is unknown. Repeating Q1 FCF alone implies $101.799M entering the stress. A $20M liquidity reserve then requires $23.201M of new funding over three years. One quarter at the severe burn rate and 10% inaccessible cash would instead require $38.46M. Do not count a working capital release in either stress.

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

- Check OpenLight installation by June 2027. Resolve the 25% public CPO production order prediction at December 2028. Exclude evaluations and generic photonics orders. Without such disclosure, revisit the bull mix. Remove the two FY31 sales if cumulative qualified load stays at or below one cell. Require evidence of new tools and paid initial contactors before adding sales above plan.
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

#### 2026-12-26 – Separate CPO demand

At the retained $50.70 snapshot, the CPO allocation leaves the five-year hurdle value at $12.61, mean-wealth CAGR at −15.21% and Kelly at zero. Starting EPS and scenario weights stay fixed. A single integrated-laser installation offers little evidence about aggregate volumes or mature returns. Keep the research hold. The shift from the previous main model reflects taxed operating earnings, lower exit multiples and a separate financing stress. The two public annual revenue observations cover only FY27–28. Neither identifies incremental CPO sales. FY28 at $231.87M would require $66.87M more than the central path, over 17 extra fully attached cells at constant mix. Even removing all shared capacity adds just one that year. The November results show a $100.9M order book without a FY28 delivery bridge. Demand could exceed our path if AI lines fill quickly. At $231.87M sales, 48% gross margin and $46M costs, taxed FY28 EPS would reach $1.48 on 34.87M shares. Retain the slower path pending production orders and collections.

If FY31’s two bull cells slip a year without backfill, $7.8M of sales moves outside the five-year window. At 48% incremental gross margin, fixed operating expenses, 21% tax and 37M shares, bull EPS falls $0.080. At 24× and 20% probability, the 12% hurdle value falls about $0.22 per share. Truly additional orders of the same size have the opposite effect. That multiple assumes sustained earnings. For a single shipment deduct 20% of incremental revenue for working capital and 4% for capex. The resulting $1.09M first-year cash contribution is worth only $0.0033 per share probability-weighted and discounted, before working capital recovery.

#### 2026-12-25 – Research hold

Retain the watchlist restriction. Positive remaining cash flows can coexist with operating losses at an interim exit. Treat P/E as undefined in a loss year and test cash, financing and dilution separately. An inventory unwind can temporarily support cash flow while demand falls. The 10% permanent loss assumption in §4.4 is already included in the 30% bear case.

The [September filing](https://www.sec.gov/Archives/edgar/data/1040470/000165495426009601/aehr_10q.htm) reports a combined systems category. The unit prices and system mix in §4 remain estimates. The [April capacity update](https://www.aehr.com/2026/04/aehr-receives-record-41-million-production-order-from-lead-hyperscale-ai-customer-second-half-bookings-exceed-92-million/) describes expanded manufacturing capacity. Test actual deliveries and repeat orders separately. Require dated validation history, production evidence and recovery review before using the model for sizing.

#### 2026-12-24 – Independent operating rebuild

- At the December 23 snapshot of $50.90 the 12% hurdle value fell from $42.82 to $12.61. Mean-wealth CAGR fell from 8.19% to −15.27%. Kelly stayed zero. The $8–13 judgment range spans the $8.14 operating cash check and hurdle value. Adding every dollar of September unrestricted cash would add $3.13 per share before funding needs.
- A year of delay with $10M initial burn and FY30 economics at exit gives $6.35. Losing five gross-margin points throughout gives $6.05. Expensing replacement compensation in cash as well as modeling dilution stresses value to $5.45. Negative FY26 FCF prevents a conventional reverse growth solution. At 16× the snapshot needs $5.61 terminal EPS to clear 12%, equivalent to $1.17B sales at the modeled margin and share count.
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
- Planned research:
    - Track FY2027 concentration and inventory conversion in subsequent filings.
    - Consider authoring `docs/thesis/industry/semiconductor-test.md` if a second test-chain name joins coverage.
    - ~~Fix vendored XBRL value extraction~~ — done 2026-10-13: XBRL statements return values and the FY2026 figures were cross-checked against the 10-K XBRL (see initial findings doc §Filings-layer evaluation).
