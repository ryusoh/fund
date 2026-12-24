# GOOG – Investment Thesis

- **Ticker / Name**: GOOG – Alphabet Inc.
- **Date**: 2025-11-15
- **Last updated**: 2026-12-24 (FY2027 earnings timing and position sizing review, §8.2)
- **Time Horizon**: 10 years
- **Benchmark (annual)**: 6.5% (approx. long-run equity market return)
- **Target CAGR (Hurdle)**: 12%
- **Industry Layer**: [Cloud AI & Hyperscale Infrastructure](industry/cloud-ai-ecosystem.md)

- **Model Settings**
    - Engine: fermat-pascal-kelly
    - Monte Carlo: false, paths: 10000
    - Kelly scale: 0.35

- **Position**
    - Live shares / portfolio weight: pipeline-owned — see `data/analysis/GOOG.json` (`position` block, synced from holdings by `sync_configs`). Do not hand-copy numbers here.
    - Constraints: min 0.0, max 0.25
    - Max Kelly weight (model): a model output, not a fixed number — see `data/analysis/GOOG.json` `derived.kelly` and the analysis lab.

---

## 1. Business Snapshot

### 1.1 What the company does

- Core business / segments:
    - **Google Services (Search, YouTube, Network, Android, Maps, Play, hardware, subscriptions)**
      Global search and advertising, online video (YouTube), mobile/desktop platforms (Android, Chrome), app store (Play), subscriptions (YouTube Premium, YouTube TV, Google One, Workspace consumer tiers), and first-party hardware (Pixel, Nest).
    - **Google Cloud (GCP + Workspace)**
      Infrastructure and platform cloud services (compute, storage, networking, data/analytics, ML/AI), plus SaaS (Workspace).
    - **Other Bets (Waymo, Verily, etc.)**
      Long-dated “moonshots” in autonomous driving, health/biology, logistics, and frontier tech.

- Geography / customer concentration:
    - Roughly half of revenue from the U.S., half from international markets.
    - Extremely diversified advertiser base; no material single-customer revenue dependence.
    - Some dependence on large distribution partners (e.g. Apple) for default search placement.

- Business model in one sentence:
    - Alphabet monetizes global attention, intent, and data via high-margin advertising, cloud/AI infrastructure, and subscription/platform services, reinvesting cash flows into AI, infra, and optionality bets.

### 1.2 Why this is in my universe

- Thesis type:
    - Quality compounder with AI/cloud growth and embedded options, priced like a mature mega-cap tech name.

- My edge / variant perception vs market:
    - Market still values Alphabet primarily as a maturing search/ads business; I see:
        - Under-appreciated **Cloud** earnings power and AI platform value.
        - **YouTube** as a structurally advantaged TV/streaming + subscription asset.
        - **Waymo/Other Bets** as cheap long-dated options with non-zero probability of becoming the next large leg.
        - Regulatory risk as serious but more likely to result in behavioral remedies and fines than value-destroying breakups.

### 1.3 Current valuation snapshot

Live valuation data is pipeline-owned and intentionally **not transcribed into this document** — see `data/analysis/GOOG.json` (`market` block auto-refreshed by `sync_configs`; `derived` block auto-recomputed from scenarios + market data) and the analysis lab. Dated prices/valuations belong only in §8.2 log entries and `decision_journal` entries as historical records.

Valuation-relevant context (as of thesis initiation, Nov 2025): net cash >$100B.

---

## 2. Business Quality & Moat

### 2.1 Moat / competitive advantage

- Sources of moat:
    - **Scale and data**: unmatched breadth and depth of search queries, web index, and user signals.
    - **Network effects**: more users → better results → better ROI for advertisers → more advertisers → better ads ecosystem.
    - **Distribution and defaults**: Android, Chrome, and paid default deals (e.g. Safari) keep Google front-and-center.
    - **AI and infra**: in-house TPUs, leading foundation models (Gemini, etc.), best-in-class data center infrastructure.
    - **Ecosystem**: Maps, Gmail, Drive, Photos, Docs, YouTube, Play Store – all reinforcing each other and increasing switching costs.
    - **Brand**: “Google” as a verb; strong trust/recognition in search, mail, maps, and video.

- Moat durability:
    - Likely durable over 10+ years:
        - User habit + default inertia + quality advantage in search and video.
        - Enormous AI/infra investments are hard to replicate.
    - Could be eroded by:
        - Regulation limiting defaults, bundling, or data use.
        - New AI interfaces/agents that bypass traditional search results pages.
        - Platform shifts (AR/VR, new OS layers) where Google fails to secure strong distribution.

### 2.2 Unit economics & returns

- Unit / contract economics (conceptual):
    - Ads:
        - Near-zero marginal cost per additional impression/click once infra/ranking systems are in place.
        - Very high incremental margins on additional ad revenue.
    - Cloud:
        - High upfront capex and R&D; strong operating leverage as utilization grows.
        - Margins scale into high-teens to ~30% range at mature scale.
    - Subscriptions:
        - High gross margin, relatively low incremental cost per subscriber.
    - Hardware:
        - Lower margins, but strategic to showcase AI and tightly integrate services.

- Returns on capital:
    - Very high ROIC in Services; reported ROIC diluted by heavy R&D and Other Bets losses.
    - Cloud ROIC rising as it scales and becomes consistently profitable.

- Cyclicality:
    - Ads: cyclical with macro and marketing budgets; can see declines in recessions.
    - Cloud: secular growth but can slow in downturns; typically more resilient than ads.
    - Other Bets: largely independent of macro (R&D-driven), but affect reported margins.

### 2.3 Management & capital allocation

- Management quality:
    - CEO Sundar Pichai: strong product/engineering background, has overseen the AI-first transition.
    - Experienced finance and product leadership; DeepMind and Google Research as AI “engines.”

- Capital allocation:
    - Historically large buybacks and a modest dividend, but the 2026 AI buildout has paused repurchases and introduced common/preferred equity and debt funding.
    - Heavy **R&D, capex, and TPU-system inventory** for AI and Cloud infra; per-share returns now depend on FCF recovery and realized infrastructure ROIC.
    - Buybacks are a residual use of cash after investment and dividends, not a permanent assumption.
    - M&A: mostly small/tuck-in deals; large deals limited by antitrust scrutiny.

- Alignment:
    - Dual-class shares with founder control; long-term orientation, but some governance discount.
    - Management incentives tied to long-term equity value.

**Management claim tracker** · [Q2 call](https://abc.xyz/investor/events/event-details/2026/2026-Q2-Earnings-Call-2026-GgTAq7Is0z/default.aspx) and [Q3 call](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx)

| Claim                   | Q2 2026                                                                 | Q3 2026                                                                                        | Next test                                                               |
| ----------------------- | ----------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Infrastructure spending | Raised FY2026 capex guidance to $195–205B.                              | **Continued.** Reaffirmed the range and expected a further increase in 2027.                   | Compare FY2026 cash purchases of property and equipment with the range. |
| Cloud capacity          | Planned to rent more compute in Q3 and expected modest margin pressure. | **Narrowed.** Usage began late in Q3. Management expects more usage and margin pressure in Q4. | Test the 30% Cloud margin threshold alongside TPU sales and inventory.  |

---

## 3. Key Drivers & Risk Map

### 3.1 Core value drivers (next 10 years)

- Volume drivers:
    - Continual growth in global digital ad spend and shift from offline → online.
    - Increases in **YouTube** consumption (especially CTV and Shorts).
    - Enterprise adoption of **Google Cloud** for data/analytics/AI workloads.
    - Growth in paid subscriptions (YouTube Premium/TV, Google One, Workspace).

- Price / mix:
    - Higher effective ad pricing via better AI targeting and optimization.
    - Mix shift toward higher-value ad formats (shopping ads, CTV, performance campaigns).
    - Cloud mix toward higher-margin platform and AI services vs commodity compute/storage.

- Margin drivers:
    - Operating leverage in Cloud and Services as revenue grows faster than core fixed costs.
    - Productivity and infra efficiency gains from AI (e.g. code gen, ops).
    - Opex discipline vs 2020–22 era (headcount/cost growth controlled).

- Balance sheet:
    - Substantial liquidity remains, but “net cash” alone no longer describes the funding regime: AI investment can exceed operating cash flow and require external financing.
    - FCF after capex, contractual commitments, depreciation, and diluted share count are the core per-share value drivers.

- Optionality:
    - **Waymo**: scalable robotaxi/logistics business.
    - Health/biology (Verily, Calico), logistics (Wing), other AI-native products.
    - External monetization of TPUs / AI infra to third parties.
    - Potential structural unlock (clearer segment disclosure or partial spin-outs).

### 3.2 Risk map and thesis killers

- Structural risks:
    - Antitrust and regulation:
        - Changes to default search deals, app bundling, or ad tech integration.
        - Possible structural remedies (forced divestitures) in the extreme.
    - AI disruption:
        - Agents or competing AI search experiences meaningfully displacing Google’s search funnel.
    - Platform shifts:
        - New OS/runtime layers (AR/VR, “super-apps”) where Google is not the default.

- Financial risks:
    - Deep or prolonged global ad recession.
    - Cloud price wars compressing margins and slowing growth.
    - Persistent high capex with underwhelming revenue/earnings response.

- Governance / headline risks:
    - Content moderation, misinformation, and brand safety issues on YouTube and Search.
    - Data privacy and security incidents.
    - Talent loss in AI/engineering.

- Explicit thesis-kill triggers:
    - Sustained global search share loss (e.g. <75%) or visible shift of ad spend to alternative AI/search channels.
    - Google Cloud revenue growth falling to low single digits for several years with no credible recovery path.
    - Major regulatory outcome that structurally breaks core integration (e.g. forced separation of ad tech and search) in a value-destructive way.
    - Multi-year EPS growth ≤3% without clear new growth drivers.

---

## 4. Scenario Design – Fermat–Pascal Three States

This section documents how the GOOG `scenarios` block is chosen and why.

### 4.1 Shared baseline assumptions

- Starting EPS: pinned in `data/analysis/GOOG.json` (`model.preferences.overrides.eps`) to the SEC-verified 4-quarter normalized operating EPS bridge (stripping equity-securities marks at the 21% US statutory DTL rate and deducting annualized 6.25% mandatory convertible preferred dividends); never hard-copy live figures here.
- Starting PE: pipeline-owned live valuation; dated observations belong only in §8.2 and the decision journal.
- Time horizon: 10 years
- Balance sheet / share count:
    - Liquidity remains substantial, but external financing and negative FCF can coexist with strong operating income.
    - Bull: FCF recovery funds buybacks and share count falls ~10–15% over ten years.
    - Base: near-term dilution gives way to a roughly flat to ~5% lower share count over ten years.
    - Bear: persistent external funding produces net dilution.
- Macro / regime assumptions (mid-cycle):
    - Global nominal GDP ~3–4%.
    - Digital ad share of total ad spend continues to rise.
    - Cloud and AI spending grow faster than GDP.

- For macro-linked names (optional split):
    - Macro layer: normal business cycles, no permanent depression/war; a couple of recessions possible.
    - Company layer: Alphabet continues to invest heavily in AI and infra; execution quality remains broadly solid.

---

### 4.2 Bull Case – AI Powerhouse Unleashed

- JSON mapping:
    - `prob`: 0.20
    - `growth.epsCagr`: 0.15
    - `growth.nearTermCagr`: 0.26 (`nearTermYears`: 2.0)
    - `valuation.exitPe`: 25

#### 4.2.1 Narrative (world description)

- Google successfully integrates generative AI and agents into Search and YouTube with **no major monetization damage**; engagement and ad effectiveness improve.
- YouTube becomes the dominant global video/CTV platform, with strong ad and subscription growth; Shorts is fully monetized.
- Google Cloud compounds >20% for many years on AI/analytics leadership and reaches ~30% operating margins.
- At least one Other Bet (e.g. Waymo) reaches meaningful scale and turns profitable, adding a new leg of growth.
- Alphabet is viewed as the dominant AI and cloud platform of the 2030s, with multiple strong franchises and high ROIC.

#### 4.2.2 Key assumptions

- Revenue / volume:
    - Consolidated revenue CAGR ~11–12%.
    - Ads: ~7–8% CAGR, aided by AI optimization and new formats.
    - YouTube: low-teens CAGR, driven by CTV, Shorts, and subscriptions.
    - Cloud: ~20–25% CAGR for much of the decade.
    - Other Bets: reach mid-single-digit % of revenue.

- Margin structure:
    - Group operating margin holds in high-20s to low-30s despite heavy AI investment.
    - Cloud EBIT margin ~30% at mid-decade; Other Bets breakeven or slightly profitable.

- Capital allocation:
    - FCF recovery funds buybacks that retire ~10–15% of shares over ten years.
    - R&D and capex remain high but realized ROIC comfortably exceeds capital cost after depreciation and infrastructure operating costs.

- Optionality realized:
    - Waymo operates profitable robotaxi networks in multiple large cities or licenses its stack widely.
    - Enterprise AI products (Workspace AI, developer platforms) become material contributors.

#### 4.2.3 Why these numbers are reasonable

- EPS CAGR rationale (15%):
    - Revenue ~13–15% CAGR on `$560.8B` Cloud RPO acceleration (`~31%` 5y Cloud CAGR), durable Search/YouTube monetization, Waymo turning profitable, and renewed buybacks → ~15% long-term EPS CAGR (26% × 2y Stage 1).
- Exit PE rationale (25x):
    - Wide-moat, double-digit grower with diversified AI/cloud/ads streams; 25x is consistent with premium large-cap tech in strong regimes.

#### 4.2.4 Evidence & supporting material (Bull)

- Company:
    - Q3 2026 Search revenue remained resilient while Cloud growth and margin exceeded the Bull quarterly thresholds.
    - Gemini adoption and TPU-system sales broaden AI distribution, although their unit economics remain undisclosed.
- Industry / macro:
    - Consensus expectations for multi-year growth in AI infra and cloud workloads.
- My interpretation:
    - The Bull case requires durable ex-TPU Cloud economics and FCF recovery, not merely another strong revenue quarter.
- Links / files:
    - `data/analysis/GOOG.evidence.jsonl`
    - `docs/research/tickers/goog-q3-2026-earnings.md`

---

### 4.3 Base Case – Steady Compounder

- JSON mapping:
    - `prob`: 0.55
    - `growth.epsCagr`: 0.10
    - `growth.nearTermCagr`: 0.20 (`nearTermYears`: 2.0)
    - `valuation.exitPe`: 20

#### 4.3.1 Narrative (world description)

- Search and YouTube remain dominant but mature; AI protects the franchise more than it expands it.
- Cloud monetizes its `$560.8B` RPO backlog strongly in the near term before moderating to low-teens growth; it is an important, profitable #3 hyperscaler.
- Other Bets remain a moderate cash drag before gradually narrowing; no “second Google,” but no catastrophic cash drain.
- Alphabet becomes a stable, high-quality compounder: high-single to low-double-digit revenue growth and ~10% consolidated EPS compounding off the `$10.68` normalized operating base while heavy investment constrains near-term buybacks.

#### 4.3.2 Key assumptions

- Revenue / volume:
    - Consolidated revenue CAGR ~9–10%.
    - Ads: ~5–7% CAGR; Search + YouTube roughly in line with digital ad market growth.
    - Cloud: ~18–22% CAGR in early years on `$560.8B` RPO conversion, slowing over time.
    - Subscriptions: high-single to low-teens CAGR off a smaller base.

- Margin structure:
    - Operating margin ~27–30%.
    - Cloud margin improves, Other Bets’ drag diminishes but doesn’t disappear.

- Capital allocation:
    - Near-term dilution gives way to a roughly flat to ~5% lower share count over the decade.
    - Dividend grows slowly; buybacks resume only as FCF allows and no longer supply most of the EPS bridge.

#### 4.3.3 Why these numbers are reasonable

- EPS CAGR rationale (10%):
    - Clean-sheet FY2026E → FY2031E 6-leg bottom-up build (`$929.81B` rev: Search `$364.65B`, YouTube `$72.47B`, Network `$28.05B`, Subs/Plat/Dev `$91.84B`, Cloud `$362.04B` at 26% 5y CAGR, Other Bets `$10.76B`; `32.2%` OPM / `26.42%` net margin; `12.0B` shares → `$20.47` FY31E EPS) reconciles `20% × 2y` Stage 1 (`$15.38` Year 2) into `10%` Stage 2 fade (`$20.47` Year 5, `0.0%` drift).
- Exit PE rationale (20x):
    - Reasonable multiple for a mega-cap with ~10% EPS growth, a strong moat, and substantial but more capital-intensive infrastructure.

#### 4.3.4 Evidence & supporting material (Base)

- Company:
    - Q3 2026 operating growth supports Search and Cloud resilience, but negative FCF and zero YTD repurchases contradict the former capital-allocation bridge.
- Industry / macro:
    - Digital ad and cloud markets expected to grow mid-single to mid-teens.
- My interpretation:
    - This remains the anchor scenario, with operating resilience offset by lower per-share compounding.
- Links / files:
    - `data/analysis/GOOG.evidence.jsonl`
    - `docs/research/tickers/goog-q3-2026-earnings.md`

---

### 4.4 Bear Case – Moat Erosion and Stagnation

- JSON mapping:
    - `prob`: 0.25
    - `growth.epsCagr`: 0.0128
    - `valuation.exitPe`: 15

#### 4.4.1 Narrative (world description)

- AI agents/search alternatives steadily eat into Google’s search usage and/or monetization.
- YouTube growth slows sharply as competition intensifies and regulatory/content-cost pressures mount.
- Cloud growth slows into high single digits with margin pressure from price competition and customer bargaining power.
- Regulatory actions significantly constrain defaults, data use, or ad targeting; compliance costs rise.
- Persistent infrastructure spending and external funding weaken per-share returns even while revenue grows.
- Other Bets continue to bleed cash or are written down; no meaningful positive option.

#### 4.4.2 Key assumptions

- Revenue / volume:
    - Consolidated revenue CAGR ~5–6%.
    - Ads: ~1–3% CAGR; Search and YouTube barely outpace inflation.
    - Cloud: ~8–10% CAGR, with occasional weak years.
- Margin structure:
    - Operating margin slips into mid-20s due to competitive and regulatory pressures.
- Capital allocation:
    - Persistent external funding produces net dilution; buybacks do not offset new issuance.
    - Dividend grows modestly; no major M&A.

#### 4.4.3 Why these numbers are reasonable

- EPS CAGR rationale (1.28%):
    - Revenue ~5–6% + margin compression + net dilution + correlated AI-capex contingent backstop/guarantee tail risk (Bayesian posterior update from 2.0%) → ~1.28% EPS CAGR.
- Exit PE rationale (15x):
    - Reflects a capital-intensive, low-growth business with structural headwinds and higher regulatory/disruption risk.

#### 4.4.4 Evidence & supporting material (Bear)

- Company:
    - Q3 2026 negative FCF, rapidly rising depreciation, zero YTD repurchases, and diluted-share growth demonstrate the capital-intensity mechanism, although Search/Cloud strength does not yet confirm the full Bear case.
- Industry / macro:
    - Strong traction of competing AI search/agent platforms; adverse regulations limiting targeting or defaults.
- My interpretation:
    - The Bear case now includes both moat erosion and the risk that strong headline growth produces weak incremental per-share returns.
- Links / files:
    - `data/analysis/GOOG.evidence.jsonl`
    - `docs/research/tickers/goog-q3-2026-earnings.md`

#### 4.4.5 Tail risks beyond modeled Bear

- Forced breakup of core units in a value-destructive way.
- Severe legal/AI liability events (e.g. major data/privacy scandal).
- Large-scale geopolitical disruption that hits global internet usage or ad markets.

---

## 5. Quantitative Summary & Model Check

- Scenario inputs: `data/analysis/GOOG.json` is canonical for probabilities, EPS CAGRs, exit multiples, and the ten-year horizon.
- Expected CAGR, expected multiple, fair-value range, and Kelly outputs: pipeline-owned — see the JSON `derived` block and analysis lab after `sync_configs`; do not transcribe stale engine outputs here.
- Valuation hygiene: `data/analysis/GOOG.json` (`model.preferences.overrides.eps`) pins the engine's starting EPS to the SEC-verified trailing normalized operating baseline (ex-equity securities marks at 21% statutory DTL, net of annualized preferred dividends) rather than raw GAAP EPS or forward consensus.

### 5.1 Interpretation vs benchmark and hurdle

- Benchmark return: 6.5%
- Target (hurdle) CAGR: 12%

- Commentary:
    - Compare the current pipeline-derived expected CAGR with the benchmark and hurdle at each decision; the former static ~8% summary was stale and has been removed.
    - Q3 2026 lowered all three EPS-growth assumptions because buybacks no longer provide the former per-share tailwind; probabilities and exit multiples remain unchanged.
    - Alphabet remains a **core compounder** only if Search/Cloud operating resilience ultimately translates into FCF and per-share value.

---

## 6. Position Sizing & Trading Plan

### 6.1 Position policy

- Target weight range:
    - Normal target: 5–10% of portfolio.
    - Max allowed (constraints): 25% (`core_compounder` tier).
    - Model-justified max: pipeline-owned scaled Kelly, subject to the 25% constraint.

- Entry / add rules:
    - Consider adding / overweighting when:
        - Scenario-weighted 10-yr expected CAGR ≥ 10–12% (e.g. price corrects materially with thesis intact).
        - Multiple compresses (e.g. forward PE low-20s or below) without structural deterioration.
        - Evidence shifts probabilities toward Bull (Cloud/AI outperformance, Waymo/Other Bets traction).

- Trim / exit rules:
    - Trim when:
        - Expected CAGR falls near benchmark (~6–7%) due to price run-up without fundamental upgrade.
        - Position drifts above 15–20% due to outperformance.
        - Valuation stretches (e.g. >30x forward) without a clear acceleration in growth.
    - Consider major reduction/exit when:
        - One or more thesis-kill triggers in 3.2 are hit.
        - Bear-world dynamics clearly playing out (e.g. sustained search share loss, regulatory structural break).

### 6.2 Liquidity & execution

- Liquidity considerations:
    - Mega-cap with enormous daily volume; capacity limits irrelevant for personal portfolio.
- Execution notes:
    - Prefer limit orders, especially around earnings/reg headlines.
    - Stagger entries on volatility spikes; avoid chasing short-term euphoria.

---

## 7. Monitoring Checklist

### 7.1 Key metrics to track

- Business KPIs:
    - Search query volume and market share by region.
    - YouTube watch time, Shorts engagement, CTV usage; YouTube ad and subscription revenue growth.
    - Google Cloud revenue growth, backlog, and operating margin.
    - Paid subscription counts (YouTube Premium/TV, Google One, Workspace).

- Financials:
    - Consolidated revenue and EPS growth vs guidance/Street; normalized operating EPS excluding equity-securities marks.
    - Operating margin trends by segment (Services, Cloud, Other Bets), including ex-TPU Cloud growth and product margins if disclosed.
    - TTM FCF, capex and depreciation as % of revenue, assets entering service, and realized infra ROI.
    - Fully diluted share count, preferred/common issuance, debt funding, and buyback pacing.

- Qualitative:
    - AI product progress and user adoption (Gemini, agents, AI features in Search/Workspace/Android).
    - Regulatory developments (DOJ, EU, other jurisdictions).
    - Competitive moves from Microsoft, Amazon, Meta, Apple, TikTok, etc.
    - Management commentary on capital allocation, cost discipline, and AI/Cloud strategy.

### 7.2 Scenario update triggers

- Signals toward Bull:
    - Cloud consistently outgrows peers with rising margins and disclosed ex-TPU services strength.
    - Evidence that AI features increase user engagement, ad monetization, and contribution profit per query.
    - TTM FCF rises for four consecutive quarters while operating margin remains around or above 30%.
    - Waymo or other moonshots reaching commercial scale or high-valuation external funding.

- Signals toward Bear:
    - Sustained decline in search share or monetization.
    - Multi-year slowdown in Cloud to low single-digit growth; margin compression.
    - Prolonged near-zero/negative TTM FCF, rising depreciation faster than revenue, and continued net dilution.
    - Adverse structural regulatory outcomes (e.g. forced separation, strict targeting bans).

- Signals we remain in Base:
    - Search/YouTube growth roughly in line with digital ad market.
    - Cloud growing mid-teens with gradual margin improvement.
    - FCF gradually recovers and share count stabilizes without a return to the former buyback tailwind.
    - Regulatory noise but no game-changing remedies.

---

## 8. Evidence Log & Updates

Append-only log of new information and how it affects Bull/Base/Bear.
Machine-readable records: `data/analysis/GOOG.evidence.jsonl`.

### 8.1 Log index

- Confirmed primary evidence JSONL: `data/analysis/GOOG.evidence.jsonl`
- Q3 2026 earnings dossier: `docs/research/tickers/goog-q3-2026-earnings.md`

### 8.2 High-level update entries (reverse chronological)

#### 2026-12-24 – How much does earlier earnings growth justify?

**Base intact. Keep the TRIM recommendation toward 9–11% for review.** No trade occurred. At the $285.48 fund close ($285.50 synced quote), the 18.0% holding exceeds the 9.2% scaled Kelly weight by 8.8 points. The 25% cap is intact. The model puts GOOG in FAIR at a 9.21% mean-wealth CAGR (7.06% geometric), between the $221.88 buy and $367.11 fair-value thresholds.

**Revenue looks more achievable than earnings.** Services growing 11% from $383B, Cloud reaching $210.8B and Other Bets contributing $3B would deliver the Street's $638.9B for FY2027. Management expects to recognize just over 55% of Cloud backlog across 24 months, leaving the FY2027 share uncertain. Assuming 12.368B shares, $1.192B preferred dividends, 16.5% tax and $5.5B net interest expense, $15.47 EPS requires a 36.9% operating margin. Holding Q3's 31.8% yields $13.25. The vendor EPS basis is uncertain and there is no revenue guidance history to estimate a beat rate.

The [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm) and [Q3 10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) still support $10.68 of normalized starting EPS after stripping $129.584B of pretax equity gains and allowing for preferred dividends. The 44.8% gap to forward EPS is a level change. Growth from FY2026 to FY2027 consensus is 20.2%. Base reaches $12.82 in FY2027 and $15.38 in FY2028, one year behind the Street's level.

| Ten-year test at the fund close                                        | Mean-wealth CAGR | 0.35× Kelly |
| ---------------------------------------------------------------------- | ---------------: | ----------: |
| Current scenarios                                                      |            9.21% |        9.2% |
| Base earns $15.47 in FY2027, then grows 10% annually                   |            9.83% |       10.9% |
| Also give Bull the $18.28 high estimate in FY2027, then 15% growth     |           10.76% |       12.4% |
| Add the two equity-portfolio tax cases from Dec 22 to that faster path |     11.33–11.40% |  14.0–14.2% |

The tests leave Bear unchanged. Treating $15.47 as today's earnings and applying both growth years again gives a misleading 20.6% weight. Only the last row credits the equity portfolio. Restricted and private stakes may fall alongside the core business. Holding other inputs fixed, the current weight requires 24.8% volatility versus 34.3% observed, or 3.2 points more annual growth. Varying Bear probability by ±10 points and Base growth by ±3 points gives a wide 1.8–18.3% sizing range. The holding fits near its optimistic edge.

##### What to check by 2027-02-15

- The [official Q3 transcript](https://abc.xyz/investor/events/event-details/2026/2026-Q3-Earnings-Call-2026-Ujou16CTw9/default.aspx) resolves the October sourcing question. Management reported lower AI Mode monetization alongside largely incremental queries. Contribution profit per query remains undisclosed.
- Q4 Cloud needs $38.495B ($114B less $75.505B through September), up 25.4% sequentially. Check the existing 30% margin test as rented capacity ramps. A revenue beat driven by hardware alone gives little evidence on recurring margins.
- Nine-month operating cash flow was $127.149B against $131.953B of capex. At the $200B guidance midpoint, Q4 operating cash flow must exceed $72.851B for positive annual free cash flow. The $5.2B European Commission payment hurt Q3 cash flow, while TPU inventory may continue to absorb cash. Keep scenarios and the 85% thesis-intact assessment unchanged pending these tests.

#### 2026-12-22 (Rebuild) – Clean-sheet bottom-up drivers model & Street FY27E steel-man

- What happened:
    - **Clean-sheet zero-base bottom-up `drivers` rebuild (`reanchor: true`):** Replacing the prior top-down anchor (where `parameter_proposals` echoed `authored_fade` as `Drift: none`), built a 6-leg FY2026E → FY2031E Base segment model directly from [Q3 2026 Form 10-Q Note 2 & Note 15](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm):

        | Segment                   |    FY26E Base |     5y CAGR |          FY31E | Anchor                                                            |
        | ------------------------- | ------------: | ----------: | -------------: | ----------------------------------------------------------------- |
        | Google Search & other     |     `$254.0B` |      `7.5%` |     `$364.65B` | 9M'26 `$187.020B` (`+15.8% YoY`)                                  |
        | YouTube ads               |      `$45.0B` |     `10.0%` |      `$72.47B` | 9M'26 `$32.145B` (`+10.9% YoY`)                                   |
        | Google Network            |      `$29.5B` |     `-1.0%` |      `$28.05B` | 9M'26 `$21.729B` (`-1.1% YoY`)                                    |
        | Subs, platforms & devices |      `$54.5B` |     `11.0%` |      `$91.84B` | 9M'26 `$39.585B` (`+14.9% YoY`)                                   |
        | Google Cloud              |     `$114.0B` |     `26.0%` |     `$362.04B` | Q3 `$30.709B` (`+102.6%`), `$560.8B` RPO (`>55%` in 24m)          |
        | Other Bets (Waymo, etc.)  |       `$2.0B` |     `40.0%` |      `$10.76B` | 9M'26 `$1.165B`                                                   |
        | **Total**                 | **`$499.0B`** | **`13.3%`** | **`$929.81B`** | **`32.2%` OPM / `26.42%` net margin / `12.0B` sh → `$20.47` EPS** |

    - **Street FY2027E Steel-Man:** Street's `$639.0B` (`+27.9%`) FY27E revenue is credibly explained by `Services +10–11%` (`~$422B`) + `Cloud +85%` (`~$211B`, supported by `>$308B` 24-month RPO). However, Street's `$15.47` FY27E EPS (`~30%` net margin / `~36.5%` OPM) appears aggressive vs Q3'26 `31.8%` OPM and rising depreciation on `$145.3B` assets not yet in service; our clean-sheet Base reaches `$15.38` in Year 2 (`FY2028`) and `$20.47` in Year 5 (`FY2031`).
    - **Post-rebuild valuation & SOTP (`$285.80` static_fund_data):** Zone **`FAIR`**, **`E[CAGR] = 9.20%`** (`Geo 7.05%`, up from `7.95%`), `V_buy = $221.88`, `V_fair = $367.11` (up from `$327.15`), `expectedMultiple = 2.4106`, `fullKelly = 26.28%`, **`0.35×K = 9.2%`** (up from `6.6%`; `Δ +9.0%` vs `18.2%` held; `Prior Sensitivity 7.1%–11.8%` / `scaledK 1.8%–18.3%` [FRAGILE]; `AI Capex` cluster `56.0%`). Read-only SOTP `--price` counterfactuals: 21% full-value tax (`$271.39`) → **`9.77%` / `10.8%` `0.35×K`**; actual `$27.833B` DTL (`$269.81`) → **`9.83%` / `11.0%` `0.35×K`**. `parameter_proposals` now reports `driver_reconciled_fade` (`Drift: none`). (Note: `belief_gap`'s `DRIVER_SCENARIO_DRIFT` compares 10y terminal EPS `$32.97` to 5y driver EPS `$20.47`; horizon-aligned `verify_thesis` `DRIVER_EPS_DRIFT` is `0.0%`.)
- Impact on scenarios and valuation:
    - Re-anchored **Base `nearTermCagr` `0.1506 → 0.20`** (`epsCagr 0.10` unchanged) and **Bull `nearTermCagr` `0.1906 → 0.26` / `epsCagr 0.14 → 0.15`**. Bear (`0.0128`, `σ 0.024`, `15x`), probs (`0.20 / 0.55 / 0.25`), exit P/Es (`25x / 20x / 15x`), `overrides.eps` (`$10.68`), `thesis_intact_probability` (`0.85`), and human-owned `maxWeight` (`0.25`) unchanged.
- Action & predictions:
    - **TRIM** (`reanchor: true`, `shares_changed = 0`, governance target raised from `~6.6%` to **`~9%–11%`**, modest trim vs `18.2%` held pending user execution).
    - Refreshed FY2027–FY2036 Base/Bull checkpoints (`FY2031` Base `$20.47`, Bull `$25.79`) and added `goog-cloud-rev-fy27` (`>= $175B`, `p = 0.70`, due **`2028-02-15`**). Next review remains **`2027-02-15`**.

#### 2026-12-22 – FEP belief-gap audit: Unanchored Sizing Drift, Q3 10-Q backstops & FTC COPPA settlement

- What happened:
    - **FEP belief-gap audit (`$285.80` static / `$285.87` live sync) — Regime: Unanchored Sizing Drift.** Following a fresh-context Blind Checker `REVISE` review, applied a structured Bayesian posterior update (`parameter_posteriors --apply`, `estimate = 0.0`, `SE = 0.04`) on Q3 2026 10-Q Note 3/10 contingent infrastructure backstops (`$101.903B` gross max notional), shifting Bear **`epsCagr` `0.02 → 0.0128`** (`epsCagrSigma` `0.03 → 0.024`). Post-posterior clean engine outputs remain in **`FAIR`**: `E[CAGR] = 7.95%` (`Geo 6.17%`), `V_buy = $197.73`, `V_fair = $327.15`, `expectedMultiple = 2.1482`, and `0.35×K = 6.6%` (`fullKelly = 18.78%`, `scaledKelly = 6.57%`) vs **`18.2%`** portfolio weight (**`+11.6%` sizing gap**; `Prior Sensitivity 5.8%–10.6%` / `scaledK 0.0%–15.4%` [FRAGILE]; `AI Capex` cluster `56.0%` near `60%` warn threshold). Implied expectations vs `20% / 55% / 25%` (`19.06%×2y→14.0%`, `15.06%×2y→10.0%`, `1.28%`; `25x / 20x / 15x`): `V_buy` requires `p_bear* = -23.1%`, `g_base* = 18.3%`, or `exitPe* = 35.9x`; `V_fair` requires `p_bear* = 38.7%`, `g_base* = 6.5%`, or `exitPe* = 15.5x`; sizing inversion requires `σ* = 21.0%` (vs `34.2%` vol) or `Δg_kelly* = +4.2%/yr`.
    - **Step 0A hygiene triage & counterfactuals:** `EPS_OVERRIDE_DRIFT` (`$10.68` vs `$19.38` GAAP, `-44.9%`) intentionally strips `$129.584B` pre-tax equity-securities marks; `FWD_EPS_DIVERGENCE` (`$15.40` `forwardEps`, `+44.2%`; refreshed FY+1 consensus `$15.47`, `n=25`, spread `29.4%`) reflects late-year FY2027 rollover already credited via the two-stage `nearTermCagr +15.06%×2y → +10.0%` path (**checkpoint level-vs-label lag:** engine Year 1 `$12.29` maps to `FY2027` and Year 2 `$14.14` maps to `FY2028`); `FCF_EPS_DIVERGENCE` (`55%` FCF/NI, `37%` SBC-adj FCF/EPS) reflects peak AI capex; `STREET_DISPERSION_WIDE` persists on FY0 (`62.8%`, `$11.26–$19.35`, `n=6`). Counterfactuals at `$285.80`: FY26E `$11.20` → `8.46%` `E[CAGR]` / `8.0%` `0.35×K`; `$11.50` → `8.75%` / `8.8%`; SOTP crediting `$225.614B` equity portfolio less 21% full-value tax (`$178.235B` / `$14.41/sh` on `12.368B` Q3 diluted shares, `$271.39` op price, eq. EPS `$11.25`) → `8.51%` / `8.1%`, or less actual `$27.833B` DTL (`$197.781B` / `$15.99/sh`, `$269.81` op price, eq. EPS `$11.31`) → `8.57%` / `8.3%`; FY27E `$15.40` → `12.0%` / `17.8%` (rejected as double-counting).
    - **Q3 2026 Form 10-Q Note 3 & Note 10 contingent infrastructure exposures & liquid-vs-equity separation ([goog-20260930.htm](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm)):** Gross maximum notionals reached **`$101.903B`** (with potential scenario overlap across Crux AI, data-center, and power backstops): **`$48.012B`** credit derivatives backstopping third-party data-center leases and energy costs (from `$16.940B` YE25, terms up to 15 years), **`$21.091B`** equity-derivative contingent funding commitments (from `$0` YE25, through 2030), up to **`$10.0B`** Crux AI JV backstop commitments, **`$16.2B`** power-equipment procurement guarantees (through Jan 2049), and **`$6.6B`** maximum potential TPU hardware/embedded-software repurchase guarantees. Current balance-sheet fair-value liabilities remain small (`$606M` credit derivatives, `$445M` equity derivatives vs `$579M` asset; power/TPU guarantees FV not material). Separate **liquid cash & marketable debt** totaled **`$174.714B`** (`$56.334B` cash/equiv + `$118.380B` debt securities) vs `$125.102B` LT debt (**`+$49.612B` liquid net cash** before `$19.0B` mandatory convertible preferred and Nov `€6B`/`C$6B` notes), distinct from **`$225.614B` concentrated equity securities** (`$90.384B` marketable incl. `$75.2B` restricted SpaceX shares + `$135.230B` non-marketable incl. `$128.169B` measurement-alternative primarily one private company with `$79.574B` net upward marks over `$48.595B` cost; against `$27.833B` non-current DTL), which are pro-cyclical in an AI-capex bust.
    - **FTC COPPA settlement ([2026-12-16 FTC release](https://www.ftc.gov/news-events/news/press-releases/2026/12/ftc-will-require-google-pay-record-1-billion-settle-charges-it-violated-childrens-privacy-law)):** Record **`$1.0B`** civil penalty over default-on Gemini AI features for children under 13, mandating a `"Google Search Web mode"` AI off-switch for K-12 schools and Family Link under-13 accounts and deletion of improperly collected child data. Immaterial financially (`~0.6%` of TTM ex-equity EBT) to 10-year EPS compounding, but confirms ongoing consumer-AI regulatory compliance friction.
    - **FTC/DOJ reverse-acquihire policy statement ([2026-12-17 FTC release](https://www.ftc.gov/news-events/news/press-releases/2026/12/ftc-doj-issue-antitrust-policy-statement-reverse-acquihires)):** Joint guidance treats license-and-hire deals combining IP license/transfer with key talent (founders, officers, 5%+ owners, or a majority of relevant technical staff) as HSR-reportable asset acquisitions subject to a 30-day waiting period when statutory thresholds apply. Raises AI talent/M&A compliance friction across hyperscalers; immaterial to 10-year quantitative scenarios.
- Impact on scenarios and valuation:
    - **Bear `epsCagr` updated `0.02 → 0.0128` (`epsCagrSigma` `0.03 → 0.024`) via `parameter_posteriors --apply`;** Bull (`19.06%×2y→14.0%`, `25x`), Base (`15.06%×2y→10.0%`, `20x`), Bear `exitPe` (`15x`), scenario probabilities (`0.20 / 0.55 / 0.25`), `overrides.eps` (`$10.68`), `thesis_intact_probability` (`0.85`), and human-owned `maxWeight` (`0.25`) unchanged. `parameter_proposals --ticker GOOG` confirmed zero drift (`ΔE[CAGR] = +0.0%`).
- Action & predictions:
    - **TRIM** logged in `decision_journal` (`shares_changed = 0`, **governance TRIM recommendation pending user execution; no trade executed**, trimming toward `~6.6%–7%` / `0.35×K`), clearing `JOURNAL_ACTION_CONFLICT`.
    - Added binary Q4 falsifier `goog-cloud-opm-q4-fy26` (Q4 2026 Google Cloud operating margin `>= 30%`, `p = 0.65`, due **`2027-02-15`**). Next review remains **`2027-02-15`**.

#### 2026-12-14 – Base EPS CAGR recalibration (8% → 10%)

- What happened:
    - Recalibrated Base `epsCagr` from `0.08` to `0.10` (keeping 10-year horizon, `0.20 / 0.60 / 0.20` scenario probabilities, and `25x / 20x / 15x` exit P/Es). Off the `$10.68` SEC-normalized operating EPS base (`forwardEps $15.41`), Q3 2026 Google Cloud revenue (`+103% YoY` to `$30.71B`, `36.2%` OPM) backed by `$560.8B` Cloud RPO (`>55%` within 24 months) and Search resilience (`+12% YoY`, `42.5%` 9M Services OPM) support ~10% 10-year compounding even after rising depreciation on `$145.3B` assets entering service and financing costs.
- Action:
    - **HOLD** (`0` shares changed). Scheduled review remains `2027-02-15` (FY2026 earnings & FCF/op-EPS falsifiers).

#### 2026-12-14 – Cross-ticker supply-chain read-through from CLS onboarding

- What happened:
    - Cross-ticker audit from the `CLS` watchlist onboarding ([cls-initial-thesis.md](../research/tickers/cls-initial-thesis.md)) reviewed Celestica's [Q3 2026 Form 10-Q](https://www.sec.gov/Archives/edgar/data/1030894/000103089426000050/cls-20260930.htm) and primary Texas TPU-production expansion disclosures: `CCS Compute & Storage` grew `+242% YoY` to `$1,609.1M` (`35%` top CCS customer concentration), while `CLS` inventories doubled to `$4,509.7M` alongside `$1.5B–$2.0B` 2027 CapEx and an explicit `"net use of cash in 2027"` — corroborating rapid internal/external TPU hardware scaling alongside Alphabet's `$13.308B` TPU-heavy inventory while highlighting upstream ODM working-capital intensity and multi-sourcing across Foxconn, Quanta, and Inventec. Updated [cloud-ai-ecosystem](industry/cloud-ai-ecosystem.md) §2.3 and §3.
- Impact on scenarios and valuation:
    - **Scenarios (`0.20 / 0.60 / 0.20`, `14% / 8% / 2%`, `25x / 20x / 15x`), `overrides.eps` (`$10.68`), and `thesis_intact_probability` (`0.85`) unchanged.** Added the upstream TPU ODM capacity/working-capital link to `belief_state.open_questions`; scheduled review remains `2027-02-15`.

#### 2026-12-02 – FEP belief-gap audit, Q3 2026 10-Q review & normalized operating EPS rebase

- What happened:
    - **FEP belief-gap audit (`$296.60`) diagnosed a basis-contamination mirage:** Leaving `model.preferences.overrides` empty caused the engine to run on raw TTM GAAP EPS (`$19.15` = Q4 2025 `$2.82` + 9M 2026 `$16.33`), inflating `E[CAGR]` to `12.34%` (`BUY`, `½K 28.3%`). Per the [Q3 2026 Form 10-Q](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000084/goog-20260930.htm) and [FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm), TTM GAAP pre-tax income (`$287.637B`) includes **`$129.584B` of net equity-securities gains** (`$2.302B` Q4 2025 + `$127.282B` 9M 2026). Stripping those marks at the 21% US statutory DTL rate (`$27.213B`, consistent with Balance Sheet DTL rising `+$26.914B` in 9M 2026) leaves `$158.053B` TTM ex-equity EBT, `$24.730B` operating tax (`15.65%` ETR), and `$133.323B` operating net income; deducting `$1.192B` annualized 6.25% mandatory convertible preferred dividends (`$298M × 4`) across `12,368M` Q3 diluted shares yields **`$10.68` normalized operating EPS** (cross-checks: `$10.73` if-converted with `54.5M` max conversion shares; `$10.68` Q3 annualized ex-equity run rate).
    - **Q3 2026 10-Q and 2026-11-24 8-K findings:**
        - **Moat / operating positives:** Total RPO reached **`$567.7B`** (`$560.8B` Google Cloud, `>55%` expected within 24 months, including `$16.8B` with unconsolidated JV Crux AI); Search paid clicks rose `+8%` YoY (`+11%` 9M) with CPC `+4%` YoY (`+4%` 9M) and 9M Google Services operating margin reached `42.5%`; in September 2026, the E.D. Virginia District Court denied DOJ structural divestitures in the ad tech remedies ruling, ordering behavioral remedies only.
        - **Capital intensity & financing:** PP&E not yet in service climbed to **`$145.270B`** (from `$122.814B` Q2 / `$78.592B` YE25); off-balance-sheet material purchase commitments reached **`$924.4B`** (`$802.1B` >1yr) alongside **`$130.5B`** uncommenced leases (`+$45.3B` QoQ) and **`$13.308B`** inventory (up `5.46x` YTD, primarily TPU hardware/devices); 2026 external funding totaled `$42.9B` common (`$20.5B` public, `$10.0B` Berkshire private placement, `$12.4B` Q3 ATM), `$19.0B` 6.25% mandatory convertible preferred stock, `$125.102B` LT debt at Sept 30, plus `€6B` ([2026-11-05 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312526449835/d174184d8k.htm)) and `C$6B` ([2026-11-24 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312526475973/d91615d8k.htm)) senior notes.
- Impact on scenarios and valuation:
    - Pinned `model.preferences.overrides.eps = 10.68`. Held `scenarios` (`0.20 / 0.60 / 0.20`, `14% / 8% / 2%`, `25x / 20x / 15x`) and `thesis_intact_probability` (`0.85`) unchanged: RPO and Search resilience protect the moat, while massive multi-year commitments and dilution offset any upward CAGR revision.
    - At `$296.60`, clean engine outputs shift to **`RICH`**: `E[CAGR] = 5.96%` (`Geo 4.63%`), `V_buy = $170.43`, `V_fair = $281.99`, and `½K = 3.0%` vs `19.6%` current portfolio weight (`+16.6%` sizing gap; `σ* = 12.7%` vs `33.7%` vol). Counterfactuals: SOTP crediting `~$14.46/sh` after-tax equity portfolio (`$282.10` operating price) still yields `6.50%` `E[CAGR]` / `5.1%` `½K`; upgrading Bull/Base to `15% / 10% / 2%` yields `7.40%` `E[CAGR]` / `8.4%` `½K`; only rolled FY2027E consensus `forwardEps` (`$15.30`) reaches `9.84%` `E[CAGR]` / `18.4%` `½K`.
- Action & predictions:
    - **HOLD** in journal (`shares_changed = 0`), with an **active governance TRIM / sizing review flag** (`19.6%` sits at the top of §6.1's `15–20%` trim band and `~2×` the `5–10%` normal target while clean `E[CAGR]` is below the `6.5%` benchmark).
    - Added FY2026 falsifiers `goog-norm-op-eps-fy26` (`> $11.20`) and `goog-ttm-fcf-positive-fy26` (`> $0`), both due **`2027-02-15`**.

#### 2026-11-23 – Explicit thesis-intact probability review (WO8 migration)

- What happened:
    - Conducted explicit thesis-intact review for the Decision Gate 1 migration (`belief_state.thesis_intact_probability = 0.85`; legacy `belief_state.probability` preserved unchanged as an ambiguous legacy field).
    - Rationale: Q3 2026 Search (`+12% YoY` to `$63.35B`) and Cloud (`+103%` to `$30.71B`, `36.2%` OPM; FY2025 Cloud OPM resolved `23.69%` in the 10-K) confirm the core monetization engine remains strong despite capex-driven negative FCF and zero YTD buybacks; ~15% hazard reflects DOJ/EU behavioral/structural antitrust remedies and multi-year gen-AI search displacement risk.
- Action:
    - **HOLD.** Next review remains `2026-11-30` (Q3 10-Q follow-up).

#### 2026-11-17 – FY2025 Cloud margin prediction resolved TRUE

- What happened:
    - The [FY2025 10-K](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm) reported Google Cloud revenue of $58.705B and operating income of $13.910B. The calculated annual operating margin was 23.69%, exceeding the 12% prediction threshold (Note 15 / Segment Profitability; confirm pass 80% plus direct extraction).
    - The [2026-11-05 8-K](https://www.sec.gov/Archives/edgar/data/1652044/000119312526449835/d174184d8k.htm) reported the closing of Alphabet's **€6B euro-denominated senior notes offering** (confirm pass 80%). This confirms the external-financing mechanism already documented in the Q3 review.
- Impact on predictions and scenarios:
    - Resolved `goog-cloud-margin-fy25` TRUE. Probabilities, EPS CAGRs, and exit multiples remain unchanged because the Q3 2026 thesis already incorporates stronger Cloud profitability and external financing.

#### 2026-10-29 – Q3 2026 earnings: operating strength, weaker per-share bridge

- What happened:
    - [Q3 Exhibit 99.1](https://www.sec.gov/Archives/edgar/data/1652044/000165204426000080/googexhibit991q32026.htm) reported revenue of $127.577B, Search & other revenue of $63.350B (+12% YoY), and Cloud revenue of $30.709B (+103%). Cloud operating margin reached a calculated 36.214%.
    - Q3 FCF was negative $9.065B and YTD FCF was negative $4.804B. YTD repurchases were zero versus $39.810B a year earlier, while Q3 weighted-average diluted shares increased 1.352% YoY.
    - Net income declined despite higher operating income as other income (expense), net swung from +$12.759B to -$8.221B. Trailing GAAP EPS is therefore not a clean operating baseline.
    - Full claim-by-claim evidence and the fresh-context confirm record: `docs/research/tickers/goog-q3-2026-earnings.md`.
- Impact on scenarios:
    - Bull: probability remains 20%; EPS CAGR 15% → 14%. Search/Cloud results support the operating case, but buybacks retire ~10–15% rather than ~20–25% of shares over ten years.
    - Base: probability remains 60%; EPS CAGR 10% → 8%. Near-term dilution and FCF constraints replace the former 1.5–2% annual share-reduction assumption.
    - Bear: probability remains 20%; EPS CAGR 4% → 2%. Capital intensity and net dilution now join moat erosion as explicit mechanisms.
- Impact on assumptions:
    - Exit P/Es remain 25/20/15. Model horizon aligns from five to ten years; maximum position weight aligns to 25%.
    - Expected CAGR, expected multiple, fair value, and Kelly outputs remain pipeline-owned and are recomputed by `sync_configs`.
- Action:
    - HOLD; no shares changed. Do not add on headline Cloud growth before ex-TPU economics and FCF returns are clearer; do not trim solely on negative FCF while Search/Cloud operating growth remains strong.
- TODO:
    - Review the Q3 10-Q for updated RPO, commitments, leases, assets entering service, TPU inventory, and legal disclosures.
    - Build a four-quarter normalized operating-EPS bridge and monitor Search contribution economics, ex-TPU Cloud growth, TTM FCF, depreciation/revenue, and fully diluted shares.

---

## 9. Open Questions / Research To-Do

- Unresolved uncertainties:
    - Long-run impact of generative AI and agents on search behavior, ad formats, and contribution profit per query.
    - Ex-TPU Cloud growth, TPU-system margins, inventory conversion, and fully loaded returns on shared AI infrastructure.
    - Whether TTM FCF can recover during the buildout and whether fully diluted shares resume declining.
    - Normalized operating EPS after securities marks, preferred dividends, financing costs, and potential conversion dilution.
    - True economic potential and timing for Waymo and Other Bets.
    - Magnitude and form of future regulatory remedies in the US/EU.

- Planned research:
    - Read each new 10-K/10-Q and official earnings call transcript; keep transcript-only claims unconfirmed until primary wording is available.
    - Track ad and cloud market reports from independent sources.
    - Follow technical analysis of AI model progress vs. peers.
    - Re-run the 10-year DCF + three-state model annually with updated inputs and probabilities.
