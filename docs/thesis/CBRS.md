# CBRS – Investment Thesis

- **Ticker / Name**: CBRS – Cerebras Systems (Nasdaq; wafer-scale AI inference)
- **Date**: 2026-12-25 (long thesis closed November 13, research tracking only)
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5%
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: none yet (candidate: merchant AI accelerators / inference; overlaps [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) and the Ethernet-vs-alternatives battle in [ai-networking](industry/ai-networking.md))
- **Findings doc**: [docs/research/tickers/cerebras-q3-2026.md](../research/tickers/cerebras-q3-2026.md) (Q3 2026 earnings/call deep research, 2026-11-13; fresh-context confirm 15/15; commit `6fa19047`); [docs/research/tickers/cerebras-systems.md](../research/tickers/cerebras-systems.md) (initial deep research, 2026-10-13); [docs/research/tickers/cerebras-customer-economics.md](../research/tickers/cerebras-customer-economics.md) (customer-economics deep dive, 2026-10-23); [docs/research/tickers/cerebras-wafer-scale-rebuttal.md](../research/tickers/cerebras-wafer-scale-rebuttal.md) (Culper/Feldman reliability rebuttal, 2026-11-07)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 10,000
    - Kelly scale: 0.35

- **Position**
    - Research tracking only: 0 shares; the long thesis closed on 2026-11-13. Watchlist registration is retained solely for evidence/prediction history, not as an active entry candidate.
    - Constraints: min 0%, max 0% (entry disabled under the closed thesis)
    - Max Kelly weight: 0%; the former fair-value range and scenario outputs are retired.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Hardware (CS-3 systems)**: wafer-scale WSE-3 processor (4T transistors, ~900K cores, 44 GB on-chip SRAM, TSMC 5nm) sold as CS-3 appliances; CS-4 (3× WSE-3 Turbo, Nexus rack) announced 2026-08-18.
    - **Cloud / inference services**: Cerebras Cloud (launched Aug 2024) — take-or-pay Dedicated Capacity and per-token On-Demand contracts. Q3 2026 GAAP cloud/other revenue was $141.928M of $210.809M total revenue (67%); core cloud revenue was $144.914M.
- Geography / customer concentration:
    - Q3 2026: MBZUAI 38% / OpenAI 34% / G42 7% of revenue; two customers represented 80% of receivables at 2026-09-30. The Q3 Risk Factors resolve the former Customer A/B identity question.
- Business model in one sentence:
    - Sells high-speed AI decode/inference as systems and as a cloud, anchored by a >$20B multi-year OpenAI capacity contract whose delivery schedule is now impaired.

### 1.2 Why this is in my universe

- Thesis type:
    - **Closed long thesis / research tracking only.** The Q3 10-Q's OpenAI delivery-shortfall disclosure fired the pre-committed kill trigger on 2026-11-13. Q3 revenue/guidance strength remains relevant to a future re-underwrite but does not preserve the old thesis.
- My edge / variant perception vs market:
    - The remaining architectural question is whether decode disaggregation becomes standard—partner announcements describe accelerator prefill plus wafer-scale decode—or GPUs absorb decode too. The immediate gating question is more basic: delivered and accepted MW, final delay credits, cancellations, and cash returns on the enlarged fixed-cost stack.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/CBRS.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

See §5.2 for the Q3 funding bridge and §8.2 for the December review. Historical context as of October 23 follows.

- IPO 2026-05-14/15 at $185; debuted +68% at $311. The slide below the IPO price had **no company-originated catalyst** (zero SEC filings since 2026-08-12): Maia 300 reveal (Oct 12), Oct 14 lockup tranche, TD Cowen target cut $275→$175 (Oct 19), pre-Nov-9 positioning. ~171M-share lockup expiry ~2026-11-09.
- Trailing GAAP EPS deeply negative (IPO SBC + warrant amortization); P/E n.m.
- Core (non-GAAP): Q2 2026 net loss only $(6.9)M — near breakeven; FY2026 core revenue guide $880–890M, core GM 41–43%. GAAP GM Q2 was **14%** (hardware 2%, cloud 20%) after $44.3M warrant amortization (mostly G42-linked; OpenAI-linked only $2.5M).
- Net liquidity: $7.4B cash+restricted + $1.2B securities + undrawn $850M revolver (2026-06-30); H1 2026 FCF ≈ $(596)M (OCF $(47.5)M − capex $548.9M).

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **Wafer-scale integration**: one wafer = one node; 44 GB on-chip SRAM with 21 PB/s bandwidth eliminates the HBM bandwidth wall for decode — the source of the 750–1,000+ tok/s inference claims (company-published; Artificial Analysis independently measured Kimi K2.6 at ~1,000 tok/s).
    - **Supply-chain orthogonality**: "We do not use HBM memory, CoWoS packaging or 3nm fabrication technology, all of which are currently supply limited" (Q2'26 release) — Cerebras can scale while GPU supply is rationed.
    - **OpenAI co-design lock-in**: MRA includes co-designing future models for future Cerebras hardware; switching costs rise per tranche delivered.
    - **Contracted backlog**: $25.4B RPO vs ~$0.9B FY2026 revenue — ~28x coverage, unusual for a newly public hardware company.
- Moat durability / erosion paths:
    - GPU decode improvements (the SemiAnalysis report claims OpenAI's future Ultrafast mode runs on Nvidia GPUs — UNVERIFIED at source) compress the speed gap the pricing rests on.
    - The moat is rented from one customer: OpenAI is anchor buyer, $918M lender, and warrant holder, with termination rights on tranche misses — alignment and hostage risk in one contract.
    - No MLPerf submissions found (UNVERIFIED absence) — independent benchmarking is thin beyond Artificial Analysis.

### 2.2 Unit economics & returns

- Core gross margin 41–47% (2026 quarters); GAAP Q2 2026 GM was 14% (hardware 2%, cloud 20%), suppressed by warrant amortization ($1.13B asset remaining, contra-revenue through **Oct 2031**; Q2's $44.3M was ~$41.8M G42-linked vs only $2.5M OpenAI-linked) and IPO SBC.
- Heavy fixed-cost buildout ahead: ~$2.25B of data-center leases signed Q2+Q3 2026 not yet commenced, plus $548.9M H1 capex — H1 2026 FCF ≈ $(596)M (OCF $(47.5)M − capex); the OpenAI loan has been repaid only in $86.3M of non-cash service credits, zero cash.
- Dilution inventory vs 112.2M Class A: 76.0M anti-dilutive shares + 25.8M unvested customer warrants + 42.7M 2026-Plan + 48.9M ESPP reserves; Class N warrant shares auto-convert 1:1 into voting Class A on transfer.
- TSMC single-foundry dependence, purchase-order basis, no long-term capacity commitments (10-Q risk factors); wafer supply described as "secured" for growth (Q2'26 release).
- **Physical life ≠ accounting life ≠ economic life.** Feldman's 2026-11-05 rebuttal cites TSMC 105°C/10-year qualification, CS-3 average junction <65°C / maximum ≤85°C, 33-year Arrhenius life at 85°C and <0.5% deployed-wafer decommissioning, but these remain issuer assertions without independent qualification or age-cohort fleet data. SEC confirms only the separate useful-life disclosure change from computer equipment **1.5–3 years** (2024 S-1) to data-center and computer equipment **3–5 years** (2026 424B4). H1's ~$19.2M inventory charge tied primarily to next-generation transition shows that economic obsolescence can occur without physical failure; reliability relief therefore does not upgrade pricing, utilization or ROIC assumptions.

### 2.3 Management & capital allocation

- Founder-CEO Andrew Feldman; Class B (20 votes) holds ~95% of votes — public holders have no say.
- Insider behavior post-IPO is a negative tell: 46 Forms 4 in 4 months, zero open-market buys, ~1.29M shares sold at $161–$250 (incl. CEO 237,559 sh via 10b5-1).
- Customer-warrant financing (OpenAI 33.4M shares @ $0.00001, grant-date FV $82.02/sh — 10.0M vested on loan-funding/market-cap triggers, 23.4M delivery-contingent and deemed not probable; AWS 2.7M @ $100, 10% vested at issuance and 90% conditional on AWS payment thresholds; G42 two warrants totaling 3.5M @ $0.01, ~$302M grant value, no performance conditions, fully exercised) buys revenue at the cost of multi-year margin suppression — rational for land-grab, corrosive to GAAP optics.
- Governance watch: material weaknesses in ICFR, disclosure controls "not effective" at 2026-06-30; law-firm investigation announced Jul 2026 (SECONDARY).

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- OpenAI MRA execution: 750MW committed 2026–2028 deployed in tranches (a third-party article claims 250MW by YE2026 / 500MW cumulative YE2027 / 750MW YE2028 — **not found in the 10-Q or April S-1; unverified**); the 1.25GW option (to 2.0GW total) by 2030.
- AWS ramp: first hyperscaler deployment; Bedrock integration targeted Q1 2027; AWS "may represent a material percentage of revenue."
- Decode disaggregation becoming standard (AMD partnership in production Q4 2026 is the template).
- CS-4/CS-5/CS-6 roadmap: doubling token-generation speed YoY sustains the speed premium.
- Sovereign/enterprise diversification away from UAE-related parties (Cognition, Lovable, Block, Figma, GSK, CrowdStrike; EU capacity end-2026 → 200MW by 2027).

### 3.2 Risk map and thesis killers

- Structural risks:
    - GPU decode catches up / OpenAI shifts decode to Nvidia (SemiAnalysis report remains unverified at source).
    - Q3 concentration: MBZUAI 38% / OpenAI 34% / G42 7%; two customers = 80% of receivables.
    - **OpenAI delivery shortfall**: filed below-MRA-quantity delivery, possible delays through part of 2027, credits and conditional tranche-termination rights.
    - Export controls and TSMC sole-source supply remain unresolved.
- Financial risks:
    - OpenAI WC loan $829.082M after $175.489M cumulative non-cash credits; termination/trigger events—not a shortfall alone—can accelerate remedies.
    - Signed but uncommenced data-center leases ≈$8.5B vs consumption-priced contracts; nine-month simple FCF was $(1.435)B by analyst arithmetic.
    - Warrant amortization suppresses GAAP revenue/margin through 2031; disclosure controls remained ineffective.
- Market-structure risks:
    - All early-release windows and the ~2026-11-09 full lockup expiry have elapsed. Monitor actual Form 4 sales and absorption; releasable shares are not proof of sales.
- Explicit thesis-kill triggers (for the former watchlist thesis):
    - **FIRED 2026-11-13**: the Q3 10-Q disclosed an OpenAI delivery-tranche miss. This closes the long thesis; it does not assert tranche/full-MRA termination or loan default.
    - Q3 2026 core revenue below the $214M guide low end — did not fire; actual core revenue was $230.873M.
    - Confirmation at source that OpenAI's future decode runs on Nvidia — unresolved and not needed for the closure decision.

---

## 4. Retired Scenario Design – Fermat–Pascal Three States

**Retired 2026-11-13.** The parameters below preserve the pre-kill record only. They are not a live post-Q3 valuation, have no active fair-value range, and must not be reweighted as though the invalidated on-schedule-capacity thesis remained intact. A new long thesis requires a fresh underwrite.

### 4.1 Shared baseline assumptions

- Starting EPS: **$1.00** = FY2027 core non-GAAP proxy (guide-implied ~$2.7B revenue — "more than triple" the $885M FY2026 midpoint — at ~9–10% core net margin on ~260M diluted shares incl. warrants). GAAP will be far lower (SBC, warrants); trailing GAAP is meaningless, so the model runs on guided core economics, mirroring the AEHR approach.
- Starting PE: ~147× (146.62 / 1.00) on that base.
- Time horizon: 5 years (to ~2031).
- Share count: customer warrants and SBC dilute; not modeled beyond the ~260M base.
- Macro: AI inference demand compounds; decode disaggregation vs GPU absorption is the open architectural question.

### 4.2 Bull Case – "OpenAI MRA Delivers, Wafer-Scale Decode Wins"

- JSON mapping: `prob`: 0.25, `growth.epsCagr`: 0.52, `valuation.exitPe`: 40

#### 4.2.1 Narrative

- 750MW deploys on schedule; OpenAI exercises the 1.25GW option; AWS Bedrock + AMD disaggregation make Cerebras the default fast-decode layer; CS-4/CS-5 sustain the speed gap. Revenue ~$9B by 2031 at ~25% core net margin → EPS ~$8.

#### 4.2.2 Why these numbers are reasonable

- $25.4B RPO with ~65% recognizable within 48 months already implies multi-billion annual revenue by 2028 if contracts perform.
- 40× exit is a category-leader multiple for a company still compounding >30% with contracted backlog.

#### 4.2.3 Evidence & supporting material (Bull)

- `data/analysis/CBRS.evidence.jsonl`; §8.1 below (folded Bull evidence); findings doc §2 (RPO, guidance), §3 (OpenAI/AWS/AMD).

---

### 4.3 Base Case – "Committed Capacity Delivers, Optionality Lapses"

- JSON mapping: `prob`: 0.40, `growth.epsCagr`: 0.27, `valuation.exitPe`: 30

#### 4.3.1 Narrative

- The committed 750MW and the initial AWS lease deliver; the 2GW option lapses; inference pricing erodes as GPU decode improves. Revenue ~$4.5B by 2031 at ~18% core net margin → EPS ~$3.3; growth normalizes post-2028.

#### 4.3.2 Why these numbers are reasonable

- Matches "contracted base converts, upside options expire worthless" — the default for capacity-contract businesses once the anchor customer's marginal needs are met.

#### 4.3.3 Evidence & supporting material (Base)

- `data/analysis/CBRS.evidence.jsonl`; §8.1 below (folded Base evidence); findings doc §2, §4.

---

### 4.4 Bear Case – "OpenAI Entanglement Breaks / Decode Reverts to GPU"

- JSON mapping: `prob`: 0.35, `growth.epsCagr`: -0.10, `valuation.exitPe`: 18

#### 4.4.1 Narrative

- The SemiAnalysis claim is confirmed: OpenAI moves future decode to Nvidia GPUs; a tranche miss triggers MRA termination rights and WC-loan acceleration; RPO impairs; the ~$2.25B lease stack bites. Revenue stalls near $1.5B; EPS ~$0.6 by 2031 on an 18× sub-scale-hardware multiple.

#### 4.4.2 Why these numbers are reasonable

- The 10-Q itself supplies the mechanism (termination rights, loan acceleration, lease mismatch); the stock has already demonstrated −20% weeks on exactly this news category.

#### 4.4.3 Evidence & supporting material (Bear)

- `data/analysis/CBRS.evidence.jsonl`; §8.1 below (folded Bear evidence); findings doc §3 (entanglement), §5 (overhang).

#### 4.4.4 Tail risks beyond modeled Bear

- UAE export-license revocation (G42/MBZUAI remain ~49% of H1 revenue).
- TSMC supply shock with no alternate foundry.
- Lockup-expiry cascade: ~171M shares vs a float that absorbed 34.5M at IPO.

---

## 5. Retired Quantitative Summary & Model Check

- The former +2.5% expected CAGR, ~1.13× expected multiple, and **$50–70** fair-value range were pre-kill estimates anchored to the retired scenarios. They are **not live post-Q3 outputs**.
- `data/analysis/CBRS.json` now carries `fairValueRange: null`; Kelly is undefined and the allowed weight remains 0%. Scenario names are prefixed `RETIRED` so their preserved probabilities cannot be mistaken for an active recommendation.
- The research paths below cannot replace the retired engine inputs because the old EPS base assumed timely delivery, and the Q3 filing does not provide the tranche-level delivery/credit/cancellation data needed for a sound rebuild.

### 5.1 Re-engagement rule

A new long thesis—not merely a lower price—is required before re-engagement. Minimum inputs: delivered/accepted MW and final excused-delay/credit treatment; tranche cancellations and RPO bridge; cash conversion and funding needs; evidence that new hyperscaler revenue and margins can absorb fixed costs. The unresolved SemiAnalysis question remains a separate required check.

### 5.2 Can inference revenue fund the fleet?

**Research hold.** The [September 10-Q](https://www.sec.gov/Archives/edgar/data/2021728/000162828026073494/cbrs-20260930.htm) shows $42.1M gross profit against $177.8M R&D and $266.2M total operating expenses in Q3. Even removing the entire $155M quarterly equity compensation charge from the $224M operating loss leaves a loss. Nine-month SBC of $542M includes IPO effects. Neither a positive normalized EPS nor a meaningful starting P/E follows. The [Q3 release](https://investors.cerebras.ai/news-releases/news-release-details/cerebras-systems-delivers-record-revenue-third-quarter-2026) reports 41% core gross margin versus about 20% GAAP. Core guidance excludes costs that affect common shareholders.

**Demand and acceptance.** [The December 1 NVIDIA collaboration](https://investors.cerebras.ai/news-releases/news-release-details/cerebras-and-nvidia-collaborate-accelerate-agentic-inference) pairs GPU prefill with wafer-scale decode. Faster serial generation can shorten agent loops. Batch throughput, energy per paid token, model support and customer pricing decide whether the latency gain pays for a second fleet. GPU-only serving can still win on those dimensions. No incremental contract dollars enter from the announcement alone.

The following are annual averages and assumptions in USD millions, except MW, percentages and millions of shares. A is accepted, billable OpenAI MW, capped at the committed 750. B is other installed service MW, excluding systems sold. H is hardware recognized on delivery and acceptance. Sales equal A times annual net yield plus B times utilization times $8M plus H. Take-or-pay capacity earns once accepted even if idle. Utilization affects renewals and variable capacity. The $20B contract scale over 750 MW and three to four years suggests roughly $6.7–8.9M per MW-year before credits and mix. This is a proxy, not a disclosed tariff. Net yields include warrant reductions. B requires separate power and equipment. No 1.25GW option exercise assumed.

- **Scale (25%)** uses $7.5M and 80% utilization. Fast acceptance, additional hyperscalers and renewals sustain pricing. By 2031 the fleet requires 1.85GW, well beyond the anchor contract.
- **Delay (45%)** uses $6.5M and 60%. Partial credits and slower acceptance leave fixed costs underabsorbed. At FY2029 costs, operating break-even requires $1,470M / 39% = $3,769M of sales.
- **Impairment (30%)** uses $5M and 35%. Lost tranches and price competition strand leases. Equity receives zero after wind-down claims even if bridge capital is available.

These are judgment weights. The signed commitment and actual Q3 OpenAI revenue support conversion. The filed shortfall, concentration and lease exposure make delay the largest path. Scale requires both prompt delivery and diversification. There is no measured failure frequency for this issuer. The two surviving paths imply a 70% unconditional chance of positive operating income and FCF in both 2030 and 2031. Necessary financing failure belongs in the impairment bucket. Moving the whole delay path to failure cuts success to 25%. The 5% intact probability concerns the original timely-delivery thesis only.

| Path  |   FY |   A |    B |    H | Sales | GM % |  R&D | Other OpEx | SBC | EBIT |  D&A | ΔWC |  OCF | CapEx |   FCF | Equity |  Cash | Shares |
| ----- | ---: | --: | ---: | ---: | ----: | ---: | ---: | ---------: | --: | ---: | ---: | --: | ---: | ----: | ----: | -----: | ----: | -----: |
| scale | 2027 | 220 |  150 |  400 |  3010 |   38 |  900 |        400 | 400 | -156 |  600 | 301 |  843 |  3200 | -2357 |      0 |  3324 |    253 |
| scale | 2028 | 510 |  350 |  550 |  6615 |   46 | 1070 |        510 | 450 | 1463 | 1400 | 505 | 2801 |  3700 |  -899 |      0 |  2425 |    263 |
| scale | 2029 | 725 |  600 |  700 |  9978 |   51 | 1240 |        620 | 500 | 3229 | 2200 | 471 | 5080 |  3200 |  1880 |      0 |  4305 |    299 |
| scale | 2030 | 750 |  850 |  850 | 11915 |   54 | 1410 |        730 | 550 | 4294 | 2750 | 271 | 6721 |  2800 |  3921 |      0 |  8226 |    311 |
| scale | 2031 | 750 | 1100 | 1000 | 13665 |   55 | 1580 |        840 | 600 | 5096 | 2900 | 245 | 7581 |  2900 |  4681 |      0 | 12907 |    323 |
| delay | 2027 | 130 |  100 |  350 |  1675 |   25 |  800 |        350 | 350 | -731 |  500 | 114 |  205 |  3000 | -2795 |      0 |  2886 |    255 |
| delay | 2028 | 320 |  180 |  410 |  3354 |   33 |  900 |        410 | 350 | -203 | 1050 | 235 | 1162 |  3400 | -2238 |    102 |   750 |    272 |
| delay | 2029 | 510 |  260 |  470 |  5033 |   39 | 1000 |        470 | 350 |  493 | 1600 | 235 | 2304 |  2800 |  -496 |    496 |   750 |    318 |
| delay | 2030 | 620 |  350 |  530 |  6240 |   43 | 1100 |        530 | 350 | 1053 | 1950 | 169 | 3163 |  2100 |  1063 |      0 |  1813 |    334 |
| delay | 2031 | 660 |  430 |  590 |  6944 |   45 | 1200 |        590 | 350 | 1335 | 2050 |  99 | 3556 |  1850 |  1706 |      0 |  3519 |    350 |
| loss  | 2027 |  70 |   60 |  250 |   768 |    5 |  700 |        300 | 260 | -962 |  400 | -13 | -199 |  2900 | -3099 |      0 |  2583 |    258 |
| loss  | 2028 | 120 |   80 |  220 |  1044 |    8 |  630 |        275 | 230 | -821 |  750 |  39 |  210 |  2100 | -1890 |     57 |   750 |    276 |
| loss  | 2029 | 130 |   90 |  190 |  1092 |    0 |  560 |        250 | 200 | -810 |  850 |   7 |  323 |  1200 |  -877 |    877 |   750 |    327 |
| loss  | 2030 | 110 |   90 |  160 |   962 |  -10 |  490 |        225 | 170 | -811 |  750 | -18 |  217 |   450 |  -233 |    233 |   750 |    356 |
| loss  | 2031 |  80 |   80 |  130 |   754 |  -15 |  420 |        200 | 140 | -733 |  550 | -29 |   76 |   300 |  -224 |    224 |   750 |    387 |

**Cash bridge.** September cash plus investments of $7,360.8M excludes $444.0M restricted cash. Reserve all $829.1M loan principal once for foregone collections or repayment, then allow $850M Q4 burn (roughly Q3 burn). This leaves $5,681.7M modeled at year-end. The $850M undrawn facility is separate. The $8.5B of uncommenced leases and Note 17's subsequent $217.8M enter through occupancy costs in margins over time. Subtracting all nominal rents today would count them twice. Actual lease commencement schedules and termination recoveries remain unknown.

EBIT equals sales times GM less both expense columns. SBC and depreciation are embedded across costs. OCF approximates EBIT less 21% tax on positive EBIT plus D&A, SBC and noncash customer warrant amortization ($300/200/90M annually in table order), less 14% of incremental sales for working capital from an assumed $860M FY2026 GAAP base ($584M through September). No loss tax credit, interest income, incremental borrowing or cash return on retained balances. FCF deducts cash PP&E. CapEx peaks before full acceptance. Delayed deployment spends $9.2B through 2029 for 770 average service MW by then, about $12M per MW including replacement and advance purchases. These are budget constraints, not vendor quotes. Depreciation lags installation and approaches replacement spending. Shorter lives, slower collection or unmodeled lease ramps erode returns.

**Funding and ownership.** Maintain $750M minimum cash by issuing at a stressed $25 net per share. The delay and impairment paths breach that buffer late in 2028, roughly 23 months from January 2027 under uniform burn. Without funding, impairment exhausts cash in 2029. Delay bottoms near $152M that year if spending stays on plan. Required raises total $598M and $1,391M respectively. A revolver could bridge the former if available, with interest and refinancing risk. [CoreWeave's December financing](https://investors.coreweave.com/news/news-details/2026/CoreWeave-Advances-Financing-Strategy-to-Fund-Existing-Backlog-Through-2027/default.aspx) combines equity, warrants and asset funding even against contracted demand. Its [Q3 results](https://investors.coreweave.com/news/news-details/2026/CoreWeave-Reports-Strong-Third-Quarter-2026-Results/default.aspx) show $207M operating income on $3,661M revenue and $846M net interest expense. Even delay assumes 19% FY2031 EBIT margin versus that peer’s 6%. This requires a premium from proprietary silicon and high utilization. Debt-funded deployment could absorb most operating profit.

Start from 243.29M outstanding across A/B/N at September end. Grow prior shares by 4/5/6% annually for employee issuance and legacy awards, then add financing and 25/12/0M contingent shares in 2029. This approximates vesting, with no credit for strike proceeds. Loss-period diluted EPS excludes antidilutive awards. Do not stack every reserve on top. SBC is added back during explicit years and paid through dilution. Terminal cash margins charge ongoing awards economically with no further share growth.

**Separate engine work.** Support signed EBIT and OCF paths with dated capacity acceptance, net cash, credit offsets, minimum liquidity, contingent awards, financing waterfalls, insolvency and zero recovery. Test loss-to-profit transitions, no-financing failure and dilution before enabling per-share distributions. Block CAGR, exit P/E and Kelly when the starting basis is invalid. The private anchor preparation found no recent annual filing in the driver dataset. Registration and review lacked their prerequisite files, and scenario reconciliation independently requires positive EPS. No comparable scored pairs. Keep §4 historical.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Current: 0 shares; **long thesis closed** (`retired` tier, `maxWeight: 0.0`). Watchlist registration is retained only to preserve evidence and prediction history.
- Entry rule: none under the retired thesis. Any future entry requires a new thesis and a fresh valuation review.
- Add rule: disabled. `cbrs-openai-mra-intact-fy26` has resolved FALSE and cannot support the former add condition.
- Kill rule: executed 2026-11-13 after the Q3 delivery-shortfall disclosure.

### 6.2 Liquidity & execution

- No trade is indicated by this research-only record. The early-release windows and full lockup expiry have elapsed; use actual Form 4/144 evidence rather than treating releasable shares as sold shares.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- **OpenAI delivery bridge**: contemplated vs delivered/accepted MW by tranche, excused-delay treatment, final credits, term shortening, and cancellations.
- **RPO bridge**: new bookings vs delay credits, variable/pass-through estimate changes, term shortening, and terminations; $26.1B is not guaranteed core revenue.
- **Cash and fixed costs**: OCF, capex, simple FCF, commenced vs uncommenced leases, financing/dilution requirements.
- Q4 2026 core revenue vs $310–330M guide and core GM vs 47–49%; distinguish hardware/cloud mix and operating profit from other-income-supported core net income.
- Actual AWS/Oracle/Microsoft revenue and milestones; official Q3 supplemental deck/captions if retrievable; original SemiAnalysis report.
- Customer concentration, warrant amortization, core-vs-GAAP operating margin bridge, controls remediation, reliability cohort data, and realized cash ROIC.

### 7.2 New-thesis gates

- Delivery recovery without cancellations and with bounded final credits.
- Positive cash conversion and credible funding for the enlarged lease/capex stack.
- Actual customer diversification and margins that cover fixed capacity.
- No adverse loan/MRA remedy; primary evidence on OpenAI decode allocation.
- Until those gates produce a new underwrite, remain closed to entry rather than assigning cosmetic Bull/Base/Bear changes.

---

## 8. Evidence Log & Updates

Append-only log. Machine-readable records: `data/analysis/CBRS.evidence.jsonl`.

### 8.1 Consolidated scenario evidence (folded from retired `docs/thesis/CBRS/`)

- **Bull evidence (2026-10-14 seed + 2026-11-13 Q3 positives):**
    - RPO **$25.4B** at 2026-06-30 (from $24.6B at 2025-12-31), ~22% recognizable within 24 months, 43% in months 25–48. [Q2 2026 10-Q, fil_0001628280-26-056357] — confirm-pass verified @ 0.80.
    - OpenAI MRA (signed Dec 2025, [announced 2026-01-14](https://openai.com/index/cerebras-partnership/)): 750MW committed 2026–2028, incremental 1.25GW option to 2.0GW by end-2030; "valued at more than $20 billion" per S-1 — verbatim-confirmed.
    - AWS Commercial Agreement (June 2026): multi-year lease with exclusivity and minimum manufacturing-capacity guarantees; filings disclose Trainium3/CS-3 workload partitioning without a role split (official AWS PR describes Trainium prefill + CS-3 decode); Bedrock integration targeted Q1 2027. AMD disaggregated-inference partnership (up to 5× throughput, production Q4 2026).
    - Revenue $510.0M FY2025 (+76%); Q2 2026 $180.1M (+74% YoY); FY2026 core guide raised to $880–890M; CFO Komin: plan to "more than triple revenue in 2027." Core (non-GAAP) net loss only **$(6.9)M** in Q2 2026 excluding $377M IPO SBC and warrant amortization.
    - Supply-chain wedge (verbatim Q2'26 release): no HBM, CoWoS, or 3nm. CS-4 announced 2026-08-18 (3× WSE-3 Turbo, Nexus rack; claims up to 30× GPU-based solutions); CS-5/CS-6 roadmap targets doubling token speed YoY.
    - Liquidity at 2026-06-30: $7.4B cash+restricted + $1.2B securities + undrawn $850M revolver — confirm-pass verified @ 0.80. New cloud customers: Cognition, Lovable, Block, Figma, AlphaSense, GSK, CrowdStrike; EU capacity end-2026 → 200MW by 2027.
    - **2026-11-13 Q3 positives (preserved after thesis closure):** Q3 core revenue **$230.873M** (vs $214–216M guide), core cloud **$144.914M** (+272% YoY), core GM **41.0%**; Q4 core guide **$310–330M / 47–49% GM**; FY2026 core guide **$940–960M / 42–44% GM**; RPO **$26.1B** (33% first 24m, 44% months 25–48), OpenAI Q3 arrangement revenue **$72.4M**; Oracle/Microsoft agreements and 700 gross MW contracted for end-2027 delivery. The prior bull case is retired because the on-schedule OpenAI 750MW premise was falsified [Findings `6fa19047`].
- **Base evidence (2026-10-14 seed + 2026-11-13 invalidation):**
    - Revenue trajectory: $24.6M (2022) → $78.7M (2023) → $290.3M (2024) → $510.0M (2025, +76%); H1 2026 $373.5M (+84%). FY2025 GAAP NI +$237.8M included a one-time $363.3M forward-contract-liability extinguishment gain; non-GAAP net loss $(75.7)M.
    - Q2 2026 mix: cloud $126.0M vs hardware $54.1M (70% services). Concentration: G42 85% (FY2024) → MBZUAI 62% / G42 24% (FY2025) → Q2 2026 A 34% / B 32% / C 10% (A = MBZUAI, D = G42, ASC 850 related parties).
    - CFIUS resolved (G42 equity purchase withdrawal granted 2025-03-27; G42 option and May 2024 pricing/volume agreement terminated). Warrant amortization is a multi-year contra-revenue drag through Oct 2031 ($44.3M in Q2 2026). IPO: 34.5M Class A @ $185 (2026-05-15), net ~$6.2B; S&P DJI fast-track index entry effective 2026-05-25 (index identity SECONDARY).
    - **2026-11-13 invalidation:** Q3 10-Q disclosed delivered OpenAI capacity below the MRA-contemplated quantity before excused-delay adjustments (delays potentially through part of 2027). Credits began Oct 1; delays shorten affected tranche term day-for-day; uncured shortfall 90 days post-milestone triggers either-party termination election (<5% 2026 terminable-capacity figure is a forecast, not a cap). Former base scenario retained only as historical record [Findings `6fa19047`].
- **Bear evidence (2026-10-14 seed + 2026-11-13 Q3 miss):**
    - SemiAnalysis report (early Oct 2026): OpenAI "Ultrafast" mode claimed to run on Nvidia GPUs rather than Cerebras (~20% drawdown week of 2026-09-28, partially reversed on Sam Altman X post 2026-10-02) [SECONDARY, **unverified at original source**].
    - OpenAI entanglement: anchor customer + **$918.2M lender** (6% WC loan; accelerates on MRA termination other than OpenAI's material breach) + warrant holder (up to 33,445,026 Class N shares @ $0.00001; 10,033,508 exercised Jul 2026). MRA termination rights on missed tranche/SLA delivery; RPO excludes ≤1yr contracts and pass-through power costs beyond initial 250MW.
    - Receivables concentration: two customers = 76% of AR at 2026-06-30. Uncommenced data-center leases: ~$1.5B Q2 2026 + $753.4M Q3 2026 (mismatch with consumption contracts + liquidated damages).
    - Governance/controls: material weaknesses in ICFR; disclosure controls "not effective" at 2026-06-30; $531.2M unrecognized comp on CEO/CTO performance shares; Class B ~95% of votes. Insiders: 46 Forms 4 in first 4 months post-IPO with zero open-market buys (~1.29M shares sold at $161–$250; CEO Feldman 237,559 sh 2026-08-21 via 10b5-1; CTO ~726,540 sh).
    - Lockup expiry ~2026-11-09: up to ~171.1M shares releasable vs 103.2M Class A outstanding [424B4]. Pre-Q3 price $146.62 (2026-10-12, −21% vs $185 IPO; 52wk range $145.75–$385.00; post-Q1 −18%, post-Q2 −12–14%). TSMC sole-source foundry (PO basis); revocable UAE export licenses (D:1/D:4). Law-firm investigation announced 2026-07-21 [SECONDARY].
    - **2026-11-13 Q3 miss:** Kill trigger fired on disclosed OpenAI capacity-delivery shortfall (no tranche/full-MRA termination or loan default disclosed). 9M OCF **$(388.894)M**, capex **$1,046.059M**, simple FCF **$(1,434.953)M**; uncommenced leases rose to **~$8.5B** undiscounted. Q3 named revenue shares: MBZUAI **38%**, OpenAI **34%**, G42 **7%**; two customers **80%** of AR. OpenAI loan principal **$829.082M** after **$175.489M** cumulative non-cash credits (no cash payments). Core net income **$29.823M** vs core operating loss **$(33.108)M**; disclosure controls remained ineffective (no material misstatement disclosed). Transcript-only claims remain **UNVERIFIED** [Findings `6fa19047`].

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-25 – Seven-year specialist review

**Keep the research hold.** A separate analyst built new operating paths without the old model, prices or consensus. The coordinator had seen the December 24 comparison and set the 14% hurdle, terminal margins and financing stresses. The seven-year record was frozen separately before comparison. Independent calculation reproduced $33.93 per share, versus $22.64 in yesterday's five-year exercise. Neither is a registered fair value. The new base ramps to 535 accepted MW by 2028 versus 320 previously, assumes $11M gross annual revenue per accepted MW including pass-through, extends retention by two years and models specific award counts. The change cannot be attributed to duration alone.

| FY2033 outcome     | Weight | Sales ($B) | EBIT ($B) | FCF ($B) | Shares (M) | Discounted common recovery |
| ------------------ | -----: | ---------: | --------: | -------: | ---------: | -------------------------: |
| Impairment         |    30% |       2.07 |     −0.44 |    −0.04 |      272.6 |                         $0 |
| Partial renewal    |    50% |      10.57 |      2.09 |     2.03 |      295.1 |                     $29.97 |
| Expanded purchases |    20% |      28.61 |      9.92 |     8.44 |      329.2 |                     $94.72 |

The impairment stress assumes wind-down claims exhaust $3.39B of modeled cash despite no funding default. Returning all of it would add about $1.49 to weighted PV. The bull path supplies 56% of value and requires 1,800 average accepted MW by 2033, beyond the 750MW commitment. No incremental MW is booked solely from the NVIDIA announcement. The surviving paths assume 13% and 22% terminal after-tax operating margins before reinvestment, 3% and 3.5% growth and 14% and 20% incremental returns respectively. Discount accumulated cash plus the operating residual once on exit shares. At 13% and 15% weighted PV is $38.21 and $30.36. Matching the December 24 snapshot of $131.7539 requires a 6.42% flat discount rate with these cash flows and weights fixed. This inversion does not estimate the cost of capital.

**Funding.** Begin with $5.53B after reserving the loan once and allowing $1B Q4 burn. Maintain $500M cash, sweep surplus against up to $850M credit at an assumed 8% on opening draws and retire by 2031. No central path needs equity. Base cash bottoms at $909M in 2028. Bull draws $191M in 2028 and repays in 2029. A 25% increase in 2027–28 CapEx with unchanged output requires $678M base and $1.77B bull equity at $25 net per share, cutting weighted PV to $28.36. Without equity both breach the modeled floor in 2028. Annual timing can miss earlier deficits.

**Accounting sensitivity.** On the original December 24 paths, treating employee SBC as cash replacement instead of employee dilution increases required equity from $598M to $1.65B in delay and $1.39B to $2.39B in impairment. Omitting noncash customer warrant addbacks increases those estimates further to $2.25B and $2.84B. The new analysis keeps customer warrant amortization in reported sales, adds it back once in OCF and accounts separately for issued shares. These tests use different deployment and funding assumptions from today's paths.

**What would change the view.** The [public annual comparison](https://simplywall.st/stocks/us/semiconductors/nasdaq-cbrs/cerebras-systems/future) shows 2027/28 revenue of $2.985/7.292B and FCF of −$1.800/+$1.452B. New base sales of $2.983/6.755B produce −$3.319/−$1.303B FCF. The 2028 gap comes from $1.54B lower OCF and $1.21B more investment. Look for supplier financing, customer advances or lower deployed cost per MW before assuming earlier cash recovery. Check 220 average accepted MW in 2027, 535 in 2028, net credits, billable yield and positive FCF in 2029. Keep prior predictions intact for scoring. No positive EPS override, approved sizing, or change to the closed thesis. The ordinary joint review lacks an eligible annual anchor record and cannot represent a loss exit.

#### 2026-12-24 – Cash recovery under alternative deployment schedules

- Frozen before external comparison, §5.2 assumes no interim distributions. Discount year-five retained cash plus a growing perpetuity of sustainable owner cash at 14% for five years. The 2-point premium over the portfolio hurdle tests capital intensity. Explicit failure stays in scenario weights. Mature growth is 2.5%. Scale and delay retain 22% and 10.5% of sales after replacement, tax and compensation, below 2031 after-tax operating margins of 29.5% and 15.2%. These require renewals beyond current contracts. At 1.025 / (0.14 − 0.025) times cash margin, operating values are 1.96× and 0.94× sales. A separate flat-sales check capitalizing after-tax EBIT at 14% with maintenance equal to depreciation and no growth reinvestment gives 2.10× and 1.09×.
- Discounted recoveries per existing share are $63.83, $14.85 and $0. Weighted recovery is $22.64, or $28.21 at 12% and $15.77 at 18%. Issuance at $10 reduces delay to $13.33. Using the December 23 repository snapshot of $131, even scale would need $7.69B sustainable 2031 owner cash at unchanged ending cash and shares, equivalent to 56% of sales or ~$35B sales at 22%. A longer period of rapid growth could narrow this gap. No live target or inferred trading weight.
- The December 23 sales feed has $2.985B FY2027 (13 contributors), close to scale. At delay pricing and other sales this requires about 332 accepted MW versus 130. FY2027 vendor EPS lacks a comparable GAAP bridge. The [public annual table](https://simplywall.st/stocks/us/semiconductors/nasdaq-cbrs/cerebras-systems/future) observed December 24 shows FY2027/28 sales of $2.985/7.292B and FCF of −$1.800/+$1.452B. FY2028 implied CapEx is $2.739B on $4.191B OCF. Even scale trails by $2.35B ($1.39B less OCF and $0.96B more spending). Customer prepayments or partner-funded equipment could close that gap. Per-metric samples and later FCF years remain unverified. No consensus DCF.
- Of $26.1B September RPO, 33% suggests $8.61B within 24 months. Using $276M Q4 and uniform FY2028 timing, all sales through September 2028 reach $8.25B in scale and $4.47B in delay. Even those totals include new business. Delay requires material slippage or cancellations. Revisit at the FY2026 filing, then test FY2027 sales of $2.5B with 35% GAAP GM and burn above $2.5B separately. Require net credits, accepted MW, renewal pricing and funding disclosures before reopening.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.05`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: **Trips Gate 1 (`< 0.15`).** The Q3 2026 10-Q OpenAI delivery shortfall below MRA quantities—alongside delay credits, 90-day tranche-termination elections, `$(1.435)B` 9M simple FCF, and `~$8.5B` uncommenced leases—already fired §3.2's explicit kill trigger and closed the prior long thesis (`RETIRED` scenarios). Only a small residual reflects the remote possibility of retroactive excused-delay cure preserving the original thesis rather than requiring a fresh underwrite.
- Action:
    - **CLOSE_LONG / 0 shares.** Scheduled review remains `2027-03-31`.

#### 2026-11-13 – Q3 revenue beat, but OpenAI delivery miss closes the long thesis

- What happened:
    - Four-track Q3 deep research plus fresh-context confirm pass verified **15/15** load-bearing claims; findings: `docs/research/tickers/cerebras-q3-2026.md` (committed `6fa19047`). Q3 GAAP revenue was **$210.809M**, core revenue **$230.873M** (above the $214–216M guide), GAAP/core GM **20.0% / 41.0%**. FY2026 core guidance rose to **$940–960M**; Q4 core guide is **$310–330M** with 47–49% GM.
    - The Q3 10-Q discloses that, before possible excused-delay adjustments, Cerebras delivered **less OpenAI capacity than the MRA contemplated**, with delays potentially continuing through part of 2027. Credits began October 1 before excused-delay adjustment; an uncured shortfall 90 days after the relevant milestone gives either party a tranche-termination election. This is a disclosed delivery miss, not proof of tranche/full-MRA termination or loan default.
    - RPO was **$26.1B**, but includes variable/pass-through estimates and can decline on termination. Nine-month OCF was **$(388.894)M**, capex **$1,046.059M**, analyst simple FCF **$(1,434.953)M**; signed but uncommenced leases reached approximately **$8.5B**. Named Q3 revenue shares were MBZUAI 38% / OpenAI 34% / G42 7%.
    - Official call captions and the supplemental deck were not inspected. Transcript-only claims about land/power/shell causation, 2H27 recovery, RPO credit deductions, no cancellations, partner timing, and long-term margins remain **UNVERIFIED** and did not affect the decision.
- Impact on scenarios:
    - **The former Bull 0.25 / Base 0.40 / Bear 0.35 framework is retired, not reweighted.** Its on-schedule-capacity premise is invalid; assigning new probabilities without tranche-level evidence would create false precision. JSON scenario names are marked `RETIRED` solely to preserve history.
- Impact on assumptions:
    - `cbrs-q3-2026-core-revenue` resolved **TRUE**; `cbrs-openai-mra-intact-fy26` resolved **FALSE**. The other predictions remain open under their exact criteria. The old $50–70 entry range is withdrawn (`fairValueRange: null`); no replacement CAGR or EPS base is estimated.
- Action:
    - **CLOSE LONG THESIS / 0 shares.** The explicit delivery-miss kill rule in §3.2 was executed. Watchlist registration now serves only research/evidence history; any future entry requires a new underwrite.
- TODO:
    - Obtain delivered/accepted MW, final excused-delay/credit treatment, cancellations and an RPO bridge; reassess cash conversion and financing for the enlarged lease stack. Retrieve official supplemental/caption materials and the original SemiAnalysis report before promoting unresolved call/secondary claims.

#### 2026-11-07 – Feldman rebuts Culper; reliability relief is not an ROIC upgrade

- What happened:
    - Four-track deep research plus fresh-context confirm pass on Feldman's [2026-11-05 CEO response](https://www.cerebras.ai/blog/what-it-took-to-build-wafer-scale-and-why-it-lasts); findings: `docs/research/tickers/cerebras-wafer-scale-rebuttal.md` (commit `ad06a57b`). The response supplies specific company-asserted temperature, Arrhenius and <0.5% fleet-decommissioning evidence against a ~2-year physical-failure claim. SEC confirms the accounting-life change (**1.5–3** to **3–5** years) and the H1 ~$19.2M next-generation inventory charge, but not the technical/fleet figures. Culper's PDF returned 403 in both worker and orchestrator attempts, so secondary numerical retellings remain unverified.
- Impact on scenarios:
    - Unchanged: Bull 0.25 / Base 0.40 / Bear 0.35. The existing bear case is OpenAI decode migration + MRA/loan/fixed-cost stress, not Culper physical failure; reliability relief does not transfer probability to Bull.
- Impact on assumptions:
    - None to EPS CAGRs, exit P/Es, prediction probabilities or confidence. Add bounded positive reliability evidence and two open questions on independent durability data and commercial ROIC; do not treat this as refuting the separate SemiAnalysis claim.
- Action:
    - WATCH, 0 shares. The overdue 2026-10-29 review is closed by this entry; next review remains 2026-11-13 after Q3.
- TODO:
    - At Q3, seek TSMC/fleet-age reliability support, warranty/free-replacement and residual-value data, asset-level depreciation sensitivity, and OpenAI $/MW-year economics net of pass-through, service credits and replacement capex. Obtain the original Culper and SemiAnalysis reports before promoting their claims.

#### 2026-10-23 – Customer-economics deep dive + price-drop decomposition

- What happened:
    - Three-subagent deep research on the three-sided customer-financing structure; findings doc: `docs/research/tickers/cerebras-customer-economics.md` (confirm pass 6/6 PASS @ 0.60 floor + direct extraction from cached 10-Q/S-1 HTML). Key new verified facts: OpenAI warrant tranche structure (4.46M on loan funding + 5.57M on $40B-market-cap/fee trigger + 23.4M delivery-contingent deemed not probable; FV $82.02/sh); G42's two warrants (3.51M sh @ $0.01, ~$302M, no performance conditions, fully exercised); AWS warrant 90% conditional on undisclosed AWS payment thresholds (10%, ~$50M, vested at issuance); Q2 GAAP GM 14% with hardware at 2%; H1 FCF ≈ $(596)M; Q2's GAAP revenue suppression was mostly G42-linked ($41.8M), not OpenAI ($2.5M); full dilution inventory (~76M anti-dilutive + 25.8M unvested customer warrants + 91.5M plan/ESPP reserves vs 112.2M Class A). Corrections: filings describe Trainium3/CS-3 workload partitioning without a prefill/decode role split; "Bedrock Q1 2027" is press/IR-only.
    - Price fell $146.62 → $117.98 (Oct 22) → $108.94 (Oct 23; 52wk low $107.90) with **no company-originated catalyst** — zero SEC filings since Aug 12. Decomposition: Microsoft Maia 300 reveal (Oct 12), Oct 14 lockup tranche, TD Cowen (bookrunner) target cut $275→$175 (Oct 19), pre-Oct-28/Nov-9 positioning; SemiAnalysis claim still only X posts, Altman's "close partner" post neither confirms nor denies. Q3 earnings confirmed for **Nov 12 AMC**.
- Impact on scenarios:
    - Unchanged: Bull 0.25 / Base 0.40 / Bear 0.35. The drop is supply + unresolved anchor-customer doubt, not new primary information; the deep dive confirmed the structure the scenarios already price.
- Impact on assumptions:
    - None to scenario parameters. Derived block refreshed: at $108.94 (the decline extended from $117.98 on Oct 22) the scenario-weighted expected CAGR is ≈ +2.5% (was −3.4% at $146.62) — still far below the 12% hurdle; entry zone $50–70 unchanged.
- Action:
    - WATCH (no position; $117.98 still ~1.7× the top of the entry zone). Q3 print Nov 12 AMC is now the single next catalyst, landing after the Nov 9 full lockup expiry.
- TODO:
    - Watch Oct 28 window absorption and post-Oct-14 Form 4 cadence; Q3 10-Q: AWS revenue emergence (lease-commencement conditions were unsatisfied at Jun 30), warrant-amortization trajectory, and any OpenAI-tranche language; resolve the SemiAnalysis question at source when the Q3 print forces disclosure.

#### 2026-10-14 – Third-party article review: Ultrafast hardware swap + lockup calendar

- What happened:
    - Reviewed a third-party research piece on GPT-6.1 Sol Ultrafast moving from Cerebras to Nvidia, the SemiAnalysis critique, and the lockup. Confirm pass against primary sources: (1) lockup early-release calendar **verified verbatim from the S-1** — 6.7% of Eligible Securities on Aug 19 / Sep 2 / Sep 16, 8.9% on Sep 30 / **Oct 14 / Oct 28**; the market's "Sep 30 all-clear" narrative is wrong, two windows remain; (2) Q2'26 earnings release **verified**: core cloud revenue +287% YoY, >600MW data-center capacity live/contracted for delivery by end-2027, manufacturing >10x in 2026 (Flex/Sanmina/Rocket EMS), TSMC wafer supply secured; (3) the article's per-year MRA delivery schedule (250/500/750MW by YE2026/27/28) **not found in the 10-Q or S-1** — held as unverified.
- Impact on scenarios:
    - Unchanged: Bull 0.25 / Base 0.40 / Bear 0.35. The article's three-hypothesis framing (swapped out / sold out / heterogeneous inference) sharpens the SemiAnalysis question but adds no primary fact that moves probabilities.
- Impact on assumptions:
    - None. Monitoring upgraded: the article's four-step chain (deployment → utilization → cloud revenue → gross margin) adopted into §7.1.
- Action:
    - WATCH (no position; price ~$149 still >2× the $50–70 entry zone). One new prediction registered: `cbrs-ye2026-250mw-delivery` (P=0.55, resolves on FY2026 10-K) — tests both the existence of the per-year tranche schedule and execution against it.
- TODO:
    - Verify the 250/500/750MW schedule against the 424B4 or MRA exhibit; read the original SemiAnalysis report; watch Oct 28 window absorption.

#### 2026-10-14 – Initial thesis from deep-research run

- What happened:
    - First coverage. Findings doc: `docs/research/tickers/cerebras-systems.md` (3-subagent deep research; confirm pass 6/6 PASS @ 0.80 vs Q2 2026 10-Q `fil_0001628280-26-056357`; 3 S-1 claims verbatim-confirmed by direct extraction after reproducing the S-1 processor failure).
- Impact on scenarios:
    - Initial probabilities set: Bull 0.25 / Base 0.40 / Bear 0.35.
- Impact on assumptions:
    - EPS base = $1.00 FY2027 core non-GAAP proxy; entry PE ~147×.
- Action:
    - WATCH (no position). Four dated predictions registered (`data/analysis/CBRS.json`); review 2026-11-15 (post-Q3 print + lockup).
- TODO:
    - Read the original SemiAnalysis report before the lockup window; resolve Customer B identity; confirm lockup share count from the 424B4.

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
    - Contemplated vs delivered, energized, customer-accepted and utilized MW by OpenAI tranche; which delays are contractually excused?
    - Final net delay credits, day-for-day term shortening, tranche cancellations and the resulting RPO bridge.
    - Funding terms for the ≈$8.5B uncommenced-lease stack and capex; when do OCF and FCF after capex turn positive?
    - Can AWS, Oracle and Microsoft convert agreements/milestones into disclosed revenue without preferential terms destroying margins?
    - OpenAI future decode allocation: original SemiAnalysis report still unread; the closure decision does not depend on resolving it.
    - Did the initial ≈250MW delivery milestone occur in 2026? Resolve the existing prediction only from its designated FY2026 10-K or Q4 materials.
    - Can official supplemental materials/captions substantiate transcript-only claims about delay causation, 2H27 recovery, RPO credit deductions and cancellations?
    - Controls remediation, independent fleet-reliability evidence, and realized cash ROIC.
- Planned research:
    - Re-underwrite only after tranche-level delivery/credit/cancellation and cash-flow evidence arrives; obtain the official Q3 supplemental deck/captions and original SemiAnalysis report.
    - Preserve this document as the closed-thesis record. Any future long candidate should be authored as a new thesis rather than silently changing the retired probabilities.
