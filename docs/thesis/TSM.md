# TSM – Investment Thesis (Fermat–Pascal + Kelly System)

- **Ticker / Name**: TSM – Taiwan Semiconductor Manufacturing Company Limited
- **Date**: 2026-12-24
- **Time Horizon**: 5 years
- **Benchmark (annual)**: 6.5% (SP500)
- **Target CAGR (Hurdle)**: 12%
- **Findings docs**: [initial thesis](../research/tickers/tsm-initial-thesis.md) (2026-12-21; source-only local independent confirmation; no subagent used)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 10000
    - Kelly scale: 0.35

- **Position**
    - Watchlist: 0 shares (tracked via `data/analysis/watchlist.json`); live portfolio data is pipeline-owned — see `data/analysis/TSM.json`.
    - Constraints: min 0%, max 5%
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/TSM.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - One operating segment: pure-play semiconductor foundry. TSMC manufactures leading-edge and specialty logic semiconductors and provides advanced packaging, testing, mask-making, and related services.
    - Q3 2026 wafer revenue mix was N2 8%, N3 33%, N5 28%, and N7 10%; technologies at 7nm and below were 79%. HPC represented 68% of revenue and smartphones 21%.
- Geography / customer concentration:
    - Customer A and customer B represented 19% and 17% of FY2025 revenue. North American customers represented 75% of FY2025 revenue.
    - Manufacturing is concentrated in Taiwan, with expanding overseas production in Arizona, Japan, and Europe and a newly disclosed Texas 2nm investment. Geographic expansion adds resilience and customer proximity but also cost and execution complexity.
- Business model in one sentence:
    - TSMC converts process R&D, manufacturing yield, scale, advanced packaging, and customer trust into wafer and packaging revenue while remaining neutral to its customers' end products.

### 1.2 Why this is in my universe

- Thesis type:
    - High-quality, capital-intensive compounder with cyclical and concentration risk; zero-share `WATCH` onboarding.
- My edge / variant perception vs market:
    - TSMC’s process lead and customer relationships support strong near-term demand. The model allows a slower ramp than FY2027 consensus. Base EPS growth slows to 8.13% in Years 3–5 as new fabs come online. The key question is how much cash each new fab earns after equipment and operating costs.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/TSM.json` (`market` auto-refreshed by `sync_configs`; `derived` recomputed from scenarios and market data) and the analysis lab. Dated prices, vendor multiples, and engine outputs belong strictly in §8.2 and `decision_journal`.

Valuation basis controls:

- The ADR trades in USD while the company reports in TWD; one ADS represents five common shares. FX conversion must be explicit in any enterprise-value or per-share cross-check.
- Use FY2026 estimated diluted ADS earnings at time zero. Compare the sum of quarterly ADR earnings with common-share earnings translated at a single exchange rate (§8.2). Keep forward earnings at their forecast date.
- Yahoo enterprise-value ratios are not used for TSM or UMC because their market caps are USD while the EV fields are TWD.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **Process technology and yield:** long design-in cycles, process learning, and volume yield make leading-node manufacturing difficult to replicate.
    - **Scale and utilization:** the installed production base spreads R&D and fixed fab costs; cross-node optimization increases effective output.
    - **Advanced packaging:** integrated leading-edge wafer and packaging capability is increasingly important for large AI/HPC systems.
    - **Customer trust and neutrality:** customers can share multi-year roadmaps without buying from a competing end-product vendor.
- Moat durability / erosion paths:
    - Durability depends on timely N2/N2P/A16/A14 ramps, advanced-packaging leadership, high utilization, and disciplined pricing.
    - Erosion could come from customer multi-sourcing or in-sourcing, competitor yield improvements, packaging bottlenecks, poor overseas economics, or supply restrictions.

### 2.2 Unit economics & returns

- Unit / contract economics:
    - Leading-node wafers carry high R&D, tool, and fab fixed costs. Yield, utilization, node mix, pricing, and depreciation determine marginal profitability. Advanced packaging adds another capacity and yield dimension.
    - Overseas fabs currently dilute gross margin; scale and productivity must offset higher regional costs over time.
- Returns on capital:
    - FY2025 gross margin was 59.9%, operating margin 50.8%, and FCF margin 26.3%. Normalized 20%-tax ROIC was approximately 45.6% on year-end equity + debt − current cash/securities; net debt/simple EBITDA was approximately −0.76×.
    - FY2025 OCF was NT$2,274.9756bn and PP&E purchases NT$1,272.4105bn, producing NT$1,002.5651bn FCF. High current returns do not eliminate the risk of lower incremental returns on the 2026–2028 investment wave.
- Cyclicality:
    - Utilization and margins remain sensitive to semiconductor inventories, customer capex, end-demand, pricing, and product transitions even with a stronger structural AI driver.
- QMJ Quality Scorecard:
    - **Profitability & cash conversion:** FY2025 margins and FCF are excellent, but forward owner earnings must be judged after the current CapEx ramp rather than from trailing FCF alone.
    - **Profitability growth:** 2022–2025 revenue CAGR was approximately 19.0%; Q3 2026 showed further acceleration. Five-year persistence remains unproven.
    - **Safety:** large net cash and low leverage provide resilience; customer and manufacturing concentration remain material non-financial exposures.
    - **Payout & dilution discipline:** FY2025 SBC was NT$1.5502bn and diluted share count changed little. Management remains committed to steadily increasing cash dividends while prioritizing capacity investment.

#### Peer comparison

Common conventions: fiscal 2025 issuer filings; FCF = OCF − PP&E purchases; ROIC = operating profit × 80% / (year-end equity + debt − current cash/securities); leases included. UMC noncurrent strategic equity holdings and GFS noncurrent securities are excluded from current liquidity. Live P/E is pipeline-owned; dated peer multiples and vendor limitations are recorded in the research dossier rather than copied into this living thesis.

| Ticker | Rev CAGR (3Y) | Gross / Op / FCF Margin |   ROIC | Net Debt / EBITDA | P/E basis                                  | Moat Edge vs. Subject                                                                   |
| ------ | ------------: | ----------------------: | -----: | ----------------: | ------------------------------------------ | --------------------------------------------------------------------------------------- |
| TSM    |        ~19.0% |   59.9% / 50.8% / 26.3% | ~45.6% |           ~−0.76× | Pipeline-owned ADR P/E                     | Leading-node scale, yield, packaging, customer trust                                    |
| GFS    |        ~−5.7% |   24.9% / 11.7% / 14.9% |  ~6.0% |           ~−0.64× | Pipeline-owned USD P/E; low-EPS distortion | Specialty footprint, but lower returns and recurring disclosed ICFR material weaknesses |
| UMC    |        ~−5.2% |   29.0% / 18.5% / 20.8% | ~11.1% |           ~−0.48× | Pipeline-owned ADR P/E                     | Cheaper mature-node exposure, but weaker growth and leading-edge position               |

- Better-rival check:
    - Neither direct peer offers a superior combined moat, growth, return, and balance-sheet profile. UMC may be cheaper, but lower structural returns and weaker leading-edge exposure prevent a simple lower-P/E substitution. GFS lacks TSMC's profitability and has disclosed control weaknesses. TSM still needs a valuation margin of safety; operational superiority alone is not an entry signal.

### 2.3 Management & capital allocation

- Management quality:
    - Management has executed successive leading-node ramps while maintaining high margins and returns. Q3 2026 results exceeded revenue guidance, but future forecast credit must be earned through N2/A14 and overseas execution.
- Capital allocation:
    - Capital is prioritized toward leading-edge process, specialty technology, advanced packaging, and geographic capacity. Net cash supports the investment wave; dividends are intended to increase steadily.
    - The key discipline test is whether revenue and FCF ultimately outpace capital growth, not whether CapEx itself is large.
- Alignment / governance:
    - Related-party transactions with VIS, SSMC, Xintec, and GUC are disclosed, with terms not significantly different from third-party terms. FY2025 related-party sales were NT$33.2264bn and purchases NT$4.9916bn.

#### Cross-quarter management claim tracker

| Quarter / Event | Operating Question         | Management Claim & Conditions                                                                                                                                    | Subsequent Actions & Verified Outcome                                                           | Delta                                                    |
| --------------- | -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| 2025-Q4         | FY2026 growth and CapEx    | Expected FY2026 USD revenue growth close to 30% and CapEx US$52–56bn; formal 2024–2029 AI accelerator CAGR guide mid-to-high-50s%, overall revenue CAGR near 25% | Q3 2026 raised FY2026 growth to around 44% and reiterated CapEx US$60–64bn                      | `strengthened`                                           |
| 2025-Q4         | Overseas-fab profitability | Early-stage overseas-fab dilution 2–3 pp, widening to 3–4 pp later; through-cycle gross margin at least 56%                                                      | Q3 2026 expected FY2026 dilution closer to 2%, still widening to 3–4 pp in the next few years   | `narrowed` near-term; long-term `continued`              |
| 2025-Q4         | N2 execution               | N2 entered high-volume manufacturing in Q4 2025 with good yield; N2P and A16 volume production scheduled for 2H 2026                                             | N2 reached 8% of Q3 2026 wafer revenue; N2 annual capacity expected to more than double in 2027 | `strengthened`                                           |
| 2026-Q3         | AI accelerator outlook     | Demand described as extremely robust; prior CAGR “probably will be higher,” but no new numerical range issued                                                    | November revenue remained +63.5% YoY; no formal replacement CAGR located                        | `unverified` as a numeric raise; qualitative `continued` |
| 2026-Q3         | A14 roadmap                | Risk production on track for 2027 and volume production in 2028                                                                                                  | Future commitment; no subsequent annual report yet                                              | `continued`, outcome pending                             |
| 2026-Q3         | Capital efficiency         | CapEx from 2026–2028 expected to be significantly higher than the prior three years; if execution is successful, revenue growth should outpace CapEx growth      | December 23 filing details November approvals. Timing and returns remain open.                  | `continued`, outcome pending                             |

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 5 years)

- Volume drivers:
    - AI/HPC accelerator, CPU, and networking demand; high-end smartphone recovery; N2/N3 and advanced-packaging capacity ramps.
- Price / mix:
    - Leading-node and advanced-packaging mix, strategic pricing, customer bargaining, and potential multi-sourcing.
- Margin drivers:
    - Yield, utilization, productivity, cross-node optimization, N2/A14 depreciation, overseas dilution, and FX.
- Balance sheet:
    - Net cash funds investment without near-term financing dependence; future FCF conversion determines capacity for dividends and buybacks.
- Optionality:
    - A14, larger advanced-packaging formats, new geographic capacity, and broader AI-related silicon content.

### 3.2 Risk map and thesis killers

- Structural risks:
    - AI/HPC demand digestion, leading-node customer multi-sourcing or in-sourcing, competitor process/packaging progress, and export or supply restrictions.
    - Two customers represented 36% of FY2025 revenue; North American customers represented 75%.
- Financial risks:
    - Higher CapEx and depreciation reduce FCF and incremental ROIC if demand or pricing normalizes. Overseas fabs create 3–4 pp expected gross-margin dilution in coming years.
    - Purchase commitments, performance guarantees, and unrecognized contingencies require monitoring despite recognized leases and no disclosed material off-balance-sheet arrangements.
- Governance / headline risks:
    - The Marlin patent contingency was not reliably estimable. IFRS 18 implementation and related-party transactions require continued review.
- Explicit thesis-kill triggers:
    - Sustained leading-edge underutilization plus consolidated gross margin below 56% without a credible recovery path.
    - N2/A14 execution failure causing material leading-node share loss.
    - A major customer loss or adverse capacity renegotiation that structurally impairs growth and pricing.
    - Elevated capital spending combined with persistent deterioration in FCF conversion and incremental ROIC.

#### Market reaction function (historical shocks)

The mechanical two-year weekly screen identified the following moves; weekly volatility was 5.04%. Attribution is deliberately cautious. Full source limitations are in the research dossier.

| Period                  |    Move | Catalyst                                                        | Noise vs. Thesis-Killer                                     |
| ----------------------- | ------: | --------------------------------------------------------------- | ----------------------------------------------------------- |
| 2026-11-09 → 2026-11-16 | −20.07% | Coincided with broad semiconductor/AI selloff                   | Sentiment shock unless demand or guidance also deteriorates |
| 2026-11-16 → 2026-11-23 | +10.87% | Coincided with sector rebound                                   | Reversal noise                                              |
| 2025-03-24 → 2025-03-31 | −11.16% | Coincided with tariff and demand concerns                       | Fundamental only if orders/margins subsequently weaken      |
| 2025-05-05 → 2025-05-12 | +10.03% | Coincided with tariff relief                                    | Multiple/sentiment response                                 |
| 2026-02-23 → 2026-03-02 |  −9.53% | Macro/sector co-movement; single catalyst unverified            | Do not infer thesis break from price alone                  |
| 2026-03-30 → 2026-04-06 |  +9.31% | Macro/sector co-movement; single catalyst unverified            | Do not infer acceleration from price alone                  |
| 2025-06-16 → 2025-06-23 |  +9.10% | Macro/sector co-movement; single catalyst unverified            | Unattributed market move                                    |
| 2026-06-08 → 2026-06-15 |  +9.01% | Coincided with higher-CapEx and AI supply-constraint narratives | Require evidence of returns on added capacity               |

- Short-term price drivers vs. long-term fundamentals:
    - Prices react immediately to quarterly guidance, AI capex narratives, capacity constraints, FX, and margin optics. Five-year owner earnings change when technology share, pricing, utilization, capital efficiency, customer concentration, or supply continuity changes. Unattributed large moves are not automatic Gate 1 signals.

---

## 4. Scenario Design – Fermat–Pascal Three States

This section documents the JSON `scenarios` block. Each scenario applies a two-year near-term EPS CAGR followed by a three-year fade. No optional `drivers` block is used.

### 4.1 Shared baseline assumptions

- Starting EPS: FY2026E override of $17.1381 per ADS from the operating bridge below. Replace after results. Official/vendor reconciliation is dated in §8.2.
- Starting PE: computed by the engine from live pipeline price and EPS; dated snapshots belong only in §8.2.
- Time horizon: 5 years.
- Balance sheet / share count:
    - Net cash remains a buffer through the investment cycle. SBC dilution is currently small; no material share-count reduction is assumed.
- Macro / regime assumptions:
    - AI/HPC remains the main incremental driver, but non-AI markets, memory/component costs, export rules, and customer capex affect the cycle.
- Secondary valuation cross-check:
    - A unified-USD EV/FCF calculation uses ADR-equivalent market cap less Q3 net cash and FY2025 FCF translated at the dated USD/TWD rate. The dated result is recorded in §8.2: it is backward-looking, not a normalized forward yield during the CapEx ramp.
    - This check warns against combining aggressive EPS growth with an aggressive exit multiple and avoids Yahoo's mixed-currency ADR EV fields.

#### Annual operating bridge

USD billions except percentages and diluted USD per ADS. FY2026 is an estimate at time zero. The annual filing anchor begins in FY2026, while the rolling investment horizon runs from FY2027 through FY2031.

| FY | Advanced wafers | Other wafers | Packaging & other | Sales | GM | EBIT margin | Net margin | D&A | Cash uses | OCF | CapEx | FCF | EPS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|2026E|120|32|24|176|66.5%|58%|50.5%|26|4|110.88|62|48.88|17.14|
|2027E|153|33|33|219|65%|56%|49%|35|6|136.31|80|56.31|20.69|
|2028E|181|34|41|256|63%|54%|47%|46|7|159.32|90|69.32|23.20|
|2029E|204|35|48|287|62%|53%|46%|56|7|181.02|95|86.02|25.46|
|2030E|222|37|54|313|61%|52%|45%|64|6|198.85|98|100.85|27.16|
|2031E|239|38|61|338|61%|52%|45%|70|6|216.10|100|116.10|29.33|

- **Units.** [20-F, translation note and diluted EPS table](https://www.sec.gov/Archives/edgar/data/1046179/000162828026025362/tsm-20251231.htm) gives 25,930.6m diluted ordinary shares / 5 = 5,186.12m equivalent ADS. Hold flat given small historic issuance. Translate totals once, divide earnings by ADS equivalents. FY2025 IASB EPS NT$65.47 × 5 / 31.37 = $10.44 at the convenience rate. [Local reporting](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000201/tsm_20260416.htm) gives NT$66.25 diluted. Use local quarterly economics prospectively, with no addbacks or second dilution adjustment. Q3 NT$29.43 × 5 / (1494.24 / 46.72) rounds to $4.60. The pipeline takes vendor trailing EPS and lacks TSM in its XBRL ADS map. Exclude unverified EV and XBRL ratios.
- **Starting point.** [Eleven months](https://pr.tsmc.com/english/news/3361) plus NT$549.28bn December gives NT$5,596.8bn at a constant planning rate of NT$31.8/USD from the [Q4 outlook](https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/eba4fac72873bf546b669bd2b5d973df5c93215d/TSMC%203Q26%20Transcript.pdf). This implies roughly $53.4bn Q4. Applying 50.5% to full-year sales yields $88.88bn. Against nine-month sales, EBIT and parent income of NT$3,898.727bn, NT$2,302.014bn and NT$2,042.106bn, Q4 implies 55.6% operating and 46.2% net margins. This stresses the operating guide floor by 0.9 points for ramp costs. At midpoint operating margin and 16% marginal tax, EPS rises roughly $0.16. FX is a scenario assumption, not the actual full-year average. NT$33 at fixed local earnings reduces USD EPS 3.6%.
- **Output and pricing.** These are modeled buckets within one segment. Apply Q3's 79% advanced wafer mix to an assumed $152bn wafer pool. Packaging and other services take the residual, so HPC demand never adds a second revenue stream. N2 more than doubling from a small base supports 2027 advanced shipments +15% and blended price/mix +10.9% ($153bn). Annual volume growth then fades to 11%, 8%, 6%, 5%, requiring roughly 6.6%, 4.4%, 2.7%, 2.5% mix gains. CoWoS area per accelerator and greater attach drive services faster until competing integration limits pricing. Test this path against actual wafer shipments and outsourced assembly. A 10% shortfall in 2031 advanced output costs $23.9bn sales before fixed-cost leverage.
- **Margins.** Start near Q3 utilization, assume a decline from 95% to 90% by 2030. Overseas drag widens from about two to 3–4 points, with another two points from lower absorption and two from mix and successive ramps net of yield learning. These effects include depreciation. Operating costs settle at 9% of revenue. Model a roughly 16% tax rate and about two points of pretax net nonoperating income, rounded. Retain SBC. Incremental after-tax EBIT from 2026 to 2031 is $61.8bn at 16%. Divide by $192bn cumulative 2027–31 net CapEx plus $32bn cash uses for a rough 28% return. This proxy omits construction lags and treats all uses as invested capital.
- **Cash.** OCF equals parent earnings plus D&A less working capital and other net uses. [Q3 report, p.5](https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/f83780000ddc0c3b48e57a87eab6814c4ab35058/3Q26%20ManagementReport.pdf) separates US tax credits in investing flows. Exclude these from recurring OCF and gross PP&E spending. [Nine-month financial statements, pp. 3–4](https://investor.tsmc.com/schinese/encrypt/files/encrypt_file/qr/phase4_reports/2026-10/e18db1d00f041c8d37a90dedbcb150518d8277d9/FS.pdf) show OCF NT$2,402.117bn and D&A NT$584.192bn, implying Q4 NT$1,123.87bn and NT$242.61bn at planning FX. FY2026 budget midpoint requires $21.36bn Q4 spending after $40.64bn. The 20-F PP&E policy uses five-year straight-line machinery lives. Assuming three quarters of spending is short-lived equipment gives a 15% gross annual charge per cohort. Model about 15% of prior spend enters incremental annual depreciation through 2029, then smaller net increases as older tools roll off. CapEx falls from 36.5% of sales in 2027 to 29.6% in 2031 as utilization normalizes.
- **State weights.** One segment with concentrated buyers and lumpy fabrication cycles allows either order digestion or price pressure to produce Bear. N2 demand, packaging and repeated guidance upside support Bull. Allocate half to normalization and split the residual equally. These are subjective cycle priors with few observations. Keep existing within-state sigmas given sparse calibration. No blockade premium in any state or rate.
- **Exit economics.** Discount ten further years of 80% earnings conversion at 10% (4% nominal assumption plus six points for equity and cycle risk), then 85% conversion with 3% nominal growth (2% inflation plus 1% real). Growth of 4%, 8% or 11.8% during the transition supports roughly 13×, 18× or 23×. This requires continued high incremental returns. A direct perpetual fade is the stricter cash check in §8.2.

### 4.2 Bull Case – Durable AI Ramp & Capital Efficiency

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: 0.125 (Years 3–5; `nearTermCagr` 0.24 for 2 years)
    - `valuation.exitPe`: 23

#### 4.2.1 Narrative (world description)

- AI/HPC demand remains structurally strong; N2, N2P, A16, and A14 execute on schedule. Advanced packaging expands with customer requirements, TSMC preserves pricing and yield, and overseas scale limits dilution.
- Revenue and owner earnings grow fast enough to justify the capital wave, while net cash and dividends remain resilient.

#### 4.2.2 Key assumptions

- Revenue / volume: N2 capacity more than doubles in 2027, AI/HPC remains supply-constrained, and A14 enters production on schedule.
- Margin structure: leading-node mix, utilization, yield, and productivity offset overseas and new-node dilution.
- Capital allocation: elevated CapEx generates strong incremental returns; no dilutive equity raise is needed.
- Optionality realized: advanced packaging and broader AI silicon demand extend the growth runway.

#### 4.2.3 Why these numbers are reasonable

- Sustained utilization and larger packages lift earnings to $37.52 by 2031. Continued technological leadership supports the longest premium growth runway.

#### 4.2.4 Evidence & supporting material (Bull)

- Q3 2026 results and guidance, N2/A14 roadmap, official long-term targets, current customer demand signals, and superior peer returns. See `data/analysis/TSM.evidence.jsonl` and the [research dossier](../research/tickers/tsm-initial-thesis.md).

### 4.3 Base Case – Process Ramp Then Normalization

- JSON mapping:
    - `prob`: 0.50
    - `growth.epsCagr`: 0.081261 (Years 3–5; `nearTermCagr` 0.163501 for 2 years)
    - `valuation.exitPe`: 18

#### 4.3.1 Narrative (world description)

- N2 scales through FY2028, then AI/HPC growth normalizes while smartphones and other platforms contribute moderately. Leading-edge share remains strong, but new-node depreciation and overseas costs prevent permanent peak margins.

#### 4.3.2 Key assumptions

- Revenue / volume: near-term capacity ramps broadly match official plans; growth becomes less supply-constrained after FY2027.
- Margin structure: through-cycle gross margin remains at or above management's 56% target but below the strongest cyclical readings at times.
- Capital allocation: CapEx remains elevated before revenue and FCF gradually catch up; dividends grow without meaningful dilution.

#### 4.3.3 Why these numbers are reasonable

- The model uses the 2027 operating estimate and preserves the 2028 and 2031 earnings targets. Cash conversion recovers with slower reinvestment.

#### 4.3.4 Evidence & supporting material (Base)

- FY2025 financial baseline, Q3 2026 trajectory, capacity plans, official through-cycle margin target, overseas-dilution guidance, and large net-cash position. See `data/analysis/TSM.evidence.jsonl` and the [research dossier](../research/tickers/tsm-initial-thesis.md).

### 4.4 Bear Case – Capacity Digestion & Margin Reversion

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: 0.045 (Years 3–5; `nearTermCagr` -0.04 for 2 years)
    - `valuation.exitPe`: 13

#### 4.4.1 Narrative (world description)

- AI orders or leading-edge pricing normalizes after capacity is committed. Utilization falls, depreciation remains fixed, overseas dilution persists, and customers gain bargaining power.

#### 4.4.2 Key assumptions

- Revenue / volume: growth slows materially after FY2027 as customers digest inventory, multi-source, or reduce accelerator capex.
- Margin structure: lower utilization, price/mix pressure, new-node depreciation, and overseas costs compress earnings.
- Capital allocation: FCF conversion weakens while committed capacity spending continues; capital returns become more constrained.

#### 4.4.3 Why these numbers are reasonable

- Underloading initially reduces earnings before modest recovery. Lower post-horizon pricing power limits returns on replacement tools.

#### 4.4.4 Evidence & supporting material (Bear)

- Customer concentration, US$60–64bn FY2026 CapEx, overseas-dilution guidance, historical semiconductor cyclicality, weaker direct-peer economics, and the static EV/FCF warning. See `data/analysis/TSM.evidence.jsonl` and the [research dossier](../research/tickers/tsm-initial-thesis.md).

#### 4.4.5 Tail risks beyond modeled Bear

- Severe manufacturing-supply interruption, broad trade restrictions, catastrophic yield failure, or other events that impair operations beyond normal cyclical digestion. These are not embedded again in Bear probability, growth, and exit multiple, avoiding tail triple-counting.

---

## 5. Quantitative Summary & Model Check

Pipeline-owned outputs computed by `scripts/analysis/sync_configs.py --ticker TSM` and the frontend decision engine — see `data/analysis/TSM.json`:

- Expected annualized return: `derived.expectedCagr`
- Expected exit multiple: `derived.expectedMultiple`
- Fair value range: `derived.fairValueRange`; dated `V_buy` / `V_fair` outputs appear in §8.2 and `decision_journal`
- Kelly outputs: `derived.kelly.fullKelly` and `derived.kelly.scaledKelly`

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5% (`SP500`)
- Target (hurdle) CAGR: 12.0%
- Commentary:
    - Post-sync results are recorded only in §8.2 and `decision_journal`. Entry requires both valuation clearance and continued fundamental quality; a positive scratch expectation alone is not a purchase instruction.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 0% (`WATCH` — zero shares)
    - Max allowed: 5% (`position.constraints.maxWeight = 0.05`, probation watchlist tier)
    - Model-justified max: see `data/analysis/TSM.json` `derived.kelly.scaledKelly`
- Entry / add rules:
    - Require clearance of the §8.2 research hold. Consider a starter only below the current Gate 2 `V_buy` with expected CAGR at least 12%, positive scaled Kelly, and no deterioration in N2 execution, customer commitments, or through-cycle margin/ROIC.
    - Recalculate after Q4/FY2026 results rather than anchoring to the onboarding snapshot.
- Trim / exit rules:
    - Any future holding would be reassessed on a Gate 1 thesis break, structural margin/share loss, persistent capital-efficiency deterioration, or expected CAGR below the 6.5% benchmark.

### 6.2 Liquidity & execution

- Liquidity considerations:
    - NYSE ADR with large institutional trading volume; ordinary watchlist-sized orders should not face a capacity constraint. USD/TWD translation remains a valuation consideration, not an execution instruction.
- Execution notes:
    - Not applicable while `WATCH` at zero shares. Any future order would use limit-based execution rather than chase a shock rebound.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - N2/N3/N5 wafer revenue mix, HPC share, N2 annual capacity, advanced-packaging progress, A14 schedule, and customer concentration.
- Financials:
    - USD and TWD revenue growth, gross/operating margin, OCF, CapEx, FCF conversion, D&A, incremental ROIC, net cash, SBC, and dividends.
- Qualitative:
    - Overseas dilution, customer multi-sourcing, competitor yields, export/supply restrictions, Marlin litigation, IFRS 18 implementation, and related-party dealings.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - FY2027 earnings near or above the current analyst-high range, N2 capacity more than doubles with strong yield, gross margin remains comfortably above 56%, and FCF/incremental ROIC hold up through elevated CapEx.
- Signals toward Bear:
    - Guidance cuts, persistent leading-edge underutilization, customer loss, N2/A14 delay, gross margin below 56%, or weak FCF despite continued high capital commitments.
- Signals we remain in Base:
    - FY2027 results near consensus followed by normalized growth, stable leading-node share, overseas dilution near guidance, and through-cycle margin at least 56%.

---

## 8. Evidence Log & Updates

Detailed evidence is maintained in `data/analysis/TSM.evidence.jsonl`; the initial dossier is [tsm-initial-thesis.md](../research/tickers/tsm-initial-thesis.md).

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/TSM.evidence.jsonl`
- Initial deep-research dossier: `docs/research/tickers/tsm-initial-thesis.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-26 – First-year earnings checkpoints

The FY27 base checkpoint uses $219B of sales at 49% net divided by 5.18612B ADS equivalents, or $20.69. Use the $23.42 analyst estimate as an upside test pending confirmation of the fiscal period and earnings basis. At the same margin that requires about $248B in sales. Both paths include the N2 ramp and return to $23.20 and $26.35 in FY28.

#### 2026-12-25 – Research hold on sizing

Keep the watchlist position unchanged. The historical model outputs below are diagnostics only. The independent operating check lacks four out-of-sample quarters backed by dated plans. Coverage began in December 2026. Reconstructing earlier plans from today's assumptions would introduce hindsight. Reassess the scenario weights, duration of excess returns and terminal reinvestment before using Kelly for a position decision.

- **Capacity test.** [TSMC's capacity disclosure](https://www.tsmc.com/english/dedicatedFoundry/manufacturing/fab_capacity) puts 2025 annual capacity above 17 million twelve-inch equivalents. Taking 17 million as a conservative reference, shipping 26 million in 2032 at 95% loading requires 7.0% annual capacity growth. Shipping 29 million requires 8.7%. [Management's N2 outlook](https://investor.tsmc.com/english/encrypt/files/encrypt_file/reports/2026-10/eba4fac72873bf546b669bd2b5d973df5c93215d/TSMC%203Q26%20Transcript.pdf) covers a single node family. It cannot establish that pace across all fabs. At 7% expansion and 95% loading, $16,200 of consolidated revenue per shipped equivalent gives about $420bn, $102bn short of the $522bn high case. This measure includes packaging once and cannot identify a wafer price increase separately.
- **Quarterly test.** A $55.54bn upside quarter would exceed the [Q4 guide](https://investor.tsmc.com/english/quarterly-results/2026/q3) by $1.24bn at the upper bound. After October and November, it requires about NT$617bn in December at 31.8, almost 10% above November. Treat that as an upside stress. A print outside the guide triggers a review in either direction.
- **Return on capital.** Using the [peer calculations](../research/tickers/tsm-initial-thesis.md) with tax normalized to 20%, [GFS](https://www.sec.gov/Archives/edgar/data/1709048/000170904826000022/gfs-20251231.htm) earns 6.0% on $10.64bn invested. Excluding all $1.368bn of goodwill and intangibles at unchanged EBIT raises it to 6.9%. [UMC](https://www.sec.gov/Archives/edgar/data/1033767/000119312526193757/d91630d20f.htm) moves from 11.1% to 11.3% excluding NT$4.743bn on NT$316.517bn invested. These are denominator sensitivities. They cannot isolate all acquired earnings or establish incremental returns. Sustaining 13% requires a durable process or packaging premium even after the advantage fades.
- **Rate sensitivity.** Mature foundries expose the model to cyclical specialty-node risk. Their operating betas can push the required return higher even as Treasury yields normalize. Compare against a constant 10% rate until an independent quarterly test can distinguish those cases. Do not add a Taiwan interruption premium to either case.

#### 2026-12-24 – Independent capital cycle review

- **Decision.** WATCH, zero shares. At the same $349.85 snapshot, buy threshold $409.58 → $323.08, fair threshold $526.85 → $415.58, mean-wealth CAGR 15.59% → 10.23%, full Kelly 38.43% → 17.93%, 0.35 Kelly 13.45% → 6.27%. Preserve the 5% ceiling. Moving Bear ±10 points and Base growth ±3 points spans 7.8–13.1% CAGR and 2.3–11.2% scaled Kelly. No change to volatility, risk policy or intact probability.
- **Timing.** Freeze precedes benchmark inspection. The FY2026–30 annual anchor charges five full discount steps, giving $228.66 versus $288.14 for constant-FX 2023–25 median economics. At December year-end the FY2027–31 path gives $265.10 per ADS at 10% and 3% perpetual growth, flat net borrowing and no separate cash add. The latter comprises $60.56 explicit and $204.53 terminal. The engine allows a further decade of excess returns. The historical control repeats 32.7% revenue growth through $500.5bn in FY2030. Even with a higher 32.2% cash margin versus 26.3%, our $313bn sales generate $100.85bn versus $131.74bn FCF. The reverse anchor requires 38.34% annual FCF/ADS growth from FY2025 versus 25.84% modeled. No compatible historical P/E series or scored pairs.
- **Post-freeze comparisons.** Vendor FY2026/27 EPS $17.50/$23.42 (11/13 analysts) exceed $17.14/$20.69. At 49% net, matching FY2027 requires $247.9bn sales or 55.5% net on $219bn. The two-year smooth path starts at $19.94 in FY2027 and reaches $23.20 in FY2028. Despite its name, sync computes `consensusEpsCagr2y` as $23.4245 / $17.1381 − 1 = 36.68%, a one-year gap. FY2027 over FY2026 vendor growth is 33.8%. Vendor revenue appears in TWD (FY2026 5.59tn, FY2027 7.72tn). At 31.8 that implies $175.8bn/$242.8bn. Exclude this unlabeled series from the USD model and disregard the resulting horizon inversion. No verified analyst cash export.
- **Cash challenge.** Public annual estimates observed December 24 cover only FY2026–28. FCF $45.40bn/$73.78bn/$99.95bn versus $48.88bn/$56.31bn/$69.32bn. FY2027/28 public OCF $153.48bn/$193.55bn less implied spend $79.70bn/$93.60bn. Our lower sales and ramp costs cut OCF $17.17bn/$34.23bn. A faster yield ramp could close this gap. Prior guidance beats and N2 capacity support raising Bull five points, while new evidence rows only clarify units and capability. No extra beat multiplier on revised guidance. No verified contributor counts or full public DCF.
- **Stress tests.** Five additional CapEx points on FY2027–31 sales lower cash value $10.12 if temporary or $39.90 if permanent, all else equal. Five points less permanently lifts it to $304.99. An illustrative independent 5% cumulative interruption probability with 20% recovery reduces expected terminal wealth 4%, taking CAGR to 9.33% and the cash proxy to $254.49 if applied to the entire claim. No event frequency is inferred. No geographic discount appears elsewhere. Trading restrictions and loss timing could change recovery. Revisit after Q4 cash spending and 2027 guidance.

#### 2026-12-24 – November capital approvals and Q4 cash flow

**Neutral · WATCH at 0%.** The [December 23 6-K](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000884/tsm-monthend6kx20261223.htm) reports November activity. Item 4 allocates US$19.442bn to advanced technology equipment, US$4.626bn to packaging and mature or specialty equipment, US$6.051bn to R&D and sustaining equipment, and US$10.807bn to real estate and capitalized leases. The four rounded amounts total US$40.926bn, just US$0.7m below the [November 10 approval of US$40.9267bn](https://pr.tsmc.com/english/news/3352). The board explicitly included 2027 investment. Adding this amount to FY2026 cash CapEx or stacking the Texas project on top would assume timing and overlap the filings do not establish.

- **Financing and dilution.** Items 5–6 report NT$12.4bn of 2031 bonds at 2.30% and NT$2.4bn of 2036 bonds at 2.42%. Annual coupons total about NT$343m. The 5,097 reclaimed employee shares are immaterial to dilution. Neither item changes the risk of weak utilization after expansion. Keep Bull/Base/Bear at 20/55/25 and decline the proposed 22/55/23 tilt. A budget supplies no evidence that customers have committed enough volume to reduce Bear risk.
- **Insider activity.** Across 322 [EDGAR Form 4 filings](https://data.sec.gov/submissions/CIK0001046179.json), the 90-day window had 100 purchase rows and no sales. Of those, 93 referenced the [employee purchase plan](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000824/wk-form4_1796815865.xml). At [five ordinary shares per ADS](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000882/wk-form4_1798023628.xml), 11,856 ordinary shares plus 2,515 ADSs equal +24,431 ordinary shares. Over 365 days, 320 purchases and two sales netted −131,916 ordinary shares (50,249 + 5 × 3,577 − 200,050). The dashboard samples the latest 25 Form 4 filings and adds 2,293 ordinary shares to 300 ADSs without conversion. Give the cluster little weight. Item 1 includes related parties and reports changes in holdings, so do not add these to transaction totals.
- **Earnings basis.** [Q4 2025](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000008/a4q25e_withguidancexfinal.htm), [Q1](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000199/a1q26e_withguidancexfinal.htm), [Q2](https://www.sec.gov/Archives/edgar/data/1046179/000104617926000451/a2q26e_withguidancexfinal.htm) and [Q3 2026](https://pr.tsmc.com/english/news/3346) diluted earnings sum to US$15.54 per ADR. Translating NT$98.26 per common share at the December 23 USD/TWD rate of 33.0779 gives US$14.85 per ADS, close to the vendor's US$14.96. The 56.6% gap to US$23.42 compares trailing and FY2027 EPS. FY2027 growth versus FY2026 consensus of US$17.50 is 33.8%. Exclude the vendor's 6.40× EV/market cap ratio because its numerator is in TWD and denominator in USD.
- **Timing sensitivity.** Rolling Base EPS is US$18.49 in FY2027 and US$22.84 in FY2028. The original US$18.96 and US$23.42 checkpoints remain dated forecasts. Moving only Base to US$23.42 in FY2027 and applying four years of 10% growth gives 17.14% expected CAGR and 15.68% scaled Kelly with Bull and Bear fixed. Substituting forward EPS today would count growth twice and inflate scaled Kelly to 28.3%.
- **Sizing.** At the December 23 close of US$349.85, the model shows BUY below US$409.58, with expected CAGR of 15.59%, geometric CAGR of 12.90% and scaled Kelly of 13.45%. Varying Bear probability by ±10 points and Base growth by ±3 points gives 12.9–18.8% expected CAGR and 8.8–18.8% scaled Kelly. The 5% cap binds throughout. Keep zero shares until the Q4 review tests cash generation and the 2027 investment plan.
- **Next test.** Assign 55% to Q4 free cash flow of at least NT$350bn. The [Q3 management report, p. 5](https://investor.tsmc.com/chinese/encrypt/files/encrypt_file/reports/2026-10/f83780000ddc0c3b48e57a87eab6814c4ab35058/3Q26%20ManagementReport.pdf) shows US$40.64bn spent through September. The US$60–64bn annual guide implies US$19.36–23.36bn in Q4. At the midpoint and guidance FX of 31.8, this test needs NT$1,029bn of operating cash flow, about 12% above Q3. Guided revenue growth could cover that increase, but working capital and payment timing make it a close call. The [calendar](https://investor.tsmc.com/english/financial-calendar) lists December sales on January 8. January 14 is a vendor estimate for earnings. Review by January 22.

#### 2026-12-21 – Initial Watchlist Onboarding (`/watchlist-add TSM`)

- What happened:
    - Completed the Stage 0 business gate, FY2025 20-F footnote audit, Q3 2026 official-results review, GFS/UMC peer comparison, price-shock reaction function, red team, and source-only local independent confirmation; no subagent was used.
    - Official quarterly ADR EPS totaled US$15.54 versus Yahoo trailing EPS US$15.34 (−1.287%); retained pipeline EPS without override. The dated market snapshot was US$355.06, 23.146× trailing P/E and 15.158× forward P/E. These values are historical inputs to this entry, not living assumptions elsewhere in the thesis.
    - Unified-USD secondary valuation: ADR-equivalent market cap US$1,841.509bn less Q3 net cash US$90.368bn gave EV US$1,751.141bn. FY2025 FCF translated to US$30.3477bn, producing static EV/FCF 57.70× and FCF/EV 1.733%. This is backward-looking and not a normalized forward yield during the CapEx ramp.
    - Actual synced engine outputs: **Zone BUY**, `expectedMultiple = 2.0846×`, `expectedCagr = 15.83%` (geometric 13.13%), `V_buy = US$419.99`, `V_fair = US$540.23`, `fullKelly = 39.70%`, and `scaledKelly = 19.85%`; recommended weight was capped at 5.0%. `market.dividendYield = 1.13` is in percent, price basis was verified, and point-in-time EPS certification remained false.
    - Hygiene triage: rejected forward-EPS substitution (+52.7% divergence) because it double-counts the ramp; rejected Yahoo EV/market-cap 6.42× because it mixes TWD EV with USD market cap. `JOURNAL_ACTION_CONFLICT` is explicit: `/watchlist-add` mandates zero shares, so the model BUY zone is not an executed trade. The engine labels Year 2 as FY2028, applying the FY2027 vendor-consensus EPS level one year later (Base FY2027 US$18.96, FY2028 US$23.42). Upstream `nextEarningsDate` remained stale at 2026-10-15, and SEC XBRL enrichment was unavailable without `SEC_USER_AGENT`.
- Impact on scenarios:
    - Initialized Bull 0.20 (30% near-term / 20% fade / 28×), Base 0.55 (23.5727646436% near-term / 10% fade / 22×), and Bear 0.25 (15% near-term / −2% fade / 15×). `thesis_intact_probability = 0.80` came from explicit primary-source review, independently of legacy probability 0.60 and confidence 0.75.
- Impact on assumptions:
    - Base reaches FY2027 consensus EPS and then fades deliberately. Extreme supply interruption is outside modeled Bear to avoid tail triple-counting. No optional scenario `drivers` and no EPS override.
- Action:
    - `WATCH` (0 shares); next internal review on 2027-01-22 after anticipated Q4/FY2026 results. The official calendar had not announced a Q4 earnings date; January 22 is not represented as one.
- TODO:
    - Verify Q4 revenue/margins, FY2026 growth/CapEx, 2027 capital plan, N2 capacity, overseas dilution, and updated consensus before any entry decision.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - Incremental ROIC and FCF conversion from the 2026–2028 capacity wave after overseas dilution and N2/A14 depreciation.
    - Durability of leading-node price/mix and packaging margins under customer multi-sourcing or AI-capex digestion.
    - Customer identities and contractual protections behind the 19%/17% concentration disclosures.
    - Final IFRS 18 impact beyond presentation and the indirect cash-flow starting point; Marlin contingency outcome.
    - Confirm Q4 results timing against the [issuer calendar](https://investor.tsmc.com/english/financial-calendar). January 22 is an internal review date.
    - March/April 2026 and June 2025 price shocks have no sufficiently verified single catalyst.
- Planned research:
    - Read Q4/FY2026 release, management report, transcript, and FY2027 Form 20-F when available; reconcile guidance, cash flow, CapEx, customer concentration, and scenario checkpoints.
    - Recalculate unified-currency EV/FCF with normalized forward FCF only after the capital ramp and depreciation trajectory are better disclosed.
